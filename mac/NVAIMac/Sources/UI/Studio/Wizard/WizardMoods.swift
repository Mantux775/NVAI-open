import Foundation

/// Licht und Musik je Stimmung (wie MOODS in Wizard.tsx)
enum WizardMood: String, CaseIterable, Identifiable, Codable, Sendable {
    case dramatic, happy, cool, calm, tense
    var id: String { rawValue }
    var label: String {
        switch self {
        case .dramatic: return t("Dramatisch", "Dramatic")
        case .happy: return t("Fröhlich", "Cheerful")
        case .cool: return t("Lässig", "Cool")
        case .calm: return t("Ruhig", "Calm")
        case .tense: return t("Spannend", "Suspenseful")
        }
    }
    var light: String {
        switch self {
        case .dramatic: return "Low-key light with deep shadows."
        case .happy: return "Bright, warm daylight."
        case .cool: return "A single hard spotlight from above, deep black shadows all around."
        case .calm: return "Soft, calm light."
        case .tense: return "Moody, high-contrast light."
        }
    }
    var music: String {
        switch self {
        case .dramatic: return "Slow dramatic cinematic score with deep cello drones, a lonely piano and soft timpani rolls, melancholic and heavy, slowly building and then fading into silence. BPM: 60."
        case .happy: return "Bright playful score with plucked strings, glockenspiel, ukulele and light percussion, cheerful and bouncy. BPM: 120."
        case .cool: return "Laid-back hip-hop beat with dusty vinyl crackle, a deep warm bass line, brushed drums and a muted jazz trumpet, cool and confident. BPM: 90."
        case .calm: return "Calm ambient score with soft piano, warm pads and gentle strings, peaceful and warm. BPM: 70."
        case .tense: return "Tense cinematic score with a pulsing synth bass, ticking percussion and rising strings, suspenseful. BPM: 100."
        }
    }
    var musicLabel: String {
        switch self {
        case .dramatic: return t("Langsame Filmmusik mit Cello, Klavier und Pauken", "Slow film score with cello, piano and timpani")
        case .happy: return t("Verspielt mit Zupfstreichern, Glockenspiel und Ukulele", "Playful with plucked strings, glockenspiel and ukulele")
        case .cool: return t("Lässiger Hip-Hop-Beat mit Plattenknistern, Bass und gedämpfter Trompete", "Laid-back hip-hop beat with vinyl crackle, bass and muted trumpet")
        case .calm: return t("Ruhiges Klavier mit warmen Flächen", "Calm piano with warm pads")
        case .tense: return t("Spannung mit pulsierendem Bass und steigenden Streichern", "Tension with pulsing bass and rising strings")
        }
    }
}

enum WizardFraming: String, CaseIterable, Identifiable, Codable, Sendable {
    case wide, medium, close, detail, behind
    var id: String { rawValue }
    var label: String {
        switch self {
        case .wide: return t("Totale", "Wide")
        case .medium: return t("Halbnah", "Medium")
        case .close: return t("Nah", "Close-up")
        case .detail: return t("Detail", "Detail")
        case .behind: return t("Von hinten", "From behind")
        }
    }
    var prompt: String {
        switch self {
        case .wide: return "Wide shot"
        case .medium: return "Medium shot from the waist up"
        case .close: return "Close-up of the face"
        case .detail: return "Detail shot"
        case .behind: return "Shot from behind"
        }
    }

    /// Ohne Figur ohne Körperteile: „from the waist up“ und „of the face“ verlangen eine Person im Bild
    func prompt(cast: Bool) -> String {
        guard !cast else { return prompt }
        switch self {
        case .medium: return "Medium shot"
        case .close: return "Close-up"
        default: return prompt
        }
    }
}

/// Musikvorschläge (wie MUSIC in Wizard.tsx): ein Satz für Stable Audio 3 mit Gattung, Instrumenten, Schlagwerk und Stimmung, dann das
/// Tempo. Die ersten fünf gehören zu den Stimmungen; die Stimmung wählt ihren vor.
struct WizardMusic: Identifiable {
    let id: String
    let label: String
    let prompt: String

    static var all: [WizardMusic] {
        WizardMood.allCases.map { WizardMusic(id: $0.rawValue, label: $0.label, prompt: $0.music) } + [
            WizardMusic(id: "epic", label: t("Episches Orchester", "Epic orchestra"), prompt: "Epic orchestral score with powerful brass, soaring strings, a choir and thundering taiko drums, heroic and uplifting. BPM: 110."),
            WizardMusic(id: "action", label: t("Action-Trailer", "Action trailer"), prompt: "Intense action trailer music with pulsing hybrid synths, staccato strings, booming percussion hits and rising brass, urgent and powerful. BPM: 120."),
            WizardMusic(id: "sad", label: t("Traurig", "Sad"), prompt: "Melancholic solo piano with a soft cello, slow and tender, sad and reflective. BPM: 65."),
            WizardMusic(id: "fantasy", label: t("Märchen", "Fairy tale"), prompt: "Magical fantasy score with harp, celesta, soft flutes and warm strings, enchanting and full of wonder. BPM: 80."),
            WizardMusic(id: "ambient", label: "Ambient", prompt: "Atmospheric ambient soundscape with slowly evolving synth pads, soft drones and distant chimes, spacious and peaceful. BPM: 60."),
            WizardMusic(id: "lofi", label: t("Lo-Fi", "Lo-fi"), prompt: "Lo-fi hip-hop beat with mellow Rhodes chords, soft vinyl crackle, a muffled kick and a lazy snare, relaxed and dreamy. BPM: 75."),
            WizardMusic(id: "jazz", label: t("Jazz-Trio", "Jazz trio"), prompt: "Smooth jazz trio with a walking upright bass, brushed drums and a mellow piano, warm and late-night. BPM: 95."),
            WizardMusic(id: "funk", label: "Funk", prompt: "Groovy funk with slap bass, wah-wah guitar, tight drums and a punchy brass section, upbeat and cheeky. BPM: 110."),
            WizardMusic(id: "synthwave", label: "Synthwave", prompt: "Retro synthwave with a pulsing analog bass, bright arpeggios, gated reverb drums and a warm lead synth, nostalgic and driving. BPM: 105."),
            WizardMusic(id: "techno", label: "Techno", prompt: "Driving techno with a deep four-on-the-floor kick, a rolling bass line and hypnotic synth stabs, dark and energetic. BPM: 126."),
            WizardMusic(id: "rock", label: "Rock", prompt: "Energetic indie rock with crunchy electric guitars, a punchy bass and driving live drums, bold and confident. BPM: 130."),
            WizardMusic(id: "folk", label: t("Akustik-Folk", "Acoustic folk"), prompt: "Warm acoustic folk with fingerpicked guitar, a soft mandolin and light hand percussion, gentle and hopeful. BPM: 90."),
            WizardMusic(id: "celtic", label: t("Keltisch", "Celtic"), prompt: "Lively Celtic folk with tin whistle, fiddle, bodhrán and acoustic guitar, adventurous and joyful. BPM: 115."),
            WizardMusic(id: "western", label: "Western", prompt: "Dusty western score with twangy electric guitar, a whistled melody, harmonica and a slow galloping rhythm, lonely and wide. BPM: 85."),
            WizardMusic(id: "comedy", label: t("Komödie", "Comedy"), prompt: "Quirky comedy score with pizzicato strings, bassoon, xylophone and playful woodwinds, bouncy and mischievous. BPM: 125."),
            WizardMusic(id: "horror", label: t("Grusel", "Horror"), prompt: "Dark horror score with eerie string clusters, low drones, distant metallic scrapes and sudden deep hits, unsettling. BPM: 70."),
            WizardMusic(id: "chiptune", label: t("8-Bit", "8-bit"), prompt: "Upbeat 8-bit chiptune with a square-wave melody, bubbly arpeggios and punchy retro drums, playful and fast. BPM: 140."),
        ]
    }
}
