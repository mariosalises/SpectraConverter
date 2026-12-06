# spectraconverter_v4/src/data_processor.py

# scipy se importa solo cuando hace falta: tarda medio segundo en cargar y
# no se necesita para abrir la aplicación.
class ErrorProcesado(ValueError):
    """El procesado pedido no se puede aplicar a este espectro."""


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
    elif method == 'airpls':
        partes.append(f"línea base airPLS (lam={params.get('lam')}, p={params.get('p')})")
    elif method == 'moving_average':
        partes.append(f"media móvil (ventana={params.get('window', 5)}, centrada)")
    elif method == 'savgol':
        partes.append(f"Savitzky-Golay (ventana={params.get('window', 11)}, orden={params.get('order', 2)})")
    return "; ".join(partes)
