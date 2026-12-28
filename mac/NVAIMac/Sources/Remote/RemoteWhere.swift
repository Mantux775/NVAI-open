import Foundation

/// Auf welchem Rechner ein Auftrag läuft. Das Modell entscheidet: Modelle dieses Macs rechnen hier, die des Servers dort. Ohne
/// Angabe gilt „Wo rechnen?“.
enum RemoteWhere {
    struct Place: Sendable { var server: String; var model: String? }

    static func isLocal(_ id: String) -> Bool {
        Models.find(id) != nil || VideoCatalog.model(id) != nil || id == AudioCatalog.id || SpeechCatalog.matches(id) || LoRACatalog.find(id) != nil
    }

    /// Angemeldete, eingerichtete Server, der gewählte zuerst
    static var ready: [RemoteServer] {
        let active = RemoteStore.shared.active?.id
        return RemoteStore.shared.servers.filter(\.usable).sorted { a, _ in a.id == active }
    }

    /// nil = auf diesem Mac. `pick` sucht das Modell, wenn der Aufruf keins nennt.
    static func place(model: String?, pick: (String) -> String?) throws -> Place? {
        if let model, !model.isEmpty {
            if isLocal(model) { return nil }
            guard let kit = RemoteKit.shared, let m = kit.model(model) else { return nil }  // unbekannt: die Prüfung dieses Macs sagt es
            if let s = ready.first(where: { RemoteModels.shared.installed(m, on: $0.id) }) { return Place(server: s.id, model: model) }
            guard let s = ready.first else {
                throw APIError(409, t("„\(m.name)“ rechnet auf einer NVIDIA-Karte. Melde dafür unter „Modelle“ → „Remote-GPU“ einen Server an.",
                                      "“\(m.name)” computes on an NVIDIA card. Register a server for it under “Models” → “Remote GPU”."))
            }
            throw APIError(409, t("„\(m.name)“ liegt noch nicht auf \(s.name). Lade es unter „Modelle“ → „Remote-GPU“ → „Modelle und Speicher“.",
                                  "“\(m.name)” is not on \(s.name) yet. Download it under “Models” → “Remote GPU” → “Models and storage”."))
        }
        guard let s = RemoteStore.shared.active, s.usable, let id = pick(s.id) else { return nil }
        return Place(server: s.id, model: id)
    }

    /// Server für etwas, das dieser Mac gar nicht kann
    static func anywhere(_ what: String) throws -> String {
        guard let s = ready.first else {
            throw APIError(409, t("\(what) braucht eine NVIDIA-Karte. Melde dafür unter „Modelle“ → „Remote-GPU“ einen Server an.",
                                  "\(what) needs an NVIDIA card. Register a server for it under “Models” → “Remote GPU”."))
        }
        return s.id
    }
}
