import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

FIXTURES = os.path.join(RAIZ, 'tests', 'fixtures', 'sinteticos')


def fixture(nombre):
    return os.path.join(FIXTURES, nombre)
