import Foundation

/// Womit ein Clip gerechnet ist: Auflösung, Qualität, Modell und die wichtigsten Einstellungen für die Klammer neben dem Clip-Namen
/// in den Eigenschaften. Wie clip_info.py und studio/clipInfo.ts unter Windows; genannt wird nur, was bekannt ist.
struct ClipInfo {
    private(set) var quality: String?
    private(set) var model: String?
    private(set) var fullModel: String?
    private(set) var first: [Int]?
    private(set) var steps: Int?
    private(set) var steps2: Int?
    private(set) var cfg: Double?
    private(set) var seed: String?
    private(set) var loras: [(name: String, strength: Double?)] = []
    private(set) var engine: String?
    private(set) var twoPasses = false
    private(set) var final = false
    private(set) var remote: String?
    private(set) var remoteGPU: String?
    private(set) var uploaded = false
    private(set) var edits: [String] = []

    /// Nachbearbeitung: Schlüssel in meta, die sie hinterlässt → Kennung
    private static let marks = ["text_restore": "print", "face_fix": "face", "upscale": "upscale", "ripple": "ripple",
                                "greenscreen": "greenscreen", "restore": "restore", "video_edit": "swap"]
    /// Diese rechnen das Bild nicht neu: Modell, Schritte und Seed sind die der Quelle
    private static let keepsSource = ["text_restore", "face_fix", "upscale", "greenscreen", "restore"]

    init(_ asset: AssetRecord) {
        var r = asset
        for _ in 0..<6 {  // Quelle einer Nachbearbeitung, Kette begrenzt
            for (key, name) in Self.marks.sorted(by: { $0.key < $1.key }) where r.meta.truthy(key) && !edits.contains(name) { edits.append(name) }
            let link = Self.keepsSource.contains(where: r.meta.truthy) ? r.meta["source_asset_id"] : r.meta["segment_asset"]
            guard let id = link?.stringValue, let source = AssetSnapshot.shared.get(id) else { break }
            r = source
        }
        if let made = r.meta["made"]?.objectValue, !made.isEmpty {
            // Hochgeladen, mit Angaben aus einem anderen Programm
            setModel(made["model_id"]?.stringValue, made["model"]?.stringValue)
            quality = made["quality"]?.stringValue
            first = Self.size(made["first"])
            (steps, steps2) = (made["steps"]?.intValue, made["steps2"]?.intValue)
            (cfg, engine) = (made["cfg"]?.doubleValue, made["engine"]?.stringValue)
            seed = made["seed"].flatMap(Self.number)
            loras = Self.names(made["loras"])
            return
        }
        let m = r.meta, refine = m["refine"]?.objectValue ?? [:]
        setModel(r.modelID, m["model_name"]?.stringValue)
        quality = Self.quality(m, RemoteKit.shared?.model(r.modelID)?.family ?? "")
        first = Self.size(refine["draft"])
        (steps, cfg) = (m["steps"]?.intValue, m["cfg"]?.doubleValue)
        steps2 = quality == "draft" ? nil : refine["steps"]?.intValue
        seed = m["seed"].flatMap(Self.number)
        loras = Self.names(m["loras"])
        engine = m["engine"]?.stringValue
        (twoPasses, final) = (m.truthy("hires"), m.truthy("finalized_from"))
        remoteGPU = m["remote_gpu"]?.stringValue
        remote = m["remote_server"]?.stringValue ?? remoteGPU
        uploaded = r.kind == "upload"
    }

    private mutating func setModel(_ id: String?, _ fallback: String?) {
        let full = id.flatMap { RemoteKit.shared?.model($0)?.name } ?? fallback ?? ""
        guard !full.isEmpty else { return }
        (model, fullModel) = (Self.short(full), full)
    }

    /// Vorlauf eines Clips in Sekunden, den der Schnitt überspringt (clip_info.lead_in): Eine Nachbearbeitung mit gleich vielen Bildern hat
    /// den ihrer Quelle. Bis 1.12.3 lasen der Prüfhinweis und das Vergleichsfenster nur die eigene Meta: Ein Take mit
    /// wiederhergestelltem Druck begann dort 1,33 s früher als sein Original und bekam den Hinweis, er stehe am Anfang still.
    static func leadIn(_ r: AssetRecord) -> Double {
        var meta = r.meta
        for _ in 0..<4 {
            if meta.truthy("lead_in_s") || !meta.truthy("source_asset_id") { break }
            let source = AssetSnapshot.shared.get(meta.string("source_asset_id") ?? "")?.meta ?? [:]
            if meta.truthy("frames"), source.truthy("frames"), meta["frames"]?.intValue != source["frames"]?.intValue { break }
            meta = source
        }
        return max(0, meta["lead_in_s"]?.doubleValue ?? 0)
    }

    /// „LTX-2.5 (NVFP4, destilliert, mit Ton)“ → „LTX-2.5“
    static func short(_ name: String) -> String {
        var name = name.trimmingCharacters(in: .whitespaces)
        while let r = name.range(of: #"\s*(?:\([^()]*\)|—.*)\s*$"#, options: .regularExpression) {
            let cut = name[..<r.lowerBound].trimmingCharacters(in: .whitespaces)
            guard !cut.isEmpty else { break }
            name = cut
        }
        return name
    }

    /// Qualitätsstufe, soweit das Modell eine kennt; für die übrigen steht immer „standard“ dort, das sagt nichts
    private static func quality(_ m: [String: JSONValue], _ family: String) -> String? {
        let q = m["quality"]?.stringValue
        if q == "draft" || m.truthy("draft") { return "draft" }
        if family.hasPrefix("minimax_h3") {
            if q == "refine" { return m["refine"]?.objectValue?["way"]?.stringValue == "full" ? "full" : "refine" }
            return q == "standard" ? "one" : nil
        }
        return family.hasPrefix("ltx2") && (q == "standard" || q == "dfr") ? q : nil
    }

    private static func size(_ v: JSONValue?) -> [Int]? {
        let s = (v?.arrayValue ?? []).compactMap(\.intValue)
        return s.count == 2 && s.allSatisfy { $0 > 0 } ? s : nil
    }

    private static func number(_ v: JSONValue) -> String? { v.stringValue ?? v.intValue.map(String.init) }

    private static func names(_ v: JSONValue?) -> [(name: String, strength: Double?)] {
        (v?.arrayValue ?? []).compactMap(\.objectValue).compactMap { l in
            let id = l["model_id"]?.stringValue ?? ""
            let known = StudioLoRAs.name(id)
            let name = short(known == id || known.isEmpty ? (l["name"]?.stringValue ?? RemoteKit.shared?.model(id)?.name ?? id) : known)
            return name.isEmpty ? nil : (name, l["strength"]?.doubleValue)
        }
    }

    // MARK: Anzeige

    private static func pair(_ w: Int, _ h: Int) -> String { "\(w) × \(h)" }

    /// Dezimalzahl ohne überflüssige Nullen, in der Schreibweise der Sprache
    private static func plain(_ v: Double) -> String {
        var s = FlowFormat.num((v * 100).rounded() / 100, 2)
        while s.hasSuffix("0") { s.removeLast() }
        if s.hasSuffix(",") || s.hasSuffix(".") { s.removeLast() }
        return s
    }

    private var qualityText: String? {
        switch quality {
        case "draft": return t("Entwurf", "draft")
        case "standard": return t("Standard", "standard")
        case "dfr": return t("beste Qualität, DFR", "best quality, DFR")
        case "one": return t("ein Durchgang", "one pass")
        case "refine": return t("Bestes Bild", "best picture")
        case "full": return t("Bestes Bild, finalisiert", "best picture, finalized")
        default: return twoPasses ? t("zwei Durchgänge", "two passes") : nil
        }
    }

    private static func edit(_ e: String) -> String {
        switch e {
        case "print": return t("Druck wiederhergestellt", "print restored")
        case "face": return t("Gesicht nachgerechnet", "face recomputed")
        case "upscale": return t("hochskaliert", "upscaled")
        case "ripple": return "Ripple"
        case "greenscreen": return "Greenscreen"
        case "restore": return t("geschärft", "sharpened")
        case "swap": return t("im Video getauscht", "swapped in the video")
        default: return e
        }
    }

    /// Auflösung, Qualität, Modell und Haupteinstellungen, in dieser Reihenfolge
    func facts(_ media: StudioMedia?) -> [String] {
        var out: [String] = []
        if let w = media?.width, let h = media?.height, media?.kind != "audio" { out.append(Self.pair(w, h)) }
        if let q = qualityText { out.append(q) }
        if let model { out.append(model) }
        if let remote { out.append("Remote: \(remote)") }
        if let first { out.append(t("1. Durchgang \(Self.pair(first[0], first[1]))", "first pass \(Self.pair(first[0], first[1]))")) }
        if let steps, steps > 0 {
            out.append(steps2.map { t("\(steps) + \($0) Schritte", "\(steps) + \($0) steps") } ?? t("\(steps) Schritte", "\(steps) steps"))
        }
        if let cfg, cfg > 0, cfg != 1 { out.append("CFG \(Self.plain(cfg))") }
        if let fps = media?.fps, fps > 0, media?.kind == "video" { out.append("\(Self.plain(fps)) fps") }
        out += loras.map { "LoRA \($0.name)" + ($0.strength.map { " " + Self.plain($0) } ?? "") }
        if let seed { out.append("Seed \(seed)") }
        out += edits.map(Self.edit)
        if uploaded { out.append(t("hochgeladen", "uploaded")) }
        return out
    }

    /// Alles als Tooltip, dazu voller Modellname und Rechenweg
    func title(_ media: StudioMedia?) -> String {
        var lines = [facts(media).joined(separator: " · ")]
        if let fullModel { lines.append(t("Modell", "Model") + ": " + fullModel) }
        if let engine { lines.append(t("Gerechnet mit", "Rendered with") + ": " + (["comfyui": "ComfyUI", "mlx": "MLX", "coreml": "Core ML"][engine] ?? engine)) }
        if let remote {
            let card = remoteGPU.map { $0 == remote ? "" : " (\($0))" } ?? ""
            lines.append(t("Auf der Remote-GPU „\(remote)“ gerechnet\(card)", "Rendered on the remote GPU “\(remote)”\(card)"))
        }
        if final { lines.append(t("Aus einem Entwurf fertig gerechnet", "Finished from a draft")) }
        if uploaded, model == nil { lines.append(t("Hochgeladen; womit gerechnet wurde, ist nicht bekannt", "Uploaded; what it was rendered with is not known")) }
        return lines.filter { !$0.isEmpty }.joined(separator: "\n")
    }
}
