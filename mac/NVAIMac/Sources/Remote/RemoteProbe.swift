import Foundation

/// Erkennt den Server: Linux, NVIDIA-Karte, Speicher, Platz und ob ComfyUI oder Jupyter dort offen steht (remote.probe).
enum RemoteProbe {
    static let minDriver = 580      // unter dieser Fassung startet PyTorch mit CUDA 13 nicht
    static let minVRAM = 10.0
    static let minDisk = 60.0       // ein Videomodell samt ComfyUI, PyTorch und Ablage

    struct Facts: Sendable {
        var card = RemoteServer.Card(name: "", vramMB: 0)
        var cards = 0
        var os: String?
        var home: String?
        var cpus: Int?
        var ramGB: Int?
        var diskFreeGB: Double?
        var diskTotalGB: Double?
        var uptimeS: Double?
        var driverOK = true
        var services: [RemoteServer.Service] = []
        var setup: JSONValue?

        /// In den Eintrag des Servers übernehmen
        func write(_ s: inout RemoteServer) {
            s.card = card; s.cards = cards; s.os = os; s.home = home; s.cpus = cpus; s.ramGB = ramGB
            s.diskFreeGB = diskFreeGB; s.diskTotalGB = diskTotalGB; s.uptimeS = uptimeS; s.driverOK = driverOK
            s.services = services; s.seen = Date().timeIntervalSince1970
            s.setupSignature = setup?["signature"]?.stringValue
            s.setupComfyUI = setup?["comfyui"]?.stringValue
        }
    }

    /// „name=Wert“ je Zeile
    static func lines(_ out: String) -> [String: String] {
        var d: [String: String] = [:]
        for line in out.split(whereSeparator: \.isNewline) {
            guard let eq = line.firstIndex(of: "=") else { continue }
            d[line[..<eq].trimmingCharacters(in: .whitespaces)] = line[line.index(after: eq)...].trimmingCharacters(in: .whitespaces)
        }
        return d
    }

    static func gb(kb: String?) -> Double? { JSONValue.number(kb).map { ($0 / 1024 / 1024).rounded() } }

    static func read(_ link: RemoteLink) async throws -> Facts {
        let out = try await link.raw(try RemoteKit.script("probe"), timeout: 40)
        let d = lines(out)
        guard d["kernel"] == "Linux", ["x86_64", "amd64"].contains(d["machine"] ?? "") else {
            throw RemoteError(.noLinux, t("NVAI-open rechnet auf Linux-Servern mit x86-Prozessor, am besten Ubuntu 22.04 oder 24.04.",
                                          "NVAI-open computes on Linux servers with an x86 processor, ideally Ubuntu 22.04 or 24.04."))
        }
        var cards: [RemoteServer.Card] = []
        var listen: [String] = []
        for line in out.split(whereSeparator: \.isNewline) {
            if line.hasPrefix("gpu=") {
                let p = line.dropFirst(4).split(separator: ",", omittingEmptySubsequences: false).map { $0.trimmingCharacters(in: .whitespaces) }
                if p.count >= 6, Int(p[0]) != nil, let total = Int(p[2]) {
                    cards.append(RemoteServer.Card(name: p[1], vramMB: total, computeCap: Double(p[4]), driver: p[5]))
                }
            } else if line.hasPrefix("listen=") {
                listen.append(String(line.dropFirst(7)).trimmingCharacters(in: .whitespaces))
            }
        }
        guard let card = cards.max(by: { ($0.vramMB, $0.computeCap ?? 0) < ($1.vramMB, $1.computeCap ?? 0) }) else {
            throw RemoteError(.noGPU, t("Auf dem Server antwortet keine NVIDIA-Karte (nvidia-smi). Bitte einen Server mit NVIDIA-Karte "
                                        + "und installiertem Treiber mieten.",
                                        "No NVIDIA card answers on the server (nvidia-smi). Please rent a server with an NVIDIA card and "
                                        + "an installed driver."))
        }
        var f = Facts()
        f.card = card
        f.cards = cards.count
        f.os = d["os"]
        f.home = d["home"]
        f.cpus = d["cpus"].flatMap { Int($0) }
        f.ramGB = gb(kb: d["ram_kb"]).flatMap { $0 > 0 ? Int($0) : nil }
        f.diskFreeGB = gb(kb: d["disk_kb"]) ?? 0
        f.diskTotalGB = gb(kb: d["disk_total_kb"])
        f.uptimeS = JSONValue.number(d["uptime_s"])
        f.driverOK = (Int((card.driver ?? "").prefix { $0.isNumber }) ?? 0) >= minDriver
        f.setup = d["setup"].flatMap { $0.isEmpty ? nil : JSON.parse(Data($0.utf8)) }
        f.services = await services(link, listen, own: d["own"].flatMap { Int($0) }, uid: d["uid"].flatMap { Int($0) })
        return f
    }

    /// ComfyUI und Jupyter ab Werk und bei Trooper.AI
    static let usualPorts: Set<Int> = [8188, 8888, 48079, 48080]

    /// Lauschende Anschlüsse aus /proc/net/tcp und tcp6 („Adresse:Port/Benutzer“): je Port die Adresse, unter der der Server selbst
    /// ihn erreicht, und ob er auch von außen erreichbar wäre. Mit `uid` nur die eigenen Programme und die üblichen Anschlüsse: Die
    /// Dienste des Anbieters gehen NVAI-open nichts an, und Anbieter verbieten, ihre Technik abzuklopfen.
    static func sockets(_ items: [String], uid: Int? = nil) -> [Int: (host: String, outside: Bool)] {
        var out: [Int: (host: String, outside: Bool)] = [:]
        for item in items {
            let half = item.split(separator: "/", maxSplits: 1), p = (half.first ?? "").split(separator: ":")
            guard p.count == 2, let port = Int(p[1], radix: 16), p[0].count == 8 || p[0].count == 32 else { continue }
            if let uid, half.count > 1, let owner = Int(half[1]), owner != uid, !usualPorts.contains(port) { continue }
            var bytes: [UInt8] = []
            var i = p[0].startIndex
            while i < p[0].endIndex {
                let j = p[0].index(i, offsetBy: 8)
                guard let word = UInt32(p[0][i..<j], radix: 16) else { bytes = []; break }
                bytes += [UInt8(word & 255), UInt8(word >> 8 & 255), UInt8(word >> 16 & 255), UInt8(word >> 24)]
                i = j
            }
            guard !bytes.isEmpty else { continue }
            if bytes.count == 16, bytes[..<10].allSatisfy({ $0 == 0 }), bytes[10] == 255, bytes[11] == 255 { bytes = Array(bytes[12...]) }
            let four = bytes.count == 4
            let any = bytes.allSatisfy { $0 == 0 }
            let loop = four ? bytes[0] == 127 : bytes[..<15].allSatisfy { $0 == 0 } && bytes[15] == 1
            if let old = out[port], loop || old.outside { continue }
            let host: String
            if any { host = four ? "127.0.0.1" : "::1" } else if four { host = bytes.map(String.init).joined(separator: ".") } else {
                host = stride(from: 0, to: 16, by: 2).map { String(UInt16(bytes[$0]) << 8 | UInt16(bytes[$0 + 1]), radix: 16) }.joined(separator: ":")
            }
            out[port] = (host, !loop)
        }
        return out
    }

    /// ComfyUI und Jupyter auf dem Server und wer sie erreicht. Beides bringen Anbieter oft fertig mit; Jupyter führt Befehle aus.
    /// Gefragt wird vom Server aus über den eigenen Zugang, nie von außen.
    /// Ob eine Firewall des Anbieters davor steht, sieht man vom Server aus nicht.
    static func services(_ link: RemoteLink, _ listen: [String], own: Int?, uid: Int?) async -> [RemoteServer.Service] {
        let found = sockets(listen, uid: uid).filter { $0.key != 22 }
            .sorted { ($0.value.outside ? 0 : 1, $0.key) < ($1.value.outside ? 0 : 1, $1.key) }.prefix(24)
        @Sendable func one(_ port: Int, _ host: String, _ outside: Bool) async -> RemoteServer.Service? {
            if port == own { return RemoteServer.Service(port: port, name: "ComfyUI", state: outside ? "open" : "local", own: true) }
            let (status, text) = await link.ask(host, port, "/system_stats")
            guard status != 0 else { return nil }
            var name = "", free = false
            if status == 200, text.contains("comfyui_version") {
                name = "ComfyUI"; free = true
            } else {
                let (s, api) = await link.ask(host, port, "/api/status")
                if s == 200, api.contains("\"kernels\"") {
                    name = "Jupyter"; free = true
                } else if (text + api).lowercased().contains("tornadoserver") {
                    name = "Jupyter"
                } else if (text + (await link.ask(host, port, "/login")).1).lowercased().contains("comfyui") {
                    name = "ComfyUI"
                }
            }
            guard !name.isEmpty else { return nil }
            return RemoteServer.Service(port: port, name: name, state: !outside ? "local" : free ? "open" : "login")
        }
        return await withTaskGroup(of: (Int, RemoteServer.Service?).self) { group in
            var out: [(Int, RemoteServer.Service)] = []
            var next = 0
            let all = Array(found)
            func add() {
                guard next < all.count else { return }
                let i = next, x = all[next]
                next += 1
                group.addTask { (i, await one(x.key, x.value.host, x.value.outside)) }
            }
            for _ in 0 ..< 6 { add() }  // je Anfrage ein eigener ssh-Prozess
            for await (i, s) in group {
                if let s { out.append((i, s)) }
                add()
            }
            return out.sorted { $0.0 < $1.0 }.map(\.1)
        }
    }
}

/// Anmelden, prüfen, ändern und abmelden (remote.register, check, update, forget)
enum Remote {
    static func newID() -> String {
        "rgpu_" + (0 ..< 4).map { _ in String(format: "%02x", UInt8.random(in: 0 ... 255)) }.joined()
    }

    /// Server anmelden: mit Passwort (einmalig) oder, wenn der Anbieter den Schlüssel schon kennt, ohne. Danach muss der eigene
    /// Schlüssel allein reichen. Ein bekannter Server (gleicher Schlüssel) wird aktualisiert, nicht doppelt angelegt.
    static func register(_ data: [String: JSONValue]) async throws -> RemoteServer {
        let want = try RemoteInput.checked(data)
        let given = data["password"]?.stringValue ?? ""
        let password = given.isEmpty ? nil : given
        let address = RemoteLink.Address(host: want.host, port: want.port, user: want.user)
        let first = RemoteLink(newID())
        let hostKey: String
        let facts: RemoteProbe.Facts
        do {
            do { hostKey = try await first.dial(address, hostKey: "", password: password) } catch let error as RemoteError where error.code == .auth {
                // Beim Kopieren kommt leicht ein Leerzeichen mit: Lehnt der Server das Passwort damit ab, einmal ohne versuchen
                let bare = given.trimmingCharacters(in: .whitespacesAndNewlines)
                guard !bare.isEmpty, bare != given else { throw error }
                hostKey = try await first.dial(address, hostKey: "", password: bare)
            }
            guard hostKey.split(separator: " ").count == 2 else { throw RemoteLink.explain("", password: false) }
            facts = try await RemoteProbe.read(first)
            if password != nil {
                let out = try await first.raw(try RemoteKit.script("install_key", try await RemoteKey.parts()))
                guard out.contains("key=ok") else {
                    throw RemoteError(.auth, t("Der Schlüssel von NVAI-open ließ sich auf dem Server nicht eintragen (~/.ssh ist gesperrt).",
                                               "The key of NVAI-open could not be added on the server (~/.ssh is locked)."))
                }
            }
            await first.close()
        } catch {
            await first.close()
            throw error
        }
        let blob = hostKey.split(separator: " ").last
        let old = RemoteStore.shared.servers.first { $0.hostKey.split(separator: " ").last == blob && $0.user == want.user }
        var server = old ?? RemoteServer(id: first.id, name: "", host: want.host, port: want.port, user: want.user)
        server.host = want.host; server.port = want.port; server.user = want.user; server.hostKey = hostKey
        if let p = want.provider { server.provider = p }
        if let p = want.priceH { server.priceH = p; server.currency = want.currency }
        if old == nil { server.added = Date().timeIntervalSince1970 }
        facts.write(&server)
        RemoteProvider.woke(&server)
        server.name = !want.name.isEmpty ? want.name
            : old?.name ?? RemoteProviders.label(want.provider, card: facts.card.name, taken: Set(RemoteStore.shared.servers.map(\.name)))
        let link = await RemoteLinks.shared.link(server.id)
        do {
            try await link.dial(address, hostKey: hostKey, password: nil)
        } catch let error as RemoteError where error.code == .auth && password != nil {
            throw RemoteError(.auth, t(
                "Der Server lässt nur die Anmeldung mit Passwort zu. NVAI-open braucht einen Zugang mit Schlüssel und speichert keine "
                + "Passwörter. Bitte beim Anbieter die Anmeldung mit SSH-Schlüssel einschalten.",
                "The server only allows logging in with a password. NVAI-open needs access with a key and does not store passwords. "
                + "Please turn on SSH key login at your provider."))
        }
        server.used = Date().timeIntervalSince1970
        RemoteStore.shared.put(server)
        RemoteSnapshot.shared.setConnected(server.id, true)
        AppLog.info("Remote GPU registered: \(server.card?.name ?? "?"), \(Int(server.card?.vramGB ?? 0)) GB")
        RemoteCatalog.shared.first(server.id)
        return server
    }

    /// Erreichbar? Karte, freier Platz und Laufzeit neu lesen.
    @discardableResult
    static func check(_ id: String) async throws -> RemoteServer {
        _ = try RemoteStore.shared.get(id)
        let link = await RemoteLinks.shared.link(id)
        try await link.open()
        let facts = try await RemoteProbe.read(link)
        let now = RemoteStore.shared.update(id) { s in
            facts.write(&s)
            RemoteProvider.woke(&s)
        }
        RemoteSnapshot.shared.setConnected(id, true)
        return try now ?? RemoteStore.shared.get(id)
    }

    /// Name, Preis oder nach einem Start eine neue Adresse bzw. ein neuer Port; der Schlüssel des Servers bleibt Pflicht.
    @discardableResult
    static func update(_ id: String, _ data: [String: JSONValue]) async throws -> RemoteServer {
        let old = try RemoteStore.shared.get(id)
        var merged: [String: JSONValue] = ["host": .string(old.host), "port": .int(old.port), "user": .string(old.user), "name": .string(old.name)]
        if let p = old.priceH { merged["price_h"] = .double(p) }
        if let c = old.currency { merged["currency"] = .string(c) }
        for k in ["host", "port", "user", "name", "price_h"] { if let v = data[k] { merged[k] = v } }
        let want = try RemoteInput.checked(merged)
        let changed = RemoteStore.shared.update(id) { s in
            s.host = want.host; s.port = want.port; s.user = want.user
            if !want.name.isEmpty { s.name = want.name }
            if data["price_h"] != nil { s.priceH = want.priceH; s.currency = want.currency }
            if let p = want.provider { s.provider = p }
            if let v = data["auto_start"]?.boolValue { s.autoStart = v }
            if let v = data["remind"]?.boolValue { s.remind = v }
        }
        if (want.host, want.port, want.user) != (old.host, old.port, old.user) { await RemoteLinks.shared.known(id)?.close() }
        return changed ?? old
    }

    /// Abmelden, aber nicht unter einem laufenden Auftrag weg. Modelle und Schlüssel bleiben auf dem Server: Wer ihn wieder anmeldet, macht
    /// ohne Passwort gleich weiter. `clean` (nur, wenn der Nutzer es ankreuzt) räumt vorher dort auf: alles von NVAI-open samt den Modellen und
    /// dem Schlüssel. Nutzt ihn noch ein anderer Rechner, bleibt für ihn alles liegen, und nur der Schlüssel dieses Macs geht (shared). Ist er
    /// nicht erreichbar, wird er nur hier vergessen (cleaned = false). Angehalten wird der Server damit nicht.
    static func forget(_ id: String, clean: Bool = false) async throws -> (cleaned: Bool, shared: Bool) {
        _ = try RemoteStore.shared.get(id)
        guard await !JobQueue.shared.openRemote().contains(where: { $0.remote?.server == id }) else {
            throw RemoteError(.busy, t("Gerade rechnet ein Auftrag. Danach abmelden.", "A job is computing right now. Please unregister the server afterwards."))
        }
        await RemoteAuto.shared.drop(id)
        await JobQueue.shared.endRemoteDownloads(id)
        var out = ""
        await RemoteHosts.shared.known(id)?.stop()
        if clean {
            do {
                out = try await RemoteLinks.shared.link(id).script(try RemoteKit.script("forget", try await RemoteKey.parts()), timeout: 180)
            } catch {
                AppLog.info("Remote GPU: cleaning up on the server did not work: \((error as? RemoteError)?.code.rawValue ?? error.localizedDescription)")
            }
        }
        await RemoteHosts.shared.drop(id)
        await RemoteLinks.shared.drop(id)
        RemoteStore.shared.remove(id)
        RemoteModels.shared.drop(id)
        RemoteCatalog.shared.drop(id)
        try? FileManager.default.removeItem(at: RemoteStore.folder.appendingPathComponent("known_\(id)"))
        return (out.contains("key=removed"), out.contains("shared=1"))
    }

    /// Adresse, Benutzer und Heimatordner des Servers aus Texten nehmen: Sie landen in Meldungen, Protokollen und Berichten.
    static func scrub(_ text: String, _ id: String) -> String {
        var out = text
        if let s = try? RemoteStore.shared.get(id) {
            for (value, name) in [(s.home ?? "", "~"), (s.host, "<server>"), (s.user, "<user>")] where value.count > 3 {
                out = out.replacingOccurrences(of: value, with: name)
            }
        }
        return out.replacingOccurrences(of: #"\b(?!127\.0\.0\.1\b)(?:\d{1,3}\.){3}\d{1,3}\b"#, with: "<ip>", options: .regularExpression)
    }
}
