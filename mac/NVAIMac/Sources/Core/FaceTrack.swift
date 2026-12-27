import AVFoundation
import Accelerate
import CoreGraphics
import CoreImage
import Foundation
import Vision
import simd

/// Gemalte Gesichter durch einen Clip führen („Gesicht nachrechnen“ im Video, wie `server/nvai/face_tools.py`). Jedes gemalte
/// Gesicht gehört zu einem Bild des Clips. Von dort aus wird der Kopf Bild für Bild verfolgt, und jedes Bild nimmt das Gesicht,
/// das am besten passt. Schließt der Clip die Augen, bleiben seine Lider; was vor dem Gesicht liegt (Hand, Tasse, Kragen),
/// bleibt auch. Mund und Blick kommen aus den gemalten Bildern: nur für Clips ohne Sprechen.
enum FaceTrack {
    typealias P2 = SIMD2<Double>
    typealias Px = SIMD4<Float>
    typealias Area = (x: Int, y: Int, w: Int, h: Int)

    /// Verschieben, Drehen, Dehnen: p → m·p + t
    struct Affine: Sendable, Equatable {
        var m = matrix_identity_double2x2
        var t = P2(0, 0)
        func callAsFunction(_ p: P2) -> P2 { m * p + t }
        /// erst diese, dann `next`
        func then(_ next: Affine) -> Affine { Affine(m: next.m * m, t: next.m * t + next.t) }
        func moved(_ d: P2) -> Affine { Affine(m: m, t: t + d) }
        var inverse: Affine { let i = m.inverse; return Affine(m: i, t: -(i * t)) }
        var scale: Double { abs(m.determinant).squareRoot() }
    }

    // MARK: Bilder

    /// Fester Speicher, den mehrere Threads zugleich beschreiben, jeder seine Zeilen
    final class Room<T>: @unchecked Sendable {
        let p: UnsafeMutablePointer<T>
        let count: Int
        init(_ count: Int, _ value: T) {
            self.count = max(1, count)
            p = .allocate(capacity: max(1, count))
            p.initialize(repeating: value, count: max(1, count))
        }
        deinit { p.deinitialize(count: count); p.deallocate() }
        subscript(_ i: Int) -> T {
            get { p[i] }
            set { p[i] = newValue }
        }
    }

    private static func rows(_ n: Int, _ body: @Sendable (Int) -> Void) { DispatchQueue.concurrentPerform(iterations: n, execute: body) }

    /// Bild in RGBA, Zeile für Zeile von oben
    struct Picture: Sendable {
        let w: Int, h: Int
        let px: Room<UInt8>

        init(_ w: Int, _ h: Int, copy from: UnsafePointer<UInt8>) {
            (self.w, self.h, px) = (w, h, Room(w * h * 4, 0))
            px.p.update(from: from, count: w * h * 4)
        }

        init?(_ image: CGImage) {
            let (w, h) = (image.width, image.height)
            (self.w, self.h, px) = (w, h, Room(w * h * 4, 0))
            guard let ctx = CGContext(data: px.p, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4, space: VideoColor.sRGB,
                                      bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
            ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        }

        var cg: CGImage? {
            guard let data = CGDataProvider(data: Data(bytes: px.p, count: w * h * 4) as CFData) else { return nil }
            return CGImage(width: w, height: h, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: w * 4, space: VideoColor.sRGB,
                           bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.noneSkipLast.rawValue), provider: data, decode: nil,
                           shouldInterpolate: true, intent: .defaultIntent)
        }
    }

    @inline(__always) private static func gray(_ q: UnsafePointer<UInt8>) -> UInt8 {
        UInt8((Int32(q[0]) * 4899 + Int32(q[1]) * 9617 + Int32(q[2]) * 1868 + 8192) >> 14)
    }

    private static func mirror(_ i: Int, _ n: Int) -> Int {
        if n == 1 { return 0 }
        var k = i
        while k < 0 || k >= n { k = k < 0 ? -k : 2 * n - 2 - k }
        return k
    }

    /// Fließkommabild mit einem Kanal
    struct Plane: Sendable {
        let w: Int, h: Int
        let v: Room<Float>

        init(_ w: Int, _ h: Int, _ value: Float = 0) { (self.w, self.h, v) = (w, h, Room(w * h, value)) }

        /// Weichzeichnen, der Rand gespiegelt
        func blurred(_ sigma: Double) -> Plane {
            let r = (Int((sigma * 8 + 1).rounded()) | 1) / 2
            var k = (-r ... r).map { Float(exp(-0.5 * pow(Double($0) / sigma, 2))) }
            let sum = k.reduce(0, +)
            for i in k.indices { k[i] /= sum }
            return blurred(kernel: k)
        }

        static let small: [Float] = [0.0625, 0.25, 0.375, 0.25, 0.0625]

        func blurred(kernel k: [Float]) -> Plane {
            let r = k.count / 2, mid = Plane(w, h), out = Plane(w, h), line = Room<Float>(w + 2 * r, 0)
            for y in 0 ..< h {
                let row = v.p + y * w
                (line.p + r).update(from: row, count: w)
                for x in 0 ..< r {
                    line[x] = row[mirror(x - r, w)]
                    line[w + r + x] = row[mirror(w + x, w)]
                }
                vDSP_conv(line.p, 1, k, 1, mid.v.p + y * w, 1, vDSP_Length(w), vDSP_Length(k.count))
            }
            for y in 0 ..< h {
                let row = out.v.p + y * w
                for j in -r ... r {
                    var f = k[j + r]
                    vDSP_vsma(mid.v.p + mirror(y + j, h) * w, 1, &f, row, 1, row, 1, vDSP_Length(w))
                }
            }
            return out
        }

        /// Wert zwischen den Punkten; außerhalb 0
        @inline(__always) func at(_ x: Float, _ y: Float) -> Float {
            guard x > -1, y > -1, x < Float(w), y < Float(h) else { return 0 }
            let fx = floorf(x), fy = floorf(y), ix = Int(fx), iy = Int(fy), ax = x - fx, ay = y - fy
            func q(_ i: Int, _ j: Int) -> Float { i >= 0 && j >= 0 && i < w && j < h ? v.p[j * w + i] : 0 }
            let up = q(ix, iy) * (1 - ax) + q(ix + 1, iy) * ax, low = q(ix, iy + 1) * (1 - ax) + q(ix + 1, iy + 1) * ax
            return up * (1 - ay) + low * ay
        }
    }

    private static let linear: Room<Float> = {
        let out = Room<Float>(256, 0)
        for i in 0 ..< 256 { let c = Float(i) / 255; out[i] = c <= 0.04045 ? c / 12.92 : powf((c + 0.055) / 1.055, 2.4) }
        return out
    }()

    /// Lab in Stufen von 8 Bit: L 0 bis 255, a und b um 128
    @inline(__always) private static func lab(_ q: UnsafePointer<UInt8>, _ lin: UnsafePointer<Float>) -> Px {
        let r = lin[Int(q[0])], g = lin[Int(q[1])], b = lin[Int(q[2])]
        let x = (0.412453 * r + 0.357580 * g + 0.180423 * b) / 0.950456
        let y = 0.212671 * r + 0.715160 * g + 0.072169 * b
        let z = (0.019334 * r + 0.119193 * g + 0.950227 * b) / 1.088754
        func f(_ t: Float) -> Float { t > 0.008856 ? cbrtf(t) : 7.787 * t + 0.137931 }
        let fy = f(y), l: Float = y > 0.008856 ? 116 * fy - 16 : 903.3 * y
        return Px(l * 2.55, 500 * (f(x) - fy) + 128, 200 * (fy - f(z)) + 128, 0)
    }

    @inline(__always) private static func rgb(_ v: Px) -> Px {
        let l = min(255, max(0, v.x)) / 2.55, a = min(255, max(0, v.y)) - 128, b = min(255, max(0, v.z)) - 128
        var y = l / 903.3, fy = 7.787 * y + 0.137931
        if l > 8 { fy = (l + 16) / 116; y = fy * fy * fy }
        func g(_ f: Float) -> Float { f > 0.206893 ? f * f * f : (f - 0.137931) / 7.787 }
        func s(_ c: Float) -> Float {
            let c = min(1, max(0, c))
            return 255 * (c <= 0.0031308 ? 12.92 * c : 1.055 * powf(c, 1 / 2.4) - 0.055)
        }
        let x = g(fy + a / 500) * 0.950456, z = g(fy - b / 200) * 1.088754
        return Px(s(3.240479 * x - 1.537150 * y - 0.498535 * z), s(-0.969256 * x + 1.875991 * y + 0.041556 * z),
                  s(0.055648 * x - 0.204043 * y + 1.057311 * z), 0)
    }

    /// Ausschnitt eines Bilds in Lab, linke obere Ecke bei x0, y0
    struct Tile: Sendable {
        let x0: Int, y0: Int, w: Int, h: Int
        let v: Room<Px>

        /// Was über den Rand des Bilds hinausreicht, wiederholt ihn
        init(_ p: Picture, x0: Int, y0: Int, w: Int, h: Int) {
            (self.x0, self.y0, self.w, self.h, v) = (x0, y0, w, h, Room(w * h, .zero))
            let out = v, lin = linear
            rows(h) { y in
                let row = min(p.h - 1, max(0, y0 + y)) * p.w
                for x in 0 ..< w { out.p[y * w + x] = lab(p.px.p + (row + min(p.w - 1, max(0, x0 + x))) * 4, lin.p) }
            }
        }

        /// leeres Quadrat
        init(side: Int) { (x0, y0, w, h, v) = (0, 0, side, side, Room(side * side, .zero)) }

        @inline(__always) private static func weights(_ t: Float) -> Px {
            let a: Float = -0.75, u = t + 1, s = 1 - t
            let w0 = ((a * u - 5 * a) * u + 8 * a) * u - 4 * a
            let w1 = ((a + 2) * t - (a + 3)) * t * t + 1
            let w2 = ((a + 2) * s - (a + 3)) * s * s + 1
            return Px(w0, w1, w2, 1 - w0 - w1 - w2)
        }

        /// Zwischenwert aus 4 × 4 Punkten, der Rand wiederholt sich
        @inline(__always) func cubic(_ x: Float, _ y: Float) -> Px {
            let fx = floorf(x), fy = floorf(y), ix = Int(fx), iy = Int(fy), wx = Self.weights(x - fx), wy = Self.weights(y - fy)
            var sum = Px.zero
            if ix >= 1, iy >= 1, ix + 2 < w, iy + 2 < h {
                for j in 0 ..< 4 {
                    let r = v.p + (iy + j - 1) * w + ix - 1
                    let row = r[0] * wx.x + r[1] * wx.y + r[2] * wx.z + r[3] * wx.w
                    sum += row * wy[j]
                }
                return sum
            }
            func c(_ i: Int, _ n: Int) -> Int { min(n - 1, max(0, i)) }
            for j in 0 ..< 4 {
                let r = v.p + c(iy + j - 1, h) * w
                let row = r[c(ix - 1, w)] * wx.x + r[c(ix, w)] * wx.y + r[c(ix + 1, w)] * wx.z + r[c(ix + 2, w)] * wx.w
                sum += row * wy[j]
            }
            return sum
        }

        @inline(__always) func linear2(_ x: Float, _ y: Float) -> Px {
            let x = min(Float(w - 1), max(0, x)), y = min(Float(h - 1), max(0, y)), ix = min(w - 2, Int(x)), iy = min(h - 2, Int(y))
            let ax = x - Float(ix), ay = y - Float(iy), r = v.p + iy * w + ix, s = r + w
            let up = r[0] * (1 - ax) + r[1] * ax, low = s[0] * (1 - ax) + s[1] * ax
            return up * (1 - ay) + low * ay
        }
    }

    /// Fläche zeichnen (weiß auf schwarz); Punkte meinen Pixelmitten, Ursprung oben links
    private static func drawn(_ w: Int, _ h: Int, _ body: (CGContext) -> Void) -> Plane {
        let out = Plane(w, h), bytes = Room<UInt8>(w * h, 0)
        guard let ctx = CGContext(data: bytes.p, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w, space: CGColorSpaceCreateDeviceGray(),
                                  bitmapInfo: CGImageAlphaInfo.none.rawValue) else { return out }
        ctx.translateBy(x: 0.5, y: CGFloat(h) - 0.5)
        ctx.scaleBy(x: 1, y: -1)
        ctx.setFillColor(gray: 1, alpha: 1)
        ctx.setStrokeColor(gray: 1, alpha: 1)
        ctx.setLineJoin(.round)
        body(ctx)
        ctx.flush()
        for i in 0 ..< w * h { out.v[i] = Float(bytes[i]) / 255 }
        return out
    }

    private static func outlinePath(_ q: [P2]) -> CGPath {
        let p = CGMutablePath()
        p.addLines(between: q.map { CGPoint(x: $0.x, y: $0.y) })
        p.closeSubpath()
        return p
    }

    // MARK: Gesichter finden

    /// Ein Gesicht mit seinen fünf Punkten: Augen, Nase, Mundwinkel, jeweils zuerst, was im Bild links liegt
    struct Face: Sendable {
        var rect: CGRect
        var marks: [P2]
        /// Umrisse von Augen, Brauen, Nase und Mund, alle Punkte
        var shape: [P2]
        var sure: Double

        /// Quadrat um das Gesicht. Apples Rechteck schwankt von Bild zu Bild gegen den Augenabstand, deshalb zählen beide
        var box: FaceFix.Box {
            let mid = (marks[0] + marks[1]) / 2, d = simd_distance(marks[0], marks[1])
            let side = max(2.6 * d, 1.1 * rect.width), a = (marks[1] - marks[0]) / max(d, 1e-6)
            var down = P2(-a.y, a.x)
            if simd_dot(down, (marks[3] + marks[4]) / 2 - mid) < 0 { down = -down }
            let c = mid + down * 0.11 * side
            return FaceFix.Box(x: c.x - side / 2, y: c.y - side / 2, w: side, h: side)
        }
    }

    /// Gesichter in einem Teil des Bilds (ohne Angabe im ganzen), das größte zuerst
    static func faces(_ image: CGImage, in part: CGRect? = nil) -> [Face] {
        let all = CGRect(x: 0, y: 0, width: image.width, height: image.height), part = (part ?? all).intersection(all).integral
        guard part.width >= 32, part.height >= 32, let cut = part == all ? image : image.cropping(to: part) else { return [] }
        let request = VNDetectFaceLandmarksRequest()
        try? VNImageRequestHandler(cgImage: cut, options: [:]).perform([request])
        var out: [Face] = []
        for o in request.results ?? [] {
            guard let l = o.landmarks, l.confidence >= FaceMeasure.sure else { continue }
            let b = o.boundingBox  // Anteile, Ursprung unten links
            let r = CGRect(x: part.minX + b.minX * part.width, y: part.minY + (1 - b.maxY) * part.height, width: b.width * part.width,
                           height: b.height * part.height)
            func points(_ g: VNFaceLandmarkRegion2D?) -> [P2] {
                (g?.normalizedPoints ?? []).map { P2(Double(r.minX) + Double($0.x) * Double(r.width), Double(r.minY) + (1 - Double($0.y)) * Double(r.height)) }
            }
            func middle(_ q: [P2]) -> P2? { q.isEmpty ? nil : q.reduce(P2(0, 0), +) / Double(q.count) }
            guard let first = middle(points(l.leftEye)), let other = middle(points(l.rightEye)), let nose = middle(points(l.nose)) else { continue }
            let eyes = first.x < other.x ? [first, other] : [other, first], along = eyes[1] - eyes[0]
            let lips = points(l.outerLips).sorted { simd_dot($0, along) < simd_dot($1, along) }
            guard let left = lips.first, let right = lips.last, simd_length(along) >= 10 else { continue }
            // Die Enden der Brauen liegen bei Vision oft schon in den Haaren: höchstens bis knapp hinter das Auge
            let d = simd_length(along), a = along / d
            let brows = [l.leftEyebrow, l.rightEyebrow].flatMap { points($0) }.map { p -> P2 in
                let x = simd_dot(p - eyes[0], a)
                return p + a * (min(1.28 * d, max(-0.28 * d, x)) - x)
            }
            let shape = [l.leftEye, l.rightEye, l.nose, l.outerLips].flatMap { points($0) } + brows
            out.append(Face(rect: r, marks: [eyes[0], eyes[1], nose, left, right], shape: shape, sure: Double(l.confidence)))
        }
        return bySize(out)
    }

    private static func bySize(_ f: [Face]) -> [Face] { f.sorted { $0.rect.width * $0.rect.height > $1.rect.width * $1.rect.height } }

    /// Alle Gesichter. Unter rund 6 % der Bildbreite sieht Vision im ganzen Bild keins, dann wird in Teilen gesucht
    static func find(_ image: CGImage) -> [Face] {
        let whole = faces(image)
        guard whole.isEmpty else { return whole }
        let w = Double(image.width), h = Double(image.height), short = min(w, h)
        for side in [short, short / 2] where side >= 200 {
            func steps(_ n: Double) -> [Double] {
                let k = Int((2 * (n - side) / side).rounded(.up)) + 1
                return k < 2 ? [max(0, (n - side) / 2)] : (0 ..< k).map { (n - side) * Double($0) / Double(k - 1) }
            }
            var found: [Face] = []
            for y in steps(h) {
                for x in steps(w) {
                    for f in faces(image, in: CGRect(x: x, y: y, width: side, height: side)) {
                        let known = found.contains { simd_distance($0.marks[2], f.marks[2]) < 0.5 * Double(max($0.rect.width, f.rect.width)) }
                        if !known { found.append(f) }
                    }
                }
            }
            if !found.isEmpty { return bySize(found) }
        }
        return []
    }

    /// Dasselbe Gesicht noch einmal, in einem Ausschnitt darum gesucht
    static func again(_ image: CGImage, near b: FaceFix.Box) -> Face? {
        let side = b.w * 3
        func away(_ f: Face) -> Double { hypot(f.box.cx - b.cx, f.box.cy - b.cy) }
        return faces(image, in: CGRect(x: b.cx - side / 2, y: b.cy - side / 2, width: side, height: side))
            .filter { away($0) < 0.6 * b.w && (0.6 ... 1.6).contains($0.box.w / b.w) }.min { away($0) < away($1) }
    }

    // MARK: Der Clip

    /// Ein Video Bild für Bild, aufrecht und mit den Werten, die darin stehen
    struct Clip: @unchecked Sendable {
        let asset: AVURLAsset
        let track: AVAssetTrack
        let width: Int, height: Int
        let fps: Double
        private let turn: CGImagePropertyOrientation

        init(_ url: URL) async throws {
            asset = AVURLAsset(url: url)
            guard let first = try await asset.loadTracks(withMediaType: .video).first else {
                throw APIError(422, t("Das Video hat keine Bildspur.", "The video has no video track."))
            }
            track = first
            let (size, turned, rate) = try await first.load(.naturalSize, .preferredTransform, .nominalFrameRate)
            // Handyvideos im Hochformat liegen quer in der Datei, die Drehung steht daneben
            switch (turned.a, turned.b, turned.c, turned.d) {
            case (0, 1, -1, 0): turn = .right
            case (0, -1, 1, 0): turn = .left
            case (-1, 0, 0, -1): turn = .down
            default: turn = .up
            }
            let flat = turn == .up || turn == .down
            (width, height) = (Int(flat ? size.width : size.height), Int(flat ? size.height : size.width))
            fps = rate > 0 ? Double(rate) : 24
        }

        /// `body` bekommt Nummer, Zeit und Bild (RGBA) und sagt, ob es weitergeht. `want` = welche Bilder gebraucht werden
        func each(want: (Int) -> Bool = { _ in true }, _ body: (Int, CMTime, UnsafeMutablePointer<UInt8>) throws -> Bool) throws {
            let reader = try AVAssetReader(asset: asset)
            let output = AVAssetReaderTrackOutput(track: track, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA])
            output.alwaysCopiesSampleData = false
            reader.add(output)
            guard reader.startReading() else { throw reader.error ?? APIError(500, "AVAssetReader") }
            let px = Room<UInt8>(width * height * 4, 0)
            defer { reader.cancelReading() }
            var i = 0, on = true
            while on, let sample = output.copyNextSampleBuffer() {
                try Task.checkCancellation()
                guard let buffer = CMSampleBufferGetImageBuffer(sample) else { continue }
                if want(i) {
                    try autoreleasepool {
                        FaceFix.ci.render(VideoColor.image(buffer).oriented(turn), toBitmap: px.p, rowBytes: width * 4,
                                          bounds: CGRect(x: 0, y: 0, width: width, height: height), format: .RGBA8, colorSpace: VideoColor.sRGB)
                        on = try body(i, CMSampleBufferGetPresentationTimeStamp(sample), px.p)
                    }
                }
                i += 1
            }
            if reader.status == .failed { throw reader.error ?? APIError(500, "AVAssetReader") }
        }

        /// Ein einzelnes Bild (nil hinter dem Ende)
        func picture(_ index: Int) throws -> Picture? {
            var out: Picture?
            try each(want: { $0 >= index }) { _, _, px in
                out = Picture(width, height, copy: px)
                return false
            }
            return out
        }
    }

    /// Der Clip in Graustufen, in einer Datei statt im Speicher: Neben dem Bildmodell ist auf kleinen Macs kein Platz
    final class Grays: @unchecked Sendable {
        let w: Int, h: Int
        private(set) var n = 0
        private var data = Data()

        init(_ clip: Clip) throws {
            (w, h) = (clip.width, clip.height)
            let url = FileManager.default.temporaryDirectory.appendingPathComponent("nvai_gray_\(UUID().uuidString)")
            guard FileManager.default.createFile(atPath: url.path, contents: nil) else {
                throw APIError(500, t("Kein Platz für Zwischendaten.", "No room for temporary data."))
            }
            defer { try? FileManager.default.removeItem(at: url) }  // eingeblendet bleibt sie lesbar, und nichts bleibt liegen
            let file = try FileHandle(forWritingTo: url), size = w * h, line = Room<UInt8>(size, 0)
            var count = 0
            try clip.each { _, _, px in
                for i in 0 ..< size { line.p[i] = gray(px + i * 4) }
                try file.write(contentsOf: Data(bytesNoCopy: line.p, count: size, deallocator: .none))
                count += 1
                return true
            }
            try file.close()
            n = count
            if n > 0 { data = try Data(contentsOf: url, options: .alwaysMapped) }
        }

        func with<T>(_ i: Int, _ body: (UnsafePointer<UInt8>) throws -> T) rethrows -> T {
            try data.withUnsafeBytes { try body($0.bindMemory(to: UInt8.self).baseAddress! + i * w * h) }
        }
    }

    // MARK: Eine gemalte Stelle

    // Wie gut das gemalte Gesicht im Bild noch passt (Übereinstimmung): ab `full` gut; das Original ist so viel wert wie `even`;
    // darunter kommt eine weitere Stelle dazu, wenn die Strecke lang genug ist (`gap` Sekunden)
    static let full = 0.90, even = 0.86, zero = 0.78, gap = 0.35
    /// Höchstens so viele weitere Stellen je Clip, jede ein Lauf des Bildmodells
    static let more = 3
    // Lider zu: beide Augen unter `lidShut` ihrer üblichen Höhe; die Strecke reicht, bis eines wieder `lidOpen` hat
    private static let lidShut = 0.58, lidOpen = 0.80, lidReach = 0.35, lidLower = 0.06, eyeMin = 0.09
    // Offene Augen für das erste Bild
    private static let keyNarrow = 0.70, keyWide = 0.85, keyReach = 3.0
    // Außerhalb von Augen, Nase und Mund kommt das neue Gesicht nur dorthin, wo der Clip dasselbe zeigt (Abstand in Lab)
    private static let apartFrom: Float = 14, apartFull: Float = 30
    private static let outlineMax = 0.14, outlineStiff = 12000.0, outlineWork = 220.0

    final class Place: @unchecked Sendable {
        let index: Int
        let face: FaceFix.Box
        /// Muster fürs Verfolgen und der Bereich, der eingesetzt wird, in Pixeln des Bilds
        let t0: Area, p0: Area
        /// Augen im Muster: Mitten, Abstand, Neigung
        let eyes: (at: [P2], dist: Double, turn: Double)?
        let gray: Plane
        /// gemaltes Gesicht und das des Clips, dazu die Masken: wo es hinkommt, wo die Lider liegen, wo es immer hinkommt
        let fix: Tile, key: Tile, mask: Plane, lids: Plane, always: Plane
        /// Bereich in `p0`, in dem die Maske etwas zeigt
        let used: Area
        /// Felder des Musters mit Augen oder Mund: Die bewegen sich von selbst
        enum Lively: Sendable { case no, eye, mouth }
        let lively: [Lively]
        /// Gesichtspunkte des gemalten Gesichts in `p0`
        let marks: [P2]?
        var warps: [Affine] = [], fit: [Double] = [], shut: [Bool] = [], wide: [Double] = [], misses = 0
        /// je Bild: was vor dem Gesicht liegt (nil = nichts)
        var covers: [Cover?] = []

        init?(index: Int, face f: FaceFix.Box, key: Picture, fixed: Picture) {
            guard key.w == fixed.w, key.h == fixed.h, let keyImage = key.cg, let fixedImage = fixed.cg else { return nil }
            let W = key.w, H = key.h
            func area(_ a: Double, _ b: Double, _ c: Double, _ d: Double) -> Area {
                let x = max(0, Int(f.x + a * f.w)), y = max(0, Int(f.y + b * f.h))
                return (x, y, min(W, Int(f.x + c * f.w)) - x, min(H, Int(f.y + d * f.h)) - y)
            }
            let t0 = area(0.15, 0.12, 0.85, 0.92), p0 = area(-0.35, -0.35, 1.35, 1.35)
            guard t0.w >= 16, t0.h >= 16, p0.w >= 16, p0.h >= 16 else { return nil }
            let g = Plane(t0.w, t0.h)
            for y in 0 ..< t0.h {
                for x in 0 ..< t0.w { g.v[y * t0.w + x] = Float(FaceTrack.gray(key.px.p + ((t0.y + y) * W + t0.x + x) * 4)) }
            }
            let old = again(keyImage, near: f), new = old == nil ? nil : again(fixedImage, near: f)
            let corner = P2(Double(p0.x), Double(p0.y))
            // Liegen beide Umrisse aufeinander, darf die Maske größer und ihr Rand schärfer sein; Augen, Brauen und Mund gehören
            // immer ganz dazu (im Halbprofil liegt ein Auge sonst auf ihrem Rand)
            var wide = 1.0, soft = 0.07, hull: CGPath?
            if let old, let new {
                let core = FaceTrack.core([old, new])
                fix = fitOutline(key, fixed, f, core, p0)
                (wide, soft) = (1.12, 0.05)
                // Beim Blinzeln hebt sich die Braue: Über der gemalten stand sonst die des Clips
                hull = outlinePath(FaceTrack.core([old, new], brows: 0.72).map { $0 - corner })
                marks = new.marks.map { $0 - corner }
            } else {
                fix = Tile(fixed, x0: p0.x, y0: p0.y, w: p0.w, h: p0.h)
                marks = nil
            }
            self.key = Tile(key, x0: p0.x, y0: p0.y, w: p0.w, h: p0.h)
            let mask = drawn(p0.w, p0.h) { ctx in
                let rx = f.w * 0.31 * wide, ry = f.h * 0.40 * wide
                ctx.fillEllipse(in: CGRect(x: f.cx - corner.x - rx, y: f.cy - corner.y - ry, width: 2 * rx, height: 2 * ry))
                guard let hull else { return }
                ctx.addPath(hull)
                ctx.setLineWidth(max(1, f.w * 0.10))  // Rand 0,05 der Gesichtsbreite weiter außen
                ctx.drawPath(using: .fillStroke)
            }.blurred(max(1, f.w * soft))
            // hier immer das neue Gesicht: Augen, Brauen, Nase, Mund; ohne Gesichtspunkte überall
            if let hull {
                always = drawn(p0.w, p0.h) { ctx in ctx.addPath(hull); ctx.fillPath() }.blurred(max(1, f.w * 0.03))
            } else {
                always = Plane(p0.w, p0.h, 1)
            }
            if let old = old?.marks {
                let d = old[1] - old[0], dist = simd_length(d), turn = atan2(d.y, d.x), shift = P2(Double(t0.x), Double(t0.y))
                eyes = ([old[0] - shift, old[1] - shift], dist, turn)
                lids = drawn(p0.w, p0.h) { ctx in
                    for e in old.prefix(2) {
                        ctx.saveGState()
                        ctx.translateBy(x: e.x - corner.x, y: e.y - corner.y)
                        ctx.rotate(by: turn)
                        ctx.fillEllipse(in: CGRect(x: -dist * 0.36, y: -dist * 0.27, width: dist * 0.72, height: dist * 0.54))
                        ctx.restoreGState()
                    }
                }.blurred(max(1, dist * 0.05))
            } else {
                eyes = nil
                lids = Plane(p0.w, p0.h)
            }
            var lively = [Lively](repeating: .no, count: Cover.w * Cover.h)
            if let m = old?.marks {
                let dist = simd_length(m[1] - m[0]), shift = P2(Double(t0.x), Double(t0.y)), size = P2(Double(t0.w) / Double(Cover.w), Double(t0.h) / Double(Cover.h))
                for k in lively.indices {
                    let c = P2(Double(k % Cover.w) + 0.5, Double(k / Cover.w) + 0.5) * size + shift
                    func near(_ q: P2, _ a: Double, _ b: Double) -> Bool { let d = simd_abs(c - q) - size / 2; return d.x < a * dist && d.y < b * dist }
                    lively[k] = near(m[0], 0.30, 0.20) || near(m[1], 0.30, 0.20) ? .eye : near((m[3] + m[4]) / 2, 0.30, 0.10) ? .mouth : .no
                }
            }
            self.lively = lively
            var x0 = p0.w, y0 = p0.h, x1 = 0, y1 = 0
            for y in 0 ..< p0.h {
                for x in 0 ..< p0.w where mask.v[y * p0.w + x] > 0.002 { (x0, y0, x1, y1) = (min(x0, x), min(y0, y), max(x1, x + 1), max(y1, y + 1)) }
            }
            used = (x0, y0, max(0, x1 - x0), max(0, y1 - y0))
            (self.index, face, self.t0, self.p0, gray, self.mask) = (index, f, t0, p0, g, mask)
        }

        var start: Affine { Affine(t: P2(Double(t0.x), Double(t0.y))) }
        /// `p0` → Bild i
        func onto(_ i: Int) -> Affine { Affine(t: P2(Double(p0.x - t0.x), Double(p0.y - t0.y))).then(warps[i]) }
    }

    /// Hülle um alles, was ein Gesicht ausmacht (Augen, Brauen, Nase, Mund), in beiden Bildern, mit etwas Rand; `brows`: so weit reicht
    /// sie mindestens über die Augen, in Augenabständen
    static func core(_ faces: [Face], brows: Double = 0.60) -> [P2] {
        let q = faces.flatMap { f -> [P2] in
            let c = f.shape.reduce(P2(0, 0), +) / Double(f.shape.count), wide = f.marks[1] - f.marks[0], room = 0.09 * simd_length(wide)
            var up = P2(wide.y, -wide.x)
            if simd_dot(up, (f.marks[0] + f.marks[1] - f.marks[3] - f.marks[4]) / 2) < 0 { up = -up }
            return f.shape.map { $0 + ($0 - c) * (room / max(simd_distance($0, c), 1)) } + [
                f.marks[0] - wide * 0.34 + up * brows, f.marks[0] + wide * 0.10 + up * brows,
                f.marks[1] - wide * 0.10 + up * brows, f.marks[1] + wide * 0.34 + up * brows,
            ]
        }
        let s = q.sorted { $0.x != $1.x ? $0.x < $1.x : $0.y < $1.y }
        func half(_ p: [P2]) -> [P2] {
            var out: [P2] = []
            for c in p {
                while out.count > 1 {
                    let u = out[out.count - 1] - out[out.count - 2], v = c - out[out.count - 2]
                    if u.x * v.y - u.y * v.x > 0 { break }
                    out.removeLast()
                }
                out.append(c)
            }
            return Array(out.dropLast())
        }
        return half(s) + half(s.reversed())
    }

    /// Das gemalte Gesicht ist oft ein wenig schmaler oder länger als das im Clip, am Rand der Maske standen dann zwei Kieferkanten
    /// nebeneinander. Rund um den Kopf wird je Winkel der Faktor gesucht, mit dem Kiefer, Wangen, Haaransatz und Hals aufeinander
    /// liegen; er darf sich nur langsam ändern, sonst beulten Wangen und Kinn aus. Augen, Brauen, Nase und Mund bleiben, wie gemalt.
    static func fitOutline(_ key: Picture, _ fixed: Picture, _ f: FaceFix.Box, _ hull: [P2], _ p0: Area) -> Tile {
        let G = outlineWork, s = G / f.w, middle = hull.reduce(P2(0, 0), +) / Double(hull.count)
        let c = middle * 0.5 + P2(f.cx, f.cy) * 0.5, half = Int(f.w * 0.95), x0 = Int(c.x) - half, y0 = Int(c.y) - half
        let side = max(8, Int((Double(2 * half) * s).rounded())), corner = P2(Double(x0), Double(y0)), m = (c - corner) * s
        // Arbeitsgröße: Gesicht 220 px breit, leicht weichgezeichnet
        func work(_ p: Picture) -> Tile {
            let q = Tile(p, x0: x0, y0: y0, w: 2 * half, h: 2 * half), k = Double(2 * half) / Double(side), n = max(1, Int(k.rounded(.up)))
            let parts = (0 ..< 3).map { _ in Plane(side, side) }
            for y in 0 ..< side {
                for x in 0 ..< side {
                    var sum = Px.zero
                    if n == 1 {
                        sum = q.cubic(Float((Double(x) + 0.5) * k - 0.5), Float((Double(y) + 0.5) * k - 0.5))
                    } else {
                        for j in 0 ..< n {
                            let fy = Float((Double(y) + (Double(j) + 0.5) / Double(n)) * k - 0.5)
                            for i in 0 ..< n { sum += q.linear2(Float((Double(x) + (Double(i) + 0.5) / Double(n)) * k - 0.5), fy) }
                        }
                        sum /= Float(n * n)
                    }
                    for l in 0 ..< 3 { parts[l].v[y * side + x] = sum[l] }
                }
            }
            let soft = parts.map { $0.blurred(1.5) }, out = Tile(side: side)
            for i in 0 ..< side * side { out.v[i] = Px(soft[0].v[i], soft[1].v[i], soft[2].v[i], 0) }
            return out
        }
        let shape = outlinePath(hull.map { ($0 - corner) * s }), inside = drawn(side, side) { ctx in ctx.addPath(shape); ctx.fillPath() }
        let a = work(key), b = work(fixed), out = Tile(fixed, x0: p0.x, y0: p0.y, w: p0.w, h: p0.h)
        var light = Px.zero, count = 0
        for i in 0 ..< side * side where inside.v[i] > 0.5 { light += a.v[i] - b.v[i]; count += 1 }
        guard count > 0, count < side * side else { return out }
        // Licht angleichen; Haut hebt sich in den Farben stärker ab als im Licht
        light /= Float(count)
        let weigh = Px(0.6, 1.6, 0.8, 0)
        for i in 0 ..< side * side { b.v[i] = (b.v[i] + light) * weigh; a.v[i] *= weigh }

        let turns = 120, steps = 70, tries = 29
        let dirs = (0 ..< turns).map { i -> P2 in let w = 2 * Double.pi * Double(i) / Double(turns); return P2(cos(w), sin(w)) }
        /// weich machen, im Kreis
        func around(_ v: [Double], _ sigma: Double) -> [Double] {
            let n = Int(sigma * 3), g = (-n ... n).map { exp(-0.5 * pow(Double($0) / sigma, 2)) }, sum = g.reduce(0, +)
            return v.indices.map { i in
                var q = 0.0
                for k in -n ... n { q += v[(i + k + v.count) % v.count] * g[k + n] }
                return q / sum
            }
        }
        let radius = around(dirs.map { d -> Double in
            var last = 0.0
            for k in 0 ..< Int(G * 1.8) {
                let p = m + d * (Double(k) * 0.5)
                if inside.at(Float(p.x), Float(p.y)) > 0.5 { last = Double(k) * 0.5 }
            }
            return last
        }, 2.5)
        let factor = (0 ..< tries).map { 1 - outlineMax + 2 * outlineMax * Double($0) / Double(tries - 1) }
        func smooth(_ v: Double) -> Double { let v = min(1, max(0, v)); return v * v * (3 - 2 * v) }
        var cost = [[Double]](repeating: [Double](repeating: 0, count: tries), count: turns)
        for (i, d) in dirs.enumerated() {
            let far = max(G * (0.62 + 0.10 * min(1, max(0, d.y))) - radius[i], 1)  // unten bis in den Hals
            var weight = 0.0
            for j in 0 ..< steps {
                let more = far * Double(j) / Double(steps - 1), r = radius[i] + more, ramp = smooth(more / (G * 0.08))
                let near = exp(-pow(more / (G * 0.28), 2)), p = m + d * r  // nahe am Gesicht zählt mehr als weit draußen
                let old = a.linear2(Float(p.x), Float(p.y))
                weight += near
                for k in 0 ..< tries {
                    let q = m + d * (r / (1 + (factor[k] - 1) * ramp)), v = simd_abs(old - b.linear2(Float(q.x), Float(q.y)))
                    cost[i][k] += Double(min(60, v.x + v.y + v.z)) * near
                }
            }
            for k in 0 ..< tries { cost[i][k] = cost[i][k] / weight + 14 * abs(factor[k] - 1) }
        }
        // Günstigster Weg um den Kopf: dreimal herum gerechnet, die mittlere Runde ist geschlossen
        var total = cost[0], back = [[Int]](repeating: [Int](repeating: 0, count: tries), count: 3 * turns)
        for i in 1 ..< 3 * turns {
            var next = [Double](repeating: 0, count: tries)
            for k in 0 ..< tries {
                var best = Double.infinity
                for l in 0 ..< tries {
                    let e = factor[k] - factor[l], v = total[l] + outlineStiff * e * e
                    if v < best { best = v; back[i][k] = l }
                }
                next[k] = best + cost[i % turns][k]
            }
            total = next
        }
        var at = 0, way = [Double](repeating: 1, count: 3 * turns)
        for k in 1 ..< tries where total[k] < total[at] { at = k }
        for i in stride(from: 3 * turns - 1, through: 0, by: -1) { way[i] = factor[at]; at = back[i][at] }
        let best = around(Array(way[turns ..< 2 * turns]), 3.5), rim = radius

        // Quelle für die Punkte: der gemalte Bereich, etwas größer als der eingesetzte
        let pad = Int(f.w * 0.2) + 4, src = Tile(fixed, x0: p0.x - pad, y0: p0.y - pad, w: p0.w + 2 * pad, h: p0.h + 2 * pad)
        rows(p0.h) { y in
            func spread(_ v: [Double], _ i: Int, _ f: Double) -> Double { v[i % turns] * (1 - f) + v[(i + 1) % turns] * f }
            func smooth(_ v: Double) -> Double { let v = min(1, max(0, v)); return v * v * (3 - 2 * v) }
            for x in 0 ..< p0.w {
                let d = (P2(Double(p0.x + x), Double(p0.y + y)) - c) * s, dist = simd_length(d) + 1e-6
                let far = min(1, max(0, 3.2 - 2 * dist / (G * 0.62)))  // weit draußen wieder unverändert
                guard far > 0 else { continue }
                var angle = atan2(d.y, d.x)
                if angle < 0 { angle += 2 * .pi }
                let turn = angle / (2 * .pi) * Double(turns), i = Int(turn), part = turn - Double(i)
                let ramp = smooth((dist - spread(rim, i, part)) / (G * 0.08)) * far
                guard ramp > 0 else { continue }
                let p = c + d / (s * (1 + (spread(best, i, part) - 1) * ramp))
                out.v.p[y * p0.w + x] = src.cubic(Float(p.x - Double(src.x0)), Float(p.y - Double(src.y0)))
            }
        }
        return out
    }

    // MARK: Verfolgen

    /// Was vor dem Gesicht liegt (Tasse, Hand, Kragen): Felder des Musters, in denen das Bild etwas anderes zeigt, während der Rest
    /// sehr gut passt. Ein gedrehter Kopf weicht überall ein wenig ab, der zählt nicht
    struct Cover: Sendable, Equatable {
        static let w = 8, h = 9
        var on: [Bool]

        /// 0 bis 1 an einer Stelle des Musters (Anteile seiner Breite und Höhe), weich zwischen den Feldern
        @inline(__always) func at(_ u: Double, _ v: Double) -> Float {
            let x = min(Double(Self.w - 1), max(0, u * Double(Self.w) - 0.5)), y = min(Double(Self.h - 1), max(0, v * Double(Self.h) - 0.5))
            let i = min(Self.w - 2, Int(x)), j = min(Self.h - 2, Int(y)), a = Float(x - Double(i)), b = Float(y - Double(j)), k = j * Self.w + i
            func q(_ k: Int) -> Float { on[k] ? 1 : 0 }
            return (q(k) * (1 - a) + q(k + 1) * a) * (1 - b) + (q(k + Self.w) * (1 - a) + q(k + Self.w + 1) * a) * b
        }

        /// Feld, in dem ein Punkt eines w × h großen Musters liegt
        @inline(__always) func hides(_ x: Int, _ y: Int, _ w: Int, _ h: Int) -> Bool { on[min(Self.h - 1, y * Self.h / h) * Self.w + min(Self.w - 1, x * Self.w / w)] }
    }

    /// Ausschnitt eines Bilds, in dem ein Muster gesucht wird (Enhanced Correlation Coefficient): Verschieben, Drehen, Dehnen und
    /// Scheren, bis Muster und Bild so ähnlich wie möglich sind. Helligkeit und Kontrast spielen keine Rolle
    private struct Search {
        let q: Int, w: Int, h: Int, pw: Int, ph: Int
        let pattern: Room<Float>, part: Room<Px>
        private let shift: P2, origin: P2

        init?(_ p: Place, _ g: Grays, _ index: Int, near start: Affine) {
            // Große Gesichter in halber oder kleinerer Auflösung: genauer wird es sonst nicht, nur langsamer
            q = max(1, Int((Double(p.t0.w) / 220).rounded()))
            (w, h) = (p.t0.w / q, p.t0.h / q)
            let ends = [P2(0, 0), P2(Double(p.t0.w), 0), P2(0, Double(p.t0.h)), P2(Double(p.t0.w), Double(p.t0.h))].map { start($0) }
            guard ends.allSatisfy({ abs($0.x) < 1e5 && abs($0.y) < 1e5 }) else { return nil }
            let room = 0.35 * Double(p.t0.w) * start.scale + 4, x0 = max(0, Int(ends.map(\.x).min()! - room)), y0 = max(0, Int(ends.map(\.y).min()! - room))
            pw = (min(g.w, Int(ends.map(\.x).max()! + room)) - x0) / q
            ph = (min(g.h, Int(ends.map(\.y).max()! + room)) - y0) / q
            guard w > 8, h > 8, pw > 8, ph > 8 else { return nil }
            let (q, w, h, pw, ph) = (q, w, h, pw, ph), raw = Plane(pw, ph), small = Plane(w, h)
            g.with(index) { s in
                for y in 0 ..< ph {
                    for x in 0 ..< pw {
                        var sum = 0
                        for j in 0 ..< q { for i in 0 ..< q { sum += Int(s[(y0 + y * q + j) * g.w + x0 + x * q + i]) } }
                        raw.v[y * pw + x] = Float(sum) / Float(q * q)
                    }
                }
            }
            for y in 0 ..< h {
                for x in 0 ..< w {
                    var sum: Float = 0
                    for j in 0 ..< q { for i in 0 ..< q { sum += p.gray.v[(y * q + j) * p.t0.w + x * q + i] } }
                    small.v[y * w + x] = sum / Float(q * q)
                }
            }
            pattern = small.blurred(kernel: Plane.small).v
            let v = raw.blurred(kernel: Plane.small).v
            part = Room(pw * ph, .zero)  // Wert und beide Ableitungen
            for y in 0 ..< ph {
                let up = mirror(y - 1, ph) * pw, down = mirror(y + 1, ph) * pw, row = y * pw
                for x in 0 ..< pw { part[row + x] = Px(v[row + x], (v[row + mirror(x + 1, pw)] - v[row + mirror(x - 1, pw)]) / 2, (v[down + x] - v[up + x]) / 2, 0) }
            }
            // volle Pixel ↔ kleine: Ihre Mitten liegen um (q − 1)/2 versetzt
            shift = P2(Double(q - 1) / 2, Double(q - 1) / 2)
            origin = P2(Double(x0), Double(y0))
        }

        private func inner(_ a: Affine) -> Affine { Affine(m: a.m, t: (a.m * shift + a.t - shift - origin) / Double(q)) }
        private func outer(_ a: Affine) -> Affine { Affine(m: a.m, t: a.t * Double(q) + shift + origin - a.m * shift) }

        /// Beste Lage, ausgehend von `start`, ohne das Verdeckte. nil = kein Halt
        func solve(_ start: Affine, _ cover: Cover?) -> (fit: Double, warp: Affine)? {
            var shown = pattern, count = w * h
            if let cover {
                shown = Room(w * h, 0)
                for y in 0 ..< h { for x in 0 ..< w { let k = y * w + x; if cover.hides(x, y, w, h) { shown[k] = -1; count -= 1 } else { shown[k] = pattern[k] } } }
            }
            var a = inner(start), rho = -1.0, last = -1e-5, rounds = 0
            func dot(_ a: [Double], _ b: [Double]) -> Double { zip(a, b).reduce(0) { $0 + $1.0 * $1.1 } }
            while rounds < 80, abs(rho - last) >= 1e-5 {
                rounds += 1
                var s = Sums()
                s.add(part.p, pw, ph, shown.p, w, h, a)
                guard s.n > 0.3 * Double(count) else { return nil }
                let mi = s.i / s.n, mt = s.t / s.n, vi = s.ii - s.n * mi * mi, vt = s.tt - s.n * mt * mt, both = s.it - s.n * mi * mt
                guard vi > 1e-3, vt > 1e-3, let solve = Six(s.hessian) else { return nil }
                last = rho
                rho = both / (vi * vt).squareRoot()
                let pi = (0 ..< 6).map { s.ji[$0] - mi * s.j[$0] }, pt = (0 ..< 6).map { s.jt[$0] - mt * s.j[$0] }, zi = solve(pi), zt = solve(pt)
                let down = both - dot(pt, zi)
                guard down > 0 else { return nil }
                let k = (vi - dot(pi, zi)) / down, d = (0 ..< 6).map { k * zt[$0] - zi[$0] }
                a.m.columns.0 += P2(d[0], d[1])
                a.m.columns.1 += P2(d[2], d[3])
                a.t += P2(d[4], d[5])
            }
            return rho.isFinite ? (rho, outer(a)) : nil
        }

        /// Verdecktes bei dieser Lage
        func cover(_ warp: Affine, _ lively: [Place.Lively]) -> Cover? {
            // Bild und Muster an 6 × 6 Punkten je Feld, Helligkeit und Kontrast angeglichen; was stark abweicht, zählt dabei nicht mit
            let a = inner(warp), cols = Cover.w * 6, lines = Cover.h * 6
            var old: [Float] = [], now: [Float] = []
            for y in 0 ..< lines {
                for x in 0 ..< cols {
                    let px = (Double(x) + 0.5) * Double(w) / Double(cols) - 0.5, py = (Double(y) + 0.5) * Double(h) / Double(lines) - 0.5, u = a(P2(px, py))
                    old.append(pattern[min(h - 1, max(0, Int(py.rounded()))) * w + min(w - 1, max(0, Int(px.rounded())))])
                    now.append(part[min(ph - 1, max(0, Int(u.y.rounded()))) * pw + min(pw - 1, max(0, Int(u.x.rounded())))].x)
                }
            }
            var gain: Float = 1, plus: Float = 0, limit = Float.infinity
            for _ in 0 ..< 6 {
                var (n, sx, sy, xx, xy): (Float, Float, Float, Float, Float) = (0, 0, 0, 0, 0), left: [Float] = []
                for i in old.indices {
                    let d = abs(now[i] - gain * old[i] - plus)
                    guard limit == .infinity || d < limit else { continue }
                    (n, sx, sy, xx, xy) = (n + 1, sx + old[i], sy + now[i], xx + old[i] * old[i], xy + old[i] * now[i])
                }
                let bottom = n * xx - sx * sx
                guard n > 50, bottom > 1 else { return nil }
                gain = (n * xy - sx * sy) / bottom
                plus = (sy - gain * sx) / n
                for i in old.indices { let d = abs(now[i] - gain * old[i] - plus); if limit == .infinity || d < limit { left.append(d) } }
                left.sort()
                limit = 3.7 * max(4, left[left.count / 2])
            }
            let mean = old.reduce(0, +) / Float(old.count), spread = gain * (old.reduce(0) { $0 + ($1 - mean) * ($1 - mean) } / Float(old.count)).squareRoot()
            guard gain > 0.2, spread > 2 else { return nil }
            var off = [Float](repeating: 0, count: Cover.w * Cover.h)
            for i in old.indices { let d = now[i] - gain * old[i] - plus; off[i / cols / 6 * Cover.w + i % cols / 6] += d * d / 36 }
            for i in off.indices { off[i] = off[i].squareRoot() / spread }
            // üblicher Unterschied: vorläufig aus dem besseren Drittel, am Ende aus allem, was frei bleibt
            let calm = off.indices.filter { lively[$0] == .no }
            guard calm.count > 20 else { return nil }
            let high = max(0.5, 3 * calm.map { off[$0] }.sorted()[calm.count * 35 / 100])
            // Vom Rand her zusammenhängend. Augen und Mund allein sind keine Verdeckung, sie bewegen sich nur
            func around(_ k: Int, _ corners: Bool) -> [Int] {
                let x = k % Cover.w, y = k / Cover.w
                return ([(-1, 0), (1, 0), (0, -1), (0, 1)] + (corners ? [(-1, -1), (1, -1), (-1, 1), (1, 1)] : [])).compactMap { d in
                    let u = x + d.0, v = y + d.1
                    return u >= 0 && v >= 0 && u < Cover.w && v < Cover.h ? v * Cover.w + u : nil
                }
            }
            var on = [Bool](repeating: false, count: off.count)
            var open = off.indices.filter { off[$0] > high && ($0 % Cover.w == 0 || $0 % Cover.w == Cover.w - 1 || $0 < Cover.w || $0 >= off.count - Cover.w) }
            for k in open { on[k] = true }
            while let k = open.popLast() { for l in around(k, false) where !on[l] && off[l] > high { on[l] = true; open.append(l) } }
            // Ein Auge oder der Mund gehört nur dazu, wenn auch zwei Felder daneben verdeckt sind oder wenn es dort ganz anders aussieht.
            // Gemessen: Blinzeln und Drehen machen am Auge höchstens 1,8 aus, eine Hand darauf 2 bis 3,5
            func other(_ k: Int) -> Bool { off[k] > (lively[k] == .eye ? 2 : 1.2) }
            for k in on.indices where on[k] && lively[k] != .no && !other(k) {
                on[k] = around(k, false).filter { on[$0] && lively[$0] == .no }.count >= 2
            }
            let core = on.indices.filter { on[$0] }
            let quiet = core.filter { lively[$0] == .no }.count
            guard quiet >= 3 || quiet == 2 && core.filter({ lively[$0] != .no && other($0) }).count >= 3 else { return nil }
            for k in core { for l in around(k, true) where off[l] > 0.3 && lively[l] == .no { on[l] = true } }
            let free = calm.filter { !on[$0] }.map { off[$0] }.sorted()
            guard on.filter({ $0 }).count <= off.count * 11 / 20, let usual = free.isEmpty ? nil : free[free.count / 2], usual <= 0.25 else { return nil }
            return Cover(on: on)
        }
    }

    /// Ein Gesicht in einem Bild suchen. Liegt etwas davor, zählt nur, was frei ist
    private static func match(_ p: Place, _ g: Grays, _ index: Int, from start: Affine, before: Cover?) -> (fit: Double, warp: Affine, cover: Cover?)? {
        guard let s = Search(p, g, index, near: start) else { return nil }
        let whole = s.solve(start, nil)
        // Passt das ganze Gesicht, liegt nichts Nennenswertes davor
        if let whole, whole.fit >= 0.92 { return (whole.fit, whole.warp, nil) }
        // Was davor liegt, einmal von dort aus gesehen, einmal vom Nachbarbild aus: Fehlt ein Auge, findet das ganze Muster keinen Halt
        var best: (fit: Double, warp: Affine, cover: Cover?)?
        for from in [whole?.warp, start].compactMap({ $0 }) {
            var warp = from, cover = s.cover(from, p.lively)
            for _ in 0 ..< 2 {
                guard let c = cover, let next = s.solve(warp, c) else { break }
                if next.fit > best?.fit ?? 0 { best = (next.fit, next.warp, c) }
                warp = next.warp
                cover = s.cover(warp, p.lively)
                if cover == c { break }
            }
        }
        if best == nil, let before, whole?.fit ?? 0 < 0.6, let next = s.solve(start, before) { best = (next.fit, next.warp, before) }
        if let best, best.fit >= max(whole?.fit ?? 0, 0.6) + 0.03 { return best }
        return whole.map { ($0.fit, $0.warp, nil) }
    }

    /// Summen eines Durchgangs, Zeile für Zeile. Unbekannte: vier Werte der Matrix (spaltenweise) und die Verschiebung
    private struct Sums {
        var n = 0.0, i = 0.0, t = 0.0, ii = 0.0, tt = 0.0, it = 0.0
        var ji = [Double](repeating: 0, count: 6), jt = [Double](repeating: 0, count: 6), j = [Double](repeating: 0, count: 6)
        /// Produkte der Ableitungen (xx, xy, yy) mal x², xy, x, y², y, 1
        var g = [SIMD3<Double>](repeating: .zero, count: 6)

        mutating func add(_ v: UnsafePointer<Px>, _ pw: Int, _ ph: Int, _ t: UnsafePointer<Float>, _ w: Int, _ h: Int, _ a: Affine) {
            let m00 = Float(a.m.columns.0.x), m10 = Float(a.m.columns.0.y), m01 = Float(a.m.columns.1.x), m11 = Float(a.m.columns.1.y)
            let tx = Float(a.t.x), ty = Float(a.t.y), right = Float(pw - 1), bottom = Float(ph - 1)
            for y in 0 ..< h {
                let fy = Float(y), row = t + y * w
                var g0 = Px.zero, g1 = Px.zero, g2 = Px.zero, p0 = Px.zero, p1 = Px.zero, d0 = Px.zero, d1 = Px.zero, e = Px.zero
                for x in 0 ..< w {
                    let fx = Float(x), u = m00 * fx + m01 * fy + tx, q = m10 * fx + m11 * fy + ty
                    guard u >= 0, q >= 0, u <= right, q <= bottom, row[x] >= 0 else { continue }  // unter 0 = verdeckt
                    let iu = min(pw - 2, Int(u)), iq = min(ph - 2, Int(q)), au = u - Float(iu), aq = q - Float(iq)
                    let r = v + iq * pw + iu, s = r + pw
                    let above = r[0] * (1 - au) + r[1] * au, below = s[0] * (1 - au) + s[1] * au
                    let c = above * (1 - aq) + below * aq, k = row[x]
                    let gg = Px(c.y * c.y, c.y * c.z, c.z * c.z, 1), pp = Px(c.y * c.x, c.z * c.x, c.y * k, c.z * k), dd = Px(c.y, c.z, c.x, k)
                    g0 += gg
                    g1 += gg * fx
                    g2 += gg * (fx * fx)
                    p0 += pp
                    p1 += pp * fx
                    d0 += dd
                    d1 += dd * fx
                    e += Px(c.x * c.x, k * k, c.x * k, 0)
                }
                let yy = Double(y), a0 = Self.three(g0), a1 = Self.three(g1)
                g[0] += Self.three(g2)
                g[1] += a1 * yy
                g[2] += a1
                g[3] += a0 * (yy * yy)
                g[4] += a0 * yy
                g[5] += a0
                n += Double(g0.w)
                i += Double(d0.z)
                self.t += Double(d0.w)
                ii += Double(e.x)
                tt += Double(e.y)
                it += Double(e.z)
                for k in 0 ..< 2 {
                    ji[k] += Double(p1[k]); ji[2 + k] += Double(p0[k]) * yy; ji[4 + k] += Double(p0[k])
                    jt[k] += Double(p1[k + 2]); jt[2 + k] += Double(p0[k + 2]) * yy; jt[4 + k] += Double(p0[k + 2])
                    j[k] += Double(d1[k]); j[2 + k] += Double(d0[k]) * yy; j[4 + k] += Double(d0[k])
                }
            }
        }

        private static func three(_ v: Px) -> SIMD3<Double> { SIMD3(Double(v.x), Double(v.y), Double(v.z)) }

        var hessian: [[Double]] {
            var out = [[Double]](repeating: [Double](repeating: 0, count: 6), count: 6)
            let at = [[0, 1, 2], [1, 3, 4], [2, 4, 5]]
            for r in 0 ..< 3 {
                for c in 0 ..< 3 {
                    let v = g[at[r][c]]
                    out[2 * r][2 * c] = v.x
                    out[2 * r][2 * c + 1] = v.y
                    out[2 * r + 1][2 * c] = v.y
                    out[2 * r + 1][2 * c + 1] = v.z
                }
            }
            return out
        }
    }

    /// Gleichungssystem mit sechs Unbekannten (Cholesky)
    private struct Six {
        private var l = [[Double]](repeating: [Double](repeating: 0, count: 6), count: 6)

        init?(_ a: [[Double]]) {
            for i in 0 ..< 6 {
                for j in 0 ... i {
                    var v = a[i][j]
                    for k in 0 ..< j { v -= l[i][k] * l[j][k] }
                    if i == j {
                        guard v > 1e-10 * max(1, a[i][i]) else { return nil }
                        l[i][i] = v.squareRoot()
                    } else {
                        l[i][j] = v / l[j][j]
                    }
                }
            }
        }

        func callAsFunction(_ b: [Double]) -> [Double] {
            var x = b
            for i in 0 ..< 6 {
                for k in 0 ..< i { x[i] -= l[i][k] * x[k] }
                x[i] /= l[i][i]
            }
            for i in stride(from: 5, through: 0, by: -1) {
                for k in i + 1 ..< 6 { x[i] -= l[k][i] * x[k] }
                x[i] /= l[i][i]
            }
            return x
        }
    }

    /// Grauwerte zwischen den Punkten, der Rand wiederholt sich
    private static func sample(_ s: UnsafePointer<UInt8>, _ W: Int, _ H: Int, _ a: Affine, _ w: Int, _ h: Int) -> Plane {
        let out = Plane(w, h), right = Double(W - 1), bottom = Double(H - 1)
        for y in 0 ..< h {
            for x in 0 ..< w {
                let p = a(P2(Double(x), Double(y))), u = min(right, max(0, p.x)), q = min(bottom, max(0, p.y))
                let iu = min(W - 2, Int(u)), iq = min(H - 2, Int(q)), au = Float(u - Double(iu)), aq = Float(q - Double(iq)), r = s + iq * W + iu
                let up = Float(r[0]) * (1 - au) + Float(r[1]) * au, low = Float(r[W]) * (1 - au) + Float(r[W + 1]) * au
                out.v.p[y * w + x] = up * (1 - aq) + low * aq
            }
        }
        return out
    }

    static func percentile(_ v: [Double], _ p: Double) -> Double {
        let s = v.sorted(), at = p / 100 * Double(s.count - 1), i = min(s.count - 1, Int(at))
        return s[i] + (s[min(s.count - 1, i + 1)] - s[i]) * (at - Double(i))
    }

    /// Höhe des dunklen Teils (Iris, Pupille) in einem Auge, in Augenabständen: offen 0,12 bis 0,16 bei echten, 0,25 bis 0,40 bei
    /// gezeichneten Gesichtern, geschlossen unter 0,08. Dunkel heißt: unter 62 % der Haut direkt unter dem Auge.
    /// `onto` bildet die Koordinaten, in denen `eye` steht, auf das Bild ab
    static func iris(_ s: UnsafePointer<UInt8>, _ W: Int, _ H: Int, _ onto: Affine, eye: P2, turn: Double, dist: Double) -> Double {
        // Ausschnitt gerade gedreht: 0,62 Augenabstände breit, von 0,20 darüber bis 0,28 darunter (die Braue bleibt draußen)
        let side = 64, high = 50, k = 0.62 * dist / Double(side), c = cos(turn) * k, n = sin(turn) * k
        let rot = simd_double2x2(columns: (P2(c, n), P2(-n, c))), at = eye - rot * P2(Double(side) / 2, 0.20 * dist / k)
        let q = sample(s, W, H, Affine(m: rot, t: at).then(onto), side, high).blurred(1)
        var skin: [Double] = []
        for y in high - 7 ..< high { for x in 8 ..< side - 8 { skin.append(Double(q.v[y * side + x])) } }
        let dark = Float(0.62 * percentile(skin, 50))
        let runs = (10 ..< side - 11).map { x -> Double in
            var run = 0, best = 0
            for y in 2 ..< high - 2 { run = q.v[y * side + x] < dark ? run + 1 : 0; best = max(best, run) }
            return Double(best)
        }
        return percentile(runs, 85) / Double(side) * 0.62
    }

    /// Übereinstimmung zweier Graubilder ab `from` (−1 bis 1), unabhängig von Helligkeit und Kontrast, ohne Verdecktes. nil = zu wenig frei
    private static func like(_ a: Plane, _ b: Plane, from: Int, _ cover: Cover?) -> Double? {
        let free = (from ..< a.w * a.h).filter { cover?.hides($0 % a.w, $0 / a.w, a.w, a.h) != true }, n = Double(free.count)
        guard free.count * 4 > a.w * a.h - from else { return nil }
        var ma = 0.0, mb = 0.0, ab = 0.0, aa = 0.0, bb = 0.0
        for i in free { ma += Double(a.v.p[i]); mb += Double(b.v.p[i]) }
        for i in free {
            let u = Double(a.v.p[i]) - ma / n, v = Double(b.v.p[i]) - mb / n
            ab += u * v
            aa += u * u
            bb += v * v
        }
        return ab / max((aa * bb).squareRoot(), 1e-6)
    }

    /// Werte an allen Stellen aus denen an `at`, geradlinig dazwischen
    private static func between(_ n: Int, _ at: [Int], _ v: [Double]) -> [Double] {
        (0 ..< n).map { i in
            guard let r = at.firstIndex(where: { $0 >= i }) else { return v[at[at.count - 1]] }
            if at[r] == i || r == 0 { return v[at[r]] }
            let a = at[r - 1], b = at[r]
            return v[a] + (v[b] - v[a]) * Double(i - a) / Double(b - a)
        }
    }

    /// Je Bild: Lider zu, und wie weit die Augen offen sind (1 = ganz). Kommt etwas vor das Gesicht, fehlen die Augen auch, dann
    /// passt aber die untere Gesichtshälfte nicht mehr: Das gilt nicht als Lid
    static func shut(_ high: [[Double]], _ lower: [Double], key: Int, fps: Double) -> (shut: [Bool], wide: [Double]) {
        let n = high.count, none = [Bool](repeating: false, count: n)
        let a = max(percentile(high.map { $0[0] }, 85), high[key][0]), b = max(percentile(high.map { $0[1] }, 85), high[key][1])
        guard min(a, b) >= eyeMin else { return (none, [Double](repeating: 1, count: n)) }
        let wide = high.map { max($0[0] / a, $0[1] / b) }
        var closed = wide.map { $0 < lidShut }
        let free = closed.indices.filter { !closed[$0] }
        guard !free.isEmpty, free.count < n else { return (none, wide) }
        let usual = between(n, free, lower)
        for i in 0 ..< n where closed[i] { closed[i] = lower[i] >= usual[i] - lidLower }
        var out = closed
        let reach = max(1, Int((lidReach * fps).rounded()))
        for i in 0 ..< n where closed[i] {
            for step in [-1, 1] {
                // Gemessen an dem, wie weit die Augen davor oder danach offen sind: Nach dem Blinzeln bleiben sie oft etwas enger, und
                // die (anders gefärbten) Augen des Clips blieben drei Bilder zu lang stehen
                let level = (1 ... 2 * reach).map { i + step * $0 }.filter { $0 >= 0 && $0 < n }.map { wide[$0] }.max() ?? 1
                let enough = lidOpen * max(0.9, min(1, level))
                var k = i + step
                while k >= 0, k < n, abs(k - i) <= reach, !closed[k], wide[k] < enough { out[k] = true; k += step }
            }
        }
        return (out, wide)
    }

    /// Das Gesicht einer Stelle durch alle Bilder verfolgen, von ihrem Bild nach außen
    static func follow(_ p: Place, _ g: Grays, fps: Double) throws {
        let n = g.n, ki = min(n - 1, p.index)
        var warps = [Affine](repeating: p.start, count: n), fit = [Double](repeating: 0, count: n), covers = [Cover?](repeating: nil, count: n), misses = 0
        func track(_ i: Int, after k: Int?) throws {
            try Task.checkCancellation()
            let from = k.map { warps[$0] } ?? p.start
            warps[i] = from
            if let r = match(p, g, i, from: from, before: k.flatMap { covers[$0] }) {
                fit[i] = r.fit
                if r.fit > 0.6 { warps[i] = r.warp; covers[i] = r.cover; return }
            }
            misses += 1
        }
        try track(ki, after: nil)
        for i in stride(from: ki + 1, to: n, by: 1) { try track(i, after: i - 1) }
        for i in stride(from: ki - 1, through: 0, by: -1) { try track(i, after: i + 1) }
        var closed = [Bool](repeating: false, count: n), wide = [Double](repeating: 1, count: n)
        if let e = p.eyes {
            // Untere Gesichtshälfte des Musters: von knapp unter den Augen bis zum Kinn
            let line = Int(max(e.at[0].y, e.at[1].y) + e.dist * 0.32), cut = max(0, min(line, p.t0.h - 8)) * p.t0.w, low = p.gray.blurred(kernel: Plane.small)
            var high = [[Double]](repeating: [0, 0], count: n), lower = [Double](repeating: 0, count: n)
            for i in 0 ..< n {
                try Task.checkCancellation()
                g.with(i) { s in
                    high[i] = e.at.map { iris(s, g.w, g.h, warps[i], eye: $0, turn: e.turn, dist: e.dist) }
                    lower[i] = like(low, sample(s, g.w, g.h, warps[i], p.t0.w, p.t0.h).blurred(kernel: Plane.small), from: cut, covers[i]) ?? 1
                }
            }
            (closed, wide) = shut(high, lower, key: ki, fps: fps)
        }
        let free = closed.indices.filter { !closed[$0] }
        if free.count < n, !free.isEmpty {
            // Bei geschlossenen Lidern sagt die Übereinstimmung nichts über den Kopf: von den offenen Bildern daneben
            let usual = between(n, free, fit)
            for i in 0 ..< n where closed[i] { fit[i] = max(fit[i], usual[i]) }
        }
        (p.warps, p.fit, p.shut, p.wide, p.covers, p.misses) = (warps, fit, closed, wide, covers, misses)
    }

    // MARK: Welche Stelle wo

    /// Je Bild die Stelle, die dort am besten passt
    private static func best(_ places: [Place]) -> [Int] {
        (0 ..< places[0].fit.count).map { i in
            var k = 0
            for j in places.indices where places[j].fit[i] > places[k].fit[i] { k = j }
            return k
        }
    }

    struct Spot: Sendable { var frame: Int, center: P2, w: Double }

    /// Wo passt keins der Gesichter mehr gut? Bis zu drei Bilder für eine weitere Stelle in der längsten solchen Strecke (Augen offen,
    /// die Mitte zuerst); leer = alles gut genug. `skip`: Bilder, in deren Strecke schon kein Gesicht zu finden war
    static func weakest(_ places: [Place], fps: Double, skip: [Int]) -> (spots: [Spot], weak: Int) {
        let best = best(places), n = best.count, shut = (0 ..< n).map { places[best[$0]].shut[$0] }, bad = (0 ..< n).map { places[best[$0]].fit[$0] < full }
        func count(_ a: Int, _ b: Int) -> Int { (a ... b).filter { bad[$0] && !shut[$0] }.count }
        let weak = count(0, n - 1)
        // Strecken; Blinzeln und Lücken bis 0,2 s trennen nicht
        let join = max(1, Int((0.2 * fps).rounded()))
        var runs: [(a: Int, b: Int)] = [], start: Int?, last = 0
        for i in 0 ... n {
            if i < n, bad[i] || (shut[i] && start != nil) {
                if start == nil { start = i }
                last = i
            } else if let s = start, i == n || i - last > join {
                runs.append((s, last))
                start = nil
            }
        }
        runs = runs.filter { r in !skip.contains { r.a <= $0 && $0 <= r.b } }
        func size(_ r: (a: Int, b: Int)) -> Int { bad[r.a ... r.b].filter { $0 }.count }
        guard let run = runs.max(by: { size($0) < size($1) }), Double(count(run.a, run.b)) >= gap * fps else { return ([], weak) }
        let open = (run.a ... run.b).filter { !shut[$0] && places[best[$0]].wide[$0] >= lidOpen }, clear = open.filter { places[best[$0]].covers[$0] == nil }
        let good = clear.isEmpty ? open : clear
        var out: [Spot] = []
        for share in [0.5, 0.25, 0.75] {
            let want = Double(run.a) + share * Double(run.b - run.a)
            guard let i = good.min(by: { abs(Double($0) - want) < abs(Double($1) - want) }), !out.contains(where: { $0.frame == i }) else { continue }
            let p = places[best[i]], w = p.warps[i]
            out.append(Spot(frame: i, center: w(P2(p.face.cx - Double(p.t0.x), p.face.cy - Double(p.t0.y))), w: p.face.w * w.scale))
        }
        return (out, weak)
    }

    /// Welches Gesicht in welchem Bild (Stellen × Bilder, 0 bis 1; der Rest ist das Original): ganz oder gar nicht, mit kurzen
    /// Übergängen. Lange halb gemischt lagen Lippen und Pupillen doppelt. Der günstigste Weg durch alle Bilder: Ein schlecht
    /// sitzendes Gesicht kostet, das Original so viel wie `even`, jeder Wechsel einmal, im Blinzeln fast nichts
    static func shares(_ places: [Place]) -> [[Double]] {
        let k = places.count, best = best(places), n = best.count, span = full + 0.02 - zero
        func cost(_ j: Int, _ i: Int) -> Double { j == k ? (full + 0.02 - even) / span : min(3, max(0, (full + 0.02 - places[j].fit[i]) / span)) }
        // Ein gemaltes Gesicht gegen das nächste; gegen das Original kostet es mehr: Da ändert sich die Person
        func change(_ a: Int, _ b: Int) -> Double { a == b ? 0 : a == k || b == k ? 2.5 : 1 }
        func least(_ v: [Double]) -> Int { var at = 0; for i in v.indices where v[i] < v[at] { at = i }; return at }
        var total = (0 ... k).map { cost($0, 0) }, back = [[Int]](repeating: [Int](repeating: 0, count: k + 1), count: n)
        for i in stride(from: 1, to: n, by: 1) {
            let ease = places[best[i]].shut[i] ? 0.2 : 1.0
            var next = total
            for j in 0 ... k {
                let via = (0 ... k).map { total[$0] + change($0, j) * ease }, from = least(via)
                back[i][j] = from
                next[j] = via[from] + cost(j, i)
            }
            total = next
        }
        var way = [Int](repeating: least(total), count: n)
        for i in stride(from: n - 1, to: 0, by: -1) { way[i - 1] = back[i][way[i]] }
        return (0 ..< k).map { j in
            (0 ..< n).map { i -> Double in
                // wo das Bild des Clips steht, nichts darüberblenden, das dort keinen Halt hat
                if way[i] == k, places[j].fit[i] < zero { return 0 }
                var sum = 0.0
                for d in -3 ... 3 where way[min(n - 1, max(0, i + d))] == j { sum += 1 }
                return sum / 7
            }
        }
    }

    /// Beim Wechsel zwischen zwei gemalten Gesichtern: je Gesicht die Abbildung, die seine Augen, Nase und Mundwinkel auf die
    /// gemeinsame Zwischenlage bringt. Ohne das lagen drei Bilder lang zwei Münder übereinander
    private static func glide(_ sets: [[P2]?], _ shares: [Double]) -> [Affine] {
        let still = [Affine](repeating: Affine(), count: sets.count), sets = sets.compactMap { $0 }
        guard sets.count == still.count, sets.count > 1 else { return still }
        let sum = max(1e-6, shares.reduce(0, +))
        var goal = [P2](repeating: P2(0, 0), count: sets[0].count)
        for (q, s) in zip(sets, shares) { for i in goal.indices { goal[i] += q[i] * (s / sum) } }
        return sets.map { q -> Affine in
            // kleinste Quadrate um den Schwerpunkt
            let n = Double(q.count), cq = q.reduce(P2(0, 0), +) / n, cg = goal.reduce(P2(0, 0), +) / n
            var a = simd_double2x2(0), b = simd_double2x2(0)
            for (p, g) in zip(q, goal) {
                let u = p - cq, v = g - cg
                a += simd_double2x2(columns: (u * u.x, u * u.y))
                b += simd_double2x2(columns: (v * u.x, v * u.y))
            }
            guard abs(a.determinant) > 1e-6 else { return Affine() }
            let m = b * a.inverse, e = m - matrix_identity_double2x2, c0 = simd_abs(e.columns.0), c1 = simd_abs(e.columns.1)
            guard max(c0.max(), c1.max()) < 0.25 else { return Affine() }
            return Affine(m: m, t: cg - m * cq)
        }
    }

    // MARK: Einsetzen

    /// Die Gesichter eines Bilds einsetzen: Lage aus der Verfolgung, Licht nach der Haut, weicher Rand
    static func insert(_ places: [Place], _ parts: [Double], lid: Double, frame i: Int, _ px: UnsafeMutablePointer<UInt8>, _ W: Int, _ H: Int) {
        var used: [(p: Place, part: Float, to: Affine)] = []
        for (p, part) in zip(places, parts) where part >= 0.004 { used.append((p, Float(part), p.onto(i))) }
        guard !used.isEmpty else { return }
        let maps = glide(used.map { u in u.p.marks?.map { u.to($0) } }, used.map { Double($0.part) })
        // gemeinsamer Bereich
        var low = P2(Double(W), Double(H)), high = P2(0, 0)
        for (u, g) in zip(used, maps) {
            let to = u.to.then(g), r = u.p.used, a = P2(Double(r.x), Double(r.y)), b = P2(Double(r.x + r.w), Double(r.y + r.h))
            for c in [to(a), to(b), to(P2(a.x, b.y)), to(P2(b.x, a.y))] { low = simd_min(low, c); high = simd_max(high, c) }
        }
        guard low.x.isFinite, low.y.isFinite, high.x.isFinite, high.y.isFinite, high.x > 0, high.y > 0, low.x < Double(W), low.y < Double(H) else { return }
        let x0 = max(0, Int(max(0, low.x)) - 8), y0 = max(0, Int(max(0, low.y)) - 8)
        let x1 = min(W, Int(min(Double(W), high.x)) + 9), y1 = min(H, Int(min(Double(H), high.y)) + 9), w = x1 - x0, h = y1 - y0
        guard w >= 8, h >= 8 else { return }
        let now = Room<Px>(w * h, .zero), rest = Room<Float>(w * h, 1), new = Room<Px>(w * h, .zero), lin = linear
        nonisolated(unsafe) let frame = px
        rows(h) { y in
            for x in 0 ..< w { now.p[y * w + x] = lab(frame + ((y0 + y) * W + x0 + x) * 4, lin.p) }
        }
        let corner = P2(Double(-x0), Double(-y0))
        for (u, g) in zip(used, maps) {
            let p = u.p, back = u.to.moved(corner).inverse, glided = u.to.then(g).moved(corner).inverse, right = Float(p.p0.w) - 0.5, bottom = Float(p.p0.h) - 0.5
            let mask = Plane(w, h), lids = Plane(w, h), always = Plane(w, h), hidden = Plane(w, h), face = Room<Px>(w * h, .zero), old = Room<Px>(w * h, .zero)
            let cover = i < p.covers.count ? p.covers[i] : nil, at = P2(Double(p.p0.x - p.t0.x), Double(p.p0.y - p.t0.y)), size0 = P2(Double(p.t0.w), Double(p.t0.h))
            rows(h) { y in
                for x in 0 ..< w {
                    let q = P2(Double(x), Double(y)), a = glided(q), b = back(q), k = y * w + x, ax = Float(a.x), ay = Float(a.y), bx = Float(b.x), by = Float(b.y)
                    if ax > -0.5, ay > -0.5, ax < right, ay < bottom { mask.v.p[k] = p.mask.at(ax, ay) }
                    lids.v.p[k] = p.lids.at(bx, by)
                    always.v.p[k] = p.always.at(ax, ay)
                    face.p[k] = p.fix.cubic(ax, ay)
                    old.p[k] = p.key.cubic(bx, by)
                    if let cover { let c = (b + at) / size0; hidden.v.p[k] = cover.at(c.x, c.y) }
                }
            }
            // Licht nur an der Haut messen: Geschlossene Lider sind heller als offene Augen und hellten das Gesicht auf
            var sum = Px.zero, count: Float = 0
            for k in 0 ..< w * h where mask.v[k] > 0.5 && lids.v[k] < 0.3 && hidden.v[k] < 0.3 { sum += now[k] - old[k]; count += 1 }
            if count > 0 {
                let light = sum / count, size = p.face.w * u.to.scale, far = Plane(w, h)
                for k in 0 ..< w * h { let d = old[k] + light - now[k]; far.v[k] = (d.x * d.x + d.y * d.y + d.z * d.z).squareRoot() }
                let apart = far.blurred(max(1, size * 0.02)), like = Plane(w, h)
                for k in 0 ..< w * h { like.v[k] = 1 - min(1, max(0, (apart.v[k] - apartFrom) / (apartFull - apartFrom))) }
                let same = like.blurred(max(1, size * 0.025))
                for k in 0 ..< w * h { mask.v[k] *= max(same.v[k], always.v[k] * (1 - hidden.v[k])); face[k] += light }
            }
            let part = u.part, shut = Float(lid)
            rows(h) { y in
                for k in y * w ..< (y + 1) * w {
                    let m = mask.v.p[k] * part * (1 - lids.v.p[k] * shut)
                    guard m > 0 else { continue }
                    rest.p[k] -= m
                    new.p[k] += rgb(face.p[k]) * m
                }
            }
        }
        for y in 0 ..< h {
            for x in 0 ..< w {
                let k = y * w + x, r = rest[k]
                guard r < 1 else { continue }
                let q = px + ((y0 + y) * W + x0 + x) * 4, n = new[k]
                for c in 0 ..< 3 { q[c] = UInt8(min(255, max(0, Float(q[c]) * r + n[c] + 0.5))) }
            }
        }
    }

    struct Result: Sendable {
        var frames: Int, width: Int, height: Int, fps: Double
        /// Bilder der gemalten Stellen, Bilder ohne Halt, Bilder mit geschlossenen Lidern, Bilder mit dem Gesicht des Clips
        var keys: [Int], misses: Int, lids: Int, kept: Int
    }

    /// Ton des Clips, unverändert durchgereicht. Der Schreiber verschränkt Bild und Ton und nimmt kein Bild mehr an, solange ihm Ton
    /// fehlt: deshalb immer eine Sekunde voraus, und wartet er trotzdem, gleich den Rest hinterher
    private final class Sound {
        let input: AVAssetWriterInput
        private let reader: AVAssetReader, output: AVAssetReaderTrackOutput
        private var next: CMSampleBuffer?
        private(set) var done = false

        init?(_ clip: Clip, _ track: AVAssetTrack, _ hint: CMFormatDescription?, _ writer: AVAssetWriter) throws {
            input = AVAssetWriterInput(mediaType: .audio, outputSettings: nil, sourceFormatHint: hint)
            input.expectsMediaDataInRealTime = false
            reader = try AVAssetReader(asset: clip.asset)
            output = AVAssetReaderTrackOutput(track: track, outputSettings: nil)
            guard writer.canAdd(input), reader.canAdd(output) else { return nil }
            writer.add(input)
            reader.add(output)
            reader.startReading()
            step()
        }

        private func step() {
            repeat { next = output.copyNextSampleBuffer() } while next.map { CMSampleBufferGetNumSamples($0) == 0 } ?? false
        }

        /// so weit der Schreiber ihn nimmt, höchstens bis `until` Sekunden
        func feed(until: Double = .infinity) {
            while let s = next, input.isReadyForMoreMediaData, CMSampleBufferGetPresentationTimeStamp(s).seconds <= until, input.append(s) { step() }
            if next == nil, !done { input.markAsFinished(); done = true }
        }
    }

    /// Die gemalten Gesichter auf jedes Bild legen und das Video schreiben
    static func render(_ clip: Clip, _ places: [Place], to out: URL, progress: @escaping @Sendable (Double) -> Void) async throws -> Result {
        let best = best(places), n = best.count, parts = shares(places), shut = (0 ..< n).map { places[best[$0]].shut[$0] ? 1.0 : 0 }
        let lid = (0 ..< n).map { i in 0.25 * shut[max(0, i - 1)] + 0.5 * shut[i] + 0.25 * shut[min(n - 1, i + 1)] }
        let W = clip.width, H = clip.height
        try? FileManager.default.removeItem(at: out)
        let writer = try AVAssetWriter(outputURL: out, fileType: .mp4)
        let picture = AVAssetWriterInput(mediaType: .video, outputSettings: [
            AVVideoCodecKey: AVVideoCodecType.h264, AVVideoWidthKey: W, AVVideoHeightKey: H, AVVideoColorPropertiesKey: VideoColor.tags,
            AVVideoCompressionPropertiesKey: [AVVideoAverageBitRateKey: max(8_000_000, W * H * 16)],
        ])
        picture.expectsMediaDataInRealTime = false
        let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: picture, sourcePixelBufferAttributes: [
            kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA, kCVPixelBufferWidthKey as String: W, kCVPixelBufferHeightKey as String: H,
        ])
        writer.add(picture)
        var sound: Sound?
        if let audio = try await clip.asset.loadTracks(withMediaType: .audio).first {
            sound = try Sound(clip, audio, try await audio.load(.formatDescriptions).first, writer)
        }
        /// Warten, bis der Schreiber wieder annimmt; nach 20 s Stillstand eine Meldung statt eines Auftrags, der ewig steht
        func ready(_ input: AVAssetWriterInput) throws {
            let since = Date()
            while !input.isReadyForMoreMediaData {
                try Task.checkCancellation()
                if writer.status != .writing { throw writer.error ?? APIError(500, "AVAssetWriter") }
                if Date().timeIntervalSince(since) > 20 {
                    throw APIError(500, t("Das Video ließ sich nicht schreiben: Seit 20 s wird kein Bild mehr angenommen.",
                                          "Could not write the video: no frame has been accepted for 20 s."))
                }
                sound?.feed()
                usleep(2000)
            }
        }
        guard writer.startWriting() else { throw writer.error ?? APIError(500, "AVAssetWriter") }
        writer.startSession(atSourceTime: .zero)
        var written = 0
        do {
            try clip.each { i, time, px in
                if i < n { insert(places, parts.map { $0[i] }, lid: lid[i], frame: i, px, W, H) }
                guard let pool = adaptor.pixelBufferPool else { throw writer.error ?? APIError(500, "pixelBufferPool") }
                var made: CVPixelBuffer?
                CVPixelBufferPoolCreatePixelBuffer(nil, pool, &made)
                guard let target = made else { throw APIError(500, "CVPixelBuffer") }
                CVPixelBufferLockBaseAddress(target, [])
                var from = vImage_Buffer(data: px, height: vImagePixelCount(H), width: vImagePixelCount(W), rowBytes: W * 4)
                var to = vImage_Buffer(data: CVPixelBufferGetBaseAddress(target), height: vImagePixelCount(H), width: vImagePixelCount(W),
                                       rowBytes: CVPixelBufferGetBytesPerRow(target))
                vImagePermuteChannels_ARGB8888(&from, &to, [2, 1, 0, 3], vImage_Flags(kvImageNoFlags))
                CVPixelBufferUnlockBaseAddress(target, [])
                sound?.feed(until: time.seconds + 1)
                try ready(picture)
                guard adaptor.append(target, withPresentationTime: time) else { throw writer.error ?? APIError(500, "AVAssetWriter") }
                written += 1
                if written % 4 == 0 { progress(Double(written) / Double(max(1, n))) }
                return true
            }
            picture.markAsFinished()
            while let sound, !sound.done {
                sound.feed()
                if !sound.done { try ready(sound.input) }
            }
        } catch {
            writer.cancelWriting()
            try? FileManager.default.removeItem(at: out)
            throw error
        }
        await writer.finishWriting()
        if writer.status != .completed { throw writer.error ?? APIError(500, "AVAssetWriter") }
        progress(1)
        let kept = (0 ..< n).filter { i in parts.reduce(0.0) { $0 + $1[i] } < 0.5 }.count
        return Result(frames: written, width: W, height: H, fps: clip.fps, keys: places.map(\.index), misses: places.reduce(0) { $0 + $1.misses },
                      lids: shut.filter { $0 > 0 }.count, kept: kept)
    }

    // MARK: Das erste Bild

    /// Bild für das erste gemalte Gesicht: das bei `seconds`, außer die Augen sind dort zu und in der Nähe offen. Das Modell öffnet
    /// sie sonst, und die Lage der Augen stimmt nirgends
    static func openFrame(_ clip: Clip, seconds: Double) throws -> Int {
        let step = max(1, Int((clip.fps / 8).rounded())), last = Int(keyReach * clip.fps), want = Int((seconds * clip.fps).rounded())
        var seen: [(i: Int, high: Double, w: Double, side: Double)] = [], before: FaceFix.Box?, count = 0
        let size = clip.width * clip.height, line = Room<UInt8>(size, 0)
        try clip.each(want: { $0 % step == 0 || $0 > last }) { i, _, px in
            guard i <= last else { return false }
            count = i + 1
            guard let image = Picture(clip.width, clip.height, copy: px).cg, let f = before.flatMap({ again(image, near: $0) }) ?? find(image).first else { return true }
            before = f.box
            let d = f.marks[1] - f.marks[0], dist = simd_length(d), turn = atan2(d.y, d.x)
            for k in 0 ..< size { line.p[k] = gray(px + k * 4) }
            let high = f.marks.prefix(2).map { iris(line.p, clip.width, clip.height, Affine(), eye: $0, turn: turn, dist: dist) }.reduce(0, +) / 2
            seen.append((i, high, f.box.w, abs(simd_dot(f.marks[2] - (f.marks[0] + f.marks[1]) / 2, d)) / max(dist * dist, 1)))
            return true
        }
        // Ist dort noch kein Gesicht zu sehen (jemand kommt erst herein), das nächste Bild mit einem
        guard let here = seen.min(by: { abs($0.i - want) < abs($1.i - want) }) else { return min(want, max(0, count - 1)) }
        let usual = abs(here.i - want) > step ? here.i : min(want, max(0, count - 1))
        guard seen.count >= 3 else { return usual }
        let wide = percentile(seen.map(\.high), 90)
        if wide < eyeMin || here.high >= keyNarrow * wide { return usual }
        let good = seen.filter { $0.high >= keyWide * wide && $0.w >= 0.8 * here.w && $0.side <= here.side + 0.10 }
        return good.min { abs($0.i - want) < abs($1.i - want) }?.i ?? usual
    }

    // MARK: Alles zusammen

    /// Der ganze Weg: erstes Gesicht malen, durch den Clip verfolgen, weitere Stellen malen, wo es nicht mehr passt.
    /// `paint` bekommt das Bild, das Gesicht darin und die wievielte Stelle es ist, und gibt das ganze Bild mit neuem Gesicht zurück
    static func places(_ clip: Clip, first: Int, key: Picture, face: FaceFix.Box, following: @Sendable () -> Void,
                       paint: @Sendable (CGImage, FaceFix.Box, Int) async throws -> CGImage) async throws -> [Place] {
        func place(_ i: Int, _ k: Picture, _ f: FaceFix.Box, _ number: Int) async throws -> Place {
            guard let image = k.cg, let fixed = Picture(try await paint(image, f, number)), let p = Place(index: i, face: f, key: k, fixed: fixed) else {
                throw APIError(500, t("Das Gesicht ließ sich nicht einsetzen.", "Could not place the face."))
            }
            return p
        }
        var out = [try await place(first, key, face, 1)]
        following()
        let grays = try Grays(clip)
        guard grays.n > 0 else { throw APIError(422, t("Das Video hat keine Bilder.", "The video has no frames.")) }
        try follow(out[0], grays, fps: clip.fps)
        var before: Int?, lost: [Int] = []
        while out.count <= more {
            let plan = weakest(out, fps: clip.fps, skip: lost)
            // Ohne spürbaren Gewinn ist Schluss
            if let before, Double(plan.weak) > Double(before) - 0.35 * clip.fps { break }
            before = plan.weak
            guard let middle = plan.spots.first else { break }
            var hit: (i: Int, k: Picture, f: FaceFix.Box)?
            for s in plan.spots where hit == nil {
                guard let k = try clip.picture(s.frame), let image = k.cg else { continue }
                if let f = again(image, near: FaceFix.Box(x: s.center.x - s.w / 2, y: s.center.y - s.w / 2, w: s.w, h: s.w)) { hit = (s.frame, k, f.box) }
            }
            guard let hit else {
                lost.append(middle.frame)  // in dieser Strecke findet sich kein Gesicht (abgewandt)
                before = nil
                continue
            }
            let p = try await place(hit.i, hit.k, hit.f, out.count + 1)
            following()
            try follow(p, grays, fps: clip.fps)
            out.append(p)
        }
        return out
    }
}
