import SwiftUI

/// Eine Karte bearbeiten: Variante, Name, Art, Angaben, Vorlagen, Stil, Beschreibung, LoRAs, Vorgaben, Löschen
struct CardEditor: View {
    let project: StudioProject
    let card: StudioCharacter
    @EnvironmentObject private var state: AppState
    @ObservedObject private var studio = StudioModel.shared
    @ObservedObject private var desk = CastDesk.shared
    @ObservedObject private var center = RemoteCenter.shared
    @State private var reading = false
    @State private var before: String?
    /// Kachelauswahl offen bei einer Karte, die noch keine Bilder hat
    @State private var fresh: Bool

    init(project: StudioProject, card: StudioCharacter) {
        self.project = project
        self.card = card
        _fresh = State(initialValue: card.images.isEmpty)
    }

    private var others: [StudioCharacter] { project.characters.filter { $0.id != card.id } }
    /// Vorlage, die keine Karte gemalt hat: ein Foto
    private var photo: String? { card.refs.first { id in !project.characters.contains { $0.images.contains { $0.assetID == id } } } }
    private var fromCard: Bool { card.variant?["of"]?["asset_id"]?.stringValue != nil }
    private func save(_ fields: StudioParams) { desk.save(card.id, fields) }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            variantRow
            if let v = card.variant { origin(v) }
            HStack(alignment: .top, spacing: 8) {
                CommitField(label: t("Name", "Name"), value: card.name) { v in
                    if !v.trimmingCharacters(in: .whitespaces).isEmpty { save(["name": .string(v.trimmingCharacters(in: .whitespaces))]) }
                }
                kindPicker
            }
            FactsForm(kind: card.kind, facts: card.facts, lora: !card.loras.isEmpty) { save(["facts": .object([$0: $1])]) }
            photos
            style
            description
            LoRAList(loras: card.loras, title: t("Eigene LoRAs (je Szene gilt, was zum Modell passt)", "Its own LoRAs (each scene uses those that fit its model)"),
                     offered: StudioLoRAs.all.filter(\.look)) { save(["loras": $0]) }
            CardSettings(card: card, save: save)
            if card.kind == "person" {
                HStack(alignment: .firstTextBaseline) {
                    Text(t("Die Stimme dieser Figur stellst du im Studio unter „Charakterkarten“ ein; dort ist es dieselbe Karte.",
                           "The voice of this character is set in the Studio under “Character cards”; it is the same card there."))
                        .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                    Button(t("Studio öffnen", "Open Studio")) {
                        studio.clearSelection()
                        state.selectedTab = "studio"
                    }
                    .controlSize(.small)
                }
            }
            Text(CardNames.hint(card)).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            CardDelete(project: project, card: card, place: .generate)
        }
    }

    // MARK: Variante

    private var canVary: Bool { CardVariant.picture(card) != nil || !card.loras.isEmpty }

    private var variantRow: some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            Button(t("Variante …", "Variant …")) { desk.varying = card.id }.disabled(!canVary)
            Text(!canVary ? t("Mit einem Hauptbild wird aus der Karte schnell eine zweite.", "With a main image this card quickly becomes a second one.")
                 : CardVariant.people.contains(card.kind) ? t("Neue Karte: andere Kleidung oder eine passende Figur", "New card: other clothes or a matching character")
                 : t("Neue Karte: andere Farbe, anderer Zustand oder ein passendes Stück", "New card: another color, another condition or a matching piece"))
                .font(.caption).foregroundStyle(.secondary)
        }
    }

    /// Woher eine Karte kommt, mit den Bildern ihrer Vorlagen; „Lösen“ macht sie zu einer gewöhnlichen Karte
    private func origin(_ v: JSONValue) -> some View {
        let of = v["of"]?["name"]?.stringValue ?? "", look = v["look"]?["name"]?.stringValue
        let pictures = [v["of"], v["look"]].compactMap { $0?["asset_id"]?.stringValue }.filter { AssetSnapshot.shared.get($0) != nil }
        let text = v["mode"]?.stringValue == "match" ? t("Passend zu „\(of)“", "Matches “\(of)”")
            : look.map { t("Variante von „\(of)“, Look von „\($0)“", "Variant of “\(of)”, look from “\($0)”") } ?? t("Variante von „\(of)“", "Variant of “\(of)”")
        return HStack(spacing: 8) {
            ForEach(Array(pictures.enumerated()), id: \.offset) { CardPicture(assetID: $1, kind: card.kind, width: 38, height: 46) }
            VStack(alignment: .leading, spacing: 1) {
                Text(text).font(.callout)
                if !pictures.isEmpty {
                    Text(pictures.count > 1 ? t("Das Hauptbild entsteht nach diesen Bildern.", "The main image is made from these pictures.")
                         : t("Das Hauptbild entsteht nach diesem Bild.", "The main image is made from this picture."))
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
            Spacer(minLength: 0)
            Button(t("Lösen", "Detach")) { save(["variant": .null]) }
                .controlSize(.small)
                .help(t("Danach entsteht das Hauptbild wie bei jeder Karte nach Beschreibung und Vorlagen", "The main image is then made like for any card, from the description and references"))
        }
        .padding(8)
        .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(Color.secondary.opacity(0.3)))
    }

    private var kindPicker: some View {
        VStack(alignment: .leading, spacing: 1) {
            Text(t("Art", "Kind")).font(.caption).foregroundStyle(.secondary)
            Picker(t("Art", "Kind"), selection: Binding(get: { card.kind }, set: { save(["kind": .string($0)]) })) {
                ForEach(CardFacts.kinds, id: \.self) { Text(CardNames.one($0)).tag($0) }
            }
            .labelsHidden().frame(width: 130)
            .disabled(!card.images.isEmpty)
            .help(card.images.isEmpty ? "" : t("Die Art lässt sich nur ändern, solange die Karte keine Bilder hat.", "The kind can only change while the card has no images."))
        }
    }

    // MARK: Vorlagen

    private var photos: some View {
        let refs = card.refs
        let mains = others.compactMap { c in c.chosen("main").flatMap { img in refs.contains(img.assetID) ? nil : (name: CardNames.name(c), asset: img.assetID) } }
        return VStack(alignment: .leading, spacing: 4) {
            Text(card.kind == "person" ? t("Foto der Person, dazu Requisiten (freiwillig)", "Photo of the person, plus props (optional)") : t("Fotos als Vorlage (freiwillig)", "Photos as references (optional)"))
                .font(.caption).foregroundStyle(.secondary)
            FlowWrap(spacing: 6) {
                ForEach(refs, id: \.self) { id in
                    CardPicture(assetID: id, kind: card.kind, width: 62, height: 74)
                        .overlay(alignment: .topTrailing) {
                            Button { save(["refs": .array(refs.filter { $0 != id }.map(JSONValue.string))]) } label: { Image(systemName: "xmark.circle.fill") }
                                .buttonStyle(.plain).foregroundStyle(.white, .black.opacity(0.65)).padding(3)
                                .help(t("Vorlage entfernen", "Remove reference"))
                                .accessibilityLabel(t("Vorlage entfernen", "Remove reference"))
                        }
                }
                if refs.count < 8 {
                    Button(t("Foto hochladen …", "Upload photo …")) {
                        let urls = Panels.chooseImages(t("Foto hochladen", "Upload photo"), multiple: true)
                        guard !urls.isEmpty else { return }
                        Task {
                            var ids = refs
                            for url in urls { if let id = await desk.upload(url) { ids.append(id) } }
                            save(["refs": .array(ids.map(JSONValue.string))])
                        }
                    }
                    if !mains.isEmpty {
                        Menu(t("Hauptbild einer anderen Karte …", "Main image of another card …")) {
                            ForEach(mains, id: \.asset) { m in Button(m.name) { save(["refs": .array((refs + [m.asset]).map(JSONValue.string))]) } }
                        }
                        .fixedSize()
                    }
                }
            }
            .controlSize(.small)
        }
    }

    // MARK: Stil und Beschreibung

    private var inherited: NoStyle {
        if !card.loras.isEmpty { return NoStyle(label: t("Wie in der LoRA", "As in the LoRA")) }
        if let film = project.filmStyle {
            let label = film.id.isEmpty ? t("eigener Stil", "own style") : film.label
            return NoStyle(label: t("Wie das Projekt: \(label)", "As the project: \(label)"), hint: film.id.isEmpty ? film.medium : "", preview: film.id)
        }
        return NoStyle(label: t("Wie das Projekt: Foto", "As the project: photo"),
                       hint: t("Das Projekt hat noch keinen Stil (Studio → Projekt → Aussehen).", "The project has no style yet (Studio → Project → Look)."))
    }

    /// Hat das gewählte Hauptbild noch einen anderen Stil als die Karte? Ein nachgerechnetes Gesicht hat den Stil seines Vorbilds.
    private var otherStyle: Bool {
        let film = project.filmStyle.map { $0.id.isEmpty ? "own" : $0.id } ?? ""
        let now = !card.styleID.isEmpty ? card.styleID : !card.styleText.isEmpty ? "own" : card.loras.isEmpty ? film : ""
        var main = card.chosen("main")
        for _ in 0..<8 {
            guard let from = main?.raw["fixed_from"]?.stringValue else { break }
            main = card.images.first { $0.id == from }
        }
        guard let set = main?.settings, set.truthy("model_id"), !set.truthy("face_fix") else { return false }
        return (set["style"]?.stringValue ?? (!card.styleText.isEmpty && card.styleID.isEmpty ? "own" : "")) != now
    }

    private var style: some View {
        VStack(alignment: .leading, spacing: 5) {
            StyleField(value: card.styleID, text: card.styleText, first: inherited, open: fresh, onChange: { save(["style_id": .string($0)]) }) {
                StyleWords(value: card.styleText, tile: card.styleID, others: others, onChange: { text, id in
                    save(["style": .string(text)].merging(id.map { ["style_id": .string($0)] } ?? [:]) { $1 })
                }, onError: { studio.problem = $0 })
            }
            if otherStyle {
                Text(t("Das gewählte Hauptbild hat noch einen anderen Stil: neu erzeugen, danach die Ansichten.", "The chosen main image still has another style: generate it again, then the views."))
                    .font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private var description: some View {
        VStack(alignment: .leading, spacing: 5) {
            CommitEditor(label: photo != nil ? t("Beschreibung (englisch, mit Foto freiwillig): was wichtig ist oder anders sein soll", "Description (optional with a photo): what matters or should differ")
                             : t("Beschreibung (englisch wirkt am besten): Aussehen, Bauweise, jedes Merkmal", "Description: looks, construction, every feature"),
                         value: card.looksText, placeholder: CardNames.placeholder(card.kind), lines: photo != nil && card.looksText.isEmpty ? 4 : 6) { save(["description": .string($0)]) }
            if let photo {
                HStack(spacing: 6) {
                    Button(reading ? t("Liest das Foto …", "Reading the photo …") : t("Aus dem Foto beschreiben", "Describe from the photo")) { read(photo) }
                        .disabled(reading || !CardReader.ready)
                        .help(CardReader.ready ? t("Die KI beschreibt Gesicht, Haare und Kleidung auf dem Foto (rund 10 s). Das hilft in Szenen und bei Modellen ohne Referenzbilder.",
                                                   "The AI describes face, hair and clothes in the photo (about 10 s). This helps in scenes and with models without reference images.") : CardReader.why)
                    if let before {
                        Button(t("Vorheriger Text", "Previous text")) {
                            save(["description": .string(before)])
                            self.before = nil
                        }
                    }
                }
                .controlSize(.small)
            }
            if card.kind == "person", card.loras.isEmpty, !CardNames.dressed(card.looksText) {
                Text(t("Auch Hose oder Rock und Schuhe mit Farbe nennen, sonst sehen sie in jeder Ansicht anders aus.", "Name trousers or skirt and shoes with their colors too, otherwise they look different in every view.")
                     + (photo != nil && CardReader.ready ? " " + t("„Aus dem Foto beschreiben“ ergänzt sie.", "“Describe from the photo” adds them.") : ""))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private func read(_ photo: String) {
        reading = true
        let what = ["person": "the person", "vehicle": "the vehicle", "prop": "the object", "group": "the group of people"][card.kind] ?? "the person"
        Task {
            defer { reading = false }
            await studio.commitEdits()
            do {
                let r = try await CardReader.read("describe", prompt: what, asset: photo)
                // Inzwischen Geändertes zählt: der Stand der Karte jetzt, nicht der von vorhin
                let now = studio.project?.characters.first { $0.id == card.id } ?? card
                before = now.looksText.isEmpty ? nil : now.looksText
                var fields: StudioParams = ["description": .string(r.text)]
                let found = now.kind == "person" ? r.facts.filter { now.facts[$0.key] == nil } : [:]
                if !found.isEmpty { fields["facts"] = .object(found) }
                await studio.run("character.update", ["id": .string(card.id)].merging(fields) { $1 })
            } catch { desk.fail(error) }
        }
    }
}

/// Vorgaben einer Karte: Bildmodell, Kandidaten je Ansicht, Seed, kleine Gesichter nachrechnen
private struct CardSettings: View {
    let card: StudioCharacter
    let save: (StudioParams) -> Void
    @EnvironmentObject private var state: AppState
    @AppStorage("cast.settings") private var open = true

    private func set(_ key: String, _ value: JSONValue) { save(["settings": .object([key: value])]) }

    var body: some View {
        DisclosureGroup(isExpanded: $open) {
            VStack(alignment: .leading, spacing: 8) {
                model
                HStack(alignment: .top, spacing: 10) {
                    VStack(alignment: .leading, spacing: 1) {
                        Text(t("Kandidaten je Ansicht", "Candidates per view")).font(.caption).foregroundStyle(.secondary)
                        Picker(t("Kandidaten je Ansicht", "Candidates per view"), selection: Binding(get: { CardJobs.count(card, .init()) }, set: { set("count", .int($0)) })) {
                            ForEach(1...4, id: \.self) { Text(verbatim: "\($0)").tag($0) }
                        }
                        .labelsHidden().pickerStyle(.segmented).fixedSize()
                    }
                    CommitField(label: t("Seed (leer = zufällig)", "Seed (empty = random)"), value: CardJobs.number(card.cardSettings["seed"]).map(String.init) ?? "") { v in
                        let n = Int(v.trimmingCharacters(in: .whitespaces))
                        set("seed", n.flatMap { $0 >= 0 ? .int($0) : nil } ?? .null)
                    }
                    .frame(maxWidth: 160)
                }
                if card.kind == "person" {
                    Toggle(t("Kleine Gesichter in „Vorn“ und „Schräg (45°)“ automatisch nachrechnen", "Recompute small faces in “Front” and “Angled (45°)” automatically"),
                           isOn: Binding(get: { card.cardSettings["face_fix"]?.boolValue ?? true }, set: { set("face_fix", .bool($0)) }))
                }
            }
            .padding(.top, 6)
        } label: { Text(t("Einstellungen der Karte", "Card settings")).font(.callout.weight(.semibold)) }
    }

    /// Modelle mit Referenzbildern: Das Hauptbild geht auch ohne, jede Ansicht braucht sie
    @ViewBuilder private var model: some View {
        let list = CardModels.all.filter { $0.references > 0 }, chosen = card.cardSettings["model_id"]?.stringValue ?? ""
        let best = CardModels.active.first { $0.references > 0 }
        VStack(alignment: .leading, spacing: 1) {
            Text(card.loras.isEmpty ? t("Bildmodell (braucht Referenzbilder für die Ansichten)", "Image model (needs reference images for the views)")
                 : t("Bildmodell der Ansichten (braucht Referenzbilder)", "Image model for the views (needs reference images)")).font(.caption).foregroundStyle(.secondary)
            Picker(t("Bildmodell", "Image model"), selection: Binding(get: { list.contains { $0.id == chosen } ? chosen : "" }, set: { set("model_id", $0.isEmpty ? .null : .string($0)) })) {
                Text(best.map { t("Empfohlen (\($0.full))", "Recommended (\($0.full))") } ?? t("Empfohlen", "Recommended")).tag("")
                ForEach(list) { Text($0.full).tag($0.id) }
            }
            .labelsHidden()
        }
        if !card.loras.isEmpty, card.variant?["of"]?["asset_id"]?.stringValue == nil {
            let bases = Set(card.loras.compactMap { l in StudioLoRAs.all.first { $0.id == l.modelID }?.family })
            if let m = CardModels.active.first(where: { !bases.isDisjoint(with: $0.bases) }) ?? CardModels.all.first(where: { !bases.isDisjoint(with: $0.bases) }) {
                Text(t("Hauptbild: \(m.name) mit der LoRA.", "Main image: \(m.name) with the LoRA.")).font(.caption).foregroundStyle(.secondary)
            } else {
                missing(t("Kein geladenes Bildmodell nimmt diese LoRA: Das Hauptbild entsteht dann nur nach der Beschreibung.", "No downloaded image model takes this LoRA: the main image then follows the description only."))
            }
        }
        if best == nil { missing(CardModels.missing) }
    }

    private func missing(_ text: String) -> some View {
        HStack(alignment: .firstTextBaseline) {
            Text(text).font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
            Button(t("Modelle", "Models")) { state.selectedTab = "models" }.controlSize(.small)
        }
    }
}
