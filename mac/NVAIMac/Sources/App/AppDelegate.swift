import AppKit
import SwiftUI
import LTXV

/// Startet Server und Dienste beim Programmstart – unabhängig davon, ob ein Fenster erscheint.
/// Die PhotoCraft-App öffnet NVAI-open im Hintergrund (activates=false) und wartet auf /api/version.
@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationWillFinishLaunching(_ notification: Notification) {
        // Keine Vorschläge aus „Passwörter“ in gewöhnlichen Textfeldern: Bei gesperrtem Schlüsselbund fragte macOS dafür je Feld nach
        // dessen Kennwort (gemessen: zehn Fenster hintereinander, sobald ein Texteditor den Fokus bekam). Kennwortfelder behalten sie.
        UserDefaults.standard.register(defaults: ["NSAutoFillHeuristicsEnabled": false, "NSAutoFillHeuristicControllerEnabled": false])  // macOS 27, macOS 26
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        AppLog.info("Start NVAI-open \(SystemInfo.appVersion) (\(SystemInfo.build)), \(SystemInfo.chip), "
            + "\(SystemInfo.memoryGB) GB, macOS \(SystemInfo.macOS), port \(Settings.serverPort), "
            + "models \(Settings.modelsDirectory.path), language \(Lang.ui.rawValue)")
        Lang.applyToMenus()   // Einstellungen aus 0.3 übernehmen; wirkt ab dem nächsten Start
        MetalRetainFix.apply()   // vor der ersten MLX-Rechnung (MLX-Fehler #3689)
        AppState.shared.ensureServer()
        Task { @MainActor in
            await AppState.shared.start()
            await LaunchOptions.runTasks()
        }
    }

    /// Fenster zu heißt nicht Programm aus: der Server bleibt für die PhotoCraft-App erreichbar.
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }

    /// ⌘Q mit offenem Fall der Ton-Forensik (seit 1.8.2): erst das aktive Feld der Prüf-App verlassen und speichern lassen,
    /// dann beenden; vorher ging eine eben getippte Notiz oder Korrektur verloren (nur ← tat das schon)
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        let review = ReviewBridge.shared.target != nil, servers = !RemoteStore.shared.servers.isEmpty
        guard review || servers else { return .terminateNow }
        if servers, !RemoteQuit.ask() { return .terminateCancel }
        Task { @MainActor in
            if review { await ReviewBridge.shared.finishEditing() }
            if servers { await RemoteQuit.finish() }
            sender.reply(toApplicationShouldTerminate: true)
        }
        return .terminateLater
    }

    func applicationWillTerminate(_ notification: Notification) {
        AppLog.info("Quit NVAI-open")
    }
}

/// Startoptionen für Tests ohne Bildschirm (wie bei der PhotoCraft-App):
///
///     NVAI-open --snapshot <png> [--tab studio|generate|restore|audio|video|history|forensic|models|search|settings] [--report <md>] [--quit]
///               [--review-package <ordner>] [--review-script <js>] [--review-save-dir <ordner>] [--review-shot <png>]
///               (Ton-Forensik, siehe `ReviewTest` in ForensicView.swift)
///               [--studio-select <id>]   (im Studio: cl_ Clip, sc_ Szene, mk_ Marker, ast_ Material als Quelle)
///               [--studio-focus sc_… [--studio-field prompt|takes|way|state]]   (Szene wählen wie der große Knopf)
///               [--flow-welcome [--flow-intent video|image|audio|photo]] [--flow-dock]
///               [--flow-prompt <text> [--flow-submit [--flow-mid-snapshot <png> --flow-mid-after <s>]]]
///               (NVAI im Fluss, seit Mac 1.0: Willkommen, Auftragsleiste; Prompt der Aufgabe aus --tab vorgeben, den
///               großen Knopf drücken, mitten im Lauf und nach dem Ende fotografieren, Phasen ins Protokoll)
///     Optionen der Form „-schlüssel wert“ (etwa -serverPort) verhindern unter macOS 27 das Fenster: vorher per
///     `defaults write` setzen.
///     NVAI-open --restore-kind <ordner> --kind-out <json> [--quit]
///     NVAI-open --sharpen <bild> --sharpen-out <png> [--sharpen-scale 2] [--quit]
///     NVAI-open --audio-test <prompt> --audio-out <wav> [--audio-seconds 10] [--quit]
///     NVAI-open --ltxv-test <ordner> [--quit]
///     NVAI-open --ltxv13-test <ordner> [--quit]   (LTX-Video 13B: zwei Blöcke aus der fp8-Datei, auch in 8 und 4 Bit)
///     NVAI-open --ltxv-i2v-test <ordner> [--quit]   (Startbild: Encoder und Transformer mit Bedingung)
///     NVAI-open --video-test <prompt> --video-out <mp4> [--video-size 768x512] [--video-frames 97] [--video-seed 42]
///               [--video-image <bild>] [--video-prep none|blur|compressed] [--video-image-noise 0.15] [--quit]
///
/// `--snapshot` fotografiert das eigene Fenster (cacheDisplay, keine Bildschirmfreigabe nötig),
/// `--tab search` öffnet dazu die Modellsuche, `--tab restore` „Generieren“ mit „Foto restaurieren“, `--tab player`
/// den Verlauf mit dem neuesten Video im Player; mit `--tab studio --studio-generate sc_…[,sc_…]` erzeugt das Studio
/// diese Szenen und wartet 8 s auf den Stand neben „Übernehmen“, `--studio-cancel` bricht danach ab, `--studio-start-image
/// sc_…` macht „Startbild erzeugen“ für diese Szene und wählt sie aus; `--voice-recorder` öffnet bei der Stimme gleich
/// „selbst aufnehmen“ (nichts wird aufgenommen);
/// `--report` schreibt den Messbericht. `--restore-kind` stellt jedem Foto (JPEG/PNG, auch in Unterordnern) die Frage
/// von „Automatisch“ beim Restaurieren (`VisionEngine`) und schreibt Antwort, Wahl und Sekunden nach `--kind-out`.
/// `--sharpen` schärft ein Bild mit SeedVR2 (`SeedVR2Engine`) und schreibt Zeit und Speicherspitze ins Protokoll.
@MainActor
enum LaunchOptions {
    private static var args: [String] { CommandLine.arguments }

    /// Stimme: zuerst offener Weg (nur im Prüfstand „selbst aufnehmen“, sonst keiner)
    static var voiceWay: String? { args.contains("--voice-recorder") ? "record" : nil }

    private static func value(_ flag: String) -> String? {
        guard let i = args.firstIndex(of: flag), i + 1 < args.count else { return nil }
        return (args[i + 1] as NSString).expandingTildeInPath
    }

    static func runTasks() async {
        if let tour = value("--tour") {
            await UITour.run(tour)
            if args.contains("--quit") { NSApp.terminate(nil) }
            return
        }
        let snapshot = value("--snapshot")
        let report = value("--report")
        let problem = value("--problem-report")
        let quit = args.contains("--quit")
        let kindDir = value("--restore-kind")
        let sharpen = value("--sharpen")
        let audio = args.firstIndex(of: "--audio-test").flatMap { $0 + 1 < args.count ? args[$0 + 1] : nil }
        let ltxv = value("--ltxv-test")
        let ltxvI2V = value("--ltxv-i2v-test")
        let ltxv13 = value("--ltxv13-test")
        let video = args.firstIndex(of: "--video-test").flatMap { $0 + 1 < args.count ? args[$0 + 1] : nil }
        guard snapshot != nil || report != nil || problem != nil || kindDir != nil || sharpen != nil || audio != nil
            || ltxv != nil || ltxvI2V != nil || ltxv13 != nil || video != nil else { return }

        if let ltxv { await LTXVTest.run(ltxv) }
        if let ltxvI2V { await LTXVTest.runImageToVideo(ltxvI2V) }
        if let ltxv13 { await LTXVTest.run13B(ltxv13) }
        if let video, let out = value("--video-out") {
            await videoTest(video, out: out, size: value("--video-size") ?? "768x512",
                            frames: Int(value("--video-frames") ?? "") ?? 97, seed: UInt64(value("--video-seed") ?? "") ?? 42,
                            image: value("--video-image"),
                            preparation: VideoStartImage.Preparation(rawValue: value("--video-prep") ?? "") ?? .none,
                            imageNoise: Float(value("--video-image-noise") ?? "") ?? LTXPipeline.imageNoiseScale)
        }

        if let audio, let out = value("--audio-out") {
            await audioTest(audio, out: out, seconds: Double(value("--audio-seconds") ?? "") ?? 10)
        }

        if let sharpen, let out = value("--sharpen-out") {
            await sharpenTest(sharpen, out: out, scale: Double(value("--sharpen-scale") ?? "") ?? 2)
        }

        if let kindDir, let out = value("--kind-out") { await restoreKinds(kindDir, out: out) }

        // Anonymisierter Fehlerbericht ohne Dialog (zum Prüfen der Anonymisierung).
        if let problem {
            let text = ProblemReport.build(description: value("--description") ?? "", jobs: AppState.shared.jobs).text
            do {
                try text.write(toFile: problem, atomically: true, encoding: .utf8)
                AppLog.info("Problem report written")
            } catch {
                AppLog.error("Problem report not written: \(error.localizedDescription)")
            }
        }

        if let report {
            let text = Report.markdown(images: AppState.shared.images, jobs: AppState.shared.jobs)
            do {
                try text.write(toFile: report, atomically: true, encoding: .utf8)
                AppLog.info("Test report written: \(report)")
            } catch {
                AppLog.error("Test report not written: \(error.localizedDescription)")
            }
        }
        if let snapshot {
            if let wizard = value("--studio-wizard") { WizardDemo.load(wizard) }
            let tab = value("--tab") ?? "generate"
            AppState.shared.selectedTab = tab == "search" ? "models" : tab == "player" ? "history"
                : ["restore", "audio", "video", "speech"].contains(tab) ? "generate" : tab
            if tab == "search" {
                AppState.shared.searchPreset = (HuggingFace.Art(rawValue: value("--search-kind") ?? "image") ?? .bild,
                                                value("--search-query") ?? "")
                AppState.shared.showSearch = true
            }
            if tab == "generate" { AppState.shared.generateStartPreset = value("--generate-start") }
            if tab == "restore" { AppState.shared.showRestore = true }
            if tab == "audio" { AppState.shared.showAudio = true }
            if tab == "video" { AppState.shared.showVideo = true }
            if tab == "speech" { AppState.shared.showSpeech = true }
            // NVAI im Fluss (seit Mac 1.0): Willkommen auch mit geladenen Modellen, Auftragsleiste offen
            if args.contains("--flow-welcome") {
                AppState.shared.forceWelcome = true
                AppState.shared.updateWelcome()
                if let intent = value("--flow-intent") { UserDefaults.standard.set(intent, forKey: "flow.welcome.intent") }
            }
            if args.contains("--flow-dock") { AppState.shared.dockOpen = true }
            if let text = args.firstIndex(of: "--flow-prompt").flatMap({ $0 + 1 < args.count ? args[$0 + 1] : nil }) {
                // Prompt der offenen Aufgabe vorgeben und auf Wunsch den großen Knopf drücken (Phasen, Ergebnis, nächste Schritte)
                try? await Task.sleep(nanoseconds: 1_500_000_000)
                AppState.shared.flowPrefill = text
                if args.contains("--flow-submit") {
                    try? await Task.sleep(nanoseconds: 1_200_000_000)
                    AppState.shared.flowSubmit += 1
                    let t0 = Date()
                    if let mid = value("--flow-mid-snapshot") {
                        try? await Task.sleep(nanoseconds: UInt64((Double(value("--flow-mid-after") ?? "") ?? 6) * 1e9))
                        write(mid, sheet: false)
                    }
                    // in einen anderen Reiter wechseln: Wird der Auftrag dort fertig, erscheint der Hinweis „… ist fertig“
                    if let other = value("--flow-switch-tab") { AppState.shared.selectedTab = other }
                    // auf das Ende des Auftrags warten (höchstens 15 min), Phasen ins Protokoll
                    var seen = ""
                    while Date().timeIntervalSince(t0) < 900 {
                        try? await Task.sleep(nanoseconds: 500_000_000)
                        guard let id = AppState.shared.generateJobID, let job = AppState.shared.jobs.first(where: { $0.id == id }) else { continue }
                        let now = "\(job.status) \(job.phase)"
                        if now != seen {
                            AppLog.info(String(format: "Flow test: %.1f s %@ %@ %.2f %@", Date().timeIntervalSince(t0), job.status, job.phase,
                                               job.progress, job.stage))
                            seen = now
                        }
                        if job.isFinished { break }
                    }
                    try? await Task.sleep(nanoseconds: 2_000_000_000)
                }
            }
            if tab == "studio", let id = value("--studio-focus") {
                // Studio erst laden lassen, dann eine Szene mit Feld in den Blick holen (wie der große Knopf)
                try? await Task.sleep(nanoseconds: 2_500_000_000)
                StudioModel.shared.focus(id, field: value("--studio-field"))
            }
            if tab == "player" { AppState.shared.snapshotPlayVideo = AppState.shared.videos.first }
            if tab == "studio", let pick = value("--studio-select") {
                // Studio erst laden lassen, dann auswählen (Prüfstand für Eigenschaften und Quellansicht)
                try? await Task.sleep(nanoseconds: 2_500_000_000)
                StudioModel.shared.snapshotSelect(pick)
            }
            if tab == "studio", args.contains("--studio-scrub-test") { await scrubTest() }
            if tab == "studio", args.contains("--studio-edge-test") { await edgeTest() }
            if tab == "studio", let ids = value("--studio-generate") {
                // Prüfstand für Fortschritt und Abbrechen neben „Übernehmen“ (0.5.1)
                try? await Task.sleep(nanoseconds: 2_500_000_000)
                await StudioModel.shared.generate(ids.split(separator: ",").map(String.init))
                try? await Task.sleep(nanoseconds: 8_000_000_000)
                AppLog.info("Studio generate test: \(StudioModel.shared.busyScenes) busy, progress "
                            + StudioModel.shared.jobProgress.values.map { "\(Int($0.progress * 100)) % \($0.stage)" }.joined(separator: ", "))
                if args.contains("--studio-cancel") {
                    await StudioModel.shared.cancelGenerate()
                    AppLog.info("Studio cancel test: \(StudioModel.shared.notice ?? "-")")
                }
            }
            if tab == "studio", let sid = value("--studio-start-image") {
                // Prüfstand für „Startbild erzeugen“ (0.5.11): zwei Varianten, die erste wird das Startbild der Szene
                try? await Task.sleep(nanoseconds: 2_500_000_000)
                let t0 = Date()
                do {
                    try await StudioModel.shared.generateStartImage(sid)
                    while StudioModel.shared.startRuns[sid]?.status == "running" { try? await Task.sleep(nanoseconds: 500_000_000) }
                    let made = StudioModel.shared.startRuns[sid]?.variants ?? []
                    let start = StudioModel.shared.project?.scenes.first(where: { $0.id == sid })?.params["image_asset_id"]
                    AppLog.info("Studio start image test: \(made.count) images in \(Int(Date().timeIntervalSince(t0))) s, "
                                + "ids \(made.joined(separator: ",")), start image set: \(start != nil)")
                } catch {
                    AppLog.error("Studio start image test failed: \(error.localizedDescription)")
                }
                StudioModel.shared.snapshotSelect(sid)
                try? await Task.sleep(nanoseconds: 1_500_000_000)
            }
            if tab == "studio", let demo = WizardDemo.script {
                // Prüfstand des Assistenten: warten, bis er durch ist, dann auf die Szenen (höchstens 90 min)
                let t0 = Date()
                while !WizardDemo.finished, Date().timeIntervalSince(t0) < 5400 { try? await Task.sleep(nanoseconds: 1_000_000_000) }
                if demo.generate == true {
                    try? await Task.sleep(nanoseconds: 20_000_000_000)
                    WizardDemo.snap("wz-8-coach", sheet: false)
                    while StudioModel.shared.busyScenes > 0, Date().timeIntervalSince(t0) < 5400 {
                        try? await Task.sleep(nanoseconds: 2_000_000_000)
                    }
                    let scenes = StudioModel.shared.project?.scenes ?? []
                    AppLog.info("Wizard demo: scenes finished after \(Int(Date().timeIntervalSince(t0))) s: "
                                + scenes.map { "\($0.lane) \($0.takes.isEmpty ? "no take" : "take")\($0.error.map { " (\($0))" } ?? "")" }.joined(separator: ", "))
                    if demo.conform == true { await StudioModel.shared.conform() }
                    StudioModel.shared.wizardCoach = false
                    if let clip = StudioModel.shared.project?.clips.first { StudioModel.shared.snapshotSelect(clip.id) }
                }
            }
            if tab == "forensic", ReviewTest.active {
                // Prüfstand der Ton-Forensik: Paket laden, Skript ausführen, Seite fotografieren (höchstens 15 min)
                let t0 = Date()
                while !ReviewTest.finished, Date().timeIntervalSince(t0) < 900 { try? await Task.sleep(nanoseconds: 1_000_000_000) }
                AppLog.info("Review test finished after \(Int(Date().timeIntervalSince(t0))) s")
            }
            // Rendern und – bei der Suche – die Trefferliste von Hugging Face abwarten.
            try? await Task.sleep(nanoseconds: tab == "search" ? 9_000_000_000 : tab == "player" || tab == "studio" ? 4_000_000_000 : 2_500_000_000)
            // Das Fenster kann länger brauchen (Studio lädt Projekt und Monitorbild): bis zu 10 s auf ein sichtbares warten
            for _ in 0..<20 where !NSApp.windows.contains(where: { $0.isVisible && $0.frame.width > 400 }) {
                try? await Task.sleep(nanoseconds: 500_000_000)
            }
            write(snapshot, sheet: tab == "search" || tab == "player")
        }
        if quit {
            // Mit offenem Blatt (Modellsuche) beendete terminate die App nicht (gemessen):
            // Blatt schließen, dann beenden, und notfalls hart nach 3 s.
            AppState.shared.showSearch = false
            try? await Task.sleep(nanoseconds: 500_000_000)
            NSApp.terminate(nil)
            DispatchQueue.main.asyncAfter(deadline: .now() + 3) { exit(0) }
        }
    }

    /// Prüfstand für den Monitor des Studios (Absturz beim Ziehen des Abspielkopfs, 31.10.): 300 Sprünge im Abstand
    /// von 5 ms wie beim Ziehen, dazwischen Zurücksetzen des Renderers und kurzes Abspielen.
    private static func scrubTest() async {
        try? await Task.sleep(nanoseconds: 2_500_000_000)
        let model = StudioModel.shared
        guard let p = model.project, p.editDuration > 0 else {
            AppLog.error("Scrub test: no project with clips")
            return
        }
        let t0 = Date()
        for i in 0..<300 {
            model.seek(Int(Double(p.editDuration) * Double((i * 37) % 300) / 300))
            if i % 50 == 25 { model.preview.invalidate() }
            if i % 100 == 60 {
                model.togglePlay()
                try? await Task.sleep(nanoseconds: 300_000_000)
                model.togglePlay()
            }
            try? await Task.sleep(nanoseconds: 5_000_000)
        }
        try? await Task.sleep(nanoseconds: 3_000_000_000)
        AppLog.info(String(format: "Scrub test: 300 seeks in %.1f s, no crash, frame %@", Date().timeIntervalSince(t0),
                           model.preview.image.map { "\($0.width)×\($0.height)" } ?? "none"))
    }

    /// Prüfstand für den Abspielkopf am Rand (seit 1.4.0): reinzoomen, nach rechts rollen, eine Sekunde lang links neben
    /// der Sicht „ziehen“. Die Zeitleiste muss mitrollen, der Abspielkopf an der Kante stehen und nach dem Loslassen
    /// alles stillstehen.
    private static func edgeTest() async {
        try? await Task.sleep(nanoseconds: 2_500_000_000)
        let model = StudioModel.shared
        guard let p = model.project, p.editDuration > 0 else {
            AppLog.error("Edge test: no project with clips")
            return
        }
        model.pxPerSecond = 300
        try? await Task.sleep(nanoseconds: 500_000_000)
        model.timelineScroll.scrollTo(x: 2000)
        try? await Task.sleep(nanoseconds: 800_000_000)
        let before = model.timelineVisible
        model.rulerDrag(x: before.minX - 60)
        try? await Task.sleep(nanoseconds: 1_000_000_000)
        let during = model.timelineVisible
        let head = model.x(model.playhead)
        model.stopEdge()
        try? await Task.sleep(nanoseconds: 500_000_000)
        let after = model.timelineVisible.minX
        try? await Task.sleep(nanoseconds: 500_000_000)
        AppLog.info(String(format: "Edge test: visible from %.0f to %.0f (width %.0f), playhead x %.1f, edge %.1f, %@, after release %@",
                           before.minX, during.minX, before.width, head, during.minX,
                           head >= Double(during.minX) - 0.5 && head <= Double(during.minX) + 16 ? "at the edge" : "NOT at the edge",
                           abs(model.timelineVisible.minX - after) < 1 ? "still" : "still moving"))
    }

    /// Prüfstand für „Automatisch“: alle Fotos eines Ordners, das Modell bleibt dafür geladen.
    private static func restoreKinds(_ dir: String, out: String) async {
        let root = URL(fileURLWithPath: dir)
        let files = (FileManager.default.enumerator(at: root, includingPropertiesForKeys: nil)?.allObjects as? [URL] ?? [])
            .filter { ["jpg", "jpeg", "png"].contains($0.pathExtension.lowercased()) }
            .sorted { $0.path < $1.path }
        var results: [String: Any] = [:]
        let sampler = PeakMemorySampler()
        sampler.start()
        let started = Date()
        for file in files {
            let rel = String(file.path.dropFirst(root.path.count + 1))
            do {
                let image = try ImageFiles.load(file)
                var entry: [String: Any] = [:]
                // Log-Odds je Frage, einmal in der Größe des Modells (bis 1 MP), einmal auf 0,35 MP verkleinert.
                let small = ImageFiles.resized(image, width: Int(Double(image.width) * (0.35e6 / Double(image.width * image.height)).squareRoot()),
                                               height: Int(Double(image.height) * (0.35e6 / Double(image.width * image.height)).squareRoot()))
                for (label, picture) in [("full", image), ("small", small)] {
                    let t0 = Date()
                    let odds = try await VisionEngine.shared.logOdds(picture, questions: VisionEngine.probeQuestions)
                    entry[label] = odds.map { ($0 * 100).rounded() / 100 }
                    entry["\(label)_seconds"] = (Date().timeIntervalSince(t0) * 10).rounded() / 10
                }
                results[rel] = entry
                AppLog.info("Restore kind \(rel): \(entry)")
            } catch {
                results[rel] = ["error": (error as? LocalizedError)?.errorDescription ?? String(describing: error)]
            }
        }
        await VisionEngine.shared.unload()
        results["_total_seconds"] = (Date().timeIntervalSince(started) * 10).rounded() / 10
        results["_peak_memory_mb"] = Int(sampler.stop())
        if let data = try? JSONSerialization.data(withJSONObject: results, options: [.prettyPrinted, .sortedKeys]) {
            try? data.write(to: URL(fileURLWithPath: out))
        }
    }

    /// Prüfstand für LTX-Video: ein Clip, Zeiten je Abschnitt und Speicherspitze ins Protokoll. Mit `image` als
    /// Startbild; `preparation` und `imageNoise` zum Vergleich der Aufbereitung.
    private static func videoTest(_ prompt: String, out: String, size: String, frames: Int, seed: UInt64,
                                  image: String? = nil, preparation: VideoStartImage.Preparation = .none,
                                  imageNoise: Float = LTXPipeline.imageNoiseScale) async {
        let parts = size.split(separator: "x").compactMap { Int($0) }
        let w = parts.first ?? 768, h = parts.count > 1 ? parts[1] : 512
        do {
            let start = try image.map { try ImageFiles.load(URL(fileURLWithPath: $0)) }
            let sampler = PeakMemorySampler()
            sampler.start()
            let t0 = Date()
            let result = try await VideoEngine.shared.generate(prompt: prompt, width: w, height: h, frames: frames, seed: seed,
                                                               startImage: start, preparation: preparation,
                                                               imageNoiseScale: imageNoise,
                                                               onStep: { s, n in AppLog.info("LTX-Video step \(s)/\(n)") })
            try? FileManager.default.removeItem(atPath: out)
            try FileManager.default.moveItem(at: result.url, to: URL(fileURLWithPath: out))
            let parts = result.timings.sorted { $0.key < $1.key }.map { String(format: "%@ %.1f s", $0.key, $0.value) }
            AppLog.info(String(format: "Video test: %d×%d, %d frames, total %.1f s (%@), peak %d MB", w, h, result.frames,
                               Date().timeIntervalSince(t0), parts.joined(separator: ", "), Int(sampler.stop())))
        } catch {
            AppLog.error("Video test failed: \((error as? LocalizedError)?.errorDescription ?? String(describing: error))")
        }
    }

    /// Prüfstand für Stable Audio 3: ein Prompt, Laden und Rechnen getrennt gemessen.
    private static func audioTest(_ prompt: String, out: String, seconds: Double) async {
        do {
            let sampler = PeakMemorySampler()
            sampler.start()
            let t0 = Date()
            try await AudioEngine.shared.load()
            let loaded = Date().timeIntervalSince(t0)
            MemoryLog.line("Stable Audio 3 loaded")
            let t1 = Date()
            let wav = try await AudioEngine.shared.generate(prompt: prompt, seconds: seconds, steps: 8, cfg: 1, seed: 42)
            let took = Date().timeIntervalSince(t1)
            try wav.write(to: URL(fileURLWithPath: out))
            await AudioEngine.shared.unload()
            AppLog.info(String(format: "Audio test: %.0f s audio, load %.1f s, generate %.1f s, peak %d MB, %d bytes",
                               seconds, loaded, took, Int(sampler.stop()), wav.count))
        } catch {
            AppLog.error("Audio test failed: \((error as? LocalizedError)?.errorDescription ?? String(describing: error))")
        }
    }

    /// Prüfstand fürs Schärfen: ein Bild, Laden und Rechnen getrennt gemessen.
    private static func sharpenTest(_ path: String, out: String, scale: Double) async {
        guard let dir = HelperModel.sharpen.localPath else {
            AppLog.error("Sharpen test: SeedVR2 3B not downloaded")
            return
        }
        do {
            let image = try ImageFiles.load(URL(fileURLWithPath: path))
            let sampler = PeakMemorySampler()
            sampler.start()
            let t0 = Date()
            try await SeedVR2Engine.shared.load(dir)
            let loaded = Date().timeIntervalSince(t0)
            let t1 = Date()
            let w = Int((Double(image.width) * scale).rounded()), h = Int((Double(image.height) * scale).rounded())
            let result = try await SeedVR2Engine.shared.upscale(image, width: w, height: h, seed: 42) { done, total in
                AppLog.info("Sharpen test: tile \(done) of \(total)")
            }
            let seconds = Date().timeIntervalSince(t1)
            try ImageFiles.pngData(result).write(to: URL(fileURLWithPath: out))
            await SeedVR2Engine.shared.unload()
            AppLog.info(String(format: "Sharpen test: %d×%d → %d×%d, tile %d, load %.1f s, sharpen %.1f s, peak %d MB",
                               image.width, image.height, w, h, SeedVR2Engine.tile, loaded, seconds, Int(sampler.stop())))
        } catch {
            AppLog.error("Sharpen test failed: \((error as? LocalizedError)?.errorDescription ?? String(describing: error))")
        }
    }

    static func write(_ path: String, sheet: Bool) {
        guard let window = NSApp.windows.first(where: { $0.isVisible && $0.frame.width > 400 && $0.sheetParent == nil })
        else {
            let list = NSApp.windows.map { "\(type(of: $0)) visible=\($0.isVisible) \(Int($0.frame.width))×\(Int($0.frame.height))" }
            AppLog.error("Snapshot: no window found (\(list.joined(separator: "; ")))")
            return
        }
        let target = sheet ? (window.attachedSheet ?? window) : window
        // Der Rahmen samt Titelleiste ist die Oberansicht der contentView.
        guard let view = target.contentView?.superview ?? target.contentView,
              let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else {
            AppLog.error("Snapshot: window could not be rendered")
            return
        }
        view.cacheDisplay(in: view.bounds, to: rep)
        guard let png = rep.representation(using: .png, properties: [:]) else { return }
        do {
            try png.write(to: URL(fileURLWithPath: path))
            AppLog.info("Snapshot written: \(path) (\(rep.pixelsWide)×\(rep.pixelsHigh))")
        } catch {
            AppLog.error("Snapshot not written: \(error.localizedDescription)")
        }
    }
}
