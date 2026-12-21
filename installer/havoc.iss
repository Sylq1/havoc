; Havoc Windows installer (Inno Setup 6.3+ / 7).
;
; Build from the repository root:
;   ISCC.exe /DAppVersion=1.0.0 /DStageDir=C:\path\to\havoc installer\havoc.iss
; Output: dist\installer\Havoc-Setup-<version>.exe
;
; The installer:
;   - installs Havoc.exe, the 4 original default sound packs (32 sounds, MIT), the
;     Vosk model, LICENSE, THIRD-PARTY.md and the licenses/ texts into
;     C:\Program Files\Havoc;
;   - gives users write access to that folder so Havoc keeps settings, packs and
;     logs in C:\Program Files\Havoc instead of falling back to %APPDATA%;
;   - detects VB-Cable; when missing, asks the user and downloads the official,
;     unmodified VB-Cable package from vb-audio.com (SHA-256 checked), extracts it
;     and runs VB-Audio's own VBCABLE_Setup_x64.exe silently (-i -h). VB-Cable is
;     NOT bundled: it is donationware by VB-Audio Software (origin www.vb-cable.com)
;     and the user gets the donation/license notice before and after setup. See
;     THIRD-PARTY.md for the VB-Audio terms;
;   - asks for a restart when VB-Cable was installed (the driver needs it);
;   - creates a Start Menu shortcut and an optional desktop icon;
;   - can start Havoc when setup finishes.

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#ifndef StageDir
  #define StageDir ".."
#endif

#define VBCableUrl "https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack46.zip"
#define VBCableFile "VBCABLE_Driver_Pack46.zip"
#define VBCableSha256 "bc44e8974191a5a2427d6c979e2dab08dbb09925f3f435dfa2f0ba3e45b6eb90"

[Setup]
AppId={{8E3B6C1D-2A47-4F0D-9B1E-6C5A7D3F2E10}
AppName=Havoc
AppVersion={#AppVersion}
AppVerName=Havoc {#AppVersion}
AppPublisher=Havoc
AppPublisherURL=https://github.com/Sylq1/havoc
AppSupportURL=https://github.com/Sylq1/havoc/issues
AppUpdatesURL=https://github.com/Sylq1/havoc/releases
DefaultDirName={autopf}\Havoc
DefaultGroupName=Havoc
DisableProgramGroupPage=yes
OutputDir={#StageDir}\dist\installer
OutputBaseFilename=Havoc-Setup-{#AppVersion}
SetupIconFile={#StageDir}\assets\havoc.ico
UninstallDisplayIcon={app}\Havoc.exe
UninstallDisplayName=Havoc
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
PrivilegesRequired=admin
WizardStyle=modern
CloseApplications=yes
RestartIfNeededByRun=no
VersionInfoVersion={#AppVersion}.0
VersionInfoProductName=Havoc
VersionInfoDescription=Havoc installer

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "vbcable"; Description: "Install VB-Cable virtual audio cable if it is missing (free donationware from VB-Audio, origin www.vb-cable.com; downloads from vb-audio.com)"; GroupDescription: "Audio device:"

[Files]
Source: "{#StageDir}\dist\Havoc.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#StageDir}\data\packs\*"; DestDir: "{app}\packs"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#StageDir}\data\models\vosk-model-small-en-us-0.15\*"; DestDir: "{app}\models\vosk-model-small-en-us-0.15"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#StageDir}\assets\havoc.ico"; DestDir: "{app}\assets"; Flags: ignoreversion
Source: "{#StageDir}\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#StageDir}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#StageDir}\THIRD-PARTY.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#StageDir}\licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion

[Icons]
Name: "{group}\Havoc"; Filename: "{app}\Havoc.exe"
Name: "{group}\Uninstall Havoc"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Havoc"; Filename: "{app}\Havoc.exe"; Tasks: desktopicon

[Run]
Filename: "{sys}\icacls.exe"; Parameters: """{app}"" /grant *S-1-5-32-545:(OI)(CI)M /T /Q"; StatusMsg: "Setting write permissions for the Havoc data folder..."; Flags: runhidden waituntilterminated
Filename: "{app}\Havoc.exe"; Description: "{cm:LaunchProgram,Havoc}"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallDelete]
Type: filesandordirs; Name: "{app}\logs"
Type: filesandordirs; Name: "{app}\cache"

[Code]
var
  VBCableInstallFailed: Boolean;
  VBCableNeedsRestart: Boolean;

function VBCableIsDetected(): Boolean;
begin
  Result :=
    RegKeyExists(HKLM, 'SYSTEM\CurrentControlSet\Services\VB-Cable') or
    RegKeyExists(HKLM, 'SOFTWARE\VB-Audio\Cable') or
    DirExists(ExpandConstant('{commonpf}\VB\CABLE')) or
    DirExists(ExpandConstant('{commonpf32}\VB\CABLE'));
end;

procedure InstallVBCable();
var
  ZipPath, DestDir, SetupExe, PsCommand: String;
  ResultCode: Integer;
begin
  { VB-Audio's licensing page requires the origin and the donationware notice to be
    shown when VB-CABLE is distributed with / installed by another product. }
  if SuppressibleMsgBox(
    'Havoc can install VB-Cable for you.' + #13#10#13#10 +
    'VB-Cable is a free donationware virtual audio cable from VB-Audio Software (origin: www.vb-cable.com). ' +
    'Havoc downloads the official, unmodified package from vb-audio.com and starts VB-Audio''s own setup silently. ' +
    'VB-CABLE is a donationware, all participations are welcome: if you find it useful, please donate or buy a license at ' +
    'https://vb-audio.com/Cable/ (professional use requires a VB-Audio license).' + #13#10#13#10 +
    'Install VB-Cable now?', mbConfirmation, MB_YESNO, IDYES) <> IDYES then
  begin
    Log('VB-Cable: skipped by the user.');
    exit;
  end;

  DestDir := ExpandConstant('{tmp}\vbcable');
  ForceDirectories(DestDir);
  ZipPath := ExpandConstant('{tmp}\{#VBCableFile}');

  Log('VB-Cable: not installed. Downloading {#VBCableUrl}');
  try
    DownloadTemporaryFile('{#VBCableUrl}', '{#VBCableFile}', '{#VBCableSha256}', nil);
    Log('VB-Cable: download verified (SHA-256 matches).');
  except
    VBCableInstallFailed := True;
    Log('VB-Cable: download failed: ' + GetExceptionMessage);
    SuppressibleMsgBox('Havoc is installed, but VB-Cable could not be downloaded automatically.' + #13#10 +
      'Install VB-Cable manually from https://vb-audio.com/Cable/ and restart Windows.' + #13#10#13#10 +
      'Details: ' + GetExceptionMessage, mbError, MB_OK, IDOK);
    exit;
  end;

  Log('VB-Cable: extracting to ' + DestDir);
  if (not Exec(ExpandConstant('{sys}\tar.exe'), '-xf "' + ZipPath + '" -C "' + DestDir + '"', '', SW_HIDE, ewWaitUntilTerminated, ResultCode)) or (ResultCode <> 0) then
  begin
    Log('VB-Cable: tar.exe failed (code ' + IntToStr(ResultCode) + '), trying PowerShell Expand-Archive.');
    PsCommand := '-NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath ''' + ZipPath + ''' -DestinationPath ''' + DestDir + ''' -Force"';
    if (not Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), PsCommand, '', SW_HIDE, ewWaitUntilTerminated, ResultCode)) or (ResultCode <> 0) then
    begin
      VBCableInstallFailed := True;
      Log('VB-Cable: extracting failed (code ' + IntToStr(ResultCode) + ').');
      SuppressibleMsgBox('Havoc is installed, but VB-Cable could not be unpacked automatically.' + #13#10 +
        'Install VB-Cable manually from https://vb-audio.com/Cable/ and restart Windows.', mbError, MB_OK, IDOK);
      exit;
    end;
  end;

  SetupExe := DestDir + '\VBCABLE_Setup_x64.exe';
  if not FileExists(SetupExe) then
  begin
    VBCableInstallFailed := True;
    Log('VB-Cable: VBCABLE_Setup_x64.exe is missing after extraction.');
    SuppressibleMsgBox('Havoc is installed, but the VB-Cable setup program was not found after unpacking.' + #13#10 +
      'Install VB-Cable manually from https://vb-audio.com/Cable/ and restart Windows.', mbError, MB_OK, IDOK);
    exit;
  end;

  Log('VB-Cable: running VBCABLE_Setup_x64.exe -i -h');
  if not Exec(SetupExe, '-i -h', DestDir, SW_HIDE, ewWaitUntilTerminated, ResultCode) then
  begin
    VBCableInstallFailed := True;
    Log('VB-Cable: could not start the VB-Cable setup program.');
    SuppressibleMsgBox('Havoc is installed, but the VB-Cable setup could not be started.' + #13#10 +
      'Install VB-Cable manually from https://vb-audio.com/Cable/ and restart Windows.', mbError, MB_OK, IDOK);
    exit;
  end;

  Log('VB-Cable: setup finished with exit code ' + IntToStr(ResultCode));
  if (ResultCode <> 0) and (ResultCode <> 3010) and (ResultCode <> 1641) then
  begin
    VBCableInstallFailed := True;
    SuppressibleMsgBox('Havoc is installed, but the VB-Cable setup returned error code ' + IntToStr(ResultCode) + '.' + #13#10 +
      'Install VB-Cable manually from https://vb-audio.com/Cable/ and restart Windows.', mbError, MB_OK, IDOK);
    exit;
  end;

  if VBCableIsDetected() then
    Log('VB-Cable: installed and detected.')
  else
    Log('VB-Cable: setup finished; the driver is detected after the Windows restart.');
  VBCableNeedsRestart := True;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if VBCableIsDetected() then
      Log('VB-Cable: already installed; nothing to do.')
    else if not WizardIsTaskSelected('vbcable') then
      Log('VB-Cable: not installed; automatic installation skipped by task selection.')
    else
      InstallVBCable();
  end;
end;

function NeedRestart(): Boolean;
begin
  Result := VBCableNeedsRestart;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpFinished then
  begin
    if VBCableInstallFailed then
      WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 +
        'VB-Cable was not installed automatically. Install it from https://vb-audio.com/Cable/ and restart Windows.'
    else if VBCableNeedsRestart then
      WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 +
        'VB-Cable was installed. If "CABLE Input" does not show up in Havoc yet, restart Windows once.' + #13#10 +
        'VB-Cable is donationware from VB-Audio (www.vb-cable.com): if it helps you, support the author at https://vb-audio.com/Cable/.';
  end;
end;
