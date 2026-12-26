import Foundation

/// Wie Arten, Ansichten und Angaben der Charakterkarten in der Oberfläche heißen (unter Windows in CardFacts.tsx, SceneCast.tsx
/// und logic.ts). Die Werte dahinter gehen englisch in die Prompts und stehen in CardFacts.
enum CardNames {
    static func one(_ kind: String) -> String {
        switch kind {
        case "vehicle": return t("Fahrzeug", "Vehicle")
        case "prop": return t("Requisit", "Prop")
        case "group": return t("Gruppe", "Group")
        default: return t("Figur", "Character")
        }
    }

    static func many(_ kind: String) -> String {
        switch kind {
        case "vehicle": return t("Fahrzeuge", "Vehicles")
        case "prop": return t("Requisiten", "Props")
        case "group": return t("Gruppen", "Groups")
        default: return t("Figuren", "Characters")
        }
    }

    static func symbol(_ kind: String) -> String {
        switch kind {
        case "vehicle": return "car.side"
        case "prop": return "shippingbox"
        case "group": return "person.3"
        default: return "person"
        }
    }

    static func view(_ role: String) -> String {
        switch role {
        case "main": return t("Hauptbild", "Main image")
        case "closeup": return t("Nahaufnahme", "Close-up")
        case "front": return t("Vorn", "Front")
        case "three_quarter": return t("Schräg (45°)", "Angled (45°)")
        case "profile": return t("Profil", "Profile")
        case "back": return t("Rücken", "Back view")
        case "side": return t("Seite", "Side")
        case "rear": return t("Hinten", "Rear")
        case "interior": return t("Innenraum", "Interior")
        case "detail": return t("Detail", "Detail")
        case "sheet": return t("Blatt", "Sheet")
        default: return role
        }
    }

    /// Reihenfolge der Ansichten in Szenen
    static let order = ["closeup", "main", "front", "three_quarter", "profile", "side", "rear", "back", "interior", "detail", "sheet"]

    static func name(_ c: StudioCharacter) -> String { c.name.trimmingCharacters(in: .whitespaces).isEmpty ? t("Ohne Namen", "Unnamed") : c.name }

    static func scene(_ s: StudioScene) -> String {
        if !s.title.isEmpty { return s.title }
        return s.prompt.isEmpty ? t("ohne Titel", "untitled") : String(s.prompt.prefix(40))
    }

    // MARK: Angaben

    struct Field: Identifiable {
        var key: String
        var label: String
        var choices: [(value: String, label: String)] = []
        var range: ClosedRange<Int>?
        var suggest: [(value: String, label: String)] = []
        var placeholder = ""
        var wide = false
        var id: String { key }
    }

    private static var conditions: [(value: String, label: String)] {
        [("new", t("neu", "new")), ("clean", t("gepflegt", "clean")), ("used", t("gebraucht", "used")), ("worn", t("abgenutzt", "worn")), ("broken", t("kaputt", "broken"))]
    }
    private static var ages: [(value: String, label: String)] { [("young", t("jung", "young")), ("adult", t("erwachsen", "adult")), ("old", t("alt", "old"))] }
    private static var colors: [(value: String, label: String)] {
        [("black", t("schwarz", "black")), ("white", t("weiß", "white")), ("gray", t("grau", "gray")), ("silver", t("silbern", "silver")), ("red", t("rot", "red")),
         ("orange", "orange"), ("yellow", t("gelb", "yellow")), ("green", t("grün", "green")), ("olive green", t("olivgrün", "olive green")), ("blue", t("blau", "blue")),
         ("turquoise", t("türkis", "turquoise")), ("brown", t("braun", "brown")), ("beige", "beige"), ("pink", t("rosa", "pink")), ("gold", t("golden", "gold"))]
    }

    static func fields(_ kind: String) -> [Field] {
        switch kind {
        case "vehicle":
            return [
                Field(key: "type", label: t("Typ", "Type"), suggest: [
                    ("car", t("Auto", "car")), ("pickup truck", t("Pick-up", "pickup truck")), ("van", t("Transporter", "van")), ("truck", t("Lastwagen", "truck")),
                    ("bus", t("Bus", "bus")), ("motorcycle", t("Motorrad", "motorcycle")), ("bicycle", t("Fahrrad", "bicycle")), ("tractor", t("Traktor", "tractor")),
                    ("steam train", t("Dampfzug", "steam train")), ("sailing ship", t("Segelschiff", "sailing ship")), ("motorboat", t("Motorboot", "motorboat")),
                    ("airplane", t("Flugzeug", "airplane")), ("helicopter", t("Hubschrauber", "helicopter")), ("spaceship", t("Raumschiff", "spaceship")),
                ], placeholder: t("z. B. pickup truck", "e.g. pickup truck"), wide: true),
                Field(key: "era", label: t("Baujahr", "Era"), suggest: [
                    ("1920s", t("1920er", "1920s")), ("1930s", t("1930er", "1930s")), ("1950s", t("1950er", "1950s")), ("1960s", t("1960er", "1960s")),
                    ("1970s", t("1970er", "1970s")), ("1980s", t("1980er", "1980s")), ("1990s", t("1990er", "1990s")), ("modern", "modern"), ("futuristic", t("futuristisch", "futuristic")),
                ], placeholder: t("z. B. 1970s", "e.g. 1970s")),
                Field(key: "color", label: t("Farbe", "Color"), suggest: colors, placeholder: t("z. B. red", "e.g. red")),
                Field(key: "condition", label: t("Zustand", "Condition"), choices: conditions),
                Field(key: "drive", label: t("Lenkrad", "Steering wheel"), choices: [("left", t("links", "left")), ("right", t("rechts", "right"))]),
            ]
        case "prop":
            return [
                Field(key: "type", label: t("Was ist es?", "What is it?"), suggest: [
                    ("book", t("Buch", "book")), ("lantern", t("Laterne", "lantern")), ("backpack", t("Rucksack", "backpack")), ("guitar", t("Gitarre", "guitar")),
                    ("sword", t("Schwert", "sword")), ("treasure chest", t("Schatzkiste", "treasure chest")), ("teddy bear", t("Teddybär", "teddy bear")),
                    ("umbrella", t("Regenschirm", "umbrella")), ("bottle", t("Flasche", "bottle")), ("chair", t("Stuhl", "chair")),
                ], placeholder: t("z. B. lantern", "e.g. lantern"), wide: true),
                Field(key: "size", label: t("Größe", "Size"), suggest: [
                    ("hand-sized", t("handgroß", "hand-sized")), ("as long as a forearm", t("unterarmlang", "as long as a forearm")), ("waist-high", t("hüfthoch", "waist-high")),
                    ("as tall as a person", t("mannshoch", "as tall as a person")), ("as big as a car", t("groß wie ein Auto", "as big as a car")),
                ], placeholder: t("z. B. hand-sized", "e.g. hand-sized")),
                Field(key: "material", label: t("Material", "Material"), suggest: [
                    ("wood", t("Holz", "wood")), ("metal", t("Metall", "metal")), ("brass", t("Messing", "brass")), ("leather", t("Leder", "leather")), ("fabric", t("Stoff", "fabric")),
                    ("glass", t("Glas", "glass")), ("plastic", t("Kunststoff", "plastic")), ("stone", t("Stein", "stone")), ("paper", t("Papier", "paper")),
                ], placeholder: t("z. B. wood", "e.g. wood")),
                Field(key: "color", label: t("Farbe", "Color"), suggest: colors, placeholder: t("z. B. red", "e.g. red")),
                Field(key: "condition", label: t("Zustand", "Condition"), choices: conditions),
            ]
        case "group":
            return [
                Field(key: "count", label: t("Anzahl", "Count"), range: 2...40, placeholder: t("z. B. 5", "e.g. 5")),
                Field(key: "who", label: t("Wer?", "Who?"), choices: [("men", t("Männer", "men")), ("women", t("Frauen", "women")), ("mixed", t("gemischt", "mixed")),
                                                                      ("children", t("Kinder", "children"))]),
                Field(key: "ages", label: t("Alter", "Age"), choices: ages + [("mixed", t("gemischt", "mixed"))]),
                Field(key: "role", label: t("Rolle", "Role"), suggest: [
                    ("family", t("Familie", "family")), ("villagers", t("Dorfbewohner", "villagers")), ("tourists", t("Touristen", "tourists")), ("musicians", t("Musiker", "musicians")),
                    ("soldiers", t("Soldaten", "soldiers")), ("football team", t("Fußballmannschaft", "football team")), ("school class", t("Schulklasse", "school class")),
                    ("office workers", t("Büroangestellte", "office workers")),
                ], placeholder: t("z. B. villagers", "e.g. villagers"), wide: true),
            ]
        default:
            return [
                Field(key: "being", label: t("Wesen", "Being"), choices: [("human", t("Mensch", "human")), ("animal", t("Tier", "animal")),
                                                                          ("creature", t("Fantasiewesen, Roboter", "creature, robot"))]),
                Field(key: "gender", label: t("Geschlecht", "Gender"), choices: [("male", t("männlich", "male")), ("female", t("weiblich", "female"))]),
                Field(key: "age", label: t("Alter in Jahren", "Age in years"), range: 0...120, placeholder: t("z. B. 42", "e.g. 42")),
                Field(key: "stage", label: t("Alter", "Age"), choices: ages),
            ]
        }
    }

    /// Felder, die gerade passen: Tiere und Wesen haben kein Alter in Jahren (ein Hund ist mit 12 alt, ein Drache mit 300 jung)
    static func shown(_ kind: String, _ facts: [String: JSONValue]) -> [Field] {
        let other = ["animal", "creature"].contains(facts["being"]?.stringValue ?? "")
        return fields(kind).filter { kind != "person" || (other ? $0.key != "age" : $0.key != "stage") }
    }

    // MARK: Texte je Art

    static func placeholder(_ kind: String) -> String {
        switch kind {
        case "vehicle":
            return "a rusty sand-yellow 1970s four-door sedan, left-hand drive, a coarse wire mesh guard over the windscreen, a rusted air scoop on the hood, a roof rack with jerrycans, raised suspension, chunky off-road tyres"
        case "prop": return "a red electric guitar with a worn body, silver hardware, a black strap and scuffed paint on the edges"
        case "group": return "five desert raiders in dusty mismatched leather and canvas gear, different ages and faces, goggles and scarves"
        default:
            return "a man in his forties with weathered northern European features, short dark hair, a three-day beard, a worn sand-coloured canvas jacket over a dark shirt, a faded red scarf, brass goggles pushed up on his forehead"
        }
    }

    static func hint(_ c: StudioCharacter) -> String {
        if !c.loras.isEmpty {
            return t("Figur aus LoRA: Das Hauptbild entsteht mit der LoRA, Nahaufnahme und Ansichten danach einzeln mit ihm als Vorlage. Mit Bildern hält auch ein Modell ohne diese LoRA die Figur, etwa zusammen mit Karten ohne LoRA. Farben in die Beschreibung schreiben: Was dort fehlt, rät die LoRA.",
                     "Character from a LoRA: the main image is made with the LoRA, close-up and views then one by one with it as the reference. With pictures a model without this LoRA keeps the character too, for example together with cards without a LoRA. Put colors into the description: whatever is missing there, the LoRA guesses.")
        }
        switch c.kind {
        case "vehicle":
            return t("Erst das Hauptbild, dann Seite, vorn, hinten und Innenraum einzeln mit ihm als Vorlage. Jedes Merkmal in die Beschreibung (Lenkradseite, Gitter, Hutze …): was dort fehlt, erfindet das Modell neu.",
                     "Start with the main image, then side, front, rear and interior one by one with it as the reference. Put every feature into the description (steering wheel side, mesh, scoop …): whatever is missing there the model invents anew.")
        case "prop":
            return t("Requisiten als feste Vorlage: Ihr gewähltes Hauptbild lässt sich bei Figuren unter „Vorlagen“ mitgeben, dann tragen sie genau dieses Teil.",
                     "Props as a fixed reference: add their chosen main image to a character under “References”, and the character holds exactly this piece.")
        case "group":
            return t("Für Statisten: ein Gruppenbild als Vorlage für Szenen mit vielen Leuten. Gesichter in Gruppen bleiben klein; wichtige Figuren besser als eigene Karte.",
                     "For extras: a group picture as the reference for scenes with many people. Faces in groups stay small; important characters work better as their own card.")
        default:
            return t("Erst das Hauptbild: mehrere Kandidaten, eins wählen. Nahaufnahme und Ansichten entstehen danach einzeln mit ihm als Vorlage, nie alle in einem Bild (dort waren die Köpfe zu klein und die Augen kaputt). Kleine Gesichter rechnet NVAI-open danach mit der Nahaufnahme nach.",
                     "Start with the main image: several candidates, choose one. The close-up and the views are then made one by one with it as the reference, never all in one picture (the heads came out too small there and the eyes broke). Small faces are then recomputed from the close-up.")
        }
    }

    private static let legwear = #"\b(trousers|pants|jeans|chinos|slacks|leggings|tights|shorts|skirt|dress|gown|robe|kilt|overalls?|dungarees|jumpsuit|swimsuit|suit|uniform|armou?r|kimono|cloak|\w*hosen?|\w*rock|\w*kleid|\w*anzug|rüstung|robe)\b"#
    private static let footwear = #"\b(\w*shoes?|\w*boots?|sneakers?|trainers|sandals?|slippers|heels|clogs|loafers|moccasins|barefoot|bare feet|\w*schuhe?n?|\w*stiefeln?|sandalen|pantoffeln)\b|\bbarfu(?:ß|ss)"#

    /// Nennt die Beschreibung, was die Figur von der Hüfte abwärts trägt? Sonst sieht es in jeder Ansicht anders aus.
    static func dressed(_ text: String) -> Bool {
        [legwear, footwear].allSatisfy { text.range(of: $0, options: [.regularExpression, .caseInsensitive]) != nil }
    }
}
