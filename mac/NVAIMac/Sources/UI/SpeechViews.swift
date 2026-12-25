import SwiftUI

/// Sprecherstimme im Reiter „Erzeugen“ (seit 0.5.3): Text, Stimme beschreiben oder aus einer Aufnahme übernehmen,
/// Sprache. Wie der Reiter „Sprache“ unter Windows. Seit Mac 1.0 schickt der große Knopf unten in „Generieren“ den Satz
/// ab (mit Zeit und Phasen), der Seed steht dort unter „Feineinstellung“.
struct SpeechForm: View {
    @EnvironmentObject var state: AppState
    // Im Fenster gemerkt statt @State (seit 0.5.9): Das Formular entsteht bei jedem Wechsel der Aufgabe neu und verlor
    // vorher Text, Stimme, Aufnahme und den laufenden Auftrag; die anderen Formulare behielten ihren Stand
    @SceneStorage("speech.text") private var text = ""
    @SceneStorage("speech.fromRecording") private var fromRecording = false
    @SceneStorage("speech.voice") private var voice = ""
    @SceneStorage("speech.recording") private var recordingID: String?
    @SceneStorage("speech.voiceText") private var voiceText = ""
    @SceneStorage("speech.language") private var language = "auto"
    @SceneStorage("speech.accent") private var accent = "keep"
    /// ohne gewählte Aufnahme: record (selbst aufnehmen) oder asset (Datei)
    @SceneStorage("speech.way") private var way = "asset"
    @State private var open: String? = LaunchOptions.voiceWay

    /// Berechnet statt einmal gespeichert (seit 0.5.9): „Automatisch“ folgt so dem Sprachwechsel der App.
    static var languageNames: [(id: String, label: String)] { [
        ("auto", t("Automatisch", "Automatic")), ("de", "Deutsch"), ("en", "English"), ("fr", "Français"),
        ("es", "Español"), ("it", "Italiano"), ("pt", "Português"), ("ru", "Русский"), ("zh", "中文"),
        ("ja", "日本語"), ("ko", "한국어"),
    ] }

    /// Aufnahmen, aus denen sich eine Stimme übernehmen lässt: Ton (auch eigene Sprecherzeilen), Videos, Uploads.
    private var recordings: [AssetRecord] { state.audios + state.videos + state.mediaUploads }
    private var spoken: [AssetRecord] { state.audios.filter { $0.meta["speech"]?.boolValue == true } }

    var body: some View {
        Text("Text").font(.subheadline.bold())
        TextEditor(text: $text)
            .font(.body)
            .frame(minHeight: 90)
            .overlay(alignment: .topLeading) {
                if text.isEmpty {
                    Text(t("Willkommen in der alten Mühle. Hier wurde früher Korn gemahlen.",
                           "Welcome to the old mill. Grain used to be ground here."))
                        .foregroundStyle(.tertiary).padding(6).allowsHitTesting(false)
                }
            }
            .border(.quaternary)
        Text(t("Der Text wird so gesprochen, wie er dasteht; Satzzeichen setzen Pausen.",
               "The text is spoken as written; punctuation sets the pauses."))
            .font(.caption).foregroundStyle(.secondary)
        Text(t("Stimme", "Voice")).font(.subheadline.bold())
        // Beschreiben, eine eigene Stimme, selbst aufnehmen oder eine Aufnahme (seit 1.11.0 wie unter Windows)
        VoiceSourceFields(files: recordings, source: !fromRecording ? "describe" : recordingID == nil ? way : "asset", assetID: fromRecording ? recordingID : nil,
                          said: voiceText, accent: accent, language: language, open: $open, choose: { v in
                              fromRecording = v != "describe"
                              recordingID = nil
                              voiceText = ""
                              if fromRecording { way = v }
                          }, pick: { p in
                              fromRecording = true
                              recordingID = p.id
                              voiceText = p.said
                              if let spoken = p.language { language = spoken }
                          }, changeText: { voiceText = $0 }, changeAccent: { accent = $0 })
        if !fromRecording && open == nil {
            TextField(t("z. B. eine ruhige, tiefe Männerstimme, etwa fünfzig, warm und leicht rau",
                        "e.g. a calm, deep male voice, about fifty, warm and slightly rough"), text: $voice, axis: .vertical)
                .lineLimit(2...4)
            Text(t("Geschlecht, Alter, Tonlage, Tempo und Stimmung in einem Satz; leer wählt das Modell selbst. Jeder Seed klingt "
                   + "etwas anders: Für dieselbe Stimme in weiteren Sätzen eine gelungene Zeile unter „aus einer Aufnahme“ wählen.",
                   "Gender, age, pitch, pace and mood in one sentence; empty lets the model choose. Every seed sounds a little "
                   + "different: for the same voice in further sentences, choose a good line under \"from a recording\"."))
                .font(.caption).foregroundStyle(.secondary)
        }
        Picker(t("Sprache", "Language"), selection: $language) {
            ForEach(Self.languageNames, id: \.id) { Text($0.label).tag($0.id) }
        }
        .fixedSize()
        if !spoken.isEmpty {
            Text(t("Zuletzt gesprochen", "Recently spoken")).font(.subheadline.bold()).padding(.top, 6)
            ForEach(spoken.prefix(20)) { asset in AudioRow(asset: asset) }
        }
    }
}

/// Qwen3-TTS unter „Modelle“: laden, Fortschritt, löschen (wie Stable Audio 3).
struct SpeechModelCard: View {
    @EnvironmentObject var state: AppState

    private var download: JobRecord? {
        state.jobs.first { $0.downloadModelID == SpeechCatalog.id && !$0.isFinished }
    }
    private var lastError: String? {
        state.jobs.first { $0.downloadModelID == SpeechCatalog.id }.flatMap { $0.status == "error" ? $0.error : nil }
    }

    var body: some View {
        GroupBox {
            VStack(alignment: .leading, spacing: 8) {
                HStack {
                    Text(SpeechCatalog.name).font(.headline)
                    FitBadges(fit: MacFit.of(needGB: MacFit.speechNeedGB),
                              recommended: MacRecommendations.isRecommended(SpeechCatalog.id))
                    EstimateBadge(id: SpeechCatalog.id)
                    Spacer()
                    Text(state.speechInstalled ? t("geladen", "downloaded") : t("nicht geladen", "not downloaded"))
                        .foregroundStyle(state.speechInstalled ? .green : .secondary)
                }
                Text(SpeechCatalog.description).font(.callout)
                Text("Download \(FlowFormat.num(SpeechCatalog.downloadGB, 1)) GB · " + t("10 Sprachen", "10 languages") + " · Apache-2.0")
                    .font(.caption).foregroundStyle(.secondary)
                if let download {
                    DownloadProgressRow(download: download)
                } else if let lastError {
                    Text(lastError).font(.caption).foregroundStyle(.red)
                }
                HStack {
                    if !state.speechInstalled {
                        Button(t("Herunterladen", "Download")) {
                            Task { _ = await JobQueue.shared.submitSpeechDownload() }
                        }
                        .disabled(download != nil)
                    } else {
                        Button(t("Löschen", "Delete"), role: .destructive) {
                            Task {
                                await SpeechEngine.shared.unload()
                                SpeechCatalog.delete()
                                state.refreshModels()
                            }
                        }
                    }
                }
            }
            .padding(6)
        }
    }
}
