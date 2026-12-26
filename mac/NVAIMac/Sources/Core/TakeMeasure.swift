import Accelerate
import AVFoundation
import Vision

/// Ein Video einmal durchmessen (Prüfschritt vor der Auswahl eines Takes): Bewegung in der Mitte und am Rand, stehende Bilder,
/// Größe der Gesichter. Rechenweg und Werte wie `face_tools.check` und `video_tools.seam` unter Windows.
enum TakeMeasure {
    static let version = 3, width = 480, faceEvery = 0.5
    /// px je Bild: Bewegt sich das stärkste Prozent der Bildpunkte so stark, ist der Bildwechsel nicht starr
    static let topMoves = 1.2

    struct Result: Sendable {
        var width = 0, height = 0, fps = 24.0, frames = 0
        var mid = 0.0, rim = 0.0, rimDX = 0.0, rimDY = 0.0, top = 0.0, frozen = 0.0, startStill = 0.0, topStart = 0.0
        var midThirds: [Double] = [], rimThirds: [Double] = [], topThirds: [Double] = []
        /// Gesichter: Messungen, Augenabstand des größten je Fund (Pixel bei 1080 Zeilen), höchste Sicherheit
        var samples = 0, eyes: [Double] = [], sure = 0.0
    }

    struct Seam: Sendable { var frames = 0, carry = 0.0, step: Double?, typical = 0.0, jump = 0.0 }

    enum Failure: Error { case unreadable }

    static func motion(_ url: URL) async throws -> Result {
        let film = try await Film(url)
        var r = Result(width: film.width, height: film.height, fps: film.fps)
        let sh = max(2, Int((Double(film.height) * Double(width) / Double(film.width)).rounded(.toNearestOrEven)))
        let flow = OpticalFlow(width: width, height: sh)
        let step = max(1, Int((film.fps * faceEvery).rounded(.toNearestOrEven)))
        var mids: [Double] = [], rims: [Double] = [], dx: [Double] = [], dy: [Double] = [], all: [Double] = [], tops: [Double] = [], stiff = 0
        try film.each(kCVPixelFormatType_420YpCbCr8BiPlanarFullRange) { i, buffer in
            let gray = film.small(buffer, width, sh, channels: 1)
            if let f = gray.withUnsafeBufferPointer({ flow.next($0.baseAddress!) }) {
                let v = parts(f, width, sh)
                mids.append(v.mid); rims.append(v.rim); dx.append(v.dx); dy.append(v.dy); all.append(v.all); tops.append(v.top)
                if v.all < 0.05 && v.top < topMoves { stiff += 1 }
            }
            guard i % step == 0 else { return true }
            r.samples += 1
            let request = VNDetectFaceLandmarksRequest()
            try? VNImageRequestHandler(cvPixelBuffer: buffer, orientation: film.orientation, options: [:]).perform([request])
            if let best = FaceMeasure.read(request, width: Double(film.width), height: Double(film.height)).first {
                r.eyes.append(best.eyes1080)
                r.sure = max(r.sure, best.sure)
            }
            return true
        }
        let n = rims.count
        guard n > 0 else { throw Failure.unreadable }
        func mean(_ v: ArraySlice<Double>) -> Double { v.reduce(0, +) / Double(max(1, v.count)) }
        func thirds(_ v: [Double]) -> [Double] {
            let k = max(1, n / 3)
            let mid = n - k > k ? v[k..<(n - k)] : v[0..<k]
            return [mean(v[0..<k]), mean(mid), mean(v[(n - k)...])].map { round3($0) }
        }
        func first(_ v: [Double], least: Double) -> Double {
            let level = max(least, 0.4 * median(v))
            return Double(v.firstIndex { $0 >= level } ?? n) / film.fps
        }
        r.frames = n + 1
        (r.mid, r.rim, r.top) = (round3(mean(mids[...])), round3(mean(rims[...])), round3(mean(tops[...])))
        (r.rimDX, r.rimDY, r.frozen) = (round3(mean(dx[...])), round3(mean(dy[...])), round3(Double(stiff) / Double(n)))
        (r.midThirds, r.rimThirds, r.topThirds) = (thirds(mids), thirds(rims), thirds(tops))
        (r.startStill, r.topStart) = ((first(all, least: 0.25) * 100).rounded() / 100, (first(tops, least: 0.6) * 100).rounded() / 100)
        return r
    }

    /// Übergang zweier verketteter Clips: Die ersten `n` Bilder des zweiten sind die letzten `n` des ersten. Sichtbar springt es
    /// erst danach (`step`, Prozent des Tonwertumfangs), `jump` vergleicht das mit der übrigen Bewegung im Clip
    static func seam(_ first: URL, _ second: URL, _ n: Int) async throws -> Seam {
        let n = max(1, n), a = try await frames(first, last: n), b = try await frames(second, last: nil)
        let m = min(a.count, b.count)
        guard m > 0 else { return Seam() }
        func diff(_ x: [UInt8], _ y: [UInt8]) -> Double {
            var sum = 0
            for i in 0..<min(x.count, y.count) { sum += abs(Int(x[i]) - Int(y[i])) }
            return Double(sum) / Double(max(1, x.count)) / 2.55
        }
        var out = Seam(frames: m, carry: ((0..<m).map { diff(a[a.count - m + $0], b[$0]) }.reduce(0, +) / Double(m) * 100).rounded() / 100)
        let steps = b.indices.dropLast().map { diff(b[$0], b[$0 + 1]) }
        if steps.count > n + 2 {
            let typical = median(Array(steps[n...]))
            out.step = (steps[n - 1] * 100).rounded() / 100
            out.typical = (typical * 100).rounded() / 100
            out.jump = (steps[n - 1] / max(typical, 0.25) * 100).rounded() / 100
        }
        return out
    }

    private static func frames(_ url: URL, last: Int?) async throws -> [[UInt8]] {
        let film = try await Film(url)
        var out: [[UInt8]] = []
        try film.each(kCVPixelFormatType_32BGRA) { _, buffer in
            let v = film.small(buffer, 96, 54, channels: 4, soft: true)
            var colors: [UInt8] = []
            for i in v.indices where i % 4 != 3 { colors.append(UInt8(v[i])) }
            out.append(colors)
            if let last, out.count > last { out.removeFirst() }
            return true
        }
        return out
    }

    private static func round3(_ v: Double) -> Double { (v * 1000).rounded() / 1000 }

    private static func median(_ v: [Double]) -> Double {
        let s = v.sorted(), n = s.count
        return n == 0 ? 0 : n % 2 == 1 ? s[n / 2] : (s[n / 2 - 1] + s[n / 2]) / 2
    }

    /// Fluss eines Bildwechsels auswerten: mittlere Hälfte (meist das Motiv), Rand (Hintergrund), ganzes Bild, stärkstes Prozent
    private static func parts(_ f: [Float], _ w: Int, _ h: Int) -> (mid: Double, rim: Double, dx: Double, dy: Double, all: Double, top: Double) {
        var size = [Float](repeating: 0, count: w * h), mid = 0.0, rim = 0.0, dx = 0.0, dy = 0.0, inside = 0
        let (y0, y1, x0, x1) = (h / 4, 3 * h / 4, w / 4, 3 * w / 4)
        for y in 0..<h {
            for x in 0..<w {
                let i = y * w + x, u = f[i * 2], v = f[i * 2 + 1], s = (u * u + v * v).squareRoot()
                size[i] = s
                if y >= y0 && y < y1 && x >= x0 && x < x1 { mid += Double(s); inside += 1 } else { rim += Double(s); dx += Double(u); dy += Double(v) }
            }
        }
        let n = w * h, outside = Double(max(1, n - inside)), all = (mid + rim) / Double(n)
        vDSP_vsort(&size, vDSP_Length(n), 1)
        let at = 0.99 * Double(n - 1), low = Int(at), high = min(n - 1, low + 1)
        let top = Double(size[low]) + (Double(size[high]) - Double(size[low])) * (at - Double(low))
        return (mid / Double(max(1, inside)), rim / outside, dx / outside, dy / outside, all, top)
    }

    /// Ein Video zum Durchlesen, aufrecht
    private final class Film {
        let asset: AVURLAsset, track: AVAssetTrack, fps: Double, width: Int, height: Int, orientation: CGImagePropertyOrientation

        init(_ url: URL) async throws {
            asset = AVURLAsset(url: url)
            guard let t = try await asset.loadTracks(withMediaType: .video).first else { throw Failure.unreadable }
            track = t
            let (size, turn, rate) = try await t.load(.naturalSize, .preferredTransform, .nominalFrameRate)
            fps = abs(Double(rate) - Double(rate).rounded()) < 0.01 ? max(1, Double(rate).rounded()) : max(1, Double(rate))
            orientation = turn.b > 0.5 ? .right : turn.b < -0.5 ? .left : turn.a < -0.5 ? .down : .up
            let on = orientation == .right || orientation == .left
            (width, height) = (Int(on ? size.height : size.width), Int(on ? size.width : size.height))
            guard width > 1, height > 1 else { throw Failure.unreadable }
        }

        func each(_ format: OSType, _ body: (Int, CVPixelBuffer) throws -> Bool) throws {
            let reader = try AVAssetReader(asset: asset)
            let output = AVAssetReaderTrackOutput(track: track, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: format])
            output.alwaysCopiesSampleData = false
            guard reader.canAdd(output) else { throw Failure.unreadable }
            reader.add(output)
            guard reader.startReading() else { throw reader.error ?? Failure.unreadable }
            defer { reader.cancelReading() }
            var i = 0
            while true {
                try Task.checkCancellation()
                let more = try autoreleasepool { () -> Bool in
                    guard let sample = output.copyNextSampleBuffer() else { return false }
                    guard let buffer = CMSampleBufferGetImageBuffer(sample) else { return true }
                    defer { i += 1 }
                    return try body(i, buffer)
                }
                if !more { break }
            }
            if reader.status == .failed { throw reader.error ?? Failure.unreadable }
        }

        /// Bild (Helligkeit oder BGRA) verkleinern und aufrecht stellen: flächentreu, gerundet wie OpenCV; `soft` weicher, wie ffmpegs
        /// bilineares Verkleinern (jeder Zielpunkt mittelt über seine Nachbarn mit)
        func small(_ buffer: CVPixelBuffer, _ w: Int, _ h: Int, channels: Int, soft: Bool = false) -> [Float] {
            CVPixelBufferLockBaseAddress(buffer, .readOnly)
            defer { CVPixelBufferUnlockBaseAddress(buffer, .readOnly) }
            let planar = CVPixelBufferIsPlanar(buffer)
            let sw = planar ? CVPixelBufferGetWidthOfPlane(buffer, 0) : CVPixelBufferGetWidth(buffer)
            let sh = planar ? CVPixelBufferGetHeightOfPlane(buffer, 0) : CVPixelBufferGetHeight(buffer)
            let stride = planar ? CVPixelBufferGetBytesPerRowOfPlane(buffer, 0) : CVPixelBufferGetBytesPerRow(buffer)
            guard let base = planar ? CVPixelBufferGetBaseAddressOfPlane(buffer, 0) : CVPixelBufferGetBaseAddress(buffer) else {
                return [Float](repeating: 0, count: w * h * channels)
            }
            let turned = orientation == .right || orientation == .left
            let raw = Self.area(base.assumingMemoryBound(to: UInt8.self), sw, sh, stride, channels, turned ? h : w, turned ? w : h, soft)
            if orientation == .up { return raw }
            var out = [Float](repeating: 0, count: w * h * channels)
            let rw = turned ? h : w, rh = turned ? w : h
            for y in 0..<h {
                for x in 0..<w {
                    let (u, v) = orientation == .down ? (w - 1 - x, h - 1 - y) : orientation == .right ? (y, rh - 1 - x) : (rw - 1 - y, x)
                    for c in 0..<channels { out[(y * w + x) * channels + c] = raw[(v * rw + u) * channels + c] }
                }
            }
            return out
        }

        private static func area(_ src: UnsafePointer<UInt8>, _ sw: Int, _ sh: Int, _ stride: Int, _ ch: Int, _ dw: Int, _ dh: Int, _ soft: Bool) -> [Float] {
            func spans(_ from: Int, _ to: Int) -> [(Int, [Float])] {
                let s = Double(from) / Double(to)
                return (0..<to).map { i in
                    if soft {
                        let c = (Double(i) + 0.5) * s, p = max(0, Int(c - s)), q = min(from, Int(ceil(c + s)))
                        let raw = (p..<q).map { max(0, 1 - abs(Double($0) + 0.5 - c) / s) }, sum = raw.reduce(0, +)
                        return (p, raw.map { Float($0 / sum) })
                    }
                    let a = Double(i) * s, b = min(Double(from), a + s), p = Int(a), q = min(from, Int(ceil(b - 1e-9)))
                    return (p, (p..<max(p + 1, q)).map { k in Float((min(b, Double(k + 1)) - max(a, Double(k))) / (b - a)) })
                }
            }
            let xs = spans(sw, dw), ys = spans(sh, dh)
            var line = [Float](repeating: 0, count: sw * ch), out = [Float](repeating: 0, count: dw * dh * ch)
            line.withUnsafeMutableBufferPointer { line in
                out.withUnsafeMutableBufferPointer { out in
                    for (y, v) in ys.enumerated() {
                        // erst die Zeilen zusammen, dann die Spalten
                        vDSP_vclr(line.baseAddress!, 1, vDSP_Length(sw * ch))
                        for (k, weight) in v.1.enumerated() {
                            let s = src + (v.0 + k) * stride
                            for x in 0..<(sw * ch) { line[x] += Float(s[x]) * weight }
                        }
                        for (x, u) in xs.enumerated() {
                            for c in 0..<ch {
                                var sum: Float = 0
                                for (k, weight) in u.1.enumerated() { sum += line[(u.0 + k) * ch + c] * weight }
                                out[(y * dw + x) * ch + c] = sum.rounded(.toNearestOrEven)
                            }
                        }
                    }
                }
            }
            return out
        }
    }
}
