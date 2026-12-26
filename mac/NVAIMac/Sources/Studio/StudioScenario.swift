import Foundation

extension StudioScenario {
    struct Plan: Sendable {
        var shots: [Shot]
        /// Das Sprachmodell lieferte nichts Lesbares: Die Sätze sind gleichmäßig verteilt
        var spread: Bool
        var seconds: Int { shots.reduce(0) { $0 + $1.seconds } }
    }

    /// Drehbuch aus dem Szenario, vom Sprachmodell des Servers oder dieses Macs. Blockiert, bis es da ist (je Minute Film rund 1 bis 3 Minuten).
    static func plan(_ scenario: String, seconds: Double, style: String, character: String) async throws -> Plan {
        guard let who = StudioOutline.writer() else { throw APIError(409, needs) }
        if case .server(let id) = who {
            let body: JSONValue = .object(["scenario": .string(String(scenario.prefix(20000))), "seconds": .double(min(Double(longest), max(3, seconds))),
                                           "style": .string(String(style.prefix(3000))), "character": .string(String(character.prefix(600)))])
            do {
                let answer = try await RemoteJobs.ask(id, "POST", "/api/studio/scenario/plan", body, timeout: 3600)
                RemoteWatch.touch(id)
                await RemoteJobs.tidyIdle(id)
                let shots = (answer["shots"]?.arrayValue ?? []).map { x in
                    Shot(seconds: x["seconds"]?.intValue ?? usual, continues: x["continues"]?.boolValue ?? false, prompt: x["prompt"]?.stringValue ?? "",
                         line: x["line"]?.stringValue ?? "", speaker: x["speaker"]?.stringValue ?? "", reanchor: x["reanchor"]?.boolValue ?? false)
                }
                return Plan(shots: shots, spread: answer["fallback"]?.boolValue ?? false)
            } catch let error as APIError where error.status == 409 && Models.expansionModel != nil {
                // dort liegt kein Sprachmodell: dann schreibt der Mac
            }
        }
        var out: [Shot] = [], bare = false
        for (part, secs) in parts(scenario, seconds) {
            let text = try await JobQueue.expandAndWait(message(part, secs, style: style, character: character, previous: out.last?.prompt ?? ""), target: .storyboard).expanded
            let found = shots(text)
            if found.isEmpty {
                AppLog.info("Storyboard was not readable: \(text.prefix(400))")
                bare = true
                out += self.spread(part, secs)
            } else {
                out += found  // ein Teil darf an den vorigen anschließen, `settled` prüft die Ketten
            }
        }
        return Plan(shots: settled(out, seconds), spread: bare)
    }

    static var needs: String {
        t("Das Drehbuch aus einem Szenario braucht FLUX.2 Klein (dessen Text-Encoder schreibt) oder eine Remote-GPU mit FLUX 3. Beides steht unter „Modelle“.",
          "The storyboard from a scenario needs FLUX.2 Klein (its text encoder does the writing) or a remote GPU with FLUX 3. Both are under “Models”.")
    }
}
