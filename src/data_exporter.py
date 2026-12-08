# spectraconverter_v4/src/data_exporter.py
"""
Exportación a Excel (.xlsx) y a texto delimitado para Origin.

Reglas que se cumplen aquí:
- No se inventa ningún dato: no se interpola, no se extrapola y no se
  rellena con ceros. Si los espectros tienen rejillas X distintas, cada uno
  lleva su propia columna X y las celdas que sobran quedan vacías.
- Los valores no se redondean: en Origin, exactos (repr); en Excel, con las
  16 cifras significativas que escribe openpyxl (Excel trabaja con 15).
- Nunca se sobrescribe un archivo existente salvo que se pida explícitamente
  (sobrescribir=True), y nunca se escribe sobre un archivo de entrada.
"""

import math
import os

import numpy as np
from openpyxl import Workbook
from openpyxl.chart import Reference, ScatterChart, Series
from openpyxl.styles import Alignment, Font

EXTENSION_ORIGIN = '.dat'


class ErrorExportacion(Exception):
    pass


# --------------------------------------------------------------------------
# Comprobaciones previas
# --------------------------------------------------------------------------

def rutas_de_salida(ruta_base, formatos=('excel', 'origin')):
    """
    Rutas que genera una exportación a partir del nombre elegido, solo de los
    formatos pedidos. Con los dos, el de Origin lleva «_Origin» para no
    confundirlo; con uno solo, se llama como ha elegido el usuario.
    """
    base, _ = os.path.splitext(ruta_base)
    rutas = {}
    if 'excel' in formatos:
        rutas['excel'] = base + '.xlsx'
    if 'origin' in formatos:
        rutas['origin'] = base + ('_Origin' if 'excel' in formatos else '') + EXTENSION_ORIGIN
    return rutas


def _misma_ruta(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def comprobar_salidas(rutas_salida, rutas_entrada):
    """
    Devuelve (existentes, coinciden_con_entrada).
    - existentes: rutas de salida que ya existen (hay que preguntar).
    - coinciden_con_entrada: rutas de salida que son archivos de medidas
      cargados (no se permite escribir ahí nunca).
    """
    existentes = [r for r in rutas_salida if os.path.exists(r)]
    coinciden = [r for r in rutas_salida
                 if os.path.exists(r) and any(_misma_ruta(r, e) for e in rutas_entrada)]
    return existentes, coinciden


def _preparar_destino(ruta, sobrescribir, rutas_entrada):
    if any(os.path.exists(ruta) and _misma_ruta(ruta, e) for e in rutas_entrada):
        raise ErrorExportacion(f"No se puede escribir sobre un archivo de medidas: {ruta}")
    if os.path.exists(ruta) and not sobrescribir:
        raise FileExistsError(ruta)


def _comprobar_valores(spectra_data, para_excel=False):
    """
    Rechaza valores que no se pueden exportar sin cambiarlos: NaN, infinitos
    y, en Excel, números fuera de su rango (Excel no admite más de ~1e308 ni
    números subnormales). Mejor un error claro que una celda vacía en silencio.
    """
    problemas = []
    for spec in spectra_data:
        for nombre_df, df in (('procesado', spec.get('processed_dataframe')), ('crudo', spec['dataframe'])):
            if df is None:
                continue
            for col in ('x', 'y'):
                for i, v in enumerate(df[col].tolist()):
                    malo = not math.isfinite(v)
                    if not malo and para_excel and v != 0:
                        malo = abs(v) > 9.99e307 or abs(v) < 2.2250738585072014e-308
                    if malo:
                        problemas.append(f"{spec['filename']} ({nombre_df}), punto {i + 1}, {col.upper()} = {v!r}")
    if problemas:
        destino = "Excel" if para_excel else "el archivo"
        lista = "\n".join(problemas[:10]) + (f"\n... y {len(problemas) - 10} más" if len(problemas) > 10 else "")
        raise ErrorExportacion(f"Hay valores que no se pueden guardar en {destino} sin cambiarlos:\n{lista}")


def _poner(ws, fila, col, valor):
    """Escribe una celda. Un texto que empieza por '=' se guarda como texto, no como fórmula."""
    celda = ws.cell(row=fila, column=col, value=valor)
    if isinstance(valor, str) and valor.startswith('='):
        celda.data_type = 's'
    return celda


# --------------------------------------------------------------------------
# Datos de cada espectro
# --------------------------------------------------------------------------

def _df_exportado(spec):
    return spec['processed_dataframe'] if spec.get('processed_dataframe') is not None else spec['dataframe']


def normalizado(spec):
    """
    (valores y / máximo, máximo) de los datos exportados, o (None, motivo) si
    no se puede: sin máximo positivo no hay normalización que tenga sentido.
    """
    y = _df_exportado(spec)['y']
    maximo = float(y.max()) if len(y) else float('nan')
    if not (math.isfinite(maximo) and maximo > 0):
        return None, f"no se puede normalizar: el máximo es {maximo:g}"
    valores = (y / maximo).tolist()
    if any(v != 0 and abs(v) < 2.2250738585072014e-308 for v in valores):
        return None, "no se puede normalizar: salen valores demasiado pequeños para guardarlos"
    return valores, maximo


def no_normalizables(spectra_data):
    """[(nombre, motivo)] de los espectros que no se pueden normalizar."""
    return [(s['filename'], m) for s in spectra_data for v, m in [normalizado(s)] if v is None]


def _estado(spec):
    """Texto con lo que se ha hecho a los datos exportados de este espectro."""
    partes = []
    if spec.get('processed_dataframe') is not None and spec.get('procesado'):
        partes.append(f"Procesado: {spec['procesado']}")
    elif spec.get('processed_dataframe') is not None:
        partes.append("Procesado")
    else:
        partes.append("Datos crudos")
    n = len(spec.get('ediciones') or [])
    if n:
        partes.append(f"{n} valores editados a mano")
    return '. '.join(partes)


def _etiqueta(columna, por_defecto):
    return columna.etiqueta if columna is not None else por_defecto


def _nombre(columna, por_defecto):
    return columna.nombre if columna is not None else por_defecto


def _unidad(columna):
    return columna.unidad if columna is not None else ''


def _etiqueta_comun(columnas, por_defecto):
    etiquetas = {c.etiqueta for c in columnas if c is not None}
    return etiquetas.pop() if len(etiquetas) == 1 else por_defecto


# --------------------------------------------------------------------------
# Excel
# --------------------------------------------------------------------------

def _escribir_bloques(ws, spectra_data, usar_procesado, con_normalizado=False):
    """
    Cada espectro en dos columnas (tres con la normalizada): fila 1 nombre,
    2 estado, 3 cabeceras, 4+ datos. Devuelve el paso entre bloques.
    """
    negrita = Font(bold=True)
    anchura = 3 if con_normalizado else 2
    for i, spec in enumerate(spectra_data):
        col = i * (anchura + 1) + 1
        df = _df_exportado(spec) if usar_procesado else spec['dataframe']
        ws.merge_cells(start_row=1, start_column=col, end_row=1, end_column=col + anchura - 1)
        celda = _poner(ws, 1, col, spec['filename'])
        celda.font = negrita
        celda.alignment = Alignment(horizontal='center')
        ws.merge_cells(start_row=2, start_column=col, end_row=2, end_column=col + anchura - 1)
        estado = _estado(spec) if usar_procesado else "Datos crudos (tal como se leyeron)"
        _poner(ws, 2, col, estado)
        _poner(ws, 3, col, _etiqueta(spec.get('x_col'), 'X')).font = negrita
        _poner(ws, 3, col + 1, _etiqueta(spec.get('y_col'), 'Y')).font = negrita
        for fila, (x, y) in enumerate(zip(df['x'].tolist(), df['y'].tolist()), start=4):
            _poner(ws, fila, col, x)
            _poner(ws, fila, col + 1, y)
        if con_normalizado:
            valores, maximo = normalizado(spec)
            if valores is None:
                _poner(ws, 3, col + 2, f"Normalizado: {maximo}").font = negrita
            else:
                _poner(ws, 3, col + 2, f"Normalizado (y / {maximo:.15g})").font = negrita
                for fila, v in enumerate(valores, start=4):
                    _poner(ws, fila, col + 2, v)
    return anchura + 1


def _hoja_lectura(ws, spectra_data):
    negrita = Font(bold=True)
    fila = 1
    _poner(ws, fila, 1, "Origen de los datos y avisos de lectura").font = negrita
    fila += 2
    lecturas_vistas = set()
    for spec in spectra_data:
        lectura = spec.get('lectura')
        _poner(ws, fila, 1, spec['filename']).font = negrita
        fila += 1
        filas = [
            ("Archivo", spec.get('ruta', '')),
            ("Columna X", _etiqueta(spec.get('x_col'), 'X')),
            ("Columna Y", _etiqueta(spec.get('y_col'), 'Y')),
        ]
        for eje in ('x', 'y'):
            archivo = spec.get(f'{eje}_col_archivo')
            if archivo is not None and archivo != spec.get(f'{eje}_col'):
                filas.append((f"Columna {eje.upper()} en el archivo", archivo.etiqueta))
        filas += [
            ("Estado", _estado(spec)),
        ]
        if lectura is not None:
            filas += [
                ("Codificación", lectura.codificacion),
                ("Separador", lectura.separador),
                ("Decimal", lectura.decimal),
                ("Líneas de datos", f"{lectura.linea_inicio}-{lectura.linea_fin}"),
                ("Puntos", len(spec['dataframe'])),
            ]
        for clave, valor in filas:
            _poner(ws, fila, 1, clave)
            _poner(ws, fila, 2, valor)
            fila += 1
        for ed in spec.get('ediciones') or []:
            _poner(ws, fila, 1, "Edición manual")
            _poner(ws, fila, 2, ed)
            fila += 1
        if lectura is not None and id(lectura) not in lecturas_vistas:
            lecturas_vistas.add(id(lectura))
            for aviso in lectura.avisos:
                _poner(ws, fila, 1, "Aviso")
                _poner(ws, fila, 2, aviso)
                fila += 1
            for clave, valor in lectura.metadatos.items():
                _poner(ws, fila, 1, f"Metadato: {clave}")
                _poner(ws, fila, 2, valor)
                fila += 1
            if lectura.cabecera:
                _poner(ws, fila, 1, "Cabecera original")
                for linea in lectura.cabecera:
                    _poner(ws, fila, 2, linea)
                    fila += 1
        fila += 1
    ws.column_dimensions['A'].width = 22
    ws.column_dimensions['B'].width = 80


def export_to_excel(spectra_data, output_path, sobrescribir=False, rutas_entrada=(), con_normalizado=False):
    """
    Exporta datos (procesados o crudos), datos crudos y origen/metadatos, con
    gráfica. Con con_normalizado, la hoja "Datos" lleva además una columna
    y / máximo por espectro (vacía, con el motivo, si no se puede).
    """
    if not spectra_data:
        raise ErrorExportacion("No hay espectros para exportar.")
    _comprobar_valores(spectra_data, para_excel=True)
    _preparar_destino(output_path, sobrescribir, rutas_entrada)

    wb = Workbook()
    ws = wb.active
    ws.title = "Datos"
    paso = _escribir_bloques(ws, spectra_data, usar_procesado=True, con_normalizado=con_normalizado)
    _escribir_bloques(wb.create_sheet("Datos crudos"), spectra_data, usar_procesado=False)
    _hoja_lectura(wb.create_sheet("Lectura y metadatos"), spectra_data)

    chart = ScatterChart()
    chart.title = "Espectros"
    chart.style = 13
    chart.x_axis.title = _etiqueta_comun([s.get('x_col') for s in spectra_data], "X")
    chart.y_axis.title = _etiqueta_comun([s.get('y_col') for s in spectra_data], "Y")
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    chart.legend.position = 'b'
    for i, spec in enumerate(spectra_data):
        n = len(_df_exportado(spec))
        if n == 0:
            continue
        col = i * paso + 1
        x_ref = Reference(ws, min_col=col, min_row=4, max_row=3 + n)
        y_ref = Reference(ws, min_col=col + 1, min_row=4, max_row=3 + n)
        serie = Series(y_ref, x_ref, title=spec['filename'])
        serie.marker.symbol = 'none'
        chart.series.append(serie)
    ws.add_chart(chart, ws.cell(row=4, column=len(spectra_data) * paso + 1).coordinate)

    wb.save(output_path)


# --------------------------------------------------------------------------
# Origin
# --------------------------------------------------------------------------

def _texto_celda(texto):
    return str(texto).replace('\t', ' ').replace('\r', ' ').replace('\n', ' ')


def _numero(valor, decimal):
    texto = repr(float(valor))
    if texto.endswith('.0'):
        texto = texto[:-2]
    return texto.replace('.', ',') if decimal == ',' else texto


def _x_compartida(spectra_data):
    primera = _df_exportado(spectra_data[0])['x'].to_numpy()
    return all(np.array_equal(_df_exportado(s)['x'].to_numpy(), primera) for s in spectra_data[1:])


def export_to_origin(spectra_data, output_path, decimal=',', sobrescribir=False, rutas_entrada=(),
                     con_normalizado=False):
    """
    Texto delimitado por tabuladores para importar en Origin.

    Cabecera (según los valores por defecto de impASC de Origin):
      fila 1 = nombre largo, fila 2 = unidades, fila 3 = comentarios.
    Si todos los espectros tienen exactamente la misma X se escribe una sola
    columna X; si no, pares X Y por espectro. Las celdas sin dato quedan
    vacías. Con con_normalizado, cada Y va seguida de su columna y / máximo.
    Devuelve True si la X es compartida.
    """
    if not spectra_data:
        raise ErrorExportacion("No hay espectros para exportar.")
    if decimal not in ('.', ','):
        raise ValueError("decimal debe ser '.' o ','")
    _comprobar_valores(spectra_data)
    _preparar_destino(output_path, sobrescribir, rutas_entrada)

    compartida = _x_compartida(spectra_data)
    columnas = []   # (nombre largo, unidad, comentario, valores)
    if compartida:
        x0 = spectra_data[0]
        columnas.append((_nombre(x0.get('x_col'), 'X'), _unidad(x0.get('x_col')), '',
                         _df_exportado(x0)['x'].tolist()))
    for spec in spectra_data:
        df = _df_exportado(spec)
        comentario = f"{spec.get('archivo', spec['filename'])}. {_estado(spec)}"
        if not compartida:
            columnas.append((_nombre(spec.get('x_col'), 'X'), _unidad(spec.get('x_col')),
                             spec['filename'], df['x'].tolist()))
        columnas.append((spec['filename'], _unidad(spec.get('y_col')), comentario, df['y'].tolist()))
        if con_normalizado:
            valores, maximo = normalizado(spec)
            columnas.append((f"{spec['filename']} · normalizado", '',
                             f"y / {maximo:.15g}" if valores is not None else f"Sin datos: {maximo}",
                             valores or []))

    n_filas = max(len(c[3]) for c in columnas)
    lineas = [
        '\t'.join(_texto_celda(c[0]) for c in columnas),
        '\t'.join(_texto_celda(c[1]) for c in columnas),
        '\t'.join(_texto_celda(c[2]) for c in columnas),
    ]
    for i in range(n_filas):
        lineas.append('\t'.join(_numero(c[3][i], decimal) if i < len(c[3]) else '' for c in columnas))

    with open(output_path, 'w', encoding='utf-8-sig', newline='') as f:
        f.write('\r\n'.join(lineas) + '\r\n')
    return compartida
