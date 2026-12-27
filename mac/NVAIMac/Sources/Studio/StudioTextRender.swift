import CoreImage
import CoreText
import Foundation

/// Schriften der Textspur: die Familien dieses Macs (unter Windows server/nvai/fonts.py)
enum StudioFonts {
    struct Family: Sendable {
        var name: String
        var bold: Bool
        var italic: Bool
        var styles: Int
    }

    /// Fehlt eine gewählte Schrift (Projekt von einem anderen Rechner), erst ihr Gegenstück, dann diese der Reihe nach
    private static let counterparts = ["consolas": "Menlo", "segoe ui": "Helvetica Neue", "calibri": "Helvetica Neue",
                                       "cambria": "Georgia", "candara": "Optima", "constantia": "Georgia",
                                       "corbel": "Helvetica Neue", "bahnschrift": "DIN Alternate"]
    private static let fallback = ["Arial", "Helvetica", "Helvetica Neue"]
    private static let lock = NSLock()
    nonisolated(unsafe) private static var known: [Family]?
    nonisolated(unsafe) private static var names: [String: String] = [:]  // klein geschrieben → Name

    /// Alle Familien, alphabetisch, mit fett und kursiv; einmal gelesen, `refresh` liest neu
    static func families(refresh: Bool = false) -> [Family] {
        lock.lock()
        defer { lock.unlock() }
        if let known, !refresh { return known }
        let all = (CTFontManagerCopyAvailableFontFamilyNames() as? [String] ?? []).filter { !$0.hasPrefix(".") }
        let list = all.map { name -> Family in
            let d = CTFontDescriptorCreateWithAttributes([kCTFontFamilyNameAttribute: name] as CFDictionary)
            let faces = CTFontDescriptorCreateMatchingFontDescriptors(d, nil) as? [CTFontDescriptor] ?? []
            var bold = false, italic = false
            for face in faces {
                let traits = CTFontDescriptorCopyAttribute(face, kCTFontTraitsAttribute) as? [CFString: Any]
                let bits = CTFontSymbolicTraits(rawValue: (traits?[kCTFontSymbolicTrait] as? NSNumber)?.uint32Value ?? 0)
                bold = bold || bits.contains(.traitBold)
                italic = italic || bits.contains(.traitItalic)
            }
            return Family(name: name, bold: bold, italic: italic, styles: faces.count)
        }.sorted { $0.name.localizedCaseInsensitiveCompare($1.name) == .orderedAscending }
        known = list
        names = Dictionary(list.map { ($0.name.lowercased(), $0.name) }, uniquingKeysWith: { a, _ in a })
        return list
    }

    /// Die Familie, mit der wirklich gezeichnet wird
    static func resolve(_ family: String) -> String {
        _ = families()
        lock.lock()
        defer { lock.unlock() }
        let key = family.lowercased()
        for name in [key, counterparts[key]?.lowercased()].compactMap({ $0 }) + fallback.map({ $0.lowercased() }) {
            if let found = names[name] { return found }
        }
        return "Helvetica"
    }

    static func font(_ family: String, bold: Bool, italic: Bool, size: CGFloat) -> CTFont {
        let d = CTFontDescriptorCreateWithAttributes([kCTFontFamilyNameAttribute: resolve(family)] as CFDictionary)
        let base = CTFontCreateWithFontDescriptor(d, size, nil)
        var traits = CTFontSymbolicTraits()
        if bold { traits.insert(.traitBold) }
        if italic { traits.insert(.traitItalic) }
        let mask: CTFontSymbolicTraits = [.traitBold, .traitItalic]
        // Gibt es den Schnitt nicht (kursiv fehlt), wenigstens fett
        return CTFontCreateCopyWithSymbolicTraits(base, size, nil, traits, mask)
            ?? CTFontCreateCopyWithSymbolicTraits(base, size, nil, bold ? .traitBold : [], .traitBold) ?? base
    }
}

/// Zeichnet Textblöcke wie studio_render.py unter Windows (render_text_block, draw_texts): Kasten, Schatten, Kontur,
/// Schrift. Maße hängen an der Höhe des Bildbereichs, Monitor und Export sehen damit gleich aus.
final class StudioTextPainter {
    struct Rendered {
        var image: CIImage
        var width: Int
        var height: Int
    }

    private let texts: [StudioText]
    private let rect: CGRect  // Rahmen für die Lage der Texte im Ausgabebild, y von oben
    private let ref: Double   // Bezugshöhe für ihre Größe
    private let width: Int, height: Int
    private var cache: [String: Rendered] = [:]
    private static let context = CIContext(options: [.workingColorSpace: CGColorSpace(name: CGColorSpace.sRGB)!,
                                                     .outputColorSpace: CGColorSpace(name: CGColorSpace.sRGB)!])

    /// `texts` in Zeichenreihenfolge (T1 unten); `project` ist das Format des Projekts.
    init(texts: [StudioText], project: (width: Int, height: Int), width: Int, height: Int, fit: StudioRender.Fit = .fit, safe: [Double] = []) {
        self.texts = texts
        self.width = width
        self.height = height
        let w = Double(width), h = Double(height), pw = Double(project.width), ph = Double(project.height)
        var frame = Self.contentRect(project, width, height), size = Double(frame.height)
        if fit == .fill, pw > 0, ph > 0, abs((pw / ph) / (w / h) - 1) > StudioRender.coverTolerance {
            // der sichtbare Ausschnitt, in der Größe wie bei „blur“: Titel würden sonst links und rechts abgeschnitten
            (frame, size) = (CGRect(x: 0, y: 0, width: w, height: h), ph * min(w / pw, h / ph))
        }
        rect = Self.safeRect(frame, w, h, safe)
        ref = size
    }

    /// Rahmen auf die Sicherheitsränder (oben, rechts, unten, links) beschneiden; die Größe der Texte bleibt. Liegt er ganz außerhalb,
    /// bleibt er unverändert (studio_render.safe_rect)
    static func safeRect(_ r: CGRect, _ w: Double, _ h: Double, _ safe: [Double]) -> CGRect {
        guard safe.count == 4, safe.contains(where: { $0 > 0 }) else { return r }
        let x0 = max(r.minX, w * safe[3]), y0 = max(r.minY, h * safe[0]), x1 = min(r.maxX, w * (1 - safe[1])), y1 = min(r.maxY, h * (1 - safe[2]))
        return x1 - x0 < 8 || y1 - y0 < 8 ? r : CGRect(x: x0, y: y0, width: x1 - x0, height: y1 - y0)
    }

    /// Wo ein Bild im Projektformat im Ausgabebild landet (wie StudioRender.fit, studio_render.content_rect)
    static func contentRect(_ project: (width: Int, height: Int), _ width: Int, _ height: Int) -> CGRect {
        let w = Double(width), h = Double(height), pw = Double(project.width), ph = Double(project.height)
        guard pw > 0, ph > 0 else { return CGRect(x: 0, y: 0, width: w, height: h) }
        let cover = abs((pw / ph) / (w / h) - 1) <= StudioRender.coverTolerance
        let s = cover ? max(w / pw, h / ph) : min(w / pw, h / ph)
        return CGRect(x: (w - pw * s) / 2, y: (h - ph * s) / 2, width: pw * s, height: ph * s)
    }

    /// Alle zur Zeit `time` (Sekunden) sichtbaren Blöcke über das Bild legen
    /// `moved`: Block, der gerade im Monitor gezogen wird, mit seinem Versatz (Anteil von Breite und Höhe)
    func draw(over canvas: CIImage, at time: Double, moved: (id: String, dx: Double, dy: Double)? = nil) -> CIImage {
        guard !texts.isEmpty else { return canvas }
        let at = time * Double(Studio.ticksPerSecond)
        var out = canvas
        for (i, x) in texts.enumerated() {
            // Das Bildraster liegt selten genau auf den Ticks: ein Tausendstel Sekunde Nachsicht am Anfang des Blocks
            let slack = Double(Studio.ticksPerSecond) * StudioRender.timeSlack
            let t = at < Double(x.start) && at + slack >= Double(x.start) ? Double(x.start) : at
            guard var st = x.state(at: t), st.opacity > 0.003, let block = block(i, x, st) else { continue }
            if let moved, moved.id == x.id {
                st.x += moved.dx
                st.y += moved.dy
            }
            var image = block.image
            let cx = rect.minX + CGFloat(st.x) * rect.width, cy = rect.minY + CGFloat(st.y) * rect.height
            if st.rotation != 0 {
                // positive Winkel drehen im Uhrzeigersinn; Core Image zählt y von unten, also negativ
                let turn = CGAffineTransform(translationX: cx, y: CGFloat(height) - cy)
                    .rotated(by: -CGFloat(st.rotation) * .pi / 180)
                    .translatedBy(x: -CGFloat(block.width) / 2, y: -CGFloat(block.height) / 2)
                image = image.transformed(by: turn)
            } else {
                let left = (cx - CGFloat(block.width) / 2).rounded(.toNearestOrEven)
                let top = (cy - CGFloat(block.height) / 2).rounded(.toNearestOrEven)
                image = image.transformed(by: CGAffineTransform(translationX: left, y: CGFloat(height) - top - CGFloat(block.height)))
            }
            if st.opacity < 1 {
                image = image.applyingFilter("CIColorMatrix", parameters: ["inputAVector": CIVector(x: 0, y: 0, z: 0, w: CGFloat(st.opacity))])
            }
            out = image.composited(over: out)
        }
        return out.cropped(to: CGRect(x: 0, y: 0, width: width, height: height))
    }

    private func block(_ i: Int, _ x: StudioText, _ st: StudioText.State) -> Rendered? {
        let size = x.size * ref.rounded(.toNearestOrEven) * st.scale
        guard size >= 2, size < 20_000 else { return nil }
        let key = "\(i)|\(st.chars ?? -1)|\(Int((size * 1000).rounded()))"
        if let hit = cache[key] { return hit }
        guard let made = Self.render(x, size: size, chars: st.chars, limit: CGFloat(max(width, height)) * 4) else { return nil }
        if cache.count > 48 { cache.removeAll() }
        cache[key] = made
        return made
    }

    static func color(_ hex: String, _ alpha: Double = 1) -> CGColor {
        let digits = Array(hex.dropFirst(hex.hasPrefix("#") ? 1 : 0).utf8)
        func value(_ i: Int) -> CGFloat {
            guard digits.count >= i + 2, let v = UInt8(String(decoding: digits[i..<i + 2], as: UTF8.self), radix: 16) else { return 1 }
            return CGFloat(v) / 255
        }
        return CGColor(srgbRed: value(0), green: value(2), blue: value(4), alpha: CGFloat(alpha))
    }

    /// Gesetzte Zeilen eines Blocks und seine Maße (Schrift samt Rand des Kastens)
    private struct Setting {
        var lines: [CTLine]
        var widths: [CGFloat]
        var ascent: CGFloat, descent: CGFloat
        var lineHeight: CGFloat
        var pad: CGFloat
        var width: CGFloat { max(widths.max() ?? 0, 1) }
        var height: CGFloat { lineHeight * CGFloat(lines.count) }
    }

    /// Größe eines Blocks (Text samt Kasten) bei dieser Schriftgröße, für den Rahmen im Monitor
    static func extent(_ x: StudioText, size: Double) -> CGSize {
        let s = setting(x, size: size, chars: nil)
        return CGSize(width: s.width + 2 * s.pad, height: s.height + 2 * s.pad)
    }

    private static func setting(_ x: StudioText, size: Double, chars: Int?) -> Setting {
        let font = StudioFonts.font(x.font, bold: x.bold, italic: x.italic, size: CGFloat(max(4, size.rounded(.toNearestOrEven))))
        var text = x.uppercase ? x.text.uppercased() : x.text
        if let chars { text = String(String.UnicodeScalarView(text.unicodeScalars.prefix(chars))) }
        let spacing = CGFloat(x.letterSpacing * size)
        var attributes: [CFString: Any] = [kCTFontAttributeName: font, kCTForegroundColorFromContextAttributeName: true]
        if spacing != 0 {
            attributes[kCTKernAttributeName] = spacing
            attributes[kCTLigatureAttributeName] = 0
        }
        let lines: [CTLine] = text.components(separatedBy: "\n").map {
            CTLineCreateWithAttributedString(CFAttributedStringCreate(nil, $0 as CFString, attributes as CFDictionary))
        }
        // der Abstand hinter dem letzten Buchstaben zählt nicht zur Breite
        let widths = lines.map { line -> CGFloat in
            let w = CGFloat(CTLineGetTypographicBounds(line, nil, nil, nil))
            return CTLineGetGlyphCount(line) > 0 ? max(0, w - spacing) : 0
        }
        return Setting(lines: lines, widths: widths, ascent: CTFontGetAscent(font).rounded(.up), descent: CTFontGetDescent(font).rounded(.up),
                       lineHeight: CGFloat(size * x.lineHeight), pad: x.box.on ? CGFloat(x.box.pad * size) : 0)
    }

    /// Der Block als Bild; seine Mitte ist die Mitte des Blocks. `limit` begrenzt die Kantenlänge (Speicher).
    static func render(_ x: StudioText, size: Double, chars: Int?, limit: CGFloat = 32_000) -> Rendered? {
        let set = setting(x, size: size, chars: chars)
        let lines = set.lines, widths = set.widths, lineHeight = set.lineHeight, pad = set.pad
        let ascent = set.ascent, descent = set.descent
        let blockW = set.width, blockH = set.height
        let stroke = CGFloat((x.stroke.width * size).rounded(.toNearestOrEven))
        let shadow = x.shadow.on && x.shadow.opacity > 0
        let blur = shadow ? CGFloat(x.shadow.blur * size) : 0
        let dx = shadow ? CGFloat(x.shadow.dx * size) : 0, dy = shadow ? CGFloat(x.shadow.dy * size) : 0
        let margin = (stroke + blur * 3 + max(abs(dx), abs(dy)) + 2).rounded(.up)
        let w = (blockW + 2 * pad).rounded(.up) + 2 * margin, h = (blockH + 2 * pad).rounded(.up) + 2 * margin
        guard w.isFinite, h.isFinite, w <= limit, h <= limit else { return nil }
        let space = CGColorSpace(name: CGColorSpace.sRGB)!

        /// Leere Zeichenfläche in Blockgröße
        func layer(_ draw: (CGContext) -> Void) -> CGImage? {
            guard let ctx = CGContext(data: nil, width: Int(w), height: Int(h), bitsPerComponent: 8, bytesPerRow: 0, space: space,
                                      bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return nil }
            ctx.setAllowsFontSmoothing(false)  // keine Subpixel-Ränder in einem Bild mit Transparenz
            ctx.setShouldSmoothFonts(false)
            ctx.setShouldAntialias(true)
            draw(ctx)
            return ctx.makeImage()
        }

        /// Text mit Kontur; Kontur zuerst für alle Zeilen, darauf die Schrift
        func lettering(_ ctx: CGContext, fill: CGColor, outline: CGColor?, _ ox: CGFloat, _ oy: CGFloat) {
            var origins: [CGPoint] = []
            for (i, width) in widths.enumerated() {
                let left: CGFloat
                switch x.align {
                case "left": left = margin + pad
                case "right": left = w - margin - pad - width
                default: left = (w - width) / 2
                }
                let top = margin + pad + CGFloat(i) * lineHeight + (lineHeight - (ascent + descent)) / 2
                origins.append(CGPoint(x: left + ox, y: h - (top + ascent + oy)))
            }
            if let outline, stroke > 0 {
                let path = CGMutablePath()
                for (line, at) in zip(lines, origins) { addOutlines(of: line, at: at, to: path) }
                ctx.addPath(path)
                ctx.setStrokeColor(outline)
                ctx.setLineWidth(2 * stroke)
                ctx.setLineJoin(.round)
                ctx.setLineCap(.round)
                ctx.strokePath()
            }
            ctx.setFillColor(fill)
            ctx.textMatrix = .identity
            for (line, at) in zip(lines, origins) {
                ctx.textPosition = at
                CTLineDraw(line, ctx)
            }
        }

        let frame = CGRect(x: 0, y: 0, width: w, height: h)
        var image = CIImage.empty()
        if x.box.on && x.box.opacity > 0 {
            let made = layer { ctx in
                let r = CGRect(x: margin, y: margin, width: w - 2 * margin, height: h - 2 * margin)
                let radius = min(CGFloat(x.box.radius * size), r.width / 2, r.height / 2)
                ctx.addPath(CGPath(roundedRect: r, cornerWidth: max(0, radius), cornerHeight: max(0, radius), transform: nil))
                ctx.setFillColor(color(x.box.color, x.box.opacity))
                ctx.fillPath()
            }
            if let made { image = CIImage(cgImage: made) }
        }
        if shadow, let made = layer({ lettering($0, fill: color(x.shadow.color), outline: stroke > 0 ? color(x.shadow.color) : nil, dx, dy) }) {
            // erst deckend als Umriss, dann weich, dann durchsichtig: Kontur und Schrift addieren sich so nicht
            var soft = CIImage(cgImage: made)
            if blur > 0 { soft = soft.applyingGaussianBlur(sigma: Double(blur)).cropped(to: frame) }
            soft = soft.applyingFilter("CIColorMatrix", parameters: ["inputAVector": CIVector(x: 0, y: 0, z: 0, w: CGFloat(x.shadow.opacity))])
            image = soft.composited(over: image)
        }
        guard let letters = layer({ lettering($0, fill: color(x.color), outline: stroke > 0 ? color(x.stroke.color) : nil, 0, 0) }) else { return nil }
        image = CIImage(cgImage: letters).composited(over: image)
        // einmal rechnen und merken: Der Block steht meist über viele Bilder still
        guard let flat = context.createCGImage(image, from: frame, format: .RGBA8, colorSpace: space) else { return nil }
        return Rendered(image: CIImage(cgImage: flat), width: Int(w), height: Int(h))
    }

    private static func addOutlines(of line: CTLine, at origin: CGPoint, to path: CGMutablePath) {
        for run in CTLineGetGlyphRuns(line) as? [CTRun] ?? [] {
            let count = CTRunGetGlyphCount(run)
            guard count > 0, let font = (CTRunGetAttributes(run) as NSDictionary)[kCTFontAttributeName] else { continue }
            var glyphs = [CGGlyph](repeating: 0, count: count)
            var positions = [CGPoint](repeating: .zero, count: count)
            CTRunGetGlyphs(run, CFRange(location: 0, length: 0), &glyphs)
            CTRunGetPositions(run, CFRange(location: 0, length: 0), &positions)
            for (glyph, p) in zip(glyphs, positions) {
                if let shape = CTFontCreatePathForGlyph(font as! CTFont, glyph, nil) {
                    path.addPath(shape, transform: CGAffineTransform(translationX: origin.x + p.x, y: origin.y + p.y))
                }
            }
        }
    }
}
