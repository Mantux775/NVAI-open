; NVAI-open for Windows - setup for a freshly installed PC.
; Built by build-setup.ps1, which assembles build\stage and passes AppVersion, StageDir and
; WithAddon. Installs per user, without admin rights. English by default, German on German
; Windows (Inno picks the language from the Windows UI language).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef StageDir
  #define StageDir "build\stage"
#endif
; /D defines arrive as text ("0" would otherwise count as true) - hence the string compare.
#ifndef WithAddon
  #define WithAddon "0"
#endif
; Minimum driver for PyTorch cu130: branch R580 (comfy-kitchen: "Driver r580+"); the first
; Windows driver of that branch was 580.88. Since CUDA 13 NVIDIA no longer lists a Windows number.
#define PhotoCraftUrl "https://github.com/storytold/photocraft/releases/latest"
#ifndef MinDriverMajor
  #define MinDriverMajor 580
#endif
#ifndef MinDriverMinor
  #define MinDriverMinor 88
#endif

[Setup]
AppId={{8C1F0E4A-5B7D-4E8A-9C2B-6A1D3F5E7B90}
AppName=NVAI-open
AppVersion={#AppVersion}
AppVerName=NVAI-open {#AppVersion}
AppPublisher=NVAI-open
AppPublisherURL=https://github.com/Mantux775/NVAI-open
AppSupportURL=https://github.com/Mantux775/NVAI-open/issues
DefaultDirName={localappdata}\Programs\NV-AI
DefaultGroupName=NVAI-open
; Up to 0.5.7 the app was called NV-AI. Inno keeps the previous Start menu folder on an update
; by default; take the new one instead, [InstallDelete] removes the old folder.
UsePreviousGroup=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
OutputDir=build
OutputBaseFilename=NVAI-open-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName=NVAI-open
SetupIconFile={#StageDir}\app\nvai.ico
UninstallDisplayIcon={app}\nvai.ico
CloseApplications=no
ShowLanguageDialog=auto
; Inno 6.5+ enables Windows' RedirectionGuard and every child process inherits it. uv then
; fails on its own Python junction ("untrusted mount point", os error 448 - measured). The
; protection targets elevated installers; this setup runs per user without admin rights.
RedirectionGuard=no

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"; InfoBeforeFile: "GETTING_STARTED.txt"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"; InfoBeforeFile: "ERSTE_SCHRITTE.txt"

[CustomMessages]
en.TypeFull=Full installation
de.TypeFull=Vollständige Installation
en.TypeBasic=NVAI-open only (images, audio, video)
de.TypeBasic=Nur NVAI-open (Bilder, Audio, Video)
en.Comp3D=3D: TripoSG - turn images into 3D meshes (the model itself, 7.4 GB, is downloaded in NVAI-open)
de.Comp3D=3D: TripoSG – Bilder zu 3D-Modellen (das Modell selbst, 7,4 GB, lädt NVAI-open bei Bedarf)
en.TypeCustom=Custom
de.TypeCustom=Benutzerdefiniert
en.CompMain=NVAI-open (server, ComfyUI, web interface)
de.CompMain=NVAI-open (Server, ComfyUI, Weboberfläche)
en.CompAddon=NVAI-open for PhotoCraft (add-on, needs PhotoCraft)
de.CompAddon=NVAI-open für PhotoCraft (Add-on, braucht PhotoCraft)
en.IconStop=Quit NVAI-open
de.IconStop=NVAI-open beenden
en.IconRepair=Repair NVAI-open
de.IconRepair=NVAI-open reparieren
en.IconFirstSteps=Getting Started
de.IconFirstSteps=Erste Schritte
en.FirstStepsFile=GETTING_STARTED.txt
de.FirstStepsFile=ERSTE_SCHRITTE.txt
en.IconAddon=NVAI-open for PhotoCraft
de.IconAddon=NVAI-open für PhotoCraft
en.RunNow=Start NVAI-open now
de.RunNow=NVAI-open jetzt starten
en.DirCaption=Data and models
de.DirCaption=Daten und Modelle
en.DirDescription=Where should images and models be stored?
de.DirDescription=Wo sollen Bilder und Modelle liegen?
en.DirSub=Each model is 5 to 30 GB. A folder on a large drive is a good choice.
de.DirSub=Jedes Modell ist 5 bis 30 GB groß. Ein Ordner auf einer großen Platte ist sinnvoll.
en.DirData=Data (images, settings, logs):
de.DirData=Daten (Bilder, Einstellungen, Protokolle):
en.DirModels=Models:
de.DirModels=Modelle:
en.DirInside=Data and model folders must not be inside the program folder (%1).%n%nUninstalling removes the program folder; models and images should survive that. Please choose a folder outside.
de.DirInside=Daten- und Modellordner dürfen nicht im Programmordner liegen (%1).%n%nDie Deinstallation entfernt den Programmordner; Modelle und Bilder sollen dabei erhalten bleiben. Bitte einen Ordner außerhalb wählen.
en.NoGpu=No NVIDIA, AMD Radeon or Intel Arc graphics card with a driver was found.%n%nNVAI-open computes on an NVIDIA, AMD Radeon or Intel Arc card. Without one it installs, but cannot generate anything.%n%nInstall anyway?
de.NoGpu=Es wurde keine NVIDIA-, AMD-Radeon- oder Intel-Arc-Grafikkarte mit Treiber gefunden.%n%nNVAI-open rechnet auf einer NVIDIA-, AMD-Radeon- oder Intel-Arc-Karte. Ohne sie lässt es sich installieren, erzeugt aber nichts.%n%nTrotzdem installieren?
en.AmdGpu=Found: %1%n%nNVAI-open sets up PyTorch with ROCm for AMD Radeon (experimental). It needs a current AMD driver (AMD Software: Adrenalin Edition). The models recommended for this card are marked under "Models"; 3D needs an NVIDIA card.%n%nFLUX 3 and LTX-2.5 need a free Hugging Face account and accepting their license on Hugging Face - the app links to an illustrated guide.
de.AmdGpu=Gefunden: %1%n%nNVAI-open richtet PyTorch mit ROCm für AMD Radeon ein (experimentell). Nötig ist ein aktueller AMD-Treiber (AMD Software: Adrenalin Edition). Unter „Modelle“ sind die für diese Karte empfohlenen Modelle markiert; 3D braucht eine NVIDIA-Karte.%n%nFLUX 3 und LTX-2.5 brauchen ein kostenloses Hugging-Face-Konto und die Annahme ihrer Lizenz auf Hugging Face - die App verlinkt eine bebilderte Anleitung.
en.ArcGpu=Found: %1%n%nNVAI-open computes images, videos and sound on Intel Arc through Vulkan (experimental). It needs a current Intel driver (intel.com, "Intel Arc Graphics Windows"). "Models" shows what runs on this card; 3D needs an NVIDIA card.
de.ArcGpu=Gefunden: %1%n%nNVAI-open rechnet Bilder, Videos und Ton auf Intel Arc über Vulkan (experimentell). Nötig ist ein aktueller Intel-Treiber (intel.com, „Intel Arc Graphics Windows“). Unter „Modelle“ steht, was auf dieser Karte läuft; 3D braucht eine NVIDIA-Karte.
en.OldGeForce=Found: %1%n%nPyTorch with CUDA 13 needs a GeForce GTX 16, an RTX 20 or newer. On this card NVAI-open computes images, videos and sound through Vulkan (experimental). "Models" shows what runs on it; 3D and training need a newer NVIDIA card.
de.OldGeForce=Gefunden: %1%n%nPyTorch mit CUDA 13 rechnet erst ab GeForce GTX 16 und RTX 20. Auf dieser Karte rechnet NVAI-open Bilder, Videos und Ton über Vulkan (experimentell). Unter „Modelle“ steht, was darauf läuft; 3D und Training brauchen eine neuere NVIDIA-Karte.
en.OldDriver=Found: %1%n%nThe graphics driver %2 is too old. NVAI-open needs at least version %3.%nPlease update first via https://www.nvidia.com/drivers%n%nInstall anyway?
de.OldDriver=Gefunden: %1%n%nDer Grafiktreiber %2 ist zu alt. NVAI-open braucht mindestens Version %3.%nBitte zuerst über https://www.nvidia.com/drivers aktualisieren.%n%nTrotzdem installieren?
en.NoPhotoCraft=The add-on needs PhotoCraft (tested with 0.23.1), which is not installed here yet.%n%nOpen the download page now?
de.NoPhotoCraft=Das Add-on braucht PhotoCraft (getestet mit 0.23.1), das hier noch nicht installiert ist.%n%nDownload-Seite jetzt öffnen?
en.RuntimeStatus=Setting up Python, ComfyUI and PyTorch (about 3 GB) ...
de.RuntimeStatus=Python, ComfyUI und PyTorch werden eingerichtet (rund 3 GB) ...
en.RuntimeFailed=The setup did not complete.%n%nLog: %1%nTry again later: Start menu → "Repair NVAI-open".
de.RuntimeFailed=Die Einrichtung ist nicht vollständig durchgelaufen.%n%nProtokoll: %1%nSpäter erneut versuchen: Startmenü → „NVAI-open reparieren“.

[Types]
Name: "full"; Description: "{cm:TypeFull}"
Name: "basis"; Description: "{cm:TypeBasic}"
Name: "custom"; Description: "{cm:TypeCustom}"; Flags: iscustom

[Components]
Name: "main"; Description: "{cm:CompMain}"; Types: full basis custom; Flags: fixed
Name: "mesh3d"; Description: "{cm:Comp3D}"; Types: full
#if WithAddon == "1"
Name: "addon"; Description: "{cm:CompAddon}"; Types: full
#endif

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#StageDir}\app\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Components: main
Source: "{#StageDir}\triposg\*"; DestDir: "{app}\external\triposg"; Flags: ignoreversion recursesubdirs createallsubdirs; Components: mesh3d
#if WithAddon == "1"
Source: "{#StageDir}\addon\*"; DestDir: "{app}\addon"; Flags: ignoreversion recursesubdirs createallsubdirs; Components: addon
#endif

[InstallDelete]
; Bundles of earlier versions: their names carry a hash, so every update left the old ones behind (115 MB after a while)
Type: filesandordirs; Name: "{app}\frontend\dist\assets"
; Shortcuts from before the rename to NVAI-open (up to 0.5.7: Start menu folder "NV-AI" with all
; its entries, desktop shortcut "NV-AI"). Registry key, program and data folders keep their names.
Type: filesandordirs; Name: "{autoprograms}\NV-AI"
Type: files; Name: "{autodesktop}\NV-AI.lnk"
; DirectML (0.5.33, 0.5.34) is gone since 0.5.35: module, its venv with PyTorch 2.4.1 and the backups of its patches
Type: files; Name: "{app}\server\nvai\directml.py"
Type: filesandordirs; Name: "{app}\directml"
Type: files; Name: "{app}\locks\comfyui-directml.lock"
Type: filesandordirs; Name: "{app}\external\comfyui\.venv-directml"
Type: files; Name: "{app}\external\comfyui\comfy\*.nvai-orig"
Type: files; Name: "{app}\external\comfyui\comfy\ldm\modules\*.nvai-orig"
Type: files; Name: "{app}\external\comfyui\*.nvai-orig"

[Registry]
; Connection point for the PhotoCraft bridge and the launcher (nvai\launcher.py).
Root: HKCU; Subkey: "Software\NV-AI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\NV-AI"; ValueType: string; ValueName: "InstallDir"; ValueData: "{app}"
Root: HKCU; Subkey: "Software\NV-AI"; ValueType: string; ValueName: "Version"; ValueData: "{#AppVersion}"
Root: HKCU; Subkey: "Software\NV-AI"; ValueType: string; ValueName: "DataDir"; ValueData: "{code:GetDataDir}"
Root: HKCU; Subkey: "Software\NV-AI"; ValueType: string; ValueName: "ModelDir"; ValueData: "{code:GetModelDir}"
Root: HKCU; Subkey: "Software\NV-AI"; ValueType: dword; ValueName: "Port"; ValueData: "8100"; Flags: createvalueifdoesntexist

[Icons]
Name: "{group}\NVAI-open"; Filename: "{app}\server\.venv\Scripts\pythonw.exe"; Parameters: "-m nvai.launcher --open"; WorkingDir: "{app}\server"; IconFilename: "{app}\nvai.ico"
Name: "{group}\{cm:IconStop}"; Filename: "{app}\server\.venv\Scripts\pythonw.exe"; Parameters: "-m nvai.launcher --stop"; WorkingDir: "{app}\server"; IconFilename: "{app}\nvai.ico"
Name: "{group}\{cm:IconRepair}"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\install-runtime.ps1"" -App ""{app}"" -DataDir ""{code:GetDataDir}"" {code:RuntimeSwitches|repair}"; WorkingDir: "{app}"
Name: "{group}\{cm:IconFirstSteps}"; Filename: "{app}\{cm:FirstStepsFile}"
#if WithAddon == "1"
Name: "{group}\{cm:IconAddon}"; Filename: "{app}\addon\.venv\Scripts\pythonw.exe"; Parameters: "-m bridge --launch"; WorkingDir: "{app}\addon"; IconFilename: "{app}\addon\panel\icon.ico"; AppUserModelID: "NVAI.PhotoCraft"; Components: addon
#endif
Name: "{autodesktop}\NVAI-open"; Filename: "{app}\server\.venv\Scripts\pythonw.exe"; Parameters: "-m nvai.launcher --open"; WorkingDir: "{app}\server"; IconFilename: "{app}\nvai.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\server\.venv\Scripts\pythonw.exe"; Parameters: "-m nvai.launcher --open"; WorkingDir: "{app}\server"; Description: "{cm:RunNow}"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\stop-all.ps1"" -App ""{app}"""; Flags: runhidden waituntilterminated; RunOnceId: "StopAll"

[UninstallDelete]
; Only our own subfolders, never {app} as a whole: with the model folder inside the program
; folder (C:\NV-AI\models, chosen like that on 2026-10-19) uninstalling would have deleted
; the models without asking. The setup page no longer allows that (NextButtonClick).
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\.uv-cache"
Type: filesandordirs; Name: "{app}\server"
Type: filesandordirs; Name: "{app}\external"
Type: filesandordirs; Name: "{app}\addon"
Type: filesandordirs; Name: "{app}\frontend"
Type: filesandordirs; Name: "{app}\locks"
Type: filesandordirs; Name: "{app}\tools"
Type: filesandordirs; Name: "{app}\licenses"
Type: dirifempty; Name: "{app}"

#include "uninstall_data.iss"

[Code]
var
  DirPage: TInputDirWizardPage;
  GpuLine: String;
  OtherRank: Integer;
  UninstDataDir, UninstModelDir: String;
  RuntimeFailed: Boolean;

{ Silent installs (tests, distribution) should see a failure in the exit code. }
function GetCustomSetupExitCode: Integer;
begin
  Result := 0;
  if RuntimeFailed then
    Result := 1;
end;

function PrevValue(const Name, Default: String): String;
begin
  if not RegQueryStringValue(HKCU, 'Software\NV-AI', Name, Result) then
    Result := Default;
end;

function GetDataDir(Param: String): String;
begin
  Result := DirPage.Values[0];
end;

function GetModelDir(Param: String): String;
begin
  Result := DirPage.Values[1];
end;

{ Switches for install-runtime.ps1: which optional environments to set up. }
function RuntimeSwitches(Param: String): String;
begin
  { The console speaks the language of the setup, the Repair shortcut too (install-runtime.ps1 -Lang). }
  Result := ' -Lang ' + ActiveLanguage;
  { "Repair NVAI-open": stop NVAI-open while its packages change, and start it again afterwards if it was running. }
  if Param = 'repair' then
    Result := Result + ' -Relaunch';
  if WizardIsComponentSelected('mesh3d') then
    Result := Result + ' -With3D';
#if WithAddon == "1"
  if WizardIsComponentSelected('addon') then
    Result := Result + ' -WithAddon';
#endif
end;

function LastCommaPos(const S: String): Integer;
var
  I: Integer;
begin
  Result := 0;
  for I := Length(S) downto 1 do
    if S[I] = ',' then
    begin
      Result := I;
      exit;
    end;
end;

{ "NVIDIA GeForce GTX 1080, 6.1, 581.42" -> False: PyTorch with CUDA 13 computes from compute capability 7.5 on (GTX 16,
  RTX 20). Older cards compute through Vulkan since 1.9.16, see Test-OldNvidia in install-runtime.ps1. }
function CudaOk(const Line: String): Boolean;
var
  S: String;
  P: Integer;
begin
  S := Trim(Copy(Line, 1, LastCommaPos(Line) - 1));
  S := Trim(Copy(S, LastCommaPos(S) + 1, 10));
  P := Pos('.', S);
  Result := (P = 0) or (StrToIntDef(Copy(S, 1, P - 1), 99) * 10 + StrToIntDef(Copy(S, P + 1, 1), 0) >= 75);
end;

{ "NVIDIA GeForce RTX 5060 Ti, 12.0, 591.44" -> "NVIDIA GeForce RTX 5060 Ti" }
function CardOf(const Line: String): String;
begin
  Result := Copy(Line, 1, LastCommaPos(Line) - 1);
  Result := Trim(Copy(Result, 1, LastCommaPos(Result) - 1));
end;

{ One line per NVIDIA card; the first one counts, a card with CUDA before an older one. }
procedure CaptureCard(const S: String; const Error, FirstLine: Boolean);
begin
  if Error or (Trim(S) = '') then
    exit;
  if (GpuLine = '') or (not CudaOk(GpuLine) and CudaOk(Trim(S))) then
    GpuLine := Trim(S);
end;

{ "NVIDIA GeForce RTX 5060 Ti, 12.0, 591.44" -> True if the driver is new enough. }
function DriverOk(const Line: String; var Version: String): Boolean;
var
  P, Major, Minor: Integer;
begin
  Version := Trim(Copy(Line, LastCommaPos(Line) + 1, 20));
  P := Pos('.', Version);
  Major := StrToIntDef(Copy(Version, 1, P - 1), 0);
  Minor := StrToIntDef(Copy(Version, P + 1, 2), 0);
  Result := (Major > {#MinDriverMajor}) or ((Major = {#MinDriverMajor}) and (Minor >= {#MinDriverMinor}));
end;

{ An Intel Arc card of its own: "Arc" and a model number such as A770, B580 or B70. The graphics inside Core Ultra
  processors are called Arc too: "Arc(TM) Graphics", "Arc(TM) 140V GPU", "Arc(TM) B390 GPU". Same rule as Test-Arc in
  install-runtime.ps1. }
function IsArcCard(const Name: String): Boolean;
var
  Rest, Token: String;
  P, I, Digits: Integer;
begin
  Result := False;
  P := Pos('Arc', Name);
  if P = 0 then
    exit;
  Rest := Copy(Name, P + 3, Length(Name)) + ' ';
  Token := '';
  for I := 1 to Length(Rest) do
  begin
    if ((Rest[I] >= 'A') and (Rest[I] <= 'Z')) or ((Rest[I] >= 'a') and (Rest[I] <= 'z')) or
       ((Rest[I] >= '0') and (Rest[I] <= '9')) then
      Token := Token + Rest[I]
    else
    begin
      Digits := 0;
      while (Digits + 2 <= Length(Token)) and (Token[Digits + 2] >= '0') and (Token[Digits + 2] <= '9') do
        Digits := Digits + 1;
      if (Digits >= 2) and (Digits <= 3) and (Token[1] >= 'A') and (Token[1] <= 'E') and
         ((Length(Token) = Digits + 1) or ((Length(Token) = Digits + 2) and (Token[Length(Token)] = 'M'))) then
        Result := (Token <> 'B370') and (Token <> 'B390');
      Token := '';
    end;
  end;
end;

{ The card to compute on without NVIDIA, or '': a Radeon of its own, then an Intel Arc of its own, then the Radeon inside a
  Ryzen processor. Asked via WMI, like install-runtime.ps1 does. OtherRank: 3, 2, 1 in this order, 0 for none. }
function OtherCardName: String;
var
  Locator, Service, Items, Item: Variant;
  I, Rank, Best: Integer;
  Name: String;
begin
  Result := '';
  Best := 0;
  OtherRank := 0;
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Service := Locator.ConnectServer('.', 'root\CIMV2');
    Items := Service.ExecQuery('SELECT Name FROM Win32_VideoController');
    for I := 0 to Items.Count - 1 do
    begin
      Item := Items.ItemIndex(I);
      Name := Item.Name;
      Rank := 0;
      if (Pos('Radeon', Name) > 0) or (Pos('AMD', Name) > 0) then
      begin
        Rank := 1;
        if (Pos(' RX ', ' ' + Name + ' ') > 0) or (Pos(' PRO W', Uppercase(Name)) > 0) or (Pos('AI PRO', Uppercase(Name)) > 0) then
          Rank := 3;
      end
      else if IsArcCard(Name) then
        Rank := 2;
      if Rank > Best then
      begin
        Best := Rank;
        OtherRank := Rank;
        Result := Name;
      end;
    end;
  except
    Result := '';
  end;
end;

function InitializeSetup: Boolean;
var
  ResultCode: Integer;
  Version, OtherName, Text: String;
begin
  Result := True;
  GpuLine := '';
  try
    ExecAndLogOutput(ExpandConstant('{sys}\nvidia-smi.exe'),
      '--query-gpu=name,compute_cap,driver_version --format=csv,noheader', '',
      SW_HIDE, ewWaitUntilTerminated, ResultCode, @CaptureCard);
    { nvidia-smi stays behind when a card was removed without its driver; it then prints an error instead of a card. }
    if ResultCode <> 0 then
      GpuLine := '';
  except
    GpuLine := '';
  end;
  if (GpuLine = '') or not CudaOk(GpuLine) then
  begin
    { No NVIDIA card with CUDA: AMD Radeon (ROCm) and Intel Arc (Vulkan, since 1.9.15 named here) work too, an older GeForce
      as well (Vulkan, since 1.9.16), install-runtime.ps1. }
    OtherName := OtherCardName;
    if (GpuLine <> '') and (OtherRank < 2) then
    begin
      Log('GPU (Vulkan): ' + GpuLine);
      Result := SuppressibleMsgBox(FmtMessage(CustomMessage('OldGeForce'), [CardOf(GpuLine)]), mbInformation, MB_OKCANCEL, IDOK) = IDOK;
    end
    else if OtherName <> '' then
    begin
      Log('GPU: ' + OtherName);
      if IsArcCard(OtherName) then
        Text := CustomMessage('ArcGpu')
      else
        Text := CustomMessage('AmdGpu');
      Result := SuppressibleMsgBox(FmtMessage(Text, [OtherName]), mbInformation, MB_OKCANCEL, IDOK) = IDOK;
    end
    else
      Result := SuppressibleMsgBox(CustomMessage('NoGpu'), mbConfirmation, MB_YESNO, IDYES) = IDYES;
  end
  else if not DriverOk(GpuLine, Version) then
    { A line must not start with "[" - ISCC would read it as a section tag. }
    Result := SuppressibleMsgBox(FmtMessage(CustomMessage('OldDriver'), [CardOf(GpuLine), Version,
      '{#MinDriverMajor}.' + Format('%.2d', [{#MinDriverMinor}])]),
      mbConfirmation, MB_YESNO, IDYES) = IDYES
  else
    Log('GPU: ' + GpuLine);
end;

function IsInside(const Dir, Parent: String): Boolean;
var
  D, P: String;
begin
  D := AddBackslash(Lowercase(ExpandFileName(Dir)));
  P := AddBackslash(Lowercase(ExpandFileName(Parent)));
  Result := Copy(D, 1, Length(P)) = P;
end;

{ Never put data and models into the program folder: uninstalling removes it. }
function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = DirPage.ID then
    if IsInside(DirPage.Values[0], WizardDirValue) or IsInside(DirPage.Values[1], WizardDirValue) then
    begin
      SuppressibleMsgBox(FmtMessage(CustomMessage('DirInside'), [WizardDirValue]), mbError, MB_OK, IDOK);
      Result := False;
    end;
end;

procedure InitializeWizard;
begin
  DirPage := CreateInputDirPage(wpSelectDir, CustomMessage('DirCaption'),
    CustomMessage('DirDescription'), CustomMessage('DirSub'), False, '');
  DirPage.Add(CustomMessage('DirData'));
  DirPage.Add(CustomMessage('DirModels'));
  DirPage.Values[0] := PrevValue('DataDir', ExpandConstant('{localappdata}\NV-AI'));
  DirPage.Values[1] := PrevValue('ModelDir', ExpandConstant('{localappdata}\NV-AI\models'));
end;

function WebView2Installed: Boolean;
var
  Version: String;
begin
  Result :=
    (RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0')) or
    (RegQueryStringValue(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0'));
end;

function PhotoCraftInstalled: Boolean;
begin
  Result := RegKeyExists(HKLM, 'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\photocraft.exe') or
            RegKeyExists(HKCU, 'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\photocraft.exe');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
  OldApp: String;
begin
  Result := '';
  { On an update, first stop everything that runs from the old folder. }
  if RegQueryStringValue(HKCU, 'Software\NV-AI', 'InstallDir', OldApp) and
     FileExists(OldApp + '\stop-all.ps1') then
    Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
      '-NoProfile -ExecutionPolicy Bypass -File "' + OldApp + '\stop-all.ps1" -App "' + OldApp + '"',
      '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

procedure InstallWebView2;
var
  ResultCode: Integer;
begin
  try
    DownloadTemporaryFile('https://go.microsoft.com/fwlink/p/?LinkId=2124703',
      'MicrosoftEdgeWebview2Setup.exe', '', nil);
    Exec(ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe'), '/silent /install', '',
      SW_HIDE, ewWaitUntilTerminated, ResultCode);
    Log('WebView2 installer: exit ' + IntToStr(ResultCode));
  except
    Log('WebView2 not installed: ' + GetExceptionMessage);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
  ErrorCode: Integer;
begin
  if CurStep <> ssPostInstall then
    exit;
  ForceDirectories(GetDataDir(''));
  ForceDirectories(GetModelDir(''));
#if WithAddon == "1"
  if WizardIsComponentSelected('addon') then
  begin
    if not WebView2Installed then
      InstallWebView2;
    if not PhotoCraftInstalled then
      if SuppressibleMsgBox(CustomMessage('NoPhotoCraft'), mbInformation, MB_YESNO, IDNO) = IDYES then
        ShellExec('open', '{#PhotoCraftUrl}', '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
  end;
#endif
  WizardForm.StatusLabel.Caption := CustomMessage('RuntimeStatus');
  if not Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
       '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}') + '\install-runtime.ps1" -App "' +
       ExpandConstant('{app}') + '" -DataDir "' + GetDataDir('') + '" ' + RuntimeSwitches(''),
       ExpandConstant('{app}'), SW_SHOW, ewWaitUntilTerminated, ResultCode) or (ResultCode <> 0) then
  begin
    RuntimeFailed := True;
    SuppressibleMsgBox(FmtMessage(CustomMessage('RuntimeFailed'), [GetDataDir('') + '\install.log']),
      mbError, MB_OK, IDOK);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir, ModelDir: String;
begin
  { The registry key is already gone after usUninstall - remember the folders first. }
  if CurUninstallStep = usUninstall then
  begin
    UninstDataDir := PrevValue('DataDir', '');
    UninstModelDir := PrevValue('ModelDir', '');
    exit;
  end;
  if CurUninstallStep <> usPostUninstall then
    exit;
  DataDir := UninstDataDir;
  ModelDir := UninstModelDir;
  { Since 1.8.8 (uninstall_data.iss): separate questions for data and models ("No" by default, also when silent), model
    folders inside or next to the data stay unless chosen, and deleting needs a second "Yes". }
  AskAndDeleteUserData(DataDir, ModelDir);
end;
