import Foundation

// Textspur (seit 1.11.0, wie studio.py unter Windows seit 1.9.0): Textblöcke liegen in `StudioProject.texts` auf Spuren
// der Art „text“ (T1, T2 … über den Videospuren). Maße sind Anteile des Bilds, damit Vorschau und Export jeder Größe
// gleich aussehen: x, y = Mitte des Blocks (Anteil von Breite und Höhe), size = Schriftgröße als Anteil der Bildhöhe,
// Kontur, Schatten und Kasten als Anteil der Schriftgröße. Gezeichnet wird in StudioTextRender.swift, für Monitor und
// Export gleich.

struct StudioText: Codable, Equatable, Sendable, Identifiable {
    struct Stroke: Equatable, Sendable {
        var width = 0.0
        var color = "#000000"
    }

    struct Shadow: Equatable, Sendable {
        var on = true
        var color = "#000000"
        var opacity = 0.6
        var blur = 0.08
        var dx = 0.0
        var dy = 0.05
    }

    struct Box: Equatable, Sendable {
        var on = false
        var color = "#000000"
        var opacity = 0.55
        var pad = 0.35
        var radius = 0.2
    }

    struct Anim: Equatable, Sendable {
        var kind = "fade"
        var seconds = 0.4
    }

    enum Field: String, CaseIterable, Sendable { case x, y, scale, opacity, rotation }

    /// Animations-Key: Zeit im Block (Ticks) und die Werte, die er setzt
    struct Key: Equatable, Sendable {
        var at: Int
        var values: [Field: Double] = [:]
    }

    /// Lage und Aussehen zu einer Zeit
    struct State: Equatable, Sendable {
        var x = 0.5
        var y = 0.5
        var scale = 1.0
        var opacity = 1.0
        var rotation = 0.0
        /// Schreibmaschine: so viele Zeichen sind zu sehen (nil = alle)
        var chars: Int?

        subscript(f: Field) -> Double {
            get {
                switch f {
                case .x: return x
                case .y: return y
                case .scale: return scale
                case .opacity: return opacity
                case .rotation: return rotation
                }
            }
            set {
                switch f {
                case .x: x = newValue
                case .y: y = newValue
                case .scale: scale = newValue
                case .opacity: opacity = newValue
                case .rotation: rotation = newValue
                }
            }
        }
    }

    static let anims = ["none", "fade", "slide_up", "slide_down", "slide_left", "slide_right", "zoom", "pop", "type"]
    static let aligns = ["left", "center", "right"]

    var id: String
    var track: String
    var start: Int
    var duration: Int
    var text = "Text"
    var font = "Arial"
    var bold = true
    var italic = false
    var size = 0.08
    var color = "#ffffff"
    var opacity = 1.0
    var align = "center"
    var lineHeight = 1.15
    var uppercase = false
    var letterSpacing = 0.0
    var stroke = Stroke()
    var shadow = Shadow()
    var box = Box()
    var x = 0.5
    var y = 0.5
    var animIn = Anim()
    var animOut = Anim()
    var keys: [Key] = []
    /// "subtitles": aus den gesprochenen Sätzen angelegt (text.subtitles); `autoText` ist der Satz, wie er angelegt wurde
    var auto: String?
    var autoText: String?
    var extra: [String: JSONValue] = [:]

    var end: Int { start + duration }

    init(id: String, track: String, start: Int, duration: Int) {
        self.id = id
        self.track = track
        self.start = start
        self.duration = duration
    }

    // MARK: JSON

    init(from decoder: Decoder) throws {
        guard let o = try JSONValue(from: decoder).objectValue, let id = o["id"]?.stringValue, let track = o["track"]?.stringValue,
              let start = o["start"]?.doubleValue, let duration = o["duration"]?.doubleValue,
              abs(start) < 1e18, abs(duration) < 1e18 else {
            throw DecodingError.dataCorrupted(.init(codingPath: decoder.codingPath, debugDescription: "text block"))
        }
        self.init(id: id, track: track, start: Int(start), duration: Int(duration))
        read(o)
        let known = Set(json.keys).union(["auto", "auto_text"])
        extra = o.filter { !known.contains($0.key) }
    }

    func encode(to encoder: Encoder) throws {
        try JSONValue.object(json.merging(extra) { own, _ in own }).encode(to: encoder)
    }

    /// Alle Angaben, wie sie in der Projektdatei stehen
    var json: [String: JSONValue] {
        var o = look
        o["id"] = .string(id)
        o["track"] = .string(track)
        o["start"] = .int(start)
        o["duration"] = .int(duration)
        o["text"] = .string(text)
        if let auto { o["auto"] = .string(auto) }
        if let autoText { o["auto_text"] = .string(autoText) }
        return o
    }

    /// Alles außer Text und Zeit: der Inhalt einer eigenen Vorlage (wie studio.text_look)
    var look: [String: JSONValue] {
        ["font": .string(font), "bold": .bool(bold), "italic": .bool(italic), "size": .double(size), "color": .string(color),
         "opacity": .double(opacity), "align": .string(align), "line_height": .double(lineHeight), "uppercase": .bool(uppercase),
         "letter_spacing": .double(letterSpacing),
         "stroke": .object(["width": .double(stroke.width), "color": .string(stroke.color)]),
         "shadow": .object(["on": .bool(shadow.on), "color": .string(shadow.color), "opacity": .double(shadow.opacity),
                            "blur": .double(shadow.blur), "dx": .double(shadow.dx), "dy": .double(shadow.dy)]),
         "box": .object(["on": .bool(box.on), "color": .string(box.color), "opacity": .double(box.opacity),
                         "pad": .double(box.pad), "radius": .double(box.radius)]),
         "x": .double(x), "y": .double(y),
         "anim_in": .object(["kind": .string(animIn.kind), "seconds": .double(animIn.seconds)]),
         "anim_out": .object(["kind": .string(animOut.kind), "seconds": .double(animOut.seconds)]),
         "keys": .array(keys.map { k in
             .object(Dictionary(uniqueKeysWithValues: k.values.map { ($0.key.rawValue, JSONValue.double($0.value)) })
                 .merging(["at": .int(k.at)]) { _, new in new })
         })]
    }

    /// Gespeicherte Angaben übernehmen, was fehlt, bleibt bei der Vorgabe (alte oder von Hand geänderte Projekte)
    private mutating func read(_ o: [String: JSONValue]) {
        text = o["text"]?.stringValue ?? text
        font = o["font"]?.stringValue ?? font
        bold = o["bold"]?.boolValue ?? bold
        italic = o["italic"]?.boolValue ?? italic
        size = o["size"]?.doubleValue ?? size
        color = o["color"]?.stringValue ?? color
        opacity = o["opacity"]?.doubleValue ?? opacity
        align = o["align"]?.stringValue ?? align
        lineHeight = o["line_height"]?.doubleValue ?? lineHeight
        uppercase = o["uppercase"]?.boolValue ?? uppercase
        letterSpacing = o["letter_spacing"]?.doubleValue ?? letterSpacing
        x = o["x"]?.doubleValue ?? x
        y = o["y"]?.doubleValue ?? y
        if let s = o["stroke"] {
            stroke = Stroke(width: s["width"]?.doubleValue ?? stroke.width, color: s["color"]?.stringValue ?? stroke.color)
        }
        if let s = o["shadow"] {
            shadow = Shadow(on: s["on"]?.boolValue ?? shadow.on, color: s["color"]?.stringValue ?? shadow.color,
                            opacity: s["opacity"]?.doubleValue ?? shadow.opacity, blur: s["blur"]?.doubleValue ?? shadow.blur,
                            dx: s["dx"]?.doubleValue ?? shadow.dx, dy: s["dy"]?.doubleValue ?? shadow.dy)
        }
        if let b = o["box"] {
            box = Box(on: b["on"]?.boolValue ?? box.on, color: b["color"]?.stringValue ?? box.color,
                      opacity: b["opacity"]?.doubleValue ?? box.opacity, pad: b["pad"]?.doubleValue ?? box.pad,
                      radius: b["radius"]?.doubleValue ?? box.radius)
        }
        if let a = o["anim_in"] { animIn = Anim(kind: a["kind"]?.stringValue ?? "none", seconds: a["seconds"]?.doubleValue ?? 0) }
        if let a = o["anim_out"] { animOut = Anim(kind: a["kind"]?.stringValue ?? "none", seconds: a["seconds"]?.doubleValue ?? 0) }
        keys = (o["keys"]?.arrayValue ?? []).compactMap { k in
            guard let at = k["at"]?.doubleValue, abs(at) < 1e18 else { return nil }
            var values: [Field: Double] = [:]
            for f in Field.allCases { values[f] = k[f.rawValue]?.doubleValue }
            return Key(at: Int(at), values: values)
        }
        auto = o["auto"]?.stringValue
        autoText = o["auto_text"]?.stringValue
    }

    // MARK: Zustand zu einer Zeit (dieselbe Rechnung wie studio_render.text_state)

    func keyed(_ f: Field) -> Bool { keys.contains { $0.values[f] != nil } }

    /// Werte aus Block und Keys zur Zeit (Ticks auf der Zeitleiste), ohne Ein-/Ausblendung: Grundlage fürs Ziehen
    func keyedState(at time: Double) -> State {
        let local = time - Double(start)
        var st = State(x: x, y: y, scale: 1, opacity: opacity, rotation: 0, chars: nil)
        for f in Field.allCases {
            let ks = keys.compactMap { k in k.values[f].map { (at: Double(k.at), v: $0) } }
            guard let first = ks.first, let last = ks.last else { continue }
            var v = last.v
            if local <= first.at {
                v = first.v
            } else if local < last.at {
                for (a, b) in zip(ks, ks.dropFirst()) where a.at <= local && local <= b.at {
                    v = a.v + (b.v - a.v) * (local - a.at) / max(1, b.at - a.at)
                    break
                }
            }
            st[f] = v
        }
        return st
    }

    /// Zustand zur Zeit (Ticks) samt Ein- und Ausblendung; nil = der Block ist dann nicht zu sehen
    func state(at time: Double) -> State? {
        let local = time - Double(start)
        guard local >= 0, local < Double(duration) else { return nil }
        var st = keyedState(at: time)
        let perSecond = Double(Studio.ticksPerSecond)
        for (an, amount, entering) in [(animIn, local / perSecond, true), (animOut, (Double(duration) - local) / perSecond, false)] {
            guard an.kind != "none", an.seconds > 0, amount < an.seconds else { continue }
            let p = min(1, max(0, amount / an.seconds))
            let f = 1 - (1 - p) * (1 - p) * (1 - p)
            if an.kind == "type" && entering {
                st.chars = Int((Double(text.unicodeScalars.count) * f).rounded(.toNearestOrEven))
                continue
            }
            st.opacity *= f
            switch an.kind {
            case "slide_up": st.y += (1 - f) * 0.08
            case "slide_down": st.y -= (1 - f) * 0.08
            case "slide_left": st.x += (1 - f) * 0.12
            case "slide_right": st.x -= (1 - f) * 0.12
            case "zoom": st.scale *= 0.6 + 0.4 * f
            case "pop": st.scale *= 1 + 0.3 * (1 - f)
            default: break
            }
        }
        return st
    }
}

/// Eine eigene Vorlage des Nutzers (Datei text_presets.json wie unter Windows): Name und alles außer Text und Zeit
struct StudioTextPreset: Equatable, Sendable, Identifiable {
    var id: String
    var name: String
    var look: [String: JSONValue]
}

enum StudioTextPresets {
    private static func anim(_ kind: String, _ seconds: Double) -> JSONValue {
        .object(["kind": .string(kind), "seconds": .double(seconds)])
    }

    /// Mitgelieferte Vorlagen (studio.TEXT_PRESETS) in der Reihenfolge der Knöpfe. Jede gibt das ganze Aussehen: die
    /// Vorgaben eines neuen Textes, darüber ihre eigenen Werte.
    static let builtIn: [(id: String, look: StudioParams)] = [
        ("clean", [:]),
        ("title", ["size": .double(0.12), "bold": .bool(true), "y": .double(0.45), "uppercase": .bool(true),
                   "letter_spacing": .double(0.04),
                   "stroke": .object(["width": .double(0.04), "color": .string("#000000")]),
                   "anim_in": anim("zoom", 0.6), "anim_out": anim("fade", 0.5)]),
        ("subtitle", ["size": .double(0.05), "bold": .bool(false), "y": .double(0.86), "shadow": .object(["on": .bool(false)]),
                      "box": .object(["on": .bool(true), "opacity": .double(0.6)]),
                      "anim_in": anim("fade", 0.2), "anim_out": anim("fade", 0.2)]),
        ("lower_third", ["size": .double(0.055), "bold": .bool(true), "align": .string("left"), "x": .double(0.25), "y": .double(0.8),
                         "box": .object(["on": .bool(true), "opacity": .double(0.7), "color": .string("#111111")]),
                         "anim_in": anim("slide_right", 0.5), "anim_out": anim("fade", 0.4)]),
        ("credits", ["size": .double(0.035), "bold": .bool(false), "y": .double(0.92),
                     "anim_in": anim("fade", 0.8), "anim_out": anim("fade", 0.8)]),
        ("typewriter", ["size": .double(0.06), "bold": .bool(false), "font": .string("Consolas"),
                        "anim_in": anim("type", 1.5), "anim_out": anim("fade", 0.3)]),
    ]

    static var names: [String] { builtIn.map(\.id) }

    static func find(_ key: String, in rows: [StudioTextPreset]) -> StudioTextPreset? {
        let want = key.trimmingCharacters(in: .whitespacesAndNewlines)
        return rows.first { $0.id == want } ?? rows.first { $0.name.lowercased() == want.lowercased() }
    }
}

// MARK: - Befehle

extension StudioCommands {
    private static func number(_ v: JSONValue?, _ lo: Double, _ hi: Double, _ what: String) throws -> Double {
        let value = v?.doubleValue ?? v?.boolValue.map { $0 ? 1 : 0 }
            ?? v?.stringValue.flatMap { Double($0.trimmingCharacters(in: .whitespaces)) }
        guard let f = value, f.isFinite else {
            throw StudioError(t("\(what): Zahl erwartet.", "\(what): a number is expected."))
        }
        guard (lo...hi).contains(f) else { throw StudioError(t("\(what): \(lo) bis \(hi).", "\(what): \(lo) to \(hi).")) }
        return f
    }

    private static func color(_ v: JSONValue?, _ what: String) throws -> String {
        guard let s = v?.stringValue, s.count == 7, s.hasPrefix("#"), s.dropFirst().allSatisfy({ $0.isASCII && $0.isHexDigit }) else {
            throw StudioError(t("\(what): Farbe als #rrggbb.", "\(what): color as #rrggbb."))
        }
        return s.lowercased()
    }

    private static let keyLimits: [StudioText.Field: ClosedRange<Double>] = [
        .x: -1...2, .y: -1...2, .scale: 0.05...10, .opacity: 0...1, .rotation: -360...360]

    private static func keyValues(_ k: StudioParams) throws -> [StudioText.Field: Double] {
        var out: [StudioText.Field: Double] = [:]
        for f in StudioText.Field.allCases {
            guard let v = k[f.rawValue], !v.isNull, let limit = keyLimits[f] else { continue }
            out[f] = try number(v, limit.lowerBound, limit.upperBound, f.rawValue)
        }
        return out
    }

    /// Stil und Lage eines Textblocks aus einem Befehl übernehmen (nur angegebene Felder, geprüft; `_text_fields`)
    static func textFields(_ x: inout StudioText, _ a: StudioParams) throws {
        if a.has("text") {
            let s = a.truthy("text") ? (a.string("text") ?? "") : ""
            x.text = String(String.UnicodeScalarView(s.unicodeScalars.prefix(2000)))
        }
        if a.has("font") {
            let font = (a.truthy("font") ? (a.string("font") ?? "") : "").trimmingCharacters(in: .whitespacesAndNewlines)
            guard !font.isEmpty else { throw StudioError(t("font: Schriftname fehlt.", "font: font name missing.")) }
            x.font = String(font.prefix(80))
        }
        if a.has("bold") { x.bold = a.truthy("bold") }
        if a.has("italic") { x.italic = a.truthy("italic") }
        if a.has("uppercase") { x.uppercase = a.truthy("uppercase") }
        if a.has("size") { x.size = try number(a["size"], 0.01, 0.5, "size") }
        if a.has("color") { x.color = try color(a["color"], "color") }
        if a.has("opacity") { x.opacity = try number(a["opacity"], 0, 1, "opacity") }
        if a.has("align") {
            guard let v = a["align"]?.stringValue, StudioText.aligns.contains(v) else {
                throw StudioError(t("align: left, center oder right.", "align: left, center or right."))
            }
            x.align = v
        }
        if a.has("line_height") { x.lineHeight = try number(a["line_height"], 0.6, 3, "line_height") }
        if a.has("letter_spacing") { x.letterSpacing = try number(a["letter_spacing"], -0.2, 1, "letter_spacing") }
        if a.has("x") { x.x = try number(a["x"], -1, 2, "x") }
        if a.has("y") { x.y = try number(a["y"], -1, 2, "y") }
        if a.has("stroke") {
            let s = a["stroke"]?.objectValue ?? [:]
            if s.has("width") { x.stroke.width = try number(s["width"], 0, 0.3, "stroke.width") }
            if s.has("color") { x.stroke.color = try color(s["color"], "stroke.color") }
        }
        if a.has("shadow") {
            let s = a["shadow"]?.objectValue ?? [:]
            if s.has("on") { x.shadow.on = s.truthy("on") }
            if s.has("color") { x.shadow.color = try color(s["color"], "shadow.color") }
            if s.has("opacity") { x.shadow.opacity = try number(s["opacity"], 0, 1, "shadow.opacity") }
            if s.has("blur") { x.shadow.blur = try number(s["blur"], 0, 0.5, "shadow.blur") }
            if s.has("dx") { x.shadow.dx = try number(s["dx"], -0.5, 0.5, "shadow.dx") }
            if s.has("dy") { x.shadow.dy = try number(s["dy"], -0.5, 0.5, "shadow.dy") }
        }
        if a.has("box") {
            let b = a["box"]?.objectValue ?? [:]
            if b.has("on") { x.box.on = b.truthy("on") }
            if b.has("color") { x.box.color = try color(b["color"], "box.color") }
            if b.has("opacity") { x.box.opacity = try number(b["opacity"], 0, 1, "box.opacity") }
            if b.has("pad") { x.box.pad = try number(b["pad"], 0, 2, "box.pad") }
            if b.has("radius") { x.box.radius = try number(b["radius"], 0, 1, "box.radius") }
        }
        func anim(_ key: String, _ old: StudioText.Anim) throws -> StudioText.Anim {
            let v = a[key]?.objectValue ?? [:]
            let kind = v.has("kind") ? (v["kind"]?.stringValue ?? "") : old.kind
            guard StudioText.anims.contains(kind) else {
                let all = StudioText.anims.joined(separator: ", ")
                throw StudioError(t("\(key).kind: \(all).", "\(key).kind: \(all)."))
            }
            return .init(kind: kind, seconds: v.has("seconds") ? try number(v["seconds"], 0, 10, "\(key).seconds") : old.seconds)
        }
        if a.has("anim_in") { x.animIn = try anim("anim_in", x.animIn) }
        if a.has("anim_out") { x.animOut = try anim("anim_out", x.animOut) }
        if a.has("keys") {
            x.keys = try (a["keys"]?.arrayValue ?? []).map { value in
                let k = value.objectValue ?? [:]
                guard let at = k.time("at"), at >= 0 else {
                    throw StudioError(t("keys: at/at_s (Zeit im Block) fehlt.", "keys: at/at_s (time in the block) missing."))
                }
                return StudioText.Key(at: at, values: try keyValues(k))
            }.sorted { $0.at < $1.at }
        }
    }

    /// Vorlage auf einen Textblock: das ganze Aussehen, unabhängig davon, was vorher eingestellt war; Text und Zeit
    /// bleiben. „clean“ und eigene Vorlagen setzen auch die Keys: Skalierung und Drehung stehen nur dort.
    static func textLook(_ x: inout StudioText, preset key: String, _ env: StudioEnvironment) throws {
        let built = StudioTextPresets.builtIn.first { $0.id == key }
        let own = built == nil ? StudioTextPresets.find(key, in: env.textPresets()) : nil
        guard built != nil || own != nil else {
            let names = (StudioTextPresets.names + env.textPresets().map { "„\($0.name)“" }).joined(separator: ", ")
            throw StudioError(t("Vorlage \(key) gibt es nicht (\(names)).", "No preset \(key) (\(names))."))
        }
        var fresh = StudioText(id: x.id, track: x.track, start: x.start, duration: x.duration)
        fresh.text = x.text
        fresh.auto = x.auto
        fresh.autoText = x.autoText
        fresh.extra = x.extra
        if own == nil && key != "clean" { fresh.keys = x.keys }
        try textFields(&fresh, own?.look ?? built?.look ?? [:])
        x = fresh
    }

    /// Aussehen aus Angaben, geprüft: der Inhalt einer eigenen Vorlage (wie studio.text_look)
    static func textLook(from fields: StudioParams) throws -> [String: JSONValue] {
        var x = StudioText(id: "", track: "", start: 0, duration: 0)
        let known = Set(x.look.keys)
        try textFields(&x, fields.filter { known.contains($0.key) })
        return x.look
    }

    /// Erste Textspur (T1, T2 …), auf der von `start` bis `end` nichts liegt
    private static func freeTextTrack(_ p: StudioProject, _ start: Int, _ end: Int) -> String? {
        p.tracks(of: "text").sorted { $0.number < $1.number }.first { tr in
            !p.texts.contains { $0.track == tr.id && $0.start < end && $0.end > start }
        }?.id
    }

    private static func checkTextPlace(_ p: StudioProject, _ x: StudioText) throws {
        guard try p.track(x.track).kind == "text" else {
            throw StudioError(t("Textblöcke liegen nur auf Textspuren.", "Text blocks only go on text tracks."))
        }
        if p.texts.contains(where: { $0.id != x.id && $0.track == x.track && $0.start < x.end && $0.end > x.start }) {
            throw StudioError(t("Auf \(x.track) liegt dort schon ein Text: andere Zeit oder andere Textspur.",
                                "\(x.track) already has a text there: choose another time or text track."))
        }
    }

    /// Textblock anlegen: start/start_s, duration/duration_s (Vorgabe 3 s), track, preset, text und alle Angaben zum Aussehen
    static func textAdd(_ p: inout StudioProject, _ a: StudioParams, _ env: StudioEnvironment) throws -> JSONValue {
        let start = max(0, a.time("start") ?? 0)
        let duration = a.time("duration") ?? Studio.ticks(3)
        guard duration >= p.frameTicks else {
            throw StudioError(t("Der Text muss mindestens ein Bild lang stehen.", "The text must last at least one frame."))
        }
        var x = StudioText(id: Studio.newID("tx"), track: "", start: start, duration: duration)
        if a.truthy("preset") { try textLook(&x, preset: a.string("preset") ?? "", env) }
        try textFields(&x, a)
        if a.truthy("track") {
            x.track = a.string("track") ?? ""
        } else if let free = freeTextTrack(p, start, start + duration) {
            x.track = free
        } else {
            x.track = try trackAdd(&p, ["kind": .string("text")], env)["id"]?.stringValue ?? ""
        }
        try checkTextPlace(p, x)
        p.texts.append(x)
        p.sortTexts()
        return .object(["id": .string(x.id), "track": .string(x.track)])
    }

    /// Textblock ändern: id + Felder wie text.add, dazu start, duration und track
    static func textUpdate(_ p: inout StudioProject, _ a: StudioParams, _ env: StudioEnvironment) throws -> JSONValue {
        let i = try p.textIndex(a.string("id") ?? "")
        var x = p.texts[i]
        if a.truthy("preset") { try textLook(&x, preset: a.string("preset") ?? "", env) }
        if let start = a.time("start") { x.start = max(0, start) }
        if let duration = a.time("duration") { x.duration = max(p.frameTicks, duration) }
        if a.truthy("track") { x.track = a.string("track") ?? "" }
        try textFields(&x, a)
        try checkTextPlace(p, x)
        p.texts[i] = x
        p.sortTexts()
        return .null
    }

    static func textDelete(_ p: inout StudioProject, _ a: StudioParams, _ env: StudioEnvironment) throws -> JSONValue {
        let ids = Set(idList(a))
        guard !ids.isEmpty else { throw StudioError(t("id oder ids fehlt.", "id or ids is missing.")) }
        let before = p.texts.count
        p.texts.removeAll { ids.contains($0.id) }
        return .object(["removed": .int(before - p.texts.count)])
    }

    /// Key am Abspielkopf setzen, ergänzen oder löschen (at = Zeit auf der Zeitleiste)
    static func textKey(_ p: inout StudioProject, _ a: StudioParams, _ env: StudioEnvironment) throws -> JSONValue {
        let i = try p.textIndex(a.string("id") ?? "")
        if a.truthy("clear") {
            p.texts[i].keys = []
            return .object(["keys": .int(0)])
        }
        guard let at = a.time("at") else { throw StudioError(t("at/at_s fehlt.", "at/at_s is missing.")) }
        let rel = min(max(0, at - p.texts[i].start), p.texts[i].duration)
        let half = p.frameTicks / 2
        let near = p.texts[i].keys.firstIndex { abs($0.at - rel) <= half }
        if a.truthy("delete") {
            if let near { p.texts[i].keys.remove(at: near) }
            return .object(["keys": .int(p.texts[i].keys.count)])
        }
        let values = try keyValues(a)
        guard !values.isEmpty else {
            throw StudioError(t("Kein Wert für den Key (x, y, scale, opacity, rotation).",
                                "No value for the key (x, y, scale, opacity, rotation)."))
        }
        if let near {
            p.texts[i].keys[near].values.merge(values) { _, new in new }
        } else {
            p.texts[i].keys.append(.init(at: rel, values: values))
        }
        p.texts[i].keys.sort { $0.at < $1.at }
        return .object(["keys": .int(p.texts[i].keys.count)])
    }

    // MARK: Untertitel aus den gesprochenen Sätzen

    static let subtitleLinesMax = 2

    /// Satz in Einblendungen zu höchstens zwei Zeilen mit je etwa `chars` Zeichen teilen (an Wortgrenzen)
    static func subtitleChunks(_ text: String, chars: Int) -> [String] {
        var lines: [String] = []
        for word in text.split(whereSeparator: \.isWhitespace).map(String.init) {
            if let last = lines.last, last.unicodeScalars.count + 1 + word.unicodeScalars.count <= chars {
                lines[lines.count - 1] += " " + word
            } else {
                lines.append(word)
            }
        }
        return stride(from: 0, to: lines.count, by: subtitleLinesMax).map {
            lines[$0..<min(lines.count, $0 + subtitleLinesMax)].joined(separator: "\n")
        }
    }

    private static let quoted = try! NSRegularExpression(pattern: "[\"“„]([^\"“”„]{2,})[\"”“]")

    private static func words(_ text: String) -> String { text.split(whereSeparator: \.isWhitespace).joined(separator: " ") }

    /// Jeder gesprochene Satz des Schnitts mit Anfang und Ende auf der Zeitleiste (wie studio.subtitle_lines): Clips von
    /// Sprecher-Szenen, Videos mit Satz, Sätze aus der Originalaufnahme (Windows, `transcripts`). Stumme Spuren und Clips
    /// zählen nicht.
    static func subtitleLines(_ p: StudioProject) -> [(start: Double, end: Double, text: String)] {
        var byTake: [String: StudioScene] = [:]
        for s in p.scenes { for a in s.takes { byTake[a] = s } }
        let byID = Dictionary(p.scenes.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        let silent = Set(p.tracks.filter(\.isMuted).map(\.id))
        let transcripts = p.extra["transcripts"]?.objectValue ?? [:]
        let heardLinks = Set(p.clips.filter { transcripts[$0.id] != nil }.compactMap(\.link))
        var out: [(start: Double, end: Double, text: String)] = []
        var previousEnd = 0.0
        for c in p.clips.enumerated().sorted(by: { ($0.element.start, $0.offset) < ($1.element.start, $1.offset) }).map(\.element) {
            if silent.contains(c.track) || c.muted || transcripts[c.id] != nil { continue }
            if let link = c.link, heardLinks.contains(link) { continue }
            guard let s = c.sceneID.flatMap({ byID[$0] }) ?? byTake[c.assetID] else { continue }
            var text = ""
            if s.lane == "voice" {
                text = s.prompt
            } else if s.lane == "video" {
                text = s.params["audio_from"]?.stringValue.flatMap { byID[$0]?.prompt } ?? ""
                if text.isEmpty {
                    let ns = s.prompt as NSString
                    text = quoted.matches(in: s.prompt, range: NSRange(location: 0, length: ns.length))
                        .map { ns.substring(with: $0.range(at: 1)) }.joined(separator: " ")
                }
            }
            text = words(text)
            guard !text.isEmpty else { continue }
            let start = Studio.seconds(c.start), stop = Studio.seconds(c.end)
            // Lesedauer: rund 2,5 Wörter je Sekunde plus Luft, nie über den Clip hinaus
            let count = Double(text.split(separator: " ").count)
            let end = min(stop, start + max(1.5, count / 2.5 + 0.8))
            if let last = out.last, last.text == text, start - max(last.end, previousEnd) < 0.5 {
                out[out.count - 1].end = max(last.end, end)  // geschnittener Clip, derselbe Satz als Ton und Bild: einmal
            } else {
                out.append((start, end, text))
            }
            previousEnd = stop
        }
        let clips = Dictionary(p.clips.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        for (id, transcript) in transcripts {
            guard let c = clips[id], !c.muted, !silent.contains(c.track) else { continue }
            let from = Studio.seconds(c.inPoint), to = Studio.seconds(c.outPoint), at = Studio.seconds(c.start)
            for line in transcript["lines"]?.arrayValue ?? [] {
                guard let v = line.arrayValue, v.count == 3, let a = v[0].doubleValue, let b = v[1].doubleValue,
                      let text = v[2].stringValue, !text.isEmpty else { continue }
                let x = max(a, from), y = min(b, to)
                if y - x >= 0.2 { out.append((at + (x - from) / c.speed, at + (y - from) / c.speed, text)) }
            }
        }
        return out.enumerated().sorted { ($0.element.start, $0.offset) < ($1.element.start, $1.offset) }.map(\.element)
    }

    /// Untertitel einblenden: jeder gesprochene Satz wird ein Textblock mit der Vorlage „Untertitel“ auf einer eigenen
    /// Textspur. Ersetzt früher so angelegte; von Hand geänderte Texte kommen wieder an ihren Satz.
    static func textSubtitles(_ p: inout StudioProject, _ a: StudioParams, _ env: StudioEnvironment) throws -> JSONValue {
        let lines = subtitleLines(p)
        guard !lines.isEmpty else {
            throw StudioError(t("Im Schnitt spricht niemand: keine Sprecher-Szene und kein Video mit Satz.",
                                "Nobody speaks in the edit: no narrator scene and no video with a line."))
        }
        let w = Double(p.settings.width), h = Double(p.settings.height)
        let portrait = h > w
        let size = (a["size"].map { !$0.isNull } ?? false) ? try number(a["size"], 0.01, 0.2, "size") : (portrait ? 0.034 : 0.05)
        let y = (a["y"].map { !$0.isNull } ?? false) ? try number(a["y"], 0, 1, "y") : (portrait ? 0.8 : 0.86)
        // Zeichen je Zeile: 86 % der Bildbreite, ein Zeichen im Mittel gut eine halbe Schrifthöhe breit
        let chars = max(12, Int(w * 0.86 / (size * h * 0.52)))
        let old = p.texts.filter { $0.auto == "subtitles" }
        var track = old.first?.track
        var fixed: [String: [String]] = [:]
        for x in old.sorted(by: { $0.start < $1.start }) {
            if let auto = x.autoText, !auto.isEmpty, x.text != auto { fixed[auto, default: []].append(x.text) }
        }
        p.texts.removeAll { $0.auto == "subtitles" }
        if track == nil || p.texts.contains(where: { $0.track == track }) {
            track = try trackAdd(&p, ["kind": .string("text")], env)["id"]?.stringValue
        }
        var fields = StudioTextPresets.builtIn.first { $0.id == "subtitle" }?.look ?? [:]
        fields["size"] = .double(size)
        fields["y"] = .double(y)
        let frame = p.frameTicks
        var made: [StudioText] = []
        for line in lines {
            let parts = subtitleChunks(line.text, chars: chars)
            let counts = parts.map { max(1, $0.split(whereSeparator: \.isWhitespace).count) }
            let total = Double(counts.reduce(0, +))
            var at = line.start
            for (part, n) in zip(parts, counts) {
                let span = (line.end - line.start) * Double(n) / total
                var begin = Studio.ticks(at)
                // Sätze, die sich überlappen (Sprecher über einem Video mit Satz): der vorige endet, wo dieser beginnt
                if let last = made.last, last.end > begin {
                    if begin - last.start >= frame {
                        made[made.count - 1].duration = begin - last.start
                    } else {
                        begin = last.end
                    }
                }
                var x = StudioText(id: Studio.newID("tx"), track: track ?? "", start: begin,
                                   duration: max(frame, Studio.ticks(at + span) - begin))
                try textFields(&x, fields)
                x.auto = "subtitles"
                x.autoText = part
                x.text = part
                if var list = fixed[part], !list.isEmpty {
                    x.text = list.removeFirst()
                    fixed[part] = list
                }
                made.append(x)
                at += span
            }
        }
        p.texts += made
        p.sortTexts()
        return .object(["track": .string(track ?? ""), "count": .int(made.count)])
    }

    /// Zeilen fürs SRT: die Untertitel-Blöcke einer sichtbaren Textspur, wie sie im Bild stehen, sonst die Sätze
    static func srtLines(_ p: StudioProject) -> [(start: Double, end: Double, text: String)] {
        let hidden = Set(p.tracks.filter { $0.kind == "text" && $0.isHidden }.map(\.id))
        let blocks = p.texts.filter {
            $0.auto == "subtitles" && !hidden.contains($0.track) && !$0.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        }
        guard blocks.isEmpty else {
            return blocks.sorted { $0.start < $1.start }.map {
                (Studio.seconds($0.start), Studio.seconds($0.end), $0.text.trimmingCharacters(in: .whitespacesAndNewlines))
            }
        }
        return subtitleLines(p)
    }

    static func srt(_ lines: [(start: Double, end: Double, text: String)]) -> String {
        func stamp(_ x: Double) -> String {
            let ms = Int((x * 1000).rounded(.toNearestOrEven))
            return String(format: "%02d:%02d:%02d,%03d", ms / 3_600_000, ms / 60_000 % 60, ms / 1000 % 60, ms % 1000)
        }
        return lines.enumerated().map { "\($0.offset + 1)\n\(stamp($0.element.start)) --> \(stamp($0.element.end))\n\($0.element.text)\n" }
            .joined(separator: "\n")
    }
}
