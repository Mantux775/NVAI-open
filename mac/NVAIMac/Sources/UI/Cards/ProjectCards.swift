import SwiftUI

/// Charakterkarten im Projekt: alle als Kacheln nach Art, angeklickt steht darunter, was am Projekt hängt (Name, Angaben, LoRAs,
/// Stimme). Bilder und Ansichten macht Generieren → Charakterblätter.
struct ProjectCards: View {
    @EnvironmentObject private var state: AppState
    @ObservedObject var model: StudioModel
    let project: StudioProject
    @State private var openID: String?
    @State private var varying = false
    @State private var library = false

    private var summary: String {
        let parts = CardFacts.kinds.compactMap { k -> String? in
            let n = project.characters.filter { $0.kind == k }.count
            return n == 0 ? nil : "\(n) \(n == 1 ? CardNames.one(k) : CardNames.many(k))"
        }
        return parts.isEmpty ? t("noch keine", "none yet") : parts.joined(separator: ", ")
    }

    private func add(_ params: StudioParams) async {
        if let id = await model.run("character.add", params)?["id"]?.stringValue { show(id) }
    }

    private func show(_ id: String?) {
        varying = false
        openID = id
    }

    var body: some View {
        PropSection(id: "project.cards", title: t("Charakterkarten", "Character cards"), summary: summary, open: true) {
            if project.characters.isEmpty {
                Text(t("Eine Karte hält Gesicht, Kleidung oder Fahrzeug über alle Einstellungen gleich: mit Bildern aus den Charakterblättern oder mit einer LoRA, dazu auf Wunsch eine Stimme. In der Szene wählst du, wer zu sehen ist.",
                       "A card keeps a face, clothes or a vehicle the same across every shot: with pictures from the character sheets or with a LoRA, plus a voice if you like. In the scene you choose who is seen."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            ForEach(CardFacts.kinds, id: \.self) { kind in
                let of = project.characters.filter { $0.kind == kind }
                if !of.isEmpty {
                    FlowLabel(text: CardNames.many(kind))
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 92), spacing: 4, alignment: .top)], alignment: .leading, spacing: 4) {
                        ForEach(of, id: \.id) { tile($0) }
                    }
                    if let c = of.first(where: { $0.id == openID }) { opened(c) }
                }
            }
            FlowWrap(spacing: 6) {
                Button(t("+ Karte", "+ Card")) { Task { await add([:]) } }.help(t("Leere Karte anlegen, etwa nur für eine Stimme", "Create an empty card, e.g. just for a voice"))
                Button(t("+ Aus anderem Projekt …", "+ From another project …")) { library.toggle() }
                    .help(t("Eine fertige Karte aus einem anderen Projekt übernehmen, mit Bildern, LoRAs und Stimme", "Take a finished card from another project, with pictures, LoRAs and voice"))
                LoRACharacterMenu(cards: project.characters) { id in await add(["from_lora": .string(id)]) }
                Button(t("Charakterblätter öffnen →", "Open character sheets →")) { state.openCast() }
                    .help(t("Generieren → Charakterblätter mit diesem Projekt: Karten mit Bildern anlegen, Ansichten erzeugen und wählen",
                            "Generate → Character sheets with this project: create cards with pictures, make and choose views"))
            }
            .controlSize(.small)
            if library {
                CardLibraryView(hide: project.id, onPick: { c in
                    await add(["from_card": .object(["project": .string(c.project), "id": .string(c.card.id)])])
                    library = false
                }, onClose: { library = false })
            }
        }
    }

    private func tile(_ c: StudioCharacter) -> some View {
        let voice = !c.voice.isEmpty || c.voiceFrom != nil || c.voiceAssetID != nil, face = CardSource.face(c)?.id ?? SceneCastView.views(c).first?.asset
        let has = !c.cardJobs.isEmpty ? t("rechnet …", "computing …") : [c.loras.isEmpty ? "" : "LoRA", voice ? t("Stimme", "voice") : ""].filter { !$0.isEmpty }.joined(separator: " · ")
        return CardTile(name: CardNames.name(c), kind: c.kind, assetID: face, note: has, on: c.id == openID, help: [c.name, has, c.looksText].filter { !$0.isEmpty }.joined(separator: "\n")) {
            show(c.id == openID ? nil : c.id)
        }
        .peeks(face, CardNames.name(c))
    }

    @ViewBuilder private func opened(_ c: StudioCharacter) -> some View {
        if varying {
            CardVariantForm(project: project, card: c, onClose: { varying = false }, onMade: { show($0) }).id("v.\(c.id)")
        } else {
            ProjectCardEditor(model: model, project: project, card: c, onVary: { varying = true }, onClose: { show(nil) }).id(c.id)
        }
    }
}

/// Eine Karte im Projekt: Name, Angaben, Aussehen (LoRAs) und Stimme
private struct ProjectCardEditor: View {
    @EnvironmentObject private var state: AppState
    @ObservedObject var model: StudioModel
    let project: StudioProject
    let card: StudioCharacter
    let onVary: () -> Void
    let onClose: () -> Void
    @State private var open: String? = LaunchOptions.voiceWay

    private func update(_ params: StudioParams) { Task { await model.run("character.update", ["id": .string(card.id)].merging(params) { $1 }) } }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                Text(CardNames.name(card)).font(.callout.weight(.semibold)).lineLimit(1)
                Text(CardNames.one(card.kind)).font(.caption).foregroundStyle(.secondary)
                Spacer(minLength: 4)
                if CardVariant.picture(card) != nil || !card.loras.isEmpty {
                    Button(t("Variante …", "Variant …"), action: onVary)
                        .help(CardVariant.people.contains(card.kind) ? t("Neue Karte aus dieser: andere Kleidung oder eine passende Figur", "New card from this one: other clothes or a matching character")
                              : t("Neue Karte aus dieser: andere Farbe, anderer Zustand oder ein passendes Stück", "New card from this one: another color, another condition or a matching piece"))
                }
                Button(card.images.isEmpty ? t("Bilder anlegen", "Add pictures") : t("Karte öffnen", "Open card")) { state.openCast(card.id) }
                    .help(t("Bilder, Ansichten und Beschreibung: diese Karte unter Generieren → Charakterblätter öffnen", "Pictures, views and description: open this card under Generate → Character sheets"))
                Button(action: onClose) { Image(systemName: "xmark") }.buttonStyle(.borderless).help(t("Zuklappen", "Close")).accessibilityLabel(t("Zuklappen", "Close"))
            }
            .controlSize(.mini)
            if !card.looksText.isEmpty { Text(verbatim: card.looksText).font(.caption).foregroundStyle(.secondary).lineLimit(3).help(card.looksText) }
            if let e = card.cardError { Text(verbatim: e).font(.caption).foregroundStyle(.red).fixedSize(horizontal: false, vertical: true) }
            HStack(alignment: .top) {
                CommitField(label: t("Name", "Name"), value: card.name) { v in
                    let name = v.trimmingCharacters(in: .whitespacesAndNewlines)
                    if !name.isEmpty { update(["name": .string(name)]) }
                }
                if card.images.isEmpty {
                    VStack(alignment: .leading, spacing: 1) {
                        Text(t("Art", "Kind")).font(.caption).foregroundStyle(.secondary)
                        Picker(t("Art", "Kind"), selection: Binding(get: { card.kind }, set: { update(["kind": .string($0)]) })) {
                            ForEach(CardFacts.kinds, id: \.self) { Text(CardNames.one($0)).tag($0) }
                        }
                        .labelsHidden()
                    }
                    .frame(maxWidth: 130)
                }
            }
            FactsForm(kind: card.kind, facts: card.facts, lora: !card.loras.isEmpty) { update(["facts": .object([$0: $1])]) }
            LoRAList(loras: card.loras, title: t("Aussehen (LoRAs; je Szene gilt, was zum Modell passt)", "Look (LoRAs; each scene uses those that fit its model)"),
                     offered: StudioLoRAs.all.filter(\.look)) { update(["loras": $0]) }
            if card.kind == "person" { voice }
            CardDelete(project: project, card: card, place: .studio, done: onClose)
        }
        .padding(8)
        .overlay(RoundedRectangle(cornerRadius: 9).strokeBorder(Color.green.opacity(0.55)))
    }

    // MARK: Stimme

    private var voiceScenes: [StudioScene] { project.scenes.filter { $0.lane == "voice" } }
    private var source: String { card.voiceFrom != nil ? "scene" : card.voiceAssetID != nil ? "asset" : "describe" }

    private func choose(_ way: String) {
        guard way != "record", way != "asset" else { return }
        let from = (voiceScenes.first { $0.params["character"]?.stringValue == card.id } ?? voiceScenes.first)?.id
        update(["voice_from": way == "scene" ? from.map(JSONValue.string) ?? .null : .null, "voice_asset_id": .null])
    }

    private func pick(_ p: VoicePick) {
        var params: StudioParams = ["voice_from": .null, "voice_asset_id": .string(p.id), "voice_text": .string(p.said)]
        if let spoken = p.language { params["language"] = .string(spoken) }
        update(params)
    }

    @ViewBuilder private var voice: some View {
        VoiceSourceFields(files: StudioRecordings.files(project), only: StudioRecordings.own(project), source: source,
                          assetID: source == "asset" ? card.voiceAssetID : nil, said: card.voiceText, accent: card.accent,
                          language: card.language.isEmpty ? "auto" : card.language, open: $open, choose: choose, pick: pick,
                          changeText: { update(["voice_text": .string($0)]) }, changeAccent: { update(["accent": .string($0)]) },
                          added: { await AssetStore.shared.tag([$0.id], project: project.id) }) {
            if !voiceScenes.isEmpty || source == "scene" {
                Text(t("wie der Take einer Sprecher-Szene …", "like the take of a voice scene …")).tag("scene")
            }
        }
        switch open == nil ? source : "asset" {
        case "scene":
            Picker(t("Vorlage", "Reference"), selection: Binding(get: { card.voiceFrom ?? "" }, set: { update(["voice_from": $0.isEmpty ? .null : .string($0)]) })) {
                ForEach(voiceScenes) { s in Text(StudioRecordings.sceneName(project, s.id)).tag(s.id) }
            }
            Text(t("Deren gewählter Take gibt die Stimme für alle Sätze der Figur vor; ohne Take wird sie zuerst erzeugt (nach der Beschreibung).",
                   "Its chosen take sets the voice for all of the character's lines; without a take it is generated first (from the description)."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        case "asset":
            EmptyView()  // steht schon in VoiceSourceFields
        default:
            CommitEditor(label: t("Beschreibung der Stimme", "Description of the voice"), value: card.voice,
                         placeholder: t("z. B. eine tiefe, raue Männerstimme, etwa sechzig. Dieselbe Beschreibung klingt je Satz etwas anders: ist ein Satz gut, ihn als Vorlage wählen.",
                                        "e.g. a deep, rough male voice, about sixty. The same description sounds a little different per line: once a line is good, choose it as the reference."),
                         lines: 4) { update(["voice": .string($0)]) }
        }
        Picker(t("Sprache", "Language"), selection: Binding(get: { card.language.isEmpty ? "auto" : card.language }, set: { update(["language": .string($0)]) })) {
            ForEach(SpeechForm.languageNames, id: \.id) { Text($0.label).tag($0.id) }
        }
        Text(t("Sprecher-Szenen wählen die Figur unter „Stimme“. Wählst du ihren Satz in einer Videoszene unter „Was im Bild gesprochen wird“, sprechen ihn dort die Lippen mit.",
               "Voice scenes choose the character under “Voice”. Choose their line in a video scene under “What is spoken in the picture”, and the lips there speak it."))
            .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
    }
}
