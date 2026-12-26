import Foundation

/// LoRAs, die Figuren, Projekt und Szenen wählen können (seit 1.12.1): die dieses Macs und die der angemeldeten Server in
/// einer Form. Welche zu einer Szene passt, sagt ihre Basis (`family`), wie überall.
struct StudioLoRAItem: Identifiable, Equatable {
    let id: String
    let name: String
    /// LoRA-Basis: „flux2-klein-4b“, „ltx2“, „flux3“ …
    let family: String
    /// Zusatz hinter dem Namen: die Basis bzw. der Server
    let place: String
    let trigger: String
    let strength: Double
    /// Modellfamilien, für die sie empfohlen ist, und wozu sie gebraucht wird (loop, motion_speed …)
    let recommendedFor: [String]
    let use: String?
    let help: String
    /// Taugt fürs Aussehen: nicht fürs Tempo (Turbo, Lightning) und nicht an eine Funktion gebunden
    let look: Bool

    var short: String { StudioLoRAs.short(name) }
}

enum StudioLoRAs {
    /// Geladene LoRAs dieses Macs
    static var here: [StudioLoRAItem] {
        LoRACatalog.installed.map { m in
            StudioLoRAItem(id: m.id, name: m.name, family: m.base, place: m.baseLabel, trigger: m.trigger, strength: m.strength,
                           recommendedFor: [], use: nil, help: m.description, look: m.use != "edit")
        }
    }

    /// Die auf einem Server liegen
    static func on(_ server: RemoteServer) -> [StudioLoRAItem] {
        RemoteModels.shared.ready(server.id).filter { $0.kind == "lora" }.map { m in
            let row = RemoteCatalog.shared.model(server.id, m.id), f = row?["features"]
            let fast = m.name.range(of: #"turbo|lightning|\blcm\b"#, options: [.regularExpression, .caseInsensitive]) != nil
            return StudioLoRAItem(id: m.id, name: m.name, family: m.family, place: "Remote: \(server.name)",
                                  trigger: row?["trigger"]?.stringValue ?? "", strength: f?["strength"]?.doubleValue ?? 0.8,
                                  recommendedFor: (f?["recommended_for"]?.arrayValue ?? []).compactMap(\.stringValue), use: f?["use"]?.stringValue,
                                  help: row?["best_for"]?.stringValue ?? "",
                                  look: !fast && !(f?.truthy("turbo") ?? false) && !(f?.truthy("speed") ?? false) && !(f?.truthy("use") ?? false)
                                      && !(f?.truthy("ripple") ?? false))
        }
    }

    /// Alle, die gewählt werden können; dieselbe Datei auf zwei Servern steht einmal da
    static var all: [StudioLoRAItem] {
        var seen = Set<String>()
        return (here + RemoteWhere.ready.flatMap(on)).filter { seen.insert($0.id).inserted }
    }

    static func name(_ id: String) -> String {
        LoRACatalog.find(id)?.name ?? RemoteKit.shared?.model(id)?.name ?? id
    }

    /// Zustand für die Liste: woher sie kommt oder was fehlt
    static func status(_ id: String) -> (text: String, missing: Bool) {
        if let m = LoRACatalog.find(id) { return m.installed ? (m.baseLabel, false) : (t("nicht geladen", "not downloaded"), true) }
        if let m = RemoteKit.shared?.model(id) {
            if let s = RemoteWhere.ready.first(where: { RemoteModels.shared.installed(m, on: $0.id) }) { return ("Remote: \(s.name)", false) }
            return (t("auf keinem Server geladen", "not downloaded on any server"), true)
        }
        return (t("fehlt", "missing"), true)
    }

    static func trigger(_ id: String) -> String {
        LoRACatalog.find(id)?.trigger ?? StudioRemote.lora(id)?.trigger ?? ""
    }

    /// „Slow Motion Control (LTX-2.5, Lightricks)“ → „Slow Motion Control“
    static func short(_ name: String) -> String {
        name.replacingOccurrences(of: #"\s*\([^)]*\)\s*$"#, with: "", options: .regularExpression)
            .replacingOccurrences(of: #"\.safetensors$"#, with: "", options: .regularExpression).trimmingCharacters(in: .whitespaces)
    }

    /// Aussehen des Projekts, das zum Modell einer Szene passt; was die Szene selbst nennt, steht dort. `on` = false: in
    /// dieser Szene abgeschaltet (params.loras_off)
    static func looks(_ p: StudioProject, _ s: StudioScene, bases: [String]) -> [(lora: StudioCharacterLoRA, on: Bool)] {
        let own = Set((s.params["loras"]?.arrayValue ?? []).compactMap { $0["model_id"]?.stringValue })
        let off = Set((s.params["loras_off"]?.arrayValue ?? []).compactMap(\.stringValue))
        return (p.settings.loras ?? []).filter { l in
            guard !own.contains(l.modelID) else { return false }
            if let m = LoRACatalog.find(l.modelID) { return m.installed && bases.contains(m.base) }
            return StudioRemote.lora(l.modelID).map { $0.installed && bases.contains($0.family) } ?? false
        }.map { ($0, !off.contains($0.modelID)) }
    }
}
