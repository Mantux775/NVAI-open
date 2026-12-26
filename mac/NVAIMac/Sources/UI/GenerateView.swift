import AppKit
import SwiftUI

/// „Generieren“: Bild, Foto restaurieren, Musik und Klänge, Sprache, Video. Seit Mac 1.0 nach dem Konzept „NVAI im
/// Fluss“ (Bildschirme B und C, wie panels/Generate.tsx unter Windows): Beim Video bestimmt ein Weg die Felder statt
/// einzelner Klappen, über dem großen Knopf stehen Modell-Chip, Format und Länge, ein fehlendes Modell lädt an Ort und
/// Stelle, der Knopf nennt Aktion und Zeit. Rechts der Fortschritt in Phasen mit Restzeit, danach das Ergebnis mit
/// „Fertig nach m:ss“, Seed zum Kopieren und den nächsten Schritten. Schritte, Seed und CFG stehen unter
/// „Feineinstellung“, nichts davon fällt weg.
struct GenerateView: View {
    @EnvironmentObject var state: AppState
    @ObservedObject private var flow = FlowJobs.shared
    @ObservedObject private var center = RemoteCenter.shared
    @StateObject private var remote = RemoteDraft()
    @State private var switching: String?

    @State private var prompt = ""
    @State private var sizeIndex = 0
    @State private var steps = 4
    @State private var seedText = ""
    @State private var batch = 1
    /// Ausgangsbild, Maske, Referenzen und altes Foto sind Assets (erzeugt oder hochgeladen) wie in der
    /// Windows-Oberfläche; Hochladen legt die Datei dafür als Upload ab.
    @State private var startID: String?
    @State private var strength = 0.5
    @State private var maskID: String?
    @State private var referenceIDs: [String] = []
    /// Outpainting: Ränder links, oben, rechts, unten in Pixeln.
    @State private var outpaintOn = false
    @State private var edges = [0, 0, 0, 0]
    /// Zugeklappt, bis etwas gewählt ist, wie unter Windows (Nutzer 22.11.2026: „reference images sollte als klapp menü
    /// standart mässig zugeklappt sein“, „also alles kompakter und atraktiver für den user“)
    @State private var startOpen = false
    @State private var refsOpen = false
    @State private var infoOpen = false
    /// Schritte, Seed, CFG (Konzept: „bleiben unter ‚Feineinstellung‘, nur nicht mehr im Weg“)
    @State private var fineOpen = false
    /// Ein Absenden zur Zeit (seit 0.5.9): Zwei schnelle Klicks oder zweimal ⌘↩ gaben zwei gleiche Aufträge.
    @State private var submitting = false
    /// Vorgaben (Format auf 8-GB-Macs, Schritte, CFG) nur beim ersten Erscheinen setzen (seit 0.5.9): Vorher setzte
    /// jeder Reiterwechsel zurück, was man eingestellt hatte.
    @State private var didAppear = false
    @State private var message: String?
    @State private var negative = ""
    @State private var guidance = 7.5
    /// Bild erzeugen oder altes Foto restaurieren (seit 0.4.6, dieselbe Route wie POST /api/image/restore).
    @State private var formMode = FormMode.generate
    @State private var photoID: String?
    @State private var repairOn = true
    /// auto (Vorgabe wie unter Windows), thorough oder gentle.
    @State private var repairMode = "auto"
    @State private var colorizeOn = false
    /// Schärfen und vergrößern mit SeedVR2 3B (seit 0.4.7), Maßstab 1, 2 oder 4.
    @State private var sharpenOn = false
    @State private var sharpenScale = 2
    @State private var notes = ""
    /// LoRAs für FLUX.2 Klein (seit 0.4.7): gewählte mit Stärke.
    @State private var loraChoices: [String: Double] = [:]
    /// Eigene LoRA-Datei direkt in der Auswahl hinzufügen (seit 0.5.5); passt sie, gleich anhaken
    @State private var loraFile: LoRAFileChoice?
    @State private var loraNote: String?
    /// Große Vorschau eines Ergebnisses (Klick auf ein Bild).
    @State private var preview: AssetRecord?

    enum FormMode: Hashable { case generate, restore, audio, speech, video }
    /// Charakterblätter statt eines Formulars
    @State private var castOpen = false
    /// Karten im Bild („Figuren aus dem Projekt“)
    @ObservedObject private var castDraft = CastDraft.shared

    /// Musik und Klänge (seit 0.4.7, Stable Audio 3 Medium).
    @State private var audioPrompt = ""
    @State private var audioSeconds = 10.0

    /// Video (seit 0.4.8, LTX-Video 2B), mit Startbild als erstem Bild des Videos.
    @State private var videoPrompt = ""
    @State private var videoSizeIndex = 0
    @State private var videoFrames = 97
    @State private var videoStartID: String?
    /// Weg des Videos (seit Mac 1.0, Bildschirm B): text (nur Text) oder start (mit Startbild)
    @State private var videoWay = "text"
    @AppStorage("video.model") private var videoModelID = VideoCatalog.recommended.id

    /// Sprecherstimme: dieselben Felder wie SpeechForm (SceneStorage teilt sie im Fenster), damit der große Knopf hier
    /// unten den Satz abschicken und „Als Stimmvorlage“ sie setzen kann
    @SceneStorage("speech.text") private var speechText = ""
    @SceneStorage("speech.fromRecording") private var speechFromRecording = false
    @SceneStorage("speech.voice") private var speechVoice = ""
    @SceneStorage("speech.recording") private var speechRecordingID: String?
    @SceneStorage("speech.voiceText") private var speechVoiceText = ""
    @SceneStorage("speech.language") private var speechLanguage = "auto"
    @SceneStorage("speech.accent") private var speechAccent = "keep"
    @SceneStorage("speech.way") private var speechWay = "asset"
    @SceneStorage("speech.seed") private var speechSeed = ""

    // Fluss (seit Mac 1.0): Schätzung am Knopf, Lauf rechts, nächste Schritte
    @State private var mainEstimate: JobEstimate?
    @State private var run: RunInfo?
    @State private var pickedID: String?
    @State private var nextEstimates: [String: JobEstimate] = [:]
    @State private var nextNeed: NextNeed?
    @State private var studioNote: String?
    @StateObject private var tools = ResultTools()
    @FocusState private var promptFocused: Bool

    /// Was der rechte Teil über den laufenden Auftrag weiß (Titel, Modell für „Modell lädt“, Schätzung)
    struct RunInfo {
        let job: String
        let title: String
        let model: String?
        let expected: Double?
        let next: String
    }

    /// Ein nächster Schritt braucht ein Modell, das fehlt: darunter laden, statt etwas zu starten
    struct NextNeed {
        let why: String
        let model: FlowModel
        let alternative: FlowModel?
        let useAlternative: (() -> Void)?
    }

    private var sizes: [(label: String, w: Int, h: Int)] {
        ModelCatalog.flux2Sizes.map { ($0["label"] as? String ?? "", $0["w"] as? Int ?? 1024, $0["h"] as? Int ?? 1024) }
    }

    /// Rechnet diese Aufgabe auf der Remote-GPU? Sprache immer hier, Ton nur dort, wenn dieser Mac kein Tonmodell hat
    private var there: (server: RemoteServer, mode: MakerMode)? {
        guard let s = center.active?.server, s.ready else { return nil }
        let mode: MakerMode
        switch formMode {
        case .generate: mode = .image
        case .video: mode = .video
        case .restore: mode = .restore
        case .audio:
            guard !remote.models(.sound, on: s.id, state.flowModels).isEmpty else { return nil }
            mode = .sound
        case .speech: return nil
        }
        return remote.here.contains(mode) ? nil : (s, mode)
    }

    private var remoteModel: FlowModel? { there.flatMap { remote.model($0.mode, on: $0.server.id, state.flowModels) } }
    private var remoteSharpener: FlowModel? { there.flatMap { RemoteDraft.sharpener(on: $0.server, state.flowModels) } }

    private var activeModel: AnyModel? { Models.find(state.activeModelID) }
    private var isCoreML: Bool { activeModel?.engine == "coreml" }
    /// FLUX.2 Klein (LoRAs, Füllen, Erweitern); Z-Image Turbo nimmt keine Bilder an (features.img2img = false).
    private var isFlux: Bool { activeModel?.engine == "mlx" }
    private var takesImages: Bool { activeModel?.features["img2img"] as? Bool ?? true }

    private var fixedSize: Int? {
        if case .coreml(let m) = activeModel { return m.resolution }
        return nil
    }
    private var hint: String { activeModel?.features["prompt_hint"] as? String ?? ModelCatalog.promptHint }
    private var placeholder: String { activeModel?.features["placeholder"] as? String ?? ModelCatalog.placeholder }
    /// Referenzbilder, die „Bild erzeugen“ gerade nimmt, hier oder auf dem Server
    private var referenceLimit: Int {
        let most: Int
        if let s = center.active?.server, s.ready, !remote.here.contains(.image) {
            most = remote.model(.image, on: s.id, state.flowModels)?.features["references"]?.intValue ?? 0
        } else {
            most = maxReferences
        }
        return max(0, most - (cast?.ids.count ?? 0))
    }
    /// Referenzbilder, Sätze und LoRAs der gewählten Karten für das Modell, das rechnet. Beim Erweitern gehen weder Karten noch
    /// Referenzen mit: Die Wahl bleibt gemerkt, wirkt aber nicht.
    private var cast: CardCast.StartRefs? {
        guard formMode == .generate, let p = StudioModel.shared.project else { return nil }
        if there == nil { return extending ? nil : castDraft.refs(p, model: state.activeModelID, limit: maxReferences, offset: 0) }
        guard let m = remoteModel, !remote.extending(m, start: startID) else { return nil }
        let room = remote.references(m, start: startID)
        return castDraft.refs(p, model: m.id, limit: room.most, offset: room.first)
    }
    /// Die Bilder der Karten zuerst: So heißen sie im Prompt „the first image“ …
    private func withCast(_ r: CardCast.StartRefs?) -> [String] { (r?.ids ?? []) + referenceIDs.filter { !(r?.ids.contains($0) ?? false) } }
    /// LoRAs der Karten zu den angehakten
    private func addCast(_ r: CardCast.StartRefs?, _ body: inout [String: JSONValue], most: Int) {
        guard let r, !r.loras.isEmpty else { return }
        var list = body["loras"]?.arrayValue ?? []
        for l in r.loras where list.count < most && !list.contains(where: { $0["model_id"]?.stringValue == l.modelID }) {
            list.append(.object(["model_id": .string(l.modelID), "strength": .double(l.strength)]))
        }
        body["loras"] = .array(list)
    }
    private var maxReferences: Int { isCoreML ? 0 : activeModel?.features["references"] as? Int ?? 3 }
    /// Nur erweitern (Ausgangsbild, Schalter, Ränder): Der Knopf heißt dann „Bild erweitern“, der Prompt ist optional
    /// (Nutzer 22.11.2026: „wenn ich nur extend will dann lieber neuen button einblenden, mit extend image“)
    private var extending: Bool { takesImages && startID != nil && outpaintOn && !isCoreML && edges.contains { $0 > 0 } }
    /// Ohne eigenen Text beim Erweitern, wie EXTEND_PROMPT in der Windows-Oberfläche
    private static let extendPrompt = "The same scene continues seamlessly beyond the edges, in the same style, "
        + "with the same lighting and the same perspective."

    /// Bilder zur Auswahl: die neuesten erzeugten und hochgeladenen, neueste zuerst; „Weitere laden“ nimmt je
    /// 50 dazu (wie der Verlauf der Windows-Oberfläche).
    @State private var sourceCount = 50
    private var allSources: [AssetRecord] { (state.images + state.uploads).sorted { $0.createdAt > $1.createdAt } }
    private var sources: [AssetRecord] { Array(allSources.prefix(sourceCount)) }

    /// Geladene Bildmodelle; das gewählte steht auch dabei, wenn es noch nicht geladen ist.
    private var modelChoices: [AnyModel] {
        let installed = state.models.filter(\.installed).map(\.model)
        if let active = activeModel, !installed.contains(where: { $0.id == active.id }) { return [active] + installed }
        return installed
    }

    /// Standardwerte des Modells übernehmen (FLUX.2: 4 Schritte; Core ML: 25–30 Schritte, cfg 7,5).
    private func applyDefaults() {
        let f = activeModel?.features ?? [:]
        steps = f["steps"] as? Int ?? 4
        guidance = f["cfg"] as? Double ?? 7.5
        if isCoreML { referenceIDs = []; maskID = nil; outpaintOn = false }
        if !takesImages { startID = nil; referenceIDs = []; maskID = nil; outpaintOn = false }
    }

    private func flowModel(_ id: String?) -> FlowModel? { id.flatMap { id in state.flowModels.first { $0.id == id } } }

    var body: some View {
        // Einstellungen links, mit dem Teiler nach rechts bis 1100 px breiter zu ziehen (Nutzer 18.11. auf einem MacBook
        // M4 mit 1710 px: „inhalte von den einstellungen links und rechts gecropt, der bereich soll sich mit dem schiebe
        // regler nach rechts vergrößern lassen“; vorher höchstens 600 px)
        VStack(spacing: 0) {
            if castOpen {
                CastView { taskBar }
            } else {
                HSplitView {
                    VStack(spacing: 0) {
                        form
                        Divider()
                        submitBar
                    }
                    .frame(minWidth: 420, idealWidth: 560, maxWidth: 1100)
                    // Feste Idealbreite: sonst rückt die Teilung, sobald ein Ergebnis kommt (Ergebnisspalte schrumpfte auf 380)
                    results.frame(minWidth: 380, idealWidth: 640, maxWidth: .infinity)
                }
            }
        }
        .onAppear {
            if !didAppear {
                didAppear = true
                // Auf 8-GB-Macs ist 512 × 512 die einzige flüssige Größe.
                if SystemInfo.memoryGB < 16, let small = sizes.firstIndex(where: { $0.w == 512 }) { sizeIndex = small }
                applyDefaults()
            }
            if state.showRestore { open(.restore) }
            if state.showAudio { open(.audio) }
            if state.showVideo { open(.video) }
            if state.showSpeech { open(.speech) }
            if let focus = state.generateFocus { applyFocus(focus.mode) }
            if let text = state.flowPrefill { prefill(text) }
            if let start = state.generateStartPreset { startID = start }
            if startID != nil { startOpen = true }
            if !referenceIDs.isEmpty { refsOpen = true }
        }
        .onChange(of: state.activeModelID) { _, _ in applyDefaults() }
        .onChange(of: state.images.count + state.uploads.count) { _, _ in pruneSelection() }
        .onChange(of: state.showRestore) { _, show in if show { open(.restore) } }
        .onChange(of: state.showAudio) { _, show in if show { open(.audio) } }
        .onChange(of: state.showVideo) { _, show in if show { open(.video) } }
        .onChange(of: state.showSpeech) { _, show in if show { open(.speech) } }
        .onChange(of: state.generateFocus) { _, focus in if let focus { applyFocus(focus.mode) } }
        // Prüfstand: Prompt vorgeben und den großen Knopf drücken (LaunchOptions, `--flow-prompt`, `--flow-submit`)
        .onChange(of: state.flowPrefill) { _, text in if let text { prefill(text) } }
        .onChange(of: state.flowSubmit) { _, _ in Task { await submitCurrent() } }
        .onChange(of: state.flowStart) { _, id in
            guard let id else { return }
            if formMode == .video { videoStartID = id } else if formMode == .restore { photoID = id } else { startID = id }
        }
        .onChange(of: state.generateJobID) { _, _ in
            pickedID = nil
            nextNeed = nil
            studioNote = nil
            tools.open = nil
        }
        // Ein gewähltes Bild klappt seinen Bereich auf (Vorschau „Als Ausgangsbild“, „Als Referenz“)
        .onChange(of: startID) { _, id in if id != nil { startOpen = true } }
        .onChange(of: referenceIDs.count) { old, new in if new > old { refsOpen = true } }
        .onChange(of: videoStartID) { _, id in if id != nil { videoWay = "start" } }
        // Zeit am Knopf, kurz entprellt; Texte ändern sie nicht (außer bei der Stimme die Länge)
        .task(id: estimateKey) {
            try? await Task.sleep(for: .milliseconds(350))
            guard !Task.isCancelled, let p = plan() else {
                if plan() == nil { mainEstimate = nil }
                return
            }
            if let there {
                guard let m = remoteModel ?? remoteSharpener else { mainEstimate = nil; return }
                mainEstimate = await RemoteDraft.estimate(m, server: there.server, kind: p.kind, body: p.body)
            } else {
                mainEstimate = await Estimate.one(kind: p.kind, params: .object(p.body))
            }
        }
        .task(id: nextKey) { await loadNextEstimates() }
        .sheet(item: $preview) { asset in
            let list = jobAssets.contains(asset) ? jobAssets : [asset]
            PreviewSheet(assets: list, index: list.firstIndex(of: asset) ?? 0,
                         useAsStart: { use in
                             formMode = .generate
                             startID = use.id
                         },
                         useAsReference: referenceLimit > 0 ? { use in
                             formMode = .generate
                             if !referenceIDs.contains(use.id) && referenceIDs.count < referenceLimit { referenceIDs.append(use.id) }
                         } : nil)
                .environmentObject(state)
                .solidSheet()
        }
    }

    private func prefill(_ text: String) {
        switch formMode {
        case .video: videoPrompt = text
        case .audio: audioPrompt = text
        case .speech: speechText = text
        case .restore: notes = text
        case .generate: prompt = text
        }
    }

    private func applyFocus(_ mode: String) {
        switch mode {
        case "cast": castOpen = true
        case "restore": open(.restore)
        case "audio": open(.audio)
        case "speech": open(.speech)
        case "video": open(.video)
        default: open(.generate)
        }
    }

    private func open(_ mode: FormMode) {
        castOpen = false
        formMode = mode
    }

    // MARK: Formular

    private var form: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                taskBar
                whereRow
                switch formMode {
                case .restore: restoreForm
                case .audio: audioForm
                case .speech: SpeechForm()
                case .video: if there == nil { videoForm } else { remoteForm }
                case .generate: if there == nil { generateForm } else { remoteForm }
                }
                fineSettings
                RecommendedBox(mode: makerMode, server: there?.server)
                if let message { Text(message).foregroundStyle(.red).font(.callout).textSelection(.enabled) }
            }
            .padding(14)
        }
    }

    private var makerMode: RecommendedBox.Mode {
        switch formMode { case .generate: .image; case .video: .video; case .audio: .sound; case .speech: .voice; case .restore: .restore }
    }

    /// „Rechnet auf“: dieser Mac oder ein eingerichteter Server; „Dieser Mac“ gilt nur für diese Aufgabe
    @ViewBuilder private var whereRow: some View {
        let ready = center.rows.filter(\.server.ready)
        // Klang nur, wenn auf einem der Server ein Modell dafür liegt
        let sound = formMode == .audio && ready.contains { r in !remote.models(.sound, on: r.id, state.flowModels).isEmpty }
        if !ready.isEmpty, let mode: MakerMode = formMode == .generate ? .image : formMode == .video ? .video : formMode == .restore ? .restore : sound ? .sound : nil {
            FlowWrap(spacing: 6) {
                Text(t("Rechnet auf", "Computes on")).font(.caption).foregroundStyle(.secondary).padding(.vertical, 3)
                FlowToggle(label: t("Dieser Mac", "This Mac"), on: there == nil,
                           help: t("Nur für diese Aufgabe: Modelle dieses Macs. Für alles umschalten: unten rechts in der Statusleiste.",
                                   "Only for this task: models of this Mac. Switch everything at the bottom right in the status bar.")) { remote.here.insert(mode) }
                ForEach(ready) { r in
                    FlowToggle(label: r.server.name, on: there?.server.id == r.id,
                               help: t("Auf deiner Remote-GPU rechnen", "Compute on your remote GPU")) { compute(on: r.id, mode) }
                }
                if switching != nil { ProgressView().controlSize(.small) }
            }
        } else if let s = center.active?.server, formMode == .audio || formMode == .speech, there == nil {
            Text(t("Rechnet auf diesem Mac, auch wenn \(s.name) gewählt ist.", "Computes on this Mac, even when \(s.name) is selected.")).font(.caption).foregroundStyle(.secondary)
        }
    }

    private func compute(on id: String, _ mode: MakerMode) {
        remote.here.remove(mode)
        guard center.activeID != id, switching == nil else { return }
        switching = id
        message = nil
        Task {
            do { try await RemoteCenter.compute(on: id) } catch { message = RemoteText.message(error) }
            await state.refresh()
            switching = nil
        }
    }

    @ViewBuilder private var remoteForm: some View {
        if let there {
            let video = there.mode == .video
            RemoteForm(draft: remote, mode: there.mode, server: there.server, model: remoteModel, prompt: video ? $videoPrompt : $prompt,
                       startID: video ? $videoStartID : $startID, maskID: $maskID, refs: $referenceIDs, cast: cast?.ids.count ?? 0, message: $message, focus: $promptFocused,
                       strip: { strip($0, limit: $1, allowNone: $2) }, pixels: pixelSize)
        }
    }

    private enum TaskChoice: Hashable { case form(FormMode), cast }

    /// Sechs Aufgaben als Leiste, in schmaler Spalte mit kurzen Namen, sonst als Menü statt links und rechts abgeschnitten
    private var taskBar: some View {
        ViewThatFits(in: .horizontal) {
            taskPicker(short: false).pickerStyle(.segmented).fixedSize()
            taskPicker(short: true).pickerStyle(.segmented).fixedSize()
            taskPicker(short: false).pickerStyle(.menu).frame(maxWidth: 260, alignment: .leading)
        }
    }

    private func taskPicker(short: Bool) -> some View {
        Picker(t("Aufgabe", "Task"), selection: Binding(get: { castOpen ? .cast : .form(formMode) }, set: { (x: TaskChoice) in
            if case .form(let mode) = x { open(mode) } else { castOpen = true }
        })) {
            Text(short ? t("Bild", "Image") : t("Bild erzeugen", "Create image")).tag(TaskChoice.form(.generate))
            Text(short ? t("Karten", "Cards") : t("Charakterblätter", "Character sheets")).tag(TaskChoice.cast)
            Text(short ? t("Foto", "Photo") : t("Foto restaurieren", "Restore photo")).tag(TaskChoice.form(.restore))
            Text(short ? t("Musik", "Music") : t("Musik und Klänge", "Music and sounds")).tag(TaskChoice.form(.audio))
            Text(t("Sprache", "Speech")).tag(TaskChoice.form(.speech))
            Text(t("Video", "Video")).tag(TaskChoice.form(.video))
        }
        .labelsHidden()
    }

    /// Ein Bild als Auswahl mit null oder einem Eintrag (für ImageStrip).
    private func single(_ value: Binding<String?>) -> Binding<[String]> {
        Binding(get: { value.wrappedValue.map { [$0] } ?? [] }, set: { value.wrappedValue = $0.last })
    }

    private func strip(_ selection: Binding<[String]>, limit: Int = 1, allowNone: Bool = true) -> ImageStrip {
        ImageStrip(sources: sources, selection: selection, limit: limit, allowNone: allowNone,
                   upload: { await uploadFiles($0) }, remove: { removeAsset($0) },
                   loadMore: allSources.count > sourceCount ? { sourceCount += 50 } : nil)
    }

    private func pixelSize(_ id: String?) -> (width: Int, height: Int)? {
        guard let id, let asset = AssetSnapshot.shared.get(id) ?? allSources.first(where: { $0.id == id }) else { return nil }
        return ImageFiles.pixelSize(AssetStore.shared.fileURL(asset.filename))
    }

    // MARK: Modell

    @ViewBuilder
    private var modelPicker: some View {
        VStack(alignment: .leading, spacing: 4) {
            Picker(t("Modell", "Model"), selection: Binding(get: { state.activeModelID }, set: { state.setActiveModel($0) })) {
                ForEach(modelChoices) { m in
                    Text(m.installed ? m.name : t("\(m.name) (nicht geladen)", "\(m.name) (not downloaded)")).tag(m.id)
                }
                // Noch nicht geladene Bildmodelle: gewählt, erscheint unten „Laden“ mit Größe und Lizenz
                let missing = state.models.filter { !$0.installed && $0.model.engine != "coreml" && $0.model.fits != "nein" }.map(\.model)
                    .filter { m in !modelChoices.contains { $0.id == m.id } }
                if !missing.isEmpty {
                    Divider()
                    ForEach(missing) { m in Text(t("\(m.name) (noch nicht geladen)", "\(m.name) (not downloaded yet)")).tag(m.id) }
                }
            }
            HStack(alignment: .firstTextBaseline) {
                if let best = activeModel?.info["best_for"] as? String, !best.isEmpty {
                    Text(best).font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                Button(t("Weitere Modelle …", "More models …")) { state.selectedTab = "models" }
                    .buttonStyle(.link).font(.caption)
            }
            // Modell-Infos zugeklappt unter dem Tipp (Nutzer 22.11.2026: „sollte als aufklappmenü unter tip sein (auch
            // kompakter) mit icon model infos“)
            if let model = activeModel {
                DisclosureGroup(isExpanded: $infoOpen) {
                    modelInfo(model)
                } label: {
                    Label(t("Modell-Infos", "Model info"), systemImage: "info.circle").font(.caption)
                }
            }
        }
    }

    /// Beschreibung, Lizenz, Download, Für und Wider des Modells
    @ViewBuilder
    private func modelInfo(_ model: AnyModel) -> some View {
        let info = model.info
        let license = info["license"] as? String ?? ""
        let commercial = info["commercial_ok"] as? Bool ?? false
        VStack(alignment: .leading, spacing: 4) {
            if let text = info["description"] as? String, !text.isEmpty {
                Text(text).fixedSize(horizontal: false, vertical: true)
            }
            if !license.isEmpty {
                Text(t("Lizenz: \(license)", "License: \(license)")
                     + (commercial ? t(" · kommerziell erlaubt", " · commercial use allowed") : ""))
            }
            if let gb = info["size_gb"] as? Double, gb > 0 {
                Text("Download: \(FlowFormat.num(gb, 1)) GB")
            }
            ForEach(info["pros"] as? [String] ?? [], id: \.self) { Text("+ " + $0) }
            ForEach(info["cons"] as? [String] ?? [], id: \.self) { Text("– " + $0) }
        }
        .font(.caption).foregroundStyle(.secondary).textSelection(.enabled)
        .padding(.top, 2)
    }

    // MARK: LoRAs

    /// Geladene LoRAs zum Anhaken, mit Stärke und Auslösewort (das gehört in den Prompt, wie unter Windows).
    @ViewBuilder
    private var loraSection: some View {
        let installed = state.loras.filter(\.installed).map(\.model)
        DisclosureGroup(loraChoices.isEmpty ? "LoRAs" : t("LoRAs (\(loraChoices.count) gewählt)", "LoRAs (\(loraChoices.count) selected)")) {
            VStack(alignment: .leading, spacing: 8) {
                if installed.isEmpty {
                    Button(t("LoRAs unter „Modelle“ laden …", "Download LoRAs under \"Models\" …")) { state.selectedTab = "models" }
                        .buttonStyle(.link).font(.caption)
                }
                ForEach(installed) { lora in
                    VStack(alignment: .leading, spacing: 2) {
                        Toggle(lora.name, isOn: Binding(get: { loraChoices[lora.id] != nil },
                                                        set: { loraChoices[lora.id] = $0 ? lora.strength : nil }))
                        if let strength = loraChoices[lora.id] {
                            NumSlider(label: t("Stärke", "Strength"), value: strength, range: 0...1.5, step: 0.05, reset: lora.strength, live: true) {
                                loraChoices[lora.id] = $0
                            }
                            .padding(.leading, 20)
                            if !lora.trigger.isEmpty {
                                HStack {
                                    Text(t("Auslöser: ", "Trigger: ") + lora.trigger).font(.caption).foregroundStyle(.secondary)
                                    if !prompt.localizedCaseInsensitiveContains(lora.trigger) {
                                        Button(t("In den Prompt", "Add to prompt")) {
                                            prompt = prompt.isEmpty ? lora.trigger : "\(lora.trigger), \(prompt)"
                                        }
                                        .buttonStyle(.link).font(.caption)
                                    }
                                }
                                .padding(.leading, 20)
                            }
                            if lora.use == "edit" {
                                Text(t("Bearbeitet ein Bild: das Bild als Referenz wählen.", "Edits an image: pick the image as a reference."))
                                    .font(.caption).foregroundStyle(.secondary).padding(.leading, 20)
                            }
                        }
                    }
                }
                Text(t("Eine andere Auswahl lädt FLUX.2 Klein neu, die LoRAs werden dabei eingerechnet.",
                       "A different selection reloads FLUX.2 Klein with the LoRAs merged in."))
                    .font(.caption).foregroundStyle(.secondary)
                Button(t("+ Eigene LoRA-Datei hinzufügen", "+ Add your own LoRA file")) {
                    loraNote = nil
                    if let url = Panels.chooseLoRAFile() { loraFile = LoRAFileChoice(url: url) }
                }
                .buttonStyle(.link).font(.caption)
                if let loraNote { Text(loraNote).font(.caption).foregroundStyle(.green).textSelection(.enabled) }
            }
            .padding(.top, 4)
        }
        .sheet(item: $loraFile) { choice in
            LoRAAddSheet(url: choice.url, preferBase: LoRAModel.family) { loraAdded($0) }.environmentObject(state).solidSheet()
        }
    }

    /// Nach dem Hinzufügen: passt die LoRA zum gewählten Modell (FLUX.2 Klein), ist sie gleich angehakt.
    private func loraAdded(_ r: LoRAUploads.Result) {
        let m = r.model
        let fits = isFlux && m.base == LoRAModel.family
        if fits && loraChoices[m.id] == nil { loraChoices[m.id] = m.strength }
        let trigger = m.trigger.isEmpty ? "" : t(" Trigger-Wörter: \(m.trigger)", " Trigger words: \(m.trigger)")
        loraNote = (r.existing ? t("Diese Datei war schon da („\(m.name)“), ihre Angaben sind aktualisiert. ",
                                   "This file was already there (“\(m.name)”); its details were updated. ") : "")
            + (fits ? (r.existing ? t("„\(m.name)“ ist angehakt.", "“\(m.name)” is ticked.")
                                  : t("„\(m.name)“ ist hinzugefügt und angehakt.", "“\(m.name)” was added and ticked.")) + trigger
                    : (r.existing ? "" : t("„\(m.name)“ ist hinzugefügt. ", "“\(m.name)” was added. "))
                        + t("Sie gehört zu \(m.baseLabel) und erscheint bei den Modellen dafür.",
                            "It belongs to \(m.baseLabel) and shows up with the models for it."))
            + (r.warning.isEmpty ? "" : " " + r.warning)
    }

    // MARK: Musik und Klänge

    @ViewBuilder
    private var audioForm: some View {
        Text(t("Beschreibung (auf Englisch)", "Description")).font(.subheadline.bold())
        TextEditor(text: $audioPrompt)
            .font(.body)
            .frame(minHeight: 90)
            .overlay(alignment: .topLeading) {
                if audioPrompt.isEmpty {
                    Text(verbatim: "Cinematic orchestral score with strings, brass and timpani, slow and solemn. BPM: 80.")
                        .foregroundStyle(.tertiary).padding(6).allowsHitTesting(false)
                }
            }
            .border(.quaternary)
        Text(t("Ein Satz: Gattung mit Hauptinstrumenten, Stimmung, dann „BPM: 100.“. Für Geräusche den Klang beschreiben "
               + "(„heavy wooden door creaks open, then slams shut“). Ohne Gesang; die Länge hängt NVAI-open selbst an.",
               "One sentence: genre with lead instruments, mood, then \"BPM: 100.\". For sound effects describe the sound "
               + "(\"heavy wooden door creaks open, then slams shut\"). No vocals; NVAI-open appends the length itself."))
            .font(.caption).foregroundStyle(.secondary)
        NumSlider(label: t("Länge", "Length"), value: audioSeconds, range: 1...AudioCatalog.maxSeconds, step: 1, unit: "s", live: true) { audioSeconds = $0 }
        // nur Musik und Klänge (seit 0.5.9): Die Sätze der Sprecherstimme stehen unter „Sprache“ und standen hier mit dazwischen
        let sounds = state.audios.filter { $0.meta["speech"]?.boolValue != true }
        if !sounds.isEmpty {
            Text(t("Zuletzt erzeugt", "Recently generated")).font(.subheadline.bold()).padding(.top, 6)
            ForEach(sounds.prefix(20)) { asset in AudioRow(asset: asset) }
        }
    }

    // MARK: Video

    private var videoSizes: [(label: String, w: Int, h: Int)] {
        videoSpec.sizes.map { ($0["label"] as? String ?? "", $0["w"] as? Int ?? 768, $0["h"] as? Int ?? 512) }
    }

    private var videoSize: (label: String, w: Int, h: Int) { videoSizes[min(videoSizeIndex, videoSizes.count - 1)] }

    private var videoModel: VideoCatalog.Choice {
        VideoCatalog.choices.first { $0.id == videoModelID } ?? VideoCatalog.choices[0]
    }

    /// Das gewählte Videomodell (2B oder 13B) mit seinen Dateien und Grenzen.
    private var videoSpec: VideoModel { VideoCatalog.model(videoModel.id) ?? .ltxv2B }

    /// Bild-Encoder des gewählten Modells geladen (fürs Startbild).
    private var videoEncoderReady: Bool { state.videoInstalledIDs.contains(videoSpec.id) && videoSpec.encoderInstalled }

    /// Startbild wählbar: nicht, wenn das Modell keines kann; ungeprüft (nil) bleibt es wählbar mit Hinweis; LTX-Video
    /// 2B braucht dafür seinen Bild-Encoder.
    private var startImageUsable: Bool {
        switch videoModel.startImage {
        case false?: return false
        case true?: return videoEncoderReady
        case nil: return true
        }
    }

    /// Die Wege, die das gewählte Modell kann (Bildschirm B: nur Passendes ist sichtbar). LTX-Video auf dem Mac macht Text
    /// oder Startbild zu Video; Endbild, Schleife, Layout-Video und Verlängern gibt es nur unter Windows mit LTX-2.5.
    private var videoWays: [String] { videoModel.startImage == false ? ["text"] : ["text", "start"] }

    private var videoDownload: JobRecord? {
        state.jobs.first { $0.downloadModelID == videoSpec.id && !$0.isFinished }
    }

    @ViewBuilder
    private var videoStartBox: some View {
        VStack(alignment: .leading, spacing: 6) {
            if videoModel.startImage == true && state.videoInstalled && !videoEncoderReady {
                SceneNote(text: t("Das Startbild braucht den Bild-Encoder von LTX-Video: 1,4 GB Download, danach 0,46 GB auf der Platte.",
                                  "A start image needs LTX-Video's image encoder: 1.4 GB download, then 0.46 GB on disk.")) {
                    if let videoDownload {
                        ProgressView(value: videoDownload.progress).tint(.green)
                        Text(videoDownload.stage).font(.caption).foregroundStyle(.secondary)
                    } else {
                        Button(t("Startbild nachrüsten", "Add start image")) {
                            Task {
                                _ = await JobQueue.shared.submitVideoDownload(videoSpec.id)
                                await state.refresh()
                            }
                        }
                        .controlSize(.small)
                    }
                }
            }
            strip(single($videoStartID))
                .disabled(!startImageUsable)
                .opacity(startImageUsable ? 1 : 0.4)
            if videoModel.startImage == nil {
                Text(t("Ob das gewählte Videomodell ein Startbild nutzt, ist ungeprüft.",
                       "It has not been checked whether the selected video model uses a start image."))
                    .font(.caption).foregroundStyle(.orange)
            }
            if videoStartID != nil && startImageUsable {
                Text(t("Das Bild wird mittig auf \(videoSize.w) × \(videoSize.h) zugeschnitten und ist das erste Bild des Videos.",
                       "The image is center-cropped to \(videoSize.w) × \(videoSize.h) and becomes the first frame."))
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
        .onChange(of: videoStartID) { _, id in
            // Hoch- oder Querformat wie das Bild; innerhalb davon schneidet das Startbild mittig zu.
            guard let size = pixelSize(id), size.width != size.height else { return }
            let portrait = size.height > size.width
            if (videoSize.h > videoSize.w) != portrait,
               let index = videoSizes.firstIndex(where: { ($0.h > $0.w) == portrait }) {
                videoSizeIndex = index
            }
        }
    }

    /// Längen, die bei diesem Format und Modell auf diesen Mac passen (`VideoModel.maxVoxels`).
    private var videoFrameChoices: [Int] {
        VideoCatalog.frameChoices.filter { videoSize.w * videoSize.h * $0 <= videoSpec.maxVoxels }
    }

    @ViewBuilder
    private var videoForm: some View {
        if VideoCatalog.choices.count > 1 {
            Picker(t("Modell", "Model"), selection: $videoModelID) {
                ForEach(VideoCatalog.choices) { Text($0.name).tag($0.id) }
            }
        }
        // Weg statt Klappen (Bildschirm B): die Felder folgen dem Weg
        VStack(alignment: .leading, spacing: 6) {
            FlowLabel(text: t("Weg", "Path"))
            Picker(t("Weg", "Path"), selection: Binding(get: { videoWays.contains(videoWay) ? videoWay : "text" }, set: { videoWay = $0 })) {
                ForEach(videoWays, id: \.self) { w in
                    Text(w == "start" ? t("Mit Startbild", "With start image") : t("Nur Text", "Text only")).tag(w)
                }
            }
            .pickerStyle(.segmented).labelsHidden().fixedSize()
            if videoWay == "start" && videoWays.contains("start") {
                videoStartBox
            } else {
                Text(t("Kein Bild nötig.", "No image needed.")).font(.caption).foregroundStyle(.secondary)
            }
            Text(videoWay == "start"
                 ? t("Im Prompt nur die Bewegung beschreiben; das Format folgt dem Startbild.",
                     "Describe only the motion in the prompt; the format follows the start image.")
                 : t("Reines Text-zu-Video.", "Pure text to video."))
                .font(.caption)
                .padding(.leading, 8).padding(.vertical, 3)
                .frame(maxWidth: .infinity, alignment: .leading)
                .overlay(alignment: .leading) { Rectangle().fill(Color.green.opacity(0.6)).frame(width: 3) }
                .help(videoWay == "start"
                      ? t("Mit Startbild wird daraus Bild-zu-Video. Das Format wird beim Wählen des Startbilds auf das nächste passende Seitenverhältnis gestellt; danach gilt, was du einstellst.",
                          "With a start image this becomes image-to-video. Choosing a start image sets the format to the closest matching aspect ratio; after that, what you set applies.")
                      : "")
        }
        Text(t("Beschreibung (auf Englisch)", "Description")).font(.subheadline.bold())
        TextEditor(text: $videoPrompt)
            .font(.body)
            .frame(minHeight: 110)
            .focused($promptFocused)
            .overlay(alignment: .topLeading) {
                if videoPrompt.isEmpty {
                    Text(verbatim: "A close-up shot of a burning torch mounted on a dark stone wall in a medieval castle "
                         + "at night. The flame flickers and sways, casting warm orange light across the rough stone "
                         + "blocks. Small sparks rise and fade into the darkness. The camera slowly pushes in.")
                        .foregroundStyle(.tertiary).padding(6).allowsHitTesting(false)
                }
            }
            .border(.quaternary)
        ExpandPromptRow(text: $videoPrompt, target: .video, message: $message)
        Text(t("Ein Absatz im Präsens: Einstellung, Ort und Licht, die Handlung mit Verben, dann die Kamera. Bewegung "
               + "ausdrücklich beschreiben. Schrift im Bild gelingt LTX-Video nicht. 24 Bilder je Sekunde; Ton nur mit "
               + "LTX-2.3 und LTX-2.5.",
               "One paragraph in the present tense: shot, setting and light, the action with verbs, then the camera. "
               + "Describe motion explicitly. LTX-Video cannot render lettering. 24 frames per second; sound only with "
               + "LTX-2.3 and LTX-2.5."))
            .font(.caption).foregroundStyle(.secondary)
            .onChange(of: videoSizeIndex) { _, _ in
                if !videoFrameChoices.contains(videoFrames) { videoFrames = videoFrameChoices.last ?? 49 }
            }
            .onChange(of: videoModelID) { old, _ in
                // Anderes Modell, andere Formate und Grenzen (seit 0.5.9): dasselbe Format, sonst das mit dem nächsten
                // Seitenverhältnis, dann die Länge in die neuen Grenzen. Vorher meinte derselbe Index ein anderes Format
                // (2B 512 × 320, LTX-2 576 × 1024), und eine zu große Länge ließ die Auswahl leer.
                let before = (VideoCatalog.model(old) ?? .ltxv2B).sizes.map { ($0["w"] as? Int ?? 0, $0["h"] as? Int ?? 0) }
                if before.indices.contains(videoSizeIndex) {
                    let was = before[videoSizeIndex]
                    if let same = videoSizes.firstIndex(where: { $0.w == was.0 && $0.h == was.1 }) {
                        videoSizeIndex = same
                    } else {
                        let ratio = Double(was.0) / Double(max(1, was.1))
                        func distance(_ i: Int) -> Double { abs(log(Double(videoSizes[i].w) / Double(max(1, videoSizes[i].h)) / ratio)) }
                        videoSizeIndex = videoSizes.indices.min { distance($0) < distance($1) } ?? 0
                    }
                } else {
                    videoSizeIndex = 0
                }
                if !videoFrameChoices.contains(videoFrames) { videoFrames = videoFrameChoices.last ?? 49 }
            }
        if !state.videos.isEmpty {
            Text(t("Zuletzt erzeugt", "Recently generated")).font(.subheadline.bold()).padding(.top, 6)
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 180), spacing: 10)], spacing: 10) {
                ForEach(state.videos.prefix(12)) { asset in VideoRow(asset: asset) }
            }
        }
    }

    // MARK: Foto restaurieren

    /// Schäden entfernen (automatisch, gründlich oder schonend) und einfärben mit FLUX.2 Klein. Gemessen auf einem
    /// Mac mini M1 mit 8 GB: Entfernen ~120 s, Einfärben ~105 s je Variante, beim ersten Mal ~50 s Laden dazu
    /// (Livetest 25.10.2026); schonend setzt danach in rund 1 s ein. Die Zeit steht seit Mac 1.0 am Knopf.
    @ViewBuilder
    private var restoreForm: some View {
        Text(t("Altes Foto", "Old photo")).font(.subheadline.bold())
        strip(single($photoID), allowNone: false)
        if let size = pixelSize(photoID) {
            Text(t("\(size.width) × \(size.height) px; das Ergebnis wird am Foto ausgerichtet und behält dessen Format.",
                   "\(size.width) × \(size.height) px; the result is aligned with the photo and keeps its size."))
                .font(.caption).foregroundStyle(.secondary)
        }
        Toggle(t("Schäden entfernen (Kratzer, Staub, Risse, Flecken)", "Remove damage (scratches, dust, tears, stains)"), isOn: $repairOn)
        if repairOn {
            VStack(alignment: .leading, spacing: 4) {
                Picker(t("Art", "Kind"), selection: $repairMode) {
                    Text(t("Automatisch", "Automatic")).tag("auto")
                    Text(t("Gründlich", "Thorough")).tag("thorough")
                    Text(t("Schonend", "Gentle")).tag("gentle")
                }
                .pickerStyle(.segmented)
                Text(repairModeNote).font(.caption).foregroundStyle(.secondary)
                if there == nil, repairMode == "auto" && !HelperModel.vision.installed, let vision = flowModel(HelperModel.vision.id) {
                    ModelNeedView(model: vision, why: t("für „Automatisch“", "for \"Automatic\""), compact: true)
                }
            }
            .padding(.leading, 20)
        }
        Toggle(t("Einfärben", "Colorize"), isOn: $colorizeOn)
        if colorizeOn {
            Text(t("Übernommen wird nur die Farbe; Helligkeit und Detail bleiben die des Fotos.",
                   "Only the color is taken over; brightness and detail stay the photo's."))
                .font(.caption).foregroundStyle(.secondary).padding(.leading, 20)
        }
        let seedvr2 = there == nil ? state.helpers.first { $0.model == .sharpen }?.installed ?? false : remoteSharpener != nil
        Toggle(t("Schärfen und vergrößern (SeedVR2)", "Sharpen and enlarge (SeedVR2)"), isOn: $sharpenOn)
        if sharpenOn && !seedvr2, let model = there.map({ RemoteDraft.sharpenerMissing(on: $0.server) }) ?? flowModel(HelperModel.sharpen.id) {
            ModelNeedView(model: model, why: t("zum Schärfen", "for sharpening"), compact: true).padding(.leading, 20)
        } else if sharpenOn {
            VStack(alignment: .leading, spacing: 4) {
                Picker(t("Maßstab", "Scale"), selection: $sharpenScale) {
                    Text(t("1× (nur schärfen)", "1× (sharpen only)")).tag(1)
                    Text("2×").tag(2)
                    Text("4×").tag(4)
                }
                .pickerStyle(.segmented)
                if let size = pixelSize(photoID) {
                    let out = sharpenSize(size)
                    Text(t("Ergebnis \(out.width) × \(out.height) px. Nimmt Rauschen, Korn und Unschärfe heraus, repariert aber "
                           + "keine Kratzer.",
                           "Result \(out.width) × \(out.height) px. Removes noise, grain and blur, but does not repair scratches."))
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
            .padding(.leading, 20)
        }
        Text(t("Hinweise (optional, auf Englisch)", "Hints (optional)")).font(.subheadline.bold())
        TextEditor(text: $notes)
            .font(.body)
            .frame(minHeight: 60)
            .overlay(alignment: .topLeading) {
                if notes.isEmpty {
                    Text(verbatim: "his cap is white with dark navy stripes").foregroundStyle(.tertiary).padding(6).allowsHitTesting(false)
                }
            }
            .border(.quaternary)
        Text(t("Bekannte Farben nennen: gemessen 40 % weniger Farbabweichung beim Einfärben.",
               "Name known colors: measured 40% less color error when colorizing."))
            .font(.caption).foregroundStyle(.secondary)
    }

    /// Zielgröße beim Schärfen: Foto × Maßstab, höchstens `HelperModel.sharpenMaxPixels` (wie der Auftrag).
    private func sharpenSize(_ size: (width: Int, height: Int)) -> (width: Int, height: Int) {
        var w = size.width * sharpenScale, h = size.height * sharpenScale
        let limit = there == nil ? Double(HelperModel.sharpenMaxPixels) : 16e6
        if Double(w * h) > limit {
            let k = (limit / Double(w * h)).squareRoot()
            w = Int(Double(w) * k)
            h = Int(Double(h) * k)
        }
        return (w, h)
    }

    /// Wann welche Art (gemessen unter Windows an 21 Testfotos): nach der Art des Schadens, nicht nach der Menge.
    private var repairModeNote: String {
        switch repairMode {
        case "thorough":
            return t("Rechnet das ganze Foto neu: am besten bei flächiger Alterung (Wasserflecken, Craquelé, Korn, Ausbleichen). "
                     + "Gesichter können sich je Variante leicht ändern.",
                     "Redraws the whole photo: best for overall aging (water stains, craquelure, grain, fading). Faces may "
                     + "change slightly from variant to variant.")
        case "gentle":
            return t("Behält das Foto in voller Auflösung und setzt nur die Schäden ein: am besten bei einzelnen Kratzern, Staub, "
                     + "Rissen oder Schrift auf sonst gutem Foto. Wasserränder und Craquelé bleiben stehen.",
                     "Keeps the photo at full resolution and only replaces the damage: best for single scratches, dust, tears "
                     + "or writing on an otherwise good photo. Water rings and craquelure stay.")
        default:
            if there != nil {
                return t("Das Modell auf dem Server sieht sich das Foto vorher an: Schäden über das ganze Bild → gründlich, sonst schonend "
                         + "(bei 20 von 21 Testfotos die bessere Wahl).",
                         "The model on the server looks at the photo first: damage across the whole picture → thorough, otherwise gentle "
                         + "(the better choice on 20 of 21 test photos).")
            }
            if state.helpers.first(where: { $0.model == .vision })?.installed ?? false {
                return t("Qwen3.5 4B sieht sich das Foto vorher an: Schäden über das ganze Bild → gründlich, sonst schonend "
                         + "(bei 20 von 21 Testfotos die bessere Wahl, rund 20 s).",
                         "Qwen3.5 4B looks at the photo first: damage across the whole picture → thorough, otherwise gentle "
                         + "(the better choice on 20 of 21 test photos, about 20 s).")
            }
            return t("Braucht das Zusatzmodell Qwen3.5 4B (3 GB); ohne rechnet „Automatisch“ gründlich.",
                     "Needs the add-on Qwen3.5 4B (3 GB); without it, \"Automatic\" restores thoroughly.")
        }
    }

    // MARK: Bild erzeugen

    @ViewBuilder
    private var generateForm: some View {
        modelPicker

        Text(t("Prompt", "Prompt")).font(.subheadline.bold())
        TextEditor(text: $prompt)
            .font(.body)
            .frame(minHeight: 110)
            .focused($promptFocused)
            .overlay(alignment: .topLeading) {
                if prompt.isEmpty {
                    Text(placeholder).foregroundStyle(.tertiary).padding(6).allowsHitTesting(false)
                }
            }
            .border(.quaternary)
        Text(hint).font(.caption).foregroundStyle(.secondary)
        ExpandPromptRow(text: $prompt, target: .image, message: $message)
        if isFlux { loraSection }

        if takesImages {
        DisclosureGroup(isExpanded: $startOpen) {
            VStack(alignment: .leading, spacing: 8) {
                strip(single($startID))
                if let size = pixelSize(startID) {
                    let target = fixedSize.map { (label: "", w: $0, h: $0) } ?? sizes[min(sizeIndex, sizes.count - 1)]
                    let off = abs((Double(size.width) / Double(size.height)) / (Double(target.w) / Double(target.h)) - 1) > 0.02
                    // seit 0.5.8 mittig zugeschnitten statt gestreckt (ImageFiles.filled), wie unter Windows
                    Text("\(size.width) × \(size.height) px" + (off && !outpaintOn && maskID == nil && isFlux
                        ? " · " + t("wird mittig auf \(target.w) × \(target.h) zugeschnitten", "cropped to \(target.w) × \(target.h) around the center")
                        : ""))
                        .font(.caption.monospacedDigit()).foregroundStyle(.secondary)
                }
                if startID != nil && !isCoreML {
                    Toggle(t("Über den Rand hinaus erweitern (Outpainting)", "Extend beyond the edges (outpainting)"),
                           isOn: $outpaintOn)
                }
                if startID != nil && outpaintOn && !isCoreML {
                    outpaintFields
                } else if startID != nil {
                    NumSlider(label: t("Stärke", "Strength"), value: strength, range: 0.1...1, step: 0.05, reset: 0.5, disabled: maskID != nil, live: true) { strength = $0 }
                    Text(maskID != nil
                         ? t("Mit Maske: weiß wird neu gerechnet, schwarz bleibt unverändert.",
                             "With a mask: white is regenerated, black stays unchanged.")
                         : t("0,3 behutsam, 0,5 deutlich, 1,0 nur noch als Vorlage.",
                             "0.3 subtle, 0.5 clear, 1.0 uses it only as a reference."))
                        .font(.caption).foregroundStyle(.secondary)
                    if maskID == nil, maxReferences > 0 {
                        // Gesichtstausch (Nutzer 18.11.): Als Ausgangsbild bleibt die Bildaufteilung des Fotos; eine Person in
                        // einer neuen Szene geht nur über die Referenz (gemessen am Mac mini, notizen/mac.md)
                        HStack(alignment: .firstTextBaseline, spacing: 8) {
                            Text(t("Gesicht in eine neue Szene setzen? Das geht über „Referenzbilder“; als Ausgangsbild bleibt die Bildaufteilung des Fotos.",
                                   "Put a face into a new scene? That works through \"Reference images\"; as a start image the photo keeps its layout."))
                                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                            Button(t("Als Referenz für Gesichtstausch", "Use as reference for a face swap")) {
                                if let id = startID {
                                    referenceIDs.removeAll { $0 == id }
                                    referenceIDs.insert(id, at: 0)
                                    if referenceIDs.count > maxReferences { referenceIDs.removeLast(referenceIDs.count - maxReferences) }
                                }
                                startID = nil
                            }
                            .controlSize(.small)
                        }
                    }
                    if !isCoreML {
                        Text(t("Maske (optional, weiß = neu)", "Mask (optional, white = new)")).font(.caption.bold())
                        strip(single($maskID))
                    }
                }
            }
            .padding(.top, 4)
        } label: {
            Text(startID == nil ? t("Vorhandenes Bild überarbeiten oder erweitern", "Edit or extend an existing image")
                 : outpaintOn ? t("Bild erweitern", "Extend image") : t("Vorhandenes Bild überarbeiten", "Edit an existing image"))
                .font(.subheadline.bold())
        }
        }

        let used = cast?.ids.count ?? 0
        if !isCoreML, !extending {
            CastPickerView(model: state.activeModelID, limit: maxReferences, offset: 0, filling: startID != nil && maskID != nil,
                           name: { "the \(["first", "second", "third", "fourth"][min($0, 3)]) image" }, prompt: $prompt, use: { state.setActiveModel($0) })
        }

        if maxReferences > used {
            DisclosureGroup(isExpanded: $refsOpen) {
                VStack(alignment: .leading, spacing: 6) {
                    strip($referenceIDs, limit: maxReferences - used, allowNone: false).after(used)
                    Text(t("Im Prompt als „the first image“, „the second image“ ansprechen, in der Reihenfolge der Nummern. "
                           + "Mit einem Bild wird bearbeitet: sagen, was sich ändert und was gleich bleibt.",
                           "Refer to them in the prompt as \"the first image\", \"the second image\", in the order of the "
                           + "numbers. With one image you edit it: say what changes and what stays the same."))
                        .font(.caption).foregroundStyle(.secondary)
                    // Gesichtstausch (gemessen 18.11., notizen/mac.md): Ohne Geschlecht wurde aus einer Frau ein Mann; „keep …
                    // exactly as in the first image“ übernahm Pulli und Selfie-Ausschnitt des Fotos
                    Text(t("Gesichtstausch: sagen, wer es ist (Frau oder Mann, Alter, Haare), und die neue Szene beschreiben, z. B. "
                           + "„The woman from the first image, in her forties with curly red hair, now a pirate on the deck of a ship“. "
                           + "Mit „keep … exactly as in the first image“ bleiben Kleidung und Ausschnitt des Fotos.",
                           "Face swap: say who it is (woman or man, age, hair) and describe the new scene, e.g. "
                           + "\"The woman from the first image, in her forties with curly red hair, now a pirate on the deck of a ship\". "
                           + "With \"keep … exactly as in the first image\" the photo's clothes and framing stay."))
                        .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                }
                .padding(.top, 4)
            } label: {
                Text(referenceIDs.isEmpty
                     ? t("Referenzbilder (bis \(maxReferences - used))", "Reference images (up to \(maxReferences - used))")
                     : t("Referenzbilder, \(referenceIDs.count) gewählt", "Reference images, \(referenceIDs.count) chosen"))
                    .font(.subheadline.bold())
            }
        }
    }

    /// Ränder fürs Erweitern, mit Schnellwahl und Zielformat.
    @ViewBuilder
    private var outpaintFields: some View {
        let labels = [t("Links", "Left"), t("Oben", "Top"), t("Rechts", "Right"), t("Unten", "Bottom")]
        HStack {
            ForEach(0..<4, id: \.self) { i in
                VStack(alignment: .leading, spacing: 2) {
                    Text(labels[i]).font(.caption)
                    TextField("0", value: $edges[i], format: .number).frame(width: 64)
                }
            }
        }
        HStack {
            Button(t("↔ breiter", "↔ wider")) { edges = [256, 0, 256, 0] }
            Button(t("↕ höher", "↕ taller")) { edges = [0, 256, 0, 256] }
            Button(t("↓ nach unten", "↓ downwards")) { edges = [0, 0, 0, 384] }
            Button(t("rundum", "all around")) { edges = [128, 128, 128, 128] }
        }
        .controlSize(.small)
        if let source = pixelSize(startID) {
            let e = Outpaint.Edges(left: edges[0], top: edges[1], right: edges[2], bottom: edges[3])
            let size = Outpaint.size(width: source.width, height: source.height, e)
            Text(verbatim: "\(source.width) × \(source.height) → \(size.width) × \(size.height)").font(.callout.monospacedDigit())
        }
        Text(t("Das Bild bleibt, nur der neue Rand wird gemalt; das Format ergibt sich aus Bild und Rand. "
               + "Der Prompt beschreibt das ganze erweiterte Bild.",
               "The image stays; only the new border is painted, the size follows from image and border. "
               + "The prompt describes the whole extended picture."))
            .font(.caption).foregroundStyle(.secondary)
    }

    // MARK: Feineinstellung

    /// Schritte, Seed, CFG und Negativprompt unter einer Klappe; die Zeile sagt, was davon gesetzt ist
    @ViewBuilder
    private var fineSettings: some View {
        let seed = formMode == .speech ? speechSeed : seedText
        let defaultSteps = activeModel?.features["steps"] as? Int ?? 4
        let local = there == nil
        let set = [local && formMode == .generate && steps != defaultSteps ? t("\(steps) Schritte", "\(steps) steps") : "",
                   seed.trimmingCharacters(in: .whitespaces).isEmpty ? "" : "Seed \(seed)",
                   local && formMode == .generate && isCoreML && !negative.isEmpty ? t("Negativprompt", "negative prompt") : ""]
            .filter { !$0.isEmpty }
        DisclosureGroup(isExpanded: $fineOpen) {
            VStack(alignment: .leading, spacing: 8) {
                if !local, formMode == .generate || formMode == .video, let m = remoteModel {
                    RemoteFine(draft: remote, model: m, start: formMode == .video ? videoStartID : startID, refs: referenceIDs)
                } else if formMode == .generate {
                    Stepper(t("Schritte: \(steps)", "Steps: \(steps)"), value: $steps, in: 1...60)
                    if isCoreML {
                        Text(t("Negativer Prompt", "Negative prompt")).font(.caption.bold())
                        TextField("blurry, low quality, watermark, text", text: $negative)
                        NumSlider(label: "CFG", value: guidance, range: 1...12, step: 0.5, reset: 7.5, live: true) { guidance = $0 }
                    }
                }
                HStack {
                    Text("Seed")
                    if formMode == .speech {
                        TextField(t("zufällig", "random"), text: $speechSeed).frame(width: 160)
                    } else {
                        TextField(t("zufällig", "random"), text: $seedText).frame(width: 160)
                    }
                }
                if formMode == .video && local {
                    Text(t("LTX-Video rechnet fest mit 8 Schritten und 24 Bildern je Sekunde.", "LTX-Video always uses 8 steps and 24 frames per second."))
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
            .padding(.top, 4)
        } label: {
            (Text(t("Feineinstellung", "Advanced settings")).font(.subheadline.bold())
             + Text(set.isEmpty ? "" : " · " + set.joined(separator: ", ")).font(.caption).foregroundColor(.secondary))
        }
    }

    // MARK: Knopf unten (Bildschirm B)

    private var modeKey: String {
        switch formMode {
        case .generate: return "image"
        case .restore: return "restore"
        case .audio: return "audio"
        case .speech: return "speech"
        case .video: return "video"
        }
    }

    /// Was der große Knopf tut, in Worten (Konzept: „Ein Knopf nennt Aktion und Zeit“)
    private var actionLabel: String {
        if there?.mode == .image, let m = remoteModel, startID != nil {
            switch remote.work(for: m) {
            case .extend: return t("Bild erweitern", "Extend image")
            case .fill: return t("Fläche füllen", "Fill the area")
            case .rework: return t("Bild überarbeiten", "Rework image")
            case nil: break
            }
        }
        if there?.mode == .video, let m = remoteModel, remote.quality(m, remote.wayNow(m)) == "draft" { return t("Entwurf rechnen", "Render draft") }
        switch formMode {
        case .generate:
            if extending && there == nil { return t("Bild erweitern", "Extend image") }
            if there == nil && takesImages && startID != nil && !outpaintOn { return t("Bild überarbeiten", "Rework image") }
            return batch > 1 ? t("\(batch) Bilder erzeugen", "Create \(batch) images") : t("Bild erzeugen", "Create image")
        case .video: return t("Video erzeugen", "Create video")
        case .audio: return t("Ton erzeugen", "Create sound")
        case .speech: return t("Text sprechen", "Speak the text")
        case .restore: return t("Foto restaurieren", "Restore photo")
        }
    }

    /// „das nächste Bild“ für den Hinweis unter den Phasen
    private var nextWord: String {
        switch formMode {
        case .generate: return t("das nächste Bild", "the next image")
        case .video: return t("das nächste Video", "the next video")
        case .audio: return t("der nächste Ton", "the next sound")
        case .speech: return t("der nächste Satz", "the next line")
        case .restore: return t("das nächste Foto", "the next photo")
        }
    }

    /// Das Modell, mit dem der Knopf rechnet (für Chip, „Modell lädt“ und „fehlt“)
    private var mainModelID: String? {
        if there != nil { return formMode == .restore && !(repairOn || colorizeOn) ? remoteSharpener?.id : remoteModel?.id }
        switch formMode {
        case .generate: return state.activeModelID
        case .video: return state.videoInstalled ? videoSpec.id : VideoCatalog.recommended.id
        case .audio: return AudioCatalog.id
        case .speech: return SpeechCatalog.id
        case .restore: return repairOn || colorizeOn ? (Models.expansionModel?.id ?? ModelCatalog.recommended.id) : HelperModel.sharpen.id
        }
    }

    /// Fehlt das Modell des Knopfs? Dann steht es mit Größe und Lizenz über dem Knopf (geladen wird erst nach dem Klick)
    private var need: FlowModel? {
        if let there {
            if there.mode == .restore, !(repairOn || colorizeOn) { return nil }  // SeedVR2 steht schon oben
            return remoteModel == nil ? RemoteDraft.missing(there.mode, on: there.server) : nil
        }
        switch formMode {
        case .generate:
            guard let m = activeModel, !m.installed else { return nil }
            return flowModel(m.id)
        case .video: return state.videoInstalled ? nil : flowModel(VideoCatalog.recommended.id)
        case .audio: return state.audioInstalled ? nil : flowModel(AudioCatalog.id)
        case .speech: return state.speechInstalled ? nil : flowModel(SpeechCatalog.id)
        case .restore:
            if (repairOn || colorizeOn) && Models.expansionModel == nil { return flowModel(ModelCatalog.recommended.id) }
            return nil
        }
    }

    /// Warum der Knopf (noch) nicht geht; leer = er geht
    private var blocked: String {
        if there != nil, let m = remoteModel, formMode == .generate || formMode == .video {
            return remote.blocked(m, prompt: formMode == .video ? videoPrompt : prompt, start: formMode == .video ? videoStartID : startID, masked: maskID != nil)
        }
        switch formMode {
        case .generate:
            return prompt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && !extending
                ? t("Erst einen Prompt schreiben", "Write a prompt first") : ""
        case .video:
            if videoPrompt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty { return t("Erst einen Prompt schreiben", "Write a prompt first") }
            if videoWay == "start" && (videoStartID == nil || !startImageUsable) { return t("Erst ein Startbild wählen", "Choose a start image first") }
            return ""
        case .audio:
            return audioPrompt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? t("Erst den Klang beschreiben", "Describe the sound first") : ""
        case .speech:
            if speechText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty { return t("Erst den Text schreiben", "Write the text first") }
            guard speechFromRecording && speechRecordingID == nil else { return "" }
            return speechWay == "record" ? t("Erst die Stimme aufnehmen", "Record the voice first") : t("Erst eine Aufnahme wählen", "Choose a recording first")
        case .restore:
            if photoID == nil { return t("Erst ein Foto wählen", "Choose a photo first") }
            if !(repairOn || colorizeOn || sharpenOn) { return t("Mindestens einen Schritt wählen", "Choose at least one step") }
            if sharpenOn && (there == nil ? !HelperModel.sharpen.installed : remoteSharpener == nil) { return t("Erst SeedVR2 laden (oben)", "Download SeedVR2 first (above)") }
            return ""
        }
    }

    private var currentJob: JobRecord? { state.generateJobID.flatMap { id in state.jobs.first { $0.id == id } } }

    /// Der eigene Auftrag läuft noch (dann zeigt der Knopf die Restzeit)
    private var busyJob: JobRecord? { currentJob.flatMap { FlowJobs.isActive($0) ? $0 : nil } }

    /// Chip mit Zustand: „FLUX.2 Klein 4B · bereit“, „· lädt 42 %“, „· fehlt“
    private func modelChip(_ id: String?) -> some View {
        let m = flowModel(id)
        let dl = id.flatMap { mid in state.jobs.first { $0.downloadModelID == mid && !$0.isFinished } }
        let text: String
        let tone: FlowTone
        if let dl {
            text = (m?.short ?? "") + " · " + (dl.status == "queued" ? t("wartet auf den Download", "waiting to download")
                                               : t("lädt \(Int((dl.progress * 100).rounded())) %", "downloading \(Int((dl.progress * 100).rounded())) %"))
            tone = .info
        } else if let m, !m.installed {
            text = m.short + " · " + t("fehlt", "missing")
            tone = .warn
        } else {
            text = (m?.short ?? "") + " · " + t("bereit", "ready")
            tone = .ok
        }
        return FlowChip(text: text, tone: tone).help(m?.name ?? "")
    }

    /// Chip mit Auswahl („768 × 512 ▾“): sichtbar der kurze Text, die Liste zeigt die vollen Namen
    private func chipMenu<Content: View>(_ text: String, help: String = "", @ViewBuilder _ content: () -> Content) -> some View {
        // Das Menü zeichnet seine Beschriftung selbst (nur Text): den Rand des Chips deshalb außen herum
        Menu { content() } label: { Text(text + " ▾") }
            .menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize()
            .font(.caption.weight(.medium))
            .padding(.horizontal, 7).padding(.vertical, 2)
            .overlay(Capsule().stroke(Color.secondary.opacity(0.45)))
            .help(help)
    }

    @ViewBuilder
    private var chipRow: some View {
        FlowWrap(spacing: 6) {
            if there != nil, let m = remoteModel, formMode == .generate || formMode == .video {
                remoteChips(m)
            } else {
            switch formMode {
            case .restore:
                if repairOn || colorizeOn { modelChip(there == nil ? Models.expansionModel?.id ?? ModelCatalog.recommended.id : remoteModel?.id) }
                if sharpenOn, there == nil || remoteSharpener != nil { modelChip(there == nil ? HelperModel.sharpen.id : remoteSharpener?.id) }
                if there != nil { RemoteTag(name: there?.server.name) }
                if repairOn || colorizeOn {
                    chipMenu(batch == 1 ? t("1 Variante", "1 variant") : t("\(min(4, batch)) Varianten", "\(min(4, batch)) variants")) {
                        ForEach(1...4, id: \.self) { n in Button(n == 1 ? t("1 Variante", "1 variant") : t("\(n) Varianten", "\(n) variants")) { batch = n } }
                    }
                }
            case .generate:
                modelChip(state.activeModelID)
                if extending, let source = pixelSize(startID) {
                    let size = Outpaint.size(width: source.width, height: source.height,
                                             Outpaint.Edges(left: edges[0], top: edges[1], right: edges[2], bottom: edges[3]))
                    FlowChip(text: "\(size.width) × \(size.height)").help(t("Beim Erweitern ergibt sich das Format aus Bild und Rand",
                                                                           "When extending, the size follows from image and border"))
                } else if let fixed = fixedSize {
                    FlowChip(text: "\(fixed) × \(fixed)").help(t("fest bei diesem Modell", "fixed for this model"))
                } else {
                    let s = sizes[min(sizeIndex, sizes.count - 1)]
                    chipMenu("\(s.w) × \(s.h)", help: t("Stehende Figuren im Hochformat — im Quadrat fehlen ihnen oft die Beine.",
                                                       "Standing figures in portrait format — in a square they often lose their legs.")) {
                        ForEach(sizes.indices, id: \.self) { i in Button(sizes[i].label) { sizeIndex = i } }
                    }
                }
                chipMenu(batch == 1 ? t("1 Bild", "1 image") : t("\(batch) Bilder", "\(batch) images")) {
                    ForEach(1...4, id: \.self) { n in Button(n == 1 ? t("1 Bild", "1 image") : t("\(n) Bilder", "\(n) images")) { batch = n } }
                }
            case .audio:
                modelChip(there == nil ? AudioCatalog.id : remoteModel?.id)
                if there != nil { RemoteTag(name: there?.server.name) }
                FlowChip(text: "\(Int(audioSeconds)) s")
            case .speech:
                modelChip(SpeechCatalog.id)
            case .video:
                modelChip(mainModelID)
                chipMenu("\(videoSize.w) × \(videoSize.h)") {
                    ForEach(videoSizes.indices, id: \.self) { i in Button(videoSizes[i].label) { videoSizeIndex = i } }
                }
                chipMenu(String(format: t("%.0f s", "%.0f s"), Double(videoFrames - 1) / Double(VideoCatalog.fps))) {
                    ForEach(videoFrameChoices, id: \.self) { f in
                        Button(String(format: t("%.0f s (%d Bilder)", "%.0f s (%d frames)"), Double(f - 1) / Double(VideoCatalog.fps), f)) { videoFrames = f }
                    }
                }
            }
            }
        }
    }

    /// Modell, Format, Anzahl oder Länge für den Server
    @ViewBuilder private func remoteChips(_ m: FlowModel) -> some View {
        FlowChip(text: m.short, tone: .ok).help(m.name)
        RemoteTag(name: there?.server.name)
        let s = remote.size(m)
        if m.kind == "image", remote.extending(m, start: startID), let src = pixelSize(startID) {
            FlowChip(text: "\(src.width + remote.edges[0] + remote.edges[2]) × \(src.height + remote.edges[1] + remote.edges[3])")
                .help(t("Beim Erweitern ergibt sich das Format aus Bild und Rand", "When extending, the size follows from image and border"))
        } else {
            chipMenu("\(s.w) × \(s.h)") { ForEach(remote.choices(m)) { c in Button(c.label) { remote.sizes[m.id] = c.size } } }
        }
        if m.kind == "image" {
            chipMenu(batch == 1 ? t("1 Bild", "1 image") : t("\(batch) Bilder", "\(batch) images")) {
                ForEach(1...4, id: \.self) { n in Button(n == 1 ? t("1 Bild", "1 image") : t("\(n) Bilder", "\(n) images")) { batch = n } }
            }
        } else {
            remoteLength(m)
        }
    }

    @ViewBuilder private func remoteLength(_ m: FlowModel) -> some View {
        let way = remote.wayNow(m)
        if m.features.truthy("audio_input"), way.rules.sound, remote.soundID != nil {
            FlowChip(text: remote.soundSeconds.map { t("Länge wie der Ton, \(FlowFormat.num($0, 1)) s", "Length as the sound, \(FlowFormat.num($0, 1)) s") } ?? t("Länge wie der Ton", "Length as the sound"))
                .help(t("Mit vorgegebenem Ton bestimmt der Ton die Länge.", "With a given sound, the sound sets the length."))
        } else if m.family == "ltx25", remote.auto, way.rules.auto {
            FlowChip(text: t("Länge automatisch", "Automatic length"))
        } else if !m.features.truthy("needs_sound") {
            let most = Int(RemoteDraft.longest(m).rounded(.down)), now = remote.length(m)
            chipMenu("\(FlowFormat.num(now, now == now.rounded() ? 0 : 1)) s",
                     help: way == .extend ? t("Gilt für das neue Stück", "Applies to the new part") : way == .layout ? t("Höchstens so lang wie das Layout", "At most as long as the layout") : "") {
                ForEach(Array(1...max(1, most)), id: \.self) { n in
                    Button(t("\(n) s (\(RemoteDraft.frames(m, seconds: Double(n))) Bilder)", "\(n) s (\(RemoteDraft.frames(m, seconds: Double(n))) frames)")) { remote.seconds[m.id] = Double(n) }
                }
            }
        }
    }

    /// Klebt unten an der linken Spalte: Chips, fehlendes Modell, großer Knopf mit Aktion und Zeit
    private var submitBar: some View {
        VStack(alignment: .leading, spacing: 8) {
            chipRow
            if let need {
                let alt: FlowModel? = there != nil ? hereInstead : formMode == .generate
                    ? state.flowModels.first { $0.kind == "image" && $0.installed && $0.recommended } ?? state.flowModels.first { $0.kind == "image" && $0.installed }
                    : nil
                ModelNeedView(model: need, why: needWhy, alternative: alt, onUseAlternative: alt.map { a in { useInstead(a) } })
            }
            EverySecond(on: busyJob != nil) { now in
                let left = busyJob.map { FlowFormat.left(flow.remaining($0, expected: run?.job == $0.id ? run?.expected : nil, now: now)) }
                FlowBigButton(label: busyJob != nil ? t("Läuft …", "Running …") : actionLabel,
                              eta: left ?? FlowFormat.eta(mainEstimate?.total),
                              disabled: busyJob != nil || need != nil || !blocked.isEmpty || submitting,
                              help: [blocked, FlowFormat.source(mainEstimate), "⌘↩"].filter { !$0.isEmpty }.joined(separator: " · ")) {
                    Task { await submitCurrent() }
                }
                .keyboardShortcut(.return, modifiers: .command)
            }
            if !blocked.isEmpty && need == nil && busyJob == nil {
                Text(blocked).font(.caption).foregroundStyle(.secondary)
            }
        }
        .padding(12)
        .background(Color.secondary.opacity(0.05))
    }

    /// Fehlt auf dem Server das Modell, liegt aber hier eins: Diese Aufgabe kann auch dieser Mac rechnen
    private var hereInstead: FlowModel? {
        switch formMode {
        case .generate: return activeModel?.installed == true ? flowModel(state.activeModelID) : nil
        case .video: return state.videoInstalled ? flowModel(videoSpec.id) : nil
        case .restore: return Models.expansionModel.flatMap { flowModel($0.id) }
        default: return nil
        }
    }

    private func useInstead(_ m: FlowModel) {
        if let there { remote.here.insert(there.mode) } else { state.setActiveModel(m.id) }
    }

    private var needWhy: String {
        switch formMode {
        case .generate: return t("für Bilder", "for images")
        case .video: return t("für Video", "for video")
        case .audio: return t("für Musik und Geräusche", "for music and sound effects")
        case .speech: return t("für die Sprecherstimme", "for the narrator voice")
        case .restore: return t("zum Restaurieren", "for restoring")
        }
    }

    // MARK: Aufträge

    /// Der Auftrag, den der große Knopf abschickt: Art und genau seine Angaben (dieselben gehen in die Schätzung)
    private func plan() -> (kind: String, body: [String: JSONValue])? {
        if there != nil {
            if formMode == .restore { return restoreBody().map { ("restore", $0) } }
            guard let m = remoteModel else { return nil }
            switch formMode {
            case .generate:
                let found = cast
                var body = remote.imageBody(m, prompt: prompt, seed: seedText, count: batch, start: startID, mask: maskID, refs: withCast(found))
                addCast(found, &body, most: 8)
                return ("txt2img", body)
            case .video: return ("txt2video", remote.videoBody(m, prompt: videoPrompt, seed: seedText, start: videoStartID))
            default: return ("txt2audio", remote.soundBody(m, prompt: audioPrompt, seed: seedText, seconds: audioSeconds))
            }
        }
        switch formMode {
        case .generate: return imageBody().map { ("txt2img", $0) }
        case .video: return ("txt2video", videoBody())
        case .audio: return ("txt2audio", audioBody())
        case .speech: return speechBody().map { ("tts", $0) }
        case .restore: return restoreBody().map { ("restore", $0) }
        }
    }

    /// Neu schätzen, wenn sich Art, Modell, Format, Länge, Weg oder Schalter ändern; Texte nicht (Stimme: die Länge)
    private var estimateKey: String {
        guard let p = plan() else { return "none|\(modeKey)" }
        var body = p.body
        for key in ["prompt", "negative_prompt", "voice", "voice_text", "notes"] { body[key] = nil }
        if let text = body["text"]?.stringValue { body["text"] = .int(text.count / 20) }
        return p.kind + "|" + (String(data: JSON.data(JSONValue.object(body).any), encoding: .utf8) ?? "")
            + "|\(state.flowModels.count)|\(state.jobs.filter { $0.isFinished }.count)|\(there?.server.id ?? "")"
    }

    private func imageBody() -> [String: JSONValue]? {
        let size = fixedSize.map { (label: "", w: $0, h: $0) } ?? sizes[min(sizeIndex, sizes.count - 1)]
        let text = prompt.trimmingCharacters(in: .whitespacesAndNewlines)
        // Ausgangsbild nur, wenn das Modell es nimmt; Erweitern nur mit Ausgangsbild (seit 0.5.9: Mit Z-Image war über
        // Vorschau oder Kontextmenü eins gewählt, die Box aber ausgeblendet, und jeder Auftrag scheiterte; ein Schalter
        // „Erweitern“, der nach dem Abwählen des Ausgangsbilds an blieb, verwarf still die Referenzbilder)
        let start = takesImages ? startID : nil
        let extending = start != nil && outpaintOn && !isCoreML && edges.contains { $0 > 0 }
        guard !text.isEmpty || extending else { return nil }
        var body: [String: JSONValue] = [
            // Nur erweitern ohne eigenen Text: der Ersatz-Prompt beschreibt die fortgesetzte Szene
            "prompt": .string(text.isEmpty && extending ? Self.extendPrompt : text),
            "width": .int(size.w), "height": .int(size.h),
            "steps": .int(steps), "batch_size": .int(batch),
            "model_id": .string(state.activeModelID),
        ]
        if let seed = Int(seedText.trimmingCharacters(in: .whitespaces)) { body["seed"] = .int(seed) }
        if isCoreML {
            body["negative_prompt"] = .string(negative)
            body["cfg"] = .double(guidance)
        }
        if let start, extending {
            body["image_asset_id"] = .string(start)
            body["outpaint"] = .array(edges.map { .int(max(0, min(Outpaint.maxEdge, $0))) })
        } else if let start {
            body["image_asset_id"] = .string(start)
            body["denoise"] = .double(maskID != nil ? 1.0 : strength)
            if let maskID, !isCoreML { body["mask_asset_id"] = .string(maskID) }
        }
        let found = extending ? nil : cast, refs = withCast(found)
        if !refs.isEmpty && !extending && maxReferences > 0 {
            body["reference_asset_ids"] = .array(refs.prefix(maxReferences).map { .string($0) })
        }
        let installedLoRAs = Set(state.loras.filter(\.installed).map(\.id))
        let chosen = loraChoices.filter { installedLoRAs.contains($0.key) }.sorted { $0.key < $1.key }
        if isFlux && !chosen.isEmpty {
            body["loras"] = .array(chosen.map { .object(["model_id": .string($0.key), "strength": .double($0.value)]) })
        }
        if isFlux { addCast(found, &body, most: 3) }
        return body
    }

    private func videoBody() -> [String: JSONValue] {
        var body: [String: JSONValue] = [
            "prompt": .string(videoPrompt.trimmingCharacters(in: .whitespacesAndNewlines)),
            "width": .int(videoSize.w), "height": .int(videoSize.h), "frames": .int(videoFrames),
            "fps": .int(VideoCatalog.fps), "model_id": .string(videoModel.id),
        ]
        if videoWay == "start", let start = videoStartID, startImageUsable { body["image_asset_id"] = .string(start) }
        if let seed = Int(seedText.trimmingCharacters(in: .whitespaces)) { body["seed"] = .int(seed) }
        return body
    }

    private func audioBody() -> [String: JSONValue] {
        var body: [String: JSONValue] = [
            "prompt": .string(audioPrompt.trimmingCharacters(in: .whitespacesAndNewlines)),
            "seconds": .double(audioSeconds), "model_id": .string(AudioCatalog.id),
        ]
        if let seed = Int(seedText.trimmingCharacters(in: .whitespaces)) { body["seed"] = .int(seed) }
        return body
    }

    private func speechBody() -> [String: JSONValue]? {
        let text = speechText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return nil }
        var body: [String: JSONValue] = ["text": .string(text), "language": .string(speechLanguage), "model_id": .string(SpeechCatalog.id)]
        if speechFromRecording, let id = speechRecordingID {
            body["voice_asset_id"] = .string(id)
            body["voice_text"] = .string(speechVoiceText)
            if speechAccent == "remove" { body["accent"] = .string("remove") }
        } else {
            body["voice"] = .string(speechVoice)
        }
        if let seed = Int(speechSeed.trimmingCharacters(in: .whitespaces)) { body["seed"] = .int(seed) }
        return body
    }

    private func restoreBody() -> [String: JSONValue]? {
        guard let photoID else { return nil }
        var body: [String: JSONValue] = [
            "image_asset_id": .string(photoID),
            "repair": .bool(repairOn), "repair_mode": .string(repairMode), "colorize": .bool(colorizeOn),
            "sharpen": .bool(sharpenOn), "scale": .int(sharpenScale),
            "notes": .string(notes.trimmingCharacters(in: .whitespacesAndNewlines)), "batch_size": .int(batch),
        ]
        if let seed = Int(seedText.trimmingCharacters(in: .whitespaces)) { body["seed"] = .int(seed) }
        if there != nil {
            if let m = remoteModel { body["model_id"] = .string(m.id) }
            if sharpenOn, let m = remoteSharpener { body["upscale_model_id"] = .string(m.id) }
        }
        return body
    }

    /// Einen Auftrag nach Art abschicken (großer Knopf und nächste Schritte), mit denselben Prüfungen wie die API
    private func send(_ kind: String, _ body: [String: JSONValue], server: String? = nil) async throws -> JobRecord {
        if let server { return try await RemoteRoutes.generate(server, RemoteDraft.path(kind), body) }
        switch kind {
        case "txt2video": return await JobQueue.shared.submitVideo(try VideoJobRequest.parse(.object(body)))
        case "txt2audio": return await JobQueue.shared.submitAudio(try AudioJobRequest.parse(.object(body)))
        case "tts": return await JobQueue.shared.submitSpeech(try SpeechJobRequest.parse(.object(body)))
        case "restore": return await JobQueue.shared.submitRestore(try RestoreJobRequest.parse(.object(body)))
        case "face_fix": return await JobQueue.shared.submitFaceFix(try FaceFixJobRequest.parse(.object(body)))
        default: return await JobQueue.shared.submit(try ImageJobRequest.parse(.object(body)))
        }
    }

    private func submitCurrent() async {
        guard !submitting else { return }
        submitting = true
        defer { submitting = false }
        message = nil
        pruneSelection()
        guard let p = plan() else { return }
        var body = p.body
        if there?.mode == .image, body["mask_asset_id"] != nil, !remote.rects.isEmpty, let start = startID {
            do { body["mask_asset_id"] = .string(try await remote.makeMask(start)) } catch {
                message = RemoteText.message(error)
                return
            }
        }
        await launch(p.kind, body, title: actionLabel, modelID: mainModelID, estimate: mainEstimate, next: nextWord, server: there?.server)
    }

    /// Abschicken und rechts mit Phasen zeigen
    private func launch(_ kind: String, _ body: [String: JSONValue], title: String, modelID: String?, estimate: JobEstimate?,
                        next: String, server: RemoteServer? = nil) async {
        do {
            let job = try await send(kind, body, server: server?.id)
            FlowJobs.shared.note(job.id, estimate)
            let m = flowModel(modelID)
            run = RunInfo(job: job.id, title: title, model: m.map { m in server.map { t("\(m.short) auf \($0.name)", "\(m.short) on \($0.name)") } ?? "\(m.short), \(FlowFormat.gb(m.sizeGB))" },
                          expected: estimate?.seconds, next: next)
            state.generateJobID = job.id
            await state.refresh()
        } catch {
            message = (error as? LocalizedError)?.errorDescription ?? String(describing: error)
        }
    }

    // MARK: Bilder hochladen und löschen

    /// Dateien als Uploads ablegen (wie POST /api/upload); gibt die neuen Asset-IDs zurück.
    private func uploadFiles(_ urls: [URL]) async -> [String] {
        message = nil
        var ids: [String] = []
        for url in urls {
            do {
                let data = try Data(contentsOf: url)
                _ = try ImageFiles.load(data)
                ids.append(try await AssetStore.shared.addUpload(data: data, originalName: url.lastPathComponent).id)
            } catch {
                message = t("„\(url.lastPathComponent)“ ist kein lesbares Bild.", "\"\(url.lastPathComponent)\" is not a readable image.")
            }
        }
        await state.refresh()
        return ids
    }

    /// Ein Bild aus der Auswahl löschen (auch aus dem Verlauf, wie „Dieses Quellbild löschen“ unter Windows).
    private func removeAsset(_ asset: AssetRecord) {
        let id = asset.id
        Task {
            // Liegt es als Clip im Schnitt eines Projekts, bleibt es (und bleibt gewählt), seit 0.5.9
            if let notice = await AssetDeletion.deleteWithNotice(id) {
                message = notice
                return
            }
            if startID == id { startID = nil }
            if maskID == id { maskID = nil }
            if photoID == id { photoID = nil }
            if videoStartID == id { videoStartID = nil }
            if speechRecordingID == id { speechRecordingID = nil }  // seit 1.8.2 auch die Stimmaufnahme
            referenceIDs.removeAll { $0 == id }
            await state.refresh()
            remote.prune()
        }
    }

    /// Gelöschte Bilder abwählen (seit 0.5.9): Im Verlauf oder Studio gelöscht, blieb die ID gewählt, die Überschrift
    /// sagte „1 gewählt“, und der Auftrag scheiterte mit „nicht gefunden“.
    private func pruneSelection() {
        func exists(_ id: String) -> Bool { AssetSnapshot.shared.get(id) != nil }
        if let id = startID, !exists(id) { startID = nil }
        if let id = maskID, !exists(id) { maskID = nil }
        if let id = photoID, !exists(id) { photoID = nil }
        if let id = videoStartID, !exists(id) { videoStartID = nil }
        // seit 1.8.2 auch die Stimmaufnahme: sonst blieb sie gewählt (sogar über Neustarts), und der Auftrag scheiterte erst
        // in der Warteschlange mit „Aufnahme nicht gefunden“
        if let id = speechRecordingID, !exists(id) { speechRecordingID = nil }
        referenceIDs.removeAll { !exists($0) }
        remote.prune()
    }

    // MARK: Ergebnisse (Bildschirm C)

    private var jobAssets: [AssetRecord] {
        guard let job = currentJob else { return [] }
        let ids = Set(job.assetIDs)
        return (state.images + state.audios + state.videos).filter { $0.jobID == job.id || ids.contains($0.id) }
    }

    /// Mit welchem Ergebnis es weitergeht (mehrere Bilder: „weiter damit“), Vorgabe das erste
    private var picked: AssetRecord? {
        let list = jobAssets
        return list.first { $0.id == pickedID } ?? list.first
    }

    private var results: some View {
        VStack(alignment: .leading, spacing: 10) {
            if let job = busyJob {
                VStack(alignment: .leading, spacing: 8) {
                    HStack {
                        FlowLabel(text: run?.job == job.id ? run!.title : t("Auftrag", "Job"))
                        Spacer()
                        Button(t("Abbrechen", "Cancel")) { Task { _ = try? await JobQueue.shared.cancel(job.id) } }
                            .controlSize(.small)
                    }
                    JobPhasesView(job: job, modelName: run?.job == job.id ? run?.model : nil,
                                  expected: run?.job == job.id ? run?.expected : nil,
                                  next: run?.job == job.id ? run?.next : nil)
                }
                .padding(12)
                .background(Color.secondary.opacity(0.06), in: RoundedRectangle(cornerRadius: 10))
            }
            if let job = currentJob, job.status == "error", let error = job.error {
                Text(error).foregroundStyle(.red).textSelection(.enabled)
            }
            if let job = currentJob, job.status == "cancelled" {
                Text(t("Abgebrochen.", "Cancelled.")).foregroundStyle(.secondary)
            }
            let list = jobAssets
            if !list.isEmpty, let job = currentJob {
                ScrollView {
                    VStack(alignment: .leading, spacing: 12) {
                        resultHead(job, list)
                        LazyVGrid(columns: [GridItem(.adaptive(minimum: 260), spacing: 10)], spacing: 10) {
                            ForEach(list.filter { $0.kind == "audio" }) { asset in AudioRow(asset: asset) }
                            ForEach(list.filter { $0.kind == "video" }) { asset in VideoRow(asset: asset) }
                            ForEach(list.filter { $0.kind == "image" || $0.kind == "upload" }) { asset in imageCard(asset, many: list.count > 1) }
                        }
                        if !FlowJobs.isActive(job) { nextSteps }
                    }
                }
            } else if currentJob == nil {
                Spacer()
                Text(t("Ergebnisse erscheinen hier.", "Results appear here.")).foregroundStyle(.secondary).frame(maxWidth: .infinity)
                Spacer()
            }
            Spacer(minLength: 0)
        }
        .padding(14)
    }

    /// Kopf über dem Ergebnis: „Fertig nach 3:38“, Modell · Größe, Seed genau zum Kopieren (Konzept, Bildschirm C)
    private func resultHead(_ job: JobRecord, _ list: [AssetRecord]) -> some View {
        let first = picked ?? list[0], many = list.count > 1
        let took = job.finishedAt.map { $0 - job.createdAt }
        let modelName = flowModel(first.modelID)?.short ?? (first.meta["model_name"]?.stringValue ?? first.modelID)
            .replacingOccurrences(of: #"\s*\([^)]*\)\s*$"#, with: "", options: .regularExpression)
        let w = first.meta["width"]?.intValue, h = first.meta["height"]?.intValue
        let size = w != nil && h != nil ? "\(w!) × \(h!)"
            : first.meta["seconds"]?.doubleValue.map { formatDecimal($0, digits: 1) + " s" } ?? ""
        let seeds = Array(Set(list.compactMap { $0.meta["seed"]?.intValue }))
        return VStack(alignment: .leading, spacing: 4) {
            Text(took.map { t("Fertig nach \(FlowFormat.clock($0))", "Done after \(FlowFormat.clock($0))") } ?? t("Fertig", "Done"))
                .font(.headline)
            HStack(spacing: 6) {
                Text([modelName, size, list.count > 1 ? t("\(list.count) Ergebnisse", "\(list.count) results") : ""]
                    .filter { !$0.isEmpty }.joined(separator: " · "))
                    .font(.caption).foregroundStyle(.secondary)
                RemoteTag(name: first.meta["remote_server"]?.stringValue)
                CompareButton(assets: list, chosen: { many ? [picked?.id].compactMap { $0 } : [] }, chooseLabel: t("Weiter damit", "Continue with this"),
                              choose: many ? { id in pickedID = id } : nil)
                    .controlSize(.small)
            }
            if seeds.count == 1 { SeedCopyView(seed: String(seeds[0])) }
        }
    }

    private func imageCard(_ asset: AssetRecord, many: Bool) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            AssetThumbnail(asset: asset, maxSide: 720)
                .contentShape(Rectangle())
                .onTapGesture(count: 2) { AssetActions.openWithDefaultApp(asset) }
                .onTapGesture { preview = asset }
                .help(AssetActions.help(click: t("Klick: große Vorschau", "Click: large preview")))
                .overlay(RoundedRectangle(cornerRadius: 6).stroke(many && picked?.id == asset.id ? Color.green : .clear, lineWidth: 2))
            HStack(spacing: 6) {
                Text(details(asset)).font(.caption).foregroundStyle(.secondary)
                Spacer()
                // Mehrere Bilder: Mit welchem es weitergeht, wählt man hier (Vorgabe das erste)
                if many {
                    Button(picked?.id == asset.id ? t("✓ weiter damit", "✓ continue with this") : t("weiter damit", "continue with this")) {
                        pickedID = asset.id
                        nextNeed = nil
                        tools.open = nil
                    }
                    .controlSize(.small)
                }
            }
        }
        .contextMenu {
            Button(t("Große Vorschau", "Large preview")) { preview = asset }
            if takesImages {
                Button(t("Als Ausgangsbild verwenden", "Use as start image")) {
                    formMode = .generate
                    startID = asset.id
                }
            }
            AssetMenuItems(asset: asset)
        }
    }

    private func details(_ asset: AssetRecord) -> String {
        var parts: [String] = []
        if let seed = asset.meta["seed"]?.intValue, Set(jobAssets.compactMap { $0.meta["seed"]?.intValue }).count > 1 { parts.append("Seed \(seed)") }
        if let s = asset.meta["duration_s"]?.doubleValue { parts.append("\(FlowFormat.num(s, 1)) s") }
        if let mb = asset.meta["peak_memory_mb"]?.intValue { parts.append(t("\(mb) MB Spitze", "\(mb) MB peak")) }
        return parts.joined(separator: " · ")
    }

    // MARK: Nächste Schritte (Bildschirm C: „Jedes Ergebnis führt weiter“)

    private var nextKey: String { "\(currentJob?.id ?? "")|\(currentJob?.status ?? "")|\(picked?.id ?? "")|\(state.flowModels.count)" }

    /// Das Videoformat, in das ein Bild erweitert wird: das gewählte Format unter „Video“
    private var outTarget: (w: Int, h: Int) { (videoSize.w, videoSize.h) }

    /// Rand fürs Erweitern auf ein Seitenverhältnis (links, oben, rechts, unten), auf 8 px gerundet; nil, wenn das Bild
    /// schon passt oder das Ergebnis die Grenzen sprengt (je Seite 1024, zusammen 2048)
    private func padToAspect(_ w: Int, _ h: Int, _ aspect: Double, limit: Int = 2048) -> [Int]? {
        guard w > 0, h > 0, abs(log(Double(w) / Double(h) / aspect)) > 0.03 else { return nil }
        var pad: [Int]
        if Double(w) / Double(h) < aspect {
            let add = Int((Double(h) * aspect / 16).rounded()) * 16 - w
            let left = Int((Double(add) / 2 / 8).rounded()) * 8
            pad = [left, 0, max(0, add - left), 0]
        } else {
            let add = Int((Double(w) / aspect / 16).rounded()) * 16 - h
            let top = Int((Double(add) / 2 / 8).rounded()) * 8
            pad = [0, top, 0, max(0, add - top)]
        }
        guard pad.max()! <= Outpaint.maxEdge, w + pad[0] + pad[2] <= limit, h + pad[1] + pad[3] <= limit else { return nil }
        return pad
    }

    private var fluxID: String? { (ModelCatalog.status(ModelCatalog.recommended).installed ? ModelCatalog.recommended : Models.expansionModel)?.id }

    /// Auftrag eines nächsten Schritts; mit `server` rechnet er dort
    private struct Next {
        var kind: String
        var body: [String: JSONValue]
        var server: RemoteServer?
        var model: FlowModel?
    }

    /// Der gewählte Server mit seinen Modellen für Video und Bearbeiten
    private var nextServer: (server: RemoteServer, video: FlowModel?, edit: FlowModel?)? {
        guard let s = center.active?.server, s.ready else { return nil }
        return (s, remote.model(.video, on: s.id, state.flowModels), remote.model(.restore, on: s.id, state.flowModels))
    }

    private func nextPlans(_ a: AssetRecord, _ job: JobRecord) -> [String: Next] {
        var out = localPlans(a, job).mapValues { Next(kind: $0.kind, body: $0.body) }
        if let r = job.remote {  // dieselben Angaben noch einmal, dort wo das Ergebnis entstand
            out["variants"] = nil
            out["final"] = nil
            let s = RemoteStore.shared.servers.first { $0.id == r.server && $0.ready }
            if let s, var body = r.body.objectValue, ["/api/generate/image", "/api/image/restore", "/api/generate/audio"].contains(r.path) {
                body["seed"] = nil
                if r.path != "/api/generate/audio" { body["batch_size"] = .int(4) }
                out["variants"] = Next(kind: job.kind, body: body, server: s, model: flowModel(body["model_id"]?.stringValue))
            }
            // Ein Entwurf wird ab seiner ersten Stufe zum fertigen Clip
            if let s, a.kind == "video", !(a.meta["draft"]?.isNull ?? true), a.meta["final_asset_id"]?.stringValue == nil {
                out["final"] = Next(kind: "video_finalize", body: ["asset_id": .string(a.id)], server: s, model: flowModel(a.modelID))
            }
        }
        guard let n = nextServer else { return out }
        if a.kind == "image", let size = pixelSize(a.id) {
            let aspect = Double(size.width) / Double(max(1, size.height))
            if let m = n.video {
                let fit = remote.choices(m).map(\.size).min { abs(log(Double($0.w) / Double($0.h) / aspect)) < abs(log(Double($1.w) / Double($1.h) / aspect)) } ?? remote.size(m)
                out["video"] = Next(kind: "txt2video", body: ["model_id": .string(m.id), "width": .int(fit.w), "height": .int(fit.h), "image_asset_id": .string(a.id),
                                                              "frames": .int(RemoteDraft.frames(m, seconds: remote.length(m))), "quality": .string(remote.quality(m, .start))],
                                    server: n.server, model: m)
            }
            if let m = n.edit {
                let to = n.video.map { remote.size($0) } ?? RemoteDraft.Size(w: outTarget.w, h: outTarget.h)
                out["outpaint"] = padToAspect(size.width, size.height, Double(to.w) / Double(to.h), limit: 2560).map { pad in
                    Next(kind: "txt2img", body: ["prompt": .string(RemoteDraft.extendPrompt), "model_id": .string(m.id), "batch_size": .int(1), "image_asset_id": .string(a.id),
                                                 "denoise": .double(1), "outpaint": .array(pad.map { .int($0) }),
                                                 "width": .int(size.width + pad[0] + pad[2]), "height": .int(size.height + pad[1] + pad[3])], server: n.server, model: m)
                }
            }
        }
        if let m = n.video, a.kind == "video", a.meta["talking_photo"] == nil, m.family == "ltx25" {
            let c = VideoTools.known(a), now = remote.size(m)
            out["extend"] = Next(kind: "txt2video", body: ["model_id": .string(m.id), "width": .int(c.width > 0 ? c.width : now.w), "height": .int(c.height > 0 ? c.height : now.h),
                                                           "frames": .int(RemoteDraft.frames(m, seconds: remote.length(m))), "quality": .string(c.fps > 30 ? "dfr" : remote.quality(m, .extend))],
                                 server: n.server, model: m)
        }
        return out
    }

    /// Was am fertigen Bild oder Video ein Server rechnet, auch wenn gerade dieser Mac gewählt ist
    private func toolPlans(_ a: AssetRecord, _ plans: [String: Next]) -> [String: Next] {
        var out = plans
        if let ref = out["face"]?.body["reference_asset_id"], let x = VideoTools.photoPlace() {
            out["face"] = Next(kind: "face_fix", body: ["asset_id": .string(a.id), "reference_asset_id": ref], server: x.server, model: x.flux)
        }
        guard a.kind == "video", let x = VideoTools.place() else { return out }
        if let m = x.ltx {
            out["sound"] = Next(kind: "face_fix", body: ["asset_id": .string(a.id), "method": .string("video"), "region": .string("auto")], server: x.server, model: m)
        }
        if VideoTools.doubled(a, VideoTools.known(a)) != nil, let m = x.upscaler ?? VideoTools.missing(.upscaler, on: x.server) {
            out["upscale"] = Next(kind: "video_upscale", body: ["asset_id": .string(a.id), "model_id": .string(m.id)], server: x.server, model: m)
        }
        return out
    }

    /// Angaben des Auftrags hinter dem Ergebnis; was der Server rechnete, steht im Auftrag dorthin
    private func given(_ job: JobRecord) -> [String: JSONValue] { job.remote?.body.objectValue ?? job.params.objectValue ?? [:] }

    private func references(_ job: JobRecord) -> [String] { (given(job)["reference_asset_ids"]?.arrayValue ?? []).compactMap(\.stringValue) }

    private func people(_ job: JobRecord) -> [FacePhoto.Person] { castDraft.people(StudioModel.shared.project, in: references(job)) }

    /// Aufträge der nächsten Schritte (Art und Angaben) auf diesem Mac, für Zeit und Abschicken
    private func localPlans(_ a: AssetRecord, _ job: JobRecord) -> [String: (kind: String, body: [String: JSONValue])] {
        var out: [String: (kind: String, body: [String: JSONValue])] = [:]
        if a.kind == "image", let size = pixelSize(a.id) {
            // Video daraus: Startbild, im Videoformat mit dem nächsten Seitenverhältnis
            let aspect = Double(size.width) / Double(max(1, size.height))
            let fit = videoSizes.min { abs(log(Double($0.w) / Double($0.h) / aspect)) < abs(log(Double($1.w) / Double($1.h) / aspect)) } ?? videoSize
            out["video"] = ("txt2video", ["prompt": .string("x"), "model_id": .string(videoSpec.id), "width": .int(fit.w), "height": .int(fit.h),
                                          "frames": .int(videoFrames), "fps": .int(VideoCatalog.fps), "image_asset_id": .string(a.id)])
            if let pad = padToAspect(size.width, size.height, Double(outTarget.w) / Double(outTarget.h)) {
                out["outpaint"] = ("txt2img", ["prompt": .string(Self.extendPrompt), "model_id": .string(fluxID ?? ModelCatalog.recommended.id),
                                               "width": .int(Int((Double(size.width + pad[0] + pad[2]) / 16).rounded()) * 16),
                                               "height": .int(Int((Double(size.height + pad[1] + pad[3]) / 16).rounded()) * 16),
                                               "steps": .int(4), "batch_size": .int(1), "image_asset_id": .string(a.id),
                                               "outpaint": .array(pad.map { .int($0) })])
            }
        }
        // ⇧ Final (seit 1.1.0, wie unter Windows): ein Video im Entwurfsformat seines Modells noch einmal im Finalformat,
        // mit demselben Seed
        if a.kind == "video", job.kind == "txt2video" || job.kind == "img2video",
           let mid = job.params["model_id"]?.stringValue, let df = VideoCatalog.draftFinal(mid),
           let w = a.meta["width"]?.intValue, w < df.final.w {
            var final = job.params.objectValue ?? [:]
            final["width"] = .int(df.final.w)
            final["height"] = .int(df.final.h)
            final["seed"] = a.meta["seed"] ?? .null
            out["final"] = ("txt2video", final)
        }
        // ☺ Gesicht nachrechnen (seit 1.1.0): Bild oder Video mit Person, das Gesicht neu aus dem Originalfoto. Vorrang hat die Herkunft
        // des Ergebnisses, dann die Karte der Figur, die letzte Referenz des Auftrags, zuletzt die gewählte Referenz im Formular
        if a.kind == "image" || a.kind == "video", a.meta["talking_photo"] == nil,
           let ref = FacePhoto.origin(a.id) ?? people(job).first?.assetID ?? references(job).last ?? referenceIDs.last,
           ref != a.id {
            out["face"] = ("face_fix", ["asset_id": .string(a.id), "reference_asset_id": .string(ref),
                                        "model_id": .string(fluxID ?? ModelCatalog.recommended.id)])
        }
        // ⟳ Varianten: derselbe Auftrag noch einmal mit neuem Seed (Bilder und Fotos zu viert, Ton und Stimme einmal)
        var again = job.params.objectValue ?? [:]
        again["seed"] = nil
        switch job.kind {
        case "txt2img", "img2img":
            again["batch_size"] = .int(4)
            out["variants"] = ("txt2img", again)
        case "restore" where (again["repair"]?.boolValue ?? true) || (again["colorize"]?.boolValue ?? false):
            again["batch_size"] = .int(4)
            out["variants"] = ("restore", again)
        case "txt2audio":
            out["variants"] = ("txt2audio", again)
        case "tts":
            out["variants"] = ("tts", again)
        default:
            break
        }
        return out
    }

    private func loadNextEstimates() async {
        guard let job = currentJob, job.status == "done", let a = picked else { return }
        var out: [String: JobEstimate] = [:]
        for (key, p) in toolPlans(a, nextPlans(a, job)) {
            if let s = p.server {
                if let m = p.model { out[key] = await RemoteDraft.estimate(m, server: s, kind: p.kind, body: p.body) }
            } else {
                out[key] = await Estimate.one(kind: p.kind, params: .object(p.body))
            }
        }
        nextEstimates = out
    }

    private func eta(_ key: String) -> String { FlowFormat.eta(nextEstimates[key]?.total) }

    private func join(_ parts: String...) -> String { parts.filter { !$0.isEmpty }.joined(separator: ", ") }

    @ViewBuilder
    private var nextSteps: some View {
        if let job = currentJob, job.status == "done", let a = picked {
            let plans = toolPlans(a, nextPlans(a, job))
            let speech = a.meta["speech"]?.boolValue == true
            let heading = a.kind == "video" ? t("Weiter mit diesem Video", "Continue with this video")
                : a.kind == "audio" ? (speech ? t("Weiter mit diesem Satz", "Continue with this line") : t("Weiter mit diesem Ton", "Continue with this sound"))
                : t("Weiter mit diesem Bild", "Continue with this image")
            NextStepsView(heading: heading, steps: steps(a, job, plans)) {
                if let need = nextNeed {
                    ModelNeedView(model: need.model, why: need.why, alternative: need.alternative, onUseAlternative: need.useAlternative)
                }
                ResultToolView(tools: tools, asset: a, people: people(job), busy: busyJob != nil, eta: eta("face")) { f in
                    runTool("text_restore", f.body(a.id), t("Produktdruck wiederherstellen", "Restore product print"))
                } swap: { e in
                    runTool("video_edit", e.body(a.id), t("Im Video tauschen", "Swap in the video"), VideoTools.place()?.ltx) { x, clip in VideoTools.swapSeconds(e, clip, x) }
                } face: { who, left in
                    if let plan = plans["face"] { recompute(a, plan, who: who, left: left) }
                }
                if let studioNote { Text(studioNote).font(.caption).foregroundStyle(.green) }
            }
        }
    }

    /// Ein Werkzeug am gewählten Video auf dem Server rechnen
    private func runTool(_ kind: String, _ body: [String: JSONValue], _ title: String, _ model: FlowModel? = nil, seconds: ((VideoTools.Place, VideoTools.Clip) -> Double?)? = nil) {
        guard let x = VideoTools.place(), let a = picked else { return }
        tools.open = nil
        Task {
            let expected = await seconds?(x, VideoTools.clip(a))
            await launch(kind, body, title: title, modelID: model?.id, estimate: seconds == nil ? nil : VideoTools.estimate(expected, model),
                         next: t("das nächste Video", "the next video"), server: x.server)
        }
    }

    // MARK: Gesicht nachrechnen

    /// Ein Gesicht im Bild: gleich nachrechnen. Mehrere: Sonst bekäme das deutlichste die Vorlage, womöglich die falsche Person
    private func startFace(_ a: AssetRecord, _ plan: Next, _ people: [FacePhoto.Person]) {
        if tools.open == .face { tools.open = nil; return }
        nextNeed = nil
        guard !tools.counting else { return }
        Task {
            var n = people.count
            if n < 2, a.kind == "image" {
                tools.counting = true
                let url = AssetStore.shared.fileURL(a.filename)
                n = await Task.detached { (try? ImageFiles.load(Data(contentsOf: url))).map { FaceFix.detect($0).count } ?? 1 }.value
                tools.counting = false
            }
            // Bei mehreren Karten ist keine Person vorgewählt: Vorlage und Gesicht im Bild müssen zusammenpassen
            if n > 1 {
                tools.who = people.count > 1 ? nil : plan.body["reference_asset_id"]?.stringValue
                tools.left = nil
                tools.open = .face
            } else {
                recompute(a, plan, who: nil, left: nil)
            }
        }
    }

    private func recompute(_ a: AssetRecord, _ plan: Next, who: String?, left: Int?) {
        tools.open = nil
        var body = plan.body
        if let who { body["reference_asset_id"] = .string(who) }
        if let left { body["face_from_left"] = .int(left) }
        Task {
            await launch(plan.kind, body, title: t("Gesicht nachrechnen", "Recompute face"), modelID: plan.model?.id ?? fluxID, estimate: nextEstimates["face"],
                         next: a.kind == "video" ? t("das nächste Video", "the next video") : t("das nächste Bild", "the next image"), server: plan.server)
        }
    }

    private func faceNote(_ plan: Next, _ people: [FacePhoto.Person]) -> String {
        if tools.counting { return t("zählt die Gesichter …", "counting the faces …") }
        let names = people.map(\.name).joined(separator: ", ")
        if people.count > 1 { return t("\(names), neues Ergebnis", "\(names), a new result") }
        return t("aus dem Originalfoto, neues Ergebnis", "from the original photo, a new result")
    }

    // MARK: Werkzeuge der Remote-GPU

    /// Dahinter, wo es rechnet, wenn oben gerade dieser Mac gewählt ist
    private func place(_ s: RemoteServer?) -> String { s == nil || s?.id == center.active?.id ? "" : RemoteText.at(s!) }

    /// Produktdruck und Tauschen; beides klappt unter den Schritten auf
    private func toolSteps(_ a: AssetRecord, _ job: JobRecord) -> [FlowNextStep] {
        guard a.kind == "video", a.meta["talking_photo"] == nil, let x = VideoTools.place() else { return [] }
        return [
            FlowNextStep(id: "print", icon: "🏷️", label: t("Druck wiederherstellen", "Restore print"),
                         small: join(t("echter Produktdruck aus einer Vorlage, nur CPU", "the real product print from a reference, CPU only"), place(x.server)), primary: true, disabled: busyJob != nil,
                         help: t("Videomodelle lassen kleinen Produktdruck zerlaufen (MiniMax H3 beim Produktersatz, LTX, Wan). Hier kommt der echte Druck aus einem scharfen Bild des Produkts zurück aufs Video, so weich wie das Video ringsum. Es werden keine Buchstaben erfunden. Neues Ergebnis, das alte bleibt.",
                                 "Video models melt small product print (MiniMax H3 product replacement, LTX, Wan). This puts the real print from a sharp picture of the product back onto the video, as soft as the video around it. No letters are invented. A new result; the old one stays.")) {
                nextNeed = nil
                tools.print(a, given(job))
            },
            FlowNextStep(id: "video-edit", icon: "⇄", label: t("Im Video tauschen", "Swap in the video"),
                         small: join(x.ltx?.short ?? t("LTX-2.5 fehlt", "LTX-2.5 missing"), t("Kleidung, Objekte, Haltung, Bewegung", "clothes, objects, pose, movement"), place(x.server)), disabled: busyJob != nil,
                         help: t("Kleidung, Objekte oder Farben ändern, eine andere Haltung oder die Bewegung auf eine andere Person übertragen. FLUX 3 baut das erste Bild um, LTX-2.5 rechnet den Clip daraus neu; Ton und Format bleiben. Neues Ergebnis, das Original bleibt.",
                                 "Change clothes, objects or colors, a different posture, or move the movement onto another person. FLUX 3 rebuilds the first frame, LTX-2.5 recomputes the clip from it; sound and format stay. A new result; the original stays.")) {
                nextNeed = nil
                tools.toggle(.swap)
            },
        ]
    }

    /// Mit Ton nachrechnen und Hochskalieren
    private func lateSteps(_ a: AssetRecord, _ plans: [String: Next]) -> [FlowNextStep] {
        var out: [FlowNextStep] = []
        if let plan = plans["sound"], let m = plan.model {
            let title = t("Gesicht mit Ton nachrechnen", "Recompute face with sound")
            out.append(FlowNextStep(id: "face-sound", icon: "☺", label: title, small: join(m.short, t("ohne Foto", "no photo"), eta("sound"), place(plan.server)), disabled: busyJob != nil,
                                    help: t("LTX-2.5 zeichnet den Mund neu, der Ton des Clips führt dabei die Lippen. Gegen breiige Zähne und unruhige Münder, auch in Clips mit Sprechen; kein Foto nötig. Große Gesichter (ab 150 px): Lippen, Zähne und Mundhöhle kommen neu, alles andere bleibt. Kleinere: das ganze Gesicht, sanft. Was vor dem Mund liegt (Mikrofon, Hand), wird mitgezeichnet. Neues Ergebnis, das Original bleibt: immer vergleichen.",
                                            "LTX-2.5 redraws the mouth, with the clip’s sound guiding the lips. Against mushy teeth and restless mouths, also in clips with speech; no photo needed. Large faces (150 px and more): lips, teeth and the inside of the mouth are new, everything else stays. Smaller ones: the whole face, gently. Whatever is in front of the mouth (a microphone, a hand) is redrawn too. A new result; the original stays: always compare.")) {
                nextNeed = nil
                tools.open = nil
                Task { await launch(plan.kind, plan.body, title: title, modelID: m.id, estimate: nextEstimates["sound"], next: t("das nächste Video", "the next video"), server: plan.server) }
            })
        }
        // Nur ein Werkzeug, keine Empfehlung: Bei schneller Bewegung erfindet es Inhalte. Für 1080p besser gleich so rechnen
        if let plan = plans["upscale"], let m = plan.model, let to = VideoTools.doubled(a, VideoTools.known(a)) {
            out.append(FlowNextStep(id: "upscale", icon: "⤡", label: t("Hochskalieren", "Upscale"),
                                    small: join(m.short + (m.installed ? "" : t(" fehlt", " missing")), "\(to.width) × \(to.height)", m.installed ? eta("upscale") : "", place(plan.server)), disabled: busyJob != nil,
                                    help: t("RelayVSR verdoppelt das Video auf \(to.width) × \(to.height); Ton und Bildrate bleiben, das Original auch. Bei schneller Bewegung rundet es Kanten, schärft sie zu stark nach und kann Inhalte erfinden: für 1080p besser gleich in 1080p erzeugen.",
                                            "RelayVSR doubles the video to \(to.width) × \(to.height); sound and frame rate stay, so does the original. With fast motion it rounds edges, oversharpens them and can invent content: for 1080p, better generate at 1080p directly.")) {
                tools.open = nil
                guard m.installed else {
                    nextNeed = NextNeed(why: t("zum Hochskalieren dieses Videos", "to upscale this video"), model: m, alternative: nil, useAlternative: nil)
                    return
                }
                nextNeed = nil
                Task { await launch(plan.kind, plan.body, title: t("Video hochskalieren", "Upscale video"), modelID: m.id, estimate: nextEstimates["upscale"], next: t("das nächste Video", "the next video"), server: plan.server) }
            })
        }
        return out
    }

    private func steps(_ a: AssetRecord, _ job: JobRecord, _ plans: [String: Next]) -> [FlowNextStep] {
        var out: [FlowNextStep] = []
        let videoName = flowModel(VideoCatalog.recommended.id)?.short ?? "LTX-Video"
        if a.kind == "image" {
            let far = nextServer?.video, videoReady = far != nil || state.videoInstalled
            out.append(FlowNextStep(id: "video", icon: "▶", label: t("Video daraus", "Video from it"),
                                    small: join(t("Startbild", "start image"), (videoReady ? (far?.short ?? flowModel(videoSpec.id)?.short ?? videoName) : videoName + t(" fehlt", " missing")),
                                                videoReady ? eta("video") : ""),
                                    primary: true) {
                guard videoReady else {
                    if let m = flowModel(VideoCatalog.recommended.id) { nextNeed = NextNeed(why: t("für ein Video aus diesem Bild", "for a video from this image"), model: m, alternative: nil, useAlternative: nil) }
                    return
                }
                nextNeed = nil
                formMode = .video
                videoWay = "start"
                if far != nil {
                    remote.here.remove(.video)
                    remote.way = .start
                }
                videoStartID = a.id
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { promptFocused = true }
            })
            if let plan = plans["outpaint"] {
                let ready = plan.server != nil || fluxID != nil, to = plan.server != nil ? nextServer?.video.map { remote.size($0) } : nil
                out.append(FlowNextStep(id: "outpaint", icon: "⤢", label: t("Erweitern", "Extend"),
                                        small: join(ready ? (plan.model?.short ?? flowModel(fluxID)?.short ?? "FLUX.2 Klein") : "FLUX.2 Klein" + t(" fehlt", " missing"),
                                                    t("ins Videoformat \(to?.w ?? outTarget.w) × \(to?.h ?? outTarget.h)", "to the video format \(to?.w ?? outTarget.w) × \(to?.h ?? outTarget.h)"),
                                                    ready ? eta("outpaint") : ""),
                                        disabled: busyJob != nil) {
                    guard ready else {
                        if let m = flowModel(ModelCatalog.recommended.id) { nextNeed = NextNeed(why: t("zum Erweitern ins Videoformat", "to extend to the video format"), model: m, alternative: nil, useAlternative: nil) }
                        return
                    }
                    nextNeed = nil
                    Task { await launch(plan.kind, plan.body, title: t("Bild erweitern", "Extend image"), modelID: plan.model?.id ?? fluxID, estimate: nextEstimates["outpaint"], next: t("das nächste Bild", "the next image"), server: plan.server) }
                })
            }
        }
        if let plan = plans["variants"] {
            let four = ["txt2img", "img2img", "restore"].contains(plan.kind)
            out.append(FlowNextStep(id: "variants", icon: "⟳", label: four ? t("4 Varianten", "4 variants") : t("Noch eine Variante", "One more variant"),
                                    small: join(plan.kind == "tts" ? t("gleicher Text, neuer Seed", "same text, new seed")
                                                : plan.kind == "restore" ? t("gleiches Foto, neuer Seed", "same photo, new seed")
                                                : t("gleicher Prompt", "same prompt"), eta("variants")),
                                    disabled: busyJob != nil) {
                nextNeed = nil
                Task {
                    await launch(plan.kind, plan.body, title: four ? t("4 Varianten", "4 variants") : t("Noch eine Variante", "One more variant"),
                                 modelID: plan.body["model_id"]?.stringValue ?? job.modelKey, estimate: nextEstimates["variants"], next: nextWord, server: plan.server)
                }
            })
        }
        if a.kind == "image" {
            let ready = fluxID != nil, far = nextServer?.edit
            out.append(FlowNextStep(id: "edit", icon: "✎", label: t("Überarbeiten", "Rework"),
                                    small: join(t("mit Referenz", "with reference"),
                                                far?.short ?? (ready ? (flowModel(fluxID)?.short ?? "FLUX.2 Klein") : "FLUX.2 Klein" + t(" fehlt", " missing")))) {
                if let far {
                    nextNeed = nil
                    formMode = .generate
                    remote.here.remove(.image)
                    remote.pick(.image, far.id)
                    startID = nil
                    referenceIDs = [a.id]
                    if let size = pixelSize(a.id) { remote.follow(far, width: size.width, height: size.height) }
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { promptFocused = true }
                    return
                }
                guard let flux = fluxID else {
                    if let m = flowModel(ModelCatalog.recommended.id) { nextNeed = NextNeed(why: t("zum Überarbeiten mit Referenz", "to rework with a reference"), model: m, alternative: nil, useAlternative: nil) }
                    return
                }
                nextNeed = nil
                formMode = .generate
                state.setActiveModel(flux)
                startID = nil
                outpaintOn = false
                referenceIDs = [a.id]
                refsOpen = true
                // Format wie das Bild, sonst schnitte das Bearbeiten es neu zu
                if let size = pixelSize(a.id) {
                    let aspect = Double(size.width) / Double(max(1, size.height))
                    if let i = sizes.indices.min(by: { abs(log(Double(sizes[$0].w) / Double(sizes[$0].h) / aspect)) < abs(log(Double(sizes[$1].w) / Double(sizes[$1].h) / aspect)) }) {
                        sizeIndex = i
                    }
                }
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { promptFocused = true }
            })
        }
        if let plan = plans["extend"], let m = plan.model {
            out.append(FlowNextStep(id: "extend", icon: "⇥", label: t("Verlängern", "Extend"), small: join(m.short, t("die letzte Sekunde trägt über", "the last second carries over"), eta("extend")), primary: true) {
                nextNeed = nil
                tools.open = nil
                formMode = .video
                remote.here.remove(.video)
                remote.pick(.video, m.id)
                remote.way = .extend
                remote.extendID = a.id
                let c = VideoTools.known(a)
                remote.follow(m, width: c.width, height: c.height)
                // Mit 48 Bildern je Sekunde geht es nur so weiter
                if c.fps > 30 {
                    remote.quality[m.id] = "dfr"
                    remote.doubled = true
                }
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { promptFocused = true }
            })
        }
        if let plan = plans["final"] {
            let half = a.meta["draft"], far = plan.server != nil
            let w = plan.body["width"]?.intValue ?? half?["width"]?.intValue ?? 0, h = plan.body["height"]?.intValue ?? half?["height"]?.intValue ?? 0
            out.append(FlowNextStep(id: "final", icon: "⇧", label: t("Final rechnen", "Render final"),
                                    small: far ? join(t("genau dieser Clip in \(w) × \(h)", "exactly this clip at \(w) × \(h)"), eta("final"))
                                        : join(t("\(w) × \(h), gleicher Seed", "\(w) × \(h), same seed"), eta("final")),
                                    primary: far,
                                    disabled: busyJob != nil) {
                nextNeed = nil
                Task {
                    await launch(plan.kind, plan.body, title: t("Final rechnen", "Render final"),
                                 modelID: plan.body["model_id"]?.stringValue ?? job.modelKey, estimate: nextEstimates["final"],
                                 next: t("das nächste Video", "the next video"), server: plan.server)
                }
            })
        }
        out += toolSteps(a, job)
        if let plan = plans["face"] {
            let people = people(job)
            out.append(FlowNextStep(id: "face", icon: "☺", label: t("Gesicht nachrechnen", "Recompute face"), small: join(faceNote(plan, people), place(plan.server)),
                                    disabled: busyJob != nil || tools.counting || (plan.server == nil && fluxID == nil),
                                    help: t("Das Gesicht kommt neu aus dem Originalfoto, im Video auf jedes Bild gelegt. Für kleine Gesichter (unter rund 150 px fehlen die Pupillen) und Gesichter, die vom Foto abweichen. Im Video nur für Clips ohne Sprechen: Mund und Lider bewegen sich danach nicht.",
                                            "The face is redrawn from the original photo, in a video placed on every frame. For small faces (under about 150 px the pupils go missing) and faces that drift from the photo. In a video only for clips without speech: the mouth and eyelids no longer move afterwards.")) {
                startFace(a, plan, people)
            })
        }
        out += lateSteps(a, plans)
        if a.kind == "audio" && a.meta["speech"]?.boolValue == true {
            out.append(FlowNextStep(id: "voice", icon: "◎", label: t("Als Stimmvorlage", "As voice template"),
                                    small: t("gleiche Stimme für den nächsten Satz", "same voice for the next line")) {
                nextNeed = nil
                formMode = .speech
                speechFromRecording = true
                speechRecordingID = a.id
                speechVoiceText = a.meta["text"]?.stringValue ?? a.prompt
                speechAccent = "keep"  // ein Satz klingt schon, wie er soll
            })
        }
        let target = StudioModel.shared.project
        out.append(FlowNextStep(id: "studio", icon: "➜", label: t("Ins Studio", "To the Studio"),
                                small: target.map { t("als Szene in „\($0.name)“", "as a scene in “\($0.name)”") }
                                    ?? t("als Szene in ein neues Projekt", "as a scene in a new project")) {
            nextNeed = nil
            Task { await toStudio(a) }
        })
        return out
    }

    /// „Ins Studio“: Ein Bild wird das Startbild einer Videoszene (die Bewegung beschreibt man dort); Video, Ton und Stimme
    /// kommen als Take und gleich in den Schnitt
    private func toStudio(_ a: AssetRecord) async {
        let studio = StudioModel.shared
        await studio.start()
        if studio.project == nil { await studio.newProject() }
        guard let p = studio.project else { return }
        let title = String(a.prompt.trimmingCharacters(in: .whitespacesAndNewlines).prefix(40))
        let long = VideoTools.known(a).seconds, secs = long > 0 ? long : a.meta["seconds"]?.doubleValue ?? (a.meta["remote_server"] == nil ? nil : a.meta["duration_s"]?.doubleValue)
        var params: StudioParams = ["title": .string(title)]
        let isSpeech = a.meta["speech"]?.boolValue == true
        switch a.kind {
        case "image", "upload":
            params["lane"] = .string("video")
            params["kind"] = .string("video")
            params["prompt"] = .string("")
            params["params"] = .object(["image_asset_id": .string(a.id), "way": .string("start")])
        case "video":
            params["lane"] = .string("video")
            params["kind"] = .string("video")
            params["prompt"] = .string(a.prompt)
            params["model_id"] = .string(a.modelID)
        default:
            params["lane"] = .string(isSpeech ? "voice" : "music")
            params["kind"] = .string("audio")
            params["prompt"] = .string(isSpeech ? (a.meta["text"]?.stringValue ?? a.prompt) : a.prompt)
            params["model_id"] = .string(a.modelID)
            if isSpeech {
                params["params"] = .object(["voice": .string(a.meta["voice"]?.stringValue ?? ""),
                                            "language": .string(a.meta["language"]?.stringValue ?? "auto")])
            }
        }
        if a.kind != "image" && a.kind != "upload" {
            params["takes"] = .array([.string(a.id)])
            params["take"] = .string(a.id)
            if let secs { params["duration_s"] = .double(secs) }
        }
        guard let r = await studio.run("scene.add", params), let id = r["id"]?.stringValue else {
            message = studio.notice
            return
        }
        if a.kind != "image" && a.kind != "upload" { await studio.run("edit.conform", ["scenes": .array([.string(id)])]) }
        studioNote = a.kind == "image" || a.kind == "upload"
            ? t("Als Szene mit diesem Startbild im Studio-Projekt „\(p.name)“; dort die Bewegung beschreiben.",
                "Added as a scene with this start image to the Studio project “\(p.name)”; describe the motion there.")
            : t("Als Szene im Studio-Projekt „\(p.name)“ und im Schnitt.", "Added as a scene to the Studio project “\(p.name)” and to the edit.")
        state.selectedTab = "studio"
        studio.focus(id, field: a.kind == "image" || a.kind == "upload" ? "prompt" : nil)
    }
}
