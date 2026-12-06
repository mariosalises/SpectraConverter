import hashlib
import os

import pytest

from conftest import FIXTURES, fixture
from src.data_parser import (
    EXTENSIONES_ADMITIDAS, espectros_desde_lectura, etiquetas_unicas, leer_archivo,
)


def valores(res):
    return res.datos.values.tolist()


def test_tabulador_con_metadatos_y_unidades():
    res = leer_archivo(fixture('tabulador_punto.txt'))
    assert res.ok, res.error
    assert valores(res) == [[400.0, 0.1], [401.0, 0.2], [402.0, 0.3], [403.0, 0.25]]
    assert res.separador == 'tabulador' and res.decimal == '.'
    assert [c.nombre for c in res.columnas] == ['Wavelength', 'Abs']
    assert res.columnas[0].unidad == 'nm'
    assert res.metadatos == {'Equipo': 'Sintetico UV', 'Fecha': '2026-01-15'}
    assert res.cabecera[0] == 'Equipo: Sintetico UV'
    assert res.avisos == []


def test_espacios_sin_cabecera():
    res = leer_archivo(fixture('espacios.asc'))
    assert valores(res) == [[400, 1.5], [401, 2.5], [402, 3.5]]
    assert [c.nombre for c in res.columnas] == ['Columna 1', 'Columna 2']


def test_csv_coma_y_punto():
    res = leer_archivo(fixture('csv_coma_punto.csv'))
    assert res.ok, res.error
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3]]
    assert res.separador == 'coma' and res.decimal == '.'
    assert [c.nombre for c in res.columnas] == ['nm', 'abs']


def test_csv_punto_y_coma_decimal_coma_crlf():
    res = leer_archivo(fixture('csv_puntoycoma_coma.csv'))
    assert res.ok, res.error
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3]]
    assert res.separador == 'punto y coma' and res.decimal == ','
    assert res.columnas[0].etiqueta == 'Longitud de onda (nm)'


def test_csv_separador_al_final_de_linea():
    res = leer_archivo(fixture('csv_puntoycoma_final.csv'))
    assert valores(res) == [[1, 10], [2, 20], [3, 30]]
    assert [c.nombre for c in res.columnas] == ['x', 'y']


def test_cabecera_latin1_no_rompe_y_avisa():
    res = leer_archivo(fixture('cabecera_latin1.txt'))
    assert res.ok, res.error
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3]]
    assert res.codificacion == 'Windows-1252'
    assert res.metadatos['Temperatura'] == '25 °C'
    assert res.metadatos['Operador'] == 'Muñoz'
    assert res.metadatos['Rendija'] == '5 µm'
    assert any('no es UTF-8' in a for a in res.avisos)


def test_bom_no_pierde_el_primer_punto():
    res = leer_archivo(fixture('bom_utf8.txt'))
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3]]
    assert res.codificacion == 'UTF-8 con BOM'


def test_lineas_numericas_de_cabecera_no_son_datos():
    res = leer_archivo(fixture('cabecera_numerica.txt'))
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3], [403, 0.4]]
    assert [c.nombre for c in res.columnas] == ['nm', 'abs']
    assert any('línea' in a and '2' in a for a in res.avisos), res.avisos


def test_varias_columnas_y():
    res = leer_archivo(fixture('varias_y.txt'))
    assert valores(res) == [[0, 1, 10, 100], [1, 2, 20, 200], [2, 3, 30, 300]]
    assert [c.etiqueta for c in res.columnas] == ['Tiempo (s)', 'A (u.a.)', 'B (u.a.)', 'C']
    espectros = espectros_desde_lectura(res)
    assert [e['filename'] for e in espectros] == [
        'varias_y.txt · A', 'varias_y.txt · B', 'varias_y.txt · C']
    assert espectros[1]['dataframe'].values.tolist() == [[0, 10], [1, 20], [2, 30]]
    assert espectros[0]['x_col'].etiqueta == 'Tiempo (s)'


def test_x_descendente_se_respeta_el_orden():
    res = leer_archivo(fixture('x_descendente.txt'))
    assert valores(res)[0] == [800, 0.01]
    assert res.avisos == []


def test_notacion_cientifica_con_punto_y_con_coma():
    res = leer_archivo(fixture('cientifica.txt'))
    assert valores(res) == [[100, 1.5e-07], [200, -2.5e-07], [300, 3e-07]]
    res = leer_archivo(fixture('cientifica_coma.csv'))
    assert valores(res) == [[1, 1.5e-07], [2, 2.5e-07], [3, 3.5e-07]]
    assert res.decimal == ','


def test_lineas_vacias_intercaladas():
    res = leer_archivo(fixture('lineas_vacias.txt'))
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3]]


def test_linea_truncada_se_avisa():
    res = leer_archivo(fixture('truncado.txt'))
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3]]
    assert any('4' in a and 'NO se han leído' in a for a in res.avisos), res.avisos


def test_linea_danada_se_salta_y_se_avisa():
    res = leer_archivo(fixture('linea_danada.txt'))
    assert valores(res) == [[400, 0.1], [402, 0.3], [403, 0.4]]
    assert any('saltado 1' in a and 'líneas 2' in a for a in res.avisos), res.avisos


def test_pie_y_numeros_tras_el_pie_no_se_mezclan():
    res = leer_archivo(fixture('pie_y_bloque.txt'))
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3]]
    assert res.pie == ['Fin de medida', '500 7']
    assert any('líneas 5' in a for a in res.avisos), res.avisos


def test_dos_bloques_se_lee_el_mas_largo_y_se_avisa():
    res = leer_archivo(fixture('dos_bloques.txt'))
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3]]
    assert any('2 bloques' in a for a in res.avisos), res.avisos


def test_x_repetida_se_avisa():
    res = leer_archivo(fixture('x_repetida.txt'))
    assert len(res.datos) == 4
    assert any('repetidos' in a for a in res.avisos)


def test_crlf():
    res = leer_archivo(fixture('crlf.txt'))
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3]]


@pytest.mark.parametrize('nombre', ['vacio.txt', 'solo_cabecera.txt', 'una_columna.txt'])
def test_archivos_sin_datos_dan_error_claro(nombre):
    res = leer_archivo(fixture(nombre))
    assert not res.ok
    assert res.error


def test_archivo_inexistente(tmp_path):
    res = leer_archivo(str(tmp_path / 'no_existe.txt'))
    assert not res.ok and 'abrir' in res.error


def test_leer_no_modifica_ningun_archivo():
    def huella(ruta):
        st = os.stat(ruta)
        with open(ruta, 'rb') as f:
            return hashlib.sha256(f.read()).hexdigest(), st.st_mtime_ns, st.st_size

    nombres = sorted(n for n in os.listdir(FIXTURES) if n.lower().endswith(EXTENSIONES_ADMITIDAS))
    antes = {n: huella(fixture(n)) for n in nombres}
    for n in nombres:
        leer_archivo(fixture(n))
    assert {n: huella(fixture(n)) for n in nombres} == antes


def test_etiquetas_unicas():
    esp = [{'filename': 'a'}, {'filename': 'a'}, {'filename': 'b'}]
    assert [e['filename'] for e in etiquetas_unicas(esp)] == ['a', 'a (2)', 'b']


def test_el_parser_no_escribe_en_disco():
    """Ninguna función del parser abre archivos en modo escritura."""
    import inspect
    import src.data_parser as mod
    codigo = inspect.getsource(mod)
    for modo in ("'w'", '"w"', "'a'", "'wb'", "'ab'", "'r+'", "to_csv", "to_excel"):
        assert modo not in codigo, modo
