import CoreGraphics
import Foundation

/// Fassung in anderem Format, wie studio.reformat und reframe_tools.py unter Windows: ein neues Projekt mit denselben Karten, Szenen,
/// Stimmen, Texten und Markern; jede Bildszene bekommt einen Ausschnitt ihres abgenommenen Bildes. Neu erzeugte Startbilder erfänden
/// das Motiv neu und ein erweitertes wiederholte es, ein Ausschnitt erfindet nichts. Geschärft wird er mit SeedVR2, auf der gewählten
/// Remote-GPU, wenn sie läuft, sonst auf diesem Mac.
enum StudioReframe {
    struct Format: Sendable, Equatable {
        let id: String, width: Int, height: Int
        let de: String, en: String
        var label: String { t(de, en) }
    }

    static let formats = [
        Format(id: "9:16", width: 1080, height: 1920, de: "Hochformat 9:16 (Shorts, Reels, TikTok)", en: "Portrait 9:16 (Shorts, Reels, TikTok)"),
        Format(id: "4:5", width: 1080, height: 1350, de: "4:5 (Instagram)", en: "4:5 (Instagram)"),
        Format(id: "1:1", width: 1080, height: 1080, de: "Quadrat 1:1", en: "Square 1:1"),
        Format(id: "16:9", width: 1920, height: 1080, de: "Querformat 16:9", en: "Landscape 16:9"),
    ]

    private static func same(_ f: Format, _ s: StudioSettings) -> Bool {
        abs(Double(f.width) / Double(f.height) - Double(s.width) / Double(max(1, s.height))) < 0.01
    }

    /// Was das Menü anbietet: alles außer dem Seitenverhältnis, das das Projekt schon hat
    static func offered(_ p: StudioProject?) -> [Format] { formats.filter { f in p.map { !same(f, $0.settings) } ?? true } }

    // MARK: Der Ausschnitt

    /// Was am Rand des Ausschnitts liegt: Angeschnittenes erfindet das Videomodell, sobald es ins Bild kommt
    struct Cut: Sendable, Equatable {
        var start = false, end = false, facesOutside = false
        var any: Bool { start || end || facesOutside }

        init(start: Bool = false, end: Bool = false, facesOutside: Bool = false) { (self.start, self.end, self.facesOutside) = (start, end, facesOutside) }

        init(_ v: JSONValue?) { self.init(start: v?["start"]?.boolValue ?? false, end: v?["end"]?.boolValue ?? false, facesOutside: v?["faces_outside"]?.boolValue ?? false) }

        var json: JSONValue { .object(["start": .bool(start), "end": .bool(end), "faces_outside": .bool(facesOutside)]) }
    }

    struct Window: Sendable, Equatable {
        /// Achse, auf der sich der Ausschnitt verschieben lässt: x, y oder none
        var axis: String
        var x = 0, y = 0, w: Int, h: Int
        let cols: Int, rows: Int
        /// Lage auf dieser Achse, 0 = links bzw. oben, 1 = rechts bzw. unten
        var center = 0.5
        var cut = Cut()
        var auto = true

        var json: JSONValue {
            .object(["x0": .int(x), "y0": .int(y), "w": .int(w), "h": .int(h), "axis": .string(axis), "center": .double(center), "cut": cut.json])
        }
    }

    struct Head: Sendable { var x: Double, y: Double, w: Double, h: Double, score: Double }

    private static let workSide = 512.0     // Arbeitsgröße der Kantenkarte
    private static let faceShare = 0.6      // Anteil aller Gesichter am Gewicht, der Rest sind Kanten
    private static let faceCenter = 0.6     // Abzug für Gesichter am Bildrand
    private static let centerPull = 0.4     // Abzug am Ende des Schiebewegs
    private static let edgeBand = 0.03      // Prüfstreifen an jedem Rand des Ausschnitts
    private static let edgeBusy = 1.6       // so viel mehr Kante als im Mittel gilt als angeschnittenes Motiv

    private static func round(_ v: Double) -> Int { Int(v.rounded(.toNearestOrEven)) }

    /// Der größte Ausschnitt mit dem Seitenverhältnis tw:th, gerade Kantenlängen
    static func frame(_ w: Int, _ h: Int, _ tw: Int, _ th: Int) -> (axis: String, w: Int, h: Int) {
        let aspect = Double(tw) / Double(th), own = Double(w) / Double(h)
        if own > aspect + 1e-3 { return ("x", min(w, round(Double(h) * aspect / 2) * 2), h - h % 2) }
        if own < aspect - 1e-3 { return ("y", w - w % 2, min(h, round(Double(w) / aspect / 2) * 2)) }
        return ("none", w - w % 2, h - h % 2)
    }

    /// Graubild, über Flächen verkleinert
    private static func small(_ image: CGImage) -> FaceTrack.Plane? {
        let w = image.width, h = image.height, scale = min(1, workSide / Double(max(w, h)))
        guard let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4, space: VideoColor.sRGB,
                                  bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        guard let px = ctx.data?.assumingMemoryBound(to: UInt8.self) else { return nil }
        let line = ctx.bytesPerRow, sw = max(1, round(Double(w) * scale)), sh = max(1, round(Double(h) * scale))
        // je Zielpixel: erste Quelle und ihre Anteile
        func shares(_ n: Int, _ m: Int) -> [(from: Int, k: [Float])] {
            let s = Double(n) / Double(m)
            return (0 ..< m).map { i in
                let a = Double(i) * s, b = min(Double(n), a + s), from = Int(a), to = min(n - 1, Int((b - 1e-9).rounded(.down)))
                let k = (from ... max(from, to)).map { Float(min(b, Double($0 + 1)) - max(a, Double($0))) }, sum = k.reduce(0, +)
                return (from, k.map { $0 / sum })
            }
        }
        let xs = shares(w, sw), ys = shares(h, sh), out = FaceTrack.Plane(sw, sh)
        var row = [Float](repeating: 0, count: sw)
        for (y, s) in ys.enumerated() {
            for (j, ky) in s.k.enumerated() {
                let src = px + (s.from + j) * line
                for x in 0 ..< sw {
                    var v: Float = 0
                    for (i, kx) in xs[x].k.enumerated() {
                        let q = src + (xs[x].from + i) * 4
                        v += kx * (0.299 * Float(q[0]) + 0.587 * Float(q[1]) + 0.114 * Float(q[2]))
                    }
                    row[x] = v
                }
                for x in 0 ..< sw { out.v[y * sw + x] += ky * row[x] }
            }
        }
        return out
    }

    /// Kanten je Spalte (x) bzw. Zeile (y) in Pixeln des Bildes, Summe 1
    static func profile(_ image: CGImage, _ axis: String) -> [Double] {
        let n = axis == "x" ? image.width : image.height
        guard let g = small(image) else { return [Double](repeating: 1 / Double(n), count: n) }
        let (w, h) = (g.w, g.h), mag = FaceTrack.Plane(w, h)
        func at(_ x: Int, _ y: Int) -> Float {
            let cx = w == 1 ? 0 : x < 0 ? -x : x >= w ? 2 * w - 2 - x : x, cy = h == 1 ? 0 : y < 0 ? -y : y >= h ? 2 * h - 2 - y : y
            return g.v[cy * w + cx]
        }
        for y in 0 ..< h {
            for x in 0 ..< w {
                let (a, b, c) = (at(x - 1, y - 1), at(x, y - 1), at(x + 1, y - 1)), (d, e) = (at(x - 1, y), at(x + 1, y))
                let (f, i, j) = (at(x - 1, y + 1), at(x, y + 1), at(x + 1, y + 1))
                let gx = (c - a) + 2 * (e - d) + (j - f), gy = (f - a) + 2 * (i - b) + (j - c)
                mag.v[y * w + x] = (gx * gx + gy * gy).squareRoot()
            }
        }
        let soft = mag.blurred(max(1, 0.015 * Double(max(w, h)))), m = axis == "x" ? w : h
        var coarse = [Double](repeating: 0, count: m)
        for y in 0 ..< h { for x in 0 ..< w { coarse[axis == "x" ? x : y] += Double(soft.v[y * w + x]) } }
        var out = (0 ..< n).map { i -> Double in
            guard m > 1, n > 1 else { return coarse[0] }
            let at = Double(i) * Double(m - 1) / Double(n - 1), k = min(m - 2, Int(at)), f = at - Double(k)
            return coarse[k] * (1 - f) + coarse[k + 1] * f
        }
        let sum = max(out.reduce(0, +), 1e-9)
        for i in out.indices { out[i] /= sum }
        return out
    }

    /// Je möglicher Lage der Anteil der Gesichter, die ganz drin liegen, mit halbem Gewicht für den Körper darunter. Zwei Gesichter
    /// weit auseinander ergeben so den Ausschnitt um das größere statt einen dazwischen, der beide anschneidet.
    private static func faceScores(_ heads: [Head], _ axis: String, _ n: Int, _ size: Int) -> [Double] {
        let x = axis == "x", count = n - size + 1
        let weights = heads.map { f -> Double in
            let mid = (x ? f.x + f.w / 2 : f.y + f.h / 2) / Double(n)
            return max(f.w * f.h, 1) * pow(max(f.score, 0.1), 2) * max(1 - faceCenter * abs(mid - 0.5) * 2, 0.05).squareRoot()
        }
        let sum = 1.5 * weights.reduce(0, +)
        return (0 ..< count).map { i in
            let start = Double(i), stop = start + Double(size)
            return zip(heads, weights).reduce(0) { total, item in
                let (f, k) = item, a = x ? f.x : f.y, s = x ? f.w : f.h
                let lo = max(0, x ? a - 0.75 * s : a - 0.3 * s), hi = min(Double(n), x ? a + 1.75 * s : a + 6 * s)
                let inside = start <= a && a + s <= stop, over = max(0, min(stop, hi) - max(start, lo)) / max(hi - lo, 1)
                return total + k * ((inside ? 1 : 0) + 0.5 * over)
            } / sum
        }
    }

    /// Gesichter samt Stirn. Apples Rechteck beginnt an den Brauen, die Maße sind der Median aus 44 Gesichtern gegen den Finder unter Windows
    static func heads(_ image: CGImage) -> [Head] {
        FaceTrack.find(image).map {
            let w = Double($0.rect.width), y = Double($0.rect.minY), top = max(0, y - 0.2 * w)
            return Head(x: Double($0.rect.minX) + 0.05 * w, y: top, w: 0.9 * w, h: y + 0.89 * w - top, score: $0.sure)
        }
    }

    /// Wo der Ausschnitt liegt: Gesichter zählen am meisten, sonst die Stelle mit den meisten Kanten, leicht zur Mitte gezogen
    static func window(_ image: CGImage, _ tw: Int, _ th: Int, center: Double? = nil, heads given: [Head]? = nil) -> Window {
        let (w, h) = (image.width, image.height), f = frame(w, h, tw, th)
        var out = Window(axis: f.axis, w: f.w, h: f.h, cols: w, rows: h, auto: center == nil)
        guard f.axis != "none" else { return out }
        let heads = given ?? heads(image)
        let x = f.axis == "x", n = x ? w : h, size = x ? f.w : f.h, span = n - size, prof = profile(image, f.axis)
        var start = 0
        if let center {
            start = round(min(max(center, 0), 1) * Double(span))
        } else {
            var before = [0.0]
            for v in prof { before.append(before[before.count - 1] + v) }
            let share = heads.isEmpty ? 0 : faceShare, faces = heads.isEmpty ? [] : faceScores(heads, f.axis, n, size)
            var best = -Double.infinity
            for i in 0 ... span {
                let score = (1 - share) * (before[i + size] - before[i]) + (faces.isEmpty ? 0 : share * faces[i])
                let v = score * (1 - centerPull * abs(Double(i) / Double(max(span, 1)) - 0.5) * 2)
                if v > best { (best, start) = (v, i) }
            }
        }
        start = max(0, min(span, start))
        if x { out.x = start } else { out.y = start }
        out.center = span > 0 ? (Double(start) / Double(span) * 10_000).rounded(.toNearestOrEven) / 10_000 : 0.5
        let band = max(2, Int(edgeBand * Double(size))), mean = prof[start ..< start + size].reduce(0, +) / Double(size)
        func busy(_ lo: Int) -> Bool { prof[lo ..< lo + band].reduce(0, +) / Double(band) > edgeBusy * mean }
        let spans = heads.map { x ? ($0.x, $0.x + $0.w) : ($0.y, $0.y + $0.h) }, a = Double(start), b = Double(start + size)
        func through(_ line: Double) -> Bool { spans.contains { $0.0 < line && line < $0.1 } }
        out.cut = Cut(start: busy(start) || through(a), end: busy(start + size - band) || through(b),
                      facesOutside: !spans.isEmpty && !spans.contains { a <= $0.0 && $0.1 <= b })
        return out
    }

    // MARK: Bilder der Vorlage

    private static func picture(_ id: String?) -> String? {
        guard let id, !id.isEmpty, let r = AssetSnapshot.shared.get(id), r.kind != "mesh", !StudioMaterial.isVideo(r), !StudioMaterial.isAudio(r),
              FileManager.default.fileExists(atPath: AssetStore.shared.fileURL(r.filename).path) else { return nil }
        return id
    }

    /// Das abgenommene Bild einer Szene: bei Videoszenen das Startbild des gewählten Takes, sonst das der Szene, sonst ein Bild des Takes
    /// an seinem Einstieg im Schnitt; bei Standbildern der Take selbst. nil = nichts Abgenommenes
    static func source(_ p: StudioProject, _ s: StudioScene, into pid: String) async throws -> String? {
        if s.kind == "image" { return picture(s.take) }
        let take = s.take.flatMap { AssetSnapshot.shared.get($0) }
        if let id = picture(take?.meta["image_asset_id"]?.stringValue) ?? picture(s.params["image_asset_id"]?.stringValue) { return id }
        guard let take, StudioMaterial.isVideo(take) else { return nil }
        let clip = p.clips.first { $0.sceneID == s.id && $0.assetID == take.id && $0.track.hasPrefix("V") }
        let sec = clip.map { Studio.seconds($0.inPoint) } ?? ClipInfo.leadIn(take)
        let image = try await FaceFix.frame(AssetStore.shared.masterURL(take) ?? AssetStore.shared.fileURL(take.filename), seconds: sec)
        let title = Studio.brief(s.title), at = String(format: "%.2f", sec)
        return try await AssetStore.shared.addStudioImage(
            png: ImageFiles.pngData(image),
            label: t("Bild bei \(at.replacingOccurrences(of: ".", with: ",")) s von „\(title)“", "Frame at \(at) s of \"\(title)\""),
            meta: ["studio_still_of": .string(take.id), "media_s": .double((sec * 10_000).rounded() / 10_000), "studio_project": .string(pid)]).id
    }

    struct Strip: Sendable { let source: String, asset: String, window: Window }

    /// Ausschnitt im Format des Projekts als neues Bild, noch nicht geschärft
    static func strip(_ source: String, _ p: StudioProject, title: String, center: Double? = nil) async throws -> Strip {
        guard let r = AssetSnapshot.shared.get(source) else { throw StudioError(t("Unbekanntes Asset: \(source)", "Unknown asset: \(source)"), notFound: true) }
        let url = AssetStore.shared.fileURL(r.filename), (tw, th) = (p.settings.width, p.settings.height)
        let (png, win) = try await Task.detached(priority: .userInitiated) { () -> (Data, Window) in
            let image = try ImageFiles.load(url), win = window(image, tw, th, center: center)
            guard let part = image.cropping(to: CGRect(x: win.x, y: win.y, width: win.w, height: win.h)) else {
                throw StudioError(t("Ausschnitt nicht möglich: \(url.lastPathComponent)", "Cannot cut the frame: \(url.lastPathComponent)"))
            }
            return (try ImageFiles.pngData(part), win)
        }.value
        let title = Studio.brief(title)
        var meta: [String: JSONValue] = ["studio_reframe_of": .string(source), "window": win.json, "studio_project": .string(p.id)]
        if let badge = r.meta["badge_model"] { meta["badge_model"] = badge }
        let made = try await AssetStore.shared.addStudioImage(
            png: png, label: t("Ausschnitt \(tw) × \(th) aus „\(title)“", "\(tw) × \(th) crop of \"\(title)\""), meta: meta)
        return Strip(source: source, asset: made.id, window: win)
    }

    // MARK: Schärfen

    enum Place: Equatable { case mac, server(String) }

    /// Wo geschärft wird: auf der gewählten Remote-GPU, wenn sie läuft und SeedVR2 dort liegt, sonst auf diesem Mac. Angehalten wird sie
    /// nur gestartet, wenn SeedVR2 hier fehlt.
    static func sharpener() -> Place? {
        let there = RemoteStore.shared.active.flatMap { a in a.usable && RemoteModels.shared.ready(a.id).contains { $0.kind == "upscale" } ? a.id : nil }
        if let there, RemoteSnapshot.shared.isConnected(there) || !HelperModel.sharpen.installed { return .server(there) }
        return HelperModel.sharpen.installed ? .mac : nil
    }

    private static func sharpen(_ s: Strip, _ p: StudioProject, scene: String, token: String, end: Bool, on place: Place) async throws -> JobRecord {
        let up = max(Double(p.settings.width) / Double(max(1, s.window.w)), Double(p.settings.height) / Double(max(1, s.window.h)))
        let scale = (min(4, max(1, up)) * 1000).rounded(.toNearestOrEven) / 1000
        let body: [String: JSONValue] = ["image_asset_id": .string(s.asset), "repair": .bool(false), "colorize": .bool(false), "sharpen": .bool(true),
                                         "scale": .double(scale)]
        var label: [String: JSONValue] = ["studio_project": .string(p.id), "studio_reframe": .string(scene), "studio_reframe_token": .string(token)]
        if end { label["studio_reframe_end"] = .bool(true) }
        if case .server(let id) = place { return try await RemoteRoutes.generate(id, "/api/image/restore", body, project: p.id, label: label) }
        return await JobQueue.shared.submitRestore(try RestoreJobRequest.parse(.object(body.merging(label) { _, new in new })))
    }

    /// Den Ausschnitt an der Szene vermerken und schärfen; ohne SeedVR2 gilt er ungeschärft, mit Hinweis
    @discardableResult
    static func apply(_ store: StudioStore, _ pid: String, scene: String, _ start: Strip, end: Strip?, sharpen wanted: Bool) async throws -> (strip: String, job: String?) {
        let token = Studio.newID("rf"), place = wanted ? sharpener() : nil
        let missing = wanted && place == nil ? t("Nicht geschärft: Dafür fehlt SeedVR2 (unter „Modelle“ laden, dann hier neu schneiden).",
                                                 "Not sharpened: SeedVR2 is missing (download it under \"Models\", then cut again here).") : nil
        let p = try await store.update(pid) { q in
            guard let i = q.scenes.firstIndex(where: { $0.id == scene }) else { throw StudioError(t("Unbekannte Szene: \(scene)", "Unknown scene: \(scene)"), notFound: true) }
            let w = start.window
            var info: [String: JSONValue] = [
                "source": .string(start.source), "strip": .string(start.asset), "token": .string(token), "center": .double(w.center),
                "box": .array([w.x, w.y, w.w, w.h].map(JSONValue.int)), "size": .array([.int(w.cols), .int(w.rows)]), "axis": .string(w.axis),
                "cut": w.cut.json, "auto": .bool(w.auto), "sharp": .null,
            ]
            if let missing { info["unsharp"] = .string(missing) }
            if let end { info["end"] = .object(["source": .string(end.source), "strip": .string(end.asset), "sharp": .null, "cut": end.window.cut.json]) }
            q.scenes[i].params["reframe"] = .object(info)
            if place == nil {
                set(&q.scenes[i], start.asset)
                if let end { q.scenes[i].params["end_image_asset_id"] = .string(end.asset) }
            }
            return true
        }
        guard let place else { return (start.asset, nil) }
        do {
            let first = try await sharpen(start, p, scene: scene, token: token, end: false, on: place)
            var last: JobRecord?
            if let end { last = try await sharpen(end, p, scene: scene, token: token, end: true, on: place) }
            let ending = last?.id
            _ = try await store.update(pid) { q in
                guard let i = q.scenes.firstIndex(where: { $0.id == scene }), var info = q.scenes[i].params["reframe"]?.objectValue,
                      info["token"]?.stringValue == token else { return false }
                info["job"] = .string(first.id)
                if let ending, var e = info["end"]?.objectValue {
                    e["job"] = .string(ending)
                    info["end"] = .object(e)
                }
                q.scenes[i].params["reframe"] = .object(info)
                return true
            }
            return (start.asset, first.id)
        } catch {
            // Server weg oder Modell gerade gelöscht: Der Ausschnitt gilt trotzdem, statt die Szene ohne Startbild zu lassen
            let why = error.localizedDescription
            _ = try await store.update(pid) { q in
                guard let i = q.scenes.firstIndex(where: { $0.id == scene }), var info = q.scenes[i].params["reframe"]?.objectValue,
                      info["token"]?.stringValue == token else { return false }
                info["unsharp"] = .string(t("Nicht geschärft: \(why.prefix(200))", "Not sharpened: \(why.prefix(200))"))
                q.scenes[i].params["reframe"] = .object(info)
                set(&q.scenes[i], start.asset)
                if let end { q.scenes[i].params["end_image_asset_id"] = .string(end.asset) }
                return true
            }
            return (start.asset, nil)
        }
    }

    /// Das fertige Bild einsetzen: bei Videoszenen als Startbild, bei Standbildern als Take
    private static func set(_ s: inout StudioScene, _ id: String) {
        if s.kind == "image" {
            s.takes = s.takes.filter { $0 != id } + [id]
            s.take = id
        } else {
            s.params["image_asset_id"] = .string(id)
        }
    }

    // MARK: Aufträge

    /// Auftrag, der gerade das Start- oder Endbild schärft
    static func run(_ s: StudioScene) -> String? { open(s).first }

    static func isOpen(_ s: StudioScene) -> Bool { run(s) != nil }

    private static func open(_ s: StudioScene) -> [String] {
        guard let crop = s.params["reframe"] else { return [] }
        return [crop, crop["end"]].compactMap { x in
            guard let x, let job = x["job"]?.stringValue, !job.isEmpty, x["sharp"]?.stringValue == nil, x["unsharp"]?.stringValue == nil else { return nil }
            return job
        }
    }

    struct Ended: Sendable { var file: String?; var error: String? }

    /// Beendete Schärf-Aufträge eines Projekts nach ihrer Kennung; was noch rechnet, fehlt
    static func ended(_ p: StudioProject) async -> [String: Ended] {
        var out: [String: Ended] = [:]
        for id in p.scenes.flatMap(open) {
            if let job = await JobQueue.shared.job(id) {
                guard job.isFinished else { continue }
                out[id] = job.status == "done" && !job.assetIDs.isEmpty ? Ended(file: job.assetIDs[0])
                    : Ended(error: job.status == "error" ? job.error ?? t("Fehlgeschlagen.", "Failed.") : t("abgebrochen", "cancelled"))
            } else {  // Auftrag dieses Macs aus einem früheren Lauf der App
                let file = await AssetStore.shared.assets(ofJob: id).first?.id
                out[id] = Ended(file: file, error: file == nil ? t("abgebrochen", "cancelled") : nil)
            }
        }
        return out
    }

    /// Beendetes an der Szene eintragen. Scheiterte das Schärfen, gilt der Ausschnitt ungeschärft, mit Grund
    static func settle(_ s: inout StudioScene, _ ended: [String: Ended]) -> Bool {
        guard !ended.isEmpty, var info = s.params["reframe"]?.objectValue else { return false }
        var changed = false
        func done(_ part: inout [String: JSONValue]) -> String? {
            guard let job = part["job"]?.stringValue, let e = ended[job], part["sharp"]?.stringValue == nil, part["unsharp"]?.stringValue == nil else { return nil }
            changed = true
            if let file = e.file {
                part["sharp"] = .string(file)
                return file
            }
            let why = (e.error ?? "").prefix(200)
            part["unsharp"] = .string(t("Nicht geschärft: \(why)", "Not sharpened: \(why)"))
            return part["strip"]?.stringValue.flatMap { AssetSnapshot.shared.get($0) == nil ? nil : $0 }
        }
        if let id = done(&info) { set(&s, id) }
        if var end = info["end"]?.objectValue {
            if let id = done(&end) { s.params["end_image_asset_id"] = .string(id) }
            info["end"] = .object(end)
        }
        if changed { s.params["reframe"] = .object(info) }
        return changed
    }

    // MARK: Die neue Fassung

    /// Was in der neuen Fassung nicht mehr passt: Bilder und Flächen im alten Format, feste Maße, Freigaben der alten Takes
    private static let dropped = ["image_asset_id", "end_image_asset_id", "guide_asset_id", "way_kept", "width", "height", "print_boxes",
                                  "print_mask_asset_id", "take_ok"]

    /// Das neue Projekt aus dem alten, noch ohne Ausschnitte
    static func copy(_ src: StudioProject, as made: StudioProject, _ f: Format) -> StudioProject {
        var q = made
        q.settings = src.settings
        (q.settings.width, q.settings.height) = (f.width, f.height)
        q.characters = src.characters
        q.markers = src.markers
        q.tracks = src.tracks
        q.clips = src.clips.filter { !$0.track.hasPrefix("V") }
        for i in q.clips.indices { q.clips[i].link = nil }
        let kept = Set(q.clips.map(\.assetID))
        q.media = src.media.filter { kept.contains($0.key) }
        // Schrift ist ein Anteil der Bildhöhe: im Hochformat sonst dreimal so breit wie im Querformat
        let own = Double(src.settings.width) / Double(max(1, src.settings.height)), k = min(3, max(0.3, (Double(f.width) / Double(f.height) / own).squareRoot()))
        q.texts = src.texts
        for i in q.texts.indices { q.texts[i].size = (min(0.5, max(0.004, q.texts[i].size * k)) * 10_000).rounded(.toNearestOrEven) / 10_000 }
        q.scenes = src.scenes
        for i in q.scenes.indices where q.scenes[i].lane == "video" {  // Stimme, Musik, Klang behalten ihre Takes: Ton passt in jedes Format
            (q.scenes[i].take, q.scenes[i].takes, q.scenes[i].error, q.scenes[i].jobs, q.scenes[i].waitingFor) = (nil, [], nil, [], nil)
            for key in ["cancelled", "last_job", StudioStartRun.key, StudioStartRun.made] { q.scenes[i].extra[key] = nil }
            for key in dropped { q.scenes[i].params[key] = nil }
        }
        q.extra["reformat_of"] = .object(["project": .string(src.id), "format": .string(f.id)])
        return q
    }

    /// Neues Projekt in einem anderen Format. Die Ausschnitte laufen im Hintergrund weiter; Videos rechnet es nicht.
    static func reformat(_ store: StudioStore, _ pid: String, format: String, name: String = "", sharpen: Bool = true) async throws -> (project: StudioProject, scenes: Int) {
        guard let f = formats.first(where: { $0.id == format }) else {
            let known = formats.map(\.id).joined(separator: ", ")
            throw StudioError(t("Unbekanntes Format: \(format) (möglich: \(known))", "Unknown format: \(format) (possible: \(known))"))
        }
        let src = try await StudioGenerator.shared.refresh(store, pid)
        guard !same(f, src.settings) else { throw StudioError(t("Das Projekt hat schon dieses Format.", "The project already has this format.")) }
        let wish = name.trimmingCharacters(in: .whitespacesAndNewlines)
        let made = try await store.create(name: wish.isEmpty ? "\(src.name) · \(f.id)" : wish, width: f.width, height: f.height, fps: src.settings.fps)
        let q = copy(src, as: made, f)
        try await store.put(q)
        begin(store, src, q.id, sharpen: sharpen)
        return (q, q.scenes.filter { $0.lane == "video" }.count)
    }

    private static let lock = NSLock()
    nonisolated(unsafe) private static var working: Set<String> = []

    /// Schneidet die App gerade die Startbilder dieses Projekts zu?
    static func isCutting(_ pid: String) -> Bool { lock.withLock { working.contains(pid) } }

    private static func begin(_ store: StudioStore, _ src: StudioProject, _ pid: String, sharpen: Bool) {
        guard lock.withLock({ working.insert(pid).inserted }) else { return }
        let lang = Lang.current
        Task.detached {
            await Lang.$request.withValue(lang) { await cutAll(store, src, pid, sharpen: sharpen) }
            _ = lock.withLock { working.remove(pid) }
        }
    }

    /// Beim Öffnen: Ausschnitte nachholen, die ein Beenden der App unterbrochen hat
    static func resume(_ store: StudioStore, _ p: StudioProject) async {
        guard let of = p.extra["reformat_of"], of["crops_done"]?.boolValue != true, let from = of["project"]?.stringValue,
              let src = try? await store.load(from) else { return }
        begin(store, src, p.id, sharpen: true)
    }

    /// Alle Bildszenen nacheinander zuschneiden (je Bild unter einer Sekunde, dazu SeedVR2 in der Warteschlange)
    private static func cutAll(_ store: StudioStore, _ src: StudioProject, _ pid: String, sharpen: Bool) async {
        guard let q = try? await store.load(pid) else { return }
        func note(_ scene: String, _ info: [String: JSONValue]) async {
            _ = try? await store.update(pid) { p in
                guard let i = p.scenes.firstIndex(where: { $0.id == scene }) else { return false }
                p.scenes[i].params["reframe"] = .object(info)
                return true
            }
        }
        for s in q.scenes where s.lane == "video" && s.params["reframe"] == nil {
            guard let old = src.scenes.first(where: { $0.id == s.id }) else { continue }
            do {
                guard let from = try await source(src, old, into: pid) else {
                    await note(s.id, ["skipped": .bool(true)])  // nichts Abgenommenes: bleibt ohne Startbild
                    continue
                }
                let start = try await strip(from, q, title: s.title)
                // an derselben Stelle wie das Startbild, sonst wanderte das Bild im Clip zur Seite
                var end: Strip?
                if let id = picture(old.params["end_image_asset_id"]?.stringValue) { end = try await strip(id, q, title: s.title, center: start.window.center) }
                try await apply(store, pid, scene: s.id, start, end: end, sharpen: sharpen)
            } catch {
                await note(s.id, ["error": .string(String(error.localizedDescription.prefix(300)))])
            }
        }
        _ = try? await store.update(pid) { p in
            var of = p.extra["reformat_of"]?.objectValue ?? [:]
            of["crops_done"] = .bool(true)
            p.extra["reformat_of"] = .object(of)
            return true
        }
    }

    /// Den Ausschnitt einer Szene neu setzen: center 0 bis 1 entlang der Schiebeachse, nil = selbst wählen
    static func again(_ store: StudioStore, _ pid: String, scene: String, center: Double? = nil, sharpen: Bool = true) async throws -> (strip: String, job: String?) {
        let p = try await store.load(pid)
        guard let s = p.scenes.first(where: { $0.id == scene }) else { throw StudioError(t("Unbekannte Szene: \(scene)", "Unknown scene: \(scene)"), notFound: true) }
        guard let info = s.params["reframe"], let from = info["source"]?.stringValue else {
            throw StudioError(t("Diese Szene stammt nicht aus „Fassung in anderem Format“.", "This scene does not come from \"Version in another format\"."))
        }
        let start = try await strip(from, p, title: s.title, center: center)
        var end: Strip?
        if let id = picture(info["end"]?["source"]?.stringValue) { end = try await strip(id, p, title: s.title, center: start.window.center) }
        // Was noch am alten Ausschnitt schärft, braucht niemand mehr
        for job in open(s) { _ = try? await JobQueue.shared.cancel(job) }
        return try await apply(store, pid, scene: scene, start, end: end, sharpen: sharpen)
    }
}
