import Foundation

/// Ein erzeugtes Bild oder ein Upload – Felder wie `Asset` im NVAI-open-Vertrag.
struct AssetRecord: Codable, Sendable, Identifiable, Equatable {
    var id: String
    var jobID: String?
    var kind: String            // image | upload | audio | video
    var filename: String
    var prompt: String
    var modelID: String
    var meta: [String: JSONValue]
    var createdAt: Double

    var url: String { "/files/\(filename)" }

    var json: [String: Any] {
        [
            "id": id,
            "job_id": jobID ?? NSNull(),
            "kind": kind,
            "filename": filename,
            "url": url,
            "thumb_url": NSNull(),
            "prompt": prompt,
            "model_id": modelID,
            "meta": meta.mapValues(\.any),
            "created_at": createdAt,
        ]
    }
}

/// Ablage mit einer index.json, standardmäßig unter ~/Library/Application Support/NV-AI/assets (seit 0.4.8 wählbar,
/// `Settings.assetsDirectory`).
/// Ein Actor, weil Server-Anfragen und Aufträge gleichzeitig zugreifen.
actor AssetStore {
    static let shared = AssetStore()

    private var assets: [AssetRecord] = []
    private var loaded = false
    private var onChange: (@Sendable () -> Void)?

    private var directory: URL { Settings.assetsDirectory }
    private var indexURL: URL { directory.appendingPathComponent("index.json") }

    func setOnChange(_ handler: @escaping @Sendable () -> Void) { onChange = handler }

    func load() {
        guard !loaded else { return }
        let fm = FileManager.default
        // Ablage auf einem Laufwerk, das (noch) nicht eingehängt ist (seit 0.5.9): nichts anlegen und nichts speichern,
        // beim nächsten Zugriff noch einmal versuchen. Vorher galt der Verlauf als geladen (leer), und der erste neue
        // Eintrag überschrieb später die index.json mit dem ganzen Verlauf.
        if Self.volumeMissing(directory) {
            AppLog.error("Assets folder not available (volume not mounted): \(directory.path)")
            AssetSnapshot.shared.set(assets)
            return
        }
        try? fm.createDirectory(at: directory, withIntermediateDirectories: true)
        if fm.fileExists(atPath: indexURL.path) {
            if let data = try? Data(contentsOf: indexURL),
               let list = try? JSONDecoder().decode([AssetRecord].self, from: data) {
                // Einträge ohne Datei fallen weg (von Hand gelöscht).
                assets = list.filter { fm.fileExists(atPath: fileURL($0.filename).path) }
            } else {
                Self.keepUnreadable(indexURL)
            }
        }
        loaded = true
        _ = freshTrash()  // was länger als einen Tag im Papierkorb liegt, geht jetzt
        AssetSnapshot.shared.set(assets)
    }

    private func save() {
        // Nur ein gelesener Verlauf wird geschrieben; Fehler stehen im Protokoll statt still verschluckt
        if loaded {
            do {
                try JSONEncoder().encode(assets).write(to: indexURL, options: .atomic)
            } catch {
                AppLog.error("Assets index not saved: \(error.localizedDescription)")
            }
        }
        AssetSnapshot.shared.set(assets)
        onChange?()
    }

    /// Liegt der Ordner auf einem Laufwerk unter /Volumes, das gerade fehlt?
    private static func volumeMissing(_ url: URL) -> Bool {
        let parts = url.standardizedFileURL.pathComponents  // ["/", "Volumes", "<Name>", …]
        guard parts.count > 2, parts[1] == "Volumes" else { return false }
        return !FileManager.default.fileExists(atPath: "/Volumes/" + parts[2])
    }

    /// Unlesbare index.json beiseitelegen, bevor ein neuer Verlauf sie überschreibt (seit 0.5.9).
    private static func keepUnreadable(_ url: URL) {
        let backup = url.deletingLastPathComponent().appendingPathComponent("index-unlesbar-\(Int(Date().timeIntervalSince1970)).json")
        try? FileManager.default.copyItem(at: url, to: backup)
        AppLog.error("Assets index unreadable, kept a copy: \(backup.lastPathComponent)")
    }

    nonisolated func fileURL(_ filename: String) -> URL {
        // Kein Pfad-Traversal: nur der letzte Bestandteil zählt.
        Settings.assetsDirectory.appendingPathComponent((filename as NSString).lastPathComponent)
    }

    /// Neueste zuerst.
    /// Neueste zuerst, wie GET /api/assets unter Windows (seit 0.5.9 mit offset, media und q): `media` (image, video,
    /// audio, all) nach der Endung, also mit Uploads; `q` sucht in Prompt, Dateiname und Angaben.
    func list(kind: String? = nil, limit: Int = 200, offset: Int = 0, media: String? = nil, query: String? = nil) -> [AssetRecord] {
        load()
        let q = (query ?? "").trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        let filtered = assets.reversed().filter { r in
            if VoiceLibrary.isVoice(r) { return false }  // eigene Stimmen haben ihre Liste (voices)
            if let kind, r.kind != kind { return false }
            if let media, media != "all", Self.media(of: r) != media { return false }
            if !q.isEmpty {
                let text = ([r.prompt, r.filename] + r.meta.values.compactMap(\.stringValue)).joined(separator: " ").lowercased()
                if !text.contains(q) { return false }
            }
            return true
        }
        return Array(filtered.dropFirst(max(0, offset)).prefix(max(0, limit)))
    }

    /// image, video oder audio nach der Endung (Uploads haben die Art „upload“).
    static func media(of r: AssetRecord) -> String {
        let ext = (r.filename as NSString).pathExtension.lowercased()
        if ["mp4", "mov", "m4v"].contains(ext) { return "video" }
        if mediaSuffixes.contains(ext) { return "audio" }
        return "image"
    }

    func get(_ id: String) -> AssetRecord? {
        load()
        return assets.first { $0.id == id }
    }

    func assets(ofJob jobID: String) -> [AssetRecord] {
        load()
        return assets.filter { $0.jobID == jobID }
    }

    static func newID(_ prefix: String) -> String {
        let hex = UUID().uuidString.replacingOccurrences(of: "-", with: "").lowercased().prefix(12)
        return "\(prefix)_\(hex)"
    }

    func addImage(png: Data, jobID: String, prompt: String, modelID: String,
                  meta: [String: JSONValue]) throws -> AssetRecord {
        load()
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let id = Self.newID("ast")
        let filename = "\(id.dropFirst(4))_nvai.png"
        try png.write(to: fileURL(filename), options: .atomic)
        let record = AssetRecord(id: id, jobID: jobID, kind: "image", filename: filename, prompt: prompt,
                                 modelID: modelID, meta: meta, createdAt: Date().timeIntervalSince1970)
        assets.append(record)
        save()
        return record
    }

    /// Musik oder Klang (seit 0.4.7): WAV, Art „audio“ wie unter Windows.
    func addAudio(wav: Data, jobID: String, prompt: String, modelID: String,
                  meta: [String: JSONValue]) throws -> AssetRecord {
        load()
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let id = Self.newID("ast")
        let filename = "\(id.dropFirst(4))_nvai_audio.wav"
        try wav.write(to: fileURL(filename), options: .atomic)
        let record = AssetRecord(id: id, jobID: jobID, kind: "audio", filename: filename, prompt: prompt,
                                 modelID: modelID, meta: meta, createdAt: Date().timeIntervalSince1970)
        assets.append(record)
        save()
        return record
    }

    /// Ein MP4 aus dem Temp-Ordner in die Ablage verschieben (seit 0.4.8, LTX-Video).
    func addVideo(mp4: URL, jobID: String, prompt: String, modelID: String,
                  meta: [String: JSONValue]) throws -> AssetRecord {
        load()
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let id = Self.newID("ast")
        let filename = "\(id.dropFirst(4))_nvai_video.mp4"
        try? FileManager.default.removeItem(at: fileURL(filename))
        try FileManager.default.moveItem(at: mp4, to: fileURL(filename))
        let record = AssetRecord(id: id, jobID: jobID, kind: "video", filename: filename, prompt: prompt,
                                 modelID: modelID, meta: meta, createdAt: Date().timeIntervalSince1970)
        assets.append(record)
        save()
        return record
    }

    /// Export des Studios (MP4 oder MOV) in die Ablage verschieben.
    /// `subtitles`: Untertitel (SRT) neben den Film, wie unter Windows seit 1.6.0
    func addStudioExport(file: URL, ext: String, jobID: String, prompt: String,
                         meta: [String: JSONValue], subtitles: String? = nil) throws -> AssetRecord {
        load()
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let id = Self.newID("ast")
        let filename = "\(id.dropFirst(4))_nvai_studio.\(ext)"
        try? FileManager.default.removeItem(at: fileURL(filename))
        try FileManager.default.moveItem(at: file, to: fileURL(filename))
        var meta = meta
        if let subtitles {
            let name = "\(id.dropFirst(4))_nvai_studio.srt"
            if (try? Data(subtitles.utf8).write(to: fileURL(name), options: .atomic)) != nil { meta["subtitles"] = .string(name) }
        }
        let record = AssetRecord(id: id, jobID: jobID, kind: "video", filename: filename, prompt: prompt,
                                 modelID: "studio", meta: meta, createdAt: Date().timeIntervalSince1970)
        assets.append(record)
        save()
        return record
    }

    /// Ein Ergebnis der Remote-GPU (seit 1.12.1) unter der Nummer, die es auf dem Server hatte; `master`: verlustfreie Kopie
    /// (ProRes) daneben, aus der das Studio exportiert; `latent`: erste Stufe eines Entwurfs, daraus rechnet „⇧ Final“ weiter
    func addRemote(id wanted: String, file: URL, ext: String, kind: String, jobID: String, prompt: String, modelID: String,
                   meta: [String: JSONValue], master: URL?, latent: URL? = nil) throws -> AssetRecord {
        load()
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let id = assets.contains { $0.id == wanted } || !wanted.hasPrefix("ast_") ? Self.newID("ast") : wanted
        let stem = "\(id.dropFirst(4))_nvai\(kind == "video" ? "_video" : kind == "audio" ? "_audio" : "")"
        let filename = "\(stem).\(ext)"
        try? FileManager.default.removeItem(at: fileURL(filename))
        try FileManager.default.moveItem(at: file, to: fileURL(filename))
        var meta = meta
        if let master {
            let name = "\(stem)_master.mov"
            try? FileManager.default.removeItem(at: fileURL(name))
            if (try? FileManager.default.moveItem(at: master, to: fileURL(name))) != nil { meta["master"] = .string(name) }
        }
        if let latent {
            let name = "\(stem)_latent.safetensors"
            try? FileManager.default.removeItem(at: fileURL(name))
            if (try? FileManager.default.moveItem(at: latent, to: fileURL(name))) != nil { meta["latent"] = .string(name) }
        }
        let record = AssetRecord(id: id, jobID: jobID, kind: kind, filename: filename, prompt: prompt, modelID: modelID, meta: meta,
                                 createdAt: Date().timeIntervalSince1970)
        assets.append(record)
        save()
        return record
    }

    /// Dateien, die neben einem Eintrag liegen und mit ihm umziehen und verschwinden: Untertitel eines Exports, verlustfreie Kopie,
    /// erste Stufe eines Entwurfs
    static func besides(_ r: AssetRecord) -> [String] {
        [("subtitles", ".srt"), ("master", ".mov"), ("latent", ".safetensors"), ("print_track", ".mp4")].compactMap { key, ext in
            r.meta[key]?.stringValue.flatMap { $0.hasSuffix(ext) && $0 == ($0 as NSString).lastPathComponent ? $0 : nil }
        }
    }

    /// Verlustfreie Kopie (`master`) oder erste Stufe eines Entwurfs (`latent`) aus einem Paket neben einen Eintrag legen, dem sie fehlt
    func attach(_ id: String, key: String, file: URL) throws {
        load()
        guard let i = assets.firstIndex(where: { $0.id == id }) else { return }
        if let have = assets[i].meta[key]?.stringValue, FileManager.default.fileExists(atPath: fileURL(have).path) { return }
        let stem = (assets[i].filename as NSString).deletingPathExtension + "_" + key, ext = file.pathExtension.lowercased()
        var name = "\(stem).\(ext)"
        while FileManager.default.fileExists(atPath: fileURL(name).path) { name = "\(stem)-\(Self.newID("imp").dropFirst(4).prefix(8)).\(ext)" }
        try FileManager.default.copyItem(at: file, to: fileURL(name))
        assets[i].meta[key] = .string(name)
        save()
    }

    /// Verlustfreie Kopie eines Clips vom Server, wenn sie noch daneben liegt
    nonisolated func masterURL(_ r: AssetRecord) -> URL? {
        guard let name = r.meta["master"]?.stringValue, name.hasSuffix(".mov"), name == (name as NSString).lastPathComponent else { return nil }
        let url = fileURL(name)
        return FileManager.default.fileExists(atPath: url.path) ? url : nil
    }

    /// Abgeleitetes Video (rückwärts, gespiegelt) neben seine Quelle ins Material
    func addDerived(file: URL, from source: AssetRecord, suffix: String, meta: [String: JSONValue]) throws -> AssetRecord {
        load()
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let id = Self.newID("ast")
        let filename = "\(id.dropFirst(4))_nvai_\(suffix).mp4"
        try FileManager.default.moveItem(at: file, to: fileURL(filename))
        let record = AssetRecord(id: id, jobID: nil, kind: "video", filename: filename, prompt: source.prompt,
                                 modelID: source.modelID, meta: meta, createdAt: Date().timeIntervalSince1970)
        assets.append(record)
        save()
        return record
    }

    func addUpload(data: Data, originalName: String) throws -> AssetRecord {
        try addUpload(originalName: originalName) { try data.write(to: $0, options: .atomic) }
    }

    /// Eine schon geschriebene Datei (großer, gestreamter Upload, seit 0.5.10) in die Ablage verschieben.
    func addUpload(moving file: URL, originalName: String) throws -> AssetRecord {
        try addUpload(originalName: originalName) { try FileManager.default.moveItem(at: file, to: $0) }
    }

    private func addUpload(originalName: String, store: (URL) throws -> Void) throws -> AssetRecord {
        load()
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let ext = (originalName as NSString).pathExtension.lowercased()
        // Bilder und, fürs Studio, Video und Ton (was AVFoundation liest); alles andere wurde als Bild geprüft
        let suffix = (Self.imageSuffixes + Self.mediaSuffixes).contains(ext) ? ext : "png"
        let id = Self.newID("ast")
        let filename = "upl_\(id.dropFirst(4)).\(suffix)"
        try store(fileURL(filename))
        let record = AssetRecord(id: id, jobID: nil, kind: "upload", filename: filename, prompt: "",
                                 modelID: "", meta: ["original_name": .string(originalName)],
                                 createdAt: Date().timeIntervalSince1970)
        assets.append(record)
        save()
        return record
    }

    // MARK: Meine Stimmen (seit 1.11.0, VoiceLibrary)

    /// Alle, nach Namen
    func voices() -> [AssetRecord] {
        load()
        return assets.filter { VoiceLibrary.isVoice($0) }.sorted {
            let order = VoiceLibrary.name($0).localizedStandardCompare(VoiceLibrary.name($1))
            return order == .orderedSame ? $0.createdAt < $1.createdAt : order == .orderedAscending
        }
    }

    /// Eine Tondatei als eigene Stimme ablegen; `store` schreibt sie an ihren Platz
    func addVoice(name: String?, said: String, language: String, seconds: Double?, ext: String,
                  store: (URL) throws -> Void) throws -> AssetRecord {
        load()
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let id = Self.newID("ast")
        let filename = "voc_\(id.dropFirst(4)).\(ext)"
        try store(fileURL(filename))
        let wanted = VoiceLibrary.clean(name)
        let called = VoiceLibrary.free(wanted.isEmpty ? t("Meine Stimme", "My voice") : wanted, voices())
        var meta: [String: JSONValue] = [VoiceLibrary.marker: .bool(true), "original_name": .string("\(called).\(ext)"),
                                         "recorded": VoiceLibrary.recorded(said, language)]
        if let seconds { meta["seconds"] = .double((seconds * 100).rounded() / 100) }
        let record = AssetRecord(id: id, jobID: nil, kind: "upload", filename: filename, prompt: "", modelID: "", meta: meta,
                                 createdAt: Date().timeIntervalSince1970)
        assets.append(record)
        save()
        return record
    }

    /// Aus einer Aufnahme, die es schon gibt (hochgeladen, aus einem Projekt oder ein gesprochener Satz), wird eine eigene
    /// Stimme: Die Datei wird kopiert, ein hochgeladenes Original gehört danach dazu (meta.voice_id).
    func keepVoice(_ id: String, name: String?, said: String?, language: String?) throws -> AssetRecord {
        load()
        guard let i = assets.firstIndex(where: { $0.id == id }),
              FileManager.default.fileExists(atPath: fileURL(assets[i].filename).path) else {
            throw APIError(422, t("Diese Aufnahme gibt es nicht mehr.", "This recording no longer exists."))
        }
        let src = assets[i]
        if VoiceLibrary.isVoice(src) { return src }
        let ext = (src.filename as NSString).pathExtension.lowercased()
        guard VoiceLibrary.suffixes.contains(ext) else {
            throw APIError(422, t("Eine Stimme braucht eine Tondatei (WAV, MP3, FLAC, M4A, AIFF), kein Video.",
                                  "A voice needs a sound file (WAV, MP3, FLAC, M4A, AIFF), not a video."))
        }
        let own = VoiceLibrary.said(src)
        let spoken = said ?? (own.isEmpty && src.meta["speech"]?.boolValue == true ? src.meta["text"]?.stringValue ?? "" : own)
        var lang = language ?? ""
        if lang.isEmpty { lang = VoiceLibrary.language(src) }
        if lang.isEmpty { lang = src.meta["language"]?.stringValue ?? "" }
        let source = fileURL(src.filename)
        let called = VoiceLibrary.clean(name)
        let made = try addVoice(name: called.isEmpty && src.meta["original_name"] != nil ? VoiceLibrary.name(src) : called, said: spoken,
                                language: lang, seconds: src.meta["seconds"]?.doubleValue, ext: ext) {
            try FileManager.default.copyItem(at: source, to: $0)
        }
        if src.kind == "upload", let i = assets.firstIndex(where: { $0.id == id }) {
            assets[i].meta["voice_id"] = .string(made.id)
            assets[i].meta["recorded"] = made.meta["recorded"]
            save()
        }
        return made
    }

    /// Umbenennen, vorgelesenen Text oder Sprache berichtigen; was aus dieser Stimme entstand (voice_id), zieht mit
    func changeVoice(_ id: String, name: String? = nil, said: String? = nil, language: String? = nil) throws -> AssetRecord {
        load()
        guard let i = assets.firstIndex(where: { $0.id == id }), VoiceLibrary.isVoice(assets[i]) else { throw Self.noVoice }
        var original: JSONValue?
        if let name {
            let wanted = VoiceLibrary.clean(name)
            guard !wanted.isEmpty else { throw APIError(422, t("Die Stimme braucht einen Namen.", "The voice needs a name.")) }
            if voices().contains(where: { $0.id != id && VoiceLibrary.name($0).lowercased() == wanted.lowercased() }) {
                throw APIError(422, t("Eine Stimme „\(wanted)“ gibt es schon.", "There already is a voice \"\(wanted)\"."))
            }
            original = .string("\(wanted).\((assets[i].filename as NSString).pathExtension)")
        }
        var recorded: JSONValue?
        if said != nil || language != nil {
            recorded = VoiceLibrary.recorded(said ?? VoiceLibrary.said(assets[i]), language ?? VoiceLibrary.language(assets[i]))
        }
        for k in assets.indices where assets[k].id == id || assets[k].meta["voice_id"]?.stringValue == id {
            if let original { assets[k].meta["original_name"] = original }
            if let recorded { assets[k].meta["recorded"] = recorded }
        }
        if original != nil || recorded != nil { save() }
        return assets[i]
    }

    /// Löschen; `keepFile`: Ein Projekt braucht sie noch, dann verschwindet sie nur aus „Meine Stimmen“. Gibt die freien
    /// Bytes zurück.
    func removeVoice(_ id: String, keepFile: Bool) throws -> Int64 {
        load()
        guard let i = assets.firstIndex(where: { $0.id == id }), VoiceLibrary.isVoice(assets[i]) else { throw Self.noVoice }
        guard keepFile else { return remove([id], forever: true).bytes }
        assets[i].meta[VoiceLibrary.marker] = nil
        save()
        return 0
    }

    private static var noVoice: APIError { APIError(422, t("Diese Stimme gibt es nicht mehr.", "This voice no longer exists.")) }

    /// Ein Bild, das das Studio selbst ablegt (etwa das letzte Bild einer Szene als Startbild für den Anschluss):
    /// als Upload mit Beschriftung, wie _last_frame_asset unter Windows.
    func addStudioImage(png: Data, label: String, meta: [String: JSONValue]) throws -> AssetRecord {
        load()
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let id = Self.newID("ast")
        let filename = "upl_\(id.dropFirst(4)).png"
        try png.write(to: fileURL(filename), options: .atomic)
        let record = AssetRecord(id: id, jobID: nil, kind: "upload", filename: filename, prompt: label, modelID: "",
                                 meta: meta, createdAt: Date().timeIntervalSince1970)
        assets.append(record)
        save()
        return record
    }

    /// Ordnet ein Asset einem Studio-Projekt zu (sein Ordner im Material, wie assets/Studio/<Projekt> unter Windows).
    /// Was schon einem Projekt gehört, bleibt dort.
    func tag(_ ids: [String], project: String) {
        load()
        var changed = false
        for i in assets.indices where ids.contains(assets[i].id) && assets[i].meta["studio_project"] == nil && !VoiceLibrary.isVoice(assets[i]) {
            assets[i].meta["studio_project"] = .string(project)
            changed = true
        }
        if changed { save() }
    }

    /// Angaben an einem Eintrag nachtragen (etwa am Entwurf, welcher Clip aus ihm wurde)
    func note(_ id: String, _ meta: [String: JSONValue]) {
        load()
        guard let i = assets.firstIndex(where: { $0.id == id }) else { return }
        assets[i].meta.merge(meta) { _, new in new }
        save()
    }

    /// Was eine Kopie an Angaben behält; Verweise auf andere Dateien bleiben zurück
    private static let copied: Set<String> = ["width", "height", "faces", "original_name", "from_training", "speech", "text", "voice", "language",
                                              "duration_s", "recorded", "seconds", "voice_id", "cast"]

    /// Kopie eines Bildes oder einer Aufnahme für ein anderes Projekt; nil, wenn es die Datei nicht mehr gibt. Auf APFS belegt
    /// sie erst Platz, wenn eine der beiden sich ändert.
    func duplicate(_ id: String, project: String) -> AssetRecord? {
        load()
        guard let r = assets.first(where: { $0.id == id }) else { return nil }
        let ext = (r.filename as NSString).pathExtension.lowercased(), name = Self.newID("upl") + (ext.isEmpty ? "" : ".\(ext)")
        do { try FileManager.default.copyItem(at: fileURL(r.filename), to: fileURL(name)) } catch { return nil }
        var meta = r.meta.filter { Self.copied.contains($0.key) }
        meta["copied_from"] = .string(r.id)
        meta["studio_project"] = .string(project)
        let copy = AssetRecord(id: Self.newID("ast"), jobID: nil, kind: r.kind, filename: name, prompt: r.prompt, modelID: r.modelID, meta: meta,
                               createdAt: Date().timeIntervalSince1970)
        assets.append(copy)
        save()
        return copy
    }

    /// Asset aus einem Studio-Paket unter seiner ID eintragen (Datei kopiert, freier Dateiname).
    func importAsset(id: String, kind: String, file: URL, prompt: String, modelID: String, meta: [String: JSONValue],
                     createdAt: Double) throws -> AssetRecord {
        load()
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        var name = file.lastPathComponent
        let stem = (name as NSString).deletingPathExtension, ext = (name as NSString).pathExtension
        while FileManager.default.fileExists(atPath: fileURL(name).path) {
            name = "\(stem)-\(Self.newID("imp").dropFirst(4).prefix(8)).\(ext)"
        }
        try FileManager.default.copyItem(at: file, to: fileURL(name))
        var meta = meta
        meta[VoiceLibrary.marker] = nil  // aus einem Paket: gehört dem Projekt, nicht in „Meine Stimmen“
        let record = AssetRecord(id: id, jobID: nil, kind: kind, filename: name, prompt: prompt, modelID: modelID,
                                 meta: meta, createdAt: createdAt)
        assets.removeAll { $0.id == id }
        assets.append(record)
        save()
        return record
    }

    static let imageSuffixes = ["png", "jpg", "jpeg", "webp", "tif", "tiff", "heic"]
    static let mediaSuffixes = ["mp4", "mov", "m4v", "wav", "mp3", "m4a", "aac", "aif", "aiff", "flac", "caf"]

    /// Einen Eintrag samt Datei löschen: Er liegt noch einen Tag im Papierkorb, mit `forever` nicht.
    @discardableResult
    func delete(_ id: String, forever: Bool) -> Bool {
        load()
        return remove([id], forever: forever).count > 0
    }

    /// Was daneben liegt (Untertitel, verlustfreie Kopie), geht mit
    private nonisolated func removeSubtitles(_ r: AssetRecord) {
        for name in Self.besides(r) { try? FileManager.default.removeItem(at: fileURL(name)) }
    }

    /// Mehrere Assets samt Dateien löschen, ein Speichern für alle: in den Papierkorb, mit `forever` endgültig. Gibt Anzahl und
    /// Bytes der Dateien zurück.
    private func remove(_ ids: Set<String>, forever: Bool) -> (count: Int, bytes: Int64) {
        guard !ids.isEmpty else { return (0, 0) }
        let fm = FileManager.default
        var removed: [String] = []
        var discarded: [AssetTrash.Item] = []
        var bytes: Int64 = 0
        assets.removeAll { r in
            guard ids.contains(r.id) else { return false }
            let size = ([r.filename] + Self.besides(r)).reduce(Int64(0)) { $0 + Self.size(fileURL($1)) }
            bytes += size
            if !forever, discard(r) {
                discarded.append(.init(record: r, deletedAt: Date().timeIntervalSince1970, bytes: size))
            } else {
                try? fm.removeItem(at: fileURL(r.filename))
                removeSubtitles(r)
            }
            removed.append(r.id)
            return true
        }
        guard !removed.isEmpty else { return (0, 0) }
        if !discarded.isEmpty {
            let new = Set(discarded.map(\.id))
            AssetTrash.write(freshTrash().filter { !new.contains($0.id) } + discarded, directory)
        }
        save()
        for id in removed { AssetSnapshot.shared.markDeleted(id) }
        return (removed.count, bytes)
    }

    private static func size(_ url: URL) -> Int64 {
        ((try? FileManager.default.attributesOfItem(atPath: url.path))?[.size] as? NSNumber)?.int64Value ?? 0
    }

    // MARK: Papierkorb (seit 1.15.0, AssetTrash)

    /// Die Dateien eines Eintrags in den Papierkorb legen. false: Es gibt keine Datei mehr, oder sie ließ sich nicht verschieben.
    private func discard(_ r: AssetRecord) -> Bool {
        let fm = FileManager.default, place = AssetTrash.place(directory, r.id)
        guard fm.fileExists(atPath: fileURL(r.filename).path) else { return false }
        try? fm.removeItem(at: place)  // dieselbe Kennung lag schon einmal darin (Paket erneut importiert und gelöscht)
        do {
            try fm.createDirectory(at: place, withIntermediateDirectories: true)
            try fm.moveItem(at: fileURL(r.filename), to: place.appendingPathComponent(r.filename))
        } catch {
            AppLog.error("Not moved to the trash, deleted instead: \(error.localizedDescription)")
            try? fm.removeItem(at: place)
            return false
        }
        for name in Self.besides(r) { try? fm.moveItem(at: fileURL(name), to: place.appendingPathComponent(name)) }
        return true
    }

    /// Was noch keinen Tag im Papierkorb liegt; Älteres verschwindet dabei vom Datenträger
    private func freshTrash() -> [AssetTrash.Item] {
        let items = AssetTrash.read(directory), now = Date().timeIntervalSince1970
        let old = items.filter { $0.expiresAt < now }
        guard !old.isEmpty else { return items }
        for i in old { try? FileManager.default.removeItem(at: AssetTrash.place(directory, i.id)) }
        let fresh = items.filter { $0.expiresAt >= now }
        AssetTrash.write(fresh, directory)
        return fresh
    }

    /// Das zuletzt Gelöschte zuerst
    func trash() -> [AssetTrash.Item] {
        load()
        guard loaded else { return [] }
        return freshTrash().sorted { $0.deletedAt > $1.deletedAt }
    }

    /// Zurück in den Verlauf, ohne `ids` alles. Ist ein Dateiname inzwischen vergeben, bekommt die Datei einen freien.
    func restoreTrash(_ ids: [String]?) -> [String] {
        load()
        guard loaded else { return [] }
        let items = freshTrash(), wanted = ids.map(Set.init), fm = FileManager.default
        var back: [String] = []
        for item in items where wanted?.contains(item.id) ?? true {
            let place = AssetTrash.place(directory, item.id)
            var r = item.record
            for name in [r.filename] + Self.besides(r) {
                let from = place.appendingPathComponent(name)
                guard fm.fileExists(atPath: from.path) else { continue }
                var free = name
                let stem = (name as NSString).deletingPathExtension, ext = (name as NSString).pathExtension
                while fm.fileExists(atPath: fileURL(free).path) { free = "\(stem)-\(Self.newID("bck").dropFirst(4).prefix(8)).\(ext)" }
                guard (try? fm.moveItem(at: from, to: fileURL(free))) != nil else { continue }
                if free != name {
                    if r.filename == name { r.filename = free }
                    r.meta = r.meta.mapValues { $0.stringValue == name ? .string(free) : $0 }
                }
            }
            guard fm.fileExists(atPath: fileURL(r.filename).path) else { continue }
            if !assets.contains(where: { $0.id == r.id }) { assets.append(r) }
            try? fm.removeItem(at: place)
            back.append(r.id)
        }
        guard !back.isEmpty else { return [] }
        AssetTrash.write(items.filter { !back.contains($0.id) }, directory)
        assets.sort { $0.createdAt < $1.createdAt }
        save()
        return back
    }

    /// Endgültig löschen, ohne `ids` den ganzen Papierkorb
    func emptyTrash(_ ids: [String]?) -> (count: Int, bytes: Int64) {
        load()
        guard loaded else { return (0, 0) }
        let items = freshTrash(), wanted = ids.map(Set.init)
        let gone = items.filter { wanted?.contains($0.id) ?? true }
        guard !gone.isEmpty else { return (0, 0) }
        for i in gone { try? FileManager.default.removeItem(at: AssetTrash.place(directory, i.id)) }
        let ids = Set(gone.map(\.id))
        AssetTrash.write(items.filter { !ids.contains($0.id) }, directory)
        onChange?()
        return (gone.count, gone.reduce(Int64(0)) { $0 + $1.bytes })
    }

    /// Verlauf leeren wie DELETE /api/history unter Windows (seit 0.5.10): ohne `kind` alles, sonst nur diese Art
    /// (image, video, audio). Es bleiben: was einem Studio-Projekt gehört (`studio_project`, unter Windows der
    /// Projektordner), was ein Projekt nutzt (`keep`) und was ein wartender oder laufender Auftrag als Quelle nennt
    /// (`busy`). Uploads gehen nur beim Leeren von allem mit, wie die Uploads ohne Auftrag unter Windows.
    func clearHistory(kind: String?, keep: Set<String>, busy: Set<String>, forever: Bool) -> (count: Int, bytes: Int64, jobs: Set<String>) {
        load()
        guard loaded else { return (0, 0, []) }  // Verlauf nicht gelesen (Laufwerk fehlt): nichts anfassen
        let doomed = assets.filter { r in
            guard !keep.contains(r.id), !busy.contains(r.id), r.meta["studio_project"] == nil, !VoiceLibrary.isVoice(r) else { return false }
            // nach Art nur Ergebnisse von Aufträgen; Uploads haben keinen, wie unter Windows
            if let kind { return r.kind == kind && r.jobID != nil }
            return true
        }
        let result = remove(Set(doomed.map(\.id)), forever: forever)
        return (result.count, result.bytes, Set(doomed.compactMap(\.jobID)))
    }

    /// Die Ergebnisse eines Auftrags löschen, außer was ein Studio-Projekt nutzt (wie DELETE /api/jobs/{id} unter
    /// Windows, seit 0.5.10; vorher blieben die Dateien). Gibt Anzahl, Bytes und die Zahl der behaltenen zurück.
    func deleteResults(ofJob jobID: String, keep: Set<String>, forever: Bool) -> (count: Int, bytes: Int64, kept: Int) {
        load()
        let results = assets.filter { $0.jobID == jobID }
        let doomed = Set(results.map(\.id)).subtracting(keep)
        let result = remove(doomed, forever: forever)
        return (result.count, result.bytes, results.count - doomed.count)
    }

    // MARK: Ablageordner wechseln (seit 0.4.8)

    struct RelocateResult: Sendable {
        /// Dateien, die in den neuen Ordner umgezogen sind.
        var moved = 0
        /// Dateien, die im alten Ordner bleiben mussten (Fehler, Name im neuen Ordner schon vergeben).
        var failed = 0
        /// Einträge, die im neuen Ordner schon einen Verlauf von NVAI-open hatten.
        var merged = 0
    }

    /// Anzahl und Größe der Dateien im Verlauf – für die Rückfrage beim Ordnerwechsel.
    func summary() -> (count: Int, bytes: Int64) {
        load()
        let bytes = assets.reduce(Int64(0)) { sum, record in
            let size = (try? FileManager.default.attributesOfItem(atPath: fileURL(record.filename).path))?[.size]
            return sum + ((size as? NSNumber)?.int64Value ?? 0)
        }
        return (assets.count, bytes)
    }

    /// Wechselt die Ablage. Mit `move` ziehen alle Dateien samt Verlauf um; was nicht geht, bleibt mit eigenem Verlauf
    /// im alten Ordner. Liegt im neuen Ordner schon ein Verlauf von NVAI-open, kommen beide zusammen. Ohne `move` gilt
    /// der neue Ordner mit seinem eigenen Verlauf (leer, wenn neu); die alten Dateien bleiben, wo sie sind.
    func relocate(to target: URL, move: Bool) throws -> RelocateResult {
        load()
        let fm = FileManager.default
        let old = directory.standardizedFileURL
        let new = target.standardizedFileURL
        var result = RelocateResult()
        guard new.path != old.path else { return result }
        try fm.createDirectory(at: new, withIntermediateDirectories: true)
        var combined = Self.readIndex(new.appendingPathComponent("index.json"))
            .filter { fm.fileExists(atPath: new.appendingPathComponent($0.filename).path) }
        result.merged = combined.count
        if move {
            var known = Set(combined.map(\.id))
            var stayed: [AssetRecord] = []
            for record in assets {
                let src = old.appendingPathComponent(record.filename)
                let dst = new.appendingPathComponent(record.filename)
                // Dasselbe Asset liegt schon im neuen Ordner (von Hand kopiert): das alte bleibt, wo es ist.
                if known.contains(record.id) || fm.fileExists(atPath: dst.path) {
                    stayed.append(record)
                    result.failed += 1
                    continue
                }
                do {
                    try fm.moveItem(at: src, to: dst)
                    for name in Self.besides(record) {  // Untertitel, verlustfreie Kopie
                        try? fm.moveItem(at: old.appendingPathComponent(name), to: new.appendingPathComponent(name))
                    }
                    combined.append(record)
                    known.insert(record.id)
                    result.moved += 1
                } catch {
                    stayed.append(record)
                    result.failed += 1
                }
            }
            // Der Papierkorb zieht mit um; was dort nicht mitgeht, bleibt bis zu seinem Ablauf im alten Ordner
            let there = AssetTrash.read(new), taken = Set(there.map(\.id))
            let moving = AssetTrash.read(old).filter { i in
                guard !taken.contains(i.id) else { return false }
                try? fm.createDirectory(at: AssetTrash.root(new), withIntermediateDirectories: true)
                return (try? fm.moveItem(at: AssetTrash.place(old, i.id), to: AssetTrash.place(new, i.id))) != nil
            }
            if !moving.isEmpty {
                let ids = Set(moving.map(\.id))
                AssetTrash.write(there + moving, new)
                AssetTrash.write(AssetTrash.read(old).filter { !ids.contains($0.id) }, old)
            }
            let oldIndex = old.appendingPathComponent("index.json")
            if stayed.isEmpty {
                try? fm.removeItem(at: oldIndex)
            } else {
                Self.writeIndex(stayed, to: oldIndex)
            }
        }
        combined.sort { $0.createdAt < $1.createdAt }
        Settings.assetsDirectory = new
        assets = combined
        save()
        return result
    }

    private static func readIndex(_ url: URL) -> [AssetRecord] {
        guard let data = try? Data(contentsOf: url) else { return [] }
        if let list = try? JSONDecoder().decode([AssetRecord].self, from: data) { return list }
        keepUnreadable(url)
        return []
    }

    private static func writeIndex(_ list: [AssetRecord], to url: URL) {
        if let data = try? JSONEncoder().encode(list) { try? data.write(to: url, options: .atomic) }
    }
}


/// Stand der Assets für Leser, die nicht auf den Actor warten können (Studio-Befehle laufen synchron, wie unter
/// Windows). Nach jedem Laden und Speichern des AssetStore nachgeführt, also nie älter als die letzte Änderung.
final class AssetSnapshot: @unchecked Sendable {
    static let shared = AssetSnapshot()
    private let lock = NSLock()
    private var byID: [String: AssetRecord] = [:]

    func set(_ list: [AssetRecord]) {
        let map = Dictionary(list.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        lock.lock()
        byID = map
        // Wieder da (Paket-Import mit derselben ID, seit 0.5.9): nicht mehr als gelöscht führen, sonst strich das
        // Studio den Take bei jedem refresh() aus den Takes
        deletedIDs.subtract(map.keys)
        lock.unlock()
    }

    func get(_ id: String) -> AssetRecord? {
        lock.lock()
        defer { lock.unlock() }
        return byID[id]
    }

    func all(_ fits: (AssetRecord) -> Bool) -> [AssetRecord] {
        lock.lock()
        let list = Array(byID.values)
        lock.unlock()
        return list.filter(fits)
    }

    /// In dieser Sitzung gelöschte Assets. Das Studio nimmt nur sie aus den Takes: Fehlt ein Asset bloß im gerade
    /// gelesenen Verlauf (noch nicht geladen, Ablage ohne Mitnehmen gewechselt, Datenträger fehlt), bleibt der Take.
    private var deletedIDs: Set<String> = []

    func markDeleted(_ id: String) {
        lock.lock()
        deletedIDs.insert(id)
        lock.unlock()
    }

    func wasDeleted(_ id: String) -> Bool {
        lock.lock()
        defer { lock.unlock() }
        return deletedIDs.contains(id)
    }
}
