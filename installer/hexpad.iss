; Instalador de HexPad (Inno Setup 6). Instala en Program Files, así que pide administrador una vez.
; Motivo: HexPad.exe corre como admin; si estuviera en una carpeta donde cualquier programa del usuario
; puede escribir (AppData), un malware podría reemplazarlo y heredar los permisos de admin al abrirlo.
; Uso: iscc /DAppVersion=1.0.0 installer\hexpad.iss

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{E422D846-D389-4FC3-96A9-7E8EF4571886}
AppName=HexPad
AppVersion={#AppVersion}
AppVerName=HexPad {#AppVersion}
AppPublisher=DeezRespect
AppPublisherURL=https://github.com/DeezRespect/hexpad
AppSupportURL=https://github.com/DeezRespect/hexpad/issues
DefaultDirName={autopf}\HexPad
DefaultGroupName=HexPad
DisableProgramGroupPage=yes
PrivilegesRequired=admin
OutputDir=..\dist
OutputBaseFilename=HexPad-Setup-{#AppVersion}
SetupIconFile=..\hexpad\assets\icon.ico
UninstallDisplayIcon={app}\HexPad.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\HexPad\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\HexPad"; Filename: "{app}\HexPad.exe"; AppUserModelID: "DeezRespect.HexPad"
Name: "{group}\{cm:UninstallProgram,HexPad}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\HexPad"; Filename: "{app}\HexPad.exe"; Tasks: desktopicon; AppUserModelID: "DeezRespect.HexPad"

[Run]
Filename: "{app}\HexPad.exe"; Description: "{cm:LaunchProgram,HexPad}"; Flags: nowait postinstall skipifsilent shellexec

[Code]
// Las versiones 1.0.x se instalaban por usuario en AppData. Si hay una, se desinstala antes
// para no dejar dos copias (los ajustes del usuario en %APPDATA%\HexPad no se tocan).
const
  OldKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{E422D846-D389-4FC3-96A9-7E8EF4571886}_is1';

procedure RemovePerUserInstall();
var
  Cmd: String;
  Code: Integer;
begin
  if RegQueryStringValue(HKCU, OldKey, 'UninstallString', Cmd) then
  begin
    Log('Desinstalando la versión por usuario: ' + Cmd);
    // Sin elevar: ese comando sale de HKCU, que cualquier programa del usuario puede cambiar.
    // Una desinstalación por usuario no necesita administrador.
    ExecAsOriginalUser(RemoveQuotes(Cmd), '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE,
         ewWaitUntilTerminated, Code);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
    RemovePerUserInstall();
end;
