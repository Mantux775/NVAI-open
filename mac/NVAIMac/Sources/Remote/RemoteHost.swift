import Foundation

/// Das Rechenprogramm auf dem Server und die Verbindung dorthin.
///
/// Auf dem Server läuft derselbe Python-Teil, den die Windows-Fassung auf dem eigenen PC nutzt: Er baut die Abläufe für ComfyUI,
/// rechnet und legt das Ergebnis dort ab. Er lauscht nur auf 127.0.0.1 des Servers und verlangt einen Schlüssel, den er bei jedem
/// Start neu bekommt; erreichbar ist er allein durch die SSH-Verbindung dieses Macs. Was ein Auftrag dorthin legt, wird danach
/// gelöscht (`wipe`).
actor RemoteHost {
    typealias Say = @Sendable (Double, String) -> Void

    let id: String
    private var base: URL?
    private var key = ""
    private var ensuring: Task<Void, Error>?
    private var started = 0.0
    /// Seit wann ComfyUI dort schweigt und wann das zuletzt auffiel
    private var silent: (since: Double, last: Double)?

    init(_ id: String) { self.id = id }

    private static let session: URLSession = {
        let c = URLSessionConfiguration.ephemeral
        c.timeoutIntervalForRequest = 120
        c.timeoutIntervalForResource = 3 * 3600
        c.httpMaximumConnectionsPerHost = 6
        c.connectionProxyDictionary = [:]
        return URLSession(configuration: c)
    }()

    var connected: Bool { base != nil }

    // MARK: Bereitmachen

    /// Verbinden, bei Bedarf den Server wecken und einrichten, das Rechenprogramm erneuern und starten. Antwortet es schon, ist
    /// nichts zu tun.
    func ensure(_ say: @escaping Say = { _, _ in }) async throws {
        if let ensuring { return try await ensuring.value }  // zuerst: `base` steht darin auch vor dem Erneuern schon einmal fest
        if base != nil, await answers() { return }
        if let ensuring { return try await ensuring.value }
        let lang = Lang.current
        let task = Task { try await Lang.$request.withValue(lang) { try await self.prepare(say) } }
        ensuring = task
        defer { ensuring = nil }
        try await withTaskCancellationHandler { try await task.value } onCancel: { task.cancel() }
    }

    private func answers() async -> Bool {
        guard let x = try? await raw("GET", "/mac/stand", timeout: 8), x.status == 200 else { return false }
        return true
    }

    /// Verbindung öffnen; antwortet der Server nicht oder ist er angehalten, sieht NVAI-open beim Anbieter nach und startet ihn, wenn es das darf
    func reach(_ say: @escaping Say = { _, _ in }) async throws {
        let link = await RemoteLinks.shared.link(id), s = try RemoteStore.shared.get(id)
        do {
            // Gleich nach dem Anhalten antwortet er noch, während er herunterfährt: dorthin nichts mehr schicken
            if let a = s.asleep, RemoteProvider.usable(s) {
                throw RemoteError(.unreachable, t("Der Server ist \(a.word). „Starten“ unter „Modelle“, Remote-GPU, „Kosten im Griff“ weckt ihn.",
                                                  "The server is \(a.word). “Start” under “Models”, Remote GPU, “Costs under control” wakes it."))
            }
            try await link.open()
        } catch let error as RemoteError where error.code == .unreachable {
            RemoteSnapshot.shared.setConnected(id, false, error: error.text)
            do {
                guard try await RemoteProvider.shared.wake(id, say: say) else {
                    throw RemoteError(.unreachable, [error.text, RemoteProvider.tip(try RemoteStore.shared.get(id))].filter { !$0.isEmpty }.joined(separator: " "))
                }
            } catch let refused as RemoteError where refused.code == .provider && s.asleep != nil {
                // Der Anbieter gibt keine Auskunft (Schlüssel abgelaufen, keine Leitung). Hat ihn der Nutzer dort von Hand gestartet, geht es trotzdem
                do { try await link.open() } catch { throw refused }
                RemoteStore.shared.update(id) { RemoteProvider.woke(&$0) }
            }
        } catch {
            RemoteSnapshot.shared.setConnected(id, false, error: (error as? RemoteError)?.text)
            throw error
        }
        RemoteSnapshot.shared.setConnected(id, true)
    }

    private func prepare(_ say: @escaping Say) async throws {
        base = nil
        RemoteWatch.touch(id)
        let kit = try RemoteKit.get()
        if await !(RemoteLinks.shared.link(id).alive) { say(0, t("verbindet", "connecting")) }
        try await reach(say)
        if try !RemoteStore.shared.get(id).ready {
            // nach einem Update von NVAI-open: ComfyUI und Pakete auf denselben Stand bringen, geladen wird nur, was fehlt
            try await RemoteSetup.shared.install(id, say: say)
        }
        let link = await RemoteLinks.shared.link(id)
        var state = RemoteProbe.lines(try await link.script(try RemoteKit.script("app_state")))
        let running = !(state["pid"] ?? "").isEmpty
        if state["app"] != kit.appSignature || (running && state["runs"] != kit.appSignature) {
            if running {
                // Ein älteres Rechenprogramm rechnet vielleicht noch an einem Auftrag, dessen Ergebnis dieser Mac abholt
                try await attach(state)
                if let x = try? await call("GET", "/mac/stand"), (x["running"]?.intValue ?? 0) + (x["queued"]?.intValue ?? 0) > 0 { return }
                do { try await free() } catch { base = nil; throw error }  // bis 1.12.2 nähme es ComfyUI samt dem Lauf eines anderen mit
                base = nil
                _ = try await link.script(try RemoteKit.script("app_stop"), timeout: 40)
            }
            if state["app"] != kit.appSignature { try await install(say) }
            state["pid"] = nil
        }
        if (state["pid"] ?? "").isEmpty { state = try await start(say) }
        try await attach(state)
        guard await answers() else {
            throw RemoteError(.setup, t("Das Rechenprogramm auf dem Server antwortet nicht.", "The program on the server does not answer."))
        }
        RemoteWatch.touch(id)
        // Eigene Lizenzen (MiniMax): Der Haken steht auf diesem Mac, ohne ihn trüge jedes Ergebnis die rote Marke
        for want in Settings.confirmedLicenses {
            guard let m = kit.models.first(where: { $0.licenseID == want }) else { continue }
            _ = try? await call("POST", "/api/models/\(m.id)/license", .object(["confirmed": .bool(true)]))
        }
        // Neue Fassung: andere Modelle und Funktionen; einmal je Start nachsehen, was es dort gibt
        let me = id
        Task { await RemoteCatalog.shared.refresh(me) }
    }

    /// Rechenprogramm ablegen oder erneuern (~20 s, 60 MB). Nicht, solange dort ein anderer Rechner rechnet.
    func install(_ say: @escaping Say = { _, _ in }) async throws {
        let kit = try RemoteKit.get()
        guard let pack = RemoteKit.url("app.tar.gz") else { throw RemoteError(.setup, "app.tar.gz") }
        try await free()
        let link = await RemoteLinks.shared.link(id)
        say(0.1, t("legt das Rechenprogramm ab", "putting the program in place"))
        try await link.send(file: pack, to: "app/app.tar.gz")
        say(0.4, t("richtet das Rechenprogramm ein", "setting up the program"))
        let out = try await link.script(try RemoteKit.script("app_setup"), timeout: 600)
        guard RemoteProbe.lines(out)["ok"] == "1" else {
            throw RemoteError(.setup, t("Das Rechenprogramm ließ sich auf dem Server nicht einrichten.", "The program could not be set up on the server.")
                + "\n\n" + Remote.scrub(String(out.trimmingCharacters(in: .whitespacesAndNewlines).suffix(1200)), id))
        }
        RemoteStore.shared.update(id) { $0.appSignature = kit.appSignature }
        say(1, t("fertig", "done"))
    }

    private func start(_ say: @escaping Say) async throws -> [String: String] {
        say(0.9, t("startet das Rechenprogramm auf dem Server", "starting the program on the server"))
        let state = RemoteProbe.lines(try await RemoteLinks.shared.link(id).script(try RemoteKit.script("app_start"), timeout: 90))
        guard (state["state"] ?? "").hasPrefix("start") else {
            throw RemoteError(.setup, t("Das Rechenprogramm startet auf dem Server nicht.", "The program does not start on the server.")
                + "\n\n" + Remote.scrub(String((state["log"] ?? "").replacingOccurrences(of: "|", with: "\n").suffix(900)), id))
        }
        started = Date().timeIntervalSince1970
        return state
    }

    /// Anschluss auf diesem Mac, der durch die SSH-Verbindung zum Rechenprogramm führt
    private func attach(_ state: [String: String]) async throws {
        guard let port = state["port"].flatMap({ Int($0) }), let key = state["key"], !key.isEmpty else {
            throw RemoteError(.setup, t("Das Rechenprogramm startet auf dem Server nicht.", "The program does not start on the server."))
        }
        let local = try Self.freePort()
        try await RemoteLinks.shared.link(id).forward(local: local, to: port)
        self.key = key
        base = URL(string: "http://127.0.0.1:\(local)")
    }

    static func freePort() throws -> Int {
        let fd = socket(AF_INET, SOCK_STREAM, 0)
        guard fd >= 0 else { throw RemoteError(.setup, "socket") }
        defer { close(fd) }
        var a = sockaddr_in()
        a.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        a.sin_family = sa_family_t(AF_INET)
        a.sin_addr.s_addr = inet_addr("127.0.0.1")
        var n = socklen_t(MemoryLayout<sockaddr_in>.size)
        let ok = withUnsafeMutablePointer(to: &a) { p in
            p.withMemoryRebound(to: sockaddr.self, capacity: 1) { bind(fd, $0, n) == 0 && getsockname(fd, $0, &n) == 0 }
        }
        guard ok else { throw RemoteError(.setup, "bind") }
        return Int(UInt16(bigEndian: a.sin_port))
    }

    // MARK: Fragen

    private func request(_ method: String, _ path: String, timeout: Double) throws -> URLRequest {
        guard let base, let url = URL(string: base.absoluteString + path) else { throw RemoteLink.explain("closed", password: false) }
        var r = URLRequest(url: url, timeoutInterval: timeout)
        r.httpMethod = method
        r.setValue(key, forHTTPHeaderField: "x-nvai-mac")
        r.setValue(RemoteStore.shared.me, forHTTPHeaderField: "x-nvai-me")
        r.setValue(Lang.current == .de ? "de" : "en", forHTTPHeaderField: "Accept-Language")
        return r
    }

    private func raw(_ method: String, _ path: String, body: Data? = nil, timeout: Double = 60) async throws -> (status: Int, data: Data) {
        var r = try request(method, path, timeout: timeout)
        if let body {
            r.httpBody = body
            r.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        do {
            let (data, response) = try await Self.session.data(for: r)
            return ((response as? HTTPURLResponse)?.statusCode ?? 0, data)
        } catch let error as URLError where error.code != .cancelled {
            throw RemoteLink.explain("lost: \(error.code.rawValue)", password: false)
        }
    }

    /// Eine Route des Rechenprogramms; Fehler (422, 409 …) kommen als APIError mit seinem Text zurück
    @discardableResult
    func call(_ method: String, _ path: String, _ body: JSONValue? = nil, timeout: Double = 60) async throws -> JSONValue {
        let x = try await raw(method, path, body: body.map { JSON.data($0.any) }, timeout: timeout)
        let json = JSON.parse(x.data) ?? .null
        guard (200 ..< 300).contains(x.status) else { throw APIError(x.status, Self.detail(json) ?? "HTTP \(x.status)") }
        return json
    }

    /// `detail` von FastAPI: Text, Objekt mit message oder die Liste der ungültigen Felder
    static func detail(_ json: JSONValue) -> String? {
        guard let d = json["detail"] else { return nil }
        if let s = d.stringValue { return s }
        if let s = d["message"]?.stringValue ?? d["detail"]?.stringValue { return s }
        if let list = d.arrayValue {
            return list.compactMap { x in
                guard let m = x["msg"]?.stringValue else { return nil }
                let place = x["loc"]?.arrayValue?.compactMap(\.stringValue).filter { $0 != "body" }.joined(separator: ".") ?? ""
                return place.isEmpty ? m : "\(place): \(m)"
            }.joined(separator: "; ")
        }
        return nil
    }

    /// Eine Datei dieses Macs hinüberlegen (Startbild, Aufnahme, Clip)
    func put(_ file: URL, as name: String) async throws {
        guard let part = name.addingPercentEncoding(withAllowedCharacters: .alphanumerics.union(CharacterSet(charactersIn: "._-"))) else {
            throw RemoteError(.setup, name)
        }
        let r = try request("PUT", "/mac/files/\(part)", timeout: 600)
        do {
            let (data, response) = try await Self.session.upload(for: r, fromFile: file)
            let status = (response as? HTTPURLResponse)?.statusCode ?? 0
            guard status == 200 else { throw APIError(status, Self.detail(JSON.parse(data) ?? .null) ?? "HTTP \(status)") }
        } catch let error as URLError where error.code != .cancelled {
            throw RemoteLink.explain("lost: \(error.code.rawValue)", password: false)
        }
    }

    /// Ein Ergebnis holen, in eine Datei neben dem Ziel; der Aufrufer verschiebt sie
    func fetch(_ path: String, to target: URL) async throws {
        let r = try request("GET", path, timeout: 600)
        do {
            let (temp, response) = try await Self.session.download(for: r)
            let status = (response as? HTTPURLResponse)?.statusCode ?? 0
            guard status == 200 else {
                let data = (try? Data(contentsOf: temp)) ?? Data()
                try? FileManager.default.removeItem(at: temp)
                throw APIError(status, Self.detail(JSON.parse(data) ?? .null) ?? "HTTP \(status)")
            }
            let want = (response as? HTTPURLResponse)?.value(forHTTPHeaderField: "Content-Length").flatMap { Int64($0) }
            let have = ((try? FileManager.default.attributesOfItem(atPath: temp.path))?[.size] as? NSNumber)?.int64Value
            if let want, let have, want != have {
                try? FileManager.default.removeItem(at: temp)
                throw RemoteLink.explain("lost: short", password: false)
            }
            try? FileManager.default.removeItem(at: target)
            try FileManager.default.moveItem(at: temp, to: target)
        } catch let error as URLError where error.code != .cancelled {
            throw RemoteLink.explain("lost: \(error.code.rawValue)", password: false)
        }
    }

    // MARK: Andere Rechner

    /// Rechnet dort gerade jemand anders? Das Rechenprogramm weiß es genau. Läuft es nicht (mehr) oder ist es älter, zählt ein Skript die
    /// Läufe in ComfyUI, dasselbe wie unter Windows.
    func use() async throws -> RemoteOthers.Use {
        if base != nil {
            do {
                let x = try await call("GET", "/mac/use", timeout: 12)
                return .init(others: x["others"]?.intValue, jobs: x["jobs"]?.intValue ?? 0, quiet: x["quiet"]?.intValue)
            } catch let error as APIError where error.status != 404 { throw error
            } catch is CancellationError { throw CancellationError()
            } catch {}  // bis 1.12.2, oder es ist nach seiner Ruhezeit von selbst zu Ende gegangen
        }
        // Der Lauf eines eigenen Auftrags, den dieser Mac dort noch abholt, zählt nicht
        let me = id
        if await JobQueue.shared.openRemote().contains(where: { $0.remote?.server == me && $0.remote?.remoteIDs.isEmpty == false }) { return .init(others: 0, plain: true) }
        let x = RemoteProbe.lines(try await RemoteLinks.shared.link(id).script(try RemoteKit.script("use"), timeout: 30))
        guard x["running"] == "1" else { return .init(others: 0, plain: true) }
        return .init(others: x["queue"].flatMap { Int($0) }, quiet: x["quiet"].flatMap { Int($0) }, plain: true)
    }

    /// Weiter erst, wenn dort niemand anders rechnet (Einrichten, Erneuern); sonst „busy“
    func free() async throws {
        if let n = try await use().others {
            silent = nil
            if n > 0 { throw RemoteError(.busy, RemoteOthers.busyText) }
            return
        }
        let now = ProcessInfo.processInfo.systemUptime
        silent = (silent.flatMap { now - $0.last < 600 ? $0.since : nil } ?? now, now)
        if now - (silent?.since ?? now) < RemoteOthers.silence { throw RemoteError(.busy, RemoteOthers.busyText) }
    }

    // MARK: Beenden

    /// Rechenprogramm dort beenden, wenn dieser Mac es benutzt hat; sonst belegte es weiter die Karte. Rechnet ein zweiter Mac damit oder
    /// sagt es gerade nichts, bleibt es an und endet nach seiner Ruhezeit. Rechnet ein PC im ComfyUI darin, endet nur das Programm; eines bis 1.12.2 nähme ComfyUI mit und bleibt deshalb auch an.
    func stop() async {
        guard base != nil, let link = await RemoteLinks.shared.known(id), await link.alive else { base = nil; return }
        guard let now = try? await use(), now.jobs == 0, !(now.plain && now.others != 0) else { base = nil; return }
        _ = try? await raw("POST", "/mac/rest", timeout: 15)
        base = nil
        _ = try? await link.script((try? RemoteKit.script("app_stop")) ?? "true", timeout: 40)
    }

    /// Verbindung gilt als weg (Anhalten, Abriss): Beim nächsten Mal neu verbinden
    func lost() { base = nil }
}

actor RemoteHosts {
    static let shared = RemoteHosts()
    private var hosts: [String: RemoteHost] = [:]

    func host(_ id: String) -> RemoteHost {
        if let h = hosts[id] { return h }
        let h = RemoteHost(id)
        hosts[id] = h
        return h
    }

    func known(_ id: String) -> RemoteHost? { hosts[id] }
    func drop(_ id: String) { hosts[id] = nil }
    var all: [RemoteHost] { Array(hosts.values) }
}
