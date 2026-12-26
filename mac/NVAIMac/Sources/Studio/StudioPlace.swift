import Foundation

/// „Gleicher Ort wie die Szene davor“ (wie `_same_place` in studio.py): Das letzte Bild der Szene davor geht als erste Vorlage mit,
/// Karten nur für die, die dort noch nicht zu sehen sind. So bleiben Raum, Kamera, Licht und alle, die schon da sind. Ohne Stilsatz
/// (das Bild trägt den Look) und ohne Ausbau (er erfand Neues dazu).
enum StudioPlace {
    private static let keep = "Keep {first} unchanged: the same place, the same camera position and framing, the same light and colors, the same "
        + "furniture and objects, and everyone who is already there with the same face, clothes, size and pose. Everyone new "
        + "has the same visual style and is lit by the same light. Only what is new in the following description is added."

    /// Die Szene der Bildbahn, die zuletzt vor dieser beginnt
    static func before(_ p: StudioProject, _ s: StudioScene) -> StudioScene? {
        p.scenes.filter { $0.lane == "video" && $0.id != s.id && $0.start < s.start }.max { $0.start < $1.start }
    }

    /// Wird „Gleicher Ort“ angeboten? Sobald die Szene davor ein Bild hat
    static func offered(_ p: StudioProject, _ s: StudioScene) -> StudioScene? {
        before(p, s).flatMap { b in s.params.truthy("same_place") || b.take != nil || b.params.truthy("image_asset_id") ? b : nil }
    }

    /// Karten, die im Bild der Szene davor schon zu sehen sind; nur von hinten gezeigte zählen nicht: ihr Gesicht kennt das Bild nicht
    private static func seen(_ b: StudioScene) -> Set<String> {
        let views = b.params["cast_views"]?.objectValue ?? [:]
        return Set((b.params["characters"]?.arrayValue ?? []).compactMap(\.stringValue).filter { id in
            let roles = Set((views[id]?.arrayValue ?? []).compactMap(\.stringValue))
            return (roles.isEmpty ? ["main"] : roles) != ["back"]
        })
    }

    /// Satz dazu, wie das Neue gezeichnet ist. Ein fotografischer Stil braucht ihn nicht.
    private static func look(_ p: StudioProject, _ s: StudioScene, _ first: String, people: Bool) -> String {
        let own = s.params["style"]?.stringValue ?? ""
        guard let style = own == "none" ? nil : StudioStyles.find(own) ?? p.filmStyle, !style.photo, !style.medium.isEmpty else { return "" }
        let film = people && !style.film.isEmpty ? "Everyone new is a character of \(style.film)" : "Everything new belongs to the same film"
        return "\(film), drawn in exactly the same way as what is already in \(first), never as a photo. \(style.medium)"
    }

    /// Bildmodell dafür: das für die Karten der Szene, wenn es Vorlagen nimmt, sonst das nächste, das welche nimmt
    static func model(_ p: StudioProject, _ s: StudioScene, _ models: [CardModel]) -> CardModel? {
        if let best = CardCast.startModel(p, s, CardModels.environment(models)), best.references > 0 { return best }
        return models.first { $0.references > 0 }
    }

    /// Format wie das Bild davor, an der langen Seite höchstens `side`: Ein anderes Seitenverhältnis verschöbe den Ausschnitt
    static func size(like w: Int, _ h: Int, side: Int) -> (width: Int, height: Int) {
        let long = max(w, h), short = max(1, min(w, h)), want = Double(long) / Double(short)
        var best = (long: side, short: side, off: Double.infinity)
        for l in stride(from: side, through: side * 3 / 4, by: -16) {
            let s = max(256, Int((Double(l) / want / 16).rounded()) * 16), off = abs(log(Double(l) / Double(s) / want))
            if off < best.off - 0.0005 { best = (l, s, off) }
        }
        return w >= h ? (best.long, best.short) : (best.short, best.long)
    }

    private static var needsPicture: StudioError {
        StudioError(t("„Gleicher Ort“ braucht ein Bild der Szene davor: erst deren Clip oder Startbild erzeugen.",
                      "\"Same place\" needs a picture of the scene before: generate its clip or start image first."))
    }

    /// Vorlagen und Text eines Startbilds am selben Ort, gerechnet auf diesem Mac. `first`: das Bild der Szene davor
    static func request(_ p: StudioProject, _ s: StudioScene, first: String, text: String) throws -> (model: CardModel, refs: [String], prompt: String) {
        guard let b = before(p, s) else { throw needsPicture }
        guard let m = model(p, s, CardModels.here) else {
            throw StudioError(t("„Gleicher Ort“ braucht ein Bildmodell, das Referenzbilder nimmt, etwa FLUX.2 Klein.",
                                "\"Same place\" needs an image model that takes reference images, such as FLUX.2 Klein."))
        }
        let there = seen(b)
        var new = s
        let left = (s.params["characters"]?.arrayValue ?? []).filter { !there.contains($0.stringValue ?? "") }
        new.params["characters"] = .array(left)
        let cast = try CardCast.scene(p, new, m, text: text, offset: 1, CardModels.environment(CardModels.here))
        let name = m.label == "picture" ? "<Picture 1>" : m.label == "image" ? "<image1>" : "the first image"
        let kinds = left.compactMap { id in p.characters.first { $0.id == id.stringValue }?.kind }
        let drawn = look(p, s, name, people: kinds.isEmpty || kinds.contains { $0 == "person" || $0 == "group" })
        let prompt = [keep.replacingOccurrences(of: "{first}", with: name), cast.text, drawn, StudioStyles.strip(text)].filter { !$0.isEmpty }.joined(separator: " ")
        return (m, [first] + cast.refs, prompt)
    }

    /// Das Bild, mit dem die Szene davor im Film endet (wie `_last_shown`): das letzte Bild ihres Clips im Schnitt, sonst das ihres
    /// Takes nach Vorlauf und Länge; ein Standbild ist es selbst, ohne Take das Startbild. Ein schon gespeichertes wird wieder genommen.
    static func picture(_ p: StudioProject, _ s: StudioScene, _ env: StudioEnvironment) async throws -> String {
        guard let b = before(p, s) else { throw needsPicture }
        func there(_ id: String?) -> AssetRecord? {
            guard let r = id.flatMap(AssetSnapshot.shared.get), FileManager.default.fileExists(atPath: AssetStore.shared.fileURL(r.filename).path) else { return nil }
            return r
        }
        guard let take = there(b.take) else {
            guard let start = there(b.params["image_asset_id"]?.stringValue) else { throw needsPicture }
            return start.id
        }
        if !AssetStore.mediaSuffixes.contains((take.filename as NSString).pathExtension.lowercased()) { return take.id }
        let frame = p.frameTicks
        let clip = p.clips.first { $0.sceneID == b.id && $0.assetID == take.id && $0.track.hasPrefix("V") }
        let at = clip.map { $0.mediaAt($0.length - frame) } ?? StudioCommands.leadTicks(take.id, env) + b.duration - frame
        var q = p
        await StudioMediaProbe.prefetch([take.id])  // ein eben fertiger Clip ist noch nicht vermessen
        let whole = (try? StudioCommands.media(&q, take.id, env))?.duration ?? 0
        let ticks = max(0, whole > 0 ? min(at, whole - frame) : at), sec = Studio.seconds(ticks)
        for a in await AssetStore.shared.list(limit: 5000) where a.meta["studio_still_of"]?.stringValue == take.id
            && abs((a.meta["media_s"]?.doubleValue ?? -1) - sec) < 0.02 && there(a.id) != nil { return a.id }
        // eine viertel Bilddauer hinein, sonst entscheidet die Rundung, welches der beiden Bilder kommt
        guard let image = try? await FaceFix.frame(AssetStore.shared.fileURL(take.filename), seconds: sec + Studio.seconds(frame) / 4, slack: 0.5) else { throw needsPicture }
        let title = String((b.title.isEmpty ? b.prompt : b.title).prefix(40))
        return try await AssetStore.shared.addStudioImage(
            png: try ImageFiles.pngData(image), label: t("Letztes Bild von „\(title)“", "Last frame of \"\(title)\""),
            meta: ["studio_still_of": .string(take.id), "media_s": .double((sec * 10000).rounded() / 10000), "studio_project": .string(p.id)]).id
    }
}
