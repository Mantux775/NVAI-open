import Foundation

/// Wofür der Assistent ein Modell braucht
enum WizardRole: String, CaseIterable, Identifiable, Codable, Sendable {
    case image, video, speech, music
    var id: String { rawValue }
    var label: String {
        switch self {
        case .image: return t("Bilder", "Images")
        case .video: return t("Videos", "Videos")
        case .speech: return t("Stimme", "Voice")
        case .music: return t("Musik", "Music")
        }
    }
}

/// Ein Modell zur Wahl, dieses Macs oder eines angemeldeten Servers
struct WizardModel: Identifiable, Equatable, Sendable {
    let id: String
    let name: String
    let family: String
    /// nil = rechnet auf diesem Mac
    var server: String?
    var place = ""
    let installed: Bool
    var partial = false
    var recommended = false
    let sizeGB: Double
    var license = ""
    var commercial = true
    /// Video: Geräusche aus dem Bild
    var sound = false
    /// Video: folgt einem vorgegebenen Satz, die Lippen bewegen sich dazu
    var lips = false
    var loop = false
    /// Braucht vor dem Laden eine Freigabe bei Hugging Face
    var gated = false
    var references = 0

    var seat: StudioRemote.Seat? { server.map { StudioRemote.Seat(server: $0, name: place, model: id, installed: installed) } }

    /// Als Bildmodell der Karten, auch bevor es geladen ist
    var card: CardModel {
        if let known = CardModels.find(id) { return known }
        guard let server else { return CardModel(id: id, name: name, references: references, bases: family == "flux2_klein" ? LoRAFiles.macBases : []) }
        let row = RemoteCatalog.shared.model(server, id), f = row?["features"]
        return CardModel(id: id, name: name, server: server, place: place, references: references, label: f?["reference_label"]?.stringValue ?? "",
                         bases: (row?["lora_bases"]?.arrayValue ?? []).compactMap(\.stringValue),
                         referenceMP: f?["recommended"]?["reference_megapixels"]?.doubleValue)
    }
}

/// Was der Assistent zur Wahl stellt: je Modell eine Fassung, das beste zuerst (wie wizard.options unter Windows)
enum WizardModels {
    private static let families: [WizardRole: [String]] = [
        .image: ["flux3", "flux3_gguf", "flux2_klein", "qwenimage", "krea2", "moss_image", "zimage_turbo"],
        .video: ["ltx25", "ltx25_gguf", "minimax_h3", "minimax_h3_fast"],
        .music: ["stable_audio3"],
    ]
    /// Nur für Entwürfe
    private static let skip = ["qwen-image-2512-lightning", "flux3-klein-base"]
    /// Was diese Familien können, solange der Server sein Verzeichnis noch nicht gezeigt hat
    private static let known: [String: JSONValue] = [
        "ltx25": .object(["start_image": .string("optional"), "audio_input": .bool(true), "loop": .bool(true), "dfr": .bool(true), "draft_stage": .bool(true)]),
        "flux3": .object(["references": .int(10)]),
    ]

    /// Was der Weg vom Modell verlangt
    struct Need: Equatable, Sendable {
        /// Startbilder mit Figur oder Porträt als Vorlage
        var references = false
        /// Karten mit LoRA: Das Bildmodell, das sie nimmt, steht vorn
        var cards: [StudioCharacter] = []
    }

    static func options(_ role: WizardRole, _ need: Need) -> [WizardModel] {
        let here = local(role, need)
        guard role != .speech, let server = RemoteWhere.ready.first else { return here }
        let there = remote(server, role, need).filter { m in !here.contains { $0.id == m.id } }, active = RemoteStore.shared.active?.id == server.id
        // Musik schafft jeder Mac selbst: auf dem Server nur, wenn ihr Modell dort schon liegt
        if role == .music, active { return there.filter(\.installed) + here + there.filter { !$0.installed } }
        let list = active ? there + here : here + there
        return role == .image ? held(list, need) : list
    }

    /// Kommt eine Figur aus einer LoRA, steht das Modell vorn, das die meisten Figuren hält
    private static func held(_ list: [WizardModel], _ need: Need) -> [WizardModel] {
        guard need.cards.contains(where: { !$0.loras.isEmpty }), let first = list.first else { return list }
        let env = CardModels.environment(list.map(\.card))
        func fit(_ m: WizardModel) -> Int { CardCast.held(need.cards, m.card, env).count }
        let now = fit(first)
        guard let best = list.max(by: { fit($0) < fit($1) }), fit(best) > now else { return list }
        return [best] + list.filter { $0.id != best.id }
    }

    // MARK: Dieser Mac

    /// Was auf diesem Mac läuft (Arbeitsspeicher, macOS). Mit Figur nur Modelle, die Referenzbilder nehmen.
    private static func local(_ role: WizardRole, _ need: Need) -> [WizardModel] {
        let ram = SystemInfo.memoryGB
        switch role {
        case .image:
            let best = ModelCatalog.recommended.id
            var list = ModelCatalog.all.filter { ram >= $0.minRAMGB }.map {
                WizardModel(id: $0.id, name: $0.name, family: "flux2_klein", installed: ModelCatalog.status($0).installed, recommended: $0.id == best,
                            sizeGB: $0.downloadGB, references: 3)
            }
            if !need.references {
                list += ZImageCatalog.all.filter { ram >= $0.minRAMGB }.map {
                    WizardModel(id: $0.id, name: $0.name, family: "zimage_turbo", installed: $0.installed, sizeGB: $0.downloadGB)
                }
            }
            return first(list) { $0.recommended }
        case .video:
            let best = VideoCatalog.recommended.id
            return first(VideoCatalog.models.filter { ram >= $0.minRAMGB && (!$0.isLTX2 || LTX2Engine.osSupported) }.map {
                WizardModel(id: $0.id, name: $0.name, family: "", installed: $0.installed, recommended: $0.id == best, sizeGB: $0.downloadGB, sound: $0.hasAudio)
            }) { $0.recommended }
        case .speech:
            return [WizardModel(id: SpeechCatalog.id, name: SpeechCatalog.name, family: "qwen3_tts", installed: SpeechCatalog.installed, recommended: true,
                                sizeGB: SpeechCatalog.downloadGB)]
        case .music:
            return [WizardModel(id: AudioCatalog.id, name: AudioCatalog.name, family: "stable_audio3", installed: AudioCatalog.installed, recommended: true,
                                sizeGB: AudioCatalog.downloadGB)]
        }
    }

    private static func first(_ list: [WizardModel], _ is: (WizardModel) -> Bool) -> [WizardModel] { list.filter(`is`) + list.filter { !`is`($0) } }

    // MARK: Server

    /// Zeilen des Servers; hat er sein Verzeichnis noch nicht gezeigt, die mitgelieferten Angaben
    private static func rows(_ s: RemoteServer) -> [JSONValue] {
        let list = RemoteCatalog.shared.all(s.id)
        if !list.isEmpty { return list }
        guard let kit = RemoteKit.shared, let plan = kit.plan(for: s.card) else { return [] }
        let best = Set(plan.tasks.flatMap(\.models).filter(\.recommended).map(\.id))
        return kit.models.compactMap { m in
            guard let f = known[m.family] ?? (m.family == "stable_audio3" ? .object([:]) : nil) else { return nil }
            return .object(["id": .string(m.id), "name": .string(m.name), "kind": .string(m.kind), "family": .string(m.family), "features": f,
                            "recommended": .bool(best.contains(m.id)), "license": .string(m.license), "commercial_ok": .bool(m.commercial)])
        }
    }

    private static func fits(_ role: WizardRole, _ x: JSONValue, _ need: Need) -> Bool {
        let id = x["id"]?.stringValue ?? "", family = x["family"]?.stringValue ?? "", f = x["features"] ?? .null
        guard x["kind"]?.stringValue == (role == .music ? "audio" : role.rawValue), !skip.contains(where: id.hasPrefix) else { return false }
        if x["usable"]?.boolValue == false || f.truthy("needs_sound") { return false }  // LongCat: nur wer eine Aufnahme spricht, kein Modell für einen Film
        if role == .video { return f.truthy("start_image") }
        guard families[role]?.contains(family) == true else { return false }
        // Krea 2 nimmt Bilder nur als Stilvorlage, eine Figur hält es damit nicht
        return role != .image || !need.references || (f["references"]?.intValue ?? 0) > 0 && f["reference_kind"]?.stringValue != "style"
    }

    /// Harte Lizenzgrenze (MiniMax: ganze Länder ausgeschlossen): nur, wenn der Nutzer seine Lizenz unter „Modelle“ bestätigt hat
    private static func blocked(_ x: JSONValue) -> Bool {
        guard x.truthy("license_badge") else { return false }
        return RemoteKit.shared?.model(x["id"]?.stringValue ?? "")?.blocked ?? true
    }

    private static func remote(_ s: RemoteServer, _ role: WizardRole, _ need: Need) -> [WizardModel] {
        var groups: [(key: String, list: [JSONValue])] = []
        for x in rows(s) where fits(role, x, need) && !blocked(x) {
            let key = RemoteKit.base(x["id"]?.stringValue ?? "")
            if let i = groups.firstIndex(where: { $0.key == key }) { groups[i].list.append(x) } else { groups.append((key, [x])) }
        }
        func there(_ x: JSONValue) -> Bool { RemoteKit.shared?.model(x["id"]?.stringValue ?? "").map { RemoteModels.shared.installed($0, on: s.id) } ?? false }
        func best(_ x: JSONValue) -> Bool { x["recommended"]?.boolValue == true }
        // Je Modell eine Fassung: die empfohlene, wenn sie dort liegt, sonst eine, die dort liegt, sonst die empfohlene
        let picked = groups.compactMap { g in g.list.first { best($0) && there($0) } ?? g.list.first(where: there) ?? g.list.first(where: best) ?? g.list.first }
        let order = families[role] ?? []
        func rank(_ x: JSONValue) -> (Int, Int) {
            (role == .image && !best(x) ? 1 : 0, order.firstIndex(of: x["family"]?.stringValue ?? "") ?? order.count)
        }
        return picked.enumerated().sorted { a, b in
            let l = rank(a.element), r = rank(b.element)
            return (l.0, l.1, a.offset) < (r.0, r.1, b.offset)
        }.map { _, x in
            let id = x["id"]?.stringValue ?? "", family = x["family"]?.stringValue ?? "", f = x["features"] ?? .null, m = RemoteKit.shared?.model(id)
            let ok = there(x)
            return WizardModel(id: id, name: x["name"]?.stringValue ?? id, family: family, server: s.id, place: s.name, installed: ok,
                               partial: x["partially_installed"]?.boolValue ?? false, recommended: best(x), sizeGB: x["size_gb"]?.doubleValue ?? m?.sizeGB ?? 0,
                               license: x["license"]?.stringValue ?? "", commercial: x["commercial_ok"]?.boolValue ?? true,
                               sound: RemoteExpand.sounding.contains(family), lips: f.truthy("audio_input"), loop: f.truthy("loop"),
                               gated: !ok && (m?.gated ?? []).contains { x["gated_access"]?[$0]?.stringValue != "granted" },
                               references: f["reference_kind"]?.stringValue == "style" ? 0 : f["references"]?.intValue ?? 0)
        }
    }

    /// Videomodelle, die auf dem Server liegen und erst mit bestätigter Lizenz zur Wahl stehen
    static func waiting() -> (names: [String], server: String)? {
        guard let s = RemoteWhere.ready.first else { return nil }
        let names = rows(s).filter { x in
            fits(.video, x, Need()) && blocked(x) && RemoteKit.shared?.model(x["id"]?.stringValue ?? "").map { RemoteModels.shared.installed($0, on: s.id) } ?? false
        }.compactMap { $0["name"]?.stringValue }
        return names.isEmpty ? nil : (names, s.name)
    }

    /// Längen je Szene, die sich mit dem Videomodell lohnen
    static func lengths(_ video: WizardModel?, short: Bool = false) -> [Double] {
        guard let x = video?.seat else { return [3, 4] }
        let most = StudioRemote.features(x)["max_seconds"]?.doubleValue ?? 20
        return (short ? [3, 4, 5] : [4, 5, 6]).filter { $0 <= most }
    }
}

/// Ein Weg, die Videos zu rechnen: gleich fertig, erst Entwürfe, oder schneller
struct WizardWay: Identifiable, Equatable, Sendable {
    struct Size: Equatable, Sendable { var width: Int; var height: Int }
    let id: String
    /// Einstellung des Projekts (video_quality)
    let quality: String
    /// So rechnen die Szenen: dfr, standard, refine; leer bei Modellen dieses Macs
    let clip: String
    /// Größe des fertigen Clips
    let size: Size
    var seconds: Double?
    var source = "unknown"
    var draft: Size?
    /// Entwürfe später fertig rechnen
    var finals: Double?
    /// Der ganze Film auf diesem Weg
    var total: Double?

    var label: String {
        switch id {
        case "draft": return t("Schnelle Entwürfe, danach finalisieren", "Fast drafts, then finalize")
        case "fast": return t("Schneller, einfachere Qualität", "Faster, simpler quality")
        default: return t("Gleich fertig, beste Qualität", "Finished right away, best quality")
        }
    }
}

struct WizardStepTime: Identifiable, Equatable, Sendable {
    /// character, start_images, voice, music, export, videos, finals
    let id: String
    var seconds: Double?
    var source = "unknown"
    var runs = 0
}

struct WizardPlanRequest: Equatable, Sendable {
    struct Clip: Hashable, Sendable { var seconds: Double; var start: Bool }
    var width = 1920
    var height = 1080
    /// Vorlauf des Projekts, in das eingefügt wird
    var lead: Double?
    var quality = "best"
    /// Figuren, deren Entwürfe noch kommen, und ob eine davon eine Vorlage hat
    var drafts = 0
    var template = false
    var starts = 0
    var clips: [Clip] = []
    var lines: [String] = []
    var music = false
    var looped = false
    var need = WizardModels.Need()
    var choice: [WizardRole: String] = [:]
}

struct WizardPlan: Equatable, Sendable {
    var options: [WizardRole: [WizardModel]] = [:]
    var models: [WizardRole: WizardModel] = [:]
    var ways: [WizardWay] = []
    var way: WizardWay?
    /// Größe der Startbilder
    var width = 1024
    var height = 576
    var steps: [WizardStepTime] = []
    /// Das Bildmodell hält alle Figuren zugleich
    var held = true
    var total: Double? { steps.isEmpty || steps.contains { $0.seconds == nil } ? nil : steps.reduce(0) { $0 + ($1.seconds ?? 0) } }
    var unmeasured: Bool { steps.contains { $0.seconds == nil } }

    func best(_ role: WizardRole) -> String? { options[role]?.first?.id }
}

/// Modelle, Bildgröße und geschätzte Rechenzeit für ein Vorhaben des Assistenten (wie wizard.plan unter Windows). Ein schlafender
/// Server wird dafür nicht geweckt: Verzeichnis und Messungen liegen hier.
enum WizardPlanner {
    static func plan(_ r: WizardPlanRequest) async -> WizardPlan {
        var out = models(r)
        let video = out.models[.video], image = out.models[.image]
        var p = StudioProject(id: "wizard", name: "", settings: StudioSettings(width: r.width, height: r.height, fps: [24, 1]))
        if let lead = r.lead { p.settings.extra["lead_in_s"] = .double(lead) }

        if let video, !r.clips.isEmpty {
            out.ways = await ways(video, r, p)
            out.way = out.ways.first { $0.id == r.quality } ?? out.ways.first
        }
        if let image {
            // In der Größe des fertigen Clips nur, wenn beide auf dem Server rechnen; dieser Mac malt kleiner
            let own = StudioGenerator.startImageSize(p)
            let there = image.server != nil && video?.server != nil ? out.way?.size : nil
            out.width = there?.width ?? own.width
            out.height = there?.height ?? own.height
        }

        if r.drafts > 0, let image {
            let size = draftSize(image)
            out.steps.append(await images("character", image, jobs: 2 * r.drafts, width: size.width, height: size.height, references: r.template))
        }
        if r.starts > 0, let image {
            out.steps.append(await images("start_images", image, jobs: r.starts, width: out.width, height: out.height, references: r.need.references))
        }
        if !r.lines.isEmpty { out.steps.append(await voice(r.lines)) }
        let film = r.clips.reduce(0) { $0 + $1.seconds }
        if r.music, let m = out.models[.music] { out.steps.append(await music(m, film, p)) }
        if film > 0 {
            let e = await Estimate.one(kind: "studio_export", params: .object(["frames": .int(Int(film * 24)), "width": .int(r.width), "height": .int(r.height)]))
            out.steps.append(WizardStepTime(id: "export", seconds: e.seconds, source: e.source))
        }
        let others = out.steps.reduce(0) { $0 + ($1.seconds ?? 0) }
        for i in out.ways.indices {
            let w = out.ways[i]
            if let s = w.seconds, w.draft == nil || w.finals != nil { out.ways[i].total = others + s + (w.finals ?? 0) }
        }
        out.way = out.way.flatMap { w in out.ways.first { $0.id == w.id } }
        if let w = out.way {
            out.steps.append(WizardStepTime(id: "videos", seconds: w.seconds, source: w.source))
            if w.draft != nil { out.steps.append(WizardStepTime(id: "finals", seconds: w.finals, source: "rough")) }
        }
        return out
    }

    /// Nur die Modelle, ohne Zeiten (gleich beim Öffnen da)
    static func models(_ r: WizardPlanRequest) -> WizardPlan {
        var out = WizardPlan()
        for role in WizardRole.allCases {
            let list = WizardModels.options(role, r.need)
            out.options[role] = list
            out.models[role] = list.first { $0.id == r.choice[role] } ?? list.first
        }
        if r.need.cards.contains(where: { !$0.loras.isEmpty }), let m = out.models[.image]?.card {
            out.held = CardCast.held(r.need.cards, m, CardModels.environment([m])).count == r.need.cards.count
        }
        return out
    }

    /// Größe eines Entwurfs: wie das Hauptbild einer Karte
    static func draftSize(_ m: WizardModel) -> (width: Int, height: Int) {
        guard let role = CardPrompts.role("person", "main") else { return (896, 1152) }
        return CardJobs.size(role, on: m.server)
    }

    // MARK: Zeiten

    /// Aufträge mit je zwei Bildern
    private static func images(_ id: String, _ m: WizardModel, jobs: Int, width: Int, height: Int, references: Bool) async -> WizardStepTime {
        var p: [String: JSONValue] = ["model_id": .string(m.id), "width": .int(width), "height": .int(height), "batch_size": .int(2)]
        if references { p["reference_asset_ids"] = .array([.string("-")]) }
        if let x = m.seat, let n = StudioRemote.features(x)["steps"]?.intValue { p["steps"] = .int(n) }
        let e = await Estimate.one(kind: "txt2img", params: .object(p))
        let n = Double(jobs)
        if let s = e.seconds { return WizardStepTime(id: id, seconds: s * n, source: e.source, runs: e.runs) }
        if let x = m.seat, let s = StudioRemote.imageSeconds(x, p) { return WizardStepTime(id: id, seconds: s * n, source: "rough") }
        if let e = HardwareCatalog.estimate(m.id) {
            return WizardStepTime(id: id, seconds: e.seconds * Double(width * height) / 262_144 * 2 * n * (references ? 1.8 : 1), source: "rough")
        }
        return WizardStepTime(id: id)
    }

    private static func voice(_ lines: [String]) async -> WizardStepTime {
        var total = 0.0, load = 0.0, source = "history", runs = Int.max
        for line in lines {
            let e = await Estimate.one(kind: "tts", params: .object(["text": .string(line)]))
            guard let s = e.seconds else { return WizardStepTime(id: "voice") }
            total += s
            load = max(load, e.load ?? 0)
            runs = min(runs, e.runs)
            if e.source != "history" { source = e.source }
        }
        return WizardStepTime(id: "voice", seconds: total + load, source: source, runs: runs)
    }

    private static func music(_ m: WizardModel, _ film: Double, _ p: StudioProject) async -> WizardStepTime {
        if let x = m.seat {
            var s = StudioScene(id: "w", lane: "music", start: 0, duration: Studio.ticks(film + 0.5))
            s.modelID = m.id
            let e = await StudioRemote.estimate(p, s, x)
            return WizardStepTime(id: "music", seconds: e.seconds, source: e.source)
        }
        let e = await Estimate.one(kind: "txt2audio", params: .object(["seconds": .double(film + 0.5)]))
        return WizardStepTime(id: "music", seconds: e.total, source: e.source, runs: e.runs)
    }

    /// Eine Szene, wie der Assistent sie anlegt
    private static func scene(_ m: WizardModel, _ c: WizardPlanRequest.Clip, looped: Bool) -> StudioScene {
        var s = StudioScene(id: "w", lane: "video", start: 0, duration: Studio.ticks(c.seconds))
        s.kind = "video"
        s.modelID = m.id
        if c.start { s.params["image_asset_id"] = .string("-") } else { s.chainFrom = "-" }
        if looped, m.loop { s.params["loop"] = .bool(true) }
        return s
    }

    /// Die Wege, die sich mit diesem Modell wirklich unterscheiden; „best“ immer
    private static func ways(_ m: WizardModel, _ r: WizardPlanRequest, _ p: StudioProject) async -> [WizardWay] {
        guard let x = m.seat else { return [await here(m, r, p)] }
        let f = StudioRemote.features(x), family = m.family
        func way(_ id: String, _ quality: String) async -> WizardWay? {
            var q = p
            q.settings.videoQuality = quality
            guard let first = r.clips.first, let size = StudioRemote.size(q, scene(m, first, looped: r.looped), f) else { return nil }
            var known: [WizardPlanRequest.Clip: (now: JobEstimate, later: Double?)] = [:]
            for c in Set(r.clips) {
                let s = scene(m, c, looped: r.looped)
                let e = await StudioRemote.estimate(q, s, x)
                var later: Double?
                if id == "draft" {
                    let fps = f["fps"]?.doubleValue ?? 24
                    let frames = (((c.seconds + StudioRemote.leadIn(q, s, family: family)) * fps / 8).rounded(.up)) * 8 + 1
                    later = StudioRemote.reference(x, units: Double(size.width * size.height) * frames / 1e6).map { $0 * 1.35 }
                }
                known[c] = (e, later)
            }
            let all = r.clips.compactMap { known[$0] }, secs = all.compactMap(\.now.seconds)
            var out = WizardWay(id: id, quality: quality, clip: StudioRemote.quality(q, scene(m, first, looped: r.looped), family: family, f), size: .init(width: size.width, height: size.height))
            if secs.count == all.count {
                out.seconds = secs.reduce(0, +)
                out.source = all.contains { $0.now.source == "rough" } ? "rough" : all.contains { $0.now.source == "estimate" } ? "estimate" : "history"
            }
            if id == "draft" {
                out.draft = .init(width: size.width / 2, height: size.height / 2)
                let later = all.compactMap(\.later)
                if later.count == all.count { out.finals = later.reduce(0, +) }
            }
            return out
        }
        guard let best = await way("best", "dfr") else { return [WizardWay(id: "best", quality: "dfr", clip: "", size: .init(width: r.width, height: r.height))] }
        var out = [best]
        // Nur ein echter Entwurf (die erste Stufe desselben Clips) lohnt sich
        if let d = await way("draft", "draft"), d.clip == "draft" { out.append(d) }
        if let q = await way("fast", "standard"), q.clip != best.clip || q.size != best.size { out.append(q) }
        return out
    }

    /// Modell dieses Macs: ein Weg, die Größe folgt aus der Länge
    private static func here(_ m: WizardModel, _ r: WizardPlanRequest, _ p: StudioProject) async -> WizardWay {
        var secs: Double? = 0, source = "history", size = WizardWay.Size(width: 768, height: 512), known: [WizardPlanRequest.Clip: JobEstimate] = [:]
        for c in r.clips {
            let frames = StudioGenerator.videoFrames(scene(m, c, looped: false))
            if let s = StudioGenerator.videoSize(p, frames: frames) { size = .init(width: s.width, height: s.height) }
            var e = known[c] ?? .unknown
            if known[c] == nil {
                e = await Estimate.one(kind: "txt2video", params: .object(["model_id": .string(m.id), "width": .int(size.width), "height": .int(size.height),
                                                                           "frames": .int(frames), "image_asset_id": .string("-")]))
                if e.seconds == nil, let ref = HardwareCatalog.estimate(m.id) {
                    e.seconds = ref.seconds / (ref.task == "video_5s_512" ? 5 : 4) * c.seconds
                    e.source = "rough"
                }
                known[c] = e
            }
            secs = e.seconds.flatMap { s in secs.map { $0 + s } }
            if e.source != "history" { source = e.source }
        }
        return WizardWay(id: "best", quality: "dfr", clip: "", size: size, seconds: secs, source: secs == nil ? "unknown" : source)
    }
}
