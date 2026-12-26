import Foundation

/// Ein Auftrag für die Remote-GPU: derselbe Aufruf, den die Windows-Fassung an ihren eigenen Server stellt.
struct RemoteJobRequest: Codable, Sendable, Equatable {
    var server: String
    var path: String                 // /api/generate/image, /api/studio/<Projekt>/generate …
    var method = "POST"
    var body: JSONValue
    /// Studio-Projekt, dessen Stand vorher hinübergeht (Szenen, Figuren, Referenzen)
    var project: String?
    /// Projekt, in dessen Material das Ergebnis kommt (ohne dass der Server etwas davon weiß)
    var material: String?
    /// Nummern auf dem Server, sobald er angenommen hat. Damit findet NVAI-open das Ergebnis auch nach einem Neustart.
    var remoteIDs: [String] = []
    /// Fortsetzen eines abgebrochenen Auftrags (sein Zwischenstand liegt noch auf dem Server)
    var resume = false
    /// Was nur für diesen Lauf an Szenen des Projekts gilt, etwa das Modell des Servers: {"<Szene>": {"model_id": …}}
    var scenes: [String: JSONValue]?
    /// Dateien, die der Server schon zum Prüfen des Aufrufs braucht (der Entwurf für „⇧ Final“)
    var first: [String]?
}

/// Ein Modell, das der Server für sich lädt
struct RemoteDownloadRequest: Sendable, Equatable { var server: String; var model: String }

/// Die beiden Spuren je Server (rechnen, laden) und was sie gerade tun: für „arbeitet dort etwas?“ ohne Warten lesbar
enum RemoteLane {
    private final class Box: @unchecked Sendable {
        let lock = NSLock()
        var busy: [String: Int] = [:]
    }
    private static let box = Box()

    static func isBusy(_ server: String) -> Bool { box.lock.withLock { (box.busy[server] ?? 0) > 0 } }
    static func set(_ counts: [String: Int]) { box.lock.withLock { box.busy = counts } }
}

enum RemoteJobs {
    /// Auftrag einreihen. Er wartet in der Spur seines Servers; dieser Mac kann nebenher weiterrechnen.
    static func submit(server id: String, path: String, kind: String, body: [String: JSONValue], project: String? = nil,
                       label: [String: JSONValue] = [:], method: String = "POST", scenes: [String: JSONValue]? = nil,
                       first: [String] = []) async throws -> JobRecord {
        let server = try RemoteStore.shared.get(id)
        var params = body
        for (k, v) in label { params[k] = v }
        if let project, params["project_id"] == nil, params["studio_project"] == nil { params["studio_project"] = .string(project) }
        params["remote"] = .object(["id": .string(server.id), "name": .string(server.name), "card": .string(server.card?.name ?? "")])
        let request = RemoteJobRequest(server: id, path: path, method: method, body: .object(body), project: project,
                                       material: params["project_id"]?.stringValue, scenes: scenes, first: first.isEmpty ? nil : first)
        return await JobQueue.shared.submitRemote(request, kind: kind, params: params)
    }

    /// Eine Route des Rechenprogramms, die sofort antwortet (Schätzung, Vorschläge …)
    static func ask(_ id: String, _ method: String, _ path: String, _ body: JSONValue? = nil, timeout: Double = 120) async throws -> JSONValue {
        let host = await RemoteHosts.shared.host(id)
        try await host.ensure()
        return try await host.call(method, path, body, timeout: timeout)
    }

    // MARK: Ablauf eines Auftrags

    struct Outcome: Sendable { var assets: [String] = []; var seconds: Double?; var resumable = false; var error: String? }

    typealias Say = @Sendable (Double, String, String) -> Void     // Anteil, Stufe, Abschnitt

    /// Was die Windows-Fassung zu ihrem eigenen PC sagt, passt auf dem Server nicht
    static func clean(_ stage: String) -> String {
        var s = stage
        for part in [" (sonst lagert Windows aus)", " (otherwise Windows swaps)"] { s = s.replacingOccurrences(of: part, with: "") }
        // „Durchgang 1/2 · Schritt 3/8“ → „Durchgang 1 von 2 · Schritt 3 von 8“; englisch klein, es steht hinter „Computing · “
        s = s.replacingOccurrences(of: "(\\d+)\\s*/\\s*(\\d+)", with: t("$1 von $2", "$1 of $2"), options: .regularExpression)
        for (from, to) in [("Pass ", "pass "), ("Step ", "step "), ("Decoding the frames", "decoding the frames")] { s = s.replacingOccurrences(of: from, with: to) }
        return s
    }

    /// Nennt der Auftrag dieses Modell (samt LoRAs)?
    static func names(_ model: String, _ v: JSONValue) -> Bool {
        switch v {
        case .string(let s): return s == model
        case .array(let a): return a.contains { names(model, $0) }
        case .object(let o): return o.values.contains { names(model, $0) }
        default: return false
        }
    }

    /// Alle Asset-Nummern in einem Aufruf, egal unter welchem Namen
    static func assetIDs(in v: JSONValue) -> Set<String> {
        switch v {
        case .string(let s): return s.hasPrefix("ast_") ? [s] : []
        case .array(let a): return a.reduce(into: []) { $0.formUnion(assetIDs(in: $1)) }
        case .object(let o): return o.values.reduce(into: []) { $0.formUnion(assetIDs(in: $1)) }
        default: return []
        }
    }

    /// Nummern der Aufträge aus der Antwort: {"id"}, {"job_id"}, {"job": {…}}, {"jobs": [...]}, im Studio {"jobs": {"<Szene>": "…"}}
    static func jobIDs(in v: JSONValue) -> [String] {
        if let list = v["jobs"]?.arrayValue ?? v["jobs"]?.objectValue.map({ Array($0.values) }) {
            return list.flatMap { $0.stringValue.map { [$0] } ?? jobIDs(in: $0) }
        }
        if let j = v["job"] { return j.stringValue.map { [$0] } ?? jobIDs(in: j) }
        for k in ["job_id", "id"] { if let s = v[k]?.stringValue, s.hasPrefix("job_") { return [s] } }
        return []
    }

    static func row(_ r: AssetRecord) -> JSONValue {
        .object(["id": .string(r.id), "kind": .string(r.kind), "filename": .string(r.filename), "prompt": .string(r.prompt),
                 "model_id": .string(r.modelID), "meta": .object(r.meta.filter { !["master", "preview"].contains($0.key) }), "created_at": .double(r.createdAt)])
    }

    /// Das Projekt, wie es der Server für diesen Auftrag sehen soll: ohne die Aufträge dieses Macs, dafür mit dem, was nur für
    /// diesen Lauf an seinen Szenen gilt
    static func mirrored(_ project: JSONValue, _ scenes: [String: JSONValue]) -> JSONValue {
        guard var p = project.objectValue, let list = p["scenes"]?.arrayValue else { return project }
        p["scenes"] = .array(list.map { s in
            guard var o = s.objectValue else { return s }
            o["jobs"] = .array([])
            o["waiting_for"] = .null
            o["error"] = .null
            o["start_run"] = nil
            for (k, v) in scenes[o["id"]?.stringValue ?? ""]?.objectValue ?? [:] { o[k] = v }
            return .object(o)
        })
        return .object(p)
    }

    /// Hinüberlegen, was der Aufruf braucht, ihn stellen, zusehen, das Ergebnis holen, dort aufräumen.
    static func run(_ jobID: String, _ given: RemoteJobRequest, say: @escaping Say, note: @escaping @Sendable ([String]) async -> Void) async throws -> Outcome {
        var r = given
        let server = r.server
        let host = await RemoteHosts.shared.host(server)
        let ready: RemoteHost.Say = { f, s in say(min(0.05, f * 0.05), s, "prepare") }
        try await patiently(server, ready) { try await host.ensure(ready) }
        RemoteWatch.touch(server)
        if r.remoteIDs.isEmpty || r.resume {
            let ids: [String]
            if r.resume, let old = r.remoteIDs.first {
                ids = jobIDs(in: try await host.call("POST", "/api/jobs/\(old)/resume", .object([:])))
            } else {
                ids = try await send(host, r, say)
            }
            r.remoteIDs = ids
            await note(ids)
        }
        guard !r.remoteIDs.isEmpty else { return Outcome() }
        var out = try await watch(host, r, jobID, say)
        if out.assets.isEmpty, out.error != nil {  // der Auftrag nennt den Fehler und ob er sich fortsetzen lässt
            await tidy(host, r, keep: out.resumable ? r.remoteIDs : [])
            return out
        }
        say(0.99, t("holt das Ergebnis", "fetching the result"), "save")
        let project = r.project ?? r.material
        if r.path.hasSuffix("/start-image"), let pid = r.project, out.assets.count > 1 { out.assets = await bestFirst(host, pid, out.assets) }
        var mine: [String] = []
        for id in out.assets {
            let made = try await patiently(server, ready) { try await collect(host, id, server: server, jobID: jobID, project: project) }
            mine.append(made)
        }
        out.assets = mine
        await tidy(host, r, keep: [])
        RemoteWatch.touch(server)
        return out
    }

    /// Reißt die Verbindung ab (nächtlicher Wechsel der IP, zugeklappter Mac), rechnet der Server weiter: neu verbinden und noch
    /// einmal, bis zu 20 Minuten Laufzeit dieses Macs (Schlaf zählt nicht mit). Rechnet dort ein anderer Rechner und muss vorher das
    /// Rechenprogramm erneuert werden, wartet der Auftrag auf ihn, höchstens zwei Stunden.
    static func patiently<T: Sendable>(_ server: String, _ say: @escaping RemoteHost.Say, _ body: @Sendable () async throws -> T) async throws -> T {
        var since: Double?, waiting: Double?
        while true {
            do { return try await body() } catch let error as RemoteError where error.code == .busy {
                let now = ProcessInfo.processInfo.systemUptime
                if waiting == nil { waiting = now }
                guard now - (waiting ?? now) < RemoteOthers.patience else { throw error }
                try Task.checkCancellation()
                say(0, RemoteOthers.waitText)
                try await Task.sleep(for: .seconds(5))
            } catch let error as RemoteError where error.code == .unreachable {
                let now = ProcessInfo.processInfo.systemUptime
                if since == nil { since = now }
                // Antwortet er gar nicht erst und hilft auch der Anbieter nicht, bald aufgeben: Der Nutzer soll es sehen
                guard now - (since ?? now) < (["frozen", "stopped"].contains(RemoteSnapshot.shared.provider(server)?.status) ? 0 : 1200) else { throw error }
                try Task.checkCancellation()
                say(0, t("Verbindung zum Server unterbrochen, verbindet neu", "connection to the server interrupted, reconnecting"))
                try await Task.sleep(for: .seconds(5))
                try? await RemoteHosts.shared.host(server).ensure(say)
            }
        }
    }

    /// „Startbild erzeugen“: Welches der Bilder das bessere ist (Gesichter), hat das Studio dort schon entschieden; es steht vorn
    private static func bestFirst(_ host: RemoteHost, _ pid: String, _ ids: [String]) async -> [String] {
        guard let p = try? await host.call("GET", "/api/studio/projects/\(pid)", timeout: 60),
              let best = (p["scenes"]?.arrayValue ?? []).compactMap({ $0["start_run"]?["picked"]?.stringValue }).first(where: ids.contains)
        else { return ids }
        return [best] + ids.filter { $0 != best }
    }

    /// Dateien hinüberlegen, soweit sie dort fehlen; dazu die erste Stufe eines Entwurfs, falls dieser Mac sie noch hat
    private static func put(_ host: RemoteHost, _ ids: [(id: String, name: String?)], _ say: @escaping Say) async throws {
        let there = try await host.call("GET", "/mac/files")
        for (i, x) in ids.enumerated() {
            try Task.checkCancellation()
            guard let mine = AssetSnapshot.shared.get(x.id) else { continue }
            var files = [(mine.filename, x.name ?? mine.filename, true)]
            if let latent = mine.meta["latent"]?.stringValue { files.append((latent, latent, false)) }
            for (local, name, needed) in files {
                let file = AssetStore.shared.fileURL(local)
                let size = ((try? FileManager.default.attributesOfItem(atPath: file.path))?[.size] as? NSNumber)?.intValue
                guard let size else {
                    if !needed { continue }
                    throw APIError(404, t("Die Datei \(local) gibt es auf diesem Mac nicht mehr.", "The file \(local) no longer exists on this Mac."))
                }
                if there[name]?.intValue == size { continue }
                say(0.05, ids.count > 1 ? t("schickt Vorlage \(i + 1) von \(ids.count)", "sending reference \(i + 1) of \(ids.count)")
                    : t("schickt die Vorlage", "sending the reference"), "prepare")
                try await host.put(file, as: name)
            }
        }
    }

    /// Vorlagen für etwas ohne eigenen Auftrag hinlegen („Prompt ausbauen“ sieht sich das Startbild an)
    static func lay(_ host: RemoteHost, _ ids: [String]) async throws {
        let rows = ids.compactMap { AssetSnapshot.shared.get($0) }
        try await host.call("PUT", "/mac/rows", .array(rows.map(row)))
        try await put(host, rows.map { ($0.id, nil) }) { _, _, _ in }
    }

    /// Danach aufräumen, aber nicht unter einem laufenden Auftrag weg: Der räumt am Ende selbst auf
    static func tidyIdle(_ server: String) async {
        guard await JobQueue.shared.openRemote().allSatisfy({ $0.remote?.server != server }) else { return }
        let keep = await JobQueue.shared.resumableRemote(server)
        let host = await RemoteHosts.shared.host(server)
        _ = try? await host.call("POST", "/mac/wipe", .object(["keep": .array([]), "keep_jobs": .array(keep.map { .string($0) }), "keep_projects": .array([])]), timeout: 60)
    }

    private static func send(_ host: RemoteHost, _ r: RemoteJobRequest, _ say: @escaping Say) async throws -> [String] {
        say(0.05, t("bereitet den Auftrag vor", "preparing the job"), "prepare")
        var rows: [String: AssetRecord] = [:]
        func add(_ ids: some Sequence<String>) { for i in ids where rows[i] == nil { rows[i] = AssetSnapshot.shared.get(i) } }
        add(assetIDs(in: r.body))
        // was die Vorlagen selbst nennen (Startbild eines Entwurfs, der Clip davor), braucht der Server für „⇧ Final“, Anschlüsse und Prüfungen
        add(rows.values.flatMap { assetIDs(in: .object($0.meta)) })
        if let pid = r.project {
            let p = try await StudioStore.shared.load(pid)
            let data = try StudioStore.encode(p)
            guard let read = JSON.parse(data) else { throw APIError(500, pid) }
            let json = mirrored(read, r.scenes ?? [:])
            add(assetIDs(in: json))
            add(rows.values.flatMap { assetIDs(in: .object($0.meta)) })
            try await host.call("PUT", "/mac/rows", .array(rows.values.map(row)), timeout: 120)
            try await host.call("PUT", "/mac/projects/\(pid)", json, timeout: 120)
        } else if !rows.isEmpty {
            try await host.call("PUT", "/mac/rows", .array(rows.values.map(row)))
        }
        // Probelauf: Welche Dateien braucht genau dieser Aufruf? Sein Fehler (Modell fehlt, Angabe falsch) kommt gleich hier.
        func ask() async throws -> (needs: JSONValue, status: Int) {
            let got = try await host.call("POST", "/mac/needs", .object(["path": .string(r.path), "body": r.body, "method": .string(r.method)]), timeout: 180)
            return (got, got["status"]?.intValue ?? 200)
        }
        var (needs, status) = try await ask()
        // Manche Aufrufe sehen schon beim Prüfen in ihre Dateien (Länge eines Videos, der Entwurf für „⇧ Final“): erst hinlegen, noch einmal
        // („⇧ Final“ braucht dazu, woraus der Entwurf entstand: Startbild, Ton, den Clip davor)
        let finishing = r.path.hasSuffix("/finalize"), asked = assetIDs(in: r.body)
        let drafts = (r.first ?? []) + (finishing ? Array(asked) : [])
        let behind = drafts.flatMap { id in AssetSnapshot.shared.get(id).map { assetIDs(in: .object($0.meta)) } ?? [] }
        let named = Array(Set(drafts + behind + asked)), blind = status >= 400 || (needs["requests"]?.arrayValue ?? []).isEmpty
        if blind || finishing, !named.isEmpty {
            try await put(host, named.map { ($0, nil) }, say)
            if blind { (needs, status) = try await ask() }
        }
        if status >= 400 {
            throw APIError(status, needs["answer"].flatMap(RemoteHost.detail) ?? needs["answer"]?.stringValue ?? "HTTP \(status)")
        }
        try await put(host, (needs["assets"]?.arrayValue ?? []).compactMap { a in a["id"]?.stringValue.map { ($0, a["filename"]?.stringValue) } }, say)
        let answer = try await host.call(r.method, r.path, r.body, timeout: 300)
        let ids = jobIDs(in: answer)
        guard !ids.isEmpty else {
            // Das Studio nennt den Grund je Szene
            let why = (answer["errors"]?.objectValue ?? [:]).values.compactMap(\.stringValue).first
            throw APIError(why == nil ? 500 : 400, why ?? RemoteHost.detail(answer) ?? t("Der Server hat den Auftrag nicht angenommen.", "The server did not accept the job."))
        }
        return ids
    }

    /// Bis alle Aufträge fertig sind; mehrere (etwa zwei Fassungen eines Startbilds) zählen zu gleichen Teilen
    private static func watch(_ host: RemoteHost, _ r: RemoteJobRequest, _ jobID: String, _ say: @escaping Say) async throws -> Outcome {
        var out = Outcome()
        var seconds = 0.0
        let ready: RemoteHost.Say = { f, s in say(0, s, "run") }
        for (i, id) in r.remoteIDs.enumerated() {
            var last = ""
            while true {
                let job: JSONValue
                do {
                    job = try await patiently(r.server, ready) { try await host.call("GET", "/api/jobs/\(id)", timeout: 30) }
                } catch let error as APIError where error.status == 404 {
                    throw APIError(404, t("Der Server kennt diesen Auftrag nicht mehr. Bitte noch einmal starten.",
                                          "The server no longer knows this job. Please start it again."))
                }
                if Task.isCancelled {
                    _ = try? await Task.detached { try await host.call("POST", "/api/jobs/\(id)/cancel", .object([:])) }.value
                    for later in r.remoteIDs.dropFirst(i + 1) { _ = try? await Task.detached { try await host.call("POST", "/api/jobs/\(later)/cancel", .object([:])) }.value }
                    await Task.detached { await tidy(host, r, keep: []) }.value
                    throw CancellationError()
                }
                let state = job["status"]?.stringValue ?? "", stage = clean(job["stage"]?.stringValue ?? "")
                RemoteWatch.touch(r.server)
                if ["done", "error", "cancelled"].contains(state) {
                    out.assets += (job["asset_ids"]?.arrayValue ?? []).compactMap(\.stringValue)
                    if let a = job["started_at"]?.doubleValue, let b = job["finished_at"]?.doubleValue { seconds += b - a }
                    if state != "done" {
                        out.error = job["error"]?.stringValue ?? t("Der Auftrag wurde auf dem Server abgebrochen.", "The job was cancelled on the server.")
                        out.resumable = !(job["resume"]?.isNull ?? true)
                    }
                    break
                }
                let part = (Double(i) + (job["progress"]?.doubleValue ?? 0)) / Double(r.remoteIDs.count)
                let phase = job["phase"]?.stringValue ?? "run"
                if stage != last { last = stage }
                say(0.05 + part * 0.93, stage, state == "queued" || stage == RemoteOthers.waitText ? "prepare" : phase.isEmpty ? "run" : phase)
                try? await Task.sleep(for: .milliseconds(700))
            }
        }
        out.seconds = (seconds * 10).rounded() / 10
        return out
    }

    /// Ein Ergebnis in die Ablage holen, mit derselben Nummer wie auf dem Server
    private static func collect(_ host: RemoteHost, _ id: String, server: String, jobID: String, project: String?) async throws -> String {
        let a = try await host.call("GET", "/api/assets/\(id)")
        guard let name = a["filename"]?.stringValue else { throw APIError(404, id) }
        let s = try RemoteStore.shared.get(server)
        var meta = a["meta"]?.objectValue ?? [:]
        meta["remote_gpu"] = .string(s.card?.name ?? "")
        meta["remote_server"] = .string(s.name)
        let master = meta["master"]?.stringValue, latent = meta["latent"]?.stringValue, track = meta["print_track"]?.stringValue
        for k in ["master", "preview", "latent", "print_track"] { meta[k] = nil }
        if let project, meta["studio_project"] == nil { meta["studio_project"] = .string(project) }
        let ext = (name as NSString).pathExtension.lowercased()
        let temp = FileManager.default.temporaryDirectory.appendingPathComponent("nvai-\(id).\(ext)")
        func path(_ s: String) -> String {
            "/files/" + s.split(separator: "/").map { $0.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? String($0) }.joined(separator: "/")
        }
        try await host.fetch(path(name), to: temp)
        var copy: URL?
        if master != nil, project != nil, Settings.keepLossless {  // verlustfreie Kopie für den Export des Studios
            let file = FileManager.default.temporaryDirectory.appendingPathComponent("nvai-\(id)-master.mov")
            do { try await host.fetch("/mac/prores/\(id)", to: file); copy = file } catch let error as APIError {
                AppLog.info("Remote GPU: no lossless copy of \(id): \(error.detail.prefix(200))")
            }
        }
        var stage: URL?
        if let latent {  // erste Stufe eines Entwurfs (wenige MB): Daraus rechnet „⇧ Final“ weiter, statt von vorn
            let file = FileManager.default.temporaryDirectory.appendingPathComponent("nvai-\(id)-latent.safetensors")
            if (try? await host.fetch(path(latent), to: file)) != nil { stage = file }
        }
        let kind = a["kind"]?.stringValue ?? (["mp4", "mov", "webm"].contains(ext) ? "video" : "image")
        let made = try await AssetStore.shared.addRemote(id: id, file: temp, ext: ext, kind: kind, jobID: jobID, prompt: a["prompt"]?.stringValue ?? "",
                                                         modelID: a["model_id"]?.stringValue ?? "", meta: meta, master: copy, latent: stage)
        // Am Entwurf steht, welcher Clip daraus geworden ist: Er gilt dann nicht mehr als offen
        if let from = meta["finalized_from"]?.stringValue { await AssetStore.shared.note(from, ["final_asset_id": .string(made.id)]) }
        // „Verfolgung ansehen“ nach „Druck wiederherstellen“: ohne sie fehlt nur dieser Link
        if let track {
            let file = FileManager.default.temporaryDirectory.appendingPathComponent("nvai-\(UUID().uuidString).mp4")
            defer { try? FileManager.default.removeItem(at: file) }
            do {
                try await host.fetch(path(track), to: file)
                try await AssetStore.shared.attach(made.id, key: "print_track", file: file)
            } catch is CancellationError { throw CancellationError() } catch {}
        }
        return made.id
    }

    /// Auf dem Server löschen, was von der Arbeit des Nutzers dort liegt; ein fortsetzbarer Auftrag behält seinen Zwischenstand
    private static func tidy(_ host: RemoteHost, _ r: RemoteJobRequest, keep: [String]) async {
        let more = await JobQueue.shared.resumableRemote(r.server)
        _ = try? await host.call("POST", "/mac/wipe", .object(["keep": .array([]), "keep_jobs": .array((keep + more).map { .string($0) }), "keep_projects": .array([])]), timeout: 60)
    }
}

/// Unfertige Aufträge der Server über einen Neustart retten: Der Server rechnet weiter, das Ergebnis holt NVAI-open beim nächsten
/// Start ab. Prompts stehen damit nur auf diesem Mac, im Ordner der App.
enum RemoteJobsFile {
    struct Entry: Codable { var id: String; var kind: String; var params: JSONValue; var lang: String; var created: Double; var request: RemoteJobRequest }

    private static var url: URL { RemoteStore.folder.appendingPathComponent("auftraege.json") }

    static func write(_ jobs: [JobRecord]) {
        let list = jobs.compactMap { j -> Entry? in
            guard let r = j.remote, !j.isFinished else { return nil }
            return Entry(id: j.id, kind: j.kind, params: j.params, lang: j.lang.rawValue, created: j.createdAt, request: r)
        }
        if list.isEmpty { try? FileManager.default.removeItem(at: url); return }
        guard let data = try? JSONEncoder().encode(list) else { return }
        try? FileManager.default.createDirectory(at: RemoteStore.folder, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        try? data.write(to: url, options: .atomic)
    }

    static func read() -> [Entry] {
        guard let data = try? Data(contentsOf: url) else { return [] }
        return (try? JSONDecoder().decode([Entry].self, from: data)) ?? []
    }
}
