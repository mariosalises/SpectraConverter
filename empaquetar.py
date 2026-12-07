# spectraconverter_v4/empaquetar.py
"""
Empaqueta el programa con PyInstaller para el sistema en el que se ejecuta.

    venv/bin/python empaquetar.py          (macOS)
    venv\\Scripts\\python empaquetar.py      (Windows)

Resultado en dist/:
- macOS:   «Spectra Converter.app» (así se llama en el Dock y en la barra de
           menús, en vez de «Python»).
- Windows: carpeta SpectraConverter\\ con SpectraConverter.exe.
- SpectraConverter-<sistema>-X.Y.Z.tar.gz: lo que firma `publicar.py` para
  el actualizador.
- SpectraConverter-<sistema>-X.Y.Z-instalar.zip: para la primera
  instalación (se descarga de la release, se descomprime y listo).

Los .tar.gz son lo que luego firma `publicar.py`. Se usa tar (no zip) porque
conserva los permisos y los enlaces simbólicos del paquete de macOS.

No usa ni necesita las claves de firma: se puede ejecutar en GitHub Actions.
"""

import pathlib
import plistlib
import shutil
import subprocess
import sys
import tarfile

RAIZ = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
from version import __version__  # noqa: E402

NOMBRE_VISIBLE = 'Spectra Converter'      # nombre del .app en macOS
NOMBRE_WINDOWS = 'SpectraConverter'       # carpeta y .exe en Windows
ID_PAQUETE = 'io.github.mariosalises.spectraconverter'


def _pyinstaller(argumentos):
    orden = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--windowed',
             '--distpath', str(RAIZ / 'dist'), '--workpath', str(RAIZ / 'build'),
             '--specpath', str(RAIZ / 'build'),
             '--add-data', f"{RAIZ / 'assets'}{':' if sys.platform != 'win32' else ';'}assets",
             '--collect-all', 'tkinterdnd2',
             *argumentos, str(RAIZ / 'main.py')]
    print('>', ' '.join(orden))
    subprocess.run(orden, check=True, cwd=RAIZ)


def _comprimir(carpeta, plataforma):
    """tar.gz con el contenido de la carpeta (no la carpeta en sí), como espera el actualizador."""
    destino = RAIZ / 'dist' / f'SpectraConverter-{plataforma}-{__version__}.tar.gz'
    if destino.exists():
        destino.unlink()
    with tarfile.open(destino, 'w:gz', format=tarfile.PAX_FORMAT) as tar:
        tar.add(carpeta, arcname='.')
    return destino


def empaquetar_mac():
    _pyinstaller(['--name', NOMBRE_VISIBLE, '--osx-bundle-identifier', ID_PAQUETE,
                  '--icon', str(RAIZ / 'assets' / 'icono.png')])
    app = RAIZ / 'dist' / f'{NOMBRE_VISIBLE}.app'
    info = app / 'Contents' / 'Info.plist'
    with open(info, 'rb') as f:
        datos = plistlib.load(f)
    datos.update({
        'CFBundleName': NOMBRE_VISIBLE,
        'CFBundleDisplayName': NOMBRE_VISIBLE,
        'CFBundleShortVersionString': __version__,
        'CFBundleVersion': __version__,
        'NSHighResolutionCapable': True,
        'LSMinimumSystemVersion': '11.0',
        # Idioma del programa. (Los botones Yes/No de los diálogos de Tk no
        # cambian con esto: Tk los tiene fijos en inglés en macOS.)
        'CFBundleDevelopmentRegion': 'es',
        'CFBundleLocalizations': ['es'],
        'CFBundleAllowMixedLocalizations': True,
    })
    with open(info, 'wb') as f:
        plistlib.dump(datos, f)
    # Al tocar Info.plist la firma ad hoc de PyInstaller deja de valer; en
    # Apple Silicon un programa sin firma válida no se abre. Se vuelve a firmar
    # (ad hoc: sin cuenta de desarrollador).
    subprocess.run(['codesign', '--force', '--deep', '--sign', '-', str(app)], check=True)
    subprocess.run(['codesign', '--verify', '--deep', '--strict', str(app)], check=True)
    # Carpeta intermedia de PyInstaller en modo carpeta: no hace falta.
    sobrante = RAIZ / 'dist' / NOMBRE_VISIBLE
    if sobrante.is_dir():
        shutil.rmtree(sobrante)
    # ditto conserva los enlaces simbólicos y la firma del .app.
    zip_ = RAIZ / 'dist' / f'SpectraConverter-macos-{__version__}-instalar.zip'
    zip_.unlink(missing_ok=True)
    subprocess.run(['ditto', '-c', '-k', '--keepParent', str(app), str(zip_)], check=True)
    return app, _comprimir(app, 'macos')


def empaquetar_windows():
    _pyinstaller(['--name', NOMBRE_WINDOWS, '--icon', str(RAIZ / 'assets' / 'app_icon.ico')])
    carpeta = RAIZ / 'dist' / NOMBRE_WINDOWS
    zip_ = RAIZ / 'dist' / f'SpectraConverter-windows-{__version__}-instalar'
    shutil.make_archive(str(zip_), 'zip', root_dir=carpeta.parent, base_dir=carpeta.name)
    return carpeta, _comprimir(carpeta, 'windows')


def main():
    if sys.platform == 'darwin':
        programa, paquete = empaquetar_mac()
    elif sys.platform == 'win32':
        programa, paquete = empaquetar_windows()
    else:
        sys.exit('Solo se empaqueta para macOS y Windows.')
    print(f'\nPrograma: {programa}\nPaquete para publicar: {paquete}')


if __name__ == '__main__':
    main()
