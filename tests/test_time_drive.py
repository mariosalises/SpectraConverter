"""Archivos con varias medidas: una X y varias Y, o pares X Y X Y (time-drive, barridos)."""
from conftest import fixture
from src.data_parser import espectros_desde_lectura, etiquetas_unicas, leer_archivo


def leer(nombre):
    res = leer_archivo(fixture(nombre))
    assert res.ok, res.error
    return res, etiquetas_unicas(espectros_desde_lectura(res))


def nombres(espectros):
    return [e['filename'].split(' · ', 1)[1] for e in espectros]


def test_tiempos_en_los_nombres_de_columna():
    res, esp = leer('td_tiempos_en_nombres.txt')
    assert nombres(esp) == ['0 s', '60 s', '120 s']
    assert all(e['x_col'].etiqueta == 'Wavelength (nm)' for e in esp)
    assert esp[1]['dataframe'].values.tolist() == [[400, 0.2], [401, 0.21], [402, 0.22]]


def test_nombres_repetidos_se_distinguen():
    _, esp = leer('td_nombres_repetidos.txt')
    assert nombres(esp) == ['Abs', 'Abs (2)', 'Abs (3)']


def test_fila_de_tiempos_encima_de_los_nombres():
    res, esp = leer('td_fila_de_tiempos.txt')
    assert nombres(esp) == ['Abs · Time (s) 0', 'Abs · Time (s) 60', 'Abs · Time (s) 120']
    assert esp[2]['dataframe']['y'].tolist() == [0.3, 0.31, 0.32]
    assert res.cabecera[0].startswith('Time (s)')      # la línea original se conserva


def test_primera_celda_vacia_no_pierde_los_tiempos():
    _, esp = leer('td_primera_celda_vacia.csv')
    assert nombres(esp) == ['0', '60', '120']
    assert esp[0]['dataframe'].values.tolist() == [[400, 0.1], [401, 0.11], [402, 0.12]]


def test_pares_xy_no_crean_espectros_falsos():
    res, esp = leer('td_pares_xy.csv')
    assert len(esp) == 2, [e['filename'] for e in esp]
    assert nombres(esp) == ['Abs · Muestra_0s', 'Abs · Muestra_60s']
    assert esp[0]['dataframe'].values.tolist() == [[400, 0.1], [401, 0.11], [402, 0.12]]
    assert esp[1]['dataframe'].values.tolist() == [[400, 0.2], [401, 0.21], [402, 0.22]]
    assert all(e['x_col'].nombre == 'Wavelength' for e in esp)


def test_pares_xy_con_rejillas_distintas_usan_su_propia_x():
    _, esp = leer('td_pares_xy_rejillas.csv')
    assert len(esp) == 2
    assert esp[0]['dataframe']['x'].tolist() == [400, 401, 402]
    assert esp[1]['dataframe']['x'].tolist() == [400.5, 401.5, 402.5]
    assert esp[1]['dataframe']['y'].tolist() == [0.2, 0.21, 0.22]


def test_metadato_de_dos_campos_no_se_toma_como_fila_de_tiempos():
    res, esp = leer('td_metadato_encima.csv')
    assert nombres(esp) == ['A', 'B', 'C']
    assert res.metadatos == {'Equipo': 'Sintetico'}


def test_exportacion_origin_de_pares_xy(tmp_path):
    from src.data_exporter import export_to_origin
    _, esp = leer('td_pares_xy_rejillas.csv')
    ruta = tmp_path / 'r.dat'
    assert export_to_origin(esp, str(ruta), decimal='.') is False   # cada una con su X
    filas = open(ruta, encoding='utf-8-sig').read().splitlines()
    assert filas[3].split('\t') == ['400', '0.1', '400.5', '0.2']
