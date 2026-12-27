# spectraconverter_v4/src/ui.py

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinterdnd2 import DND_FILES
import math
import os
import re
import sys
import traceback
from .utils import EXTENSIONES_ADMITIDAS, imagen_reducida, resource_path
from PIL import Image, ImageTk, ImageEnhance

from . import tema

# data_parser, data_plotter, data_processor y data_exporter se importan dentro
# de las funciones que los usan: cargan pandas, matplotlib y scipy, que tardan
# en importarse y no hacen falta para enseñar la ventana inicial.

COLORES = tema.COLORES


def precargar_modulos_pesados():
    """
    Importa en segundo plano lo que tarda en cargar, para que al soltar la
    primera carpeta ya esté listo. Solo importa módulos: no toca Tk, así que
    es seguro hacerlo fuera del hilo principal.
    """
    def trabajo():
        try:
            from . import data_parser, data_exporter, data_processor  # noqa: F401  (pandas, openpyxl)
            import matplotlib.figure  # noqa: F401
            import matplotlib.backends.backend_agg  # noqa: F401
            import scipy.signal  # noqa: F401
            import scipy.sparse.linalg  # noqa: F401
        except Exception as e:   # la precarga es opcional: si falla, se importará al usarlo
            print(f"Aviso: no se pudo precargar un módulo: {e}")

    import threading
    threading.Thread(target=trabajo, name="precarga", daemon=True).start()


# Milisegundos sin teclear para aplicar un valor escrito.
_ESPERA_AL_ESCRIBIR = 600


class MainAppWindow:
    def __init__(self, root):
        self.root = root
        self.root.title("Spectra Converter")
        self.escala = tema.escala(self.root)
        self.load_view_size = self._tamano(820, 600)
        self.processing_view_size = self._tamano(1240, 760)
        self.load_view_minsize = self._minimo(640, 480)
        self.processing_view_minsize = self._minimo(980, 620)
        self.root.geometry(self.load_view_size)
        self.root.minsize(self.load_view_minsize[0], self.load_view_minsize[1])

        self.fuentes = tema.aplicar(self.root)
        self._create_menu()
        self.set_window_icon()

        self.original_watermark_img = None
        self.watermark_photo = None
        self.resize_job = None
        self.loaded_spectra = []
        self.plotter = None
        self.current_exp_type = None
        self._aplicar_pendiente = None      # after() de la aplicación al escribir un valor
        self._avisos_en_estado = False      # avisos de parámetros en la barra, sin ventana
        self._opciones_previas = {}         # opciones que corresponden a lo que se ve
        self._restaurando_opciones = False
        self._apartados = {}                # procesado quitado por faltar valores: {espectro: (datos, texto)}
        self.nombres_usuario = {}   # nombres de columna escritos por el usuario
        self.last_clicked_index = None
        self.processing_applied = False
        self.current_plot_uses_processed = False
        self.table_row_to_index = {}
        self.exp_buttons = {}

        self.status_var = tk.StringVar(value="Listo para cargar archivos.")
        barra = ttk.Frame(self.root)
        barra.pack(side="bottom", fill="x")
        ttk.Separator(barra, orient="horizontal").pack(fill="x")
        ttk.Label(barra, textvariable=self.status_var, style='Status.TLabel').pack(fill="x")

        self.main_container = ttk.Frame(self.root, style='Fondo.TFrame')
        self.main_container.pack(expand=True, fill="both")
        self.load_frame = ttk.Frame(self.main_container, style='Fondo.TFrame')
        self.processing_frame = ttk.Frame(self.main_container, style='Fondo.TFrame')
        self._processing_widgets_creados = False
        self.create_load_widgets()
        self.show_load_view()

        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)

        from version import __version__
        from .actualizacion_ui import GestorActualizaciones
        self.version = __version__
        self.actualizaciones = GestorActualizaciones(self.root, __version__, self.status_var.set)
        self.root.bind('<<SalirParaActualizar>>', lambda _e: self._salir_para_actualizar())

    def set_window_icon(self):
        icon_path = resource_path('assets/app_icon.ico')
        try:
            if sys.platform == 'win32':
                # default=: también para las demás ventanas (avisos, diálogos),
                # que si no salen con la pluma de Tk/Python.
                self.root.iconbitmap(default=icon_path)
            else:
                # .ico solo vale en Windows; en macOS/Linux se usa el PNG, reducido (es de 1042 px).
                icon_path = 'assets/icono.png'
                self.app_icon = ImageTk.PhotoImage(imagen_reducida(icon_path, 128))
                self.root.iconphoto(True, self.app_icon)
        except (tk.TclError, OSError):
            print(f"Advertencia: No se pudo cargar el icono '{icon_path}'.")

    def load_original_image(self, relative_path):
        try:
            return imagen_reducida(relative_path, 220)
        except Exception as e:
            print(f"Advertencia: No se pudo cargar la imagen de marca de agua: {e}")
            return None

    def _px(self, n):
        """Píxeles de diseño (pantalla al 100 %) a píxeles de esta pantalla."""
        return int(round(n * self.escala))

    def _minimo(self, ancho, alto):
        # Nunca mayor que la pantalla (portátiles pequeños con escala alta).
        return (min(self._px(ancho), int(self.root.winfo_screenwidth() * 0.9)),
                min(self._px(alto), int(self.root.winfo_screenheight() * 0.85)))

    def _tamano(self, ancho, alto):
        ancho, alto = self._minimo(ancho, alto)
        return f"{ancho}x{alto}"

    def center_window(self):
        self.root.update_idletasks()
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        x = (screen_width // 2) - (width // 2)
        y = (screen_height // 2) - (height // 2)
        self.root.geometry(f'{width}x{height}+{x}+{y}')

    def show_load_view(self):
        self.root.geometry(self.load_view_size)
        self.root.minsize(self.load_view_minsize[0], self.load_view_minsize[1])
        self.root.after(10, self.center_window)
        self.processing_frame.pack_forget()
        self.load_frame.pack(expand=True, fill="both")
        self._activar_menus_procesado(False)

    def show_processing_view(self):
        self._asegurar_vista_procesado()
        self.root.geometry(self.processing_view_size)
        self.root.minsize(self.processing_view_minsize[0], self.processing_view_minsize[1])
        self.root.after(10, self.center_window)
        self.load_frame.pack_forget()
        self.processing_frame.pack(expand=True, fill="both")
        self._activar_menus_procesado(True)
        self.current_plot_uses_processed = False
        self.plotter.plot_spectra(self._con_nombres(), use_processed=False)
        self._populate_spectra_list()
        self._sync_table_selector()
        self._refresh_data_table()

    # ------------------------------------------------------------------ Carga

    def create_load_widgets(self):
        cont = ttk.Frame(self.load_frame, style='Fondo.TFrame', padding=(32, 28, 32, 22))
        cont.pack(expand=True, fill="both")
        ttk.Label(cont, text="Spectra Converter", style='Titulo.TLabel').pack(anchor="w")
        ttk.Label(cont, text="Lee espectros de tus equipos, revísalos y expórtalos a Excel u Origin.",
                  style='Subtitulo.TLabel').pack(anchor="w", pady=(2, 18))

        self.drop_zone = tk.Canvas(cont, background=COLORES['fondo'], highlightthickness=0, bd=0,
                                   cursor="hand2")
        self.drop_zone.pack(expand=True, fill="both")
        self._drop_activa = False
        ttk.Label(cont, text="Formatos: " + "  ".join(EXTENSIONES_ADMITIDAS)
                  + "     ·     Los archivos originales solo se leen; nunca se modifican.",
                  style='FondoSuave.TLabel').pack(anchor="w", pady=(12, 0))
        self.setup_drop_zone_events()

    def setup_drop_zone_events(self):
        self.drop_zone.drop_target_register(DND_FILES)
        self.drop_zone.dnd_bind('<<Drop>>', self.on_drop)
        self.drop_zone.dnd_bind('<<DropEnter>>', self._al_entrar_arrastre)
        self.drop_zone.dnd_bind('<<DropLeave>>', self._al_salir_arrastre)
        self.drop_zone.bind('<Button-1>', self.on_drop_zone_click)
        self.drop_zone.bind('<Enter>', self.on_enter_drop_zone)
        self.drop_zone.bind('<Leave>', self.on_leave_drop_zone)
        self.drop_zone.bind('<Configure>', self.on_resize_drop_zone)

    def _al_entrar_arrastre(self, event):
        self._dibujar_zona(True)
        return event.action

    def _al_salir_arrastre(self, event):
        self._dibujar_zona(False)
        return event.action

    def on_resize_drop_zone(self, event):
        if self.resize_job:
            self.root.after_cancel(self.resize_job)
        self.resize_job = self.root.after(30, self._dibujar_zona)

    def _dibujar_zona(self, activa=None):
        """Zona de soltar: rectángulo redondeado con borde discontinuo, icono y textos."""
        if activa is not None:
            self._drop_activa = activa
        c = self.drop_zone
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 20 or h < 20:
            return
        activa = self._drop_activa
        color = COLORES['acento'] if activa else COLORES['borde_zona']
        fondo = COLORES['acento_claro'] if activa else COLORES['superficie']
        r, m = 22, 3
        x0, y0, x1, y1 = m, m, w - m, h - m
        puntos = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
                  x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
        c.create_polygon(puntos, smooth=True, fill=fondo, outline=color, width=2, dash=(8, 6))

        if self.original_watermark_img is None:
            self.original_watermark_img = self.load_original_image('assets/icono.png')
        cy = h // 2 - 10
        if self.original_watermark_img is not None and h > 240:
            lado = max(64, min(130, h // 4))
            img = self.original_watermark_img.copy()
            img.thumbnail((lado, lado))
            alpha = img.split()[3]
            img.putalpha(ImageEnhance.Brightness(alpha).enhance(0.95 if activa else 0.6))
            self.watermark_photo = ImageTk.PhotoImage(img)
            c.create_image(w // 2, cy - lado // 2 - 6, image=self.watermark_photo)
            cy += 28
        titulo = "Suelta la carpeta aquí" if activa else "Arrastra aquí una carpeta con espectros"
        c.create_text(w // 2, cy, text=titulo, fill=COLORES['acento'] if activa else COLORES['texto'],
                      font=self.fuentes['seccion'])
        c.create_text(w // 2, cy + 26, text="o haz clic para elegirla", fill=COLORES['texto_suave'],
                      font=self.fuentes['normal'])

    def on_enter_drop_zone(self, event):
        self._dibujar_zona(True)

    def on_leave_drop_zone(self, event):
        self._dibujar_zona(False)

    # ------------------------------------------------------------------ Procesado

    def _asegurar_vista_procesado(self):
        """La vista de procesado (matplotlib incluido) se construye la primera vez que hace falta."""
        if not self._processing_widgets_creados:
            self.create_processing_widgets()
            self._processing_widgets_creados = True

    def create_processing_widgets(self):
        from . import data_plotter

        control_panel = ttk.Frame(self.processing_frame, width=self._px(370), style='Tarjeta.TFrame', padding=16)
        control_panel.pack(side="left", fill="y", padx=(12, 6), pady=12)
        control_panel.pack_propagate(False)
        view_panel = ttk.Frame(self.processing_frame, style='Fondo.TFrame')
        view_panel.pack(side="right", expand=True, fill="both", padx=(6, 12), pady=12)

        action_frame = ttk.Frame(control_panel)
        action_frame.pack(side="bottom", fill="x", pady=(12, 0))
        ttk.Separator(control_panel, orient="horizontal").pack(side="bottom", fill="x", pady=(12, 0))
        ttk.Button(action_frame, text="Exportar…", style='Acento.TButton',
                   command=self._on_export).pack(side="bottom", fill="x", pady=(8, 0))
        botones = ttk.Frame(action_frame)
        botones.pack(side="bottom", fill="x")
        # No hay botón «Aplicar»: cada opción se aplica al pulsarla.
        ttk.Button(botones, text="Restablecer", command=self._on_reset_processing).pack(fill="x")

        contenido = ttk.Frame(control_panel)
        contenido.pack(side="top", fill="both", expand=True)

        ttk.Label(contenido, text="PASO 1", style='Paso.TLabel').pack(anchor="w")
        ttk.Label(contenido, text="Tipo de experimento", style='Seccion.TLabel').pack(anchor="w", pady=(0, 8))
        exp_type_frame = ttk.Frame(contenido)
        exp_type_frame.pack(fill="x")
        for clave, texto, lado in (('uvvis', "UV-Vis / Absorción", "left"), ('lumi', "Luminiscencia", "right")):
            boton = ttk.Button(exp_type_frame, text=texto, style='Big.TButton',
                               command=lambda c=clave: self._show_processing_options(c))
            boton.pack(side=lado, fill="x", expand=True, padx=(0, 4) if lado == "left" else (4, 0))
            self.exp_buttons[clave] = boton

        self.options_container = ttk.Frame(contenido)
        self.options_container.pack(fill="x", pady=(10, 0))

        ttk.Label(contenido, text="PASO 2", style='Paso.TLabel').pack(anchor="w", pady=(14, 0))
        cabecera_lista = ttk.Frame(contenido)
        cabecera_lista.pack(fill="x", pady=(0, 6))
        ttk.Label(cabecera_lista, text="Espectros", style='Seccion.TLabel').pack(side="left")
        ttk.Label(cabecera_lista, text="Mayús+clic: rango", style='Suave.TLabel').pack(side="right")

        list_frame = ttk.Frame(contenido, style='Tarjeta.TFrame', padding=1)
        list_frame.pack(fill="both", expand=True)
        self.spectra_list_canvas = tk.Canvas(list_frame, background=COLORES['superficie'], highlightthickness=0)
        list_scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.spectra_list_canvas.yview)
        self.scrollable_frame = ttk.Frame(self.spectra_list_canvas, style='White.TFrame', padding=(6, 4))
        self.spectra_list_canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.spectra_list_canvas.configure(yscrollcommand=list_scrollbar.set)
        list_scrollbar.pack(side="right", fill="y")
        self.spectra_list_canvas.pack(side="left", fill="both", expand=True)
        self._rueda_desplaza(self.spectra_list_canvas)

        self.view_notebook = ttk.Notebook(view_panel)
        self.view_notebook.pack(fill="both", expand=True)

        plot_tab = ttk.Frame(self.view_notebook, padding=8)
        table_tab = ttk.Frame(self.view_notebook, padding=8)
        self.view_notebook.add(plot_tab, text="Gráfico")
        self.view_notebook.add(table_tab, text="Tabla de datos")

        table_controls = ttk.Frame(table_tab)
        table_controls.pack(fill="x", pady=(0, 8))
        ttk.Label(table_controls, text="Espectro:").pack(side="left")

        self.table_spectrum_var = tk.StringVar()
        self.table_spectrum_selector = ttk.Combobox(table_controls, textvariable=self.table_spectrum_var,
                                                    state="readonly", width=40)
        self.table_spectrum_selector.pack(side="left", padx=8)
        self.table_spectrum_selector.bind("<<ComboboxSelected>>", lambda _e: self._refresh_data_table())

        self.table_source_var = tk.StringVar(value="Vista: datos crudos")
        ttk.Label(table_controls, textvariable=self.table_source_var, style='Suave.TLabel').pack(side="left", padx=8)
        ttk.Label(table_controls, text="Doble clic en una celda para editarla", style='Suave.TLabel').pack(side="right")

        table_grid_frame = ttk.Frame(table_tab)
        table_grid_frame.pack(fill="both", expand=True)

        self.data_table = ttk.Treeview(table_grid_frame, columns=("x", "y"), show="headings", selectmode="browse")
        # Un clic en la cabecera abre los nombres de las columnas.
        self.data_table.heading("x", text="X", command=self._editar_nombres_columnas)
        self.data_table.heading("y", text="Y", command=self._editar_nombres_columnas)
        self.data_table.column("x", width=self._px(200), anchor="e")
        self.data_table.column("y", width=self._px(200), anchor="e")
        self.data_table.tag_configure('par', background=COLORES['fila_par'])

        y_scroll = ttk.Scrollbar(table_grid_frame, orient="vertical", command=self.data_table.yview)
        x_scroll = ttk.Scrollbar(table_grid_frame, orient="horizontal", command=self.data_table.xview)
        self.data_table.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)

        self.data_table.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        table_grid_frame.columnconfigure(0, weight=1)
        table_grid_frame.rowconfigure(0, weight=1)

        self.data_table.bind("<Double-1>", self._on_table_cell_double_click)

        self.plotter = data_plotter.SpectraPlotter(plot_tab)

    def _rueda_desplaza(self, canvas):
        """Rueda del ratón sobre la lista de espectros (Windows, macOS y Linux)."""
        def rueda(evento):
            if sys.platform == 'darwin':
                paso = -evento.delta
            else:
                paso = -int(evento.delta / 120) if evento.delta else 0
            if evento.num == 4:
                paso = -1
            elif evento.num == 5:
                paso = 1
            if paso:
                canvas.yview_scroll(paso, "units")

        def activar(_e):
            canvas.bind_all("<MouseWheel>", rueda)
            canvas.bind_all("<Button-4>", rueda)
            canvas.bind_all("<Button-5>", rueda)

        def desactivar(_e):
            canvas.unbind_all("<MouseWheel>")
            canvas.unbind_all("<Button-4>")
            canvas.unbind_all("<Button-5>")

        canvas.bind("<Enter>", activar)
        canvas.bind("<Leave>", desactivar)

    # ------------------------------------------------------------ Nombres de las columnas

    def _con_nombres(self, espectros=None):
        """Espectros con los nombres de columna que se muestran y se exportan."""
        from . import nombres_columnas
        return nombres_columnas.aplicar(self.loaded_spectra if espectros is None else espectros,
                                        self.current_exp_type, self.nombres_usuario)

    def _columnas(self, spectrum):
        from . import nombres_columnas
        return nombres_columnas.efectivas(spectrum, self.current_exp_type, self.nombres_usuario)

    def _nombres_cambiados(self):
        if self.plotter is not None and self.loaded_spectra:
            self.plotter.actualizar_titulos(self._con_nombres())
        self._refresh_data_table()

    def _editar_nombres_columnas(self):
        if not self.loaded_spectra:
            return None
        from . import nombres_columnas
        primero = self.loaded_spectra[0]

        def aceptar(nuevos):
            self.nombres_usuario = {eje: col for eje, col in nuevos.items() if col is not None}
            self._nombres_cambiados()
            self.status_var.set("Nombres de las columnas actualizados.")

        return nombres_columnas.dialogo(
            self.root, self._columnas(primero),
            nombres_columnas.efectivas(primero, self.current_exp_type), aceptar, self.escala)

    def _vaciar_opciones(self):
        """
        Quita las opciones del experimento. Tk no encoge solo un marco que se
        queda vacío: sin esto conservaba el alto de las opciones de UV-Vis y
        la lista de espectros quedaba comprimida.
        """
        self._cancelar_pendiente()
        for widget in self.options_container.winfo_children():
            widget.destroy()
        self.options_container.configure(height=1)

    def _marcar_experimento(self, clave):
        for k, boton in self.exp_buttons.items():
            boton.configure(style='Elegido.TButton' if k == clave else 'Big.TButton')

    def on_drop(self, event):
        self.on_leave_drop_zone(event) 
        rutas = self.root.tk.splitlist(event.data)
        if not rutas:
            return
        if len(rutas) > 1:
            messagebox.showinfo("Varias carpetas", f"Se ha soltado más de un elemento; se carga solo el primero:\n{rutas[0]}")
        self.process_folder(rutas[0])

    def on_drop_zone_click(self, event):
        path = filedialog.askdirectory(title="Selecciona la carpeta con los espectros")
        if path: self.process_folder(path)
            
    def process_folder(self, folder_path):
        self.status_var.set(f"Analizando carpeta: {os.path.basename(folder_path)}...")
        self.root.update_idletasks()
        if not os.path.isdir(folder_path):
            self.status_var.set("Error: La ruta soltada no es una carpeta válida."); return
        
        from . import data_parser
        extensiones = data_parser.EXTENSIONES_ADMITIDAS
        files_to_process = sorted(
            (f for f in os.listdir(folder_path)
             if f.lower().endswith(extensiones) and os.path.isfile(os.path.join(folder_path, f))),
            key=str.lower)
        if not files_to_process:
            self.status_var.set(f"Aviso: No se encontraron archivos {', '.join(extensiones)}."); return

        espectros = []
        self.informe_lectura = []
        for filename in files_to_process:
            full_path = os.path.join(folder_path, filename)
            self.status_var.set(f"Leyendo: {filename}...")
            self.root.update_idletasks()
            lectura = data_parser.leer_archivo(full_path)
            self.informe_lectura.append(lectura)
            espectros.extend(data_parser.espectros_desde_lectura(lectura))

        if not espectros:
            self.status_var.set("Proceso finalizado. No se pudieron cargar datos válidos.")
            self._mostrar_informe_lectura(titulo="Sin datos")
            return

        self.loaded_spectra = data_parser.etiquetas_unicas(espectros)
        self.nombres_usuario = {}
        n_err = sum(1 for l in self.informe_lectura if not l.ok)
        n_av = sum(1 for l in self.informe_lectura if l.ok and l.avisos)
        self.status_var.set(
            f"Se cargaron {len(self.loaded_spectra)} espectros de {len(files_to_process)} archivos"
            + (f" ({n_err} sin leer, {n_av} con avisos)." if n_err or n_av else "."))
        self.processing_applied = False
        self.show_processing_view()
        if n_err or n_av:
            self._mostrar_informe_lectura()

    def _texto_informe_lectura(self):
        lineas = []
        for lectura in getattr(self, 'informe_lectura', []):
            if not lectura.ok:
                lineas.append(f"✗ {lectura.nombre_archivo}: NO LEÍDO. {lectura.error}")
            elif lectura.avisos:
                lineas.append(f"⚠ {lectura.nombre_archivo}:")
                lineas.extend(f"    - {a}" for a in lectura.avisos)
        return "\n".join(lineas)

    def _mostrar_informe_lectura(self, titulo="Avisos de lectura"):
        texto = self._texto_informe_lectura()
        if not texto:
            messagebox.showinfo(titulo, "Todos los archivos se han leído sin avisos.")
            return
        ventana = tk.Toplevel(self.root)
        ventana.title(titulo)
        ventana.geometry("760x420")
        ventana.transient(self.root)
        caja = tk.Text(ventana, wrap="word", font=self.fuentes['normal'], relief="flat", padx=10, pady=8,
                       background=COLORES['superficie'], foreground=COLORES['texto'])
        barra = ttk.Scrollbar(ventana, orient="vertical", command=caja.yview)
        caja.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        caja.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        caja.insert("1.0", texto)
        caja.configure(state="disabled")
        ttk.Button(ventana, text="Cerrar", command=ventana.destroy).place(relx=1.0, rely=1.0, x=-30, y=-12, anchor="se")

    def _populate_spectra_list(self):
        for widget in self.scrollable_frame.winfo_children():
            widget.destroy()

        self.spectra_vars = {}
        self.ordered_filenames = [spec['filename'] for spec in self.loaded_spectra]

        for filename in self.ordered_filenames:
            var = tk.BooleanVar(value=True)
            self.spectra_vars[filename] = var
            cb = ttk.Checkbutton(self.scrollable_frame, text=filename, variable=var, style='White.TCheckbutton')
            cb.bind("<Button-1>", lambda e, f=filename: self._on_spectrum_click(e, f))
            cb.pack(anchor="w", padx=5, pady=2)

        self.scrollable_frame.update_idletasks()
        self.spectra_list_canvas.config(scrollregion=self.spectra_list_canvas.bbox("all"))
        self.last_clicked_index = None
        self._sync_table_selector()

    def _on_spectrum_click(self, event, filename):
        current_index = self.ordered_filenames.index(filename)

        def process_click():
            var = self.spectra_vars[filename]
            new_state = var.get()
            is_shift = (event.state & 0x0001) != 0
            is_ctrl = (event.state & 0x0004) != 0

            if is_shift and self.last_clicked_index is not None:
                start = min(self.last_clicked_index, current_index)
                end = max(self.last_clicked_index, current_index)
                for i in range(start, end + 1):
                    self.spectra_vars[self.ordered_filenames[i]].set(new_state)
                self._update_full_plot_visibility()
            elif is_ctrl:
                self._update_single_line_visibility(filename)
            else:
                self._update_single_line_visibility(filename)
                self.last_clicked_index = current_index
            self._sync_table_selector()
            self._refresh_data_table()
        
        event.widget.after_idle(process_click)

    def _update_single_line_visibility(self, filename):
        if not self.plotter: return
        is_visible = self.spectra_vars[filename].get()
        self.plotter.toggle_spectrum_visibility(filename, is_visible)
        self.plotter.canvas.draw()

    def _update_full_plot_visibility(self):
        if not self.plotter: return
        for filename, var in self.spectra_vars.items():
            self.plotter.toggle_spectrum_visibility(filename, var.get())
        self.plotter.redraw_legend_and_canvas()

    def _selected_filenames(self):
        return [filename for filename, var in self.spectra_vars.items() if var.get()]

    def _get_spectrum_by_name(self, filename):
        for spectrum in self.loaded_spectra:
            if spectrum['filename'] == filename:
                return spectrum
        return None

    def _get_df_for_current_view(self, spectrum):
        if self.current_plot_uses_processed and spectrum['processed_dataframe'] is not None:
            return spectrum['processed_dataframe']
        return spectrum['dataframe']

    def _sync_table_selector(self):
        if not hasattr(self, 'table_spectrum_selector'):
            return

        selected = self._selected_filenames() if hasattr(self, 'spectra_vars') else []
        if not selected:
            selected = [spec['filename'] for spec in self.loaded_spectra]

        self.table_spectrum_selector['values'] = selected
        current_value = self.table_spectrum_var.get()
        if selected:
            if current_value not in selected:
                self.table_spectrum_var.set(selected[0])
        else:
            self.table_spectrum_var.set('')

    def _refresh_data_table(self):
        if not hasattr(self, 'data_table'):
            return

        self.table_source_var.set("Vista: datos procesados" if self.current_plot_uses_processed else "Vista: datos crudos")

        for row in self.data_table.get_children():
            self.data_table.delete(row)
        self.table_row_to_index = {}

        filename = self.table_spectrum_var.get()
        if not filename:
            return

        spectrum = self._get_spectrum_by_name(filename)
        if spectrum is None:
            return

        x_col, y_col = self._columnas(spectrum)
        self.data_table.heading("x", text=x_col.etiqueta if x_col else "X")
        self.data_table.heading("y", text=y_col.etiqueta if y_col else "Y")

        df_to_show = self._get_df_for_current_view(spectrum)
        max_rows = 6000

        for idx, (x, y) in enumerate(zip(df_to_show['x'].head(max_rows).tolist(), df_to_show['y'].head(max_rows).tolist())):
            item = self.data_table.insert('', 'end', values=(f"{x:.10g}", f"{y:.10g}"),
                                          tags=('par',) if idx % 2 else ())
            self.table_row_to_index[item] = idx

        if len(df_to_show) > max_rows:
            self.status_var.set(f"Mostrando {max_rows} de {len(df_to_show)} puntos en tabla para mantener fluidez.")

    def _on_table_cell_double_click(self, event):
        row_id = self.data_table.identify_row(event.y)
        column_id = self.data_table.identify_column(event.x)
        if not row_id or column_id not in ('#1', '#2'):
            return

        x, y, width, height = self.data_table.bbox(row_id, column_id)
        value = self.data_table.set(row_id, column_id)

        editor = ttk.Entry(self.data_table)
        editor.insert(0, value)
        editor.select_range(0, tk.END)
        editor.focus_set()
        editor.place(x=x, y=y, width=width, height=height)

        def commit_edit(_event=None):
            new_text = editor.get().strip()
            editor.destroy()
            if not new_text:
                return
            self._commit_table_edit(row_id, column_id, new_text)

        editor.bind('<Return>', commit_edit)
        editor.bind('<FocusOut>', commit_edit)
        editor.bind('<Escape>', lambda _e: editor.destroy())

    def _commit_table_edit(self, row_id, column_id, new_value_text):
        filename = self.table_spectrum_var.get()
        spectrum = self._get_spectrum_by_name(filename)
        if spectrum is None:
            return

        row_index = self.table_row_to_index.get(row_id)
        if row_index is None:
            return

        texto_mostrado = self.data_table.set(row_id, column_id)
        if new_value_text.strip() == texto_mostrado.strip():
            return   # no se ha cambiado nada: no se toca el valor (la tabla muestra 10 cifras)

        try:
            numeric_value = float(new_value_text.replace(',', '.'))
        except ValueError:
            messagebox.showwarning("Valor inválido", "Solo se permiten valores numéricos en la tabla.")
            return
        if not math.isfinite(numeric_value):
            messagebox.showwarning("Valor inválido", "No se admiten valores NaN ni infinitos.")
            return

        if not self.current_plot_uses_processed and spectrum['processed_dataframe'] is not None:
            messagebox.showwarning(
                "Vista de datos crudos",
                "Estás viendo los datos crudos, que no se editan, y este espectro tiene datos procesados. "
                "Aplica o restablece el procesado antes de editar.")
            return

        column_name = 'x' if column_id == '#1' else 'y'
        # Los datos crudos no se tocan nunca: las ediciones van a una copia
        # (la de datos procesados) y quedan registradas para la exportación.
        if spectrum['processed_dataframe'] is None:
            spectrum['processed_dataframe'] = spectrum['dataframe'].copy()
        target_df = spectrum['processed_dataframe']
        if row_index >= len(target_df):
            return

        col_idx = target_df.columns.get_loc(column_name)
        valor_anterior = target_df.iloc[row_index, col_idx]
        target_df.iloc[row_index, col_idx] = numeric_value
        etiqueta_col = self._columnas(spectrum)[0 if column_name == 'x' else 1]
        etiqueta_col = etiqueta_col.etiqueta if etiqueta_col else column_name.upper()
        spectrum.setdefault('ediciones', []).append(
            f"Punto {row_index + 1}, {etiqueta_col}: {valor_anterior!r} -> {numeric_value!r}")

        self.current_plot_uses_processed = True
        self.processing_applied = True
        self.plotter.plot_spectra(self._con_nombres(), use_processed=self.current_plot_uses_processed)
        self._update_full_plot_visibility()
        self._refresh_data_table()
        self.status_var.set(f"Dato actualizado en '{filename}' ({column_name}).")
    
    def _show_processing_options(self, exp_type):
        if hasattr(self, 'current_exp_type') and self.current_exp_type == exp_type and self.options_container.winfo_children():
            self._vaciar_opciones()
            self.current_exp_type = None
            self._marcar_experimento(None)
            self._nombres_cambiados()
            self._update_options_visibility()
            self.status_var.set("Selecciona un tipo de experimento.")
            return

        self._vaciar_opciones()
        self.status_var.set(f"Modo de procesamiento: {exp_type.upper()}")
        self.current_exp_type = exp_type
        self._marcar_experimento(exp_type)
        self._nombres_cambiados()

        if exp_type == 'lumi':
            options_frame = ttk.LabelFrame(self.options_container, text="Luminiscencia", padding=10)
            options_frame.pack(fill="x")
            options_frame.columnconfigure(1, weight=1)

            self.lumi_normalize = tk.BooleanVar(value=False)
            ttk.Checkbutton(options_frame, text="Normalizar al máximo (0 a 1)", variable=self.lumi_normalize,
                            command=self._al_pulsar_opcion).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
            
            smoothing_label = ttk.Label(options_frame, text="Suavizado", style='Seccion.TLabel')
            smoothing_label.grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 5))
            self.smoothing_method = tk.StringVar(value="none")
            ttk.Radiobutton(options_frame, text="Sin Suavizado", variable=self.smoothing_method, value="none", command=self._al_pulsar_opcion).grid(row=2, column=0, sticky="w")
            ttk.Radiobutton(options_frame, text="Promedio Móvil", variable=self.smoothing_method, value="moving_average", command=self._al_pulsar_opcion).grid(row=3, column=0, sticky="w")
            ttk.Radiobutton(options_frame, text="Savitzky-Golay", variable=self.smoothing_method, value="savgol", command=self._al_pulsar_opcion).grid(row=4, column=0, sticky="w")
            
            self.ma_params_frame = ttk.Frame(options_frame, style='TFrame')
            ttk.Label(self.ma_params_frame, text="Ventana:").pack(side="left", padx=(10, 5))
            self.ma_window = tk.IntVar(value=5)
            ttk.Spinbox(self.ma_params_frame, from_=3, to=101, increment=2, textvariable=self.ma_window, width=8).pack(side="left", fill="x", expand=True)
            
            # --- TU SOLUCIÓN PARA SAVITZKY-GOLAY ---
            self.sg_params_frame = ttk.Frame(options_frame, style='TFrame')
            for i in range(4):
                self.sg_params_frame.columnconfigure(i, weight=1)

            ttk.Label(self.sg_params_frame, text="Ventana:").grid(row=0, column=0, padx=(10, 5), sticky="w")
            self.sg_window = tk.IntVar(value=11)
            ttk.Spinbox(self.sg_params_frame, from_=5, to=101, increment=2,
                        textvariable=self.sg_window, width=8).grid(row=0, column=1, sticky="ew", padx=(0,10))

            ttk.Label(self.sg_params_frame, text="Orden Pol.:").grid(row=0, column=2, padx=(15, 5), sticky="w")
            self.sg_order = tk.IntVar(value=2)
            ttk.Spinbox(self.sg_params_frame, from_=1, to=10,
                        textvariable=self.sg_order, width=8).grid(row=0, column=3, sticky="ew", padx=(0,10))
            # --- FIN DE TU SOLUCIÓN ---
            
            self.ma_params_frame.grid(row=3, column=1, sticky="ew", pady=2)
            self.sg_params_frame.grid(row=4, column=1, sticky="ew", pady=2)

        elif exp_type == 'uvvis':
            options_frame = ttk.LabelFrame(self.options_container, text="Corrección de línea base", padding=10)
            options_frame.pack(fill="x")
            options_frame.columnconfigure(0, weight=1)

            self.baseline_method = tk.StringVar(value="none")
            self.uv_params = {}
            fila = 0
            for valor, texto in (
                    ("none", "Sin corrección"),
                    ("primer_valor", "Restar el primer valor"),
                    ("referencia", "Restar el valor de referencia"),
                    ("dos_puntos", "Recta entre dos referencias"),
                    ("anclas", "Puntos de anclaje"),
                    ("min", "Restar el mínimo"),
                    ("airpls", "airPLS automático")):
                ttk.Radiobutton(options_frame, text=texto, variable=self.baseline_method, value=valor,
                                command=self._al_pulsar_opcion).grid(row=fila, column=0, sticky="w")
                fila += 1
                if valor in ('referencia', 'dos_puntos'):
                    marco = ttk.Frame(options_frame)
                    marco.grid(row=fila, column=0, sticky="w", padx=(24, 0), pady=(0, 4))
                    v1, v2 = tk.StringVar(), tk.StringVar()
                    campos = ttk.Frame(marco)
                    campos.pack(anchor="w")
                    ttk.Label(campos, text="x₁" if valor == 'dos_puntos' else "desde").pack(side="left")
                    ttk.Entry(campos, textvariable=v1, width=8).pack(side="left", padx=(4, 10))
                    ttk.Label(campos, text="x₂" if valor == 'dos_puntos' else "hasta").pack(side="left")
                    ttk.Entry(campos, textvariable=v2, width=8).pack(side="left", padx=(4, 0))
                    ayuda = ("Media de los puntos entre las dos; si son iguales, un solo punto."
                             if valor == 'referencia' else
                             "Recta que pasa por el espectro en x₁ y x₂ (elige zonas sin absorción).")
                    ttk.Label(marco, text=ayuda, style='Suave.TLabel', wraplength=self._px(260)).pack(anchor="w", pady=(2, 0))
                    self.uv_params[valor] = (marco, v1, v2)
                    fila += 1
                if valor == 'anclas':
                    self._crear_panel_anclas(options_frame, fila)
                    fila += 1
                if valor == 'airpls':
                    self.airpls_params_frame = ttk.Frame(options_frame)
                    self.airpls_params_frame.grid(row=fila, column=0, sticky="w", padx=(24, 0), pady=(0, 4))
                    ttk.Label(self.airpls_params_frame, text="λ").pack(side="left")
                    self.airpls_lam = tk.DoubleVar(value=1e7)
                    ttk.Entry(self.airpls_params_frame, textvariable=self.airpls_lam, width=9).pack(
                        side="left", padx=(4, 10))
                    ttk.Label(self.airpls_params_frame, text="p").pack(side="left")
                    self.airpls_p = tk.DoubleVar(value=0.01)
                    ttk.Entry(self.airpls_params_frame, textvariable=self.airpls_p, width=7).pack(
                        side="left", padx=(4, 0))
                    fila += 1

        self._vigilar_parametros()
        self._guardar_opciones()
        self._update_options_visibility()

    # ------------------------------------------------------------ Aplicar al pulsar

    def _variables_opciones(self):
        """(variables que eligen el procesado, variables con sus valores) del panel abierto."""
        if self.current_exp_type == 'lumi':
            return ([self.lumi_normalize, self.smoothing_method],
                    [self.ma_window, self.sg_window, self.sg_order])
        if self.current_exp_type == 'uvvis':
            valores = [v for _m, v1, v2 in self.uv_params.values() for v in (v1, v2) if v is not None]
            return [self.baseline_method], valores + [self.anclas_modo, self.airpls_lam, self.airpls_p]
        return [], []

    def _vigilar_parametros(self):
        """Los valores se aplican solos poco después de escribirlos, o al momento con Intro."""
        for v in self._variables_opciones()[1]:
            v.trace_add('write', lambda *_a: self._programar_aplicacion())
        pila = [self.options_container]
        while pila:
            w = pila.pop()
            pila.extend(w.winfo_children())
            if w.winfo_class() in ('TEntry', 'TSpinbox'):
                for tecla in ('<Return>', '<KP_Enter>'):
                    w.bind(tecla, lambda _e: self._on_apply_processing())

    def _leer_opciones(self):
        # getvar y no .get(): un campo a medio escribir no es un número y .get() fallaría.
        elegir, valores = self._variables_opciones()
        return {str(v): self.root.getvar(str(v)) for v in elegir + valores}

    def _guardar_opciones(self):
        """Las opciones actuales pasan a ser las que corresponden a lo que se ve."""
        self._opciones_previas = self._leer_opciones()
        self._apartados = {}

    def _restaurar_opciones(self):
        """Vuelve a las opciones anteriores y al procesado que se quitó mientras faltaban valores."""
        self._restaurando_opciones = True
        try:
            for nombre, valor in self._opciones_previas.items():
                self.root.setvar(nombre, valor)
        finally:
            self._restaurando_opciones = False
        self._update_options_visibility()
        recuperar = [s for s in self.loaded_spectra
                     if s['filename'] in self._apartados and s.get('processed_dataframe') is None]
        for s in recuperar:
            s['processed_dataframe'], s['procesado'] = self._apartados[s['filename']]
        self._apartados = {}
        if recuperar:
            self._redibujar_procesado()

    def _cancelar_pendiente(self):
        """Devuelve True si había una aplicación pendiente."""
        if self._aplicar_pendiente is None:
            return False
        self.root.after_cancel(self._aplicar_pendiente)
        self._aplicar_pendiente = None
        return True

    def _programar_aplicacion(self):
        # Mientras se eligen anclas en la gráfica no se redibuja (se perdería el zoom): al terminar.
        if self._restaurando_opciones or (self.plotter and self.plotter._al_elegir_ancla is not None):
            return
        self._cancelar_pendiente()
        self._aplicar_pendiente = self.root.after(_ESPERA_AL_ESCRIBIR, self._aplicar_escrito)

    def _terminar_pendiente(self, avisar=True):
        """Aplica ya lo que aún no se ha aplicado. False si no se puede; None si no había nada."""
        pendiente = self._cancelar_pendiente()
        if self.plotter and self.plotter._al_elegir_ancla is not None:
            self._apagar_eleccion_anclas()
            pendiente = pendiente or bool(self.anclas_var.get().strip())
        return self._on_apply_processing(avisar=avisar, avisar_fallos=avisar) if pendiente else None

    def _aplicar_escrito(self):
        self._aplicar_pendiente = None
        self._on_apply_processing(avisar=False, avisar_fallos=False)

    def _al_pulsar_opcion(self):
        self._update_options_visibility()
        self._on_apply_processing(avisar=False)

    def _avisar(self, titulo, texto):
        """Aviso sobre lo elegido: en una ventana o, si se está escribiendo, en la barra de estado."""
        if self._avisos_en_estado:
            self.status_var.set(f"{titulo}: {' '.join(texto.split())}")
        else:
            messagebox.showwarning(titulo, texto)

    def _quitar_procesado(self, espectros):
        """Deja en crudo estos espectros (salvo los editados a mano) y redibuja si cambia algo."""
        cambian = [s for s in espectros if s.get('processed_dataframe') is not None and not s.get('ediciones')]
        for s in cambian:
            s['processed_dataframe'] = None
            s['procesado'] = ''
        if cambian:
            self._redibujar_procesado()

    def _redibujar_procesado(self):
        hay = any(s.get('processed_dataframe') is not None for s in self.loaded_spectra)
        self.current_plot_uses_processed = hay
        self.processing_applied = hay
        self.plotter.plot_spectra(self._con_nombres(), use_processed=hay)
        self._update_full_plot_visibility()
        self._refresh_data_table()

    # ------------------------------------------------------------ Puntos de anclaje

    def _crear_panel_anclas(self, padre, fila):
        marco = ttk.Frame(padre)
        marco.grid(row=fila, column=0, sticky="ew", padx=(24, 0), pady=(0, 4))
        self.anclas_var = tk.StringVar()
        self.anclas_var.trace_add('write', lambda *_a: self._refrescar_anclas())
        ttk.Entry(marco, textvariable=self.anclas_var).pack(fill="x")
        ttk.Label(marco, text="Valores de X separados por espacios o «;» (la coma es el decimal). "
                              "Repártelos por todo el espectro, en zonas sin absorción: con la spline, "
                              "anclas muy juntas y otras muy lejos pueden hacer que la base ondule.",
                  style='Suave.TLabel', wraplength=self._px(260)).pack(anchor="w", pady=(2, 4))
        fila_botones = ttk.Frame(marco)
        fila_botones.pack(fill="x")
        self.boton_elegir_anclas = ttk.Button(fila_botones, text="Elegir en la gráfica",
                                              style='Herramienta.TButton', command=self._alternar_elegir_anclas)
        self.boton_elegir_anclas.pack(side="left")
        ttk.Button(fila_botones, text="Borrar", style='Herramienta.TButton',
                   command=lambda: self.anclas_var.set("")).pack(side="left", padx=(4, 0))
        self.anclas_modo = tk.StringVar(value="Rectas")
        ttk.Combobox(fila_botones, textvariable=self.anclas_modo, values=("Rectas", "Spline"),
                     state="readonly", width=8).pack(side="right")
        ttk.Label(fila_botones, text="Unir con").pack(side="right", padx=(0, 4))
        self.uv_params['anclas'] = (marco, self.anclas_var, None)

    @staticmethod
    def _numeros_anclas(texto):
        """[(texto, valor o None)] de la lista escrita."""
        trozos = [p for p in re.split(r'[;\s]+', texto.strip()) if p]
        salida = []
        for p in trozos:
            try:
                v = float(p.replace(',', '.'))
                salida.append((p, v if math.isfinite(v) else None))
            except ValueError:
                salida.append((p, None))
        return salida

    def _anclas_validas(self):
        return sorted({v for _p, v in self._numeros_anclas(self.anclas_var.get()) if v is not None})

    def _refrescar_anclas(self):
        if self.plotter and getattr(self, 'baseline_method', None) is not None \
                and self.current_exp_type == 'uvvis' and self.baseline_method.get() == 'anclas':
            self.plotter.mostrar_anclas(self._anclas_validas())

    def _alternar_elegir_anclas(self):
        if self.plotter._al_elegir_ancla is None:
            self._cancelar_pendiente()   # se aplicará al terminar
            self.view_notebook.select(0)
            self.plotter.elegir_anclas(self._al_elegir_ancla)
            self.boton_elegir_anclas.configure(text="Terminar", style='HerramientaActiva.TButton')
            self.status_var.set("Haz clic en la gráfica para añadir anclas; clic derecho para quitar la más cercana. "
                                "«Terminar» las aplica.")
        else:
            self._apagar_eleccion_anclas()
            self._on_apply_processing(avisar=False)

    def _apagar_eleccion_anclas(self):
        if self.plotter:
            self.plotter.elegir_anclas(None)
        boton = getattr(self, 'boton_elegir_anclas', None)
        if boton is not None and boton.winfo_exists():
            boton.configure(text="Elegir en la gráfica", style='Herramienta.TButton')

    @staticmethod
    def _texto_x(v):
        """X para el campo: exacta (repr) y con coma decimal, como se escribe a mano."""
        texto = repr(float(v))
        texto = texto[:-2] if texto.endswith('.0') else texto
        return texto.replace('.', ',')

    def _al_elegir_ancla(self, accion, x):
        """Clic en la gráfica. Devuelve True si ha añadido un ancla."""
        numeros = self._numeros_anclas(self.anclas_var.get())
        malos = [p for p, v in numeros if v is None]
        if malos:
            # No se reescribe el campo: se perdería lo escrito.
            messagebox.showwarning("Anclas no válidas",
                                   "Corrige primero el texto de las anclas: " + ", ".join(malos))
            return False
        actuales = sorted({v for _p, v in numeros})
        anadida = False
        if accion == 'añadir':
            if x not in actuales:
                actuales.append(x)
                anadida = True
        elif accion == 'deshacer':
            if x in actuales:
                actuales.remove(x)
        elif actuales:
            actuales.remove(min(actuales, key=lambda a: abs(a - x)))
        self.anclas_var.set("; ".join(self._texto_x(a) for a in sorted(actuales)))
        return anadida

    def _leer_anclas(self):
        """Anclas escritas, validadas. None, avisando, si no valen."""
        numeros = self._numeros_anclas(self.anclas_var.get())
        malos = [p for p, v in numeros if v is None]
        if malos:
            self._avisar("Anclas no válidas", "No son números válidos: " + ", ".join(malos))
            return None
        # "700,800" sería 700,8: casi seguro eran dos anclas separadas con coma.
        dudosos = [p for p, _v in numeros if re.fullmatch(r'[+-]?\d+,\d{3}', p)]
        if dudosos:
            self._avisar(
                "¿Anclas separadas con coma?",
                "La coma es el separador decimal: " + ", ".join(f"«{p}»" for p in dudosos)
                + " se leería como un solo número con decimales.\n\n"
                "Separa las anclas con espacios o con «;» (por ejemplo: 700; 800).")
            return None
        valores = sorted({v for _p, v in numeros})
        if len(valores) < 2:
            self._avisar("Faltan anclas",
                                   "Pon al menos dos puntos de anclaje en zonas sin absorción "
                                   "(escríbelos o elígelos en la gráfica).")
            return None
        return valores

    def _leer_x(self, variable):
        """Valor de X escrito en un campo (admite coma decimal). None, avisando, si no vale."""
        texto = variable.get().strip()
        if not texto:
            self._avisar("Faltan referencias",
                                   "Escribe los valores de X de referencia (por ejemplo, 700 y 800).")
            return None
        try:
            valor = float(texto.replace(',', '.'))
        except ValueError:
            valor = None
        if valor is None or not math.isfinite(valor):
            self._avisar("Referencia no válida",
                                   f"«{texto}» no es un número válido. Usa, por ejemplo, 700 o 700,5.")
            return None
        return valor

    def _update_options_visibility(self):
        is_lumi = hasattr(self, 'current_exp_type') and self.current_exp_type == 'lumi'
        is_uvvis = hasattr(self, 'current_exp_type') and self.current_exp_type == 'uvvis'

        if hasattr(self, 'ma_params_frame') and self.ma_params_frame.winfo_exists():
            if is_lumi and self.smoothing_method.get() == 'moving_average': self.ma_params_frame.grid()
            else: self.ma_params_frame.grid_remove()
        
        if hasattr(self, 'sg_params_frame') and self.sg_params_frame.winfo_exists():
            if is_lumi and self.smoothing_method.get() == 'savgol': self.sg_params_frame.grid()
            else: self.sg_params_frame.grid_remove()

        for valor, (marco, _v1, _v2) in getattr(self, 'uv_params', {}).items():
            if marco.winfo_exists():
                if is_uvvis and self.baseline_method.get() == valor:
                    marco.grid()
                else:
                    marco.grid_remove()
        anclas_activas = is_uvvis and getattr(self, 'baseline_method', None) is not None \
            and 'anclas' in getattr(self, 'uv_params', {}) and self.baseline_method.get() == 'anclas'
        if not anclas_activas:
            self._apagar_eleccion_anclas()
            if self.plotter:
                self.plotter.mostrar_anclas([])
        else:
            self._refrescar_anclas()

        if hasattr(self, 'airpls_params_frame') and self.airpls_params_frame.winfo_exists():
            if is_uvvis and self.baseline_method.get() == 'airpls': self.airpls_params_frame.grid()
            else: self.airpls_params_frame.grid_remove()
        
    def _pasos_elegidos(self):
        """Procesado elegido en el panel, o None (avisando) si le falta o le sobra algo."""
        processing_steps = {}
        try:
            if self.current_exp_type == 'lumi':
                processing_steps['normalize'] = self.lumi_normalize.get()
                method = self.smoothing_method.get()
                if method != 'none':
                    processing_steps['method'] = method
                    if method == 'moving_average':
                        processing_steps['params'] = {'window': self.ma_window.get()}
                    elif method == 'savgol':
                        if self.sg_window.get() <= self.sg_order.get():
                            self._avisar("Parámetro Inválido", "En Savitzky-Golay, la 'Ventana' debe ser mayor que el 'Orden Pol.'")
                            return None
                        processing_steps['params'] = {'window': self.sg_window.get(), 'order': self.sg_order.get()}

            elif self.current_exp_type == 'uvvis':
                method = self.baseline_method.get()
                if method != 'none':
                    processing_steps['method'] = method
                    if method == 'anclas':
                        anclas = self._leer_anclas()
                        if anclas is None:
                            return None
                        processing_steps['params'] = {
                            'anclas': anclas, 'modo': 'spline' if self.anclas_modo.get() == "Spline" else 'lineal'}
                    if method in ('referencia', 'dos_puntos'):
                        _marco, v1, v2 = self.uv_params[method]
                        x1, x2 = (self._leer_x(v) for v in (v1, v2))
                        if x1 is None or x2 is None:
                            return None
                        if method == 'dos_puntos' and x1 == x2:
                            self._avisar("Referencias iguales",
                                         "Para la recta hacen falta dos valores de X distintos.")
                            return None
                        processing_steps['params'] = {'x1': x1, 'x2': x2}
                    if method == 'airpls':
                        lam_value = self.airpls_lam.get()
                        p_value = self.airpls_p.get()
                        if not (math.isfinite(lam_value) and lam_value > 0):
                            self._avisar("Parámetro Inválido", "En airPLS, 'Suavidad (λ)' debe ser un número mayor que 0.")
                            return None
                        if not 0 < p_value < 1:
                            self._avisar("Parámetro Inválido", "En airPLS, 'Asimetría (p)' debe estar entre 0 y 1.")
                            return None
                        processing_steps['params'] = {'lam': lam_value, 'p': p_value}
        
        except (ValueError, tk.TclError) as e:
            self._avisar("Error de Parámetro", f"Valor de parámetro inválido: {e}")
            return None
        return processing_steps

    def _on_apply_processing(self, avisar=True, avisar_fallos=True):
        """
        Aplica lo elegido a los espectros marcados. Lo que se ve corresponde
        siempre a las opciones: si faltan valores o no se puede aplicar, esos
        espectros se quedan en crudo.
        avisar: ventanas si falta un valor o no vale (si no, en la barra de estado).
        avisar_fallos: ventana con los espectros que no se han podido procesar.
        Devuelve False si no se ha aplicado (valores no válidos o el usuario no quiere).
        """
        self._cancelar_pendiente()
        self._avisos_en_estado = not avisar
        try:
            if not self.loaded_spectra or self.current_exp_type is None:
                self._avisar("Sin Selección", "Por favor, carga datos y selecciona un tipo de experimento primero.")
                return
            objetivo = [s for s in self.loaded_spectra
                        if s['filename'] in self.spectra_vars and self.spectra_vars[s['filename']].get()]
            if not objetivo:
                self._avisar("Sin Selección", "Ningún espectro está seleccionado para procesar.")
                return
            processing_steps = self._pasos_elegidos()
            if processing_steps is None:
                aviso = self.status_var.get()
                for s in objetivo:
                    if s.get('processed_dataframe') is not None and not s.get('ediciones'):
                        self._apartados.setdefault(s['filename'], (s['processed_dataframe'], s.get('procesado', '')))
                self._quitar_procesado(objetivo)
                self.status_var.set(aviso)
                return False
        finally:
            self._avisos_en_estado = False

        con_ediciones = [s['filename'] for s in objetivo if s.get('ediciones')]
        if con_ediciones and not messagebox.askyesno(
                "Ediciones manuales",
                "Estos espectros tienen valores editados a mano que se perderán al volver a procesar "
                "(el procesado parte siempre de los datos crudos):\n\n" + "\n".join(con_ediciones)
                + "\n\n¿Continuar?", icon='warning'):
            self._restaurar_opciones()
            return False
        self._guardar_opciones()

        if not any(processing_steps.values()):
            for spectrum in objetivo:
                spectrum['ediciones'] = []
            self._quitar_procesado(objetivo)
            self.status_var.set("Sin procesado: se muestran los datos originales de los espectros marcados.")
            return

        from . import data_processor

        self.status_var.set(f"Aplicando procesamiento a {len(objetivo)} espectros...")
        self.root.update_idletasks()

        # Se calcula todo antes de tocar nada: si un espectro falla, los demás
        # se procesan y el que falla se queda sin procesar, avisando.
        resultados, fallos = {}, []
        for spectrum in objetivo:
            try:
                resultados[spectrum['filename']] = data_processor.process_spectrum(spectrum['dataframe'], processing_steps)
            except Exception as e:
                fallos.append(f"{spectrum['filename']}: {e}")
        descripcion = data_processor.describir_procesado(processing_steps)
        for spectrum in objetivo:
            if spectrum['filename'] in resultados:
                spectrum['processed_dataframe'] = resultados[spectrum['filename']]
                spectrum['procesado'] = descripcion
                spectrum['ediciones'] = []

        # Un fallo no deja a la vista el procesado anterior, que ya no es el elegido.
        for spectrum in objetivo:
            if spectrum['filename'] not in resultados and not spectrum.get('ediciones'):
                spectrum['processed_dataframe'] = None
                spectrum['procesado'] = ''
        self._redibujar_procesado()
        if fallos:
            self.status_var.set(f"Procesados {len(resultados)} de {len(objetivo)} espectros; {len(fallos)} sin procesar.")
            if avisar_fallos:
                messagebox.showwarning(
                    "Procesado incompleto",
                    "Estos espectros NO se han procesado y se quedan con los datos crudos "
                    "(o con sus valores editados a mano):\n\n" + "\n".join(fallos[:15])
                    + (f"\n... y {len(fallos) - 15} más" if len(fallos) > 15 else ""))
            else:
                self.status_var.set(f"{len(fallos)} de {len(objetivo)} espectros sin procesar. {fallos[0]}")
        else:
            self.status_var.set("Procesamiento aplicado con éxito.")

    def _on_export(self):
        # Lo recién escrito y las anclas a medio elegir también cuentan.
        if self._terminar_pendiente() is False:
            return False
        if not self.loaded_spectra:
            messagebox.showwarning("Sin Datos", "No hay datos cargados para exportar.")
            return False
        
        spectra_to_export = []
        for spectrum in self.loaded_spectra:
            if self.spectra_vars.get(spectrum['filename']) and self.spectra_vars[spectrum['filename']].get():
                spectra_to_export.append(spectrum)

        if not spectra_to_export:
            messagebox.showwarning("Sin Selección", "No has seleccionado ningún espectro para exportar.")
            return False

        decimal = self._preguntar_decimal_origin()
        if decimal is None:
            self.status_var.set("Exportación cancelada.")
            return False
        formatos = getattr(self, 'exportar_formatos', ('excel', 'origin'))
        solo_origin = formatos == ('origin',)

        from . import data_exporter
        file_path = filedialog.asksaveasfilename(
            title="Guardar como" if len(formatos) == 1 else "Guardar como (nombre base para los archivos)",
            defaultextension=data_exporter.EXTENSION_ORIGIN if solo_origin else ".xlsx",
            filetypes=([("Archivo para Origin", "*" + data_exporter.EXTENSION_ORIGIN)] if solo_origin
                       else [("Archivos Excel", "*.xlsx")]) + [("Todos los archivos", "*.*")],
            initialfile="Resultados_Espectros"
        )

        if not file_path:
            self.status_var.set("Exportación cancelada.")
            return False

        spectra_to_export = self._con_nombres(spectra_to_export)
        con_normalizado = getattr(self, 'exportar_normalizado', False)
        rutas = data_exporter.rutas_de_salida(file_path, formatos)
        rutas_entrada = sorted({s['ruta'] for s in self.loaded_spectra if s.get('ruta')})
        existentes, coinciden = data_exporter.comprobar_salidas(list(rutas.values()), rutas_entrada)
        if coinciden:
            messagebox.showerror(
                "Destino no permitido",
                "Estos archivos de salida coinciden con archivos de medidas cargados y no se van a sobrescribir:\n\n"
                + "\n".join(coinciden) + "\n\nElige otro nombre o carpeta.")
            self.status_var.set("Exportación cancelada.")
            return False
        if existentes and not messagebox.askyesno(
                "Archivos existentes",
                "Ya existen estos archivos:\n\n" + "\n".join(os.path.basename(r) for r in existentes)
                + "\n\n¿Quieres sobrescribirlos?", icon='warning'):
            self.status_var.set("Exportación cancelada.")
            return False

        try:
            if 'excel' in rutas:
                self.status_var.set(f"Exportando {len(spectra_to_export)} espectros a Excel...")
                self.root.update_idletasks()
                data_exporter.export_to_excel(spectra_to_export, rutas['excel'], sobrescribir=bool(existentes),
                                              rutas_entrada=rutas_entrada, con_normalizado=con_normalizado)

            x_compartida = None
            if 'origin' in rutas:
                self.status_var.set("Generando archivo para Origin...")
                self.root.update_idletasks()
                x_compartida = data_exporter.export_to_origin(
                    spectra_to_export, rutas['origin'], decimal=decimal,
                    sobrescribir=bool(existentes), rutas_entrada=rutas_entrada, con_normalizado=con_normalizado)

            self.status_var.set("¡Exportación completada con éxito!")
            sin_normalizar = data_exporter.no_normalizables(spectra_to_export) if con_normalizado else []
            nota = ("\n\nSin columna normalizada (se ha dejado vacía):\n"
                    + "\n".join(f"• {n}: {m}" for n, m in sin_normalizar[:10])) if sin_normalizar else ""
            lineas = []
            if 'excel' in rutas:
                lineas.append(f"• {os.path.basename(rutas['excel'])}")
            explicacion_origin = ""
            if 'origin' in rutas:
                estructura = ("una columna X común y una Y por espectro" if x_compartida else
                              "pares de columnas X Y por espectro (las rejillas X no coinciden; no se ha interpolado)")
                if con_normalizado:
                    estructura += ", cada Y seguida de su normalizada"
                lineas.append(f"• {os.path.basename(rutas['origin'])} ({estructura}; decimal '{decimal}')")
                designacion = "XYY" if con_normalizado else "XY"
                explicacion_origin = (
                    "\n\nEn Origin: las filas 1, 2 y 3 son nombre largo, unidades y comentarios. "
                    "Si Origin no las reconoce solo, indícalo en las opciones de importación ASCII"
                    + ("." if x_compartida else f" y pon la designación de columnas en ({designacion})."))
            messagebox.showinfo(
                "Éxito",
                f"Los {len(spectra_to_export)} espectros seleccionados se han guardado en:\n\n"
                + "\n".join(lineas) + explicacion_origin + nota)

            self.processing_applied = False
            return True

        except Exception as e:
            self.status_var.set("Error durante la exportación.")
            self.show_error(e)
            return False

    def _preguntar_decimal_origin(self):
        """
        Opciones de exportación: separador decimal para Origin (se devuelve;
        None si se cancela), qué archivos guardar (queda en
        self.exportar_formatos) y columna normalizada (queda en
        self.exportar_normalizado).
        """
        ventana = tk.Toplevel(self.root)
        ventana.title("Opciones de exportación")
        ventana.transient(self.root)
        ventana.resizable(False, False)
        eleccion = tk.StringVar(value=getattr(self, 'decimal_origin', ','))
        resultado = {'valor': None}
        marco = ttk.Frame(ventana, padding=15)
        marco.pack(fill="both", expand=True)
        formato = tk.StringVar(value='+'.join(getattr(self, 'exportar_formatos', ('excel', 'origin'))))
        ttk.Label(marco, text="Qué archivos guardar:").pack(anchor="w", pady=(0, 8))
        for texto, valor in (("Excel y Origin", 'excel+origin'), ("Solo Excel (.xlsx)", 'excel'),
                             ("Solo Origin (.dat)", 'origin')):
            ttk.Radiobutton(marco, text=texto, variable=formato, value=valor).pack(anchor="w")
        ttk.Separator(marco, orient="horizontal").pack(fill="x", pady=10)
        ttk.Label(marco, text="Separador decimal en el archivo para Origin:").pack(anchor="w", pady=(0, 8))
        botones_decimal = [
            ttk.Radiobutton(marco, text="Coma (1,5): Windows configurado en español", variable=eleccion, value=','),
            ttk.Radiobutton(marco, text="Punto (1.5): Windows en inglés u Origin configurado con punto",
                            variable=eleccion, value='.')]
        for b in botones_decimal:
            b.pack(anchor="w")

        def segun_formato(*_a):
            estado = '!disabled' if 'origin' in formato.get() else 'disabled'
            for b in botones_decimal:
                b.state([estado])

        formato.trace_add('write', segun_formato)
        segun_formato()
        ttk.Label(marco, text="Origin usa por defecto el separador de la configuración regional de Windows.",
                  style='Suave.TLabel').pack(anchor="w", pady=(8, 10))
        ttk.Separator(marco, orient="horizontal").pack(fill="x", pady=(0, 10))
        con_normalizado = tk.BooleanVar(value=getattr(self, 'exportar_normalizado', False))
        ttk.Checkbutton(marco, text="Añadir una columna normalizada (y / máximo) a cada espectro",
                        variable=con_normalizado).pack(anchor="w")
        ttk.Label(marco, text="Se normalizan los datos exportados: los procesados si los hay; si no, los crudos.",
                  style='Suave.TLabel').pack(anchor="w", pady=(2, 10))
        botones = ttk.Frame(marco)
        botones.pack(fill="x")

        def aceptar():
            resultado['valor'] = eleccion.get()
            self.exportar_normalizado = con_normalizado.get()
            self.exportar_formatos = tuple(formato.get().split('+'))
            ventana.destroy()

        ttk.Button(botones, text="Cancelar", command=ventana.destroy).pack(side="right", padx=4)
        ttk.Button(botones, text="Aceptar", command=aceptar).pack(side="right")
        ventana.bind('<Return>', lambda _e: aceptar())
        ventana.bind('<Escape>', lambda _e: ventana.destroy())
        ventana.grab_set()
        self.root.wait_window(ventana)
        if resultado['valor'] is not None:
            self.decimal_origin = resultado['valor']
        return resultado['valor']

    def show_error(self, *args):
        err = traceback.format_exc()
        messagebox.showerror("Error Inesperado", "Ha ocurrido un error inesperado...\n\n" + str(err))

    def _create_menu(self):
        """
        Menús nativos. En macOS: menú de la aplicación con 'Acerca de', menú
        Ventana y Ayuda del sistema, atajos con ⌘ y ⌘Q que pregunta si hay
        cambios sin exportar. En Windows: los mismos menús con Ctrl.
        """
        mac = sys.platform == 'darwin'
        tecla, mod = ("Cmd", "Command") if mac else ("Ctrl", "Control")
        self.menu_bar = tk.Menu(self.root)
        self.root.config(menu=self.menu_bar)

        if mac:
            app_menu = tk.Menu(self.menu_bar, name='apple', tearoff=0)
            self.menu_bar.add_cascade(menu=app_menu)
            app_menu.add_command(label="Acerca de Spectra Converter", command=self._show_about_dialog)
            app_menu.add_command(label="Buscar actualizaciones…", command=self._buscar_actualizaciones)
            app_menu.add_separator()
            self.root.createcommand('tk::mac::Quit', self._on_closing)
            self.root.createcommand('tk::mac::ShowHelp', self._mostrar_formatos)

        archivo = tk.Menu(self.menu_bar, tearoff=0)
        self.menu_bar.add_cascade(label="Archivo", menu=archivo)
        archivo.add_command(label="Abrir carpeta…", accelerator=f"{tecla}+O", command=self._abrir_carpeta)
        archivo.add_command(label="Exportar…", accelerator=f"{tecla}+E", command=self._on_export)
        archivo.add_separator()
        archivo.add_command(label="Ver avisos de lectura", command=self._mostrar_informe_lectura)
        if not mac:
            archivo.add_separator()
            archivo.add_command(label="Salir", accelerator=f"{tecla}+Q", command=self._on_closing)

        ver = tk.Menu(self.menu_bar, tearoff=0)
        self.menu_bar.add_cascade(label="Ver", menu=ver)
        ver.add_command(label="Gráfico", accelerator=f"{tecla}+1", command=lambda: self._ir_a_pestana(0))
        ver.add_command(label="Tabla de datos", accelerator=f"{tecla}+2", command=lambda: self._ir_a_pestana(1))
        ver.add_separator()
        ver.add_command(label="Ajustar vista", accelerator=f"{tecla}+0",
                        command=lambda: self.plotter and self.plotter.ajustar_vista())
        ver.add_command(label="Mostrar u ocultar leyenda", accelerator=f"{tecla}+L",
                        command=lambda: self.plotter and self.plotter.alternar_leyenda())
        ver.add_command(label="Nombres de las columnas…", command=self._editar_nombres_columnas)
        ver.add_command(label="Títulos de los ejes…", command=lambda: self.plotter and self.plotter.editar_ejes())

        if mac:
            # Tk rellena el menú Ventana (minimizar, zoom...) y añade la búsqueda en Ayuda.
            self.menu_bar.add_cascade(label="Ventana", menu=tk.Menu(self.menu_bar, name='window', tearoff=0))
        ayuda = tk.Menu(self.menu_bar, name='help', tearoff=0)
        self.menu_bar.add_cascade(label="Ayuda", menu=ayuda)
        ayuda.add_command(label="Archivos que se pueden leer", command=self._mostrar_formatos)
        ayuda.add_command(label="Buscar actualizaciones…", command=self._buscar_actualizaciones)
        if not mac:
            ayuda.add_separator()
            ayuda.add_command(label="Acerca de Spectra Converter", command=self._show_about_dialog)

        # Entradas que solo tienen sentido con espectros cargados.
        self._menus_procesado = [(archivo, "Exportar…"), (archivo, "Ver avisos de lectura")] + [
            (ver, e) for e in ("Gráfico", "Tabla de datos", "Ajustar vista", "Mostrar u ocultar leyenda",
                               "Nombres de las columnas…", "Títulos de los ejes…")]

        atajos = {'o': self._abrir_carpeta, 'e': self._on_export, '1': lambda: self._ir_a_pestana(0),
                  '2': lambda: self._ir_a_pestana(1), '0': lambda: self.plotter and self.plotter.ajustar_vista(),
                  'l': lambda: self.plotter and self.plotter.alternar_leyenda()}
        if not mac:
            atajos['q'] = self._on_closing
        for letra, accion in atajos.items():
            def manejador(_e, accion=accion, letra=letra):
                if letra in 'oq' or self._vista_procesado_activa():
                    accion()
                return "break"
            # "Key-" es obligatorio: <Command-1> sería ⌘ + botón 1 del ratón.
            self.root.bind_all(f"<{mod}-Key-{letra}>", manejador)
            if letra.isalpha():
                self.root.bind_all(f"<{mod}-Key-{letra.upper()}>", manejador)
        self._activar_menus_procesado(False)

    def _vista_procesado_activa(self):
        return bool(self.processing_frame.winfo_manager())

    def _activar_menus_procesado(self, activos):
        for menu, etiqueta in getattr(self, '_menus_procesado', []):
            menu.entryconfigure(etiqueta, state="normal" if activos else "disabled")

    def _abrir_carpeta(self):
        if self._vista_procesado_activa():
            self._return_to_load_view()
        else:
            self.on_drop_zone_click(None)

    def _ir_a_pestana(self, indice):
        if self._vista_procesado_activa():
            self.view_notebook.select(indice)

    def _mostrar_formatos(self):
        messagebox.showinfo(
            "Archivos que se pueden leer",
            "Archivos de texto: " + ", ".join(EXTENSIONES_ADMITIDAS) + ".\n\n"
            "• Separador: tabulador, punto y coma, coma o espacios.\n"
            "• Decimal con punto o con coma.\n"
            "• Cabecera con datos del equipo (se guardan como metadatos).\n"
            "• Una columna X y una o varias Y (por ejemplo, un time-drive), "
            "o pares X Y X Y con una X por medida.\n\n"
            "Si algo del archivo no se puede leer con seguridad, el programa no lo adivina: "
            "lo avisa en Archivo › Ver avisos de lectura. Los archivos originales nunca se modifican.")

    def _return_to_load_view(self):
        if self.processing_applied:
            if not messagebox.askokcancel("Confirmar", "Hay cambios sin exportar. ¿Seguro que quieres descartarlos y cargar una nueva carpeta?"):
                return

        self.loaded_spectra.clear()
        self._apagar_eleccion_anclas()
        self.current_exp_type = None
        self._marcar_experimento(None)
        if self.plotter:
            self.plotter.limpiar()
        if hasattr(self, 'scrollable_frame'):
            for widget in self.scrollable_frame.winfo_children():
                widget.destroy()
        if hasattr(self, 'options_container'):
            self._vaciar_opciones()
        
        self.status_var.set("Listo para cargar archivos.")
        self.processing_applied = False
        
        self.show_load_view()
        
        self.root.after(100, lambda: self.on_drop_zone_click(None))

    def _show_about_dialog(self):
        messagebox.showinfo(
            "Acerca de Spectra Converter",
            f"Spectra Converter {self.version}\n\nUna herramienta para facilitar el análisis de espectros.\nCreada con cariño y mucho Python.\n \nDesarrollada por Mario Sánchez como parte de Quicap AI Innovations. La distribución está permitida siempre que esté sujeta al uso académico y no comercial.\n \nPara dudas o sugerencias me puedes encontrar en RRSS en @mariosalises.\n"
        )

    def _on_reset_processing(self):
        """Todos los espectros a los datos originales y las opciones, sin nada elegido."""
        self._cancelar_pendiente()
        if self.current_exp_type == 'uvvis':
            self.baseline_method.set('none')
        elif self.current_exp_type == 'lumi':
            self.lumi_normalize.set(False)
            self.smoothing_method.set('none')
        self._guardar_opciones()
        self._update_options_visibility()
        for spec in self.loaded_spectra:
            spec['processed_dataframe'] = None
            spec['procesado'] = ''
            spec['ediciones'] = []
        
        self.plotter.plot_spectra(self._con_nombres(), use_processed=False)
        self.current_plot_uses_processed = False
        self._update_full_plot_visibility()
        self._refresh_data_table()
        self.status_var.set("Procesamiento restablecido a los datos originales.")
        self.processing_applied = False

    def _buscar_actualizaciones(self):
        self.actualizaciones.comprobar(manual=True)

    def _salir_para_actualizar(self):
        self._on_closing()
        if self.root.winfo_exists():
            # El usuario ha cancelado el cierre: se instalará al cerrar, sin reabrir.
            self.actualizaciones.reiniciar_al_salir = False

    def _cerrar(self):
        self.actualizaciones.antes_de_salir()
        self.root.destroy()

    def _on_closing(self):
        self._terminar_pendiente(avisar=False)
        if not self.processing_applied:
            self._cerrar()
            return

        response = messagebox.askyesnocancel(
            "Salir",
            "Hay cambios sin exportar. ¿Quieres guardarlos antes de salir?",
            icon='warning'
        )

        if response is True:
            if self._on_export():
                self._cerrar()
        elif response is False:
            self._cerrar()