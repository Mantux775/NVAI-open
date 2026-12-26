import Foundation
import ImageIO
import Vision

/// Gesichter eines Bilds messen (Apple Vision): Augenabstand in Pixeln bei 1080 Zeilen, wie die Prüfung unter Windows. Unter
/// rund 40 px zerfällt ein Gesicht, sobald sich der Kopf bewegt; ab rund 70 px hält es.
enum FaceMeasure {
    struct Face: Equatable, Sendable {
        /// Mitte und Breite des Gesichts, Anteile am Bild (oben links = 0, 0)
        var x: Double, y: Double, width: Double, height: Double
        var eyes1080: Double
        /// Sicherheit der Merkmale (Vision), 0 bis 1
        var sure = 1.0
    }

    static let small = 40.0, tight = 70.0
    /// Ab dieser Sicherheit der Merkmale zählt ein Fund: echte Gesichter 0,85 bis 0,93 (auch 42 px breite), Flammen 0,70 bis 0,76.
    /// Räder, Trommeln und Scheinwerfer hält Vision ohnehin nicht für Gesichter (gemessen 12/2026)
    static let sure: Float = 0.8

    static func faces(_ image: CGImage) -> [Face] {
        let request = VNDetectFaceLandmarksRequest()
        try? VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
        return read(request, width: Double(image.width), height: Double(image.height))
    }

    static func read(_ request: VNDetectFaceLandmarksRequest, width: Double, height: Double) -> [Face] {
        (request.results ?? []).filter { ($0.landmarks?.confidence ?? 0) >= sure }.map { o in
            let r = o.boundingBox  // normiert, Ursprung unten links
            var eyes = r.width * width * 0.42  // ohne Pupillen (abgewandt, sehr klein): üblicher Anteil an der Gesichtsbreite
            if let a = o.landmarks?.leftPupil?.normalizedPoints.first, let b = o.landmarks?.rightPupil?.normalizedPoints.first {
                eyes = hypot((a.x - b.x) * r.width * width, (a.y - b.y) * r.height * height)
            }
            return Face(x: r.midX, y: 1 - r.midY, width: r.width, height: r.height, eyes1080: eyes * 1080 / max(1, height),
                        sure: Double(o.landmarks?.confidence ?? 1))
        }.sorted { $0.eyes1080 > $1.eyes1080 }
    }

    static func faces(at url: URL) -> [Face] {
        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
              let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { return [] }
        return faces(image)
    }

    /// Welche Variante das Startbild wird: die erste, außer ihr größtes Gesicht ist zu klein und eine andere hat ein größeres
    static func best(_ ids: [String]) -> String? {
        guard let first = ids.first, ids.count > 1 else { return ids.first }
        func eyes(_ id: String) -> Double? {
            AssetSnapshot.shared.get(id).flatMap { faces(at: AssetStore.shared.fileURL($0.filename)).first?.eyes1080 }
        }
        guard let mine = eyes(first), mine < small else { return first }
        return ids.max { (eyes($0) ?? 0) < (eyes($1) ?? 0) } ?? first
    }
}
