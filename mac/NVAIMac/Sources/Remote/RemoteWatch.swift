import Foundation

/// Erinnert an einen gemieteten Server, auf dem nichts mehr rechnet, mit den Kosten seitdem (remote_watch.py). Ein Server kostet,
/// solange er läuft. Als Arbeit zählen laufende und wartende Aufträge dorthin, Downloads, das Einrichten und was dort ein anderer Rechner
/// rechnet (RemoteOthers). Angehalten wird er nur vom Nutzer, nach einer Rückfrage, nie von selbst; eingefroren wird er von hier aus gar nicht
/// (RemoteProvider.Wanted).
actor RemoteWatch {
    static let shared = RemoteWatch()

    static let remindMin = 20.0
    private static let lookS = 300.0          // ohne Verbindung höchstens so oft nachsehen, ob der Server noch läuft
    private static let restLookS = 1800.0     // angehalten oder eingefroren: seltener, dann geht es nur darum, ob ihn jemand beim Anbieter gestartet hat
    private static let careS = 48 * 3600.0    // so lange nach der letzten Arbeit; danach hat der Nutzer ihn gekündigt oder will ihn so
    /// Im Prüfstand zählt die Ruhe auch über einen Neustart der App hinweg
    private static let begun = RemoteProvider.testing && UserDefaults.standard.bool(forKey: "remoteIdleTest") ? 0 : Date().timeIntervalSince1970

    struct Idle: Sendable, Equatable { var minutes: Int; var cost: Double? }

    private var task: Task<Void, Never>?
    private var looked: [String: Double] = [:]
    private var asked: [String: Double] = [:]
    private static let reach = Reach()

    private final class Reach: @unchecked Sendable {   // antwortet er noch (ohne Anmeldung)
        private let lock = NSLock()
        private var up: [String: Bool] = [:]
        subscript(id: String) -> Bool { get { lock.withLock { up[id] ?? false } } set { lock.withLock { up[id] = newValue } } }
    }

    /// Dort wird gerade gearbeitet, oder der Nutzer will ihn noch behalten: Die Uhr beginnt neu.
    static func touch(_ id: String) {
        let now = Date().timeIntervalSince1970
        guard let s = try? RemoteStore.shared.get(id), now - s.used > 45 else { return }
        RemoteStore.shared.update(id) { $0.used = now }
    }

    static func working(_ id: String) -> Bool {
        if RemoteAuto.isRunning(id) { return true }
        if let p = RemoteSnapshot.shared.install(id), p.error == nil { return true }
        return RemoteLane.isBusy(id)
    }

    /// Läuft er, soweit bekannt: Verbindung offen, der Anbieter sagte es zuletzt, oder er antwortete beim letzten Nachsehen
    static func up(_ s: RemoteServer) -> Bool {
        if RemoteSnapshot.shared.isConnected(s.id) { return true }
        if RemoteProvider.usable(s) { return RemoteSnapshot.shared.provider(s.id)?.status == "running" }
        return reach[s.id]
    }

    /// Erinnern? Vorgabe: bei bekanntem Anbieter oder eingetragenem Preis, nicht beim eigenen Rechner im Keller
    static func reminds(_ s: RemoteServer) -> Bool { s.remind ?? (s.priceH != nil || s.provider != nil) }

    /// Seit wie vielen Minuten dort nichts rechnet und was das kostete. nil: läuft nicht, arbeitet oder ruht erst kurz.
    static func idle(_ s: RemoteServer) -> Idle? {
        guard reminds(s), up(s), !working(s.id) else { return nil }
        let minutes = (Date().timeIntervalSince1970 - max(s.used, begun)) / 60
        guard minutes >= remindMin else { return nil }
        return Idle(minutes: Int(minutes), cost: s.priceH.map { ($0 * minutes / 60 * 100).rounded() / 100 })
    }

    func start() {
        guard task == nil else { return }
        task = Task {
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(30))
                await self.tick()
            }
        }
    }

    func tick() async {
        for s in RemoteStore.shared.servers {
            do { try await look(s) } catch is CancellationError { return } catch { AppLog.info("Remote GPU watch: \((error as? RemoteError)?.code.rawValue ?? "error")") }
        }
        await RemoteCenter.tick()
    }

    private func look(_ s: RemoteServer) async throws {
        let id = s.id, now = Date().timeIntervalSince1970, known = RemoteProvider.usable(s)
        if RemoteSnapshot.shared.isConnected(id) {
            if await RemoteLinks.shared.known(id)?.alive ?? false {
                // Das Rechenprogramm antwortet nebenbei; ohne es fragt ein Skript über SSH, das nur etwa einmal in der Minute
                if (RemoteSnapshot.shared.plainAge(id) ?? .infinity) > 55 { await RemoteOthers.look(id) }
            } else { RemoteSnapshot.shared.setConnected(id, false) }
        } else if Self.reminds(s), s.asleep == nil, Self.up(s), now - max(s.used, Self.begun) > (Self.remindMin - 2) * 60, now - (asked[id] ?? 0) > Self.lookS {
            // Kurz vor der Erinnerung, ohne Verbindung: Vielleicht rechnet dort ein anderer Rechner
            asked[id] = now
            await RemoteOthers.look(id)
        }
        if Self.working(id) { Self.touch(id); return }
        // Mit Schlüssel sagt es der Anbieter, solange der Server angemeldet ist. Ohne klopft NVAI-open nur am SSH-Zugang, und das nicht ewig
        guard Self.reminds(s), !RemoteSnapshot.shared.isConnected(id), known || now - s.used < Self.careS,
              now - (looked[id] ?? 0) > (s.asleep != nil ? Self.restLookS : Self.lookS) else { return }
        looked[id] = now
        if known { try await RemoteProvider.shared.status(id) } else { Self.reach[id] = await Self.answers(s.host, s.port) }
    }

    /// Lauscht dort ein SSH-Dienst? Ohne Anmeldung.
    static func answers(_ host: String, _ port: Int) async -> Bool {
        guard let x = try? await Tool.run("/usr/bin/nc", ["-w", "5", host, String(port)], timeout: 7) else { return false }
        return x.text.hasPrefix("SSH-")
    }

    /// Beim Beenden: Der Server läuft weiter, das sagt RemoteQuit dem Nutzer. Dort endet nur das Rechenprogramm, damit die Karte frei
    /// ist. Rechnet noch ein Auftrag, bleibt alles, wie es ist: Er läuft weiter, das Ergebnis holt der nächste Start ab.
    func quit() async {
        task?.cancel()
        let open = Set(await JobQueue.shared.openRemote().compactMap { $0.remote?.server })
        for s in RemoteStore.shared.servers where !open.contains(s.id) { await RemoteHosts.shared.known(s.id)?.stop() }
        await RemoteLinks.shared.closeAll()
    }
}
