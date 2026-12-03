#define AppName "ChestCounter"

[Setup]
AppId={{7E1C5B52-3E0B-4E39-9C0D-6B1B9A2F4C11}
AppName=宝箱カウンター
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\{#AppName}
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
DisableDirPage=yes
OutputDir=..\out
OutputBaseFilename=ChestCounter-Setup
SetupIconFile=..\app\icon.ico
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
UninstallDisplayIcon={app}\ChestCounter.exe

[Languages]
Name: "ja"; MessagesFile: "compiler:Languages\Japanese.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[Files]
Source: "..\dist\ChestCounter\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\宝箱カウンター"; Filename: "{app}\ChestCounter.exe"
Name: "{autodesktop}\宝箱カウンター"; Filename: "{app}\ChestCounter.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ChestCounter.exe"; Description: "{cm:LaunchProgram,宝箱カウンター}"; Flags: nowait postinstall

[Code]
// アンインストールで自動起動の登録も消す
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'ChestCounter');
end;
