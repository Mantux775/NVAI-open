import Foundation

/// Szenen des Studios auf der Remote-GPU (seit 1.12.1): auf welchem Server eine Szene rechnet, was ihr Modell dort kann, und ihr
/// Auftrag. Den Auftrag selbst baut das Rechenprogramm auf dem Server aus dem Projekt, genau wie das Studio unter Windows
/// (Vorlauf, DFR, Anschluss über die letzte Sekunde, Figuren als Referenzen); hier steht nur, wohin er geht.
enum StudioRemote {
    struct Seat: Equatable, Sendable {
        var server: String
        var name: String
        var model: String
        /// Liegt das Modell dort?
        var installed: Bool
    }

    /// Art des Modells, das eine Szene braucht; nil = rechnet immer hier (Sprecher)
    private static func wants(lane: String, kind: String) -> String? {
        switch lane {
        case "video": return kind == "image" ? "image" : "video"
        case "music", "sfx": return "audio"
        default: return nil
        }
    }

    /// Vorwahl des Servers für diese Art Szene
    static func pick(_ server: String, lane: String, kind: String) -> String? {
        switch lane {
        case "video": return kind == "image" ? RemotePick.image(server) : RemotePick.video(server)
        case "music", "sfx": return RemotePick.model(server, [lane])
        default: return nil
        }
    }

    private static func installedHere(_ id: String, _ kind: String) -> Bool {
        switch kind {
        case "video": return VideoCatalog.model(id)?.installed ?? false
        case "image": return Models.find(id)?.installed ?? false
        default: return id == AudioCatalog.id && AudioCatalog.installed
        }
    }

    private static func recommended(_ server: String, _ model: String) -> Bool {
        RemoteCatalog.shared.model(server, model)?["recommended"]?.boolValue == true
    }

    /// Dasselbe Modell in einer anderen Fassung, die auf einem Server liegt, die empfohlene zuerst (wie registry.version_there): So rechnen
    /// Szenen weiter, deren Projekt die Fassung für einen anderen Rechner nennt
    private static func version(_ id: String, _ kind: String, _ ready: [RemoteServer]) -> Seat? {
        guard let list = RemoteKit.shared?.versions(of: id, kind: kind), !list.isEmpty else { return nil }
        for s in ready {
            let there = list.filter { RemoteModels.shared.installed($0, on: s.id) && RemoteCatalog.shared.model(s.id, $0.id)?["usable"]?.boolValue != false }
            if let m = there.first(where: { recommended(s.id, $0.id) }) ?? there.first { return Seat(server: s.id, name: s.name, model: m.id, installed: true) }
        }
        return nil
    }

    /// Wo eine Szene rechnet; nil = auf diesem Mac. Das Modell der Szene entscheidet; ohne Modell, oder wenn es hier gar nicht
    /// geladen ist, gilt „Wo rechnen?“. Musik und Klang rechnen hier, wenn der Server kein Tonmodell hat.
    static func seat(lane: String, kind: String, model: String?) -> Seat? {
        guard let want = wants(lane: lane, kind: kind) else { return nil }
        let ready = RemoteWhere.ready
        guard !ready.isEmpty else { return nil }
        if let id = model, !id.isEmpty {
            if !RemoteWhere.isLocal(id) {
                if let kit = RemoteKit.shared, let m = kit.model(id), m.kind == want {
                    if let s = ready.first(where: { RemoteModels.shared.installed(m, on: $0.id) }) { return Seat(server: s.id, name: s.name, model: id, installed: true) }
                    if let x = version(id, want, ready) { return x }
                    // Liegt keine dort, gehört die Fassung geladen, die zu dieser Karte passt
                    let s = ready[0], fit = recommended(s.id, id) ? m : kit.versions(of: id, kind: want).first { recommended(s.id, $0.id) } ?? m
                    return Seat(server: s.id, name: s.name, model: fit.id, installed: false)
                }
            } else if installedHere(id, want) {
                return nil
            } else if let x = version(id, want, ready) {
                return x
            }
        }
        guard let a = RemoteStore.shared.active, a.usable else { return nil }
        if let id = pick(a.id, lane: lane, kind: kind) { return Seat(server: a.id, name: a.name, model: id, installed: true) }
        // Hat der Server keins und dieser Mac eins, rechnet es hier; hat es keiner, ist das des Servers das bessere zum Laden
        guard !anyHere(want), let id = RemotePick.suggested(a.id, lane == "video" ? (kind == "image" ? ["image", "start_images"] : ["video"]) : [lane]) else { return nil }
        return Seat(server: a.id, name: a.name, model: id, installed: false)
    }

    private static func anyHere(_ kind: String) -> Bool {
        switch kind {
        case "video": return !VideoCatalog.installedModels.isEmpty
        case "image": return Models.all.contains { $0.installed }
        default: return AudioCatalog.installed
        }
    }

    static func seat(_ s: StudioScene) -> Seat? {
        // Aufbau nach Vorlage: Das Standbild rechnet das Modell, das Vorlagen nimmt
        if s.lane == "video", s.kind == "image", s.params.truthy("controlnet_image_asset_id"), let x = StructureSetup.find(chosen: s.modelID)?.seat { return x }
        return seat(lane: s.lane, kind: s.kind, model: s.modelID)
    }

    private static func localName(_ id: String) -> String? {
        Models.find(id)?.name ?? VideoCatalog.model(id)?.name ?? (id == AudioCatalog.id ? AudioCatalog.name : nil)
    }

    /// Steht im Projekt ein anderes Modell als das, mit dem die Szene rechnet: beide Namen (wie logic.versionThere)
    static func version(_ s: StudioScene) -> (named: String, id: String)? {
        guard let id = s.modelID, !id.isEmpty, let x = seat(s), x.installed, x.model != id, RemoteKit.base(x.model) == RemoteKit.base(id) else { return nil }
        return (RemoteKit.shared?.model(id)?.name ?? localName(id) ?? id, id)
    }

    /// Ein Satz an der Szene, wenn sie nicht mit dem Modell rechnet, das im Projekt steht (Projekt von einem anderen Rechner)
    static func note(_ s: StudioScene, uses model: String) -> String? {
        if let v = version(s) {
            return t("Im Projekt steht „\(v.named)“. Auf der Remote-GPU liegt das Modell in dieser Fassung, die Szene rechnet damit.",
                     "The project names “\(v.named)”. The remote GPU has the model in this version, so the scene uses it.")
        }
        guard let id = s.modelID, !id.isEmpty, id != model, let want = wants(lane: s.lane, kind: s.kind), !s.params.truthy("controlnet_image_asset_id") else { return nil }
        if RemoteWhere.isLocal(id) {
            // Die Vorwahl einer Videoszene, die dann Standbild wurde, ist kein Hinweis wert
            let same = want == "image" ? Models.find(id) != nil : want == "video" ? VideoCatalog.model(id) != nil : id == AudioCatalog.id
            guard same, let name = localName(id) else { return nil }
            return t("Im Projekt steht „\(name)“. Das ist auf diesem Mac nicht geladen, die Szene nimmt deshalb dieses Modell.",
                     "The project names “\(name)”. It is not downloaded on this Mac, so the scene uses this model.")
        }
        guard seat(s) == nil else { return nil }
        if let kind = RemoteKit.shared?.model(id)?.kind, kind != want { return nil }
        let name = RemoteKit.shared?.model(id)?.name ?? StudioRepair.foreignName(id)
        return t("Im Projekt steht „\(name)“. Das rechnet auf diesem Mac nicht, die Szene nimmt deshalb dieses Modell.",
                 "The project names “\(name)”. It does not compute on this Mac, so the scene uses this model.")
    }

    /// Wie `seat`, aber mit der Meldung, was fehlt, wenn das Modell noch nicht dort liegt
    static func place(_ s: StudioScene) throws -> RemoteWhere.Place? {
        guard let x = seat(s) else { return nil }
        if !x.installed { _ = try RemoteWhere.place(model: x.model, pick: { _ in nil }) }
        try check(s, x)
        return RemoteWhere.Place(server: x.server, model: x.model)
    }

    /// Bildmodell für „Startbild erzeugen“ auf dem gewählten Server: das, das die meisten Karten der Szene hält, sonst das beste
    static func startSeat(_ p: StudioProject, _ s: StudioScene) -> Seat? {
        guard let a = RemoteStore.shared.active, a.usable else { return nil }
        if s.params.truthy("controlnet_image_asset_id"), let x = StructureSetup.find()?.seat { return x }
        let models = CardModels.on(a)
        if let id = (s.params.truthy("same_place") ? StudioPlace.model(p, s, models) : nil)?.id
            ?? CardCast.startModel(p, s, CardModels.environment(models))?.id ?? RemotePick.image(a.id) { return Seat(server: a.id, name: a.name, model: id, installed: true) }
        guard !anyHere("image"), let id = RemotePick.suggested(a.id, ["start_images", "image"]) else { return nil }
        return Seat(server: a.id, name: a.name, model: id, installed: false)
    }

    /// Szenen, die ein Modell dieses Macs fest gewählt haben, obwohl „Wo rechnen?“ auf einem Server steht, dessen Modell die
    /// bessere Wahl wäre: Videos und Standbilder ohne Take
    static func pinnedHere(_ p: StudioProject) -> [StudioScene] {
        guard let a = RemoteStore.shared.active, a.usable else { return [] }
        return p.scenes.filter { s in
            s.lane == "video" && s.take == nil && s.jobs.isEmpty && s.waitingFor == nil && s.modelID != nil && seat(s) == nil
                && pick(a.id, lane: s.lane, kind: s.kind) != nil
        }
    }

    // MARK: Was das Modell dort kann

    static func row(_ x: Seat) -> JSONValue? { RemoteCatalog.shared.model(x.server, x.model) }
    static func features(_ x: Seat) -> JSONValue { row(x)?["features"] ?? .object([:]) }
    /// nil: rechnet hier, oder der Server hat sein Verzeichnis noch nicht gezeigt
    static func features(_ s: StudioScene) -> JSONValue? { seat(s).flatMap { row($0)?["features"] } }

    /// Nimmt das Videomodell einer Szene einen vorgegebenen Ton (Lippen folgen)?
    static func takesAudio(_ model: String?) -> Bool {
        seat(lane: "video", kind: "video", model: model).map { features($0).truthy("audio_input") } ?? false
    }

    /// Ein LoRA aus dem Katalog des Servers
    static func lora(_ id: String) -> StudioLoRAInfo? {
        guard let m = RemoteKit.shared?.model(id), m.kind == "lora", !RemoteWhere.ready.isEmpty else { return nil }
        let there = RemoteWhere.ready.first { RemoteModels.shared.installed(m, on: $0.id) }
        let trigger = RemoteWhere.ready.lazy.compactMap { RemoteCatalog.shared.model($0.id, id)?["trigger"]?.stringValue }.first ?? ""
        return StudioLoRAInfo(installed: there != nil, family: m.family, trigger: trigger)
    }

    static func loraBases(_ model: String) -> [String]? {
        guard let kit = RemoteKit.shared, let m = kit.model(model), !RemoteWhere.isLocal(model) else { return nil }
        let there = RemoteWhere.ready.first { RemoteModels.shared.installed(m, on: $0.id) } ?? RemoteWhere.ready.first
        let list = there.flatMap { RemoteCatalog.shared.model($0.id, model) }?["lora_bases"]?.arrayValue
        return (list ?? []).compactMap(\.stringValue)
    }

    /// Das Modell in der Form, die Leiste, Karten und Eigenschaften überall nehmen
    static func flowModel(_ x: Seat) -> FlowModel? {
        guard let m = RemoteKit.shared?.model(x.model), let server = try? RemoteStore.shared.get(x.server) else { return nil }
        return FlowModel(RemoteRoutes.row(m, on: server, known: row(x)))
    }

    /// Format, in dem das Modell dort rechnet: von seinen Größen die, die dem Projekt am nächsten kommt, sonst das eigene der Szene
    static func size(_ p: StudioProject, _ s: StudioScene, _ f: JSONValue) -> (width: Int, height: Int)? {
        if let w = s.params["width"]?.intValue, let h = s.params["height"]?.intValue, w > 0, h > 0 { return (w, h) }
        return size(width: p.settings.width, height: p.settings.height, f)
    }

    static func size(width: Int, height: Int, _ f: JSONValue) -> (width: Int, height: Int)? {
        let want = log(Double(max(1, width)) / Double(max(1, height)))
        let rec = f["recommended"]
        let top = (rec?["width"]?.intValue ?? 0) * (rec?["height"]?.intValue ?? 0)
        let all = (f["sizes"]?.arrayValue ?? []).compactMap { x -> (width: Int, height: Int)? in
            guard let w = x["w"]?.intValue, let h = x["h"]?.intValue, w > 0, h > 0 else { return nil }
            return (w, h)
        }
        let small = all.filter { top == 0 || $0.width * $0.height <= top + 4096 }
        func off(_ x: (width: Int, height: Int)) -> Double { abs(log(Double(x.width) / Double(x.height)) - want) }
        return (small.isEmpty ? all : small).min { a, b in
            abs(off(a) - off(b)) < 0.03 ? a.width * a.height > b.width * b.height : off(a) < off(b)
        }
    }

    /// Vorlauf in Sekunden, den der Schnitt überspringt: LTX-2.5 mit Startbild (wie `leadIn` unter Windows)
    static func leadIn(_ p: StudioProject, _ s: StudioScene, family: String) -> Double {
        guard family == "ltx25", s.params.truthy("image_asset_id"), s.chainFrom == nil, !s.params.truthy("end_image_asset_id"),
              !s.params.truthy("loop"), !s.params.truthy("guide_asset_id") else { return 0 }
        return p.settings.extra["lead_in_s"]?.doubleValue ?? 1.4
    }

    /// Mit Endbild, Schleife oder Layout-Video rechnet LTX-2.5 ohne DFR
    static func plainWay(_ s: StudioScene) -> Bool {
        ["end_image_asset_id", "loop", "guide_asset_id"].contains { s.params.truthy($0) }
    }

    /// Qualität einer Videoszene, wie das Rechenprogramm sie wählt (studio._video_quality): dfr, standard, refine oder draft
    static func quality(_ p: StudioProject, _ s: StudioScene, family: String, _ f: JSONValue) -> String {
        let own = s.params["quality"]?.stringValue
        let draft = own == "draft" || (own == nil && p.settings.videoQuality == "draft")
        if draft, f.truthy("draft_stage"), !plainWay(s) { return "draft" }
        if family == "ltx25" {
            if let own, own != "refine", own != "draft" { return own == "dfr" && plainWay(s) ? "standard" : own }
            let best = p.settings.videoQuality == "dfr" && f.truthy("dfr") && !plainWay(s) && f["recommended"]?["quality"]?.stringValue != "standard"
            return best ? "dfr" : "standard"
        }
        if f.truthy("refine") {
            if let own, own != "draft" { return own == "refine" ? "refine" : "standard" }
            return p.settings.videoQuality == "dfr" ? "refine" : "standard"
        }
        return "standard"
    }

    // MARK: Entwurf und Final

    /// Der gewählte Take einer Szene ist ein Entwurf (erste Stufe von LTX-2.5 oder MiniMax H3), dessen fertiger Clip noch fehlt
    static func draft(_ s: StudioScene) -> AssetRecord? {
        guard s.lane == "video", s.kind == "video", let take = s.take, let r = AssetSnapshot.shared.get(take),
              r.meta["draft"]?["request"]?.objectValue != nil else { return nil }
        if let done = r.meta["final_asset_id"]?.stringValue, AssetSnapshot.shared.get(done) != nil { return nil }
        return r
    }

    /// Lässt sich der Entwurf dieser Szene jetzt fertig rechnen? Sein Modell liegt auf einem angemeldeten Server.
    static func canFinish(_ s: StudioScene) -> Bool {
        guard let d = draft(s), let m = RemoteKit.shared?.model(d.modelID) else { return false }
        return RemoteWhere.ready.contains { RemoteModels.shared.installed(m, on: $0.id) }
    }

    /// Größe des fertigen Clips zu einem Entwurf
    static func finalSize(_ draft: AssetRecord) -> (width: Int, height: Int)? {
        guard let d = draft.meta["draft"], let w = d["width"]?.intValue, let h = d["height"]?.intValue else { return nil }
        return (w, h)
    }

    /// „⇧ Final“: aus dem Entwurf den fertigen Clip rechnen, dort, wo sein Modell liegt
    static func submitFinal(_ p: StudioProject, _ s: StudioScene) async throws -> JobRecord {
        guard let d = draft(s) else {
            throw StudioError(t("Der gewählte Take ist kein Entwurf.", "The chosen take is not a draft."))
        }
        guard let place = try RemoteWhere.place(model: d.modelID, pick: { _ in nil }) else {
            throw StudioError(t("Das Modell dieses Entwurfs gibt es auf keinem angemeldeten Server.", "No registered server has the model of this draft."))
        }
        return try await submit(p, s, place, final: true)
    }

    // MARK: Auftrag

    /// Was der Auftrag bräuchte und noch fehlt, gleich beim Klick statt erst vom Server
    static func check(_ s: StudioScene, _ x: Seat) throws {
        if s.prompt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty, !features(x).truthy("speaking_prompt") {
            throw StudioError(t("Die Szene hat noch keinen Prompt.", "The scene has no prompt yet."))
        }
    }

    private static func label(_ s: StudioScene, model: String?) -> [String: JSONValue] {
        var out: [String: JSONValue] = ["prompt": .string(s.prompt), "studio_scene": .string(s.id)]
        if let model { out["model_id"] = .string(model) }
        return out
    }

    /// Eine Szene dort erzeugen; `final`: ihren Entwurf fertig rechnen
    static func submit(_ p: StudioProject, _ s: StudioScene, _ place: RemoteWhere.Place, final: Bool = false) async throws -> JobRecord {
        let kind = s.lane == "video" ? (s.kind == "image" ? "txt2img" : s.params.truthy("image_asset_id") || s.chainFrom != nil ? "img2video" : "txt2video") : "txt2audio"
        var body: [String: JSONValue] = ["scene_ids": .array([.string(s.id)])]
        var label = label(s, model: place.model)
        if final {
            body["final"] = .bool(true)
            if let take = s.take { label["studio_final"] = .string(take) }
        }
        return try await RemoteJobs.submit(server: place.server, path: "/api/studio/projects/\(p.id)/generate", kind: kind, body: body, project: p.id,
                                           label: label, scenes: place.model.map { [s.id: .object(["model_id": .string($0)])] },
                                           first: final ? [s.take].compactMap { $0 } : [])
    }

    /// „Startbild erzeugen“ dort: zwei Varianten, das bessere steht danach vorn
    /// `first`: das Bild, mit dem die Szene davor endet („Gleicher Ort“); ihr Clip selbst bleibt hier
    /// `own`: Prompt, Vorlagen und Größe des Assistenten statt des Texts der Szene
    static func submitStart(_ p: StudioProject, _ s: StudioScene, _ x: Seat, first: String? = nil, own: StartImageOwn? = nil) async throws -> JobRecord {
        var label = label(s, model: x.model)
        label["studio_start_image"] = .string(s.id)
        label["batch_size"] = .int(2)
        if let own { label["prompt"] = .string(own.prompt) }
        let body = (own?.json ?? [:]).merging(["model_id": .string(x.model)]) { $1 }
        return try await RemoteJobs.submit(server: x.server, path: "/api/studio/projects/\(p.id)/scenes/\(s.id)/start-image", kind: "txt2img",
                                           body: body, project: p.id, label: label,
                                           scenes: first.flatMap { f in StudioPlace.before(p, s).map { [$0.id: .object(["last_still": .string(f)])] } },
                                           first: [first].compactMap { $0 })
    }

    // MARK: Zeit

    /// Bildpunkte bzw. Sekunden, für die eine Vergleichszeit gilt (Kennungen aus setup_assistant)
    private static let referenceUnits: [String: Double] = [
        "image_1024": 1.048576, "image_1mp": 1, "image_512": 0.262144, "video_5s_1080": 252.8, "video_5s_768": 124.9, "video_5s_720": 111.5,
        "video_5s_560": 86.7, "video_5s_480": 50.2, "video_2s_480": 19.6, "sfx_6s": 6, "music_60s": 60, "upscale_5s": 252.8,
    ]

    /// Zeit aus den mitgelieferten Messungen für die Karte dieses Servers, auf die Größe des Auftrags umgerechnet. `units` wie bei
    /// `Estimate`: Bilder in MP, Video in Mio. Bildpunkten (Breite × Höhe × Bilder), Ton in Sekunden.
    static func reference(_ x: Seat, units: Double) -> Double? {
        guard let server = try? RemoteStore.shared.get(x.server), let plan = RemoteKit.shared?.plan(for: server.card) else { return nil }
        for c in plan.tasks.flatMap(\.models) where c.id == x.model {
            if let s = c.seconds, let u = referenceUnits[c.measured] { return s * units / u }
        }
        return nil
    }

    /// Familien, bei denen Referenzen als Bild mitrechnen
    private static let referenceTokens: Set<String> = ["flux3", "flux3_gguf", "flux2_klein", "qwenimage21", "qwenimageedit", "minimax_h3_image", "hidream_o1", "boogu"]

    /// Dauer eines Bildauftrags aus der mitgelieferten Messung (wie `_image_work` in server/nvai/estimate.py). FLUX 3 hat einen festen Teil
    /// je Auftrag (Prompt ausbauen, einlesen, dekodieren) und rechnet je Bild nach der Fläche samt Referenzen; bei den übrigen hängt ein
    /// Zehntel weder an der Zahl der Bilder noch an den Schritten.
    static func imageSeconds(_ x: Seat, _ p: [String: JSONValue]) -> Double? {
        guard let server = try? RemoteStore.shared.get(x.server), let plan = RemoteKit.shared?.plan(for: server.card),
              let c = plan.tasks.flatMap(\.models).first(where: { $0.id == x.model && $0.seconds != nil }), let base = c.seconds, let mp0 = referenceUnits[c.measured] else { return nil }
        let f = features(x), family = row(x)?["family"]?.stringValue ?? RemoteKit.shared?.model(x.model)?.family ?? ""
        func text(_ key: String) -> String? { p[key]?.stringValue.flatMap { $0.isEmpty ? nil : $0 } }
        func area(_ mp: Double) -> Double { 4.1 * mp + 2.3 * mp * mp }
        let given = (p["width"]?.doubleValue ?? 0) * (p["height"]?.doubleValue ?? 0) / 1e6, mp = given > 0 ? given : mp0
        let count = Double(max(1, p["batch_size"]?.intValue ?? 1)), edges = p["outpaint"]?.arrayValue?.contains { ($0.doubleValue ?? 0) > 0 } ?? false
        // Ein Ausgangsbild geht bei Modellen mit Referenzen als erste mit
        let source = text("image_asset_id") != nil && f.truthy("references") && f["reference_kind"]?.stringValue != "style"
        let refs = Double((p["reference_asset_ids"]?.arrayValue?.count ?? 0) + (source ? 1 : 0))
        let usual = text("image_asset_id") == nil && text("mask_asset_id") == nil && !edges ? f["recommended"]?["reference_megapixels"]?.doubleValue : nil
        let seen = mp + refs * (p["reference_megapixels"]?.doubleValue ?? usual ?? 1)
        func passes(_ steps: Double?, _ cfg: Double?) -> Double { (steps ?? 0) * ((cfg ?? 1) > 1 ? 2 : 1) }
        let whole = passes(f["steps"]?.doubleValue, f["cfg"]?.doubleValue)
        let own = passes(p["steps"]?.doubleValue ?? f["steps"]?.doubleValue, p["cfg"]?.doubleValue ?? f["cfg"]?.doubleValue)
        let share = whole > 0 && own > 0 ? own / whole : 1
        if family == "flux3" { return base * (23.2 + count * area(seen) * (edges ? 2 : 1) * share) / (23.2 + area(mp0)) }
        var factor = p["hires"]?.boolValue == true ? 1.5 : 1
        if refs > 0 { factor *= referenceTokens.contains(family) ? max(1.5, (7.6 + area(seen)) / (7.6 + area(mp))) : 1.5 }
        if edges { factor *= 2 }
        if text("controlnet_image_asset_id") != nil { factor *= 1.4 }
        return base * mp / mp0 * factor * (0.1 + 0.9 * count * share)
    }

    /// „⇧ Final“: Aus dem Entwurf rechnet nur noch die zweite Stufe, fast so lange wie ein ganzer Durchlauf in DFR (gemessen
    /// 232 gegen 240 s)
    static func finalEstimate(_ s: StudioScene) -> JobEstimate? {
        guard let d = draft(s), let size = finalSize(d), let m = RemoteKit.shared?.model(d.modelID),
              let server = RemoteWhere.ready.first(where: { RemoteModels.shared.installed(m, on: $0.id) }) else { return nil }
        let x = Seat(server: server.id, name: server.name, model: m.id, installed: true)
        let frames = d.meta["frames"]?.doubleValue ?? 121
        var e = JobEstimate(modelID: m.id)
        if let r = reference(x, units: Double(size.width * size.height) * frames / 1e6) { e.seconds = r * 1.35; e.source = "rough" }
        return e
    }

    static func estimate(_ p: StudioProject, _ s: StudioScene, _ x: Seat) async -> JobEstimate {
        let f = features(x), family = row(x)?["family"]?.stringValue ?? ""
        var params: [String: JSONValue] = ["model_id": .string(x.model)]
        if s.lane != "video" {
            let secs = Studio.seconds(s.duration)
            var e = JobEstimate(modelID: x.model)
            if let r = reference(x, units: secs) { e.seconds = r; e.source = "rough" }
            return e
        }
        guard let size = size(p, s, f) else { return JobEstimate(modelID: x.model) }
        let q = s.kind == "image" ? "" : quality(p, s, family: family, f)
        // Ein Entwurf ist die erste Stufe: halbe Kantenlänge
        params["width"] = .int(q == "draft" ? size.width / 2 : size.width); params["height"] = .int(q == "draft" ? size.height / 2 : size.height)
        if s.kind == "image" {
            if let n = f["steps"]?.intValue { params["steps"] = .int(n) }
            var e = await Estimate.one(kind: "txt2img", params: .object(params))
            if e.seconds == nil, let r = imageSeconds(x, params) { e.seconds = r; e.source = "rough" }
            return e
        }
        let fps = f["fps"]?.doubleValue ?? 24
        let frames = Int(((Studio.seconds(s.duration) + leadIn(p, s, family: family)) * fps / 8).rounded(.up)) * 8 + 1
        params["frames"] = .int(frames)
        if q == "draft" { params["quality"] = .string(q) }
        if s.params.truthy("image_asset_id") || s.chainFrom != nil { params["image_asset_id"] = .string("-") }
        var e = await Estimate.one(kind: "txt2video", params: .object(params))
        if e.seconds == nil, let r = reference(x, units: Double(size.width * size.height * frames) / 1e6) {
            // DFR rechnet über die ganze Länge scharf: auf einer RTX 4080 SUPER 152 statt 108 s
            e.seconds = r * (q == "dfr" ? 1.4 : q == "draft" ? 0.53 : 1)
            e.source = "rough"
        }
        return e
    }

    static func startEstimate(_ p: StudioProject, _ x: Seat) async -> JobEstimate {
        let f = features(x)
        guard let size = size(width: p.settings.width, height: p.settings.height, f) else { return JobEstimate(modelID: x.model) }
        var params: [String: JSONValue] = ["model_id": .string(x.model), "width": .int(size.width), "height": .int(size.height), "batch_size": .int(2)]
        if let n = f["steps"]?.intValue { params["steps"] = .int(n) }
        var e = await Estimate.one(kind: "txt2img", params: .object(params))
        if e.seconds == nil, let r = imageSeconds(x, params) { e.seconds = r; e.source = "rough" }
        return e
    }
}

extension JSONValue {
    /// Gesetzt und nicht falsch, null, leer oder 0 (wie `if x` unter Windows)
    func truthy(_ key: String) -> Bool {
        switch self[key] {
        case nil, .null?: return false
        case .bool(let b)?: return b
        case .int(let i)?: return i != 0
        case .double(let d)?: return d != 0
        case .string(let s)?: return !s.isEmpty
        case .array(let a)?: return !a.isEmpty
        case .object(let o)?: return !o.isEmpty
        }
    }
}

// MARK: - Text der Szene

extension StudioRemote {
    /// Ziel von „Prompt ausbauen“ für eine Szene auf dem Server, wie unter Windows (Inspector.tsx)
    static func textTarget(_ s: StudioScene, _ x: Seat, chained: Bool) -> String {
        if s.lane == "music" { return "music_sa3" }
        if s.lane == "sfx" { return "sfx" }
        if s.kind == "image" { return "image" }
        let family = row(x)?["family"]?.stringValue ?? ""
        let image = s.params["image_asset_id"]?.stringValue.flatMap { $0.isEmpty ? nil : $0 }
        if ["minimax_h3", "minimax_h3_fast"].contains(family), image != nil || StudioFlow.wayOf(s) == .text { return "minimax" }
        // Ein fremdes Startbild oder ein Anschluss: nur die Bewegung; ein hier erzeugtes entsteht aus demselben Text wie der Clip
        let made = (s.extra[StudioStartRun.made]?.arrayValue ?? []).compactMap(\.stringValue)
        if chained || image.map({ !made.contains($0) }) ?? false { return "video_start" }
        return RemoteExpand.sounding.contains(family) ? "scene" : "scene_silent"
    }

    /// Bilder, die das Sprachmodell dafür ansieht
    static func textReferences(_ s: StudioScene, target: String) -> [String] {
        func id(_ k: String) -> String? { s.params[k]?.stringValue.flatMap { $0.isEmpty ? nil : $0 } }
        switch target {
        case "video_start", "minimax": return [id("image_asset_id"), target == "minimax" ? id("end_image_asset_id") : nil].compactMap { $0 }
        case "image": return (s.params["reference_asset_ids"]?.arrayValue ?? []).compactMap(\.stringValue)
        default: return []
        }
    }

    /// Figuren der Szene: „Ben = A young boy around seven years old“. Der Text nennt sie nur „the boy“; ohne das erfände er
    /// Kleidung, die ihren Karten widerspricht.
    static func people(_ p: StudioProject, _ s: StudioScene) -> String {
        let kinds = ["group": "a group of people", "vehicle": "a vehicle", "prop": "an object"]
        let line = (s.params["characters"]?.arrayValue ?? []).compactMap(\.stringValue).compactMap { id in p.characters.first { $0.id == id } }.map { c in
            let looks = CardFacts.looks(c), about = looks.isEmpty ? kinds[c.kind] ?? "a person" : looks
            let first = about.range(of: #"[.!?](\s|$)"#, options: .regularExpression).map { String(about[..<$0.lowerBound]) } ?? about
            let name = c.name.replacingOccurrences(of: "=", with: " ").replacingOccurrences(of: ";", with: " ").trimmingCharacters(in: .whitespaces)
            return "\(name) = \(first.replacingOccurrences(of: "=", with: ",").replacingOccurrences(of: ";", with: ",").prefix(160))"
        }.joined(separator: "; ")
        return String(line.prefix(1500))
    }
}
