import Foundation

/// REST der Remote-GPU wie unter Windows (/api/remote …, seit 1.12.0). Fehler tragen {"message", "code"}, der Code sagt, worum es
/// geht (auth, unreachable, setup, busy, others, asleep …).
enum RemoteRoutes {
    private static func fail(_ e: RemoteError) -> HTTPResponse {
        let status = e.code == .input ? 400 : [.unreachable, .noGPU, .noLinux].contains(e.code) ? 502 : 409
        return .json(["detail": ["message": e.text, "code": e.code.rawValue]], status: status)
    }

    static func handle(_ req: HTTPRequest, _ parts: [String]) async throws -> HTTPResponse? {
        guard parts.count >= 2, parts[0] == "api", parts[1] == "remote" else { return nil }
        do { return try await answer(req, Array(parts.dropFirst(2))) } catch let error as RemoteError { return fail(error) }
    }

    private static func ready(_ id: String) throws -> RemoteServer {
        let s = try RemoteStore.shared.get(id)
        guard s.ready else { throw RemoteError(.setup, t("Der Server ist noch nicht eingerichtet.", "The server is not set up yet.")) }
        return s
    }

    private static func driver(_ s: RemoteServer) throws {
        guard s.driverOK else {
            throw APIError(409, t("Der Grafiktreiber des Servers ist zu alt, nötig ist \(RemoteProbe.minDriver) oder neuer.",
                                  "The server's graphics driver is too old; \(RemoteProbe.minDriver) or newer is needed."))
        }
    }

    private static func answer(_ req: HTTPRequest, _ p: [String]) async throws -> HTTPResponse? {
        let body = req.json?.objectValue ?? [:]
        let state = { HTTPResponse.json(RemoteView.state()) }
        switch (req.method, p.count) {
        case ("GET", 0): return state()
        case ("POST", 0):
            let s = try await Remote.register(body)
            return .json(RemoteView.server(s))
        case ("GET", 1) where p[0] == "key": return .json(["public_key": try await RemoteKey.publicLine()])
        case ("PUT", 1) where p[0] == "active":
            let id = body["id"]?.stringValue
            if id != RemoteStore.shared.active?.id { try await RemoteCenter.compute(on: id?.isEmpty == true ? nil : id) }
            return state()
        case ("PUT", 3) where p[0] == "provider" && p[2] == "key":
            let key = body["key"]?.stringValue
            try await RemoteProvider.shared.saveKey(p[1], key)
            if !(key ?? "").isEmpty { for s in RemoteStore.shared.servers where s.provider == p[1] { try await RemoteProvider.shared.status(s.id) } }
            return state()
        case ("PATCH", 1): return .json(RemoteView.server(try await Remote.update(p[0], body)))
        case ("DELETE", 1):
            let r = try await Remote.forget(p[0], clean: ["true", "1", "yes", "on"].contains((req.query["clean"] ?? "").lowercased()))
            return .json(["ok": true, "cleaned": r.cleaned, "shared": r.shared])
        case ("POST", 2) where p[1] == "check": return .json(RemoteView.server(try await RemoteProvider.shared.check(p[0])))
        case ("POST", 2) where p[1] == "setup":
            try driver(try RemoteStore.shared.get(p[0]))
            await RemoteSetup.shared.begin(p[0])
            return state()
        case ("POST", 2) where p[1] == "keep":
            _ = try RemoteStore.shared.get(p[0])
            RemoteWatch.touch(p[0])
            return state()
        case ("GET", 2) where p[1] == "auto": return .json(try offer(p[0]))
        case ("POST", 2) where p[1] == "auto":
            try driver(try RemoteStore.shared.get(p[0]))
            try await RemoteAuto.shared.begin(p[0], models: body["models"]?.arrayValue?.compactMap(\.stringValue) ?? [], test: body["test"]?.boolValue ?? true)
            return state()
        case ("DELETE", 2) where p[1] == "auto":
            _ = try RemoteStore.shared.get(p[0])
            await RemoteAuto.shared.cancel(p[0])
            return state()
        case ("GET", 2) where p[1] == "power":
            let s = try RemoteStore.shared.get(p[0])
            if RemoteProvider.usable(s) { try await RemoteProvider.shared.status(p[0]) }
            return state()
        case ("GET", 2) where p[1] == "use":
            _ = try RemoteStore.shared.get(p[0])
            return .json(["others": await RemoteOthers.look(p[0])])
        case ("PUT", 2) where p[1] == "power":
            try await power(p[0], on: body["on"]?.boolValue ?? false, force: body["force"]?.boolValue ?? false)
            return state()
        case ("GET", 2) where p[1] == "models":
            _ = try ready(p[0])
            // Schläft er, gilt der zuletzt gesehene Stand
            if !RemoteModels.shared.isKnown(p[0]), try RemoteStore.shared.get(p[0]).asleep == nil { try await RemoteModels.shared.refresh(p[0]) }
            return .json(["models": models(p[0])])
        case ("GET", 2) where p[1] == "storage":
            _ = try ready(p[0])
            return .json(try await RemoteModels.shared.storage(p[0]).json)
        case ("DELETE", 3) where p[1] == "models":
            _ = try ready(p[0])
            return .json(["model_id": p[2], "freed_gb": try await delete(p[0], p[2])] as [String: Any])
        case ("POST", 3) where p[1] == "files" && p[2] == "delete":
            _ = try ready(p[0])
            let freed = try await RemoteModels.shared.dropLoose(p[0], body["paths"]?.arrayValue?.compactMap(\.stringValue) ?? [])
            return .json(["freed_gb": freed])
        default: return nil
        }
    }

    /// Starten oder anhalten beim Anbieter (Knopf und REST). Rechnet dort ein anderes NVAI-open, hält nur `force` an: Der Nutzer weiß dann davon.
    static func power(_ id: String, on: Bool, force: Bool = false) async throws {
        let s = try RemoteStore.shared.get(id)
        guard RemoteProvider.usable(s) else {
            throw APIError(409, t("Dafür fehlt der API-Schlüssel deines Anbieters.", "The API key of your provider is missing for this."))
        }
        if on {
            _ = try await RemoteProvider.shared.wake(id, asked: true)
            RemoteWatch.touch(id)
            _ = try await Remote.check(id)
        } else {
            guard !RemoteWatch.working(id) else {
                throw APIError(409, t("Dort rechnet oder lädt gerade noch etwas.", "Something is still computing or downloading there."))
            }
            if !force, await RemoteOthers.look(id) > 0 { throw RemoteError(.others, RemoteOthers.stopText) }
            try await RemoteProvider.shared.stop(id)
        }
    }

    /// Modell löschen, aber nicht unter einem laufenden Auftrag weg, auch nicht unter dem eines anderen Rechners
    static func delete(_ id: String, _ model: String) async throws -> Double {
        if await RemoteOthers.look(id) > 0 { throw RemoteError(.others, RemoteOthers.busyText) }
        if let job = await JobQueue.shared.openRemote().first(where: { $0.remote?.server == id && RemoteJobs.names(model, $0.params) }) {
            throw APIError(409, t("Modell wird gerade von Auftrag \(job.id) benutzt.", "Model is in use by job \(job.id)."))
        }
        return try await RemoteModels.shared.delete(id, model: model)
    }

    /// Modelle für diesen Server wie GET /api/models; solange das Rechenprogramm noch nie lief, die Angaben der App
    static func models(_ id: String) -> [[String: Any]] {
        guard let kit = RemoteKit.shared, let server = try? RemoteStore.shared.get(id) else { return [] }
        let known = Dictionary(RemoteCatalog.shared.all(id).compactMap { m in m["id"]?.stringValue.map { ($0, m) } }, uniquingKeysWith: { a, _ in a })
        return kit.models.map { row($0, on: server, known: known[$0.id]) }
    }

    static func row(_ m: RemoteKit.Model, on server: RemoteServer, known: JSONValue?) -> [String: Any] {
        var out = known?.objectValue?.mapValues(\.any) ?? ["id": m.id, "name": m.name, "kind": m.kind, "size_gb": m.sizeGB, "license": m.license,
                                                           "commercial_ok": m.commercial, "family": m.family]
        out["installed"] = RemoteModels.shared.installed(m, on: server.id)
        out["remote"] = ["id": server.id, "name": server.name]
        return out
    }

    private static func offer(_ id: String) throws -> [String: Any] {
        let o = try RemoteAuto.offer(id)
        func choice(_ c: RemoteKit.Choice) -> [String: Any] {
            let m = RemoteKit.shared?.model(c.id)
            return ["id": c.id, "name": m?.name ?? c.id, "size_gb": m?.sizeGB ?? 0, "license": m?.license ?? "", "recommended": c.recommended,
                    "installed": m.map { RemoteModels.shared.installed($0, on: id) } ?? false, "seconds": c.seconds as Any? ?? NSNull(), "note": c.note.text]
        }
        return ["tasks": o.items.map { i in
            ["task": i.id, "title": i.task.title.text, "reason": i.task.reason.text, "model": choice(i.model), "missing_gb": i.missingGB,
             "gated": i.gated, "alternatives": i.alternatives.map(choice)] as [String: Any]
        }, "suggested": o.suggested, "program_gb": o.programGB, "free_gb": o.freeGB]
    }
}

// MARK: - Erzeugen auf dem Server

extension RemoteRoutes {
    /// Auftragsart je Aufruf, wie dieser Mac sie auch für eigene Aufträge nennt
    static func kind(_ path: String, _ body: [String: JSONValue]) -> String {
        switch path {
        case "/api/generate/image": return "txt2img"
        case "/api/generate/video": return body["image_asset_id"]?.stringValue == nil ? "txt2video" : "img2video"
        case "/api/generate/audio": return "txt2audio"
        case "/api/image/restore": return "restore"
        case "/api/video/upscale": return "video_upscale"
        case "/api/video/finalize": return "video_finalize"
        default: return path.split(separator: "/").last.map { $0.replacingOccurrences(of: "-", with: "_") } ?? "txt2img"
        }
    }

    /// Was der Mac nicht selbst rechnet, der Server aber kann: Titel für die Meldung ohne Server
    static let servedOnly: [String: (de: String, en: String)] = [
        "/api/generate/video-edit": ("Im Video tauschen", "Swapping something in a video"),
        "/api/generate/character-sheet": ("Der Bogen mit Ansichten", "The sheet with views"),
        "/api/generate/greenscreen": ("Greenscreen", "Green screen"),
        "/api/generate/ripple": ("Greenscreen mit Szenenlicht", "Green screen with scene light"),
        "/api/generate/text-restore": ("Produktdruck wiederherstellen", "Restoring a product print"),
        "/api/video/upscale": ("Video hochskalieren", "Upscaling a video"),
        "/api/video/finalize": ("Den Entwurf fertig rechnen", "Finishing the draft"),
    ]

    /// Denselben Aufruf an den Server geben. Geprüft wird hier nur, was er nicht wissen kann: ob es die Dateien gibt.
    static func generate(_ server: String, _ path: String, _ given: [String: JSONValue], model: String? = nil, project: String? = nil,
                         label: [String: JSONValue] = [:]) async throws -> JobRecord {
        var body = given
        if let model { body["model_id"] = .string(model) }
        let material = body["project_id"]?.stringValue.flatMap { $0.isEmpty ? nil : $0 }
        for k in ["project_id", "ignore_busy_gpu", "server_id"] { body[k] = nil }
        for id in RemoteJobs.assetIDs(in: .object(body)) where AssetSnapshot.shared.get(id) == nil {
            throw APIError(404, t("Unbekanntes Asset: \(id)", "Unknown asset: \(id)"))
        }
        if path == "/api/generate/video-edit" || path == "/api/generate/face-fix" && body["method"]?.stringValue == "video",
           let a = body["asset_id"]?.stringValue.flatMap({ AssetSnapshot.shared.get($0) }), let fast = VideoTools.tooFast(await VideoTools.clip(a)) {
            throw APIError(422, fast)
        }
        var extra = label
        if let material { extra["project_id"] = .string(material) }
        return try await RemoteJobs.submit(server: server, path: path, kind: kind(path, body), body: body, project: project, label: extra)
    }

    /// Antwort, wenn der Aufruf auf den Server gehört; nil = dieser Mac rechnet
    static func maybe(_ req: HTTPRequest, _ tasks: [String]) async throws -> HTTPResponse? {
        let body = req.json?.objectValue ?? [:]
        let wanted = body["model_id"]?.stringValue
        guard let place = try RemoteWhere.place(model: wanted, pick: { RemotePick.model($0, tasks) }) else { return nil }
        try await APIRouter.checkProject(req.json)
        return .json(try await generate(place.server, req.path, body, model: place.model).json)
    }

    /// Aufgaben, die nur ein Server kann
    static func only(_ req: HTTPRequest) async throws -> HTTPResponse? {
        guard req.method == "POST", let title = servedOnly[req.path] else { return nil }
        let server = try RemoteWhere.anywhere(t(title.de, title.en)), body = req.json?.objectValue ?? [:]
        try await VideoTools.refuse(req.path, body)
        try await APIRouter.checkProject(req.json)
        return .json(try await generate(server, req.path, body).json)
    }
}
