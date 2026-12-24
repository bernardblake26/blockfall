; Inno Setup script for Blockfall. Build with build.bat (passes /DAppVersion=x.y.z).
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F3B2A71-9C4E-4C8B-A1D5-B10CF0A11FA1}
AppName=Blockfall
AppVersion={#AppVersion}
AppVerName=Blockfall {#AppVersion}
AppPublisher=bernardblake26
AppPublisherURL=https://github.com/bernardblake26/blockfall
AppSupportURL=https://github.com/bernardblake26/blockfall/issues
AppUpdatesURL=https://github.com/bernardblake26/blockfall/releases
; Per-user install: no admin prompt, so auto-updates can run silently.
PrivilegesRequired=lowest
DefaultDirName={autopf}\Blockfall
DefaultGroupName=Blockfall
DisableProgramGroupPage=yes
OutputDir=..\release
OutputBaseFilename=BlockfallSetup-{#AppVersion}
SetupIconFile=..\assets\blockfall.ico
UninstallDisplayIcon={app}\Blockfall.exe
UninstallDisplayName=Blockfall
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no
VersionInfoVersion={#AppVersion}
VersionInfoProductName=Blockfall

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\Blockfall\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Clear files from the previous version so removed libraries don't linger.
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\Blockfall"; Filename: "{app}\Blockfall.exe"
Name: "{autodesktop}\Blockfall"; Filename: "{app}\Blockfall.exe"; Tasks: desktopicon

[Run]
; Normal install: offer to launch at the end.
Filename: "{app}\Blockfall.exe"; Description: "{cm:LaunchProgram,Blockfall}"; Flags: nowait postinstall skipifsilent
; Auto-update (silent): start the game again unless /RELAUNCH=0 was passed.
Filename: "{app}\Blockfall.exe"; Flags: nowait; Check: ShouldRelaunch

[Code]
function ShouldRelaunch: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:RELAUNCH|1}') = '1');
end;
