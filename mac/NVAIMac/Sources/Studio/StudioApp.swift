import Foundation

extension StudioStore {
    /// Die Projekte der App in ~/Library/Application Support/NV-AI/studio (wie data/studio unter Windows); vor jedem
    /// Befehl liest AVFoundation die Medieninfo der beteiligten Assets, vor dem Wählen eines Takes trägt der Abgleich
    /// fertige Aufträge ein.
    static let shared = StudioStore(
        directory: directory,
        env: StudioMediaProbe.environment,
        prefetch: { params, p in
            await StudioMediaProbe.prefetch(StudioMediaProbe.referencedAssets(params, p))
            // Rückwärts/Spiegeln rechnet einmal eine Datei; scheitert das, sagt es der Befehl selbst
            do { try await StudioFlip.shared.prepare(params, p) } catch { AppLog.error("Studio flip: \(error.localizedDescription)") }
        },
        collectJobs: { store, pid in _ = try? await StudioGenerator.shared.refresh(store, pid) },
        rewrite: VoiceLibrary.fill,
        expand: { try await CardSource.expand($0, $1, $2, $3) })
}

extension StudioStore {
    /// Ablage der Projekte; für Tests beim Start überschreibbar (`-studioDirectory <Ordner>`), wie die Assets.
    static var directory: URL {
        if let path = UserDefaults.standard.string(forKey: "studioDirectory"), !path.isEmpty {
            return URL(fileURLWithPath: (path as NSString).expandingTildeInPath, isDirectory: true)
        }
        return Settings.appSupport.appendingPathComponent("studio", isDirectory: true)
    }
}

/// Projektansichten für Oberfläche, REST und Claude, wie view() und summary() in studio.py.
enum StudioJSON {
    static func status(_ s: StudioScene) -> String {
        if !s.jobs.isEmpty { return "running" }
        if s.waitingFor != nil { return "waiting" }
        if s.error != nil { return "error" }
        return s.take != nil ? "done" : "empty"
    }

    private static func round3(_ x: Double) -> JSONValue { .double((x * 1000).rounded() / 1000) }

    /// Projekt plus abgeleitete Angaben: Status je Szene, Anschluss aus Markern (chain_marker, nicht gespeichert),
    /// Längen, Rückgängig-Stand, Adresse und Art aller verwendeten Assets, fehlende Dateien je Clip.
    static func full(_ p: StudioProject, history: (undo: Int, redo: Int)) -> JSONValue {
        guard let data = try? StudioStore.encode(p), case .object(var out)? = JSON.parse(data) else { return .null }
        let chains = StudioCommands.resolvedChains(p)
        let resolved = StudioGenerator.withChains(p)
        if case .array(let scenes)? = out["scenes"] {
            out["scenes"] = .array(zip(scenes, resolved.scenes).map { json, s in
                guard case .object(var o) = json else { return json }
                o["status"] = .string(status(s))
                // Hinweise wie in den Eigenschaften (seit Mac 0.5.11, wie view() unter Windows 0.5.30)
                o["hints"] = .array(StudioGenerator.hints(p, s, StudioMediaProbe.environment).map(JSONValue.string))
                if let chain = chains[s.id] {
                    o["chain_from"] = .string(chain.from)
                    o["chain_marker"] = .string(chain.marker)
                }
                // Veraltete Anschluss-Szene und wessen Ende der Take fortsetzt (seit Mac 1.0, wie Windows 0.5.42), nur abgeleitet
                if let stale = StudioGenerator.stale(resolved, s) { o["stale"] = stale.json }
                if let carry = StudioGenerator.carry(resolved, s) { o["carry_from"] = .string(carry) }
                return .object(o)
            })
        }
        out["tps"] = .int(Studio.ticksPerSecond)
        out["edit_duration"] = .int(p.editDuration)
        out["composition_duration"] = .int(p.compositionDuration)
        out["history"] = .object(["undo": .int(history.undo), "redo": .int(history.redo)])
        var assets: [String: JSONValue] = [:]
        // dazu die Aufnahmen, aus denen Figuren ihre Stimme nehmen (Auswahl „Aufnahme“ bei den Figuren)
        let used = Set(p.scenes.flatMap(\.takes) + p.clips.flatMap { [$0.assetID, $0.source] } + p.characters.flatMap { StudioPackage.cardAssets($0) })
        for id in used {
            guard let r = AssetSnapshot.shared.get(id) else { continue }
            var a: [String: JSONValue] = ["url": .string(r.url), "kind": .string(p.media[id]?.kind ?? r.kind),
                                          // der ganze Satz einer Aufnahme und der Prompt einer Musik stehen groß über dem Spieler
                                          "prompt": .string(String(r.prompt.prefix((p.media[id]?.kind ?? r.kind) == "audio" ? 1000 : 120)))]
            if let preview = r.meta["preview"]?.stringValue { a["preview"] = .string("/files/\(preview)") }
            assets[id] = .object(a)
        }
        out["assets"] = .object(assets)
        if case .array(let clips)? = out["clips"] {
            out["clips"] = .array(clips.map { json in
                guard case .object(var o) = json, let id = o["asset_id"]?.stringValue else { return json }
                o["missing"] = .bool(assets[id] == nil)  // Datei gelöscht: Clip rot, Export nennt ihn
                return .object(o)
            })
        }
        return .object(out)
    }

    /// Kompakt für Claude (MCP): Zeiten in Sekunden, ohne Medien-Cache.
    static func summary(_ p: StudioProject) -> JSONValue {
        let chains = StudioCommands.resolvedChains(p)
        let resolved = StudioGenerator.withChains(p)
        let scenes: [JSONValue] = p.scenes.map { s in
            var o: [String: JSONValue] = [
                "id": .string(s.id), "lane": .string(s.lane), "start_s": round3(Studio.seconds(s.start)),
                "duration_s": round3(Studio.seconds(s.duration)), "title": .string(s.title),
                "prompt": .string(s.prompt), "kind": .string(s.kind),
                "model_id": s.modelID.map(JSONValue.string) ?? .null,
                "chain_from": (s.chainFrom ?? chains[s.id]?.from).map(JSONValue.string) ?? .null,
                "status": .string(status(s)), "waiting_for": s.waitingFor.map(JSONValue.string) ?? .null,
                "take": s.take.map(JSONValue.string) ?? .null, "takes": .int(s.takes.count),
                "error": s.error.map(JSONValue.string) ?? .null]
            // Figuren (seit 0.5.5): wer zu sehen ist, wer spricht, welcher Satz der Ton eines Videos ist
            for key in ["characters", "character", "audio_from"] where s.params.truthy(key) { o[key] = s.params[key] }
            // Hinweise wie in den Eigenschaften (seit Mac 0.5.11): zu lang für diesen Mac, Figur ohne Startbild …
            let hints = StudioGenerator.hints(p, s, StudioMediaProbe.environment)
            if !hints.isEmpty { o["hints"] = .array(hints.map(JSONValue.string)) }
            // Veraltete Anschluss-Szene (seit Mac 1.0): beginnt noch mit dem alten Ende ihrer Vorlage; carry_from: Szene,
            // deren Ende der Take fortsetzt
            if let r = resolved.scenes.first(where: { $0.id == s.id }) {
                if let stale = StudioGenerator.stale(resolved, r) { o["stale"] = stale.json }
                if let carry = StudioGenerator.carry(resolved, r) { o["carry_from"] = .string(carry) }
            }
            return .object(o)
        }
        let markers: [JSONValue] = p.markers.map { m in
            .object(["id": .string(m.id), "at_s": round3(Studio.seconds(m.at)), "kind": .string(m.kind),
                     "name": .string(m.name), "comment": .string(m.comment), "params": .object(m.params),
                     "done": .bool(m.done)])
        }
        let tracks: [JSONValue] = p.tracks.map { tr in
            var o: [String: JSONValue] = ["id": .string(tr.id), "kind": .string(tr.kind)]
            if tr.isHidden { o["hidden"] = .bool(true) }
            if tr.isMuted { o["muted"] = .bool(true) }
            if let lane = tr.lane, let name = tr.name {
                o["lane"] = .string(lane)
                o["name"] = .string(name)
            }
            return .object(o)
        }
        let clips: [JSONValue] = p.clips.map { c in
            var o: [String: JSONValue] = ["id": .string(c.id), "track": .string(c.track),
                                          "start_s": round3(Studio.seconds(c.start)), "end_s": round3(Studio.seconds(c.end)),
                                          "asset_id": .string(c.assetID), "scene_id": c.sceneID.map(JSONValue.string) ?? .null]
            if c.speed != 1 { o["speed"] = .double(c.speed) }
            if c.isReversed { o["reverse"] = .bool(true) }
            if c.isMirrored { o["mirror"] = .bool(true) }
            if let scale = c.scale, scale != 1 { o["scale"] = .double(scale) }
            if let anchor = c.anchor, anchor != [0.5, 0.5] { o["anchor"] = .array(anchor.map(JSONValue.double)) }
            if let keys = c.scaleKeys, !keys.isEmpty {
                o["scale_keys"] = .array(keys.map { .object(["at_s": round3(Studio.seconds($0.at)), "value": .double($0.value)]) })
            }
            o["transition"] = c.transition.map {
                .object(["kind": .string($0.kind), "seconds": round3(Studio.seconds($0.duration))])
            } ?? .null
            return .object(o)
        }
        let texts: [JSONValue] = p.texts.map { x in
            .object(["id": .string(x.id), "track": .string(x.track), "text": .string(x.text),
                     "start_s": round3(Studio.seconds(x.start)), "end_s": round3(Studio.seconds(x.end))])
        }
        // Karten kompakt: gewählte Bilder je Ansicht, was gerade rechnet; ohne Prompts und Verlauf
        let characters = JSONValue.array(p.characters.compactMap { c in
            guard var o = JSON.parse((try? JSONEncoder().encode(c)) ?? Data())?.objectValue else { return nil }
            for k in ["images", "jobs", "prompts"] { o[k] = nil }
            if !c.images.isEmpty {
                o["chosen"] = .object(Dictionary(c.images.filter(\.chosen).map { ($0.role, .string($0.assetID)) }, uniquingKeysWith: { $1 }))
                o["images"] = .int(c.images.count)
            }
            if !c.cardJobs.isEmpty { o["computing"] = .array(c.cardJobs.map { .string($0.role) }) }
            return .object(o)
        })
        return .object(["id": .string(p.id), "name": .string(p.name),
                        "settings": (JSON.parse((try? JSONEncoder().encode(p.settings)) ?? Data()) ?? .null),
                        "folder": .null, "scenes": .array(scenes), "characters": characters, "markers": .array(markers),
                        "tracks": .array(tracks), "clips": .array(clips), "texts": .array(texts),
                        "duration_s": round3(Studio.seconds(p.editDuration))])
    }
}
