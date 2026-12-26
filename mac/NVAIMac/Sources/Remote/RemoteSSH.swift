import Darwin
import Foundation

/// Startet ein Programm des Systems (ssh, ssh-keygen) und sammelt seine Ausgabe.
enum Tool {
    struct Output: Sendable {
        var status: Int32
        var out: Data
        var err: String
        var timedOut = false
        var text: String { String(decoding: out, as: UTF8.self) }
    }

    private final class Box: @unchecked Sendable {
        private let lock = NSLock()
        private var _out = Data(), _err = Data(), _late = false
        func out(_ d: Data) { lock.withLock { _out = d } }
        func err(_ d: Data) { lock.withLock { _err = d } }
        func late() { lock.withLock { _late = true } }
        var all: (Data, Data, Bool) { lock.withLock { (_out, _err, _late) } }
    }

    /// Schreiben in ein beendetes Programm soll einen Fehler geben, nicht die App beenden (SIGPIPE)
    static func quiet(_ handle: FileHandle) { _ = fcntl(handle.fileDescriptor, F_SETNOSIGPIPE, 1) }

    static func run(_ path: String, _ args: [String], input: Data? = nil, inputFile: URL? = nil, env: [String: String] = [:],
                    timeout: Double = 60, sent: (@Sendable (Int64) -> Void)? = nil) async throws -> Output {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: path)
        p.arguments = args
        if !env.isEmpty { p.environment = ProcessInfo.processInfo.environment.merging(env) { $1 } }
        let out = Pipe(), err = Pipe(), feed = Pipe()
        p.standardOutput = out
        p.standardError = err
        var file: FileHandle?
        if let inputFile {
            file = try FileHandle(forReadingFrom: inputFile)
            p.standardInput = file
        } else {
            quiet(feed.fileHandleForWriting)
            p.standardInput = feed
        }
        let box = Box()
        let group = DispatchGroup()
        let queue = DispatchQueue.global(qos: .userInitiated)
        return try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { (done: CheckedContinuation<Output, Error>) in
                group.enter()
                p.terminationHandler = { _ in group.leave() }
                do { try p.run() } catch {
                    p.terminationHandler = nil
                    group.leave()
                    try? file?.close()
                    done.resume(throwing: error)
                    return
                }
                queue.async(group: group) { box.out(out.fileHandleForReading.readDataToEndOfFile()) }
                queue.async(group: group) { box.err(err.fileHandleForReading.readDataToEndOfFile()) }
                if file == nil {
                    queue.async {
                        if let input { try? feed.fileHandleForWriting.write(contentsOf: input) }
                        try? feed.fileHandleForWriting.close()
                    }
                }
                let limit = DispatchWorkItem {
                    guard p.isRunning else { return }
                    box.late()
                    p.terminate()
                    queue.asyncAfter(deadline: .now() + 3) { if p.isRunning { kill(p.processIdentifier, SIGKILL) } }
                }
                queue.asyncAfter(deadline: .now() + timeout, execute: limit)
                var watch: DispatchSourceTimer?
                if let sent, let file {
                    // Das Programm liest über denselben Dateizeiger: seine Stelle ist der Fortschritt
                    let timer = DispatchSource.makeTimerSource(queue: queue)
                    timer.schedule(deadline: .now() + 0.5, repeating: 0.7)
                    let fd = file.fileDescriptor
                    timer.setEventHandler { sent(Int64(lseek(fd, 0, SEEK_CUR))) }
                    timer.resume()
                    watch = timer
                }
                group.notify(queue: queue) {
                    limit.cancel()
                    watch?.cancel()
                    try? file?.close()
                    let (o, e, late) = box.all
                    done.resume(returning: Output(status: p.terminationStatus, out: o, err: String(decoding: e, as: UTF8.self), timedOut: late))
                }
            }
        } onCancel: {
            if p.isRunning { p.terminate() }
        }
    }
}

/// Schlüsselpaar dieser Installation (Ed25519): beim ersten Gebrauch mit ssh-keygen angelegt, nur für dieses Benutzerkonto
/// lesbar (0600, wie die Schlüssel in ~/.ssh). Die Schlüssel, der Agent und die Einstellungen in ~/.ssh bleiben unberührt.
enum RemoteKey {
    static var file: URL { RemoteStore.folder.appendingPathComponent("nvai_ed25519") }

    static func ensure() async throws {
        let fm = FileManager.default
        if fm.fileExists(atPath: file.path), fm.fileExists(atPath: file.path + ".pub") { return }
        try fm.createDirectory(at: RemoteStore.folder, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        try? fm.removeItem(at: file)
        try? fm.removeItem(atPath: file.path + ".pub")
        let made = try await Tool.run("/usr/bin/ssh-keygen", ["-q", "-t", "ed25519", "-N", "", "-C", "nvai-open", "-f", file.path], timeout: 30)
        guard made.status == 0, fm.fileExists(atPath: file.path) else {
            throw RemoteError(.setup, t("Der SSH-Schlüssel ließ sich nicht anlegen: ", "The SSH key could not be created: ") + made.err.prefix(200))
        }
    }

    /// Eine Zeile für authorized_keys oder das Schlüsselfeld des Anbieters
    static func publicLine() async throws -> String {
        try await ensure()
        return try String(contentsOfFile: file.path + ".pub", encoding: .utf8).trimmingCharacters(in: .whitespacesAndNewlines)
    }

    static func parts() async throws -> [String: String] {
        let line = try await publicLine()
        let words = line.split(separator: " ")
        guard words.count >= 2 else { throw RemoteError(.setup, "ssh-keygen") }
        return ["LINE": line, "BLOB": String(words[1])]
    }
}

/// Gibt ssh das Passwort genau einmal, ohne dass es in der Prozessliste, der Umgebung oder auf der Platte steht: ssh ruft das
/// kleine Skript auf, und das liest aus einer Röhre, die nur dieses Benutzerkonto öffnen darf.
private final class AskOnce: @unchecked Sendable {
    let folder: URL
    private let pipe: String
    private let lock = NSLock()
    private var over = false

    init(_ password: String) throws {
        folder = FileManager.default.temporaryDirectory.appendingPathComponent("nvai-" + UUID().uuidString.prefix(8), isDirectory: true)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        pipe = folder.appendingPathComponent("p").path
        let script = folder.appendingPathComponent("ask")
        try Data("#!/bin/sh\nexec /bin/cat \"$NVAI_ASK\"\n".utf8).write(to: script)
        try FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: script.path)
        guard mkfifo(pipe, 0o600) == 0 else { throw RemoteError(.setup, "mkfifo \(errno)") }
        let path = pipe
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            for _ in 0 ..< 3 {  // je Anmeldeverfahren (Passwort, Abfrage über die Tastatur) fragt ssh einmal
                let fd = open(path, O_WRONLY)  // wartet, bis das Skript liest
                guard fd >= 0 else { return }
                if self?.done ?? true { close(fd); return }
                _ = fcntl(fd, F_SETNOSIGPIPE, 1)
                let bytes = Array((password + "\n").utf8)
                _ = bytes.withUnsafeBytes { write(fd, $0.baseAddress, $0.count) }
                close(fd)
                usleep(200_000)
            }
        }
    }

    private var done: Bool { lock.withLock { over } }

    var environment: [String: String] {
        ["SSH_ASKPASS": folder.appendingPathComponent("ask").path, "SSH_ASKPASS_REQUIRE": "force", "DISPLAY": ":0", "NVAI_ASK": pipe]
    }

    func finish() {
        lock.withLock { over = true }
        let fd = open(pipe, O_RDONLY | O_NONBLOCK)  // weckt den wartenden Schreiber
        if fd >= 0 { usleep(50_000); close(fd) }
        try? FileManager.default.removeItem(at: folder)
    }
}

/// Eine offene Verbindung zu einem Server über das ssh von macOS: Ein Hauptprozess hält sie, jeder Befehl und jeder Anschluss läuft
/// darüber. Bricht sie ab, öffnet der nächste Aufruf eine neue.
actor RemoteLink {
    struct Address: Sendable, Equatable { var host: String; var port: Int; var user: String }

    let id: String
    private var master: Process?
    private var socket = ""
    private var opening: Task<Void, Error>?
    private var opened: Address?
    private(set) var lastError: String?

    init(_ id: String) { self.id = id }

    var alive: Bool { master?.isRunning == true && !socket.isEmpty }

    // MARK: Öffnen

    /// Dateien im Datenordner haben Leerzeichen im Pfad; ssh trennt Dateilisten daran, deshalb die Anführungszeichen
    private static func options(_ a: Address, alias: String, known: String, strict: Bool, password: Bool) -> [String] {
        var o = ["-F", "/dev/null", "-i", RemoteKey.file.path, "-p", String(a.port), "-l", a.user]
        for x in ["IdentitiesOnly=yes", "IdentityAgent=none", "UserKnownHostsFile=\"\(known)\"", "GlobalKnownHostsFile=/dev/null",
                  "HostKeyAlias=\(alias)", "StrictHostKeyChecking=\(strict ? "yes" : "accept-new")", "UpdateHostKeys=no", "CheckHostIP=no",
                  "ConnectTimeout=15", "ServerAliveInterval=25", "ServerAliveCountMax=4", "GSSAPIAuthentication=no", "ForwardAgent=no",
                  "LogLevel=ERROR", "NumberOfPasswordPrompts=1", "BatchMode=\(password ? "no" : "yes")",
                  "PreferredAuthentications=\(password ? "publickey,password,keyboard-interactive" : "publickey")"] { o += ["-o", x] }
        return o
    }

    static func knownHosts(_ key: String, alias: String) throws -> URL {
        let url = RemoteStore.folder.appendingPathComponent("known_\(alias)")
        try FileManager.default.createDirectory(at: RemoteStore.folder, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        try Data("\(alias) \(key)\n".utf8).write(to: url, options: .atomic)
        return url
    }

    /// Verbinden, wenn keine Verbindung offen ist
    func open() async throws {
        let s = try RemoteStore.shared.get(id)
        let now = Address(host: s.host, port: s.port, user: s.user)
        if alive, opened == now { return }
        if let opening { return try await opening.value }
        let task = Task<Void, Error> { _ = try await self.dial(now, hostKey: s.hostKey, password: nil) }
        opening = task
        defer { opening = nil }
        do {
            try await task.value
            lastError = nil
        } catch {
            lastError = (error as? RemoteError)?.text ?? error.localizedDescription
            throw error
        }
    }

    /// `hostKey` leer = der erste Kontakt: Der Schlüssel des Servers wird übernommen und zurückgegeben, danach muss er stimmen.
    @discardableResult
    func dial(_ a: Address, hostKey: String, password: String?) async throws -> String {
        await close()
        try await RemoteKey.ensure()
        let alias = id
        let known: URL
        if hostKey.isEmpty {
            known = FileManager.default.temporaryDirectory.appendingPathComponent("nvai-known-\(UUID().uuidString.prefix(8))")
        } else {
            known = try Self.knownHosts(hostKey, alias: alias)
        }
        defer { if hostKey.isEmpty { try? FileManager.default.removeItem(at: known) } }
        let ask = try password.map { try AskOnce($0) }
        defer { ask?.finish() }
        // Der Pfad der Steuerdatei darf höchstens 104 Zeichen haben, ssh hängt beim Anlegen noch 17 an
        let sock = NSTemporaryDirectory() + "nv" + UUID().uuidString.prefix(8)
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/ssh")
        p.arguments = ["-M", "-N", "-S", sock, "-o", "ControlPersist=no"]
            + Self.options(a, alias: alias, known: known.path, strict: !hostKey.isEmpty, password: password != nil) + [a.host]
        if let ask { p.environment = ProcessInfo.processInfo.environment.merging(ask.environment) { $1 } }
        p.standardInput = FileHandle.nullDevice
        p.standardOutput = FileHandle.nullDevice
        let err = Pipe()
        p.standardError = err
        let said = Said()
        err.fileHandleForReading.readabilityHandler = { h in
            let d = h.availableData
            if d.isEmpty { h.readabilityHandler = nil } else { said.add(d) }
        }
        try p.run()
        let end = Date().addingTimeInterval(password == nil ? 30 : 45)
        while true {
            if !p.isRunning {
                try? await Task.sleep(for: .milliseconds(80))
                throw Self.explain(said.text, password: password != nil)
            }
            if FileManager.default.fileExists(atPath: sock),
               let x = try? await Tool.run("/usr/bin/ssh", ["-F", "/dev/null", "-S", sock, "-O", "check", a.host], timeout: 5), x.status == 0 { break }
            if Date() > end || Task.isCancelled {
                p.terminate()
                if Task.isCancelled { throw CancellationError() }
                throw Self.explain("timed out", password: password != nil)
            }
            try? await Task.sleep(for: .milliseconds(120))
        }
        master = p
        socket = sock
        opened = a
        guard hostKey.isEmpty else { return hostKey }
        let line = (try? String(contentsOf: known, encoding: .utf8))?.split(separator: "\n").first { !$0.hasPrefix("#") } ?? ""
        return line.split(separator: " ").dropFirst().prefix(2).joined(separator: " ")
    }

    private final class Said: @unchecked Sendable {
        private let lock = NSLock()
        private var data = Data()
        func add(_ d: Data) { lock.withLock { if data.count < 20_000 { data.append(d) } } }
        var text: String { lock.withLock { String(decoding: data, as: UTF8.self) } }
    }

    func close() async {
        guard let p = master else { return }
        master = nil
        let s = socket
        socket = ""
        opened = nil
        if p.isRunning { p.terminate() }
        try? FileManager.default.removeItem(atPath: s)
    }

    /// Fehler von ssh in Worte fassen, mit denen der Nutzer etwas anfangen kann
    static func explain(_ raw: String, password: Bool) -> RemoteError {
        let s = raw.lowercased()
        if s.contains("host key verification failed") || s.contains("identification has changed") || s.contains("host key for") {
            return RemoteError(.hostKey, t(
                "Unter dieser Adresse antwortet ein anderer Rechner als beim Anmelden. Hast du den Server neu gemietet oder zurückgesetzt, "
                + "melde ihn neu an. Sonst nicht verbinden und beim Anbieter nachfragen.",
                "A different computer answers at this address than when you registered it. If you rented the server again or reset it, "
                + "register it again. Otherwise do not connect and ask the provider."))
        }
        if s.contains("permission denied") || s.contains("too many authentication failures") || s.contains("no supported authentication") {
            return password
                ? RemoteError(.auth, t(  // sagt zuerst, dass er antwortet: „abgelehnt“ las sich wie „blockiert die Verbindung“
                    "Der Server antwortet, lässt dich mit diesem Benutzer und Passwort aber nicht hinein. Bitte beides beim Anbieter noch "
                    + "einmal kopieren, in Chat-Nachrichten gehen leicht Zeichen verloren. Ohne Passwort geht es mit dem SSH-Schlüssel, der "
                    + "beim Anmelden unter den Feldern steht.",
                    "The server answers, but it does not let you in with this user name and password. Please copy both from your provider "
                    + "again; chat messages easily lose characters. Without a password it works with the SSH key shown below the fields when "
                    + "you register."))
                : RemoteError(.auth, t("Der Server nimmt den Schlüssel von NVAI-open nicht an. Trage ihn beim Anbieter ein oder gib das Passwort ein.",
                                       "The server does not accept the key of NVAI-open. Add it at your provider or enter the password."))
        }
        if s.contains("could not resolve hostname") {
            return RemoteError(.unreachable, t("Diese Adresse gibt es nicht. Bitte beim Anbieter noch einmal kopieren.",
                                               "This address does not exist. Please copy it from your provider again."))
        }
        return RemoteError(.unreachable, t(
            "Der Server antwortet nicht. Läuft er beim Anbieter schon? Nach dem Start dauert es oft ein bis zwei Minuten. Nach dem Einfrieren "
            + "kann sich auch der Port ändern.",
            "The server does not answer. Is it running at your provider yet? After a start it often takes one or two minutes. After freezing, "
            + "the port can change as well."))
    }

    // MARK: Benutzen

    private func client(_ more: [String]) throws -> [String] {
        guard alive, let a = opened else { throw Self.explain("closed", password: false) }
        // Dieselben Angaben wie beim Öffnen: Ist der Hauptprozess gerade gestorben, verbindet ssh selbst, und dann nur so
        let s = try? RemoteStore.shared.get(id)
        let known = RemoteStore.folder.appendingPathComponent("known_\(id)").path
        return ["-S", socket, "-o", "ControlMaster=no"] + Self.options(a, alias: id, known: known, strict: s != nil, password: false) + more
    }

    /// Ein sh-Skript auf dem Server ausführen (über die Eingabe, damit nichts in der Prozessliste steht). Gibt zurück, was zwischen
    /// den Marken steht; Begrüßungen aus Profilen fallen damit weg.
    func script(_ text: String, timeout: Double = 60) async throws -> String {
        try await open()
        return try await raw(text, timeout: timeout)
    }

    /// Wie `script`, über die schon offene Verbindung (beim Anmelden steht der Server noch in keiner Liste)
    func raw(_ text: String, timeout: Double = 60) async throws -> String {
        guard let a = opened else { throw Self.explain("closed", password: false) }
        let body = "export LC_ALL=C\nPATH=\"$PATH:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin\"\necho '@@nvai'\n\(text)\necho '@@end'\n"
        let x = try await Tool.run("/usr/bin/ssh", try client([a.host, "sh -s"]), input: Data(body.utf8), timeout: timeout)
        try Task.checkCancellation()
        if x.timedOut {
            throw RemoteError(.unreachable, t("Der Server braucht zu lange für eine Antwort.", "The server takes too long to answer."))
        }
        let out = x.text
        guard let start = out.range(of: "@@nvai\n") else {
            if x.status == 255 { throw Self.explain(x.err, password: false) }
            throw RemoteError(.noLinux, t("Der Server führt keine Befehle aus. NVAI-open braucht vollen SSH-Zugang mit einer Shell.",
                                          "The server does not run commands. NVAI-open needs full SSH access with a shell."))
        }
        let rest = out[start.upperBound...]
        if let end = rest.range(of: "@@end") { return String(rest[..<end.lowerBound]) }
        if x.status == 255 { throw Self.explain(x.err, password: false) }  // mitten im Skript abgerissen
        return String(rest)
    }

    /// Eine Datei nach ~/nvai-remote/<pfad> legen; erst unter anderem Namen, damit nie eine halbe dort steht
    func send(_ data: Data? = nil, file: URL? = nil, to path: String, timeout: Double = 600, sent: (@Sendable (Int64) -> Void)? = nil) async throws {
        try await open()
        guard let a = opened else { throw Self.explain("closed", password: false) }
        let dest = "nvai-remote/" + path
        let q = Self.quote(dest)
        let command = "umask 077; mkdir -p \(Self.quote((dest as NSString).deletingLastPathComponent)) && cat > \(q).part && mv -f \(q).part \(q) && echo stored"
        let x = try await Tool.run("/usr/bin/ssh", try client([a.host, "sh -c " + Self.quote(command)]), input: data ?? Data(), inputFile: file,
                                   timeout: timeout, sent: sent)
        try Task.checkCancellation()
        guard x.status == 0, x.text.contains("stored") else {
            if x.status == 255 || x.timedOut { throw Self.explain(x.err, password: false) }
            throw RemoteError(.setup, t("Die Datei ließ sich auf dem Server nicht ablegen: ", "The file could not be stored on the server: ") + x.err.prefix(200))
        }
    }

    static func quote(_ s: String) -> String { "'" + s.replacingOccurrences(of: "'", with: "'\\''") + "'" }

    /// Lokaler Anschluss auf einen Dienst, der nur auf dem Server selbst lauscht
    func forward(local: Int, to port: Int) async throws {
        try await open()
        guard let a = opened else { throw Self.explain("closed", password: false) }
        let x = try await Tool.run("/usr/bin/ssh", ["-F", "/dev/null", "-S", socket, "-O", "forward", "-L", "127.0.0.1:\(local):127.0.0.1:\(port)", a.host], timeout: 15)
        guard x.status == 0 else { throw Self.explain(x.err, password: false) }
    }

    /// Eine HTTP-Anfrage vom Server aus an einen seiner Dienste: Status und Anfang der Antwort, (0, "") = kein Webdienst
    func ask(_ host: String, _ port: Int, _ path: String) async -> (Int, String) {
        guard let a = opened, let base = try? client(["-W", (host.contains(":") ? "[\(host)]" : host) + ":\(port)", a.host]) else { return (0, "") }
        let request = "GET \(path) HTTP/1.1\r\nHost: localhost:\(port)\r\nAccept: application/json\r\nConnection: close\r\n\r\n"
        guard let x = try? await Tool.run("/usr/bin/ssh", base, input: Data(request.utf8), timeout: 5) else { return (0, "") }
        let text = String(decoding: x.out.prefix(6000), as: UTF8.self)
        guard text.hasPrefix("HTTP/1."), let code = Int(text.dropFirst(9).prefix(3)) else { return (0, "") }
        return (code, text)
    }
}

/// Je Server eine Verbindung
actor RemoteLinks {
    static let shared = RemoteLinks()
    private var links: [String: RemoteLink] = [:]

    func link(_ id: String) -> RemoteLink {
        if let l = links[id] { return l }
        let l = RemoteLink(id)
        links[id] = l
        return l
    }

    func known(_ id: String) -> RemoteLink? { links[id] }
    func put(_ link: RemoteLink) { links[link.id] = link }

    func drop(_ id: String) async {
        let l = links.removeValue(forKey: id)
        await l?.close()
    }

    func closeAll() async {
        for l in links.values { await l.close() }
        links = [:]
    }
}
