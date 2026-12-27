import AppKit
import SwiftUI

/// Für soziale Netzwerke (wie SocialDialog.tsx unter Windows): Plattformen wählen, wie ein Querformat-Film ins Hochformat kommt,
/// Begleittext mit Hashtags, dann „Paket erstellen“. Darunter die Pakete mit Fortschritt, Videos, Text und Freigabe.
struct StudioSocialSheet: View {
    @ObservedObject var model: StudioModel
    @EnvironmentObject private var state: AppState
    let onClose: () -> Void

    /// Eingaben je Projekt, solange die App läuft: Ein Klick auf „Schließen“ verwürfe sonst den ganzen Begleittext
    struct Draft: Equatable {
        var chosen: Set<String> = ["tiktok", "instagram_reels"]
        var fit = StudioRender.Fit.blur
        var language = StudioSocialSheet.ownLanguage
        var text = ""
        var subtitles: Bool?
    }
    @MainActor private static var drafts: [String: Draft] = [:]
    static var ownLanguage: String {
        let codes = StudioSocial.languages.map(\.0), own = String((Locale.preferredLanguages.first ?? "en").prefix(2))
        return codes.contains(own) ? own : Lang.current == .de ? "de" : "en"
    }

    @State private var draft = Draft()
    @State private var busy = ""
    @State private var error: String?

    private static let fits: [(StudioRender.Fit, de: String, en: String, helpDE: String, helpEN: String)] = [
        (.blur, "Ganzes Bild, unscharfer Hintergrund", "Whole picture, blurred background",
         "Nichts wird abgeschnitten; oben und unten eine weiche, dunkle Vergrößerung desselben Bildes.",
         "Nothing is cut off; above and below a soft, darkened enlargement of the same picture."),
        (.fill, "Mitte füllen", "Fill from the middle",
         "Füllt das Hochformat ganz, links und rechts fällt viel weg: nur, wenn das Wichtige in der Mitte ist.",
         "Fills the vertical frame; a lot is cut off left and right: only if what matters is in the middle."),
        (.fit, "Schwarze Ränder", "Black bars", "Ganzes Bild, oben und unten schwarz.", "Whole picture, black above and below."),
    ]

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ScrollView {
                if let p = model.project {
                    VStack(alignment: .leading, spacing: 12) {
                        head
                        places(p)
                        fitting
                        subtitles(p)
                        writing(p)
                        if let error { Text(error).font(.caption).foregroundStyle(.orange).textSelection(.enabled) }
                        let packs = StudioSocial.packages(p)
                        if !packs.isEmpty {
                            Divider()
                            Text(t("Pakete", "Packages")).font(.subheadline.weight(.semibold))
                            ForEach(packs.reversed(), id: \.packID) { SocialPack(model: model, pack: $0, empty: p.clips.isEmpty, busy: busy != "", again: again) }
                        }
                    }
                    .padding(16)
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
            }
            Divider()
            HStack {
                Spacer()
                Button(t("Schließen", "Close"), role: .cancel, action: onClose).keyboardShortcut(.cancelAction)
                Button(busy == "pack" ? t("legt an …", "creating …") : t("Paket erstellen", "Create package")) { create() }
                    .buttonStyle(.borderedProminent).tint(.green)
                    .disabled(draft.chosen.isEmpty || busy != "" || model.project?.clips.isEmpty ?? true)
                    .help(model.project?.clips.isEmpty ?? true ? t("Der Schnitt ist leer.", "The edit is empty.") : "")
            }
            .padding(12)
        }
        .frame(width: 680, height: 720)
        .onAppear { if let id = model.project?.id, let old = Self.drafts[id] { draft = old } }
        .onChange(of: draft) { _, new in if let id = model.project?.id { Self.drafts[id] = new } }
    }

    private var head: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(t("Für soziale Netzwerke", "For social media")).font(.headline)
            Text(t("Fassungen je Plattform mit Begleittext und Hashtags, zum Ansehen, Überarbeiten und Freigeben. Gepostet wird nichts: Die Plattformen nehmen Videos nur über eigene, geprüfte Apps an, das Paket lädst du selbst hoch.",
                   "Versions per platform with a post text and hashtags, to review, revise and approve. Nothing is posted: the platforms only accept videos through their own reviewed apps, so you upload the package yourself."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        }
    }

    private func places(_ p: StudioProject) -> some View {
        let length = Studio.seconds(p.editDuration), shown = Int(length.rounded())
        return VStack(alignment: .leading, spacing: 6) {
            Text(t("Plattformen", "Platforms")).font(.subheadline.weight(.semibold))
            LazyVGrid(columns: [GridItem(.flexible(), alignment: .topLeading), GridItem(.flexible(), alignment: .topLeading)], alignment: .leading, spacing: 8) {
                ForEach(StudioSocial.platforms) { x in
                    Toggle(isOn: Binding(get: { draft.chosen.contains(x.id) }, set: { if $0 { draft.chosen.insert(x.id) } else { draft.chosen.remove(x.id) } })) {
                        VStack(alignment: .leading, spacing: 1) {
                            HStack(spacing: 5) {
                                Text(x.label).fontWeight(.medium)
                                Text(x.size).font(.caption).foregroundStyle(.secondary)
                            }
                            if length > Double(x.most) {
                                Text(t("höchstens \(x.most) s, der Schnitt hat \(shown) s", "at most \(x.most) s, the edit has \(shown) s"))
                                    .font(.caption).foregroundStyle(.orange)
                            }
                        }
                    }
                    .toggleStyle(.checkbox)
                }
            }
        }
    }

    private var fitting: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(t("Querformat ins Hochformat", "Landscape into portrait")).font(.subheadline.weight(.semibold))
            HStack(alignment: .top, spacing: 8) {
                ForEach(Self.fits, id: \.0) { f in
                    let on = draft.fit == f.0
                    Button { draft.fit = f.0 } label: {
                        HStack(spacing: 8) {
                            FitPicture(fit: f.0)
                            Text(t(f.de, f.en)).font(.caption).multilineTextAlignment(.leading).fixedSize(horizontal: false, vertical: true)
                            Spacer(minLength: 0)
                        }
                        .padding(7).frame(maxWidth: .infinity, minHeight: 58, alignment: .leading)
                        .background(Color.secondary.opacity(0.08), in: RoundedRectangle(cornerRadius: 7))
                        .overlay(RoundedRectangle(cornerRadius: 7).stroke(on ? Color.green : Color.secondary.opacity(0.25), lineWidth: on ? 1.5 : 1))
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .help(t(f.helpDE, f.helpEN))
                    .accessibilityAddTraits(on ? .isSelected : [])
                }
            }
        }
    }

    private func speaks(_ p: StudioProject) -> Bool { p.scenes.contains { $0.lane == "voice" } || !StudioCommands.subtitleLines(p).isEmpty }

    private func subtitles(_ p: StudioProject) -> some View {
        let speaks = speaks(p)
        return VStack(alignment: .leading, spacing: 3) {
            Toggle(isOn: Binding(get: { draft.subtitles ?? speaks }, set: { draft.subtitles = $0 })) {
                Text(t("Untertitel aus den gesprochenen Sätzen einblenden", "Show the spoken lines as subtitles"))
            }
            .toggleStyle(.checkbox)
            Text((speaks ? t("Auf einer eigenen Textspur, dort änderbar; viele schauen ohne Ton.", "On a text track of their own, editable there; many watch without sound.")
                  : t("In diesem Projekt spricht niemand.", "Nobody speaks in this project.")) + " "
                 + t("Texte bleiben in jeder Fassung im sicheren Bereich, im Hochformat frei von den Knöpfen rechts und dem Begleittext unten.",
                     "Texts stay inside the safe area of every version; in portrait clear of the buttons on the right and the caption at the bottom."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        }
    }

    private func writing(_ p: StudioProject) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(t("Begleittext mit Hashtags", "Post text with hashtags")).font(.subheadline.weight(.semibold))
            HStack(spacing: 8) {
                Picker("", selection: $draft.language) { ForEach(StudioSocial.languages, id: \.0) { Text($0.1).tag($0.0) } }
                    .labelsHidden().frame(width: 130, alignment: .leading).help(t("Sprache des Textes", "Language of the text"))
                Button(busy == "text" ? t("schreibt …", "writing …") : t("Vorschlagen", "Suggest")) { suggest(p) }.disabled(busy != "")
                Text(waits ? t("Wartet, bis der laufende Auftrag fertig ist.", "Waiting until the running job is finished.")
                     : t("Das lokale Sprachmodell schreibt aus dem, was im Film gesprochen wird.", "The local language model writes from what is spoken in the film."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            ZStack(alignment: .topLeading) {
                TextEditor(text: $draft.text).font(.callout).frame(height: 92).scrollContentBackground(.hidden)
                if draft.text.isEmpty {
                    Text(t("Erste Zeile als Aufhänger, ein, zwei Sätze, dann eine Zeile mit Hashtags.", "A hook line, one or two sentences, then one line of hashtags."))
                        .font(.callout).foregroundStyle(.tertiary).padding(.leading, 5).allowsHitTesting(false)
                }
            }
            .padding(5)
            .background(Color(nsColor: .textBackgroundColor).opacity(0.6), in: RoundedRectangle(cornerRadius: 6))
            Text("\(draft.text.count) / 2200").font(.caption2.monospacedDigit()).foregroundStyle(draft.text.count > 2200 ? Color.orange : .secondary)
        }
    }

    /// Der Text steht in der Warteschlange hinter einem anderen Auftrag
    private var waits: Bool { busy == "text" && StudioSocial.model != nil && state.runningJob.map { $0.kind != "expand_prompt" } ?? false }

    private func suggest(_ p: StudioProject) {
        (busy, error) = ("text", nil)
        let language = draft.language
        Task {
            do { draft.text = try await StudioSocial.suggest(p, language) } catch { self.error = error.localizedDescription }
            busy = ""
        }
    }

    private func create() {
        guard let p = model.project else { return }
        let d = draft, subtitles = d.subtitles ?? speaks(p)
        pack(d.chosen.sorted(), d.fit.rawValue, String(d.text.prefix(2200)), d.language, subtitles, instead: nil)
    }

    /// Ein gescheitertes Paket noch einmal, mit seinen Angaben und an seiner Stelle
    private func again(_ x: JSONValue) {
        pack((x["platforms"]?.arrayValue ?? []).compactMap(\.stringValue), x["fit"]?.stringValue ?? "blur", x["text"]?.stringValue ?? "",
             x["language"]?.stringValue ?? "en", false, instead: x["id"]?.stringValue)
    }

    private func pack(_ platforms: [String], _ fit: String, _ text: String, _ language: String, _ subtitles: Bool, instead: String?) {
        guard let id = model.project?.id else { return }
        (busy, error) = ("pack", nil)
        Task {
            await model.commitEdits()
            do {
                _ = try await StudioSocial.package(model.store, id, platforms: platforms, fit: fit, text: text, language: language, subtitles: subtitles)
                if let instead { await model.run("social.delete", ["id": .string(instead)]) }
            } catch { self.error = error.localizedDescription }
            busy = ""
        }
    }
}

private extension JSONValue { var packID: String { self["id"]?.stringValue ?? "" } }

/// Kleines Bild der drei Arten, einen Querformat-Film ins Hochformat zu bringen
private struct FitPicture: View {
    let fit: StudioRender.Fit

    var body: some View {
        ZStack {
            Rectangle().fill(fit == .fit ? Color.black : Color.teal.opacity(fit == .fill ? 0.9 : 0.35))
            if fit != .fill { Rectangle().fill(Color.teal.opacity(0.9)).frame(height: 14) }
            Circle().fill(.white.opacity(0.9)).frame(width: 7, height: 7)
        }
        .frame(width: 25, height: 44)
        .clipShape(RoundedRectangle(cornerRadius: 3))
        .overlay(RoundedRectangle(cornerRadius: 3).stroke(.secondary.opacity(0.4)))
        .accessibilityHidden(true)
    }
}

/// Ein Paket mit seinen Videos, dem Text und der Freigabe
private struct SocialPack: View {
    @ObservedObject var model: StudioModel
    @EnvironmentObject private var state: AppState
    let pack: JSONValue
    let empty: Bool, busy: Bool
    let again: (JSONValue) -> Void

    private struct Video: Identifiable { let id: String, name: String; var asset: AssetRecord?; var progress: Double?; var problem: String? }

    /// Stand der Exporte: laufende aus der Auftragsliste, fertige aus der Ablage (auch nach einem Neustart der App)
    private var videos: [Video] {
        (pack["exports"]?.objectValue ?? [:]).sorted { $0.key > $1.key }.map { preset, job in
            let id = job.stringValue ?? "", p = StudioRender.preset(preset), name = p.flatMap { x in x.width.flatMap { w in x.height.map { "\(w) × \($0)" } } } ?? preset
            if let j = state.jobs.first(where: { $0.id == id }), !j.isFinished { return Video(id: preset, name: name, progress: j.progress) }
            if let a = AssetSnapshot.shared.all({ $0.jobID == id }).first { return Video(id: preset, name: name, asset: a) }
            guard let j = state.jobs.first(where: { $0.id == id }) else { return Video(id: preset, name: name, problem: t("Datei fehlt", "file missing")) }
            return Video(id: preset, name: name, problem: j.status == "cancelled" ? t("abgebrochen", "cancelled") : j.error ?? t("Datei fehlt", "file missing"))
        }
    }

    var body: some View {
        let id = pack["id"]?.stringValue ?? "", videos = videos, done = videos.allSatisfy { $0.asset != nil }, broken = videos.contains { $0.problem != nil }
        let approved = pack["approved_at"]?.doubleValue != nil, text = pack["text"]?.stringValue ?? ""
        VStack(alignment: .leading, spacing: 7) {
            HStack(spacing: 7) {
                Text(Date(timeIntervalSince1970: pack["created_at"]?.doubleValue ?? 0).formatted(Date.FormatStyle(date: .abbreviated, time: .shortened, locale: Locale(identifier: Lang.ui == .de ? "de_DE" : "en_GB"))))
                    .font(.callout.weight(.semibold))
                Text((pack["platforms"]?.arrayValue ?? []).compactMap { $0.stringValue.flatMap(StudioSocial.platform)?.label }.joined(separator: ", "))
                    .font(.caption).foregroundStyle(.secondary).lineLimit(1)
                Spacer(minLength: 0)
                Text(approved ? t("freigegeben", "approved") : done ? t("zur Freigabe", "awaiting approval") : broken ? t("unvollständig", "incomplete") : t("wird gerechnet", "rendering"))
                    .font(.caption2).padding(.horizontal, 6).padding(.vertical, 2)
                    .foregroundStyle(approved ? Color.green : .secondary)
                    .overlay(Capsule().stroke(approved ? Color.green : Color.secondary.opacity(0.5)))
            }
            HStack(spacing: 12) {
                ForEach(videos) { v in
                    if let a = v.asset {
                        Button { NSWorkspace.shared.activateFileViewerSelecting([AssetStore.shared.fileURL(a.filename)]) } label: { Label(v.name, systemImage: "folder") }
                            .help(t("Im Finder zeigen", "Show in Finder"))
                    } else if let problem = v.problem {
                        Text("\(v.name): \(problem)").font(.caption).foregroundStyle(.orange).lineLimit(2).help(problem)
                    } else {
                        HStack(spacing: 5) {
                            Text(v.name).font(.caption).foregroundStyle(.secondary)
                            ProgressView(value: v.progress ?? 0).frame(width: 70)
                            Text("\(Int(((v.progress ?? 0) * 100).rounded())) %").font(.caption.monospacedDigit()).foregroundStyle(.secondary)
                        }
                    }
                }
            }
            .controlSize(.small)
            ForEach((pack["warnings"]?.arrayValue ?? []).compactMap(\.stringValue), id: \.self) { Text($0).font(.caption).foregroundStyle(.orange) }
            CommitEditor(label: t("Begleittext", "Post text"), value: text, lines: 5) { new in
                Task { await model.run("social.update", ["id": .string(id), "text": .string(new)]) }
            }
            .id(id)
            HStack(spacing: 6) {
                if broken {
                    Button("↻ " + t("Noch einmal", "Try again")) { again(pack) }.disabled(busy || empty)
                        .help(t("Rechnet dieses Paket mit denselben Angaben neu, aus dem heutigen Schnitt", "Renders this package again with the same settings, from the current edit"))
                }
                if !text.isEmpty {
                    Button(t("Text kopieren", "Copy text")) {
                        NSPasteboard.general.clearContents()
                        NSPasteboard.general.setString(text, forType: .string)
                    }
                }
                Button(approved ? t("Freigabe zurücknehmen", "Withdraw approval") : t("Freigeben", "Approve")) {
                    Task { await model.run("social.update", ["id": .string(id), "approved": .bool(!approved)]) }
                }
                .disabled(!done)
                .help(t("Nur du gibst frei; danach lädst du die Videos selbst hoch.", "Only you approve; then you upload the videos yourself."))
                Button(t("Aus der Liste nehmen", "Remove from the list")) { Task { await model.run("social.delete", ["id": .string(id)]) } }
                    .help(t("Videos und Textdatei bleiben im Ordner der Ergebnisse.", "The videos and the text file stay in the results folder."))
            }
            .controlSize(.small)
        }
        .padding(9)
        .background(Color.secondary.opacity(0.07), in: RoundedRectangle(cornerRadius: 8))
    }
}
