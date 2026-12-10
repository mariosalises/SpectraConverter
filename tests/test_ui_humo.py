"""
Prueba de humo de la interfaz: carga una carpeta, procesa, edita y exporta.
Necesita pantalla; si Tk no puede abrir una ventana, se salta.
"""
import shutil

import pytest

from conftest import fixture

tk = pytest.importorskip('tkinter')


@pytest.fixture
def app(monkeypatch):
    try:
        from tkinterdnd2 import TkinterDnD
        root = TkinterDnD.Tk()
    except Exception as e:   # sin pantalla o sin tkdnd
        pytest.skip(f"No se puede abrir Tk: {e}")
    root.withdraw()
    import src.ui as ui
    mensajes = []
    for nombre in ('showinfo', 'showwarning', 'showerror'):
        monkeypatch.setattr(ui.messagebox, nombre, lambda *a, _n=nombre, **k: mensajes.append((_n, a)))
    monkeypatch.setattr(ui.messagebox, 'askyesno', lambda *a, **k: mensajes.append(('askyesno', a)) or True)
    aplicacion = ui.MainAppWindow(root)
    monkeypatch.setattr(aplicacion, '_mostrar_informe_lectura', lambda *a, **k: mensajes.append(('informe', a)))
    monkeypatch.setattr(aplicacion, '_preguntar_decimal_origin', lambda: ',')
    aplicacion.mensajes = mensajes
    aplicacion.ui = ui
    yield aplicacion
    root.destroy()


def copiar(tmp_path, *nombres):
    carpeta = tmp_path / 'medidas'
    carpeta.mkdir()
    for n in nombres:
        shutil.copy(fixture(n), carpeta / n)
    return carpeta


def test_carga_procesa_edita_y_exporta(app, tmp_path, monkeypatch):
    carpeta = copiar(tmp_path, 'tabulador_punto.txt', 'varias_y.txt', 'vacio.txt', 'csv_puntoycoma_coma.csv')
    app.process_folder(str(carpeta))
    etiquetas = [s['filename'] for s in app.loaded_spectra]
    assert etiquetas == ['csv_puntoycoma_coma.csv', 'tabulador_punto.txt',
                         'varias_y.txt · A', 'varias_y.txt · B', 'varias_y.txt · C']
    assert any(m[0] == 'informe' for m in app.mensajes)   # vacio.txt -> aviso
    assert 'vacio.txt' in app._texto_informe_lectura()

    # Procesado UV-Vis con airPLS y luego cambio a luminiscencia (antes fallaba).
    app.current_exp_type = None
    app._show_processing_options('uvvis')
    app.baseline_method.set('min')
    app._on_apply_processing()
    assert app.loaded_spectra[0]['procesado'] == 'línea base: resta del mínimo'
    app._show_processing_options('lumi')

    # Editar una celda: el dato crudo no cambia y la edición queda registrada.
    esp = app.loaded_spectra[1]
    app.table_spectrum_var.set(esp['filename'])
    app._refresh_data_table()
    fila = app.data_table.get_children()[0]
    crudo_antes = esp['dataframe'].copy()
    app._commit_table_edit(fila, '#2', '9,5')
    assert esp['dataframe'].equals(crudo_antes)
    assert esp['processed_dataframe']['y'].iloc[0] == 9.5
    assert len(esp['ediciones']) == 1

    salida = tmp_path / 'salida'
    salida.mkdir()
    monkeypatch.setattr(app.ui.filedialog, 'asksaveasfilename', lambda **k: str(salida / 'Res.xlsx'))
    assert app._on_export() is True
    assert sorted(p.name for p in salida.iterdir()) == ['Res.xlsx', 'Res_Origin.dat']

    # Segunda exportación: pregunta antes de sobrescribir.
    app.mensajes.clear()
    assert app._on_export() is True
    assert any(m[0] == 'askyesno' for m in app.mensajes)


def test_la_carpeta_de_medidas_no_se_modifica(app, tmp_path, monkeypatch):
    carpeta = copiar(tmp_path, 'tabulador_punto.txt', 'espacios.asc')
    antes = {p.name: p.read_bytes() for p in carpeta.iterdir()}
    app.process_folder(str(carpeta))
    monkeypatch.setattr(app.ui.filedialog, 'asksaveasfilename', lambda **k: str(tmp_path / 'R.xlsx'))
    app._on_export()
    assert {p.name: p.read_bytes() for p in carpeta.iterdir()} == antes


def test_no_exporta_encima_de_una_medida(app, tmp_path, monkeypatch):
    carpeta = copiar(tmp_path, 'tabulador_punto.txt')
    # Un archivo de medidas que se llama como la salida de Origin.
    medida = carpeta / 'X_Origin.dat'
    medida.write_bytes(open(fixture('espacios.asc'), 'rb').read())
    app.process_folder(str(carpeta))
    app.loaded_spectra.append({**app.loaded_spectra[0], 'filename': 'otro', 'ruta': str(medida)})
    app._populate_spectra_list()
    contenido = medida.read_bytes()
    monkeypatch.setattr(app.ui.filedialog, 'asksaveasfilename', lambda **k: str(carpeta / 'X.xlsx'))
    assert app._on_export() is False
    assert medida.read_bytes() == contenido
    assert any(m[0] == 'showerror' for m in app.mensajes)


def test_barra_de_la_grafica_y_menus(app, tmp_path):
    """Barra propia de la gráfica (zoom, mover, rueda, ajustar, leyenda) y menús."""
    app.process_folder(str(copiar(tmp_path, 'td_fila_de_tiempos.txt')))
    app.root.update()
    p = app.plotter
    p._modo('zoom')
    assert p._modo_actual() == 'zoom'
    p._modo('mover')     # excluyentes
    assert p._modo_actual() == 'mover'
    assert p._botones['zoom'].cget('style') == 'Herramienta.TButton'
    p._modo('mover')
    assert p._modo_actual() is None

    inicial = p.ax.get_xlim()

    class Evento:
        inaxes, button = p.ax, 'up'
        xdata, ydata = sum(inicial) / 2, sum(p.ax.get_ylim()) / 2
    p._al_girar_rueda(Evento)
    assert p.ax.get_xlim()[1] - p.ax.get_xlim()[0] < inicial[1] - inicial[0]
    p.ajustar_vista()
    assert p.ax.get_xlim() == pytest.approx(inicial)

    p.alternar_leyenda()
    assert p.ax.get_legend() is None
    p.alternar_leyenda()
    assert p.ax.get_legend() is not None

    menu, etiqueta = app._menus_procesado[0]
    assert menu.entrycget(etiqueta, 'state') == 'normal'
    app._ir_a_pestana(1)
    assert app.view_notebook.index('current') == 1
    app.show_load_view()
    assert menu.entrycget(etiqueta, 'state') == 'disabled'


def test_anclas_elegidas_en_la_grafica(app, tmp_path):
    app.process_folder(str(copiar(tmp_path, 'td_fila_de_tiempos.txt')))
    app._show_processing_options('uvvis')
    app.baseline_method.set('anclas')
    app._update_options_visibility()
    p = app.plotter
    app._alternar_elegir_anclas()

    class Clic:
        inaxes, ydata, dblclick = p.ax, 0.2, False

    for x, boton in ((400.3, 1), (401.2, 1), (402.2, 1), (401.9, 3)):
        Clic.xdata, Clic.button = x, boton
        p._al_pulsar(Clic)
    assert app.anclas_var.get() == '400; 401'      # pegadas a X medidas; el clic derecho quita la cercana
    assert len(p._lineas_anclas) == 2
    app._on_apply_processing()
    assert 'anclaje' in app.loaded_spectra[0]['procesado']
    app._show_processing_options('lumi')
    assert p._al_elegir_ancla is None and p._lineas_anclas == []


def test_titulos_de_los_ejes_editables(app, tmp_path):
    app.process_folder(str(copiar(tmp_path, 'td_fila_de_tiempos.txt')))
    p = app.plotter
    assert p.ax.get_xlabel() == 'Wavelength (nm)'
    ventana = p.editar_ejes()
    ventana.destroy()
    p.cambiar_titulos('λ (nm)', 'ε (M$^{-1}$ cm$^{-1}$)')
    assert p.ax.get_ylabel() == 'ε (M$^{-1}$ cm$^{-1}$)'
    # Se mantienen al procesar y redibujar.
    app._show_processing_options('uvvis')
    app.baseline_method.set('min')
    app._on_apply_processing()
    assert (p.ax.get_xlabel(), p.ax.get_ylabel()) == ('λ (nm)', 'ε (M$^{-1}$ cm$^{-1}$)')
    p.cambiar_titulos('', '')                      # vacío = el nombre del archivo
    assert p.ax.get_xlabel() == 'Wavelength (nm)'
    assert p.titulo_valido('a $x') and p.titulo_valido(r'$\frac{$') and not p.titulo_valido('precio \\$5')
    # Un clic sobre el título del eje Y abre el editor con ese campo listo.
    p.canvas.draw()
    caja = p.ax.yaxis.label.get_window_extent(p.canvas.get_renderer())

    class Clic:
        x, y = (caja.x0 + caja.x1) / 2, (caja.y0 + caja.y1) / 2
        inaxes, xdata, ydata, dblclick, button = None, None, None, False, 1
        canvas = p.canvas

    assert p._titulo_bajo_raton(Clic) == 'y'
    abiertas = []
    p.editar_ejes, original = (lambda foco='x': abiertas.append(foco)), p.editar_ejes
    p._al_pulsar(Clic)
    p.editar_ejes = original
    assert abiertas == ['y']
    Clic.x, Clic.y = 1, 1                           # en una esquina: nada
    assert p._titulo_bajo_raton(Clic) is None
    p.cambiar_titulos('Otro', '')
    p.limpiar()                                    # carpeta nueva: vuelven los del archivo
    assert p.titulo_x is None


def test_la_lista_de_espectros_recupera_su_alto(app, tmp_path, monkeypatch):
    # Tras abrir las opciones de UV-Vis, cargar otra carpeta o quitar el tipo
    # dejaba el hueco de las opciones y la lista de espectros comprimida.
    carpeta = copiar(tmp_path, 'crlf.txt')
    monkeypatch.setattr(app.ui.messagebox, 'askokcancel', lambda *a, **k: True)
    monkeypatch.setattr(app, 'on_drop_zone_click', lambda _e: None)
    app.process_folder(str(carpeta))
    app.root.update()
    vacio = app.options_container.winfo_reqheight()
    app._show_processing_options('uvvis')
    app.root.update()
    con_opciones = app.options_container.winfo_reqheight()
    assert con_opciones > vacio + 50
    app._return_to_load_view()
    app.process_folder(str(carpeta))
    app.root.update()
    assert app.options_container.winfo_reqheight() == vacio
    app._show_processing_options('uvvis')
    app.root.update()
    assert app.options_container.winfo_reqheight() == con_opciones   # vuelven a verse enteras
    app._show_processing_options('uvvis')                             # quitar el tipo
    app.root.update()
    assert app.options_container.winfo_reqheight() == vacio
