import os

import pandas as pd
import pytest
from openpyxl import load_workbook

from conftest import fixture
from src.data_exporter import (
    ErrorExportacion, comprobar_salidas, export_to_excel, export_to_origin, rutas_de_salida,
)
from src.data_parser import Columna, espectros_desde_lectura, leer_archivo


def espectro(nombre, xs, ys, procesado=None, x_col=Columna('Wavelength', 'nm'),
             y_col=Columna('Abs')):
    return {
        'filename': nombre, 'archivo': nombre, 'ruta': '/no/existe/' + nombre,
        'x_col': x_col, 'y_col': y_col,
        'dataframe': pd.DataFrame({'x': [float(v) for v in xs], 'y': [float(v) for v in ys]}),
        'processed_dataframe': None if procesado is None else pd.DataFrame(
            {'x': [float(v) for v in xs], 'y': [float(v) for v in procesado]}),
        'procesado': 'media móvil (ventana=3, centrada)' if procesado is not None else '',
        'ediciones': [], 'lectura': None,
    }


def leer_origin(ruta, decimal=','):
    """Lee el archivo exportado: 3 filas de cabecera y columnas como listas (None = vacío)."""
    with open(ruta, encoding='utf-8-sig', newline='') as f:
        texto = f.read()
    assert '\r\n' in texto
    filas = [l.split('\t') for l in texto.split('\r\n') if l != '']
    cab, datos = filas[:3], filas[3:]
    n = len(cab[0])
    assert all(len(f) == n for f in filas), "todas las filas deben tener el mismo número de campos"
    cols = []
    for j in range(n):
        col = []
        for f in datos:
            v = f[j]
            col.append(None if v == '' else float(v.replace(',', '.') if decimal == ',' else v))
        cols.append(col)
    return cab, cols


def sin_vacios(col):
    return [v for v in col if v is not None]


# ---------------------------------------------------------------- Origin

def test_origin_x_compartida_ida_y_vuelta(tmp_path):
    a = espectro('A.txt', [400, 401, 402], [0.1, 0.2, 1e-7])
    b = espectro('B.txt', [400, 401, 402], [5, 6, 7], procesado=[5.5, 6, 6.5])
    ruta = tmp_path / 'r_Origin.dat'
    assert export_to_origin([a, b], str(ruta)) is True
    cab, cols = leer_origin(ruta)
    assert cab[0] == ['Wavelength', 'A.txt', 'B.txt']
    assert cab[1] == ['nm', '', '']
    assert 'Datos crudos' in cab[2][1]
    assert 'Procesado: media móvil' in cab[2][2]
    assert cols[0] == [400, 401, 402]
    assert cols[1] == [0.1, 0.2, 1e-7]          # 1e-7 no se pierde
    assert cols[2] == [5.5, 6, 6.5]             # se exporta lo procesado


def test_origin_rejillas_distintas_no_inventa_datos(tmp_path):
    a = espectro('A.txt', [400, 401, 402, 410], [1, 2, 3, 11])
    b = espectro('B.txt', [401.5, 402], [5, 6])
    ruta = tmp_path / 'r.dat'
    assert export_to_origin([a, b], str(ruta), decimal='.') is False
    cab, cols = leer_origin(ruta, decimal='.')
    assert cab[0] == ['Wavelength', 'A.txt', 'Wavelength', 'B.txt']
    assert cols[0] == [400, 401, 402, 410] and cols[1] == [1, 2, 3, 11]
    # B tiene solo sus 2 puntos; el resto, vacío (ni ceros ni interpolación).
    assert cols[2] == [401.5, 402, None, None]
    assert cols[3] == [5, 6, None, None]
    assert 0.0 not in sin_vacios(cols[3])


def test_origin_precision_completa(tmp_path):
    ys = [0.123456789012345, 1.5e-12, -3.25e20, 12345678.875]
    a = espectro('A.txt', [1, 2, 3, 4], ys)
    ruta = tmp_path / 'r.dat'
    export_to_origin([a], str(ruta), decimal=',')
    _, cols = leer_origin(ruta)
    assert cols[1] == ys


def test_origin_nombres_con_acentos_y_parecidos_se_conservan(tmp_path):
    a = espectro('muestra 1.txt', [1, 2], [1, 2])
    b = espectro('muestra_1.txt', [1, 2], [3, 4])
    c = espectro('señal µ.txt', [1, 2], [5, 6])
    ruta = tmp_path / 'r.dat'
    export_to_origin([a, b, c], str(ruta))
    cab, cols = leer_origin(ruta)
    assert cab[0][1:] == ['muestra 1.txt', 'muestra_1.txt', 'señal µ.txt']
    assert cols[1:] == [[1, 2], [3, 4], [5, 6]]


def test_origin_releido_con_el_propio_parser(tmp_path):
    res = leer_archivo(fixture('varias_y.txt'))
    espectros = espectros_desde_lectura(res)
    ruta = tmp_path / 'r.dat'
    export_to_origin(espectros, str(ruta))
    vuelta = leer_archivo(str(ruta))
    assert vuelta.ok, vuelta.error
    assert vuelta.datos.values.tolist() == res.datos.values.tolist()


def test_origin_decimal_invalido(tmp_path):
    with pytest.raises(ValueError):
        export_to_origin([espectro('A', [1], [1])], str(tmp_path / 'r.dat'), decimal=';')


# ---------------------------------------------------------------- Excel

def columna_excel(ws, col, desde=4):
    vals = []
    fila = desde
    while ws.cell(row=fila, column=col).value is not None:
        vals.append(ws.cell(row=fila, column=col).value)
        fila += 1
    return vals


def test_excel_ida_y_vuelta(tmp_path):
    a = espectro('A.txt', [400, 401, 402, 410], [1, 2, 1e-7, 11], procesado=[0.5, 1, 2, 3])
    b = espectro('B.txt', [401.5, 402], [5, 6])
    ruta = tmp_path / 'r.xlsx'
    export_to_excel([a, b], str(ruta))
    wb = load_workbook(ruta)
    assert wb.sheetnames == ['Datos', 'Datos crudos', 'Lectura y metadatos']
    ws = wb['Datos']
    assert ws['A1'].value == 'A.txt' and ws['D1'].value == 'B.txt'
    assert 'Procesado' in ws['A2'].value and ws['D2'].value == 'Datos crudos'
    assert ws['A3'].value == 'Wavelength (nm)' and ws['B3'].value == 'Abs'
    assert columna_excel(ws, 1) == [400, 401, 402, 410]
    assert columna_excel(ws, 2) == [0.5, 1, 2, 3]
    assert columna_excel(ws, 4) == [401.5, 402]
    assert columna_excel(ws, 5) == [5, 6]
    raw = wb['Datos crudos']
    assert columna_excel(raw, 2) == [1, 2, 1e-7, 11]
    # Gráfica: una serie por espectro, con el nombre del archivo y su propio rango.
    chart = ws._charts[0]
    assert len(chart.series) == 2
    assert chart.series[0].tx.v == 'A.txt'
    assert chart.series[1].yVal.numRef.f.endswith('$E$4:$E$5')


def test_excel_hoja_lectura_con_avisos_y_metadatos(tmp_path):
    res = leer_archivo(fixture('cabecera_latin1.txt'))
    espectros = espectros_desde_lectura(res)
    ruta = tmp_path / 'r.xlsx'
    export_to_excel(espectros, str(ruta))
    ws = load_workbook(ruta)['Lectura y metadatos']
    textos = [str(c.value) for fila in ws.iter_rows() for c in fila if c.value is not None]
    assert 'Windows-1252' in textos
    assert 'Metadato: Operador' in textos and 'Muñoz' in textos
    assert any('no es UTF-8' in t for t in textos)


# ---------------------------------------------------------------- Sobrescritura

def test_no_sobrescribe_sin_permiso(tmp_path):
    ruta = tmp_path / 'r.dat'
    ruta.write_text('previo')
    with pytest.raises(FileExistsError):
        export_to_origin([espectro('A', [1], [1])], str(ruta))
    assert ruta.read_text() == 'previo'
    xlsx = tmp_path / 'r.xlsx'
    xlsx.write_text('previo')
    with pytest.raises(FileExistsError):
        export_to_excel([espectro('A', [1], [1])], str(xlsx))
    assert xlsx.read_text() == 'previo'


def test_sobrescribe_si_se_pide(tmp_path):
    ruta = tmp_path / 'r.dat'
    ruta.write_text('previo')
    export_to_origin([espectro('A', [1], [1])], str(ruta), sobrescribir=True)
    assert ruta.read_text(encoding='utf-8-sig').startswith('Wavelength')


def test_nunca_escribe_sobre_un_archivo_de_entrada(tmp_path):
    entrada = tmp_path / 'medida.dat'
    entrada.write_text('400 1\n')
    with pytest.raises(ErrorExportacion):
        export_to_origin([espectro('A', [1], [1])], str(entrada), sobrescribir=True,
                         rutas_entrada=[str(entrada)])
    assert entrada.read_text() == '400 1\n'


def test_rutas_de_salida_y_comprobacion(tmp_path):
    rutas = rutas_de_salida(str(tmp_path / 'Resultados.xlsx'))
    assert rutas['excel'].endswith('Resultados.xlsx')
    assert rutas['origin'].endswith('Resultados_Origin.dat')
    (tmp_path / 'Resultados.xlsx').write_text('x')
    existentes, coinciden = comprobar_salidas(list(rutas.values()), [rutas['excel']])
    assert existentes == [rutas['excel']] and coinciden == [rutas['excel']]
