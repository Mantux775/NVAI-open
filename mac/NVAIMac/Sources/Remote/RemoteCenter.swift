import Foundation

/// Die Remote-GPU für die Oberfläche: ein Stand, der sich mitbewegt. Alles Schwere steckt in RemoteHost, RemoteProvider und
/// RemoteModels; hier steht nur, was man sieht.
@MainActor
final class RemoteCenter: ObservableObject {
    static let shared = RemoteCenter()

    struct Row: Identifiable, Equatable {
        var server: RemoteServer
        var connected: Bool
        var error: String?
        var install: RemoteSetup.Progress?
        var run: RemoteAuto.Run?
        var seen: RemoteSnapshot.Seen?
        var usage: RemoteSnapshot.Usage?
        var idle: RemoteWatch.Idle?
        var working: Bool
        /// Dort rechnet gerade ein anderes NVAI-open
        var shared: Bool
        var id: String { server.id }

        init(_ s: RemoteServer) {
            let snap = RemoteSnapshot.shared
            server = s; connected = snap.isConnected(s.id); error = snap.error(s.id); install = snap.install(s.id)
            run = RemoteAuto.run(s.id); seen = snap.provider(s.id); usage = snap.usage(s.id); idle = RemoteWatch.idle(s)
            working = RemoteWatch.working(s.id)
            shared = RemoteOthers.known(s) > 0
        }

        var asleep: Bool { server.asleep != nil }
        /// Beim Anbieter bestellt, aber noch nicht da
        var starting: Bool { !connected && Self.starting(server) }
        /// Üblich sind zwei bis drei Minuten; bleibt er länger weg, gilt er wieder als angehalten oder eingefroren
        static func starting(_ s: RemoteServer) -> Bool {
            RemoteSnapshot.shared.provider(s.id)?.status == "pending" || s.asleep?.ordered.map { Date().timeIntervalSince1970 - $0 < 360 } ?? false
        }
    }

    @Published private(set) var rows: [Row] = []
    @Published private(set) var activeID: String?
    /// Zählt hoch, wenn sich auf einem Server die Modelle geändert haben
    @Published private(set) var modelsVersion = 0
    /// Was die Modellliste der Oberfläche vom gewählten Server wissen muss: Er wird im laufenden Programm gewählt, eingerichtet und umbenannt
    private(set) var modelsKey = ""
    /// „Remote-GPU“ unter „Modelle“ aufklappen und dorthin rollen (aus dem Menü der Statusleiste)
    @Published var openSection = 0
    /// Welcher Bereich dort offen ist: server, models, security, providers
    @Published var pane = "server"

    var active: Row? { rows.first { $0.id == activeID } }

    private var scheduled = false
    private var sampling: Task<Void, Never>?

    // MARK: Anstoßen (von überall)

    nonisolated static func changed() { Task { @MainActor in shared.schedule() } }

    nonisolated static func modelsChanged() {
        Task { @MainActor in
            shared.modelsVersion += 1
            shared.schedule()
            AppState.shared.refreshModels()
        }
    }

    nonisolated static func tick() async { await MainActor.run { shared.refresh() } }

    private func schedule() {
        guard !scheduled else { return }
        scheduled = true
        Task { @MainActor in
            try? await Task.sleep(for: .milliseconds(150))
            scheduled = false
            refresh()
        }
    }

    func refresh() {
        let now = RemoteStore.shared.servers.map(Row.init)
        if now != rows { rows = now }
        let server = RemoteStore.shared.active
        if server?.id != activeID { activeID = server?.id }
        let key = server.map { "\($0.id)|\($0.name)|\($0.ready)" } ?? ""
        if key != modelsKey { modelsKey = key; AppState.shared.refreshModels() }
        sample()
    }

    /// Beim Programmstart: Handler setzen, Wache starten, Aufträge abholen, die auf einem Server fertig wurden
    func start() {
        RemoteStore.shared.setOnChange { RemoteCenter.changed() }
        RemoteSnapshot.shared.setOnChange { RemoteCenter.changed() }
        RemoteModels.shared.setOnChange { RemoteCenter.modelsChanged() }
        RemoteCatalog.shared.setOnChange { RemoteCenter.modelsChanged() }
        refresh()
        Task { await RemoteWatch.shared.start() }
    }

    // MARK: Auslastung der Karte

    /// Solange dort etwas rechnet (oder die Oberfläche hinsieht), alle vier Sekunden Last, Leistung und Speicher der Karte
    private func sample() {
        guard sampling == nil, rows.contains(where: { $0.connected && $0.working }) else { return }
        sampling = Task { @MainActor in
            while let row = rows.first(where: { $0.connected && $0.working }) {
                await Self.read(row.id)
                try? await Task.sleep(for: .seconds(4))
            }
            sampling = nil
        }
    }

    private nonisolated static func read(_ id: String) async {
        guard let link = await RemoteLinks.shared.known(id), await link.alive,
              let out = try? await link.script("nvidia-smi --query-gpu=utilization.gpu,power.draw,power.limit,memory.used,memory.total --format=csv,noheader,nounits -i 0", timeout: 10)
        else { return }
        let v = out.split(separator: ",").map { Double($0.trimmingCharacters(in: .whitespacesAndNewlines)) ?? 0 }
        guard v.count >= 5 else { return }
        RemoteSnapshot.shared.setUsage(id, .init(util: Int(v[0]), power: Int(v[1]), limit: Int(v[2]), usedMB: Int(v[3]), totalMB: Int(v[4]),
                                                 at: Date().timeIntervalSince1970))
    }

    // MARK: Wo rechnen?

    /// Umschalten. Der Server muss eingerichtet sein. Schläft er, startet ihn erst der nächste Auftrag: Das Umschalten allein soll
    /// nichts kosten und keinen seiner Starts verbrauchen.
    nonisolated static func compute(on id: String?) async throws {
        guard let id else {
            try RemoteStore.shared.setActive(nil)
            return
        }
        let s = try RemoteStore.shared.get(id)
        guard s.ready else { throw RemoteError(.setup, t("Der Server ist noch nicht eingerichtet.", "The server is not set up yet.")) }
        var awake = true
        do {
            try await RemoteProvider.shared.check(id)  // nimmt auch einen neuen Port nach dem Start mit
            try await RemoteModels.shared.refresh(id)
        } catch let error as RemoteError where [.unreachable, .asleep].contains(error.code) && s.autoStart && RemoteProvider.usable(s) {
            awake = false
        }
        try RemoteStore.shared.setActive(id)
        RemoteWatch.touch(id)
        if awake { Task.detached { try? await RemoteHosts.shared.host(id).ensure() } }  // damit der erste Auftrag nicht darauf wartet
    }
}
