import AppKit
import AVFoundation
import SwiftUI
import UniformTypeIdentifiers

// Eigene Stimmen in der Oberfläche (seit 1.11.0, wie VoiceRecorder.tsx, myVoices.tsx und VoiceSample.tsx unter Windows;
// Nutzer 24.12.2026: Sprache wählen, einen Text vorlesen, Mikrofon wählen, Akzent behalten oder entfernen, und „ich muss
// meine Stimme auch für andere Projekte übernehmen können“). Generieren, Sprecher-Szene, Figur und Assistent teilen sie sich.

/// Die Liste „Meine Stimmen“, nachgeführt nach jeder Änderung der Ablage (AppState.refresh)
@MainActor
final class MyVoices: ObservableObject {
    static let shared = MyVoices()
    @Published private(set) var list: [AssetRecord] = []

    func refresh() async {
        let now = await AssetStore.shared.voices()
        if now != list { list = now }
    }
}

// MARK: - Rekorder

/// Ablauf einer Aufnahme: Mikrofon öffnen (macOS fragt beim ersten Mal), drei herunterzählen, aufnehmen, prüfen, speichern
@MainActor
final class VoiceRecorderModel: ObservableObject {
    enum Phase { case idle, ask, count, on, work, review, save }
    struct Take { let wav: Data; let seconds: Double; let hint: String; let said: String; let language: String }

    @Published private(set) var phase = Phase.idle
    @Published private(set) var listening = false
    @Published private(set) var count = 0
    @Published private(set) var seconds = 0.0
    @Published private(set) var level: Float = 0
    @Published private(set) var take: Take?
    @Published private(set) var error: String?
    /// macOS gibt das Mikrofon nicht frei: der Weg in die Systemeinstellungen steht dabei
    @Published private(set) var denied = false
    @Published private(set) var devices: [AVCaptureDevice] = []
    @Published private(set) var device = UserDefaults.standard.string(forKey: "voice.microphone") ?? ""

    static let languageKey = "voice.language"
    private let mic = Microphone()
    private var timer: Timer?
    private var began: Date?
    private var opened = Date()
    private var reading = (said: "", language: "")
    /// zählt jedes Loslassen: Was zu einer abgebrochenen Aufnahme gehört, gilt nicht mehr
    private var turn = 0

    var busy: Bool { phase != .idle && phase != .review }

    func refreshDevices() {
        devices = Microphone.devices
        if !devices.contains(where: { $0.uniqueID == device }) {
            device = AVCaptureDevice.default(for: .audio)?.uniqueID ?? devices.first?.uniqueID ?? ""
        }
    }

    func choose(_ id: String) {
        device = id
        UserDefaults.standard.set(id, forKey: "voice.microphone")
        Task { await listen() }
    }

    /// Mikrofon loslassen; eine laufende Aufnahme ist damit verworfen
    func release() {
        turn += 1
        timer?.invalidate()
        timer = nil
        began = nil
        if listening { mic.close() }
        listening = false
        level = 0
    }

    func cancel() {
        release()
        phase = .idle
    }

    private func fail(_ message: String) -> Bool {
        error = message
        phase = .idle
        return false
    }

    @discardableResult
    func listen() async -> Bool {
        release()
        let mine = turn
        error = nil
        denied = false
        phase = .ask
        let status = AVCaptureDevice.authorizationStatus(for: .audio)
        let allowed = status == .authorized ? true : status == .notDetermined ? await AVCaptureDevice.requestAccess(for: .audio) : false
        guard turn == mine else { return false }
        guard allowed else {
            denied = true
            return fail(t("NVAI-open darf das Mikrofon nicht benutzen. Erlaube es in den Systemeinstellungen unter Datenschutz & Sicherheit → Mikrofon und versuch es noch einmal.",
                          "NVAI-open is not allowed to use the microphone. Allow it in System Settings under Privacy & Security → Microphone and try again."))
        }
        refreshDevices()
        guard !device.isEmpty else { return fail(Microphone.missing) }
        listening = true  // schon jetzt: Loslassen schließt es dann auch mitten im Öffnen
        do {
            try await mic.open(device)
        } catch {
            guard turn == mine else { return false }
            listening = false
            return fail(error.localizedDescription)
        }
        guard turn == mine else { return false }
        phase = .idle
        opened = Date()
        timer = Timer.scheduledTimer(withTimeInterval: 0.08, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.tick() }
        }
        return true
    }

    private func tick() {
        guard listening else { return }
        level = phase == .work ? 0 : mic.level()
        if let began {
            seconds = Date().timeIntervalSince(began)
            if seconds >= VoiceMeasure.maxSeconds { finish() }
        } else if phase == .idle, Date().timeIntervalSince(opened) > 45 {
            release()  // nur zum Ausprobieren geöffnet: nach einer Weile wieder zu
        }
    }

    func start(said: String, language: String) async {
        take = nil
        if !listening { guard await listen() else { return } }
        let mine = turn
        error = nil
        phase = .count
        for n in [3, 2, 1] {
            count = n
            try? await Task.sleep(nanoseconds: 700_000_000)
            guard turn == mine else { return }
        }
        reading = (said, language)
        seconds = 0
        mic.begin()
        began = Date()
        phase = .on
    }

    func finish() {
        guard phase == .on else { return }
        phase = .work
        began = nil
        let mine = turn
        Task {
            // Wer mit dem letzten Wort auf „Fertig“ drückt, dem fehlte sonst dessen Ende: einen Augenblick weiter aufnehmen
            try? await Task.sleep(nanoseconds: 450_000_000)
            guard turn == mine else { return }
            let raw = mic.end()
            release()
            let m = VoiceMeasure(raw, sampleRate: Microphone.sampleRate)
            if let problem = m.problem {
                error = problem
                phase = .idle
                return
            }
            take = Take(wav: SpeechEngine.wav(m.samples, sampleRate: Microphone.sampleRate), seconds: m.seconds,
                        hint: m.advice(said: reading.said, language: reading.language), said: reading.said, language: reading.language)
            phase = .review
        }
    }

    /// Unter „Meine Stimmen“ ablegen
    func save(name: String) async -> AssetRecord? {
        guard let take else { return nil }
        phase = .save
        error = nil
        do {
            let wav = take.wav
            let made = try await AssetStore.shared.addVoice(name: name, said: take.said, language: take.language, seconds: take.seconds, ext: "wav") {
                try wav.write(to: $0, options: .atomic)
            }
            UserDefaults.standard.set(take.language, forKey: Self.languageKey)
            await MyVoices.shared.refresh()
            self.take = nil
            phase = .idle
            return made
        } catch {
            self.error = error.localizedDescription
            phase = .review
            return nil
        }
    }
}

/// „Selbst aufnehmen“: Sprache und Mikrofon wählen, den Text vorlesen, anhören, benennen, übernehmen
struct VoiceRecorderView: View {
    /// Sprache des Textes, den die Stimme später spricht: Vorschlag für die Aufnahme
    let language: String
    /// zurück zur bisherigen Aufnahme
    var onBack: (() -> Void)?
    let onTaken: (AssetRecord) -> Void

    @StateObject private var rec = VoiceRecorderModel()
    @ObservedObject private var voices = MyVoices.shared
    @ObservedObject private var playback = AudioPlayback.shared
    @State private var spoken = ""
    @State private var picked = false
    @State private var text = 0
    @State private var name = ""

    private var texts: [String] { ReadingTexts.of(spoken) }
    private var reading: String { texts[text % texts.count] }
    private var fixed: Bool { rec.busy || rec.phase == .review }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Picker(t("Ich spreche", "I speak"), selection: Binding(get: { spoken }, set: { spoken = $0; picked = true; text = 0 })) {
                ForEach(SpeechForm.languageNames.filter { $0.id != "auto" }, id: \.id) { Text($0.label).tag($0.id) }
            }
            .disabled(fixed)
            if rec.devices.isEmpty {
                Text(Microphone.missing).font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
            } else {
                Picker(t("Mikrofon", "Microphone"), selection: Binding(get: { rec.device }, set: { rec.choose($0) })) {
                    ForEach(rec.devices, id: \.uniqueID) { Text($0.localizedName).tag($0.uniqueID) }
                }
                .disabled(fixed)
            }
            VStack(alignment: .leading, spacing: 4) {
                HStack {
                    Text(t("Lies das vor", "Read this aloud")).font(.caption).foregroundStyle(.secondary)
                    Spacer()
                    if texts.count > 1 && rec.phase != .review && rec.phase != .save {
                        Button(t("Anderer Text", "Another text")) { text += 1 }.buttonStyle(.link).font(.caption).disabled(rec.busy)
                    }
                }
                Text(verbatim: rec.take?.said ?? reading).font(.title3).fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
            }
            .padding(8)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: 6).fill(Color.green.opacity(0.08)))
            if let take = rec.take, rec.phase == .review || rec.phase == .save { review(take) } else { controls }
            if let error = rec.error {
                Text(error).font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
                if rec.denied {
                    Button(t("Systemeinstellungen öffnen", "Open System Settings")) {
                        NSWorkspace.shared.open(URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone")!)
                    }
                    .controlSize(.small)
                }
            }
        }
        .padding(8)
        .overlay(RoundedRectangle(cornerRadius: 8).stroke(.quaternary))
        .onAppear {
            if spoken.isEmpty { suggest(UserDefaults.standard.string(forKey: VoiceRecorderModel.languageKey)) }
            rec.refreshDevices()
        }
        .onDisappear {
            rec.cancel()
            if playback.playingID == Self.takeID { playback.stop() }
        }
        // Ein frisch angestecktes Mikrofon steht gleich da
        .onReceive(NotificationCenter.default.publisher(for: AVCaptureDevice.wasConnectedNotification).receive(on: RunLoop.main)) { _ in
            if !rec.busy { rec.refreshDevices() }
        }
        .onReceive(NotificationCenter.default.publisher(for: AVCaptureDevice.wasDisconnectedNotification).receive(on: RunLoop.main)) { _ in
            if !rec.busy { rec.refreshDevices() }
        }
        // Die Sprache folgt dem Text der Szene, bis hier jemand selbst eine wählt
        .onChange(of: language) { _, _ in if !picked && !fixed { suggest(nil); text = 0 } }
    }

    private static let takeID = "voice-take"

    private func suggest(_ last: String?) { spoken = ReadingTexts.first(language == "auto" ? nil : language, last: last) }

    private var hint: String {
        switch rec.phase {
        case .on: return t("Lies den Text bis zum Ende, dann „Fertig“.", "Read the text to the end, then \"Done\".")
        case .count: return t("Gleich geht es los …", "Starting in a moment …")
        default:
            if rec.listening { return t("Sprich ein paar Worte: Der Balken muss ausschlagen.", "Say a few words: the bar has to move.") }
            return t("In deinem normalen Ton, ohne Musik im Hintergrund.", "In your normal tone, without music in the background.") + " "
                + t("Danach steht sie in allen Projekten unter „Meine Stimmen“.", "It then stands under \"My voices\" in every project.")
        }
    }

    @ViewBuilder private var controls: some View {
        HStack(spacing: 8) {
            switch rec.phase {
            case .on:
                Button { rec.finish() } label: { Label(t("Fertig", "Done"), systemImage: "stop.fill") }
                    .buttonStyle(.borderedProminent).tint(.green).keyboardShortcut(.defaultAction)
            case .count:
                Button {} label: { Text(verbatim: "\(rec.count)").monospacedDigit().frame(minWidth: 40) }
                    .buttonStyle(.borderedProminent).tint(.green).disabled(true)
            default:
                Button { Task { await rec.start(said: reading, language: spoken) } } label: {
                    Label(rec.phase == .ask ? t("Warte auf das Mikrofon …", "Waiting for the microphone …")
                          : rec.phase == .work ? t("Prüft …", "Checking …") : t("Aufnahme starten", "Start recording"), systemImage: "record.circle")
                }
                .buttonStyle(.borderedProminent).tint(.green).disabled(rec.busy || rec.devices.isEmpty)
            }
            LevelBar(level: rec.level)
            if rec.phase == .on { Text(verbatim: "\(Int(rec.seconds)) s").font(.caption.monospacedDigit()).foregroundStyle(.secondary) }
            if rec.phase == .on || rec.phase == .count { Button(t("Abbrechen", "Cancel")) { rec.cancel() }.controlSize(.small) }
        }
        Text(hint).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        if let onBack {
            Button(t("Doch die bisherige Aufnahme behalten", "Keep the previous recording after all")) { rec.cancel(); onBack() }
                .buttonStyle(.link).font(.caption).disabled(rec.busy)
        }
    }

    @ViewBuilder private func review(_ take: VoiceRecorderModel.Take) -> some View {
        HStack(spacing: 8) {
            Button { playback.toggle(Self.takeID, data: take.wav) } label: {
                Label(playback.playingID == Self.takeID ? t("Anhalten", "Stop") : t("Anhören", "Listen"),
                      systemImage: playback.playingID == Self.takeID ? "stop.circle.fill" : "play.circle.fill")
            }
            Text(verbatim: "\(Int(take.seconds.rounded())) s").font(.caption.monospacedDigit()).foregroundStyle(.secondary)
        }
        TextField(t("Name", "Name"), text: $name).textFieldStyle(.roundedBorder).disabled(rec.phase == .save)
            .onAppear { if name.isEmpty { name = VoiceLibrary.free(t("Meine Stimme", "My voice"), voices.list) } }
        if take.hint.isEmpty {
            Text(t("✓ Gute Aufnahme, \(Int(take.seconds.rounded())) s. Hör kurz rein.", "✓ Good recording, \(Int(take.seconds.rounded())) s. Have a quick listen."))
                .font(.caption).foregroundStyle(.green)
        } else {
            Text(take.hint).font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
        }
        HStack(spacing: 8) {
            Button(rec.phase == .save ? t("Speichert …", "Saving …") : t("Übernehmen", "Use it")) {
                playback.stop()
                Task {
                    if let made = await rec.save(name: name) {
                        name = ""
                        onTaken(made)
                    }
                }
            }
            .buttonStyle(.borderedProminent).tint(.green)
            Button(t("Nochmal", "Again")) {
                playback.stop()
                Task { await rec.start(said: take.said, language: take.language) }
            }
        }
        .disabled(rec.phase == .save)
    }
}

/// Aussteuerung von −54 dB bis Vollausschlag, rot kurz vor dem Übersteuern
private struct LevelBar: View {
    let level: Float

    var body: some View {
        let db = level > 0 ? 20 * log10(Double(level)) : -120
        Capsule().fill(.quaternary).frame(width: 72, height: 6)
            .overlay(alignment: .leading) {
                Capsule().fill(level > 0.97 ? Color.red : Color.green).frame(width: 72 * max(0, min(1, (db + 54) / 54)), height: 6)
            }
            .accessibilityHidden(true)
    }
}

// MARK: - Eine Stimme verwalten

/// Name einer Stimme: Eingabetaste speichert, Esc bricht ab
private struct VoiceNameField: View {
    let start: String
    let save: String
    let onSave: (String) -> Void
    let onCancel: () -> Void
    @State private var name = ""
    @FocusState private var focused: Bool

    private func done() {
        let clean = VoiceLibrary.clean(name)
        if !clean.isEmpty { onSave(clean) }
    }

    var body: some View {
        HStack(spacing: 6) {
            TextField(t("Name der Stimme", "Name of the voice"), text: $name).textFieldStyle(.roundedBorder).focused($focused)
                .onSubmit(done).onExitCommand(perform: onCancel)
            Button(save, action: done).disabled(VoiceLibrary.clean(name).isEmpty)
            Button { onCancel() } label: { Image(systemName: "xmark") }.buttonStyle(.borderless).help(t("Abbrechen", "Cancel"))
        }
        .controlSize(.small)
        .onAppear {
            name = start
            focused = true
        }
    }
}

/// Die gewählte eigene Stimme: anhören, neu aufnehmen, umbenennen, löschen. Beides gilt für alle Projekte.
struct OwnVoiceView: View {
    let asset: AssetRecord
    let language: String
    /// neu aufgenommen, oder in „Meine Stimmen“ übernommen
    let onTaken: (AssetRecord) -> Void
    /// die Datei ist gelöscht (kein Projekt braucht sie)
    let onGone: () -> Void
    @ObservedObject private var voices = MyVoices.shared
    @ObservedObject private var playback = AudioPlayback.shared
    @State private var again = false
    @State private var naming = false
    @State private var asking = false
    @State private var error: String?

    /// ihr Eintrag in der Liste; nil = nur noch in diesem Projekt
    private var saved: AssetRecord? { voices.list.first { $0.id == asset.id || $0.id == asset.meta["voice_id"]?.stringValue } }

    private func manage(_ work: @escaping () async throws -> Void) {
        error = nil
        Task {
            do { try await work() } catch { self.error = error.localizedDescription }
            await MyVoices.shared.refresh()
        }
    }

    var body: some View {
        if again {
            VoiceRecorderView(language: language, onBack: { again = false }) { made in
                again = false
                onTaken(made)
            }
        } else {
            VStack(alignment: .leading, spacing: 6) {
                let shown = saved ?? asset
                if naming {
                    VoiceNameField(start: VoiceLibrary.name(shown), save: t("Umbenennen", "Rename"), onSave: { name in
                        naming = false
                        manage { _ = try await AssetStore.shared.changeVoice(shown.id, name: name) }
                    }, onCancel: { naming = false })
                }
                FlowWrap {
                    Button { playback.toggle(asset) } label: {
                        Label(playback.playingID == asset.id ? t("Anhalten", "Stop") : t("Anhören", "Listen"),
                              systemImage: playback.playingID == asset.id ? "stop.circle.fill" : "play.circle.fill")
                    }
                    Button { playback.stop(); again = true } label: { Label(t("Neu aufnehmen", "Record again"), systemImage: "mic") }
                    if saved != nil {
                        Button(t("Umbenennen", "Rename")) { asking = false; naming = true }
                        Button(asking ? t("Wirklich löschen?", "Really delete?") : t("Löschen", "Delete")) {
                            guard asking else {
                                asking = true
                                DispatchQueue.main.asyncAfter(deadline: .now() + 6) { asking = false }
                                return
                            }
                            asking = false
                            playback.stop()
                            manage {
                                _ = try await VoiceLibrary.delete(shown.id)
                                if AssetSnapshot.shared.get(asset.id) == nil { onGone() }
                            }
                        }
                        .foregroundStyle(.red)
                    }
                }
                .controlSize(.small)
                if asking {
                    Text(t("„\(VoiceLibrary.name(shown))“ löschen? Projekte, die sie benutzen, behalten sie.",
                           "Delete \"\(VoiceLibrary.name(shown))\"? Projects that use it keep it."))
                        .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                }
                if saved == nil {
                    Text(t("Diese Stimme gibt es nur in diesem Projekt.", "This voice exists only in this project.")).font(.caption).foregroundStyle(.secondary)
                    KeepVoiceButton(asset: asset, said: VoiceLibrary.said(asset), language: VoiceLibrary.language(asset), onKept: onTaken)
                }
                if let error { Text(error).font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true) }
            }
        }
    }
}

/// „In „Meine Stimmen“ behalten“ an einer Tondatei: danach steht sie in allen Projekten zur Wahl
struct KeepVoiceButton: View {
    let asset: AssetRecord
    let said: String
    let language: String
    let onKept: (AssetRecord) -> Void
    @State private var naming = false
    @State private var spoken = "auto"
    @State private var error: String?

    private var start: String { asset.kind == "upload" ? VoiceLibrary.name(asset) : VoiceLibrary.free(t("Meine Stimme", "My voice"), MyVoices.shared.list) }

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            if naming {
                VoiceNameField(start: start, save: t("Behalten", "Keep"), onSave: keep) { naming = false; error = nil }
                if language.isEmpty {
                    Picker(t("Sprache der Aufnahme", "Language of the recording"), selection: $spoken) {
                        ForEach(SpeechForm.languageNames, id: \.id) { Text($0.id == "auto" ? t("weiß ich nicht", "I don't know") : $0.label).tag($0.id) }
                    }
                    .controlSize(.small)
                    if said.isEmpty {
                        Text(t("Der Akzent bleibt nur erhalten, wenn oben auch steht, was gesagt wird.", "The accent only stays if what is said is written above as well."))
                            .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                    }
                }
            } else {
                Button(t("+ In „Meine Stimmen“ behalten", "+ Keep in \"My voices\"")) { naming = true }.controlSize(.small)
                    .help(t("Steht danach in allen Projekten unter „Meine Stimmen“ zur Wahl", "You can then choose it in every project under \"My voices\""))
            }
            if let error { Text(error).font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true) }
        }
    }

    private func keep(_ name: String) {
        let lang = language.isEmpty ? (spoken == "auto" ? nil : spoken) : language
        Task {
            do {
                let made = try await AssetStore.shared.keepVoice(asset.id, name: name, said: said.isEmpty ? nil : said, language: lang)
                await MyVoices.shared.refresh()
                naming = false
                onKept(made)
            } catch {
                self.error = error.localizedDescription
            }
        }
    }
}

// MARK: - Die Wahl „Stimme“

/// Was die Wahl einer Aufnahme setzt: Datei, gesprochener Text, und beim Aufnehmen die Sprache
struct VoicePick {
    var id: String
    var said: String
    var language: String?
}

/// Woher eine Stimme kommt: „beschreiben“, eine aus „Meine Stimmen“, selbst aufnehmen, eine vorhandene Aufnahme, dazu Wege des
/// Aufrufers (Figur, andere Szene). Zeigt auch, was zur gewählten Aufnahme gehört: anhören, Text, Akzent.
struct VoiceSourceFields<Extra: View>: View {
    /// Ton und Videos zur Wahl unter „aus einer Aufnahme“
    let files: [AssetRecord]
    /// eigene Aufnahmen, die es nur (noch) in diesem Projekt gibt
    var only: [AssetRecord] = []
    /// describe, asset oder ein Weg aus `extra`; record und asset ohne `assetID` zeigen Rekorder und Liste
    let source: String
    let assetID: String?
    let said: String
    let accent: String
    let language: String
    /// gewählter Weg (record, asset), zu dem noch keine Aufnahme ausgesucht ist; so lange blendet der Aufrufer seine Felder aus
    @Binding var open: String?
    let choose: (String) -> Void
    let pick: (VoicePick) -> Void
    let changeText: (String) -> Void
    let changeAccent: (String) -> Void
    /// eine Datei von der Festplatte ist abgelegt (im Studio: dem Projekt zuordnen)
    var added: (AssetRecord) async -> Void = { _ in }
    /// false: Der Aufrufer hat eigene Knöpfe für den Weg, hier steht nur, was zur Aufnahme gehört
    var menu = true
    @ViewBuilder let extra: () -> Extra

    @ObservedObject private var voices = MyVoices.shared
    @State private var error: String?

    private var entries: [AssetRecord] {
        let known = Set(voices.list.map(\.id))
        return voices.list + only.filter { a in !known.contains(a.id) && !known.contains(a.meta["voice_id"]?.stringValue ?? "") }
    }
    private var asset: AssetRecord? { assetID.flatMap { AssetSnapshot.shared.get($0) } }
    private var shown: String {
        if let open { return open }
        guard source == "asset", let asset, VoiceLibrary.isOwn(asset) else { return source }
        let id = entries.first { $0.id == asset.id || $0.id == asset.meta["voice_id"]?.stringValue }?.id ?? asset.id
        return "voice:\(id)"
    }

    var body: some View {
        let shown = shown
        if menu {
            Picker(t("Stimme", "Voice"), selection: Binding(get: { shown }, set: change)) {
                Text(t("beschreiben", "describe")).tag("describe")
                if !entries.isEmpty {
                    Section(t("Meine Stimmen", "My voices")) {
                        ForEach(entries) { a in
                            Text(VoiceLibrary.name(a) + (VoiceLibrary.isVoice(a) ? "" : t(" (nur in diesem Projekt)", " (only in this project)"))).tag("voice:\(a.id)")
                        }
                    }
                }
                Section {
                    Text(t("selbst aufnehmen", "record it yourself")).tag("record")
                    Text(t("aus einer Aufnahme", "from a recording")).tag("asset")
                    extra()
                }
            }
        }
        if shown == "record" {
            VoiceRecorderView(language: language) { made in taken(made, own: true) }
        } else if shown.hasPrefix("voice:"), let asset {
            OwnVoiceView(asset: asset, language: language, onTaken: { taken($0, own: false) }, onGone: { change("describe") }).id(asset.id)
            accentField(recorded: VoiceLibrary.language(asset))
        } else if shown == "asset" {
            fileFields
        }
        if let error { Text(error).font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true) }
    }

    private func change(_ way: String) {
        error = nil
        if way.hasPrefix("voice:") {
            let id = String(way.dropFirst("voice:".count))
            open = nil
            if let a = entries.first(where: { $0.id == id }) { pick(VoicePick(id: id, said: VoiceLibrary.said(a), language: nil)) }
        } else {
            open = way == "record" || way == "asset" ? way : nil
            choose(way)
        }
    }

    /// Eine neue eigene Stimme gilt sofort; „Automatisch“ wird nach dem Aufnehmen zur gesprochenen Sprache
    private func taken(_ a: AssetRecord, own: Bool) {
        open = nil
        let spoken = VoiceLibrary.language(a)
        pick(VoicePick(id: a.id, said: VoiceLibrary.said(a), language: own && language == "auto" && !spoken.isEmpty ? spoken : nil))
    }

    @ViewBuilder private var fileFields: some View {
        let list = files.filter { !VoiceLibrary.isOwn($0) }
        let file = asset.flatMap { VoiceLibrary.isOwn($0) ? nil : $0 }
        Button(t("Datei wählen …", "Choose a file …")) { chooseFile() }.controlSize(.small)
        if !list.isEmpty || file != nil {
            Picker(t("Aufnahme", "Recording"), selection: Binding(get: { file?.id ?? "" }, set: { take($0) })) {
                if file == nil { Text(t("Aufnahme wählen …", "Choose a recording …")).tag("") }
                ForEach(list) { a in Text(Self.label(a)).tag(a.id) }
                if let file, !list.contains(where: { $0.id == file.id }) { Text(Self.label(file)).tag(file.id) }
            }
        }
        if let file {
            CommitField(label: t("Was darin gesagt wird (optional)", "What is said in it (optional)"), value: said, commit: changeText)
            Text(t("Wortgenau, dann übernimmt das Modell auch Sprechweise und Betonung; ohne Text nur den Stimmklang. Mit Text zählen bis zu 32 s, "
                   + "sonst die ersten 20 s. Nur Aufnahmen, deren Sprecher zugestimmt haben.",
                   "Word for word, then the model also takes over the way of speaking; without the text only the sound of the voice. With the text up to 32 s count, "
                   + "otherwise the first 20 s. Only recordings whose speakers agreed."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            if VoiceLibrary.suffixes.contains((file.filename as NSString).pathExtension.lowercased()) {
                KeepVoiceButton(asset: file, said: said, language: file.meta["language"]?.stringValue.flatMap { $0 == "auto" ? nil : $0 } ?? "") { taken($0, own: false) }
                    .id(file.id)
            }
            accentField(recorded: nil)
        }
    }

    private static func label(_ a: AssetRecord) -> String {
        (a.kind == "video" || AssetStore.media(of: a) == "video" ? "▶ " : "♪ ") + String(StudioMaterial.label(a).prefix(50))
    }

    private func take(_ id: String) {
        guard let a = files.first(where: { $0.id == id }) ?? AssetSnapshot.shared.get(id) else { return }
        open = nil
        // Eine gesprochene Zeile kennt ihren Text
        pick(VoicePick(id: id, said: a.meta["speech"]?.boolValue == true ? a.meta["text"]?.stringValue ?? "" : "", language: nil))
    }

    private func chooseFile() {
        guard let url = Panels.chooseSound(t("Aufnahme wählen", "Choose a recording")) else { return }
        error = nil
        Task {
            do {
                let info = try await StudioMediaProbe.probe(url: url)
                guard info.kind == "audio" || info.audio == true else {
                    throw APIError(422, t("Die Aufnahme hat keine Tonspur.", "The recording has no audio track."))
                }
                let copy = FileManager.default.temporaryDirectory.appendingPathComponent("nvai-\(UUID().uuidString).\(url.pathExtension.lowercased())")
                try FileManager.default.copyItem(at: url, to: copy)
                let made = try await AssetStore.shared.addUpload(moving: copy, originalName: url.lastPathComponent)
                StudioMediaCache.shared.set(made.id, info)
                await added(made)
                take(made.id)
            } catch {
                self.error = error.localizedDescription
            }
        }
    }

    /// Akzent der Aufnahme (Nutzer: „wenn ich english mit dialekt rede, soll auswählbar sein dialekt behalten oder entfernen“)
    @ViewBuilder private func accentField(recorded: String?) -> some View {
        let remove = accent == "remove"
        let other = recorded.map { !$0.isEmpty && language != "auto" && $0 != language } ?? false
        Picker(t("Akzent oder Dialekt", "Accent or dialect"), selection: Binding(get: { remove ? "remove" : "keep" }, set: changeAccent)) {
            Text(t("behalten", "keep it")).tag("keep")
            Text(t("entfernen", "remove it")).tag("remove")
        }
        Text(remove ? t("Nur der Klang der Stimme, ohne die Sprechweise der Aufnahme. Das klingt glatter, manchmal weniger lebendig.",
                        "Only the sound of the voice, without the way of speaking in the recording. That sounds smoother, sometimes less lively.")
             : other ? t("Deine Aufnahme ist in einer anderen Sprache als der Text, das hört man als Akzent. Echter klingt eine Aufnahme in der Sprache des Textes.",
                         "Your recording is in another language than the text, you hear that as an accent. A recording in the language of the text sounds more like you.")
             : said.isEmpty && recorded == nil ? t("Ohne den gesprochenen Text wird ein starker Akzent schwächer.", "Without the spoken text a strong accent gets weaker.")
             : t("Klingt so, wie in der Aufnahme gesprochen wird.", "Sounds the way the recording is spoken."))
            .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
    }
}

extension VoiceSourceFields where Extra == EmptyView {
    init(files: [AssetRecord], source: String, assetID: String?, said: String, accent: String, language: String, open: Binding<String?>,
         choose: @escaping (String) -> Void, pick: @escaping (VoicePick) -> Void, changeText: @escaping (String) -> Void,
         changeAccent: @escaping (String) -> Void, menu: Bool = true) {
        self.init(files: files, source: source, assetID: assetID, said: said, accent: accent, language: language, open: open, choose: choose, pick: pick,
                  changeText: changeText, changeAccent: changeAccent, menu: menu, extra: { EmptyView() })
    }
}
