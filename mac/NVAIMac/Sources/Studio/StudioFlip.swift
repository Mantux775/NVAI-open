import AVFoundation
import CoreImage
import Foundation

/// Rückwärts und Spiegeln (seit 1.11.0, unter Windows seit 1.9.0 `video_tools.transform`): Aus dem ganzen Video entsteht
/// einmal eine abgeleitete Datei; In/Out des Clips werden im Befehl mitgespiegelt. Vorschau und Export sehen nur ein
/// anderes Asset, das Projekt bleibt unter Windows lesbar.
final class StudioFlip: @unchecked Sendable {
    static let shared = StudioFlip()
    private let lock = NSLock()
    private var ready: [String: String] = [:]  // „Quelle|1|0“ → Asset

    private func get(_ key: String) -> String? {
        lock.lock()
        defer { lock.unlock() }
        return ready[key].flatMap { AssetSnapshot.shared.get($0) == nil ? nil : $0 }
    }

    private func set(_ key: String, _ id: String) {
        lock.lock()
        ready[key] = id
        lock.unlock()
    }

    /// Für den Befehl (synchron): die vorher gerechnete Fassung
    func derived(_ source: String, _ reverse: Bool, _ mirror: Bool) throws -> String {
        if let id = get(StudioCommands.derivedKey(source, reverse, mirror)) { return id }
        throw StudioError(t("Rückwärts/Spiegeln fehlgeschlagen: Die Datei ließ sich nicht rechnen.",
                            "Reverse/mirror failed: the file could not be computed."))
    }

    /// Vor einem Befehl rechnen, was er braucht: Schalter in den Parametern (auch im Stapel) und, für einen neuen Take,
    /// Clips, die schon rückwärts oder gespiegelt laufen.
    func prepare(_ params: StudioParams, _ p: StudioProject) async throws {
        var wanted: [(String, Bool, Bool)] = []
        func look(_ o: StudioParams) {
            if o.has("reverse") || o.has("mirror"), let id = o.string("id"), let c = p.clips.first(where: { $0.id == id }) {
                wanted.append((c.source, o.has("reverse") ? o.truthy("reverse") : c.isReversed,
                               o.has("mirror") ? o.truthy("mirror") : c.isMirrored))
            }
            for case .object(let step) in o["commands"]?.arrayValue ?? [] { look(step["params"]?.objectValue ?? [:]) }
        }
        look(params)
        for c in p.clips where c.isReversed || c.isMirrored {
            if let take = p.scenes.first(where: { $0.id == c.sceneID })?.take, take != c.source {
                wanted.append((take, c.isReversed, c.isMirrored))
            }
        }
        for (source, reverse, mirror) in wanted where reverse || mirror {
            let key = StudioCommands.derivedKey(source, reverse, mirror)
            if let have = p.extra["derived"]?[key]?.stringValue, AssetSnapshot.shared.get(have) != nil {
                set(key, have)
                continue
            }
            guard get(key) == nil, let record = AssetSnapshot.shared.get(source), AssetStore.media(of: record) == "video" else { continue }
            let out = FileManager.default.temporaryDirectory.appendingPathComponent("flip-\(UUID().uuidString).mp4")
            defer { try? FileManager.default.removeItem(at: out) }
            try await Self.transform(AssetStore.shared.fileURL(record.filename), to: out, reverse: reverse, mirror: mirror)
            // Nebendateien der Quelle gehören nicht dazu (Vorschau, Untertitel, verlustfreie Kopie)
            var meta = record.meta.filter { !["preview", "master", "subtitles", "thumb", "derived", "check"].contains($0.key) }
            meta["derived"] = .object(["from": .string(source), "reverse": .bool(reverse), "mirror": .bool(mirror)])
            meta["studio_project"] = .string(p.id)
            let made = try await AssetStore.shared.addDerived(file: out, from: record, suffix: (reverse ? "rev" : "") + (mirror ? "mir" : ""), meta: meta)
            if let m = try? await StudioMediaProbe.probe(url: AssetStore.shared.fileURL(made.filename)) { StudioMediaCache.shared.set(made.id, m) }
            set(key, made.id)
        }
    }

    // MARK: Rechnen

    private static let chunk = 24  // Bilder je Block beim Rückwärtslesen: 1080p rund 200 MB

    static func transform(_ url: URL, to out: URL, reverse: Bool, mirror: Bool) async throws {
        let asset = AVURLAsset(url: url)
        guard let track = try await asset.loadTracks(withMediaType: .video).first else { throw StudioRender.unreadable(url) }
        let (size, transform, rate, duration) = try await (track.load(.naturalSize), track.load(.preferredTransform),
                                                           track.load(.nominalFrameRate), asset.load(.duration))
        let shown = CGRect(origin: .zero, size: size).applying(transform)
        let width = Int(abs(shown.width).rounded()) / 2 * 2, height = Int(abs(shown.height).rounded()) / 2 * 2
        guard width > 0, height > 0 else { throw StudioRender.unreadable(url) }
        let orientation: CGImagePropertyOrientation
        switch (transform.a, transform.b, transform.c, transform.d) {
        case (0, 1, -1, 0): orientation = .right
        case (0, -1, 1, 0): orientation = .left
        case (-1, 0, 0, -1): orientation = .down
        default: orientation = .up
        }

        // Zeiten aller Bilder einmal lesen: Rückwärts bekommt jedes Bild den Platz seines Gegenstücks
        var times: [CMTime] = []
        do {
            let r = try AVAssetReader(asset: asset)
            let o = AVAssetReaderTrackOutput(track: track, outputSettings: nil)
            r.add(o)
            guard r.startReading() else { throw r.error ?? StudioRender.unreadable(url) }
            while let b = o.copyNextSampleBuffer() {
                if CMSampleBufferGetNumSamples(b) > 0 { times.append(CMSampleBufferGetPresentationTimeStamp(b)) }
            }
        }
        times.sort { $0 < $1 }
        guard let first = times.first, let last = times.last else { throw StudioRender.unreadable(url) }
        let step = times.count > 1 ? CMTimeMultiplyByRatio(last - first, multiplier: 1, divisor: Int32(times.count - 1))
            : CMTime(seconds: 1 / Double(max(1, rate)), preferredTimescale: 600_000)

        let writer = try AVAssetWriter(outputURL: out, fileType: .mp4)
        let pixels = Double(width * height) * Double(rate > 0 ? rate : 24)
        let video = AVAssetWriterInput(mediaType: .video, outputSettings: [
            AVVideoCodecKey: AVVideoCodecType.h264, AVVideoWidthKey: width, AVVideoHeightKey: height,
            AVVideoColorPropertiesKey: [AVVideoColorPrimariesKey: AVVideoColorPrimaries_ITU_R_709_2,
                                        AVVideoTransferFunctionKey: AVVideoTransferFunction_ITU_R_709_2,
                                        AVVideoYCbCrMatrixKey: AVVideoYCbCrMatrix_ITU_R_709_2],
            AVVideoCompressionPropertiesKey: [AVVideoAverageBitRateKey: max(12_000_000, Int(pixels * 0.4)),
                                              AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel]])
        video.expectsMediaDataInRealTime = false
        let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: video, sourcePixelBufferAttributes: [
            kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA,
            kCVPixelBufferWidthKey as String: width, kCVPixelBufferHeightKey as String: height])
        writer.add(video)
        let sound = try await reversedSound(asset, reverse: reverse)
        var audio: AVAssetWriterInput?
        if sound != nil {
            let input = AVAssetWriterInput(mediaType: .audio, outputSettings: [
                AVFormatIDKey: kAudioFormatMPEG4AAC, AVSampleRateKey: 48_000, AVNumberOfChannelsKey: 2, AVEncoderBitRateKey: 256_000])
            input.expectsMediaDataInRealTime = false
            writer.add(input)
            audio = input
        }
        var finished = false
        defer { if !finished { writer.cancelWriting(); try? FileManager.default.removeItem(at: out) } }
        guard writer.startWriting() else { throw writer.error ?? StudioRender.unreadable(url) }
        writer.startSession(atSourceTime: .zero)

        let space = CGColorSpace(name: CGColorSpace.sRGB)!
        let context = CIContext(options: [.workingColorSpace: space, .outputColorSpace: space])
        let frame = CGRect(x: 0, y: 0, width: width, height: height)
        var written = 0, sent = 0

        func ready(_ input: AVAssetWriterInput) throws {
            let started = Date()
            while !input.isReadyForMoreMediaData {
                try Task.checkCancellation()
                if writer.status == .failed { throw writer.error ?? StudioRender.unreadable(url) }
                try sendSound(ahead: true)
                if Date().timeIntervalSince(started) > 20 {
                    throw StudioError(t("Rückwärts/Spiegeln steht seit 20 s.", "Reverse/mirror has been stuck for 20 s."))
                }
                Thread.sleep(forTimeInterval: 0.004)
            }
        }
        /// Ton in Stücken nachschieben, solange der Schreiber ihn nimmt (sonst staut sich das Bild am AAC-Kodierer)
        func sendSound(ahead: Bool) throws {
            guard let audio, let sound else { return }
            while sent < sound[0].count, audio.isReadyForMoreMediaData {
                if ahead == false, Double(sent) / 48_000 > Double(written) * step.seconds + 1 { return }
                let n = min(12_000, sound[0].count - sent)
                guard audio.append(try StudioSound.buffer(sound, from: sent, count: n, rate: 48_000)) else { throw writer.error ?? StudioRender.unreadable(url) }
                sent += n
                if sent == sound[0].count { audio.markAsFinished() }
            }
        }
        func put(_ buffer: CVPixelBuffer) throws {
            var image = CIImage(cvPixelBuffer: buffer).oriented(orientation)
            image = image.transformed(by: CGAffineTransform(translationX: -image.extent.minX, y: -image.extent.minY))
            if mirror { image = image.transformed(by: CGAffineTransform(scaleX: -1, y: 1).translatedBy(x: -CGFloat(width), y: 0)) }
            try sendSound(ahead: false)
            try ready(video)
            var target: CVPixelBuffer?
            guard let pool = adaptor.pixelBufferPool, CVPixelBufferPoolCreatePixelBuffer(nil, pool, &target) == 0, let target else {
                throw StudioError(t("Kein Bildspeicher frei.", "No frame buffer available."))
            }
            context.render(image, to: target, bounds: frame, colorSpace: space)
            // gleicher Abstand wie im Original; das letzte Bild wird das erste
            let at = reverse ? last - times[times.count - 1 - written] : times[written] - first
            guard adaptor.append(target, withPresentationTime: at) else { throw writer.error ?? StudioRender.unreadable(url) }
            written += 1
        }

        /// Bilder `range` (Nummern) dekodieren
        func read(_ range: Range<Int>, _ each: (CVPixelBuffer) throws -> Void) throws {
            let r = try AVAssetReader(asset: asset)
            r.timeRange = CMTimeRange(start: times[range.lowerBound],
                                      end: range.upperBound < times.count ? times[range.upperBound] : last + step + step)
            let o = AVAssetReaderTrackOutput(track: track, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA])
            o.alwaysCopiesSampleData = false
            r.add(o)
            guard r.startReading() else { throw r.error ?? StudioRender.unreadable(url) }
            defer { r.cancelReading() }
            while let b = o.copyNextSampleBuffer() {
                let at = CMSampleBufferGetPresentationTimeStamp(b)
                if at < times[range.lowerBound] || (range.upperBound < times.count && at >= times[range.upperBound]) { continue }
                guard let image = CMSampleBufferGetImageBuffer(b) else { continue }
                try each(image)
            }
            if r.status == .failed { throw r.error ?? StudioRender.unreadable(url) }
        }

        if reverse {
            var end = times.count
            while end > 0 {
                try Task.checkCancellation()
                let start = max(0, end - chunk)
                var held: [CVPixelBuffer] = []
                try read(start..<end) { held.append($0) }
                for buffer in held.reversed() where written < times.count { try autoreleasepool { try put(buffer) } }
                end = start
            }
        } else {
            try read(0..<times.count) { buffer in
                try Task.checkCancellation()
                if written < times.count { try autoreleasepool { try put(buffer) } }
            }
        }
        guard written > 0 else { throw StudioRender.unreadable(url) }
        video.markAsFinished()
        if let audio, let sound {
            while sent < sound[0].count {
                try ready(audio)
                try sendSound(ahead: true)
            }
        }
        writer.endSession(atSourceTime: max(last - first + step, min(duration, last - first + step)))
        await writer.finishWriting()
        guard writer.status == .completed else { throw writer.error ?? StudioRender.unreadable(url) }
        finished = true
    }

    /// Der ganze Ton, bei „Rückwärts“ umgedreht; nil ohne Tonspur
    private static func reversedSound(_ asset: AVURLAsset, reverse: Bool) async throws -> [[Float]]? {
        guard try await asset.loadTracks(withMediaType: .audio).first != nil else { return nil }
        let seconds = try await asset.load(.duration).seconds
        guard seconds.isFinite, seconds > 0 else { return nil }
        var sound = try await StudioRender.readAudio(asset.url, from: 0, to: seconds, speed: 1, length: Int((seconds * 48_000).rounded()), rate: 48_000)
        if reverse { for ch in sound.indices { sound[ch].reverse() } }
        return sound
    }
}
