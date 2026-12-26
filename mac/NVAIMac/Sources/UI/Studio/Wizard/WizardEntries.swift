import Foundation

enum WizardStep: String, CaseIterable, Codable, Sendable {
    case path, idea, character, scenes, sound, models, create

    var label: String {
        switch self {
        case .path: return t("Weg", "Path")
        case .idea: return t("Idee", "Idea")
        case .character: return t("Figuren", "Characters")
        case .scenes: return t("Szenen", "Scenes")
        case .sound: return t("Ton", "Sound")
        case .models: return t("Modelle", "Models")
        case .create: return t("Los", "Go")
        }
    }
    var number: Int { Self.allCases.firstIndex(of: self)! }
}

/// Startbild einer Szene, die der Assistent angelegt hat
struct WizardBoardRow: Codable, Equatable, Identifiable, Sendable {
    /// Szene im Projekt
    var id: String
    /// Womit das Startbild entsteht; nil = setzt die Szene davor fort
    var own: StartImageOwn?
}

/// Was der Assistent im Projekt angelegt hat; ein neuer Versuch räumt es zuerst weg
struct WizardMade: Codable, Equatable, Sendable {
    var scenes: [String] = []
    var characters: [String] = []
    var isEmpty: Bool { scenes.isEmpty && characters.isEmpty }
}

/// Eingaben eines Wegs, während ein anderer gewählt ist
struct WizardParked: Codable, Equatable, Sendable {
    var scenes: [WizardScene]
    var style: String
    var useCharacter: Bool
    var music: Bool
    var storyNote: String?
}

/// Alles, was im Assistenten eingegeben ist. Bleibt gespeichert, bis die Videos laufen: Das Fenster darf zwischendurch zugehen.
struct WizardEntries: Codable, Equatable, Sendable {
    var step = WizardStep.path
    var pathID = WizardPathID.story
    var idea = ""
    var place = ""
    /// Kennung aus StudioStyles; leer = wie das Projekt, in das eingefügt wird
    var style = "film"
    var mood = WizardMood.dramatic
    var portrait = false
    var useCharacter = true
    var cast = [WizardFigure()]
    var scenes: [WizardScene] = []
    /// Kürzere Szenen, weil die Videos auf diesem Mac entstehen
    var short = false
    /// Szenario: gewünschte Länge, und was das Drehbuch zuletzt lieferte
    var targetSeconds = 60
    var storyNote: String?
    /// Stimme aus dem Off und aller, die keine Figur der Liste sind
    var narrator = WizardVoicePick(.calmMale)
    var language = "auto"
    var music = true
    /// ohne eigene Wahl der Vorschlag der Stimmung; musicText = eigener oder geänderter Prompt
    var musicPick: String?
    var musicText: String?
    /// Weg für die Videos: best, draft, fast
    var quality = "best"
    /// Eigene Modellwahl je Aufgabe (WizardRole)
    var choice: [String: String] = [:]
    var board: [WizardBoardRow] = []
    /// Projekt, in dem schon etwas angelegt ist
    var project: String?
    var made = WizardMade()
    var parked: [String: WizardParked] = [:]

    init(_ id: WizardPathID = .story, step: WizardStep = .path, portrait: Bool = false, short: Bool = false) {
        let p = WizardPath.make(id)
        pathID = id
        self.step = step
        self.portrait = portrait
        style = p.style
        useCharacter = p.castByDefault
        self.short = short
        scenes = p.scenes(cast: p.castByDefault, short: short)
        language = SpeechCatalog.languages.contains(Lang.current.rawValue) ? Lang.current.rawValue : "auto"
    }
}

extension WizardEntries {
    var path: WizardPath { WizardPath.make(pathID) }
    var characterOn: Bool { path.needsCast || useCharacter }
    /// Wie die Sätze klingen: Ohne Figur spricht niemand im Bild, dann liest sie ein Sprecher aus dem Off
    var lineMode: WizardLines { path.lines == .lipsync && !characterOn ? .narration : path.lines }
    /// Gesicht aus einem Foto: die erste neue Figur ist die Person
    var person: WizardFigure? { cast.first { $0.from == .new } }
    /// Wer mitspielt; ein noch leeres Formular zählt nicht
    var figures: [WizardFigure] {
        guard characterOn else { return [] }
        return path.photo ? [person].compactMap { $0 } : cast.filter { !$0.blank }
    }

    /// Wer in der Szene zu sehen ist: angeklickt, sonst wen der Text nennt, sonst alle. Das Drehbuch nennt die Figuren beim Namen:
    /// Eine Einstellung ohne Namen zeigt dort die der Einstellung davor, wenn von „he“ oder „she“ die Rede ist, sonst niemanden
    func inScene(_ i: Int) -> [WizardFigure] {
        let who = figures
        guard scenes.indices.contains(i) else { return [] }
        let s = scenes[i]
        if path.photo { return who }
        if let seen = s.seen { return who.filter { seen.contains($0.id) } }
        func named(_ x: WizardScene) -> [WizardFigure] { who.filter { WizardNames.mentions("\(x.action) \(x.speaker)", $0.name) } }
        let here = named(s)
        if !here.isEmpty { return here }
        guard path.scenario, scenes.contains(where: { $0.ready && !named($0).isEmpty }) else { return who }
        return i > 0 && Rx.cached(#"\b(he|she|him|her|his|they|them|their)\b"#).found(s.action) ? inScene(i - 1) : []
    }

    enum Voice: Equatable { case figure(WizardFigure), narrator, other }

    /// Wer den Satz sagt: eine Figur, der Sprecher aus dem Off oder im Drehbuch jemand, der nicht in der Liste steht
    func speaker(_ i: Int) -> Voice {
        let s = scenes[i], who = figures
        guard lineMode == .lipsync, s.who != WizardSpeaker.narrator else { return .narrator }
        if let chosen = who.first(where: { $0.id == s.who }) { return .figure(chosen) }
        let said = s.who == WizardSpeaker.other ? "" : s.speaker.trimmingCharacters(in: .whitespacesAndNewlines)
        if !said.isEmpty {
            if let f = who.first(where: { $0.canSpeak && WizardNames.isSpeaker(said, $0.name) }) { return .figure(f) }
            if Rx.cached(#"^(the\s+)?(narrator|voice[- ]?over|off[- ]?screen)"#).found(said) { return .narrator }
            // Haben alle einen Namen und keiner passt, ist es jemand anderes („the old man“)
            if !who.isEmpty, who.allSatisfy({ !$0.called.isEmpty }) { return .other }
        }
        if s.who == WizardSpeaker.other { return .other }
        return inScene(i).first(where: \.canSpeak).map(Voice.figure) ?? .narrator
    }

    /// Wer etwas sagt, in der Reihenfolge des Films, mit Stimme und Sätzen
    var speakers: [WizardSpeaker] {
        guard path.lines != .none else { return [] }
        var out: [WizardSpeaker] = []
        for (i, s) in scenes.enumerated() where !s.spoken.isEmpty {
            var figure: WizardFigure?
            if case .figure(let f) = speaker(i) { figure = f }
            let key = figure?.id ?? WizardSpeaker.narrator
            if let k = out.firstIndex(where: { $0.id == key }) { out[k].lines.append(s.spoken); continue }
            let name = figure.map { $0.called.isEmpty ? t("Figur", "Character") : $0.called } ?? WizardSpeaker.narratorName
            out.append(WizardSpeaker(id: key, name: name, voice: figure?.voice ?? narrator, lines: [s.spoken], figure: figure))
        }
        return out
    }

    /// Bildausschnitt im Prompt: ohne Figur im Bild ohne Körperteile
    func frame(_ i: Int) -> String { scenes[i].framing.prompt(cast: inScene(i).contains(where: \.canSpeak)) }
    var lines: [String] { path.lines == .none ? [] : scenes.map(\.spoken).filter { !$0.isEmpty } }

    /// Setzt sie die Szene davor fort (dann ohne eigenes Startbild)?
    func continues(_ i: Int) -> Bool { i > 0 && (path.chain || scenes[i].cont) }
    /// Szenen mit eigenem Startbild: bei einer durchgehenden Einstellung nur die erste, im Szenario jeder Schnitt
    func starts(_ list: [WizardScene]) -> Int { path.chain ? 1 : list.enumerated().filter { !($0.element.cont && $0.offset > 0) }.count }
    var seconds: Double { scenes.reduce(0) { $0 + $1.seconds } }

    /// Solange nichts eingetragen ist, rechnet der Plan mit einer neuen Figur
    var planned: [WizardFigure] { !characterOn ? [] : figures.isEmpty ? Array(cast.prefix(1)) : figures }
    var openDrafts: Int { path.photo ? 0 : planned.filter { $0.from == .new && $0.chosen == nil && $0.drafts.isEmpty }.count }

    var usedRoles: [WizardRole] { [.image, .video] + (lines.isEmpty ? [] : [.speech]) + (music ? [.music] : []) }

    var musicPreset: WizardMusic {
        let id = musicPick ?? mood.rawValue
        return WizardMusic.all.first { $0.id == id } ?? WizardMusic.all[0]
    }

    /// Name aus dem ersten Satzteil der Idee (bis . ! ? : ;), lange Namen an einer Wortgrenze gekürzt
    var projectName: String {
        let first = idea.trimmingCharacters(in: .whitespacesAndNewlines).split(whereSeparator: { ".!?:;\n".contains($0) }).first
            .map { $0.trimmingCharacters(in: .whitespaces) } ?? ""
        var name = !first.isEmpty ? first : figures.first?.called ?? ""
        if name.isEmpty { return t("Mein Video", "My video") }
        if name.count > 48 {
            name = String(name.prefix(48))
            if let cut = name.lastIndex(where: { $0 == " " || $0 == "," }) { name = String(name[..<cut]).trimmingCharacters(in: CharacterSet(charactersIn: " ,")) }
        }
        return name
    }

    /// Steht etwas darin, das man nicht noch einmal eintippen will?
    var worthKeeping: Bool {
        func text(_ s: String) -> Bool { !s.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
        return text(idea) || text(place) || cast.contains { !$0.blank } || musicText != nil || !board.isEmpty || !made.scenes.isEmpty
            || scenes.contains(where: \.filled) || parked.values.contains { $0.scenes.contains(where: \.filled) }
    }

    /// Reicht das für den nächsten Schritt?
    var canNext: Bool {
        func text(_ s: String) -> String { s.trimmingCharacters(in: .whitespacesAndNewlines) }
        switch step {
        case .idea: return text(idea).count >= (path.scenario ? 20 : 1)
        case .character:
            if path.photo { return person?.ref != nil && !(text(person?.look ?? "").isEmpty && (person?.facts ?? [:]).isEmpty) }
            return !characterOn || (!figures.isEmpty && figures.allSatisfy(\.ready))
        case .scenes: return scenes.allSatisfy { !text($0.action).isEmpty }
        default: return true
        }
    }

    /// Je Zeile eine Figur, „Name: Aussehen“, für Vorschlag und Drehbuch
    var people: String { figures.map(\.line).filter { !$0.isEmpty }.joined(separator: "\n") }

    // MARK: Ändern

    /// Weg wechseln: Der alte behält seine Szenen, bis man zurückkommt; der neue übernimmt beim ersten Mal, was schon geschrieben ist
    mutating func choose(_ id: WizardPathID, projectLook: Bool = false) {
        guard id != pathID else { return }
        let was = path, p = WizardPath.make(id), back = parked[id.rawValue], cast = back?.useCharacter ?? p.castByDefault
        parked[pathID.rawValue] = WizardParked(scenes: scenes, style: style, useCharacter: useCharacter, music: music, storyNote: storyNote)
        // Der gewählte Stil bleibt beim Wechsel; nur wer keinen gewählt hat, bekommt den üblichen
        let picked = !was.photo && style != was.style ? style : nil
        style = p.photo ? p.style : picked ?? back?.style ?? (projectLook ? "" : p.style)
        scenes = back?.scenes ?? p.carry(scenes, of: was, cast: cast, short: short)
        pathID = id
        useCharacter = cast
        storyNote = back?.storyNote
        music = back?.music ?? true
        // Gesicht aus einem Foto: braucht eine Person, auch wenn bisher nur Karten oder LoRAs in der Liste stehen
        if p.photo, person == nil { self.cast.append(WizardFigure(nth: self.cast.count)) }
    }

    /// Das Videomodell rechnet jetzt woanders: Vorgegebene Längen ziehen mit, selbst gewählte bleiben, solange dieser Mac sie schafft
    mutating func lengths(short now: Bool) {
        guard now != short else { return }
        let was = path.scenes(scenes.count, cast: useCharacter, short: short), next = path.scenes(scenes.count, cast: useCharacter, short: now)
        for i in scenes.indices {
            if !path.scenario, scenes[i].seconds == was[i].seconds { scenes[i].seconds = next[i].seconds } else if now { scenes[i].seconds = min(4, scenes[i].seconds) }
        }
        short = now
    }

    /// Anzahl der Szenen; was schon geschrieben ist, bleibt
    mutating func count(_ n: Int) { scenes = path.resized(scenes, to: max(1, min(path.most, n)), cast: characterOn, short: short) }

    /// Mit oder ohne Figur: Die Hinweise der Szenen passen sich an, Geschriebenes bleibt
    mutating func withCast(_ on: Bool) {
        useCharacter = on
        let tpl = path.scenes(scenes.count, cast: on)
        for i in scenes.indices where i < tpl.count { scenes[i].hint = tpl[i].hint }
    }

    /// Das leere Formular vom Anfang weicht, sobald jemand dazukommt
    mutating func add(_ f: WizardFigure) { cast = cast.filter { !$0.blank } + [f] }

    mutating func remove(_ id: String) {
        cast.removeAll { $0.id == id }
        if cast.isEmpty { cast = [WizardFigure()] }
        for i in scenes.indices {
            scenes[i].seen?.removeAll { $0 == id }
            if scenes[i].who == id { scenes[i].who = nil }
        }
    }

    /// Der Entwurf eines Projekts, das es nicht mehr gibt: Bilder und Aufnahmen lagen in seinem Ordner; Karten aus anderen Projekten,
    /// LoRAs und alles Geschriebene bleiben
    mutating func orphaned(keeping projects: Set<String>) {
        func voiceless(_ v: WizardVoicePick) -> WizardVoicePick { WizardVoicePick(v.preset, card: v.card.flatMap { projects.contains($0.project) ? $0 : nil }) }
        cast = cast.filter { $0.card.map { projects.contains($0.project) } ?? true }.map { f in
            var x = f
            x.ref = nil; x.drafts = []; x.chosen = nil; x.jobs = []
            x.voice = voiceless(f.voice)
            return x
        }
        if cast.isEmpty { cast = [WizardFigure()] }
        narrator = voiceless(narrator)
        project = nil
        made = WizardMade()
        board = []
        if step != .path { step = .idea }
    }

    // MARK: Ablage

    /// Gespeicherte Eingaben lesen: Was eine spätere Fassung dazubekam, hat seine Vorgabe
    static func read(_ saved: JSONValue) -> WizardEntries? {
        let id = saved["pathID"]?.stringValue.flatMap(WizardPathID.init(rawValue:)) ?? .story
        var fresh = WizardEntries(id)
        var figure = WizardFigure()
        figure.card = nil
        fresh.cast = [figure]
        guard let data = try? JSONEncoder().encode(fresh), let base = JSON.parse(data), let list = base["scenes"]?.arrayValue?.first,
              let one = base["cast"]?.arrayValue?.first else { return nil }
        let whole = merged(saved, base, ["cast": one, "scenes": list])
        return (try? JSON.data(whole.any)).flatMap { try? JSONDecoder().decode(WizardEntries.self, from: $0) }
    }

    private static func merged(_ saved: JSONValue, _ base: JSONValue, _ items: [String: JSONValue]) -> JSONValue {
        guard var out = base.objectValue, let own = saved.objectValue else { return saved }
        for (k, v) in own {
            if let each = items[k], let list = v.arrayValue { out[k] = .array(list.map { merged($0, each, items) }) } else { out[k] = out[k].map { merged(v, $0, items) } ?? v }
        }
        return .object(out)
    }
}
