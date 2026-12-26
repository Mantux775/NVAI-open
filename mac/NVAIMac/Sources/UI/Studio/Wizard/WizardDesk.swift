import Foundation
import SwiftUI

/// Laden eines fehlenden Modells
struct WizardFetch: Equatable {
    var progress = 0.0
    var error: String?
    var done = false
}

/// Arbeitsplatz des Assistenten: Eingaben, Plan und laufende Schritte. Er lebt weiter, wenn das Fenster zugeht, damit Entwürfe und
/// Texte fertig werden; die Eingaben liegen dazu in einer Datei, bis die Videos laufen.
@MainActor
final class WizardDesk: ObservableObject {
    static let main = WizardDesk("assistent.json")
    /// Szenen an einer Stelle des offenen Projekts
    static let insert = WizardDesk("assistent-einfuegen.json")

    @Published var e: WizardEntries { didSet { if e != oldValue { changed() } } }
    @Published private(set) var plan: WizardPlan?
    /// Wofür die Zeiten des Plans gelten: Sie kommen etwas nach jeder Änderung
    private(set) var planFor = WizardPlanRequest()
    @Published private(set) var busy: String?
    @Published var stage: String?
    @Published var error: String?
    @Published private(set) var fetches: [String: WizardFetch] = [:]
    /// aufgeklapptes Formular im Schritt „Figuren“
    @Published var openFigure: String?
    @Published var countNote: String?
    /// Text der Szenen vor dem letzten Vorschlag; wie viele es schon gab (der nächste erzählt es anders)
    @Published private(set) var outlineBefore: [WizardScene]?
    private(set) var outlineRuns = 0
    /// Eingaben vom letzten Mal liegen noch da; `before`: zum Zurückholen nach „Neu beginnen“
    @Published private(set) var restored = false
    @Published private(set) var before: WizardEntries?
    /// Startbilder, die gerade abgeschickt werden
    @Published var sending: Set<String> = []

    /// Einfügen: das offene Projekt, wie es beim Öffnen war, und die Stelle in Sekunden
    private(set) var owner: StudioProject?
    private(set) var insertAt: Double?
    private var startPath: WizardPathID?

    private let file: URL
    private var savedOwner: String?
    private var asked: WizardPlanRequest?
    private var planning: Task<Void, Never>?
    private var saving: Task<Void, Never>?
    private var collecting = Set<String>()

    private init(_ name: String) {
        file = Settings.appSupport.appendingPathComponent(name)
        var kept: WizardEntries?
        if let data = try? Data(contentsOf: file), let saved = JSON.parse(data), saved["v"]?.intValue == 1, let own = saved["entries"] {
            kept = WizardEntries.read(own)
            savedOwner = saved["owner"]?.stringValue
        }
        e = kept ?? WizardEntries()
    }

    // MARK: Öffnen, merken, neu beginnen

    var inserting: Bool { insertAt != nil && owner != nil }

    func open(_ project: StudioProject?, start: WizardPathID? = nil, at: Double? = nil) {
        guard busy == nil else { return }
        let mine = at == nil ? nil : project?.id
        insertAt = at
        owner = at == nil ? nil : project
        startPath = start
        before = nil
        error = nil
        countNote = nil
        restored = e.worthKeeping && savedOwner == mine
        savedOwner = mine
        if !restored { fresh() }
        openFigure = e.cast.count == 1 ? e.cast.first?.id : nil
        replan(force: true)
        collect()
        if e.project != nil { Task { await checkKept() } }
        preselectNarrator()
    }

    private func blank() -> WizardEntries {
        let p = inserting ? owner : nil
        var x = WizardEntries(startPath ?? .story, step: startPath == nil ? .path : .idea, portrait: p.map { $0.settings.height > $0.settings.width } ?? false, short: short)
        // Beim Einfügen gilt zuerst der Stil, den das Projekt schon hat
        if hasLook, !x.path.photo { x.style = "" }
        return x
    }

    private func fresh() {
        e = blank()
        openFigure = e.cast.first?.id
        outlineBefore = nil
        outlineRuns = 0
        countNote = nil
    }

    func startOver(undo: Bool = true) {
        before = undo ? e : nil
        restored = false
        error = nil
        fresh()
    }

    func bringBack() {
        if let before { e = before }
        before = nil
    }

    /// Die Videos laufen: nichts mehr merken
    func finish() {
        saving?.cancel()
        try? FileManager.default.removeItem(at: file)
        restored = false
        before = nil
        fresh()
    }

    /// Eingaben zu einem schon angelegten Projekt: Gibt es das noch? Sind seine Szenen längst erzeugt, beginnt der Assistent von vorn.
    private func checkKept() async {
        guard let id = e.project else { return }
        let all = Set(await StudioStore.shared.projects().map(\.id))
        guard all.contains(id) else { e.orphaned(keeping: all); return }
        guard !e.board.isEmpty, let p = try? await StudioStore.shared.load(id) else { return }
        if Self.open(p, e.board.map(\.id)).isEmpty {
            startOver(undo: false)
        } else if StudioModel.shared.project?.id != id {
            await StudioModel.shared.open(id)
        }
    }

    /// Szenen des Assistenten, die noch zu rechnen sind
    static func open(_ p: StudioProject, _ ids: [String]) -> [String] {
        p.scenes.filter { ids.contains($0.id) && $0.takes.isEmpty && $0.jobs.isEmpty && $0.waitingFor == nil }.map(\.id)
    }

    /// Eingefügt spricht der Sprecher des Projekts weiter: Seine Karte ist vorgewählt, keine zweite mit anderer Stimme
    private func preselectNarrator() {
        guard inserting, let p = owner, let c = p.characters.first(where: { WizardSpeaker.isNarrator($0.name) }), e.narrator == WizardVoicePick(.calmMale) else { return }
        Task {
            guard let row = await CardSource.library(StudioStore.shared).first(where: { $0.project == p.id && $0.card.id == c.id }) else { return }
            let card = WizardCardRef(row)
            if card.voice, e.narrator == WizardVoicePick(.calmMale) { e.narrator = WizardVoicePick(.calmMale, card: card) }
        }
    }

    private struct Saved: Encodable { let v = 1; let owner: String?; let entries: WizardEntries }

    private func changed() {
        saving?.cancel()
        saving = Task { [weak self] in
            try? await Task.sleep(for: .milliseconds(500))
            if !Task.isCancelled { self?.write() }
        }
        replan()
    }

    /// Eingaben sofort in die Datei (Fenster zu, App beendet)
    func write() {
        guard e.worthKeeping, let data = try? JSONEncoder().encode(Saved(owner: savedOwner, entries: e)) else {
            try? FileManager.default.removeItem(at: file)
            return
        }
        try? data.write(to: file, options: .atomic)
    }

    // MARK: Stil und Plan

    private var projectStyle: StudioStyle? { inserting ? owner?.filmStyle : nil }
    var hasLook: Bool { projectStyle != nil }
    /// gewählter Stil, sonst der des Projekts
    var film: StudioStyle? { StudioStyles.find(e.style) ?? projectStyle }
    /// sieht das Video fotografiert aus?
    var photographed: Bool { film == nil || film?.id == "film" }
    var size: (width: Int, height: Int) {
        if inserting, let s = owner?.settings { return (s.width, s.height) }
        return e.portrait ? (1080, 1920) : (1920, 1080)
    }

    /// Rechnen die Videos auf diesem Mac?
    private var short: Bool { plan?.models[.video].map { $0.server == nil } ?? (RemoteStore.shared.active == nil) }

    var request: WizardPlanRequest {
        let who = e.planned
        var r = WizardPlanRequest(width: size.width, height: size.height, quality: e.quality)
        if inserting { r.lead = owner?.settings.extra["lead_in_s"]?.doubleValue }
        r.drafts = e.openDrafts
        r.template = who.contains { $0.from == .new && $0.ref != nil }
        r.starts = e.starts(e.scenes)
        r.clips = e.scenes.indices.map { WizardPlanRequest.Clip(seconds: e.scenes[$0].seconds, start: !e.continues($0)) }
        r.lines = e.lines
        r.music = e.music
        r.looped = e.path.photo
        r.need = WizardModels.Need(references: e.characterOn, cards: who.filter { $0.from != .new }.map { $0.asCard() })
        for (key, id) in e.choice { if let role = WizardRole(rawValue: key) { r.choice[role] = id } }
        return r
    }

    /// Modelle sofort, Zeiten kurz darauf
    func replan(force: Bool = false) {
        let r = request
        guard force || r != asked else { return }
        asked = r
        var quick = WizardPlanner.models(r)
        if let p = plan {
            quick.steps = p.steps
            quick.ways = p.ways
            quick.way = p.ways.first { $0.id == r.quality } ?? p.ways.first
            quick.width = p.width
            quick.height = p.height
        }
        plan = quick
        if e.short != short { let now = short; Task { if e.short != now { e.lengths(short: now) } } }
        planning?.cancel()
        planning = Task { [weak self] in
            try? await Task.sleep(for: .milliseconds(250))
            guard !Task.isCancelled else { return }
            let full = await WizardPlanner.plan(r)
            guard !Task.isCancelled, let self, self.asked == r else { return }
            self.planFor = r
            self.plan = full
        }
    }

    /// Der Plan zu den Eingaben von jetzt
    func ready() async -> WizardPlan {
        let r = request
        if r == planFor, let plan, !plan.ways.isEmpty { return plan }
        return await WizardPlanner.plan(r)
    }

    func time(_ step: String) -> WizardStepTime? { plan?.steps.first { $0.id == step } }

    /// Rechenzeit für eine andere Szenenliste, hochgerechnet aus dem Plan: Startbilder je Szene, Videos und Export je Sekunde Film;
    /// Figur, Stimme und Musik bleiben gleich. Ohne Messung für ein gewähltes Modell: keine Zahl
    func estimate(_ list: [WizardScene]) -> Double? {
        guard let plan, plan.total != nil else { return nil }
        func get(_ step: String) -> Double { time(step)?.seconds ?? 0 }
        let film = planFor.clips.reduce(0) { $0 + $1.seconds }, seconds = list.reduce(0) { $0 + $1.seconds }
        return get("character") + get("voice") + get("music")
            + (planFor.starts > 0 ? get("start_images") / Double(planFor.starts) * Double(e.starts(list)) : 0)
            + (film > 0 ? (get("videos") + get("finals") + get("export")) / film * seconds : 0)
    }

    // MARK: Schritte, die dauern

    @discardableResult
    func run(_ name: String, _ work: @escaping @MainActor () async throws -> Void) -> Task<Void, Never> {
        guard busy == nil else { return Task {} }
        busy = name
        error = nil
        return Task {
            do { try await work() } catch { self.error = error.localizedDescription }
            stage = nil
            busy = nil
        }
    }

    /// Szenario: Die KI schreibt das Drehbuch, Einstellungen von 3 bis 5 s mit Schnitt oder Anschluss, Bild-Prompt und Satz
    @discardableResult
    func makeStoryboard() -> Task<Void, Never> {
        run("storyboard") { [self] in
            stage = t("Die KI schreibt das Drehbuch (je Minute Film rund 1 bis 3 Minuten) …", "The AI is writing the storyboard (about 1 to 3 minutes per minute of film) …")
            // Licht der Stimmung mitgeben, sonst kommt es im Drehbuch nie an
            let look = [film?.lead("video") ?? "", "Light, unless the scenario names another: \(e.mood.light)"].filter { !$0.isEmpty }.joined(separator: " ")
            let r = try await StudioScenario.plan(e.idea, seconds: Double(e.targetSeconds), style: look, character: e.people)
            let hint = WizardHint(.medium, 4, "", "")
            let scenes = r.shots.map { x in
                var s = WizardScene(hint)
                s.action = x.prompt
                s.line = x.line
                s.seconds = Double(e.short ? min(4, x.seconds) : x.seconds)
                s.cont = x.continues
                s.ready = !r.spread
                s.speaker = x.speaker
                s.reanchor = x.reanchor
                return s
            }
            guard !scenes.isEmpty else { throw WizardError(t("Die KI hat kein Drehbuch geliefert. Bitte noch einmal versuchen.", "The AI returned no storyboard. Please try again.")) }
            let cuts = e.starts(scenes), total = Int(scenes.reduce(0) { $0 + $1.seconds })
            e.scenes = scenes
            e.storyNote = r.spread
                ? t("Die KI lieferte kein lesbares Drehbuch; die Sätze sind gleichmäßig verteilt. Bitte jede Einstellung prüfen.",
                    "The AI did not return a readable storyboard; the sentences are spread evenly. Please check every shot.")
                : t("\(scenes.count) Einstellungen, \(total) s, \(cuts) mit eigenem Startbild, der Rest schließt an. Alles lässt sich unten ändern.",
                    "\(scenes.count) shots, \(total) s, \(cuts) with their own start image, the rest continue. Everything can be changed below.")
        }
    }

    /// Szenen vorschlagen: Die KI schreibt aus der Idee, was in jeder Szene zu sehen ist und gesagt wird
    @discardableResult
    func suggestScenes() -> Task<Void, Never> {
        run("outline") { [self] in
            stage = StudioOutline.writer() == .mac
                ? t("Die KI denkt sich etwas aus, das dauert auf diesem Mac rund eine Minute …", "The AI is thinking something up, this takes about a minute on this Mac …")
                : t("Die KI denkt sich etwas aus, das dauert ein paar Sekunden …", "The AI is thinking something up, this takes a few seconds …")
            let old = e.scenes, path = e.path, mode = e.lineMode
            var r = StudioOutline.Request(idea: e.idea, place: e.place, mood: e.mood.label, lines: mode.rawValue, chain: path.chain)
            r.people = e.people
            r.again = outlineRuns
            r.note = path.photo ? "The face of the person is clearly visible in every scene." : ""
            r.scenes = old.map { .init(framing: $0.framing.rawValue, seconds: $0.seconds, hint: $0.hint) }
            let made = try await StudioOutline.suggest(r)
            for i in e.scenes.indices {
                guard let k = old.firstIndex(where: { $0.id == e.scenes[i].id }), k < made.count else { continue }
                let x = made[k], framing = WizardFraming(rawValue: x.framing) ?? e.scenes[i].framing
                // Wer spricht, braucht ein großes Gesicht: Dort bleibt der Ausschnitt des Wegs oder wird mindestens halbnah
                if !path.photo, !path.needsCast {
                    e.scenes[i].framing = mode == .lipsync && !x.line.isEmpty && ![.medium, .close].contains(framing) ? .medium : framing
                }
                e.scenes[i].action = x.action
                if path.lines != .none { e.scenes[i].line = x.line }
                e.scenes[i].speaker = x.speaker
                e.scenes[i].ready = false
                e.scenes[i].seen = nil
                e.scenes[i].who = nil
            }
            outlineBefore = old.contains(where: \.filled) ? old : nil
            outlineRuns += 1
        }
    }

    func bringOutlineBack() {
        if let old = outlineBefore { e.scenes = old }
        outlineBefore = nil
    }

    // MARK: Weg, Anzahl, Figuren

    func choose(_ id: WizardPathID) {
        e.choose(id, projectLook: hasLook)
        countNote = nil
        outlineBefore = nil
    }

    func setCount(_ n: Int) {
        e.count(n)
        countNote = e.scenes.count <= max(1, n) ? nil
            : e.path.chain ? t("Teile mit Text bleiben stehen; entferne sie einzeln mit ✕.", "Parts with text stay; remove them one by one with ✕.")
            : t("Szenen mit Text bleiben stehen; entferne sie einzeln mit ✕.", "Scenes with text stay; remove them one by one with ✕.")
    }

    func add(_ f: WizardFigure) {
        e.add(f)
        openFigure = f.id
    }

    /// „+ Neue Figur“ öffnet ein noch leeres Formular, statt ein zweites anzulegen
    func newFigure() {
        if let empty = e.cast.first(where: \.blank) { openFigure = empty.id } else { add(WizardFigure(nth: e.cast.count)) }
    }

    func remove(_ id: String) {
        e.remove(id)
        openFigure = e.cast.count == 1 && e.cast[0].blank ? e.cast[0].id : nil
    }

    func add(card c: CardSource.LibraryCard) { add(WizardFigure(card: WizardCardRef(c), nth: e.cast.count)) }

    func add(lora id: String) {
        do {
            let x = try CardSource.lora(id)
            add(WizardFigure(lora: id, name: x["name"]?.stringValue ?? "", about: x["description"]?.stringValue ?? "", nth: e.cast.count))
        } catch { self.error = error.localizedDescription }
    }

    func change(_ id: String, _ edit: (inout WizardFigure) -> Void) {
        guard let i = e.cast.firstIndex(where: { $0.id == id }) else { return }
        edit(&e.cast[i])
    }

    func voice(_ id: String, _ edit: (inout WizardVoicePick) -> Void) {
        if id == WizardSpeaker.narrator { edit(&e.narrator) } else { change(id) { edit(&$0.voice) } }
    }

    // MARK: Entwürfe

    /// Foto oder Skizze als Vorlage, in den Ordner des Projekts
    func pickReference(_ id: String) {
        guard let url = Panels.chooseImage(e.path.photo ? t("Porträtfoto wählen", "Choose a portrait photo") : t("Vorlage wählen", "Choose a template")) else { return }
        takeReference(id, url)
    }

    @discardableResult
    func takeReference(_ id: String, _ url: URL) -> Task<Void, Never> {
        run("upload") { [self] in
            let pid = try await ensureProject()
            let a = try await AssetStore.shared.addUpload(data: try Data(contentsOf: url), originalName: url.lastPathComponent)
            await AssetStore.shared.tag([a.id], project: pid)
            change(id) { f in
                if f.chosen != nil, f.chosen == f.ref { f.chosen = nil }
                f.ref = a.id
            }
        }
    }

    /// Vier Entwürfe einer neuen Figur, mit dem Prompt der Charakterkarten: Aus einem Foto wird sie im Stil neu gezeichnet und bleibt
    /// erkennbar
    @discardableResult
    func makeDrafts(_ id: String) -> Task<Void, Never> {
        run("drafts") { [self] in
            guard let f = e.cast.first(where: { $0.id == id }) else { return }
            let pid = try await ensureProject(), look = WizardText.dot(await WizardText.toEnglish([f.look])[0])
            guard let m = await ready().models[.image] else { throw WizardError(t("Kein Bildmodell geladen (unter „Modelle“).", "No image model is downloaded (under \"Models\").")) }
            var c = StudioCharacter(id: "")
            c.kind = "person"
            c.looksText = look.isEmpty && f.ref == nil ? f.called : look
            c.facts = try CardFacts.clean("person", f.facts)
            let style = e.style.isEmpty ? projectStyle : StudioStyles.resolve(e.style, nil), size = WizardPlanner.draftSize(m)
            var body: [String: JSONValue] = [
                "prompt": .string(try CardPrompts.build(c, "main", withMain: false, style: style, mine: f.ref == nil ? [] : [0])),
                "model_id": .string(m.id), "width": .int(size.width), "height": .int(size.height), "batch_size": .int(2),
            ]
            if let ref = f.ref { body["reference_asset_ids"] = .array([.string(ref)]) }
            var jobs: [String] = []
            for _ in 0..<2 {
                if let server = m.server {
                    let sent = body.merging(["project_id": .string(pid), "upsample_prompt": .bool(false)]) { $1 }
                    jobs.append(try await RemoteRoutes.generate(server, "/api/generate/image", sent, model: m.id, label: ["studio_project": .string(pid)]).id)
                } else {
                    jobs.append(await JobQueue.shared.submit(try ImageJobRequest.parse(.object(body.merging(["studio_project": .string(pid)]) { $1 }))).id)
                }
            }
            change(id) { $0.jobs = jobs }
            collect()
        }
    }

    /// Entwürfe einsammeln, je Figur für sich, auch nach einem Neustart: Die nächste Figur lässt sich so lange schon beschreiben
    private func collect() {
        for f in e.cast {
            guard let key = f.jobs.first, !collecting.contains(key) else { continue }
            collecting.insert(key)
            Task {
                var out: [String] = [], failed: Error?
                for job in f.jobs { do { out += try await Self.wait(job) } catch { failed = error } }
                collecting.remove(key)
                guard e.cast.contains(where: { $0.id == f.id && $0.jobs.first == key }) else { return }
                change(f.id) { x in
                    x.jobs = []
                    if !out.isEmpty { x.drafts = out; x.chosen = out[0] }
                }
                if out.isEmpty, let failed { error = failed.localizedDescription }
            }
        }
    }

    /// Auftrag abwarten; aus einem früheren Lauf der App zählen seine Dateien
    static func wait(_ id: String) async throws -> [String] {
        while let j = await JobQueue.shared.job(id) {
            if j.status == "done" { return j.assetIDs }
            if j.isFinished { throw WizardError(j.error ?? t("Abgebrochen.", "Cancelled.")) }
            try await Task.sleep(for: .milliseconds(600))
        }
        let files = await AssetStore.shared.assets(ofJob: id).map(\.id)
        if files.isEmpty { throw WizardError(t("Abgebrochen.", "Cancelled.")) }
        return files
    }

    // MARK: Stimmen

    /// Stimme eines Sprechers für seine Karte; `en` = seine Beschreibung auf Englisch
    func voiceFields(_ v: WizardVoicePick, _ en: String) -> StudioParams {
        let none: StudioParams = ["voice": .string(""), "voice_from": .null, "voice_asset_id": .null, "voice_text": .string("")]
        switch v.kind {
        case .card:
            return v.card.map { ["voice_card": .object(["project": .string($0.project), "id": .string($0.id)])] } ?? none
        case .record, .recording:
            if let id = v.asset {
                return none.merging(["voice_asset_id": .string(id), "voice_text": .string(v.said.trimmingCharacters(in: .whitespacesAndNewlines)), "accent": .string(v.accent)]) { $1 }
            }
        case .preset, .describe: break
        }
        if let sample = v.sample { return none.merging(["voice_asset_id": .string(sample.id), "voice_text": .string(sample.text)]) { $1 } }
        let own = WizardText.dot(en)
        return none.merging(["voice": .string(v.kind == .describe && !own.isEmpty ? own + "." : v.preset.prompt)]) { $1 }
    }

    /// „Probe anhören“: der erste Satz in der gewählten Stimme
    @discardableResult
    func speakSample(_ x: WizardSpeaker) -> Task<Void, Never> {
        run("sample:\(x.id)") { [self] in
            guard let line = x.lines.first else { return }
            let pid = try await ensureProject(), v = x.voice
            let en = v.kind == .describe ? await WizardText.toEnglish([v.text])[0] : ""
            var body: [String: JSONValue] = ["text": .string(line), "language": .string(e.language)]
            if v.kind == .card, let c = v.card {
                if let id = c.voiceAsset {
                    body["voice_asset_id"] = .string(id); body["voice_text"] = .string(c.said); body["accent"] = .string(c.accent)
                } else if let card = (try? await StudioStore.shared.load(c.project))?.characters.first(where: { $0.id == c.id }) { body["voice"] = .string(card.voice) }
            } else {
                for (key, value) in voiceFields(v, en) where !value.isNull { body[key] = value }
            }
            var r = try SpeechJobRequest.parse(.object(body))
            if var params = r.params.objectValue { params["studio_project"] = .string(pid); r.params = .object(params) }
            guard let made = try await Self.wait(await JobQueue.shared.submitSpeech(r).id).first, let a = await AssetStore.shared.get(made) else {
                throw WizardError(t("Es kam keine Probe zurück.", "No sample came back."))
            }
            await AssetStore.shared.tag([made], project: pid)
            voice(x.id) { v in
                v.samples = Array((v.samples + [WizardSample(id: made, text: line)]).suffix(4))
                if [.preset, .describe].contains(v.kind) { v.chosen = made }
            }
            AudioPlayback.shared.stop()
            AudioPlayback.shared.toggle(a)
        }
    }

    // MARK: Modelle laden

    func missing(_ roles: [WizardRole]) -> [WizardModel] { roles.compactMap { plan?.models[$0] }.filter { !$0.installed } }

    /// Der normale Download-Auftrag der App (dieses Macs oder des Servers), Fortschritt hier
    func fetch(_ list: [WizardModel]) {
        for m in list where fetches[m.id] == nil || fetches[m.id]?.error != nil {
            fetches[m.id] = WizardFetch()
            Task {
                do {
                    let job = try await Self.download(m)
                    while true {
                        try await Task.sleep(for: .seconds(1))
                        guard let j = await JobQueue.shared.job(job.id) else { throw WizardError(t("Auftrag verschwunden.", "Job disappeared.")) }
                        if j.status == "done" { break }
                        if j.isFinished { throw WizardError(j.error ?? t("Abgebrochen.", "Cancelled.")) }
                        fetches[m.id]?.progress = j.progress
                    }
                    fetches[m.id] = nil
                    await AppState.shared.refresh()
                    replan(force: true)
                } catch { fetches[m.id]?.error = error.localizedDescription }
            }
        }
    }

    private static func download(_ m: WizardModel) async throws -> JobRecord {
        if let server = m.server {
            guard let x = RemoteKit.shared?.model(m.id) else { throw WizardError(t("Unbekanntes Modell", "Unknown model")) }
            return await JobQueue.shared.submitRemoteDownload(server: server, model: x)
        }
        if m.id == AudioCatalog.id { return await JobQueue.shared.submitAudioDownload() }
        if SpeechCatalog.matches(m.id) { return await JobQueue.shared.submitSpeechDownload() }
        if VideoCatalog.model(m.id) != nil { return await JobQueue.shared.submitVideoDownload(m.id) }
        guard let x = Models.find(m.id) else { throw WizardError(t("Unbekanntes Modell", "Unknown model")) }
        return await JobQueue.shared.submitDownload(x)
    }
}

struct WizardError: LocalizedError {
    let text: String
    init(_ text: String) { self.text = text }
    var errorDescription: String? { text }
}
