# spectraconverter_v4/src/ui.py

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinterdnd2 import DND_FILES
import math
import os
import sys
import traceback
from .utils import resource_path
from PIL import Image, ImageTk, ImageEnhance

from . import data_parser
from . import data_plotter
from . import data_processor
from . import data_exporter

class MainAppWindow:
    def __init__(self, root):
        self.root = root
        self.root.title("Spectra Converter v4.0")
        self.load_view_size = "800x600"
        self.processing_view_size = "1200x700"
        self.load_view_minsize = (600, 450)
        self.processing_view_minsize = (900, 600)
        self.root.geometry(self.load_view_size)
        self.root.minsize(self.load_view_minsize[0], self.load_view_minsize[1])
        self.root.configure(bg='#E6E6FA')
        
        self._create_menu()
        self.set_window_icon()
        
        style = ttk.Style(self.root)
        style.theme_use('clam')
        style.configure('TFrame', background='#E6E6FA')
        style.configure('TLabel', background='#E6E6FA', font=('Arial', 10))
        style.configure('Status.TLabel', font=('Arial', 9), background='#E6E6FA')
        style.configure('Drop.TLabel', background='#FFFFFF', bordercolor='#8A2BE2', foreground='#A9A9A9')
        style.map('Drop.TLabel', background=[('active', '#F0E8FF')], bordercolor=[('active', '#4B0082')], foreground=[('active', '#4B0082')])
        style.configure('TButton', padding=6, font=('Arial', 10))
        style.configure('Big.TButton', font=('Arial', 12, 'bold'), padding=10)
        style.configure('White.TFrame', background='white')
        style.configure('White.TCheckbutton', background='white')
        
        self.original_watermark_img = self.load_original_image('assets/icono.png')
        self.watermark_photo = None
        self.resize_job = None
        self.loaded_spectra = []
        self.plotter = None
        self.current_exp_type = None
        self.last_clicked_index = None
        self.processing_applied = False
        self.current_plot_uses_processed = False
        self.table_row_to_index = {}

        self.status_var = tk.StringVar(value="Listo para cargar archivos.")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, relief="sunken", padding=5, style='Status.TLabel')
        status_bar.pack(side="bottom", fill="x")
        self.main_container = ttk.Frame(self.root, style='TFrame')
        self.main_container.pack(expand=True, fill="both")
        self.load_frame = ttk.Frame(self.main_container, style='TFrame')
        self.processing_frame = ttk.Frame(self.main_container, style='TFrame')
        self.create_load_widgets()
        self.create_processing_widgets()
        self.show_load_view()

        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)

    def set_window_icon(self):
        icon_path = resource_path('assets/app_icon.ico')
        try:
            if sys.platform == 'win32':
                self.root.iconbitmap(icon_path)
            else:
                # .ico solo vale en Windows; en macOS/Linux se usa el PNG.
                icon_path = resource_path('assets/icono.png')
                self.app_icon = tk.PhotoImage(file=icon_path)
                self.root.iconphoto(True, self.app_icon)
        except tk.TclError:
            print(f"Advertencia: No se pudo encontrar el icono en '{icon_path}'.")

    def load_original_image(self, relative_path):
        try:
            image_path = resource_path(relative_path)
            return Image.open(image_path).convert("RGBA")
        except Exception as e:
            print(f"Advertencia: No se pudo cargar la imagen de marca de agua: {e}")
            return None
    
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

    def show_processing_view(self):
        self.root.geometry(self.processing_view_size)
        self.root.minsize(self.processing_view_minsize[0], self.processing_view_minsize[1])
        self.root.after(10, self.center_window)
        self.load_frame.pack_forget()
        self.processing_frame.pack(expand=True, fill="both")
        self.current_plot_uses_processed = False
        self.plotter.plot_spectra(self.loaded_spectra, use_processed=False)
        self._populate_spectra_list()
        self._sync_table_selector()
        self._refresh_data_table()
        
    def create_load_widgets(self):
        main_frame_content = ttk.Frame(self.load_frame, padding="10", style='TFrame')
        main_frame_content.pack(expand=True, fill="both")
        self.drop_zone = ttk.Label(main_frame_content, text="Arrastra una carpeta aquí\no haz clic para seleccionar", font=("Arial", 14, "italic"), relief="solid", padding="20", anchor="center", borderwidth=2, style='Drop.TLabel', compound=tk.CENTER)
        self.drop_zone.pack(expand=True, fill="both", pady=10)
        self.setup_drop_zone_events()

    def create_processing_widgets(self):
        control_panel = ttk.Frame(self.processing_frame, width=350, style='TFrame', padding=10)
        control_panel.pack(side="left", fill="y", padx=(5,0), pady=5)
        control_panel.pack_propagate(False)
        view_panel = ttk.Frame(self.processing_frame, style='TFrame', padding=10)
        view_panel.pack(side="right", expand=True, fill="both", padx=(0,5), pady=5)

        action_frame = ttk.Frame(control_panel, style='TFrame')
        action_frame.pack(side="bottom", fill="x", pady=(10,0))
        apply_button = ttk.Button(action_frame, text="Aplicar Cambios", command=self._on_apply_processing)
        apply_button.pack(side="left", fill="x", expand=True, padx=2)
        reset_button = ttk.Button(action_frame, text="Restablecer", command=self._on_reset_processing)
        reset_button.pack(side="left", fill="x", expand=True, padx=2)
        export_button = ttk.Button(action_frame, text="Exportar", command=self._on_export)
        export_button.pack(side="right", fill="x", expand=True, padx=2)

        scrollable_content_frame = ttk.Frame(control_panel, style='TFrame')
        scrollable_content_frame.pack(side="top", fill="both", expand=True)

        ttk.Label(scrollable_content_frame, text="1. Elige el tipo de experimento:", font=('Arial', 12, 'bold')).pack(anchor="w", fill="x")
        exp_type_frame = ttk.Frame(scrollable_content_frame, style='TFrame')
        exp_type_frame.pack(fill="x", pady=10)
        uv_vis_button = ttk.Button(exp_type_frame, text="UV-Vis / Absorción", style='Big.TButton', command=lambda: self._show_processing_options('uvvis'))
        uv_vis_button.pack(side="left", fill="x", expand=True, padx=2)
        lumi_button = ttk.Button(exp_type_frame, text="Luminiscencia", style='Big.TButton', command=lambda: self._show_processing_options('lumi'))
        lumi_button.pack(side="right", fill="x", expand=True, padx=2)

        self.options_container = ttk.Frame(scrollable_content_frame, style='TFrame')
        self.options_container.pack(fill="x", pady=10)

        list_frame = ttk.LabelFrame(scrollable_content_frame, text="2. Selecciona espectros", padding=10)
        list_frame.pack(fill="both", expand=True, pady=10)

        self.spectra_list_canvas = tk.Canvas(list_frame, background="#FFFFFF", highlightthickness=0)
        list_scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.spectra_list_canvas.yview)
        self.scrollable_frame = ttk.Frame(self.spectra_list_canvas, style='White.TFrame')
        self.spectra_list_canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.spectra_list_canvas.configure(yscrollcommand=list_scrollbar.set)
        list_scrollbar.pack(side="right", fill="y")
        self.spectra_list_canvas.pack(side="left", fill="both", expand=True)

        self.view_notebook = ttk.Notebook(view_panel)
        self.view_notebook.pack(fill="both", expand=True)

        plot_tab = ttk.Frame(self.view_notebook, style='TFrame')
        table_tab = ttk.Frame(self.view_notebook, style='TFrame')
        self.view_notebook.add(plot_tab, text="Gráfico")
        self.view_notebook.add(table_tab, text="Tabla de Datos")

        table_controls = ttk.Frame(table_tab, style='TFrame')
        table_controls.pack(fill="x", padx=5, pady=(5, 8))
        ttk.Label(table_controls, text="Espectro:").pack(side="left")

        self.table_spectrum_var = tk.StringVar()
        self.table_spectrum_selector = ttk.Combobox(table_controls, textvariable=self.table_spectrum_var, state="readonly", width=36)
        self.table_spectrum_selector.pack(side="left", padx=6)
        self.table_spectrum_selector.bind("<<ComboboxSelected>>", lambda _e: self._refresh_data_table())

        self.table_source_var = tk.StringVar(value="Vista: datos crudos")
        ttk.Label(table_controls, textvariable=self.table_source_var).pack(side="left", padx=8)

        table_grid_frame = ttk.Frame(table_tab, style='TFrame')
        table_grid_frame.pack(fill="both", expand=True, padx=5, pady=(0, 5))

        self.data_table = ttk.Treeview(table_grid_frame, columns=("x", "y"), show="headings", selectmode="browse")
        self.data_table.heading("x", text="X")
        self.data_table.heading("y", text="Y")
        self.data_table.column("x", width=170, anchor="e")
        self.data_table.column("y", width=170, anchor="e")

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

    def setup_drop_zone_events(self):
        self.drop_zone.drop_target_register(DND_FILES)
        self.drop_zone.dnd_bind('<<Drop>>', self.on_drop)
        self.drop_zone.bind('<Button-1>', self.on_drop_zone_click)
        self.drop_zone.bind('<Enter>', self.on_enter_drop_zone)
        self.drop_zone.bind('<Leave>', self.on_leave_drop_zone)
        self.drop_zone.bind('<Configure>', self.on_resize_drop_zone)

    def on_resize_drop_zone(self, event):
        if self.resize_job: self.root.after_cancel(self.resize_job)
        self.resize_job = self.root.after(150, self._perform_resize, event)

    def _perform_resize(self, event):
        if not self.original_watermark_img: return
        widget_width, widget_height = event.width, event.height
        padded_width, padded_height = max(widget_width - 40, 1), max(widget_height - 40, 1)
        if padded_width < 2 or padded_height < 2: return
        img_copy = self.original_watermark_img.copy()
        img_copy.thumbnail((padded_width, padded_height), Image.LANCZOS)
        alpha = img_copy.split()[3]
        alpha = ImageEnhance.Brightness(alpha).enhance(0.15)
        img_copy.putalpha(alpha)
        self.watermark_photo = ImageTk.PhotoImage(img_copy)
        self.drop_zone.configure(image=self.watermark_photo)
        self.drop_zone.image = self.watermark_photo

    def on_enter_drop_zone(self, event):
        self.drop_zone.configure(text="¡Suelta la carpeta aquí!")
        self.drop_zone.state(['active'])
        
    def on_leave_drop_zone(self, event):
        self.drop_zone.configure(text="Arrastra una carpeta aquí\no haz clic para seleccionar")
        self.drop_zone.state(['!active'])
        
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
        caja = tk.Text(ventana, wrap="word", font=("Arial", 11))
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

        x_col, y_col = spectrum.get('x_col'), spectrum.get('y_col')
        self.data_table.heading("x", text=x_col.etiqueta if x_col else "X")
        self.data_table.heading("y", text=y_col.etiqueta if y_col else "Y")

        df_to_show = self._get_df_for_current_view(spectrum)
        max_rows = 6000

        for idx, (x, y) in enumerate(zip(df_to_show['x'].head(max_rows).tolist(), df_to_show['y'].head(max_rows).tolist())):
            item = self.data_table.insert('', 'end', values=(f"{x:.10g}", f"{y:.10g}"))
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
        etiqueta_col = (spectrum.get('x_col') if column_name == 'x' else spectrum.get('y_col'))
        etiqueta_col = etiqueta_col.etiqueta if etiqueta_col else column_name.upper()
        spectrum.setdefault('ediciones', []).append(
            f"Punto {row_index + 1}, {etiqueta_col}: {valor_anterior!r} -> {numeric_value!r}")

        self.current_plot_uses_processed = True
        self.processing_applied = True
        self.plotter.plot_spectra(self.loaded_spectra, use_processed=self.current_plot_uses_processed)
        self._update_full_plot_visibility()
        self._refresh_data_table()
        self.status_var.set(f"Dato actualizado en '{filename}' ({column_name}).")
    
    def _show_processing_options(self, exp_type):
        if hasattr(self, 'current_exp_type') and self.current_exp_type == exp_type and self.options_container.winfo_children():
            for widget in self.options_container.winfo_children(): widget.destroy()
            self.current_exp_type = None
            self.status_var.set("Selecciona un tipo de experimento.")
            return

        for widget in self.options_container.winfo_children(): widget.destroy()
        self.status_var.set(f"Modo de procesamiento: {exp_type.upper()}")
        self.current_exp_type = exp_type

        if exp_type == 'lumi':
            options_frame = ttk.LabelFrame(self.options_container, text="Opciones de Procesamiento de Luminiscencia", padding=10)
            options_frame.pack(fill="x")
            options_frame.columnconfigure(1, weight=1)

            self.lumi_normalize = tk.BooleanVar(value=False)
            ttk.Checkbutton(options_frame, text="Normalizar al máximo (0 a 1)", variable=self.lumi_normalize).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
            
            smoothing_label = ttk.Label(options_frame, text="Método de Suavizado:", font=('Arial', 10, 'bold'))
            smoothing_label.grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 5))
            self.smoothing_method = tk.StringVar(value="none")
            ttk.Radiobutton(options_frame, text="Sin Suavizado", variable=self.smoothing_method, value="none", command=self._update_options_visibility).grid(row=2, column=0, sticky="w")
            ttk.Radiobutton(options_frame, text="Promedio Móvil", variable=self.smoothing_method, value="moving_average", command=self._update_options_visibility).grid(row=3, column=0, sticky="w")
            ttk.Radiobutton(options_frame, text="Savitzky-Golay", variable=self.smoothing_method, value="savgol", command=self._update_options_visibility).grid(row=4, column=0, sticky="w")
            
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
            options_frame = ttk.LabelFrame(self.options_container, text="Opciones de Corrección de Línea Base", padding=10)
            options_frame.pack(fill="x")
            options_frame.columnconfigure(1, weight=1)

            self.baseline_method = tk.StringVar(value="none")
            ttk.Radiobutton(options_frame, text="Sin Corrección", variable=self.baseline_method, value="none", command=self._update_options_visibility).grid(row=1, column=0, sticky="w")
            ttk.Radiobutton(options_frame, text="Restar Mínimo", variable=self.baseline_method, value="min", command=self._update_options_visibility).grid(row=2, column=0, sticky="w")
            ttk.Radiobutton(options_frame, text="airPLS Automático", variable=self.baseline_method, value="airpls", command=self._update_options_visibility).grid(row=3, column=0, sticky="w")
            
            # --- TU SOLUCIÓN PARA AIRPLS ---
            self.airpls_params_frame = ttk.Frame(options_frame, style='TFrame')
            for i in range(4):
                self.airpls_params_frame.columnconfigure(i, weight=1)

            ttk.Label(self.airpls_params_frame, text="Suavidad (λ):").grid(row=0, column=0, padx=(10, 5), sticky="w")
            self.airpls_lam = tk.DoubleVar(value=1e7)
            ttk.Entry(self.airpls_params_frame, textvariable=self.airpls_lam, width=10).grid(row=0, column=1, sticky="ew", padx=(0,10))

            ttk.Label(self.airpls_params_frame, text="Asimetría (p):").grid(row=0, column=2, padx=(15, 5), sticky="w")
            self.airpls_p = tk.DoubleVar(value=0.01)
            ttk.Entry(self.airpls_params_frame, textvariable=self.airpls_p, width=10).grid(row=0, column=3, sticky="ew", padx=(0,10))
            # --- FIN DE TU SOLUCIÓN ---
            
            self.airpls_params_frame.grid(row=3, column=1, sticky="ew", pady=2)

        self._update_options_visibility()

    def _update_options_visibility(self):
        is_lumi = hasattr(self, 'current_exp_type') and self.current_exp_type == 'lumi'
        is_uvvis = hasattr(self, 'current_exp_type') and self.current_exp_type == 'uvvis'

        if hasattr(self, 'ma_params_frame') and self.ma_params_frame.winfo_exists():
            if is_lumi and self.smoothing_method.get() == 'moving_average': self.ma_params_frame.grid()
            else: self.ma_params_frame.grid_remove()
        
        if hasattr(self, 'sg_params_frame') and self.sg_params_frame.winfo_exists():
            if is_lumi and self.smoothing_method.get() == 'savgol': self.sg_params_frame.grid()
            else: self.sg_params_frame.grid_remove()

        if hasattr(self, 'airpls_params_frame') and self.airpls_params_frame.winfo_exists():
            if is_uvvis and self.baseline_method.get() == 'airpls': self.airpls_params_frame.grid()
            else: self.airpls_params_frame.grid_remove()
        
    def _on_apply_processing(self):
        if not self.loaded_spectra or self.current_exp_type is None:
            messagebox.showwarning("Sin Selección", "Por favor, carga datos y selecciona un tipo de experimento primero.")
            return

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
                            messagebox.showwarning("Parámetro Inválido", "En Savitzky-Golay, la 'Ventana' debe ser mayor que el 'Orden Pol.'")
                            return
                        processing_steps['params'] = {'window': self.sg_window.get(), 'order': self.sg_order.get()}

            elif self.current_exp_type == 'uvvis':
                method = self.baseline_method.get()
                if method != 'none':
                    processing_steps['method'] = method
                    if method == 'airpls':
                        lam_value = self.airpls_lam.get()
                        p_value = self.airpls_p.get()
                        if lam_value <= 0:
                            messagebox.showwarning("Parámetro Inválido", "En airPLS, 'Suavidad (λ)' debe ser mayor que 0.")
                            return
                        if not 0 < p_value < 1:
                            messagebox.showwarning("Parámetro Inválido", "En airPLS, 'Asimetría (p)' debe estar entre 0 y 1.")
                            return
                        processing_steps['params'] = {'lam': lam_value, 'p': p_value}
        
        except (ValueError, tk.TclError) as e:
            messagebox.showerror("Error de Parámetro", f"Valor de parámetro inválido: {e}")
            return
        
        if not any(processing_steps.values()):
            self._on_reset_processing()
            self.status_var.set("Ningún procesamiento seleccionado.")
            return

        selected_filenames = {filename for filename, var in self.spectra_vars.items() if var.get()}
        if not selected_filenames:
            messagebox.showinfo("Sin Selección", "Ningún espectro está seleccionado para procesar.")
            return

        from . import data_processor

        objetivo = [s for s in self.loaded_spectra if s['filename'] in selected_filenames]
        con_ediciones = [s['filename'] for s in objetivo if s.get('ediciones')]
        if con_ediciones and not messagebox.askyesno(
                "Ediciones manuales",
                "Estos espectros tienen valores editados a mano que se perderán al volver a procesar "
                "(el procesado parte siempre de los datos crudos):\n\n" + "\n".join(con_ediciones)
                + "\n\n¿Continuar?", icon='warning'):
            return

        self.status_var.set(f"Aplicando procesamiento a {len(objetivo)} espectros...")
        self.root.update_idletasks()

        # Se calcula todo antes de tocar nada: si un espectro falla, los demás
        # se procesan y el que falla se queda como estaba, avisando.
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

        if resultados:
            self.plotter.plot_spectra(self.loaded_spectra, use_processed=True)
            self.current_plot_uses_processed = True
            self._update_full_plot_visibility()
            self._refresh_data_table()
            self.processing_applied = True
        if fallos:
            self.status_var.set(f"Procesados {len(resultados)} de {len(objetivo)} espectros; {len(fallos)} sin procesar.")
            messagebox.showwarning(
                "Procesado incompleto",
                "Estos espectros NO se han procesado y se quedan como estaban:\n\n" + "\n".join(fallos[:15])
                + (f"\n... y {len(fallos) - 15} más" if len(fallos) > 15 else ""))
        else:
            self.status_var.set("Procesamiento aplicado con éxito.")

    def _on_export(self):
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

        file_path = filedialog.asksaveasfilename(
            title="Guardar como (nombre base para los archivos)",
            defaultextension=".xlsx",
            filetypes=[("Archivos Excel", "*.xlsx"), ("Todos los archivos", "*.*")],
            initialfile="Resultados_Espectros"
        )

        if not file_path:
            self.status_var.set("Exportación cancelada.")
            return False

        decimal = self._preguntar_decimal_origin()
        if decimal is None:
            self.status_var.set("Exportación cancelada.")
            return False

        rutas = data_exporter.rutas_de_salida(file_path)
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
            self.status_var.set(f"Exportando {len(spectra_to_export)} espectros a Excel...")
            self.root.update_idletasks()
            data_exporter.export_to_excel(spectra_to_export, rutas['excel'], sobrescribir=bool(existentes),
                                          rutas_entrada=rutas_entrada)

            self.status_var.set("Generando archivo para Origin...")
            self.root.update_idletasks()
            x_compartida = data_exporter.export_to_origin(
                spectra_to_export, rutas['origin'], decimal=decimal,
                sobrescribir=bool(existentes), rutas_entrada=rutas_entrada)

            self.status_var.set("¡Exportación completada con éxito!")
            estructura = ("una columna X común y una Y por espectro" if x_compartida else
                          "pares de columnas X Y por espectro (las rejillas X no coinciden; no se ha interpolado)")
            messagebox.showinfo(
                "Éxito",
                f"Los {len(spectra_to_export)} espectros seleccionados se han guardado en:\n\n"
                f"• {os.path.basename(rutas['excel'])}\n"
                f"• {os.path.basename(rutas['origin'])} ({estructura}; decimal '{decimal}')\n\n"
                "En Origin: las filas 1, 2 y 3 son nombre largo, unidades y comentarios. "
                "Si Origin no las reconoce solo, indícalo en las opciones de importación ASCII"
                + ("." if x_compartida else " y pon la designación de columnas en (XY)."))

            self.processing_applied = False
            return True

        except Exception as e:
            self.status_var.set("Error durante la exportación.")
            self.show_error(e)
            return False

    def _preguntar_decimal_origin(self):
        """Pregunta el separador decimal del archivo para Origin. None si se cancela."""
        ventana = tk.Toplevel(self.root)
        ventana.title("Exportar para Origin")
        ventana.transient(self.root)
        ventana.resizable(False, False)
        eleccion = tk.StringVar(value=getattr(self, 'decimal_origin', ','))
        resultado = {'valor': None}
        marco = ttk.Frame(ventana, padding=15)
        marco.pack(fill="both", expand=True)
        ttk.Label(marco, text="Separador decimal en el archivo para Origin:").pack(anchor="w", pady=(0, 8))
        ttk.Radiobutton(marco, text="Coma (1,5): Windows configurado en español", variable=eleccion, value=',').pack(anchor="w")
        ttk.Radiobutton(marco, text="Punto (1.5): Windows en inglés u Origin configurado con punto", variable=eleccion, value='.').pack(anchor="w")
        ttk.Label(marco, text="Origin usa por defecto el separador de la configuración regional de Windows.",
                  font=('Arial', 9)).pack(anchor="w", pady=(8, 10))
        botones = ttk.Frame(marco)
        botones.pack(fill="x")

        def aceptar():
            resultado['valor'] = eleccion.get()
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
        self.menu_bar = tk.Menu(self.root)
        self.root.config(menu=self.menu_bar)

        file_menu = tk.Menu(self.menu_bar, tearoff=0)
        self.menu_bar.add_cascade(label="Archivo", menu=file_menu)
        file_menu.add_command(label="Cargar Nueva Carpeta", command=self._return_to_load_view)
        file_menu.add_command(label="Ver avisos de lectura", command=self._mostrar_informe_lectura)
        file_menu.add_separator()
        file_menu.add_command(label="Salir", command=self.root.quit)

        help_menu = tk.Menu(self.menu_bar, tearoff=0)
        self.menu_bar.add_cascade(label="Ayuda", menu=help_menu)
        help_menu.add_command(label="Acerca de...", command=self._show_about_dialog)

    def _return_to_load_view(self):
        if self.processing_applied:
            if not messagebox.askokcancel("Confirmar", "Hay cambios sin exportar. ¿Seguro que quieres descartarlos y cargar una nueva carpeta?"):
                return

        self.loaded_spectra.clear()
        if self.plotter:
            self.plotter.ax.clear()
            self.plotter.ax.grid(True, linestyle='--', alpha=0.6)
            self.plotter.canvas.draw()
        if hasattr(self, 'scrollable_frame'):
            for widget in self.scrollable_frame.winfo_children():
                widget.destroy()
        if hasattr(self, 'options_container'):
            for widget in self.options_container.winfo_children():
                widget.destroy()
        
        self.status_var.set("Listo para cargar archivos.")
        self.processing_applied = False
        
        self.show_load_view()
        
        self.root.after(100, lambda: self.on_drop_zone_click(None))

    def _show_about_dialog(self):
        messagebox.showinfo(
            "Acerca de Spectra Converter",
            "Spectra Converter v4.0\n\nUna herramienta para facilitar el análisis de espectros.\nCreada con cariño y mucho Python.\n \nDesarrollada por Mario Sánchez como parte de Quicap AI Innovations. La distribución está permitida siempre que esté sujeta al uso académico y no comercial.\n \nPara dudas o sugerencias me puedes encontrar en RRSS en @mariosalises.\n"
        )

    def _on_reset_processing(self):
        for spec in self.loaded_spectra:
            spec['processed_dataframe'] = None
            spec['procesado'] = ''
            spec['ediciones'] = []
        
        self.plotter.plot_spectra(self.loaded_spectra, use_processed=False)
        self.current_plot_uses_processed = False
        self._update_full_plot_visibility()
        self._refresh_data_table()
        self.status_var.set("Procesamiento restablecido a los datos originales.")
        self.processing_applied = False

    def _on_closing(self):
        if not self.processing_applied:
            self.root.destroy()
            return

        response = messagebox.askyesnocancel(
            "Salir",
            "Hay cambios sin exportar. ¿Quieres guardarlos antes de salir?",
            icon='warning'
        )

        if response is True:
            if self._on_export():
                self.root.destroy()
        elif response is False:
            self.root.destroy()