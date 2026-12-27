import Foundation

/// Projektpakete wie unter Windows (studio.build_package / import_package): ein ZIP ohne Kompression mit dem Manifest
/// nvai-studio.json (Projekt und Asset-Einträge) und den Dateien unter files/. Dieselbe Datei wandert in beide
/// Richtungen; Assets behalten ihre ID, was es schon gibt, wird nicht doppelt kopiert.
enum StudioPackage {
    static let format = "nvai-studio"
    static let manifestName = "nvai-studio.json"

    private static func safe(_ name: String) -> Bool {
        name.range(of: "^[A-Za-z0-9][A-Za-z0-9._-]{0,150}$", options: .regularExpression) != nil
    }

    /// Alle Assets, die das Projekt braucht: Clips, Takes, Bild- und Tonvorgaben der Szenen, Stimmaufnahmen von
    /// Sprecher-Szenen und (seit 0.5.5) Figuren. Die LoRA-Dateien der Figuren sind Modelle und kommen nicht ins Paket.
    /// Was eine Figur an Dateien braucht: ihre Aufnahme, Bilder und Vorlagen der Karte, die Bilder, aus denen eine Variante entstand
    static func cardAssets(_ c: StudioCharacter) -> Set<String> {
        Set(([c.voiceAssetID ?? ""] + c.images.map(\.assetID) + c.refs + CardVariant.pictures(c)).filter { !$0.isEmpty })
    }

    static func usedAssets(_ p: StudioProject) -> [String] {
        var ids = Set(p.clips.map(\.assetID)).union(p.clips.map(\.source))
        func add(_ v: JSONValue?) {
            if let v = v?.stringValue, !v.isEmpty { ids.insert(v) }
        }
        func addAll(_ v: JSONValue?) { v?.arrayValue?.forEach { add($0) } }
        for s in p.scenes {
            ids.formUnion(s.takes)
            for key in sceneAssets { add(s.params[key]) }
            addAll(s.params["reference_asset_ids"])
            // was ein Wechsel des Wegs aus der Szene nahm, das Quellbild einer Fassung in anderem Format und die nicht
            // gewählten Startbilder: Projekte aus NVAI-open für Windows bringen sie mit (seit 1.11.0)
            for key in ["image_asset_id", "end_image_asset_id", "guide_asset_id"] { add(s.params["way_kept"]?[key]) }
            for v in [s.params["reframe"], s.params["reframe"]?["end"]] { add(v?["source"]) }
            // bis zum Ende des Schärfens gilt der Ausschnitt selbst
            if StudioReframe.isOpen(s) { for v in [s.params["reframe"], s.params["reframe"]?["end"]] { add(v?["strip"]) } }
            addAll(s.extra["start_made"])
            addAll(s.extra["start_run"]?["variants"])
        }
        for c in p.characters { ids.formUnion(cardAssets(c)) }
        return ids.sorted()
    }

    /// Felder einer Szene, die auf eine Datei zeigen (SCENE_ASSETS in server/nvai/studio.py)
    static let sceneAssets = ["image_asset_id", "end_image_asset_id", "guide_asset_id", "audio_asset_id", "voice_asset_id",
                              "extend_asset_id", "face_ref_asset_id", "edit_person_asset_id", "print_ref_asset_id", "print_mask_asset_id",
                              "controlnet_image_asset_id"]

    private static func entries(_ p: StudioProject) -> [(record: AssetRecord, url: URL)] {
        usedAssets(p).compactMap { id in
            guard let r = AssetSnapshot.shared.get(id) else { return nil }
            let url = AssetStore.shared.fileURL(r.filename)
            return FileManager.default.fileExists(atPath: url.path) ? (r, url) : nil  // gelöscht: Clip steht als fehlend
        }
    }

    /// Große Dateien neben einem Clip, die nur auf Wunsch mitgehen: die verlustfreie Kopie (ProRes) und die erste Stufe eines Entwurfs,
    /// aus der auch ein anderer Rechner fertig rechnet
    private static let extras = [(key: "master", ext: "mov"), (key: "latent", ext: "safetensors")]

    private static func extra(_ r: AssetRecord, _ key: String) -> URL? {
        guard let name = r.meta[key]?.stringValue, safe(name) else { return nil }
        let url = AssetStore.shared.fileURL(name)
        return FileManager.default.fileExists(atPath: url.path) ? url : nil
    }

    /// Größe des Pakets für das Menü, dazu, was die verlustfreien Kopien ausmachen
    static func info(_ p: StudioProject) -> (files: Int, bytes: Int64, masterBytes: Int64) {
        let files = entries(p)
        func size(_ url: URL) -> Int64 { (try? FileManager.default.attributesOfItem(atPath: url.path)[.size] as? Int64) ?? 0 }
        return (files.count, files.reduce(Int64(0)) { $0 + size($1.url) },
                files.reduce(Int64(0)) { sum, e in sum + extras.compactMap { extra(e.record, $0.key) }.reduce(Int64(0)) { $0 + size($1) } })
    }

    static func fileName(_ p: StudioProject) -> String {
        let slug = p.name.replacingOccurrences(of: "[^\\w.-]+", with: "_", options: .regularExpression)
            .trimmingCharacters(in: CharacterSet(charactersIn: "._"))
        return "\(slug.isEmpty ? p.id : slug).nvai-studio.zip"
    }

    /// ZIP nach `out` schreiben, auf Wunsch mit den verlustfreien Kopien.
    static func build(_ p: StudioProject, masters: Bool = false, to out: URL) throws {
        let fm = FileManager.default
        let stage = fm.temporaryDirectory.appendingPathComponent("nvai-package-\(UUID().uuidString)", isDirectory: true)
        let files = stage.appendingPathComponent("files", isDirectory: true)
        try fm.createDirectory(at: files, withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: stage) }
        var assets: [JSONValue] = []
        func pack(_ url: URL) throws -> String {
            let target = files.appendingPathComponent(url.lastPathComponent)
            if !fm.fileExists(atPath: target.path) {
                do { try fm.linkItem(at: url, to: target) } catch { try fm.copyItem(at: url, to: target) }
            }
            return url.lastPathComponent
        }
        for (r, url) in entries(p) {
            let name = try pack(url)
            var meta = r.meta
            meta["preview"] = nil
            for x in extras { meta[x.key] = try masters ? extra(r, x.key).map { .string(try pack($0)) } : nil }
            assets.append(.object(["id": .string(r.id), "kind": .string(r.kind), "filename": .string(name),
                                   "prompt": .string(r.prompt), "model_id": .string(r.modelID), "meta": .object(meta),
                                   "created_at": .double(r.createdAt)]))
        }
        let project = JSON.parse(try StudioStore.encode(p)) ?? .null
        let manifest: JSONValue = .object(["format": .string(format), "version": .int(1),
                                           "exported_at": .double(Date().timeIntervalSince1970), "masters": .bool(masters),
                                           "project": project, "assets": .array(assets)])
        let e = JSONEncoder()
        e.outputFormatting = [.prettyPrinted, .withoutEscapingSlashes]
        try e.encode(manifest).write(to: stage.appendingPathComponent(manifestName))
        try? fm.removeItem(at: out)
        try run("/usr/bin/zip", ["-0", "-q", "-r", out.path, manifestName, "files"], in: stage)
    }

    /// Paket (.zip) oder nur das Projekt (.json) einlesen; legt das Projekt mit neuer ID und freiem Namen an.
    static func importFile(_ url: URL, store: StudioStore) async throws -> StudioProject {
        let fm = FileManager.default
        let head = (try? FileHandle(forReadingFrom: url).readData(ofLength: 2)) ?? Data()
        var manifest: [String: JSONValue]
        var stage: URL?
        defer { if let stage { try? fm.removeItem(at: stage) } }
        if head == Data("PK".utf8) {
            let dir = fm.temporaryDirectory.appendingPathComponent("nvai-import-\(UUID().uuidString)", isDirectory: true)
            try fm.createDirectory(at: dir, withIntermediateDirectories: true)
            stage = dir
            try run("/usr/bin/unzip", ["-q", "-o", url.path, "-d", dir.path], in: dir)
            guard let data = try? Data(contentsOf: dir.appendingPathComponent(manifestName)),
                  let m = JSON.parse(data)?.objectValue else {
                throw StudioError(t("Kein Studio-Paket: nvai-studio.json fehlt.", "Not a Studio package: nvai-studio.json is missing."))
            }
            manifest = m
        } else {
            guard let data = try? Data(contentsOf: url), let m = JSON.parse(data)?.objectValue else {
                throw StudioError(t("Weder Studio-Paket (.zip) noch Projekt (.json).", "Neither a Studio package (.zip) nor a project (.json)."))
            }
            manifest = m["project"] == nil ? ["format": .string(format), "project": .object(m)] : m
        }
        guard manifest["format"]?.stringValue == format, let projectJSON = manifest["project"],
              projectJSON["clips"]?.arrayValue != nil,
              var p = try? JSONDecoder().decode(StudioProject.self, from: JSON.data(projectJSON.any)) else {
            throw StudioError(t("Das ist kein Studio-Projekt.", "This is not a Studio project."))
        }
        try StudioCommands.checkProject(p)  // vor dem Kopieren: ein beschädigtes Projekt brächte die App zum Absturz
        var imported: [String] = []
        if let dir = stage {
            for a in manifest["assets"]?.arrayValue ?? [] {
                guard let id = a["id"]?.stringValue, id.range(of: "^[a-z]{2,5}_[0-9a-f]{6,32}$", options: .regularExpression) != nil,
                      let kind = a["kind"]?.stringValue, ["image", "video", "audio", "upload"].contains(kind),
                      let name = a["filename"]?.stringValue, safe(name) else { continue }
                imported.append(id)
                // Verlustfreie Kopien nur als ProRes: FFV1 aus einem Windows-Paket kann dieser Mac nicht lesen
                let more = extras.compactMap { x -> (key: String, file: URL)? in
                    guard let n = a["meta"]?[x.key]?.stringValue, safe(n), n.lowercased().hasSuffix("." + x.ext) else { return nil }
                    let file = dir.appendingPathComponent("files").appendingPathComponent(n)
                    return fm.fileExists(atPath: file.path) ? (x.key, file) : nil
                }
                if let existing = AssetSnapshot.shared.get(id), fm.fileExists(atPath: AssetStore.shared.fileURL(existing.filename).path) {
                    // vorhandenes bleibt; fehlt ihm die verlustfreie Kopie, kommt sie dazu
                    for x in more { try await AssetStore.shared.attach(id, key: x.key, file: x.file) }
                    continue
                }
                let file = dir.appendingPathComponent("files").appendingPathComponent(name)
                guard fm.fileExists(atPath: file.path) else { continue }
                var meta = a["meta"]?.objectValue ?? [:]
                for key in ["master", "latent", "preview"] { meta[key] = nil }
                // Die Projektmarke der anderen Installation gilt hier nicht; ohne sie bekommt das Material unten die
                // des neuen Projekts (vorher blieben erzeugte Takes so außerhalb seines Ordners)
                meta["studio_project"] = nil
                meta["imported"] = .bool(true)
                _ = try await AssetStore.shared.importAsset(id: id, kind: kind, file: file, prompt: a["prompt"]?.stringValue ?? "",
                                                            modelID: a["model_id"]?.stringValue ?? "", meta: meta,
                                                            createdAt: a["created_at"]?.doubleValue ?? Date().timeIntervalSince1970)
                for x in more { try await AssetStore.shared.attach(id, key: x.key, file: x.file) }
            }
        }
        let names = Set(await store.list().compactMap { $0["name"]?.stringValue })
        var name = p.name.isEmpty ? "Import" : p.name
        if names.contains(name) { name = (2..<1000).lazy.map { "\(name) (\($0))" }.first { !names.contains($0) } ?? name }
        let now = Date().timeIntervalSince1970
        p.id = Studio.newID("stu")
        p.name = name
        p.createdAt = now
        p.updatedAt = now
        p.version = Studio.version
        p.folder = nil  // der Ordner der anderen Installation
        for i in p.scenes.indices {  // Aufträge gehören zur anderen Installation
            p.scenes[i].jobs = []
            p.scenes[i].waitingFor = nil
            if StudioStartRun.isOpen(p.scenes[i]) { p.scenes[i].extra[StudioStartRun.key] = nil }
        }
        try await store.put(p)
        if !imported.isEmpty { await AssetStore.shared.tag(imported, project: p.id) }
        return p
    }

    private static func run(_ tool: String, _ args: [String], in dir: URL) throws {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: tool)
        process.arguments = args
        process.currentDirectoryURL = dir
        let err = Pipe()
        process.standardError = err
        process.standardOutput = Pipe()
        try process.run()
        process.waitUntilExit()
        guard process.terminationStatus == 0 else {
            let text = String(data: err.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
            throw StudioError(t("Paket: \(tool) fehlgeschlagen. \(text)", "Package: \(tool) failed. \(text)"))
        }
    }
}
