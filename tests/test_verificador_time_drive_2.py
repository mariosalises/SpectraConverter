"""
Verificador, segunda ronda: archivos con varias medidas (time-drive).

Los que fallan documentan fallos; no se marcan xfail para que se vean.
Reglas: ningún punto puede aparecer, desaparecer ni cambiar de X sin aviso;
ningún metadato puede acabar pegado al nombre de una columna.
"""
from conftest import fixture
from src.data_exporter import export_to_origin
from src.data_parser import espectros_desde_lectura, etiquetas_unicas, leer_archivo


def leer(nombre):
    res = leer_archivo(fixture(nombre))
    assert res.ok, res.error
    return res, etiquetas_unicas(espectros_desde_lectura(res))


def valores(esp):
    return [e['dataframe'].values.tolist() for e in esp]


def nombres_y(esp):
    return [e['y_col'].nombre for e in esp]


SEGUNDA_MEDIDA = [[400.5, 5.0], [401.5, 6.0], [402.5, 7.0]]


# ------------------------------------------------- Puntos que desaparecen

def test_pares_de_longitud_distinta_no_pierden_puntos_en_silencio():
    # La primera medida acaba antes: la última línea es ",,402,7".
    res, esp = leer('vf2_td_pares_longitud_distinta.csv')
    b = [e for e in esp if e['y_col'].nombre == 'B'][0]
    if [402.0, 7.0] not in b['dataframe'].values.tolist():
        assert any('4' in a and 'NO se han leído' in a for a in res.avisos), \
            f"el punto (402, 7) de B desaparece sin aviso; avisos: {res.avisos}"


# ------------------------------------------------- Puntos que cambian de X

def _segunda_medida_con_su_x_o_aviso(nombre):
    res, esp = leer(nombre)
    if SEGUNDA_MEDIDA not in valores(esp):
        assert res.avisos, (
            "la segunda medida se pinta contra la X de la primera (y la X2 sale como espectro) "
            f"sin ningún aviso: {[(e['filename'], e['dataframe'].values.tolist()) for e in esp]}")


def test_pares_con_nombres_de_x_numerados():
    _segunda_medida_con_su_x_o_aviso('vf2_td_pares_nombres_numerados.csv')


def test_pares_x1_y1_x2_y2():
    _segunda_medida_con_su_x_o_aviso('vf2_td_pares_x1_y1_x2_y2.txt')


def test_pares_sin_nombres_con_rejillas_distintas():
    _segunda_medida_con_su_x_o_aviso('vf2_td_pares_sin_nombres_rejillas.txt')


def test_pares_con_x_no_monotona():
    res, esp = leer('vf2_td_pares_x_no_monotona.csv')
    pares = valores(esp)
    if [[402.5, 5.0], [400.5, 6.0], [401.5, 7.0]] not in pares:
        assert res.avisos, f"la columna 'nm' repetida (no monótona) se trata como Y sin aviso: {pares}"


# ------------------------------------------------- Metadatos pegados a nombres

def test_metadato_clave_valor_unidad_no_se_pega_en_pares():
    res, esp = leer('vf2_td_meta_clave_valor_unidad_pares.csv')
    assert nombres_y(esp) == ['Abs', 'Abs'], nombres_y(esp)
    assert 'Scan rate' in res.metadatos, res.metadatos


def test_metadato_de_dos_claves_no_se_pega_en_pares():
    res, esp = leer('vf2_td_meta_dos_claves_pares.csv')
    assert nombres_y(esp) == ['Abs', 'Abs'], nombres_y(esp)
    assert 'Operador' in res.metadatos, res.metadatos


def test_fila_separada_por_linea_en_blanco_no_es_fila_superior():
    res, esp = leer('vf2_td_meta_linea_en_blanco.csv')
    assert nombres_y(esp) == ['A', 'B'], nombres_y(esp)
    assert 'Rango (nm)' in res.metadatos, res.metadatos


def test_nombres_solo_con_unidades_no_toman_el_metadato_de_encima():
    # Ambiguo: es el mismo patrón que "nombres / unidades" de Origin. Se acepta leer
    # la línea de arriba como nombres, pero nunca en silencio.
    res, esp = leer('vf2_td_solo_unidades.csv')
    if 'Instrumento' in [c.nombre for c in res.columnas]:
        assert any('línea 1' in a and 'unidades' in a for a in res.avisos), res.avisos
    else:
        assert 'Instrumento' in res.metadatos, res.metadatos


def test_metadato_con_celda_vacia_no_se_toma_como_nombres():
    # Antes del cambio una línea con celdas vacías nunca era de nombres.
    res, esp = leer('vf2_td_meta_celda_vacia.csv')
    assert res.columnas[0].nombre != 'Comentario', [c.nombre for c in res.columnas]
    assert 'Comentario' in res.metadatos, res.metadatos


# ------------------------------------------------- Nombres que se pierden

def test_fila_de_unidades_solo_en_x_conserva_nombres():
    res, esp = leer('vf2_td_unidades_solo_x.csv')
    assert [c.etiqueta for c in res.columnas] == ['nm (nm)', 'A', 'B'], [c.etiqueta for c in res.columnas]


def test_espacios_linea_truncada_conserva_nombres():
    res, esp = leer('vf2_td_espacios_truncada.txt')
    assert [c.nombre for c in res.columnas] == ['nm', 'A', 'B'], [c.nombre for c in res.columnas]
    assert any('líneas 2' in a for a in res.avisos), res.avisos


# ------------------------------------------------- Casos que deben funcionar

def test_comillas_y_fila_de_muestras_en_pares():
    res, esp = leer('vf2_td_comillas_pares.csv')
    assert nombres_y(esp) == ['Abs · Muestra 1', 'Abs · Muestra 2']
    assert SEGUNDA_MEDIDA in valores(esp)


def test_decimal_coma_y_unidades_en_pares():
    res, esp = leer('vf2_td_coma_unidades_pares.csv')
    assert valores(esp) == [[[400, 0.1], [401, 0.2], [402, 0.3]], [[400.5, 0.5], [401.5, 0.6], [402.5, 0.7]]]
    assert all(e['x_col'].etiqueta == 'nm (nm)' for e in esp)
    assert all(e['y_col'].unidad == 'u.a.' for e in esp)


def test_cinetica_con_y_monotonas_de_nombre_igual_no_crea_pares():
    res, esp = leer('vf2_td_cinetica_nombres_iguales.csv')
    assert len(esp) == 3
    assert all(e['dataframe']['x'].tolist() == [0, 1, 2] for e in esp)
    assert not any('columnas X' in a for a in res.avisos)


# ------------------------------------------------- Exportación Origin: ida y vuelta

def test_origin_ida_y_vuelta_pares_con_rejillas_distintas(tmp_path):
    # Se exportan espectros con X distintas (pares en el .dat) y se vuelve a leer el .dat.
    esp = []
    for nombre in ('vf_td_xyyxy.csv', 'td_pares_xy_rejillas.csv'):
        esp += espectros_desde_lectura(leer_archivo(fixture(nombre)))
    esp = etiquetas_unicas(esp)
    ruta = tmp_path / 'r.dat'
    assert export_to_origin(esp, str(ruta), decimal=',') is False
    res = leer_archivo(str(ruta))
    assert res.ok, res.error
    vuelta = valores(espectros_desde_lectura(res))
    faltan = [e['filename'] for e in esp if e['dataframe'].values.tolist() not in vuelta]
    if faltan:
        assert res.avisos, f"al releer el .dat exportado, {faltan} cambian de X sin aviso; leídos: {vuelta}"


def test_origin_ida_y_vuelta_x_compartida(tmp_path):
    esp = etiquetas_unicas(espectros_desde_lectura(leer_archivo(fixture('td_fila_de_tiempos.txt'))))
    ruta = tmp_path / 'r.dat'
    assert export_to_origin(esp, str(ruta), decimal=',') is True
    res = leer_archivo(str(ruta))
    assert res.ok, res.error
    assert valores(espectros_desde_lectura(res)) == valores(esp)
