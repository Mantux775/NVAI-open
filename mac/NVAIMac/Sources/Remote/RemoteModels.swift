import Foundation

/// Modelle auf dem Server: was dort liegt, laden und löschen (remote_models.py). Der Server lädt die Dateien selbst von Hugging
/// Face, nicht über diesen Mac. Bei gesperrten Repos holt der Mac mit dem Token des Nutzers nur den zeitlich begrenzten Link auf
/// die Datei: Das Token verlässt den Mac nie. Eigene LoRA-Dateien gehen von hier hinüber.
final class RemoteModels: @unchecked Sendable {
    static let shared = RemoteModels()

    typealias Say = @Sendable (Double, String) -> Void

    struct Storage: Sendable, Equatable {
        struct Model: Sendable, Equatable, Identifiable { var id: String; var name: String; var kind: String; var gb: Double; var sharedGB: Double; var files: Int }
        struct Shared: Sendable, Equatable, Identifiable { var path: String; var gb: Double; var usedBy: [String]; var id: String { path } }
        struct Loose: Sendable, Equatable, Identifiable { var path: String; var gb: Double; var partial: Bool; var loading: Bool; var usedBy: [String]; var id: String { path } }
        var totalGB = 0.0, usedGB = 0.0, freeGB = 0.0, modelsGB = 0.0, programGB = 0.0, restGB = 0.0
        var models: [Model] = []
        var shared: [Shared] = []
        var loose: [Loose] = []

        var json: [String: Any] {
            ["total_gb": totalGB, "used_gb": usedGB, "free_gb": freeGB, "models_gb": modelsGB, "program_gb": programGB, "rest_gb": restGB,
             "models": models.map { ["id": $0.id, "name": $0.name, "kind": $0.kind, "gb": $0.gb, "shared_gb": $0.sharedGB, "files": $0.files] as [String: Any] },
             "shared": shared.map { ["path": $0.path, "gb": $0.gb, "used_by": $0.usedBy] as [String: Any] },
             "loose": loose.map { ["path": $0.path, "gb": $0.gb, "partial": $0.partial, "loading": $0.loading, "used_by": $0.usedBy] as [String: Any] }]
        }
    }

    private struct State { var files: [String: Int64] = [:]; var parts: [String: Int64] = [:]; var extra: [String: String] = [:] }

    private let lock = NSLock()
    private var states: [String: State] = [:]
    private var known: Set<String> = []       // seit dem Start schon nachgesehen
    private var loading: [String: Set<String>] = [:]   // Server: Dateien, die gerade geladen werden
    private var onChange: (@Sendable () -> Void)?

    func setOnChange(_ handler: @escaping @Sendable () -> Void) { lock.withLock { onChange = handler } }

    private func cache(_ id: String) -> URL { RemoteStore.folder.appendingPathComponent("modelle_\(id).json") }

    private func state(_ id: String) -> State {
        if let s = lock.withLock({ states[id] }) { return s }
        var s = State()
        if let data = try? Data(contentsOf: cache(id)), let read = try? JSONDecoder().decode([String: Int64].self, from: data) { s.files = read }
        lock.withLock { states[id] = s }
        return s
    }

    /// Dateien auf dem Server (Pfad: Größe), Stand der letzten Abfrage
    func there(_ id: String) -> [String: Int64] { state(id).files }
    func isKnown(_ id: String) -> Bool { lock.withLock { known.contains(id) } }

    /// Alle Pflichtdateien da? Zusätze (etwa das Detail-LoRA für DFR) schalten nur eine Funktion frei.
    func installed(_ model: RemoteKit.Model, on id: String) -> Bool {
        let have = there(id)
        return model.files.allSatisfy { $0.optional != nil || have[$0.path] != nil }
    }

    /// Modelle, die dort bereitliegen
    func ready(_ id: String) -> [RemoteKit.Model] {
        let have = there(id)
        guard !have.isEmpty else { return [] }
        return (RemoteKit.shared?.models ?? []).filter { m in m.files.allSatisfy { $0.optional != nil || have[$0.path] != nil } }
    }

    /// Fehlende Dateien, auch passende Zusätze
    func missing(_ model: RemoteKit.Model, on server: RemoteServer) -> [RemoteKit.File] {
        let have = there(server.id)
        return model.files.filter { have[$0.path] == nil && ($0.optional == nil || $0.fits(server)) }
    }

    func drop(_ id: String) {
        lock.withLock { states[id] = nil; known.remove(id); loading[id] = nil }
        try? FileManager.default.removeItem(at: cache(id))
    }

    // MARK: Nachsehen

    /// Neu nachsehen, was auf dem Server liegt und wie viel Platz noch ist
    @discardableResult
    func refresh(_ id: String, sizes: Bool = false) async throws -> [String: Int64] {
        let more = sizes ? try RemoteKit.script("sizes") : ""
        let out = try await RemoteLinks.shared.link(id).script(try RemoteKit.script("list") + more, timeout: 60)
        var s = State()
        for line in out.split(whereSeparator: \.isNewline) {
            guard let tab = line.lastIndex(of: "\t"), let n = Int64(line[line.index(after: tab)...].trimmingCharacters(in: .whitespaces)) else { continue }
            let name = String(line[..<tab])
            if name.hasSuffix(".part") { s.parts[name] = n } else { s.files[name] = n }
        }
        s.extra = RemoteProbe.lines(out)
        let disk = (s.extra["disk"] ?? "").split(separator: " ").compactMap { Double($0) }
        let same = lock.withLock { () -> Bool in
            let old = states[id]
            states[id] = s
            known.insert(id)
            return old?.files == s.files && old?.parts == s.parts
        }
        if disk.count == 2 {
            RemoteStore.shared.update(id) { x in
                x.diskFreeGB = (disk[1] / 1024 / 1024).rounded()
                x.diskTotalGB = ((disk[0] + disk[1]) / 1024 / 1024).rounded()
            }
        }
        if !same {
            if let data = try? JSONEncoder().encode(s.files) { try? data.write(to: cache(id), options: .atomic) }
            lock.withLock { onChange }?()
        }
        return s.files
    }

    private static func gb(_ bytes: Double) -> Double { (bytes / 1_073_741_824 * 100).rounded() / 100 }

    static func asleep(_ a: RemoteServer.Asleep) -> String {
        t("Der Server ist \(a.word). Seine Modelle bleiben dort liegen; was sie belegen, steht hier wieder, sobald er läuft.",
          "The server is \(a.word). Its models stay there; what they take up is shown here again as soon as it runs.")
    }

    /// Wie voll die Platte des Servers ist und was wie viel belegt
    func storage(_ id: String) async throws -> Storage {
        if let a = try RemoteStore.shared.get(id).asleep { throw RemoteError(.asleep, Self.asleep(a)) }
        try await refresh(id, sizes: true)
        let s = state(id)
        let busy = lock.withLock { loading[id] ?? [] }
        let disk = (s.extra["disk"] ?? "0 0").split(separator: " ").compactMap { Double($0) }
        let used = disk.first ?? 0, free = disk.count > 1 ? disk[1] : 0
        let modelBytes = Double(s.files.values.reduce(0, +) + s.parts.values.reduce(0, +))
        let ours = max(JSONValue.number(s.extra["dir_nvai-remote"]) ?? 0, (modelBytes / 1024).rounded())
        let all = RemoteKit.shared?.models ?? []
        let ready = self.ready(id)
        var users: [String: [String]] = [:]
        for m in ready { for path in Set(m.files.map(\.path)) where s.files[path] != nil { users[path, default: []].append(m.id) } }
        let names = Dictionary(all.map { ($0.id, $0.name) }, uniquingKeysWith: { a, _ in a })
        var out = Storage()
        out.totalGB = Self.gb((used + free) * 1024); out.usedGB = Self.gb(used * 1024); out.freeGB = Self.gb(free * 1024)
        out.modelsGB = Self.gb(modelBytes); out.programGB = Self.gb(max(0, ours * 1024 - modelBytes)); out.restGB = Self.gb(max(0, used - ours) * 1024)
        out.models = ready.map { m in
            let mine = Set(m.files.map(\.path)).filter { users[$0] != nil }
            let own = mine.filter { users[$0]?.count == 1 }
            func sum(_ p: Set<String>) -> Double { Self.gb(Double(p.reduce(Int64(0)) { $0 + (s.files[$1] ?? 0) })) }
            return Storage.Model(id: m.id, name: m.name, kind: m.kind, gb: sum(own), sharedGB: sum(mine.subtracting(own)), files: mine.count)
        }.sorted { ($0.gb + $0.sharedGB) > ($1.gb + $1.sharedGB) }
        out.shared = users.filter { $0.value.count > 1 }
            .map { Storage.Shared(path: $0.key, gb: Self.gb(Double(s.files[$0.key] ?? 0)), usedBy: $0.value.compactMap { names[$0] }.sorted()) }
            .sorted { $0.gb > $1.gb }
        let rest = s.files.filter { users[$0.key] == nil }.merging(s.parts) { a, _ in a }
        out.loose = rest.map { path, bytes in
            let real = path.hasSuffix(".part") ? String(path.dropLast(5)) : path
            let of = all.filter { m in m.files.contains { $0.path == real } }.map(\.name).sorted()
            return Storage.Loose(path: path, gb: Self.gb(Double(bytes)), partial: path != real, loading: busy.contains(real), usedBy: Array(of.prefix(3)))
        }.sorted { $0.gb > $1.gb }
        return out
    }

    // MARK: Löschen

    /// Dateien löschen, die kein fertig geladenes Modell braucht. Was gerade geladen wird, bleibt.
    @discardableResult
    func dropLoose(_ id: String, _ paths: [String]) async throws -> Double {
        let free = Set(try await storage(id).loose.filter { !$0.loading }.map(\.path))
        let stay = paths.filter { !free.contains($0) }.map { ($0 as NSString).lastPathComponent }
        guard stay.isEmpty else {
            throw RemoteError(.busy, t("Diese Dateien werden gebraucht oder gerade geladen: \(stay.joined(separator: ", "))",
                                       "These files are needed or being downloaded: \(stay.joined(separator: ", "))"))
        }
        return try await delete(id, paths)
    }

    /// Ein Modell löschen; was es mit einem anderen geladenen teilt, bleibt
    @discardableResult
    func delete(_ id: String, model: String) async throws -> Double {
        guard let m = RemoteKit.shared?.model(model) else { throw RemoteError(.input, t("Unbekanntes Modell: \(model)", "Unknown model: \(model)")) }
        try await refresh(id)
        let busy = lock.withLock { loading[id] ?? [] }
        let mine = Set(m.files.map(\.path))
        guard mine.isDisjoint(with: busy) else {
            throw RemoteError(.busy, t("\(m.name) wird gerade geladen.", "\(m.name) is being downloaded."))
        }
        let others = Set(ready(id).filter { $0.id != m.id }.flatMap { $0.files.map(\.path) })
        return try await delete(id, mine.subtracting(others).flatMap { [$0, $0 + ".part"] })
    }

    /// Nur bekannte Pfade, damit nie etwas anderes auf dem Server getroffen wird
    private func delete(_ id: String, _ paths: [String]) async throws -> Double {
        let s = state(id)
        let have = s.files.merging(s.parts) { a, _ in a }
        let hit = paths.filter { have[$0] != nil }
        guard !hit.isEmpty else { return 0 }
        _ = try await RemoteLinks.shared.link(id).script("cd \"$HOME/nvai-remote/models\" && rm -f -- " + hit.map(RemoteLink.quote).joined(separator: " "))
        try await refresh(id)
        return Self.gb(Double(hit.reduce(Int64(0)) { $0 + (have[$1] ?? 0) }))
    }

    // MARK: Laden

    /// Alle Dateien eines Modells auf den Server laden
    func download(_ id: String, _ model: RemoteKit.Model, say: @escaping Say) async throws {
        try await refresh(id)
        let server = try RemoteStore.shared.get(id)
        let todo = missing(model, on: server)
        let paths = Set(todo.map(\.path))
        lock.withLock { loading[id, default: []].formUnion(paths) }
        defer { lock.withLock { loading[id]?.subtract(paths) } }
        // nach Bytes statt nach Dateien: Bei LTX-2.5 stand sonst zehn Minuten lang „0 %“, weil die erste von 13 Dateien 22 GB hat
        var share: [Double] = []
        for f in todo { share.append(Double(max(1, (try? await Self.link(f))?.size ?? 1))) }
        let whole = max(1, share.reduce(0, +))
        let begun = state(id).parts.filter { paths.contains(String($0.key.dropLast(5))) }.values.reduce(0, +)
        let need = (whole - Double(begun)) / 1_073_741_824, room = try RemoteStore.shared.get(id).diskFreeGB ?? 0
        if need > room - 1 {  // vorher sagen, nicht nach 40 GB an der letzten Datei scheitern
            throw RemoteError(.setup, t(
                "Auf dem Server sind nur \(Int(room)) GB frei, nötig sind \(Int(need.rounded(.up))) GB. Unter „Remote-GPU“, „Modelle und Speicher“ Platz schaffen.",
                "Only \(Int(room)) GB are free on the server, \(Int(need.rounded(.up))) GB are needed. Make room under “Remote GPU”, “Models and storage”."))
        }
        var before = 0.0
        var failed: [String] = []
        for (i, f) in todo.enumerated() {
            try Task.checkCancellation()
            let head = "\(i + 1)/\(todo.count) \(f.name)"
            let base = before, part = share[i]
            before += part
            say(base / whole, t("\(head): startet", "\(head): starting"))
            do {
                try await fetch(id, f) { done, total in
                    let of = total > 0 ? Double(done) / Double(total) : 0
                    say(min(1, (base + part * of) / whole), String(format: "%@: %.1f / %.1f GB", head, Double(done) / 1e9, Double(total) / 1e9))
                }
            } catch is CancellationError {
                throw CancellationError()
            } catch {
                guard f.optional != nil else { throw error }
                AppLog.info("Remote GPU: extra file \(f.name) was not downloaded")
                if (error as? APIError)?.status != 403 { failed.append("\(f.name): \(error.localizedDescription)") }
            }
            try await refresh(id)
        }
        if !failed.isEmpty {
            throw RemoteError(.setup, t("Das Modell ist geladen, aber diese Zusätze nicht: ", "The model is downloaded, but these extras are not: ")
                + failed.joined(separator: "; ").prefix(600))
        }
        say(1, t("fertig", "done"))
        await RemoteCatalog.shared.refresh(id)
    }

    /// Direkter Link auf die Datei und ihre Größe. Bei gesperrten Repos ein signierter Link, der nur kurz gilt.
    static func link(_ f: RemoteKit.File) async throws -> (url: String, size: Int64) {
        if let url = f.url { return (url, 0) }
        guard let repo = f.repo, let file = f.file?.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) else { throw APIError(404, f.name) }
        let hub = Self.hub
        var at = "\(hub)/\(repo)/resolve/\(f.revision ?? "main")/\(file)"
        for _ in 0 ..< 4 {
            guard let url = URL(string: at) else { break }
            var r = URLRequest(url: url, timeoutInterval: 30)
            r.httpMethod = "HEAD"
            r.setValue("identity", forHTTPHeaderField: "Accept-Encoding")
            if at.hasPrefix(hub + "/"), let token = Settings.hfToken { r.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
            let (_, response) = try await stay.data(for: r)
            guard let h = response as? HTTPURLResponse else { break }
            let size = (h.value(forHTTPHeaderField: "X-Linked-Size") ?? h.value(forHTTPHeaderField: "Content-Length")).flatMap { Int64($0) } ?? 0
            if [401, 403].contains(h.statusCode) { throw noAccess(repo) }
            if h.statusCode == 404 { throw APIError(404, t("\(f.name) gibt es auf Hugging Face nicht mehr.", "\(f.name) no longer exists on Hugging Face.")) }
            if (300 ..< 400).contains(h.statusCode), let to = h.value(forHTTPHeaderField: "Location") {
                if to.hasPrefix("/") { at = hub + to; continue }  // innerhalb von Hugging Face weitergeleitet
                return (to, size)
            }
            guard h.statusCode == 200 else { throw APIError(h.statusCode, "Hugging Face: HTTP \(h.statusCode)") }
            return (at, size)
        }
        throw APIError(502, t("Hugging Face antwortet nicht wie erwartet.", "Hugging Face does not answer as expected."))
    }

    /// Nur für den Prüfstand anders, und dann nur auf diesem Mac selbst
    private static var hub: String {
        if let test = UserDefaults.standard.string(forKey: "remoteHubTest"), test.hasPrefix("http://127.0.0.1:") { return test }
        return "https://huggingface.co"
    }

    static func noAccess(_ repo: String) -> APIError {
        APIError(403, t("Kein Zugriff auf \(repo): Das Repo ist gesperrt. Auf https://huggingface.co/\(repo) die Lizenz annehmen (mit dem Konto, "
                        + "dessen Token unter Einstellungen steht) und erneut laden.",
                        "No access to \(repo): the repo is gated. Accept the license on https://huggingface.co/\(repo) (with the account whose token is "
                        + "in Settings) and download again."))
    }

    /// Folgt Weiterleitungen nicht: Das Token soll nur an huggingface.co gehen, und gebraucht wird der Link selbst
    private final class Stay: NSObject, URLSessionTaskDelegate {
        func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                        newRequest request: URLRequest) async -> URLRequest? { nil }
    }
    private static let stay = URLSession(configuration: .ephemeral, delegate: Stay(), delegateQueue: nil)

    private func fetch(_ id: String, _ f: RemoteKit.File, tick: @escaping @Sendable (Int64, Int64) -> Void) async throws {
        let link = await RemoteLinks.shared.link(id)
        let job = "d\(Int.random(in: 100_000_000 ... 999_999_999))"
        let q = RemoteLink.quote(f.path)
        let stop = "cd \"$HOME/nvai-remote/laden\" && kill -- -\"$(ps -o pgid= -p \"$(cat \(job).pid)\" | tr -d ' ')\" 2>/dev/null; rm -f \(job).*"
        var said = ""
        for _ in 0 ..< 4 {  // ein signierter Link gilt nur eine Weile: dann mit einem neuen dort weiter, wo er aufhörte
            let (url, total) = try await Self.link(f)
            guard try await link.script(try RemoteKit.script("fetch", ["DEST": q, "ID": job, "URL": RemoteLink.quote(url)])).contains("ok") else {
                throw RemoteError(.setup, t("Der Server nimmt keine Dateien an.", "The server does not accept files."))
            }
            let ask = try RemoteKit.script("fetch_state", ["DEST": q, "ID": job])
            var lost = 0, have: Int64 = 0, rc = ""
            while rc.isEmpty {
                do { try await Task.sleep(for: .seconds(1)) } catch {
                    _ = try? await Task.detached { try await link.script(stop, timeout: 20) }.value
                    throw CancellationError()
                }
                do {
                    let st = RemoteProbe.lines(try await link.script(ask, timeout: 30))
                    lost = 0
                    have = st["size"].flatMap { Int64($0) } ?? 0
                    said = st["log"] ?? ""
                    rc = st["rc"] ?? ""
                } catch let error as RemoteError {
                    lost += 1  // Verbindung weg (etwa der nächtliche Wechsel der eigenen IP): Der Server lädt weiter
                    if lost > 40 { throw error }
                    try await Task.sleep(for: .seconds(3))
                    continue
                }
                tick(have, total)
            }
            _ = try await link.script("rm -f \"$HOME/nvai-remote/laden/\(job)\".*")
            if rc == "0", total == 0 || have == total {
                _ = try await link.script("cd \"$HOME/nvai-remote/models\" && mv -f \(q).part \(q)")
                return
            }
            AppLog.info("Remote GPU: download of \(f.name) ended with \(rc) at \(have) of \(total) bytes")
            if total > 0, have > total { _ = try await link.script("rm -f \"$HOME/nvai-remote/models/\"\(q).part") }
            said = said.isEmpty ? rc : said
        }
        throw RemoteError(.setup, t("\(f.name) ließ sich auf dem Server nicht laden: \(said)", "\(f.name) could not be downloaded on the server: \(said)"))
    }

    /// Eigene LoRA-Datei dieses Macs auf den Server legen
    func upload(_ id: String, file: URL, to path: String, say: @escaping Say) async throws {
        let size = ((try? FileManager.default.attributesOfItem(atPath: file.path))?[.size] as? NSNumber)?.doubleValue ?? 1
        let name = file.lastPathComponent
        try await RemoteLinks.shared.link(id).send(file: file, to: "models/" + path, timeout: 6 * 3600) { done in
            say(min(1, Double(done) / size), String(format: "%@: %.1f / %.1f GB", name, Double(done) / 1e9, size / 1e9))
        }
        try await refresh(id)
    }
}
