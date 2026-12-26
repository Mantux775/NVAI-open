import CoreGraphics
import Foundation

/// Bilder der Charakterkarten rechnen und eintragen, wie cast_generate, cast_face und cast_sheet in studio.py unter Windows. Den
/// Prompt baut die App; gerechnet wird, wo das Bildmodell liegt: auf diesem Mac oder auf der Remote-GPU.
enum CardJobs {
    struct Run: Sendable {
        var role = "main"
        var count: Int?
        var modelID: String?
        var seed: Int?
        var width: Int?
        var height: Int?
        /// Nur für diesen Lauf
        var prompt: String?
        var faceFix: Bool?

        init(role: String = "main") { self.role = role }

        init(_ body: [String: JSONValue]) {
            if let r = body["role"]?.stringValue, !r.isEmpty { role = r }
            count = body["count"]?.intValue
            modelID = body["model_id"]?.stringValue.flatMap { $0.isEmpty ? nil : $0 }
            seed = body["seed"]?.intValue
            width = body["width"]?.intValue
            height = body["height"]?.intValue
            prompt = body["prompt"]?.stringValue
            faceFix = body["face_fix"]?.boolValue
        }
    }

    /// Womit eine Ansicht gerechnet wird: Modell, Vorlagen, LoRAs und Prompt
    struct Plan: Sendable {
        var model: CardModel
        var refs = CardCast.Refs()
        var loras: [StudioCharacterLoRA] = []
        var triggers: [String] = []
        var prompt = ""
        /// Der Prompt steht so in der Karte oder kam mit dem Aufruf
        var own = false
    }

    /// Wirft mit dem, was noch fehlt
    static func plan(_ p: StudioProject, _ c: StudioCharacter, _ run: Run) throws -> Plan {
        let role = run.role, env = CardModels.environment(CardModels.all), first = CardModels.environment()
        guard CardPrompts.role(c.kind, role) != nil else {
            throw StudioError(t("Ansicht \(role) gibt es bei dieser Art nicht.", "No view \(role) for this kind."))
        }
        if role != "main", c.chosen("main") == nil {
            throw StudioError(t("Erst ein Hauptbild erzeugen und wählen: Die Ansichten entstehen mit ihm als Vorlage.",
                                "Generate and choose a main image first: the views use it as their reference."))
        }
        let wanted = run.modelID ?? c.cardSettings["model_id"]?.stringValue
        // Karte mit LoRA: Das Hauptbild rechnet das Modell der LoRA mit ihr und ihrem Trigger, die Ansichten danach wie immer aus dem
        // Hauptbild. Vorlagen gehen nur mit, wenn dieses Modell welche nimmt.
        let look = role == "main" ? (CardCast.look(c, own: wanted, first) ?? CardCast.look(c, own: wanted, env)) : nil
        let all = CardCast.refs(p, c, role, env)
        var plan = Plan(model: try look?.model ?? CardModels.pick(wanted, needRefs: !all.ids.isEmpty, strict: run.modelID != nil))
        plan.refs = all.ids.count > plan.model.references ? CardCast.refs(p, c, role, limit: plan.model.references, env) : all
        if let look { plan.loras = look.loras; plan.triggers = look.triggers }
        let typed = CardText.trim(run.prompt ?? "")
        if CardFacts.looks(c).isEmpty, plan.refs.ids.isEmpty, plan.loras.isEmpty, typed.isEmpty {
            throw StudioError(t("Fülle die Angaben aus, beschreibe die Karte (Aussehen, Bauweise, Merkmale) oder gib eine Vorlage an.",
                                "Fill in the details, describe the card (looks, construction, features) or add a reference."))
        }
        plan.own = !typed.isEmpty || !(c.prompts[role] ?? "").isEmpty
        let only = CardEnvironment(models: [plan.model], asset: env.asset, lora: env.lora)
        plan.prompt = try typed.isEmpty ? CardCast.prompt(p, c, role, limit: plan.model.references, look == nil ? env : only) : typed
        if role == "main", let v = c.variant {
            for part in [v["of"], v["look"]] {
                guard let id = part?["asset_id"]?.stringValue, !id.isEmpty, !env.asset(id) else { continue }
                let name = part?["name"]?.stringValue ?? ""
                throw StudioError(t("Das Bild der Vorlage „\(name)“ gibt es nicht mehr. Die Karte von ihrer Vorlage lösen und beschreiben, oder eine neue Variante anlegen.",
                                    "The picture of its source “\(name)” no longer exists. Detach the card from its source and describe it, or create a new variant."))
            }
            try CardVariant.check(c, plan.prompt)
            let safe = CardVariant.safety(c)
            if !safe.isEmpty, !plan.prompt.contains(safe) { plan.prompt += " \(safe)" }  // auch im eigenen Prompt
        }
        let lower = plan.prompt.lowercased(), absent = plan.triggers.filter { !lower.contains($0.lowercased()) }  // eigener Prompt ohne das Trigger-Wort
        if !absent.isEmpty { plan.prompt = "\(absent.joined(separator: ", ")), \(plan.prompt)" }
        return plan
    }

    /// Prompt, mit dem eine Ansicht gerechnet würde (Vorschau im Editor): mit dem Modell, das sie rechnen wird
    static func prompt(_ p: StudioProject, _ c: StudioCharacter, _ role: String) throws -> String {
        if let plan = try? plan(p, c, Run(role: role)) { return plan.prompt }
        return try CardCast.prompt(p, c, role, CardModels.environment(CardModels.all))
    }

    static func number(_ v: JSONValue?) -> Int? { v?.intValue ?? v?.stringValue.flatMap { Int($0) } }

    /// So viele Kandidaten auf einmal
    static func count(_ c: StudioCharacter, _ run: Run) -> Int { max(1, min(4, run.count ?? number(c.cardSettings["count"]) ?? 2)) }

    /// Größe einer Ansicht: die ihrer Rolle; auf einem Mac unter 16 GB so viele Bildpunkte wie ein Startbild (1024 × 576)
    static func size(_ role: CardPrompts.Role, on server: String?) -> (width: Int, height: Int) {
        guard server == nil, SystemInfo.memoryGB < 16 else { return (role.width, role.height) }
        let f = min(1, (1024.0 * 576 / Double(role.width * role.height)).squareRoot())
        func fit(_ n: Int) -> Int { max(256, Int((Double(n) * f / 16).rounded()) * 16) }
        return (fit(role.width), fit(role.height))
    }

    /// Körper des Bildauftrags, für Schätzung und Abschicken gleich
    static func body(_ c: StudioCharacter, _ run: Run, _ plan: Plan) -> [String: JSONValue] {
        let size = size(CardPrompts.role(c.kind, run.role)!, on: plan.model.server)
        var out: [String: JSONValue] = [
            "prompt": .string(plan.prompt), "model_id": .string(plan.model.id), "width": .int(run.width ?? size.width), "height": .int(run.height ?? size.height),
            "batch_size": .int(count(c, run)),
        ]
        if let seed = run.seed ?? number(c.cardSettings["seed"]) { out["seed"] = .int(seed) }
        if !plan.refs.ids.isEmpty { out["reference_asset_ids"] = .array(plan.refs.ids.map(JSONValue.string)) }
        if !plan.loras.isEmpty { out["loras"] = .array(plan.loras.map { .object(["model_id": .string($0.modelID), "strength": .double($0.strength)]) }) }
        if plan.model.server != nil {
            // Der Ausbau erfände Kleidung und Möbel dazu; nur eine Variante, deren Änderung offen bleibt, braucht ihn
            if !(run.role == "main" && !plan.own && CardVariant.expands(c)) { out["upsample_prompt"] = .bool(false) }
            // Eigene Fotos mit 1 MP statt der Vorwahl 0,5: Von einem Ganzkörperfoto blieben fürs Gesicht sonst rund 80 px
            if let mp = plan.model.referenceMP, mp < 1, plan.refs.ids.contains(where: c.refs.contains) { out["reference_megapixels"] = .double(1) }
        }
        return out
    }

    private static func card(_ p: StudioProject, _ cid: String) throws -> StudioCharacter {
        guard let c = p.characters.first(where: { $0.id == cid }) else { throw StudioError(t("Karte nicht gefunden.", "Card not found."), notFound: true) }
        return c
    }

    /// Bilder einer Ansicht erzeugen; sie kommen mit Prompt und Einstellungen in die Karte (collect)
    static func generate(_ store: StudioStore, _ pid: String, _ cid: String, _ run: Run) async throws -> JSONValue {
        let p = try await StudioGenerator.shared.refresh(store, pid), c = try card(p, cid)
        guard !c.cardJobs.contains(where: { $0.role == run.role }) else { throw StudioError(t("Diese Ansicht rechnet gerade.", "This view is computing right now.")) }
        let plan = try plan(p, c, run)
        var body = body(c, run, plan)
        let style = CardCast.style(p, c), drawn = !c.loras.isEmpty || CardPrompts.drawn(style)
        // drawn: kein Foto. „Gesicht nachrechnen“ bleibt dann im Stil des Bilds
        var cast: [String: JSONValue] = ["character_id": .string(cid), "role": .string(run.role), "style": .string(style.map { $0.id.isEmpty ? "own" : $0.id } ?? "")]
        if drawn { cast["drawn"] = .bool(true) }
        let job: JobRecord
        if let server = plan.model.server {
            body["project_id"] = .string(pid)
            job = try await RemoteRoutes.generate(server, "/api/generate/image", body, model: plan.model.id, label: ["studio_project": .string(pid), "cast": .object(cast)])
        } else {
            body["studio_project"] = .string(pid)
            body["cast"] = .object(cast)
            job = await JobQueue.shared.submit(try ImageJobRequest.parse(.object(body)))
        }
        let face = (run.faceFix ?? c.cardSettings["face_fix"]?.boolValue ?? true) && CardPrompts.faceFixRoles.contains("\(c.kind)/\(run.role)")
        try await add(store, pid, cid, CardJob(job: job.id, role: run.role, prompt: plan.prompt, faceFix: face))
        var out = body.filter { ["model_id", "width", "height", "loras"].contains($0.key) }
        out["job"] = .string(job.id); out["role"] = .string(run.role); out["prompt"] = .string(plan.prompt); out["count"] = body["batch_size"]
        out["references"] = .array(plan.refs.ids.map(JSONValue.string)); out["face_fix"] = .bool(face)
        if plan.refs.left > 0 { out["references_left"] = .int(plan.refs.left) }
        return .object(out)
    }

    /// Auftrag an die Karte hängen; gibt es sie inzwischen nicht mehr, wird er abgebrochen
    private static func add(_ store: StudioStore, _ pid: String, _ cid: String, _ entry: CardJob) async throws {
        let saved = try? await store.update(pid) { p in
            guard let i = p.characters.firstIndex(where: { $0.id == cid }) else { return false }
            p.characters[i].cardJobs += [entry]
            p.characters[i].cardError = nil
            return true
        }
        guard saved?.characters.contains(where: { $0.id == cid }) == true else {
            _ = try? await JobQueue.shared.cancel(entry.job)
            throw StudioError(t("Karte nicht gefunden.", "Card not found."), notFound: true)
        }
    }

    // MARK: Gesicht

    /// Wo ein Gesicht nachgerechnet wird: auf dem gewählten Server mit FLUX 3, sonst auf diesem Mac mit FLUX.2 Klein; nil: nirgends
    private static func faceSeat() -> CardModel? {
        CardModels.active.first { $0.references > 0 && ($0.server == nil || RemoteKit.shared?.model($0.id)?.family == "flux3") } ?? CardModels.here.first { $0.references > 0 }
    }

    /// Gesicht eines Kartenbilds nach der gewählten Nahaufnahme, sonst dem Hauptbild, neu rechnen. Das Ergebnis kommt als neues Bild
    /// derselben Ansicht in die Karte und ersetzt die Wahl.
    static func face(_ store: StudioStore, _ pid: String, _ cid: String, _ imageID: String) async throws -> String {
        let p = try await StudioGenerator.shared.refresh(store, pid), c = try card(p, cid)
        guard let img = c.images.first(where: { $0.id == imageID }) else {
            throw StudioError(t("Unbekanntes Bild: \(imageID)", "Unknown image: \(imageID)"), notFound: true)
        }
        guard let ref = [c.chosen("closeup"), c.chosen("main")].compactMap({ $0 }).first(where: { $0.id != img.id }) else {
            throw StudioError(t("Erst eine Nahaufnahme oder ein Hauptbild wählen: Das Gesicht kommt von dort.",
                                "Choose a close-up or main image first: the face comes from there."))
        }
        guard let model = faceSeat() else { throw StudioError(CardModels.missing) }
        var body: [String: JSONValue] = ["asset_id": .string(img.assetID), "reference_asset_id": .string(ref.assetID)]
        var label: [String: JSONValue] = ["studio_project": .string(pid), "cast": .object(["character_id": .string(cid), "role": .string(img.role)])]
        if !c.loras.isEmpty || CardCast.drawn(p, c) { label["drawn"] = .bool(true) }
        let job: JobRecord
        if let server = model.server {
            // Der Server erkennt eine gezeichnete Figur an den Angaben ihrer Bilder (meta.cast.drawn)
            body["project_id"] = .string(pid)
            job = try await RemoteRoutes.generate(server, "/api/generate/face-fix", body, model: model.id, label: label)
        } else {
            body["model_id"] = .string(model.id)
            job = await JobQueue.shared.submitFaceFix(try FaceFixJobRequest.parse(.object(body.merging(label) { $1 })))
        }
        try await add(store, pid, cid, CardJob(job: job.id, role: img.role, prompt: img.prompt, fixedFrom: img.id))
        return job.id
    }

    /// Nach dem Malen einer Personen-Ansicht: Ist das Gesicht klein, gleich nachrechnen. Fehler bleiben ohne Folgen.
    static func faceIfSmall(_ store: StudioStore, _ pid: String, _ cid: String, _ img: CardImage) async {
        guard let r = AssetSnapshot.shared.get(img.assetID), let image = try? ImageFiles.load(AssetStore.shared.fileURL(r.filename)) else { return }
        let box = await Task.detached { FaceFix.detect(image).first }.value
        guard let box, box.h < Double(CardPrompts.faceFixBelow) else { return }
        do { _ = try await face(store, pid, cid, img.id) } catch { AppLog.info("Card face: \(error.localizedDescription)") }
    }

    // MARK: Eintragen

    private static let kept = ["model_id", "width", "height", "steps", "cfg", "sampler", "scheduler", "batch_size", "upsample_prompt", "reference_asset_ids", "loras",
                               "hires", "negative_prompt", "denoise"]

    /// Einstellungen eines Bilds für die Karte: was der Auftrag bekam, dazu Modell, Seed und ausgebauter Prompt
    static func settings(_ job: JobRecord?, _ r: AssetRecord) -> [String: JSONValue] {
        var out: [String: JSONValue] = [:]
        if job?.kind == "face_fix" {
            out["face_fix"] = .bool(true)
            out["reference_asset_id"] = job?.params["reference_asset_id"]
            out["source_asset_id"] = job?.params["asset_id"]
        } else {
            for k in kept where job?.params.truthy(k) == true { out[k] = job?.params[k] }
            if let caption = r.meta["caption"]?.stringValue, !caption.isEmpty { out["caption"] = .string(String(caption.prefix(3000))) }
            if let style = job?.params["cast"]?["style"] { out["style"] = style }  // auch leer („ohne Stil“)
        }
        if !r.modelID.isEmpty { out["model_id"] = .string(r.modelID) }
        if let seed = r.meta["seed"], !seed.isNull { out["seed"] = seed }
        return out
    }

    /// Fertige Aufträge einer Karte als Bilder eintragen. Das erste neue Bild einer Ansicht ohne Wahl wird gewählt; ein
    /// nachgerechnetes Gesicht ersetzt die Wahl, wenn sein Vorbild gewählt war. `orphans`: Dateien von Aufträgen, die die
    /// Schlange nach einem Neustart nicht mehr kennt; `known`: Aufträge, die beim Nachsehen schon an Karten hingen; `new`: neue
    /// Bilder, deren Gesicht noch zu prüfen ist.
    static func collect(_ c: inout StudioCharacter, _ jobs: [String: JobRecord], _ orphans: [String: [String]], known: Set<String>,
                        new: (CardImage) -> Void = { _ in }) -> Bool {
        var changed = false, pending: [CardJob] = []
        for entry in c.cardJobs {
            let job = jobs[entry.job]
            if job == nil, orphans[entry.job] == nil {
                if known.contains(entry.job) { changed = true } else { pending.append(entry) }
                continue
            }
            if job?.status == "queued" || job?.status == "running" { pending.append(entry); continue }
            changed = true
            if job?.status == "cancelled" { continue }
            if job?.status == "error" { c.cardError = job?.error; continue }
            c.cardError = nil
            var made: [CardImage] = []
            for id in job?.assetIDs ?? orphans[entry.job] ?? [] where !c.images.contains(where: { $0.assetID == id }) {
                guard let r = AssetSnapshot.shared.get(id) else { continue }
                let prompt = entry.prompt.isEmpty ? job?.params["prompt"]?.stringValue ?? r.prompt : entry.prompt
                made.append(CardImage(role: entry.role, assetID: id, prompt: prompt, settings: settings(job, r), jobID: entry.job, fixedFrom: entry.fixedFrom))
            }
            guard let first = made.first else { continue }
            let source = c.images.first { $0.id == entry.fixedFrom }
            c.images += made
            c.choose(first.id, onlyIfNone: source?.chosen != true)
            if entry.faceFix, entry.fixedFrom == nil { made.forEach(new) }
        }
        // nur ausdrücklich Gelöschtes fällt weg (wie bei Takes)
        let alive = c.images.filter { !AssetSnapshot.shared.wasDeleted($0.assetID) }
        if alive.count != c.images.count {
            c.images = alive
            for role in Set(alive.map(\.role)) where c.chosen(role) == nil { if let last = alive.last(where: { $0.role == role }) { c.choose(last.id) } }
            changed = true
        }
        if pending != c.cardJobs { c.cardJobs = pending; changed = true }
        return changed
    }

    // MARK: Blatt

    /// Blatt aus den gewählten Bildern zusammensetzen und als Ansicht „sheet“ in die Karte legen
    static func sheet(_ store: StudioStore, _ pid: String, _ cid: String) async throws -> JSONValue {
        let p = try await store.load(pid), c = try card(p, cid)
        var images: [String: CGImage] = [:], from: [String: JSONValue] = [:]
        for img in c.images where img.chosen && img.role != "sheet" {
            guard let r = AssetSnapshot.shared.get(img.assetID), let picture = try? ImageFiles.load(AssetStore.shared.fileURL(r.filename)) else { continue }
            images[img.role] = picture
            from[img.role] = .string(img.id)
        }
        let (kind, given) = (c.kind, images)
        guard let made = await Task.detached(operation: { CardSheet.compose(given, kind: kind) }).value else {
            throw StudioError(t("Erst ein Hauptbild wählen.", "Choose a main image first."))
        }
        from = from.filter { made.roles.contains($0.key) }
        let r = try await AssetStore.shared.addStudioImage(png: try ImageFiles.pngData(made.image), label: c.name, meta: [
            "width": .int(made.image.width), "height": .int(made.image.height), "studio_project": .string(pid),
            "cast_sheet": .object(["character_id": .string(cid), "roles": .array(made.roles.map(JSONValue.string)), "images": .object(from)]),
        ])
        let img = CardImage(role: "sheet", assetID: r.id, prompt: "", settings: ["composed_from": .object(from)])
        _ = try await store.update(pid) { p in
            guard let i = p.characters.firstIndex(where: { $0.id == cid }) else { return false }
            p.characters[i].images += [img]
            p.characters[i].choose(img.id)
            return true
        }
        return .object(["image_id": .string(img.id), "asset_id": .string(r.id), "roles": .array(made.roles.map(JSONValue.string))])
    }

    // MARK: Zeit

    /// Dauer einer Ansicht mit diesen Vorgaben; nil, wenn noch etwas fehlt
    static func estimate(_ p: StudioProject, _ c: StudioCharacter, _ run: Run) async -> JobEstimate? {
        guard let plan = try? plan(p, c, run) else { return nil }
        let body = body(c, run, plan)
        var e = await Estimate.one(kind: "txt2img", params: .object(body))
        if e.seconds == nil, let server = plan.model.server {
            let x = StudioRemote.Seat(server: server, name: plan.model.place, model: plan.model.id, installed: true)
            if let r = StudioRemote.imageSeconds(x, body) { e.seconds = r; e.source = "rough" }
        }
        return e
    }
}
