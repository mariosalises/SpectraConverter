import os
import subprocess
import sys
import json

BUNDLE_DIR = os.path.join(os.getcwd(), "SpectraConverter")
REPO_URL = "https://github.com/TU_USUARIO/SpectraConverter"

def init_repo():
    if not os.path.exists(BUNDLE_DIR):
        os.makedirs(BUNDLE_DIR)
        subprocess.run([
            sys.executable, "-m", "tufup", "init",
            "--repo-url", REPO_URL,
            "--bundle-dir", BUNDLE_DIR
        ], check=True)

def check_update():
    """
    Ejecuta TUF Up en modo update pero captura si hay nueva versión.
    Retorna True si hay nueva versión.
    """
    try:
        result = subprocess.run([
            sys.executable, "-m", "tufup", "update",
            "--bundle-dir", BUNDLE_DIR,
            "--dry-run"  # No descarga aún, solo verifica
        ], capture_output=True, text=True)

        output = result.stdout + result.stderr
        if "Found new version" in output:
            # Extraer versión nueva
            version_line = [line for line in output.splitlines() if "Found new version" in line][0]
            new_version = version_line.split()[-1]
            return True, new_version
        return False, None
    except subprocess.CalledProcessError as e:
        print("Error verificando actualización:", e)
        return False, None

def apply_update():
    """
    Descarga la nueva versión.
    """
    try:
        subprocess.run([
            sys.executable, "-m", "tufup", "update",
            "--bundle-dir", BUNDLE_DIR
        ], check=True)
        print("Actualización completada correctamente.")
    except subprocess.CalledProcessError as e:
        print("Error aplicando actualización:", e)

if __name__ == "__main__":
    init_repo()
    has_update, new_version = check_update()
    if has_update:
        # Aquí puedes reemplazar esto con un popup en tu interfaz
        print(f"Nueva versión disponible: {new_version}")
        user_input = input("¿Deseas actualizar ahora? [s/n]: ")
        if user_input.lower() == "s":
            apply_update()
        else:
            print("Actualización pospuesta.")
    else:
        print("Ya tienes la última versión.")
