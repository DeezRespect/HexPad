; Instalador de HexPad (Inno Setup 6). No pide permisos de administrador.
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
DefaultDirName={localappdata}\Programs\HexPad
DefaultGroupName=HexPad
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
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
