import AppKit
import SwiftUI
import UniformTypeIdentifiers

struct SettingsView: View {
    @EnvironmentObject var state: AppState
    /// Nach neuen Versionen suchen (seit 1.4.0, UpdateCheck)
    @AppStorage(UpdateCheck.key) private var updateCheck = true
    @State private var portText = ""
    @State private var reportMessage: String?
    @State private var problemText = ""
    @State private var problem: ProblemReport.Result?
    @State private var problemMessage: String?
    @State private var assetsMessage: String?
    @State private var relocating = false
    /// Hugging-Face-Token (seit 0.5.9 eintragbar; vorher verwiesen LTX-2.5 und die Fehlermeldungen auf ein Feld, das es
    /// nicht gab). Das Feld zeigt den gespeicherten Wert nie an.
    @State private var hfToken = ""
    @State private var hfSaved = Settings.hfToken != nil
    /// Prüfung bei Hugging Face (seit 0.5.10): läuft, Ergebnis, und ob sie am Netz scheiterte (dann „ohne Prüfung speichern“)
    @State private var hfChecking = false
    @State private var hfResult: (ok: Bool, text: String)?
    @State private var hfOffline = false

    var body: some View {
        Form {
            Section(t("Sprache", "Language")) {
                Picker(t("Sprache der App", "App language"), selection: Binding(
                    get: { state.language },
                    set: { state.setLanguage($0) }
                )) {
                    Text(t("Automatisch (Systemsprache)", "Automatic (system language)")).tag("auto")
                    Text("English").tag("en")
                    Text("Deutsch").tag("de")
                }
                Text(t("Die Menüleiste wechselt beim nächsten Start von NVAI-open. Die Schnittstelle antwortet "
                       + "in der Sprache, die der Client schickt (Accept-Language).",
                       "The menu bar switches the next time NVAI-open starts. The API answers in the language "
                       + "the client asks for (Accept-Language)."))
                    .font(.caption).foregroundStyle(.secondary)
            }
            Section(t("Lokaler Server", "Local server")) {
                Text(state.serverDescription)
                HStack {
                    TextField("Port", text: $portText).frame(width: 90)
                    Button(t("Übernehmen", "Apply")) {
                        if let p = UInt16(portText), p >= 1024 { state.changePort(p) }
                    }
                }
                Text(t("Die PhotoCraft-App und eigene Skripte sprechen NVAI-open über diese Adresse an. "
                       + "Erreichbar nur von diesem Mac. Standard ist 8100, wie NVAI-open unter Windows.",
                       "The PhotoCraft app and your own scripts talk to NVAI-open at this address. "
                       + "Reachable from this Mac only. The default is 8100, as in NVAI-open for Windows."))
                    .font(.caption).foregroundStyle(.secondary)
                Text(t("Protokoll: ", "Log: ") + AppLog.file.path).font(.caption).foregroundStyle(.secondary)
                    .textSelection(.enabled)
            }
            Section(t("Modelle", "Models")) {
                Text(state.modelsDirectory.path).textSelection(.enabled)
                HStack {
                    Button(t("Ordner wählen …", "Choose folder …")) {
                        if let url = Panels.chooseFolder(t("Ordner für die Modelle wählen", "Choose a folder for the models")) {
                            Task { await state.changeModelsDirectory(url) }
                        }
                    }
                    Button(t("Im Finder zeigen", "Show in Finder")) { NSWorkspace.shared.open(state.modelsDirectory) }
                }
                // Nicht während eines Auftrags oder Downloads (seit 0.5.9): Das Entladen mitten im Bild beendete die App,
                // ein Download legte den Rest ins neue Verzeichnis
                .disabled(state.runningJob != nil)
                Text(t("Modelle sind je 5 bis 11 GB groß. Ein externer Datenträger geht auch; der Ordner heißt dann „models“. "
                       + "Während ein Auftrag oder Download läuft, lässt sich der Ordner nicht wechseln.",
                       "Each model is 5 to 11 GB. An external drive works too; the folder is then called \"models\". "
                       + "The folder cannot change while a job or download is running."))
                    .font(.caption).foregroundStyle(.secondary)
            }
            Section("Hugging Face") {
                // Eigene Zeile, links und breit (seit 0.5.10): Als Formularzeile mit Beschriftung stand das Feld ganz
                // rechts, nur „hf_…“ darin (Nutzer 20.11.2026: „sehr weit nach rechts gewandert … komischen platzhalter“)
                HStack(spacing: 8) {
                    Image(systemName: "key").foregroundStyle(.secondary)
                    SecureField("", text: $hfToken,
                                prompt: Text(t("Token hier einfügen (beginnt mit hf_)", "Paste the token here (starts with hf_)")))
                        .labelsHidden()
                        .textFieldStyle(.roundedBorder)
                        .frame(maxWidth: 460)
                        .onSubmit { checkToken(save: true) }
                        .onChange(of: hfToken) { _, _ in hfOffline = false }
                    Spacer(minLength: 0)
                }
                HStack {
                    Button(t("Prüfen", "Check")) { checkToken(save: false) }
                        .disabled(hfChecking || (hfDraft.isEmpty && !hfSaved))
                        .help(t("Fragt Hugging Face, ob das eingegebene (sonst das gespeicherte) Token gilt und LTX-2.5 lesen darf.",
                                "Asks Hugging Face whether the entered (otherwise the saved) token is valid and may read LTX-2.5."))
                    Button(t("Prüfen und speichern", "Check and save")) { checkToken(save: true) }
                        .disabled(hfChecking || hfDraft.isEmpty)
                    if hfOffline {
                        Button(t("Ohne Prüfung speichern", "Save without checking")) { saveToken(hfDraft) }
                    }
                    if hfSaved {
                        Button(t("Token entfernen", "Remove token")) {
                            Settings.hfToken = nil
                            hfSaved = false
                            hfResult = nil
                        }
                    }
                    Link(t("Token anlegen …", "Create a token …"), destination: URL(string: "https://huggingface.co/settings/tokens")!)
                    if hfChecking { ProgressView().controlSize(.small) }
                }
                if let result = hfResult {
                    Label(result.text, systemImage: result.ok ? "checkmark.circle.fill" : "exclamationmark.triangle.fill")
                        .foregroundStyle(result.ok ? Color.green : Color.orange)
                        .font(.caption)
                        .textSelection(.enabled)
                } else {
                    Text(hfSaved ? t("Ein Token ist gespeichert.", "A token is saved.") : t("Kein Token gespeichert.", "No token saved."))
                        .font(.caption)
                }
                Text(t("Nur für gesperrte Modelle nötig (LTX-2.5): auf Hugging Face die Lizenz des Modells annehmen, ein Token "
                       + "mit Leserecht anlegen und hier eintragen. Beim Speichern prüft NVAI-open es bei Hugging Face; es bleibt "
                       + "auf diesem Mac.",
                       "Only needed for gated models (LTX-2.5): accept the model's license on Hugging Face, create a token "
                       + "with read access and enter it here. NVAI-open checks it with Hugging Face when saving; it stays on "
                       + "this Mac."))
                    .font(.caption).foregroundStyle(.secondary)
            }
            Section(t("Erzeugte Dateien", "Generated files")) {
                Text(state.assetsDirectory.path).textSelection(.enabled)
                HStack {
                    Button(t("Ordner wählen …", "Choose folder …")) {
                        if let url = Panels.chooseFolder(t("Ordner für die erzeugten Dateien wählen",
                                                           "Choose a folder for the generated files")) {
                            switchAssets(to: url)
                        }
                    }
                    Button(t("Im Finder zeigen", "Show in Finder")) { NSWorkspace.shared.open(state.assetsDirectory) }
                    if state.assetsDirectory.standardizedFileURL.path != Settings.defaultAssetsDirectory.standardizedFileURL.path {
                        Button(t("Standardordner", "Default folder")) { switchAssets(to: Settings.defaultAssetsDirectory) }
                    }
                }
                .disabled(relocating || state.runningJob != nil)
                if relocating { ProgressView().controlSize(.small) }
                if let assetsMessage { Text(assetsMessage).font(.caption) }
                Text(t("Bilder, Videos, Klänge und hochgeladene Bilder samt Verlauf. Beim Wechsel fragt NVAI-open, ob die "
                       + "bisherigen Dateien mitkommen. Während ein Auftrag läuft, lässt sich der Ordner nicht wechseln.",
                       "Images, videos, sounds and uploaded pictures, with their history. When you switch, NVAI-open asks "
                       + "whether the existing files move along. The folder cannot change while a job is running."))
                    .font(.caption).foregroundStyle(.secondary)
            }
            Section(t("Problem melden", "Report a problem")) {
                TextEditor(text: $problemText)
                    .frame(minHeight: 70)
                    .overlay(alignment: .topLeading) {
                        if problemText.isEmpty {
                            Text(t("Kurz beschreiben, was passiert ist und was du erwartet hast.",
                                   "Briefly describe what happened and what you expected."))
                                .foregroundStyle(.tertiary).padding(6).allowsHitTesting(false)
                        }
                    }
                    .onChange(of: problemText) { _, _ in problem = nil }
                HStack {
                    Button(t("Bericht speichern …", "Save report …")) { saveProblem() }
                    Button(t("Auf GitHub melden", "Report on GitHub")) { reportOnGitHub() }
                }
                .disabled(problemText.trimmingCharacters(in: .whitespacesAndNewlines).count < 10)
                if let problemMessage { Text(problemMessage).font(.caption) }
                Text(t("Der Bericht enthält Zeitstempel, Mac, macOS, die letzten Aufträge und das Ende des Protokolls. "
                       + "Er ist anonymisiert: Benutzer- und Rechnername, Benutzerordner, E-Mail- und IP-Adressen und "
                       + "Token werden ersetzt; Prompts und Bilder sind nicht enthalten. „Auf GitHub melden“ speichert "
                       + "ihn und öffnet ein vorausgefülltes Issue; die Datei dort hineinziehen (braucht ein GitHub-Konto).",
                       "The report contains a timestamp, the Mac, macOS, the recent jobs and the end of the log. It is "
                       + "anonymized: user and computer name, home folder, e-mail and IP addresses and tokens are replaced; "
                       + "prompts and images are not included. \"Report on GitHub\" saves it and opens a prefilled issue; "
                       + "drag the file into it there (needs a GitHub account)."))
                    .font(.caption).foregroundStyle(.secondary)
            }
            Section(t("Messbericht für Tester", "Test report")) {
                Button(t("Messbericht speichern …", "Save test report …")) { saveReport() }
                if let reportMessage { Text(reportMessage).font(.caption) }
                Text(t("Enthält Mac, Arbeitsspeicher, macOS und je Bild Größe, Schritte, Dauer und Speicherspitze. "
                       + "Keine Prompts, keine Bilder.",
                       "Contains the Mac, memory, macOS and, per image, size, steps, duration and peak memory. "
                       + "No prompts, no images."))
                    .font(.caption).foregroundStyle(.secondary)
            }
            Section(t("Dieser Mac", "This Mac")) {
                Text(t("\(SystemInfo.chip), \(SystemInfo.memoryGB) GB Arbeitsspeicher", "\(SystemInfo.chip), \(SystemInfo.memoryGB) GB memory"))
                Text("macOS \(SystemInfo.macOS)")
                Text("NVAI-open \(SystemInfo.appVersion) (\(SystemInfo.build))")
                // seit 1.4.0: blaues „!“ in der Fußzeile, wenn es eine neue Version gibt
                Toggle(t("Nach neuen Versionen suchen (GitHub, höchstens zweimal am Tag, ohne Angaben über diesen Mac)",
                         "Check for new versions (GitHub, at most twice a day, without any details about this Mac)"),
                       isOn: $updateCheck)
                    .onChange(of: updateCheck) { _, on in
                        UpdateCheck.shared.objectWillChange.send()  // das „!“ in der Fußzeile folgt sofort
                        if on { Task { await UpdateCheck.shared.check(force: true) } }
                    }
            }
        }
        .formStyle(.grouped)
        .onAppear { portText = String(state.port) }
    }

    /// Ablage wechseln: fragt, ob die bisherigen Dateien mitkommen (sind keine da, gleich).
    private var hfDraft: String { hfToken.trimmingCharacters(in: .whitespacesAndNewlines) }

    /// Prüft das eingegebene Token (ohne Eingabe das gespeicherte) bei Hugging Face; `save` speichert es, wenn es gilt.
    private func checkToken(save: Bool) {
        let draft = hfDraft
        guard !hfChecking, let token = draft.isEmpty ? (save ? nil : Settings.hfToken) : draft else { return }
        hfChecking = true
        hfResult = nil
        hfOffline = false
        Task {
            let outcome = await HFTokenCheck.check(token)
            hfChecking = false
            let saving = save && !draft.isEmpty
            switch outcome {
            case .valid:
                if saving { saveToken(draft) }
                hfResult = (true, HFTokenCheck.message(outcome, saving: saving))
            case .rejected:
                hfResult = (false, HFTokenCheck.message(outcome, saving: saving))
            case .unreachable:
                hfOffline = saving
                hfResult = (false, HFTokenCheck.message(outcome, saving: saving))
            }
        }
    }

    private func saveToken(_ token: String) {
        guard !token.isEmpty else { return }
        Settings.hfToken = token
        hfToken = ""
        hfSaved = true
        if hfOffline {
            hfOffline = false
            hfResult = (true, t("Gespeichert, ohne Prüfung.", "Saved without checking."))
        }
    }

    private func switchAssets(to url: URL) {
        Task {
            let summary = await AssetStore.shared.summary()
            var move = true
            if summary.count > 0 {
                let size = ByteCountFormatter.string(fromByteCount: summary.bytes, countStyle: .file)
                let alert = NSAlert()
                alert.messageText = t("Bisherige Dateien mitnehmen?", "Move the existing files?")
                alert.informativeText = t(
                    "\(summary.count) Dateien (\(size)) samt Verlauf in den neuen Ordner verschieben?\n\(url.path)\n\n"
                        + "Ohne Mitnehmen bleiben sie im alten Ordner; der Verlauf zeigt dann nur, was im neuen liegt.",
                    "Move \(summary.count) files (\(size)) with their history into the new folder?\n\(url.path)\n\n"
                        + "Without moving they stay in the old folder; the history then shows only what is in the new one.")
                alert.addButton(withTitle: t("Mitnehmen", "Move them"))
                alert.addButton(withTitle: t("Im alten Ordner lassen", "Leave them"))
                alert.addButton(withTitle: t("Abbrechen", "Cancel"))
                switch alert.runModal() {
                case .alertFirstButtonReturn: move = true
                case .alertSecondButtonReturn: move = false
                default: return
                }
            }
            relocating = true
            assetsMessage = await state.changeAssetsDirectory(url, move: move)
            relocating = false
        }
    }

    /// Fragt nach dem Ort und speichert den anonymisierten Bericht; nil, wenn abgebrochen.
    @discardableResult
    private func saveProblem() -> ProblemReport.Result? {
        let report = ProblemReport.build(description: problemText, jobs: state.jobs)
        let panel = NSSavePanel()
        panel.title = t("Fehlerbericht speichern", "Save problem report")
        panel.nameFieldStringValue = report.filename
        panel.allowedContentTypes = [.plainText]
        guard panel.runModal() == .OK, let url = panel.url else { return nil }
        do {
            try report.text.write(to: url, atomically: true, encoding: .utf8)
            problem = report
            problemMessage = t("Gespeichert: ", "Saved: ") + url.lastPathComponent
            NSWorkspace.shared.activateFileViewerSelecting([url])
            AppLog.info("Problem report saved (\(report.text.count) characters)")
            return report
        } catch {
            problemMessage = t("Nicht gespeichert: ", "Not saved: ") + error.localizedDescription
            return nil
        }
    }

    private func reportOnGitHub() {
        guard let report = problem ?? saveProblem(), let url = ProblemReport.issueURL(report, description: problemText) else { return }
        NSWorkspace.shared.open(url)
    }

    private func saveReport() {
        let panel = NSSavePanel()
        panel.title = t("Messbericht speichern", "Save test report")
        panel.nameFieldStringValue = t("NVAI-open-Messbericht", "NVAI-open-Test-Report") + "-\(Date().formatted(.iso8601.year().month().day())).md"
        panel.allowedContentTypes = [.plainText]
        guard panel.runModal() == .OK, let url = panel.url else { return }
        let text = Report.markdown(images: state.images, jobs: state.jobs)
        do {
            try text.write(to: url, atomically: true, encoding: .utf8)
            reportMessage = t("Gespeichert: ", "Saved: ") + url.lastPathComponent
        } catch {
            reportMessage = t("Nicht gespeichert: ", "Not saved: ") + error.localizedDescription
        }
    }
}

/// Der Messbericht: das, was Tester zurückschicken sollen.
enum Report {
    static func markdown(images: [AssetRecord], jobs: [JobRecord]) -> String {
        var lines: [String] = [
            t("# NVAI-open für Mac: Messbericht", "# NVAI-open for Mac: test report"),
            "",
            "- App: \(SystemInfo.appVersion) (\(SystemInfo.build))",
            t("- Mac: \(SystemInfo.chip), \(SystemInfo.memoryGB) GB Arbeitsspeicher", "- Mac: \(SystemInfo.chip), \(SystemInfo.memoryGB) GB memory"),
            "- macOS: \(SystemInfo.macOS)",
            t("- Aktives Modell: ", "- Active model: ") + Models.active.name,
            t("- Erstellt: ", "- Created: ") + Date().formatted(date: .numeric, time: .shortened),
            "",
            t("## Bilder", "## Images"),
            "",
            t("| Zeit | Modell | Art | Größe | Schritte | Laden s | Rechnen s | Speicherspitze MB |",
              "| Time | Model | Mode | Size | Steps | Load s | Generate s | Peak memory MB |"),
            "|---|---|---|---|---|---|---|---|",
        ]
        for asset in images.sorted(by: { $0.createdAt < $1.createdAt }) {
            let m = asset.meta
            let time = Date(timeIntervalSince1970: asset.createdAt).formatted(date: .numeric, time: .standard)
            let size = "\(m["width"]?.intValue ?? 0) × \(m["height"]?.intValue ?? 0)"
            let load = m["load_s"]?.doubleValue.map { String(format: "%.1f", $0) } ?? ""
            let run = m["duration_s"]?.doubleValue.map { String(format: "%.1f", $0) } ?? ""
            let model = Models.find(asset.modelID)?.name ?? m["model_name"]?.stringValue ?? asset.modelID
            lines.append("| \(time) | \(model) | \(m["mode"]?.stringValue ?? "") "
                + "| \(size) | \(m["steps"]?.intValue ?? 0) | \(load) | \(run) | \(m["peak_memory_mb"]?.intValue ?? 0) |")
        }
        let failed = jobs.filter { $0.status == "error" }
        if !failed.isEmpty {
            lines += ["", t("## Fehler", "## Errors"), ""]
            for job in failed { lines.append("- \(job.kind): \(job.error ?? t("ohne Meldung", "no message"))") }
        }
        return lines.joined(separator: "\n") + "\n"
    }
}
