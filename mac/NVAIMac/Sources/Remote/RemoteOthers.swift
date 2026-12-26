import Foundation

/// Mehrere Rechner am selben Server: Ein zweiter Mac benutzt dasselbe Rechenprogramm, ein PC mit Windows dasselbe ComfyUI. Den Lauf eines
/// anderen schneidet NVAI-open nie ab. Eigene Aufträge warten, Einrichten und Löschen lehnt es so lange ab, und vor dem Anhalten sagt es,
/// was dabei verloren geht (seit 1.12.3, dieselben Regeln wie unter Windows).
enum RemoteOthers {
    /// others: Läufe und Aufträge anderer dort (nil: ComfyUI lebt, sagt aber nichts); jobs: davon die Aufträge eines zweiten Macs im
    /// Rechenprogramm; quiet: Sekunden, seit dort zuletzt etwas rechnete; plain: gezählt hat nur das Skript, nicht das Rechenprogramm
    struct Use: Sendable, Equatable {
        var others: Int?
        var jobs = 0
        var quiet: Int?
        var plain = false
    }

    /// So lange wartet ein Auftrag höchstens auf den anderen
    static let patience = 2 * 3600.0
    /// So lange kann ein ComfyUI schweigen, das gerade startet oder ein großes Modell lädt; danach gilt es als hängen geblieben
    static let silence = 120.0

    static var waitText: String {
        t("wartet: Auf dem Server rechnet gerade ein anderes NVAI-open", "waiting: another NVAI-open is computing on the server")
    }

    static var busyText: String {
        t("Auf dem Server rechnet gerade ein anderes NVAI-open. Bitte warte, bis es fertig ist.",
          "Another NVAI-open is computing on the server right now. Please wait until it is done.")
    }

    static var stopText: String {
        t("Dort rechnet gerade ein anderes NVAI-open. Anhalten bricht dessen Lauf ab.",
          "Another NVAI-open is computing there right now. Stopping cuts off its run.")
    }

    /// Läufe anderer, soweit bekannt. Auf einem angehaltenen Server rechnet niemand.
    static func known(_ s: RemoteServer) -> Int { s.asleep == nil ? RemoteSnapshot.shared.others(s.id) : 0 }

    /// Nachsehen und für die Oberfläche merken. Seine Arbeit zählt wie eigene, sonst erinnerte NVAI-open an einen Server, der gar nicht
    /// ruht. Steht der Server, rechnet dort niemand; antwortet er gerade nicht, gilt noch kurz, was zuletzt bekannt war.
    @discardableResult
    static func look(_ id: String) async -> Int {
        guard let s = try? RemoteStore.shared.get(id), s.asleep == nil else {
            RemoteSnapshot.shared.setOthers(id, 0)
            return 0
        }
        guard let now = try? await RemoteHosts.shared.host(id).use() else { return RemoteSnapshot.shared.others(id) }
        let runs = now.others ?? 0
        if !RemoteSnapshot.shared.isConnected(id) { RemoteSnapshot.shared.setConnected(id, true) }
        RemoteSnapshot.shared.setOthers(id, runs, plain: now.plain)
        if let quiet = now.quiet {
            let last = Date().timeIntervalSince1970 - (runs > 0 ? 0 : Double(quiet))
            if last - s.used > 45 { RemoteStore.shared.update(id) { $0.used = max($0.used, last) } }
        }
        return runs
    }
}
