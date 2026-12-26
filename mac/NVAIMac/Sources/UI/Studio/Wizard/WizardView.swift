import SwiftUI

/// Assistent im Studio: fragt Schritt für Schritt, was entstehen soll, und legt Projekt, Karten, Szenen und Startbilder an (wie
/// frontend/src/studio/Wizard.tsx). Eingaben und Abläufe liegen in `WizardDesk`, hier steht das Fenster.
struct WizardView: View {
    @ObservedObject var desk: WizardDesk
    let onClose: () -> Void
    /// Die Videos sind abgeschickt
    let onDone: () -> Void

    private var e: WizardEntries { desk.e }
    private var path: WizardPath { e.path }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            head
            Text(help).font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                .padding(.horizontal, 18).padding(.bottom, 8)
            if desk.restored || desk.before != nil { kept }
            Divider()
            ScrollView {
                step.padding(18).frame(maxWidth: .infinity, alignment: .topLeading)
            }
            .id(e.step)  // jeder Schritt beginnt oben
            if let error = desk.error {
                ScrollView { Text(error).font(.callout).foregroundStyle(.red).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading) }
                    .frame(maxHeight: 54).fixedSize(horizontal: false, vertical: true)
                    .padding(.horizontal, 18).padding(.vertical, 6)
            }
            Divider()
            foot
        }
        .frame(width: 800, height: 660)
        .onDisappear { desk.write() }
        .task {
            if let s = WizardDemo.script, !WizardDemo.started {
                WizardDemo.started = true
                await desk.play(s) { $0 ? onDone() : onClose() }
            }
        }
    }

    @ViewBuilder private var step: some View {
        switch e.step {
        case .path: paths
        case .idea: WizardIdeaStep(desk: desk)
        case .character: WizardCastStep(desk: desk)
        case .scenes: WizardScenesStep(desk: desk)
        case .sound: WizardSoundStep(desk: desk)
        case .models: WizardModelsStep(desk: desk)
        case .create: WizardCreateStep(desk: desk, onDone: onDone)
        }
    }

    // MARK: Kopf und Fuß

    private var head: some View {
        HStack(spacing: 10) {
            Text("✨ " + t("Assistent", "Assistant")).font(.title3.weight(.semibold))
            Spacer()
            HStack(spacing: 4) {
                ForEach(WizardStep.allCases, id: \.self) { s in
                    let now = s == e.step, done = s.number < e.step.number
                    Text(s.label).font(.caption.weight(now ? .semibold : .regular))
                        .padding(.horizontal, 8).padding(.vertical, 2)
                        .overlay(Capsule().strokeBorder(now ? Color.green : done ? Color.green.opacity(0.5) : Color.secondary.opacity(0.4), lineWidth: now ? 1.5 : 1))
                        .foregroundStyle(now ? Color.green : done ? Color.primary : Color.secondary)
                        .accessibilityAddTraits(now ? .isSelected : [])
                }
            }
            Spacer()
            Button(action: onClose) { Image(systemName: "xmark") }
                .buttonStyle(.borderless).keyboardShortcut(.cancelAction)
                .accessibilityLabel(t("Schließen", "Close"))
                .help(t("Schließen. Deine Eingaben bleiben gemerkt, Angelegtes bleibt im Studio.", "Close. Your entries are kept, everything created stays in the Studio."))
        }
        .padding(.horizontal, 18).padding(.top, 14).padding(.bottom, 8)
    }

    private var kept: some View {
        HStack(spacing: 6) {
            Text(desk.before != nil ? t("Neu begonnen.", "Started over.") : t("Deine Eingaben vom letzten Mal sind noch da.", "Your entries from last time are still here."))
                .foregroundStyle(.secondary)
            Button(desk.before != nil ? t("Eingaben zurückholen", "Bring my entries back") : t("Neu beginnen", "Start over")) {
                if desk.before != nil { desk.bringBack() } else { desk.startOver() }
            }
            .buttonStyle(.link).disabled(desk.busy != nil)
        }
        .font(.callout).padding(.horizontal, 18).padding(.bottom, 8)
    }

    private var foot: some View {
        HStack {
            Button("← " + t("Zurück", "Back")) { desk.e.step = WizardStep.allCases[e.step.number - 1] }
                .disabled(e.step == .path || desk.busy != nil || (e.step == .create && !e.board.isEmpty))
            Spacer()
            Text(t("Schritt \(e.step.number + 1) von \(WizardStep.allCases.count)", "Step \(e.step.number + 1) of \(WizardStep.allCases.count)")).font(.callout).foregroundStyle(.secondary)
            Spacer()
            if e.step != .create {
                Button(t("Weiter", "Next") + " →") { desk.e.step = WizardStep.allCases[e.step.number + 1] }
                    .buttonStyle(.borderedProminent).tint(.green).keyboardShortcut(.defaultAction)
                    .disabled(!e.canNext || desk.busy != nil)
            }
        }
        .padding(.horizontal, 18).padding(.vertical, 10)
    }

    // MARK: Hilfe

    private var help: String {
        let video = desk.plan?.models[.video], music = desk.plan?.models[.music]
        switch e.step {
        case .path: return t("Wähle, was für ein Video es werden soll. Du kannst alles später im Studio ändern.", "Choose what kind of video you want. You can change everything in the Studio later.")
        case .idea: return t("Stil und Stimmung gelten für alle Szenen, so passt am Ende alles zusammen.", "Style and mood apply to every scene, so everything fits together in the end.")
        case .character: return path.photo ? faceHelp : path.needsCast
            ? t("Wer spielt mit? Neue Figuren beschreibst du und wählst einen Entwurf; fertige nimmst du als Karte oder LoRA. So sieht jede in jeder Szene gleich aus.",
                "Who is in it? You describe new characters and choose a draft; finished ones you take as a card or LoRA. That way each looks the same in every scene.")
            : t("Spielt jemand mit? Neue Figuren beschreibst du und wählst einen Entwurf; fertige nimmst du als Karte oder LoRA. So sieht jede in jeder Szene gleich aus. Ohne Figur geht es gleich weiter zu den Szenen.",
                "Is anyone in it? You describe new characters and choose a draft; finished ones you take as a card or LoRA. That way each looks the same in every scene. Without a character you go straight on to the scenes.")
        case .scenes:
            let long = WizardModels.lengths(video, short: path.scenario)
            let span = "\(Int(long.first ?? 3))", to = "\(Int(long.last ?? 4))"
            return t("Wie viele Szenen? Nimm einen Vorschlag oder bestimme die Anzahl selbst. Eine Szene ist eine Einstellung von \(span) bis \(to) Sekunden; eine klare Handlung je Szene klappt am besten.",
                     "How many scenes? Take a suggestion or choose the number yourself. A scene is one shot of \(span) to \(to) seconds; one clear action per scene works best.")
        case .sound:
            let made = e.music && music?.server != nil
                ? t("Die Stimme entsteht auf deinem Mac, die Musik auf „\(music?.place ?? "")“.", "The voice is made on your Mac, the music on \"\(music?.place ?? "")\".")
                : t("Stimme und Musik entstehen auf deinem Mac.", "Voice and music are made on your Mac.")
            return video?.sound == true ? made + " " + t("Geräusche macht das Videomodell selbst.", "The video model makes the sounds by itself.") : made
        case .models: return t("Vorgewählt sind die besten Modelle, die hier rechnen können; je Aufgabe kannst du ein anderes wählen. Die besten brauchen länger, sehen aber am besten aus.",
                               "The best models that can compute here are preselected; you can pick another one for each task. The best ones take longer but look best.")
        case .create: return t("Zuerst die Startbilder: Sie gehen schnell und legen fest, wie jede Szene aussieht. Gefällt eins nicht, nimm das andere; „↻ Neu“ rechnet zwei neue.",
                               "Start images first: they are quick and decide how each scene looks. If you don't like one, take the other; \"↻ New\" makes two new ones.")
        }
    }

    private var faceHelp: String {
        let there = [WizardRole.image, .video].compactMap { desk.plan?.models[$0] }.first { $0.server != nil }
        let loops = desk.plan?.models[.video]?.loop == true
        return t("Ein Foto von Kopf und Schultern, frontal und gut beleuchtet, trifft das Gesicht am besten.", "A head-and-shoulders photo, frontal and well lit, gets the face best.") + " "
            + (loops ? t("Damit es im ganzen Clip gleich bleibt, endet jeder Clip wieder im Startbild; ein bewegter Hintergrund (Wasser, Rauch) steht dann eher still.",
                         "To keep it the same through the whole clip, every clip ends in its start image again; a moving background (water, smoke) then tends to stand still.") + " " : "")
            + (there.map { t("Zum Rechnen geht das Foto auf „\($0.place)“ und wird dort danach gelöscht.", "For the computation the photo goes to \"\($0.place)\" and is deleted there afterwards.") }
                ?? t("Das Foto bleibt auf deinem Mac.", "The photo stays on your Mac."))
    }

    // MARK: Weg

    private var paths: some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: 230), spacing: 10)], spacing: 10) {
            ForEach(WizardPath.all, id: \.id) { p in
                let list = p.scenes(short: e.short), on = p.id == e.pathID
                Button { desk.choose(p.id) } label: {
                    VStack(alignment: .leading, spacing: 5) {
                        Text(p.icon).font(.title2)
                        Text(p.title).font(.headline)
                        Text(p.text).font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                        Spacer(minLength: 0)
                        let s = Int(list.reduce(0) { $0 + $1.seconds })
                        Text(t("\(list.count) Szenen · ≈ \(s) s", "\(list.count) scenes · ≈ \(s) s")).font(.caption).foregroundStyle(.secondary)
                    }
                    .frame(maxWidth: .infinity, minHeight: 136, alignment: .topLeading)
                    .padding(12)
                    .wizardFrame(on)
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(on ? .isSelected : [])
            }
        }
    }
}

// MARK: - Idee

private struct WizardIdeaStep: View {
    @ObservedObject var desk: WizardDesk
    private var e: WizardEntries { desk.e }

    var body: some View {
        let path = e.path
        VStack(alignment: .leading, spacing: 14) {
            WizardField(path.scenario ? t("Das ganze Szenario: Was passiert der Reihe nach? In jeder Sprache, gern mit Absätzen.", "The whole scenario: what happens in order? In any language, paragraphs welcome.")
                        : t("Worum geht es? Ein, zwei Sätze reichen.", "What is it about? One or two sentences are enough.")) {
                WizardText.Field(path.idea ?? t("z. B. Ein müder Hase zieht eine alte, fast leere Batterie durch die Dunkelheit.", "e.g. A tired rabbit drags an old, almost empty battery through the dark."),
                                 text: $desk.e.idea, lines: path.scenario ? 7...12 : 2...4)
            }
            if path.scenario {
                WizardField(t("Länge des Films", "Length of the film")) {
                    HStack(spacing: 6) {
                        ForEach(WizardPath.scenarioLengths, id: \.self) { n in
                            FlowToggle(label: n < 60 ? "\(n) s" : "\(n / 60) min", on: e.targetSeconds == n) { desk.e.targetSeconds = n }
                        }
                        NumSlider(label: "", value: Double(e.targetSeconds), range: 8...300, step: 1, reset: 60, unit: " s") { desk.e.targetSeconds = Int($0) }
                            .frame(maxWidth: 300)
                    }
                    let n = max(1, Int((Double(e.targetSeconds) / 4).rounded()))
                    WizardNote(t("Rund \(n) Clips. Jeder fertige Clip bleibt im Projekt; nach einem Absturz rechnet „Erzeugen“ nur, was fehlt.",
                                 "About \(n) clips. Every finished clip stays in the project; after a crash \"Generate\" renders only what is missing."))
                }
            } else {
                WizardField(t("Wo spielt es? (gilt für alle Szenen)", "Where does it take place? (for all scenes)")) {
                    WizardText.Field(t("z. B. ein diffuser schwarzer Raum, nur eine dünne weiße Linie am Boden", "e.g. a diffuse black void with a thin white line on the floor"), text: $desk.e.place, lines: 1...3)
                }
            }
            WizardField(t("Stil", "Style")) {
                if path.photo {
                    WizardNote(t("Realfilm: Hier bleibt das Gesicht echt. Als Trickfigur geht es auch: „Animation“, „Figur spricht“ oder „Kurzgeschichte“ wählen und das Foto dort als Vorlage nehmen.",
                                 "Live action: the face stays real here. As a cartoon character: choose \"Animation\", \"A character speaks\" or \"A short story\" and use the photo as the reference there."))
                } else {
                    StyleTiles(value: e.style, first: desk.hasLook ? NoStyle(label: t("Wie das Projekt: \(look)", "As the project: \(look)"), preview: desk.owner?.filmStyle?.id ?? "") : nil) { desk.e.style = $0 }
                }
            }
            WizardField(t("Stimmung (Licht und Musik)", "Mood (light and music)")) {
                Picker("", selection: $desk.e.mood) { ForEach(WizardMood.allCases) { Text($0.label).tag($0) } }.pickerStyle(.segmented).labelsHidden()
            }
            // Eingefügt gilt das Format des Projekts
            if !desk.inserting {
                WizardField(t("Format", "Format")) {
                    Picker("", selection: $desk.e.portrait) {
                        Text(t("Quer 16:9 (YouTube)", "Landscape 16:9 (YouTube)")).tag(false)
                        Text(t("Hochkant 9:16 (Shorts, TikTok, Reels)", "Portrait 9:16 (Shorts, TikTok, Reels)")).tag(true)
                    }
                    .pickerStyle(.segmented).labelsHidden()
                }
            }
        }
    }

    private var look: String { desk.owner?.filmStyle?.label ?? "" }
}

// MARK: - Bausteine

struct WizardField<Content: View>: View {
    let label: String
    let content: Content

    init(_ label: String, @ViewBuilder content: () -> Content) {
        self.label = label
        self.content = content()
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(label).font(.callout).foregroundStyle(.secondary)
            content
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

struct WizardNote: View {
    let text: String
    var warn = false
    init(_ text: String, warn: Bool = false) { self.text = text; self.warn = warn }
    var body: some View {
        Text(text).font(.callout).foregroundStyle(warn ? Color.orange : .secondary).fixedSize(horizontal: false, vertical: true)
    }
}

/// Größere Auswahl mit Erklärung: umrandet, nie gefüllt
struct WizardOption: View {
    let title: String
    var note = ""
    let on: Bool
    var width: CGFloat?
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(.callout.weight(.semibold))
                if !note.isEmpty { Text(note).font(.caption).foregroundStyle(.secondary) }
            }
            .frame(minWidth: width, alignment: .leading)
            .padding(.horizontal, 10).padding(.vertical, 6)
            .wizardFrame(on)
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(on ? .isSelected : [])
    }
}

extension View {
    func wizardFrame(_ on: Bool) -> some View {
        background(RoundedRectangle(cornerRadius: 9).fill(Color.secondary.opacity(0.07)))
            .overlay(RoundedRectangle(cornerRadius: 9).strokeBorder(on ? Color.green : Color.secondary.opacity(0.3), lineWidth: on ? 2 : 1))
            .contentShape(RoundedRectangle(cornerRadius: 9))
    }
}

extension WizardText {
    /// Textfeld, das mit dem Text wächst und danach rollt
    struct Field: View {
        let prompt: String
        @Binding var text: String
        var lines: ClosedRange<Int>

        init(_ prompt: String, text: Binding<String>, lines: ClosedRange<Int> = 2...4) {
            self.prompt = prompt
            _text = text
            self.lines = lines
        }

        var body: some View {
            TextField("", text: $text, prompt: Text(prompt), axis: .vertical).lineLimit(lines).textFieldStyle(.roundedBorder)
        }
    }
}
