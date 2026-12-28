*[English version](../REMOTE_GPU.md)*

# Auf einem gemieteten Server rechnen (Remote-GPU)

Reicht deine Grafikkarte nicht, rechnet NVAI-open Bilder, Videos und Musik auf einem Linux-Server mit NVIDIA-Karte, den du
stundenweise mietest. NVAI-open selbst, deine Projekte und alle Ergebnisse bleiben auf deinem PC, nur das Rechnen läuft dort.

Gedacht ist das für das große Projekt, das dein PC nicht schafft, für einen Termin oder für einen PC ohne starke Karte: für
ein paar Stunden eine Karte mieten, den Film fertig machen, wieder abgeben. Die Kontrolle behältst du: Du wählst Anbieter, Karte
und Modelle, und ein NVAI-open-Dienst sitzt nicht dazwischen.

**Lieber erst ansehen?** Das [Tutorial](tutorials/remote-gpu.md) zeigt den ganzen Weg in unter zwei Minuten (Video auf Englisch).

Das ist freiwillig. Ohne angemeldeten Server bleibt alles auf deinem Rechner, wie bisher.

![„Modelle“ → „Remote-GPU“ nach dem automatischen Einrichten: Der Server hat ein Probebild gerechnet](../images/remote-gpu-de.jpg)

## Zuerst: Ist der Anbieter privat genug für dich?

Auf deinem PC bleibt alles bei dir, auf einem gemieteten Server nicht mehr: Prompts, Bilder, Aufnahmen und eigene LoRAs eines
Auftrags gehen dorthin, und wer den Rechner betreibt, kommt technisch an sie heran. Informiere dich also vor dem Mieten:

- Wem gehört der Rechner, einer Firma oder einer Privatperson?
- In welchem Land steht er, und welches Recht gilt dort?
- Was sagt die Datenschutzerklärung, und gibt es einen Vertrag zur Auftragsverarbeitung (AVV)?

Fotos und Stimmen anderer Menschen nur hochladen, wenn sie einverstanden sind.

## Was der Server können muss

- **Linux auf x86-64.** Getestet mit Ubuntu 24.04.
- **Eine NVIDIA-Karte mit Treiber 580 oder neuer.** 24 bis 32 GB Grafikspeicher lohnen die Miete. Die Fassung der Modelle
  wählt NVAI-open selbst: INT8 auf einer RTX 30 oder 40, NVFP4 auf einer RTX 50.
- **32 GB Arbeitsspeicher oder mehr.** Unter 60 GB lässt NVAI-open ComfyUI die Modelle von der Platte lesen, statt sie im
  Speicher zu halten. So reichen 32 GB für LTX-2.5 in Full HD.
- **Voller SSH-Zugang**, mit Passwort oder mit SSH-Schlüssel.
- **Mindestens 60 GB freier Speicherplatz**, besser 120 GB: Das Einrichten braucht 6,5 GB, FLUX 3 für Startbilder 18 GB,
  LTX-2.5 für Videos 40 GB, LongCat für Menschen, die eine Aufnahme sprechen, 27 GB.

## Anbieter

Niemand davon sponsert NVAI-open, und das hier ist eine Orientierung, keine Garantie. Gelesen auf den Seiten der Anbieter am
25.12.2026, Preise ändern sich.

| Anbieter | Wo, und was du wissen solltest |
|---|---|
| [Trooper.AI](https://www.trooper.ai/) | Deutschland, Rechenzentren in Deutschland, den Niederlanden und Frankreich. Eigener Rechner je Mieter, Abrechnung nach Stunden, Anmeldung mit Passwort. Eingefroren kostet er weiter 10 %, angehalten 35 %. |
| [Verda](https://verda.com/) | Finnland (früher DataCrunch), Rechenzentren in Helsinki und Hamburg. 32 GB ab rund 1 US-$ je Stunde, Anmeldung mit SSH-Schlüssel. Auch ausgeschaltet kostet der Server weiter, bis du ihn löschst. |
| [Hetzner](https://www.hetzner.com/dedicated-rootserver/matrix-gpu/) | Deutschland, der GPU-Server mit 24 GB (GEX45) steht in Helsinki. Eigener Rechner für rund 214 € im Monat, dazu einmal 209 € Einrichtung, alles ohne MwSt. Eher für Dauernutzer. |
| [RunPod](https://www.runpod.io/) | USA, Abrechnung nach Sekunden. „Secure Cloud“ nehmen, diese Rechner stehen in Rechenzentren; in der „Community Cloud“ gehören sie anderen Leuten. Anmeldung mit SSH-Schlüssel. |
| [Vast.ai](https://vast.ai/) | USA, ein Marktplatz: Die Rechner gehören Firmen und Privatleuten. Für alles Persönliche nur „Secure Cloud“ wählen. Anmeldung mit SSH-Schlüssel, der Speicherplatz kostet auch angehalten. |

## Anmelden, Schritt für Schritt

1. **Server mieten und starten,** beim Anbieter. Unter „SSH“ steht dort ein Befehl wie
   `ssh name@connect01.example.com -p 22001`. Den kopieren.
2. **„Modelle“ → „Remote-GPU“ aufklappen.** Der Knopf **Remote-GPU anmelden …** im Menü der Speicher-Anzeige oben rechts führt
   auch dorthin.
3. **Befehl einfügen,** ins erste Feld; Adresse, Port und Benutzer füllen sich von selbst. Dazu das Passwort und, wenn du
   magst, den Preis je Stunde: Dann zeigt NVAI-open, was der Server bisher gekostet hat. **Verbinden und prüfen**.
   - Das Passwort wird nur dieses eine Mal gebraucht: NVAI-open trägt damit seinen eigenen SSH-Schlüssel ein und speichert
     es nicht.
   - Dein Anbieter verlangt einen SSH-Schlüssel statt eines Passworts? Die Zeile unter den Feldern aufklappen: Dort steht der
     Schlüssel deines NVAI-open zum Kopieren. Das Passwort bleibt dann leer.
4. **Wählen, was du dort machen möchtest.** Je Vorhaben nennt NVAI-open das Modell, das am besten zur Karte des Servers passt,
   mit Größe, Lizenz und geschätzter Zeit; Video mit Ton und Startbilder sind schon angehakt.
5. **Alles automatisch einrichten.** Ein Knopf, danach läuft von selbst:
   - ComfyUI und PyTorch kommen dort in einen eigenen Ordner (`~/nvai-remote`), alles andere auf dem Server bleibt, wie es ist.
     In einem Rechenzentrum dauerte das 76 Sekunden.
   - Der Server lädt die Modelle selbst, nicht über deinen Anschluss. Braucht ein Modell dein Hugging-Face-Token, gibt dein PC
     nur einen Link auf die Datei weiter, der abläuft. Das Token verlässt deinen PC nie.
   - NVAI-open schaltet auf den Server um und rechnet ein Probebild, damit du siehst, dass alles geht.

   Das Fenster kannst du dabei schließen. Klappt etwas nicht, steht der Grund da, und **Weiter** macht bei diesem Schritt weiter.
6. **Wählen, wo gerechnet wird:** unter **Server** oder, für den schnellen Wechsel, im Menü der Speicher-Anzeige. Solange der
   Server rechnet, steht oben **Remote**, und die Anzeige gilt für seinen Speicher.

![Was möchtest du auf dem Server machen? Vorhaben mit Modell, Größe und Zeit, darunter der Knopf „Alles automatisch einrichten“](../images/remote-gpu-setup-de.jpg)

Danach arbeitest du wie gewohnt, beim Generieren und im Studio. Damit du immer siehst, wo etwas rechnet, tragen das Projekt, das
Modell jeder Szene, die Modellwahl beim Generieren und fertige Clips die Marke **Remote: Name deines Servers**. Nennt ein Projekt ein
Modell in einer Fassung, die der Server nicht hat, zum Beispiel NVFP4 für deine RTX 50, während dort INT8 liegt, nimmt die Szene
die Fassung auf dem Server und sagt es dazu.

![Das Menü der Speicher-Anzeige mit der Auswahl](../images/remote-gpu-menu-de.jpg)

## Modelle und Speicher auf dem Server

![Modelle und Speicher: wie voll der Server ist, was den Platz belegt, und Modelle zum Laden](../images/remote-gpu-models-de.jpg)

- **Der Balken** zeigt, wie voll die Platte des Servers ist: Modelle, ComfyUI und PyTorch von NVAI-open, Übriges, freier Platz.
- **Darunter steht jedes Modell mit seiner Größe,** einzeln zu löschen. Dateien, die sich mehrere Modelle teilen, stehen extra.
  Abgebrochene Downloads findest du unter „Ohne fertiges Modell“.
- **Laden geht auch, während dein PC rechnet,** umschalten musst du dafür nicht. Passt ein Modell nicht mehr darauf, steht das
  dort, bevor du anfängst.

## Wie schnell ist das?

Gemessen auf einem gemieteten Server mit einer RTX 4080 SUPER (32 GB, INT8-Fassungen, 4 Kerne, 32 GB Arbeitsspeicher), daneben
eine RTX 5060 Ti mit 16 GB zu Hause (NVFP4-Fassungen). Alle Zeiten samt Übertragen der Eingaben und Holen des Ergebnisses:

| Auftrag | gemietete RTX 4080 SUPER 32 GB | RTX 5060 Ti 16 GB |
|---|---|---|
| Bild 1024 × 1024, FLUX 3, neuer Prompt / gleicher Prompt, neuer Seed | 24 s / 5 s | 30 s / 13 bis 16 s |
| Bild mit Referenz bearbeiten, FLUX 3 | 28 s | 45 s |
| Video 1280 × 704, 5 s mit Ton, LTX-2.5 | 48 s | 76 s |
| Video 1920 × 1088, 5 s, Standard / beste Qualität (DFR) | 108 s / 142 s | 160 s / 217 s |
| Video 1920 × 1088, beste Qualität, 10 s / 15 s am Stück | 4:06 min / 6:07 min | passt nicht |
| Jemand spricht eine Aufnahme, 1280 × 704, LongCat mit Spark, 4 s / 6 s | 3,5 min / 5,1 min | 6,5 min / 10,5 min |

Das erste Video nach einem Bild dauert rund 40 s länger, weil der Server erst das andere Modell lädt. Also zuerst alle
Startbilder, dann alle Videos; das Studio macht das von selbst so. (25. Dezember 2026 mit ComfyUI 0.46; beste Qualität, die
langen Clips und LongCat 28. Dezember 2026 mit ComfyUI 0.50.)

## Was rechnet wo

| Auf dem Server | Auf deinem PC |
|---|---|
| Bilder und Startbilder, Videos mit Ton, Menschen, die eine Aufnahme sprechen (LongCat), Musik und Geräusche | Stimmen, Gesang, sprechendes Foto, 3D-Modelle, Schnitt und Export, LoRA-Training, Ton-Werkzeuge |

Musik und Geräusche brauchen ein Tonmodell auf dem Server. Solange dort keins liegt, auf deinem PC aber schon, rechnen sie auf
deinem PC; das dauert dort nur Sekunden.

Für einen Auftrag kopiert NVAI-open die nötigen Dateien auf den Server, holt das Ergebnis und löscht dort beides. Es bleiben nur
ComfyUI und die Modelle. Die Verbindung ist verschlüsselt (SSH).

Reißt die Verbindung ab, rechnet der Server weiter: NVAI-open verbindet sich neu und holt das Ergebnis. Bleibt der Server selbst
stehen, setzt **Fortsetzen** im Verlauf Videos mit LTX-2.5 und Wan 2.2 nach dem letzten fertigen Durchgang fort.

Zwei Rechner dürfen sich einen Server teilen, auch ein Windows-PC und ein Mac. Jeder Auftrag wartet, bis der vorige fertig ist, und
NVAI-open sagt dir, solange deiner wartet. Schaltet einer um oder beendet er NVAI-open, rechnet der Auftrag des anderen weiter, und
ein Abbruch trifft nur den eigenen. Beide brauchen 1.12.3 oder neuer: Mit einer älteren Fassung endet beim Umschalten auch der Auftrag
des anderen. Wer den Server anhält, beendet dort alles. Deshalb sieht NVAI-open vorher nach und sagt dir, wenn gerade jemand anderes
rechnet.

## Auf dem Mac

NVAI-open für Mac kann das alles auch, an derselben Stelle und mit denselben Knöpfen. Zwei Dinge sind anders:

- **Auf dem Server läuft auch das Rechenprogramm von NVAI-open.** Die Mac-App ist eine native App ohne Python, sie gibt deshalb
  den ganzen Auftrag ab: Das Programm, das auf einem Windows-PC rechnet, liegt dort neben ComfyUI, in `~/nvai-remote/app`. Es
  hört nur auf dem Server selbst zu, antwortet nur mit einem Schlüssel, der bei jedem Start neu ist, und beendet sich nach 15
  Minuten ohne Arbeit. Ist ein Auftrag fertig, holt der Mac das Ergebnis und löscht dort alles, was dazu gehört. Ein abgebrochener
  Auftrag, der sich fortsetzen lässt, behält seine Dateien dort; löschst du ihn aus dem Verlauf, räumt der nächste Auftrag sie weg. Lässt du
  beim Abmelden aufräumen, gehen das Programm und der Schlüssel, dazu die Modelle und ComfyUI, wenn kein anderer Rechner sie mitnutzt.
- **Was wo rechnet:** auf dem Server Bilder und Videos mit Ton, Personen, die eine Aufnahme sprechen, Fotos restaurieren und
  schärfen, Prompts ausbauen, die Werkzeuge für ein fertiges Video, Produktdruck wiederherstellen, dazu Musik und Geräusche,
  sobald dort ein Tonmodell liegt. Auf deinem Mac: Stimmen, Schnitt und Export, die Prüfung neuer Takes, Ton-Forensik und
  alles mit den Modellen deines Macs, die du weiter wählen kannst.

## So bleibt dein Server zu

Ein gemieteter Server steht im Internet, und nach offenen wird dort den ganzen Tag gesucht. Das ComfyUI von NVAI-open ist von
außen nicht erreichbar: Es hört nur auf dem Server selbst zu, dein PC spricht mit ihm über die SSH-Verbindung. Der Rest liegt
bei dir:

- **Lass die Firewall deines Anbieters an.** NVAI-open braucht nur den SSH-Zugang und keinen weiteren offenen Port. Eine Sperre
  auf deine eigene Adresse ist nicht nötig, bei vielen Anschlüssen ändert sie sich jede Nacht. Manche Anbieter bitten darum,
  auf dem Server selbst keine weitere Firewall einzurichten, weil man sich damit aussperren kann.
- **Ein vorinstalliertes ComfyUI oder Jupyter nie ohne Passwort laufen lassen.** Passwort setzen oder abschalten. Wer es
  erreicht, rechnet auf deine Kosten und kommt an deine Dateien. **Sicherheit** im selben Reiter zeigt, was NVAI-open auf dem
  Server findet. Es sieht nach, wenn du den Reiter öffnest, wenn du dorthin umschaltest und bei **Jetzt prüfen**; ein offenes
  steht auch als Warnung im Menü der Speicher-Anzeige.
- **Du nutzt dieses ComfyUI selbst?** Lass es nur auf dem Server zuhören (`--listen 127.0.0.1`) und öffne es über die
  SSH-Verbindung: `ssh -L 18188:127.0.0.1:8188 name@connect01.example.com -p 22001`, dann im Browser http://127.0.0.1:18188.
  Für 8188 den Port einsetzen, den dein ComfyUI wirklich benutzt.
- **Ein SSH-Schlüssel ist sicherer als ein Passwort.** NVAI-open trägt seinen beim Anmelden ein. Bietet dein Anbieter an, die
  Anmeldung mit Passwort abzuschalten, geht das danach; behalte aber einen zweiten Weg hinein, etwa seine Web-Konsole. Nach
  einer neuen Windows-Installation hat NVAI-open einen neuen Schlüssel.
- **Passwort und API-Schlüssel des Anbieters nie weitergeben.** Mit dem Schlüssel lassen sich Server auf deine Rechnung mieten.
  Trägst du ihn unter **Kosten im Griff** ein, bleibt er verschlüsselt auf deinem PC und geht nur an diesen Anbieter.

## Was es kostet

Der Server kostet, solange er läuft, auch wenn nichts rechnet. NVAI-open hält ihn nie von selbst an, auch nicht, wenn du es
beendest. Es hilft dir, den Überblick zu behalten:

- **Es erinnert dich.** Hat dort 20 Minuten nichts gerechnet, steht oben ein Balken, mit den Kosten dieser Zeit. Beendest du
  NVAI-open, während der Server läuft, sagt dir das auch eine Meldung.
- **Du hältst ihn gleich hier an,** bisher bei Trooper.AI. Unter **Kosten im Griff** einmal deinen API-Schlüssel eintragen
  (READ + WRITE, der Link zum Erstellen steht daneben). Danach findest du dort **Jetzt anhalten** und **Starten**. Vor dem
  Anhalten fragt es einmal nach und sagt dir, wie oft du das zuletzt getan hast, denn zu häufiges Anhalten und Starten mag nicht jeder
  Anbieter. Einen angehaltenen Server startet der nächste Auftrag von selbst. NVAI-open mietet und kündigt mit dem Schlüssel nichts, und es friert
  den Server nie ein (warum, steht weiter unten).
- **Bei anderen Anbietern** hältst du ihn dort an; kennt NVAI-open den Anbieter, steht der Link unter **Server**.

![Kosten im Griff: die Erinnerung, der Start für einen Auftrag, die Regeln des Anbieters und der Knopf zum Anhalten](../images/remote-gpu-costs-de.jpg)

Viele berechnen auch einen angehaltenen Server, weil deine Daten auf der Platte bleiben und oft auch die Karte für dich reserviert
ist. Bei Trooper.AI sind es 35 %, wenn nach Stunden abgerechnet wird. Brauchst du den Server nur ab und zu, sieh dir diesen Preis
zuerst an. Brauchst du ihn tagelang nicht, ist Kündigen günstiger; deine Modelle dort sind dann weg und laden beim nächsten Mal neu.

## Jeder Anbieter hat Regeln

Lies die Bedingungen deines Anbieters, bevor du mietest, und halte dich daran. Sonst kann er deinen Server oder sogar dein Konto
sperren. Das haben wir bei Trooper.AI gelernt:

- **Friere ihn nicht ein.** Eingefroren kostet ein Server weniger als angehalten (10 statt 35 %), das klingt verlockend. Aber nach drei
  Starts aus dem Eingefrorenen in drei Stunden oder neun in zwölf bleibt er zwölf Stunden lang gesperrt. In der Dokumentation steht das
  nicht, wir sind bei eigenen Tests hineingelaufen. NVAI-open friert deinen Server deshalb nie ein und hat keinen Knopf dafür. Tu es
  auf der Seite des Anbieters nur, wenn du den Server länger nicht brauchst.
- **Für eine Pause halte ihn an.** Die Karte [bleibt für dich reserviert](https://www.trooper.ai/docs/blibs/status), und der Server startet
  schnell wieder. Nach sechs Tagen am Stück darf der Anbieter einen angehaltenen Server selbst einfrieren
  ([Bedingungen](https://www.trooper.ai/terms), 4.8).
- **Aber halte ihn nicht zu oft an.** Eine Zahl dafür kennen wir nicht, nur die fürs Einfrieren. Einen Server, der ständig stoppt und
  startet, kann der Anbieter trotzdem als Missbrauch werten. In einer kurzen Pause lass ihn einfach laufen: Eine Stunde für 0,64 € ist
  billiger als ein gesperrter Abend.
- **Keine Port-Scans und kein Abklopfen der Technik des Anbieters.** Beides verbieten die
  [Bedingungen](https://www.trooper.ai/terms) (4.3 bis 4.6). NVAI-open sieht sich nur deine eigenen Programme auf dem Server an, über
  deinen eigenen Zugang und nie von außen.
- **Lösche den Server nicht, um eine Sperre zu umgehen.** Wer Server oft löscht oder zurücksetzt, bei dem kann der Anbieter annehmen,
  dass er seine Technik ausforscht, und das kann dich dein Konto kosten. Deine Modelle wären außerdem weg.

NVAI-open zählt die Starts aus dem Eingefrorenen mit, die es sieht, warnt dich, bevor es eng wird, und sagt dir, wenn ein Start gesperrt ist und ab wann es
wieder geht. Solange fragt es nicht weiter nach. Bis dahin rechnet deine eigene Karte: oben in der Speicheranzeige **Dieser PC**
wählen. KI-Agenten, die mit NVAI-open arbeiten, bekommen diese Regeln auch.

## Wenn sich etwas ändert

- **Neue Adresse oder neuer Port,** etwa wenn er eingefroren war: Mit deinem API-Schlüssel trägt NVAI-open das selbst nach, sonst
  **Adresse oder Preis ändern …** unter **Server**. NVAI-open prüft, ob es wirklich derselbe Server ist.
- **Nach einem Update von NVAI-open** bekommt der Server beim nächsten Auftrag den passenden Stand, deine Modelle dort bleiben. Teilen
  sich zwei Rechner den Server, aktualisiere NVAI-open auf beiden, sonst richtet ihn jeder wieder nach seinem Stand ein.
- **Der Server nimmt dein Passwort nicht an?** Dann antwortet er, Adresse und Port stimmen also. Kopiere das Passwort noch einmal beim
  Anbieter und nicht aus einer Chat-Nachricht, dort gehen leicht Zeichen verloren. Es geht auch ohne: Unter den Feldern „Dein Anbieter
  verlangt einen SSH-Schlüssel statt eines Passworts?“ öffnen und die Zeile beim Anbieter eintragen.
- **Nur eine Weile ohne ihn?** Mit **Abmelden …** vergisst NVAI-open den Server bloß. Modelle und Zugang bleiben dort, und meldest du ihn
  wieder an, geht es ohne Passwort gleich weiter.
- **Fertig damit?** Beim Abmelden **Vorher auf dem Server aufräumen** ankreuzen: Das löscht dort den Ordner von NVAI-open samt allen
  Modellen und trägt den Schlüssel aus. Danach den Server beim Anbieter kündigen: Bis dahin kostet er weiter.
- **Etwas geht nicht?** „Problem melden“ oben legt das Protokoll des Servers bei, ohne Adresse und Benutzer.
