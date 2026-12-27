import SwiftUI

/// Werkzeuge am gewählten Take einer Videoszene, wie die Abschnitte „Gesicht nachrechnen“, „Im Video tauschen“ und „Produktdruck“
/// unter Windows (studio/Inspector.tsx). Jedes Ergebnis wird ein neuer Take, der alte bleibt.
struct SceneTools: View {
    @ObservedObject var model: StudioModel
    @ObservedObject private var center = RemoteCenter.shared
    let project: StudioProject
    let scene: StudioScene
    let update: (StudioParams) -> Void

    var body: some View {
        if scene.lane == "video", let take = scene.take.flatMap({ AssetSnapshot.shared.get($0) }) {
            let facts = FacePhoto.facts(project, scene) ?? FacePhoto.Facts(), video = VideoTools.isVideo(take)
            PropSection(id: "scene.face", title: t("Gesicht nachrechnen", "Recompute face"), summary: SceneFace.summary(scene, facts), warn: SceneFace.open(scene, facts)) {
                SceneFace(model: model, project: project, scene: scene, take: take, facts: facts, video: video, update: update)
            }
            if video {
                PropSection(id: "scene.edit", title: t("Im Video tauschen", "Swap in the video"), summary: editSummary) { swap(take) }
                if take.meta["talking_photo"] == nil {
                    let last = ScenePrint.last(take)
                    PropSection(id: "scene.print", title: t("Druck wiederherstellen", "Restore print"), summary: ScenePrint.summary(scene, take, last),
                                warn: !VideoTools.missed(last?.shots ?? [], StudioVideoTools.print(scene, take).boxes).isEmpty) {
                        ScenePrint(model: model, project: project, scene: scene, take: take, last: last, update: update)
                    }
                }
            }
        }
    }

    // MARK: Im Video tauschen

    private var editSummary: String {
        let text = scene.params["edit_instruction"]?.stringValue ?? ""
        return text.isEmpty ? t("Kleidung, Objekte, Haltung", "clothes, objects, pose") : Studio.brief(text)
    }

    private var edit: VideoTools.Edit {
        let q = scene.params
        return VideoTools.Edit(mode: VideoTools.EditMode(rawValue: q["edit_mode"]?.stringValue ?? "") ?? .restyle, instruction: q["edit_instruction"]?.stringValue ?? "",
                               person: person, matchPose: q["edit_match_pose"]?.boolValue ?? true, keepAudio: q["edit_keep_audio"]?.boolValue ?? true)
    }

    private var person: String? { scene.params["edit_person_asset_id"]?.stringValue.flatMap { AssetSnapshot.shared.get($0)?.id } }

    private func swap(_ take: AssetRecord) -> some View {
        VideoEditPanel(asset: take, initial: edit, person: person, busy: !scene.jobs.isEmpty) { e in
            let old = edit
            guard e != old else { return }
            update(["params": .object(["edit_mode": .string(e.mode.rawValue), "edit_instruction": .string(e.instruction), "edit_match_pose": .bool(e.matchPose), "edit_keep_audio": .bool(e.keepAudio)])])
        } run: { e in
            Task { await model.videoEdit(scene.id, e) }
        } slot: {
            PersonSlot(model: model, project: project, person: person) { id in update(["params": .object(["edit_person_asset_id": id.map(JSONValue.string) ?? .null])]) }
        }
        .id(take.id)
    }
}

/// Person aus einem Foto oder aus dem ersten Bild eines Videos, mit Ablage aus dem Material
private struct PersonSlot: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject
    let person: String?
    let set: (String?) -> Void
    @State private var video: Bool?

    var body: some View {
        let have = person.flatMap { AssetSnapshot.shared.get($0) }.map(VideoTools.isVideo), clip = video ?? have ?? false
        VStack(alignment: .leading, spacing: 6) {
            FlowWrap(spacing: 6) {
                FlowToggle(label: t("Person aus einem Foto", "Person from a photo"), on: !clip) { video = false }
                FlowToggle(label: t("aus einem Video (erstes Bild)", "from a video (first frame)"), on: clip) { video = true }
            }
            SceneAssetSlot(model: model, project: project, label: clip ? t("Person (Video)", "Person (video)") : t("Person (Foto)", "Person (photo)"),
                           empty: clip ? t("Video aus dem Material hierher ziehen", "Drag a video from the media here") : t("Foto aus dem Material hierher ziehen", "Drag a photo from the media here"),
                           video: clip, assetID: have == clip ? person : nil, set: set)
                .id(clip)
        }
    }
}

/// Gesicht im gewählten Take neu: aus dem Foto (FLUX) oder nach dem Ton (LTX-2.5 zeichnet den Mund)
struct SceneFace: View {
    @ObservedObject var model: StudioModel
    @ObservedObject private var center = RemoteCenter.shared
    let project: StudioProject
    let scene: StudioScene
    let take: AssetRecord
    let facts: FacePhoto.Facts
    let video: Bool
    let update: (StudioParams) -> Void
    @State private var region = "auto"
    @State private var clip = VideoTools.Clip()
    /// Dauer auf diesem Mac (aus dem Foto)
    @State private var here: JobEstimate?

    private static func sound(_ s: StudioScene, _ f: FacePhoto.Facts) -> Bool { f.talking || s.params["face_method"]?.stringValue == "video" }
    private static func photo(_ s: StudioScene, _ f: FacePhoto.Facts) -> String? {
        s.params["face_ref_asset_id"]?.stringValue.flatMap { AssetSnapshot.shared.get($0)?.id } ?? f.photo
    }

    /// Mehrere Personen, und noch niemand gewählt
    static func open(_ s: StudioScene, _ f: FacePhoto.Facts) -> Bool { !f.people.isEmpty && s.params["face_from_left"]?.intValue == nil }

    static func summary(_ s: StudioScene, _ f: FacePhoto.Facts) -> String {
        if sound(s, f) { return t("mit Ton", "with sound") }
        if open(s, f) { return t("mehrere Personen", "several people") }
        guard let p = photo(s, f) else { return t("noch kein Foto", "no photo yet") }
        return s.params["face_ref_asset_id"]?.stringValue == p ? t("Foto gewählt", "photo chosen") : t("aus der Karte", "from the card")
    }

    private func set(_ values: [String: JSONValue]) { update(["params": .object(values)]) }

    var body: some View {
        let sound = video && Self.sound(scene, facts), photo = Self.photo(scene, facts), left = scene.params["face_from_left"]?.intValue
        let blocked = Self.open(scene, facts), place = VideoTools.place(), there = VideoTools.photoPlace()
        let painter = there == nil ? "FLUX.2 Klein" : "FLUX 3"
        VStack(alignment: .leading, spacing: 8) {
            if video {
                FlowWrap(spacing: 6) {
                    FlowToggle(label: t("Aus dem Foto", "From the photo"), on: !sound,
                               help: facts.talking ? t("Ein sprechendes Foto geht nur mit Ton: aus dem Foto stünden die Lippen.", "A talking photo only works with sound: from the photo the lips would stand still.")
                                   : t("Das Gesicht kommt neu aus dem Originalfoto (\(painter)). Für kleine Gesichter und Gesichter, die vom Foto abweichen; der Mund bewegt sich danach nicht.",
                                       "The face is redrawn from the original photo (\(painter)). For small faces and faces that drift from the photo; the mouth no longer moves afterwards."),
                               disabled: facts.talking) { set(["face_method": .null]) }
                    FlowToggle(label: t("Mit Ton", "With sound"), on: sound,
                               help: t("LTX-2.5 zeichnet den Mund neu, der Ton des Takes führt dabei die Lippen. Gegen breiige Zähne und unruhige Münder, auch beim Sprechen; kein Foto nötig.",
                                       "LTX-2.5 redraws the mouth, with the take’s sound guiding the lips. Against mushy teeth and restless mouths, also while speaking; no photo needed.")) { set(["face_method": .string("video")]) }
                }
            }
            if sound { area(place) } else {
                SceneAssetSlot(model: model, project: project,
                               label: photo != nil && scene.params["face_ref_asset_id"]?.stringValue != photo ? t("Vorlage: Bild der Figur aus ihrer Karte", "Reference: picture of the character from their card")
                                   : t("Gesicht nachrechnen: Originalfoto der Person", "Recompute face: original photo of the person"),
                               empty: t("Foto aus dem Material hierher ziehen", "Drag a photo from the media here"), assetID: photo) { id in
                    set(["face_ref_asset_id": id.map(JSONValue.string) ?? .null])
                }
            }
            FaceChoiceView(people: facts.people, chosen: sound ? nil : photo, pick: sound ? nil : { id in set(["face_ref_asset_id": .string(id)]) }, left: left) { v in
                set(["face_from_left": v.map(JSONValue.int) ?? .null])
            }
            if blocked {
                Text(t("Mehrere Personen im Bild: erst wählen, welches Gesicht gemeint ist.", "Several people in the picture: first choose which face is meant."))
                    .font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
            }
            Text(sound ? t("LTX-2.5 zeichnet den Mund des gewählten Takes nach seinem Ton neu. Neuer Take, der alte bleibt: beide vergleichen. Stimmt etwas nicht, noch einmal: Jeder Lauf wird anders.",
                           "LTX-2.5 redraws the mouth of the chosen take to its sound. A new take, the old one stays: compare both. If something is off, run it again: every run turns out differently.")
                 : t("Das Gesicht im gewählten Take kommt neu aus dem Foto (\(painter)), im Video auf jedes Bild gelegt. Für kleine Gesichter (Pupillen fehlen) und Gesichter, die vom Foto abweichen. Nur für Clips ohne Sprechen: der Mund bewegt sich danach nicht. Neuer Take, der alte bleibt.",
                     "The face in the chosen take is redrawn from the photo (\(painter)), in a video placed on every frame. For small faces (missing pupils) and faces that drift from the photo. Only for clips without speech: the mouth no longer moves afterwards. A new take; the old one stays."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            HStack(alignment: .firstTextBaseline, spacing: 10) {
                Button("☺ " + (sound ? t("Mit Ton nachrechnen", "Recompute with sound") : t("Gesicht nachrechnen", "Recompute face"))) {
                    Task { await model.faceFix(scene.id, reference: sound ? nil : photo, sound: sound, region: region, left: left) }
                }
                .disabled(!scene.jobs.isEmpty || blocked || (sound ? place?.ltx == nil : photo == nil || (there == nil && VideoTools.localFlux == nil)))
                Text(when(sound, place, there)).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
        }
        .task(id: take.id) {
            clip = await VideoTools.clip(take)
            here = await Estimate.one(kind: "face_fix", params: .object(["asset_id": .string(take.id)]))
        }
    }

    private func when(_ sound: Bool, _ place: VideoTools.Place?, _ there: VideoTools.Place?) -> String {
        if sound {
            guard let place, let s = VideoTools.soundSeconds(clip, place) else { return t("5 s Video rund 2,5 min", "5 s of video about 2.5 min") }
            return FlowFormat.eta(s) + " · " + RemoteText.at(place.server)
        }
        let seconds = there.map { VideoTools.photoSeconds(video ? clip : nil, $0) } ?? here?.total
        return [FlowFormat.eta(seconds), there.map { RemoteText.at($0.server) } ?? t("auf diesem Mac", "on this Mac")].filter { !$0.isEmpty }.joined(separator: " · ")
    }

    @ViewBuilder private func area(_ place: VideoTools.Place?) -> some View {
        HStack(spacing: 6) {
            Text(t("Bereich", "Area")).font(.caption).foregroundStyle(.secondary)
            Picker("", selection: $region) {
                Text(t("automatisch (nach Gesichtsgröße)", "automatic (by face size)")).tag("auto")
                Text(t("nur der Mund", "only the mouth")).tag("mouth")
                Text(t("das ganze Gesicht", "the whole face")).tag("face")
            }
            .labelsHidden().fixedSize()
            .help(t("Ab 150 px Gesicht kommen Lippen, Zähne und Mundhöhle neu, alles andere bleibt. Was vor dem Mund liegt (Mikrofon, Hand), wird mitgezeichnet.",
                    "From a face of 150 px, lips, teeth and the inside of the mouth are new, everything else stays. Whatever is in front of the mouth (a microphone, a hand) is redrawn too."))
        }
        ToolNeeds(place: place, what: t("„Mit Ton nachrechnen“", "“Recompute with sound”"), why: t("für „Mit Ton nachrechnen“", "for “Recompute with sound”"), needs: [.ltx])
    }
}

/// Produktdruck am gewählten Take: Vorlage aus dem Material, der Rest steht im gemeinsamen Panel
struct ScenePrint: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject
    let scene: StudioScene
    let take: AssetRecord
    let last: VideoTools.PrintInfo?
    let update: (StudioParams) -> Void

    /// Stand des letzten Laufs: der Take selbst oder die neueste Wiederherstellung desselben Originals
    static func last(_ take: AssetRecord) -> VideoTools.PrintInfo? {
        if let own = VideoTools.printInfo(take) { return own }
        let made = AssetSnapshot.shared.all { $0.meta["text_restore"] != nil && $0.meta["source_asset_id"]?.stringValue == take.id }
        return VideoTools.printInfo(made.max { $0.createdAt < $1.createdAt })
    }

    static func summary(_ s: StudioScene, _ take: AssetRecord, _ last: VideoTools.PrintInfo?) -> String {
        let form = StudioVideoTools.print(s, take), n = form.boxes.count
        var out = [form.reference != nil ? t("Vorlage gewählt", "reference chosen") : t("noch keine Vorlage", "no reference yet")]
        if n > 0 { out.append(n == 1 ? t("1 Suchbereich", "1 search box") : t("\(n) Suchbereiche", "\(n) search boxes")) }
        if let last, !last.shots.isEmpty {
            let found = last.shots.filter { $0.state != .miss }.count
            out.append(t("zuletzt \(found) von \(last.shots.count) Einstellungen gefunden", "last run: \(found) of \(last.shots.count) shots found"))
        }
        return out.joined(separator: " · ")
    }

    var body: some View {
        let form = StudioVideoTools.print(scene, take)
        VStack(alignment: .leading, spacing: 8) {
            Text(t("Videomodelle lassen kleinen Produktdruck zerlaufen. Der echte Druck der Vorlage kommt auf die eigene Fläche des gewählten Takes, so weich wie der Clip ringsum; es werden keine Buchstaben erfunden, Hände davor bleiben davor. Neuer Take, der alte bleibt.",
                   "Video models melt small product print. The real print of the reference goes onto the chosen take's own surface, as soft as the clip around it; no letters are invented, hands in front stay in front. A new take; the old one stays."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            PrintRestorePanel(asset: take, form: form, info: last, folder: project.id, busy: !scene.jobs.isEmpty, change: { save($0) }) {
                Task { await model.textRestore(scene.id) }
            } slot: {
                SceneAssetSlot(model: model, project: project, label: t("Vorlage (scharfes Bild derselben Produktseite)", "Reference (sharp picture of the same product side)"),
                               empty: t("Bild des Produkts aus dem Material hierher ziehen", "Drag a picture of the product from the media here"), assetID: form.reference) { id in
                    // eine Maske gilt nur für ihre Vorlage
                    update(["params": .object(["print_ref_asset_id": id.map(JSONValue.string) ?? .null, "print_mask_asset_id": .null])])
                }
            }
        }
    }

    private func save(_ f: VideoTools.Print) {
        var all = scene.params["print_boxes"]?.objectValue ?? [:]
        all[VideoTools.original(take).id] = f.boxesJSON
        update(["params": .object(["print_mask_asset_id": f.mask.map(JSONValue.string) ?? .null, "print_boxes": all.isEmpty ? .null : .object(all),
                                   "print_replace": .string(f.replace), "print_soften": .double(f.soften)])])
    }
}
