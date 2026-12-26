import Foundation

/// Prüfschritt vor der Auswahl eines Takes: Bewegt sich das Bild, steht der Anfang, sind die Gesichter groß genug, springt der
/// Übergang? Grenzen und Hinweise wie unter Windows (`studio.take_flags`, `image_face_flags`), die Messungen liegen an gleicher
/// Stelle in den Angaben des Assets (`check`, `faces`, `seam`), auch die eines Servers.
enum TakeCheck {
    static let version = 3, imageVersion = 1
    private static let still = 0.3, stillPart = 0.2, top = 1.2, topPart = 0.6, rimStill = 0.15, frozen = 0.15, slowStart = 0.5
    /// YuNet (Windows, Server) und Vision (dieser Mac) sind sich unterschiedlich sicher
    private static let sure = 0.84, sureImage = 0.8
    private static let seamStep = 2.5, seamJump = 3.0

    struct Flag: Equatable {
        let code: String
        var warn = true
        var value: Double?
        var parts: [Int] = []
        var count = 0
    }

    // MARK: Bewerten

    static func flags(_ check: JSONValue?, lead: Double = 0) -> [Flag] {
        guard let m = check?.objectValue?["motion"]?.objectValue else { return [] }
        func n(_ k: String) -> Double { m[k]?.doubleValue ?? 0 }
        func list(_ k: String) -> [Double] { (m[k]?.arrayValue ?? []).compactMap(\.doubleValue) }
        var out: [Flag] = []
        let quiet = n("mid") < still && n("rim") < still
        let small = quiet && n("top") >= top  // nur ein kleines Motiv bewegt sich: Dafür zählen seine eigenen Werte
        if quiet && !small {
            out.append(Flag(code: "still", value: round2(max(n("mid"), n("rim")))))
        } else {
            let parts = small ? list("top_thirds") : zip(list("mid_thirds"), list("rim_thirds")).map { max($0, $1) }
            let low = parts.indices.filter { parts[$0] < (small ? topPart : stillPart) }
            if !low.isEmpty { out.append(Flag(code: "still_part", value: round2(low.map { parts[$0] }.min() ?? 0), parts: low)) }
            if n("rim") < rimStill { out.append(Flag(code: "rim_still", warn: false, value: round2(n("rim")))) }
        }
        if n("frozen") >= frozen { out.append(Flag(code: "frozen", value: round2(n("frozen")))) }
        let wait = n(small ? "top_start_s" : "start_still_s") - lead  // den Vorlauf überspringt der Schnitt
        if wait >= slowStart, !out.contains(where: { $0.code == "still" }) { out.append(Flag(code: "slow_start", value: round2(wait))) }
        if let f = check?.objectValue?["faces"]?.objectValue, let eyes = f["eyes_median"]?.doubleValue, isFace(f) {
            if eyes < FaceMeasure.small { out.append(Flag(code: "small_face", value: eyes)) } else if eyes < FaceMeasure.tight { out.append(Flag(code: "tight_face", warn: false, value: eyes)) }
        }
        return out
    }

    /// Ist das, was die Messung im Clip fand, wirklich ein Gesicht?
    private static func isFace(_ f: [String: JSONValue]) -> Bool {
        if let s = f["score"]?.doubleValue { return s >= (f["by"]?.stringValue == "vision" ? Double(FaceMeasure.sure) : sure) }
        let hits = f["found"]?.intValue ?? 0
        return hits >= 2 && Double(hits) > 0.3 * Double(f["samples"]?.intValue ?? 0)
    }

    /// Augenabstände der Gesichter eines Bildes (Pixel bei 1080 Zeilen), größtes zuerst, ohne das, was nur so aussieht
    static func eyes(_ faces: JSONValue?) -> [Double] {
        (faces?.objectValue?["faces"]?.arrayValue ?? []).compactMap { f in
            guard let e = f.objectValue?["eyes_1080"]?.doubleValue else { return nil }
            return (f.objectValue?["score"]?.doubleValue ?? 1) >= sureImage || !(30..<100).contains(e) ? e : nil
        }
    }

    static func imageFlags(_ faces: JSONValue?) -> [Flag] {
        let all = eyes(faces)
        guard let main = all.first else { return [] }
        var out: [Flag] = []
        if main < FaceMeasure.small { out.append(Flag(code: "small_face", value: main)) } else if main < FaceMeasure.tight { out.append(Flag(code: "tight_face", warn: false, value: main)) }
        let side = all.dropFirst().filter { $0 < FaceMeasure.small }
        if let least = side.min(), main >= FaceMeasure.small { out.append(Flag(code: "side_faces", warn: false, value: least, count: side.count)) }
        return out
    }

    /// Übergang zum Clip davor springt sichtbar (nur der gewählte Take einer Anschluss-Szene); „So lassen“ merkt sich den Take
    static func seam(_ s: StudioScene) -> (step: Double, jump: Double)? {
        guard s.lane == "video", !(s.chainFrom ?? "").isEmpty, let take = s.take, s.params["seam_keep"]?.stringValue != take,
              let m = AssetSnapshot.shared.get(take)?.meta["seam"]?.objectValue, let step = m["step"]?.doubleValue, let jump = m["jump"]?.doubleValue,
              step >= seamStep, jump >= seamJump else { return nil }
        return (step, jump)
    }

    // MARK: Zeigen

    /// Schon gemessen? Töne und nicht Messbares zählen als geprüft
    static func measured(_ a: AssetRecord) -> Bool {
        if StudioMaterial.isVideo(a) { return a.meta["check"]?.objectValue?["version"]?.intValue == version || a.meta["check"]?.objectValue?["failed"]?.boolValue == true }
        if StudioMaterial.isAudio(a) { return true }
        return a.meta["faces"]?.objectValue?["version"]?.intValue == imageVersion
    }

    static func flags(_ a: AssetRecord) -> [Flag]? {
        if StudioMaterial.isAudio(a) {
            // Stimme aus einer Aufnahme, deren Text nicht passt: nur der Klang ist übernommen
            return a.meta["voice_reference"]?.stringValue?.hasPrefix("klang (Wortlaut") == true ? [Flag(code: "voice_text")] : nil
        }
        guard measured(a) else { return nil }
        guard StudioMaterial.isVideo(a) else { return imageFlags(a.meta["faces"]) }
        return a.meta["check"]?.objectValue?["motion"] == nil ? nil : flags(a.meta["check"], lead: a.meta["lead_in_s"]?.doubleValue ?? 0)
    }

    static func lines(_ id: String) -> [StageDesk.Line] {
        guard let a = AssetSnapshot.shared.get(id), let all = flags(a) else { return [] }
        var out = all.map { StageDesk.Line(warn: $0.warn, text: text($0)) }
        let dx = a.meta["check"]?.objectValue?["motion"]?.objectValue?["rim_dx"]?.doubleValue ?? 0
        if abs(dx) >= 0.3 {
            out.append(.init(warn: false, text: dx > 0
                ? t("Hintergrund läuft nach rechts (\(FlowFormat.num(dx, 2)) px/Bild)", "The background moves right (\(FlowFormat.num(dx, 2)) px/frame)")
                : t("Hintergrund läuft nach links (\(FlowFormat.num(-dx, 2)) px/Bild)", "The background moves left (\(FlowFormat.num(-dx, 2)) px/frame)")))
        }
        return out
    }

    /// Zeichen am Take: „⚠ 2“, „ⓘ“ (nur Angaben) oder „✓“; nil ohne Messung
    static func mark(_ id: String) -> (text: String, warn: Bool)? {
        guard let a = AssetSnapshot.shared.get(id), flags(a) != nil else { return nil }
        let all = lines(id), warns = all.filter(\.warn).count
        return warns > 0 ? ("⚠ \(warns)", true) : all.isEmpty ? ("✓", false) : ("ⓘ", false)
    }

    private static func text(_ f: Flag) -> String {
        func n(_ digits: Int = 2) -> String { FlowFormat.num(f.value ?? 0, digits) }
        func parts(_ names: [String], _ and: String) -> String { f.parts.filter(names.indices.contains).map { names[$0] }.joined(separator: and) }
        switch f.code {
        case "still": return t("Bild steht fast still (\(n()) px/Bild)", "The picture barely moves (\(n()) px/frame)")
        case "still_part":
            return t("Steht \(parts(["am Anfang", "in der Mitte", "am Ende"], " und ")) fast still", "Barely moves \(parts(["at the start", "in the middle", "at the end"], " and "))")
        case "slow_start":
            return t("Steht ab dem Einstieg \(n(1)) s still: im Schnitt später einsteigen oder mit längerem Vorlauf neu erzeugen (Projekt)",
                     "Stands still for \(n(1)) s from the in-point: start later in the edit or generate again with a longer lead-in (project)")
        case "frozen":
            let part = Int(((f.value ?? 0) * 100).rounded())
            return t("\(part) % der Bildwechsel ohne jede Bewegung (eingefroren)", "\(part) % of the frame changes without any motion (frozen)")
        case "rim_still": return t("Hintergrund steht, nur die Bildmitte bewegt sich", "The background stands still, only the middle moves")
        case "small_face":
            return t("Gesicht klein (\(n(0)) px Augenabstand): zerfällt oft, sobald sich der Kopf bewegt; näher neu erzeugen",
                     "Small face (\(n(0)) px between the eyes): often falls apart as soon as the head moves; generate it closer")
        case "tight_face":
            return t("Gesicht knapp (\(n(0)) px Augenabstand): hält bei ruhigem Kopf, Augen genau ansehen",
                     "Face on the small side (\(n(0)) px between the eyes): holds while the head stays calm, look closely at the eyes")
        case "side_faces":
            return f.count == 1
                ? t("1 kleines Nebengesicht (\(n(0)) px): im Video werden seine Augen oft defekt", "1 small face besides the main one (\(n(0)) px): its eyes often break in the video")
                : t("\(f.count) kleine Nebengesichter (ab \(n(0)) px): im Video werden ihre Augen oft defekt",
                    "\(f.count) small faces besides the main one (from \(n(0)) px): their eyes often break in the video")
        case "voice_text":
            return t("Der Text passte nicht zur Aufnahme, übernommen ist nur der Klang der Stimme. Nimm sie neu auf und lies den Text bis zum Ende.",
                     "The text did not match the recording, so only the sound of the voice was used. Record it again and read the text to the end.")
        default: return f.code
        }
    }

    /// Hinweis an einer Videoszene, wenn das größte Gesicht ihres Startbilds zu klein ist
    static func startHint(_ faces: JSONValue?) -> String? {
        let all = Dictionary(imageFlags(faces).map { ($0.code, $0) }, uniquingKeysWith: { a, _ in a })
        if let f = all["small_face"] {
            let v = Int((f.value ?? 0).rounded())
            return t("Startbild: Gesicht zu klein (Augenabstand \(v) px). Gemessen: unter 40 px zerfiel das Gesicht im Video, sobald sich der Kopf bewegte; ab etwa 70 px hielt es auch beim Singen und Brüllen. Die Einstellung näher neu erzeugen: halbnah oder näher, nur die Personen, die es braucht.",
                     "Start image: face too small (\(v) px between the eyes). Measured: under 40 px the face fell apart in the video as soon as the head moved; from about 70 px it held even while singing and shouting. Create the shot again closer: medium shot or closer, only the people it needs.")
        }
        if let f = all["tight_face"] {
            let v = Int((f.value ?? 0).rounded())
            return t("Startbild: Gesicht knapp (Augenabstand \(v) px). Das hält, wenn der Kopf ruhig bleibt; für Gesang, Brüllen oder Kopfbewegung näher heran (ab etwa 70 px hielt es in jedem gemessenen Clip).",
                     "Start image: face on the small side (\(v) px between the eyes). It holds while the head stays calm; for singing, shouting or head movement go closer (from about 70 px it held in every measured clip).")
        }
        if let f = all["side_faces"] {
            return f.count == 1
                ? t("Startbild: 1 kleines Nebengesicht. Im Video werden seine Augen oft defekt: weniger Personen, weiter weg und abgewandt, oder näher ran.",
                    "Start image: 1 small face besides the main one. Its eyes often break in the video: fewer people, further away and turned away, or move closer.")
                : t("Startbild: \(f.count) kleine Nebengesichter. Im Video werden ihre Augen oft defekt: weniger Personen, weiter weg und abgewandt, oder näher ran.",
                    "Start image: \(f.count) small faces besides the main one. Their eyes often break in the video: fewer people, further away and turned away, or move closer.")
        }
        return nil
    }

    /// Startbild in anderem Format als der Clip: Alle Wege schneiden es mittig zu. Unter 6 % bleibt es still
    static func cropHint(_ a: AssetRecord, width: Int, height: Int) -> String? {
        let faces = a.meta["faces"]?.objectValue
        guard let w = faces?["cols"]?.intValue ?? a.meta["width"]?.intValue, let h = faces?["rows"]?.intValue ?? a.meta["height"]?.intValue,
              min(w, h, width, height) > 0 else { return nil }
        let have = Double(w) / Double(h), want = Double(width) / Double(height), lost = 1 - min(have, want) / max(have, want)
        guard lost >= 0.06 else { return nil }
        let gone = Int((lost * 100).rounded())
        return have < want
            ? t("Das Startbild (\(w) × \(h)) hat ein anderes Format als der Clip: Oben und unten fallen zusammen \(gone) % weg. Soll alles drauf bleiben, das Bild mit „Erweitern“ ins Filmformat bringen.",
                "The start image (\(w) × \(h)) has a different format from the clip: \(gone) % is cut off at the top and bottom. To keep all of it, bring the picture to the film's format with “Extend picture”.")
            : t("Das Startbild (\(w) × \(h)) hat ein anderes Format als der Clip: Links und rechts fallen zusammen \(gone) % weg. Soll alles drauf bleiben, das Bild mit „Erweitern“ ins Filmformat bringen.",
                "The start image (\(w) × \(h)) has a different format from the clip: \(gone) % is cut off at the left and right. To keep all of it, bring the picture to the film's format with “Extend picture”.")
    }

    private static func round2(_ v: Double) -> Double { (v * 100).rounded() / 100 }

    // MARK: Messen

    /// Ein Bild oder Video messen und die Werte an ihm ablegen; false, wenn es sich nicht lesen ließ
    static func measure(_ a: AssetRecord) async -> Bool {
        let url = AssetStore.shared.fileURL(a.filename)
        guard FileManager.default.fileExists(atPath: url.path), !StudioMaterial.isAudio(a) else { return false }
        if StudioMaterial.isVideo(a) {
            guard let r = try? await TakeMeasure.motion(url) else {
                // etwa WebM: AVFoundation liest es nicht. Gemerkt, sonst stünde „Takes prüfen“ für immer da
                await AssetStore.shared.note(a.id, ["check": .object(["version": .int(version), "failed": .bool(true)])])
                return false
            }
            await AssetStore.shared.note(a.id, ["check": json(r)])
            return true
        }
        guard let size = ImageFiles.pixelSize(url) else { return false }
        let faces = FaceMeasure.faces(at: url).prefix(8).map { f -> JSONValue in
            func px(_ v: Double, _ side: Int) -> JSONValue { .int(Int((v * Double(side)).rounded())) }
            return .object(["x": px(f.x - f.width / 2, size.width), "y": px(f.y - f.height / 2, size.height), "w": px(f.width, size.width), "h": px(f.height, size.height),
                            "score": .double((f.sure * 1000).rounded() / 1000), "eyes": .double((f.eyes1080 * Double(size.height) / 108).rounded() / 10),
                            "eyes_1080": .double((f.eyes1080 * 10).rounded() / 10)])
        }
        await AssetStore.shared.note(a.id, ["faces": .object(["version": .int(imageVersion), "rows": .int(size.height), "cols": .int(size.width), "by": .string("vision"),
                                                              "faces": .array(faces)])])
        return true
    }

    private static func json(_ r: TakeMeasure.Result) -> JSONValue {
        func list(_ v: [Double]) -> JSONValue { .array(v.map { .double($0) }) }
        var faces: [String: JSONValue] = ["samples": .int(r.samples), "found": .int(r.eyes.count), "by": .string("vision")]
        if !r.eyes.isEmpty {
            let e = r.eyes.sorted(), n = e.count
            func one(_ v: Double) -> JSONValue { .double((v * 10).rounded() / 10) }
            faces["eyes_median"] = one(n % 2 == 1 ? e[n / 2] : (e[n / 2 - 1] + e[n / 2]) / 2)
            (faces["eyes_min"], faces["eyes_max"], faces["score"]) = (one(e[0]), one(e[n - 1]), .double((r.sure * 1000).rounded() / 1000))
        }
        return .object(["version": .int(version), "width": .int(r.width), "height": .int(r.height), "fps": .double(r.fps), "frames": .int(r.frames), "faces": .object(faces),
                        "motion": .object(["mid": .double(r.mid), "rim": .double(r.rim), "rim_dx": .double(r.rimDX), "rim_dy": .double(r.rimDY), "mid_thirds": list(r.midThirds),
                                           "rim_thirds": list(r.rimThirds), "frozen": .double(r.frozen), "start_still_s": .double(r.startStill), "top": .double(r.top),
                                           "top_thirds": list(r.topThirds), "top_start_s": .double(r.topStart)])])
    }

    /// Übergang eines verketteten Clips messen, aus den verlustfreien Kopien, wenn es sie gibt
    static func measureSeam(_ a: AssetRecord) async -> Bool {
        guard let carry = a.meta["carry_frames"]?.intValue, carry >= 2, a.meta["seam"]?.objectValue == nil,
              let source = a.meta["chain_asset_id"]?.stringValue.flatMap(AssetSnapshot.shared.get) else { return false }
        func best(_ r: AssetRecord) -> URL {
            if let m = r.meta["master"]?.stringValue, case let url = AssetStore.shared.fileURL(m), FileManager.default.fileExists(atPath: url.path) { return url }
            return AssetStore.shared.fileURL(r.filename)
        }
        guard let r = try? await TakeMeasure.seam(best(source), best(a), carry), r.frames > 0 else { return false }
        var out: [String: JSONValue] = ["frames": .int(r.frames), "carry": .double(r.carry), "source": .string(source.id)]
        if let step = r.step { (out["step"], out["typical"], out["jump"]) = (.double(step), .double(r.typical), .double(r.jump)) }
        await AssetStore.shared.note(a.id, ["seam": .object(out)])
        return true
    }
}

/// Misst neue Takes und Startbilder nacheinander im Hintergrund
actor TakeChecker {
    static let shared = TakeChecker()
    private var waiting: [String] = []
    private var seen: Set<String> = []
    private var running = false

    /// Einreihen, was noch keine Messung hat. Jedes Asset kommt je Programmlauf nur einmal dran
    func add(_ ids: [String]) {
        for id in ids where !seen.contains(id) {
            seen.insert(id)
            waiting.append(id)
        }
        guard !running, !waiting.isEmpty else { return }
        running = true
        Task(priority: .utility) { await self.work() }
    }

    private func work() async {
        while !waiting.isEmpty {
            let id = waiting.removeFirst()
            guard let a = AssetSnapshot.shared.get(id) else { continue }
            var news = TakeCheck.measured(a) ? false : await TakeCheck.measure(a)
            if await TakeCheck.measureSeam(a) { news = true }
            if news { await StudioModel.shared.measured() }
        }
        running = false
    }

    /// Alles in einem Projekt prüfen, was noch keine Messung hat: Takes und Clips, dazu die Startbilder
    func project(_ p: StudioProject) async -> (measured: Int, flagged: [String: [String]]) {
        var ids: [String] = []
        for s in p.scenes where s.lane == "video" { ids += s.takes + [s.params["image_asset_id"]?.stringValue].compactMap { $0 } }
        ids += p.clips.map(\.assetID)
        var done = 0, flagged: [String: [String]] = [:], known: Set<String> = []
        for id in ids where known.insert(id).inserted {
            guard var a = AssetSnapshot.shared.get(id) else { continue }
            if !TakeCheck.measured(a), await TakeCheck.measure(a) { done += 1; a = AssetSnapshot.shared.get(id) ?? a }
            if await TakeCheck.measureSeam(a) { done += 1 }
            let codes = (TakeCheck.flags(a) ?? []).map(\.code)
            if !codes.isEmpty { flagged[id] = codes }
        }
        if done > 0 { await StudioModel.shared.measured() }
        return (done, flagged)
    }
}
