"""
Tests del verificador para archivos con varias medidas (columnas X repetidas,
fila de tiempos/muestras encima de los nombres).

Los que fallan documentan fallos encontrados; no se marcan xfail para que se vean.
Regla: ningún punto puede aparecer, desaparecer ni cambiar sin aviso.
"""
import os

from openpyxl import load_workbook

from conftest import fixture
from src.data_exporter import export_to_excel, export_to_origin
from src.data_parser import espectros_desde_lectura, etiquetas_unicas, leer_archivo


def leer(nombre):
    res = leer_archivo(fixture(nombre))
    assert res.ok, res.error
    return res, etiquetas_unicas(espectros_desde_lectura(res))


def ys(espectros):
    return [e['dataframe']['y'].tolist() for e in espectros]


def avisa_de_columna(res, texto):
    return any(texto in a for a in res.avisos)


# ------------------------------------------------- Falsos positivos de "X repetida"

def test_y_que_coincide_con_x_no_desaparece_sin_aviso():
    res, esp = leer('vf_td_y_igual_a_x.txt')
    columnas_y = [[400.0, 401.0, 402.0], [0.1, 0.2, 0.3]]
    if ys(esp) != columnas_y:
        # Si se decide tratarla como X, tiene que avisarse.
        assert res.avisos, f"la columna 'Ref' desaparece sin aviso; espectros: {[e['filename'] for e in esp]}"
    # En cualquier caso la X debe seguir llamándose como la primera columna.
    assert all(e['x_col'].nombre == 'nm' for e in esp), [e['x_col'].etiqueta for e in esp]


def test_indice_igual_a_x_sin_nombres_no_desaparece_sin_aviso():
    res, esp = leer('vf_td_indice_igual_a_x.txt')
    if len(esp) != 2:
        assert res.avisos, "la segunda columna (igual a X) desaparece sin aviso"


def test_columna_constante_no_se_toma_como_x_sin_aviso():
    res, esp = leer('vf_td_constante.txt')
    if len(esp) != 2:
        # El aviso de "valores repetidos" en X no cuenta: tiene que explicar que 'A' se ha tomado como X.
        otros = [a for a in res.avisos if not a.startswith('La primera columna')]
        assert otros, "la columna constante 'A' desaparece sin aviso"


def test_nombre_generico_repetido_no_convierte_una_y_en_x():
    # 'Columna 1' repetido con valores distintos: la X de verdad (400..402) no puede perderse.
    _, esp = leer('vf_td_nombre_columna_generico.txt')
    xs = {tuple(e['dataframe']['x'].tolist()) for e in esp}
    assert xs == {(400.0, 401.0, 402.0)}, xs
    assert len(esp) == 2


def test_x_repetida_al_final_se_avisa():
    res, esp = leer('vf_td_x_al_final.csv')
    assert ys(esp) == [[1.0, 2.0, 3.0]]
    # El docstring del módulo promete aviso por cada X repetida.
    assert res.avisos, "la columna X repetida se descarta sin aviso"


# ------------------------------------------------- Estructuras raras

def test_x_y_y_x_y_cada_y_con_su_x():
    _, esp = leer('vf_td_xyyxy.csv')
    assert [e['dataframe'].values.tolist() for e in esp] == [
        [[400, 1], [401, 4], [402, 7]],
        [[400, 2], [401, 5], [402, 8]],
        [[400.5, 3], [401.5, 6], [402.5, 9]],
    ]


def test_pares_xy_con_nombre_de_x_vacio_usan_su_propia_x():
    # ",Abs,,Abs": la tercera columna es la X del segundo par (rejilla distinta).
    _, esp = leer('vf_td_pares_x_sin_nombre.csv')
    pares = [e['dataframe'].values.tolist() for e in esp]
    assert [[400.5, 2], [401.5, 4], [402.5, 6]] in pares, pares
    assert len(esp) == 2, [e['filename'] for e in esp]


# ------------------------------------------------- Filas superiores

def test_metadato_de_tres_campos_no_se_pega_a_los_nombres():
    res, esp = leer('vf_td_metadato_3_campos.csv')
    assert [e['y_col'].nombre for e in esp] == ['A', 'B'], [e['y_col'].nombre for e in esp]
    assert 'Equipo' in res.metadatos


# ------------------------------------------------- Línea de nombres con celdas vacías

def test_linea_de_datos_truncada_no_se_toma_como_nombres():
    # Antes del cambio esta línea daba aviso de "fuera del bloque"; ahora no puede perderse en silencio.
    res, esp = leer('vf_td_linea_truncada.csv')
    assert res.columnas[0].nombre != '400', [c.nombre for c in res.columnas]
    assert avisa_de_columna(res, 'líneas 1'), res.avisos


def test_linea_truncada_con_nombres_encima_conserva_nombres():
    res, esp = leer('vf_td_linea_truncada_con_nombres.csv')
    assert [c.nombre for c in res.columnas] == ['nm', 'A', 'B'], [c.nombre for c in res.columnas]
    assert avisa_de_columna(res, 'líneas 2'), res.avisos


# ------------------------------------------------- Exportación: ida y vuelta

def _espectros_mixtos():
    esp = []
    for nombre in ('td_pares_xy_rejillas.csv', 'vf_td_xyyxy.csv', 'td_fila_de_tiempos.txt'):
        esp += espectros_desde_lectura(leer_archivo(fixture(nombre)))
    return etiquetas_unicas(esp)


def test_excel_conserva_cada_espectro_con_su_x(tmp_path):
    esp = _espectros_mixtos()
    ruta = str(tmp_path / 'r.xlsx')
    export_to_excel(esp, ruta)
    wb = load_workbook(ruta)
    for hoja in ('Datos', 'Datos crudos'):
        ws = wb[hoja]
        for i, s in enumerate(esp):
            col, n = i * 3 + 1, len(s['dataframe'])
            xs = [ws.cell(r, col).value for r in range(4, 5 + n)]
            yv = [ws.cell(r, col + 1).value for r in range(4, 5 + n)]
            assert xs == s['dataframe']['x'].tolist() + [None], (hoja, s['filename'])
            assert yv == s['dataframe']['y'].tolist() + [None], (hoja, s['filename'])
            assert ws.cell(1, col).value == s['filename']


def test_origin_conserva_cada_espectro_con_su_x(tmp_path):
    esp = _espectros_mixtos()
    ruta = str(tmp_path / 'r.dat')
    assert export_to_origin(esp, ruta, decimal='.') is False
    with open(ruta, encoding='utf-8-sig', newline='') as f:
        lineas = f.read().split('\r\n')
    assert lineas[-1] == ''
    cab = lineas[0].split('\t')
    filas = [l.split('\t') for l in lineas[3:-1]]
    assert len(cab) == 2 * len(esp)
    for i, s in enumerate(esp):
        c = 2 * i
        assert cab[c + 1] == s['filename']
        xs = [float(f[c]) for f in filas if f[c] != '']
        yv = [float(f[c + 1]) for f in filas if f[c + 1] != '']
        assert xs == s['dataframe']['x'].tolist(), s['filename']
        assert yv == s['dataframe']['y'].tolist(), s['filename']
    assert len(set(cab[1::2])) == len(esp)    # nombres únicos
