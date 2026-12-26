# Ein Foto, das spricht

*English: [../TALKING_PHOTO.md](../TALKING_PHOTO.md)*

Gib NVAI-open ein Porträt und einen Satz, und die Person auf dem Foto sagt ihn: Die Sprecherstimme spricht den Satz,
dann bewegt TalkingHead Lippen, Kopf und Lider passend zur Stimme. Das Gesicht kommt zurück ins Originalfoto, der Rest
des Bildes bleibt genau, wie er war.

<p align="center"><img src="../images/talking-photo.webp" width="420" alt="Ein erzeugtes Foto einer Bäckerin spricht einen Satz; Lippen, Kopf und Lider bewegen sich mit der Stimme"></p>
<p align="center"><sub>Das Beispiel als GIF, ohne Ton. MP4 mit Ton: <a href="../videos/talking-photo-de.mp4">Deutsch</a> (1 MB) · <a href="../videos/talking-photo-en.mp4">Englisch</a> (1 MB).</sub></p>

![Das Foto und vier Momente, in denen es spricht: Der Mund öffnet und schließt sich mit den Worten](../images/talking-photo-de.jpg)

Das Foto in diesem Beispiel ist mit NVAI-open erzeugt (Krea 2): Diese Bäckerin gibt es nicht. Nimm nur Fotos von
Menschen, die damit einverstanden sind, und übernimm Stimmen nur aus Aufnahmen, deren Sprecher zugestimmt haben.

## Was du brauchst

| | |
|---|---|
| TalkingHead (`talkinghead-ampixa`) | bewegt das Gesicht; 0,4 GB Download unter „Modelle“, Apache-2.0 |
| Qwen3-TTS (Sprecherstimme) | spricht den Text; nicht nötig, wenn du eine Aufnahme mitbringst |
| audio.cpp | rechnet TalkingHead über Vulkan; 58 MB, lädt sich beim ersten Mal selbst |
| Zeit | gemessen auf einer RTX 5060 Ti: ein Satz von 6,4 s in 41 s samt Stimme; der erste Auftrag einer Sitzung dauert länger (Laden) |

Es läuft auf jeder Grafikkarte, die NVAI-open unterstützt, NVIDIA, AMD Radeon und Intel, ohne ComfyUI.

**Foto, das spricht, oder LongCat?** TalkingHead bewegt nur das Gesicht, ist schnell und läuft auf jeder Karte. Sollen sich auch
Oberkörper und Hände bewegen und die Lippen so genau wie möglich sitzen, nimm
[LongCat-Video-Avatar](MODELLE.md#longcat-video-avatar-16-jemand-spricht-deine-aufnahme): Generieren → Video, mit dem Foto als
Startbild und dem Satz als Aufnahme. Es braucht eine NVIDIA-Karte mit 16 GB oder eine [gemietete](REMOTE_GPU.md) und rechnete an
4,8 Sekunden 8,5 Minuten auf einer RTX 4080 SUPER. Der Knopf dafür steht direkt unter dem Foto. Auf dem Mac gibt es nur LongCat,
auf einem gemieteten Server.

## Schritt für Schritt

1. **Generieren → Sprache.** Unter „Foto, das spricht“ auf „Wählen“ klicken und eines deiner Bilder nehmen, eines
   hineinziehen oder „Bild hochladen“. Unter jedem Bild-Ergebnis gibt es auch den nächsten Schritt „🗣 Sprechen
   lassen“, der dasselbe tut.
2. **Text und Stimme.** Schreiben, was die Person sagt. Die Stimme in einem Satz beschreiben (Geschlecht, Alter,
   Tonlage, Tempo, Stimmung) oder aus einer Aufnahme übernehmen. Die Sprache wählen.
3. **Qualität.** „Genau“ (Vorgabe) nimmt den größeren Renderer; „Schnell“ ist zwei- bis zweieinhalbmal so schnell
   und etwas weicher, gut zum Ausprobieren.
4. **Foto sprechen lassen.** Der Knopf nennt die erwartete Zeit. Erst entsteht der Satz, dann bewegt sich das Gesicht.

![Der Reiter Sprache mit einem Foto unter „Foto, das spricht“, dem Text und der Stimmbeschreibung](../images/talking-photo-ui-input-de.jpg)

5. **Das Ergebnis** ist ein Video in der Größe des Fotos (größere Fotos werden auf 2 Megapixel verkleinert), 25 Bilder
   je Sekunde, mit dem Ton; die Sprachaufnahme kommt als zweites Ergebnis mit. Darunter: „⤡ Hochskalieren“ (RelayVSR,
   doppelte Größe) und „➜ Ins Studio“.

![Das Ergebnis: das sprechende Video, die Sprachaufnahme und die nächsten Schritte](../images/talking-photo-ui-result-de.jpg)

### Mit einer Aufnahme, die du schon hast

Unter einer Sprachaufnahme nimmt der nächste Schritt „🗣 Foto sprechen lassen“ diese Aufnahme, wie sie ist: das Foto
wählen, dann „Foto sprechen lassen“. Über MCP und REST geht jede Aufnahme (Tondatei, Video mit Ton, Upload), höchstens
30 s je Auftrag; eine längere Aufnahme oder ein längerer Text wird nach 30 s abgeschnitten (die Oberfläche warnt ab
rund 420 Zeichen).

## Was ein gutes Foto ausmacht

- **Ein Gesicht, von vorn,** nicht abgewandt und nicht winzig im Bild: Kopf und Schultern oder eine halbnahe
  Einstellung.
- **Mund geschlossen** auf dem Foto: TalkingHead öffnet ihn mit den Worten.
- Scharf und gleichmäßig beleuchtet. Hände oder Gegenstände vor dem Gesicht stören.

## Sprache

TalkingHead ist auf Englisch und Nepali trainiert. Andere Sprachen gehen; die Lippen im Ergebnis ansehen. Die
Sprecherstimme (Qwen3-TTS) spricht zehn Sprachen, darunter Deutsch und Englisch.

## Für Agenten und Programme

MCP: `talking_photo(image_asset_id, text=…, voice=…)`, oder mit `audio_asset_id` für eine Aufnahme. REST:

```bash
curl -X POST http://127.0.0.1:8100/api/generate/talking-photo -H "Content-Type: application/json" -d '{
  "image_asset_id": "<Foto>", "text": "Guten Morgen! Die Brötchen sind frisch aus dem Ofen.",
  "voice": "eine warme, freundliche Frauenstimme, etwa vierzig", "language": "de"}'
```

Weitere Optionen: `quality` („full“ oder „fast“), `emotion` (neutral, happy, sad, angry, surprise, fear, disgust,
contempt), `head_motion` (0 bis 2, Vorgabe 1), `gestures: true` (Nicken und Kopfneigen aus der Betonung), `seed`.

## Hintergrund und Lizenz

TalkingHead von Ampixa (Apache-2.0) ist eine destillierte Fassung von Ditto (Ant Group, Apache-2.0) mit dem Renderer
von LivePortrait (MIT); das Gesicht findet MediaPipe (Apache-2.0). NVAI-open rechnet es über audio.cpp (Apache-2.0).
audio.cpp kann auch DITTO; NVAI-open nutzt es nicht, weil es InsightFace braucht, dessen Modelle nur für die Forschung
freigegeben sind. Messwerte und Einzelheiten: [MODELLE.md](MODELLE.md#sprechendes-foto-seit-180).
