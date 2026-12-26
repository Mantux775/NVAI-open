import Foundation

/// Eingaben beim Anmelden: was Anbieter zum Kopieren zeigen, geprüft wie unter Windows (remote.parse_target, _checked).
enum RemoteInput {
    struct Target: Equatable { var host: String?; var port: Int?; var user: String? }

    struct Checked: Sendable {
        var host: String
        var port: Int
        var user: String
        var name: String
        var priceH: Double?
        var currency: String?
        var provider: String?
    }

    /// Wörter einer Befehlszeile, Anführungszeichen halten zusammen
    static func words(_ text: String) -> [String] {
        var out: [String] = [], word = "", quote: Character?, open = false
        for ch in text {
            if let q = quote {
                if ch == q { quote = nil } else { word.append(ch) }
            } else if ch == "\"" || ch == "'" {
                quote = ch; open = true
            } else if ch.isWhitespace {
                if open || !word.isEmpty { out.append(word) }
                word = ""; open = false
            } else { word.append(ch) }
        }
        if open || !word.isEmpty { out.append(word) }
        return out
    }

    /// „ssh -p 22001 name@host -L 8080:localhost:8080“, „ssh://name@host:22“, „name@host:22001“ oder nur die Adresse
    static func parse(_ raw: String) -> Target {
        let text = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        let parts = words(text)
        guard let first = parts.first else { return Target() }
        var out = Target()
        let command = first.lowercased() == "ssh" || first.lowercased() == "ssh.exe"
        if !command && parts.count > 1 { return Target(host: text) }  // kein ssh-Befehl, keine einzelne Adresse: checked lehnt es ab
        let withValue = Set("BbcDEeFIiJLlmOoPpQRSWw")
        var i = command ? 1 : 0
        while i < parts.count {
            var p = parts[i]
            if p.hasPrefix("ssh://") {
                p = String(p.dropFirst(6))
                while p.hasSuffix("/") { p.removeLast() }
            }
            if p.hasPrefix("-"), p.count >= 2 {
                let flag = p[p.index(after: p.startIndex)]
                var value = String(p.dropFirst(2))
                if withValue.contains(flag) {
                    if value.isEmpty, i + 1 < parts.count { i += 1; value = parts[i] }
                    if flag == "p", let n = Int(value) { out.port = n } else if flag == "l" { out.user = value }
                }
            } else if out.host == nil {
                var host = p
                if let at = p.lastIndex(of: "@") {
                    out.user = String(p[..<at])
                    host = String(p[p.index(after: at)...])
                }
                if host.hasPrefix("["), let close = host.firstIndex(of: "]") {  // [IPv6]:Port
                    let rest = host[host.index(after: close)...]
                    if rest.hasPrefix(":"), let n = Int(rest.dropFirst()) { out.port = out.port ?? n }
                    host = String(host[host.index(after: host.startIndex)..<close])
                } else if host.filter({ $0 == ":" }).count == 1, let colon = host.firstIndex(of: ":"),
                          let n = Int(host[host.index(after: colon)...]) {
                    out.port = out.port ?? n
                    host = String(host[..<colon])
                }
                out.host = host
            }
            i += 1
        }
        return out
    }

    /// Fürs Formular: „ssh name@adresse -p 22001“ eingefügt → Felder; nil, solange nur eine Adresse dasteht
    static func split(_ text: String) -> (host: String, user: String, port: String?)? {
        guard text.contains("@") else { return nil }
        let x = parse(text)
        guard let host = x.host, let user = x.user, !host.isEmpty, !user.isEmpty else { return nil }
        return (host, user, x.port.map(String.init))
    }

    /// „0,64 €“, „$0.89“ oder eine Zahl: Betrag und Währungszeichen (ohne Zeichen das der Sprache)
    static func price(_ value: JSONValue?, currency: String? = nil) throws -> (Double?, String?) {
        let text: String
        switch value {
        case .string(let s)?: text = s.trimmingCharacters(in: .whitespacesAndNewlines)
        case .int(let i)?: text = String(i)
        case .double(let d)?: text = String(d)
        default: text = ""
        }
        if text.isEmpty { return (nil, nil) }
        let low = text.lowercased()
        let sign = [("€", ["€", "eur"]), ("$", ["$", "usd"]), ("£", ["£", "gbp"])].first { $0.1.contains { low.contains($0) } }?.0
        let number = text.range(of: #"\d+([.,]\d+)?"#, options: .regularExpression)
        let rest = number.map { text.replacingCharacters(in: $0, with: "") } ?? text
        guard let number, !rest.contains(where: \.isNumber), !text.contains("-"),
              let amount = Double(text[number].replacingOccurrences(of: ",", with: ".")), amount >= 0, amount < 1000 else {
            throw RemoteError(.input, t("Der Preis je Stunde ist keine Zahl.", "The price per hour is not a number."))
        }
        let known = currency.flatMap { ["€", "$", "£"].contains($0) ? $0 : nil }
        return ((amount * 10000).rounded() / 10000, sign ?? known ?? t("€", "$"))
    }

    static func isHost(_ host: String) -> Bool {
        guard host.count <= 253 else { return false }
        if host.contains(":") {
            var address = in6_addr()
            return host.withCString { inet_pton(AF_INET6, $0, &address) } == 1
        }
        return host.range(of: #"^[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?)*$"#, options: .regularExpression) != nil
    }

    /// Adresse, Port, Benutzer, Name und Preis aus dem Formular (`host` darf ein ganzer ssh-Befehl sein)
    static func checked(_ data: [String: JSONValue]) throws -> Checked {
        let given = parse(data["host"]?.stringValue ?? "")
        let host = (given.host ?? "").trimmingCharacters(in: CharacterSet(charactersIn: " ."))
        let typed = (data["user"]?.stringValue ?? "").trimmingCharacters(in: .whitespaces)
        let user = typed.isEmpty ? (given.user ?? "") : typed
        guard !host.isEmpty, isHost(host) else {
            throw RemoteError(.input, t("Die Adresse des Servers fehlt oder stimmt nicht. Sie steht beim Anbieter unter „SSH“.",
                                        "The server's address is missing or wrong. Your provider shows it under “SSH”."))
        }
        var port = given.port ?? 22
        if let p = data["port"], !p.isNull {
            if let text = p.stringValue { if !text.isEmpty { port = Int(text) ?? 0 } } else { port = p.intValue ?? 0 }
        }
        guard (1 ... 65535).contains(port) else {
            throw RemoteError(.input, t("Der Port muss zwischen 1 und 65535 liegen.", "The port must be between 1 and 65535."))
        }
        guard user.range(of: #"^[A-Za-z_][A-Za-z0-9_.-]{0,63}$"#, options: .regularExpression) != nil else {
            throw RemoteError(.input, t("Der Benutzername fehlt oder stimmt nicht.", "The user name is missing or wrong."))
        }
        let (amount, sign) = try price(data["price_h"], currency: data["currency"]?.stringValue)
        let name = (data["name"]?.stringValue ?? "").split(whereSeparator: \.isWhitespace).joined(separator: " ")
        return Checked(host: host, port: port, user: user, name: String(name.prefix(60)), priceH: amount, currency: sign,
                       provider: RemoteProviders.of(host: host))
    }
}
