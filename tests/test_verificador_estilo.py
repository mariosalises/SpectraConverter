"""
Verificador: acabado de la gráfica estilo Origin (marco negro cerrado, marcas
hacia fuera con menores, sin rejilla, colores de Origin, Arial) y que se
mantiene al redibujar, procesar, ocultar, limpiar, volver a cargar y guardar.
"""
import io
import logging
import subprocess
import sys
import warnings

import numpy as np
import pandas as pd
import pytest

from conftest import RAIZ
from src.tema import COLORES_SERIES, FUENTES_GRAFICA


def _texto(x, y):
    return "nm\tAbs\n" + "\n".join(f"{a}\t{b}" for a, b in zip(x, y)) + "\n"


@pytest.fixture
def app(monkeypatch, tmp_path):
    try:
        from tkinterdnd2 import TkinterDnD
        root = TkinterDnD.Tk()
    except Exception as e:
        pytest.skip(f"No se puede abrir Tk: {e}")
    root.withdraw()
    import src.ui as ui
    mensajes = []
    for nombre in ('showinfo', 'showwarning', 'showerror'):
        monkeypatch.setattr(ui.messagebox, nombre, lambda *a, _n=nombre, **k: mensajes.append((_n, a)))
    monkeypatch.setattr(ui.messagebox, 'askyesno', lambda *a, **k: True)
    monkeypatch.setattr(ui.messagebox, 'askokcancel', lambda *a, **k: True)
    monkeypatch.setattr(ui.filedialog, 'askdirectory', lambda **k: '')
    aplicacion = ui.MainAppWindow(root)
    monkeypatch.setattr(aplicacion, '_mostrar_informe_lectura', lambda *a, **k: None)
    aplicacion.mensajes = mensajes
    carpeta = tmp_path / 'medidas'
    carpeta.mkdir()
    x = np.linspace(200, 800, 61)
    for i in range(18):
        (carpeta / f's{i:02d}.txt').write_text(_texto(x, np.sin(x / 50 + i) + 0.1 * i + 2))
    aplicacion.carpeta = carpeta
    aplicacion.process_folder(str(carpeta))
    root.update()
    yield aplicacion
    root.destroy()


def comprobar_estilo(p):
    ax = p.ax
    for lado in ('top', 'right', 'left', 'bottom'):
        assert ax.spines[lado].get_visible()
        assert ax.spines[lado].get_edgecolor()[:3] == (0, 0, 0)
    assert not any(l.get_visible() for l in ax.get_xgridlines() + ax.get_ygridlines())
    assert type(ax.xaxis.get_minor_locator()).__name__ == 'AutoMinorLocator'
    assert type(ax.yaxis.get_minor_locator()).__name__ == 'AutoMinorLocator'
    assert ax.get_facecolor()[:3] == (1, 1, 1)
    t = ax.xaxis.majorTicks[0]
    assert t._tickdir == 'out' and t.tick1line.get_visible() and not t.tick2line.get_visible()
    assert not ax.yaxis.majorTicks[0].tick2line.get_visible()
    assert 'crudo' not in ax.get_ylabel() and 'procesado' not in ax.get_ylabel()


def test_estilo_sobrevive_a_todo_el_recorrido(app):
    p = app.plotter
    comprobar_estilo(p)
    assert p.ax.margins() == (0, 0.05)
    assert p.vista.get() == "Datos crudos"
    p.ajustar_vista()
    comprobar_estilo(p)
    assert p.ax.get_xlim() == (200, 800)

    nombres = list(p.plotted_lines)
    for n in nombres[:17]:
        app.plotter.toggle_spectrum_visibility(n, False)
    p.redraw_legend_and_canvas()
    p.ajustar_vista()
    comprobar_estilo(p)
    assert len(p.ax.get_legend().get_texts()) == 1
    for n in nombres[:17]:
        app.plotter.toggle_spectrum_visibility(n, True)
    p.redraw_legend_and_canvas()

    app._show_processing_options('uvvis')
    app.baseline_method.set('min')
    app._update_options_visibility()
    app._on_apply_processing()
    assert not [m for m in app.mensajes if m[0] != 'showinfo']
    assert p.vista.get() == "Datos procesados"
    comprobar_estilo(p)
    assert p.ax.get_ylim()[0] < 0 < p.ax.get_ylim()[1]   # el mínimo restado queda dentro, con margen

    p.alternar_leyenda()
    assert p.ax.get_legend() is None
    p.alternar_leyenda()
    leyenda = p.ax.get_legend()
    assert leyenda.get_frame_on() and leyenda.get_frame().get_edgecolor()[:3] == (0, 0, 0)

    p.limpiar()
    comprobar_estilo(p)
    assert p.vista.get() == ""
    app.process_folder(str(app.carpeta))
    app.root.update() if hasattr(app, 'root') else None
    assert app.plotter is p
    comprobar_estilo(p)
    assert p.vista.get() == "Datos crudos"
    assert p.ax.margins() == (0, 0.05)


def test_mas_de_15_espectros_repiten_colores_y_la_leyenda_avisa(app):
    p = app.plotter
    colores = [l.get_color() for l in p.plotted_lines.values()]
    assert len(colores) == 18
    assert colores[:15] == COLORES_SERIES
    assert colores[15:] == COLORES_SERIES[:3]
    leyenda = p.ax.get_legend()
    assert len(leyenda.get_texts()) == 15
    assert leyenda.get_title().get_text() == "3 más sin mostrar"


def test_zoom_rueda_y_ajustar_con_margenes(app):
    p = app.plotter
    y0, y1 = p.ax.get_ylim()
    datos = np.concatenate([l.get_ydata() for l in p.plotted_lines.values()])
    rango = datos.max() - datos.min()
    assert y0 == pytest.approx(datos.min() - 0.05 * rango)
    assert y1 == pytest.approx(datos.max() + 0.05 * rango)
    p._zoom_en(500, 2.5, 1 / 1.2)
    assert p.ax.get_xlim() == pytest.approx((250, 750))
    p._zoom_en(500, 2.5, 1.2 * 1.2)
    assert p.ax.get_xlim() == pytest.approx((140, 860))   # con la rueda se puede salir del espectro
    p.ajustar_vista()
    assert p.ax.get_xlim() == (200, 800)
    assert p.ax.get_ylim() == pytest.approx((y0, y1))


@pytest.mark.parametrize('ext', ['png', 'pdf', 'svg'])
def test_guardar_imagen_con_estilo_y_sin_crudo(app, monkeypatch, tmp_path, ext):
    import src.data_plotter as dp
    p = app.plotter
    ruta = tmp_path / f'grafica.{ext}'
    monkeypatch.setattr(dp.filedialog, 'asksaveasfilename', lambda **k: str(ruta))
    vistos = []
    monkeypatch.setattr(dp.messagebox, 'showerror', lambda *a, **k: vistos.append(a))
    p.guardar_imagen()
    assert not vistos
    assert ruta.stat().st_size > 1000
    comprobar_estilo(p)
    if ext == 'svg':
        svg = ruta.read_text().lower()
        assert 'crudo' not in svg and 'procesado' not in svg
        assert 'arial' in svg or 'helvetica' in svg or 'dejavu' in svg
    if ext == 'pdf':
        datos = ruta.read_bytes()
        assert b'Arial' in datos or b'Helvetica' in datos or b'DejaVu' in datos


@pytest.mark.parametrize('x, y', [
    ([500.0], [0.3]),                     # un solo punto
    ([500.0, 500.0, 500.0], [0.1, 0.2, 0.3]),   # X constante
    ([200.0, 500.0, 800.0], [0.3, 0.3, 0.3]),   # Y constante
    ([200.0, 500.0, 800.0], [0.0, 0.0, 0.0]),   # Y constante cero
])
def test_ejes_degenerados_sin_errores_ni_avisos(app, tmp_path, x, y):
    p = app.plotter
    base = app.loaded_spectra[0]
    espectro = {'filename': 'raro.txt', 'x_col': base['x_col'], 'y_col': base['y_col'],
                'dataframe': pd.DataFrame({'x': x, 'y': y}), 'processed_dataframe': None}
    registro = io.StringIO()
    manejador = logging.StreamHandler(registro)
    logging.getLogger('matplotlib').addHandler(manejador)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error')
            p.plot_spectra([espectro])
            p.ajustar_vista()
            p._zoom_en(x[0], y[0], 1 / 1.2)
            p.ajustar_vista()
            p.canvas.draw()
            for ext in ('png', 'pdf', 'svg'):
                p.fig.savefig(tmp_path / f'g.{ext}', dpi=100, bbox_inches='tight')
    finally:
        logging.getLogger('matplotlib').removeHandler(manejador)
    assert registro.getvalue() == ""
    assert all(np.isfinite(p.ax.get_xlim())) and all(np.isfinite(p.ax.get_ylim()))
    assert p.ax.get_xlim()[0] < p.ax.get_xlim()[1] and p.ax.get_ylim()[0] < p.ax.get_ylim()[1]
    comprobar_estilo(p)


def test_cadena_de_fuentes():
    import matplotlib
    import src.data_plotter  # noqa: F401  (aplica los rcParams)
    assert FUENTES_GRAFICA[-1] == 'DejaVu Sans'   # la que trae matplotlib: siempre está
    assert matplotlib.rcParams['font.sans-serif'][:len(FUENTES_GRAFICA)] == FUENTES_GRAFICA
    assert matplotlib.rcParams['font.family'] == ['sans-serif']


_SONDA_FUENTES = r"""
import io, logging, sys
sys.path.insert(0, {raiz!r})
registro = io.StringIO()
logging.getLogger('matplotlib').addHandler(logging.StreamHandler(registro))
import matplotlib
matplotlib.use('Agg')
from matplotlib import font_manager as fm
quitar = {quitar!r}
fm.fontManager.ttflist = [f for f in fm.fontManager.ttflist if f.name not in quitar]
import src.data_plotter
from matplotlib.figure import Figure
from src.tema import estilo_grafica
fig = Figure()
ax = fig.add_subplot()
estilo_grafica(ax, fig)
ax.plot([200, 800], [-1, 2], label={etiqueta!r})
ax.set_xlabel('Longitud de onda (nm)')
ax.set_ylabel('Abs')
ax.legend()
for formato in ('png', 'pdf', 'svg'):
    fig.savefig(io.BytesIO(), format=formato)
print(repr(registro.getvalue()))
"""


def _avisos_de_fuentes(quitar, etiqueta):
    codigo = _SONDA_FUENTES.format(raiz=RAIZ, quitar=list(quitar), etiqueta=etiqueta)
    r = subprocess.run([sys.executable, '-c', codigo], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


@pytest.mark.parametrize('quitar', [[], ['Arial'], ['Arial', 'Helvetica']])
def test_sin_avisos_de_fuentes_texto_normal(quitar):
    # En macOS, y simulando un sistema sin Arial (o sin Arial ni Helvetica).
    assert _avisos_de_fuentes(quitar, 'muestra_1.txt') == "''"


@pytest.mark.parametrize('quitar', [[], ['Arial']])
def test_sin_avisos_de_fuentes_con_dolares_en_el_nombre(quitar):
    # Un archivo llamado «pico $x^2$.txt» hace que la leyenda use mathtext. Con
    # mathtext.fontset='custom' matplotlib busca también la fuente «cursive»
    # (en macOS, Apple Chancery) y avisa; sin Arial avisa además de que falta.
    assert _avisos_de_fuentes(quitar, 'pico $x^2$.txt') == "''"
