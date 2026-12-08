# SpectraConverter

Aplicación de escritorio (Python + Tkinter) para un laboratorio de fotoquímica.
Lee los archivos que generan los equipos de medida, muestra una vista previa
de los resultados y los exporta para analizarlos.

Responde y escribe la documentación y los comentarios en español.

## Normas que no se negocian

1. **Nunca modificar, mover, renombrar ni borrar archivos de medidas del usuario.**
   Los archivos de entrada se abren solo en lectura. Todo lo que genere el
   programa (o tú) va a una carpeta de salida distinta y nunca sobrescribe un
   archivo existente sin preguntar. Esto vale también para el código del
   programa: ninguna función debe escribir sobre un archivo de entrada.
2. **Nunca inventar datos sin decirlo.** Nada de interpolar, extrapolar,
   rellenar con ceros ni recortar en silencio. Si hace falta alinear espectros
   con rejillas distintas, tiene que ser una opción explícita, avisada en la
   interfaz y anotada en el archivo exportado.
   - Resuelto: la antigua `export_to_scidavis` interpolaba y rellenaba con
     ceros; se ha sustituido por `export_to_origin`, que no lo hace.
3. **Nunca leer, usar ni subir las claves de `keystore/`.** Son las claves
   privadas de firma de tufup. La carpeta está en `.gitignore` y así debe
   seguir. Generar claves o firmar releases lo hace solo el usuario.
4. **Commits**: autor único, Mario <mesanchezalises@gmail.com>. No añadir
   `Co-Authored-By`, "Generated with" ni ninguna otra mención a Claude en
   commits ni en PRs.
5. **Ramas**: el trabajo activo está en `work`; `main` está desactualizada.
   No hacer push directo a `main` ni push forzado. Cambios grandes, en una
   rama propia y con PR hacia `work`.
6. En lo científico, si no sabes algo (un formato de archivo, un cálculo de
   un protocolo), dilo y pregunta. No supongas valores, constantes ni
   fórmulas.

## Objetivos del programa

### Fase 1: leer, previsualizar y exportar
- Leer archivos de texto de equipos de laboratorio: ASCII/.txt/.asc, .csv
  y similares, con cabeceras variables, separadores distintos (espacios,
  tabuladores, comas, punto y coma) y decimal con punto o coma.
- Conservar los metadatos de la cabecera cuando existan (equipo, fecha,
  parámetros de medida), no solo las columnas numéricas.
- Vista previa en el programa (gráfica + tabla).
- Exportar a **Excel** (.xlsx, con openpyxl).
- Exportar para **Origin** (el usuario lo usa en Windows):
  - Siempre: un texto delimitado que Origin importe bien, con nombre largo,
    unidades y comentarios en las primeras filas de cabecera.
  - Opcional, solo en Windows con Origin instalado: crear el proyecto
    directamente con el paquete `originpro`. Debe ser una dependencia
    opcional; si no está, el programa funciona igual sin esa opción.
  - Antes de implementarlo, comprueba en la documentación de OriginLab lo que
    hace falta. No lo des por supuesto.

### Fase 2: plantillas de análisis automáticas
El usuario hace determinaciones con protocolos fijos (oxígeno singlete,
superóxido, etc.) y analiza los resultados en plantillas de Excel propias.
El objetivo es que el programa rellene esas plantillas a partir de los
archivos de medida.

- Las plantillas son del usuario: pídelas. No inventes su estructura. Cada
  protocolo debe describirse en un archivo de configuración legible (qué
  medidas espera, en qué orden y en qué celdas o hojas van) y no estar
  escrito a fuego en el código.
- Usa siempre una **copia** de la plantilla. La plantilla original no se toca.
- **Capa de validación antes de rellenar.** Las series no siempre están
  completas: hay medidas repetidas por errores, medidas que faltan o que
  sobran. El programa debe:
  - emparejar archivos con las medidas que espera el protocolo (por nombre,
    metadatos u orden temporal) y mostrar el resultado de ese emparejamiento;
  - marcar duplicados, faltantes y archivos sospechosos (vacíos, rango
    distinto, saturación, etc.) y proponer cuáles usar;
  - dejar que **el usuario confirme o cambie la selección** antes de generar
    nada. El programa propone; el usuario decide;
  - guardar un registro de la selección (qué archivos se usaron, cuáles se
    descartaron y por qué) junto al Excel generado.
- No hagas cálculos científicos de un protocolo sin que el usuario haya
  confirmado las fórmulas.

## Estructura actual

- `main.py`: arranque, pantalla de carga y comprobación de actualizaciones (tufup).
- `src/ui.py`: interfaz principal (Tkinter + tkinterdnd2).
- `src/data_parser.py`: lectura de archivos (`.txt`, `.asc`, `.csv`, `.tsv`).
  `leer_archivo` detecta codificación, separador, decimal, bloque de datos,
  nombres/unidades de columna y metadatos de cabecera, y devuelve avisos de
  todo lo que no se ha leído. `espectros_desde_lectura` crea un espectro por
  columna Y. Internamente las columnas de cada espectro se llaman `x` e `y`.
- `src/data_processor.py`: suavizado (media móvil, Savitzky-Golay) y línea
  base (mínimo, airPLS en `src/pybaselines_local.py`).
- `src/data_plotter.py`: gráficas (matplotlib).
- `src/data_exporter.py`: exportación a Excel (datos, datos crudos y hoja de
  lectura/metadatos) y a texto tabulado para Origin (`_Origin.dat`: filas 1-3
  = nombre largo, unidades, comentarios; X común o pares X Y; sin interpolar).
  Nunca sobrescribe sin permiso ni escribe sobre archivos de entrada.
  `originpro` sigue pendiente.
- Actualizaciones (tufup), ver «Actualizaciones y releases» más abajo:
  `src/actualizador.py` (comprobar, descargar y verificar, instalar al
  cerrar), `src/actualizacion_ui.py` (diálogos, barra de estado, menú
  Ayuda > Buscar actualizaciones…), `empaquetar.py` (PyInstaller),
  `publicar.py` (firmar y preparar la release; solo lo ejecuta el usuario),
  `repo/` (metadatos firmados), `assets/metadata/root.json` (raíz de
  confianza que viaja dentro del programa) y
  `.github/workflows/empaquetar.yml`.
- Tests en `tests/` con pytest (`requirements-dev.txt`). Los archivos
  sintéticos se generan con `tests/fixtures/generar_sinteticos.py`.

## Pruebas

- Usa archivos de ejemplo **sintéticos** en `tests/fixtures/`. Archivos
  reales solo si el usuario los copia ahí expresamente.
- Cada formato de entrada que se soporte necesita al menos un archivo de
  ejemplo y un test.
- Para comprobar una exportación hay que volver a leer el archivo generado
  y comparar los valores con los originales.
- El subagente `verificador` (`.claude/agents/verificador.md`) se encarga
  de esto; úsalo después de cambios en lectura, procesado o exportación.

## Entorno

- La app se distribuye como `.exe` para Windows (PyInstaller). El usuario
  también trabaja en macOS: el código debe funcionar en ambos y no usar
  rutas fijas.
- Dependencias en `requirements.txt`. Requiere **Python 3.11 o superior**
  (matplotlib 3.11, necesario para Tk 9) en Windows y en macOS.
- En macOS el Python de Apple (3.9 + Tk 8.5) no sirve. El entorno del
  proyecto está en `venv/` (Python 3.12 instalado con `uv`). Ejecuta las
  cosas con `venv/bin/python` (por ejemplo `venv/bin/python -m pytest`);
  en este Mac no existe el comando `python`.

## Pendiente conocido

- Claves de tufup: ya rotadas en local (diciembre de 2026, commit
  "Rotar claves de tufup y regenerar metadatos"); el nuevo `root.json`
  caduca el 06-12-2027. Copia de seguridad fuera del repo, en
  `~/spectraconverter-keystore-backup`. Firmar releases lo hace el usuario.
- Las instalaciones de la 4.0.1 no pueden actualizarse solas (su código de
  actualización estaba roto): hay que instalar a mano una vez la primera
  versión con el actualizador nuevo.
- El paquete de macOS es solo para Apple Silicon y está firmado ad hoc (sin
  cuenta de desarrollador de Apple): la primera vez hay que abrirlo con clic
  derecho > Abrir. Las actualizaciones no tienen ese problema.

## Actualizaciones y releases

- El programa lee los metadatos firmados y los paquetes de
  `https://github.com/mariosalises/SpectraConverter/releases/latest/download/`.
  Cada release lleva en plano todos los `N.root.json`, `timestamp.json`,
  `snapshot.json`, `targets.json` y un paquete por sistema
  (`SpectraConverter-windows-X.Y.Z.tar.gz`, `SpectraConverter-macos-X.Y.Z.tar.gz`).
  Los dos sistemas comparten repositorio y claves; el nombre del paquete
  distingue el sistema.
- Solo funciona en la versión empaquetada. Al arrancar comprueba en silencio;
  Ayuda > Buscar actualizaciones… lo hace a mano y enseña los errores. La
  descarga va en segundo plano y se verifica (firma y hash); la instalación
  se hace al cerrar con un script que espera a que el programa termine.
  macOS sustituye el `.app` entero; Windows copia encima con robocopy (sin
  borrar nada).
- Metadatos y descargas en la carpeta de datos del usuario
  (`%LOCALAPPDATA%\SpectraConverter`, `~/Library/Application Support/SpectraConverter`).
- Publicar una versión: subir `version.py`; empaquetar en los dos sistemas
  (`empaquetar.py`, o el workflow «Empaquetar» de Actions); y el usuario,
  en su ordenador, `venv/bin/python publicar.py version <tar.gz de macOS>
  <tar.gz de Windows>`, que firma con `keystore/` y deja la release en
  `publicacion/vX.Y.Z/` con la orden de `gh` para subirla. Añadir también,
  para las instalaciones nuevas, `SpectraConverter-macos-X.Y.Z-instalar.zip`
  y el instalador de Windows `SpectraConverter-windows-X.Y.Z-instalar.exe`
  (Inno Setup, `instalador.iss`: se instala sin administrador en
  `%LOCALAPPDATA%\Programs\Spectra Converter` con acceso en el menú
  Inicio). El .exe no funciona fuera de su carpeta (PyInstaller en modo
  carpeta): por eso el instalador.
- Tamaño en Windows: el programa declara que gestiona los ppp (texto
  nítido) y los tamaños fijos en píxeles pasan por `tema.escala`/`_px`.
  No volver a forzar `tk scaling`.
- Las firmas caducan al año (`.tufup-repo-config`):
  `publicar.py caducidad` lo muestra y `publicar.py renovar [--root]` las
  renueva; hay que subir los metadatos nuevos a la última release. Si
  caducan, los programas instalados dejan de actualizarse hasta que se
  renueven.
- Tests: `tests/test_actualizador.py` monta un repositorio con claves de
  prueba en una carpeta temporal y un servidor HTTP local. Nunca usar
  `keystore/` en pruebas.
