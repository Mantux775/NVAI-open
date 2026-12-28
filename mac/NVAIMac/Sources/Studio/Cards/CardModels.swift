import Foundation

/// Bildmodelle für die Karten: die dieses Macs und die der angemeldeten Server, die von „Wo rechnen?“ zuerst
enum CardModels {
    /// So viele Vorlagen nehmen die Familien, solange der Server sein Verzeichnis noch nicht gezeigt hat
    private static let known: [String: (count: Int, label: String)] = [
        "flux3": (10, ""), "flux3_gguf": (10, ""), "qwenimage21": (10, "image"), "minimax_h3_image": (16, "picture"), "flux2_klein": (4, ""),
    ]
    /// Reihenfolge wie bei den Startbildern (catalog.PREFERRED); nur für Entwürfe taugt keins davon
    private static let order = ["flux3", "flux3_gguf", "flux2_klein", "qwenimage", "krea2", "moss_image", "zimage_turbo"]
    private static let draftOnly = ["qwen-image-2512-lightning", "flux3-klein-base"]

    static var here: [CardModel] {
        let best = ModelCatalog.recommended.id, active = Models.active.id, ready = Models.all.filter(\.installed)
        // Zu groß für diesen Mac nur, wenn nichts anderes da ist
        let ok = ready.filter { m in if case .flux(let x) = m { return SystemInfo.memoryGB >= x.minRAMGB } else { return true } }
        let all = (ok.isEmpty ? ready : ok).map { m -> (rank: Int, model: CardModel) in
            let refs = m.features["references"] as? Int ?? 0
            return (m.id == best ? 0 : refs > 0 ? 1 : m.engine == "zimage" ? 2 : m.id == active ? 3 : 4,
                    CardModel(id: m.id, name: m.name, references: refs, bases: m.engine == "mlx" ? LoRAFiles.macBases : []))
        }
        return all.enumerated().sorted { ($0.element.rank, $0.offset) < ($1.element.rank, $1.offset) }.map(\.element.model)
    }

    static func on(_ server: RemoteServer) -> [CardModel] {
        let ready = RemoteModels.shared.ready(server.id).filter { m in m.kind == "image" && !draftOnly.contains { m.id.hasPrefix($0) } }
        let best = RemotePick.image(server.id)
        func rank(_ m: RemoteKit.Model) -> Int { m.id == best ? -1 : order.firstIndex(of: m.family) ?? order.count }
        return ready.enumerated().sorted { (rank($0.element), $0.offset) < (rank($1.element), $1.offset) }.map { _, m in
            let row = RemoteCatalog.shared.model(server.id, m.id), f = row?["features"]
            let style = f?["reference_kind"]?.stringValue == "style"
            return CardModel(id: m.id, name: m.name, server: server.id, place: server.name,
                             references: style ? 0 : f?["references"]?.intValue ?? known[m.family]?.count ?? 0,
                             label: f?["reference_label"]?.stringValue ?? known[m.family]?.label ?? "",
                             bases: (row?["lora_bases"]?.arrayValue ?? []).compactMap(\.stringValue),
                             referenceMP: f?["recommended"]?["reference_megapixels"]?.doubleValue)
        }
    }

    /// Wo gerade gerechnet wird; hat der Server kein Bildmodell, zählt dieser Mac
    static var active: [CardModel] {
        guard let a = RemoteStore.shared.active, a.usable else { return here }
        let there = on(a)
        return there.isEmpty ? here : there
    }

    /// Alle, die von „Wo rechnen?“ zuerst
    static var all: [CardModel] {
        var out = active
        for m in here + RemoteWhere.ready.flatMap(on) where !out.contains(where: { $0.id == m.id }) { out.append(m) }
        return out
    }

    static func environment(_ models: [CardModel]? = nil) -> CardEnvironment {
        CardEnvironment(models: models ?? active, asset: { AssetSnapshot.shared.get($0) != nil }, lora: StudioMediaProbe.environment.lora)
    }

    static func find(_ id: String?) -> CardModel? { id.flatMap { id in all.first { $0.id == id } } }

    /// Modell für eine Ansicht: das gewählte, wenn es hier oder auf einem Server liegt, sonst das erste mit Referenzbildern.
    /// strict: Der Aufruf nennt es selbst; dann heißt es, was fehlt.
    static func pick(_ wanted: String?, needRefs: Bool, strict: Bool = false) throws -> CardModel {
        if let id = wanted, !id.isEmpty {
            if let m = find(id) {
                guard needRefs, m.references == 0 else { return m }
                throw StudioError(t("\(m.name) nimmt keine Referenzbilder; die Ansichten brauchen das Hauptbild als Vorlage. Ein Modell mit Referenzbildern wählen, etwa FLUX.",
                                    "\(m.name) takes no reference images; the views need the main image as their reference. Choose a model that takes them, such as FLUX."))
            }
            if strict { throw StudioError(t("Modell \(id) ist nicht geladen.", "Model \(id) is not downloaded.")) }
        }
        if let m = active.first(where: { $0.references > 0 }) { return m }
        throw StudioError(missing)
    }

    /// Was zu tun ist, wenn kein Modell mit Referenzbildern da ist
    static var missing: String {
        if let a = RemoteStore.shared.active, a.usable {
            return t("Für Charakterblätter fehlt auf \(a.name) ein Bildmodell mit Referenzbildern: FLUX 3 Klein unter „Modelle“ → „Remote-GPU“ laden.",
                     "Character sheets need an image model that takes reference images: download FLUX 3 Klein to \(a.name) under “Models” → “Remote GPU”.")
        }
        return t("Für Charakterblätter fehlt ein Bildmodell mit Referenzbildern: FLUX.2 Klein unter „Modelle“ laden.",
                 "Character sheets need an image model that takes reference images: download FLUX.2 Klein under “Models”.")
    }
}
