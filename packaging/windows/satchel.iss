; The installer for Windows, from the files that build.ps1 put together. For the person who runs it only, so it needs no
; administrator. Satchel's own button under Accounts starts it with /SILENT /UPDATE, and it opens Satchel again.
#define Data "{localappdata}\Satchel"

[Setup]
AppId={{6C0B5C7E-2F0A-4D58-9C43-6E1C2C3D7A51}
AppName=Satchel
AppVersion={#Version}
AppVerName=Satchel {#Version}
AppPublisher=The Satchel project
AppPublisherURL=https://abdallahhadjidj.github.io/satchel/
AppSupportURL=https://github.com/abdallahhadjidj/satchel/issues
VersionInfoVersion={#Version}
DefaultDirName={localappdata}\Programs\Satchel
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
CloseApplications=yes
RestartApplications=no
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern dark windows11 hidebevels
WizardBackColor=#000000
WizardImageFile=pictures\side-100.png,pictures\side-150.png,pictures\side-200.png,pictures\side-250.png
WizardSmallImageFile=pictures\corner-100.png,pictures\corner-150.png,pictures\corner-200.png,pictures\corner-250.png
SetupIconFile=..\..\desktop\icons\satchel.ico
UninstallDisplayIcon={app}\desktop\icons\satchel.ico
UninstallDisplayName=Satchel
OutputDir=..\..\dist
OutputBaseFilename=satchel-setup

[Messages]
SetupWindowTitle=Satchel
WizardReady=Install Satchel {#Version}
ReadyLabel1=Save media from TikTok and Instagram.
ReadyLabel2b=It is installed for you only and needs no administrator. Your files go to Downloads\Satchel.
FinishedHeadingLabel=Satchel is installed
FinishedLabelNoIcons=You can also find it in the Start menu.
FinishedLabel=You can also find it in the Start menu.
ClickFinish=
ConfirmUninstall=Remove Satchel from this computer?

; An update starts from an empty folder, so nothing of the previous version stays. The library isn't in there.
[InstallDelete]
Type: filesandordirs; Name: "{app}\desktop"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\src"
Type: filesandordirs; Name: "{app}\vendor"
Type: filesandordirs; Name: "{app}\webview2"

[Files]
Source: "..\..\dist\windows\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\..\dist\windows-downloads\MicrosoftEdgeWebview2Setup.exe"; Flags: dontcopy

; pythonw.exe is signed by the makers of Python. AppUserModelID is the one in satchel_windows.py.
[Icons]
Name: "{autoprograms}\Satchel"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\desktop\satchel_windows.py"""; WorkingDir: "{app}"; IconFilename: "{app}\desktop\icons\satchel.ico"; AppUserModelID: "io.github.abdallahhadjidj.Satchel"; Comment: "Save media from TikTok and Instagram"

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\desktop\satchel_windows.py"""; WorkingDir: "{app}"; Description: "Open Satchel"; Flags: nowait postinstall skipifsilent
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\desktop\satchel_windows.py"""; WorkingDir: "{app}"; Flags: nowait; Check: IsUpdate

[Code]
function IsUpdate: Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/UPDATE') = 0 then
      Result := WizardSilent;
end;

{ Windows 11 always has WebView2. Some older Windows 10 don't. }
function HasWebView2: Boolean;
var
  Key, Found: String;
begin
  Key := 'Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  Result := (RegQueryStringValue(HKLM32, 'SOFTWARE\' + Key, 'pv', Found) or RegQueryStringValue(HKCU, 'Software\' + Key, 'pv', Found))
    and (Found <> '') and (Found <> '0.0.0.0');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  if HasWebView2 then
    Exit;
  ExtractTemporaryFile('MicrosoftEdgeWebview2Setup.exe');
  if not Exec(ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe'), '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, Code) or not HasWebView2 then
    Result := 'Satchel needs WebView2 from Microsoft, which couldn''t be installed. Check the internet connection and try again.';
end;

function InitializeUninstall: Boolean;
begin
  Result := True;
  while Result and CheckForMutexes('Local\SatchelIsOpen') do
    Result := SuppressibleMsgBox('Satchel is open. Close it, then try again.', mbError, MB_RETRYCANCEL, IDCANCEL) = IDRETRY;
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if (Step = usPostUninstall) and DirExists(ExpandConstant('{#Data}')) then
    if SuppressibleMsgBox('Delete your library, sign-ins and history as well?' + #13#10#13#10 + 'The files you saved in Downloads stay either way.',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
      DelTree(ExpandConstant('{#Data}'), True, True, True);
end;
