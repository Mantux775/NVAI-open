import Foundation

/// Charakterblätter: Arten, Ansichten und Prompts, wie server/nvai/cast.py unter Windows. Erst ein Hauptbild (mehrere
/// Kandidaten, eins wählen), dann jede Ansicht einzeln mit dem gewählten Hauptbild als Vorlage; nie alle Ansichten in einem
/// Bild (dort waren die Köpfe klein und die Augen kaputt). Texte und Muster stehen genauso in cast.py: Änderungen immer in
/// beiden, geprüft mit golden_cards.
enum CardPrompts {
    struct Role: Sendable, Identifiable {
        var id: String
        var width: Int
        var height: Int
        var frame: String
    }

    static let kinds = CardFacts.kinds

    /// Rahmen je Art: so beginnt jeder Prompt, wenn die Karte keinen eigenen Stil hat
    private static let style = [
        "person": "A photographic character reference for a film production, soft even daylight in a neutral studio, "
            + "plain light grey seamless background.",
        "vehicle": "A photographic vehicle reference for a film production, soft even daylight, plain light grey seamless background.",
        "prop": "A photographic prop reference for a film production, soft even daylight, plain light grey seamless background.",
        "group": "A photographic reference of a group of extras for a film production, soft even daylight, plain light "
            + "grey seamless background.",
    ]

    /// Ansichten je Art mit Format und Bildausschnitt; {it} wird zu „the person from the first image“
    static let roles: [String: [Role]] = [
        "person": [
            Role(id: "main", width: 896, height: 1152, frame: "A medium shot from the thighs up of {it}, standing and facing the camera with a calm "
                + "expression, the whole outfit clearly visible, the face large and sharp."),
            Role(id: "closeup", width: 1024, height: 1024, frame: "A head-and-shoulders close-up portrait of {it}, looking straight into the camera "
                + "with a calm expression, the face filling about a third of the image height."),
            Role(id: "front", width: 832, height: 1216, frame: "A full-body view of {it} from head to toe, standing and facing the camera, arms relaxed "
                + "at the sides, the whole figure inside the frame."),
            Role(id: "three_quarter", width: 832, height: 1216, frame: "A full-body view of {it} from head to toe, standing halfway between a front view "
                + "and a side profile. Chest, hips and both feet point diagonally to the lower left "
                + "corner of the image, the left shoulder is in front, the right shoulder is partly "
                + "hidden behind the chest, the face looks past the camera to the left. The whole "
                + "figure is inside the frame."),
            Role(id: "profile", width: 832, height: 1216, frame: "A full-body view of {it} from head to toe in exact side profile, facing the left edge "
                + "of the image, the whole figure inside the frame."),
            Role(id: "back", width: 832, height: 1216, frame: "A full-body view of {it} from head to toe, seen from directly behind, the whole figure "
                + "inside the frame."),
        ],
        "vehicle": [
            Role(id: "main", width: 1216, height: 832, frame: "A three-quarter front view of {it}, the whole vehicle inside the frame, all wheels on "
                + "the ground."),
            Role(id: "side", width: 1344, height: 768, frame: "An exact side view of {it} facing the left edge of the image, the whole vehicle inside "
                + "the frame from bumper to bumper."),
            Role(id: "front", width: 1024, height: 1024, frame: "A straight front view of {it}, the whole vehicle inside the frame."),
            Role(id: "rear", width: 1024, height: 1024, frame: "A straight rear view of {it}, the whole vehicle inside the frame."),
            Role(id: "interior", width: 1216, height: 832, frame: "An interior photograph taken inside the cabin of {it}, the camera on the "
                + "passenger seat looking across to the driver's side: dashboard, steering wheel, "
                + "driver's seat, door panel and windscreen frame, no exterior view of the body."),
        ],
        "prop": [
            Role(id: "main", width: 1024, height: 1024, frame: "A product photograph of {it}, the whole object inside the frame."),
            Role(id: "side", width: 1024, height: 1024, frame: "{It} seen exactly from the side, the whole object inside the frame."),
            Role(id: "detail", width: 1024, height: 1024, frame: "A close-up detail of {it} showing its surface, material and construction."),
        ],
        "group": [
            Role(id: "main", width: 1344, height: 768, frame: "A wide shot of {it}, all of them standing side by side in one row and facing the "
                + "camera, every face clearly visible, the whole bodies inside the frame."),
            Role(id: "closeup", width: 1344, height: 768, frame: "A medium shot of {it} from the waist up, side by side, every face large and clearly "
                + "visible."),
        ],
    ]

    static func role(_ kind: String, _ id: String) -> Role? { roles[kind]?.first { $0.id == id } }

    private static let subjects = ["person": "the person", "vehicle": "the vehicle", "prop": "the object", "group": "the group of people"]
    /// Was in jeder Ansicht gleich bleibt, als Blickwechsel formuliert: „every part in the same place“ hielt das Modell am Hauptbild fest
    private static let keep = [
        "person": "Same face, hair, body, clothing and props as in the first image, now seen from the angle described above.",
        "vehicle": "The same vehicle as in the first image, with the same body, colour, wear, wheels and parts, now seen from the angle described above.",
        "prop": "The same object as in the first image, with the same shape, material, colour and wear, now seen from the angle described above.",
        "group": "The same people with the same faces, hair and clothing as in the first image.",
        "animal": "Same face, fur, markings, body, size and accessories as in the first image, now seen from the angle described above.",
    ]
    private static let keepRole = [
        "vehicle/interior": "Inside exactly this vehicle from the first image: the same colours, materials and wear as its body, the camera inside the cabin.",
        "person/closeup": "Same face, hair and clothing as in the first image, the camera close to the face.",
        "animal/closeup": "Same face, fur and markings as in the first image, the camera close to the face.",
    ]
    private static let animal = [
        "main": "A view of {it} facing the camera, the whole body visible, the face large and sharp.",
        "closeup": "A close-up portrait of the head of {it}, looking straight into the camera, the face filling about a third of the image height.",
        "front": "A full view of the whole body of {it}, seen straight from the front, facing the camera.",
        "three_quarter": "A full view of the whole body of {it}, halfway between a front view and a side profile: chest and front "
            + "legs point diagonally to the lower left corner of the image, the face looks past the camera to the left.",
        "profile": "A full view of the whole body of {it} in exact side profile, facing the left edge of the image.",
        "back": "A full view of the whole body of {it}, seen from directly behind.",
    ]
    private static let tail = "No text, no labels, no frames."
    private static let loraStage = "Soft even light, plain light grey seamless background."
    private static let loraStyle = "A character reference in exactly the same style as the first image, soft even light, plain light grey seamless background."
    private static let loraMain = [
        "person": "A medium shot from the thighs up, standing and facing the camera, the whole outfit clearly visible, the face large and sharp.",
        "vehicle": "A three-quarter front view, the whole vehicle inside the frame, all wheels on the ground.",
        "prop": "The whole object inside the frame.",
        "group": "A wide shot, all of them standing side by side in one row and facing the camera, the whole bodies inside the frame.",
    ]
    /// Wesen (Schneemann, Roboter, Troll) haben oft weder Kleidung noch Oberschenkel: ganz im Bild
    private static let creatureMain = "A full view, standing and facing the camera, the whole body visible, the face large and sharp."
    /// Tiere ohne Vorlage (seit 1.12.4): das Tier steht im ersten Satz. Kam die Beschreibung erst nach „a character of …“, wurde ein
    /// Rotkehlchen zum Kind mit Flügeln; „a real animal“ dazu setzte einen Schmetterling auf einen Wolf (gemessen 27.12.2026)
    private static let animalMain = "A full-length view of the whole animal, facing the camera, with space above and below it, its head sharp."
    private static let keepPhoto = [
        "person": "Exactly this person: the same face, hair, age, skin tone and body, wearing the same clothes.",
        "vehicle": "Exactly this vehicle: the same model, shape, color, wheels, wear and parts.",
        "prop": "Exactly this object: the same shape, material, color and wear.",
        "group": "Exactly these people with the same faces, hair and clothing.",
        "animal": "Exactly this animal: the same breed, face, fur color and markings, ears, tail and body.",
    ]
    private static let figure = ["person": "a character", "vehicle": "a vehicle", "prop": "an object", "group": "characters"]
    static let ordinalWords = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"]
    private static let fullBody = ["front", "three_quarter", "profile", "back"]
    /// Woran man eine umgestaltete Person, ein Tier oder ein Stück wiedererkennt (styles.LIKENESS)
    private static let likeness = [
        "person": "The character stays clearly recognizable as this person: the same face shape, hairstyle, hair color, eye "
            + "color, eyebrows, nose, mouth and smile, the same age, gender and skin tone, everything the person wears on "
            + "the head and face, and the same clothes.",
        "animal": "The character stays clearly recognizable as this animal: the same breed, face, fur color and markings, ears, eye "
            + "color, tail, build and age, and everything it wears.",
        "vehicle": "It stays clearly recognizable as this vehicle: the same model, proportions, color, wheels, lights, wear and parts.",
        "prop": "It stays clearly recognizable as this object: the same shape, color, parts and wear.",
        "group": "All of them stay clearly recognizable: for each person the same face shape, hairstyle, hair color, age, skin tone and clothes.",
    ]
    /// Ansichten, deren Gesicht nach dem Malen nachgerechnet wird, wenn es kleiner ist als faceFixBelow
    static let faceFixRoles = ["person/front", "person/three_quarter"]
    static let faceFixBelow = 170

    /// Wie eine Karte im Prompt heißt, wenn ihr Bild mitgeht: „the man“, „the person“, mit LoRA oder gezeichnetem Stil „the character“
    static func subject(_ c: StudioCharacter, drawn: Bool = false) -> String {
        let word = CardFacts.noun(c)
        if !word.isEmpty, c.loras.isEmpty { return "the \(word)" }
        return c.kind == "person" && (!c.loras.isEmpty || drawn) ? "the character" : subjects[c.kind] ?? "the person"
    }

    /// „the first image“, „the first and second images“ (Zählung ab 0)
    static func ordinals(_ idx: [Int]) -> String {
        let words = idx.map { $0 < ordinalWords.count ? ordinalWords[$0] : "\($0 + 1)th" }
        if words.count == 1 { return "the \(words[0]) image" }
        return "the " + words.dropLast().joined(separator: ", ") + " and \(words.last ?? "") images"
    }

    /// Wird die Figur umgestaltet (gezeichnet, animiert …) statt fotografiert?
    static func drawn(_ style: StudioStyle?) -> Bool { style.map { !$0.photo } ?? false }

    /// Trigger und Beschreibung in einem Satz: „somi_dk1, a cartoon rabbit. White fur …“
    static func leadIn(_ triggers: [String], _ given: String) -> String {
        var desc = CardText.trimEnd(given.trimmingCharacters(in: .whitespacesAndNewlines), ".")
        let lead = triggers.joined(separator: ", ")
        if lead.isEmpty { return desc.isEmpty ? "" : CardText.capital(desc) + "." }
        if ["A", "An", "The"].contains(String(desc.prefix { $0 != " " })) { desc = CardText.small(desc) }  // nur den Artikel klein, Namen bleiben
        return desc.isEmpty ? "\(lead)." : "\(lead), \(desc)."
    }

    /// Wie die Figur im Szenentext heißt: „Lena (Winter)“ und „Lena (2)“ sind dort einfach Lena
    static func spoken(_ name: String) -> String {
        let s = Rx.cached(#"\s*\([^()]*\)\s*$"#).sub(name, with: "").trimmingCharacters(in: .whitespacesAndNewlines)
        return s.isEmpty ? name.trimmingCharacters(in: .whitespacesAndNewlines) : s
    }

    /// Nennt der Text die Figur beim Namen? Nur ganze Wörter, „Max“ steckt auch in „maximum“
    static func called(_ name: String, _ text: String) -> Bool {
        let n = spoken(name)
        guard n.count > 1 else { return false }
        return Set([n, CardText.capital(n)]).contains { Rx.cached("(?<!\\w)\(Rx.escape($0))(?!\\w)", ignoreCase: false).found(text) }
    }

    /// Wie leadIn, nur beginnt der Satz mit dem Namen der Figur: „Max is a tall man …“, „Max: White fur, long ears.“
    static func byName(_ given: String, _ triggers: [String], _ desc: String) -> String {
        let name = spoken(given), sentence = leadIn(triggers, desc)
        if sentence.isEmpty || sentence.hasPrefix(name) { return sentence }
        if !triggers.isEmpty { return "\(name) is \(sentence)" }
        let article = ["A", "An", "The"].contains(String(sentence.prefix { $0 != " " }))
        return article ? "\(name) is \(CardText.small(sentence))" : "\(name): \(sentence)"
    }

    private static func sentence(_ text: String) -> String {
        let s = CardText.trimEnd(text.trimmingCharacters(in: .whitespacesAndNewlines), ".")
        return s.isEmpty ? "" : CardText.capital(s) + "."
    }

    // Was man von hinten nicht sieht: Mit „brown eyes, and large round eyeglasses“ malte FLUX einer Figur, die mit dem Rücken zur
    // Kamera saß, ein Gesicht samt Brille auf den Hinterkopf
    private static let frontAdjective = Rx(#",?\s*\b(?:(?:lightly|slightly|softly|heavily|gently|warmly|faintly)\s+)?"#
        + #"(?:smiling|grinning|laughing|bearded|freckled|bespectacled|clean-shaven|unshaven|\w+-eyed|\w+-faced|\w+-cheeked)(?:,\s*|\s+)"#)
    private static let frontPart = Rx(#"\b(?:eyes?(?!-catching)|eyebrows?|brows?|(?:eye)?lashes|(?:eye|sun)?glasses|spectacles|freckles?|nose|lips?|mouth|"#
        + #"teeth|smiles?|grins?|beard|goatee|mou?stache|stubble|(?:chin|jaw|cheeks?)(?!-length)|jawline|cheekbones?|forehead|"#
        + #"faces?|facial|gaze|expression|dimples?|wrinkles?|make-?up|lipstick|lenses|"#
        + #"Augen?|Augenbrauen|Wimpern|Brille|Sommersprossen?|Nase|Lippen|Mund|Zähne|Lächeln|lächelt|Bart|Schnurrbart|"#
        + #"Stoppeln|Kinn|Wangen?|Stirn|Gesicht|Gesichtszüge|Blick|Falten|Grübchen)\b"#)

    /// Beschreibung einer Figur ohne das, was nur von vorn zu sehen ist; "" wenn nichts übrig bleibt (das Referenzbild zeigt sie ja)
    static func fromBehind(_ text: String) -> String {
        var out: [String] = []
        let joints = Rx.cached(#"((?:[,;]\s*|\s+)(?:and|with|und|mit)\s+|[,;]\s*)"#), with = Rx.cached(#"\b(?:with|mit)\b"#)
        let plain = frontAdjective.sub(" " + text.trimmingCharacters(in: .whitespacesAndNewlines), with: " ")
        for s in CardText.sentences(plain.trimmingCharacters(in: .whitespacesAndNewlines)) {
            let parts = joints.split(CardText.trimEnd(s, ".!? "))
            var kept = "", dropped = false, joint = ""
            for i in stride(from: 0, to: parts.count, by: 2) {
                let sep = i > 0 ? parts[i - 1] : "", part = parts[i]
                let belongs = with.found(sep)
                if frontPart.found(part) || (dropped && belongs) {  // „eyeglasses with clear lenses“: beides weg
                    if belongs, !dropped { joint = sep }  // „a man with a beard and a cap“ → „a man with a cap“
                    dropped = true
                    continue
                }
                kept += (kept.isEmpty ? "" : joint.isEmpty ? sep : joint) + part
                dropped = false
                joint = ""
            }
            kept = CardText.squeeze(kept)
            if Rx.cached(#"\w"#).found(kept) { out.append(CardText.capital(kept) + ".") }
        }
        return out.joined(separator: " ")
    }

    private static func line(_ parts: [String]) -> String { parts.filter { !$0.isEmpty }.joined(separator: " ") }

    private static let article = Rx(#"(?:A|An|The|One|Two|Three|Ein|Eine|Der|Die|Das)\b"#, ignoreCase: false)
    private static let withVerb = Rx(#"(?:\S+\s+){1,5}?(?:is|are|was|has|wears|looks|stands|ist|sind|hat|trägt|sieht|steht)\b"#)
    private static let firstSentence = Rx(#"([\s\S]+?)[.!?](?:\s+(?=[A-ZÄÖÜ])|\s*$)"#, ignoreCase: false)

    /// Beschreibung eines Tiers: was in den ersten Satz des Prompts passt („a small round robin with …“) und der Rest
    /// (cast.animal_first). Ein ganzer Satz („Rex is a brown dog.“) passt nicht hinein: dann "" und die Beschreibung, wie sie ist.
    /// typed: wie sie eingetippt wurde, für den Anfangsbuchstaben („rust-red fur“ bleibt klein).
    static func animalFirst(_ desc: String, typed: String) -> (first: String, rest: String) {
        let m = firstSentence.match(desc)
        var first = CardText.trim(m?[1] ?? desc)
        let rest = m.map { CardText.trim(String(desc[$0.range.upperBound...])) } ?? ""
        if withVerb.match(first) != nil { return ("", desc) }
        let start = CardText.trim(typed).prefix(1)
        if article.match(first) != nil || (start.first?.isLowercase == true && start.uppercased() == String(first.prefix(1))) { first = CardText.small(first) }
        return (first, rest)
    }

    /// Vollständiger englischer Prompt einer Ansicht: Stil, Bildausschnitt, Beschreibung, was gleich bleibt (cast.build_prompt).
    /// withMain: das gewählte Hauptbild geht als erstes Bild mit. triggers: das Hauptbild rechnet mit der LoRA der Karte.
    /// mine: Stellen der Fotos der Figur, things: Stellen und Beschreibung mitgegebener Requisiten. it, keep: wen das Bild zeigt
    /// und was gleich bleibt (CardVariant).
    static func build(_ c: StudioCharacter, _ roleID: String, withMain: Bool, triggers: [String]? = nil, style given: StudioStyle? = nil,
                      mine: [Int] = [], things: [(at: Int, text: String)] = [], it named: String = "", keep same: String = "") throws -> String {
        let kind = c.kind
        guard let info = role(kind, roleID) else {
            throw StudioError(t("Ansicht \(roleID) gibt es bei dieser Art nicht.", "No view \(roleID) for this kind."))
        }
        let style = given ?? StudioStyles.custom(c.styleText)
        let own = style.map { $0.film.isEmpty } ?? false  // eigene Worte statt eines Stils der Liste
        var medium = style?.medium ?? ""
        let more = style?.more ?? "", looks = CardFacts.looks(c)
        var desc = sentence(looks)
        let isAnimal = kind == "person" && CardFacts.being(c) == "animal"
        let keeps = isAnimal ? "animal" : kind
        let view = isAnimal ? animal[roleID] ?? info.frame : info.frame
        if roleID == "back", kind == "person" || kind == "group" { desc = fromBehind(desc) }
        if let triggers, !withMain {
            return line([leadIn(triggers, looks), medium, more, loraMain[kind]!, style?.stage ?? loraStage, tail])
        }
        let drawn = Self.drawn(style)
        let belongs = things.filter { !$0.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }.map {
            "\(sentence(ordinals([$0.at])).dropLast()) shows something that belongs to \(subject(c, drawn: drawn)): "
                + "\(CardText.trimEnd($0.text.trimmingCharacters(in: .whitespacesAndNewlines), "."))."
        }.joined(separator: " ")
        func place(_ text: String, _ it: String) -> String {
            text.replacingOccurrences(of: "{It}", with: CardText.capital(it)).replacingOccurrences(of: "{it}", with: it)
        }
        let kept = keepRole["\(keeps)/\(roleID)"] ?? keep[keeps]!
        if !drawn {
            let who = subject(c), shown = withMain ? [0] : mine
            let it = !named.isEmpty ? named : shown.isEmpty ? who : "\(who) from \(ordinals(shown))"
            var frame = place(view, it)
            if isAnimal, roleID == "main", shown.isEmpty, !desc.isEmpty {
                let (first, rest) = animalFirst(desc, typed: c.looksText)
                frame = first.isEmpty ? "\(desc) \(animalMain)" : "A picture of \(first). \(animalMain)"
                desc = first.isEmpty ? "" : rest
            }
            if withMain, !c.loras.isEmpty { frame = frame.replacingOccurrences(of: " with a calm expression", with: "") }
            let lead = own ? medium : withMain && !c.loras.isEmpty ? loraStyle
                : style.map { line([medium, more, $0.stage]) } ?? Self.style[kind]!
            let stays = !same.isEmpty ? same : withMain ? kept : shown.isEmpty ? "" : keepPhoto[keeps]!
            return line([CardText.trimEnd(lead, ".") + ".", frame, desc, stays, belongs, tail])
        }
        let fig = figure[kind]!, style0 = style!
        let stage = !own ? style0.stage : Rx.cached(#"\bbackground\b"#).found(medium) ? "" : loraStage
        if withMain {
            let it = named.isEmpty ? "\(subject(c, drawn: drawn)) from the first image" : named
            let frame = place(view, it).replacingOccurrences(of: " with a calm expression", with: "")
                .replacingOccurrences(of: "A product photograph of", with: "A view of")
            let film = own ? "" : "of \(fig) of \(style0.film), "
            if own { medium = StudioStyles.withoutFaces(medium) }
            return line(["Reference picture \(film)in exactly the same style as the first image.", medium, more, frame, desc,
                         fullBody.contains(roleID) ? CardFacts.build(c) : "", same.isEmpty ? kept : same, belongs, stage, tail])
        }
        let being = CardFacts.being(c), face = kind == "person" || kind == "group" ? style0.traits(being) : ""
        var lead: String, stays: String
        if !mine.isEmpty {
            // Eigene Worte: Mit „as a character in the following style“ blieb das Gesicht fast ein Foto
            let what = own ? "\(fig), drawn completely anew as part of this kind of artwork" : "\(fig) of \(style0.film)"
            lead = "Redesign \(kind == "person" ? subject(c) : subjects[kind]!) from \(ordinals(mine)) as \(what)."
            stays = likeness[keeps]!
        } else {
            lead = "Design of \(isAnimal ? "an animal character" : fig) \(own ? "for this kind of artwork" : "of \(style0.film)")."
            stays = ""
            if isAnimal, !desc.isEmpty {
                let (first, rest) = animalFirst(desc, typed: c.looksText)
                lead = first.isEmpty ? "\(lead) \(desc)" : "\(lead.dropLast()): \(first)."
                desc = first.isEmpty ? "" : rest
            }
        }
        let frame = isAnimal ? animalMain : being == "creature" ? creatureMain : loraMain[kind]!
        return line([lead, medium, face, more, desc, CardFacts.build(c), stays, belongs, frame, stage, tail])
    }
}
