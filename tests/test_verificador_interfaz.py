"""
Verificación de la barra propia de la gráfica, los menús nativos y el nombre
del proceso en macOS. Necesita pantalla; si Tk no puede abrir una ventana, se
salta. Ningún diálogo se abre de verdad: messagebox y filedialog se parchean.
"""
import os
import re
import shutil
import subprocess
import sys

import pytest

from conftest import RAIZ, fixture

tk = pytest.importorskip('tkinter')

MAC = sys.platform == 'darwin'


# ------------------------------------------------------------------ utilidades

def _parchear_dialogos(monkeypatch, ui, respuesta_salir=None):
    llamadas = []
    for nombre in ('showinfo', 'showwarning', 'showerror'):
        monkeypatch.setattr(ui.messagebox, nombre, lambda *a, _n=nombre, **k: llamadas.append(_n))
    monkeypatch.setattr(ui.messagebox, 'askyesno', lambda *a, **k: llamadas.append('askyesno') or True)
    monkeypatch.setattr(ui.messagebox, 'askokcancel', lambda *a, **k: llamadas.append('askokcancel') or False)
    monkeypatch.setattr(ui.messagebox, 'askyesnocancel',
                        lambda *a, **k: llamadas.append('askyesnocancel') or respuesta_salir)
    monkeypatch.setattr(ui.filedialog, 'askdirectory', lambda **k: llamadas.append('askdirectory') or '')
    monkeypatch.setattr(ui.filedialog, 'asksaveasfilename', lambda **k: llamadas.append('asksave') or '')
    return llamadas


def _crear_app(monkeypatch):
    try:
        from tkinterdnd2 import TkinterDnD
        root = TkinterDnD.Tk()
    except Exception as e:   # sin pantalla o sin tkdnd
        pytest.skip(f"No se puede abrir Tk: {e}")
    root.withdraw()
    import src.ui as ui
    llamadas = _parchear_dialogos(monkeypatch, ui)
    app = ui.MainAppWindow(root)
    monkeypatch.setattr(app, '_mostrar_informe_lectura', lambda *a, **k: llamadas.append('informe'))
    monkeypatch.setattr(app, '_preguntar_decimal_origin', lambda: ',')
    app.llamadas = llamadas
    app.ui = ui
    return app


@pytest.fixture
def app(monkeypatch):
    aplicacion = _crear_app(monkeypatch)
    yield aplicacion
    try:
        aplicacion.root.destroy()
    except tk.TclError:
        pass   # la propia prueba ya cerró la ventana


def carpeta_con(tmp_path, *nombres, sub='medidas'):
    carpeta = tmp_path / sub
    carpeta.mkdir()
    for n in nombres:
        shutil.copy(fixture(n), carpeta / n)
    return str(carpeta)


def pulsar(root, secuencia):
    """Ejecuta el manejador enlazado con bind_all (sin depender del foco)."""
    script = root.bind_all(secuencia)
    if not script:
        return 'SIN ENLACE'
    orden = re.search(r'\[(\S+)', script).group(1)
    return root.tk.call(orden, *(['0'] * len(root._subst_format)))


MOD = 'Mod1' if MAC else 'Control'


def evento_raton(p, nombre, xdata, ydata, boton=1, dblclick=False, step=0, arrastrando=False):
    from matplotlib.backend_bases import MouseButton, MouseEvent
    x, y = p.ax.transData.transform((xdata, ydata))
    extra = {'buttons': {MouseButton.LEFT}} if arrastrando else {}
    ev = MouseEvent(nombre, p.canvas, x, y, button=boton, dblclick=dblclick, step=step, **extra)
    p.canvas.callbacks.process(nombre, ev)
    return ev


def limites_de_datos(lineas):
    xs = [v for l in lineas for v in l.get_xdata()]
    ys = [v for l in lineas for v in l.get_ydata()]
    return min(xs), max(xs), min(ys), max(ys)


# ------------------------------------------------------------------ atajos y menús

def test_cmd_clic_no_cambia_de_pestana(app, tmp_path):
    """⌘1/⌘2 (Ctrl+1/Ctrl+2) se enlazan como <Mod-1>, que Tk entiende como
    Mod+clic del botón 1 del ratón: un ⌘-clic o Ctrl-clic en la tabla salta
    a la pestaña Gráfico."""
    app.process_folder(carpeta_con(tmp_path, 'varias_y.txt'))
    app.root.update()
    app.view_notebook.select(1)
    app.root.update()
    modificador = 'Command' if MAC else 'Control'
    app.data_table.event_generate(f'<{modificador}-Button-1>', x=5, y=5, when='now')
    app.root.update()
    assert app.view_notebook.index('current') == 1


def test_atajos_de_pestana_son_teclas(app):
    enlaces = app.root.bind_all()
    assert not [e for e in enlaces if re.search(rf'<{MOD}-Button-\d>', e)], enlaces
    assert f'<{MOD}-Key-1>' in enlaces and f'<{MOD}-Key-2>' in enlaces, enlaces


def test_atajos_en_vista_de_carga_no_hacen_nada_peligroso(app):
    for letra in 'eElL0':
        assert pulsar(app.root, f'<{MOD}-Key-{letra}>') == 'break'
    assert app.llamadas == []          # ni exportar, ni avisos, ni nada
    assert app.plotter is None         # ni siquiera se crea la vista de procesado
    assert pulsar(app.root, f'<{MOD}-Key-o>') == 'break'
    assert app.llamadas == ['askdirectory']


def test_entradas_de_menu_desactivadas_en_vista_de_carga(app, tmp_path):
    for menu, etiqueta in app._menus_procesado:
        assert menu.entrycget(etiqueta, 'state') == 'disabled', etiqueta
    app.process_folder(carpeta_con(tmp_path, 'varias_y.txt'))
    for menu, etiqueta in app._menus_procesado:
        assert menu.entrycget(etiqueta, 'state') == 'normal', etiqueta
    # Las entradas desactivadas existen: el índice por etiqueta no cae en otra.
    for menu, etiqueta in app._menus_procesado:
        assert menu.entrycget(etiqueta, 'label') == etiqueta


def test_exportar_con_atajo_sin_cambios_no_escribe_si_se_cancela(app, tmp_path):
    app.process_folder(carpeta_con(tmp_path, 'varias_y.txt'))
    assert pulsar(app.root, f'<{MOD}-Key-e>') == 'break'
    assert 'asksave' in app.llamadas


@pytest.mark.skipif(not MAC, reason="tk::mac::Quit solo existe en macOS")
def test_cmd_q_con_cambios_pregunta_y_cancelar_no_cierra(app, tmp_path):
    app.process_folder(carpeta_con(tmp_path, 'varias_y.txt'))
    app._show_processing_options('uvvis')
    app.baseline_method.set('min')
    app._on_apply_processing()
    assert app.processing_applied
    app.llamadas.clear()
    app.root.tk.eval('::tk::mac::Quit')      # askyesnocancel parcheado -> None (Cancelar)
    assert app.llamadas == ['askyesnocancel']
    assert app.root.winfo_exists()


@pytest.mark.skipif(not MAC, reason="tk::mac::Quit solo existe en macOS")
def test_cmd_q_sin_cambios_cierra(app):
    app.root.tk.eval('::tk::mac::Quit')
    with pytest.raises(tk.TclError):
        app.root.winfo_exists()


def test_menus_en_windows(monkeypatch, tmp_path):
    """Revisión lógica de la rama de Windows: sin menús 'apple'/'window', sin
    tk::mac, atajos con Control y Salir en Archivo que pregunta."""
    import src.ui as ui
    monkeypatch.setattr(ui.sys, 'platform', 'win32')
    creadas = []
    try:
        from tkinterdnd2 import TkinterDnD
        root = TkinterDnD.Tk()
    except Exception as e:
        pytest.skip(f"No se puede abrir Tk: {e}")
    root.withdraw()
    monkeypatch.setattr(root, 'createcommand', lambda nombre, *a: creadas.append(nombre))
    monkeypatch.setattr(root, 'iconbitmap', lambda *a, **k: None)
    llamadas = _parchear_dialogos(monkeypatch, ui, respuesta_salir=None)
    try:
        app = ui.MainAppWindow(root)
        monkeypatch.setattr(ui.sys, 'platform', sys.platform)
        assert not [c for c in creadas if c.startswith('tk::mac')]
        nombres = [str(m) for m in root.winfo_children() if isinstance(m, tk.Menu)]
        barra = app.menu_bar
        etiquetas = [barra.entrycget(i, 'label') for i in range(barra.index('end') + 1)]
        assert etiquetas == ['Archivo', 'Ver', 'Ayuda']
        assert not any(n.endswith('.apple') or n.endswith('.window') for n in nombres)
        enlaces = root.bind_all()
        assert '<Control-Key-o>' in enlaces and '<Control-Key-q>' in enlaces
        assert not [e for e in enlaces if 'Mod1' in e]
        archivo = root.nametowidget(barra.entrycget(0, 'menu'))
        assert archivo.entrycget('Salir', 'accelerator') == 'Ctrl+Q'

        app.process_folder(carpeta_con(tmp_path, 'varias_y.txt'))
        app.processing_applied = True
        llamadas.clear()
        assert pulsar(root, '<Control-Key-q>') == 'break'
        assert llamadas == ['askyesnocancel']
        assert root.winfo_exists()
        archivo.invoke('Salir')
        assert llamadas == ['askyesnocancel'] * 2
        assert root.winfo_exists()
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass


# ------------------------------------------------------------------ gráfica

def _con_procesado(app, tmp_path, *nombres):
    app.process_folder(carpeta_con(tmp_path, *nombres))
    app.root.update()
    return app.plotter


def test_ajustar_respeta_ocultos_y_todos_ocultos_no_rompe(app, tmp_path):
    p = _con_procesado(app, tmp_path, 'varias_y.txt', 'tabulador_punto.txt')
    nombres = list(app.spectra_vars)
    # Ocultar todos menos el primero.
    for n in nombres[1:]:
        app.spectra_vars[n].set(False)
    app._update_full_plot_visibility()
    p.ajustar_vista()
    x0, x1, y0, y1 = limites_de_datos([p.plotted_lines[nombres[0]]])
    vx0, vx1 = sorted(p.ax.get_xlim())
    vy0, vy1 = sorted(p.ax.get_ylim())
    assert vx0 <= x0 and vx1 >= x1 and vy0 <= y0 and vy1 >= y1
    # Margen normal (5 %), no el rango de los ocultos.
    assert (vy1 - vy0) <= (y1 - y0) * 1.2 + 1e-12

    for n in nombres:
        app.spectra_vars[n].set(False)
    app._update_full_plot_visibility()
    p.ajustar_vista()   # no debe lanzar
    assert all(map(lambda v: v == v, p.ax.get_xlim()))   # sin NaN


def test_rueda_zoom_y_mover_tras_redibujar(app, tmp_path):
    p = _con_procesado(app, tmp_path, 'varias_y.txt')
    xs = p.ax.get_xlim()
    cx, cy = sum(xs) / 2, sum(p.ax.get_ylim()) / 2
    evento_raton(p, 'scroll_event', cx, cy, boton='up', step=1)
    assert (p.ax.get_xlim()[1] - p.ax.get_xlim()[0]) < (xs[1] - xs[0])

    # Aplicar procesado: la vista nueva encuadra los datos (no se queda el zoom).
    app._show_processing_options('uvvis')
    app.baseline_method.set('min')
    app._on_apply_processing()
    lineas = [l for l in p.plotted_lines.values() if l.get_visible()]
    x0, x1, _y0, _y1 = limites_de_datos(lineas)
    vx0, vx1 = sorted(p.ax.get_xlim())
    assert vx0 <= x0 and vx1 >= x1

    # La rueda sigue funcionando sobre los ejes nuevos.
    antes = p.ax.get_xlim()
    evento_raton(p, 'scroll_event', sum(antes) / 2, sum(p.ax.get_ylim()) / 2, boton='down', step=-1)
    assert (p.ax.get_xlim()[1] - p.ax.get_xlim()[0]) > (antes[1] - antes[0])

    # Zoom con rectángulo tras restablecer.
    app._on_reset_processing()
    p._modo('zoom')
    (a, b), (c, d) = p.ax.get_xlim(), p.ax.get_ylim()
    evento_raton(p, 'button_press_event', a + (b - a) * 0.25, c + (d - c) * 0.25)
    evento_raton(p, 'motion_notify_event', a + (b - a) * 0.5, c + (d - c) * 0.5, arrastrando=True)
    evento_raton(p, 'button_release_event', a + (b - a) * 0.5, c + (d - c) * 0.5)
    nx = p.ax.get_xlim()
    assert nx[0] == pytest.approx(a + (b - a) * 0.25, rel=1e-2, abs=1e-6)
    assert nx[1] == pytest.approx(a + (b - a) * 0.5, rel=1e-2, abs=1e-6)
    # Doble clic en modo zoom no ajusta (lo descarta a propósito).
    evento_raton(p, 'button_press_event', sum(nx) / 2, sum(p.ax.get_ylim()) / 2, dblclick=True)
    p._modo('zoom')
    assert p._modo_actual() is None
    evento_raton(p, 'button_press_event', sum(nx) / 2, sum(p.ax.get_ylim()) / 2, dblclick=True)
    assert p.ax.get_xlim() == pytest.approx((a, b))

    # Mover tras cargar otra carpeta.
    app.processing_applied = False
    app._return_to_load_view()
    app.process_folder(carpeta_con(tmp_path, 'tabulador_punto.txt', sub='otra'))
    app.root.update()
    p._modo('mover')
    assert p._modo_actual() == 'mover'
    (a, b), (c, d) = p.ax.get_xlim(), p.ax.get_ylim()
    evento_raton(p, 'button_press_event', (a + b) / 2, (c + d) / 2)
    evento_raton(p, 'motion_notify_event', (a + b) / 2 + (b - a) * 0.1, (c + d) / 2, arrastrando=True)
    evento_raton(p, 'button_release_event', (a + b) / 2 + (b - a) * 0.1, (c + d) / 2)
    assert p.ax.get_xlim()[0] == pytest.approx(a - (b - a) * 0.1, rel=1e-2, abs=1e-6)
    p._modo('mover')
    assert p._modo_actual() is None


def test_leyenda_oculta_sigue_oculta(app, tmp_path):
    p = _con_procesado(app, tmp_path, 'varias_y.txt')
    assert p.ax.get_legend() is not None
    pulsar(app.root, f'<{MOD}-Key-l>')
    assert p.ax.get_legend() is None
    assert p._botones['leyenda'].cget('style') == 'Herramienta.TButton'

    nombre = next(iter(app.spectra_vars))
    app.spectra_vars[nombre].set(False)
    app._update_full_plot_visibility()
    assert p.ax.get_legend() is None
    app._update_single_line_visibility(nombre)
    assert p.ax.get_legend() is None

    app._show_processing_options('uvvis')
    app.baseline_method.set('min')
    app._on_apply_processing()
    assert p.ax.get_legend() is None
    app._on_reset_processing()
    assert p.ax.get_legend() is None

    app._return_to_load_view()
    app.process_folder(carpeta_con(tmp_path, 'tabulador_punto.txt', sub='otra'))
    assert p.ax.get_legend() is None
    assert p._botones['leyenda'].cget('style') == 'Herramienta.TButton'

    pulsar(app.root, f'<{MOD}-Key-L>')   # con Bloq Mayús también
    assert p.ax.get_legend() is not None


def test_coordenadas_se_limpian_fuera_de_ejes(app, tmp_path):
    p = _con_procesado(app, tmp_path, 'varias_y.txt')
    evento_raton(p, 'motion_notify_event', *[sum(p.ax.get_xlim()) / 2, sum(p.ax.get_ylim()) / 2])
    assert p.coordenadas.get().startswith('x = ')
    from matplotlib.backend_bases import MouseEvent
    p.canvas.callbacks.process('motion_notify_event', MouseEvent('motion_notify_event', p.canvas, 1, 1))
    assert p.coordenadas.get() == ''


def test_guardar_imagen_usa_dialogo_que_pregunta_antes_de_sobrescribir(app, tmp_path, monkeypatch):
    p = _con_procesado(app, tmp_path, 'varias_y.txt')
    import matplotlib.backends._backend_tk as btk
    boton = [w for w in p._botones['ajustar'].master.winfo_children()
             if isinstance(w, tk.ttk.Button) and w.cget('text').startswith('Guardar')]
    assert len(boton) == 1

    argumentos = []
    destino = tmp_path / 'figura.png'
    monkeypatch.setattr(btk.tkinter.filedialog, 'asksaveasfilename',
                        lambda **k: argumentos.append(k) or str(destino))
    errores = []
    monkeypatch.setattr(btk.tkinter.messagebox, 'showerror', lambda *a, **k: errores.append(a))
    boton[0].invoke()
    assert destino.exists() and destino.stat().st_size > 0
    # Tk pregunta antes de sobrescribir salvo que se pida lo contrario.
    assert argumentos[0].get('confirmoverwrite', True) is True

    # Aunque se eligiera un archivo de medidas, matplotlib rechaza el formato
    # antes de abrirlo: el archivo no cambia.
    medida = tmp_path / 'medidas' / 'varias_y.txt'
    contenido = medida.read_bytes()
    monkeypatch.setattr(btk.tkinter.filedialog, 'asksaveasfilename', lambda **k: str(medida))
    boton[0].invoke()
    assert medida.read_bytes() == contenido
    assert errores


# ------------------------------------------------------------------ nombre en macOS

def _ejecutar(codigo):
    return subprocess.run([sys.executable, '-c', codigo], cwd=RAIZ, capture_output=True,
                          text=True, timeout=60)


@pytest.mark.skipif(not MAC, reason="solo macOS")
def test_poner_nombre_dos_veces_y_tras_tk_no_aborta():
    r = _ejecutar(
        "from src.nombre_mac import poner_nombre\n"
        "print(poner_nombre('Spectra Converter'), poner_nombre('Spectra Converter'), poner_nombre('Ñandú'))\n"
        "import tkinter; t = tkinter.Tk(); t.withdraw()\n"
        "print(poner_nombre('Otra vez'))\n"
        "t.destroy()\n")
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == ['True', 'True', 'True', 'True']


def test_poner_nombre_no_hace_nada_empaquetada_ni_fuera_de_mac():
    r = _ejecutar(
        "import sys, ctypes\n"
        "from src import nombre_mac\n"
        "def prohibido(*a, **k): raise AssertionError('no debe cargar librerías')\n"
        "ctypes.cdll.LoadLibrary = prohibido\n"
        "sys.frozen = True\n"
        "print(nombre_mac.poner_nombre('X'))\n"
        "del sys.frozen\n"
        "sys.platform = 'win32'\n"
        "print(nombre_mac.poner_nombre('X'))\n")
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == ['False', 'False']


def test_poner_nombre_si_falla_ctypes_devuelve_false():
    r = _ejecutar(
        "import sys, ctypes\n"
        "sys.platform = 'darwin'\n"
        "from src import nombre_mac\n"
        "def falla(*a, **k): raise OSError('sin libobjc')\n"
        "ctypes.cdll.LoadLibrary = falla\n"
        "print(nombre_mac.poner_nombre('X'))\n")
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == ['False']


def test_main_llama_a_poner_nombre_antes_de_crear_tk():
    texto = open(os.path.join(RAIZ, 'main.py'), encoding='utf-8').read()
    cuerpo = texto[texto.index('def main():'):]
    assert cuerpo.index('poner_nombre(') < cuerpo.index('TkinterDnD.Tk()')
