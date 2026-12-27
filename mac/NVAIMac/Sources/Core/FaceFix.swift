import AVFoundation
import CoreGraphics
import CoreImage
import Foundation
import simd
import Vision

/// Auftrag „Gesicht nachrechnen“ (seit 1.1.0, wie `face_fix` unter Windows): das Gesicht einer Person in einem Bild
/// oder Video aus einem Originalfoto neu malen lassen (FLUX.2 Klein), im Video auf jedes Bild gelegt.
struct FaceFixJobRequest: Sendable {
    var assetID: String
    var referenceAssetID: String
    var modelID: String
    var seed: UInt64?
    /// Welches Gesicht im Bild, von links gezählt (0 = ganz links); nil = das größte
    var left: Int?
    var params: JSONValue
    var lang: Lang = Lang.current

    static func parse(_ json: JSONValue?) throws -> FaceFixJobRequest {
        guard let asset = json?["asset_id"]?.stringValue, !asset.isEmpty else {
            throw APIError(422, t("asset_id fehlt.", "asset_id is missing."))
        }
        guard let ref = json?["reference_asset_id"]?.stringValue, !ref.isEmpty else {
            throw APIError(422, t("Als Vorlage ein Foto der Person wählen (reference_asset_id).",
                                  "Choose a photo of the person as the reference (reference_asset_id)."))
        }
        let fallback = ModelCatalog.status(ModelCatalog.recommended).installed ? ModelCatalog.recommended.id
            : (Models.expansionModel?.id ?? ModelCatalog.recommended.id)
        let model = json?["model_id"]?.stringValue.flatMap { $0.isEmpty ? nil : $0 } ?? fallback
        var seed: UInt64?
        if let s = json?["seed"]?.doubleValue, s >= 0 { seed = UInt64(s) }
        let left = json?["face_from_left"]?.intValue
        guard (0 ... 19).contains(left ?? 0) else {
            throw APIError(422, t("face_from_left zählt die Gesichter von links, 0 ist ganz links.", "face_from_left counts the faces from the left; 0 is the leftmost."))
        }
        return FaceFixJobRequest(assetID: asset, referenceAssetID: ref, modelID: model, seed: seed, left: left,
                                 params: json ?? .object([:]))
    }
}

/// Bildverarbeitung für „Gesicht nachrechnen“, wie `server/nvai/face_tools.py` unter Windows: Gesicht finden (hier Apple
/// Vision statt OpenCV), Kopfausschnitt (2,4 × Gesichtsbreite) mit weichgezeichneten Gesichtszügen fürs Modell (so kommt
/// das Gesicht aus dem Foto und nicht aus dem Bild), Ergebnis ausgerichtet mit weicher Ellipse zurück. Den Weg durchs
/// Video macht `FaceTrack`. Der Mund kommt aus dem gemalten Bild: nur für Clips ohne Sprechen; Blinzeln bleibt.
enum FaceFix {
    struct Box: Sendable {
        var x, y, w, h: Double   // Pixel, Ursprung oben links
        var cx: Double { x + w / 2 }
        var cy: Double { y + h / 2 }
        var json: JSONValue {
            .object(["x": .int(Int(x.rounded())), "y": .int(Int(y.rounded())), "w": .int(Int(w.rounded())),
                     "h": .int(Int(h.rounded()))])
        }
    }

    struct Crop: Sendable { var x: Int, y: Int, side: Int }

    /// Wie `face_fix.PROMPT` unter Windows. Kein „beard“: Damit bekam eine Frau einen Bart und männliche Züge
    /// (FLUX.2 Klein am M1, 2 von 2); Alter und Geschlecht kommen aus dem Foto.
    static let prompt = "Edit the first image, a close-up of a person's head. Replace the face with the face of the "
        + "person in the second image, so that it is clearly the same person, with the same age and the same gender as "
        + "in the second image: exactly their face shape, forehead, cheeks, jaw, eyes, eyebrows, nose, mouth and skin. "
        + "From the first image keep "
        + "only the headgear, the hair outline, the clothing, the head position, size and angle, the light, the colors "
        + "and the background. Both eyes are clear and natural, the same size, with the pupils centered, looking in "
        + "the same direction as in the first image. The same expression as in the first image, the mouth as in the "
        + "first image. Photorealistic, natural skin texture."

    /// Gezeichnet oder animiert? Bild einer Charakterkarte mit so einem Stil, sonst ein Prompt, der so anfängt (der Stil steht vorn)
    static func isDrawn(_ id: String?) -> Bool {
        guard let a = id.flatMap({ AssetSnapshot.shared.get($0) }) else { return false }
        if a.meta["cast"]?["drawn"]?.boolValue == true { return true }
        let lead = String(a.prompt.prefix(200))
        return Rx.cached(#"\b(3d[- ]anim|animated|animation|cartoon|anime|illustrat|painting|painted|watercolou?r|clay|stop[- ]motion"#
            + #"|comic|puppet|paper[- ]cut|pixel art|low[- ]poly|cel[- ]shad)"#).found(lead) && !Rx.cached(#"\bphoto"#).found(lead)
    }

    /// Gezeichnete oder animierte Figur (Karte mit Stil oder LoRA): „Photorealistic“ machte aus ihr einen Menschen, „lines“ und „drawn“
    /// (so der Satz für FLUX 3 unter Windows) bei FLUX.2 Klein aus einem 3D-Trickfilm eine blasse Zeichnung mit Umrisslinien
    static func prompt(drawn: Bool) -> String {
        guard drawn else { return prompt }
        return prompt.replacingOccurrences(of: "Photorealistic, natural skin texture.",
                                           with: "Keep the art style of the first image unchanged: the same rendering, soft shading, materials, skin color and "
                                               + "light. The new face looks like a part of the first image.")
    }

    /// Ausschnittgröße für FLUX.2 Klein: 768 auf Macs bis 16 GB, sonst 1024 (wie unter Windows).
    static var side: Int { SystemInfo.memoryGB <= 16 ? 768 : 1024 }
    static let keySeconds = 0.5

    static let ci = CIContext(options: [.cacheIntermediates: false])

    // MARK: Gesichter

    /// Das gemeinte Gesicht: von links gezählt, sonst das größte
    static func pick(_ faces: [Box], left: Int?) -> Box? {
        guard let left, !faces.isEmpty else { return faces.first }
        return faces.sorted { $0.cx < $1.cx }[min(left, faces.count - 1)]
    }

    /// Gesichter (Apple Vision), größtes zuerst, als Quadrat um das Gesicht. Ohne erkannte Gesichtspunkte (Profil) nach dem Rechteck
    static func detect(_ image: CGImage) -> [Box] {
        let faces = FaceTrack.find(image).map(\.box)
        guard faces.isEmpty else { return faces }
        let request = VNDetectFaceRectanglesRequest(), width = Double(image.width), height = Double(image.height)
        try? VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
        return (request.results ?? []).map { o in
            let r = o.boundingBox, side = 1.1 * r.width * width  // Anteile, Ursprung unten links
            return Box(x: r.midX * width - side / 2, y: (1 - r.midY) * height - side / 2, w: side, h: side)
        }.sorted { $0.w > $1.w }
    }

    /// Quadratischer Kopfausschnitt: 2,4 × Gesichtsbreite, knapp unter der Gesichtsmitte, im Bild gehalten
    static func cropBox(_ f: Box, width: Int, height: Int) -> Crop {
        let side = max(16, min(min(width, height), Int((f.w * 2.4).rounded())))
        let x = max(0, min(width - side, Int((f.cx - Double(side) / 2).rounded())))
        let y = max(0, min(height - side, Int((f.y + f.h * 0.55 - Double(side) / 2).rounded())))
        return Crop(x: x, y: y, side: side)
    }

    // MARK: Zeichnen

    static func context(_ width: Int, _ height: Int) -> CGContext? {
        CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                  space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
    }

    static func blur(_ image: CGImage, radius: Double) -> CGImage? {
        let input = CIImage(cgImage: image)
        let out = input.clampedToExtent().applyingGaussianBlur(sigma: max(0.5, radius)).cropped(to: input.extent)
        return ci.createCGImage(out, from: input.extent)
    }

    /// Weiche Ellipsenmaske (Graustufen, weiß innen) in Koordinaten oben links.
    static func ellipseMask(width: Int, height: Int, cx: Double, cy: Double, rx: Double, ry: Double,
                            feather: Double) -> CGImage? {
        guard let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                  space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue) else {
            return nil
        }
        ctx.setFillColor(gray: 0, alpha: 1)
        ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
        ctx.setFillColor(gray: 1, alpha: 1)
        ctx.fillEllipse(in: CGRect(x: cx - rx, y: Double(height) - cy - ry, width: 2 * rx, height: 2 * ry))
        guard let hard = ctx.makeImage() else { return nil }
        let input = CIImage(cgImage: hard)
        let soft = input.clampedToExtent().applyingGaussianBlur(sigma: max(0.5, feather)).cropped(to: input.extent)
        return ci.createCGImage(soft, from: input.extent, format: .L8, colorSpace: CGColorSpaceCreateDeviceGray())
    }

    /// `top` mit weicher Maske auf `base` in `rect` (Pixel, oben links); außerhalb bleibt `base` pixelgleich.
    static func paste(_ top: CGImage, mask: CGImage, onto base: CGImage, rect: CGRect) -> CGImage? {
        let width = base.width, height = base.height
        guard let ctx = context(width, height) else { return nil }
        ctx.draw(base, in: CGRect(x: 0, y: 0, width: width, height: height))
        let r = CGRect(x: rect.minX, y: Double(height) - rect.maxY, width: rect.width, height: rect.height)
        ctx.saveGState()
        ctx.interpolationQuality = .high
        ctx.clip(to: r, mask: mask)
        ctx.draw(top, in: r)
        ctx.restoreGState()
        return ctx.makeImage()
    }

    static func cropped(_ image: CGImage, _ c: Crop, to size: Int) -> CGImage? {
        guard let part = image.cropping(to: CGRect(x: c.x, y: c.y, width: c.side, height: c.side)) else { return nil }
        return ImageFiles.resized(part, width: size, height: size)
    }

    // MARK: Bild

    /// Kopfausschnitt auf `size` px und eine Fassung mit weichgezeichneten Gesichtszügen (Ellipse 0,36 × 0,42 der
    /// Gesichtsbox, Unschärfe 10 % der Breite), wie `face_tools.prepare`.
    static func prepare(_ image: CGImage, face: Box, size: Int) -> (crop: CGImage, soft: CGImage, box: Crop)? {
        let b = cropBox(face, width: image.width, height: image.height)
        guard let crop = cropped(image, b, to: size) else { return nil }
        let sc = Double(size) / Double(b.side)
        let cx = (face.cx - Double(b.x)) * sc, cy = (face.cy - Double(b.y)) * sc
        guard let mask = ellipseMask(width: size, height: size, cx: cx, cy: cy, rx: face.w * 0.36 * sc,
                                     ry: face.h * 0.42 * sc, feather: face.w * 0.08 * sc),
              let blurred = blur(crop, radius: face.w * 0.10 * sc),
              let soft = paste(blurred, mask: mask, onto: crop, rect: CGRect(x: 0, y: 0, width: size, height: size)) else {
            return nil
        }
        return (crop, soft, b)
    }

    /// FLUX-Ergebnis aufs Original: an den Ausschnitt ausgerichtet, weiche Ellipse 0,62 × 0,80 der Gesichtsbox um (Mitte,
    /// 62 % Höhe), Weichzeichnung 7 % der Breite; außerhalb pixelgleich. Ausgerichtet wird an den Gesichtspunkten, der
    /// Vergleich über den ganzen Ausschnitt (`RestoreTools.align`) ist der Rückfall: Er verlor den Kopf, wenn das Modell Haare
    /// und Hintergrund anders malte, und die Augen lagen doppelt.
    static func composite(_ original: CGImage, result: CGImage, crop: CGImage, face: Box, box: Crop) -> (CGImage, JSONValue)? {
        let size = crop.width, sc = Double(size) / Double(box.side), result = ImageFiles.resized(result, width: size, height: size)
        let there = Box(x: (face.x - Double(box.x)) * sc, y: (face.y - Double(box.y)) * sc, w: face.w * sc, h: face.h * sc)
        let (aligned, info) = byMarks(result, to: crop, near: there) ?? { let (i, a) = RestoreTools.align(result, to: crop); return (i, a.json) }()
        let cx = (face.cx - Double(box.x)) * sc, cy = (face.y + face.h * 0.62 - Double(box.y)) * sc
        guard let mask = ellipseMask(width: size, height: size, cx: cx, cy: cy, rx: face.w * 0.62 * sc,
                                     ry: face.h * 0.80 * sc, feather: max(2, face.w * 0.07 * sc)),
              let out = paste(aligned, mask: mask, onto: original,
                              rect: CGRect(x: box.x, y: box.y, width: box.side, height: box.side)) else { return nil }
        return (out, info)
    }

    /// Das Ergebnis so verschieben, drehen und dehnen, dass Augen, Nase und Mundwinkel auf denen des Ausschnitts sitzen. nil, wenn
    /// die Punkte nicht zusammenpassen: Das Modell hält Lage und Größe des Kopfes, weit darüber hinaus waren sie falsch erkannt
    private static func byMarks(_ result: CGImage, to crop: CGImage, near face: Box) -> (CGImage, JSONValue)? {
        let size = crop.width, side = Double(size)
        guard let new = FaceTrack.again(result, near: face)?.marks, let old = FaceTrack.again(crop, near: face)?.marks, let a = similar(new, old) else { return nil }
        let err = zip(new, old).map { simd_distance(a($0), $1) }.reduce(0, +) / Double(new.count), middle = SIMD2(side / 2, side / 2)
        guard err <= 18.0 / 1024 * side, (0.8 ... 1.25).contains(a.scale), simd_distance(a(middle), middle) <= 0.15 * side, let ctx = context(size, size) else { return nil }
        let all = CGRect(x: 0, y: 0, width: size, height: size), m = a.m
        ctx.interpolationQuality = .high
        ctx.draw(result, in: all)  // darunter das unverschobene, damit am Rand nichts leer bleibt
        // Umgerechnet auf den Ursprung unten links
        ctx.concatenate(CGAffineTransform(a: m.columns.0.x, b: -m.columns.0.y, c: -m.columns.1.x, d: m.columns.1.y,
                                          tx: m.columns.1.x * side + a.t.x, ty: side - m.columns.1.y * side - a.t.y))
        ctx.draw(result, in: all)
        func round(_ v: Double, _ k: Double) -> JSONValue { .double((v * k).rounded() / k) }
        return ctx.makeImage().map { ($0, .object(["method": .string("landmarks"), "scale": round(a.scale, 10000), "dx": round(a.t.x, 10), "dy": round(a.t.y, 10),
                                                   "landmark_err": round(err, 100)])) }
    }

    /// Verschieben, Drehen und Dehnen von Punkten auf andere; einzelne falsche zählen nicht (kleinster mittlerer Fehler über alle Paare)
    static func similar(_ from: [SIMD2<Double>], _ to: [SIMD2<Double>]) -> FaceTrack.Affine? {
        func fit(_ at: [Int]) -> FaceTrack.Affine? {
            let n = Double(at.count), f = at.map { from[$0] }.reduce(.zero, +) / n, g = at.map { to[$0] }.reduce(.zero, +) / n
            var c = 0.0, s = 0.0, d = 0.0
            for i in at {
                let u = from[i] - f, v = to[i] - g
                (c, s, d) = (c + simd_dot(u, v), s + u.x * v.y - u.y * v.x, d + simd_dot(u, u))
            }
            guard d > 1e-6 else { return nil }
            let m = simd_double2x2(columns: (SIMD2(c / d, s / d), SIMD2(-s / d, c / d)))
            return FaceTrack.Affine(m: m, t: g - m * f)
        }
        guard from.count == to.count, from.count >= 3 else { return nil }
        var best: (middle: Double, errors: [Double])?
        for i in from.indices {
            for j in from.indices where j > i {
                guard let a = fit([i, j]) else { continue }
                let errors = zip(from, to).map { simd_distance(a($0), $1) }, middle = errors.sorted()[errors.count / 2]
                if middle < best?.middle ?? .infinity { best = (middle, errors) }
            }
        }
        guard let best else { return nil }
        let limit = max(2, 3.7 * best.middle), good = from.indices.filter { best.errors[$0] <= limit }
        return good.count >= 2 ? fit(good) : nil
    }

    // MARK: Video

    /// Bild eines Videos zur Zeit `seconds` (Schlüsselbild).
    /// `slack`: so weit davor darf es liegen, wenn es genau dort keins gibt (Ton länger als das Bild)
    static func frame(_ url: URL, seconds: Double, slack: Double = 0) async throws -> CGImage {
        let asset = AVURLAsset(url: url)
        let gen = AVAssetImageGenerator(asset: asset)
        gen.appliesPreferredTrackTransform = true
        gen.requestedTimeToleranceBefore = .zero
        var seconds = seconds
        // Hinter dem Ende gibt es auch mit Spielraum kein Bild
        if slack > 0, let end = try? await asset.load(.duration).seconds, end > 0 { seconds = min(seconds, max(0, end - 0.001)) }
        if slack > 0, let exact = try? await gen.image(at: CMTime(seconds: seconds, preferredTimescale: 600)).image { return VideoColor.still(exact) }
        gen.requestedTimeToleranceBefore = CMTime(seconds: slack, preferredTimescale: 600)
        gen.requestedTimeToleranceAfter = .zero
        return VideoColor.still(try await gen.image(at: CMTime(seconds: seconds, preferredTimescale: 600)).image)
    }
}
