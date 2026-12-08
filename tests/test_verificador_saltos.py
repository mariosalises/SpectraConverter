"""
Verificador: saltos de línea «\r\r\n» y archivos a doble espacio.

Archivos sintéticos generados con tests/fixtures/generar_sinteticos.py
(prefijo vf4_). Cada archivo con «\r\r\n» debe leerse exactamente igual
que su equivalente con «\n»: mismos datos, mismos números de línea,
mismos avisos y metadatos.
"""
import re

import pytest
from openpyxl import load_workbook

from conftest import fixture
from src.data_exporter import export_to_excel, export_to_origin
from src.data_parser import espectros_desde_lectura, leer_archivo


def valores(res):
    return res.datos.values.tolist()


def avisos_vacias(res):
    return [a for a in res.avisos if 'vacías' in a or 'en blanco' in a]


def resumen(res):
    """
    Todo lo que debe coincidir entre dos lecturas del mismo contenido. Los
    números de línea se comprueban aparte (test_numeros_de_linea_como_en_un_editor).
    """
    return dict(
        error=res.error, datos=valores(res), separador=res.separador, decimal=res.decimal,
        cabecera=res.cabecera, pie=res.pie, metadatos=res.metadatos, x_de=res.x_de,
        avisos=[re.sub(r'\d+', 'N', a) for a in res.avisos],
        columnas=[(c.nombre, c.unidad) for c in res.columnas],
    )


# ------------------------------------------------ «\r\r\n» equivale a «\n»

@pytest.mark.parametrize('crcrlf, lf', [
    ('vf4_completo_crcrlf.txt', 'vf4_completo_lf.txt'),
    ('vf4_lfcr_completo.txt', 'vf4_completo_lf.txt'),
    ('vf4_td_fila_de_tiempos_crcrlf.txt', 'td_fila_de_tiempos.txt'),
    ('vf4_td_pares_xy_crcrlf.csv', 'td_pares_xy.csv'),
    ('vf4_puntoycoma_coma_crcrlf.csv', 'csv_puntoycoma_coma.csv'),
])
def test_crcrlf_se_lee_igual_que_lf(crcrlf, lf):
    a, b = leer_archivo(fixture(crcrlf)), leer_archivo(fixture(lf))
    assert a.ok, a.error
    ra, rb = resumen(a), resumen(b)
    assert ra == rb


@pytest.mark.parametrize('nombre', ['vf4_completo_crcrlf.txt', 'vf4_lfcr_completo.txt'])
def test_completo_con_saltos_raros_no_pierde_nada(nombre):
    res = leer_archivo(fixture(nombre))
    assert valores(res) == [[400, 0.1], [402, 0.3], [403, 0.4]]
    assert res.metadatos == {'Equipo': 'Sintetico', 'Fecha': '2026-01-15'}
    assert [c.nombre for c in res.columnas] == ['nm', 'A']
    assert any('saltado 1 líneas' in a for a in res.avisos), res.avisos
    assert any('NO se han leído' in a for a in res.avisos), res.avisos
    assert not avisos_vacias(res), res.avisos
    assert res.pie == ['', 'Fin', '5\t6\t7']


def test_completo_lf_numeros_de_linea():
    res = leer_archivo(fixture('vf4_completo_lf.txt'))
    assert (res.linea_inicio, res.linea_fin) == (5, 8)
    assert any('(líneas 6)' in a for a in res.avisos), res.avisos
    assert any('NO se han leído: líneas 11' in a for a in res.avisos), res.avisos


def linea_editor(nombre, empieza):
    """Número de línea (como en un editor) de la primera que empieza por `empieza`."""
    with open(fixture(nombre), 'rb') as f:
        crudo = f.read()
    texto = crudo.decode('utf-16') if crudo[:2] in (b'\xff\xfe', b'\xfe\xff') else crudo.decode('latin-1')
    return next(i for i, l in enumerate(texto.lstrip('\ufeff').splitlines()) if l.startswith(empieza)) + 1


def lineas_editor(nombre):
    """
    Líneas tal como las numera un editor (Bloc de notas, Notepad++, VS Code):
    «\r», «\n» y «\r\n» son cada uno un salto. str.splitlines hace lo mismo
    para estos caracteres.
    """
    with open(fixture(nombre), 'rb') as f:
        return f.read().decode('utf-8').splitlines()


@pytest.mark.parametrize('nombre', ['vf4_completo_crcrlf.txt', 'vf4_lfcr_completo.txt'])
def test_numeros_de_linea_como_en_un_editor(nombre):
    # El aviso dice «línea N»: el usuario abrirá el archivo en un editor y
    # buscará esa línea. Con «\r\r\n» o «\n\r» el editor ve una línea
    # vacía detrás de cada una, así que la numeración es otra.
    ed = lineas_editor(nombre)
    n_400 = next(i for i, l in enumerate(ed) if l.startswith('400')) + 1
    n_403 = next(i for i, l in enumerate(ed) if l.startswith('403')) + 1
    n_nan = next(i for i, l in enumerate(ed) if 'NaN' in l) + 1
    n_fuera = next(i for i, l in enumerate(ed) if l.startswith('5\t6')) + 1
    res = leer_archivo(fixture(nombre))
    assert (res.linea_inicio, res.linea_fin) == (n_400, n_403)
    assert any(f'(líneas {n_nan})' in a for a in res.avisos), (n_nan, res.avisos)
    assert any(f'NO se han leído: líneas {n_fuera}' in a for a in res.avisos), (n_fuera, res.avisos)


# ------------------------------------------------------------ «\n\r»

def test_crlf_con_lineas_en_blanco_no_se_toca():
    res = leer_archivo(fixture('vf4_crlf_con_blancos.txt'))
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3]]
    assert (res.linea_inicio, res.linea_fin) == (4, 7)
    assert res.metadatos == {'Equipo': 'X'}
    assert [c.nombre for c in res.columnas] == ['nm', 'A']
    assert any('(la línea 6)' in a for a in res.avisos), res.avisos


def test_lfcr_con_linea_vacia_de_verdad_avisa():
    res = leer_archivo(fixture('vf4_lfcr_vacia_real.txt'))
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3]]
    assert [c.nombre for c in res.columnas] == ['nm', 'A']
    assert any('líneas vacías' in a for a in res.avisos), res.avisos


def test_lfcr_sin_salto_final():
    res = leer_archivo(fixture('vf4_lfcr_sin_final.txt'))
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3]]
    assert [c.nombre for c in res.columnas] == ['nm', 'A']
    assert res.avisos == []


@pytest.mark.parametrize('nombre', ['vf4_lfcr_empieza_cr.txt', 'vf4_lfcr_una_crlf.txt'])
def test_lfcr_irregular_no_pierde_datos(nombre):
    # No se normaliza (no todos los «\r» van tras «\n»): lo mínimo es que
    # los datos salgan enteros.
    res = leer_archivo(fixture(nombre))
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3]]


def test_lf_cr_asc():
    res = leer_archivo(fixture('lf_cr.asc'))
    assert valores(res) == [[1000, -0.0119], [998, -0.0123], [996, -0.0121], [994, -0.0122]]
    assert res.avisos == []


@pytest.mark.parametrize('nombre', [
    'vf4_mixto_crcrlf_crlf_lf.txt', 'vf4_cr_solo.txt', 'vf4_cr_cr_cr_lf.txt', 'vf4_utf16_crcrlf.txt',
])
def test_saltos_raros_y_mezclados(nombre):
    res = leer_archivo(fixture(nombre))
    assert res.ok, res.error
    esperado = [[400, 0.1], [401, 0.2], [402, 0.3]]
    if 'mixto' in nombre:
        esperado.append([403, 0.4])
    assert valores(res) == esperado
    # Los avisos numeran las líneas como un editor (que ve los saltos de más).
    ultima = f"{int(esperado[-1][0])}"
    assert (res.linea_inicio, res.linea_fin) == (linea_editor(nombre, '400'), linea_editor(nombre, ultima))
    assert [c.nombre for c in res.columnas] == ['nm', 'A']
    assert res.metadatos == {'Equipo': 'X'}
    assert res.avisos == []
    if 'utf16' in nombre:
        assert res.codificacion == 'UTF-16'


def test_latin1_crcrlf_no_pierde_datos():
    res = leer_archivo(fixture('vf4_latin1_crcrlf.txt'))
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3]]
    assert (res.linea_inicio, res.linea_fin) == (linea_editor('vf4_latin1_crcrlf.txt', '400'),
                                                 linea_editor('vf4_latin1_crcrlf.txt', '402'))
    assert not avisos_vacias(res), res.avisos


def test_ningun_retorno_de_carro_en_cabecera_ni_metadatos():
    for nombre in ('vf4_completo_crcrlf.txt', 'vf4_cr_cr_cr_lf.txt', 'vf4_utf16_crcrlf.txt',
                   'vf4_td_pares_xy_crcrlf.csv', 'vf4_mixto_crcrlf_crlf_lf.txt'):
        res = leer_archivo(fixture(nombre))
        textos = res.cabecera + res.pie + list(res.metadatos) + list(res.metadatos.values()) \
            + [c.nombre for c in res.columnas] + [c.unidad or '' for c in res.columnas]
        assert not any('\r' in t for t in textos), (nombre, textos)


# ------------------------------------------------------- doble espacio

@pytest.mark.parametrize('nombre', ['vf4_doble_con_espacios.txt', 'vf4_doble_crcrlf.txt'])
def test_doble_espacio_regular_no_avisa(nombre):
    res = leer_archivo(fixture(nombre))
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3], [403, 0.4]]
    assert (res.linea_inicio, res.linea_fin) == (linea_editor(nombre, '400'), linea_editor(nombre, '403'))
    assert not avisos_vacias(res), res.avisos


@pytest.mark.parametrize('nombre, donde', [
    ('vf4_doble_hueco_extra.txt', '(las líneas 2, 4-5, 7)'),
    ('vf4_doble_inicio_irregular.txt', '(las líneas 3, 5)'),
    ('vf4_doble_final_irregular.txt', '(las líneas 2, 4)'),
    ('vf4_doble_dos_series.txt', '(las líneas 2, 4, 6-8, 10, 12)'),
    ('hueco_en_datos.txt', '(la línea 3)'),
])
def test_doble_espacio_irregular_si_avisa(nombre, donde):
    res = leer_archivo(fixture(nombre))
    assert res.ok, res.error
    assert any('líneas vacías en medio de los datos' in a and donde in a for a in res.avisos), res.avisos


def test_doble_espacio_con_linea_danada_no_pierde_el_aviso_de_la_danada():
    res = leer_archivo(fixture('vf4_doble_con_danada.txt'))
    assert valores(res) == [[400, 0.1], [402, 0.3], [403, 0.4]]
    assert any('saltado 1 líneas' in a and '(líneas 3)' in a for a in res.avisos), res.avisos


def test_dos_series_a_doble_espacio_no_se_mezclan_en_silencio():
    res = leer_archivo(fixture('vf4_doble_dos_series.txt'))
    assert len(valores(res)) == 6
    assert any('no está ordenada' in a for a in res.avisos), res.avisos


def test_bloque_de_dos_lineas_con_hueco():
    # Comportamiento actual: se toma como doble espacio y no avisa. Lo que
    # importa aquí es que no se pierde ni se inventa nada.
    res = leer_archivo(fixture('vf4_dos_lineas_hueco.txt'))
    assert valores(res) == [[400, 0.1], [401, 0.2]]
    assert (res.linea_inicio, res.linea_fin) == (1, 3)


def test_doble_espacio_conserva_nombres_de_columna():
    # En un archivo a doble espacio, la línea de nombres va seguida de una
    # línea vacía. Hoy se pierden los nombres y la línea «nm A B» acaba como
    # un metadato falso {'nm': 'A\tB'}, sin ningún aviso.
    res = leer_archivo(fixture('vf4_doble_varias_y.txt'))
    assert valores(res) == [[400, 1, 10], [401, 2, 20], [402, 3, 30]]
    assert [c.nombre for c in res.columnas] == ['nm', 'A', 'B']
    assert 'nm' not in res.metadatos, res.metadatos


# ------------------------------------------------ exportación ida y vuelta

@pytest.mark.parametrize('nombre', [
    'vf4_completo_crcrlf.txt', 'vf4_td_fila_de_tiempos_crcrlf.txt', 'vf4_td_pares_xy_crcrlf.csv',
    'vf4_utf16_crcrlf.txt', 'vf4_doble_crcrlf.txt', 'vf4_lfcr_completo.txt', 'lf_cr.asc',
])
def test_exportacion_origin_y_excel_conserva_valores(tmp_path, nombre):
    res = leer_archivo(fixture(nombre))
    espectros = espectros_desde_lectura(res)
    assert espectros

    # Origin: releído con el propio parser, cada Y con su X.
    ruta = tmp_path / 'r.dat'
    export_to_origin(espectros, str(ruta), decimal='.')
    vuelta = leer_archivo(str(ruta))
    assert vuelta.ok, vuelta.error
    datos = vuelta.datos
    for esp in espectros:
        x = esp['dataframe']['x'].tolist()
        y = esp['dataframe']['y'].tolist()
        encontrado = False
        for j, xi in vuelta.x_de.items():
            if datos[xi].tolist() == x and datos[j].tolist() == y:
                encontrado = True
        assert encontrado, (esp['filename'], x, y, datos.values.tolist())

    # Excel: hoja «Datos crudos», pares de columnas X Y desde la fila 4.
    ruta = tmp_path / 'r.xlsx'
    export_to_excel(espectros, str(ruta))
    ws = load_workbook(ruta)['Datos crudos']
    for n, esp in enumerate(espectros):
        col = 1 + 3 * n
        filas = range(4, 4 + len(esp['dataframe']))
        xs = [ws.cell(row=f, column=col).value for f in filas]
        ys = [ws.cell(row=f, column=col + 1).value for f in filas]
        assert xs == esp['dataframe']['x'].tolist()
        assert ys == esp['dataframe']['y'].tolist()
        assert ws.cell(row=4 + len(esp['dataframe']), column=col + 1).value is None
