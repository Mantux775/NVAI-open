import SwiftUI

/// Was die Charakterblätter gerade zeigen: gewählte Karte, Variante, Großansicht. Projekt und Karten selbst liegen im Studio
/// (StudioModel), hier und dort ist es dasselbe.
@MainActor
final class CastDesk: ObservableObject {
    static let shared = CastDesk()

    struct Zoom: Identifiable { let id = UUID(); let assets: [AssetRecord]; let index: Int }

    @Published var cardID = UserDefaults.standard.string(forKey: "cast.card") ?? "" { didSet { UserDefaults.standard.set(cardID, forKey: "cast.card") } }
    /// Karte, aus der gerade eine neue entsteht
    @Published var varying = ""
    @Published var zoom: Zoom?

    private var studio: StudioModel { .shared }

    func card(_ p: StudioProject?) -> StudioCharacter? { p?.characters.first { $0.id == cardID } ?? p?.characters.first }

    func fail(_ error: Error) { studio.problem = RemoteText.message(error) }

    /// Felder einer Karte ändern
    func save(_ id: String, _ fields: StudioParams) {
        Task { await studio.run("character.update", ["id": .string(id)].merging(fields) { $1 }) }
    }

    func add(kind: String) async {
        guard let p = studio.project else { return }
        let n = p.characters.filter { $0.kind == kind }.count + 1
        await add(["name": .string("\(CardNames.one(kind)) \(n)"), "kind": .string(kind)])
    }

    func add(_ params: StudioParams) async {
        if let id = await studio.run("character.add", params)?["id"]?.stringValue {
            varying = ""
            cardID = id
        }
    }

    func newProject(_ name: String) async {
        do {
            let p = try await studio.store.create(name: name.trimmingCharacters(in: .whitespaces).isEmpty ? t("Neues Projekt", "New project") : name)
            await studio.reloadList()
            await studio.open(p.id)
        } catch { fail(error) }
    }

    /// Datei ablegen; sie gehört zum Projekt wie jedes Material
    func upload(_ url: URL) async -> String? {
        do {
            let r = try await AssetStore.shared.addUpload(copying: url)
            if let id = studio.project?.id { await AssetStore.shared.tag([r.id], project: id) }
            return r.id
        } catch {
            fail(error)
            return nil
        }
    }

    /// Ansicht erzeugen; der Text im Feld gilt auch, wenn er noch nicht gespeichert ist
    func generate(_ cid: String, _ role: String, prompt: String? = nil) async {
        await studio.commitEdits()
        guard let pid = studio.project?.id else { return }
        var run = CardJobs.Run(role: role)
        run.prompt = prompt
        do {
            _ = try await CardJobs.generate(studio.store, pid, cid, run)
            studio.notice = nil
            await AppState.shared.refresh()
        } catch { fail(error) }
    }

    func face(_ cid: String, _ image: String) async {
        guard let pid = studio.project?.id else { return }
        do {
            _ = try await CardJobs.face(studio.store, pid, cid, image)
            await AppState.shared.refresh()
        } catch { fail(error) }
    }

    func sheet(_ cid: String) async {
        guard let pid = studio.project?.id else { return }
        do { _ = try await CardJobs.sheet(studio.store, pid, cid) } catch { fail(error) }
    }
}

/// Generieren → „Charakterblätter“: links Projekt, Karten und die gewählte Karte, rechts ihre Ansichten mit den Kandidaten
struct CastView<Tabs: View>: View {
    @EnvironmentObject private var state: AppState
    @ObservedObject private var studio = StudioModel.shared
    @ObservedObject private var desk = CastDesk.shared
    @State private var newName = ""
    private let tabs: Tabs

    init(@ViewBuilder tabs: () -> Tabs) { self.tabs = tabs() }

    var body: some View {
        HSplitView {
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    tabs
                    projectRow
                    if let p = studio.project { cards(p) }
                }
                .padding(14)
            }
            .frame(minWidth: 420, idealWidth: 560, maxWidth: 1100)
            stage.frame(minWidth: 380, idealWidth: 640, maxWidth: .infinity, maxHeight: .infinity)
        }
        .overlay(alignment: .top) { StudioMessageView(model: studio) }
        .task { await studio.start() }
        .sheet(item: $desk.zoom) { z in PreviewSheet(assets: z.assets, index: z.index).environmentObject(state).solidSheet() }
    }

    private var projectRow: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(t("Projekt (Karten, Bilder, Prompts und Einstellungen werden dort gespeichert)", "Project (cards, images, prompts and settings are saved there)"))
                .font(.caption).foregroundStyle(.secondary)
            HStack(spacing: 8) {
                Picker(t("Projekt", "Project"), selection: Binding(get: { studio.project?.id ?? "" }, set: { id in if !id.isEmpty { Task { await studio.open(id) } } })) {
                    if studio.project == nil { Text(t("Projekt wählen", "Choose a project")).tag("") }
                    ForEach(studio.projects, id: \.id) { Text($0.name).tag($0.id) }
                }
                .labelsHidden().frame(minWidth: 140)
                TextField("", text: $newName, prompt: Text(t("Neues Projekt …", "New project …")))
                    .textFieldStyle(.roundedBorder).frame(minWidth: 90, maxWidth: 220)
                    .onSubmit { create() }
                    .accessibilityLabel(t("Name des neuen Projekts", "Name of the new project"))
                Button(t("Anlegen", "Create")) { create() }
            }
        }
    }

    private func create() {
        let name = newName
        newName = ""
        Task { await desk.newProject(name) }
    }

    @ViewBuilder private func cards(_ p: StudioProject) -> some View {
        FlowWrap(spacing: 6) {
            ForEach(CardFacts.kinds, id: \.self) { k in
                Button("+ " + CardNames.one(k)) { Task { await desk.add(kind: k) } }
            }
            LoRACharacterMenu(cards: p.characters) { id in await desk.add(["from_lora": .string(id)]) }
        }
        if p.characters.isEmpty {
            Text(t("Noch keine Karten. Lege Figuren, Fahrzeuge, Requisiten oder eine Gruppe an, oder eine Figur aus einer LoRA; im Studio sind es dieselben Karten.",
                   "No cards yet. Add characters, vehicles, props or a group, or a character from a LoRA; in the Studio they are the same cards."))
                .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        }
        ForEach(CardFacts.kinds, id: \.self) { k in
            let list = p.characters.filter { $0.kind == k }
            if !list.isEmpty {
                VStack(alignment: .leading, spacing: 4) {
                    FlowLabel(text: CardNames.many(k))
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 165), spacing: 6)], alignment: .leading, spacing: 4) {
                        ForEach(list, id: \.id) { row($0, p) }
                    }
                }
            }
        }
        if let c = desk.card(p) {
            Divider()
            if desk.varying == c.id {
                CardVariantForm(project: p, card: c, onClose: { desk.varying = "" }, onMade: { id in
                    desk.varying = ""
                    desk.cardID = id
                }).id("v\(p.id).\(c.id)")
            } else {
                CardEditor(project: p, card: c).id("\(p.id).\(c.id)")
            }
        }
    }

    private func row(_ c: StudioCharacter, _ p: StudioProject) -> some View {
        let on = desk.card(p)?.id == c.id
        return Button {
            desk.varying = ""
            desk.cardID = c.id
        } label: {
            HStack(spacing: 7) {
                CardPicture(assetID: CardSource.face(c)?.id, kind: c.kind, width: 34, height: 34, corner: 5)
                VStack(alignment: .leading, spacing: 0) {
                    Text(CardNames.name(c)).font(.callout).lineLimit(1)
                    if !c.cardJobs.isEmpty {
                        Text(t("rechnet …", "computing …")).font(.caption2).foregroundStyle(.blue)
                    } else if c.cardError != nil {
                        Text(t("Fehler", "error")).font(.caption2).foregroundStyle(.red)
                    }
                }
                Spacer(minLength: 0)
            }
            .padding(4)
            .overlay(RoundedRectangle(cornerRadius: 7).strokeBorder(on ? Color.green.opacity(0.9) : Color.secondary.opacity(0.2), lineWidth: on ? 1.5 : 1))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(CardNames.name(c))
        .accessibilityAddTraits(on ? .isSelected : [])
    }

    @ViewBuilder private var stage: some View {
        if let p = studio.project, let c = desk.card(p) {
            CardStage(project: p, card: c).id("\(p.id).\(c.id)")
        } else {
            VStack(spacing: 8) {
                Image(systemName: "person.crop.rectangle.stack").font(.system(size: 34)).foregroundStyle(.tertiary)
                Text(studio.project == nil ? t("Erst ein Projekt wählen oder anlegen: Karten gehören zu einem Projekt.", "Choose or create a project first: cards belong to a project.")
                     : t("Links eine Karte anlegen.", "Add a card on the left."))
                    .foregroundStyle(.secondary).multilineTextAlignment(.center)
            }
            .padding(30).frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }
}

/// „+ Figur aus LoRA …“: LoRAs, die noch an keiner Karte hängen, die eigenen zuerst; ohne passende LoRA steht hier nichts
struct LoRACharacterMenu: View {
    let cards: [StudioCharacter]
    let add: (String) async -> Void
    @State private var busy = false

    var body: some View {
        let taken = Set(cards.flatMap { $0.loras.map(\.modelID) })
        let free = StudioLoRAs.all.filter { $0.look && !taken.contains($0.id) }
        let bases = Set(CardModels.all.flatMap(\.bases))
        let images = free.filter { bases.contains($0.family) }, videos = free.filter { !bases.contains($0.family) }
        if !free.isEmpty {
            Menu(busy ? t("Figur wird angelegt …", "Creating the character …") : t("+ Figur aus LoRA …", "+ Character from LoRA …")) {
                group(t("Für Bildmodelle", "For image models"), images)
                group(t("Für Videomodelle", "For video models"), videos)
            }
            .fixedSize().disabled(busy)
            .help(t("Karte aus einer LoRA anlegen: Name, Stärke und Auslösewort kommen von ihr.", "Create a card from a LoRA: name, strength and trigger word come from it."))
        }
    }

    @ViewBuilder private func group(_ title: String, _ list: [StudioLoRAItem]) -> some View {
        if !list.isEmpty {
            Section(title) {
                ForEach(list) { m in
                    Button("\(m.name) (\(m.place))") {
                        busy = true
                        Task { await add(m.id); busy = false }
                    }
                }
            }
        }
    }
}
