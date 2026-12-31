import SwiftUI

/// Karte löschen mit Rückfrage: Im Studio und unter Generieren ist es derselbe Eintrag. Der Verlauf hält ihn einen Tag bereit.
struct CardDelete: View {
    enum Place { case studio, generate }

    let project: StudioProject
    let card: StudioCharacter
    /// wo der Knopf steht: Die Rückfrage nennt die andere Stelle
    let place: Place
    var done: () -> Void = {}
    @State private var ask = false
    @State private var busy = false

    var body: some View {
        if ask { question } else {
            Button(t("Karte löschen", "Delete card"), role: .destructive) { ask = true }.controlSize(.small)
        }
    }

    private var question: some View {
        let name = CardNames.name(card)
        let used = project.scenes.filter { $0.params["character"]?.stringValue == card.id || ($0.params["characters"]?.arrayValue ?? []).contains { $0.stringValue == card.id } }
        let names = used.prefix(3).map { t("„\(CardNames.scene($0))“", "“\(CardNames.scene($0))”") }.joined(separator: ", ")
        let more = used.count > 3 ? t(" und \(used.count - 3) weitere", " and \(used.count - 3) more") : ""
        return VStack(alignment: .leading, spacing: 6) {
            Text(t("Karte „\(name)“ löschen?", "Delete the card “\(name)”?")).font(.callout.weight(.semibold))
            point(place == .studio ? t("Es ist dieselbe Karte wie unter Generieren → Charakterblätter: Sie wird auch dort gelöscht.", "It is the same card as under Generate → Character sheets: it is deleted there too.")
                  : t("Es ist dieselbe Karte wie im Studio, Projekt „\(project.name)“: Sie wird auch dort gelöscht.", "It is the same card as in the Studio, project “\(project.name)”: it is deleted there too."))
            if used.count == 1 { point(t("Eine Szene verliert sie: \(names).", "One scene loses it: \(names).")) }
            if used.count > 1 { point(t("\(used.count) Szenen verlieren sie: \(names)\(more).", "\(used.count) scenes lose it: \(names)\(more).")) }
            point(t("Ihre Bilder bleiben im Projektordner, Kopien der Karte in anderen Projekten bleiben auch.", "Its pictures stay in the project folder, copies of the card in other projects stay too."))
            Text(t("Einen Tag lang kannst du sie im Verlauf aus dem Papierkorb wiederherstellen, dort auch endgültig löschen.", "For one day you can restore it from the trash in the History, or delete it there for good."))
                .font(.caption).fixedSize(horizontal: false, vertical: true)
            HStack(spacing: 8) {
                Button(t("Löschen", "Delete"), role: .destructive) {
                    busy = true
                    Task {
                        if await StudioModel.shared.run("character.delete", ["id": .string(card.id)]) != nil { done() }
                        busy = false
                        ask = false
                    }
                }
                .disabled(busy)
                Button(t("Abbrechen", "Cancel")) { ask = false }.keyboardShortcut(.cancelAction)
            }
            .controlSize(.small)
        }
        .padding(10)
        .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(Color.red.opacity(0.55)))
        .revealed()
        .accessibilityElement(children: .contain)
        .accessibilityLabel(t("Karte „\(name)“ löschen?", "Delete the card “\(name)”?"))
    }

    private func point(_ text: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 5) {
            Text(verbatim: "•")
            Text(text).fixedSize(horizontal: false, vertical: true)
        }
        .font(.caption).foregroundStyle(.secondary)
    }
}

/// Gelöschte Charakterkarten im Papierkorb des Verlaufs: einen Tag lang wiederherstellbar, hier auch endgültig zu löschen
struct DeletedCardsView: View {
    /// Wie viele es sind, für den Knopf im Verlauf
    @Binding var count: Int
    @ObservedObject private var studio = StudioModel.shared
    @EnvironmentObject private var state: AppState
    @State private var cards: [DeletedCard] = []
    @State private var message = ""
    @State private var failed = false

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if !cards.isEmpty {
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    Text(t("Gelöschte Charakterkarten", "Deleted character cards")).font(.headline)
                    Text(t("einen Tag lang wiederherstellbar", "can be restored for one day")).font(.caption).foregroundStyle(.secondary)
                }
                if cards.count > 3 {
                    ScrollView { rows }.frame(height: 190)
                } else { rows }
            }
            if !message.isEmpty {
                HStack(alignment: .firstTextBaseline) {
                    Text(verbatim: message).font(.callout).foregroundStyle(failed ? Color.red : .primary).textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 4)
                    Button { message = "" } label: { Image(systemName: "xmark") }.buttonStyle(.borderless).accessibilityLabel(t("Meldung schließen", "Close message"))
                }
            }
        }
        .padding(.horizontal, 14).padding(.vertical, cards.isEmpty && message.isEmpty ? 0 : 10)
        .frame(maxWidth: .infinity, alignment: .leading)
        // Auch nach einem Löschen im Studio oder unter Generieren, solange der Verlauf offen ist
        .task(id: studio.project?.characters.map(\.id) ?? []) { await load() }
    }

    private var rows: some View {
        VStack(alignment: .leading, spacing: 6) {
            ForEach(cards) { c in
                DeletedCardRow(card: c, projects: studio.projects) { text, bad in
                    message = text
                    failed = bad
                    await load()
                    if !bad { await state.refresh() }
                }
            }
        }
    }

    private func load() async {
        cards = await CardSource.deleted(.shared)
        count = cards.count
        if studio.projects.isEmpty, cards.contains(where: { !$0.projectExists }) { await studio.reloadList() }
    }
}

private struct DeletedCardRow: View {
    let card: DeletedCard
    let projects: [(id: String, name: String)]
    let done: (String, Bool) async -> Void
    @State private var sure = false
    @State private var pictures = false
    @State private var busy = false
    /// Gibt es ihr Projekt nicht mehr, wählt der Nutzer ein anderes
    @State private var target = ""

    private var name: String { card.name.trimmingCharacters(in: .whitespaces).isEmpty ? t("Ohne Namen", "Unnamed") : card.name }
    private var into: String { target.isEmpty ? projects.first?.id ?? "" : target }

    var body: some View {
        HStack(spacing: 10) {
            CardPicture(assetID: card.assetID, kind: card.kind, width: 40, height: 48)
            VStack(alignment: .leading, spacing: 1) {
                HStack(alignment: .firstTextBaseline, spacing: 6) {
                    Text(name).font(.callout.weight(.semibold)).lineLimit(1)
                    Text(CardNames.one(card.kind)).font(.caption).foregroundStyle(.secondary)
                }
                Text(verbatim: detail).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 6)
            if sure { confirm } else { actions }
        }
        .padding(8)
        .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(Color.secondary.opacity(0.25)))
    }

    private var detail: String {
        let when = Date(timeIntervalSince1970: card.deletedAt).formatted(date: .omitted, time: .shortened), s = card.expiresAt - Date().timeIntervalSince1970
        let left = s >= 5400 ? t("noch \(Int((s / 3600).rounded())) Std.", "\(Int((s / 3600).rounded())) h left")
            : t("noch \(max(1, Int((s / 60).rounded()))) Min.", "\(max(1, Int((s / 60).rounded()))) min left")
        return [card.projectExists ? t("Projekt „\(card.projectName)“", "Project “\(card.projectName)”")
                    : t("Projekt „\(card.projectName)“ gibt es nicht mehr", "The project “\(card.projectName)” no longer exists"),
                t("gelöscht \(when)", "deleted \(when)"), left].joined(separator: " · ")
    }

    private var actions: some View {
        HStack(spacing: 8) {
            if !card.projectExists, !projects.isEmpty {
                Picker(t("In welches Projekt?", "Into which project?"), selection: Binding(get: { into }, set: { target = $0 })) {
                    ForEach(projects, id: \.id) { Text($0.name).tag($0.id) }
                }
                .labelsHidden().frame(maxWidth: 180).help(t("In welches Projekt?", "Into which project?"))
            }
            Button("↺ " + t("Wiederherstellen", "Restore card")) { Task { await restore() } }.disabled(busy || (!card.projectExists && into.isEmpty))
            Button(t("Endgültig löschen", "Delete for good"), role: .destructive) { sure = true }.disabled(busy)
        }
        .controlSize(.small)
    }

    private var confirm: some View {
        HStack(spacing: 8) {
            VStack(alignment: .leading, spacing: 2) {
                Text(t("Endgültig löschen? Danach ist sie weg.", "Delete for good? It is gone after that.")).font(.callout)
                if card.pictures > 0 {
                    Toggle(t("auch ihre erzeugten Bilder (\(card.pictures))", "its generated pictures too (\(card.pictures))"), isOn: $pictures).font(.caption)
                }
            }
            Button(t("Ja, löschen", "Yes, delete"), role: .destructive) { Task { await forever() } }.disabled(busy)
            Button(t("Abbrechen", "Cancel")) { sure = false }
        }
        .controlSize(.small)
    }

    private func restore() async {
        busy = true
        defer { busy = false }
        let pid = card.projectExists ? card.project : into
        var params: StudioParams = ["id": .string(card.card)]
        if !card.projectExists { params["project"] = .string(card.project) }
        do {
            let (p, result) = try await StudioStore.shared.apply(pid, "character.restore", params)
            let scenes = result["scenes"]?.intValue ?? 0
            await done(scenes > 0 ? t("„\(name)“ ist zurück im Projekt „\(p.name)“, auch in den Szenen (\(scenes)).", "“\(name)” is back in the project “\(p.name)”, in its scenes too (\(scenes)).")
                       : t("„\(name)“ ist zurück im Projekt „\(p.name)“.", "“\(name)” is back in the project “\(p.name)”."), false)
        } catch { await done(error.localizedDescription, true) }
    }

    private func forever() async {
        busy = true
        defer { busy = false }
        do {
            let r = try await CardSource.deleteForever(.shared, card.project, card.card, pictures: pictures && card.pictures > 0)
            let kept = r.kept > 0 ? " " + t("Bilder, die ein Projekt noch nutzt, bleiben (\(r.kept)).", "Pictures a project still uses stay (\(r.kept)).") : ""
            let mb = FlowFormat.num(Double(r.bytes) / 1_000_000, 1)
            await done((r.pictures > 0 ? t("„\(name)“ endgültig gelöscht, Bilder: \(r.pictures), \(mb) MB frei.", "“\(name)” deleted for good, pictures: \(r.pictures), \(mb) MB freed.")
                        : t("„\(name)“ endgültig gelöscht.", "“\(name)” deleted for good.")) + kept, false)
        } catch { await done(error.localizedDescription, true) }
    }
}
