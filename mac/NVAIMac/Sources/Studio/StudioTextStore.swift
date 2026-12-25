import Foundation

/// Eigene Vorlagen für Textblöcke in allen Projekten (seit 1.11.0, unter Windows seit 1.10.0 text_presets.py): Name und
/// alles außer Text und Zeit, abgelegt als text_presets.json im Datenordner, dieselbe Form wie unter Windows.
final class StudioTextStore: @unchecked Sendable {
    static let shared = StudioTextStore(file: Settings.appSupport.appendingPathComponent("text_presets.json"))
    static let nameMax = 60, countMax = 200

    private let file: URL
    private let lock = NSRecursiveLock()
    /// Meldet Änderungen an die Oberfläche (auch aus REST)
    static let changed = Notification.Name("nvai.studio.text-presets")

    init(file: URL) { self.file = file }

    func rows() -> [StudioTextPreset] {
        lock.lock()
        defer { lock.unlock() }
        guard var data = try? Data(contentsOf: file) else { return [] }
        if data.starts(with: [0xEF, 0xBB, 0xBF]) { data = data.dropFirst(3) }
        return (JSON.parse(data)?.arrayValue ?? []).compactMap { r in
            guard let id = r["id"]?.stringValue, !id.isEmpty, let name = r["name"]?.stringValue, !name.isEmpty,
                  let look = r["look"]?.objectValue else { return nil }
            return StudioTextPreset(id: id, name: name, look: look)
        }
    }

    private func write(_ rows: [StudioTextPreset]) throws {
        let data = JSONValue.array(rows.map(\.json))
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .withoutEscapingSlashes, .sortedKeys]
        try FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        try encoder.encode(data).write(to: file, options: .atomic)
        DispatchQueue.main.async { NotificationCenter.default.post(name: Self.changed, object: nil) }
    }

    private func checked(_ name: String?, _ rows: [StudioTextPreset], own: String? = nil) throws -> String {
        let text = String((name ?? "").split(whereSeparator: \.isWhitespace).joined(separator: " ").prefix(Self.nameMax))
        guard !text.isEmpty else { throw StudioError(t("Die Vorlage braucht einen Namen.", "The preset needs a name.")) }
        let key = text.lowercased()
        guard !StudioTextPresets.names.contains(key), !rows.contains(where: { $0.name.lowercased() == key && $0.id != own }) else {
            throw StudioError(t("Eine Vorlage „\(text)“ gibt es schon.", "There already is a preset \"\(text)\"."))
        }
        return text
    }

    private var gone: StudioError { StudioError(t("Diese Vorlage gibt es nicht mehr.", "This preset no longer exists.")) }

    /// Neue Vorlage; mit `id` kommt eine eben gelöschte unter derselben Kennung zurück.
    @discardableResult
    func add(name: String?, look: [String: JSONValue], id: String? = nil) throws -> StudioTextPreset {
        lock.lock()
        defer { lock.unlock() }
        let all = rows()
        guard all.count < Self.countMax else {
            throw StudioError(t("Mehr als \(Self.countMax) Vorlagen gehen nicht.", "There can be at most \(Self.countMax) presets."))
        }
        let free = id.map { $0.hasPrefix("tp_") && !all.contains { r in r.id == id } } ?? false
        let row = StudioTextPreset(id: free ? id! : Studio.newID("tp"), name: try checked(name, all), look: look)
        try write(all + [row])
        return row
    }

    /// Umbenennen oder mit neuen Einstellungen überschreiben
    @discardableResult
    func change(_ id: String, name: String? = nil, look: [String: JSONValue]? = nil) throws -> StudioTextPreset {
        lock.lock()
        defer { lock.unlock() }
        var all = rows()
        guard let i = all.firstIndex(where: { $0.id == id }) else { throw gone }
        if let name { all[i].name = try checked(name, all, own: id) }
        if let look { all[i].look = look }
        try write(all)
        return all[i]
    }

    @discardableResult
    func remove(_ id: String) throws -> StudioTextPreset {
        lock.lock()
        defer { lock.unlock() }
        var all = rows()
        guard let i = all.firstIndex(where: { $0.id == id }) else { throw gone }
        let row = all.remove(at: i)
        try write(all)
        return row
    }
}

extension StudioTextPreset {
    var json: JSONValue { .object(["id": .string(id), "name": .string(name), "look": .object(look)]) }
}
