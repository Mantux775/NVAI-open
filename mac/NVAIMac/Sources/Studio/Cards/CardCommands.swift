import Foundation

// Befehle der Charakterkarten, wie character.* in server/nvai/studio.py unter Windows: gleiche Angaben, gleiche Wirkung. Was
// andere Projekte, LoRAs, Kopien von Dateien oder den Papierkorb braucht (from_card, variant, voice_card, from_lora, restore),
// bereitet CardSource vorher auf und legt es unter `StudioCommands.prepared` in die Angaben; so bleiben die Befehle rein.
extension StudioCommands {
    /// Schlüssel für Vorbereitetes; von außen kommt er nie an (StudioStore.apply entfernt ihn)
    static let prepared = "_card"
    private static let sources = ["from_card", "from_lora", "variant", "voice_card"]

    /// Angaben ohne Vorbereitetes, auch in einem Stapel
    static func withoutPrepared(_ a: StudioParams) -> StudioParams {
        var out = a
        out[prepared] = nil
        if let list = a["commands"]?.arrayValue {
            out["commands"] = .array(list.map { item in
                guard var o = item.objectValue, let inner = o["params"]?.objectValue else { return item }
                o["params"] = .object(withoutPrepared(inner))
                return .object(o)
            })
        }
        return out
    }

    private static func strings(_ v: JSONValue?) -> [String] { (v?.arrayValue ?? []).compactMap(\.stringValue).filter { !$0.isEmpty } }

    /// Angaben einer Karte: Art, Merkmale, Beschreibung, Stil, Vorlagen, Vorgaben, eigene Prompts
    static func cardFields(_ c: inout StudioCharacter, _ a: StudioParams, _ env: StudioEnvironment) throws {
        if a.has("kind") {
            let kind = a.truthy("kind") ? a.string("kind") ?? "" : "person"
            guard CardFacts.kinds.contains(kind) else {
                let known = CardFacts.kinds.joined(separator: ", ")
                throw StudioError(t("Art \(kind) gibt es nicht (\(known)).", "No kind \(kind) (\(known))."))
            }
            c.kind = kind
        }
        if a.has("facts") || (a.has("kind") && !c.facts.isEmpty) {  // nur die genannten ändern, null entfernt
            var all = c.facts
            if a.truthy("facts") {
                guard let given = a["facts"]?.objectValue else {
                    throw StudioError(t("facts braucht Paare aus Angabe und Wert.", "facts needs pairs of detail and value."))
                }
                all.merge(given) { $1 }
            }
            c.facts = try CardFacts.clean(c.kind, all)
        }
        for key in ["description", "style"] where a.has(key) {
            c.extra[key] = .string(String((a.truthy(key) ? a.string(key) ?? "" : "").prefix(4000)))
        }
        if a.has("style_id") {
            let id = a.truthy("style_id") ? a.string("style_id") ?? "" : ""
            guard id.isEmpty || StudioStyles.find(id) != nil else {
                let known = StudioStyles.all.map(\.id).joined(separator: ", ")
                throw StudioError(t("Stil \(id) gibt es nicht (\(known)).", "No style \(id) (\(known))."))
            }
            c.styleID = id
        }
        if a.has("refs") {
            var refs: [String] = []
            for id in strings(a["refs"]) where !refs.contains(id) {
                guard env.asset(id) != nil else { throw StudioError(t("Vorlage \(id) gibt es nicht.", "No reference \(id).")) }
                refs.append(id)
            }
            c.refs = Array(refs.prefix(8))
        }
        if a.has("settings") {
            var now = c.cardSettings
            for (k, v) in a["settings"]?.objectValue ?? [:] where ["model_id", "count", "seed", "face_fix"].contains(k) { now[k] = v }
            c.cardSettings = now
        }
        if a.has("variant") {  // neue Varianten legt character.add an
            guard !a.truthy("variant") else {
                throw StudioError(t("Eine Karte lässt sich nur von ihrer Vorlage lösen (variant: null). Eine Variante legt character.add an.",
                                    "A card can only be detached from its source (variant: null). character.add creates a variant."))
            }
            c.variant = nil
        }
        if a.has("prompts") {  // eigener Prompt je Ansicht; leer = Vorlage
            c.prompts = (a["prompts"]?.objectValue ?? [:]).compactMapValues(\.stringValue)
                .filter { !$0.value.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
        }
    }

    /// Figur oder Karte anlegen; scene nimmt sie gleich in eine Bild- oder Videoszene
    static func characterAdd(_ p: inout StudioProject, _ a: StudioParams, _ env: StudioEnvironment) throws -> JSONValue {
        var c = StudioCharacter(id: Studio.newID("chr"))  // wie unter Windows vor der Prüfung vergeben
        var scene: Int?
        if a.truthy("scene") {
            let i = try p.sceneIndex(a.string("scene") ?? "")
            guard p.scenes[i].lane == "video" else {
                throw StudioError(t("Figuren im Bild gibt es nur in Bild- und Videoszenen.", "Only image and video scenes show characters."))
            }
            scene = i
        }
        let ready = a[prepared]?.objectValue ?? [:]
        var fields = ready["given"]?.objectValue ?? [:]
        for (k, v) in a where k != prepared && k != "scene" && !sources.contains(k) { fields[k] = v }
        if let v = ready["variant"], !v.isNull { c.variant = v }
        if !fields.truthy("name") { fields["name"] = .string(t("Figur \(p.characters.count + 1)", "Character \(p.characters.count + 1)")) }
        try characterFields(&p, &c, fields, env)
        if let images = ready["images"]?.arrayValue, !images.isEmpty { c.extra["images"] = .array(images) }
        p.characters.append(c)
        if let scene {
            p.scenes[scene].params["characters"] = .array((p.scenes[scene].params["characters"]?.arrayValue ?? []) + [.string(c.id)])
        }
        return .object(["id": .string(c.id)])
    }

    /// Figur ändern: id und was sich ändert; variant: null löst eine Variante von ihrer Vorlage
    static func characterUpdate(_ p: inout StudioProject, _ a: StudioParams, _ env: StudioEnvironment) throws -> JSONValue {
        let i = try p.characterIndex(a.string("id") ?? "")
        var c = p.characters[i]
        var fields = a[prepared]?["given"]?.objectValue ?? [:]  // die Stimme einer anderen Karte
        for (k, v) in a where k != prepared && k != "voice_card" { fields[k] = v }
        try characterFields(&p, &c, fields, env)
        p.characters[i] = c
        return .null
    }

    /// Figur löschen: dieselbe Karte im Studio und unter Generieren. Die Szenen verlieren nur die Zuordnung; einen Tag lang
    /// liegt sie im Papierkorb (CardTrash) und kommt mit character.restore zurück.
    static func characterDelete(_ p: inout StudioProject, _ a: StudioParams, _ env: StudioEnvironment) throws -> JSONValue {
        let i = try p.characterIndex(a.string("id") ?? "")
        let id = p.characters.remove(at: i).id
        for s in p.scenes.indices {
            if p.scenes[s].params["character"]?.stringValue == id { p.scenes[s].params["character"] = .null }
            if let list = p.scenes[s].params["characters"]?.arrayValue, list.contains(.string(id)) {
                p.scenes[s].params["characters"] = .array(list.filter { $0 != .string(id) })
            }
        }
        return .null
    }

    /// Gelöschte Karte zurückholen, samt ihrem Platz in den Szenen
    static func characterRestore(_ p: inout StudioProject, _ a: StudioParams, _ env: StudioEnvironment) throws -> JSONValue {
        let cid = a.string("id") ?? ""
        guard let r = a[prepared]?["row"], let raw = r["card"], case .object = raw,
              var c = try? JSONDecoder().decode(StudioCharacter.self, from: JSONEncoder().encode(raw)) else {
            throw StudioError(t("Diese Karte lässt sich nicht mehr wiederherstellen: Das geht nur einen Tag lang.",
                                "This card can no longer be restored: that works for one day only."), notFound: true)
        }
        if p.characters.contains(where: { $0.id == cid }) { return .object(["id": .string(cid), "scenes": .int(0)]) }  // schon zurück, etwa mit Rückgängig
        let there: (String) -> Bool = { env.asset($0) != nil }
        if c.extra["images"] != nil { c.images = c.images.filter { there($0.assetID) } }
        for img in c.images { c.choose(img.id, onlyIfNone: true) }  // fehlt das gewählte Bild einer Ansicht inzwischen, gilt ein anderes
        if c.extra["refs"] != nil { c.refs = c.refs.filter(there) }
        if let from = c.voiceFrom, !p.scenes.contains(where: { $0.id == from }) { c.voiceFrom = nil }
        if let record = c.voiceAssetID, !there(record) {
            c.voiceAssetID = nil
            c.voiceText = ""
        }
        p.characters.insert(c, at: min(max(0, r["index"]?.intValue ?? 0), p.characters.count))
        var back = 0
        for place in r["scenes"]?.arrayValue ?? [] {
            guard let i = p.scenes.firstIndex(where: { $0.id == place["id"]?.stringValue }) else { continue }
            if let at = place["at"]?.intValue {
                var seen = strings(p.scenes[i].params["characters"]).filter { $0 != cid }
                seen.insert(cid, at: min(max(0, at), seen.count))
                p.scenes[i].params["characters"] = .array(seen.map(JSONValue.string))
            }
            if place["speaks"]?.boolValue == true, !p.scenes[i].params.truthy("character") {  // inzwischen kann jemand anders sprechen
                p.scenes[i].params["character"] = .string(cid)
            }
            back += 1
        }
        return .object(["id": .string(cid), "scenes": .int(back)])
    }

    /// Bild einer Karte: wählen, herausnehmen oder ein vorhandenes als Ansicht übernehmen
    static func characterImage(_ p: inout StudioProject, _ a: StudioParams, _ env: StudioEnvironment) throws -> JSONValue {
        let i = try p.characterIndex(a.string("id") ?? "")
        if a.truthy("asset_id") {
            let role = a.truthy("role") ? a.string("role") ?? "main" : "main", id = a.string("asset_id") ?? ""
            if let have = p.characters[i].images.first(where: { $0.assetID == id && $0.role == role }) {  // liegt schon da: nicht doppelt
                if !a.has("chosen") || a.truthy("chosen") { p.characters[i].choose(have.id) }
                return .object(["image_id": .string(have.id)])
            }
            guard role == "sheet" || CardPrompts.role(p.characters[i].kind, role) != nil else {
                throw StudioError(t("Ansicht \(role) gibt es bei dieser Art nicht.", "No view \(role) for this kind."))
            }
            guard let asset = env.asset(id), CardImage.suffixes.contains((asset.filename as NSString).pathExtension.lowercased()) else {
                throw StudioError(t("Nur Bilder lassen sich als Ansicht übernehmen.", "Only images can become a view."))
            }
            let made = CardImage(role: role, assetID: id, prompt: asset.prompt, settings: ["added": .bool(true)])
            p.characters[i].images += [made]
            p.characters[i].choose(made.id, onlyIfNone: true)
            return .object(["image_id": .string(made.id)])
        }
        // image_id darf auch die Asset-ID des Bilds sein, so kennen es Agenten und das Auswahlfenster
        let wanted = a.string("image_id") ?? "", all = p.characters[i].images
        guard let img = all.last(where: { !wanted.isEmpty && $0.assetID == wanted }) ?? all.first(where: { $0.id == wanted }) else {
            throw StudioError(t("Unbekanntes Bild: \(wanted)", "Unknown image: \(wanted)"), notFound: true)
        }
        if a.truthy("delete") {
            p.characters[i].images.removeAll { $0.id == img.id }
            if img.chosen, let last = p.characters[i].images.last(where: { $0.role == img.role }) { p.characters[i].choose(last.id) }
            return .null
        }
        if a.truthy("chosen") { p.characters[i].choose(img.id) }
        return .null
    }
}

extension CardImage {
    static let suffixes: Set<String> = ["png", "jpg", "jpeg", "webp", "bmp", "heic", "tif", "tiff"]
}
