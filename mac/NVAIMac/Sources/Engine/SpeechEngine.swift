import AVFoundation
import Foundation
import MLX
import Qwen3TTSKit

/// Sprecherstimme über MLX (seit 0.5.3, `SpeechCatalog`, Paket `Packages/qwen3-tts-swift`). Hält eine der zwei
/// Fassungen im Speicher: VoiceDesign für eine beschriebene Stimme, Base zum Übernehmen aus einer Aufnahme. Auf Macs
/// bis 16 GB entlädt die Warteschlange vorher die übrigen Modelle.
actor SpeechEngine {
    static let shared = SpeechEngine()

    private var model: Qwen3TTS?

    var loadedKind: Qwen3TTS.Kind? { model?.kind }
    var isLoaded: Bool { model != nil }

    /// Lädt die Fassung für `kind` (`.voiceDesign` oder `.base`); eine andere geladene wird vorher freigegeben.
    func load(_ kind: Qwen3TTS.Kind) throws {
        if model?.kind == kind { return }
        unload()
        guard SpeechCatalog.installed else {
            throw APIError(409, t("Die Sprecherstimme ist nicht geladen (unter „Modelle“).", "The narrator voice is not downloaded (under \"Models\")."))
        }
        model = try Qwen3TTS.load(directory: kind == .base ? SpeechCatalog.baseDirectory : SpeechCatalog.designDirectory)
    }

    func unload() {
        model = nil
        Memory.clearCache()
    }

    var sampleRate: Int { model?.sampleRate ?? 24_000 }
    var referenceSampleRate: Int { model?.referenceSampleRate ?? 24_000 }

    /// Schneller spricht niemand: richtige Sätze lagen bei 14 bis 26 Zeichen je Sekunde, ein verschluckter bei 45 (25.12.2026)
    private static let fastest = 32.0

    /// Ist der Satz missraten? Das Modell fand kein Ende, oder es raste durch den Text.
    private func broken(_ audio: [Float], _ text: String) -> Bool {
        guard let model else { return false }
        if model.lastRun?.stoppedAtEndToken == false { return true }
        guard text.count >= 12, let span = Self.loud(audio, sampleRate: model.sampleRate) else { return false }
        return Double(text.count) * Double(model.sampleRate) / Double(max(1, span.last - span.first)) > Self.fastest
    }

    /// Stimme aus der Beschreibung `instruct`; missrät der Satz, ein zweiter Seed. Bricht ab, sobald der aufrufende Task abgebrochen wird.
    func design(text: String, instruct: String, language: String, seed: UInt64) throws -> (audio: [Float], seed: UInt64) {
        guard let model, model.kind == .voiceDesign else {
            throw APIError(500, t("VoiceDesign ist nicht geladen.", "VoiceDesign is not loaded."))
        }
        defer { Memory.clearCache() }
        let first = try model.design(text: text, instruct: instruct, language: language, seed: seed, shouldCancel: { Task.isCancelled })
        guard broken(first, text) else { return (first, seed) }
        AppLog.info("Qwen3-TTS: sentence without an end or rushed, trying another seed")
        return (try model.design(text: text, instruct: instruct, language: language, seed: seed &+ 1, shouldCancel: { Task.isCancelled }), seed &+ 1)
    }

    /// Stimme aus einer Aufnahme (Mono, `referenceSampleRate`); ohne `words` nur der Stimmklang. Missrät der Satz, passt meist der
    /// Wortlaut nicht: Dann folgt gleich der Stimmklang ohne ihn, danach ein anderer Seed. Noch einmal mit Wortlaut half beim kleinen
    /// Modell in keinem von drei Fällen, einmal sprach es dabei falsche Wörter (25.12.2026). `kept` = false: gesprochen ohne Wortlaut.
    func clone(text: String, reference: [Float], words: String?, language: String, seed: UInt64) throws -> (audio: [Float], seed: UInt64, kept: Bool) {
        guard let model, model.kind == .base else {
            throw APIError(500, t("Base ist nicht geladen.", "Base is not loaded."))
        }
        defer { Memory.clearCache() }
        var tries: [(words: String?, seed: UInt64)] = [(nil, seed), (nil, seed &+ 1)]
        if words != nil { tries.insert((words, seed), at: 0) }
        var audio: [Float] = []
        for (i, one) in tries.enumerated() {
            audio = try model.clone(text: text, referenceAudio: reference, referenceText: one.words, language: language, seed: one.seed,
                                    shouldCancel: { Task.isCancelled })
            if i == tries.count - 1 || !broken(audio, text) { return (audio, one.seed, one.words != nil) }
            AppLog.info("Qwen3-TTS: sentence without an end or rushed, attempt \(i + 2) of \(tries.count)")
        }
        return (audio, seed, false)
    }

    // MARK: Passt der Wortlaut zur Aufnahme? (wie qwen3tts_worker.py unter Windows, dort gemessen 24.12.2026)

    /// Mit Wortlaut setzt das Modell die Aufnahme fort. Endet sie vor dem Text (zu früh auf „Fertig“, nicht zu Ende gelesen),
    /// spricht es zuerst die fehlenden Wörter. Eine Probe mit „...“ verrät es: Ist alles gesagt, klingt sie nach 0,16 bis
    /// 0,35 s aus, sonst dauert sie so lange wie der Rest; ist der Wortlaut viel zu kurz, findet sie kein Ende.
    private static let restOK = 0.5
    private static let restMargin = 2    // so viele Wörter unter der längsten sauberen Fassung bleiben
    private static let restShare = 0.4   // weniger gelesen: nur der Klang
    private static let restTries = 6
    private var known: [String: (text: String, mode: String)] = [:]
    private var probes: [String] = []    // „Wörter: Sekunden“ der laufenden Prüfung, fürs Protokoll

    /// Sekunden, die das Modell hinter `text` noch zu sagen hat; unendlich = es findet kein Ende. Der kleinere Wert zweier
    /// Seeds, der zweite nur, wenn der erste nicht schon ausklingt.
    private func rest(_ text: String, _ reference: [Float], _ language: String, cap: Double) throws -> Double {
        guard let model else { return .infinity }
        var best = Double.infinity
        for seed: UInt64 in [1, 2] {
            let raw = try model.clone(text: "...", referenceAudio: reference, referenceText: text, language: language, seed: seed,
                                      maxFrames: max(25, Int(cap * 12.5)), shouldCancel: { Task.isCancelled })
            if model.lastRun?.stoppedAtEndToken == true {
                best = min(best, Double(Self.voiced(raw, sampleRate: model.sampleRate).count) / Double(model.sampleRate))
            }
            if best < Self.restOK { break }
        }
        probes.append("\(text.split(whereSeparator: \.isWhitespace).count): " + (best.isFinite ? String(format: "%.2f", best) : "no end"))
        return best
    }

    /// Der Teil des Wortlauts, den die Aufnahme enthält, und die Art: text = passt, text (gekuerzt), klang (Wortlaut passt
    /// nicht) = nur der Stimmklang. Je Aufnahme und Wortlaut einmal.
    func covered(_ text: String, reference: [Float], language: String) throws -> (text: String, mode: String) {
        guard let model, model.kind == .base else {
            throw APIError(500, t("Base ist nicht geladen.", "Base is not loaded."))
        }
        defer { Memory.clearCache() }
        let key = "\(reference.count)|\(reference.reduce(into: UInt64(17)) { $0 = $0 &* 31 &+ UInt64($1.bitPattern) })|\(text)"
        if let have = known[key] { return have }
        let words = text.split(whereSeparator: \.isWhitespace).map(String.init)
        let secs = Double(reference.count) / Double(model.referenceSampleRate)
        probes = []
        var left = try rest(text, reference, language, cap: min(20, secs * 1.6 + 3))
        var found = (text: text, mode: "text")
        if left >= Self.restOK {
            found = ("", "klang (Wortlaut passt nicht)")
            if left.isFinite, words.count > Self.restMargin + 3 {
                var ends: [Int] = [], length = -1
                for w in words { length += w.count + 1; ends.append(length) }
                let pace = Double(text.count) / (secs + left)
                var short = 0, long = words.count, clean = 0
                var k = ends.filter { Double($0) <= pace * secs }.count
                for _ in 0..<Self.restTries {
                    k = min(max(k, short + 1), long - 1)
                    guard short < k, k < long else { break }
                    left = try rest(words[..<k].joined(separator: " "), reference, language, cap: min(12, left + 3))
                    if left < Self.restOK { clean = k; break }
                    if left.isInfinite {
                        short = k
                        left = 2
                        k += 2
                    } else {
                        long = k
                        k -= max(1, Int((left * pace / 6).rounded()))
                    }
                }
                if Double(clean - Self.restMargin) >= Self.restShare * Double(words.count) {
                    found = (words[..<(clean - Self.restMargin)].joined(separator: " "), "text (gekuerzt)")
                }
            }
            AppLog.info("Qwen3-TTS: words and recording do not match: \(found.mode), \(found.text.split(separator: " ").count) of \(words.count) words")
        }
        AppLog.info("Qwen3-TTS: reading check of \(words.count) words, \(String(format: "%.1f", secs)) s recording (words: seconds left) \(probes.joined(separator: ", "))")
        if known.count > 64 { known.removeAll() }
        known[key] = found
        return found
    }

    // MARK: Aufnahme lesen, Ergebnis aufbereiten

    static let referenceMaxSeconds = 20.0
    /// mit Wortlaut zählt die ganze Aufnahme; der Rekorder endet bei 30 s
    static let referenceTextMaxSeconds = 32.0

    /// Tonspur einer Datei (Ton oder Video) als Mono-Float in `sampleRate`, höchstens `referenceMaxSeconds`, mit Wortlaut
    /// `referenceTextMaxSeconds`. `trimmed`: Die Aufnahme war länger; dann passt ihr Text nicht mehr, und es zählt nur der
    /// Stimmklang.
    static func readReference(_ url: URL, sampleRate: Int, withText: Bool = false) async throws -> (samples: [Float], trimmed: Bool) {
        let asset = AVURLAsset(url: url)
        guard let track = try await asset.loadTracks(withMediaType: .audio).first else {
            throw APIError(422, t("Die Aufnahme hat keine Tonspur.", "The recording has no audio track."))
        }
        let reader = try AVAssetReader(asset: asset)
        let settings: [String: Any] = [
            AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: sampleRate, AVNumberOfChannelsKey: 1,
            AVLinearPCMBitDepthKey: 32, AVLinearPCMIsFloatKey: true, AVLinearPCMIsBigEndianKey: false,
            AVLinearPCMIsNonInterleaved: false,
        ]
        let output = AVAssetReaderTrackOutput(track: track, outputSettings: settings)
        reader.add(output)
        reader.timeRange = CMTimeRange(start: .zero, duration: CMTime(seconds: referenceTextMaxSeconds + 1, preferredTimescale: 600))
        guard reader.startReading() else {
            throw APIError(422, t("Die Aufnahme ließ sich nicht lesen.", "The recording could not be read."))
        }
        var samples: [Float] = []
        while let buffer = output.copyNextSampleBuffer() {
            guard let block = CMSampleBufferGetDataBuffer(buffer) else { continue }
            let length = CMBlockBufferGetDataLength(block)
            var chunk = [Float](repeating: 0, count: length / MemoryLayout<Float>.size)
            chunk.withUnsafeMutableBytes { raw in
                _ = CMBlockBufferCopyDataBytes(block, atOffset: 0, dataLength: length, destination: raw.baseAddress!)
            }
            samples += chunk
        }
        let trimmed = samples.count > Int((withText ? referenceTextMaxSeconds : referenceMaxSeconds) * Double(sampleRate))
        if trimmed { samples = Array(samples[..<Int(referenceMaxSeconds * Double(sampleRate))]) }
        guard samples.count >= sampleRate else {
            throw APIError(422, t("Die Aufnahme ist kürzer als eine Sekunde; drei Sekunden und mehr sind gut.",
                                  "The recording is shorter than one second; three seconds or more work well."))
        }
        return (samples, trimmed)
    }

    /// Ränder kürzen und Pegel angleichen, wie der Worker unter Windows (seit 0.5.21/0.5.3): Qwen3-TTS beginnt einen
    /// Satz je nach Seed mit bis zu 1,4 s Stille, und auf dem Mac kam ein Satz mit −11,5 dBFS Spitze heraus. Als Stille
    /// gilt ein 20-ms-Fenster unter Spitze − 45 dB; 0,15 s Vorlauf und 0,3 s Nachlauf bleiben. Dann die Spitze auf
    /// −1 dBFS, um höchstens 20 dB angehoben.
    static func tidy(_ x: [Float], sampleRate: Int) -> [Float] {
        guard let peak = x.map(abs).max(), peak > 0 else { return x }
        let gain = min(powf(10, -1 / 20) / peak, 10)
        return voiced(x, sampleRate: sampleRate).map { $0 * gain }
    }

    /// Erste und letzte Stelle über der Stille; nil, wenn alles still ist
    private static func loud(_ x: [Float], sampleRate: Int) -> (first: Int, last: Int)? {
        guard let peak = x.map(abs).max(), peak > 0 else { return nil }
        let window = max(1, sampleRate / 50)
        let floor = peak * powf(10, -45 / 20)
        var first: Int?
        var last = 0
        var start = 0
        while start < x.count {
            let end = min(x.count, start + window)
            if x[start..<end].contains(where: { abs($0) >= floor }) {
                if first == nil { first = start }
                last = end
            }
            start = end
        }
        return first.map { ($0, last) }
    }

    /// Ohne die Stille an den Rändern
    static func voiced(_ x: [Float], sampleRate: Int) -> ArraySlice<Float> {
        guard let span = loud(x, sampleRate: sampleRate) else { return x[...] }
        let from = max(0, span.first - Int(0.15 * Double(sampleRate)))
        let to = min(x.count, span.last + Int(0.3 * Double(sampleRate)))
        return x[from..<to]
    }

    /// Mono-WAV mit 16 Bit.
    static func wav(_ samples: [Float], sampleRate: Int) -> Data {
        var data = Data()
        func u32(_ v: UInt32) { withUnsafeBytes(of: v.littleEndian) { data.append(contentsOf: $0) } }
        func u16(_ v: UInt16) { withUnsafeBytes(of: v.littleEndian) { data.append(contentsOf: $0) } }
        let bytes = UInt32(samples.count * 2)
        data.append(contentsOf: Array("RIFF".utf8)); u32(36 + bytes)
        data.append(contentsOf: Array("WAVEfmt ".utf8)); u32(16); u16(1); u16(1)
        u32(UInt32(sampleRate)); u32(UInt32(sampleRate * 2)); u16(2); u16(16)
        data.append(contentsOf: Array("data".utf8)); u32(bytes)
        var pcm = [Int16](repeating: 0, count: samples.count)
        for (i, s) in samples.enumerated() { pcm[i] = Int16(max(-1, min(1, s)) * 32767) }
        pcm.withUnsafeBytes { data.append(contentsOf: $0) }  // Apple Silicon ist little-endian wie WAV
        return data
    }
}
