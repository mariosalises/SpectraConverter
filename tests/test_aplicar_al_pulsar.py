"""Las opciones de procesado se aplican al pulsarlas, sin botón «Aplicar»."""

import time

import pytest

from test_ui_humo import app, copiar  # noqa: F401  (fixture)


def controles(padre, clase):
    pila, salida = [padre], []
    while pila:
        w = pila.pop(0)
        pila.extend(w.winfo_children())
        if w.winfo_class() == clase:
            salida.append(w)
    return salida


def pulsar(app, texto):
    marco = app.processing_frame
    for clase in ('TRadiobutton', 'TCheckbutton', 'TButton'):
        for w in controles(marco, clase):
            if w.cget('text') == texto:
                w.invoke()
                return
    raise AssertionError(f"No existe «{texto}»")


def esperar(app):
    limite = time.time() + 5
    while app._aplicar_pendiente is not None and time.time() < limite:
        app.root.update()
    assert app._aplicar_pendiente is None


@pytest.fixture
def cargada(app, tmp_path, monkeypatch):
    monkeypatch.setattr(app.ui, '_ESPERA_AL_ESCRIBIR', 1)
    app.process_folder(str(copiar(tmp_path, 'crlf.txt', 'espacios.asc')))
    app.mensajes.clear()
    return app


def procesados(app):
    return [s['procesado'] for s in app.loaded_spectra]


def ventanas(app):
    return [m for m in app.mensajes if m[0] != 'informe']


def test_pulsar_aplica_y_cambia_de_metodo(cargada):
    app = cargada
    assert 'Aplicar' not in [b.cget('text') for b in controles(app.processing_frame, 'TButton')]
    app._show_processing_options('uvvis')
    assert not any(procesados(app))                      # abrir las opciones no toca nada
    pulsar(app, 'Restar el primer valor')
    for s in app.loaded_spectra:
        crudo = s['dataframe']['y']
        assert s['processed_dataframe']['y'].tolist() == (crudo - crudo.iloc[0]).tolist()
    assert app.current_plot_uses_processed and app.processing_applied
    pulsar(app, 'Restar el mínimo')                      # parte del crudo, no se acumula
    for s in app.loaded_spectra:
        crudo = s['dataframe']['y']
        assert s['processed_dataframe']['y'].tolist() == (crudo - crudo.min()).tolist()
    pulsar(app, 'Sin corrección')
    assert not any(procesados(app)) and not app.current_plot_uses_processed
    assert ventanas(app) == []


def test_restablecer_quita_tambien_la_opcion(cargada):
    app = cargada
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el mínimo')
    pulsar(app, 'Restablecer')
    assert app.baseline_method.get() == 'none' and not any(procesados(app))
    app._show_processing_options('lumi')
    pulsar(app, 'Normalizar al máximo (0 a 1)')
    pulsar(app, 'Promedio Móvil')
    assert 'normalizado' in procesados(app)[0] and 'media móvil' in procesados(app)[0]
    pulsar(app, 'Restablecer')
    assert not app.lumi_normalize.get() and app.smoothing_method.get() == 'none'
    assert not any(procesados(app))


def test_valores_se_aplican_al_escribir_sin_ventanas(cargada):
    app = cargada
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el mínimo')
    pulsar(app, 'Restar el valor de referencia')         # faltan valores: crudo, no el mínimo de antes
    assert not any(procesados(app)) and 'Faltan referencias' in app.status_var.get()
    _marco, v1, v2 = app.uv_params['referencia']
    v1.set('400')
    esperar(app)
    assert not any(procesados(app))
    v2.set('401')
    esperar(app)
    assert all('400' in p and '401' in p for p in procesados(app))
    v2.set('4')                                          # a medio escribir: fuera de los datos
    esperar(app)
    assert not any(procesados(app)) and 'fuera de los datos' in app.status_var.get()
    assert ventanas(app) == []
    app._on_apply_processing()                           # Intro sí avisa con una ventana
    assert ventanas(app)[-1][0] == 'showwarning'


def test_solo_afecta_a_los_marcados(cargada):
    app = cargada
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el mínimo')
    primero, segundo = app.loaded_spectra
    app.spectra_vars[primero['filename']].set(False)
    pulsar(app, 'Sin corrección')
    assert primero['procesado'] and not segundo['procesado']
    assert app.current_plot_uses_processed               # todavía queda uno procesado


def test_no_perder_ediciones_vuelve_a_la_opcion_anterior(cargada, monkeypatch):
    app = cargada
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el mínimo')
    s = app.loaded_spectra[0]
    s['processed_dataframe'].iloc[0, 1] = 9.0
    s['ediciones'] = ['Punto 1']
    monkeypatch.setattr(app.ui.messagebox, 'askyesno', lambda *a, **k: False)
    for opcion in ('Restar el primer valor', 'Sin corrección'):
        pulsar(app, opcion)
        assert app.baseline_method.get() == 'min'
        assert s['processed_dataframe'].iloc[0, 1] == 9.0 and s['ediciones'] == ['Punto 1']


def test_anclas_se_aplican_al_terminar(cargada):
    app = cargada
    app._show_processing_options('uvvis')
    pulsar(app, 'Puntos de anclaje')
    pulsar(app, 'Elegir en la gráfica')
    app._al_elegir_ancla('añadir', 400.0)
    app._al_elegir_ancla('añadir', 402.0)
    assert app._aplicar_pendiente is None and not any(procesados(app))
    pulsar(app, 'Terminar')
    assert all('anclaje' in p for p in procesados(app))


def test_exportar_usa_lo_recien_escrito(cargada, tmp_path, monkeypatch):
    app = cargada
    monkeypatch.setattr(app.ui, '_ESPERA_AL_ESCRIBIR', 60000)
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el valor de referencia')
    for v in app.uv_params['referencia'][1:]:
        v.set('401')
    monkeypatch.setattr(app.ui.filedialog, 'asksaveasfilename', lambda **k: '')
    app._on_export()
    assert all('401' in p for p in procesados(app))


def test_cambiar_de_tipo_cancela_lo_pendiente(cargada, monkeypatch):
    app = cargada
    monkeypatch.setattr(app.ui, '_ESPERA_AL_ESCRIBIR', 60000)
    app._show_processing_options('uvvis')
    app.uv_params['referencia'][1].set('401')
    assert app._aplicar_pendiente is not None
    app._show_processing_options('lumi')
    assert app._aplicar_pendiente is None


def test_exportar_con_valor_no_valido_se_detiene(cargada, monkeypatch):
    app = cargada
    monkeypatch.setattr(app.ui, '_ESPERA_AL_ESCRIBIR', 60000)
    monkeypatch.setattr(app.ui.filedialog, 'asksaveasfilename', lambda **k: pytest.fail('no debe exportar'))
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el valor de referencia')
    app.uv_params['referencia'][1].set('abc')
    assert app._on_export() is False
    assert ventanas(app)[-1][0] == 'showwarning'


def test_exportar_sin_pulsar_terminar_aplica_las_anclas(cargada, monkeypatch):
    app = cargada
    monkeypatch.setattr(app.ui.filedialog, 'asksaveasfilename', lambda **k: '')
    app._show_processing_options('uvvis')
    pulsar(app, 'Puntos de anclaje')
    pulsar(app, 'Elegir en la gráfica')
    app._al_elegir_ancla('añadir', 400.0)
    app._al_elegir_ancla('añadir', 402.0)
    app._on_export()
    assert all('anclaje' in p for p in procesados(app))
    assert app.plotter._al_elegir_ancla is None


def test_cerrar_aplica_lo_pendiente_y_pregunta(cargada, monkeypatch):
    app = cargada
    monkeypatch.setattr(app.ui, '_ESPERA_AL_ESCRIBIR', 60000)
    preguntas = []
    monkeypatch.setattr(app.ui.messagebox, 'askyesnocancel', lambda *a, **k: preguntas.append(a))   # Cancelar
    app._show_processing_options('uvvis')
    pulsar(app, 'Restar el valor de referencia')
    for v in app.uv_params['referencia'][1:]:
        v.set('401')
    app._on_closing()
    assert preguntas and app.root.winfo_exists()
