"""
Verificación del procesado que se aplica al pulsar: casos raros.
Lo básico está en test_aplicar_al_pulsar.py.
"""
import math
import random

import openpyxl
import pytest

from test_aplicar_al_pulsar import controles, esperar, procesados, pulsar, ventanas
from test_ui_humo import app, copiar  # noqa: F401  (fixture)

UVVIS = {'Sin corrección': 'none', 'Restar el primer valor': 'primer_valor',
         'Restar el valor de referencia': 'referencia', 'Recta entre dos referencias': 'dos_puntos',
         'Puntos de anclaje': 'anclas', 'Restar el mínimo': 'min', 'airPLS automático': 'airpls'}


@pytest.fixture
def rapida(app, monkeypatch):
    monkeypatch.setattr(app.ui, '_ESPERA_AL_ESCRIBIR', 1)
    return app


def cargar(app, tmp_path, *nombres):
    app.process_folder(str(copiar(tmp_path, *nombres)))
    app.mensajes.clear()
    return app.loaded_spectra


def visto(app, s):
    """Y de la línea dibujada en la gráfica."""
    return [float(v) for v in app.plotter.plotted_lines[s['filename']].get_ydata()]


def crudo(s):
    return s['dataframe']['y'].tolist()


def en_crudo(app, s):
    return s['processed_dataframe'] is None and s['procesado'] == '' and visto(app, s) == crudo(s)


def comprobar_coherencia(app):
    """Los marcados sin ediciones muestran justo lo que dicen las opciones (o crudo)."""
    from src import data_processor
    estado, app._avisos_en_estado = app.status_var.get(), True      # sin ventanas al preguntar los pasos
    pasos = app._pasos_elegidos()
    app._avisos_en_estado = False
    app.status_var.set(estado)
    for s in app.loaded_spectra:
        if not app.spectra_vars[s['filename']].get() or s.get('ediciones'):
            continue
        esperado, texto = crudo(s), ''
        if pasos and any(pasos.values()):
            try:
                esperado = data_processor.process_spectrum(s['dataframe'], pasos)['y'].tolist()
                texto = data_processor.describir_procesado(pasos)
            except Exception:
                pass
        assert visto(app, s) == esperado, (s['filename'], pasos)
        assert s['procesado'] == texto


def editar(app, s, valor='9,5'):
    app.table_spectrum_var.set(s['filename'])
    app._refresh_data_table()
    app._commit_table_edit(app.data_table.get_children()[0], '#2', valor)
    assert s['ediciones']


def contestar(app, monkeypatch, respuesta):
    preguntas = []
    monkeypatch.setattr(app.ui.messagebox, 'askyesno', lambda *a, **k: preguntas.append(a) or respuesta)
    return preguntas


# ------------------------------------------------------------ Secuencias y mezclas

@pytest.mark.parametrize('semilla', range(4))
def test_secuencias_al_azar_uvvis(rapida, tmp_path, semilla):
    app = rapida
    cargar(app, tmp_path, 'crlf.txt', 'espacios.asc', 'x_descendente.txt')
    app._show_processing_options('uvvis')
    azar = random.Random(semilla)
    for _ in range(25):
        if azar.random() < 0.5:
            pulsar(app, azar.choice(list(UVVIS)))
        else:
            metodo = azar.choice(['referencia', 'dos_puntos', 'anclas'])
            _m, v1, v2 = app.uv_params[metodo]
            azar.choice([v for v in (v1, v2) if v is not None]).set(
                azar.choice(['400', '402', '400,5', '7', '', 'abc', '400 402', '400;401;402', '799']))
            if azar.random() < 0.7:
                esperar(app)
        if app._aplicar_pendiente is None:
            comprobar_coherencia(app)
    assert not [m for m in ventanas(app) if m[1][0] != 'Procesado incompleto']


def test_secuencias_al_azar_luminiscencia(rapida, tmp_path):
    app = rapida
    cargar(app, tmp_path, 'crlf.txt', 'tabulador_punto.txt', 'varias_y.txt')
    app._show_processing_options('lumi')
    azar = random.Random(7)
    for _ in range(40):
        if azar.random() < 0.5:
            pulsar(app, azar.choice(['Normalizar al máximo (0 a 1)', 'Sin Suavizado', 'Promedio Móvil',
                                     'Savitzky-Golay']))
        else:
            azar.choice([app.ma_window, app.sg_window, app.sg_order]).set(azar.choice([1, 2, 3, 5, 11, 'x', '']))
            esperar(app)
        comprobar_coherencia(app)


def test_seleccion_parcial_no_toca_los_demas(rapida, tmp_path):
    app = rapida
    a, b, c = cargar(app, tmp_path, 'varias_y.txt')
    app._show_processing_options('uvvis')
    marcas = [app.spectra_vars[s['filename']] for s in (a, b, c)]
    pulsar(app, 'Restar el mínimo')
    marcas[0].set(False)
    pulsar(app, 'Restar el valor de referencia')     # faltan valores: b y c a crudo, a intacto
    assert a['procesado'] == 'línea base: resta del mínimo' and visto(app, a) == [0, 1, 2]
    assert en_crudo(app, b) and en_crudo(app, c)
    app.uv_params['referencia'][1].set('1')
    app.uv_params['referencia'][2].set('1')
    esperar(app)
    assert visto(app, a) == [0, 1, 2] and visto(app, b) == [-10, 0, 10]
    pulsar(app, 'Restablecer')                       # todos, también los no marcados
    assert all(en_crudo(app, s) for s in (a, b, c)) and not app.processing_applied


def test_falla_solo_un_espectro(rapida, tmp_path):
    app = rapida
    a, b = cargar(app, tmp_path, 'crlf.txt', 'x_descendente.txt')
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el mínimo')
    pulsar(app, 'Restar el valor de referencia')
    for v in app.uv_params['referencia'][1:]:
        v.set('401')
    esperar(app)
    assert 'x = 401' in a['procesado'] and en_crudo(app, b)
    assert '1 de 2' in app.status_var.get() and 'x_descendente' in app.status_var.get()
    assert app.current_plot_uses_processed and ventanas(app) == []


# ------------------------------------------------------------ Ediciones manuales

def test_valores_no_validos_no_pierden_ediciones(rapida, tmp_path, monkeypatch):
    app = rapida
    a, b = cargar(app, tmp_path, 'crlf.txt', 'espacios.asc')
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el mínimo')
    editar(app, a)
    preguntas = contestar(app, monkeypatch, True)
    pulsar(app, 'Restar el valor de referencia')
    app.uv_params['referencia'][1].set('abc')
    esperar(app)
    assert a['ediciones'] and visto(app, a)[0] == 9.5 and preguntas == []
    assert en_crudo(app, b)
    for v in app.uv_params['referencia'][1:]:
        v.set('401')
    esperar(app)
    assert len(preguntas) == 1 and not a['ediciones']
    comprobar_coherencia(app)


def test_contestar_no_tras_valores_incompletos_deja_todo_coherente(rapida, tmp_path, monkeypatch):
    app = rapida
    a, b = cargar(app, tmp_path, 'crlf.txt', 'espacios.asc')
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el mínimo')
    editar(app, a)
    contestar(app, monkeypatch, False)
    pulsar(app, 'Restar el valor de referencia')     # incompleto: b pasa a crudo
    for v in app.uv_params['referencia'][1:]:
        v.set('401')
    esperar(app)                                     # pregunta; No -> vuelven las opciones anteriores
    assert a['ediciones'] and visto(app, a)[0] == 9.5
    comprobar_coherencia(app)                        # b debe corresponder a lo que dice el panel


def test_no_al_escribir_repone_el_valor_y_no_vuelve_a_preguntar(rapida, tmp_path, monkeypatch):
    app = rapida
    a, _b = cargar(app, tmp_path, 'crlf.txt', 'espacios.asc')
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el valor de referencia')
    for v in app.uv_params['referencia'][1:]:
        v.set('401')
    esperar(app)
    editar(app, a)
    preguntas = contestar(app, monkeypatch, False)
    app.uv_params['referencia'][1].set('400')
    esperar(app)
    assert app.uv_params['referencia'][1].get() == '401' and len(preguntas) == 1
    assert app._aplicar_pendiente is None
    comprobar_coherencia(app)


# ------------------------------------------------------------ Tipo de experimento, carga y cierre

def test_cambiar_de_experimento_con_procesado(rapida, tmp_path):
    app = rapida
    a, b = cargar(app, tmp_path, 'crlf.txt', 'espacios.asc')
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el mínimo')
    antes = [visto(app, s) for s in (a, b)]
    app._show_processing_options('lumi')
    assert [visto(app, s) for s in (a, b)] == antes and 'mínimo' in a['procesado']
    pulsar(app, 'Normalizar al máximo (0 a 1)')      # desde el crudo, sin acumular
    assert a['procesado'] == 'normalizado al máximo'
    comprobar_coherencia(app)
    app._show_processing_options('uvvis')
    pulsar(app, 'Sin corrección')                    # ya estaba elegida: pulsarla también vale
    assert en_crudo(app, a) and en_crudo(app, b)


def test_cargar_otra_carpeta_con_algo_pendiente(rapida, tmp_path, monkeypatch):
    app = rapida
    cargar(app, tmp_path, 'crlf.txt')
    monkeypatch.setattr(app.ui.messagebox, 'askokcancel', lambda *a, **k: True)
    monkeypatch.setattr(app, 'on_drop_zone_click', lambda _e: None)
    monkeypatch.setattr(app.ui, '_ESPERA_AL_ESCRIBIR', 60000)
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el valor de referencia')
    app.uv_params['referencia'][1].set('401')
    app._return_to_load_view()
    assert app._aplicar_pendiente is None
    otra = tmp_path / 'otra'
    otra.mkdir()
    s, = cargar(app, otra, 'espacios.asc')
    app.root.update()
    assert en_crudo(app, s) and app.current_exp_type is None
    app._show_processing_options('uvvis')
    assert app.baseline_method.get() == 'none' and app.uv_params['referencia'][1].get() == ''


def test_cerrar_con_algo_pendiente(rapida, tmp_path, monkeypatch):
    """Guardar al salir incluye el valor recién escrito."""
    app = rapida
    a, = cargar(app, tmp_path, 'crlf.txt')
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el valor de referencia')
    for v in app.uv_params['referencia'][1:]:
        v.set('400')
    esperar(app)
    monkeypatch.setattr(app.ui, '_ESPERA_AL_ESCRIBIR', 60000)
    for v in app.uv_params['referencia'][1:]:
        v.set('402')
    cerrado = []
    monkeypatch.setattr(app, '_cerrar', lambda: cerrado.append(True))
    monkeypatch.setattr(app.ui.messagebox, 'askyesnocancel', lambda *a, **k: True)
    salida = tmp_path / 'salida'
    salida.mkdir()
    monkeypatch.setattr(app.ui.filedialog, 'asksaveasfilename', lambda **k: str(salida / 'R.xlsx'))
    app._on_closing()
    assert cerrado and 'x = 402' in a['procesado'] and (salida / 'R.xlsx').exists()


# ------------------------------------------------------------ Valores raros

@pytest.mark.parametrize('campo,texto', [
    ('airpls_lam', 'abc'), ('airpls_lam', ''), ('airpls_lam', '-1'), ('airpls_lam', '0'),
    ('airpls_lam', 'nan'), ('airpls_lam', 'inf'), ('airpls_p', 'nan'), ('airpls_p', '0,01x'), ('airpls_p', '1')])
def test_airpls_con_valores_no_validos(rapida, tmp_path, campo, texto):
    app = rapida
    a, = cargar(app, tmp_path, 'tabulador_punto.txt')
    app._show_processing_options('uvvis')
    pulsar(app, 'airPLS automático')
    assert 'airPLS' in a['procesado']
    app.root.setvar(str(getattr(app, campo)), texto)
    esperar(app)
    assert all(math.isfinite(v) for v in visto(app, a)), visto(app, a)
    assert en_crudo(app, a) and ventanas(app) == []
    assert app.status_var.get() != 'Procesamiento aplicado con éxito.'


@pytest.mark.parametrize('metodo,campo,texto', [
    ('Promedio Móvil', 'ma_window', 'abc'), ('Promedio Móvil', 'ma_window', ''),
    ('Promedio Móvil', 'ma_window', '0'), ('Promedio Móvil', 'ma_window', '-3'),
    ('Savitzky-Golay', 'sg_window', 'abc'), ('Savitzky-Golay', 'sg_window', '99'),
    ('Savitzky-Golay', 'sg_order', '-1'), ('Savitzky-Golay', 'sg_order', '3')])
def test_suavizado_con_valores_no_validos(rapida, tmp_path, metodo, campo, texto):
    app = rapida
    a, = cargar(app, tmp_path, 'tabulador_punto.txt')
    app._show_processing_options('lumi')
    app.sg_window.set(3)
    app.sg_order.set(1)
    esperar(app)
    pulsar(app, metodo)
    assert a['procesado']
    app.root.setvar(str(getattr(app, campo)), texto)
    esperar(app)
    assert en_crudo(app, a) and ventanas(app) == []


def test_ventana_con_decimales_se_describe_como_se_aplica(rapida, tmp_path):
    app = rapida
    a, = cargar(app, tmp_path, 'tabulador_punto.txt')
    app._show_processing_options('lumi')
    pulsar(app, 'Promedio Móvil')
    app.root.setvar(str(app.ma_window), '3.9')
    esperar(app)
    if a['procesado']:
        assert 'ventana=3,' in a['procesado']
        assert visto(app, a) == a['dataframe']['y'].rolling(3, center=True, min_periods=1).mean().tolist()


def test_el_aviso_no_se_pierde_con_espectros_largos(rapida, tmp_path):
    """Con más de 6000 puntos, el mensaje de la tabla no debe tapar el aviso."""
    app = rapida
    carpeta = tmp_path / 'medidas'
    carpeta.mkdir()
    (carpeta / 'largo.txt').write_text('\n'.join(f"{i}\t{i % 7}" for i in range(6001)))
    app.process_folder(str(carpeta))
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el mínimo')
    pulsar(app, 'Restar el valor de referencia')
    assert 'Faltan referencias' in app.status_var.get()


# ------------------------------------------------------------ Anclas

def test_empezar_a_elegir_anclas_con_algo_pendiente(rapida, tmp_path):
    """Lo escrito justo antes de «Elegir en la gráfica» no se aplica mientras se eligen."""
    app = rapida
    a, = cargar(app, tmp_path, 'crlf.txt')
    app._show_processing_options('uvvis')
    pulsar(app, 'Puntos de anclaje')
    app.anclas_var.set('400 402')
    pulsar(app, 'Elegir en la gráfica')
    if app._aplicar_pendiente is not None:
        esperar(app)
    assert app.plotter._al_elegir_ancla is not None
    assert not a['procesado']
    pulsar(app, 'Terminar')
    assert 'anclaje' in a['procesado']


def test_exportar_mientras_se_eligen_anclas(rapida, tmp_path, monkeypatch):
    """Sin pulsar «Terminar»: se apliquen o no las anclas, el Excel dice y contiene lo que se ve."""
    app = rapida
    a, = cargar(app, tmp_path, 'crlf.txt')
    app._show_processing_options('uvvis')
    pulsar(app, 'Puntos de anclaje')
    pulsar(app, 'Elegir en la gráfica')
    app._al_elegir_ancla('añadir', 400.0)
    app._al_elegir_ancla('añadir', 402.0)
    monkeypatch.setattr(app.ui.filedialog, 'asksaveasfilename', lambda **k: str(tmp_path / 'R.xlsx'))
    assert app._on_export() is True
    ws = openpyxl.load_workbook(tmp_path / 'R.xlsx')['Datos']
    assert [ws.cell(f, 2).value for f in range(4, 7)] == pytest.approx(visto(app, a), abs=1e-300)
    assert ws.cell(2, 1).value == (f"Procesado: {a['procesado']}" if a['procesado'] else 'Datos crudos')


def test_intro_en_los_campos(rapida, tmp_path, monkeypatch):
    app = rapida
    a, = cargar(app, tmp_path, 'crlf.txt')
    monkeypatch.setattr(app.ui, '_ESPERA_AL_ESCRIBIR', 60000)
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el valor de referencia')
    for v in app.uv_params['referencia'][1:]:
        v.set('401')
    entrada = controles(app.uv_params['referencia'][0], 'TEntry')[0]
    assert entrada.bind('<Return>') and entrada.bind('<KP_Enter>')
    app.root.deiconify()
    app.root.update()
    entrada.focus_force()
    entrada.event_generate('<Return>')
    app.root.update()
    assert 'x = 401' in a['procesado'] and app._aplicar_pendiente is None


# ------------------------------------------------------------ Exportación

@pytest.mark.parametrize('opcion', [o for o in UVVIS])
def test_lo_exportado_es_lo_que_se_ve(rapida, tmp_path, monkeypatch, opcion):
    app = rapida
    espectros = cargar(app, tmp_path, 'crlf.txt', 'espacios.asc', 'x_descendente.txt', 'tabulador_punto.txt')
    app._show_processing_options('uvvis')
    app.spectra_vars[espectros[1]['filename']].set(False)
    pulsar(app, 'Restar el mínimo')
    app.spectra_vars[espectros[1]['filename']].set(True)       # queda en crudo: mezcla
    app.spectra_vars[espectros[0]['filename']].set(False)      # conserva el mínimo
    pulsar(app, opcion)
    monkeypatch.setattr(app.ui, '_ESPERA_AL_ESCRIBIR', 60000)
    metodo = UVVIS[opcion]
    if metodo in app.uv_params:                                 # quedan pendientes al exportar
        _m, v1, v2 = app.uv_params[metodo]
        v1.set('400' if v2 is not None else '400 402')
        if v2 is not None:
            v2.set('402')
    else:
        app.spectra_vars[espectros[0]['filename']].set(True)
    salida = tmp_path / 'salida'
    salida.mkdir()
    monkeypatch.setattr(app.ui.filedialog, 'asksaveasfilename', lambda **k: str(salida / 'R.xlsx'))
    assert app._on_export() is True

    marcados = [s for s in app.loaded_spectra if app.spectra_vars[s['filename']].get()]
    libro = openpyxl.load_workbook(salida / 'R.xlsx')
    lineas = (salida / 'R_Origin.dat').read_text(encoding='utf-8-sig').split('\n')
    filas = [ln.rstrip('\r').split('\t') for ln in lineas if ln.strip('\r')]
    for i, s in enumerate(marcados):
        ws, col = libro['Datos'], i * 3 + 1
        n = len(s['dataframe'])
        assert ws.cell(1, col).value == s['filename']
        excel = [ws.cell(f, col + 1).value for f in range(4, 4 + n)]
        assert excel == pytest.approx(visto(app, s), rel=1e-14, abs=1e-300)
        assert ws.cell(4 + n, col + 1).value is None
        estado = f"Procesado: {s['procesado']}" if s['procesado'] else 'Datos crudos'
        assert ws.cell(2, col).value == estado
        crudos = libro['Datos crudos']
        assert [crudos.cell(f, col + 1).value for f in range(4, 4 + n)] == crudo(s)
        k = filas[0].index(s['filename'])
        assert filas[2][k].endswith(estado)
        assert [float(f[k].replace(',', '.')) for f in filas[3:3 + n]] == visto(app, s)
        assert all(f[k] == '' for f in filas[3 + n:])


def test_exportar_con_valor_pendiente_no_valido_no_exporta(rapida, tmp_path, monkeypatch):
    app = rapida
    a, = cargar(app, tmp_path, 'crlf.txt')
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el valor de referencia')
    for v in app.uv_params['referencia'][1:]:
        v.set('401')
    esperar(app)
    monkeypatch.setattr(app.ui, '_ESPERA_AL_ESCRIBIR', 60000)
    app.uv_params['referencia'][2].set('abc')
    monkeypatch.setattr(app.ui.filedialog, 'asksaveasfilename', lambda **k: str(tmp_path / 'R.xlsx'))
    assert app._on_export() is False
    # Decidido tras la revisión: avisa y no exporta, en vez de guardar los crudos.
    assert ventanas(app)[0][1][0] == 'Referencia no válida'
    assert not (tmp_path / 'R.xlsx').exists()
    assert crudo(a) == visto(app, a)


def test_sin_espectros_marcados_no_cambia_nada(rapida, tmp_path):
    app = rapida
    a, = cargar(app, tmp_path, 'crlf.txt')
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el mínimo')
    antes = visto(app, a)
    app.spectra_vars[a['filename']].set(False)
    pulsar(app, 'Restar el primer valor')
    assert visto(app, a) == antes and 'mínimo' in procesados(app)[0]
    assert 'Ningún espectro' in app.status_var.get() and ventanas(app) == []
