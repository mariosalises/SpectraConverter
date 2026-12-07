# spectraconverter_v4/publicar.py
"""
Firma una versión nueva para el actualizador y prepara los archivos de la
release de GitHub. Lo ejecuta el usuario en su ordenador, que es donde están
las claves (keystore/). Nunca subas keystore/ a ningún sitio.

Publicar la versión X.Y.Z (después de cambiar version.py y empaquetar):

    venv/bin/python publicar.py version \\
        dist/SpectraConverter-macos-X.Y.Z.tar.gz \\
        ruta/a/SpectraConverter-windows-X.Y.Z.tar.gz

    Deja en publicacion/vX.Y.Z/ todo lo que hay que subir a la release vX.Y.Z
    y muestra la orden de `gh` para hacerlo.

Renovar las firmas sin publicar versión (caducan al año; el programa avisa
si no puede comprobar actualizaciones):

    venv/bin/python publicar.py renovar

    Deja los metadatos nuevos en publicacion/renovado-AAAA-MM-DD/; hay que
    subirlos a la última release, sustituyendo los que tiene.

Cómo funciona: cada release lleva, en plano, todos los N.root.json, los
metadatos firmados (timestamp, snapshot, targets) y un paquete por sistema.
El programa lee de .../releases/latest/download/, así que siempre ve la
última release. Por eso cada release tiene que llevar el paquete de los dos
sistemas, aunque solo haya cambiado uno.
"""

import argparse
import datetime
import json
import pathlib
import shutil
import sys

RAIZ = pathlib.Path(__file__).resolve().parent
NOMBRE_BASE = 'SpectraConverter'
PLATAFORMAS = ('windows', 'macos')
ROLES_RENOVABLES = ('targets', 'snapshot', 'timestamp')


class ErrorPublicacion(Exception):
    pass


def _config():
    with open(RAIZ / '.tufup-repo-config', encoding='utf-8') as f:
        return json.load(f)


def abrir_repositorio(plataforma, repo_dir=None, keys_dir=None):
    """
    Repositorio tufup para el paquete de un sistema. Los dos sistemas comparten
    repositorio y claves; cambia solo el nombre del paquete.
    """
    from tufup.repo import Repository
    config = _config()
    repo = Repository(
        app_name=f'{NOMBRE_BASE}-{plataforma}',
        repo_dir=repo_dir or RAIZ / config['repo_dir'],
        keys_dir=keys_dir or RAIZ / config['keys_dir'],
        key_map=config['key_map'],
        encrypted_keys=config['encrypted_keys'],
        expiration_days=config['expiration_days'],
        thresholds=config['thresholds'],
    )
    # tufup reescribe .tufup-repo-config si el nombre no coincide; aquí el
    # nombre cambia a propósito según el sistema, así que no se guarda.
    repo.save_config = lambda: None
    repo._load_keys_and_roles(create_keys=False)
    return repo


def leer_paquete(ruta):
    """(plataforma, versión) a partir de SpectraConverter-<sistema>-<versión>.tar.gz."""
    from tufup.common import TargetMeta
    ruta = pathlib.Path(ruta)
    if not ruta.is_file():
        raise ErrorPublicacion(f'No existe {ruta}.')
    meta = TargetMeta(ruta.name)
    if not meta.is_archive:
        raise ErrorPublicacion(f'{ruta.name} no es un paquete .tar.gz.')
    for plataforma in PLATAFORMAS:
        if meta.name == f'{NOMBRE_BASE}-{plataforma}':
            return plataforma, str(meta.version)
    raise ErrorPublicacion(f'{ruta.name} no se llama SpectraConverter-windows-… ni SpectraConverter-macos-….')


def _comprobar_paquete(ruta, plataforma):
    """Mira por encima que el contenido es del sistema que dice el nombre."""
    import tarfile
    with tarfile.open(ruta, 'r:gz') as tar:
        nombres = [n.lstrip('./') for n in tar.getnames()]
    if plataforma == 'macos':
        esperado = 'Contents/Info.plist'
    else:
        esperado = 'SpectraConverter.exe'
    if esperado not in nombres:
        raise ErrorPublicacion(f'{pathlib.Path(ruta).name} no contiene {esperado}: '
                               'no parece un paquete de empaquetar.py.')


def _archivos_de_metadatos(metadata_dir):
    """Todos los N.root.json (los programas antiguos los necesitan para ponerse al día) y los demás."""
    roots = sorted(metadata_dir.glob('*.root.json'), key=lambda p: int(p.name.split('.')[0]))
    return roots + [metadata_dir / f'{rol}.json' for rol in ('timestamp', 'snapshot', 'targets')]


def _paquetes_vigentes(repo):
    """Rutas de repo/targets de la última versión de cada sistema según targets.json."""
    from tufup.common import TargetMeta
    ultimos = {}
    for nombre in repo.roles.targets.signed.targets:
        meta = TargetMeta(nombre)
        if not meta.is_archive:
            continue
        for plataforma in PLATAFORMAS:
            if meta.name == f'{NOMBRE_BASE}-{plataforma}':
                if plataforma not in ultimos or ultimos[plataforma].version < meta.version:
                    ultimos[plataforma] = meta
    return {p: repo.targets_dir / m.filename for p, m in ultimos.items()}


def publicar_version(paquetes, repo_dir=None, keys_dir=None, salida=None, permitir_uno=False):
    """
    Registra y firma los paquetes; devuelve la carpeta con los archivos de la
    release. Todos los paquetes tienen que ser de la misma versión.
    """
    from tufup.common import TargetMeta

    leidos = {}
    for ruta in paquetes:
        plataforma, version = leer_paquete(ruta)
        if plataforma in leidos:
            raise ErrorPublicacion(f'Hay dos paquetes de {plataforma}.')
        _comprobar_paquete(ruta, plataforma)
        leidos[plataforma] = (pathlib.Path(ruta), version)
    versiones = {v for _, v in leidos.values()}
    if len(versiones) != 1:
        raise ErrorPublicacion(f'Los paquetes son de versiones distintas: {sorted(versiones)}.')
    version = versiones.pop()
    if len(leidos) < len(PLATAFORMAS) and not permitir_uno:
        falta = [p for p in PLATAFORMAS if p not in leidos]
        raise ErrorPublicacion(f'Falta el paquete de {", ".join(falta)}. Cada release debe llevar los dos '
                               'sistemas (usa --solo-uno si de verdad quieres publicar solo uno).')

    repo = None
    for plataforma, (ruta, _) in leidos.items():
        repo = repo or abrir_repositorio(plataforma, repo_dir, keys_dir)
        nombre = f'{NOMBRE_BASE}-{plataforma}'
        anteriores = [TargetMeta(n) for n in repo.roles.targets.signed.targets
                      if TargetMeta(n).name == nombre]
        if any(m.version >= TargetMeta(ruta.name).version for m in anteriores):
            raise ErrorPublicacion(f'Ya hay publicada una versión de {plataforma} igual o más nueva que '
                                   f'{version}. Sube el número en version.py.')
        destino = repo.targets_dir / ruta.name
        if destino.exists():
            raise ErrorPublicacion(f'{destino} ya existe y no está publicado; bórralo o revísalo antes.')
        repo.targets_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ruta, destino)
        # Las versiones viejas de este sistema salen de targets.json: el
        # programa siempre salta a la última y así la lista no crece sin fin.
        for meta in anteriores:
            del repo.roles.targets.signed.targets[meta.filename]
        repo.roles.add_or_update_target(local_path=destino, custom={'user': None, 'tufup': {'required': False}})

    repo.publish_changes(private_key_dirs=[repo.keys_dir])

    salida = pathlib.Path(salida) if salida else RAIZ / 'publicacion' / f'v{version}'
    if salida.exists() and any(salida.iterdir()):
        raise ErrorPublicacion(f'{salida} ya existe y no está vacía.')
    salida.mkdir(parents=True, exist_ok=True)
    vigentes = _paquetes_vigentes(repo)
    faltan = [p for p in PLATAFORMAS if p not in vigentes or not vigentes[p].exists()]
    for archivo in _archivos_de_metadatos(repo.metadata_dir) + [r for r in vigentes.values() if r.exists()]:
        shutil.copy2(archivo, salida / archivo.name)
    return salida, version, faltan


def renovar(repo_dir=None, keys_dir=None, salida=None, dias=None, con_root=False):
    """
    Vuelve a firmar targets, snapshot y timestamp con una caducidad nueva. Con
    con_root también root (crea N.root.json nuevo); hay que hacerlo antes de
    que caduque root, o los programas instalados dejarán de actualizarse.
    """
    repo = abrir_repositorio(PLATAFORMAS[0], repo_dir, keys_dir)
    for rol in (('root',) if con_root else ()) + ROLES_RENOVABLES:
        if dias:
            repo.expiration_days[rol] = dias
        repo.refresh_expiration_date(rol, days=dias)
        # Se sube la versión a mano: si la fecha nueva coincide con la que ya
        # tenía (renovar dos veces el mismo día), tufup no lo vería como cambio.
        getattr(repo.roles, rol).signed.version += 1
    repo.publish_changes(private_key_dirs=[repo.keys_dir])
    hoy = datetime.date.today().isoformat()
    salida = pathlib.Path(salida) if salida else RAIZ / 'publicacion' / f'renovado-{hoy}'
    salida.mkdir(parents=True, exist_ok=True)
    for archivo in _archivos_de_metadatos(repo.metadata_dir):
        shutil.copy2(archivo, salida / archivo.name)
    return salida, repo


def caducidades(repo_dir=None):
    """{rol: fecha de caducidad} de los metadatos publicados (no hacen falta claves)."""
    config = _config()
    carpeta = pathlib.Path(repo_dir or RAIZ / config['repo_dir']) / 'metadata'
    fechas = {}
    for rol in ('root', 'targets', 'snapshot', 'timestamp'):
        with open(carpeta / f'{rol}.json', encoding='utf-8') as f:
            fechas[rol] = json.load(f)['signed']['expires']
    return fechas


def main(argv=None):
    p = argparse.ArgumentParser(description='Firma versiones del programa para el actualizador.')
    sub = p.add_subparsers(dest='orden', required=True)
    v = sub.add_parser('version', help='publica una versión nueva')
    v.add_argument('paquetes', nargs='+', help='SpectraConverter-<sistema>-X.Y.Z.tar.gz (los dos sistemas)')
    v.add_argument('--solo-uno', action='store_true', help='permite publicar un solo sistema')
    r = sub.add_parser('renovar', help='renueva la caducidad de las firmas')
    r.add_argument('--dias', type=int, help='días de validez (por defecto, los de .tufup-repo-config)')
    r.add_argument('--root', action='store_true', help='renueva también root.json (cada año)')
    sub.add_parser('caducidad', help='muestra cuándo caducan las firmas')
    for s in (v, r):
        s.add_argument('--repo', help=argparse.SUPPRESS)
        s.add_argument('--claves', help=argparse.SUPPRESS)
        s.add_argument('--salida', help='carpeta donde dejar los archivos de la release')
    args = p.parse_args(argv)

    try:
        if args.orden == 'caducidad':
            for rol, fecha in caducidades().items():
                print(f'{rol:10} caduca el {fecha}')
            return 0
        if args.orden == 'version':
            salida, version, faltan = publicar_version(args.paquetes, args.repo, args.claves, args.salida,
                                                       permitir_uno=args.solo_uno)
            print(f'\nVersión {version} firmada. Archivos de la release en:\n  {salida}\n')
            if faltan:
                print(f'AVISO: la release no lleva paquete de {", ".join(faltan)}; quien use ese sistema '
                      'no podrá actualizar hasta la próxima.\n')
            print('Súbelos con (desde la carpeta del proyecto, después de hacer push del commit):')
            print(f'  gh release create v{version} --target work --title "Spectra Converter {version}" '
                  f'"{salida}"/*')
            print('\nY haz commit de repo/metadata y assets/ si han cambiado.')
        else:
            salida, _ = renovar(args.repo, args.claves, args.salida, args.dias, con_root=args.root)
            print(f'\nFirmas renovadas. Sube los metadatos a la última release, sustituyendo los que hay:')
            print(f'  gh release upload <última versión, p. ej. v4.1.0> "{salida}"/*.json --clobber')
            print('\nY haz commit de repo/metadata.' + (' Copia también repo/metadata/root.json en '
                                                       'assets/metadata/ para las instalaciones nuevas.'
                                                       if args.root else ''))
    except ErrorPublicacion as e:
        print(f'Error: {e}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
