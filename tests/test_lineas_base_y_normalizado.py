"""
Líneas base de UV-Vis (primer valor, referencia, recta entre dos referencias)
y columna normalizada en la exportación.
"""
import pandas as pd
import pytest
from openpyxl import load_workbook

from src.data_exporter import export_to_excel, export_to_origin, no_normalizables
from src.data_processor import ErrorProcesado, describir_procesado, process_spectrum

# Barrido de 800 a 500 nm, como lo guardan muchos equipos (X descendente).
DF = pd.DataFrame({'x': [800.0, 700.0, 600.0, 500.0], 'y': [0.1, 0.2, 0.4, 0.9]})


def y(metodo, **params):
    return process_spectrum(DF, {'method': metodo, 'params': params})['y'].tolist()


def test_primer_valor_es_el_primero_del_archivo():
    assert y('primer_valor') == pytest.approx([0.0, 0.1, 0.3, 0.8])


def test_referencia_en_un_punto_interpola_entre_vecinos():
    assert y('referencia', x1=750, x2=750) == pytest.approx([-0.05, 0.05, 0.25, 0.75])


def test_referencia_en_un_rango_es_la_media_de_los_puntos_medidos():
    assert y('referencia', x1=650, x2=800) == pytest.approx([-0.05, 0.05, 0.25, 0.75])


def test_recta_entre_dos_referencias():
    # Recta por (800, 0.1) y (600, 0.4): en 700 vale 0.25 y en 500, 0.55.
    assert y('dos_puntos', x1=800, x2=600) == pytest.approx([0.0, -0.05, 0.0, 0.35])


@pytest.mark.parametrize('metodo,params', [
    ('referencia', {'x1': 900, 'x2': 900}),
    ('dos_puntos', {'x1': 900, 'x2': 700}),
    ('referencia', {'x1': 610, 'x2': 690}),     # dentro del rango pero sin puntos medidos
    ('dos_puntos', {'x1': 700, 'x2': 700}),
])
def test_referencias_imposibles_dan_error_y_no_extrapolan(metodo, params):
    with pytest.raises(ErrorProcesado):
        process_spectrum(DF, {'method': metodo, 'params': params})


def test_no_modifica_el_original():
    antes = DF.copy()
    y('dos_puntos', x1=800, x2=600)
    pd.testing.assert_frame_equal(DF, antes)


def test_descripciones():
    assert "primer valor" in describir_procesado({'method': 'primer_valor'})
    assert "x = 750" in describir_procesado({'method': 'referencia', 'params': {'x1': 750, 'x2': 750}})
    assert "entre x = 700 y 800" in describir_procesado({'method': 'referencia', 'params': {'x1': 700, 'x2': 800}})
    assert "recta" in describir_procesado({'method': 'dos_puntos', 'params': {'x1': 800, 'x2': 600}})


# ------------------------------------------------------------ Normalizado

def espectro(nombre, ys, procesado=None):
    return {'filename': nombre, 'archivo': nombre, 'ruta': '', 'x_col': None, 'y_col': None,
            'dataframe': pd.DataFrame({'x': [1.0, 2.0, 3.0], 'y': ys}),
            'processed_dataframe': procesado, 'procesado': 'p' if procesado is not None else '',
            'ediciones': []}


def test_excel_con_columna_normalizada(tmp_path):
    proc = pd.DataFrame({'x': [1.0, 2.0, 3.0], 'y': [1.0, 4.0, 2.0]})
    esp = [espectro('a', [2.0, 4.0, 1.0]), espectro('b', [9.0, 9.0, 9.0], procesado=proc),
           espectro('c', [-1.0, -2.0, -3.0])]
    ruta = str(tmp_path / 'r.xlsx')
    export_to_excel(esp, ruta, con_normalizado=True)
    ws = load_workbook(ruta)['Datos']
    col = lambda c: [ws.cell(r, c).value for r in range(4, 7)]
    assert col(1) == [1, 2, 3] and col(2) == [2, 4, 1] and col(3) == [0.5, 1, 0.25]
    # El segundo normaliza los datos procesados, no los crudos.
    assert col(6) == [1, 4, 2] and col(7) == [0.25, 1, 0.5]
    # Máximo negativo: columna vacía con el motivo, nada inventado.
    assert col(11) == [None, None, None]
    assert 'no se puede normalizar' in ws.cell(3, 11).value
    assert no_normalizables(esp) == [('c', 'no se puede normalizar: el máximo es -1')]
    # Los crudos no cambian de sitio.
    crudos = load_workbook(ruta)['Datos crudos']
    assert [crudos.cell(r, 5).value for r in range(4, 7)] == [9, 9, 9]


def test_excel_sin_normalizado_mantiene_el_formato(tmp_path):
    ruta = str(tmp_path / 'r.xlsx')
    export_to_excel([espectro('a', [2.0, 4.0, 1.0]), espectro('b', [1.0, 1.0, 1.0])], ruta)
    ws = load_workbook(ruta)['Datos']
    assert ws.cell(1, 4).value == 'b'


def test_origin_con_columna_normalizada(tmp_path):
    ruta = str(tmp_path / 'r.dat')
    assert export_to_origin([espectro('a', [2.0, 4.0, 1.0]), espectro('c', [0.0, 0.0, 0.0])], ruta,
                            decimal='.', con_normalizado=True) is True
    with open(ruta, encoding='utf-8-sig', newline='') as f:
        filas = [l.split('\t') for l in f.read().split('\r\n')[:-1]]
    assert filas[0] == ['X', 'a', 'a · normalizado', 'c', 'c · normalizado']
    assert filas[2][2] == 'y / 4'
    assert [f[2] for f in filas[3:]] == ['0.5', '1', '0.25']
    assert [f[4] for f in filas[3:]] == ['', '', '']


# ------------------------------------------------------------ Puntos de anclaje

def test_anclas_con_rectas():
    # Anclas en 800, 700 y 500: base 0.1 -> 0.2 -> 0.9; en 600 vale 0.55.
    assert y('anclas', anclas=[800, 700, 500]) == pytest.approx([0.0, 0.0, -0.15, 0.0])


def test_anclas_con_dos_puntos_es_la_recta():
    assert y('anclas', anclas=[800, 600]) == pytest.approx(y('dos_puntos', x1=800, x2=600))


def test_anclas_spline_recupera_un_pico_sobre_fondo_curvo():
    import numpy as np
    x = np.arange(800.0, 199.0, -10.0)
    fondo = 0.001 * (800 - x) + 5e-7 * (800 - x) ** 2
    pico = np.exp(-((x - 450) / 30) ** 2)
    df = pd.DataFrame({'x': x, 'y': fondo + pico})
    r = process_spectrum(df, {'method': 'anclas', 'params': {'anclas': [800, 650, 300, 200], 'modo': 'spline'}})
    assert np.abs(r['y'].to_numpy() - pico).max() < 0.01


def test_anclas_fuera_de_las_extremas_siguen_en_recta():
    # Anclas en 700 y 600 (pendiente -0.002/nm): en 800 la base vale 0.0 y en 500, 0.6.
    assert y('anclas', anclas=[700, 600]) == pytest.approx([0.1, 0.0, 0.0, 0.3])


@pytest.mark.parametrize('anclas', [[700], [700, 700], [900, 700], [700, 150]])
def test_anclas_imposibles(anclas):
    with pytest.raises(ErrorProcesado):
        y('anclas', anclas=anclas)


def test_anclas_en_x_repetida_usan_la_media():
    df = pd.DataFrame({'x': [800.0, 700.0, 700.0, 600.0], 'y': [0.0, 0.2, 0.4, 0.0]})
    otra = df.iloc[[0, 2, 1, 3]]
    a = process_spectrum(df, {'method': 'anclas', 'params': {'anclas': [800, 700, 600]}})['y'].tolist()
    b = process_spectrum(otra, {'method': 'anclas', 'params': {'anclas': [800, 700, 600]}})['y'].tolist()
    assert a == pytest.approx([0.0, -0.1, 0.1, 0.0])
    assert sorted(a) == pytest.approx(sorted(b))


def test_descripcion_anclas():
    texto = describir_procesado({'method': 'anclas', 'params': {'anclas': [800, 650.25, 300], 'modo': 'spline'}})
    assert "300, 650.25, 800" in texto and "spline" in texto
