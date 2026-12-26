import AppKit
import SwiftUI

/// Große Vorschau neben dem Mauszeiger, solange man auf ein kleines Kartenbild zeigt. Ein eigenes Fenster, das keine Klicks nimmt:
/// So schneidet der schmale Inspector nichts ab, und der Klick auf das Bild darunter kommt an.
@MainActor
enum CardPeek {
    private static var panel: NSPanel?
    private static var wait: Task<Void, Never>?

    static func show(_ asset: String, _ label: String) {
        wait?.cancel()
        wait = Task {
            try? await Task.sleep(for: .milliseconds(250))
            guard !Task.isCancelled, let r = AssetSnapshot.shared.get(asset), let image = await Thumbnails.image(for: r, maxSide: 640), !Task.isCancelled else { return }
            open(image, label)
        }
    }

    static func hide() {
        wait?.cancel()
        panel?.orderOut(nil)
        panel = nil
    }

    private static func open(_ image: NSImage, _ label: String) {
        panel?.orderOut(nil)
        let ratio = image.size.width / max(1, image.size.height), side: CGFloat = 320
        let w = ratio >= 1 ? side : side * ratio, h = ratio >= 1 ? side / ratio : side
        let view = VStack(spacing: 4) {
            Image(nsImage: image).resizable().scaledToFit().frame(width: w, height: h).clipShape(RoundedRectangle(cornerRadius: 8))
            Text(verbatim: label).font(.caption).lineLimit(1)
        }
        .padding(8)
        .background(Color(nsColor: .windowBackgroundColor), in: RoundedRectangle(cornerRadius: 12))
        let size = NSSize(width: w + 16, height: h + 40), at = NSEvent.mouseLocation
        let screen = NSScreen.screens.first { $0.frame.contains(at) }?.visibleFrame ?? .zero
        let x = at.x - size.width - 60 >= screen.minX ? at.x - size.width - 60 : at.x + 60
        let y = min(max(screen.minY + 8, at.y - size.height / 2), screen.maxY - size.height - 8)
        let p = NSPanel(contentRect: NSRect(origin: NSPoint(x: x, y: y), size: size), styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        p.isOpaque = false
        p.backgroundColor = .clear
        p.hasShadow = true
        p.level = .floating
        p.ignoresMouseEvents = true
        p.contentView = NSHostingView(rootView: view)
        p.orderFront(nil)
        panel = p
    }
}

extension View {
    /// Beim Zeigen das Bild groß daneben
    func peeks(_ asset: String?, _ label: String) -> some View {
        onHover { on in if on, let asset { CardPeek.show(asset, label) } else { CardPeek.hide() } }
            .onDisappear { CardPeek.hide() }
    }
}

/// Charakterkarten einer Szene: die Karten des Projekts als Kacheln, nach Art geordnet; angeklickt gehören sie zur Szene. Je
/// gewählter Karte die Ansichten, die als Referenz ins Bild gehen, ihre LoRAs und woher ihr Aussehen hier kommt.
struct SceneCastView: View {
    @EnvironmentObject private var state: AppState
    @ObservedObject var model: StudioModel
    @ObservedObject private var center = RemoteCenter.shared
    let project: StudioProject
    let scene: StudioScene
    let update: (StudioParams) -> Void
    @State private var more = false

    private static func strings(_ v: JSONValue?) -> [String] { (v?.arrayValue ?? []).compactMap(\.stringValue) }
    private var chosen: [String] { Self.strings(scene.params["characters"]) }
    private var off: Set<String> { Set(Self.strings(scene.params["loras_off"])) }

    /// Karten, die im Bild etwas bewirken, dazu schon gewählte (eine reine Stimme ließe sich sonst nicht abwählen)
    private static func cards(_ p: StudioProject, _ chosen: [String]) -> [StudioCharacter] { p.characters.filter { $0.isCard || chosen.contains($0.id) } }

    /// Kopfzeile des Abschnitts: gewählte Karten oder der Stand
    static func summary(_ p: StudioProject, _ s: StudioScene) -> String {
        let ids = strings(s.params["characters"]), all = cards(p, ids), names = all.filter { ids.contains($0.id) }.map(CardNames.name)
        if !names.isEmpty { return names.joined(separator: ", ") }
        return all.isEmpty ? t("noch keine Karten", "no cards yet") : t("keine gewählt (\(all.count) im Projekt)", "none chosen (\(all.count) in the project)")
    }

    /// Je Ansicht das gewählte Bild, sonst das neueste
    static func views(_ c: StudioCharacter) -> [(role: String, asset: String)] {
        CardNames.order.compactMap { role in
            let of = c.images.filter { $0.role == role }
            return (of.first(where: \.chosen) ?? of.max { ($0.raw["at"]?.doubleValue ?? 0) < ($1.raw["at"]?.doubleValue ?? 0) }).map { (role, $0.assetID) }
        }
    }

    private func roles(_ c: StudioCharacter) -> [String] {
        let have = Self.views(c).map(\.role), own = Self.strings(scene.params["cast_views"]?[c.id]).filter(have.contains)
        if !own.isEmpty { return own }
        let preset = CardCast.startRoles(c.kind).filter(have.contains)
        return preset.isEmpty ? Array(have.prefix(1)) : preset
    }

    private func toggle(_ c: StudioCharacter) {
        CardPeek.hide()
        let on = chosen.contains(c.id)
        if !on { more = true }  // mehrere nacheinander anklicken: die übrigen bleiben offen
        update(["params": .object(["characters": .array((on ? chosen.filter { $0 != c.id } : chosen + [c.id]).map(JSONValue.string))])])
    }

    private func toggle(_ c: StudioCharacter, view role: String) {
        let now = roles(c)
        guard !(now.contains(role) && now.count == 1) else { return }  // eine Ansicht bleibt; ganz ohne Bild: Karte abwählen
        var all = scene.params["cast_views"]?.objectValue ?? [:]
        all[c.id] = .array((now.contains(role) ? now.filter { $0 != role } : now + [role]).map(JSONValue.string))
        update(["params": .object(["cast_views": .object(all)])])
    }

    var body: some View {
        let cards = Self.cards(project, chosen), picked = cards.filter { chosen.contains($0.id) }, others = cards.filter { !chosen.contains($0.id) }
        VStack(alignment: .leading, spacing: 8) {
            if cards.isEmpty {
                note(t("Noch keine Charakterkarten in diesem Projekt. Eine Karte hält Gesicht, Kleidung oder Fahrzeug über alle Einstellungen gleich: mit Bildern aus Generieren → Charakterblätter oder mit einer LoRA.",
                       "No character cards in this project yet. A card keeps a face, clothes or a vehicle the same across every shot: with pictures from Generate → Character sheets or with a LoRA."))
            } else {
                let look = LookOf(project: project, scene: scene, picked: picked, off: off)
                ForEach(picked, id: \.id) { pick($0, look) }
                if let better = look.better {
                    Button(t("\(better.name) für diese Szene nehmen", "Use \(better.name) for this scene")) { update(["model_id": .string(better.id)]) }.controlSize(.small)
                }
                if !picked.isEmpty, !others.isEmpty {
                    Button(more ? t("Weitere Karten ausblenden", "Hide the other cards") : t("+ weitere Karten (\(others.count))", "+ more cards (\(others.count))")) { more.toggle() }
                        .buttonStyle(.link)
                }
                if !others.isEmpty, picked.isEmpty || more { grid(others) }
                note(!picked.isEmpty && scene.kind == "image"
                     ? t("Die Beschreibung der Karten kommt vor den Prompt, dazu ihre LoRA oder die markierten Ansichten als Referenzbilder, je nachdem, was das Bildmodell nimmt. Nur Karten wählen, die im Bild zu sehen sind.",
                         "The cards' descriptions go before the prompt, plus their LoRA or the marked views as reference images, depending on what the image model takes. Only choose cards that are seen in the picture.")
                     : !picked.isEmpty
                     ? t("„Startbild erzeugen“ setzt die Beschreibung der Karten vor den Prompt und nimmt das Modell, das die meisten von ihnen hält: ihre LoRA oder die markierten Ansichten als Referenzbilder. Für eine Seitenaufnahme die Seitenansicht markieren. Nur Karten wählen, die im Bild zu sehen sind.",
                         "“Generate start image” puts the cards' descriptions before the prompt and takes the model that keeps most of them: their LoRA, or the marked views as reference images. For a side shot, mark the side view. Only choose cards that are seen in the picture.")
                     : t("Karten anklicken, die in dieser Einstellung zu sehen sind.", "Click the cards that are seen in this shot."))
            }
            FlowWrap(spacing: 6) {
                Button(cards.isEmpty ? t("Erste Karte anlegen →", "Create the first card →") : t("Charakterblätter öffnen →", "Open character sheets →")) { state.openCast() }
                    .help(t("Generieren → Charakterblätter mit diesem Projekt öffnen: Karten anlegen, Ansichten erzeugen und wählen",
                            "Open Generate → Character sheets with this project: create cards, make and choose views"))
                LoRACharacterMenu(cards: project.characters) { id in await model.run("character.add", ["from_lora": .string(id), "scene": .string(scene.id)]) }
            }
            .controlSize(.small)
        }
        .padding(.top, 2)
    }

    private func note(_ text: String) -> some View { Text(text).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }

    private func grid(_ list: [StudioCharacter]) -> some View {
        ForEach(CardFacts.kinds, id: \.self) { kind in
            let of = list.filter { $0.kind == kind }
            if !of.isEmpty {
                VStack(alignment: .leading, spacing: 2) {
                    FlowLabel(text: CardNames.many(kind))
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 92), spacing: 4, alignment: .top)], alignment: .leading, spacing: 4) {
                        ForEach(of, id: \.id) { c in
                            let face = CardSource.face(c)?.id ?? Self.views(c).first?.asset
                            CardTile(name: CardNames.name(c), kind: c.kind, assetID: face, note: c.loras.isEmpty ? "" : "LoRA", help: t("Klick: in die Szene nehmen", "Click: put into the scene")) { toggle(c) }
                                .peeks(face, CardNames.name(c))
                        }
                    }
                }
            }
        }
    }

    private func pick(_ c: StudioCharacter, _ look: LookOf) -> some View {
        let views = Self.views(c), on = roles(c)
        return VStack(alignment: .leading, spacing: 5) {
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                Text(CardNames.name(c)).font(.callout.weight(.semibold)).lineLimit(1)
                Text(CardNames.one(c.kind)).font(.caption).foregroundStyle(.secondary)
                Spacer(minLength: 4)
                Button(t("Karte öffnen", "Open card")) { state.openCast(c.id) }.controlSize(.mini)
                    .help(t("Diese Karte unter Generieren → Charakterblätter öffnen", "Open this card under Generate → Character sheets"))
                Button { toggle(c) } label: { Image(systemName: "xmark") }.buttonStyle(.borderless).controlSize(.mini)
                    .help(t("Aus der Szene nehmen", "Remove from the scene")).accessibilityLabel(t("\(CardNames.name(c)) aus der Szene nehmen", "Remove \(CardNames.name(c)) from the scene"))
            }
            if !c.looksText.isEmpty { Text(verbatim: c.looksText).font(.caption).foregroundStyle(.secondary).lineLimit(2).help(c.looksText) }
            if !views.isEmpty {
                FlowWrap(spacing: 5) {
                    ForEach(views, id: \.role) { v in view(c, v.role, v.asset, on: on.contains(v.role), alone: on.count == 1, unused: look.unused) }
                }
            }
            ForEach(c.loras, id: \.modelID) { l in
                let name = StudioLoRAs.short(StudioLoRAs.name(l.modelID)), s = StudioLoRAs.status(l.modelID)
                HStack(spacing: 6) {
                    Toggle(t("LoRA: \(name) (Stärke \(FlowFormat.num(l.strength, 2)))", "LoRA: \(name) (strength \(FlowFormat.num(l.strength, 2)))"),
                           isOn: Binding(get: { !off.contains(l.modelID) }, set: { use in
                               let list = use ? off.subtracting([l.modelID]) : off.union([l.modelID])
                               update(["params": .object(["loras_off": list.isEmpty ? .null : .array(list.sorted().map(JSONValue.string))])])
                           }))
                        .font(.caption)
                        .help(t("LoRA dieser Karte in dieser Szene nutzen. Ausgeschaltet kommt die Figur aus ihren Bildern.", "Use the LoRA of this card in this scene. Switched off, the character comes from its pictures."))
                    if s.missing { Text(s.text).font(.caption2).foregroundStyle(.orange) }
                }
            }
            if let from = look.line(c) {
                Text(verbatim: from.text).font(.caption).foregroundStyle(from.ok ? Color.secondary : .orange).fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(8)
        .frame(maxWidth: .infinity, alignment: .leading)
        .overlay(RoundedRectangle(cornerRadius: 9).strokeBorder(Color.green.opacity(0.55)))
    }

    private func view(_ c: StudioCharacter, _ role: String, _ asset: String, on: Bool, alone: Bool, unused: String?) -> some View {
        Button { toggle(c, view: role) } label: {
            VStack(spacing: 2) {
                CardPicture(assetID: asset, kind: c.kind, width: 56, height: 64)
                    .overlay(RoundedRectangle(cornerRadius: 6).strokeBorder(on ? Color.green : .clear, lineWidth: 2))
                Text(role == "closeup" ? t("Nah", "Close-up") : role == "three_quarter" ? t("Schräg", "Angled") : role == "main" ? t("Hauptbild", "Main") : CardNames.view(role))
                    .font(.caption2).lineLimit(1).foregroundStyle(on ? .primary : .secondary)
            }
            .frame(width: 60)
            .opacity(on && unused == nil ? 1 : 0.6)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .peeks(asset, "\(CardNames.name(c)) · \(CardNames.view(role))")
        .help(unused.map { t("\($0) nimmt keine Referenzbilder; die Auswahl gilt, sobald ein Modell mit Referenzbildern rechnet.", "\($0) takes no reference images; the choice counts as soon as a model with references computes.") }
              ?? (!on ? t("Diese Ansicht ins Startbild mitgeben", "Send this view into the start image")
                  : alone ? t("Geht als Referenzbild mit (eine Ansicht bleibt immer)", "Goes along as a reference image (one view always stays)")
                  : t("Geht als Referenzbild ins Startbild; Klick nimmt sie heraus", "Goes into the start image as a reference; click to drop it")))
        .accessibilityLabel("\(CardNames.name(c)): \(CardNames.view(role))")
        .accessibilityAddTraits(on ? .isSelected : [])
    }
}

/// Woher das Aussehen der gewählten Karten in dieser Szene kommt: beim Standbild sein Modell, beim Video das des Startbilds
@MainActor
private struct LookOf {
    let still: Bool
    let image: CardModel?
    let video: CardModel?
    let env: CardEnvironment
    let off: Set<String>
    let held: Set<String>
    /// Ein Modell, das alle Karten dieses Standbilds hält, wenn seins das nicht tut
    let better: CardModel?

    init(project: StudioProject, scene: StudioScene, picked: [StudioCharacter], off: Set<String>) {
        still = scene.kind == "image"
        env = CardModels.environment()
        self.off = off
        image = still ? CardModels.find(StudioRemote.seat(scene)?.model ?? (Models.find(scene.modelID) != nil ? scene.modelID : Models.active.id))
            : CardCast.startModel(project, scene, env)
        video = still ? nil : StudioRemote.seat(scene).map { CardModel(id: $0.model, name: $0.model, bases: StudioRemote.loraBases($0.model) ?? []) }
        let shown = picked.filter { !$0.loras.isEmpty || !$0.images.isEmpty }, kept = CardCast.held(shown, image, off: off, env), all = env
        held = Set(kept.map(\.id))
        better = still && image != nil && kept.count < shown.count ? all.models.first { CardCast.held(shown, $0, off: off, all).count == shown.count } : nil
    }

    /// Name des Modells, wenn es die markierten Ansichten nicht mitnimmt
    var unused: String? { image.flatMap { $0.references == 0 ? $0.name : nil } }

    func line(_ c: StudioCharacter) -> (text: String, ok: Bool)? {
        guard let image, c.isCard else { return nil }
        let name = image.full, what = still ? t("Bild", "Picture") : t("Startbild", "Start image")
        let lora = !CardCast.loras(c.loras, image, off: off, env).isEmpty
        let too = video.map { !CardCast.loras(c.loras, $0, off: off, env).isEmpty } ?? false ? t(" Im Video gilt die LoRA auch.", " The LoRA applies in the video too.") : ""
        if lora, !held.contains(c.id) {
            return (t("\(what): \(name) mit der LoRA, sie vermischt sich hier mit der anderen Figur aus einer LoRA.", "\(what): \(name) with the LoRA, here it mixes with the other character from a LoRA.") + too, false)
        }
        if lora { return (t("\(what): \(name) mit der LoRA.", "\(what): \(name) with the LoRA.") + too, true) }
        if !c.images.isEmpty, image.references > 0 { return (t("\(what): \(name) nach den Bildern der Karte.", "\(what): \(name) from the pictures of the card.") + too, true) }
        if c.loras.isEmpty, c.images.isEmpty { return (t("\(what): \(name) nach der Beschreibung.", "\(what): \(name) from the description."), true) }
        return (t("\(what): \(name) kennt sie nur aus der Beschreibung.", "\(what): \(name) knows it only from the description.") + too, !too.isEmpty)
    }
}
