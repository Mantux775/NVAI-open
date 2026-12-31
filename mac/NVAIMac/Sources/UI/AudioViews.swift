import AppKit
import AVFoundation
import SwiftUI

/// Spielt erzeugte Klänge ab (seit 0.4.7); immer nur einer zur Zeit.
@MainActor
final class AudioPlayback: ObservableObject {
    static let shared = AudioPlayback()

    @Published private(set) var playingID: String?
    private var player: AVAudioPlayer?
    private var timer: Timer?

    func toggle(_ asset: AssetRecord) {
        if playingID == asset.id {
            stop()
            return
        }
        stop()
        guard let p = try? AVAudioPlayer(contentsOf: AssetStore.shared.fileURL(asset.filename)) else { return }
        play(p, asset.id)
    }

    /// Eine Datei, die nicht im Verlauf steht (Papierkorb)
    func toggle(_ id: String, url: URL) {
        if playingID == id {
            stop()
            return
        }
        stop()
        guard let p = try? AVAudioPlayer(contentsOf: url) else { return }
        play(p, id)
    }

    /// Eine Aufnahme, die noch nicht abgelegt ist
    func toggle(_ id: String, data: Data) {
        if playingID == id {
            stop()
            return
        }
        stop()
        guard let p = try? AVAudioPlayer(data: data) else { return }
        play(p, id)
    }

    private func play(_ p: AVAudioPlayer, _ id: String) {
        player = p
        p.play()
        playingID = id
        // Ende erkennen ohne Delegate: einmal pro halbe Sekunde nachsehen.
        timer = Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { [weak self] _ in
            Task { @MainActor in
                guard let self, let player = self.player else { return }
                if !player.isPlaying { self.stop() }
            }
        }
    }

    func stop() {
        player?.stop()
        player = nil
        timer?.invalidate()
        timer = nil
        playingID = nil
    }
}

/// Eine Zeile mit Abspielknopf, Prompt und Angaben zu einem Klang.
struct AudioRow: View {
    let asset: AssetRecord
    @ObservedObject private var playback = AudioPlayback.shared

    private var details: String {
        let m = asset.meta
        var parts: [String] = []
        if let s = m["seconds"]?.doubleValue ?? (m["remote_server"] == nil ? nil : m["duration_s"]?.doubleValue) { parts.append("\(Int(s.rounded())) s") }
        if let d = VideoTools.computed(asset) { parts.append(t("gerechnet \(Int(d)) s", "took \(Int(d)) s")) }
        if let seed = m["seed"]?.intValue { parts.append("Seed \(seed)") }
        return parts.joined(separator: " · ")
    }

    var body: some View {
        HStack(alignment: .top, spacing: 10) {
            Button {
                playback.toggle(asset)
            } label: {
                Image(systemName: playback.playingID == asset.id ? "stop.circle.fill" : "play.circle.fill")
                    .font(.system(size: 26))
            }
            .buttonStyle(.plain)
            .help(playback.playingID == asset.id ? t("Anhalten", "Stop") : t("Abspielen", "Play"))
            VStack(alignment: .leading, spacing: 2) {
                Text(asset.prompt).lineLimit(2).font(.callout)
                Text(details).font(.caption).foregroundStyle(.secondary)
            }
            Spacer()
        }
        .padding(6)
        .background(RoundedRectangle(cornerRadius: 6).fill(Color.secondary.opacity(0.08)))
        .contentShape(Rectangle())
        .onTapGesture(count: 2) { AssetActions.openWithDefaultApp(asset) }
        .help(t("Doppelklick: mit der Standard-App öffnen · Rechtsklick: Speicherort öffnen",
                "Double-click: open with the default app · Right-click: show in Finder"))
        .contextMenu {
            Button(playback.playingID == asset.id ? t("Anhalten", "Stop") : t("Abspielen", "Play")) { playback.toggle(asset) }
            AssetMenuItems(asset: asset)
        }
    }
}

/// Stable Audio 3 unter „Modelle“: laden, Fortschritt, löschen.
struct AudioModelCard: View {
    @EnvironmentObject var state: AppState

    private var download: JobRecord? {
        state.jobs.first { $0.downloadModelID == AudioCatalog.id && !$0.isFinished }
    }
    private var lastError: String? {
        state.jobs.first { $0.downloadModelID == AudioCatalog.id }.flatMap { $0.status == "error" ? $0.error : nil }
    }

    var body: some View {
        GroupBox {
            VStack(alignment: .leading, spacing: 8) {
                HStack {
                    Text(AudioCatalog.name).font(.headline)
                    FitBadges(fit: MacFit.of(needGB: MacFit.audioNeedGB),
                              recommended: MacRecommendations.isRecommended(AudioCatalog.id))
                    EstimateBadge(id: AudioCatalog.id)
                    Spacer()
                    Text(state.audioInstalled ? t("geladen", "downloaded") : t("nicht geladen", "not downloaded"))
                        .foregroundStyle(state.audioInstalled ? .green : .secondary)
                }
                Text(AudioCatalog.description).font(.callout)
                Text("Download \(FlowFormat.num(AudioCatalog.downloadGB, 1)) GB · " + t("bis \(Int(AudioCatalog.maxSeconds)) s je Klang auf diesem Mac",
                                                                                       "up to \(Int(AudioCatalog.maxSeconds)) s per clip on this Mac"))
                    .font(.caption).foregroundStyle(.secondary)
                if let download {
                    DownloadProgressRow(download: download)
                } else if let lastError {
                    Text(lastError).font(.caption).foregroundStyle(.red)
                }
                HStack {
                    if !state.audioInstalled {
                        Button(t("Herunterladen", "Download")) {
                            Task { _ = await JobQueue.shared.submitAudioDownload() }
                        }
                        .disabled(download != nil)
                    } else {
                        Button(t("Löschen", "Delete"), role: .destructive) {
                            Task {
                                await AudioEngine.shared.unload()
                                AudioCatalog.delete()
                                state.refreshModels()
                            }
                        }
                    }
                }
            }
            .padding(6)
        }
    }
}
