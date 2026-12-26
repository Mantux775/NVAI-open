import Foundation

/// Stimmvorschläge des Assistenten (wie VOICES in frontend/src/studio/WizardCast.tsx)
enum WizardPreset: String, CaseIterable, Identifiable, Codable, Sendable {
    case warmFemale = "warm_female", calmMale = "calm_male", oldRough = "old_rough", youngBright = "young_bright"
    var id: String { rawValue }

    var label: String {
        switch self {
        case .warmFemale: return t("Warme Frauenstimme", "Warm female voice")
        case .calmMale: return t("Ruhige Männerstimme", "Calm male voice")
        case .oldRough: return t("Alt und rau", "Old and rough")
        case .youngBright: return t("Jung und fröhlich", "Young and cheerful")
        }
    }

    var prompt: String {
        switch self {
        case .warmFemale: return "A warm, clear female voice, about thirty-five, calm and friendly."
        case .calmMale: return "A calm, deep male voice, about forty-five, warm and steady."
        case .oldRough: return "An old man with a rough, gravelly, deep voice, speaking slowly and wearily."
        case .youngBright: return "A bright, cheerful young voice, lively and friendly."
        }
    }

    /// Vorschlag für die n-te Figur (ab 0)
    static func nth(_ n: Int) -> WizardPreset { [.warmFemale, .calmMale, .youngBright, .oldRough][max(0, n) % 4] }

    /// Stimme, die zu Geschlecht und Alter passt; nil, solange beides offen ist
    static func fitting(_ facts: [String: JSONValue]) -> WizardPreset? {
        let stage = facts["stage"]?.stringValue
        let age = facts["age"]?.doubleValue ?? (stage == "young" ? 10 : stage == "old" ? 70 : nil)
        if let age, age < 16 { return .youngBright }
        switch facts["gender"]?.stringValue {
        case "male": return (age ?? 0) >= 65 ? .oldRough : .calmMale
        case "female": return .warmFemale
        default: return nil
        }
    }
}

/// Eine Karte aus einem Projekt, so viel der Assistent von ihr braucht
struct WizardCardRef: Codable, Equatable, Sendable {
    var project: String
    var projectName: String
    var id: String
    var name: String
    var kind: String
    var about: String
    /// Geschlecht, Alter, Wesen (bei gemerkten Eingaben aus älteren Fassungen leer)
    var facts: [String: JSONValue]?
    /// Bild, das für sie steht
    var picture: String?
    var loras: [StudioCharacterLoRA] = []
    /// Hat sie eine Stimme? `voiceAsset`: die Aufnahme dazu, wenn es eine gibt
    var voice: Bool
    var voiceAsset: String?
    var said: String
    var accent: String

    init(_ c: CardSource.LibraryCard) {
        project = c.project
        projectName = c.projectName
        id = c.card.id
        name = c.card.name
        kind = c.card.kind
        about = c.card.looksText
        facts = c.card.facts
        picture = c.picture?.id
        loras = c.card.loras
        voice = !c.card.voice.isEmpty || c.card.voiceFrom != nil || c.card.voiceAssetID != nil
        voiceAsset = c.voice?.id
        said = c.said
        accent = c.card.accent
    }

    /// dieselbe Kennung wie `LibraryCard.id`
    var key: String { "\(project).\(id)" }
}

/// Gesprochene Probe; von einer beschriebenen Stimme klingt jede anders, die gewählte gibt sie für alle Sätze vor
struct WizardSample: Codable, Equatable, Identifiable, Sendable {
    var id: String
    var text: String
}

struct WizardVoicePick: Codable, Equatable, Sendable {
    /// record = eine eigene Stimme (im Rekorder gesprochen), recording = vorhandene Datei
    enum Kind: String, Codable, Sendable { case preset, describe, record, recording, card }

    var kind = Kind.preset
    var preset = WizardPreset.warmFemale
    /// selbst angeklickt: Geschlecht und Alter der Figur ändern sie nicht mehr
    var picked = false
    /// eigene Beschreibung
    var text = ""
    /// Aufnahme und was darin gesagt wird
    var asset: String?
    var said = ""
    var accent = "keep"
    var card: WizardCardRef?
    var samples: [WizardSample] = []
    var chosen: String?

    init(_ preset: WizardPreset = .warmFemale, card: WizardCardRef? = nil) {
        self.preset = preset
        self.card = card
        if card != nil { kind = .card }
    }

    /// Kommt sie aus einer echten Aufnahme?
    var recorded: Bool {
        switch kind {
        case .record, .recording: return asset != nil
        case .card: return card?.voiceAsset != nil
        case .preset, .describe: return false
        }
    }

    var sample: WizardSample? { samples.first { $0.id == chosen } }
    /// Trifft jeder Satz dieselbe Stimme? Eine nur beschriebene klingt je Satz anders, dann gibt der erste sie vor
    var fixed: Bool { recorded || (kind != .card && sample != nil) }

    /// Eine andere Stimme: Die Proben der vorigen gelten nicht mehr
    mutating func change(_ edit: (inout WizardVoicePick) -> Void) {
        samples = []
        chosen = nil
        edit(&self)
    }
}

/// Eine Figur des Videos
struct WizardFigure: Codable, Equatable, Identifiable, Sendable {
    enum Source: String, Codable, Sendable { case new, card, lora }
    struct LoRA: Codable, Equatable, Sendable {
        var id: String
        var about: String
    }

    var id = "f" + UUID().uuidString
    var from = Source.new
    var name = ""
    /// Aussehen in eigenen Worten (bei LoRA und Karte aus Training bzw. Karte)
    var look = ""
    /// Geschlecht, Alter, Wesen
    var facts: [String: JSONValue] = [:]
    /// Foto oder Skizze als Vorlage
    var ref: String?
    var drafts: [String] = []
    /// Bild, nach dem alle Startbilder entstehen: ein Entwurf oder die Vorlage selbst
    var chosen: String?
    /// laufende Aufträge der Entwürfe
    var jobs: [String] = []
    var card: WizardCardRef?
    var lora: LoRA?
    var voice = WizardVoicePick()

    init(nth: Int = 0) { voice = WizardVoicePick(.nth(nth)) }

    init(card c: WizardCardRef, nth: Int) {
        self.init(nth: nth)
        from = .card
        name = c.name
        look = c.about
        card = c
        facts = c.facts ?? [:]
        if c.voice { voice = WizardVoicePick(card: c) } else if let fit = WizardPreset.fitting(facts) { voice.preset = fit }
    }

    init(lora id: String, name: String, about: String, nth: Int) {
        self.init(nth: nth)
        from = .lora
        self.name = name
        look = about
        lora = LoRA(id: id, about: about)
    }

    /// Noch nichts eingegeben: zählt nicht als Figur
    var blank: Bool {
        from == .new && called.isEmpty && look.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && facts.isEmpty && ref == nil && drafts.isEmpty
            && jobs.isEmpty && chosen == nil
    }
    var ready: Bool { from != .new || chosen != nil }
    var kind: String { card?.kind ?? "person" }
    /// Fahrzeuge und Requisiten sprechen nicht
    var canSpeak: Bool { kind == "person" || kind == "group" }
    var called: String { name.trimmingCharacters(in: .whitespacesAndNewlines) }
    var title: String { called.isEmpty ? t("Neue Figur", "New character") : called }
    /// Ihr Bild; eine Karte bringt ihres mit
    var picture: String? { chosen ?? card?.picture }

    /// Geänderte Angabe; ihre vorgeschlagene Stimme zieht mit, eine selbst gewählte oder gehörte bleibt
    mutating func set(fact key: String, _ value: JSONValue) {
        facts[key] = value.isNull ? nil : value
        if voice.kind == .preset, voice.samples.isEmpty, !voice.picked, let next = WizardPreset.fitting(facts) { voice.preset = next }
    }

    /// Als Karte, die es noch nicht gibt: für den Prompt ihrer Entwürfe (Text schon auf Englisch) und die Frage, welches Bildmodell sie hält
    func asCard(_ text: String? = nil) -> StudioCharacter {
        var c = StudioCharacter(id: id)
        c.name = called
        c.kind = kind
        c.looksText = text ?? look
        c.facts = (try? CardFacts.clean(kind, facts)) ?? [:]
        switch from {
        case .new: c.images = [CardImage(raw: ["id": .string("draft"), "role": .string("main"), "asset_id": .string(chosen ?? "-"), "chosen": .bool(true)])]
        case .card:
            c.loras = card?.loras ?? []
            if let picture = card?.picture { c.images = [CardImage(raw: ["id": .string("draft"), "role": .string("main"), "asset_id": .string(picture), "chosen": .bool(true)])] }
        case .lora:
            c.loras = (lora.flatMap { try? CardSource.lora($0.id) }?["loras"]?.arrayValue ?? []).compactMap { x in
                x["model_id"]?.stringValue.map { StudioCharacterLoRA(modelID: $0, strength: x["strength"]?.doubleValue ?? 0.8) }
            }
        }
        return c
    }

    /// Angaben und Beschreibung in einer Zeile, für Vorschlag und Drehbuch: „Lena: female, about 8, a girl with red braids“
    var line: String {
        let words: String
        if let being = facts["being"]?.stringValue, !being.isEmpty, being != "human" {
            words = [facts["stage"]?.stringValue, facts["gender"]?.stringValue].compactMap { $0 }.joined(separator: " ")
        } else {
            words = [facts["gender"]?.stringValue, facts["age"]?.intValue.map { "\($0) years old" }].compactMap { $0 }.joined(separator: ", ")
        }
        let own = look.split(whereSeparator: \.isWhitespace).joined(separator: " ")
        return [called, [words, own].filter { !$0.isEmpty }.joined(separator: ", ")].filter { !$0.isEmpty }.joined(separator: ": ")
    }
}

/// Wer etwas sagt, in der Reihenfolge des Films, mit Stimme und Sätzen
struct WizardSpeaker: Identifiable {
    /// Kennung der Figur oder `narrator`
    let id: String
    let name: String
    let voice: WizardVoicePick
    var lines: [String]
    let figure: WizardFigure?

    static let narrator = "narrator"
    static let other = "other"
    static var narratorName: String { t("Sprecher", "Narrator") }
    /// Karte des Sprechers aus dem Off, wie der Assistent sie anlegt (in jeder Sprache der Oberfläche erkannt)
    static func isNarrator(_ name: String) -> Bool { ["Sprecher", "Narrator", narratorName].contains(name.trimmingCharacters(in: .whitespaces)) }
}

enum WizardNames {
    /// Nennt der Text sie beim Namen („Lena“, „Lenas“, „Lena's“)?
    static func mentions(_ text: String, _ name: String) -> Bool {
        let n = name.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !n.isEmpty else { return false }
        return Rx.cached("(?i)(?<![\\p{L}\\p{N}])\(NSRegularExpression.escapedPattern(for: n))(?:['’]?s)?(?![\\p{L}\\p{N}])").found(text)
    }

    /// Ist mit dem Sprecher aus dem Drehbuch („Lena“, „the girl Lena (whispering)“) sie gemeint? „Lena's mother“ nicht
    static func isSpeaker(_ said: String, _ name: String) -> Bool {
        let n = name.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        var s = said.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        if s.hasPrefix("the ") { s = String(s.dropFirst(4)).trimmingCharacters(in: .whitespaces) }
        guard !n.isEmpty else { return false }
        return s == n || Rx.cached("(?:^|\\s)\(NSRegularExpression.escapedPattern(for: n))(?=$|[\\s(,:])").found(s)
    }
}
