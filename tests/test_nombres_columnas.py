"""Nombres de las columnas (por tipo de experimento o escritos a mano) y elegir qué exportar."""

import os
import tkinter as tk

import pytest
from openpyxl import load_workbook

from src import data_exporter, nombres_columnas
from src.data_parser import Columna
from test_ui_humo import app, copiar  # noqa: F401  (fixture)


def pulsar(ventana, texto):
    for w in ventana.winfo_children()[0].winfo_children()[-1].winfo_children():
        if w.cget('text') == texto:
            w.invoke()
            return
    raise AssertionError(texto)


def test_prioridad_usuario_experimento_archivo():
    spec = {'x_col': Columna('nm'), 'y_col': Columna('Abs')}
    assert nombres_columnas.efectivas(spec) == (Columna('nm'), Columna('Abs'))
    assert nombres_columnas.efectivas(spec, 'uvvis') == (Columna('Wavelength', 'nm'), Columna('Absorbance', 'a.u.'))
    assert nombres_columnas.efectivas(spec, 'lumi')[1] == Columna('Intensity', 'a.u.')
    propio = {'y': Columna('ε', 'M-1 cm-1')}
    assert nombres_columnas.efectivas(spec, 'uvvis', propio) == (Columna('Wavelength', 'nm'), Columna('ε', 'M-1 cm-1'))
    copia = nombres_columnas.aplicar([spec], 'uvvis')[0]
    assert copia['x_col_archivo'] == Columna('nm') and spec['x_col'] == Columna('nm')   # el original no cambia


def test_texto_no_valido():
    assert nombres_columnas.texto_valido('a\tb') and nombres_columnas.texto_valido('a\nb')
    assert nombres_columnas.texto_valido('Absorbance') is None


def test_rutas_segun_formatos(tmp_path):
    base = str(tmp_path / 'R.xlsx')
    assert data_exporter.rutas_de_salida(base) == {'excel': str(tmp_path / 'R.xlsx'),
                                                   'origin': str(tmp_path / 'R_Origin.dat')}
    assert data_exporter.rutas_de_salida(base, ('excel',)) == {'excel': str(tmp_path / 'R.xlsx')}
    assert data_exporter.rutas_de_salida(str(tmp_path / 'R.dat'), ('origin',)) == {'origin': str(tmp_path / 'R.dat')}


def test_nombres_en_tabla_grafica_y_exportacion(app, tmp_path, monkeypatch):
    app.process_folder(str(copiar(tmp_path, 'crlf.txt')))
    assert app.data_table.heading('x')['text'] == 'Columna 1'
    app._show_processing_options('uvvis')
    assert app.data_table.heading('x')['text'] == 'Wavelength (nm)'
    assert app.data_table.heading('y')['text'] == 'Absorbance (a.u.)'
    assert (app.plotter.ax.get_xlabel(), app.plotter.ax.get_ylabel()) == ('Wavelength (nm)', 'Absorbance (a.u.)')
    app._show_processing_options('lumi')
    assert app.plotter.ax.get_ylabel() == 'Intensity (a.u.)'
    app._show_processing_options('lumi')                 # quitar el tipo: vuelven los del archivo
    assert app.data_table.heading('y')['text'] == 'Columna 2'
    app._show_processing_options('uvvis')

    # Editar a mano: se impone al del experimento y se exporta.
    ventana = app._editar_nombres_columnas()
    entradas = [w for w in ventana.winfo_children()[0].winfo_children() if w.winfo_class() == 'TEntry']
    entradas[2].delete(0, tk.END)
    entradas[2].insert(0, 'Abs')
    pulsar(ventana, 'Aceptar')
    assert app.nombres_usuario == {'y': Columna('Abs', 'a.u.')}
    assert app.data_table.heading('y')['text'] == 'Abs (a.u.)'

    # Solo Excel: no se crea el archivo de Origin.
    salida = tmp_path / 'salida'
    salida.mkdir()
    app.exportar_formatos = ('excel',)
    monkeypatch.setattr(app.ui.filedialog, 'asksaveasfilename', lambda **k: str(salida / 'R.xlsx'))
    assert app._on_export() is True
    assert sorted(os.listdir(salida)) == ['R.xlsx']
    wb = load_workbook(str(salida / 'R.xlsx'))
    assert [wb['Datos'].cell(3, 1).value, wb['Datos'].cell(3, 2).value] == ['Wavelength (nm)', 'Abs (a.u.)']
    lectura = {wb['Lectura y metadatos'].cell(f, 1).value: wb['Lectura y metadatos'].cell(f, 2).value
               for f in range(1, 30)}
    assert lectura['Columna X en el archivo'] == 'Columna 1'

    # Solo Origin: un único archivo con el nombre elegido.
    app.exportar_formatos = ('origin',)
    monkeypatch.setattr(app.ui.filedialog, 'asksaveasfilename', lambda **k: str(salida / 'O.dat'))
    assert app._on_export() is True
    assert sorted(os.listdir(salida)) == ['O.dat', 'R.xlsx']
    with open(salida / 'O.dat', encoding='utf-8-sig') as f:
        nombres, unidades = f.readline().rstrip('\r\n').split('\t'), f.readline().rstrip('\r\n').split('\t')
    assert nombres[0] == 'Wavelength' and unidades == ['nm', 'a.u.']

    # Restaurar en el diálogo devuelve los del experimento.
    ventana = app._editar_nombres_columnas()
    pulsar(ventana, 'Restaurar')
    pulsar(ventana, 'Aceptar')
    assert app.nombres_usuario == {}


def test_dialogo_de_exportacion_elige_formato(app, tmp_path):
    app.process_folder(str(copiar(tmp_path, 'crlf.txt')))

    def elegir():
        ventana = [w for w in app.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
        marco = ventana.winfo_children()[0]
        radios = [w for w in marco.winfo_children() if w.winfo_class() == 'TRadiobutton']
        radios[1].invoke()                               # Solo Excel
        assert radios[3].instate(['disabled'])           # el decimal no aplica
        for w in marco.winfo_children()[-1].winfo_children():
            if w.cget('text') == 'Aceptar':
                w.invoke()

    app.root.after(50, elegir)
    assert app.ui.MainAppWindow._preguntar_decimal_origin(app) == ','
    assert app.exportar_formatos == ('excel',)
