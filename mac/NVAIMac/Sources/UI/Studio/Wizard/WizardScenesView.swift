import SwiftUI

/// Schritt „Szenen“: Anzahl oder Drehbuch, Vorschlag der KI, je Szene Ausschnitt, Länge, Handlung, wer im Bild ist und was gesagt wird
struct WizardScenesStep: View {
    @ObservedObject var desk: WizardDesk

    private var e: WizardEntries { desk.e }
    private var path: WizardPath { e.path }

    var body: some View {
        LazyVStack(alignment: .leading, spacing: 12) {
            if path.scenario { storyboard } else { count; suggestion }
            ForEach(Array(e.scenes.enumerated()), id: \.element.id) { i, s in scene(i, s) }
            if e.scenes.count < path.most {
                Button("+ " + (path.chain ? t("Teil", "Part") : t("Szene", "Scene"))) {
                    var s = WizardScene(path.chain ? WizardHint(.wide, 5, "Weiter: Was passiert dann?", "Next: what happens then?") : WizardHint(.medium, 5, "Was passiert dann?", "What happens then?"))
                    if e.short { s.seconds = 4 }
                    desk.e.scenes.append(s)
                    desk.countNote = nil
                }
                .disabled(desk.busy != nil)
            }
            WizardNote(sum)
        }
    }

    private var sum: String {
        let s = Int(e.seconds), lips = desk.plan?.models[.video]?.lips == true
        return t("Zusammen \(s) s Film", "\(s) s of film in total")
            + (desk.estimate(e.scenes).map { t(", Rechenzeit \(HardwareCatalog.duration($0)).", ", computing time \(HardwareCatalog.duration($0)).") } ?? ".")
            + (e.lineMode == .lipsync
                ? " " + (lips ? t("Ein Satz wird gesprochen, die Lippen folgen ihm. Kurze Sätze wirken am besten.", "A line is spoken and the lips follow it. Short lines work best.")
                         : t("Die Sätze liegen auf der Spur „Stimme“; das gewählte Videomodell bewegt die Lippen nicht dazu.", "The lines go on the \"Voice\" track; the chosen video model does not move the lips to them."))
                : path.lines == .lipsync ? " " + t("Ohne Figur spricht ein Sprecher aus dem Off.", "Without a character a narrator speaks off screen.") : "")
    }

    // MARK: Drehbuch

    private var storyboard: some View {
        let working = desk.busy == "storyboard"
        return WizardField(t("Drehbuch", "Storyboard")) {
            HStack(spacing: 8) {
                Button(working ? t("KI schreibt …", "AI is writing …") : e.scenes.contains(where: \.ready) ? t("Neu erstellen", "Write again") : t("Drehbuch erstellen", "Write the storyboard")) { desk.makeStoryboard() }
                    .buttonStyle(.borderedProminent).tint(.green)
                    .disabled(desk.busy != nil || e.idea.trimmingCharacters(in: .whitespacesAndNewlines).count < 20 || StudioOutline.writer() == nil)
                if working { ProgressView().controlSize(.small) }
            }
            if StudioOutline.writer() == nil { WizardNote(StudioScenario.needs) }
            if working, let stage = desk.stage { WizardNote(stage) }
            if let note = e.storyNote { WizardNote(note) }
            WizardNote(t("„Schließt an“ setzt die Einstellung davor ohne Schnitt fort (die letzten Bilder gehen mit). Nach höchstens vier Anschlüssen kommt ein Schnitt mit neuem Startbild: So driften Gesicht und Farbe nicht weg.",
                         "\"Continues\" carries on from the shot before without a cut (its last frames go along). After at most four continuations there is a cut with a new start image, so face and colour do not drift away."))
        }
    }

    // MARK: Anzahl

    private func label(_ n: Int) -> String {
        path.chain ? t("\(n) \(n == 1 ? "Teil" : "Teile")", "\(n) \(n == 1 ? "part" : "parts")") : t("\(n) \(n == 1 ? "Szene" : "Szenen")", "\(n) \(n == 1 ? "scene" : "scenes")")
    }

    private var count: some View {
        let tags = [t("kurz", "short"), t("empfohlen", "recommended"), t("länger", "longer")]
        return WizardField(path.chain ? t("Wie viele Teile?", "How many parts?") : t("Wie viele Szenen?", "How many scenes?")) {
            HStack(spacing: 8) {
                ForEach(Array(path.counts.enumerated()), id: \.offset) { k, n in
                    let list = path.resized(e.scenes, to: n, cast: e.characterOn, short: e.short), s = Int(list.reduce(0) { $0 + $1.seconds })
                    WizardOption(title: label(n) + " · " + tags[min(k, 2)],
                                 note: t("\(s) s Film", "\(s) s of film") + (desk.estimate(list).map { " · " + HardwareCatalog.duration($0) } ?? ""), on: e.scenes.count == n) { desk.setCount(n) }
                }
                HStack(spacing: 6) {
                    Text(t("Eigene Anzahl", "Custom number")).font(.callout.weight(.semibold))
                    TextField("", value: own, format: .number).textFieldStyle(.roundedBorder).frame(width: 44).accessibilityLabel(t("Eigene Anzahl", "Custom number"))
                    Stepper("", value: own, in: 1...path.most).labelsHidden()
                }
                .padding(.horizontal, 10).frame(minHeight: 44)
                .wizardFrame(!path.counts.contains(e.scenes.count))
                .help(t("1 bis \(path.most)", "1 to \(path.most)"))
            }
            .disabled(desk.busy != nil)
            if let note = desk.countNote { WizardNote(note, warn: true) }
        }
    }

    private var own: Binding<Int> { Binding(get: { e.scenes.count }, set: { if $0 >= 1, $0 <= path.most, $0 != e.scenes.count { desk.setCount($0) } }) }

    // MARK: Vorschlag

    private var suggestion: some View {
        let filled = e.scenes.contains(where: \.filled), working = desk.busy == "outline", writer = StudioOutline.writer()
        return WizardField(t("Was passiert in jeder Szene?", "What happens in each scene?")) {
            HStack(spacing: 8) {
                Button("✨ " + (working ? t("KI schreibt …", "AI is writing …") : filled ? t("Neu vorschlagen", "Suggest again") : t("Szenen vorschlagen", "Suggest the scenes"))) { desk.suggestScenes() }
                    .buttonStyle(.bordered).tint(filled || working ? nil : .green)
                    .disabled(desk.busy != nil || e.idea.trimmingCharacters(in: .whitespacesAndNewlines).count < 3 || writer == nil)
                if desk.outlineBefore != nil, desk.busy == nil {
                    Button(t("Vorherigen Text zurückholen", "Bring back the text before")) { desk.bringOutlineBack() }.buttonStyle(.borderless)
                }
                if working { ProgressView().controlSize(.small) }
            }
            WizardNote(writer == nil ? StudioOutline.needs : working ? desk.stage ?? "" : intro(writer))
        }
    }

    private func intro(_ writer: StudioOutline.Writer?) -> String {
        let read = t("Lies ihn durch und ändere, was du willst, oder schreib alles selbst.", "Read it and change whatever you like, or write everything yourself.")
        if case .server(let id)? = writer, let name = (try? RemoteStore.shared.get(id))?.name {
            return t("Die KI auf „\(name)“ macht aus deiner Idee einen Vorschlag. \(read)", "The AI on \"\(name)\" turns your idea into a suggestion. \(read)")
        }
        return t("Die KI auf deinem Mac macht aus deiner Idee einen Vorschlag. \(read)", "The AI on your Mac turns your idea into a suggestion. \(read)")
    }

    // MARK: Eine Szene

    /// Bindung über die Kennung: Eine gerade entfernte Szene liest nicht mehr ins Leere
    private func value<T>(_ s: WizardScene, _ key: WritableKeyPath<WizardScene, T>) -> Binding<T> {
        Binding(get: { desk.e.scenes.first { $0.id == s.id }?[keyPath: key] ?? s[keyPath: key] },
                set: { v in if let i = desk.e.scenes.firstIndex(where: { $0.id == s.id }) { desk.e.scenes[i][keyPath: key] = v } })
    }

    private func scene(_ i: Int, _ s: WizardScene) -> some View {
        VStack(alignment: .leading, spacing: 7) {
            HStack(spacing: 8) {
                Text(path.chain ? t("Teil \(i + 1)", "Part \(i + 1)") : path.scenario ? t("Einstellung \(i + 1)", "Shot \(i + 1)") : t("Szene \(i + 1)", "Scene \(i + 1)")).font(.headline)
                if path.scenario, i > 0 {
                    Toggle(t("schließt an", "continues"), isOn: value(s, \.cont)).toggleStyle(.checkbox)
                        .help(t("Ohne Schnitt an die Einstellung davor anschließen", "Continue the shot before without a cut"))
                    if s.reanchor, !s.cont {
                        Text(t("Schnitt gegen Drift", "cut against drift")).font(.callout).foregroundStyle(.secondary)
                            .help(t("Schnitt nach vier Anschlüssen gegen Drift", "Cut after four continuations against drift"))
                    }
                }
                Spacer()
                if !path.scenario, !(path.chain && i > 0) {
                    Picker(t("Bildausschnitt", "Framing"), selection: value(s, \.framing)) { ForEach(WizardFraming.allCases) { Text($0.label).tag($0) } }
                        .labelsHidden().fixedSize().help(t("Bildausschnitt", "Framing"))
                }
                Picker(t("Länge", "Length"), selection: value(s, \.seconds)) { ForEach(lengths(s.seconds), id: \.self) { Text("\(FlowFormat.num($0, $0 == $0.rounded() ? 0 : 1)) s").tag($0) } }
                    .labelsHidden().fixedSize().help(t("Länge", "Length"))
                if e.scenes.count > 1 {
                    Button {
                        desk.e.scenes.removeAll { $0.id == s.id }
                        desk.countNote = nil
                    } label: { Image(systemName: "xmark") }
                        .buttonStyle(.borderless).help(path.chain ? t("Teil entfernen", "Remove part") : t("Szene entfernen", "Remove scene"))
                        .accessibilityLabel(path.chain ? t("Teil entfernen", "Remove part") : t("Szene entfernen", "Remove scene"))
                }
            }
            WizardText.Field(s.hint, text: action(s), lines: path.scenario ? 3...6 : 2...4)
            if !path.photo, !e.figures.isEmpty { seen(i, s) }
            if path.lines != .none {
                HStack(spacing: 8) {
                    WizardText.Field(path.lines == .narration ? t("Sprecher sagt …", "The narrator says …")
                                     : e.lineMode == .narration ? t("Sprecher aus dem Off sagt (freiwillig) …", "Narrator off screen says (optional) …") : t("Sagt (freiwillig) …", "Says (optional) …"),
                                     text: value(s, \.line), lines: 1...3)
                    if e.lineMode == .lipsync, !s.spoken.isEmpty, e.figures.contains(where: \.canSpeak) { who(i, s) }
                }
            }
        }
        .padding(10)
        .background(RoundedRectangle(cornerRadius: 9).fill(Color.secondary.opacity(0.07)))
        .disabled(desk.busy == "outline" || desk.busy == "storyboard" || desk.busy == "build")
    }

    /// Eigene Worte: Der Text ist dann kein fertiger Bild-Prompt mehr und wird wie jeder andere übersetzt
    private func action(_ s: WizardScene) -> Binding<String> {
        Binding(get: { value(s, \.action).wrappedValue }, set: { v in
            guard let i = desk.e.scenes.firstIndex(where: { $0.id == s.id }), desk.e.scenes[i].action != v else { return }
            desk.e.scenes[i].action = v
            desk.e.scenes[i].ready = false
        })
    }

    private func lengths(_ now: Double) -> [Double] {
        let list = WizardModels.lengths(desk.plan?.models[.video], short: path.scenario)
        return list.contains(now) ? list : (list + [now]).sorted()
    }

    /// Wer in der Szene zu sehen ist: ein Klick je Figur
    private func seen(_ i: Int, _ s: WizardScene) -> some View {
        let here = Set(e.inScene(i).map(\.id))
        return FlowWrap(spacing: 6) {
            Text(t("Im Bild:", "In the picture:")).font(.callout).foregroundStyle(.secondary).padding(.vertical, 3)
            ForEach(e.figures) { f in
                let on = here.contains(f.id)
                Button { value(s, \.seen).wrappedValue = e.figures.map(\.id).filter { $0 == f.id ? !on : here.contains($0) } } label: {
                    HStack(spacing: 5) {
                        if f.picture != nil { CardPicture(assetID: f.picture, kind: f.kind, width: 20, height: 20, corner: 4) }
                        Text(f.title).font(.caption).lineLimit(1)
                    }
                    .padding(.horizontal, 8).padding(.vertical, 3)
                    .overlay(Capsule().strokeBorder(on ? Color.green.opacity(0.9) : Color.secondary.opacity(0.4), lineWidth: on ? 1.5 : 1))
                    .foregroundStyle(on ? Color.green : Color.primary)
                    .contentShape(Capsule())
                }
                .buttonStyle(.plain).accessibilityAddTraits(on ? .isSelected : [])
            }
        }
    }

    /// Wer sagt den Satz? Eine Figur (dann ist sie auch im Bild) oder der Sprecher aus dem Off
    private func who(_ i: Int, _ s: WizardScene) -> some View {
        let now: String
        switch e.speaker(i) {
        case .figure(let f): now = f.id
        case .narrator: now = WizardSpeaker.narrator
        case .other: now = WizardSpeaker.other
        }
        return Picker(t("Wer sagt das?", "Who says it?"), selection: Binding(get: { now }, set: { id in
            guard let k = desk.e.scenes.firstIndex(where: { $0.id == s.id }) else { return }
            let seen = desk.e.inScene(k).map(\.id)
            desk.e.scenes[k].who = id
            if desk.e.figures.contains(where: { $0.id == id }), !seen.contains(id) { desk.e.scenes[k].seen = seen + [id] }
        })) {
            ForEach(e.figures.filter(\.canSpeak)) { Text($0.title).tag($0.id) }
            if now == WizardSpeaker.other || !s.speaker.isEmpty {
                let name = s.speaker.isEmpty ? t("jemand", "someone") : s.speaker
                Text(t("\(name) (nicht in der Liste)", "\(name) (not in the list)")).tag(WizardSpeaker.other)
            }
            Text(t("Sprecher aus dem Off", "Narrator off screen")).tag(WizardSpeaker.narrator)
        }
        .labelsHidden().fixedSize().help(t("Wer sagt das?", "Who says it?"))
    }
}
