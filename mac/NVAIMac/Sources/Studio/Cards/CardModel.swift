import Foundation

/// Bild einer Charakterkarte: Ansicht, Asset, Prompt und Einstellungen. Steht im Projekt genau wie unter Windows; was diese
/// Fassung nicht kennt, bleibt in `raw` erhalten.
struct CardImage: Equatable, Sendable, Identifiable {
    var raw: [String: JSONValue]

    var id: String { raw["id"]?.stringValue ?? "" }
    var role: String { raw["role"]?.stringValue ?? "main" }
    var assetID: String { raw["asset_id"]?.stringValue ?? "" }
    var prompt: String { raw["prompt"]?.stringValue ?? "" }
    var settings: [String: JSONValue] { raw["settings"]?.objectValue ?? [:] }
    var jobID: String? { raw["job_id"]?.stringValue }
    var chosen: Bool {
        get { raw["chosen"]?.boolValue ?? false }
        set { raw["chosen"] = .bool(newValue) }
    }

    init(raw: [String: JSONValue]) { self.raw = raw }

    init(role: String, assetID: String, prompt: String, settings: [String: JSONValue], jobID: String? = nil, fixedFrom: String? = nil) {
        raw = ["id": .string(Studio.newID("ci")), "role": .string(role), "asset_id": .string(assetID), "prompt": .string(prompt),
               "settings": .object(settings), "chosen": .bool(false), "job_id": jobID.map(JSONValue.string) ?? .null, "at": .double(Date().timeIntervalSince1970)]
        if let fixedFrom { raw["fixed_from"] = .string(fixedFrom) }
    }
}

/// Auftrag einer Karte, dessen Bilder noch ausstehen
struct CardJob: Equatable, Sendable {
    var raw: [String: JSONValue]

    var job: String { raw["job"]?.stringValue ?? "" }
    var role: String { raw["role"]?.stringValue ?? "main" }
    var prompt: String { raw["prompt"]?.stringValue ?? "" }
    var fixedFrom: String? { raw["fixed_from"]?.stringValue }
    var faceFix: Bool { raw["face_fix"]?.boolValue ?? false }

    init(raw: [String: JSONValue]) { self.raw = raw }

    init(job: String, role: String, prompt: String, faceFix: Bool = false, fixedFrom: String? = nil) {
        raw = ["job": .string(job), "role": .string(role), "prompt": .string(prompt)]
        if let fixedFrom { raw["fixed_from"] = .string(fixedFrom) } else { raw["face_fix"] = .bool(faceFix) }
    }
}

/// Was eine Figur zur Charakterkarte macht. Die Felder liegen in `extra`, damit eine Karte von Windows unverändert bleibt,
/// auch in dem, was der Mac nicht rechnet.
extension StudioCharacter {
    private func text(_ key: String) -> String { extra[key]?.stringValue ?? "" }

    /// person, vehicle, prop oder group
    var kind: String {
        get { CardFacts.kinds.contains(text("kind")) ? text("kind") : "person" }
        set { extra["kind"] = .string(newValue) }
    }
    var facts: [String: JSONValue] {
        get { extra["facts"]?.objectValue ?? [:] }
        set { extra["facts"] = .object(newValue) }
    }
    /// Beschreibung: Aussehen, Bauweise, Merkmale
    var looksText: String {
        get { text("description") }
        set { extra["description"] = .string(newValue) }
    }
    /// Stil aus der Liste und eigene Worte; ohne beide gilt der Look des Projekts
    var styleID: String {
        get { text("style_id") }
        set { extra["style_id"] = newValue.isEmpty ? .null : .string(newValue) }
    }
    var styleText: String {
        get { text("style") }
        set { extra["style"] = .string(newValue) }
    }
    /// Vorlagen: Fotos der Figur, Requisiten
    var refs: [String] {
        get { (extra["refs"]?.arrayValue ?? []).compactMap(\.stringValue) }
        set { extra["refs"] = .array(newValue.map(JSONValue.string)) }
    }
    var cardSettings: [String: JSONValue] {
        get { extra["settings"]?.objectValue ?? [:] }
        set { extra["settings"] = .object(newValue) }
    }
    /// Eigene Prompts je Ansicht
    var prompts: [String: String] {
        get { (extra["prompts"]?.objectValue ?? [:]).compactMapValues(\.stringValue) }
        set { extra["prompts"] = .object(newValue.mapValues(JSONValue.string)) }
    }
    var images: [CardImage] {
        get { (extra["images"]?.arrayValue ?? []).compactMap { $0.objectValue.map(CardImage.init(raw:)) } }
        set { extra["images"] = .array(newValue.map { .object($0.raw) }) }
    }
    var cardJobs: [CardJob] {
        get { (extra["jobs"]?.arrayValue ?? []).compactMap { $0.objectValue.map(CardJob.init(raw:)) } }
        set { extra["jobs"] = .array(newValue.map { .object($0.raw) }) }
    }
    var cardError: String? {
        get { extra["error"]?.stringValue }
        set { extra["error"] = newValue.map(JSONValue.string) ?? .null }
    }
    /// Herkunft einer Karte, die aus einer anderen entstand (CardVariant)
    var variant: JSONValue? {
        get { extra["variant"].flatMap { $0.isNull ? nil : $0 } }
        set { extra["variant"] = newValue ?? .null }
    }

    /// Gewähltes Bild einer Ansicht
    func chosen(_ role: String) -> CardImage? { images.first { $0.role == role && $0.chosen } }

    /// Ist mehr da als eine Figur mit LoRA und Stimme? (Figuren von vor den Charakterblättern haben nichts davon)
    var isCard: Bool { !images.isEmpty || !looksText.isEmpty || !facts.isEmpty || !refs.isEmpty || extra["kind"] != nil }

    /// Bild für seine Ansicht wählen; onlyIfNone: nur, wenn dort noch nichts gewählt ist
    mutating func choose(_ imageID: String, onlyIfNone: Bool = false) {
        var all = images
        guard let img = all.first(where: { $0.id == imageID }) else { return }
        if onlyIfNone, all.contains(where: { $0.role == img.role && $0.chosen && $0.id != imageID }) { return }
        for i in all.indices where all[i].role == img.role { all[i].chosen = all[i].id == imageID }
        images = all
    }
}
