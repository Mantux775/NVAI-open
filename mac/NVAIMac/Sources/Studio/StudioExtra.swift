import Foundation

// Angaben, die diese Fassung nicht kennt, bleiben erhalten (seit 1.11.0). Vorher las die Mac-App ein Windows-Projekt,
// merkte sich nur ihre eigenen Felder und schrieb beim nächsten Speichern den Rest weg: Textspur, Look, Charakterkarten,
// Untertitel aus der Aufnahme, rückwärts laufende Clips. Jeder Typ hält sie in `extra` und schreibt sie unverändert mit.

struct StudioAnyKey: CodingKey {
    let stringValue: String
    var intValue: Int? { nil }
    init(_ name: String) { stringValue = name }
    init?(stringValue: String) { self.stringValue = stringValue }
    init?(intValue: Int) { return nil }
}

extension Decoder {
    /// Alle Schlüssel dieses Objekts, die nicht in `known` stehen, mit ihren Werten.
    func unknown<K: CodingKey & CaseIterable>(besides known: K.Type) throws -> [String: JSONValue] {
        let names = Set(K.allCases.map { $0.stringValue })
        let c = try container(keyedBy: StudioAnyKey.self)
        var out: [String: JSONValue] = [:]
        for key in c.allKeys where !names.contains(key.stringValue) {
            out[key.stringValue] = try c.decode(JSONValue.self, forKey: key)
        }
        return out
    }
}

extension Encoder {
    func encode(unknown extra: [String: JSONValue]) throws {
        guard !extra.isEmpty else { return }
        var c = container(keyedBy: StudioAnyKey.self)
        for (key, value) in extra { try c.encode(value, forKey: StudioAnyKey(key)) }
    }
}
