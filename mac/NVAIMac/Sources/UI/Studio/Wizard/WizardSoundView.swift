import SwiftUI

/// Schritt „Ton“: je Sprecher eine Stimme, dazu Musik
struct WizardSoundStep: View {
    @ObservedObject var desk: WizardDesk
    @State private var files: [AssetRecord] = []
    @State private var cards: [WizardCardRef] = []

    private var e: WizardEntries { desk.e }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            if e.lines.isEmpty {
                WizardNote(desk.plan?.models[.video]?.sound == true
                           ? t("Keine gesprochenen Sätze: Das Video bekommt die Geräusche aus dem Videomodell und, wenn du willst, Musik.", "No spoken lines: the video gets its sounds from the video model and, if you like, music.")
                           : t("Keine gesprochenen Sätze: Das Video bekommt Musik, wenn du willst.", "No spoken lines: the video gets music if you like."))
            } else {
                WizardField(t("Sprache der Sätze", "Language of the lines")) {
                    Picker("", selection: $desk.e.language) { ForEach(SpeechForm.languageNames, id: \.id) { Text($0.label).tag($0.id) } }.labelsHidden().fixedSize()
                }
                let speakers = e.speakers
                ForEach(speakers) { WizardVoiceBlock(desk: desk, x: $0, files: files, cards: cards) }
                if speakers.contains(where: { !$0.voice.fixed }) {
                    WizardNote(t("Ohne gewählte Probe gibt der erste Satz die Stimme vor, alle weiteren klingen genauso. Gefällt sie im Studio nicht, erzeuge den ersten Satz neu.",
                                 "Without a chosen sample the first line sets the voice, all others sound the same. If you don't like it in the Studio, generate the first line again."))
                }
            }
            Toggle(t("Musik", "Music"), isOn: $desk.e.music)
            if e.music { music }
        }
        .task {
            await MyVoices.shared.refresh()
            cards = await CardSource.library(.shared).map(WizardCardRef.init).filter(\.voice)
            // Aufnahmen und gesprochene Sätze aus dem Verlauf, die neuesten zuerst
            let own = await AssetStore.shared.list(kind: "audio", limit: 300) + AssetStore.shared.list(kind: "upload", limit: 300, media: "audio")
            files = Array(own.filter { $0.meta["speech"]?.boolValue == true || $0.kind == "upload" }.sorted { $0.createdAt > $1.createdAt }.prefix(60))
        }
    }

    private var music: some View {
        VStack(alignment: .leading, spacing: 14) {
            WizardField(t("Vorschläge (die Stimmung hat einen vorgewählt)", "Suggestions (the mood picked one)")) {
                FlowWrap(spacing: 6) {
                    ForEach(WizardMusic.all) { m in
                        FlowToggle(label: m.label, on: e.musicText == nil && e.musicPreset.id == m.id, help: m.prompt) {
                            desk.e.musicPick = m.id
                            desk.e.musicText = nil
                        }
                    }
                }
            }
            WizardField(t("Musik-Prompt: ändern oder selbst schreiben", "Music prompt: change it or write your own")) {
                WizardText.Field("", text: Binding(get: { desk.e.musicText ?? desk.e.musicPreset.prompt }, set: { if $0 != desk.e.musicPreset.prompt || desk.e.musicText != nil { desk.e.musicText = $0 } }), lines: 2...5)
            }
            WizardNote(t("Am besten ein Satz: Gattung, Instrumente, Schlagwerk und Stimmung, am Ende das Tempo („BPM: 90.“). Nur Instrumentalmusik, ohne Gesang. Deutscher Text wird vor dem Erzeugen ins Englische übertragen.",
                         "Best as one sentence: genre, instruments, percussion and mood, the tempo at the end (\"BPM: 90.\"). Instrumental music only, no singing."))
        }
    }
}

/// Stimme eines Sprechers: Vorschlag, eigene Beschreibung, eigene Stimme, Aufnahme oder die einer Karte, mit Proben des ersten Satzes
private struct WizardVoiceBlock: View {
    @ObservedObject var desk: WizardDesk
    let x: WizardSpeaker
    let files: [AssetRecord]
    let cards: [WizardCardRef]
    @ObservedObject private var voices = MyVoices.shared
    @ObservedObject private var playback = AudioPlayback.shared
    /// „Selbst aufnehmen“ statt einer vorhandenen eigenen Stimme
    @State private var fresh = false

    private var v: WizardVoicePick { x.voice }
    private var mine: WizardCardRef? { x.figure?.card }
    private var others: [WizardCardRef] { cards.filter { $0.key != mine?.key } }
    private var described: Bool { v.kind == .preset || v.kind == .describe }
    private var choosing: Bool { v.kind == .record && v.asset == nil && !fresh && !voices.list.isEmpty }
    /// Karte des Projekts, in das eingefügt wird, mit eigener Stimme: Sie gilt dort auch für andere Szenen
    private var fixed: Bool { desk.inserting && mine?.voice == true && mine?.project == desk.owner?.id }
    private var ready: Bool {
        switch v.kind {
        case .preset: return true
        case .describe: return !v.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        case .record, .recording: return v.asset != nil
        case .card: return v.card != nil
        }
    }

    private func set(_ edit: @escaping (inout WizardVoicePick) -> Void) { desk.voice(x.id) { $0.change(edit) } }

    private func own(_ a: AssetRecord?) {
        fresh = false
        set { $0.kind = .record; $0.asset = a?.id; $0.said = a.map(VoiceLibrary.said) ?? "" }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 9) {
            HStack(spacing: 8) {
                if let picture = x.figure?.picture { CardPicture(assetID: picture, kind: x.figure?.kind ?? "person", width: 28, height: 28) }
                Text(x.name).font(.headline)
                Text(x.lines.count == 1 ? t("1 Satz", "1 line") : t("\(x.lines.count) Sätze", "\(x.lines.count) lines")).font(.callout).foregroundStyle(.secondary)
            }
            if fixed {
                WizardNote(t("Spricht mit der Stimme ihrer Karte in diesem Projekt. Ändern lässt sie sich dort.", "Speaks with the voice of its card in this project. You change it there."))
            } else {
                chips
                source
                if ready { samples }
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 9).fill(Color.secondary.opacity(0.07)))
    }

    private var chips: some View {
        FlowWrap(spacing: 6) {
            if let mine, mine.voice {
                FlowToggle(label: t("Stimme der Karte", "Voice of the card"), on: v.kind == .card && v.card?.key == mine.key) { set { $0.kind = .card; $0.card = mine } }
            }
            ForEach(WizardPreset.allCases) { p in
                FlowToggle(label: p.label, on: v.kind == .preset && v.preset == p) { set { $0.kind = .preset; $0.preset = p; $0.picked = true } }
            }
            FlowToggle(label: t("Selbst beschreiben", "Describe it yourself"), on: v.kind == .describe) { set { $0.kind = .describe } }
            if !voices.list.isEmpty {
                FlowToggle(label: t("Meine Stimmen", "My voices"), on: v.kind == .record && (v.asset != nil || choosing), help: t("Eine Stimme, die du schon aufgenommen hast", "A voice you have already recorded")) {
                    own(voices.list.count == 1 ? voices.list[0] : nil)
                }
            }
            FlowToggle(label: t("Selbst aufnehmen", "Record it yourself"), on: v.kind == .record && v.asset == nil && !choosing,
                       help: t("Einen kurzen Text ins Mikrofon lesen; danach steht die Stimme in allen Projekten zur Wahl", "Read a short text into the microphone; you can then choose the voice in every project")) {
                fresh = true
                set { $0.kind = .record; $0.asset = nil; $0.said = "" }
            }
            FlowToggle(label: t("Aus einer Aufnahme", "From a recording"), on: v.kind == .recording, help: t("Datei hochladen oder eine Aufnahme aus dem Verlauf nehmen", "Upload a file or take a recording from the history")) {
                set { $0.kind = .recording; $0.asset = nil; $0.said = "" }
            }
            if !others.isEmpty {
                FlowToggle(label: t("Aus einer Karte …", "From a card …"), on: v.kind == .card && (v.card == nil || v.card?.key != mine?.key)) { set { $0.kind = .card; $0.card = nil } }
            }
        }
    }

    @ViewBuilder private var source: some View {
        switch v.kind {
        case .preset: EmptyView()
        case .describe:
            WizardText.Field(t("z. B. eine helle Mädchenstimme, etwa acht, neugierig und ein bisschen atemlos", "e.g. a bright girl's voice, about eight, curious and a little out of breath"),
                             text: Binding(get: { x.voice.text }, set: { text in if text != x.voice.text { set { $0.text = text } } }))
        case .card:
            if v.card == nil || v.card?.key != mine?.key {
                Picker("", selection: Binding(get: { v.card?.key ?? "" }, set: { key in set { $0.card = others.first { $0.key == key } } })) {
                    if v.card == nil { Text(t("Karte wählen …", "Choose a card …")).tag("") }
                    ForEach(others, id: \.key) { Text("\($0.name.isEmpty ? "?" : $0.name) (\($0.projectName))").tag($0.key) }
                }
                .labelsHidden().fixedSize().accessibilityLabel(t("Karte mit Stimme", "Card with a voice"))
            }
            if let c = v.card {
                if let a = c.voiceAsset.flatMap(AssetSnapshot.shared.get) { sound(a, t("Aufnahme der Karte", "Recording of the card")) }
                else { WizardNote(t("Die Stimme der Karte ist beschrieben, eine Aufnahme gibt es noch nicht.", "The voice of the card is described, there is no recording yet.")) }
            }
        case .record, .recording:
            if choosing {
                Picker("", selection: Binding(get: { "" }, set: { id in own(voices.list.first { $0.id == id }) })) {
                    Text(t("Stimme wählen …", "Choose a voice …")).tag("")
                    ForEach(voices.list) { Text(VoiceLibrary.name($0)).tag($0.id) }
                }
                .labelsHidden().fixedSize().accessibilityLabel(t("Meine Stimmen", "My voices"))
            } else {
                recording.frame(maxWidth: 520, alignment: .leading)
                if v.kind == .recording {
                    WizardNote(t("8 bis 10 Sekunden durchgehend gesprochen, ohne Musik. Nur Aufnahmen, deren Sprecher zugestimmt haben.", "8 to 10 seconds of continuous speech, without music. Only recordings whose speakers agreed."))
                }
            }
        }
    }

    private var recording: some View {
        VStack(alignment: .leading, spacing: 8) {
            VoiceSourceFields(files: files, source: "asset", assetID: v.asset, said: v.said, accent: v.accent, language: desk.e.language,
                              open: .constant(v.asset == nil ? (v.kind == .record ? "record" : "asset") : nil), choose: { _ in own(nil) }, pick: { p in
                                  fresh = false
                                  set { $0.asset = p.id; $0.said = p.said }
                                  if let spoken = p.language, desk.e.language == "auto" { desk.e.language = spoken }
                              }, changeText: { text in desk.voice(x.id) { $0.said = text } }, changeAccent: { a in set { $0.accent = a } }, menu: false)
        }
    }

    // MARK: Proben

    private var samples: some View {
        let making = desk.busy == "sample:\(x.id)", line = x.lines.first ?? ""
        return VStack(alignment: .leading, spacing: 7) {
            HStack(spacing: 8) {
                Button(making ? t("Probe entsteht …", "Making a sample …") : v.samples.isEmpty ? t("▶ Probe anhören", "▶ Hear a sample") : t("▶ Noch eine Probe", "▶ Another sample")) { desk.speakSample(x) }
                    .disabled(desk.busy != nil || !desk.missing([.speech]).isEmpty)
                if making { ProgressView().controlSize(.small) }
                Text(verbatim: t("„\(line)“", "\"\(line)\"")).font(.callout).foregroundStyle(.secondary).lineLimit(1).truncationMode(.tail)
            }
            WizardFetchBox(desk: desk, roles: [.speech], why: t("Für die Probe fehlt noch das Sprachmodell. Soll ich es laden?", "The speech model for the sample is not downloaded yet. Shall I download it?"))
            if !v.samples.isEmpty {
                FlowWrap(spacing: 12) {
                    ForEach(Array(v.samples.enumerated()), id: \.element.id) { i, s in
                        HStack(spacing: 5) {
                            if let a = AssetSnapshot.shared.get(s.id) { play(a) }
                            if described {
                                FlowToggle(label: t("Probe \(i + 1)", "Sample \(i + 1)"), on: v.chosen == s.id) { desk.voice(x.id) { $0.chosen = s.id } }
                            } else {
                                Text(t("Probe \(i + 1)", "Sample \(i + 1)")).font(.caption)
                            }
                        }
                    }
                }
                if described {
                    WizardNote(t("Dieselbe Beschreibung klingt jedes Mal etwas anders. Die gewählte Probe gibt die Stimme für alle Sätze vor.", "The same description sounds a little different every time. The chosen sample sets the voice for all lines."))
                }
            }
        }
    }

    private func sound(_ a: AssetRecord, _ label: String) -> some View {
        HStack(spacing: 5) {
            play(a)
            Text(label).font(.callout).foregroundStyle(.secondary)
        }
    }

    private func play(_ a: AssetRecord) -> some View {
        let on = playback.playingID == a.id
        return Button { playback.toggle(a) } label: { Image(systemName: on ? "stop.circle.fill" : "play.circle.fill").font(.system(size: 20)) }
            .buttonStyle(.plain).help(on ? t("Anhalten", "Stop") : t("Abspielen", "Play")).accessibilityLabel(on ? t("Anhalten", "Stop") : t("Abspielen", "Play"))
    }
}
