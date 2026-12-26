import SwiftUI

/// Gewählte Charakterkarten für ein Bild unter Generieren, je Projekt: Ein Wechsel der Aufgabe oder des Projekts leert sie nicht
@MainActor
final class CastDraft: ObservableObject {
    static let shared = CastDraft()
    @Published var picks: [String: [CardCast.Pick]] = [:]

    /// Die gewählten, die es im Projekt noch gibt
    func list(_ p: StudioProject?) -> [CardCast.Pick] {
        guard let p else { return [] }
        return (picks[p.id] ?? []).filter { x in p.characters.contains { $0.id == x.id } }
    }

    /// Referenzbilder, Sätze, LoRAs und Hinweise für dieses Modell. limit: so viele Bilder gehen noch mit, offset: so viele stehen davor
    func refs(_ p: StudioProject?, model: String, limit: Int, offset: Int) -> CardCast.StartRefs? {
        let list = list(p)
        guard let p, !list.isEmpty else { return nil }
        return try? CardCast.startRefs(p, list, CardModels.find(model), limit: max(0, limit), offset: offset, CardModels.environment())
    }

    /// Die Personen eines Ergebnisses, deren Ansichten in diesem Auftrag waren, mit ihrer Gesichtsvorlage: Nahbild, sonst Hauptbild
    func people(_ p: StudioProject?, in references: [String]) -> [FacePhoto.Person] {
        guard let p else { return [] }
        return list(p).compactMap { x in
            guard let c = p.characters.first(where: { $0.id == x.id }), c.kind == "person", c.images.contains(where: { references.contains($0.assetID) }),
                  let a = c.chosen("closeup") ?? c.chosen("main") else { return nil }
            return .init(id: c.id, name: c.name, assetID: a.assetID)
        }
    }
}

/// „Figuren aus dem Projekt“: Karten anklicken, je Karte die Ansichten, die als Referenzbild mitgehen. Darunter die Sätze für den
/// Prompt und was dieses Modell mit den Karten kann.
struct CastPickerView: View {
    @EnvironmentObject private var state: AppState
    @ObservedObject private var studio = StudioModel.shared
    @ObservedObject private var draft = CastDraft.shared
    /// Bildmodell, das rechnen soll
    let model: String
    /// So viele Referenzbilder nimmt es jetzt; 0: nur Beschreibung und LoRAs
    let limit: Int
    /// Bilder vor den Figuren: beim Füllen das Ausgangsbild
    let offset: Int
    let filling: Bool
    /// Wie der Prompt das n-te Referenzbild nennt (ab 0)
    let name: (Int) -> String
    @Binding var prompt: String
    let use: (String) -> Void
    @AppStorage("generate.castOpen") private var open = false

    private var cards: [StudioCharacter] { studio.project?.characters.filter(\.isCard) ?? [] }

    private func set(_ list: [CardCast.Pick]) { if let id = studio.project?.id { draft.picks[id] = list } }

    private func toggle(_ c: StudioCharacter) {
        CardPeek.hide()
        let list = draft.list(studio.project)
        if list.contains(where: { $0.id == c.id }) { return set(list.filter { $0.id != c.id }) }
        let have = SceneCastView.views(c).map(\.role), want = CardCast.startRoles(c.kind).filter(have.contains)
        set(list + [.init(id: c.id, roles: want.isEmpty ? Array(have.prefix(1)) : want)])
    }

    private func toggle(_ id: String, _ role: String) {
        set(draft.list(studio.project).map { x in
            guard x.id == id else { return x }
            let now = x.roles ?? []
            if now.contains(role) { return now.count == 1 ? x : .init(id: id, roles: now.filter { $0 != role }) }  // eine Ansicht bleibt
            return .init(id: id, roles: now + [role])
        })
    }

    var body: some View {
        let picks = draft.list(studio.project), found = draft.refs(studio.project, model: model, limit: limit, offset: offset)
        DisclosureGroup(isExpanded: $open) {
            VStack(alignment: .leading, spacing: 8) {
                project
                if studio.project != nil, cards.isEmpty {
                    note(t("Dieses Projekt hat noch keine Figuren. Unter „Charakterblätter“ anlegen, mit Bildern oder aus einer LoRA.",
                           "This project has no characters yet. Create them under “Character sheets”, with pictures or from a LoRA."))
                    Button(t("Charakterblätter öffnen →", "Open character sheets →")) { state.openCast() }.controlSize(.small)
                }
                if !cards.isEmpty { tiles(picks) }
                ForEach(picks, id: \.id) { x in
                    if let c = cards.first(where: { $0.id == x.id }), !SceneCastView.views(c).isEmpty { views(c, x.roles ?? [], found) }
                }
                if let found { answer(found) }
            }
            .padding(.top, 4)
        } label: {
            let n = found?.ids.count ?? 0
            Text(t("Figuren aus dem Projekt", "Characters from the project")
                 + (picks.isEmpty ? "" : t(", \(picks.count) gewählt", ", \(picks.count) chosen") + (n == 0 ? "" : n == 1 ? t(", 1 Referenzbild", ", 1 reference image") : t(", \(n) Referenzbilder", ", \(n) reference images"))))
                .font(.subheadline.bold())
        }
        .task { await studio.start() }
        // Projekt gewechselt oder Karte geändert: Das Formular schätzt und schickt mit dem neuen Stand
        .onChange(of: (found?.ids ?? []) + (found?.loras.map(\.modelID) ?? [])) { _, _ in draft.objectWillChange.send() }
    }

    private func note(_ text: String) -> some View { Text(verbatim: text).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }
    private func warn(_ text: String) -> some View { Text(verbatim: text).font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true) }

    @ViewBuilder private var project: some View {
        if studio.projects.isEmpty {
            note(t("Karten gehören zu einem Studio-Projekt. Leg unter „Charakterblätter“ eins an: Figuren, Fahrzeuge und Requisiten stehen dann hier und gehen als Referenzbilder ins Bild.",
                   "Cards belong to a Studio project. Create one under “Character sheets”: characters, vehicles and props then show up here and go into the picture as reference images."))
            Button(t("Charakterblätter öffnen →", "Open character sheets →")) { state.openCast() }.controlSize(.small)
        } else {
            Picker(t("Projekt", "Project"), selection: Binding(get: { studio.project?.id ?? "" }, set: { id in if !id.isEmpty { Task { await studio.open(id) } } })) {
                if studio.project == nil { Text(t("Projekt wählen", "Choose a project")).tag("") }
                ForEach(studio.projects, id: \.id) { Text($0.name).tag($0.id) }
            }
            .frame(maxWidth: 360, alignment: .leading)
        }
    }

    private func tiles(_ picks: [CardCast.Pick]) -> some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: 92), spacing: 4, alignment: .top)], alignment: .leading, spacing: 4) {
            ForEach(cards, id: \.id) { c in
                let face = CardSource.face(c)?.id ?? SceneCastView.views(c).first?.asset
                CardTile(name: CardNames.name(c), kind: c.kind, assetID: face, note: c.loras.isEmpty ? "" : "LoRA", on: picks.contains { $0.id == c.id },
                         help: c.looksText.isEmpty ? CardNames.name(c) : c.looksText) { toggle(c) }
                    .peeks(face, CardNames.name(c))
            }
        }
    }

    private func views(_ c: StudioCharacter, _ on: [String], _ found: CardCast.StartRefs?) -> some View {
        FlowWrap(spacing: 5) {
            Text(verbatim: CardNames.name(c)).font(.caption.weight(.semibold)).padding(.vertical, 3)
            ForEach(SceneCastView.views(c), id: \.role) { v in
                let n = found?.items.first { $0.card == c.id && $0.role == v.role }?.index
                FlowToggle(label: (n.map { "\($0 + 1) · " } ?? "") + CardNames.view(v.role), on: on.contains(v.role),
                           help: on.contains(v.role) ? t("Ansicht geht als Referenzbild mit; Klick nimmt sie heraus", "This view goes along as a reference image; click to drop it")
                               : t("Diese Ansicht als Referenzbild mitgeben", "Send this view as a reference image")) { toggle(c.id, v.role) }
                    .peeks(v.asset, "\(CardNames.name(c)) · \(CardNames.view(v.role))")
            }
        }
    }

    @ViewBuilder private func answer(_ r: CardCast.StartRefs) -> some View {
        if !r.unheld.isEmpty || !r.mixed.isEmpty { look(r) }
        if !r.missing.isEmpty {
            let list = r.missing.map { "\($0.name) (\(CardNames.view($0.role)))" }.joined(separator: ", ")
            warn(t("Ohne Bild: \(list).", "No image: \(list)."))
        }
        if limit > 0, !r.dropped.isEmpty {
            let list = r.dropped.map { "\($0.name) (\(CardNames.view($0.role)))" }.joined(separator: ", ")
            warn(t("Das Modell nimmt höchstens \(limit) Referenzbilder, ohne: \(list).", "The model takes at most \(limit) reference images, left out: \(list)."))
        }
        // Der Stil des Projekts steht vorn, wie im Studio; beim Füllen gibt das Ausgangsbild den Look vor
        let text = [filling ? "" : r.style, r.prompt].filter { !$0.isEmpty }.joined(separator: " ")
        if !r.prompt.isEmpty {
            VStack(alignment: .leading, spacing: 6) {
                Text(verbatim: text).font(.caption).textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
                Button(t("In den Prompt", "Into the prompt")) {
                    if !prompt.contains(text) { prompt = "\(text)\n\(prompt)".trimmingCharacters(in: .whitespacesAndNewlines) }
                }
                .controlSize(.small)
                .disabled(prompt.contains(text))
                .help(t("Die Sätze vorn in den Prompt setzen; danach die Szene beschreiben", "Put these sentences at the start of the prompt, then describe the scene"))
            }
            .padding(8)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(.quaternary.opacity(0.4), in: RoundedRectangle(cornerRadius: 8))
        }
        note(advice(r))
    }

    /// Karten, die dieses Modell nicht hält oder vermischt, und das Modell, das alle hält
    @ViewBuilder private func look(_ r: CardCast.StartRefs) -> some View {
        let a = r.unheld.map(\.name).joined(separator: ", "), b = r.mixed.map(\.name).joined(separator: ", ")
        let text = [a.isEmpty ? "" : t("Dieses Modell kennt \(a) nur aus der Beschreibung.", "This model knows \(a) only from the description."),
                    b.isEmpty ? "" : t("\(b) kommen aus verschiedenen LoRAs und vermischen sich in einem Bild.", "\(b) come from different LoRAs and mix in one picture."),
                    r.mixed.contains { !$0.images } ? t("Mit einem Hauptbild je Karte hält FLUX sie auseinander.", "With a main image on each card FLUX keeps them apart.") : ""]
            .filter { !$0.isEmpty }.joined(separator: " ")
        warn(text)
        if let better = holds, better.id != model {
            Button(t("\(better.name) nehmen", "Use \(better.name)")) { use(better.id) }.controlSize(.small)
        }
    }

    private var holds: CardModel? {
        guard let p = studio.project else { return nil }
        let ids = draft.list(p).map(\.id), chosen = p.characters.filter { ids.contains($0.id) && (!$0.loras.isEmpty || !$0.images.isEmpty) }, env = CardModels.environment()
        return env.models.first { CardCast.held(chosen, $0, off: [], env).count == chosen.count }
    }

    private func advice(_ r: CardCast.StartRefs) -> String {
        let loras = r.loras.isEmpty ? "" : t(" LoRAs der Karten: \(r.loras.count).", " LoRAs from the cards: \(r.loras.count).")
        if filling {
            return limit > 0
                ? t("Die Figur geht als weiteres Referenzbild mit: Das Ausgangsbild ist „\(name(0))“, die Figuren folgen ab „\(name(offset))“. Im Prompt nur die Fläche beschreiben, etwa „the man from \(name(offset)), standing on the bumper and playing his guitar“; nur in Worten beschrieben bekam eine Person 2 von 2 Malen ein fremdes Gesicht.",
                    "The character goes along as another reference image: the source image is “\(name(0))”, the characters follow from “\(name(offset))”. In the prompt describe only the area, for example “the man from \(name(offset)), standing on the bumper and playing his guitar”; described in words only, a person got a stranger’s face 2 of 2 times.")
                : t("Dieses Modell füllt ohne Referenzbilder: Es gehen nur Beschreibung und LoRAs der Karte mit. Eine Person mit genau diesem Gesicht in die Fläche setzen geht mit FLUX 3.",
                    "This model fills without reference images: only the description and the LoRAs of the card go along. To put a person with exactly this face into the area, use FLUX 3.")
        }
        return (limit > 0
            ? t("Die Figuren stehen als Referenzbilder vor deinen übrigen, im Prompt heißen sie „\(name(offset))“, „\(name(offset + 1))“ … Für ein Startbild den Moment vor der Handlung zeigen und Blickrichtung, Fahrtrichtung und sichtbare Seite nennen.",
                "The characters come before your other reference images; in the prompt they are “\(name(offset))”, “\(name(offset + 1))” … For a start image show the moment before the action and name the gaze, the driving direction and the visible side.")
            : t("Dieses Modell nimmt keine Referenzbilder: Es gehen die Beschreibungen und die LoRAs der Karten mit. „In den Prompt“ setzt auch die Trigger-Wörter ein.",
                "This model takes no reference images: the descriptions and the LoRAs of the cards go along. “Into the prompt” also puts in the trigger words.")) + loras
    }
}
