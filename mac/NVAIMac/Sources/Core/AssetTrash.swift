import Foundation

/// Papierkorb des Verlaufs, wie server/nvai/asset_trash.py unter Windows (seit 1.15.0): Was jemand im Verlauf löscht, liegt noch
/// einen Tag unter <Ablage>/.papierkorb/<ID>/ (derselbe Datenträger, also ohne Kopieren); die Einträge stehen daneben in einer
/// index.json. Verlauf, Studio und Aufträge sehen sie nicht mehr. Gelöschte Charakterkarten: CardTrash.
enum AssetTrash {
    static let keep = CardTrash.keep
    static let folder = ".papierkorb"

    struct Item: Codable, Sendable, Identifiable, Equatable {
        var record: AssetRecord
        var deletedAt: Double
        var bytes: Int64

        var id: String { record.id }
        var expiresAt: Double { deletedAt + AssetTrash.keep }
        /// Wo die Datei jetzt liegt
        var url: URL { AssetTrash.place(Settings.assetsDirectory, id).appendingPathComponent((record.filename as NSString).lastPathComponent) }

        /// Wie ein Eintrag aus GET /api/trash unter Windows
        var json: [String: Any] {
            ["id": id, "kind": record.kind, "name": record.filename, "folder": "", "prompt": record.prompt,
             "url": "/files/\(AssetTrash.folder)/\(id)/\(record.filename)", "width": record.meta["width"]?.any ?? NSNull(),
             "height": record.meta["height"]?.any ?? NSNull(), "model_id": record.modelID, "created_at": record.createdAt,
             "bytes": bytes, "deleted_at": deletedAt, "expires_at": expiresAt]
        }
    }

    static func root(_ directory: URL) -> URL { directory.appendingPathComponent(folder, isDirectory: true) }

    /// Ordner eines Eintrags; die Kennung kommt auch von außen (REST), deshalb nur einfache Zeichen
    static func place(_ directory: URL, _ id: String) -> URL {
        root(directory).appendingPathComponent(String(id.map { $0.isASCII && ($0.isLetter || $0.isNumber || "_-".contains($0)) ? $0 : "_" }.prefix(80)), isDirectory: true)
    }

    private static func index(_ directory: URL) -> URL { root(directory).appendingPathComponent("index.json") }

    static func read(_ directory: URL) -> [Item] {
        guard let data = try? Data(contentsOf: index(directory)) else { return [] }
        return (try? JSONDecoder().decode([Item].self, from: data)) ?? []
    }

    static func write(_ items: [Item], _ directory: URL) {
        let fm = FileManager.default
        guard !items.isEmpty else {
            try? fm.removeItem(at: root(directory))
            return
        }
        do {
            try fm.createDirectory(at: root(directory), withIntermediateDirectories: true)
            try JSONEncoder().encode(items).write(to: index(directory), options: .atomic)
        } catch {
            AppLog.error("Trash index not saved: \(error.localizedDescription)")
        }
    }
}
