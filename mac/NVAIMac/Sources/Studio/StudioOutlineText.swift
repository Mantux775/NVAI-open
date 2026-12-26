import Foundation

/// „Szenen vorschlagen“ im Assistenten: Nachricht an das Sprachmodell bauen und seine Zeilen lesen (wizard.py `outline_message`,
/// `outline_scenes`). Anweisung, Beispiele und Wortlisten kommen aus server/nvai (scripts/make-remote.py), damit beide Fassungen
/// dasselbe verlangen. Nur Foundation, damit sich das für sich allein gegen Windows vergleichen lässt.
enum StudioOutline {
    static let framings = ["wide", "medium", "close", "detail", "behind"]

    struct Scene: Sendable {
        var framing: String
        var seconds: Double
        var hint: String
    }

    struct Request: Sendable {
        var idea: String
        var place = ""
        var mood = ""
        /// none, narration (Sprecher aus dem Off), lipsync (Figur im Bild spricht)
        var lines = "none"
        /// eine durchgehende Einstellung: Jede Szene setzt die davor fort
        var chain = false
        /// je Zeile eine Figur, „Name: Aussehen“
        var people = ""
        /// was für diesen Weg außerdem gilt (Produkt, Musikvideo)
        var note = ""
        /// wie oft schon vorgeschlagen wurde; ab 1 kommt ein anderer Vorschlag
        var again = 0
        var scenes: [Scene] = []

        /// Wie die REST-Schnittstelle es erwartet (WizardScenesRequest)
        var json: JSONValue {
            .object(["idea": .string(idea), "place": .string(place), "mood": .string(mood), "lines": .string(lines), "chain": .bool(chain),
                     "people": .string(people), "note": .string(note), "again": .int(again),
                     "scenes": .array(scenes.map { .object(["framing": .string($0.framing), "seconds": .double($0.seconds), "hint": .string($0.hint)]) })])
        }
    }

    struct Made: Sendable, Equatable {
        var framing: String
        var action: String
        var line = ""
        var speaker = ""
    }

    // MARK: Nachricht

    private static func words(_ s: String) -> [String] { s.split(whereSeparator: \.isWhitespace).map(String.init) }
    private static func flat(_ s: String) -> String { words(s).joined(separator: " ") }

    /// So viele Wörter passen bequem in die Szene (0,6 s Luft, gut zwei Wörter je Sekunde)
    static func room(_ seconds: Double) -> Int { max(4, Int((seconds - 0.6) * 2.2)) }

    /// `texts`: remote.json, „texts“
    static func message(_ r: Request, _ texts: JSONValue) -> String {
        let scenes = r.scenes.isEmpty ? [Scene(framing: "medium", seconds: 5, hint: "")] : r.scenes
        var out = ["Idea: \(flat(r.idea))"]
        for (value, label) in [(r.place, "Place of every scene"), (r.mood, "Mood")] where !flat(value).isEmpty { out.append("\(label): \(flat(value))") }
        let people = r.people.split(whereSeparator: \.isNewline).map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
        if !people.isEmpty { out.append("Who is in it, called by exactly these names in every scene they appear in: " + people.joined(separator: " | ")) }
        if !flat(r.note).isEmpty { out.append(flat(r.note)) }
        if r.chain { out.append("All scenes are one single shot without a cut: each one continues exactly where the one before ended.") }
        out.append("\nThe \(scenes.count) scenes and what each is for:")
        for (i, s) in scenes.enumerated() {
            let framing = framings.contains(s.framing) ? s.framing : "medium"
            let line = "[\(i + 1)] \(framing), \(String(format: "%g", s.seconds)) seconds. \(flat(s.hint))"
            out.append(line.hasSuffix(" ") ? String(line.dropLast()) : line)
        }
        let most = scenes.map { room($0.seconds) }.min() ?? 4
        let tongue = language(r.idea, "\(r.place) \(r.people)", texts["words"])
        func table(_ key: String) -> [JSONValue] { (texts["outline"]?[key]?[tongue] ?? texts["outline"]?[key]?["English"])?.arrayValue ?? [] }
        let boat = table("boat").map { $0.arrayValue?.compactMap(\.stringValue) ?? [] }, lamp = table("lamp").compactMap(\.stringValue)
        guard boat.count == 2, boat.allSatisfy({ $0.count == 2 }), lamp.count == 3 else { return out.joined(separator: "\n") }
        let form = "Example of the form, not of the story:"
        switch r.lines {
        case "narration":
            out.append("\nThe last part of every line is the sentence a narrator reads over that scene: at most \(most) words. It carries the story on and "
                       + "tells what the picture does not show. \(form)\n[1] wide | \(boat[0][0]) | \(boat[0][1])\n[2] medium | \(boat[1][0]) | \(boat[1][1])")
        case "lipsync":
            out.append("\nThe last part of a line is what one of the people says in that scene, as Name: words, at most \(most) words, or - when nobody "
                       + "speaks. \(form)\n[1] medium | \(lamp[0]) | \(lamp[1])\n[2] wide | \(lamp[2]) | -")
        default:
            out.append("\nNobody speaks. \(form)\n[1] wide | \(boat[0][0]) | -\n[2] medium | \(boat[1][0]) | -")
        }
        if r.again > 0 { out.append("This is suggestion number \(r.again + 1): surprise the person with another course of the story.") }
        out.append("Write the \(scenes.count) lines now, each beginning with its number in square brackets, everything after the framing in \(tongue).")
        return out.joined(separator: "\n")
    }

    // MARK: Sprache der Idee (minimax_prompt.language)

    private static let scripts = [("Japanese", "[\\u3040-\\u30ff]"), ("Korean", "[\\uac00-\\ud7af]"), ("Chinese", "[\\u4e00-\\u9fff]"),
                                  ("Arabic", "[\\u0600-\\u06ff]"), ("Russian", "[\\u0400-\\u04ff]"), ("Greek", "[\\u0370-\\u03ff]"), ("Hindi", "[\\u0900-\\u097f]")]
    /// Buchstaben, die (fast) nur eine der Sprachen hat
    private static let letters = [("Turkish", "[ğışİĞŞ]"), ("Spanish", "[ñ¿¡Ñ]"), ("Portuguese", "[ãõÃÕ]"), ("German", "[ßäÄ]")]
    private static let order = ["English", "German", "French", "Spanish", "Italian", "Portuguese", "Turkish"]

    private static func has(_ s: String, _ pattern: String) -> Bool { s.range(of: pattern, options: .regularExpression) != nil }

    /// Ein kurzer Ausruf verrät die Sprache oft nicht: dann gilt die des Textes darum herum (`context`), sonst Englisch.
    static func language(_ text: String, _ context: String = "", _ lists: JSONValue?) -> String {
        if let found = scripts.first(where: { has(text, $0.1) }) { return found.0 }
        let plain = text.replacingOccurrences(of: "İ", with: "i").lowercased().replacingOccurrences(of: "’", with: "'")
        let tokens = matches("[^\\W\\d_]+(?:['’][^\\W\\d_]+)?", plain).map { $0[0] }
        var score: [String: Int] = [:]
        for name in order {
            let known = Set((lists?[name]?.arrayValue ?? []).compactMap(\.stringValue))
            score[name] = tokens.filter(known.contains).count
        }
        for (name, pattern) in letters where has(text, pattern) { score[name, default: 0] += 2 }
        score["French", default: 0] += matches("\\b(?:j|l|n|qu|c|d|s|t|m)['’](?=\\w)", text, insensitive: true).count
        let best = score.values.max() ?? 0, top = order.filter { score[$0] == best }
        if best > 0, top.count == 1 { return top[0] }
        let around = context.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? "English" : language(context, "", lists)
        return best == 0 || top.contains(around) ? around : top[0]
    }

    // MARK: Antwort lesen

    private static let starts: [(String, String)] = [
        ("wide", "wide"), ("long", "wide"), ("total", "wide"), ("establishing", "wide"), ("weit", "wide"), ("medium", "medium"), ("mid", "medium"),
        ("halbnah", "medium"), ("close", "close"), ("nah", "close"), ("gros", "close"), ("detail", "detail"), ("extreme", "detail"), ("insert", "detail"),
        ("macro", "detail"), ("behind", "behind"), ("back", "behind"), ("von hinten", "behind"), ("over", "behind")]
    private static let none: Set<String> = ["-", "–", "—", "none", "nobody", "no one", "n/a", "silence", "(none)", "nothing"]
    private static let quotes = "\"'“”„«»‚‘’ "
    private static let numbered = "^\\s*[*#-]*\\s*[\\[(]?\\s*(?:scene|szene|part|teil)?\\s*(\\d{1,2})\\s*[\\])\\.:]+\\s*(.+)$"
    private static let unnumbered = "^()\\s*((?:wide|medium|close|detail|behind)\\b[^|]{0,20}\\|.+)$"  // das kleine Modell lässt die Nummer manchmal weg
    private static let voiceOver = "^\\s*(?:the\\s+|der\\s+|die\\s+)?(?:narrator|narration|voice[- ]?over|sprecher(?:in)?|erzähler(?:in)?|off)\\s*(?:says?|sagt)?\\s*:\\s*"
    private static let trailing = "(?:^|(?<=[.!?]))\\s*((?:the\\s+|der\\s+|die\\s+)?[^.!?:|\"“„]{1,40}?(?:\\s+(?:says?|sagt))?\\s*:\\s*[^|]+)$"
    private static let named = "^([^:\"“„]{1,40}?)\\s*(?:says?|sagt)?\\s*:\\s*(.+)$"

    /// Alle Treffer mit ihren Gruppen (nil-Gruppen als leerer Text)
    private static func matches(_ pattern: String, _ s: String, insensitive: Bool = false) -> [[String]] {
        guard let re = try? NSRegularExpression(pattern: pattern, options: insensitive ? .caseInsensitive : []) else { return [] }
        let ns = s as NSString
        return re.matches(in: s, range: NSRange(location: 0, length: ns.length)).map { m in
            (0 ..< m.numberOfRanges).map { m.range(at: $0).location == NSNotFound ? "" : ns.substring(with: m.range(at: $0)) }
        }
    }

    private static func strip(_ s: String, _ chars: String) -> String { s.trimmingCharacters(in: CharacterSet(charactersIn: chars)) }
    private static func bare(_ s: String) -> String { s.trimmingCharacters(in: .whitespacesAndNewlines) }

    /// Vorschläge aus „[n] Ausschnitt | Handlung | Satz“, höchstens so viele wie verlangt. Fehlt der Ausschnitt, gilt der des Weges;
    /// ein Name vor dem Satz sagt, wer spricht.
    static func scenes(_ text: String, _ r: Request) -> [Made] {
        let asked = r.scenes.isEmpty ? [Scene(framing: "medium", seconds: 5, hint: "")] : r.scenes
        let names = r.people.split(whereSeparator: \.isNewline).map { bare(String($0.prefix { $0 != ":" })).lowercased() }.filter { !$0.isEmpty }
        var found: [Made] = []
        for raw in text.split(whereSeparator: \.isNewline) {
            guard found.count < asked.count else { break }
            let line0 = bare(String(raw))
            guard let m = matches(numbered, strip(line0, "`"), insensitive: true).first ?? matches(unnumbered, strip(line0, "`*"), insensitive: true).first else { continue }
            var cols = m[2].split(separator: "|", omittingEmptySubsequences: false).map { bare(String($0)) }
            let head = strip(cols[0], " *:").lowercased()
            let framing = words(head).count <= 4 ? starts.first { head.hasPrefix($0.0) }?.1 : nil
            if framing != nil, cols.count > 1 { cols.removeFirst() }
            var action = bare(strip(flat(cols[0]), "*"))
            if cols.count == 1 {  // ohne letzten Trenner: „… on a table. The narrator says: "…"“, „… Hase: Ich muss weg.“, „… am Mond. -“
                action = action.replacingOccurrences(of: "\\s+[-–—]$", with: "", options: .regularExpression)
                if let re = try? NSRegularExpression(pattern: trailing, options: .caseInsensitive),
                   let hit = re.firstMatch(in: action, range: NSRange(location: 0, length: (action as NSString).length)) {
                    let said = (action as NSString).substring(with: hit.range(at: 1)), before = (action as NSString).substring(to: hit.range(at: 1).location)
                    cols = [before, said]
                    action = bare(before)
                }
            }
            // Chinesisch und Japanisch schreiben ohne Leerzeichen
            if words(action).count < 2, !(action.count > 3 && has(action, "[\\u3040-\\u30ff\\u3400-\\u9fff]")) { continue }
            var line = "", speaker = ""
            if r.lines != "none", cols.count > 1 {
                var said = bare(cols.dropFirst().joined(separator: " ")).replacingOccurrences(of: voiceOver, with: "", options: [.regularExpression, .caseInsensitive])
                if r.lines == "lipsync", let who = matches(named, said).first, names.isEmpty || names.contains(bare(who[1]).lowercased()) {
                    speaker = bare(who[1])
                    said = who[2]
                }
                line = bare(strip(bare(said), quotes))
                if none.contains(strip(line.lowercased(), " .")) { line = ""; speaker = "" }
            }
            let own = asked[found.count].framing
            found.append(Made(framing: framing ?? (framings.contains(own) ? own : "medium"), action: action, line: line, speaker: speaker))
        }
        return found
    }
}
