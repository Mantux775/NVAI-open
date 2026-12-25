import Foundation

/// „Meine Stimmen“ (seit 1.11.0, unter Windows voices.py; Nutzer 24.12.2026: „ich muss meine Stimme auch für andere Projekte
/// übernehmen können als ein asset, auch umbenennen und löschen, also mehrere aufgelistet im dropdown“).
///
/// Eine eigene Stimme ist ein Upload mit `meta.own_voice`: Listen und Verlauf zeigen sie nicht, „Verlauf leeren“ lässt sie
/// stehen. Auf dem Mac liegt alles in einer Ablage, ein Projekt nimmt sie deshalb ohne Kopie; braucht eins sie beim Löschen
/// noch, verschwindet sie nur aus der Liste. Angaben wie unter Windows: meta.recorded {said, language} (mit dem vorgelesenen
/// Text bleibt die Sprechweise erhalten), meta.original_name ist der Name.
enum VoiceLibrary {
    static let marker = "own_voice"
    static let nameMax = 60
    static let suffixes: Set<String> = ["wav", "mp3", "m4a", "aac", "aif", "aiff", "flac", "caf"]

    static func isVoice(_ a: AssetRecord?) -> Bool { a?.meta[marker]?.boolValue == true }

    /// Aus dem Rekorder oder als Stimme behalten, auch die Kopie in einem Paket von Windows
    static func isOwn(_ a: AssetRecord?) -> Bool { a?.meta["recorded"]?.objectValue != nil }

    static func name(_ a: AssetRecord) -> String {
        let raw = a.meta["original_name"]?.stringValue ?? ""
        if suffixes.contains((raw as NSString).pathExtension.lowercased()) { return (raw as NSString).deletingPathExtension }
        return raw.isEmpty ? (a.filename as NSString).deletingPathExtension : raw
    }

    static func said(_ a: AssetRecord) -> String { a.meta["recorded"]?["said"]?.stringValue ?? "" }
    static func language(_ a: AssetRecord) -> String { a.meta["recorded"]?["language"]?.stringValue ?? "" }

    static func recorded(_ said: String, _ language: String) -> JSONValue {
        .object(["said": .string(String(said.trimmingCharacters(in: .whitespacesAndNewlines).prefix(2000))),
                 "language": .string(language == "auto" ? "" : String(language.prefix(5)))])
    }

    static func clean(_ name: String?) -> String {
        let words = (name ?? "").split(whereSeparator: \.isWhitespace).joined(separator: " ")
        return String(words.prefix(nameMax)).trimmingCharacters(in: .whitespaces)
    }

    /// Ein freier Name: „Meine Stimme“, „Meine Stimme 2“ …
    static func free(_ name: String, _ rows: [AssetRecord]) -> String {
        let taken = Set(rows.map { Self.name($0).lowercased() })
        var out = name, n = 2
        while taken.contains(out.lowercased()) {
            out = "\(name) \(n)"
            n += 1
        }
        return out
    }

    static func json(_ a: AssetRecord) -> [String: Any] {
        ["id": a.id, "name": name(a), "url": a.url, "filename": a.filename, "said": said(a), "language": language(a),
         "seconds": a.meta["seconds"]?.doubleValue ?? NSNull(), "created_at": a.createdAt]
    }

    /// Wortlaut einer Aufnahme fürs Klonen (jobs._voice_words): der angegebene, sonst der vorgelesene; soll der Akzent weg,
    /// nur der Stimmklang
    static func words(_ given: String, accent: String, of a: AssetRecord) -> String {
        accent == "remove" ? "" : given.isEmpty ? said(a) : given
    }

    /// Sprache, in der der Akzent der Aufnahme bleibt, sonst leer (registry.kept_accent)
    static func keptAccent(_ language: String, accent: String, of a: AssetRecord) -> String {
        let own = said(a).isEmpty ? "" : Self.language(a)
        let spoken = a.meta["accent_kept"]?.stringValue ?? own
        return !spoken.isEmpty && accent != "remove" && (language == "auto" || language == spoken) ? spoken : ""
    }

    /// Löschen: Ein wartender oder laufender Auftrag sperrt; was ein Projekt noch braucht, verschwindet nur aus der Liste.
    static func delete(_ id: String) async throws -> Int64 {
        if await JobQueue.shared.busyAssetIDs().contains(id) {
            throw APIError(422, t("Ein wartender oder laufender Auftrag braucht diese Stimme noch. Erst den Auftrag abwarten oder abbrechen.",
                                  "A waiting or running job still needs this voice. Wait for the job or cancel it first."))
        }
        let used = await StudioStore.shared.usedAssetIDs().contains(id)
        return try await AssetStore.shared.removeVoice(id, keepFile: used)
    }

    /// Befehle an ein Projekt: Nennt einer eine eigene Stimme ohne Text, gilt der vorgelesene (studio._voice_here)
    static func fill(_ params: StudioParams) -> StudioParams {
        var out = params
        if let id = params["voice_asset_id"]?.stringValue, let a = AssetSnapshot.shared.get(id), isVoice(a),
           (params["voice_text"]?.stringValue ?? "").trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            out["voice_text"] = .string(said(a))
        }
        if case .object(let inner)? = params["params"] { out["params"] = .object(fill(inner)) }
        if case .array(let steps)? = params["commands"] {
            out["commands"] = .array(steps.map { step in
                guard case .object(var o) = step, case .object(let p)? = o["params"] else { return step }
                o["params"] = .object(fill(p))
                return .object(o)
            })
        }
        return out
    }
}

/// Texte zum Vorlesen für „selbst aufnehmen“ (readingTexts.ts unter Windows), je Sprache von Qwen3-TTS: rund 10 bis 13 s in
/// ruhigem Ton, ganze Sätze ohne Namen und Zahlen, in der Ich-Form ohne männliche oder weibliche Endung.
enum ReadingTexts {
    static func of(_ language: String) -> [String] { all[language] ?? all["en"]! }

    /// Sprache, in der jemand zuerst vorliest: die der Szene, sonst die zuletzt benutzte, sonst die der Oberfläche
    static func first(_ wanted: String?, last: String?) -> String {
        [wanted, last, Lang.current == .de ? "de" : "en"].compactMap { $0 }.first { all[$0] != nil } ?? "en"
    }

    private static let all: [String: [String]] = [
        "de": [
            "Heute nehme ich meine Stimme auf. Ich spreche ganz normal, so wie ich einem Freund etwas erzähle. Draußen ist es ruhig, und ich habe alle Zeit der Welt.",
            "Am frühen Morgen lag noch Nebel über dem See. Ein kleines Boot schaukelte am Steg, irgendwo rief ein Vogel, und der erste Kaffee des Tages schmeckte besser als sonst.",
            "Wer eine gute Geschichte erzählt, braucht keine großen Worte. Ein offenes Fenster, ein alter Schlüssel und eine Frage genügen, und schon möchte jeder wissen, wie es weitergeht.",
        ],
        "en": [
            "Today I am recording my voice. I speak quite normally, the way I would tell a friend a story. It is quiet outside, and I have all the time in the world.",
            "Early in the morning there was still fog over the lake. A small boat rocked by the jetty, somewhere a bird was calling, and the first coffee of the day tasted better than usual.",
            "You do not need big words to tell a good story. An open window, an old key and one question are enough, and everybody wants to know what happens next.",
        ],
        "fr": [
            "Aujourd’hui, j’enregistre ma voix. Je parle tout à fait normalement, comme si je racontais quelque chose à un ami. Dehors, tout est calme, et j’ai tout mon temps.",
            "Tôt le matin, la brume couvrait encore le lac. Une petite barque se balançait près du ponton, un oiseau chantait quelque part, et le premier café du jour avait meilleur goût que d’habitude.",
        ],
        "es": [
            "Hoy grabo mi voz. Hablo con total normalidad, como si le contara algo a un amigo. Fuera todo está tranquilo y tengo todo el tiempo del mundo.",
            "Por la mañana temprano aún había niebla sobre el lago. Una barca pequeña se mecía junto al muelle, en algún lugar cantaba un pájaro, y el primer café del día sabía mejor que nunca.",
        ],
        "it": [
            "Oggi registro la mia voce. Parlo in modo del tutto normale, come se raccontassi qualcosa a un amico. Fuori è tranquillo e ho tutto il tempo del mondo.",
            "La mattina presto c’era ancora la nebbia sul lago. Una piccola barca dondolava accanto al molo, da qualche parte cantava un uccello, e il primo caffè della giornata era più buono del solito.",
        ],
        "pt": [
            "Hoje estou gravando a minha voz. Falo de um jeito normal, como se contasse uma história a um amigo. Lá fora está tudo calmo, e eu tenho todo o tempo do mundo.",
            "De manhã cedo ainda havia neblina sobre o lago. Um barquinho balançava junto ao cais, em algum lugar um pássaro cantava, e o primeiro café do dia estava melhor do que nunca.",
        ],
        "ru": [
            "Сегодня я записываю свой голос. Я говорю совершенно обычно, так, как рассказываю что-нибудь другу. На улице тихо, и у меня сколько угодно времени.",
            "Рано утром над озером ещё стоял туман. У причала покачивалась маленькая лодка, где-то пела птица, и первый кофе за день казался вкуснее обычного.",
        ],
        "zh": [
            "今天我来录制自己的声音。我用平常的语气说话，就像给朋友讲一件事。外面很安静，我有足够的时间。",
            "清晨，湖面上还笼罩着薄雾。一条小船在码头边轻轻摇晃，不知哪里传来鸟叫声，这天的第一杯咖啡比平时更香。",
        ],
        "ja": [
            "今日は自分の声を録音します。友だちに話をするときのように、いつもどおりに話しています。外はとても静かで、時間はたっぷりあります。",
            "朝早く、湖にはまだ霧がかかっていました。小さなボートが桟橋のそばで揺れ、どこかで鳥が鳴いていて、その日最初のコーヒーはいつもよりおいしく感じました。",
        ],
        "ko": [
            "오늘은 제 목소리를 녹음합니다. 친구에게 이야기를 들려주듯이 평소처럼 편하게 말하고 있어요. 밖은 조용하고, 시간은 아주 넉넉합니다.",
            "이른 아침, 호수 위에는 아직 안개가 끼어 있었습니다. 작은 배가 선착장 옆에서 흔들리고, 어디선가 새가 울고, 그날의 첫 커피는 평소보다 더 맛있었습니다.",
        ],
    ]
}
