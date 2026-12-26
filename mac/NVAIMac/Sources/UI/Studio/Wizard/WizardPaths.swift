import Foundation

/// Vorlagen des Assistenten im Studio (wie PATHS in frontend/src/studio/Wizard.tsx): welche Szenen ein Video braucht, was
/// hineingehört und wer spricht.
enum WizardPathID: String, CaseIterable, Identifiable, Codable, Sendable {
    case oneshot, story, scenario, narration, character, face, animation
    var id: String { rawValue }
}

/// Wie gesprochene Sätze klingen: gar nicht, aus dem Mund einer Figur oder von einem Sprecher aus dem Off
enum WizardLines: String, Codable, Sendable { case none, lipsync, narration }

/// Figur: nötig (spricht in die Kamera, Gesicht aus dem Foto), üblich (vorgewählt, ohne geht auch) oder freiwillig
enum WizardNeed: Sendable { case required, usual, optional }

struct WizardHint: Sendable {
    let framing: WizardFraming
    let seconds: Double
    let text: String

    init(_ framing: WizardFraming, _ seconds: Double, _ de: String, _ en: String) {
        self.framing = framing
        self.seconds = seconds
        text = t(de, en)
    }
}

/// Szenen für eine Anzahl: Anfang und Ende stehen fest, dazwischen die Mitte in dieser Reihenfolge, danach `more` (bekommt die
/// Nummer der Szene in der Mitte, ab 1); eine einzelne Szene hat einen eigenen Hinweis.
struct WizardArc {
    let single: WizardHint
    let first: WizardHint
    let middle: [WizardHint]
    let more: (Int) -> WizardHint
    let last: WizardHint

    func hints(_ n: Int) -> [WizardHint] {
        if n <= 1 { return [single] }
        return [first] + (0..<(n - 2)).map { k in k < middle.count ? middle[k] : more(k + 1) } + [last]
    }
}

/// Eine Szene im Assistenten
struct WizardScene: Codable, Identifiable, Equatable, Sendable {
    var id = UUID().uuidString
    var framing: WizardFraming
    var seconds: Double
    var hint: String
    var action = ""
    var line = ""
    /// Drehbuch: schließt ohne Schnitt an die Einstellung davor an; Schnitt nach vier Anschlüssen gegen Drift
    var cont = false
    var reanchor = false
    /// Text aus dem Drehbuch: fertiger englischer Bild-Prompt, bleibt wörtlich
    var ready = false
    /// Wer laut KI spricht (Name)
    var speaker = ""
    /// Wer im Bild ist (Kennungen der Figuren); nil = aus dem Text
    var seen: [String]?
    /// Wer den Satz sagt: Kennung, „narrator“ oder „other“; nil = aus dem Text
    var who: String?

    init(_ h: WizardHint) {
        framing = h.framing
        seconds = h.seconds
        hint = h.text
    }

    /// Steht schon etwas darin, das der Nutzer oder die KI schrieb?
    var filled: Bool { !(action + line).trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
    var spoken: String { line.trimmingCharacters(in: .whitespacesAndNewlines) }
}

struct WizardPath {
    let id: WizardPathID
    let icon: String
    let title: String
    let text: String
    let need: WizardNeed
    let lines: WizardLines
    /// Eine durchgehende Einstellung: Jeder Clip setzt den davor fort
    var chain = false
    /// Gesicht aus einem Foto: Das Porträt ist Vorlage jedes Startbilds, jeder Clip endet wieder im Startbild
    var photo = false
    /// Langes Video aus einem Szenario: Das Drehbuch schreibt die KI, Schnitte und Anschlüsse gemischt
    var scenario = false
    let style: String
    /// Vorschläge für die Anzahl der Szenen: kurz, empfohlen (Vorgabe), länger
    let counts: [Int]
    /// Beispiel im Schritt „Idee“, wenn es nicht um eine Figur geht
    var idea: String? = nil
    let arc: (_ cast: Bool) -> WizardArc

    /// Höchstens so viele Szenen im Assistenten (im Studio gehen mehr); ein Szenario bis fünf Minuten
    static let maxScenes = 20
    static let maxShots = 75
    static let scenarioLengths = [30, 60, 120, 180]
    /// Nach so vielen Anschlüssen kommt ein Schnitt mit neuem Startbild (wie scenario.py)
    static let maxChain = 4

    var most: Int { scenario ? Self.maxShots : Self.maxScenes }
    var needsCast: Bool { need == .required }
    var castByDefault: Bool { need != .optional }

    /// Szenen für eine Anzahl, ohne Angabe die empfohlene; `cast` false: Hinweise ohne Figur; `short`: eine Sekunde kürzer, für die
    /// Videomodelle dieses Macs
    func scenes(_ n: Int? = nil, cast: Bool = true, short: Bool = false) -> [WizardScene] {
        arc(cast).hints(n ?? counts[1]).map { h in
            var s = WizardScene(h)
            if short { s.seconds = max(3, h.seconds - 1) }
            return s
        }
    }

    /// Anzahl ändern, ohne Geschriebenes zu verlieren: Ist noch nichts geschrieben, passen die Hinweise neu zur Anzahl; sonst
    /// kommen neue Szenen vor die letzte (das Ende bleibt das Ende), und entfernt werden nur leere, zuerst aus der Mitte von
    /// hinten. Sind zu viele beschrieben, bleibt die Liste länger.
    func resized(_ list: [WizardScene], to n: Int, cast: Bool, short: Bool = false) -> [WizardScene] {
        let tpl = scenes(n, cast: cast, short: short)
        if !list.contains(where: \.filled) { return tpl }
        if list.count == 1, n > 1 { return [list[0]] + tpl.dropFirst() }
        var out = list
        while out.count < n { out.insert(tpl[out.count - 1], at: out.count - 1) }
        while out.count > n {
            let order = Array(stride(from: out.count - 2, through: 1, by: -1)) + [out.count - 1, 0]
            guard let i = order.first(where: { $0 < out.count && !out[$0].filled }) else { break }
            out.remove(at: i)
        }
        return out
    }

    /// Geschriebenes in die Szenen eines anderen Wegs mitnehmen. Drehbuch-Texte nicht: Sie sind fertige Bild-Prompts, die anderen
    /// Wege setzen Ausschnitt, Ort und Licht selbst davor.
    func carry(_ from: [WizardScene], of was: WizardPath, cast: Bool, short: Bool = false) -> [WizardScene] {
        guard !was.scenario, !scenario, from.contains(where: \.filled) else { return scenes(cast: cast, short: short) }
        var out = scenes(from.count, cast: cast, short: short)
        for (i, s) in from.enumerated() where i < out.count {
            out[i].action = s.action
            out[i].line = lines == .none ? "" : s.line
            out[i].framing = s.framing
            out[i].seconds = s.seconds
        }
        return out
    }

    static var all: [WizardPath] { WizardPathID.allCases.map(make) }

    static func make(_ id: WizardPathID) -> WizardPath {
        switch id {
        case .oneshot: return oneshot
        case .story: return story
        case .scenario: return scenarioPath
        case .narration: return narration
        case .character: return character
        case .face: return face
        case .animation: return animation
        }
    }

    private static var oneshot: WizardPath {
        WizardPath(id: .oneshot, icon: "🌅", title: t("Eine durchgehende Einstellung", "One continuous shot"),
                   text: t("Ein Moment ohne Schnitt, aus verbundenen Clips. Gut für Orte, Stimmungen, ein Produkt.",
                           "One moment without a cut, made of joined clips. Good for places, moods, a product."),
                   need: .optional, lines: .none, chain: true, style: "film", counts: [2, 3, 4],
                   idea: t("z. B. Ein Morgen an einem stillen See: Nebel, dann bricht die Sonne durch.", "e.g. A morning at a quiet lake: mist, then the sun breaks through."),
                   arc: { _ in
            WizardArc(single: WizardHint(.wide, 5, "Was sieht man, was passiert? z. B. „Nebel liegt über einem stillen See, die Sonne bricht durch.“",
                                         "What do we see, what happens? e.g. \"Mist lies over a quiet lake, the sun breaks through.\""),
                      first: WizardHint(.wide, 5, "Anfang: Was sieht man zuerst? z. B. „Nebel liegt über einem stillen See im Morgenlicht.“",
                                        "Start: what do we see first? e.g. \"Mist lies over a quiet lake in the morning light.\""),
                      middle: [WizardHint(.wide, 5, "Weiter: Was passiert dann? z. B. „Die Sonne bricht durch, ein Ruderboot treibt ins Bild.“",
                                          "Next: what happens then? e.g. \"The sun breaks through, a rowing boat drifts into view.\"")],
                      more: { _ in WizardHint(.wide, 5, "Weiter: Was passiert dann?", "Next: what happens then?") },
                      last: WizardHint(.wide, 5, "Ende: Wie hört der Moment auf? z. B. „Ein Reiher fliegt auf, das Licht wird golden.“",
                                       "End: how does the moment end? e.g. \"A heron takes off, the light turns golden.\""))
        })
    }

    private static var story: WizardPath {
        WizardPath(id: .story, icon: "🎬", title: t("Kurzgeschichte in Szenen", "A short story in scenes"),
                   text: t("Mehrere Einstellungen wie in einem Kurzfilm: Einführung, Handlung, Ende.", "Several shots like a short film: introduction, action, ending."),
                   need: .usual, lines: .lipsync, style: "film", counts: [3, 5, 8], arc: { cast in
            func h(_ f: WizardFraming, _ s: Double, _ de: String, _ en: String, _ noneDE: String, _ noneEN: String) -> WizardHint {
                cast ? WizardHint(f, s, de, en) : WizardHint(f, s, noneDE, noneEN)
            }
            let middle = [
                h(.medium, 5, "Handlung: Was tut die Figur?", "Action: what does the character do?", "Handlung: Was passiert?", "Action: what happens?"),
                h(.close, 5, "Reaktion: Was fühlt sie? Hier passt ein Satz.", "Reaction: what does it feel? A line fits here.",
                  "Nah dran: Was sieht man aus der Nähe?", "Close up: what do we see up close?"),
                h(.detail, 4, "Detail: ein wichtiger Gegenstand oder eine Hand.", "Detail: an important object or a hand.",
                  "Detail: ein wichtiger Gegenstand.", "Detail: an important object."),
                WizardHint(.medium, 5, "Wendung: Etwas Unerwartetes passiert.", "Twist: something unexpected happens."),
                WizardHint(.close, 5, "Höhepunkt: der entscheidende Moment.", "Climax: the decisive moment."),
                WizardHint(.medium, 5, "Auflösung: Wie geht es aus?", "Resolution: how does it turn out?"),
            ]
            return WizardArc(single: h(.medium, 5, "Die ganze Geschichte in einer Einstellung: Wer tut was?", "The whole story in one shot: who does what?",
                                       "Die ganze Geschichte in einer Einstellung: Was passiert?", "The whole story in one shot: what happens?"),
                             first: h(.wide, 5, "Einführung: Wo sind wir, wer ist da?", "Introduction: where are we, who is there?",
                                      "Einführung: Wo sind wir, was sieht man?", "Introduction: where are we, what do we see?"),
                             middle: middle, more: { _ in WizardHint(.medium, 5, "Was passiert dann?", "What happens then?") },
                             last: WizardHint(.wide, 5, "Ende: ein ruhiges Schlussbild.", "Ending: a quiet final image."))
        })
    }

    private static var scenarioPath: WizardPath {
        WizardPath(id: .scenario, icon: "📜", title: t("Langes Video aus einem Szenario", "A long video from a scenario"),
                   text: t("Du schreibst die ganze Handlung und die Länge. Die KI teilt sie in Clips von 3 bis 5 s, Anschlüsse laufen weiter, und nach einem Absturz geht es beim letzten fertigen Clip weiter.",
                           "You write the whole story and the length. The AI splits it into clips of 3 to 5 s, continuations run on, and after a crash it carries on from the last finished clip."),
                   need: .optional, lines: .lipsync, scenario: true, style: "film", counts: [8, 15, 30],
                   idea: t("z. B. Ein alter Fischer rudert im Morgennebel hinaus. Er wirft sein Netz aus, ein Sturm zieht auf, er kämpft sich zurück. Im Hafen wartet seine Enkelin mit einer Laterne.",
                           "e.g. An old fisherman rows out in the morning mist. He casts his net, a storm comes up, he fights his way back. His granddaughter waits in the harbor with a lantern."),
                   arc: { _ in
            let start = WizardHint(.medium, 4, "Erste Einstellung: „Drehbuch erstellen“ füllt alle aus, oder selbst schreiben.",
                                   "First shot: \"Write the storyboard\" fills them all in, or write it yourself.")
            let then = WizardHint(.medium, 4, "Was passiert dann?", "What happens then?")
            return WizardArc(single: start, first: start, middle: [], more: { _ in then }, last: then)
        })
    }

    private static var narration: WizardPath {
        WizardPath(id: .narration, icon: "🎙", title: t("Mit Sprecher", "With a narrator"),
                   text: t("Eine Stimme erzählt, dazu passende Bilder in Bewegung. Gut für Erklärvideos und kleine Dokus.",
                           "A voice tells the story over matching moving pictures. Good for explainers and small documentaries."),
                   need: .optional, lines: .narration, style: "film", counts: [3, 4, 6],
                   idea: t("z. B. Wie aus einer Kaffeebohne ein Espresso wird.", "e.g. How a coffee bean becomes an espresso."), arc: { _ in
            WizardArc(single: WizardHint(.wide, 5, "Das Bild zum Text: was man sieht, während der Sprecher erzählt.", "The picture for the text: what we see while the narrator talks."),
                      first: WizardHint(.wide, 5, "Einstieg: ein Bild, das neugierig macht.", "Opening: a picture that makes you curious."),
                      middle: [WizardHint(.medium, 5, "Punkt 1: was gezeigt wird, während der Sprecher erzählt.", "Point 1: what we see while the narrator talks.")],
                      more: { k in WizardHint(.medium, 5, "Punkt \(k).", "Point \(k).") },
                      last: WizardHint(.wide, 5, "Schluss: ein Bild zum Nachklingen.", "Ending: a picture that lingers."))
        })
    }

    private static var character: WizardPath {
        WizardPath(id: .character, icon: "🗣", title: t("Figur spricht", "A character speaks"),
                   text: t("Eine Figur spricht in die Kamera. Gut für Begrüßungen und kurze Botschaften.", "A character talks into the camera. Good for greetings and short messages."),
                   need: .required, lines: .lipsync, style: "anim3d", counts: [1, 3, 5], arc: { _ in
            WizardArc(single: WizardHint(.medium, 5, "Begrüßung und Botschaft in einem: Was sagt sie?", "Greeting and message in one: what does it say?"),
                      first: WizardHint(.medium, 5, "Begrüßung: Wie fängt sie an?", "Greeting: how does it start?"),
                      middle: [WizardHint(.medium, 5, "Die Botschaft.", "The message.")],
                      more: { _ in WizardHint(.medium, 5, "Noch ein Gedanke.", "One more thought.") },
                      last: WizardHint(.close, 5, "Abschluss: ein letzter Satz, ein Lächeln.", "Ending: a last line, a smile."))
        })
    }

    private static var face: WizardPath {
        WizardPath(id: .face, icon: "📷", title: t("Gesicht aus einem Foto", "A face from a photo"),
                   text: t("Ein Porträtfoto wird zur Hauptfigur: in einer Rolle, an einem Ort, mit Bewegung und Stimme.",
                           "A portrait photo becomes the main character: in a role, at a place, with movement and voice."),
                   need: .required, lines: .lipsync, photo: true, style: "film", counts: [1, 3, 5], arc: { _ in
            WizardArc(single: WizardHint(.medium, 5, "Wo ist die Person, was tut sie? Gern mit einem Satz.", "Where is the person, what does it do? A line works well here."),
                      first: WizardHint(.medium, 5, "Erste Einstellung: Wo ist die Person, was tut sie?", "First shot: where is the person, what does it do?"),
                      middle: [], more: { _ in WizardHint(.medium, 5, "Was passiert dann?", "What happens next?") },
                      last: WizardHint(.close, 5, "Nah aufs Gesicht, gern mit einem Satz.", "Close on the face, a line works well here."))
        })
    }

    private static var animation: WizardPath {
        WizardPath(id: .animation, icon: "🎨", title: t("Animation", "Animation"),
                   text: t("Gezeichnet oder als 3D-Animation, mit eigener Figur oder ohne. Ein kleiner Gag oder eine Geschichte.",
                           "Drawn or as 3D animation, with a character of your own or without. A small gag or a story."),
                   need: .usual, lines: .lipsync, style: "cartoon", counts: [3, 4, 6], arc: { cast in
            func h(_ f: WizardFraming, _ s: Double, _ de: String, _ en: String, _ noneDE: String, _ noneEN: String) -> WizardHint {
                cast ? WizardHint(f, s, de, en) : WizardHint(f, s, noneDE, noneEN)
            }
            let middle = [
                WizardHint(.medium, 5, "Handlung: Was passiert?", "Action: what happens?"),
                h(.close, 4, "Reaktion, gern mit einem Satz.", "Reaction, a line works well here.", "Nah dran: Was sieht man aus der Nähe?", "Close up: what do we see up close?"),
                WizardHint(.medium, 5, "Es geht schief: Was passiert Unerwartetes?", "It goes wrong: what unexpected thing happens?"),
                h(.close, 4, "Noch eine Reaktion.", "Another reaction.", "Noch ein Blick aus der Nähe.", "Another look up close."),
            ]
            return WizardArc(single: WizardHint(.medium, 5, "Der ganze Gag in einer Einstellung.", "The whole gag in one shot."),
                             first: h(.wide, 5, "Einführung: die Figur in ihrer Welt.", "Introduction: the character in its world.",
                                      "Einführung: Wo sind wir, was sieht man?", "Introduction: where are we, what do we see?"),
                             middle: middle, more: { _ in WizardHint(.medium, 5, "Was passiert dann?", "What happens then?") },
                             last: WizardHint(.wide, 5, "Ende: die Pointe oder ein stilles Schlussbild.", "Ending: the punchline or a quiet final image."))
        })
    }
}
