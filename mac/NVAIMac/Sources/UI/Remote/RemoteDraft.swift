import AVFoundation
import SwiftUI

/// Was „Generieren“ gerade macht, wenn es auf der Remote-GPU rechnet
enum MakerMode: String { case image, video, restore, sound }

/// Wege eines Videos wie unter Windows: Der Weg legt fest, welche Felder, Qualitäten und Zusätze es gibt. Was nicht passt,
/// erscheint nicht und geht nicht mit in den Auftrag.
enum MakerWay: String, CaseIterable {
    case text, refs, start, ends, loop, layout, extend

    enum Start { case required, optional, none }
    struct Rules { var start: Start; var dfr = false; var sound = false; var auto = false; var multishot = false; var motion = false }

    var rules: Rules {
        switch self {
        case .text: return Rules(start: .none, dfr: true, sound: true, auto: true, multishot: true, motion: true)
        case .refs: return Rules(start: .none)
        case .start: return Rules(start: .required, dfr: true, sound: true, auto: true, multishot: true, motion: true)
        // Endbild und Schleife rechnen eine Stufe in voller Auflösung; mehrere Einstellungen passen nicht dazu
        case .ends: return Rules(start: .optional, sound: true, auto: true, motion: true)
        case .loop: return Rules(start: .required, sound: true, auto: true, motion: true)
        // Die Länge kommt vom Layout
        case .layout: return Rules(start: .optional, motion: true)
        case .extend: return Rules(start: .none, dfr: true, multishot: true, motion: true)
        }
    }

    /// Die Wege, die das Modell kann
    static func offered(_ m: FlowModel) -> [MakerWay] {
        let f = m.features, use = f["start_image"]?.stringValue ?? "", ltx = m.family == "ltx25"
        var out: [MakerWay] = []
        if (f["references"]?.intValue ?? 0) > 0, use.isEmpty { out.append(.refs) } else if use != "required" { out.append(.text) }
        if !use.isEmpty { out.append(.start) }
        if f.truthy("end_image") { out.append(.ends) }
        if !use.isEmpty, f.truthy("loop") { out.append(.loop) }
        if (ltx && f.truthy("layout")) || f.truthy("guide_video") { out.append(.layout) }
        if ltx { out.append(.extend) }
        return out
    }

    var label: String {
        switch self {
        case .text: return t("Nur Text", "Text only")
        case .refs: return t("Mit Referenzbildern", "With reference images")
        case .start: return t("Mit Startbild", "With start image")
        case .ends: return t("Start und Ende", "Start and end")
        case .loop: return t("Schleife", "Loop")
        case .layout: return t("Layout/Blocking", "Layout/Blocking")
        case .extend: return t("Verlängern", "Extend")
        }
    }

    func note(_ m: FlowModel) -> String {
        let ltx = m.family == "ltx25"
        switch self {
        case .text:
            return ltx && m.features.truthy("dfr") ? t("Reines Text-zu-Video. DFR und 48 fps stehen zur Wahl.", "Pure text to video. DFR and 48 fps are available.")
                : t("Reines Text-zu-Video.", "Pure text to video.")
        case .refs:
            return t("Die Referenzbilder geben Figur, Gesicht oder Stil vor; die Szene entsteht aus dem Text, ohne Startbild.",
                     "The reference images set the character, face or style; the scene comes from the text, without a start image.")
        case .start:
            if m.family.hasPrefix("minimax") {
                return t("Bei MiniMax erst das Startbild beschreiben, dann die Handlung mit Tempo und zuletzt die Kamera; „Prompt ausbauen“ macht das aus einer Idee. Das Format folgt dem Startbild.",
                         "With MiniMax, describe the start image first, then the action with its pace, the camera last; “Expand prompt” does this from an idea. The format follows the start image.")
            }
            if m.features.truthy("needs_sound") {
                return t("Im Prompt beschreiben, wie jemand spricht: Haltung, Gesten, Blick, Kamera. Was gesagt wird, kommt aus der Aufnahme und gehört nicht hinein; das Format folgt dem Startbild.",
                         "Describe in the prompt how someone speaks: posture, gestures, gaze, camera. What is said comes from the recording and does not belong there; the format follows the start image.")
            }
            return t("Im Prompt nur die Bewegung beschreiben, auch die im Hintergrund (Wasser, Rauch, Lichter), sonst steht er still; das Format folgt dem Startbild.",
                     "Describe only the motion in the prompt, including the background (water, smoke, lights), or it stands still; the format follows the start image.")
        case .ends:
            return ltx ? t("Das Endbild hält Kamera und Gesicht. DFR entfällt bei diesem Weg.", "The end image holds camera and face. DFR is not available on this path.")
                : t("Der Clip endet auf dem Endbild; es hält Kamera und Gesicht.", "The clip ends on the end image; it holds camera and face.")
        case .loop:
            return t("Endet wieder im Startbild. Nur mit ruhiger Kamera; Wasser und Rauch stehen dann still.", "Ends with the start image again. Only with a calm camera; water and smoke then stand still.")
                + (ltx ? t(" Ohne DFR.", " No DFR.") : "")
        case .layout:
            return ltx ? t("Kamera und Bewegung kommen aus dem Layout. DFR, Endbild und Ton vorgeben entfallen.", "Camera and motion come from the layout. DFR, end image and given sound are not available.")
                : t("Kamera und Bewegung kommen aus dem Layout-Video (im Prompt <Video 1>), Figuren und Look aus den Referenzbildern.",
                    "Camera and motion come from the layout video (<Video 1> in the prompt), the characters and the look from the reference images.")
        case .extend:
            return t("Die letzte Sekunde trägt über; Gesicht und Licht bleiben.", "The last second carries over; face and light stay.")
        }
    }
}

/// Was mit einem vorhandenen Bild geschieht
enum MakerWork: String { case rework, extend, fill }

/// Angaben unter „Generieren“ für die Remote-GPU. Texte und gewählte Bilder teilt sich das Formular mit dem für diesen Mac.
@MainActor
final class RemoteDraft: ObservableObject {
    struct Size: Hashable { var w: Int; var h: Int }
    struct Choice: Identifiable { var size: Size; var label: String; var id: Size { size } }

    /// Das Formular im Fenster, für den Prüfstand (`UITour`)
    static weak var current: RemoteDraft?

    init() { Self.current = self }

    /// Gewähltes Modell je Aufgabe, über Neustarts gemerkt
    @Published private var chosen = UserDefaults.standard.dictionary(forKey: "remote.models") as? [String: String] ?? [:] {
        didSet { UserDefaults.standard.set(chosen, forKey: "remote.models") }
    }
    /// Aufgaben, die trotz gewähltem Server auf diesem Mac rechnen sollen
    @Published var here: Set<MakerMode> = []
    /// Je Modell gemerkt: Format und LoRAs passen selten zum nächsten
    @Published var sizes: [String: Size] = [:]
    @Published var loras: [String: [String: Double]] = [:]
    @Published var steps: [String: Int] = [:]
    @Published var cfg: [String: Double] = [:]
    @Published var quality: [String: String] = [:]

    // Bild
    @Published var work = MakerWork.rework
    @Published var denoise = 0.5
    @Published var edges = [0, 0, 0, 0]
    /// Flächen zum Füllen, Anteile am Bild
    @Published var rects: [CGRect] = []
    @Published var referenceMP: Double?
    @Published var expands = true
    @Published var hires = false
    @Published var negative = ""
    @Published var frameID: String?
    @Published var frameMode = "canny"
    @Published var frameStrength: Double?

    // Video
    @Published var way = MakerWay.text
    @Published var endID: String?
    @Published var layoutID: String?
    @Published var extendID: String?
    @Published var soundID: String?
    @Published private(set) var soundSeconds: Double?
    @Published var videoRefs: [String] = []
    @Published var seconds: [String: Double] = [:]
    @Published var doubled = false
    @Published var auto = false
    @Published var fast = false
    /// Spark bei LTX-2.5 (seit 1.13.0): nur mit ComfyUI ab 0.50 auf dem Server, vorgewählt seit 1.14.0
    @Published var spark = true
    @Published var multishot = false
    @Published var speed = 1.0
    @Published var compression: Double?
    @Published var heard = ""

    /// Der gewählte Weg, soweit das Modell ihn kann
    func wayNow(_ m: FlowModel) -> MakerWay {
        let ways = MakerWay.offered(m)
        return ways.contains(way) ? way : ways.first ?? .text
    }

    /// Länge der gewählten Aufnahme: Sie bestimmt die Länge des Clips
    func measureSound() async {
        guard let id = soundID, let a = AssetSnapshot.shared.get(id) else { soundSeconds = nil; return }
        if let s = a.meta["seconds"]?.doubleValue { soundSeconds = s; return }
        let d = try? await AVURLAsset(url: AssetStore.shared.fileURL(a.filename)).load(.duration)
        if soundID == id { soundSeconds = d.map(CMTimeGetSeconds) }
    }

    // MARK: Modell

    static let general: [Choice] = [
        Choice(size: Size(w: 832, h: 1216), label: t("832 × 1216, Figuren", "832 × 1216, figures")),
        Choice(size: Size(w: 896, h: 1152), label: t("896 × 1152, Figuren, moderat", "896 × 1152, figures, moderate")),
        Choice(size: Size(w: 1024, h: 1024), label: t("1024 × 1024, Objekte, Icons", "1024 × 1024, objects, icons")),
        Choice(size: Size(w: 1216, h: 832), label: t("1216 × 832, Fahrzeuge quer", "1216 × 832, vehicles, landscape")),
        Choice(size: Size(w: 1344, h: 768), label: t("1344 × 768, breit, Panorama", "1344 × 768, wide, panorama")),
        Choice(size: Size(w: 512, h: 512), label: t("512 × 512, Icon oder Kachel", "512 × 512, icon or tile")),
    ]

    func pick(_ mode: MakerMode, _ id: String) { chosen[mode.rawValue] = id }

    static func fits(_ m: FlowModel, _ mode: MakerMode) -> Bool {
        switch mode {
        case .image: return m.kind == "image"
        case .video: return m.kind == "video"
        // Restaurieren bearbeitet das Foto als Referenz
        case .restore: return m.kind == "image" && (m.features["references"]?.intValue ?? 0) > 0 && m.features["outpaint"]?.stringValue == "reference"
        case .sound: return m.kind == "audio"
        }
    }

    static func tasks(_ mode: MakerMode) -> [String] {
        switch mode {
        case .image: return ["start_images", "image"]
        case .video: return ["video"]
        case .restore: return ["start_images"]  // Schärfen hat ein eigenes Modell, siehe `sharpener`
        case .sound: return ["music", "sfx"]
        }
    }

    func models(_ mode: MakerMode, on server: String, _ all: [FlowModel]) -> [FlowModel] {
        all.filter { $0.remote?.id == server && $0.installed && Self.fits($0, mode) }
    }

    /// Das gewählte Modell, solange es auf diesem Server liegt; sonst das für seine Karte empfohlene
    func model(_ mode: MakerMode, on server: String, _ all: [FlowModel]) -> FlowModel? {
        let list = models(mode, on: server, all)
        if let id = chosen[mode.rawValue], let m = list.first(where: { $0.id == id }) { return m }
        if let id = RemotePick.model(server, Self.tasks(mode)), let m = list.first(where: { $0.id == id }) { return m }
        return list.first
    }

    /// Was für diese Aufgabe zu laden wäre, wenn dort noch nichts Passendes liegt
    static func missing(_ mode: MakerMode, on server: RemoteServer) -> FlowModel? {
        guard let id = RemotePick.suggested(server.id, tasks(mode)) else { return nil }
        return StudioRemote.flowModel(StudioRemote.Seat(server: server.id, name: server.name, model: id, installed: false))
    }

    // MARK: Format und Länge

    func choices(_ m: FlowModel) -> [Choice] {
        let own = (m.features["sizes"]?.arrayValue ?? []).compactMap { s -> Choice? in
            guard let w = s["w"]?.intValue, let h = s["h"]?.intValue else { return nil }
            return Choice(size: Size(w: w, h: h), label: (s["label"]?.stringValue ?? "\(w) × \(h)").replacingOccurrences(of: " \u{2014} ", with: ", "))
        }
        guard m.kind == "image", !m.features.truthy("sizes_only") else { return own }
        return own + Self.general.filter { g in !own.contains { $0.size == g.size } }
    }

    private func recommended(_ m: FlowModel) -> Size? {
        guard let s = m.features["recommended"]?["size"]?.arrayValue?.compactMap(\.intValue), s.count == 2 else { return nil }
        return Size(w: s[0], h: s[1])
    }

    func size(_ m: FlowModel) -> Size {
        sizes[m.id] ?? recommended(m) ?? choices(m).first?.size ?? Size(w: 1024, h: 1024)
    }

    /// Das Format mit dem nächsten Seitenverhältnis, gleich groß wie das gewählte, wenn es das gibt
    func follow(_ m: FlowModel, width: Int, height: Int) {
        guard width > 0, height > 0 else { return }
        let aspect = log(Double(width) / Double(height)), now = size(m)
        func off(_ s: Size) -> Double { abs(log(Double(s.w) / Double(s.h)) - aspect) }
        guard off(now) > 0.06, let least = choices(m).map({ off($0.size) }).min() else { return }
        let near = choices(m).map(\.size).filter { off($0) < least + 0.02 }
        sizes[m.id] = near.min { abs($0.w * $0.h - now.w * now.h) < abs($1.w * $1.h - now.w * now.h) }
    }

    static func fps(_ m: FlowModel) -> Double { m.features["fps"]?.doubleValue ?? 24 }

    static func longest(_ m: FlowModel) -> Double {
        let f = m.features
        return f["max_seconds"]?.doubleValue ?? f["max_frames"]?.doubleValue.map { ($0 - 1) / fps(m) } ?? 201 / fps(m)
    }

    func length(_ m: FlowModel) -> Double {
        let f = m.features
        return min(Self.longest(m), seconds[m.id] ?? f["recommended"]?["seconds"]?.doubleValue ?? ((f["default_frames"]?.doubleValue ?? 81) - 1) / Self.fps(m))
    }

    /// Bilder, die das Modell für diese Länge rechnet (8n+1, 4n+1, 17k+5 oder beliebig)
    static func frames(_ m: FlowModel, seconds: Double) -> Int {
        let f = m.features, ltx = m.family.hasPrefix("ltx")
        let step = f["frame_step"]?.intValue ?? (ltx ? 8 : 4)
        let rest = f["frame_rule"]?.stringValue == "17k+5" ? 5 : step == 1 ? 0 : 1
        let least = f["min_frames"]?.intValue ?? (ltx ? 9 : 17), most = f["max_frames"]?.intValue ?? 481
        let wanted = min(seconds, longest(m)) * fps(m)
        var n = Int(((wanted - Double(rest)) / Double(step)).rounded()) * step + rest
        if rest == 1, n < Int(wanted.rounded(.down)) { n += step }
        while n > most { n -= step }
        while n < least { n += step }
        return n
    }

    // MARK: Qualität

    /// Qualität eines Videos auf diesem Weg: dfr, standard, refine oder draft
    func quality(_ m: FlowModel, _ way: MakerWay) -> String {
        let f = m.features, own = quality[m.id]
        if f.truthy("refine") { return own ?? "refine" }
        guard m.family == "ltx25" else { return "standard" }
        if !way.rules.dfr || !f.truthy("dfr") { return own == "draft" && way.rules.dfr ? "draft" : "standard" }
        return own ?? (f["recommended"]?["quality"]?.stringValue == "standard" ? "standard" : "dfr")
    }

    // MARK: Aufträge

    static func path(_ kind: String) -> String {
        switch kind {
        case "txt2video", "img2video": return "/api/generate/video"
        case "txt2audio": return "/api/generate/audio"
        case "restore": return "/api/image/restore"
        case "face_fix": return "/api/generate/face-fix"
        case "video_finalize": return "/api/video/finalize"
        case "video_edit": return "/api/generate/video-edit"
        case "text_restore": return "/api/generate/text-restore"
        case "video_upscale": return "/api/video/upscale"
        default: return "/api/generate/image"
        }
    }

    private static func number(_ seed: String) -> JSONValue? { Int(seed.trimmingCharacters(in: .whitespaces)).map(JSONValue.int) }

    private func loraList(_ m: FlowModel) -> JSONValue? {
        let list = (loras[m.id] ?? [:]).sorted { $0.key < $1.key }
        return list.isEmpty ? nil : .array(list.map { .object(["model_id": .string($0.key), "strength": .double($0.value)]) })
    }

    private func common(_ m: FlowModel, _ prompt: String, _ seed: String) -> [String: JSONValue] {
        var b: [String: JSONValue] = ["prompt": .string(prompt.trimmingCharacters(in: .whitespacesAndNewlines)), "model_id": .string(m.id)]
        let fixed = m.features["fixed"]?.arrayValue?.compactMap(\.stringValue) ?? []
        if m.features["negative_prompt"]?.boolValue != false, !negative.isEmpty { b["negative_prompt"] = .string(negative) }
        if let n = steps[m.id], !fixed.contains("steps") { b["steps"] = .int(n) }
        if let c = cfg[m.id], !fixed.contains("cfg") { b["cfg"] = .double(c) }
        if let s = Self.number(seed) { b["seed"] = s }
        if let l = loraList(m) { b["loras"] = l }
        return b
    }

    /// Was mit dem Ausgangsbild geht: überarbeiten, erweitern, füllen
    static func works(_ m: FlowModel) -> [MakerWork] {
        let f = m.features
        var out: [MakerWork] = []
        if f["img2img"]?.boolValue != false || byReference(m) { out.append(.rework) }
        if f["outpaint"]?.stringValue != nil { out.append(.extend) }
        if f.truthy("mask"), !styled(m) { out.append(.fill) }
        return out
    }

    /// FLUX 3 und andere überarbeiten ein Bild als erste Referenz, ohne Änderungsgrad
    static func byReference(_ m: FlowModel) -> Bool { m.features["img2img"]?.boolValue == false && (m.features["references"]?.intValue ?? 0) > 0 && !styled(m) }

    /// Referenzen geben nur den Stil vor (Krea 2)
    static func styled(_ m: FlowModel) -> Bool { m.features["reference_kind"]?.stringValue == "style" }

    /// Wie viele Referenzbilder jetzt mitgehen und ob das Ausgangsbild schon „the first image“ ist
    func references(_ m: FlowModel, start: String?) -> (most: Int, first: Int) {
        let most = m.features["references"]?.intValue ?? 0
        guard start != nil, let w = work(for: m) else { return (most, 0) }
        switch w {
        case .rework: return Self.styled(m) ? (0, 0) : Self.byReference(m) ? (most - 1, 1) : (most, 0)
        case .extend: return edges.contains(where: { $0 > 0 }) ? (0, 0) : (most, 0)
        case .fill: return m.features["mask"]?.stringValue == "reference" ? (most - 1, 1) : (0, 0)
        }
    }

    func work(for m: FlowModel) -> MakerWork? { Self.works(m).contains(work) ? work : Self.works(m).first }

    func extending(_ m: FlowModel, start: String?) -> Bool { start != nil && work(for: m) == .extend && edges.contains { $0 > 0 } }

    static let extendPrompt = "The same scene continues seamlessly beyond the edges, in the same style, with the same lighting and the same perspective."

    func imageBody(_ m: FlowModel, prompt: String, seed: String, count: Int, start: String?, mask: String?, refs: [String]) -> [String: JSONValue] {
        let f = m.features
        var b = common(m, prompt, seed)
        let s = size(m)
        b["width"] = .int(s.w); b["height"] = .int(s.h); b["batch_size"] = .int(count)
        if f["hires"]?.boolValue != false, hires { b["hires"] = .bool(true) }
        if f.truthy("upsampler") { b["upsample_prompt"] = .bool(expands) }
        let room = references(m, start: start)
        var refs = Array(refs.filter { room.first == 0 || $0 != start }.prefix(room.most))
        if let start, let w = work(for: m) {
            switch w {
            case .rework where Self.byReference(m):
                refs = [start] + refs
            case .rework:
                b["image_asset_id"] = .string(start); b["denoise"] = .double(denoise)
            case .extend where edges.contains(where: { $0 > 0 }):
                b["image_asset_id"] = .string(start); b["denoise"] = .double(1); b["outpaint"] = .array(edges.map { .int(max(0, min(2048, $0))) })
                if prompt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty { b["prompt"] = .string(Self.extendPrompt) }
            case .fill where mask != nil || !rects.isEmpty:  // die Maske aus den Rechtecken entsteht erst beim Abschicken
                b["image_asset_id"] = .string(start); b["denoise"] = .double(1); b["mask_asset_id"] = .string(rects.isEmpty ? mask ?? "-" : "-")
            default: break
            }
        }
        if !refs.isEmpty {
            b["reference_asset_ids"] = .array(refs.map(JSONValue.string))
            if let referenceMP { b["reference_megapixels"] = .double(referenceMP) }
        }
        if f.truthy("controlnet"), let frameID, start == nil {
            b["controlnet_image_asset_id"] = .string(frameID); b["controlnet_preprocess"] = .string(frameMode)
            if let frameStrength { b["controlnet_strength"] = .double(frameStrength) }
        }
        return b
    }

    static func knowsSpark(_ f: JSONValue) -> Bool { f["sparse_attention"]?.arrayValue?.contains(.string("spark-attn")) == true }

    func videoBody(_ m: FlowModel, prompt: String, seed: String, start: String?) -> [String: JSONValue] {
        let f = m.features, w = wayNow(m), r = w.rules, ltx = m.family == "ltx25"
        var b = common(m, prompt, seed)
        let s = size(m)
        b["width"] = .int(s.w); b["height"] = .int(s.h); b["fps"] = .int(Int(Self.fps(m)))
        let heardFor = f.truthy("audio_input") && r.sound && soundID != nil ? soundSeconds : nil
        b["frames"] = .int(Self.frames(m, seconds: heardFor ?? length(m)))
        b["recommended"] = .bool(false); b["master"] = .bool(true)
        if r.start != .none, let start { b["image_asset_id"] = .string(start) }
        if (f["references"]?.intValue ?? 0) > 0, w == .refs || w == .layout, !videoRefs.isEmpty {
            b["reference_asset_ids"] = .array(videoRefs.prefix(f["references"]?.intValue ?? 0).map(JSONValue.string))
        }
        if w == .ends, let endID { b["end_image_asset_id"] = .string(endID) }
        if w == .loop { b["loop"] = .bool(true) }
        if w == .layout, let layoutID { b["guide_asset_id"] = .string(layoutID) }
        if f.truthy("audio_input"), r.sound, let soundID { b["audio_asset_id"] = .string(soundID) }
        if f.truthy("audio_prompt"), !heard.isEmpty { b["audio_prompt"] = .string(heard) }
        if f.truthy("int8_attention") { b["int8_attention"] = .bool(f["recommended"]?["int8_attention"]?.boolValue ?? true) }
        if let sparse = f["recommended"]?["sparse_attention"]?.stringValue { b["sparse_attention"] = .string(sparse) }
        if f.truthy("step_cache"), f["recommended"]?["step_cache"]?.boolValue == true { b["step_cache"] = .bool(true) }
        let q = quality(m, w)
        if f.truthy("draft_stage"), q == "draft" {
            b["draft"] = .bool(true)
            b["quality"] = .string(f.truthy("refine") ? "refine" : r.dfr && f.truthy("dfr") ? "dfr" : "standard")
        } else if ltx || f.truthy("refine") {
            b["quality"] = .string(q)
        }
        if ltx {
            if w == .extend, let extendID { b["extend_asset_id"] = .string(extendID) }
            if doubled, q == "dfr" { b["temporal_upscale"] = .bool(true) }
            if fast { b["fast_decode"] = .bool(true) }
            b["sparse_attention"] = spark && Self.knowsSpark(f) ? .string("spark-attn") : nil  // recommended ist false: ohne Angabe dicht
            if auto, r.auto, soundID == nil { b["auto_duration"] = .bool(true) }
            if speed < 1, r.motion { b["motion_speed"] = .double(speed) }
            if let compression, b["image_asset_id"] != nil { b["img_compression"] = .int(Int(compression.rounded())) }
        }
        return b
    }

    func soundBody(_ m: FlowModel, prompt: String, seed: String, seconds: Double) -> [String: JSONValue] {
        var b: [String: JSONValue] = ["prompt": .string(prompt.trimmingCharacters(in: .whitespacesAndNewlines)), "model_id": .string(m.id), "seconds": .double(seconds)]
        if let s = Self.number(seed) { b["seed"] = s }
        return b
    }

    /// Foto restaurieren: FLUX 3 für Schäden und Farbe, SeedVR2 zum Schärfen, beides auf dem Server
    static func sharpener(on server: RemoteServer, _ all: [FlowModel]) -> FlowModel? {
        let list = all.filter { $0.remote?.id == server.id && $0.installed && $0.kind == "upscale" }
        if let id = RemotePick.model(server.id, ["photo"]), let m = list.first(where: { $0.id == id }) { return m }
        return list.first
    }

    static func sharpenerMissing(on server: RemoteServer) -> FlowModel? {
        RemotePick.suggested(server.id, ["photo"]).flatMap { StudioRemote.flowModel(StudioRemote.Seat(server: server.id, name: server.name, model: $0, installed: false)) }
    }

    /// Die Maske aus den Rechtecken als Upload ablegen
    func makeMask(_ start: String) async throws -> String {
        guard let a = AssetSnapshot.shared.get(start), let s = ImageFiles.pixelSize(AssetStore.shared.fileURL(a.filename)) else {
            throw APIError(404, t("Das Ausgangsbild ist nicht mehr da.", "The source image is gone."))
        }
        let data = try FillRects.mask(rects, width: s.width, height: s.height)
        return try await AssetStore.shared.addUpload(data: data, originalName: FillRects.maskName).id
    }

    /// Zeit eines Auftrags: eigene Läufe mit diesem Modell, sonst die Messung für die Karte des Servers
    static func estimate(_ m: FlowModel, server: RemoteServer, kind: String, body: [String: JSONValue]) async -> JobEstimate {
        let seat = StudioRemote.Seat(server: server.id, name: server.name, model: m.id, installed: true)
        let w = body["width"]?.doubleValue ?? 1024, h = body["height"]?.doubleValue ?? 1024
        func rough(_ units: Double, _ times: Double = 1) -> JobEstimate {
            var e = JobEstimate(modelID: m.id)
            if let r = StudioRemote.reference(seat, units: units) { e.seconds = r * times; e.source = "rough" }
            return e
        }
        switch kind {
        case "txt2img", "img2img":
            var e = await Estimate.one(kind: "txt2img", params: .object(body))
            if e.source != "history" { (e.seconds, e.source) = (StudioRemote.imageSeconds(seat, body), "rough") }
            return e
        case "restore":
            let passes = Double([body["repair"]?.boolValue ?? true, body["colorize"]?.boolValue ?? false].filter { $0 }.count)
            // Gearbeitet wird in 2 MP; Schärfen kommt dazu
            return rough(2 * max(passes, 0.5) * Double(max(1, body["batch_size"]?.intValue ?? 1)), 1.2)
        case "txt2audio": return rough(body["seconds"]?.doubleValue ?? 30)
        case "video_finalize": return JobEstimate(modelID: m.id)
        case "face_fix", "video_upscale":
            guard let a = body["asset_id"]?.stringValue.flatMap({ AssetSnapshot.shared.get($0) }), let x = VideoTools.place(server) else { return JobEstimate(modelID: m.id) }
            let clip = await VideoTools.clip(a)
            if kind == "face_fix", body["method"]?.stringValue != "video" { return VideoTools.estimate(VideoTools.photoSeconds(VideoTools.isVideo(a) ? clip : nil, x), m) }
            return VideoTools.estimate(kind == "face_fix" ? VideoTools.soundSeconds(clip, x) : VideoTools.upscaleSeconds(clip, x), m)
        default:
            let frames = body["frames"]?.doubleValue ?? 121, q = body["quality"]?.stringValue, draft = body["draft"]?.boolValue == true
            var p = body
            if draft { p["quality"] = .string("draft"); p["width"] = .int(Int(w / 2)); p["height"] = .int(Int(h / 2)) }
            let e = await Estimate.one(kind: "txt2video", params: .object(p))
            return e.source == "history" ? e : rough(w * h * frames / 1e6, draft ? 0.53 : q == "dfr" && m.family == "ltx25" ? 1.4 : 1)
        }
    }

    // MARK: Was noch fehlt

    func blocked(_ m: FlowModel, prompt: String, start: String?, masked: Bool = false) -> String {
        let empty = prompt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        if m.kind == "image" {
            if start != nil, work(for: m) == .extend, !edges.contains(where: { $0 > 0 }) { return t("Erst wählen, wohin erweitert wird", "First choose where to extend") }
            if start != nil, work(for: m) == .fill, rects.isEmpty, !masked { return t("Erst eine Fläche im Bild markieren", "First mark an area in the image") }
            return empty && !extending(m, start: start) ? t("Erst einen Prompt schreiben", "Write a prompt first") : ""
        }
        guard m.kind == "video" else { return empty ? t("Erst den Klang beschreiben", "Describe the sound first") : "" }
        let w = wayNow(m)
        if w.rules.start == .required, start == nil { return t("Erst ein Startbild wählen", "Choose a start image first") }
        if w == .ends, endID == nil { return t("Erst ein Endbild wählen", "Choose an end image first") }
        if w == .layout, layoutID == nil { return t("Erst ein Layout-Video wählen", "Choose a layout video first") }
        if w == .extend, extendID == nil { return t("Erst das Video wählen, das weitergeht", "First choose the video that goes on") }
        if w == .refs, videoRefs.isEmpty { return t("Erst Referenzbilder wählen", "Choose reference images first") }
        if m.features.truthy("needs_sound"), soundID == nil { return t("Erst die Aufnahme wählen, die gesprochen wird", "First choose the recording that is spoken") }
        if m.features.truthy("audio_input"), w.rules.sound, soundID != nil, let s = soundSeconds, s > 20.5 { return t("Die Aufnahme ist zu lang (höchstens 20 s)", "The recording is too long (at most 20 s)") }
        return empty && !m.features.truthy("speaking_prompt") ? t("Erst einen Prompt schreiben", "Write a prompt first") : ""
    }

    /// Gelöschtes Material abwählen
    func prune() {
        func gone(_ id: String?) -> Bool { id.map { AssetSnapshot.shared.get($0) == nil } ?? false }
        if gone(endID) { endID = nil }
        if gone(layoutID) { layoutID = nil }
        if gone(extendID) { extendID = nil }
        if gone(soundID) { soundID = nil }
        if gone(frameID) { frameID = nil }
        if soundID == nil { soundSeconds = nil }
        videoRefs.removeAll { gone($0) }
    }
}
