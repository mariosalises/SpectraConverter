"""
Verificador: línea base por puntos de anclaje (rectas o spline cúbica natural)
y su elección con el ratón en la gráfica.

Los valores esperados están calculados a mano en los comentarios.
"""
import numpy as np
import pandas as pd
import pytest

from src.data_processor import ErrorProcesado, describir_procesado, process_spectrum


def proc(x, y, anclas, modo='lineal'):
    df = pd.DataFrame({'x': [float(v) for v in x], 'y': [float(v) for v in y]})
    return process_spectrum(df, {'method': 'anclas', 'params': {'anclas': anclas, 'modo': modo}})


# Barrido 800 -> 200 nm (orden del archivo) con una banda hacia 400 nm.
X = [800, 700, 600, 500, 400, 300, 200]
Y = [0.10, 0.12, 0.15, 0.50, 0.90, 0.40, 0.30]


# ---------------------------------------------------------------- rectas

def test_dos_anclas_interiores_recta_y_prolongacion():
    # (700, 0.12) y (300, 0.40): pendiente -0.0007 por nm.
    # 800 -> base 0.05; 600 -> 0.19; 500 -> 0.26; 400 -> 0.33; 200 -> 0.47
    r = proc(X, Y, [700, 300])
    assert r['y'].tolist() == pytest.approx([0.05, 0.0, -0.04, 0.24, 0.57, 0.0, -0.17], abs=1e-15)
    assert r['x'].tolist() == X


def test_anclas_desordenadas_y_repetidas_dan_lo_mismo():
    a = proc(X, Y, [800, 300, 700]).y.tolist()
    b = proc(X, Y, [300, 700, 700.0, 800, 300]).y.tolist()
    assert a == b
    # Tramos: 800-700 (0.10 -> 0.12), 700-300 (0.12 -> 0.40), por debajo de 300 la pendiente -0.0007.
    assert a == pytest.approx([0.0, 0.0, -0.04, 0.24, 0.57, 0.0, -0.17], abs=1e-15)


def test_anclas_en_los_extremos_exactos_y_x_ascendente():
    # 800 (0.10), 500 (0.50), 200 (0.30): 700 -> 0.10 + 0.4/3 ; 400 -> 0.50 - 0.2/3
    asc = proc(X[::-1], Y[::-1], [200, 500, 800])
    desc = proc(X, Y, [200, 500, 800])
    esperado = [0.0, 0.12 - (0.10 + 0.4 / 3), 0.15 - (0.10 + 0.8 / 3), 0.0,
                0.90 - (0.50 - 0.2 / 3), 0.40 - (0.50 - 0.4 / 3), 0.0]
    assert desc['y'].tolist() == pytest.approx(esperado, abs=1e-15)
    assert asc['y'].tolist() == pytest.approx(esperado[::-1], abs=1e-15)
    assert asc['x'].tolist() == X[::-1]


def test_ancla_interpolada_entre_puntos():
    # 650 entre (700, 0.12) y (600, 0.15) -> 0.135 ; 250 entre (300, 0.4) y (200, 0.3) -> 0.35
    # Recta: pendiente (0.35 - 0.135)/(250 - 650) = -0.0005375
    r = proc(X, Y, [650, 250])
    base = [0.135 - 0.0005375 * (x - 650) for x in X]
    assert r['y'].tolist() == pytest.approx([y - b for y, b in zip(Y, base)], abs=1e-15)


def test_x_repetida_en_el_ancla_usa_la_media_sin_depender_del_orden():
    a = proc([800, 700, 700, 600], [0.1, 0.2, 0.4, 0.5], [700, 600]).y.tolist()
    b = proc([800, 700, 700, 600], [0.1, 0.4, 0.2, 0.5], [700, 600]).y.tolist()
    # En 700 la media es 0.3; recta (700, 0.3)-(600, 0.5): en 800 -> 0.1
    assert a == pytest.approx([0.0, -0.1, 0.1, 0.0], abs=1e-15)
    assert b == pytest.approx([0.0, 0.1, -0.1, 0.0], abs=1e-15)


def test_x_entera():
    r = process_spectrum(pd.DataFrame({'x': [3, 2, 1], 'y': [5, 7, 9]}),
                         {'method': 'anclas', 'params': {'anclas': [1, 3]}})
    assert r['y'].tolist() == [0, 0, 0]


@pytest.mark.parametrize('anclas', [[900, 300], [300, 199.999], [500]])
def test_anclas_imposibles_dan_error(anclas):
    with pytest.raises(ErrorProcesado):
        proc(X, Y, anclas)


def test_dos_anclas_iguales_no_valen():
    with pytest.raises(ErrorProcesado, match="dos puntos"):
        proc(X, Y, [300, 300.0])


def test_el_original_no_cambia():
    df = pd.DataFrame({'x': [float(v) for v in X], 'y': Y})
    copia = df.copy()
    process_spectrum(df, {'method': 'anclas', 'params': {'anclas': [700, 300], 'modo': 'spline'}})
    pd.testing.assert_frame_equal(df, copia)


# ---------------------------------------------------------------- spline

def test_spline_natural_tres_anclas_calculada_a_mano():
    # Anclas (200, 0.30), (600, 0.15), (800, 0.10). Spline natural: M0 = M2 = 0,
    # 2(400 + 200) M1 = 6[(-0.05/200) - (-0.15/400)] -> M1 = 6.25e-7.
    # S(x) = recta - h²/6 · (t - t³) · M1 en [200, 600] (h = 400, t desde 200)
    #   300: 0.2625 - 0.00390625 = 0.25859375 ; 400: 0.225 - 0.00625 = 0.21875
    #   500: 0.1875 - 0.00546875 = 0.18203125
    # en [600, 800] (h = 200, s = 1 - t): 700 -> 0.125 - 0.0015625 = 0.1234375
    r = proc(X, Y, [800, 600, 200], modo='spline')
    base = [0.10, 0.1234375, 0.15, 0.18203125, 0.21875, 0.25859375, 0.30]
    assert r['y'].tolist() == pytest.approx([y - b for y, b in zip(Y, base)], abs=1e-15)


def test_spline_con_dos_anclas_es_la_recta():
    assert proc(X, Y, [700, 300], 'spline').y.tolist() == proc(X, Y, [700, 300]).y.tolist()


def test_spline_fuera_de_las_anclas_sigue_en_recta_tangente():
    x = np.arange(800.0, 199.0, -25.0)
    y = 0.05 + 2e9 / x ** 4
    r = proc(x, y, [650, 500, 400], 'spline')
    base = y - r['y'].to_numpy()
    fuera_alto, fuera_bajo = base[x >= 650], base[x <= 400]
    # Recta: segundas diferencias nulas a ambos lados.
    assert np.abs(np.diff(fuera_alto, 2)).max() < 1e-12
    assert np.abs(np.diff(fuera_bajo, 2)).max() < 1e-12
    # Tangente en el extremo: la pendiente fuera coincide con la de la spline justo dentro.
    from scipy.interpolate import CubicSpline
    cs = CubicSpline([400, 500, 650], [float(np.interp(a, x[::-1], y[::-1])) for a in (400, 500, 650)],
                     bc_type='natural')
    assert (fuera_alto[0] - fuera_alto[1]) / 25 == pytest.approx(float(cs(650, 1)), rel=1e-9)
    assert (fuera_bajo[-2] - fuera_bajo[-1]) / 25 == pytest.approx(float(cs(400, 1)), rel=1e-9)


def test_descripciones():
    d = describir_procesado({'method': 'anclas', 'params': {'anclas': [700.0, 300.0, 700], 'modo': 'spline'}})
    assert d == "línea base por puntos de anclaje en x = 300, 700 (unidos con rectas)"
    d = describir_procesado({'method': 'anclas', 'params': {'anclas': [700.5, 300, 500], 'modo': 'spline'}})
    assert d == "línea base por puntos de anclaje en x = 300, 500, 700.5 (unidos con spline cúbica)"


# ---------------------------------------------------------------- interfaz

tk = pytest.importorskip('tkinter')


def _texto(x, y):
    return "nm\tAbs\n" + "\n".join(f"{a}\t{b}" for a, b in zip(x, y)) + "\n"


X_B = [650, 550, 450, 350, 250]
Y_B = [0.2, 0.3, 0.6, 0.4, 0.3]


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
    (carpeta / 'a.txt').write_text(_texto(X, Y))
    (carpeta / 'b.txt').write_text(_texto(X_B, Y_B))
    aplicacion.carpeta = carpeta
    aplicacion.process_folder(str(carpeta))
    aplicacion._show_processing_options('uvvis')
    aplicacion.baseline_method.set('anclas')
    aplicacion._update_options_visibility()
    root.update()
    yield aplicacion
    root.destroy()


def pulsar(app, xd, yd=0.3, boton=1, doble=False):
    from matplotlib.backend_bases import MouseEvent
    p = app.plotter
    p.canvas.draw()
    a, b = p.ax.transData.transform((xd, yd))
    p.canvas.callbacks.process('button_press_event',
                               MouseEvent('button_press_event', p.canvas, a, b, button=boton, dblclick=doble))


def avisos(app):
    return [m for m in app.mensajes if m[0] in ('showwarning', 'showerror')]


def test_ui_clic_se_pega_a_x_medida_y_clic_derecho_quita(app):
    app._alternar_elegir_anclas()
    pulsar(app, 612)
    pulsar(app, 455)                 # b.txt tiene 450
    assert app.anclas_var.get() == "450; 600"
    pulsar(app, 590, boton=3)        # quita la más cercana (600)
    assert app.anclas_var.get() == "450"
    assert [l.get_xdata()[0] for l in app.plotter._lineas_anclas] == [450]


def test_ui_doble_clic_no_anade_mas_que_la_del_primer_clic(app):
    # matplotlib entrega primero un clic normal y luego otro con dblclick:
    # el ancla que añadió el primero se deshace y el doble clic ajusta la vista.
    app._alternar_elegir_anclas()
    app.plotter._zoom_en(500, 0.3, 0.5)
    pulsar(app, 455)
    pulsar(app, 455, doble=True)
    assert app.anclas_var.get() == ""
    x0, x1 = app.plotter.ax.get_xlim()
    assert x0 <= 200 and x1 >= 800     # vista completa (el eje X abarca justo los datos)


def test_ui_elegir_con_zoom_activo_lo_apaga_y_zoom_posterior_bloquea_clics(app):
    p = app.plotter
    p._modo('zoom')
    app._alternar_elegir_anclas()
    assert p._modo_actual() is None
    pulsar(app, 300)
    assert app.anclas_var.get() == "300"
    p._modo('mover')
    pulsar(app, 700)                 # con mover activo el clic es para mover
    assert app.anclas_var.get() == "300"
    p._modo('mover')
    pulsar(app, 700)
    assert app.anclas_var.get() == "300; 700"


def test_ui_solo_se_pega_a_espectros_visibles(app):
    app._alternar_elegir_anclas()
    app.spectra_vars['a.txt'].set(False)
    app._update_full_plot_visibility()
    pulsar(app, 612)                 # 600 es de a.txt (oculto): se pega a 650 de b.txt
    assert app.anclas_var.get() == "650"


def test_ui_texto_y_clics_conviven(app):
    app.anclas_var.set("700,5")
    app._alternar_elegir_anclas()
    pulsar(app, 210)
    assert app.anclas_var.get() == "200; 700,5"      # con coma decimal, como se escribió
    app.spectra_vars['b.txt'].set(False)
    app._on_apply_processing()
    assert not avisos(app)
    assert app.loaded_spectra[0]['procesado'] == \
        "línea base por puntos de anclaje en x = 200, 700.5 (unidos con rectas)"


def test_ui_texto_no_valido_avisa_y_no_procesa(app):
    app.anclas_var.set("300 abc")
    app._on_apply_processing()
    assert avisos(app) and "abc" in avisos(app)[-1][1][1]
    assert all(s['processed_dataframe'] is None for s in app.loaded_spectra)


def test_ui_ancla_fuera_de_un_espectro_procesa_los_demas_y_avisa(app):
    app.anclas_var.set("300; 700")
    app.anclas_modo.set("Spline")
    app._on_apply_processing()
    a, b = app.loaded_spectra
    assert a['processed_dataframe']['y'].tolist() == pytest.approx(proc(X, Y, [300, 700])['y'].tolist())
    assert b['processed_dataframe'] is None
    texto = avisos(app)[-1][1][1]
    assert 'b.txt' in texto and '700' in texto and '250' in texto and '650' in texto
    # Tras redibujar (plot_spectra) las anclas siguen dibujadas, y "Ajustar" no las usa.
    assert [l.get_xdata()[0] for l in app.plotter._lineas_anclas] == [300, 700]
    assert all(l in app.plotter.ax.lines for l in app.plotter._lineas_anclas)


def test_ui_ajustar_no_cuenta_anclas(app):
    app.anclas_var.set("300; 700")
    app.plotter.ajustar_vista()
    x0, x1 = app.plotter.ax.get_xlim()
    assert x0 == 200 and x1 == 800     # encuadra los datos, no las anclas


def test_ui_cambiar_de_metodo_apaga_el_modo_y_borra_las_lineas(app):
    app._alternar_elegir_anclas()
    pulsar(app, 300)
    app.baseline_method.set('min')
    app._update_options_visibility()
    assert app.plotter._al_elegir_ancla is None and app.plotter._lineas_anclas == []
    pulsar(app, 700)
    assert app.anclas_var.get() == "300"
    app.baseline_method.set('anclas')
    app._update_options_visibility()
    assert [l.get_xdata()[0] for l in app.plotter._lineas_anclas] == [300]


def test_ui_volver_a_cargar_con_el_modo_activo(app):
    app._alternar_elegir_anclas()
    pulsar(app, 300)
    app._return_to_load_view()
    app.process_folder(str(app.carpeta))
    p = app.plotter
    assert p._al_elegir_ancla is None and p._anclas == [] and p._lineas_anclas == []
    assert p.ayuda.cget('text').startswith("Rueda")
    pulsar(app, 500)                 # ya no añade nada ni falla
    app._show_processing_options('uvvis')
    assert app.baseline_method.get() == 'none'


def test_ui_muchos_espectros(app, tmp_path):
    carpeta = tmp_path / 'muchos'
    carpeta.mkdir()
    xs = np.arange(800.0, 189.0, -1.0)
    for k in range(120):
        (carpeta / f"s{k:03d}.txt").write_text(_texto(xs, 0.05 + 0.001 * k + 1e-4 * (800 - xs)))
    app._return_to_load_view()
    app.process_folder(str(carpeta))
    app._show_processing_options('uvvis')
    app.baseline_method.set('anclas')
    app._update_options_visibility()
    app._alternar_elegir_anclas()
    pulsar(app, 250.2, 0.1)
    pulsar(app, 749.7, 0.1)
    assert app.anclas_var.get() == "250; 750"
    app._on_apply_processing()
    assert not avisos(app)
    for s in app.loaded_spectra:      # base recta exacta: todo queda en cero
        assert np.abs(s['processed_dataframe']['y'].to_numpy()).max() < 1e-12


# ---------------------------------------------------------------- fallos encontrados

def test_ui_escribir_un_ancla_no_cambia_la_vista(app):
    # Al escribir «700» cifra a cifra, el «7» intermedio dibuja una línea en
    # x = 7 y la gráfica se amplía hasta ahí (axvline reencuadra), y no vuelve.
    app.plotter.ajustar_vista()
    vista = app.plotter.ax.get_xlim()
    for texto in ("300 7", "300 70", "300 700"):
        app.anclas_var.set(texto)
    assert app.plotter.ax.get_xlim() == vista


def test_ui_ancla_pegada_al_extremo_no_se_sale_de_los_datos(app, tmp_path):
    # La X medida 200.00000000000003 se escribe en el campo con 15 cifras
    # («200») y al aplicar queda fuera de los datos: «x = 200 está fuera de
    # los datos (200 a 800)».
    carpeta = tmp_path / 'extremo'
    carpeta.mkdir()
    (carpeta / 'c.txt').write_text(_texto(["200.00000000000003", 500, 800], [0.3, 0.5, 0.1]))
    app._return_to_load_view()
    app.process_folder(str(carpeta))
    app._show_processing_options('uvvis')
    app.baseline_method.set('anclas')
    app._update_options_visibility()
    app._alternar_elegir_anclas()
    pulsar(app, 205, 0.3)     # dentro de los ejes (el eje X abarca justo los datos); se pega a 200.00000000000003
    pulsar(app, 795, 0.1)
    app._on_apply_processing()
    assert not avisos(app)
    assert app.loaded_spectra[0]['processed_dataframe'] is not None
