import Foundation
import Security

/// API-Schlüssel des Anbieters im Schlüsselbund dieses Macs (Anmeldung, nur für diese App). Einmal gelesen, bleibt er bis zum
/// Beenden im Speicher: Das Nachsehen im Hintergrund soll nie an einer Rückfrage des Schlüsselbunds hängen.
enum RemoteSecret {
    private static let lock = NSLock(), prompts = NSLock()
    private nonisolated(unsafe) static var memory: [String: String] = [:]
    private static let service = "NVAI-open Remote-GPU" + (UserDefaults.standard.string(forKey: "supportDirectory") == nil ? "" : " (Test)")
    private static func nameKey(_ provider: String) -> String { "remoteKeyName_\(provider)" }
    /// Im Prüfstand (nachgestellter Anbieter auf diesem Mac) ist der Schlüssel keiner und liegt in den Einstellungen
    private static func benchKey(_ provider: String) -> String { "remoteKeyTest_\(provider)" }

    private static func account(_ provider: String) -> String { UserDefaults.standard.string(forKey: nameKey(provider)) ?? provider }

    private static func query(_ account: String) -> [String: Any] {
        [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service, kSecAttrAccount as String: account]
    }

    /// Liegt ein Schlüssel vor? Fragt nur nach dem Eintrag, nie nach seinem Inhalt.
    static func has(_ provider: String) -> Bool {
        if lock.withLock({ memory[provider] != nil }) { return true }
        if RemoteProvider.testing { return UserDefaults.standard.string(forKey: benchKey(provider)) != nil }
        guard UserDefaults.standard.bool(forKey: "remoteKey_\(provider)") else { return false }
        return SecItemCopyMatching(query(account(provider)) as CFDictionary, nil) == errSecSuccess
    }

    /// `ask`: Der Nutzer hat gerade geklickt, dann darf der Schlüsselbund nachfragen (etwa nach dem Sperren)
    static func read(_ provider: String, ask: Bool = false) -> String? {
        if let m = lock.withLock({ memory[provider] }) { return m }
        if RemoteProvider.testing { return UserDefaults.standard.string(forKey: benchKey(provider)) }
        guard UserDefaults.standard.bool(forKey: "remoteKey_\(provider)") else { return nil }
        let name = account(provider)
        let (status, data) = quietly(!ask) {
            var q = query(name)
            q[kSecReturnData as String] = true
            q[kSecMatchLimit as String] = kSecMatchLimitOne
            var out: CFTypeRef?
            let status = SecItemCopyMatching(q as CFDictionary, &out)
            return (status, out as? Data)
        }
        guard status == errSecSuccess, let data, let key = String(data: data, encoding: .utf8) else {
            AppLog.info("Remote GPU: the provider's key could not be read from the keychain (\(status))")
            return nil
        }
        lock.withLock { memory[provider] = key }
        return key
    }

    static func save(_ provider: String, _ key: String?) throws {
        lock.withLock { memory[provider] = key }
        if RemoteProvider.testing { return UserDefaults.standard.set(key, forKey: benchKey(provider)) }
        let old = account(provider)
        _ = quietly(true) { (SecItemDelete(query(old) as CFDictionary), nil) }
        UserDefaults.standard.set(key != nil, forKey: "remoteKey_\(provider)")
        guard let key else { return }
        var add = query(old)
        add[kSecValueData as String] = Data(key.utf8)
        add[kSecAttrLabel as String] = "NVAI-open: \(RemoteProviders.known[provider]?.name ?? provider) API"
        var status = SecItemAdd(add as CFDictionary, nil)
        if status == errSecDuplicateItem {  // ein Eintrag einer anderen Fassung, den diese nicht ändern darf
            let name = "\(provider)-\(UUID().uuidString.prefix(8))"
            UserDefaults.standard.set(name, forKey: nameKey(provider))
            add[kSecAttrAccount as String] = name
            status = SecItemAdd(add as CFDictionary, nil)
        }
        guard status == errSecSuccess else {
            AppLog.error("Remote GPU: keychain refused the key (\(status))")
            throw RemoteError(.provider, t("Der Schlüsselbund nimmt den API-Schlüssel nicht an (\(status)). Er gilt nur, bis du NVAI-open beendest.",
                                           "The keychain does not accept the API key (\(status)). It is valid only until you quit NVAI-open."))
        }
    }

    private final class Answer: @unchecked Sendable { var value: (OSStatus, Data?) = (errSecInteractionNotAllowed, nil) }

    /// Ohne Rückfrage: Ist der Schlüsselbund gesperrt, kommt ein Fehler statt eines Fensters, das nachts niemand sieht. Bleibt er
    /// trotzdem an einer Frage hängen, geht es nach ein paar Sekunden ohne ihn weiter.
    private static func quietly(_ quiet: Bool, _ body: @escaping @Sendable () -> (OSStatus, Data?)) -> (OSStatus, Data?) {
        guard quiet else { return body() }
        let answer = Answer(), done = DispatchSemaphore(value: 0)
        Thread.detachNewThread {
            prompts.withLock {
                var before: DarwinBoolean = true
                SecKeychainGetUserInteractionAllowed(&before)
                SecKeychainSetUserInteractionAllowed(false)
                answer.value = body()
                SecKeychainSetUserInteractionAllowed(before.boolValue)
            }
            done.signal()
        }
        return done.wait(timeout: .now() + 6) == .success ? answer.value : (errSecInteractionNotAllowed, nil)
    }
}

/// Den gemieteten Server beim Anbieter starten und auf Wunsch anhalten (remote_provider.py). Nur mit dem API-Schlüssel, den der Nutzer
/// selbst einträgt, und nur bei Anbietern, deren Schnittstelle wirklich geprüft ist: zurzeit Trooper.AI. NVAI-open startet damit genau
/// den angemeldeten Server, auch für einen Auftrag, und hält ihn an, wenn der Nutzer das anklickt, nie von selbst. Einfrieren gibt es hier
/// nicht (`Wanted`): Wer oft auftaut, den sperrt der Anbieter für zwölf Stunden. Es mietet nichts, kündigt nichts und fragt keine
/// Passwörter ab.
actor RemoteProvider {
    static let shared = RemoteProvider()

    static let keyPage = ["trooper": "https://www.trooper.ai/api"]
    /// Mehr als das lässt sich beim Anbieter von hier aus nicht bestellen
    enum Wanted: String { case running, stopped }

    /// So lange nimmt Trooper.AI nach dem Einfrieren keinen Start an. Nach dem Anhalten sollte es sofort gehen
    static let restMin = 15.0
    /// Lehnt er trotzdem ab, nur selten noch einmal fragen: Womöglich zählen auch abgelehnte Starts zur Grenze darunter. Weiß hier niemand, seit
    /// wann er ruht (dort von Hand eingefroren), reichen die Versuche zusammen länger als die Ruhezeit: viermal rund 4,5 min
    private static func restAskS(known: Bool) -> Double { fast ? 0.4 : known ? 120 : (restMin + 1) * 60 / 3.5 }
    private static let restTries = 4
    /// Wer einen Server dreimal in drei Stunden (oder neunmal in zwölf) auftaut, kann ihn danach zwölf Stunden lang nicht starten
    /// (Meldung von Trooper.AI: „3 frozen-to-running requests“). Darum friert NVAI-open nie ein. Hat der Nutzer es beim Anbieter getan,
    /// zählt es die Starts daraus mit und warnt; ein angehaltener Server zählt nicht.
    private static let startMax = 3, startSpanS = 3 * 3600.0, blockS = 12 * 3600.0
    private static let wakeS = 12 * 60.0
    /// So lange fährt ein Server nach dem Anhalten höchstens herunter. Bis dahin antwortet er noch, und der Anbieter nennt ihn „running“
    private static let downS = 180.0
    private static let bootTries = 8

    /// Nur für den Prüfstand anders, und dann nur auf diesem Mac selbst
    private static func api(_ provider: String) -> String? {
        guard provider == "trooper" else { return nil }
        if let test = UserDefaults.standard.string(forKey: "remoteProviderTest"), test.hasPrefix("http://127.0.0.1:") { return test }
        return "https://james.trooper.ai"
    }

    static var testing: Bool { UserDefaults.standard.string(forKey: "remoteProviderTest")?.hasPrefix("http://127.0.0.1:") ?? false }
    private static var fast: Bool { testing }

    static func supported(_ provider: String?) -> Bool { provider.map { keyPage[$0] != nil } ?? false }
    static func usable(_ s: RemoteServer) -> Bool { supported(s.provider) && RemoteSecret.has(s.provider ?? "") }

    /// Zusatz zu „Der Server antwortet nicht“, wenn NVAI-open ihn mit einem API-Schlüssel selbst starten könnte; sonst leer
    static func tip(_ s: RemoteServer) -> String {
        guard supported(s.provider), !usable(s) else { return "" }
        return t("Mit deinem API-Schlüssel startet NVAI-open ihn von selbst: Modelle, Remote-GPU, „Kosten im Griff“.",
                 "With your API key NVAI-open starts it by itself: Models, Remote GPU, “Costs under control”.")
    }

    // MARK: Die Startgrenze des Anbieters

    /// Er antwortet wieder: War er eben noch eingefroren, zählt das als Start. Gleich nach dem Anhalten von hier antwortet er noch, während er
    /// herunterfährt: Das ändert nichts, ob er wieder läuft, sagt dann der Anbieter (`status`).
    static func woke(_ s: inout RemoteServer) {
        if let a = s.asleep, a.why == "user", a.ordered == nil, Date().timeIntervalSince1970 - a.at < downS { return }
        if s.asleep?.frozen == true { countStart(&s) }
        s.asleep = nil
        s.startBlock = nil
    }

    /// Einen Start aus dem Einfrieren merken, auch einen von Hand beim Anbieter. Zwischen zweien liegt immer die Ruhezeit: Was dichter
    /// kommt, ist derselbe.
    private static func countStart(_ s: inout RemoteServer) {
        let now = Date().timeIntervalSince1970
        s.starts = s.starts.filter { now - $0 < blockS + startSpanS }
        if s.starts.last.map({ now - $0 > restMin * 40 }) ?? true { s.starts.append(now) }
        s.startBlock = nil
    }

    /// Bis wann der Anbieter den Server nicht startet: einen eingefrorenen, oder einen laufenden nach dem nächsten Einfrieren. Für einen
    /// angehaltenen gilt nur, was der Anbieter selbst schon abgelehnt hat. nil: keine Sperre bekannt
    static func blockedUntil(_ s: RemoteServer) -> Double? {
        let starts = s.asleep?.frozen == false ? [] : s.starts
        let ends = zip(starts, starts.dropFirst(startMax - 1)).filter { $1 - $0 < startSpanS }.map { $1 + blockS }
        let until = max(s.startBlock ?? 0, ends.max() ?? 0)
        return until > Date().timeIntervalSince1970 ? until : nil
    }

    /// Wie oft er in den letzten drei Stunden startete, soweit NVAI-open es mitbekam
    static func recentStarts(_ s: RemoteServer) -> Int {
        let now = Date().timeIntervalSince1970
        return s.starts.filter { now - $0 < startSpanS }.count
    }

    /// Ein Anhalten merken, auch eines von Hand beim Anbieter: Vor dem nächsten warnt die Oberfläche, es nicht zu oft zu tun. Eine Zahl
    /// nennt Trooper.AI dafür nicht, nur fürs Auftauen. Er antwortet danach noch eine Weile: Was in diese Zeit fällt, ist dasselbe Mal.
    private static func countStop(_ s: inout RemoteServer) {
        let now = Date().timeIntervalSince1970
        s.stops = s.stops.filter { now - $0 < startSpanS }
        if s.stops.last.map({ now - $0 > downS }) ?? true { s.stops.append(now) }
    }

    /// Wie oft er in den letzten drei Stunden angehalten wurde, soweit NVAI-open es mitbekam
    static func recentStops(_ s: RemoteServer) -> Int {
        let now = Date().timeIntervalSince1970
        return s.stops.filter { now - $0 < startSpanS }.count
    }

    private func limited(_ s: RemoteServer) -> RemoteError {
        let who = name(s.provider ?? ""), at = RemoteText.clock(s.startBlock ?? 0)
        return RemoteError(.limit, t(
            "\(who) startet den Server gerade nicht: Wer ihn in drei Stunden dreimal auftaut, muss danach zwölf Stunden warten, hier voraussichtlich bis \(at) Uhr. Vorher fragt NVAI-open dort nicht noch einmal. Solange rechnet dieser Mac, wenn du „Dieser Mac“ wählst.",
            "\(who) does not start the server right now: after thawing it three times within three hours you have to wait twelve hours, here probably until \(at). NVAI-open does not ask there again before that. Meanwhile this Mac computes if you choose “This Mac”."))
    }

    struct Row: Sendable {
        var ref = "", host = "", port = 0, user = "", status = "", wanted = "", alive = false, locked = false
        var priceH: Double?, frozenPct: Double?, stoppedPct: Double?
        private static let down: Set<String> = ["frozen", "stopped"]
        /// Wird beim Anbieter gerade angehalten oder eingefroren, auch wenn er noch als laufend gilt
        var ending: Bool { Self.down.contains(wanted) }
        var up: Bool { status == "running" && alive && !ending }
        var sleeps: Bool { Self.down.contains(status) }
    }

    // MARK: Schnittstelle

    private func name(_ provider: String) -> String { RemoteProviders.known[provider]?.name ?? provider }

    private func call(_ provider: String, _ path: String, _ body: [String: Any]? = nil, key given: String? = nil, ask: Bool = false) async throws -> JSONValue {
        let who = name(provider)
        guard let base = Self.api(provider), let url = URL(string: base + path) else {
            throw RemoteError(.input, t("Für diesen Anbieter gibt es keine Anbindung.", "There is no connection to this provider."))
        }
        guard let key = given ?? RemoteSecret.read(provider, ask: ask) else {
            throw RemoteError(.provider, RemoteSecret.has(provider)
                ? t("Der API-Schlüssel für \(who) ist im gesperrten Schlüsselbund. Bitte den Mac entsperren oder den Schlüssel neu eintragen.",
                    "The API key for \(who) is in the locked keychain. Please unlock the Mac or enter the key again.")
                : t("Für \(who) ist kein API-Schlüssel eingetragen.", "No API key is stored for \(who)."))
        }
        var r = URLRequest(url: url, timeoutInterval: 30)
        r.setValue("Bearer \(key)", forHTTPHeaderField: "Authorization")
        r.setValue("application/json", forHTTPHeaderField: "Accept")
        r.setValue("api-client", forHTTPHeaderField: "User-Agent")
        if let body {
            r.httpMethod = "POST"
            r.httpBody = JSON.data(body)
            r.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        var status = 0
        var json: JSONValue = .null
        for attempt in 0 ..< 3 {
            do {
                let (data, response) = try await Self.session.data(for: r)
                status = (response as? HTTPURLResponse)?.statusCode ?? 0
                json = JSON.parse(data) ?? .null
            } catch let error as URLError where error.code != .cancelled {
                if attempt == 2 { throw RemoteError(.provider, t("\(who) antwortet gerade nicht.", "\(who) is not answering right now.")) }
                try await Task.sleep(for: .seconds(2))
                continue
            }
            if status != 429 { break }
            try await Task.sleep(for: .seconds(Self.fast ? 0.3 : 5 * Double(attempt + 1)))
        }
        let why = String((json["error"]?.stringValue ?? "").prefix(160))
        if [401, 403].contains(status), !why.lowercased().contains("lock") {
            throw RemoteError(.provider, t(
                "\(who) nimmt den API-Schlüssel nicht an. Bitte neu kopieren; zum Starten und Anhalten braucht er die Berechtigung READ + WRITE.",
                "\(who) does not accept the API key. Please copy it again; to start and stop the server it needs the permission READ + WRITE."))
        }
        if why.lowercased().contains("blocked"), why.lowercased().contains("freez") {
            throw RemoteError(.limit, t("\(who) hat den Start dieses Servers gesperrt.", "\(who) has blocked starting this server."))
        }
        if why.lowercased().contains("cooldown") {
            throw RemoteError(.resting, t("\(who) nimmt für diesen Server gerade keine Änderung an.", "\(who) does not accept a change for this server right now."))
        }
        if status >= 400 || json["success"]?.boolValue == false {
            throw RemoteError(.provider, t("\(who) lehnt das ab: \(why.isEmpty ? String(status) : why)", "\(who) refused this: \(why.isEmpty ? String(status) : why)"))
        }
        return json
    }

    private static let session: URLSession = {
        let c = URLSessionConfiguration.ephemeral
        c.httpCookieStorage = nil
        c.urlCache = nil
        return URLSession(configuration: c)
    }()

    private static func number(_ v: JSONValue?) -> Double? { v?.doubleValue ?? JSONValue.number(v?.stringValue) }

    private func servers(_ provider: String, key: String? = nil, ask: Bool = false) async throws -> [Row] {
        let raw = try await call(provider, "/api/orders", key: key, ask: ask)
        let rows = raw.arrayValue ?? ["servers", "orders", "data"].lazy.compactMap { raw[$0]?.arrayValue }.first ?? []
        return rows.filter { $0.objectValue != nil && $0["current_status"]?.stringValue != "terminated" }.map { o in
            func text(_ k: String) -> String { o[k]?.stringValue ?? o[k]?.intValue.map(String.init) ?? "" }
            return Row(ref: text("serverId").isEmpty ? text("order_id") : text("serverId"), host: text("public_hostname"),
                       port: Int(Self.number(o["ssh_port"]) ?? 0), user: text("ssh_username"), status: text("current_status"),
                       wanted: text("desired_status"), alive: o["is_alive"]?.boolValue ?? ((o["is_alive"]?.intValue ?? 0) != 0),
                       locked: (o["is_locked"]?.boolValue ?? false) || (o["is_admin_locked"]?.boolValue ?? false),
                       priceH: Self.number(o["price_h"]), frozenPct: Self.number(o["frozen_price_pct"]), stoppedPct: Self.number(o["stopped_price_pct"]))
        }
    }

    /// Schlüssel prüfen und merken; leer = vergessen
    func saveKey(_ provider: String, _ given: String?) async throws {
        guard Self.supported(provider) else {
            throw RemoteError(.input, t("Für diesen Anbieter gibt es keine Anbindung.", "There is no connection to this provider."))
        }
        let key = (given ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if !key.isEmpty { _ = try await servers(provider, key: key) }  // ein falscher fällt hier auf, nicht erst beim nächsten Auftrag
        for s in RemoteStore.shared.servers where s.provider == provider {
            RemoteSnapshot.shared.setProvider(s.id, nil)
            if key.isEmpty { RemoteStore.shared.update(s.id) { $0.providerRef = nil } }
        }
        try RemoteSecret.save(provider, key.isEmpty ? nil : key)
    }

    /// Zustand beim Anbieter: running, frozen, stopped …; alive = der Rechner antwortet dort
    @discardableResult
    func status(_ id: String, ask: Bool = false) async throws -> Row {
        let server = try RemoteStore.shared.get(id)
        let provider = server.provider ?? "", who = name(provider)
        let rows = try await servers(provider, ask: ask)
        // an seiner Nummer, sonst an Adresse, Benutzer und Port
        let same = rows.filter { $0.user == server.user && $0.host.lowercased() == server.host.lowercased() }
        let row = server.providerRef.map { ref in rows.first { $0.ref == ref } } ?? same.first { $0.port == server.port } ?? (same.count == 1 ? same[0] : nil)
        guard let row else {
            throw RemoteError(.provider, t("Dieser Server steht nicht in deiner Liste bei \(who). Gehört der API-Schlüssel zum richtigen Konto?",
                                           "This server is not in your list at \(who). Does the API key belong to the right account?"))
        }
        let was = RemoteSnapshot.shared.provider(id)?.status ?? "running"
        let up = row.up
        // eben erst gestartet, auch beim Anbieter von Hand: Ab jetzt zählt die Ruhe neu, sonst käme die Erinnerung sofort
        let begun = up && (server.asleep != nil || was != "running"), thawed = begun && (server.asleep?.frozen ?? (was != "stopped"))
        if begun { RemoteWatch.touch(id) }
        var moved: [String: JSONValue] = [:]
        RemoteStore.shared.update(id) { s in
            s.providerRef = row.ref
            s.frozenPct = row.frozenPct
            s.stoppedPct = row.stoppedPct
            if let p = row.priceH, p > 0, s.priceH == nil { s.priceH = (p * 10000).rounded() / 10000; s.currency = "€" }
            if up {
                s.asleep = nil
                s.startBlock = nil
                if thawed { Self.countStart(&s) }
                if !row.host.isEmpty, row.host != s.host { moved["host"] = .string(row.host) }
                if row.port > 0, row.port != s.port { moved["port"] = .int(row.port) }
                if !row.user.isEmpty, row.user != s.user { moved["user"] = .string(row.user) }
            } else if row.sleeps, s.asleep == nil || (s.asleep?.frozen == false && row.status == "frozen") {
                // dort angehalten oder eingefroren, auch einen von hier angehaltenen (nach sechs Tagen darf der Anbieter das)
                s.asleep = .init(at: Date().timeIntervalSince1970, why: "provider", state: row.status)
                if row.status == "stopped" { Self.countStop(&s) }
            }
        }
        if !moved.isEmpty {  // neuer Port nach einem Start; der Schlüssel des Servers muss trotzdem stimmen
            AppLog.info("Remote GPU has a new address after starting: \(moved.keys.sorted().joined(separator: ", "))")
            try await Remote.update(id, moved)
        }
        let going = row.ending && row.status == "running"  // bestellt, fährt gerade herunter: gut eine Minute lang gilt er dort noch als laufend
        RemoteSnapshot.shared.setProvider(id, .init(status: going ? row.wanted : row.status, wanted: row.wanted, alive: row.alive && !going, locked: row.locked,
                                                    at: Date().timeIntervalSince1970))
        return row
    }

    private func order(_ server: RemoteServer, _ row: Row, _ wanted: Wanted) async throws {
        let provider = server.provider ?? "", who = name(provider)
        if row.locked {
            throw RemoteError(.provider, t("Der Server ist bei \(who) gegen Änderungen gesperrt. Die Sperre lässt sich dort aufheben.",
                                           "The server is locked against changes at \(who). You can remove the lock there."))
        }
        do {
            _ = try await call(provider, "/api/order-status", ["serverId": Int(row.ref) ?? 0, "desired_status": wanted.rawValue, "migration_allowed": false])
        } catch let error as RemoteError where wanted == .running && [.resting, .limit].contains(error.code) {
            if error.code == .resting { throw resting(server) }
            let now = Date().timeIntervalSince1970
            RemoteStore.shared.update(server.id) { s in if (s.startBlock ?? 0) < now { s.startBlock = Self.blockedUntil(s) ?? now + Self.blockS } }
            throw limited(try RemoteStore.shared.get(server.id))
        }
        guard wanted == .running else { return }
        RemoteStore.shared.update(server.id) { s in
            if [row.status, row.wanted].contains("frozen") { Self.countStart(&s) }
            s.asleep?.ordered = Date().timeIntervalSince1970
        }
    }

    private func resting(_ server: RemoteServer) -> RemoteError {
        let who = name(server.provider ?? ""), min = Int(Self.restMin), until = quietUntil(server)
        let at = RemoteText.clock(until), known = until > Date().timeIntervalSince1970 + 60
        return RemoteError(.resting, t("\(who) lässt den Server gerade ruhen, das dauert nach einer Änderung rund \(min) Minuten.",
                                       "\(who) lets the server rest right now; after a change that takes about \(min) minutes.")
            + (known ? t(" Ab etwa \(at) Uhr startet er wieder.", " It starts again from about \(at).") : t(" Danach startet er wieder.", " After that it starts again."))
            + t(" Ein Auftrag dorthin wartet von selbst so lange.", " A job for it waits by itself until then."))
    }

    /// Ende der Ruhezeit nach dem letzten Anhalten von hier. Tat es der Nutzer beim Anbieter, ist es unbekannt: 0
    private func quietUntil(_ server: RemoteServer) -> Double {
        guard let a = server.asleep, a.why != "provider" else { return 0 }
        return a.at + (Self.fast ? 3 : (Self.restMin + 1) * 60)
    }

    /// Den Start für einen Auftrag bestellen. Lässt der Anbieter den Server noch ruhen (üblich, wenn ihn dort jemand eben erst eingefroren
    /// hat), wartet der Auftrag und fragt nur selten und nur wenige Male nach (`restAskS`, `restTries`).
    private func startWaiting(_ server: RemoteServer, _ row: Row, _ say: @escaping RemoteHost.Say) async throws {
        let who = name(server.provider ?? ""), quiet = quietUntil(server)
        for tries in 1 ... Self.restTries + 1 {
            do { return try await order(server, row, .running) } catch let error as RemoteError {
                guard error.code == .resting, tries <= Self.restTries else { throw error }
            }
            let until = max(Date().timeIntervalSince1970 + Self.restAskS(known: quiet > 0), tries == 1 ? quiet : 0)
            while case let left = until - Date().timeIntervalSince1970, left > 0 {
                let min = tries == 1 && quiet > 0 ? Int((left / 60).rounded(.up)) : Int(Self.restMin)
                say(0, quiet > 0 && tries == 1 ? t("\(who) lässt den Server gerade ruhen, er startet in etwa \(min) min", "\(who) lets the server rest right now, it starts in about \(min) min")
                    : t("\(who) lässt den Server gerade ruhen, höchstens \(min) min", "\(who) lets the server rest right now, \(min) min at most"))
                try await Task.sleep(for: .seconds(Swift.min(20, left)))
            }
        }
    }

    // MARK: Starten und Anhalten

    /// Anhalten, nur auf Klick: Rechnen dort beenden, Verbindung schließen, beim Anbieter anhalten. Karte und Platte samt Modellen bleiben
    /// reserviert, er startet deshalb schnell wieder und kostet weiter einen Teil.
    func stop(_ id: String) async throws {
        let server = try RemoteStore.shared.get(id)
        let row = try await status(id, ask: true)
        if row.sleeps || row.ending { return }
        await RemoteHosts.shared.known(id)?.stop()
        try await order(server, row, .stopped)
        RemoteStore.shared.update(id) { s in
            Self.countStop(&s)
            s.asleep = .init(at: Date().timeIntervalSince1970, why: "user", state: "stopped")
        }
        RemoteSnapshot.shared.setProvider(id, .init(status: "stopped", wanted: "stopped", alive: false, locked: row.locked, at: Date().timeIntervalSince1970))
        await RemoteHosts.shared.known(id)?.lost()
        await RemoteLinks.shared.known(id)?.close()
        RemoteSnapshot.shared.setConnected(id, false)
        AppLog.info("Remote GPU stopped at the provider")
    }

    private func sleeping(_ s: RemoteServer, _ row: Row) -> RemoteError {
        let who = name(s.provider ?? "")
        return RemoteError(.asleep, row.wanted == "running"
            ? t("Der Server startet bei \(who) gerade, das dauert meist zwei bis drei Minuten.", "The server is starting at \(who) right now; that usually takes two to three minutes.")
            : t("Der Server läuft bei \(who) gerade nicht. „Starten“ weckt ihn, ebenso der nächste Auftrag dorthin.",
                "The server is not running at \(who) right now. “Start” wakes it, and so does the next job for it."))
    }

    /// Remote.check; antwortet der Server nicht, sagt der Anbieter, warum: angehalten, eingefroren oder unter einem neuen Port
    @discardableResult
    func check(_ id: String) async throws -> RemoteServer {
        // Angehalten: Was gilt, sagt der Anbieter. Gleich nach dem Klick antwortet der Server noch, während er herunterfährt.
        let first = try RemoteStore.shared.get(id)
        if first.asleep != nil, Self.usable(first), let row = try? await status(id, ask: true), !row.up {
            RemoteSnapshot.shared.setConnected(id, false)
            throw sleeping(first, row)
        }
        do {
            let s = try await Remote.check(id)
            RemoteSnapshot.shared.setConnected(id, true)
            return s
        } catch let error as RemoteError {
            RemoteSnapshot.shared.setConnected(id, false, error: error.text)
            let before = try RemoteStore.shared.get(id)
            guard error.code == .unreachable, Self.usable(before) else { throw error }
            let row = try await status(id, ask: true)
            let now = try RemoteStore.shared.get(id)
            if row.up, (now.host, now.port, now.user) != (before.host, before.port, before.user) {
                let s = try await Remote.check(id)
                RemoteSnapshot.shared.setConnected(id, true)
                return s
            }
            if row.status != "running" || row.ending { throw sleeping(before, row) }
            throw error
        }
    }

    /// Antwortet der Server nicht: beim Anbieter nachsehen, ihn starten und warten, bis er wieder da ist. `asked`: Der Nutzer hat
    /// „Starten“ geklickt (ruht der Server noch, sagt es die Meldung); sonst nur, wenn „von selbst starten“ an ist,
    /// und dann wartet es die Ruhezeit ab. false, wenn der Anbieter hier nicht helfen kann.
    func wake(_ id: String, say: @escaping RemoteHost.Say = { _, _ in }, asked: Bool = false) async throws -> Bool {
        let server = try RemoteStore.shared.get(id)
        guard Self.usable(server) else { return false }
        let who = name(server.provider ?? "")
        let link = await RemoteLinks.shared.link(id)
        var row = try await status(id, ask: asked)
        if row.up {
            let now = try RemoteStore.shared.get(id)
            if (now.host, now.port, now.user) == (server.host, server.port, server.user) {
                // Läuft beim Anbieter unter derselben Adresse, antwortet aber nicht: Vielleicht fährt er gerade erst hoch
                for i in 0 ..< Self.bootTries {
                    say(Double(i) / Double(Self.bootTries), t("wartet, bis der Server antwortet", "waiting for the server to answer"))
                    if i > 0 || server.asleep == nil { try await Task.sleep(for: .seconds(Self.fast ? 0.5 : 5)) }
                    do { try await link.open(); return true } catch let error as RemoteError where error.code == .unreachable {}
                }
                return false
            }
        } else if !asked, !server.autoStart {
            return false
        } else {
            // Fährt noch herunter: erst ganz anhalten lassen, dann starten
            let begun = Date()
            while row.ending, !row.sleeps, Date().timeIntervalSince(begun) < Self.downS {
                say(0, t("\(who) hält den Server gerade an, danach startet er wieder", "\(who) is stopping the server right now, then it starts again"))
                try await Task.sleep(for: .seconds(Self.fast ? 0.5 : 10))
                row = try await status(id)
            }
            if row.wanted != "running" {
                let known = try RemoteStore.shared.get(id), now = Date().timeIntervalSince1970
                if (known.startBlock ?? 0) > now { throw limited(known) }  // Der Anbieter hat schon abgelehnt und bittet zu warten: bis dahin nicht noch einmal fragen, auch nicht auf Klick
                if asked { try await order(known, row, .running) } else { try await startWaiting(known, row, say) }
            }
        }
        let begin = Date(), price = server.priceH == nil ? "" : " (\(server.money()))"
        while true {
            try Task.checkCancellation()
            let waited = Date().timeIntervalSince(begin)
            say(min(0.95, waited / 180), t("\(who) startet den Server\(price), das dauert meist zwei bis drei Minuten",
                                           "\(who) is starting the server\(price); this usually takes two to three minutes"))
            if row.up {
                do { try await link.open(); break } catch let error as RemoteError where error.code == .unreachable {}
            }
            if waited > Self.wakeS {
                let state = row.status.isEmpty ? "?" : row.status, min = Int(Self.wakeS / 60)
                throw RemoteError(.unreachable, t(
                    "\(who) hat den Server nach \(min) Minuten noch nicht gestartet (Zustand: \(state)). Sieh dort nach. Bis dahin rechnet dieser Mac, wenn du „Dieser Mac“ wählst.",
                    "\(who) has not started the server after \(min) minutes (state: \(state)). Please look there. Until then this Mac computes if you choose “This Mac”."))
            }
            try await Task.sleep(for: .seconds(Self.fast ? 0.5 : 5))
            row = try await status(id)
        }
        RemoteStore.shared.update(id) { $0.asleep = nil }
        return true
    }
}
