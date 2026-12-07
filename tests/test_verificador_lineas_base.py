"""
Verificador: líneas base de UV-Vis (primer valor, referencia, recta entre dos
referencias) y columna normalizada en la exportación (Excel y Origin).

Los valores esperados están calculados a mano en los comentarios.
"""
import zipfile
import re

import numpy as np
import pandas as pd
import pytest
from openpyxl import load_workbook

from src.data_exporter import export_to_excel, export_to_origin, no_normalizables, normalizado
from src.data_processor import ErrorProcesado, describir_procesado, process_spectrum

# openpyxl guarda 16 cifras significativas: se compara con esa tolerancia.
REL = 1e-14


def proc(x, y, metodo, **params):
    df = pd.DataFrame({'x': [float(v) for v in x], 'y': [float(v) for v in y]})
    return process_spectrum(df, {'method': metodo, 'params': params})


# Barrido 800 -> 200 nm con rejilla irregular (como lo guardan muchos equipos).
X_IRR = [800, 760, 700, 610, 500, 450, 300, 200]
Y_IRR = [0.10, 0.12, 0.16, 0.25, 0.60, 0.90, 0.40, 0.30]


# ---------------------------------------------------------------- primer valor

def test_primer_valor_x_descendente_resta_el_de_800():
    r = proc(X_IRR, Y_IRR, 'primer_valor')
    assert r['y'].tolist() == pytest.approx([v - 0.10 for v in Y_IRR])
    assert r['x'].tolist() == X_IRR                          # X intacta y en su orden


def test_primer_valor_x_ascendente_resta_el_primero_del_archivo():
    r = proc(X_IRR[::-1], Y_IRR[::-1], 'primer_valor')
    assert r['y'].tolist() == pytest.approx([v - 0.30 for v in Y_IRR[::-1]])


def test_primer_valor_con_y_entera():
    r = process_spectrum(pd.DataFrame({'x': [3, 2, 1], 'y': [5, 7, 9]}), {'method': 'primer_valor'})
    assert r['y'].tolist() == [0, 2, 4]


# ---------------------------------------------------------------- referencia

def test_referencia_punto_exacto_de_la_rejilla():
    r = proc(X_IRR, Y_IRR, 'referencia', x1=610.0, x2=610.0)
    assert r['y'].tolist() == pytest.approx([v - 0.25 for v in Y_IRR])


def test_referencia_punto_interpolado_en_rejilla_irregular():
    # Entre (700, 0.16) y (610, 0.25): en 655 -> 0.16 + 0.09 * 45/90 = 0.205
    r = proc(X_IRR, Y_IRR, 'referencia', x1=655.0, x2=655.0)
    assert r['y'].tolist() == pytest.approx([v - 0.205 for v in Y_IRR])


@pytest.mark.parametrize('extremo,valor', [(800.0, 0.10), (200.0, 0.30)])
def test_referencia_en_los_extremos_exactos(extremo, valor):
    r = proc(X_IRR, Y_IRR, 'referencia', x1=extremo, x2=extremo)
    assert r['y'].tolist() == pytest.approx([v - valor for v in Y_IRR])


def test_referencia_rango_incluye_los_extremos_y_no_depende_del_orden():
    # Puntos en [500, 760]: 760, 700, 610, 500 -> (0.12+0.16+0.25+0.60)/4 = 0.2825
    a = proc(X_IRR, Y_IRR, 'referencia', x1=500.0, x2=760.0)['y'].tolist()
    b = proc(X_IRR, Y_IRR, 'referencia', x1=760.0, x2=500.0)['y'].tolist()
    assert a == pytest.approx([v - 0.2825 for v in Y_IRR])
    assert a == b


def test_referencia_rango_con_x_repetida_cuenta_todas_las_lecturas():
    x = [800, 700, 700, 600]
    y = [0.1, 0.2, 0.4, 0.5]
    # [650, 750] -> dos lecturas en 700: (0.2 + 0.4)/2 = 0.3
    r = proc(x, y, 'referencia', x1=650.0, x2=750.0)
    assert r['y'].tolist() == pytest.approx([-0.2, -0.1, 0.1, 0.2])


@pytest.mark.parametrize('x1,x2', [(800.0001, 800.0001), (199.9, 199.9), (850.0, 820.0)])
def test_referencia_fuera_de_los_datos_no_extrapola(x1, x2):
    with pytest.raises(ErrorProcesado):
        proc(X_IRR, Y_IRR, 'referencia', x1=x1, x2=x2)


def test_referencia_en_un_x_repetido_no_depende_del_orden_de_las_filas():
    # Dos lecturas en 600 nm (0.4 y 0.6). El valor "en x = 600" no puede
    # depender de cuál aparece antes en el archivo: hoy se coge una de las
    # dos en silencio (la segunda), y al intercambiarlas cambia el resultado.
    a = proc([800, 700, 600, 600, 500], [0.1, 0.2, 0.4, 0.6, 0.9], 'referencia', x1=600.0, x2=600.0)
    b = proc([800, 700, 600, 600, 500], [0.1, 0.2, 0.6, 0.4, 0.9], 'referencia', x1=600.0, x2=600.0)
    assert a['y'].iloc[0] == pytest.approx(b['y'].iloc[0])


# ---------------------------------------------------------------- dos puntos

def test_recta_entre_dos_referencias_rejilla_irregular():
    # Recta por (760, 0.12) y (300, 0.40): pendiente = 0.28 / -460
    m = (0.40 - 0.12) / (300 - 760)
    base = [0.12 + m * (x - 760) for x in X_IRR]
    r = proc(X_IRR, Y_IRR, 'dos_puntos', x1=760.0, x2=300.0)
    assert r['y'].tolist() == pytest.approx([y - b for y, b in zip(Y_IRR, base)])
    assert r['y'].iloc[1] == pytest.approx(0, abs=1e-15)
    assert r['y'].iloc[6] == pytest.approx(0, abs=1e-15)


def test_recta_con_referencia_interpolada_y_orden_indiferente():
    # x1 = 655 -> 0.205 (interpolado); x2 = 375 -> entre (450, .9) y (300, .4): 0.65
    m = (0.65 - 0.205) / (375 - 655)
    base = [0.205 + m * (x - 655) for x in X_IRR]
    a = proc(X_IRR, Y_IRR, 'dos_puntos', x1=655.0, x2=375.0)['y'].tolist()
    b = proc(X_IRR, Y_IRR, 'dos_puntos', x1=375.0, x2=655.0)['y'].tolist()
    assert a == pytest.approx([y - bb for y, bb in zip(Y_IRR, base)])
    assert a == pytest.approx(b)


def test_recta_en_los_extremos_exactos_deja_cero_en_ambos():
    r = proc(X_IRR, Y_IRR, 'dos_puntos', x1=800.0, x2=200.0)
    assert r['y'].iloc[0] == pytest.approx(0, abs=1e-15)
    assert r['y'].iloc[-1] == pytest.approx(0, abs=1e-15)


@pytest.mark.parametrize('x1,x2', [(800.5, 300.0), (760.0, 199.0), (500.0, 500.0)])
def test_recta_imposible_da_error(x1, x2):
    with pytest.raises(ErrorProcesado):
        proc(X_IRR, Y_IRR, 'dos_puntos', x1=x1, x2=x2)


def test_no_se_pierden_ni_reordenan_puntos_y_el_original_no_cambia():
    df = pd.DataFrame({'x': [float(v) for v in X_IRR], 'y': Y_IRR}, index=[7, 3, 5, 1, 0, 2, 6, 4])
    antes = df.copy()
    for metodo, params in (('primer_valor', {}), ('referencia', {'x1': 700.0, 'x2': 500.0}),
                           ('dos_puntos', {'x1': 760.0, 'x2': 300.0})):
        r = process_spectrum(df, {'method': metodo, 'params': params})
        assert r['x'].tolist() == df['x'].tolist()
        assert list(r.index) == list(df.index)
        assert r['y'].notna().all()
    pd.testing.assert_frame_equal(df, antes)


# ---------------------------------------------------------------- descripciones

def test_descripciones_exactas():
    assert describir_procesado({'method': 'primer_valor'}) == "línea base: resta del primer valor del archivo"
    assert describir_procesado({'method': 'referencia', 'params': {'x1': 750.0, 'x2': 750.0}}) == \
        "línea base: resta del valor en x = 750"
    assert describir_procesado({'method': 'referencia', 'params': {'x1': 800.0, 'x2': 700.0}}) == \
        "línea base: resta de la media entre x = 800 y 700"
    assert describir_procesado({'method': 'dos_puntos', 'params': {'x1': 760.0, 'x2': 300.5}}) == \
        "línea base: recta entre x = 760 y x = 300.5"


def test_descripcion_no_redondea_la_referencia():
    # Con {:g} se guardan solo 6 cifras: 12345.67 cm-1 sale como "12345.7",
    # y la exportación diría una referencia que no es la usada.
    texto = describir_procesado({'method': 'dos_puntos', 'params': {'x1': 12345.67, 'x2': 25000.0}})
    assert "12345.67" in texto


# ---------------------------------------------------------------- normalizado

def espectro(nombre, x, y, pasos=None):
    df = pd.DataFrame({'x': [float(v) for v in x], 'y': [float(v) for v in y]})
    s = {'filename': nombre, 'archivo': nombre + '.txt', 'ruta': '', 'x_col': None, 'y_col': None,
         'dataframe': df, 'processed_dataframe': None, 'procesado': '', 'ediciones': []}
    if pasos:
        s['processed_dataframe'] = process_spectrum(df, pasos)
        s['procesado'] = describir_procesado(pasos)
    return s


def lote():
    x_a = np.arange(800.0, 199.0, -2.0)
    y_a = 0.05 + 1e-4 * (800 - x_a) + 0.8 * np.exp(-((x_a - 420) / 30) ** 2)
    return [
        espectro('a', x_a, y_a, {'method': 'dos_puntos', 'params': {'x1': 700.0, 'x2': 250.0}}),
        espectro('b', X_IRR, Y_IRR),
        # Tras restar el valor en 800 todo es <= 0: no normalizable.
        espectro('c', X_IRR, [-v - 1 for v in Y_IRR], {'method': 'referencia', 'params': {'x1': 800.0, 'x2': 800.0}}),
    ]


def exportado(s):
    return s['processed_dataframe'] if s['processed_dataframe'] is not None else s['dataframe']


def columna(ws, c, n):
    return [ws.cell(r, c).value for r in range(4, 4 + n)]


def test_normalizado_motivo_y_lista():
    esp = lote()
    assert normalizado(esp[2])[0] is None and "máximo" in normalizado(esp[2])[1]
    assert [n for n, _ in no_normalizables(esp)] == ['c']
    vacio = espectro('v', [], [])
    assert normalizado(vacio)[0] is None


def test_excel_normalizado_alineado_con_x_e_y(tmp_path):
    esp = lote()
    ruta = str(tmp_path / 'r.xlsx')
    export_to_excel(esp, ruta, con_normalizado=True)
    ws = load_workbook(ruta)['Datos']
    for i, s in enumerate(esp):
        col = i * 4 + 1
        df = exportado(s)
        n = len(df)
        assert columna(ws, col, n) == df['x'].tolist()
        assert columna(ws, col + 1, n) == pytest.approx(df['y'].tolist(), rel=REL, abs=1e-300)
        assert ws.cell(4 + n, col).value is None and ws.cell(4 + n, col + 2).value is None
        assert ws.cell(3, col).value == 'X' and ws.cell(3, col + 1).value == 'Y'
        cab = ws.cell(3, col + 2).value
        if s['filename'] == 'c':
            assert cab.startswith("Normalizado: no se puede normalizar")
            assert all(v is None for v in columna(ws, col + 2, n))
        else:
            m = df['y'].max()
            assert cab.startswith("Normalizado (y / ")
            assert columna(ws, col + 2, n) == pytest.approx((df['y'] / m).tolist(), rel=REL)
            assert max(columna(ws, col + 2, n)) == 1
        # Nada en la columna separadora.
        assert all(ws.cell(r, col + 3).value is None for r in range(1, 4 + n))
    # Celdas combinadas de nombre y estado abarcan las tres columnas.
    assert 'A1:C1' in {str(r) for r in ws.merged_cells.ranges}


def test_excel_otras_hojas_y_grafico(tmp_path):
    esp = lote()
    con, sin = str(tmp_path / 'con.xlsx'), str(tmp_path / 'sin.xlsx')
    export_to_excel(esp, con, con_normalizado=True)
    export_to_excel(esp, sin)
    wc, wsn = load_workbook(con), load_workbook(sin)
    for hoja in ("Datos crudos", "Lectura y metadatos"):
        a = [[c.value for c in f] for f in wc[hoja].iter_rows()]
        b = [[c.value for c in f] for f in wsn[hoja].iter_rows()]
        assert a == b
        assert {str(r) for r in wc[hoja].merged_cells.ranges} == {str(r) for r in wsn[hoja].merged_cells.ranges}
    # Gráfico: X/Y de cada bloque (paso 4 con la normalizada, 3 sin ella).
    na, nb = len(exportado(esp[0])), len(exportado(esp[1]))
    refs = lambda p: re.findall(r'<(?:\w+:)?f>([^<]*)</', zipfile.ZipFile(p).read('xl/charts/chart1.xml').decode())
    assert refs(con) == [f"'Datos'!$A$4:$A${3 + na}", f"'Datos'!$B$4:$B${3 + na}",
                         f"'Datos'!$E$4:$E${3 + nb}", f"'Datos'!$F$4:$F${3 + nb}",
                         f"'Datos'!$I$4:$I${3 + nb}", f"'Datos'!$J$4:$J${3 + nb}"]
    assert refs(sin) == [f"'Datos'!$A$4:$A${3 + na}", f"'Datos'!$B$4:$B${3 + na}",
                         f"'Datos'!$D$4:$D${3 + nb}", f"'Datos'!$E$4:$E${3 + nb}",
                         f"'Datos'!$G$4:$G${3 + nb}", f"'Datos'!$H$4:$H${3 + nb}"]
    # Sin la opción: bloques en A, D, G y nada en la tercera columna.
    ws = wsn['Datos']
    assert [ws.cell(3, c).value for c in range(1, 10)] == ['X', 'Y', None] * 3
    assert 'A1:B1' in {str(r) for r in ws.merged_cells.ranges}


def test_excel_estado_describe_el_procesado(tmp_path):
    esp = lote()
    ruta = str(tmp_path / 'r.xlsx')
    export_to_excel(esp, ruta, con_normalizado=True)
    ws = load_workbook(ruta)['Datos']
    assert ws.cell(2, 1).value == "Procesado: línea base: recta entre x = 700 y x = 250"
    assert ws.cell(2, 5).value == "Datos crudos"
    assert ws.cell(2, 9).value == "Procesado: línea base: resta del valor en x = 800"


def leer_origin(ruta, decimal):
    with open(ruta, encoding='utf-8-sig', newline='') as f:
        lineas = f.read().split('\r\n')
    assert lineas[-1] == ''
    filas = [l.split('\t') for l in lineas[:-1]]
    assert len({len(f) for f in filas}) == 1
    num = lambda t: float(t.replace(',', '.')) if decimal == ',' else float(t)
    cols = list(zip(*filas))
    return [(c[0], c[1], c[2], [num(v) if v else None for v in c[3:]]) for c in cols]


@pytest.mark.parametrize('decimal', [',', '.'])
def test_origin_pares_con_normalizado(tmp_path, decimal):
    esp = lote()
    ruta = str(tmp_path / 'r.dat')
    assert export_to_origin(esp, ruta, decimal=decimal, con_normalizado=True) is False
    cols = leer_origin(ruta, decimal)
    assert len(cols) == 9
    for i, s in enumerate(esp):
        df = exportado(s)
        n = len(df)
        cx, cy, cn = cols[3 * i: 3 * i + 3]
        assert cx[3][:n] == df['x'].tolist() and all(v is None for v in cx[3][n:])
        assert cy[3][:n] == df['y'].tolist() and all(v is None for v in cy[3][n:])
        assert cn[0] == f"{s['filename']} · normalizado"
        if s['filename'] == 'c':
            assert all(v is None for v in cn[3])
            assert cn[2].startswith("Sin datos: no se puede normalizar")
        else:
            assert cn[3][:n] == (df['y'] / df['y'].max()).tolist()
            assert all(v is None for v in cn[3][n:])
    assert cols[1][2] == "a.txt. Procesado: línea base: recta entre x = 700 y x = 250"


def test_origin_x_compartida_con_normalizado(tmp_path):
    esp = [espectro('b', X_IRR, Y_IRR),
           espectro('d', X_IRR, [2 * v for v in Y_IRR], {'method': 'primer_valor'})]
    ruta = str(tmp_path / 'r.dat')
    assert export_to_origin(esp, ruta, con_normalizado=True) is True
    cols = leer_origin(ruta, ',')
    assert [c[0] for c in cols] == ['X', 'b', 'b · normalizado', 'd', 'd · normalizado']
    assert cols[0][3] == X_IRR
    assert cols[2][3] == [v / 0.9 for v in Y_IRR]
    yd = [2 * v - 0.2 for v in Y_IRR]
    assert cols[3][3] == pytest.approx(yd)
    assert cols[4][3] == pytest.approx([v / max(yd) for v in yd])


def test_origin_sin_opcion_sin_columna_extra(tmp_path):
    esp = lote()
    a, b = str(tmp_path / 'a.dat'), str(tmp_path / 'b.dat')
    export_to_origin(esp, a)
    export_to_origin(esp, b, con_normalizado=False)
    assert open(a, 'rb').read() == open(b, 'rb').read()
    assert len(leer_origin(a, ',')) == 6
    assert not any('normalizado' in c[0] for c in leer_origin(a, ','))


# ---------------------------------------------------------------- interfaz

tk = pytest.importorskip('tkinter')

DATOS_UV = "nm\tAbs\n" + "\n".join(f"{x}\t{y}" for x, y in zip(X_IRR, Y_IRR)) + "\n"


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
    monkeypatch.setattr(ui.messagebox, 'askyesno', lambda *a, **k: mensajes.append(('askyesno', a)) or True)
    aplicacion = ui.MainAppWindow(root)
    monkeypatch.setattr(aplicacion, '_mostrar_informe_lectura', lambda *a, **k: mensajes.append(('informe', a)))
    aplicacion.mensajes = mensajes
    aplicacion.ui = ui
    carpeta = tmp_path / 'medidas'
    carpeta.mkdir()
    (carpeta / 'uv.txt').write_text(DATOS_UV)
    aplicacion.process_folder(str(carpeta))
    assert [s['filename'] for s in aplicacion.loaded_spectra] == ['uv.txt']
    yield aplicacion
    root.destroy()


def visibles(app):
    app.root.update_idletasks()
    return {v for v, (marco, _a, _b) in app.uv_params.items() if marco.winfo_manager() == 'grid'} | \
        ({'airpls'} if app.airpls_params_frame.winfo_manager() == 'grid' else set())


def test_ui_campos_segun_metodo(app):
    app.current_exp_type = None
    app._show_processing_options('uvvis')
    for metodo, esperado in (('none', set()), ('primer_valor', set()), ('referencia', {'referencia'}),
                             ('dos_puntos', {'dos_puntos'}), ('min', set()), ('airpls', {'airpls'})):
        app.baseline_method.set(metodo)
        app._update_options_visibility()
        assert visibles(app) == esperado, metodo


def avisos(app):
    return [m for m in app.mensajes if m[0] in ('showwarning', 'showerror')]


def test_ui_errores_claros_y_no_procesa(app):
    app.current_exp_type = None
    app._show_processing_options('uvvis')
    esp = app.loaded_spectra[0]

    app.baseline_method.set('referencia')
    app._on_apply_processing()
    assert avisos(app) and "referencia" in avisos(app)[-1][1][1]
    assert esp['processed_dataframe'] is None

    app.mensajes.clear()
    _m, v1, v2 = app.uv_params['dos_puntos']
    app.baseline_method.set('dos_puntos')
    v1.set('700'), v2.set('700,0')
    app._on_apply_processing()
    assert avisos(app) and "distintos" in avisos(app)[-1][1][1]
    assert esp['processed_dataframe'] is None

    # Fuera de los datos: aviso que dice el rango y el espectro sigue sin procesar.
    app.mensajes.clear()
    v1.set('900'), v2.set('300')
    app._on_apply_processing()
    texto = avisos(app)[-1][1][1]
    assert 'uv.txt' in texto and '900' in texto and '200' in texto and '800' in texto
    assert esp['processed_dataframe'] is None


def test_ui_decimal_coma_y_descripcion(app):
    app.current_exp_type = None
    app._show_processing_options('uvvis')
    app.baseline_method.set('referencia')
    _m, v1, v2 = app.uv_params['referencia']
    v1.set(' 655,0 '), v2.set('655')
    app._on_apply_processing()
    esp = app.loaded_spectra[0]
    assert not avisos(app)
    assert esp['procesado'] == "línea base: resta del valor en x = 655"
    assert esp['processed_dataframe']['y'].tolist() == pytest.approx([v - 0.205 for v in Y_IRR])
    pd.testing.assert_series_equal(esp['dataframe']['y'], pd.Series(Y_IRR, name='y'))


def test_ui_cambiar_a_luminiscencia_y_volver(app):
    app.current_exp_type = None
    app._show_processing_options('uvvis')
    app.baseline_method.set('dos_puntos')
    app._update_options_visibility()
    app._show_processing_options('lumi')
    app._update_options_visibility()          # no debe fallar con los marcos destruidos
    app.lumi_normalize.set(True)
    app._on_apply_processing()
    assert app.loaded_spectra[0]['procesado'] == "normalizado al máximo"
    app._show_processing_options('uvvis')
    assert app.baseline_method.get() == 'none' and visibles(app) == set()
    app.baseline_method.set('dos_puntos')
    _m, v1, v2 = app.uv_params['dos_puntos']
    v1.set('800'), v2.set('200')
    app._on_apply_processing()
    assert not avisos(app)
    r = app.loaded_spectra[0]['processed_dataframe']['y']
    assert r.iloc[0] == pytest.approx(0, abs=1e-15) and r.iloc[-1] == pytest.approx(0, abs=1e-15)
    assert app.loaded_spectra[0]['procesado'] == "línea base: recta entre x = 800 y x = 200"


def test_ui_dialogo_y_exportacion_con_normalizado(app, tmp_path, monkeypatch):
    salida = tmp_path / 'salida'
    salida.mkdir()
    monkeypatch.setattr(app.ui.filedialog, 'asksaveasfilename', lambda **k: str(salida / 'R.xlsx'))

    def marcar_y_aceptar():
        ventana = [w for w in app.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
        pila = [ventana]
        while pila:
            w = pila.pop()
            pila.extend(w.winfo_children())
            if w.winfo_class() == 'TCheckbutton':
                w.invoke()
        for w in ventana.winfo_children()[0].winfo_children()[-1].winfo_children():
            if w.cget('text') == 'Aceptar':
                w.invoke()

    app.root.after(50, marcar_y_aceptar)
    assert app._on_export() is True
    assert app.exportar_normalizado is True
    ws = load_workbook(str(salida / 'R.xlsx'))['Datos']
    assert columna(ws, 3, len(Y_IRR)) == pytest.approx([v / 0.9 for v in Y_IRR], rel=REL)
    info = [m for m in app.mensajes if m[0] == 'showinfo'][-1][1][1]
    assert "normalizada" in info
    cols = leer_origin(str(salida / 'R_Origin.dat'), ',')
    assert [c[3] for c in cols][2] == [v / 0.9 for v in Y_IRR]

    # Espectro no normalizable: la exportación avisa y deja la columna vacía.
    app.current_exp_type = None
    app._show_processing_options('uvvis')
    app.baseline_method.set('referencia')
    _m, v1, v2 = app.uv_params['referencia']
    v1.set('450'), v2.set('450')            # 0.9 es el máximo: todo queda <= 0
    app._on_apply_processing()
    app.mensajes.clear()
    monkeypatch.setattr(app, '_preguntar_decimal_origin', lambda: ',')
    assert app._on_export() is True
    info = [m for m in app.mensajes if m[0] == 'showinfo'][-1][1][1]
    assert "Sin columna normalizada" in info and "uv.txt" in info
