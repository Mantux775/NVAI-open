import AVKit
import SwiftUI

/// Was die Großansicht gerade zeigt; ein eigenes Objekt, damit die Tasten immer den heutigen Stand treffen
@MainActor
final class StageModel: ObservableObject {
    let show: StageDesk.Show
    @Published private(set) var index: Int
    @Published private(set) var player: AVPlayer?
    @Published private(set) var image: NSImage?
    @Published private(set) var missing = false
    private var loaded = ""
    private var end: NSObjectProtocol?

    init(_ show: StageDesk.Show) {
        self.show = show
        index = max(0, min(show.start, show.ids().count - 1))
    }

    var ids: [String] { show.ids() }
    var current: String? { ids.indices.contains(index) ? ids[index] : nil }
    var isChosen: Bool { current.map(show.chosen().contains) ?? false }
    var canPick: Bool { show.pick != nil && current != nil && (!isChosen || show.unconfirmed()) }

    func load() {
        guard let id = current, id != loaded else { return }
        stop()
        loaded = id
        (image, missing) = (nil, false)
        guard let r = AssetSnapshot.shared.get(id) else { missing = true; return }
        let url = AssetStore.shared.fileURL(r.filename)
        guard FileManager.default.fileExists(atPath: url.path) else { missing = true; return }
        guard StudioMaterial.isVideo(r) || StudioMaterial.isAudio(r) else {
            Task { [weak self] in
                let picture = await Task.detached { NSImage(contentsOf: url) }.value
                guard let self, self.loaded == id else { return }
                (self.image, self.missing) = (picture, picture == nil)
            }
            return
        }
        // Es spielt immer nur eins, in Schleife und mit Ton
        let p = AVPlayer(url: url)
        p.actionAtItemEnd = .none
        end = NotificationCenter.default.addObserver(forName: .AVPlayerItemDidPlayToEndTime, object: p.currentItem, queue: .main) { [weak p] _ in
            p?.seek(to: .zero, toleranceBefore: .zero, toleranceAfter: .zero)
        }
        player = p
        p.play()
    }

    func stop() {
        player?.pause()
        player = nil
        if let end { NotificationCenter.default.removeObserver(end) }
        end = nil
    }

    func step(_ d: Int) {
        let to = index + d
        guard ids.indices.contains(to) else { return }
        index = to
        load()
    }

    func pick() {
        guard canPick, let id = current else { return }
        show.pick?(id)
        if show.closesOnPick { StageDesk.shared.close() } else { objectWillChange.send() }
    }

    func key(_ e: NSEvent) -> Bool {
        switch e.keyCode {
        case 53: StageDesk.shared.close()
        case 123: step(-1)
        case 124: step(1)
        case 36, 76: pick()
        case 49:
            guard let player else { return false }
            if player.timeControlStatus == .paused { player.play() } else { player.pause() }
        default: return false
        }
        return true
    }
}

/// Takes, Startbild und Varianten oder Bilder einer Auswahl groß ansehen: blättern mit ← →, wählen mit Eingabe, schließen mit Esc
/// oder Klick daneben; Videos laufen mit Ton in Schleife, die Leertaste hält an.
struct StageView: View {
    @StateObject private var m: StageModel
    /// Zeichnet neu, wenn sich am Projekt etwas ändert (gewählter Take, neue Prüfung)
    @ObservedObject private var studio = StudioModel.shared

    init(show: StageDesk.Show) { _m = StateObject(wrappedValue: StageModel(show)) }

    var body: some View {
        let ids = m.ids, id = m.current, chosen = m.isChosen, waits = chosen && m.show.unconfirmed()
        ZStack {
            StageBackdrop { StageDesk.shared.close() }
            VStack(spacing: 10) {
                picture.frame(maxWidth: .infinity, maxHeight: .infinity)
                VStack(spacing: 6) {
                    HStack(spacing: 6) {
                        Text(m.show.heading(m.index, chosen)).font(.headline)
                        if ids.count > 1 { Text(verbatim: "· \(m.index + 1)/\(ids.count)").foregroundStyle(.secondary).monospacedDigit() }
                        if chosen && !waits { FlowChip(text: t("gewählt", "chosen"), tone: .ok) }
                    }
                    if let r = id.flatMap(AssetSnapshot.shared.get) {
                        let text = m.show.text(r)
                        if !text.isEmpty && !(StudioMaterial.isAudio(r) && text == r.prompt) {
                            ScrollView { Text(text).font(.caption).foregroundStyle(.secondary).textSelection(.enabled).multilineTextAlignment(.center) }
                                .frame(maxWidth: 900, maxHeight: 48).fixedSize(horizontal: false, vertical: true)
                        }
                    }
                    ForEach(Array((id.map(m.show.lines) ?? []).enumerated()), id: \.offset) { _, line in
                        Text(verbatim: (line.warn ? "⚠ " : "ⓘ ") + line.text).font(.caption).foregroundStyle(line.warn ? .orange : .secondary)
                    }
                    HStack(spacing: 8) {
                        if ids.count > 1 {
                            Button("←") { m.step(-1) }.disabled(m.index == 0).help(t("Vorheriges (Pfeil links)", "Previous (left arrow)"))
                        }
                        if m.show.pick != nil {
                            Button(m.canPick ? m.show.pickLabel : t("Gewählt", "Chosen")) { m.pick() }
                                .disabled(!m.canPick).help(m.show.pickLabel + " " + t("(Eingabe)", "(Enter)"))
                        }
                        if ids.count > 1 {
                            Button("→") { m.step(1) }.disabled(m.index >= ids.count - 1).help(t("Nächstes (Pfeil rechts)", "Next (right arrow)"))
                        }
                        Button(t("Schließen (Esc)", "Close (Esc)")) { StageDesk.shared.close() }
                    }
                }
                .padding(.horizontal, 18).padding(.vertical, 10)
                .background(Color(white: 0.13), in: RoundedRectangle(cornerRadius: 10))
            }
            .padding(16)
        }
        .environment(\.colorScheme, .dark)
        .modifier(StageKeys { m.key($0) })
        .onAppear { m.load() }
        .onDisappear { m.stop() }
        .onChange(of: ids) { _, now in if now.isEmpty { StageDesk.shared.close() } else { m.load() } }
    }

    @ViewBuilder private var picture: some View {
        if m.missing {
            Text(t("Die Datei fehlt (gelöscht?).", "The file is missing (deleted?).")).foregroundStyle(.orange)
        } else if let player = m.player, let r = m.current.flatMap(AssetSnapshot.shared.get) {
            if StudioMaterial.isAudio(r) {
                VStack(spacing: 22) {
                    // Der gesprochene Satz groß über dem Player (seit 1.12.4), bei Musik und Geräuschen ihr Prompt
                    if r.prompt.isEmpty {
                        Text(verbatim: "♪").font(.system(size: 64)).foregroundStyle(.secondary)
                    } else {
                        ScrollView {
                            Text(r.prompt).font(r.prompt.count > 240 ? .title3 : .title).multilineTextAlignment(.center).textSelection(.enabled)
                                .frame(maxWidth: 780).frame(maxWidth: .infinity)
                        }
                        .frame(maxHeight: 320).fixedSize(horizontal: false, vertical: true)
                    }
                    VideoPlayer(player: player).frame(width: 520, height: 46)
                }
            } else {
                VideoPlayer(player: player)
            }
        } else if let image = m.image, let rep = image.representations.first {
            Image(nsImage: image).resizable().interpolation(.high).aspectRatio(contentMode: .fit)
                .frame(maxWidth: CGFloat(max(1, rep.pixelsWide)), maxHeight: CGFloat(max(1, rep.pixelsHigh)))
                .contentShape(Rectangle()).onTapGesture {}  // ein Klick aufs Bild schließt nicht
        } else {
            ProgressView()
        }
    }
}
