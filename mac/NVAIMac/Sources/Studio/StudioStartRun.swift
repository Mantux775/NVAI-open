import Foundation

/// „Startbild erzeugen“ und „Bild erweitern“ an einer Videoszene (scene.start_run, dasselbe Format wie unter Windows): Das
/// Ergebnis wird von selbst das Startbild, auch wenn das Fenster zu war, ein anderes Projekt offen ist oder die App inzwischen
/// neu gestartet wurde (Aufträge auf einer Remote-GPU laufen dann weiter).
enum StudioStartRun {
    static let key = "start_run", made = "start_made"

    /// Ergebnis eines beendeten Auftrags
    struct Ended: Sendable { var files: [String] = []; var pick: String?; var error: String? }

    static func of(_ s: StudioScene) -> StudioFlow.StartRun? {
        guard let r = s.extra[key]?.objectValue else { return nil }
        let error = r["error"]?.stringValue
        return StudioFlow.StartRun(job: r["job"]?.stringValue ?? "", status: error != nil ? "error" : r["done"]?.boolValue == true ? "done" : "running",
                                   variants: r["variants"]?.arrayValue?.compactMap(\.stringValue) ?? [], error: error,
                                   extends: r["kind"]?.stringValue == "extend")
    }

    static func isOpen(_ s: StudioScene) -> Bool { of(s)?.status == "running" }

    /// Auftrag abschicken und an der Szene vermerken. `submit` baut ihn aus dem gerade gelesenen Projekt.
    static func begin(_ store: StudioStore, _ pid: String, sceneID: String, extend: Bool = false,
                      submit: @Sendable (StudioProject, StudioScene) async throws -> JobRecord) async throws -> JobRecord {
        let p = try await store.load(pid)
        guard let s = p.scenes.first(where: { $0.id == sceneID }) else {
            throw StudioError(t("Unbekannte Szene: \(sceneID)", "Unknown scene: \(sceneID)"), notFound: true)
        }
        guard !isOpen(s) else { throw StudioError(t("Für diese Szene entsteht schon ein Startbild.", "A start image is already being made for this scene.")) }
        let token = "st_" + UUID().uuidString.prefix(12).lowercased()
        var run: [String: JSONValue] = ["token": .string(token), "at": .double(Date().timeIntervalSince1970),
                                        "before": s.params["image_asset_id"] ?? .null, "way": s.params["way"] ?? .null]
        if extend { run["kind"] = .string("extend") }
        let begun = run
        func note(_ change: @escaping @Sendable (inout StudioScene) -> Void) async {
            _ = try? await store.update(pid) { q in
                guard let i = q.scenes.firstIndex(where: { $0.id == sceneID }) else { return false }
                change(&q.scenes[i])
                return true
            }
        }
        await note { $0.extra[key] = .object(begun) }
        do {
            let job = try await submit(p, s)
            await note { x in
                guard x.extra[key]?["token"]?.stringValue == token else { return }
                var now = begun
                now["job"] = .string(job.id)
                x.extra[key] = .object(now)
            }
            return job
        } catch {
            let text = error.localizedDescription
            await note { x in
                guard x.extra[key]?["token"]?.stringValue == token else { return }
                var now = begun
                now["error"] = .string(text)
                x.extra[key] = .object(now)
            }
            throw error
        }
    }

    /// Beendete Läufe eines Projekts (Schlüssel = token); was noch rechnet, fehlt
    static func ended(_ p: StudioProject) async -> [String: Ended] {
        var out: [String: Ended] = [:]
        for s in p.scenes {
            guard isOpen(s), let r = s.extra[key]?.objectValue, let token = r["token"]?.stringValue else { continue }
            guard let id = r["job"]?.stringValue, !id.isEmpty else {
                // wird gerade abgeschickt; nach einer Minute ohne Auftrag ist die App dabei beendet worden
                if Date().timeIntervalSince1970 - (r["at"]?.doubleValue ?? 0) > 60 { out[token] = Ended(error: t("Abgebrochen.", "Cancelled.")) }
                continue
            }
            if let job = await JobQueue.shared.job(id) {
                guard job.isFinished else { continue }
                guard job.status == "done", !job.assetIDs.isEmpty else {
                    out[token] = Ended(error: job.status == "error" ? job.error ?? t("Fehlgeschlagen.", "Failed.") : t("Abgebrochen.", "Cancelled."))
                    continue
                }
                // Der Server hat das bessere schon nach vorn gestellt
                out[token] = Ended(files: job.assetIDs, pick: job.remote == nil ? FaceMeasure.best(job.assetIDs) : job.assetIDs.first)
            } else {  // Auftrag dieses Macs aus einem früheren Lauf der App
                let files = await AssetStore.shared.assets(ofJob: id).map(\.id)
                out[token] = files.isEmpty ? Ended(error: t("Abgebrochen.", "Cancelled.")) : Ended(files: files, pick: FaceMeasure.best(files))
            }
        }
        return out
    }

    /// Einen beendeten Lauf an der Szene eintragen: Varianten merken und die bessere einsetzen, wenn inzwischen kein anderes
    /// Startbild gewählt wurde
    static func settle(_ s: inout StudioScene, _ ended: [String: Ended]) -> Bool {
        guard var r = s.extra[key]?.objectValue, let token = r["token"]?.stringValue, let e = ended[token], isOpen(s) else { return false }
        if let error = e.error {
            r["error"] = .string(error)
            s.extra[key] = .object(r)
            return true
        }
        r["variants"] = .array(e.files.map(JSONValue.string))
        r["done"] = .bool(true)
        var all = s.extra[made]?.arrayValue?.compactMap(\.stringValue) ?? []
        for id in e.files where !all.contains(id) { all.append(id) }
        s.extra[made] = .array(all.suffix(40).map(JSONValue.string))
        if let pick = e.pick {
            let before = r["before"]?.stringValue ?? "", way = s.params["way"]?.stringValue
            if way == "text", r["way"]?.stringValue != "text" {
                // während des Laufs auf „Nur Text“ gestellt: für das Zurückwechseln merken, nicht einschalten
                var kept = s.params["way_kept"]?.objectValue ?? [:]
                if (kept["image_asset_id"]?.stringValue ?? "") == before {
                    kept["image_asset_id"] = .string(pick)
                    s.params["way_kept"] = .object(kept)
                }
            } else if (s.params["image_asset_id"]?.stringValue ?? "") == before {
                s.params["image_asset_id"] = .string(pick)
                r["picked"] = .string(pick)
                if way == nil || way == "text" { s.params["way"] = .string("start") }
            }
        }
        s.extra[key] = .object(r)
        return true
    }
}
