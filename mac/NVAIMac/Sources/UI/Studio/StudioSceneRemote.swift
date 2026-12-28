import AppKit
import SwiftUI

/// Eigenschaften einer Szene, die auf der Remote-GPU rechnet (seit 1.12.1): Wege, Vorlagen, Sprechen, Schalter und
/// Feineinstellung wie unter Windows (Inspector.tsx, SceneFocus.tsx). Was angeboten wird, sagt das Modell auf dem Server
/// (`features`), nicht die Oberfläche.

/// Umrandeter Schalter: an = grüner Rand, nie gefüllt
struct FlowToggle: View {
    let label: String
    let on: Bool
    var help = ""
    var disabled = false
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(label).font(.caption).lineLimit(1)
                .padding(.horizontal, 9).padding(.vertical, 3)
                .overlay(Capsule().strokeBorder(on ? Color.green.opacity(0.9) : Color.secondary.opacity(0.4), lineWidth: on ? 1.5 : 1))
                .foregroundStyle(on ? Color.green : Color.primary)
                .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        .disabled(disabled)
        .opacity(disabled ? 0.5 : 1)
        .help(help)
        .accessibilityAddTraits(on ? .isSelected : [])
    }
}

// MARK: - Weg

/// Weg einer Videoszene: bis drei als Umschalter, mehr als umbrechende Knöpfe
struct SceneWayPicker: View {
    let p: StudioProject
    /// Szene mit aufgelöstem Anschluss
    let s: StudioScene
    /// Der Anschluss kommt von einem Marker und lässt sich nur dort ändern
    let marker: Bool
    let onWay: (StudioFlow.Way, String?) -> Void

    private func label(_ w: StudioFlow.Way, _ target: String?) -> String {
        w == .chain ? t("Anschluss an \(StudioFlow.sceneNum(p, target))", "Chain to \(StudioFlow.sceneNum(p, target))") : SceneFocus.wayLabel(w)
    }

    private func help(_ w: StudioFlow.Way, _ current: StudioFlow.Way) -> String {
        if marker && w != current {
            return t("Der Anschluss kommt von einem Anschluss-Marker: zum Ändern den Marker verschieben oder löschen.",
                     "The chain comes from a chain marker: move or delete the marker to change it.")
        }
        let ltx = StudioRemote.features(s)?.truthy("dfr") ?? false
        return SceneFocus.wayHint(w) + (ltx && StudioFlow.noDFR(w) ? " " + t("Ohne DFR.", "No DFR.") : "")
    }

    var body: some View {
        let current = StudioFlow.wayOf(s), ways = StudioFlow.waysFor(p, s), target = StudioFlow.chainTarget(p, s)
        FlowWrap(spacing: 6) {
            ForEach(ways, id: \.self) { w in
                FlowToggle(label: label(w, target), on: w == current, help: help(w, current), disabled: marker && w != current) {
                    if w != current { onWay(w, w == .chain ? target : nil) }
                }
            }
        }
    }
}

/// „Nur Text“: Das Startbild von vorher ist gemerkt und kommt mit „Startbild“ zurück
struct SceneKeptStart: View {
    let scene: StudioScene

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(t("Kein Bild nötig: Das Modell erfindet den Anfang aus dem Prompt.", "No image needed: the model invents the beginning from the prompt."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            if let kept = StudioFlow.keptStart(scene) {
                HStack(spacing: 8) {
                    StudioThumb(assetID: kept, symbol: "photo").frame(width: 64, height: 36).clipShape(RoundedRectangle(cornerRadius: 4)).opacity(0.7)
                    Text(t("Dein Startbild ist gemerkt, wird aber nicht benutzt. „Startbild“ holt es zurück.",
                           "Your start image is kept but not used. \"Start image\" brings it back."))
                        .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                }
            }
        }
    }
}

/// Eine Vorlage der Szene (Endbild, Layout-Video): aus dem Material hierher ziehen, aus dem Projektordner oder von der
/// Festplatte; entfernen
struct SceneAssetSlot: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject
    let label: String
    let empty: String
    var video = false
    let assetID: String?
    let set: (String?) -> Void
    @State private var choosing = false
    @State private var hover = false

    private func fits(_ a: AssetRecord) -> Bool {
        video ? StudioMaterial.isVideo(a) : a.kind == "image" || (a.kind == "upload" && !StudioMaterial.isVideo(a) && !StudioMaterial.isAudio(a))
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(label).font(.caption).foregroundStyle(.secondary)
            ZStack {
                RoundedRectangle(cornerRadius: 6)
                    .strokeBorder(hover ? Color.green : Color.secondary.opacity(0.4), style: StrokeStyle(lineWidth: hover ? 2 : 1, dash: assetID == nil ? [4] : []))
                if let assetID {
                    StudioThumb(assetID: assetID, symbol: video ? "film" : "photo").frame(width: 160, height: 90)
                        .clipShape(RoundedRectangle(cornerRadius: 5)).padding(4).contentShape(Rectangle())
                        .onTapGesture {
                            StageDesk.shared.show = .init(ids: { [assetID] }, chosen: { [assetID] }, heading: { [label] _, _ in label })
                        }
                        .accessibilityAddTraits(.isButton).help(t("Klick: groß ansehen", "Click: view large"))
                } else {
                    Text(empty).font(.caption).foregroundStyle(.secondary).multilineTextAlignment(.center).padding(8)
                }
            }
            .frame(maxWidth: .infinity, minHeight: 52)
            .dropDestination(for: String.self) { ids, _ in
                guard let id = ids.first, !id.hasPrefix(StudioFlowBar.dragPrefix) else { return false }
                Task { await use(id) }
                return true
            } isTargeted: { hover = $0 }
            HStack(spacing: 6) {
                Button(choosing ? t("Auswahl schließen", "Close the selection") : t("Auswählen oder hochladen …", "Choose or upload …")) { choosing.toggle() }
                if assetID != nil { Button(t("Entfernen", "Remove")) { set(nil) } }
            }
            .font(.callout)
            if choosing {
                FolderPick(home: project.id, video: video, selected: assetID.map { [$0] } ?? []) { ids in
                    guard let id = ids.last else { return }
                    choosing = false
                    Task { await use(id) }
                }
            }
        }
    }

    private func use(_ id: String) async {
        guard let a = await AssetStore.shared.get(id), fits(a) else {
            model.notice = video ? t("Hier geht nur ein Video.", "Only a video works here.") : t("Hier geht nur ein Bild.", "Only a picture works here.")
            return
        }
        await AssetStore.shared.tag([id], project: project.id)
        set(id)
    }
}

/// Was die Wege der Remote-GPU über das Startbild hinaus brauchen
struct SceneWayExtras: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject
    let scene: StudioScene
    let way: StudioFlow.Way
    let update: (StudioParams) -> Void

    /// DFR und 48 fps gehen nicht mit Endbild und Layout; eine andere Wahl bleibt
    private func with(_ fields: [String: JSONValue], plain: Bool) -> StudioParams {
        var out = fields
        if plain {
            if scene.params["quality"]?.stringValue == "dfr" { out["quality"] = .null }
            if scene.params["temporal_upscale"] != nil { out["temporal_upscale"] = .null }
        }
        return ["params": .object(out)]
    }

    private func id(_ key: String) -> String? { scene.params[key]?.stringValue.flatMap { $0.isEmpty ? nil : $0 } }

    var body: some View {
        let f = StudioRemote.features(scene) ?? .object([:])
        let name = StudioRemote.seat(scene).flatMap(StudioRemote.flowModel)?.short ?? t("Dieses Modell", "This model")
        VStack(alignment: .leading, spacing: 6) {
            switch way {
            case .ends:
                SceneAssetSlot(model: model, project: project, label: t("Endbild", "End image"),
                               empty: t("Bild aus dem Material hierher ziehen", "Drag a picture from the media here"), assetID: id("end_image_asset_id")) { v in
                    update(with(["end_image_asset_id": v.map(JSONValue.string) ?? .null, "way": .string("ends")], plain: v != nil))
                }
                note(f.truthy("end_image") ? t("Der Clip endet in diesem Bild. Wasser und Rauch stehen dann fast still.",
                                               "The clip ends in this picture. Water and smoke then stand almost still.")
                     : t("\(name) nimmt kein Endbild: entfernen oder LTX-2.5 wählen.", "\(name) takes no end image: remove it or choose LTX-2.5."),
                     warn: !f.truthy("end_image"))
            case .loop:
                note(f.truthy("loop") ? t("Endet wieder im Startbild. Nur mit ruhiger Kamera; Wasser und Rauch stehen dann still.",
                                          "Ends with the start image again. Only with a calm camera; water and smoke then stand still.")
                     : t("\(name) kann keine Schleife: einen anderen Weg oder LTX-2.5 wählen.", "\(name) cannot loop: choose another path or LTX-2.5."),
                     warn: !f.truthy("loop"))
            case .layout:
                let guided = f.truthy("guide_video")
                SceneAssetSlot(model: model, project: project,
                               label: guided ? t("Layout-Video (im Prompt <Video 1>)", "Layout video (<Video 1> in the prompt)")
                                   : t("Layout-Video (Layout to Render)", "Layout video (layout to render)"),
                               empty: t("Video aus dem Material hierher ziehen", "Drag a video from the media here"), video: true, assetID: id("guide_asset_id")) { v in
                    update(with(["guide_asset_id": v.map(JSONValue.string) ?? .null, "way": .string("layout")], plain: v != nil))
                }
                note(guided ? t("Ein graues Blocking oder ein anderes Video gibt Kamera, Timing und Bewegung vor, die Referenzbilder Figuren und Look.",
                                "A grey blocking or another video sets the camera, timing and motion, the reference images the characters and the look.")
                     : t("Eine grobe graue Animation (24 fps) gibt Kamera und Bewegung vor, das Startbild Look und Licht. Ohne Ton und DFR, höchstens so lang wie das Layout.",
                         "A rough grey animation (24 fps) sets camera and motion, the start image look and light. No sound, no DFR, at most as long as the layout."))
            default:
                EmptyView()
            }
        }
    }

    private func note(_ text: String, warn: Bool = false) -> some View {
        Text(text).font(.caption).foregroundStyle(warn ? Color.orange : Color.secondary).fixedSize(horizontal: false, vertical: true)
    }
}

// MARK: - Sprechen

/// „Was im Bild gesprochen wird“: Das Video spricht den Satz einer Sprecher-Szene oder eine Aufnahme mit den Lippen
struct SceneSpeechView: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject
    let scene: StudioScene
    let update: (StudioParams) -> Void

    private static let longest = 20.5

    private var recordings: [AssetRecord] {
        let takes = Set(project.scenes.flatMap(\.takes))
        return StudioRecordings.files(project).filter { a in
            guard StudioMaterial.isAudio(a), !takes.contains(a.id) else { return false }
            let ticks = project.media[a.id]?.duration ?? StudioMediaCache.shared.get(a.id)?.duration
            return ticks.map { Studio.seconds($0) <= Self.longest } ?? true
        }
    }

    private func choose(_ v: String) {
        var params: [String: JSONValue] = ["audio_from": v.hasPrefix("scene:") ? .string(String(v.dropFirst(6))) : .null,
                                           "audio_asset_id": v.hasPrefix("asset:") ? .string(String(v.dropFirst(6))) : .null]
        if !v.isEmpty, scene.params.truthy("song_sync") { params["song_sync"] = .bool(false) }
        update(["params": .object(params)])
    }

    private func who(_ s: StudioScene) -> String {
        s.params["character"]?.stringValue.flatMap { id in project.characters.first { $0.id == id }?.name }.map { " (\($0))" } ?? ""
    }

    private func pickFile() {
        guard let url = Panels.chooseSound(t("Aufnahme wählen", "Choose a recording")) else { return }
        Task {
            do {
                let a = try await AssetStore.shared.addUpload(copying: url)
                guard StudioMaterial.isAudio(a) else {
                    model.notice = t("Hier geht nur eine Tondatei.", "Only a sound file works here.")
                    return
                }
                await AssetStore.shared.tag([a.id], project: project.id)
                await AppState.shared.refresh()
                choose("asset:" + a.id)
            } catch { model.problem = error.localizedDescription }
        }
    }

    var body: some View {
        let f = StudioRemote.features(scene) ?? .object([:])
        let voices = project.scenes.filter { $0.lane == "voice" }, files = recordings
        let from = scene.params["audio_from"]?.stringValue ?? "", asset = scene.params["audio_asset_id"]?.stringValue ?? ""
        let value = !from.isEmpty ? "scene:" + from : !asset.isEmpty ? "asset:" + asset : ""
        let needs = f.truthy("needs_sound")
        VStack(alignment: .leading, spacing: 4) {
            Text(t("Was im Bild gesprochen wird", "What is spoken in the picture")).font(.caption).foregroundStyle(.secondary)
            HStack(spacing: 6) {
                Picker("", selection: Binding(get: { value }, set: choose)) {
                    Text(needs ? t("bitte wählen", "please choose") : t("nichts vorgegeben, das Modell macht den Ton", "nothing given, the model makes the sound")).tag("")
                    if !voices.isEmpty {
                        Section(t("Sprecher-Szenen", "Voice scenes")) {
                            ForEach(voices) { v in Text(StudioRecordings.sceneName(project, v.id) + who(v)).tag("scene:" + v.id) }
                        }
                    }
                    if !files.isEmpty || !asset.isEmpty {
                        Section(t("Aufnahmen aus den Medien", "Recordings from the media")) {
                            ForEach(files) { a in Text(String(StudioRecordings.label(a.id).prefix(48))).tag("asset:" + a.id) }
                            if !asset.isEmpty, !files.contains(where: { $0.id == asset }) { Text(String(StudioRecordings.label(asset).prefix(48))).tag("asset:" + asset) }
                        }
                    }
                }
                .labelsHidden()
                Button(t("Datei …", "File …"), action: pickFile)
            }
            if needs && value.isEmpty {
                Text(t("Dieses Modell bewegt den Mund zu einer Aufnahme: eine Sprecher-Szene auf der Bahn „Stimme“ anlegen oder eine Datei wählen, höchstens 20 s, ohne Musik darunter.",
                       "This model moves the mouth to a recording: add a voice scene on the \"Voice\" lane or choose a file, at most 20 s, without music underneath."))
                    .font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
            } else if !value.isEmpty {
                Text(t("Der Satz wird zuerst gesprochen; das Video folgt ihm mit den Lippen und wird so lang wie er. Beim Übernehmen kommt er nicht noch einmal in den Schnitt.",
                       "The line is spoken first; the video follows it with the lips and takes its length. Conform does not add it to the edit a second time."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            if !needs, !value.isEmpty, let better = speaking, let x = StudioRemote.seat(scene), let server = try? RemoteStore.shared.get(x.server) {
                HStack(alignment: .firstTextBaseline, spacing: 6) {
                    SpeakerHint(model: better, server: server, seconds: Studio.seconds(scene.duration)) { time in
                        t("Für genauere Lippen und Zähne: \(better.short)\(time).", "For more exact lips and teeth: \(better.short)\(time).")
                    }
                    Button(t("Nehmen", "Use it")) { update(["model_id": .string(better.id)]) }.controlSize(.small)
                }
            }
        }
    }

    /// LongCat, wenn es auf dem Server der Szene liegt und nicht schon gewählt ist
    private var speaking: FlowModel? {
        guard let x = StudioRemote.seat(scene), let id = RemotePick.model(x.server, ["speaking"]), id != x.model else { return nil }
        return StudioRemote.flowModel(StudioRemote.Seat(server: x.server, name: x.name, model: id, installed: true))
    }
}

// MARK: - Schalter

/// Was das Modell auf dem Server dazu kann: Entwurf zuerst, DFR, Bestes Bild, Zeitlupe, 48 fps, Look, LoRAs
struct SceneServerToggles: View {
    let p: StudioProject
    let s: StudioScene
    let seat: StudioRemote.Seat
    let update: (StudioParams) -> Void
    /// „Seed festhalten“ (gleich für hier und dort)
    let seed: AnyView

    private func set(_ fields: [String: JSONValue]) { update(["params": .object(fields)]) }

    var body: some View {
        let f = StudioRemote.features(seat), row = StudioRemote.row(seat), family = row?["family"]?.stringValue ?? ""
        let q = StudioRemote.quality(p, s, family: family, f)
        let model = StudioRemote.flowModel(seat)
        VStack(alignment: .leading, spacing: 5) {
            FlowLabel(text: t("Was \(model?.short ?? t("das Modell", "the model")) dazu kann", "What \(model?.short ?? "the model") adds"))
            FlowWrap(spacing: 6) {
                if s.kind == "video" { quality(f, family: family, now: q) }
                looks(model)
                loras(model, family: family)
                seed
            }
        }
    }

    @ViewBuilder private func quality(_ f: JSONValue, family: String, now q: String) -> some View {
        let way = StudioFlow.wayOf(s), ltx = family == "ltx25"
        let projectDraft = p.settings.videoQuality == "draft", ownDraft = s.params["quality"]?.stringValue == "draft"
        let drafting = q == "draft", top: String? = f.truthy("refine") ? "refine" : f.truthy("dfr") ? "dfr" : nil
        if f.truthy("draft_stage"), !StudioFlow.noDFR(way), !projectDraft || ownDraft || top != nil {
            FlowToggle(label: t("Entwurf zuerst", "Draft first"), on: drafting,
                       help: t("Rechnet nur die erste Stufe des Clips: Bewegung, Kamera und Ton stehen, das Bild ist noch weich. Passt er, macht „⇧ Final“ daraus genau diesen Clip in voller Größe.",
                               "Computes only the first stage of the clip: motion, camera and sound are set, the picture is still soft. If it fits, \"⇧ Final\" turns exactly this clip into the full size.")) {
                set(["quality": drafting ? (projectDraft ? top.map(JSONValue.string) ?? .null : .null) : projectDraft ? .null : .string("draft")])
            }
        }
        if ltx, f.truthy("dfr"), !StudioFlow.noDFR(way), !ownDraft {
            FlowToggle(label: "DFR", on: q == "dfr",
                       help: t("Höchste Qualität: über die ganze Länge scharf, rund anderthalbfache Zeit", "Best quality: sharp over the whole clip, about 1.5 times the time")) {
                set(q == "dfr" ? ["quality": .string("standard"), "temporal_upscale": .null] : ["quality": drafting ? .null : .string("dfr")])
            }
        }
        if f.truthy("refine"), !ownDraft {
            FlowToggle(label: t("Bestes Bild", "Best picture"), on: q == "refine",
                       help: t("Zwei Durchgänge: erst Bewegung und Ton, dann das Bild fein nachgezeichnet. Aus: ein Durchgang.",
                               "Two passes: motion and sound first, then the picture is redrawn finely. Off: one pass.")) {
                set(["quality": q == "refine" ? .string("standard") : drafting ? .null : .string("refine"), "width": .null, "height": .null])
            }
        }
        if ltx, f.truthy("motion_speed") {
            let speed = s.params["motion_speed"]?.doubleValue ?? 1, times = Int((1 / max(0.01, speed)).rounded())
            FlowToggle(label: speed < 1 ? t("Zeitlupe \(times)×", "Slow motion \(times)×") : t("Zeitlupe 2×", "Slow motion 2×"), on: speed < 1,
                       help: t("Echte Zeitlupe mit der LoRA „Slow Motion Control“ und einem Startbild; den Faktor stellst du unter „Feineinstellung“ ein.",
                               "Real slow motion with the \"Slow Motion Control\" LoRA and a start image; set the factor under \"Fine tuning\".")) {
                set(["motion_speed": speed < 1 ? .null : .double(0.5)])
            }
        }
        if ltx, f.truthy("temporal_upscale"), q == "dfr" {
            let on = s.params.truthy("temporal_upscale")
            FlowToggle(label: "48 fps", on: on, help: t("Zeitlich verdoppelt, langsamer (nur mit DFR)", "Temporal upscale, slower (DFR only)")) {
                set(on ? ["temporal_upscale": .null] : drafting ? ["temporal_upscale": .bool(true)] : ["temporal_upscale": .bool(true), "quality": .string("dfr")])
            }
        }
    }

    /// Aussehen des Projekts: von selbst an, ein Klick schaltet es in dieser Szene ab
    @ViewBuilder private func looks(_ model: FlowModel?) -> some View {
        let off = (s.params["loras_off"]?.arrayValue ?? []).compactMap(\.stringValue)
        ForEach(StudioLoRAs.looks(p, s, bases: model?.loraBases ?? []), id: \.lora.modelID) { l in
            let name = StudioLoRAs.short(StudioLoRAs.name(l.lora.modelID)), strength = formatDecimal(l.lora.strength)
            FlowToggle(label: t("Projekt-Look: \(name)", "Project look: \(name)"), on: l.on,
                       help: t("Aussehen des Projekts, Stärke \(strength). ", "The project's look, strength \(strength). ")
                           + (l.on ? t("Klick schaltet es nur in dieser Szene ab.", "Click to switch it off in this scene only.")
                               : t("In dieser Szene abgeschaltet; Klick schaltet es wieder ein.", "Off in this scene; click to switch it on again."))) {
                let list = l.on ? off + [l.lora.modelID] : off.filter { $0 != l.lora.modelID }
                set(["loras_off": list.isEmpty ? .null : .array(list.map(JSONValue.string))])
            }
        }
    }

    /// Die LoRAs der Szene und die für dieses Modell empfohlenen, die gerade passen
    @ViewBuilder private func loras(_ model: FlowModel?, family: String) -> some View {
        let own = s.params["loras"]?.arrayValue ?? [], chosen = own.compactMap { $0["model_id"]?.stringValue }
        ForEach(SceneServerLoRAs.offered(p, s, seat, model, family: family, chosen: chosen), id: \.self) { id in
            let on = chosen.contains(id), item = StudioLoRAs.all.first { $0.id == id }
            FlowToggle(label: "LoRA: " + StudioLoRAs.short(StudioLoRAs.name(id)), on: on,
                       help: [item?.help ?? "", (item?.trigger).flatMap { $0.isEmpty ? nil : "Trigger: \($0)" } ?? ""].filter { !$0.isEmpty }.joined(separator: " · ")) {
                let list = on ? own.filter { $0["model_id"]?.stringValue != id }
                    : own + [.object(["model_id": .string(id), "strength": .double(item?.strength ?? 0.8)])]
                set(["loras": .array(list)])
            }
        }
    }
}

enum SceneServerLoRAs {
    /// Zum Modell passende LoRAs auf seinem Server
    static func fitting(_ seat: StudioRemote.Seat, _ model: FlowModel?) -> [StudioLoRAItem] {
        guard let server = try? RemoteStore.shared.get(seat.server), let bases = model?.loraBases, !bases.isEmpty else { return [] }
        return StudioLoRAs.on(server).filter { bases.contains($0.family) }
    }

    /// Höchstens fünf Schalter: die gewählten, dann die empfohlenen, deren Voraussetzung erfüllt ist
    static func offered(_ p: StudioProject, _ s: StudioScene, _ seat: StudioRemote.Seat, _ model: FlowModel?, family: String, chosen: [String]) -> [String] {
        let way = StudioFlow.wayOf(s), q = s.params
        var uses = Set<String>()
        if q.truthy("image_asset_id") { uses.insert("start_image") }
        if way == .loop { uses.insert("loop") }
        if way == .ends { uses.insert("end_image") }
        if (q["motion_speed"]?.doubleValue ?? 1) < 1 { uses.insert("motion_speed") }
        if q.truthy("audio_from") || q.truthy("audio_asset_id") { uses.insert("audio_input") }
        let look = Set(StudioLoRAs.looks(p, s, bases: model?.loraBases ?? []).map(\.lora.modelID))
        let more = fitting(seat, model).filter { l in
            l.recommendedFor.contains(family) && (l.use.map(uses.contains) ?? true) && !chosen.contains(l.id) && !look.contains(l.id)
        }
        return Array((chosen + more.map(\.id)).prefix(5))
    }
}

// MARK: - Feineinstellung

/// Genaue Werte einer Szene auf dem Server: Qualität, Zeitlupe, Dekodieren, Kompression, LoRAs mit Stärke
struct SceneServerFine: View {
    let p: StudioProject
    let s: StudioScene
    let seat: StudioRemote.Seat
    let update: (StudioParams) -> Void

    private func set(_ fields: [String: JSONValue]) { update(["params": .object(fields)]) }

    private static let speeds: [(Double, String)] = [(0.5, "2×"), (0.2, "5×"), (0.1, "10×"), (0.05, "20×"), (0.025, "40×")]

    var body: some View {
        let f = StudioRemote.features(seat), family = StudioRemote.row(seat)?["family"]?.stringValue ?? ""
        let model = StudioRemote.flowModel(seat)
        VStack(alignment: .leading, spacing: 7) {
            if s.kind == "video", family == "ltx25" || f.truthy("refine") { quality(f, ltx: family == "ltx25") }
            if s.kind == "video", family == "ltx25" { ltx(f) }
            SceneServerLoRAList(p: p, s: s, fitting: SceneServerLoRAs.fitting(seat, model), bases: model?.loraBases ?? [], set: set)
        }
    }

    @ViewBuilder private func quality(_ f: JSONValue, ltx: Bool) -> some View {
        let fixed = ltx && StudioRemote.plainWay(s), own = s.params["quality"]?.stringValue ?? ""
        let top = ltx ? "dfr" : "refine"
        let project = p.settings.videoQuality == "draft" ? t("Entwurf", "draft")
            : p.settings.videoQuality == "dfr" ? (ltx ? "DFR" : t("Bestes Bild", "best picture")) : ltx ? t("Standard", "standard") : t("ein Durchgang", "one pass")
        Picker(t("Qualität", "Quality"), selection: Binding(get: { fixed ? "standard" : own }, set: { v in
            var fields: [String: JSONValue] = ["quality": v.isEmpty ? .null : .string(v)]
            if v != "dfr" && s.params["temporal_upscale"] != nil { fields["temporal_upscale"] = .null }
            if v.isEmpty { fields["width"] = .null; fields["height"] = .null }
            set(fields)
        })) {
            Text(t("wie im Projekt (\(project))", "as in the project (\(project))")).tag("")
            if f.truthy("draft_stage"), !fixed { Text(t("Entwurf zuerst, dann „⇧ Final“", "Draft first, then \"⇧ Final\"")).tag("draft") }
            Text(ltx ? t("Standard", "Standard") : t("Ein Durchgang", "One pass")).tag("standard")
            if f.truthy(top) { Text(ltx ? t("Höchste Qualität (DFR)", "Best quality (DFR)") : t("Bestes Bild (zwei Durchgänge)", "Best picture (two passes)")).tag(top) }
        }
        .disabled(fixed)
        if fixed {
            Text(t("Mit Endbild, Schleife oder Layout rechnet LTX-2.5 im Standardweg.", "With an end image, a loop or a layout, LTX-2.5 renders the standard way."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        }
    }

    @ViewBuilder private func ltx(_ f: JSONValue) -> some View {
        if f.truthy("motion_speed") {
            Picker(t("Zeitlupe", "Slow motion"), selection: Binding(get: { s.params["motion_speed"]?.doubleValue ?? 1 },
                                                                  set: { set(["motion_speed": $0 < 1 ? .double($0) : .null]) })) {
                Text(t("aus (Echtzeit)", "off (real time)")).tag(1.0)
                ForEach(Self.speeds, id: \.0) { v, label in Text(label).tag(v) }
            }
        }
        if f.truthy("fast_decode") {
            Toggle(t("Schnell dekodieren (etwas kontrastreicher)", "Fast decoding (a little more contrasty)"),
                   isOn: Binding(get: { s.params.truthy("fast_decode") }, set: { set(["fast_decode": $0 ? .bool(true) : .null]) }))
        }
        if RemoteDraft.knowsSpark(f) {
            Toggle(t("Schneller rechnen mit Spark", "Faster with Spark"),
                   isOn: Binding(get: { (s.params["sparse_attention"]?.stringValue ?? f["recommended"]?["sparse_attention"]?.stringValue) == "spark-attn" },
                                 set: { set(["sparse_attention": $0 == (f["recommended"]?["sparse_attention"]?.stringValue == "spark-attn") ? .null : .string($0 ? "spark-attn" : "off")]) }))
                .help(t("Rechnet in der zweiten Stufe nur die wichtigsten Teile der Attention. Gemessen auf einer gemieteten RTX 4080 SUPER in 1080p in bester Qualität: 10 s in 4:06 statt 5:31 min, 5 s in 2:22 statt 2:37 min, das Bild gleichwertig. Je länger der Clip, desto mehr spart es. Bei Endbild und Schleife ohne Wirkung.",
                      "Computes only the most important parts of the attention in the second stage. Measured on a rented RTX 4080 SUPER at 1080p in the best quality: 10 s in 4:06 instead of 5:31 min, 5 s in 2:22 instead of 2:37 min, with an equivalent picture. The longer the clip, the more it saves. No effect with an end image or a loop."))
        }
        if let base = f["img_compression"]?.doubleValue, s.params.truthy("image_asset_id") {
            NumSlider(label: t("Startbild-Kompression", "Start image compression"), value: s.params["img_compression"]?.doubleValue ?? base,
                      range: 0...100, step: 1, reset: base) { v in set(["img_compression": v == base ? .null : .int(Int(v.rounded()))]) }
                .help(t("Höher löst das Video stärker vom Startbild, es bewegt sich mehr.", "Higher detaches the video more from the start image, it moves more."))
        }
    }
}

/// LoRAs dieser Szene mit Stärke; die des Projekts gelten von selbst und lassen sich hier abschalten
private struct SceneServerLoRAList: View {
    let p: StudioProject
    let s: StudioScene
    let fitting: [StudioLoRAItem]
    let bases: [String]
    let set: ([String: JSONValue]) -> Void

    private var own: [StudioCharacterLoRA] {
        (s.params["loras"]?.arrayValue ?? []).compactMap { l in
            l["model_id"]?.stringValue.map { StudioCharacterLoRA(modelID: $0, strength: l["strength"]?.doubleValue ?? 0.8) }
        }
    }

    var body: some View {
        if !fitting.isEmpty || !own.isEmpty {
            let looks = Set(StudioLoRAs.looks(p, s, bases: bases).map(\.lora.modelID))
            LoRAList(loras: own, title: t("LoRAs dieser Szene", "LoRAs of this scene"), offered: fitting.filter { !looks.contains($0.id) }) { set(["loras": $0]) }
        }
    }
}

// MARK: - Hinweise

/// Unter der Leiste: Szenen, die ein Modell dieses Macs fest gewählt haben, obwohl gerade ein Server rechnet
struct StudioPinnedNote: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject

    var body: some View {
        let list = StudioRemote.pinnedHere(project)
        if let server = RemoteStore.shared.active, !list.isEmpty {
            HStack(spacing: 8) {
                Text(list.count == 1 ? t("\(StudioFlow.sceneRef(project, list[0].id)) rechnet mit einem Modell dieses Macs.", "\(StudioFlow.sceneRef(project, list[0].id)) computes with a model of this Mac.")
                     : t("\(list.count) Szenen rechnen mit einem Modell dieses Macs.", "\(list.count) scenes compute with a model of this Mac."))
                    .foregroundStyle(.secondary)
                Button(t("Auf \(server.name) rechnen", "Compute on \(server.name)")) {
                    Task { await model.batch(list.map { ("scene.update", ["id": .string($0.id), "model_id": .null]) }) }
                }
                .controlSize(.small)
                .help(t("Die Szenen folgen dann „Wo rechnen?“ unten rechts in der Statusleiste. ⌘Z nimmt es zurück.",
                        "The scenes then follow \"Where to compute?\" at the bottom right in the status bar. ⌘Z takes it back."))
            }
            .font(.caption)
        }
    }
}

/// Projekt: Qualität der Videoszenen, wenn sie auf einem Server rechnen
struct StudioVideoQuality: View {
    let project: StudioProject
    let update: (StudioParams) -> Void

    private var ltx: Bool {
        let f = StudioRemote.seat(lane: "video", kind: "video", model: nil).map(StudioRemote.features)
        return f?.truthy("dfr") ?? false
    }

    var body: some View {
        let seats = [StudioRemote.seat(lane: "video", kind: "video", model: nil)].compactMap { $0 }
            + project.scenes.filter { $0.lane == "video" && $0.kind == "video" }.compactMap(StudioRemote.seat)
        if seats.contains(where: { StudioRemote.features($0).truthy("dfr") || StudioRemote.features($0).truthy("refine") }) {
            let now = project.settings.videoQuality.isEmpty ? "dfr" : project.settings.videoQuality
            VStack(alignment: .leading, spacing: 4) {
                Text(t("Qualität der Videoszenen auf dem Server", "Quality of the video scenes on the server")).font(.caption).foregroundStyle(.secondary)
                FlowWrap(spacing: 6) {
                    FlowToggle(label: t("Beste", "Best"), on: now == "dfr") { update(["video_quality": .string("dfr")]) }
                    FlowToggle(label: t("Schneller", "Faster"), on: now == "standard") { update(["video_quality": .string("standard")]) }
                    FlowToggle(label: t("Entwurf", "Draft"), on: now == "draft") { update(["video_quality": .string("draft")]) }
                }
                Text(now == "draft" ? t("Erst die erste Stufe jedes Clips: Bewegung, Kamera und Ton stehen, das Bild ist noch weich. „⇧ Final“ rechnet daraus den fertigen Clip.",
                                        "First only the first stage of every clip: motion, camera and sound are set, the picture is still soft. \"⇧ Final\" makes the finished clip from it.")
                     : now == "standard" ? t("LTX-2.5 in 1080p im Standardweg: rund ein Drittel schneller, Feines wird zum Ende hin weicher.",
                                             "LTX-2.5 at 1080p the standard way: about a third faster, fine detail gets softer towards the end.")
                     : t("LTX-2.5 in 1080p mit DFR: über die ganze Länge scharf.", "LTX-2.5 at 1080p with DFR: sharp over the whole clip."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
        }
    }
}

extension Panels {
    @MainActor
    static func chooseVideo(_ title: String) -> URL? {
        let panel = NSOpenPanel()
        panel.title = title
        panel.allowedContentTypes = [.movie, .mpeg4Movie, .quickTimeMovie]
        panel.allowsMultipleSelection = false
        return panel.runModal() == .OK ? panel.url : nil
    }
}

extension AssetStore {
    /// Eine Datei des Nutzers in die Ablage kopieren, ohne sie ganz in den Speicher zu lesen
    func addUpload(copying url: URL) throws -> AssetRecord {
        let copy = FileManager.default.temporaryDirectory.appendingPathComponent("nvai-upload-\(UUID().uuidString).\(url.pathExtension)")
        try FileManager.default.copyItem(at: url, to: copy)
        return try addUpload(moving: copy, originalName: url.lastPathComponent)
    }
}
