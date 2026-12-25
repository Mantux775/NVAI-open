import AppKit
import SwiftUI

// Textblöcke auf der Zeitleiste und im Monitor (seit 1.11.0, wie textEl in Timelines.tsx und die Textebene in Monitor.tsx
// unter Windows seit 1.9.0).

// MARK: - Zeitleiste

/// Textblock auf einer Textspur: anklicken wählt (und setzt den Abspielkopf hinein), ziehen verschiebt, auch auf eine
/// andere Textspur, Kanten trimmen, Rauten = Animations-Keys. Doppelklick: Text bearbeiten.
struct TextBlock: View {
    @ObservedObject var model: StudioModel
    let x: StudioText
    let project: StudioProject
    let height: CGFloat
    let layout: StudioTimeline.Layout
    @State private var left: CGFloat = 0
    @State private var right: CGFloat = 0

    private var rows: [String] { project.tracks(of: "text").map(\.id) }

    var body: some View {
        let selected = model.isSelected(.text, x.id)
        let hidden = project.tracks.first { $0.id == x.track }?.isHidden ?? false
        let w = max(4, CGFloat(model.x(x.duration)) - left + right)
        let title = StudioTextNames.title(x)
        ZStack(alignment: .topLeading) {
            RoundedRectangle(cornerRadius: 4).fill(Color.purple.opacity(0.34))
            HStack(spacing: 4) {
                Text(verbatim: "T").font(.system(size: 11, weight: .bold, design: .serif)).foregroundStyle(Color.purple.mix(with: .white, by: 0.55))
                Text(verbatim: title).font(.caption).lineLimit(1)
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 5)
            .frame(width: w, height: height, alignment: .leading)
            ForEach(x.keys, id: \.at) { k in
                Image(systemName: "diamond.fill").font(.system(size: 7)).foregroundStyle(.yellow)
                    .frame(width: 11, height: height).contentShape(Rectangle())
                    .offset(x: CGFloat(model.x(k.at)) - 5.5)
                    .help(t("Klick springt hin, Doppelklick löscht den Key", "Click jumps there, double-click deletes the key"))
                    .onTapGesture(count: 2) {
                        Task { await model.run("text.key", ["id": .string(x.id), "at": .int(x.start + k.at), "delete": .bool(true)]) }
                    }
                    .onTapGesture {
                        model.select(.text, x.id)
                        model.seek(x.start + k.at)
                    }
            }
            if model.tool == .select || model.tool == .text {
                edge(leading: true)
                edge(leading: false).offset(x: w - 6)
            }
        }
        .frame(width: w, height: height, alignment: .topLeading)
        .overlay(RoundedRectangle(cornerRadius: 4).stroke(selected ? Color.accentColor : Color.purple.opacity(0.7), lineWidth: selected ? 2 : 1))
        .opacity(hidden ? 0.5 : 1)
        .offset(x: left + (selected ? model.groupDrag : 0), y: selected ? model.groupDragY : 0)
        .contentShape(Rectangle())
        .help("\(x.text.isEmpty ? t("(leer)", "(empty)") : x.text) · \(x.font)\n"
              + t("Doppelklick: Text bearbeiten · Rechtsklick: Menü", "Double-click: edit the text · Right-click: menu"))
        .onTapGesture(count: 2) { model.editText(x.id) }
        .onTapGesture {
            model.select(.text, x.id, additive: model.shiftHeld || NSEvent.modifierFlags.contains(.command))
            if model.selected.count == 1 { model.showText(x) }
        }
        .gesture(moveGesture, including: model.tool == .razor ? .subviews : .all)
        .contextMenu { menu }
    }

    private var moveGesture: some Gesture {
        DragGesture(minimumDistance: 4, coordinateSpace: .named("timeline")).onChanged { g in
            if !model.isSelected(.text, x.id) { model.select(.text, x.id) }
            let (delta, by) = planned(g.translation)
            model.groupDrag = CGFloat(model.x(delta))
            model.groupDragY = by == 0 ? 0 : shifted(x.track, by).map { (layout.tracks[$0] ?? 0) - (layout.tracks[x.track] ?? 0) } ?? 0
        }.onEnded { g in
            let (delta, by) = planned(g.translation)
            model.groupDrag = 0
            model.groupDragY = 0
            model.snapLine = nil
            guard delta != 0 || by != 0 else { return }
            // in Zugrichtung zuerst den vordersten: sonst stieße ein Block kurz an seinen noch nicht verschobenen Nachbarn
            let group = project.texts.filter { model.selected.contains($0.id) }
                .sorted { delta > 0 ? $0.start > $1.start : $0.start < $1.start }
            let commands: [(String, StudioParams)] = group.map { b in
                var params: StudioParams = ["id": .string(b.id), "start": .int(b.start + delta)]
                if by != 0, let target = shifted(b.track, by) { params["track"] = .string(target) }
                return ("text.update", params)
            }
            Task { await model.batch(commands) }
        }
    }

    private func planned(_ translation: CGSize) -> (Int, Int) {
        let group = project.texts.filter { model.selected.contains($0.id) }
        let raw = Studio.ticks(Double(translation.width) / model.pxPerSecond)
        let delta = max(-(group.map(\.start).min() ?? 0),
                        model.snappedDelta(raw, edges: group.flatMap { [$0.start, $0.end] }, excluding: Set(group.map(\.id))))
        var by = Int((translation.height / (height + 6)).rounded())
        while by != 0 && group.contains(where: { shifted($0.track, by) == nil }) { by += by > 0 ? -1 : 1 }
        return (delta, by)
    }

    private func shifted(_ track: String, _ by: Int) -> String? {
        let all = rows
        guard let i = all.firstIndex(of: track), all.indices.contains(i + by) else { return nil }
        return all[i + by]
    }

    private func target(leading: Bool, _ dx: CGFloat) -> Int {
        let to = model.snapped((leading ? x.start : x.end) + Studio.ticks(Double(dx) / model.pxPerSecond), excluding: [x.id])
        return leading ? min(to, x.end - project.frameTicks) : max(to, x.start + project.frameTicks)
    }

    private func edge(leading: Bool) -> some View {
        Rectangle().fill(Color.white.opacity(0.001)).frame(width: 6, height: height)
            .pointerStyle(.columnResize)
            .gesture(DragGesture(coordinateSpace: .named("timeline")).onChanged { g in
                let to = target(leading: leading, g.translation.width)
                if leading { left = CGFloat(model.x(to - x.start)) } else { right = CGFloat(model.x(to - x.end)) }
            }.onEnded { g in
                let to = target(leading: leading, g.translation.width)
                left = 0
                right = 0
                model.snapLine = nil
                let params: StudioParams = leading ? ["id": .string(x.id), "start": .int(to), "duration": .int(x.end - to)]
                    : ["id": .string(x.id), "duration": .int(to - x.start)]
                Task { await model.run("text.update", params) }
            })
    }

    @ViewBuilder private var menu: some View {
        let ids = model.targets(.text, x.id)
        let inside = model.playhead >= x.start && model.playhead < x.end
        Button(t("Text bearbeiten", "Edit the text")) { model.editText(x.id) }
        Button(t("Key am Abspielkopf", "Key at the playhead")) {
            let values = StudioTextInspector.allValues(x.keyedState(at: Double(model.playhead)))
            Task { await model.run("text.key", ["id": .string(x.id), "at": .int(model.playhead)].merging(values) { $1 }) }
        }
        .disabled(!inside)
        if !x.keys.isEmpty {
            Button(t("Alle Keys löschen", "Delete all keys")) {
                Task { await model.run("text.key", ["id": .string(x.id), "clear": .bool(true)]) }
            }
        }
        Divider()
        Button(t("Ausschneiden", "Cut")) { model.select(.text, Set(ids)); Task { await model.copy(cut: true) } }.keyboardShortcut("x")
        Button(t("Kopieren", "Copy")) { model.select(.text, Set(ids)); Task { await model.copy() } }.keyboardShortcut("c")
        PasteButton(model: model, at: model.playhead)
        Divider()
        Button(t("Löschen", "Delete"), role: .destructive) { model.select(.text, Set(ids)); Task { await model.deleteSelection() } }
            .keyboardShortcut(.delete, modifiers: [])
    }
}

// MARK: - Monitor

/// Rahmen der Textblöcke über dem Monitorbild: anklicken wählt, ziehen verschiebt (die Mitte rastet ein, Umschalt frei),
/// Doppelklick bearbeitet den Text. Mit dem Werkzeug Text setzt ein Klick ins Leere einen neuen Block am Abspielkopf.
/// Gezeichnet wird der Text im Bild selbst (dieselbe Rechnung wie im Export); beim Ziehen zeichnet nur er neu.
struct StudioTextLayer: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject
    let size: CGSize

    private struct Move: Equatable {
        var id: String
        var dx = 0.0, dy = 0.0
        var middleX = false, middleY = false
    }

    @State private var move: Move?

    /// Blöcke, die sich greifen lassen: am Abspielkopf sichtbare; ein gewählter auch, solange er erst einblendet
    private var blocks: [StudioText] {
        let hidden = Set(project.tracks(of: "text").filter(\.isHidden).map(\.id))
        return project.texts.filter { x in
            guard !hidden.contains(x.track), model.playhead >= x.start, model.playhead < x.end else { return false }
            if model.isSelected(.text, x.id) { return true }
            guard !x.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return false }
            return (x.state(at: Double(model.playhead))?.opacity ?? 0) > 0.003
        }
        .sorted { (StudioTrack.number($0.track), $0.start) < (StudioTrack.number($1.track), $1.start) }
    }

    var body: some View {
        let placing = model.tool == .text
        ZStack(alignment: .topLeading) {
            if placing {
                Color.clear.contentShape(Rectangle())
                    .pointerStyle(.rectSelection)
                    .gesture(SpatialTapGesture().onEnded { tap in
                        let px = min(1, max(0, tap.location.x / max(1, size.width))), py = min(1, max(0, tap.location.y / max(1, size.height)))
                        Task { await model.addText(x: (Double(px) * 1000).rounded() / 1000, y: (Double(py) * 1000).rounded() / 1000) }
                    })
                    .help(t("Klick: Textblock am Abspielkopf einfügen", "Click: add a text block at the playhead"))
            }
            if placing || move != nil {
                // sicherer Bereich: 5 % Rand
                Rectangle().stroke(Color.white.opacity(0.3), style: StrokeStyle(lineWidth: 1, dash: [5, 4]))
                    .padding(.horizontal, size.width * 0.05).padding(.vertical, size.height * 0.05)
                    .allowsHitTesting(false)
            }
            ForEach(blocks) { x in frame(x) }
            if let move, move.middleX {
                Rectangle().fill(Color.pink).frame(width: 1, height: size.height).offset(x: size.width / 2).allowsHitTesting(false)
            }
            if let move, move.middleY {
                Rectangle().fill(Color.pink).frame(width: size.width, height: 1).offset(y: size.height / 2).allowsHitTesting(false)
            }
        }
        .frame(width: size.width, height: size.height, alignment: .topLeading)
        .clipped()
        .contentShape(Rectangle())
        .allowsHitTesting(placing || !blocks.isEmpty)
    }

    private func frame(_ x: StudioText) -> some View {
        let now = x.state(at: Double(model.playhead))
        // blendet er gerade ein oder aus: der Umriss steht dort, wo er danach steht
        let faint = (now?.opacity ?? 0) < 0.3 || now?.chars == 0
        let st = faint ? x.keyedState(at: Double(model.playhead)) : now ?? x.keyedState(at: Double(model.playhead))
        let selected = model.isSelected(.text, x.id)
        let box = StudioTextPainter.extent(x, size: x.size * Double(size.height) * st.scale)
        let dx = move?.id == x.id ? move!.dx : 0, dy = move?.id == x.id ? move!.dy : 0
        return ZStack {
            Rectangle().fill(Color.white.opacity(0.001))
            if faint { Text(verbatim: StudioTextNames.title(x)).font(.caption).foregroundStyle(.white.opacity(0.6)).lineLimit(1) }
            if selected {
                Rectangle().stroke(Color.black.opacity(0.5), lineWidth: 2)
                Rectangle().stroke(Color.cyan, style: StrokeStyle(lineWidth: 1, dash: [4, 3]))
            }
        }
        .frame(width: max(14, box.width + 6), height: max(14, box.height + 4))
        .contentShape(Rectangle())
        .rotationEffect(.degrees(st.rotation))
        .pointerStyle(.grabIdle)
        .help(t("Ziehen: verschieben (Mitte rastet ein, Umschalt frei) · Doppelklick: Text bearbeiten",
                "Drag: move (snaps to the centre, Shift moves freely) · Double-click: edit the text"))
        .onTapGesture(count: 2) { model.editText(x.id) }
        .onTapGesture { model.select(.text, x.id, additive: model.shiftHeld || NSEvent.modifierFlags.contains(.command)) }
        .gesture(DragGesture(minimumDistance: 3, coordinateSpace: .global).onChanged { g in
            if !model.isSelected(.text, x.id) { model.select(.text, x.id) }
            let m = planned(x, g.translation)
            move = m
            model.preview.show(project, at: Studio.seconds(model.playhead), moved: (x.id, m.dx, m.dy))
        }.onEnded { g in
            let m = planned(x, g.translation)
            let base = x.keyedState(at: Double(model.playhead))
            let to: StudioParams = ["x": .double(((base.x + m.dx) * 1000).rounded() / 1000), "y": .double(((base.y + m.dy) * 1000).rounded() / 1000)]
            // mit Keys für die Lage setzt Ziehen einen Key am Abspielkopf (Animation), sonst die Lage des ganzen Blocks
            let keyed = x.keyed(.x) || x.keyed(.y)
            Task {
                if keyed {
                    await model.run("text.key", ["id": .string(x.id), "at": .int(model.playhead)].merging(to) { $1 })
                } else {
                    await model.run("text.update", ["id": .string(x.id)].merging(to) { $1 })
                }
                move = nil
                model.showFrame()
            }
        })
        .position(x: CGFloat(st.x + dx) * size.width, y: CGFloat(st.y + dy) * size.height)
    }

    private func planned(_ x: StudioText, _ translation: CGSize) -> Move {
        var m = Move(id: x.id, dx: Double(translation.width / max(1, size.width)), dy: Double(translation.height / max(1, size.height)))
        guard !NSEvent.modifierFlags.contains(.shift) else { return m }
        let base = x.keyedState(at: Double(model.playhead))
        if abs(base.x + m.dx - 0.5) < 0.012 { m.dx = 0.5 - base.x; m.middleX = true }
        if abs(base.y + m.dy - 0.5) < 0.012 { m.dy = 0.5 - base.y; m.middleY = true }
        return m
    }
}
