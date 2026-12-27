import Foundation

/// Werkzeuge an einem fertigen Video, die eine Remote-GPU rechnet: im Video tauschen, Produktdruck wiederherstellen, Gesicht
/// nachrechnen, hochskalieren. Hier stehen die Wahl des Servers, die Angaben der Aufträge und ihre Zeiten; die Oberfläche liegt
/// unter UI/Tools.
enum VideoTools {
    // MARK: Server

    /// Der Server, der rechnet, und was dort dafür geladen ist
    struct Place {
        let server: RemoteServer
        let ltx: FlowModel?
        let flux: FlowModel?
        let upscaler: FlowModel?
        /// Union-Control und SDPose liegen dort: Der neue Clip folgt den Bewegungen des Originals
        var pose: Bool { ltx?.features.truthy("pose_control") ?? false }
    }

    enum Need { case ltx, flux, upscaler }

    private static func fits(_ m: RemoteKit.Model, _ n: Need) -> Bool {
        switch n {
        case .ltx: return m.kind == "video" && m.family == "ltx25"
        case .flux: return m.kind == "image" && m.family == "flux3"
        case .upscaler: return m.kind == "video_upscale"
        }
    }

    private static func flow(_ s: RemoteServer, _ id: String, installed: Bool) -> FlowModel? {
        StudioRemote.flowModel(StudioRemote.Seat(server: s.id, name: s.name, model: id, installed: installed))
    }

    /// Angemeldeter, eingerichteter Server, der gewählte zuerst, oder der genannte; nil = keiner
    static func place(_ named: RemoteServer? = nil) -> Place? {
        guard let s = named ?? RemoteWhere.ready.first else { return nil }
        let there = RemoteModels.shared.ready(s.id)
        func pick(_ n: Need) -> FlowModel? {
            let hits = there.filter { fits($0, n) }.compactMap { flow(s, $0.id, installed: true) }
            return hits.first(where: \.recommended) ?? hits.first
        }
        return Place(server: s, ltx: pick(.ltx), flux: pick(.flux), upscaler: pick(.upscaler))
    }

    /// Das für die Karte dieses Servers empfohlene Modell, wenn dort noch keins liegt
    static func missing(_ n: Need, on s: RemoteServer) -> FlowModel? {
        let all = (RemoteKit.shared?.models ?? []).filter { fits($0, n) }
        let tasks = n == .ltx ? ["video"] : n == .flux ? ["start_images", "image"] : []
        let id = RemotePick.suggested(s.id, tasks).flatMap { x in all.first { $0.id == x }?.id }
        guard let id else { return all.compactMap { flow(s, $0.id, installed: false) }.first(where: \.recommended) ?? all.first.flatMap { flow(s, $0.id, installed: false) } }
        return flow(s, id, installed: false)
    }

    /// FLUX.2 Klein auf diesem Mac, wenn es geladen ist
    static var localFlux: String? {
        (ModelCatalog.status(ModelCatalog.recommended).installed ? ModelCatalog.recommended : Models.expansionModel)?.id
    }

    /// Wo „Gesicht aus dem Foto“ rechnet: auf dem gewählten Server, ohne FLUX.2 Klein auf diesem Mac auf einem angemeldeten;
    /// nil = auf diesem Mac
    static func photoPlace() -> Place? {
        guard let x = place(), x.flux != nil else { return nil }
        return RemoteStore.shared.active?.id == x.server.id || localFlux == nil ? x : nil
    }

    // MARK: Das Video

    struct Clip: Equatable {
        var width = 0, height = 0, frames = 0
        var fps = 24.0
        /// Vorlauf in Sekunden, den der Schnitt überspringt
        var lead = 0.0
        var seconds: Double { fps > 0 ? Double(frames) / fps : 0 }
        /// Megapixel mal Bilder
        var units: Double { Double(width) * Double(height) * Double(max(1, frames)) / 1e6 }
    }

    private static func rate(_ v: JSONValue?) -> Double? {
        if let pair = v?.arrayValue, let a = pair.first?.doubleValue { return a / max(1, pair.dropFirst().first?.doubleValue ?? 1) }
        return v?.doubleValue
    }

    /// Größe, Bildrate und Länge aus den Angaben des Auftrags; 0, was dort nicht steht
    static func known(_ a: AssetRecord) -> Clip {
        let m = a.meta
        var c = Clip(width: m["width"]?.intValue ?? 0, height: m["height"]?.intValue ?? 0, frames: m["frames"]?.intValue ?? 0)
        if let f = rate(m["fps"]), f > 0 { c.fps = f }
        c.lead = ClipInfo.leadIn(a)
        // Clips des Servers nennen ihre Länge duration_s, die dieses Macs seconds
        if c.frames == 0, let s = m["seconds"]?.doubleValue ?? (m["remote_server"] == nil ? nil : m["duration_s"]?.doubleValue) { c.frames = Int((s * c.fps).rounded()) }
        return c
    }

    /// Dasselbe, mit einem Blick in die Datei, wenn etwas fehlt (hochgeladene Videos)
    static func clip(_ a: AssetRecord) async -> Clip {
        var c = known(a)
        if c.width > 0, c.height > 0, c.frames > 0, a.meta["fps"] != nil { return c }
        await StudioMediaProbe.prefetch([a.id])
        guard let m = StudioMediaCache.shared.get(a.id) else { return c }
        if let w = m.width, let h = m.height, w > 0, h > 0 { (c.width, c.height) = (w, h) }
        if let f = m.fps, f > 0 { c.fps = f }
        if let d = m.duration { c.frames = max(1, Int((Studio.seconds(d) * c.fps).rounded())) }
        return c
    }

    /// Wie lange daran gerechnet wurde. Bei einem Clip oder Ton vom Server steht unter duration_s seine Länge, bei Bildern die Rechenzeit
    static func computed(_ a: AssetRecord) -> Double? {
        a.meta["remote_server"] != nil && a.kind != "image" ? nil : a.meta["duration_s"]?.doubleValue
    }

    /// Womit der Server nichts anfangen könnte, lehnt die App gleich ab, statt es erst in der Schlange scheitern zu lassen
    static func refuse(_ path: String, _ body: [String: JSONValue]) async throws {
        guard ["/api/generate/video-edit", "/api/generate/text-restore", "/api/video/upscale"].contains(path) else { return }
        func known(_ key: String) -> AssetRecord? { body[key]?.stringValue.flatMap { AssetSnapshot.shared.get($0) } }
        guard let a = known("asset_id") else { throw APIError(404, t("Video nicht gefunden.", "Video not found.")) }
        guard isVideo(a) else { throw APIError(422, t("Das geht nur bei Videos.", "This only works on videos.")) }
        if path == "/api/generate/text-restore", known("reference_asset_id") == nil {
            throw APIError(422, t("Erst eine Vorlage wählen: ein scharfes Bild derselben Produktseite.", "Choose a reference first: a sharp picture of the same product side."))
        }
        guard path == "/api/generate/video-edit" else { return }
        if body["mode"]?.stringValue == "motion" {
            if known("image_asset_id") == nil { throw APIError(422, t("Erst ein Foto oder Video der Person wählen.", "Choose a photo or video of the person first.")) }
        } else if (body["instruction"]?.stringValue ?? "").trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            throw APIError(422, t("Was soll sich ändern? Eine Anweisung fehlt.", "What should change? An instruction is missing."))
        }
        if let long = tooLong(EditMode(rawValue: body["mode"]?.stringValue ?? "") ?? .restyle, await clip(a)) { throw APIError(422, long) }
    }

    /// Erzeugungsgröße auf dem Raster wie video_edit._snap: Seitenverhältnis möglichst wie das Original, Fläche mindestens so groß
    private static func snap(_ w: Int, _ h: Int, _ m: Int) -> (w: Int, h: Int) {
        let aspect = Double(w) / Double(h), area = Double(min(w * h, 1920 * 1152))
        var best: (err: Double, w: Int, h: Int)?
        for hh in stride(from: m, through: 2304, by: m) {
            let ww = max(m, Int((Double(hh) * aspect / Double(m)).rounded(.toNearestOrEven)) * m), size = Double(ww * hh)
            if size < area * 0.97 || size > max(area * 1.6, Double(m * m * 4)) { continue }
            let err = abs(log((Double(ww) / Double(hh)) / aspect)) * 4 + (size - area) / area
            if best.map({ err < $0.err }) ?? true { best = (err, ww, hh) }
        }
        return best.map { ($0.w, $0.h) } ?? (max(m, w / m * m), max(m, h / m * m))
    }

    /// Zeitlupen vom Handy haben 120 oder 240 Bilder je Sekunde, ComfyUI nimmt für ein Video höchstens 60 (nil = passt)
    static func tooFast(_ c: Clip) -> String? {
        guard c.fps > 60.5 else { return nil }
        let fps = FlowFormat.num(c.fps, 0)
        return t("Der Clip hat \(fps) Bilder je Sekunde, das Videomodell schafft höchstens 60. Leg ihn im Studio in ein Projekt mit 24 bis 60 Bildern je Sekunde, exportiere es und nimm den Export.",
                 "The clip has \(fps) frames per second, the video model takes at most 60. Put it into a Studio project with 24 to 60 frames per second, export it and use the export.")
    }

    /// Pixel mal Bilder je Lauf: 5 s in 1920 × 1088 gehen, das Raster macht daraus 2048 × 1152; länger lief auch, aber ab der Mitte baute
    /// das Modell Licht und Raum um
    private static let limit = 2048 * 1152 * 121

    /// Wie viele Bilder der Server rechnet (video_edit.plan): Vom Vorlauf eines Studio-Clips, den der Schnitt ohnehin überspringt, lässt er
    /// weg, was nicht mehr hineinpasst. Bis 1.12.3 zählte er mit, die übliche 5-s-Szene in 1080p (153 Bilder) war „zu lang“
    static func computedFrames(_ mode: EditMode, _ c: Clip) -> Int {
        let size = snap(c.width, c.height, mode == .poseEdit ? 64 : 128), most = max(9, (limit / (size.w * size.h) - 1) / 8 * 8 + 1)
        let skip = min(max(0, Int((c.lead * c.fps).rounded())), max(0, c.frames - most))
        return max(9, (c.frames - skip - 1) / 8 * 8 + 1)
    }

    /// Passt der Clip nicht in einen Lauf, steht das vor dem Klick da (nil = passt)
    static func tooLong(_ mode: EditMode, _ c: Clip) -> String? {
        guard c.width > 0, c.height > 0, c.frames > 0, c.fps > 0 else { return nil }
        let size = snap(c.width, c.height, mode == .poseEdit ? 64 : 128)
        guard size.w * size.h * computedFrames(mode, c) > limit else { return nil }
        let secs = FlowFormat.num(Double(limit) / Double(size.w * size.h) / c.fps, 1)
        return t("Der Clip ist für einen Lauf zu lang (in dieser Größe bis rund \(secs) s): erst schneiden, dann je Abschnitt tauschen.",
                 "The clip is too long for one run (up to about \(secs) s at this size): cut it first, then swap each part.")
    }

    static func isVideo(_ a: AssetRecord) -> Bool {
        a.kind == "video" || ["mp4", "mov", "m4v"].contains((a.filename as NSString).pathExtension.lowercased())
    }

    // MARK: Im Video tauschen

    enum EditMode: String, CaseIterable, Identifiable {
        case restyle, poseEdit = "pose_edit", motion
        var id: String { rawValue }

        var label: String {
            switch self {
            case .restyle: return t("Aussehen ändern", "Change the look")
            case .poseEdit: return t("Haltung ändern", "Change the pose")
            case .motion: return t("Bewegung übernehmen", "Take over the movement")
            }
        }

        var hint: String {
            switch self {
            case .restyle:
                return t("Kleidung, Objekte, Farben: FLUX 3 ändert das erste Bild, LTX-2.5 rechnet nur neu, was sich ändert, und folgt dabei Bild für Bild den Bewegungen des Originals. Raum, Kamera und ein unverändertes Gesicht bleiben die aus deinem Clip.",
                         "Clothes, objects, colors: FLUX 3 changes the first frame, LTX-2.5 recomputes only what changes and follows the movements of the original frame by frame. The room, the camera and an unchanged face stay those of your clip.")
            case .poseEdit:
                return t("Eine andere Haltung im ersten Bild (Hand heben, sich setzen), der Clip entsteht daraus neu. Die Bewegung danach ist neu, der Ton bleibt.",
                         "A different posture in the first frame (raise a hand, sit down); the clip is recomputed from it. The movement afterwards is new; the sound stays.")
            case .motion:
                return t("Die Person aus einem Foto oder Video macht die Bewegung dieses Clips nach. FLUX 3 stellt sie zuerst in die erste Pose und den Bildausschnitt des Clips.",
                         "The person from a photo or video performs the movement of this clip. FLUX 3 first places them in the first pose and framing of the clip.")
            }
        }
    }

    struct Edit: Equatable {
        var mode = EditMode.restyle
        /// was sich ändert, ein englischer Satz
        var instruction = ""
        /// Foto oder Video der Person, die die Bewegung übernimmt
        var person: String?
        var matchPose = true
        var keepAudio = true

        var text: String { instruction.trimmingCharacters(in: .whitespacesAndNewlines) }
        var needsPose: Bool { mode != .poseEdit }
        var needsFlux: Bool { mode != .motion || matchPose }
        var complete: Bool { mode == .motion ? person != nil : !text.isEmpty }

        func body(_ asset: String) -> [String: JSONValue] {
            var out: [String: JSONValue] = ["asset_id": .string(asset), "mode": .string(mode.rawValue), "instruction": .string(mode == .motion ? "" : text),
                                            "match_pose": .bool(matchPose), "keep_audio": .bool(keepAudio)]
            if mode == .motion, let person { out["image_asset_id"] = .string(person) }
            return out
        }

        /// Was auf dem Server noch fehlt, damit es losgehen kann
        func ready(_ x: Place) -> Bool { x.ltx != nil && (!needsPose || x.pose) && (!needsFlux || x.flux != nil) }
    }

    // MARK: Produktdruck

    struct Print: Equatable {
        /// scharfes Bild derselben Produktseite
        var reference: String?
        var mask: String?
        /// Suchbereiche: Bildnummer → Rechteck in Pixeln des Videos
        var boxes: [Int: [Int]] = [:]
        var replace = "label"
        var soften = 1.0

        func body(_ asset: String) -> [String: JSONValue] {
            var out: [String: JSONValue] = ["asset_id": .string(asset), "soften": .double(soften), "replace": .string(replace), "search_boxes": boxesJSON ?? .null]
            if let reference { out["reference_asset_id"] = .string(reference) }
            if let mask { out["mask_asset_id"] = .string(mask) }
            return out
        }

        var boxesJSON: JSONValue? {
            boxes.isEmpty ? nil : .object(Dictionary(uniqueKeysWithValues: boxes.map { (String($0.key), JSONValue.array($0.value.map { .int($0) })) }))
        }

        static func boxes(_ v: JSONValue?) -> [Int: [Int]] {
            var out: [Int: [Int]] = [:]
            for (k, b) in v?.objectValue ?? [:] {
                let four = (b.arrayValue ?? []).compactMap(\.doubleValue).map { Int($0.rounded()) }
                if let f = Double(k), four.count == 4 { out[Int(f)] = four }
            }
            return out
        }

        static func replace(_ v: JSONValue?) -> String { v?.stringValue.flatMap { ["print only", "whole area"].contains($0) ? $0 : nil } ?? "label" }
    }

    /// Eine Einstellung des letzten Laufs: Bilder a bis b - 1; fit = wie gut der Druck passt (1 = genau)
    struct Shot: Equatable, Identifiable {
        enum State { case kept, found, weak, miss }
        var a: Int, b: Int, found: Int
        var kept = false, box = false
        var fit: Double?
        var id: Int { a }

        /// Darunter ist ein Fund unsicher: falsche Stellen passten in den Messungen mit höchstens 0,62, richtige meist über 0,7
        static let sure = 0.6

        var state: State {
            if kept { return .kept }
            if found <= 0 { return .miss }
            return Double(found) < 0.5 * Double(b - a) || (fit ?? 1) < Self.sure ? .weak : .found
        }

        /// Mitte der Einstellung
        var middle: Int { (a + b - 1) / 2 }
        func holds(_ f: Int) -> Bool { f >= a && f < b }

        init?(_ j: JSONValue) {
            guard let a = j["a"]?.intValue, let b = j["b"]?.intValue, b > a else { return nil }
            (self.a, self.b, found) = (a, b, j["found"]?.intValue ?? 0)
            kept = j["kept"]?.boolValue ?? false
            box = j["box"]?.boolValue ?? false
            fit = j["fit"]?.doubleValue
        }
    }

    /// Stand eines wiederhergestellten Videos: Einstellungen, Video der Verfolgung, Zahl der Bilder
    struct PrintInfo: Equatable {
        var shots: [Shot]
        var track: URL?
        var restored: Int?
    }

    static func printInfo(_ a: AssetRecord?) -> PrintInfo? {
        guard let a, let r = a.meta["text_restore"], r.objectValue != nil else { return nil }
        let track = a.meta["print_track"]?.stringValue.map { AssetStore.shared.fileURL($0) }
        return PrintInfo(shots: (r["shot_list"]?.arrayValue ?? []).compactMap(Shot.init),
                         track: track.flatMap { FileManager.default.fileExists(atPath: $0.path) ? $0 : nil }, restored: r["restored"]?.intValue)
    }

    /// Ein schon wiederhergestelltes Video rechnet noch einmal vom Original aus, solange es das gibt
    static func original(_ a: AssetRecord) -> AssetRecord {
        guard a.meta["text_restore"] != nil, let id = a.meta["source_asset_id"]?.stringValue else { return a }
        return AssetSnapshot.shared.get(id) ?? a
    }

    /// Einstellungen ohne Fund, in denen noch kein Suchbereich liegt
    static func missed(_ shots: [Shot], _ boxes: [Int: [Int]]) -> [Shot] {
        shots.filter { s in s.state == .miss && !boxes.keys.contains(where: s.holds) }
    }

    // MARK: Zeiten (nach den mitgelieferten Messungen für die Karte des Servers)

    /// 1920 × 1088, 5 s
    private static let whole = 1920.0 * 1088 * 121 / 1e6

    private static func ltxSeconds(_ x: Place, _ units: Double) -> Double? {
        guard let id = (x.ltx ?? missing(.ltx, on: x.server))?.id else { return nil }
        return StudioRemote.reference(StudioRemote.Seat(server: x.server.id, name: x.server.name, model: id, installed: true), units: units)
    }

    private static func fluxSeconds(_ x: Place, _ w: Int, _ h: Int) -> Double? {
        guard let id = (x.flux ?? missing(.flux, on: x.server))?.id else { return nil }
        return StudioRemote.imageSeconds(StudioRemote.Seat(server: x.server.id, name: x.server.name, model: id, installed: true),
                                         ["width": .int(w), "height": .int(h), "reference_asset_ids": .array([.string("-")])])
    }

    /// Gemessen mit einer RTX 5060 Ti: 3 s in 1280 × 704 und 5 s in 1920 × 1088 liegen auf einer Geraden, „Haltung ändern“ ohne Posen braucht
    /// die Hälfte. Seit 1.12.4 dazu: Bereich finden und einsetzen (Aussehen), Beschreibung umschreiben, zwei Vorlagen
    /// für FLUX (Bewegung). Andere Karten im Verhältnis eines Clips von 5 s in 1920 × 1088 (dort 160 s)
    static func swapSeconds(_ e: Edit, _ c: Clip, _ x: Place) -> Double? {
        guard c.units > 0, let card = ltxSeconds(x, whole).map({ $0 / 160 }) else { return nil }
        let size = Double(c.width * c.height) / 1e6, mp = min(2, size)
        let units = size * Double(computedFrames(e.mode, c)), ltx = 79 + 1.08 * units
        switch e.mode {
        case .motion: return card * (ltx + 20 + (e.needsFlux ? 25 + 23 * mp * mp : 0))
        case .poseEdit: return card * (30 + 17 * mp + ltx * 0.5)
        case .restyle: return card * (30 + 17 * mp + ltx + 0.17 * units)
        }
    }

    /// Mit Ton: Gerechnet wird nur der Ausschnitt mit dem Gesicht, die Zeit folgt der Länge
    static func soundSeconds(_ c: Clip, _ x: Place) -> Double? { ltxSeconds(x, whole * Double(max(33, c.frames)) / 121).map { $0 * 0.956 } }

    /// Aus dem Foto: ein gemaltes Gesicht; im Video dazu das Verfolgen und Einsetzen je Bild und je nach Bewegung bis zu drei weitere Stellen
    static func photoSeconds(_ clip: Clip?, _ x: Place) -> Double? {
        let frames = clip.map { Double($0.frames > 0 ? $0.frames : 120) }
        return fluxSeconds(x, 1024, 1024).map { $0 * (frames.map { 45 + 0.7 * $0 } ?? 55) / 45 }
    }

    static func upscaleSeconds(_ c: Clip, _ x: Place) -> Double? { c.units > 0 ? ltxSeconds(x, c.units).map { $0 * 0.65 } : nil }

    static func estimate(_ seconds: Double?, _ model: FlowModel?) -> JobEstimate {
        var e = JobEstimate(modelID: model?.id)
        if let seconds { (e.seconds, e.source) = (seconds, "rough") }
        return e
    }

    // MARK: Grenzen

    /// Lässt sich das Video in einem Durchgang verdoppeln? Größe danach, sonst nil
    static func doubled(_ a: AssetRecord, _ c: Clip) -> (width: Int, height: Int)? {
        guard c.width > 0, c.height > 0, min(c.width, c.height) < 1080, a.meta["upscale"] == nil, c.width * c.height <= 1920 * 1088 else { return nil }
        if c.frames > 0, c.frames > 3840 * 2176 * 121 / (c.width * c.height * 4) { return nil }
        return (c.width * 2, c.height * 2)
    }
}
