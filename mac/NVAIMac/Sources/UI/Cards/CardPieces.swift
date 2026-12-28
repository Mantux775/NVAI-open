import AppKit
import SwiftUI

/// Bild einer Karte; ohne Bild das Zeichen ihrer Art. Gesichter stehen oben: Der Ausschnitt beginnt dort.
struct CardPicture: View {
    let assetID: String?
    var kind = "person"
    var width: CGFloat = 40
    var height: CGFloat = 40
    var corner: CGFloat = 6

    var body: some View {
        Group {
            if let assetID {
                StudioThumb(assetID: assetID, symbol: CardNames.symbol(kind))
            } else {
                ZStack {
                    Color.secondary.opacity(0.12)
                    Image(systemName: CardNames.symbol(kind)).foregroundStyle(.secondary)
                }
            }
        }
        .frame(width: width, height: height, alignment: kind == "person" ? .top : .center)
        .clipShape(RoundedRectangle(cornerRadius: corner))
        .overlay(RoundedRectangle(cornerRadius: corner).strokeBorder(Color.secondary.opacity(0.25)))
    }
}

/// Kachel einer Karte zum Anklicken: Bild, Name, darunter was sie mitbringt; gewählt mit grünem Rand und Häkchen, nie gefüllt
struct CardTile: View {
    let name: String
    let kind: String
    let assetID: String?
    var note = ""
    var on = false
    var disabled = false
    var help = ""
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            VStack(alignment: .leading, spacing: 2) {
                CardPicture(assetID: assetID, kind: kind, width: 82, height: 82)
                Text(verbatim: name).font(.caption).lineLimit(1)
                Text(verbatim: note.isEmpty ? CardNames.one(kind) : note).font(.caption2).foregroundStyle(.secondary).lineLimit(1)
            }
            .frame(width: 82, alignment: .leading)
            .padding(4)
            .overlay(RoundedRectangle(cornerRadius: 9).strokeBorder(on ? Color.green.opacity(0.9) : .clear, lineWidth: 1.5))
            .overlay(alignment: .topTrailing) {
                if on { Image(systemName: "checkmark.circle.fill").foregroundStyle(.white, .green).padding(7) }
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(disabled)
        .opacity(disabled ? 0.5 : 1)
        .help(help)
        .accessibilityLabel(name)
        .accessibilityAddTraits(on ? .isSelected : [])
    }
}

// MARK: - Angaben

/// Feste Angaben einer Karte: Geschlecht und Alter, Typ, Farbe, Zustand … je nach Art
struct FactsForm: View {
    let kind: String
    let facts: [String: JSONValue]
    /// Karte mit LoRA: Die kennt die Figur schon, kein Hinweis auf fehlende Angaben
    var lora = false
    /// Angabe und neuer Wert; null entfernt sie
    let onChange: (String, JSONValue) -> Void

    private var human: Bool { kind == "person" && !["animal", "creature"].contains(facts["being"]?.stringValue ?? "") }

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 140), spacing: 8, alignment: .topLeading)], alignment: .leading, spacing: 6) {
                ForEach(CardNames.shown(kind, facts)) { f in
                    if f.choices.isEmpty {
                        FactText(field: f, value: facts[f.key]) { onChange(f.key, $0) }
                    } else {
                        FactChoice(field: f, value: facts[f.key]) { onChange(f.key, $0) }
                    }
                }
            }
            if human, !lora, facts["gender"] == nil || facts["age"] == nil {
                Text(t("Geschlecht und Alter stehen in jedem Prompt. Fehlen sie, rät das Modell: In Trickstilen wird aus einem Vater leicht ein Junge.",
                       "Gender and age go into every prompt. Without them the model guesses: in animated styles a father easily becomes a boy."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
        }
    }
}

private struct FactChoice: View {
    let field: CardNames.Field
    let value: JSONValue?
    let onChange: (JSONValue) -> Void

    /// Das Wesen ist immer etwas: ohne Wahl ein Mensch
    private var empty: String { field.key == "being" ? field.choices[0].value : "" }

    var body: some View {
        VStack(alignment: .leading, spacing: 1) {
            Text(field.label).font(.caption).foregroundStyle(.secondary)
            Picker(field.label, selection: Binding(get: { value?.stringValue ?? empty }, set: { onChange($0 == empty ? .null : .string($0)) })) {
                if empty.isEmpty { Text(t("offen", "open")).tag("") }
                ForEach(field.choices, id: \.value) { Text($0.label).tag($0.value) }
            }
            .labelsHidden()
        }
    }
}

/// Text oder Zahl, mit Vorschlägen zum Auswählen; übernimmt bei Enter oder beim Verlassen
private struct FactText: View {
    let field: CardNames.Field
    let value: JSONValue?
    let onChange: (JSONValue) -> Void
    @State private var text = ""
    @State private var token = UUID()
    @FocusState private var focused: Bool

    private var saved: String { value.map { $0.stringValue ?? $0.intValue.map(String.init) ?? "" } ?? "" }

    var body: some View {
        VStack(alignment: .leading, spacing: 1) {
            Text(field.label).font(.caption).foregroundStyle(.secondary)
            HStack(spacing: 2) {
                TextField("", text: $text, prompt: Text(field.placeholder))
                    .textFieldStyle(.roundedBorder).focused($focused)
                    .onSubmit { save(text) }
                    .onChange(of: focused) { _, now in if !now { save(text) } }
                    .help(field.range.map { t("\($0.lowerBound) bis \($0.upperBound)", "\($0.lowerBound) to \($0.upperBound)") }
                          ?? t("Auswählen oder selbst schreiben, am besten englisch", "Pick one or type your own"))
                    .accessibilityLabel(field.label)
                if !field.suggest.isEmpty {
                    Menu {
                        ForEach(field.suggest, id: \.value) { s in
                            Button(s.label == s.value ? s.label : "\(s.label) (\(s.value))") { text = s.value; save(s.value) }
                        }
                        if !saved.isEmpty {
                            Divider()
                            Button(t("offen lassen", "leave open")) { text = ""; save("") }
                        }
                    } label: { Image(systemName: "chevron.down") }
                        .menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize()
                        .help(t("Vorschläge", "Suggestions"))
                        .accessibilityLabel(t("Vorschläge: \(field.label)", "Suggestions: \(field.label)"))
                }
            }
        }
        .onAppear { text = saved }
        .onChange(of: saved) { _, v in if !focused { text = v } }
        .pendingEdit(token: token, text: text, value: saved) { save($0) }
    }

    private func save(_ given: String) {
        StudioModel.shared.registerEdit(token, nil)
        let x = given.trimmingCharacters(in: .whitespacesAndNewlines)
        guard x != saved else { text = saved; return }
        if x.isEmpty { onChange(.null); return }
        guard let range = field.range else { onChange(.string(x)); return }
        guard let n = Double(x.replacingOccurrences(of: ",", with: ".")), range.contains(Int(n.rounded(.down))) else {
            NSSound.beep()
            text = saved
            return
        }
        text = String(Int(n.rounded(.down)))
        onChange(.int(Int(n.rounded(.down))))
    }
}

// MARK: - Stile

/// Vorschaubilder der Stile (Resources/styles): überall dieselbe erfundene Person, damit man die Stile vergleicht
@MainActor
enum StylePreview {
    private static var cache: [String: NSImage] = [:]

    static func image(_ id: String) -> NSImage? {
        if let x = cache[id] { return x }
        guard !id.isEmpty, let url = Bundle.main.url(forResource: id, withExtension: "jpg", subdirectory: "styles"), let x = NSImage(contentsOf: url) else { return nil }
        cache[id] = x
        return x
    }
}

/// Erste Kachel: kein eigener Stil („Wie das Projekt“, „Kein Stil“); `preview` zeigt, was dann gilt
struct NoStyle {
    var label: String
    var hint = ""
    var preview = ""
}

struct StyleThumb: View {
    let id: String
    var width: CGFloat = 76
    var height: CGFloat = 91

    var body: some View {
        Group {
            if let x = StylePreview.image(id) {
                Image(nsImage: x).resizable().scaledToFill()
            } else {
                ZStack {
                    Color.secondary.opacity(0.12)
                    Text(verbatim: "–").foregroundStyle(.secondary)
                }
            }
        }
        .frame(width: width, height: height, alignment: .top)
        .clipShape(RoundedRectangle(cornerRadius: 6))
    }
}

/// Stile als Kacheln: ein Klick statt Prompt-Arbeit
struct StyleTiles: View {
    let value: String
    var first: NoStyle?
    /// zweite Kachel „Ohne Stil“ (id „none“), wenn `first` einen Stil mitbringt
    var none: NoStyle?
    let onChange: (String) -> Void

    var body: some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: 84, maximum: 100), spacing: 6, alignment: .top)], alignment: .leading, spacing: 6) {
            if let first { tile("", first.label, first.preview, first.hint) }
            if let none { tile("none", none.label, none.preview, none.hint) }
            ForEach(StudioStyles.all) { tile($0.id, $0.label, $0.id, "") }
        }
    }

    private func tile(_ id: String, _ label: String, _ preview: String, _ hint: String) -> some View {
        Button { onChange(id) } label: {
            VStack(spacing: 3) {
                StyleThumb(id: preview)
                Text(verbatim: label).font(.caption2).multilineTextAlignment(.center).lineLimit(2, reservesSpace: true)
            }
            .frame(width: 80)
            .padding(3)
            .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(value == id ? Color.green.opacity(0.9) : .clear, lineWidth: 1.5))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .help(hint.isEmpty ? label : hint)
        .accessibilityLabel(label)
        .accessibilityAddTraits(value == id ? .isSelected : [])
    }
}

/// Eine Zeile mit dem gewählten Stil, aufgeklappt die Kacheln und darunter die eigenen Worte
struct StyleField<Extra: View>: View {
    let value: String
    var text = ""
    let first: NoStyle
    let onChange: (String) -> Void
    @State private var open: Bool
    private let extra: Extra

    init(value: String, text: String = "", first: NoStyle, open: Bool = false, onChange: @escaping (String) -> Void, @ViewBuilder extra: () -> Extra) {
        self.value = value
        self.text = text
        self.first = first
        self.onChange = onChange
        _open = State(initialValue: open)
        self.extra = extra()
    }

    var body: some View {
        let s = StudioStyles.find(value)
        DisclosureGroup(isExpanded: $open) {
            VStack(alignment: .leading, spacing: 8) {
                StyleTiles(value: value, first: first, onChange: onChange)
                extra
            }
            .padding(.top, 6)
        } label: {
            HStack(spacing: 8) {
                StyleThumb(id: s?.id ?? (text.isEmpty ? first.preview : ""), width: 30, height: 36)
                VStack(alignment: .leading, spacing: 0) {
                    Text(t("Stil", "Style")).font(.caption).foregroundStyle(.secondary)
                    Text(verbatim: (s?.label ?? (text.isEmpty ? first.label : t("Eigener Stil", "Own style")))
                         + (s != nil && !text.isEmpty ? " · " + t("+ eigene Worte", "+ your own words") : "")).lineLimit(1)
                }
            }
        }
        .help(text)
    }
}

/// Eigene Worte zum Stil, auf Wunsch aus einem Bild gelesen und danach frei änderbar. Das Bild selbst geht nicht mit: Das
/// Modell malte dann die Person daraus statt in ihrem Stil.
struct StyleWords: View {
    let value: String
    /// gewählter Stil der Liste; ein gelesener Stil tritt an seine Stelle
    let tile: String
    /// andere Karten des Projekts, für „Wie eine andere Karte“
    let others: [StudioCharacter]
    /// neue Worte und neuer Stil der Liste (nil: nur die Worte ändern sich)
    let onChange: (String, String?) -> Void
    let onError: (String) -> Void
    @State private var reading = false
    @State private var before: (text: String, tile: String)?

    private var sources: [StudioCharacter] { others.filter { !$0.styleID.isEmpty || !$0.styleText.isEmpty || $0.chosen("main") != nil } }

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            CommitEditor(label: tile.isEmpty ? t("Oder ein eigener Stil in Worten (englisch)", "Or a style of your own in words")
                             : t("In eigenen Worten dazu (englisch, freiwillig)", "In your own words on top (optional)"),
                         value: value,
                         placeholder: tile.isEmpty ? t("z. B. „A pencil sketch on yellow paper.“", "e.g. “A pencil sketch on yellow paper.”")
                             : t("z. B. „Pastel colors, soft morning light“", "e.g. “Pastel colors, soft morning light”"),
                         lines: value.count > 160 ? 5 : 2) { onChange($0, nil) }
            FlowWrap(spacing: 6) {
                Button(reading ? t("Liest das Bild …", "Reading the picture …") : t("Stil aus einem Bild …", "Style from a picture …")) {
                    guard let url = Panels.chooseImage(t("Stil aus einem Bild", "Style from a picture")) else { return }
                    read {
                        guard let id = await CastDesk.shared.upload(url) else { throw CancellationError() }
                        return id
                    }
                }
                .disabled(reading || !CardReader.ready)
                .help(CardReader.ready ? t("Die KI beschreibt den Zeichenstil des Bilds in Worten (rund 10 s). Der Text lässt sich danach ändern.",
                                           "The AI puts the art style of the picture into words (about 10 s). You can edit the text afterwards.") : CardReader.why)
                if !sources.isEmpty {
                    Menu(t("Wie eine andere Karte …", "Like another card …")) {
                        ForEach(sources, id: \.id) { c in
                            Button(CardNames.name(c)) {
                                if !c.styleID.isEmpty || !c.styleText.isEmpty { take(c.styleText, c.styleID) }
                                else if let img = c.chosen("main") { read { img.assetID } }
                            }
                            .disabled(c.styleID.isEmpty && c.styleText.isEmpty && !CardReader.ready)
                        }
                    }
                    .fixedSize().disabled(reading)
                }
                if let before, !reading {
                    Button(t("Zurück zum vorigen Stil", "Back to the previous style")) {
                        onChange(before.text, before.tile)
                        self.before = nil
                    }
                }
            }
            .controlSize(.small)
        }
    }

    private func take(_ text: String, _ id: String) {
        before = (value, tile)
        onChange(text, id)
    }

    private func read(_ asset: @escaping () async throws -> String) {
        reading = true
        Task {
            defer { reading = false }
            do {
                let r = try await CardReader.read("style", prompt: "style", asset: try await asset())
                take(r.text, "")
            } catch is CancellationError {
            } catch { onError(RemoteText.message(error)) }
        }
    }
}

/// Bilder in Worte fassen (Ziele „describe“ und „style“): Das kann der Text-Encoder von FLUX 3 auf der Remote-GPU. Auf diesem
/// Mac liest kein Modell Bilder.
@MainActor
enum CardReader {
    struct Read { var text: String; var facts: [String: JSONValue] }

    private static var server: String? {
        guard let s = RemoteCenter.shared.active?.server, s.usable else { return nil }
        return RemoteModels.shared.ready(s.id).contains { $0.family == "flux3" } ? s.id : nil
    }
    static var ready: Bool { server != nil }
    static var why: String {
        t("Liest ein Bild mit FLUX 3 Image Klein auf der Remote-GPU; auf diesem Mac geht das nicht. Unten rechts unter „Wo rechnen?“ den Server wählen.",
          "Reads a picture with FLUX 3 Image Klein on the remote GPU; this Mac cannot do it. Choose the server at the bottom right under “Where to compute?”.")
    }

    static func read(_ target: String, prompt: String, asset: String) async throws -> Read {
        guard let server else { throw StudioError(why) }
        let host = await RemoteHosts.shared.host(server)
        try await host.ensure()
        RemoteWatch.touch(server)
        try await RemoteJobs.lay(host, [asset])
        let body: [String: JSONValue] = ["prompt": .string(prompt), "target": .string(target), "reference_asset_ids": .array([.string(asset)]), "width": .int(1024), "height": .int(1024)]
        let r = try await host.call("POST", "/api/prompt/expand", .object(body), timeout: 960)
        RemoteWatch.touch(server)
        await RemoteJobs.tidyIdle(server)
        let text = (r["expanded"]?.stringValue ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { throw StudioError(t("Die Beschreibung kam leer zurück.", "The description came back empty.")) }
        return Read(text: text, facts: r["facts"]?.objectValue ?? [:])
    }
}
