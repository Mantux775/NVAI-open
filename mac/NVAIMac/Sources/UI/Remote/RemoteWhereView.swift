import SwiftUI

/// Gemeinsames der Remote-GPU-Ansichten (seit 1.12.0, unter Windows components/RemoteGpu.tsx)
enum RemoteText {
    /// „läuft seit 1 h 20 min, rund 0,85 €“
    static func running(_ s: RemoteServer, now: Date = Date()) -> String {
        guard let up = s.uptimeS, s.seen > 0 else { return "" }
        let secs = up + max(0, now.timeIntervalSince1970 - s.seen), min = Int(secs / 60)
        let time = min < 60 ? "\(min) min" : min < 48 * 60 ? "\(min / 60) h \(min % 60) min" : t("\(min / 1440) Tagen", "\(min / 1440) days")
        guard let price = s.priceH, price > 0 else { return t("läuft seit \(time)", "running for \(time)") }
        let cost = s.amount(secs / 3600 * price)
        return t("läuft seit \(time), rund \(cost)", "running for \(time), about \(cost)")
    }

    static func clock(_ at: Double) -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: Lang.ui == .de ? "de_DE" : "en_GB")
        f.dateStyle = Calendar.current.isDateInToday(Date(timeIntervalSince1970: at)) ? .none : .short
        f.timeStyle = .short
        return f.string(from: Date(timeIntervalSince1970: at))
    }

    /// „8 s“, „1:52 min“
    static func took(_ s: Double) -> String { s < 60 ? "\(max(1, Int(s.rounded()))) s" : "\(FlowFormat.clock(s)) min" }

    static func card(_ name: String) -> String {
        ["NVIDIA ", "GeForce "].reduce(name) { $0.hasPrefix($1) ? String($0.dropFirst($1.count)) : $0 }
    }

    static func at(_ s: RemoteServer) -> String { t("auf „\(s.name)“", "on \"\(s.name)\"") }
    static func vram(_ s: RemoteServer) -> String { "\(Int((s.card?.vramGB ?? 0).rounded())) GB" }

    static func message(_ error: Error) -> String {
        (error as? RemoteError)?.text ?? (error as? APIError)?.detail ?? (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
    }

    static let guide = "https://github.com/Mantux775/NVAI-open/blob/main/docs/"
    static var guideURL: URL { URL(string: guide + t("de/REMOTE_GPU.md", "REMOTE_GPU.md"))! }
}

/// Eine Handlung mit Sperre und Fehlertext daneben: Während sie läuft, steht am Knopf, was passiert
@MainActor
final class RemoteAct: ObservableObject {
    @Published var busy: String?
    @Published var error: String?
    /// Der Anbieter lässt den Server nur ruhen oder sperrt den Start für eine Weile: Es ist nichts kaputt
    @Published var calm = false

    func run(_ what: String, _ work: @escaping () async throws -> Void) {
        guard busy == nil else { return }
        busy = what
        (error, calm) = (nil, false)
        Task { @MainActor in
            do { try await work() } catch is CancellationError {} catch {
                self.calm = [.resting, .limit].contains((error as? RemoteError)?.code)
                self.error = RemoteText.message(error)
            }
            busy = nil
            RemoteCenter.shared.refresh()
        }
    }
}

struct RemoteErrorText: View {
    let text: String?
    var calm = false
    var body: some View {
        if let text, !text.isEmpty {
            Text(text).font(.callout).foregroundStyle(calm ? Color.orange : .red).textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
        }
    }
}

struct RemoteWarning: View {
    let text: String
    var body: some View {
        Label(text, systemImage: "exclamationmark.triangle.fill").font(.callout).foregroundStyle(.orange)
            .fixedSize(horizontal: false, vertical: true)
    }
}

/// „Wo rechnen?“: dieser Mac oder ein eingerichteter Server. Der gewählte ist nur umrandet, nicht gefüllt.
struct RemoteWhereChoice: View {
    @ObservedObject var center = RemoteCenter.shared
    @StateObject private var act = RemoteAct()
    /// Klick auf einen Server, der noch nicht eingerichtet ist (im Reiter steht der Knopf schon an seiner Karte)
    var onSetup: (() -> Void)?

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(t("Wo rechnen?", "Where to compute?")).font(.callout).foregroundStyle(.secondary)
            row(nil, t("Dieser Mac", "This Mac"), "\(SystemInfo.chip) · \(SystemInfo.memoryGB) GB", ready: true, todo: "")
            ForEach(center.rows) { r in
                row(r.id, r.server.name, facts(r), ready: r.server.ready, todo: todo(r))
            }
            RemoteErrorText(text: act.error)
            if center.activeID != nil {
                Text(t("Bilder und Videos rechnen dort, Musik auch, sobald dort ein Tonmodell liegt. Stimmen und der Schnitt bleiben auf diesem Mac. Modelle dieses Macs lassen sich weiter wählen, sie rechnen hier.",
                       "Images and videos compute there, music too once an audio model is there. Voices and editing stay on this Mac. You can still pick models of this Mac; they compute here."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private func facts(_ r: RemoteCenter.Row) -> String {
        let state: String
        if r.connected {
            let time = RemoteText.running(r.server)
            state = time.isEmpty ? t("verbunden", "connected") : time
        } else if r.starting {
            state = t("startet …", "starting …")
        } else if let a = r.server.asleep, let until = RemoteProvider.blockedUntil(r.server) {
            let clock = RemoteText.clock(until)
            state = a.word + t(", startet voraussichtlich ab \(clock) wieder", ", probably starts again from \(clock)")
        } else if let a = r.server.asleep {
            state = a.word + (r.server.autoStart && RemoteProvider.usable(r.server) ? t(", startet beim nächsten Auftrag", ", starts with the next job") : "")
        } else {
            state = t("nicht verbunden", "not connected")
        }
        return "\(RemoteText.vram(r.server)) · \(state)"
    }

    private func todo(_ r: RemoteCenter.Row) -> String {
        if r.run?.active == true { return t("wird eingerichtet", "being set up") }
        if let i = r.install, i.error == nil { return t("wird eingerichtet, \(Int(i.progress * 100)) %", "being set up, \(Int(i.progress * 100))%") }
        return r.server.setupSignature != nil ? t("erst aktualisieren", "update first") : t("erst einrichten", "set up first")
    }

    private func row(_ id: String?, _ name: String, _ facts: String, ready: Bool, todo: String) -> some View {
        let on = center.activeID == id, key = id ?? "here"
        return Button {
            if ready { act.run(key) { try await RemoteCenter.compute(on: id) } } else { onSetup?() }
        } label: {
            HStack(spacing: 10) {
                Image(systemName: on ? "checkmark.circle.fill" : "circle").foregroundStyle(on ? Color.green : Color.secondary)
                VStack(alignment: .leading, spacing: 1) {
                    Text(name).fontWeight(.semibold)
                    Text(facts).font(.caption).foregroundStyle(.secondary)
                }
                Spacer(minLength: 12)
                if act.busy == key {
                    ProgressView().controlSize(.small)
                    Text(t("schaltet um …", "switching …")).font(.caption).foregroundStyle(.secondary)
                } else {
                    Text(on ? t("rechnet hier", "computes here") : ready ? t("hier rechnen", "compute here") : todo)
                        .font(.caption).foregroundStyle(on ? Color.green : Color.secondary)
                }
            }
            .padding(.horizontal, 10).padding(.vertical, 7)
            .frame(maxWidth: .infinity, alignment: .leading)
            .contentShape(Rectangle())
            .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(on ? Color.green : Color.secondary.opacity(0.35), lineWidth: on ? 1.5 : 1))
        }
        .buttonStyle(.plain)
        .disabled(act.busy != nil || (!ready && onSetup == nil))
        .allowsHitTesting(!on)
    }
}

/// Marke an Szene, Projekt und Modellwahl: rechnet auf einer Remote-GPU, und auf welcher
struct RemoteTag: View {
    let name: String?
    /// Auf schmalen Karten nur das Zeichen, der Name steht im Hinweis
    var short = false
    var body: some View {
        if let name, !name.isEmpty {
            Group {
                if short { Image(systemName: "server.rack").font(.system(size: 9, weight: .semibold)) }
                else { Text("Remote: \(name)").font(.caption2.weight(.medium)).lineLimit(1) }
            }
            .padding(.horizontal, short ? 5 : 6).padding(.vertical, short ? 3 : 2)
            .foregroundStyle(.teal)
            .overlay(Capsule().strokeBorder(Color.teal.opacity(0.7)))
            .help(t("Rechnet auf deiner Remote-GPU „\(name)“. Umschalten: unten rechts in der Statusleiste.",
                    "Computes on your remote GPU \"\(name)\". Switch it at the bottom right in the status bar."))
            .accessibilityLabel("Remote: \(name)")
        }
    }
}

/// In der Statusleiste: womit gerechnet wird; ein Klick öffnet den schnellen Wechsel
struct RemoteChip: View {
    @EnvironmentObject var state: AppState
    @ObservedObject var center = RemoteCenter.shared
    @State private var open = false

    var body: some View {
        Button { open.toggle() } label: {
            HStack(spacing: 6) {
                if let r = center.active {
                    Circle().fill(r.connected ? Color.teal : Color.secondary).frame(width: 7, height: 7)
                    Text("Remote: \(r.server.name)").lineLimit(1)
                    if let u = r.usage, r.working {
                        Text("\(u.util) % · \(FlowFormat.num(Double(u.usedMB) / 1024, 1))/\(Int((Double(u.totalMB) / 1024).rounded())) GB").foregroundStyle(.secondary).monospacedDigit()
                    } else if let a = r.server.asleep {
                        Text(a.word).foregroundStyle(.secondary)
                    }
                } else {
                    Text("\(SystemInfo.chip), \(SystemInfo.memoryGB) GB").foregroundStyle(.secondary)
                }
                Image(systemName: "chevron.up").font(.system(size: 8, weight: .bold)).foregroundStyle(.secondary)
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .help(t("Wo rechnen? Dieser Mac oder ein gemieteter Server mit NVIDIA-Karte.", "Where to compute? This Mac or a rented server with an NVIDIA card."))
        .popover(isPresented: $open, arrowEdge: .top) {
            RemoteQuick(close: { open = false }).environmentObject(state).presentationBackground(Color(nsColor: .windowBackgroundColor))
        }
        .onReceive(NotificationCenter.default.publisher(for: .remoteQuick)) { _ in open = true }
    }
}

extension Notification.Name {
    /// Prüfstand: den schnellen Wechsel öffnen (`--remote-menu`)
    static let remoteQuick = Notification.Name("nvai.remote.quick")
}

/// Der schnelle Wechsel und der Weg zum Aufklappreiter
struct RemoteQuick: View {
    @EnvironmentObject var state: AppState
    @ObservedObject var center = RemoteCenter.shared
    let close: () -> Void

    private func manage() {
        close()
        state.selectedTab = "models"
        center.openSection += 1
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if !center.rows.isEmpty { RemoteWhereChoice(onSetup: manage) }
            ForEach(center.rows.filter { !$0.server.openServices.isEmpty }) { r in
                RemoteWarning(text: t("\(r.server.name): \(r.server.openServices[0].name) antwortet dort jedem ohne Passwort.",
                                      "\(r.server.name): \(r.server.openServices[0].name) there answers anyone without a password."))
            }
            if center.rows.isEmpty {
                Text(t("Auf einem gemieteten Server rechnen, wenn dieser Mac nicht reicht: Videos mit Ton in 1080p, sprechende Figuren, große Bildmodelle.",
                       "Compute on a rented server when this Mac is not enough: videos with sound in 1080p, talking characters, large image models."))
                    .font(.callout).fixedSize(horizontal: false, vertical: true)
            }
            Button(center.rows.isEmpty ? t("Remote-GPU anmelden …", "Register a remote GPU …") : t("Remote-GPU verwalten …", "Manage remote GPU …"), action: manage)
        }
        .padding(14)
        .frame(width: 400)
    }
}

/// Hinweis über der ganzen App: Der Server läuft und kostet, aber dort rechnet nichts mehr
struct RemoteIdleBar: View {
    @ObservedObject var center = RemoteCenter.shared
    @StateObject private var act = RemoteAct()

    var body: some View {
        if let r = center.rows.first(where: { $0.idle != nil }), let i = r.idle {
            let s = r.server, cost = i.cost.map { s.amount($0) }
            HStack(spacing: 10) {
                Image(systemName: "eurosign.circle").foregroundStyle(.orange)
                Text(t("Auf „\(s.name)“ rechnet seit \(i.minutes) Minuten nichts\(cost.map { ", das kostete bisher \($0)" } ?? "").",
                       "Nothing has computed on “\(s.name)” for \(i.minutes) minutes\(cost.map { "; that cost \($0) so far" } ?? "").")
                     + (RemoteProvider.usable(s) ? t(" Er läuft weiter, bis du ihn anhältst.", " It keeps running until you stop it.")
                        : t(" Er läuft weiter, bis du ihn beim Anbieter anhältst.", " It keeps running until you stop it at the provider."))
                     + (RemoteRules.short(s.provider).map { " " + $0 } ?? ""))
                    .fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 8)
                if RemoteProvider.usable(s) {
                    Button(act.busy == "off" ? t("Hält an …", "Stopping …") : t("Jetzt anhalten", "Stop now")) {
                        act.run("off") { try await RemoteRoutes.power(s.id, on: false) }
                    }
                } else if let url = s.manageURL.flatMap(URL.init), let who = s.providerName {
                    Link(t("Bei \(who) anhalten", "Stop it at \(who)"), destination: url)
                }
                Button(t("Noch nicht", "Not yet")) { RemoteStore.shared.update(s.id) { $0.used = Date().timeIntervalSince1970 } }
                Button(t("Nicht mehr erinnern", "Do not remind me")) { RemoteStore.shared.update(s.id) { $0.remind = false } }.buttonStyle(.borderless)
            }
            .disabled(act.busy != nil)
            .font(.callout)
            .padding(.horizontal, 14).padding(.vertical, 8)
            .background(Color.orange.opacity(0.12))
            if let e = act.error { RemoteErrorText(text: e).padding(.horizontal, 14) }
        }
    }
}
