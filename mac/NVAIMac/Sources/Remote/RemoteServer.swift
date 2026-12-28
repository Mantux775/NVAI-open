import Foundation

/// Meldung rund um die Remote-GPU für den Nutzer; der Code sagt der Oberfläche und REST, worum es geht (wie unter Windows).
struct RemoteError: LocalizedError, Sendable {
    enum Code: String, Sendable {
        case input, unreachable, auth, setup, busy, others, provider, resting, asleep, limit
        case hostKey = "host_key", noGPU = "no_gpu", noLinux = "no_linux"
    }

    let code: Code
    let text: String

    init(_ code: Code, _ text: String) { self.code = code; self.text = text }

    var errorDescription: String? { text }

    /// HTTP-Status der REST-Schnittstelle (main.py: input 422, busy 409, sonst 502)
    var status: Int {
        switch code {
        case .input: return 422
        case .busy, .others, .resting, .asleep, .limit: return 409
        default: return 502
        }
    }
}

/// Ein angemeldeter Server mit NVIDIA-Karte.
struct RemoteServer: Codable, Identifiable, Sendable, Equatable {
    struct Card: Codable, Sendable, Equatable {
        var name: String
        var vramMB: Int
        var computeCap: Double?
        var driver: String?
        var vramGB: Double { (Double(vramMB) / 1024 * 10).rounded() / 10 }
    }

    /// ComfyUI oder Jupyter des Anbieters auf dem Server und wer sie erreicht: open = ohne Anmeldung von außen, login = von
    /// außen mit Anmeldung, local = nur vom Server selbst
    struct Service: Codable, Sendable, Equatable, Identifiable {
        var port: Int
        var name: String
        var state: String
        var own: Bool = false
        var id: Int { port }
    }

    /// Er läuft beim Anbieter gerade nicht: angehalten (hier oder dort) oder dort eingefroren. NVAI-open selbst friert nie ein.
    struct Asleep: Codable, Sendable, Equatable {
        var at: Double
        var why: String             // user, provider
        var state: String?          // stopped, frozen; ohne Angabe frozen
        var ordered: Double?        // wann der Start zuletzt bestellt wurde
        var frozen: Bool { state != "stopped" }
        var word: String { frozen ? t("eingefroren", "frozen") : t("angehalten", "stopped") }
    }

    /// Einrichten mit einem Klick: was gewählt war und ob es fertig ist
    struct Auto: Codable, Sendable, Equatable {
        var models: [String]
        var test = true
        var done: Double?
        var asset: String?
        var seconds: Double?
    }

    var id: String
    var name: String
    var host: String
    var port: Int
    var user: String
    var hostKey: String = ""
    var provider: String?
    var priceH: Double?
    var currency: String?
    var added: Double = 0

    // was der Server zuletzt über sich sagte
    var card: Card?
    var cards = 1
    var os: String?
    var home: String?
    var cpus: Int?
    var ramGB: Int?
    var diskFreeGB: Double?
    var diskTotalGB: Double?
    var uptimeS: Double?
    var seen: Double = 0
    var driverOK = true
    var services: [Service] = []

    // Stand der Einrichtung
    var setupSignature: String?
    var setupComfyUI: String?
    var appSignature: String?

    // Anbieter und Kosten
    var providerRef: String?
    var frozenPct: Double?
    var stoppedPct: Double?
    var autoStart = true
    var remind: Bool?
    var asleep: Asleep?
    var used: Double = 0
    var starts: [Double] = []       // die letzten Starts beim Anbieter, auch die von Hand (seine Startgrenze)
    var startBlock: Double?         // bis dahin startet der Anbieter ihn nicht
    var stops: [Double] = []        // wann er zuletzt angehalten wurde, auch dort von Hand (Warnung vor dem nächsten Mal)

    var auto: Auto?

    init(id: String, name: String, host: String, port: Int, user: String) {
        self.id = id; self.name = name; self.host = host; self.port = port; self.user = user
    }

    /// Was in einer älteren Datei noch fehlt, bekommt seine Vorgabe: Eine neue Angabe darf keinen Server verschwinden lassen.
    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.init(id: try c.decode(String.self, forKey: .id), name: try c.decode(String.self, forKey: .name),
                  host: try c.decode(String.self, forKey: .host), port: try c.decode(Int.self, forKey: .port),
                  user: try c.decode(String.self, forKey: .user))
        func read<T: Decodable>(_ key: CodingKeys, _ into: inout T) { if let v = try? c.decodeIfPresent(T.self, forKey: key) { into = v } }
        func maybe<T: Decodable>(_ key: CodingKeys) -> T? { (try? c.decodeIfPresent(T.self, forKey: key)) ?? nil }
        read(.hostKey, &hostKey); read(.added, &added); read(.cards, &cards); read(.seen, &seen); read(.driverOK, &driverOK)
        read(.services, &services); read(.autoStart, &autoStart); read(.used, &used); read(.starts, &starts); read(.stops, &stops)
        provider = maybe(.provider); priceH = maybe(.priceH); currency = maybe(.currency); card = maybe(.card); os = maybe(.os)
        home = maybe(.home); cpus = maybe(.cpus); ramGB = maybe(.ramGB); diskFreeGB = maybe(.diskFreeGB); diskTotalGB = maybe(.diskTotalGB)
        uptimeS = maybe(.uptimeS); setupSignature = maybe(.setupSignature); setupComfyUI = maybe(.setupComfyUI)
        appSignature = maybe(.appSignature); providerRef = maybe(.providerRef); frozenPct = maybe(.frozenPct); stoppedPct = maybe(.stoppedPct)
        remind = maybe(.remind); asleep = maybe(.asleep); auto = maybe(.auto); startBlock = maybe(.startBlock)
    }

    /// ComfyUI steht dort in der Fassung, die diese App braucht. Hat ein anderer Rechner eine neuere eingerichtet, gilt sie
    /// auch: Sonst richteten sich zwei Rechner den Server gegenseitig zurück.
    var ready: Bool {
        guard let kit = RemoteKit.shared, let have = setupSignature, !have.isEmpty else { return false }
        if have == kit.signature { return true }
        guard let theirs = setupComfyUI else { return false }
        return theirs.compare(kit.comfyui, options: .numeric) == .orderedDescending
    }

    /// Eingerichtet, vielleicht noch mit dem Stand einer früheren Fassung. Er nimmt Aufträge an: Der nächste bringt ComfyUI dort
    /// erst auf den Stand dieser App (`RemoteHost.prepare`), wie unter Windows.
    var usable: Bool { RemoteKit.shared != nil && !(setupSignature ?? "").isEmpty }

    var openServices: [Service] { services.filter { $0.state == "open" } }

    var providerName: String? { provider.flatMap { RemoteProviders.known[$0]?.name } }
    var manageURL: String? { provider.flatMap { RemoteProviders.known[$0]?.manage } }

    /// „0,64 € je Stunde“ in der Sprache des Fensters
    func money(_ hours: Double = 1) -> String {
        let amount = String(format: "%.2f", (priceH ?? 0) * hours)
        let sign = currency ?? "€"
        return t("\(amount.replacingOccurrences(of: ".", with: ",")) \(sign) je Stunde", "\(sign)\(amount) per hour")
    }

    /// Betrag ohne „je Stunde“
    func amount(_ value: Double) -> String {
        let text = String(format: "%.2f", value)
        let sign = currency ?? "€"
        return t("\(text.replacingOccurrences(of: ".", with: ",")) \(sign)", "\(sign)\(text)")
    }

    /// Was knapp wird. Der Platz zählt nur vor dem Einrichten: Danach steht an jedem Modell, ob es noch passt.
    var warnings: [String] {
        var out: [String] = []
        if !driverOK, let driver = card?.driver {
            out.append(t("Der Grafiktreiber \(driver) ist zu alt, nötig ist \(RemoteProbe.minDriver) oder neuer.",
                         "The graphics driver \(driver) is too old; \(RemoteProbe.minDriver) or newer is needed."))
        }
        if let vram = card?.vramGB, vram > 0, vram < RemoteProbe.minVRAM {
            out.append(t("Mit \(Int(vram.rounded())) GB passen nur kleine Modelle.", "With \(Int(vram.rounded())) GB only small models fit."))
        }
        if !ready, let disk = diskFreeGB, disk < RemoteProbe.minDisk {
            out.append(t("Frei sind nur \(Int(disk)) GB, ein Videomodell braucht mit allem rund \(Int(RemoteProbe.minDisk)) GB.",
                         "Only \(Int(disk)) GB are free; a video model needs about \(Int(RemoteProbe.minDisk)) GB with everything."))
        }
        return out
    }
}

/// Bekannte Anbieter: Teil der Adresse und Seite zum Anhalten (remote.PROVIDERS)
enum RemoteProviders {
    struct Known: Sendable { var name: String; var part: String; var manage: String }
    static let known: [String: Known] = [
        "trooper": Known(name: "Trooper.AI", part: ".trooper.ai", manage: "https://www.trooper.ai/manage"),
        "verda": Known(name: "Verda", part: ".verda.com", manage: "https://console.verda.com/"),
        "hetzner": Known(name: "Hetzner", part: ".your-server.de", manage: "https://robot.hetzner.com/"),
        "runpod": Known(name: "RunPod", part: ".runpod.io", manage: "https://console.runpod.io/pods"),
        "vast": Known(name: "Vast.ai", part: ".vast.ai", manage: "https://cloud.vast.ai/instances/"),
    ]

    static func of(host: String) -> String? {
        let h = "." + host.lowercased()
        return known.first { h.hasSuffix($0.value.part) }?.key
    }

    /// Wie ein Server ohne eigenen Namen heißt: Anbieter oder „Gemieteter Server“ und die Karte, nie seine Adresse. Der zweite gleiche
    /// bekommt eine Nummer.
    static func label(_ provider: String?, card: String, taken: Set<String>) -> String {
        var short = card
        for part in ["NVIDIA ", "GeForce "] where short.hasPrefix(part) { short.removeFirst(part.count) }
        let name = "\(provider.flatMap { known[$0]?.name } ?? t("Gemieteter Server", "Rented server")) · \(short)"
        var out = name, n = 2
        while taken.contains(out) { out = "\(name) (\(n))"; n += 1 }
        return out
    }
}

/// Die angemeldeten Server und welcher rechnet. Synchron lesbar von überall (Studio, REST, Schätzung), gespeichert in
/// ~/Library/Application Support/NV-AI/remote/server.json. Darin stehen weder Passwort noch API-Schlüssel.
final class RemoteStore: @unchecked Sendable {
    static let shared = RemoteStore()

    private struct Saved: Codable { var servers: [RemoteServer] = []; var active: String?; var me: String? }

    private let lock = NSLock()
    private var saved = Saved()
    private var onChange: (@Sendable () -> Void)?

    static var folder: URL { Settings.appSupport.appendingPathComponent("remote", isDirectory: true) }
    private static var file: URL { folder.appendingPathComponent("server.json") }

    private init() {
        guard let data = try? Data(contentsOf: Self.file), let read = try? JSONDecoder().decode(Saved.self, from: data) else { return }
        saved = read
        // Bis 1.12.1 hieß ein Server ohne bekannten Anbieter wie seine Adresse
        for i in saved.servers.indices where saved.servers[i].name.hasPrefix("\(saved.servers[i].host) · ") {
            let s = saved.servers[i]
            saved.servers[i].name = RemoteProviders.label(s.provider, card: String(s.name.dropFirst(s.host.count + 3)), taken: Set(saved.servers.map(\.name)))
        }
    }

    func setOnChange(_ handler: @escaping @Sendable () -> Void) { lock.withLock { onChange = handler } }

    var servers: [RemoteServer] { lock.withLock { saved.servers } }

    func get(_ id: String) throws -> RemoteServer {
        guard let s = lock.withLock({ saved.servers.first { $0.id == id } }) else {
            throw RemoteError(.input, t("Diese Remote-GPU ist nicht angemeldet.", "This remote GPU is not registered."))
        }
        return s
    }

    /// Zufällige Kennung dieses Macs für das Rechenprogramm: Daran weiß es, welcher Auftrag von welchem Mac kommt. In keiner Antwort von REST.
    var me: String {
        if let known = lock.withLock({ saved.me }) { return known }
        let new = UUID().uuidString.replacingOccurrences(of: "-", with: "").lowercased()
        change { if $0.me == nil { $0.me = new } }
        return lock.withLock { saved.me } ?? new
    }

    /// Der Server, auf dem Bilder und Videos gerade rechnen; nil = dieser Mac
    var active: RemoteServer? { lock.withLock { saved.servers.first { $0.id == saved.active } } }

    func setActive(_ id: String?) throws {
        if let id { _ = try get(id) }
        change { $0.active = id }
    }

    /// Einen Server ändern; Unbekanntes tut nichts. Gibt den neuen Stand zurück.
    @discardableResult
    func update(_ id: String, _ edit: (inout RemoteServer) -> Void) -> RemoteServer? {
        var out: RemoteServer?
        change { s in
            guard let i = s.servers.firstIndex(where: { $0.id == id }) else { return }
            edit(&s.servers[i])
            out = s.servers[i]
        }
        return out
    }

    func put(_ server: RemoteServer) {
        change { s in
            if let i = s.servers.firstIndex(where: { $0.id == server.id }) { s.servers[i] = server } else { s.servers.append(server) }
        }
    }

    func remove(_ id: String) {
        change { s in
            s.servers.removeAll { $0.id == id }
            if s.active == id { s.active = nil }
        }
    }

    private func change(_ edit: (inout Saved) -> Void) {
        let (tell, before, after) = lock.withLock { () -> ((@Sendable () -> Void)?, Data?, Data?) in
            let coder = JSONEncoder()
            coder.outputFormatting = [.sortedKeys]
            let before = try? coder.encode(saved)
            edit(&saved)
            return (onChange, before, try? coder.encode(saved))
        }
        guard let after, before != after else { return }
        do {
            try FileManager.default.createDirectory(at: Self.folder, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
            try after.write(to: Self.file, options: .atomic)
            try? FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: Self.file.path)
        } catch {
            AppLog.error("Remote GPU: could not save the server list: \(error.localizedDescription)")
        }
        tell?()
    }
}
