import Foundation

/// Texte für die Prompts, schon ins Englische übertragen
struct WizardWords: Sendable {
    var idea = ""
    var place = ""
    /// Aussehen je Figur (Kennung): Geschlecht, Alter und Beschreibung in einem Satz
    var looks: [String: String] = [:]
    /// nur die Beschreibung
    var own: [String: String] = [:]
    var actions: [String] = []
}

/// Prompts des Assistenten (wie toEnglish, startOwn und videoPrompt in frontend/src/studio/Wizard.tsx)
enum WizardText {
    static let steady = "The camera holds steady."

    /// ohne Punkt am Ende
    static func dot(_ x: String) -> String { CardText.trimEnd(x.trimmingCharacters(in: .whitespacesAndNewlines), " .") }
    /// Eigene Sätze groß beginnen („Wide shot. A dark empty stage …“)
    static func cap(_ x: String) -> String { CardText.capital(x) }

    // MARK: Ins Englische

    /// Sieht der Text nicht englisch aus? Umlaute, ß und deutsche Wörter, die es im Englischen nicht gibt. Bei anderer Oberfläche als
    /// Englisch wird ohnehin immer übertragen.
    static func foreign(_ x: String) -> Bool {
        Rx.cached(#"[äöüßÄÖÜ]|\b(der|das|und|ein|eine|einen|eines|einem|einer|mit|auf|bei|vom|zum|zur|dem|des|ist|sind|nicht|sich|unter|hinter|nach|aus|wird|steht|geht|zieht|hebt|langsam|seine|ihre|alten|alte|kleine|kleiner|große|großen|hellem|dunklen)\b"#,
                  ignoreCase: true).found(x)
    }

    /// Freie Texte treu ins Englische, ein Aufruf für alle, nummeriert: Bild- und Videomodelle verstehen Englisch am besten, ein
    /// deutscher Szenentext kam schon als Schrift ins Bild. Gesprochene Sätze bleiben, wie sie sind. Klappt es nicht, bleibt der
    /// Originaltext.
    static func toEnglish(_ texts: [String]) async -> [String] {
        let need = texts.map { x in !x.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && (Lang.current != .en || foreign(x)) }
        guard need.contains(true) else { return texts }
        let numbered = texts.enumerated().compactMap { i, x in need[i] ? "[\(i + 1)] \(CardText.squeeze(x))" : nil }.joined(separator: "\n")
        var out = texts, done = Set<Int>()
        do {
            for line in try await translate(numbered).split(whereSeparator: \.isNewline) {
                guard let m = Rx.cached(#"^\s*\[(\d+)\]\s*(.+)$"#).search(String(line)), let n = Int(m[1] ?? ""), need.indices.contains(n - 1), need[n - 1] else { continue }
                out[n - 1] = (m[2] ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
                done.insert(n - 1)
            }
            // Hat das Modell die Nummern verloren: einzeln übersetzen
            for i in texts.indices where need[i] && !done.contains(i) {
                let one = try await translate(texts[i].trimmingCharacters(in: .whitespacesAndNewlines)).trimmingCharacters(in: .whitespacesAndNewlines)
                if !one.isEmpty { out[i] = one }
            }
        } catch {
            AppLog.info("Wizard: texts stay as written, \(error.localizedDescription)")
        }
        return out
    }

    private static func translate(_ text: String) async throws -> String {
        switch StudioOutline.writer() {
        case .server(let id): return try await RemoteExpand.run(id, prompt: text, target: "translate").text
        case .mac: return try await JobQueue.expandAndWait(text, target: .translate).expanded
        case nil: throw APIError(409, "no language model")
        }
    }

    // MARK: Startbild

    /// Startbild einer Szene: Bild-Prompt und Vorlagen. Genau eine neue Figur kommt mit ihrem Entwurf als Vorlage; mehrere, Karten und
    /// LoRAs setzt das Studio vor den Text (`cast`). Der Stil steht nicht im Prompt: Das Projekt trägt ihn, das Studio setzt ihn davor.
    static func start(_ e: WizardEntries, _ i: Int, _ words: WizardWords, photographed: Bool, here: Bool) -> StartImageOwn {
        let s = e.scenes[i], action = dot(words.actions[i].isEmpty ? words.idea : words.actions[i]), light = e.mood.light
        let setting = dot(words.place).isEmpty ? "" : " Setting: \(dot(words.place))."
        // Ohne diesen Satz gab FLUX 3 schwarze Balken oben und unten
        let full = photographed ? " The picture fills the whole frame from edge to edge." : ""
        if e.path.photo {
            let looks = dot(words.looks[e.person?.id ?? ""] ?? ""), refs = e.person?.ref.map { [$0] } ?? []
            let shot = "\(e.frame(i)): \(action), the face clearly visible.\(setting) \(light)\(full)"
            // FLUX.2 Klein: Wer es ist, steht vor der Rolle, sonst wurde aus einer Frau ein Mann
            if here, let p = e.person, !p.facts.isEmpty {
                let who = dot(CardFacts.looks(p.asCard(""))), own = dot(words.own[p.id] ?? "")
                return StartImageOwn(prompt: "The person from the first image, \(CardText.small(who)), with exactly the same face, eyes, nose, mouth and hair\(own.isEmpty ? "" : ": now \(own)"). \(shot)",
                                     references: refs)
            }
            return StartImageOwn(prompt: "The person from the first image, with exactly the same face, eyes, nose, mouth and hair color: \(looks). \(shot)", references: refs)
        }
        let seen = e.inScene(i)
        let one = seen.count == 1 && seen[0].from == .new && seen[0].chosen != nil ? seen[0] : nil
        let char = one.map { "The character is \($0.called.isEmpty ? "the character" : $0.called) from the first image: the same face, the same body and the same clothes, in the same style. " } ?? ""
        // Drehbuch: Ausschnitt, Ort und Licht stehen schon im Bild-Prompt
        let text = e.path.scenario ? "\(char)\(cap(action)).\(full)" : "\(char)\(e.frame(i)): \(action).\(setting) \(light)\(full)"
        return StartImageOwn(prompt: text, references: one?.chosen.map { [$0] } ?? [], cast: !seen.isEmpty && one == nil)
    }

    // MARK: Video

    /// Wer spricht, im Video-Prompt: beim Namen; sind mehrere im Bild, mit einem Merkmal, sonst weiß das Videomodell nicht, wessen Mund
    /// sich bewegt
    private static func called(_ f: WizardFigure, _ words: WizardWords, among: Int) -> String {
        let first = (words.looks[f.id] ?? "").split(maxSplits: 1, omittingEmptySubsequences: false, whereSeparator: { ",.;\n".contains($0) }).first.map(String.init) ?? ""
        let mark = among > 1 ? dot(first) : ""
        let short = !mark.isEmpty && mark.split(whereSeparator: \.isWhitespace).count <= 14 ? CardText.small(mark) : ""
        if f.called.isEmpty { return short.isEmpty ? "The character" : cap(short) }
        return short.isEmpty ? f.called : "\(f.called), \(short),"
    }

    /// lips: Das Videomodell nimmt den Satz als Ton, die Figur spricht ihn im Bild
    static func video(_ e: WizardEntries, _ i: Int, _ words: WizardWords, lips: Bool) -> String {
        let s = e.scenes[i], action = cap(dot(words.actions[i].isEmpty ? words.idea : words.actions[i]))
        let people = e.inScene(i).filter(\.canSpeak), line = s.spoken
        var name = "", only = ""
        if !line.isEmpty {
            switch e.speaker(i) {
            case .narrator: break
            case .other: name = s.speaker.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? "Someone" : cap(s.speaker.trimmingCharacters(in: .whitespacesAndNewlines))
            case .figure(let f):
                name = called(f, words, among: people.count)
                if people.count > 1 { only = " Only \(f.called.isEmpty ? "this character" : f.called) speaks, the others listen." }
            }
        }
        let says = !name.isEmpty && lips
        if e.path.scenario {
            // Drehbuch: Ausschnitt, Ort, Licht, Kamera und Geräusche stehen im Bild-Prompt; der Satz folgt mit Sprecher
            return "\(action)." + (says ? " \(name) says: \"\(line)\"\(only)" : e.lineMode != .none && !line.isEmpty ? " No speech." : "")
        }
        // Allein im Bild spricht sie in die Kamera, zu mehreren miteinander
        let speaks = says ? " \(name) \(people.count > 1 ? "" : "looks into the camera and ")says: \"\(line)\"\(only)" : ""
        // Ein Satz ohne Lippen: Das Video bleibt leise, sonst spräche es womöglich selbst etwas dazu
        let quiet = e.path.lines == .narration || (e.lineMode != .none && !line.isEmpty && !says)
        let sound = quiet ? "Quiet ambient sound, no speech." : says ? "" : "Natural sounds of the scene."
        let place = dot(words.place)
        return ["\(e.frame(i)).", place.isEmpty ? "" : "\(cap(place)).", e.mood.light, "\(action).\(speaks)", steady, sound].filter { !$0.isEmpty }.joined(separator: " ")
    }

    // MARK: Bewegung ausschreiben

    /// Kurzer Text einer Szene, ausgeschrieben: Der Textschreiber sieht das Startbild und nennt nur, was sich wie bewegt (mit dem kurzen
    /// Text blieben Clips von LTX-2.5 fast stehen). Was zu hören ist, steht am Ende des kurzen Texts und bleibt.
    static func moving(_ p: StudioProject, _ s: StudioScene, on server: String) async throws -> String? {
        guard let image = s.params["image_asset_id"]?.stringValue, let at = s.prompt.range(of: steady) else { return nil }
        let motion = try await RemoteExpand.run(server, prompt: s.prompt, target: "video_start", size: (p.settings.width, p.settings.height), style: StudioStyles.of(p, s)?.lead("video") ?? "",
                                                references: [image], here: false).text
        return motion.isEmpty ? nil : motion + s.prompt[at.upperBound...]
    }

    /// Szenen, deren Bewegung vor dem Rechnen ausgeschrieben wird: mit Startbild, ohne Anschluss und ohne vorgegebenen Satz (der steht
    /// wörtlich im Text), nur LTX-2.5 auf dem Server. Drehbuch und Foto haben eigene, gemessene Texte.
    static func toWrite(_ p: StudioProject, _ ids: [String], _ path: WizardPath) -> [(scene: StudioScene, server: String)] {
        guard !path.scenario, !path.photo else { return [] }
        return p.scenes.compactMap { s in
            guard ids.contains(s.id), s.lane == "video", s.chainFrom == nil, s.params.truthy("image_asset_id"), !s.params.truthy("audio_from"), s.prompt.contains(steady),
                  let x = StudioRemote.seat(s), RemoteKit.shared?.model(x.model)?.family == "ltx25" else { return nil }
            return (s, x.server)
        }
    }
}
