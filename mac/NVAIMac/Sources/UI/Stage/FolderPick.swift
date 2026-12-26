import SwiftUI
import UniformTypeIdentifiers

/// Einfacher Klick nach einem Augenblick, Doppelklick sofort: So wählt ein Klick, und der Doppelklick zeigt groß, ohne vorher zu
/// wählen
struct ClickOrDouble: ViewModifier {
    let click: () -> Void
    let double: () -> Void
    @State private var waiting: Task<Void, Never>?

    func body(content: Content) -> some View {
        content.contentShape(Rectangle())
            .onTapGesture {
                waiting?.cancel()
                if (NSApp.currentEvent?.clickCount ?? 1) > 1 { return double() }
                waiting = Task { @MainActor in
                    try? await Task.sleep(nanoseconds: 220_000_000)
                    if !Task.isCancelled { click() }
                }
            }
            .accessibilityAddTraits(.isButton)
            .accessibilityAction(.default, click)
    }
}

/// Bild oder Standbild in einer Kachelreihe: Klick wählt, Doppelklick oder ⛶ zeigt es groß
struct PickTile<Extra: View>: View {
    let assetID: String
    var symbol = "photo"
    let chosen: Bool
    var help = ""
    let click: () -> Void
    let zoom: () -> Void
    @ViewBuilder var extra: Extra
    @ObservedObject private var thumbs = StudioThumbnails.shared

    var body: some View {
        // ganz zu sehen, auch hochkant
        Color.black.opacity(0.3).aspectRatio(16 / 9, contentMode: .fit)
            .overlay {
                if let picture = thumbs.image(assetID) {
                    Image(decorative: picture, scale: 1).resizable().aspectRatio(contentMode: .fit)
                } else {
                    Image(systemName: symbol).foregroundStyle(.secondary)
                }
            }
            .clipShape(RoundedRectangle(cornerRadius: 4))
            .overlay(RoundedRectangle(cornerRadius: 4).stroke(chosen ? Color.green : .clear, lineWidth: 2))
            .modifier(ClickOrDouble(click: click, double: zoom))
            .overlay(alignment: .topTrailing) {
                Button(action: zoom) {
                    Text(verbatim: "⛶").font(.caption).frame(width: 20, height: 18)
                        .background(Color.black.opacity(0.6), in: RoundedRectangle(cornerRadius: 4)).foregroundStyle(.white)
                }
                .buttonStyle(.plain).padding(3)
                .help(t("Groß ansehen (auch: Doppelklick)", "View large (also: double-click)"))
            }
            .overlay(alignment: .bottomTrailing) { extra.padding(3) }
            .help((help.isEmpty ? "" : help + "\n") + t("Klick wählt, Doppelklick zeigt es groß", "Click to choose, double-click to view it large"))
    }
}

extension PickTile where Extra == EmptyView {
    init(assetID: String, symbol: String = "photo", chosen: Bool, help: String = "", click: @escaping () -> Void, zoom: @escaping () -> Void) {
        self.init(assetID: assetID, symbol: symbol, chosen: chosen, help: help, click: click, zoom: zoom) { EmptyView() }
    }
}

/// Auswahlliste für Bilder oder Videos: zuerst der Projektordner, dazu andere Ordner, der Verlauf oder alle, eine Suche über alles,
/// Hochladen in den Projektordner und je 60 weitere
struct FolderPick: View {
    @EnvironmentObject var state: AppState
    @ObservedObject private var studio = StudioModel.shared
    /// Projekt, dessen Ordner zuerst offen ist
    let home: String?
    var video = false
    let selected: [String]
    /// so viele Dateien nimmt ein Hochladen höchstens; 0 = schon voll
    var room = 1
    /// Knopf in der Großansicht
    var pickLabel = t("Wählen", "Choose")
    /// gewählte oder hochgeladene, in dieser Reihenfolge
    let pick: ([String]) -> Void

    private static let page = 60, all = "*", history = ""
    @State private var place: String?
    @State private var search = ""
    @State private var shown = Self.page
    @State private var problem = ""
    @State private var loading = false

    private var spot: String { place ?? home ?? Self.history }
    private var files: [AssetRecord] {
        (video ? state.videos + state.mediaUploads.filter(StudioMaterial.isVideo) : state.images + state.uploads)
            .filter { video || CompareItem.comparable($0) && !StudioMaterial.isVideo($0) }.sorted { $0.createdAt > $1.createdAt }
    }

    private func folder(_ r: AssetRecord) -> String {
        guard let id = r.meta["studio_project"]?.stringValue, studio.projects.contains(where: { $0.id == id }) else { return Self.history }
        return id
    }

    var body: some View {
        let files = files, q = search.trimmingCharacters(in: .whitespaces).lowercased()
        let hits = files.filter { q.isEmpty ? spot == Self.all || folder($0) == spot
            : StudioMaterial.label($0).lowercased().contains(q) || $0.filename.lowercased().contains(q) }
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 6) {
                Picker("", selection: Binding(get: { spot }, set: { place = $0; shown = Self.page })) {
                    if let home { Text(t("Projektordner", "Project folder")).tag(home) }
                    Text(t("Verlauf (oberste Ebene)", "History (top level)")).tag(Self.history)
                    ForEach(studio.projects.filter { p in p.id != home && files.contains { folder($0) == p.id } }, id: \.id) { p in
                        Text(verbatim: "\(p.name) (\(files.filter { folder($0) == p.id }.count))").tag(p.id)
                    }
                    Text(t("Alle Ordner, neueste zuerst", "All folders, newest first")).tag(Self.all)
                }
                .labelsHidden().disabled(!q.isEmpty).help(t("Wo gesucht wird", "Where to look"))
                Button(loading ? t("Lädt …", "Loading …") : t("Hochladen …", "Upload …")) { upload() }.disabled(loading).fixedSize()
                    .help(t("In den Projektordner hochladen und gleich wählen", "Upload into the project folder and pick it right away"))
            }
            TextField(t("In allem suchen (Prompt, Dateiname) …", "Search everything (prompt, file name) …"), text: $search)
                .textFieldStyle(.roundedBorder).onChange(of: search) { _, _ in shown = Self.page }
            if !problem.isEmpty { Text(problem).font(.caption).foregroundStyle(.orange) }
            if hits.isEmpty {
                Text(!q.isEmpty ? t("Die Suche findet nichts Passendes.", "The search finds nothing suitable.")
                     : home != nil && spot == home ? t("Im Projektordner liegt noch nichts Passendes: oben einen anderen Ordner wählen, suchen oder hochladen.",
                                                       "There is nothing suitable in the project folder yet: pick another folder above, search or upload.")
                     : t("Hier liegt nichts Passendes.", "There is nothing suitable here."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            } else {
                let list = Array(hits.prefix(shown))
                ScrollView {
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 92), spacing: 6)], spacing: 6) {
                        ForEach(list) { r in
                            PickTile(assetID: r.id, symbol: video ? "film" : "photo", chosen: selected.contains(r.id), help: StudioMaterial.label(r)) {
                                pick([r.id])
                            } zoom: { large(hits, r.id) }
                        }
                    }
                    .padding(2)
                    if hits.count > shown {
                        Button(t("Weitere \(Self.page) laden", "Load \(Self.page) more")) { shown += Self.page }.padding(.vertical, 4)
                    }
                }
                .frame(maxHeight: list.count > 9 ? 320 : nil).fixedSize(horizontal: false, vertical: list.count <= 9)
            }
        }
        .padding(8)
        .overlay(RoundedRectangle(cornerRadius: 7).stroke(Color.secondary.opacity(0.3)))
    }

    private func large(_ hits: [AssetRecord], _ id: String) {
        let ids = hits.map(\.id), chosen = selected, pick = pick
        StageDesk.shared.show = .init(ids: { ids }, start: ids.firstIndex(of: id) ?? 0, chosen: { chosen },
                                      heading: { _, _ in video ? t("Video", "Video") : t("Bild", "Image") }, text: StudioMaterial.label,
                                      pickLabel: pickLabel, pick: { pick([$0]) }, closesOnPick: true)
    }

    private func upload() {
        guard room > 0 else {
            problem = t("Schon voll: erst eines entfernen.", "Already full: remove one first.")
            return
        }
        let title = video ? t("Video wählen", "Choose a video") : t("Bild wählen", "Choose an image")
        let urls = Array((video ? Panels.chooseVideo(title).map { [$0] } ?? [] : Panels.chooseImages(title, multiple: room > 1)).prefix(room))
        guard !urls.isEmpty else { return }
        (problem, loading) = ("", true)
        Task {
            var got: [String] = []
            for url in urls {
                do {
                    got.append(try await AssetStore.shared.addUpload(copying: url).id)
                } catch {
                    problem = error.localizedDescription
                }
            }
            if let home { await AssetStore.shared.tag(got, project: home) }
            await state.refresh()
            loading = false
            if !got.isEmpty { pick(got) }
        }
    }
}
