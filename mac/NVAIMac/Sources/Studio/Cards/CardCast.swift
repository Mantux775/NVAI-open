import Foundation

/// Ein geladenes Bildmodell, wie die Karten es brauchen: wie viele Bilder es als Vorlage nimmt, wie es sie im Prompt nennt,
/// welche LoRAs passen und wo es rechnet
struct CardModel: Sendable, Equatable, Identifiable {
    var id: String
    var name: String
    /// Remote-GPU, nil = dieser Mac
    var server: String?
    var place = ""
    /// Ein Modell, das Bilder nur als Stil nimmt, zählt 0
    var references = 0
    /// Anrede der Vorlagen: "" = „the first image“, picture = „<Picture 1>“, image = „<image1>“
    var label = ""
    var bases: [String] = []
    /// Vorwahl der Vorlagen in MP
    var referenceMP: Double?

    /// Name mit dem Rechner, auf dem es liegt
    var full: String { server == nil ? name : "\(name) · Remote: \(place)" }
}

/// Was die Karten vom Rechner wissen müssen; der Prüfstand liefert feste Werte
struct CardEnvironment: Sendable {
    /// Geladene Bildmodelle in der Reihenfolge der Vorwahl
    var models: [CardModel] = []
    var asset: @Sendable (String) -> Bool = { _ in true }
    var lora: @Sendable (String) -> StudioLoRAInfo? = { _ in nil }

    func model(_ id: String?) -> CardModel? { id.flatMap { id in models.first { $0.id == id } } }
}

/// Karten als Vorlagen: Prompt und Referenzbilder je Ansicht, Referenzen und Sätze für Start- und Standbilder, wie die
/// cast-Funktionen in server/nvai/studio.py unter Windows. Geprüft mit golden_cast.
enum CardCast {
    typealias Fit = (lora: StudioCharacterLoRA, trigger: String)

    // MARK: Stil

    /// Der eigene Stil, sonst der des Projekts. Eine Figur aus einer LoRA bringt ihren mit; für sie gilt nur, was in der Karte steht.
    static func style(_ p: StudioProject, _ c: StudioCharacter) -> StudioStyle? {
        StudioStyles.resolve(c.styleID.isEmpty ? nil : c.styleID, c.styleText) ?? (c.loras.isEmpty ? p.filmStyle : nil)
    }

    static func drawn(_ p: StudioProject, _ c: StudioCharacter) -> Bool { CardPrompts.drawn(style(p, c)) }

    // MARK: LoRAs

    /// LoRAs, die geladen sind und zum Modell passen, je mit ihrem Trigger-Wort; off: in dieser Szene abgeschaltet
    static func loras(_ list: [StudioCharacterLoRA], _ m: CardModel?, off: Set<String> = [], _ env: CardEnvironment) -> [Fit] {
        guard let m else { return [] }
        return list.compactMap { ref in
            guard !off.contains(ref.modelID), let l = env.lora(ref.modelID), l.installed, m.bases.contains(l.family) else { return nil }
            return (ref, l.trigger.trimmingCharacters(in: .whitespacesAndNewlines))
        }
    }

    private static func unique(_ list: [String]) -> [String] {
        list.reduce(into: []) { out, x in if !x.isEmpty, !out.contains(x) { out.append(x) } }
    }

    /// Womit das Hauptbild einer Karte mit LoRA entsteht: das eigene Modell der Karte, wenn eine ihrer LoRAs dazu passt, sonst
    /// (es rechnet dann nur die Ansichten) das geladene, zu dem die meisten passen. nil: wie eine Karte ohne LoRA, ebenso bei
    /// einer Variante, deren Vorlage ein Bild hat.
    static func look(_ c: StudioCharacter, own id: String? = nil, _ env: CardEnvironment) -> (model: CardModel, loras: [StudioCharacterLoRA], triggers: [String])? {
        guard !c.loras.isEmpty, CardVariant.pictures(c).isEmpty else { return nil }
        var best: CardModel?, fit: [Fit] = []
        if let own = env.model(id) {
            fit = loras(c.loras, own, env)
            if !fit.isEmpty { best = own }
        }
        if best == nil {
            for m in env.models {
                let now = loras(c.loras, m, env)
                if now.count > fit.count { best = m; fit = now }
            }
        }
        return best.map { ($0, fit.map(\.lora), unique(fit.map(\.trigger))) }
    }

    /// Karten, deren Aussehen dieses Modell zusammen in einem Bild hält: über ihre Bilder beliebig viele, über LoRAs nur die mit
    /// derselben (die größte Gruppe). Figuren aus zwei verschiedenen LoRAs vermischen sich.
    static func held(_ cards: [StudioCharacter], _ m: CardModel?, off: Set<String> = [], pictures: Bool = true, _ env: CardEnvironment) -> [StudioCharacter] {
        let shown = cards.map { pictures && !$0.images.isEmpty && (m?.references ?? 0) > 0 }
        let ids = zip(cards, shown).map { c, pic in pic ? Set<String>() : Set(loras(c.loras, m, off: off, env).map(\.lora.modelID)) }
        var group = Set<String>(), most = -1
        for g in ids {
            let n = ids.filter { !$0.isEmpty && $0.isSubset(of: g) }.count
            if n > most { group = g; most = n }
        }
        return zip(cards, zip(shown, ids)).filter { $0.1.0 || (!$0.1.1.isEmpty && $0.1.1.isSubset(of: group)) }.map(\.0)
    }

    // MARK: Eine Ansicht

    struct Refs: Sendable {
        var ids: [String] = []
        var style: StudioStyle?
        /// Stellen der Fotos der Figur
        var mine: [Int] = []
        /// Stellen und Aussehen mitgegebener Requisiten
        var things: [(at: Int, text: String)] = []
        /// So viele Vorlagen passten nicht mehr hinein
        var left = 0
    }

    /// Referenzbilder einer Ansicht: erst das gewählte Hauptbild (beim Hauptbild einer Variante die Bilder ihrer Vorlagen), dann
    /// die Vorlagen der Karte. Was die Beschreibung schon selbst nennt („the jacket from the second image“), bleibt ihr
    /// überlassen. Ist die Figur gezeichnet, geht das Foto nur beim Hauptbild mit: In den Ansichten zöge es sie zum Foto zurück.
    static func refs(_ p: StudioProject, _ c: StudioCharacter, _ role: String, limit: Int = .max, _ env: CardEnvironment) -> Refs {
        var out = Refs(style: style(p, c))
        let drawn = CardPrompts.drawn(out.style), main = role == "main" ? nil : c.chosen("main")
        if let main { out.ids = [main.assetID] } else if role == "main" { out.ids = CardVariant.pictures(c) }
        var others: [String: StudioCharacter] = [:]
        for x in p.characters where x.id != c.id { for i in x.images { others[i.assetID] = x } }
        for id in c.refs {
            if !env.asset(id) || out.ids.contains(id) || (main != nil && drawn && others[id] == nil) { continue }
            guard out.ids.count < limit else { out.left += 1; continue }
            out.ids.append(id)
            let at = out.ids.count - 1
            if at < CardPrompts.ordinalWords.count, Rx.cached("\\b\(CardPrompts.ordinalWords[at])\\s+(?:image|picture|photo)").found(c.looksText) { continue }
            guard let card = others[id] else { out.mine.append(at); continue }
            if card.kind == "prop" {
                let looks = CardFacts.looks(card)
                out.things.append((at, looks.isEmpty ? card.name : looks))
            }
        }
        return out
    }

    /// Prompt, mit dem die Ansicht gerechnet würde: der eigene der Karte, sonst die Vorlage
    static func prompt(_ p: StudioProject, _ c: StudioCharacter, _ role: String, limit: Int = .max, _ env: CardEnvironment) throws -> String {
        if let own = c.prompts[role], !own.isEmpty { return own }
        if role == "main", let look = look(c, own: c.cardSettings["model_id"]?.stringValue, env) {
            return try CardPrompts.build(c, role, withMain: false, triggers: look.triggers, style: style(p, c))
        }
        let r = refs(p, c, role, limit: limit, env)
        if role == "main", !CardVariant.pictures(c).isEmpty { return try CardVariant.prompt(c, style: r.style, mine: r.mine, things: r.things) }
        return try CardPrompts.build(c, role, withMain: role != "main", style: r.style, mine: r.mine, things: r.things)
    }

    // MARK: Karten in einem Bild

    /// Vorgabe, wenn keine Ansichten genannt sind: Personen mit Nahaufnahme (Gesicht) und Hauptbild (Körper, Kleidung)
    static func startRoles(_ kind: String) -> [String] { kind == "person" ? ["closeup", "main"] : ["main"] }

    struct Pick: Sendable { var id: String; var roles: [String]? }

    struct StartRefs: Sendable {
        struct Item: Sendable, Equatable { var card: String; var name: String; var kind: String; var role: String; var asset: String; var index: Int }
        struct Gap: Sendable, Equatable { var card: String; var name: String; var role: String }
        struct Face: Sendable, Equatable { var card: String; var name: String; var asset: String }
        struct Loose: Sendable, Equatable { var card: String; var name: String; var kind: String; var loras: Bool; var images: Bool }

        var ids: [String] = []
        var prompt = ""
        var loras: [StudioCharacterLoRA] = []
        var triggers: [String] = []
        var faces: [Face] = []
        var style = ""
        var items: [Item] = []
        /// Ansichten, die es (noch) nicht gibt, und die, für die kein Platz mehr war
        var missing: [Gap] = [], dropped: [Gap] = []
        /// Karten, deren Aussehen dieses Modell weder über Bilder noch über eine LoRA hält, und solche aus verschiedenen LoRAs,
        /// die sich vermischen
        var unheld: [Loose] = [], mixed: [Loose] = []

        var json: JSONValue {
            func gap(_ x: Gap) -> JSONValue { .object(["character_id": .string(x.card), "name": .string(x.name), "role": .string(x.role)]) }
            return .object([
                "reference_asset_ids": .array(ids.map(JSONValue.string)), "prompt": .string(prompt),
                "loras": .array(loras.map { .object(["model_id": .string($0.modelID), "strength": .double($0.strength)]) }),
                "triggers": .array(triggers.map(JSONValue.string)), "style": .string(style),
                "faces": .array(faces.map { .object(["character_id": .string($0.card), "name": .string($0.name), "asset_id": .string($0.asset)]) }),
                "items": .array(items.map {
                    .object(["character_id": .string($0.card), "name": .string($0.name), "kind": .string($0.kind), "role": .string($0.role),
                             "asset_id": .string($0.asset), "index": .int($0.index)])
                }),
                "missing": .array(missing.map(gap)), "dropped": .array(dropped.map(gap)),
                "unheld": .array(unheld.map {
                    .object(["character_id": .string($0.card), "name": .string($0.name), "kind": .string($0.kind), "loras": .bool($0.loras), "images": .bool($0.images)])
                }),
                "mixed": .array(mixed.map { .object(["character_id": .string($0.card), "name": .string($0.name), "images": .bool($0.images)]) }),
            ])
        }
    }

    /// Karten für ein Start- oder Standbild: die Referenzbilder in Reihenfolge, je Karte ein Satz („The man from the first and second
    /// images: …“), ihre LoRAs samt Triggern und je Person die Gesichtsvorlage. Nennt der Text der Szene eine Karte beim Namen,
    /// beginnt ihr Satz damit: Sonst wüsste das Modell bei zwei Figuren nicht, wer von ihnen Lena ist. offset: so viele Bilder
    /// stehen schon davor.
    static func startRefs(_ p: StudioProject, _ picks: [Pick], _ m: CardModel?, limit: Int? = nil, offset: Int = 0, off: Set<String> = [], text: String = "",
                          _ env: CardEnvironment) throws -> StartRefs {
        var out = StartRefs(), sentences: [String] = [], front: [String] = [], byLoRA: [StudioCharacter] = []
        for pick in picks {
            guard let c = p.characters.first(where: { $0.id == pick.id }) else {
                throw StudioError(t("Karte nicht gefunden.", "Card not found."), notFound: true)
            }
            let kind = c.kind, looks = CardFacts.looks(c), images = c.images
            var roles = pick.roles.flatMap { $0.isEmpty ? nil : $0 } ?? startRoles(kind)
            if images.isEmpty, !c.loras.isEmpty || !looks.isEmpty { roles = [] }  // Figur aus LoRA oder nur beschrieben: kein Bild, das fehlen könnte
            var at: [Int] = [], seen = Set<String>()
            for role in unique(roles) {
                let newest = images.filter { $0.role == role }.max { ($0.raw["at"]?.doubleValue ?? 0) < ($1.raw["at"]?.doubleValue ?? 0) }
                guard let img = c.chosen(role) ?? newest, env.asset(img.assetID) else {
                    out.missing.append(.init(card: c.id, name: c.name, role: role))
                    continue
                }
                if let i = out.ids.firstIndex(of: img.assetID) {
                    at.append(i)
                    seen.insert(role)
                    continue
                }
                if let limit, out.ids.count >= limit {
                    out.dropped.append(.init(card: c.id, name: c.name, role: role))
                    continue
                }
                seen.insert(role)
                out.ids.append(img.assetID)
                at.append(out.ids.count - 1)
                out.items.append(.init(card: c.id, name: c.name, kind: kind, role: role, asset: img.assetID, index: out.ids.count - 1 + offset))
            }
            var desc = CardText.trimEnd(looks, ".")
            let own = loras(c.loras, m, off: off, env)
            let fit = own.filter { x in !out.loras.contains { $0.modelID == x.lora.modelID } }
            out.loras += fit.map(\.lora)
            let fresh = unique(fit.map(\.trigger)).filter { !out.triggers.contains($0) }
            out.triggers += fresh
            if m != nil, at.isEmpty, own.isEmpty {
                out.unheld.append(.init(card: c.id, name: c.name, kind: kind, loras: !c.loras.isEmpty, images: !images.isEmpty))
            } else if !own.isEmpty, at.isEmpty || (m?.references ?? 0) == 0 {
                byLoRA.append(c)
            }
            if !at.isEmpty {
                front += fresh
                let nums = Set(at.map { $0 + offset }).sorted()
                let named: (Int) -> String = { m?.label == "picture" ? "<Picture \($0 + 1)>" : "<image\($0 + 1)>" }
                let from = ["picture", "image"].contains(m?.label ?? "") ? nums.map(named).joined(separator: " and ") : CardPrompts.ordinals(nums)
                var head = "\(CardPrompts.subject(c, drawn: drawn(p, c))) from \(from)"
                head = CardPrompts.called(c.name, text) ? "\(CardPrompts.spoken(c.name)) is \(head)" : CardText.capital(head)
                if ["person", "group"].contains(kind), seen == ["back"] {
                    // nur die Rückenansicht: ohne Augen, Brille und Bart, sonst schaut die Figur mit dem Hinterkopf in die Kamera
                    head += ", seen from directly behind so that only the back of the head is visible"
                    desc = CardText.trimEnd(CardPrompts.fromBehind(desc), ".")
                }
                if ["A", "An", "The"].contains(String(desc.prefix { $0 != " " })) { desc = CardText.small(desc) }  // nur den Artikel klein, Namen bleiben
                sentences.append(desc.isEmpty ? "\(head)." : "\(head): \(desc).")
            } else if !fresh.isEmpty || !desc.isEmpty {  // ohne Bild: die Beschreibung, mit dem Trigger ihrer LoRA in einem Satz
                sentences.append(CardPrompts.called(c.name, text) ? CardPrompts.byName(c.name, fresh, desc) : CardPrompts.leadIn(fresh, desc))
            }
            if kind == "person", let face = c.chosen("closeup") ?? c.chosen("main") {
                out.faces.append(.init(card: c.id, name: c.name, asset: face.assetID))
            }
        }
        out.prompt = sentences.joined(separator: " ")
        if !front.isEmpty { out.prompt = "\(front.joined(separator: ", ")). \(out.prompt)".trimmingCharacters(in: .whitespacesAndNewlines) }
        if held(byLoRA, m, off: off, pictures: false, env).count < byLoRA.count {
            out.mixed = byLoRA.map { .init(card: $0.id, name: $0.name, kind: $0.kind, loras: true, images: !$0.images.isEmpty) }
        }
        out.style = p.filmStyle?.lead("image") ?? ""
        return out
    }

    private static func strings(_ v: JSONValue?) -> [String] { (v?.arrayValue ?? []).compactMap(\.stringValue) }

    static func picked(_ p: StudioProject, _ s: StudioScene) -> [StudioCharacter] {
        strings(s.params["characters"]).compactMap { id in p.characters.first { $0.id == id } }
    }

    /// Die Karten einer Bild- oder Videoszene als Referenzbilder und Sätze: je Karte die Ansichten aus params.cast_views, sonst die
    /// Vorgabe (nur vorhandene). Nimmt das Modell keine Bilder oder hat die Karte keine, nur die Beschreibung.
    static func scene(_ p: StudioProject, _ s: StudioScene, _ m: CardModel?, text: String = "", offset: Int = 0, _ env: CardEnvironment) throws -> (refs: [String], text: String) {
        let views = s.params["cast_views"]?.objectValue ?? [:]
        let picks = picked(p, s).compactMap { c -> Pick? in
            let have = Set(c.images.map(\.role))
            guard !have.isEmpty else { return c.loras.isEmpty && CardFacts.looks(c).isEmpty ? nil : Pick(id: c.id, roles: []) }
            let wanted = strings(views[c.id])
            let roles = (wanted.isEmpty ? startRoles(c.kind) : wanted).filter(have.contains)
            return Pick(id: c.id, roles: !roles.isEmpty ? roles : have.contains("main") ? ["main"] : Array(have.sorted().prefix(1)))
        }
        guard !picks.isEmpty else { return ([], "") }
        let r = try startRefs(p, picks, m, limit: max(0, (m?.references ?? 0) - offset), offset: offset, off: Set(strings(s.params["loras_off"])),
                              text: text.isEmpty ? s.prompt : text, env)
        return (r.ids, r.prompt)
    }

    /// Prompt einer Szene mit dem Stil des Films vorn, dahinter die Sätze ihrer Karten
    static func styled(_ p: StudioProject, _ s: StudioScene, _ prompt: String, _ kind: String, cast: String = "") -> String {
        let own = s.params["style"]?.stringValue ?? "", style = own == "none" ? nil : StudioStyles.find(own) ?? p.filmStyle
        if cast.isEmpty { return StudioStyles.apply(prompt, style, kind) }
        guard let style else { return "\(cast) \(prompt)".trimmingCharacters(in: .whitespacesAndNewlines) }
        return "\(style.lead(kind)) \(cast) \(StudioStyles.strip(prompt))".trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// Bildmodell für ein Startbild: das erste, außer ein anderes hält mehr der Karten dieser Szene (über ihre Bilder oder eine
    /// LoRA); ohne Karten entscheidet das Aussehen des Projekts
    static func startModel(_ p: StudioProject, _ s: StudioScene, _ env: CardEnvironment) -> CardModel? {
        let off = Set(strings(s.params["loras_off"]))
        let cards = picked(p, s).filter { !$0.images.isEmpty || $0.loras.contains { !off.contains($0.modelID) } }
        var best: CardModel?, fit = (-1, -1)
        for m in env.models {
            let now = cards.isEmpty ? (0, loras(p.settings.loras ?? [], m, off: off, env).count)
                : (held(cards, m, off: off, env).count, cards.reduce(0) { $0 + loras($1.loras, m, off: off, env).count })
            if now > fit { best = m; fit = now }
        }
        return best
    }

    /// Karten mit LoRA, deren Aussehen das Bild dieser Szene nicht hält oder vermischt, samt dem, was hilft
    static func lookHint(_ p: StudioProject, _ s: StudioScene, _ m: CardModel?, _ env: CardEnvironment) -> String? {
        let off = Set(strings(s.params["loras_off"])), still = s.kind == "image"
        let cards = picked(p, s).filter { !$0.loras.isEmpty || !$0.images.isEmpty }
        guard let m, cards.contains(where: { !$0.loras.isEmpty }) else { return nil }
        let kept = Set(held(cards, m, off: off, env).map(\.id)), lost = cards.filter { !kept.contains($0.id) }
        guard !lost.isEmpty else { return nil }
        func plain(_ x: CardModel) -> String { Rx.cached(#"\s*\([^()]*\)\s*$"#).sub(x.name, with: "") }
        let names = lost.map(\.name).joined(separator: ", "), model = plain(m)
        let better = env.models.first { held(cards, $0, off: off, env).count == cards.count }
        let sheets = t("Hat jede Karte ein Hauptbild (Generieren → Charakterblätter), hält ein Modell mit Referenzbildern sie auseinander.",
                       "Once every card has a main image (Generate → Character sheets), a model that takes reference images keeps them apart.")
        if lost.contains(where: { !loras($0.loras, m, off: off, env).isEmpty }) {
            let mixed = cards.filter { !loras($0.loras, m, off: off, env).isEmpty }.map(\.name).joined(separator: ", ")
            if still, let better {
                return t("\(mixed) kommen aus verschiedenen LoRAs, \(model) vermischt sie in einem Bild. \(plain(better)) hält sie nach den Bildern der Karten auseinander: besser dieses Modell wählen.",
                         "\(mixed) come from different LoRAs, and \(model) mixes them in one picture. \(plain(better)) keeps them apart using the pictures on the cards: better choose that model.")
            }
            return t("\(mixed) kommen aus verschiedenen LoRAs und vermischen sich in einem Bild. \(sheets) Sonst nur eine davon je Bild zeigen.",
                     "\(mixed) come from different LoRAs and mix in one picture. \(sheets) Otherwise show only one of them per picture.")
        }
        if still, let better {
            return t("\(model) kennt \(names) nur aus der Beschreibung, \(plain(better)) hält das Aussehen: besser dieses Modell wählen.",
                     "\(model) knows \(names) only from the description, \(plain(better)) keeps the look: better choose that model.")
        }
        return t("\(model) kennt \(names) nur aus der Beschreibung. \(sheets)", "\(model) knows \(names) only from the description. \(sheets)")
    }
}
