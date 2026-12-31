import AppKit
import SwiftUI
import UniformTypeIdentifiers

/// Das Studio der Mac-Fassung wie panels/Studio.tsx unter Windows: oben die Leiste, darunter Material | Monitor |
/// Eigenschaften (beide Seiten in der Breite verstellbar, Doppelklick auf den Teiler setzt zurück), ein Teiler, unten
/// die Zeitleisten (Anteil gemerkt, 20–75 %).
struct StudioView: View {
    @EnvironmentObject var state: AppState
    @StateObject private var model = StudioModel.shared
    @State private var exportPreset = "youtube-1080p"
    @State private var deleteArmed = false
    @AppStorage("studio.split") private var split = 0.44
    @AppStorage("studio.binWidth") private var binWidth = 240.0
    /// Eigenschaften rechts (Nutzer 31.10.2026: „die rechte Panele … soll auch wie die linke Panelle mit Medien breiten
    /// verstellbar sein“), ab 260 px; seit 0.5.15 so breit, bis der Monitor noch 200 px hat (Nutzer 25.11.2026: „soll sich
    /// noch viel weiter breiter machen lassen“, vorher höchstens 640 px).
    @AppStorage("studio.sideWidth") private var sideWidth = 330.0
    /// Kapsel-Knöpfe (seit Mac 1.11): Material bzw. Eigenschaften bis ganz nach unten, die Zeitleisten rücken zur Seite
    @AppStorage("studio.tallBin") private var tallBin = false
    @AppStorage("studio.tallSide") private var tallSide = false
    @State private var confirmCancel = false
    @State private var dragStart: Double?  // Wert eines Teilers zu Beginn des Ziehens
    @State private var dragOther = 0.0     // Breite der anderen Spalte zu Beginn: sie weicht und kommt zurück
    /// Leiste mit dem nächsten Schritt (seit Mac 1.0, Bildschirm D) offen; Vorgabe offen (Nutzer 26.11.2026: „standard
    /// ausgeklappt (unterelemente zugeklappt)“), der Knopf dafür steht hinter „Exportieren“
    @AppStorage("studio.flow.open") private var flowOpen = true
    /// Die Exportvorlage folgt dem Projektformat, bis man selbst eine wählt (je Projekt)
    @State private var presetChosenFor: String?
    // Assistent (seit Mac 0.5.6): Frage beim Start und bei neuen Projekten, der Assistent selbst, Hinweise danach
    @State private var showAsk = false
    /// Die Frage nach dem Assistenten kam nach „Neues Projekt“: Lehnt der Nutzer ab, zeigt das Guide Light aufs Namensfeld
    @State private var askedForNew = false
    @State private var wizard: OpenWizard?
    @MainActor private static var askedThisSession = false

    var body: some View {
        VStack(spacing: 0) {
            toolbar
            Divider()
            VStack(spacing: 0) {
                // Konzept „NVAI im Fluss“, Bildschirm D: Stand des Projekts, ein Knopf für den nächsten Schritt, Szenenkarten
                if let p = model.project, flowOpen {
                    StudioFlowBar(model: model, project: p, preset: exportPreset)
                    Divider()
                }
                VStack(spacing: 0) { if model.project == nil { start } else { panes } }
                    .overlay(alignment: .top) { StudioMessageView(model: model) }  // unter der Schrittleiste, sie bleibt lesbar
            }
        }
        .task {
            await model.start()
            if WizardDemo.script != nil {
                openWizard()
            } else if WizardAsk.wanted && !Self.askedThisSession && !WizardDemo.requested && !state.showWelcome {
                // Beim ersten Start fragt das Willkommen nach der Absicht; dann nicht zweimal fragen
                Self.askedThisSession = true
                showAsk = true
            }
            followFormat()
        }
        .onChange(of: model.wizardRequest) { _, _ in openWizard() }
        .onChange(of: model.project?.id) { _, _ in followFormat() }
        .onChange(of: model.project.map { "\($0.settings.width)x\($0.settings.height)" }) { _, _ in followFormat() }
        .onChange(of: state.flowModels) { _, _ in model.scheduleEstimates() }
        .sheet(isPresented: $showAsk) {
            WizardAsk { start, never in
                if never {
                    UserDefaults.standard.set(true, forKey: WizardAsk.neverKey)
                    model.notice = t("Den Assistenten startest du jederzeit oben über „✨ Assistent“ neben „Übernehmen“.", "You can start the assistant any time with \"✨ Assistant\" at the top, next to \"Conform\".")
                }
                if start { openWizard() } else {
                    showAsk = false
                    if askedForNew { GuideLights.glow("project-name") }
                }
                askedForNew = false
            }
            .solidSheet()
        }
        .sheet(item: $wizard) { x in
            WizardView(desk: x.desk, onClose: { wizard = nil }, onDone: {
                wizard = nil
                model.wizardCoach = true
            })
            .solidSheet()
        }
        .onReceive(NotificationCenter.default.publisher(for: WizardDemo.loaded)) { _ in openWizard() }
        .overlay(alignment: .bottomTrailing) {
            if model.wizardCoach {
                WizardCoach(running: model.busyScenes, missing: model.project?.scenes.filter { $0.takes.isEmpty && $0.error == nil }.count ?? 0,
                                  drafts: model.project.map { $0.settings.videoQuality == "draft" || $0.scenes.contains { StudioRemote.draft($0) != nil } } ?? false) { model.wizardCoach = false }
                    .padding(16)
                    .padding(.trailing, dockShown ? 392 : 0)  // rechts unten liegt sonst auch die Auftragsliste
            }
        }
        .onAppear { model.installKeys() }
        .onDisappear {
            model.removeKeys()
            if model.playing { model.togglePlay() }  // anderer Reiter: nicht unsichtbar weiterspielen
        }
        .sheet(isPresented: Binding(get: { model.conformItems != nil }, set: { if !$0 { model.conformItems = nil } })) {
            ConformSheet(model: model).solidSheet()
        }
        .sheet(isPresented: $model.socialOpen) { StudioSocialSheet(model: model, onClose: { model.socialOpen = false }).solidSheet() }
        // Prüfbericht (StudioRepair): nach dem Import und über „Projekt prüfen …“
        .sheet(item: $model.extending) { StudioExtendView(model: model, target: $0).solidSheet() }
        .sheet(isPresented: Binding(get: { model.repairIssues != nil }, set: { if !$0 { model.repairIssues = nil } })) {
            RepairSheet(model: model).solidSheet()
        }
        // presenting: Die Knöpfe bekommen die Rückfrage mitgegeben, auch wenn das Schließen sie im Modell schon leert
        .confirmationDialog(t("Clip wird länger", "The clip gets longer"),
                            isPresented: Binding(get: { model.collision != nil }, set: { if !$0 { model.collision = nil } }),
                            presenting: model.collision) { c in
            Button(t("Bis zum nächsten Clip", "Up to the next clip")) { c.retry("clamp") }
            Button(t("Nachfolgende verschieben", "Push the later clips")) { c.retry("ripple") }
            Button(t("Überdecken", "Cover them")) { c.retry("overwrite") }
            Button(t("Abbrechen", "Cancel"), role: .cancel) {}
        } message: { c in
            Text(c.message)
        }
    }

    /// Ist die Auftragsliste offen und zeigt etwas? (JobDockHost)
    private var dockShown: Bool {
        let now = Date().timeIntervalSince1970
        return state.dockOpen && (state.jobs.contains { FlowKinds.listed($0, now: now) } || model.project?.scenes.contains { $0.waitingFor != nil } ?? false)
    }

    // MARK: Startbild und Bereiche

    private struct OpenWizard: Identifiable {
        let id = UUID()
        let desk: WizardDesk
    }

    /// Der Assistent, am Anfang oder für ein Szenario an einer Stelle der Komposition. Steht die Frage noch offen, geht sie zuerst zu.
    private func openWizard() {
        let at = model.wizardAt
        model.wizardAt = nil
        let show = {
            let desk = at == nil ? WizardDesk.main : .insert
            desk.open(model.project, start: at == nil ? nil : .scenario, at: at)
            wizard = OpenWizard(desk: desk)
        }
        guard showAsk else { return show() }
        showAsk = false
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.35, execute: show)
    }

    private func newProject() {
        Task {
            await model.newProject()
            askedForNew = WizardAsk.wanted
            if askedForNew { showAsk = true } else { GuideLights.glow("project-name") }
        }
    }

    private var start: some View {
        VStack(spacing: 12) {
            Text("Studio").font(.largeTitle.weight(.semibold))
            Text(t("Ganze Videos aus Szenen: oben komponieren, unten schneiden, erzeugt auf diesem Mac oder auf deiner Remote-GPU.",
                   "Whole videos from scenes: compose at the top, edit below, generated on this Mac or on your remote GPU."))
                .foregroundStyle(.secondary)
            HStack {
                Button(t("+ Neues Projekt", "+ New project")) { newProject() }
                    .buttonStyle(.borderedProminent).tint(.green)
                Button(t("Projekt importieren …", "Import project …")) { importPackage() }
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    private var panes: some View {
        GeometryReader { geo in
            let timeline = geo.size.height * min(0.75, max(0.2, split))
            // Der Monitor behält mindestens 200 px: Reicht die Breite nicht, geben erst die Eigenschaften nach (bis 260 px),
            // dann die Materialliste (bis 180 px); zwei Teiler zu je 5 px. Beim Ziehen weicht die andere Spalte.
            let spare = Double(geo.size.width) - 10 - 200
            let side = max(260, min(sideWidth, spare - 180))
            let bin = max(180, min(binWidth, spare - side))
            let areas = StudioAreas(bin: bin, side: side, timeline: timeline, tallBin: tallBin, tallSide: tallSide)
            let rects = areas.rects(geo.size)
            areas {
                StudioMaterial(model: model, tall: tallBin, onTall: { tallBin.toggle() }).area(rects[0])
                // Teiler: Startwert plus Weg in festen Koordinaten (vorher wurde der ganze Weg bei jedem Schritt
                // erneut addiert bzw. mit dem wandernden Teiler gemessen)
                splitter(vertical: true)
                    .gesture(DragGesture(coordinateSpace: .global).onChanged { g in
                        if dragStart == nil { dragOther = side }
                        let start = dragStart ?? bin
                        dragStart = start
                        binWidth = max(180, min(spare - 260, start + Double(g.translation.width)))
                        sideWidth = max(260, min(dragOther, spare - binWidth))
                    }.onEnded { _ in dragStart = nil })
                    .onTapGesture(count: 2) { binWidth = 240 }
                StudioMonitor(model: model).area(rects[2], .center)
                splitter(vertical: true)
                    .gesture(DragGesture(coordinateSpace: .global).onChanged { g in
                        if dragStart == nil { dragOther = bin }
                        let start = dragStart ?? side
                        dragStart = start
                        sideWidth = max(260, min(spare - 180, start - Double(g.translation.width)))
                        binWidth = max(180, min(dragOther, spare - sideWidth))
                    }.onEnded { _ in dragStart = nil })
                    .onTapGesture(count: 2) { sideWidth = 330 }
                StudioInspector(model: model, tall: tallSide, onTall: { tallSide.toggle() }).area(rects[4])
                splitter(vertical: false)
                    .gesture(DragGesture(coordinateSpace: .global).onChanged { g in
                        let start = dragStart ?? min(0.75, max(0.2, split))
                        dragStart = start
                        split = min(0.75, max(0.2, start - Double(g.translation.height / max(1, geo.size.height))))
                    }.onEnded { _ in dragStart = nil })
                StudioTimeline(model: model).area(rects[6])
            }
        }
    }

    /// Stand des Erzeugens neben „Übernehmen“: die Szene, die gerade rechnet, mit Prozent, dazu fertig/gesamt dieses
    /// Laufs, und Abbrechen (der erste Klick fragt nach, lange Läufe). Wie die Leiste unter Windows.
    private func generation(compact: Bool) -> some View {
        let current = model.currentGeneration
        let pct = Int(((current?.progress ?? 0) * 100).rounded())
        let done = max(0, model.runTotal - model.busyScenes)
        let name = current.map { $0.scene.title.isEmpty ? t("Szene", "Scene") : $0.scene.title } ?? t("wartet …", "queued …")
        // bei wenig Platz kürzt sich nur der Name; Prozent und fertig/gesamt bleiben sichtbar
        var numbers = current == nil ? "" : " \(pct) %"
        if model.runTotal > 1 { numbers += " · \(done)/\(model.runTotal)" }
        return HStack(spacing: 6) {
            if !compact {
                ProgressView(value: current == nil ? 0 : max(0.02, current!.progress))
                    .progressViewStyle(.linear).tint(.green).frame(width: 44)
            }
            HStack(spacing: 0) {
                Text(verbatim: name).lineLimit(1).truncationMode(.tail)
                Text(verbatim: numbers).lineLimit(1).fixedSize().layoutPriority(1)
            }
            .font(.callout.monospacedDigit())
            .frame(maxWidth: compact ? 150 : 190, alignment: .leading)
            Button {
                if confirmCancel {
                    confirmCancel = false
                    Task { await model.cancelGenerate() }
                } else {
                    confirmCancel = true
                    DispatchQueue.main.asyncAfter(deadline: .now() + 4) { confirmCancel = false }
                }
            } label: {
                Text(confirmCancel ? t("Wirklich abbrechen?", "Really cancel?") : t("✕ Abbrechen", "✕ Cancel"))
            }
            .controlSize(.small)
            .foregroundStyle(confirmCancel ? Color.red : Color.primary)
            .help(t("Alle laufenden und wartenden Aufträge dieses Projekts abbrechen",
                    "Cancel all running and queued jobs of this project"))
        }
        .padding(.leading, 8).padding(.trailing, 3).padding(.vertical, 2)
        .background(Capsule().fill(Color.green.opacity(0.13)))
        .overlay(Capsule().stroke(Color.green.opacity(0.35)))
        .fixedSize()
        .frame(height: 22)  // nicht höher als die Knöpfe daneben, sonst rückt beim Start alles darunter
        .help(current.map { "\($0.scene.title.isEmpty ? Studio.brief($0.scene.prompt) : $0.scene.title) · \($0.stage)" }
              ?? t("Wartet auf die Grafikkarte", "Waiting for the GPU"))
    }

    private func splitter(vertical: Bool) -> some View {
        Rectangle().fill(Color.secondary.opacity(0.18))
            .frame(width: vertical ? 5 : nil, height: vertical ? nil : 6)
            .pointerStyle(vertical ? .columnResize : .rowResize)
    }

    // MARK: Leiste (Reihenfolge wie unter Windows, bündig)

    /// Volle Leiste; reicht die Breite nicht, die kompakte (Symbole statt Wörter), notfalls seitlich verschiebbar.
    private var toolbar: some View {
        ViewThatFits(in: .horizontal) {
            toolbar(compact: false)
            // Während des Exports: erst die Knöpfe kürzen, dann den Balken
            if exporting {
                toolbar(compact: true, bar: .full)
                toolbar(compact: true, bar: .time)
            }
            toolbar(compact: true)
            ScrollView(.horizontal, showsIndicators: false) { toolbar(compact: true) }
        }
    }

    private func toolbar(compact: Bool, bar: StudioExportBar.Size? = nil) -> some View {
        HStack(spacing: 6) {
            Picker("", selection: Binding(get: { model.project?.id ?? "" }, set: { id in
                if id == model.project?.id { model.clearSelection() } else { Task { await model.open(id) } }
            })) {
                if model.project == nil { Text(t("– Projekt –", "– project –")).tag("") }
                // Die Auswahl wächst nicht auf eine feste Breite (sie stünde mittig mit Lücken): so breit wie der
                // längste Name, lange Namen gekürzt
                ForEach(model.projects, id: \.id) { p in
                    Text(verbatim: p.name.count > (compact ? 18 : 28) ? String(p.name.prefix(compact ? 17 : 27)) + "…" : p.name).tag(p.id)
                }
            }
            .labelsHidden().fixedSize()
            .help(model.project?.name ?? t("Projekt wählen", "Choose a project"))
            .simultaneousGesture(TapGesture().onEnded { model.clearSelection() })
            Menu {
                Button(t("Neues Projekt", "New project")) { newProject() }
                Menu(t("Projekt exportieren", "Export project")) {
                    if let p = model.project {
                        let info = StudioPackage.info(p)
                        Button(t("Mit Material (.zip, \(size(info.bytes)))", "With media (.zip, \(size(info.bytes)))")) { exportPackage(p) }
                        // Clips, die auf dem Server entstanden, haben eine (ProRes)
                        Button(t("Mit verlustfreien Kopien (\(size(info.bytes + info.masterBytes)))", "With lossless copies (\(size(info.bytes + info.masterBytes)))")) { exportPackage(p, masters: true) }
                            .disabled(info.masterBytes == 0)
                    }
                }
                .disabled(model.project == nil)
                Button(t("Projekt importieren …", "Import project …")) { importPackage() }
                Button(t("Projekt prüfen …", "Check project …")) { model.checkProject() }
                    .disabled(model.project == nil)
                Menu(t("Fassung in anderem Format", "Version in another format")) {
                    ForEach(StudioReframe.offered(model.project), id: \.id) { f in Button(f.label) { Task { await model.reformat(f.id) } } }
                }
                .disabled(model.project == nil)
            } label: { Image(systemName: "plus") }
                .menuIndicator(.visible).fixedSize()
                .help(t("Neues Projekt, Projekt exportieren oder importieren", "New project, export or import a project"))
            Button {
                if deleteArmed {
                    deleteArmed = false
                    Task { await model.deleteProject() }
                } else {
                    deleteArmed = true
                    DispatchQueue.main.asyncAfter(deadline: .now() + 4) { deleteArmed = false }
                }
            } label: {
                if deleteArmed { Text(t("Wirklich löschen?", "Really delete?")) }
                else if compact { Image(systemName: "trash") }
                else { Text(t("Löschen", "Delete")) }
            }
            .fixedSize()
            .foregroundStyle(deleteArmed ? Color.red : Color.primary)
            .disabled(model.project == nil)
            .help(t("Projekt in den Papierkorb (zweiter Klick bestätigt)", "Move the project to the trash (a second click confirms)"))
            separator
            Button { Task { await model.undo() } } label: { Image(systemName: "arrow.uturn.backward") }
                .disabled(model.undoCount == 0).help(t("Rückgängig (⌘Z)", "Undo (⌘Z)"))
            Button { Task { await model.redo() } } label: { Image(systemName: "arrow.uturn.forward") }
                .disabled(model.redoCount == 0).help(t("Wiederholen (⇧⌘Z)", "Redo (⇧⌘Z)"))
            separator
            // Mit gewählten Szenen erzeugt der Knopf genau diese (neu), sonst alle ohne Take (Nutzer 18.11.)
            // auch in der kompakten Leiste sichtbar, dass die Auswahl erzeugt wird
            Button((model.pickedScenes > 0 ? t("Gewählte erzeugen", "Generate selected")
                    : compact ? t("Erzeugen", "Generate") : t("Szenen erzeugen", "Generate scenes"))
                   + (model.busyScenes > 0 ? " (\(model.busyScenes))" : "")) {
                Task { await model.generate(model.scenesToGenerate) }
            }
            .buttonStyle(.borderedProminent).tint(.green).fixedSize()
            .help(model.pickedScenes > 0
                  ? t("Erzeugt die gewählten Szenen neu, auch wenn sie schon einen Take haben", "Generates the selected scenes again, even if they already have a take")
                  : t("Erzeugt alle Szenen ohne Take auf deinem Mac oder deiner Remote-GPU; mit gewählten Szenen genau diese", "Generates every scene without a take on your Mac or your remote GPU; with selected scenes exactly those"))
            Button(t("Übernehmen ↓", "Conform ↓")) { Task { await model.conform() } }
                .fixedSize()
                .help(t("Legt die gewählten Takes in den Schnitt", "Puts the chosen takes into the edit"))
            Button("✨ " + t("Assistent", "Assistant")) { openWizard() }
                .fixedSize()
                .help(t("Der Assistent führt Schritt für Schritt durch ein ganzes Video", "The assistant guides you step by step through a whole video"))
            if model.busyScenes > 0 { generation(compact: compact) }
            Menu(compact ? "+ ◆" : t("+ Marker", "+ Marker")) {
                ForEach(Studio.markerKinds, id: \.self) { kind in
                    Button(StudioInspector.markerName(kind)) { Task { await model.addMarker(kind) } }
                }
            }
            .fixedSize()
            .help(t("Marker am Abspielkopf (M: Notiz)", "Marker at the playhead (M: note)"))
            separator
            Button { model.togglePlay() } label: { Image(systemName: model.playing ? "pause.fill" : "play.fill") }
                .help(t("Abspielen (Leertaste)", "Play (space)"))
            Button { model.pxPerSecond = max(4, model.pxPerSecond * 0.8) } label: { Image(systemName: "minus") }
                .help(t("Verkleinern (-)", "Zoom out (-)"))
            Button { model.pxPerSecond = min(400, model.pxPerSecond * 1.25) } label: { Image(systemName: "plus") }
                .help(t("Vergrößern (+)", "Zoom in (+)"))
            separator
            Picker("", selection: Binding(get: { exportPreset }, set: { v in
                exportPreset = v
                presetChosenFor = model.project?.id  // eigene Wahl gilt für dieses Projekt
            })) {
                ForEach(StudioRender.presets, id: \.id) { pr in Text(Lang.current == .de ? pr.label.de : pr.label.en).tag(pr.id) }
            }
            .labelsHidden().frame(width: compact ? 150 : 190)
            .help(t("Exportformat; folgt dem Projektformat (Hochformat: Shorts), bis du selbst eins wählst",
                    "Export format; follows the project format (portrait: Shorts) until you choose one yourself"))
            Button(t("Exportieren", "Export")) { Task { await model.export(exportPreset) } }
                .buttonStyle(.borderedProminent).tint(.green).fixedSize()
                .disabled(model.project?.clips.isEmpty ?? true || exporting)
            Button(t("Social …", "Social …")) { model.socialOpen = true }.fixedSize()
                .disabled(model.project == nil)
                .help(t("Fassungen für TikTok, Instagram und Facebook mit Text und Hashtags, als Paket zur Freigabe (gepostet wird nichts)",
                        "Versions for TikTok, Instagram and Facebook with text and hashtags, as a package for approval (nothing is posted)"))
            // Die ganze Leiste mit dem nächsten Schritt ein- und ausklappen, mit demselben Zeichen wie ihre Kartenreihe
            // (Nutzer 26.11.2026: „es soll hinter dem export button sein“)
            Button { flowOpen.toggle() } label: { StudioFoldArrow(open: flowOpen) }
                .buttonStyle(.bordered)
                .disabled(model.project == nil)
                .help(flowOpen ? t("Leiste mit dem nächsten Schritt einklappen", "Collapse the bar with the next step")
                      : t("Leiste mit dem nächsten Schritt zeigen", "Show the bar with the next step"))
            exportStatus(compact: compact, bar: bar)
            Spacer(minLength: 8)
            Button { NSApp.keyWindow?.toggleFullScreen(nil) } label: {
                if compact { Image(systemName: "arrow.up.left.and.arrow.down.right") }
                else { Label(t("Vollbild", "Full screen"), systemImage: "arrow.up.left.and.arrow.down.right") }
            }
            .fixedSize()
            .help(t("Vollbild", "Full screen"))
        }
        .padding(.horizontal, 10)
        .padding(.vertical, 6)
    }

    private var separator: some View { Divider().frame(height: 18).padding(.horizontal, 2) }

    /// Exportvorlage nach dem Projektformat (Nutzertest 26.11.2026: ein Hochkant-Projekt ging sonst als 1920 × 1080
    /// hinaus), solange für dieses Projekt keine eigene gewählt ist
    private func followFormat() {
        guard let p = model.project, presetChosenFor != p.id else { return }
        let fit = StudioFlow.presetForFormat(p.settings.width, p.settings.height)
        if exportPreset != fit { exportPreset = fit }
    }

    private var exporting: Bool { ["queued", "running"].contains(model.exportJob?.status ?? "") }

    /// Exportstand: läuft er, ein Balken mit Restzeit und Abbrechen; fertig ein Verweis, bei Fehler rot.
    @ViewBuilder private func exportStatus(compact: Bool, bar: StudioExportBar.Size?) -> some View {
        if let job = model.exportJob {
            switch job.status {
            case "queued", "running":
                StudioExportBar(job: job, size: bar ?? (compact ? .small : .full)) { model.problem = $0 }
            case "done":
                Button(t("Fertig – ansehen (auch im Projektordner)", "Done – view (also in the project folder)")) {
                    if let id = job.assetIDs.first, let r = AssetSnapshot.shared.get(id) {
                        NSWorkspace.shared.open(AssetStore.shared.fileURL(r.filename))
                    }
                }
                .buttonStyle(.link).font(.caption)
            case "error":
                Text(job.error ?? t("Export fehlgeschlagen", "Export failed")).font(.caption).foregroundStyle(.red).lineLimit(1)
                    .frame(maxWidth: 260, alignment: .leading).help(job.error ?? "")
            default:
                EmptyView()
            }
        }
    }

    private func size(_ bytes: Int64) -> String {
        bytes >= 1_000_000_000 ? "\(FlowFormat.num(Double(bytes) / 1e9, 1)) GB" : String(format: "%.0f MB", Double(bytes) / 1e6)
    }

    // MARK: Pakete

    private func exportPackage(_ p: StudioProject, masters: Bool = false) {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = StudioPackage.fileName(p)
        panel.allowedContentTypes = [.zip]
        guard panel.runModal() == .OK, let url = panel.url else { return }
        model.notice = t("Das Paket wird gebaut …", "The package is being built …")
        Task.detached {
            do {
                try StudioPackage.build(p, masters: masters, to: url)
                await MainActor.run { StudioModel.shared.notice = t("Paket gespeichert: \(url.lastPathComponent)", "Package saved: \(url.lastPathComponent)") }
            } catch {
                await MainActor.run { StudioModel.shared.problem = error.localizedDescription }
            }
        }
    }

    private func importPackage() {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.zip, .json]
        panel.allowsMultipleSelection = false
        guard panel.runModal() == .OK, let url = panel.url else { return }
        model.notice = t("„\(url.lastPathComponent)“ wird importiert …", "Importing \"\(url.lastPathComponent)\" …")
        Task {
            do {
                let p = try await StudioPackage.importFile(url, store: model.store)
                await state.refresh()
                await model.reloadList()
                await model.open(p.id)
                // gleich prüfen: Was von einer anderen Installation kommt (Windows-Modelle, fehlendes Material), mit
                // Vorschlag zum Reparieren
                model.checkProject(imported: p.name)
            } catch {
                model.problem = error.localizedDescription
            }
        }
    }
}

/// „Komposition in den Schnitt übernehmen“ wie ConformDialog.tsx: neue Clips und ausgetauschtes Material mit Häkchen.
struct ConformSheet: View {
    @ObservedObject var model: StudioModel
    @State private var checked: Set<String> = []

    private var items: [JSONValue] { model.conformItems ?? [] }

    var body: some View {
        let creates = items.filter { $0["action"]?.stringValue == "create" }
        let replaces = items.filter { $0["action"]?.stringValue == "replace" }
        let errors = items.filter { $0["action"]?.stringValue == "error" }
        let same = items.filter { $0["action"]?.stringValue == "same" }.count
        VStack(alignment: .leading, spacing: 10) {
            Text(t("Komposition in den Schnitt übernehmen", "Conform the composition into the edit")).font(.headline)
            ScrollView {
                VStack(alignment: .leading, spacing: 8) {
                    if !creates.isEmpty {
                        Text(t("Neue Clips", "New clips")).font(.subheadline.weight(.semibold))
                        ForEach(creates.indices, id: \.self) { i in line(creates[i]) }
                    }
                    if !replaces.isEmpty {
                        Text(t("Neuer Take für Clips im Schnitt (überschreiben?)", "New take for clips in the edit (overwrite?)"))
                            .font(.subheadline.weight(.semibold))
                        ForEach(replaces.indices, id: \.self) { i in line(replaces[i]) }
                    }
                    ForEach(errors.indices, id: \.self) { i in
                        Text("\(errors[i]["title"]?.stringValue ?? ""): \(errors[i]["error"]?.stringValue ?? "")").font(.caption).foregroundStyle(.red)
                    }
                    let without = model.conformSummary["without_take"]?.intValue ?? 0
                    let markers = model.conformSummary["transition_markers"]?.intValue ?? 0
                    let spoken = model.conformSummary["spoken_in_video"]?.intValue ?? 0
                    Text([same > 0 ? t("\(same) Clip(s) passen schon.", "\(same) clip(s) already match.") : nil,
                          without > 0 ? t("\(without) Szene(n) ohne Take bleiben weg.", "\(without) scene(s) without a take are left out.") : nil,
                          markers > 0 ? t("\(markers) Übergang-Marker werden angewendet.", "\(markers) transition marker(s) are applied.") : nil,
                          spoken > 0 ? t("\(spoken) Sprecherzeile(n) klingen schon im Video, das sie als Ton nimmt, und kommen nicht extra in den Schnitt.",
                                         "\(spoken) voice line(s) already sound in the video that uses them as its sound and are not added separately.") : nil]
                        .compactMap { $0 }.joined(separator: " "))
                        .font(.caption).foregroundStyle(.secondary)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .frame(minHeight: 160, maxHeight: 360)
            HStack {
                Spacer()
                Button(t("Abbrechen", "Cancel"), role: .cancel) { model.conformItems = nil }
                Button(t("Übernehmen (\(checked.count) gewählt)", "Conform (\(checked.count) checked)")) {
                    let overwrite = items.filter { i in
                        guard let id = i["scene_id"]?.stringValue, checked.contains(id) else { return false }
                        return !(i["overlaps"]?.arrayValue ?? []).isEmpty
                    }.compactMap { $0["scene_id"]?.stringValue }
                    let scenes = Array(checked)
                    model.conformItems = nil
                    Task { await model.conform(scenes: scenes, overwrite: overwrite) }
                }
                .buttonStyle(.borderedProminent).tint(.green)
                .keyboardShortcut(.defaultAction)
            }
        }
        .padding(16)
        .frame(width: 560)
        .onAppear {
            checked = Set(items.filter { $0["default"]?.boolValue == true }.compactMap { $0["scene_id"]?.stringValue })
        }
    }

    private func line(_ item: JSONValue) -> some View {
        let id = item["scene_id"]?.stringValue ?? ""
        let overlaps = item["overlaps"]?.arrayValue ?? []
        let warned = !overlaps.isEmpty || item["in_edit"]?.boolValue == true
        // Spur „Stimme“ mit Namen, neu angelegt mit Hinweis („A3 Stimme, neu“)
        let trackText = [item["track"]?.stringValue, item["track_name"]?.stringValue].compactMap { $0 }.joined(separator: " ")
            + (item["track_new"]?.boolValue == true ? t(", neu", ", new") : "")
        var text = "\(item["title"]?.stringValue ?? "") · \(trackText) · "
            + formatDecimal(item["start_s"]?.doubleValue ?? 0) + " s · " + formatDecimal(item["length_s"]?.doubleValue ?? 0) + " s"
        if let o = overlaps.first {
            text += t(" · würde überdecken: „\(o["title"]?.stringValue ?? "")“ (\(formatDecimal(o["seconds"]?.doubleValue ?? 0)) s) – das Häkchen erlaubt das Überschreiben",
                      " · would cover: \"\(o["title"]?.stringValue ?? "")\" (\(formatDecimal(o["seconds"]?.doubleValue ?? 0)) s) – the tick allows overwriting")
        }
        if item["in_edit"]?.boolValue == true { text += t(" · dieser Take liegt schon im Schnitt", " · this take is already in the edit") }
        if item["action"]?.stringValue == "replace" {
            text += item["edited"]?.boolValue == true
                ? t(" · von dir geschnitten: der Schnitt bleibt, das Material wird getauscht", " · cut by you: the cut stays, the material is swapped")
                : t(" · unverändert: bekommt den neuen Take", " · unchanged: gets the new take")
        }
        return Toggle(isOn: Binding(get: { checked.contains(id) }, set: { if $0 { checked.insert(id) } else { checked.remove(id) } })) {
            Text(text).font(.caption).foregroundStyle(warned ? Color.orange : Color.primary)
        }
    }
}
