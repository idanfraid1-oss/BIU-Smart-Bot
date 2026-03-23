; BIU Smart Bot — Inno Setup Installer Script
; ============================================
; Builds a professional Windows installer with wizard, desktop shortcut, and uninstaller.

#define MyAppName "BIU Smart Bot"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "RayanIbr"
#define MyAppURL "https://github.com/RayanIbr/BIU-Smart-Bot"
#define MyAppExeName "BIU-Smart-Bot.exe"

[Setup]
AppId={{B1U-5M4RT-B0T-2026}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
OutputDir=dist
OutputBaseFilename=BIU-Smart-Bot-Setup-v{#MyAppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
LicenseFile=
SetupIconFile=
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[Files]
; Include ALL files from the PyInstaller output folder
Source: "dist\BIU-Smart-Bot\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
; Run app after install (optional)
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Dirs]
; Create config and data directories on install
Name: "{app}\config"; Permissions: users-modify
Name: "{app}\data"; Permissions: users-modify

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  EnvFile: String;
begin
  if CurStep = ssPostInstall then
  begin
    { Create default .env if it doesnt exist }
    EnvFile := ExpandConstant('{app}\config\.env');
    if not FileExists(EnvFile) then
    begin
      SaveStringToFile(EnvFile,
        '# BIU Smart Bot Configuration' + #13#10 +
        'GEMINI_API_KEY=' + #13#10 +
        'MOODLE_TOKEN=' + #13#10, False);
    end;
  end;
end;
