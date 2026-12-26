import SwiftUI

/// Werkzeuge unter einem Ergebnis im Reiter „Generieren“: Produktdruck, im Video tauschen, welches Gesicht gemeint ist (wie die Kästen
/// unter „Weiter mit diesem Video“ in panels/Generate.tsx). Offen ist immer nur eines; die Angaben bleiben, solange die App läuft.
@MainActor
final class ResultTools: ObservableObject {
    enum Tool { case print, swap, face }

    @Published var open: Tool?
    @Published private(set) var form = VideoTools.Print()
    @Published var edits: [String: VideoTools.Edit] = [:]
    /// Person, die eine Bewegung übernimmt
    @Published var person: String?
    /// Wessen Gesicht und welches im Bild
    @Published var who: String?
    @Published var left: Int?
    @Published var counting = false
    /// Selbst gewählte Vorlage: Ein Packshot gilt für mehrere Takes
    private var own = false

    func toggle(_ t: Tool) { open = open == t ? nil : t }

    /// Vorlage: die eines schon wiederhergestellten Videos, sonst eine selbst gewählte, die letzte Referenz, das Startbild des Auftrags.
    /// `given`: die Angaben des Auftrags hinter dem Video
    func print(_ a: AssetRecord, _ given: [String: JSONValue]) {
        if open == .print { open = nil; return }
        func known(_ id: String?) -> String? { id.flatMap { AssetSnapshot.shared.get($0)?.id } }
        let done = a.meta["text_restore"], prior = done == nil ? nil : known(a.meta["reference_asset_id"]?.stringValue)
        if prior != nil || !own || known(form.reference) == nil {
            own = false
            form.reference = prior ?? (given["reference_asset_ids"]?.arrayValue ?? []).compactMap { known($0.stringValue) }.last ?? known(given["image_asset_id"]?.stringValue)
            form.mask = prior == nil ? nil : known(a.meta["mask_asset_id"]?.stringValue)
        }
        form.boxes = VideoTools.Print.boxes(done?["search_boxes"])
        form.replace = VideoTools.Print.replace(done?["replace"])
        form.soften = done?["soften"]?.doubleValue ?? 1
        open = .print
    }

    func change(_ f: VideoTools.Print) { form = f }

    func reference(_ id: String?) {
        own = id != nil
        form.reference = id
        form.mask = nil  // eine Maske gilt nur für ihre Vorlage
    }
}

/// Das offene Werkzeug unter den nächsten Schritten
struct ResultToolView: View {
    @ObservedObject var tools: ResultTools
    let asset: AssetRecord
    let people: [FacePhoto.Person]
    let busy: Bool
    let eta: String
    let print: (VideoTools.Print) -> Void
    let swap: (VideoTools.Edit) -> Void
    let face: (String?, Int?) -> Void

    var body: some View {
        if let tool = tools.open {
            VStack(alignment: .leading, spacing: 8) { panel(tool) }
                .padding(10)
                .frame(maxWidth: .infinity, alignment: .leading)
                .overlay { RoundedRectangle(cornerRadius: 8).strokeBorder(Color.secondary.opacity(0.35)) }
                .id("\(tool) \(asset.id)")
                .revealed()
        }
    }

    @ViewBuilder private func panel(_ tool: ResultTools.Tool) -> some View {
        switch tool {
        case .print:
            PrintRestorePanel(asset: asset, form: tools.form, info: ScenePrint.last(asset), folder: nil, busy: busy, change: tools.change) {
                print(tools.form)
            } slot: {
                ReferencePick(label: t("Vorlage (scharfes Bild derselben Produktseite)", "Reference (sharp picture of the same product side)"),
                              asset: tools.form.reference, pick: tools.reference)
            }
        case .swap:
            VideoEditPanel(asset: asset, initial: tools.edits[asset.id] ?? .init(), person: tools.person, busy: busy, draft: { tools.edits[asset.id] = $0 }, run: swap) {
                PersonPick(home: nil, person: tools.person) { tools.person = $0 }
            }
        case .face:
            FaceChoiceView(people: people.count > 1 ? people : [], chosen: tools.who, pick: { tools.who = $0 }, left: tools.left) { tools.left = $0 }
            HStack(alignment: .firstTextBaseline, spacing: 10) {
                Button("☺ " + t("Gesicht nachrechnen", "Recompute face")) { face(tools.who, tools.left) }
                    .buttonStyle(.borderedProminent).tint(.green)
                    .disabled(busy || tools.who == nil || (people.count > 1 && tools.left == nil))
                Text(eta).font(.caption).foregroundStyle(.secondary)
            }
        }
    }
}

/// Ein Bild oder Video für ein Werkzeug: Miniatur, darunter die Auswahl aus Verlauf und Projektordnern oder eine eigene Datei
struct ReferencePick: View {
    let label: String
    var video = false
    var home: String?
    let asset: String?
    let pick: (String?) -> Void
    @State private var open = false

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(label).font(.caption).foregroundStyle(.secondary)
            if let asset {
                HStack(spacing: 8) {
                    StudioThumb(assetID: asset, symbol: video ? "film" : "photo").frame(width: 112, height: 63).clipShape(RoundedRectangle(cornerRadius: 5))
                    Button(open ? t("Auswahl schließen", "Close the selection") : t("Auswählen oder hochladen …", "Choose or upload …")) { open.toggle() }
                    Button(t("Entfernen", "Remove")) { pick(nil) }
                }
            }
            if asset == nil || open {
                FolderPick(home: home, video: video, selected: asset.map { [$0] } ?? []) { ids in
                    guard let id = ids.last else { return }
                    open = false
                    pick(id)
                }
                .id(video)
            }
        }
    }
}
