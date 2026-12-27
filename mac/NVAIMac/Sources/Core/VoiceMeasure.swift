import Foundation

/// Eine Aufnahme aus dem Rekorder prüfen und die Stille an den Rändern abschneiden, wie measure() und advice() in
/// VoiceRecorder.tsx unter Windows (gleiche Schwellen); Maße in 20-ms-Stücken.
struct VoiceMeasure {
    static let minSeconds = 3.0, goodSeconds = 8.0, maxSeconds = 30.0
    /// Zeichen je Sekunde, ab denen der Text kaum ganz gelesen sein kann (ruhig gelesen sind es 11 bis 16)
    private static let tooFast: [String: Double] = ["zh": 8, "ja": 12, "ko": 13]

    let samples: [Float]
    let seconds: Double
    let peak: Float
    let clipped: Int
    /// Pegel der lauten Stellen und des Hintergrunds in dB
    let loud: Double
    let noise: Double
    /// Sekunden, in denen gesprochen wird
    let speech: Double

    init(_ mono: [Float], sampleRate: Int) {
        let rate = Double(sampleRate)
        let hop = max(1, Int((rate * 0.02).rounded()))
        var db: [Double] = []
        db.reserveCapacity(mono.count / hop + 1)
        var peak: Float = 0, clipped = 0, i = 0
        while i + hop <= mono.count {
            var energy = 0.0
            for k in i..<(i + hop) {
                let x = abs(mono[k])
                energy += Double(x) * Double(x)
                if x > peak { peak = x }
                if x > 0.985 { clipped += 1 }
            }
            db.append(10 * log10(energy / Double(hop) + 1e-12))
            i += hop
        }
        let sorted = db.sorted()
        func at(_ q: Double) -> Double { sorted.isEmpty ? -120 : sorted[min(sorted.count - 1, Int(q * Double(sorted.count)))] }
        let loud = at(0.9)
        let voiced = db.map { $0 > loud - 28 }
        let first = voiced.firstIndex(of: true) ?? -1, last = voiced.lastIndex(of: true) ?? -1
        let from = max(0, Int((Double(first * hop) - rate * 0.25).rounded()))
        let to = min(mono.count, Int((Double((last + 1) * hop) + rate * 0.35).rounded()))
        samples = from < to ? Array(mono[from..<to]) : []
        seconds = Double(samples.count) / rate
        self.peak = peak
        self.clipped = clipped
        self.loud = loud
        noise = at(0.08)
        speech = Double(voiced.filter { $0 }.count) * 0.02
    }

    /// Unbrauchbar: sagt, warum
    var problem: String? {
        if peak < 0.02 { return t("Es kam kein Ton an. Ist das richtige Mikrofon gewählt?", "No sound arrived. Is the right microphone selected?") }
        if seconds < Self.minSeconds { return t("Zu kurz: mindestens 3 Sekunden, besser 8 bis 10.", "Too short: at least 3 seconds, better 8 to 10.") }
        return nil
    }

    /// Was an der Aufnahme zu verbessern wäre; leer = gut
    func advice(said: String, language: String) -> String {
        // Als Anteil (0,05 %): Regelt der Rechner den Pegel selbst, stoßen einzelne Spitzen an, ohne dass es verzerrt; Zwilling: CLIPPED_SHARE
        if clipped > max(20, samples.count / 2000) { return t("Übersteuert: Geh etwas weiter weg oder stell das Mikrofon leiser.", "Too loud, it distorts: move back a little or turn the microphone down.") }
        if loud < -40 { return t("Sehr leise: Geh näher ans Mikrofon.", "Very quiet: move closer to the microphone.") }
        if loud - noise < 16 { return t("Im Hintergrund ist es laut, das hört man später in der Stimme.", "There is a lot of background noise, you will hear it in the voice later.") }
        if Double(said.utf16.count) / seconds > (Self.tooFast[language] ?? 21) {
            return t("Das ging schnell: Hast du den Text ganz gelesen? Nur dann bleibt deine Sprechweise erhalten.",
                     "That was quick: did you read the whole text? Only then your way of speaking is kept.")
        }
        if speech < Self.goodSeconds * 0.6 { return t("Kurz: 8 bis 10 Sekunden treffen deine Stimme besser.", "Short: 8 to 10 seconds match your voice better.") }
        return ""
    }
}
