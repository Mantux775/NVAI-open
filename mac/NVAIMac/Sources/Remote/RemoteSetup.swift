import Foundation

/// Richtet den Server ein, wie es die Windows-Fassung tut: ComfyUI, Python und Pakete in ~/nvai-remote, ohne Rechte als
/// Verwalter (scripts „setup“ und „setup_state“ aus remote_setup.py). Danach kommt das Rechenprogramm dazu (RemoteHost).
actor RemoteSetup {
    static let shared = RemoteSetup()

    typealias Say = @Sendable (Double, String) -> Void

    /// Stand für die Oberfläche, solange eingerichtet wird, und nach einem Fehler
    struct Progress: Sendable, Equatable { var progress = 0.0; var stage = ""; var error: String? }

    private var tasks: [String: Task<Void, Never>] = [:]
    private var installs: [String: Task<Void, Error>] = [:]

    static func label(_ step: String) -> String {
        switch step {
        case "tools": return t("lädt das Werkzeug zum Einrichten", "downloading the setup tool")
        case "python": return t("richtet Python ein", "setting up Python")
        case "comfyui": return t("lädt ComfyUI", "downloading ComfyUI")
        case "packages": return t("lädt PyTorch und die übrigen Pakete (rund 4 GB)", "downloading PyTorch and the other packages (about 4 GB)")
        case "nodes": return t("legt die Knoten von NVAI-open ab", "adding NVAI-open's nodes")
        case "check": return t("prüft die Grafikkarte", "checking the graphics card")
        case "done": return t("fertig", "done")
        default: return t("bereitet vor", "preparing")
        }
    }

    /// ComfyUI einrichten oder auf den neuen Stand bringen. Läuft es dort schon (die Verbindung war weg, oder ein anderer Rechner
    /// richtet gerade ein), nur weiter zusehen. Zwei Aufrufer teilen sich einen Lauf.
    func install(_ id: String, say: @escaping Say) async throws {
        if let running = installs[id] { return try await running.value }
        let task = Task { try await Self.work(id, say) }
        installs[id] = task
        defer { installs[id] = nil }
        try await withTaskCancellationHandler { try await task.value } onCancel: { task.cancel() }
    }

    private static func work(_ id: String, _ say: @escaping Say) async throws {
        let kit = try RemoteKit.get()
        let link = await RemoteLinks.shared.link(id)
        let ask = try RemoteKit.script("setup_state")
        var state = RemoteProbe.lines(try await link.script(ask))
        if (state["alive"] ?? "").isEmpty {
            try await RemoteHosts.shared.host(id).free()  // das Einrichten tauscht ComfyUI unter dem Lauf eines anderen aus
            say(0, label(""))
            guard let lock = RemoteKit.url("comfyui-linux.lock") else { throw RemoteError(.setup, "comfyui-linux.lock") }
            try await link.send(Data(try RemoteKit.script("setup").utf8), to: "einrichten.sh")
            try await link.send(file: lock, to: "comfyui-linux.lock")
            _ = try await link.script("cd \"$HOME/nvai-remote\" && rm -f setup.step setup.failed && "
                + "(setsid nohup sh einrichten.sh > setup.log 2>&1 < /dev/null & echo $! > setup.pid)")
            try await Task.sleep(for: .seconds(1))
        }
        var lost = 0
        while true {
            try Task.checkCancellation()
            do {
                state = RemoteProbe.lines(try await link.script(ask, timeout: 30))
                lost = 0
            } catch let error as RemoteError {
                lost += 1
                if lost > 20 { throw error }
                try await Task.sleep(for: .seconds(3))
                continue
            }
            let step = state["step"] ?? ""
            var part = kit.share[step] ?? 0
            if step == "packages", let mb = JSONValue.number(state["mb"]) {
                part += ((kit.share["nodes"] ?? 0.9) - part) * min(1, mb / kit.packagesMB)
            }
            say(part, label(step))
            if let text = state["setup"], !text.isEmpty, let made = JSON.parse(Data(text.utf8)) {
                RemoteStore.shared.update(id) { s in
                    s.setupSignature = made["signature"]?.stringValue
                    s.setupComfyUI = made["comfyui"]?.stringValue
                }
                return
            }
            if !(state["failed"] ?? "").isEmpty || (state["alive"] ?? "").isEmpty {
                let tail = try await link.script("tail -n 25 \"$HOME/nvai-remote/setup.log\"")
                throw RemoteError(.setup, t("Das Einrichten auf dem Server ist fehlgeschlagen.", "The setup on the server failed.") + "\n\n"
                    + Remote.scrub(String(tail.trimmingCharacters(in: .whitespacesAndNewlines).suffix(1800)), id))
            }
            try await Task.sleep(for: .seconds(2))
        }
    }

    /// Einrichten im Hintergrund (Knopf „Einrichten“). Läuft es schon, passiert nichts.
    func begin(_ id: String) {
        guard tasks[id] == nil else { return }
        let lang = Lang.current
        RemoteSnapshot.shared.setInstall(id, Progress(stage: Self.label("")))
        tasks[id] = Task {
            await Lang.$request.withValue(lang) {
                do {
                    let say: Say = { f, s in RemoteSnapshot.shared.setInstall(id, Progress(progress: (f * 1000).rounded() / 1000, stage: s)) }
                    try await RemoteLinks.shared.link(id).open()
                    try await self.install(id, say: { f, s in say(f * 0.94, s) })
                    try await RemoteHosts.shared.host(id).install { f, s in say(0.94 + f * 0.06, s) }
                    try await RemoteModels.shared.refresh(id)
                    RemoteSnapshot.shared.setInstall(id, nil)
                    RemoteCatalog.shared.first(id)
                } catch is CancellationError {
                    RemoteSnapshot.shared.setInstall(id, nil)
                } catch {
                    let text = Remote.scrub((error as? RemoteError)?.text ?? error.localizedDescription, id)
                    RemoteSnapshot.shared.setInstall(id, Progress(error: text))
                }
            }
            self.tasks[id] = nil
        }
    }

    func working(_ id: String) -> Bool { tasks[id] != nil || installs[id] != nil }
}

/// Was die Oberfläche und REST ohne Warten lesen: Einrichten, Verbindung, Zustand beim Anbieter
final class RemoteSnapshot: @unchecked Sendable {
    static let shared = RemoteSnapshot()

    struct Seen: Sendable, Equatable {       // Zustand beim Anbieter
        var status = "", wanted = "", alive = false, locked = false, at = 0.0
    }

    struct Usage: Sendable, Equatable { var util = 0; var power = 0; var limit = 0; var usedMB = 0; var totalMB = 0; var at = 0.0 }

    private let lock = NSLock()
    private var installs: [String: RemoteSetup.Progress] = [:]
    private var seen: [String: Seen] = [:]
    private var connected: Set<String> = []
    private var errors: [String: String] = [:]
    private var usage: [String: Usage] = [:]
    private var others: [String: (runs: Int, at: Double, plain: Bool)] = [:]
    private var onChange: (@Sendable () -> Void)?

    func setOnChange(_ handler: @escaping @Sendable () -> Void) { lock.withLock { onChange = handler } }

    private func change(_ edit: () -> Bool) {
        let tell = lock.withLock { edit() ? onChange : nil }
        tell?()
    }

    func install(_ id: String) -> RemoteSetup.Progress? { lock.withLock { installs[id] } }
    func setInstall(_ id: String, _ p: RemoteSetup.Progress?) { change { let old = installs[id]; installs[id] = p; return old != p } }

    func provider(_ id: String) -> Seen? { lock.withLock { seen[id] } }
    func setProvider(_ id: String, _ s: Seen?) {
        change {
            let old = seen[id]
            seen[id] = s
            return old?.status != s?.status || old?.alive != s?.alive || old?.locked != s?.locked
        }
    }

    func isConnected(_ id: String) -> Bool { lock.withLock { connected.contains(id) } }
    func error(_ id: String) -> String? { lock.withLock { errors[id] } }
    func setConnected(_ id: String, _ on: Bool, error: String? = nil) {
        change {
            let before = (connected.contains(id), errors[id])
            if on { connected.insert(id) } else { connected.remove(id); usage[id] = nil }
            errors[id] = on ? nil : error
            return before != (on, errors[id])
        }
    }

    func usage(_ id: String) -> Usage? { lock.withLock { usage[id] } }
    func setUsage(_ id: String, _ u: Usage?) { change { let old = usage[id]; usage[id] = u; return old != u } }

    /// So viele Läufe rechnet oder reiht dort gerade ein anderes NVAI-open ein; was älter als 90 Sekunden ist, gilt nicht mehr
    func others(_ id: String) -> Int {
        lock.withLock { others[id].flatMap { Date().timeIntervalSince1970 - $0.at < 90 ? $0.runs : nil } ?? 0 }
    }
    func setOthers(_ id: String, _ runs: Int, plain: Bool = true) {
        change { let old = others[id]?.runs ?? 0; others[id] = (runs, Date().timeIntervalSince1970, plain); return old != runs }
    }
    /// Sekunden, seit zuletzt nur das Skript nachsah; nil, wenn dort das Rechenprogramm antwortet oder noch niemand nachsah
    func plainAge(_ id: String) -> Double? {
        lock.withLock { others[id].flatMap { $0.plain ? Date().timeIntervalSince1970 - $0.at : nil } }
    }

    func drop(_ id: String) {
        change { installs[id] = nil; seen[id] = nil; connected.remove(id); errors[id] = nil; usage[id] = nil; others[id] = nil; return true }
    }
}
