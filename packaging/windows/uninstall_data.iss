; Deinstallieren: Daten und Modelle getrennt abfragen, vor dem Löschen noch einmal fragen (seit 1.8.8).
; Anlass: Ein Nutzer meldete auf Reddit, beim Deinstallieren seien seine Modelle gelöscht worden. Vorher fragte eine
; einzige Frage nach „den Daten“ und löschte bei „Ja“ Daten und Modelle zusammen. Nutzer 7.12.2026: „es soll warnen beim
; deinstallieren, dass model auch gelöscht werden (wenn ausgewählt), und checken ob die im gleichem ordner wie data liegen,
; wenn ja und nicht ausgewählt worden sind, sollen die Models erhalten bleiben. Vor dem löschen nochmal fragen“.
; Eingebunden von nvai-setup.iss und vom Prüfprogramm test-uninstall.iss.

[CustomMessages]
en.DeleteDataQ=Also delete your images, videos, Studio projects and settings?%n%n%1%n%nWith "No" (recommended) they are kept for a later installation.
de.DeleteDataQ=Auch deine Bilder, Videos, Studio-Projekte und Einstellungen löschen?%n%n%1%n%nBei „Nein“ (empfohlen) bleiben sie für eine spätere Installation erhalten.
en.DeleteModelsQ=Also delete ALL downloaded models?%n%n%1%n%nWarning: models are often many gigabytes and take hours to download again. With "No" (recommended) they are kept, also when they lie in the same folder as the data.
de.DeleteModelsQ=Auch ALLE geladenen Modelle löschen?%n%n%1%n%nAchtung: Modelle sind oft viele Gigabyte groß und brauchen Stunden, um sie neu zu laden. Bei „Nein“ (empfohlen) bleiben sie erhalten, auch wenn sie im selben Ordner wie die Daten liegen.
en.DeleteSure=Are you sure? This deletes for good:%n%n%1%n%nIt cannot be undone.
de.DeleteSure=Sicher? Endgültig gelöscht werden:%n%n%1%n%nDas lässt sich nicht rückgängig machen.
en.SureData=Images, videos, projects and settings: %1
de.SureData=Bilder, Videos, Projekte und Einstellungen: %1
en.SureModels=ALL models: %1
de.SureModels=ALLE Modelle: %1
en.SureModelsKept=(the models in it are kept)
de.SureModelsKept=(die Modelle darin bleiben erhalten)

[Code]
const
  { Ordner, in denen NVAI-open Modelle ablegt: ComfyUIs Modellordner, die eigenen Worker (Katalog „target“), MiniMax
    (veda), die Audio-Modelle des Bereichs Audio und der Hugging-Face-Zwischenspeicher (.cache). Kleinschreibung, durch ;
    getrennt. Neue Modellordner hier nachtragen, sonst löscht „nur Daten“ sie mit. }
  ModelFolderNames = ';checkpoints;loras;diffusion_models;unet;vae;vae_approx;text_encoders;clip;clip_vision;controlnet;' +
    'upscale_models;latent_upscale_models;model_patches;frame_interpolation;embeddings;style_models;hypernetworks;' +
    'gligen;photomaker;audio_encoders;audio_vae;diffusers;audiocpp;jeveration;qwen3-tts;triposg;trellis2_bf16;' +
    'models;veda;audio-modelle;.cache;';

function NormPath(P: String): String;
begin
  Result := Lowercase(RemoveBackslashUnlessRoot(ExpandFileName(P)));
end;

function SamePath(A, B: String): Boolean;
begin
  Result := (A <> '') and (B <> '') and (NormPath(A) = NormPath(B));
end;

{ True, wenn Child derselbe Ordner wie Parent ist oder darunter liegt. }
function IsWithin(Child, Parent: String): Boolean;
begin
  Result := (Child <> '') and (Parent <> '') and
    (Pos(AddBackslash(NormPath(Parent)), AddBackslash(NormPath(Child))) = 1);
end;

function IsModelFolderName(Name: String): Boolean;
begin
  Result := Pos(';' + Lowercase(Name) + ';', ModelFolderNames) > 0;
end;

{ Daten ohne die Modelle: jeder Eintrag des Datenordners, außer dem Modellordner (liegt er darin) und den
  Modell-Unterordnern. Der Datenordner selbst bleibt stehen, wenn noch Modelle darin liegen. }
procedure DeleteDataKeepModels(DataDir, ModelDir: String);
var
  F: TFindRec;
  Path: String;
begin
  if FindFirst(AddBackslash(DataDir) + '*', F) then
  try
    repeat
      if (F.Name <> '.') and (F.Name <> '..') then
      begin
        Path := AddBackslash(DataDir) + F.Name;
        if not (IsWithin(ModelDir, Path) or
                (((F.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0) and IsModelFolderName(F.Name))) then
        begin
          if (F.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0 then
            DelTree(Path, True, True, True)
          else
            DeleteFile(Path);
        end;
      end;
    until not FindNext(F);
  finally
    FindClose(F);
  end;
  RemoveDir(DataDir);   { nur, wenn er jetzt leer ist }
end;

{ Die Modelle: der ganze Modellordner, wenn die Daten nicht darin liegen; sonst nur seine Modell-Unterordner. Dazu die
  Audio-Modelle, die immer im Datenordner liegen. }
procedure DeleteModels(DataDir, ModelDir: String);
var
  F: TFindRec;
  Path: String;
begin
  if (ModelDir <> '') and DirExists(ModelDir) then
  begin
    if IsWithin(DataDir, ModelDir) then
    begin
      if FindFirst(AddBackslash(ModelDir) + '*', F) then
      try
        repeat
          if (F.Name <> '.') and (F.Name <> '..') and ((F.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0) and
             IsModelFolderName(F.Name) then
          begin
            Path := AddBackslash(ModelDir) + F.Name;
            if not IsWithin(DataDir, Path) then
              DelTree(Path, True, True, True);
          end;
        until not FindNext(F);
      finally
        FindClose(F);
      end;
    end
    else
      DelTree(ModelDir, True, True, True);
  end;
  if (DataDir <> '') and DirExists(AddBackslash(DataDir) + 'Audio-Modelle') then
    DelTree(AddBackslash(DataDir) + 'Audio-Modelle', True, True, True);
end;

{ Fragt getrennt nach Daten und Modellen (Vorgabe jeweils „Nein“, auch still) und vor dem Löschen noch einmal. }
procedure AskAndDeleteUserData(DataDir, ModelDir: String);
var
  HasData, HasModels, DelData, DelModels: Boolean;
  What: String;
begin
  HasData := (DataDir <> '') and DirExists(DataDir);
  HasModels := (ModelDir <> '') and DirExists(ModelDir);
  DelData := False;
  DelModels := False;
  if HasData then
    DelData := SuppressibleMsgBox(FmtMessage(CustomMessage('DeleteDataQ'), [DataDir]),
      mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES;
  if HasModels then
    DelModels := SuppressibleMsgBox(FmtMessage(CustomMessage('DeleteModelsQ'), [ModelDir]),
      mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES;
  if not (DelData or DelModels) then
    exit;
  What := '';
  if DelData then
  begin
    What := FmtMessage(CustomMessage('SureData'), [DataDir]);
    if HasModels and not DelModels and IsWithin(ModelDir, DataDir) then
      What := What + #13#10 + CustomMessage('SureModelsKept');
  end;
  if DelModels then
  begin
    if What <> '' then
      What := What + #13#10;
    What := What + FmtMessage(CustomMessage('SureModels'), [ModelDir]);
  end;
  if SuppressibleMsgBox(FmtMessage(CustomMessage('DeleteSure'), [What]),
     mbError, MB_YESNO or MB_DEFBUTTON2, IDNO) <> IDYES then
    exit;
  if DelModels then
    DeleteModels(DataDir, ModelDir);
  if DelData then
  begin
    if DelModels then
      DelTree(DataDir, True, True, True)
    else
      DeleteDataKeepModels(DataDir, ModelDir);
  end;
end;
