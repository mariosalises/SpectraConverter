"""
Tamaño en Windows: la interfaz crece con la escala de la pantalla (125 %,
150 %…) y nunca se sale de ella. En macOS no cambia nada.
"""
import sys
import types

import pytest

from src import tema


class _Raiz:
    def __init__(self, ppp, ancho=1920, alto=1080):
        self.ppp, self.ancho, self.alto = ppp, ancho, alto

    def winfo_fpixels(self, _distancia):
        return float(self.ppp)

    def winfo_screenwidth(self):
        return self.ancho

    def winfo_screenheight(self):
        return self.alto


@pytest.mark.parametrize('ppp,esperada', [(96, 1.0), (120, 1.25), (144, 1.5), (192, 2.0), (72, 1.0)])
def test_escala_en_windows(monkeypatch, ppp, esperada):
    monkeypatch.setattr(sys, 'platform', 'win32')
    assert tema.escala(_Raiz(ppp)) == pytest.approx(esperada)


def test_en_mac_no_se_escala(monkeypatch):
    monkeypatch.setattr(sys, 'platform', 'darwin')
    assert tema.escala(_Raiz(144)) == 1.0


def test_ventana_escalada_y_dentro_de_la_pantalla(monkeypatch):
    from src.ui import MainAppWindow
    monkeypatch.setattr(sys, 'platform', 'win32')
    v = types.SimpleNamespace(root=_Raiz(144), escala=1.5)
    for nombre in ('_px', '_minimo', '_tamano'):
        setattr(v, nombre, types.MethodType(getattr(MainAppWindow, nombre), v))
    assert v._px(370) == 555
    # 1240x760 al 150 % no cabe en 1920x1080: se limita a la pantalla.
    assert v._tamano(1240, 760) == "1728x918"
    assert v._tamano(820, 600) == "1230x900"
