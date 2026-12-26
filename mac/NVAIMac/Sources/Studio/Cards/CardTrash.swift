import Foundation

/// Papierkorb der Charakterkarten, wie server/nvai/card_trash.py unter Windows (dieselben Dateien): Eine Karte ist im Studio
/// und unter Generieren derselbe Eintrag. Gelöscht liegt sie samt ihren Plätzen in den Szenen noch einen Tag unter
/// studio/papierkorb/karten; der Verlauf zeigt sie oben, holt sie zurück oder löscht sie endgültig. Der Eintrag bleibt auch
/// liegen, wenn „Rückgängig“ die Karte zurückbringt: Gezeigt wird er nur, solange sie im Projekt fehlt, und „Wiederholen“
/// braucht ihn wieder.
enum CardTrash {
    static let keep: TimeInterval = 24 * 3600

    struct Row: Sendable, Equatable {
        var raw: [String: JSONValue]

        var project: String { raw["project"]?.stringValue ?? "" }
        var projectName: String { raw["project_name"]?.stringValue ?? "" }
        var id: String { raw["card"]?["id"]?.stringValue ?? "" }
        var deletedAt: Double { raw["deleted_at"]?.doubleValue ?? 0 }
        var expiresAt: Double { deletedAt + CardTrash.keep }
        var scenes: Int { raw["scenes"]?.arrayValue?.count ?? 0 }
        var card: StudioCharacter? {
            guard let c = raw["card"], let data = try? JSONEncoder().encode(c) else { return nil }
            return try? JSONDecoder().decode(StudioCharacter.self, from: data)
        }
    }

    private static func folder(_ root: URL) -> URL {
        root.appendingPathComponent("papierkorb", isDirectory: true).appendingPathComponent("karten", isDirectory: true)
    }

    private static func file(_ root: URL, _ pid: String, _ cid: String) -> URL {
        func plain(_ s: String) -> String {
            String(s.map { $0.isASCII && ($0.isLetter || $0.isNumber || "_-".contains($0)) ? $0 : "_" }.prefix(60))
        }
        return folder(root).appendingPathComponent("\(plain(pid)).\(plain(cid)).json")
    }

    /// Szenen, in denen die Karte zu sehen ist (at = ihr Platz in der Liste) oder spricht
    static func places(_ p: StudioProject, _ cid: String) -> [JSONValue] {
        p.scenes.compactMap { s in
            let seen = (s.params["characters"]?.arrayValue ?? []).compactMap(\.stringValue), speaks = s.params["character"]?.stringValue == cid
            guard seen.contains(cid) || speaks else { return nil }
            return .object(["id": .string(s.id), "at": seen.firstIndex(of: cid).map(JSONValue.int) ?? .null, "speaks": .bool(speaks)])
        }
    }

    private static func write(_ root: URL, _ p: StudioProject, _ card: JSONValue, _ cid: String, _ rest: [String: JSONValue]) throws {
        try FileManager.default.createDirectory(at: folder(root), withIntermediateDirectories: true)
        let row = rest.merging(["card": card, "project": .string(p.id), "project_name": .string(p.name), "folder": .string(p.folder ?? "")]) { a, _ in a }
        try JSONEncoder().encode(JSONValue.object(row)).write(to: file(root, p.id, cid), options: .atomic)
    }

    /// Karte ablegen, bevor sie das Projekt verlässt; eine ältere Ablage derselben Karte ersetzt sie
    static func put(_ root: URL, _ p: StudioProject, _ c: StudioCharacter) throws {
        guard let card = JSON.parse(try JSONEncoder().encode(c)) else { return }
        try write(root, p, card, c.id, ["index": .int(p.characters.firstIndex { $0.id == c.id } ?? 0), "scenes": .array(places(p, c.id)),
                                        "deleted_at": .double(Date().timeIntervalSince1970)])
    }

    /// Die Karte kam in ein anderes Projekt (ihres gibt es nicht mehr): Der Eintrag gehört nun dorthin
    static func move(_ root: URL, _ r: Row, _ p: StudioProject) throws {
        guard let card = r.raw["card"] else { return }
        try write(root, p, card, r.id, ["index": .int(p.characters.count), "scenes": .array([]), "deleted_at": .double(r.deletedAt)])
        drop(root, r.project, r.id)
    }

    private static func read(_ url: URL) -> Row? {
        guard let data = try? Data(contentsOf: url), let raw = JSON.parse(data)?.objectValue else { return nil }
        let r = Row(raw: raw)
        return r.id.isEmpty || r.project.isEmpty || r.deletedAt <= 0 ? nil : r
    }

    /// Was noch keinen Tag her ist, das zuletzt Gelöschte zuerst; Älteres verschwindet dabei von der Platte
    static func rows(_ root: URL) -> [Row] {
        let now = Date().timeIntervalSince1970
        let files = (try? FileManager.default.contentsOfDirectory(at: folder(root), includingPropertiesForKeys: nil)) ?? []
        return files.filter { $0.pathExtension == "json" }.compactMap { url -> Row? in
            guard let r = read(url), now - r.deletedAt <= keep else {
                try? FileManager.default.removeItem(at: url)
                return nil
            }
            return r
        }.sorted { $0.deletedAt > $1.deletedAt }
    }

    static func get(_ root: URL, _ pid: String, _ cid: String) -> Row? {
        guard let r = read(file(root, pid, cid)), Date().timeIntervalSince1970 - r.deletedAt <= keep else { return nil }
        return r
    }

    static func drop(_ root: URL, _ pid: String, _ cid: String) { try? FileManager.default.removeItem(at: file(root, pid, cid)) }

    /// Nach einem Befehl, vor dem Speichern: gelöschte Karten ablegen, zurückgeholte in ihr neues Projekt umtragen
    static func follow(_ root: URL, _ name: String, _ a: StudioParams, before: StudioProject, after: StudioProject) throws {
        let steps = name == "batch" ? (a["commands"]?.arrayValue ?? []).map { ($0["command"]?.stringValue ?? "", $0["params"]?.objectValue ?? [:]) } : [(name, a)]
        for (command, params) in steps {
            if command == "character.delete", let c = before.characters.first(where: { $0.id == params.string("id") }),
               !after.characters.contains(where: { $0.id == c.id }) {
                try put(root, before, c)
            }
            if command == "character.restore", let raw = params[StudioCommands.prepared]?["row"]?.objectValue {
                let r = Row(raw: raw)
                if r.project != after.id { try move(root, r, after) }
            }
        }
    }
}

/// Eine gelöschte Karte, wie der Verlauf sie zeigt
struct DeletedCard: Sendable, Equatable, Identifiable {
    var project: String
    var card: String
    var name: String
    var kind: String
    var projectName: String
    var projectExists: Bool
    var assetID: String?
    /// Für sie erzeugte Bilder, die es noch gibt
    var pictures: Int
    var scenes: Int
    var deletedAt: Double
    var expiresAt: Double

    var id: String { "\(project).\(card)" }

    var json: JSONValue {
        let r = assetID.flatMap { AssetSnapshot.shared.get($0) }
        return .object(["project": .string(project), "id": .string(card), "name": .string(name), "kind": .string(kind),
                        "project_name": .string(projectName), "project_exists": .bool(projectExists), "folder": .string(""),
                        "asset_id": assetID.map(JSONValue.string) ?? .null, "url": r.map { .string($0.url) } ?? .null, "pictures": .int(pictures),
                        "scenes": .int(scenes), "deleted_at": .double(deletedAt), "expires_at": .double(expiresAt)])
    }
}
