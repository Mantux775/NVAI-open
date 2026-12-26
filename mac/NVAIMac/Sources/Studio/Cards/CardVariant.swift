import Foundation

/// Neue Karte aus einer Karte, wie server/nvai/card_variant.py unter Windows:
/// - same: dieselbe Figur in anderer Kleidung oder dasselbe Stück verändert; Kleidung, Farben und Material auf Wunsch aus dem
///   Bild einer zweiten Karte (look)
/// - match: eine neue Figur oder ein neues Stück, das zur Ausgangskarte passt
/// Die neue Karte steht für sich; in variant merkt sie sich, nach welchen Bildern ihr Hauptbild entsteht. Ihre Beschreibung
/// enthält nur, was für sie gilt: Stünde die alte Kleidung noch darin, zöge jede Ansicht sie wieder an. Muster aus
/// CardVariantPatterns, geprüft mit golden_cards.
enum CardVariant {
    private typealias P = CardVariantPatterns
    static let modes = ["same", "match"]
    static let people = ["person", "group"]

    // MARK: Beschreibungen zerlegen

    private static let words: [(key: String, rx: Rx)] = [("color", P.color), ("condition", P.condition), ("material", P.material), ("size", P.size)]
    private static let wornRx = Rx("\\b(?:\(P.worn))\\b")
    private static let andOnly = Rx(#"\W*(?:and|und)\W*"#)

    /// Ist dieser Satzteil Kleidung? sep ist, was ihn mit dem Rest verbindet („wearing“, „in“, Komma).
    private static func clothes(_ sep: String, _ part: String) -> Bool {
        if P.garment.found(part) { return true }
        if wornRx.found(sep) { return !(P.glasses.found(part) || P.body.found(part)) }
        return Rx.cached(#"\bin\s*$"#).found(sep) && (P.onlyColor.full(part) || P.fabric.found(part))  // „a woman in red“
    }

    private static func sentences(_ text: String) -> [String] { CardText.sentences(CardText.squeeze(text)).filter { !$0.isEmpty } }

    private static func parts(_ sentence: String) -> [(sep: String, part: String)] {
        let bits = P.joint.split(CardText.trimEnd(sentence, ".!? "))
        return stride(from: 0, to: bits.count, by: 2).compactMap { i in
            let part = bits[i].trimmingCharacters(in: .whitespacesAndNewlines)
            return part.isEmpty ? nil : (i > 0 ? bits[i - 1] : "", part)
        }
    }

    /// Gehört der Teil zu dem davor („a red coat with a fur collar“, „covered in dust“)?
    private static func hangs(_ sep: String, _ part: String) -> Bool {
        (Rx.cached(#"\b(?:with|mit|in)\s*$"#).found(sep) || P.goesOn.match(part) != nil) && !(P.body.found(part) || P.glasses.found(part))
    }

    /// Beschreibung ohne die Satzteile, für die gone(Verbindung, Teil) gilt, samt dem, was an ihnen hängt; was übrig bleibt,
    /// liest sich weiter: „a man with a beard and a cap“ ohne Bart wird „a man with a cap“.
    static func without(_ text: String, _ gone: (String, String) -> Bool) -> String {
        var out: [String] = []
        for s in sentences(text) {
            var kept = "", dropped = false, anyDropped = false, joint = ""
            for (sep, part) in parts(s) {
                if gone(sep, part) || (dropped && (hangs(sep, part) || P.onlyColor.full(part))) {
                    if !dropped, Rx.cached(#"\w"#).found(sep), !andOnly.full(sep) { joint = sep }
                    dropped = true
                    anyDropped = true
                    continue
                }
                kept += (kept.isEmpty ? "" : dropped ? glue(joint, sep, part) : sep) + part
                dropped = false
                joint = ""
            }
            kept = CardText.squeeze(kept)
            let alone = Rx.full(#"(?:she|he|they|it|sie|er|es|(?:the|der|die|das)\s+\w+|\w+)"#, kept)
            if !Rx.cached(#"\w"#).found(kept) || (anyDropped && alone && !Rx.full(P.who, kept)) { continue }  // „She wears a red coat.“: übrig wäre nur „She“
            let end = CardText.ends(kept) ? "" : "."
            out.append((anyDropped || !out.isEmpty ? CardText.capital(kept) : kept) + end)
        }
        return out.joined(separator: " ")
    }

    /// Womit der nächste Teil an den Satz kommt, wenn die davor weggefallen sind; joint verband den ersten davon
    private static func glue(_ joint: String, _ sep: String, _ part: String) -> String {
        if !Rx.full(#"\W*(?:and|und)?\W*"#, sep) { return Rx.cached(#"^\W*(?:and|und)\s+"#).sub(sep, with: " ") }  // bringt seine Verbindung mit
        if Rx.cached(#"\b(?:with|mit)\s*$"#).found(joint) { return joint }
        if wornRx.found(joint), P.glasses.found(part) || P.garment.found(part) { return joint }
        if !joint.isEmpty, Rx.cached(#"\w"#).found(sep) || wornRx.found(joint) {  // „in a red coat and round glasses“
            return Rx.cached(#"\b(?:und|trägt|gekleidet|bekleidet)\b"#).found(sep + joint) ? " mit " : " with "
        }
        return sep
    }

    /// Nur die Kleidung aus einer Beschreibung: „a grey sweater, blue jeans, brown leather boots“; "" ohne
    static func clothes(of text: String) -> String {
        var out: [String] = []
        let own = Rx.cached("^(?:(?:her|his|their|the|its|ihr\\w*|sein\\w*)\\s+)?(?:\(P.worn))\\s+")
        for s in sentences(text) {
            var last = false
            for (sep, part) in parts(s) {
                if last, Rx.cached(#"\b(?:with|mit)\s*$"#).found(sep), hangs(sep, part) {
                    out[out.count - 1] += sep + part  // „an oilskin coat with brass buckles over a sweater“
                } else if clothes(sep, part) {
                    let word = P.onlyColor.full(part) ? "\(part) clothing" : part
                    out.append(own.sub(word, with: ""))
                    last = true
                } else if last, hangs(sep, part) {
                    out[out.count - 1] += sep + part
                } else if last, P.onlyColor.full(part) {
                    let before = out[out.count - 1]
                    out[out.count - 1] = (before.hasSuffix(" clothing") ? String(before.dropLast(9)) : before) + "\(sep)\(part) clothing"
                } else {
                    last = false
                }
            }
        }
        return out.map { ["A", "An", "The"].contains(String($0.prefix { $0 != " " })) ? CardText.small($0) : $0 }.joined(separator: ", ")
    }

    /// Nennt der Satzteil nur Eigenschaften des ganzen Stücks („painted dark green“) und keinen Teil?
    private static func bare(_ text: String) -> Bool {
        var rest = text
        for w in words { rest = w.rx.sub(rest, with: " ") }
        return rest != text && Rx.cached(#"[\w'-]+"#).all(rest).allSatisfy { P.fill.full($0.whole) }
    }

    /// Endet der Text auf einem Adjektiv („A small“), fehlt also noch das Hauptwort?
    private static func open(_ text: String) -> Bool {
        if Rx.cached(#"\s(?:of|from|in|aus)\s"#).found(text) { return false }  // „A teapot of porcelain“
        let last = text.components(separatedBy: " ").last ?? ""
        return Rx.full(P.adjective, last) || words.contains { $0.rx.full(last) }
    }

    /// Die Beschreibung eines Stücks in Abschnitten: true, wo sie das Ganze meint („A rusty red pickup“), false, wo es um Teile
    /// geht („with a black roof“). Aneinandergehängt ergeben sie wieder den Text.
    private static func own(_ text: String) -> [(text: String, whole: Bool)] {
        var out: [(String, Bool)] = []
        for (n, s) in sentences(text).enumerated() {
            var gap = out.isEmpty ? "" : " "
            if n > 0, P.itself.match(s) == nil {
                out.append((gap + s, false))
                continue
            }
            let cut = P.parts.search(s)?.range.lowerBound ?? s.endIndex
            var named = false  // „A rusty, red pickup, black roof“: Bis zum Hauptwort gehört auch nach dem Komma alles zum Ganzen
            for bit in Rx.cached("(?=[,;])").split(String(s[..<cut])) {
                let plain = CardText.trim(bit, " ,;.!?")
                out.append((gap + bit, !named || bare(plain)))
                gap = ""
                named = named || !open(plain)
            }
            if cut < s.endIndex { out.append((String(s[cut...]), false)) }
        }
        return out
    }

    /// Text ohne die Wörter zu topic; only: nur diese Werte (die des ganzen Stücks, wenn sie bei einem Teil wiederkehren)
    private static func drop(_ text: String, _ topic: String, _ only: Set<String>? = nil) -> String {
        let word = words.first { $0.key == topic }!.rx, rx = word.pattern
        func cut(_ m: Rx.Match) -> String {
            guard let only else { return " " }
            return Set(word.all(m.whole).map { $0.whole.lowercased() }).isSubset(of: only) ? " " : m.whole
        }
        let of = Rx.cached("\\s+(?:made\\s+)?(?:(?:entirely|out)\\s+)?(?:of|from|aus)\\s+(?:(?:solid|dark|light|old|polished|massive[mrn]?|dunkle[mrn]|helle[mrn])\\s+)?\(rx)(?=\\s*(?:[,.;]|$))")
        return Rx.cached("(?:\\b(?:painted|coloured|colored|lackiert in)\\s+)?\(rx)(?:\\s*(?:,|and|und)\\s*(?=\(rx)))?[\\s,]*").sub(of.sub(text, cut), cut)
    }

    /// Beschreibung eines Fahrzeugs oder Gegenstands ohne Farbe, Zustand, Material oder Größe. Was nur ein Teil hat („a black
    /// roof“), bleibt; every: alles fällt weg, weil der Look von einer anderen Karte kommt. old: Angaben der Ausgangskarte.
    private static func plain(_ given: String, _ topics: Set<String>, every: Bool = false, old: [String: JSONValue] = [:]) -> String {
        var text = given
        for topic in topics.intersection(words.map(\.key)).sorted() {
            if every || topic == "condition" {
                text = drop(text, topic)
                continue
            }
            let rx = words.first { $0.key == topic }!.rx, bits = own(text)
            var values = Set(bits.filter(\.whole).flatMap { rx.all($0.text).map { $0.whole.lowercased() } })
            values.insert(value(old[topic]).lowercased())
            var kept: [String] = []
            for (given, whole) in bits {
                var bit = given
                if !whole, topic == "color" { bit = P.shellColor.sub(bit) { $0["shell"] ?? "" } }
                else if !whole, topic == "size" { bit = Rx.cached("\\b\(P.measure)\\b").sub(bit, with: " ") }
                var left = drop(bit, topic, whole ? nil : values).trimmingCharacters(in: .whitespacesAndNewlines)
                if whole, left != bit.trimmingCharacters(in: .whitespacesAndNewlines), let before = kept.last, open(before), !CardText.trim(left, ",; ").isEmpty {
                    left = CardText.trimStart(left, ",; ")  // „A small, red pickup“: Das Komma trennte nur zwei Adjektive
                }
                kept.append(left)
            }
            text = kept.joined(separator: " ")
            if topic == "material" {  // „of white porcelain“
                text = Rx.cached("\\s(?:made\\s+)?(?:of|from|aus)\\s+(\(P.colorWords))(?=\\s*(?:[,.;]|$))").sub(text) { " in \($0[1] ?? "")" }
            }
        }
        let verb = #"\s+(is|are|ist|sind)"#, its = "(?:(?<=[.!?]\\s)|^)\(P.itself.pattern)"
        text = Rx.cached("\(its)\(verb)\\s+(?:and|und)\\s+(?=(?:the|its|der|die|das|sein\\w*)\\b)|\(its)\(verb)\\s*(?:[.!?;]\\s*|$)").sub(CardText.squeeze(text), with: "")
        text = Rx.cached("\(verb)\\s*(?:(?:,|and\\b|und\\b)\\s*)+").sub(text) { " \($0[1] ?? "") " }
        text = Rx.cached(#"(?<=[.!?]\s)[a-zäöü]"#, ignoreCase: false).sub(text) { $0.whole.uppercased() }
        text = Rx.cached(#"\s+([,.;])"#).sub(CardText.squeeze(text)) { $0[1] ?? "" }
        text = Rx.cached(#"^[,;\s]+|(?<=[.!?])\s*[,;]"#).sub(text, with: "")
        let now = text
        text = Rx.cached(#"\b(an?|A|An)\s+(?=[\w-])(?!(?:and|with|in|of)\b)"#, ignoreCase: false).sub(now) { "\(article(String(now[$0.range.upperBound...]), $0[1] ?? "a")) " }
        text = CardText.trimEnd(Rx.cached(#",\s*(?=[,.;])"#).sub(text, with: ""), " ,;").trimmingCharacters(in: .whitespacesAndNewlines)
        return Rx.cached(#"\w"#).found(text) ? text : ""
    }

    private static func article(_ rest: String, _ old: String) -> String {
        let vowel = Rx.cached(#"\d+"#).match(rest).map { $0.whole.hasPrefix("8") || $0.whole == "11" || $0.whole == "18" }
            ?? (Rx.cached(#"[aeio]|u(?!ni|se)"#).match(rest) != nil)
        let word = vowel ? "an" : "a"
        return old.hasPrefix("A") ? CardText.capital(word) : word
    }

    private static func pieces(_ text: String) -> Set<Int> { Set(P.pieces.indices.filter { P.pieces[$0].found(text) }) }

    /// Nennt der Text nur solche Stücke und keine andere Kleidung?
    private static func pieceOnly(_ text: String) -> Bool {
        var rest = text
        for rx in P.pieces { rest = rx.sub(rest, with: " ") }
        return !pieces(text).isEmpty && !P.garment.found(rest)
    }

    private static func value(_ v: JSONValue?) -> String {
        guard let v, !v.isNull else { return "" }
        return v.stringValue ?? v.intValue.map(String.init) ?? v.doubleValue.map { "\($0)" } ?? ""
    }

    /// Der Text aus „Was ist anders?“ als Satz der Beschreibung, ohne „sie trägt jetzt“ davor und „statt …“ dahinter
    static func tidy(_ given: String) -> String {
        var text = String(CardText.squeeze(given).prefix(1500))
        text = Rx.cached(#"\s+(?:instead of|rather than|(?:an)?statt|anstelle)\b[^,.;!?]*"#).sub(text, with: "")
        text = CardText.trim(Rx.cached("^(?:(?:she|he|they|it|sie|er|es|the \\w+)\\s+)?(?:(?:is|are|now|jetzt)\\s+)*(?:\(P.worn))\\s+(?:(?:now|jetzt|nun)\\s+)?").sub(text, with: ""), " ,;")
        return text.isEmpty ? "" : CardText.capital(text) + (CardText.ends(text) ? "" : ".")
    }

    // MARK: Was anders ist

    /// Worum geht es in „Was ist anders?“ Bei Figuren steht im Zweifel Kleidung da; bei Fahrzeugen und Gegenständen zählt nur, was
    /// das ganze Stück meint („dark green“, nicht „green doors“). new: Der Text beschreibt ein neues Stück.
    static func topics(_ kind: String, _ change: String, new: Bool = false) -> Set<String> {
        if change.isEmpty { return [] }
        guard people.contains(kind) else {
            let whole = new ? own(change).filter(\.whole).map(\.text).joined(separator: " ")
                : Rx.cached("[,;.!?]|\(P.parts.pattern)").split(change).filter(bare).joined(separator: " , ")
            var found = Set(words.filter { $0.rx.found($0.key == "condition" ? change : whole) }.map(\.key))
            if P.otherColor.found(change) { found.insert("color") }
            return found
        }
        var found = Set([("hair", P.hair), ("beard", P.beard), ("glasses", P.glasses), ("age", P.age), ("body", P.build)].filter { $0.1.found(change) }.map(\.0))
        let own = P.outfit.found(change) && (P.sameOnes.found(change) || P.state.found(change))
        let named = own ? P.outfit.sub(change, with: " ") : change
        if pieceOnly(named) {
            found.insert("piece")
        } else if !clothes(of: named).isEmpty || !(!found.isEmpty || own || P.state.found(change) || P.body.found(change)) {
            found.insert("clothing")
        }
        return found
    }

    /// Zeigt die Karte ein Kind oder einen Jugendlichen? Das Alter aus den Angaben zählt, sonst die Beschreibung.
    static func minor(_ c: StudioCharacter) -> Bool {
        guard people.contains(c.kind), CardFacts.human(c) else { return false }
        let desc = c.looksText
        if c.kind == "person", let age = c.facts["age"]?.intValue { return age < 18 }
        if c.facts["who"]?.stringValue == "children" { return true }
        var ages = P.years.all(desc).compactMap { $0[1].flatMap(Int.init) }
        if c.kind == "person", ages.isEmpty, !desc.isEmpty, let age = CardFacts.guess(desc)["age"]?.intValue { ages = [age] }
        if ages.contains(where: { $0 < 18 }) || P.young.found(desc) { return true }
        if c.kind == "person", !ages.isEmpty { return false }
        return P.child.found(desc) || (P.family.found(desc) && !P.grown.found(desc))
    }

    /// Für die neue Karte: sie selbst, oder die Ausgangskarte zeigt ein Kind und hier steht kein Alter
    private static func isMinor(_ c: StudioCharacter) -> Bool {
        if let v = c.variant, v["of"]?["minor"]?.boolValue == true,
           v["mode"]?.stringValue == "same" || (c.facts["age"]?.isNull ?? true) { return true }
        return minor(c)
    }

    /// Zeigt die Karte ein Kind oder einen Jugendlichen, steht das in jedem Prompt der Variante, auch in einem eigenen
    static func safety(_ c: StudioCharacter) -> String {
        guard isMinor(c) else { return "" }
        let noun = CardFacts.noun(c)
        return "\(c.kind == "group" ? "Everybody is" : "The \(noun.isEmpty ? "child" : noun) is") fully dressed in complete, age-appropriate clothing."
    }

    /// Kinder und Jugendliche: keine Wörter, die gegen safety stehen
    static func check(_ c: StudioCharacter, _ text: String) throws {
        guard isMinor(c), let word = P.undressed.search(text)?.whole else { return }
        throw StudioError(t("Kinder und Jugendliche bekommen hier nur vollständige, altersgerechte Kleidung. Bitte „\(word)“ weglassen.",
                            "Children and teenagers only get complete, age-appropriate clothing here. Please leave out “\(word)”."))
    }

    // MARK: Neue Karte

    /// Das Bild, nach dem gerechnet wird: das gewählte Hauptbild, sonst eine andere gewählte Ansicht, die alles zeigt
    static func picture(_ c: StudioCharacter) -> String? {
        ["main", "front", "closeup", "side", "three_quarter", "profile"].lazy.compactMap { c.chosen($0)?.assetID }.first
    }

    private static let sameStyle = "Exactly the same picture style, line work, shading and colors as in the first image."

    /// (Beschreibung, Angaben und Stil der neuen Karte, ihre Herkunft für variant). facts: bei same nur, was sich ändert (null
    /// entfernt), bei match alles, was über die neue Figur bekannt ist. drawn, lookDrawn: ist die Vorlage gezeichnet?
    static func plan(_ base: StudioCharacter, mode: String = "same", change given: String = "", facts: [String: JSONValue] = [:],
                     look: StudioCharacter? = nil, drawn: Bool = false, lookDrawn: Bool = false) throws -> (fields: [String: JSONValue], variant: JSONValue) {
        guard modes.contains(mode) else {
            throw StudioError(t("mode \(mode): möglich sind same (dieselbe Figur, anders) und match (passende neue Figur).",
                                "mode \(mode): possible are same (the same character, changed) and match (a matching new one)."))
        }
        if look != nil, mode == "match" {
            throw StudioError(t("Eine passende neue Karte nimmt den Look von ihrer Ausgangskarte. Für den Look einer dritten Karte „same“ wählen.",
                                "A matching new card takes its look from the card it is made from. For the look of a third card choose “same”."))
        }
        let kind = base.kind, isPeople = people.contains(kind), main = picture(base), change = tidy(given), old = base.facts
        if main == nil, !(mode == "same" && !base.loras.isEmpty) {
            throw StudioError(t("„\(base.name)“ hat noch kein Bild. Erst dort ein Hauptbild erzeugen und wählen.",
                                "“\(base.name)” has no picture yet. Generate and choose a main image there first."))
        }
        if mode == "match" {
            var start: [String: JSONValue] = [:]
            if isPeople {
                if let b = old["being"], facts["being"] == nil { start["being"] = b }
            } else {  // ohne Angaben dasselbe noch einmal anders; nennt der Text etwas, sagt er, was es ist
                let said = topics(kind, change, new: true)
                start = old.filter { facts[$0.key] == nil && !said.contains($0.key) && (change.isEmpty || ["era", "color", "material", "condition"].contains($0.key)) }
            }
            var fields: [String: JSONValue] = ["description": .string(change), "facts": .object(start.merging(facts) { $1 }.filter { !$0.value.isNull })]
            if !base.loras.isEmpty, base.styleID.isEmpty, base.styleText.isEmpty { fields["style"] = .string(sameStyle) }
            return (fields, record(mode, [], change, base, nil, main, drawn, false))
        }
        let changed = Set(facts.keys.filter { facts[$0]! != (old[$0] ?? .null) })
        var said = topics(kind, change)
        var worn = look != nil && isPeople ? clothes(of: CardFacts.looks(look!)) : ""
        let shown = look.flatMap(picture)
        if let look, shown == nil, worn.isEmpty, !(!isPeople && !look.facts.isEmpty) {
            throw StudioError(t("„\(look.name)“ hat weder ein Bild noch eine Beschreibung der Kleidung, die sich übernehmen ließe.",
                                "“\(look.name)” has neither a picture nor a description of clothing to take over."))
        }
        if look != nil, main == nil, worn.isEmpty {
            throw StudioError(t("„\(base.name)“ entsteht nur aus ihrer LoRA; der Look kommt dann aus der Beschreibung der anderen Karte, und dort steht keine Kleidung.",
                                "“\(base.name)” is made from its LoRA alone; the look then comes from the other card's description, which names no clothing."))
        }
        if !isPeople, change.isEmpty, changed.isEmpty, look == nil {
            throw StudioError(t("Was soll anders sein? Eine Angabe ändern, es beschreiben oder den Look einer anderen Karte wählen.",
                                "What should be different? Change a detail, describe it or choose the look of another card."))
        }
        var new = old.merging(facts) { $1 }.filter { !$0.value.isNull }
        var desc = base.looksText.trimmingCharacters(in: .whitespacesAndNewlines), outfit = ""
        let topicSet: Set<String>
        if isPeople {
            if look != nil || change.isEmpty { said.insert("clothing") }
            if said.contains("age"), !changed.contains("age") {  // „20 years older“: das alte Alter stimmt nicht mehr
                new["age"] = CardFacts.guess(change)["age"]
            }
            let wanted = pieces(change)
            func gone(_ key: String, _ sep: String, _ part: String) -> Bool {
                switch key {
                case "clothing": return clothes(sep, part)
                case "piece": return !pieces(part).isDisjoint(with: wanted)
                case "hair": return P.hair.found(part)
                case "beard": return P.beard.found(part)
                case "glasses": return P.glasses.found(part)
                case "age": return P.age.found(part)
                default: return false
                }
            }
            let keys = ["clothing", "piece", "hair", "beard", "glasses", "age"].filter(said.contains)
            if !keys.isEmpty { desc = without(desc) { sep, part in keys.contains { gone($0, sep, part) } } }
            if !worn.isEmpty, said.contains("piece") {  // „a green cap“ zum Look des Kapitäns: Seine Mütze kommt nicht mit
                worn = CardText.trimEnd(without(worn) { gone("piece", $0, $1) }, ".")
            }
            outfit = worn.isEmpty ? "" : CardText.capital(worn) + "."
            topicSet = said
        } else {
            let source = look?.facts ?? [:]
            var all = said.union(changed.filter { ["color", "condition", "material", "size", "era", "drive", "type"].contains($0) })
            if look != nil { all.formUnion(["color", "condition", "material"]) }
            for key in words.map(\.key) where all.contains(key) && !changed.contains(key) {
                new[key] = nil
                if let v = source[key], !value(v).isEmpty, !said.contains(key) { new[key] = v }
            }
            desc = plain(desc, all, every: look != nil, old: old)
            topicSet = all
        }
        let text = [desc, outfit, change].filter { !$0.isEmpty }.map { CardText.ends($0) ? $0 : $0 + "." }.joined(separator: " ")
        return (["description": .string(text), "facts": .object(new)], record(mode, topicSet, change, base, look, main, drawn, lookDrawn))
    }

    private static func origin(_ c: StudioCharacter, _ asset: String?, _ drawn: Bool) -> [String: JSONValue] {
        ["id": .string(c.id), "name": .string(c.name), "kind": .string(c.kind), "noun": .string(CardPrompts.subject(c, drawn: drawn)),
         "asset_id": asset.map(JSONValue.string) ?? .null]
    }

    private static func record(_ mode: String, _ topics: Set<String>, _ change: String, _ base: StudioCharacter, _ look: StudioCharacter?, _ main: String?,
                               _ drawn: Bool, _ lookDrawn: Bool) -> JSONValue {
        var of = origin(base, main, drawn)
        of["minor"] = .bool(minor(base))
        var from: JSONValue = .null
        if let look {
            var o = origin(look, picture(look), lookDrawn)
            o["worn"] = .bool(P.garment.found(CardFacts.looks(look)))
            from = .object(o)
        }
        return .object(["mode": .string(mode), "topics": .array(topics.sorted().map(JSONValue.string)), "change": .string(change), "of": .object(of), "look": from])
    }

    /// Bilder der Vorlagen in der Reihenfolge, in der der Prompt sie nennt: Ausgangskarte, dann Look
    static func pictures(_ c: StudioCharacter) -> [String] {
        guard let of = c.variant?["of"]?["asset_id"]?.stringValue, !of.isEmpty else { return [] }
        return [of, c.variant?["look"]?["asset_id"]?.stringValue ?? ""].filter { !$0.isEmpty }
    }

    // MARK: Prompt

    private static let same = ["person": ["face", "hair", "age", "skin tone", "body"], "animal": ["breed", "face", "fur color and markings", "ears", "tail", "body"],
                               "creature": ["face", "body", "skin or fur", "features"], "group": ["faces", "hair", "ages", "skin tones", "bodies"]]
    private static let thing = ["vehicle": "the same model, body shape, proportions, wheels, lights and parts", "prop": "the same shape, proportions and parts"]
    private static let fresh = [("color", "the color"), ("material", "the material"), ("condition", "the condition"), ("size", "the size"), ("era", "the period"),
                                ("drive", "the side of the steering wheel")]

    private static func list(_ words: [String]) -> String {
        words.count == 1 ? words[0] : words.dropLast().joined(separator: ", ") + " and \(words.last ?? "")"
    }

    /// Soll das Bildmodell den Prompt selbst ausbauen? Nur bei einer passenden neuen Figur, nie bei Kindern
    static func expands(_ c: StudioCharacter) -> Bool {
        c.variant?["mode"]?.stringValue == "match" && people.contains(c.kind) && safety(c).isEmpty
    }

    private static func keepSame(_ c: StudioCharacter, _ v: JSONValue, _ who: String) -> String {
        let topics = Set((v["topics"]?.arrayValue ?? []).compactMap(\.stringValue))
        let look = v["look"].flatMap { ($0["asset_id"]?.stringValue ?? "").isEmpty ? nil : $0 }
        let desc = c.looksText
        var said = v["change"]?.stringValue ?? ""
        if !desc.contains(CardText.trimEnd(said, ".!?")) { said = "" }  // Hat der Nutzer die Beschreibung danach geändert, gilt nur noch sie
        let noun = look?["noun"]?.stringValue ?? "", ofPeople = people.contains(look?["kind"]?.stringValue ?? "")
        if !people.contains(c.kind) {
            let out = "Exactly the same \(who) as in the first image: \(thing[c.kind]!)."
            if look != nil {
                return "\(out) The colors, patterns, materials and wear come from \(ofPeople ? "the clothing of \(noun)" : noun) in the second image, the shape only from the first image."
                    + (said.isEmpty ? "" : " Also new: \(said)")
            }
            var new = fresh.filter { topics.contains($0.0) }.map { key, words in
                let v = value(c.facts[key])
                return words + (v.isEmpty ? "" : " (\(v))")
            }
            if new.isEmpty, said.isEmpty { return "\(out) New is only what is described here." }
            if !said.isEmpty { new.append("this: \(CardText.trimEnd(said, "."))") }
            return "\(out) Changed \(new.count == 1 ? "is" : "are") only \(list(new)). Everything not described differently here stays exactly as in the first image."
        }
        let being = CardFacts.being(c)
        let kept = same[c.kind == "group" || being == "human" ? c.kind : being]!.filter { !topics.contains(CardText.trimEnd($0, "s")) && !topics.contains($0) }
        let head = "Exactly the same \(who) as in the first image: the same \(list(kept))."
        if !topics.contains("clothing") {
            return "\(head) The clothing is the same as in the first image too; new is only \(said.isEmpty ? "what is described here." : "this: \(said)")"
        }
        guard let look else {
            let what = !clothes(of: desc).isEmpty || !(v["change"]?.stringValue ?? "").isEmpty ? "as described here" : "a completely different outfit that suits the character"
            return "\(head) Only the clothing is new, \(what); nothing of the clothing in the first image remains."
        }
        let also = !said.isEmpty && !Self.topics(c.kind, said).isDisjoint(with: ["clothing", "piece"]) ? " Different from the second image, as described here: \(said)" : ""
        if ofPeople {
            return "\(head) The clothing comes from \(noun) in the second image: exactly the same garments, colors, materials, shoes and "
                + "accessories. From the second image take only the clothing; the \(list(kept)) come only from the first image.\(also)"
        }
        if look["worn"]?.boolValue == true { return "\(head) The \(who) wears exactly \(noun) from the second image.\(also)" }
        return "\(head) The clothing is new and designed to match \(noun) in the second image: its colors, patterns, materials and wear, made "
            + "into an outfit. Only the \(who) is in the picture.\(also)"
    }

    /// (Hauptwort im Bildausschnitt, was gleich und was anders ist) für eine passende neue Figur oder ein passendes Stück
    private static func keepMatch(_ c: StudioCharacter, _ v: JSONValue, _ drawn: Bool) -> (it: String, keep: String) {
        let of = v["of"]?["noun"]?.stringValue ?? "the person"
        switch c.kind {
        case "vehicle", "prop":
            let what = c.kind == "vehicle" ? "vehicle" : "object"
            return ("a new \(what) that belongs together with \(of) in the first image",
                    "Clearly a different \(what) with a shape of its own, designed as a set with the one in the first image: the same design, "
                        + "materials, colors, ornaments and wear.")
        case "group":
            return ("a new group of people from the same story as \(of) in the first image",
                    "Clearly different people, each with a face, hair and body of their own. Their clothing belongs to the same world as in the first "
                        + "image: the same style, materials, colors and wear, but other pieces.")
        default:
            let build = drawn ? CardFacts.build(c) : ""
            return ("a new character from the same story as \(of) in the first image",
                    "\(build.isEmpty ? "" : build + " ")This is not \(of) but somebody else, with a face, hair and body of their own. The clothing belongs to the "
                        + "same world as in the first image: the same style, materials, colors and wear, but other pieces.")
        }
    }

    /// Prompt fürs Hauptbild einer Variante: wie eine Ansicht, nur sagt er statt „alles gleich“, was bleibt und was neu ist.
    /// mine: Fotos, die der Nutzer der neuen Karte mitgibt.
    static func prompt(_ c: StudioCharacter, style: StudioStyle?, mine: [Int] = [], things: [(at: Int, text: String)] = []) throws -> String {
        guard let v = c.variant else { return "" }
        let drawn = CardPrompts.drawn(style), subject = CardPrompts.subject(c, drawn: drawn)
        let who = subject.hasPrefix("the ") ? String(subject.dropFirst(4)) : subject
        var it = "", keep: String, more = ""
        if v["mode"]?.stringValue == "match" {
            (it, keep) = keepMatch(c, v, drawn)
            if !mine.isEmpty, c.kind == "person" { more = "The new character is the \(who) from \(CardPrompts.ordinals(mine)): the same face, hair and age." }
        } else {
            keep = keepSame(c, v, who)
            if !mine.isEmpty { more = "The same \(who) is also shown in \(CardPrompts.ordinals(mine))." }
        }
        return try CardPrompts.build(c, "main", withMain: true, style: style, things: things, it: it,
                                     keep: [keep, more, safety(c)].filter { !$0.isEmpty }.joined(separator: " "))
    }
}
