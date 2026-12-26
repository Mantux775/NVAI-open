import Foundation

/// Prüfstand für den Assistenten: `--snapshot <png> --tab studio --studio-wizard <json> --quit` spielt ihn ohne Maus nach einer Vorgabe
/// durch (Weg, Idee, Figuren mit Vorlage, Karte oder LoRA, Szenen, Ton, Wahl der Entwürfe und Startbilder), fotografiert jeden Schritt
/// in den Ordner `out` und erzeugt mit `generate` die Szenen; LaunchOptions wartet darauf, übernimmt mit `conform` in den Schnitt und
/// fotografiert dann das Studio. Ohne die Option passiert nichts.
@MainActor
enum WizardDemo {
    struct Scene: Decodable {
        let action: String
        let line: String?
        let seconds: Double?
        let framing: String?
        /// Namen der Figuren im Bild, und wer den Satz sagt
        let seen: [String]?
        let who: String?
    }

    struct Figure: Decodable {
        let name: String?
        let look: String?
        let facts: [String: JSONValue]?
        let reference: String?
        /// „projekt.karte“ bzw. Kennung der LoRA
        let card: String?
        let lora: String?
        let voice: String?
    }

    struct Script: Decodable {
        let path: String
        let style: String?
        let mood: String?
        let portrait: Bool?
        let idea: String
        let place: String?
        /// Eine einzelne Figur; mehrere stehen in `figures`
        let name: String?
        let look: String?
        let who: String?
        let reference: String?
        let figures: [Figure]?
        /// Szenario: Länge in Sekunden und ob das Drehbuch geschrieben wird
        let target: Int?
        let storyboard: Bool?
        let scenes: [Scene]
        /// Anzahl der Szenen wie im Schritt „Szenen“ gewählt, danach `recount` zum Prüfen des Änderns
        let count: Int?
        /// Mit oder ohne Figur (ohne Angabe die Vorgabe des Wegs)
        let character: Bool?
        /// Musikvorschlag (id aus WizardMusic) oder eigener Prompt
        let musicPick: String?
        let musicPrompt: String?
        /// Modellwahl je Aufgabe (image, video, speech, music) und Weg für die Videos (best, draft, fast)
        let models: [String: String]?
        let quality: String?
        let recount: Int?
        /// so oft „Szenen vorschlagen“
        let suggest: Int?
        let voice: String?
        /// Probe des ersten Sprechers anhören
        let sample: Bool?
        let language: String?
        let music: Bool?
        let drafts: Bool?
        let draft: Int?
        let build: Bool?
        let picks: [Int]?
        let generate: Bool?
        let conform: Bool?
        let out: String
    }

    static let loaded = Notification.Name("NVAIWizardDemoLoaded")
    /// Prüfstand angefordert: Dann fragt das Studio beim Start nicht (die Vorgabe wird erst nach dem Start geladen; lief
    /// die App gleich im Studio an, stand die Frage vor dem Blatt des Assistenten, 14.11.2026)
    static var requested: Bool { CommandLine.arguments.contains("--studio-wizard") }
    static var script: Script?
    static var started = false
    static var finished = false

    static func load(_ file: String) {
        do {
            script = try JSONDecoder().decode(Script.self, from: Data(contentsOf: URL(fileURLWithPath: file)))
            try? FileManager.default.createDirectory(atPath: outDir, withIntermediateDirectories: true)
            NotificationCenter.default.post(name: loaded, object: nil)
        } catch {
            AppLog.error("Wizard demo: \(error.localizedDescription)")
        }
    }

    private static var outDir: String { ((script?.out ?? "~/pruefstand/wizard") as NSString).expandingTildeInPath }

    /// Foto des Assistenten (Blatt) bzw. mit `sheet: false` des ganzen Fensters
    static func snap(_ name: String, sheet: Bool = true) {
        LaunchOptions.write((outDir as NSString).appendingPathComponent(name + ".png"), sheet: sheet)
    }
}

extension WizardDesk {
    /// Die Vorgabe eintragen und jeden Schritt fotografieren; `close` mit true, wenn die Videos laufen
    func play(_ s: WizardDemo.Script, _ close: @escaping @MainActor (Bool) -> Void) async {
        func snap(_ name: String) async {
            try? await Task.sleep(for: .milliseconds(1200))
            WizardDemo.snap(name)
        }
        func seconds(since t0: Date) -> Int { Int(Date().timeIntervalSince(t0)) }
        try? await Task.sleep(for: .milliseconds(1500))
        startOver(undo: false)
        e.step = .path
        if let id = WizardPathID(rawValue: s.path) { choose(id) }
        await snap("wz-1-path")
        e.idea = s.idea
        e.place = s.place ?? ""
        if let v = s.style { e.style = v }
        if let v = s.mood.flatMap(WizardMood.init(rawValue:)) { e.mood = v }
        if let v = s.portrait { e.portrait = v }
        if let v = s.target { e.targetSeconds = v }
        e.step = .idea
        await snap("wz-2-idea")

        if let on = s.character { e.withCast(on) }
        let single = s.name != nil || s.look != nil || s.who != nil || s.reference != nil
        let people = s.figures ?? (single ? [WizardDemo.Figure(name: s.name, look: s.who ?? s.look, facts: nil, reference: s.reference, card: nil, lora: nil, voice: s.voice)] : [])
        e.step = .character
        for f in people { await cast(f) }
        await snap("wz-3-character")
        if s.drafts ?? true, e.characterOn, !e.path.photo {
            let t0 = Date()
            for f in e.cast where f.from == .new && !f.blank && f.chosen == nil {
                await makeDrafts(f.id).value
                while e.cast.first(where: { $0.id == f.id })?.jobs.isEmpty == false { try? await Task.sleep(for: .milliseconds(400)) }
                if let d = s.draft { change(f.id) { if d < $0.drafts.count { $0.chosen = $0.drafts[d] } } }
            }
            AppLog.info("Wizard demo: drafts \(e.cast.map { $0.drafts.count }) in \(seconds(since: t0)) s, error \(error ?? "-")")
            await snap("wz-3-character-drafts")
        }

        e.step = .scenes
        if s.storyboard == true {
            let t0 = Date()
            await makeStoryboard().value
            AppLog.info("Wizard demo: storyboard in \(seconds(since: t0)) s, \(e.scenes.count) shots, error \(error ?? "-")")
        }
        // Mit `count` wählt der Prüfstand die Anzahl wie ein Nutzer und füllt nur die ersten Szenen; `recount` ändert sie
        // danach noch einmal (Geschriebenes muss bleiben)
        if let n = s.count { setCount(n) }
        for (i, x) in s.scenes.enumerated() {
            if i >= e.scenes.count {
                if s.count != nil { break }
                e.scenes.append(WizardScene(WizardHint(.medium, 4, "", "")))
            }
            func id(_ name: String) -> String? { name == WizardSpeaker.narrator ? name : e.cast.first { $0.called == name }?.id }
            e.scenes[i].action = x.action
            e.scenes[i].line = x.line ?? ""
            if let v = x.seconds { e.scenes[i].seconds = v }
            if let v = x.framing.flatMap(WizardFraming.init(rawValue:)) { e.scenes[i].framing = v }
            if let v = x.seen { e.scenes[i].seen = v.compactMap(id) }
            if let v = x.who { e.scenes[i].who = id(v) }
        }
        if s.count == nil, s.storyboard != true, !s.scenes.isEmpty, e.scenes.count > s.scenes.count { e.scenes.removeLast(e.scenes.count - s.scenes.count) }
        for run in 0 ..< (s.suggest ?? 0) {
            let t0 = Date()
            await suggestScenes().value
            AppLog.info("Wizard demo: suggestion \(run + 1) in \(seconds(since: t0)) s, error \(error ?? "-")")
            for x in e.scenes { AppLog.info("Wizard demo: \(x.framing.rawValue) | \(x.action) | \(x.line)") }
        }
        await snap("wz-4-scenes")
        if let n = s.recount {
            setCount(n)
            AppLog.info("Wizard demo: recount \(n) -> \(e.scenes.count) scenes: \(e.scenes.map { $0.action.isEmpty ? "-" : $0.action }.joined(separator: " | "))")
            await snap("wz-4-recount")
        }

        if let v = s.language { e.language = v }
        if let v = s.music { e.music = v }
        if let v = s.musicPick { e.musicPick = v }
        if let v = s.musicPrompt { e.musicText = v }
        for (k, v) in s.models ?? [:] { e.choice[k] = v }
        if let v = s.quality { e.quality = v }
        if let v = s.voice.flatMap(WizardPreset.init(rawValue:)) { for x in e.speakers { voice(x.id) { $0.change { $0.kind = .preset; $0.preset = v; $0.picked = true } } } }
        e.step = .sound
        if s.sample == true, let x = e.speakers.first {
            await speakSample(x).value
            AppLog.info("Wizard demo: sample \(e.speakers.first?.voice.samples.count ?? 0), error \(error ?? "-")")
        }
        await snap("wz-5-sound")
        e.step = .models
        await snap("wz-6-models")
        e.step = .create
        await snap("wz-7-create")
        if s.build ?? true {
            let t0 = Date()
            await build().value
            while error == nil, !boardReady(StudioModel.shared.project), seconds(since: t0) < 3600 { try? await Task.sleep(for: .milliseconds(500)) }
            for (i, k) in (s.picks ?? []).enumerated() where i < e.board.count {
                let list = row(e.board[i], StudioModel.shared.project).variants
                if k < list.count { await pick(e.board[i].id, list[k]) }
            }
            AppLog.info("Wizard demo: start images in \(seconds(since: t0)) s, error \(error ?? "-")")
            await snap("wz-7-board")
        }
        AppLog.info("Wizard demo: cast \(e.characterOn), lines \(e.lineMode), models \(e.usedRoles.map { "\($0.rawValue) \(plan?.models[$0]?.id ?? "-")" }), missing \(missing(e.usedRoles).map(\.id)), music \((e.musicText ?? e.musicPreset.prompt).prefix(40))")
        AppLog.info("Wizard demo: project \(e.project ?? "-"), \(e.board.count) scenes, error \(error ?? "-")")
        if s.generate == true { await generateVideos { close(true) }.value } else { close(false) }
        WizardDemo.finished = true
    }

    private func cast(_ f: WizardDemo.Figure) async {
        if let key = f.card {
            guard let c = await CardSource.library(StudioStore.shared).first(where: { $0.id == key }) else { return AppLog.info("Wizard demo: no card \(key)") }
            add(card: c)
        } else if let id = f.lora {
            add(lora: id)
        } else if e.path.photo {
            openFigure = e.person?.id
        } else {
            newFigure()
        }
        guard let id = e.path.photo ? e.person?.id : openFigure else { return }
        change(id) { x in
            if let v = f.name { x.name = v }
            if let v = f.look { x.look = v }
            for (key, value) in f.facts ?? [:] { x.set(fact: key, value) }
            if let v = f.voice.flatMap(WizardPreset.init(rawValue:)) { x.voice.change { $0.kind = .preset; $0.preset = v; $0.picked = true } }
        }
        if let file = f.reference { await takeReference(id, URL(fileURLWithPath: (file as NSString).expandingTildeInPath)).value }
    }
}
