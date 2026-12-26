import Foundation

/// Angaben einer Charakterkarte je Art, wie server/nvai/card_facts.py unter Windows: was das Modell sonst raten müsste
/// (Geschlecht und Alter einer Figur, Baujahr und Zustand eines Wagens, Anzahl einer Gruppe). `looks` macht daraus mit der
/// Beschreibung einen englischen Text für alle Prompts. Muster und Sätze stehen genauso in card_facts.py: Änderungen immer
/// in beiden, geprüft mit golden_cards.
enum CardFacts {
    struct Fact: Sendable {
        var key: String
        var choices: [String] = []
        var number: ClosedRange<Int>?
        var type: String { !choices.isEmpty ? "choice" : number != nil ? "number" : "text" }

        var json: JSONValue {
            var out: [String: JSONValue] = ["key": .string(key), "type": .string(type)]
            if !choices.isEmpty { out["choices"] = .array(choices.map(JSONValue.string)) }
            if let number { out["min"] = .int(number.lowerBound); out["max"] = .int(number.upperBound) }
            return .object(out)
        }
    }

    static let kinds = ["person", "vehicle", "prop", "group"]
    private static let conditions = ["new", "clean", "used", "worn", "broken"]
    static let facts: [String: [Fact]] = [
        "person": [Fact(key: "being", choices: ["human", "animal", "creature"]), Fact(key: "gender", choices: ["male", "female"]),
                   Fact(key: "age", number: 0...120), Fact(key: "stage", choices: ["young", "adult", "old"])],
        "vehicle": [Fact(key: "type"), Fact(key: "era"), Fact(key: "color"), Fact(key: "condition", choices: conditions),
                    Fact(key: "drive", choices: ["left", "right"])],
        "prop": [Fact(key: "type"), Fact(key: "size"), Fact(key: "material"), Fact(key: "color"), Fact(key: "condition", choices: conditions)],
        "group": [Fact(key: "count", number: 2...40), Fact(key: "who", choices: ["men", "women", "mixed", "children"]),
                  Fact(key: "ages", choices: ["young", "adult", "old", "mixed"]), Fact(key: "role")],
    ]
    static let textMax = 80

    /// Wert als Text, wie str() ihn schreibt
    private static func text(_ v: JSONValue?) -> String {
        guard let v, !v.isNull else { return "" }
        if let s = v.stringValue { return s }
        if let i = v.intValue { return String(i) }
        if let d = v.doubleValue { return String(d) }
        return ""
    }

    /// Geprüfte Angaben dieser Art; leere fallen weg, Angaben anderer Arten auch (die Karte hat sie gewechselt).
    static func clean(_ kind: String, _ values: [String: JSONValue]) throws -> [String: JSONValue] {
        let fields = facts[kind] ?? []
        var out: [String: JSONValue] = [:]
        for (key, value) in values {
            guard let fact = fields.first(where: { $0.key == key }) else {
                if facts.values.contains(where: { $0.contains { $0.key == key } }) { continue }
                throw bad(key, fields.map(\.key).joined(separator: ", "))
            }
            let raw = text(value).trimmingCharacters(in: .whitespacesAndNewlines)
            if raw.isEmpty { continue }
            if !fact.choices.isEmpty {
                guard fact.choices.contains(raw) else { throw bad(key, fact.choices.joined(separator: ", ")) }
                out[key] = .string(raw)
            } else if let range = fact.number {
                guard let d = Double(raw), d.isFinite, abs(d) < 1e9, range.contains(Int(d)) else { throw bad(key, "\(range.lowerBound)–\(range.upperBound)") }
                out[key] = .int(Int(d))
            } else {
                let t = CardText.trim(String(CardText.squeeze(raw).prefix(textMax)), " .,;")
                if !t.isEmpty { out[key] = .string(t) }
            }
        }
        return out
    }

    private static func bad(_ key: String, _ allowed: String) -> StudioError {
        StudioError(t("Angabe \(key): möglich sind \(allowed).", "Detail \(key): possible are \(allowed)."))
    }

    static func being(_ c: StudioCharacter) -> String {
        guard c.kind == "person" else { return "human" }
        let b = c.facts["being"]?.stringValue ?? ""
        return b.isEmpty ? "human" : b
    }

    static func human(_ c: StudioCharacter) -> Bool { being(c) == "human" }

    /// a oder an: „an 8-year-old boy“, sonst nach dem Anfangslaut
    static func article(_ words: String) -> String {
        if let n = Rx.cached(#"\d+"#).match(words)?.whole { return n.hasPrefix("8") || n == "11" || n == "18" ? "an" : "a" }
        return Rx.cached(#"(?:[aeio]|u(?!ni|se))"#).match(words) != nil ? "an" : "a"
    }

    /// Hauptwort einer Figur nach Geschlecht und Alter („man“, „girl“, „animal“); "" ohne solche Angaben
    static func noun(_ c: StudioCharacter) -> String {
        guard c.kind == "person" else { return "" }
        let f = c.facts
        if f["being"]?.stringValue == "animal" { return "animal" }
        if f["being"]?.stringValue == "creature" { return "character" }
        let gender = f["gender"]?.stringValue ?? ""
        guard let age = f["age"]?.intValue else { return gender.isEmpty ? "" : "\(gender) person" }
        let pick = gender == "male" ? 0 : gender == "female" ? 1 : 2
        if age >= 18 { return ["man", "woman", "person"][pick] }
        if age >= 13 { return ["teenage boy", "teenage girl", "teenager"][pick] }
        if age >= 4 { return ["boy", "girl", "child"][pick] }
        if age >= 1 { return ["toddler boy", "toddler girl", "toddler"][pick] }
        return ["baby boy", "baby girl", "baby"][pick]
    }

    // Nennt die Beschreibung selbst schon, wer es ist und wie alt?
    private static let whoWords = "man|woman|boy|girl|child|kid|toddler|baby|infant|teenager|teen|lady|gentleman|guy|person|grandfather|grandmother|"
        + "grandpa|grandma|father|mother|dad|mom|mum"
    private static let whoAny = Rx("\\b(?:\(whoWords)|Mann|Frau|Junge|Mädchen|Kind|Oma|Opa|Vater|Mutter|Mama|Papa)\\b")
    private static let whoPhrase = Rx("\\b(an?)\\s+((?:[\\w'’-]+,?\\s+){0,5}?)(\(whoWords))\\b")
    private static let ageSaid = Rx(#"\b\d{1,3}\s*(?:-|–)?\s*(?:years?|yrs?|y/o|Jahre?|jährige?[rsn]?)\b|\byears?[- ]old\b|\baged\s+\w+|\bmiddle-aged\b|\belderly\b|"#
        + #"\bteen(?:age[rd]?|s)?\b|\btoddler\b|\bbaby\b|\binfant\b|\bpensioner\b|\bin (?:his|her|their) (?:early |mid[- ]?|late )?"#
        + #"(?:teens|\w+ties)\b|\bJahren? alt\b|\bold(?:er)? (?:man|woman|lady|gentleman)\b|\byoung (?:man|woman|lady|adult)\b"#)

    private static func sentence(_ text: String) -> String {
        let s = CardText.squeeze(text)
        return s.isEmpty || CardText.ends(s) ? s : s + "."
    }

    /// Die Beschreibung als eigener Satz hinter den Angaben: „A 42-year-old man. Short dark hair, …“
    private static func after(_ head: String, _ desc: String) -> String {
        "\(head) \(CardText.capital(desc))".trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private static func person(_ f: [String: JSONValue], _ desc: String, _ c: StudioCharacter) -> String {
        let gender = f["gender"]?.stringValue ?? "", age = f["age"]?.intValue
        if let b = f["being"]?.stringValue, b == "animal" || b == "creature" {
            // Was für ein Tier es ist, sagt die Beschreibung oder das Bild; hier nur, was dort fehlen kann
            let words = [f["stage"]?.stringValue ?? "", gender].filter { !$0.isEmpty && !Rx.cached("\\b\($0)\\b").found(desc) }
            if words.isEmpty { return desc }
            return "\(desc) The \(noun(c)) is \(words.joined(separator: " and ")).".trimmingCharacters(in: .whitespaces)
        }
        if !c.loras.isEmpty, age != nil || !gender.isEmpty {
            // Mit LoRA steht vorn ihr Auslösewort, und nicht jede Figur ist ein Mensch: nur Eigenschaften, kein „man“
            if ageSaid.found(desc) || whoAny.found(desc) { return desc }
            let words = [gender, age.map { "\($0) years old" } ?? ""].filter { !$0.isEmpty }.joined(separator: ", ")
            return after(CardText.capital(words) + ".", desc)
        }
        var who = noun(c)
        if who.isEmpty {
            if age == nil { return desc }
            who = "person"
        }
        var phrase = who
        if let age, age > 0 {
            phrase = "\(age)-year-old \(who)"
            if age >= 65 { phrase = "elderly \(phrase)" }
        }
        let first = desc.isEmpty ? "" : CardText.sentences(desc)[0]
        if whoAny.found(first) {
            guard let age, !ageSaid.found(desc) else { return desc }  // sagt schon alles
            if let m = whoPhrase.search(first), !Rx.cached(#"\b(?:of|with|like|as)\s+$"#).found(String(first[..<m.range.lowerBound])) {
                let put = "\(age >= 65 ? "elderly " : "")\(age > 0 ? "\(age)-year-old" : "newborn")"
                let art = article(put), old = m[1] ?? "a"
                let head = old.first?.isUppercase == true ? CardText.capital(art) : art
                let rest = String(desc.dropFirst(first.distance(from: first.startIndex, to: m.range.upperBound)))
                return "\(first[..<m.range.lowerBound])\(head) \(put) \(m[2] ?? "")\(m[3] ?? "")\(rest)"
            }
            return "\(desc) Age: \(age)."
        }
        return after("\(CardText.capital(article(phrase))) \(phrase).", desc)
    }

    private static let condition = ["new": "brand-new", "clean": "well-kept", "used": "used", "worn": "worn and battered", "broken": "broken"]
    private static let vehicleCondition = condition.merging(["worn": "rusty and battered", "broken": "wrecked"]) { $1 }

    /// „A rusty and battered sand-yellow 1970s pickup truck, left-hand drive.“, davor, was die Beschreibung nicht schon sagt.
    private static func thing(_ kind: String, _ f: [String: JSONValue], _ desc: String) -> String {
        func value(_ key: String) -> String { text(f[key]) }
        func said(_ v: String) -> Bool { !v.isEmpty && Rx.cached("(?<!\\w)\(Rx.escape(v))(?!\\w)").found(desc) }
        let state = (kind == "vehicle" ? vehicleCondition : condition)[value("condition")] ?? ""
        var traits = [state, value("color"), value("material")].filter { !$0.isEmpty && !said($0) }
        let era = said(value("era")) ? "" : value("era")
        var tail: [String] = []
        let drive = value("drive")
        if !drive.isEmpty, !Rx.cached(#"\b(?:left|right)-hand drive\b"#).found(desc) {
            tail.append("\(drive)-hand drive with the steering wheel on the \(drive) side")
        }
        if !value("size").isEmpty, !said(value("size")) { tail.append("size: \(value("size"))") }
        let name = value("type")
        if !name.isEmpty, !said(name) {
            let words = [traits.joined(separator: ", "), era, name].filter { !$0.isEmpty }.joined(separator: " ")
            let head = "\(CardText.capital(article(words))) \(words)"
            return after(([head] + tail).joined(separator: ", ") + ".", desc)
        }
        if !era.isEmpty { traits.append(Rx.cached(#"\ds$"#, ignoreCase: false).found(era) ? "from the \(era)" : "from \(era)") }
        let rest = traits + tail
        if rest.isEmpty { return desc }
        let it = kind == "vehicle" ? "vehicle" : "object"
        let line = "The \(it) is \(rest.joined(separator: ", "))."
        return desc.isEmpty ? line : "\(desc) \(line)"
    }

    private static let numbers = ["two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]

    private static func group(_ f: [String: JSONValue], _ desc: String) -> String {
        let n = f["count"]?.intValue
        let who = ["men": "men", "women": "women", "mixed": "men and women", "children": "children"][f["who"]?.stringValue ?? ""] ?? ""
        let ages = f["who"]?.stringValue == "children" ? "" : f["ages"]?.stringValue ?? ""
        let role = text(f["role"])
        if n == nil, who.isEmpty, ages.isEmpty, role.isEmpty { return desc }
        let number = n.map { $0 - 2 < numbers.count ? numbers[$0 - 2] : String($0) } ?? ""
        let old = ["young": "young", "adult": "middle-aged", "old": "elderly"][ages] ?? ""
        var words = [number, old, who.isEmpty ? "people" : who].filter { !$0.isEmpty }.joined(separator: " ")
        if ages == "mixed" { words += " of different ages" }
        if !role.isEmpty { words += ", \(role)" }
        if !desc.isEmpty, Rx.cached("(?:a group of )?(?:\(number.isEmpty ? "-" : number)|\(n.map(String.init) ?? "-"))\\b").match(desc) != nil,
           who.isEmpty || Rx.cached("\\b\(who.split(separator: " ")[0])\\b").found(desc) {
            return desc  // beginnt schon mit derselben Anzahl
        }
        return after(CardText.capital(words) + ".", desc)
    }

    /// Wie die Karte aussieht: Angaben und Beschreibung als ein englischer Text; ohne Angaben genau die Beschreibung.
    static func looks(_ c: StudioCharacter) -> String {
        let desc = c.looksText.trimmingCharacters(in: .whitespacesAndNewlines), f = c.facts
        if f.isEmpty { return desc }
        switch c.kind {
        case "person": return person(f, sentence(desc), c)
        case "group": return group(f, sentence(desc))
        default: return thing(c.kind, f, sentence(desc))
        }
    }

    /// Körperbau nach Alter für umgestaltete Figuren (gezeichnet, animiert); "" ohne Alter
    static func build(_ c: StudioCharacter) -> String {
        guard c.kind == "person", let age = c.facts["age"]?.intValue, human(c) else { return "" }
        if age >= 18 {
            let grown = ["male": "man", "female": "woman"][c.facts["gender"]?.stringValue ?? ""] ?? "person"
            return "The character is clearly an adult: a grown \(grown) with adult body proportions, tall, with long legs and a "
                + "head that is small compared to the body."
        }
        if age >= 13 { return "The character is clearly a teenager: taller and slimmer than a child, not yet grown up." }
        return "The character is clearly a child of this age, with the body proportions of a child."
    }

    private static let counted = Dictionary(uniqueKeysWithValues: ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
        + "fourteen fifteen sixteen seventeen eighteen nineteen twenty").split(separator: " ").enumerated().map { (String($1), $0) })
    private static let decades = ["twenties": 20, "thirties": 30, "forties": 40, "fifties": 50, "sixties": 60, "seventies": 70, "eighties": 80,
                                  "nineties": 90]
    private static let male = Rx(#"\b(?:man|boy|gentleman|guy|father|grandfather|dad|grandpa|male|Mann|Junge|Vater|Opa)\b"#)
    private static let female = Rx(#"\b(?:woman|girl|lady|mother|grandmother|mom|mum|grandma|female|Frau|Mädchen|Mutter|Oma)\b"#)

    /// Geschlecht und Alter aus einer Beschreibung, damit „Aus dem Foto beschreiben“ die Felder gleich füllt
    static func guess(_ given: String) -> [String: JSONValue] {
        var text = given, out: [String: JSONValue] = [:]
        let people = Rx.cached("\\b(?:\(whoWords)|son|daughter|children|brother|sister|wife|husband)\\b").all(text)
        if people.count > 1 {  // „A young woman holding her five-year-old son“: Das Alter vor der zweiten Person gehört nicht zu ihr
            let head = text[..<people[0].range.upperBound], between = String(text[people[0].range.upperBound..<people[1].range.lowerBound])
            text = head + Rx.cached(#"\b(?:his|her|their|an?|the|two|three)\s+(?:[\w'’-]+\s+){0,4}$"#).sub(between, with: "")
        }
        let first = CardText.sentences(text.trimmingCharacters(in: .whitespacesAndNewlines))[0]
        let he = male.search(first), she = female.search(first)
        if he != nil || she != nil {
            let isMale = he != nil && (she == nil || he!.range.lowerBound < she!.range.lowerBound)
            out["gender"] = .string(isMale ? "male" : "female")
        }
        let number = counted.sorted { $0.value < $1.value }.map(\.key).joined(separator: "|")
        var age: Int?
        if let m = Rx.cached("\\b(\\d{1,3}|\(number))(?:\\s*(?:-|–|to|or)\\s*(\\d{1,3}|\(number)))?[\\s-]+years?\\b").search(text) {
            let v = [m[1]!, m[2] ?? m[1]!].map { Int($0) ?? counted[$0.lowercased()] ?? 0 }
            age = (v[0] + v[1]) / 2
        } else if let m = Rx.cached("\\b(early|mid|late)?[- ]?(twenties|thirties|forties|fifties|sixties|seventies|eighties|nineties)\\b").search(text) {
            age = decades[m[2]!.lowercased()]! + (["early": 2, "late": 8][(m[1] ?? "").lowercased()] ?? 5)
        } else {
            let ages = [("middle-aged", 45), ("elderly|old (?:man|woman|lady|gentleman)|grandfather|grandmother", 72), ("teen(?:age[rd]?)?", 15),
                        ("toddler", 2), ("baby|infant", 0), ("young (?:man|woman|lady|adult)", 25)]
            age = ages.first { Rx.cached("\\b(?:\($0.0))\\b").found(first) }?.1
        }
        if let age, (0...120).contains(age) { out["age"] = .int(age) }
        return out
    }

    /// Kurz für Listen: „male, 42 years old“, „animal, young, female“, „rusty, 1970s pickup truck“
    static func words(_ c: StudioCharacter) -> String {
        guard c.kind == "person" else {
            var bare = c
            bare.looksText = ""
            bare.loras = []
            return CardText.trimEnd(looks(bare), ".")
        }
        let f = c.facts, b = f["being"]?.stringValue ?? ""
        return [["animal", "creature"].contains(b) ? b : "", human(c) ? "" : f["stage"]?.stringValue ?? "", f["gender"]?.stringValue ?? "",
                human(c) ? f["age"]?.intValue.map { "\($0) years old" } ?? "" : ""].filter { !$0.isEmpty }.joined(separator: ", ")
    }
}
