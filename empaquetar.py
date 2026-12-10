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
- Para la primera instalación: SpectraConverter-macos-X.Y.Z-instalar.zip
  (se descomprime y se arrastra a Aplicaciones) y
  SpectraConverter-windows-X.Y.Z-instalar.exe (instalador; necesita Inno
  Setup 6 en el Windows donde se empaqueta).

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
import zipfile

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


def comprimir_app(app, zip_):
    """
    Zip del .app para instalarlo. ditto conserva los enlaces simbólicos y la
    firma. Sin atributos extendidos: en un Mac cada archivo lleva alguno
    (com.apple.provenance) y ditto los guardaría como archivos «._…» que al
    descomprimir quedan dentro del .app, rompen la firma y macOS dice que
    está «dañado» (pasó con la 4.1.2, empaquetada en local).
    """
    subprocess.run(['ditto', '-c', '-k', '--norsrc', '--noextattr', '--noqtn', '--noacl', '--keepParent',
                    str(app), str(zip_)], check=True)
    with zipfile.ZipFile(zip_) as z:
        sobrantes = [n for n in z.namelist() if '/._' in n or n.startswith(('._', '__MACOSX'))]
    if sobrantes:
        zip_.unlink()
        raise RuntimeError(f'El zip lleva metadatos de macOS que romperían la firma: {sobrantes[:3]}')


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
    zip_ = RAIZ / 'dist' / f'SpectraConverter-macos-{__version__}-instalar.zip'
    zip_.unlink(missing_ok=True)
    comprimir_app(app, zip_)
    return app, _comprimir(app, 'macos')


def _info_version_windows():
    """Archivo de versión del .exe (Propiedades > Detalles): nombre, versión y autor."""
    partes = [int(n) for n in __version__.split('.')[:3]] + [0]
    while len(partes) < 4:
        partes.insert(-1, 0)
    tupla = tuple(partes[:4])
    texto = f'''VSVersionInfo(
  ffi=FixedFileInfo(filevers={tupla}, prodvers={tupla}),
  kids=[StringFileInfo([StringTable('0C0A04B0', [
    StringStruct('CompanyName', 'Mario Sánchez'),
    StringStruct('FileDescription', 'Spectra Converter'),
    StringStruct('FileVersion', '{__version__}'),
    StringStruct('InternalName', 'SpectraConverter'),
    StringStruct('OriginalFilename', 'SpectraConverter.exe'),
    StringStruct('ProductName', 'Spectra Converter'),
    StringStruct('ProductVersion', '{__version__}')])]),
    VarFileInfo([VarStruct('Translation', [0x0C0A, 1200])])]
)
'''
    ruta = RAIZ / 'build' / 'version_windows.txt'
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding='utf-8')
    return ruta


def _iscc():
    """Compilador de Inno Setup (ISCC.exe), donde suele instalarse."""
    import os
    candidatos = [shutil.which('iscc')]
    for base in (os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles'),
                 os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs')):
        if base:
            candidatos.append(os.path.join(base, 'Inno Setup 6', 'ISCC.exe'))
    for c in candidatos:
        if c and os.path.exists(c):
            return c
    sys.exit('No se encuentra Inno Setup 6 (ISCC.exe). Instálalo desde https://jrsoftware.org/isdl.php '
             'o con «winget install JRSoftware.InnoSetup».')


def empaquetar_windows():
    _pyinstaller(['--name', NOMBRE_WINDOWS, '--icon', str(RAIZ / 'assets' / 'app_icon.ico'),
                  '--version-file', str(_info_version_windows())])
    carpeta = RAIZ / 'dist' / NOMBRE_WINDOWS
    # Instalador: acceso en el menú Inicio y en el escritorio; nadie tiene
    # que abrir el .exe desde su carpeta (fuera de ella no funciona).
    subprocess.run([_iscc(), '/Q', f'/DVersion={__version__}', f'/DOrigen={carpeta}',
                    f"/DSalida={RAIZ / 'dist'}", f"/DIcono={RAIZ / 'assets' / 'app_icon.ico'}",
                    str(RAIZ / 'instalador.iss')], check=True)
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
