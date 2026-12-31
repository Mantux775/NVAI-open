import Foundation

/// Die REST-API von NVAI-open, so weit sie die Clients (PhotoCraft-App, eigene Skripte) brauchen.
/// Formen genau wie in server/openapi.json des Windows-Servers (Vertrag api 1).
enum APIRouter {
    static let apiVersion = 1
    /// Was dieser Server von GenerateImageRequest versteht – kein „upsampler“: FLUX 3 gibt es hier nicht.
    /// „expand_prompt“: POST /api/prompt/expand wie unter Windows, hier mit dem Qwen3 von FLUX.2 Klein.
    /// „restore“ (seit 0.4.6): POST /api/image/restore. „restore_gentle“ (seit 0.4.7): schonend, nur die Schäden
    /// einsetzen. „restore_auto“ nur, wenn Qwen3.5 4B geladen ist (wählt nach der Art der Schäden); ohne das
    /// Zusatzmodell rechnet „auto“ gründlich. „video“ (seit 0.4.8): POST /api/generate/video mit LTX-Video 2B, mit
    /// Startbild (`image_asset_id`), wenn dessen Encoder geladen ist (`features.image_to_video` des Modells).
    /// „lora_upload“ (seit 0.5.5, wie Windows 0.5.24): eigene LoRA-Dateien, POST /api/loras/inspect (nur der Kopf),
    /// POST /api/loras/upload (die Datei, gestreamt), PUT /api/loras/{id}, DELETE /api/models/{id} für LoRAs.
    /// „studio_characters“: Figuren im Studio (character.add/update/delete, Szenen-params characters, character,
    /// audio_from; Letzteres hält der Mac nur im Projekt, kein Mac-Videomodell nimmt einen vorgegebenen Ton).
    static var features: [String] {
        ["model_features", "mask", "references", "upload", "model_search", "expand_prompt",
         "cancel_job", "outpaint", "restore", "restore_gentle", "loras", "recommended_loras", "video", "studio_cancel",
         "speech", "lora_upload", "studio_characters", "estimate", "face_fix", "studio_still", "draft_final",
         // seit 1.11.0: eigene Stimmen (/api/voices), Akzent der Aufnahme, Textspuren, Untertitel, rückwärts/spiegeln, Look
         "my_voices", "voice_accent", "studio_text", "subtitles_track", "studio_reverse",
         // seit 1.12.0: gemieteten Server mit NVIDIA-Karte anmelden und dort rechnen (/api/remote), Abgebrochenes fortsetzen
         "remote_gpu", "resume_job",
         // auf dem gemieteten Server: im Video tauschen, Produktdruck wiederherstellen, Video verdoppeln
         "video_edit", "text_restore", "video_upscale",
         // seit 1.12.4: Fassung eines Studio-Projekts in anderem Format, Paket für soziale Netzwerke
         "studio_reformat", "social_package",
         // seit 1.15.0: Papierkorb des Verlaufs (/api/trash, /api/trash/restore, /api/trash/empty)
         "trash"]
            + (HelperModel.vision.installed ? ["restore_auto"] : [])
    }

    /// Körper von POST /api/loras/upload gleich beim Empfang in eine Teildatei im Ordner loras/ (HTTPServer), nie ganz
    /// in den Speicher. Falsche Angaben, fremde Herkunft und fehlender Platz scheitern, bevor die Datei kommt.
    static func bodyHandling(_ head: HTTPParser.Head) -> HTTPServer.BodyHandling {
        guard head.method == "POST" else { return .buffer }
        // Uploads und Studio-Pakete ab 16 MB ebenso in eine Datei (seit 0.5.10; vorher gepuffert und bei 64 MB Schluss)
        let form = ["/api/upload", "/api/studio/import"].contains(head.path) && head.contentLength > FormBody.streamFrom
        guard form || head.path == "/api/loras/upload" else { return .buffer }
        let lang = Lang.from(acceptLanguage: head.headers["accept-language"])
        return Lang.$request.withValue(lang) {
            let probe = head.request(body: Data())
            guard isLocal(probe) else {
                return .reject(.error(403, t("NVAI-open für Mac nimmt nur Anfragen von diesem Mac an.",
                                             "NVAI-open for Mac only accepts requests from this Mac.")))
            }
            if form {
                // Platz für den Körper und die herausgeschriebene Datei, beide im Ablageordner
                do {
                    try FormBody.checkSpace(Int64(head.contentLength))
                } catch let error as APIError {
                    return .reject(.error(error.status, error.detail))
                } catch {
                    return .reject(.error(400, error.localizedDescription))
                }
                return .stream(to: FormBody.newPart())
            }
            do {
                _ = try LoRAUploads.checkRequest(fileName: head.query["file_name"] ?? "", family: head.query["family"] ?? "",
                                                 expert: head.query["expert"] ?? "")
                if head.contentLength > 0 { try LoRAUploads.checkSpace(Int64(head.contentLength), in: LoRAFiles.directory) }
            } catch let error as APIError {
                return .reject(.error(error.status, error.detail))
            } catch {
                return .reject(.error(400, error.localizedDescription))
            }
            return .stream(to: LoRAUploads.newPart())
        }
    }

    static func handle(_ req: HTTPRequest) async -> HTTPResponse {
        // Texte (Beschreibungen, Hinweise, Fehler) in der Sprache des Clients: de → Deutsch, sonst Englisch.
        let lang = Lang.from(acceptLanguage: req.headers["accept-language"])
        return await Lang.$request.withValue(lang) { await dispatch(req) }
    }

    private static func dispatch(_ req: HTTPRequest) async -> HTTPResponse {
        guard isLocal(req) else {
            return .error(403, t("NVAI-open für Mac nimmt nur Anfragen von diesem Mac an.", "NVAI-open for Mac only accepts requests from this Mac."))
        }
        let parts = req.path.split(separator: "/", omittingEmptySubsequences: true).map(String.init)
        /// "/api/jobs/:id" passt auf /api/jobs/job_123 und liefert ["job_123"].
        func route(_ method: String, _ pattern: String) -> [String]? {
            guard req.method == method else { return nil }
            let pat = pattern.split(separator: "/", omittingEmptySubsequences: true).map(String.init)
            guard pat.count == parts.count else { return nil }
            var captures: [String] = []
            for (p, actual) in zip(pat, parts) {
                if p.hasPrefix(":") { captures.append(actual) } else if p != actual { return nil }
            }
            return captures
        }
        // Kaputtes JSON nicht als leere Anfrage behandeln (seit 1.12.1), etwa „€“ in der falschen Kodierung aus einer Konsole
        if ["POST", "PUT", "PATCH"].contains(req.method), req.bodyFile == nil, !req.body.isEmpty,
           (req.headers["content-type"] ?? "").lowercased().hasPrefix("application/json"), req.json == nil {
            return .error(422, t("Der Inhalt der Anfrage ist kein gültiges JSON (UTF-8).", "The request body is not valid JSON (UTF-8)."))
        }
        do {
            if route("GET", "/api/version") != nil { return .json(version()) }
            if route("GET", "/api/health") != nil { return .json(await health()) }
            await StartGate.shared.pass()  // gleich nach dem Start: erst wenn Ablage und unfertige Aufträge da sind
            if let response = try await RemoteRoutes.handle(req, parts) { return response }
            if route("GET", "/api/models") != nil { return .json(models(kind: req.query["kind"])) }
            if route("POST", "/api/models/download") != nil { return try await download(req) }
            if route("GET", "/api/models/search") != nil { return try await search(req) }
            if route("GET", "/api/models/inspect") != nil { return try await inspect(req) }
            if route("POST", "/api/models/active") != nil { return try setActive(req) }
            if let c = route("DELETE", "/api/models/:id") { return try deleteModel(c[0]) }
            if route("POST", "/api/loras/inspect") != nil { return try loraInspect(req) }
            if route("POST", "/api/loras/upload") != nil { return try loraUpload(req) }
            if let c = route("PUT", "/api/loras/:id") { return try loraUpdate(c[0], req) }
            if route("POST", "/api/estimate") != nil {
                // Geschätzte Rechenzeit je Auftrag wie unter Windows (seit Mac 1.0): {"items": [{"kind", "params"}]} ergibt
                // je Eintrag seconds (null = unbekannt), source (history, estimate, rough, unknown), runs, cold (load)
                let items = req.json?["items"]?.arrayValue ?? []
                return .json(["items": await Estimate.many(items.filter { $0.objectValue != nil }).map(\.json.any)])
            }
            if let response = try await RemoteRoutes.only(req) { return response }
            if route("POST", "/api/generate/image") != nil {
                let refs = req.json?["reference_asset_ids"]?.arrayValue ?? []
                if let response = try await RemoteRoutes.maybe(req, refs.isEmpty ? ["image", "start_images"] : ["start_images", "image"]) { return response }
                let request = try ImageJobRequest.parse(req.json)
                try await checkProject(req.json)
                return .json(await JobQueue.shared.submit(request).json)
            }
            if route("POST", "/api/image/restore") != nil {
                if let response = try await RemoteRoutes.maybe(req, ["photo"]) { return response }
                let request = try RestoreJobRequest.parse(req.json)
                guard await AssetStore.shared.get(request.imageAssetID) != nil else {
                    throw APIError(404, t("Unbekanntes Asset: \(request.imageAssetID)", "Unknown asset: \(request.imageAssetID)"))
                }
                try await checkProject(req.json)
                return .json(await JobQueue.shared.submitRestore(request).json)
            }
            if route("POST", "/api/generate/face-fix") != nil {
                // Ein Gesicht nach dem Ton im Video neu zeichnen kann nur der Server (LTX-2.5), dafür braucht es kein Foto
                if req.json?["method"]?.stringValue == "video" {
                    let server = try RemoteWhere.anywhere(t("Den Mund nach dem Ton neu zeichnen", "Redrawing the mouth from the sound"))
                    return .json(try await RemoteRoutes.generate(server, req.path, req.json?.objectValue ?? [:]).json)
                }
                // Gesicht nachrechnen (seit 1.1.0): Bild oder Video, Originalfoto als Vorlage; auf dem Server, wenn er gewählt ist
                let request = try FaceFixJobRequest.parse(req.json)
                for asset in [request.assetID, request.referenceAssetID] {
                    if await AssetStore.shared.get(asset) == nil {
                        throw APIError(404, t("Unbekanntes Asset: \(asset)", "Unknown asset: \(asset)"))
                    }
                }
                try await checkProject(req.json)
                if (req.json?["model_id"]?.stringValue ?? "").isEmpty, let x = VideoTools.photoPlace() {
                    return .json(try await RemoteRoutes.generate(x.server.id, req.path, req.json?.objectValue ?? [:]).json)
                }
                return .json(await JobQueue.shared.submitFaceFix(request).json)
            }
            if route("POST", "/api/prompt/expand") != nil {
                let prompt = (req.json?["prompt"]?.stringValue ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
                guard !prompt.isEmpty else { throw APIError(422, t("prompt fehlt.", "prompt is missing.")) }
                // Wie unter Windows `target`; der Mac kennt Bild und (seit 0.4.8) Video. Mit gewähltem Server alle Ziele, dort
                // geschrieben (seit 1.12.1).
                let raw = req.json?["target"]?.stringValue ?? "image"
                if let server = RemoteStore.shared.active, server.usable, raw != "translate" {
                    let refs = (req.json?["reference_asset_ids"]?.arrayValue ?? []).compactMap(\.stringValue)
                    for id in refs where await AssetStore.shared.get(id) == nil { throw APIError(404, t("Referenzbild nicht gefunden: \(id)", "Reference image not found: \(id)")) }
                    let w = req.json?["width"]?.intValue, h = req.json?["height"]?.intValue
                    let r = try await RemoteExpand.run(server.id, prompt: prompt, target: raw, size: w.flatMap { w in h.map { (w, $0) } },
                                                       style: req.json?["style"]?.stringValue ?? "", people: req.json?["people"]?.stringValue ?? "", references: refs)
                    return .json(["prompt": prompt, "expanded": r.text, "target": raw, "seconds": (r.seconds * 10).rounded() / 10, "remote": server.name])
                }
                guard let target = PromptTarget(rawValue: raw) else {
                    throw APIError(422, t("target \(raw) gibt es auf dem Mac nicht (image, video oder translate).",
                                          "target \(raw) is not available on the Mac (image, video or translate)."))
                }
                let result = try await JobQueue.expandAndWait(prompt, target: target)
                return .json(["prompt": prompt, "expanded": result.expanded, "target": target.rawValue,
                              "seconds": (result.seconds * 10).rounded() / 10])
            }
            if route("POST", "/api/generate/speech") != nil {
                let request = try SpeechJobRequest.parse(req.json)
                if let asset = request.voiceAssetID, await AssetStore.shared.get(asset) == nil {
                    throw APIError(404, t("Aufnahme nicht gefunden: \(asset)", "Recording not found: \(asset)"))
                }
                // Ein Bild als Aufnahme endete mit einer rohen AVFoundation-Meldung (seit 0.5.9 gleich 422)
                if let asset = request.voiceAssetID, let record = await AssetStore.shared.get(asset),
                   !AssetStore.mediaSuffixes.contains((record.filename as NSString).pathExtension.lowercased()) {
                    throw APIError(422, t("Die Aufnahme muss eine Ton- oder Videodatei sein: \(asset)",
                                          "The recording must be an audio or video file: \(asset)"))
                }
                try await checkProject(req.json)
                return .json(await JobQueue.shared.submitSpeech(request).json)
            }
            if route("POST", "/api/generate/audio") != nil {
                if let response = try await RemoteRoutes.maybe(req, AudioCatalog.installed ? [] : ["music", "sfx"]) { return response }
                let request = try AudioJobRequest.parse(req.json)
                try await checkProject(req.json)
                return .json(await JobQueue.shared.submitAudio(request).json)
            }
            if route("POST", "/api/generate/video") != nil {
                let speaks = req.json?["audio_asset_id"]?.stringValue != nil && req.json?["image_asset_id"]?.stringValue != nil
                if let response = try await RemoteRoutes.maybe(req, speaks ? ["speaking", "video"] : ["video"]) { return response }
                let request = try VideoJobRequest.parse(req.json)
                if let image = request.imageAssetID, await AssetStore.shared.get(image) == nil {
                    throw APIError(404, t("Unbekanntes Asset: \(image)", "Unknown asset: \(image)"))
                }
                try await checkProject(req.json)
                return .json(await JobQueue.shared.submitVideo(request).json)
            }
            if let c = route("POST", "/api/generate/:kind") {
                throw APIError(404, t("NVAI-open für Mac erzeugt Bilder, Klänge und Videos (\(c[0]) gibt es hier nicht).",
                                      "NVAI-open for Mac generates images, audio and video (\(c[0]) is not available here)."))
            }
            if route("GET", "/api/jobs") != nil {
                // offset, exclude (Arten mit Komma), kind und active wie unter Windows (seit 0.5.9)
                let limit = Int(req.query["limit"] ?? "") ?? 100
                let offset = Int(req.query["offset"] ?? "") ?? 0
                let exclude = Set((req.query["exclude"] ?? "").split(separator: ",")
                    .map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty })
                let kind = req.query["kind"].flatMap { $0.isEmpty ? nil : $0 }
                let active = ["true", "1", "yes"].contains((req.query["active"] ?? "").lowercased())
                return .json(await JobQueue.shared.list(limit: limit, offset: offset, exclude: exclude, kind: kind, active: active)
                    .map(\.json))
            }
            if route("POST", "/api/jobs/current/cancel") != nil {
                // Felder wie unter Windows (ok, reason bzw. job_id, stopped), die alten bleiben dabei (seit 0.5.9)
                guard let job = await JobQueue.shared.cancelCurrent() else {
                    let reason = t("Es läuft kein Auftrag.", "No job is running.")
                    return .json(["ok": false, "reason": reason, "cancelled": false, "detail": reason])
                }
                return .json(["ok": true, "job_id": job.id, "stopped": [String](), "cancelled": true,
                              "detail": t("Der Auftrag endet nach dem aktuellen Rechenschritt.", "The job ends after the current step.")])
            }
            if let c = route("POST", "/api/jobs/:id/resume") { return .json(try await JobQueue.shared.resumeRemote(c[0]).json) }
            if let c = route("POST", "/api/jobs/:id/cancel") {
                // Wartend sofort, Download sofort (Core ML; FLUX.2 nach der aktuellen Datei),
                // ein laufendes Bild nach dem aktuellen Rechenschritt.
                let job = try await JobQueue.shared.cancel(c[0])
                return .json(["ok": true, "job_id": job.id, "pending": job.status == "running", "stopped": [String]()])
            }
            if let c = route("GET", "/api/jobs/:id") {
                guard let job = await JobQueue.shared.job(c[0]) else { throw APIError(404, t("Unbekannter Auftrag: \(c[0])", "Unknown job: \(c[0])")) }
                return .json(job.json)
            }
            if let c = route("DELETE", "/api/jobs/:id") {
                if let job = await JobQueue.shared.job(c[0]), job.status == "queued" {
                    return .json(try await JobQueue.shared.cancel(c[0]).json)
                }
                // Mit den erzeugten Dateien wie unter Windows (seit 0.5.10); was ein Studio-Projekt nutzt, bleibt
                let forever = Self.forever(req)
                guard let result = try await AssetDeletion.deleteJob(c[0], forever: forever) else {
                    throw APIError(404, t("Unbekannter Auftrag: \(c[0])", "Unknown job: \(c[0])"))
                }
                return .json(["ok": true, "assets": result.assets, "kept": result.kept, "deleted": true, "id": c[0]]
                    .merging(Self.deleted(result.bytes, forever)) { a, _ in a })
            }
            if route("DELETE", "/api/history") != nil {
                // Verlauf leeren wie unter Windows (seit 0.5.10), `kind` = image, video oder audio
                let kind = req.query["kind"].flatMap { $0.isEmpty ? nil : $0 }
                let forever = Self.forever(req)
                let cleared = try await AssetDeletion.clearHistory(kind: kind, forever: forever)
                return .json(["ok": true, "jobs": cleared.jobs, "assets": cleared.assets].merging(Self.deleted(cleared.bytes, forever)) { a, _ in a })
            }
            // Papierkorb des Verlaufs (seit 1.15.0, wie unter Windows)
            if route("GET", "/api/trash") != nil {
                let items = await AssetStore.shared.trash()
                let brief = ["1", "true", "yes", "on"].contains((req.query["count_only"] ?? "").lowercased())
                return .json(["count": items.count, "bytes": items.reduce(Int64(0)) { $0 + $1.bytes }, "items": brief ? [Any]() : items.map(\.json)])
            }
            if route("POST", "/api/trash/restore") != nil {
                let ids = req.json?["ids"]?.arrayValue?.compactMap(\.stringValue)
                let back = await AssetStore.shared.restoreTrash(ids)
                if let ids, !ids.isEmpty, back.isEmpty { throw APIError(404, t("Liegt nicht mehr im Papierkorb", "It is no longer in the trash")) }
                return .json(["ok": true, "restored": back])
            }
            if route("POST", "/api/trash/empty") != nil {
                let gone = await AssetStore.shared.emptyTrash(req.json?["ids"]?.arrayValue?.compactMap(\.stringValue))
                return .json(["ok": true, "assets": gone.count, "freed_mb": (Double(gone.bytes) / 1_048_576 * 100).rounded() / 100])
            }
            if let c = route("GET", "/api/jobs/:id/assets") {
                let known = await JobQueue.shared.job(c[0]) != nil
                let assets = await AssetStore.shared.assets(ofJob: c[0])
                // unbekannter Auftrag: leere Liste wie unter Windows (seit 0.5.9)
                guard known || !assets.isEmpty else { return .json([Any]()) }
                return .json(assets.map(\.json))
            }
            if route("GET", "/api/assets") != nil {
                // offset, media und q wie unter Windows (seit 0.5.9)
                let limit = Int(req.query["limit"] ?? "") ?? 200
                let offset = Int(req.query["offset"] ?? "") ?? 0
                let kind = req.query["kind"].flatMap { $0.isEmpty ? nil : $0 }
                let media = req.query["media"].flatMap { $0.isEmpty ? nil : $0 }
                return .json(await AssetStore.shared.list(kind: kind, limit: limit, offset: offset, media: media,
                                                          query: req.query["q"]).map(\.json))
            }
            if let c = route("GET", "/api/assets/:id") {
                guard let asset = await AssetStore.shared.get(c[0]) else { throw APIError(404, t("Unbekanntes Asset: \(c[0])", "Unknown asset: \(c[0])")) }
                return .json(asset.json)
            }
            if let c = route("DELETE", "/api/assets/:id") {
                // Clip im Schnitt eines Projekts: 409 wie unter Windows (seit 0.5.9), Antwort mit ok und freed_mb
                let forever = Self.forever(req)
                switch await AssetDeletion.delete(c[0], forever: forever) {
                case .deleted(let bytes):
                    return .json(["ok": true, "deleted": true, "id": c[0]].merging(Self.deleted(bytes, forever)) { a, _ in a })
                case .notFound:
                    throw APIError(404, t("Unbekanntes Asset: \(c[0])", "Unknown asset: \(c[0])"))
                case .inEdit(let project):
                    throw APIError(409, AssetDeletion.inEditMessage(project))
                }
            }
            if route("POST", "/api/upload") != nil { return try await upload(req) }
            // Meine Stimmen (seit 1.11.0, wie unter Windows): auflisten, behalten, umbenennen, löschen
            if route("GET", "/api/voices") != nil { return .json(await AssetStore.shared.voices().map(VoiceLibrary.json)) }
            if route("POST", "/api/voices") != nil {
                let body = req.json?.objectValue ?? [:]
                let made = try await AssetStore.shared.keepVoice(body["asset_id"]?.stringValue ?? "", name: body["name"]?.stringValue,
                                                                 said: body["said"]?.stringValue, language: body["language"]?.stringValue)
                return .json(VoiceLibrary.json(made))
            }
            if let c = route("PATCH", "/api/voices/:id") {
                let body = req.json?.objectValue ?? [:]
                let changed = try await AssetStore.shared.changeVoice(c[0], name: body["name"]?.stringValue, said: body["said"]?.stringValue,
                                                                      language: body["language"]?.stringValue)
                return .json(VoiceLibrary.json(changed))
            }
            if let c = route("DELETE", "/api/voices/:id") {
                let bytes = try await VoiceLibrary.delete(c[0])
                return .json(["ok": true, "freed_mb": (Double(bytes) / 1_048_576 * 100).rounded() / 100])
            }
            // Hugging-Face-Token wie unter Windows (seit 0.5.10): Stand, prüfen und speichern, entfernen. Nur lokal
            // (isLocal oben); das Token selbst gibt der Server nie heraus.
            if route("GET", "/api/settings/hf-token") != nil {
                guard let token = Settings.hfToken else { return .json(["logged_in": false, "name": NSNull()]) }
                if case .valid(let name, _, let gated) = await HFTokenCheck.check(token) {
                    return .json(["logged_in": true, "name": name, "gated_access": gated.map { [HFTokenCheck.gatedRepo: $0] } ?? [:]])
                }
                return .json(["logged_in": true, "name": NSNull()])
            }
            if route("POST", "/api/settings/hf-token") != nil {
                let token = (req.json?["token"]?.stringValue ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
                let outcome = token.isEmpty ? HFTokenCheck.Outcome.rejected : await HFTokenCheck.check(token)
                switch outcome {
                case .valid(let name, _, let gated):
                    Settings.hfToken = token
                    Task { @MainActor in AppState.shared.refreshModels() }
                    return .json(["logged_in": true, "name": name, "detail": HFTokenCheck.message(outcome, saving: true),
                                  "gated_access": gated.map { [HFTokenCheck.gatedRepo: $0] } ?? [:]])
                case .rejected:
                    throw APIError(400, HFTokenCheck.message(outcome, saving: true))
                case .unreachable:
                    throw APIError(503, HFTokenCheck.message(outcome, saving: true))
                }
            }
            if route("DELETE", "/api/settings/hf-token") != nil {
                Settings.hfToken = nil
                return .json(["logged_in": false, "name": NSNull()])
            }
            if parts.count >= 2, parts[0] == "api", parts[1] == "studio",
               let response = try await StudioRoutes.handle(req, parts) { return response }
            if parts.count >= 2, parts[0] == "api", parts[1] == "forensic",
               let response = try await ForensicRoutes.handle(req, parts) { return response }
            if let c = route("GET", "/files/:name") { return try file(AssetStore.shared.fileURL(c[0])) }
            if let c = route("GET", "/files/\(AssetTrash.folder)/:id/:name") {
                return try file(AssetTrash.place(Settings.assetsDirectory, c[0]).appendingPathComponent((c[1] as NSString).lastPathComponent))
            }
            // Ton-Forensik (seit 0.5.7): Prüf-App, Prüfpaket mit Range, Änderungen und Exporte
            if parts.first == "review", let response = try await ReviewRoutes.handle(req, parts) { return response }
            return .error(404, t("Nicht gefunden: \(req.method) \(req.path)", "Not found: \(req.method) \(req.path)"))
        } catch let error as APIError {
            return .error(error.status, error.detail)
        } catch let error as RemoteError {
            return .error(error.status, error.text)
        } catch {
            return .error(500, (error as? LocalizedError)?.errorDescription ?? String(describing: error))
        }
    }

    /// Wie NVAI-open unter Windows: lokal heißt Loopback-Verbindung (erzwingt der Server), dazu
    /// ein lokaler Host-Header (gegen DNS-Rebinding) und kein fremder Origin (fremde Webseiten).
    static func isLocal(_ req: HTTPRequest) -> Bool {
        let local: Set<String> = ["127.0.0.1", "localhost", "::1"]
        func host(_ value: String?) -> String? {
            guard let value, !value.isEmpty else { return nil }
            return URLComponents(string: value.contains("//") ? value : "//\(value)")?.host?.lowercased()
                .trimmingCharacters(in: CharacterSet(charactersIn: "[]"))
        }
        guard let h = host(req.headers["host"]), local.contains(h) else { return false }
        if let origin = req.headers["origin"] {
            guard let o = host(origin), local.contains(o) else { return false }
        }
        return true
    }

    // MARK: Endpunkte

    static func version() -> [String: Any] {
        [
            "name": "NV-AI", "version": SystemInfo.appVersion, "api": apiVersion, "features": features,
            "comfyui": NSNull(), "auth": "local", "authorized": true,
            "platform": "macos", "engine": "mlx",
        ]
    }

    static func health() async -> [String: Any] {
        let active = Models.active
        let fluxLoaded = await Flux2Engine.shared.currentModelID()
        let coremlLoaded = await CoreMLEngine.shared.currentModelID()
        var loadedList: [[String: String]] = []
        if let id = fluxLoaded, let m = Models.find(id) { loadedList.append(["backend": "MLX", "model": m.name]) }
        if let id = coremlLoaded, let m = Models.find(id) { loadedList.append(["backend": "Core ML", "model": m.name]) }
        let queue = JobQueue.shared
        return [
            "ok": true,
            "comfy_running": false,
            "engine": "mlx",
            "gpu": ["name": SystemInfo.chip, "vram_total_mb": SystemInfo.memoryMB, "vram_free_mb": NSNull(),
                    "unified_memory": true],
            "active_models": ["image": active.installed ? active.id as Any : NSNull(),
                              "audio": AudioCatalog.installed ? AudioCatalog.id as Any : NSNull(),
                              "speech": SpeechCatalog.installed ? SpeechCatalog.id as Any : NSNull(),
                              "video": VideoCatalog.anyInstalled ? VideoCatalog.active.id as Any : NSNull(), "3d": NSNull()],
            "queue_depth": await queue.queueDepth,
            "current_job": await queue.currentJobID ?? NSNull(),
            "download_queue_depth": await queue.downloadDepth,
            "current_download": await queue.currentDownloadID ?? NSNull(),
            "hf_token": Settings.hfToken != nil,
            "vram_budget_gb": max(0, SystemInfo.memoryGB - 4),
            "vram_loaded": loadedList,
            "mesh_workers": [String: Any](),
            "models_dir": Settings.modelsDirectory.path,
            "remote": RemoteStore.shared.active.map {
                ["id": $0.id, "name": $0.name, "connected": RemoteSnapshot.shared.isConnected($0.id),
                 "others": RemoteOthers.known($0), "asleep": $0.asleep != nil] as [String: Any]
            } as Any? ?? NSNull(),
        ]
    }

    /// Bildmodelle (Art „image“) und Zusatzmodelle (eigene Art, etwa „vlm“); ohne `kind` alle.
    static func models(kind: String?) -> [[String: Any]] {
        let kind = kind.flatMap { $0.isEmpty ? nil : $0 }
        let images = kind == nil || kind == "image" ? Models.all.map(\.info) : []
        let loras = kind == nil || kind == "lora" ? LoRACatalog.all.map(\.info) : []
        let audio = kind == nil || kind == "audio" ? [AudioCatalog.info] : []
        let speech = kind == nil || kind == "speech" ? [SpeechCatalog.info] : []
        let video = kind == nil || kind == "video" ? VideoCatalog.models.map(\.info) : []
        let here = images + loras + audio + speech + video + HelperModel.allCases.filter { kind == nil || $0.kind == kind }.map(\.info)
        // Rechnet gerade ein Server, stehen seine geladenen Modelle dabei, mit `remote` (seit 1.12.0)
        guard let server = RemoteStore.shared.active, server.usable else { return here }
        return here + RemoteRoutes.models(server.id).filter { ($0["installed"] as? Bool ?? false) && (kind == nil || $0["kind"] as? String == kind) }
    }

    static func download(_ req: HTTPRequest) async throws -> HTTPResponse {
        if let id = req.json?["model_id"]?.stringValue {
            // auf eine Remote-GPU (`server_id`, oder ein Modell, das nur dort rechnet)
            let server = req.json?["server_id"]?.stringValue.flatMap { $0.isEmpty ? nil : $0 }
            if server != nil || (!RemoteWhere.isLocal(id) && HelperModel.find(id) == nil), let model = RemoteKit.shared?.model(id) {
                let where_ = try server ?? RemoteWhere.anywhere("„\(model.name)“")
                guard try RemoteStore.shared.get(where_).usable else {
                    throw APIError(409, t("Der Server ist noch nicht eingerichtet.", "The server is not set up yet."))
                }
                return .json(await JobQueue.shared.submitRemoteDownload(server: where_, model: model).json)
            }
            if let helper = HelperModel.find(id) { return .json(await JobQueue.shared.submitDownload(helper).json) }
            if let lora = LoRACatalog.find(id) {
                if lora.uploaded { throw LoRAUploads.notDownloadable() }
                return .json(await JobQueue.shared.submitDownload(lora).json)
            }
            if id == AudioCatalog.id { return .json(await JobQueue.shared.submitAudioDownload().json) }
            if SpeechCatalog.matches(id) { return .json(await JobQueue.shared.submitSpeechDownload().json) }
            if let video = VideoCatalog.model(id) {
                if video.isLTX2 { try LTX2Engine.checkOS() }
                guard SystemInfo.memoryGB >= video.minRAMGB else {
                    throw APIError(422, t("\(video.name) braucht mindestens \(video.minRAMGB) GB Arbeitsspeicher, dieser Mac hat \(SystemInfo.memoryGB) GB.",
                                          "\(video.name) needs at least \(video.minRAMGB) GB of memory, this Mac has \(SystemInfo.memoryGB) GB."))
                }
                return .json(await JobQueue.shared.submitVideoDownload(id).json)
            }
            guard let model = Models.find(id) else { throw APIError(404, t("Unbekanntes Modell: \(id)", "Unknown model: \(id)")) }
            return .json(await JobQueue.shared.submitDownload(model).json)
        }
        // Wie unter Windows: freies Repo + Datei (hier ein ZIP oder ein compiled-Ordner aus der Suche).
        guard let repo = req.json?["repo"]?.stringValue, let file = req.json?["file"]?.stringValue else {
            throw APIError(400, t("model_id oder repo+file erforderlich", "model_id or repo+file required"))
        }
        let offer = try await checkedOffer(repo: repo, file: file)
        guard offer.istLauffaehig else {
            if case .nicht(let reason) = offer.stand { throw APIError(422, reason) }
            throw APIError(422, t("Das Paket lässt sich nicht ausführen.", "This package cannot be run."))
        }
        let model = UserCoreMLCatalog.model(from: offer)
        UserCoreMLCatalog.add(model)
        Task { @MainActor in AppState.shared.refreshModels() }
        return .json(await JobQueue.shared.submitDownload(.coreml(model)).json)
    }

    /// GET /api/models/search?q=…&kind=image|video: Modelle auf Hugging Face. `files` sind die ladbaren Core-ML-Pakete
    /// (ZIP oder compiled-Ordner) – geprüft wird erst mit /api/models/inspect. `kind` je Treffer: "coreml" (ladbar),
    /// "catalog" (genau das Repo eines Katalogmodells), "family" (andere Fassung einer Katalogfamilie), "other" (nicht
    /// eingebaut) oder "too_big"; `note` sagt warum.
    static func search(_ req: HTTPRequest) async throws -> HTTPResponse {
        let limit = min(max(Int(req.query["limit"] ?? "") ?? 20, 1), 50)
        guard let art = HuggingFace.Art(rawValue: req.query["kind"] ?? "image") else {
            throw APIError(422, t("kind ist auf dem Mac image oder video.", "On the Mac, kind is image or video."))
        }
        let hits: [HuggingFace.Treffer]
        do {
            hits = try await HuggingFace.suche(req.query["q"] ?? "", art: art)
        } catch {
            throw APIError(502, t("Hugging Face nicht erreichbar: ", "Hugging Face not reachable: ") + error.localizedDescription)
        }
        return .json(hits.prefix(limit).map { hit -> [String: Any] in
            var kind = "coreml"
            var note = t("Core-ML-Pipeline (\(hit.angebote.count) Paket(e))", "Core ML pipeline (\(hit.angebote.count) package(s))")
            if let einordnung = hit.einordnung {
                switch einordnung.stand {
                case .katalog: kind = "catalog"
                case .familie: kind = "family"
                case .nicht: kind = "other"
                case .zuGross: kind = "too_big"
                }
                note = einordnung.text
            }
            let tag = hit.pipelineTag.isEmpty ? (art == .video ? "text-to-video" : "text-to-image") : hit.pipelineTag
            return ["repo": hit.id, "downloads": hit.downloads, "likes": hit.likes, "license": "", "gated": false,
                    "pipeline_tag": tag, "files": hit.angebote.map(\.ordner), "kind": kind, "note": note]
        })
    }

    /// GET /api/models/inspect?repo=…&file=…: prüft ein Paket vor dem Laden, ohne Download.
    static func inspect(_ req: HTTPRequest) async throws -> HTTPResponse {
        guard let repo = req.query["repo"], let file = req.query["file"] else {
            throw APIError(422, t("repo und file sind nötig.", "repo and file are required."))
        }
        let offer = try await checkedOffer(repo: repo, file: file)
        var verdict = ""
        switch offer.stand {
        case .lauffaehig(let text): verdict = text
        case .nicht(let reason): verdict = reason
        case .ungeprueft: verdict = t("nicht geprüft", "not checked")
        }
        return .json([
            "repo": repo, "file": file, "ok": offer.istLauffaehig,
            "family": offer.isXL ? "sdxl" : "sd", "workflow": offer.isXL ? "coreml_sdxl" : "coreml_sd",
            "size_gb": offer.groesseGb, "verdict": verdict, "resolution": offer.aufloesung,
            "engine": "coreml",
        ])
    }

    private static func checkedOffer(repo: String, file: String) async throws -> HuggingFace.Angebot {
        let tree: [HuggingFace.Datei]
        do {
            tree = try await HuggingFace.dateien(in: repo)
        } catch {
            throw APIError(502, t("Hugging Face nicht erreichbar: ", "Hugging Face not reachable: ") + error.localizedDescription)
        }
        guard let offer = HuggingFace.angebote(repo: repo, pfade: tree.map(\.pfad)).first(where: { $0.ordner == file }) else {
            throw APIError(404, t("In \(repo) gibt es kein ladbares Paket „\(file)“.", "\(repo) has no loadable package \"\(file)\"."))
        }
        return await HuggingFace.pruefe(offer, baum: tree)
    }

    // MARK: Eigene LoRA-Dateien (seit 0.5.5)

    /// POST /api/loras/inspect?file_name=…: Körper ist nur der Anfang der Datei (8 Byte Kopflänge und der Kopf); Antwort
    /// wie `LoraCheck` unter Windows.
    static func loraInspect(_ req: HTTPRequest) throws -> HTTPResponse {
        let name = req.query["file_name"] ?? ""
        if !name.isEmpty { _ = try LoRAFiles.fileName(name) }
        guard req.body.count <= LoRAFiles.headerLimit + 8 else {
            throw APIError(413, t("Zu groß für einen Dateikopf.", "Too large for a file header."))
        }
        return .json(LoRAFiles.inspect(try LoRAFiles.header(from: req.body), fileName: name).json)
    }

    /// POST /api/loras/upload?file_name&family&name&trigger&expert: Körper ist die Datei (application/octet-stream),
    /// die der Server schon beim Empfang in eine Teildatei geschrieben hat. Antwort wie `LoraUploadResult`.
    static func loraUpload(_ req: HTTPRequest) throws -> HTTPResponse {
        let q = req.query
        let (target, family) = try LoRAUploads.checkRequest(fileName: q["file_name"] ?? "", family: q["family"] ?? "",
                                                            expert: q["expert"] ?? "")
        guard let file = req.bodyFile else { throw LoRAFiles.invalid() }
        let result = try LoRAUploads.add(part: file.url, target: target, family: family, name: q["name"] ?? "",
                                         trigger: q["trigger"] ?? "", expert: q["expert"] ?? "", size: file.size,
                                         sha256: file.sha256)
        Task { @MainActor in AppState.shared.refreshModels() }
        return .json(result.json)
    }

    /// PUT /api/loras/{id}: Zuordnung einer eigenen LoRA (family, trigger, name, expert); fehlende Felder bleiben.
    static func loraUpdate(_ id: String, _ req: HTTPRequest) throws -> HTTPResponse {
        guard let body = req.json?.objectValue else {
            throw APIError(422, t("Erwartet wird ein JSON-Objekt (LoraUpdate).", "Expected a JSON object (LoraUpdate)."))
        }
        func field(_ key: String) -> String? { body[key]?.stringValue }
        let model = try LoRAUploads.update(id, family: field("family"), trigger: field("trigger"), name: field("name"),
                                           expert: field("expert"))
        Task { @MainActor in AppState.shared.refreshModels() }
        return .json(model.info)
    }

    /// DELETE /api/models/{id}: auf dem Mac für LoRAs. Eine eigene LoRA verschwindet dabei ganz (neu laden lässt sie
    /// sich nicht); die übrigen Modelle löscht man unter „Modelle“.
    static func deleteModel(_ id: String) throws -> HTTPResponse {
        guard let lora = LoRACatalog.find(id) else {
            if Models.find(id) != nil || VideoCatalog.model(id) != nil || HelperModel.find(id) != nil
                || id == AudioCatalog.id || SpeechCatalog.matches(id) {
                throw APIError(422, t("Löschen per REST gibt es auf dem Mac nur für LoRAs; dieses Modell unter „Modelle“ löschen.",
                                      "On the Mac, REST deletes only LoRAs; delete this model under \"Models\"."))
            }
            throw APIError(404, t("Unbekanntes Modell: \(id)", "Unknown model: \(id)"))
        }
        let size = ((try? FileManager.default.attributesOfItem(atPath: lora.localURL.path))?[.size] as? NSNumber)?.int64Value ?? 0
        let existed = FileManager.default.fileExists(atPath: lora.localURL.path)
        lora.delete()
        let gone = !FileManager.default.fileExists(atPath: lora.localURL.path)
        Task { @MainActor in AppState.shared.refreshModels() }
        return .json(["model_id": id, "removed": existed && gone ? [lora.file] : [String](),
                      "freed_gb": existed && gone ? (Double(size) / 1e7).rounded() / 100 : 0,
                      "failed": existed && !gone ? [lora.file] : [String]()] as [String: Any])
    }

    static func setActive(_ req: HTTPRequest) throws -> HTTPResponse {
        guard let id = req.json?["model_id"]?.stringValue, let model = Models.find(id) else {
            throw APIError(404, t("Unbekanntes Modell.", "Unknown model."))
        }
        Settings.activeModelID = model.id
        Task { @MainActor in AppState.shared.refreshModels() }
        return .json(["ok": true, "active": ["image": model.id]])
    }

    /// project_id an den Erzeugen-Aufträgen wie unter Windows (seit 0.5.9): unbekanntes Projekt 404; die Ergebnisse
    /// markiert der Auftrag nach dem Rechnen (`JobQueue.runInLanguage`), dann stehen sie im Material des Projekts.
    static func checkProject(_ body: JSONValue?) async throws {
        guard let id = body?["project_id"]?.stringValue, !id.isEmpty else { return }
        do {
            _ = try await StudioStore.shared.load(id)
        } catch {
            throw APIError(404, t("Unbekanntes Projekt: \(id)", "Unknown project: \(id)"))
        }
    }

    /// Ordner eines Uploads wie unter Windows („Studio/<Projektname>“, auch die Projekt-ID) → die ID des Projekts.
    /// Der Mac hat keine Projektordner auf der Platte, sein Material gehört über `meta.studio_project` zum Projekt.
    static func projectForFolder(_ folder: String) async throws -> String {
        let clean = folder.replacingOccurrences(of: "\\", with: "/").trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        let name = clean.hasPrefix("Studio/") ? String(clean.dropFirst("Studio/".count)) : clean
        for entry in await StudioStore.shared.list() {
            guard let id = entry["id"]?.stringValue else { continue }
            if id == name || entry["name"]?.stringValue == name || entry["folder"]?.stringValue == clean { return id }
        }
        throw APIError(404, t("Ordner nicht gefunden: \(folder)", "Folder not found: \(folder)"))
    }

    static func upload(_ req: HTTPRequest) async throws -> HTTPResponse {
        // Gepuffert oder ab 16 MB gestreamt und eingeblendet (seit 0.5.10, vorher bei 64 MB Schluss)
        let form = try FormBody(req)
        guard let part = form.span("file"), !part.isEmpty else {
            throw APIError(422, t("Das Feld file fehlt oder ist leer.", "The field file is missing or empty."))
        }
        // folder wie unter Windows (seit 0.5.9): „Studio/<Projekt>“ ordnet das Material dem Projekt zu, unbekannt 404.
        // Vorher wurde das Feld still übergangen.
        let folder = form.text("folder")?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        let project = folder.isEmpty ? nil : try await projectForFolder(folder)
        let name = part.filename ?? "upload.png"
        let ext = (name as NSString).pathExtension.lowercased()
        let unreadable = APIError(422, t("Diese Datei kann NVAI-open für Mac nicht lesen: \(name)", "NVAI-open for Mac cannot read this file: \(name)"))
        let asset: AssetRecord
        // Eine Aufnahme mit voice_name wird eine eigene Stimme (seit 1.11.0, „Meine Stimmen“)
        if let called = form.text("voice_name") {
            guard VoiceLibrary.suffixes.contains(ext) else {
                throw APIError(422, t("Eine Stimme braucht eine Tondatei (WAV, MP3, FLAC, M4A, AIFF), kein Video.",
                                      "A voice needs a sound file (WAV, MP3, FLAC, M4A, AIFF), not a video."))
            }
            let file = FormBody.newFile(ext: ext)
            try form.write(part, to: file)
            defer { try? FileManager.default.removeItem(at: file) }
            guard let info = try? await StudioMediaProbe.probe(url: file), info.kind == "audio" else { throw unreadable }
            let voice = try await AssetStore.shared.addVoice(name: called, said: form.text("said") ?? "", language: form.text("language") ?? "",
                                                             seconds: info.duration.map(Studio.seconds), ext: ext) {
                try FileManager.default.moveItem(at: file, to: $0)
            }
            StudioMediaCache.shared.set(voice.id, info)
            return .json(voice.json)
        }
        if AssetStore.mediaSuffixes.contains(ext) {
            // Video und Ton fürs Studio: blockweise in die Ablage, was AVFoundation nicht liest, fliegt wieder raus.
            let file = FormBody.newFile(ext: ext)
            try form.write(part, to: file)
            do {
                asset = try await AssetStore.shared.addUpload(moving: file, originalName: name)
            } catch {
                try? FileManager.default.removeItem(at: file)
                throw error
            }
            do {
                StudioMediaCache.shared.set(asset.id, try await StudioMediaProbe.probe(url: AssetStore.shared.fileURL(asset.filename)))
            } catch {
                await AssetStore.shared.delete(asset.id, forever: true)
                throw unreadable
            }
        } else {
            // Bilder: was ImageIO nicht lesen kann, landet gar nicht erst in der Ablage (seit 0.5.9 als 422 statt 500,
            // vorher kam „Bild nicht lesbar“ als Serverfehler zurück). Über `FormBody.maxImage` 413, bevor das Feld in
            // den Speicher kopiert wird (vorher bis zur ganzen Größe des Uploads, einige GB).
            guard part.range.count <= FormBody.maxImage else {
                let mb = part.range.count / (1024 * 1024), limit = FormBody.maxImage / (1024 * 1024)
                let media = AssetStore.mediaSuffixes.joined(separator: ", ")
                throw APIError(413, t("„\(name)“ hat \(mb) MB: Bilder nimmt NVAI-open für Mac bis \(limit) MB an. Video und Ton erkennt es an der Endung (\(media)).",
                                      "“\(name)” has \(mb) MB: NVAI-open for Mac takes images up to \(limit) MB. It recognises video and audio by the extension (\(media))."))
            }
            let data = form.bytes(part)
            do {
                _ = try ImageFiles.load(data)
            } catch {
                throw unreadable
            }
            asset = try await AssetStore.shared.addUpload(data: data, originalName: name)
        }
        if let project {
            await AssetStore.shared.tag([asset.id], project: project)
            return .json((await AssetStore.shared.get(asset.id) ?? asset).json)
        }
        return .json(asset.json)
    }

    /// `?forever=true` an den Löschwegen: nicht in den Papierkorb
    private static func forever(_ req: HTTPRequest) -> Bool { ["1", "true", "yes", "on"].contains((req.query["forever"] ?? "").lowercased()) }

    /// Frei wird der Platz erst, wenn der Papierkorb geleert ist oder der Tag um ist
    private static func deleted(_ bytes: Int64, _ forever: Bool) -> [String: Any] {
        let mb = (Double(bytes) / 1_048_576 * 100).rounded() / 100
        return ["freed_mb": forever ? mb : 0.0, "trash_mb": forever ? 0.0 : mb]
    }

    static func file(_ url: URL) throws -> HTTPResponse {
        // Gestreamt statt ganz geladen (seit 0.5.9): Ein ProRes-Export hat schnell einige GB, und die Antwort lag vorher
        // zweimal im Speicher (Datei und Antwort)
        var isDirectory: ObjCBool = false
        guard FileManager.default.fileExists(atPath: url.path, isDirectory: &isDirectory), !isDirectory.boolValue,
              let size = (try? FileManager.default.attributesOfItem(atPath: url.path))?[.size] as? NSNumber else {
            throw APIError(404, t("Datei nicht gefunden", "File not found"))
        }
        let ext = url.pathExtension.lowercased()
        let type = ["png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp",
                    "tif": "image/tiff", "tiff": "image/tiff", "heic": "image/heic", "wav": "audio/wav",
                    "mp3": "audio/mpeg", "m4a": "audio/mp4", "mp4": "video/mp4", "mov": "video/quicktime",
                    "m4v": "video/x-m4v", "aac": "audio/aac", "aif": "audio/aiff", "aiff": "audio/aiff",
                    "flac": "audio/flac", "caf": "audio/x-caf", "json": "application/json"][ext] ?? "application/octet-stream"
        var response = HTTPResponse(status: 200, contentType: type)
        response.file = HTTPFileBody(url: url, offset: 0, length: size.uint64Value)
        return response
    }
}
