import Foundation

/// REST der Charakterkarten, Pfade und Antworten wie im Windows-Server (main.py): Karten aller Projekte, gelöschte Karten,
/// Arten und Stile, Prompts, Bilder, Gesicht, Blatt und die Vorlagen fürs Startbild.
enum CardRoutes {
    /// `/api/studio/cards…`, `/api/studio/cast…`, `/api/studio/lora-figure/…`; nil: kein Weg der Karten
    static func handle(_ req: HTTPRequest, _ store: StudioStore, _ path: [String]) async throws -> HTTPResponse? {
        let body = req.json?.objectValue ?? [:]
        switch (req.method, path.first ?? "", path.count) {
        case ("GET", "cards", 1):
            return .json(JSONValue.array(await CardSource.library(store).map(\.json)).any)
        case ("GET", "cards", 2) where path[1] == "deleted":
            return .json(JSONValue.array(await CardSource.deleted(store).map(\.json)).any)
        case ("DELETE", "cards", 4) where path[1] == "deleted":
            let pictures = ["1", "true", "yes", "on"].contains(req.query["pictures"]?.lowercased() ?? "")
            let r = try await CardSource.deleteForever(store, path[2], path[3], pictures: pictures)
            return .json(["ok": true, "pictures": r.pictures, "kept": r.kept, "freed_mb": (Double(r.bytes) / 1e5).rounded() / 10])
        case ("GET", "lora-figure", 2...):
            // Kennungen eigener LoRAs können einen Schrägstrich enthalten
            let id = path.dropFirst().joined(separator: "/"), given = try CardSource.lora(id)
            return .json(["model_id": id, "name": given["name"]?.stringValue ?? "", "description": "", "picture": false])
        case ("GET", "cast", 1):
            return .json(catalog.any)
        case ("POST", "cast", 2) where path[1] == "prompt":
            let kind = body.string("kind") ?? "person"
            guard CardFacts.kinds.contains(kind) else {
                throw StudioError(t("Angabe kind: möglich sind \(CardFacts.kinds.joined(separator: ", ")).", "Detail kind: possible are \(CardFacts.kinds.joined(separator: ", "))."))
            }
            var c = StudioCharacter(id: "")
            c.kind = kind
            c.looksText = body.string("description") ?? ""
            c.facts = try CardFacts.clean(kind, body["facts"]?.objectValue ?? [:])
            let style = StudioStyles.resolve(body.string("style"), body.string("style_text"))
            let prompt = try CardPrompts.build(c, "main", withMain: false, style: style, mine: body["photo"]?.boolValue == true ? [0] : [])
            return .json(["looks": CardFacts.looks(c), "prompt": prompt])
        default:
            return nil
        }
    }

    /// `/api/studio/projects/{pid}/characters/{cid}/…` und `…/cast/start-refs`
    static func project(_ req: HTTPRequest, _ store: StudioStore, _ pid: String, _ rest: [String]) async throws -> HTTPResponse? {
        let body = req.json?.objectValue ?? [:]
        if rest == ["cast", "start-refs"] {
            let p = try await store.load(pid)
            let picks = (body["picks"]?.arrayValue ?? []).compactMap { x -> CardCast.Pick? in
                (x["character_id"]?.stringValue ?? x.stringValue).map { CardCast.Pick(id: $0, roles: x["roles"]?.arrayValue?.compactMap(\.stringValue)) }
            }
            let m = try model(body.string("model_id"))
            let r = try CardCast.startRefs(p, picks, m, limit: body["limit"]?.intValue, offset: max(0, min(15, body["offset"]?.intValue ?? 0)),
                                           CardModels.environment(CardModels.all))
            return .json(r.json.any)
        }
        guard rest.count == 3, rest[0] == "characters" else { return nil }
        let cid = rest[1]
        switch rest[2] {
        case "prompt":
            let p = try await store.load(pid), role = body.string("role") ?? "main"
            guard let c = p.characters.first(where: { $0.id == cid }) else { throw StudioError(t("Karte nicht gefunden.", "Card not found."), notFound: true) }
            guard CardPrompts.role(c.kind, role) != nil else {
                throw StudioError(t("Ansicht \(role) gibt es bei dieser Art nicht.", "No view \(role) for this kind."))
            }
            return .json(["role": role, "prompt": try CardJobs.prompt(p, c, role), "own": !(c.prompts[role] ?? "").isEmpty])
        case "generate":
            return .json(try await CardJobs.generate(store, pid, cid, CardJobs.Run(body)).any)
        case "face":
            return .json(["job": try await CardJobs.face(store, pid, cid, body.string("image_id") ?? "")])
        case "sheet":
            return .json(try await CardJobs.sheet(store, pid, cid).any)
        default:
            return nil
        }
    }

    /// Bildmodell für die Vorlagen: das genannte, sonst das erste, das welche nimmt
    private static func model(_ id: String?) throws -> CardModel? {
        guard let id, !id.isEmpty else { return CardModels.active.first { $0.references > 0 } ?? CardModels.active.first }
        guard let m = CardModels.find(id) else { throw StudioError(t("Modell \(id) ist nicht geladen.", "Model \(id) is not downloaded.")) }
        return m
    }

    /// Arten mit Ansichten und Angaben, Größe des Blatts, Stile
    private static var catalog: JSONValue {
        let kinds = CardPrompts.roles.map { kind, roles -> (String, JSONValue) in
            (kind, .array(roles.map {
                .object(["role": .string($0.id), "width": .int($0.width), "height": .int($0.height), "main": .bool($0.id == "main"),
                         "face_fix": .bool(CardPrompts.faceFixRoles.contains("\(kind)/\($0.id)"))])
            }))
        }
        let facts = CardFacts.facts.map { kind, list in (kind, JSONValue.array(list.map(\.json))) }
        let styles = StudioStyles.all.map { s -> JSONValue in
            .object(["id": .string(s.id), "label": .string(s.label), "image": .string(s.image), "video": .string(s.video)])
        }
        return .object(["facts": .object(Dictionary(uniqueKeysWithValues: facts)), "kinds": .object(Dictionary(uniqueKeysWithValues: kinds)),
                        "sheet": .object(["width": .int(Int(CardSheet.maxWidth)), "height": .int(Int(CardSheet.maxHeight))]), "styles": .array(styles)])
    }
}
