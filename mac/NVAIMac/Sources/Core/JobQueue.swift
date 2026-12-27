import Foundation
import Qwen3TTSKit
import CoreGraphics
import LTXV

/// Ein Auftrag – Felder wie `Job` im NVAI-open-Vertrag.
struct JobRecord: Sendable, Identifiable {
    var id: String
    var kind: String                 // txt2img | img2img | download
    var status: String               // queued | running | done | error | cancelled
    var progress: Double = 0
    var stage: String = ""
    var params: JSONValue
    var assetIDs: [String] = []
    var error: String?
    var createdAt: Double
    var startedAt: Double?
    var finishedAt: Double?
    var request: ImageJobRequest?
    /// Foto restaurieren (seit 0.4.6, `POST /api/image/restore`).
    var restore: RestoreJobRequest?
    /// Gesicht nachrechnen (seit 1.1.0, `POST /api/generate/face-fix`).
    var faceFix: FaceFixJobRequest?
    /// Musik oder Klang (seit 0.4.7, `POST /api/generate/audio`).
    var audio: AudioJobRequest?
    /// Sprecherstimme (seit 0.5.3, `POST /api/generate/speech`).
    var speech: SpeechJobRequest?
    /// Video (seit 0.4.8, `POST /api/generate/video`).
    var video: VideoJobRequest?
    /// Export eines Studio-Projekts (Mac-Studio, seit dem Studio-Umbau 30.10.2026).
    var studioExport: StudioExportRequest?
    /// Ton-Forensik: neuer Fall aus Audio-/Videodateien (seit 0.5.11). Ergebnis: Ordner des Falls in `resultPath`.
    var forensic: ForensicImport.Request?
    /// Ton-Forensik: „Sprache erkennen“ (seit 0.5.11)
    var forensicTranscribe: ForensicTranscribe.Request?
    /// Ton-Forensik: „Übersetzen“ (seit 0.5.11)
    var forensicTranslate: ForensicTranslate.Request?
    /// Rechnet auf einer Remote-GPU (seit 1.12.0): eigene Spur je Server, dieser Mac bleibt frei
    var remote: RemoteJobRequest?
    /// Modell, das ein Server für sich lädt (seit 1.12.0)
    var remoteDownload: RemoteDownloadRequest?
    /// Reine Rechenzeit auf dem Server
    var remoteSeconds: Double?
    /// Zwischenstand liegt noch auf dem Server: „Weiter“ macht dort weiter
    var resumable = false
    var resultPath: String?
    var downloadModelID: String?
    /// „Prompt ausbauen“: Eingabe und Ergebnis. Der Auftrag verschwindet danach wieder.
    var expandPrompt: String?
    /// Wofür ausgebaut wird (seit 0.4.8 auch Video); nil = Bild.
    var expandTarget: PromptTarget?
    var expanded: String?
    var cancelRequested = false
    /// Abschnitt während des Laufs (seit Mac 1.0, Konzept „NVAI im Fluss“, wie `phase` der Ereignisse unter Windows):
    /// prepare (bereitet vor), load (Modell lädt), run (rechnet), save (speichert); leer, solange er wartet oder fertig ist
    var phase = ""
    /// Sprache des Clients bzw. der App; Stufen und Fehler des Auftrags folgen ihr.
    var lang: Lang = .en
    /// Je Bild: Sekunden und Speicherspitze – für den Messbericht.
    var timings: [Timing] = []

    struct Timing: Sendable {
        var seconds: Double
        var peakMB: Double
        var loadSeconds: Double
        var width: Int
        var height: Int
        var steps: Int
        var mode: String
        var modelID: String
    }

    var isFinished: Bool { ["done", "error", "cancelled"].contains(status) }

    /// Spur, in der er wartet: dieser Mac (nil) oder je Server rechnen und laden
    var lane: String? { remote.map { "\($0.server)|run" } ?? remoteDownload.map { "\($0.server)|load" } }

    var json: [String: Any] {
        var out: [String: Any] = [
            "id": id, "kind": kind, "status": status, "progress": progress, "stage": stage,
            "params": params.any, "asset_ids": assetIDs,
            "error": error ?? NSNull(),
            "created_at": createdAt,
            "started_at": startedAt ?? NSNull(),
            "finished_at": finishedAt ?? NSNull(),
        ]
        // Ergebnisordner, wenn es einen gibt (Ton-Forensik: der Fall); vorher erfuhr ein REST-Client nicht, wo sein neuer
        // Fall liegt. Der Server lauscht nur auf 127.0.0.1, GET /api/forensic/cases nennt die Ordner ebenso.
        if let resultPath { out["result_path"] = resultPath }
        // Abschnitt nur während des Laufs; der Mac hat keinen WebSocket, die Anzeige in Phasen liest ihn hier
        if status == "running", !phase.isEmpty { out["phase"] = phase }
        if let server = remote?.server ?? remoteDownload?.server {
            out["remote"] = ["id": server, "name": (try? RemoteStore.shared.get(server).name) ?? params["remote"]?["name"]?.stringValue ?? ""]
            if let remoteSeconds { out["remote_seconds"] = remoteSeconds }
        }
        if resumable { out["resumable"] = true }
        return out
    }

    /// Modell, mit dem der Auftrag rechnet (für die Schätzung, ob es noch geladen ist)
    var modelKey: String? {
        switch kind {
        case "txt2audio": return AudioCatalog.id
        case "tts": return SpeechCatalog.id
        case "txt2img", "img2img": return request?.modelID ?? params["model_id"]?.stringValue
        case "txt2video", "img2video": return video?.model.id ?? params["model_id"]?.stringValue
        case "restore": return restore?.modelID
        case "face_fix": return faceFix?.modelID
        default: return nil
        }
    }
}

/// Arbeitet Aufträge nacheinander ab – ein Modell, ein Rechenwerk, wie NVAI-open unter Windows.
actor JobQueue {
    static let shared = JobQueue()

    private var jobs: [String: JobRecord] = [:]
    private var order: [String] = []
    private var runningID: String?
    private var worker: Task<Void, Never>?
    /// Laufender Download als eigene Task, damit „Abbrechen“ ihn mitten in der Datei stoppen kann.
    private var downloadTask: Task<Void, Error>?
    private var videoTask: Task<VideoEngine.Result, Error>?
    private var speechTask: Task<(audio: [Float], seed: UInt64, mode: String?), Error>?
    /// Der laufende Studio-Export, damit „Abbrechen“ ihn stoppt.
    private var exportTask: Task<StudioRender.Result, Error>?
    /// Videodurchgang von „Gesicht nachrechnen“ (seit 1.8.2 gemerkt, damit „Abbrechen“ ihn erreicht)
    private var faceTask: Task<FaceTrack.Result, Error>?
    /// Ton-Forensik: der laufende „Neuer Fall“ (Abbrechen wirkt nach dem aktuellen Tonblock).
    private var forensicTask: Task<URL, Error>?
    private var transcribeTask: Task<ForensicTranscribe.Outcome, Error>?
    private var translateTask: Task<ForensicTranslate.Outcome, Error>?
    /// Die laufende FLUX.2-Rechnung. Das Paket prüft nach jedem Schritt auf Abbruch
    /// (Packages/flux-2-swift-mlx/NVAI-OPEN-CHANGES.md), ein Abbrechen wirkt also innerhalb eines Schritts.
    private var imageTask: Task<CGImage, Error>?
    /// Spuren der Server und ihre laufenden Aufträge (seit 1.12.0)
    private var laneWorkers: [String: Task<Void, Never>] = [:]
    private var laneRunning: [String: String] = [:]
    private var remoteTasks: [String: Task<RemoteJobs.Outcome, Error>] = [:]
    private var onChange: (@Sendable () -> Void)?

    func setOnChange(_ handler: @escaping @Sendable () -> Void) { onChange = handler }

    private func changed() {
        var busy: [String: Int] = [:]
        for j in jobs.values where !j.isFinished { if let s = j.remote?.server ?? j.remoteDownload?.server { busy[s, default: 0] += 1 } }
        RemoteLane.set(busy)
        let open = order.compactMap { id in jobs[id].flatMap { $0.remote != nil && !$0.isFinished ? "\(id)\($0.remote?.remoteIDs ?? [])" : nil } }
        if open != savedRemote {
            savedRemote = open
            RemoteJobsFile.write(order.compactMap { jobs[$0] })
        }
        onChange?()
    }

    private var savedRemote: [String] = []

    private func update(_ id: String, _ change: (inout JobRecord) -> Void) {
        guard var job = jobs[id] else { return }
        change(&job)
        jobs[id] = job
        changed()
    }

    // MARK: Abfragen

    func job(_ id: String) -> JobRecord? { jobs[id] }

    /// Neueste zuerst.
    /// Neueste zuerst, wie GET /api/jobs unter Windows (seit 0.5.9 mit offset, exclude, kind und active; vorher kam mit
    /// active=true auch Fertiges zurück).
    func list(limit: Int = 100, offset: Int = 0, exclude: Set<String> = [], kind: String? = nil, active: Bool = false) -> [JobRecord] {
        let all = order.reversed().compactMap { jobs[$0] }.filter { job in
            !exclude.contains(job.kind) && (kind == nil || job.kind == kind) && (!active || !job.isFinished)
        }
        return Array(all.dropFirst(max(0, offset)).prefix(max(0, limit)))
    }

    /// Der laufende Rechenauftrag; ein laufender Download steht unter currentDownloadID (wie unter Windows, seit 0.5.9).
    var currentJobID: String? {
        if let id = runningID, jobs[id]?.kind != "download" { return id }
        return laneRunning.first { $0.key.hasSuffix("|run") }?.value  // sonst der Auftrag auf einem Server
    }

    /// Liegt das Modell wohl noch im Speicher? Nur ungefähr, ohne die Engines zu fragen (die sind während eines
    /// Auftrags belegt): Es rechnete in dieser Sitzung, und auf Macs, die ein großes Modell zur Zeit laden, war es das
    /// zuletzt benutzte. Für `cold.load` der Schätzung.
    func recentlyUsed(_ model: String) -> Bool {
        let ran = order.compactMap { jobs[$0] }.filter { $0.startedAt != nil && $0.modelKey != nil && $0.remote == nil }
        guard let last = ran.last(where: { $0.status != "queued" }) else { return false }
        return SystemInfo.oneModelAtATime ? last.modelKey == model : ran.contains { $0.modelKey == model }
    }

    var queueDepth: Int { jobs.values.filter { $0.status == "queued" && $0.kind != "download" }.count }

    var downloadDepth: Int { jobs.values.filter { $0.status == "queued" && $0.kind == "download" }.count }

    var currentDownloadID: String? {
        if let id = runningID, jobs[id]?.kind == "download" { return id }
        return laneRunning.first { $0.key.hasSuffix("|load") }?.value
    }

    // MARK: Remote-GPU (seit 1.12.0)

    func submitRemote(_ request: RemoteJobRequest, kind: String, params: [String: JSONValue]) -> JobRecord {
        var job = JobRecord(id: AssetStore.newID("job"), kind: kind, status: "queued", stage: t("wartet", "queued"),
                            params: .object(params), createdAt: Date().timeIntervalSince1970, lang: Lang.current)
        job.remote = request
        add(job)
        return job
    }

    /// Ein Modell auf den Server laden; läuft es schon, derselbe Auftrag
    func submitRemoteDownload(server: String, model: RemoteKit.Model) -> JobRecord {
        let want = RemoteDownloadRequest(server: server, model: model.id)
        if let same = jobs.values.first(where: { $0.remoteDownload == want && !$0.isFinished }) { return same }
        var job = JobRecord(id: AssetStore.newID("job"), kind: "download", status: "queued", stage: t("wartet", "queued"),
                            params: .object(["model_id": .string(model.id), "name": .string(model.name), "server_id": .string(server)]),
                            createdAt: Date().timeIntervalSince1970, lang: Lang.current)
        job.remoteDownload = want
        add(job)
        return job
    }

    /// „Weiter“ an einem abgebrochenen Auftrag, dessen Zwischenstand noch auf dem Server liegt
    func resumeRemote(_ id: String) throws -> JobRecord {
        guard var job = jobs[id], var r = job.remote, job.isFinished, job.resumable, !r.remoteIDs.isEmpty else {
            throw APIError(409, t("Dieser Auftrag lässt sich nicht fortsetzen.", "This job cannot be continued."))
        }
        r.resume = true
        job.remote = r
        job.status = "queued"; job.stage = t("wartet", "queued"); job.error = nil; job.progress = 0
        job.startedAt = nil; job.finishedAt = nil; job.cancelRequested = false; job.resumable = false
        jobs[id] = job
        changed()
        startLane(job)
        return job
    }

    /// Nach einem Neustart: Was auf einem Server noch rechnet oder fertig liegt, wird abgeholt
    func restoreRemote() {
        for e in RemoteJobsFile.read() where jobs[e.id] == nil && (try? RemoteStore.shared.get(e.request.server)) != nil {
            var job = JobRecord(id: e.id, kind: e.kind, status: "queued", stage: t("wartet", "queued"), params: e.params, createdAt: e.created,
                                lang: Lang(rawValue: e.lang) ?? .ui)
            job.remote = e.request
            add(job)
        }
    }

    func resumableRemote(_ server: String) -> [String] {
        jobs.values.filter { $0.remote?.server == server && $0.resumable }.flatMap { $0.remote?.remoteIDs ?? [] }
    }

    /// Unfertige Aufträge auf Servern (Rückfrage beim Beenden)
    func openRemote() -> [JobRecord] { order.compactMap { jobs[$0] }.filter { $0.remote != nil && !$0.isFinished } }

    /// Ein Server wird abgemeldet: Ladeaufträge dorthin abbrechen und kurz warten, bis sie stehen. Angefangenes bleibt dort liegen.
    func endRemoteDownloads(_ server: String) async {
        let open = jobs.values.filter { $0.remoteDownload?.server == server && !$0.isFinished }.map(\.id)
        for id in open { _ = try? cancel(id) }
        for _ in 0 ..< 80 where open.contains(where: { jobs[$0]?.isFinished == false }) { try? await Task.sleep(for: .milliseconds(250)) }
    }

    private func startLane(_ job: JobRecord) {
        guard let lane = job.lane, laneWorkers[lane] == nil else { return }
        laneWorkers[lane] = Task { await self.drainLane(lane) }
    }

    private func drainLane(_ lane: String) async {
        while let id = order.first(where: { jobs[$0]?.status == "queued" && jobs[$0]?.lane == lane }) {
            laneRunning[lane] = id
            await run(id)
            laneRunning[lane] = nil
            changed()
        }
        laneWorkers[lane] = nil
    }

    private func runRemote(_ id: String, _ request: RemoteJobRequest) async throws {
        AppLog.info("Job \(id) started: remote GPU, \(jobs[id]?.kind ?? "")")
        let work = Task {
            try await RemoteJobs.run(id, request, say: { f, stage, phase in Task { await JobQueue.shared.remoteProgress(id, f, stage, phase) } },
                                     note: { ids in await JobQueue.shared.noteRemote(id, ids) })
        }
        remoteTasks[id] = work
        defer { remoteTasks[id] = nil }
        if jobs[id]?.cancelRequested == true { work.cancel() }
        let out = try await work.value
        update(id) {
            $0.assetIDs += out.assets
            $0.remoteSeconds = out.seconds
            $0.resumable = out.resumable
        }
        if let error = out.error, jobs[id]?.cancelRequested != true { throw APIError(500, error) }
    }

    private func noteRemote(_ id: String, _ ids: [String]) {
        update(id) { $0.remote?.remoteIDs = ids; $0.remote?.resume = false }
    }

    private func remoteProgress(_ id: String, _ fraction: Double, _ stage: String, _ phase: String) {
        guard let job = jobs[id], job.status == "running", !job.cancelRequested else { return }
        let f = max(job.progress, min(0.99, fraction))
        guard f != job.progress || stage != job.stage || phase != job.phase else { return }
        update(id) { $0.progress = f; if !stage.isEmpty { $0.stage = stage }; $0.phase = phase }
    }

    private func runRemoteDownload(_ id: String, _ d: RemoteDownloadRequest) async throws {
        guard let model = RemoteKit.shared?.model(d.model) else { throw APIError(404, t("Unbekanntes Modell: \(d.model)", "Unknown model: \(d.model)")) }
        AppLog.info("Download \(id) started on the remote GPU: \(d.model)")
        let work = Task { () -> RemoteJobs.Outcome in
            try await RemoteHosts.shared.host(d.server).reach { f, s in Task { await JobQueue.shared.remoteProgress(id, 0, s, "") } }
            try await RemoteModels.shared.download(d.server, model) { f, s in Task { await JobQueue.shared.remoteProgress(id, f, s, "") } }
            return RemoteJobs.Outcome()
        }
        remoteTasks[id] = work
        defer { remoteTasks[id] = nil }
        if jobs[id]?.cancelRequested == true { work.cancel() }
        _ = try await work.value
    }

    // MARK: Einreichen

    func submit(_ request: ImageJobRequest) -> JobRecord {
        let job = JobRecord(id: AssetStore.newID("job"), kind: request.kind, status: "queued",
                            stage: t("wartet", "queued"), params: request.params, createdAt: Date().timeIntervalSince1970,
                            request: request, lang: request.lang)
        add(job)
        return job
    }

    func submitAudio(_ request: AudioJobRequest) -> JobRecord {
        var job = JobRecord(id: AssetStore.newID("job"), kind: "txt2audio", status: "queued",
                            stage: t("wartet", "queued"), params: request.params, createdAt: Date().timeIntervalSince1970,
                            lang: request.lang)
        job.audio = request
        add(job)
        return job
    }

    func submitVideo(_ request: VideoJobRequest) -> JobRecord {
        var job = JobRecord(id: AssetStore.newID("job"), kind: request.imageAssetID == nil ? "txt2video" : "img2video",
                            status: "queued",
                            stage: t("wartet", "queued"), params: request.params, createdAt: Date().timeIntervalSince1970,
                            lang: request.lang)
        job.video = request
        add(job)
        return job
    }

    /// Studio-Projekt exportieren; läuft in derselben Schlange wie das Erzeugen, damit auf 8 GB nie ein Export neben
    /// einer Videoberechnung liegt.
    func submitStudioExport(_ request: StudioExportRequest) -> JobRecord {
        var job = JobRecord(id: AssetStore.newID("job"), kind: "studio_export", status: "queued",
                            stage: t("wartet", "queued"),
                            params: .object(["project_id": .string(request.projectID), "preset": .string(request.preset)]),
                            createdAt: Date().timeIntervalSince1970, lang: request.lang)
        job.studioExport = request
        add(job)
        return job
    }

    /// Ein Videomodell laden (LTX-Video 2B oder 13B).
    func submitVideoDownload(_ modelID: String = VideoModel.ltxv2B.id) -> JobRecord {
        if let existing = jobs.values.first(where: { $0.downloadModelID == modelID && !$0.isFinished }) {
            return existing
        }
        let job = JobRecord(id: AssetStore.newID("job"), kind: "download", status: "queued", stage: t("wartet", "queued"),
                            params: .object(["model_id": .string(modelID)]),
                            createdAt: Date().timeIntervalSince1970, downloadModelID: modelID, lang: Lang.current)
        add(job)
        return job
    }

    /// Stable Audio 3 laden.
    func submitAudioDownload() -> JobRecord {
        if let existing = jobs.values.first(where: { $0.downloadModelID == AudioCatalog.id && !$0.isFinished }) {
            return existing
        }
        let job = JobRecord(id: AssetStore.newID("job"), kind: "download", status: "queued", stage: t("wartet", "queued"),
                            params: .object(["model_id": .string(AudioCatalog.id)]),
                            createdAt: Date().timeIntervalSince1970, downloadModelID: AudioCatalog.id, lang: Lang.current)
        add(job)
        return job
    }

    /// Ton-Forensik: Fall aus Audio-/Videodateien oder einem VDR-Export anlegen. Dateinamen stehen nicht in den Parametern
    /// (Fälle sind vertraulich; die Liste der Aufträge geht über die REST-Schnittstelle hinaus).
    func submitForensicCase(_ request: ForensicImport.Request) -> JobRecord {
        var job = JobRecord(id: AssetStore.newID("job"), kind: "forensic_case", status: "queued",
                            stage: t("wartet", "queued"),
                            params: .object(["files": .int(request.files.count), "vdr": .bool(request.vdr)]),
                            createdAt: Date().timeIntervalSince1970, lang: Lang.ui)
        job.forensic = request
        add(job)
        return job
    }

    /// Wartet oder läuft schon ein Auftrag dieser Art für denselben Fall (seit 1.8.2, Doppelklick auf „Sprache erkennen“
    /// oder „Übersetzen“): ihn zurückgeben statt einen zweiten Lauf über alle Spuren anzulegen.
    private func openForensicJob(_ kind: String, _ folder: URL) -> JobRecord? {
        jobs.values.first { $0.kind == kind && ($0.status == "queued" || $0.status == "running")
            && $0.resultPath == folder.path }
    }

    /// Ton-Forensik: Sprache erkennen (Whisper large-v3 hinter Silero VAD) für einen Fall.
    func submitForensicTranscribe(_ request: ForensicTranscribe.Request) -> JobRecord {
        if let open = openForensicJob("forensic_transcribe", request.folder) { return open }
        var job = JobRecord(id: AssetStore.newID("job"), kind: "forensic_transcribe", status: "queued",
                            stage: t("wartet", "queued"), params: .object([:]), createdAt: Date().timeIntervalSince1970, lang: Lang.ui)
        job.forensicTranscribe = request
        job.resultPath = request.folder.path
        add(job)
        return job
    }

    /// Ton-Forensik: Übersetzer-Spur übersetzen (Qwen3.5 nach Speicher).
    func submitForensicTranslate(_ request: ForensicTranslate.Request) -> JobRecord {
        if let open = openForensicJob("forensic_translate", request.folder) { return open }
        var job = JobRecord(id: AssetStore.newID("job"), kind: "forensic_translate", status: "queued",
                            stage: t("wartet", "queued"), params: .object([:]), createdAt: Date().timeIntervalSince1970, lang: Lang.ui)
        job.forensicTranslate = request
        job.resultPath = request.folder.path
        add(job)
        return job
    }

    /// Übersetzungsmodell der Ton-Forensik laden (ab 16 GB Qwen3.5-9B, sonst das 4B der Restaurieren-Funktion).
    func submitTranslatorDownload() -> JobRecord {
        let mid = "forensic-translator"
        if let existing = jobs.values.first(where: { $0.downloadModelID == mid && !$0.isFinished }) { return existing }
        let job = JobRecord(id: AssetStore.newID("job"), kind: "download", status: "queued", stage: t("wartet", "queued"),
                            params: .object(["model_id": .string(mid)]), createdAt: Date().timeIntervalSince1970,
                            downloadModelID: mid, lang: Lang.ui)
        add(job)
        return job
    }

    /// Modell der Ton-Forensik laden (Whisper large-v3, Silero VAD).
    func submitDownload(_ model: ForensicModel) -> JobRecord {
        if let existing = jobs.values.first(where: { $0.downloadModelID == model.id && !$0.isFinished }) { return existing }
        let job = JobRecord(id: AssetStore.newID("job"), kind: "download", status: "queued", stage: t("wartet", "queued"),
                            params: .object(["model_id": .string(model.id)]), createdAt: Date().timeIntervalSince1970,
                            downloadModelID: model.id, lang: Lang.ui)
        add(job)
        return job
    }

    /// Sprecherstimme erzeugen (seit 0.5.3), Auftragsart „tts“ wie unter Windows.
    func submitSpeech(_ request: SpeechJobRequest) -> JobRecord {
        var job = JobRecord(id: AssetStore.newID("job"), kind: "tts", status: "queued",
                            stage: t("wartet", "queued"), params: request.params, createdAt: Date().timeIntervalSince1970,
                            lang: request.lang)
        job.speech = request
        add(job)
        return job
    }

    /// Qwen3-TTS laden (beide Fassungen).
    func submitSpeechDownload() -> JobRecord {
        if let existing = jobs.values.first(where: { $0.downloadModelID == SpeechCatalog.id && !$0.isFinished }) {
            return existing
        }
        let job = JobRecord(id: AssetStore.newID("job"), kind: "download", status: "queued", stage: t("wartet", "queued"),
                            params: .object(["model_id": .string(SpeechCatalog.id)]),
                            createdAt: Date().timeIntervalSince1970, downloadModelID: SpeechCatalog.id, lang: Lang.current)
        add(job)
        return job
    }

    func submitFaceFix(_ request: FaceFixJobRequest) -> JobRecord {
        var job = JobRecord(id: AssetStore.newID("job"), kind: "face_fix", status: "queued",
                            stage: t("wartet", "queued"), params: request.params, createdAt: Date().timeIntervalSince1970,
                            lang: request.lang)
        job.faceFix = request
        add(job)
        return job
    }

    func submitRestore(_ request: RestoreJobRequest) -> JobRecord {
        var job = JobRecord(id: AssetStore.newID("job"), kind: "restore", status: "queued",
                            stage: t("wartet", "queued"), params: request.params, createdAt: Date().timeIntervalSince1970,
                            lang: request.lang)
        job.restore = request
        add(job)
        return job
    }

    func submitDownload(_ model: AnyModel) -> JobRecord {
        if let existing = jobs.values.first(where: { $0.downloadModelID == model.id && !$0.isFinished }) {
            return existing
        }
        let job = JobRecord(id: AssetStore.newID("job"), kind: "download", status: "queued", stage: t("wartet", "queued"),
                            params: .object(["model_id": .string(model.id)]),
                            createdAt: Date().timeIntervalSince1970, downloadModelID: model.id, lang: Lang.current)
        add(job)
        return job
    }

    /// LoRA laden (FLUX.2 Klein).
    func submitDownload(_ lora: LoRAModel) -> JobRecord {
        if let existing = jobs.values.first(where: { $0.downloadModelID == lora.id && !$0.isFinished }) {
            return existing
        }
        let job = JobRecord(id: AssetStore.newID("job"), kind: "download", status: "queued", stage: t("wartet", "queued"),
                            params: .object(["model_id": .string(lora.id)]),
                            createdAt: Date().timeIntervalSince1970, downloadModelID: lora.id, lang: Lang.current)
        add(job)
        return job
    }

    /// Zusatzmodell laden (Qwen3.5 für „Automatisch“ beim Restaurieren).
    func submitDownload(_ helper: HelperModel) -> JobRecord {
        if let existing = jobs.values.first(where: { $0.downloadModelID == helper.id && !$0.isFinished }) {
            return existing
        }
        let job = JobRecord(id: AssetStore.newID("job"), kind: "download", status: "queued", stage: t("wartet", "queued"),
                            params: .object(["model_id": .string(helper.id)]),
                            createdAt: Date().timeIntervalSince1970, downloadModelID: helper.id, lang: Lang.current)
        add(job)
        return job
    }

    func submitExpand(_ prompt: String, target: PromptTarget = .image) -> JobRecord {
        let job = JobRecord(id: AssetStore.newID("job"), kind: "expand_prompt", status: "queued", stage: t("wartet", "queued"),
                            params: .object(["prompt": .string(prompt), "target": .string(target.rawValue)]),
                            createdAt: Date().timeIntervalSince1970,
                            expandPrompt: prompt, expandTarget: target, lang: Lang.current)
        add(job)
        return job
    }

    /// Prompt ausbauen und warten: läuft in der Warteschlange (ein Modell zur Zeit), danach wird der
    /// Auftrag gelöscht, damit er nicht im Verlauf steht. Für die Generieren-Seite und die API.
    static func expandAndWait(_ prompt: String, target: PromptTarget = .image) async throws -> (expanded: String, seconds: Double) {
        guard Models.expansionModel != nil || ((target == .social || target == .socialTranslate) && StudioSocial.model != nil) else {
            throw APIError(409, t("Prompt ausbauen braucht FLUX.2 Klein (dessen Text-Encoder schreibt die Beschreibung). "
                                  + "Bitte unter „Modelle“ laden.",
                                  "Expand prompt needs FLUX.2 Klein (its text encoder writes the description). "
                                  + "Please download it under \"Models\"."))
        }
        let started = Date()
        let job = await shared.submitExpand(prompt, target: target)
        var record = job
        while !record.isFinished {
            try? await Task.sleep(for: .milliseconds(300))
            guard let current = await shared.job(job.id) else { break }
            record = current
        }
        try? await shared.delete(job.id)
        if let error = record.error { throw APIError(500, error) }
        guard let text = record.expanded, !text.isEmpty else {
            throw APIError(500, t("Der Prompt kam leer zurück.", "The prompt came back empty."))
        }
        return (text, Date().timeIntervalSince(started))
    }

    private func add(_ job: JobRecord) {
        jobs[job.id] = job
        order.append(job.id)
        // Verlauf begrenzen: alte, fertige Aufträge fallen weg (die Bilder bleiben).
        while order.count > 300, let oldest = order.first, jobs[oldest]?.isFinished ?? true {
            order.removeFirst()
            jobs[oldest] = nil
        }
        changed()
        if job.lane != nil { startLane(job); return }
        if worker == nil {
            worker = Task { await self.drain() }
        }
    }

    // MARK: Abbrechen

    /// Wartende Aufträge fallen sofort weg; ein laufendes Bild endet nach dem aktuellen
    /// Rechenschritt (FLUX.2) bzw. sofort (Core ML).
    func cancel(_ id: String) throws -> JobRecord {
        guard let job = jobs[id] else { throw APIError(404, t("Unbekannter Auftrag: \(id)", "Unknown job: \(id)")) }
        switch job.status {
        case "queued":
            update(id) {
                $0.status = "cancelled"
                $0.stage = t("abgebrochen", "cancelled")
                $0.finishedAt = Date().timeIntervalSince1970
            }
        case "running" where job.lane != nil:
            update(id) {
                $0.cancelRequested = true
                $0.stage = t("bricht ab", "cancelling")
            }
            remoteTasks[id]?.cancel()
        case "running" where job.kind == "download":
            update(id) {
                $0.cancelRequested = true
                $0.stage = t("bricht ab", "cancelling")
            }
            downloadTask?.cancel()
        case "running":
            update(id) {
                $0.cancelRequested = true
                $0.stage = t("bricht ab", "cancelling")
            }
            if job.request?.engine == "coreml" { CoreMLEngine.shared.requestCancel() }
            imageTask?.cancel()
            videoTask?.cancel()
            speechTask?.cancel()
            exportTask?.cancel()
            forensicTask?.cancel()
            transcribeTask?.cancel()
            translateTask?.cancel()
            faceTask?.cancel()
        default:
            break
        }
        return jobs[id]!
    }

    /// Bricht den laufenden Rechenauftrag ab; ein Download bleibt (wie unter Windows, seit 0.5.9: vorher traf
    /// „current“ auch einen Modell-Download, während das Bild des Clients noch wartete).
    func cancelCurrent() -> JobRecord? {
        guard let id = currentJobID else { return nil }
        return try? cancel(id)
    }

    /// Aus dem Verlauf entfernen (fertige) bzw. abbrechen (wartende). Die Dateien löscht DELETE /api/jobs/{id} danach
    /// über `AssetStore.deleteResults` (seit 0.5.10). `known` = der Auftrag stand noch in der Liste; nach einem Neustart
    /// stehen nur noch seine Ergebnisse im Verlauf.
    @discardableResult
    func delete(_ id: String) throws -> Bool {
        guard let job = jobs[id] else { return false }
        if job.status == "running" {
            throw APIError(409, t("Der Auftrag läuft gerade. Abbrechen über POST /api/jobs/current/cancel; "
                                  + "er endet dann nach dem aktuellen Rechenschritt.",
                                  "The job is running. Cancel it with POST /api/jobs/current/cancel; "
                                  + "it then ends after the current step."))
        }
        jobs[id] = nil
        order.removeAll { $0 == id }
        changed()
        return true
    }

    /// Läuft gerade ein Rechenauftrag (kein Download)? „Verlauf leeren“ wartet dann, wie unter Windows.
    var generating: Bool { jobs.values.contains { $0.status == "running" && $0.kind != "download" } }

    /// Assets, die ein wartender oder laufender Auftrag als Quelle nennt (Ausgangsbild, Maske, Referenzen, Stimme,
    /// Endbild): „Verlauf leeren“ lässt sie stehen, wie unter Windows (seit 0.5.10).
    func busyAssetIDs() -> Set<String> {
        var ids = Set<String>()
        for job in jobs.values where !job.isFinished {
            for (key, value) in job.params.objectValue ?? [:] {
                if key.hasSuffix("asset_id"), let s = value.stringValue, !s.isEmpty { ids.insert(s) }
                if key.hasSuffix("asset_ids") { ids.formUnion((value.arrayValue ?? []).compactMap(\.stringValue)) }
            }
        }
        return ids
    }

    /// Fertige Einträge aus der Liste nehmen: nach „Verlauf leeren“ alle (`all`, wie unter Windows auch fehlgeschlagene
    /// und abgebrochene), nach Art nur die, deren Ergebnisse gelöscht wurden. Downloads bleiben. Gibt ihre IDs zurück.
    @discardableResult
    func forget(_ ids: Set<String>, all: Bool) -> Set<String> {
        let gone = Set(jobs.values.filter { $0.isFinished && $0.kind != "download" && (all || ids.contains($0.id)) }.map(\.id))
        guard !gone.isEmpty else { return [] }
        for id in gone { jobs[id] = nil }
        order.removeAll { gone.contains($0) }
        changed()
        return gone
    }

    // MARK: Abarbeiten

    private func nextQueued() -> String? {
        // Downloads und Bilder in Eingangsreihenfolge – ein Modell muss geladen sein, bevor es rechnet.
        order.first { jobs[$0]?.status == "queued" && jobs[$0]?.lane == nil }
    }

    private func drain() async {
        while let id = nextQueued() {
            runningID = id
            await run(id)
            runningID = nil
            changed()
        }
        worker = nil
    }

    private func run(_ id: String) async {
        let lang = jobs[id]?.lang ?? Lang.ui
        await Lang.$request.withValue(lang) { await runInLanguage(id) }
    }

    private func runInLanguage(_ id: String) async {
        update(id) {
            $0.status = "running"
            $0.startedAt = Date().timeIntervalSince1970
            $0.stage = t("startet", "starting")
            $0.phase = $0.kind == "download" ? "" : "prepare"
        }
        guard let job = jobs[id] else { return }
        let started = Date()
        if let r = job.request {
            // job.kind folgt dem Vertrag (txt2img/img2img); fürs Protokoll zählt die Technik --
            // ein Füllen-Auftrag stand dort sonst als „img2img“.
            let technique = r.maskAssetID != nil ? "inpaint"
                : r.imageAssetID != nil ? "img2img"
                : !r.referenceAssetIDs.isEmpty ? "references" : "txt2img"
            AppLog.info("Job \(id) started: \(technique), \(r.modelID), \(r.width)×\(r.height), \(r.steps) steps, \(r.batch) image(s)")
        } else if let m = job.downloadModelID {
            AppLog.info("Download \(id) started: \(m)")
        }
        do {
            if let request = job.remote {
                try await runRemote(id, request)
            } else if let request = job.remoteDownload {
                try await runRemoteDownload(id, request)
            } else if let modelID = job.downloadModelID {
                try await runDownload(id, modelID: modelID)
            } else if let prompt = job.expandPrompt {
                try await runExpand(id, prompt: prompt, target: job.expandTarget ?? .image)
            } else if let audio = job.audio {
                AppLog.info("Job \(id) started: audio, \(Int(audio.seconds)) s, \(audio.steps) steps")
                try await runAudio(id, audio)
            } else if let speech = job.speech {
                AppLog.info("Job \(id) started: speech, \(speech.text.count) characters, \(speech.voiceAssetID == nil ? "described voice" : "voice from a recording")")
                try await runSpeech(id, speech)
            } else if let video = job.video {
                AppLog.info("Job \(id) started: video, \(video.width)×\(video.height), \(video.frames) frames, \(video.fps) fps")
                try await runVideo(id, video)
            } else if let export = job.studioExport {
                AppLog.info("Job \(id) started: studio export, \(export.projectID), \(export.preset)")
                try await runStudioExport(id, export)
            } else if let request = job.forensicTranslate {
                AppLog.info("Job \(id) started: forensic translation")
                try await runForensicTranslate(id, request)
            } else if let request = job.forensicTranscribe {
                AppLog.info("Job \(id) started: forensic speech recognition")
                try await runForensicTranscribe(id, request)
            } else if let forensic = job.forensic {
                AppLog.info("Job \(id) started: forensic case from \(forensic.files.count) file(s)")
                try await runForensicCase(id, forensic)
            } else if let faceFix = job.faceFix {
                AppLog.info("Job \(id) started: face fix of \(faceFix.assetID) from \(faceFix.referenceAssetID), \(faceFix.modelID)")
                try await runFaceFix(id, faceFix)
            } else if let restore = job.restore {
                AppLog.info("Job \(id) started: restore, \(restore.modelID), repair \(restore.repair), colorize \(restore.colorize), \(restore.batch) variant(s)")
                try await runRestore(id, restore)
            } else if let request = job.request {
                try await runImage(id, request)
            }
            // project_id wie unter Windows (seit 0.5.9): Die Ergebnisse gehören gleich zum Studio-Projekt und stehen in
            // seinem Material, bevor der Auftrag „fertig“ meldet. Vorher landeten sie still im allgemeinen Verlauf.
            // studio_project seit 1.8.2 ebenso (Aufträge des Studios): Vorher ordnete erst der nächste Abgleich die Takes zu,
            // und „Verlauf leeren“ löschte sie dazwischen, wenn das Projekt nicht offen war
            if let project = job.params["project_id"]?.stringValue ?? job.params["studio_project"]?.stringValue,
               !project.isEmpty,
               let ids = jobs[id]?.assetIDs, !ids.isEmpty {
                await AssetStore.shared.tag(ids, project: project)
            }
            update(id) {
                let cancelled = $0.cancelRequested
                $0.status = cancelled ? "cancelled" : "done"
                $0.stage = cancelled ? t("abgebrochen", "cancelled") : t("fertig", "done")
                $0.progress = 1
                $0.phase = ""
            }
        } catch where jobs[id]?.cancelRequested == true {
            // Abgebrochen (z. B. Download mitten in der Datei): kein Fehler.
            update(id) {
                $0.status = "cancelled"
                $0.stage = t("abgebrochen", "cancelled")
                $0.phase = ""
            }
            AppLog.info("Job \(id) cancelled by the user")
        } catch {
            let message = (error as? LocalizedError)?.errorDescription ?? String(describing: error)
            update(id) {
                $0.status = "error"
                $0.error = message
                $0.stage = t("Fehler", "error")
                $0.phase = ""
            }
            AppLog.error("Job \(id) failed: \(message)")
        }
        update(id) { $0.finishedAt = Date().timeIntervalSince1970 }
        if let done = jobs[id] {
            let peak = done.timings.map(\.peakMB).max().map { ", peak \(Int($0)) MB" } ?? ""
            AppLog.info("Job \(id) \(done.status) after \(String(format: "%.1f", Date().timeIntervalSince(started))) s\(peak)")
        }
    }

    /// Ton-Forensik: Fall anlegen (`ForensicImport`, aus einem VDR-Export `VDRImport`), abseits des Actors, Fortschritt
    /// über `setProgress`. Der Speicherwächter bricht ab, bevor der Datenträger der Fälle voll läuft.
    private func runForensicCase(_ id: String, _ req: ForensicImport.Request) async throws {
        let root = ForensicCases.directory
        if let free = ForensicDiskGuard.available(root), free < ForensicDiskGuard.reserve {
            throw ForensicError(ForensicDiskGuard.message(root))
        }
        let disk = ForensicDiskGuard(root)
        let work = Task.detached(priority: .userInitiated) { () throws -> URL in
            let progress: (Double, String) -> Void = { fraction, stage in
                Task { await JobQueue.shared.setProgress(id, fraction, stage) }
            }
            if req.vdr, let folder = req.files.first {
                return try await VDRImport.create(folder, name: req.name, progress: progress,
                                                  isCancelled: { Task.isCancelled || disk.low })
            }
            return try await ForensicImport.create(req, progress: progress, isCancelled: { Task.isCancelled || disk.low })
        }
        forensicTask = work
        defer { forensicTask = nil }
        if jobs[id]?.cancelRequested == true { work.cancel() }
        do {
            let url = try await work.value
            update(id) { $0.resultPath = url.path }
        } catch {
            if disk.tripped { throw ForensicError(ForensicDiskGuard.message(root)) }
            throw error
        }
    }

    /// Ton-Forensik: Sprache erkennen. Whisper braucht den Speicher für sich (auf 8 GB erst die anderen Modelle weg)
    /// und wird danach wieder entladen.
    private func runForensicTranscribe(_ id: String, _ req: ForensicTranscribe.Request) async throws {
        await CoreMLEngine.shared.unload()
        await Flux2Engine.shared.unload()
        await AudioEngine.shared.unload()
        await SeedVR2Engine.shared.unload()
        await VisionEngine.shared.unload()
        await ZImageEngine.shared.unload()
        await VideoEngine.shared.unload()
        await SpeechEngine.shared.unload()
        MemoryLog.release()
        let work = Task.detached(priority: .userInitiated) { () throws -> ForensicTranscribe.Outcome in
            try await ForensicTranscribe.run(req, progress: { fraction, stage in
                Task { await JobQueue.shared.setProgress(id, fraction, stage) }
            }, isCancelled: { Task.isCancelled })
        }
        transcribeTask = work
        defer { transcribeTask = nil }
        if jobs[id]?.cancelRequested == true { work.cancel() }
        do {
            let r = try await work.value
            await ForensicASR.shared.unload()
            AppLog.info("Job \(id): \(r.added) blocks, \(r.dropped) dropped, \(r.rejectedVAD) without speech, "
                        + "\(r.regions) regions, \(Int(r.speechSeconds)) s speech in \(Int(r.seconds)) s (\(r.target))")
            update(id) {
                $0.stage = t("\(r.added) Blöcke erkannt", "\(r.added) blocks recognised")
            }
        } catch {
            await ForensicASR.shared.unload()
            throw error
        }
    }

    /// Ton-Forensik: übersetzen; das Sprachmodell braucht den Speicher für sich und wird danach entladen.
    private func runForensicTranslate(_ id: String, _ req: ForensicTranslate.Request) async throws {
        await CoreMLEngine.shared.unload()
        await Flux2Engine.shared.unload()
        await AudioEngine.shared.unload()
        await SeedVR2Engine.shared.unload()
        await VisionEngine.shared.unload()
        await ZImageEngine.shared.unload()
        await VideoEngine.shared.unload()
        await SpeechEngine.shared.unload()
        await ForensicASR.shared.unload()
        MemoryLog.release()
        let work = Task.detached(priority: .userInitiated) { () throws -> ForensicTranslate.Outcome in
            try await ForensicTranslate.run(req, progress: { fraction, stage in
                Task { await JobQueue.shared.setProgress(id, fraction, stage) }
            }, isCancelled: { Task.isCancelled })
        }
        translateTask = work
        defer { translateTask = nil }
        if jobs[id]?.cancelRequested == true { work.cancel() }
        do {
            let r = try await work.value
            AppLog.info("Job \(id): translated \(r.translated), untranslated \(r.untranslated) in \(Int(r.seconds)) s (\(r.model))")
        } catch {
            await ForensicLLM.shared.unload()
            throw error
        }
    }

    func setProgress(_ id: String, _ fraction: Double, _ stage: String) {
        guard let job = jobs[id], job.status == "running", !job.cancelRequested else { return }
        update(id) {
            $0.progress = max($0.progress, min(0.99, fraction))
            $0.stage = stage
            $0.phase = "run"
        }
    }

    /// Abschnitt eines laufenden Auftrags setzen (Modell lädt, rechnet, speichert), mit passender Stufe
    private func setPhase(_ id: String, _ phase: String, stage: String? = nil) {
        guard jobs[id]?.status == "running" else { return }
        update(id) {
            $0.phase = phase
            if let stage { $0.stage = stage }
        }
    }

    private func runStudioExport(_ id: String, _ req: StudioExportRequest) async throws {
        let store = StudioStore.shared
        let p = try await store.load(req.projectID)
        await StudioMediaProbe.prefetch(StudioMediaProbe.referencedAssets([:], p))
        let plan = try StudioRender.plan(p, preset: req.preset, fit: req.fit, safe: req.safe)
        let temp = FileManager.default.temporaryDirectory.appendingPathComponent("\(id).\(plan.preset.ext)")
        let task = Task { try await StudioRender.render(plan, to: temp) { [weak self] fraction, stage in
            Task { await self?.exportProgress(id, fraction: fraction, stage: stage) }
        } }
        exportTask = task
        // Abbrechen kurz nach dem Start (Prefetch, Plan) ging vorher verloren (seit 0.5.9 wie bei Bild und Z-Image)
        if jobs[id]?.cancelRequested == true { task.cancel() }
        defer {
            exportTask = nil
            try? FileManager.default.removeItem(at: temp)  // nach Erfolg schon in die Ablage verschoben, sonst Reste
        }
        let result = try await task.value
        // abgebrochen, während der Export gerade fertig wurde: kein Asset ablegen
        if jobs[id]?.cancelRequested == true { throw CancellationError() }
        setPhase(id, "save", stage: t("speichert", "saving"))
        let meta: [String: JSONValue] = [
            "studio_project": .string(p.id), "preset": .string(req.preset), "encoder": .string(result.encoder),
            "render_seconds": .double((result.renderSeconds * 10).rounded() / 10), "frames": .int(result.frames),
            "width": .int(plan.width), "height": .int(plan.height),
            "loudness_before": .double((result.loudnessBefore * 10).rounded() / 10),
            "gain_db": .double((result.gainDB * 10).rounded() / 10),
            "peak_dbfs": .double((result.peakDBFS * 100).rounded() / 100)]
        // Untertitel: jede gesprochene Zeile als SRT neben dem Film (YouTube und Player nehmen sie so)
        let lines = StudioCommands.srtLines(p)
        let asset = try await AssetStore.shared.addStudioExport(file: result.url, ext: plan.preset.ext, jobID: id,
                                                                prompt: p.name, meta: meta,
                                                                subtitles: lines.isEmpty ? nil : StudioCommands.srt(lines))
        update(id) { $0.assetIDs.append(asset.id) }
    }

    /// Fortschritt des Studio-Exports; späte Meldungen nach dem Ende überschrieben vorher „fertig“ (seit 0.5.9 nicht mehr).
    private func exportProgress(_ id: String, fraction: Double, stage: String) {
        guard jobs[id]?.status == "running", jobs[id]?.phase != "save" else { return }
        update(id) {
            $0.progress = fraction
            $0.stage = stage
            $0.phase = "run"
        }
    }

    private func loadProgress(_ id: String, fraction: Double, message: String, isDownload: Bool) {
        // Fortschrittsmeldungen kommen über Tasks und können nach dem Ende eintreffen.
        guard jobs[id]?.status == "running" else { return }
        update(id) {
            let percent = Int((max(0, min(1, fraction)) * 100).rounded())
            $0.stage = message.isEmpty ? t("lädt Modell (\(percent) %)", "loading model (\(percent) %)") : "\(message) (\(percent) %)"
            if isDownload { $0.progress = max(0, min(0.99, fraction)) }
            // ein Modell lädt in den Speicher: Phase „Modell lädt“ (die erste Rechenstufe schaltet auf „rechnet“)
            if !isDownload && $0.phase != "run" { $0.phase = "load" }
        }
    }

    private func stepProgress(_ id: String, index: Int, of count: Int, step: Int, total: Int) {
        guard jobs[id]?.status == "running" else { return }
        update(id) {
            let inImage = total > 0 ? Double(step) / Double(total) : 0
            $0.progress = min(0.99, (Double(index) + inImage) / Double(max(1, count)))
            let prefix = count > 1 ? t("Bild \(index + 1) von \(count) · ", "image \(index + 1) of \(count) · ") : ""
            $0.stage = prefix + t("Schritt \(step) von \(total)", "step \(step) of \(total)")
            $0.phase = "run"
        }
    }

    private func runDownload(_ id: String, modelID: String) async throws {
        if let video = VideoCatalog.model(modelID) {
            update(id) { $0.stage = t("lädt \(video.name)", "downloading \(video.name)") }
            let report: @Sendable (Double, String) -> Void = { fraction, message in
                Task { await JobQueue.shared.loadProgress(id, fraction: fraction, message: message, isDownload: true) }
            }
            let work = Task { try await video.download(progress: report) }
            downloadTask = work
            defer { downloadTask = nil }
            try await work.value
            return
        }
        if modelID == SpeechCatalog.id {
            update(id) { $0.stage = t("lädt \(SpeechCatalog.name)", "downloading \(SpeechCatalog.name)") }
            let report: @Sendable (Double, String) -> Void = { fraction, message in
                Task { await JobQueue.shared.loadProgress(id, fraction: fraction, message: message, isDownload: true) }
            }
            let work = Task { try await SpeechCatalog.download(progress: report) }
            downloadTask = work
            defer { downloadTask = nil }
            try await work.value
            return
        }
        if modelID == AudioCatalog.id {
            update(id) { $0.stage = t("lädt \(AudioCatalog.name)", "downloading \(AudioCatalog.name)") }
            let report: @Sendable (Double, String) -> Void = { fraction, message in
                Task { await JobQueue.shared.loadProgress(id, fraction: fraction, message: message, isDownload: true) }
            }
            let work = Task { try await AudioCatalog.download(progress: report) }
            downloadTask = work
            defer { downloadTask = nil }
            try await work.value
            return
        }
        if let lora = LoRACatalog.find(modelID) {
            update(id) { $0.stage = t("lädt \(lora.name)", "downloading \(lora.name)") }
            let report: @Sendable (Double, String) -> Void = { fraction, message in
                Task { await JobQueue.shared.loadProgress(id, fraction: fraction, message: message, isDownload: true) }
            }
            let work = Task { try await lora.download(progress: report) }
            downloadTask = work
            defer { downloadTask = nil }
            try await work.value
            return
        }
        if modelID == "forensic-translator" {
            update(id) { $0.stage = t("lädt \(ForensicTranslate.modelName)", "downloading \(ForensicTranslate.modelName)") }
            let report: @Sendable (Double, String) -> Void = { fraction, message in
                Task { await JobQueue.shared.loadProgress(id, fraction: fraction, message: message, isDownload: true) }
            }
            let work = Task { try await ForensicTranslate.download(progress: report) }
            downloadTask = work
            defer { downloadTask = nil }
            try await work.value
            if jobs[id]?.cancelRequested == true { throw CancellationError() }
            return
        }
        if let forensic = ForensicModel.find(modelID) {
            update(id) { $0.stage = t("lädt \(forensic.name)", "downloading \(forensic.name)") }
            let report: @Sendable (Double, String) -> Void = { fraction, message in
                Task { await JobQueue.shared.loadProgress(id, fraction: fraction, message: message, isDownload: true) }
            }
            let work = Task { try await forensic.download(progress: report) }
            downloadTask = work
            defer { downloadTask = nil }
            try await work.value
            if jobs[id]?.cancelRequested == true { throw CancellationError() }
            return
        }
        if let helper = HelperModel.find(modelID) {
            update(id) { $0.stage = t("lädt \(helper.name)", "downloading \(helper.name)") }
            let report: @Sendable (Double, String) -> Void = { fraction, message in
                Task { await JobQueue.shared.loadProgress(id, fraction: fraction, message: message, isDownload: true) }
            }
            let work = Task { try await helper.download(progress: report) }
            downloadTask = work
            defer { downloadTask = nil }
            try await work.value
            if jobs[id]?.cancelRequested == true { throw CancellationError() }
            return
        }
        guard let model = Models.find(modelID) else { throw APIError(404, t("Unbekanntes Modell: \(modelID)", "Unknown model: \(modelID)")) }
        update(id) { $0.stage = t("lädt \(model.name)", "loading \(model.name)") }
        let report: @Sendable (Double, String) -> Void = { fraction, message in
            Task { await JobQueue.shared.loadProgress(id, fraction: fraction, message: message, isDownload: true) }
        }
        let work = Task {
            switch model {
            case .flux(let m):
                await CoreMLEngine.shared.unload()
                await self.freeHelpers()  // lädt nach dem Download gleich in den Speicher: vorher Platz machen
                // Text-Encoder zuerst: das Paket lädt ihn sonst nicht mit, und das Modell bliebe „teilweise geladen“
                try await ModelCatalog.downloadEncoder(m) { fraction, message in report(fraction * 0.25, message) }
                try await Flux2Engine.shared.load(m) { fraction, message in report(0.25 + fraction * 0.75, message) }
            case .coreml(let m):
                try await CoreMLInstaller.install(m, progress: report)
            case .zimage(let m):
                try await m.download(progress: report)
            }
        }
        downloadTask = work
        defer { downloadTask = nil }
        try await work.value
        // Das FLUX.2-Paket bricht nicht mitten in der Datei ab; dann endet es hier.
        if jobs[id]?.cancelRequested == true { throw CancellationError() }
    }

    private func runExpand(_ id: String, prompt: String, target: PromptTarget) async throws {
        if target == .social || target == .socialTranslate, let dir = StudioSocial.model, let system = PromptTargets.system(target) {
            try await runSocialText(id, prompt: prompt, system: system, model: dir)
            return
        }
        guard let model = Models.expansionModel else {
            throw APIError(409, t("FLUX.2 Klein ist nicht geladen.", "FLUX.2 Klein is not downloaded."))
        }
        await CoreMLEngine.shared.unload()
        // Qwen3 neben einem geladenen Video- oder Klangmodell sprengt 8 GB (wie vor einem Video, siehe runVideo).
        if SystemInfo.oneModelAtATime {
            await VideoEngine.shared.unload()
            await AudioEngine.shared.unload()
            await SpeechEngine.shared.unload()
            await SeedVR2Engine.shared.unload()
            await VisionEngine.shared.unload()
            await ZImageEngine.shared.unload()
            MemoryLog.release()
        }
        update(id) {
            switch target {
            case .outline: $0.stage = t("schlägt Szenen vor", "suggesting scenes")
            case .storyboard: $0.stage = t("schreibt das Drehbuch", "writing the storyboard")
            case .social, .socialTranslate: $0.stage = t("schreibt den Begleittext", "writing the post text")
            default: $0.stage = t("baut den Prompt aus", "expanding the prompt")
            }
            $0.phase = "run"
        }
        var text = try await Flux2Engine.shared.expand(prompt, model: model, target: target)
        // Ein einzelner Text ohne Nummern kam trotzdem als „[1] A fishing boat …“ bzw. „[A] A fisher boat …“ zurück
        // (Qwen3-4B, gemessen 18.11. per REST): Der Systemprompt beschreibt die Nummern für den Assistenten. Ohne Nummern
        // im Text fällt jede kurze Marke in Klammern am Zeilenanfang weg.
        if target == .translate, !prompt.trimmingCharacters(in: .whitespacesAndNewlines).hasPrefix("[") {
            text = text.split(separator: "\n", omittingEmptySubsequences: false)
                .map { $0.replacingOccurrences(of: #"^\s*\[[^\]]{1,4}\]\s*"#, with: "", options: .regularExpression) }
                .joined(separator: "\n")
        }
        update(id) { [text] in $0.expanded = text }
        AppLog.info("Expanded prompt: \(prompt.split(separator: " ").count) → \(text.split(separator: " ").count) words")
    }

    /// Begleittext für soziale Netzwerke mit Qwen3.5: Der Text-Encoder von FLUX.2 Klein schreibt nur Englisch brauchbar
    private func runSocialText(_ id: String, prompt: String, system: String, model: URL) async throws {
        await CoreMLEngine.shared.unload()
        await Flux2Engine.shared.unload()
        await freeHelpers()
        update(id) {
            $0.stage = t("schreibt den Begleittext", "writing the post text")
            $0.phase = "run"
        }
        try await ForensicLLM.shared.load(model)
        let text: String
        do { text = try await ForensicLLM.shared.complete(system: system, user: prompt, maxTokens: 400) } catch {
            await ForensicLLM.shared.unload()
            throw error
        }
        if SystemInfo.oneModelAtATime { await ForensicLLM.shared.unload() }
        update(id) { $0.expanded = text }
    }

    private func loadImage(_ assetID: String, _ what: String) async throws -> CGImage {
        guard let asset = await AssetStore.shared.get(assetID) else {
            throw APIError(404, t("\(what): Asset \(assetID) nicht gefunden.", "\(what): asset \(assetID) not found."))
        }
        return try ImageFiles.load(AssetStore.shared.fileURL(asset.filename))
    }

    private func runImage(_ id: String, _ request: ImageJobRequest) async throws {
        var req = request
        guard let any = Models.find(req.modelID) else { throw APIError(404, t("Unbekanntes Modell: \(req.modelID)", "Unknown model: \(req.modelID)")) }
        if case .coreml(let m) = any {
            try await runCoreML(id, req, model: m)
            return
        }
        if case .zimage(let m) = any {
            try await runZImage(id, req, model: m)
            return
        }
        guard case .flux(let model) = any else { return }
        // Nur ein Modell im Speicher: Core ML (und auf kleinen Macs Klang und Schärfen) vorher freigeben.
        await CoreMLEngine.shared.unload()
        await freeHelpers()

        // Eingangsbilder zuerst: ein falsches Asset soll scheitern, bevor das Modell lädt.
        var image: CGImage?
        var mask: CGImage?
        var refs: [CGImage] = []
        if let a = req.imageAssetID { image = try await loadImage(a, t("Ausgangsbild", "Start image")) }
        if let m = req.maskAssetID { mask = try await loadImage(m, t("Maske", "Mask")) }
        for r in req.referenceAssetIDs { refs.append(try await loadImage(r, t("Referenzbild", "Reference image"))) }

        // Outpainting: Bild auf grauem Rand als Referenz, Format = Bild plus Rand (siehe Outpaint).
        var original: CGImage?
        if let edges = req.outpaint, let given = image {
            let source = req.outpaintFit.map { ImageFiles.resized(given, width: $0[0], height: $0[1]) } ?? given
            let size = Outpaint.size(of: source, edges)
            guard size.width <= 2048, size.height <= 2048 else {
                throw APIError(422, t("Erweitert wäre das Bild \(size.width) × \(size.height) px, erlaubt sind höchstens 2048.",
                                      "Extended, the image would be \(size.width) × \(size.height) px; at most 2048 is allowed."))
            }
            original = source
            image = nil
            refs = []
            req.width = size.width
            req.height = size.height
        }

        let mode: EngineMode
        if let image, let mask {
            mode = .inpaint(ImageFiles.resized(image, width: req.width, height: req.height),
                            mask: ImageFiles.resized(mask, width: req.width, height: req.height), references: refs)
        } else if let image {
            // denoise 1.0 hieße: Ausgangsbild verwerfen. Dann dient es als Referenz (wie FLUX 3 unter Windows).
            // Unter 1.0 mittig aufs Zielformat zugeschnitten statt gestreckt (ImageFiles.filled)
            mode = req.denoise >= 0.999
                ? .references([image] + refs)
                : .imageToImage(ImageFiles.filled(image, width: req.width, height: req.height), strength: Float(req.denoise), references: refs)
        } else if !refs.isEmpty {
            mode = .references(refs)
        } else {
            mode = .text   // auch beim Erweitern; dort setzt jeder Durchgang seine Referenz selbst
        }

        let loadStart = Date()
        let alreadyLoaded = await Flux2Engine.shared.currentModelID() == model.id
        update(id) {
            $0.stage = t("lädt \(model.name)", "loading \(model.name)")
            if !alreadyLoaded { $0.phase = "load" }
        }
        try await Flux2Engine.shared.load(model, loras: req.loras) { fraction, message in
            Task { await JobQueue.shared.loadProgress(id, fraction: fraction, message: message, isDownload: false) }
        }
        let loadSeconds = alreadyLoaded ? 0 : Date().timeIntervalSince(loadStart)

        let baseSeed = req.seed ?? UInt64.random(in: 0..<4_294_967_296)
        for index in 0..<req.batch {
            if jobs[id]?.cancelRequested == true { break }
            var seed = baseSeed &+ UInt64(index)
            // Vor dem ersten Schritt liest FLUX.2 bzw. Core ML den Prompt (Text-Encoder): so heißt es auch in „Bereitet vor“
            update(id) {
                $0.stage = req.batch > 1 ? t("Bild \(index + 1) von \(req.batch)", "image \(index + 1) of \(req.batch)")
                    : $0.phase == "run" ? t("rechnet", "generating") : t("liest den Prompt", "reading the prompt")
            }
            let sampler = PeakMemorySampler()
            sampler.start()
            let started = Date()
            var result: CGImage
            do {
                func render(_ m: EngineMode, _ w: Int, _ h: Int, _ s: UInt64) async throws -> CGImage {
                    let job = EngineJob(mode: m, prompt: req.prompt, width: w, height: h,
                                        steps: req.steps, guidance: req.guidance, seed: s)
                    // Eigener Task, damit „Abbrechen“ die Rechnung mitten im Bild beenden kann.
                    let work = Task {
                        try await Flux2Engine.shared.generate(job) { step, total in
                            Task { await JobQueue.shared.stepProgress(id, index: index, of: req.batch, step: step, total: total) }
                        }
                    }
                    imageTask = work
                    defer { imageTask = nil }
                    // Kam der Abbruch, bevor der Task stand, gleich beenden.
                    if jobs[id]?.cancelRequested == true { work.cancel() }
                    return try await work.value
                }
                if let original, let edges = req.outpaint {
                    // Erweitern per Maske in einem Durchgang (OutpaintMask.swift); der Referenzweg ließ
                    // mit FLUX.2 Klein den Rand grau.
                    let padded = Outpaint.padded(original, edges)
                    guard let fill = Outpaint.mask(for: original, edges) else {
                        throw APIError(500, t("Maske fürs Erweitern ließ sich nicht anlegen.", "Could not build the extension mask."))
                    }
                    let gen = Outpaint.generationSize(req.width, req.height)
                    func attempt(_ s: UInt64) async throws -> CGImage {
                        let m = EngineMode.inpaint(ImageFiles.resized(padded, width: gen.width, height: gen.height),
                                                   mask: ImageFiles.resized(fill, width: gen.width, height: gen.height),
                                                   references: [])
                        return ImageFiles.resized(try await render(m, gen.width, gen.height, s),
                                                  width: padded.width, height: padded.height)
                    }
                    var raw = try await attempt(seed)
                    // Blieb Grau im neuen Rand stehen, einmal mit anderem Seed nachrechnen.
                    if Outpaint.greyShare(raw, original: original, edges) > Outpaint.greyLimit,
                       jobs[id]?.cancelRequested != true {
                        AppLog.info("Job \(id): grey left in the border, retrying with the next seed")
                        seed = seed &+ 1000
                        raw = try await attempt(seed)
                    }
                    result = Outpaint.compositeOriginal(result: raw, original: original, edges)
                } else {
                    result = try await render(mode, req.width, req.height, seed)
                }
            } catch {
                _ = sampler.stop()
                throw error
            }
            let seconds = Date().timeIntervalSince(started)
            let peak = sampler.stop()

            let png = try ImageFiles.pngData(ImageFiles.resized(result, width: req.width, height: req.height))
            var meta: [String: JSONValue] = [
                "seed": .int(Int(seed)), "width": .int(req.width), "height": .int(req.height),
                "steps": .int(req.steps), "cfg": .double(Double(req.guidance)),
                "model_name": .string(model.name), "workflow": .string(model.workflow), "engine": .string("mlx"),
                "mode": .string(mode.name), "duration_s": .double((seconds * 10).rounded() / 10),
                "peak_memory_mb": .int(Int(peak)), "chip": .string(SystemInfo.chip),
                "ram_gb": .int(SystemInfo.memoryGB),
            ]
            if index == 0 && loadSeconds >= 0.1 { meta["load_s"] = .double((loadSeconds * 10).rounded() / 10) }
            if let a = req.imageAssetID { meta["image_asset_id"] = .string(a); meta["denoise"] = .double(req.denoise) }
            if let m = req.maskAssetID { meta["mask_asset_id"] = .string(m) }
            if let e = req.outpaint {
                meta["outpaint"] = .array([e.left, e.top, e.right, e.bottom].map { .int($0) })
                if let fit = req.outpaintFit { meta["outpaint_fit"] = .array(fit.map { .int($0) }) }
            }
            if !req.referenceAssetIDs.isEmpty { meta["reference_asset_ids"] = .array(req.referenceAssetIDs.map { .string($0) }) }
            if !req.loras.isEmpty {
                meta["loras"] = .array(req.loras.map { .object(["model_id": .string($0.id), "strength": .double($0.strength)]) })
                // Ob die LoRAs wirklich wirkten (seit 0.5.5, eigene Dateien): veränderte Schichten, unpassende Paare
                if let merge = await Flux2Engine.shared.loraMergeResult() {
                    meta["lora_layers"] = .int(merge.layers)
                    if merge.skipped > 0 { meta["lora_skipped"] = .int(merge.skipped) }
                }
            }

            // Abgebrochen, während das Bild noch dekodiert wurde: nicht mehr in den Verlauf (wie beim Ton)
            if jobs[id]?.cancelRequested == true { throw CancellationError() }
            if index == req.batch - 1 { setPhase(id, "save", stage: t("speichert", "saving")) }
            let asset = try await AssetStore.shared.addImage(png: png, jobID: id, prompt: req.prompt,
                                                             modelID: model.id, meta: meta)
            let timing = JobRecord.Timing(seconds: seconds, peakMB: peak, loadSeconds: index == 0 ? loadSeconds : 0,
                                          width: req.width, height: req.height, steps: req.steps,
                                          mode: mode.name, modelID: model.id)
            update(id) {
                $0.assetIDs.append(asset.id)
                $0.timings.append(timing)
            }
        }
    }

    private func runCoreML(_ id: String, _ req: ImageJobRequest, model: CoreMLModel) async throws {
        var start: CGImage?
        if let a = req.imageAssetID, req.denoise < 0.999 {
            // mittig zugeschnitten statt gestreckt (seit 0.5.9, wie FLUX.2 seit 0.5.8): Core ML rechnet quadratisch
            start = ImageFiles.filled(try await loadImage(a, t("Ausgangsbild", "Start image")), width: model.resolution, height: model.resolution)
        }
        await Flux2Engine.shared.unload()
        await freeHelpers()  // ein Modell zur Zeit, wie bei den anderen Wegen (Stable Audio blieb sonst daneben geladen)
        let loadStart = Date()
        let alreadyLoaded = await CoreMLEngine.shared.currentModelID() == model.id
        update(id) {
            $0.stage = t("lädt \(model.name)", "loading \(model.name)")
            if !alreadyLoaded { $0.phase = "load" }
        }
        try await CoreMLEngine.shared.load(model)
        let loadSeconds = alreadyLoaded ? 0 : Date().timeIntervalSince(loadStart)

        let baseSeed = UInt32(truncatingIfNeeded: req.seed ?? UInt64.random(in: 0..<4_294_967_296))
        for index in 0..<req.batch {
            if jobs[id]?.cancelRequested == true { break }
            let seed = baseSeed &+ UInt32(index)
            // Vor dem ersten Schritt liest FLUX.2 bzw. Core ML den Prompt (Text-Encoder): so heißt es auch in „Bereitet vor“
            update(id) {
                $0.stage = req.batch > 1 ? t("Bild \(index + 1) von \(req.batch)", "image \(index + 1) of \(req.batch)")
                    : $0.phase == "run" ? t("rechnet", "generating") : t("liest den Prompt", "reading the prompt")
            }
            let sampler = PeakMemorySampler()
            sampler.start()
            let started = Date()
            let result: CGImage
            do {
                result = try await CoreMLEngine.shared.generate(
                    model: model, prompt: req.prompt, negative: req.negativePrompt, steps: req.steps,
                    guidance: req.guidance, seed: seed, startingImage: start, strength: Float(req.denoise)
                ) { step, total in
                    Task { await JobQueue.shared.stepProgress(id, index: index, of: req.batch, step: step, total: total) }
                }
            } catch {
                _ = sampler.stop()
                if jobs[id]?.cancelRequested == true { break }
                throw error
            }
            let seconds = Date().timeIntervalSince(started)
            let peak = sampler.stop()
            // Das quadratische Ergebnis mittig aufs bestellte Format zuschneiden statt es zu strecken (seit 0.5.9; ein
            // Studio-Bild 1360 × 768 aus 512² war vorher 2,7-fach breit und 1,5-fach hoch gezogen)
            let png = try ImageFiles.pngData(ImageFiles.filled(result, width: req.width, height: req.height))
            var meta: [String: JSONValue] = [
                "seed": .int(Int(seed)), "width": .int(req.width), "height": .int(req.height),
                "native_size": .int(model.resolution), "steps": .int(req.steps), "cfg": .double(Double(req.guidance)),
                "negative_prompt": .string(req.negativePrompt),
                "model_name": .string(model.name), "workflow": .string(model.workflow), "engine": .string("coreml"),
                "mode": .string(start == nil ? "txt2img" : "img2img"),
                "duration_s": .double((seconds * 10).rounded() / 10), "peak_memory_mb": .int(Int(peak)),
                "chip": .string(SystemInfo.chip), "ram_gb": .int(SystemInfo.memoryGB),
            ]
            if index == 0 && loadSeconds >= 0.1 { meta["load_s"] = .double((loadSeconds * 10).rounded() / 10) }
            if let a = req.imageAssetID { meta["image_asset_id"] = .string(a); meta["denoise"] = .double(req.denoise) }
            // Abgebrochen, während das Bild noch dekodiert wurde: nicht mehr in den Verlauf (wie beim Ton)
            if jobs[id]?.cancelRequested == true { throw CancellationError() }
            if index == req.batch - 1 { setPhase(id, "save", stage: t("speichert", "saving")) }
            let asset = try await AssetStore.shared.addImage(png: png, jobID: id, prompt: req.prompt,
                                                             modelID: model.id, meta: meta)
            let timing = JobRecord.Timing(seconds: seconds, peakMB: peak, loadSeconds: index == 0 ? loadSeconds : 0,
                                          width: req.width, height: req.height, steps: req.steps,
                                          mode: start == nil ? "txt2img" : "img2img", modelID: model.id)
            update(id) {
                $0.assetIDs.append(asset.id)
                $0.timings.append(timing)
            }
        }
    }

    /// Auf Macs bis 16 GB passt neben FLUX.2 kein weiteres Modell: Klang, SeedVR2, Qwen3.5 und Z-Image freigeben.
    private func freeHelpers() async {
        guard SystemInfo.oneModelAtATime else { return }
        await AudioEngine.shared.unload()
        await SpeechEngine.shared.unload()
        await SeedVR2Engine.shared.unload()
        await VisionEngine.shared.unload()
        await ZImageEngine.shared.unload()
        await VideoEngine.shared.unload()
    }

    /// Z-Image Turbo (`ZImageEngine`): Text zu Bild, 8 Schritte.
    private func runZImage(_ id: String, _ req: ImageJobRequest, model: ZImageModel) async throws {
        await CoreMLEngine.shared.unload()
        if SystemInfo.oneModelAtATime {
            await Flux2Engine.shared.unload()
            await AudioEngine.shared.unload()
            await SpeechEngine.shared.unload()
            await SeedVR2Engine.shared.unload()
            await VisionEngine.shared.unload()
            await VideoEngine.shared.unload()
            MemoryLog.release()
        }
        let baseSeed = req.seed ?? UInt64.random(in: 0..<4_294_967_296)
        // Z-Image lädt beim ersten Bild selbst: bis zum ersten Schritt „Modell lädt“
        let zLoaded = await ZImageEngine.shared.currentModelID() == model.id
        for index in 0..<req.batch {
            if jobs[id]?.cancelRequested == true { break }
            let seed = baseSeed &+ UInt64(index)
            update(id) {
                $0.stage = req.batch > 1 ? t("Bild \(index + 1) von \(req.batch)", "image \(index + 1) of \(req.batch)")
                    : t("rechnet", "generating")
                if index == 0 && !zLoaded { $0.phase = "load" }
            }
            let sampler = PeakMemorySampler()
            sampler.start()
            let started = Date()
            let work = Task {
                try await ZImageEngine.shared.generate(
                    model: model, prompt: req.prompt, width: req.width, height: req.height, steps: req.steps, seed: seed,
                    onStep: { step, total in
                        Task { await JobQueue.shared.stepProgress(id, index: index, of: req.batch, step: step, total: total) }
                    },
                    onDecode: { done, total in
                        Task { await JobQueue.shared.decodeProgress(id, index: index, of: req.batch, done: done, total: total) }
                    })
            }
            imageTask = work
            if jobs[id]?.cancelRequested == true { work.cancel() }
            let result: CGImage
            do {
                result = try await work.value
            } catch {
                imageTask = nil
                _ = sampler.stop()
                if jobs[id]?.cancelRequested == true { break }
                throw error
            }
            imageTask = nil
            let seconds = Date().timeIntervalSince(started)
            let peak = sampler.stop()
            MemoryLog.line("after Z-Image")
            let png = try ImageFiles.pngData(ImageFiles.resized(result, width: req.width, height: req.height))
            let meta: [String: JSONValue] = [
                "seed": .int(Int(seed)), "width": .int(req.width), "height": .int(req.height), "steps": .int(req.steps),
                "cfg": .double(0), "model_name": .string(model.name), "workflow": .string(model.workflow),
                "engine": .string("mlx"), "mode": .string("txt2img"),
                "duration_s": .double((seconds * 10).rounded() / 10), "peak_memory_mb": .int(Int(peak)),
                "chip": .string(SystemInfo.chip), "ram_gb": .int(SystemInfo.memoryGB),
            ]
            if jobs[id]?.cancelRequested == true { throw CancellationError() }
            if index == req.batch - 1 { setPhase(id, "save", stage: t("speichert", "saving")) }
            let asset = try await AssetStore.shared.addImage(png: png, jobID: id, prompt: req.prompt, modelID: model.id, meta: meta)
            let timing = JobRecord.Timing(seconds: seconds, peakMB: peak, loadSeconds: 0, width: req.width, height: req.height,
                                          steps: req.steps, mode: "txt2img", modelID: model.id)
            update(id) {
                $0.assetIDs.append(asset.id)
                $0.timings.append(timing)
            }
        }
    }

    // MARK: Musik und Klänge

    /// Stable Audio 3 Medium (`AudioEngine`), wie unter Windows 8 Schritte mit cfg 1; WAV in die Ablage.
    private func runAudio(_ id: String, _ req: AudioJobRequest) async throws {
        await CoreMLEngine.shared.unload()
        if SystemInfo.oneModelAtATime {
            await Flux2Engine.shared.unload()
            await SeedVR2Engine.shared.unload()
            await VisionEngine.shared.unload()
            await ZImageEngine.shared.unload()
            await VideoEngine.shared.unload()
            await SpeechEngine.shared.unload()
            MemoryLog.release()
        }
        let sampler = PeakMemorySampler()
        sampler.start()
        let loadStart = Date()
        let wasLoaded = await AudioEngine.shared.isLoaded
        update(id) {
            $0.stage = t("lädt Stable Audio 3", "loading Stable Audio 3")
            if !wasLoaded { $0.phase = "load" }
        }
        do {
            try await AudioEngine.shared.load()
        } catch {
            _ = sampler.stop()
            throw error
        }
        let loadSeconds = wasLoaded ? 0 : Date().timeIntervalSince(loadStart)
        let seed = req.seed ?? UInt64.random(in: 0..<4_294_967_296)
        update(id) {
            $0.stage = t("rechnet \(Int(req.seconds)) s Klang", "generating \(Int(req.seconds)) s of audio")
            $0.progress = 0.1
            $0.phase = "run"
        }
        let started = Date()
        let wav: Data
        do {
            wav = try await AudioEngine.shared.generate(prompt: req.prompt, seconds: req.seconds, steps: req.steps,
                                                        cfg: req.cfg, seed: seed)
        } catch {
            _ = sampler.stop()
            throw error
        }
        let seconds = Date().timeIntervalSince(started)
        let peak = sampler.stop()
        MemoryLog.line("after Stable Audio 3")
        // Abgebrochen, während Stable Audio rechnete (der Durchgang lässt sich nicht unterbrechen): nichts ablegen, sonst
        // stünde nach dem Abbrechen im Studio trotzdem ein Klang im Verlauf
        if jobs[id]?.cancelRequested == true { throw CancellationError() }
        var meta: [String: JSONValue] = [
            "seed": .int(Int(seed)), "seconds": .double(req.seconds), "steps": .int(req.steps), "cfg": .double(req.cfg),
            "model_name": .string(AudioCatalog.name), "workflow": .string("stable_audio_3"), "engine": .string("mlx"),
            "sample_rate": .int(44_100), "format": .string("wav"),
            "duration_s": .double((seconds * 10).rounded() / 10), "peak_memory_mb": .int(Int(peak)),
            "chip": .string(SystemInfo.chip), "ram_gb": .int(SystemInfo.memoryGB),
        ]
        if loadSeconds >= 0.1 { meta["load_s"] = .double((loadSeconds * 10).rounded() / 10) }
        setPhase(id, "save", stage: t("speichert", "saving"))
        let asset = try await AssetStore.shared.addAudio(wav: wav, jobID: id, prompt: req.prompt, modelID: AudioCatalog.id,
                                                         meta: meta)
        update(id) { $0.assetIDs.append(asset.id) }
    }

    // MARK: Sprecherstimme

    /// Qwen3-TTS (`SpeechEngine`): VoiceDesign für eine beschriebene Stimme, Base zum Übernehmen aus einer Aufnahme;
    /// Ränder gekürzt, Spitze auf −1 dBFS, WAV in die Ablage. Meta wie unter Windows (`speech`, `text`, `mode` …).
    private func runSpeech(_ id: String, _ req: SpeechJobRequest) async throws {
        // Aufnahme zuerst lesen: Ein Fehler darin soll nicht erst nach dem Laden auffallen
        var reference: [Float]?
        var referenceText: String?
        var referenceMode: String?
        var accentKept = "", voiceWords = ""
        if let assetID = req.voiceAssetID {
            guard let record = await AssetStore.shared.get(assetID) else {
                throw APIError(404, t("Aufnahme nicht gefunden: \(assetID)", "Recording not found: \(assetID)"))
            }
            update(id) { $0.stage = t("liest die Aufnahme", "reading the recording") }
            voiceWords = VoiceLibrary.words(req.voiceText, accent: req.accent, of: record)
            let words = voiceWords
            let read = try await SpeechEngine.readReference(AssetStore.shared.fileURL(record.filename), sampleRate: 24_000, withText: !words.isEmpty)
            reference = read.samples
            referenceText = words.isEmpty || read.trimmed ? nil : words
            referenceMode = referenceText != nil ? "text" : (read.trimmed ? "klang (gekuerzt)" : "klang")
            accentKept = VoiceLibrary.keptAccent(req.language, accent: req.accent, of: record)
        }
        await CoreMLEngine.shared.unload()
        if SystemInfo.oneModelAtATime {
            await Flux2Engine.shared.unload()
            await AudioEngine.shared.unload()
            await SeedVR2Engine.shared.unload()
            await VisionEngine.shared.unload()
            await ZImageEngine.shared.unload()
            await VideoEngine.shared.unload()
            MemoryLog.release()
        }
        let kind: Qwen3TTSKindChoice = reference == nil ? .design : .clone
        let sampler = PeakMemorySampler()
        sampler.start()
        let loadStart = Date()
        let wasLoaded = await SpeechEngine.shared.loadedKind == kind.engineKind
        update(id) {
            $0.stage = t("lädt Qwen3-TTS", "loading Qwen3-TTS")
            if !wasLoaded { $0.phase = "load" }
        }
        do {
            try await SpeechEngine.shared.load(kind.engineKind)
        } catch {
            _ = sampler.stop()
            throw error
        }
        let loadSeconds = wasLoaded ? 0 : Date().timeIntervalSince(loadStart)
        let seed = req.seed ?? UInt64.random(in: 0..<4_294_967_296)
        update(id) {
            $0.stage = t("spricht", "speaking")
            $0.progress = 0.15
            $0.phase = "run"
        }
        let started = Date()
        let text = req.text, voice = req.voice, language = req.language
        let refSamples = reference, refText = referenceText
        let work = Task { () -> (audio: [Float], seed: UInt64, mode: String?) in
            guard let refSamples else {
                let made = try await SpeechEngine.shared.design(text: text, instruct: voice, language: language, seed: seed)
                return (made.audio, made.seed, nil)
            }
            // Nicht zu Ende vorgelesen? Dann spräche das Modell zuerst die fehlenden Wörter
            var spoken = refText, mode: String?
            if let words = refText {
                let covered = try await SpeechEngine.shared.covered(words, reference: refSamples, language: language)
                spoken = covered.text.isEmpty ? nil : covered.text
                mode = covered.mode
            }
            let made = try await SpeechEngine.shared.clone(text: text, reference: refSamples, words: spoken, language: language, seed: seed)
            if spoken != nil, !made.kept { mode = "klang (Wortlaut passt nicht)" }
            return (made.audio, made.seed, mode)
        }
        speechTask = work
        defer { speechTask = nil }
        if jobs[id]?.cancelRequested == true { work.cancel() }  // Abbrechen beim Laden (seit 0.5.9)
        let raw: [Float], usedSeed: UInt64
        do {
            let spoken = try await work.value
            raw = spoken.audio
            usedSeed = spoken.seed
            if let mode = spoken.mode { referenceMode = mode }
        } catch {
            _ = sampler.stop()
            throw error
        }
        let seconds = Date().timeIntervalSince(started)
        let peak = sampler.stop()
        MemoryLog.line("after Qwen3-TTS")
        if jobs[id]?.cancelRequested == true { throw CancellationError() }
        let sampleRate = await SpeechEngine.shared.sampleRate
        let samples = SpeechEngine.tidy(raw, sampleRate: sampleRate)
        guard !samples.isEmpty, samples.allSatisfy(\.isFinite) else {
            throw APIError(500, t("Das Modell lieferte keinen gültigen Ton.", "The model returned no valid audio."))
        }
        let audioSeconds = Double(samples.count) / Double(sampleRate)
        var meta: [String: JSONValue] = [
            "speech": .bool(true), "text": .string(req.text), "voice": .string(req.voice),
            "mode": .string(kind == .design ? "design" : "clone"), "language": .string(req.language),
            "seed": .int(Int(usedSeed)), "seconds": .double((audioSeconds * 1000).rounded() / 1000),
            "sample_rate": .int(sampleRate), "format": .string("wav"), "model_name": .string(SpeechCatalog.name),
            "workflow": .string("qwen3tts"), "engine": .string("mlx"),
            "duration_s": .double((seconds * 10).rounded() / 10), "gen_s": .double((seconds * 100).rounded() / 100),
            "peak_memory_mb": .int(Int(peak)), "chip": .string(SystemInfo.chip), "ram_gb": .int(SystemInfo.memoryGB),
        ]
        if loadSeconds >= 0.1 { meta["load_s"] = .double((loadSeconds * 10).rounded() / 10) }
        if let assetID = req.voiceAssetID {
            meta["voice_asset_id"] = .string(assetID)
            meta["voice_text"] = .string(voiceWords)
            meta["voice_reference"] = .string(referenceMode ?? "klang")
            if req.accent == "remove" { meta["accent"] = .string("remove") }
            // Ein Take, der den Akzent behielt, gibt ihn an die nächsten Sätze weiter
            else if !accentKept.isEmpty, referenceMode?.hasPrefix("text") == true { meta["accent_kept"] = .string(accentKept) }
        }
        setPhase(id, "save", stage: t("speichert", "saving"))
        let asset = try await AssetStore.shared.addAudio(wav: SpeechEngine.wav(samples, sampleRate: sampleRate), jobID: id,
                                                         prompt: req.text, modelID: SpeechCatalog.id, meta: meta)
        update(id) { $0.assetIDs.append(asset.id) }
    }

    /// Welche Fassung ein Auftrag braucht.
    private enum Qwen3TTSKindChoice: Equatable {
        case design, clone
        var engineKind: Qwen3TTS.Kind { self == .design ? .voiceDesign : .base }
    }

    // MARK: Video

    /// LTX-Video 2B (`VideoEngine`): Startbild-Encoder, T5, Transformer und Decoder nacheinander, MP4 in die Ablage.
    private func runVideo(_ id: String, _ req: VideoJobRequest) async throws {
        var startImage: CGImage?
        if let image = req.imageAssetID { startImage = try await loadImage(image, t("Startbild", "Start image")) }
        await CoreMLEngine.shared.unload()
        // LTX-2 (28–50 GB) und der 13B brauchen den Speicher auch auf großen Macs (seit 0.5.9)
        if SystemInfo.oneModelAtATime || req.model.isLTX2 || req.model.is13B {
            await Flux2Engine.shared.unload()
            await AudioEngine.shared.unload()
            await SpeechEngine.shared.unload()
            await SeedVR2Engine.shared.unload()
            await VisionEngine.shared.unload()
            await ZImageEngine.shared.unload()
            MemoryLog.release()
        }
        let seed = req.seed ?? UInt64.random(in: 0..<4_294_967_296)
        update(id) { $0.stage = t("liest den Prompt", "reading the prompt") }
        let sampler = PeakMemorySampler()
        sampler.start()
        let started = Date()
        let model = req.model
        let work = Task {
            try await VideoEngine.shared.generate(
                model: model, prompt: req.prompt, width: req.width, height: req.height, frames: req.frames, fps: req.fps, seed: seed,
                startImage: startImage,
                onStep: { step, total in
                    Task { await JobQueue.shared.videoProgress(id, phase: 0, done: step, total: total) }
                },
                onDecode: { done, total in
                    Task { await JobQueue.shared.videoProgress(id, phase: 1, done: done, total: total) }
                })
        }
        videoTask = work
        defer { videoTask = nil }
        if jobs[id]?.cancelRequested == true { work.cancel() }  // Abbrechen beim Startbild oder Entladen (seit 0.5.9)
        let result: VideoEngine.Result
        do {
            result = try await work.value
        } catch {
            _ = sampler.stop()
            throw error
        }
        let seconds = Date().timeIntervalSince(started)
        let peak = sampler.stop()
        MemoryLog.line("after LTX-Video")
        var meta: [String: JSONValue] = [
            "seed": .int(Int(seed)), "width": .int(req.width), "height": .int(req.height), "frames": .int(result.frames),
            "fps": .int(req.fps), "seconds": .double((Double(result.frames) / Double(req.fps) * 100).rounded() / 100),
            "steps": .int(8), "cfg": .double(1), "model_name": .string(req.model.name),
            "workflow": .string((req.model.isLTX2 ? "ltx2_distilled" : "ltxv_distilled") + (req.imageAssetID == nil ? "" : "_i2v")),
            "audio": .bool(req.model.hasAudio),
            "engine": .string("mlx"), "format": .string("mp4"),
            "duration_s": .double((seconds * 10).rounded() / 10), "peak_memory_mb": .int(Int(peak)),
            "chip": .string(SystemInfo.chip), "ram_gb": .int(SystemInfo.memoryGB),
        ]
        for (key, value) in result.timings { meta["\(key)_s"] = .double((value * 10).rounded() / 10) }
        if let image = req.imageAssetID {
            meta["image_asset_id"] = .string(image)
            meta["image_noise_scale"] = .double((Double(LTXPipeline.imageNoiseScale) * 100).rounded() / 100)
        }
        // Abgebrochen, während das Video dekodiert oder geschrieben wurde (LTX-2.3/2.5 prüfen gar nicht): nicht ablegen
        if jobs[id]?.cancelRequested == true {
            try? FileManager.default.removeItem(at: result.url)
            throw CancellationError()
        }
        setPhase(id, "save", stage: t("speichert", "saving"))
        let asset = try await AssetStore.shared.addVideo(mp4: result.url, jobID: id, prompt: req.prompt,
                                                         modelID: req.model.id, meta: meta)
        update(id) { $0.assetIDs.append(asset.id) }
    }

    /// Phase 0: Entrauschen, Phase 1: Dekodieren in Kacheln. Der Anteil folgt der Zeit (seit Mac 1.0, für die Restzeit):
    /// am M1 entrauschte LTX-Video 2B 104–114 s und dekodierte 58–64 s, deshalb Entrauschen bis 64 %, Dekodieren bis 99 %
    /// (vorher 85 % und 14 %: Die Restzeit lief beim Dekodieren eine Minute lang ins Leere).
    private func videoProgress(_ id: String, phase: Int, done: Int, total: Int) {
        guard jobs[id]?.status == "running" else { return }
        update(id) {
            let fraction = total > 0 ? Double(done) / Double(total) : 0
            if phase == 0 {
                $0.progress = min(0.64, 0.02 + 0.62 * fraction)
                $0.stage = t("Schritt \(done) von \(total)", "step \(done) of \(total)")
            } else {
                $0.progress = min(0.99, 0.64 + 0.35 * fraction)
                $0.stage = t("dekodiert · Kachel \(done) von \(total)", "decoding · tile \(done) of \(total)")
            }
            $0.phase = "run"
        }
    }

    // MARK: Restaurieren

    private func restoreProgress(_ id: String, run: Int, of count: Int, label: String, step: Int, total: Int) {
        guard jobs[id]?.status == "running" else { return }
        update(id) {
            let inRun = total > 0 ? Double(step) / Double(total) : 0
            $0.progress = min(0.99, (Double(run) + inRun) / Double(max(1, count)))
            $0.stage = "\(label) · " + t("Schritt \(step) von \(total)", "step \(step) of \(total)")
            $0.phase = "run"
        }
    }

    /// Z-Image dekodiert auf kleinen Macs in Kacheln (1024² am 8-GB-M1: vier).
    private func decodeProgress(_ id: String, index: Int, of count: Int, done: Int, total: Int) {
        guard jobs[id]?.status == "running" else { return }
        update(id) {
            let prefix = count > 1 ? t("Bild \(index + 1) von \(count) · ", "image \(index + 1) of \(count) · ") : ""
            $0.stage = prefix + t("dekodiert · Kachel \(done) von \(total)", "decoding · tile \(done) of \(total)")
            $0.phase = "run"
        }
    }

    private func sharpenProgress(_ id: String, run: Int, of count: Int, done: Int, total: Int) {
        guard jobs[id]?.status == "running" else { return }
        update(id) {
            let inRun = total > 0 ? Double(done) / Double(total) : 0
            $0.progress = min(0.99, (Double(run) + inRun) / Double(max(1, count)))
            $0.stage = t("Schärfen · Kachel \(done) von \(total)", "Sharpening · tile \(done) of \(total)")
            $0.phase = "run"
        }
    }

    /// Ein Lauf von FLUX.2 Klein mit dem Bild als Referenz, in genau der bestellten Größe zurück.
    private func renderReference(_ id: String, image: CGImage, prompt: String, size: (width: Int, height: Int),
                                 steps: Int, guidance: Float, seed: UInt64, run: Int, of count: Int,
                                 label: String) async throws -> CGImage {
        let source = ImageFiles.resized(image, width: size.width, height: size.height)
        let job = EngineJob(mode: .references([source]), prompt: prompt, width: size.width, height: size.height,
                            steps: steps, guidance: guidance, seed: seed)
        let work = Task {
            try await Flux2Engine.shared.generate(job) { step, total in
                Task { await JobQueue.shared.restoreProgress(id, run: run, of: count, label: label, step: step, total: total) }
            }
        }
        imageTask = work
        defer { imageTask = nil }
        if jobs[id]?.cancelRequested == true { work.cancel() }
        return ImageFiles.resized(try await work.value, width: size.width, height: size.height)
    }

    /// Foto restaurieren, wie `jobs._restore` unter Windows: je Variante erst die Schäden (FLUX.2 Klein rechnet
    /// das Foto mit der Anweisung neu, `RestoreTools.align` rückt es aufs Foto; schonend setzt
    /// `RestoreTools.mergeDamage` davon nur die Schäden ins Foto in voller Auflösung), dann die Farbe (FLUX.2 Klein
    /// färbt, übernommen wird nur Lab a/b auf die Helligkeit des Fotos bzw. des restaurierten Bildes). Ohne
    /// Restaurieren behält das eingefärbte Foto seine volle Auflösung. „auto“ fragt vorher Qwen3.5 4B nach der Art
    /// der Schäden (`VisionEngine`), einmal je Auftrag und vor dem Laden von FLUX.2 (beide passen auf 8 GB nicht
    /// zugleich).
    private func runRestore(_ id: String, _ req: RestoreJobRequest) async throws {
        var fluxModel: CatalogModel?
        if req.repair || req.colorize {
            guard case .flux(let m)? = Models.find(req.modelID) else {
                throw APIError(404, t("Unbekanntes Modell: \(req.modelID)", "Unknown model: \(req.modelID)"))
            }
            fluxModel = m
        }
        let photo = try await loadImage(req.imageAssetID, t("Foto", "Photo"))
        await CoreMLEngine.shared.unload()
        if SystemInfo.oneModelAtATime {
            await AudioEngine.shared.unload()
            await SpeechEngine.shared.unload()
            await ZImageEngine.shared.unload()
            await VideoEngine.shared.unload()
            // SeedVR2 bleibt nach einem abgebrochenen Schärfen geladen: vor FLUX.2 weg damit (8 GB reichen nicht für beide)
            if req.repair || req.colorize { await SeedVR2Engine.shared.unload() }
        }
        var kind: (mode: String, answer: String?)?
        if req.repair && req.repairMode == "auto" {
            if HelperModel.vision.installed {
                update(id) { $0.stage = t("Schäden entfernen · prüft die Art der Schäden", "Removing damage · checking the kind of damage") }
                if SystemInfo.oneModelAtATime, await VisionEngine.shared.cachedAnswer(req.imageAssetID) == nil {
                    await Flux2Engine.shared.unload()
                }
                let started = Date()
                let r = try await VisionEngine.shared.restoreKind(photo, assetID: req.imageAssetID)
                MemoryLog.release()
                MemoryLog.line("after Qwen3.5")
                kind = (r.gentle ? "gentle" : "thorough", r.answer)
                AppLog.info("Job \(id): automatic restore picked \(kind!.mode) in \(String(format: "%.1f", Date().timeIntervalSince(started))) s (\(r.answer))")
            } else {
                // Ohne Bild-Sprachmodell wie unter Windows ohne Upsampler: gründlich lässt keine Schäden stehen.
                kind = ("thorough", nil)
            }
        }
        let repairMode = kind?.mode ?? req.repairMode
        let baseSeed = req.seed ?? UInt64.random(in: 0..<4_294_967_296)
        let runsPerVariant = (req.repair ? 1 : 0) + (req.colorize ? 1 : 0)
        // Läufe für den Fortschritt: je Variante die FLUX-Schritte, dazu das Schärfen.
        let count = (runsPerVariant + (req.sharpen ? 1 : 0)) * req.batch
        func baseMeta(_ seed: UInt64, _ variant: Int) -> [String: JSONValue] {
            [
                "restore": .object(["repair": .bool(req.repair), "colorize": .bool(req.colorize), "sharpen": .bool(req.sharpen)]),
                "source_asset_id": .string(req.imageAssetID),
                "source_size": .array([.int(photo.width), .int(photo.height)]),
                "seed": .int(Int(seed)), "engine": .string("mlx"), "notes": .string(req.notes), "variant": .int(variant),
                "chip": .string(SystemInfo.chip), "ram_gb": .int(SystemInfo.memoryGB),
            ]
        }
        // Ergebnis je Variante nach dem letzten Schritt; gespeichert wird erst am Ende (Schärfen kommt nach allen
        // FLUX-Läufen, weil SeedVR2 und FLUX.2 auf 8 GB nicht zugleich passen).
        var outputs: [(image: CGImage, meta: [String: JSONValue], seconds: [String: JSONValue], peak: Double)] = []

        if let model = fluxModel {
            let loadStart = Date()
            let alreadyLoaded = await Flux2Engine.shared.currentModelID() == model.id
            update(id) {
                $0.stage = t("lädt \(model.name)", "loading \(model.name)")
                if !alreadyLoaded { $0.phase = "load" }
            }
            try await Flux2Engine.shared.load(model) { fraction, message in
                Task { await JobQueue.shared.loadProgress(id, fraction: fraction, message: message, isDownload: false) }
            }
            let loadSeconds = alreadyLoaded ? 0 : Date().timeIntervalSince(loadStart)
            MemoryLog.line("FLUX.2 loaded")
            let features = AnyModel.flux(model).features
            let steps = features["steps"] as? Int ?? 4
            let guidance = Float(features["cfg"] as? Double ?? 1.0)
            func instruction(_ text: String) -> String { req.notes.isEmpty ? text : "\(text) \(req.notes)" }
            let repairLabel = t("Schäden entfernen", "Removing damage"), colorLabel = t("Einfärben", "Colorizing")

            for k in 0..<req.batch {
                if jobs[id]?.cancelRequested == true { break }
                let seed = baseSeed &+ UInt64(k)
                let sampler = PeakMemorySampler()
                sampler.start()
                var current = photo
                var seconds: [String: JSONValue] = [:]
                var meta = baseMeta(seed, k + 1)
                meta["model_name"] = .string(model.name)
                meta["workflow"] = .string(model.workflow)
                do {
                    if req.repair {
                        let started = Date()
                        let size = RestoreJobRequest.workingSize(photo.width, photo.height,
                                                                 megapixels: req.megapixels ?? RestoreJobRequest.repairMegapixels)
                        let raw = try await renderReference(id, image: photo, prompt: instruction(RestoreJobRequest.repairInstruction),
                                                            size: size, steps: steps, guidance: guidance, seed: seed,
                                                            run: k * runsPerVariant, of: count, label: repairLabel)
                        let (aligned, alignment) = RestoreTools.align(raw, to: photo)
                        current = aligned
                        var info: [String: JSONValue] = [
                            "mode": .string(req.repairMode), "width": .int(size.width), "height": .int(size.height),
                            "align": alignment.json,
                        ]
                        if let kind { info["auto"] = .string(kind.mode); info["auto_answer"] = kind.answer.map { .string($0) } ?? .null }
                        if repairMode == "gentle" {
                            // Schonend: Foto in voller Auflösung, nur die Schäden aus dem Ergebnis von FLUX.2.
                            update(id) { $0.stage = repairLabel + " · " + t("setzt ein", "merging") }
                            let (merged, mergeInfo) = await Task.detached { RestoreTools.mergeDamage(aligned, onto: photo) }.value
                            current = merged
                            info["merge"] = mergeInfo
                        }
                        meta["repair"] = .object(info)
                        seconds["repair"] = .double((Date().timeIntervalSince(started) * 10).rounded() / 10)
                    }
                    if req.colorize && jobs[id]?.cancelRequested != true {
                        let started = Date()
                        let size = RestoreJobRequest.workingSize(current.width, current.height,
                                                                 megapixels: RestoreJobRequest.colorizeMegapixels)
                        let raw = try await renderReference(id, image: current, prompt: instruction(RestoreJobRequest.colorizeInstruction),
                                                            size: size, steps: steps, guidance: guidance, seed: seed &+ 101,
                                                            run: k * runsPerVariant + (req.repair ? 1 : 0), of: count,
                                                            label: colorLabel)
                        let (aligned, alignment) = RestoreTools.align(raw, to: current)
                        let (colored, info) = RestoreTools.colorize(aligned, onto: current)
                        current = colored
                        var colorInfo = info.objectValue ?? [:]
                        colorInfo["width"] = .int(size.width)
                        colorInfo["height"] = .int(size.height)
                        colorInfo["align"] = alignment.json
                        meta["colorize"] = .object(colorInfo)
                        seconds["colorize"] = .double((Date().timeIntervalSince(started) * 10).rounded() / 10)
                    }
                } catch {
                    _ = sampler.stop()
                    throw error
                }
                let peak = sampler.stop()
                MemoryLog.line("after variant \(k + 1)")
                if jobs[id]?.cancelRequested == true { break }
                if k == 0 && loadSeconds >= 0.1 { meta["load_s"] = .double((loadSeconds * 10).rounded() / 10) }
                outputs.append((current, meta, seconds, peak))
            }
        } else {
            var meta = baseMeta(baseSeed, 1)
            meta["model_name"] = .string(HelperModel.sharpen.name)
            meta["workflow"] = .string("seedvr2")
            outputs = [(photo, meta, [:], 0)]
        }

        // Schärfen und vergrößern: auf Foto × scale, höchstens sharpenMaxPixels (wie unter Windows features.max_pixels).
        if req.sharpen && jobs[id]?.cancelRequested != true && !outputs.isEmpty {
            guard let dir = HelperModel.sharpen.localPath else {
                throw APIError(409, t("SeedVR2 3B ist nicht geladen (unter „Modelle“ → Zusätze).",
                                      "SeedVR2 3B is not downloaded (under \"Models\" → Add-ons)."))
            }
            var w = Int((Double(photo.width) * req.scale).rounded()), h = Int((Double(photo.height) * req.scale).rounded())
            let limit = Double(HelperModel.sharpenMaxPixels)
            if Double(w * h) > limit {
                let k = (limit / Double(w * h)).squareRoot()
                w = Int(Double(w) * k)
                h = Int(Double(h) * k)
            }
            let label = t("Schärfen", "Sharpening")
            if SystemInfo.oneModelAtATime {
                await Flux2Engine.shared.unload()
                MemoryLog.release()
            }
            MemoryLog.line("before SeedVR2")
            let loadStart = Date()
            let wasLoaded = await SeedVR2Engine.shared.isLoaded
            update(id) {
                $0.stage = label + " · " + t("lädt SeedVR2", "loading SeedVR2")
                if !wasLoaded { $0.phase = "load" }
            }
            try await SeedVR2Engine.shared.load(dir)
            let loadSeconds = wasLoaded ? 0 : Date().timeIntervalSince(loadStart)
            MemoryLog.line("SeedVR2 loaded")
            for i in outputs.indices {
                if jobs[id]?.cancelRequested == true { break }
                let started = Date()
                let sampler = PeakMemorySampler()
                sampler.start()
                let source = outputs[i].image
                let run = runsPerVariant * req.batch + i
                let seed = baseSeed &+ 201 &+ UInt64(i)
                let work = Task {
                    try await SeedVR2Engine.shared.upscale(source, width: w, height: h, seed: seed) { done, total in
                        Task { await JobQueue.shared.sharpenProgress(id, run: run, of: count, done: done, total: total) }
                    }
                }
                imageTask = work
                if jobs[id]?.cancelRequested == true { work.cancel() }
                let sharpened: CGImage
                do {
                    sharpened = try await work.value
                } catch {
                    imageTask = nil
                    _ = sampler.stop()
                    throw error
                }
                imageTask = nil
                outputs[i].image = sharpened
                var info: [String: JSONValue] = [
                    "model_id": .string(HelperModel.sharpen.id), "width": .int(w), "height": .int(h),
                    "scale": .double(req.scale), "tile": .int(SeedVR2Engine.tile),
                ]
                if i == 0 && loadSeconds >= 0.1 { info["load_s"] = .double((loadSeconds * 10).rounded() / 10) }
                outputs[i].meta["sharpen"] = .object(info)
                outputs[i].meta["upscale_model_name"] = .string(HelperModel.sharpen.name)
                outputs[i].seconds["sharpen"] = .double((Date().timeIntervalSince(started) * 10).rounded() / 10)
                outputs[i].peak = max(outputs[i].peak, sampler.stop())
            }
            MemoryLog.line("after SeedVR2")
            // Auf kleinen Macs Platz machen für das nächste Bild mit FLUX.2.
            if SystemInfo.oneModelAtATime { await SeedVR2Engine.shared.unload() }
        }
        if jobs[id]?.cancelRequested == true { return }

        // Im Verlauf soll stehen, wie restauriert wurde (bei „auto“ die getroffene Wahl).
        let repaired = repairMode == "gentle" ? t("schonend restauriert", "restored gently")
            : t("gründlich restauriert", "restored thoroughly")
        let parts = [req.repair ? repaired : nil, req.colorize ? t("eingefärbt", "colorized") : nil,
                     req.sharpen ? t("geschärft", "sharpened") : nil].compactMap { $0 }
        let label = t("Foto ", "Photo ") + parts.joined(separator: ", ")
        setPhase(id, "save", stage: t("speichert", "saving"))
        for out in outputs {
            var meta = out.meta
            meta["seconds"] = .object(out.seconds)
            meta["width"] = .int(out.image.width)
            meta["height"] = .int(out.image.height)
            meta["peak_memory_mb"] = .int(Int(out.peak))
            let asset = try await AssetStore.shared.addImage(png: try ImageFiles.pngData(out.image), jobID: id,
                                                             prompt: req.notes.isEmpty ? label : "\(label): \(req.notes)",
                                                             modelID: fluxModel?.id ?? HelperModel.sharpen.id, meta: meta)
            update(id) { $0.assetIDs.append(asset.id) }
        }
    }

    private func faceProgress(_ id: String, _ progress: Double, _ step: String) {
        guard jobs[id]?.status == "running", jobs[id]?.cancelRequested != true else { return }
        update(id) {
            $0.progress = min(0.99, progress)
            $0.stage = t("Gesicht nachrechnen", "Recomputing the face") + " · " + step
            $0.phase = "run"
        }
    }

    /// Womit ein Gesicht gemalt wird, und was dabei herauskam (nur im Auftrag selbst geändert)
    private final class FacePaint: @unchecked Sendable {
        let reference: CGImage, prompt: String, side: Int, steps: Int, guidance: Float, seed: UInt64, video: Bool
        var align: JSONValue = .null, seconds = 0.0

        init(reference: CGImage, prompt: String, side: Int, steps: Int, guidance: Float, seed: UInt64, video: Bool) {
            (self.reference, self.prompt, self.side, self.steps, self.guidance, self.seed, self.video) = (reference, prompt, side, steps, guidance, seed, video)
        }
    }

    /// Ein Gesicht neu malen: Kopfausschnitt mit weichgezeichneten Gesichtszügen und das Foto als Referenzen für FLUX.2 Klein,
    /// das Ergebnis ausgerichtet zurück ins Bild. `number`: die wievielte Stelle eines Videos
    private func paintFace(_ id: String, _ image: CGImage, _ face: FaceFix.Box, _ how: FacePaint, number: Int) async throws -> CGImage {
        guard let prep = await Task.detached(operation: { FaceFix.prepare(image, face: face, size: how.side) }).value else {
            throw APIError(500, t("Der Kopfausschnitt ließ sich nicht anlegen.", "Could not cut out the head."))
        }
        let (low, high) = !how.video ? (0.05, 0.95) : number == 1 ? (0.05, 0.45) : (0.24 + 0.12 * Double(number), 0.34 + 0.12 * Double(number))
        let place = number == 1 ? "" : t("Stelle \(number) im Clip", "place \(number) in the clip") + " · "
        let job = EngineJob(mode: .references([prep.soft, how.reference]), prompt: how.prompt, width: how.side, height: how.side,
                            steps: how.steps, guidance: how.guidance, seed: how.seed)
        let started = Date()
        let work = Task {
            try await Flux2Engine.shared.generate(job) { step, total in
                let at = low + (high - low) * Double(step) / Double(max(1, total))
                Task { await JobQueue.shared.faceProgress(id, at, place + t("Schritt \(step) von \(total)", "step \(step) of \(total)")) }
            }
        }
        imageTask = work
        defer { imageTask = nil }
        if jobs[id]?.cancelRequested == true { work.cancel() }
        let raw = try await work.value
        if jobs[id]?.cancelRequested == true { throw CancellationError() }
        how.seconds += Date().timeIntervalSince(started)
        guard let placed = await Task.detached(operation: { FaceFix.composite(image, result: raw, crop: prep.crop, face: face, box: prep.box) }).value else {
            throw APIError(500, t("Das Gesicht ließ sich nicht einsetzen.", "Could not place the face."))
        }
        if number == 1 { how.align = placed.1 }
        return placed.0
    }

    /// „Gesicht nachrechnen“ (seit 1.1.0, wie `face_fix` unter Windows): das Gesicht in einem Bild aus dem Originalfoto neu malen
    /// (`paintFace`), im Video an einer Stelle mit offenen Augen, durch den Clip verfolgen und an bis zu drei weiteren malen, wo es
    /// nicht mehr passt (`FaceTrack`). Ein neues Ergebnis, die Quelle bleibt.
    private func runFaceFix(_ id: String, _ req: FaceFixJobRequest) async throws {
        guard case .flux(let model)? = Models.find(req.modelID) else {
            throw APIError(404, t("„Gesicht nachrechnen“ braucht FLUX.2 Klein (unter „Modelle“).",
                                  "“Recompute face” needs FLUX.2 Klein (under “Models”)."))
        }
        guard let src = await AssetStore.shared.get(req.assetID) else {
            throw APIError(404, t("Bild oder Video nicht gefunden: \(req.assetID)", "Image or video not found: \(req.assetID)"))
        }
        let isVideo = AssetStore.mediaSuffixes.contains((src.filename as NSString).pathExtension.lowercased())
            && src.kind != "audio"
        let url = (isVideo ? AssetStore.shared.masterURL(src) : nil) ?? AssetStore.shared.fileURL(src.filename)
        let photo = try await loadImage(req.referenceAssetID, t("Foto", "Photo"))
        update(id) { $0.stage = t("sucht das Gesicht", "finding the face"); $0.phase = "prepare" }
        let clip = isVideo ? try await FaceTrack.Clip(url) : nil
        let (index, key, image, faces) = try await Task.detached { () -> (Int, FaceTrack.Picture?, CGImage, [FaceFix.Box]) in
            guard let clip else {
                let image = try ImageFiles.load(url)
                return (0, nil, image, FaceFix.detect(image))
            }
            let index = try FaceTrack.openFrame(clip, seconds: FaceFix.keySeconds)
            guard let key = try clip.picture(index), let image = key.cg else { throw APIError(422, t("Das Video hat keine Bilder.", "The video has no frames.")) }
            return (index, key, image, FaceFix.detect(image))
        }.value
        guard let face = FaceFix.pick(faces, left: req.left) else {
            throw APIError(422, t("Kein Gesicht gefunden (frontal, ab rund 40 px Höhe).", "No face found (frontal, about 40 px tall or more)."))
        }
        await CoreMLEngine.shared.unload()
        if SystemInfo.oneModelAtATime {
            await AudioEngine.shared.unload()
            await SpeechEngine.shared.unload()
            await ZImageEngine.shared.unload()
            await VideoEngine.shared.unload()
            await SeedVR2Engine.shared.unload()
        }
        let loadStart = Date()
        let alreadyLoaded = await Flux2Engine.shared.currentModelID() == model.id
        update(id) {
            $0.stage = t("lädt \(model.name)", "loading \(model.name)")
            if !alreadyLoaded { $0.phase = "load" }
        }
        try await Flux2Engine.shared.load(model) { fraction, message in
            Task { await JobQueue.shared.loadProgress(id, fraction: fraction, message: message, isDownload: false) }
        }
        let loadSeconds = alreadyLoaded ? 0 : Date().timeIntervalSince(loadStart)
        let features = AnyModel.flux(model).features, side = FaceFix.side, seed = req.seed ?? UInt64.random(in: 0..<4_294_967_296)
        // Foto mit seinem Seitenverhältnis, längste Seite wie der Ausschnitt
        let scale = Double(side) / Double(max(photo.width, photo.height))
        let reference = ImageFiles.resized(photo, width: max(16, Int((Double(photo.width) * scale / 16).rounded()) * 16),
                                           height: max(16, Int((Double(photo.height) * scale / 16).rounded()) * 16))
        let drawn = req.params["drawn"]?.boolValue ?? (FaceFix.isDrawn(req.referenceAssetID) || FaceFix.isDrawn(req.assetID))
        let how = FacePaint(reference: reference, prompt: FaceFix.prompt(drawn: drawn), side: side, steps: features["steps"] as? Int ?? 4,
                            guidance: Float(features["cfg"] as? Double ?? 1.0), seed: seed, video: isVideo)
        func tenth(_ s: Double) -> Double { (s * 10).rounded() / 10 }
        var meta: [String: JSONValue] = [
            "source_asset_id": .string(src.id), "reference_asset_id": .string(req.referenceAssetID),
            "model_name": .string(model.name), "workflow": .string(model.workflow), "seed": .int(Int(seed)),
            "engine": .string("mlx"), "chip": .string(SystemInfo.chip), "ram_gb": .int(SystemInfo.memoryGB),
        ]
        if loadSeconds >= 0.1 { meta["load_s"] = .double(tenth(loadSeconds)) }
        var info: [String: JSONValue] = ["face": face.json, "faces_found": .int(faces.count), "side": .int(side)]
        guard let clip, let key else {
            let fixed = try await paintFace(id, image, face, how, number: 1)
            setPhase(id, "save", stage: t("speichert", "saving"))
            info["align"] = how.align
            info["seconds"] = .object(["flux": .double(tenth(how.seconds))])
            meta["face_fix"] = .object(info)
            meta["width"] = .int(fixed.width)
            meta["height"] = .int(fixed.height)
            let asset = try await AssetStore.shared.addImage(png: try ImageFiles.pngData(fixed), jobID: id,
                                                             prompt: src.prompt, modelID: model.id, meta: meta)
            update(id) { $0.assetIDs.append(asset.id) }
            return
        }
        // Video: Das Modell bleibt geladen, bis alle Stellen gemalt sind. Ein eigener, gemerkter Task: „Abbrechen“ wirkt überall
        let tmp = FileManager.default.temporaryDirectory.appendingPathComponent("nvai_face_\(id).mp4"), started = Date()
        let work = Task.detached { () async throws -> FaceTrack.Result in
            let places = try await FaceTrack.places(clip, first: index, key: key, face: face, following: {
                Task { await JobQueue.shared.faceFollowing(id) }
            }, paint: { image, face, number in try await JobQueue.shared.paintFace(id, image, face, how, number: number) })
            if SystemInfo.oneModelAtATime { await Flux2Engine.shared.unload() }
            let step = t("legt das Gesicht auf jedes Bild", "placing the face on every frame")
            await JobQueue.shared.faceProgress(id, 0.84, step)
            return try await FaceTrack.render(clip, places, to: tmp) { f in Task { await JobQueue.shared.faceProgress(id, 0.84 + 0.15 * f, step) } }
        }
        faceTask = work
        defer { faceTask = nil }
        if jobs[id]?.cancelRequested == true { work.cancel() }
        let result = try await work.value
        if jobs[id]?.cancelRequested == true {
            try? FileManager.default.removeItem(at: tmp)
            throw CancellationError()
        }
        info["align"] = how.align
        info["seconds"] = .object(["flux": .double(tenth(how.seconds)), "video": .double(tenth(Date().timeIntervalSince(started) - how.seconds))])
        info["key_seconds"] = .double(result.fps > 0 ? (Double(index) / result.fps * 1000).rounded() / 1000 : 0)
        info["key_frame"] = .int(index)
        info["keys"] = .array(result.keys.map { .int($0) })
        info["track_misses"] = .int(result.misses)
        info["faded_frames"] = .int(result.kept)
        info["lid_frames"] = .int(result.lids)
        meta["face_fix"] = .object(info)
        meta["width"] = .int(result.width)
        meta["height"] = .int(result.height)
        meta["fps"] = .double(result.fps)
        meta["frames"] = .int(result.frames)
        meta["seconds"] = .double(result.fps > 0 ? (Double(result.frames) / result.fps * 1000).rounded() / 1000 : 0)
        if let lead = src.meta["lead_in_s"] { meta["lead_in_s"] = lead }  // der Schnitt überspringt ihn weiterhin
        setPhase(id, "save", stage: t("speichert", "saving"))
        let asset = try await AssetStore.shared.addVideo(mp4: tmp, jobID: id, prompt: src.prompt, modelID: model.id, meta: meta)
        update(id) { $0.assetIDs.append(asset.id) }
    }

    /// zwischen zwei gemalten Stellen: der Balken bleibt, wo er ist
    private func faceFollowing(_ id: String) {
        faceProgress(id, max(0.46, jobs[id]?.progress ?? 0), t("verfolgt das Gesicht durch den Clip", "following the face through the clip"))
    }
}
