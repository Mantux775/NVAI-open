import Foundation

/// „Prompt ausbauen“ auf der Remote-GPU: Das Sprachmodell dort schreibt, für das Format des gewählten Modells
enum RemoteExpand {
    struct Written: Sendable { var text: String; var seconds: Double }

    /// Modelle, die Bild und Ton zusammen rechnen: Der Text nennt dann auch die Geräusche
    static let sounding: Set<String> = ["ltx25", "ltx25_gguf", "ltx23", "kandinsky6", "minimax_h3", "minimax_h3_fast", "minimax_h3_ref2va", "minimax_h3_tiny"]

    static func target(_ m: FlowModel, start: Bool = false, multishot: Bool = false) -> String {
        if m.kind == "image" { return "image" }
        if m.kind == "audio" { return m.family == "stable_audio3" ? "music_sa3" : "sfx" }
        if ["minimax_h3", "minimax_h3_fast"].contains(m.family) { return "minimax" }
        if multishot { return "video_multishot" }
        if start { return "video_start" }
        return sounding.contains(m.family) ? "video_sound" : "video"
    }

    /// Rechnet dort gerade etwas, wartet der Text dahinter. Liegt auf dem Server nichts, das schreiben kann, übernimmt es
    /// FLUX.2 Klein auf diesem Mac, wenn es da ist; `here: false`: dann nicht (es sieht keine Bilder).
    static func run(_ server: String, prompt: String, target: String, size: (width: Int, height: Int)? = nil, style: String = "",
                    people: String = "", references: [String] = [], here fallback: Bool = true) async throws -> Written {
        var body: [String: JSONValue] = ["prompt": .string(prompt), "target": .string(target)]
        if let size { body["width"] = .int(size.width); body["height"] = .int(size.height) }
        if !style.isEmpty { body["style"] = .string(style) }
        if !people.isEmpty { body["people"] = .string(people) }
        let refs = references.filter { AssetSnapshot.shared.get($0) != nil }
        if !refs.isEmpty { body["reference_asset_ids"] = .array(refs.map(JSONValue.string)) }
        do {
            let host = await RemoteHosts.shared.host(server)
            try await host.ensure()
            // Hinter eigenen Aufträgen wartet der Text, hinter dem Clip eines anderen Rechners nicht: Das dauert zu lange, um davor zu sitzen
            if await RemoteOthers.look(server) > 0 { throw APIError(409, RemoteOthers.busyText) }
            RemoteWatch.touch(server)
            if !refs.isEmpty { try await RemoteJobs.lay(host, refs) }
            let r = try await host.call("POST", "/api/prompt/expand", .object(body), timeout: 960)
            RemoteWatch.touch(server)
            await RemoteJobs.tidyIdle(server)
            let text = (r["expanded"]?.stringValue ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            guard !text.isEmpty else { throw APIError(500, t("Der Prompt kam leer zurück.", "The prompt came back empty.")) }
            return Written(text: text, seconds: r["seconds"]?.doubleValue ?? 0)
        } catch let error as APIError where fallback && error.status == 409 && Models.expansionModel != nil {
            let here: PromptTarget = target == "image" ? .image : target.hasPrefix("video") || target.hasPrefix("scene") || target == "minimax" ? .video : .translate
            let r = try await JobQueue.expandAndWait(prompt, target: here)
            return Written(text: r.expanded.trimmingCharacters(in: .whitespacesAndNewlines), seconds: r.seconds)
        }
    }
}
