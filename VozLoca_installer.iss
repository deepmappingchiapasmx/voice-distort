; =========================================================================
; VozLoca Studio - Script de Inno Setup para instalador Windows
; Compila con:  iscc VozLoca_installer.iss
; =========================================================================

#define MyAppName "VozLoca Studio"
#define MyAppVersion "2.0.0"
#define MyAppPublisher "VozLoca Studio"
#define MyAppURL "https://github.com/deepmappingchiapasmx/voice-distort"
#define MyAppExeName "VozLoca.exe"

[Setup]
AppId={{{A1B2C3D4-E5F6-7890-ABCD-1234567890AB}}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
LicenseFile=
OutputDir=installer_output
OutputBaseFilename=VozLoca_Setup_v{#MyAppVersion}
SetupIconFile=icono.ico
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=low
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "quicklaunchicon"; Description: "{cm:CreateQuickLaunchIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; Todos los archivos del .exe compilado por PyInstaller
Source: "dist\VozLoca\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; Documentación
Source: "LEEME.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "guion_ejemplo.txt"; DestDir: "{app}"; Flags: ignoreversion
; Crear carpetas de datos (vacías, se llenarán al usar la app)
Source: "dist\VozLoca\Proyectos\*"; DestDir: "{app}\Proyectos"; Flags: ignoreversion recursesubdirs createsubdirs; Components: main
Source: "dist\VozLoca\Procesados\*"; DestDir: "{app}\Procesados"; Flags: ignoreversion recursesubdirs createsubdirs; Components: main

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: dirifempty; Name: "{app}\Proyectos"
Type: dirifempty; Name: "{app}\Procesados"
Type: dirifempty; Name: "{app}\sesiones"

[Code]
function InitializeSetup(): Boolean;
begin
  Result := True;
end;
