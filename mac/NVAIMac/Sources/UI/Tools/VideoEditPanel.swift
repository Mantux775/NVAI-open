import SwiftUI

/// „Im Video tauschen“ (wie components/VideoEdit.tsx unter Windows): das Aussehen ändern, die Haltung ändern oder eine Bewegung auf
/// eine andere Person übertragen. Rechnet auf der Remote-GPU mit FLUX 3 und LTX-2.5; das Original bleibt.
struct VideoEditPanel<Slot: View>: View {
    @EnvironmentObject private var state: AppState
    @ObservedObject private var center = RemoteCenter.shared
    let asset: AssetRecord
    let initial: VideoTools.Edit
    /// gewählte Person; sie kommt von außen, damit auch Ziehen aus dem Material zählt
    let person: String?
    let busy: Bool
    /// Änderungen merken (Studio); im Textfeld erst beim Verlassen
    var draft: (VideoTools.Edit) -> Void = { _ in }
    let run: (VideoTools.Edit) -> Void
    @ViewBuilder let slot: Slot
    @State private var edit = VideoTools.Edit()
    @State private var clip = VideoTools.Clip()
    @State private var shown = false
    @FocusState private var typing: Bool

    private var now: VideoTools.Edit {
        var e = edit
        e.person = person
        return e
    }

    private func change(_ body: (inout VideoTools.Edit) -> Void) {
        body(&edit)
        draft(now)
    }

    var body: some View {
        let x = VideoTools.place(), e = now, long = VideoTools.tooFast(clip) ?? VideoTools.tooLong(e.mode, clip)
        VStack(alignment: .leading, spacing: 8) {
            FlowWrap(spacing: 6) {
                ForEach(VideoTools.EditMode.allCases) { m in FlowToggle(label: m.label, on: edit.mode == m, help: m.hint) { change { $0.mode = m } } }
            }
            Text(edit.mode.hint).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            if edit.mode == .motion {
                slot
                Toggle(t("Person zuerst in die erste Pose stellen (FLUX 3)", "Place the person in the first pose first (FLUX 3)"),
                       isOn: Binding(get: { edit.matchPose }, set: { on in change { $0.matchPose = on } }))
            } else {
                let pose = edit.mode == .poseEdit
                VStack(alignment: .leading, spacing: 3) {
                    Text(pose ? t("Welche Haltung? (ein englischer Satz)", "Which posture? (one English sentence)") : t("Was ändert sich? (ein englischer Satz)", "What changes? (one English sentence)"))
                        .font(.caption).foregroundStyle(.secondary)
                    TextField("", text: Binding(get: { edit.instruction }, set: { edit.instruction = String($0.prefix(1000)) }),
                              prompt: Text(pose ? t("z. B. she raises her right hand and waves", "e.g. she raises her right hand and waves")
                                           : t("z. B. the man wears a bright yellow hooded raincoat", "e.g. the man wears a bright yellow hooded raincoat")), axis: .vertical)
                        .lineLimit(2...6).textFieldStyle(.roundedBorder).focused($typing)
                        .onChange(of: typing) { _, on in if !on { draft(now) } }
                }
            }
            Toggle(t("Ton des Originals behalten (die Lippen folgen ihm)", "Keep the original sound (the lips follow it)"),
                   isOn: Binding(get: { edit.keepAudio }, set: { on in change { $0.keepAudio = on } }))
            ToolNeeds(place: x, what: t("Im Video tauschen", "Swapping in a video"), why: t("für „Im Video tauschen“", "for \"Swap in the video\""),
                      needs: edit.needsFlux ? [.ltx, .flux] : [.ltx], pose: edit.needsPose)
            if let long { Text(long).font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true) }
            HStack(alignment: .firstTextBaseline, spacing: 10) {
                Button("⇄ " + edit.mode.label) {
                    typing = false
                    draft(e)
                    run(e)
                }
                .buttonStyle(.borderedProminent).tint(.green)
                .disabled(busy || long != nil || !e.complete || x.map { !e.ready($0) } ?? true)
                let eta = x.flatMap { VideoTools.swapSeconds(e, clip, $0) }
                Text([FlowFormat.eta(eta), x.map { RemoteText.at($0.server) } ?? "", t("neues Ergebnis, das Original bleibt", "a new result; the original stays")].filter { !$0.isEmpty }.joined(separator: " · "))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
        }
        .onAppear {
            guard !shown else { return }
            shown = true
            edit = initial
        }
        .task(id: asset.id) { clip = await VideoTools.clip(asset) }
    }
}
