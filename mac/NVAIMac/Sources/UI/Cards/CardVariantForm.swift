import SwiftUI

/// Neue Karte aus einer Karte: dieselbe Figur in anderer Kleidung (auf Wunsch im Look einer dritten Karte) oder eine neue, die
/// dazu passt. Die neue Karte steht danach für sich, ihre Vorschläge fürs Hauptbild rechnen gleich los.
struct CardVariantForm: View {
    let project: StudioProject
    let card: StudioCharacter
    let onClose: () -> Void
    /// Die neue Karte ist da; ihr Hauptbild rechnet (oder der Grund, warum nicht, steht als Meldung im Studio)
    let onMade: (String) -> Void
    @EnvironmentObject private var state: AppState
    @ObservedObject private var studio = StudioModel.shared
    @ObservedObject private var center = RemoteCenter.shared
    @State private var mode = "same"
    @State private var change = ""
    @State private var look: CardSource.LibraryCard?
    @State private var choosing = false
    @State private var name: String?
    @State private var facts: [String: [String: JSONValue]]
    @State private var busy = false

    init(project: StudioProject, card: StudioCharacter, onClose: @escaping () -> Void, onMade: @escaping (String) -> Void) {
        self.project = project
        self.card = card
        self.onClose = onClose
        self.onMade = onMade
        // Eine passende neue Person ist jemand anderes: Von den Angaben gilt nur, was für ein Wesen sie ist
        let match = card.kind == "person" ? card.facts.filter { $0.key == "being" } : card.facts
        _facts = State(initialValue: ["same": card.facts, "match": match])
    }

    private var kind: String { card.kind }
    private var people: Bool { CardVariant.people.contains(kind) }
    private var picture: String? { CardVariant.picture(card) }
    private var values: [String: JSONValue] { facts[mode] ?? [:] }
    private var asksFacts: Bool { mode == "match" || !people }
    private var typed: String { change.trimmingCharacters(in: .whitespacesAndNewlines) }
    private var changed: [String: JSONValue] {
        var out: [String: JSONValue] = [:]
        for k in Set(card.facts.keys).union(values.keys) where values[k] != card.facts[k] { out[k] = values[k] ?? .null }
        return out
    }
    /// Bei Kleidung reicht „andere“: Dann schlägt das Modell etwas vor. Ein Fahrzeug braucht eine Angabe, was sich ändert.
    private var open: Bool { mode == "same" && !people && look == nil && typed.isEmpty && changed.isEmpty }
    /// Ohne Bild rechnet die LoRA, sonst ein Modell mit Referenzbildern
    private var noModel: Bool { picture != nil && !CardModels.all.contains { $0.references > 0 } }

    private var preset: String {
        let stem = card.name.replacingOccurrences(of: #"\s*\([^()]*\)\s*$"#, with: "", options: .regularExpression).trimmingCharacters(in: .whitespaces)
        guard mode == "same" else { return "\(CardNames.one(kind)) \(project.characters.filter { $0.kind == kind }.count + 1)" }
        let taken = Set(project.characters.map(\.name)), base = stem.isEmpty ? CardNames.one(kind) : stem
        return "\(base) (\((2...).first { !taken.contains("\(base) (\($0))") } ?? 2))"
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 8) {
                CardPicture(assetID: picture, kind: kind, width: 42, height: 50).revealed()
                Text(t("Variante von „\(card.name)“", "Variant of “\(card.name)”")).font(.headline)
                Spacer(minLength: 0)
                Button(action: onClose) { Image(systemName: "xmark") }
                    .buttonStyle(.borderless).help(t("Schließen, ohne eine Karte anzulegen", "Close without creating a card"))
                    .accessibilityLabel(t("Schließen", "Close"))
            }
            HStack(alignment: .top, spacing: 8) {
                modeButton("same")
                modeButton("match")
            }
            .fixedSize(horizontal: false, vertical: true)
            changeField
            if asksFacts {
                FactsForm(kind: kind, facts: values, lora: mode == "same") { k, v in facts[mode, default: [:]][k] = v.isNull ? nil : v }.id(mode)
            }
            if mode == "same" { looks }
            VStack(alignment: .leading, spacing: 1) {
                Text(t("Name der neuen Karte", "Name of the new card")).font(.caption).foregroundStyle(.secondary)
                TextField("", text: Binding(get: { name ?? preset }, set: { name = String($0.prefix(80)) })).textFieldStyle(.roundedBorder).frame(maxWidth: 320)
                    .accessibilityLabel(t("Name der neuen Karte", "Name of the new card"))
            }
            if noModel {
                HStack(alignment: .firstTextBaseline) {
                    Text(CardModels.missing).font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
                    Button(t("Modelle", "Models")) { state.selectedTab = "models" }.controlSize(.small)
                }
            }
            Text(mode == "same" && people ? t("Stimme und LoRAs kommen mit. Die Karte „\(card.name)“ bleibt unverändert.", "Voice and LoRAs come along. The card “\(card.name)” stays unchanged.")
                 : t("Die Karte „\(card.name)“ bleibt unverändert.", "The card “\(card.name)” stays unchanged."))
                .font(.caption).foregroundStyle(.secondary)
            HStack(spacing: 8) {
                Button(busy ? t("Legt an …", "Creating …") : t("Variante erzeugen", "Create variant")) { Task { await create() } }
                    .buttonStyle(.borderedProminent).disabled(busy || noModel || open)
                    .help(open ? t("Erst eine Angabe ändern, etwas beschreiben oder einen Look wählen", "First change a detail, describe something or choose a look") : "")
                Button(t("Abbrechen", "Cancel"), action: onClose)
                if open { Text(t("Was soll anders sein?", "What should be different?")).font(.caption).foregroundStyle(.secondary) }
            }
        }
        .padding(10)
        .overlay(RoundedRectangle(cornerRadius: 10).strokeBorder(Color.secondary.opacity(0.3)))
        .accessibilityElement(children: .contain)
        .accessibilityLabel(t("Variante von „\(card.name)“", "Variant of “\(card.name)”"))
    }

    private func modeButton(_ m: String) -> some View {
        let off = m == "match" && picture == nil, w = Self.words(kind, m), on = mode == m
        return Button { mode = m } label: {
            VStack(alignment: .leading, spacing: 2) {
                Text(w.title).font(.callout.weight(.semibold))
                Text(off ? t("Dafür braucht die Karte erst ein Hauptbild.", "The card needs a main image first.") : w.text).font(.caption).foregroundStyle(.secondary)
            }
            .multilineTextAlignment(.leading)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            .padding(8)
            .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(on ? Color.green.opacity(0.9) : Color.secondary.opacity(0.3), lineWidth: on ? 1.5 : 1))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain).disabled(off)
        .accessibilityLabel(w.title)
        .accessibilityAddTraits(on ? .isSelected : [])
    }

    private var changeField: some View {
        let label = mode == "match"
            ? (kind == "person" ? t("Wie soll die neue Figur sein? (freiwillig, englisch wirkt am besten)", "What should the new character be like? (optional)")
                : kind == "group" ? t("Wie soll die neue Gruppe sein? (freiwillig, englisch wirkt am besten)", "What should the new group be like? (optional)")
                : t("Was soll es sein? (freiwillig, englisch wirkt am besten)", "What should it be? (optional)"))
            : people && look == nil ? t("Was ist anders? (englisch wirkt am besten; leer = Vorschläge)", "What is different? (empty = suggestions)")
            : t("Was ist anders? (englisch wirkt am besten)", "What is different?")
        let example = Self.example(kind, mode)
        return VStack(alignment: .leading, spacing: 1) {
            Text(label).font(.caption).foregroundStyle(.secondary)
            TextField("", text: $change, prompt: Text(t("z. B. \(example)", "e.g. \(example)")), axis: .vertical)
                .lineLimit(2...5).textFieldStyle(.roundedBorder).accessibilityLabel(label)
        }
    }

    private var looks: some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(people ? t("Look von einer anderen Karte (freiwillig): ihre Kleidung, Farben und Materialien", "Look from another card (optional): its clothes, colors and materials")
                 : t("Look von einer anderen Karte (freiwillig): ihre Farben, Materialien und ihr Zustand", "Look from another card (optional): its colors, materials and condition"))
                .font(.caption).foregroundStyle(.secondary)
            HStack(spacing: 8) {
                if let look {
                    HStack(spacing: 5) {
                        CardPicture(assetID: look.picture?.id, kind: look.card.kind, width: 26, height: 30, corner: 4)
                        Text(verbatim: CardNames.name(look.card) + (look.project == project.id ? "" : " · \(look.projectName)")).font(.callout).lineLimit(1)
                        Button { self.look = nil } label: { Image(systemName: "xmark.circle.fill") }.buttonStyle(.plain).foregroundStyle(.secondary)
                            .help(t("Look entfernen", "Remove look")).accessibilityLabel(t("Look entfernen", "Remove look"))
                    }
                    .padding(.horizontal, 6).padding(.vertical, 3)
                    .overlay(Capsule().strokeBorder(Color.secondary.opacity(0.35)))
                }
                Button(look == nil ? t("Karte wählen …", "Choose a card …") : t("Andere Karte …", "Another card …")) { choosing.toggle() }.controlSize(.small)
            }
            if choosing {
                CardLibraryView(first: project.id, only: { c in !(c.project == project.id && c.card.id == card.id) && (c.picture != nil || !c.card.looksText.isEmpty) },
                                taken: look.map { [$0.id] } ?? [], empty: t("Noch keine andere Karte in deinen Projekten.", "No other card in your projects yet."),
                                onPick: { c in look = c; choosing = false }, onClose: { choosing = false })
            }
        }
    }

    private func create() async {
        busy = true
        defer { busy = false }
        var variant: [String: JSONValue] = ["of": .string(card.id), "mode": .string(mode), "change": .string(typed)]
        if mode == "same", let look { variant["look"] = .object(["project": .string(look.project), "id": .string(look.card.id)]) }
        let title = (name ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        var params: StudioParams = ["name": .string(title.isEmpty ? preset : title), "variant": .object(variant)]
        // Bei einer neuen Figur zählt, was hier steht, nicht was sich gegenüber der alten geändert hat
        if mode == "match" { params["facts"] = .object(card.facts.mapValues { _ in .null }.merging(values) { $1 }) }
        else if asksFacts { params["facts"] = .object(changed) }
        guard let id = await studio.run("character.add", params)?["id"]?.stringValue else { return }
        onMade(id)
        await CastDesk.shared.generate(id, "main")
    }

    private static func words(_ kind: String, _ mode: String) -> (title: String, text: String) {
        let same = mode == "same"
        switch kind {
        case "group":
            return same ? (t("Gleiche Gruppe, andere Kleidung", "Same group, other clothes"), t("Dieselben Leute, neu angezogen.", "The same people, newly dressed."))
                : (t("Passende neue Gruppe", "Matching new group"), t("Andere Leute im gleichen Look.", "Other people in the same look."))
        case "vehicle":
            return same ? (t("Gleiches Fahrzeug, verändert", "Same vehicle, changed"),
                           t("Form und Teile bleiben, Farbe, Zustand oder Anbauten sind neu.", "Shape and parts stay, color, condition or attachments are new."))
                : (t("Ähnliches, passendes Fahrzeug", "Similar, matching vehicle"), t("Eigene Form im gleichen Look.", "Its own shape in the same look."))
        case "prop":
            return same ? (t("Gleiches Stück, verändert", "Same piece, changed"),
                           t("Form und Teile bleiben, Farbe, Material oder Zustand sind neu.", "Shape and parts stay, color, material or condition are new."))
                : (t("Ähnliches, passendes Stück", "Similar, matching piece"), t("Eigene Form im gleichen Look.", "Its own shape in the same look."))
        default:
            return same ? (t("Gleiche Figur, andere Kleidung", "Same character, other clothes"), t("Gesicht, Haare und Körper bleiben.", "Face, hair and body stay."))
                : (t("Passende neue Figur", "Matching new character"), t("Eine andere Person im gleichen Look.", "Another person in the same look."))
        }
    }

    private static func example(_ kind: String, _ mode: String) -> String {
        let same = mode == "same"
        switch kind {
        case "group": return same ? "summer clothes and straw hats" : "musicians with their instruments"
        case "vehicle": return same ? "a ski box on the roof, covered in mud" : "a motorcycle with a sidecar"
        case "prop": return same ? "one glass pane is cracked" : "a round shield"
        default: return same ? "a blue raincoat, dark jeans and yellow rubber boots" : "short grey hair, a full beard, friendly eyes"
        }
    }
}

/// Karten aus allen Projekten zum Übernehmen. Die Kopie steht danach für sich, samt Bildern und Stimme.
struct CardLibraryView: View {
    /// Projekt, dessen Karten zuerst stehen
    var first: String?
    /// Projekt, dessen Karten fehlen (seine eigenen hat es schon)
    var hide: String?
    var only: (CardSource.LibraryCard) -> Bool = { _ in true }
    /// schon genommen
    var taken: Set<String> = []
    var empty = t("Noch keine Karten in anderen Projekten. Karten legst du unter Generieren → Charakterblätter an.",
                  "No cards in other projects yet. You create cards under Generate → Character sheets.")
    let onPick: (CardSource.LibraryCard) async -> Void
    let onClose: () -> Void
    @State private var rows: [CardSource.LibraryCard]?
    @State private var find = ""
    @State private var busy = ""

    /// Karten, die im Bild etwas zeigen, nach Projekten
    private func groups(_ all: [CardSource.LibraryCard]) -> [(id: String, name: String, cards: [CardSource.LibraryCard])] {
        let words = find.lowercased().split(separator: " ")
        var out: [(id: String, name: String, cards: [CardSource.LibraryCard])] = []
        for c in all {
            let text = "\(c.card.name) \(c.card.looksText) \(c.projectName)".lowercased()
            guard words.allSatisfy(text.contains) else { continue }
            if let i = out.firstIndex(where: { $0.id == c.project }) { out[i].cards.append(c) } else { out.append((c.project, c.projectName, [c])) }
        }
        return out.filter { $0.id == first } + out.filter { $0.id != first }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                TextField("", text: $find, prompt: Text(t("Karte oder Projekt suchen …", "Search a card or project …"))).textFieldStyle(.roundedBorder)
                    .accessibilityLabel(t("Karten suchen", "Search cards"))
                Button(action: onClose) { Image(systemName: "xmark") }.buttonStyle(.borderless)
                    .help(t("Auswahl schließen", "Close the selection")).accessibilityLabel(t("Auswahl schließen", "Close the selection"))
            }
            ScrollView {
                VStack(alignment: .leading, spacing: 10) { list }.frame(maxWidth: .infinity, alignment: .leading)
            }
            .frame(height: rows.map { $0.isEmpty ? 40 : 250 } ?? 40)
        }
        .padding(8)
        .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(Color.secondary.opacity(0.3)))
        .task { rows = await CardSource.library(.shared).filter { $0.card.isCard && $0.project != hide && only($0) } }
    }

    @ViewBuilder private var list: some View {
        if let rows {
            let all = groups(rows)
            if rows.isEmpty { note(empty) } else if all.isEmpty { note(t("Nichts gefunden.", "Nothing found.")) }
            ForEach(all, id: \.id) { g in
                VStack(alignment: .leading, spacing: 3) {
                    FlowLabel(text: g.name)
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 92), spacing: 4, alignment: .top)], alignment: .leading, spacing: 4) { ForEach(g.cards) { tile($0) } }
                }
            }
        } else {
            note(t("Lädt …", "Loading …"))
        }
    }

    private func note(_ text: String) -> some View { Text(text).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }

    private func tile(_ c: CardSource.LibraryCard) -> some View {
        let voice = !c.card.voice.isEmpty || c.card.voiceFrom != nil || c.card.voiceAssetID != nil
        let has = [c.card.loras.isEmpty ? "" : "LoRA", voice ? t("Stimme", "voice") : ""].filter { !$0.isEmpty }.joined(separator: " · ")
        return CardTile(name: CardNames.name(c.card), kind: c.card.kind, assetID: c.picture?.id, note: busy == c.id ? t("kommt …", "coming …") : has, on: taken.contains(c.id),
                        disabled: taken.contains(c.id) || !busy.isEmpty, help: [c.card.name, CardNames.one(c.card.kind), has, c.card.looksText].filter { !$0.isEmpty }.joined(separator: "\n")) {
            busy = c.id
            Task { await onPick(c); busy = "" }
        }
    }
}
