"""
Tests añadidos por el verificador.

Los que fallan documentan fallos encontrados (ver el informe del verificador);
no se marcan como xfail para que se vean.
"""
import pandas as pd
import pytest
from openpyxl import load_workbook

from conftest import fixture
from src.data_exporter import ErrorExportacion, export_to_excel, export_to_origin
from src.data_parser import Columna, espectros_desde_lectura, leer_archivo
from src.data_processor import describir_procesado, process_spectrum


def valores(res):
    return res.datos.values.tolist()


# ------------------------------------------------------------ Lectura: casos que ya funcionan

def test_csv_coma_con_enteros():
    res = leer_archivo(fixture('csv_coma_enteros.csv'))
    assert res.ok, res.error
    assert valores(res) == [[400, 1], [401, 2], [402, 3]]
    assert res.separador == 'coma'


def test_tabuladores_y_espacios_mezclados():
    res = leer_archivo(fixture('tab_y_espacios_mezclados.txt'))
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3], [403, 0.4]]
    assert res.avisos == []


def test_decimal_coma_con_separador_espacio():
    res = leer_archivo(fixture('decimal_coma_sep_espacio.txt'))
    assert valores(res) == [[400.5, 0.1], [401.5, 0.2], [402.5, 0.3]]
    assert res.decimal == ','


def test_utf16_con_bom():
    res = leer_archivo(fixture('utf16_bom.txt'))
    assert res.codificacion == 'UTF-16'
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3]]


def test_saltos_de_linea_cr_antiguos_de_mac():
    res = leer_archivo(fixture('cr_solo.txt'))
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3]]


def test_linea_con_campo_extra_no_se_pierde_en_silencio():
    res = leer_archivo(fixture('campos_distintos.txt'))
    leidas = {r[0] for r in valores(res)}
    perdidas = {400.0, 401.0, 402.0, 403.0} - leidas
    if perdidas:
        assert res.avisos, f"se pierden X={perdidas} sin aviso"


def test_celda_vacia_en_csv_se_avisa():
    res = leer_archivo(fixture('celda_vacia_csv.csv'))
    assert valores(res) == [[1, 2, 3], [3, 5, 6], [4, 7, 8]]
    assert any('líneas 3' in a for a in res.avisos), res.avisos


# ------------------------------------------------------------ Lectura: fallos encontrados

def test_linea_numerica_de_cabecera_pegada_a_los_datos():
    """'3 1' es un parámetro de cabecera, no un punto del espectro."""
    res = leer_archivo(fixture('cabecera_numerica_pegada.txt'))
    assert res.ok, res.error
    if [3.0, 1.0] in valores(res):
        assert res.avisos, "se ha añadido el punto (3, 1) al espectro sin ningún aviso"


def test_csv_con_campos_entre_comillas():
    res = leer_archivo(fixture('csv_comillas.csv'))
    assert res.ok, res.error
    assert valores(res) == [[400, 0.1], [401, 0.2], [402, 0.3]]
    assert [c.nombre for c in res.columnas] == ['nm', 'abs']


# ------------------------------------------------------------ Exportación

def _spec(nombre, xs, ys, x_col=Columna('X'), y_col=Columna('Y')):
    return {'filename': nombre, 'archivo': nombre, 'ruta': '/no/existe/' + nombre,
            'x_col': x_col, 'y_col': y_col,
            'dataframe': pd.DataFrame({'x': [float(v) for v in xs], 'y': [float(v) for v in ys]}),
            'processed_dataframe': None, 'procesado': '', 'ediciones': [], 'lectura': None}


def test_excel_no_convierte_textos_en_formulas(tmp_path):
    """Una línea de cabecera o un nombre de archivo que empieza por '=' debe quedar como texto."""
    res = leer_archivo(fixture('cabecera_formula.txt'))
    espectros = espectros_desde_lectura(res)
    espectros.append(_spec('=1+1.txt', [1, 2], [3, 4], x_col=Columna('=A1'), y_col=Columna('-B')))
    ruta = tmp_path / 'r.xlsx'
    export_to_excel(espectros, str(ruta))
    wb = load_workbook(ruta)
    formulas = [(ws.title, c.coordinate, c.value) for ws in wb for fila in ws.iter_rows()
                for c in fila if c.data_type == 'f']
    assert formulas == [], formulas


def test_origin_nombres_con_tabulador_comillas_y_saltos(tmp_path):
    a = _spec('a\tb "c"\nd.txt', [1, 2], [3, 4], x_col=Columna('Wave\tlength', 'n\tm'))
    ruta = tmp_path / 'r.dat'
    export_to_origin([a], str(ruta), decimal='.')
    texto = open(ruta, encoding='utf-8-sig', newline='').read()
    filas = texto.split('\r\n')[:-1]
    assert len(filas) == 5
    assert all(len(f.split('\t')) == 2 for f in filas)
    assert filas[3:] == ['1\t3', '2\t4']


def test_origin_valores_extremos_ida_y_vuelta(tmp_path):
    ys = [-0.0, 5e-324, 1.7976931348623157e308, -1e-300, 123456789012345678.0, 0.1 + 0.2]
    a = _spec('A', list(range(len(ys))), ys)
    for dec in (',', '.'):
        ruta = tmp_path / f'r{dec}.dat'
        export_to_origin([a], str(ruta), decimal=dec)
        filas = open(ruta, encoding='utf-8-sig').read().splitlines()[3:]
        vuelta = [float(f.split('\t')[1].replace(',', '.')) for f in filas]
        assert vuelta == ys


def test_excel_valores_extremos_ida_y_vuelta(tmp_path):
    """
    openpyxl escribe 16 cifras significativas (Excel muestra 15). Se exige que
    el valor releído sea exactamente el redondeo a 16 cifras, sin más pérdida.
    El archivo de Origin sí conserva todas las cifras (test de Origin).
    """
    ys = [-1e-300, 0.1 + 0.2, 123456789.123456789, 9.98e307, 2.3e-308]
    a = _spec('A', list(range(len(ys))), ys)
    ruta = tmp_path / 'r.xlsx'
    export_to_excel([a], str(ruta))
    ws = load_workbook(ruta)['Datos']
    vuelta = [ws.cell(row=4 + i, column=2).value for i in range(len(ys))]
    assert vuelta == [float('%.16g' % y) for y in ys]


@pytest.mark.parametrize('valor', [5e-324, 1.7976931348623157e308, -1e308])
def test_excel_rechaza_valores_fuera_de_rango(tmp_path, valor):
    """Excel no admite subnormales ni valores > ~1e308: error claro, no celda cambiada."""
    a = _spec('A', [1, 2], [1, valor])
    with pytest.raises(ErrorExportacion):
        export_to_excel([a], str(tmp_path / 'r.xlsx'))
    assert not (tmp_path / 'r.xlsx').exists()


def test_excel_no_pierde_infinitos_en_silencio(tmp_path):
    """Un inf (p. ej. tras una edición manual 'inf') desaparece del Excel sin aviso."""
    a = _spec('A', [1, 2, 3], [1, float('inf'), 3])
    ruta = tmp_path / 'r.xlsx'
    try:
        export_to_excel([a], str(ruta))
    except Exception:
        return   # rechazarlo con un error también es aceptable
    ws = load_workbook(ruta)['Datos']
    assert ws.cell(row=5, column=2).value is not None, "el punto con inf ha quedado vacío sin aviso"


# ------------------------------------------------------------ Procesado

def test_procesado_no_genera_nan_con_datos_validos():
    df = pd.DataFrame({'x': [float(i) for i in range(20)], 'y': [float((i - 10) ** 2) for i in range(20)]})
    for pasos in ({'method': 'min'}, {'method': 'moving_average', 'params': {'window': 5}},
                  {'method': 'savgol', 'params': {'window': 7, 'order': 2}},
                  {'method': 'airpls', 'params': {'lam': 1e3, 'p': 0.01}},
                  {'normalize': True}):
        out = process_spectrum(df, pasos)
        assert not out['y'].isna().any(), pasos
        assert out['x'].tolist() == df['x'].tolist(), pasos
        assert len(out) == len(df)


def test_descripcion_no_dice_normalizado_si_no_se_normalizo():
    """
    Con todos los valores <= 0 no se puede normalizar. Antes se saltaba en
    silencio y la descripción decía "normalizado"; ahora es un error explícito
    y la interfaz deja ese espectro sin procesar y lo avisa.
    """
    from src.data_processor import ErrorProcesado
    df = pd.DataFrame({'x': [1.0, 2.0, 3.0], 'y': [-1.0, -2.0, -3.0]})
    with pytest.raises(ErrorProcesado):
        process_spectrum(df, {'normalize': True})


# ------------------------------------------------------------ Interfaz

@pytest.fixture
def app(monkeypatch):
    tk = pytest.importorskip('tkinter')  # noqa: F841
    try:
        from tkinterdnd2 import TkinterDnD
        root = TkinterDnD.Tk()
    except Exception as e:
        pytest.skip(f"No se puede abrir Tk: {e}")
    root.withdraw()
    import src.ui as ui
    mensajes = []
    for nombre in ('showinfo', 'showwarning', 'showerror'):
        monkeypatch.setattr(ui.messagebox, nombre, lambda *a, _n=nombre, **k: mensajes.append((_n, a)))
    aplicacion = ui.MainAppWindow(root)
    monkeypatch.setattr(aplicacion, '_mostrar_informe_lectura', lambda *a, **k: None)
    aplicacion.mensajes = mensajes
    yield aplicacion
    root.destroy()


def _cargar(app, tmp_path, contenido, nombre='m.txt'):
    carpeta = tmp_path / 'medidas'
    carpeta.mkdir()
    (carpeta / nombre).write_text(contenido)
    app.process_folder(str(carpeta))
    esp = app.loaded_spectra[0]
    app.table_spectrum_var.set(esp['filename'])
    app._refresh_data_table()
    return esp


def test_aceptar_la_celda_sin_cambiarla_no_modifica_el_valor(app, tmp_path):
    """Doble clic y salir de la celda (FocusOut) vuelve a guardar el texto mostrado (.10g)."""
    esp = _cargar(app, tmp_path, "400 0.123456789012345\n401 0.2\n402 0.3\n")
    fila = app.data_table.get_children()[0]
    texto_mostrado = app.data_table.set(fila, '#2')
    app._commit_table_edit(fila, '#2', texto_mostrado)
    df = esp['processed_dataframe'] if esp['processed_dataframe'] is not None else esp['dataframe']
    assert df['y'].iloc[0] == 0.123456789012345
    assert esp['ediciones'] == []


@pytest.mark.parametrize('texto', ['nan', 'inf', '-inf', 'NaN'])
def test_edicion_rechaza_nan_e_inf(app, tmp_path, texto):
    esp = _cargar(app, tmp_path, "400 0.1\n401 0.2\n402 0.3\n")
    fila = app.data_table.get_children()[1]
    app._commit_table_edit(fila, '#2', texto)
    df = esp['processed_dataframe'] if esp['processed_dataframe'] is not None else esp['dataframe']
    v = df['y'].iloc[1]
    assert v == v and abs(v) != float('inf'), f"se ha aceptado {texto!r} como valor"


def test_savgol_con_ventana_mayor_que_el_espectro_no_rompe(app, tmp_path):
    _cargar(app, tmp_path, "400 0.1\n401 0.2\n402 0.3\n403 0.2\n")
    app.current_exp_type = None
    app._show_processing_options('lumi')
    app.lumi_normalize.set(False)
    app.smoothing_method.set('savgol')
    app.sg_window.set(11)
    app.sg_order.set(2)
    app._on_apply_processing()   # no debe lanzar; debe avisar
    assert app.mensajes, "no se ha avisado al usuario"
