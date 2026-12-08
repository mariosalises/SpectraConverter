"""
Verificación de los nombres de columna efectivos (usuario > tipo de
experimento > archivo), de la elección de formatos al exportar (Excel y
Origin, solo Excel, solo Origin) y de la limpieza de descargas del
actualizador. Se vuelven a leer los archivos exportados y se comparan con
los datos originales. Solo se usan fixtures sintéticos.
"""
import copy
import hashlib
import os
import shutil

import pytest
from openpyxl import load_workbook

from conftest import fixture
from src import actualizador as act
from src import data_exporter, nombres_columnas
from src.data_parser import Columna

tk = pytest.importorskip('tkinter')


# ------------------------------------------------------------------ utilidades

@pytest.fixture
def app(monkeypatch):
    try:
        from tkinterdnd2 import TkinterDnD
        root = TkinterDnD.Tk()
    except Exception as e:   # sin pantalla o sin tkdnd
        pytest.skip(f"No se puede abrir Tk: {e}")
    root.withdraw()
    import src.ui as ui
    mensajes = []
    for nombre in ('showinfo', 'showwarning', 'showerror'):
        monkeypatch.setattr(ui.messagebox, nombre, lambda *a, _n=nombre, **k: mensajes.append((_n, a)))
    respuestas = {'askyesno': True, 'askokcancel': True}
    monkeypatch.setattr(ui.messagebox, 'askyesno',
                        lambda *a, **k: mensajes.append(('askyesno', a)) or respuestas['askyesno'])
    monkeypatch.setattr(ui.messagebox, 'askokcancel',
                        lambda *a, **k: mensajes.append(('askokcancel', a)) or respuestas['askokcancel'])
    aplicacion = ui.MainAppWindow(root)
    monkeypatch.setattr(aplicacion, '_mostrar_informe_lectura', lambda *a, **k: mensajes.append(('informe', a)))
    monkeypatch.setattr(aplicacion, '_preguntar_decimal_origin', lambda: ',')
    aplicacion.mensajes = mensajes
    aplicacion.respuestas = respuestas
    aplicacion.ui = ui
    yield aplicacion
    try:
        root.destroy()
    except tk.TclError:
        pass


def cargar(app, tmp_path, *nombres, sub='medidas'):
    carpeta = tmp_path / sub
    carpeta.mkdir()
    for n in nombres:
        shutil.copy(fixture(n), carpeta / n)
    app.process_folder(str(carpeta))
    return carpeta


def salida(tmp_path, nombre='salida'):
    s = tmp_path / nombre
    s.mkdir(exist_ok=True)
    return s


def exportar(app, monkeypatch, ruta, formatos, normalizado=False):
    app.exportar_formatos = formatos
    app.exportar_normalizado = normalizado
    pedidas = []
    monkeypatch.setattr(app.ui.filedialog, 'asksaveasfilename',
                        lambda **k: pedidas.append(k) or str(ruta))
    resultado = app._on_export()
    app.ultimo_dialogo = pedidas[-1] if pedidas else None
    return resultado


def huella(ruta):
    return hashlib.sha256(open(ruta, 'rb').read()).hexdigest()


def leer_origin(ruta, decimal=','):
    with open(ruta, encoding='utf-8-sig', newline='') as f:
        texto = f.read()
    filas = [l.split('\t') for l in texto.split('\r\n')[:-1]]
    nombres, unidades, comentarios = filas[:3]
    columnas = [[] for _ in nombres]
    for fila in filas[3:]:
        assert len(fila) == len(nombres)
        for i, v in enumerate(fila):
            if v != '':
                columnas[i].append(float(v.replace(',', '.') if decimal == ',' else v))
    return nombres, unidades, comentarios, columnas


def hoja_lectura(wb):
    ws = wb['Lectura y metadatos']
    return [(ws.cell(f, 1).value, ws.cell(f, 2).value) for f in range(1, ws.max_row + 1)]


def bloques_excel(ws, n, anchura=2):
    """[(cabecera X, cabecera Y, [x], [y])] de la hoja."""
    salida_ = []
    for i in range(n):
        col = i * (anchura + 1) + 1
        xs, ys = [], []
        fila = 4
        while ws.cell(fila, col).value is not None:
            xs.append(ws.cell(fila, col).value)
            ys.append(ws.cell(fila, col + 1).value)
            fila += 1
        salida_.append((ws.cell(3, col).value, ws.cell(3, col + 1).value, xs, ys))
    return salida_


def instantanea(espectros):
    """Copia profunda de lo que no debe cambiar en self.loaded_spectra."""
    return [(set(s.keys()), copy.deepcopy(s.get('x_col')), copy.deepcopy(s.get('y_col')),
             s['dataframe'].copy(), None if s.get('processed_dataframe') is None
             else s['processed_dataframe'].copy()) for s in espectros]


def igual_instantanea(a, b):
    assert len(a) == len(b)
    for (k1, x1, y1, d1, p1), (k2, x2, y2, d2, p2) in zip(a, b):
        assert k1 == k2
        assert (x1, y1) == (x2, y2)
        assert d1.equals(d2)
        assert (p1 is None and p2 is None) or p1.equals(p2)


def ventana_nueva(root):
    return [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)][-1]


def entradas(ventana):
    return [w for w in ventana.winfo_children()[0].winfo_children() if w.winfo_class() == 'TEntry']


def poner(entrada, texto):
    entrada.delete(0, tk.END)
    entrada.insert(0, texto)


def pulsar(ventana, texto):
    for w in ventana.winfo_children()[0].winfo_children()[-1].winfo_children():
        if w.cget('text') == texto:
            w.invoke()
            return
    raise AssertionError(texto)


def nombres_a_mano(app, x=None, y=None):
    """Abre el diálogo de nombres y escribe (nombre, unidad) en X y/o Y."""
    ventana = app._editar_nombres_columnas()
    e = entradas(ventana)
    if x is not None:
        poner(e[0], x[0])
        poner(e[1], x[1])
    if y is not None:
        poner(e[2], y[0])
        poner(e[3], y[1])
    pulsar(ventana, 'Aceptar')
    return ventana


# ------------------------------------------------------------------ nombres_columnas: funciones puras

def test_efectivas_sin_nombres_en_archivo_ni_experimento():
    spec = {'x_col': None, 'y_col': None}
    assert nombres_columnas.efectivas(spec) == (None, None)
    assert nombres_columnas.efectivas(spec, 'desconocido') == (None, None)
    assert nombres_columnas.efectivas(spec, 'lumi') == (Columna('Wavelength', 'nm'), Columna('Intensity', 'a.u.'))
    # El usuario solo en X: Y sigue al experimento.
    assert nombres_columnas.efectivas(spec, 'lumi', {'x': Columna('λ', 'nm')})[1] == Columna('Intensity', 'a.u.')


def test_aplicar_no_modifica_los_originales_ni_pierde_el_nombre_del_archivo():
    import pandas as pd
    df = pd.DataFrame({'x': [1.0, 2.0], 'y': [3.0, 4.0]})
    spec = {'filename': 'a', 'x_col': Columna('t', 's'), 'y_col': Columna('I'), 'dataframe': df}
    antes = copy.deepcopy(spec)
    una = nombres_columnas.aplicar([spec], 'uvvis', {'y': Columna('ε', 'M-1 cm-1')})
    dos = nombres_columnas.aplicar(una, 'lumi')            # aplicar sobre lo ya aplicado
    assert set(spec) == set(antes) and spec['x_col'] == antes['x_col'] and spec['y_col'] == antes['y_col']
    assert una[0]['y_col'] == Columna('ε', 'M-1 cm-1')
    assert dos[0]['x_col_archivo'] == Columna('t', 's') and dos[0]['y_col_archivo'] == Columna('I')
    assert una[0]['dataframe'] is df                       # no se copian los datos


@pytest.mark.parametrize('texto, valido', [
    ('a\tb', False), ('a\rb', False), ('a\nb', False), ('x' * 201, False),
    ('x' * 200, True), ('ε (M⁻¹ cm⁻¹)', True), ('λ', True), ('µs', True), ('', True), ('=SUMA(A1)', True),
])
def test_texto_valido(texto, valido):
    assert (nombres_columnas.texto_valido(texto) is None) is valido


# ------------------------------------------------------------------ diálogo de nombres

@pytest.fixture
def raiz(monkeypatch):
    try:
        root = tk.Tk()
    except tk.TclError as e:
        pytest.skip(f"No se puede abrir Tk: {e}")
    root.withdraw()
    avisos = []
    monkeypatch.setattr(nombres_columnas.messagebox, 'showwarning', lambda *a, **k: avisos.append(a))
    root.avisos = avisos
    yield root
    root.destroy()


def _dialogo(raiz, actuales=(Columna('nm'), Columna('Abs')), defecto=(Columna('nm'), Columna('Abs'))):
    recibido = []
    ventana = nombres_columnas.dialogo(raiz, actuales, defecto, recibido.append)
    return ventana, entradas(ventana), recibido


def test_dialogo_nombre_vacio_vuelve_al_defecto_aunque_haya_unidad(raiz):
    ventana, e, recibido = _dialogo(raiz)
    poner(e[0], '   ')
    poner(e[1], 'nm')
    poner(e[2], '')
    pulsar(ventana, 'Aceptar')
    assert recibido == [{'x': None, 'y': None}]


@pytest.mark.parametrize('indice', [0, 1, 2, 3])
def test_dialogo_rechaza_tabuladores_en_nombre_y_unidad(raiz, indice):
    ventana, e, recibido = _dialogo(raiz)
    poner(e[indice], 'a\tb')
    pulsar(ventana, 'Aceptar')
    assert recibido == []
    assert len(raiz.avisos) == 1
    assert ventana.winfo_exists()      # sigue abierto para corregir


def test_dialogo_no_ascii_y_unidad_vacia(raiz):
    ventana, e, recibido = _dialogo(raiz)
    poner(e[0], 'λ')
    poner(e[1], 'µm')
    poner(e[2], 'ε')
    poner(e[3], '')
    pulsar(ventana, 'Aceptar')
    assert recibido == [{'x': Columna('λ', 'µm'), 'y': Columna('ε', '')}]
    assert recibido[0]['y'].etiqueta == 'ε'


def test_dialogo_igual_al_defecto_no_se_guarda_y_cancelar_no_llama(raiz):
    ventana, e, recibido = _dialogo(raiz)
    pulsar(ventana, 'Aceptar')
    assert recibido == [{'x': None, 'y': None}]
    ventana, e, recibido = _dialogo(raiz)
    poner(e[0], 'otro')
    pulsar(ventana, 'Cancelar')
    assert recibido == [] and not ventana.winfo_exists()


def test_dialogo_intro_en_una_entrada_acepta(raiz):
    ventana, e, recibido = _dialogo(raiz)
    poner(e[2], 'Abs2')
    # Se llama al manejador de <Return> de la ventana con el evento en una entrada (sin depender del foco).
    script = ventana.bind('<Return>')
    import re
    orden = re.search(r'\[(\S+)', script).group(1)
    campos = ['0'] * len(ventana._subst_format)
    campos[ventana._subst_format.index('%W')] = str(e[2])
    ventana.tk.call(orden, *campos)
    assert recibido == [{'x': None, 'y': Columna('Abs2', '')}]


# ------------------------------------------------------------------ interfaz: tabla y gráfica

def test_originales_intactos_tras_nombres_experimento_y_exportacion(app, tmp_path, monkeypatch):
    cargar(app, tmp_path, 'varias_y.txt', 'td_pares_xy_rejillas.csv')
    antes = instantanea(app.loaded_spectra)
    app._show_processing_options('uvvis')
    nombres_a_mano(app, y=('ε', 'M-1 cm-1'))
    assert exportar(app, monkeypatch, salida(tmp_path) / 'R.xlsx', ('excel', 'origin'), normalizado=True)
    app._show_processing_options('lumi')
    igual_instantanea(antes, instantanea(app.loaded_spectra))
    assert all('x_col_archivo' not in s for s in app.loaded_spectra)


def test_titulos_del_usuario_en_la_grafica_no_se_pisan(app, tmp_path):
    cargar(app, tmp_path, 'crlf.txt')
    app.plotter.cambiar_titulos('λ$_{exc}$ (nm)', '')
    app._show_processing_options('uvvis')
    assert app.plotter.ax.get_xlabel() == 'λ$_{exc}$ (nm)'
    assert app.plotter.ax.get_ylabel() == 'Absorbance (a.u.)'
    nombres_a_mano(app, x=('Energía', 'eV'), y=('ε', ''))
    assert app.plotter.ax.get_xlabel() == 'λ$_{exc}$ (nm)'
    assert app.plotter.ax.get_ylabel() == 'ε'
    assert app.data_table.heading('x')['text'] == 'Energía (eV)'
    assert app.data_table.heading('y')['text'] == 'ε'
    app.plotter.cambiar_titulos('', '')                  # vaciar: vuelve al automático, con el nombre nuevo
    assert app.plotter.ax.get_xlabel() == 'Energía (eV)'
    # Reprocesar (vuelve a dibujar) mantiene los nombres efectivos.
    app.baseline_method.set('min')
    app._on_apply_processing()
    assert (app.plotter.ax.get_xlabel(), app.plotter.ax.get_ylabel()) == ('Energía (eV)', 'ε')


def test_nombre_vacio_en_la_interfaz_vuelve_al_experimento(app, tmp_path):
    cargar(app, tmp_path, 'crlf.txt')
    app._show_processing_options('lumi')
    nombres_a_mano(app, y=('Cuentas', ''))
    assert app.nombres_usuario == {'y': Columna('Cuentas', '')}
    nombres_a_mano(app, y=('', 'a.u.'))
    assert app.nombres_usuario == {}
    assert app.data_table.heading('y')['text'] == 'Intensity (a.u.)'


def test_tabulador_en_la_interfaz_no_cambia_nada(app, tmp_path, monkeypatch):
    avisos = []
    monkeypatch.setattr(nombres_columnas.messagebox, 'showwarning', lambda *a, **k: avisos.append(a))
    cargar(app, tmp_path, 'crlf.txt')
    ventana = nombres_a_mano(app, x=('a\tb', 'nm'))
    assert avisos and app.nombres_usuario == {}
    ventana.destroy()


def test_cargar_otra_carpeta_reinicia_nombres_y_experimento(app, tmp_path):
    cargar(app, tmp_path, 'crlf.txt', sub='uno')
    app._show_processing_options('uvvis')
    nombres_a_mano(app, x=('λ', 'nm'))
    app.processing_applied = False
    app._return_to_load_view()
    cargar(app, tmp_path, 'varias_y.txt', sub='dos')
    assert app.nombres_usuario == {} and app.current_exp_type is None
    assert app.data_table.heading('x')['text'] == 'Tiempo (s)'
    assert app.plotter.ax.get_xlabel() == 'Tiempo (s)'
    assert all(b.cget('style') != 'Elegido.TButton' for b in app.exp_buttons.values())


def test_cancelar_volver_a_cargar_conserva_los_nombres(app, tmp_path):
    cargar(app, tmp_path, 'crlf.txt')
    app._show_processing_options('uvvis')
    nombres_a_mano(app, x=('λ', 'nm'))
    app.processing_applied = True
    app.respuestas['askokcancel'] = False
    app._return_to_load_view()
    assert app.loaded_spectra and app.current_exp_type == 'uvvis'
    assert app.nombres_usuario == {'x': Columna('λ', 'nm')}


# ------------------------------------------------------------------ exportación: valores y cabeceras

def test_pares_xy_uvvis_excel_y_origin(app, tmp_path, monkeypatch):
    cargar(app, tmp_path, 'td_pares_xy_rejillas.csv')
    originales = [(s['dataframe']['x'].tolist(), s['dataframe']['y'].tolist()) for s in app.loaded_spectra]
    nombres = [s['filename'] for s in app.loaded_spectra]
    app._show_processing_options('uvvis')
    d = salida(tmp_path)
    assert exportar(app, monkeypatch, d / 'R.xlsx', ('excel', 'origin'))
    assert sorted(os.listdir(d)) == ['R.xlsx', 'R_Origin.dat']

    wb = load_workbook(str(d / 'R.xlsx'))
    for hoja in ('Datos', 'Datos crudos'):
        bloques = bloques_excel(wb[hoja], len(originales))
        for (cx, cy, xs, ys), (ox, oy) in zip(bloques, originales):
            assert (cx, cy) == ('Wavelength (nm)', 'Absorbance (a.u.)')
            assert (xs, ys) == (ox, oy)
    grafica = wb['Datos']._charts[0]
    titulos = [''.join(r.t for p in eje.title.tx.rich.p for r in (p.r or []))
               for eje in (grafica.x_axis, grafica.y_axis)]
    assert titulos == ['Wavelength (nm)', 'Absorbance (a.u.)']
    lectura = hoja_lectura(wb)
    claves = [c for c, _ in lectura]
    assert 'Columna X en el archivo' not in claves      # coincide con el del experimento
    assert ('Columna Y en el archivo', 'Abs') in lectura
    assert ('Columna Y', 'Absorbance (a.u.)') in lectura

    n, u, c, cols = leer_origin(d / 'R_Origin.dat')
    assert n == ['Wavelength', nombres[0], 'Wavelength', nombres[1]]
    assert u == ['nm', 'a.u.', 'nm', 'a.u.']
    assert cols == [originales[0][0], originales[0][1], originales[1][0], originales[1][1]]


def test_varias_y_con_nombres_no_ascii_y_procesado(app, tmp_path, monkeypatch):
    cargar(app, tmp_path, 'varias_y.txt')
    app._show_processing_options('uvvis')
    app.baseline_method.set('min')
    app._on_apply_processing()
    nombres_a_mano(app, x=('λ', 'µm'), y=('ε', ''))
    crudos = [(s['dataframe']['x'].tolist(), s['dataframe']['y'].tolist()) for s in app.loaded_spectra]
    proc = [(s['processed_dataframe']['x'].tolist(), s['processed_dataframe']['y'].tolist())
            for s in app.loaded_spectra]
    assert crudos != proc
    d = salida(tmp_path)
    assert exportar(app, monkeypatch, d / 'R.xlsx', ('excel', 'origin'))

    wb = load_workbook(str(d / 'R.xlsx'))
    for hoja, esperado in (('Datos', proc), ('Datos crudos', crudos)):
        for (cx, cy, xs, ys), (ox, oy) in zip(bloques_excel(wb[hoja], 3), esperado):
            assert (cx, cy) == ('λ (µm)', 'ε')
            assert (xs, ys) == (ox, oy)
    lectura = hoja_lectura(wb)
    assert ('Columna X en el archivo', 'Tiempo (s)') in lectura
    assert ('Columna Y en el archivo', 'A (u.a.)') in lectura
    assert ('Columna Y en el archivo', 'C') in lectura

    n, u, c, cols = leer_origin(d / 'R_Origin.dat')
    assert n[0] == 'λ' and u == ['µm', '', '', '']
    assert cols[0] == proc[0][0]
    assert cols[1:] == [p[1] for p in proc]


@pytest.mark.parametrize('formatos', [('excel', 'origin'), ('excel',), ('origin',)])
def test_normalizado_con_cada_formato(app, tmp_path, monkeypatch, formatos):
    cargar(app, tmp_path, 'vf_td_xyyxy.csv')
    app._show_processing_options('uvvis')
    nombres_a_mano(app, y=('ε', 'M-1 cm-1'))
    originales = [(s['dataframe']['x'].tolist(), s['dataframe']['y'].tolist()) for s in app.loaded_spectra]
    d = salida(tmp_path)
    elegido = d / ('R.dat' if formatos == ('origin',) else 'R.xlsx')
    assert exportar(app, monkeypatch, elegido, formatos, normalizado=True)
    esperados = {'excel': 'R.xlsx', 'origin': 'R_Origin.dat' if 'excel' in formatos else 'R.dat'}
    assert sorted(os.listdir(d)) == sorted(esperados[f] for f in formatos)

    if 'excel' in formatos:
        ws = load_workbook(str(d / 'R.xlsx'))['Datos']
        for i, (ox, oy) in enumerate(originales):
            col = i * 4 + 1
            assert (ws.cell(3, col).value, ws.cell(3, col + 1).value) == ('Wavelength (nm)', 'ε (M-1 cm-1)')
            assert ws.cell(3, col + 2).value.startswith('Normalizado')
            ys = [ws.cell(f, col + 1).value for f in range(4, 4 + len(oy))]
            norm = [ws.cell(f, col + 2).value for f in range(4, 4 + len(oy))]
            # Excel guarda 16 cifras significativas (documentado en data_exporter)
            assert ys == oy and norm == pytest.approx([v / max(oy) for v in oy], rel=1e-15, abs=0)
    if 'origin' in formatos:
        n, u, c, cols = leer_origin(d / esperados['origin'])
        # rejillas distintas (400 y 400.5): pares X Y, cada Y seguida de su normalizada
        assert n[0] == 'Wavelength' and u[:3] == ['nm', 'M-1 cm-1', '']
        ys = [cols[i] for i, nombre in enumerate(n) if nombre in [s['filename'] for s in app.loaded_spectra]]
        assert ys == [oy for _, oy in originales]
        norms = [cols[i] for i, nombre in enumerate(n) if nombre.endswith('normalizado')]
        assert norms == [[v / max(oy) for v in oy] for _, oy in originales]


# ------------------------------------------------------------------ exportación: elegir formato y nombres de archivo

def test_solo_origin_dialogo_y_nombre(app, tmp_path, monkeypatch):
    cargar(app, tmp_path, 'crlf.txt')
    d = salida(tmp_path)
    assert exportar(app, monkeypatch, d / 'Mi resultado.dat', ('origin',))
    assert app.ultimo_dialogo['defaultextension'] == '.dat'
    assert os.listdir(d) == ['Mi resultado.dat']
    ok = [m for m in app.mensajes if m[0] == 'showinfo'][-1][1][1]
    assert 'Mi resultado.dat' in ok and '.xlsx' not in ok
    # Si el usuario escribe .xlsx con solo Origin, sale .dat (no se crea Excel).
    assert exportar(app, monkeypatch, d / 'Otro.xlsx', ('origin',))
    assert sorted(os.listdir(d)) == ['Mi resultado.dat', 'Otro.dat']


def test_solo_excel_mensaje_y_dialogo(app, tmp_path, monkeypatch):
    cargar(app, tmp_path, 'crlf.txt')
    d = salida(tmp_path)
    assert exportar(app, monkeypatch, d / 'R.xlsx', ('excel',))
    assert app.ultimo_dialogo['defaultextension'] == '.xlsx'
    assert os.listdir(d) == ['R.xlsx']
    ok = [m for m in app.mensajes if m[0] == 'showinfo'][-1][1][1]
    assert '.dat' not in ok and 'Origin' not in ok


def test_con_un_formato_no_se_pregunta_por_el_otro_archivo(app, tmp_path, monkeypatch):
    cargar(app, tmp_path, 'crlf.txt')
    d = salida(tmp_path)
    (d / 'R.xlsx').write_bytes(b'excel ajeno')
    (d / 'R_Origin.dat').write_bytes(b'origin ajeno')
    hx, ho = huella(d / 'R.xlsx'), huella(d / 'R_Origin.dat')
    # Solo Origin con R.dat: ni R.xlsx ni R_Origin.dat existentes deben preguntar ni tocarse.
    app.mensajes.clear()
    assert exportar(app, monkeypatch, d / 'R.dat', ('origin',))
    assert not any(m[0] == 'askyesno' for m in app.mensajes)
    assert huella(d / 'R.xlsx') == hx and huella(d / 'R_Origin.dat') == ho
    # Solo Excel con R2.xlsx y un R2_Origin.dat existente: no pregunta y no lo toca.
    (d / 'R2_Origin.dat').write_bytes(b'otro')
    h2 = huella(d / 'R2_Origin.dat')
    app.mensajes.clear()
    assert exportar(app, monkeypatch, d / 'R2.xlsx', ('excel',))
    assert not any(m[0] == 'askyesno' for m in app.mensajes)
    assert huella(d / 'R2_Origin.dat') == h2


@pytest.mark.parametrize('formatos, nombre, existente', [
    (('origin',), 'R.dat', 'R.dat'),
    (('excel',), 'R.xlsx', 'R.xlsx'),
    (('excel', 'origin'), 'R.xlsx', 'R_Origin.dat'),
])
def test_sobrescribir_pregunta_y_respeta_el_no(app, tmp_path, monkeypatch, formatos, nombre, existente):
    cargar(app, tmp_path, 'crlf.txt')
    d = salida(tmp_path)
    (d / existente).write_bytes(b'anterior')
    h = huella(d / existente)
    app.respuestas['askyesno'] = False
    app.mensajes.clear()
    antes = sorted(os.listdir(d))
    assert exportar(app, monkeypatch, d / nombre, formatos) is False
    preguntas = [m for m in app.mensajes if m[0] == 'askyesno']
    assert len(preguntas) == 1 and existente in preguntas[0][1][1]
    assert huella(d / existente) == h and sorted(os.listdir(d)) == antes
    app.respuestas['askyesno'] = True
    assert exportar(app, monkeypatch, d / nombre, formatos) is True
    assert huella(d / existente) != h


def test_bloqueo_archivo_de_medidas_con_solo_origin(app, tmp_path, monkeypatch):
    """Un archivo de medidas cargado con el mismo nombre que la salida .dat no se sobrescribe nunca."""
    carpeta = cargar(app, tmp_path, 'crlf.txt')
    # Simulación: el espectro procede de 'medida.dat' (sintético, en la carpeta temporal).
    medida = carpeta / 'medida.dat'
    medida.write_bytes(b'400\t0.1\r\n')
    h = huella(medida)
    app.loaded_spectra[0]['ruta'] = str(medida)
    app.mensajes.clear()
    assert exportar(app, monkeypatch, carpeta / 'medida.xlsx', ('origin',)) is False
    assert any(m[0] == 'showerror' for m in app.mensajes)
    assert not any(m[0] == 'askyesno' for m in app.mensajes)
    assert huella(medida) == h
    assert sorted(os.listdir(carpeta)) == ['crlf.txt', 'medida.dat']
    # Con solo Excel el mismo nombre base no choca con la medida: se exporta y la medida sigue igual.
    assert exportar(app, monkeypatch, carpeta / 'medida.xlsx', ('excel',)) is True
    assert huella(medida) == h


def test_bloqueo_tambien_en_la_funcion_de_exportar(tmp_path):
    import pandas as pd
    medida = tmp_path / 'm.dat'
    medida.write_bytes(b'x')
    spec = {'filename': 'm', 'x_col': None, 'y_col': None,
            'dataframe': pd.DataFrame({'x': [1.0], 'y': [2.0]}), 'processed_dataframe': None}
    with pytest.raises(data_exporter.ErrorExportacion):
        data_exporter.export_to_origin([spec], str(medida), sobrescribir=True, rutas_entrada=[str(medida)])
    assert medida.read_bytes() == b'x'


def test_rutas_de_salida_casos_raros(tmp_path):
    assert data_exporter.rutas_de_salida('a/R', ('origin',)) == {'origin': os.path.join('a', 'R.dat')}
    assert data_exporter.rutas_de_salida('a/R.v2.xlsx', ('excel',)) == {'excel': os.path.join('a', 'R.v2.xlsx')}
    assert data_exporter.rutas_de_salida('a/R.xlsx', ()) == {}


def test_dialogo_de_opciones_real(app, tmp_path):
    cargar(app, tmp_path, 'crlf.txt')
    abrir = app.ui.MainAppWindow._preguntar_decimal_origin

    def elegir(indice_formato, decimal=None, boton='Aceptar'):
        def accion():
            ventana = ventana_nueva(app.root)
            marco = ventana.winfo_children()[0]
            radios = [w for w in marco.winfo_children() if w.winfo_class() == 'TRadiobutton']
            radios[indice_formato].invoke()
            if indice_formato == 1:
                assert radios[3].instate(['disabled']) and radios[4].instate(['disabled'])
            else:
                assert not radios[3].instate(['disabled'])
            if decimal is not None:
                radios[decimal].invoke()
            for w in marco.winfo_children()[-1].winfo_children():
                if w.cget('text') == boton:
                    w.invoke()
        app.root.after(50, accion)

    elegir(2, decimal=4)                         # Solo Origin, punto
    assert abrir(app) == '.' and app.exportar_formatos == ('origin',)
    elegir(0)                                    # Excel y Origin
    assert abrir(app) == '.' and app.exportar_formatos == ('excel', 'origin')
    elegir(1, boton='Cancelar')                  # cancelar no cambia lo elegido
    assert abrir(app) is None and app.exportar_formatos == ('excel', 'origin')


# ------------------------------------------------------------------ actualizador: limpieza de descargas

def _act(tmp_path, plataforma='windows', version='4.1.1'):
    instalacion = tmp_path / 'inst'
    instalacion.mkdir(exist_ok=True)
    return act.Actualizador(version, url='http://127.0.0.1:1/', datos=tmp_path / 'datos',
                            instalacion=instalacion, plataforma=plataforma,
                            root_inicial=tmp_path / 'no_existe.json')


@pytest.mark.parametrize('plataforma', ['windows', 'macos'])
def test_limpiar_descargas_casos(tmp_path, plataforma):
    otro = 'macos' if plataforma == 'windows' else 'windows'
    a = _act(tmp_path, plataforma, '4.10.0')
    d = a.carpeta_descargas
    d.mkdir(parents=True)
    p = f'SpectraConverter-{plataforma}'
    borrar = [f'{p}-4.9.9.tar.gz', f'{p}-4.10.0.tar.gz', f'{p}-4.10.0.patch', f'{p}-4.2.0.patch',
              f'{p}-4.10.0rc1.tar.gz', f'{p}-3.0.tar.gz']
    quedan = [f'{p}-4.10.1.tar.gz', f'{p}-4.11.0.patch', f'{p}-5.0.0.tar.gz',
              f'SpectraConverter-{otro}-1.0.0.tar.gz', f'SpectraConverter-{otro}-4.10.0.tar.gz',
              f'{p}-4.0.0.tar.gz.part', f'{p}-4.0.0.zip', f'{p}-no-version.tar.gz', f'{p}-4.0.0-instalar.zip',
              'SpectraConverter-4.0.0.tar.gz', 'notas.txt', f'x{p}-4.0.0.tar.gz']
    for n in borrar + quedan:
        (d / n).write_text('x')
    (d / f'{p}-1.0.0.tar.gz.d').mkdir()                 # carpeta con nombre parecido
    (d / f'{p}-2.0.0.tar.gz').mkdir()                   # carpeta con nombre de paquete: no se toca
    (a.carpeta_extraida / 'sub').mkdir(parents=True)
    (a.carpeta_extraida / 'sub' / 'f').write_text('x')
    a._limpiar_descargas()
    assert sorted(x.name for x in d.iterdir()) == sorted(
        quedan + [f'{p}-1.0.0.tar.gz.d', f'{p}-2.0.0.tar.gz'])
    assert not a.carpeta_extraida.exists()


def test_limpiar_no_borra_la_extraida_si_esta_lista(tmp_path):
    a = _act(tmp_path)
    (a.carpeta_extraida / 'programa').mkdir(parents=True)
    a.carpeta_descargas.mkdir(parents=True)
    a.lista_para_instalar = a.carpeta_extraida
    a._limpiar_descargas()
    assert (a.carpeta_extraida / 'programa').exists()


def test_limpiar_sin_carpetas_ni_version_valida_no_falla(tmp_path, capsys):
    a = _act(tmp_path, version='no-es-version')
    a._limpiar_descargas()                           # no existe la carpeta de descargas
    a.carpeta_descargas.mkdir(parents=True)
    (a.carpeta_descargas / 'SpectraConverter-windows-1.0.0.tar.gz').write_text('x')
    a._limpiar_descargas()                           # versión actual no válida: no borra nada
    assert (a.carpeta_descargas / 'SpectraConverter-windows-1.0.0.tar.gz').exists()


def test_limpiar_no_sigue_enlaces_fuera(tmp_path):
    fuera = tmp_path / 'fuera'
    fuera.mkdir()
    (fuera / 'importante.txt').write_text('no tocar')
    a = _act(tmp_path)
    a.carpeta_descargas.mkdir(parents=True)
    a.carpeta_extraida.parent.mkdir(parents=True, exist_ok=True)
    os.symlink(fuera, a.carpeta_extraida)              # la carpeta extraída es un enlace
    a._limpiar_descargas()
    assert (fuera / 'importante.txt').read_text() == 'no tocar'


def test_nombre_que_empieza_por_igual_y_espacios(app, tmp_path, monkeypatch):
    cargar(app, tmp_path, 'crlf.txt')
    nombres_a_mano(app, x=('  =A1  ', ' nm '), y=('-Abs', ''))
    assert app.nombres_usuario == {'x': Columna('=A1', 'nm'), 'y': Columna('-Abs', '')}
    d = salida(tmp_path)
    assert exportar(app, monkeypatch, d / 'R.xlsx', ('excel', 'origin'))
    ws = load_workbook(str(d / 'R.xlsx'))['Datos']
    assert ws.cell(3, 1).data_type == 's' and ws.cell(3, 1).value == '=A1 (nm)'
    n, u, _, _ = leer_origin(d / 'R_Origin.dat')
    assert (n[0], u[0]) == ('=A1', 'nm')


def test_bloqueo_sin_distinguir_mayusculas(app, tmp_path, monkeypatch):
    carpeta = cargar(app, tmp_path, 'crlf.txt')
    medida = carpeta / 'medida.dat'
    medida.write_bytes(b'400\t0.1\r\n')
    h = huella(medida)
    app.loaded_spectra[0]['ruta'] = str(medida)
    resultado = exportar(app, monkeypatch, carpeta / 'MEDIDA.dat', ('origin',))
    assert huella(medida) == h
    if os.path.exists(carpeta / 'MEDIDA.dat') and os.path.samefile(carpeta / 'MEDIDA.dat', medida):
        assert resultado is False      # sistema de archivos sin mayúsculas (macOS, Windows)


def test_edicion_de_celda_y_seleccion_parcial_con_nombres(app, tmp_path, monkeypatch):
    cargar(app, tmp_path, 'varias_y.txt')
    app._show_processing_options('lumi')
    esp = app.loaded_spectra[1]
    app.table_spectrum_var.set(esp['filename'])
    app._refresh_data_table()
    fila = app.data_table.get_children()[0]
    app._commit_table_edit(fila, '#2', '9,5')
    assert 'Intensity (a.u.)' in esp['ediciones'][0]
    app.spectra_vars[app.loaded_spectra[0]['filename']].set(False)
    d = salida(tmp_path)
    assert exportar(app, monkeypatch, d / 'R.xlsx', ('excel', 'origin'))
    wb = load_workbook(str(d / 'R.xlsx'))
    bloques = bloques_excel(wb['Datos'], 2)
    assert [b[:2] for b in bloques] == [('Wavelength (nm)', 'Intensity (a.u.)')] * 2
    assert bloques[0][3][0] == 9.5
    assert bloques_excel(wb['Datos crudos'], 2)[0][3] == esp['dataframe']['y'].tolist()
    n, u, _, cols = leer_origin(d / 'R_Origin.dat')
    assert n[1:] == [s['filename'] for s in app.loaded_spectra[1:]]
    assert cols[1][0] == 9.5
