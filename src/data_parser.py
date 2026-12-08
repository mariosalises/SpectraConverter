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
import bisect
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
    # Índice de la columna X que usa cada columna Y (pares X Y X Y...).
    x_de: dict = field(default_factory=dict)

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


_SALTOS = '\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029'
_RE_SALTO_EDITOR = re.compile(f'\r\n|[{_SALTOS}]')                 # como str.splitlines
_RE_SALTO_NORMAL = re.compile(f'\r\r\n|\r\n|[{_SALTOS}]')
_RE_SALTO_LFCR = re.compile(f'\r\r\n|\n\r|\r\n|[{_SALTOS}]')


def _partir_lineas(texto):
    """
    Parte el texto en líneas como str.splitlines, salvo dos saltos raros que
    splitlines (y un editor) ven como dos saltos, con una línea vacía falsa
    detrás de cada línea:
    - «\n\r» (al revés de lo normal), como los .asc de algunos
      espectrofotómetros: solo si todos los «\r» del archivo van así.
    - «\r\r\n», de programas de Windows que escriben «\r\n» en modo texto.
    Esos cuentan como un solo salto. Devuelve (líneas, números): números[i]
    es el número de la línea i tal como sale en un editor (Bloc de notas,
    VS Code...), para que los avisos señalen la línea que verá el usuario.
    """
    lfcr = '\n\r' in texto and texto.count('\r') == texto.count('\n\r')
    patron = _RE_SALTO_LFCR if lfcr else _RE_SALTO_NORMAL
    cortes = [m.end() for m in _RE_SALTO_EDITOR.finditer(texto)]
    lineas, numeros, pos = [], [], 0
    for m in patron.finditer(texto):
        lineas.append(texto[pos:m.start()])
        numeros.append(bisect.bisect_right(cortes, pos) + 1)
        pos = m.end()
    if pos < len(texto):
        lineas.append(texto[pos:])
        numeros.append(bisect.bisect_right(cortes, pos) + 1)
    return lineas, numeros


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


_RE_GENERICO = re.compile(r'^(columna|column|col)\s*\d+$', re.IGNORECASE)
_RE_SUFIJO_NUMERO = re.compile(r'(\.\d+|\s*\d+)$')


def _es_unidades(campos):
    """'(nm)  (u.a.)' o '[s];[a.u.]': todas las celdas no vacías entre paréntesis o corchetes."""
    llenos = [c for c in campos if c]
    return bool(llenos) and all(len(c) >= 2 and c[0] + c[-1] in ('()', '[]') for c in llenos)


def _es_dato_truncado(campos, k, dec):
    """'400;;0,3' o '400 0.1' con menos columnas: línea de datos incompleta (no son nombres)."""
    if not campos or len(campos) > k or _a_numero(campos[0], dec) is None:
        return False
    return all(c == '' or _a_numero(c, dec) is not None for c in campos)


def _parece_datos(campos, dec):
    """Algún número y nada que no lo sea (',,402,7' también cuenta)."""
    llenos = [c for c in campos if c]
    return bool(llenos) and all(_a_numero(c, dec) is not None for c in llenos)


def _vacias_admitidas(campos):
    """En una línea de nombres solo puede haber celdas vacías encima de X: la primera o las pares."""
    vacias = [j for j, c in enumerate(campos) if c == '']
    return not vacias or vacias == [0] or (len(campos) % 2 == 0 and vacias == list(range(0, len(campos), 2)))


def _hacia_arriba(lineas, desde, doble_espacio):
    """
    Índices de las líneas encima de `desde`, de abajo arriba, hasta la
    primera línea vacía. Con doble espacio se salta una vacía suelta (dos
    seguidas sí cortan).
    """
    idx = desde - 1
    while idx >= 0:
        if not lineas[idx].strip():
            if not (doble_espacio and idx > 0 and lineas[idx - 1].strip()):
                return
            idx -= 1
        yield idx
        idx -= 1


def _nombres_de_columna(lineas, num, inicio, k, sep, dec, avisos, doble_espacio=False):
    """
    Busca la línea de nombres encima del bloque de datos. Se saltan las
    líneas de datos truncadas (avisadas aparte) y se admite una fila de
    unidades entre los nombres y los datos.
    Con doble espacio (una línea vacía entre cada dato) se salta también
    una línea vacía suelta entre los nombres y los datos.
    Devuelve (columnas, celdas originales, índice nombres, índice unidades).
    """
    unidades, linea_unidades = None, None
    for idx in _hacia_arriba(lineas, inicio, doble_espacio):
        campos = _campos(lineas[idx], sep)
        if _es_dato_truncado(campos, k, dec):
            continue
        if sep is None and len(campos) != k:
            # "Wavelength (nm)  Abs": nombres con espacios separados por 2+ espacios o tabulador
            otros = [_sin_comillas(c) for c in re.split(r'\t|\s{2,}', lineas[idx].strip()) if c.strip()]
            if len(otros) == k:
                campos = otros
        if unidades is None and len(campos) <= k and _es_unidades(campos):
            campos = campos + [''] * (k - len(campos))
            unidades, linea_unidades = [c[1:-1].strip() if c else '' for c in campos], idx
            continue
        valores = _clasificar(campos, dec)
        # El primer nombre no puede ser un número; solo puede haber celdas vacías encima de X.
        if len(campos) == k and any(campos) and valores[0] is None and _vacias_admitidas(campos) \
                and not all(v is not None for v in valores):
            columnas = [_separar_unidad(c) if c else Columna(f"Columna {i + 1}")
                        for i, c in enumerate(campos)]
            if unidades:
                columnas = [Columna(c.nombre, c.unidad or u) for c, u in zip(columnas, unidades)]
                avisos.append(
                    f"Se han tomado los nombres de columna de la línea {num[idx]} y las unidades de la "
                    f"línea {num[linea_unidades]}. Si la línea {num[idx]} era un dato de cabecera, revísalo.")
            return columnas, campos, idx, linea_unidades
        break
    if unidades:
        # Solo hay unidades: nombres genéricos con su unidad.
        return ([Columna(f"Columna {i + 1}", u) for i, u in enumerate(unidades)],
                None, None, linea_unidades)
    return None, None, None, None


def _monotona(serie):
    return serie.is_monotonic_increasing or serie.is_monotonic_decreasing


def _base_nombre(texto):
    """'Wavelength (nm).1' -> 'wavelength (nm)'; 'X2' -> 'x'."""
    return _RE_SUFIJO_NUMERO.sub('', texto.strip()).strip().lower()


def _parece_x(serie, x0):
    """Monótona estricta en el mismo sentido que X, con paso parecido y rango solapado."""
    if len(serie) < 3:
        return False
    d, d0 = serie.diff().dropna(), x0.diff().dropna()
    if not ((d > 0).all() and (d0 > 0).all() or (d < 0).all() and (d0 < 0).all()):
        return False
    p, p0 = float(d.abs().median()), float(d0.abs().median())
    if not (0.5 <= p / p0 <= 2):
        return False
    lo, hi = max(serie.min(), x0.min()), min(serie.max(), x0.max())
    menor = min(serie.max() - serie.min(), x0.max() - x0.min())
    return hi - lo >= 0.5 * menor


def _columnas_x(datos, columnas, crudos, avisos):
    """
    Decide qué columnas son X. Siempre la primera. Otra columna es X si:
    - hay nombres y su nombre real (no genérico) coincide con el de la
      primera; o el patrón es X Y X Y... y los nombres de las X coinciden
      salvo un número final ('X1'/'X2', 'nm'/'nm.1') o están vacíos
      (',Abs,,Abs'); o
    - no hay nombres, el archivo es X Y X Y... y cada X repite exactamente
      los valores de la primera.
    Una X sin ninguna Y detrás se omite si repite la primera; si no, se
    deja como Y. Las columnas que parecen X sin cumplir esto se avisan.
    Devuelve (columnas_x, columnas_omitidas).
    """
    k = datos.shape[1]
    x0 = datos[0].to_numpy()
    pares = list(range(2, k, 2)) if k >= 4 and k % 2 == 0 else []
    candidatas = []
    if crudos is not None:
        nombre0 = crudos[0].strip()
        if nombre0 == '':
            if pares and all(crudos[j] == '' for j in pares) and all(crudos[j] for j in range(1, k, 2)):
                candidatas = pares
        elif not _RE_GENERICO.match(nombre0):
            iguales = [j for j in range(1, k) if columnas[j].nombre.strip().lower() == columnas[0].nombre.strip().lower()]
            base = _base_nombre(nombre0)
            if iguales:
                candidatas = iguales
            elif pares and base and all(_base_nombre(crudos[j]) == base for j in pares) \
                    and not any(_base_nombre(crudos[j]) == base for j in range(1, k, 2)):
                candidatas = pares
    elif pares:
        if all((datos[j].to_numpy() == x0).all() for j in pares) \
                and not any((datos[j].to_numpy() == x0).all() for j in range(1, k, 2)):
            candidatas = pares

    columnas_x, omitidas = [0], []
    for j in candidatas:
        con_y = j + 1 < k and (j + 1) not in candidatas
        if con_y:
            columnas_x.append(j)
            if not _monotona(datos[j]):
                avisos.append(f"La columna X {j + 1} no está ordenada (ni creciente ni decreciente).")
        elif (datos[j].to_numpy() == x0).all():
            omitidas.append(j)
            avisos.append(f"La columna {j + 1} repite la X y no tiene ninguna Y detrás: no se ha usado.")
        else:
            avisos.append(f"La columna {j + 1} se llama como la X pero no tiene ninguna Y detrás: "
                          "se ha tratado como una medida más.")
    if len(columnas_x) > 1:
        avisos.append(
            f"Se han detectado {len(columnas_x)} columnas X (columnas {', '.join(str(j + 1) for j in columnas_x)}): "
            "cada medida usa la X que tiene a su izquierda.")
    # Una columna justo detrás de una X no puede ser otra X: esa X se quedaría sin Y.
    dudosas = [j for j in range(2, k) if j not in columnas_x and j not in omitidas and j not in candidatas
               and (j - 1) not in columnas_x and _parece_x(datos[j], datos[0])]
    if dudosas:
        avisos.append(
            f"Las columnas {', '.join(str(j + 1) for j in dudosas)} parecen otra X (pares X Y con rejillas "
            "distintas) pero se han leído como medidas contra la primera columna. Revísalo.")
    return columnas_x, omitidas


def _fila_superior(sup, linea, k, columnas_x, x_de, dec):
    """
    Etiquetas de la fila encima de los nombres, o {} si esa fila no es de
    tiempos/muestras (entonces queda como metadato).
    """
    if not (2 <= len(sup) <= k) or _RE_CLAVE_VALOR.match(linea) or _es_unidades(sup) \
            or _parece_datos(sup, dec):
        return {}
    sup = sup + [''] * (k - len(sup))
    if len(columnas_x) > 1:
        # Pares: etiquetas encima de todas las X y ninguna encima de las Y, o al revés.
        en_x = [sup[x] for x in columnas_x]
        en_y = [sup[j] for j in x_de]
        if all(en_x) and not any(en_y):
            etiquetas = {j: sup[x] for j, x in x_de.items()}
        elif all(en_y) and not any(en_x):
            etiquetas = {j: sup[j] for j in x_de}
        else:
            return {}
    else:
        if not all(sup[j] for j in x_de):
            return {}
        numericos = all(_a_numero(sup[j], dec) is not None for j in x_de)
        if sup[0] and not (numericos and _a_numero(sup[0], dec) is None):
            return {}
        rotulo = sup[0]
        etiquetas = {j: f"{rotulo} {sup[j]}" if rotulo else sup[j] for j in x_de}
    if len(set(etiquetas.values())) < 2 and len(etiquetas) >= 2:
        return {}
    return etiquetas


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

    lineas, num = _partir_lineas(texto)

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
    res.linea_inicio, res.linea_fin = num[inicio], num[fin]
    k = bloque['k']

    res.datos = pd.DataFrame([v for _, v in validas], columns=list(range(k)), dtype=float)

    en_blanco = [i for i in range(inicio, fin + 1) if not lineas[i].strip()]
    # Una línea en blanco entre cada dato, de principio a fin, es solo el
    # formato del archivo (doble espacio): no separa bloques y no se avisa.
    doble_espacio = (len(validas) > 2 and len(en_blanco) == len(validas) - 1
                     and all(b - a == 2 for (a, _), (b, _) in zip(validas, validas[1:])))
    en_blanco = [num[i] for i in en_blanco]
    if en_blanco and not doble_espacio:
        donde = (f"la línea {en_blanco[0]}" if len(en_blanco) == 1
                 else f"las líneas {_rangos(en_blanco)}")
        res.avisos.append(
            f"Hay líneas vacías en medio de los datos ({donde}). Se han leído todos los "
            "datos como una sola serie, sin separarlos. Si el archivo tenía varias medidas "
            "seguidas separadas por esas líneas, revisa que no se hayan mezclado.")

    if bloque['danadas']:
        res.avisos.append(
            f"Se han saltado {len(bloque['danadas'])} líneas dentro de los datos que no son "
            f"del todo numéricas (líneas {_rangos([num[i] for i in bloque['danadas']])})."
        )

    # Cabecera, pie y nombres de columna.
    res.cabecera = lineas[:inicio]
    res.pie = lineas[fin + 1:]

    columnas, crudos, linea_nombres, linea_unidades = _nombres_de_columna(lineas, num, inicio, k, sep, dec, res.avisos,
                                                                        doble_espacio)
    if columnas is None:
        columnas = [Columna(f"Columna {i + 1}") for i in range(k)]

    # Columnas X (pares X Y X Y: una X por medida). Las omitidas quedan en
    # res.datos pero no generan espectro; siempre con aviso.
    columnas_x, omitidas = _columnas_x(res.datos, columnas, crudos, res.avisos)
    res.x_de = {j: max(x for x in columnas_x if x < j)
                for j in range(1, k) if j not in columnas_x and j not in omitidas}

    # Fila encima de los nombres con tiempos o nombres de muestra
    # ("Time (s) | 0 | 60 | 120" o "Muestra_1,,Muestra_2,"): se añade al nombre de cada Y.
    linea_superior = None
    if linea_nombres is not None and sep is not None:
        # Una línea en blanco separa la cabecera de los nombres.
        for idx in _hacia_arriba(lineas, linea_nombres, doble_espacio):
            etiquetas = _fila_superior(_campos(lineas[idx], sep), lineas[idx], k, columnas_x, res.x_de, dec)
            if etiquetas:
                for j, extra in etiquetas.items():
                    columnas[j] = Columna(f"{columnas[j].nombre} · {extra}", columnas[j].unidad)
                linea_superior = idx
                res.avisos.append(
                    f"La línea {num[idx]} («{lineas[idx].strip()}») se ha leído como tiempos o muestras de cada "
                    "medida y se ha añadido a sus nombres. Si era un dato de cabecera, revísalo.")
            break
    res.columnas = columnas

    excluidas = (linea_nombres, linea_superior, linea_unidades)
    lineas_meta = [l for i, l in enumerate(res.cabecera) if i not in excluidas]
    res.metadatos = _metadatos(lineas_meta, sep)

    # Líneas que parecen datos pero quedan fuera del bloque elegido. Un
    # número suelto en la cabecera, separado de los datos por una línea de
    # texto (nombres, «X Y»...), no puede ser una fila perdida de un bloque de
    # varias columnas: es un parámetro de la cabecera y se guarda como metadato.
    texto_encima = next((i for i in range(inicio - 1, -1, -1) if lineas[i].strip()
                         and not _parece_datos(_campos(lineas[i], sep), dec)), None)
    fuera = []
    for i, linea in enumerate(lineas):
        if inicio <= i <= fin or i in excluidas:
            continue
        campos = _campos(linea, sep)
        if _parece_datos(campos, dec):
            llenos = [c for c in campos if c]
            if texto_encima is not None and i < texto_encima and len(llenos) == 1:
                res.metadatos[f"Línea {num[i]}"] = llenos[0]
                continue
            fuera.append(num[i])
    if fuera:
        res.avisos.append(
            f"Hay {len(fuera)} líneas con números fuera del bloque de datos "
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
    columna Y, cada uno con su columna X (la primera, o la de su par en
    archivos X Y X Y).
    """
    if not res.ok:
        return []
    espectros = []
    x_de = res.x_de or {j: 0 for j in range(1, len(res.columnas))}
    n_y = len(x_de)
    for j, xi in sorted(x_de.items()):
        x_col = res.columnas[xi]
        y_col = res.columnas[j]
        etiqueta = res.nombre_archivo if n_y == 1 else f"{res.nombre_archivo} · {y_col.nombre}"
        df = pd.DataFrame({'x': res.datos[xi].to_numpy(copy=True), 'y': res.datos[j].to_numpy(copy=True)})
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
