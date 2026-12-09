; ==============================================================================
; Inno Setup 6 Script — HanaMedia Email Finder Pro (Windows 10/11 x64)
; Preserves user data in %LOCALAPPDATA%\HanaMedia\EmailFinderPro across upgrades
; ==============================================================================

#ifndef AppVersion
  #define AppVersion "1.2.0"
#endif

#define AppName "HanaMedia Email Finder Pro"
#define AppPublisher "HanaMedia"
#define AppURL "https://hanamedia.vn"
#define AppExeName "HanaMediaEmailFinderPro.exe"

[Setup]
AppId={{8E9B2D31-5D4A-4B08-A9C7-2F7E4108F9A1}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} v{#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}
DefaultDirName={autopf}\HanaMedia\EmailFinderPro
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AllowNoIcons=yes
OutputDir=..\release
OutputBaseFilename=HanaMedia-Email-Finder-Pro-v{#AppVersion}-Setup-x64
SetupIconFile=..\assets\icons\hanamedia.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\{#AppExeName}
VersionInfoVersion={#AppVersion}.0

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\HanaMediaEmailFinderPro\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(AppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

; User databases, logs, and exports reside in %LOCALAPPDATA%\HanaMedia\EmailFinderPro
; and are intentionally preserved during upgrades and standard uninstalls.
