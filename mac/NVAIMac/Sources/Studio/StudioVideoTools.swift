import Foundation

/// Werkzeuge am gewählten Take einer Szene (wie `face_fix`, `video_edit`, `text_restore` und `upscale` in server/nvai/studio.py): Der
/// Auftrag hängt an der Szene, sein Ergebnis wird beim Abgleich ein neuer, gewählter Take, der alte bleibt. Was der Nutzer angab,
/// merkt sich die Szene für das nächste Mal.
enum StudioVideoTools {
    /// Szene mit freiem, gewähltem Take
    private static func open(_ store: StudioStore, _ pid: String, _ sceneID: String) async throws -> (p: StudioProject, s: StudioScene, take: AssetRecord) {
        let p = try await StudioGenerator.shared.refresh(store, pid)
        guard let s = p.scenes.first(where: { $0.id == sceneID }) else {
            throw APIError(404, t("Szene nicht gefunden: \(sceneID)", "Scene not found: \(sceneID)"))
        }
        guard s.jobs.isEmpty else { throw busy }
        guard let take = s.take.flatMap({ AssetSnapshot.shared.get($0) }) else {
            throw APIError(422, t("Die Szene hat noch keinen Take.", "The scene has no take yet."))
        }
        return (p, s, take)
    }

    private static var busy: APIError { APIError(422, t("Die Szene rechnet gerade.", "The scene is computing right now.")) }

    /// Den Auftrag an die Szene hängen und die Angaben merken (null nimmt eine weg)
    private static func attach(_ store: StudioStore, _ pid: String, _ sceneID: String, _ job: JobRecord, keep: @escaping @Sendable (inout StudioParams) -> Void) async throws {
        let saved = try await store.update(pid) { p in
            guard let i = p.scenes.firstIndex(where: { $0.id == sceneID }) else { return false }
            // Ein gleichzeitiger zweiter Aufruf hat schon einen Auftrag eingetragen: diesen nicht anhängen
            guard p.scenes[i].jobs.isEmpty else { return false }
            p.scenes[i].jobs.append(job.id)
            keep(&p.scenes[i].params)
            p.scenes[i].params = p.scenes[i].params.filter { !$0.value.isNull }
            p.scenes[i].error = nil
            return true
        }
        if let s = saved.scenes.first(where: { $0.id == sceneID }), !s.jobs.contains(job.id) {
            _ = try? await JobQueue.shared.cancel(job.id)
            throw busy
        }
    }

    private static func label(_ pid: String, _ s: StudioScene, _ text: String) -> [String: JSONValue] {
        ["studio_project": .string(pid), "studio_scene": .string(s.id), "prompt": .string(text)]
    }

    private static func need(_ x: VideoTools.Place?, _ what: String) throws -> VideoTools.Place {
        guard let x else {
            _ = try RemoteWhere.anywhere(what)
            throw APIError(409, what)
        }
        return x
    }

    // MARK: Gesicht nachrechnen

    /// Aus dem Foto (FLUX) oder mit Ton (LTX-2.5 zeichnet den Mund neu). `left`: das Gesicht von links gezählt, 0 = ganz links
    static func faceFix(_ store: StudioStore, _ pid: String, sceneID: String, reference: String? = nil, sound: Bool = false, region: String = "auto",
                        left: Int? = nil) async throws -> (job: String, reference: String?) {
        let (p, s, take) = try await open(store, pid, sceneID)
        let facts = FacePhoto.facts(p, s)
        if left == nil, facts?.people.isEmpty == false {
            throw APIError(422, t("Mehrere Personen im Bild: erst wählen, wessen Gesicht gemeint ist (von links gezählt, face_from_left).",
                                  "Several people in the picture: first choose whose face is meant (counted from the left, face_from_left)."))
        }
        let from: JSONValue = left.map(JSONValue.int) ?? .null
        if sound {
            guard VideoTools.isVideo(take) else { throw APIError(422, t("„Mit Ton nachrechnen“ geht nur bei Videos.", "“Recompute with sound” only works on videos.")) }
            let x = try need(VideoTools.place(), t("„Mit Ton nachrechnen“", "“Recompute with sound”"))
            let body: [String: JSONValue] = ["asset_id": .string(take.id), "method": .string("video"), "region": .string(["mouth", "face"].contains(region) ? region : "auto"),
                                             "face_from_left": from, "project_id": .string(pid)]
            let job = try await RemoteRoutes.generate(x.server.id, "/api/generate/face-fix", body, label: label(pid, s, s.prompt))
            try await attach(store, pid, sceneID, job) { q in
                q["face_method"] = .string("video")
                if left != nil { q["face_from_left"] = from }
            }
            return (job.id, nil)
        }
        if take.meta["talking_photo"] != nil {
            throw APIError(422, t("Ein sprechendes Foto lässt sich nicht nachrechnen: Das Gesicht käme still aus dem Foto, die Lippen bewegten sich nicht mehr.",
                                  "A talking photo cannot be recomputed: the face would come still from the photo, and the lips would stop moving."))
        }
        guard let ref = reference ?? facts?.photo, AssetSnapshot.shared.get(ref) != nil else {
            throw APIError(422, t("Erst ein Originalfoto der Person wählen.", "Choose an original photo of the person first."))
        }
        var body: [String: JSONValue] = ["asset_id": .string(take.id), "reference_asset_id": .string(ref), "face_from_left": from, "project_id": .string(pid)]
        if FacePhoto.drawn(p, s) { body["drawn"] = .bool(true) }
        let job: JobRecord
        if let x = VideoTools.photoPlace() {
            job = try await RemoteRoutes.generate(x.server.id, "/api/generate/face-fix", body, label: label(pid, s, s.prompt))
        } else {
            job = await JobQueue.shared.submitFaceFix(try FaceFixJobRequest.parse(.object(body)))
        }
        try await attach(store, pid, sceneID, job) { q in
            q["face_ref_asset_id"] = .string(ref)
            q["face_method"] = .null
            if left != nil { q["face_from_left"] = from }
        }
        return (job.id, ref)
    }

    // MARK: Im Video tauschen

    static func videoEdit(_ store: StudioStore, _ pid: String, sceneID: String, _ e: VideoTools.Edit) async throws -> String {
        let (_, s, take) = try await open(store, pid, sceneID)
        guard VideoTools.isVideo(take) else { throw APIError(422, t("Die Szene hat noch keinen Video-Take.", "The scene has no video take yet.")) }
        if e.mode != .motion, e.text.isEmpty { throw APIError(422, t("Was soll sich ändern? Eine Anweisung fehlt.", "What should change? An instruction is missing.")) }
        if e.mode == .motion, e.person.flatMap({ AssetSnapshot.shared.get($0) }) == nil {
            throw APIError(422, t("Erst ein Foto oder Video der Person wählen.", "Choose a photo or video of the person first."))
        }
        if let long = VideoTools.tooLong(e.mode, await VideoTools.clip(take)) { throw APIError(422, long) }
        let x = try need(VideoTools.place(), t("Im Video tauschen", "Swapping in a video"))
        var body = e.body(take.id)
        body["project_id"] = .string(pid)
        let job = try await RemoteRoutes.generate(x.server.id, "/api/generate/video-edit", body, label: label(pid, s, e.text.isEmpty ? s.prompt : e.text))
        try await attach(store, pid, sceneID, job) { q in
            q["edit_mode"] = .string(e.mode.rawValue)
            q["edit_instruction"] = .string(e.text)
            if let person = e.person { q["edit_person_asset_id"] = .string(person) }
        }
        return job.id
    }

    // MARK: Produktdruck

    /// Was die Szene sich für diesen Take gemerkt hat; die Suchbereiche gelten je Original
    static func print(_ s: StudioScene, _ take: AssetRecord) -> VideoTools.Print {
        let q = s.params, all = q["print_boxes"]?.objectValue ?? [:]
        func id(_ key: String) -> String? { q[key]?.stringValue.flatMap { AssetSnapshot.shared.get($0)?.id } }
        return VideoTools.Print(reference: id("print_ref_asset_id"), mask: id("print_mask_asset_id"),
                                boxes: VideoTools.Print.boxes(all[VideoTools.original(take).id] ?? all[take.id]),
                                replace: VideoTools.Print.replace(q["print_replace"]), soften: min(1.5, max(0, q["print_soften"]?.doubleValue ?? 1)))
    }

    static func textRestore(_ store: StudioStore, _ pid: String, sceneID: String, change: (inout VideoTools.Print) -> Void = { _ in }) async throws -> (job: String, reference: String) {
        let (_, s, take) = try await open(store, pid, sceneID)
        guard VideoTools.isVideo(take) else { throw APIError(422, t("Der gewählte Take ist kein Video.", "The chosen take is not a video.")) }
        var form = print(s, take)
        change(&form)
        guard let ref = form.reference, AssetSnapshot.shared.get(ref) != nil else {
            throw APIError(422, t("Erst eine Vorlage wählen: ein scharfes Bild derselben Produktseite.", "Choose a reference first: a sharp picture of the same product side."))
        }
        let x = try need(VideoTools.place(), t("Produktdruck wiederherstellen", "Restoring a product print"))
        let source = VideoTools.original(take), kept = form
        var body = form.body(source.id)
        body["project_id"] = .string(pid)
        let job = try await RemoteRoutes.generate(x.server.id, "/api/generate/text-restore", body, label: label(pid, s, take.prompt.isEmpty ? s.prompt : take.prompt))
        try await attach(store, pid, sceneID, job) { q in
            q["print_ref_asset_id"] = .string(ref)
            q["print_mask_asset_id"] = kept.mask.map(JSONValue.string) ?? .null
            var all = q["print_boxes"]?.objectValue ?? [:]
            all[source.id] = kept.boxesJSON
            q["print_boxes"] = all.isEmpty ? .null : .object(all)
            q["print_soften"] = .double(kept.soften)
            q["print_replace"] = .string(kept.replace)
        }
        return (job.id, ref)
    }

    // MARK: Hochskalieren

    static func upscale(_ store: StudioStore, _ pid: String, sceneID: String) async throws -> String {
        let (_, s, take) = try await open(store, pid, sceneID)
        let c = await VideoTools.clip(take)
        guard VideoTools.isVideo(take), VideoTools.doubled(take, c) != nil else {
            throw APIError(422, t("Der gewählte Take ist kein Video unter 1080p, das sich in einem Durchgang hochskalieren lässt.",
                                  "The chosen take is not a video below 1080p that can be upscaled in one run."))
        }
        let x = try need(VideoTools.place(), t("Video hochskalieren", "Upscaling a video"))
        guard let m = x.upscaler else {
            throw APIError(422, t("Erst ein Modell zum Hochskalieren laden (RelayVSR unter „Modelle“).", "Download a model for upscaling first (RelayVSR under “Models”)."))
        }
        let job = try await RemoteRoutes.generate(x.server.id, "/api/video/upscale", ["asset_id": .string(take.id), "project_id": .string(pid)], model: m.id,
                                                  label: label(pid, s, take.prompt.isEmpty ? s.prompt : take.prompt))
        try await attach(store, pid, sceneID, job) { _ in }
        return job.id
    }

    // MARK: Anfragen der REST-API

    /// `POST /api/studio/projects/<id>/face-fix|video-edit|text-restore|upscale`, Angaben wie unter Windows
    static func handle(_ store: StudioStore, _ pid: String, _ name: String, _ body: [String: JSONValue]) async throws -> [String: Any]? {
        let scene = body["scene_id"]?.stringValue ?? ""
        func text(_ key: String) -> String? { body[key]?.stringValue.flatMap { $0.isEmpty ? nil : $0 } }
        switch name {
        case "face-fix":
            if let v = body["face_from_left"], !v.isNull, !(0...19).contains(v.intValue ?? -1) {
                throw APIError(422, t("face_from_left: eine Zahl von 0 (ganz links) bis 19.", "face_from_left: a number from 0 (far left) to 19."))
            }
            let r = try await faceFix(store, pid, sceneID: scene, reference: text("reference_asset_id"), sound: text("method") == "video", region: text("region") ?? "auto",
                                      left: body["face_from_left"]?.intValue)
            return ["job": r.job, "reference_asset_id": r.reference ?? NSNull()]
        case "video-edit":
            let e = VideoTools.Edit(mode: VideoTools.EditMode(rawValue: text("mode") ?? "") ?? .restyle, instruction: text("instruction") ?? "", person: text("image_asset_id"),
                                    matchPose: body["match_pose"]?.boolValue ?? true, keepAudio: body["keep_audio"]?.boolValue ?? true)
            return ["job": try await videoEdit(store, pid, sceneID: scene, e)]
        case "text-restore":
            let r = try await textRestore(store, pid, sceneID: scene) { f in
                if let ref = text("reference_asset_id") { f.reference = ref }
                if let mask = body["mask_asset_id"], !mask.isNull { f.mask = mask.stringValue.flatMap { AssetSnapshot.shared.get($0)?.id } }
                if let boxes = body["search_boxes"], !boxes.isNull { f.boxes = VideoTools.Print.boxes(boxes) }
                if let soft = body["soften"]?.doubleValue { f.soften = min(1.5, max(0, soft)) }
                if let mode = text("replace") { f.replace = VideoTools.Print.replace(.string(mode)) }
            }
            return ["job": r.job, "reference_asset_id": r.reference]
        case "upscale":
            return ["job": try await upscale(store, pid, sceneID: scene)]
        default: return nil
        }
    }
}
