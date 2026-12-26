import Foundation

/// Einstellungen in den UserDefaults. Jeder Wert lässt sich beim Start überschreiben,
/// etwa für Tests: `open -n NVAI-open.app --args -serverPort 8110 -modelsDirectory ~/…/models`.
enum Settings {
    private static var defaults: UserDefaults { .standard }

    /// ~/Library/Application Support/NV-AI. Für Tests ein eigener Ordner (`-supportDirectory`), damit nichts zu den Daten des
    /// Nutzers kommt.
    static var appSupport: URL {
        if let path = defaults.string(forKey: "supportDirectory"), !path.isEmpty {
            return URL(fileURLWithPath: (path as NSString).expandingTildeInPath, isDirectory: true)
        }
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        return base.appendingPathComponent("NV-AI", isDirectory: true)
    }

    static var defaultAssetsDirectory: URL { appSupport.appendingPathComponent("assets", isDirectory: true) }

    /// Ablage der erzeugten Dateien samt Verlauf (index.json). Seit 0.4.8 wählbar (Nutzerwunsch 26.10.2026), sonst
    /// ~/Library/Application Support/NV-AI/assets. Wechseln über `AssetStore.relocate`, das die Dateien mitnimmt.
    static var assetsDirectory: URL {
        get {
            if let path = defaults.string(forKey: "assetsDirectory"), !path.isEmpty {
                return URL(fileURLWithPath: (path as NSString).expandingTildeInPath, isDirectory: true)
            }
            return defaultAssetsDirectory
        }
        set {
            if newValue.standardizedFileURL.path == defaultAssetsDirectory.standardizedFileURL.path {
                defaults.removeObject(forKey: "assetsDirectory")
            } else {
                defaults.set(newValue.standardizedFileURL.path, forKey: "assetsDirectory")
            }
        }
    }

    /// Wo die Modelle liegen. Der Ordner muss „models“ heißen: swift-transformers legt den
    /// Text-Encoder unter <Basis>/models/<Repo> ab und nimmt dafür den Elternordner als Basis.
    static var modelsDirectory: URL {
        get {
            if let path = defaults.string(forKey: "modelsDirectory"), !path.isEmpty {
                let url = URL(fileURLWithPath: (path as NSString).expandingTildeInPath, isDirectory: true)
                return normalizedModelsDirectory(url)
            }
            return appSupport.appendingPathComponent("models", isDirectory: true)
        }
        set { defaults.set(normalizedModelsDirectory(newValue).path, forKey: "modelsDirectory") }
    }

    static func normalizedModelsDirectory(_ url: URL) -> URL {
        url.lastPathComponent == "models" ? url : url.appendingPathComponent("models", isDirectory: true)
    }

    /// Port des lokalen Servers. 8100 wie NVAI-open unter Windows – die PhotoCraft-App sucht dort.
    static var serverPort: UInt16 {
        get {
            let value = defaults.integer(forKey: "serverPort")
            return (1024...65535).contains(value) ? UInt16(value) : 8100
        }
        set { defaults.set(Int(newValue), forKey: "serverPort") }
    }

    static var activeModelID: String? {
        get { defaults.string(forKey: "activeModelID") }
        set { defaults.set(newValue, forKey: "activeModelID") }
    }

    /// Verlustfreie Kopie der Clips von einer Remote-GPU neben dem Clip behalten (ProRes, rund 1 GB je Minute in 1080p): Aus ihr
    /// exportiert das Studio (seit 1.12.0)
    static var keepLossless: Bool {
        get { defaults.object(forKey: "keepLossless") as? Bool ?? true }
        set { defaults.set(newValue, forKey: "keepLossless") }
    }

    /// Lizenzen mit harter Grenze (MiniMax), für die der Nutzer eine eigene Genehmigung bestätigt hat; der Haken steht am Modell
    static var confirmedLicenses: [String] { defaults.stringArray(forKey: "confirmedLicenses") ?? [] }
    static func confirm(license: String, _ on: Bool) {
        let rest = confirmedLicenses.filter { $0 != license }
        defaults.set(on ? rest + [license] : rest, forKey: "confirmedLicenses")
    }

    /// Hugging-Face-Token für gesperrte Repos: FLUX.2 Klein braucht keinen, FLUX 3 und LTX-2.5 auf einer Remote-GPU schon.
    static var hfToken: String? {
        get { defaults.string(forKey: "hfToken").flatMap { $0.isEmpty ? nil : $0 } }
        set { defaults.set(newValue, forKey: "hfToken") }
    }
}
