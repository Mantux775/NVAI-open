import Foundation

extension StudioOutline {
    /// Wer den Vorschlag schreibt: das Sprachmodell der gewählten Remote-GPU, sonst Qwen3 aus FLUX.2 Klein auf diesem Mac. Einen
    /// angehaltenen Server weckt ein Text nicht, solange der Mac ihn selbst schreiben kann.
    enum Writer: Sendable, Equatable { case server(String), mac }

    static func writer() -> Writer? {
        let mac = Models.expansionModel != nil && RemoteKit.shared?.texts["outline"]?["system"]?.stringValue != nil
        guard let s = RemoteStore.shared.active, s.usable else { return mac ? .mac : nil }
        return mac && s.asleep != nil ? .mac : .server(s.id)
    }

    /// Was fehlt, wenn niemand schreiben kann
    static var needs: String {
        t("„Szenen vorschlagen“ braucht FLUX.2 Klein (dessen Text-Encoder schreibt) oder eine Remote-GPU mit FLUX 3. Beides steht unter „Modelle“.",
          "“Suggest the scenes” needs FLUX.2 Klein (its text encoder does the writing) or a remote GPU with FLUX 3. Both are under “Models”.")
    }

    /// Vorschläge je Szene, in der Sprache der Idee. Blockiert, bis sie da sind (dort rund 5 bis 20 s, auf einem M1 rund eine Minute).
    static func suggest(_ r: Request) async throws -> [Made] {
        guard let who = writer() else { throw APIError(409, needs) }
        if case .server(let id) = who {
            do {
                let answer = try await RemoteJobs.ask(id, "POST", "/api/studio/wizard/scenes", r.json, timeout: 960)
                RemoteWatch.touch(id)
                await RemoteJobs.tidyIdle(id)
                let made = (answer["scenes"]?.arrayValue ?? []).map {
                    Made(framing: $0["framing"]?.stringValue ?? "medium", action: $0["action"]?.stringValue ?? "", line: $0["line"]?.stringValue ?? "",
                         speaker: $0["speaker"]?.stringValue ?? "")
                }
                guard !made.isEmpty else { throw unreadable }
                return made
            } catch let error as APIError where error.status == 409 && Models.expansionModel != nil {
                // dort liegt kein Sprachmodell: dann schreibt der Mac
            }
        }
        let text = try await JobQueue.expandAndWait(message(r, RemoteKit.shared?.texts ?? .null), target: .outline).expanded
        let made = scenes(text, r)
        guard !made.isEmpty else {
            AppLog.info("Scene suggestion was not readable: \(text.prefix(400))")
            throw unreadable
        }
        return made
    }

    private static var unreadable: APIError {
        APIError(502, t("Das Sprachmodell hat keine lesbaren Szenen geliefert. Bitte noch einmal versuchen oder die Idee etwas genauer beschreiben.",
                        "The language model returned no readable scenes. Please try again or describe the idea in a little more detail."))
    }
}
