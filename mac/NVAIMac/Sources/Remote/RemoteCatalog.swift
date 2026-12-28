import Foundation

/// Was die Modelle auf dem Server können (Größen, Referenzen, Endbild, Ton, LoRAs …). Das sagt das Rechenprogramm dort selbst
/// (GET /api/models, wie unter Windows); gemerkt je Server und Sprache, damit es auch bei angehaltenem Server zu sehen ist.
final class RemoteCatalog: @unchecked Sendable {
    static let shared = RemoteCatalog()

    private let lock = NSLock()
    private var lists: [String: [JSONValue]] = [:]     // "<server>_<sprache>"
    private var rows: [String: [String: JSONValue]] = [:]   // dieselben nach Kennung
    private var onChange: (@Sendable () -> Void)?

    func setOnChange(_ handler: @escaping @Sendable () -> Void) { lock.withLock { onChange = handler } }

    private func file(_ key: String) -> URL { RemoteStore.folder.appendingPathComponent("katalog_\(key).json") }

    /// Alle Einträge des Rechenprogramms, leer, solange es dort noch nie lief
    func all(_ id: String, _ lang: Lang = .current) -> [JSONValue] {
        let key = "\(id)_\(lang.rawValue)"
        if let list = lock.withLock({ lists[key] }) { return list }
        let read = (try? Data(contentsOf: file(key))).flatMap { JSON.parse($0)?.arrayValue } ?? []
        lock.withLock { lists[key] = read; rows[key] = Self.byID(read) }
        return read
    }

    private static func byID(_ list: [JSONValue]) -> [String: JSONValue] {
        Dictionary(list.compactMap { x in x["id"]?.stringValue.map { ($0, x) } }, uniquingKeysWith: { a, _ in a })
    }

    func model(_ id: String, _ model: String, _ lang: Lang = .current) -> JSONValue? {
        let key = "\(id)_\(lang.rawValue)"
        if let known = lock.withLock({ rows[key] }) { return known[model] }
        _ = all(id, lang)
        return lock.withLock { rows[key]?[model] }
    }

    /// Einmal holen, solange sie fehlt: nach dem Anmelden oder Einrichten, damit „Generieren“ gleich die echten Größen und Zusätze zeigt.
    /// Nur auf einem laufenden, fertig eingerichteten Server: Das startet dort höchstens das Rechenprogramm, nie den Server selbst.
    func first(_ id: String) {
        guard all(id).isEmpty, (try? RemoteStore.shared.get(id))?.ready == true, RemoteSnapshot.shared.isConnected(id) else { return }
        Task.detached { try? await RemoteHosts.shared.host(id).ensure() }
    }

    /// Neu lesen, in beiden Sprachen
    func refresh(_ id: String) async {
        for lang in [Lang.de, .en] {
            guard let got = try? await Lang.$request.withValue(lang, operation: {
                try await RemoteHosts.shared.host(id).call("GET", "/api/models", timeout: 90)
            }), let list = got.arrayValue, !list.isEmpty else { continue }
            let key = "\(id)_\(lang.rawValue)"
            let same = lock.withLock { () -> Bool in
                defer { lists[key] = list; rows[key] = Self.byID(list) }
                return lists[key] == list
            }
            if !same {
                try? JSON.data(JSONValue.array(list).any).write(to: file(key), options: .atomic)
                lock.withLock { onChange }?()
            }
        }
    }

    func drop(_ id: String) {
        for lang in ["de", "en"] {
            lock.withLock { lists["\(id)_\(lang)"] = nil; rows["\(id)_\(lang)"] = nil }
            try? FileManager.default.removeItem(at: file("\(id)_\(lang)"))
        }
    }
}
