import SwiftUI

/// Schritt „Figuren“: neue beschreiben und einen Entwurf wählen, fertige als Karte oder LoRA nehmen; beim Gesicht aus einem Foto die
/// Person (wie CastList in frontend/src/studio/WizardCast.tsx)
struct WizardCastStep: View {
    @ObservedObject var desk: WizardDesk
    @State private var library = false

    private var e: WizardEntries { desk.e }
    /// Entwürfe laufen für sich; alles andere sperrt so lange
    private var locked: Bool { desk.busy != nil && desk.busy != "drafts" }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            if !e.path.needsCast {
                HStack(spacing: 8) {
                    WizardOption(title: t("Mit Figuren", "With characters"), note: t("Sie sehen in jeder Szene gleich aus", "They look the same in every scene"), on: e.characterOn, width: 250) { desk.e.withCast(true) }
                    WizardOption(title: t("Ohne Figuren", "Without characters"), note: t("Orte, Dinge, Natur: Die Szenen zeigen, was du beschreibst", "Places, things, nature: the scenes show what you describe"),
                                 on: !e.characterOn, width: 250) { desk.e.withCast(false) }
                }
            }
            if !e.characterOn {
                WizardNote(t("Ohne Figur gibt es keine Entwürfe: Die Startbilder entstehen direkt aus deinen Szenen. Kommen Menschen oder Tiere vor, nenn sie in der Szene; sie sehen dann von Szene zu Szene etwas anders aus.",
                             "Without a character there are no drafts: the start images are made straight from your scenes. If people or animals appear, name them in the scene; they will then look a little different from scene to scene.")
                           + (e.path.lines == .lipsync ? " " + t("Sätze spricht ein Sprecher aus dem Off.", "Lines are spoken by a narrator off screen.") : ""))
            } else if e.path.photo {
                if let f = e.person { portrait(f) }
            } else {
                list
            }
        }
    }

    // MARK: Liste

    private var list: some View {
        VStack(alignment: .leading, spacing: 10) {
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 92, maximum: 100), spacing: 4, alignment: .topLeading)], alignment: .leading, spacing: 4) {
                ForEach(e.cast) { f in
                    CardTile(name: f.title, kind: f.kind, assetID: f.picture, note: state(f), on: f.id == desk.openFigure, help: [f.title, f.look].filter { !$0.isEmpty }.joined(separator: "\n")) {
                        desk.openFigure = desk.openFigure == f.id ? nil : f.id
                    }
                }
            }
            HStack(spacing: 8) {
                Button(t("+ Neue Figur", "+ New character")) { desk.newFigure() }
                Button(t("+ Karte …", "+ Card …")) { library.toggle() }
                    .help(t("Eine fertige Figur, ein Fahrzeug oder ein Requisit aus einem deiner Projekte nehmen", "Take a finished character, vehicle or prop from one of your projects"))
                LoRACharacterMenu(cards: e.cast.map(\.taken)) { desk.add(lora: $0) }
            }
            .disabled(locked)
            if library {
                CardLibraryView(first: desk.inserting ? desk.owner?.id : nil, taken: Set(e.cast.compactMap { $0.card?.key })) { desk.add(card: $0) } onClose: { library = false }
                    .revealed()
            }
            if let f = e.cast.first(where: { $0.id == desk.openFigure }) { open(f) }
        }
    }

    private func state(_ f: WizardFigure) -> String {
        switch f.from {
        case .card: return t("Karte", "Card")
        case .lora: return "LoRA"
        case .new:
            return !f.jobs.isEmpty ? t("Entwürfe entstehen …", "Making drafts …") : f.chosen != nil ? t("neu", "new")
                : !f.drafts.isEmpty ? t("Entwurf wählen", "choose a draft") : t("noch ohne Bild", "no picture yet")
        }
    }

    private func open(_ f: WizardFigure) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 8) {
                Text(f.title).font(.headline)
                Text(f.from == .card ? t("\(CardNames.one(f.kind)) aus „\(f.card?.projectName ?? "")“", "\(CardNames.one(f.kind)) from \"\(f.card?.projectName ?? "")\"")
                     : f.from == .lora ? t("Figur aus LoRA", "Character from LoRA") : t("Neue Figur", "New character"))
                    .font(.callout).foregroundStyle(.secondary)
                Spacer()
                Button(t("Entfernen", "Remove")) { desk.remove(f.id) }.disabled(locked)
            }
            if f.from == .new { form(f) } else { given(f) }
        }
        .padding(12)
        .overlay(RoundedRectangle(cornerRadius: 9).strokeBorder(Color.secondary.opacity(0.3)))
    }

    /// Fertige Figur: nur ihr Name in diesem Video und bei einer LoRA, was sie nicht von selbst trifft
    @ViewBuilder private func given(_ f: WizardFigure) -> some View {
        WizardField(t("Name (steht so auch in deinen Szenen)", "Name (use it like this in your scenes)")) { name(f, "") }
        if f.from == .lora {
            WizardField(t("Aussehen, soweit die LoRA es nicht von selbst trifft", "Looks, where the LoRA does not get them right by itself")) {
                WizardText.Field(t("z. B. ein Hase mit blauen Ohren und roter Jacke", "e.g. a rabbit with blue ears and a red jacket"), text: text(f, \.look))
            }
        } else if let about = f.card?.about, !about.isEmpty {
            Text(about).font(.callout).lineLimit(4).help(about)
        }
        WizardNote(f.from == .card ? t("Die Karte kommt mit ihren Bildern, LoRAs und ihrer Stimme als Kopie in dieses Projekt.", "The card comes into this project as a copy, with its pictures, LoRAs and voice.")
                   : t("Name, Stärke und Auslösewort kommen aus der LoRA. Startbilder entstehen mit einem Bildmodell, das sie nimmt.", "Name, strength and trigger word come from the LoRA. Start images are made with an image model that takes it."))
    }

    // MARK: Neue Figur

    @ViewBuilder private func form(_ f: WizardFigure) -> some View {
        HStack(alignment: .top, spacing: 14) {
            WizardField(t("Name", "Name")) { name(f, t("z. B. Somi", "e.g. Somi")) }
            template(f, t("Foto oder Skizze als Vorlage (freiwillig)", "Photo or sketch as a reference (optional)"), t("Skizze oder Foto …", "Sketch or photo …"),
                     t("Andere Vorlage hochladen …", "Upload another template …"), t("Vorlage entfernen", "Remove template"))
        }
        picture(f)
        FactsForm(kind: "person", facts: f.facts) { key, value in desk.change(f.id) { $0.set(fact: key, value) } }
        WizardField(t("Wie sieht sie oder er aus?", "What does the character look like?")) {
            WizardText.Field(t("z. B. ein kleiner weißer Hase mit langen Ohren, müden Augen und hängenden Schultern", "e.g. a small white rabbit with long ears, tired eyes and slumped shoulders"), text: text(f, \.look))
        }
        WizardNote(f.ref != nil
                   ? t("Mit Vorlage bleibt der Entwurf nah an deinem Bild. Für eine ganz neue Figur ohne Vorlage beschreiben.", "With a template the draft stays close to your picture. For a completely new character, describe it without one.")
                   : t("Tipp: Gib der Figur ein, zwei Erkennungszeichen (eine Farbe, ein Kleidungsstück). Dann erkennt man sie in jeder Szene.",
                       "Tip: give the character one or two distinctive marks (a colour, a piece of clothing). Then it is recognizable in every scene."))
        WizardFetchBox(desk: desk, roles: [.image], why: t("Für die Entwürfe fehlt noch das Bildmodell. Soll ich es laden?", "The image model for the drafts is not downloaded yet. Shall I download it?"))
        drafts(f)
    }

    @ViewBuilder private func drafts(_ f: WizardFigure) -> some View {
        let making = !f.jobs.isEmpty || (desk.busy == "drafts" && f.drafts.isEmpty)
        let empty = f.look.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && f.ref == nil && f.facts.isEmpty
        HStack(spacing: 10) {
            Button(making ? t("Entwürfe entstehen …", "Making drafts …") : f.drafts.isEmpty ? t("4 Entwürfe erzeugen", "Make 4 drafts") : t("Neue Entwürfe", "New drafts")) { desk.makeDrafts(f.id) }
                .buttonStyle(.borderedProminent).tint(.green)
                .disabled(desk.busy != nil || !f.jobs.isEmpty || empty || !desk.missing([.image]).isEmpty)
            if making { ProgressView().controlSize(.small) }
            if f.drafts.isEmpty, e.openDrafts > 0, let s = desk.time("character")?.seconds {
                Text(HardwareCatalog.duration(s / Double(e.openDrafts))).font(.callout).foregroundStyle(.secondary)
            }
            if f.ref != nil, f.chosen != f.ref, f.jobs.isEmpty {
                Button(t("Vorlage unverändert nehmen", "Use the template as it is")) { desk.change(f.id) { $0.chosen = $0.ref } }
                    .buttonStyle(.link)
                    .help(t("Zeigt die Vorlage die Figur schon fertig und im richtigen Stil, braucht es keine Entwürfe", "If the template already shows the finished character in the right style, no drafts are needed"))
            }
            if f.ref != nil, f.chosen == f.ref { Text(t("✓ Die Vorlage gilt als Bild der Figur.", "✓ The template is the picture of the character.")).font(.callout) }
        }
        if !f.drafts.isEmpty { WizardPicks(ids: f.drafts, chosen: f.chosen, height: 210) { id in desk.change(f.id) { $0.chosen = id } } }
    }

    // MARK: Gesicht aus einem Foto

    @ViewBuilder private func portrait(_ f: WizardFigure) -> some View {
        HStack(alignment: .top, spacing: 14) {
            WizardField(t("Name (freiwillig)", "Name (optional)")) { name(f, t("z. B. Kapitän Lena", "e.g. Captain Lena")) }
            template(f, t("Porträtfoto", "Portrait photo"), t("Foto wählen …", "Choose a photo …"), t("Anderes Foto hochladen …", "Upload another photo …"), t("Foto entfernen", "Remove photo"))
        }
        picture(f)
        FactsForm(kind: "person", facts: f.facts) { key, value in desk.change(f.id) { $0.set(fact: key, value) } }
        WizardField(t("Wer soll die Person sein? Rolle und Kleidung", "Who should the person be? Role and clothes")) {
            WizardText.Field(t("z. B. eine Kapitänin in dunkelblauer Uniform mit weißer Mütze", "e.g. a ship captain in a dark blue uniform with a white cap"), text: text(f, \.look))
        }
    }

    // MARK: Felder

    private func text(_ f: WizardFigure, _ key: WritableKeyPath<WizardFigure, String>) -> Binding<String> {
        Binding(get: { desk.e.cast.first { $0.id == f.id }?[keyPath: key] ?? "" }, set: { v in desk.change(f.id) { $0[keyPath: key] = v } })
    }

    private func name(_ f: WizardFigure, _ prompt: String) -> some View {
        TextField("", text: text(f, \.name), prompt: Text(prompt)).textFieldStyle(.roundedBorder).accessibilityLabel(t("Name", "Name"))
    }

    private func template(_ f: WizardFigure, _ label: String, _ empty: String, _ other: String, _ remove: String) -> some View {
        WizardField(label) {
            HStack {
                Button(desk.busy == "upload" ? t("Lädt …", "Uploading …") : f.ref == nil ? empty : other) { desk.pickReference(f.id) }
                if f.ref != nil {
                    Button(remove) { desk.change(f.id) { x in if x.chosen == x.ref { x.chosen = nil }; x.ref = nil } }
                }
            }
            .disabled(desk.busy != nil)
        }
    }

    @ViewBuilder private func picture(_ f: WizardFigure) -> some View {
        if let a = f.ref.flatMap(AssetSnapshot.shared.get) {
            AssetThumbnail(asset: a, maxSide: 360).frame(maxHeight: 150).clipShape(RoundedRectangle(cornerRadius: 6))
        }
    }
}

/// Bilder zum Anklicken, das gewählte umrandet
struct WizardPicks: View {
    let ids: [String]
    let chosen: String?
    let height: CGFloat
    let pick: (String) -> Void

    var body: some View {
        HStack(alignment: .top, spacing: 8) {
            ForEach(Array(ids.enumerated()), id: \.element) { i, id in
                if let a = AssetSnapshot.shared.get(id) {
                    Button { pick(id) } label: {
                        AssetThumbnail(asset: a, maxSide: Int(height) * 3)
                            .clipShape(RoundedRectangle(cornerRadius: 6))
                            .overlay(RoundedRectangle(cornerRadius: 6).strokeBorder(id == chosen ? Color.green : .clear, lineWidth: 3))
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel(t("Bild \(i + 1)", "Picture \(i + 1)"))
                    .accessibilityAddTraits(id == chosen ? .isSelected : [])
                }
            }
        }
        .frame(maxHeight: height)
    }
}

extension WizardFigure {
    /// Für die Auswahl der LoRAs: Was schon jemand in der Liste mitbringt, steht dort nicht noch einmal
    var taken: StudioCharacter {
        var c = StudioCharacter(id: id)
        c.loras = lora.map { [StudioCharacterLoRA(modelID: $0.id, strength: 1)] } ?? card?.loras ?? []
        return c
    }
}
