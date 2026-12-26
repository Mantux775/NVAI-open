import Foundation

/// Reguläre Ausdrücke mit den Wegen von Pythons `re`. Die Regeln der Charakterkarten (card_facts.py, cast.py,
/// card_variant.py unter Windows) stehen hier mit denselben Mustern, damit beide Fassungen dieselben Texte schreiben;
/// geprüft mit `golden_cards` gegen Python. Wie dort `re.I`: Groß- und Kleinschreibung ist egal, wenn nicht anders gesagt.
struct Rx: @unchecked Sendable {  // NSRegularExpression darf von mehreren Threads zugleich benutzt werden
    struct Match {
        let text: String
        let range: Range<String.Index>
        fileprivate let result: NSTextCheckingResult

        /// Gruppe n (0 = der ganze Treffer); nil, wenn sie nicht beteiligt war
        subscript(_ n: Int) -> String? {
            guard n < result.numberOfRanges, let r = Range(result.range(at: n), in: text) else { return nil }
            return String(text[r])
        }

        subscript(_ name: String) -> String? {
            guard let r = Range(result.range(withName: name), in: text) else { return nil }
            return String(text[r])
        }

        var whole: String { String(text[range]) }
        /// Wo Gruppe n steht
        func range(_ n: Int) -> Range<String.Index>? { n < result.numberOfRanges ? Range(result.range(at: n), in: text) : nil }
        var groups: Int { result.numberOfRanges - 1 }
    }

    let pattern: String
    private let re: NSRegularExpression

    init(_ pattern: String, ignoreCase: Bool = true) {
        self.pattern = pattern
        // Die Muster stehen fest im Programm: Ein Fehler darin ist ein Fehler im Programm und fällt beim ersten Test auf
        re = try! NSRegularExpression(pattern: pattern, options: ignoreCase ? [.caseInsensitive] : [])
    }

    private func make(_ r: NSTextCheckingResult, _ s: String) -> Match? {
        Range(r.range, in: s).map { Match(text: s, range: $0, result: r) }
    }

    func all(_ s: String) -> [Match] {
        re.matches(in: s, range: NSRange(s.startIndex..., in: s)).compactMap { make($0, s) }
    }

    func search(_ s: String) -> Match? {
        re.firstMatch(in: s, range: NSRange(s.startIndex..., in: s)).flatMap { make($0, s) }
    }

    func found(_ s: String) -> Bool { search(s) != nil }

    /// re.match: nur am Anfang
    func match(_ s: String) -> Match? {
        re.firstMatch(in: s, options: .anchored, range: NSRange(s.startIndex..., in: s)).flatMap { make($0, s) }
    }

    /// re.fullmatch: der ganze Text
    static func full(_ pattern: String, _ s: String) -> Bool { Rx.cached("\\A(?:\(pattern))\\z").found(s) }
    func full(_ s: String) -> Bool { Rx.full(pattern, s) }

    /// re.sub mit einer Funktion
    func sub(_ s: String, _ make: (Match) -> String) -> String {
        var out = "", last = s.startIndex
        for m in all(s) {
            out += s[last..<m.range.lowerBound]
            out += make(m)
            last = m.range.upperBound
        }
        return out + s[last...]
    }

    func sub(_ s: String, with text: String) -> String { sub(s) { _ in text } }

    /// re.split: Was in Gruppen steht, kommt dazwischen mit zurück
    func split(_ s: String) -> [String] {
        var out: [String] = [], last = s.startIndex
        for m in all(s) {
            out.append(String(s[last..<m.range.lowerBound]))
            for g in 0..<m.groups { out.append(m[g + 1] ?? "") }
            last = m.range.upperBound
        }
        return out + [String(s[last...])]
    }

    // Muster, die aus einem Wert entstehen, nur einmal bauen
    private static let lock = NSLock()
    nonisolated(unsafe) private static var cache: [String: Rx] = [:]

    static func cached(_ pattern: String, ignoreCase: Bool = true) -> Rx {
        let key = (ignoreCase ? "i" : "c") + pattern
        lock.lock()
        defer { lock.unlock() }
        if let r = cache[key] { return r }
        let r = Rx(pattern, ignoreCase: ignoreCase)
        if cache.count > 400 { cache.removeAll() }
        cache[key] = r
        return r
    }

    static func escape(_ s: String) -> String { NSRegularExpression.escapedPattern(for: s) }
}

/// Kleine Helfer für Texte, wie sie die Python-Seite benutzt.
enum CardText {
    /// „ein  Text “ → „ein Text“ (" ".join(text.split()))
    static func squeeze(_ s: String) -> String { s.split(whereSeparator: \.isWhitespace).joined(separator: " ") }

    static func trim(_ s: String, _ chars: String = " \n\t\r") -> String { s.trimmingCharacters(in: CharacterSet(charactersIn: chars)) }

    static func trimEnd(_ s: String, _ chars: String) -> String {
        var t = Substring(s)
        while let c = t.last, chars.contains(c) { t.removeLast() }
        return String(t)
    }

    static func trimStart(_ s: String, _ chars: String) -> String {
        var t = Substring(s)
        while let c = t.first, chars.contains(c) { t.removeFirst() }
        return String(t)
    }

    /// Erster Buchstabe groß, der Rest bleibt
    static func capital(_ s: String) -> String { s.isEmpty ? s : s.prefix(1).uppercased() + s.dropFirst() }
    static func small(_ s: String) -> String { s.isEmpty ? s : s.prefix(1).lowercased() + s.dropFirst() }

    /// Sätze eines Textes, getrennt am Leerraum hinter . ! ?
    static func sentences(_ s: String) -> [String] { Rx.cached(#"(?<=[.!?])\s+"#).split(s) }

    static func ends(_ s: String) -> Bool { s.last.map { ".!?".contains($0) } ?? false }
}
