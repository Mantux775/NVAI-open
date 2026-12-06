import SwiftUI

/// Prüfbericht eines Projekts (StudioRepair): nach dem Import und über „Projekt prüfen …“. Jede behebbare Stelle mit
/// Häkchen (vorgewählt), Hinweise ohne Häkchen; „Reparieren“ wendet die gewählten in einem Schritt an (⌘Z holt alles
/// zurück). Wie ConformSheet aufgebaut.
struct RepairSheet: View {
    @ObservedObject var model: StudioModel
    @State private var checked: Set<String> = []

    private var items: [JSONValue] { model.repairIssues ?? [] }

    var body: some View {
        let fixable = items.filter { $0["can_fix"]?.boolValue == true }
        let hints = items.filter { $0["can_fix"]?.boolValue != true }
        VStack(alignment: .leading, spacing: 10) {
            Text(t("Projekt prüfen", "Check project")).font(.headline)
            Text(t("Diese Stellen rechnen auf diesem Mac nicht oder zeigen ins Leere, etwa nach dem Import eines Projekts aus NVAI-open für Windows.",
                   "These places do not compute on this Mac or point to nothing, for example after importing a project from NVAI-open for Windows."))
                .font(.caption).foregroundStyle(.secondary)
            ScrollView {
                VStack(alignment: .leading, spacing: 10) {
                    ForEach(fixable.indices, id: \.self) { i in
                        let item = fixable[i]
                        let id = item["id"]?.stringValue ?? ""
                        Toggle(isOn: Binding(get: { checked.contains(id) },
                                             set: { on in if on { checked.insert(id) } else { checked.remove(id) } })) {
                            entry(item)
                        }
                        .toggleStyle(.checkbox)
                    }
                    if !hints.isEmpty {
                        Text(t("Hinweise (nicht automatisch zu beheben)", "Notes (cannot be fixed automatically)"))
                            .font(.subheadline.weight(.semibold)).padding(.top, 4)
                        ForEach(hints.indices, id: \.self) { i in entry(hints[i]).padding(.leading, 20) }
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .frame(minHeight: 160, maxHeight: 400)
            HStack {
                Spacer()
                Button(t("So lassen", "Leave as is"), role: .cancel) { model.repairIssues = nil }
                Button(t("Reparieren (\(checked.count))", "Repair (\(checked.count))")) {
                    let ids = Array(checked)
                    model.repairIssues = nil
                    Task { await model.repair(ids) }
                }
                .buttonStyle(.borderedProminent).tint(.green)
                .disabled(checked.isEmpty)
                .keyboardShortcut(.defaultAction)
            }
        }
        .padding(16)
        .frame(width: 600)
        .onAppear {
            checked = Set(items.filter { $0["can_fix"]?.boolValue == true }.compactMap { $0["id"]?.stringValue })
        }
    }

    private func entry(_ item: JSONValue) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(item["title"]?.stringValue ?? "").font(.callout.weight(.medium))
            Text(item["problem"]?.stringValue ?? "").font(.caption)
            Text("→ " + (item["fix"]?.stringValue ?? "")).font(.caption).foregroundStyle(.secondary)
        }
    }
}
