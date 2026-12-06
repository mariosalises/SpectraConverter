# spectraconverter_v4/src/data_plotter.py

import tkinter as tk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

from .tema import estilo_grafica

def _etiqueta_comun(columnas, por_defecto):
    """Etiqueta de eje: la de las columnas si todas coinciden; si no, genérica."""
    etiquetas = {c.etiqueta for c in columnas if c is not None}
    return etiquetas.pop() if len(etiquetas) == 1 else por_defecto


class SpectraPlotter:
    def __init__(self, parent_frame):
        self.fig = Figure(figsize=(7, 5), dpi=100)
        self.ax = self.fig.add_subplot(111)
        estilo_grafica(self.ax, self.fig)
        
        self.canvas = FigureCanvasTkAgg(self.fig, master=parent_frame)
        
        # Empaquetamos el widget del lienzo para que llene el frame contenedor
        self.canvas.get_tk_widget().pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        self.toolbar = NavigationToolbar2Tk(self.canvas, parent_frame)
        self.toolbar.configure(background='white')
        for hijo in self.toolbar.winfo_children():
            try:
                hijo.configure(background='white')
            except tk.TclError:
                pass
        self.toolbar.update()
        
        self.plotted_lines = {}

    def plot_spectra(self, spectra_data, use_processed=False):
        """
        Dibuja los espectros. Esta es la función que se encarga del renderizado final.
        """
        self.ax.clear()
        self.plotted_lines.clear()

        x_label = _etiqueta_comun([s.get('x_col') for s in spectra_data], "X")
        y_label = _etiqueta_comun([s.get('y_col') for s in spectra_data], "Y")
        y_label += " (procesado)" if use_processed else " (crudo)"

        for spectrum in spectra_data:
            filename = spectrum['filename']
            df_to_plot = spectrum['processed_dataframe'] if use_processed and spectrum['processed_dataframe'] is not None else spectrum['dataframe']
            line, = self.ax.plot(df_to_plot['x'], df_to_plot['y'], label=filename, linewidth=1.4)
            self.plotted_lines[filename] = line
        
        self.ax.set_xlabel(x_label)
        self.ax.set_ylabel(y_label)
        estilo_grafica(self.ax, self.fig)
        self._leyenda()
        
        # Llamamos a tight_layout() justo ANTES de dibujar
        try:
            self.fig.tight_layout()
        except Exception as e:
            print(f"Advertencia de Matplotlib: No se pudo aplicar tight_layout. {e}")

        self.canvas.draw()

    def toggle_spectrum_visibility(self, filename, is_visible):
        """
        Cambia la visibilidad de una línea de forma eficiente, SIN redibujar el gráfico.
        """
        if filename in self.plotted_lines:
            line = self.plotted_lines[filename]
            line.set_visible(is_visible)

    def redraw_legend_and_canvas(self):
        """
        Redibuja la leyenda y el canvas. Se debe llamar UNA VEZ después de
        todos los cambios de visibilidad.
        """
        # La forma más segura de actualizar la leyenda es recrearla
        self._leyenda()
        self.canvas.draw()

    def _leyenda(self):
        visibles = [l for l in self.plotted_lines.values() if l.get_visible()]
        if not visibles:
            leyenda = self.ax.get_legend()
            if leyenda:
                leyenda.remove()
            return
        # Con muchos espectros la leyenda tapa la gráfica: se limita y se hace discreta.
        self.ax.legend(handles=visibles[:15], fontsize=8, frameon=False,
                       title=f"{len(visibles) - 15} más sin mostrar" if len(visibles) > 15 else None,
                       title_fontsize=8)

    def limpiar(self):
        self.ax.clear()
        self.plotted_lines.clear()
        estilo_grafica(self.ax, self.fig)
        self.canvas.draw()