#define AppName "Anonim"
#define AppVersion "0.1.0"
#ifndef BuildRoot
  #define BuildRoot "..\deliverables\desktop\dist\Anonim"
#endif
[Setup]
AppId={{D4A5AF5E-E00B-4D37-956C-2D5846416843}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Anonim
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
OutputDir=..\deliverables\desktop
OutputBaseFilename=Anonim-Windows-x64-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\Anonim.exe
[Files]
Source: "{#BuildRoot}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{autoprograms}\Anonim"; Filename: "{app}\Anonim.exe"
Name: "{autodesktop}\Anonim"; Filename: "{app}\Anonim.exe"; Tasks: desktopicon
[Tasks]
Name: "desktopicon"; Description: "Crear acceso directo en el escritorio"; Flags: unchecked
[Run]
Filename: "{app}\Anonim.exe"; Description: "Abrir Anonim"; Flags: nowait postinstall skipifsilent
