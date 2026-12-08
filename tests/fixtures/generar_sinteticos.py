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
    # Saltos «\r\r\n», como los de algunos programas de Windows.
    'cr_cr_lf.txt': ("Equipo: X\nnm\tA\n400\t0.1\n401\t0.2\n402\t0.3\n403\t0.4\n", 'utf-8', '\r\r\n'),
    # Saltos «\n\r» (al revés), como el .asc de UV-Vis del usuario.
    'lf_cr.asc': ("1000.00 -0.0119 \n998.00 -0.0123 \n996.00 -0.0121 \n994.00 -0.0122 \n", 'utf-8', '\n\r'),
    # Una línea en blanco entre cada línea de datos.
    'doble_espacio.txt': ("nm\tA\n\n400\t0.1\n\n401\t0.2\n\n402\t0.3\n", 'utf-8', '\r\n'),
    # Un hueco de verdad en medio de los datos: este sí se avisa.
    'hueco_en_datos.txt': ("400\t0.1\n401\t0.2\n\n402\t0.3\n403\t0.4\n", 'utf-8', '\n'),
    # Números sueltos en la cabecera, separados de los datos por texto: parámetros.
    'numeros_sueltos_cabecera.txt': ("1\n3\nRango 300:380-600\nX\tY\n400\t0.1\n401\t0.2\n402\t0.3\n",
                                     'utf-8', '\r\n'),
    # Un número suelto justo encima de los datos: puede ser una fila truncada, se avisa.
    'numero_suelto_pegado.txt': ("X\tY\n5\n400\t0.1\n401\t0.2\n402\t0.3\n", 'utf-8', '\n'),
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
    # --- Time-drive / varias medidas en un archivo (sintéticos) ---
    'td_tiempos_en_nombres.txt': (
        "Wavelength (nm)\t0 s\t60 s\t120 s\n400\t0.1\t0.2\t0.3\n401\t0.11\t0.21\t0.31\n"
        "402\t0.12\t0.22\t0.32\n", 'utf-8', '\n'),
    'td_nombres_repetidos.txt': (
        "Wavelength (nm)\tAbs\tAbs\tAbs\n400\t0.1\t0.2\t0.3\n401\t0.11\t0.21\t0.31\n"
        "402\t0.12\t0.22\t0.32\n", 'utf-8', '\n'),
    'td_fila_de_tiempos.txt': (
        "Time (s)\t0\t60\t120\nWavelength (nm)\tAbs\tAbs\tAbs\n"
        "400\t0.1\t0.2\t0.3\n401\t0.11\t0.21\t0.31\n402\t0.12\t0.22\t0.32\n", 'utf-8', '\n'),
    'td_primera_celda_vacia.csv': (
        ";0;60;120\n400;0,1;0,2;0,3\n401;0,11;0,21;0,31\n402;0,12;0,22;0,32\n", 'utf-8', '\n'),
    'td_pares_xy.csv': (
        "Muestra_0s,,Muestra_60s,\nWavelength (nm),Abs,Wavelength (nm),Abs\n"
        "400,0.1,400,0.2\n401,0.11,401,0.21\n402,0.12,402,0.22\n", 'utf-8', '\n'),
    # Pares X Y con rejillas X distintas en cada medida.
    'td_pares_xy_rejillas.csv': (
        "Wavelength (nm),Abs,Wavelength (nm),Abs\n400,0.1,400.5,0.2\n401,0.11,401.5,0.21\n"
        "402,0.12,402.5,0.22\n", 'utf-8', '\n'),
    # Una línea de metadatos de 2 campos encima de los nombres no debe tomarse como fila de tiempos.
    'td_metadato_encima.csv': (
        "Equipo,Sintetico\nnm,A,B,C\n400,1,2,3\n401,4,5,6\n402,7,8,9\n", 'utf-8', '\n'),
    # --- Verificador: casos límite de varias medidas (sintéticos) ---
    # Una Y que por casualidad vale lo mismo que X (p. ej. canal de referencia).
    'vf_td_y_igual_a_x.txt': (
        "nm\tRef\tAbs\n400\t400\t0.1\n401\t401\t0.2\n402\t402\t0.3\n", 'utf-8', '\n'),
    # Sin nombres: la segunda columna es un índice que coincide con X.
    'vf_td_indice_igual_a_x.txt': (
        "1\t1\t0.5\n2\t2\t0.6\n3\t3\t0.7\n", 'utf-8', '\n'),
    # Columna constante igual a una X constante.
    'vf_td_constante.txt': (
        "nm\tA\tB\n5\t5\t1\n5\t5\t2\n5\t5\t3\n", 'utf-8', '\n'),
    # Nombres "Columna 1" repetidos con valores distintos de X.
    'vf_td_nombre_columna_generico.txt': (
        "Columna 1\tColumna 1\tB\n400\t1\t2\n401\t3\t4\n402\t5\t6\n", 'utf-8', '\n'),
    # Pares X Y con las celdas de nombre de las X vacías y rejillas distintas.
    'vf_td_pares_x_sin_nombre.csv': (
        ",Abs,,Abs\n400,1,400.5,2\n401,3,401.5,4\n402,5,402.5,6\n", 'utf-8', '\n'),
    # X repetida al final.
    'vf_td_x_al_final.csv': (
        "nm,A,nm\n400,1,400\n401,2,401\n402,3,402\n", 'utf-8', '\n'),
    # X Y Y X Y con rejillas distintas.
    'vf_td_xyyxy.csv': (
        "nm,A,B,nm,C\n400,1,2,400.5,3\n401,4,5,401.5,6\n402,7,8,402.5,9\n", 'utf-8', '\n'),
    # Metadato de 3 campos encima de los nombres (k = 3).
    'vf_td_metadato_3_campos.csv': (
        "Equipo,Sintetico,v2\nnm,A,B\n400,1,2\n401,4,5\n402,7,8\n", 'utf-8', '\n'),
    # Línea de datos con una celda vacía justo encima del bloque.
    'vf_td_linea_truncada.csv': (
        "400;;0,3\n401;0,1;0,4\n402;0,2;0,5\n403;0,3;0,6\n", 'utf-8', '\n'),
    'vf_td_linea_truncada_con_nombres.csv': (
        "nm;A;B\n400;;0,3\n401;0,1;0,4\n402;0,2;0,5\n403;0,3;0,6\n", 'utf-8', '\n'),
    # --- Verificador (2ª ronda): varias medidas (sintéticos) ---
    # Pares X Y de longitudes distintas: la primera medida acaba antes (celdas vacías a la izquierda).
    'vf2_td_pares_longitud_distinta.csv': (
        "nm,A,nm,B\n400,1,400,5\n401,2,401,6\n,,402,7\n", 'utf-8', '\n'),
    # Pares X Y con nombres de X distintos (numerados, como exportan pandas/Origin) y rejillas distintas.
    'vf2_td_pares_nombres_numerados.csv': (
        "Wavelength (nm),Abs,Wavelength (nm).1,Abs.1\n400,1,400.5,5\n401,2,401.5,6\n402,3,402.5,7\n",
        'utf-8', '\n'),
    'vf2_td_pares_x1_y1_x2_y2.txt': (
        "X1\tY1\tX2\tY2\n400\t1\t400.5\t5\n401\t2\t401.5\t6\n402\t3\t402.5\t7\n", 'utf-8', '\n'),
    # Sin nombres, X Y X Y con rejillas distintas.
    'vf2_td_pares_sin_nombres_rejillas.txt': (
        "400 1 400.5 5\n401 2 401.5 6\n402 3 402.5 7\n", 'utf-8', '\n'),
    # Pares con nombre repetido pero X del segundo par no monótona.
    'vf2_td_pares_x_no_monotona.csv': (
        "nm,Abs,nm,Abs\n400,1,402.5,5\n401,2,400.5,6\n402,3,401.5,7\n", 'utf-8', '\n'),
    # Metadato "clave,valor,unidad" encima de los nombres en un archivo de pares.
    'vf2_td_meta_clave_valor_unidad_pares.csv': (
        "Scan rate,600,nm/min\nnm,Abs,nm,Abs\n400,1,400.5,5\n401,2,401.5,6\n402,3,402.5,7\n",
        'utf-8', '\n'),
    # Metadato de 4 campos (dos pares clave,valor) encima de los nombres de pares.
    'vf2_td_meta_dos_claves_pares.csv': (
        "Operador,Ana,Fecha,2026-01-02\nnm,Abs,nm,Abs\n400,1,400.5,5\n401,2,401.5,6\n402,3,402.5,7\n",
        'utf-8', '\n'),
    # Metadato separado de los nombres por una línea en blanco (k = 3, una X).
    'vf2_td_meta_linea_en_blanco.csv': (
        "Rango (nm),200,800\n\nnm,A,B\n400,1,5\n401,2,6\n402,3,7\n", 'utf-8', '\n'),
    # Nombres de columna solo con unidades entre paréntesis; encima, un metadato.
    'vf2_td_solo_unidades.csv': (
        "Instrumento;Cary 60;v2\n(nm);(u.a.);(u.a.)\n400;0,1;0,5\n401;0,2;0,6\n402;0,3;0,7\n",
        'utf-8', '\n'),
    # Fila de unidades solo en la X (las Y sin unidad: celdas vacías al final).
    'vf2_td_unidades_solo_x.csv': (
        "nm,A,B\n(nm),,\n400,1,5\n401,2,6\n402,3,7\n", 'utf-8', '\n'),
    # Separador espacios con línea de datos truncada encima del bloque.
    'vf2_td_espacios_truncada.txt': (
        "nm A B\n400 0.1\n401 0.1 0.4\n402 0.2 0.5\n403 0.3 0.6\n", 'utf-8', '\n'),
    # Metadato de k campos con una celda vacía en medio justo encima de los datos.
    'vf2_td_meta_celda_vacia.csv': (
        "Comentario,,repetir\n400,1,5\n401,2,6\n402,3,7\n", 'utf-8', '\n'),
    # Comillas y fila de muestras encima de los pares (debe funcionar).
    'vf2_td_comillas_pares.csv': (
        '"Muestra 1","","Muestra 2",""\n"nm","Abs","nm","Abs"\n"400","1","400.5","5"\n'
        '"401","2","401.5","6"\n"402","3","402.5","7"\n', 'utf-8', '\n'),
    # Decimal coma, punto y coma y fila de unidades en pares (debe funcionar).
    'vf2_td_coma_unidades_pares.csv': (
        "nm;Abs;nm;Abs\n(nm);(u.a.);(nm);(u.a.)\n400;0,1;400,5;0,5\n401;0,2;401,5;0,6\n402;0,3;402,5;0,7\n",
        'utf-8', '\n'),
    # Varias Y monótonas con el mismo nombre (cinética): no son X.
    'vf2_td_cinetica_nombres_iguales.csv': (
        "Time (s),Abs,Abs,Abs\n0,0.1,0.2,0.3\n1,0.2,0.3,0.4\n2,0.3,0.4,0.5\n", 'utf-8', '\n'),
    # --- Verificador (3ª ronda): regresiones en archivos normales ---
    # Un solo espectro (cinética de conversión): Y estrictamente creciente con valores
    # del orden de la X. No puede ser "otra X": la primera X se quedaría sin Y.
    'vf3_td_conversion.csv': (
        "Time (min),Conversion (%)\n0,0.0\n1,1.8\n2,3.5\n3,5.1\n4,6.6\n5,8.0\n6,9.3\n7,10.5\n",
        'utf-8', '\n'),
    # Metadato "clave, valor, valor" justo encima de los nombres (sin línea en blanco).
    'vf3_td_meta_rango_encima.csv': (
        "Instrumento,Cary 60\nRango (nm),200,800\nnm,A,B\n400,0.1,0.5\n401,0.2,0.4\n402,0.15,0.6\n",
        'utf-8', '\n'),
    # --- Verificador (4ª ronda): saltos «\r\r\n» y doble espacio (sintéticos) ---
    # Saltos mezclados escritos a mano (salto '\n' no cambia nada).
    'vf4_mixto_crcrlf_crlf_lf.txt': (
        "Equipo: X\r\r\nnm\tA\r\n400\t0.1\r\r\n401\t0.2\n402\t0.3\r\n403\t0.4\r\r\n", 'utf-8', '\n'),
    # Mac clásico: solo «\r».
    'vf4_cr_solo.txt': ("Equipo: X\nnm\tA\n400\t0.1\n401\t0.2\n402\t0.3\n", 'utf-8', '\r'),
    'vf4_cr_cr_cr_lf.txt': ("Equipo: X\nnm\tA\n400\t0.1\n401\t0.2\n402\t0.3\n", 'utf-8', '\r\r\r\n'),
    # UTF-16 (con BOM, lo pone el códec) y «\r\r\n».
    'vf4_utf16_crcrlf.txt': ("Equipo: X\nnm\tA\n400\t0.1\n401\t0.2\n402\t0.3\n", 'utf-16', '\r\r\n'),
    'vf4_latin1_crcrlf.txt': (
        "Temperatura: 25 °C\nOperador: Muñoz\n400 0.1\n401 0.2\n402 0.3\n", 'cp1252', '\r\r\n'),
    # Cabecera con línea en blanco, nombres, línea dañada, pie y bloque fuera.
    'vf4_completo_lf.txt': (
        "Equipo: Sintetico\nFecha: 2026-01-15\n\nnm\tA\n400\t0.1\n401\tNaN\n402\t0.3\n403\t0.4\n"
        "\nFin\n5\t6\t7\n", 'utf-8', '\n'),
    'vf4_completo_crcrlf.txt': (
        "Equipo: Sintetico\nFecha: 2026-01-15\n\nnm\tA\n400\t0.1\n401\tNaN\n402\t0.3\n403\t0.4\n"
        "\nFin\n5\t6\t7\n", 'utf-8', '\r\r\n'),
    # Time-drive con fila de tiempos y pares X Y, con «\r\r\n».
    'vf4_td_fila_de_tiempos_crcrlf.txt': (
        "Time (s)\t0\t60\t120\nWavelength (nm)\tAbs\tAbs\tAbs\n"
        "400\t0.1\t0.2\t0.3\n401\t0.11\t0.21\t0.31\n402\t0.12\t0.22\t0.32\n", 'utf-8', '\r\r\n'),
    'vf4_td_pares_xy_crcrlf.csv': (
        "Muestra_0s,,Muestra_60s,\nWavelength (nm),Abs,Wavelength (nm),Abs\n"
        "400,0.1,400,0.2\n401,0.11,401,0.21\n402,0.12,402,0.22\n", 'utf-8', '\r\r\n'),
    'vf4_puntoycoma_coma_crcrlf.csv': (
        "Longitud de onda (nm);Absorbancia\n400;0,1\n401;0,2\n402;0,3\n", 'utf-8', '\r\r\n'),
    # Doble espacio: casos límite.
    'vf4_doble_hueco_extra.txt': ("400 0.1\n\n401 0.2\n\n\n402 0.3\n\n403 0.4\n", 'utf-8', '\n'),
    'vf4_doble_inicio_irregular.txt': ("400 0.1\n401 0.2\n\n402 0.3\n\n403 0.4\n", 'utf-8', '\n'),
    'vf4_doble_final_irregular.txt': ("400 0.1\n\n401 0.2\n\n402 0.3\n403 0.4\n", 'utf-8', '\n'),
    'vf4_doble_con_espacios.txt': ("400 0.1\n  \n401 0.2\n\t\n402 0.3\n \n403 0.4\n", 'utf-8', '\n'),
    'vf4_doble_crcrlf.txt': ("400\t0.1\n\n401\t0.2\n\n402\t0.3\n\n403\t0.4\n", 'utf-8', '\r\r\n'),
    'vf4_doble_con_danada.txt': ("400 0.1\n\n401 NaN\n\n402 0.3\n\n403 0.4\n", 'utf-8', '\n'),
    'vf4_doble_varias_y.txt': (
        "nm\tA\tB\n\n400\t1\t10\n\n401\t2\t20\n\n402\t3\t30\n", 'utf-8', '\n'),
    'vf4_dos_lineas_hueco.txt': ("400 0.1\n\n401 0.2\n", 'utf-8', '\n'),
    # Saltos «\n\r» (LF y luego CR) y casos límite.
    'vf4_lfcr_completo.txt': (
        "Equipo: Sintetico\nFecha: 2026-01-15\n\nnm\tA\n400\t0.1\n401\tNaN\n402\t0.3\n403\t0.4\n"
        "\nFin\n5\t6\t7\n", 'utf-8', '\n\r'),
    # CRLF normal con líneas en blanco: contiene «\n\r» pero no hay que tocarlo.
    'vf4_crlf_con_blancos.txt': (
        "Equipo: X\n\nnm\tA\n400\t0.1\n401\t0.2\n\n402\t0.3\n", 'utf-8', '\r\n'),
    # «\n\r» con una línea vacía de verdad («\n\r\n\r») dentro de los datos.
    'vf4_lfcr_vacia_real.txt': ("nm\tA\n400\t0.1\n401\t0.2\n\n402\t0.3\n", 'utf-8', '\n\r'),
    # «\n\r» sin salto al final del archivo.
    'vf4_lfcr_sin_final.txt': ("nm\tA\n400\t0.1\n401\t0.2\n402\t0.3", 'utf-8', '\n\r'),
    # «\n\r» con un «\r» suelto al principio (no cumple «todos los \r tras \n»).
    'vf4_lfcr_empieza_cr.txt': ("\rnm\tA\n400\t0.1\n401\t0.2\n402\t0.3\n", 'utf-8', '\n\r'),
    # «\n\r» con una línea «\r\n» en medio.
    'vf4_lfcr_una_crlf.txt': ("nm\tA\n\r400\t0.1\r\n401\t0.2\n\r402\t0.3\n\r", 'utf-8', '\n'),
    # Dos medidas seguidas con doble espacio separadas por un hueco mayor.
    'vf4_doble_dos_series.txt': (
        "400 0.1\n\n401 0.2\n\n402 0.3\n\n\n\n400 0.5\n\n401 0.6\n\n402 0.7\n", 'utf-8', '\n'),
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
