import Foundation

/// Der letzte Schritt des Assistenten: Projekt füllen (Karten, Szenen, Sätze, Musik), Startbilder anstoßen, Videos erzeugen (wie `build`
/// und `generateVideos` in frontend/src/studio/Wizard.tsx).
extension WizardDesk {
    private var store: StudioStore { .shared }

    @discardableResult
    private func command(_ pid: String, _ name: String, _ params: StudioParams) async throws -> JSONValue { try await store.apply(pid, name, params).1 }

    /// Projekt erst beim ersten Rechenschritt: das offene, wenn es leer ist, sonst ein neues; beim Einfügen immer das offene
    func ensureProject() async throws -> String {
        let model = StudioModel.shared
        let id: String
        if let made = e.project {
            id = made
        } else if inserting, let p = owner {
            id = p.id  // Name, Format und Qualität des Projekts bleiben
        } else if let p = model.project, p.scenes.isEmpty, p.clips.isEmpty {
            id = p.id
            try await command(id, "project.update", ["name": .string(e.projectName), "width": .int(size.width), "height": .int(size.height)])
        } else {
            id = try await store.create(name: e.projectName, width: size.width, height: size.height).id
            await model.reloadList()
        }
        if e.project != id { e.project = id }
        if model.project?.id != id { await model.open(id) }
        return id
    }

    /// Was ein abgebrochener Versuch angelegt hat, zuerst weg
    private func sweep(_ pid: String) async throws {
        let old = e.made
        if !old.isEmpty {
            let p = try await store.load(pid)
            let steps = old.scenes.filter { id in p.scenes.contains { $0.id == id } }.map { ("scene.delete", $0) }
                + old.characters.filter { id in p.characters.contains { $0.id == id } }.map { ("character.delete", $0) }
            if !steps.isEmpty {
                try await command(pid, "batch", ["commands": .array(steps.map { .object(["command": .string($0.0), "params": .object(["id": .string($0.1)])]) })])
            }
        }
        e.made = WizardMade()
    }

    @discardableResult
    func build() -> Task<Void, Never> {
        run("build") { [self] in
            let pid = try await ensureProject()
            try await sweep(pid)
            stage = t("Texte werden ins Englische übertragen …", "Translating the texts into English …")
            let x = e, figures = x.figures, speakers = x.speakers
            // Der Musik-Prompt nur, wenn er nicht englisch aussieht (die Vorschläge sind englisch und bleiben wörtlich)
            let ownMusic = (x.musicText ?? "").trimmingCharacters(in: .whitespacesAndNewlines), musicIn = WizardText.foreign(ownMusic) ? ownMusic : ""
            // Was eine LoRA oder Karte über sich selbst weiß, ist schon englisch
            func given(_ f: WizardFigure) -> Bool { f.from == .card || (f.from == .lora && f.look == f.lora?.about) }
            let en = await WizardText.toEnglish([x.idea, x.path.scenario ? "" : x.place, musicIn] + figures.map { given($0) ? "" : $0.look }
                + speakers.map { $0.voice.kind == .describe ? $0.voice.text : "" } + x.scenes.map { $0.ready ? "" : $0.action })
            var words = WizardWords(idea: en[0], place: en[1])
            for (k, f) in figures.enumerated() {
                let own = WizardText.dot(given(f) ? f.look : en[3 + k])
                words.own[f.id] = own
                words.looks[f.id] = f.from == .new && !f.facts.isEmpty ? CardFacts.looks(f.asCard(own)) : own
            }
            let from = 3 + figures.count + speakers.count
            words.actions = x.scenes.enumerated().map { $1.ready ? $1.action : en[from + $0] }

            stage = t("Szenen werden angelegt …", "Setting up the scenes …")
            let p = await ready()
            if !inserting {
                try await command(pid, "project.update", ["name": .string(x.projectName), "width": .int(size.width), "height": .int(size.height),
                                                          "video_quality": .string(p.way?.quality ?? "dfr"), "style": .string(x.style)])
            }
            // Eingefügt gilt der Stil des Projekts; weicht die Wahl davon ab, tragen ihn die Szenen und die Karte selbst
            let ownStyle = inserting && !x.style.isEmpty && owner?.settings.style != x.style
            @MainActor func voice(_ key: String) -> StudioParams? {
                guard let k = speakers.firstIndex(where: { $0.id == key }) else { return nil }
                return voiceFields(speakers[k].voice, en[3 + figures.count + k]).merging(["language": .string(x.language)]) { $1 }
            }

            // Karten mit Bild und Beschreibung: Startbilder, die später im Studio entstehen, zeigen dieselbe Figur
            var cards: [String: String] = [:]
            for f in figures {
                let v = voice(f.id)
                if let c = f.card, c.project == pid {
                    // schon in diesem Projekt: sie selbst, keine Kopie; ihre eigene Stimme bleibt
                    cards[f.id] = c.id
                    if let v, !c.voice { try await command(pid, "character.update", v.merging(["id": .string(c.id)]) { $1 }) }
                    continue
                }
                var card: StudioParams = ["name": .string(f.called.isEmpty ? t("Figur", "Character") : f.called)]
                if let c = f.card {
                    card["from_card"] = .object(["project": .string(c.project), "id": .string(c.id)])
                } else if let l = f.lora {
                    card["from_lora"] = .string(l.id)
                    card["description"] = .string(words.own[f.id] ?? "")
                } else {
                    // Das echte Foto ist auch die Vorlage fürs Nachrechnen des Gesichts und für neue Bilder der Karte
                    card["kind"] = .string("person")
                    card["facts"] = .object(f.facts)
                    card["description"] = .string(words.own[f.id] ?? "")
                    if let ref = f.ref { card["refs"] = .array([.string(ref)]) }
                    if ownStyle { card["style_id"] = .string(x.style) }
                }
                guard let id = try await command(pid, "character.add", card.merging(v ?? [:]) { $1 })["id"]?.stringValue else { continue }
                e.made.characters.append(id)
                cards[f.id] = id
                if let picture = x.path.photo ? f.ref : f.from == .new ? f.chosen : nil {
                    try await command(pid, "character.image", ["id": .string(id), "asset_id": .string(picture), "role": .string("main")])
                }
            }
            if let v = voice(WizardSpeaker.narrator) {
                // Die Stimme einer Karte dieses Projekts: Sie selbst spricht, wenn ihre Sprache passt
                let own = x.narrator.kind == .card && x.narrator.card?.project == pid ? owner?.characters.first { $0.id == x.narrator.card?.id } : nil
                if let own, [own.language.isEmpty ? "auto" : own.language, "auto"].contains(x.language) {
                    cards[WizardSpeaker.narrator] = own.id
                } else if let id = try await command(pid, "character.add", v.merging(["name": .string(WizardSpeaker.narratorName)]) { $1 })["id"]?.stringValue {
                    e.made.characters.append(id)
                    cards[WizardSpeaker.narrator] = id
                }
            }
            let ids = try await scenes(pid, x, p, words, cards, ownStyle: ownStyle)

            // Musik bis kurz nach dem letzten Bild
            if x.music {
                let ready = !musicIn.isEmpty ? en[2] : ownMusic.isEmpty ? x.musicPreset.prompt : ownMusic
                let r = try await command(pid, "scene.add", ["lane": .string("music"), "model_id": p.models[.music].map { .string($0.id) } ?? .null, "title": .string(t("Musik", "Music")),
                                                             "prompt": .string(ready), "start_s": .double(inserting ? max(0, insertAt ?? 0) : 0), "duration_s": .double(x.seconds + 0.5)])
                if let id = r["id"]?.stringValue { e.made.scenes.append(id) }
            }

            // Startbilder: je Szene zwei zur Wahl (bei einer durchgehenden Einstellung nur für den Anfang). Das bessere wird auch ohne
            // offenes Fenster das Startbild.
            let image = p.models[.image]
            e.board = x.scenes.indices.map { i in
                guard !x.continues(i) else { return WizardBoardRow(id: ids[i], own: nil) }
                var own = WizardText.start(x, i, words, photographed: photographed, here: image?.server == nil)
                // Hält kein Bildmodell alle Figuren zugleich, nimmt jede Szene das, das zu ihren passt
                if let image, p.held || x.choice[WizardRole.image.rawValue] != nil { own.modelID = image.id }
                if !inserting { own.width = p.width; own.height = p.height }  // eingefügt im Format des Projekts, das auch quadratisch sein kann
                return WizardBoardRow(id: ids[i], own: own)
            }
            for row in e.board { await begin(pid, row) }
        }
    }

    /// Videoszenen mit ihren Sätzen anlegen; gibt die Kennungen der Videoszenen in der Reihenfolge des Films zurück
    private func scenes(_ pid: String, _ x: WizardEntries, _ p: WizardPlan, _ words: WizardWords, _ cards: [String: String], ownStyle: Bool) async throws -> [String] {
        let video = p.models[.video], speakers = x.speakers
        // Was das gewählte Videomodell nicht kann, wird nicht verlangt
        let lips = video?.lips == true, loop = x.path.photo && video?.loop == true
        // MiniMax H3 neigt zu Zeitlupe; Tempo im Prompt hebt die Bewegung
        let pace = video?.family.hasPrefix("minimax") == true ? " Every movement happens at full real-time speed." : ""
        var ids: [String] = [], first: [String: String] = [:], start = inserting ? max(0, insertAt ?? 0) : 0
        for (i, s) in x.scenes.enumerated() {
            var params: StudioParams = ["characters": .array(x.inScene(i).compactMap { cards[$0.id].map(JSONValue.string) })]
            if loop { params["loop"] = .bool(true) }
            // Eingefügt gilt die Qualität des Projekts; weicht die Wahl hier davon ab, steht sie an jeder Szene
            if inserting, let way = p.way, way.quality != owner?.settings.videoQuality { params["quality"] = .string(way.clip.isEmpty ? way.quality : way.clip) }
            if ownStyle { params["style"] = .string(x.style) }
            let title = x.path.scenario ? "\(i + 1)\(x.continues(i) ? " ↪" : "")" : "\(i + 1) \(s.framing.label)"
            guard let id = try await command(pid, "scene.add", [
                "lane": .string("video"), "kind": .string("video"), "model_id": video.map { .string($0.id) } ?? .null, "title": .string(title),
                "prompt": .string(WizardText.video(x, i, words, lips: lips) + pace), "start_s": .double(start), "duration_s": .double(s.seconds),
                "params": .object(params), "chain_from": x.continues(i) ? .string(ids[i - 1]) : .null,
            ])["id"]?.stringValue else { throw WizardError("scene.add") }
            ids.append(id)
            e.made.scenes.append(id)
            if x.path.lines != .none, !s.spoken.isEmpty {
                let count = Double(s.spoken.split(whereSeparator: \.isWhitespace).count)
                var key = WizardSpeaker.narrator, seen = false
                switch x.speaker(i) {
                case .figure(let f): key = f.id; seen = true
                case .other: seen = true
                case .narrator: break
                }
                let card = cards[key]
                guard let said = try await command(pid, "scene.add", [
                    "lane": .string("voice"), "model_id": .string(SpeechCatalog.id), "title": .string(t("Satz \(i + 1)", "Line \(i + 1)")), "prompt": .string(s.spoken),
                    "start_s": .double(start + (seen ? 0.2 : 0.3)), "duration_s": .double(min(s.seconds, 0.6 + count / 2.4)),
                    "params": .object(card.map { ["character": .string($0)] } ?? [:]),
                ])["id"]?.stringValue else { throw WizardError("scene.add") }
                e.made.scenes.append(said)
                if seen, lips { try await command(pid, "scene.update", ["id": .string(id), "params": .object(["audio_from": .string(said)])]) }
                if first[key] == nil { first[key] = said }
            }
            start += s.seconds
        }
        // Alle Sätze eines Sprechers in derselben Stimme: Ist sie nur beschrieben, gibt der erste sie vor (dieselbe Beschreibung klingt
        // jedes Mal anders); eine Aufnahme oder eine gewählte Probe steht schon an der Karte
        for y in speakers where y.lines.count > 1 && !y.voice.fixed {
            guard let card = cards[y.id], let line = first[y.id], !(y.figure?.card?.project == pid && y.figure?.card?.voice == true) else { continue }
            try await command(pid, "character.update", ["id": .string(card), "voice_from": .string(line)])
        }
        return ids
    }

    // MARK: Startbilder

    /// Startbilder einer Szene abschicken; ein Fehler steht danach an ihr
    private func begin(_ pid: String, _ row: WizardBoardRow) async {
        guard let own = row.own else { return }
        sending.insert(row.id)
        let env = store.env
        do {
            _ = try await StudioStartRun.begin(store, pid, sceneID: row.id) { p, s in try await StudioGenerator.submitStartImage(p, s, env, own: own) }
        } catch { AppLog.info("Wizard: start image not started, \(error.localizedDescription)") }
        sending.remove(row.id)
        StudioModel.shared.watchJobs()
    }

    struct Row { var chosen: String?; var variants: [String] = []; var making = true; var error: String? }

    /// Stand der Startbilder: aus dem offenen Projekt, das jeder fertige Lauf neu schreibt
    func row(_ x: WizardBoardRow, _ project: StudioProject?) -> Row {
        guard let project, project.id == e.project, let s = project.scenes.first(where: { $0.id == x.id }) else { return Row() }
        let r = StudioStartRun.of(s), chosen = s.params["image_asset_id"]?.stringValue
        var out = Row(chosen: chosen, variants: r?.variants.isEmpty == false ? r!.variants : [chosen].compactMap { $0 },
                      making: sending.contains(x.id) || r?.status == "running")
        if r?.status == "error" {
            out.error = r?.error ?? t("Abgebrochen.", "Cancelled.")
        } else if out.variants.isEmpty {
            out.error = t("Noch kein Startbild; ohne entsteht die Szene nur aus dem Text.", "No start image yet; without one the scene is made from the text only.")
        }
        return out
    }

    func boardReady(_ project: StudioProject?) -> Bool {
        !e.board.isEmpty && project?.id == e.project && e.board.allSatisfy { $0.own == nil || !row($0, project).making }
    }

    func pick(_ sceneID: String, _ asset: String) async {
        guard let pid = e.project else { return }
        do { try await command(pid, "scene.update", ["id": .string(sceneID), "params": .object(["image_asset_id": .string(asset)])]) } catch { self.error = error.localizedDescription }
    }

    /// Zwei neue Startbilder; das bessere ersetzt das gewählte, sobald es fertig ist
    func again(_ x: WizardBoardRow) {
        guard let pid = e.project else { return }
        error = nil
        Task { await begin(pid, x) }
    }

    // MARK: Videos

    /// Nur die Szenen des Assistenten; `done` bekommt sie, sobald sie abgeschickt sind
    @discardableResult
    func generateVideos(_ done: @escaping @MainActor () -> Void) -> Task<Void, Never> {
        run("videos") { [self] in
            guard let pid = e.project else { return }
            let model = StudioModel.shared
            if model.project?.id != pid { await model.open(pid) }
            let open = Self.open(try await store.load(pid), e.made.scenes)
            await writeOut(pid, open)
            if !open.isEmpty { await model.generate(open) }
            done()
            // Erst zu, dann leer: Sonst blitzte beim Schließen der erste Schritt auf
            try? await Task.sleep(for: .milliseconds(450))
            finish()
        }
    }

    /// Bewegung ausschreiben, bevor die Clips entstehen (WizardText.moving). Klappt es gerade nicht, gelten die kurzen Texte.
    private func writeOut(_ pid: String, _ ids: [String]) async {
        guard let p = try? await store.load(pid) else { return }
        let list = WizardText.toWrite(p, ids, e.path)
        for (k, x) in list.enumerated() {
            stage = t("Bewegung für Szene \(k + 1) von \(list.count) wird ausgeschrieben …", "Writing out the motion of scene \(k + 1) of \(list.count) …")
            do {
                guard let text = try await WizardText.moving(p, x.scene, on: x.server) else { continue }
                try await command(pid, "scene.update", ["id": .string(x.scene.id), "prompt": .string(text)])
            } catch {
                AppLog.info("Wizard: the short texts stay, \(error.localizedDescription)")
                break
            }
        }
        stage = nil
    }
}
