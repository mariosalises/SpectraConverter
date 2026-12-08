# spectraconverter_v4/src/data_plotter.py
"""
Gráfica de espectros con una barra de herramientas propia.

La barra de matplotlib (NavigationToolbar2Tk) no encaja con el resto de la
interfaz: aquí se crea sin mostrarla y se usan sus funciones (zoom, mover,
guardar) desde botones ttk con el tema de la aplicación.
"""

import os
import re
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import matplotlib
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

from .tema import FUENTES_GRAFICA, escala, estilo_grafica

matplotlib.rcParams['font.family'] = 'sans-serif'
matplotlib.rcParams['font.sans-serif'] = FUENTES_GRAFICA + list(matplotlib.rcParams['font.sans-serif'])
matplotlib.rcParams['axes.unicode_minus'] = True

_ZOOM_RUEDA = 1.2   # factor por cada paso de la rueda


def _etiqueta_comun(columnas, por_defecto):
    """Etiqueta de eje: la de las columnas si todas coinciden; si no, genérica."""
    etiquetas = {c.etiqueta for c in columnas if c is not None}
    return etiquetas.pop() if len(etiquetas) == 1 else por_defecto


def _literal(texto):
    """Nombres de archivo y columna tal cual: 'pico $x^2$' no es una fórmula."""
    return str(texto).replace('$', r'\$')


def _formato(v):
    return f"{v:.6g}"


class SpectraPlotter:
    def __init__(self, parent_frame):
        self.fig = Figure(figsize=(7, 5), dpi=100)
        self.ax = self.fig.add_subplot(111)
        estilo_grafica(self.ax, self.fig)
        self.plotted_lines = {}
        self.mostrar_leyenda = True
        # Títulos de los ejes escritos por el usuario (None = los del archivo).
        self.titulo_x = None
        self.titulo_y = None
        self._titulos_auto = ("X", "Y")
        self._al_elegir_ancla = None    # función a la que se pasa la X pulsada (modo anclas)
        self._ultima_ancla_por_clic = None
        self._anclas = []
        self._lineas_anclas = []

        barra = ttk.Frame(parent_frame)
        barra.pack(side=tk.TOP, fill=tk.X, pady=(0, 6))
        self.canvas = FigureCanvasTkAgg(self.fig, master=parent_frame)
        self.canvas.get_tk_widget().configure(highlightthickness=0, bd=0)
        self.canvas.get_tk_widget().pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        # Barra de matplotlib sin mostrar: solo se usan sus acciones.
        self._nav = NavigationToolbar2Tk(self.canvas, parent_frame, pack_toolbar=False)
        self._nav.set_message = lambda _texto: None

        self._botones = {}
        for clave, texto, accion, ayuda in (
            ('ajustar', "Ajustar", self.ajustar_vista, "Encuadra todos los espectros visibles"),
            ('zoom', "Zoom", lambda: self._modo('zoom'), "Arrastra para ampliar un rectángulo"),
            ('mover', "Mover", lambda: self._modo('mover'), "Arrastra para desplazar la gráfica"),
            ('leyenda', "Leyenda", self.alternar_leyenda, "Muestra u oculta la leyenda"),
        ):
            boton = ttk.Button(barra, text=texto, style='Herramienta.TButton', command=accion,
                               takefocus=False)
            boton.pack(side=tk.LEFT, padx=(0, 4))
            self._botones[clave] = boton
        ttk.Button(barra, text="Ejes…", style='Herramienta.TButton', takefocus=False,
                   command=self.editar_ejes).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(barra, text="Guardar imagen…", style='Herramienta.TButton', takefocus=False,
                   command=self.guardar_imagen).pack(side=tk.LEFT, padx=(8, 0))
        self._marcar('leyenda', True)

        self.vista = tk.StringVar(value="")
        ttk.Label(barra, textvariable=self.vista, style='Paso.TLabel').pack(side=tk.LEFT, padx=(14, 0))
        self.coordenadas = tk.StringVar(value="")
        ttk.Label(barra, textvariable=self.coordenadas, style='Suave.TLabel', width=30,
                  anchor='e').pack(side=tk.RIGHT)
        self.ayuda = ttk.Label(barra, text="Rueda: zoom  ·  doble clic: ajustar  ·  clic en un título: editarlo", style='Suave.TLabel')
        self.ayuda.pack(side=tk.RIGHT, padx=(0, 12))

        self.canvas.mpl_connect('motion_notify_event', self._al_mover_raton)
        self.canvas.mpl_connect('axes_leave_event', self._al_salir_de_ejes)
        self.canvas.mpl_connect('scroll_event', self._al_girar_rueda)
        self.canvas.mpl_connect('button_press_event', self._al_pulsar)
        # Tk 9 en macOS: el trackpad envía <TouchpadScroll>, no la rueda que escucha matplotlib.
        self._ultimo_punto = None
        self._mano_en_titulo = False
        try:
            self.canvas.get_tk_widget().bind('<TouchpadScroll>', self._al_deslizar_trackpad)
        except tk.TclError:
            pass   # Tk 8.6: no existe ese evento; el trackpad llega como rueda

    # ------------------------------------------------------------ Herramientas

    def _marcar(self, clave, activo):
        self._botones[clave].configure(style='HerramientaActiva.TButton' if activo else 'Herramienta.TButton')

    def _modo_actual(self):
        modo = str(self._nav.mode)
        if 'zoom' in modo and 'pan' not in modo:
            return 'zoom'
        if 'pan' in modo:
            return 'mover'
        return None

    def _modo(self, modo):
        """Activa o desactiva zoom/mover (son excluyentes)."""
        if modo == 'zoom':
            self._nav.zoom()
        else:
            self._nav.pan()
        actual = self._modo_actual()
        self._marcar('zoom', actual == 'zoom')
        self._marcar('mover', actual == 'mover')

    def ajustar_vista(self):
        """Encuadra los espectros visibles (no los ocultos ni las anclas)."""
        for linea in self._lineas_anclas:
            linea.set_visible(False)
        self.ax.relim(visible_only=True)
        self.ax.margins(x=0, y=0.05)
        for linea in self._lineas_anclas:
            linea.set_visible(True)
        self.ax.autoscale(enable=True)
        self.ax.autoscale_view()
        self.canvas.draw_idle()

    def alternar_leyenda(self):
        self.mostrar_leyenda = not self.mostrar_leyenda
        self._marcar('leyenda', self.mostrar_leyenda)
        self._leyenda()
        self.canvas.draw_idle()

    def _al_salir_de_ejes(self, _evento):
        self.coordenadas.set("")
        self._ultimo_punto = None

    def guardar_imagen(self):
        ruta = filedialog.asksaveasfilename(
            title="Guardar imagen de la gráfica", defaultextension=".png",
            filetypes=[("PNG", "*.png"), ("PDF", "*.pdf"), ("SVG", "*.svg"), ("TIFF", "*.tiff")])
        if not ruta:
            return
        # El diálogo ya pide confirmación si el archivo existe.
        if os.path.splitext(ruta)[1].lower() not in ('.png', '.pdf', '.svg', '.tif', '.tiff'):
            messagebox.showerror("Guardar imagen", "Usa una de estas extensiones: .png, .pdf, .svg o .tiff.")
            return
        try:
            self.fig.savefig(ruta, dpi=300, bbox_inches='tight')
        except Exception as e:
            messagebox.showerror("Guardar imagen", f"No se pudo guardar la imagen:\n{e}")

    def _zoom_en(self, cx, cy, factor):
        x0, x1 = self.ax.get_xlim()
        y0, y1 = self.ax.get_ylim()
        self.ax.set_xlim(cx - (cx - x0) * factor, cx + (x1 - cx) * factor)
        self.ax.set_ylim(cy - (cy - y0) * factor, cy + (y1 - cy) * factor)
        self.canvas.draw_idle()

    def _al_deslizar_trackpad(self, evento):
        if self._ultimo_punto is None:
            return
        try:
            _dx, dy = (float(v) for v in self.canvas.get_tk_widget().tk.splitlist(
                self.canvas.get_tk_widget().tk.call('tk::PreciseScrollDeltas', evento.delta)))
        except (tk.TclError, ValueError):
            return
        if dy:
            factor = min(max(1.01 ** dy, 0.8), 1.25)
            self._zoom_en(*self._ultimo_punto, factor)

    def _titulo_bajo_raton(self, evento):
        """'x' o 'y' si el ratón está sobre el título de ese eje; si no, None."""
        for eje, etiqueta in (('x', self.ax.xaxis.label), ('y', self.ax.yaxis.label)):
            try:
                if etiqueta.get_visible() and etiqueta.get_text() and etiqueta.contains(evento)[0]:
                    return eje
            except Exception:   # noqa: BLE001 — sin dibujar aún, etc.
                pass
        return None

    def _al_mover_raton(self, evento):
        # Mano sobre los títulos de los ejes: se editan con un clic.
        sobre_titulo = self._titulo_bajo_raton(evento) is not None
        if sobre_titulo != self._mano_en_titulo:
            self._mano_en_titulo = sobre_titulo
            try:
                self.canvas.get_tk_widget().configure(cursor='hand2' if sobre_titulo else '')
            except tk.TclError:
                pass
        dentro = evento.inaxes is self.ax and evento.xdata is not None
        self._ultimo_punto = (evento.xdata, evento.ydata) if dentro else None
        if dentro:
            self.coordenadas.set(f"x = {_formato(evento.xdata)}    y = {_formato(evento.ydata)}")
        else:
            self.coordenadas.set("")

    def _al_girar_rueda(self, evento):
        """Zoom centrado en el ratón."""
        if evento.inaxes is not self.ax or evento.xdata is None:
            return
        factor = 1 / _ZOOM_RUEDA if evento.button == 'up' else _ZOOM_RUEDA
        self._zoom_en(evento.xdata, evento.ydata, factor)

    def _al_pulsar(self, evento):
        eje = self._titulo_bajo_raton(evento) if getattr(evento, 'button', 1) == 1 else None
        if eje is not None:
            self.editar_ejes(foco=eje)
            return
        if evento.inaxes is not self.ax or self._modo_actual() is not None:
            return
        if self._al_elegir_ancla is not None and evento.xdata is not None and evento.dblclick:
            # El primer clic del doble clic ya añadió un ancla: se deshace y se ajusta la vista.
            if evento.button == 1 and self._ultima_ancla_por_clic is not None:
                self._al_elegir_ancla('deshacer', self._ultima_ancla_por_clic)
                self._ultima_ancla_por_clic = None
            self.ajustar_vista()
            return
        if self._al_elegir_ancla is not None and evento.xdata is not None:
            self._ultima_ancla_por_clic = None
            if evento.button == 1:
                x = self._x_medida_mas_cercana(evento.xdata)
                if self._al_elegir_ancla('añadir', x):
                    self._ultima_ancla_por_clic = x
            elif evento.button == 3:
                self._al_elegir_ancla('quitar', evento.xdata)
            return
        if evento.dblclick:
            self.ajustar_vista()

    # ------------------------------------------------------------ Anclas de línea base

    def _x_medida_mas_cercana(self, x):
        """Las anclas se colocan sobre una X medida (como el «snap» de Origin)."""
        candidatas = [float(v) for l in self.plotted_lines.values() if l.get_visible() for v in l.get_xdata()]
        return min(candidatas, key=lambda v: abs(v - x)) if candidatas else float(x)

    def elegir_anclas(self, funcion):
        """Activa (funcion) o desactiva (None) la elección de anclas con el ratón."""
        self._al_elegir_ancla = funcion
        if funcion is not None:
            for modo in ('zoom', 'mover'):
                if self._modo_actual() == modo:
                    self._modo(modo)
            self.ayuda.configure(text="Clic: añadir ancla  ·  clic derecho: quitar la más cercana")
        else:
            self.ayuda.configure(text="Rueda: zoom  ·  doble clic: ajustar  ·  clic en un título: editarlo")

    def mostrar_anclas(self, xs):
        """Dibuja las anclas como líneas verticales discontinuas."""
        from .tema import COLORES
        self._anclas = list(xs)
        for linea in self._lineas_anclas:
            try:
                linea.remove()
            except ValueError:
                pass
        # Sin reencuadrar: con axvline, escribir "7" camino de "700" cambiaría la vista.
        self._lineas_anclas = [
            self.ax.plot([x, x], [0, 1], transform=self.ax.get_xaxis_transform(), scalex=False, scaley=False,
                         color=COLORES['acento'], linestyle='--', linewidth=1, alpha=0.8, zorder=0)[0]
            for x in self._anclas]
        self.canvas.draw_idle()

    # ------------------------------------------------------------ Dibujo

    def plot_spectra(self, spectra_data, use_processed=False):
        """Dibuja los espectros (crudos o procesados)."""
        self.ax.clear()
        self.plotted_lines.clear()
        estilo_grafica(self.ax, self.fig)   # antes de dibujar: fija la serie de colores

        x_label = _etiqueta_comun([s.get('x_col') for s in spectra_data], "X")
        y_label = _etiqueta_comun([s.get('y_col') for s in spectra_data], "Y")
        # Crudo/procesado se indica en la barra, no en el eje: así no acaba en la imagen guardada.
        self.vista.set("Datos procesados" if use_processed else "Datos crudos")

        for spectrum in spectra_data:
            filename = spectrum['filename']
            usa_procesado = use_processed and spectrum['processed_dataframe'] is not None
            df_to_plot = spectrum['processed_dataframe'] if usa_procesado else spectrum['dataframe']
            line, = self.ax.plot(df_to_plot['x'], df_to_plot['y'], label=_literal(filename), linewidth=1.5)
            self.plotted_lines[filename] = line

        self._titulos_auto = (x_label, y_label)
        self._poner_titulos()
        self.ax.margins(x=0, y=0.05)    # el eje X abarca justo el espectro, como en Origin
        self.ax.autoscale_view()
        estilo_grafica(self.ax, self.fig)
        self._leyenda()
        self._lineas_anclas = []
        if self._anclas:
            self.mostrar_anclas(self._anclas)

        try:
            self.fig.tight_layout()
        except Exception as e:
            print(f"Advertencia de Matplotlib: No se pudo aplicar tight_layout. {e}")

        self.canvas.draw()
        self._nav.update()   # la vista nueva pasa a ser la de partida del zoom

    def toggle_spectrum_visibility(self, filename, is_visible):
        """Cambia la visibilidad de una línea sin redibujar."""
        if filename in self.plotted_lines:
            self.plotted_lines[filename].set_visible(is_visible)

    def redraw_legend_and_canvas(self):
        """Redibuja leyenda y lienzo tras varios cambios de visibilidad."""
        self._leyenda()
        self.canvas.draw()

    def _leyenda(self):
        leyenda = self.ax.get_legend()
        visibles = [l for l in self.plotted_lines.values() if l.get_visible()]
        if not visibles or not self.mostrar_leyenda:
            if leyenda:
                leyenda.remove()
            return
        # Con muchos espectros la leyenda tapa la gráfica: se limita y se hace discreta.
        # Leyenda con marco fino, como en Origin.
        leyenda = self.ax.legend(handles=visibles[:15], fontsize=9, frameon=True, fancybox=False,
                                 edgecolor='black', framealpha=1, borderpad=0.5, handlelength=2.2,
                                 title=f"{len(visibles) - 15} más sin mostrar" if len(visibles) > 15 else None,
                                 title_fontsize=8)
        leyenda.get_frame().set_linewidth(0.8)

    # ------------------------------------------------------------ Títulos de los ejes

    def actualizar_titulos(self, spectra_data):
        """Títulos automáticos (los que no ha escrito el usuario) según las columnas, sin redibujar los datos."""
        self._titulos_auto = (_etiqueta_comun([s.get('x_col') for s in spectra_data], "X"),
                              _etiqueta_comun([s.get('y_col') for s in spectra_data], "Y"))
        self._poner_titulos()
        self.canvas.draw_idle()

    def _poner_titulos(self):
        """Títulos del usuario (admiten $...$ para fórmulas) o, si no hay, los del archivo, tal cual."""
        auto_x, auto_y = self._titulos_auto
        self.ax.set_xlabel(self.titulo_x if self.titulo_x is not None else _literal(auto_x))
        self.ax.set_ylabel(self.titulo_y if self.titulo_y is not None else _literal(auto_y))

    @staticmethod
    def titulo_valido(texto):
        """None si matplotlib puede dibujarlo; si no, el motivo (p. ej. un $ sin cerrar)."""
        from matplotlib.mathtext import MathTextParser
        if texto.count('$') - texto.count(r'\$') == 0:
            return None
        partes = re.split(r'(?<!\\)\$', texto)
        if len(partes) % 2 == 0:
            return "hay un «$» sin cerrar"
        parser = MathTextParser('path')
        for formula in partes[1::2]:
            try:
                parser.parse(f"${formula}$")
            except Exception:   # ValueError; RecursionError con fórmulas anidadas sin fin
                return f"la fórmula «${formula}$» no es válida"
        return None

    def cambiar_titulos(self, titulo_x, titulo_y):
        """Texto vacío = volver al título del archivo."""
        self.titulo_x = titulo_x.strip() or None
        self.titulo_y = titulo_y.strip() or None
        self._poner_titulos()
        try:
            self.fig.tight_layout()
        except Exception:
            pass
        self.canvas.draw_idle()

    def editar_ejes(self, foco='x'):
        ventana = tk.Toplevel(self.canvas.get_tk_widget())
        ventana.title("Títulos de los ejes")
        ventana.transient(self.canvas.get_tk_widget().winfo_toplevel())
        ventana.resizable(False, False)
        marco = ttk.Frame(ventana, padding=16)
        marco.pack(fill="both", expand=True)
        auto_x, auto_y = self._titulos_auto
        vx = tk.StringVar(value=self.titulo_x if self.titulo_x is not None else auto_x)
        vy = tk.StringVar(value=self.titulo_y if self.titulo_y is not None else auto_y)
        for fila, (texto, var) in enumerate((("Eje X", vx), ("Eje Y", vy))):
            ttk.Label(marco, text=texto).grid(row=fila, column=0, sticky="w", pady=4, padx=(0, 10))
            entrada = ttk.Entry(marco, textvariable=var, width=42)
            entrada.grid(row=fila, column=1, sticky="ew", pady=4)
            if fila == (1 if foco == 'y' else 0):
                entrada.focus_set()
                entrada.select_range(0, tk.END)
        ttk.Label(marco, text="Para subíndices y superíndices usa $...$, por ejemplo: "
                              "ε (M$^{-1}$ cm$^{-1}$) o λ$_{exc}$ (nm). "
                              "Déjalo vacío para volver al nombre del archivo.",
                  style='Suave.TLabel', wraplength=int(380 * escala(ventana))).grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 12))
        botones = ttk.Frame(marco)
        botones.grid(row=3, column=0, columnspan=2, sticky="e")

        def aceptar(_e=None):
            # Sin cambios respecto al automático: se sigue el nombre del archivo.
            x = '' if vx.get() == auto_x else vx.get()
            y = '' if vy.get() == auto_y else vy.get()
            for nombre, valor in (("X", x), ("Y", y)):
                motivo = self.titulo_valido(valor)
                if motivo:
                    messagebox.showwarning("Título no válido", f"Título del eje {nombre}: {motivo}.", parent=ventana)
                    return
            self.cambiar_titulos(x, y)
            ventana.destroy()

        def restaurar():
            vx.set(auto_x)
            vy.set(auto_y)

        ttk.Button(botones, text="Restaurar", command=restaurar).pack(side="left", padx=(0, 12))
        ttk.Button(botones, text="Cancelar", command=ventana.destroy).pack(side="left", padx=(0, 4))
        ttk.Button(botones, text="Aceptar", style='Acento.TButton', command=aceptar).pack(side="left")
        def intro(evento):
            # Con el foco en un botón, Intro pulsa ese botón (Cancelar no debe aceptar).
            if isinstance(evento.widget, ttk.Button):
                evento.widget.invoke()
            else:
                aceptar()

        ventana.bind('<Return>', intro)
        ventana.bind('<Escape>', lambda _e: ventana.destroy())
        ventana.grab_set()
        return ventana

    def limpiar(self):
        self.vista.set("")
        self.titulo_x = self.titulo_y = None
        self.ax.clear()
        self.plotted_lines.clear()
        self._anclas, self._lineas_anclas = [], []
        estilo_grafica(self.ax, self.fig)
        self.canvas.draw()
