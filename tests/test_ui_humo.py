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
