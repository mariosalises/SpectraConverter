# =============================================================================
# --- INICIO DEL PARCHE ANTI-CHEMOFFICE ---
# =============================================================================
import sys

CHEMOFFICE_PATH_IDENTIFIER = "PerkinElmer"
original_path_count = len(sys.path)
clean_sys_path = [
    path for path in sys.path
    if CHEMOFFICE_PATH_IDENTIFIER not in path
]

if len(clean_sys_path) < original_path_count:
    print("INFO: Se ha detectado y eliminado una ruta de ChemOffice que causaba conflictos.")
    sys.path = clean_sys_path
# =============================================================================
# --- FIN DEL PARCHE ---
# =============================================================================

import os
import tempfile
import threading
import tkinter as tk
from tkinter import messagebox
from tkinterdnd2 import TkinterDnD
from src.utils import resource_path
from PIL import Image, ImageTk


# --- INICIO DEL CÓDIGO DE TUFUP ---
def check_for_updates_async(root):
    """Comprueba actualizaciones en segundo plano para no bloquear el arranque."""

    def worker():
        try:
            from tufup.client import Client
            from version import __version__

            app_name = "SpectraConverter"

            if getattr(sys, "frozen", False):
                current_dir = os.path.dirname(sys.executable)
            else:
                current_dir = os.path.dirname(__file__)

            metadata_dir = tempfile.mkdtemp()
            local_metadata_dir = os.path.join(current_dir, "metadata")

            client = Client(
                app_name=app_name,
                app_version=__version__,
                repo_url='https://github.com/mariosalises/SpectraConverter/releases/latest/download',
                current_dir=current_dir,
                metadata_dir=metadata_dir,
                local_metadata_dir=local_metadata_dir
            )

            if client.check_for_updates():
                latest_version = client.get_latest_version()

                def ask_and_update():
                    if messagebox.askyesno(
                        "Actualización Disponible",
                        f"Hay una nueva versión ({latest_version}) disponible. ¿Quieres descargar e instalar?"
                    ):
                        threading.Thread(target=client.update, daemon=True).start()

                root.after(0, ask_and_update)

        except Exception as e:
            print(f"Advertencia: No se pudo comprobar actualizaciones: {e}")

    threading.Thread(target=worker, daemon=True).start()
# --- FIN DEL CÓDIGO DE TUFUP ---


class SplashScreen(tk.Toplevel):
    """
    Ventana de carga simple, auto-escalable y con esquinas redondeadas.
    """
    def __init__(self, parent):
        tk.Toplevel.__init__(self, parent)
        self.parent = parent

        self.overrideredirect(True)
        if sys.platform == 'win32':
            TRANSPARENT_COLOR = '#abcdef'
            self.wm_attributes('-transparentcolor', TRANSPARENT_COLOR)
        elif sys.platform == 'darwin':
            TRANSPARENT_COLOR = 'systemTransparent'
            self.wm_attributes('-transparent', True)
        else:
            TRANSPARENT_COLOR = 'white'
        self.config(bg=TRANSPARENT_COLOR)

        try:
            splash_image_path = resource_path('assets/splashprofesional.png')
            pil_image = Image.open(splash_image_path)

            screen_width = self.winfo_screenwidth()
            screen_height = self.winfo_screenheight()
            image_width, image_height = pil_image.size
            # Tamaño moderado: una imagen enorme tarda en convertirse y retrasa el arranque.
            max_allowed_width = min(int(screen_width * 0.45), 640)
            max_allowed_height = min(int(screen_height * 0.45), 430)
            scale_factor = min(max_allowed_width / image_width, max_allowed_height / image_height)

            if scale_factor < 1.0:
                self.width = int(image_width * scale_factor)
                self.height = int(image_height * scale_factor)
                pil_image.draft('RGBA', (self.width, self.height))
                pil_image = pil_image.resize((self.width, self.height), Image.Resampling.BILINEAR,
                                             reducing_gap=2.0)
            else:
                self.width = image_width
                self.height = image_height

            self.splash_image = ImageTk.PhotoImage(pil_image)

        except Exception as e:
            print(f"ERROR: No se pudo cargar o reescalar la imagen: {e}")
            self.splash_image = None
            self.width, self.height = 450, 250

        x = (self.winfo_screenwidth() / 2) - (self.width / 2)
        y = (self.winfo_screenheight() / 2) - (self.height / 2)
        self.geometry(f'{self.width}x{self.height}+{int(x)}+{int(y)}')

        canvas = tk.Label(self, image=self.splash_image, bg=TRANSPARENT_COLOR, borderwidth=0)
        canvas.pack()


def main():
    """Función principal que lanza el splash y luego la app."""

    from src.nombre_mac import poner_nombre
    poner_nombre("Spectra Converter")   # en macOS, en vez de «Python» en la barra de menús

    root = TkinterDnD.Tk()
    if sys.platform == 'win32':
        # En macOS el escalado por defecto ya es el correcto (Retina incluido).
        root.tk.call('tk', 'scaling', 1.0)
    root.withdraw()

    splash = SplashScreen(root)
    splash.update()

    def launch_main_app():
        # La ventana principal se construye mientras se ve el splash; no hay
        # ninguna espera artificial. Lo pesado (pandas, matplotlib, scipy) no
        # se importa aquí: se precarga en segundo plano con la ventana ya abierta.
        from src.ui import MainAppWindow, precargar_modulos_pesados

        MainAppWindow(root)
        splash.destroy()
        root.deiconify()
        root.after(200, precargar_modulos_pesados)

        if getattr(sys, 'frozen', False):
            # Se retrasa para priorizar una apertura inmediata de la interfaz.
            root.after(1500, lambda: check_for_updates_async(root))

    root.after(1, launch_main_app)
    root.mainloop()


if __name__ == "__main__":
    main()
