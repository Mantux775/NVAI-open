import SwiftUI

/// Papierkorb des Verlaufs (seit 1.15.0, wie Trash.tsx unter Windows; Nutzer 31.12.2026: „neben verlauf leeren noch ein knopf mit
/// dem mülleimer“): Gelöschtes liegt einen Tag bereit, Dateien (AssetTrash) und Charakterkarten (DeletedCardsView).
struct TrashView: View {
    /// Filter des Verlaufs: all, images, videos, audio
    let filter: String
    @Binding var cards: Int
    @EnvironmentObject private var state: AppState
    @ObservedObject private var playback = AudioPlayback.shared
    /// Rückfrage vor dem endgültigen Löschen
    @State private var sure: [AssetTrash.Item]?
    @State private var message = ""
    @State private var busy = false

    private var items: [AssetTrash.Item] {
        switch filter {
        case "images": return state.trash.filter { $0.record.kind == "image" }
        case "videos": return state.trash.filter { $0.record.kind == "video" }
        case "audio": return state.trash.filter { $0.record.kind == "audio" }
        default: return state.trash
        }
    }
    private var showsCards: Bool { filter == "all" || filter == "images" }

    var body: some View {
        VStack(spacing: 0) {
            head
            Divider()
            ScrollView {
                VStack(alignment: .leading, spacing: 10) {
                    if showsCards { DeletedCardsView(count: $cards) }
                    if items.isEmpty, cards == 0 || !showsCards {
                        Text(t("Der Papierkorb ist leer.", "The trash is empty.")).foregroundStyle(.secondary).frame(maxWidth: .infinity).padding(40)
                    }
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 210), spacing: 10)], spacing: 10) {
                        ForEach(items) { tile($0) }
                    }
                }
                .padding(12)
            }
        }
        .alert(t("Endgültig löschen?", "Delete for good?"), isPresented: Binding(get: { sure != nil }, set: { if !$0 { sure = nil } })) {
            Button(t("Ja, löschen", "Yes, delete"), role: .destructive) { empty(sure ?? []) }
            Button(t("Abbrechen", "Cancel"), role: .cancel) {}
        } message: {
            let n = sure?.count ?? 0, size = Self.size((sure ?? []).reduce(Int64(0)) { $0 + $1.bytes })
            Text(n == 1 ? t("Eine Datei (\(size)). Das lässt sich nicht rückgängig machen.", "One file (\(size)). This cannot be undone.")
                 : t("\(n) Dateien (\(size)). Das lässt sich nicht rückgängig machen.", "\(n) files (\(size)). This cannot be undone."))
        }
    }

    private var head: some View {
        HStack(spacing: 10) {
            Label(t("Papierkorb", "Trash"), systemImage: "trash").font(.headline)
            Text(message.isEmpty ? t("Gelöschtes bleibt einen Tag lang wiederherstellbar, danach ist es weg.",
                                     "What you delete can be restored for one day, after that it is gone.") : message)
                .font(.callout).foregroundStyle(message.isEmpty ? .secondary : .primary)
            Spacer()
            if !items.isEmpty {
                Button("↺ " + t("Alles wiederherstellen", "Restore everything")) { restore(items) }.disabled(busy)
                Button("\(t("Papierkorb leeren", "Empty trash")) (\(Self.size(items.reduce(Int64(0)) { $0 + $1.bytes })))", role: .destructive) { sure = items }.disabled(busy)
            }
        }
        .padding(.horizontal, 14).padding(.vertical, 8)
    }

    private func tile(_ i: AssetTrash.Item) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            preview(i).frame(maxWidth: .infinity).frame(height: 130)
                .background(Color.secondary.opacity(0.1)).clipShape(RoundedRectangle(cornerRadius: 6))
            Text(i.record.prompt.isEmpty ? i.record.filename : i.record.prompt).font(.caption).lineLimit(2, reservesSpace: true)
                .help(i.record.prompt.isEmpty ? i.record.filename : i.record.prompt)
            Text(verbatim: "\(Self.left(i.expiresAt)) · \(Self.size(i.bytes))").font(.caption2).foregroundStyle(.secondary)
            HStack(spacing: 6) {
                Button("↺ " + t("Wiederherstellen", "Restore")) { restore([i]) }.disabled(busy)
                Spacer(minLength: 0)
                Button { sure = [i] } label: { Image(systemName: "trash") }
                    .buttonStyle(.borderless).foregroundStyle(.red).disabled(busy)
                    .help(t("Endgültig löschen", "Delete for good")).accessibilityLabel(t("Endgültig löschen", "Delete for good"))
            }
            .controlSize(.small)
        }
        .padding(8)
        .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(Color.secondary.opacity(0.25)))
    }

    @ViewBuilder
    private func preview(_ i: AssetTrash.Item) -> some View {
        switch AssetStore.media(of: i.record) {
        case "video": VideoThumbnail(url: i.url, maxSide: 320)
        case "audio":
            Button { playback.toggle(i.id, url: i.url) } label: {
                Image(systemName: playback.playingID == i.id ? "stop.circle.fill" : "play.circle.fill").font(.system(size: 30))
            }
            .buttonStyle(.plain).help(playback.playingID == i.id ? t("Anhalten", "Stop") : t("Abspielen", "Play"))
        default:
            if let image = Thumbnails.image(at: i.url, maxSide: 320) { Image(nsImage: image).resizable().scaledToFit() }
            else { Text(t("Datei fehlt", "File missing")).font(.caption).foregroundStyle(.secondary) }
        }
    }

    private func restore(_ list: [AssetTrash.Item]) {
        run {
            let n = await AssetStore.shared.restoreTrash(list.map(\.id)).count
            return n == 1 ? t("Zurück im Verlauf.", "Back in the History.") : t("\(n) Dateien sind zurück im Verlauf.", "\(n) files are back in the History.")
        }
    }

    private func empty(_ list: [AssetTrash.Item]) {
        playback.stop()
        run {
            let gone = await AssetStore.shared.emptyTrash(list.map(\.id)), size = Self.size(gone.bytes)
            return gone.count == 1 ? t("Endgültig gelöscht, \(size) frei.", "Deleted for good, \(size) freed.")
                : t("\(gone.count) Dateien endgültig gelöscht, \(size) frei.", "\(gone.count) files deleted for good, \(size) freed.")
        }
    }

    private func run(_ work: @escaping () async -> String) {
        busy = true
        Task {
            message = await work()
            await state.refresh()
            busy = false
        }
    }

    static func size(_ bytes: Int64) -> String {
        let mb = Double(bytes) / 1_048_576
        if mb < 0.1 { return "\(Int((Double(bytes) / 1024).rounded(.up))) KB" }
        return mb >= 1024 ? "\(FlowFormat.num(mb / 1024, 1)) GB" : "\(FlowFormat.num(mb, mb < 10 ? 1 : 0)) MB"
    }

    static func left(_ until: Double) -> String {
        let s = until - Date().timeIntervalSince1970
        return s >= 5400 ? t("noch \(Int((s / 3600).rounded())) Std.", "\(Int((s / 3600).rounded())) h left")
            : t("noch \(max(1, Int((s / 60).rounded()))) Min.", "\(max(1, Int((s / 60).rounded()))) min left")
    }
}
