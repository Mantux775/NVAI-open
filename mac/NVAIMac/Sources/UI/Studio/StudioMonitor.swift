import AppKit
import AVKit
import SwiftUI

/// Merkt sich, ob die Maus über einer Ansicht steht. Eine Klasse, damit Ereignis-Wächter (NSEvent) immer den
/// aktuellen Wert lesen.
final class HoverFlag {
    var inside = false
}

/// Monitor wie studio/Monitor.tsx unter Windows: das Programm (Schnitt) oder, nach einem Klick ins Material, die Quelle.
/// Keine eigenen Transportknöpfe (Abspielen oben oder Leertaste, Spulen im Lineal). Mit dem Werkzeug Skalieren (Z):
/// Ziehen setzt einen Keyframe am Abspielkopf, ein Klick den Fokuspunkt, das Mausrad skaliert fein.
struct StudioMonitor: View {
    @ObservedObject var model: StudioModel
    @ObservedObject private var preview: StudioPreview
    @State private var liveScale: Double?
    @State private var wheelScale: Double?
    @State private var wheelTask: Task<Void, Never>?
    @State private var wheelMonitor: Any?
    @State private var hover = HoverFlag()
    /// Vorschau im Vollbild (seit 1.4.0): dieselbe Ansicht im eigenen Fenster, mit Abspielknopf und Zeitbalken
    let fullscreen: Bool

    init(model: StudioModel, fullscreen: Bool = false) {
        self.model = model
        self.preview = model.preview
        self.fullscreen = fullscreen
    }

    var body: some View {
        VStack(spacing: 0) {
            if let source = model.source {
                sourceView(source)
            } else {
                program
            }
            bottomBar
        }
        // Rechtsklick in die Vorschau (seit 1.4.0; Nutzer 3.12.2026: „in der normalen vorschau ist aktuell auch nur
        // rechtsklick vom browser“)
        .contextMenu { monitorMenu }
        .onChange(of: model.source?.id) { _, _ in if !fullscreen { startSource() } }
        .onAppear { installWheel() }
        .onDisappear {
            removeWheel()
            // die Quelle nicht hinter einem anderen Reiter weiterspielen (das Vollbildfenster teilt den Player)
            if !fullscreen { model.sourcePlayer?.pause() }
        }
    }

    // MARK: Rechtsklick (wie Monitor.tsx und monitorMenu in panels/Studio.tsx unter Windows)

    @ViewBuilder private var monitorMenu: some View {
        Button(model.monitorFull ? t("Vollbild beenden", "Exit full screen") : t("Vollbild", "Full screen")) {
            model.toggleMonitorFull()
        }
        .keyboardShortcut("f", modifiers: [])
        if model.source != nil {
            Button(t("Zurück zum Schnitt", "Back to the edit")) { model.leaveSource() }
        } else if let p = model.project {
            Button(model.playing ? t("Anhalten", "Pause") : t("Abspielen", "Play")) { model.togglePlay() }
                .keyboardShortcut(.space, modifiers: [])
                .disabled(p.clips.isEmpty)
            Menu(t("Springen", "Go to")) {
                Button(t("Zum Anfang", "To the start")) { model.seek(0) }
                Button(t("Voriger Schnitt", "Previous cut")) { model.jumpCut(-1) }.keyboardShortcut(.upArrow, modifiers: [])
                Button(t("Nächster Schnitt", "Next cut")) { model.jumpCut(1) }.keyboardShortcut(.downArrow, modifiers: [])
                Button(t("Zum Ende", "To the end")) { model.seek(p.editDuration) }
            }
            .disabled(p.clips.isEmpty)
            if let c = model.clipInPicture {
                Divider()
                Button(t("Clip im Bild auswählen", "Select the clip in the picture")) { model.select(.clip, Set(model.linkedIDs(c.id))) }
                Button(t("Am Abspielkopf schneiden", "Cut at the playhead")) { Task { await model.razorAtPlayhead() } }
                    .keyboardShortcut("k")
                Button(t("Standbild hier ins Material", "Still image here into the media")) {
                    Task { await model.stillHere(c.id, at: model.playhead) }
                }
                .disabled(p.media[c.assetID]?.kind != "video")
                Button(t("Ton trennen", "Detach audio")) { Task { await model.detachAudio([c.id]) } }
                    .disabled(!model.detachable(c))
                Button { model.tool = model.tool == .scale ? .select : .scale } label: {
                    if model.tool == .scale { Label(t("Skalieren", "Scale"), systemImage: "checkmark") } else { Text(t("Skalieren", "Scale")) }
                }
                .keyboardShortcut("z", modifiers: [])
            }
            Divider()
            Button(t("Text hier einfügen", "Add text here")) { Task { await model.addText() } }
                .disabled(p.clips.isEmpty && p.texts.isEmpty)
            Button(t("Marker hier", "Marker here")) { Task { await model.addMarker("note") } }
                .keyboardShortcut("m", modifiers: [])
                .disabled(p.clips.isEmpty)
            if let c = model.clipInPicture, let r = AssetSnapshot.shared.get(c.assetID) {
                Button(t("Im Finder zeigen", "Show in Finder")) {
                    NSWorkspace.shared.activateFileViewerSelecting([AssetStore.shared.fileURL(r.filename)])
                }
            }
        }
    }

    // MARK: Programm

    /// Der Clip, den das Werkzeug Skalieren trifft: der gewählte, wenn er am Abspielkopf sichtbar ist, sonst der oberste.
    private var scaleTarget: StudioClip? {
        guard model.tool == .scale, !model.playing, let p = model.project else { return nil }
        let visible = p.clips.filter { c in
            c.track.hasPrefix("V") && c.start <= model.playhead && model.playhead < c.end
                && !(p.tracks.first { $0.id == c.track }?.isHidden ?? false)
        }
        if let c = model.clip, visible.contains(where: { $0.id == c.id }) { return c }
        return visible.max { StudioTrack.number($0.track) < StudioTrack.number($1.track) }
    }

    private var program: some View {
        GeometryReader { geo in
            let p = model.project
            let aspect = p.map { CGFloat($0.settings.width) / CGFloat($0.settings.height) } ?? 16 / 9
            let w = min(geo.size.width, geo.size.height * aspect)
            let h = w / aspect
            let rect = CGRect(x: (geo.size.width - w) / 2, y: (geo.size.height - h) / 2, width: w, height: h)
            let target = scaleTarget
            let current = target.map { $0.scaleAt($0.mediaAt(model.playhead - $0.start)) } ?? 1
            let anchor = target?.anchor ?? [0.5, 0.5]
            ZStack(alignment: .topLeading) {
                Color.black
                if let img = preview.image {
                    Image(decorative: img, scale: 1).resizable().aspectRatio(contentMode: .fit)
                        .frame(width: w, height: h)
                        .scaleEffect((liveScale ?? wheelScale).map { $0 / current } ?? 1, anchor: UnitPoint(x: anchor[0], y: anchor[1]))
                        .clipped()
                        .offset(x: rect.minX, y: rect.minY)
                }
                // Textblöcke (seit 1.11.0): Rahmen zum Wählen und Ziehen, das Werkzeug Text setzt neue
                if let p, !model.playing, model.tool == .select || model.tool == .text, w > 1, h > 1 {
                    StudioTextLayer(model: model, project: p, size: CGSize(width: w, height: h)).offset(x: rect.minX, y: rect.minY)
                }
                if let target {
                    let shown = liveScale ?? wheelScale ?? current
                    Circle().stroke(Color.white, lineWidth: 1.5).frame(width: 14, height: 14)
                        .overlay(Circle().fill(Color.white).frame(width: 3, height: 3))
                        .offset(x: rect.minX + CGFloat(anchor[0]) * w - 7, y: rect.minY + CGFloat(anchor[1]) * h - 7)
                        .allowsHitTesting(false)
                    Text("\(Int((shown * 100).rounded())) %  " + t("Ziehen: skalieren (Keyframe am Abspielkopf) · Klick: Fokuspunkt · Mausrad: fein",
                                                                   "Drag: scale (keyframe at the playhead) · Click: focus point · Wheel: fine"))
                        .font(.caption).padding(.horizontal, 8).padding(.vertical, 4)
                        .background(.black.opacity(0.6), in: RoundedRectangle(cornerRadius: 4)).foregroundStyle(.white)
                        .frame(width: w, alignment: .leading)
                        .offset(x: rect.minX, y: rect.maxY - 28)
                        .allowsHitTesting(false)
                    // Geste vor dem Verschieben anbringen: g.location zählt dann ab der Bildecke (vorher ab der Ecke des
                    // ganzen Monitors, der Fokuspunkt lag daneben, im Hochformat immer am rechten Rand)
                    Color.clear.contentShape(Rectangle()).frame(width: w, height: h)
                        .pointerStyle(.rowResize)
                        .gesture(DragGesture(minimumDistance: 0).onChanged { g in
                            if abs(g.translation.height) > 3 || abs(g.translation.width) > 3 {
                                liveScale = min(8, max(0.1, current * exp(-Double(g.translation.height) / 200)))
                            }
                        }.onEnded { g in
                            let moved = abs(g.translation.height) > 3 || abs(g.translation.width) > 3
                            if moved, let value = liveScale {
                                Task { await model.run("clip.key", ["id": .string(target.id), "at": .int(model.playhead), "value": .double(value)]) }
                            } else {
                                // Klick ohne Ziehen: Fokuspunkt an diese Stelle
                                let ax = min(1, max(0, (g.location.x) / w)), ay = min(1, max(0, (g.location.y) / h))
                                Task { await model.run("clip.update", ["id": .string(target.id), "anchor": .array([.double(ax), .double(ay)])]) }
                            }
                            liveScale = nil
                        })
                        .offset(x: rect.minX, y: rect.minY)
                }
            }
            .onHover { hover.inside = $0 }
        }
    }

    /// Mausrad ±5 % je Raste; 350 ms nach der letzten Raste wird der Keyframe gesetzt. Nur über dem Monitor und nur
    /// mit dem Werkzeug Skalieren; der Wächter fragt beides bei jedem Ereignis neu ab (vorher hing er am Hover des
    /// Ziels: Wechselte das Werkzeug, während die Maus über dem Monitor stand, schluckte er danach jedes Scrollen).
    private func installWheel() {
        removeWheel()
        wheelMonitor = NSEvent.addLocalMonitorForEvents(matching: .scrollWheel) { e in
            guard hover.inside, !StageDesk.shared.isOpen, e.scrollingDeltaY != 0, model.source == nil, let target = scaleTarget else { return e }
            let base = wheelScale ?? target.scaleAt(target.mediaAt(model.playhead - target.start))
            // je Raste 5 %, auf dem Trackpad stufenlos im selben Maß
            let step = e.hasPreciseScrollingDeltas ? pow(1.05, Double(e.scrollingDeltaY) / 12) : e.scrollingDeltaY > 0 ? 1.05 : 1 / 1.05
            wheelScale = min(8, max(0.1, base * step))
            wheelTask?.cancel()
            wheelTask = Task {
                try? await Task.sleep(nanoseconds: 350_000_000)
                guard !Task.isCancelled, let value = wheelScale else { return }
                await model.run("clip.key", ["id": .string(target.id), "at": .int(model.playhead), "value": .double(value)])
                wheelScale = nil
            }
            return nil
        }
    }

    private func removeWheel() {
        if let wheelMonitor { NSEvent.removeMonitor(wheelMonitor) }
        wheelMonitor = nil
    }

    // MARK: Quelle

    private func startSource() {
        model.sourcePlayer?.pause()
        model.sourcePlayer = nil
        guard let r = model.source, StudioMaterial.isVideo(r) || StudioMaterial.isAudio(r) else { return }
        let p = AVPlayer(url: AssetStore.shared.fileURL(r.filename))
        model.sourcePlayer = p
        p.play()
    }

    /// Quelle wie in Monitor.tsx: das Material selbst (Video und Ton spielen sofort, mit Bedienleiste), Angaben und
    /// „Zurück zum Schnitt“ stehen in der Unterleiste.
    @ViewBuilder private func sourceView(_ r: AssetRecord) -> some View {
        ZStack {
            Color.black
            if StudioMaterial.isVideo(r), let player = model.sourcePlayer {
                VideoPlayer(player: player)
            } else if StudioMaterial.isAudio(r), let player = model.sourcePlayer {
                VStack {
                    Text("♪").font(.system(size: 48)).foregroundStyle(.secondary)
                    VideoPlayer(player: player).frame(height: 44)
                }
                .padding(.horizontal, 24)
            } else if let img = NSImage(contentsOf: AssetStore.shared.fileURL(r.filename)) {
                Image(nsImage: img).resizable().aspectRatio(contentMode: .fit)
            }
        }
    }

    /// „5,0 s · 1920×1088“ wie assetFacts unter Windows.
    private func facts(_ r: AssetRecord) -> String {
        let m = model.project?.media[r.id] ?? StudioMediaCache.shared.get(r.id)
        var parts: [String] = []
        if let d = m?.duration, !(m?.kind == "image") { parts.append(formatSeconds(d, digits: 1) + " s") }
        if let w = m?.width ?? r.meta["width"]?.intValue, let h = m?.height ?? r.meta["height"]?.intValue { parts.append("\(w)×\(h)") }
        return parts.joined(separator: " · ")
    }

    // MARK: Unterleiste

    private var bottomBar: some View {
        HStack(spacing: 8) {
            if let r = model.source {
                Text(t("Quelle", "Source").uppercased()).font(.system(size: 9, weight: .bold))
                    .padding(.horizontal, 5).padding(.vertical, 2)
                    .background(Color.yellow.opacity(0.85), in: RoundedRectangle(cornerRadius: 3)).foregroundStyle(.black)
                Text(verbatim: StudioMaterial.label(r)).font(.callout).lineLimit(1).truncationMode(.tail).help(StudioMaterial.label(r))
                Text(verbatim: facts(r)).font(.caption).foregroundStyle(.secondary).fixedSize()
                Spacer(minLength: 8)
                Button(t("Zurück zum Schnitt", "Back to the edit")) { model.leaveSource() }.help("Esc").fixedSize()
                fullButton
            } else if let p = model.project {
                if fullscreen {
                    Button { model.togglePlay() } label: { Image(systemName: model.playing ? "pause.fill" : "play.fill") }
                        .buttonStyle(.borderless).disabled(p.clips.isEmpty).help(t("Abspielen (Leertaste)", "Play (Space)"))
                }
                Text(timecode(model.playhead, p) + (fullscreen ? "" : " / " + timecode(p.editDuration, p)))
                    .font(.system(.callout, design: .monospaced))
                if fullscreen {
                    // Zeitbalken: Die Zeitleiste ist im Vollbild nicht zu sehen; Ziehen setzt den Abspielkopf und hält an
                    Slider(value: Binding(get: { Double(model.playhead) }, set: { model.seek(model.roundFrame(Int($0))) }),
                           in: 0...Double(max(1, p.editDuration)))
                        .controlSize(.small)
                    Text(timecode(p.editDuration, p)).font(.system(.caption, design: .monospaced)).foregroundStyle(.secondary)
                } else {
                    if p.clips.isEmpty {
                        Text(t("Der Schnitt ist leer: Szenen übernehmen oder Material auf eine Spur ziehen.",
                               "The edit is empty: conform scenes or drag media onto a track.")).font(.caption).foregroundStyle(.secondary)
                    }
                    Spacer()
                }
                Text(verbatim: "\(p.settings.width) × \(p.settings.height) · \(fpsText(p)) fps").font(.caption).foregroundStyle(.secondary)
                fullButton
            }
        }
        .padding(.horizontal, 8).padding(.vertical, fullscreen ? 8 : 4)
    }

    /// Vollbild an und aus (F); im Vollbild beschriftet, sonst als Zeichen
    @ViewBuilder private var fullButton: some View {
        if fullscreen {
            Button(t("Vollbild beenden", "Exit full screen")) { model.toggleMonitorFull() }.help("Esc").fixedSize()
        } else {
            Button { model.toggleMonitorFull() } label: { Image(systemName: "arrow.up.left.and.arrow.down.right") }
                .buttonStyle(.borderless)
                .help(t("Vorschau im Vollbild (F)", "Preview in full screen (F)"))
        }
    }

    private func fpsText(_ p: StudioProject) -> String {
        let fps = Double(p.settings.fps[0]) / Double(p.settings.fps[1])
        return fps == fps.rounded() ? String(Int(fps)) : formatDecimal(fps, digits: 3)
    }

    /// HH:MM:SS:FF wie unter Windows.
    private func timecode(_ ticks: Int, _ p: StudioProject) -> String {
        let frames = Int((Double(ticks) / Double(p.frameTicks)).rounded(.down))
        let fps = max(1, Int((Double(p.settings.fps[0]) / Double(p.settings.fps[1])).rounded()))
        let s = frames / fps
        return String(format: "%02d:%02d:%02d:%02d", s / 3600, s / 60 % 60, s % 60, frames % fps)
    }
}
