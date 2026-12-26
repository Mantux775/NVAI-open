import SwiftUI

/// „Empfohlene Einstellungen“: was sich bewährt hat, je Aufgabe. Für Aufträge auf der Remote-GPU dieselben Tipps wie unter Windows
/// (aus deren Oberfläche übernommen, `remote.json`), für Modelle dieses Macs eigene, denn dort laufen andere.
struct RecommendedBox: View {
    enum Mode { case image, video, sound, voice, restore }
    let mode: Mode
    let server: RemoteServer?
    @AppStorage("generate.tipsOpen") private var open = false

    private struct Tip: Identifiable { let head: String, text: String; var id: String { head } }

    var body: some View {
        let list = tips
        if !list.isEmpty {
            DisclosureGroup(isExpanded: $open) {
                VStack(alignment: .leading, spacing: 7) {
                    ForEach(list) { x in
                        (Text(x.head + ": ").bold() + Text(x.text)).fixedSize(horizontal: false, vertical: true)
                    }
                    if server != nil {
                        Text(t("Zeiten ohne weitere Angabe stammen von einer RTX 5060 Ti; deine Karte kann schneller oder langsamer sein. Der Knopf „Generieren“ nennt die Zeit für sie.",
                               "Times without a card named come from an RTX 5060 Ti; yours may be faster or slower. The “Generate” button shows the time for it."))
                            .foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                    }
                }
                .font(.callout).textSelection(.enabled).padding(.top, 4).frame(maxWidth: .infinity, alignment: .leading)
            } label: {
                Label(t("Empfohlene Einstellungen", "Recommended settings"), systemImage: "lightbulb").font(.callout)
            }
        }
    }

    private var tips: [Tip] {
        guard server != nil else { return local }
        let key = switch mode { case .image: "image"; case .video: "video"; case .sound: "audio"; case .restore: "restore"; case .voice: "" }
        return (RemoteKit.shared?.tips[key]?.arrayValue ?? []).compactMap { row in
            guard let r = row.arrayValue?.compactMap(\.stringValue), r.count == 4 else { return nil }
            return Tip(head: t(r[0], r[1]), text: t(r[2], r[3]))
        }
    }

    private var local: [Tip] {
        switch mode {
        case .image: return [
            Tip(head: t("Modell nach Aufgabe", "Model by task"),
                text: t("FLUX.2 Klein zum Bearbeiten und mit bis zu drei Referenzbildern, etwa um eine Figur zu halten. Z-Image Turbo für Fotos und Schrift, nur aus Text.",
                        "FLUX.2 Klein for editing and with up to three reference images, for example to keep a character. Z-Image Turbo for photos and lettering, from text only.")),
            Tip(head: t("Format nach Silhouette", "Size by silhouette"),
                text: t("Eine stehende Figur im Hochformat, ein Fahrzeug im Querformat, ein Objekt im Quadrat. Im Quadrat verlieren Figuren eher die Füße.",
                        "A standing figure in portrait format, a vehicle in landscape, an object in a square. In a square, figures tend to lose their feet.")),
            Tip(head: t("Prompt in ganzen englischen Sätzen", "Prompt in full English sentences"),
                text: t("Erst der Stil, dann das Motiv mit Material und Zustand, dann Licht und Hintergrund. Schrift in Anführungszeichen, Bauweise ausdrücklich („rope handles pass through drilled holes“).",
                        "First the style, then the subject with material and condition, then light and background. Lettering in quotation marks, construction spelled out (“rope handles pass through drilled holes”).")),
            Tip(head: t("Mehrere Kandidaten", "Several candidates"),
                text: t("Zum Auswählen mehrere Bilder in einem Auftrag statt einzeln, dann lädt das Modell nur einmal. In voller Größe vergleichen, nicht an Vorschaubildern.",
                        "To choose from, make several images in one job instead of one by one, so the model loads only once. Compare them at full size, not as thumbnails."))]
        case .video: return [
            Tip(head: t("Ein Absatz im Präsens", "One paragraph in the present tense"),
                text: t("Einstellung, Ort und Licht, Handlung, Kamera; bei Modellen mit Ton zuletzt die Geräusche. Gesprochenes in Anführungszeichen.",
                        "Shot, place and light, action, camera; with models that make sound, the sounds come last. Spoken lines in quotation marks.")),
            Tip(head: t("Bewegung im Hintergrund nennen", "Name the motion in the background"),
                text: t("Es bewegt sich, was der Prompt nennt. Dunst, Regen, Lichter in Pfützen oder eine langsame Kamerafahrt ausdrücklich beschreiben; „Prompt ausbauen“ hilft dabei.",
                        "What the prompt names is what moves. Describe haze, rain, lights in puddles or a slow camera move explicitly; “Expand prompt” helps with that.")),
            Tip(head: t("Gesicht groß im Startbild", "A large face in the start image"),
                text: t("Halbnah oder näher: Kleine Gesichter zerfallen, sobald sich der Kopf bewegt.",
                        "Medium shot or closer: small faces fall apart as soon as the head moves.")),
            Tip(head: t("Jemand greift zu: die Hand gehört ins Startbild", "Somebody reaches for something: the hand belongs in the start image"),
                text: t("Kommt die Hand erst im Clip dazu, erfindet das Modell eine fremde (gemessen mit LTX-2.5). Besser liegt die eigene Hand der Figur schon im Startbild auf dem Keks; dafür das Bild und die Charakterkarte als Referenzen nehmen. Danach jeden Schritt der Reihe nach beschreiben und im fertigen Clip die Dinge zählen.",
                        "If the hand only comes in during the clip, the model invents a stranger’s (measured with LTX-2.5). Better: the character’s own hand is already on the cookie in the start image; use the picture and the character card as references for that. Then describe every step in order and count the things in the finished clip.")),
            Tip(head: t("Erst kurz und klein", "Short and small first"),
                text: t("Auf diesem Mac zuerst mit kurzer Länge probieren, bis Bewegung und Bildaufbau stimmen, dann länger rechnen. Für 1080p mit Ton ist eine Remote-GPU der Weg.",
                        "On this Mac, try a short length first until motion and composition are right, then compute the longer clip. For 1080p with sound, a remote GPU is the way."))]
        case .sound: return [
            Tip(head: t("Geräusche: den Klang beschreiben", "Sounds: describe what you hear"),
                text: t("Sag, was womit zusammenstößt und wie es aufgenommen ist („knuckles on wood, close recording in a quiet room“). Genau zählen kann das Modell nicht, also mehrere machen und anhören.",
                        "Say what touches what and how it was recorded (“knuckles on wood, close recording in a quiet room”). The model cannot count, so make several and listen.")),
            Tip(head: t("Musik in einem Satz", "Music in one sentence"),
                text: t("Gattung, Instrumente und Stimmung, dann „BPM: 100.“; ohne Gesang. Für einen Clip 30 bis 60 s.",
                        "Genre, instruments and mood, then “BPM: 100.”; no vocals. 30 to 60 s for a clip."))]
        case .voice: return [
            Tip(head: t("Deine eigene Stimme", "Your own voice"),
                text: t("Lies den vorgeschlagenen Text im normalen Ton bis zum Ende vor (rund 10 s), in der Sprache, in der die Stimme später spricht. Danach steht sie in jedem Projekt unter „Meine Stimmen“.",
                        "Read the suggested text to the end in your normal tone (about 10 s), in the language the voice will speak later. After that it is in every project under “My voices”.")),
            Tip(head: t("Stimme beschreiben", "Describe the voice"),
                text: t("Ein Satz mit Geschlecht, Alter, Tonlage, Tempo und Stimmung („eine ruhige, tiefe Männerstimme, etwa fünfzig, warm und leicht rau“).",
                        "One sentence with gender, age, pitch, pace and mood (“a calm, deep male voice, about fifty, warm and slightly rough”).")),
            Tip(head: t("Eine Stimme für viele Sätze", "One voice for many sentences"),
                text: t("Jeder Versuch klingt etwas anders. Nimm die beste Probe als Aufnahme, mit ihrem Text; dann klingen alle weiteren Sätze gleich. Im Studio heißt das „Gleiche Stimme wie“.",
                        "Every attempt sounds a little different. Take the best sample as the recording, with its text; then all further sentences sound the same. In the studio this is “Same voice as”.")),
            Tip(head: t("Nur mit Zustimmung", "Only with consent"),
                text: t("Stimmen nur aus Aufnahmen übernehmen, deren Sprecher zugestimmt haben.", "Take voices only from recordings whose speakers have agreed."))]
        case .restore: return [
            Tip(head: t("Gründlich oder schonend", "Thorough or gentle"),
                text: t("Gründlich bei Wasserflecken, feinen Rissnetzen, Korn und Ausbleichen: Das ganze Foto entsteht neu. Schonend bei Staub, Kratzern und einzelnen Rissen: Nur diese Stellen werden ersetzt.",
                        "Thorough for water stains, fine networks of cracks, grain and fading: the whole photo is drawn again. Gentle for dust, scratches and single cracks: only those spots are replaced.")),
            Tip(head: t("2 Varianten", "2 variants"),
                text: t("Gesichter fallen je Variante etwas anders aus. In voller Größe mit dem Original vergleichen und die ähnlichere nehmen.",
                        "Faces come out a little different in every variant. Compare at full size with the original and take the closer one.")),
            Tip(head: t("Bekannte Farben als Hinweis", "Known colors as hints"),
                text: t("Auf Englisch, etwa „his suit is dark brown, her dress is dark red“. Ohne Hinweis rät das Modell.",
                        "In English, for example “his suit is dark brown, her dress is dark red”. Without a hint the model guesses.")),
            Tip(head: t("Schrift prüfen", "Check lettering"),
                text: t("Kleine Zeichen wie Bindestrich oder Komma können danach fehlen.", "Small characters such as hyphens or commas can be missing afterwards."))]
        }
    }
}

/// Kurzer Tipp unter der Wahl eines Modells auf dem Server, immer sichtbar (wie `ModelTip` unter Windows)
enum ModelTips {
    static func text(_ m: FlowModel) -> String? {
        let f = m.features, best = f["recommended"], size = best?["size"]?.arrayValue?.compactMap(\.intValue) ?? []
        let preset = size.count != 2 ? "" : size[0] == size[1] ? "\(size[0])²" : "\(size[0]) × \(size[1])"
        let quality = best?["quality"]?.stringValue
        func twoMP(_ side: String) -> String {
            preset.isEmpty
                ? t("Bis 2 MP (\(side)²) gibt es feinere Details als mit 1 MP, bei doppelter Zeit.", "Up to 2 MP (\(side)²) gives finer detail than 1 MP, at twice the time.")
                : t("Vorgewählt: 2 MP (\(preset), feinere Details als 1 MP bei doppelter Zeit).", "Preselected: 2 MP (\(preset), finer detail than 1 MP at twice the time).")
        }
        func join(_ a: String, _ b: String) -> String { a.isEmpty ? b : a + " " + b }
        switch m.id {
        case "qwen-image-2512-lightning":
            return t("Nur für Entwürfe (8 Schritte). Endassets mit der vollen Fassung und 50 Schritten.", "For drafts only (8 steps). Final assets with the full version and 50 steps.")
        case "kromoss-int8", "kromoss-bf16":
            return t("Vorgewählt: 1 MP, damit ist es trainiert. Das fertige Bild beschreiben; soll der Prompt wörtlich gelten, den Ausbau abschalten.",
                     "Preselected: 1 MP, what it was trained at. Describe the finished picture; switch the expansion off if the prompt should be taken literally.")
        case "kandinsky6-pro-distill-int8":
            return t("Für Szenen, bei denen LTX-2.5 die Handlung nicht trifft, deutlich langsamer. Sätze als <S>…<E> in den Prompt, den Klang ins Feld „Ton“. Mit Startbild (im Videoformat), sonst setzt Pro schwarze Balken oben und unten.",
                     "For scenes where LTX-2.5 misses the action, clearly slower. Spoken lines as <S>…<E> in the prompt, the sound in the “Sound” field. Use a start image (in the video format), otherwise Pro adds black bars top and bottom.")
        case "kandinsky6-lite-distill-int8":
            return t("Nur für Entwürfe: Im Test hielt der Schmied das glühende Eisen mit bloßer Hand. Das Ergebnis mit Kandinsky 6 Pro rechnen.",
                     "For drafts only: in the test the blacksmith held the glowing iron with his bare hand. Render the result with Kandinsky 6 Pro.")
        case "wan21-t2v-1.3b":
            return t("Klein und leicht, nur aus Text und ohne Ton. Die Bewegung ausdrücklich beschreiben.", "Small and light, from text only and without sound. Describe the motion explicitly.")
        case "wan22-ti2v-5b":
            return t("Kleiner als Wan 2.2 A14B: aus Text oder mit Startbild, ohne Ton. Die Bewegung ausdrücklich beschreiben; für Körper in schneller Bewegung ist A14B besser.",
                     "Smaller than Wan 2.2 A14B: from text or with a start image, without sound. Describe the motion explicitly; for bodies in fast motion A14B is better.")
        default: break
        }
        switch m.family {
        case "qwenimage":
            return join(preset.isEmpty
                ? t("Am besten im nativen 1328² mit 50 Schritten (feinere Details als 1024² bei doppelter Zeit).", "Best at the native 1328² with 50 steps (finer detail than 1024² at twice the time).")
                : t("Vorgewählt: natives \(preset) mit 50 Schritten (feinere Details als 1024² bei doppelter Zeit).", "Preselected: native \(preset) with 50 steps (finer detail than 1024² at twice the time)."),
                t("Stehende Figuren 1056 × 1584, Schrift in Anführungszeichen.", "Standing figures 1056 × 1584, text in quotation marks."))
        case "qwenimage21":
            return t("Nur nicht kommerziell. Bis zehn Referenzen, im Prompt als <image1>, <image2> … ansprechen.", "Non-commercial only. Up to ten references, addressed in the prompt as <image1>, <image2> …")
        case "flux3":
            return join(twoMP("1440"), t("Bearbeiten und Figuren halten mit Referenzbild; Stil zuerst nennen, müssen Anzahl oder Bauweise stimmen, „Prompt ausbauen“ abschalten.",
                                         "Editing and keeping characters with a reference image; name the style first, if counts or construction must be exact, switch off “Expand the prompt”."))
        case "krea2":
            return join(twoMP("1408"), t("Fotografisch mit wenig KI-Look; Bildausschnitt nennen („medium shot from the waist up“), sonst fehlt oft der Kopf.",
                                         "Photographic with little AI look; state the framing (“medium shot from the waist up”), otherwise the head is often cut off."))
        case "moss_image":
            return join(twoMP("1408"), t("Plakate und Schilder: das fertige Bild beschreiben, Schrift wörtlich in Anführungszeichen mit Ort und Schriftart.",
                                         "Posters and signs: describe the finished picture, text word for word in quotation marks with position and typeface."))
        case "ltx25":
            let first = f.truthy("dfr") && quality != "standard"
                ? t("Vorgewählt: 1080p mit DFR, 5 s (Details über die ganze Länge, rund anderthalbfache Zeit).", "Preselected: 1080p with DFR, 5 s (detail over the whole clip, about 1.5 times the time).")
                : f.truthy("dfr_caution") && !preset.isEmpty
                    ? t("Vorgewählt: \(preset) ohne DFR, 5 s; DFR in 1080p braucht 10 GB Grafikspeicher.", "Preselected: \(preset) without DFR, 5 s; DFR at 1080p needs 10 GB of graphics memory.") : ""
            return join(first, t("Ein Absatz mit 4–8 Sätzen, laute Geräusche ausdrücklich nennen; ein Endbild hält Gesicht und Kamera.",
                                 "One paragraph of 4–8 sentences, name loud sounds explicitly; an end image holds face and camera."))
        case "longcat_avatar":
            return t("Startbild halbnah, dazu klare Sprache ohne Musik. Im Prompt Haltung, Gestik und Licht beschreiben, nicht den Satz.",
                     "A start image from the waist up, plus clear speech without music. In the prompt describe posture, gestures and light, not the line.")
        case "minimax_h3":
            let first = f.truthy("refine")
                ? quality == "refine"
                    ? t("Vorgewählt: „Bestes Bild“, zwei Durchgänge in 1080p. „Entwurf zuerst“ rechnet nur den ersten, „⇧ Final“ den zweiten.",
                        "Preselected: “Best picture”, two passes at 1080p. “Draft first” computes only the first one, “⇧ Final” the second.")
                    : t("Vorgewählt: ein Durchgang in 1344 × 768. „Bestes Bild“ (zwei Durchgänge in 1080p) braucht viel Arbeitsspeicher.",
                        "Preselected: one pass at 1344 × 768. “Best picture” (two passes at 1080p) needs a lot of system RAM.")
                : t("Vorgewählt: ein Durchgang in 1344 × 768.", "Preselected: one pass at 1344 × 768.")
            return join(first, t("Der Prompt entscheidet: erst das Startbild beschreiben, dann die Handlung mit Tempo, dann die Kamera.",
                                 "The prompt decides: describe the start image first, then the action with its pace, then the camera."))
        case "minimax_h3_ref2va":
            return t("Referenzen als <Picture 1> … ansprechen, Bewegung mit Tempo beschreiben. Ein Layout-Video (<Video 1>) braucht gut doppelt so lange.",
                     "Address references as <Picture 1> …, describe the pace of every movement. A layout video (<Video 1>) takes a good twice as long.")
        case "minimax_h3_fast":
            return t("Fest 8 Schritte und kaum Zeitlupe: bewegt sich fast wie LTX-2.5. Nur Text und Startbild.", "Fixed 8 steps and hardly any slow motion: moves almost like LTX-2.5. Text and start image only.")
        case "wan":
            return t("Bewegung ausdrücklich beschreiben, ohne Ton. LTX-2.5 ist der schnellere Weg mit Ton.", "Describe the motion explicitly, no sound. LTX-2.5 is the faster way, with sound.")
        case "wan22":
            return join(preset.isEmpty ? "" : t("Vorgewählt: \(preset), 5 s.", "Preselected: \(preset), 5 s."),
                        t("Für Körper in schneller Bewegung, ohne Ton: die Bewegung Schritt für Schritt beschreiben, Personen zählen.",
                          "For bodies in fast motion, without sound: describe the motion step by step, count the people."))
        case "stable_audio":
            return t("Kurze Effekte 3–8 s. Den Klang beschreiben („heavy metal sword clash, single impact, dry“).", "Short effects 3–8 s. Describe the sound (“heavy metal sword clash, single impact, dry”).")
        case "stable_audio3":
            return t("Musik ohne Gesang: ein Satz mit Gattung, Instrumenten und Stimmung, dann „BPM: 100.“", "Music without vocals: one sentence with genre, instruments and mood, then “BPM: 100.”")
        default: return nil
        }
    }
}

struct ModelTipLine: View {
    let model: FlowModel
    var body: some View {
        if let text = ModelTips.text(model) {
            (Text(t("Tipp: ", "Tip: ")).bold() + Text(text)).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
        }
    }
}
