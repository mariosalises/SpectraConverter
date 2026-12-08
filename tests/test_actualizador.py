"""
Actualizador (src/actualizador.py) y publicación (publicar.py) de punta a
punta, con claves y repositorio de prueba en una carpeta temporal y un
servidor HTTP local. Nunca se usan las claves de keystore/.
"""
import functools
import http.server
import os
import pathlib
import shutil
import subprocess
import sys
import tarfile
import threading
import time

import pytest

import publicar
from src import actualizador as act


def _paquete(carpeta, plataforma, version, contenido):
    """Crea un SpectraConverter-<plataforma>-<version>.tar.gz como los de empaquetar.py."""
    origen = carpeta / f'origen-{plataforma}-{version}'
    for ruta, texto in contenido.items():
        (origen / ruta).parent.mkdir(parents=True, exist_ok=True)
        (origen / ruta).write_text(texto)
    destino = carpeta / f'SpectraConverter-{plataforma}-{version}.tar.gz'
    with tarfile.open(destino, 'w:gz') as tar:
        tar.add(origen, arcname='.')
    return destino


def _mac(carpeta, version):
    return _paquete(carpeta, 'macos', version, {'Contents/Info.plist': version,
                                                 'Contents/MacOS/programa': f'mac {version}'})


def _win(carpeta, version):
    return _paquete(carpeta, 'windows', version, {'SpectraConverter.exe': f'win {version}',
                                                   '_internal/datos.txt': version})


@pytest.fixture
def repo_prueba(tmp_path):
    from tufup.repo import Repository
    r = Repository(app_name='SpectraConverter-macos', repo_dir=tmp_path / 'repo', keys_dir=tmp_path / 'claves',
                   expiration_days=dict(root=365, targets=365, snapshot=365, timestamp=365))
    r.save_config = lambda: None
    r.initialize()
    return tmp_path


@pytest.fixture
def servidor(tmp_path):
    carpeta = tmp_path / 'release'
    carpeta.mkdir()
    manejador = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(carpeta))
    manejador.log_message = lambda *a, **k: None
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), manejador)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield carpeta, f'http://127.0.0.1:{srv.server_address[1]}/'
    srv.shutdown()


def _publicar(base, version, plataformas=('macos', 'windows'), **kw):
    paquetes = []
    if 'macos' in plataformas:
        paquetes.append(_mac(base, version))
    if 'windows' in plataformas:
        paquetes.append(_win(base, version))
    return publicar.publicar_version(paquetes, base / 'repo', base / 'claves', base / f'salida-{version}', **kw)


def _subir(salida, release):
    """Como una release nueva: lo que se sirve es solo lo de la última."""
    for f in release.iterdir():
        f.unlink()
    for f in salida.iterdir():
        shutil.copy2(f, release / f.name)


def _actualizador(base, url, plataforma, version='4.0.0'):
    instalacion = base / ('Spectra Converter.app' if plataforma == 'macos' else 'SpectraConverter')
    instalacion.mkdir(exist_ok=True)
    return act.Actualizador(version, url=url, datos=base / f'datos-{plataforma}', instalacion=instalacion,
                            plataforma=plataforma, root_inicial=base / 'repo' / 'metadata' / '1.root.json')


# ------------------------------------------------------------ Publicar

def test_publicar_deja_la_release_completa(repo_prueba):
    salida, version, faltan = _publicar(repo_prueba, '4.1.0')
    assert version == '4.1.0' and faltan == []
    assert sorted(p.name for p in salida.iterdir()) == [
        '1.root.json', 'SpectraConverter-macos-4.1.0.tar.gz', 'SpectraConverter-windows-4.1.0.tar.gz',
        'snapshot.json', 'targets.json', 'timestamp.json']


def test_la_version_siguiente_quita_la_anterior_de_targets(repo_prueba):
    _publicar(repo_prueba, '4.1.0')
    salida, _, _ = _publicar(repo_prueba, '4.2.0')
    import json
    targets = json.loads((salida / 'targets.json').read_text())['signed']['targets']
    assert sorted(targets) == ['SpectraConverter-macos-4.2.0.tar.gz', 'SpectraConverter-windows-4.2.0.tar.gz']


def test_publicar_solo_un_sistema_lleva_el_paquete_vigente_del_otro(repo_prueba):
    _publicar(repo_prueba, '4.1.0')
    salida, _, faltan = _publicar(repo_prueba, '4.1.1', plataformas=('macos',), permitir_uno=True)
    nombres = {p.name for p in salida.iterdir()}
    assert {'SpectraConverter-macos-4.1.1.tar.gz', 'SpectraConverter-windows-4.1.0.tar.gz'} <= nombres
    assert faltan == []


@pytest.mark.parametrize('caso', ['falta_uno', 'versiones_distintas', 'repetida', 'nombre_raro', 'contenido'])
def test_publicar_rechaza_errores(repo_prueba, caso):
    base = repo_prueba
    if caso == 'falta_uno':
        paquetes = [_mac(base, '4.1.0')]
    elif caso == 'versiones_distintas':
        paquetes = [_mac(base, '4.1.0'), _win(base, '4.1.1')]
    elif caso == 'repetida':
        _publicar(base, '4.1.0')
        paquetes = [_mac(base, '4.1.0'), _win(base, '4.1.0')]
        for p in paquetes:   # que no lo frene «ya existe» sino la versión
            (base / 'repo' / 'targets' / p.name).unlink(missing_ok=True)
    elif caso == 'nombre_raro':
        otro = base / 'Programa-4.1.0.tar.gz'
        shutil.copy(_mac(base, '4.1.0'), otro)
        paquetes = [otro]
    else:   # un paquete de Windows con nombre de macOS
        malo = base / 'SpectraConverter-macos-4.1.0.tar.gz'
        shutil.copy(_win(base, '4.1.0'), malo)
        paquetes = [malo, _win(base, '4.1.0')]
    with pytest.raises(publicar.ErrorPublicacion):
        publicar.publicar_version(paquetes, base / 'repo', base / 'claves', base / 'salida-x')


def test_renovar_alarga_la_caducidad(repo_prueba):
    _publicar(repo_prueba, '4.1.0')
    salida, repo = publicar.renovar(repo_prueba / 'repo', repo_prueba / 'claves', repo_prueba / 'renovado', dias=500)
    import json
    import datetime
    expira = json.loads((salida / 'timestamp.json').read_text())['signed']['expires']
    assert datetime.datetime.fromisoformat(expira.rstrip('Z')) > datetime.datetime.now() + datetime.timedelta(days=490)


# ------------------------------------------------------------ Cliente

@pytest.mark.parametrize('plataforma', ['macos', 'windows'])
def test_comprueba_descarga_y_verifica(repo_prueba, servidor, plataforma):
    release, url = servidor
    salida, _, _ = _publicar(repo_prueba, '4.1.0')
    _subir(salida, release)
    a = _actualizador(repo_prueba, url, plataforma)
    assert a.comprobar() == '4.1.0'
    carpeta = a.descargar()
    if plataforma == 'macos':
        assert (carpeta / 'Contents' / 'MacOS' / 'programa').read_text() == 'mac 4.1.0'
    else:
        assert (carpeta / 'SpectraConverter.exe').read_text() == 'win 4.1.0'
    # Con la versión ya instalada no hay nada nuevo.
    assert _actualizador(repo_prueba, url, plataforma, version='4.1.0').comprobar() is None


def test_borra_las_descargas_ya_instaladas(repo_prueba):
    a = _actualizador(repo_prueba, 'http://localhost:1/', 'windows', version='4.1.1')
    descargas = a.carpeta_descargas
    descargas.mkdir(parents=True)
    for nombre in ('SpectraConverter-windows-4.1.0.tar.gz', 'SpectraConverter-windows-4.1.1.tar.gz',
                   'SpectraConverter-windows-4.2.0.tar.gz', 'SpectraConverter-macos-4.0.0.tar.gz', 'otra.txt'):
        (descargas / nombre).write_text('x')
    (a.carpeta_extraida / 'sobra').mkdir(parents=True)
    a._preparar()
    assert sorted(p.name for p in descargas.iterdir()) == [
        'SpectraConverter-macos-4.0.0.tar.gz', 'SpectraConverter-windows-4.2.0.tar.gz', 'otra.txt']
    assert not a.carpeta_extraida.exists()


def test_programa_antiguo_sigue_la_cadena_de_roots(repo_prueba, servidor):
    """Tras renovar root (2.root.json), un programa con el 1.root.json incluido sigue actualizando."""
    release, url = servidor
    _publicar(repo_prueba, '4.1.0')
    publicar.renovar(repo_prueba / 'repo', repo_prueba / 'claves', repo_prueba / 'renov', con_root=True)
    salida, _, _ = _publicar(repo_prueba, '4.2.0')
    assert (salida / '2.root.json').exists()
    _subir(salida, release)
    assert _actualizador(repo_prueba, url, 'macos').comprobar() == '4.2.0'


def test_paquete_alterado_no_se_instala(repo_prueba, servidor):
    release, url = servidor
    salida, _, _ = _publicar(repo_prueba, '4.1.0')
    _subir(salida, release)
    # Alguien cambia el paquete del servidor sin volver a firmar.
    _paquete(release.parent / 'falso', 'macos', '4.1.0', {'Contents/MacOS/programa': 'malicioso'})
    shutil.copy(release.parent / 'falso' / 'SpectraConverter-macos-4.1.0.tar.gz',
                release / 'SpectraConverter-macos-4.1.0.tar.gz')
    a = _actualizador(repo_prueba, url, 'macos')
    assert a.comprobar() == '4.1.0'
    with pytest.raises(act.ErrorActualizacion):
        a.descargar()


def test_metadatos_firmados_con_otra_clave_se_rechazan(repo_prueba, servidor, tmp_path):
    release, url = servidor
    salida, _, _ = _publicar(repo_prueba, '4.1.0')
    _subir(salida, release)
    # El programa confía en un root de otro repositorio (otras claves).
    from tufup.repo import Repository
    otro = Repository(app_name='x', repo_dir=tmp_path / 'otro', keys_dir=tmp_path / 'otras')
    otro.save_config = lambda: None
    otro.initialize()
    a = act.Actualizador('4.0.0', url=url, datos=tmp_path / 'd', instalacion=tmp_path / 'inst',
                         plataforma='macos', root_inicial=tmp_path / 'otro' / 'metadata' / '1.root.json')
    (tmp_path / 'inst').mkdir()
    with pytest.raises(act.ErrorActualizacion):
        a.comprobar()


def test_sin_servidor_da_error_claro(repo_prueba):
    a = _actualizador(repo_prueba, 'http://127.0.0.1:9/', 'macos')
    with pytest.raises(act.ErrorActualizacion):
        a.comprobar()


def test_desde_el_codigo_no_hay_instalacion(monkeypatch):
    monkeypatch.setattr(sys, 'frozen', False, raising=False)
    assert act.carpeta_instalacion() is None


# ------------------------------------------------------------ Instalar

@pytest.mark.skipif(sys.platform == 'win32', reason='script de macOS')
def test_instalar_en_mac_espera_al_proceso_y_cambia_el_app(repo_prueba, servidor):
    release, url = servidor
    salida, _, _ = _publicar(repo_prueba, '4.1.0')
    _subir(salida, release)
    a = _actualizador(repo_prueba, url, 'macos')
    (a.instalacion / 'Contents').mkdir()
    (a.instalacion / 'Contents' / 'viejo.txt').write_text('viejo')
    a.comprobar()
    a.descargar()
    proceso = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(1.5)'])
    script = a.instalar_al_salir(pid=proceso.pid, reabrir=False)
    time.sleep(0.5)
    # Mientras el programa sigue abierto no se toca nada.
    assert (a.instalacion / 'Contents' / 'viejo.txt').exists()
    proceso.wait()
    for _ in range(50):
        if not os.path.exists(script):
            break
        time.sleep(0.1)
    assert not os.path.exists(script)
    assert (a.instalacion / 'Contents' / 'MacOS' / 'programa').read_text() == 'mac 4.1.0'
    assert not (a.instalacion / 'Contents' / 'viejo.txt').exists()
    assert not a.instalacion.with_name(a.instalacion.name + '.antigua').exists()
    assert not a.instalacion.with_name(a.instalacion.name + '.nueva').exists()


def test_script_de_windows(repo_prueba, servidor, monkeypatch):
    release, url = servidor
    salida, _, _ = _publicar(repo_prueba, '4.1.0')
    _subir(salida, release)
    a = _actualizador(repo_prueba, url, 'windows')
    a.comprobar()
    a.descargar()
    capturado = {}
    monkeypatch.setattr(a, '_lanzar_script', lambda c, s, i: capturado.update(c=c, s=s) or 'x')
    monkeypatch.setattr(sys, 'executable', r'C:\Programas\SpectraConverter\SpectraConverter.exe')
    a.instalar_al_salir(pid=4321, reabrir=True)
    c = capturado['c']
    assert capturado['s'] == '.bat' and '\r\n' in c
    assert 'PID eq 4321' in c and 'SpectraConverter.exe' in c
    assert f'robocopy "{a.carpeta_extraida}" "{a.instalacion}" /e /move' in c
    assert '/purge' not in c.lower()
    assert c.index('robocopy') < c.index('start ""')
    # Sin reabrir, no arranca el programa.
    a.lista_para_instalar = a.carpeta_extraida
    a.instalar_al_salir(pid=4321, reabrir=False)
    assert 'start ""' not in capturado['c']


def test_sin_permisos_no_se_instala(repo_prueba, tmp_path):
    a = _actualizador(repo_prueba, 'http://127.0.0.1:9/', 'macos')
    a.instalacion = tmp_path / 'AppTranslocation' / 'X' / 'Spectra Converter.app'
    assert 'Aplicaciones' in a.problema_de_permisos()
    a.lista_para_instalar = tmp_path
    with pytest.raises(act.ErrorActualizacion):
        a.instalar_al_salir(pid=1)


# ------------------------------------------------------------ Ventana

class _Falso:
    def __init__(self, nueva='4.2.0', fallo=None):
        self.nueva_version = None
        self.lista_para_instalar = None
        self._nueva, self._fallo = nueva, fallo
        self.instalado = None

    def comprobar(self):
        if self._fallo:
            raise act.ErrorActualizacion(self._fallo)
        self.nueva_version = self._nueva
        return self._nueva

    def problema_de_permisos(self):
        return None

    def descargar(self, progreso=None):
        progreso(50, 100)
        progreso(100, 100)
        self.lista_para_instalar = pathlib.Path('.')
        return self.lista_para_instalar

    def instalar_al_salir(self, pid=None, reabrir=True):
        self.instalado = reabrir


def _esperar(root, condicion, segundos=5):
    fin = time.time() + segundos
    while not condicion() and time.time() < fin:
        root.update()
        time.sleep(0.02)
    assert condicion()


@pytest.fixture
def root():
    import tkinter as tk
    r = tk.Tk()
    r.withdraw()
    yield r
    r.destroy()


def _gestor(root, monkeypatch, falso, respuestas):
    from src import actualizacion_ui as aui
    dialogos = []
    monkeypatch.setattr(aui.act, 'empaquetado', lambda: True)
    monkeypatch.setattr(aui.messagebox, 'askyesno', lambda t, m: dialogos.append(m) or respuestas.pop(0))
    monkeypatch.setattr(aui.messagebox, 'showinfo', lambda t, m: dialogos.append(m))
    monkeypatch.setattr(aui.messagebox, 'showwarning', lambda t, m: dialogos.append(m))
    estados = []
    g = aui.GestorActualizaciones(root, '4.1.0', estados.append, fabrica=lambda v: falso)
    return g, dialogos, estados


def test_ventana_descarga_y_reinicia(root, monkeypatch):
    falso = _Falso()
    salir = []
    root.bind('<<SalirParaActualizar>>', lambda e: salir.append(1))
    g, dialogos, estados = _gestor(root, monkeypatch, falso, [True, True])
    g.comprobar()
    _esperar(root, lambda: salir)
    assert '4.2.0' in dialogos[0] and '4.1.0' in dialogos[0]
    assert any('50 %' in e for e in estados)
    assert g.lista and g.reiniciar_al_salir
    g.antes_de_salir()
    assert falso.instalado is True


def test_ventana_instala_al_cerrar_sin_reabrir(root, monkeypatch):
    falso = _Falso()
    g, dialogos, _ = _gestor(root, monkeypatch, falso, [True, False])
    g.comprobar()
    _esperar(root, lambda: len(dialogos) == 2)
    g.antes_de_salir()
    assert falso.instalado is False


def test_ventana_sin_red_calla_al_arrancar_y_avisa_a_mano(root, monkeypatch):
    g, dialogos, _ = _gestor(root, monkeypatch, _Falso(fallo='sin red'), [])
    g.comprobar()
    _esperar(root, lambda: not g.ocupado)
    assert dialogos == []
    g.comprobar(manual=True)
    _esperar(root, lambda: dialogos)
    assert 'sin red' in dialogos[0]


def test_ventana_al_dia(root, monkeypatch):
    g, dialogos, _ = _gestor(root, monkeypatch, _Falso(nueva=None), [])
    g.comprobar(manual=True)
    _esperar(root, lambda: dialogos)
    assert 'última versión (4.1.0)' in dialogos[0]
    g.antes_de_salir()   # nada que instalar: no hace nada


def test_ventana_desde_el_codigo(root, monkeypatch):
    from src import actualizacion_ui as aui
    g, dialogos, _ = _gestor(root, monkeypatch, _Falso(), [])
    monkeypatch.setattr(aui.act, 'empaquetado', lambda: False)
    g.comprobar()
    assert dialogos == [] and g.actualizador is None
    g.comprobar(manual=True)
    assert 'versión instalada' in dialogos[0]
