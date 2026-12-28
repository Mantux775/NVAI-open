import AppKit
import AVFoundation
import CoreImage
import SwiftUI

/// Zustand der Studio-Oberfläche wie in panels/Studio.tsx unter Windows: offenes Projekt, Auswahl (eine Art, wahlweise
/// mehrere), Zwischenablage, Werkzeug, Magnet, Abspielkopf, Zoom, Exportstand. Jede Änderung ist ein Befehl an den
/// StudioStore; Änderungen von außen (Claude per REST, fertige Aufträge) kommen über onChange.
@MainActor
final class StudioModel: ObservableObject {
    static let shared = StudioModel()

    /// text (seit 1.11.0): im Monitor klicken setzt einen Textblock, Ziehen verschiebt ihn
    enum Tool: String { case select, razor, scale, text }
    enum Kind: String { case scene, clip, marker, transition, media, text }

    @Published var projects: [(id: String, name: String)] = []
    @Published var project: StudioProject? { didSet { if project?.updatedAt != oldValue?.updatedAt || project?.id != oldValue?.id { scheduleEstimates() } } }
    @Published var undoCount = 0

    // MARK: NVAI im Fluss (seit Mac 1.0, Bildschirme D und E)

    /// „Startbild erzeugen“ je Szene: Auftrag, Stand, Varianten (läuft weiter, wenn man eine andere Szene wählt)
    var startRuns: [String: StudioFlow.StartRun] {
        Dictionary((project?.scenes ?? []).compactMap { s in StudioStartRun.of(s).map { (s.id, $0) } }, uniquingKeysWith: { a, _ in a })
    }
    /// Geschätzte Rechenzeit je Szene (wie „Neu erzeugen“ sie abschicken würde) und je Startbild-Lauf
    @Published var estimates: [String: JobEstimate] = [:]
    @Published var startEstimates: [String: JobEstimate] = [:]
    /// Den Assistenten öffnen (erster Start, großer Knopf); zählt hoch
    @Published var wizardRequest = 0
    /// Fenster „Für soziale Netzwerke“
    @Published var socialOpen = false
    /// Stelle der Komposition in Sekunden, an der er ein Szenario einfügt; ohne beginnt er ein ganzes Video
    var wizardAt: Double?
    /// Ein Feld der Szene nach einem Klick auf den großen Knopf in den Blick holen (n zählt hoch)
    struct FocusRequest: Equatable {
        let scene: String
        let field: String
        let n: Int
    }
    @Published var focusRequest: FocusRequest?
    /// Stand des Schnitts beim letzten Export aus der Oberfläche: Ist er seither anders, ist der Export nicht mehr frisch
    private var exportSig: (job: String, sig: String)?
    private var estimateTask: Task<Void, Never>?
    @Published var redoCount = 0
    /// Auswahl: immer nur eine Art (Szene, Clip, Marker, Übergang = Clip-ID, Material), wahlweise mehrere davon.
    @Published var kind: Kind?
    @Published var selected: Set<String> = []
    @Published var playhead = 0  // Ticks
    @Published var pxPerSecond = UserDefaults.standard.object(forKey: "studio.zoom") as? Double ?? 40 {
        didSet { UserDefaults.standard.set(pxPerSecond, forKey: "studio.zoom") }
    }
    /// Was gerade über der Arbeitsfläche steht (seit 1.12.1 wie unter Windows): Kurze Meldungen gehen nach 3,5 s und 60 ms je
    /// Zeichen von selbst (höchstens 20 s, beim Zeigen darauf bleiben sie), Fehler bleiben bis zum Klick.
    struct Message: Equatable { let id = UUID(); let text: String; let stays: Bool }
    @Published private(set) var message: Message?
    private var messageTimer: Task<Void, Never>?
    /// Kurze Meldung; nil räumt sie weg
    var notice: String? { get { message?.text } set { say(newValue, stays: false) } }
    /// Fehler oder etwas, das noch offen ist
    var problem: String? { get { message.flatMap { $0.stays ? $0.text : nil } } set { say(newValue, stays: true) } }

    private func say(_ text: String?, stays: Bool) {
        messageTimer?.cancel()
        guard let text, !text.isEmpty else {
            if message != nil { message = nil }
            return
        }
        message = Message(text: text, stays: stays)
        holdMessage(false)
    }

    /// Der Zeiger liegt auf der Meldung: Sie bleibt, bis er sie verlässt.
    func holdMessage(_ on: Bool) {
        messageTimer?.cancel()
        guard !on, let m = message, !m.stays else { return }
        messageTimer = Task { [weak self] in
            try? await Task.sleep(nanoseconds: UInt64(min(20_000, 3_500 + m.text.count * 60)) * 1_000_000)
            guard !Task.isCancelled, let self, self.message?.id == m.id else { return }
            self.message = nil
        }
    }
    /// Hinweiskarte nach dem Assistenten (Mac 0.5.6); im Modell, damit der Prüfstand sie vor dem Foto schließen kann
    @Published var wizardCoach = false
    @Published var playing = false
    @Published var tool: Tool = .select
    /// Magnet (S): Ziehen rastet an 0, Abspielkopf, Szenen- und Clipkanten und Markern ein (9 px); aus: Umschalttaste.
    @Published var magnet = UserDefaults.standard.object(forKey: "studio.magnet") as? Bool ?? true {
        didSet { UserDefaults.standard.set(magnet, forKey: "studio.magnet") }
    }
    @Published var shiftHeld = false
    /// Weiße Linie, solange ein Ziehen an einem Rastpunkt hängt.
    @Published var snapLine: Int?
    /// Wo die Maus über der Zeitleiste steht (für „hier“ in den Rechtsklick-Menüs und die Schnittlinie).
    @Published var hoverTicks = 0
    @Published var hoverTrack: String?
    /// Exportstand in der Leiste.
    @Published var exportJob: JobRecord?
    @Published var conformItems: [JSONValue]?
    /// Prüfbericht des Projekts (StudioRepair): nach dem Import und über „Projekt prüfen …“; nil = kein Blatt
    @Published var repairIssues: [JSONValue]?
    /// Bild, das gerade erweitert werden soll (Dialog)
    @Published var extending: StudioExtendView.Target?
    @Published var conformSummary: [String: JSONValue] = [:]
    /// Tempo-Rückfrage: Meldung und Wiederholen mit overlap.
    @Published var collision: (message: String, retry: (String) -> Void)?
    /// Versatz einer gezogenen Gruppe (Szenen, Clips, Marker) bis zum Loslassen.
    @Published var groupDrag: CGFloat = 0
    @Published var groupDragY: CGFloat = 0
    /// Textblock, dessen Textfeld den Fokus bekommen soll (Doppelklick, neu gesetzt); die Eigenschaften holen es ab
    @Published var textFocus: String?
    /// Quellansicht: der Monitor zeigt ein Material statt des Schnitts (Klick in der Materialliste, Esc zurück).
    @Published var source: AssetRecord?
    /// Stand der laufenden Aufträge der Szenen (Auftrag → Anteil 0…1 und Schritt) für die Anzeige neben „Übernehmen“.
    @Published var jobProgress: [String: (progress: Double, stage: String)] = [:]
    /// Wie viele Szenen dieser Lauf hatte (für „fertig/gesamt“); 0, sobald nichts mehr erzeugt wird.
    @Published var runTotal = 0

    private(set) var clipboard: (kind: Kind, items: [JSONValue], cut: Bool)?

    let store = StudioStore.shared
    let preview = StudioPreview()
    private var started = false
    private var poll: Task<Void, Never>?
    private var exportPoll: Task<Void, Never>?
    private var keyMonitor: Any?
    /// Vorschau im Vollbild (seit 1.4.0, wie Monitor.tsx unter Windows): eigenes Fenster mit dem Monitor
    @Published var monitorFull = false
    private var monitorWindow: NSWindow?
    /// Player der Quelle (angeklicktes Material): einer für Monitor und Vollbildfenster, damit der Ton nicht doppelt läuft
    @Published var sourcePlayer: AVPlayer?
    /// Ziel des letzten Bildschritts, solange der Abspieler noch dorthin springt (schnelles Drücken zählt sonst doppelt)
    private var sourceTarget: Double?
    /// Rollposition und sichtbarer Bereich der Zeitleiste (Inhaltskoordinaten ohne Kopfspalte), für den Abspielkopf am
    /// Rand (seit 1.4.0)
    @Published var timelineScroll = ScrollPosition(edge: .leading)
    var timelineVisible: CGRect = .zero
    private var edgeOver: CGFloat = 0
    private var edgeTask: Task<Void, Never>?
    /// Eingaben in den Eigenschaften, die noch nicht gespeichert sind (ein Feld übernimmt erst bei Enter oder beim
    /// Verlassen; ein Klick auf einen Knopf nimmt ihm auf dem Mac den Fokus nicht), und laufende Befehle.
    private var pendingEdits: [UUID: () -> Void] = [:]
    /// Steht irgendwo eine ungespeicherte Eingabe (seit 1.8.2, „Prompt ausbauen“ prüft das vor dem Übernehmen)
    var hasPendingEdits: Bool { !pendingEdits.isEmpty }
    private var inflight = 0
    private var idleWaiters: [CheckedContinuation<Void, Never>] = []

    var fps: Double { project.map { Double($0.settings.fps[0]) / Double($0.settings.fps[1]) } ?? 24 }
    var snapping: Bool { magnet != shiftHeld }
    var busyScenes: Int { project?.scenes.filter { !$0.jobs.isEmpty || $0.waitingFor != nil }.count ?? 0 }
    private var startsOpen: Bool { project.map { p in StudioReframe.isCutting(p.id) || p.scenes.contains { StudioStartRun.isOpen($0) || StudioReframe.isOpen($0) } } ?? false }
    private var cardsOpen: Bool { project?.characters.contains { !$0.cardJobs.isEmpty } ?? false }

    /// Die Szene, die gerade rechnet, mit ihrem Auftrag (wie unter Windows: die erste mit einem laufenden Auftrag).
    var currentGeneration: (scene: StudioScene, progress: Double, stage: String)? {
        for s in project?.scenes ?? [] {
            for id in s.jobs { if let p = jobProgress[id] { return (s, p.progress, p.stage) } }
        }
        return nil
    }

    // MARK: Projekt

    func start() async {
        guard !started else { return }
        started = true
        await store.setOnChange { p in Task { @MainActor in StudioModel.shared.changed(p) } }
        await reloadList()
        let last = UserDefaults.standard.string(forKey: "studio.project") ?? ""
        if let id = projects.first(where: { $0.id == last })?.id ?? projects.first?.id {
            await open(id)
        }
        watchExports()
    }

    private func changed(_ p: StudioProject) {
        if p.id == project?.id {
            if p.updatedAt != project?.updatedAt {
                project = p
                prune()
                preview.invalidate()
                preview.prepare(p)
                showFrame()
                measureStarts(p)
            }
            Task { await updateHistory() }
        } else if project == nil {
            Task { await open(p.id) }  // wie unter Windows: ein neues Projekt öffnet sich, wenn keins offen ist
        }
        Task { await reloadList() }
        watchJobs()
    }

    /// Startbilder ohne Messung (etwa hochgeladene) im Hintergrund nachholen: Ihre Gesichter entscheiden, ob der Clip hält
    private func measureStarts(_ p: StudioProject) {
        let ids = p.scenes.filter { $0.lane == "video" && $0.kind == "video" }.compactMap { $0.params["image_asset_id"]?.stringValue }
            .filter { AssetSnapshot.shared.get($0).map { !TakeCheck.measured($0) } ?? false }
        if !ids.isEmpty { Task { await TakeChecker.shared.add(ids) } }
    }

    /// Neue Messwerte an Takes oder Startbildern (TakeChecker): Zeichen und Hinweise neu zeichnen
    func measured() { objectWillChange.send() }

    func reloadList() async {
        projects = await store.list().compactMap { v in
            guard let id = v["id"]?.stringValue else { return nil }
            return (id, v["name"]?.stringValue ?? id)
        }
    }

    private func updateHistory() async {
        guard let id = project?.id else { return }
        let h = await store.history(id)
        undoCount = h.undo
        redoCount = h.redo
    }

    func open(_ id: String) async {
        do {
            let p = try await StudioGenerator.shared.refresh(store, id)
            if project?.id != p.id { exportJob = nil }  // sonst zeigte die Leiste den Export des vorigen Projekts
            project = p
            UserDefaults.standard.set(id, forKey: "studio.project")
            clearSelection()
            playhead = 0
            preview.invalidate()
            preview.prepare(p)
            await updateHistory()
            showFrame()
            await StudioReframe.resume(store, p)
            watchJobs()
        } catch {
            problem = error.localizedDescription
        }
    }

    func newProject() async {
        do {
            let p = try await store.create()
            await reloadList()
            await open(p.id)
        } catch {
            problem = error.localizedDescription
        }
    }

    /// „Fassung in anderem Format“: neues Projekt, die Startbilder als Ausschnitte der abgenommenen Bilder
    func reformat(_ format: String) async {
        await commitEdits()
        guard let id = project?.id else { return }
        do {
            let r = try await StudioReframe.reformat(store, id, format: format)
            await reloadList()
            await open(r.project.id)
            notice = t("Neues Projekt „\(r.project.name)“ mit \(r.scenes) Szenen. Die Startbilder werden jetzt aus den abgenommenen Bildern zugeschnitten und mit SeedVR2 geschärft; prüfe jeden Ausschnitt in den Eigenschaften der Szene, bevor du Videos erzeugst.",
                       "New project \"\(r.project.name)\" with \(r.scenes) scenes. The start images are now being cut from the approved pictures and sharpened with SeedVR2; check every crop in the scene properties before you generate videos.")
        } catch {
            problem = error.localizedDescription
        }
    }

    func deleteProject() async {
        guard let id = project?.id else { return }
        do {
            try await store.delete(id)
            project = nil
            await reloadList()
            if let first = projects.first { await open(first.id) }
        } catch {
            problem = error.localizedDescription
        }
    }

    /// Offene Eingabe eines Felds anmelden (nil meldet ab); `commitEdits` übernimmt sie vor Erzeugen und Export.
    func registerEdit(_ token: UUID, _ flush: (() -> Void)?) { pendingEdits[token] = flush }

    /// Offene Eingaben übernehmen und warten, bis alle Befehle gespeichert sind: vor Erzeugen, Übernehmen und Export
    /// (sonst lief „Erzeugen“ direkt nach dem Tippen mit dem alten Prompt).
    func commitEdits() async {
        let flushes = Array(pendingEdits.values)
        pendingEdits.removeAll()
        flushes.forEach { $0() }
        await Task.yield()  // die eben angestoßenen Befehle beginnen (Hauptthread, der Reihe nach)
        while inflight > 0 { await withCheckedContinuation { idleWaiters.append($0) } }
    }

    /// Befehl ausführen; Fehler erscheinen in der Hinweisleiste.
    @discardableResult
    func run(_ command: String, _ params: StudioParams = [:]) async -> JSONValue? {
        guard let id = project?.id else { return nil }
        inflight += 1
        defer {
            inflight -= 1
            if inflight == 0 {
                idleWaiters.forEach { $0.resume() }
                idleWaiters.removeAll()
            }
        }
        do {
            let (p, result) = try await store.apply(id, command, params)
            project = p
            prune()
            notice = nil
            await updateHistory()
            return result
        } catch {
            problem = error.localizedDescription
            return nil
        }
    }

    /// Mehrere Befehle als ein Schritt im Rückgängig.
    @discardableResult
    func batch(_ commands: [(String, StudioParams)]) async -> [JSONValue]? {
        guard !commands.isEmpty else { return [] }
        if commands.count == 1 { return await run(commands[0].0, commands[0].1).map { [$0] } }
        let list: [JSONValue] = commands.map { .object(["command": .string($0.0), "params": .object($0.1)]) }
        return await run("batch", ["commands": .array(list)])?["results"]?.arrayValue
    }

    func undo() async {
        guard let id = project?.id else { return }
        do { project = try await store.undo(id); prune(); await updateHistory() } catch { problem = error.localizedDescription }
    }

    func redo() async {
        guard let id = project?.id else { return }
        do { project = try await store.redo(id); prune(); await updateHistory() } catch { problem = error.localizedDescription }
    }

    // MARK: Erzeugen, Übernehmen, Export

    /// Was „Szenen erzeugen“ in der Werkzeugleiste erzeugt: die gewählten Szenen (auch mit Take, also neu; ohne die,
    /// die gerade laufen oder warten), ohne Auswahl nil = alle Szenen ohne Take. Nutzer 18.11. auf dem MacBook: „ich
    /// kann keine neue Szene erzeugen, es sagt mir alle szenen haben schon einen Take“: Eine kopierte Szene bringt den
    /// Take ihrer Vorlage mit, und der Knopf überging die Auswahl, zu der die Meldung riet.
    var scenesToGenerate: [String]? {
        guard kind == .scene, !selected.isEmpty, let p = project else { return nil }
        return p.scenes.filter { selected.contains($0.id) && $0.jobs.isEmpty && $0.waitingFor == nil }.map(\.id)
    }

    /// Anzahl gewählter Szenen für die Beschriftung des Knopfs
    var pickedScenes: Int { kind == .scene ? selected.count : 0 }

    /// Läuft gerade ein „Erzeugen“ aus der Oberfläche (seit 1.8.2): Ein zweiter Klick währenddessen tut nichts.
    private var generating = false

    /// `final`: „⇧ Final“, aus den Entwürfen dieser Szenen die fertigen Clips rechnen (seit 1.12.1, auf der Remote-GPU)
    func generate(_ sceneIDs: [String]? = nil, final: Bool = false) async {
        guard !generating else { return }
        generating = true
        defer { generating = false }
        await commitEdits()
        guard let id = project?.id else { return }
        // Wie unter Windows entscheidet der Generator, nachdem er den Stand aufgeräumt hat (fertige und verwaiste
        // Aufträge); vorher prüfte die App hier am zwischengespeicherten Stand und brach mit „Alle Szenen haben schon
        // einen Take“ ab, ohne ihn zu fragen
        do {
            let result = try await StudioGenerator.shared.generate(store, id, sceneIDs: sceneIDs, final: final)
            let jobs = result["jobs"]?.objectValue?.count ?? 0
            let waiting = result["waiting"]?.objectValue?.count ?? 0
            let errors = (result["errors"]?.objectValue ?? [:]).values.compactMap(\.stringValue)
            var text = t("\(jobs) Szene(n) abgeschickt. Fertige erscheinen als Takes.", "\(jobs) scene(s) queued. Finished ones appear as takes.")
            if waiting > 0 { text += " " + t("\(waiting) Anschluss-Szene(n) folgen danach.", "\(waiting) chained scene(s) follow afterwards.") }
            if !errors.isEmpty {
                text = t("\(jobs) abgeschickt, \(errors.count) nicht: ", "\(jobs) queued, \(errors.count) not: ") + errors.joined(separator: " · ")
            } else if jobs == 0 && waiting == 0 {
                text = sceneIDs == nil
                    ? t("Alle Szenen haben schon einen Take. Eine Szene wählen, dann erzeugt „Gewählte erzeugen“ sie neu (auch eine kopierte Szene, die den Take ihrer Vorlage mitbringt).",
                        "Every scene already has a take. Select a scene, and \"Generate selected\" makes it again (also a copied scene that brought the take of its original).")
                    : t("Die gewählten Szenen laufen schon oder warten auf die Szene, an die sie anschließen.",
                        "The selected scenes are already running or waiting for the scene they continue.")
            }
            if errors.isEmpty { notice = text } else { problem = text }
            project = try await store.load(id)
            watchJobs()
        } catch {
            problem = error.localizedDescription
        }
    }

    /// „Startbild erzeugen“ für eine Videoszene: zwei Varianten im Projektordner; die bessere wird das Startbild der Szene, wenn
    /// inzwischen kein anderes gewählt wurde (StudioStartRun trägt sie ein, auch ohne dieses Fenster)
    func generateStartImage(_ sceneID: String) async throws {
        await commitEdits()  // ein eben getippter Prompt zuerst
        guard let id = project?.id else { return }
        let env = store.env
        _ = try await StudioStartRun.begin(store, id, sceneID: sceneID) { p, s in try await StudioGenerator.submitStartImage(p, s, env) }
        await AppState.shared.refresh()
        watchJobs()
    }

    /// Startbilder für mehrere Szenen (großer Knopf „Startbilder für Szene 3 und 4 erzeugen“): je Szene ein Lauf, die
    /// Schlange rechnet sie nacheinander
    func startImages(_ ids: [String]) {
        for id in ids where startRuns[id]?.status != "running" {
            Task {
                do { try await generateStartImage(id) } catch { problem = error.localizedDescription }
            }
        }
    }

    // MARK: Schätzungen (seit Mac 1.0)

    /// Zeiten je Szene neu schätzen, kurz entprellt (nach jeder Änderung des Projekts und wenn ein Modell dazukommt).
    /// Schlägt eine Schätzung fehl, bleibt die letzte stehen: Ein Knopf ohne Zeit ist besser als ein falscher.
    func scheduleEstimates() {
        estimateTask?.cancel()
        guard let p = project else { return }
        estimateTask = Task { [weak self] in
            try? await Task.sleep(for: .milliseconds(400))
            guard !Task.isCancelled, let self else { return }
            let env = self.store.env
            let scenes = await StudioGenerator.estimateScenes(p, p.scenes.map(\.id), env)
            var starts: [String: JobEstimate] = [:]
            let resolved = StudioGenerator.withChains(p)
            var there: [String: JobEstimate] = [:]  // auf dem Server kostet jedes Startbild mit demselben Modell gleich viel
            for s in resolved.scenes where s.lane == "video" && s.kind == "video" && [.start, .loop, .ends].contains(StudioFlow.wayOf(s)) {
                if let seat = StudioRemote.startSeat(p, s) {
                    if there[seat.model] == nil { there[seat.model] = await StudioRemote.startEstimate(p, seat) }
                    starts[s.id] = there[seat.model]
                } else if let body = try? StudioGenerator.startImageRequest(resolved, s, env) {
                    starts[s.id] = await Estimate.one(kind: "txt2img", params: .object(body))
                }
            }
            guard !Task.isCancelled, self.project?.id == p.id else { return }
            self.estimates = scenes
            self.startEstimates = starts
        }
    }

    /// Kontext der Ableitungen: Projekt mit aufgelösten Anschluss-Markern, Modelle, Startbild-Läufe, Fortschritt
    func flowCtx(_ p: StudioProject, _ models: [FlowModel], jobs: [JobRecord]) -> StudioFlow.Ctx {
        let progress: (StudioScene) -> Double? = { s in
            for id in s.jobs { if let j = jobs.first(where: { $0.id == id }), FlowJobs.isActive(j) { return j.progress } }
            return nil
        }
        return StudioFlow.Ctx(p: StudioGenerator.withChains(p), models: models, startRuns: startRuns, progress: progress)
    }

    /// Stand des Schnitts für „frisch exportiert?“: Clips, Spuren, Format
    nonisolated static func editSig(_ p: StudioProject) -> String {
        let clips = p.clips.map { c in "\(c.id),\(c.track),\(c.assetID),\(c.start),\(c.inPoint),\(c.outPoint),\(c.speed),\(c.gainDB),\(c.muted),\(c.transition?.kind ?? ""),\(c.transition?.duration ?? 0),\(c.scale ?? 1)" }
        let tracks = p.tracks.map { "\($0.id)\($0.isHidden)\($0.isMuted)" }
        let texts = p.texts.map { "\($0.json)" }
        let sound = "\(p.settings.ducking ?? false)\(p.settings.musicFirst ?? false)"
        return (clips + tracks + texts + [sound, "\(p.settings.width)x\(p.settings.height)@\(p.settings.fps)"]).joined(separator: ";")
    }

    /// Exportstand für Leiste und großen Knopf
    func exportInfo(_ preset: String) -> StudioFlow.ExportInfo {
        guard let p = project else { return StudioFlow.ExportInfo(status: "none", progress: 0, fresh: false, preset: preset) }
        let short = StudioFlow.presetShort(preset, p)
        guard let job = exportJob else { return StudioFlow.ExportInfo(status: "none", progress: 0, fresh: false, preset: short) }
        let status = ["queued", "running"].contains(job.status) ? "running" : job.status == "done" ? "done" : job.status == "error" ? "error" : "none"
        let file = job.assetIDs.first.flatMap { AssetSnapshot.shared.get($0)?.filename }
        let fresh: Bool
        if let sig = exportSig, sig.job == job.id {
            fresh = sig.sig == Self.editSig(p)
        } else {
            fresh = (job.finishedAt ?? 0) >= p.updatedAt
        }
        return StudioFlow.ExportInfo(status: status, progress: job.progress, file: file, fresh: fresh, preset: short)
    }

    /// Szene löschen (× auf der Karte, Rechtsklick „Entfernen“); ⌘Z holt sie zurück
    func deleteScene(_ id: String) async {
        await run("scene.delete", ["id": .string(id)])
        if kind == .scene, selected.contains(id) { clearSelection() }
    }

    /// Szenen einer Bahn in neuer Reihenfolge (Ziehen in der Kartenreihe): lückenlos ab dem Start der bisher ersten,
    /// Längen bleiben, andere Bahnen und Marker bleiben stehen; ein Schritt zum Rückgängigmachen. Ein Anschluss bleibt
    /// bestehen; grenzt er nicht mehr an seine Vorlage, zeigt die Karte „Anschluss getrennt“.
    func reorder(lane: String, ids: [String]) async {
        guard let p = project else { return }
        let moves = StudioFlow.reorderStarts(p, lane: lane, ids: ids)
        guard !moves.isEmpty else { return }
        await batch(moves.map { ("scene.update", ["id": .string($0.id), "start": .int($0.start)]) })
    }

    /// Eine Szene wählen und ein Feld in den Blick holen
    func focus(_ sceneID: String, field: String?) {
        if playing { togglePlay() }
        select(.scene, sceneID)
        if let field { focusRequest = FocusRequest(scene: sceneID, field: field, n: (focusRequest?.n ?? 0) + 1) }
    }

    /// „Zeigen“ aus der Auftragsleiste: das Projekt öffnen und die Szene des Auftrags wählen
    func reveal(project pid: String?, job: JobRecord) async {
        if let pid, pid != project?.id { await open(pid) }
        guard let p = project else { return }
        if let sid = job.params["studio_start_image"]?.stringValue, p.scenes.contains(where: { $0.id == sid }) {
            focus(sid, field: "way")
        } else if let s = p.scenes.first(where: { s in s.jobs.contains(job.id) || job.assetIDs.contains { s.takes.contains($0) } }) {
            focus(s.id, field: "takes")
        }
    }

    /// Der große Knopf (Bildschirm D): tut den nächsten Schritt oder holt die Szene, um die es geht, in die
    /// Eigenschaften. Nichts landet ohne Klick im Schnitt oder im Export.
    func doNext(_ next: StudioFlow.Next, preset: String) async {
        let scene = next.scenes.first
        switch next.kind {
        case .wizard: wizardRequest += 1
        case .start: startImages(next.scenes.map(\.id))
        case .generate: await generate(next.scenes.map(\.id))
        case .final: await generate(next.scenes.map(\.id), final: true)
        case .conform: await conform()
        case .export: await export(preset)
        case .done:
            if let id = exportJob?.assetIDs.first, let r = AssetSnapshot.shared.get(id) {
                NSWorkspace.shared.open(AssetStore.shared.fileURL(r.filename))
            }
        case .exporting, .idle: return
        default:
            if let scene { focus(scene.id, field: next.field) }
        }
    }

    /// „Übernehmen ↓“: erst der Plan; nichts zu entscheiden → sofort, sonst der Dialog (wie ConformDialog.tsx).
    /// Projekt prüfen (StudioRepair.check): Was hier nicht rechnet oder ins Leere zeigt, kommt als Blatt mit Vorschlägen;
    /// ohne Befund nur ein Hinweis. `imported`: Name nach einem Import (dann steht er in der Meldung).
    func checkProject(imported: String? = nil) {
        guard let p = project else { return }
        let issues = StudioRepair.check(p, StudioMediaProbe.environment).map(\.json)
        if let name = imported {
            notice = issues.isEmpty ? t("Importiert als „\(name)“, alles rechnet hier.", "Imported as \"\(name)\", everything computes here.")
                : t("Importiert als „\(name)“.", "Imported as \"\(name)\".")
        } else if issues.isEmpty {
            notice = t("Projekt geprüft: alles rechnet auf diesem Mac.", "Project checked: everything computes on this Mac.")
        }
        if !issues.isEmpty { repairIssues = issues }
    }

    /// Die gewählten Vorschläge anwenden (ein Schritt, ⌘Z)
    func repair(_ ids: [String]) async {
        let r = await run("project.repair", ["ids": .array(ids.map { .string($0) })])
        if let r {
            let fixed = r["fixed"]?.intValue ?? 0
            let left = r["left"]?.arrayValue?.count ?? 0
            if left == 0 { notice = t("\(fixed) Stelle(n) repariert.", "\(fixed) issue(s) repaired.") } else {
                problem = t("\(fixed) Stelle(n) repariert, \(left) offen.", "\(fixed) issue(s) repaired, \(left) left.")
            }
        }
    }

    func conform() async {
        await commitEdits()
        guard let id = project?.id else { return }
        do {
            let p = try await StudioGenerator.shared.refresh(store, id)
            await StudioMediaProbe.prefetch(StudioMediaProbe.referencedAssets([:], p))
            let plan = StudioCommands.conformPlan(p, store.env)
            let items = plan["items"]?.arrayValue ?? []
            let attention = items.contains { i in
                let action = i["action"]?.stringValue
                return action == "replace" || action == "error"
                    || !(i["overlaps"]?.arrayValue ?? []).isEmpty || i["in_edit"]?.boolValue == true
            }
            if attention {
                conformSummary = plan.objectValue ?? [:]
                conformItems = items
            } else {
                await conform(scenes: nil, overwrite: [])
            }
        } catch {
            problem = error.localizedDescription
        }
    }

    /// Nur diese Szenen in den Schnitt (Eigenschaften „In den Schnitt“, seit Mac 1.0): wie „Übernehmen“, der Dialog fragt
    /// nur nach, wenn bei ihnen Vorhandenes betroffen ist
    func conform(only ids: [String]) async {
        await commitEdits()
        guard let id = project?.id else { return }
        do {
            let p = try await StudioGenerator.shared.refresh(store, id)
            await StudioMediaProbe.prefetch(StudioMediaProbe.referencedAssets([:], p))
            let plan = StudioCommands.conformPlan(p, store.env)
            let items = (plan["items"]?.arrayValue ?? []).filter { ids.contains($0["scene_id"]?.stringValue ?? "") }
            let attention = items.contains { i in
                let action = i["action"]?.stringValue
                return action == "replace" || action == "error"
                    || !(i["overlaps"]?.arrayValue ?? []).isEmpty || i["in_edit"]?.boolValue == true
            }
            if attention {
                conformSummary = plan.objectValue ?? [:]
                conformItems = items
            } else {
                await conform(scenes: ids, overwrite: [])
            }
        } catch {
            problem = error.localizedDescription
        }
    }

    func conform(scenes: [String]?, overwrite: [String]) async {
        var params: StudioParams = ["overwrite": .array(overwrite.map(JSONValue.string))]
        if let scenes { params["scenes"] = .array(scenes.map(JSONValue.string)) }
        if let r = await run("edit.conform", params) {
            let skipped = r["skipped"]?.arrayValue?.count ?? 0
            notice = t("Übernommen: \(r["created"]?.intValue ?? 0) neu, \(r["updated"]?.intValue ?? 0) ersetzt, \(r["transitions"]?.intValue ?? 0) Übergänge.",
                       "Conformed: \(r["created"]?.intValue ?? 0) new, \(r["updated"]?.intValue ?? 0) replaced, \(r["transitions"]?.intValue ?? 0) transition(s).")
                + (skipped > 0 ? t(" \(skipped) ausgelassen.", " \(skipped) skipped.") : "")
        }
    }

    func export(_ preset: String) async {
        await commitEdits()
        guard let p = project, !p.clips.isEmpty else {
            notice = t("Der Schnitt ist leer: erst Szenen übernehmen oder Clips anlegen.", "The edit is empty: conform scenes or add clips first.")
            return
        }
        let job = await JobQueue.shared.submitStudioExport(StudioExportRequest(projectID: p.id, preset: preset))
        exportJob = job
        exportSig = (job.id, Self.editSig(p))
        await AppState.shared.refresh()
    }

    /// Exportstand in der Leiste, auch für Exporte, die Claude per REST/MCP gestartet hat.
    private func watchExports() {
        exportPoll?.cancel()
        exportPoll = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 1_000_000_000)
                guard let self, let pid = self.project?.id else { continue }
                let jobs = await JobQueue.shared.list(limit: 60)
                let mine = jobs.filter { $0.kind == "studio_export" && $0.params["project_id"]?.stringValue == pid }
                    .max { $0.createdAt < $1.createdAt }
                if let mine, mine.id != self.exportJob?.id || mine.status != self.exportJob?.status
                    || mine.stage != self.exportJob?.stage || abs(mine.progress - (self.exportJob?.progress ?? -1)) > 0.004 {
                    self.exportJob = mine
                } else if mine == nil, self.exportJob != nil {
                    self.exportJob = nil  // dieses Projekt hat (noch) keinen Export
                }
            }
        }
    }

    /// Erzeugen abbrechen (zweiter Klick in der Leiste): alle laufenden und wartenden Aufträge dieses Projekts.
    func cancelGenerate() async {
        guard let id = project?.id else { return }
        do {
            let r = try await StudioGenerator.shared.cancel(store, id)
            let n = r["cancelled"]?.arrayValue?.count ?? 0
            // Den Stand nicht leeren: Ein laufendes Video endet erst nach dem aktuellen Schritt und bleibt bis dahin
            // mit „bricht ab“ in der Leiste (die Abfrage jede Sekunde trägt es nach)
            project = try await store.load(id)
            notice = t("Erzeugen abgebrochen (\(n) Auftrag/Aufträge). Fertige Takes bleiben.",
                       "Generation cancelled (\(n) job(s)). Finished takes stay.")
        } catch {
            problem = error.localizedDescription
        }
    }

    /// Solange Szenen erzeugt werden: jede Sekunde den Stand der Aufträge lesen, alle 2 s fertige als Takes eintragen.
    func watchJobs() {
        guard poll == nil, busyScenes > 0 || startsOpen || cardsOpen else { return }
        runTotal = max(runTotal, busyScenes)
        poll = Task { [weak self] in
            var tick = 0
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 1_000_000_000)
                tick += 1
                guard let self, let id = self.project?.id else { break }
                var progress: [String: (progress: Double, stage: String)] = [:]
                var ended = false  // ein Auftrag ist fertig, abgebrochen oder vergessen: gleich eintragen, nicht erst in 2 s
                let scenes = (self.project?.scenes ?? []).flatMap { $0.jobs + (StudioStartRun.isOpen($0) ? [StudioStartRun.of($0)?.job ?? ""] : []) + [StudioReframe.run($0) ?? ""] }
                for jobID in scenes + (self.project?.characters ?? []).flatMap({ $0.cardJobs.map(\.job) }) where !jobID.isEmpty {
                    guard let job = await JobQueue.shared.job(jobID) else { ended = true; continue }
                    if job.status == "running" {
                        progress[jobID] = (job.progress, job.stage)
                    } else if job.status != "queued" {
                        ended = true
                    }
                }
                self.jobProgress = progress
                self.runTotal = max(self.runTotal, self.busyScenes)
                guard ended || tick % 2 == 0 else { continue }
                let p = try? await StudioGenerator.shared.refresh(self.store, id)
                if let p, !p.scenes.contains(where: { !$0.jobs.isEmpty || $0.waitingFor != nil || StudioStartRun.isOpen($0) || StudioReframe.isOpen($0) }),
                   !p.characters.contains(where: { !$0.cardJobs.isEmpty }), !StudioReframe.isCutting(p.id) { break }
            }
            self?.jobProgress = [:]
            self?.runTotal = 0
            self?.poll = nil
        }
    }

    // MARK: Auswahl

    func isSelected(_ kind: Kind, _ id: String) -> Bool { self.kind == kind && selected.contains(id) }

    /// Klick wählt; mit Umschalt/Cmd hinzu oder weg; Klick auf ein Mitglied einer Gruppe behält die Gruppe.
    func select(_ kind: Kind, _ id: String, additive: Bool = false) {
        if kind != .media { source = nil }  // wie unter Windows: die Quelle nur, solange Material gewählt ist
        if additive, self.kind == kind {
            if selected.contains(id) { selected.remove(id) } else { selected.insert(id) }
            if selected.isEmpty { self.kind = nil }
            return
        }
        if self.kind == kind, selected.contains(id), selected.count > 1 { return }
        self.kind = kind
        selected = [id]
    }

    func select(_ kind: Kind, _ ids: Set<String>) {
        if kind != .media { source = nil }
        self.kind = ids.isEmpty ? nil : kind
        selected = ids
    }

    func clearSelection() {
        kind = nil
        selected = []
        source = nil
    }

    /// Für das Selbstfoto: per ID auswählen (cl_ Clip, sc_ Szene, mk_ Marker, tx_ Text, ast_ Material als Quelle).
    func snapshotSelect(_ id: String) {
        if id.hasPrefix("ast_"), let r = AssetSnapshot.shared.get(id) {
            showSource(r)
        } else if let kind: Kind = id.hasPrefix("cl_") ? .clip : id.hasPrefix("sc_") ? .scene : id.hasPrefix("mk_") ? .marker
                    : id.hasPrefix("tx_") ? .text : nil {
            select(kind, id)
        }
    }

    /// Ausgewähltes, das es nicht mehr gibt, fällt aus der Auswahl.
    private func prune() {
        guard let p = project, let kind else { return }
        let alive: Set<String>
        switch kind {
        case .scene: alive = Set(p.scenes.map(\.id))
        case .clip: alive = Set(p.clips.map(\.id))
        case .marker: alive = Set(p.markers.map(\.id))
        case .transition: alive = Set(p.clips.filter { $0.transition != nil }.map(\.id))
        case .text: alive = Set(p.texts.map(\.id))
        case .media: return
        }
        selected.formIntersection(alive)
        if selected.isEmpty { self.kind = nil }
    }

    var scene: StudioScene? { kind == .scene && selected.count == 1 ? project?.scenes.first { $0.id == selected.first } : nil }
    var clip: StudioClip? { kind == .clip && selected.count == 1 ? project?.clips.first { $0.id == selected.first } : nil }
    var marker: StudioMarker? { kind == .marker && selected.count == 1 ? project?.markers.first { $0.id == selected.first } : nil }
    var text: StudioText? { kind == .text && selected.count == 1 ? project?.texts.first { $0.id == selected.first } : nil }
    var transitionClip: StudioClip? { kind == .transition ? project?.clips.first { $0.id == selected.first } : nil }
    var mediaID: String? { kind == .media ? selected.first : nil }

    /// Alle Objekte einer Art, die ein Befehl über das Menü treffen soll: die Gruppe, wenn `id` dazugehört; bei einem
    /// verknüpften Clip ohne Auswahl die ganze Einheit (seit 1.4.0).
    func targets(_ kind: Kind, _ id: String) -> [String] {
        if isSelected(kind, id) { return Array(selected) }
        return kind == .clip ? linkedIDs(id) : [id]
    }

    // MARK: Textblöcke (seit 1.11.0)

    /// Abspielkopf in den Block setzen, wenn er außerhalb steht: Der Monitor zeigt den Text erst dann (zum Platzieren)
    func showText(_ x: StudioText) {
        guard playhead < x.start || playhead >= x.end else { return }
        seek(roundFrame(x.start + min(x.duration / 2, Studio.ticks(x.animIn.seconds))))
    }

    /// Block wählen, zeigen und sein Textfeld öffnen
    func editText(_ id: String) {
        if playing { togglePlay() }
        select(.text, [id])
        if let x = text { showText(x) }
        textFocus = id
    }

    /// Neuer Textblock (ohne Spur auf der ersten freien, sonst entsteht eine), danach gleich tippen
    func addText(track: String? = nil, at: Int? = nil, x: Double? = nil, y: Double? = nil) async {
        var params: StudioParams = ["start": .int(at ?? roundFrame(playhead))]
        if let track { params["track"] = .string(track) }
        if let x { params["x"] = .double(x) }
        if let y { params["y"] = .double(y) }
        if let id = await run("text.add", params)?["id"]?.stringValue { editText(id) }
    }

    /// Untertitel aus den gesprochenen Sätzen der Sprecher-Szenen auf eine Textspur legen (text.subtitles)
    func subtitles() async {
        guard let r = await run("text.subtitles", [:]) else { return }
        let n = r["count"]?.intValue ?? r["ids"]?.arrayValue?.count ?? 0
        notice = n > 0 ? t("\(n) Untertitel auf der Textspur.", "\(n) subtitle(s) on the text track.")
            : t("Im Schnitt wird nichts gesprochen: Es gibt keine Untertitel.", "Nothing is spoken in the edit: there are no subtitles.")
    }

    // MARK: Verknüpfen und Ton trennen (seit 1.4.0, wie panels/Studio.tsx unter Windows; Nutzer 3.12.2026: „audio Spur
    // aus dem generiertem video im edit trennen und bearbeiten können … dann bietet es mir an die zu kombinieren“)

    /// Clip samt verknüpften Partnern, der Clip zuerst.
    func linkedIDs(_ id: String) -> [String] {
        guard let p = project, let link = p.clips.first(where: { $0.id == id })?.link else { return [id] }
        return [id] + p.clips.filter { $0.link == link && $0.id != id }.map(\.id)
    }

    /// Klick auf einen Clip: die ganze verknüpfte Einheit, mit ⌥ nur der eine; ⇧/⌘ nimmt die Einheit hinzu oder weg.
    func selectClip(_ id: String, additive: Bool, single: Bool) {
        let unit = single ? [id] : linkedIDs(id)
        if additive, kind == .clip {
            if selected.contains(id) { unit.forEach { selected.remove($0) } } else { unit.forEach { selected.insert($0) } }
            if selected.isEmpty { kind = nil }
            return
        }
        if !single, kind == .clip, selected.contains(id), selected.count > unit.count { return }  // Gruppe bleibt
        select(.clip, Set(unit))
    }

    /// Ton trennen geht bei Videoclips mit Ton auf einer Videospur, die nicht stumm sind.
    func detachable(_ c: StudioClip) -> Bool {
        guard let p = project, c.track.hasPrefix("V"), let m = p.media[c.assetID] else { return false }
        return m.kind == "video" && m.audio == true && !c.muted
    }

    func detachAudio(_ ids: [String]) async {
        guard let p = project else { return }
        let ok = ids.filter { id in p.clips.first { $0.id == id }.map(detachable) ?? false }
        if !ok.isEmpty { await run("clip.detach_audio", ["ids": .array(ok.map(JSONValue.string))]) }
    }

    /// Aufheben, wenn alle in einer Gruppe sind oder ein verknüpfter Clip allein steht; möglich ab zwei Clips.
    func linkState(_ ids: [String]) -> (unlink: Bool, possible: Bool) {
        guard let p = project else { return (false, false) }
        let clips = p.clips.filter { ids.contains($0.id) }
        let links = Set(clips.map { $0.link ?? "" })
        let unlink = clips.contains { $0.link != nil } && (ids.count == 1 || (links.count == 1 && !links.contains("")))
        return (unlink, unlink || ids.count > 1)
    }

    func toggleLink(_ ids: [String]) async {
        let s = linkState(ids)
        if s.possible { await run("clip.link", ["ids": .array(ids.map(JSONValue.string)), "unlink": .bool(s.unlink)]) }
    }

    // MARK: Abspielkopf am Rand (seit 1.4.0, wie dragPlayhead in Timelines.tsx; Nutzer 3.12.2026: „es sollte an der
    // kante stehen bleiben und nach links scrollen“)

    /// Ziehen im Lineal an der Stelle `x` (Inhaltskoordinaten): in der Sicht wie bisher gerastet; außerhalb bleibt der
    /// Abspielkopf an der Kante, und die Zeitleiste rollt Bild für Bild mit, je weiter draußen, desto schneller.
    func rulerDrag(x: CGFloat) {
        let v = timelineVisible
        let left = v.minX, right = v.maxX - 1
        let over = v.width <= 0 ? 0 : x < left ? x - left : x > right ? x - right : 0
        guard over != 0 else {
            stopEdge()
            seek(snapped(ticks(atX: Double(x)), playhead: false))
            return
        }
        seek(edgeTicks(over < 0 ? left : right, side: over))
        edgeOver = over
        guard edgeTask == nil else { return }
        edgeTask = Task { [weak self] in
            while !Task.isCancelled, let self, self.edgeOver != 0 {
                let step = (self.edgeOver < 0 ? -1 : 1) * max(4, min(48, abs(self.edgeOver) / 3))
                let x0 = max(0, self.timelineVisible.minX + step)
                self.timelineScroll.scrollTo(x: x0)
                self.timelineVisible.origin.x = x0  // bis die Rückmeldung der Zeitleiste kommt
                self.seek(self.edgeTicks(self.edgeOver < 0 ? x0 : x0 + self.timelineVisible.width - 1, side: self.edgeOver))
                try? await Task.sleep(nanoseconds: 16_000_000)
            }
        }
    }

    func stopEdge() {
        edgeOver = 0
        edgeTask?.cancel()
        edgeTask = nil
    }

    /// Bildgenau, aber in der Sicht: links aufrunden, rechts abrunden (gerundet aufs nächste Bild rutschte er bei starkem
    /// Zoom bis zu einem halben Bild hinaus).
    private func edgeTicks(_ x: CGFloat, side: CGFloat) -> Int {
        guard let p = project else { return 0 }
        let f = Double(p.frameTicks)
        let at = Double(ticks(atX: Double(x))) / f
        return max(0, Int((side < 0 ? at.rounded(.up) : at.rounded(.down)) * f))
    }

    // MARK: Vorschau: Sprünge und Vollbild (seit 1.4.0)

    /// Zum vorigen oder nächsten Schnitt (Clipanfang oder -ende auf irgendeiner Spur, dazu Anfang und Ende).
    func jumpCut(_ direction: Int) {
        guard let p = project else { return }
        var points: Set<Int> = [0, p.editDuration]
        for c in p.clips {
            points.insert(c.start)
            points.insert(c.end)
        }
        let sorted = points.sorted()
        if let next = direction < 0 ? sorted.last(where: { $0 < playhead }) : sorted.first(where: { $0 > playhead }) {
            seek(next)
        }
    }

    /// Clip, der am Abspielkopf im Bild ist: der gewählte, sonst der oberste sichtbare (wie das Werkzeug Skalieren).
    var clipInPicture: StudioClip? {
        guard let p = project else { return nil }
        let visible = p.clips.filter { c in
            c.track.hasPrefix("V") && c.start <= playhead && playhead < c.end && !(p.tracks.first { $0.id == c.track }?.isHidden ?? false)
        }
        if let c = clip, visible.contains(where: { $0.id == c.id }) { return c }
        return visible.max { StudioTrack.number($0.track) < StudioTrack.number($1.track) }
    }

    /// Vorschau im Vollbild: ein eigenes Fenster mit dem Monitor geht ins Vollbild; F, Esc oder das Verlassen des
    /// Vollbilds schließen es wieder.
    func toggleMonitorFull() {
        if let w = monitorWindow {
            if w.styleMask.contains(.fullScreen) { w.toggleFullScreen(nil) } else { w.close() }
            return
        }
        let host = NSHostingController(rootView: StudioMonitor(model: self, fullscreen: true).background(Color.black))
        // Die SwiftUI-Ansicht begrenzt das Fenster nicht: Mit einer Höchstgröße aus der Ansicht verweigert AppKit das
        // Vollbild (Nutzer 10.12.2026: „bei mac os geht vollbild von vorschau nicht“)
        host.sizingOptions = []
        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1280, height: 760),
                         styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        w.contentViewController = host
        w.title = t("Vorschau", "Preview")
        w.setContentSize(NSSize(width: 1280, height: 760))
        w.collectionBehavior = [.fullScreenPrimary, .managed]
        w.isReleasedWhenClosed = false
        w.backgroundColor = .black
        NotificationCenter.default.addObserver(forName: NSWindow.didExitFullScreenNotification, object: w, queue: .main) { _ in
            MainActor.assumeIsolated { w.close() }
        }
        NotificationCenter.default.addObserver(forName: NSWindow.willCloseNotification, object: w, queue: .main) { [weak self] _ in
            MainActor.assumeIsolated {
                self?.monitorWindow = nil
                self?.monitorFull = false
            }
        }
        monitorWindow = w
        monitorFull = true
        w.center()
        w.makeKeyAndOrderFront(nil)
        // Erst im nächsten Durchlauf ins Vollbild: direkt nach makeKeyAndOrderFront ist das Fenster noch nicht auf dem
        // Bildschirm, und toggleFullScreen blieb ohne Wirkung
        DispatchQueue.main.async {
            MainActor.assumeIsolated {
                if w.isVisible && !w.styleMask.contains(.fullScreen) { w.toggleFullScreen(nil) }
            }
        }
    }

    // MARK: Zwischenablage (eine Art)

    var pasteCount: Int { clipboard?.items.count ?? 0 }

    func copy(cut: Bool = false) async {
        guard let p = project, let kind, !selected.isEmpty else { return }
        let encoder = JSONEncoder()
        func json<T: Encodable>(_ v: T) -> JSONValue { (try? encoder.encode(v)).flatMap { JSON.parse($0) } ?? .null }
        switch kind {
        case .clip:
            clipboard = (.clip, p.clips.filter { selected.contains($0.id) }.map(json), cut)
            // unlinked wie beim Löschen (seit 1.8.2): Die Auswahl enthält verknüpfte Clips schon; mit ⌥ gewählt nur den einen
            if cut { await run("clip.delete", ["ids": .array(selected.map(JSONValue.string)), "unlinked": .bool(true)]) }
        case .scene:
            clipboard = (.scene, p.scenes.filter { selected.contains($0.id) }.map(json), cut)
            if cut { await batch(selected.map { ("scene.delete", ["id": .string($0)]) }) }
        case .marker:
            clipboard = (.marker, p.markers.filter { selected.contains($0.id) }.map(json), cut)
            if cut { await batch(selected.map { ("marker.delete", ["id": .string($0)]) }) }
        case .text:
            clipboard = (.text, p.texts.filter { selected.contains($0.id) }.map(json), cut)
            if cut { await run("text.delete", ["ids": .array(selected.map(JSONValue.string))]) }
        default:
            return
        }
        if cut { clearSelection() }
    }

    /// Einfügen am Abspielkopf (oder `at`): Clips auf ihre Spuren, mit allem; Szenen mit allen Feldern; Marker.
    func paste(at: Int? = nil, track: String? = nil) async {
        guard let p = project, let board = clipboard, !board.items.isEmpty else { return }
        let at = at ?? playhead
        let decoder = JSONDecoder()
        func decode<T: Decodable>(_ v: JSONValue, _ type: T.Type) -> T? { try? decoder.decode(type, from: JSON.data(v.any)) }
        switch board.kind {
        case .clip:
            let clips = board.items.compactMap { decode($0, StudioClip.self) }
            guard let first = clips.map(\.start).min() else { return }
            let commands: [(String, StudioParams)] = clips.map { c in
                let kind = c.track.hasPrefix("V") ? "video" : "audio"
                var params: StudioParams = [
                    "track": .string(p.trackOrHighest(c.track, kind: kind)), "asset_id": .string(c.assetID),
                    "start": .int(at + c.start - first), "in": .int(c.inPoint), "out": .int(c.outPoint),
                    "speed": .double(c.speed), "gain_db": .double(c.gainDB), "muted": .bool(c.muted)]
                if let tr = c.transition { params["transition"] = .object(["kind": .string(tr.kind), "duration": .int(tr.duration)]) }
                if kind == "video" {
                    if let s = c.scale { params["scale"] = .double(s) }
                    if let a = c.anchor { params["anchor"] = .array(a.map(JSONValue.double)) }
                    if let k = c.scaleKeys { params["scale_keys"] = .array(k.map { .object(["at": .int($0.at), "value": .double($0.value)]) }) }
                }
                if board.cut, let scene = c.sceneID { params["scene_id"] = .string(scene) }
                return ("clip.add", params)
            }
            if let results = await batch(commands) {
                let ids = Set(results.compactMap { $0["id"]?.stringValue })
                select(.clip, ids)
                if let end = project?.clips.filter({ ids.contains($0.id) }).map(\.end).max() { seek(end) }
            }
        case .scene:
            let scenes = board.items.compactMap { decode($0, StudioScene.self) }
            guard let first = scenes.map(\.start).min() else { return }
            let commands: [(String, StudioParams)] = scenes.map { s in
                var params: StudioParams = [
                    "lane": .string(s.lane), "start": .int(at + s.start - first), "duration": .int(s.duration),
                    "title": .string(s.title), "prompt": .string(s.prompt), "kind": .string(s.kind),
                    "lyrics": .string(s.lyrics), "params": .object(s.params), "takes": .array(s.takes.map(JSONValue.string))]
                // auch ohne Modell (aktives): sonst bekäme die Kopie die Vorwahl für neue Szenen (wie unter Windows)
                params["model_id"] = s.modelID.map(JSONValue.string) ?? .null
                if let take = s.take { params["take"] = .string(take) }
                return ("scene.add", params)
            }
            if let results = await batch(commands) { select(.scene, Set(results.compactMap { $0["id"]?.stringValue })) }
        case .marker:
            let markers = board.items.compactMap { decode($0, StudioMarker.self) }
            guard let first = markers.map(\.at).min() else { return }
            let commands: [(String, StudioParams)] = markers.map { m in
                ("marker.add", ["at": .int(at + m.at - first), "kind": .string(m.kind), "name": .string(m.name),
                                "comment": .string(m.comment), "color": .string(m.color), "duration": .int(m.duration),
                                "params": .object(m.params)])
            }
            if let results = await batch(commands) { select(.marker, Set(results.compactMap { $0["id"]?.stringValue })) }
        case .text:
            let texts = board.items.compactMap { decode($0, StudioText.self) }
            guard let first = texts.map(\.start).min() else { return }
            // ohne Spurangabe sucht der Befehl die erste freie Textspur (sonst legt er eine an)
            let onto = texts.count == 1 && p.tracks.first { $0.id == track }?.kind == "text" ? track : nil
            let commands: [(String, StudioParams)] = texts.map { x in
                var params = x.json
                for own in ["id", "track", "auto", "auto_text"] { params[own] = nil }
                params["start"] = .int(at + x.start - first)
                if let onto { params["track"] = .string(onto) }
                return ("text.add", params)
            }
            if let results = await batch(commands) { select(.text, Set(results.compactMap { $0["id"]?.stringValue })) }
        default:
            return
        }
    }

    // MARK: Schnitt-Aktionen (Menüs und Tastatur)

    /// Löschen der Auswahl; `ripple` schließt bei Clips die Lücken.
    func deleteSelection(ripple: Bool = false) async {
        guard let kind, !selected.isEmpty else { return }
        let ids = Array(selected)
        switch kind {
        // die Auswahl enthält verknüpfte Clips schon; mit ⌥ gewählt bewusst nur den einen
        case .clip: await run("clip.delete", ["ids": .array(ids.map(JSONValue.string)), "ripple": .bool(ripple), "unlinked": .bool(true)])
        case .scene: await batch(ids.map { ("scene.delete", ["id": .string($0)]) })
        case .marker: await batch(ids.map { ("marker.delete", ["id": .string($0)]) })
        case .transition: await batch(ids.map { ("clip.update", ["id": .string($0), "transition": .null]) })
        case .text: await run("text.delete", ["ids": .array(ids.map(JSONValue.string))])
        case .media: return
        }
        clearSelection()
    }

    /// ⌘K: am Abspielkopf schneiden, nur auf den Spuren der gewählten Clips, sonst auf allen.
    func razorAtPlayhead() async {
        guard let p = project else { return }
        let tracks = kind == .clip ? Set(p.clips.filter { selected.contains($0.id) }.map(\.track)) : []
        if tracks.isEmpty {
            await run("clip.razor", ["at": .int(playhead)])
        } else {
            await batch(tracks.sorted().map { ("clip.razor", ["at": .int(playhead), "track": .string($0)]) })
        }
    }

    /// ⌘D: 0,5 s Überblendung auf die gewählten Clips, sonst auf den Schnitt ±0,5 s um den Abspielkopf.
    func dissolve() async {
        guard let p = project else { return }
        let transition: JSONValue = .object(["kind": .string("dissolve"), "duration_s": .double(0.5)])
        if kind == .clip, !selected.isEmpty {
            await batch(selected.map { ("clip.update", ["id": .string($0), "transition": transition]) })
            return
        }
        let half = Studio.ticks(0.5)
        if let c = p.clips.filter({ $0.track.hasPrefix("V") && $0.start > 0 && abs($0.start - playhead) <= half })
            .min(by: { StudioTrack.number($0.track) < StudioTrack.number($1.track) }) {
            await run("clip.update", ["id": .string(c.id), "transition": transition])
        } else {
            notice = t("Kein Schnitt in der Nähe des Abspielkopfs.", "No cut near the playhead.")
        }
    }

    /// Rückwärts oder gespiegelt (seit 1.11.0): rechnet einmal eine Datei, bei langen Clips einige Sekunden
    func flip(_ c: StudioClip, reverse: Bool? = nil, mirror: Bool? = nil) async {
        notice = reverse != nil ? t("Rechnet den Clip rückwärts …", "Reversing the clip …") : t("Spiegelt den Clip …", "Mirroring the clip …")
        var params: StudioParams = ["id": .string(c.id)]
        if let reverse { params["reverse"] = .bool(reverse) }
        if let mirror { params["mirror"] = .bool(mirror) }
        await run("clip.update", params)
    }

    /// „Standbild hier ins Material“ (seit 1.1.0, wie unter Windows; Rollenwechsel von Hand: das Bild am Schnittpunkt
    /// als Vorlage für „Überarbeiten“): das Bild des Clips an der Stelle `at` als Bild ins Material des Projekts.
    func stillHere(_ clipID: String, at: Int) async {
        guard let p = project, let clip = p.clips.first(where: { $0.id == clipID }),
              let asset = AssetSnapshot.shared.get(clip.assetID) else { return }
        let seconds = (Double(clip.inPoint) + Double(max(0, at - clip.start)) * clip.speed) / Double(Studio.ticksPerSecond)
        do {
            let image = try await FaceFix.frame(AssetStore.shared.fileURL(asset.filename), seconds: seconds)
            let name = asset.prompt.isEmpty ? asset.filename : Studio.brief(asset.prompt)
            let still = try await AssetStore.shared.addStudioImage(
                png: try ImageFiles.pngData(image),
                label: t("Bild bei \(FlowFormat.num(seconds, 2)) s von \(name)",
                         "Frame at \(String(format: "%.2f", seconds)) s of \(name)"),
                meta: ["studio_still_of": .string(clip.assetID), "media_s": .double((seconds * 10000).rounded() / 10000),
                       "studio_project": .string(p.id)])
            await AppState.shared.refresh()
            notice = t("Im Material: \(still.prompt)", "In the media: \(still.prompt)")
        } catch {
            problem = (error as? LocalizedError)?.errorDescription ?? String(describing: error)
        }
    }

    /// „Gesicht nachrechnen“ am gewählten Take einer Szene (seit 1.1.0): über die Studio-Route, damit der Auftrag an
    /// der Szene hängt und sein Ergebnis beim Abgleich ein neuer Take wird.
    func faceFix(_ sceneID: String, reference: String? = nil, sound: Bool = false, region: String = "auto", left: Int? = nil) async {
        await tool(t("Gesicht wird nachgerechnet; der neue Take erscheint an der Szene.", "Recomputing the face; the new take appears at the scene.")) { [store] id in
            _ = try await StudioVideoTools.faceFix(store, id, sceneID: sceneID, reference: reference, sound: sound, region: region, left: left)
        }
    }

    /// „Im Video tauschen“ am gewählten Take
    func videoEdit(_ sceneID: String, _ e: VideoTools.Edit) async {
        await tool(t("Der Clip wird geändert; der neue Take erscheint an der Szene.", "Changing the clip; the new take appears at the scene.")) { [store] id in
            _ = try await StudioVideoTools.videoEdit(store, id, sceneID: sceneID, e)
        }
    }

    /// „Druck wiederherstellen“ am gewählten Take, mit den Angaben der Szene
    func textRestore(_ sceneID: String) async {
        await tool(t("Der Druck wird wiederhergestellt; der neue Take erscheint an der Szene.", "Restoring the print; the new take appears at the scene.")) { [store] id in
            _ = try await StudioVideoTools.textRestore(store, id, sceneID: sceneID)
        }
    }

    private func tool(_ done: String, _ run: (String) async throws -> Void) async {
        guard let id = project?.id else { return }
        do {
            try await run(id)
            project = try await StudioGenerator.shared.refresh(store, id)
            notice = done
        } catch {
            problem = (error as? LocalizedError)?.errorDescription ?? String(describing: error)
        }
    }

    func addMarker(_ kind: String, at: Int? = nil) async {
        if let r = await run("marker.add", ["at": .int(at ?? playhead), "kind": .string(kind)]), let id = r["id"]?.stringValue {
            select(.marker, id)
        }
    }

    /// Tempo setzen; stößt der längere Clip an spätere derselben Spur, erst fragen (wie Studio.tsx).
    func setSpeed(_ ids: [String], _ speed: Double, overlap: String? = nil) async {
        guard let id = ids.first, let p = project, let c = p.clips.first(where: { $0.id == id }) else { return }
        var params: StudioParams = ["id": .string(id), "speed": .double(speed)]
        if let overlap {
            params["overlap"] = .string(overlap)
        } else {
            var longer = c
            longer.speed = speed
            let hit = p.clips.filter { $0.id != c.id && $0.track == c.track && $0.start >= c.start && $0.start < longer.end }
            if longer.end > c.end, !hit.isEmpty {
                let names = hit.prefix(3).map { StudioCommands.clipLabel(p, $0, StudioMediaProbe.environment) }
                let pct = Int((speed * 100).rounded())
                let s = formatSeconds(longer.end - c.end, digits: 2)
                collision = (t("Mit \(pct) % wird der Clip \(s) s länger und stößt an \(names.map { "„\($0)“" }.joined(separator: ", ")).",
                               "At \(pct) % the clip becomes \(s) s longer and runs into \(names.map { "\"\($0)\"" }.joined(separator: ", "))."),
                             { [weak self] choice in Task { await self?.setSpeed(ids, speed, overlap: choice) } })
                return
            }
        }
        await run("clip.update", params)
    }

    // MARK: Quellansicht

    func showSource(_ record: AssetRecord) {
        if playing { togglePlay() }
        source = record
        kind = .media
        selected = [record.id]
    }

    /// Quelle abspielen oder anhalten; am Ende beginnt sie von vorn. Bilder haben nichts abzuspielen: false.
    func toggleSource() -> Bool {
        guard let player = sourcePlayer, let item = player.currentItem else { return false }
        if player.timeControlStatus != .paused {
            player.pause()
            return true
        }
        let left = item.duration.seconds - player.currentTime().seconds
        sourceTarget = nil
        if left.isFinite, left < 0.05 { player.seek(to: .zero, toleranceBefore: .zero, toleranceAfter: .zero) }
        player.play()
        return true
    }

    /// Quelle ein Bild oder eine Sekunde vor oder zurück (Pfeiltasten). Ziel ist die Mitte des Bildes: Genau auf der Grenze
    /// zeigt der Abspieler mal das eine, mal das andere.
    func stepSource(_ direction: Int, second: Bool) -> Bool {
        guard let player = sourcePlayer, let item = player.currentItem, let r = source, let p = project else { return false }
        let duration = item.duration.seconds
        guard duration.isFinite, duration > 0 else { return true }  // noch nicht geladen: nichts verschieben, auch nicht den Schnitt
        player.pause()
        let own = p.media[r.id]?.fps ?? StudioMediaCache.shared.get(r.id)?.fps ?? r.meta["fps"]?.doubleValue ?? 0
        let fps = own > 0 ? own : Double(p.settings.fps[0]) / Double(max(1, p.settings.fps[1]))
        let now = sourceTarget ?? player.currentTime().seconds
        let frame = (now * fps + 0.01).rounded(.down) + Double(direction) * (second ? fps.rounded() : 1)
        let to = min(max(0, (frame + 0.5) / fps), max(0, duration - 0.5 / fps))
        sourceTarget = to
        player.seek(to: CMTime(seconds: to, preferredTimescale: 600_000), toleranceBefore: .zero, toleranceAfter: .zero) { [weak self] done in
            guard done else { return }
            Task { @MainActor in if self?.sourceTarget == to { self?.sourceTarget = nil } }
        }
        return true
    }

    func leaveSource() {
        source = nil
        if kind == .media { clearSelection() }
    }

    // MARK: Abspielen

    func seek(_ ticks: Int) {
        if playing { togglePlay() }
        playhead = max(0, ticks)
        showFrame()
    }

    func showFrame() {
        guard let p = project, !playing else { return }
        preview.show(p, at: Studio.seconds(playhead))
    }

    func togglePlay() {
        guard let p = project else { return }
        if playing {
            preview.stop()
            playing = false
            return
        }
        if source != nil { leaveSource() }  // abgespielt wird der Schnitt, nicht die Quelle
        playing = true
        preview.play(p, from: Studio.seconds(playhead)) { [weak self] seconds, ended in
            guard let self else { return }
            self.playhead = Studio.ticks(seconds)
            if ended { self.playing = false }
        }
    }

    // MARK: Zeit und Rasten

    func ticks(atX x: Double) -> Int { max(0, Studio.ticks(x / pxPerSecond)) }
    func x(_ ticks: Int) -> Double { Studio.seconds(ticks) * pxPerSecond }
    func roundFrame(_ ticks: Int) -> Int {
        guard let f = project?.frameTicks else { return max(0, ticks) }
        return max(0, Int((Double(ticks) / Double(f)).rounded()) * f)
    }

    /// Rastpunkte: 0, Abspielkopf, Anfang und Ende aller Szenen und Clips, Marker; `excluding` sind die gezogenen.
    func snapPoints(excluding: Set<String>, playhead withPlayhead: Bool = true) -> [Int] {
        guard let p = project else { return [] }
        var points = (withPlayhead ? [0, playhead] : [0]) + p.markers.filter { !excluding.contains($0.id) }.map(\.at)
        points += p.clips.filter { !excluding.contains($0.id) }.flatMap { [$0.start, $0.end] }
        points += p.scenes.filter { !excluding.contains($0.id) }.flatMap { [$0.start, $0.end] }
        points += p.texts.filter { !excluding.contains($0.id) }.flatMap { [$0.start, $0.end] }
        return points
    }

    /// Zeit auf ganze Bilder; mit Magnet an einen Rastpunkt innerhalb 9 px (Linie sichtbar).
    /// `playhead: false` beim Ziehen des Abspielkopfs selbst (sonst hielte er sich an der eigenen Stelle fest).
    func snapped(_ ticks: Int, excluding: Set<String> = [], playhead withPlayhead: Bool = true) -> Int {
        if snapping {
            let range = Studio.ticks(9 / pxPerSecond)
            if let best = snapPoints(excluding: excluding, playhead: withPlayhead).min(by: { abs($0 - ticks) < abs($1 - ticks) }),
               abs(best - ticks) <= range {
                snapLine = best
                return max(0, best)
            }
        }
        snapLine = nil
        return roundFrame(ticks)
    }

    /// Verschiebung einer Gruppe: der Versatz, bei dem eine ihrer Kanten einrastet.
    func snappedDelta(_ delta: Int, edges: [Int], excluding: Set<String>) -> Int {
        snapLine = nil
        if snapping {
            let range = Studio.ticks(9 / pxPerSecond)
            let points = snapPoints(excluding: excluding)
            var best: (Int, Int)?
            for e in edges {
                for pt in points where abs(pt - (e + delta)) <= range {
                    if best == nil || abs(pt - (e + delta)) < abs(best!.0 - (best!.1 + delta)) { best = (pt, e) }
                }
            }
            if let best {
                snapLine = best.0
                return best.0 - best.1
            }
        }
        guard let f = project?.frameTicks else { return delta }
        return Int((Double(delta) / Double(f)).rounded()) * f
    }

    // MARK: Tastatur (wie panels/Studio.tsx; nicht beim Tippen)

    func installKeys() {
        guard keyMonitor == nil else { return }
        keyMonitor = NSEvent.addLocalMonitorForEvents(matching: [.keyDown, .flagsChanged]) { [weak self] event in
            guard let self else { return event }
            if event.type == .flagsChanged {
                self.shiftHeld = event.modifierFlags.contains(.shift)
                return event
            }
            return self.key(event) ? nil : event
        }
    }

    func removeKeys() {
        if let keyMonitor { NSEvent.removeMonitor(keyMonitor) }
        keyMonitor = nil
    }

    private func key(_ e: NSEvent) -> Bool {
        guard project != nil, AppState.shared.selectedTab == "studio" else { return false }
        // nicht hinter einer Großansicht: Wer von zwei Mithörern zuerst gefragt wird, steht nicht fest
        guard !StageDesk.shared.isOpen else { return false }
        // nicht in Dialogen (Übernehmen als Blatt, Import/Export als eigene Dateifenster) und nicht im Lizenzfenster
        guard NSApp.modalWindow == nil, let window = e.window, !(window is NSPanel), window.sheetParent == nil,
              window.attachedSheet == nil, window.identifier?.rawValue.contains("licenses") != true else { return false }
        if let responder = window.firstResponder, responder is NSText || responder is NSTextView { return false }
        let cmd = e.modifierFlags.contains(.command)
        let shift = e.modifierFlags.contains(.shift)
        let chars = e.charactersIgnoringModifiers?.lowercased() ?? ""
        // ⌘-Befehle nach dem Zeichen, nicht nach der Tastenposition (auf QWERTZ liegt Z, wo US-Tastaturen Y haben)
        if cmd {
            switch chars {
            case "z": Task { if shift { await redo() } else { await undo() } }
            case "y": Task { await redo() }
            case "c": Task { await copy() }
            case "x": Task { await copy(cut: true) }
            case "v": Task { await paste() }
            case "k": Task { await razorAtPlayhead() }
            case "l": if kind == .clip, !selected.isEmpty { let ids = Array(selected); Task { await toggleLink(ids) } }
            case "d": Task { await dissolve() }
            case "a": if let p = project { select(.clip, Set(p.clips.map(\.id))) }
            default: return false
            }
            return true
        }
        switch e.keyCode {
        case 49:  // Leertaste; angeklicktes Material spielt sie selbst ab (seit 1.12.1)
            if kind == .media, source != nil { return toggleSource() }
            togglePlay()
        case 51, 117: Task { await deleteSelection(ripple: shift) }  // Rücktaste, Entf
        case 123, 124:  // ← →
            guard let p = project else { return false }
            if kind == .media, source != nil, stepSource(e.keyCode == 123 ? -1 : 1, second: shift) { return true }
            let step = shift ? Studio.ticksPerSecond : p.frameTicks
            seek(roundFrame(playhead + (e.keyCode == 123 ? -step : step)))
        case 115: seek(0)  // Pos1
        case 119: seek(project?.editDuration ?? 0)  // Ende
        case 126, 125: jumpCut(e.keyCode == 126 ? -1 : 1)  // ↑ ↓: voriger / nächster Schnitt (seit 1.4.0)
        case 53:  // Esc
            if monitorFull { toggleMonitorFull(); return true }
            if tool != .select { tool = .select } else { leaveSource(); clearSelection() }
            snapLine = nil
        default:
            switch chars {
            case "v": tool = .select
            case "c": tool = .razor
            case "z": tool = .scale
            case "t": tool = .text
            case "s": magnet.toggle()
            case "m": Task { await addMarker("note") }
            case "f": toggleMonitorFull()  // Vorschau im Vollbild (seit 1.4.0)
            case "+", "=": pxPerSecond = min(400, pxPerSecond * 1.25)
            case "-": pxPerSecond = max(4, pxPerSecond * 0.8)
            default: return false
            }
        }
        return true
    }
}

/// Monitor: dieselben Bilder wie der Export (StudioRender.Compositor), kleiner gerechnet; Ton beim Abspielen über
/// eine AVFoundation-Komposition mit Lautstärke, Einblenden und dem Auslaufen des vorigen Clips.
@MainActor
final class StudioPreview: ObservableObject {
    @Published var image: CGImage?
    private let renderer = PreviewRenderer()
    private var player: AVPlayer?
    private var audioTask: Task<Void, Never>?
    private var levelTask: Task<Void, Never>?
    private var timer: Timer?
    private var started = Date()
    private var origin = 0.0
    private var duration = 0.0
    private var rendering = false
    private var wanted: (project: StudioProject, seconds: Double, moved: (id: String, dx: Double, dy: Double)?)?
    private var showing = false

    func invalidate() { Task { await renderer.reset() } }

    /// Die Absenkung von Musik und Geräuschen vorrechnen, damit der Ton beim Abspielen gleich einsetzt; erst wenn der Schnitt kurz ruht
    func prepare(_ p: StudioProject) {
        levelTask?.cancel()
        guard p.settings.ducking == true || p.settings.musicFirst == true else { return }
        levelTask = Task {
            try? await Task.sleep(nanoseconds: 800_000_000)
            guard !Task.isCancelled else { return }
            await StudioMediaProbe.prefetch(StudioMediaProbe.referencedAssets([:], p))
            guard !Task.isCancelled, let plan = try? StudioRender.plan(p, preset: "project", skipMissing: true) else { return }
            _ = await PreviewLevels.shared.curves(p, plan)
        }
    }

    /// Ein Bild zur Zeit `seconds`. Kommen Aufrufe schneller, als gerechnet wird (Abspielkopf ziehen, Pfeiltaste
    /// gedrückt halten), rechnet immer nur eines und danach das zuletzt gewünschte; die dazwischen entfallen.
    /// `moved`: Textblock, der gerade im Monitor gezogen wird, mit seinem Versatz
    func show(_ p: StudioProject, at seconds: Double, moved: (id: String, dx: Double, dy: Double)? = nil) {
        wanted = (p, seconds, moved)
        guard !showing else { return }
        showing = true
        Task {
            while let next = wanted {
                wanted = nil
                if let img = await renderer.frame(next.project, at: next.seconds, moved: next.moved) { image = img }
            }
            showing = false
        }
    }

    func play(_ p: StudioProject, from seconds: Double, onTime: @escaping (Double, Bool) -> Void) {
        stop()
        duration = Studio.seconds(p.editDuration)
        origin = seconds >= duration ? 0 : seconds
        started = Date()
        // Der Ton läuft nebenher und setzt dort ein, wo die Uhr inzwischen steht; die Uhr bestimmt den Abspielkopf
        // (vorher der Player: Endete die Musik vor dem Schnitt, blieb der Abspielkopf dort stehen)
        audioTask = Task {
            guard let item = await PreviewRenderer.audioItem(p), !Task.isCancelled, timer != nil else { return }
            let player = AVPlayer(playerItem: item)
            let at = origin + Date().timeIntervalSince(started)
            await player.seek(to: CMTime(seconds: at, preferredTimescale: 600_000), toleranceBefore: .zero, toleranceAfter: .zero)
            guard !Task.isCancelled, timer != nil else { return }  // inzwischen angehalten
            self.player = player
            player.play()
        }
        // eigene Uhr, rund 20 Aktualisierungen je Sekunde (wie Monitor.tsx), Bilder so schnell wie gerechnet
        timer = Timer.scheduledTimer(withTimeInterval: 0.05, repeats: true) { [weak self] _ in
            Task { @MainActor in
                guard let self, self.timer != nil else { return }
                let now = self.origin + Date().timeIntervalSince(self.started)
                let ended = now >= self.duration
                onTime(min(now, self.duration), ended)
                if ended { self.stop(); return }
                guard !self.rendering else { return }
                self.rendering = true
                if let img = await self.renderer.frame(p, at: now) { self.image = img }
                self.rendering = false
            }
        }
    }

    func stop() {
        timer?.invalidate()
        timer = nil
        audioTask?.cancel()
        audioTask = nil
        player?.pause()
        player = nil
    }
}

/// Rechnet Monitorbilder nacheinander (der Compositor liest Videos vorwärts und ist nicht für Parallelzugriff).
/// Der Actor allein genügt dafür nicht: `Compositor.frame` ist async und nicht an ihn gebunden, während es läuft,
/// nimmt der Actor den nächsten Aufruf an. So lasen beim Ziehen des Abspielkopfs mehrere Aufrufe gleichzeitig
/// denselben AVAssetReader, einer legte ihn neu an → Absturz in copyNextSampleBuffer (31.10.). Deshalb eine Sperre.
actor PreviewRenderer {
    private var compositor: StudioRender.Compositor?
    private var key: Double = -1
    private let context = CIContext(options: [.workingColorSpace: CGColorSpace(name: CGColorSpace.sRGB)!,
                                              .outputColorSpace: CGColorSpace(name: CGColorSpace.sRGB)!])
    private var busy = false
    private var waiting: [CheckedContinuation<Void, Never>] = []

    private func acquire() async {
        if !busy {
            busy = true
            return
        }
        await withCheckedContinuation { waiting.append($0) }  // bekommt die Sperre direkt von release()
    }

    private func release() {
        if waiting.isEmpty { busy = false } else { waiting.removeFirst().resume() }
    }

    func reset() async {
        await acquire()
        compositor?.close()
        compositor = nil
        key = -1
        release()
    }

    /// Plan in Monitorgröße (höchstens 960 px breit), neu, wenn sich das Projekt geändert hat.
    private func ensure(_ p: StudioProject) async -> StudioRender.Compositor? {
        if compositor != nil && key == p.updatedAt { return compositor }
        compositor?.close()
        compositor = nil
        key = p.updatedAt
        guard !p.clips.isEmpty || !p.texts.isEmpty else { return nil }
        await StudioMediaProbe.prefetch(StudioMediaProbe.referencedAssets([:], p))
        guard var plan = try? StudioRender.plan(p, preset: "project", skipMissing: true) else { return nil }
        let scale = min(1, 960 / Double(plan.width))
        plan.width = Int(Double(plan.width) * scale) / 2 * 2
        plan.height = Int(Double(plan.height) * scale) / 2 * 2
        compositor = StudioRender.Compositor(plan: plan)
        return compositor
    }

    func frame(_ p: StudioProject, at seconds: Double, moved: (id: String, dx: Double, dy: Double)? = nil) async -> CGImage? {
        await acquire()
        defer { release() }
        guard let c = await ensure(p) else {
            let w = 640, h = max(2, Int(640 * Double(p.settings.height) / Double(p.settings.width)))
            return context.createCGImage(CIImage(color: .black).cropped(to: CGRect(x: 0, y: 0, width: w, height: h)),
                                         from: CGRect(x: 0, y: 0, width: w, height: h))
        }
        guard let img = try? await c.frame(at: seconds, moved: moved) else { return nil }
        // So, wie macOS den fertigen Film zeigt (BT.709), und damit wie die Clips im Material
        let shot = context.createCGImage(img, from: CGRect(x: 0, y: 0, width: c.width, height: c.height))
        return shot.flatMap { $0.copy(colorSpace: VideoColor.shown) } ?? shot
    }

    /// Ton für das Abspielen: jeder Clip mit Ton als Spur einer Komposition (Tempo mit erhaltener Tonhöhe),
    /// Lautstärke (bis 0 dB; lauter kann AVAudioMix nicht), Einblenden an Übergängen, das Auslaufen des vorigen
    /// Clips über sein Ende hinaus und dieselbe Absenkung von Musik und Geräuschen wie im Export.
    static func audioItem(_ p: StudioProject) async -> AVPlayerItem? {
        await StudioMediaProbe.prefetch(StudioMediaProbe.referencedAssets([:], p))
        guard let plan = try? StudioRender.plan(p, preset: "project", skipMissing: true) else { return nil }
        let low = await PreviewLevels.shared.curves(p, plan)
        let composition = AVMutableComposition()
        var params: [AVMutableAudioMixInputParameters] = []
        func time(_ s: Double) -> CMTime { CMTime(seconds: s, preferredTimescale: 600_000) }
        for c in plan.clips where !c.muted && (c.media == "audio" || c.audio) {
            let asset = AVURLAsset(url: c.url)
            guard let source = try? await asset.loadTracks(withMediaType: .audio).first,
                  let track = composition.addMutableTrack(withMediaType: .audio, preferredTrackID: kCMPersistentTrackID_Invalid) else { continue }
            let available = (try? await asset.load(.duration).seconds) ?? c.outPoint
            // Auslaufen: der nächste Clip derselben Spur mit Übergang beginnt hier
            let next = plan.clips.first { $0.track == c.track && abs($0.start - c.end) < 1e-3 && ($0.transition?.seconds ?? 0) > 0 }
            let tail = min(max(0, available - c.outPoint), (next?.transition?.seconds ?? 0) * c.speed)
            let range = CMTimeRange(start: time(c.inPoint), end: time(c.outPoint + tail))
            do { try track.insertTimeRange(range, of: source, at: time(c.start)) } catch { continue }
            if abs(c.speed - 1) > 1e-6 {
                track.scaleTimeRange(CMTimeRange(start: time(c.start), duration: range.duration),
                                     toDuration: time(c.length + tail / c.speed))
            }
            let mix = AVMutableAudioMixInputParameters(track: track)
            let line = volumeLine(from: c.start, to: c.end + tail / c.speed, volume: Float(min(1, pow(10, c.gainDB / 20))), fadeIn: c.transition?.seconds ?? 0,
                                  fadeOut: tail > 0 ? (c.end, next?.transition?.seconds ?? 0) : nil, low: low[c.role])
            mix.setVolume(line.first?.volume ?? 1, at: .zero)
            for (a, b) in zip(line, line.dropFirst()) {
                mix.setVolumeRamp(fromStartVolume: a.volume, toEndVolume: b.volume, timeRange: CMTimeRange(start: time(a.at), end: time(b.at)))
            }
            params.append(mix)
        }
        guard !params.isEmpty else { return nil }
        let item = AVPlayerItem(asset: composition)
        let audioMix = AVMutableAudioMix()
        audioMix.inputParameters = params
        item.audioMix = audioMix
        item.audioTimePitchAlgorithm = .spectral
        return item
    }

    /// Lautstärke eines Clips als ein Linienzug: Einblenden, Auslaufen und die Absenkung zusammen, denn Rampen einer Spur dürfen sich nicht
    /// überschneiden. Fast gerade Stücke werden eine Rampe (höchstens 0,004 daneben).
    static func volumeLine(from start: Double, to end: Double, volume: Float, fadeIn: Double, fadeOut: (at: Double, seconds: Double)?,
                           low: StudioSound.Curve?) -> [(at: Double, volume: Float)] {
        func value(_ s: Double) -> Float {
            var g = volume * (low?.at(s) ?? 1)
            if fadeIn > 0 { g *= Float(min(1, max(0, (s - start) / fadeIn))) }
            if let f = fadeOut, f.seconds > 0, s > f.at { g *= Float(max(0, 1 - (s - f.at) / f.seconds)) }
            return g
        }
        var times = [start, end] + (fadeIn > 0 ? [start + fadeIn] : []) + (fadeOut.map { [$0.at] } ?? [])
        if let low { times += (Int((start / low.step).rounded(.up))...max(Int((start / low.step).rounded(.up)), Int(end / low.step))).map { Double($0) * low.step } }
        times = times.filter { $0 >= start && $0 <= end }.sorted()
        var line: [(at: Double, volume: Float)] = [], last: (at: Double, volume: Float)?, flattest = -Double.infinity, steepest = Double.infinity
        for s in times where s - (last?.at ?? -1) > 1e-6 {
            let point = (at: s, volume: value(s))
            guard let before = last, var from = line.last else { line.append(point); last = point; continue }
            let slope = Double(point.volume - from.volume) / (s - from.at)
            if slope < flattest || slope > steepest { line.append(before); from = before; (flattest, steepest) = (-.infinity, .infinity) }
            flattest = max(flattest, (Double(point.volume - from.volume) - 0.004) / (s - from.at))
            steepest = min(steepest, (Double(point.volume - from.volume) + 0.004) / (s - from.at))
            last = point
        }
        if let last, let from = line.last, last.at > from.at { line.append(last) }
        return line
    }
}

/// Die Absenkung für die Vorschau, gemerkt, bis sich der Schnitt ändert
actor PreviewLevels {
    static let shared = PreviewLevels()
    private var running: (key: String, task: Task<[String: StudioSound.Curve], Never>)?

    func curves(_ p: StudioProject, _ plan: StudioRender.Plan) async -> [String: StudioSound.Curve] {
        guard plan.ducking || plan.musicFirst else { return [:] }
        let key = p.id + StudioModel.editSig(p)
        if let running, running.key == key { return await running.task.value }
        let task = Task { await StudioRender.levels(plan) }
        running = (key, task)
        return await task.value
    }
}
