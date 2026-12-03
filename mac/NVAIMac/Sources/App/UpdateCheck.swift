import AppKit
import Foundation
import SwiftUI

/// Neue Version auf GitHub (seit 1.4.0, wie update.py unter Windows; Nutzer 3.12.2026: „wenn es einen neuen Release
/// gibt, gibt es einen ausrufezeichen eingekreist in blau … wenn ich es anklicke, leitet es mich auf die release
/// seite“): fragt die öffentliche GitHub-API ohne Anmeldung und ohne Angaben über den Rechner (nur ein allgemeiner
/// User-Agent), höchstens alle 12 Stunden, nach einem Fehler nach einer Stunde und bis dahin still. Es zählen nur
/// Releases mit einer Mac-DMG, damit ein reines Windows-Release keinen Hinweis auslöst. Aus in den Einstellungen.
@MainActor
final class UpdateCheck: ObservableObject {
    static let shared = UpdateCheck()
    static let api = URL(string: "https://api.github.com/repos/Mantux775/NVAI-open/releases?per_page=10")!
    static let releases = URL(string: "https://github.com/Mantux775/NVAI-open/releases")!
    /// Schalter in den Einstellungen
    static let key = "updateCheck"

    @Published private(set) var latest: String?
    @Published private(set) var page: URL?
    private let defaults = UserDefaults.standard

    private init() {
        latest = defaults.string(forKey: "updateCheck.latest")
        page = defaults.string(forKey: "updateCheck.url").flatMap(URL.init(string:))
    }

    var enabled: Bool { defaults.object(forKey: Self.key) as? Bool ?? true }

    /// Gibt es ein neueres Release mit Mac-DMG als diese App?
    var available: Bool {
        guard enabled, let latest else { return false }
        return Self.newer(latest, than: SystemInfo.appVersion)
    }

    /// „v1.4.0“, „1.4“ oder „NVAI-open 1.4.1“ → [1, 4, 0]
    static func version(_ text: String) -> [Int]? {
        guard let r = text.range(of: #"\d+\.\d+(\.\d+)?"#, options: .regularExpression) else { return nil }
        var parts = text[r].split(separator: ".").compactMap { Int($0) }
        while parts.count < 3 { parts.append(0) }
        return parts
    }

    static func newer(_ a: String, than b: String) -> Bool {
        guard let x = version(a), let y = version(b) else { return false }
        return y.lexicographicallyPrecedes(x)
    }

    /// Beim Start und danach alle sechs Stunden; GitHub selbst nur, wenn die letzte Antwort älter als 12 h ist.
    func run() async {
        while !Task.isCancelled {
            await check()
            try? await Task.sleep(nanoseconds: 6 * 3600 * 1_000_000_000)
        }
    }

    func check(force: Bool = false) async {
        guard enabled else { return }
        let ttl = defaults.bool(forKey: "updateCheck.failed") ? 3600.0 : 12 * 3600.0
        if !force, Date().timeIntervalSince1970 - defaults.double(forKey: "updateCheck.at") < ttl { return }
        defaults.set(Date().timeIntervalSince1970, forKey: "updateCheck.at")
        var request = URLRequest(url: Self.api, timeoutInterval: 8)
        request.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
        request.setValue("NVAI-open-update-check", forHTTPHeaderField: "User-Agent")
        do {
            let (data, _) = try await URLSession.shared.data(for: request)
            guard let list = try JSONSerialization.jsonObject(with: data) as? [[String: Any]] else {
                throw URLError(.cannotParseResponse)
            }
            var best: (version: [Int], url: String)?
            for r in list where (r["draft"] as? Bool) != true && (r["prerelease"] as? Bool) != true {
                guard let v = Self.version(r["tag_name"] as? String ?? "") else { continue }
                let assets = r["assets"] as? [[String: Any]] ?? []
                guard assets.contains(where: { ($0["name"] as? String ?? "").lowercased().hasSuffix(".dmg") }) else { continue }
                if best.map({ $0.version.lexicographicallyPrecedes(v) }) ?? true {
                    best = (v, r["html_url"] as? String ?? Self.releases.absoluteString)
                }
            }
            if let best {
                latest = best.version.map(String.init).joined(separator: ".")
                page = URL(string: best.url) ?? Self.releases
                defaults.set(latest, forKey: "updateCheck.latest")
                defaults.set(page?.absoluteString, forKey: "updateCheck.url")
            }
            defaults.set(false, forKey: "updateCheck.failed")
        } catch {
            defaults.set(true, forKey: "updateCheck.failed")  // ohne Netz, hinter einem Proxy, Ratenlimit: still bleiben
        }
    }
}

/// Blaues, eingekreistes „!“ neben dem Namen der App (unter Windows neben dem Logo), 12 px; Klick öffnet die
/// Release-Seite mit der DMG.
struct UpdateBadge: View {
    @ObservedObject private var update = UpdateCheck.shared
    private static let blue = Color(red: 0.184, green: 0.506, blue: 0.969)  // #2f81f7 wie unter Windows

    var body: some View {
        if update.available, let latest = update.latest {
            Button { NSWorkspace.shared.open(update.page ?? UpdateCheck.releases) } label: {
                Text(verbatim: "!").font(.system(size: 9, weight: .heavy)).foregroundStyle(.white)
                    .frame(width: 12, height: 12)
                    .background(Circle().fill(Self.blue))
                    .padding(2)
                    .background(Circle().fill(Self.blue.opacity(0.28)))
            }
            .buttonStyle(.plain)
            .help(t("Update verfügbar: NVAI-open \(latest)", "Update available: NVAI-open \(latest)"))
        }
    }
}
