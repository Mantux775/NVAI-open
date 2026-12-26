import SwiftUI

/// Eine Aufgabe, die dieser Mac nicht rechnet, und kein Server ist angemeldet: sagen, was fehlt, und hinführen
struct NoServerNote: View {
    @EnvironmentObject private var state: AppState
    let what: String

    var body: some View {
        SceneNote(text: t("\(what) braucht eine NVIDIA-Karte. Melde dafür unter „Modelle“ → „Remote-GPU“ einen Server an.",
                          "\(what) needs an NVIDIA card. Register a server for it under “Models” → “Remote GPU”."), tone: .info) {
            Button(t("Remote-GPU anmelden …", "Register a remote GPU …")) {
                state.selectedTab = "models"
                RemoteCenter.shared.openSection += 1
            }
            .controlSize(.small)
        }
    }
}

/// LTX-2.5 liegt auf dem Server, aber Union-Control und SDPose fehlen dort noch: nachladen, es kommt nur, was fehlt
struct PoseNeed: View {
    @EnvironmentObject private var state: AppState
    let model: FlowModel

    private var job: JobRecord? {
        guard let place = model.remote else { return nil }
        return state.jobs.first { !$0.isFinished && $0.remoteDownload == RemoteDownloadRequest(server: place.id, model: model.id) }
    }

    var body: some View {
        SceneNote(text: t("Dafür fehlen Union-Control und SDPose (2,7 GB): LTX-2.5 unter „Modelle“ erneut laden, es holt nur, was fehlt.",
                          "Union-Control and SDPose are missing for this (2.7 GB): download LTX-2.5 again under “Models”; it only fetches what is missing."), tone: .warn) {
            if let job {
                HStack(spacing: 8) {
                    ProgressView(value: job.status == "queued" ? 0 : job.progress).tint(.green).frame(maxWidth: 150)
                    Text(verbatim: "\(Int((job.progress * 100).rounded())) %").font(.caption).foregroundStyle(.secondary).monospacedDigit()
                }
            } else {
                Button(t("Laden …", "Download …")) { Task { _ = await FlowCatalog.download(model); await state.refresh() } }.controlSize(.small)
            }
        }
    }
}

/// Fehlende Modelle für ein Werkzeug, an Ort und Stelle zu laden; leer, wenn alles da ist
struct ToolNeeds: View {
    let place: VideoTools.Place?
    let what: String
    let why: String
    var needs: [VideoTools.Need] = []
    var pose = false

    private func there(_ n: VideoTools.Need, _ x: VideoTools.Place) -> Bool {
        switch n {
        case .ltx: return x.ltx != nil
        case .flux: return x.flux != nil
        case .upscaler: return x.upscaler != nil
        }
    }

    var body: some View {
        if let place {
            ForEach(needs.filter { !there($0, place) }, id: \.self) { n in
                if let m = VideoTools.missing(n, on: place.server) { ModelNeedView(model: m, why: why, compact: true) }
            }
            if pose, !place.pose, let m = place.ltx { PoseNeed(model: m) }
        } else {
            NoServerNote(what: what)
        }
    }
}
