import AppKit
import AVFoundation
import SwiftUI

/// „Generieren“ auf der Remote-GPU (seit 1.12.1): Bild und Video mit den Modellen des Servers. Was angeboten wird, sagt das
/// Modell dort (`features`); was es nicht kann, erscheint nicht.
struct RemoteForm: View {
    @EnvironmentObject var state: AppState
    @ObservedObject var draft: RemoteDraft
    let mode: MakerMode
    let server: RemoteServer
    let model: FlowModel?
    @Binding var prompt: String
    @Binding var startID: String?
    @Binding var maskID: String?
    @Binding var refs: [String]
    /// So viele Referenzbilder kommen schon von den Charakterkarten
    let cast: Int
    @Binding var message: String?
    let focus: FocusState<Bool>.Binding
    let strip: (Binding<[String]>, Int, Bool) -> ImageStrip
    let pixels: (String?) -> (width: Int, height: Int)?

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            RemoteModelChoice(draft: draft, mode: mode, server: server, model: model)
            if let model {
                if mode == .video { RemoteWayFields(draft: draft, model: model, startID: $startID, strip: strip, pixels: pixels) }
                RemotePromptField(draft: draft, server: server, model: model, prompt: $prompt, message: $message, focus: focus,
                                  start: startID, references: refs)
                if mode == .image {
                    RemoteWorkFields(draft: draft, model: model, startID: $startID, maskID: $maskID, strip: strip, pixels: pixels)
                    if !draft.extending(model, start: startID) {
                        let room = draft.references(model, start: startID)
                        CastPickerView(model: model.id, limit: room.most, offset: room.first, filling: startID != nil && draft.work(for: model) == .fill,
                                       name: { RemoteReferenceFields.name(model, $0) }, prompt: $prompt, use: { draft.pick(.image, $0) })
                    }
                    RemoteReferenceFields(draft: draft, model: model, startID: startID, cast: cast, refs: $refs, strip: strip)
                    RemoteStructureFields(draft: draft, server: server, model: model, startID: startID, strip: strip)
                } else {
                    RemoteVideoExtras(draft: draft, server: server, model: model, message: $message)
                }
                RemoteLoRAFields(draft: draft, server: server, model: model, prompt: $prompt)
            }
        }
    }
}

// MARK: - Modell

private struct RemoteModelChoice: View {
    @EnvironmentObject var state: AppState
    @ObservedObject var draft: RemoteDraft
    let mode: MakerMode
    let server: RemoteServer
    let model: FlowModel?

    var body: some View {
        let list = draft.models(mode, on: server.id, state.flowModels)
        VStack(alignment: .leading, spacing: 4) {
            if !list.isEmpty {
                Picker(t("Modell", "Model"), selection: Binding(get: { model?.id ?? "" }, set: { draft.pick(mode, $0) })) {
                    ForEach(list) { m in Text(m.name).tag(m.id) }
                }
            }
            if let model { ModelTipLine(model: model) }
            HStack(alignment: .firstTextBaseline) {
                Spacer()
                Button(t("Weitere Modelle auf \(server.name) …", "More models on \(server.name) …")) {
                    state.selectedTab = "models"
                    RemoteCenter.shared.pane = "models"
                    RemoteCenter.shared.openSection += 1
                }
                .buttonStyle(.link).font(.caption)
            }
        }
    }
}

// MARK: - Prompt

private struct RemotePromptField: View {
    @ObservedObject var draft: RemoteDraft
    let server: RemoteServer
    let model: FlowModel
    @Binding var prompt: String
    @Binding var message: String?
    let focus: FocusState<Bool>.Binding
    let start: String?
    let references: [String]

    private var optional: Bool { draft.extending(model, start: start) || model.features.truthy("speaking_prompt") }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(optional ? t("Prompt (freiwillig)", "Prompt (optional)") : "Prompt").font(.subheadline.bold())
            TextEditor(text: $prompt)
                .font(.body)
                .frame(minHeight: 110)
                .focused(focus)
                .overlay(alignment: .topLeading) {
                    if prompt.isEmpty {
                        Text(model.features["placeholder"]?.stringValue ?? "").foregroundStyle(.tertiary).padding(6).allowsHitTesting(false)
                    }
                }
                .border(.quaternary)
            // Prompt-Fallen: was LTX-2.5 und MiniMax aus dem Text machen; erst ab ein paar Wörtern
            if model.kind == "video", prompt.split(separator: " ").count > 3 {
                ForEach(PromptCheck.hints(prompt, family: model.family)) { h in
                    Text(h.text).font(.caption).foregroundStyle(h.kind == "short" || h.kind == "camera" ? AnyShapeStyle(.secondary) : AnyShapeStyle(.orange))
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            if let hint = model.features["prompt_hint"]?.stringValue, !hint.isEmpty {
                Text(hint).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            RemoteExpandRow(draft: draft, server: server, model: model, prompt: $prompt, message: $message, start: start, references: references)
            if model.kind == "image", model.features.truthy("upsampler") {
                Toggle(t("Beim Rechnen ausführlicher beschreiben lassen", "Let the model describe it in more detail while computing"), isOn: $draft.expands)
                    .help(t("Das Modell baut deinen Text selbst aus und erfindet, was offen bleibt. Für genaue Bauweise, Anzahl und Richtung ausschalten und alles selbst beschreiben.",
                            "The model builds up your text itself and invents what stays open. For exact construction, number and direction switch it off and describe everything yourself."))
            }
        }
    }
}

/// „✨ Prompt ausbauen“ über das Sprachmodell des Servers
private struct RemoteExpandRow: View {
    @ObservedObject var draft: RemoteDraft
    let server: RemoteServer
    let model: FlowModel
    @Binding var prompt: String
    @Binding var message: String?
    let start: String?
    let references: [String]
    @State private var busy = false
    @State private var before: String?
    @State private var info: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Button(busy ? t("Baut aus …", "Expanding …") : t("✨ Prompt ausbauen", "✨ Expand prompt")) { Task { await run() } }
                    .disabled(busy || prompt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                    .help(t("Schreibt auf \(server.name) aus ein paar Worten, in jeder Sprache, die volle Beschreibung für dieses Modell. Rechnet dort gerade etwas, wartet es dahinter. Danach lesen und Erfundenes streichen.",
                            "Writes the full description for this model on \(server.name) from a few words in any language. If something is computing there, it waits behind it. Read it afterwards and delete what was invented."))
                if busy { ProgressView().controlSize(.small) }
                if let before, !busy {
                    Button(t("Zurück zum eigenen Prompt", "Back to my prompt")) {
                        prompt = before
                        self.before = nil
                        info = nil
                    }
                }
                Spacer()
            }
            if let info { Text(info).font(.caption).foregroundStyle(.secondary) }
        }
        .onChange(of: model.id) { _, _ in info = nil }
    }

    private func run() async {
        message = nil
        busy = true
        defer { busy = false }
        let original = prompt, video = model.kind == "video"
        let way = draft.wayNow(model), first = video && way.rules.start != .none ? start : nil
        let target = RemoteExpand.target(model, start: first != nil, multishot: video && draft.multishot && way.rules.multishot && model.features.truthy("multishot"))
        var refs: [String] = []
        if target == "video_start" || target == "minimax" {
            refs = [first, target == "minimax" && way == .ends ? draft.endID : nil].compactMap { $0 }
        } else if target == "image", (model.features["references"]?.intValue ?? 0) > 0, !RemoteDraft.styled(model) {
            let first = [start].compactMap { $0 }
            refs = draft.extending(model, start: start) ? first : first + references.filter { !first.contains($0) }
        }
        let s = draft.size(model)
        do {
            let r = try await RemoteExpand.run(server.id, prompt: original.trimmingCharacters(in: .whitespacesAndNewlines), target: target,
                                               size: model.kind == "image" ? (s.w, s.h) : nil, references: refs)
            guard prompt == original else {
                message = t("Der Prompt wurde inzwischen geändert; der ausgebaute Text ist nicht übernommen.",
                            "The prompt was changed in the meantime; the expanded text was not applied.")
                return
            }
            before = original
            prompt = r.text
            // Schon ausgebaut: Das Modell soll nicht noch einmal etwas dazuerfinden
            if model.features.truthy("upsampler") { draft.expands = false }
            let words = r.text.split(whereSeparator: \.isWhitespace).count
            info = t("\(words) Wörter in \(Int(r.seconds.rounded())) s. Lesen und Erfundenes streichen.",
                     "\(words) words in \(Int(r.seconds.rounded())) s. Read it and delete what was invented.")
        } catch { message = RemoteText.message(error) }
    }
}

// MARK: - Bild

/// Vorhandenes Bild: überarbeiten, erweitern oder eine Fläche füllen
private struct RemoteWorkFields: View {
    @ObservedObject var draft: RemoteDraft
    let model: FlowModel
    @Binding var startID: String?
    @Binding var maskID: String?
    let strip: (Binding<[String]>, Int, Bool) -> ImageStrip
    let pixels: (String?) -> (width: Int, height: Int)?
    @State private var open = false

    private func label(_ w: MakerWork) -> String {
        switch w {
        case .rework: return t("Überarbeiten", "Rework")
        case .extend: return t("Erweitern", "Extend")
        case .fill: return t("Fläche füllen", "Fill an area")
        }
    }

    private var title: String {
        guard startID != nil, let w = draft.work(for: model) else { return t("Vorhandenes Bild ändern oder erweitern", "Change or extend an existing image") }
        return t("Vorhandenes Bild: \(label(w))", "Existing image: \(label(w))")
    }

    var body: some View {
        let works = RemoteDraft.works(model)
        if !works.isEmpty {
            DisclosureGroup(isExpanded: $open) {
                VStack(alignment: .leading, spacing: 8) {
                    strip(Binding(get: { startID.map { [$0] } ?? [] }, set: { startID = $0.last }), 1, true)
                    if startID != nil {
                        FlowWrap(spacing: 6) {
                            ForEach(works, id: \.self) { w in FlowToggle(label: label(w), on: draft.work(for: model) == w) { draft.work = w } }
                        }
                        fields
                    }
                }
                .padding(.top, 4)
            } label: { Text(title).font(.subheadline.bold()) }
            .onAppear { if startID != nil { open = true } }
            .onChange(of: startID) { _, id in
                draft.rects = []
                maskID = nil
                if id != nil { open = true }
                // Ohne Änderungsgrad gibt das Format vor, wie das neue Bild aussieht: dem alten folgen
                if RemoteDraft.byReference(model), let s = pixels(id) { draft.follow(model, width: s.width, height: s.height) }
            }
        }
    }

    @ViewBuilder private var fields: some View {
        switch draft.work(for: model) {
        case .rework where RemoteDraft.byReference(model):
            Text(t("Im Prompt sagen, was sich ändert und was bleibt, etwa „replace the red hat with a blue cap, keep everything else unchanged“. Dieses Bild heißt dort „\(RemoteReferenceFields.name(model, 0))“, weitere Referenzbilder folgen ab „\(RemoteReferenceFields.name(model, 1))“.",
                   "Say in the prompt what changes and what stays, for example \"replace the red hat with a blue cap, keep everything else unchanged\". There this image is \"\(RemoteReferenceFields.name(model, 0))\"; more reference images follow from \"\(RemoteReferenceFields.name(model, 1))\"."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        case .rework:
            NumSlider(label: t("Änderungsgrad", "Denoise"), value: draft.denoise, range: 0.1...1, step: 0.05, reset: 0.5, live: true) { draft.denoise = $0 }
            Text(t("0,3 behutsam, 0,5 deutlich, 1,0 verwirft die Vorlage.", "0.3 gentle, 0.5 noticeable, 1.0 discards the source.")).font(.caption).foregroundStyle(.secondary)
        case .extend:
            RemoteEdges(draft: draft, source: pixels(startID))
        case .fill:
            fill
        case nil:
            EmptyView()
        }
    }

    @ViewBuilder private var fill: some View {
        if maskID == nil, let id = startID, let asset = AssetSnapshot.shared.get(id), let size = pixels(id) {
            FillRects(asset: asset, size: size, rects: $draft.rects)
        }
        if draft.rects.isEmpty {
            DisclosureGroup(maskID == nil ? t("Oder eine fertige Maske als Bild (weiß = neu)", "Or a finished mask as an image (white = new)")
                            : t("Fertige Maske gewählt (weiß = neu)", "Finished mask chosen (white = new)")) {
                strip(Binding(get: { maskID.map { [$0] } ?? [] }, set: { maskID = $0.last }), 1, true)
            }
            .font(.caption)
        }
        Text(model.features["mask"]?.stringValue == "reference"
             ? t("Im Prompt nur beschreiben, was in der Fläche entstehen soll. Referenzbilder unten gehen mit, etwa die Person, die dort stehen soll.",
                 "Describe in the prompt only what should appear in the area. Reference images below go along, for example the person who should stand there.")
             : t("Dieses Modell füllt über die Maske. Am nahtlosesten und mit einer Person aus einem Bild füllt FLUX 3.",
                 "This model fills through the mask. FLUX 3 fills most seamlessly and can take a person from a picture."))
            .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
    }
}

/// Ränder fürs Erweitern
private struct RemoteEdges: View {
    @ObservedObject var draft: RemoteDraft
    let source: (width: Int, height: Int)?

    private static let most = 2560

    var body: some View {
        let labels = [t("Links", "Left"), t("Oben", "Top"), t("Rechts", "Right"), t("Unten", "Bottom")]
        HStack {
            ForEach(0..<4, id: \.self) { i in
                VStack(alignment: .leading, spacing: 2) {
                    Text(labels[i]).font(.caption)
                    TextField("0", value: $draft.edges[i], format: .number).frame(width: 64)
                }
            }
        }
        HStack {
            Button(t("↔ breiter", "↔ wider")) { draft.edges = [256, 0, 256, 0] }
            Button(t("↕ höher", "↕ taller")) { draft.edges = [0, 256, 0, 256] }
            Button(t("↓ nach unten", "↓ downwards")) { draft.edges = [0, 0, 0, 384] }
            Button(t("rundum", "all around")) { draft.edges = [128, 128, 128, 128] }
        }
        .controlSize(.small)
        if let source {
            let w = source.width + draft.edges[0] + draft.edges[2], h = source.height + draft.edges[1] + draft.edges[3]
            Text("\(source.width) × \(source.height) → \(w) × \(h)" + (max(w, h) > Self.most ? t(" (zu groß, höchstens \(Self.most))", " (too large, at most \(Self.most))") : ""))
                .font(.callout.monospacedDigit()).foregroundStyle(max(w, h) > Self.most ? Color.orange : Color.primary)
        }
        Text(t("Das Bild bleibt, nur der neue Rand wird gemalt. Ein Prompt ist freiwillig; wenn, beschreibt er das ganze erweiterte Bild.",
               "The image stays; only the new border is painted. A prompt is optional; if given, it describes the whole extended picture."))
            .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
    }
}

private struct RemoteReferenceFields: View {
    @ObservedObject var draft: RemoteDraft
    let model: FlowModel
    let startID: String?
    let cast: Int
    @Binding var refs: [String]
    let strip: (Binding<[String]>, Int, Bool) -> ImageStrip
    @State private var open = false

    /// So heißt ein Referenzbild im Prompt dieses Modells
    static func name(_ model: FlowModel, _ i: Int) -> String {
        switch model.features["reference_label"]?.stringValue {
        case "picture": return "<Picture \(i + 1)>"
        case "image": return "<image\(i + 1)>"
        default: break
        }
        return ["the first image", "the second image", "the third image", "the fourth image"][min(i, 3)]
    }

    var body: some View {
        // Beim Überarbeiten und Füllen über Referenzen ist das Ausgangsbild schon das erste
        let room = draft.references(model, start: startID), most = room.most - cast, used = room.first + cast, styled = RemoteDraft.styled(model)
        if most > 0 {
            DisclosureGroup(isExpanded: $open) {
                VStack(alignment: .leading, spacing: 6) {
                    strip($refs, most, false).after(used)
                    let a = Self.name(model, used), b = Self.name(model, used + 1)
                    Text(styled ? t("Ein oder zwei Bilder: Krea übernimmt ihren Stil (Malweise, Farben, Licht), nicht ihren Inhalt. Was zu sehen sein soll, beschreibt der Prompt.",
                                    "One or two images: Krea takes over their style (technique, colors, light), not their content. What should be in the picture is up to the prompt.")
                         : t("Im Prompt heißen sie „\(a)“, „\(b)“ in der Reihenfolge der Nummern.", "In the prompt they are called \"\(a)\", \"\(b)\" in the order of the numbers.")
                         + (used == 0 ? t(" Mit einem Bild wird bearbeitet: sagen, was sich ändert und was bleibt, etwa „replace the red hat with a blue cap, keep everything else unchanged“.",
                                          " With one image you edit it: say what changes and what stays, for example \"replace the red hat with a blue cap, keep everything else unchanged\".") : ""))
                        .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                }
                .padding(.top, 4)
            } label: {
                let what = styled ? t("Stilvorlage", "Style reference") : t("Referenzbilder", "Reference images")
                Text(refs.isEmpty ? what + t(" (bis \(most))", " (up to \(most))") : what + t(", \(min(refs.count, most)) gewählt", ", \(min(refs.count, most)) chosen")).font(.subheadline.bold())
            }
            .onAppear { if !refs.isEmpty { open = true } }
            .onChange(of: refs.count) { old, new in if new > old { open = true } }
        }
    }
}

/// Aufbau nach Vorlage (ControlNet): Ein Bild gibt Haltung, Umrisse oder Skizze vor, der Prompt den Inhalt
private struct RemoteStructureFields: View {
    @EnvironmentObject var state: AppState
    @ObservedObject var draft: RemoteDraft
    let server: RemoteServer
    let model: FlowModel
    let startID: String?
    let strip: (Binding<[String]>, Int, Bool) -> ImageStrip
    @State private var open = false

    private var mode: StructureMode { StructureMode(rawValue: draft.frameMode) ?? .canny }

    var body: some View {
        if model.features.truthy("controlnet"), startID == nil {
            let net = model.features["controlnet"]
            DisclosureGroup(isExpanded: $open) {
                VStack(alignment: .leading, spacing: 8) {
                    strip(Binding(get: { draft.frameID.map { [$0] } ?? [] }, set: { draft.frameID = $0.last }), 1, true)
                    if draft.frameID != nil {
                        StructureFields(mode: mode, strength: draft.frameStrength ?? mode.strength,
                                        onMode: { draft.frameMode = $0.rawValue; draft.frameStrength = nil }, onStrength: { draft.frameStrength = $0 })
                    }
                    if let id = net?["model_id"]?.stringValue, net?.truthy("installed") != true, let need = state.flowModels.first(where: { $0.id == id && $0.remote?.id == server.id })
                        ?? StudioRemote.flowModel(StudioRemote.Seat(server: server.id, name: server.name, model: id, installed: false)) {
                        ModelNeedView(model: need, why: t("für den Aufbau nach Vorlage", "for the structure from a template"), compact: true)
                    }
                }
                .padding(.top, 4)
            } label: {
                Text(draft.frameID == nil ? t("Aufbau nach Vorlage", "Structure from a template")
                     : t("Aufbau nach Vorlage: \(mode.label)", "Structure from a template: \(mode.label)")).font(.subheadline.bold())
            }
        }
    }
}

// MARK: - Video

/// Weg des Videos und was er braucht: Startbild, Endbild, Layout-Video, Clip zum Verlängern, Referenzbilder
private struct RemoteWayFields: View {
    @EnvironmentObject var state: AppState
    @ObservedObject var draft: RemoteDraft
    let model: FlowModel
    @Binding var startID: String?
    let strip: (Binding<[String]>, Int, Bool) -> ImageStrip
    let pixels: (String?) -> (width: Int, height: Int)?

    private func one(_ b: Binding<String?>) -> Binding<[String]> { Binding(get: { b.wrappedValue.map { [$0] } ?? [] }, set: { b.wrappedValue = $0.last }) }

    var body: some View {
        let ways = MakerWay.offered(model), way = draft.wayNow(model)
        VStack(alignment: .leading, spacing: 8) {
            FlowLabel(text: t("Weg", "Path"))
            FlowWrap(spacing: 6) {
                ForEach(ways, id: \.self) { w in FlowToggle(label: w.label, on: w == way, help: w.note(model)) { draft.way = w } }
            }
            switch way {
            case .text: Text(t("Kein Bild nötig.", "No image needed.")).font(.caption).foregroundStyle(.secondary)
            case .refs: strip($draft.videoRefs, model.features["references"]?.intValue ?? 1, false)
            case .extend:
                RemoteMediaPick(label: t("Das Video, das weitergeht", "The video that goes on"), video: true, id: $draft.extendID)
                    .onChange(of: draft.extendID) { _, id in
                        guard let a = id.flatMap(AssetSnapshot.shared.get), let w = a.meta["width"]?.intValue, let h = a.meta["height"]?.intValue else { return }
                        draft.follow(model, width: w, height: h)
                    }
            case .layout:
                RemoteMediaPick(label: t("Layout-Video", "Layout video"), video: true, id: $draft.layoutID)
                start(t("Startbild (freiwillig, für Look und Licht)", "Start image (optional, for look and light)"))
                if (model.features["references"]?.intValue ?? 0) > 0 {
                    Text(t("Referenzbilder", "Reference images")).font(.caption).foregroundStyle(.secondary)
                    strip($draft.videoRefs, model.features["references"]?.intValue ?? 1, false)
                }
            default: start(way == .ends ? t("Startbild (freiwillig)", "Start image (optional)") : t("Startbild", "Start image"))
            }
            if way == .ends {
                Text(t("Endbild", "End image")).font(.caption).foregroundStyle(.secondary)
                strip(one($draft.endID), 1, true)
            }
            Text(way.note(model)).font(.caption).fixedSize(horizontal: false, vertical: true)
                .padding(.leading, 8).padding(.vertical, 3)
                .frame(maxWidth: .infinity, alignment: .leading)
                .overlay(alignment: .leading) { Rectangle().fill(Color.green.opacity(0.6)).frame(width: 3) }
        }
        .onAppear { follow(startID) }
        .onChange(of: startID) { _, id in
            if id != nil, way.rules.start == .none, ways.contains(.start) { draft.way = .start }
            follow(id)
        }
        .onChange(of: model.id) { _, _ in follow(startID) }
    }

    /// Format mit dem Seitenverhältnis des Startbilds
    private func follow(_ id: String?) {
        guard draft.wayNow(model).rules.start != .none, let s = pixels(id) else { return }
        draft.follow(model, width: s.width, height: s.height)
    }

    @ViewBuilder private func start(_ title: String) -> some View {
        Text(title).font(.caption).foregroundStyle(.secondary)
        strip(one($startID), 1, true)
        if let s = pixels(startID) {
            let to = draft.size(model), off = abs((Double(s.width) / Double(s.height)) / (Double(to.w) / Double(to.h)) - 1) > 0.02
            Text("\(s.width) × \(s.height) px" + (off ? t(" · wird mittig auf \(to.w) × \(to.h) zugeschnitten", " · cropped to \(to.w) × \(to.h) around the center") : ""))
                .font(.caption.monospacedDigit()).foregroundStyle(.secondary)
        }
    }
}

/// Ein Video oder eine Aufnahme wählen: aus den letzten Ergebnissen oder von der Festplatte
/// Hinweis auf das genauere Modell zum Sprechen, mit der geschätzten Zeit auf diesem Server
struct SpeakerHint: View {
    let model: FlowModel
    let server: RemoteServer
    let seconds: Double
    let text: (String) -> String
    @State private var eta = ""

    var body: some View {
        Text(text(eta.isEmpty ? t(", rechnet deutlich länger", ", takes much longer") : t(", hier \(eta)", ", \(eta) here")))
            .font(.caption).fixedSize(horizontal: false, vertical: true)
            .task(id: "\(server.id) \(model.id) \(Int(seconds * 24))") {
                let frames = max(25, min(481, Int((seconds * 24).rounded())))
                eta = FlowFormat.eta(await RemoteDraft.estimate(model, server: server, kind: "txt2video", body: [
                    "model_id": .string(model.id), "width": .int(1280), "height": .int(704), "frames": .int(frames)]).seconds)
                    .replacingOccurrences(of: " ", with: "\u{00A0}")
            }
    }
}

struct RemoteMediaPick: View {
    @EnvironmentObject var state: AppState
    let label: String
    let video: Bool
    @Binding var id: String?
    @State private var error: String?

    private var recent: [AssetRecord] {
        let mine = state.mediaUploads.filter { video ? StudioMaterial.isVideo($0) : StudioMaterial.isAudio($0) }
        return Array((mine + (video ? state.videos : state.audios)).sorted { $0.createdAt > $1.createdAt }.prefix(40))
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(label).font(.caption).foregroundStyle(.secondary)
            HStack(spacing: 8) {
                if let id, video { StudioThumb(assetID: id, symbol: "film").frame(width: 72, height: 42).clipShape(RoundedRectangle(cornerRadius: 4)) }
                if let id { Text(StudioRecordings.label(id)).lineLimit(1).truncationMode(.middle).help(StudioRecordings.label(id)) }
                Menu(id == nil ? t("Wählen …", "Choose …") : t("Anderes …", "Another …")) {
                    if recent.isEmpty { Text(video ? t("Noch keine Videos", "No videos yet") : t("Noch keine Aufnahmen", "No recordings yet")) }
                    ForEach(recent) { a in Button(String(StudioRecordings.label(a.id).prefix(56))) { id = a.id } }
                }
                .fixedSize()
                Button(t("Datei …", "File …"), action: file)
                if id != nil { Button(t("Entfernen", "Remove")) { id = nil } }
            }
            .controlSize(.small)
            if let error { Text(error).font(.caption).foregroundStyle(.red) }
        }
    }

    private func file() {
        error = nil
        guard let url = video ? Panels.chooseVideo(label) : Panels.chooseSound(label) else { return }
        Task {
            do {
                let a = try await AssetStore.shared.addUpload(copying: url)
                await state.refresh()
                id = a.id
            } catch { self.error = RemoteText.message(error) }
        }
    }
}

/// Qualität, Ton und Zusätze eines Videos
private struct RemoteVideoExtras: View {
    @EnvironmentObject var state: AppState
    @ObservedObject var draft: RemoteDraft
    let server: RemoteServer
    let model: FlowModel
    @Binding var message: String?

    var body: some View {
        let f = model.features, way = draft.wayNow(model)
        VStack(alignment: .leading, spacing: 10) {
            quality(f, way)
            if f.truthy("audio_input"), way.rules.sound { sound(f) }
            if f.truthy("audio_prompt") {
                Text(t("Was zu hören ist (freiwillig)", "What is heard (optional)")).font(.caption).foregroundStyle(.secondary)
                TextField("waves, distant gulls, wind", text: $draft.heard)
            }
            extras(f, way)
        }
    }

    @ViewBuilder private func quality(_ f: JSONValue, _ way: MakerWay) -> some View {
        let ltx = model.family == "ltx25", now = draft.quality(model, way)
        if (ltx && way.rules.dfr) || f.truthy("refine") {
            VStack(alignment: .leading, spacing: 5) {
                FlowLabel(text: t("Qualität", "Quality"))
                FlowWrap(spacing: 6) {
                    if f.truthy("refine") {
                        FlowToggle(label: t("Bestes Bild", "Best picture"), on: now == "refine",
                                   help: t("Zwei Durchgänge: erst Bewegung und Ton, dann das Bild fein nachgezeichnet.", "Two passes: motion and sound first, then the picture is redrawn finely.")) { set("refine") }
                        FlowToggle(label: t("Ein Durchgang", "One pass"), on: now == "standard") { set("standard") }
                    } else {
                        if f.truthy("dfr") {
                            FlowToggle(label: t("Beste (DFR)", "Best (DFR)"), on: now == "dfr",
                                       help: t("Über die ganze Länge scharf, rund anderthalbfache Zeit", "Sharp over the whole clip, about 1.5 times the time")) { set("dfr") }
                        }
                        FlowToggle(label: t("Schneller", "Faster"), on: now == "standard",
                                   help: t("Standardweg: rund ein Drittel schneller, Feines wird zum Ende hin weicher", "The standard way: about a third faster, fine detail gets softer towards the end")) { set("standard") }
                    }
                    if f.truthy("draft_stage") {
                        FlowToggle(label: t("Entwurf zuerst", "Draft first"), on: now == "draft",
                                   help: t("Rechnet nur die erste Stufe des Clips: Bewegung, Kamera und Ton stehen, das Bild ist noch weich. Passt er, macht „⇧ Final“ daraus genau diesen Clip in voller Größe.",
                                           "Computes only the first stage of the clip: motion, camera and sound are set, the picture is still soft. If it fits, \"⇧ Final\" turns exactly this clip into the full size.")) { set("draft") }
                    }
                }
            }
        }
    }

    private func set(_ q: String) { draft.quality[model.id] = q }

    @ViewBuilder private func sound(_ f: JSONValue) -> some View {
        let needs = f.truthy("needs_sound")
        VStack(alignment: .leading, spacing: 5) {
            RemoteMediaPick(label: needs ? t("Die Aufnahme, die gesprochen wird", "The recording that is spoken") : t("Ton vorgeben (freiwillig)", "Given sound (optional)"),
                            video: false, id: $draft.soundID)
            if needs {
                Text(t("Höchstens 20 s, ohne Musik darunter. Der Clip wird so lang wie die Aufnahme.", "At most 20 s, without music underneath. The clip becomes as long as the recording."))
                    .font(.caption).foregroundStyle(draft.soundID == nil ? Color.orange : Color.secondary)
            } else if draft.soundID != nil {
                Text(t("Der Ton bleibt unverändert im Video, das Bild richtet sich nach ihm; er bestimmt die Länge (höchstens 20 s).",
                       "The sound stays unchanged in the video and the picture follows it; it sets the length (at most 20 s)."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                speaking
            }
            if let s = draft.soundSeconds, s > 20.5 {
                Text(t("Die Aufnahme ist \(FlowFormat.num(s, 1)) s lang, höchstens 20 s gehen.", "The recording is \(FlowFormat.num(s, 1)) s long; at most 20 s work.")).font(.caption).foregroundStyle(.orange)
            }
        }
        .task(id: draft.soundID) { await draft.measureSound() }
    }

    /// Spricht jemand im Bild? LongCat, wenn es dort liegt, sonst zum Laden
    @ViewBuilder private var speaking: some View {
        if let id = RemotePick.model(server.id, ["speaking"]) ?? RemotePick.suggested(server.id, ["speaking"]), id != model.id,
           let better = StudioRemote.flowModel(StudioRemote.Seat(server: server.id, name: server.name, model: id, installed: false)), better.features.truthy("needs_sound") {
            let there = draft.models(.video, on: server.id, state.flowModels).contains { $0.id == id }
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                SpeakerHint(model: better, server: server, seconds: draft.soundSeconds ?? 5) { time in
                    t("Spricht jemand im Bild? \(better.short) trifft Lippen und Zähne genauer\(time).",
                      "Does someone in the picture speak? \(better.short) hits lips and teeth more closely\(time).")
                }
                if there {
                    Button(t("Nehmen", "Use it")) { draft.pick(.video, id) }.controlSize(.small)
                } else {
                    Button(t("Laden …", "Download …")) {
                        state.selectedTab = "models"
                        RemoteCenter.shared.pane = "models"
                        RemoteCenter.shared.openSection += 1
                    }
                    .controlSize(.small)
                }
            }
        }
    }

    @ViewBuilder private func extras(_ f: JSONValue, _ way: MakerWay) -> some View {
        let ltx = model.family == "ltx25", dfr = draft.quality(model, way) == "dfr"
        if ltx || (f.truthy("multishot") && way.rules.multishot) {
            VStack(alignment: .leading, spacing: 5) {
                FlowLabel(text: t("Zusätze", "Extras"))
                FlowWrap(spacing: 6) {
                    if f.truthy("temporal_upscale"), dfr {
                        FlowToggle(label: "48 fps", on: draft.doubled, help: t("Zeitlich verdoppelt, langsamer (nur mit DFR)", "Temporal upscale, slower (DFR only)")) { draft.doubled.toggle() }
                    }
                    if f.truthy("motion_speed"), way.rules.motion {
                        FlowToggle(label: draft.speed < 1 ? t("Zeitlupe \(Int((1 / draft.speed).rounded()))×", "Slow motion \(Int((1 / draft.speed).rounded()))×") : t("Zeitlupe 2×", "Slow motion 2×"),
                                   on: draft.speed < 1,
                                   help: t("Echte Zeitlupe mit der LoRA „Slow Motion Control“ und einem Startbild; den Faktor stellst du unter „Feineinstellung“ ein.",
                                           "Real slow motion with the \"Slow Motion Control\" LoRA and a start image; set the factor under \"Advanced settings\".")) { draft.speed = draft.speed < 1 ? 1 : 0.5 }
                    }
                    if f.truthy("fast_decode") {
                        FlowToggle(label: t("Schnell dekodieren", "Fast decoding"), on: draft.fast,
                                   help: t("Spart am Ende rund die Hälfte der Zeit fürs Dekodieren, das Bild wird etwas kontrastreicher.", "Saves about half of the decoding time at the end; the picture becomes a little more contrasty.")) { draft.fast.toggle() }
                    }
                    if ltx, RemoteDraft.knowsSpark(f) {
                        FlowToggle(label: "Spark", on: draft.spark,
                                   help: t("Rechnet in der zweiten Stufe nur die wichtigsten Teile der Attention. Gemessen auf einer gemieteten RTX 4080 SUPER in 1080p in bester Qualität: 10 s in 4:06 statt 5:31 min, 5 s in 2:22 statt 2:37 min, das Bild gleichwertig. Je länger der Clip, desto mehr spart es. Bei Endbild und Schleife ohne Wirkung.",
                                           "Computes only the most important parts of the attention in the second stage. Measured on a rented RTX 4080 SUPER at 1080p in the best quality: 10 s in 4:06 instead of 5:31 min, 5 s in 2:22 instead of 2:37 min, with an equivalent picture. The longer the clip, the more it saves. No effect with an end image or a loop.")) { draft.spark.toggle() }
                    }
                    if f.truthy("auto_duration"), way.rules.auto, draft.soundID == nil {
                        FlowToggle(label: t("Länge automatisch", "Automatic length"), on: draft.auto,
                                   help: t("Länge automatisch aus der beschriebenen Handlung (1 bis 20 s)", "Automatic length from the described action (1 to 20 s)")) { draft.auto.toggle() }
                    }
                    if f.truthy("multishot"), way.rules.multishot {
                        FlowToggle(label: t("Mehrere Einstellungen", "Several shots"), on: draft.multishot,
                                   help: t("„Prompt ausbauen“ schreibt dann 2 bis 4 Einstellungen mit Schnitten.", "\"Expand prompt\" then writes 2 to 4 shots with cuts.")) { draft.multishot.toggle() }
                    }
                }
                ForEach(lines(way), id: \.self) { Text($0).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }
            }
        }
    }

    private func lines(_ way: MakerWay) -> [String] {
        var out: [String] = []
        if draft.auto, way.rules.auto, draft.soundID == nil {
            out.append(t("Pausen ausschreiben („a beat of silence“), sonst wird der Clip kurz.", "Write pauses out (\"a beat of silence\"), otherwise the clip gets short."))
        }
        if draft.multishot, way.rules.multishot {
            out.append(t("„Prompt ausbauen“ schreibt 2 bis 4 Einstellungen mit Schnitten.", "\"Expand prompt\" writes 2 to 4 shots with cuts."))
        }
        return out
    }
}

// MARK: - LoRAs

private struct RemoteLoRAFields: View {
    @ObservedObject var draft: RemoteDraft
    let server: RemoteServer
    let model: FlowModel
    @Binding var prompt: String

    var body: some View {
        let fitting = StudioLoRAs.on(server).filter { model.loraBases.contains($0.family) }
        if !fitting.isEmpty {
            let chosen = draft.loras[model.id] ?? [:]
            DisclosureGroup(chosen.isEmpty ? "LoRAs" : t("LoRAs (\(chosen.count) gewählt)", "LoRAs (\(chosen.count) selected)")) {
                VStack(alignment: .leading, spacing: 8) { ForEach(fitting) { row($0, chosen[$0.id]) } }.padding(.top, 4)
            }
        }
    }

    private func set(_ id: String, _ v: Double?) { draft.loras[model.id, default: [:]][id] = v }

    @ViewBuilder private func row(_ l: StudioLoRAItem, _ strength: Double?) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Toggle(l.name, isOn: Binding(get: { strength != nil }, set: { set(l.id, $0 ? l.strength : nil) })).help(l.help)
            if let strength {
                NumSlider(label: t("Stärke", "Strength"), value: strength, range: 0...1.5, step: 0.05, reset: l.strength, live: true) { set(l.id, $0) }.padding(.leading, 20)
                if !l.trigger.isEmpty {
                    HStack {
                        Text(t("Auslöser: ", "Trigger: ") + l.trigger).font(.caption).foregroundStyle(.secondary)
                        if !prompt.localizedCaseInsensitiveContains(l.trigger) {
                            Button(t("In den Prompt", "Add to prompt")) { prompt = prompt.isEmpty ? l.trigger : "\(l.trigger), \(prompt)" }.buttonStyle(.link).font(.caption)
                        }
                    }
                    .padding(.leading, 20)
                }
            }
        }
    }
}

// MARK: - Feineinstellung

/// Schritte, CFG, zweiter Durchgang, Negativprompt, Referenzgröße; beim Video Zeitlupe und Startbild-Kompression
struct RemoteFine: View {
    @ObservedObject var draft: RemoteDraft
    let model: FlowModel
    let start: String?
    let refs: [String]

    private static let speeds: [(Double, String)] = [(0.5, "2×"), (0.2, "5×"), (0.1, "10×"), (0.05, "20×"), (0.025, "40×")]

    var body: some View {
        let f = model.features, fixed = f["fixed"]?.arrayValue?.compactMap(\.stringValue) ?? []
        VStack(alignment: .leading, spacing: 8) {
            if !fixed.contains("steps"), let n = f["steps"]?.intValue {
                NumSlider(label: t("Schritte", "Steps"), value: Double(draft.steps[model.id] ?? n), range: 1...Double(max(60, n)), step: 1, reset: Double(n), live: true) { v in
                    draft.steps[model.id] = Int(v) == n ? nil : Int(v)
                }
            }
            if !fixed.contains("cfg"), let c = f["cfg"]?.doubleValue, c > 1 || f["negative_prompt"]?.boolValue != false {
                NumSlider(label: "CFG", value: draft.cfg[model.id] ?? c, range: 1...12, step: 0.5, reset: c, live: true) { v in draft.cfg[model.id] = v == c ? nil : v }
            }
            if model.kind == "image", f["hires"]?.boolValue != false {
                Toggle(t("Zweiter Durchgang für Gesichter, Hände und feine Technik (rund 50 % mehr Zeit)", "Second pass for faces, hands and fine detail (about 50 % more time)"), isOn: $draft.hires)
            }
            if model.kind == "image", !refs.isEmpty, let base = f["recommended"]?["reference_megapixels"]?.doubleValue {
                NumSlider(label: t("Größe der Referenzen", "Size of the references"), value: draft.referenceMP ?? base, range: 0.25...2, step: 0.25, reset: base, unit: "MP", live: true) { v in
                    draft.referenceMP = v == base ? nil : v
                }
                .help(t("Mehr überträgt feinere Einzelheiten aus den Referenzbildern und dauert länger.", "More carries over finer detail from the reference images and takes longer."))
            }
            if f["negative_prompt"]?.boolValue != false, !fixed.contains("negative_prompt") {
                Text(t("Negativer Prompt (leer = Empfehlung des Modells)", "Negative prompt (empty = the model's recommendation)")).font(.caption.bold())
                TextField("blurry, low quality, watermark", text: $draft.negative, axis: .vertical).lineLimit(1...4)
            }
            if model.family == "ltx25" { ltx(f) }
        }
    }

    @ViewBuilder private func ltx(_ f: JSONValue) -> some View {
        if f.truthy("motion_speed"), draft.wayNow(model).rules.motion {
            Picker(t("Zeitlupe", "Slow motion"), selection: $draft.speed) {
                Text(t("aus (Echtzeit)", "off (real time)")).tag(1.0)
                ForEach(Self.speeds, id: \.0) { v, label in Text(label).tag(v) }
            }
            .frame(maxWidth: 260, alignment: .leading)
        }
        if let base = f["img_compression"]?.doubleValue, start != nil {
            NumSlider(label: t("Startbild-Kompression", "Start image compression"), value: draft.compression ?? base, range: 0...100, step: 1, reset: base, live: true) { v in
                draft.compression = v == base ? nil : v
            }
            .help(t("Höher löst das Video stärker vom Startbild, es bewegt sich mehr.", "Higher detaches the video more from the start image, it moves more."))
        }
    }
}
