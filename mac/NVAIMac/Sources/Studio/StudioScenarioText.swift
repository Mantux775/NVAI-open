import Foundation

/// Langes Video aus einem Szenario: die Handlung in Teile teilen, das Sprachmodell fragen und seine Zeilen lesen (scenario.py unter
/// Windows). Es schreibt je Einstellung eine Zeile mit Länge, Schnitt (NEW) oder Anschluss (CONT), Bild-Prompt und Satz. Anschlüsse
/// setzen den Clip davor fort, ein Schnitt bekommt ein eigenes Startbild. Gegen Drift: höchstens `maxChain` Anschlüsse
/// hintereinander. Nur Foundation, damit sich das für sich allein gegen Windows vergleichen lässt.
enum StudioScenario {
    static let clips = 3...5
    static let usual = 4
    static let longest = 300
    /// je Aufruf des Sprachmodells
    static let perCall = 14
    /// danach ein Schnitt mit neuem Startbild
    static let maxChain = 4

    struct Shot: Equatable, Sendable {
        var seconds: Int
        var continues: Bool
        var prompt: String
        var line = ""
        var speaker = ""
        /// Schnitt gegen Drift, nicht aus dem Drehbuch
        var reanchor = false
    }

    /// wie Pythons round(): die Mitte geht zur geraden Zahl
    private static func whole(_ x: Double) -> Int { Int(x.rounded(.toNearestOrEven)) }
    private static func size(_ s: String) -> Int { s.unicodeScalars.count }
    private static func words(_ s: String) -> [String] { s.split(whereSeparator: \.isWhitespace).map(String.init) }

    static func count(_ seconds: Double) -> Int { max(1, whole(seconds / Double(usual))) }

    // MARK: Teile und Nachricht

    private static func pieces(_ s: String, _ at: String) -> [String] { Rx.cached(at).split(s).map { CardText.trim($0) }.filter { !$0.isEmpty } }
    private static let paragraph = "\\n\\s*\\n"
    private static let sentence = "(?<=[.!?…])\\s+"

    /// Teile für je einen Aufruf: an Absätzen, sonst an Sätzen, mit einer Länge je Teil nach seinem Anteil am Text
    static func parts(_ scenario: String, _ seconds: Double) -> [(text: String, seconds: Double)] {
        let text = CardText.trim(scenario), n = count(seconds)
        guard n > perCall else { return [(text, seconds)] }
        var list = pieces(text, paragraph)
        if list.count < 2 { list = pieces(text, sentence) }
        let groups = max(2, (n + perCall - 1) / perCall)
        let want = Double(max(1, list.reduce(0) { $0 + size($1) })) / Double(groups)
        var out: [[String]] = [[]], now = 0
        for p in list {
            if !out[out.count - 1].isEmpty, Double(now) + Double(size(p)) / 2 > want, out.count < groups {
                out.append([])
                now = 0
            }
            out[out.count - 1].append(p)
            now += size(p)
        }
        let chunks = out.filter { !$0.isEmpty }.map { $0.joined(separator: "\n\n") }, all = max(1, chunks.reduce(0) { $0 + size($1) })
        return chunks.map { ($0, seconds * Double(size($0)) / Double(all)) }
    }

    static func message(_ part: String, _ seconds: Double, style: String = "", character: String = "", previous: String = "") -> String {
        let n = count(seconds)
        var out = ["Total length of this part: \(whole(seconds)) seconds in about \(n) shots of 3 to 5 seconds."]
        if !CardText.trim(style).isEmpty { out.append("Visual style of every shot: \(CardText.trim(style))") }
        let figures = character.split(whereSeparator: \.isNewline).map { CardText.trim(String($0)) }.filter { !$0.isEmpty }
        if figures.count == 1 {
            out.append("Main character, with the same look in every shot: \(figures[0])")
        } else if !figures.isEmpty {
            out.append("Characters, each with the same look in every shot. Call them by exactly these names in every picture they "
                       + "appear in and as the speaker of their lines: \(figures.joined(separator: " | "))")
        }
        if !CardText.trim(previous).isEmpty { out.append("The film so far ends with this shot (continue the story from there): \(CardText.trim(previous))") }
        out += ["Scenario:", CardText.trim(part), "", "Write the lines now, from [1] to about [\(n)]."]
        return out.joined(separator: "\n")
    }

    // MARK: Zeilen lesen

    private static let head = #"^\s*[\[(]?\s*(\d{1,3})\s*[\])\.:]\s*(\d+(?:[.,]\d+)?)\s*(?:s\b|sec\w*|seconds?)?\s*\|\s*(?:([A-Za-z]+)\s*(?:\||$)\s*)?(.*)$"#
    /// Kopf der nächsten Einstellung mitten in der Zeile (alle Einstellungen in einer Zeile)
    private static let nextHead = #"(?<=\S)\s+(?=[\[(]\s*\d{1,3}\s*[\])]\s*\d+(?:[.,]\d+)?\s*(?:s\b|sec\w*|seconds?)?\s*\|)"#
    /// Platzhalter, die das Modell aus der Formbeschreibung abschreibt
    private static let placeholder = #"^\s*<?(picture|image|visual)>?\s*(\|\s*<?(speech|dialogue|line)>?\s*)?$"#
    /// Sätze ohne Inhalt fürs Bild: „No dialogue.“, „Nobody speaks.“
    private static let noSpeech = #"(?:^|(?<=[.!?]))\s*(?:no (?:additional |further |more |other )?(?:dialogue|speech|one speaks)|nobody speaks|silence|"#
        + #"there is no dialogue|[^.!?"“„]{0,60}\bdialog(?:ue)? (?:is|remains) (?:absent|empty|silent))[^.!?]*[.!?]?"#
    /// Ein Satz mit wörtlicher Rede im Bildtext: wer spricht und was
    private static let spoken = #"(?:^|(?<=[.!?]))\s*([^.!?"“„]{0,240}?\b(?:says?|said|asks?|calls?|shouts?|whispers?|replies|answers?)\b[^"“„]{0,40}?)[:,]?\s*["“„]([^"“”„]{2,})["”“]"#
    private static let lengthNote = #",?\s*\b\d(?:\s*[–-]\s*\d)?\s*(?:s|sec|secs|seconds?)\b\s*:"#
    private static let quoted = "[\"“„”«»]([^\"“„”«»]{2,})[\"“„”«»]"
    private static let none: Set<String> = ["-", "–", "—", "none", "nobody", "no one", "n/a", "silence", "(none)", "nothing"]

    /// (Satz, Sprecher) aus der letzten Spalte: zitierter Text ist der Satz, der Rest nennt, wer spricht
    private static func speech(_ text: String) -> (line: String, who: String) {
        let raw = CardText.trim(text)
        if raw.isEmpty || none.contains(CardText.trim(raw.lowercased(), " .")) { return ("", "") }
        let said = Rx.cached(quoted).all(raw).compactMap { $0[1] }
        guard !said.isEmpty else { return (CardText.trim(raw, "\"' "), "") }
        let who = Rx.cached(#"\b(says?|said|speaks?|asks?|shouts?|whispers?|calls?|replies)\b.*$"#).sub(Rx.cached(quoted).sub(raw, with: ""), with: "")
        return (said.map { CardText.trim($0) }.joined(separator: " "), CardText.trim(who, " :,-–—()"))
    }

    /// Steht die Rede im Bildtext, wird sie herausgelöst: (Bild ohne Zitat und Sprecher, Satz, Sprecher). Die Handlung im selben Satz
    /// bleibt („He rests one arm around her shoulders and says: …“ → „He rests one arm around her shoulders.“).
    private static func split(_ text: String) -> (picture: String, line: String, who: String) {
        let picture = CardText.trim(Rx.cached(noSpeech).sub(text, with: ""))
        guard let m = Rx.cached(spoken).search(picture), let clause = m[1], let start = m.range(1)?.lowerBound, let said = m[2] else { return (picture, "", "") }
        let verb = Rx.cached(#"\b(says?|said|asks?|calls?|shouts?|whispers?|replies|answers?)\b"#).search(clause)
        let before = verb.map { String(clause[..<$0.range.lowerBound]) } ?? clause
        let who = speaker(CardText.trim(before, " ,:;-–—"))
        var keep = trimEnd(before)
        if !who.isEmpty, keep.hasSuffix(who) { keep = String(keep.dropLast(who.count)) }  // „…, then the fisherman“ → „…, then“
        keep = CardText.trim(Rx.cached(#"(?:\s*(?:,|;|\band\b|\bthen\b))+\s*$"#).sub(trimEnd(keep), with: ""))
        if !keep.isEmpty, !who.isEmpty, keep.lowercased() == who.lowercased() { keep = "" }
        if !keep.isEmpty, !CardText.ends(keep) { keep += "." }
        var rest = String(picture[m.range.upperBound...])
        if !(trimEnd(said).last.map { ".!?…".contains($0) } ?? false), let tail = Rx.cached(#"[^.!?]{0,60}[.!?]"#).match(rest) {
            rest = String(rest[tail.range.upperBound...])  // „… says "Hello", smiling.“: Der Satz endet erst nach dem Zitat
        }
        return (CardText.squeeze(picture[..<start] + " " + keep + " " + rest), CardText.trim(said), who)
    }

    private static func trimEnd(_ s: String) -> String { CardText.trimEnd(s, " \n\t\r") }

    /// Wer spricht: der letzte Satzteil vor „says“, wenn er wie ein Subjekt aussieht („the old man“, „his granddaughter“, „she“)
    private static func speaker(_ before: String) -> String {
        let parts = Rx.cached(#",|;|\band\b|\bthen\b"#).split(before).map { CardText.trim($0) }.filter { !$0.isEmpty }
        guard let last = parts.last else { return "" }
        let w = words(last)
        if w.count > 1, let end = Rx.cached(#"\b(he|she|they)\s*$"#).search(last)?[1] { return end }  // „… toward the camera as he“
        if ["he", "she", "they", "i", "we"].contains(w[0].lowercased()) { return w.count > 1 ? w[0] : last }
        if w.count <= 5, ["the", "his", "her", "their", "a", "an", "old", "young", "little"].contains(w[0].lowercased()) { return last }
        // „… as he raises his face toward the camera and says“: Subjekt des vorigen Verbs
        if Rx.cached(#"\b(?:and|then)\s*$"#).found(CardText.trim(before)) { return Rx.cached(#"\b(he|she|they)\b"#).all(last).last?[1] ?? "" }
        return ""
    }

    /// Einstellungen aus „[n] Sekunden | NEW/CONT | Bild | Satz“. Das Bild darf auch in den Zeilen nach der Kopfzeile stehen, die Rede
    /// auch im Bildtext. Unlesbares fällt weg.
    static func shots(_ text: String) -> [Shot] {
        var found: [(m: Rx.Match, more: [String])] = []
        for raw in Rx.cached(nextHead, ignoreCase: false).sub(text, with: "\n").split(whereSeparator: \.isNewline) {
            let line = CardText.trim(CardText.trim(CardText.trim(String(raw)), "*`"))
            if let m = Rx.cached(head, ignoreCase: false).match(line) { found.append((m, [])) } else if !line.isEmpty, !found.isEmpty { found[found.count - 1].more.append(line) }
        }
        return found.compactMap { m, more in
            let secs = m[2].flatMap { Double($0.replacingOccurrences(of: ",", with: ".")) } ?? Double(usual)
            let kind = (m[3] ?? "NEW").uppercased()
            var top = CardText.trim(m[4] ?? "")
            if Rx.cached(placeholder).match(top) != nil { top = "" }
            // Zeilen danach gehören nur dann zum Bild, wenn die Kopfzeile selbst keins hat (sonst sind es Anmerkungen)
            let body = top.isEmpty ? CardText.trim(([top] + more).joined(separator: " ")) : top
            let cols = body.components(separatedBy: " | ").map { body.contains(" | ") ? CardText.trim($0) : $0 }
            // „… the bow. -“: leere Rede ohne Trenner angehängt
            var picture = CardText.trim(CardText.trim(Rx.cached(#"\s+[-–—]\s*$"#).sub(CardText.trim(cols[0]), with: "")), "\"")
            // „…, 3–5 seconds: …“ aus der Anfrage abgeschrieben, nur am Anfang
            let front = String(picture.prefix(90))
            if let note = Rx.cached(lengthNote).search(front) { picture = front[..<note.range.lowerBound] + ":" + front[note.range.upperBound...] + picture.dropFirst(90) }
            var (line, who) = cols.count > 1 ? speech(cols.dropFirst().joined(separator: " | ")) : ("", "")
            if line.isEmpty { (picture, line, who) = split(picture) }
            guard words(picture).count >= 4 else { return nil }
            return Shot(seconds: min(clips.upperBound, max(clips.lowerBound, whole(secs))),
                        continues: kind.hasPrefix("CONT") || kind == "C", prompt: picture, line: CardText.trimEnd(CardText.trim(line), ",;"), speaker: who)
        }
    }

    // MARK: Ohne Drehbuch, und die Kette

    /// Sätze gleichmäßig auf die Einstellungen verteilen; derselbe Absatz läuft als Anschluss weiter, ein neuer beginnt mit einem Schnitt
    static func spread(_ part: String, _ seconds: Double) -> [Shot] {
        let text = CardText.trim(part)
        var list = pieces(text, paragraph).enumerated().flatMap { i, p in pieces(p, sentence).map { (para: i, text: $0) } }
        if list.isEmpty { list = [(0, text)] }
        let n = max(1, min(count(seconds), list.count))
        var out: [Shot] = [], before = -1
        for k in 0..<n {
            let group = Array(list[(k * list.count / n)..<((k + 1) * list.count / n)])
            guard let first = group.first, let last = group.last else { continue }
            out.append(Shot(seconds: usual, continues: k > 0 && first.para == before, prompt: group.map(\.text).joined(separator: " ")))
            before = last.para
        }
        return out
    }

    /// Die erste Einstellung ist ein Anfang, nach `maxChain` Anschlüssen kommt ein Schnitt, und die Längen ergeben zusammen möglichst
    /// die gewünschte (in ganzen Sekunden je Einstellung)
    static func settled(_ shots: [Shot], _ seconds: Double) -> [Shot] {
        var out = shots, run = 0
        for i in out.indices {
            out[i].continues = out[i].continues && i > 0
            run = out[i].continues ? run + 1 : 0
            if run > maxChain {
                out[i].continues = false
                out[i].reanchor = true
                run = 0
            }
        }
        var diff = whole(seconds) - out.reduce(0) { $0 + $1.seconds }
        let step = diff > 0 ? 1 : -1
        while diff != 0, !out.isEmpty {
            var moved = false
            for i in out.indices where diff != 0 && clips.contains(out[i].seconds + step) {
                out[i].seconds += step
                diff -= step
                moved = true
            }
            if !moved { break }
        }
        return out
    }
}
