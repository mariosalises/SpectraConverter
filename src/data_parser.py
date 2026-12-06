# spectraconverter_v4/src/data_parser.py
"""
Lectura de archivos de texto de equipos de laboratorio.

Los archivos se abren SOLO en lectura. Nada de lo que hay aquí escribe en
disco.

Qué se detecta automáticamente:
- Codificación: UTF-8 (con o sin BOM), UTF-16 con BOM o, si no es UTF-8,
  Windows-1252/latin-1.
- Separador de columnas: tabulador, punto y coma, coma o espacios.
- Separador decimal: punto o coma.
- El bloque de datos: el tramo más largo de líneas consecutivas con el mismo
  número de columnas numéricas. Lo que va antes es cabecera y lo que va
  después, pie.
- Nombres y unidades de las columnas, si la línea justo antes de los datos
  los tiene (por ejemplo "Wavelength (nm)").
- Metadatos de la cabecera con forma "clave: valor", "clave = valor" o
  "clave<separador>valor". Las líneas de cabecera se guardan también tal cual.

Nada se descarta en silencio: cada línea que parece de datos y no se ha
leído, cada X repetida y cada ambigüedad queda en la lista de avisos.
"""

from dataclasses import dataclass, field
import math
import os
import re

import pandas as pd

# Hipótesis de formato: (separador, decimal). El orden decide en caso de
# empate cuando las dos lecturas dan exactamente los mismos números.
_HIPOTESIS = [
    ('\t', '.'), ('\t', ','),
    (';', '.'), (';', ','),
    (',', '.'),
    (None, '.'), (None, ','),   # None = uno o más espacios/tabuladores
]

_NOMBRE_SEPARADOR = {'\t': 'tabulador', ';': 'punto y coma', ',': 'coma', None: 'espacios'}

_RE_NUMERO = re.compile(r'^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$')
_RE_UNIDAD = re.compile(r'^(.*?)\s*[\(\[]\s*([^\)\]]*?)\s*[\)\]]\s*$')
_RE_CLAVE_VALOR = re.compile(r'^\s*([^:=]+?)\s*[:=]\s*(.*?)\s*$')

from .utils import EXTENSIONES_ADMITIDAS  # noqa: E402,F401  (se reexporta)


@dataclass
class Columna:
    nombre: str
    unidad: str = ''

    @property
    def etiqueta(self):
        return f"{self.nombre} ({self.unidad})" if self.unidad else self.nombre


@dataclass
class ResultadoLectura:
    ruta: str
    datos: pd.DataFrame | None = None        # columnas 0..n-1, todas float
    columnas: list = field(default_factory=list)   # lista de Columna
    cabecera: list = field(default_factory=list)   # líneas tal cual
    pie: list = field(default_factory=list)
    metadatos: dict = field(default_factory=dict)
    codificacion: str = ''
    separador: str = ''
    decimal: str = ''
    linea_inicio: int = 0     # 1-based, primera línea de datos
    linea_fin: int = 0        # 1-based, última línea de datos
    avisos: list = field(default_factory=list)
    error: str | None = None

    @property
    def nombre_archivo(self):
        return os.path.basename(self.ruta)

    @property
    def ok(self):
        return self.error is None and self.datos is not None


# --------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------

def _decodificar(contenido):
    """Devuelve (texto, codificación) sin perder ningún byte en silencio."""
    if contenido.startswith(b'\xef\xbb\xbf'):
        return contenido[3:].decode('utf-8', errors='strict'), 'UTF-8 con BOM'
    if contenido.startswith((b'\xff\xfe', b'\xfe\xff')):
        return contenido.decode('utf-16'), 'UTF-16'
    try:
        return contenido.decode('utf-8', errors='strict'), 'UTF-8'
    except UnicodeDecodeError:
        pass
    try:
        return contenido.decode('cp1252', errors='strict'), 'Windows-1252'
    except UnicodeDecodeError:
        # latin-1 asigna un carácter a cada byte: nunca falla.
        return contenido.decode('latin-1'), 'latin-1'


def _sin_comillas(campo):
    campo = campo.strip()
    if len(campo) >= 2 and campo[0] == campo[-1] and campo[0] in '"\'':
        return campo[1:-1].strip()
    return campo


def _campos(linea, sep):
    """Divide una línea en campos (sin comillas envolventes). Quita los vacíos del final."""
    texto = linea.strip()
    if not texto:
        return []
    if sep is None:
        return [_sin_comillas(p) for p in texto.split()]
    partes = [_sin_comillas(p) for p in texto.split(sep)]
    while partes and partes[-1] == '':
        partes.pop()
    return partes


def _a_numero(campo, decimal):
    """Convierte un campo a float o devuelve None. No acepta 'nan' ni 'inf'."""
    if decimal == ',':
        if '.' in campo:
            return None
        campo = campo.replace(',', '.')
    elif ',' in campo:
        return None
    if not _RE_NUMERO.match(campo):
        return None
    return float(campo)


def _clasificar(campos, decimal):
    """Devuelve la lista de valores (None donde no es número)."""
    return [_a_numero(c, decimal) for c in campos]


def _bloques(lineas, sep, decimal):
    """
    Busca bloques de datos con esta hipótesis.

    Un bloque es una serie de líneas no vacías con el mismo número k (>= 2)
    de campos. Empieza y acaba con una línea totalmente numérica. Dentro
    puede haber líneas "dañadas" (mismo número de campos, la primera
    numérica pero alguna otra no): se saltan y se avisa.
    """
    filas = []   # (índice_línea, campos, valores)
    for i, linea in enumerate(lineas):
        c = _campos(linea, sep)
        if c:
            filas.append((i, c, _clasificar(c, decimal)))

    bloques = []
    j = 0
    while j < len(filas):
        i0, c0, v0 = filas[j]
        k = len(c0)
        if k < 2 or any(v is None for v in v0):
            j += 1
            continue
        validas = [(i0, v0)]
        danadas = []
        pendientes = []
        m = j + 1
        while m < len(filas):
            i, c, v = filas[m]
            if len(c) != k or v[0] is None:
                break
            if all(x is not None for x in v):
                danadas.extend(pendientes)
                pendientes = []
                validas.append((i, v))
            else:
                pendientes.append(i)
            m += 1
        bloques.append({'k': k, 'validas': validas, 'danadas': danadas})
        # Seguimos justo después de la última línea válida del bloque.
        ultima = validas[-1][0]
        while j < len(filas) and filas[j][0] <= ultima:
            j += 1
    return bloques


def _separar_unidad(texto):
    texto = texto.strip().strip('"').strip()
    m = _RE_UNIDAD.match(texto)
    if m and m.group(1):
        return Columna(m.group(1).strip(), m.group(2).strip())
    return Columna(texto)


def _metadatos(lineas, sep):
    meta = {}

    def guardar(clave, valor):
        clave = clave.strip().strip('"').strip()
        if not clave:
            return
        nombre, n = clave, 2
        while nombre in meta:
            nombre = f"{clave} ({n})"
            n += 1
        meta[nombre] = valor.strip().strip('"').strip()

    for linea in lineas:
        if not linea.strip():
            continue
        m = _RE_CLAVE_VALOR.match(linea)
        if m and m.group(2):
            guardar(m.group(1), m.group(2))
            continue
        if sep is not None:
            partes = _campos(linea, sep)
            if len(partes) >= 2 and _a_numero(partes[0], '.') is None and _a_numero(partes[0], ',') is None:
                guardar(partes[0], sep.join(partes[1:]))
    return meta


def _texto_lineas(a, b):
    return f"línea {a}" if a == b else f"líneas {a}-{b}"


def _rangos(numeros):
    """[1,2,3,7,9,10] -> '1-3, 7, 9-10' (para avisos legibles)."""
    if not numeros:
        return ''
    numeros = sorted(numeros)
    tramos, ini, prev = [], numeros[0], numeros[0]
    for n in numeros[1:]:
        if n == prev + 1:
            prev = n
            continue
        tramos.append(f"{ini}-{prev}" if ini != prev else f"{ini}")
        ini = prev = n
    tramos.append(f"{ini}-{prev}" if ini != prev else f"{ini}")
    if len(tramos) > 8:
        return ', '.join(tramos[:8]) + f", ... ({len(numeros)} líneas)"
    return ', '.join(tramos)


# --------------------------------------------------------------------------
# Función principal
# --------------------------------------------------------------------------

def leer_archivo(ruta):
    """
    Lee un archivo de medidas. Nunca lanza excepciones: si algo falla, el
    resultado lleva `error` con la explicación.
    """
    res = ResultadoLectura(ruta=ruta)
    try:
        with open(ruta, 'rb') as f:
            contenido = f.read()
    except OSError as e:
        res.error = f"No se pudo abrir el archivo: {e}"
        return res

    if not contenido.strip():
        res.error = "El archivo está vacío."
        return res

    try:
        texto, res.codificacion = _decodificar(contenido)
    except UnicodeDecodeError as e:
        res.error = f"No se pudo decodificar el archivo: {e}"
        return res
    if res.codificacion in ('Windows-1252', 'latin-1'):
        res.avisos.append(f"El archivo no es UTF-8; se ha leído como {res.codificacion}.")

    lineas = texto.splitlines()

    # Elegimos la hipótesis cuyo mejor bloque tiene más líneas válidas.
    candidatos = []
    for sep, dec in _HIPOTESIS:
        # Si el carácter no aparece en el archivo, esa hipótesis no puede ganar: se salta.
        if (sep is not None and sep not in texto) or (dec == ',' and ',' not in texto):
            continue
        bloques = _bloques(lineas, sep, dec)
        if bloques:
            mejor = max(bloques, key=lambda b: len(b['validas']))
            candidatos.append((len(mejor['validas']), sep, dec, mejor, bloques))

    if not candidatos:
        res.error = "No se encontraron datos numéricos con al menos dos columnas."
        return res

    max_validas = max(c[0] for c in candidatos)
    empatados = [c for c in candidatos if c[0] == max_validas]
    elegido = empatados[0]
    for otro in empatados[1:]:
        a = [v for _, v in elegido[3]['validas']]
        b = [v for _, v in otro[3]['validas']]
        if a != b:
            res.error = (
                "Formato ambiguo: los datos se pueden leer de dos formas distintas "
                f"(separador {_NOMBRE_SEPARADOR[elegido[1]]} con decimal '{elegido[2]}', "
                f"o separador {_NOMBRE_SEPARADOR[otro[1]]} con decimal '{otro[2]}'). "
                "No se ha leído para no adivinar."
            )
            return res

    _, sep, dec, bloque, todos = elegido
    res.separador = _NOMBRE_SEPARADOR[sep]
    res.decimal = dec

    validas = bloque['validas']
    inicio, fin = validas[0][0], validas[-1][0]
    res.linea_inicio, res.linea_fin = inicio + 1, fin + 1
    k = bloque['k']

    res.datos = pd.DataFrame([v for _, v in validas], columns=list(range(k)), dtype=float)

    en_blanco = [i + 1 for i in range(inicio, fin + 1) if not lineas[i].strip()]
    if en_blanco:
        res.avisos.append(
            f"Hay líneas en blanco dentro de los datos (líneas {_rangos(en_blanco)}); "
            "se han leído como un único bloque. Si eran bloques distintos, revísalo.")

    if bloque['danadas']:
        res.avisos.append(
            f"Se han saltado {len(bloque['danadas'])} líneas dentro de los datos que no son "
            f"del todo numéricas (líneas {_rangos([i + 1 for i in bloque['danadas']])})."
        )

    # Cabecera, pie y nombres de columna.
    res.cabecera = lineas[:inicio]
    res.pie = lineas[fin + 1:]

    columnas = None
    linea_nombres = None
    for idx in range(inicio - 1, -1, -1):
        if lineas[idx].strip():
            campos = _campos(lineas[idx], sep)
            if sep is None and len(campos) != k:
                # "Wavelength (nm)  Abs": nombres con espacios separados por 2+ espacios o tabulador
                campos = [_sin_comillas(c) for c in re.split(r'\t|\s{2,}', lineas[idx].strip()) if c.strip()]
            valores = _clasificar(campos, dec)
            if len(campos) == k and not all(v is not None for v in valores):
                columnas = [_separar_unidad(c) for c in campos]
                if any(not c.nombre for c in columnas):
                    columnas = None
                else:
                    linea_nombres = idx
            break
    if columnas is None:
        columnas = [Columna(f"Columna {i + 1}") for i in range(k)]
    res.columnas = columnas

    lineas_meta = [l for i, l in enumerate(res.cabecera) if i != linea_nombres]
    res.metadatos = _metadatos(lineas_meta, sep)

    # Líneas que parecen datos pero quedan fuera del bloque elegido.
    fuera = []
    for i, linea in enumerate(lineas):
        if inicio <= i <= fin or i == linea_nombres:
            continue
        campos = _campos(linea, sep)
        if campos and _a_numero(campos[0], dec) is not None:
            fuera.append(i + 1)
    if fuera:
        res.avisos.append(
            f"Hay {len(fuera)} líneas que empiezan por un número fuera del bloque de datos "
            f"({_texto_lineas(res.linea_inicio, res.linea_fin)}) y NO se han leído: líneas {_rangos(fuera)}. "
            "Puede ser un bloque de datos adicional, una línea truncada o parámetros de la cabecera."
        )

    otros = [b for b in todos if b is not bloque and len(b['validas']) >= 2]
    if otros:
        res.avisos.append(f"El archivo contiene {len(otros) + 1} bloques de datos; solo se ha leído el más largo.")

    # Coma ambigua: "1,5" puede ser dos columnas o un número con decimal coma.
    if sep == ',' and k == 2 and not any('.' in l for l in lineas[inicio:fin + 1]):
        res.avisos.append(
            "Cada línea de datos tiene un solo separador ',': se ha leído como dos columnas. "
            "Si la coma era el decimal, el archivo tiene una sola columna y no es un espectro X-Y.")

    # Comprobaciones sobre X.
    x = res.datos[0]
    if len(x) >= 4:
        pasos = x.diff().dropna().abs()
        mediana = float(pasos.iloc[1:-1].median()) if len(pasos) > 2 else float(pasos.median())
        if mediana > 0:
            for pos, paso, cual in ((0, pasos.iloc[0], 'primer'), (len(x) - 1, pasos.iloc[-1], 'último')):
                if paso > 20 * mediana:
                    fila = res.datos.iloc[pos].tolist()
                    res.avisos.append(
                        f"El {cual} punto {tuple(fila)} está muy separado del resto en X "
                        f"(salto {paso:g} frente a un paso típico de {mediana:g}). "
                        "Puede ser un parámetro de la cabecera leído como dato: revísalo.")
    repetidas = int(x.duplicated().sum())
    if repetidas:
        res.avisos.append(f"La primera columna tiene {repetidas} valores repetidos.")
    if len(x) > 1 and not (x.is_monotonic_increasing or x.is_monotonic_decreasing):
        res.avisos.append("La primera columna no está ordenada (ni creciente ni decreciente).")
    if any(math.isinf(v) for v in res.datos.to_numpy().ravel()):
        res.avisos.append("Hay valores infinitos en los datos.")

    return res


def espectros_desde_lectura(res):
    """
    Convierte una lectura en espectros para la interfaz: uno por cada
    columna Y. La primera columna es siempre X.
    """
    if not res.ok:
        return []
    espectros = []
    x_col = res.columnas[0]
    n_y = len(res.columnas) - 1
    for j in range(1, len(res.columnas)):
        y_col = res.columnas[j]
        etiqueta = res.nombre_archivo if n_y == 1 else f"{res.nombre_archivo} · {y_col.nombre}"
        df = pd.DataFrame({'x': res.datos[0].to_numpy(copy=True), 'y': res.datos[j].to_numpy(copy=True)})
        espectros.append({
            'filename': etiqueta,
            'ruta': res.ruta,
            'archivo': res.nombre_archivo,
            'x_col': x_col,
            'y_col': y_col,
            'dataframe': df,
            'processed_dataframe': None,
            'procesado': '',
            'ediciones': [],
            'lectura': res,
        })
    return espectros


def etiquetas_unicas(espectros):
    """Garantiza que no haya dos espectros con la misma etiqueta."""
    vistas = {}
    for esp in espectros:
        base = esp['filename']
        if base in vistas:
            vistas[base] += 1
            esp['filename'] = f"{base} ({vistas[base]})"
        else:
            vistas[base] = 1
    return espectros
