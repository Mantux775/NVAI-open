import SwiftUI

/// Remote-GPU → „Modelle und Speicher“ (seit 1.12.0, unter Windows components/RemoteModels.tsx): die Platte des Servers, was darauf
/// wie viel belegt, und Modelle laden, die zu seiner Karte passen. Gilt auch, während dieser Mac rechnet.
struct RemoteModelsPane: View {
    let row: RemoteCenter.Row
    @EnvironmentObject private var state: AppState
    @ObservedObject private var center = RemoteCenter.shared
    @State private var disk: RemoteModels.Storage?
    @State private var busy = false
    @State private var error: String?
    @State private var done: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            RemoteErrorText(text: row.asleep ? nil : error)
            if let a = row.server.asleep {
                Text(asleep(a)).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            } else if let disk {
                RemoteDiskView(disk: disk, server: row.server, busy: busy, reload: { Task { await load() } }, remove: remove)
            } else if error == nil {
                HStack { ProgressView().controlSize(.small); Text(t("Liest den Speicher des Servers …", "Reading the server’s storage …")).foregroundStyle(.secondary) }
            } else if !busy {
                Button(t("Noch einmal versuchen", "Try again")) { Task { await load() } }
            }
            if let done { Text(done).font(.callout) }
            Divider()
            RemoteLoader(row: row, free: disk?.freeGB ?? row.server.diskFreeGB ?? 0)
        }
        .task(id: "\(center.modelsVersion) \(row.asleep)") { if !row.asleep { await load() } }
    }

    private func asleep(_ a: RemoteServer.Asleep) -> String {
        let names = RemoteModels.shared.ready(row.id).map(\.name).sorted()
        let list = names.isEmpty ? "" : " " + t("Dort liegen: ", "On it: ") + names.joined(separator: ", ") + "."
        return RemoteModels.asleep(a) + list
    }

    private func load() async {
        guard !busy else { return }
        busy = true
        do {
            disk = try await RemoteModels.shared.storage(row.id)
            error = nil
        } catch is CancellationError {} catch { self.error = RemoteText.message(error) }
        busy = false
    }

    private func remove(_ work: @escaping () async throws -> Double) {
        error = nil
        done = nil
        Task { @MainActor in
            do {
                let freed = try await work()
                done = t("\(RemoteDiskView.gb(freed)) auf dem Server frei gemacht.", "Freed \(RemoteDiskView.gb(freed)) on the server.")
                await load()
            } catch { self.error = RemoteText.message(error) }
        }
    }
}

// MARK: - Speicher

/// Balken der ganzen Platte, darunter was wie viel belegt, das Größte zuerst
struct RemoteDiskView: View {
    let disk: RemoteModels.Storage
    let server: RemoteServer
    let busy: Bool
    let reload: () -> Void
    let remove: (@escaping () async throws -> Double) -> Void

    @State private var ask: String?
    @State private var showShared = false
    @State private var showLoose = false

    static func gb(_ n: Double) -> String {
        n > 0 && n < 0.05 ? t("unter 0,1 GB", "under 0.1 GB") : FlowFormat.num(n, n < 10 ? 1 : 0) + " GB"
    }

    private struct Part: Identifiable { var id: String; var name: String; var gb: Double; var color: Color }

    private var parts: [Part] { [
        Part(id: "models", name: t("Modelle", "Models"), gb: disk.modelsGB, color: .teal),
        Part(id: "program", name: t("Programme von NVAI-open", "NVAI-open’s programs"), gb: disk.programGB, color: .indigo),
        Part(id: "rest", name: t("Übriges auf dem Server", "Everything else on the server"), gb: disk.restGB, color: .gray),
    ] }

    var body: some View {
        VStack(alignment: .leading, spacing: 9) {
            HStack {
                Text(t("\(Self.gb(disk.freeGB)) frei von \(Self.gb(disk.totalGB))", "\(Self.gb(disk.freeGB)) free of \(Self.gb(disk.totalGB))")).fontWeight(.semibold)
                Spacer()
                Button(busy ? t("Liest …", "Reading …") : t("Neu lesen", "Read again"), action: reload).disabled(busy)
            }
            bar
            legend
            if disk.models.isEmpty {
                Text(t("Noch liegt kein fertiges Modell auf dem Server.", "There is no complete model on the server yet.")).foregroundStyle(.secondary)
            }
            ForEach(disk.models) { m in
                line(m.id, m.name, m.sharedGB > 0 ? t("dazu \(Self.gb(m.sharedGB)) gemeinsam mit anderen", "plus \(Self.gb(m.sharedGB)) shared with others") : "", m.gb) {
                    try await RemoteRoutes.delete(server.id, m.id)
                }
            }
            if !disk.shared.isEmpty {
                DisclosureGroup(t("Gemeinsam genutzte Dateien: \(Self.gb(disk.shared.reduce(0) { $0 + $1.gb }))", "Shared files: \(Self.gb(disk.shared.reduce(0) { $0 + $1.gb }))"), isExpanded: $showShared) {
                    VStack(spacing: 5) {
                        ForEach(disk.shared) { f in
                            line(f.path, (f.path as NSString).lastPathComponent, t("für \(f.usedBy.joined(separator: ", "))", "for \(f.usedBy.joined(separator: ", "))"), f.gb, nil)
                        }
                    }
                    .padding(.top, 5)
                }
            }
            if !disk.loose.isEmpty {
                DisclosureGroup(t("Ohne fertiges Modell: \(Self.gb(disk.loose.reduce(0) { $0 + $1.gb }))", "Without a complete model: \(Self.gb(disk.loose.reduce(0) { $0 + $1.gb }))"), isExpanded: $showLoose) {
                    VStack(alignment: .leading, spacing: 5) {
                        Text(t("Abgebrochene Downloads und Dateien, die kein Modell aus der Liste braucht. Laden setzt Angefangenes fort.",
                               "Cancelled downloads and files that no model of the list needs. Downloading continues what was started."))
                            .font(.caption).foregroundStyle(.secondary)
                        ForEach(disk.loose) { f in
                            line(f.path, (f.path as NSString).lastPathComponent, looseNote(f), f.gb, f.loading ? nil : { try await RemoteModels.shared.dropLoose(server.id, [f.path]) })
                        }
                    }
                    .padding(.top, 5)
                }
            }
        }
    }

    private func looseNote(_ f: RemoteModels.Storage.Loose) -> String {
        [f.loading ? t("wird gerade geladen", "downloading right now") : f.partial ? t("angefangen", "started") : "",
         f.usedBy.isEmpty ? "" : t("gehört zu \(f.usedBy.joined(separator: ", "))", "belongs to \(f.usedBy.joined(separator: ", "))")].filter { !$0.isEmpty }.joined(separator: " · ")
    }

    private var bar: some View {
        GeometryReader { g in
            HStack(spacing: 0) {
                ForEach(parts) { p in
                    Rectangle().fill(p.color).frame(width: max(0, g.size.width * p.gb / max(1, disk.totalGB))).help("\(p.name): \(Self.gb(p.gb))")
                }
                Rectangle().fill(Color.secondary.opacity(0.18))
            }
        }
        .frame(height: 14)
        .clipShape(RoundedRectangle(cornerRadius: 4))
        .accessibilityElement()
        .accessibilityLabel(parts.map { "\($0.name): \(Self.gb($0.gb))" }.joined(separator: ", ") + t(", frei: \(Self.gb(disk.freeGB))", ", free: \(Self.gb(disk.freeGB))"))
    }

    private var legend: some View {
        HStack(spacing: 14) {
            ForEach(parts) { p in
                HStack(spacing: 5) { RoundedRectangle(cornerRadius: 2).fill(p.color).frame(width: 9, height: 9); Text(p.name); Text(Self.gb(p.gb)).bold() }
            }
            HStack(spacing: 5) { RoundedRectangle(cornerRadius: 2).fill(Color.secondary.opacity(0.3)).frame(width: 9, height: 9); Text(t("frei", "free")); Text(Self.gb(disk.freeGB)).bold() }
        }
        .font(.caption)
    }

    private func line(_ id: String, _ name: String, _ note: String, _ size: Double, _ work: (() async throws -> Double)?) -> some View {
        HStack(spacing: 10) {
            VStack(alignment: .leading, spacing: 1) {
                Text(name).lineLimit(1).truncationMode(.middle)
                if !note.isEmpty { Text(note).font(.caption).foregroundStyle(.secondary).lineLimit(1).truncationMode(.tail) }
            }
            .help(name)
            Spacer(minLength: 8)
            Capsule().fill(Color.secondary.opacity(0.15)).frame(width: 110, height: 6)
                .overlay(alignment: .leading) { Capsule().fill(Color.teal).frame(width: max(2, 110 * min(1, size / max(1, disk.totalGB))), height: 6) }
            Text(Self.gb(size)).monospacedDigit().lineLimit(1).fixedSize().frame(width: 92, alignment: .trailing)
            Group {
                if let work {
                    if ask == id {
                        HStack(spacing: 6) {
                            Button(t("Löschen", "Delete"), role: .destructive) { ask = nil; remove(work) }
                            Button(t("Nein", "No")) { ask = nil }
                        }
                    } else {
                        Button(t("Löschen …", "Delete …")) { ask = id }.buttonStyle(.borderless)
                    }
                }
            }
            .controlSize(.small)
            .frame(width: 130, alignment: .trailing)
        }
        .font(.callout)
    }
}

// MARK: - Laden

struct RemoteLoader: View {
    let row: RemoteCenter.Row
    let free: Double
    @ObservedObject private var center = RemoteCenter.shared
    @State private var filter = "rec"
    @State private var query = ""

    private static let filters: [(id: String, de: String, en: String)] = [
        ("rec", "Empfohlen", "Recommended"), ("video", "Video", "Video"), ("image", "Bild", "Image"), ("audio", "Ton", "Sound"),
        ("lora", "LoRA", "LoRA"), ("more", "Weitere", "More"),
    ]

    private struct Entry: Identifiable { var model: RemoteKit.Model; var what: [String]; var choice: RemoteKit.Choice?; var id: String { model.id } }

    /// Je Aufgabe das Modell für die Karte dieses Servers; zwei Aufgaben mit demselben Modell stehen in einer Zeile
    private var best: [Entry] {
        guard let kit = RemoteKit.shared, let plan = kit.plan(for: row.server.card) else { return [] }
        var out: [Entry] = []
        for x in plan.tasks {
            guard let c = x.models.first(where: \.recommended) ?? x.models.first, let m = kit.model(c.id) else { continue }
            if let i = out.firstIndex(where: { $0.id == m.id }) { out[i].what.append(x.title.text) } else { out.append(Entry(model: m, what: [x.title.text], choice: c)) }
        }
        return out
    }

    private func info(_ m: RemoteKit.Model) -> JSONValue? { RemoteCatalog.shared.model(row.id, m.id) }

    private var shown: [Entry] {
        let all = RemoteKit.shared?.models ?? []
        let words = query.lowercased().split(whereSeparator: \.isWhitespace)
        if !words.isEmpty {
            return all.filter { m in
                let text = "\(m.name) \(m.about.text) \(m.kind) \(m.family)".lowercased()
                return words.allSatisfy { text.contains($0) }
            }.map { Entry(model: $0, what: []) }
        }
        if filter == "rec" { return best }
        let kinds = ["video", "image", "audio", "lora"]
        // empfohlene zuerst, Fassungen für andere Karten (mit Hinweis) zuletzt
        func rank(_ m: RemoteKit.Model) -> Int {
            let i = info(m)
            return i?["recommended"]?.boolValue == true ? 0 : (i?["gpu_note"]?.stringValue ?? "").isEmpty ? 1 : 2
        }
        let mine = all.filter { filter == "more" ? !kinds.contains($0.kind) : $0.kind == filter }
        return mine.enumerated().sorted { (rank($0.element), $0.offset) < (rank($1.element), $1.offset) }.map { Entry(model: $0.element, what: []) }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 9) {
            HStack {
                Text(t("Modelle auf den Server laden", "Download models to the server")).fontWeight(.semibold)
                Spacer()
                TextField(t("Alle durchsuchen …", "Search all …"), text: $query).textFieldStyle(.roundedBorder).frame(width: 220)
            }
            if query.trimmingCharacters(in: .whitespaces).isEmpty {
                Picker("", selection: $filter) { ForEach(Self.filters, id: \.id) { Text(t($0.de, $0.en)).tag($0.id) } }
                    .pickerStyle(.segmented).labelsHidden().fixedSize()
                if filter == "rec" {
                    Text(t("Was auf der Karte des Servers (\(row.server.name)) je Aufgabe am besten passt. Er lädt selbst, deine Internetleitung bleibt frei.",
                           "What fits the server’s card (\(row.server.name)) best for each task. The server downloads by itself; your own connection stays free."))
                        .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                }
            }
            let list = shown
            if list.isEmpty { Text(t("Nichts gefunden.", "Nothing found.")).foregroundStyle(.secondary) }
            LazyVStack(alignment: .leading, spacing: 8) {
                ForEach(list) { e in
                    RemoteModelRow(model: e.model, what: e.what, choice: e.choice, info: info(e.model), row: row, free: free)
                }
            }
        }
    }
}

struct RemoteModelRow: View {
    let model: RemoteKit.Model
    let what: [String]
    let choice: RemoteKit.Choice?
    let info: JSONValue?
    let row: RemoteCenter.Row
    let free: Double

    @EnvironmentObject private var state: AppState
    @State private var licensed = false

    private var job: JobRecord? { state.jobs.first { $0.remoteDownload == RemoteDownloadRequest(server: row.id, model: model.id) } }
    private var download: JobRecord? { job.flatMap { $0.isFinished ? nil : $0 } }
    private var installed: Bool { RemoteModels.shared.installed(model, on: row.id) }
    private var partial: Bool { !installed && model.files.contains { RemoteModels.shared.there(row.id)[$0.path] != nil } }
    private var need: Double {
        let all = model.files.filter { $0.optional == nil || $0.fits(row.server) }
        return model.sizeGB * Double(RemoteModels.shared.missing(model, on: row.server).count) / Double(max(1, all.count))
    }

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            VStack(alignment: .leading, spacing: 3) {
                title
                Text(details).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                if what.isEmpty, !model.about.text.isEmpty { Text(model.about.text).font(.caption).fixedSize(horizontal: false, vertical: true) }
                notes
                if let download {
                    ProgressView(value: download.progress).frame(maxWidth: 420)
                    Text(download.status == "queued" ? t("wartet", "waiting") : "\(Int(download.progress * 100)) % · \(download.stage)").font(.caption).foregroundStyle(.secondary).monospacedDigit()
                } else if let job, job.status == "error", let e = job.error { Text(e).font(.caption).foregroundStyle(.red).fixedSize(horizontal: false, vertical: true) }
            }
            Spacer(minLength: 8)
            button
        }
        .padding(.vertical, 3)
        .onAppear { licensed = !model.blocked }
    }

    private var title: some View {
        HStack(spacing: 6) {
            (what.isEmpty ? Text(model.name).bold() : Text(what.joined(separator: ", ") + ": ").bold() + Text(model.name)).fixedSize(horizontal: false, vertical: true)
            if what.isEmpty, info?["recommended"]?.boolValue == true { mark(t("empfohlen", "recommended"), .green) }
            if model.licenseID != nil, !licensed { mark(model.badge.text, .red) }
            if info?["usable"]?.boolValue == false { mark(t("rechnet dort nicht", "does not compute there"), .orange) }
        }
    }

    private func mark(_ text: String, _ color: Color) -> some View {
        Text(text).font(.caption2).foregroundStyle(color).padding(.horizontal, 6).padding(.vertical, 1).overlay(Capsule().strokeBorder(color.opacity(0.7)))
    }

    private var details: String {
        var out = [FlowFormat.gb(model.sizeGB), model.commercial ? model.license : "\(model.license) · " + t("nicht kommerziell", "not commercial")]
        if let s = choice?.seconds { out.append("\(FlowFormat.eta(s)) \(choice?.per ?? "")") }
        return out.joined(separator: " · ")
    }

    @ViewBuilder private var notes: some View {
        if let n = info?["gpu_note"]?.stringValue ?? choice?.note.text, !n.isEmpty, !installed {
            Text("⚠ " + n).font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
        }
        if let id = model.licenseID {
            if !licensed { Text(model.warning.text).font(.caption).foregroundStyle(.red).fixedSize(horizontal: false, vertical: true) }
            Toggle(t("Ich habe eine eigene Lizenz dafür", "I have a license of my own for it"), isOn: Binding(get: { licensed }, set: { on in
                licensed = on
                Settings.confirm(license: id, on)
                RemoteCenter.modelsChanged()
            }))
            .font(.caption)
        }
        if !installed, download == nil, !model.gated.isEmpty { RemoteGatedNote(repos: model.gated) }
        if !installed, download == nil, need > free - 1 {
            Text(t("Zu groß: Auf dem Server sind nur \(RemoteDiskView.gb(free)) frei.", "Too large: only \(RemoteDiskView.gb(free)) are free on the server.")).font(.caption).foregroundStyle(.orange)
        }
    }

    @ViewBuilder private var button: some View {
        if let download {
            Button(t("Abbrechen", "Cancel")) { Task { _ = try? await JobQueue.shared.cancel(download.id); await state.refresh() } }.disabled(download.cancelRequested)
        } else if installed {
            Text(t("auf dem Server ✓", "on the server ✓")).font(.callout).foregroundStyle(.green)
        } else {
            Button(partial ? t("Fortsetzen", "Resume") : t("Laden", "Download")) {
                Task { _ = await JobQueue.shared.submitRemoteDownload(server: row.id, model: model); await state.refresh() }
            }
            .disabled(need > free - 1 || info?["usable"]?.boolValue == false || (!model.gated.isEmpty && Settings.hfToken == nil))
        }
    }
}
