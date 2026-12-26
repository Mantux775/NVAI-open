import SwiftUI

/// Schritt „Modelle“: wo gerechnet wird, je Aufgabe das Modell mit seiner Zeit, und wie die Videos entstehen
struct WizardModelsStep: View {
    @ObservedObject var desk: WizardDesk
    private var e: WizardEntries { desk.e }

    var body: some View {
        if let plan = desk.plan {
            VStack(alignment: .leading, spacing: 14) {
                places(plan)
                WizardFetchBox(desk: desk, roles: e.usedRoles, why: t("Noch nicht geladen. Soll ich die Modelle jetzt laden?", "Not downloaded yet. Shall I download the models now?"))
                table(plan)
                if !plan.ways.isEmpty, plan.unmeasured {
                    WizardNote(t("Für ein gewähltes Modell gibt es noch keine Messung; seine Zeit fehlt in der Summe.", "There is no measurement for a chosen model yet; its time is missing from the total."))
                }
                if plan.ways.count > 1 { ways(plan) }
                if plan.way?.draft != nil {
                    WizardNote(t("Im Entwurf prüfst du Bewegung, Blick und Ton. Gesichter und feine Einzelheiten werden erst beim Fertigrechnen scharf.",
                                 "In the draft you check motion, gaze and sound. Faces and fine detail only get sharp when you finalize."))
                }
                WizardNote(t("Die Zeiten sind Schätzungen; nach den ersten Läufen rechnet der Assistent mit deinen echten Zeiten.", "The times are estimates; after your first runs the assistant uses your real times."))
            }
        } else {
            WizardNote(t("Lädt …", "Loading …"))
        }
    }

    // MARK: Wo

    private func places(_ plan: WizardPlan) -> some View {
        var by: [(name: String, remote: Bool, roles: [String])] = []
        let mac = "\(SystemInfo.chip), \(SystemInfo.memoryGB) GB"
        for role in e.usedRoles {
            guard let m = plan.models[role] else { continue }
            let name = m.server == nil ? t("Dieser Mac (\(mac))", "This Mac (\(mac))") : m.place + card(m.server)
            if let i = by.firstIndex(where: { $0.name == name }) { by[i].roles.append(role.label) } else { by.append((name, m.server != nil, [role.label])) }
        }
        return VStack(alignment: .leading, spacing: 3) {
            ForEach(by, id: \.name) { x in
                HStack(spacing: 7) {
                    Image(systemName: x.remote ? "server.rack" : "desktopcomputer").foregroundStyle(.secondary).frame(width: 18)
                    Text(verbatim: x.name).fontWeight(.medium)
                    Text(verbatim: x.roles.joined(separator: ", ")).foregroundStyle(.secondary)
                }
            }
        }
        .font(.callout)
    }

    private func card(_ id: String?) -> String {
        guard let s = id.flatMap({ try? RemoteStore.shared.get($0) }), let c = s.card, !c.name.isEmpty else { return "" }
        let gpu = RemoteText.card(c.name)
        return s.name.contains(gpu) ? " (\(RemoteText.vram(s)))" : " (\(gpu), \(RemoteText.vram(s)))"  // der Name nennt die Karte oft schon
    }

    // MARK: Tabelle

    private func table(_ plan: WizardPlan) -> some View {
        let n = e.openDrafts, starts = e.starts(e.scenes), lines = e.lines.count, s = Int(e.seconds), draft = plan.way?.draft != nil
        return Grid(alignment: .leading, horizontalSpacing: 18, verticalSpacing: 9) {
            GridRow {
                Text(t("Aufgabe", "Task"))
                Text(t("Modell", "Model")).frame(maxWidth: .infinity, alignment: .leading)
                Text(t("Zeit", "Time"))
            }
            .foregroundStyle(.secondary)
            Divider()
            if n > 0 { row(plan, n == 1 ? t("Figur", "Character") : t("Figuren (\(n))", "Characters (\(n))"), .image, "character") }
            row(plan, t("Startbilder (\(starts) × 2)", "Start images (\(starts) × 2)"), .image, "start_images", pick: n == 0)
            if lines > 0 { row(plan, lines == 1 ? t("Stimme (1 Satz)", "Voice (1 line)") : t("Stimme (\(lines) Sätze)", "Voice (\(lines) lines)"), .speech, "voice") }
            if e.music { row(plan, t("Musik", "Music"), .music, "music") }
            row(plan, draft ? t("Entwürfe (\(s) s)", "Drafts (\(s) s)") : t("Videos (\(s) s)", "Videos (\(s) s)"), .video, "videos")
            if draft, let finals = desk.time("finals") {
                GridRow(alignment: .top) {
                    Text(t("Fertig rechnen", "Finalize"))
                    Text(t("später im Studio, nur die Szenen, die dir gefallen", "later in the Studio, only the scenes you like")).foregroundStyle(.secondary)
                    time(finals.seconds, t("für alle", "for all"))
                }
            }
            Divider()
            GridRow {
                Text(t("Zusammen", "Total")).fontWeight(.semibold)
                Text("")
                let sum = plan.steps.compactMap(\.seconds).reduce(0, +)
                Text(sum > 0 ? HardwareCatalog.duration(sum) + (plan.unmeasured ? " +" : "") : "–").fontWeight(.semibold).lineLimit(1).fixedSize()
            }
        }
        .font(.callout)
    }

    private func time(_ seconds: Double?, _ note: String) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            Text(seconds.map(HardwareCatalog.duration) ?? "–").lineLimit(1).fixedSize()
            Text(note).font(.caption).foregroundStyle(.secondary).lineLimit(1).fixedSize()
        }
    }

    private func source(_ x: WizardStepTime?) -> String {
        switch x?.source {
        case "history": return t("gemessen bei dir", "measured here")
        case "estimate": return t("geschätzt", "estimated")
        case "rough": return t("grob geschätzt", "rough estimate")
        case nil: return ""
        default: return t("keine Messung", "not measured")
        }
    }

    /// Aufgabe, Modell (zur Wahl, wenn es mehrere gibt; das beste ist vorgewählt), Zeit
    private func row(_ plan: WizardPlan, _ task: String, _ role: WizardRole, _ key: String, pick: Bool = true) -> some View {
        let list = plan.options[role] ?? [], m = plan.models[role], x = desk.time(key)
        return GridRow(alignment: .top) {
            Text(task).lineLimit(1).fixedSize()
            VStack(alignment: .leading, spacing: 3) {
                if pick, list.count > 1 {
                    Picker("", selection: Binding(get: { m?.id ?? "" }, set: { desk.e.choice[role.rawValue] = $0 })) {
                        ForEach(list) { o in
                            Text(o.name + (o.server != nil ? " · Remote" : "") + (o.id == plan.best(role) ? t(" (empfohlen)", " (recommended)") : "")
                                 + (o.installed ? "" : t(", nicht geladen, \(FlowFormat.gb(o.sizeGB))", ", not downloaded, \(FlowFormat.gb(o.sizeGB))"))).tag(o.id)
                        }
                    }
                    .labelsHidden().frame(maxWidth: 500, alignment: .leading).accessibilityLabel(task)
                } else {
                    Text(m?.name ?? t("kein Modell", "no model"))
                }
                if let m { ForEach(notes(plan, role, m, pick: pick), id: \.text) { n in Text(n.text).font(.caption).foregroundStyle(n.warn ? Color.orange : .secondary).fixedSize(horizontal: false, vertical: true) } }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            time(x?.seconds, source(x))
        }
    }

    private func notes(_ plan: WizardPlan, _ role: WizardRole, _ m: WizardModel, pick: Bool) -> [(warn: Bool, text: String)] {
        var out: [(warn: Bool, text: String)] = []
        if m.server != nil { out.append((false, t("Remote: \(m.place)", "Remote: \(m.place)"))) }
        if !m.installed {
            let f = desk.fetches[m.id]
            out.append((f?.error != nil, f?.error ?? f.map { WizardFetchBox.state($0) } ?? t("noch nicht geladen (\(FlowFormat.gb(m.sizeGB)))", "not downloaded yet (\(FlowFormat.gb(m.sizeGB)))")))
        }
        if !m.commercial { out.append((true, t("Lizenz: nicht für kommerzielle Nutzung", "License: not for commercial use"))) }
        guard pick, role == .video else { return out }
        let others = (plan.options[.video] ?? []).filter { $0.id != m.id }
        // Was dem gewählten Modell fehlt, wenn ein anderes es hätte
        if !m.sound, others.contains(where: \.sound) { out.append((true, t("Ohne Ton: Geräusche fehlen, Stimme und Musik bleiben.", "No sound: no sound effects, voice and music stay."))) }
        if !m.lips, e.lineMode == .lipsync, !e.lines.isEmpty, others.contains(where: \.lips) { out.append((true, t("Die Lippen folgen den Sätzen nicht.", "The lips do not follow the lines."))) }
        if !m.loop, e.path.photo, others.contains(where: \.loop) { out.append((true, t("Ohne Schleife hält es das Gesicht weniger sicher.", "Without a loop the face is held less reliably."))) }
        if let w = WizardModels.waiting() {
            let names = w.names.joined(separator: ", ")
            out.append((false, t("Zur Wahl, sobald du unter „Modelle“ die Lizenz bestätigst („Ich habe eine Genehmigung erworben“): \(names).",
                                 "Available once you confirm the license under Models (\"I have obtained permission\"): \(names).")))
        }
        return out
    }

    // MARK: Wege

    private func ways(_ plan: WizardPlan) -> some View {
        WizardField(t("So entstehen die Videos", "How the videos are made")) {
            VStack(spacing: 6) {
                ForEach(plan.ways) { x in
                    let on = x.id == plan.way?.id
                    Button { desk.e.quality = x.id } label: {
                        HStack(alignment: .top, spacing: 10) {
                            Image(systemName: on ? "largecircle.fill.circle" : "circle").foregroundStyle(on ? Color.green : .secondary)
                            VStack(alignment: .leading, spacing: 2) {
                                Text(x.label).fontWeight(.semibold)
                                Text(note(x, plan)).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true).multilineTextAlignment(.leading)
                            }
                            Spacer(minLength: 8)
                            VStack(alignment: .trailing, spacing: 0) {
                                Text(x.seconds.map(HardwareCatalog.duration) ?? "–").lineLimit(1).fixedSize()
                                if x.draft != nil, let s = x.finals {
                                    Text(t("+ \(HardwareCatalog.duration(s)) fertig rechnen", "+ \(HardwareCatalog.duration(s)) to finalize")).font(.caption).foregroundStyle(.secondary).lineLimit(1).fixedSize()
                                }
                            }
                        }
                        .font(.callout)
                        .padding(.horizontal, 10).padding(.vertical, 7)
                        .wizardFrame(on)
                    }
                    .buttonStyle(.plain).accessibilityAddTraits(on ? .isSelected : [])
                }
            }
        }
    }

    private func note(_ x: WizardWay, _ plan: WizardPlan) -> String {
        let size = "\(x.size.width) × \(x.size.height)"
        if let d = x.draft {
            let small = d.width < x.size.width ? t("klein (\(d.width) × \(d.height))", "small (\(d.width) × \(d.height))") : t("noch weich", "still soft")
            return plan.models[.video]?.family.hasPrefix("minimax") == true
                ? t("Jede Szene zuerst \(small). Was gefällt, rechnest du im Studio mit „⇧ Final“ groß (\(size)); Einzelheiten ändern sich dabei.",
                    "Every scene \(small) first. The ones you like you render large (\(size)) in the Studio with \"⇧ Final\"; details change in the process.")
                : t("Jede Szene zuerst \(small). Was gefällt, rechnest du im Studio mit „⇧ Final“ fertig: derselbe Clip, nur scharf in \(size).",
                    "Every scene \(small) first. The ones you like you finish in the Studio with \"⇧ Final\": the same clip, only sharp at \(size).")
        }
        if x.id == "fast" { return t("\(size), weniger Detail in Haut, Haaren und Stoff.", "\(size), less detail in skin, hair and fabric.") }
        switch x.clip {
        case "refine": return t("\(size), zwei Durchgänge („Bestes Bild“).", "\(size), two passes (\"Best picture\").")
        case "dfr": return t("\(size) mit der höchsten Detailstufe (DFR).", "\(size) with the highest level of detail (DFR).")
        default: return "\(size)."
        }
    }
}

/// Fehlen gewählte Modelle, fragt der Assistent, ob er sie laden soll; danach zeigt er den Fortschritt
struct WizardFetchBox: View {
    @ObservedObject var desk: WizardDesk
    let roles: [WizardRole]
    let why: String

    static func state(_ f: WizardFetch) -> String {
        f.progress > 0 ? t("lädt … \(Int(f.progress * 100)) %", "downloading … \(Int(f.progress * 100)) %") : t("wartet auf den Download", "waiting to download")
    }

    var body: some View {
        let list = desk.missing(roles)
        if !list.isEmpty {
            let open = list.filter { desk.fetches[$0.id] == nil || desk.fetches[$0.id]?.error != nil }
            VStack(alignment: .leading, spacing: 6) {
                Text(why).font(.callout.weight(.semibold))
                ForEach(list) { m in
                    let role = roles.first { desk.plan?.models[$0]?.id == m.id } ?? .image, f = desk.fetches[m.id]
                    VStack(alignment: .leading, spacing: 1) {
                        Text("\(role.label): \(m.name) (\(FlowFormat.gb(m.sizeGB)))" + (m.server == nil ? "" : ", " + t("auf „\(m.place)“", "on \"\(m.place)\"")) + (f.map { $0.error == nil ? " · " + Self.state($0) : "" } ?? ""))
                        if let error = f?.error { Text(error).foregroundStyle(.orange) }
                        if m.gated, f == nil || f?.error != nil {
                            HStack(alignment: .firstTextBaseline, spacing: 4) {
                                Text(t("Gesperrtes Repo: vorher auf Hugging Face die Lizenz annehmen und unter „Modelle“ einen Token hinterlegen. ", "Gated repo: first accept the license on Hugging Face and store a token under \"Models\". "))
                                    .foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                                if let url = URL(string: RemoteText.guide + t("de/HUGGINGFACE.md", "HUGGINGFACE.md")) { Link(t("Anleitung ↗", "Guide ↗"), destination: url) }
                            }
                        }
                    }
                    .font(.callout)
                }
                if !open.isEmpty {
                    let gb = FlowFormat.gb(open.reduce(0) { $0 + $1.sizeGB })
                    Button(t("Ja, jetzt laden (\(gb))", "Yes, download now (\(gb))")) { desk.fetch(open) }.buttonStyle(.borderedProminent).tint(.green)
                }
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: 9).fill(Color.orange.opacity(0.08)))
            .overlay(RoundedRectangle(cornerRadius: 9).strokeBorder(Color.orange.opacity(0.4)))
        }
    }
}

// MARK: - Los

/// Letzter Schritt: Projekt anlegen, je Szene das bessere Startbild wählen, dann die Videos
struct WizardCreateStep: View {
    @ObservedObject var desk: WizardDesk
    @ObservedObject private var model = StudioModel.shared
    let onDone: () -> Void

    private var e: WizardEntries { desk.e }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            if e.board.isEmpty { start } else { board }
        }
    }

    private var summary: String {
        let s = Int(e.seconds), names = e.figures.map(\.title).joined(separator: ", "), n = e.lines.count
        return t("\(e.path.title): \(e.scenes.count) Szenen, \(s) s", "\(e.path.title): \(e.scenes.count) scenes, \(s) s")
            + ", " + (desk.size.height > desk.size.width ? t("hochkant", "portrait") : t("quer", "landscape")) + (desk.film.map { ", " + $0.label } ?? "")
            + (names.isEmpty ? t(", ohne Figuren", ", without characters") : t(", mit \(names)", ", with \(names)"))
            + (n == 0 ? "" : n == 1 ? t(", 1 Satz", ", 1 line") : t(", \(n) Sätze", ", \(n) lines")) + (e.music ? t(", mit Musik", ", with music") : "") + "."
    }

    @ViewBuilder private var start: some View {
        Text(summary).font(.callout).fixedSize(horizontal: false, vertical: true)
        WizardFetchBox(desk: desk, roles: e.usedRoles, why: t("Noch nicht geladen. Soll ich die Modelle jetzt laden?", "Not downloaded yet. Shall I download the models now?"))
        HStack(spacing: 10) {
            Button(desk.busy == "build" ? t("Wird angelegt …", "Setting up …") : t("Projekt anlegen und Startbilder erzeugen", "Set up the project and make the start images")) { desk.build() }
                .buttonStyle(.borderedProminent).tint(.green).disabled(desk.busy != nil || !desk.missing([.image]).isEmpty)
            if desk.busy == "build" { ProgressView().controlSize(.small) }
            if let stage = desk.stage { Text(stage).font(.callout).foregroundStyle(.secondary) } else if let s = desk.time("start_images")?.seconds {
                Text(HardwareCatalog.duration(s)).font(.callout).foregroundStyle(.secondary)
            }
        }
    }

    @ViewBuilder private var board: some View {
        let project = model.project, ready = desk.boardReady(project), tall = desk.size.height > desk.size.width
        LazyVStack(alignment: .leading, spacing: 12) {
            ForEach(Array(e.board.enumerated()), id: \.element.id) { i, x in
                HStack(alignment: .top, spacing: 12) {
                    Text("\(i + 1)").font(.headline).frame(width: 24, alignment: .trailing)
                    if x.own == nil {
                        Text(t("setzt die Szene davor fort", "continues the scene before")).font(.callout).foregroundStyle(.secondary)
                    } else {
                        startImage(x, desk.row(x, project), tall: tall)
                    }
                }
            }
        }
        WizardFetchBox(desk: desk, roles: e.usedRoles, why: t("Für die Videos fehlt noch etwas. Soll ich es jetzt laden?", "Something is still missing for the videos. Shall I download it now?"))
        HStack(spacing: 10) {
            Button(!ready ? t("Warte auf die Startbilder …", "Waiting for the start images …") : desk.plan?.way?.draft != nil ? t("Entwürfe erzeugen", "Generate the drafts") : t("Videos erzeugen", "Generate the videos")) {
                desk.generateVideos(onDone)
            }
            .buttonStyle(.borderedProminent).tint(.green).disabled(desk.busy != nil || !ready || !desk.missing(e.usedRoles).isEmpty)
            if desk.busy == "videos" { ProgressView().controlSize(.small) }
            if let stage = desk.stage {
                Text(stage).font(.callout).foregroundStyle(.secondary)
            } else if let v = desk.time("videos")?.seconds {
                Text(HardwareCatalog.duration(v + (desk.time("voice")?.seconds ?? 0) + (desk.time("music")?.seconds ?? 0))).font(.callout).foregroundStyle(.secondary)
            }
        }
    }

    @ViewBuilder private func startImage(_ x: WizardBoardRow, _ r: WizardDesk.Row, tall: Bool) -> some View {
        if r.making {
            HStack(spacing: 8) {
                ProgressView().controlSize(.small)
                Text(t("Startbild entsteht …", "Making the start image …")).font(.callout).foregroundStyle(.secondary)
            }
        } else {
            VStack(alignment: .leading, spacing: 6) {
                if !r.variants.isEmpty { WizardPicks(ids: r.variants, chosen: r.chosen, height: tall ? 260 : 170) { id in Task { await desk.pick(x.id, id) } } }
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    Button("↻ " + (r.error != nil ? t("Noch einmal", "Try again") : t("Neu", "New"))) { desk.again(x) }.controlSize(.small)
                        .help(t("Zwei neue Startbilder für diese Szene rechnen", "Make two new start images for this scene"))
                    if let error = r.error { Text(error).font(.callout).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true) }
                }
            }
        }
    }
}
