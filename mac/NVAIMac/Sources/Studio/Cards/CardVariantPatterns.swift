import Foundation

// Erzeugt aus server/nvai/card_variant.py (packaging/tools/mac_card_patterns.py): nicht von Hand ändern.
// Woran die Varianten einer Charakterkarte Kleidung, Farben, Material, Alter … in einer Beschreibung erkennen.
enum CardVariantPatterns {
    static let garment = Rx(#"\b(?:\w*coats?|\w*jackets?|blazers?|vests?|waistcoats?|sweaters?|jumpers?|pullovers?|cardigans?|hood(?:ie|ed)?s?|\w*shirts?|tees?|blouses?|(?:tank|crop|"#
        + #"halter)[ -]tops?|(?:sun|night|ball)?dress(?:es)?|gowns?|\w*skirts?|\w*trousers|\w*pants|jeans|shorts|leggings|overalls?|dungarees|jumpsuits?|\w*suits?|tuxedos?|"#
        + #"uniforms?|\w*robes?|cloaks?|capes?|ponchos?|aprons?|armou?r|costumes?|outfits?|gear|garb|rags|(?!eye)\w+wear|clothes|clothing|garments?|attire|kimonos?|saris?|"#
        + #"tunics?|py?jamas|underwear|lingerie|bikini|stockings?|tights|\w*socks?|\w*shoes?|\w*boots?|sneakers?|trainers|sandals?|heels|slippers|scar(?:f|ves)|shawls?|"#
        + #"\w*gloves?|mittens?|hats?|caps?|beanies?|helmets?|headscar(?:f|ves)|bandanas?|turbans?|crowns?|ties?|bow[ -]ties?|\w*belts?|suspenders|collars?|sleeves?|cuffs?|"#
        + #"goggles|backpacks?|\w*bags?|satchels?|purses?|necklaces?|bracelets?|earrings?|harness(?:es)?|leashe?s?|neckerchiefs?|(?:hand)?kerchiefs?|sash(?:es)?|corsets?|"#
        + #"bodices?|coveralls?|parkas?|anoraks?|windbreakers?|oilskins?|turtlenecks?|jerseys?|kilts?|fedoras?|berets?|sombreros?|veils?|headbands?|masks?|gaiters|wellingtons|"#
        + #"clogs|loafers|moccasins|brooch(?:es)?|holsters?|epaulettes?|kittel|schleier|schärpen?|korsett|trikots?|dirndl|masken?|barett|sandalen|stirnband|fliege|\w*mantel|"#
        + #"\w*mäntel|\w*jacken?|\w*westen?|\w*pulli(?:s)?|\w*hemd(?:en)?|\w*blusen?|\w*kleid(?:er|ung)?|\w*hosen?|\w*anzug|\w*anzüge|\w*schuhe?n?|\w*stiefeln?|(?:stroh|sonnen|"#
        + #"zylinder)?hut|hüte|\w*mützen?|kappen?|\w*helme?|kapuzen?\w*|\w*schals?|krawatten?|rucksack|\w*taschen?|halskette\w*|ohrringe?|armb[aä]nd\w*|gürteln?|umhang|"#
        + #"schürzen?|rüstung(?:en)?|kostüme?|tracht|socken|strümpfe|halsband|halstuch|\w*tuch|ärmel|(?-i:Rock)|\w+röcke|minirock)\b|\ban?\s+(?:[\w-]+\s+){0,3}top\b(?!\s+(?:of|hat))"#)
    static let glasses = Rx(#"\b(?:\w*glasses|spectacles|monocle|\w*brille)\b"#)
    static let hair = Rx(#"\b(?:\w*hair(?:ed|style|cut|do)?|braid(?:s|ed)?|ponytails?|pigtails?|bald|curl(?:s|y)|bangs|dreadlocks|mohawk|mullet|blonde?|brunette|ginger|redhead(?:ed)?|"#
        + #"\w*haare?n?|\w*haarig\w*|frisur|zopf|zöpfe|glatze|locken|lockig\w*)\b"#)
    static let beard = Rx(#"\b(?:beard(?:ed)?|mou?stache|goatee|stubble|(?:clean-)?shaven|unshaven|\w*bart|stoppeln|rasiert)\b"#)
    static let age = Rx(#"\b(?:older|younger|aged|elderly|teenage[rd]?|(?:\d+|\w+)[ -]years?(?:[ -]old)?|as an? (?:child|kid|adult|baby)|als (?:kind|baby|erwachsene[rn]?)|älter|jünger|"#
        + #"\d+\s*jahre?|\d+-?jährig\w*|in (?:his|her|their) (?:early |mid[- ]?|late )?\w+ties)\b"#)
    static let build = Rx(#"\b(?:slim(?:mer)?|thin(?:ner)?|fat(?:ter)?|chubby|muscular|stocky|pregnant|taller|smaller|schlank\w*|dünn\w*|dick\w*|muskulös\w*|schwanger|größer|kleiner)\b"#)
    static let state = Rx(#"\b(?:wet|soaked|dirty|mud(?:dy)?|dust(?:y)?|bloody|blood|injured|wounded|bandaged?|tired|exhausted|frozen|burnt|sooty|sweaty|snow-covered|torn|ripped|nass\w*|"#
        + #"dreckig\w*|schmutzig\w*|verschwitzt\w*|verletzt\w*|müde|erschöpft|zerrissen\w*|smil(?:e|es|ing)|grin(?:s|ning)?|laugh(?:s|ing)?|sad|angry|scared|crying|serious|"#
        + #"lächel\w*|lacht|lachend\w*|traurig\w*|wütend\w*|ernst\w*)\b"#)
    static let outfit = Rx(#"\b(?:clothes|clothing|outfit|garments|attire|kleidung|klamotten|sachen)\b"#)
    static let sameOnes = Rx(#"\b(?:same|gleichen?|(?:die)?selben?)\b"#)
    static let body = Rx(#"\b(?:\w*hair(?:ed)?|eyes?|\w+-eyed|eyebrows?|brows?|freckles?|nose|lips?|mouth|teeth|chin|jaw|cheek(?:s|bones?)?|forehead|faces?|facial|features|skin|ears?|tail|fur|"#
        + #"feathers?|scars?|wrinkles?|tattoos?|beard|mou?stache|stubble|goatee|build|body|shoulders|hands?|arms?|legs?|years?|(?:teen|twen|thir|for|fif|six|seven|eigh|"#
        + #"nine)ties|teens|haare?|augen?|sommersprossen|gesicht\w*|haut|narben?|falten|bart|figur|statur|hände|arme|beine|jahren?)\b"#)
    static let goesOn = Rx(#"^(?:torn|patched|covered|made|buttoned|unbuttoned|open|tied|rolled|worn|faded|stained|trimmed|lined|embroidered|pushed|slung|tucked|zerrissen|offen|geflickt|"#
        + #"bestickt|gefüttert)\b"#)
    static let joint = Rx(#"((?:[,;]\s*|\s+)(?:(?:and|und)\s+)?(?:with|mit|in|(?:(?:who|that|is|are|now|der|die|das|jetzt)\s+)*(?:wear(?:s|ing)?|dressed in|clad in|trägt|gekleidet in|"#
        + #"bekleidet mit))\s+|(?:[,;]\s*|\s+)(?:and|und)\s+|[,;]\s*)"#)
    static let color = Rx(#"\b(?:(?:(?:light|dark|pale|deep|bright|dull)(?:er)?|faded|metallic|matte?|glossy|pastel|sand|mint|olive|navy|sky|royal|brick|rust|lemon|forest|neon|electric|candy|"#
        + #"cherry|wine|blood|emerald|mustard|lime|racing|signal|fire|ice|baby|petrol|hell(?:er\w*)?|dunk(?:el|ler\w*)|blass|knall)[ -]?)*(?:(?:red|orange|yellow|green|blue|"#
        + #"turquoise|teal|cyan|purple|violet|pink|magenta|brown|beige|cream|ivory|white|black|gr[ae]y|silver|gold(?:en)?|copper|bronze|maroon|crimson|scarlet|khaki|navy|"#
        + #"olive)(?:ish)?(?:-?colou?red)?|\w+-colou?red|(?:rot|orange|gelb|grün|blau|türkis|lila|violett|rosa|braun|beige|creme|weiß|schwarz|grau|silber|gold)(?:e[rsnm]?|"#
        + #"farben\w*)?)\b"#)
    static let fabric = Rx(#"\b(?:leather|denim|canvas|linen|silk|wool|velvet|lace|camouflage|leder|leinen|seide|wolle|lumpen)\b"#)
    static let onlyColor = Rx(#"(?:all\s+)?(?:(?:(?:light|dark|pale|deep|bright|dull)(?:er)?|faded|metallic|matte?|glossy|pastel|sand|mint|olive|navy|sky|royal|brick|rust|lemon|forest|neon|"#
        + #"electric|candy|cherry|wine|blood|emerald|mustard|lime|racing|signal|fire|ice|baby|petrol|hell(?:er\w*)?|dunk(?:el|ler\w*)|blass|knall)[ -]?)*(?:(?:red|orange|yellow|"#
        + #"green|blue|turquoise|teal|cyan|purple|violet|pink|magenta|brown|beige|cream|ivory|white|black|gr[ae]y|silver|gold(?:en)?|copper|bronze|maroon|crimson|scarlet|khaki|"#
        + #"navy|olive)(?:ish)?(?:-?colou?red)?|\w+-colou?red|(?:rot|orange|gelb|grün|blau|türkis|lila|violett|rosa|braun|beige|creme|weiß|schwarz|grau|silber|gold)(?:e[rsnm]?|"#
        + #"farben\w*)?)(?:\s+(?:and|und)\s+(?:(?:(?:light|dark|pale|deep|bright|dull)(?:er)?|faded|metallic|matte?|glossy|pastel|sand|mint|olive|navy|sky|royal|brick|rust|"#
        + #"lemon|forest|neon|electric|candy|cherry|wine|blood|emerald|mustard|lime|racing|signal|fire|ice|baby|petrol|hell(?:er\w*)?|dunk(?:el|ler\w*)|blass|"#
        + #"knall)[ -]?)*(?:(?:red|orange|yellow|green|blue|turquoise|teal|cyan|purple|violet|pink|magenta|brown|beige|cream|ivory|white|black|gr[ae]y|silver|gold(?:en)?|copper|"#
        + #"bronze|maroon|crimson|scarlet|khaki|navy|olive)(?:ish)?(?:-?colou?red)?|\w+-colou?red|(?:rot|orange|gelb|grün|blau|türkis|lila|violett|rosa|braun|beige|creme|weiß|"#
        + #"schwarz|grau|silber|gold)(?:e[rsnm]?|farben\w*)?))*"#)
    static let condition = Rx(#"\b(?:brand-?new|new|shiny|polished|clean|well-kept|pristine|used|worn(?:-out)?|battered|rust(?:y|ed|-streaked)|rust(?![ -](?:colou?red|red|brown|orange))|dented|"#
        + #"scratched|scuffed|dirty|dusty|muddy|weathered|broken|wrecked|damaged|burnt(?:-out)?|crumbling|restored|neu\w{0,2}|glänzend\w*|sauber\w*|gebraucht\w*|abgenutzt\w*|"#
        + #"rostig\w*|verrostet\w*|verbeult\w*|kaputt\w*|dreckig\w*|schmutzig\w*|staubig\w*|zerstört\w*|restauriert\w*)\b"#)
    static let material = Rx(#"\b(?:wood(?:en)?|metal|brass|steel|iron|chrome|leather(?:-(?:bound|covered))?|plastic|glass|stone|clay|copper|tin|paper|cardboard|ceramic|porcelain|rubber|bone|"#
        + #"marble|holz|hölzern\w*|metall\w*|messing|stahl|eisen|leder\w*|plastik|kunststoff|stein|ton|kupfer|papier|pappe|keramik|gummi|knochen|marmor)\b"#)
    static let size = Rx(#"\b(?:(?:(?:about|around|roughly|approximately|etwa|rund|ca\.?)\s+)?\d+(?:[.,]\d+)?[\s-]*(?:cm|mm|m|inch(?:es)?|feet|ft)(?:\s+(?:wide|tall|long|high|deep|across|"#
        + #"in diameter|breit|hoch|lang|tief))?|(?:palm|life|full|half)-size[d]?|tiny|huge|giant|winzig\w*|riesig\w*)\b"#)
    static let parts = Rx(#"\s+(?:with|has|have|having|featuring|on|under|around|over|mit|hat|auf|unter|(?:and|und)\s+(?:the|an?|der|die|das|ein\w*))\s+"#)
    static let itself = Rx(#"(?:it|es|sie|er|(?:the|der|die|das)\s+(?:whole\s+)?(?:car|truck|van|vehicle|object|paint(?:work)?|colou?r|body(?:work)?|finish|material|auto|wagen|fahrzeug|"#
        + #"lack(?:ierung)?|farbe|karosserie))\b"#)
    static let fill = Rx(#"(?:old|small|big|large|little|long|short|tall|high|wide|heavy|round|square|simple|plain|elegant|vintage|antique|modern|classic|sturdy|rugged|compact|boxy|sleek|"#
        + #"ornate|beautiful|cute|funny|alt\w{0,2}|klein\w{0,2}|groß\w{0,2}|lang\w{0,2}|hoch|breit|rund\w{0,2}|schwer\w{0,2}|schön\w{0,2}|the|an?|this|same|it|is|are|be|now|all|"#
        + #"completely|entirely|fully|very|more|in|of|out|made|from|and|or|re-?painted|painted|colou?red|covered|one|piece|version|variant|colou?r|paint(?:work)?|job|finish|"#
        + #"body(?:work)?|car|truck|pickup|pick-up|van|wagon|sedan|coupe|bus|bike|bicycle|motorcycle|boat|ship|plane|vehicle|object|jetzt|ganz|komplett|aus|und|oder|ein\w{0,2}|"#
        + #"der|die|das|es|ist|lackiert|lack(?:ierung)?|farbe|auto|wagen|fahrzeug|variante)"#)
    static let shellColor = Rx(#"(?:(?:(?:light|dark|pale|deep|bright|dull)(?:er)?|faded|metallic|matte?|glossy|pastel|sand|mint|olive|navy|sky|royal|brick|rust|lemon|forest|neon|electric|candy|"#
        + #"cherry|wine|blood|emerald|mustard|lime|racing|signal|fire|ice|baby|petrol|hell(?:er\w*)?|dunk(?:el|ler\w*)|blass|knall)[ -]?)*(?:(?:red|orange|yellow|green|blue|"#
        + #"turquoise|teal|cyan|purple|violet|pink|magenta|brown|beige|cream|ivory|white|black|gr[ae]y|silver|gold(?:en)?|copper|bronze|maroon|crimson|scarlet|khaki|navy|"#
        + #"olive)(?:ish)?(?:-?colou?red)?|\w+-colou?red|(?:rot|orange|gelb|grün|blau|türkis|lila|violett|rosa|braun|beige|creme|weiß|schwarz|grau|silber|gold)(?:e[rsnm]?|"#
        + #"farben\w*)?)(?:\s+(?:and|und)\s+(?:(?:(?:light|dark|pale|deep|bright|dull)(?:er)?|faded|metallic|matte?|glossy|pastel|sand|mint|olive|navy|sky|royal|brick|rust|"#
        + #"lemon|forest|neon|electric|candy|cherry|wine|blood|emerald|mustard|lime|racing|signal|fire|ice|baby|petrol|hell(?:er\w*)?|dunk(?:el|ler\w*)|blass|"#
        + #"knall)[ -]?)*(?:(?:red|orange|yellow|green|blue|turquoise|teal|cyan|purple|violet|pink|magenta|brown|beige|cream|ivory|white|black|gr[ae]y|silver|gold(?:en)?|copper|"#
        + #"bronze|maroon|crimson|scarlet|khaki|navy|olive)(?:ish)?(?:-?colou?red)?|\w+-colou?red|(?:rot|orange|gelb|grün|blau|türkis|lila|violett|rosa|braun|beige|creme|weiß|"#
        + #"schwarz|grau|silber|gold)(?:e[rsnm]?|farben\w*)?))*\s+(?=(?:body(?:work)?|paint(?:work|\s?job)?|finish|shell|karosserie|lack(?:ierung)?|gehäuse)\b)|"#
        + #"(?<shell>\b(?:body(?:work)?|paint(?:work|\s?job)?|finish|shell|karosserie|lack(?:ierung)?|gehäuse))\s+in\s+(?:(?:(?:light|dark|pale|deep|bright|dull)(?:er)?|faded|"#
        + #"metallic|matte?|glossy|pastel|sand|mint|olive|navy|sky|royal|brick|rust|lemon|forest|neon|electric|candy|cherry|wine|blood|emerald|mustard|lime|racing|signal|fire|"#
        + #"ice|baby|petrol|hell(?:er\w*)?|dunk(?:el|ler\w*)|blass|knall)[ -]?)*(?:(?:red|orange|yellow|green|blue|turquoise|teal|cyan|purple|violet|pink|magenta|brown|beige|"#
        + #"cream|ivory|white|black|gr[ae]y|silver|gold(?:en)?|copper|bronze|maroon|crimson|scarlet|khaki|navy|olive)(?:ish)?(?:-?colou?red)?|\w+-colou?red|(?:rot|orange|gelb|"#
        + #"grün|blau|türkis|lila|violett|rosa|braun|beige|creme|weiß|schwarz|grau|silber|gold)(?:e[rsnm]?|farben\w*)?)(?:\s+(?:and|und)\s+(?:(?:(?:light|dark|pale|deep|bright|"#
        + #"dull)(?:er)?|faded|metallic|matte?|glossy|pastel|sand|mint|olive|navy|sky|royal|brick|rust|lemon|forest|neon|electric|candy|cherry|wine|blood|emerald|mustard|lime|"#
        + #"racing|signal|fire|ice|baby|petrol|hell(?:er\w*)?|dunk(?:el|ler\w*)|blass|knall)[ -]?)*(?:(?:red|orange|yellow|green|blue|turquoise|teal|cyan|purple|violet|pink|"#
        + #"magenta|brown|beige|cream|ivory|white|black|gr[ae]y|silver|gold(?:en)?|copper|bronze|maroon|crimson|scarlet|khaki|navy|olive)(?:ish)?(?:-?colou?red)?|\w+-colou?red|"#
        + #"(?:rot|orange|gelb|grün|blau|türkis|lila|violett|rosa|braun|beige|creme|weiß|schwarz|grau|silber|gold)(?:e[rsnm]?|farben\w*)?))*"#)
    static let otherColor = Rx(#"\b(?:another|other|different|new|ander\w*|neue\w*)\s+(?:colou?rs?|paint\w*|farben?|lackierung)\b"#)
    static let child = Rx(#"\b(?:child(?:ren)?|kids?(?!\s+(?:leather|gloves?))|boys?|girls?|toddlers?|bab(?:y|ies)|infants?|teen(?:age[rd]?s?|s)?|school(?:boy|girl|child)\w*|pupils?|kind(?:er|"#
        + #"ern|es)?(?!\s+(?:eyes|smile|face|of))|jungen?(?!\s+(?:frau|mann|dame|leute|person|erwachsene|männer|frauen))|mädchen|kleinkind\w*|jugendliche\w*|schulkind\w*)\b"#)
    static let years = Rx(#"\b(\d{1,2})[\s-]*(?:years?(?:[\s-]old)?|yrs?|y/?o|jahren?|jährig\w*)\b(?!\s+(?:ago|later|before|vor|später))"#)
    static let young = Rx(#"\b(?:(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)[\s-]years?[\s-]olds?|(?:ein|zwei|drei|vier|fünf|"#
        + #"sechs|sieben|acht|neun|zehn|elf|zwölf|dreizehn|vierzehn|fünfzehn|sechzehn|siebzehn)jährig\w*)\b"#)
    static let family = Rx(#"\b(?:sons?|daughters?|grand(?:sons?|daughters?)|nieces?|nephews?|lad(?:s|die)?|lass(?:es|ie)?|(?:little|younger|small)\s+(?:sister|brother|sibling)s?|school(?:mate|"#
        + #"friend)s?|sohn(?:es|s)?|söhnen?|tochter|töchtern?|enkel\w*|nichten?|neffen?|(?:kleine|jüngere)[rnms]?\s+(?:schwester|bruder|geschwister)\w*|schüler\w*)\b"#)
    static let grown = Rx(#"\b(?:adults?|grown(?:[\s-]up)?|erwachsen\w*)\b"#)
    static let undressed = Rx(#"\b(?:nak?ed|nude|nudity|topless|shirtless|bare-chested|undress(?:ed)?|underwear|undies|lingerie|panties|bras?|thongs?|bikinis?|swim(?:suits?|wear)|bathing suits?|"#
        + #"swimming trunks|sexy|erotic|seductive|sensual|revealing|see-through|sheer|transparent|nackt\w*|oben ohne|unterwäsche|dessous|höschen|tanga|bade(?:anzug|anzüge|"#
        + #"hosen?)|aufreizend\w*|erotisch\w*|durchsichtig\w*)\b"#)
    /// Einzelne Stücke, die zur übrigen Kleidung dazukommen oder ihresgleichen ersetzen: Kopf, Hals, Hände, Beine, Füße …
    static let pieces: [Rx] = [
        Rx(#"\b(?:hats?|caps?|beanies?|helmets?|headscar(?:f|ves)|turbans?|crowns?|fedoras?|berets?|sombreros?|veils?|headbands?|(?:stroh|sonnen|zylinder)?hut|hüte|\w*mützen?|"#
        + #"kappen?|\w*helme?|kopftuch|barett|stirnband|schleier)\b"#),
        Rx(#"\b(?:scar(?:f|ves)|shawls?|neckerchiefs?|kerchiefs?|bandanas?|(?:bow[ -])?ties?|\w*schals?|halstuch|krawatten?|fliege)\b"#),
        Rx(#"\b(?:\w*gloves?|mittens?|\w*handschuhe?n?)\b"#),
        Rx(#"\b(?:stockings?|tights|\w*socks?|strümpfe|socken)\b"#),
        Rx(#"\b(?:\w*shoes?|\w*boots?|sneakers?|trainers|sandals?|heels|slippers|clogs|loafers|moccasins|wellingtons|(?!\w*hand)\w*schuhe?n?|\w*stiefeln?|sandalen|"#
        + #"barefoot(?:ed)?|barfuß)\b"#),
        Rx(#"\b(?:\w*belts?|suspenders|sash(?:es)?|gürteln?|schärpen?)\b"#),
        Rx(#"\b(?:backpacks?|\w*bags?|satchels?|purses?|rucksack|\w*taschen?)\b"#),
        Rx(#"\b(?:aprons?|schürzen?)\b"#),
        Rx(#"\b(?:masks?|goggles|masken?)\b"#),
        Rx(#"\b(?:necklaces?|bracelets?|earrings?|brooch(?:es)?|halskette\w*|ohrringe?|armb[aä]nd\w*)\b"#),
    ]
    static let worn = #"wear(?:s|ing)?|dressed in|clad in|trägt|gekleidet in|bekleidet mit"#
    static let colorWords = #"(?:(?:(?:light|dark|pale|deep|bright|dull)(?:er)?|faded|metallic|matte?|glossy|pastel|sand|mint|olive|navy|sky|royal|brick|rust|lemon|forest|neon|electric|candy|"#
        + #"cherry|wine|blood|emerald|mustard|lime|racing|signal|fire|ice|baby|petrol|hell(?:er\w*)?|dunk(?:el|ler\w*)|blass|knall)[ -]?)*(?:(?:red|orange|yellow|green|blue|"#
        + #"turquoise|teal|cyan|purple|violet|pink|magenta|brown|beige|cream|ivory|white|black|gr[ae]y|silver|gold(?:en)?|copper|bronze|maroon|crimson|scarlet|khaki|navy|"#
        + #"olive)(?:ish)?(?:-?colou?red)?|\w+-colou?red|(?:rot|orange|gelb|grün|blau|türkis|lila|violett|rosa|braun|beige|creme|weiß|schwarz|grau|silber|gold)(?:e[rsnm]?|"#
        + #"farben\w*)?)"#
    static let measure = #"(?:(?:about|around|roughly|approximately|etwa|rund|ca\.?)\s+)?\d+(?:[.,]\d+)?[\s-]*(?:cm|mm|m|inch(?:es)?|feet|ft)(?:\s+(?:wide|tall|long|high|deep|across|"#
        + #"in diameter|breit|hoch|lang|tief))?"#
    static let adjective = #"old|small|big|large|little|long|short|tall|high|wide|heavy|round|square|simple|plain|elegant|vintage|antique|modern|classic|sturdy|rugged|compact|boxy|sleek|ornate|"#
        + #"beautiful|cute|funny|alt\w{0,2}|klein\w{0,2}|groß\w{0,2}|lang\w{0,2}|hoch|breit|rund\w{0,2}|schwer\w{0,2}|schön\w{0,2}"#
    static let who = #"man|woman|boy|girl|child|kid|person|lady|gentleman|guy|teenager|people|men|women|children|mann|frau|junge|mädchen|kind|leute|männer|frauen|kinder|dog|cat|horse|bear|"#
        + #"rabbit|hund|katze|pferd"#
}
