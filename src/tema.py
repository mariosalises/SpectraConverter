# spectraconverter_v4/src/tema.py
"""
Tema visual de la aplicación: colores, tipografía y estilos ttk.

Se usa el tema 'clam' en todas las plataformas para que la app se vea igual
en Windows y en macOS, y la tipografía del sistema (Segoe UI en Windows,
San Francisco en macOS) para que no parezca una ventana de otra época.
"""

import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

# Lavanda y violetas: colores corporativos del grupo (los de la versión anterior).
COLORES = {
    'fondo': '#E6E6FA',          # lavanda corporativo
    'superficie': '#FFFFFF',
    'borde': '#D3CCEE',
    'texto': '#1E1B2E',
    'texto_suave': '#6A6585',
    'acento': '#8A2BE2',         # violeta corporativo
    'acento_oscuro': '#4B0082',  # índigo corporativo
    'acento_claro': '#F0E8FF',
    'hover': '#F7F3FF',
    'rejilla': '#ECE7F8',
    'fila_par': '#FAF8FF',
    'borde_zona': '#B9AEE0',
    'aviso': '#B45309',
    'error': '#B91C1C',
}


def _familia_sistema():
    try:
        return tkfont.nametofont('TkDefaultFont').actual('family')
    except tk.TclError:
        return 'Helvetica'


def escala(root):
    """
    Cuántos píxeles de pantalla hay por píxel de diseño. Los tamaños fijos de
    la interfaz (ventanas, paneles) están pensados para una pantalla al 100 %.
    - macOS: 1 (Tk ya trabaja en puntos y el Retina lo resuelve el sistema).
    - Windows: ppp / 96, es decir 1,25 al 125 %, 1,5 al 150 %…
    """
    if sys.platform != 'win32':
        return 1.0
    try:
        return max(1.0, root.winfo_fpixels('1i') / 96.0)
    except tk.TclError:
        return 1.0


def fuentes(root):
    """Tamaños relativos a la fuente por defecto del sistema."""
    base = tkfont.nametofont('TkDefaultFont', root=root)
    tam = abs(base.actual('size')) or 10
    familia = base.actual('family')
    return {
        'normal': (familia, tam),
        'pequena': (familia, max(tam - 1, 8)),
        'negrita': (familia, tam, 'bold'),
        'seccion': (familia, tam + 1, 'bold'),
        'titulo': (familia, tam + 6, 'bold'),
        'subtitulo': (familia, tam + 1),
    }


def aplicar(root):
    """Configura los estilos ttk. Devuelve el diccionario de fuentes."""
    c = COLORES
    f = fuentes(root)
    root.configure(bg=c['fondo'])
    root.option_add('*Menu.tearOff', 0)

    st = ttk.Style(root)
    st.theme_use('clam')

    st.configure('.', background=c['fondo'], foreground=c['texto'], font=f['normal'],
                 bordercolor=c['borde'], lightcolor=c['fondo'], darkcolor=c['fondo'],
                 troughcolor=c['fondo'], focuscolor=c['acento'], selectbackground=c['acento'],
                 selectforeground='white')
    # Por defecto los controles van sobre tarjetas blancas; 'Fondo.*' es el gris de la ventana.
    st.configure('TFrame', background=c['superficie'])
    st.configure('Fondo.TFrame', background=c['fondo'])
    st.configure('Tarjeta.TFrame', background=c['superficie'], relief='solid', borderwidth=1,
                 bordercolor=c['borde'])
    st.configure('White.TFrame', background=c['superficie'])

    st.configure('TLabel', background=c['superficie'], foreground=c['texto'])
    st.configure('Fondo.TLabel', background=c['fondo'])
    st.configure('Suave.TLabel', foreground=c['texto_suave'], font=f['pequena'])
    st.configure('FondoSuave.TLabel', background=c['fondo'], foreground=c['texto_suave'],
                 font=f['pequena'])
    st.configure('Seccion.TLabel', font=f['seccion'])
    st.configure('Paso.TLabel', foreground=c['acento'], font=f['negrita'])
    st.configure('Titulo.TLabel', background=c['fondo'], font=f['titulo'])
    st.configure('Subtitulo.TLabel', background=c['fondo'], foreground=c['texto_suave'],
                 font=f['subtitulo'])
    st.configure('Status.TLabel', background=c['superficie'], foreground=c['texto_suave'],
                 font=f['pequena'], padding=(12, 6))

    # Botones
    st.configure('TButton', background=c['superficie'], foreground=c['texto'], padding=(12, 7),
                 relief='flat', borderwidth=1, bordercolor=c['borde'], focusthickness=0)
    st.map('TButton',
           background=[('pressed', c['acento_claro']), ('active', c['hover'])],
           bordercolor=[('active', c['acento']), ('focus', c['acento'])])
    st.configure('Acento.TButton', background=c['acento'], foreground='white',
                 bordercolor=c['acento'], font=f['negrita'])
    st.map('Acento.TButton',
           background=[('pressed', c['acento_oscuro']), ('active', c['acento_oscuro'])],
           foreground=[('disabled', '#CFC6EA')])
    # Barra de la gráfica: botones planos y pequeños; el activo, en violeta claro.
    st.configure('Herramienta.TButton', padding=(10, 4), font=f['pequena'], background=c['superficie'],
                 bordercolor=c['borde'])
    st.configure('HerramientaActiva.TButton', padding=(10, 4), font=f['pequena'],
                 background=c['acento_claro'], foreground=c['acento_oscuro'], bordercolor=c['acento'])
    st.map('HerramientaActiva.TButton', background=[('active', c['acento_claro'])])
    st.configure('Big.TButton', padding=(10, 10), font=f['negrita'])
    st.configure('Elegido.TButton', padding=(10, 10), font=f['negrita'], background=c['acento_claro'],
                 foreground=c['acento_oscuro'], bordercolor=c['acento'])
    st.map('Elegido.TButton', background=[('active', c['acento_claro'])])

    # Casillas y opciones
    for nombre, fondo in (('TCheckbutton', c['superficie']), ('White.TCheckbutton', c['superficie']),
                          ('TRadiobutton', c['superficie'])):
        st.configure(nombre, background=fondo, indicatorbackground=c['superficie'],
                     indicatorforeground=c['acento'], indicatormargin=(0, 0, 6, 0))
        st.map(nombre, background=[('active', fondo)],
               indicatorbackground=[('selected', c['acento']), ('pressed', c['acento_claro'])],
               indicatorforeground=[('selected', 'white')])

    st.configure('TLabelframe', background=c['superficie'], bordercolor=c['borde'], relief='solid',
                 borderwidth=1, padding=10)
    st.configure('TSeparator', background=c['borde'])
    st.configure('TLabelframe.Label', background=c['superficie'], foreground=c['texto'],
                 font=f['seccion'])

    st.configure('TEntry', fieldbackground=c['superficie'], bordercolor=c['borde'], padding=5)
    st.map('TEntry', bordercolor=[('focus', c['acento'])])
    st.configure('TSpinbox', fieldbackground=c['superficie'], bordercolor=c['borde'], padding=4,
                 arrowsize=12)
    st.configure('TCombobox', fieldbackground=c['superficie'], background=c['superficie'],
                 bordercolor=c['borde'], padding=5, arrowsize=12)
    st.map('TCombobox', fieldbackground=[('readonly', c['superficie'])],
           selectbackground=[('readonly', c['superficie'])],
           selectforeground=[('readonly', c['texto'])])

    st.configure('TNotebook', background=c['fondo'], borderwidth=0, tabmargins=(0, 0, 0, 0))
    st.configure('TNotebook.Tab', background=c['fondo'], foreground=c['texto_suave'],
                 padding=(16, 7), borderwidth=0, font=f['negrita'])
    st.map('TNotebook.Tab',
           background=[('selected', c['superficie'])],
           foreground=[('selected', c['acento'])],
           expand=[('selected', (0, 0, 0, 0))])

    st.configure('Treeview', background=c['superficie'], fieldbackground=c['superficie'],
                 bordercolor=c['borde'], rowheight=int(tkfont.Font(root=root, font=f['normal']).metrics('linespace') * 1.6))
    st.configure('Treeview.Heading', background=c['fondo'], foreground=c['texto_suave'],
                 font=f['negrita'], relief='flat', padding=(8, 6))
    st.map('Treeview', background=[('selected', c['acento_claro'])],
           foreground=[('selected', c['texto'])])
    st.map('Treeview.Heading', background=[('active', c['acento_claro'])])

    st.configure('Vertical.TScrollbar', background=c['fondo'], troughcolor=c['superficie'],
                 bordercolor=c['superficie'], arrowcolor=c['texto_suave'], relief='flat')
    st.configure('Horizontal.TScrollbar', background=c['fondo'], troughcolor=c['superficie'],
                 bordercolor=c['superficie'], arrowcolor=c['texto_suave'], relief='flat')
    return f


# Serie de colores clásica de Origin (negro, rojo, azul, magenta, oliva, marino...).
COLORES_SERIES = ['#000000', '#FF0000', '#0000FF', '#FF00FF', '#808000', '#000080',
                  '#8000FF', '#800080', '#800000', '#008080', '#0080FF', '#FF8000',
                  '#808080', '#008000', '#00C0C0']

# Arial como en Origin; si no está, la sans-serif más parecida.
FUENTES_GRAFICA = ['Arial', 'Helvetica', 'Liberation Sans', 'DejaVu Sans']


def estilo_grafica(ax, fig):
    """
    Acabado de publicación, como el de Origin: marco negro cerrado, marcas
    hacia fuera solo abajo y a la izquierda (con marcas menores), sin
    rejilla, texto negro en Arial. Es también el aspecto de «Guardar imagen».
    """
    from matplotlib.ticker import AutoMinorLocator

    fig.set_facecolor('white')
    ax.set_facecolor('white')
    ax.grid(False)
    for lado in ('top', 'right', 'left', 'bottom'):
        ax.spines[lado].set_visible(True)
        ax.spines[lado].set_color('black')
        ax.spines[lado].set_linewidth(1.0)
    ax.tick_params(which='both', direction='out', colors='black', width=1.0,
                   top=False, right=False, labelsize=10)
    ax.tick_params(which='major', length=5)
    ax.tick_params(which='minor', length=3)
    ax.xaxis.set_minor_locator(AutoMinorLocator(2))
    ax.yaxis.set_minor_locator(AutoMinorLocator(2))
    for texto in (ax.xaxis.label, ax.yaxis.label):
        texto.set_color('black')
        texto.set_fontsize(11)
    ax.set_prop_cycle(color=COLORES_SERIES)
