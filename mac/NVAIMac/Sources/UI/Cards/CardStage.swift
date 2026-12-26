import SwiftUI

/// Rechte Seite der Charakterblätter: jede Ansicht der Karte mit ihren Kandidaten, zuletzt das Blatt
struct CardStage: View {
    let project: StudioProject
    let card: StudioCharacter
    @ObservedObject private var desk = CastDesk.shared
    @State private var composing = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                VStack(alignment: .leading, spacing: 3) {
                    HStack(alignment: .firstTextBaseline, spacing: 8) {
                        Text(CardNames.name(card)).font(.title2.weight(.semibold)).lineLimit(1)
                        Text(CardNames.one(card.kind)).foregroundStyle(.secondary)
                    }
                    if let e = card.cardError {
                        Text(verbatim: e).font(.callout).foregroundStyle(.red).textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
                    }
                }
                ForEach(CardPrompts.roles[card.kind] ?? []) { r in
                    CardRoleRow(project: project, card: card, role: r)
                    Divider()
                }
                sheet
            }
            .padding(14)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    /// Das Blatt braucht das Hauptbild oder bei Personen die Nahaufnahme, dazu eine zweite Ansicht
    private var sheet: some View {
        let views = card.images.filter { $0.chosen && $0.role != "sheet" }.count
        return VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Text(CardNames.view("sheet")).font(.headline)
                Text(t("alle gewählten Ansichten, etwa gleich groß", "all chosen views at about the same size")).font(.caption).foregroundStyle(.secondary).lineLimit(1)
                Spacer(minLength: 4)
                Button(composing ? t("Setzt zusammen …", "Composing …") : t("Blatt zusammensetzen", "Compose sheet")) {
                    composing = true
                    Task { await desk.sheet(card.id); composing = false }
                }
                .disabled(composing || views < 2 || !CardSheet.possible(card))
                .help(t("Setzt die gewählten Bilder ohne KI zu einem Blatt zusammen: Referenz für Videomodelle, die eine Figur aus einem Bild lernen (MiniMax H3).",
                        "Puts the chosen images together into one sheet without AI: a reference for video models that learn a character from one picture (MiniMax H3)."))
            }
            Candidates(project: project, card: card, images: card.images.filter { $0.role == "sheet" }, wide: true)
        }
    }
}

/// Eine Ansicht: Größe, Erzeugen mit Zeit, Prompt zum Nachlesen und Ändern, Kandidaten
private struct CardRoleRow: View {
    let project: StudioProject
    let card: StudioCharacter
    let role: CardPrompts.Role
    @ObservedObject private var studio = StudioModel.shared
    @ObservedObject private var desk = CastDesk.shared
    @ObservedObject private var center = RemoteCenter.shared
    @State private var open = false
    @State private var prompt = ""
    /// Getipptes gilt, bis es gespeichert ist
    @State private var typed: String?
    @State private var sending = false
    @State private var time: JobEstimate?
    @FocusState private var editing: Bool

    private var images: [CardImage] { card.images.filter { $0.role == role.id } }
    private var size: (width: Int, height: Int) { CardJobs.size(role, on: (try? CardJobs.plan(project, card, .init(role: role.id)))?.model.server ?? center.activeID) }
    private var running: [CardJob] { card.cardJobs.filter { $0.role == role.id } }
    private var locked: Bool { role.id != "main" && card.chosen("main") == nil }
    private var own: Bool { !(card.prompts[role.id] ?? "").isEmpty }
    private var fixesFace: Bool { CardPrompts.faceFixRoles.contains("\(card.kind)/\(role.id)") && card.cardSettings["face_fix"]?.boolValue ?? true }

    /// Alles, woraus der Prompt entsteht: Ändert sich etwas davon, wird er neu gebaut
    private var madeOf: [JSONValue] {
        let c = card, p = project.settings, parts: [JSONValue] = [.string(c.kind), .object(c.facts), .string(c.looksText), .string(c.styleText), .string(c.styleID), .array(c.refs.map(JSONValue.string)),
                                            c.variant ?? .null, .object(c.cardSettings), .string(c.prompts[role.id] ?? ""), .string(c.chosen("main")?.id ?? ""), .string(c.chosen("closeup")?.id ?? "")]
        return parts + c.loras.map { .string("\($0.modelID) \($0.strength)") } + [.string(p.style ?? ""), .string(p.styleText ?? ""), .string(center.activeID ?? ""), .int(center.modelsVersion)]
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Text(CardNames.view(role.id)).font(.headline)
                Text(verbatim: "\(size.width) × \(size.height)" + (fixesFace ? t(" · Gesicht wird bei Bedarf nachgerechnet", " · face recomputed when needed") : ""))
                    .font(.caption).foregroundStyle(.secondary).lineLimit(1)
                Spacer(minLength: 4)
                if running.isEmpty { generate } else { progress }
            }
            DisclosureGroup(isExpanded: $open) { editor } label: {
                Text(own ? t("Eigener Prompt", "Own prompt") : t("Prompt", "Prompt")).font(.caption).foregroundStyle(.secondary)
            }
            Candidates(project: project, card: card, images: images, wide: role.width > role.height)
        }
        .opacity(locked && images.isEmpty ? 0.6 : 1)
        .task(id: madeOf) {
            try? await Task.sleep(for: .milliseconds(120))
            guard !Task.isCancelled else { return }
            prompt = (try? CardJobs.prompt(project, card, role.id)) ?? ""
            time = locked ? nil : await CardJobs.estimate(project, card, .init(role: role.id))
        }
    }

    private var generate: some View {
        let n = CardJobs.count(card, .init(role: role.id))
        return HStack(spacing: 6) {
            if let s = time?.total { Text(FlowFormat.eta(s)).font(.caption).foregroundStyle(.secondary).monospacedDigit() }
            Button(images.isEmpty ? t("Erzeugen (\(n))", "Generate (\(n))") : t("Neu erzeugen (\(n))", "Generate again (\(n))")) {
                sending = true
                let text = typed?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
                Task { await desk.generate(card.id, role.id, prompt: text.isEmpty ? nil : text); sending = false }
            }
            .disabled(locked || sending)
            .accessibilityLabel("\(CardNames.view(role.id)): " + (images.isEmpty ? t("Erzeugen", "Generate") : t("Neu erzeugen", "Generate again")))
            .help(locked ? t("Erst ein Hauptbild erzeugen und wählen: Diese Ansicht entsteht mit ihm als Vorlage.", "Generate and choose a main image first: this view uses it as its reference.")
                  : FlowFormat.source(time))
        }
    }

    private var progress: some View {
        HStack(spacing: 6) {
            ProgressView().controlSize(.small)
            ForEach(running, id: \.job) { j in
                let p = studio.jobProgress[j.job]
                Text(verbatim: (j.fixedFrom != nil ? t("rechnet das Gesicht nach", "recomputing the face") : t("rechnet", "computing"))
                     + (p.map { " · \(Int(($0.progress * 100).rounded())) %" + ($0.stage.isEmpty ? "" : " · \($0.stage)") } ?? " …"))
                    .font(.caption).foregroundStyle(.blue).lineLimit(1)
                Button(t("Abbrechen", "Cancel")) { Task { try? await JobQueue.shared.cancel(j.job) } }.controlSize(.small)
            }
        }
    }

    private var editor: some View {
        VStack(alignment: .leading, spacing: 4) {
            TextEditor(text: Binding(get: { typed ?? prompt }, set: { if $0 != (typed ?? prompt) { typed = $0 } }))
                .font(.callout).frame(height: 120).scrollContentBackground(.hidden).padding(4).focused($editing)
                .background(Color(nsColor: .textBackgroundColor), in: RoundedRectangle(cornerRadius: 5))
                .overlay(RoundedRectangle(cornerRadius: 5).stroke(Color.secondary.opacity(0.3)))
                .onChange(of: editing) { _, now in if !now, let typed { save(typed) } }
                .accessibilityLabel(t("Prompt der Ansicht", "Prompt of the view"))
            HStack(alignment: .firstTextBaseline) {
                Text(own || typed != nil ? t("Dein eigener Text gilt für diese Ansicht.", "Your own text is used for this view.")
                     : t("Entsteht aus Foto, Stil, Angaben und Beschreibung; eine Änderung gilt sofort.", "Built from photo, style, details and description; a change applies at once."))
                    .font(.caption).foregroundStyle(.secondary)
                Spacer(minLength: 4)
                if own || typed != nil {
                    Button(t("Zurück zur Vorlage", "Back to the template")) { save("") }.controlSize(.small)
                }
            }
        }
        .padding(.top, 4)
    }

    /// Eigenen Text merken; leer = wieder aus der Karte gebaut
    private func save(_ text: String) {
        var all = card.prompts
        all[role.id] = text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? nil : text
        Task {
            await studio.run("character.update", ["id": .string(card.id), "prompts": .object(all.mapValues(JSONValue.string))])
            if typed == text || text.isEmpty { typed = nil }
        }
    }
}

/// Bilder einer Ansicht: Klick wählt, Doppelklick zeigt groß; darunter Prompt und Einstellungen des einen, das man fragt
struct Candidates: View {
    let project: StudioProject
    let card: StudioCharacter
    let images: [CardImage]
    var wide = false
    @ObservedObject private var studio = StudioModel.shared
    @ObservedObject private var desk = CastDesk.shared
    @State private var info: String?

    private var height: CGFloat { wide ? 170 : 230 }

    var body: some View {
        if !images.isEmpty {
            FlowWrap(spacing: 10) { ForEach(images) { tile($0) } }
            if let x = images.first(where: { $0.id == info }) {
                VStack(alignment: .leading, spacing: 4) {
                    if !x.prompt.isEmpty { Text(verbatim: x.prompt).font(.callout).textSelection(.enabled).fixedSize(horizontal: false, vertical: true) }
                    Text(verbatim: Self.settings(x.settings, project)).font(.caption).foregroundStyle(.secondary).textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
                }
                .padding(8)
                .frame(maxWidth: .infinity, alignment: .leading)
                .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(Color.secondary.opacity(0.25)))
            }
        }
    }

    private func zoom(_ x: CardImage) {
        let list = images.compactMap { AssetSnapshot.shared.get($0.assetID) }
        guard !list.isEmpty else { return }
        desk.zoom = .init(assets: list, index: list.firstIndex { $0.id == x.assetID } ?? 0)
    }

    private func tile(_ x: CardImage) -> some View {
        let r = AssetSnapshot.shared.get(x.assetID), w = r?.meta["width"]?.doubleValue ?? 0, h = r?.meta["height"]?.doubleValue ?? 0
        let ratio = w > 0 && h > 0 ? CGFloat(w / h) : wide ? 1.5 : 0.7
        return VStack(alignment: .leading, spacing: 3) {
            Group {
                if let r { AssetThumbnail(asset: r, maxSide: 640) } else { Color.secondary.opacity(0.15) }
            }
            .frame(width: min(420, height * ratio), height: min(height, 420 / ratio))
            .clipShape(RoundedRectangle(cornerRadius: 8))
            .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(x.chosen ? Color.green : Color.secondary.opacity(0.25), lineWidth: x.chosen ? 2.5 : 1))
            .contentShape(Rectangle())
            .onTapGesture(count: 2) { zoom(x) }
            .onTapGesture { if !x.chosen { Task { await studio.run("character.image", ["id": .string(card.id), "image_id": .string(x.id), "chosen": .bool(true)]) } } }
            .help(x.chosen ? t("Gewählt · Doppelklick: groß", "Chosen · double-click: large") : t("Klick: wählen · Doppelklick: groß", "Click: choose · double-click: large"))
            .accessibilityElement()
            .accessibilityLabel("\(CardNames.view(x.role)) \((images.firstIndex(of: x) ?? 0) + 1)")
            .accessibilityAddTraits(x.chosen ? [.isButton, .isSelected] : .isButton)
            HStack(spacing: 4) {
                Text(verbatim: [x.chosen ? t("✓ gewählt", "✓ chosen") : "", x.raw["fixed_from"]?.stringValue != nil ? t("Gesicht nachgerechnet", "face recomputed") : ""].filter { !$0.isEmpty }.joined(separator: " · "))
                    .font(.caption2).foregroundStyle(x.chosen ? Color.green : .secondary).lineLimit(1)
                Spacer(minLength: 0)
                tool("arrow.up.left.and.arrow.down.right", t("Groß ansehen", "View large")) { zoom(x) }
                tool("info.circle", t("Prompt und Einstellungen", "Prompt and settings")) { info = info == x.id ? nil : x.id }
                if card.kind == "person", !["sheet", "back"].contains(x.role) {
                    tool("face.smiling", t("Gesicht mit Nahaufnahme oder Hauptbild nachrechnen (neues Bild)", "Recompute the face from the close-up or main image (new image)")) {
                        Task { await desk.face(card.id, x.id) }
                    }
                }
                tool("xmark", t("Aus der Karte nehmen (die Datei bleibt im Projektordner)", "Remove from the card (the file stays in the project folder)")) {
                    Task { await studio.run("character.image", ["id": .string(card.id), "image_id": .string(x.id), "delete": .bool(true)]) }
                }
            }
            .frame(width: min(420, height * ratio))
        }
    }

    private func tool(_ symbol: String, _ label: String, _ action: @escaping () -> Void) -> some View {
        Button(action: action) { Image(systemName: symbol).font(.caption).frame(width: 18, height: 16).contentShape(Rectangle()) }
            .buttonStyle(.plain).foregroundStyle(.secondary).help(label).accessibilityLabel(label)
    }

    /// Einstellungen eines Bilds in einer Zeile
    static func settings(_ s: [String: JSONValue], _ p: StudioProject) -> String {
        func name(_ id: String) -> String { p.characters.first { $0.images.contains { $0.assetID == id } }?.name ?? id }
        var out: [String] = []
        if let id = s["style"]?.stringValue, !id.isEmpty {
            out.append(t("Stil", "style") + " " + (id == "own" ? t("in eigenen Worten", "in your own words") : StudioStyles.find(id)?.label ?? id))
        }
        if s.truthy("face_fix") {
            out.append(t("Gesicht nachgerechnet", "face recomputed") + (s["reference_asset_id"]?.stringValue.map { " (\(t("Vorlage", "reference")): \(name($0)))" } ?? ""))
        }
        if s.truthy("added") { out.append(t("übernommen", "added")) }
        if s.truthy("from_training") { out.append(t("Trainingsbild der LoRA", "training picture of the LoRA")) }
        if let from = s["composed_from"]?.objectValue { out.append(t("zusammengesetzt aus", "composed from") + " " + CardNames.order.filter { from[$0] != nil }.map(CardNames.view).joined(separator: ", ")) }
        if let id = s["model_id"]?.stringValue { out.append(CardModels.find(id)?.full ?? id) }
        if let w = s["width"]?.intValue, let h = s["height"]?.intValue { out.append("\(w) × \(h)") }
        if let seed = s["seed"]?.intValue { out.append("Seed \(seed)") }
        if let n = s["steps"]?.intValue, n > 0 { out.append(t("\(n) Schritte", "\(n) steps")) }
        if let cfg = s["cfg"]?.doubleValue, cfg > 0 { out.append("CFG \(FlowFormat.num(cfg, cfg == cfg.rounded() ? 0 : 1))") }
        let refs = (s["reference_asset_ids"]?.arrayValue ?? []).compactMap(\.stringValue)
        if !refs.isEmpty { out.append(t("Vorlagen", "references") + ": " + refs.map(name).joined(separator: ", ")) }
        let loras = (s["loras"]?.arrayValue ?? []).compactMap { $0["model_id"]?.stringValue }
        if !loras.isEmpty { out.append("LoRA: " + loras.map { StudioLoRAs.short(StudioLoRAs.name($0)) }.joined(separator: ", ")) }
        return out.joined(separator: " · ")
    }
}
