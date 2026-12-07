# spectraconverter_v4/src/actualizacion_ui.py
"""
Actualizaciones desde la ventana: comprobar al arrancar (en silencio si
falla), «Ayuda > Buscar actualizaciones…», descarga en segundo plano con el
progreso en la barra de estado e instalación al cerrar o al reiniciar.

El trabajo de red va en un hilo; los resultados vuelven al hilo de Tk por una
cola que se revisa con after (Tk no se puede tocar desde otro hilo).
"""

import os
import queue
import threading
from tkinter import messagebox

from . import actualizador as act


class GestorActualizaciones:
    def __init__(self, root, version, avisar_estado=None, fabrica=None):
        """
        avisar_estado(texto): para la barra de estado.
        fabrica(version): crea el Actualizador (para los tests).
        """
        self.root = root
        self.version = version
        self.avisar_estado = avisar_estado or (lambda _t: None)
        self.fabrica = fabrica or (lambda v: act.Actualizador(v))
        self.actualizador = None
        self.ocupado = False
        self.reiniciar_al_salir = False
        self._cola = queue.Queue()

    # ------------------------------------------------------------ Estado

    @property
    def lista(self):
        return self.actualizador is not None and self.actualizador.lista_para_instalar is not None

    def disponible(self):
        return act.empaquetado() and act.sistema() is not None

    # ------------------------------------------------------------ Hilos

    def _en_hilo(self, trabajo, al_terminar):
        """trabajo() en otro hilo; al_terminar(resultado, error) en el de Tk."""
        self.ocupado = True

        def correr():
            try:
                self._cola.put((al_terminar, trabajo(), None))
            except Exception as e:   # noqa: BLE001 — se informa al usuario
                self._cola.put((al_terminar, None, e))

        threading.Thread(target=correr, daemon=True).start()
        self.root.after(100, self._revisar_cola)

    def _revisar_cola(self):
        try:
            mensaje = self._cola.get_nowait()
        except queue.Empty:
            if self.ocupado:
                self.root.after(100, self._revisar_cola)
            return
        if callable(mensaje):         # progreso
            mensaje()
            self.root.after(100, self._revisar_cola)
            return
        al_terminar, resultado, error = mensaje
        self.ocupado = False
        al_terminar(resultado, error)

    # ------------------------------------------------------------ Comprobar

    def comprobar(self, manual=False):
        if self.ocupado:
            if manual:
                messagebox.showinfo("Actualizaciones", "Ya se está buscando o descargando una actualización.")
            return
        if self.lista:
            if manual:
                self._ofrecer_reinicio()
            return
        if not self.disponible():
            if manual:
                messagebox.showinfo("Actualizaciones",
                                    "Las actualizaciones automáticas solo funcionan en la versión instalada "
                                    "del programa (no al ejecutarlo desde el código).")
            return
        try:
            self.actualizador = self.fabrica(self.version)
        except act.ErrorActualizacion as e:
            if manual:
                messagebox.showwarning("Actualizaciones", str(e))
            return
        if manual:
            self.avisar_estado("Buscando actualizaciones…")
        self._en_hilo(self.actualizador.comprobar, lambda r, e: self._comprobado(r, e, manual))

    def _comprobado(self, nueva, error, manual):
        if error is not None:
            if manual:
                self.avisar_estado("No se pudo comprobar si hay actualizaciones.")
                messagebox.showwarning("Actualizaciones", f"{error}\n\nComprueba la conexión a internet.")
            else:
                print(f"Aviso: no se pudo comprobar si hay actualizaciones: {error}")
            return
        if not nueva:
            if manual:
                self.avisar_estado(f"Tienes la última versión ({self.version}).")
                messagebox.showinfo("Actualizaciones", f"Tienes la última versión ({self.version}).")
            return
        problema = self.actualizador.problema_de_permisos()
        if problema:
            messagebox.showwarning("Actualización disponible",
                                   f"Hay una versión nueva ({nueva}), pero no se puede instalar sola:\n\n{problema}")
            return
        if messagebox.askyesno(
                "Actualización disponible",
                f"Hay una versión nueva de Spectra Converter: {nueva} (tienes la {self.version}).\n\n"
                "¿Descargarla ahora? Puedes seguir trabajando mientras tanto; se instala al cerrar "
                "el programa."):
            self._descargar()

    # ------------------------------------------------------------ Descargar

    def _descargar(self):
        nueva = self.actualizador.nueva_version
        self.avisar_estado(f"Descargando la versión {nueva}…")
        ultimo = [-1]

        def progreso(hecho, total):
            pct = int(hecho * 100 / total) if total else 0
            if pct != ultimo[0]:
                ultimo[0] = pct
                self._cola.put(lambda: self.avisar_estado(f"Descargando la versión {nueva}: {pct} %"))

        self._en_hilo(lambda: self.actualizador.descargar(progreso), self._descargado)

    def _descargado(self, _carpeta, error):
        if error is not None:
            self.avisar_estado("No se pudo descargar la actualización.")
            messagebox.showwarning("Actualizaciones", str(error))
            return
        self.avisar_estado(f"Versión {self.actualizador.nueva_version} descargada: se instalará al cerrar.")
        self._ofrecer_reinicio()

    def _ofrecer_reinicio(self):
        if messagebox.askyesno(
                "Actualización lista",
                f"La versión {self.actualizador.nueva_version} está descargada.\n\n"
                "¿Reiniciar ahora para instalarla? Si no, se instalará cuando cierres el programa."):
            self.reiniciar_al_salir = True
            self.root.event_generate('<<SalirParaActualizar>>')

    # ------------------------------------------------------------ Instalar

    def antes_de_salir(self):
        """
        Lo llama la ventana justo antes de cerrarse. Si hay una versión
        descargada, deja lanzado el script que la instala.
        """
        if not self.lista:
            return
        try:
            self.actualizador.instalar_al_salir(pid=os.getpid(), reabrir=self.reiniciar_al_salir)
        except Exception as e:   # noqa: BLE001 — no debe impedir cerrar
            messagebox.showwarning("Actualizaciones", f"No se ha podido instalar la actualización:\n\n{e}")
