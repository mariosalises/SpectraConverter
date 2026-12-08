# spectraconverter_v4/src/actualizador.py
"""
Actualizaciones automáticas con tufup (metadatos firmados de TUF).

Cómo funciona:
- Cada versión se publica como una release de GitHub con, en plano, los
  metadatos firmados (N.root.json, timestamp.json, snapshot.json,
  targets.json) y un paquete por sistema:
  SpectraConverter-windows-X.Y.Z.tar.gz y SpectraConverter-macos-X.Y.Z.tar.gz.
  El cliente lee todo de .../releases/latest/download/ (las releases no
  admiten carpetas).
- El programa guarda sus metadatos y descargas en la carpeta de datos del
  usuario, nunca dentro de la instalación.
- La descarga se hace en segundo plano; la instalación, al cerrar: un
  pequeño script espera a que el programa se cierre, cambia los archivos y
  lo vuelve a abrir.

Solo funciona en la versión empaquetada (PyInstaller). Desde el código
fuente no hay nada que actualizar.
"""

import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

URL_RELEASES = 'https://github.com/mariosalises/SpectraConverter/releases/latest/download/'
NOMBRE_BASE = 'SpectraConverter'


class ErrorActualizacion(Exception):
    pass


def sistema():
    if sys.platform == 'win32':
        return 'windows'
    if sys.platform == 'darwin':
        return 'macos'
    return None


def nombre_paquete(plataforma=None):
    """Nombre del paquete en tufup: uno por sistema, en el mismo repositorio."""
    return f"{NOMBRE_BASE}-{plataforma or sistema()}"


def empaquetado():
    return bool(getattr(sys, 'frozen', False))


def carpeta_datos():
    """Carpeta de datos del usuario (se puede escribir sin permisos de administrador)."""
    if sys.platform == 'win32':
        base = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~\\AppData\\Local')
        return pathlib.Path(base) / NOMBRE_BASE
    if sys.platform == 'darwin':
        return pathlib.Path.home() / 'Library' / 'Application Support' / NOMBRE_BASE
    return pathlib.Path.home() / '.local' / 'share' / NOMBRE_BASE


def carpeta_instalacion():
    """
    Lo que se sustituye al actualizar:
    - Windows: la carpeta del .exe (PyInstaller en modo carpeta).
    - macOS: el paquete .app entero (…/Spectra Converter.app).
    """
    if not empaquetado():
        return None
    ejecutable = pathlib.Path(sys.executable).resolve()
    if sys.platform == 'darwin':
        for padre in ejecutable.parents:
            if padre.suffix == '.app':
                return padre
        return None
    return ejecutable.parent


def _root_incluido():
    from .utils import resource_path
    return pathlib.Path(resource_path(os.path.join('assets', 'metadata', 'root.json')))


def _se_puede_escribir(carpeta):
    try:
        with tempfile.TemporaryFile(dir=carpeta):
            pass
        return True
    except OSError:
        return False


class Actualizador:
    """
    Uso (en un hilo aparte para no bloquear la ventana):
        a = Actualizador(version)
        nueva = a.comprobar()          # '4.0.2' o None
        a.descargar(progreso)          # deja la actualización lista
        ...al cerrar el programa:
        a.instalar_al_salir()          # lanza el script y vuelve; el programa debe salir
    """

    def __init__(self, version_actual, url=URL_RELEASES, datos=None, instalacion=None,
                 plataforma=None, root_inicial=None):
        self.version_actual = version_actual
        self.url = url if url.endswith('/') else url + '/'
        self.plataforma = plataforma or sistema()
        if self.plataforma is None:
            raise ErrorActualizacion("Las actualizaciones automáticas solo están disponibles en Windows y macOS.")
        self.datos = pathlib.Path(datos) if datos else carpeta_datos() / 'actualizaciones'
        self.instalacion = pathlib.Path(instalacion) if instalacion else carpeta_instalacion()
        self.root_inicial = pathlib.Path(root_inicial) if root_inicial else _root_incluido()
        self.carpeta_metadatos = self.datos / 'metadata'
        self.carpeta_descargas = self.datos / 'targets'
        self.carpeta_extraida = self.datos / 'nueva_version'
        self.cliente = None
        self.nueva_version = None
        self.lista_para_instalar = None   # carpeta con la versión nueva, ya verificada y extraída

    # ------------------------------------------------------------ Comprobar

    def _preparar(self):
        for carpeta in (self.carpeta_metadatos, self.carpeta_descargas):
            carpeta.mkdir(parents=True, exist_ok=True)
        self._limpiar_descargas()
        destino = self.carpeta_metadatos / 'root.json'
        if not destino.exists():
            # Primera vez: se confía en el root.json que viene dentro del programa.
            if not self.root_inicial.exists():
                raise ErrorActualizacion(f"Falta el archivo de confianza {self.root_inicial}.")
            shutil.copy(self.root_inicial, destino)

    def _limpiar_descargas(self):
        """
        Borra lo que dejó la actualización anterior: los paquetes descargados
        de esta versión o de otras más antiguas (ya instalados, unos 100 MB) y
        la carpeta de la versión extraída. Solo toca archivos del programa.
        """
        try:
            from packaging.version import InvalidVersion, Version
            actual = Version(self.version_actual)
            patron = re.compile(rf'^{re.escape(nombre_paquete(self.plataforma))}-(.+?)\.(tar\.gz|patch)$')
            for archivo in self.carpeta_descargas.iterdir():
                m = patron.match(archivo.name)
                if not m or not archivo.is_file():
                    continue
                try:
                    vieja = Version(m.group(1)) <= actual
                except InvalidVersion:
                    continue
                if vieja:
                    archivo.unlink(missing_ok=True)
            if self.lista_para_instalar is None and self.carpeta_extraida.exists():
                shutil.rmtree(self.carpeta_extraida, ignore_errors=True)
        except Exception as e:   # noqa: BLE001 — limpiar nunca debe impedir actualizar
            print(f"Aviso: no se pudieron borrar las descargas antiguas: {e}")

    def comprobar(self):
        """Versión nueva disponible (texto) o None. Lanza ErrorActualizacion si no se puede comprobar."""
        if self.instalacion is None:
            raise ErrorActualizacion("Las actualizaciones solo funcionan en la versión instalada del programa.")
        self._preparar()
        try:
            from tufup.client import Client
            self.cliente = Client(
                app_name=nombre_paquete(self.plataforma),
                app_install_dir=self.instalacion,
                current_version=self.version_actual,
                metadata_dir=self.carpeta_metadatos,
                metadata_base_url=self.url,
                target_dir=self.carpeta_descargas,
                target_base_url=self.url,
                extract_dir=self.carpeta_extraida,
                refresh_required=False,
            )
            # tufup se traga algunos fallos de los metadatos (firma no válida,
            # descarga fallida) y responde «no hay nada nuevo». Se capturan
            # aquí para no decir «tienes la última versión» cuando no se sabe.
            fallos = []
            refrescar = self.cliente.refresh

            def refrescar_vigilado():
                try:
                    refrescar()
                except Exception as e:
                    fallos.append(e)
                    raise

            self.cliente.refresh = refrescar_vigilado
            nueva = self.cliente.check_for_updates(patch=False)
        except Exception as e:   # red, metadatos caducados o firma no válida
            raise ErrorActualizacion(f"No se pudo comprobar si hay actualizaciones: {e}") from e
        if fallos:
            raise ErrorActualizacion(f"No se pudo comprobar si hay actualizaciones: {fallos[0]}")
        self.nueva_version = str(nueva.version) if nueva else None
        return self.nueva_version

    # ------------------------------------------------------------ Descargar

    def descargar(self, progreso=None):
        """
        Descarga, verifica (hash y firma) y extrae la versión nueva. No toca
        la instalación. progreso(descargado, total) si se indica.
        """
        if self.cliente is None or self.nueva_version is None:
            raise ErrorActualizacion("Primero hay que comprobar si hay una versión nueva.")
        if self.carpeta_extraida.exists():
            shutil.rmtree(self.carpeta_extraida)
        self.carpeta_extraida.mkdir(parents=True)

        def recibir(src_dir, dst_dir, **_kw):
            # tufup llama aquí tras verificar y extraer; la instalación se hace después, al cerrar.
            self.lista_para_instalar = pathlib.Path(src_dir)

        def gancho(bytes_downloaded, bytes_expected):
            if progreso:
                progreso(bytes_downloaded, bytes_expected)

        try:
            self.cliente.download_and_apply_update(skip_confirmation=True, install=recibir,
                                                   progress_hook=gancho)
        except Exception as e:
            raise ErrorActualizacion(f"No se pudo descargar la actualización: {e}") from e
        if self.lista_para_instalar is None or not any(self.lista_para_instalar.iterdir()):
            raise ErrorActualizacion("La descarga no se ha podido verificar o está vacía.")
        return self.lista_para_instalar

    # ------------------------------------------------------------ Instalar

    def problema_de_permisos(self):
        """Texto si no se puede escribir donde está instalado el programa; None si se puede."""
        destino = self.instalacion
        if destino is None:
            return "Las actualizaciones solo funcionan en la versión instalada del programa."
        if 'AppTranslocation' in str(destino):
            # macOS ejecuta desde una copia de solo lectura las apps recién
            # descargadas que no se han movido de sitio.
            return ("macOS está abriendo el programa desde una copia temporal. Arrastra "
                    "«Spectra Converter» a la carpeta Aplicaciones, ábrelo desde allí y vuelve a intentarlo.")
        # macOS: hay que poder renombrar el .app (escribir en él y en su carpeta).
        # Windows: os.access no mira los permisos reales (Archivos de programa),
        # así que se prueba a crear un archivo.
        carpetas = [destino.parent, destino] if self.plataforma == 'macos' else [destino]
        if not all(_se_puede_escribir(c) for c in carpetas):
            return (f"No tienes permiso para modificar {destino}. Instala el programa en una carpeta "
                    "tuya o actualízalo con una cuenta de administrador.")
        return None

    def instalar_al_salir(self, pid=None, reabrir=True):
        """
        Deja preparado un script que, cuando este proceso termine, sustituye
        la instalación por la versión nueva y, si reabrir, abre el programa.
        El llamador debe cerrar el programa justo después.
        """
        if self.lista_para_instalar is None:
            raise ErrorActualizacion("No hay ninguna actualización descargada.")
        problema = self.problema_de_permisos()
        if problema:
            raise ErrorActualizacion(problema)
        pid = pid or os.getpid()
        if self.plataforma == 'macos':
            ruta = self._instalar_mac(pid, reabrir)
        else:
            ruta = self._instalar_windows(pid, reabrir)
        self.lista_para_instalar = None   # ya no se puede volver a usar: se ha movido
        return ruta

    def _instalar_mac(self, pid, reabrir):
        app = self.instalacion
        nueva = app.with_name(app.name + '.nueva')
        if nueva.exists():
            shutil.rmtree(nueva)
        # El paquete contiene "Contents/…": se coloca junto al .app actual
        # (mismo disco, así el cambio final es un simple renombrado).
        shutil.move(str(self.lista_para_instalar), str(nueva))
        antigua = app.with_name(app.name + '.antigua')
        script = (
            '#!/bin/sh\n'
            f'while kill -0 {pid} 2>/dev/null; do sleep 0.5; done\n'
            f'rm -rf "{antigua}"\n'
            f'if mv "{app}" "{antigua}" && mv "{nueva}" "{app}"; then\n'
            f'  rm -rf "{antigua}"\n'
            'else\n'
            f'  [ -d "{app}" ] || mv "{antigua}" "{app}"\n'
            'fi\n'
            + (f'open "{app}"\n' if reabrir else '') +
            'rm -f "$0"\n'
        )
        return self._lanzar_script(script, '.sh', ['/bin/sh'])

    def _instalar_windows(self, pid, reabrir):
        origen, destino = self.lista_para_instalar, self.instalacion
        nombre_exe = pathlib.Path(sys.executable).name
        exe = destino / nombre_exe
        # Sin /purge: si alguien instaló el programa en una carpeta compartida,
        # no se borra nada que no sea del programa.
        script = (
            '@echo off\r\n'
            ':esperar\r\n'
            # Espera a que se cierre el programa (ping hace de pausa: timeout
            # falla sin consola interactiva).
            f'tasklist /FI "PID eq {pid}" /NH 2>NUL | find /I "{nombre_exe}" >NUL\r\n'
            'if not errorlevel 1 (ping -n 2 127.0.0.1 >NUL & goto esperar)\r\n'
            f'robocopy "{origen}" "{destino}" /e /move /w:2 /r:15 >NUL\r\n'
            + (f'start "" "{exe}"\r\n' if reabrir else '') +
            '(goto) 2>nul & del "%~f0"\r\n'
        )
        return self._lanzar_script(script, '.bat', None)

    def _lanzar_script(self, contenido, sufijo, interprete):
        fd, ruta = tempfile.mkstemp(prefix='spectraconverter_actualizar_', suffix=sufijo)
        with os.fdopen(fd, 'w', newline='') as f:
            f.write(contenido)
        if interprete:
            subprocess.Popen(interprete + [ruta], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(['cmd', '/c', ruta], creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                             close_fds=True)
        return ruta
