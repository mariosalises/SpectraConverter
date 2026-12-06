"""
Genera los archivos sintéticos de tests/fixtures/sinteticos/.

Son inventados: no vienen de ningún equipo real. Se generan con este script
para controlar los bytes exactos (codificación, BOM, saltos de línea).
Si cambias algo aquí, vuelve a ejecutarlo y revisa los tests:

    venv/bin/python tests/fixtures/generar_sinteticos.py
"""
import os

DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sinteticos')

ARCHIVOS = {
    # nombre: (texto, codificación, salto de línea)
    'tabulador_punto.txt': (
        "Equipo: Sintetico UV\nFecha: 2026-01-15\n\nWavelength (nm)\tAbs\n"
        "400.0\t0.100\n401.0\t0.200\n402.0\t0.300\n403.0\t0.250\n",
        'utf-8', '\n'),
    'espacios.asc': (
        "400 1.5\n401 2.5\n402 3.5\n",
        'utf-8', '\n'),
    'csv_coma_punto.csv': (
        "nm,abs\n400,0.1\n401,0.2\n402,0.3\n",
        'utf-8', '\n'),
    'csv_puntoycoma_coma.csv': (
        "Longitud de onda (nm);Absorbancia\n400;0,1\n401;0,2\n402;0,3\n",
        'utf-8', '\r\n'),
    'csv_puntoycoma_final.csv': (
        "x;y;\n1;10;\n2;20;\n3;30;\n",
        'utf-8', '\n'),
    'cabecera_latin1.txt': (
        "Temperatura: 25 °C\nOperador: Muñoz\nRendija = 5 µm\n400 0.1\n401 0.2\n402 0.3\n",
        'cp1252', '\n'),
    'bom_utf8.txt': (
        "﻿400\t0.1\n401\t0.2\n402\t0.3\n",
        'utf-8', '\n'),
    'cabecera_numerica.txt': (
        "Parametros\n5 25\n\nnm abs\n400 0.1\n401 0.2\n402 0.3\n403 0.4\n",
        'utf-8', '\n'),
    'varias_y.txt': (
        "Tiempo (s)\tA (u.a.)\tB (u.a.)\tC\n0\t1\t10\t100\n1\t2\t20\t200\n2\t3\t30\t300\n",
        'utf-8', '\n'),
    'x_descendente.txt': (
        "800 0.01\n799 0.02\n798 0.03\n797 0.04\n",
        'utf-8', '\n'),
    'cientifica.txt': (
        "1.0E+02\t1.5e-07\n2.0E+02\t-2.5E-07\n3.0E+02\t3e-7\n",
        'utf-8', '\n'),
    'cientifica_coma.csv': (
        "1;1,5E-07\n2;2,5E-07\n3;3,5E-07\n",
        'utf-8', '\n'),
    'lineas_vacias.txt': (
        "400 0.1\n\n401 0.2\n   \n402 0.3\n",
        'utf-8', '\n'),
    'truncado.txt': (
        "400 0.1\n401 0.2\n402 0.3\n403",
        'utf-8', '\n'),
    'linea_danada.txt': (
        "400 0.1\n401 NaN\n402 0.3\n403 0.4\n",
        'utf-8', '\n'),
    'pie_y_bloque.txt': (
        "400 0.1\n401 0.2\n402 0.3\nFin de medida\n500 7\n",
        'utf-8', '\n'),
    'dos_bloques.txt': (
        "Muestra\n400 0.1\n401 0.2\n402 0.3\nBlanco\n400 0.01\n401 0.02\n",
        'utf-8', '\n'),
    'x_repetida.txt': (
        "400 0.1\n401 0.2\n401 0.25\n402 0.3\n",
        'utf-8', '\n'),
    'vacio.txt': ("", 'utf-8', '\n'),
    'solo_cabecera.txt': ("Equipo: X\nSin datos\n", 'utf-8', '\n'),
    'una_columna.txt': ("400\n401\n402\n", 'utf-8', '\n'),
    'crlf.txt': ("400\t0.1\n401\t0.2\n402\t0.3\n", 'utf-8', '\r\n'),
    # --- Añadidos por el verificador (también sintéticos) ---
    'csv_coma_enteros.csv': ("x,y\n400,1\n401,2\n402,3\n", 'utf-8', '\n'),
    'tab_y_espacios_mezclados.txt': ("400\t0.1\n401 0.2\n402\t0.3\n403  0.4\n", 'utf-8', '\n'),
    'decimal_coma_sep_espacio.txt': ("400,5 0,1\n401,5 0,2\n402,5 0,3\n", 'utf-8', '\n'),
    'utf16_bom.txt': ("400\t0.1\n401\t0.2\n402\t0.3\n", 'utf-16', '\n'),
    'cr_solo.txt': ("400 0.1\n401 0.2\n402 0.3\n", 'utf-8', '\r'),
    'campos_distintos.txt': ("400 0.1\n401 0.2 9\n402 0.3\n403 0.4\n", 'utf-8', '\n'),
    'celda_vacia_csv.csv': ("x;y;z\n1;2;3\n2;;4\n3;5;6\n4;7;8\n", 'utf-8', '\n'),
    # Línea de parámetros numérica pegada a los datos, sin línea en blanco.
    'cabecera_numerica_pegada.txt': (
        "Puntos\n3 1\n400 0.1\n401 0.2\n402 0.3\n",
        'utf-8', '\n'),
    # CSV con todos los campos entre comillas (habitual al exportar desde hojas de cálculo).
    'csv_comillas.csv': (
        '"nm","abs"\n"400","0.1"\n"401","0.2"\n"402","0.3"\n',
        'utf-8', '\n'),
    # Cabecera con líneas que Excel interpretaría como fórmula.
    'cabecera_formula.txt': (
        "=SUM(A1:A3)\nNota: -prueba\n400 0.1\n401 0.2\n402 0.3\n",
        'utf-8', '\n'),
}


def generar():
    os.makedirs(DIR, exist_ok=True)
    for nombre, (texto, cod, salto) in ARCHIVOS.items():
        datos = texto.replace('\n', salto)
        bom = datos.startswith('﻿')
        if bom:
            datos = datos[1:]
        contenido = (b'\xef\xbb\xbf' if bom else b'') + datos.encode(cod)
        with open(os.path.join(DIR, nombre), 'wb') as f:
            f.write(contenido)


if __name__ == '__main__':
    generar()
    print(f"{len(ARCHIVOS)} archivos en {DIR}")
