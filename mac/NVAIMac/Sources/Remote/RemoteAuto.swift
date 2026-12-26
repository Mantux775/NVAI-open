import Foundation

/// Remote-GPU mit einem Klick einrichten (remote_auto.py): Programme, Modelle, Umschalten und ein Probebild, nacheinander. Was fertig
/// ist, bleibt: Nach einem Fehler oder einem Neustart von NVAI-open geht es dort weiter, wo es stehen blieb.
actor RemoteAuto {
    static let shared = RemoteAuto()

    static let steps = ["program", "models", "switch", "test"]
    static let programGB = 7.0
    static let suggested = ["start_images", "video"]
    static let testPrompt = "A photograph of a small red lighthouse on a rocky coast at sunrise, calm sea, a few seagulls in the sky, soft golden light."

    struct Step: Sendable, Equatable, Identifiable { var id: String; var status = "waiting"; var progress = 0.0; var text = ""; var seconds: Int? }

    struct Run: Sendable, Equatable {
        var models: [String]
        var test = true
        var steps = RemoteAuto.steps.map { Step(id: $0) }
        var error: String?
        var now: String?
        var since = Date()
        var job: String?
        var asset: String?
        var seconds: Double?
        var active = true

        mutating func begin(_ step: String, _ text: String = "") {
            close()
            now = step; since = Date()
            if let i = steps.firstIndex(where: { $0.id == step }) { steps[i].status = "running"; steps[i].progress = 0; steps[i].text = text }
        }
        mutating func say(_ f: Double, _ text: String) {
            guard let now, let i = steps.firstIndex(where: { $0.id == now }) else { return }
            steps[i].progress = (max(0, min(1, f)) * 1000).rounded() / 1000
            steps[i].text = text
        }
        mutating func close(_ status: String = "done") {
            guard let now, let i = steps.firstIndex(where: { $0.id == now }) else { return }
            steps[i].status = status
            steps[i].seconds = Int(Date().timeIntervalSince(since).rounded())
            if status == "done" { steps[i].progress = 1 }
            self.now = nil
        }
    }

    /// Für Oberfläche und REST ohne Warten
    private final class Board: @unchecked Sendable {
        let lock = NSLock()
        var runs: [String: Run] = [:]
    }
    private static let board = Board()
    private var tasks: [String: Task<Void, Never>] = [:]

    static func run(_ id: String) -> Run? { board.lock.withLock { board.runs[id] } }
    static func isRunning(_ id: String) -> Bool { run(id)?.active ?? false }

    private static func change(_ id: String, _ edit: (inout Run) -> Void) {
        board.lock.withLock { if var r = board.runs[id] { edit(&r); board.runs[id] = r } }
        RemoteCenter.changed()
    }

    // MARK: Vorschlag

    struct Offer: Sendable {
        struct Item: Sendable, Identifiable {
            var task: RemoteKit.Task
            var model: RemoteKit.Choice
            var name: String
            var sizeGB: Double
            var missingGB: Double
            var installed: Bool
            var license: String
            var gated: [String]
            var alternatives: [RemoteKit.Choice]
            var id: String { task.id }
        }
        var items: [Item]
        var suggested: [String]
        var programGB: Double
        var freeGB: Double
    }

    /// Je Vorhaben das Modell für die Karte dieses Servers samt Alternativen, und was vorgewählt ist
    static func offer(_ id: String) throws -> Offer {
        let kit = try RemoteKit.get(), server = try RemoteStore.shared.get(id)
        let store = RemoteModels.shared
        func missing(_ m: RemoteKit.Model) -> Double {
            if store.installed(m, on: id) { return 0 }
            let need = m.files.filter { $0.optional == nil || $0.fits(server) }
            let gone = store.missing(m, on: server)
            return m.sizeGB * Double(gone.count) / Double(max(1, need.count))
        }
        let items: [Offer.Item] = (kit.plan(for: server.card)?.tasks ?? []).compactMap { task in
            // Was für die Karte empfohlen ist; liegt eine andere empfohlene Fassung schon dort, bleibt es bei ihr
            guard let pick = task.models.first(where: { c in c.recommended && (kit.model(c.id).map { store.installed($0, on: id) } ?? false) })
                    ?? task.models.first(where: \.recommended) ?? task.models.first, let m = kit.model(pick.id) else { return nil }
            return Offer.Item(task: task, model: pick, name: m.name, sizeGB: m.sizeGB, missingGB: (missing(m) * 10).rounded() / 10,
                              installed: store.installed(m, on: id), license: m.license, gated: m.gated,
                              alternatives: task.models.filter { $0.id != pick.id && kit.model($0.id) != nil })
        }
        let program = server.ready ? 0 : programGB
        var room = (server.diskFreeGB ?? 0) - program - 1
        var want: [String] = [], seen: Set<String> = []
        for name in suggested {
            guard let x = items.first(where: { $0.id == name }) else { continue }
            let need = seen.contains(x.model.id) ? 0 : x.missingGB
            if need <= room { want.append(name); seen.insert(x.model.id); room -= need }
        }
        return Offer(items: items, suggested: want, programGB: program, freeGB: server.diskFreeGB ?? 0)
    }

    // MARK: Ablauf

    /// Loslegen oder weitermachen. Läuft es schon, passiert nichts.
    func begin(_ id: String, models: [String], test: Bool = true) throws {
        guard !Self.isRunning(id) else { return }
        _ = try RemoteStore.shared.get(id)
        let kit = try RemoteKit.get()
        var ids: [String] = []
        for m in models where kit.model(m) != nil && !ids.contains(m) { ids.append(m) }
        RemoteStore.shared.update(id) { $0.auto = .init(models: ids, test: test) }
        Self.board.lock.withLock { Self.board.runs[id] = Run(models: ids, test: test) }
        let lang = Lang.current
        tasks[id] = Task { await Lang.$request.withValue(lang) { await self.work(id) } }
        RemoteCenter.changed()
    }

    /// Anhalten (was fertig ist, bleibt auf dem Server) oder den Hinweis am Ende wegräumen
    func cancel(_ id: String) async {
        let run = Self.run(id)
        tasks.removeValue(forKey: id)?.cancel()
        if let job = run?.job { _ = try? await JobQueue.shared.cancel(job) }
        Self.board.lock.withLock { Self.board.runs[id] = nil }
        RemoteStore.shared.update(id) { $0.auto = nil }
        RemoteCenter.changed()
    }

    func drop(_ id: String) {
        tasks.removeValue(forKey: id)?.cancel()
        Self.board.lock.withLock { Self.board.runs[id] = nil }
    }

    private func work(_ id: String) async {
        do {
            let say: RemoteHost.Say = { f, s in Self.change(id) { $0.say(f, s) } }
            Self.change(id) { $0.begin("program", t("verbindet", "connecting")) }
            let host = await RemoteHosts.shared.host(id)
            try await host.reach(say)
            if try !RemoteStore.shared.get(id).ready { try await RemoteSetup.shared.install(id) { f, s in say(f * 0.92, s) } }
            try await host.ensure { f, s in say(0.92 + f * 0.08, s) }
            try await RemoteModels.shared.refresh(id)

            Self.change(id) { $0.begin("models") }
            let kit = try RemoteKit.get(), server = try RemoteStore.shared.get(id)
            let todo = (Self.run(id)?.models ?? []).compactMap(kit.model).filter { !RemoteModels.shared.missing($0, on: server).isEmpty }
            let whole = max(1, todo.reduce(0) { $0 + $1.sizeGB })
            var before = 0.0
            for (i, m) in todo.enumerated() {
                let head = "\(i + 1)/\(todo.count) \(m.name)", base = before
                let job = await JobQueue.shared.submitRemoteDownload(server: id, model: m)
                try await wait(id, job.id) { f, s in say((base + m.sizeGB * f) / whole, s.isEmpty ? head : "\(head) · \(s)") }
                before += m.sizeGB
            }

            Self.change(id) { $0.begin("switch", t("schaltet um", "switching over")) }
            try RemoteStore.shared.setActive(id)

            Self.change(id) { $0.begin("test", t("ComfyUI startet auf dem Server", "ComfyUI is starting on the server")) }
            if let image = Self.run(id)?.test == true ? RemotePick.image(id) : nil {
                // Der Prompt ist schon vollständig; ohne Ausbau ist das Bild rund 20 s früher da
                let job = try await RemoteJobs.submit(server: id, path: "/api/generate/image", kind: "txt2img", body: [
                    "prompt": .string(Self.testPrompt), "model_id": .string(image), "width": .int(1024), "height": .int(1024),
                    "upsample_prompt": .bool(false)])
                let done = try await wait(id, job.id) { f, s in say(f, s) }
                Self.change(id) { r in
                    r.asset = done.assetIDs.first
                    r.seconds = done.remoteSeconds
                }
            }
            Self.change(id) { $0.close() }
            let run = Self.run(id)
            RemoteStore.shared.update(id) { $0.auto = .init(models: run?.models ?? [], test: run?.test ?? true, done: Date().timeIntervalSince1970,
                                                            asset: run?.asset, seconds: run?.seconds) }
        } catch is CancellationError {
            return
        } catch {
            let text = Remote.scrub((error as? RemoteError)?.text ?? error.localizedDescription, id)
            Self.change(id) { $0.close("error"); $0.error = text }
        }
        Self.change(id) { $0.active = false }
        tasks[id] = nil
    }

    @discardableResult
    private func wait(_ id: String, _ job: String, _ say: @escaping RemoteHost.Say) async throws -> JobRecord {
        Self.change(id) { $0.job = job }
        defer { Self.change(id) { $0.job = nil } }
        while true {
            guard let j = await JobQueue.shared.job(job), j.status != "cancelled" else {
                throw RemoteError(.setup, t("Abgebrochen. „Weiter“ macht dort weiter, wo es stehen blieb.", "Cancelled. “Continue” goes on where it stopped."))
            }
            if j.status == "error" { throw RemoteError(.setup, j.error ?? t("Unbekannter Fehler", "Unknown error")) }
            if j.status == "done" { return j }
            say(j.progress, j.stage)
            try await Task.sleep(for: .milliseconds(500))
        }
    }
}
