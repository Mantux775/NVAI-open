import Foundation

/// Studio-Projekte im Datenordner (`<Ordner>/<id>.json`, wie unter Windows `data/studio`) mit Rückgängig und
/// Wiederholen im Speicher (100 Stände je Projekt). Jede Änderung läuft über `apply`; was Aufträge eintragen (neue
/// Takes, Fehler), über `update` ohne Rückgängig-Eintrag.
actor StudioStore {
    let directory: URL
    let env: StudioEnvironment
    private var undoStack: [String: [StudioProject]] = [:]
    private var redoStack: [String: [StudioProject]] = [:]
    private var onChange: (@Sendable (StudioProject) -> Void)?
    /// Liest vor einem Befehl die Medieninfo der beteiligten Assets (App: AVFoundation, asynchron).
    private var prefetch: (@Sendable (StudioParams, StudioProject) async -> Void)?
    /// Angaben eines Befehls ergänzen, bevor er läuft (App: der vorgelesene Text einer eigenen Stimme)
    private var rewrite: (@Sendable (StudioParams) -> StudioParams)?
    /// Bereitet Kartenbefehle vor: Kopien aus anderen Projekten, Varianten, der Eintrag im Papierkorb (App: CardSource.expand)
    private var expand: (@Sendable (StudioStore, String, String, StudioParams) async throws -> StudioParams)?
    /// Trägt vor dem Wählen eines Takes die fertigen Aufträge des Projekts als Takes ein (App: StudioGenerator.refresh).
    private var collectJobs: (@Sendable (StudioStore, String) async -> Void)?

    init(directory: URL, env: StudioEnvironment,
         prefetch: (@Sendable (StudioParams, StudioProject) async -> Void)? = nil,
         collectJobs: (@Sendable (StudioStore, String) async -> Void)? = nil,
         rewrite: (@Sendable (StudioParams) -> StudioParams)? = nil,
         expand: (@Sendable (StudioStore, String, String, StudioParams) async throws -> StudioParams)? = nil) {
        self.directory = directory
        self.env = env
        self.prefetch = prefetch
        self.collectJobs = collectJobs
        self.rewrite = rewrite
        self.expand = expand
    }

    /// Wird nach jedem Speichern gerufen (Oberfläche lädt nach, auch wenn Claude per REST geändert hat).
    func setOnChange(_ handler: @escaping @Sendable (StudioProject) -> Void) { onChange = handler }

    func setPrefetch(_ handler: @escaping @Sendable (StudioParams, StudioProject) async -> Void) { prefetch = handler }

    // MARK: Dateien

    private func path(_ id: String) throws -> URL {
        guard !id.isEmpty, !id.contains(where: { "/\\.:".contains($0) }) else {
            throw StudioError(t("Unbekanntes Projekt: \(id)", "Unknown project: \(id)"), notFound: true)
        }
        return directory.appendingPathComponent("\(id).json")
    }

    static func encode(_ p: StudioProject) throws -> Data {
        let e = JSONEncoder()
        e.outputFormatting = [.prettyPrinted, .withoutEscapingSlashes, .sortedKeys]
        return try e.encode(p)
    }

    private func save(_ p: StudioProject) throws {
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        try Self.encode(p).write(to: try path(p.id), options: .atomic)
        onChange?(p)
    }

    /// Name des Projekts, in dessen Schnitt das Asset als Clip liegt (wie studio.clip_owner unter Windows), sonst nil.
    /// Liest alle Projektdateien; Exportpläne und Unlesbares fallen beim Dekodieren heraus, der Papierkorb liegt darunter.
    func clipOwner(_ assetID: String) -> String? {
        let files = (try? FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)) ?? []
        for url in files where url.pathExtension == "json" {
            guard let data = try? Data(contentsOf: url),
                  let p = try? JSONDecoder().decode(StudioProject.self, from: data) else { continue }
            if p.clips.contains(where: { $0.assetID == assetID || $0.source == assetID }) { return p.name.isEmpty ? p.id : p.name }
        }
        return nil
    }

    /// Alles, was ein Projekt nutzt (Clips, Takes, Start- und Endbilder, Referenzen, Stimmen), wie studio.used_asset_ids
    /// unter Windows: „Verlauf leeren“ und das Löschen eines Auftrags lassen es stehen (seit 0.5.10).
    /// Dazu, was gelöschte Karten brauchen, solange sie sich wiederherstellen lassen.
    func usedAssetIDs() -> Set<String> {
        var ids = Set(projects().flatMap(StudioPackage.usedAssets))
        for r in CardTrash.rows(directory) { if let c = r.card { ids.formUnion(StudioPackage.cardAssets(c)) } }
        return ids
    }

    /// Alle Projekte, zuletzt geänderte zuerst
    func projects() -> [StudioProject] {
        let files = (try? FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: [.contentModificationDateKey])) ?? []
        return files.filter { $0.pathExtension == "json" }.map { url -> (URL, Date) in
            (url, (try? url.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate) ?? .distantPast)
        }.sorted { $0.1 > $1.1 }.compactMap { url, _ in (try? Data(contentsOf: url)).flatMap { try? JSONDecoder().decode(StudioProject.self, from: $0) } }
    }

    func load(_ id: String) throws -> StudioProject {
        let url = try path(id)
        guard let data = try? Data(contentsOf: url) else {
            throw StudioError(t("Unbekanntes Projekt: \(id)", "Unknown project: \(id)"), notFound: true)
        }
        do {
            return try JSONDecoder().decode(StudioProject.self, from: data)
        } catch {
            throw StudioError(t("Projektdatei nicht lesbar: \(id)", "Cannot read the project file: \(id)"))
        }
    }

    /// Alle Projekte, zuletzt geänderte zuerst, mit Kurzangaben wie list_projects() unter Windows.
    func list() -> [JSONValue] {
        let fm = FileManager.default
        let files = (try? fm.contentsOfDirectory(at: directory, includingPropertiesForKeys: [.contentModificationDateKey])) ?? []
        let dated = files.filter { $0.pathExtension == "json" }.map { url -> (URL, Date) in
            (url, (try? url.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate) ?? .distantPast)
        }
        var out: [JSONValue] = []
        for (url, _) in dated.sorted(by: { $0.1 > $1.1 }) {
            // Neben den Projekten kann ein Exportplan liegen (<auftrag>.plan.json): kein Projekt
            guard let data = try? Data(contentsOf: url), let p = try? JSONDecoder().decode(StudioProject.self, from: data) else { continue }
            out.append(.object(["id": .string(p.id), "name": .string(p.name), "updated_at": .double(p.updatedAt),
                                "scenes": .int(p.scenes.count), "clips": .int(p.clips.count),
                                "duration_s": .double((Studio.seconds(p.editDuration) * 100).rounded() / 100),
                                "folder": p.folder.map(JSONValue.string) ?? .null]))
        }
        return out
    }

    /// „New 1“, „New 2“ …: Ohne Namen heißt ein Projekt so, mit der nächsten Zahl (in beiden Sprachen gleich).
    private func nextNewName() -> String {
        let numbers = list().compactMap { $0["name"]?.stringValue }.compactMap { name -> Int? in
            guard name.hasPrefix("New "), let n = Int(name.dropFirst(4)), String(n) == name.dropFirst(4) else { return nil }
            return n
        }
        return "New \((numbers.max() ?? 0) + 1)"
    }

    func create(name: String = "", width: Int = 1920, height: Int = 1080, fps: [Int] = [24, 1]) throws -> StudioProject {
        let trimmed = name.trimmingCharacters(in: .whitespacesAndNewlines)
        var settings = StudioSettings(width: width, height: height, fps: fps)
        settings.ducking = true  // wie unter Windows seit 1.9.16; wirkt nur, wo ein Satz der Bahn „Stimme“ auf Musik trifft
        let p = StudioProject(id: Studio.newID("stu"), name: trimmed.isEmpty ? nextNewName() : trimmed, settings: settings)
        try StudioCommands.checkProject(p)
        try save(p)
        return p
    }

    /// Ein ganzes Projekt ablegen (Paket-Import); ohne Rückgängig-Eintrag.
    func put(_ p: StudioProject) throws { try save(p) }

    /// In den Papierkorb des Studios, nicht endgültig.
    func delete(_ id: String) throws {
        let url = try path(id)
        guard FileManager.default.fileExists(atPath: url.path) else {
            throw StudioError(t("Unbekanntes Projekt: \(id)", "Unknown project: \(id)"), notFound: true)
        }
        let trash = directory.appendingPathComponent("papierkorb", isDirectory: true)
        try FileManager.default.createDirectory(at: trash, withIntermediateDirectories: true)
        try FileManager.default.moveItem(at: url, to: trash.appendingPathComponent("\(id)-\(Int(Date().timeIntervalSince1970)).json"))
        undoStack[id] = nil
        redoStack[id] = nil
    }

    // MARK: Befehle

    /// Befehl ausführen, speichern, den alten Stand auf den Rückgängig-Stapel legen. Scheitert der Befehl, bleibt
    /// alles beim Alten (auch bei batch).
    func apply(_ id: String, _ name: String, _ given: StudioParams = [:]) async throws -> (StudioProject, JSONValue) {
        var params = StudioCommands.withoutPrepared(given)
        if let expand { params = try await expand(self, id, name, params) }
        // Take wählen (scene.take, auch im Stapel): fertige Aufträge erst als Takes eintragen, wie _collect_jobs unter
        // Windows seit 0.5.31; sonst setzte der nächste Abgleich den neuesten Take und überschrieb diese Wahl
        if let collectJobs, Self.choosesTake(name, params), try load(id).scenes.contains(where: { !$0.jobs.isEmpty }) {
            await collectJobs(self, id)
        }
        if let prefetch { await prefetch(params, try load(id)) }
        var p = try load(id)  // nach dem Warten neu: dazwischen kann ein anderer Befehl gespeichert haben
        let before = p
        let result = try StudioCommands.apply(name, &p, rewrite?(params) ?? params, env)
        p.updatedAt = Date().timeIntervalSince1970
        try CardTrash.follow(directory, name, params, before: before, after: p)
        try save(p)
        var stack = undoStack[id] ?? []
        stack.append(before)
        if stack.count > Studio.undoLimit { stack.removeFirst(stack.count - Studio.undoLimit) }
        undoStack[id] = stack
        redoStack[id] = nil
        return (p, result)
    }

    /// Wählt der Befehl einen Take (scene.take, auch in einem Stapel)?
    static func choosesTake(_ name: String, _ params: StudioParams) -> Bool {
        if name == "scene.take" { return true }
        guard name == "batch" else { return false }
        return (params["commands"]?.arrayValue ?? []).contains { $0["command"]?.stringValue == "scene.take" }
    }

    func undo(_ id: String) throws -> StudioProject {
        guard var p = undoStack[id]?.popLast() else {
            throw StudioError(t("Nichts zum Rückgängigmachen.", "Nothing to undo."))
        }
        let current = try load(id)
        Self.keepGeneration(&p, current)
        redoStack[id, default: []].append(current)
        p.updatedAt = Date().timeIntervalSince1970
        try save(p)
        return p
    }

    func redo(_ id: String) throws -> StudioProject {
        guard var p = redoStack[id]?.popLast() else {
            throw StudioError(t("Nichts zum Wiederholen.", "Nothing to redo."))
        }
        let current = try load(id)
        Self.keepGeneration(&p, current)
        undoStack[id, default: []].append(current)
        p.updatedAt = Date().timeIntervalSince1970
        try save(p)
        return p
    }

    func history(_ id: String) -> (undo: Int, redo: Int) {
        (undoStack[id]?.count ?? 0, redoStack[id]?.count ?? 0)
    }

    /// Änderung, die kein Befehl ist (fertige Aufträge tragen Takes ein): ohne Rückgängig-Eintrag.
    func update(_ id: String, _ change: (inout StudioProject) throws -> Bool) throws -> StudioProject {
        var p = try load(id)
        if try change(&p) {
            p.updatedAt = Date().timeIntervalSince1970
            try save(p)
        }
        return p
    }

    /// Was Erzeugungsaufträge eingetragen haben, ist kein Befehl: Rückgängig und Wiederholen behalten neue Takes,
    /// laufende Aufträge und wartende Anschlüsse, statt sie mit dem alten Stand zu verlieren.
    static func keepGeneration(_ restored: inout StudioProject, _ current: StudioProject) {
        let now = Dictionary(current.scenes.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        for i in restored.scenes.indices {
            guard let c = now[restored.scenes[i].id] else { continue }
            // Neu ist nur ein Take mit Material: Ein Auftrag legt seins immer an. Ein fehlender (etwa aus einem Import, den
            // „Reparieren“ entfernt hat) kam sonst mit Wiederholen zurück
            let newTakes = c.takes.filter { !restored.scenes[i].takes.contains($0) && AssetSnapshot.shared.get($0) != nil }
            restored.scenes[i].takes += newTakes
            restored.scenes[i].jobs = c.jobs
            restored.scenes[i].error = c.error
            restored.scenes[i].waitingFor = c.waitingFor
            for k in [StudioStartRun.key, StudioStartRun.made] { restored.scenes[i].extra[k] = c.extra[k] }
            // Ein Take aus einem Auftrag nach dem gemerkten Stand gilt (seit 1.8.2, wie unter Windows): vorher blieb der alte
            // gewählt, wenn die Szene schon einen hatte, und „Übernehmen“ legte ihn in den Schnitt
            if let take = c.take, restored.scenes[i].take == nil || newTakes.contains(take) { restored.scenes[i].take = take }
        }
        // Charakterkarten ebenso: Rückgängig irgendeines Befehls nahm sonst alle Bilder mit, die eine Karte seit dem gemerkten
        // Stand bekommen hatte. Ein Bild von vorher, das dort fehlt, hat ein Befehl entfernt: Es bleibt weg.
        let cards = Dictionary(current.characters.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        for i in restored.characters.indices {
            guard let c = cards[restored.characters[i].id] else { continue }
            let known = Set(restored.characters[i].images.map(\.id))
            for img in c.images where !known.contains(img.id) && img.jobID != nil && (img.raw["at"]?.doubleValue ?? 0) > restored.updatedAt
                && AssetSnapshot.shared.get(img.assetID) != nil {
                var kept = img
                kept.chosen = false
                restored.characters[i].images += [kept]
                if img.chosen { restored.characters[i].choose(kept.id, onlyIfNone: true) }
            }
            for k in ["jobs", "error"] { restored.characters[i].extra[k] = c.extra[k] }
        }
        restored.media.merge(current.media) { _, new in new }
        if let folder = current.folder { restored.folder = folder }
    }
}

/// Ein Asset löschen wie DELETE /api/assets unter Windows (seit 0.5.9 auch am Mac, für REST, Verlauf, Bildauswahl und
/// Studio): Was als Clip im Schnitt irgendeines Projekts liegt, bleibt. Vorher prüfte nur das Studio das offene Projekt;
/// im Verlauf gelöscht fehlte der Clip danach, und der Export brach ab.
enum AssetDeletion {
    enum Outcome { case deleted(freedBytes: Int64), notFound, inEdit(project: String) }

    /// Ohne `forever` liegt die Datei noch einen Tag im Papierkorb (seit 1.15.0)
    static func delete(_ id: String, forever: Bool = false) async -> Outcome {
        if let owner = await StudioStore.shared.clipOwner(id) { return .inEdit(project: owner) }
        var bytes: Int64 = 0
        if let record = AssetSnapshot.shared.get(id) {
            let path = AssetStore.shared.fileURL(record.filename).path
            bytes = ((try? FileManager.default.attributesOfItem(atPath: path))?[.size] as? NSNumber)?.int64Value ?? 0
        }
        return await AssetStore.shared.delete(id, forever: forever) ? .deleted(freedBytes: bytes) : .notFound
    }

    static func inEditMessage(_ project: String) -> String {
        t("Liegt als Clip im Schnitt von „\(project)“. Erst den Clip im Studio löschen.",
          "It is a clip in the edit of \"\(project)\". Delete the clip in the Studio first.")
    }

    /// Für die Oberfläche: nil = gelöscht oder nicht mehr da, sonst der Hinweis.
    static func deleteWithNotice(_ id: String) async -> String? {
        if case .inEdit(let project) = await delete(id) { return inEditMessage(project) }
        return nil
    }

    struct Cleared: Sendable {
        let jobs: Int
        let assets: Int
        let bytes: Int64
        var freedMB: Double { (Double(bytes) / 1_048_576 * 100).rounded() / 100 }
    }

    /// „Verlauf leeren“ (Oberfläche und DELETE /api/history, seit 0.5.10), alles oder nur eine Art. Solange ein
    /// Rechenauftrag läuft, 409 wie unter Windows; Downloads, Projektmaterial und Quellen wartender Aufträge bleiben.
    static func clearHistory(kind: String?, forever: Bool = false) async throws -> Cleared {
        if await JobQueue.shared.generating {
            throw APIError(409, t("Es läuft gerade eine Generierung – bitte abwarten.", "A generation is running – please wait."))
        }
        let keep = await StudioStore.shared.usedAssetIDs()
        let busy = await JobQueue.shared.busyAssetIDs()
        let result = await AssetStore.shared.clearHistory(kind: kind, keep: keep, busy: busy, forever: forever)
        let forgotten = await JobQueue.shared.forget(result.jobs, all: kind == nil)
        return Cleared(jobs: result.jobs.union(forgotten).count, assets: result.count, bytes: result.bytes)
    }

    /// Einen Auftrag samt Ergebnissen löschen (DELETE /api/jobs/{id}, seit 0.5.10 wie unter Windows mit den Dateien);
    /// was ein Projekt nutzt, bleibt. nil = weder Auftrag noch Ergebnisse bekannt.
    static func deleteJob(_ id: String, forever: Bool = false) async throws -> (assets: Int, bytes: Int64, kept: Int)? {
        let known = try await JobQueue.shared.delete(id)
        let keep = await StudioStore.shared.usedAssetIDs()
        let result = await AssetStore.shared.deleteResults(ofJob: id, keep: keep, forever: forever)
        guard known || result.count + result.kept > 0 else { return nil }
        return (result.count, result.bytes, result.kept)
    }
}
