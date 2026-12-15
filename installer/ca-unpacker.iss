#define AppName "CA Unpacker"
; AppVersion is supplied by build_installer.bat from apps.version.APP_VERSION.
#ifndef AppVersion
#error AppVersion must be supplied by build_installer.bat
#endif
#define AppPublisher "CA Unpacker"
#define AppExeName "CAUnpacker.exe"

[Setup]
AppId={{8F3C2E11-9B4A-4D6E-A1C8-CA00UNPACK01}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\CA Unpacker
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=CAUnpacker-Setup
; Engine + UI + bundled Tesseract live in dist\CAUnpacker (PyInstaller). No Python on PATH.
Compression=lzma
SolidCompression=yes
TimeStampsInUTC=yes
WizardStyle=modern
InfoAfterFile=FIRST-RUN.txt
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppExeName}
SetupIconFile=..\apps\ui\app-icon.ico
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\CAUnpacker\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs notimestamp
; The signed integrity manifest is copied last so an interrupted upgrade leaves a
; tree that fails its check with a clear reinstall message instead of a mixed,
; silently trusted one. See docs/INTEGRITY-PROTECTION-DESIGN.md.
Source: "..\dist\CAUnpacker\integrity\*"; DestDir: "{app}\integrity"; Flags: ignoreversion notimestamp

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Open CA Unpacker"; Flags: nowait postinstall skipifsilent
