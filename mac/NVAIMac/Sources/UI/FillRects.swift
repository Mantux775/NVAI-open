import AppKit
import SwiftUI

/// Fläche füllen (seit 1.12.1, wie components/FillRects.tsx unter Windows): auf dem Ausgangsbild ein oder mehrere Rechtecke
/// ziehen; nur dort wird neu gemalt. Die Rechtecke sind Anteile am Bild, die Maske daraus entsteht erst beim Abschicken.
struct FillRects: View {
    let asset: AssetRecord
    let size: (width: Int, height: Int)
    @Binding var rects: [CGRect]
    @State private var drag: CGRect?

    static let maskName = "fill_mask.png"
    private static let least = 0.02  // ein Klick ohne Ziehen ist kein Rechteck

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            AssetThumbnail(asset: asset, maxSide: 1100)
                .overlay { GeometryReader { g in canvas(g.size) } }
                .clipShape(RoundedRectangle(cornerRadius: 6))
                .frame(maxWidth: 560, maxHeight: 400, alignment: .leading)
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Text(hint).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 0)
                if !rects.isEmpty { Button(t("Alle entfernen", "Remove all")) { rects = [] }.controlSize(.small) }
            }
        }
    }

    private var hint: String {
        switch rects.count {
        case 0:
            return t("Ein Rechteck um das ziehen, was neu entstehen oder ersetzt werden soll; mehrere gehen auch. Eng halten, aber mit Platz für das Neue: Eine stehende Person braucht Luft bis über den Kopf.",
                     "Drag a rectangle around what should be created or replaced; several work too. Keep it tight, but leave room for what comes in: a standing person needs space above the head.")
        case 1:
            return t("Eine Fläche markiert: nur dort wird neu gemalt, außen bleibt das Bild pixelgleich.",
                     "One area marked: only there is painted anew, outside the picture stays pixel for pixel.")
        default:
            return t("\(rects.count) Flächen markiert: nur dort wird neu gemalt, außen bleibt das Bild pixelgleich.",
                     "\(rects.count) areas marked: only there is painted anew, outside the picture stays pixel for pixel.")
        }
    }

    static func share(_ a: CGPoint, _ b: CGPoint, _ s: CGSize) -> CGRect {
        func part(_ v: CGFloat, _ of: CGFloat) -> CGFloat { min(1, max(0, v / max(1, of))) }
        let x0 = part(min(a.x, b.x), s.width), x1 = part(max(a.x, b.x), s.width)
        let y0 = part(min(a.y, b.y), s.height), y1 = part(max(a.y, b.y), s.height)
        return CGRect(x: x0, y: y0, width: x1 - x0, height: y1 - y0)
    }

    private func canvas(_ s: CGSize) -> some View {
        ZStack(alignment: .topLeading) {
            Color.clear.contentShape(Rectangle())
                .gesture(DragGesture(minimumDistance: 2)
                    .onChanged { drag = Self.share($0.startLocation, $0.location, s) }
                    .onEnded { v in
                        let r = Self.share(v.startLocation, v.location, s)
                        drag = nil
                        if r.width >= Self.least && r.height >= Self.least { rects.append(r) }
                    })
            ForEach(rects.indices, id: \.self) { i in box(rects[i], s, index: i) }
            if let drag { box(drag, s, index: nil) }
        }
    }

    private func box(_ r: CGRect, _ s: CGSize, index: Int?) -> some View {
        ZStack(alignment: .topTrailing) {
            Rectangle().fill(Color.green.opacity(0.22)).overlay(Rectangle().strokeBorder(Color.green, lineWidth: 1.5)).allowsHitTesting(false)
            if let index {
                Button { rects.remove(at: index) } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(.white, .black.opacity(0.65)) }
                    .buttonStyle(.plain).padding(3).help(t("Diese Fläche entfernen", "Remove this area"))
            }
        }
        .frame(width: max(1, r.width * s.width), height: max(1, r.height * s.height))
        .offset(x: r.minX * s.width, y: r.minY * s.height)
    }

    /// Die weiße Fläche einer Maske als Anteil am Bild
    static func bounds(_ url: URL) -> CGRect? {
        guard let image = try? ImageFiles.load(url) else { return nil }
        let w = min(400, image.width), h = max(1, image.height * w / max(1, image.width))
        guard let c = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w, space: CGColorSpaceCreateDeviceGray(),
                                bitmapInfo: CGImageAlphaInfo.none.rawValue) else { return nil }
        c.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        guard let data = c.data?.assumingMemoryBound(to: UInt8.self) else { return nil }
        var (x0, y0, x1, y1) = (w, h, -1, -1)
        for y in 0..<h { for x in 0..<w where data[y * w + x] > 127 { (x0, y0, x1, y1) = (min(x0, x), min(y0, y), max(x1, x), max(y1, y)) } }
        guard x1 >= x0 else { return nil }
        return CGRect(x: Double(x0) / Double(w), y: Double(y0) / Double(h), width: Double(x1 + 1 - x0) / Double(w), height: Double(y1 + 1 - y0) / Double(h))
    }

    /// Maske in Bildgröße: weiß = neu, schwarz bleibt
    static func mask(_ rects: [CGRect], width: Int, height: Int) throws -> Data {
        guard width > 0, height > 0, let c = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                                       space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue) else {
            throw APIError(500, t("Die Maske ließ sich nicht erzeugen.", "Could not create the mask."))
        }
        c.setFillColor(gray: 0, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        c.setFillColor(gray: 1, alpha: 1)
        let w = CGFloat(width), h = CGFloat(height)
        for r in rects { c.fill(CGRect(x: (r.minX * w).rounded(), y: ((1 - r.maxY) * h).rounded(), width: (r.width * w).rounded(), height: (r.height * h).rounded())) }
        guard let image = c.makeImage() else { throw APIError(500, t("Die Maske ließ sich nicht erzeugen.", "Could not create the mask.")) }
        return try ImageFiles.pngData(image)
    }
}
