import Foundation

/// Was die App für die Remote-GPU mitbringt (seit 1.12.0): das Rechenprogramm für den Server (der unveränderte Python-Teil von
/// NVAI-open), die Skripte zum Einrichten, die Paketliste und der Katalog. Alles erzeugt scripts/make-remote.py aus dem
/// Quelltext der Windows-Fassung, damit derselbe Server für beide taugt.
struct RemoteKit: Sendable {
    struct File: Sendable, Equatable {
        var path: String            // unter models/ auf dem Server
        var name: String
        var repo: String?
        var file: String?
        var url: String?
        var revision: String?
        var optional: String?
        var minCompute: Double?
        var maxCompute: Double?
        var maxRAM: Double?
        var maxVRAM: Double?

        init(_ j: JSONValue) {
            path = j["path"]?.stringValue ?? ""
            name = j["name"]?.stringValue ?? ""
            repo = j["repo"]?.stringValue
            file = j["file"]?.stringValue
            url = j["url"]?.stringValue
            revision = j["revision"]?.stringValue
            optional = j["optional"]?.stringValue
            minCompute = j["min_compute"]?.doubleValue
            maxCompute = j["max_compute"]?.doubleValue
            maxRAM = j["max_ram_gb"]?.doubleValue
            maxVRAM = j["max_vram_gb"]?.doubleValue
        }

        /// Braucht die Karte dieses Servers die Datei (registry.file_relevant)? Sonst lädt sie niemand.
        func fits(_ server: RemoteServer) -> Bool {
            if minCompute != nil || maxCompute != nil {
                guard let cap = server.card?.computeCap else { return false }
                if let lo = minCompute, cap < lo { return false }
                if let hi = maxCompute, cap >= hi { return false }
            }
            if let most = maxRAM { guard let ram = server.ramGB, Double(ram) <= most else { return false } }
            if let most = maxVRAM { guard let vram = server.card?.vramGB, vram > 0, vram <= most else { return false } }
            return true
        }
    }

    struct Model: Sendable, Identifiable {
        var id: String
        var names: Both
        var kind: String
        var family: String
        var sizeGB: Double
        var licenses: Both
        var commercial: Bool
        var about: Both
        var gated: [String]
        /// Harte Lizenzgrenze (ganze Länder ausgeschlossen, etwa MiniMax): Marke, Warnung und Name der Lizenz
        var badge: Both
        var warning: Both
        var licenseID: String?
        var files: [File]

        var name: String { names.text }
        var license: String { licenses.text }
        /// Grenze gilt, solange der Nutzer keine eigene Lizenz bestätigt hat
        var blocked: Bool { licenseID.map { !Settings.confirmedLicenses.contains($0) } ?? false }

        init(_ j: JSONValue) {
            id = j["id"]?.stringValue ?? ""
            names = Both(j["name"])
            kind = j["kind"]?.stringValue ?? ""
            family = j["family"]?.stringValue ?? ""
            sizeGB = j["size_gb"]?.doubleValue ?? 0
            licenses = Both(j["license"])
            commercial = j["commercial_ok"]?.boolValue ?? false
            about = Both(j["about"])
            gated = (j["gated"]?.arrayValue ?? []).compactMap(\.stringValue)
            badge = Both(j["badge"]); warning = Both(j["warning"]); licenseID = j["license_id"]?.stringValue
            files = (j["files"]?.arrayValue ?? []).map(File.init)
        }
    }

    /// Modelle dieses Macs, die es auch für NVIDIA-Karten gibt: So läuft ein Projekt vom Mac auf der Remote-GPU mit demselben Modell weiter
    private static let twins = ["ltx-2.5-distilled-q8": "ltx25-distilled", "ltx-2.3-distilled-int4": "ltx23", "stable-audio-3-medium-mlx8": "stable-audio-3-medium"]

    /// Kennung ohne die Fassung: „flux3-klein-int8“ → „flux3-klein“ (wie registry._VERSION)
    static func base(_ id: String) -> String {
        (twins[id] ?? id).replacingOccurrences(of: "-(nvfp4|int8|fp8|bf16|w4a8|fp16)(?=-|$)", with: "", options: .regularExpression)
    }

    /// Dasselbe Modell in seinen anderen Fassungen (NVFP4, INT8, FP8 …)
    func versions(of id: String, kind: String) -> [Model] {
        let name = Self.base(id)
        return models.filter { $0.id != id && $0.kind == kind && Self.base($0.id) == name }
    }

    /// Text in beiden Sprachen
    struct Both: Sendable {
        var de: String
        var en: String
        init(_ j: JSONValue?) { de = j?["de"]?.stringValue ?? ""; en = j?["en"]?.stringValue ?? "" }
        var text: String { t(de, en) }
    }

    struct Choice: Sendable, Identifiable {
        var id: String
        var recommended: Bool
        var commercial: Bool
        var note: Both
        var seconds: Double?
        var rough: Bool
        /// Wofür die Zeit gilt (Kennung aus setup_assistant, etwa video_5s_1080)
        var measured: String

        /// „je 5-s-Clip in 1080p“
        var per: String {
            switch measured {
            case "image_1024": return t("je Bild (1024²)", "per image (1024²)")
            case "image_1mp": return t("je Bild (1 MP)", "per image (1 MP)")
            case "image_512": return t("je Bild (512²)", "per image (512²)")
            case "video_5s_1080": return t("je 5-s-Clip in 1080p", "per 5 s clip at 1080p")
            case "video_5s_768": return t("je 5-s-Clip (1344 × 768)", "per 5 s clip (1344 × 768)")
            case "video_5s_720": return t("je 5-s-Clip (1280 × 720)", "per 5 s clip (1280 × 720)")
            case "video_5s_560": return t("je 5-s-Clip (1280 × 560)", "per 5 s clip (1280 × 560)")
            case "video_5s_480": return t("je 5-s-Clip (864 × 480)", "per 5 s clip (864 × 480)")
            case "video_2s_480": return t("je 2-s-Clip (832 × 480)", "per 2 s clip (832 × 480)")
            case "sfx_6s": return t("je 6-s-Klang", "per 6 s sound")
            case "music_60s": return t("je Minute Musik", "per minute of music")
            case "upscale_5s": return t("je 5-s-Video", "per 5 s video")
            default: return ""
            }
        }
    }

    struct Task: Sendable, Identifiable {
        var id: String              // video, start_images, speaking, image, music, sfx, photo
        var title: Both
        var reason: Both
        var models: [Choice]
    }

    struct Plan: Sendable {
        var computeCap: Double
        var vramGB: Double
        var tasks: [Task]
    }

    var version: String
    var comfyui: String
    var signature: String           // remote_setup.signature(): ComfyUI, Python und Pakete
    var appSignature: String        // Rechenprogramm
    var share: [String: Double]
    var packagesMB: Double
    var scripts: [String: String]
    var models: [Model]
    var plans: [Plan]
    var texts: JSONValue            // Anweisungen für das Sprachmodell (StudioOutline)
    var tips: JSONValue             // „Empfohlene Einstellungen“ je Aufgabe: [Titel DE, EN, Text DE, EN]

    /// Eine der drei Dateien aus Remote/build im Bündel (project.yml)
    static func url(_ name: String) -> URL? { Bundle.main.resourceURL?.appendingPathComponent(name) }

    static let shared: RemoteKit? = {
        guard let url = url("remote.json"), let data = try? Data(contentsOf: url), let j = JSON.parse(data) else {
            AppLog.error("Remote GPU: resources are missing in this build (scripts/make-remote.py)")
            return nil
        }
        return RemoteKit(
            version: j["version"]?.stringValue ?? "", comfyui: j["comfyui"]?.stringValue ?? "",
            signature: j["signature"]?.stringValue ?? "", appSignature: j["app_signature"]?.stringValue ?? "",
            share: (j["share"]?.objectValue ?? [:]).compactMapValues(\.doubleValue),
            packagesMB: j["packages_mb"]?.doubleValue ?? 6500,
            scripts: (j["scripts"]?.objectValue ?? [:]).compactMapValues(\.stringValue),
            models: (j["models"]?.arrayValue ?? []).map(Model.init),
            plans: (j["plans"]?.arrayValue ?? []).map { p in
                Plan(computeCap: p["compute_cap"]?.doubleValue ?? 0, vramGB: p["vram_gb"]?.doubleValue ?? 0,
                     tasks: (p["tasks"]?.arrayValue ?? []).map { x in
                         Task(id: x["task"]?.stringValue ?? "", title: Both(x["title"]), reason: Both(x["reason"]),
                              models: (x["models"]?.arrayValue ?? []).map { m in
                                  Choice(id: m["id"]?.stringValue ?? "", recommended: m["recommended"]?.boolValue ?? false,
                                         commercial: m["commercial_ok"]?.boolValue ?? false, note: Both(m["note"]),
                                         seconds: m["seconds"]?.doubleValue, rough: m["rough"]?.boolValue ?? false, measured: m["of"]?["de"]?.stringValue ?? "")
                              })
                     })
            },
            texts: j["texts"] ?? .null, tips: j["tips"] ?? .null)
    }()

    static func get() throws -> RemoteKit {
        guard let kit = shared else {
            throw RemoteError(.setup, t("Diesem Bau von NVAI-open fehlen die Dateien für die Remote-GPU. Bitte die fertige Fassung von GitHub laden.",
                                        "This build of NVAI-open lacks the files for the remote GPU. Please use the finished version from GitHub."))
        }
        return kit
    }

    /// Skript mit eingesetzten Werten (`@NAME@`)
    static func script(_ name: String, _ fill: [String: String] = [:]) throws -> String {
        guard var text = try get().scripts[name] else { throw RemoteError(.setup, "script \(name)") }
        for (k, v) in fill { text = text.replacingOccurrences(of: "@\(k)@", with: v) }
        return text
    }

    /// Nach Kennung, weil Leiste und Karten des Studios bei jedem Zeichnen fragen
    private static let byID: [String: Model] = Dictionary((shared?.models ?? []).map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })

    func model(_ id: String) -> Model? { Self.byID[id] }

    /// Vorschlag für die Karte dieses Servers: die nächstkleinere Stufe, für die er vorab berechnet wurde
    func plan(for card: RemoteServer.Card?) -> Plan? {
        guard let card, !plans.isEmpty else { return nil }
        let cap = card.computeCap ?? 8.9
        let caps = Set(plans.map(\.computeCap)).sorted()
        let group = caps.last { $0 <= cap + 0.01 } ?? caps[0]
        let steps = plans.filter { $0.computeCap == group }.sorted { $0.vramGB < $1.vramGB }
        // 32 GB melden sich als 31,99 GB: ein halbes GB Spielraum
        return steps.last { $0.vramGB <= card.vramGB + 0.5 } ?? steps.first
    }
}

extension JSONValue {
    /// „1“, „1.0“ und Zahlen: Ausgaben von Skripten sind immer Text
    static func number(_ text: String?) -> Double? { text.flatMap { Double($0.trimmingCharacters(in: .whitespaces)) } }
}
