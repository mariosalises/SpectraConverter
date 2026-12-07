"""
Verificador: títulos de los ejes editables (botón «Ejes…», menú Ver › Títulos de los ejes…).
"""
import io
import shutil
import warnings

import pytest

from conftest import fixture
from test_ui_humo import app, copiar  # noqa: F401  (fixture)

tk = pytest.importorskip('tkinter')
from tkinter import ttk  # noqa: E402

from src.data_plotter import SpectraPlotter  # noqa: E402

RAROS = ['   ', r'\$', r'precio \$5', r'$\alpha$', 'ñ λ ε 漢字 😀', 'x' * 2000, 'a\nb', '$a$\n$b$',
         r'$\alpha$ \ b', r'$a\$b$', r'a\$b$c$', r'$\frac{a}{b}$', r'$\sqrt[3]{x}$', r'$\mathrm{ñ}$', '$漢$',
         r'$\text{a}$', '$a$$b$', '\\', '$&$', '$~$', r'$\mathcal{x}$', r'$\hat{}$', '$^{}$', '\x00', '\t$x$\t',
         'ε (M$^{-1}$ cm$^{-1}$)', 'λ$_{exc}$ (nm)']
MALOS = ['$$', '$x^$', r'$\notacommand$', '$ $', '$x$ y $', '$x_$', '$}{$', r'$\left($', '$%$', '$#$']


def _hijos(w, cls):
    out = []
    for c in w.winfo_children():
        if isinstance(c, cls):
            out.append(c)
        out += _hijos(c, cls)
    return out


def _boton(v, texto):
    return next(b for b in _hijos(v, ttk.Button) if b.cget('text') == texto)


def _ejes(p):
    return p.ax.get_xlabel(), p.ax.get_ylabel()


@pytest.mark.parametrize('texto', RAROS)
def test_lo_que_acepta_titulo_valido_se_dibuja_y_se_guarda(texto):
    from matplotlib.figure import Figure
    assert SpectraPlotter.titulo_valido(texto) is None
    fig = Figure()
    ax = fig.add_subplot()
    ax.plot([1, 2], [3, 4])
    ax.set_xlabel(texto.strip())
    ax.set_ylabel(texto.strip())
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        fig.tight_layout()
        for fmt in ('png', 'pdf', 'svg'):
            fig.savefig(io.BytesIO(), format=fmt, dpi=40, bbox_inches='tight')


@pytest.mark.parametrize('texto', MALOS)
def test_formulas_rotas_se_rechazan(texto):
    assert SpectraPlotter.titulo_valido(texto)


def test_titulo_valido_no_lanza_con_formulas_muy_anidadas():
    # Con ~40 niveles el parser de mathtext lanza RecursionError (no ValueError):
    # titulo_valido debe devolver un motivo, no reventar dentro de «Aceptar».
    texto = '$' + 'x^{' * 60 + 'y' + '}' * 60 + '$'
    assert SpectraPlotter.titulo_valido(texto)


def test_dialogo_acepta_cancela_y_restaura(app, tmp_path, monkeypatch):
    import src.data_plotter as dp
    avisos = []
    monkeypatch.setattr(dp.messagebox, 'showwarning', lambda *a, **k: avisos.append(a))
    app.process_folder(str(copiar(tmp_path, 'td_fila_de_tiempos.txt')))
    app.root.deiconify()   # un diálogo transitorio de una raíz oculta no recibe teclas
    app.root.update()
    p = app.plotter
    auto = _ejes(p)

    def abrir():
        v = p.editar_ejes()
        v.update()
        ex, ey = _hijos(v, ttk.Entry)
        return v, ex, ey

    v, ex, ey = abrir()                         # Escape cancela
    ex.delete(0, 'end'); ex.insert(0, 'NUEVO')
    ex.focus_force(); ex.event_generate('<Escape>', when='now'); app.root.update()
    assert not v.winfo_exists() and _ejes(p) == auto and p.titulo_x is None

    v, ex, ey = abrir()                         # Enter acepta
    ex.delete(0, 'end'); ex.insert(0, r'$\lambda$ (nm)')
    ex.focus_force(); ex.event_generate('<Return>', when='now'); app.root.update()
    assert not v.winfo_exists()
    assert _ejes(p) == (r'$\lambda$ (nm)', auto[1]) and p.titulo_y is None

    v, ex, ey = abrir()                         # muestra el actual; Cancelar no cambia nada
    assert (ex.get(), ey.get()) == (r'$\lambda$ (nm)', p._titulos_auto[1])
    ey.delete(0, 'end'); ey.insert(0, 'zzz'); _boton(v, 'Cancelar').invoke()
    assert _ejes(p) == (r'$\lambda$ (nm)', auto[1])

    v, ex, ey = abrir()                         # inválido: aviso y el diálogo sigue abierto
    ey.delete(0, 'end'); ey.insert(0, '$x^$'); _boton(v, 'Aceptar').invoke()
    assert avisos and v.winfo_exists() and _ejes(p)[1] == auto[1]
    _boton(v, 'Restaurar').invoke(); _boton(v, 'Aceptar').invoke()
    assert not v.winfo_exists() and (p.titulo_x, p.titulo_y) == (None, None) and _ejes(p) == auto

    v, ex, ey = abrir()                         # el automático escrito a mano = seguir al archivo
    ex.delete(0, 'end'); ex.insert(0, p._titulos_auto[0]); ey.delete(0, 'end'); ey.insert(0, '   ')
    _boton(v, 'Aceptar').invoke()
    assert (p.titulo_x, p.titulo_y) == (None, None) and _ejes(p) == auto


def test_titulos_se_conservan_y_se_guardan(app, tmp_path, monkeypatch):
    import src.data_plotter as dp
    carpeta = copiar(tmp_path, 'tabulador_punto.txt', 'varias_y.txt')
    shutil.copy(fixture('tabulador_punto.txt'), carpeta / 'pico $x^2$.txt')
    app.process_folder(str(carpeta))
    p = app.plotter
    menu, et = next(m for m in app._menus_procesado if m[1] == 'Títulos de los ejes…')
    assert menu.entrycget(et, 'state') == 'normal'

    linea = p.plotted_lines['pico $x^2$.txt']
    assert linea.get_label() == r'pico \$x^2\$.txt'   # se muestra tal cual, sin fórmula

    T = ('λ$_{exc}$ (nm)', 'ε (M$^{-1}$ cm$^{-1}$)')
    p.cambiar_titulos(*T)
    app._show_processing_options('uvvis'); app.baseline_method.set('min'); app._on_apply_processing()
    assert _ejes(p) == T
    for var in list(app.spectra_vars.values())[:2]:
        var.set(False)
    app._update_full_plot_visibility()
    p.alternar_leyenda(); p.alternar_leyenda(); p.ajustar_vista()
    assert _ejes(p) == T
    app._on_reset_processing()
    assert _ejes(p) == T

    errores = []
    monkeypatch.setattr(dp.messagebox, 'showerror', lambda *a, **k: errores.append(a))
    for ext in ('png', 'pdf', 'svg'):
        ruta = tmp_path / f'g.{ext}'
        monkeypatch.setattr(dp.filedialog, 'asksaveasfilename', lambda _r=ruta, **k: str(_r))
        p.guardar_imagen()
        assert not errores and ruta.stat().st_size > 0

    app.processing_applied = False
    app._return_to_load_view()
    assert menu.entrycget(et, 'state') == 'disabled'
    otra = tmp_path / 'otra'
    otra.mkdir()
    shutil.copy(fixture('td_fila_de_tiempos.txt'), otra)
    app.process_folder(str(otra))
    assert (p.titulo_x, p.titulo_y) == (None, None)
    assert p.ax.get_xlabel() == 'Wavelength (nm)'
