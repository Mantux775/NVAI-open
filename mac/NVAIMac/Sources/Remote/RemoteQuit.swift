import AppKit

/// Beenden mit angemeldeten Servern: Rechnet dort noch ein Auftrag, sagt die App, was damit geschieht. Sonst endet dort das
/// Rechenprogramm; der Server selbst läuft weiter, und auch das sagt sie.
@MainActor
enum RemoteQuit {
    private static var working: [(server: RemoteServer, jobs: Int)] {
        RemoteStore.shared.servers.compactMap { s in
            let n = AppState.shared.jobs.filter { $0.remote?.server == s.id && !$0.isFinished }.count
            return n > 0 ? (s, n) : nil
        }
    }

    /// Abmelden, Neustart oder Ausschalten des Macs: nicht mit einer Frage aufhalten
    private static var bySystem: Bool {
        NSAppleEventManager.shared().currentAppleEvent?.attributeDescriptor(forKeyword: AEKeyword(kAEQuitReason)) != nil
    }

    /// false = doch nicht beenden
    static func ask() -> Bool {
        if bySystem || CommandLine.arguments.contains("--quit") { return true }
        let busy = working
        guard let first = busy.first else { return running() }
        let a = NSAlert(), who = first.server.name, n = busy.reduce(0) { $0 + $1.jobs }
        a.messageText = n == 1 ? t("Auf „\(who)“ rechnet noch ein Auftrag", "A job is still computing on “\(who)”")
            : t("Auf „\(who)“ rechnen oder warten noch \(n) Aufträge", "\(n) jobs are still computing or waiting on “\(who)”")
        a.informativeText = t("Was dort schon rechnet, läuft weiter, und NVAI-open holt das Ergebnis beim nächsten Start ab. Der Server bleibt so lange an und kostet weiter.",
                              "What is computing there goes on, and NVAI-open fetches the result at the next start. The server stays on until then and keeps costing money.")
        a.addButton(withTitle: t("Beenden, dort weiterrechnen", "Quit, keep computing there"))
        a.addButton(withTitle: t("Abbrechen und beenden", "Cancel the jobs and quit"))
        a.addButton(withTitle: t("Nicht beenden", "Do not quit"))
        switch a.runModal() {
        case .alertFirstButtonReturn: return true
        case .alertSecondButtonReturn: cancelling = true; return true
        default: return false
        }
    }

    /// Der gemietete Server läuft und kostet weiter: NVAI-open hält ihn nicht von selbst an
    private static func running() -> Bool {
        guard let s = RemoteStore.shared.servers.first(where: { RemoteWatch.reminds($0) && RemoteWatch.up($0) }) else { return true }
        let a = NSAlert()
        a.messageText = t("Dein gemieteter Server „\(s.name)“ läuft weiter", "Your rented server “\(s.name)” keeps running")
        a.informativeText = (s.priceH.map { t("Er kostet \(s.amount($0)) je Stunde, bis du ihn anhältst.", "It costs \(s.amount($0)) per hour until you stop it.") }
            ?? t("Er kostet, bis du ihn anhältst.", "It costs money until you stop it."))
            + (RemoteProvider.usable(s) ? t(" Das geht mit einem Klick unter „Modelle“, Remote-GPU, „Kosten im Griff“.", " One click does that under “Models”, Remote GPU, “Costs under control”.")
                : t(" Das geht beim Anbieter.", " You do that at the provider."))
            + (RemoteRules.short(s.provider, at: s.providerName).map { " " + $0 } ?? "")
        a.addButton(withTitle: t("Beenden", "Quit"))
        a.addButton(withTitle: t("Nicht beenden", "Do not quit"))
        return a.runModal() == .alertFirstButtonReturn
    }

    private static var cancelling = false

    /// Höchstens 25 Sekunden: Ein Server, der nicht antwortet, hält das Beenden nicht auf
    static func finish() async {
        await withTaskGroup(of: Void.self) { group in
            let stop = cancelling
            group.addTask {
                if stop {
                    for j in await JobQueue.shared.openRemote() { _ = try? await JobQueue.shared.cancel(j.id) }
                    for _ in 0 ..< 20 where await !JobQueue.shared.openRemote().isEmpty { try? await Task.sleep(for: .milliseconds(500)) }
                }
                await RemoteWatch.shared.quit()
            }
            group.addTask { try? await Task.sleep(for: .seconds(25)) }
            await group.next()
            group.cancelAll()
        }
    }
}
