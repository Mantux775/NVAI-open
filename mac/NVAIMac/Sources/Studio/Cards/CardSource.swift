import Foundation

/// Bereitet Kartenbefehle vor, bevor sie laufen: Karten aus anderen Projekten, Varianten, Figuren aus LoRAs, die Stimme einer
/// anderen Karte, der Eintrag im Papierkorb. Bilder und Aufnahmen aus einem anderen Projekt werden kopiert: Die Karte steht dann
/// für sich, und das andere Projekt lässt sich löschen. Was herauskommt, liegt unter `StudioCommands.prepared` in den Angaben.
enum CardSource {
    static let voiceKeys = ["voice", "voice_from", "voice_asset_id", "voice_text", "accent", "language"]

    static func expand(_ store: StudioStore, _ pid: String, _ name: String, _ a: StudioParams) async throws -> StudioParams {
        guard name == "batch" else { return try await one(store, pid, name, a, names: []) }
        guard let steps = a["commands"]?.arrayValue else { return a }
        var out = a, list: [JSONValue] = [], names: [String] = []
        for step in steps {
            guard var o = step.objectValue, let command = o["command"]?.stringValue else { list.append(step); continue }
            let ready = try await one(store, pid, command, o["params"]?.objectValue ?? [:], names: names)
            if command == "character.add", let name = ready[StudioCommands.prepared]?["given"]?["name"]?.stringValue { names.append(name) }
            if !ready.isEmpty { o["params"] = .object(ready) }
            list.append(.object(o))
        }
        out["commands"] = .array(list)
        return out
    }

    /// names: Karten, die derselbe Stapel vorher anlegt
    private static func one(_ store: StudioStore, _ pid: String, _ name: String, _ a: StudioParams, names: [String]) async throws -> StudioParams {
        switch name {
        case "character.add" where a.truthy("variant") || a.truthy("from_card") || a.truthy("from_lora") || a.truthy("voice_card"):
            return try await add(store, pid, a, names)
        case "character.update" where a.truthy("voice_card"):
            let p = try await store.load(pid), (q, c) = try await source(store, p, a["voice_card"])
            return a.merging([StudioCommands.prepared: .object(["given": .object(await voice(p, q, c))])]) { $1 }
        case "character.restore":
            let home = a.truthy("project") ? a.string("project") ?? pid : pid
            guard let r = CardTrash.get(store.directory, home, a.string("id") ?? "") else { return a }  // der Befehl sagt, warum
            return a.merging([StudioCommands.prepared: .object(["row": .object(r.raw)])]) { $1 }
        default:
            return a
        }
    }

    private static func add(_ store: StudioStore, _ pid: String, _ a: StudioParams, _ names: [String]) async throws -> StudioParams {
        if a.truthy("variant"), a.truthy("from_card") || a.truthy("from_lora") {
            throw StudioError(t("Eine Variante entsteht aus einer Karte: variant ohne from_card und from_lora angeben.",
                                "A variant is made from a card: give variant without from_card and from_lora."))
        }
        let p = try await store.load(pid)
        var given: [String: JSONValue] = [:], ready: [String: JSONValue] = [:], out = a
        if a.truthy("from_lora") { given = try lora(a.string("from_lora") ?? "") }
        if a.truthy("from_card") {
            let (q, c) = try await source(store, p, a["from_card"])
            given = details(p, q, c)
            given["refs"] = .array(await copies(c.refs, p).map(JSONValue.string))
            given.merge(await voice(p, q, c)) { $1 }
            var images: [JSONValue] = []
            for img in c.images where img.chosen {
                guard let copy = await AssetStore.shared.duplicate(img.assetID, project: p.id) else { continue }
                var made = CardImage(role: img.role, assetID: copy.id, prompt: img.prompt, settings: img.settings)
                made.chosen = true
                images.append(.object(made.raw))
            }
            ready["images"] = .array(images)
            if let v = c.variant { ready["variant"] = await variantCopy(p, v) }
        }
        if a.truthy("variant") {
            (given, ready["variant"]) = try await variant(store, p, a["variant"], a["facts"], names)
            out["facts"] = nil
        }
        if a.truthy("voice_card") {
            let (q, c) = try await source(store, p, a["voice_card"])
            for k in voiceKeys { given[k] = nil }
            given.merge(await voice(p, q, c)) { $1 }
        }
        ready["given"] = .object(given)
        out[StudioCommands.prepared] = .object(ready)
        return out
    }

    // MARK: Woher

    /// {project, id} oder nur die Kennung einer Karte dieses Projekts
    private static func source(_ store: StudioStore, _ p: StudioProject, _ v: JSONValue?) async throws -> (StudioProject, StudioCharacter) {
        let project = v?["project"]?.stringValue ?? p.id, id = v?["id"]?.stringValue ?? v?.stringValue ?? ""
        let q = project == p.id ? p : try await store.load(project)
        return (q, q.characters[try q.characterIndex(id)])
    }

    private static func copies(_ ids: [String], _ p: StudioProject) async -> [String] {
        var out: [String] = []
        for id in ids { if let r = await AssetStore.shared.duplicate(id, project: p.id) { out.append(r.id) } }
        return out
    }

    /// Woher ein gesprochener Take seine Stimme hat (seit 1.12.4, wie studio._voice_root unter Windows): die Aufnahme dahinter, bei
    /// einer Kette der erste Take, samt Wortlaut. nil: Er ist selbst der Anfang, die Aufnahme fehlt, oder sie gab nur den
    /// Stimmklang (dann ist der Take mit seinem Text die genauere Vorlage).
    static func voiceRoot(_ take: AssetRecord?) -> (record: AssetRecord, said: String)? {
        var found: (record: AssetRecord, said: String)?
        var seen = Set<String>(), now = take
        while let a = now, seen.insert(a.id).inserted {
            guard a.meta["speech"]?.boolValue == true, a.meta["accent"]?.stringValue != "remove",
                  a.meta["voice_reference"]?.stringValue?.hasPrefix("text") == true,
                  let said = a.meta["voice_text"]?.stringValue, !said.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
                  let ref = a.meta["voice_asset_id"]?.stringValue.flatMap({ AssetSnapshot.shared.get($0) }),
                  FileManager.default.fileExists(atPath: AssetStore.shared.fileURL(ref.filename).path) else { break }
            found = (ref, said)
            now = ref
        }
        return found
    }

    /// Woran die Stimme einer Karte hängt, samt dem Text darin: ihre Aufnahme oder die der Sprecher-Szene, die sie in ihrem
    /// Projekt vorgibt (sonst deren Take)
    static func recording(_ q: StudioProject, _ c: StudioCharacter) -> (record: AssetRecord?, said: String) {
        guard let from = c.voiceFrom, !from.isEmpty else { return (c.voiceAssetID.flatMap { AssetSnapshot.shared.get($0) }, c.voiceText) }
        let s = q.scenes.first { $0.id == from }, take = s?.take.flatMap { AssetSnapshot.shared.get($0) }
        if let root = voiceRoot(take) { return (root.record, root.said) }
        if take?.meta["speech"]?.boolValue == true { return (take, take?.meta["text"]?.stringValue ?? "") }
        return (take, s?.params["voice_text"]?.stringValue ?? "")
    }

    /// Stimme der Karte c aus Projekt q für p. Eine aus „Meine Stimmen“ gilt überall ohne Kopie.
    private static func voice(_ p: StudioProject, _ q: StudioProject, _ c: StudioCharacter) async -> [String: JSONValue] {
        let (record, said) = recording(q, c)
        var id: String?
        if let record { id = VoiceLibrary.isVoice(record) ? record.id : await AssetStore.shared.duplicate(record.id, project: p.id)?.id }
        return ["voice": .string(c.voice), "voice_from": .null, "voice_asset_id": id.map(JSONValue.string) ?? .null, "voice_text": .string(id == nil ? "" : said),
                "accent": .string((c.voiceFrom ?? "").isEmpty ? c.accent : "keep")]
    }

    /// Angaben der Karte c aus Projekt q für p, ohne Bilder und Stimme
    private static func details(_ p: StudioProject, _ q: StudioProject, _ c: StudioCharacter) -> [String: JSONValue] {
        var out: [String: JSONValue] = [:]
        for k in ["kind", "facts", "description", "style_id", "style", "settings", "prompts"] where c.extra.truthy(k) { out[k] = c.extra[k] }
        if !c.name.isEmpty { out["name"] = .string(c.name) }
        if !c.language.isEmpty { out["language"] = .string(c.language) }
        out["loras"] = .array(c.loras.filter { StudioMediaProbe.environment.lora($0.modelID) != nil }
            .map { .object(["model_id": .string($0.modelID), "strength": .double($0.strength)]) })
        if c.styleID.isEmpty, c.styleText.isEmpty {  // Stil aus ihrem Film: Die Bilder sind schon so gezeichnet
            let film = [q.settings.style ?? "", q.settings.styleText ?? ""]
            if film != [p.settings.style ?? "", p.settings.styleText ?? ""] {
                for (k, v) in zip(["style_id", "style"], film) where !v.isEmpty { out[k] = .string(v) }
            }
        }
        return out
    }

    /// Figur aus einer LoRA: Name und Stärke; die Beschreibung schreibt der Nutzer (trainiert wird auf dem Mac nicht)
    static func lora(_ id: String) throws -> [String: JSONValue] {
        guard StudioMediaProbe.environment.lora(id) != nil else { throw StudioError(t("Unbekannte LoRA: \(id)", "Unknown LoRA: \(id)")) }
        let known = StudioLoRAs.all.first { $0.id == id }, name = known?.short ?? StudioLoRAs.short(StudioLoRAs.name(id))
        return ["name": .string(name.isEmpty ? id : name), "loras": .array([.object(["model_id": .string(id), "strength": .double(known?.strength ?? 0.8)])])]
    }

    // MARK: Varianten

    /// Herkunft einer Variante mit Kopien der Bilder ihrer Vorlagen
    private static func variantCopy(_ p: StudioProject, _ v: JSONValue) async -> JSONValue {
        guard var out = v.objectValue else { return v }
        for k in ["of", "look"] {
            guard var part = out[k]?.objectValue, let id = part["asset_id"]?.stringValue, !id.isEmpty else { continue }
            part["asset_id"] = await AssetStore.shared.duplicate(id, project: p.id).map { .string($0.id) } ?? .null
            out[k] = .object(part)
        }
        return .object(out)
    }

    /// Angaben und Herkunft einer neuen Karte aus einer vorhandenen. Dieselbe Figur behält LoRAs und Stimme, eine passende neue
    /// bekommt sie nicht. Die Bilder der Vorlagen gehören danach zu diesem Projekt.
    private static func variant(_ store: StudioStore, _ p: StudioProject, _ spec: JSONValue?, _ facts: JSONValue?, _ names: [String]) async throws
        -> ([String: JSONValue], JSONValue) {
        guard let spec = spec?.objectValue, spec.truthy("of") else {
            throw StudioError(t("variant braucht of: die Karte, aus der die neue entsteht.", "variant needs of: the card the new one is made from."))
        }
        let (q, base) = try await source(store, p, spec["of"])
        let look = spec.truthy("look") ? try await source(store, p, spec["look"]) : nil
        let kind = base.kind, mode = spec.truthy("mode") ? spec.string("mode") ?? "same" : "same", asked = facts?.objectValue ?? [:]
        var wanted = try CardFacts.clean(kind, asked.filter { !$0.value.isNull })
        for (k, v) in asked where v.isNull || v.stringValue == "" { wanted[k] = .null }  // entfernen
        var (fields, record) = try CardVariant.plan(base, mode: mode, change: spec.string("change") ?? "", facts: wanted, look: look?.1,
                                                    drawn: CardCast.drawn(q, base), lookDrawn: look.map { CardCast.drawn($0.0, $0.1) } ?? false)
        var probe = StudioCharacter(id: "")
        probe.kind = kind
        for (k, v) in fields { probe.extra[k] = v }
        probe.variant = record
        try CardVariant.check(probe, probe.looksText)
        if var o = record.objectValue {
            for (k, home) in [("of", q.id), ("look", look?.0.id ?? p.id)] where home != p.id {
                guard var part = o[k]?.objectValue, let id = part["asset_id"]?.stringValue, !id.isEmpty else { continue }
                guard let copy = await AssetStore.shared.duplicate(id, project: p.id) else {
                    let name = part["name"]?.stringValue ?? ""
                    throw StudioError(t("Das Bild von „\(name)“ gibt es nicht mehr.", "The picture of “\(name)” no longer exists."))
                }
                part["asset_id"] = .string(copy.id)
                o[k] = .object(part)
            }
            record = .object(o)
        }
        let known = details(p, q, base)
        var out = known.filter { ["kind", "style_id", "style"].contains($0.key) }
        if var settings = known["settings"]?.objectValue {
            // das Modell ihrer LoRA nimmt keine Bilder
            if record["of"]?["asset_id"]?.stringValue != nil, let m = CardModels.find(settings["model_id"]?.stringValue), m.references == 0 { settings["model_id"] = nil }
            if !settings.isEmpty { out["settings"] = .object(settings) }
        }
        out.merge(fields) { $1 }
        guard mode == "same" else {
            let word = ["vehicle": t("Fahrzeug", "Vehicle"), "prop": t("Requisit", "Prop"), "group": t("Gruppe", "Group")][kind] ?? t("Figur", "Character")
            out["name"] = .string("\(word) \(p.characters.filter { $0.kind == kind }.count + names.filter { $0.hasPrefix("\(word) ") }.count + 1)")
            return (out, record)
        }
        out["loras"] = known["loras"]
        out["language"] = .string(base.language.isEmpty ? "auto" : base.language)
        if q.id == p.id {
            out["voice"] = .string(base.voice); out["voice_text"] = .string(base.voiceText); out["accent"] = .string(base.accent)
            out["voice_from"] = base.voiceFrom.map(JSONValue.string) ?? .null
            out["voice_asset_id"] = base.voiceAssetID.map(JSONValue.string) ?? .null
            // Requisiten der Figur; ihre Fotos zeigen noch die alte Kleidung
            let props = Set(p.characters.filter { $0.id != base.id }.flatMap { $0.images.map(\.assetID) })
            out["refs"] = .array(base.refs.filter(props.contains).map(JSONValue.string))
        } else {
            out.merge(await voice(p, q, base)) { $1 }
        }
        let spoken = CardPrompts.spoken(base.name), stem = spoken.isEmpty ? t("Figur", "Character") : spoken
        let taken = Set(p.characters.map(\.name) + names)
        out["name"] = .string((2..<1000).lazy.map { "\(stem) (\($0))" }.first { !taken.contains($0) } ?? stem)
        return (out, record)
    }

    // MARK: Alle Karten

    /// Eine Karte aus irgendeinem Projekt, für Auswahlfenster und REST
    struct LibraryCard: Sendable, Identifiable {
        var project: String
        var projectName: String
        var card: StudioCharacter
        var picture: AssetRecord?
        var voice: AssetRecord?
        var said: String

        var id: String { "\(project).\(card.id)" }

        var json: JSONValue {
            .object(["project": .string(project), "project_name": .string(projectName), "id": .string(card.id), "name": .string(card.name), "kind": .string(card.kind),
                     "description": .string(card.looksText), "facts": .object(card.facts), "asset_id": picture.map { .string($0.id) } ?? .null,
                     "url": picture.map { .string($0.url) } ?? .null,
                     "loras": .array(card.loras.map { .object(["model_id": .string($0.modelID), "strength": .double($0.strength)]) }),
                     "voice": .bool(!card.voice.isEmpty || card.voiceFrom != nil || card.voiceAssetID != nil), "voice_url": voice.map { .string($0.url) } ?? .null,
                     "voice_asset_id": voice.map { .string($0.id) } ?? .null, "voice_text": .string(said),
                     "voice_language": .string(voice.map(VoiceLibrary.language) ?? ""), "accent": .string(card.accent)])
        }
    }

    /// Bild, das für eine Karte steht: das Hauptbild, sonst irgendein gewähltes
    static func face(_ c: StudioCharacter) -> AssetRecord? {
        (c.chosen("main") ?? c.images.first(where: \.chosen)).flatMap { AssetSnapshot.shared.get($0.assetID) }
    }

    /// Karten aller Projekte, das zuletzt geänderte zuerst
    static func library(_ store: StudioStore) async -> [LibraryCard] {
        await store.projects().flatMap { p in
            p.characters.map { c in
                let (record, said) = recording(p, c)
                return LibraryCard(project: p.id, projectName: p.name, card: c, picture: face(c), voice: record, said: said)
            }
        }
    }

    // MARK: Papierkorb

    /// Vorhandene Bilder, die für diese Karte erzeugt wurden (nicht von Hand übernommene oder hochgeladene)
    private static func made(_ c: StudioCharacter) -> [AssetRecord] { c.images.filter { $0.jobID != nil }.compactMap { AssetSnapshot.shared.get($0.assetID) } }

    /// Gelöschte Karten für den Verlauf, das zuletzt Gelöschte zuerst
    static func deleted(_ store: StudioStore) async -> [DeletedCard] {
        let rows = CardTrash.rows(store.directory)
        guard !rows.isEmpty else { return [] }
        let home = Dictionary(await store.projects().map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        return rows.compactMap { r in
            guard let c = r.card, home[r.project]?.characters.contains(where: { $0.id == r.id }) != true else { return nil }
            return DeletedCard(project: r.project, card: r.id, name: c.name, kind: c.kind, projectName: home[r.project]?.name ?? r.projectName,
                               projectExists: home[r.project] != nil, assetID: face(c)?.id, pictures: made(c).count, scenes: r.scenes, deletedAt: r.deletedAt,
                               expiresAt: r.expiresAt)
        }
    }

    /// Endgültig löschen; pictures: auch die für sie erzeugten Bilder, soweit sie nichts anderes nutzt
    static func deleteForever(_ store: StudioStore, _ pid: String, _ cid: String, pictures: Bool) async throws -> (pictures: Int, kept: Int, bytes: Int64) {
        guard let c = CardTrash.get(store.directory, pid, cid)?.card else {
            throw StudioError(t("Diese Karte gibt es nicht mehr.", "This card no longer exists."), notFound: true)
        }
        if let p = try? await store.load(pid), p.characters.contains(where: { $0.id == cid }) {
            throw StudioError(t("Die Karte ist wieder im Projekt; dort löschen.", "The card is back in its project; delete it there."))
        }
        CardTrash.drop(store.directory, pid, cid)
        guard pictures else { return (0, 0, 0) }
        let used = await store.usedAssetIDs().union(await JobQueue.shared.busyAssetIDs())
        var gone = 0, kept = 0, bytes: Int64 = 0
        for r in made(c) {
            if used.contains(r.id) { kept += 1; continue }
            if case .deleted(let freed) = await AssetDeletion.delete(r.id, forever: true) { gone += 1; bytes += freed }
        }
        return (gone, kept, bytes)
    }
}
