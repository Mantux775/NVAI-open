import Foundation

// Übernehmen: Takes der Komposition in den Schnitt legen, nach server/nvai/studio.py (Windows), samt Latent-Kette
// (seit 0.5.17) und dem Plan, den die Oberfläche vorher zeigt.

extension StudioCommands {
    static func laneTrackID(_ p: StudioProject, _ lane: String) -> String? {
        p.tracks.first(where: { $0.lane == lane })?.id
    }

    /// Die Tonspur einer Bahn: „Stimme“ für Sprecherzeilen (Nutzer 3.11.2026: „es sollte es in einer neuen audio track
    /// anlegen mit namen Stimme (wieder entfernbar) weitere takes landen dann auch hier“), wie unter Windows seit 0.5.31
    /// ebenso „Klang“. Fehlt sie, kommt sie unten als neue Tonspur dazu; wer sie entfernt, bekommt sie beim nächsten
    /// Übernehmen wieder. Sind schon `Studio.maxTracks` Tonspuren da, landet der Take wie früher auf A1 (Stimme) bzw.
    /// A2 (Geräusche). Wie `_lane_track` in studio.py.
    static func laneTrack(_ p: inout StudioProject, _ lane: String) -> String {
        if let have = laneTrackID(p, lane) { return have }
        let audio = p.tracks(of: "audio")
        guard audio.count < Studio.maxTracks else { return p.trackOrHighest(Studio.laneTrack[lane], kind: "audio") }
        let track = StudioTrack(id: "A\(audio.count + 1)", kind: "audio", hidden: false, muted: false, lane: lane)
        p.tracks.append(track)
        orderTracks(&p)
        return track.id
    }

    static func voiceTrack(_ p: inout StudioProject) -> String { laneTrack(&p, "voice") }

    /// Wie `trackOrHighest`, aber ohne die Spuren einer Bahn („Stimme“, „Klang“): Nach dem Entfernen von A2 rückte
    /// sonst die Spur „Stimme“ auf A2 nach, und Musik landete darauf. Wie `_plain_track` in studio.py.
    static func plainTrack(_ p: StudioProject, _ wanted: String?, kind: String) -> String {
        let ids = p.tracks(of: kind).filter { ($0.lane ?? "").isEmpty }.map(\.id)
        if let wanted, ids.contains(wanted) { return wanted }
        return ids.max { StudioTrack.number($0) < StudioTrack.number($1) } ?? p.trackOrHighest(wanted, kind: kind)
    }

    /// Name der Spur für den Plan des Übernehmens: nur die Spuren „Stimme“ und „Klang“ haben einen (wie
    /// `_track_info`; im Spurkopf heißt wie unter Windows nur die Spur „Stimme“).
    static func trackInfo(_ p: StudioProject, _ trackID: String, new: Bool = false) -> [String: JSONValue] {
        let names = ["voice": t("Stimme", "Voice"), "sfx": t("Klang", "Sounds")]
        guard let lane = p.tracks.first(where: { $0.id == trackID })?.lane, let name = names[lane] else { return [:] }
        return new ? ["track_name": .string(name), "track_new": .bool(true)] : ["track_name": .string(name)]
    }

    /// Wohin das Übernehmen jede Szene legt: Platzieren-Marker (Vorgabe V2, sonst die oberste Spur), sonst an den
    /// Szenenanfang auf die Spur ihrer Bahn. Audio-Marker verschieben dabei die Ton-Szene an die Marke (in `p`).
    /// Sprecherzeilen zielen auf die Spur „Stimme“, Geräusche auf die Spur „Klang“; fehlt sie, steht
    /// `Studio.newVoiceTrack` bzw. `Studio.newSfxTrack` da, angelegt wird sie erst für einen neuen Clip (`laneTrack`).
    /// Musik und Video nehmen nur Spuren ohne Bahn (`plainTrack`).
    static func conformTargets(_ p: inout StudioProject) -> [String: (start: Int, track: String)] {
        let ids = Set(p.scenes.map(\.id))
        for m in p.markers where m.kind == "audio" {
            if let sid = m.params["scene_id"]?.stringValue, ids.contains(sid), let i = p.scenes.firstIndex(where: { $0.id == sid }) {
                p.scenes[i].start = m.at
            }
        }
        let voice = laneTrackID(p, "voice") ?? Studio.newVoiceTrack
        let sfx = laneTrackID(p, "sfx") ?? Studio.newSfxTrack
        var targets: [String: (start: Int, track: String)] = [:]
        for s in p.scenes {
            targets[s.id] = (s.start, s.lane == "voice" ? voice : s.lane == "sfx" ? sfx
                             : plainTrack(p, Studio.laneTrack[s.lane], kind: s.lane == "video" ? "video" : "audio"))
        }
        for m in p.markers where m.kind == "place" {
            if let sid = m.params["scene_id"]?.stringValue, ids.contains(sid) {
                let wanted = m.params["track"]?.stringValue.flatMap { $0.isEmpty ? nil : $0 } ?? "V2"
                targets[sid] = (m.at, p.trackOrHighest(wanted, kind: "video"))
            }
        }
        return targets
    }

    /// Latent-Kette: Länge des Anfangs, den ein Take von seiner Vorlage übernommen hat (meta.carry_frames mit
    /// chain_asset_id, bei der Bildrate des Takes), sonst 0. Verlängerte Videos tragen nur carry_frames.
    static func carryTicks(_ assetID: String, _ env: StudioEnvironment) -> Int {
        guard let meta = env.asset(assetID)?.meta, let n = meta["carry_frames"]?.intValue, n > 0,
              let chain = meta["chain_asset_id"], !chain.isNull else { return 0 }
        return Studio.ticks(Double(n) / (meta["fps"]?.doubleValue ?? 24))
    }

    /// Das Video, aus dem ein nachbearbeiteter Take stammt (hochskaliert, Produktdruck, Gesicht, fertig gerechneter
    /// Entwurf), sonst das Asset selbst: gleiche Bilder, also derselbe Take für Anschlüsse. `timing`: auch durch „Im Video
    /// tauschen“ (gleiche Zeitleiste, anderes Aussehen). Wie studio._origin.
    static func origin(_ assetID: String?, timing: Bool = false, _ env: StudioEnvironment) -> String? {
        var seen = Set<String>()
        var id = assetID
        while let current = id, !current.isEmpty, seen.insert(current).inserted {
            let meta = env.asset(current)?.meta ?? [:]
            var source = meta.truthy("finalized_from") ? meta.string("finalized_from") : nil
            if source == nil, ["upscale", "text_restore", "face_fix"].contains(where: { meta.truthy($0) })
                || (timing && meta.truthy("video_edit")) {
                source = meta.truthy("source_asset_id") ? meta.string("source_asset_id") : nil
            }
            guard let source else { break }
            id = source
        }
        return id
    }

    /// Angaben zur Zeitleiste eines Takes: seine Meta, oder bei einer Nachbearbeitung ohne eigenen Vorlauf die der
    /// Herkunft, solange die Bildzahl gleich bleibt (studio._timing_meta).
    static func timingMeta(_ assetID: String?, _ env: StudioEnvironment) -> [String: JSONValue] {
        var meta = assetID.flatMap { env.asset($0)?.meta } ?? [:]
        for _ in 0..<4 {
            if meta.truthy("lead_in_s") || !meta.truthy("source_asset_id") { break }
            let source = env.asset(meta.string("source_asset_id") ?? "")?.meta ?? [:]
            if meta.truthy("frames"), source.truthy("frames"), meta["frames"]?.intValue != source["frames"]?.intValue { break }
            meta = source
        }
        return meta
    }

    /// Vorlauf eines Takes (meta.lead_in_s, Windows seit 1.9.2): so viel überspringt der Schnitt am Anfang. Takes vom Mac
    /// haben keinen; ein Projektpaket von Windows bringt sie mit.
    static func leadTicks(_ assetID: String?, _ env: StudioEnvironment) -> Int {
        let lead = timingMeta(assetID, env)["lead_in_s"]?.doubleValue ?? 0
        return lead > 0 ? Studio.ticks(lead) : 0
    }

    /// Wo ein Take beim Übernehmen beginnt, dessen Szene bei `start` liegt. Latent-Kette: Seine ersten Bilder sind
    /// die letzten seiner Vorlage. Liegt die Vorlage auf derselben Spur und läuft bis dorthin, beginnt er bildgenau,
    /// wo diese Bilder in ihr laufen (ihr Take ist mit 8n+1 Bildern meist ein Bild länger als ihre Szene), sonst um die
    /// Überlappung vor dem Szenenanfang.
    static func chainStart(_ p: inout StudioProject, track: String, assetID: String, start: Int,
                           _ env: StudioEnvironment) -> Int {
        let carry = carryTicks(assetID, env)
        guard carry > 0 else { return start }
        let source = env.asset(assetID)?.meta["chain_asset_id"]?.stringValue
        let origin = origin(source, timing: true, env)
        // die Vorlage auch hochskaliert im Schnitt
        for c in p.clips where c.track == track && c.speed == 1.0 && Self.origin(c.assetID, timing: true, env) == origin {
            let duration = (try? media(&p, source ?? "", env).duration) ?? nil
            let at = c.start - c.inPoint + (duration ?? 0) - carry
            if c.start < at && at <= c.end && abs(at - (start - carry)) <= Studio.ticks(0.5) { return at }
        }
        return start - carry
    }

    /// (Start, übersprungener Anfang) eines neuen Clips, dessen Szene bei `start` liegt. Latent-Kette mit der Vorlage direkt
    /// davor: chainStart, der Clip beginnt mit den übernommenen Bildern unter einer Überblendung. Liegt dort etwas anderes
    /// (Zwischenschnitt) oder nichts, beginnt er am Szenenanfang nach den übernommenen Bildern (studio._chain_place).
    static func chainPlace(_ p: inout StudioProject, track: String, assetID: String, start: Int,
                           _ env: StudioEnvironment) -> (at: Int, skip: Int) {
        let carry = carryTicks(assetID, env)
        guard carry > 0 else { return (start, 0) }
        let source = origin(env.asset(assetID)?.meta["chain_asset_id"]?.stringValue, timing: true, env)
        var last: StudioClip?
        for c in p.clips where c.track == track && c.start < start && c.end >= start - carry - Studio.ticks(0.5) {
            if last == nil || c.start > last!.start { last = c }
        }
        guard let last, origin(last.source, timing: true, env) == source else { return (start, carry) }
        return (chainStart(&p, track: track, assetID: assetID, start: start, env), 0)
    }

    /// Eine Videoszene, die den Satz einer Sprecher-Szene als Ton nimmt (auf dem Mac nie, siehe `takesAudio`)
    static func speaks(_ s: StudioScene, _ env: StudioEnvironment) -> Bool {
        s.lane == "video" && s.kind == "video" && s.params.truthy("audio_from") && env.takesAudio(s.modelID)
    }

    /// Szenen, deren Länge ihr Take bestimmt: Sprecher, Musik, Geräusche und Videos, die einen Satz sprechen
    static func followsTake(_ s: StudioScene, _ env: StudioEnvironment) -> Bool { s.lane != "video" || speaks(s, env) }

    /// Länge des Clips einer Szene auf der Zeitleiste: bis zum Szenenende. Spricht die Szene einen Satz, der länger ist
    /// als sie, so lang wie ihr Take (studio._clip_length_for).
    static func clipLength(_ p: inout StudioProject, _ s: StudioScene, start: Int, at: Int, _ env: StudioEnvironment) -> Int {
        let length = start + s.duration - at
        guard speaks(s, env), let take = s.take, let m = try? media(&p, take, env), m.kind == "video", let d = m.duration,
              d > 0 else { return length }
        return max(length, d - leadTicks(take, env))
    }

    /// Länge, die ein unveränderter Clip mit dem neuen Take bekommt, und die Länge, die der Take bräuchte. Er wächst
    /// höchstens bis zum nächsten Clip seiner Spur (studio._refit).
    static func refit(_ p: inout StudioProject, _ s: StudioScene, start: Int, _ c: StudioClip,
                      _ env: StudioEnvironment) -> (length: Int, want: Int) {
        let at = chainStart(&p, track: c.track, assetID: s.take ?? "", start: start, env)
        let want = clipLength(&p, s, start: start, at: at, env)
        let after = p.clips.filter { $0.track == c.track && $0.start > c.start }.map(\.start).min()
        let room = after.map { max($0 - c.start, c.length) } ?? want
        return (min(want, room), want)
    }

    /// Liegt der Clip noch so, wie Übernehmen ihn gelegt hat: ab Medienanfang (oder nach dem Vorlauf) und so lang wie seine
    /// Szene. Latent-Kette: Ein Take mit übernommenem Anfang ist um die Überlappung länger, seine Vorlage endet dort, wo er
    /// beginnt. Ein Satz, der seinen eigenen Take bis zum Ende spielt, gilt auch als unberührt (studio._untouched).
    static func untouched(_ p: inout StudioProject, _ s: StudioScene, start: Int, _ c: StudioClip,
                          _ env: StudioEnvironment) -> Bool {
        let enter = c.inPoint - leadTicks(c.source, env), carry = carryTicks(c.source, env), frame = p.frameTicks
        let skipped = carry > 0 && abs(enter - carry) <= frame  // nach den übernommenen Bildern eingestiegen (chainPlace)
        if abs(enter) > frame && !skipped { return false }
        let expected = start + s.duration - (skipped ? start : chainStart(&p, track: c.track, assetID: c.assetID, start: start, env))
        if abs(c.length - expected) <= frame { return true }
        let follower = p.clips.first { $0.track == c.track && $0.start == c.end }
        if followsTake(s, env), c.speed == 1.0, c.laid == [c.inPoint, c.outPoint] { return true }  // Szene seitdem länger oder kürzer (rememberLaid)
        if followsTake(s, env), c.speed == 1.0, let m = try? media(&p, c.source, env), let own = m.duration, own > 0 {
            if abs(c.outPoint - own) <= frame { return true }
            // vom nächsten Clip begrenzt (refit); wer selbst genau dort geschnitten hat, bekommt dasselbe wieder
            if own > c.outPoint, let follower, follower.id != c.id { return true }
        }
        guard let follower, follower.transition?.kind == "dissolve", carryTicks(follower.assetID, env) > 0,
              c.length < expected else { return false }
        return env.asset(follower.assetID)?.meta["chain_asset_id"]?.stringValue == c.assetID
    }

    /// Vor einer neuen Länge der Szene (seit 1.12.4, studio._remember_laid): Liegt ihr Clip noch so, wie Übernehmen ihn
    /// gelegt hat, merkt er sich seinen Schnitt (`laid`). Eine Musik, die länger ist als ihre Szene, galt sonst nach dem
    /// Ziehen als „von dir geschnitten“: Die neue, längere endete im Schnitt dort, wo die alte geendet hatte.
    static func rememberLaid(_ p: inout StudioProject, _ s: StudioScene, _ env: StudioEnvironment) {
        let linked = p.clips.indices.filter { p.clips[$0].sceneID == s.id }
        guard followsTake(s, env), linked.count == 1, let i = linked.first else { return }
        var q = p  // in einer Kopie: conformTargets rückt Ton-Szenen an ihre Audio-Marker
        guard let start = conformTargets(&q)[s.id]?.start else { return }
        p.clips[i].laid = untouched(&q, s, start: start, p.clips[i], env) ? [p.clips[i].inPoint, p.clips[i].outPoint] : nil
    }

    /// Clips einer Szene im Schnitt auf ihren gewählten Take umstellen; Schnitt, Länge und Effekte bleiben. Mit `start`
    /// (Übernehmen) bekommt ein unveränderter Sprechersatz die Länge des neuen Takes: Sonst brach ein länger gesprochener
    /// Satz im Schnitt mitten im Wort ab (studio._swap_take).
    static func swapTake(_ p: inout StudioProject, _ s: StudioScene, _ linked: [String], start: Int?,
                         _ env: StudioEnvironment) throws -> Int {
        guard let take = s.take else { return 0 }
        var updated = 0
        for id in linked {
            guard let i = p.clips.firstIndex(where: { $0.id == id }), p.clips[i].source != take else { continue }
            let m = try media(&p, take, env)
            let old = p.clips[i]
            let flipped = old.isReversed || old.isMirrored
            let carryWas = carryTicks(old.source, env), carry = carryTicks(take, env)
            let leadWas = leadTicks(old.source, env), lead = leadTicks(take, env)
            let fresh = start != nil && linked.count == 1 && followsTake(s, env) && old.speed == 1.0 && !flipped
                && carryWas == carry && untouched(&p, s, start: start ?? 0, old, env)
            // Vorlauf: Der Einstieg rückt um den Unterschied von altem und neuem Take, der eigene Schnitt und die Länge bleiben
            let shift = old.isReversed || m.kind != "video" ? 0 : lead - leadWas
            p.clips[i].assetID = take
            if flipped {  // der neue Take läuft genauso rückwärts oder gespiegelt
                p.clips[i].sourceAssetID = take
                p.clips[i].assetID = try derivedMedia(&p, take, reverse: old.isReversed, mirror: old.isMirrored, env)
            }
            if carry != carryWas, m.kind == "video", !flipped {
                updated += 1 + (try swapChained(&p, id, m, zeroWas: leadWas + carryWas, zero: lead + carry,
                                                carryWas: carryWas, carry: carry, env))
                continue
            }
            let moved = max(0, p.clips[i].inPoint + shift) - p.clips[i].inPoint
            p.clips[i].inPoint += moved
            p.clips[i].outPoint += moved
            if fresh, let start { p.clips[i].outPoint = p.clips[i].inPoint + refit(&p, s, start: start, p.clips[i], env).length }
            p.clips[i].laid = nil
            if m.kind != "image", let d = m.duration, d != 0 { clamp(&p, i, to: d) }
            updated += 1
            // Abgetrennter Ton dieses Clips wechselt mit, Lautstärke und eigener Schnitt bleiben. Hat der neue Take keinen
            // Ton, bleibt der alte
            guard m.kind == "video", m.audio == true else { continue }
            let video = p.clips[i]
            for k in p.clips.indices where p.clips[k].detachedFrom == video.id && p.clips[k].assetID != video.assetID {
                p.clips[k].assetID = video.assetID
                if fresh, p.clips[k].inPoint == old.inPoint, p.clips[k].outPoint == old.outPoint {  // wächst mit dem Bild
                    p.clips[k].inPoint = video.inPoint
                    p.clips[k].outPoint = video.outPoint
                } else {
                    let step = max(0, p.clips[k].inPoint + moved) - p.clips[k].inPoint  // synchron mit dem Bild
                    p.clips[k].inPoint += step
                    p.clips[k].outPoint += step
                    if let d = m.duration, d != 0 { clamp(&p, k, to: d) }
                }
                updated += 1
            }
        }
        return updated
    }

    private static func clamp(_ p: inout StudioProject, _ i: Int, to duration: Int) {
        p.clips[i].outPoint = min(p.clips[i].outPoint, duration)
        p.clips[i].inPoint = min(p.clips[i].inPoint, max(0, p.clips[i].outPoint - p.frameTicks))
    }

    /// Take-Tausch, bei dem sich der übernommene Anfang ändert (Anschluss nachträglich gesetzt oder gelöst). zero: wo im
    /// Take die Szene beginnt (Vorlauf plus übernommene Bilder). Jedes Bild bleibt an seiner Stelle der Szene; zeigte der
    /// Clip übernommene Bilder vor dem Szenenanfang, die der neue Take nicht hat, beginnt er später und der Clip davor
    /// bekommt sein Ende zurück (studio._swap_chained). Liefert, wie viele abgetrennte Tonclips mitgegangen sind.
    private static func swapChained(_ p: inout StudioProject, _ id: String, _ m: StudioMedia, zeroWas: Int, zero: Int,
                                    carryWas: Int, carry: Int, _ env: StudioEnvironment) throws -> Int {
        var c = p.clips[try p.clipIndex(id)]
        let was = c
        let before = min(max(0, zeroWas - c.inPoint), carryWas)
        let cut = before - min(before, carry)
        let gap = Int((Double(cut) / c.speed).rounded(.toNearestOrEven))
        c.inPoint = max(0, c.inPoint + zero - zeroWas + cut)
        c.outPoint += zero - zeroWas
        c.start += gap
        if let d = m.duration, d != 0 { c.outPoint = min(c.outPoint, d) }
        c.outPoint = max(c.outPoint, c.inPoint + p.frameTicks)
        if gap != 0 {
            if let tr = c.transition, tr.kind == "dissolve", tr.duration <= carryWas {
                c.transition = carry > 0 ? StudioTransition(kind: "dissolve", duration: carry) : nil
            }
            for k in p.clips.indices where p.clips[k].id != id && p.clips[k].track == c.track && p.clips[k].end == was.start {
                let room = try media(&p, p.clips[k].assetID, env)
                let more = p.clips[k].outPoint + Int((Double(gap) * p.clips[k].speed).rounded(.toNearestOrEven))
                if room.kind != "image", let d = room.duration, d != 0 {
                    p.clips[k].outPoint = min(more, max(p.clips[k].outPoint, d))
                } else {
                    p.clips[k].outPoint = more
                }
            }
        }
        p.clips[try p.clipIndex(id)] = c
        guard m.audio == true else { return 0 }
        var count = 0
        for k in p.clips.indices where p.clips[k].detachedFrom == id && p.clips[k].assetID != c.assetID {
            p.clips[k].assetID = c.assetID
            if (p.clips[k].start, p.clips[k].inPoint, p.clips[k].outPoint) == (was.start, was.inPoint, was.outPoint) {
                (p.clips[k].start, p.clips[k].inPoint, p.clips[k].outPoint) = (c.start, c.inPoint, c.outPoint)
            } else {  // eigener Schnitt: gleicher Inhalt an gleicher Stelle
                p.clips[k].inPoint = max(0, p.clips[k].inPoint + zero - zeroWas)
                p.clips[k].outPoint = max(p.clips[k].outPoint + zero - zeroWas, p.clips[k].inPoint + p.frameTicks)
                if let d = m.duration, d != 0 { p.clips[k].outPoint = min(p.clips[k].outPoint, d) }
            }
            count += 1
        }
        return count
    }

    /// Ein unveränderter Clip, dessen neuer Take an die Szene davor anschließt: liegen wie ein neu gelegter, also mit der
    /// Überblendung über die übernommenen Bilder. false, wenn seine Vorlage nicht direkt davor liegt (studio._join_chain).
    private static func joinChain(_ p: inout StudioProject, _ s: StudioScene, _ id: String, start: Int,
                                  _ env: StudioEnvironment) throws -> Bool {
        guard let take = s.take, !p.clips.contains(where: { $0.detachedFrom == id }) else { return false }
        var c = p.clips[try p.clipIndex(id)]
        var others = p
        others.clips.removeAll { $0.id == id }
        let (at, skip) = chainPlace(&others, track: c.track, assetID: take, start: start, env)
        guard skip == 0, at < c.start else { return false }
        let end = c.end
        c.inPoint = leadTicks(take, env)
        c.start = at
        let duration = try media(&p, take, env).duration ?? 0
        c.outPoint = min(c.inPoint + end - at, duration != 0 ? duration : c.outPoint)
        c.transition = nil
        p.clips[try p.clipIndex(id)] = c
        overwrite(&p, id)
        let i = try p.clipIndex(id)
        p.clips[i].transition = StudioTransition(kind: "dissolve", duration: min(carryTicks(take, env), p.clips[i].length))
        return true
    }

    /// Reihenfolge, in der das Übernehmen neue Clips legt (der Plan rechnet in derselben). Takes mit übernommenem Anfang
    /// (Latent-Kette) zuletzt und nach Zeit: Ihre Vorlage liegt dann schon im Schnitt, und eine später gelegte Vorlage
    /// überdeckt ihren Anfang nicht. Videos, die einen Satz sprechen, nach den übrigen (studio._conform_order).
    private static func conformOrder(_ p: StudioProject, _ targets: [String: (start: Int, track: String)],
                                     _ env: StudioEnvironment) -> [StudioScene] {
        typealias Row = (chained: Int, speaks: Int, start: Int, index: Int, scene: StudioScene)
        var rows: [Row] = []
        for (i, s) in p.scenes.enumerated() {
            let chained = s.take.map { carryTicks($0, env) > 0 } ?? false
            let start: Int = chained ? (targets[s.id]?.start ?? 0) : 0
            rows.append((chained ? 1 : 0, speaks(s, env) ? 1 : 0, start, i, s))
        }
        rows.sort { x, y in
            if x.chained != y.chained { return x.chained < y.chained }
            if x.speaks != y.speaks { return x.speaks < y.speaks }
            return x.start != y.start ? x.start < y.start : x.index < y.index
        }
        return rows.map(\.scene)
    }

    /// Komposition übernehmen: legt die gewählten Takes in den Schnitt, tauscht neu erzeugtes Material in
    /// verbundenen Clips aus und wertet die Marker aus (place, transition, audio). Wahlweise nur scenes [ids]; neue
    /// Clips, die andere überdecken würden, dann nur für die Szenen in overwrite [ids].
    static func conform(_ p: inout StudioProject, _ a: StudioParams, _ env: StudioEnvironment) throws -> JSONValue {
        var created = 0, updated = 0, transitions = 0
        let only = a["scenes"]?.arrayValue.map { Set($0.compactMap(\.stringValue)) }
        let allowed = Set((a["overwrite"]?.arrayValue ?? []).compactMap(\.stringValue))
        var skipped: [JSONValue] = []
        let targets = conformTargets(&p)
        let spoken = spokenInVideo(p, env)
        for s in conformOrder(p, targets, env) {
            guard let take = s.take else { continue }
            if let only, !only.contains(s.id) { continue }
            let (start, target) = targets[s.id]!
            var track = target
            let linked = p.clips.filter { $0.sceneID == s.id }
            // der Satz klingt schon im Video, das ihn als Ton nimmt (params.audio_from; auf dem Mac nie)
            if spoken.contains(s.id) && linked.isEmpty { continue }
            if let c = linked.first {
                let joins = linked.count == 1 && carryTicks(take, env) > 0 && carryTicks(c.source, env) == 0 && c.speed == 1.0
                    && !c.isReversed && !c.isMirrored && untouched(&p, s, start: start, c, env)
                updated += try swapTake(&p, s, linked.map(\.id), start: start, env)
                if joins, try joinChain(&p, s, c.id, start: start, env) { transitions += 1 }
                continue
            }
            if track == Studio.newVoiceTrack {
                track = voiceTrack(&p)  // erste Sprecherzeile: Spur „Stimme“ anlegen
            } else if track == Studio.newSfxTrack {
                track = laneTrack(&p, "sfx")  // erstes Geräusch: Spur „Klang“ anlegen
            }
            // Latent-Kette: Der Take beginnt mit der letzten Sekunde seiner Vorlage; er liegt um diese Bilder früher,
            // der Clip davor wird dort gekürzt und läuft unter einer Überblendung genau dieser Länge aus. Liegt dort eine
            // andere Szene (Zwischenschnitt), steigt er stattdessen nach diesen Bildern ein.
            let carry = carryTicks(take, env)
            let (at, skip) = chainPlace(&p, track: track, assetID: take, start: start, env)
            let clip = try newClip(&p, track: track, assetID: take, start: at, length: clipLength(&p, s, start: start, at: at, env),
                                   inPoint: leadTicks(take, env) + skip, sceneID: s.id, env: env)
            // Überdecken zählt erst ab dem Szenenanfang: die gewollte Überlappung ist kein Überschreiben
            let covers = p.clips.contains { $0.track == track && $0.start < clip.end && $0.end > start }
            if covers, only != nil, !allowed.contains(s.id) {
                skipped.append(.string(s.id))  // der Nutzer hat das Überschreiben hier nicht erlaubt
                continue
            }
            p.clips.append(clip)
            overwrite(&p, clip.id)
            if carry > 0, skip == 0, let i = p.clips.firstIndex(where: { $0.id == clip.id }),
               p.clips.contains(where: { $0.id != clip.id && $0.track == track && $0.end == p.clips[i].start }) {
                p.clips[i].transition = StudioTransition(kind: "dissolve", duration: min(carry, p.clips[i].length))
                transitions += 1
            }
            created += 1
        }
        // Übergang-Marker: Überblendung auf den Clip, der dort (± eine halbe Sekunde) beginnt
        for m in p.markers where m.kind == "transition" {
            if try applyTransitionMarker(&p, m) { transitions += 1 }
        }
        p.sortClips()
        return .object(["created": .int(created), "updated": .int(updated), "transitions": .int(transitions),
                        "skipped": .array(skipped)])
    }

    /// Was „Übernehmen“ täte, ohne etwas zu ändern. Je Szene mit Take ein Eintrag: `create` (noch kein verbundener
    /// Clip; `overlaps` nennt die Clips, die er überdecken würde, `in_edit`, wenn der Take schon als Clip im Schnitt
    /// liegt), `replace` (verbundene Clips bekommen den neuen Take; `edited`, wenn ihre Länge nicht mehr der Szene
    /// entspricht oder sie geschnitten sind; `new_length_s`, wenn ein neuer Satz länger oder kürzer ist, `cut_s`, wenn der
    /// nächste Clip ihn abschneidet) oder `same`. `default` ist der Vorschlag für das Häkchen.
    static func conformPlan(_ project: StudioProject, _ env: StudioEnvironment) -> JSONValue {
        var q = project
        let targets = conformTargets(&q)
        let voiceBefore = laneTrackID(q, "voice") != nil
        let sfxBefore = laneTrackID(q, "sfx") != nil
        let inEdit = Set(q.clips.map(\.assetID)).union(q.clips.map(\.source))
        var items: [(scene: String, json: JSONValue)] = []
        var without = 0
        let spoken = spokenInVideo(q, env)
        let linkedScenes = Set(q.clips.compactMap(\.sceneID))
        // Neue Clips aus diesem Übernehmen zählen für die folgenden mit: Dort liegen sie dann schon im Schnitt
        var made: [StudioClip] = []
        for s in conformOrder(q, targets, env) {
            if spoken.contains(s.id) && !linkedScenes.contains(s.id) { continue }  // klingt schon im Video
            guard let take = s.take else {
                without += 1
                continue
            }
            let (start, target) = targets[s.id]!
            var track = target
            let linked = q.clips.filter { $0.sceneID == s.id }
            if linked.isEmpty, [Studio.newVoiceTrack, Studio.newSfxTrack].contains(track) {
                track = laneTrack(&q, track == Studio.newVoiceTrack ? "voice" : "sfx")  // die Spur, die entstünde
            }
            var base: [String: JSONValue] = ["scene_id": .string(s.id), "lane": .string(s.lane), "track": .string(track),
                                             "title": .string(!s.title.isEmpty ? s.title : (!s.prompt.isEmpty ? Studio.brief(s.prompt) : s.id))]
            base.merge(trackInfo(q, track, new: !(s.lane == "voice" ? voiceBefore : sfxBefore))) { _, new in new }
            if let first = linked.first {
                let changed = linked.contains { $0.source != take }
                let edited = linked.count > 1 || !untouched(&q, s, start: start, first, env)
                if changed, !edited, followsTake(s, env) {  // neuer Satz, neue Länge (swapTake)
                    let (length, want) = refit(&q, s, start: start, first, env)
                    if abs(length - first.length) > q.frameTicks { base["new_length_s"] = .double(round3(Studio.seconds(length))) }
                    if want - length > q.frameTicks { base["cut_s"] = .double(round3(Studio.seconds(want - length))) }
                }
                base["action"] = .string(changed ? "replace" : "same")
                base["clip_ids"] = .array(linked.map { .string($0.id) })
                base["track"] = .string(first.track)
                base.removeValue(forKey: "track_name")
                base.removeValue(forKey: "track_new")
                base.merge(trackInfo(q, first.track)) { _, new in new }
                base["start_s"] = .double(round3(Studio.seconds(first.start)))
                base["length_s"] = .double(round3(Studio.seconds(linked.reduce(0) { $0 + $1.length })))
                base["scene_s"] = .double(round3(Studio.seconds(s.duration)))
                base["edited"] = .bool(edited)
                base["default"] = .bool(changed && !edited)
                items.append((s.id, .object(base)))
                continue
            }
            let clip: StudioClip
            do {
                var with = q
                with.clips += made
                let (at, skip) = chainPlace(&with, track: track, assetID: take, start: start, env)
                clip = try newClip(&q, track: track, assetID: take, start: at, length: clipLength(&q, s, start: start, at: at, env),
                                   inPoint: leadTicks(take, env) + skip, sceneID: s.id, env: env)
            } catch {
                base["action"] = .string("error")
                base["error"] = .string(error.localizedDescription)
                base["default"] = .bool(false)
                items.append((s.id, .object(base)))
                continue
            }
            // wie in conform: die gewollte Überlappung einer Latent-Kette vor dem Szenenanfang ist kein Überdecken
            let covered = (q.clips + made).filter { $0.track == track && $0.start < clip.end && $0.end > start }
            let overlaps: [JSONValue] = covered.map { c in
                .object(["clip_id": .string(c.id), "title": .string(clipLabel(q, c, env)),
                         "seconds": .double(round3(Studio.seconds(min(c.end, clip.end) - max(c.start, start))))])
            }
            // Ein Video mit längerem Satz überdeckt den Anfang der nächsten neuen Szene gewollt; Vorhandenes nicht
            let own = Set(made.map(\.id))
            let overNewOnly = !covered.isEmpty && speaks(s, env) && covered.allSatisfy { own.contains($0.id) }
            made.append(clip)
            let dup = inEdit.contains(take)
            base["action"] = .string("create")
            base["start_s"] = .double(round3(Studio.seconds(start)))
            base["length_s"] = .double(round3(Studio.seconds(clip.length)))
            base["overlaps"] = .array(overlaps)
            base["in_edit"] = .bool(dup)
            base["default"] = .bool((overlaps.isEmpty || overNewOnly) && !dup)
            items.append((s.id, .object(base)))
        }
        // angezeigt in der Reihenfolge der Szenen
        var rows: [JSONValue] = []
        for s in q.scenes { rows += items.filter { $0.scene == s.id }.map(\.json) }
        let markers = q.markers.filter { $0.kind == "transition" }.count
        return .object(["items": .array(rows), "without_take": .int(without), "transition_markers": .int(markers),
                        "spoken_in_video": .int(spoken.subtracting(linkedScenes).count)])
    }

    private static func round3(_ x: Double) -> Double { (x * 1000).rounded(.toNearestOrEven) / 1000 }

    /// Anschluss-Marker: Die Videoszene, die am Marker (± eine halbe Sekunde) beginnt, setzt die Videoszene davor
    /// fort, wenn sie nicht schon eine eigene Vorlage hat. Nur abgeleitet, nicht gespeichert: Szenen-ID →
    /// (Vorlage, Marker).
    static func resolvedChains(_ p: StudioProject) -> [String: (from: String, marker: String)] {
        let half = Studio.ticks(0.5)
        let video = p.scenes.filter { $0.lane == "video" }
        var out: [String: (from: String, marker: String)] = [:]
        for m in p.markers where m.kind == "chain" {
            guard let after = video.first(where: { abs($0.start - m.at) <= half }) else { continue }
            let before = video.filter { $0.end <= m.at + half && $0.id != after.id }
            if after.chainFrom == nil, out[after.id] == nil, after.kind == "video", let source = before.max(by: { $0.start < $1.start }) {
                out[after.id] = (source.id, m.id)
            }
        }
        return out
    }
}
