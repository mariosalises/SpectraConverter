"""
Verificador, tercera ronda: regresiones de la detección de pares X Y y de la
fila superior en archivos normales (un espectro o cinética X + varias Y).

Los que fallan documentan fallos; no se marcan xfail para que se vean.
"""
import pytest

from conftest import fixture
from src.data_parser import espectros_desde_lectura, etiquetas_unicas, leer_archivo


def leer(nombre):
    res = leer_archivo(fixture(nombre))
    assert res.ok, res.error
    return res, etiquetas_unicas(espectros_desde_lectura(res))


def avisos_otra_x(res):
    return [a for a in res.avisos if 'parecen otra X' in a]


# ------------------------------------------------- Avisos falsos de "otra X"

@pytest.mark.parametrize('nombre', ['varias_y.txt', 'celda_vacia_csv.csv', 'vf3_td_conversion.csv'])
def test_segunda_columna_no_se_avisa_como_otra_x(nombre):
    # La columna 2 nunca puede ser la X de un par: la X de la columna 1 se quedaría
    # sin ninguna Y. Archivos normales (X + Y con nombres y unidades distintas)
    # no deben recibir el aviso "parecen otra X (pares X Y ...)".
    res, esp = leer(nombre)
    assert not avisos_otra_x(res), res.avisos


# ------------------------------------------------- Metadatos pegados a los nombres

def test_metadato_clave_dos_valores_encima_no_se_pega_en_silencio():
    # "Rango (nm),200,800" justo encima de "nm,A,B": es indistinguible de una fila de
    # tiempos ("Time (s),0,60"), así que se acepta usarla, pero nunca en silencio.
    res, esp = leer('vf3_td_meta_rango_encima.csv')
    nombres = [c.nombre for c in res.columnas]
    if any('Rango' in n for n in nombres):
        assert any('línea 2' in a for a in res.avisos), \
            f"la línea de metadatos 2 se ha pegado a los nombres {nombres} sin aviso: {res.avisos}"
    else:
        assert 'Rango (nm)' in res.metadatos, res.metadatos
