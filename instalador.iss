; Instalador de Windows (Inno Setup 6). Lo compila empaquetar.py, que le pasa:
;   /DVersion=X.Y.Z  /DOrigen=<carpeta dist\SpectraConverter>  /DSalida=<carpeta dist>  /DIcono=<.ico>
;
; - Se instala para el usuario, sin pedir permisos de administrador, en
;   %LOCALAPPDATA%\Programs\Spectra Converter. Así el actualizador puede
;   sustituir los archivos sin pedir nada.
; - Crea el acceso en el menú Inicio (y en el escritorio si se marca), para
;   que nadie tenga que abrir el .exe desde su carpeta.

#ifndef Version
  #error Falta /DVersion
#endif

[Setup]
; No cambiar nunca: identifica el programa para actualizar y desinstalar.
AppId={{6F1C2E5B-8B7D-4C0A-9E3F-2D51A7C4B9E8}
AppName=Spectra Converter
AppVersion={#Version}
AppVerName=Spectra Converter {#Version}
AppPublisher=Mario Sánchez
AppPublisherURL=https://github.com/mariosalises/SpectraConverter
DefaultDirName={localappdata}\Programs\Spectra Converter
DefaultGroupName=Spectra Converter
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir={#Salida}
OutputBaseFilename=SpectraConverter-windows-{#Version}-instalar
SetupIconFile={#Icono}
UninstallDisplayIcon={app}\SpectraConverter.exe
UninstallDisplayName=Spectra Converter
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Si el programa está abierto, lo cierra antes de instalar.
CloseApplications=yes

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Files]
Source: "{#Origen}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Spectra Converter"; Filename: "{app}\SpectraConverter.exe"
Name: "{autodesktop}\Spectra Converter"; Filename: "{app}\SpectraConverter.exe"; Tasks: escritorio

[Run]
Filename: "{app}\SpectraConverter.exe"; Description: "Abrir Spectra Converter"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Las descargas del actualizador (no hay datos del usuario en esta carpeta).
Type: filesandordirs; Name: "{localappdata}\SpectraConverter\actualizaciones"
Type: dirifempty; Name: "{localappdata}\SpectraConverter"
