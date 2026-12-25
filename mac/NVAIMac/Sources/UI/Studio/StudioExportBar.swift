import SwiftUI

/// Laufender Export in der Werkzeugleiste des Studios (seit 1.11.0, wie ExportProgress.tsx unter Windows; Nutzer 24.12.2026:
/// „ladebalken mit status wäre vielleicht cool für längere exports“): Balken, Prozent, Restzeit aus dem bisherigen Tempo, was
/// gerade geschieht, und Abbrechen mit Rückfrage. Vorher stand dort nur „45 % · Video“.
struct StudioExportBar: View {
    /// Wie viel dasteht: alles, Prozent mit Restzeit oder nur Prozent
    enum Size { case full, time, small }

    let job: JobRecord
    let size: Size
    let onError: (String) -> Void
    @ObservedObject private var flow = FlowJobs.shared
    @State private var ask = false

    var body: some View {
        EverySecond(on: job.status == "running") { now in
            let pct = Int((job.progress * 100).rounded())
            let time = job.progress < 0.99 ? FlowFormat.left(flow.remaining(job, now: now)) : ""
            let numbers = ["\(pct) %", size == .small ? "" : time].filter { !$0.isEmpty }.joined(separator: " · ")
            HStack(spacing: 6) {
                HStack(spacing: 0) {
                    Text(verbatim: numbers).fixedSize().layoutPriority(1)
                    if size == .full && !job.stage.isEmpty {
                        Text(verbatim: " · " + job.stage).foregroundStyle(.secondary).lineLimit(1).truncationMode(.tail)
                    }
                }
                .font(.callout.monospacedDigit())
                .frame(maxWidth: size == .small ? 60 : 300, alignment: .leading)
                .accessibilityElement(children: .ignore)
                .accessibilityLabel("Export")
                .accessibilityValue(numbers)
                Button(action: cancel) {
                    Text(ask ? t("Wirklich abbrechen?", "Really cancel?") : size == .full ? t("✕ Abbrechen", "✕ Cancel") : "✕")
                }
                .controlSize(.small)
                .foregroundStyle(ask ? Color.red : Color.primary)
                .help(t("Den laufenden Export abbrechen; die halbe Datei wird gelöscht", "Cancel the running export; the unfinished file is deleted"))
            }
            .padding(.leading, 8).padding(.trailing, 3).padding(.vertical, 2)
            .background(alignment: .leading) {
                // Der Balken ist die Pille selbst
                GeometryReader { g in
                    ZStack(alignment: .leading) {
                        Color.green.opacity(0.10)
                        Color.green.opacity(0.28).frame(width: g.size.width * max(0, min(1, job.progress)))
                    }
                }
                .clipShape(Capsule())
                .animation(.linear(duration: 0.4), value: job.progress)
            }
            .overlay(Capsule().stroke(Color.green.opacity(0.35)))
            .fixedSize()
            .help([numbers, time, job.stage].filter { !$0.isEmpty }.reduce(into: [String]()) { if !$0.contains($1) { $0.append($1) } }.joined(separator: " · "))
        }
    }

    private func cancel() {
        guard ask else {
            ask = true
            DispatchQueue.main.asyncAfter(deadline: .now() + 4) { ask = false }
            return
        }
        ask = false
        Task {
            do { _ = try await JobQueue.shared.cancel(job.id) } catch { onError(error.localizedDescription) }
        }
    }
}
