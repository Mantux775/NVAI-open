import AppKit
import SwiftUI

/// Eigenschaften wie studio/Inspector.tsx unter Windows: je nach Auswahl Projekt, Szene, Clip, Übergang, Marker,
/// mehrere Objekte oder ein Material. Felder übernehmen beim Bestätigen oder Verlassen; Zahlen mit Komma oder Punkt.
struct StudioInspector: View {
    @ObservedObject var model: StudioModel
    /// Kapsel-Knopf (seit Mac 1.11): immer ganz rechts oben, auch beim Rollen; die Kopfzeilen lassen ihm Platz (tallRoom)
    var tall = false
    var onTall: (() -> Void)?

    static func markerName(_ kind: String) -> String {
        switch kind {
        case "place": return t("Platzieren", "Place")
        case "transition": return t("Übergang", "Transition")
        case "chain": return t("Anschluss", "Chain")
        case "audio": return t("Ton ab hier", "Audio from here")
        case "ai": return t("KI-Auftrag", "AI task")
        default: return t("Notiz", "Note")
        }
    }

    static func markerHint(_ kind: String) -> String {
        switch kind {
        case "place": return t("Beim Übernehmen kommt die gewählte Szene an diese Stelle, auf die gewählte Spur.",
                               "On conform, the chosen scene goes here, on the chosen track.")
        case "transition": return t("Der Videoclip, der hier beginnt, bekommt diesen Übergang: sofort, wenn er schon im Schnitt liegt, sonst beim Übernehmen. Er wandert mit dem Marker.",
                                    "The video clip starting here gets this transition: at once if it is in the edit, otherwise on conform. It moves with the marker.")
        case "chain": return t("Die Videoszene, die hier beginnt, setzt die Szene davor fort (Mac: mit deren letztem Bild).",
                               "The video scene starting here continues the scene before it (Mac: with its last frame).")
        case "audio": return t("Beim Übernehmen beginnt die gewählte Ton-Szene hier.", "On conform, the chosen audio scene starts here.")
        case "ai": return t("Ein Auftrag für Claude: Es liest ihn per MCP, arbeitet ihn ab und hakt ihn ab.",
                            "A task for Claude: it reads it over MCP, does it and ticks it off.")
        default: return t("Nur eine Notiz.", "Just a note.")
        }
    }

    /// Breite, die der Kapsel-Knopf oben rechts braucht
    static let tallRoom: CGFloat = 28

    var body: some View {
        content.overlay(alignment: .topTrailing) {
            if let onTall {
                StudioTallButton(area: .properties, active: tall, action: onTall)
                    .background(Color(nsColor: .windowBackgroundColor), in: RoundedRectangle(cornerRadius: 5))
                    .padding(.top, 8).padding(.trailing, 8)
            }
        }
    }

    @ViewBuilder private var content: some View {
        // Eine Szene (seit Mac 1.0, Bildschirm E) rollt selbst: Ihre Aktionen stehen fest unten
        if let p = model.project, model.kind == .scene, model.selected.count == 1, let s = model.scene {
            SceneInspector(model: model, project: p, scene: s).id(s.id)
        } else {
            others
        }
    }

    private var others: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 8) {
                if let p = model.project {
                    switch model.kind {
                    case .scene where model.selected.count > 1: ScenesInspector(model: model, project: p)
                    case .clip where model.selected.count > 1: ClipsInspector(model: model, project: p)
                    case .marker where model.selected.count > 1: MarkersInspector(model: model, project: p)
                    case .text where model.selected.count > 1: StudioTextsInspector(model: model, project: p)
                    case .text: if let x = model.text { StudioTextInspector(model: model, project: p, x: x).id(x.id) }
                    case .scene: EmptyView()
                    case .clip: if let c = model.clip { ClipInspector(model: model, project: p, clip: c).id(c.id) }
                    case .marker: if let m = model.marker { MarkerInspector(model: model, project: p, marker: m).id(m.id) }
                    case .transition: if let c = model.transitionClip { TransitionInspector(model: model, project: p, clip: c).id(c.id) }
                    case .media: if let id = model.mediaID { MediaInspector(model: model, project: p, assetID: id).id(id) }
                    case nil: ProjectInspector(model: model, project: p).id(p.id)
                    default: EmptyView()
                    }
                }
            }
            .padding(.horizontal, 10).padding(.vertical, 8)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }
}

// MARK: - Bausteine

/// Sekunden mit Komma oder Punkt.
/// Sekunden aus einem Eingabefeld; nur endliche Werte bis 1 000 000 s („inf“ oder „1e12“ ließen sonst Int überlaufen)
func parseSeconds(_ text: String) -> Double? {
    guard let d = Double(text.replacingOccurrences(of: ",", with: ".").trimmingCharacters(in: .whitespaces)),
          d.isFinite, abs(d) <= 1_000_000 else { return nil }
    return d
}

func formatSeconds(_ ticks: Int, digits: Int = 2) -> String { formatDecimal(Studio.seconds(ticks), digits: digits) }

/// Zahl mit Komma (deutsch) oder Punkt.
func formatDecimal(_ value: Double, digits: Int = 2) -> String {
    let text = String(format: "%.\(digits)f", value)
    return Lang.current == .de ? text.replacingOccurrences(of: ".", with: ",") : text
}

/// Textfeld, das beim Bestätigen oder Verlassen übernimmt.
struct CommitField: View {
    let label: String
    let value: String
    /// Guide Light neben der Beschriftung (GuideLight.swift)
    var light: String?
    let commit: (String) -> Void
    @State private var text = ""
    @State private var token = UUID()
    @FocusState private var focused: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 1) {
            if !label.isEmpty {
                HStack(spacing: 10) {
                    Text(label).font(.caption).foregroundStyle(.secondary)
                    if let light { GuideLight(id: light) }
                }
            }
            TextField("", text: $text)
                .textFieldStyle(.roundedBorder)
                .focused($focused)
                .onSubmit { save() }
                .onChange(of: focused) { _, now in if !now { save() } }
        }
        .onAppear { text = value }
        .onChange(of: value) { _, v in if !focused { text = v } }
        .pendingEdit(token: token, text: text, value: value, commit: commit)
    }

    private func save() {
        StudioModel.shared.registerEdit(token, nil)
        if text != value { commit(text) }
    }
}

extension View {
    /// Meldet eine Eingabe, die vom gespeicherten Wert abweicht, beim Studio an (Knöpfe übernehmen sie vor dem Handeln)
    /// und übernimmt sie, wenn das Feld verschwindet (andere Auswahl).
    func pendingEdit(token: UUID, text: String, value: String, commit: @escaping (String) -> Void) -> some View {
        onChange(of: text) { _, now in
            StudioModel.shared.registerEdit(token, now != value ? { commit(now) } : nil)
        }
        .onDisappear {
            StudioModel.shared.registerEdit(token, nil)
            if text != value { commit(text) }
        }
    }
}

/// Mehrzeiliges Textfeld (Prompt, KI-Auftrag), übernimmt beim Verlassen.
struct CommitEditor: View {
    let label: String
    let value: String
    var placeholder = ""
    var lines: CGFloat = 8
    /// zählt hoch: das Feld bekommt den Fokus (großer Knopf „Prompt für Szene 3 schreiben“)
    var focusOn = 0
    let commit: (String) -> Void
    @State private var text = ""
    @State private var token = UUID()
    @FocusState private var focused: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 1) {
            Text(label).font(.caption).foregroundStyle(.secondary)
                .onChange(of: focusOn) { _, n in if n > 0 { focused = true } }
            ZStack(alignment: .topLeading) {
                TextEditor(text: $text).font(.callout).focused($focused)
                    .frame(height: lines * 17).scrollContentBackground(.hidden)
                if text.isEmpty {
                    Text(placeholder).font(.callout).foregroundStyle(.tertiary).padding(.leading, 5).padding(.top, 1).allowsHitTesting(false)
                }
            }
            .padding(4)
            .background(Color(nsColor: .textBackgroundColor), in: RoundedRectangle(cornerRadius: 5))
            .overlay(RoundedRectangle(cornerRadius: 5).stroke(Color.secondary.opacity(0.3)))
            .onChange(of: focused) { _, now in
                guard !now else { return }
                StudioModel.shared.registerEdit(token, nil)
                if text != value { commit(text) }
            }
        }
        .onAppear { text = value }
        .onChange(of: value) { _, v in if !focused { text = v } }
        .pendingEdit(token: token, text: text, value: value, commit: commit)
    }
}

struct Badge: View {
    let text: String
    let color: Color
    var body: some View {
        Text(text).font(.caption2.weight(.semibold)).padding(.horizontal, 6).padding(.vertical, 2)
            .background(color.opacity(0.2), in: Capsule()).foregroundStyle(color)
    }
}

// MARK: - Projekt

private struct ProjectInspector: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject

    private func update(_ params: StudioParams) { Task { await model.run("project.update", params) } }

    private var soundSummary: String {
        let on = [project.settings.ducking == true ? t("Musik unter Sprache leiser", "music lower under speech") : "",
                  project.settings.musicFirst == true ? t("Effekte unter der Musik", "effects under the music") : ""].filter { !$0.isEmpty }
        return on.isEmpty ? t("unverändert", "unchanged") : on.joined(separator: ", ")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            Text(t("Projekt", "Project")).font(.headline)
            CommitField(label: t("Name", "Name"), value: project.name, light: "project-name") { v in
                if !v.trimmingCharacters(in: .whitespaces).isEmpty { update(["name": .string(v)]) }
            }
            Picker(t("Format", "Format"), selection: Binding(
                get: { "\(project.settings.width)x\(project.settings.height)" },
                set: { v in
                    let parts = v.split(separator: "x").compactMap { Int($0) }
                    if parts.count == 2 { update(["width": .int(parts[0]), "height": .int(parts[1])]) }
                })) {
                Text("1920 × 1080 (YouTube)").tag("1920x1080")
                Text("1080 × 1920 (Shorts)").tag("1080x1920")
                Text("1280 × 720").tag("1280x720")
                Text("3840 × 2160 (4K)").tag("3840x2160")
                let current = "\(project.settings.width)x\(project.settings.height)"
                if !["1920x1080", "1080x1920", "1280x720", "3840x2160"].contains(current) {
                    Text(verbatim: "\(project.settings.width) × \(project.settings.height)").tag(current)
                }
            }
            Picker(t("Bildrate", "Frame rate"), selection: Binding(
                get: { "\(project.settings.fps[0])/\(project.settings.fps[1])" },
                set: { v in
                    let parts = v.split(separator: "/").compactMap { Int($0) }
                    if parts.count == 2 { update(["fps": .array([.int(parts[0]), .int(parts[1])])]) }
                })) {
                ForEach([24, 25, 30, 50, 60], id: \.self) { Text("\($0) fps").tag("\($0)/1") }
                let current = "\(project.settings.fps[0])/\(project.settings.fps[1])"
                if ![24, 25, 30, 50, 60].map({ "\($0)/1" }).contains(current) {
                    Text(String(format: "%.3f fps", Double(project.settings.fps[0]) / Double(project.settings.fps[1]))).tag(current)
                }
            }
            // das Modell, mit dem Szenen wirklich rechnen (unter „Generieren“ > „Video“ gewählt), nicht fest der 2B
            let video = VideoCatalog.active
            let seat = StudioRemote.seat(lane: "video", kind: "video", model: nil)
            if let seat {
                Text(t("Videoszenen ohne festes Modell rechnen auf deiner Remote-GPU „\(seat.name)“ mit \(StudioRemote.flowModel(seat)?.name ?? seat.model), 24 fps. Umschalten: unten rechts in der Statusleiste.",
                       "Video scenes without a fixed model render on your remote GPU \"\(seat.name)\" with \(StudioRemote.flowModel(seat)?.name ?? seat.model), 24 fps. Switch it at the bottom right in the status bar."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            } else {
            Text(video.hasAudio
                 ? t("Videoszenen rechnet die Mac-Fassung mit \(video.name), 24 fps; Format und Länge passen sich dem Speicher dieses Macs an.",
                     "The Mac version renders video scenes with \(video.name), 24 fps; size and length follow this Mac's memory.")
                 : t("Videoszenen rechnet die Mac-Fassung mit \(video.name) (ohne Ton, 24 fps); Format und Länge passen sich dem Speicher dieses Macs an.",
                     "The Mac version renders video scenes with \(video.name) (no sound, 24 fps); size and length follow this Mac's memory."))
                .font(.caption).foregroundStyle(.secondary)
            }
            StudioPinnedNote(model: model, project: project)
            StudioVideoQuality(project: project) { update($0) }
            let n = project.scenes.count, k = project.clips.count
            Text(t("\(n) \(n == 1 ? "Szene" : "Szenen"), \(k) \(k == 1 ? "Clip" : "Clips"), Schnitt \(formatSeconds(project.editDuration, digits: 1)) s.",
                   "\(n) \(n == 1 ? "scene" : "scenes"), \(k) \(k == 1 ? "clip" : "clips"), edit \(formatSeconds(project.editDuration, digits: 1)) s."))
                .font(.caption)
            ProjectLook(model: model, project: project)
            PropSection(id: "project.sound", title: t("Ton im Export", "Sound in the export"), summary: soundSummary) {
                Toggle(t("Musik unter Sprache leiser (Ducking, −10 dB)", "Music lower under speech (ducking, −10 dB)"),
                       isOn: Binding(get: { project.settings.ducking ?? false }, set: { update(["ducking": .bool($0)]) }))
                    .help(t("Beim Export wird die Musik (Tonspuren ohne Bahn) unter jedem Satz der Spur „Stimme“ um 10 dB leiser, mit kurzem Vorlauf und weichem Übergang. Stimme, Geräusche und der Ton der Videos bleiben unverändert.",
                            "On export, the music (audio tracks without a lane) drops by 10 dB under every line on the \"Voice\" track, with a short lead and a soft transition. Voice, sound effects and the sound of the videos stay unchanged."))
                Toggle(t("Effekte unter der Musik halten (Musikvideo)", "Keep effects under the music (music video)"),
                       isOn: Binding(get: { project.settings.musicFirst ?? false }, set: { update(["music_first": .bool($0)]) }))
                    .help(t("Beim Export bleiben der Ton der Videos und die Geräusche überall, wo Musik läuft, mindestens 6 dB unter der Musik; nur Lauteres wird abgesenkt.",
                            "On export, the sound of the videos and the sound effects stay at least 6 dB under the music wherever music plays; only louder parts are lowered."))
            }
            PropSection(id: "project.text", title: t("Text und Untertitel", "Text and subtitles"),
                        summary: project.texts.isEmpty ? t("keine", "none") : t("\(project.texts.count) Textblöcke", "\(project.texts.count) text blocks")) {
                HStack {
                    Button(t("Text einfügen", "Add text")) { Task { await model.addText() } }
                    Button(t("Untertitel aus den gesprochenen Sätzen", "Subtitles from the spoken lines")) { Task { await model.subtitles() } }
                        .help(t("Legt jeden Satz der Sprecher-Szenen als Textblock auf eine Textspur; eigene Korrekturen bleiben beim nächsten Mal stehen. Der Export legt außerdem eine SRT-Datei daneben.",
                                "Puts every line of the voice scenes on a text track as a text block; your own corrections stay the next time. The export also puts an SRT file next to the film."))
                }
                .controlSize(.small)
            }
            Divider()
            ProjectCards(model: model, project: project)
            Divider()
            Text(t("So geht's: Oben komponierst du Szenen mit Prompt (Doppelklick auf eine Bahn), „Szenen erzeugen“ macht Clips, Bilder und Musik, „Übernehmen“ legt die Takes in den Schnitt. Unten schneidest du: V Auswahl, C Schneiden, Z Skalieren, S Magnet, M Marker, Leertaste spielt ab.",
                   "How it works: compose scenes with a prompt at the top (double-click a lane), \"Generate scenes\" makes clips, images and music, \"Conform\" puts the takes into the edit. Edit below: V selection, C razor, Z scale, S magnet, M marker, space plays."))
                .font(.caption).foregroundStyle(.secondary)
        }
    }
}

/// Aussehen des Films (seit 1.11.0, unter Windows seit 1.9.16): ein Look aus der Liste und eigene Worte. Beides steht vorn
/// im Prompt jeder Bild- und Videoszene samt Startbild; eine Szene wählt unter „Stil“ einen anderen oder keinen.
private struct ProjectLook: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject

    private func update(_ params: StudioParams) { Task { await model.run("project.update", params) } }

    private var summary: String {
        let loras = (project.settings.loras ?? []).map { StudioLoRAs.short(StudioLoRAs.name($0.modelID)) }
        let parts = [project.filmStyle?.label].compactMap { $0 } + loras
        return parts.isEmpty ? t("kein Stil", "no style") : parts.joined(separator: ", ")
    }

    var body: some View {
        let settings = project.settings
        let set = settings.style?.isEmpty == false || settings.styleText?.isEmpty == false
        PropSection(id: "project.looks", title: t("Aussehen", "Look"), summary: summary, open: set) {
            StyleField(value: StudioStyles.find(settings.style)?.id ?? "", text: settings.styleText ?? "",
                       first: NoStyle(label: t("Kein Stil", "No style"), hint: t("Jede Szene sieht aus, wie ihr Prompt es sagt.", "Every scene looks the way its prompt says.")),
                       onChange: { update(["style": .string($0)]) }) {
                StyleWords(value: settings.styleText ?? "", tile: StudioStyles.find(settings.style)?.id ?? "", others: project.characters, onChange: { text, id in
                    update(["style_text": .string(text)].merging(id.map { ["style": .string($0)] } ?? [:]) { $1 })
                }, onError: { model.problem = $0 })
            }
            if let lead = project.filmStyle?.lead("video") {
                Text(verbatim: "„\(lead)“").font(.caption2).foregroundStyle(.secondary).lineLimit(3).textSelection(.enabled)
                    .help(t("Steht so vorn im Prompt jeder Videoszene", "Stands like this at the start of every video scene's prompt"))
            }
            Text(t("Gilt in jeder Szene, auch in ihrem Startbild, und für alle Charakterkarten ohne eigenen Stil. Eine Szene wählt unter „Stil“ einen anderen oder keinen.",
                   "Applies to every scene, also to its start image, and to all character cards without a style of their own. A scene takes another one or none under \"Style\"."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            LoRAList(loras: settings.loras ?? [], title: t("LoRAs für alle Szenen, deren Modell zu ihnen passt", "LoRAs for all scenes whose model fits them")) {
                update(["loras": $0])
            }
        }
    }
}

/// LoRAs mit Stärke, hinzufügen und entfernen (Figur und Projekt)
struct LoRAList: View {
    let loras: [StudioCharacterLoRA]
    let title: String
    /// Was zur Wahl steht; ohne Angabe alle geladenen, auf diesem Mac und auf den Remote-GPUs
    var offered: [StudioLoRAItem]?
    let commit: (JSONValue) -> Void

    private func json(_ list: [StudioCharacterLoRA]) -> JSONValue {
        .array(list.map { .object(["model_id": .string($0.modelID), "strength": .double($0.strength)]) })
    }

    private var available: [StudioLoRAItem] { (offered ?? StudioLoRAs.all).filter { m in !loras.contains { $0.modelID == m.id } } }

    private func status(_ id: String) -> (String, Color) {
        let s = StudioLoRAs.status(id)
        return (s.text, s.missing ? .orange : .secondary)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(title).font(.caption).foregroundStyle(.secondary)
            ForEach(loras, id: \.modelID) { l in
                HStack(spacing: 6) {
                    VStack(alignment: .leading, spacing: 0) {
                        Text(StudioLoRAs.name(l.modelID)).font(.callout).lineLimit(1)
                        Text(status(l.modelID).0).font(.caption2).foregroundStyle(status(l.modelID).1)
                    }
                    .help(StudioLoRAs.trigger(l.modelID).isEmpty ? "" : "Trigger: \(StudioLoRAs.trigger(l.modelID))")
                    Spacer()
                    CommitField(label: "", value: formatDecimal(l.strength)) { v in
                        guard let s = parseSeconds(v), (0...2).contains(s) else { return }
                        let rounded = (s * 100).rounded() / 100
                        commit(json(loras.map { $0.modelID == l.modelID ? StudioCharacterLoRA(modelID: $0.modelID, strength: rounded) : $0 }))
                    }
                    .frame(width: 58)
                    .help(t("Stärke 0 bis 2, meist 0,6 bis 1", "Strength 0 to 2, usually 0.6 to 1"))
                    Button("✕") { commit(json(loras.filter { $0.modelID != l.modelID })) }
                        .buttonStyle(.borderless)
                        .help(t("LoRA entfernen", "Remove LoRA"))
                }
            }
            if !available.isEmpty {
                Picker(t("LoRA", "LoRA"), selection: Binding(get: { "" }, set: { id in
                    guard !id.isEmpty else { return }
                    commit(json(loras + [StudioCharacterLoRA(modelID: id, strength: available.first { $0.id == id }?.strength ?? 0.8)]))
                })) {
                    Text(t("+ LoRA hinzufügen …", "+ Add LoRA …")).tag("")
                    ForEach(available) { m in Text("\(m.name) (\(m.place))").tag(m.id) }
                }
            } else if loras.isEmpty {
                Text(StudioLoRAs.all.isEmpty
                     ? t("Noch keine LoRA geladen: unter „Modelle“ laden oder eine eigene LoRA-Datei hinzufügen.",
                         "No LoRA downloaded yet: download one under \"Models\" or add your own LoRA file.")
                     : t("Keine der geladenen LoRAs passt hier.", "None of the downloaded LoRAs fits here."))
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
    }
}

// MARK: - Szene

/// Eigenschaften einer Szene. Konzept „NVAI im Fluss“, Bildschirm E (seit Mac 1.0, wie SceneProps in Inspector.tsx unter
/// Windows): oben Zustand und passender Knopf, Modell, Weg (Videoszenen), Prompt, was das Modell dazu kann, Takes;
/// Seltenes unter „Feineinstellung“; „Erzeugen“ und „In den Schnitt“ stehen fest unten. Vorher wanderten die Knöpfe mit
/// langen Eigenschaften nach unten.
private struct SceneInspector: View {
    @EnvironmentObject var state: AppState
    @ObservedObject var model: StudioModel
    let project: StudioProject
    let scene: StudioScene
    @State private var fineOpen = false
    @State private var promptFocus = 0

    private func update(_ params: StudioParams) {
        Task { await model.run("scene.update", ["id": .string(scene.id)].merging(params) { $1 }) }
    }

    private var lorasOff: [String] { (scene.params["loras_off"]?.arrayValue ?? []).compactMap(\.stringValue) }

    private var laneName: String {
        let n = StudioTimeline.laneNames[scene.lane] ?? (scene.lane, scene.lane)
        return t(n.0, n.1)
    }

    var body: some View {
        let c = model.flowCtx(project, state.flowModels, jobs: state.jobs)
        // mit aufgelöstem Anschluss-Marker (chain_from), wie Erzeugen ihn sieht
        let s = c.p.scenes.first { $0.id == scene.id } ?? scene
        let st = StudioFlow.sceneState(c, s)
        let est = model.estimates[s.id]
        let eta = FlowFormat.eta(est?.total)
        let video = s.lane == "video" && s.kind == "video"
        let way = StudioFlow.wayOf(s), server = StudioRemote.features(s)
        let startEta = video && [.start, .loop, .ends, .layout].contains(way) ? FlowFormat.eta(model.startEstimates[s.id]?.total) : ""
        let speaking = video && (server?.truthy("speaking_prompt") ?? false)
        let chainMarker = StudioCommands.resolvedChains(project)[scene.id]
        VStack(spacing: 0) {
            ScrollViewReader { reader in
                ScrollView {
                    VStack(alignment: .leading, spacing: 8) {
                        VStack(alignment: .leading, spacing: 6) {
                            HStack(alignment: .firstTextBaseline, spacing: 6) {
                                Text(verbatim: (s.lane == "video" ? StudioFlow.sceneRef(c.p, s.id) : StudioFlow.sceneNum(c.p, s.id)) + " ·")
                                    .font(.headline)
                                CommitField(label: "", value: scene.title) { update(["title": .string($0)]) }
                                FlowChip(text: st.label, tone: st.tone)
                            }
                            .padding(.trailing, StudioInspector.tallRoom)
                            SceneStateNote(model: model, p: c.p, s: s, st: st, eta: eta, startEta: startEta, expected: est?.seconds,
                                           onGenerate: generate, update: update,
                                           onWay: { w, to in update(StudioFlow.wayChange(scene, w, chainTo: to ?? (w == .chain ? StudioFlow.chainTarget(c.p, s) : nil))) })
                            if let error = scene.error, st.key != "error" {
                                Text(error).font(.caption).foregroundStyle(.red).textSelection(.enabled)
                            }
                            // Hinweise wie unter Windows (.st-hint, seit Mac 0.5.11): was bei Szenen von Hand leicht fehlt
                            ForEach(StudioGenerator.hints(project, scene, model.store.env), id: \.self) { hint in
                                Text(hint).font(.caption).fixedSize(horizontal: false, vertical: true)
                                    .padding(.leading, 8).padding(.vertical, 3)
                                    .frame(maxWidth: .infinity, alignment: .leading)
                                    .overlay(alignment: .leading) { Rectangle().fill(Color.orange).frame(width: 3) }
                            }
                            SceneModelLine(p: c.p, s: s, onPick: { update(["model_id": .string($0)]) }, onFollow: { update(["model_id": .null]) },
                                           onModelClick: {
                                fineOpen = true
                                DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { withAnimation { reader.scrollTo("fine", anchor: .top) } }
                            })
                        }
                        .id("state")
                        if video {
                            VStack(alignment: .leading, spacing: 6) {
                                SceneWayPicker(p: c.p, s: s, marker: chainMarker != nil) { w, target in
                                    update(StudioFlow.wayChange(scene, w, chainTo: w == .chain ? target ?? StudioFlow.chainTarget(c.p, s) : nil))
                                }
                                switch way {
                                case .start, .loop, .ends, .layout:
                                    SceneStartImageView(model: model, project: project, scene: scene, chained: false, startEta: startEta,
                                                        update: update)
                                    if way != .start { SceneWayExtras(model: model, project: project, scene: scene, way: way, update: update) }
                                case .chain:
                                    Text(SceneFocus.chainHint(s) + (chainMarker != nil
                                         ? " " + t("Den Anschluss setzt ein Anschluss-Marker.", "A chain marker sets the chain.") : ""))
                                        .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                                case .text:
                                    SceneKeptStart(scene: scene)
                                }
                            }
                            .id("way")
                            if server?.truthy("audio_input") ?? false {
                                SceneSpeechView(model: model, project: project, scene: scene, update: update).id("speech")
                            }
                        }
                        VStack(alignment: .leading, spacing: 4) {
                            CommitEditor(label: scene.lane == "video" ? t("Prompt: was zu sehen ist und wie es sich bewegt", "Prompt: what is seen and how it moves")
                                         : scene.lane == "voice" ? t("Text: was gesprochen wird", "Text: what is said")
                                         : t("Prompt: Klang, Stil, Tempo", "Prompt: sound, style, tempo"),
                                         value: scene.prompt,
                                         placeholder: speaking ? t("Darf leer bleiben: Das Modell lässt die Person die Aufnahme sprechen. Oder kurz, wie: Haltung, Gesten, Blick, Licht, Kamera. Der gesprochene Satz gehört nicht hierher.",
                                                                   "May stay empty: the model lets the person speak the recording. Or briefly how: posture, gestures, gaze, light, camera. The spoken line does not belong here.")
                                         : scene.lane == "video" ? t("Einstellung, Ort und Licht, Handlung, Kamera …", "Shot, place and light, action, camera …")
                                         : scene.lane == "voice" ? t("So, wie es gesprochen werden soll; die Szene wird so lang wie ihr Take.",
                                                                     "As it should be spoken; the scene takes the length of its take.")
                                         : t("z. B. „Ruhiges Klavier mit weichen Flächen. BPM: 80.“", "e.g. \"Calm piano with soft pads. BPM: 80.\""),
                                         focusOn: promptFocus) {
                                update(["prompt": .string($0)])
                            }
                            if scene.lane != "voice" { SceneExpandPrompt(model: model, scene: scene) }
                        }
                        .id("prompt")
                        if scene.lane == "video" && (scene.kind == "image" || (server?["references"]?.intValue ?? 0) > 0) {
                            SceneReferencesView(model: model, project: project, scene: scene, update: update)
                        }
                        if scene.lane == "voice" { VoiceInspector(project: project, scene: scene, update: update).id(scene.id) }
                        if scene.lane == "video" {
                            PropSection(id: "scene.style", title: t("Stil", "Style"), summary: SceneStyle.summary(project, scene)) {
                                SceneStyle(project: project, scene: scene, update: update)
                            }
                            PropSection(id: "scene.cast", title: t("Charakterkarten", "Character cards"), summary: SceneCastView.summary(project, scene), open: true) {
                                SceneCastView(model: model, project: project, scene: scene, update: update)
                            }
                            if scene.kind == "image" || [.start, .loop, .ends].contains(way) {
                                SceneStructure(model: model, project: project, scene: scene, update: update)
                            }
                            SceneSoundFrom(project: project, scene: scene, update: update)
                        }
                        SceneToggles(p: c.p, s: s, update: update)
                        SceneTakes(model: model, s: scene, attention: st.key == "choose").id("takes")
                        SceneTools(model: model, project: project, scene: scene, update: update)
                        DisclosureGroup(isExpanded: $fineOpen) {
                            fine(chainMarker: chainMarker != nil)
                        } label: {
                            Text(t("Feineinstellung", "Fine tuning")).font(.callout.weight(.semibold))
                        }
                        .id("fine")
                    }
                    .padding(.horizontal, 10).padding(.vertical, 8)
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
                .onChange(of: model.focusRequest) { _, req in show(req, reader) }
                .onAppear {
                    // Kam die Wahl mit einem Feld (großer Knopf), es zeigen, sobald die Eigenschaften stehen
                    let req = model.focusRequest
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { show(req, reader) }
                }
            }
            Divider()
            foot(c.p, s, st, eta: eta)
        }
    }

    /// Das Feld, um das es beim großen Knopf ging, in den Blick holen; jeder Wunsch nur einmal (sonst spränge es beim
    /// nächsten Wählen derselben Szene wieder dorthin)
    private func show(_ req: StudioModel.FocusRequest?, _ reader: ScrollViewProxy) {
        guard let req, req.scene == scene.id, model.focusRequest == req else { return }
        model.focusRequest = nil
        let anchor = ["takes", "way", "prompt", "speech"].contains(req.field) ? req.field : "state"
        withAnimation { reader.scrollTo(anchor, anchor: .top) }
        if req.field == "prompt" { promptFocus += 1 }
        if req.field == "model" { fineOpen = true }
    }

    /// Seltenes: Bahn, Art, Start, Dauer, Modell, Anschluss an eine andere Szene, Szene löschen
    @ViewBuilder private func fine(chainMarker: Bool) -> some View {
        VStack(alignment: .leading, spacing: 7) {
            Picker(t("Bahn", "Lane"), selection: Binding(get: { scene.lane }, set: { lane in
                update(["lane": .string(lane), "kind": .string(lane == "video" ? "video" : "audio")])
            })) {
                ForEach(Studio.lanes, id: \.self) { lane in
                    let n = StudioTimeline.laneNames[lane] ?? (lane, lane)
                    Text(t(n.0, n.1)).tag(lane)
                }
            }
            if scene.lane == "video" {
                Picker(t("Art", "Kind"), selection: Binding(get: { scene.kind }, set: { update(["kind": .string($0)]) })) {
                    Text(t("Videoclip", "Video clip")).tag("video")
                    Text(t("Standbild", "Still image")).tag("image")
                }
            }
            HStack {
                CommitField(label: t("Start (s)", "Start (s)"), value: formatSeconds(scene.start)) { v in
                    if let s = parseSeconds(v) { update(["start_s": .double(max(0, s))]) }
                }
                CommitField(label: t("Dauer (s)", "Duration (s)"), value: formatSeconds(scene.duration)) { v in
                    if let s = parseSeconds(v) { update(["duration_s": .double(max(0.1, s))]) }
                }
            }
            modelPicker
            if let seat = StudioRemote.seat(scene), let m = StudioRemote.flowModel(seat) { ModelTipLine(model: m) }
            if let seat = StudioRemote.seat(scene) {
                SceneServerFine(p: project, s: scene, seat: seat, update: update)
            }
            if scene.lane != "voice" {
                CommitField(label: t("Seed (leer = zufällig)", "Seed (empty = random)"),
                            value: scene.params["seed"]?.intValue.map(String.init) ?? "") { v in
                    let n = Int(v.trimmingCharacters(in: .whitespaces))
                    update(["params": .object(["seed": n.map { .int(max(0, $0)) } ?? .null])])
                }
            }
            if scene.lane == "video" {
                ForEach(StudioRemote.seat(scene) == nil ? project.settings.loras ?? [] : [], id: \.modelID) { l in
                    Toggle(t("LoRA des Projekts: \(StudioLoRAs.name(l.modelID))", "Project LoRA: \(StudioLoRAs.name(l.modelID))"),
                           isOn: Binding(get: { !lorasOff.contains(l.modelID) }, set: { on in
                               let off = on ? lorasOff.filter { $0 != l.modelID } : lorasOff + [l.modelID]
                               update(["params": .object(["loras_off": off.isEmpty ? .null : .array(off.map(JSONValue.string))])])
                           }))
                }
            }
            if scene.lane == "video" && scene.kind == "video" {
                let earlier = project.scenes.filter { $0.lane == "video" && $0.id != scene.id && $0.start < scene.start }
                Picker(t("Anschluss an", "Chain to"), selection: Binding(
                    get: { scene.chainFrom ?? StudioCommands.resolvedChains(project)[scene.id]?.from ?? "" },
                    set: { update(["chain_from": $0.isEmpty ? .null : .string($0)]) })) {
                    Text(t("keinen", "none")).tag("")
                    ForEach(earlier) { s in Text(s.title.isEmpty ? String(s.prompt.prefix(30)) : s.title).tag(s.id) }
                }
                .disabled(chainMarker)
            }
            Text(t("Bahn: \(laneName).", "Lane: \(laneName).")).font(.caption).foregroundStyle(.secondary)
            Button(t("Szene löschen", "Delete scene"), role: .destructive) { Task { await model.deleteScene(scene.id) } }
        }
        .padding(.top, 4)
    }

    /// Vorlagen ohne Take (Anschluss, gleiche Stimme) gehen mit; allein scheiterte die Szene an „braucht die vorherige
    /// Szene erst ein Video“
    private var batchIDs: [String] {
        guard let p = model.project else { return [scene.id] }
        return StudioFlow.withSources(StudioGenerator.withChains(p), [scene.id], model.store.env)
    }

    private func generate() {
        let ids = batchIDs
        Task { await model.generate(ids) }
    }

    /// Fester Fuß: Erzeugen mit Zeit, In den Schnitt
    private func foot(_ p: StudioProject, _ s: StudioScene, _ st: StudioFlow.SceneState, eta: String) -> some View {
        let busy = st.key == "running" || st.key == "waiting"
        let also = batchIDs.filter { $0 != scene.id }.map { StudioFlow.sceneRef(p, $0) }.joined(separator: ", ")
        let missing = StudioFlow.missingModel(s, state.flowModels) != nil
        let label = st.key == "running" ? t("Rechnet …", "Computing …")
            : st.key == "waiting" ? t("Wartet …", "Waiting …")
            : !also.isEmpty ? t("Erzeugen, \(also) zuerst", "Generate, \(also) first")
            : scene.take != nil ? t("Neu erzeugen", "Generate again") : t("Erzeugen", "Generate")
        let free = StudioRemote.features(s)?.truthy("speaking_prompt") ?? false
        let why = scene.prompt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && !free ? t("Erst einen Prompt schreiben", "Write a prompt first")
            : missing ? t("Erst das Modell laden (oben)", "Download the model first (above)")
            : st.key == "sound_missing" ? t("Erst einen Satz oder eine Aufnahme wählen (oben)", "Choose a line or a recording first (above)")
            : st.key == "end_missing" ? t("Erst ein Endbild wählen (oben)", "Choose an end image first (above)")
            : st.key == "layout_missing" ? t("Erst ein Layout-Video wählen (oben)", "Choose a layout video first (above)") : ""
        let inEditNow = StudioFlow.inEdit(p, s)
        let linked = p.clips.contains { $0.sceneID == s.id }
        return HStack(spacing: 8) {
            Button {
                generate()
            } label: {
                HStack(spacing: 6) {
                    Text(label).lineLimit(1)
                    if !eta.isEmpty && !busy { Text("· \(eta)").monospacedDigit().opacity(0.8) }
                }
                .frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent).tint(.green)
            .disabled(busy || !why.isEmpty)
            .help(why.isEmpty ? FlowFormat.source(model.estimates[s.id]) : why)
            Button(inEditNow ? t("Im Schnitt", "In the edit") : t("In den Schnitt", "Into the edit")) {
                Task { await model.conform(only: [s.id]) }
            }
            .disabled(s.take == nil || inEditNow)
            .help(inEditNow ? t("Dieser Take liegt schon im Schnitt", "This take is already in the edit")
                  : linked ? t("Den Clip im Schnitt gegen diesen Take tauschen (fragt nach, wenn er geschnitten ist)",
                               "Swap the clip in the edit for this take (asks if it was trimmed)")
                  : t("Diese Szene in den Schnitt legen", "Put this scene into the edit"))
        }
        .padding(.horizontal, 10).padding(.vertical, 8)
        .background(Color.secondary.opacity(0.07))
    }

    /// Modell-ID der Szene, die es auf diesem Mac nicht gibt (etwa MiniMax H3 aus einem Windows-Projekt), sonst nil
    private var foreignVideo: String? {
        guard scene.lane == "video", scene.kind != "image", let id = scene.modelID, VideoCatalog.model(id) == nil,
              StudioRemote.seat(scene) == nil else { return nil }
        return id
    }

    /// Geladene Modelle für diese Szene auf den angemeldeten Remote-GPUs
    private var remoteChoices: [(id: String, name: String)] {
        let kind = StudioFlow.modelKind(scene)
        guard kind != "speech" else { return [] }
        var out: [(id: String, name: String)] = []
        for s in RemoteWhere.ready {
            for m in RemoteModels.shared.ready(s.id) where m.kind == kind && !RemoteWhere.isLocal(m.id) && !out.contains(where: { $0.id == m.id }) {
                out.append((m.id, "\(m.name) · Remote: \(s.name)"))
            }
        }
        // Das Projekt nennt eine andere Fassung als die, die dort liegt: „NVFP4 → INT8“
        if let v = StudioRemote.version(scene), let x = StudioRemote.seat(scene), let m = RemoteKit.shared?.model(x.model) { out.insert((v.id, "\(v.named) → \(m.name)"), at: 0) }
        return out
    }

    /// Erste Zeile der Modellwahl: ohne eigenes Modell rechnet die Szene mit dem des Servers bzw. dem aktiven dieses Macs
    private func followText(_ local: String) -> String {
        guard let seat = StudioRemote.seat(lane: scene.lane, kind: scene.kind, model: nil) else {
            return t("aktives Modell (\(local))", "active model (\(local))")
        }
        return t("wie „Wo rechnen?“ (\(StudioRemote.flowModel(seat)?.short ?? seat.model) · \(seat.name))",
                 "as \"Where to compute?\" (\(StudioRemote.flowModel(seat)?.short ?? seat.model) · \(seat.name))")
    }

    @ViewBuilder private var modelPicker: some View {
        // Ein Modell, das hier nicht zur Wahl steht (etwa die Vorwahl einer Videoszene, die dann Standbild wurde), zeigt
        // „aktives Modell“: damit rechnet die Szene dann auch
        if scene.kind == "image" {
            let installed = Models.all.filter { $0.installed }.map { (id: $0.id, name: $0.name) } + remoteChoices
            let current = installed.contains { $0.id == scene.modelID } ? scene.modelID ?? "" : ""
            Picker(t("Modell", "Model"), selection: Binding(get: { current }, set: { update(["model_id": $0.isEmpty ? .null : .string($0)]) })) {
                Text(followText(Models.active.name)).tag("")
                ForEach(installed, id: \.id) { m in Text(m.name).tag(m.id) }
            }
        } else if scene.lane == "video" && (VideoCatalog.installedModels.count > 1 || foreignVideo != nil || !remoteChoices.isEmpty) {
            // mehrere Videomodelle geladen (2B, 13B): je Szene wählbar, ohne Wahl das aktive; auch bei einem geladenen,
            // wenn die Szene ein Modell trägt, das es hier nicht gibt (Windows-Projekt): sonst ließ es sich nicht ändern
            let installed = VideoCatalog.installedModels.map { (id: $0.id, name: $0.name) } + remoteChoices
            let current = installed.contains { $0.id == scene.modelID } ? scene.modelID ?? "" : ""
            Picker(t("Modell", "Model"), selection: Binding(get: { current }, set: { update(["model_id": $0.isEmpty ? .null : .string($0)]) })) {
                Text(followText(VideoCatalog.active.name)).tag("")
                ForEach(installed, id: \.id) { m in Text(m.name).tag(m.id) }
            }
            if let foreign = foreignVideo {
                Text(t("\(StudioRepair.foreignName(foreign)) gibt es auf diesem Mac nicht; gerechnet wird mit dem gewählten Modell. „Projekt prüfen …“ räumt die alten Einstellungen auf.",
                       "\(StudioRepair.foreignName(foreign)) does not exist on this Mac; the chosen model computes. \"Check project …\" cleans up the old settings."))
                    .font(.caption).foregroundStyle(.orange)
            }
        } else if scene.lane != "voice", !remoteChoices.isEmpty {
            // Musik und Klang: Stable Audio 3 dieses Macs oder ein Tonmodell der Remote-GPU
            let installed = (AudioCatalog.installed ? [(id: AudioCatalog.id, name: "Stable Audio 3")] : []) + remoteChoices
            let current = installed.contains { $0.id == scene.modelID } ? scene.modelID ?? "" : ""
            Picker(t("Modell", "Model"), selection: Binding(get: { current }, set: { update(["model_id": $0.isEmpty ? .null : .string($0)]) })) {
                Text(followText("Stable Audio 3")).tag("")
                ForEach(installed, id: \.id) { m in Text(m.name).tag(m.id) }
            }
        } else {
            LabeledContent(t("Modell", "Model"), value: scene.lane == "video" ? VideoCatalog.active.name
                           : scene.lane == "voice" ? "Qwen3-TTS" : "Stable Audio 3")
                .font(.callout)
        }
    }
}

/// „Prompt ausbauen“ in den Eigenschaften einer Szene (seit Mac 0.5.11, wie ExpandPrompt in Inspector.tsx unter Windows
/// seit 0.5.30): Videoclips mit dem Ziel Video, Standbilder mit dem Ziel Bild; Musik und Klang nur ins Englische
/// übertragen (zum Ausbauen hat der Mac dafür kein Ziel). Ersetzt den Prompt, ⌘Z holt den alten zurück.
private struct SceneExpandPrompt: View {
    @ObservedObject var model: StudioModel
    let scene: StudioScene
    @State private var busy = false
    @State private var error: String?

    private var target: PromptTarget { scene.lane != "video" ? .translate : scene.kind == "image" ? .image : .video }

    /// Server, der den Text schreibt: der, auf dem die Szene rechnet; ohne Schreibmodell hier auch für Szenen dieses Macs
    private var seat: StudioRemote.Seat? {
        StudioRemote.seat(scene) ?? (Models.expansionModel == nil ? RemoteStore.shared.active.flatMap { a in
            a.usable ? StudioRemote.Seat(server: a.id, name: a.name, model: "", installed: true) : nil
        } : nil)
    }

    var body: some View {
        let seat = seat
        let translate = seat == nil && target == .translate
        VStack(alignment: .leading, spacing: 2) {
            HStack(spacing: 6) {
                Button(busy ? (translate ? t("Überträgt …", "Translating …") : t("Baut aus …", "Expanding …"))
                       : (translate ? t("Ins Englische übertragen", "Translate into English") : t("Prompt ausbauen", "Expand prompt"))) {
                    Task { await expand() }
                }
                .disabled(busy || (seat == nil && Models.expansionModel == nil))
                .help(seat.map { x in t("Schreibt auf \(x.name) aus deiner Idee, in jeder Sprache, den vollen Text für diese Szene. Rechnet dort gerade etwas, wartet es dahinter. Danach lesen und Erfundenes streichen; ⌘Z holt den alten zurück.",
                                     "Writes the full text for this scene on \(x.name) from your idea in any language. If something is computing there, it waits behind it. Read it afterwards and remove anything invented; ⌘Z brings back the old one.") } ?? (translate
                      ? t("Überträgt den Prompt treu ins Englische (Qwen3 aus FLUX.2 Klein); ⌘Z holt den alten zurück.",
                          "Translates the prompt faithfully into English (Qwen3 from FLUX.2 Klein); ⌘Z brings back the old one.")
                      : t("Baut den Prompt zur vollen Beschreibung aus und überträgt ihn ins Englische (Qwen3 aus FLUX.2 Klein). Danach lesen und Erfundenes streichen; ⌘Z holt den alten zurück.",
                          "Expands the prompt into a full description and translates it into English (Qwen3 from FLUX.2 Klein). Read it afterwards and remove anything invented; ⌘Z brings back the old one.")))
                if busy { ProgressView().controlSize(.small) }
            }
            .font(.callout)
            if seat == nil, Models.expansionModel == nil {
                Text(t("Prompt ausbauen braucht FLUX.2 Klein (unter „Modelle“).", "Expand prompt needs FLUX.2 Klein (under \"Models\")."))
                    .font(.caption).foregroundStyle(.secondary)
            }
            if let error { Text(error).font(.caption).foregroundStyle(.red).textSelection(.enabled) }
        }
    }

    private func written(_ prompt: String) async throws -> String {
        guard let x = seat, let p = model.project, let s = p.scenes.first(where: { $0.id == scene.id }) else {
            return try await JobQueue.expandAndWait(prompt, target: target).expanded
        }
        let chained = s.chainFrom != nil || StudioCommands.resolvedChains(p)[s.id] != nil
        let to = StudioRemote.textTarget(s, x, chained: chained)
        return try await RemoteExpand.run(x.server, prompt: prompt, target: to, size: (p.settings.width, p.settings.height),
                                          people: to.hasPrefix("scene") ? StudioRemote.people(p, s) : "", references: StudioRemote.textReferences(s, target: to)).text
    }

    private func expand() async {
        busy = true
        error = nil
        defer { busy = false }
        // Fokus abgeben (seit 1.8.2): Ein Klick auf den Knopf nimmt dem Feld auf dem Mac den Fokus nicht; es übernähme den
        // ausgebauten Text sonst nicht und schriebe beim Verlassen den alten zurück
        NSApp.keyWindow?.makeFirstResponder(nil)
        await model.commitEdits()  // ein eben getippter Prompt zuerst
        let id = scene.id
        let target = target
        guard let prompt = model.project?.scenes.first(where: { $0.id == id })?.prompt.trimmingCharacters(in: .whitespacesAndNewlines),
              !prompt.isEmpty else {
            error = t("Die Szene hat noch keinen Prompt.", "The scene has no prompt yet.")
            return
        }
        do {
            let text = try await written(prompt).trimmingCharacters(in: .whitespacesAndNewlines)
            // Inzwischen weitergetippt oder anderswo geändert (seit 1.8.2, wie unter Windows): nichts überschreiben
            let now = model.project?.scenes.first(where: { $0.id == id })?.prompt.trimmingCharacters(in: .whitespacesAndNewlines)
            if now != prompt || model.hasPendingEdits {
                error = t("Der Prompt wurde inzwischen geändert; der ausgebaute Text ist nicht übernommen.",
                          "The prompt was changed in the meantime; the expanded text was not applied.")
                return
            }
            if !text.isEmpty, model.project?.scenes.contains(where: { $0.id == id }) == true {
                await model.run("scene.update", ["id": .string(id), "prompt": .string(text)])
            }
        } catch {
            self.error = error.localizedDescription
        }
    }
}

/// Ton- und Videomaterial eines Projekts, das als Stimmvorlage taugt (Takes, Clips, Aufnahmen der Figuren).
enum StudioRecordings {
    static func of(_ project: StudioProject) -> [String] {
        let ids = project.scenes.flatMap(\.takes) + project.clips.map(\.assetID) + project.characters.compactMap(\.voiceAssetID)
        var seen = Set<String>()
        return ids.filter { id in
            guard seen.insert(id).inserted else { return false }
            let kind = project.media[id]?.kind ?? StudioMediaCache.shared.get(id)?.kind
            return kind == "audio" || kind == "video"
        }
    }

    /// Ton und Videos des Projekts zur Wahl unter „aus einer Aufnahme“, auch hochgeladene, die noch keine Szene nutzt
    @MainActor
    static func files(_ project: StudioProject) -> [AssetRecord] {
        var seen = Set<String>()
        let here = of(project).compactMap { AssetSnapshot.shared.get($0) }
        let state = AppState.shared
        let added = (state.mediaUploads + state.audios).filter { $0.meta["studio_project"]?.stringValue == project.id }
        return (here + added).filter { seen.insert($0.id).inserted }
    }

    /// Eigene Aufnahmen, die das Projekt benutzt oder aus einem Paket mitbrachte
    @MainActor
    static func own(_ project: StudioProject) -> [AssetRecord] {
        var seen = Set<String>()
        let used = project.scenes.compactMap { $0.params["voice_asset_id"]?.stringValue } + project.characters.compactMap(\.voiceAssetID)
        let brought = AppState.shared.mediaUploads.filter { $0.meta["studio_project"]?.stringValue == project.id }
        return (used.compactMap { AssetSnapshot.shared.get($0) } + brought).filter { VoiceLibrary.isOwn($0) && seen.insert($0.id).inserted }
    }

    static func label(_ id: String) -> String {
        guard let a = AssetSnapshot.shared.get(id) else { return id }
        return VoiceLibrary.isOwn(a) ? VoiceLibrary.name(a) : StudioMaterial.label(a)
    }

    static func sceneName(_ project: StudioProject, _ id: String) -> String {
        guard let s = project.scenes.first(where: { $0.id == id }) else { return id }
        return !s.title.isEmpty ? s.title : (!s.prompt.isEmpty ? Studio.brief(s.prompt) : s.id)
    }

    /// Woher die Stimme einer Figur kommt, in einem Satz (wie voiceSummary unter Windows).
    static func voiceSummary(_ project: StudioProject, _ c: StudioCharacter, sceneID: String? = nil) -> String {
        if let from = c.voiceFrom, from != sceneID {
            let name = sceneName(project, from)
            return t("Stimme wie der Take von „\(name)“.", "Voice like the take of \"\(name)\".")
        }
        if let asset = c.voiceAssetID {
            let name = Studio.brief(label(asset))
            return t("Stimme aus der Aufnahme „\(name)“.", "Voice from the recording \"\(name)\".")
        }
        return c.voice.isEmpty ? t("Ohne Beschreibung: das Modell wählt eine Stimme.", "No description: the model picks a voice.")
                               : t("Stimme: \(c.voice)", "Voice: \(c.voice)")
    }
}

/// Stimme einer Sprecher-Szene (seit 0.5.3, wie unter Windows): beschreiben, die einer Figur (seit 0.5.5), gleich wie
/// eine andere Sprecher-Szene (deren gewählter Take mit seinem Text) oder aus einer Aufnahme des Projekts; dazu die
/// Sprache (bei einer Figur deren Sprache).
/// Referenzbilder eines Standbilds (seit Mac 0.5.15, wie „Vorlagen und Zusätze“ im Windows-Studio seit 0.5.40): was das
/// gewählte Bildmodell laut features.references nimmt (FLUX.2 Klein drei). Bilder aus dem Material hierher ziehen, aus dem
/// Projektordner oder von der Festplatte; ein Klick entfernt sie. Nimmt das Modell keine, bleibt Gewähltes sichtbar.
private struct SceneReferencesView: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject
    let scene: StudioScene
    let update: (StudioParams) -> Void
    @State private var assets: [AssetRecord] = []
    @State private var choices: [AssetRecord] = []
    @State private var hover = false

    private var ids: [String] { (scene.params["reference_asset_ids"]?.arrayValue ?? []).compactMap(\.stringValue) }

    var body: some View {
        let seat = StudioRemote.seat(scene), local = Models.find(scene.modelID) ?? Models.active
        let entry = (name: seat.flatMap(StudioRemote.flowModel)?.short ?? local.name, remote: seat != nil)
        let limit = entry.remote ? StudioRemote.features(scene)?["references"]?.intValue ?? 0 : local.features["references"] as? Int ?? 0
        if limit > 0 || !ids.isEmpty {
            VStack(alignment: .leading, spacing: 4) {
                Text(t("Referenzbilder", "Reference images") + (limit > 0 ? " (\(ids.count)/\(limit))" : ""))
                    .font(.caption).foregroundStyle(.secondary)
                ZStack {
                    RoundedRectangle(cornerRadius: 6)
                        .strokeBorder(hover ? Color.green : Color.secondary.opacity(0.4),
                                      style: StrokeStyle(lineWidth: hover ? 2 : 1, dash: ids.isEmpty ? [4] : []))
                    if ids.isEmpty {
                        Text(t("Bild aus dem Material hierher ziehen", "Drag a picture from the media here"))
                            .font(.caption).foregroundStyle(.secondary).padding(8)
                    } else {
                        LazyVGrid(columns: [GridItem(.adaptive(minimum: 86), spacing: 6)], spacing: 6) {
                            ForEach(assets, id: \.id) { a in
                                Button { set(ids.filter { $0 != a.id }) } label: {
                                    AssetThumbnail(asset: a, maxSide: 240).frame(maxWidth: .infinity, maxHeight: 64)
                                        .overlay(alignment: .topTrailing) {
                                            Image(systemName: "xmark.circle.fill").font(.caption).padding(3)
                                        }
                                }
                                .buttonStyle(.plain)
                                .help(t("Klick entfernt es", "Click to remove it"))
                            }
                        }
                        .padding(5)
                    }
                }
                .frame(maxWidth: .infinity, minHeight: 44)
                .dropDestination(for: String.self) { dropped, _ in
                    guard let id = dropped.first, limit > 0, !id.hasPrefix(StudioFlowBar.dragPrefix) else { return false }
                    Task { await add(id, limit) }
                    return true
                } isTargeted: { hover = $0 && limit > 0 }
                HStack(spacing: 6) {
                    if limit > 0 {
                        Menu(t("Aus dem Projektordner …", "From the project folder …")) {
                            if choices.isEmpty { Text(t("Keine Bilder im Projektordner", "No pictures in the project folder")) }
                            ForEach(choices, id: \.id) { a in
                                Button(a.prompt.isEmpty ? a.filename : Studio.brief(a.prompt, 48)) { Task { await add(a.id, limit) } }
                            }
                        }
                        .fixedSize()
                        .disabled(ids.count >= limit)
                        Button(t("Datei …", "File …")) { pickFile(limit) }.disabled(ids.count >= limit)
                    }
                    if !ids.isEmpty { Button(t("Entfernen", "Remove")) { set([]) } }
                }
                .font(.callout)
                if limit == 0 || ids.count > limit {
                    Text(limit == 0
                         ? t("\(entry.name) nimmt keine Referenzbilder: entfernen oder ein anderes Modell wählen.",
                             "\(entry.name) takes no reference images: remove them or choose another model.")
                         : t("\(entry.name) nimmt höchstens \(limit).", "\(entry.name) takes at most \(limit)."))
                        .font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
                } else {
                    Text(t("Im Prompt nennen, zum Beispiel „The person from the first image …“.",
                           "Name them in the prompt, for example \"The person from the first image …\"."))
                        .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                }
            }
            .task(id: ids.joined(separator: ",") + "|" + project.id) { await load() }
        }
    }

    private func set(_ list: [String]) {
        update(["params": .object(["reference_asset_ids": .array(list.map { .string($0) })])])
    }

    private func load() async {
        var found: [AssetRecord] = []
        for id in ids { if let a = await AssetStore.shared.get(id) { found.append(a) } }
        assets = found
        choices = await AssetStore.shared.list(limit: 5000)
            .filter { $0.meta["studio_project"]?.stringValue == project.id && SceneStartImageView.isPicture($0) }
    }

    /// Nur Bilder, jedes einmal; das Bild kommt dabei in den Projektordner
    private func add(_ id: String, _ limit: Int) async {
        guard let a = await AssetStore.shared.get(id), SceneStartImageView.isPicture(a) else {
            model.notice = t("Als Referenz geht nur ein Bild.", "Only a picture works as a reference.")
            return
        }
        guard !ids.contains(id), ids.count < limit else { return }
        await AssetStore.shared.tag([id], project: project.id)
        set(ids + [id])
    }

    private func pickFile(_ limit: Int) {
        guard let url = Panels.chooseImage(t("Referenzbild wählen", "Choose a reference image")),
              let data = try? Data(contentsOf: url) else { return }
        Task {
            do {
                let record = try await AssetStore.shared.addUpload(data: data, originalName: url.lastPathComponent)
                await add(record.id, limit)
            } catch {
                model.problem = error.localizedDescription
            }
        }
    }
}

/// Startbild einer Videoszene (seit Mac 0.5.6, wie StartImage in Inspector.tsx unter Windows seit 0.5.27): ein Bild
/// aus dem Material hierher ziehen, aus dem Projektordner wählen oder von der Festplatte laden; entfernen. Bei einem
/// Anschluss kommt das Startbild aus der Szene davor, dann nur ein Hinweis. Seit Mac 1.0 läuft „Startbild erzeugen“ über
/// das Studio (`startRuns`): Zustand auf der Karte, Zeit am Knopf, die Varianten bleiben beim Wechsel der Szene.
private struct SceneStartImageView: View {
    @EnvironmentObject var state: AppState
    @ObservedObject var model: StudioModel
    let project: StudioProject
    let scene: StudioScene
    let chained: Bool
    /// „≈ 40 s“ für „Startbild erzeugen“
    var startEta = ""
    let update: (StudioParams) -> Void
    @State private var asset: AssetRecord?
    @State private var pixels: (width: Int, height: Int)?
    @State private var choosing = false
    @State private var hover = false

    private var assetID: String? { scene.params["image_asset_id"]?.stringValue.flatMap { $0.isEmpty ? nil : $0 } }
    private var run: StudioFlow.StartRun? { model.startRuns[scene.id] }

    static func isPicture(_ a: AssetRecord) -> Bool {
        a.kind == "image" || (a.kind == "upload"
            && ["png", "jpg", "jpeg", "webp", "heic", "tif", "tiff"].contains((a.filename as NSString).pathExtension.lowercased()))
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(t("Startbild", "Start image")).font(.caption).foregroundStyle(.secondary)
            if chained {
                Text(t("Kommt aus dem Anschluss: das letzte Bild der Szene davor.",
                       "Comes from the chain: the last frame of the scene before."))
                    .font(.caption).foregroundStyle(.secondary)
            } else {
                // Der Bild-Encoder fehlt (ältere Installation von LTX-Video): an Ort und Stelle nachrüsten
                let video = StudioGenerator.videoModel(scene)
                if StudioRemote.seat(scene) == nil && video.installed && !video.encoderInstalled {
                    let download = state.jobs.first { $0.downloadModelID == video.id && !$0.isFinished }
                    SceneNote(text: t("Das Startbild braucht den Bild-Encoder von LTX-Video: 1,4 GB Download, danach 0,46 GB auf der Platte.",
                                      "A start image needs LTX-Video's image encoder: 1.4 GB download, then 0.46 GB on disk.")) {
                        if let download {
                            ProgressView(value: download.progress).tint(.green)
                        } else {
                            Button(t("Startbild nachrüsten", "Add start image")) {
                                Task { _ = await JobQueue.shared.submitVideoDownload(video.id); await state.refresh() }
                            }
                            .controlSize(.small)
                        }
                    }
                }
                ZStack {
                    RoundedRectangle(cornerRadius: 6)
                        .strokeBorder(hover ? Color.green : Color.secondary.opacity(0.4),
                                      style: StrokeStyle(lineWidth: hover ? 2 : 1, dash: asset == nil ? [4] : []))
                    if let asset {
                        AssetThumbnail(asset: asset, maxSide: 400).padding(3)
                            .overlay(alignment: .topTrailing) { Text(verbatim: "⛶").foregroundStyle(.white).shadow(radius: 2).padding(7) }
                            .contentShape(Rectangle()).onTapGesture { large(asset.id) }
                            .accessibilityAddTraits(.isButton).help(t("Klick: groß ansehen", "Click: view large"))
                    } else if assetID != nil {
                        Text(t("Das Bild fehlt (gelöscht?).", "The image is missing (deleted?).")).font(.caption).foregroundStyle(.orange).padding(8)
                    } else {
                        Text(t("Bild aus dem Material hierher ziehen", "Drag a picture from the media here"))
                            .font(.caption).foregroundStyle(.secondary).padding(8)
                    }
                }
                .frame(maxWidth: .infinity, minHeight: 56, maxHeight: 150)
                .dropDestination(for: String.self) { ids, _ in
                    guard let id = ids.first, !id.hasPrefix(StudioFlowBar.dragPrefix) else { return false }
                    Task { await use(id) }
                    return true
                } isTargeted: { hover = $0 }
                if let before = StudioPlace.offered(project, scene) {
                    Toggle(t("Gleicher Ort wie in \(StudioFlow.sceneRef(project, before.id))", "Same place as in \(StudioFlow.sceneRef(project, before.id))"),
                           isOn: Binding(get: { scene.params.truthy("same_place") }, set: { on in
                               update(["params": .object(on ? ["same_place": .bool(true), "controlnet_image_asset_id": .null] : ["same_place": .null])])
                           }))
                        .toggleStyle(.checkbox).font(.callout)
                        .help(t("Das Startbild entsteht aus dem letzten Bild der Szene davor: gleicher Raum, gleiche Kamera, gleiches Licht. Neu kommen nur Figuren dazu, die dort noch nicht zu sehen sind, und was der Text beschreibt.",
                                "The start image is made from the last frame of the scene before: same room, same camera, same light. Only characters who are not in it yet are added, and whatever the text describes."))
                }
                HStack(spacing: 6) {
                    Button(choosing ? t("Auswahl schließen", "Close the selection") : t("Auswählen oder hochladen …", "Choose or upload …")) { choosing.toggle() }
                    if assetID != nil {
                        Button(t("Entfernen", "Remove")) { update(["params": .object(["image_asset_id": .null])]) }
                    }
                }
                .font(.callout)
                if let asset, Self.isPicture(asset) {
                    let off = offShape && run?.status != "running"
                    Button { model.extending = .init(scene: scene.id, asset: asset.id) } label: {
                        Label(t("Erweitern", "Extend picture"), systemImage: "arrow.up.left.and.arrow.down.right")
                    }
                        .font(.callout).disabled(run?.status == "running")
                        .overlay { if off { RoundedRectangle(cornerRadius: 6).stroke(Color.green, lineWidth: 1.2).allowsHitTesting(false) } }
                        .help(t("Das Bild über seine Ränder hinaus weitermalen, bis es das Format des Projekts füllt. Das Ergebnis wird das Startbild.",
                                "Paint the picture beyond its edges until it fills the project format. The result becomes the start image."))
                    if off {
                        Text(t("Das Bild hat ein anderes Format als das Projekt und wird für den Clip beschnitten. „Erweitern“ malt stattdessen die fehlenden Ränder dazu.",
                               "The picture has a different shape than the project and gets cropped for the clip. \"Extend picture\" paints the missing borders instead."))
                            .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                    }
                }
                // „Startbild erzeugen“ (seit Mac 0.5.11, wie unter Windows seit 0.5.30): zwei Varianten wie im Assistenten
                HStack(spacing: 6) {
                    let busy = run?.status == "running"
                    Button(busy ? run?.extends == true ? t("Erweitert das Bild …", "Extending the picture …") : t("Erzeugt zwei Varianten …", "Generating two variants …")
                           : startEta.isEmpty ? t("Startbild erzeugen", "Generate start image")
                           : t("Startbild erzeugen · \(startEta)", "Generate start image · \(startEta)")) {
                        model.startImages([scene.id])
                    }
                    .disabled(busy || scene.prompt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                    .help(t("Zwei Varianten aus dem Prompt der Szene, wie die Startbilder des Assistenten: mit den Figuren der Szene (ihre LoRAs), ohne die Sätze über Ton, ohne schwarze Balken. Beide landen im Projektordner; die erste wird das Startbild.",
                            "Two variants from the scene prompt, like the start images of the assistant: with the characters of the scene (their LoRAs), without the sentences about sound, without black bars. Both go into the project folder; the first becomes the start image."))
                    if busy { ProgressView().controlSize(.small) }
                }
                .font(.callout)
                if let error = run?.error { Text(error).font(.caption).foregroundStyle(.red).textSelection(.enabled) }
                if let variants = run?.variants, variants.count > 1 {
                    let found = variants.compactMap(AssetSnapshot.shared.get)
                    HStack(spacing: 6) {
                        ForEach(found) { a in
                            PickTile(assetID: a.id, chosen: a.id == assetID, help: a.prompt) { Task { await use(a.id) } } zoom: { large(a.id) }
                                .frame(maxWidth: 220)
                        }
                    }
                    HStack {
                        CompareButton(assets: found, title: t("Startbild", "Start image"), chosen: { [id = scene.id] in Self.chosen(id) },
                                      chooseLabel: t("Als Startbild wählen", "Use as start image")) { id in Task { await use(id) } }
                    }
                    .controlSize(.small)
                }
                if choosing {
                    FolderPick(home: project.id, selected: assetID.map { [$0] } ?? [], pickLabel: t("Als Startbild wählen", "Use as start image")) { ids in
                        guard let id = ids.last else { return }
                        choosing = false
                        Task { await use(id) }
                    }
                }
                StudioReframePanel(model: model, project: project, scene: scene)
                Text(t("Der Clip beginnt mit diesem Bild; mit einer Figur sieht sie so in jeder Szene gleich aus.",
                       "The clip begins with this picture; with a character, it looks the same in every scene."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
        }
        .task(id: (assetID ?? "") + "|" + project.id) { await load() }
    }

    private func load() async {
        asset = nil
        pixels = nil
        guard let id = assetID, let a = await AssetStore.shared.get(id) else { return }
        pixels = ImageFiles.pixelSize(AssetStore.shared.fileURL(a.filename))
        asset = a
    }

    /// Anderes Format als das Projekt (Hochkant-Foto in einem 16:9-Film): Das Videomodell schnitte es zu
    private var offShape: Bool {
        guard let (w, h) = pixels, w > 0, h > 0 else { return false }
        return abs(log(Double(w) / Double(h)) - log(Double(project.settings.width) / Double(max(1, project.settings.height)))) > 0.06
    }

    private static func chosen(_ id: String) -> [String] {
        StudioModel.shared.project?.scenes.first { $0.id == id }?.params["image_asset_id"]?.stringValue.map { [$0] } ?? []
    }

    /// Startbild und erzeugte Varianten über dem ganzen Fenster
    private func large(_ id: String) {
        let ids = (assetID.map { [$0] } ?? []) + (run?.variants ?? []).filter { $0 != assetID }, sid = scene.id
        StageDesk.shared.show = .init(
            ids: { ids }, start: ids.firstIndex(of: id) ?? 0, chosen: { Self.chosen(sid) },
            heading: { _, chosen in chosen ? t("Startbild", "Start image") : t("Variante", "Variant") }, text: { $0.prompt },
            pickLabel: t("Als Startbild wählen", "Use as start image"), pick: { id in Task { await use(id) } })
    }

    /// Nur Bilder; das Bild kommt dabei in den Projektordner (wie unter Windows)
    private func use(_ id: String) async {
        guard let a = await AssetStore.shared.get(id), Self.isPicture(a) else {
            model.notice = t("Als Startbild geht nur ein Bild.", "Only a picture works as a start image.")
            return
        }
        await AssetStore.shared.tag([id], project: project.id)
        // Schleife, Start und Ende und Layout behalten ihren Weg, sie brauchen das Startbild auch
        let way = StudioFlow.wayOf(scene)
        update(["params": .object(["image_asset_id": .string(id), "way": .string(way == .text || way == .chain ? "start" : way.rawValue)])])
    }

}

private struct VoiceInspector: View {
    let project: StudioProject
    let scene: StudioScene
    let update: (StudioParams) -> Void

    private var character: StudioCharacter? {
        guard let id = scene.params["character"]?.stringValue else { return nil }
        return project.characters.first { $0.id == id }
    }
    private var source: String {
        if character != nil { return "character" }
        if !(scene.params["voice_from"]?.stringValue ?? "").isEmpty { return "scene" }
        if !(scene.params["voice_asset_id"]?.stringValue ?? "").isEmpty { return "asset" }
        return "describe"
    }
    private var others: [StudioScene] { project.scenes.filter { $0.lane == "voice" && $0.id != scene.id } }

    @State private var open: String? = LaunchOptions.voiceWay

    private func set(_ params: StudioParams) { update(["params": .object(params)]) }

    private func choose(_ way: String) {
        guard way != "record", way != "asset" else { return }  // erst mit einer Aufnahme ändert sich etwas
        let first = project.characters.first?.id, other = others.first?.id
        set(["character": way == "character" ? first.map(JSONValue.string) ?? .null : .null,
             "voice_from": way == "scene" ? other.map(JSONValue.string) ?? .null : .null, "voice_asset_id": .null])
    }

    private func pick(_ p: VoicePick) {
        var params: StudioParams = ["character": .null, "voice_from": .null, "voice_asset_id": .string(p.id), "voice_text": .string(p.said)]
        if let spoken = p.language { params["language"] = .string(spoken) }
        set(params)
    }

    var body: some View {
        // Selbst aufnehmen und „Meine Stimmen“ seit 1.11.0, wie VoiceSelect und VoiceSample unter Windows
        VoiceSourceFields(files: StudioRecordings.files(project), only: StudioRecordings.own(project), source: source,
                          assetID: source == "asset" ? scene.params["voice_asset_id"]?.stringValue : nil,
                          said: scene.params["voice_text"]?.stringValue ?? "", accent: scene.params["accent"]?.stringValue ?? "keep",
                          language: scene.params["language"]?.stringValue ?? "auto", open: $open, choose: choose, pick: pick,
                          changeText: { set(["voice_text": .string($0)]) }, changeAccent: { set(["accent": .string($0)]) },
                          added: { await AssetStore.shared.tag([$0.id], project: project.id) }) {
            if !project.characters.isEmpty || source == "character" { Text(t("einer Figur …", "of a character …")).tag("character") }
            if !others.isEmpty || source == "scene" { Text(t("gleich wie Szene …", "same as scene …")).tag("scene") }
        }
        switch open == nil ? source : "asset" {
        case "character":
            if let character {
                Picker(t("Figur", "Character"), selection: Binding(
                    get: { character.id },
                    set: { update(["params": .object(["character": .string($0)])]) })) {
                    ForEach(project.characters) { c in Text(c.name).tag(c.id) }
                }
                Text(StudioRecordings.voiceSummary(project, character, sceneID: scene.id))
                    .font(.caption).foregroundStyle(.secondary)
            }
        case "scene":
            Picker(t("Gleiche Stimme wie", "Same voice as"), selection: Binding(
                get: { scene.params["voice_from"]?.stringValue ?? "" },
                set: { update(["params": .object(["voice_from": $0.isEmpty ? .null : .string($0)])]) })) {
                ForEach(others) { s in Text(s.title.isEmpty ? String(s.prompt.prefix(30)) : s.title).tag(s.id) }
            }
            Text(t("Vorlage ist die Aufnahme, aus der sie spricht, sonst ihr gewählter Take; ohne Take wird sie zuerst erzeugt.",
                   "The reference is the recording it speaks from, otherwise its chosen take; without a take it is generated first."))
                .font(.caption).foregroundStyle(.secondary)
        case "asset":
            EmptyView()  // steht schon in VoiceSourceFields
        default:
            CommitEditor(label: t("Beschreibung der Stimme", "Description of the voice"),
                         value: scene.params["voice"]?.stringValue ?? "",
                         placeholder: t("z. B. eine ruhige, tiefe Männerstimme, etwa fünfzig, warm und leicht rau",
                                        "e.g. a calm, deep male voice, about fifty, warm and slightly rough")) {
                update(["params": .object(["voice": .string($0)])])
            }
        }
        if character == nil {  // eine Figur bringt ihre Sprache mit
            Picker(t("Sprache", "Language"), selection: Binding(
                get: { scene.params["language"]?.stringValue ?? "auto" },
                set: { update(["params": .object(["language": .string($0)])]) })) {
                ForEach(SpeechForm.languageNames, id: \.id) { Text($0.label).tag($0.id) }
            }
        }
    }
}

/// Stil einer Szene: wie das Projekt, ohne Stil oder ein eigener nur für sie
private struct SceneStyle: View {
    let project: StudioProject
    let scene: StudioScene
    let update: (StudioParams) -> Void

    /// „wie das Projekt: Realfilm“, „Anime, nur hier“, „keiner“
    static func summary(_ p: StudioProject, _ s: StudioScene) -> String {
        let own = s.params["style"]?.stringValue ?? ""
        if own == "none" { return p.filmStyle == nil ? t("keiner", "none") : t("keiner, nur hier", "none, only here") }
        if let x = StudioStyles.find(own) { return t("\(x.label), nur hier", "\(x.label), only here") }
        return p.filmStyle.map { t("wie das Projekt: \($0.label)", "as the project: \($0.label)") } ?? t("keiner", "none")
    }

    var body: some View {
        let own = scene.params["style"]?.stringValue ?? "", film = project.filmStyle
        VStack(alignment: .leading, spacing: 6) {
            Text(film != nil ? t("Der Stil steht vor dem Prompt dieser Szene, im Startbild und im Video. Für den ganzen Film wählst du ihn im Projekt unter „Aussehen“.",
                                 "The style goes in front of this scene's prompt, in the start image and the video. For the whole film you choose it in the project under \"Look\".")
                 : t("Ein Klick, und der Stil steht vor dem Prompt dieser Szene, im Startbild und im Video. Soll der ganze Film so aussehen, wähl ihn im Projekt unter „Aussehen“.",
                     "One click and the style goes in front of this scene's prompt, in the start image and the video. If the whole film should look like that, choose it in the project under \"Look\"."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            StyleTiles(value: own, first: film.map { NoStyle(label: t("Wie das Projekt: \($0.label)", "As the project: \($0.label)"), hint: $0.medium, preview: $0.id) } ?? NoStyle(label: t("Kein Stil", "No style")),
                       none: film != nil || own == "none" ? NoStyle(label: t("Ohne Stil", "Without a style"), hint: t("Nur in dieser Szene", "Only in this scene")) : nil) {
                update(["params": .object(["style": $0.isEmpty ? .null : .string($0)])])
            }
        }
    }
}

/// „Was im Bild gesprochen wird“ für Videomodelle ohne vorgegebenen Ton: Die Angabe bleibt im Projekt, und mit LTX-2.5 oder LongCat
/// spricht die Szene den Satz mit den Lippen. Modelle, die Ton nehmen, wählen ihn unter „Sprechen“.
private struct SceneSoundFrom: View {
    let project: StudioProject
    let scene: StudioScene
    let update: (StudioParams) -> Void

    private var from: String { scene.params["audio_from"]?.stringValue ?? "" }
    private var voices: [StudioScene] { project.scenes.filter { $0.lane == "voice" } }

    var body: some View {
        if scene.kind == "video", !voices.isEmpty || !from.isEmpty, !(StudioRemote.features(scene)?.truthy("audio_input") ?? false) {
            Picker(t("Was im Bild gesprochen wird", "What is spoken in the picture"), selection: Binding(
                get: { from },
                set: { update(["params": .object(["audio_from": $0.isEmpty ? .null : .string($0)])]) })) {
                Text(t("keiner", "none")).tag("")
                ForEach(voices) { v in
                    let who = v.params["character"]?.stringValue.flatMap { id in project.characters.first { $0.id == id }?.name }
                    Text(StudioRecordings.sceneName(project, v.id) + (who.map { " (\($0))" } ?? "")).tag(v.id)
                }
                if !from.isEmpty && !voices.contains(where: { $0.id == from }) { Text(from).tag(from) }
            }
            Text(t("Den Satz mit den Lippen sprechen können LTX-2.5 und LongCat auf einer Remote-GPU oder unter NVAI-open für Windows. Mit einem Modell dieses Macs bleibt die Angabe im Projekt: Das Video entsteht ohne diesen Ton, und Übernehmen legt den Satz normal auf die Spur „Stimme“.",
                   "Speaking the line with the lips needs LTX-2.5 or LongCat on a remote GPU or in NVAI-open for Windows. With a model of this Mac the setting stays in the project: the video is made without this sound, and Conform puts the line on the \"Voice\" track as usual."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        }
    }
}

// MARK: - Clip

private struct ClipInspector: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject
    let clip: StudioClip

    private var isVideo: Bool { clip.track.hasPrefix("V") }
    private var isImage: Bool { project.media[clip.assetID]?.kind == "image" }

    private func update(_ params: StudioParams) {
        Task { await model.run("clip.update", ["id": .string(clip.id)].merging(params) { $1 }) }
    }

    /// Name der Spur, dahinter in Klammern, womit der Clip gerechnet ist
    private var heading: some View {
        let media = project.media[clip.assetID], info = AssetSnapshot.shared.get(clip.assetID).map(ClipInfo.init)
        let facts = info?.facts(media) ?? []
        return (Text(t("Clip", "Clip") + " · " + clip.track).font(.headline)
            + Text(facts.isEmpty ? "" : "  (" + facts.joined(separator: " · ") + ")").font(.caption).foregroundStyle(.secondary))
            .fixedSize(horizontal: false, vertical: true)
            .padding(.trailing, StudioInspector.tallRoom)
            .textSelection(.enabled)
            .help(info?.title(media) ?? "")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            heading
            if let r = AssetSnapshot.shared.get(clip.assetID) {
                Text(StudioMaterial.label(r)).font(.caption).foregroundStyle(.secondary).lineLimit(4)
            }
            if let s = project.scenes.first(where: { $0.id == clip.sceneID }) {
                Button(t("aus Szene: ", "from scene: ") + (s.title.isEmpty ? String(s.prompt.prefix(30)) : s.title)) {
                    model.select(.scene, s.id)
                }
                .buttonStyle(.link)
            }
            HStack {
                CommitField(label: t("Start (s)", "Start (s)"), value: formatSeconds(clip.start)) { v in
                    // Mit ⌥ einzeln gewählt (die Auswahl hat dann genau diesen Clip) wirkt es nur auf ihn (seit 1.8.2); sonst
                    // enthält die Auswahl die verknüpften Clips, und die gehen wie bisher mit
                    if let s = parseSeconds(v) {
                        var args: [String: JSONValue] = ["id": .string(clip.id), "start_s": .double(max(0, s))]
                        if model.selected.count <= 1 { args["unlinked"] = .bool(true) }
                        Task { await model.run("clip.move", args) }
                    }
                }
                CommitField(label: t("Länge (s)", "Length (s)"), value: formatSeconds(clip.length)) { v in
                    if let s = parseSeconds(v) {
                        Task { await model.run("clip.trim", ["id": .string(clip.id), "edge": .string("end"), "to": .int(clip.start + Studio.ticks(s))]) }
                    }
                }
            }
            HStack {
                CommitField(label: t("In (s)", "In (s)"), value: formatSeconds(clip.inPoint)) { v in
                    if let s = parseSeconds(v) { Task { await model.run("clip.trim", ["id": .string(clip.id), "in_s": .double(s)]) } }
                }
                CommitField(label: t("Out (s)", "Out (s)"), value: formatSeconds(clip.outPoint)) { v in
                    if let s = parseSeconds(v) { Task { await model.run("clip.trim", ["id": .string(clip.id), "out_s": .double(s)]) } }
                }
            }
            if !isImage {
                CommitField(label: t("Geschwindigkeit (%)", "Speed (%)"), value: String(Int((clip.speed * 100).rounded()))) { v in
                    if let pct = parseSeconds(v) { Task { await model.setSpeed([clip.id], min(1000, max(10, pct)) / 100) } }
                }
                if clip.speed != 1 {
                    Text(t("In und Out sind Zeiten im Material. Der Ton behält seine Tonhöhe.", "In and Out are times in the material. The sound keeps its pitch."))
                        .font(.caption).foregroundStyle(.secondary)
                }
                NumSlider(label: t("Lautstärke", "Volume"), value: clip.gainDB, range: -30...12, step: 0.5, reset: 0, unit: "dB",
                          hard: -60...12, signed: true) { update(["gain_db": .double($0)]) }
                Toggle(t("Stumm", "Muted"), isOn: Binding(get: { clip.muted }, set: { update(["muted": .bool($0)]) }))
                if isVideo {
                    HStack(spacing: 14) {
                        Toggle(t("Rückwärts", "Reverse"), isOn: Binding(get: { clip.isReversed }, set: { on in Task { await model.flip(clip, reverse: on) } }))
                        Toggle(t("Spiegeln", "Mirror"), isOn: Binding(get: { clip.isMirrored }, set: { on in Task { await model.flip(clip, mirror: on) } }))
                    }
                    .help(t("Rechnet den Clip einmal neu, bei langen Clips einige Sekunden; Vorschau und Export spielen dann diese Fassung",
                            "Computes the clip once, several seconds for long clips; preview and export then play this version"))
                }
            }
            if isVideo {
                Toggle(t("Übergang vom vorigen Clip", "Transition from the previous clip"), isOn: Binding(
                    get: { clip.transition != nil },
                    set: { on in update(["transition": on ? .object(["kind": .string("dissolve"), "duration_s": .double(0.5)]) : .null]) }))
                if let tr = clip.transition {
                    HStack {
                        Picker(t("Art", "Kind"), selection: Binding(get: { tr.kind }, set: {
                            update(["transition": .object(["kind": .string($0), "duration": .int(tr.duration)])])
                        })) {
                            ForEach(Studio.transitionKinds, id: \.self) { Text(ClipBlock.transitionName($0)).tag($0) }
                        }
                        CommitField(label: "", value: formatSeconds(tr.duration)) { v in
                            if let s = parseSeconds(v) { update(["transition": .object(["kind": .string(tr.kind), "duration_s": .double(max(0.04, s))])]) }
                        }
                        .frame(width: 70)
                    }
                }
                Divider()
                scaleSection
            }
            Divider()
            HStack {
                Button(t("Löschen", "Delete"), role: .destructive) { Task { await model.deleteSelection() } }
                Button(t("Löschen, Lücke schließen", "Delete, close gap"), role: .destructive) { Task { await model.deleteSelection(ripple: true) } }
            }
        }
    }

    private func setAnchor(_ x: Double, _ y: Double) {
        update(["anchor": .array([.double((x * 10000).rounded() / 10000), .double((y * 10000).rounded() / 10000)])])
    }

    private var playheadInside: Bool { clip.start <= model.playhead && model.playhead <= clip.end }
    private var mediaAtPlayhead: Int { clip.mediaAt(model.playhead - clip.start) }
    private var currentScale: Double { clip.scaleAt(mediaAtPlayhead) }
    private var keys: [StudioScaleKey] { clip.scaleKeys ?? [] }

    private var scaleSection: some View {
        let near = Int((Double(project.frameTicks) * clip.speed / 2).rounded())
        let onKey = keys.contains { abs($0.at - mediaAtPlayhead) <= near }
        let note = !playheadInside ? t(" (Abspielkopf außerhalb)", " (playhead outside)")
            : onKey ? " ◆" : keys.count > 1 ? t(" (zwischen Keyframes)", " (between keyframes)") : ""
        return VStack(alignment: .leading, spacing: 6) {
            NumSlider(label: t("Skalierung", "Scale"), value: currentScale, range: 0.1...4, step: 0.01, reset: 1, factor: 100, unit: "%", note: note) { v in
                if !keys.isEmpty, playheadInside {
                    Task { await model.run("clip.key", ["id": .string(clip.id), "at": .int(model.playhead), "value": .double(v)]) }
                } else {
                    update(["scale": .double(v)])
                }
            }
            HStack(alignment: .top, spacing: 12) {
                NumSlider(label: t("Fokuspunkt X", "Focus point X"), value: clip.anchor?[0] ?? 0.5, range: 0...1, step: 0.01, reset: 0.5, factor: 100, unit: "%") {
                    setAnchor($0, clip.anchor?[1] ?? 0.5)
                }
                NumSlider(label: t("Fokuspunkt Y", "Focus point Y"), value: clip.anchor?[1] ?? 0.5, range: 0...1, step: 0.01, reset: 0.5, factor: 100, unit: "%") {
                    setAnchor(clip.anchor?[0] ?? 0.5, $0)
                }
            }
            HStack(spacing: 4) {
                Button(t("◆ Keyframe setzen", "◆ Set keyframe")) {
                    Task { await model.run("clip.key", ["id": .string(clip.id), "at": .int(model.playhead), "value": .double(currentScale)]) }
                }
                .disabled(!playheadInside)
                Button(t("Keyframe löschen", "Delete keyframe")) {
                    Task { await model.run("clip.key", ["id": .string(clip.id), "at": .int(model.playhead), "delete": .bool(true)]) }
                }
                .disabled(!onKey || !playheadInside)
            }
            HStack(spacing: 4) {
                Button("◀ ◆") { jump(previous: true) }.disabled(!keys.contains { timeline($0) < model.playhead - near })
                Button("◆ ▶") { jump(previous: false) }.disabled(!keys.contains { timeline($0) > model.playhead + near })
                if keys.count > 1 {  // einen löscht der Knopf „Keyframe“ selbst
                    Button(t("Alle \(keys.count) Keyframes löschen", "Delete all \(keys.count) keyframes")) {
                        Task { await model.run("clip.key", ["id": .string(clip.id), "clear": .bool(true)]) }
                    }
                }
            }
            Text(t("Werkzeug Skalieren (Z): im Monitor ziehen setzt einen Keyframe am Abspielkopf, ein Klick den Fokuspunkt. Zwischen zwei Keyframes läuft die Skalierung gleichmäßig; unter 100 % scheint die Spur darunter durch. Keyframes hängen am Material und wandern beim Schneiden mit.",
                   "Scale tool (Z): drag in the monitor to set a keyframe at the playhead, click to set the focus point. Between two keyframes the scale changes evenly; below 100 % the track below shows through. Keyframes stick to the material and move along when you cut."))
                .font(.caption).foregroundStyle(.secondary)
        }
        .font(.caption)
    }

    private func timeline(_ k: StudioScaleKey) -> Int { clip.start + Int(Double(k.at - clip.inPoint) / clip.speed) }

    private func jump(previous: Bool) {
        let near = Int((Double(project.frameTicks) * clip.speed / 2).rounded())
        let times = keys.map(timeline)
        if previous, let t = times.filter({ $0 < model.playhead - near }).max() { model.seek(t) }
        if !previous, let t = times.filter({ $0 > model.playhead + near }).min() { model.seek(t) }
    }
}

// MARK: - Übergang

private struct TransitionInspector: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject
    let clip: StudioClip

    var body: some View {
        if let tr = clip.transition {
            VStack(alignment: .leading, spacing: 7) {
                Text(t("Übergang", "Transition")).font(.headline)
                Text(t("Blendet am Anfang des Clips vom vorigen Clip derselben Spur über; der vorige läuft dafür über sein Ende hinaus weiter. Der Ton blendet ebenfalls über.",
                       "Blends at the start of the clip from the previous clip on the same track, which runs on past its end. The sound crossfades too."))
                    .font(.caption).foregroundStyle(.secondary)
                Picker(t("Art", "Kind"), selection: Binding(get: { tr.kind }, set: { k in
                    Task { await model.run("clip.update", ["id": .string(clip.id), "transition": .object(["kind": .string(k), "duration": .int(tr.duration)])]) }
                })) {
                    ForEach(Studio.transitionKinds, id: \.self) { Text(ClipBlock.transitionName($0)).tag($0) }
                }
                CommitField(label: t("Dauer (s)", "Duration (s)"), value: formatSeconds(tr.duration)) { v in
                    if let s = parseSeconds(v) {
                        Task { await model.run("clip.update", ["id": .string(clip.id), "transition": .object(["kind": .string(tr.kind), "duration_s": .double(max(0.04, s))])]) }
                    }
                }
                if let mid = tr.marker, let m = project.markers.first(where: { $0.id == mid }) {
                    Button(t("Kommt vom Übergang-Marker „\(m.name.isEmpty ? StudioInspector.markerName(m.kind) : m.name)“",
                             "Comes from the transition marker \"\(m.name.isEmpty ? StudioInspector.markerName(m.kind) : m.name)\"")) {
                        model.select(.marker, m.id)
                    }
                    .buttonStyle(.link)
                }
                HStack {
                    Button(t("Zum Clip", "To the clip")) { model.select(.clip, clip.id) }
                    Spacer()
                    Button(t("Entfernen", "Remove"), role: .destructive) {
                        Task { await model.run("clip.update", ["id": .string(clip.id), "transition": .null]); model.select(.clip, clip.id) }
                    }
                }
            }
        }
    }
}

// MARK: - Marker

private struct MarkerInspector: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject
    let marker: StudioMarker

    private func update(_ params: StudioParams) {
        Task { await model.run("marker.update", ["id": .string(marker.id)].merging(params) { $1 }) }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            Text(t("Marker", "Marker")).font(.headline)
            Picker(t("Art", "Kind"), selection: Binding(get: { marker.kind }, set: { update(["kind": .string($0), "color": .string("")]) })) {
                ForEach(Studio.markerKinds, id: \.self) { Text(StudioInspector.markerName($0)).tag($0) }
            }
            Text(StudioInspector.markerHint(marker.kind)).font(.caption).foregroundStyle(.secondary)
            CommitField(label: t("Name", "Name"), value: marker.name) { update(["name": .string($0)]) }
            if marker.kind == "ai" {
                CommitEditor(label: t("Auftrag an die KI", "Task for the AI"), value: marker.comment,
                             placeholder: t("z. B. „Mach aus Szene 3 eine Nahaufnahme und erzeuge sie neu“", "e.g. \"Turn scene 3 into a close-up and generate it again\""),
                             lines: 8) { update(["comment": .string($0)]) }
            } else {
                CommitField(label: t("Kommentar", "Comment"), value: marker.comment) { update(["comment": .string($0)]) }
            }
            HStack {
                CommitField(label: t("Position (s)", "Position (s)"), value: formatSeconds(marker.at)) { v in
                    if let s = parseSeconds(v) { update(["at_s": .double(max(0, s))]) }
                }
                CommitField(label: t("Dauer (s)", "Duration (s)"), value: formatSeconds(marker.duration)) { v in
                    if let s = parseSeconds(v) { update(["duration_s": .double(max(0, s))]) }
                }
            }
            if marker.kind == "place" {
                scenePicker(project.scenes.filter { $0.lane == "video" })
                let video = project.tracks(of: "video")
                Picker(t("Spur", "Track"), selection: Binding(
                    get: { marker.params["track"]?.stringValue ?? project.trackOrHighest("V2", kind: "video") },
                    set: { update(["params": .object(["track": .string($0)])]) })) {
                    ForEach(Array(video.enumerated()), id: \.element.id) { i, tr in
                        Text(i == 0 ? "\(tr.id) " + t("(oben)", "(top)") : tr.id).tag(tr.id)
                    }
                }
            }
            if marker.kind == "audio" { scenePicker(project.scenes.filter { $0.lane != "video" }) }
            if marker.kind == "transition" {
                Picker(t("Übergang", "Transition"), selection: Binding(
                    get: { marker.params["transition"]?.stringValue ?? "dissolve" },
                    set: { update(["params": .object(["transition": .string($0)])]) })) {
                    ForEach(Studio.transitionKinds, id: \.self) { Text(ClipBlock.transitionName($0)).tag($0) }
                }
                if marker.duration == 0 {
                    CommitField(label: t("Dauer des Übergangs (s)", "Transition length (s)"),
                                value: formatDecimal(marker.params["seconds"]?.doubleValue ?? 0.5)) { v in
                        if let s = parseSeconds(v) { update(["params": .object(["seconds": .double(max(0.04, s))])]) }
                    }
                }
            }
            Toggle(t("Erledigt", "Done"), isOn: Binding(get: { marker.done }, set: { update(["done": .bool($0)]) }))
            Button(t("Löschen", "Delete"), role: .destructive) { Task { await model.deleteSelection() } }
        }
    }

    private func scenePicker(_ scenes: [StudioScene]) -> some View {
        Picker(t("Szene", "Scene"), selection: Binding(
            get: { marker.params["scene_id"]?.stringValue ?? "" },
            set: { update(["params": .object(["scene_id": .string($0)])]) })) {
            Text(t("keine", "none")).tag("")
            ForEach(scenes) { s in Text(s.title.isEmpty ? String(s.prompt.prefix(30)) : s.title).tag(s.id) }
        }
    }
}

// MARK: - Mehrere

private struct ClipsInspector: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject

    var body: some View {
        let clips = project.clips.filter { model.selected.contains($0.id) }
        let from = clips.map(\.start).min() ?? 0, to = clips.map(\.end).max() ?? 0
        let allMuted = clips.allSatisfy(\.muted)
        VStack(alignment: .leading, spacing: 7) {
            Text(t("\(clips.count) Clips", "\(clips.count) clips")).font(.headline)
            Text("\(formatSeconds(from)) – \(formatSeconds(to)) s").font(.caption.monospacedDigit())
            Button(allMuted ? t("Alle Ton an", "Unmute all") : t("Alle stumm", "Mute all")) {
                Task { await model.batch(clips.map { ("clip.update", ["id": .string($0.id), "muted": .bool(!allMuted)]) }) }
            }
            Button(t("Überblendung 0,5 s an jedem", "Dissolve 0.5 s on each")) {
                Task { await model.batch(clips.filter { $0.track.hasPrefix("V") }.map {
                    ("clip.update", ["id": .string($0.id), "transition": .object(["kind": .string("dissolve"), "duration_s": .double(0.5)])])
                }) }
            }
            HStack {
                Button(t("Löschen", "Delete"), role: .destructive) { Task { await model.deleteSelection() } }
                Button(t("Löschen, Lücken schließen", "Delete, close gaps"), role: .destructive) { Task { await model.deleteSelection(ripple: true) } }
            }
        }
    }
}

private struct ScenesInspector: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject

    var body: some View {
        let scenes = project.scenes.filter { model.selected.contains($0.id) }
        VStack(alignment: .leading, spacing: 7) {
            Text(t("\(scenes.count) Szenen", "\(scenes.count) scenes")).font(.headline)
            Button(t("Alle erzeugen", "Generate all")) {
                Task { await model.generate(scenes.filter { $0.jobs.isEmpty && $0.waitingFor == nil }.map(\.id)) }
            }
            .buttonStyle(.borderedProminent).tint(.green)
            Button(t("Löschen", "Delete"), role: .destructive) { Task { await model.deleteSelection() } }
        }
    }
}

private struct MarkersInspector: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject

    var body: some View {
        let markers = project.markers.filter { model.selected.contains($0.id) }
        let allDone = markers.allSatisfy(\.done)
        VStack(alignment: .leading, spacing: 7) {
            Text(t("\(markers.count) Marker", "\(markers.count) markers")).font(.headline)
            Button(allDone ? t("Alle wieder öffnen", "Reopen all") : t("Alle erledigt", "All done")) {
                Task { await model.batch(markers.map { ("marker.update", ["id": .string($0.id), "done": .bool(!allDone)]) }) }
            }
            Button(t("Löschen", "Delete"), role: .destructive) { Task { await model.deleteSelection() } }
        }
    }
}

// MARK: - Material

private struct MediaInspector: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject
    let assetID: String
    @State private var confirm = false

    /// Anzeigename des Modells wie im Verlauf (LTX-Video und Stable Audio 3 stehen nicht im Bildkatalog).
    static func modelName(_ r: AssetRecord) -> String {
        if let video = VideoCatalog.model(r.modelID) { return video.name }
        if r.modelID == AudioCatalog.id { return AudioCatalog.name }
        return Models.find(r.modelID)?.name ?? r.meta["model_name"]?.stringValue ?? r.modelID
    }

    var body: some View {
        if let r = AssetSnapshot.shared.get(assetID) {
            let media = project.media[r.id] ?? StudioMediaCache.shared.get(r.id)
            let inEdit = project.clips.contains { $0.assetID == r.id }
            let kind = media?.kind ?? (StudioMaterial.symbol(r) == "waveform" ? "audio" : StudioMaterial.symbol(r) == "film" ? "video" : "image")
            VStack(alignment: .leading, spacing: 7) {
                HStack {
                    Text(t("Material", "Media") + " · " + (kind == "video" ? t("Video", "Video") : kind == "audio" ? t("Ton", "Audio") : t("Bild", "Image")))
                        .font(.headline)
                    if inEdit { Badge(text: t("im Schnitt", "in edit"), color: .green) }
                }
                .padding(.trailing, StudioInspector.tallRoom)
                FileNameRow(name: (r.filename as NSString).lastPathComponent)
                Text(StudioMaterial.label(r)).font(.caption).lineLimit(6).textSelection(.enabled)
                Grid(alignment: .leading, horizontalSpacing: 8, verticalSpacing: 3) {
                    if !r.modelID.isEmpty { row(t("Modell", "Model"), Self.modelName(r)) }
                    if let d = media?.duration { row(t("Länge", "Length"), formatSeconds(d, digits: 1) + " s") }
                    if let w = media?.width ?? r.meta["width"]?.intValue, let h = media?.height ?? r.meta["height"]?.intValue {
                        row(t("Größe", "Size"), "\(w) × \(h)")
                    }
                    if let fps = media?.fps { row(t("Bildrate", "Frame rate"), String(format: "%g fps", fps)) }
                    if let seed = r.meta["seed"]?.intValue { row("Seed", String(seed)) }
                    row(t("Erstellt", "Created"), Date(timeIntervalSince1970: r.createdAt).formatted(date: .abbreviated, time: .shortened))
                    row(t("Ordner", "Folder"), r.meta["studio_project"]?.stringValue == project.id ? project.name : t("Verlauf", "History"))
                }
                .font(.caption)
                Button(kind == "audio" ? t("Am Abspielkopf einfügen (A2)", "Insert at the playhead (A2)") : t("Am Abspielkopf einfügen (V1)", "Insert at the playhead (V1)")) {
                    Task {
                        let track = kind == "audio" ? project.trackOrHighest("A2", kind: "audio") : "V1"
                        if let res = await model.run("clip.add", ["track": .string(track), "asset_id": .string(r.id), "start": .int(model.playhead)]),
                           let id = res["id"]?.stringValue {
                            model.leaveSource()
                            model.select(.clip, id)
                        }
                    }
                }
                Button(t("Datei öffnen", "Open file")) { NSWorkspace.shared.open(AssetStore.shared.fileURL(r.filename)) }
                Button(confirm ? t("Wirklich löschen? Die Datei ist dann weg.", "Really delete? The file will be gone.") : t("Löschen", "Delete"),
                       role: .destructive) {
                    if confirm {
                        Task {
                            if let notice = await AssetDeletion.deleteWithNotice(r.id) {
                                model.problem = notice
                                return
                            }
                            model.leaveSource()
                            await AppState.shared.refresh()
                        }
                    } else {
                        confirm = true
                        DispatchQueue.main.asyncAfter(deadline: .now() + 4) { confirm = false }
                    }
                }
                .disabled(inEdit)
                .help(inEdit ? t("Liegt im Schnitt: erst den Clip löschen.", "It is in the edit: delete the clip first.") : "")
            }
        }
    }

    private func row(_ label: String, _ value: String) -> some View {
        GridRow {
            Text(label).foregroundStyle(.secondary)
            Text(value).textSelection(.enabled)
        }
    }
}

/// Dateiname der angeklickten Datei (Nutzer 15.11.2026: „sonst finde ich die nicht“): ein Klick markiert ihn ganz,
/// „Kopieren“ legt ihn in die Zwischenablage, wie `FileName` in studio/Inspector.tsx unter Windows.
private struct FileNameRow: View {
    let name: String
    @State private var copied = false

    var body: some View {
        HStack(spacing: 6) {
            SelectAllField(text: name)
                .padding(.horizontal, 5)
                .padding(.vertical, 3)
                .background(.quaternary.opacity(0.6), in: RoundedRectangle(cornerRadius: 5))
                .help(t("Ein Klick markiert den ganzen Namen", "One click selects the whole name"))
            Button(copied ? t("Kopiert", "Copied") : t("Kopieren", "Copy")) {
                let pasteboard = NSPasteboard.general
                pasteboard.clearContents()
                copied = pasteboard.setString(name, forType: .string)
                if copied { DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { copied = false } }
            }
            .help(t("Dateinamen in die Zwischenablage kopieren", "Copy the file name to the clipboard"))
        }
        .onChange(of: name) { _, _ in copied = false }
    }
}

/// Nur lesbares Textfeld, das beim Klick den ganzen Inhalt markiert; ⌘C kopiert ihn dann (die Studio-Tastatur lässt
/// Tasten durch, solange ein Textfeld den Fokus hat). Lange Namen brechen zeichenweise um.
private struct SelectAllField: NSViewRepresentable {
    let text: String

    final class Field: NSTextField {
        override func mouseDown(with event: NSEvent) {
            super.mouseDown(with: event)
            currentEditor()?.selectAll(nil)
        }
    }

    func makeNSView(context: Context) -> Field {
        let field = Field(wrappingLabelWithString: text)
        field.isSelectable = true
        field.isEditable = false
        field.lineBreakMode = .byCharWrapping
        field.font = .monospacedSystemFont(ofSize: NSFont.smallSystemFontSize, weight: .regular)
        field.setContentHuggingPriority(.defaultLow, for: .horizontal)
        field.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        return field
    }

    func updateNSView(_ field: Field, context: Context) {
        if field.stringValue != text { field.stringValue = text }
    }

    /// So breit wie angeboten, höchstens eine Zeile lang und mindestens 40 pt; die Höhe folgt dem Umbruch.
    func sizeThatFits(_ proposal: ProposedViewSize, nsView field: Field, context: Context) -> CGSize? {
        let unbounded = NSRect(x: 0, y: 0, width: CGFloat.greatestFiniteMagnitude, height: .greatestFiniteMagnitude)
        let line = ceil(field.cell?.cellSize(forBounds: unbounded).width ?? field.intrinsicContentSize.width)
        var width = proposal.width ?? line
        if !width.isFinite { width = line }
        width = max(40, min(width, line))
        let bounds = NSRect(x: 0, y: 0, width: width, height: .greatestFiniteMagnitude)
        let height = field.cell?.cellSize(forBounds: bounds).height ?? field.intrinsicContentSize.height
        return CGSize(width: width, height: ceil(height))
    }
}
