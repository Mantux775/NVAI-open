import Foundation

/// Das Originalfoto hinter einem Bild oder Take, für „Gesicht nachrechnen“ (wie `_photo_of_asset`, `_card_face` und `scene_face` in
/// server/nvai/studio.py): schon einmal nachgerechnet, ein Bild mit Personen-Referenz, Standbild und letztes Bild zu ihrem Clip, ein
/// Video zu seinem Startbild. Ein hochgeladenes Bild ohne Herkunft ist das Foto.
enum FacePhoto {
    /// Eine Figur der Szene und das Bild, aus dem ihr Gesicht kommt
    struct Person: Equatable, Identifiable {
        let id: String
        let name: String
        let assetID: String
    }

    struct Facts: Equatable {
        var photo: String?
        /// mehrere Personen: erst wählen, wessen Gesicht
        var people: [Person] = []
        /// ein sprechendes Foto: aus dem Foto stünden die Lippen
        var talking = false
        var done = false
    }

    private static let trail = ["studio_still_of", "studio_last_frame_of", "source_asset_id", "image_asset_id"]

    /// Nehmen die Referenzen dieses Modells nur den Stil? Dann zeigen sie niemanden, dessen Gesicht zählt
    private static func onlyStyle(_ model: String) -> Bool {
        guard !model.isEmpty else { return false }
        return RemoteStore.shared.servers.contains { RemoteCatalog.shared.model($0.id, model)?["features"]?["reference_kind"]?.stringValue == "style" }
    }

    private static func people(_ q: [String: JSONValue], _ model: String?) -> [String] {
        if let model, onlyStyle(model) { return [] }
        return (q["reference_asset_ids"]?.arrayValue ?? []).compactMap(\.stringValue).filter { AssetSnapshot.shared.get($0) != nil }
    }

    static func origin(_ id: String?, _ depth: Int = 0) -> String? {
        guard depth <= 30, let a = id.flatMap({ AssetSnapshot.shared.get($0) }) else { return nil }
        let m = a.meta
        if m["face_fix"] != nil, let ref = m["reference_asset_id"]?.stringValue, AssetSnapshot.shared.get(ref) != nil { return ref }
        let back = trail.compactMap { m[$0]?.stringValue }.filter { !$0.isEmpty }
        if a.kind == "upload", back.isEmpty, StudioMediaProbe.imageSuffixes.contains((a.filename as NSString).pathExtension.lowercased()) { return a.id }
        // Gezeichnete Figur: ihr eigenes Bild ist die Vorlage, nicht das Foto dahinter
        if m["cast"]?["drawn"]?.boolValue == true { return a.id }
        if a.kind == "image", let last = people(m, a.modelID).last { return origin(last, depth + 1) ?? last }
        for x in back { if let found = origin(x, depth + 1) { return found } }
        return nil
    }

    /// Gesichtsbild einer Personenkarte: die Vorlage (meist das echte Foto), sonst die gewählte Nahaufnahme, sonst Vorder-,
    /// Dreiviertelansicht oder Hauptbild. Eine gezeichnete Figur nur nach ihren eigenen Bildern.
    static func card(_ p: StudioProject, _ c: StudioCharacter) -> String? {
        func picture(_ id: String) -> Bool {
            AssetSnapshot.shared.get(id).map { StudioMediaProbe.imageSuffixes.contains(($0.filename as NSString).pathExtension.lowercased()) } ?? false
        }
        if !CardCast.drawn(p, c), let ref = c.refs.first(where: picture) { return ref }
        for role in ["closeup", "front", "three_quarter", "main"] {
            if let hit = c.chosen(role) ?? c.images.first(where: { $0.role == role }), picture(hit.assetID) { return hit.assetID }
        }
        return nil
    }

    private static func persons(_ p: StudioProject, _ s: StudioScene) -> (chosen: [StudioCharacter], people: [StudioCharacter]) {
        let ids = (s.params["characters"]?.arrayValue ?? []).compactMap(\.stringValue)
        let chosen = ids.compactMap { id in p.characters.first { $0.id == id } }
        return (chosen, chosen.filter { $0.kind == "person" })
    }

    static func photo(_ p: StudioProject, _ s: StudioScene, _ depth: Int = 0) -> String? {
        let q = s.params
        if let ref = q["face_ref_asset_id"]?.stringValue, AssetSnapshot.shared.get(ref) != nil { return ref }
        let cards = persons(p, s)
        if cards.people.count > 1 { return nil }  // wessen Gesicht, sagt der Nutzer
        if let c = cards.people.first, let ref = card(p, c) { return ref }
        if !cards.chosen.isEmpty, cards.people.isEmpty { return nil }  // nur Fahrzeuge oder Requisiten: kein Gesicht zu sehen
        if let found = origin(s.take) { return found }
        if let own = people(q, s.modelID).last { return origin(own) ?? own }
        if let found = origin(q["image_asset_id"]?.stringValue) { return found }
        guard depth < 20, let from = s.chainFrom ?? StudioCommands.resolvedChains(p)[s.id]?.from, let before = p.scenes.first(where: { $0.id == from }) else { return nil }
        return photo(p, before, depth + 1)
    }

    /// Gezeichneter Film oder gezeichnete Karte: Das Gesicht bleibt gezeichnet, auch ohne Auftrag hinter den Bildern, etwa nach dem
    /// Import des Projekts
    static func drawn(_ p: StudioProject, _ s: StudioScene) -> Bool {
        CardPrompts.drawn(StudioStyles.of(p, s)) || persons(p, s).chosen.contains { CardCast.drawn(p, $0) }
    }

    static func facts(_ p: StudioProject, _ s: StudioScene) -> Facts? {
        guard s.lane == "video", let take = s.take.flatMap({ AssetSnapshot.shared.get($0) }) else { return nil }
        var out = Facts(photo: photo(p, s), talking: take.meta["talking_photo"] != nil, done: take.meta["face_fix"] != nil)
        let people = persons(p, s).people
        if people.count > 1 { out.people = people.compactMap { c in card(p, c).map { Person(id: c.id, name: c.name, assetID: $0) } } }
        return out
    }
}
