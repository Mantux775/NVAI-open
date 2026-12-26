import CoreGraphics
import Foundation

/// Ein Blatt aus den gewählten Ansichten einer Karte, ohne KI: alle Bilder etwa gleich groß in Zeilen auf hellgrauem Grund. Für
/// Videomodelle, die eine Figur aus einem Referenzbild lernen, und zum Ansehen. Wie compose_sheet in video_tools.py.
enum CardSheet {
    static let maxWidth = 2560.0, maxHeight = 2880.0
    private static let order = [
        "person": ["closeup", "main", "front", "three_quarter", "profile", "back"], "vehicle": ["main", "side", "front", "rear", "interior"],
        "prop": ["main", "side", "detail"], "group": ["main", "closeup"],
    ]
    /// Die ganze Figur rundum: nebeneinander und gleich groß
    private static let turn: Set<String> = ["front", "three_quarter", "profile", "back"]
    private static let pad = 24.0, ratio = 4.0 / 3.0
    /// Höchstens so weit über die eigene Größe hinaus, mehr zeigt nichts Neues
    private static let grow = 1.4

    static func roles(_ kind: String, _ have: Set<String>) -> [String] { (order[kind] ?? ["main"]).filter(have.contains) }

    /// Geht ein Blatt schon? Es braucht ein Hauptbild; bei Personen genügt die Nahaufnahme.
    static func possible(_ c: StudioCharacter) -> Bool { c.chosen("main") != nil || (c.kind == "person" && c.chosen("closeup") != nil) }

    static func compose(_ images: [String: CGImage], kind: String) -> (image: CGImage, roles: [String])? {
        let order = roles(kind, Set(images.keys))
        guard !order.isEmpty, order.contains("main") || (kind == "person" && order.contains("closeup")) else { return nil }
        let pics = order.map { kind == "person" && turn.contains($0) ? figureOnly(images[$0]!) : images[$0]! }
        let ratios = pics.map { Double($0.width) / Double($0.height) }
        let (rows, heights) = split(ratios, order.map(turn.contains))
        let largest = zip(rows, heights).flatMap { r, h in r.map { h / Double(pics[$0].height) } }.max() ?? 1
        let scale = min(1, grow / largest, (maxHeight - pad * Double(rows.count + 1)) / heights.reduce(0, +))
        let sizes = zip(rows, heights).map { r, h in r.map { (w: max(1, (ratios[$0] * h * scale).rounded()), h: max(1, (h * scale).rounded())) } }
        let width = sizes.map { $0.reduce(0) { $0 + $1.w } + pad * Double($0.count + 1) }.max() ?? 1
        let height = sizes.reduce(0) { $0 + $1[0].h } + pad * Double(sizes.count + 1)
        guard let ctx = CGContext(data: nil, width: Int(width), height: Int(height), bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                  bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        ctx.interpolationQuality = .high
        ctx.setFillColor(CGColor(srgbRed: 214 / 255, green: 214 / 255, blue: 214 / 255, alpha: 1))
        ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
        var y = pad
        for (r, s) in zip(rows, sizes) {
            var x = ((width - s.reduce(0) { $0 + $1.w } - pad * Double(s.count - 1)) / 2).rounded(.down)
            for (i, size) in zip(r, s) {
                ctx.draw(pics[i], in: CGRect(x: x, y: height - y - size.h, width: size.w, height: size.h))  // Ursprung unten links
                x += size.w + pad
            }
            y += s[0].h + pad
        }
        return ctx.makeImage().map { ($0, order) }
    }

    /// Zeilen und ihre Höhen: Jede Zeile füllt die Breite, alle Bilder werden etwa gleich groß, das Blatt gerät nicht zu hoch oder
    /// flach, und die Ansichten rundum bleiben in einer Zeile
    private static func split(_ ratios: [Double], _ turns: [Bool]) -> ([[Int]], [Double]) {
        var best: (cost: Double, rows: [[Int]], heights: [Double])?
        for cuts in 0..<(1 << (ratios.count - 1)) {
            var rows = [[0]]
            for i in 1..<max(1, ratios.count) {
                if cuts >> (i - 1) & 1 == 1 { rows.append([]) }
                rows[rows.count - 1].append(i)
            }
            let heights = rows.map { r in (maxWidth - pad * Double(r.count + 1)) / r.reduce(0) { $0 + ratios[$1] } }
            let areas = zip(rows, heights).flatMap { r, h in r.map { ratios[$0] * h * h } }
            let total = heights.reduce(0, +) + pad * Double(rows.count + 1)
            let apart = max(0, rows.filter { $0.contains { turns[$0] } }.count - 1)
            let even = log(areas.max()! / areas.min()!), shape = log(maxWidth / total / ratio)
            let cost = even * even + shape * shape + 0.5 * Double(apart) + 0.05 * Double(rows.count)
            if best == nil || cost < best!.cost { best = (cost, rows, heights) }
        }
        return (best!.rows, best!.heights)
    }

    /// Leerer Studiogrund links und rechts der ganzen Figur weg, damit sie im Blatt größer wird. Jede Zeile wird mit ihren eigenen
    /// Rändern verglichen (der Grund wird von oben nach unten heller oder dunkler); steht dort etwas anderes, bleibt das Bild ganz.
    private static func figureOnly(_ image: CGImage) -> CGImage {
        let w = max(1, image.width / 4), h = max(1, image.height / 4)
        var px = [UInt8](repeating: 0, count: w * h * 4)
        guard w > 8, let ctx = CGContext(data: &px, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                         bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return image }
        ctx.interpolationQuality = .high
        ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        func at(_ x: Int, _ y: Int, _ c: Int) -> Double { Double(px[(y * w + x) * 4 + c]) }
        func middle(_ a: Double, _ b: Double, _ c: Double) -> Double { max(min(a, b), min(max(a, b), c)) }
        var uneven = 0, hits = [Int](repeating: 0, count: w)
        for y in 0..<h {
            let left = (0..<3).map { middle(at(0, y, $0), at(1, y, $0), at(2, y, $0)) }
            let right = (0..<3).map { middle(at(w - 3, y, $0), at(w - 2, y, $0), at(w - 1, y, $0)) }
            if zip(left, right).map({ abs($0 - $1) }).max()! > 40 { uneven += 1 }
            let ground = zip(left, right).map { ($0 + $1) / 2 }
            for x in 0..<w where (0..<3).contains(where: { abs(at(x, y, $0) - ground[$0]) > 30 }) { hits[x] += 1 }
        }
        let found = hits.indices.filter { Double(hits[$0]) / Double(h) > 0.012 }
        guard Double(uneven) / Double(h) <= 0.1, let first = found.first, let last = found.last else { return image }
        let full = Double(image.width), tall = Double(image.height), margin = 0.05 * tall
        let x0 = Double(first * 4) - margin, x1 = Double((last + 1) * 4) + margin, want = max(x1 - x0, 0.42 * tall)
        guard want < full * 0.95 else { return image }
        let from = min(max(0, (x0 + x1 - want) / 2), full - want)
        return image.cropping(to: CGRect(x: from.rounded(), y: 0, width: want.rounded(), height: tall)) ?? image
    }
}
