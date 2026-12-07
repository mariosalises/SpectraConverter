# spectraconverter_v4/src/data_processor.py

# scipy se importa solo cuando hace falta: tarda medio segundo en cargar y
# no se necesita para abrir la aplicación.
import numpy as np


class ErrorProcesado(ValueError):
    """El procesado pedido no se puede aplicar a este espectro."""


def _x(v):
    """Número para textos, exacto: 12345.67 no se convierte en 12345.7 ni 200.00000000000003 en 200."""
    texto = repr(float(v))
    return texto[:-2] if texto.endswith('.0') else texto


def _comprobar_rango(df, *refs):
    if df.empty:
        raise ErrorProcesado("el espectro no tiene puntos")
    lo, hi = float(df['x'].min()), float(df['x'].max())
    for r in refs:
        if not lo <= r <= hi:
            raise ErrorProcesado(f"la referencia x = {_x(r)} está fuera de los datos ({_x(lo)} a {_x(hi)})")


def _valor_en(df, x_ref):
    """
    Y en x_ref, interpolando linealmente entre los dos puntos vecinos. Nunca
    extrapola. Si una X está repetida (p. ej. en el cambio de lámpara), se
    usa la media de sus lecturas: el resultado no depende del orden de las filas.
    """
    _comprobar_rango(df, x_ref)
    medias = df.groupby('x', sort=True)['y'].mean()
    return float(np.interp(x_ref, medias.index.to_numpy(dtype=float), medias.to_numpy(dtype=float)))


def _valor_referencia(df, x1, x2):
    """Un punto (x1 == x2) o la media de los puntos medidos entre x1 y x2."""
    if x1 == x2:
        return _valor_en(df, x1)
    _comprobar_rango(df, x1, x2)   # un rango que se sale de los datos no se recorta en silencio
    lo, hi = min(x1, x2), max(x1, x2)
    dentro = df[(df['x'] >= lo) & (df['x'] <= hi)]
    if dentro.empty:
        raise ErrorProcesado(f"no hay ningún punto medido entre x = {_x(lo)} y x = {_x(hi)}")
    return float(dentro['y'].mean())


def _recta_base(df, x1, x2):
    """Recta que pasa por el espectro en x1 y en x2, evaluada en todos los puntos."""
    if x1 == x2:
        raise ErrorProcesado("para la recta hacen falta dos referencias distintas")
    y1, y2 = _valor_en(df, x1), _valor_en(df, x2)
    pendiente = (y2 - y1) / (x2 - x1)
    return y1 + pendiente * (df['x'] - x1)


def _base_por_anclas(df, anclas, modo='lineal'):
    """
    Línea base por puntos de anclaje, como en Origin (Peak Analyzer) y otros
    programas: en cada ancla se toma el valor del espectro (interpolando
    entre los puntos vecinos, nunca extrapolando) y se unen con rectas
    ('lineal') o con una spline cúbica natural ('spline'). Fuera de la
    primera y la última ancla la base sigue en línea recta con la pendiente
    del extremo, igual que la recta entre dos referencias.
    """
    xs = sorted(set(float(a) for a in anclas))
    if len(xs) < 2:
        raise ErrorProcesado("hacen falta al menos dos puntos de anclaje distintos")
    ys = [_valor_en(df, a) for a in xs]
    x = df['x'].to_numpy(dtype=float)
    if modo == 'spline' and len(xs) >= 3:
        from scipy.interpolate import CubicSpline
        curva = CubicSpline(xs, ys, bc_type='natural')
        base = curva(np.clip(x, xs[0], xs[-1]))
        pend_ini, pend_fin = float(curva(xs[0], 1)), float(curva(xs[-1], 1))
    else:
        base = np.interp(x, xs, ys)
        pend_ini = (ys[1] - ys[0]) / (xs[1] - xs[0])
        pend_fin = (ys[-1] - ys[-2]) / (xs[-1] - xs[-2])
    base = np.where(x < xs[0], ys[0] + pend_ini * (x - xs[0]), base)
    base = np.where(x > xs[-1], ys[-1] + pend_fin * (x - xs[-1]), base)
    return base


def process_spectrum(dataframe, processing_steps):
    """
    Aplica una serie de pasos de procesamiento a un dataframe.
    """
    df = dataframe.copy()

    # Primero aplicamos la normalización si se solicita (para Luminiscencia)
    if processing_steps.get('normalize'):
        max_intensity = df['y'].max()
        if not max_intensity > 0:
            raise ErrorProcesado(f"no se puede normalizar: el máximo es {max_intensity!r} (debe ser > 0)")
        df['y'] = df['y'] / max_intensity

    # Luego aplicamos el método principal (corrección o suavizado)
    method = processing_steps.get('method')
    params = processing_steps.get('params', {})

    if method == 'min':
        baseline = df['y'].min()
        df['y'] -= baseline

    elif method == 'primer_valor':
        # El primer punto tal como está en el archivo (en un barrido de 800 a 200 nm, el de 800).
        if df.empty:
            raise ErrorProcesado("el espectro no tiene puntos")
        df['y'] -= df['y'].iloc[0]

    elif method == 'referencia':
        df['y'] -= _valor_referencia(df, params['x1'], params['x2'])

    elif method == 'dos_puntos':
        df['y'] -= _recta_base(df, params['x1'], params['x2'])

    elif method == 'anclas':
        df['y'] -= _base_por_anclas(df, params['anclas'], params.get('modo', 'lineal'))
    
    elif method == 'airpls':
        from .pybaselines_local import airpls
        intensity_array = df['y'].to_numpy()
        baseline, _ = airpls(intensity_array, **params)
        df['y'] -= baseline

    elif method == 'moving_average':
        df['y'] = df['y'].rolling(window=params.get('window', 5), center=True, min_periods=1).mean()

    elif method == 'savgol':
        window_length = params.get('window', 11)
        polyorder = params.get('order', 2)
        if window_length > len(df):
            raise ErrorProcesado(
                f"la ventana de Savitzky-Golay ({window_length}) es mayor que el número de puntos ({len(df)})")
        if window_length <= polyorder:
            raise ErrorProcesado("en Savitzky-Golay la ventana debe ser mayor que el orden")
        from scipy.signal import savgol_filter
        df['y'] = savgol_filter(df['y'], window_length=window_length, polyorder=polyorder)

    return df

def describir_procesado(processing_steps):
    """Texto legible con el procesado aplicado (para la interfaz y las exportaciones)."""
    partes = []
    if processing_steps.get('normalize'):
        partes.append("normalizado al máximo")
    method = processing_steps.get('method')
    params = processing_steps.get('params', {})
    if method == 'min':
        partes.append("línea base: resta del mínimo")
    elif method == 'primer_valor':
        partes.append("línea base: resta del primer valor del archivo")
    elif method == 'referencia':
        x1, x2 = params.get('x1'), params.get('x2')
        partes.append(f"línea base: resta del valor en x = {_x(x1)}" if x1 == x2 else
                      f"línea base: resta de la media entre x = {_x(x1)} y {_x(x2)}")
    elif method == 'dos_puntos':
        partes.append(f"línea base: recta entre x = {_x(params.get('x1'))} y x = {_x(params.get('x2'))}")
    elif method == 'anclas':
        anclas = ", ".join(_x(a) for a in sorted(set(params.get('anclas', []))))
        union = "spline cúbica" if params.get('modo') == 'spline' and len(set(params.get('anclas', []))) >= 3 \
            else "rectas"
        partes.append(f"línea base por puntos de anclaje en x = {anclas} (unidos con {union})")
    elif method == 'airpls':
        partes.append(f"línea base airPLS (lam={params.get('lam')}, p={params.get('p')})")
    elif method == 'moving_average':
        partes.append(f"media móvil (ventana={params.get('window', 5)}, centrada)")
    elif method == 'savgol':
        partes.append(f"Savitzky-Golay (ventana={params.get('window', 11)}, orden={params.get('order', 2)})")
    return "; ".join(partes)
