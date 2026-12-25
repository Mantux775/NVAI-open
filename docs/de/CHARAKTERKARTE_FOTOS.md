# Fotos für eine Charakterkarte

*English: [../CHARACTER_CARD_PHOTOS.md](../CHARACTER_CARD_PHOTOS.md) · Türkçe: [../tr/KARAKTER_KARTI_FOTOGRAFLARI.md](../tr/KARAKTER_KARTI_FOTOGRAFLARI.md)*

Eine [Charakterkarte](CHARAKTERKARTEN.md) hält eine Person in jeder Szene gleich. Sie ist nur so gut wie das Foto, mit dem
sie anfängt: Das Gesicht in jedem Bild und jedem Video kommt von dort. Ein Handy, ein Fenster und zehn Minuten genügen.
Alles rechnet auf dem eigenen Rechner, die Fotos bleiben also dort.

![Vier Fotos derselben Frau: von vorn, halb seitlich, von der Seite und ganz](../images/character-card-photos.jpg)

Die Frau auf dieser Seite gibt es nicht, auch ihre Fotos sind mit NVAI-open gemacht. Bitte nur Fotos von Menschen
verwenden, die zugestimmt haben.

## Die vier Fotos

| | Foto | Was die Karte davon nimmt |
|---|---|---|
| 1 | **Von vorn, Kopf und Schultern** | das Gesicht; darauf kommt es am meisten an |
| 2 | Halb seitlich, etwa 45° gedreht | die Form von Nase, Wangen und Kinn |
| 3 | Von der Seite | Profil, Ohr, Haare |
| 4 | Ganzer Körper von vorn, mit Schuhen | Kleidung und Körperbau |

Foto 1 allein reicht für eine Karte. Was es nicht zeigt, erfindet das Modell: das Profil, die Hose, die Schuhe. Aus Foto 1
allein bekam diese Frau hellblaue Jeans. Mit allen vier trägt sie ihre eigenen dunklen, mit den umgeschlagenen Beinen und
den grünen Schuhen aus Foto 4.

## So gelingen sie

- **Licht:** Tageslicht vom Fenster, ohne direkte Sonne. Die Person schaut zum Fenster, du stehst mit dem Rücken dazu. Kein
  Blitz, keine Lampe von oben.
- **Kamera:** die Rückkamera des Handys, hochkant, auf Augenhöhe. Etwa 2 m Abstand und zweifach zoomen statt nah
  herangehen, sonst wird die Nase zu groß.
- **Schärfe:** Linse abwischen, auf die Augen tippen, ruhig halten. Je drei bis vier Aufnahmen machen und vergrößert
  ansehen: Einzelne Wimpern sollten erkennbar sein.
- **Ausschnitt:** bei Foto 1 bis 3 Kopf und Schultern, der ganze Kopf mit etwas Luft darüber, sonst nichts.
- **Gesicht:** Mund zu, entspannt, beide Augen offen und Blick in die Linse. Keine Haare vor den Augen, keine
  Sonnenbrille, keine Mütze. Eine normale Brille bleibt auf, wenn die Person sie im Film trägt; den Kopf etwas drehen, bis
  sie nicht mehr spiegelt.
- **Hintergrund:** eine schlichte Wand, die Person ein bis zwei Schritte davor. Kein Greenscreen, er färbt Haut und Haare
  grün.
- **Kleidung:** was die Person im Film trägt, auf allen vier Fotos dasselbe.
- **Kein Beauty-Filter und kein Nachschärfen mit KI:** Beides ändert das Gesicht. Die Originaldatei nehmen, keinen
  Screenshot.

![Vier Fotos, die nicht taugen](../images/character-card-photos-mistakes.jpg)

So nicht: unscharf (1), zu nah mit großer Nase (2), Augen verdeckt (3), Gesicht zu klein (4).

## Was den Unterschied macht

![Das Foto der Frau und drei Karten aus verschiedenen Fotos von ihr](../images/character-card-photos-compare.jpg)

1 ist das Foto. 2 ist das Hauptbild der Karte daraus. 3 kommt aus demselben Foto, leicht unscharf, 4 nur aus einem
Ganzkörperfoto.

- **Das Gesicht muss groß sein.** Nur aus dem Ganzkörperfoto (4) wurde sie zu einer Verwandten: Die Ähnlichkeit fiel von
  0,90 auf 0,69 (Mittel aus vier Bildern, gemessen mit einem Modell zur Gesichtserkennung, 1,0 ist dasselbe Bild). NVAI
  verkleinert jedes Foto, bevor das Modell es sieht. Es zählt also, wie viel vom Bild das Gesicht füllt, nicht wie viele
  Megapixel die Kamera hat. Seit 1.11.0 bekommt das Modell eine schärfere Kopie und kommt mit dem Ganzkörperfoto auf 0,80;
  das nahe Foto bleibt besser.
- **Unschärfe kostet die Einzelheiten.** Das Gesicht blieb (0,89), aber Sommersprossen und kleine Falten sind weg, und sie
  wirkt jünger (3).

## Die Karte anlegen

1. Generieren → **Charakterblätter**, Projekt wählen oder anlegen, **＋ Figur**. Name, **Geschlecht** und **Alter in Jahren**
   eintragen.
2. **Foto hochladen …**: zuerst Foto 1, dann die anderen. Die Reihenfolge zählt: Aus dem ersten Foto schreibt NVAI die
   Beschreibung, und von dort kommt das Gesicht für „Gesicht nachrechnen“.
3. **Aus dem Foto beschreiben** schreibt Gesicht, Haare und Kleidung auf. Durchlesen und Hose und Schuhe berichtigen: Das
   erste Foto zeigt sie nicht.
4. **Hauptbild**: erzeugen, die Vorschläge vergrößert ansehen und den nehmen, der der Person am ähnlichsten sieht. Noch
   keiner dabei? Neu erzeugen, das kostet weniger als eine schlechte Karte.
5. Danach die **Nahaufnahme**, dann die Ansichten, die deine Szenen brauchen.

![Die Karte aus den vier Fotos: Hauptbild, Nahaufnahme, Vorderansicht und Profil](../images/character-card-photos-card.jpg)

Die fertige Karte. Die Haarspange gibt es nur auf Foto 3, die Schuhe nur auf Foto 4, beides ist übernommen.

In einer Szene die Karte anklicken, Nahaufnahme und Hauptbild gehen dann von selbst ins Startbild:
[Von der Karte zum Startbild](CHARAKTERKARTEN.md#von-der-karte-zum-startbild).

## Nur alte Fotos da?

Das schärfste von vorn nehmen und auf Kopf und Schultern zuschneiden.

Kommt die Person nur in einer Einstellung vor? Dann ist das Foto selbst das beste Startbild, ganz ohne Karte:
[Vom Foto zum Video](FOTO_ZU_VIDEO.md).

## Für Agenten über MCP

`studio_command` `character.add` mit `kind: "person"`, `facts: {gender, age}` und den Fotos als `refs`, das von vorn
zuerst; dann `cast_generate` mit der Rolle `main`, mit `ask_user_choice` wählen lassen, danach `closeup` und die übrigen
Ansichten. Jedes Bild vergrößert mit dem Foto vergleichen, bevor es zur Vorlage wird.
