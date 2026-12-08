# spectraconverter_v4/src/nombres_columnas.py
"""
Nombres de las columnas X e Y que se muestran y se exportan (tabla,
gráfica, Excel y Origin).

Prioridad: lo que escribe el usuario > el nombre del tipo de experimento
elegido (UV-Vis o luminiscencia) > el nombre que trae el archivo. El nombre
original del archivo no se pierde: se guarda en la hoja de lectura del Excel.
"""

import tkinter as tk
from tkinter import messagebox, ttk

from .data_parser import Columna

POR_EXPERIMENTO = {
    'uvvis': (Columna('Wavelength', 'nm'), Columna('Absorbance', 'a.u.')),
    'lumi': (Columna('Wavelength', 'nm'), Columna('Intensity', 'a.u.')),
}


def efectivas(spec, experimento=None, usuario=None):
    """(Columna X, Columna Y) que se usan para este espectro."""
    usuario = usuario or {}
    defecto = POR_EXPERIMENTO.get(experimento, (None, None))
    x = usuario.get('x') or defecto[0] or spec.get('x_col')
    y = usuario.get('y') or defecto[1] or spec.get('y_col')
    return x, y


def aplicar(espectros, experimento=None, usuario=None):
    """
    Copias de los espectros con x_col/y_col cambiados por los efectivos y los
    del archivo en x_col_archivo/y_col_archivo. Los datos no se copian.
    """
    salida = []
    for s in espectros:
        x, y = efectivas(s, experimento, usuario)
        salida.append(dict(s, x_col=x, y_col=y,
                           x_col_archivo=s.get('x_col_archivo', s.get('x_col')),
                           y_col_archivo=s.get('y_col_archivo', s.get('y_col'))))
    return salida


def texto_valido(texto):
    """Motivo por el que no vale (texto) o None. Sin tabuladores ni saltos: romperían el archivo de Origin."""
    if any(c in texto for c in '\t\r\n'):
        return "no puede tener tabuladores ni saltos de línea"
    if len(texto) > 200:
        return "es demasiado largo (máximo 200 caracteres)"
    return None


def dialogo(padre, actuales, por_defecto, al_aceptar, escala=1.0):
    """
    Ventana para escribir nombre y unidad de X e Y.
    actuales / por_defecto: (Columna X, Columna Y). al_aceptar({'x': Columna|None, 'y': ...}):
    None en un eje = volver al nombre por defecto.
    """
    ventana = tk.Toplevel(padre)
    ventana.title("Nombres de las columnas")
    ventana.transient(padre.winfo_toplevel())
    ventana.resizable(False, False)
    marco = ttk.Frame(ventana, padding=16)
    marco.pack(fill="both", expand=True)
    ttk.Label(marco, text="Nombre").grid(row=0, column=1, sticky="w")
    ttk.Label(marco, text="Unidad").grid(row=0, column=2, sticky="w", padx=(8, 0))
    variables = {}
    primera = None
    for fila, (eje, col) in enumerate((('x', actuales[0]), ('y', actuales[1])), start=1):
        ttk.Label(marco, text=f"Columna {eje.upper()}").grid(row=fila, column=0, sticky="w", pady=4, padx=(0, 10))
        nombre = tk.StringVar(value=col.nombre if col else eje.upper())
        unidad = tk.StringVar(value=col.unidad if col else '')
        e = ttk.Entry(marco, textvariable=nombre, width=28)
        e.grid(row=fila, column=1, sticky="ew", pady=4)
        ttk.Entry(marco, textvariable=unidad, width=12).grid(row=fila, column=2, sticky="ew", pady=4, padx=(8, 0))
        variables[eje] = (nombre, unidad)
        primera = primera or e
    primera.focus_set()
    primera.select_range(0, tk.END)
    ttk.Label(marco, text="Se usan en la tabla, la gráfica y al exportar a Excel y Origin. "
                          "La unidad va sin paréntesis: nm, a.u., s…",
              style='Suave.TLabel', wraplength=int(380 * escala)).grid(
        row=3, column=0, columnspan=3, sticky="w", pady=(6, 12))
    botones = ttk.Frame(marco)
    botones.grid(row=4, column=0, columnspan=3, sticky="e")

    def aceptar(_e=None):
        nuevos = {}
        for i, eje in enumerate(('x', 'y')):
            nombre, unidad = (v.get().strip() for v in variables[eje])
            for que, texto in (("El nombre", nombre), ("La unidad", unidad)):
                motivo = texto_valido(texto)
                if motivo:
                    messagebox.showwarning("Nombre no válido", f"{que} de la columna {eje.upper()} {motivo}.",
                                           parent=ventana)
                    return
            col = Columna(nombre, unidad)
            defecto = por_defecto[i]
            igual = defecto is not None and (col.nombre, col.unidad) == (defecto.nombre, defecto.unidad)
            nuevos[eje] = None if (not nombre or igual) else col
        ventana.destroy()
        al_aceptar(nuevos)

    def restaurar():
        for i, eje in enumerate(('x', 'y')):
            defecto = por_defecto[i]
            variables[eje][0].set(defecto.nombre if defecto else eje.upper())
            variables[eje][1].set(defecto.unidad if defecto else '')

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
