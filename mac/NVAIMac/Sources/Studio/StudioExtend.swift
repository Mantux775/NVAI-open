import CoreGraphics
import Foundation

/// Bild einer Szene erweitern: Das Bild sitzt im Format des Projekts, drumherum malt ein Bildmodell die Szene weiter. Bei einer
/// Videoszene wird das Ergebnis das Startbild (scene.start_run), bei einem Standbild ein neuer, gewählter Take; der alte bleibt.
enum StudioExtend {
    /// Unter 2 % der Seite füllt das Bild den Rahmen schon
    static let least = 0.02
    static let prompt = "The same scene continues seamlessly beyond the edges, in the same style, with the same lighting and the same perspective."

    struct Model: Sendable, Equatable {
        let id: String, name: String
        var server: String?
        /// malt über ein Referenzbild weiter (FLUX 3) statt über eine Maske: Die Kante am alten Rand bleibt dann nicht zu sehen
        var seamless = false
        var pixels = 1024.0 * 1024
        var maxSide = 2048
        var upsampler = false
    }

    struct Plan: Sendable, Equatable {
        let asset: String, model: Model
        let width: Int, height: Int
        /// Größe, auf die das Bild vorher kommt
        let fit: [Int]
        /// Rand [links, oben, rechts, unten]
        let edges: [Int]

        var json: JSONValue {
            .object(["asset_id": .string(asset), "model_id": .string(model.id), "model_name": .string(model.name), "seamless": .bool(model.seamless),
                     "width": .int(width), "height": .int(height), "outpaint_fit": .array(fit.map(JSONValue.int)), "outpaint": .array(edges.map(JSONValue.int))])
        }
    }

    struct Wish: Sendable, Equatable {
        var asset: String?
        var scale = 1.0, x = 0.5, y = 0.5
        var prompt = ""

        init(asset: String? = nil, scale: Double = 1, x: Double = 0.5, y: Double = 0.5, prompt: String = "") {
            (self.asset, self.scale, self.x, self.y, self.prompt) = (asset, scale, x, y, prompt)
        }

        init(_ b: [String: JSONValue]) {
            asset = b["asset_id"]?.stringValue
            scale = b["scale"]?.doubleValue.flatMap { $0 > 0 ? $0 : nil } ?? 1
            x = b["x"]?.doubleValue ?? 0.5
            y = b["y"]?.doubleValue ?? 0.5
            prompt = b["prompt"]?.stringValue ?? ""
        }
    }

    /// Wo gerade gerechnet wird, ein Modell, das es kann: zuerst eines, das über Referenzbilder weitermalt, dann eines mit Maske
    static func model() throws -> Model {
        if let a = RemoteStore.shared.active, a.usable {
            for way in ["reference", "mask"] {
                for m in CardModels.on(a) {
                    guard let f = RemoteCatalog.shared.model(a.id, m.id)?["features"], f["outpaint"]?.stringValue == way else { continue }
                    let rec = f["recommended"], w = rec?["width"]?.doubleValue ?? 0, h = rec?["height"]?.doubleValue ?? 0
                    return Model(id: m.id, name: m.name, server: a.id, seamless: way == "reference", pixels: w * h > 0 ? w * h : 1024 * 1024,
                                 maxSide: f["max_side"]?.intValue ?? 2048, upsampler: f.truthy("upsampler"))
                }
            }
        }
        // Auf diesem Mac füllt FLUX.2 Klein den Rand; die Startbilder sind hier 1024 lang
        if let m = Models.all.first(where: { $0.installed && $0.features["outpaint"] as? String != nil }) {
            return Model(id: m.id, name: m.name, seamless: true, maxSide: 1024)
        }
        throw StudioError(t("Zum Erweitern fehlt ein Bildmodell, das es kann: FLUX.2 Klein unter „Modelle“ laden, auf einer Remote-GPU FLUX 3 Klein.",
                            "Extending needs an image model that can do it: download FLUX.2 Klein under \"Models\", or FLUX 3 Klein on a remote GPU."))
    }

    static func size(_ width: Int, _ height: Int, _ m: Model) -> (width: Int, height: Int) {
        let w = Double(max(1, width)), h = Double(max(1, height)), k = min((m.pixels / (w * h)).squareRoot(), Double(m.maxSide) / max(w, h))
        return (max(256, Int(w * k + 1e-6) / 16 * 16), max(256, Int(h * k + 1e-6) / 16 * 16))
    }

    static func source(_ s: StudioScene, _ wish: Wish) -> String? {
        wish.asset ?? (s.kind == "image" ? s.take : s.params["image_asset_id"]?.stringValue)
    }

    /// Wie das Bild im Rahmen sitzt und was drumherum dazukommt
    static func plan(_ p: StudioProject, _ s: StudioScene, _ wish: Wish, model: Model? = nil, size of: (width: Int, height: Int)? = nil) throws -> Plan {
        guard s.lane == "video" else { throw StudioError(t("Erweitern gibt es nur für Bild- und Videoszenen.", "Only picture and video scenes can be extended.")) }
        guard let id = source(s, wish), let dims = of ?? pixels(id), dims.width > 0, dims.height > 0 else {
            throw StudioError(t("Die Szene hat noch kein Bild, das sich erweitern lässt.", "The scene has no picture yet that could be extended."))
        }
        let m = try model ?? Self.model(), (w, h) = size(p.settings.width, p.settings.height, m)
        func round(_ v: Double) -> Int { Int(v.rounded(.toNearestOrEven)) }
        let k = min(Double(w) / Double(dims.width), Double(h) / Double(dims.height)) * min(1, max(0.3, wish.scale))
        var fw = min(w, round(Double(dims.width) * k)), fh = min(h, round(Double(dims.height) * k))
        let full = (w: Double(w - fw) < least * Double(w), h: Double(h - fh) < least * Double(h))
        guard !full.w || !full.h else {
            throw StudioError(t("Das Bild füllt den Rahmen schon. Kleiner stellen, dann kommt rundum etwas dazu.",
                                "The picture already fills the frame. Make it smaller, and something is added all around."))
        }
        // Ein Rest von höchstens 2 % auf einer Achse bekommt keinen eigenen Rand: Das Bild wird um diese Pixel gestreckt
        if full.w { fw = w }
        if full.h { fh = h }
        let left = round(Double(w - fw) * min(1, max(0, wish.x))), top = round(Double(h - fh) * min(1, max(0, wish.y)))
        return Plan(asset: id, model: m, width: w, height: h, fit: [fw, fh], edges: [left, top, w - fw - left, h - fh - top])
    }

    static func pixels(_ id: String) -> (width: Int, height: Int)? {
        guard let r = AssetSnapshot.shared.get(id), !StudioMaterial.isVideo(r), !StudioMaterial.isAudio(r) else { return nil }
        return ImageFiles.pixelSize(AssetStore.shared.fileURL(r.filename))
    }

    static func body(_ plan: Plan, _ wish: Wish) -> [String: JSONValue] {
        let text = wish.prompt.trimmingCharacters(in: CharacterSet.whitespacesAndNewlines.union(CharacterSet(charactersIn: ".")))
        var b: [String: JSONValue] = [
            "model_id": .string(plan.model.id), "prompt": .string(text.isEmpty ? prompt : text + ". " + prompt), "image_asset_id": .string(plan.asset),
            "width": .int(plan.width), "height": .int(plan.height), "outpaint": .array(plan.edges.map(JSONValue.int)),
            "outpaint_fit": .array(plan.fit.map(JSONValue.int)), "denoise": .double(1), "batch_size": .int(1),
        ]
        if plan.model.upsampler { b["upsample_prompt"] = .bool(true) }
        return b
    }

    static func estimate(_ plan: Plan, _ wish: Wish) async -> JobEstimate {
        let body = body(plan, wish)
        var e = await Estimate.one(kind: "txt2img", params: .object(body))
        if e.seconds == nil, let server = plan.model.server,
           let r = StudioRemote.imageSeconds(.init(server: server, name: "", model: plan.model.id, installed: true), body) {
            (e.seconds, e.source) = (r, "rough")
        }
        return e
    }

    /// Den Auftrag abschicken und an der Szene vermerken
    static func submit(_ store: StudioStore, _ pid: String, sceneID: String, _ wish: Wish) async throws -> (plan: Plan, job: JobRecord) {
        let p = try await store.load(pid)
        guard let s = p.scenes.first(where: { $0.id == sceneID }) else { throw StudioError(t("Unbekannte Szene: \(sceneID)", "Unknown scene: \(sceneID)"), notFound: true) }
        let plan = try plan(p, s, wish)
        guard s.jobs.isEmpty else { throw StudioError(t("Die Szene rechnet gerade.", "The scene is computing right now.")) }
        let send: @Sendable () async throws -> JobRecord = {
            var label: [String: JSONValue] = ["studio_project": .string(pid), "studio_scene": .string(sceneID)]
            if s.kind != "image" { label["studio_start_image"] = .string(sceneID) }
            if let server = plan.model.server {
                return try await RemoteRoutes.generate(server, "/api/generate/image", body(plan, wish), model: plan.model.id, project: pid, label: label)
            }
            return await JobQueue.shared.submit(try ImageJobRequest.parse(.object(body(plan, wish).merging(label) { _, new in new })))
        }
        if s.kind != "image" {
            return (plan, try await StudioStartRun.begin(store, pid, sceneID: sceneID, extend: true) { _, _ in try await send() })
        }
        let job = try await send()
        _ = try await store.update(pid) { q in
            guard let i = q.scenes.firstIndex(where: { $0.id == sceneID }) else { return false }
            q.scenes[i].jobs.append(job.id)
            q.scenes[i].error = nil
            return true
        }
        return (plan, job)
    }
}
