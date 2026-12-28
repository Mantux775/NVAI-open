import Foundation

/// Paket für soziale Netzwerke, wie studio.social_package unter Windows: je Plattform eine Fassung des Films (gleiche Formate nur
/// einmal), dazu ein Begleittext mit Hashtags vom Sprachmodell und ein Freigabe-Vermerk. Gepostet wird nichts, das Paket lädt der
/// Nutzer selbst hoch. Anweisungen und Beispiele fürs Sprachmodell kommen aus server/nvai (scripts/make-remote.py).
enum StudioSocial {
    struct Platform: Sendable, Identifiable {
        let id: String, label: String, preset: String, most: Int  // Höchstlänge in Sekunden
        var size: String {
            guard let p = StudioRender.preset(preset), let w = p.width, let h = p.height else { return "" }
            return "\(w) × \(h)"
        }
    }

    static let platforms = [
        Platform(id: "tiktok", label: "TikTok", preset: "shorts-1080x1920", most: 600),
        Platform(id: "instagram_reels", label: "Instagram Reels", preset: "shorts-1080x1920", most: 180),
        Platform(id: "instagram_feed", label: "Instagram Feed", preset: "feed-1080x1350", most: 60),
        Platform(id: "facebook_reels", label: "Facebook Reels", preset: "shorts-1080x1920", most: 90),
        Platform(id: "facebook_feed", label: "Facebook Feed", preset: "feed-1080x1350", most: 240),
        Platform(id: "facebook_video", label: "Facebook Video 16:9", preset: "youtube-1080p", most: 14400),
    ]
    static let languages = [("de", "Deutsch"), ("en", "English"), ("tr", "Türkçe"), ("fr", "Français"), ("es", "Español"), ("it", "Italiano"), ("zh", "中文")]

    static func platform(_ id: String) -> Platform? { platforms.first { $0.id == id } }

    // MARK: Begleittext

    private static var texts: JSONValue { RemoteKit.shared?.texts["social"] ?? .null }

    private static func tongue(_ language: String) -> String { texts["langs"]?[language]?.stringValue ?? "English" }

    private static func plain(_ s: String) -> String { s.split(whereSeparator: \.isWhitespace).joined(separator: " ") }

    /// Die gesprochenen Sätze des Films der Reihe nach: aus dem Schnitt, sonst aus den Sprecher-Szenen
    static func told(_ p: StudioProject) -> [String] {
        let edit = StudioCommands.subtitleLines(p).map(\.text)
        let lines = edit.isEmpty ? p.scenes.filter { $0.lane == "voice" }.sorted { $0.start < $1.start }.map(\.prompt) : edit
        return lines.map { String(plain($0).prefix(240)) }.filter { !$0.isEmpty }
    }

    /// Erst auf Englisch schreiben, dann übersetzen? Ja, wenn die Geschichte in einer anderen Sprache erzählt wird als der Text werden soll
    static func translated(_ p: StudioProject, _ language: String) -> Bool {
        guard language != "en", texts["langs"]?[language] != nil else { return false }
        let words = told(p).joined(separator: " ")
        return words.isEmpty || StudioOutline.language(words, "", RemoteKit.shared?.texts["words"]) != tongue(language).split(separator: " ").first.map(String.init)
    }

    /// Nachricht ans Sprachmodell: Sprache, Titel und die erzählte Geschichte; Bild-Prompts, gekürzt, nur wenn kaum jemand spricht
    static func message(_ p: StudioProject, _ language: String) -> String {
        let key = texts["langs"]?[language] == nil ? "en" : language, tongue = tongue(key), said = told(p)
        var out = ["Language: \(tongue)", "Title: \(p.name)"]
        if !said.isEmpty { out += ["The story, as it is told in it:"] + said.prefix(16).map { "- \($0)" } }
        if said.count < 3 {
            let seen = p.scenes.filter { $0.lane == "video" }.sorted { $0.start < $1.start }.map { String(plain($0.prompt).prefix(200)) }.filter { !$0.isEmpty }
            out += ["What is seen in it:"] + (seen.isEmpty ? ["- (no scene descriptions)"] : seen.prefix(8).map { "- \($0)" })
        }
        out += ["", "Example of the form, from another story:"] + (texts["example"]?[key]?.arrayValue ?? []).compactMap(\.stringValue)
        out += ["", "Now write the three lines for this story in \(tongue)."]
        return out.joined(separator: "\n")
    }

    static func translation(_ text: String, _ language: String) -> String {
        "Language: \(tongue(language))\n\n\(text)\n\nTranslate this post into \(tongue(language))."
    }

    /// Qwen3.5 auf diesem Mac: das 9B der Ton-Forensik, sonst das 4B von „Automatisch“ beim Restaurieren
    static var model: URL? { ForensicTranslate.directory ?? HelperModel.vision.localPath }

    private static var needs: String {
        t("Der Textvorschlag braucht Qwen3.5 4B (3,1 GB, Apache-2.0, unter „Modelle“) oder eine Remote-GPU mit FLUX 3. Mit FLUX.2 Klein allein geht er auf Englisch.",
          "The suggested text needs Qwen3.5 4B (3.1 GB, Apache-2.0, under “Models”) or a remote GPU with FLUX 3. With FLUX.2 Klein alone it works in English.")
    }

    /// Begleittext mit Hashtags vorschlagen. Blockiert, bis er da ist (M1: rund 10 s). Es schreibt Qwen3.5 auf diesem Mac, sonst das
    /// Sprachmodell der gewählten Remote-GPU, sonst der Text-Encoder von FLUX.2 Klein; der kann nur Englisch brauchbar
    static func suggest(_ p: StudioProject, _ language: String) async throws -> String {
        func compose(_ twice: Bool, _ write: (String, PromptTarget) async throws -> String) async throws -> String {
            let text = clean(try await write(message(p, twice ? "en" : language), .social))
            return twice ? clean(try await write(translation(text, language), .socialTranslate)) : text
        }
        let here: (String, PromptTarget) async throws -> String = { try await JobQueue.expandAndWait($0, target: $1).expanded }
        if model != nil {
            // Das 4B schreibt in anderen Sprachen holprig, aus dem Englischen übersetzt liest es sich gut
            return try await compose(language != "en" && (ForensicTranslate.directory == nil || !ForensicTranslate.large || translated(p, language)), here)
        }
        if let s = RemoteStore.shared.active, s.usable, s.asleep == nil {
            do {
                return try await compose(translated(p, language)) { text, _ in
                    let answer = try await RemoteJobs.ask(s.id, "POST", "/api/prompt/expand", .object(["prompt": .string(text), "target": .string("social")]), timeout: 960)
                    RemoteWatch.touch(s.id)
                    await RemoteJobs.tidyIdle(s.id)
                    return answer["expanded"]?.stringValue ?? ""
                }
            } catch let error as APIError where error.status == 409 && language == "en" && Models.expansionModel != nil {
                // dort liegt kein Sprachmodell: dann schreibt der Mac
            }
        }
        guard language == "en", Models.expansionModel != nil else { throw APIError(409, needs) }
        return try await compose(false, here)
    }

    private static func regex(_ pattern: String) -> NSRegularExpression { try! NSRegularExpression(pattern: pattern, options: .caseInsensitive) }
    private static let label = regex("^(?:\\S+\\s+){0,2}(?:hook(?:\\s+line)?|aufhänger|accroche|başlık|kanca|titel|title|gancho|titolo|标题|钩子|引子)\\s*[:：]\\s*")
    private static let tag = regex("#[^\\s#.,;:!?…、。，！？]+")
    private static let sentence = regex("(?<=[.!?…。！？])\\s*(?=\\S)")
    private static let leading = regex("\\b(?:use|with|and|hashtags?|tags?)\\W*$")
    private static let most = 320  // Zeichen ohne Hashtags: mehr liest unter einem kurzen Video niemand

    /// Aufräumen wie prompt_targets.social: Etiketten, Anführungszeichen und Markdown weg, Hashtags (höchstens sechs) in eine eigene
    /// letzte Zeile, ein zu langer Text endet nach ganzen Sätzen, höchstens 2200 Zeichen (Grenze von TikTok und Instagram)
    static func clean(_ text: String) -> String {
        func range(_ s: String) -> NSRange { NSRange(s.startIndex..., in: s) }
        var body: [String] = [], tags: [String] = []
        for line in text.replacingOccurrences(of: "\r", with: "").components(separatedBy: "\n") {
            var x = line.trimmingCharacters(in: .whitespaces).trimmingCharacters(in: ["*"]).trimmingCharacters(in: .whitespaces)
            var head = x.lowercased()
            while head.hasSuffix(":") { head.removeLast() }
            if x.isEmpty || ["post", "post text", "caption", "text", "hashtags"].contains(head) { continue }
            let bare = label.stringByReplacingMatches(in: x, range: range(x), withTemplate: "")
            let cut = String(bare.drop { "* ".contains($0) }).trimmingCharacters(in: .whitespaces)
            if !cut.isEmpty { x = cut }
            if x.count > 1, x.first == x.last, let q = x.first, "\"'“”".contains(q) { x = String(x.dropFirst().dropLast()).trimmingCharacters(in: .whitespaces) }
            let found = tag.matches(in: x, range: range(x)).compactMap { Range($0.range, in: x).map { r in String(x[r]) } }
            if found.count > 1 || x.hasPrefix("#") {
                tags += found
                let before = String(x[..<(x.firstIndex(of: "#") ?? x.endIndex)])
                x = leading.stringByReplacingMatches(in: before, range: range(before), withTemplate: "").trimmingCharacters(in: [" ", ":", "-", "–"])
            }
            if !x.isEmpty { body.append(x) }
        }
        if body.reduce(0, { $0 + $1.count }) > most {
            let all = body.flatMap { x -> [String] in
                let ns = x as NSString
                var out: [String] = [], at = 0
                for m in sentence.matches(in: x, range: range(x)) {
                    out.append(ns.substring(with: NSRange(location: at, length: m.range.location - at)))
                    at = NSMaxRange(m.range)
                }
                return out + [ns.substring(from: at)]
            }
            var kept: [String] = [], length = 0
            for (i, s) in all.enumerated() {
                if i > 1, length + s.count > most { break }
                kept.append(s)
                length += s.count
            }
            body = kept.count > 1 ? [kept[0], kept.dropFirst().joined(separator: " ")] : kept
        }
        let line = tags.reduce(into: [String]()) { if !$0.contains($1) { $0.append($1) } }.prefix(6).joined(separator: " ")
        return String((body + (line.isEmpty ? [] : [line])).joined(separator: "\n").prefix(2200)).trimmingCharacters(in: .whitespacesAndNewlines)
    }

    // MARK: Paket

    struct Made: Sendable { let id: String, exports: [String: String], warnings: [String] }

    /// Je benötigtem Format ein Export (Texte in den Sicherheitsrändern), der Text als Datei neben den Videos, der Eintrag im Projekt.
    /// Zu lange Schnitte stehen in `warnings`; exportiert wird trotzdem
    static func package(_ store: StudioStore, _ pid: String, platforms wanted: [String], fit: String, text: String, language: String,
                        subtitles: Bool) async throws -> Made {
        let chosen = platforms.filter { wanted.contains($0.id) }
        guard !chosen.isEmpty else { throw StudioError(t("Mindestens eine Plattform wählen.", "Choose at least one platform.")) }
        guard let mode = StudioRender.Fit(rawValue: fit) else { throw StudioError(t("Unbekannte Art einzupassen: \(fit)", "Unknown fit: \(fit)")) }
        let p = try await store.load(pid), length = Studio.seconds(p.editDuration), shown = Int(length.rounded())
        await StudioMediaProbe.prefetch(StudioMediaProbe.referencedAssets([:], p))
        _ = try StudioRender.plan(p, preset: chosen[0].preset, fit: mode, safe: true)  // Fehler sofort, nicht erst im Auftrag
        var warnings = chosen.filter { length > Double($0.most) }.map {
            t("\($0.label): höchstens \($0.most) s, der Schnitt hat \(shown) s.", "\($0.label): at most \($0.most) s, the edit has \(shown) s.")
        }
        if subtitles {
            if StudioCommands.subtitleLines(p).isEmpty {
                warnings.append(t("Keine Untertitel: Im Schnitt spricht niemand (keine Sprecher-Szene, kein Video mit Satz).",
                                  "No subtitles: nobody speaks in the edit (no narrator scene, no video with a line)."))
            } else {
                _ = try await store.apply(pid, "text.subtitles")
            }
        }
        var exports: [String: String] = [:]
        for x in chosen where exports[x.preset] == nil {
            exports[x.preset] = await JobQueue.shared.submitStudioExport(StudioExportRequest(projectID: pid, preset: x.preset, fit: mode, safe: true)).id
        }
        let (_, r) = try await store.apply(pid, "social.add", [
            "platforms": .array(chosen.map { .string($0.id) }), "fit": .string(fit), "text": .string(text.trimmingCharacters(in: .whitespacesAndNewlines)),
            "language": .string(language), "exports": .object(exports.mapValues(JSONValue.string)), "warnings": .array(warnings.map(JSONValue.string))])
        return Made(id: r["id"]?.stringValue ?? "", exports: exports, warnings: warnings)
    }

    static func packages(_ p: StudioProject) -> [JSONValue] { p.extra["social"]?.arrayValue ?? [] }

    /// Begleittext als Datei neben den Videos, mit Plattformen und Freigabe
    private static func file(_ p: StudioProject, _ pack: [String: JSONValue]) -> String {
        func stamp(_ key: String, _ format: String) -> String {
            let f = DateFormatter()
            f.locale = Locale(identifier: "en_US_POSIX")
            f.dateFormat = format
            return f.string(from: Date(timeIntervalSince1970: pack[key]?.doubleValue ?? 0))
        }
        let title = String(p.name.map { "/\\:*?\"<>|\n".contains($0) ? "-" : $0 }.prefix(60)).trimmingCharacters(in: .whitespaces)
        let name = "Social \(stamp("created_at", "yyyy-MM-dd HH-mm")) \(title).txt"
        let approved = pack["approved_at"]?.doubleValue == nil ? t("Noch nicht freigegeben", "Not approved yet")
            : t("Freigegeben am \(stamp("approved_at", "dd.MM.yyyy HH:mm"))", "Approved on \(stamp("approved_at", "yyyy-MM-dd HH:mm"))")
        let labels = (pack["platforms"]?.arrayValue ?? []).compactMap { $0.stringValue.flatMap(platform)?.label }.joined(separator: ", ")
        try? Data("\(labels)\n\(approved)\n\n\(pack["text"]?.stringValue ?? "")\n".utf8).write(to: AssetStore.shared.fileURL(name), options: .atomic)
        return name
    }

    // MARK: Befehle social.add, social.update, social.delete

    static func add(_ p: inout StudioProject, _ a: StudioParams, _ env: StudioEnvironment) throws -> JSONValue {
        var pack: [String: JSONValue] = [
            "id": .string(Studio.newID("soc")), "created_at": .double(Date().timeIntervalSince1970), "platforms": a["platforms"] ?? .array([]),
            "fit": a["fit"] ?? .string("blur"), "text": a["text"] ?? .string(""), "language": a["language"] ?? .string("en"),
            "exports": a["exports"] ?? .object([:]), "warnings": a["warnings"] ?? .array([]), "approved_at": .null]
        pack["text_file"] = .string(file(p, pack))
        p.extra["social"] = .array(packages(p) + [.object(pack)])
        return .object(["id": pack["id"] ?? .null, "text_file": pack["text_file"] ?? .null])
    }

    private static func find(_ p: StudioProject, _ a: StudioParams) throws -> Int {
        let id = a["id"]?.stringValue ?? ""
        guard let i = packages(p).firstIndex(where: { $0["id"]?.stringValue == id }) else {
            throw StudioError(t("Unbekanntes Paket: \(id)", "Unknown package: \(id)"), notFound: true)
        }
        return i
    }

    /// Text ändern und/oder freigeben; ein neuer Text nimmt die Freigabe zurück
    static func change(_ p: inout StudioProject, _ a: StudioParams, _ env: StudioEnvironment) throws -> JSONValue {
        let i = try find(p, a)
        var all = packages(p), pack = all[i].objectValue ?? [:]
        if let text = a["text"], (text.stringValue ?? "") != (pack["text"]?.stringValue ?? "") {
            pack["text"] = .string(text.stringValue ?? "")
            pack["approved_at"] = .null
        }
        if let yes = a["approved"] { pack["approved_at"] = yes.boolValue == true ? .double(Date().timeIntervalSince1970) : .null }
        pack["text_file"] = .string(file(p, pack))
        all[i] = .object(pack)
        p.extra["social"] = .array(all)
        return .null
    }

    /// Nur aus der Liste nehmen; Videos und Textdatei bleiben
    static func remove(_ p: inout StudioProject, _ a: StudioParams, _ env: StudioEnvironment) throws -> JSONValue {
        let i = try find(p, a)
        var all = packages(p)
        all.remove(at: i)
        p.extra["social"] = .array(all)
        return .null
    }
}
