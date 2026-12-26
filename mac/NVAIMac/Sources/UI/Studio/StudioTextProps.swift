import AppKit
import SwiftUI

// Eigenschaften eines Textblocks (seit 1.11.0, wie studio/TextProps.tsx und TextPresets.tsx unter Windows seit 1.9.0):
// Text tippen (die Vorschau folgt nach einer kurzen Pause), Vorlagen samt eigenen, Schrift, Größe, Farbe, Ausrichtung,
// Kontur, Schatten, Kasten, Zeit mit Ein-/Ausblendung und Keys für Lage, Größe, Deckkraft und Drehung am Abspielkopf.

enum StudioTextNames {
    static func animation(_ kind: String) -> String {
        switch kind {
        case "none": return t("Keine", "None")
        case "fade": return t("Blende", "Fade")
        case "slide_up": return t("Gleiten von unten", "Slide from below")
        case "slide_down": return t("Gleiten von oben", "Slide from above")
        case "slide_left": return t("Gleiten von rechts", "Slide from the right")
        case "slide_right": return t("Gleiten von links", "Slide from the left")
        case "zoom": return t("Zoom", "Zoom")
        case "pop": return t("Aufploppen", "Pop")
        case "type": return t("Schreibmaschine", "Typewriter")
        default: return kind
        }
    }

    static func preset(_ id: String) -> String {
        switch id {
        case "clean": return "Clean"
        case "title": return t("Titel", "Title")
        case "subtitle": return t("Untertitel", "Subtitle")
        case "lower_third": return t("Bauchbinde", "Lower third")
        case "credits": return t("Abspann", "Credits")
        case "typewriter": return t("Schreibmaschine", "Typewriter")
        default: return id
        }
    }

    /// Erste Zeile eines Blocks für Zeitleiste und Listen
    static func title(_ x: StudioText) -> String {
        let first = x.text.split(separator: "\n", omittingEmptySubsequences: false).first.map(String.init) ?? ""
        let clean = first.trimmingCharacters(in: .whitespaces)
        return clean.isEmpty ? t("(leer)", "(empty)") : clean
    }
}

/// Farbe eines Felds („#rrggbb“): schickt erst, wenn der Wähler eine Weile ruht (sonst ein Befehl je Mausbewegung)
struct HexColorField: View {
    let label: String
    let value: String
    let commit: (String) -> Void
    @State private var draft: String?
    @State private var wait: Task<Void, Never>?

    static func hex(_ color: Color) -> String? {
        guard let c = NSColor(color).usingColorSpace(.sRGB) else { return nil }
        func part(_ v: CGFloat) -> Int { min(255, max(0, Int((v * 255).rounded()))) }
        return String(format: "#%02x%02x%02x", part(c.redComponent), part(c.greenComponent), part(c.blueComponent))
    }

    var body: some View {
        ColorPicker(selection: Binding(
            get: { Color(cgColor: StudioTextPainter.color(draft ?? value)) },
            set: { new in
                guard let hex = Self.hex(new), hex != (draft ?? value) else { return }
                draft = hex
                wait?.cancel()
                wait = Task {
                    try? await Task.sleep(for: .milliseconds(350))
                    if !Task.isCancelled { send() }
                }
            }), supportsOpacity: false) {
                Text(label).font(.caption).foregroundStyle(.secondary).lineLimit(1)
            }
            .controlSize(.small)
            .onChange(of: value) { _, _ in draft = nil }
            // Noch nicht geschickt: Wer gleich nach der Farbwahl etwas anderes anklickt, verlöre sie sonst
            .onDisappear {
                wait?.cancel()
                send()
            }
    }

    private func send() {
        if let draft, draft != value { commit(draft) }
    }
}

/// Aufklappbarer Abschnitt mit Zusammenfassung; der Zustand wird gemerkt (wie Section.tsx)
struct PropSection<Content: View>: View {
    let title: String
    let summary: String
    /// Hier ist noch etwas zu tun: Die Zusammenfassung steht dann orange da
    let warn: Bool
    @AppStorage private var open: Bool
    private let content: Content

    init(id: String, title: String, summary: String, open: Bool = false, warn: Bool = false, @ViewBuilder content: () -> Content) {
        self.title = title
        self.summary = summary
        self.warn = warn
        self.content = content()
        _open = AppStorage(wrappedValue: open, "studio.section.\(id)")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Button { open.toggle() } label: {
                HStack(spacing: 6) {
                    Image(systemName: open ? "chevron.down" : "chevron.right").font(.system(size: 9, weight: .bold)).frame(width: 10)
                    Text(title).font(.callout.weight(.semibold)).lineLimit(1)
                    if !open { Text(summary).font(.caption).foregroundStyle(warn ? AnyShapeStyle(.orange) : AnyShapeStyle(.secondary)).lineLimit(1).truncationMode(.tail) }
                    Spacer(minLength: 0)
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityAddTraits(open ? .isSelected : [])
            if open { content }
        }
        .padding(.vertical, 5)
        .frame(maxWidth: .infinity, alignment: .leading)
        .overlay(alignment: .top) { Rectangle().fill(Color.secondary.opacity(0.18)).frame(height: 1) }
    }
}

/// Kleiner Umschalter mit Zeichen (fett, kursiv, Ausrichtung)
private struct GlyphToggle<Label: View>: View {
    let on: Bool
    let help: String
    let action: () -> Void
    @ViewBuilder let label: Label

    var body: some View {
        Button(action: action) {
            label.frame(width: 24, height: 20)
                .background(on ? Color.accentColor.opacity(0.3) : Color.secondary.opacity(0.1), in: RoundedRectangle(cornerRadius: 4))
                .overlay(RoundedRectangle(cornerRadius: 4).stroke(on ? Color.accentColor : Color.secondary.opacity(0.3)))
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .help(help)
        .accessibilityLabel(help)
        .accessibilityAddTraits(on ? .isSelected : [])
    }
}

/// Vorlagen eines Textblocks: „Clean“ und die mitgelieferten, dahinter die eigenen. Rechtsklick auf eine eigene:
/// anwenden, umbenennen, überschreiben, löschen; gelöschte holt „Rückgängig“ zurück. Eigene gelten in allen Projekten.
struct StudioTextPresetsView: View {
    let look: [String: JSONValue]
    let onApply: (String) -> Void

    private struct Note {
        var text: String
        var undo: StudioTextPreset?
        var bad = false
    }

    @State private var own: [StudioTextPreset] = []
    /// "" = neue Vorlage, sonst die Kennung der Vorlage, die gerade umbenannt wird
    @State private var naming: String?
    @State private var name = ""
    @State private var note: Note?
    @FocusState private var typing: Bool

    private func reload() {
        own = StudioTextStore.shared.rows().sorted { $0.name.localizedCaseInsensitiveCompare($1.name) == .orderedAscending }
    }

    private func act(_ work: () throws -> Note?) {
        do {
            let n = try work()
            note = n
            guard n != nil else { reload(); return }
            let text = n?.text
            DispatchQueue.main.asyncAfter(deadline: .now() + (n?.undo == nil ? 4 : 12)) { if note?.text == text { note = nil } }
        } catch {
            note = Note(text: error.localizedDescription, bad: true)
        }
        reload()
    }

    private func save() {
        let wanted = name.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let naming, !wanted.isEmpty else { return }
        act {
            if naming.isEmpty {
                let row = try StudioTextStore.shared.add(name: wanted, look: look)
                self.naming = nil
                return Note(text: t("Vorlage „\(row.name)“ gespeichert. Sie gilt in allen Projekten.",
                                    "Preset \"\(row.name)\" saved. It is there in every project."))
            }
            try StudioTextStore.shared.change(naming, name: wanted)
            self.naming = nil
            return nil
        }
    }

    private var nameField: some View {
        HStack(spacing: 4) {
            TextField(t("Name der Vorlage", "Name of the preset"), text: $name)
                .textFieldStyle(.roundedBorder).controlSize(.small).frame(width: 150)
                .focused($typing)
                .onSubmit(save)
                .onExitCommand { naming = nil }
                .onAppear { typing = true }
            Button(naming == "" ? t("Speichern", "Save") : t("Umbenennen", "Rename"), action: save)
                .controlSize(.small).disabled(name.trimmingCharacters(in: .whitespaces).isEmpty)
            Button { naming = nil } label: { Image(systemName: "xmark") }
                .controlSize(.small).help(t("Abbrechen", "Cancel"))
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            FlowWrap(spacing: 4) {
                ForEach(StudioTextPresets.names, id: \.self) { id in
                    Button(StudioTextNames.preset(id)) { onApply(id) }
                        .help(id == "clean"
                              ? t("Zurück auf Anfang: Aussehen, Lage und Keys wie bei einem neuen Text (Text und Zeit bleiben)",
                                  "Back to the start: look, position and keys as in a new text (text and timing stay)")
                              : t("Vorlage anwenden (Text und Zeit bleiben)", "Apply the preset (text and timing stay)"))
                }
                ForEach(own) { row in
                    if naming == row.id {
                        nameField
                    } else {
                        Button { onApply(row.id) } label: { Text(verbatim: row.name).foregroundStyle(Color.green) }
                            .help(t("Eigene Vorlage mit Lage und Keys anwenden (Text und Zeit bleiben). Rechtsklick: umbenennen, überschreiben, löschen",
                                    "Apply your own preset with position and keys (text and timing stay). Right-click: rename, overwrite, delete"))
                            .contextMenu {
                                Button(t("Anwenden", "Apply")) { onApply(row.id) }
                                Button(t("Umbenennen …", "Rename …")) {
                                    note = nil
                                    name = row.name
                                    naming = row.id
                                }
                                Button(t("Mit den jetzigen Einstellungen überschreiben", "Overwrite with the current settings")) {
                                    act {
                                        try StudioTextStore.shared.change(row.id, look: look)
                                        return Note(text: t("Vorlage „\(row.name)“ hat jetzt die Einstellungen dieses Textes.",
                                                            "Preset \"\(row.name)\" now has the settings of this text."))
                                    }
                                }
                                Divider()
                                Button(t("Löschen", "Delete"), role: .destructive) {
                                    act {
                                        let gone = try StudioTextStore.shared.remove(row.id)
                                        return Note(text: t("Vorlage „\(gone.name)“ gelöscht.", "Preset \"\(gone.name)\" deleted."), undo: gone)
                                    }
                                }
                            }
                    }
                }
                if naming == "" {
                    nameField
                } else {
                    Button("＋ " + t("Vorlage", "Preset")) {
                        note = nil
                        name = ""
                        naming = ""
                    }
                    .help(t("Alle Einstellungen dieses Textes samt Lage und Keys als eigene Vorlage speichern",
                            "Save all settings of this text with position and keys as your own preset"))
                }
            }
            .controlSize(.small)
            if let note {
                HStack(spacing: 6) {
                    Text(note.text).font(.caption).foregroundStyle(note.bad ? Color.orange : Color.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                    if let undo = note.undo {
                        Button(t("Rückgängig", "Undo")) {
                            act {
                                try StudioTextStore.shared.add(name: undo.name, look: undo.look, id: undo.id)
                                return nil
                            }
                        }
                        .buttonStyle(.link).font(.caption)
                    }
                }
            }
        }
        .onAppear(perform: reload)
        // auch Vorlagen, die ein Agent per REST anlegt oder ändert
        .onReceive(NotificationCenter.default.publisher(for: StudioTextStore.changed).receive(on: RunLoop.main)) { _ in reload() }
    }
}

struct StudioTextInspector: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject
    let x: StudioText

    @State private var text = ""
    @State private var sent: String?
    @State private var wait: Task<Void, Never>?
    @State private var token = UUID()
    @State private var fonts: [String] = []
    @FocusState private var typing: Bool

    private func update(_ fields: StudioParams) {
        Task { await model.run("text.update", ["id": .string(x.id)].merging(fields) { $1 }) }
    }

    private func part(_ name: String, _ fields: [String: JSONValue]) { update([name: .object(fields)]) }
    private func r3(_ v: Double) -> Double { (v * 1000).rounded() / 1000 }

    /// Der Abspielkopf steht im Block: Werte gelten dort, sonst am Anfang
    private var inside: Bool { model.playhead >= x.start && model.playhead < x.end }
    private var state: StudioText.State { x.keyedState(at: Double(inside ? model.playhead : x.start)) }
    private var keyAtHead: StudioText.Key? { x.keys.first { abs(x.start + $0.at - model.playhead) <= project.frameTicks / 2 } }

    /// Wert am Abspielkopf ändern: mit Keys für diesen Wert (oder ohne Grundwert: Größe, Drehung) ein Key, sonst der Block
    private func setValue(_ f: StudioText.Field, _ v: Double) {
        if x.keyed(f) || f == .scale || f == .rotation {
            guard inside else { return }
            key([f.rawValue: .double(r3(v))])
        } else {
            update([f.rawValue: .double(r3(v))])
        }
    }

    private func key(_ params: StudioParams) {
        Task { await model.run("text.key", ["id": .string(x.id), "at": .int(model.playhead)].merging(params) { $1 }) }
    }

    /// Getipptes schicken; die Antwort auf das eigene Schicken überschreibt den Entwurf nicht
    private func send(_ v: String) {
        wait?.cancel()
        model.registerEdit(token, nil)
        guard v != x.text, v != sent else { return }
        sent = v
        update(["text": .string(v)])
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                Text(t("Text", "Text")).font(.headline)
                Text(verbatim: "\(x.track) · \(formatSeconds(x.start))–\(formatSeconds(x.end)) s").font(.caption).foregroundStyle(.secondary)
            }
            .padding(.trailing, StudioInspector.tallRoom)
            textField
            StudioTextPresetsView(look: x.look) { update(["preset": .string($0)]) }
            fontRows
            looks
            timing
            position
            Button(t("Textblock löschen", "Delete text block"), role: .destructive) { Task { await model.deleteSelection() } }
        }
        .onAppear {
            text = x.text
            if fonts.isEmpty { fonts = StudioFonts.families().map(\.name) }
            if model.textFocus == x.id { focusText() }
        }
        .onChange(of: model.textFocus) { _, id in if id == x.id { focusText() } }
        .onChange(of: x.text) { _, now in
            if now != sent { text = now }
            sent = nil
        }
        .onDisappear { send(text) }
    }

    private func focusText() {
        model.textFocus = nil
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) {
            typing = true
            DispatchQueue.main.async { NSApp.sendAction(#selector(NSText.selectAll(_:)), to: nil, from: nil) }
        }
    }

    private var textField: some View {
        VStack(alignment: .leading, spacing: 1) {
            Text(t("Text (Eingabetaste: neue Zeile)", "Text (Return: new line)")).font(.caption).foregroundStyle(.secondary)
            ZStack(alignment: .topLeading) {
                TextEditor(text: $text).font(.callout).focused($typing)
                    .frame(height: 58).scrollContentBackground(.hidden)
                    .accessibilityLabel(t("Text", "Text"))
                if text.isEmpty {
                    Text(t("Text eingeben …", "Type the text …")).font(.callout).foregroundStyle(.tertiary)
                        .padding(.leading, 5).padding(.top, 1).allowsHitTesting(false)
                }
            }
            .padding(4)
            .background(Color(nsColor: .textBackgroundColor), in: RoundedRectangle(cornerRadius: 5))
            .overlay(RoundedRectangle(cornerRadius: 5).stroke(Color.secondary.opacity(0.3)))
            .onChange(of: text) { _, now in
                guard typing, now != x.text else { return }
                model.registerEdit(token) { send(now) }
                wait?.cancel()
                wait = Task {
                    try? await Task.sleep(for: .milliseconds(600))
                    if !Task.isCancelled { send(now) }
                }
            }
            .onChange(of: typing) { _, now in if !now { send(text) } }
        }
    }

    // MARK: Schrift

    private var fontRows: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .bottom, spacing: 4) {
                VStack(alignment: .leading, spacing: 1) {
                    Text(t("Schrift", "Font")).font(.caption).foregroundStyle(.secondary)
                    Picker("", selection: Binding(get: { x.font }, set: { update(["font": .string($0)]) })) {
                        // eine Schrift von einem anderen Rechner bleibt wählbar; gezeichnet wird mit ihrem Gegenstück
                        if !fonts.contains(x.font) { Text(verbatim: "\(x.font) → \(StudioFonts.resolve(x.font))").tag(x.font) }
                        ForEach(fonts, id: \.self) { Text(verbatim: $0).tag($0) }
                    }
                    .labelsHidden()
                }
                GlyphToggle(on: x.bold, help: t("Fett", "Bold"), action: { update(["bold": .bool(!x.bold)]) }) { Text(verbatim: "B").bold() }
                GlyphToggle(on: x.italic, help: t("Kursiv", "Italic"), action: { update(["italic": .bool(!x.italic)]) }) { Text(verbatim: "I").italic() }
                GlyphToggle(on: x.uppercase, help: t("Großbuchstaben", "Upper case"), action: { update(["uppercase": .bool(!x.uppercase)]) }) {
                    Text(verbatim: "AA").font(.caption)
                }
            }
            pair {
                NumSlider(label: t("Größe", "Size"), value: x.size, range: 0.01...0.3, step: 0.005, reset: 0.08, factor: 100, unit: "%") {
                    update(["size": .double(r3($0))])
                }
            } _: {
                HexColorField(label: t("Farbe", "Colour"), value: x.color) { update(["color": .string($0)]) }
            }
            HStack(spacing: 4) {
                Text(t("Ausrichtung", "Alignment")).font(.caption).foregroundStyle(.secondary)
                align("left", "text.alignleft", t("Linksbündig", "Align left"))
                align("center", "text.aligncenter", t("Zentriert", "Centre"))
                align("right", "text.alignright", t("Rechtsbündig", "Align right"))
            }
            pair {
                NumSlider(label: t("Zeilenabstand", "Line height"), value: x.lineHeight, range: 0.6...2.5, step: 0.05, reset: 1.15) {
                    update(["line_height": .double(r3($0))])
                }
            } _: {
                NumSlider(label: t("Laufweite", "Tracking"), value: x.letterSpacing, range: -0.1...0.6, step: 0.01, reset: 0, factor: 100, unit: "%") {
                    update(["letter_spacing": .double(r3($0))])
                }
            }
        }
    }

    private func align(_ which: String, _ symbol: String, _ help: String) -> some View {
        GlyphToggle(on: x.align == which, help: help, action: { update(["align": .string(which)]) }) {
            Image(systemName: symbol).font(.system(size: 11))
        }
    }

    /// Zwei Felder nebeneinander
    private func pair<A: View, B: View>(@ViewBuilder _ a: () -> A, @ViewBuilder _ b: () -> B) -> some View {
        HStack(alignment: .top, spacing: 12) {
            a().frame(maxWidth: .infinity, alignment: .leading)
            b().frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    // MARK: Kontur, Schatten, Kasten

    private var lookSummary: String {
        var parts: [String] = []
        if x.stroke.width > 0 { parts.append(t("Kontur", "outline")) }
        if x.shadow.on { parts.append(t("Schatten", "shadow")) }
        if x.box.on { parts.append(t("Kasten", "box")) }
        return parts.isEmpty ? t("nichts", "none") : parts.joined(separator: ", ")
    }

    private var looks: some View {
        PropSection(id: "text.look", title: t("Kontur, Schatten, Kasten", "Outline, shadow, box"), summary: lookSummary) {
            pair {
                percent(t("Kontur", "Outline"), x.stroke.width, 0...0.3, 0.005, 0) { part("stroke", ["width": .double($0)]) }
            } _: {
                HexColorField(label: t("Konturfarbe", "Outline colour"), value: x.stroke.color) { part("stroke", ["color": .string($0)]) }
            }
            Toggle(t("Schatten", "Shadow"), isOn: Binding(get: { x.shadow.on }, set: { part("shadow", ["on": .bool($0)]) }))
            if x.shadow.on {
                pair {
                    HexColorField(label: t("Schattenfarbe", "Shadow colour"), value: x.shadow.color) { part("shadow", ["color": .string($0)]) }
                } _: {
                    percent(t("Deckkraft", "Opacity"), x.shadow.opacity, 0...1, 0.05, 0.6) { part("shadow", ["opacity": .double($0)]) }
                }
                pair {
                    percent(t("Weichheit", "Blur"), x.shadow.blur, 0...0.5, 0.01, 0.08) { part("shadow", ["blur": .double($0)]) }
                } _: {
                    percent(t("Versatz unten", "Offset down"), x.shadow.dy, -0.3...0.3, 0.01, 0.05) { part("shadow", ["dy": .double($0)]) }
                }
            }
            Toggle(t("Kasten hinter dem Text", "Box behind the text"), isOn: Binding(get: { x.box.on }, set: { part("box", ["on": .bool($0)]) }))
            if x.box.on {
                pair {
                    HexColorField(label: t("Kastenfarbe", "Box colour"), value: x.box.color) { part("box", ["color": .string($0)]) }
                } _: {
                    percent(t("Deckkraft", "Opacity"), x.box.opacity, 0...1, 0.05, 0.55) { part("box", ["opacity": .double($0)]) }
                }
                pair {
                    percent(t("Rand", "Padding"), x.box.pad, 0...1.5, 0.05, 0.35) { part("box", ["pad": .double($0)]) }
                } _: {
                    percent(t("Ecken", "Corners"), x.box.radius, 0...1, 0.05, 0.2) { part("box", ["radius": .double($0)]) }
                }
            }
            Text(t("Maße in Prozent der Schriftgröße.", "Sizes in percent of the font size.")).font(.caption).foregroundStyle(.secondary)
        }
    }

    private func percent(_ label: String, _ value: Double, _ range: ClosedRange<Double>, _ step: Double, _ reset: Double,
                         disabled: Bool = false, _ commit: @escaping (Double) -> Void) -> some View {
        NumSlider(label: label, value: value, range: range, step: step, reset: reset, factor: 100, unit: "%", disabled: disabled) { commit(r3($0)) }
    }

    // MARK: Zeit

    private var timing: some View {
        PropSection(id: "text.time", title: t("Zeit und Ein-/Ausblenden", "Timing, in and out"),
                    summary: "\(formatSeconds(x.duration)) s · \(StudioTextNames.animation(x.animIn.kind)) / \(StudioTextNames.animation(x.animOut.kind))") {
            pair {
                CommitField(label: t("Beginn (s)", "Start (s)"), value: formatSeconds(x.start)) { v in
                    if let s = parseSeconds(v), s >= 0 { update(["start": .int(model.roundFrame(Studio.ticks(s)))]) }
                }
            } _: {
                CommitField(label: t("Dauer (s)", "Duration (s)"), value: formatSeconds(x.duration)) { v in
                    if let s = parseSeconds(v), s > 0 { update(["duration": .int(max(project.frameTicks, model.roundFrame(Studio.ticks(s))))]) }
                }
            }
            animation("anim_in", t("Einblenden", "In"), x.animIn, StudioText.anims)
            animation("anim_out", t("Ausblenden", "Out"), x.animOut, StudioText.anims.filter { $0 != "type" })
        }
    }

    private func animation(_ field: String, _ label: String, _ an: StudioText.Anim, _ kinds: [String]) -> some View {
        pair {
            VStack(alignment: .leading, spacing: 1) {
                Text(label).font(.caption).foregroundStyle(.secondary)
                Picker("", selection: Binding(get: { an.kind }, set: { kind in
                    part(field, ["kind": .string(kind), "seconds": .double(an.seconds > 0 ? an.seconds : 0.4)])
                })) {
                    ForEach(kinds, id: \.self) { Text(StudioTextNames.animation($0)).tag($0) }
                }
                .labelsHidden()
            }
        } _: {
            NumSlider(label: t("Dauer", "Length"), value: an.seconds, range: 0...3, step: 0.05, reset: 0.4, unit: "s", disabled: an.kind == "none") {
                part(field, ["kind": .string(an.kind), "seconds": .double(r3($0))])
            }
        }
    }

    // MARK: Lage und Keys

    private var position: some View {
        let st = state
        let count = x.keys.count
        return PropSection(id: "text.keys", title: t("Lage und Animation (Keys)", "Position and animation (keys)"),
                           summary: count > 1 ? t("\(count) Keys", "\(count) keys") : count == 1 ? t("1 Key", "1 key") : t("ohne Keys", "no keys")) {
            if !inside {
                HStack(spacing: 6) {
                    Text(t("Der Abspielkopf steht außerhalb des Blocks.", "The playhead is outside the block.")).font(.caption).foregroundStyle(.secondary)
                    Button(t("Hineinspringen", "Jump in")) { model.showText(x) }.buttonStyle(.link).font(.caption)
                }
            }
            pair {
                percent(t("Waagerecht", "Horizontal"), st.x, -0.2...1.2, 0.005, 0.5, disabled: x.keyed(.x) && !inside) { setValue(.x, $0) }
            } _: {
                percent(t("Senkrecht", "Vertical"), st.y, -0.2...1.2, 0.005, 0.5, disabled: x.keyed(.y) && !inside) { setValue(.y, $0) }
            }
            pair {
                percent(t("Skalierung", "Scale"), st.scale, 0.1...4, 0.05, 1, disabled: !inside) { setValue(.scale, $0) }
            } _: {
                percent(t("Deckkraft", "Opacity"), st.opacity, 0...1, 0.05, 1, disabled: x.keyed(.opacity) && !inside) { setValue(.opacity, $0) }
            }
            NumSlider(label: t("Drehung", "Rotation"), value: st.rotation, range: -180...180, step: 1, reset: 0, unit: "°", disabled: !inside) {
                setValue(.rotation, $0)
            }
            Text(t("Ohne Keys gilt die Lage für den ganzen Block. Mit Keys setzt jede Änderung (auch Ziehen im Monitor) einen Key am Abspielkopf; dazwischen gleitet der Wert gleichmäßig. Skalierung und Drehung sind immer Keys.",
                   "Without keys the position holds for the whole block. With keys every change (dragging in the monitor too) sets a key at the playhead; in between the value glides evenly. Scale and rotation are always keys."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            FlowWrap(spacing: 4) {
                Button("◆ " + (keyAtHead == nil ? t("Key am Abspielkopf", "Key at the playhead") : t("Key aktualisieren", "Update key"))) {
                    key(Self.allValues(st))
                }
                .disabled(!inside)
                .help(t("Alle Werte am Abspielkopf als Key festhalten", "Record all values at the playhead as a key"))
                if keyAtHead != nil { Button(t("Key löschen", "Delete key")) { key(["delete": .bool(true)]) } }
                if count > 0 {
                    Button(t("Alle Keys löschen", "Delete all keys")) {
                        Task { await model.run("text.key", ["id": .string(x.id), "clear": .bool(true)]) }
                    }
                }
            }
            .controlSize(.small)
            ForEach(x.keys, id: \.at) { k in
                HStack(spacing: 6) {
                    Button("◆ \(formatSeconds(x.start + k.at)) s") { model.seek(x.start + k.at) }
                        .buttonStyle(.link).font(.caption.monospacedDigit())
                    Text(verbatim: Self.values(k)).font(.caption).foregroundStyle(.secondary).lineLimit(1)
                }
                .fontWeight(k == keyAtHead ? .semibold : .regular)
            }
        }
    }

    /// Alle fünf Werte zu einem Key (Menü und Knopf)
    static func allValues(_ st: StudioText.State) -> StudioParams {
        var out: StudioParams = [:]
        for f in StudioText.Field.allCases { out[f.rawValue] = .double((st[f] * 1000).rounded() / 1000) }
        return out
    }

    private static func values(_ k: StudioText.Key) -> String {
        func pct(_ v: Double) -> String { "\(Int((v * 100).rounded())) %" }
        var parts: [String] = []
        if let v = k.values[.x] { parts.append("x " + pct(v)) }
        if let v = k.values[.y] { parts.append("y " + pct(v)) }
        if let v = k.values[.scale] { parts.append(pct(v)) }
        if let v = k.values[.opacity] { parts.append(t("Deckkraft", "opacity") + " " + pct(v)) }
        if let v = k.values[.rotation] { parts.append("\(Int(v.rounded()))°") }
        return parts.joined(separator: " · ")
    }
}

/// Mehrere Textblöcke gewählt: gemeinsame Vorlage, Löschen
struct StudioTextsInspector: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject

    var body: some View {
        let chosen = project.texts.filter { model.selected.contains($0.id) }
        VStack(alignment: .leading, spacing: 8) {
            Text(t("\(chosen.count) Textblöcke", "\(chosen.count) text blocks")).font(.headline)
            Text(t("Eine Vorlage gilt für alle gewählten (Text und Zeit bleiben).", "A preset applies to all selected ones (text and timing stay)."))
                .font(.caption).foregroundStyle(.secondary)
            if let first = chosen.first {
                StudioTextPresetsView(look: first.look) { preset in
                    Task { await model.batch(chosen.map { ("text.update", ["id": .string($0.id), "preset": .string(preset)]) }) }
                }
            }
            Button(t("Löschen", "Delete"), role: .destructive) { Task { await model.deleteSelection() } }
        }
    }
}
