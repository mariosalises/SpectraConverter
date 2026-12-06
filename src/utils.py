import sys
import os

def resource_path(relative_path):
    """
    Obtiene la ruta absoluta a un recurso, funciona tanto en desarrollo
    como para un ejecutable de PyInstaller.
    """
    try:
        # PyInstaller crea una carpeta temporal y guarda la ruta en _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        # Si no, usa la ruta normal relativa al archivo utils.py
        # Sube un nivel para llegar a la carpeta raíz del proyecto
        base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

    return os.path.join(base_path, relative_path)


# Extensiones de archivos de medidas que se leen. Está aquí (y no en
# data_parser) para que la ventana inicial no tenga que importar pandas.
EXTENSIONES_ADMITIDAS = ('.txt', '.asc', '.csv', '.tsv')


_cache_imagenes = {}


def imagen_reducida(relative_path, lado_max):
    """Abre una imagen de assets reducida a lado_max px (decodifica el PNG una sola vez)."""
    from PIL import Image
    if relative_path not in _cache_imagenes:
        img = Image.open(resource_path(relative_path))
        img.draft('RGBA', (512, 512))
        img = img.convert('RGBA')
        img.thumbnail((512, 512))
        _cache_imagenes[relative_path] = img
    img = _cache_imagenes[relative_path].copy()
    img.thumbnail((lado_max, lado_max))
    return img
