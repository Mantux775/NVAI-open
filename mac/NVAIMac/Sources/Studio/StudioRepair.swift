import Foundation

/// Projekt prüfen und reparieren (Nutzer 6.12.2026: „ich habe windows project in mac importiert, dort kann ich die szenen
/// nicht neu berechnen, weil er das model nicht ändern lässt. import sollte auch fehler abgreifen und vorschlagen zu
/// reparieren wenn was defekt ist.“). Ein Windows-Projekt mit MiniMax H3 und 20 Schritten ließ sich nicht neu berechnen:
/// LTX-Video lehnt fremde Schritte ab, und bei einem geladenen Videomodell gab es keinen Modellwähler.
///
/// check() nennt je Szene und Clip, was auf diesem Mac nicht rechnet oder ins Leere zeigt, samt Vorschlag; der Befehl
/// project.repair wendet die gewählten an (ein Schritt, ⌘Z). Die App zeigt den Bericht gleich nach dem Import und über
/// „Projekt prüfen …“, REST unter GET /api/studio/projects/{id}/check (wie unter Windows).
enum StudioRepair {
    enum Action: Sendable {
        /// Modell auf das aktive dieses Macs; Einstellungen, die zum alten gehörten, fallen weg
        case model(scene: String, keys: [String])
        /// Felder der Szene entfernen
        case params(scene: String, keys: [String])
        /// fehlende Takes aus der Liste nehmen, den Take neu wählen
        case takes(scene: String)
        /// Verweis auf ein fehlendes Asset entfernen
        case ref(scene: String, key: String, asset: String)
        /// LoRAs der Szene, die es hier nicht gibt
        case loras(scene: String, ids: [String])
        /// Clip ohne Material entfernen
        case clip(id: String)
        /// nur ein Hinweis (etwa ein fehlender Download)
        case none
    }

    struct Issue: Sendable {
        var id: String
        var scope: String
        var target: String
        var title: String
        var problem: String
        var fix: String
        var action: Action

        var canFix: Bool {
            if case .none = action { return false }
            return true
        }

        var json: JSONValue {
            .object(["id": .string(id), "scope": .string(scope), "target": .string(target), "title": .string(title),
                     "problem": .string(problem), "fix": .string(fix), "can_fix": .bool(canFix)])
        }
    }

    /// Einstellungen, die zu einem bestimmten Modell gehören: Fällt das Modell weg, fallen sie mit (Schritte, Gewichtung,
    /// Beschleuniger, Format des alten Modells; das Format folgt dann dem Projekt).
    static let videoTuning = ["steps", "cfg", "sampler", "scheduler", "shift", "int8_attention", "sparse_attention", "step_cache", "turbo",
                              "fast_decode", "quality", "width", "height", "fps", "frames"]
    static let imageTuning = ["steps", "cfg", "sampler", "scheduler", "shift", "int8_attention", "width", "height", "hires",
                              "upsample_prompt"]

    /// Was nur NVAI-open für Windows (LTX-2.5) kann und LTX-Video auf dem Mac ablehnt (VideoJobRequest.parse)
    static func windowsOnly() -> [(key: String, name: String)] {
        [("end_image_asset_id", t("Endbild", "end image")), ("loop", t("Schleife", "loop")),
         ("temporal_upscale", t("48 fps", "48 fps")), ("auto_duration", t("Länge automatisch", "automatic length")),
         ("audio_asset_id", t("Ton als Vorgabe", "sound as input")), ("motion_speed", t("Zeitlupe", "slow motion")),
         ("extend_asset_id", t("Verlängern", "extend"))]
    }

    /// Asset-Verweise in den Angaben einer Szene (einzelne IDs)
    static let refKeys = StudioPackage.sceneAssets

    private static func isSet(_ v: JSONValue?, _ key: String) -> Bool {
        guard let v, !v.isNull else { return false }
        switch key {
        case "loop", "temporal_upscale", "auto_duration": return v.boolValue == true
        case "motion_speed": return (v.doubleValue ?? 1) != 1
        default: return !(v.stringValue ?? "").isEmpty
        }
    }

    /// Lesbarer Name eines fremden Modells (Windows), sonst die ID
    static func foreignName(_ id: String) -> String {
        let known: [(String, String)] = [
            ("minimax-h3", "MiniMax H3"), ("ltx25", "LTX-2.5"), ("ltx23", "LTX-2.3"), ("wan22", "Wan 2.2"),
            ("wan21", "Wan 2.1"), ("kandinsky", "Kandinsky"), ("qwen-image", "Qwen-Image"), ("flux3", "FLUX 3"),
            ("krea2", "Krea 2"), ("moss-image", "MOSS-Image"), ("pan2", "PAN 2"), ("mochi", "Mochi"), ("chroma", "Chroma"),
            ("boogu", "Boogu"), ("hidream", "HiDream"), ("longcat", "LongCat"), ("sdxl", "SDXL"),
            ("jeveration", "Jeveration"), ("zimage", "Z-Image"), ("z-image", "Z-Image"),
        ]
        return known.first { id.hasPrefix($0.0) }.map { "\($0.1) (\(id))" } ?? id
    }

    static func sceneTitle(_ p: StudioProject, _ s: StudioScene) -> String {
        let same = p.scenes.filter { $0.lane == s.lane }
        let num = (same.firstIndex { $0.id == s.id } ?? 0) + 1
        let lane: String
        switch s.lane {
        case "video": lane = s.kind == "image" ? t("Standbild \(num)", "Still \(num)") : t("Szene \(num)", "Scene \(num)")
        case "voice": lane = t("Stimme \(num)", "Voice \(num)")
        case "music": lane = t("Musik \(num)", "Music \(num)")
        default: lane = t("Klang \(num)", "Sound \(num)")
        }
        let name = !s.title.isEmpty ? s.title : Studio.brief(s.prompt)
        return name.isEmpty ? lane : "\(lane) · \(name)"
    }

    private static func dropped(_ keys: [String]) -> (de: String, en: String) {
        guard !keys.isEmpty else { return ("", "") }
        let list = keys.joined(separator: ", ")
        return ("; was zum alten Modell gehörte (\(list)), fällt weg", "; what belonged to the old model (\(list)) is dropped")
    }

    /// Alles, was in diesem Projekt auf diesem Mac nicht rechnet oder ins Leere zeigt.
    static func check(_ p: StudioProject, _ env: StudioEnvironment) -> [Issue] {
        var out: [Issue] = []
        for s in p.scenes {
            let title = sceneTitle(p, s)
            var params = s.params
            func add(_ key: String, _ problem: String, _ fix: String, _ action: Action) {
                out.append(Issue(id: "\(s.id):\(key)", scope: "scene", target: s.id, title: title, problem: problem, fix: fix,
                                 action: action))
            }
            if let x = StudioRemote.seat(s) {
                // rechnet auf der Remote-GPU: Was ihr Modell nicht nimmt, lässt das Programm dort selbst weg
                if !x.installed {
                    add("model", t("\(foreignName(x.model)) liegt noch nicht auf \(x.name).", "\(foreignName(x.model)) is not on \(x.name) yet."),
                        t("Unter „Modelle“ → „Remote-GPU“ laden oder in der Szene ein anderes Modell wählen.",
                          "Download it under “Models” → “Remote GPU” or choose another model in the scene."), .none)
                }
            } else if s.lane == "video" && s.kind == "image" {
                if let id = s.modelID, Models.find(id) == nil {
                    let keys = imageTuning.filter { params[$0] != nil }
                    let d = dropped(keys)
                    add("model", t("Das Bildmodell \(foreignName(id)) gibt es auf diesem Mac nicht.",
                                   "The image model \(foreignName(id)) does not exist on this Mac."),
                        t("Mit dem aktiven Bildmodell rechnen (\(Models.active.name))\(d.de).",
                          "Use the active image model (\(Models.active.name))\(d.en)."), .model(scene: s.id, keys: keys))
                    keys.forEach { params[$0] = nil }
                }
            } else if s.lane == "video" {
                if let id = s.modelID, VideoCatalog.model(id) == nil {
                    let keys = videoTuning.filter { params[$0] != nil }
                    let d = dropped(keys)
                    add("model", t("Das Videomodell \(foreignName(id)) gibt es auf diesem Mac nicht.",
                                   "The video model \(foreignName(id)) does not exist on this Mac."),
                        t("Mit dem aktiven Videomodell rechnen (\(VideoCatalog.active.name))\(d.de).",
                          "Use the active video model (\(VideoCatalog.active.name))\(d.en)."), .model(scene: s.id, keys: keys))
                    keys.forEach { params[$0] = nil }
                } else {
                    var bad: [String] = []
                    if let n = params["steps"]?.intValue, n != 8 { bad.append("steps") }
                    if let c = params["cfg"]?.doubleValue, c != 1 { bad.append("cfg") }
                    if !bad.isEmpty {
                        add("tuning", t("LTX-Video rechnet fest mit 8 Schritten ohne Gewichtung; die Szene verlangt anderes (\(bad.joined(separator: ", "))).",
                                        "LTX-Video always uses 8 steps without guidance; the scene asks for something else (\(bad.joined(separator: ", ")))."),
                            t("Diese Angaben entfernen.", "Remove these settings."), .params(scene: s.id, keys: bad))
                        bad.forEach { params[$0] = nil }
                    }
                }
                let features = windowsOnly().filter { isSet(params[$0.key], $0.key) }
                if !features.isEmpty {
                    let names = features.map(\.name).joined(separator: ", ")
                    add("windows", t("\(names) gibt es nur in NVAI-open für Windows (LTX-2.5).",
                                     "\(names) only exist in NVAI-open for Windows (LTX-2.5)."),
                        t("Entfernen; die Szene rechnet aus Text oder mit ihrem Startbild.",
                          "Remove them; the scene computes from text or with its start image."),
                        .params(scene: s.id, keys: features.map(\.key)))
                    features.forEach { params[$0.key] = nil }
                }
            }
            // Verweise auf Assets, die es hier nicht gibt
            for key in refKeys {
                guard let a = params[key]?.stringValue, !a.isEmpty, env.asset(a) == nil else { continue }
                add("ref:\(key)", t("Verweist auf ein Asset, das es hier nicht gibt (\(key): \(a)).",
                                    "Points to an asset that does not exist here (\(key): \(a))."),
                    key == "image_asset_id" ? t("Verweis entfernen; die Szene rechnet dann aus Text.",
                                                "Remove the reference; the scene then computes from text.")
                        : t("Verweis entfernen.", "Remove the reference."), .ref(scene: s.id, key: key, asset: a))
                params[key] = nil
            }
            for a in (params["reference_asset_ids"]?.arrayValue ?? []).compactMap(\.stringValue) where env.asset(a) == nil {
                add("ref:reference_asset_ids:\(a)", t("Referenzbild fehlt (\(a)).", "Reference image is missing (\(a))."),
                    t("Aus den Referenzen nehmen.", "Remove it from the references."),
                    .ref(scene: s.id, key: "reference_asset_ids", asset: a))
            }
            let unknownLoRAs = (params["loras"]?.arrayValue ?? []).compactMap { $0["model_id"]?.stringValue }
                .filter { env.lora($0) == nil }
            if !unknownLoRAs.isEmpty {
                add("loras", t("LoRA gibt es auf diesem Mac nicht: \(unknownLoRAs.joined(separator: ", ")).",
                               "LoRA does not exist on this Mac: \(unknownLoRAs.joined(separator: ", "))."),
                    t("Aus der Szene nehmen.", "Remove it from the scene."), .loras(scene: s.id, ids: unknownLoRAs))
            }
            // Startbild braucht den Bild-Encoder von LTX-Video; das kann nur ein Download beheben
            if s.lane == "video" && s.kind != "image", let a = params["image_asset_id"]?.stringValue, !a.isEmpty,
               env.asset(a) != nil {
                // wie StudioGenerator.videoModel: das eigene, wenn geladen, sonst das aktive (ein fremdes ist nie geladen)
                let vm = s.modelID.flatMap(VideoCatalog.model).flatMap { $0.installed ? $0 : nil } ?? VideoCatalog.active
                if !vm.encoderInstalled {
                    add("encoder", t("Das Startbild braucht den Bild-Encoder von \(vm.name); er ist nicht geladen.",
                                     "The start image needs the image encoder of \(vm.name); it is not downloaded."),
                        t("Unter „Modelle“ bei \(vm.name) „Startbild nachrüsten“ wählen (1,4 GB).",
                          "Under \"Models\", choose \"Add start image\" for \(vm.name) (1.4 GB)."), .none)
                }
            }
            // Takes
            let goneTakes = s.takes.filter { env.asset($0) == nil }
            let takeGone = s.take.map { env.asset($0) == nil } ?? false
            if !goneTakes.isEmpty || takeGone {
                add("takes", t("\(max(goneTakes.count, takeGone ? 1 : 0)) Take(s) fehlen in der Ablage.",
                               "\(max(goneTakes.count, takeGone ? 1 : 0)) take(s) are missing from the library."),
                    t("Aus der Liste nehmen; als Take gilt der letzte vorhandene.",
                      "Remove them from the list; the last existing one becomes the take."), .takes(scene: s.id))
            }
        }
        for c in p.clips where env.asset(c.assetID) == nil {
            out.append(Issue(id: "\(c.id):media", scope: "clip", target: c.id, title: t("Clip auf \(c.track)", "Clip on \(c.track)"),
                             problem: t("Das Material fehlt (\(c.assetID)).", "Its media is missing (\(c.assetID))."),
                             fix: t("Clip entfernen.", "Remove the clip."), action: .clip(id: c.id)))
        }
        return out
    }

    /// Befehl project.repair: die gewählten Vorschläge (ids, ohne Angabe alle behebbaren) anwenden.
    static func repair(_ p: inout StudioProject, _ a: StudioParams, _ env: StudioEnvironment) throws -> JSONValue {
        let wanted = a["ids"]?.arrayValue.map { Set($0.compactMap(\.stringValue)) }
        let todo = check(p, env).filter { $0.canFix && (wanted?.contains($0.id) ?? true) }
        var clips: Set<String> = []
        for issue in todo {
            switch issue.action {
            case .model(let sid, let keys):
                guard let i = p.scenes.firstIndex(where: { $0.id == sid }) else { continue }
                p.scenes[i].modelID = nil
                keys.forEach { p.scenes[i].params[$0] = nil }
            case .params(let sid, let keys):
                guard let i = p.scenes.firstIndex(where: { $0.id == sid }) else { continue }
                keys.forEach { p.scenes[i].params[$0] = nil }
            case .takes(let sid):
                guard let i = p.scenes.firstIndex(where: { $0.id == sid }) else { continue }
                let left = p.scenes[i].takes.filter { env.asset($0) != nil }
                p.scenes[i].takes = left
                if let take = p.scenes[i].take, env.asset(take) == nil { p.scenes[i].take = left.last }
            case .ref(let sid, let key, let asset):
                guard let i = p.scenes.firstIndex(where: { $0.id == sid }) else { continue }
                if key == "reference_asset_ids" {
                    let left = (p.scenes[i].params[key]?.arrayValue ?? []).filter { $0.stringValue != asset }
                    p.scenes[i].params[key] = left.isEmpty ? nil : .array(left)
                } else {
                    p.scenes[i].params[key] = nil
                }
            case .loras(let sid, let ids):
                guard let i = p.scenes.firstIndex(where: { $0.id == sid }) else { continue }
                let left = (p.scenes[i].params["loras"]?.arrayValue ?? []).filter { !ids.contains($0["model_id"]?.stringValue ?? "") }
                p.scenes[i].params["loras"] = left.isEmpty ? nil : .array(left)
            case .clip(let id):
                clips.insert(id)
            case .none:
                break
            }
        }
        if !clips.isEmpty {
            p.clips.removeAll { clips.contains($0.id) }
            StudioCommands.tidyLinks(&p)
        }
        return .object(["fixed": .int(todo.count), "left": .array(check(p, env).map(\.json))])
    }
}
