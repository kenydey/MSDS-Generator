; MSDS Generator installer (Inno Setup 6)
; Build with: packaging\build.ps1

#define AppName "MSDS Generator"
#define AppVersion "1.0.0"
#define AppPublisher "MSDS Generator"
#define AppExeName "MSDSGenerator.exe"
#define AppId "{{82874F3A-9B0A-4A14-AA26-520E6EFEF3E8}"

[Setup]
AppId={#AppId}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\MSDS Generator
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputBaseFilename=MSDS_Generator_Setup_{#AppVersion}
SetupIconFile=..\assets\icons\msds.ico
UninstallDisplayIcon={app}\{#AppExeName}
WizardStyle=modern
WizardImageFile=installer_wizard.bmp
WizardSmallImageFile=installer_small.bmp
WizardImageStretch=no
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
VersionInfoVersion=1.0.0.0
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppName} Setup
VersionInfoProductName={#AppName}
VersionInfoProductVersion=1.0.0.0
CloseApplications=yes
RestartApplications=no
InfoBeforeFile=INSTALL_NOTES.txt
OutputDir=output

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
Source: "..\dist\MSDSGenerator\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Dirs]
Name: "{app}\chemical_database"; Flags: uninsneveruninstall
Name: "{app}\chemical_database\vendor_import_profiles"; Flags: uninsneveruninstall
Name: "{app}\chemical_database\msds_files"; Flags: uninsneveruninstall
Name: "{app}\chemical_database\label_assets"; Flags: uninsneveruninstall
Name: "{app}\chemical_database\templates"; Flags: uninsneveruninstall
Name: "{app}\ghs_templates"; Flags: uninsneveruninstall
Name: "{app}\backups"; Flags: uninsneveruninstall

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#AppExeName}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent
