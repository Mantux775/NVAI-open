import Foundation

// Looks für Filme (seit 1.11.0, wie server/nvai/styles.py unter Windows seit 1.9.16): ein Klick statt Prompt-Arbeit.
// Der Look des Projekts steht vorn im Prompt jeder Bild- und Videoszene samt Startbild; eine Szene weicht mit
// params.style ab („none“ = ohne). Die Texte stehen genauso in styles.py: Änderungen immer in beiden.
// Ein Stil heißt nach seinem Aussehen, nie nach einem Studio oder einer Marke.

struct StudioStyle: Sendable, Identifiable {
    var id: String
    var de: String
    var en: String
    /// erster Satz eines Bild- bzw. Videoprompts
    var image: String
    var video: String
    var film: String
    var medium: String
    var face: String
    var stage: String
    var photo: Bool
    /// eigene Worte des Projekts dazu
    var more = ""

    var label: String { t(de, en) }

    /// Wie der Stil Gesichter zeichnet, je nach Art der Figur. Haut, Haare und Nase im Prompt setzten einem Schneemann in 3 von 3
    /// Bildern einen Kinderkopf auf, und ein Vogel bekam Haare: Tieren bleiben Augen und Ausdruck, Wesen gar nichts
    func traits(_ being: String) -> String {
        if being == "human" { return face }
        guard being == "animal" else { return "" }
        let human = Rx.cached(#"\b(skin|hair|nose|mouth|brows?|eyebrows?|cheeks|grin|pores)\b"#)
        let kept = CardText.trimEnd(face, ".").components(separatedBy: ", ").filter { !$0.isEmpty && !human.found($0) }
        return kept.isEmpty ? "" : kept.joined(separator: ", ") + "."
    }

    /// Erster Satz eines Szenen-Prompts (kind: image oder video)
    func lead(_ kind: String) -> String {
        "\(kind == "image" ? image : video) \(more)".trimmingCharacters(in: .whitespacesAndNewlines)
    }
}

enum StudioStyles {
    static let all: [StudioStyle] = [
        StudioStyle(id: "film", de: "Realfilm", en: "Live action",
                    image: "Cinematic film still, photographed with natural light, realistic detail.",
                    video: "A cinematic live-action shot with natural light and realistic detail.",
                    film: "a live-action film", medium: "Photographed with a full-frame cinema camera, natural skin and fabric texture, realistic detail.",
                    face: "", stage: "Soft even daylight, plain light grey seamless studio background.", photo: true),
        StudioStyle(id: "anim3d", de: "3D-Trickfilm", en: "3D animated film",
                    image: "3D animated film still in the style of a modern animated feature film, soft warm lighting, rich colors.",
                    video: "A 3D animated film scene in the style of a modern animated feature film, soft warm lighting.",
                    film: "a modern 3D animated family film", medium: "High-end computer-generated render with softly simplified, rounded shapes, soft global illumination, rich colors and real material texture.",
                    face: "Eyes a little larger than life with detailed irises and relaxed upper eyelids, a small rounded nose, smooth skin with gentle subsurface scattering and slightly rosy cheeks, finely groomed individual strands of hair.", stage: "Soft key light with a gentle warm rim light, plain medium grey studio background.", photo: false),
        StudioStyle(id: "fairytale3d", de: "3D-Märchen", en: "3D fairy tale",
                    image: "3D animated fairy-tale film still, elegant flowing shapes, golden glowing light, a soft magical shimmer in the air, storybook colors.",
                    video: "A 3D animated fairy-tale film scene with elegant flowing shapes, golden glowing light and storybook colors.",
                    film: "a 3D animated fairy-tale musical", medium: "Elegant computer-generated render with smooth flowing shapes, velvety surfaces, golden glowing light and storybook colors.",
                    face: "Big shining eyes with bright catchlights, a small delicate nose, a gentle warm expression, velvety skin, hair with a soft silky shine.", stage: "Golden, softly glowing light, plain pale blue background with a faint shimmer.", photo: false),
        StudioStyle(id: "comedy3d", de: "3D-Komödie", en: "3D comedy",
                    image: "3D animated comedy film still with playful, exaggerated proportions, simplified rounded forms, strong silhouettes, saturated colors and crisp bright light.",
                    video: "A 3D animated comedy scene with playful, exaggerated proportions, simplified rounded forms, saturated colors and snappy, exaggerated movement.",
                    film: "a 3D animated comedy", medium: "Computer-generated cartoon render with playful, exaggerated proportions, simplified rounded forms, smooth matte surfaces, a strong silhouette and saturated colors.",
                    face: "Large round lively eyes, thick simple eyebrows lying relaxed and level, a big soft round nose, a wide happy grin, smooth matte skin without pores, hair in a few thick sculpted strands.", stage: "Crisp bright light, plain warm yellow background.", photo: false),
        StudioStyle(id: "painted", de: "Gemalter Trickfilm", en: "Hand-painted film",
                    image: "Hand-painted 2D animated film frame with thin soft outlines, gentle flat colors and a lush gouache-painted background, calm natural daylight.",
                    video: "A hand-painted 2D animated film scene with thin soft outlines, gentle flat colors and a lush gouache-painted background.",
                    film: "a hand-painted 2D animated film", medium: "Traditional hand-drawn animation: thin soft dark-brown outlines, gentle flat colors with one soft shadow tone, no gradients, no gloss.",
                    face: "Simple rounded facial features, round dark eyes with one small highlight, a tiny nose and a small mouth, hair drawn as a few simple clumps.", stage: "Calm natural daylight, plain pale sky-blue gouache-painted background.", photo: false),
        StudioStyle(id: "anime", de: "Anime", en: "Anime",
                    image: "Anime illustration with clean line art and soft cel shading.",
                    video: "An anime-style animation with clean line art and soft cel shading.",
                    film: "a modern anime series", medium: "Clean sharp line art, crisp cel shading with two shadow tones, clear bright colors.",
                    face: "Large detailed anime eyes with layered irises and bright highlights, a small simple nose and mouth, hair in defined strands with glossy highlights.", stage: "Soft even light, plain light grey background.", photo: false),
        StudioStyle(id: "cartoon", de: "Zeichentrick", en: "Cartoon",
                    image: "Hand-drawn 2D cartoon frame with clean black ink lines and flat colors, simple and expressive. No glossy highlights, no lens flare.",
                    video: "A hand-drawn 2D cartoon animation with clean black ink lines and flat colors.",
                    film: "a hand-drawn 2D cartoon", medium: "Clean black ink outlines of even width, flat colors without gradients, strongly simplified shapes.",
                    face: "Big round white eyes with simple black pupils, a simple nose, an expressive mouth, hair as one flat shape with a few lines.", stage: "Plain flat light turquoise background.", photo: false),
        StudioStyle(id: "comic", de: "Comic", en: "Comic book",
                    image: "Comic book panel with bold black ink outlines, hatching, solid black shadows, flat vivid colors and halftone dots.",
                    video: "An animated comic book scene with bold black ink outlines, hatching, flat vivid colors and halftone dots.",
                    film: "a printed comic book", medium: "Bold black ink outlines with varying line weight, hatching and solid black shadows, a few flat vivid colors with hard edges and visible halftone dots on slightly rough paper.",
                    face: "The face is drawn, simplified into few flat skin tones with hard-edged shadows, strong eyes and brows, crisp facial planes set by ink lines.", stage: "Hard side light, plain flat muted red background with halftone dots.", photo: false),
        StudioStyle(id: "watercolor", de: "Aquarell", en: "Watercolor",
                    image: "Watercolor picture-book illustration with fine pencil outlines, visible brush strokes, soft color bleeds and white paper showing through.",
                    video: "An animated watercolor picture-book scene with fine pencil outlines, visible brush strokes and soft color bleeds.",
                    film: "an illustrated watercolor picture book", medium: "Loose watercolor painting with fine pencil outlines, visible brush strokes, soft color bleeds and pigment edges, white paper showing through.",
                    face: "A simplified, charming storybook face: small simple eyes, a few pencil lines for nose and mouth, skin as one light wash, cheeks as a soft pink wash.", stage: "White watercolor paper background with a soft pale wash behind the figure.", photo: false),
        StudioStyle(id: "stopmotion", de: "Stop-Motion", en: "Stop motion",
                    image: "Stop-motion animated film still of handmade puppets on a miniature set, real fabric, wool and clay, soft miniature studio light, shallow depth of field.",
                    video: "A stop-motion animated film scene with handmade puppets on a miniature set, slightly jerky movement, soft miniature studio light.",
                    film: "a stop-motion animated film", medium: "A real handmade miniature photographed on a set: modelling clay with subtle fingerprints and seams, felt and real fabric with coarse visible stitches.",
                    face: "A clay puppet head slightly too large for the body, glossy round glass-bead eyes, clay eyebrows, a small clay nose, hair made of thick wool strands.", stage: "Soft miniature studio light, shallow depth of field, plain medium grey studio background.", photo: false),
        StudioStyle(id: "cgi", de: "CGI, halb echt", en: "Semi-realistic CGI",
                    image: "Semi-realistic CGI film still in the quality of a high-end video game cinematic, physically based materials, dramatic cinematic light.",
                    video: "A semi-realistic CGI scene in the quality of a high-end video game cinematic, physically based materials, cinematic light.",
                    film: "a high-end video game cinematic", medium: "Semi-realistic computer-generated render with physically based materials, fine surface detail and cinematic light.",
                    face: "Realistic proportions with slightly larger eyes and slightly idealized, clean features, detailed skin with fine pores, strand-based hair.", stage: "Cinematic key light with a cool rim light, plain dark blue-grey background.", photo: false),
        StudioStyle(id: "ink", de: "Tusche", en: "Ink",
                    image: "Hand-drawn 2D cartoon frame, mostly black and white, with imperfect, slightly wobbly black ink lines and a few loose grey hatching strokes, on a diffuse black background with a faint grey glow.",
                    video: "A hand-drawn 2D cartoon animation, mostly black and white, with imperfect, slightly wobbly black ink lines and flat grey shading on a diffuse black background.",
                    film: "a hand-drawn black-and-white ink cartoon", medium: "Imperfect, slightly wobbly black ink lines, a few loose grey hatching strokes, only black, white and grey.",
                    face: "Big round white eyes with small black pupils, a simple nose, an expressive mouth.", stage: "Dark, nearly black background with a soft grey glow behind the figure.", photo: false),
    ]

    static func find(_ id: String?) -> StudioStyle? { all.first { $0.id == id } }

    private static func matches(_ pattern: String, _ text: String) -> Bool {
        text.range(of: pattern, options: [.regularExpression, .caseInsensitive]) != nil
    }

    /// Sätze eines Textes (getrennt am Leerraum nach . ! ?)
    private static func sentences(_ text: String) -> [String] {
        var out: [String] = []
        var current = ""
        for c in text {
            if c.isWhitespace, let last = current.last, ".!?".contains(last) {
                out.append(current)
                current = ""
            } else if !(c.isWhitespace && current.isEmpty) {
                current.append(c)
            }
        }
        if !current.isEmpty { out.append(current) }
        return out
    }

    /// Eigener Stil: was darin von Gesichtern spricht, gilt nur für Figuren; vor jedem Szenen-Prompt zöge es sie heran
    static func withoutFaces(_ text: String) -> String {
        let kept = sentences(text).filter { !matches(#"\b(faces?|facial|eyes?|noses?|mouths?|skin|hair)\b"#, $0) }.joined(separator: " ")
        return kept.isEmpty ? text : kept
    }

    /// Ein Stil in eigenen Worten: Der erste Satz nennt die Machart und reicht dem Videoprompt
    static func custom(_ words: String?) -> StudioStyle? {
        var text = (words ?? "").split(whereSeparator: \.isWhitespace).joined(separator: " ")
        guard let last = text.last else { return nil }
        if !".!?".contains(last) { text += "." }
        return StudioStyle(id: "", de: "Eigener Stil", en: "Own style", image: withoutFaces(text), video: sentences(text).first ?? text,
                           film: "", medium: text, face: "", stage: "", photo: matches(#"\bphoto|\blive[- ]action"#, text))
    }

    /// Was gilt: ein Stil der Liste, eigene Worte allein als Stil oder beides zusammen (die Worte ergänzen)
    static func resolve(_ id: String?, _ words: String?) -> StudioStyle? {
        let own = custom(words)
        guard var style = find(id) else { return own }
        if let own { style.more = own.medium }
        return style
    }

    /// Stilsätze dieser Liste vom Anfang eines Prompts nehmen (der Assistent schreibt sie hinein)
    static func strip(_ prompt: String) -> String {
        let text = prompt.trimmingCharacters(in: .whitespacesAndNewlines)
        for s in all {
            for sentence in [s.image, s.video, s.video.hasSuffix(".") ? String(s.video.dropLast()) : s.video] where text.hasPrefix(sentence) {
                return String(String(text.dropFirst(sentence.count)).drop { $0 == " " || $0 == "." })
            }
        }
        return text
    }

    /// Den Stil vorn in einen Szenen-Prompt setzen. Ein anderer Stil dieser Liste am Anfang wird ersetzt: Wechselt der
    /// Look des Projekts, passen auch die Szenen, die der Assistent geschrieben hat. Ein Prompt als JSON bleibt, wie er ist.
    static func apply(_ prompt: String, _ style: StudioStyle?, _ kind: String) -> String {
        let text = prompt.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let style, !text.isEmpty, !text.hasPrefix("{") else { return prompt }
        let lead = style.lead(kind)
        let rest = text.hasPrefix(lead) ? String(text.dropFirst(lead.count)).trimmingCharacters(in: .whitespacesAndNewlines) : strip(text)
        return "\(lead) \(rest.prefix(1).uppercased())\(rest.dropFirst())".trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// Prompt einer Szene mit dem Look des Films vorn (settings.style, je Szene params.style, „none“ = ohne)
    static func styled(_ p: StudioProject, _ s: StudioScene, _ prompt: String, _ kind: String) -> String {
        guard s.params["style"]?.stringValue != "none" else { return prompt }
        return apply(prompt, of(p, s), kind)
    }

    /// Stil einer Szene: der eigene („none“ = ohne), sonst der des Films
    static func of(_ p: StudioProject, _ s: StudioScene) -> StudioStyle? {
        let own = s.params["style"]?.stringValue ?? ""
        return own == "none" ? nil : find(own) ?? p.filmStyle
    }
}
