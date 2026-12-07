# spectraconverter_v4/src/nombre_mac.py
"""
Nombre de la aplicación en la barra de menús de macOS.

Sin empaquetar (venv/bin/python main.py) macOS muestra «Python», porque el
proceso es el intérprete. Antes de crear la ventana se cambia, solo en
memoria, el nombre del proceso y el CFBundleName. Se usa ctypes para no
añadir dependencias. Empaquetada como .app no hace falta: el nombre sale de
su Info.plist. Si algo falla, no pasa nada: se queda «Python».
"""

import ctypes
import ctypes.util
import sys


def poner_nombre(nombre):
    if sys.platform != 'darwin' or getattr(sys, 'frozen', False):
        return False
    try:
        objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library('objc'))
        ctypes.cdll.LoadLibrary(ctypes.util.find_library('Foundation'))
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.objc_getClass.argtypes = [ctypes.c_char_p]
        objc.sel_registerName.restype = ctypes.c_void_p
        objc.sel_registerName.argtypes = [ctypes.c_char_p]
        dir_envio = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value
        vp = ctypes.c_void_p
        # objc_msgSend necesita el prototipo exacto de cada llamada (arm64).
        enviar0 = ctypes.CFUNCTYPE(vp, vp, vp)(dir_envio)
        enviar_texto = ctypes.CFUNCTYPE(vp, vp, vp, ctypes.c_char_p)(dir_envio)
        enviar1 = ctypes.CFUNCTYPE(vp, vp, vp, vp)(dir_envio)
        enviar_bool = ctypes.CFUNCTYPE(ctypes.c_bool, vp, vp, vp)(dir_envio)
        enviar2 = ctypes.CFUNCTYPE(vp, vp, vp, vp, vp)(dir_envio)
        objc.object_getClassName.restype = ctypes.c_char_p
        objc.object_getClassName.argtypes = [vp]
        clase, sel = objc.objc_getClass, objc.sel_registerName

        texto = enviar_texto(clase(b'NSString'), sel(b'stringWithUTF8String:'), nombre.encode('utf-8'))
        clave = enviar_texto(clase(b'NSString'), sel(b'stringWithUTF8String:'), b'CFBundleName')

        proceso = enviar0(clase(b'NSProcessInfo'), sel(b'processInfo'))
        enviar1(proceso, sel(b'setProcessName:'), texto)

        paquete = enviar0(clase(b'NSBundle'), sel(b'mainBundle'))
        for metodo in (b'localizedInfoDictionary', b'infoDictionary'):
            info = enviar0(paquete, sel(metodo))
            # Solo si es un diccionario mutable de verdad: en uno inmutable,
            # setObject:forKey: lanza una excepción que cierra el proceso.
            if info and objc.object_getClassName(info) == b'__NSDictionaryM' \
                    and enviar_bool(info, sel(b'respondsToSelector:'), sel(b'setObject:forKey:')):
                enviar2(info, sel(b'setObject:forKey:'), texto, clave)
        return True
    except Exception:
        return False
