import Foundation

/// Startbild nach eigenen Worten (Assistent, wie `own` in submit_start_image unter Windows). Mit `cast` ist der Prompt nur der Text
/// der Szene, ihre Karten kommen als Vorlagen und Sätze davor; ohne gelten genau die genannten Vorlagen. Den Stil des Films setzt
/// das Studio in beiden Fällen davor.
struct StartImageOwn: Codable, Equatable, Sendable {
    var prompt: String
    var references: [String] = []
    var cast = false
    /// nil = das Studio nimmt das Modell, das die Figuren der Szene hält
    var modelID: String?
    var width: Int?
    var height: Int?

    /// Körper für den Server; der Prompt ist ausgeschrieben, sein Ausbau erfände etwas dazu
    var json: [String: JSONValue] {
        var out: [String: JSONValue] = ["prompt": .string(prompt), "upsample_prompt": .bool(false)]
        if !references.isEmpty { out["reference_asset_ids"] = .array(references.map(JSONValue.string)) }
        if cast { out["cast"] = .bool(true) }
        if let width, let height { out["width"] = .int(width); out["height"] = .int(height) }
        return out
    }

    /// Server des genannten Modells; nil = kein Modell genannt, oder es rechnet auf diesem Mac
    var seat: StudioRemote.Seat? { modelID.flatMap { StudioRemote.seat(lane: "video", kind: "image", model: $0) } }
    /// Modell dieses Macs, wenn eins genannt und geladen ist
    var local: String? { modelID.flatMap { Models.find($0)?.installed == true ? $0 : nil } }
}
