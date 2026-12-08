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

import tkinter as tk
from tkinterdnd2 import TkinterDnD
from src.utils import resource_path
from PIL import Image, ImageTk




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

    if sys.platform == 'win32':
        # El programa se dibuja a la resolución real de la pantalla (texto
        # nítido) y Tk ajusta el tamaño de letra a los ppp: con el 150 % de
        # Windows, la letra sale un 50 % más grande, como en el resto de
        # programas. Antes se forzaba «tk scaling 1» y la letra salía pequeña.
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

    root = TkinterDnD.Tk()
    root.withdraw()

    splash = SplashScreen(root)
    splash.update()

    def launch_main_app():
        # La ventana principal se construye mientras se ve el splash; no hay
        # ninguna espera artificial. Lo pesado (pandas, matplotlib, scipy) no
        # se importa aquí: se precarga en segundo plano con la ventana ya abierta.
        from src.ui import MainAppWindow, precargar_modulos_pesados

        ventana = MainAppWindow(root)
        splash.destroy()
        root.deiconify()
        root.after(200, precargar_modulos_pesados)
        # Solo hace algo en la versión empaquetada; se retrasa para que la
        # ventana se abra antes. Si no hay red, no molesta.
        root.after(3000, ventana.actualizaciones.comprobar)

    root.after(1, launch_main_app)
    root.mainloop()


if __name__ == "__main__":
    main()
