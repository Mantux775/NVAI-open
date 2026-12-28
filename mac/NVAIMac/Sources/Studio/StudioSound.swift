import AVFoundation
import Foundation

/// Ton des Studios: Gruppen (Stimme, Musik, übriger Ton), Musik unter Sätzen leiser, Geräusche unter der Musik; nach
/// duck_gain und under_music_gain in server/nvai/studio_render.py.
enum StudioSound {
    static let duckDB = -10.0            // Musik unter Sprache: um 10 dB leiser
    static let duckThresholdDB = -40.0   // Sprache zählt ab −40 dBFS (Spitze je 20 ms)
    static let duckLead = 0.25, duckHold = 0.35       // so viel früher absenken, so lange nach dem Satz halten (s)
    static let duckAttack = 0.12, duckRelease = 0.6   // Zeitkonstanten der Absenkung und der Rückkehr (s)
    static let underMusicDB = 6.0        // Kurzzeitpegel der Geräusche bleibt so viel unter dem der Musik
    static let underMusicMaxDB = 24.0    // höchstens so weit absenken
    static let underMusicOnDB = -45.0    // Musik zählt ab −45 dBFS

    /// Verstärkung der Musik je 20-ms-Schritt
    static func duckSteps(_ voice: [[Float]], rate: Int) -> (steps: [Float], hop: Int) {
        let hop = max(1, Int(Double(rate) * 0.02)), total = voice[0].count
        let n = (total + hop - 1) / hop
        let limit = Float(pow(10, duckThresholdDB / 20))
        let lead = Int(duckLead / 0.02), hold = Int(duckHold / 0.02)
        var on = [Bool](repeating: false, count: n)
        for i in 0..<n {
            var peak: Float = 0
            for ch in voice { for k in i * hop..<min(total, (i + 1) * hop) { peak = max(peak, abs(ch[k])) } }
            if peak > limit { for k in max(0, i - lead)..<min(n, i + hold + 1) { on[k] = true } }
        }
        let low = Float(pow(10, duckDB / 20))
        return (follow(on.map { $0 ? low : 1 }, attack: 1 - exp(-0.02 / duckAttack), release: 1 - exp(-0.02 / duckRelease)), hop)
    }

    /// Verstärkung für Videoton und Geräusche je 50-ms-Schritt: Wo Musik läuft, bleiben sie unter ihr
    static func underMusicSteps(_ other: [[Float]], _ music: [[Float]], rate: Int) -> (steps: [Float], hop: Int) {
        let hop = max(1, Int(Double(rate) * 0.05)), n = (other[0].count + hop - 1) / hop
        func level(_ x: [[Float]]) -> [Double] {
            var e = [Double](repeating: 0, count: n)
            for i in 0..<n {
                var sum = 0.0
                for k in i * hop..<min(x[0].count, (i + 1) * hop) { sum += (Double(x[0][k] * x[0][k]) + Double(x[1][k] * x[1][k])) / 2 }
                e[i] = sum / Double(hop)
            }
            // gleitendes Mittel über acht Blöcke, wie np.convolve(e, ones(8) / 8, "same"): Blöcke i−4 … i+3
            guard n >= 8 else {  // „same“ liefert dann acht Werte; so kurze Schnitte bleiben unverändert
                return e.map { ($0).squareRoot() + 1e-9 }
            }
            return (0..<n).map { i in
                var sum = 0.0
                for k in max(0, i - 4)...min(n - 1, i + 3) { sum += e[k] }
                return (sum / 8).squareRoot() + 1e-9
            }
        }
        let lo = level(other), lm = level(music)
        let on = pow(10, underMusicOnDB / 20), below = pow(10, -underMusicDB / 20), least = pow(10, -underMusicMaxDB / 20)
        let target = (0..<n).map { i -> Float in
            let allowed = lm[i] * below
            return lm[i] > on && lo[i] > allowed ? Float(max(allowed / lo[i], least)) : 1
        }
        // 150 ms Vorschau, damit ein Knall nicht erst durchschlägt
        let ahead = (0..<n).map { i in target[i..<min(n, i + 4)].min() ?? 1 }
        return (follow(ahead, attack: 1 - exp(-0.05 / 0.05), release: 1 - exp(-0.05 / 0.5)), hop)
    }

    private static func follow(_ target: [Float], attack: Double, release: Double) -> [Float] {
        var cur = 1.0
        return target.map { t in
            cur += (Double(t) - cur) * (Double(t) < cur ? attack : release)
            return Float(cur)
        }
    }

    /// Schritte linear verbunden auf jede Probe anwenden
    static func apply(_ gain: (steps: [Float], hop: Int), to x: inout [[Float]]) {
        guard !gain.steps.isEmpty else { return }
        let last = gain.steps.count - 1
        for i in x[0].indices {
            let at = i / gain.hop
            let f = Float(i % gain.hop) / Float(gain.hop)
            let g = at >= last ? gain.steps[last] : gain.steps[at] + (gain.steps[at + 1] - gain.steps[at]) * f
            for ch in x.indices { x[ch][i] *= g }
        }
    }

    static func silent(_ x: [[Float]]) -> Bool { x.allSatisfy { $0.allSatisfy { $0 == 0 } } }

    /// Kurve einer Absenkung für die Vorschau: Verstärkung (0 bis 1) je Schritt
    struct Curve: Sendable, Equatable {
        var step: Double
        var values: [Float]

        init(_ gain: (steps: [Float], hop: Int), rate: Int) { (step, values) = (Double(gain.hop) / Double(rate), gain.steps) }

        /// Linear zwischen den Schritten, wie `apply`
        func at(_ seconds: Double) -> Float {
            guard let last = values.last else { return 1 }
            let x = max(0, seconds / step), i = Int(x)
            return i + 1 < values.count ? values[i] + (values[i + 1] - values[i]) * Float(x - Double(i)) : last
        }
    }

    /// Die drei Gruppen zu einem Ton verbinden (mix_audio)
    static func join(voice: [[Float]], music: [[Float]], other: [[Float]], rate: Int, ducking: Bool, musicFirst: Bool) -> [[Float]] {
        var music = music, other = other
        let hasMusic = !silent(music)
        if musicFirst, hasMusic, !silent(other) { apply(underMusicSteps(other, music, rate: rate), to: &other) }  // an der vollen Musik
        if ducking, hasMusic, !silent(voice) { apply(duckSteps(voice, rate: rate), to: &music) }
        var out = voice
        for ch in out.indices { for i in out[ch].indices { out[ch][i] += music[ch][i] + other[ch][i] } }
        return out
    }

    /// Stereo-Float als Tonpaket für AVAssetWriter
    static func buffer(_ sound: [[Float]], from: Int, count: Int, rate: Int) throws -> CMSampleBuffer {
        var interleaved = [Float](repeating: 0, count: count * 2)
        for i in 0..<count {
            interleaved[2 * i] = sound[0][from + i]
            interleaved[2 * i + 1] = sound[1][from + i]
        }
        var format = AudioStreamBasicDescription(mSampleRate: Double(rate), mFormatID: kAudioFormatLinearPCM,
                                                 mFormatFlags: kAudioFormatFlagIsFloat | kAudioFormatFlagIsPacked,
                                                 mBytesPerPacket: 8, mFramesPerPacket: 1, mBytesPerFrame: 8,
                                                 mChannelsPerFrame: 2, mBitsPerChannel: 32, mReserved: 0)
        var description: CMAudioFormatDescription?
        CMAudioFormatDescriptionCreate(allocator: nil, asbd: &format, layoutSize: 0, layout: nil, magicCookieSize: 0,
                                       magicCookie: nil, extensions: nil, formatDescriptionOut: &description)
        var block: CMBlockBuffer?
        let bytes = count * 8
        // kCMBlockBufferAssureMemoryNowFlag: ohne den Speicher scheiterte das Füllen still, der Schreiber bekam keinen
        // Ton und nahm nach 2 s kein Bild mehr an (gemessen 30.10.2026, der Export stand bei 24 %)
        let made = CMBlockBufferCreateWithMemoryBlock(allocator: nil, memoryBlock: nil, blockLength: bytes, blockAllocator: nil,
                                                      customBlockSource: nil, offsetToData: 0, dataLength: bytes,
                                                      flags: kCMBlockBufferAssureMemoryNowFlag, blockBufferOut: &block)
        guard made == 0, let block, let description else {  // OSStatus 0: ohne Fehler
            throw StudioError(t("Ton für den Export nicht anlegbar (\(made)).", "Cannot create the export sound (\(made))."))
        }
        let copied = interleaved.withUnsafeBytes { raw in
            CMBlockBufferReplaceDataBytes(with: raw.baseAddress!, blockBuffer: block, offsetIntoDestination: 0, dataLength: bytes)
        }
        var sample: CMSampleBuffer?
        let created = CMAudioSampleBufferCreateReadyWithPacketDescriptions(
            allocator: nil, dataBuffer: block, formatDescription: description, sampleCount: count,
            presentationTimeStamp: CMTime(value: CMTimeValue(from), timescale: CMTimeScale(rate)),
            packetDescriptions: nil, sampleBufferOut: &sample)
        guard copied == 0, created == 0, let sample else {
            throw StudioError(t("Ton für den Export nicht anlegbar (\(copied), \(created)).", "Cannot create the export sound (\(copied), \(created))."))
        }
        return sample
    }
}
