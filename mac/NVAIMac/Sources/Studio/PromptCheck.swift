import Foundation

/// Prompt-Fallen für Videos (wie prompt_check.py unter Windows). LTX-2.5: Was der Prompt nennt, zeigt oder spielt es, auch verneint;
/// bei CFG 1 wirkt kein Negativprompt. MiniMax H3: Rede ohne Worte, Verneintes, fehlende Kamera, knappe Beschreibung.
/// Die Prüfung warnt nur, sie ändert nichts am Prompt.
enum PromptCheck {
    struct Hint: Equatable, Identifiable {
        var id: String { kind + word }
        let kind: String, word: String, text: String
    }

    static func hints(_ prompt: String, family: String) -> [Hint] {
        switch family {
        case "ltx25": return ltx(prompt)
        case "minimax_h3", "minimax_h3_fast": return miniMax(prompt)
        default: return []
        }
    }

    // Immer eine Falle: Untertitel (die echten kommen aus der Textspur des Studios); nur verneint: Musik, Text, Schnitte
    private static let always = Rx(#"\b(sub-?titles?|captions?|closed[- ]captions?|untertitel\w*)\b"#)
    private static let negated = Rx(#"\b(no|not|never|without|none|kein\w*|ohne|nie)\b[^.;!?\n]{0,40}?\b(music|soundtrack|songs?|text|lettering|"#
        + #"words? on screen|logos?|watermarks?|cuts?|transitions?|musik|text\w*|schnitt\w*|logo\w*)\b"#)

    static func ltx(_ prompt: String) -> [Hint] {
        var out: [Hint] = [], seen: Set<String> = []
        for word in always.all(prompt).map(\.whole) where seen.insert(word.lowercased()).inserted {
            out.append(.init(kind: "subtitles", word: word, text: t(
                "„\(word)“ im Prompt: LTX-2.5 zeichnet Untertitel dann selbst ins Bild, auch verneint und mit Schreibfehlern. Den Satz streichen; echte Untertitel kommen aus der Textspur des Studios.",
                "“\(word)” in the prompt: LTX-2.5 then draws subtitles into the picture itself, even negated and misspelled. Delete the sentence; real subtitles come from the Studio's text track.")))
        }
        for m in negated.all(prompt) {
            let word = (m[2] ?? "").lowercased()
            guard !seen.contains(word), !always.found(m.whole) else { continue }
            seen.insert(word)
            out.append(.init(kind: "negated", word: m.whole, text: t(
                "„\(m.whole)“: Was der Prompt nennt, bringt LTX-2.5 eher hinein, auch verneint; bei CFG 1 wirkt kein Negativprompt. Stattdessen positiv sagen, was zu hören oder zu sehen ist (etwa „Only his voice is heard in the quiet studio.“).",
                "“\(m.whole)”: whatever the prompt names, LTX-2.5 tends to bring in, even negated; at CFG 1 no negative prompt works. Say positively what is heard or seen instead (e.g. “Only his voice is heard in the quiet studio.”).")))
        }
        return out
    }

    private static let mmNegated = Rx(#"\b(?:no|not|never|without|nobody|nothing|kein\w*|ohne|nicht|nie)\b[^.;:!?<\n]{0,45}"#)
    private static let mmCamera = Rx(#"\b(camera|static shot|tracking shot|arc shot|zooms?|push(?:es)? in|pulls? out|pans?|tilts?|drone|pov|handheld|kamera\w*|schwenk\w*)\b"#)
    private static let mmTalks = Rx(#"\b(says|said|speaks?|talks?|talking|speaking|shouts?|shouting|yells?|whispers?|whispering|sings?|singing|replies|exclaims|mutters|"#
        + #"sagt|spricht|ruft|schreit|flüstert|singt|fragt|antwortet)\b"#)
    private static let mmFrozen = Rx(#"\b(?:stays?|remains?|keeps?) (?:exactly )?(?:the|at the) same size\b[^.]*"#)
    private static let mmLively = Rx(#"\b(screams?|screaming|sings?|singing|dances?|dancing|races?|racing|chases?|fights?|fighting|roars?|explodes?|headbang\w*|punk|rock|concert|"#
        + #"shouts?|shouting|jumps?|jumping)\b"#)
    private static let mmShort = 60  // Wörter der Bildbeschreibung

    /// Nur die Bildbeschreibung, ohne Gesprochenes, Schrift in Anführungszeichen und die Felder für Ton und Musik
    private static func picture(_ prompt: String) -> String {
        var text = Rx.cached(#"<d>[\s\S]*?</d>"#, ignoreCase: false).sub(prompt, with: " ")
        text = Rx.cached(#"["“„][^"“”\n]{1,300}["“”]"#, ignoreCase: false).sub(text, with: " ")
        text = Rx.cached(#"overall_soundscape:|non_diegetic_music:"#, ignoreCase: false).split(text)[0]
        let mark = "integrated_multimodal_description:"
        return text.range(of: mark).map { String(text[$0.upperBound...]) } ?? text
    }

    static func miniMax(_ prompt: String) -> [Hint] {
        let picture = picture(prompt), words = Rx.cached(#"\w+"#).all(picture).count
        guard words > 0 else { return [] }
        var out: [Hint] = []
        if let talk = mmTalks.search(picture), !prompt.contains("<d>"), !prompt.contains(where: { "\"“„«「".contains($0) }) {
            out.append(.init(kind: "speech", word: talk.whole, text: t(
                "Jemand spricht oder singt, aber die Worte fehlen: MiniMax macht daraus unverständliche Laute. Die Worte in Anführungszeichen dazuschreiben, z. B.: He says: \"Good morning.\"",
                "Someone speaks or sings but the words are missing: MiniMax turns that into unintelligible sounds. Add the words in quotation marks, e.g. He says: \"Good morning.\"")))
        }
        var phrases: [String] = []
        for m in mmNegated.all(picture) {
            let x = m.whole.trimmingCharacters(in: .whitespacesAndNewlines)
            if !phrases.contains(x) { phrases.append(x) }
        }
        for x in phrases.prefix(3) {
            out.append(.init(kind: "negated", word: x, text: t(
                "„\(x)“: MiniMax H3 rechnet ohne Negativprompt (CFG 1), Genanntes kommt eher ins Bild. Lieber beschreiben, was stattdessen zu sehen ist.",
                "“\(x)”: MiniMax H3 has no negative prompt (CFG 1), whatever is named tends to appear. Better describe what is there instead.")))
        }
        if let frozen = mmFrozen.search(picture), let lively = mmLively.search(picture) {
            let x = String(frozen.whole.trimmingCharacters(in: .whitespacesAndNewlines).prefix(80)), y = lively.whole
            out.append(.init(kind: "frozen", word: x, text: t(
                "„\(x)“ hält bei MiniMax auch die Figur fest. Für eine lebhafte Szene („\(y)“) weglassen, Mimik und Oberkörper mit Tempo beschreiben und die Kamera mitgehen lassen: „The camera shakes strongly with the car from beginning to end.“",
                "“\(x)” also freezes the person in MiniMax. For a lively scene (“\(y)”) leave it out, describe face and upper body with a pace and let the camera live with the action: “The camera shakes strongly with the car from beginning to end.”")))
        }
        if !mmCamera.found(picture) {
            out.append(.init(kind: "camera", word: "", text: t(
                "Die Kamera ist nicht genannt, MiniMax wählt dann selbst. Ruhig: „The camera holds a static shot.“ Ruhig mitfahrend: „The camera moves rigidly with the car, so the driver stays the same size in the same place for the whole shot.“ Lebhaft: „The camera shakes strongly with the car from beginning to end.“",
                "The camera is not named, so MiniMax decides. Calm: “The camera holds a static shot.” Calm and travelling: “The camera moves rigidly with the car, so the driver stays the same size in the same place for the whole shot.” Lively: “The camera shakes strongly with the car from beginning to end.”")))
        }
        if words < mmShort {
            out.append(.init(kind: "short", word: "", text: t(
                "Knappe Bildbeschreibung (\(words) Wörter): Was offen bleibt, erfindet MiniMax. „Prompt ausbauen“ beschreibt Szene oder Startbild ausführlich im MiniMax-Format (rund 15 s).",
                "Short picture description (\(words) words): MiniMax invents what is left open. “Expand prompt” describes the scene or the start image in detail in the MiniMax format (about 15 s).")))
        }
        return out
    }
}
