import AVFoundation
import Foundation

/// REST des Studios (`/api/studio/*`), Pfade und Antworten wie im Windows-Server (main.py), damit Claude und
/// eigene Skripte auf beiden Systemen dasselbe schicken. Fehler der Befehle: 422, Unbekanntes: 404.
enum StudioRoutes {
    static func handle(_ req: HTTPRequest, _ parts: [String]) async throws -> HTTPResponse? {
        let store = StudioStore.shared
        let path = Array(parts.dropFirst(2))  // nach "api", "studio"
        let summary = req.query["format"] == "summary"
        do {
            switch (req.method, path.count, path.first ?? "") {
            case ("GET", 1, "projects"):
                return .json(JSONValue.array(await store.list()).any)
            case ("POST", 1, "projects"):
                let body = req.json?.objectValue ?? [:]
                let fps = body["fps"]?.arrayValue?.compactMap(\.intValue) ?? [24, 1]
                let p = try await store.create(name: body["name"]?.stringValue ?? "",
                                               width: body["width"]?.intValue ?? 1920,
                                               height: body["height"]?.intValue ?? 1080,
                                               fps: fps.count == 2 ? fps : [24, 1])
                return .json(StudioJSON.full(p, history: (0, 0)).any)
            case ("GET", 2, "social") where path[1] == "platforms":
                return .json(StudioSocial.platforms.map { ["id": $0.id, "label": $0.label, "preset": $0.preset, "max_s": $0.most, "size": $0.size] as [String: Any] })
            case ("GET", 1, "presets"):
                // codec wie unter Windows (seit 0.5.9)
                return .json(StudioRender.presets.map { ["id": $0.id, "fit": $0.fit.rawValue, "label": Lang.current == .de ? $0.label.de : $0.label.en,
                                                         "codec": $0.codec == .hevc ? "hevc" : $0.codec == .proRes4444 ? "prores" : "h264",
                                                         "ext": $0.ext] })
            case ("POST", 1, "import"):
                // Studio-Paket (.zip) oder Projektdatei (.json) als multipart/form-data, Feld file; ab 16 MB gestreamt
                // (seit 0.5.10, vorher bei 64 MB Schluss)
                guard let form = try? FormBody(req), let part = form.span("file"), !part.isEmpty else {
                    return .error(422, t("Erwartet wird multipart/form-data mit dem Feld file.", "Expected multipart/form-data with the field file."))
                }
                // nur die Endung des Client-Dateinamens (seit 0.5.9; ein „/“ darin gab vorher einen Serverfehler 500)
                let ext = ((part.filename ?? "paket.zip") as NSString).pathExtension.lowercased()
                let temp = FormBody.newFile(ext: ext.isEmpty || ext.count > 8 ? "zip" : ext)
                try form.write(part, to: temp)
                defer { try? FileManager.default.removeItem(at: temp) }
                let p = try await StudioPackage.importFile(temp, store: store)
                Task { @MainActor in await AppState.shared.refresh() }
                // Prüfbericht gleich mit (wie unter Windows): was hier nicht rechnet, samt Vorschlag; project.repair wendet an
                var out = StudioJSON.full(p, history: (0, 0)).objectValue ?? [:]
                out["issues"] = .array(StudioRepair.check(p, StudioMediaProbe.environment).map(\.json))
                return .json(JSONValue.object(out).any)
            case ("GET", 1, "commands"):
                return .json(StudioCommands.names.map { ["command": $0, "help": ""] })
            case ("GET", 1, "fonts"):
                // Schriften für die Textspur samt Vorlagen und Animationen (seit 1.11.0, wie unter Windows seit 1.9.0)
                let refresh = ["1", "true"].contains(req.query["refresh"]?.lowercased() ?? "")
                let families: [JSONValue] = StudioFonts.families(refresh: refresh).map {
                    .object(["family": .string($0.name), "bold": .bool($0.bold), "italic": .bool($0.italic), "styles": .int($0.styles)])
                }
                let presets = Dictionary(StudioTextPresets.builtIn.map { ($0.id, JSONValue.object($0.look)) }, uniquingKeysWith: { a, _ in a })
                let defaults = StudioText(id: "", track: "", start: 0, duration: 0).look
                return .json(JSONValue.object(["families": .array(families), "presets": .object(presets), "defaults": .object(defaults),
                                               "animations": .array(StudioText.anims.map(JSONValue.string))]).any)
            case ("GET", 1, "text-presets"):
                return .json(JSONValue.array(StudioTextStore.shared.rows().map(\.json)).any)
            case ("POST", 1, "text-presets"):
                let body = req.json?.objectValue ?? [:]
                guard let look = try await textLook(store, body) else {
                    return .error(422, t("Es fehlen project_id und text_id (oder look).", "project_id and text_id (or look) are missing."))
                }
                return .json(try StudioTextStore.shared.add(name: body.string("name"), look: look, id: body.string("id")).json.any)
            case ("PATCH", 2, "text-presets"):
                let body = req.json?.objectValue ?? [:]
                return .json(try StudioTextStore.shared.change(path[1], name: body.string("name"), look: try await textLook(store, body)).json.any)
            case ("DELETE", 2, "text-presets"):
                // Die Antwort ist die gelöschte Vorlage, POST damit holt sie zurück
                return .json(try StudioTextStore.shared.remove(path[1]).json.any)
            case (_, 2..., "projects"):
                return try await project(req, store, id: path[1], rest: Array(path.dropFirst(2)), summary: summary)
            default:
                return try await CardRoutes.handle(req, store, path)
            }
        } catch let error as StudioError {
            return .error(error.notFound ? 404 : 422, error.message)
        }
    }

    /// Einstellungen einer eigenen Vorlage: aus einem Textblock (project_id + text_id) oder fertig (look)
    private static func textLook(_ store: StudioStore, _ body: StudioParams) async throws -> [String: JSONValue]? {
        if let pid = body.string("project_id"), !pid.isEmpty, let id = body.string("text_id"), !id.isEmpty {
            let p = try await store.load(pid)
            return p.texts[try p.textIndex(id)].look
        }
        return try body["look"]?.objectValue.map { try StudioCommands.textLook(from: $0) }
    }

    private static func project(_ req: HTTPRequest, _ store: StudioStore, id: String, rest: [String],
                                summary: Bool) async throws -> HTTPResponse? {
        func view(_ p: StudioProject) async -> JSONValue {
            summary ? StudioJSON.summary(p) : StudioJSON.full(p, history: await store.history(p.id))
        }
        switch (req.method, rest.first ?? "") {
        case ("GET", ""):
            // fertige Erzeugungsaufträge sind dabei schon als Takes eingetragen
            let p = try await StudioGenerator.shared.refresh(store, id)
            return .json(await view(p).any)
        case ("DELETE", ""):
            try await store.delete(id)
            return .json(["ok": true])
        case ("POST", "command"):
            let body = req.json?.objectValue ?? [:]
            let (p, result) = try await store.apply(id, body["command"]?.stringValue ?? "", body["params"]?.objectValue ?? [:])
            return .json(JSONValue.object(["project": await view(p), "result": result]).any)
        case ("GET", "check"):
            // Projekt prüfen: was auf diesem Mac nicht rechnet oder ins Leere zeigt (StudioRepair), ohne etwas zu ändern
            let p = try await store.load(id)
            return .json(JSONValue.object(["issues": .array(StudioRepair.check(p, StudioMediaProbe.environment).map(\.json))]).any)
        case ("POST", "undo"):
            return .json(await view(try await store.undo(id)).any)
        case ("POST", "redo"):
            return .json(await view(try await store.redo(id)).any)
        case ("POST", "generate"):
            // Eine leere Liste heißt wie unter Windows „alle Szenen ohne Take“ (seit 0.5.9; vorher erzeugte der Mac nichts)
            let ids = req.json?["scene_ids"]?.arrayValue?.compactMap(\.stringValue)
            // final (seit 1.12.1, wie unter Windows): aus den Entwürfen die fertigen Clips rechnen
            return .json(try await StudioGenerator.shared.generate(store, id, sceneIDs: ids?.isEmpty == true ? nil : ids,
                                                                   final: req.json?["final"]?.boolValue ?? false).any)
        case ("POST", "check-takes"):
            let r = await TakeChecker.shared.project(try await store.load(id))
            return .json(["measured": r.measured, "flagged": r.flagged])
        case ("POST", "scenes") where rest.count == 3 && rest[2] == "start-image":
            // „Startbild erzeugen“ (wie unter Windows): zwei Varianten, die bessere wird von selbst das Startbild
            let env = store.env
            return .json(try await StudioStartRun.begin(store, id, sceneID: rest[1]) { p, s in
                try await StudioGenerator.submitStartImage(p, s, env)
            }.json)
        case ("POST", "scenes") where rest.count == 3 && rest[2] == "extend":
            // „Bild erweitern“ (wie unter Windows): Plan und Zeit mit dry, sonst der Auftrag
            let body = req.json?.objectValue ?? [:], wish = StudioExtend.Wish(body)
            if body["dry"]?.boolValue == true {
                let p = try await store.load(id)
                guard let s = p.scenes.first(where: { $0.id == rest[1] }) else { throw StudioError(t("Unbekannte Szene: \(rest[1])", "Unknown scene: \(rest[1])"), notFound: true) }
                let plan = try StudioExtend.plan(p, s, wish), e = await StudioExtend.estimate(plan, wish)
                return .json(["plan": plan.json.any, "estimate": ["seconds": e.seconds.map { $0 as Any } ?? NSNull(), "source": e.source]])
            }
            let r = try await StudioExtend.submit(store, id, sceneID: rest[1], wish)
            return .json(["plan": r.plan.json.any, "job": r.job.json])
        // Paket für soziale Netzwerke (wie unter Windows): Begleittext vorschlagen, Fassungen exportieren. Gepostet wird nichts
        case ("POST", "social") where rest.count == 2 && rest[1] == "text":
            let language = req.json?["language"]?.stringValue ?? "en"
            return .json(["text": try await StudioSocial.suggest(try await store.load(id), language), "language": language])
        case ("POST", "social") where rest.count == 1:
            let body = req.json?.objectValue ?? [:]
            guard let platforms = body["platforms"]?.arrayValue else { return .error(422, t("platforms muss eine Liste sein.", "platforms must be a list.")) }
            let r = try await StudioSocial.package(store, id, platforms: platforms.compactMap(\.stringValue), fit: body["fit"]?.stringValue ?? "blur",
                                                   text: body["text"]?.stringValue ?? "", language: body["language"]?.stringValue ?? "en",
                                                   subtitles: body["subtitles"]?.boolValue ?? false)
            return .json(["id": r.id, "exports": r.exports, "warnings": r.warnings] as [String: Any])
        case ("POST", "reformat"):
            // Fassung in anderem Format (wie unter Windows): neues Projekt, Startbilder als Ausschnitte der abgenommenen Bilder
            let body = req.json?.objectValue ?? [:]
            let r = try await StudioReframe.reformat(store, id, format: body["format"]?.stringValue ?? "9:16", name: body["name"]?.stringValue ?? "",
                                                     sharpen: body["sharpen"]?.boolValue ?? true)
            return .json(["project": r.project.id, "name": r.project.name, "width": r.project.settings.width, "height": r.project.settings.height,
                          "scenes": r.scenes])
        case ("POST", "scenes") where rest.count == 3 && rest[2] == "reframe":
            let body = req.json?.objectValue ?? [:]
            let r = try await StudioReframe.again(store, id, scene: rest[1], center: body["center"]?.doubleValue, sharpen: body["sharpen"]?.boolValue ?? true)
            let p = try await store.load(id), info = p.scenes.first { $0.id == rest[1] }?.params["reframe"]?.objectValue ?? [:]
            return .json(JSONValue.object(info.merging(["scene": .string(rest[1]), "strip": .string(r.strip), "job": r.job.map(JSONValue.string) ?? .null]) { _, new in new }).any)
        case ("POST", "characters"), ("POST", "cast"):
            return try await CardRoutes.project(req, store, id, rest)
        case ("POST", "face-fix"), ("POST", "video-edit"), ("POST", "text-restore"), ("POST", "upscale"):
            // Werkzeuge am gewählten Take einer Szene (wie unter Windows)
            guard let made = try await StudioVideoTools.handle(store, id, rest[0], req.json?.objectValue ?? [:]) else { return .error(404, rest[0]) }
            return .json(made)
        case ("POST", "still"):
            // Standbild eines Clips an der Stelle `at` (Ticks) ins Material (seit 1.1.0, wie unter Windows)
            let body = req.json?.objectValue ?? [:]
            let clipID = body["clip_id"]?.stringValue ?? ""
            let p = try await store.load(id)
            guard let clip = p.clips.first(where: { $0.id == clipID }),
                  let asset = await AssetStore.shared.get(clip.assetID) else {
                return .error(404, t("Clip nicht gefunden: \(clipID)", "Clip not found: \(clipID)"))
            }
            let at = body["at"]?.intValue ?? clip.start
            let seconds = (Double(clip.inPoint) + Double(max(0, at - clip.start)) * clip.speed) / Double(Studio.ticksPerSecond)
            let image = try await FaceFix.frame(AssetStore.shared.fileURL(asset.filename), seconds: seconds)
            let name = asset.prompt.isEmpty ? asset.filename : String(asset.prompt.prefix(40))
            let still = try await AssetStore.shared.addStudioImage(
                png: try ImageFiles.pngData(image),
                label: t("Bild bei \(String(format: "%.2f", seconds)) s von \(name)",
                         "Frame at \(String(format: "%.2f", seconds)) s of \(name)"),
                meta: ["studio_still_of": .string(clip.assetID), "media_s": .double((seconds * 10000).rounded() / 10000),
                       "studio_project": .string(id)])
            return .json(still.json)
        case ("POST", "cancel"):
            return .json(try await StudioGenerator.shared.cancel(store, id).any)
        case ("POST", "estimate"):
            // Geschätzte Rechenzeit je Szene wie unter Windows (seit Mac 1.0), aus derselben Anfrage wie beim Erzeugen;
            // ohne scene_ids alle Szenen ohne Take
            let ids = req.json?["scene_ids"]?.arrayValue?.compactMap(\.stringValue)
            let p = try await StudioGenerator.shared.refresh(store, id)
            let scenes = await StudioGenerator.estimateScenes(p, ids, store.env)
            return .json(["scenes": scenes.mapValues(\.json.any)])
        case ("POST", "export"):
            let preset = req.json?["preset"]?.stringValue ?? "youtube-1080p"
            guard StudioRender.preset(preset) != nil else {
                return .error(422, t("Unbekannte Vorlage: \(preset)", "Unknown preset: \(preset)"))
            }
            let p = try await store.load(id)
            guard !p.clips.isEmpty else {
                return .error(422, t("Der Schnitt ist leer: erst Szenen übernehmen oder Clips anlegen.",
                                     "The edit is empty: conform scenes or add clips first."))
            }
            var fit: StudioRender.Fit?
            if let wish = req.json?["fit"]?.stringValue, !wish.isEmpty {
                fit = StudioRender.Fit(rawValue: wish)
                if fit == nil { return .error(422, t("Unbekannte Art einzupassen: \(wish)", "Unknown fit: \(wish)")) }
            }
            return .json(await JobQueue.shared.submitStudioExport(StudioExportRequest(projectID: id, preset: preset, fit: fit)).json)
        case ("GET", "package") where rest.count == 2 && rest[1] == "info":
            let p = try await store.load(id)
            let info = StudioPackage.info(p)
            return .json(["name": p.name, "files": info.files, "bytes": info.bytes, "master_bytes": info.masterBytes])
        case ("GET", "package"):
            let p = try await store.load(id)
            let out = FileManager.default.temporaryDirectory.appendingPathComponent("\(p.id)-\(Int(Date().timeIntervalSince1970)).zip")
            do {
                try StudioPackage.build(p, masters: ["1", "true"].contains(req.query["masters"]?.lowercased() ?? ""), to: out)
            } catch {
                try? FileManager.default.removeItem(at: out)
                throw error
            }
            // Gestreamt (seit 0.5.9): Ein Paket mit Videos hat schnell einige GB und lag vorher zweimal im Speicher.
            // Die Teildatei löscht der Server, sobald er sie geöffnet hat. Dateiname wie unter Windows (FileResponse).
            let size = ((try? FileManager.default.attributesOfItem(atPath: out.path))?[.size] as? NSNumber)?.uint64Value ?? 0
            var response = HTTPResponse(status: 200, contentType: "application/zip")
            response.file = HTTPFileBody(url: out, offset: 0, length: size, removeAfterOpen: true)
            let name = "\(p.name).zip"
            let ascii = String(name.unicodeScalars.map { $0.isASCII && $0 != "\"" && $0 != "\\" && $0.value >= 32 ? Character($0) : "_" })
            // nur ASCII im Kopf: .alphanumerics ließe „ü“ stehen
            let unreserved = CharacterSet(charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
            let encoded = name.addingPercentEncoding(withAllowedCharacters: unreserved) ?? ascii
            response.extraHeaders["Content-Disposition"] = "attachment; filename=\"\(ascii)\"; filename*=UTF-8''\(encoded)"
            return response
        case ("GET", "conform"):
            // Was „Übernehmen“ täte (neue Clips, ausgetauschtes Material, Überdeckungen), ohne etwas zu ändern
            let p = try await StudioGenerator.shared.refresh(store, id)
            await StudioMediaProbe.prefetch(StudioMediaProbe.referencedAssets([:], p))
            return .json(StudioCommands.conformPlan(p, store.env).any)
        default:
            return nil
        }
    }
}
