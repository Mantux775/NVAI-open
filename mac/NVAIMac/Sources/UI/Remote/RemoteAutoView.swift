import SwiftUI

/// Vor dem ersten Anmelden: der ganze Weg in vier Schritten
struct RemoteWay: View {
    let onProviders: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(t("So geht es", "How it works")).fontWeight(.semibold)
            step(1, t("Server mieten, nach Stunden bezahlt: Linux (Ubuntu 22.04 oder 24.04) mit NVIDIA-Karte, 24 oder 32 GB Grafikspeicher, 32 GB Arbeitsspeicher und mindestens 150 GB Platte. Für kurze Videos reichen 16 GB Grafikspeicher. Wichtig ist voller SSH-Zugang.",
                      "Rent a server, paid by the hour: Linux (Ubuntu 22.04 or 24.04) with an NVIDIA card, 24 or 32 GB of graphics memory, 32 GB of RAM and at least 150 GB of disk. For short videos 16 GB of graphics memory are enough. Full SSH access is a must."))
            Button(t("Anbieter ansehen", "See providers"), action: onProviders).buttonStyle(.link).padding(.leading, 24)
            step(2, t("SSH-Befehl und Passwort des Anbieters unten eintragen. NVAI-open prüft den Server und legt dort seinen eigenen Schlüssel ab.",
                      "Enter the provider’s SSH command and password below. NVAI-open checks the server and stores its own key there."))
            step(3, t("Vorhaben wählen. Programme, Modelle, Umschalten und ein Probebild macht NVAI-open von selbst.",
                      "Choose what you want to make. NVAI-open does the rest by itself: programs, models, switching over and a test image."))
            step(4, t("Rechnen wie sonst auch. Bist du fertig, den Server beim Anbieter anhalten oder kündigen, sonst kostet er weiter.",
                      "Compute as usual. When you are done, stop or cancel the server at the provider, otherwise it keeps costing money."))
        }
    }

    private func step(_ n: Int, _ text: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            Text("\(n).").foregroundStyle(.secondary).frame(width: 16, alignment: .trailing)
            Text(text).fixedSize(horizontal: false, vertical: true)
        }
    }
}

/// Von „angemeldet“ bis „rechnet“: Vorhaben, ein Knopf, Fortschritt mit Tipps, Probebild
struct RemoteAutoView: View {
    let row: RemoteCenter.Row
    var onClose: (() -> Void)?
    @StateObject private var act = RemoteAct()
    @State private var again = false

    private var server: RemoteServer { row.server }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if again || (row.run == nil && server.auto == nil) {
                RemoteChoose(row: row, chosen: server.auto?.models ?? [], act: act, onStart: start, onBack: again ? { again = false } : onClose)
            } else if let r = row.run, r.active || r.error != nil {
                running(r)
            } else if row.run != nil || server.auto?.done != nil {
                finished
            } else {
                stopped
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 8).fill(Color.secondary.opacity(0.07)))
    }

    private func start(_ models: [String]) {
        act.run("start") {
            try await RemoteAuto.shared.begin(server.id, models: models)
            again = false
        }
    }

    // MARK: läuft

    private static func title(_ step: String) -> String {
        switch step {
        case "program": return t("Programme auf dem Server", "Programs on the server")
        case "models": return t("Modelle laden", "Download the models")
        case "switch": return t("Auf den Server umschalten", "Switch over to the server")
        default: return t("Probebild rechnen", "Compute a test image")
        }
    }

    private func running(_ r: RemoteAuto.Run) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(r.active ? t("Der Server wird eingerichtet", "The server is being set up") : t("Das Einrichten ist stehen geblieben", "The setup has stopped")).fontWeight(.semibold)
            ForEach(r.steps) { x in
                HStack(alignment: .top, spacing: 8) {
                    Image(systemName: x.status == "done" ? "checkmark.circle.fill" : x.status == "error" ? "exclamationmark.circle.fill" : x.status == "running" ? "circle.dotted" : "circle")
                        .foregroundStyle(x.status == "done" ? Color.green : x.status == "error" ? Color.red : Color.secondary)
                    VStack(alignment: .leading, spacing: 3) {
                        HStack(spacing: 6) {
                            Text(Self.title(x.id)).foregroundStyle(x.status == "waiting" ? Color.secondary : Color.primary)
                            if x.status == "done", let s = x.seconds, s > 2 { Text(RemoteText.took(Double(s))).font(.caption).foregroundStyle(.secondary) }
                        }
                        if x.status == "running" {
                            ProgressView(value: x.progress).frame(maxWidth: 420)
                            if !x.text.isEmpty { Text(x.text).font(.caption).foregroundStyle(.secondary).monospacedDigit() }
                        }
                    }
                }
            }
            RemoteErrorText(text: r.error ?? act.error)
            if let now = r.now { RemoteTip(step: now) }
            if r.active {
                Button(t("Anhalten", "Stop")) { act.run("stop") { await RemoteAuto.shared.cancel(server.id) } }.disabled(act.busy != nil)
            } else {
                resume(r.models)
            }
        }
    }

    /// Nach einem Neustart von NVAI-open: es ging mittendrin aus
    private var stopped: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(t("Das Einrichten wurde unterbrochen", "The setup was interrupted")).fontWeight(.semibold)
            RemoteErrorText(text: act.error)
            resume(server.auto?.models ?? [])
        }
    }

    private func resume(_ models: [String]) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(t("Was fertig ist, bleibt. Es geht dort weiter, wo es stehen blieb.", "What is finished stays. It goes on where it stopped.")).font(.caption).foregroundStyle(.secondary)
            HStack {
                Button(act.busy == "start" ? t("Startet …", "Starting …") : t("Weiter", "Continue")) { start(models) }.buttonStyle(.borderedProminent)
                Button(t("Andere Modelle wählen", "Choose other models")) { again = true }
            }
            .disabled(act.busy != nil)
        }
    }

    // MARK: fertig

    private var finished: some View {
        let asset = (row.run?.asset ?? server.auto?.asset).flatMap { AssetSnapshot.shared.get($0) }
        let seconds = row.run?.seconds ?? server.auto?.seconds
        return VStack(alignment: .leading, spacing: 8) {
            Text(t("Fertig: „\(server.name)“ rechnet für dich.", "Done: “\(server.name)” computes for you.")).fontWeight(.semibold)
            HStack(alignment: .top, spacing: 14) {
                if let asset {
                    AsyncImage(url: AssetStore.shared.fileURL(asset.filename)) { $0.resizable().scaledToFit() } placeholder: { Color.secondary.opacity(0.1) }
                        .frame(width: 180, height: 180).clipShape(RoundedRectangle(cornerRadius: 8))
                        .accessibilityLabel(t("Das Probebild vom Server", "The test image from the server"))
                }
                VStack(alignment: .leading, spacing: 5) {
                    if let seconds { bullet(t("Probebild in \(RemoteText.took(seconds)), samt Laden des Modells.", "Test image in \(RemoteText.took(seconds)), including loading the model.")) }
                    bullet(t("Ab jetzt im Studio oder unter „Generieren“ wie gewohnt arbeiten, nur rechnet der Server.", "Now work in the Studio or under “Generate” as usual; only the server does the computing."))
                    bullet(t("Zurück auf diesen Mac: unten rechts in der Statusleiste „Dieser Mac“.", "Back to this Mac: “This Mac” at the bottom right in the status bar."))
                    bullet(RemoteProvider.supported(server.provider)
                        ? t("Er kostet, solange er läuft. Bist du fertig, halte ihn unten mit einem Klick an.", "It costs money as long as it runs. When you are done, stop it below with one click.")
                        : t("Er kostet, solange er läuft. Bist du fertig, halte ihn beim Anbieter an.", "It costs money as long as it runs. When you are done, stop it at the provider."))
                }
            }
            Button(t("Verstanden", "Got it")) { act.run("ok") { await RemoteAuto.shared.cancel(server.id) } }.disabled(act.busy != nil)
        }
    }

    private func bullet(_ text: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 6) { Text("•"); Text(text).fixedSize(horizontal: false, vertical: true) }
    }
}

/// Was beim jeweiligen Schritt gerade nützt; wechselt alle 14 Sekunden
struct RemoteTip: View {
    let step: String

    private var tips: [String] {
        switch step {
        case "program": return [
            t("Du kannst dieses Fenster schließen. Der Server lädt weiter, und NVAI-open macht im Hintergrund die nächsten Schritte.", "You can close this window. The server keeps downloading, and NVAI-open does the next steps in the background."),
            t("Alles liegt auf dem Server in einem eigenen Ordner. Was dein Anbieter schon installiert hat, bleibt unberührt.", "Everything goes into a folder of its own on the server. Whatever your provider has preinstalled stays untouched."),
            t("Deine Projekte bleiben auf diesem Mac. Zum Server geht je Auftrag nur, was er dafür braucht, danach wird es dort gelöscht.", "Your projects stay on this Mac. Per job only what it needs goes to the server, and it is deleted there afterwards.")]
        case "models": return [
            t("Der Server lädt die Modelle selbst, deine Internetleitung bleibt frei.", "The server downloads the models itself; your own internet connection stays free."),
            t("Die Modelle bleiben auf der Platte des Servers, auch wenn du ihn anhältst. Erst beim Kündigen sind sie weg.", "The models stay on the server’s disk, even when you stop it. They are only gone once you cancel the server."),
            t("Dein Hugging-Face-Token verlässt diesen Mac nicht. Der Server bekommt nur einen Link, der kurz gilt.", "Your Hugging Face token never leaves this Mac. The server only gets a link that is valid for a short time."),
            t("Weitere Modelle kannst du später unter „Modelle und Speicher“ dazuladen oder dort löschen.", "You can add more models later under “Models and storage”, or delete them there.")]
        case "switch": return [t("Unten rechts in der Statusleiste schaltest du jederzeit mit einem Klick zwischen diesem Mac und dem Server um.", "At the bottom right in the status bar you can switch between this Mac and the server at any time with one click.")]
        default: return [
            t("Das erste Bild dauert am längsten, weil das Modell noch in den Grafikspeicher muss. Danach geht es deutlich schneller.", "The first image takes longest because the model still has to go into the graphics memory. After that it is much faster."),
            t("Szenen und Projekte zeigen, auf welchem Server sie rechnen.", "Scenes and projects show which server they compute on.")]
        }
    }

    var body: some View {
        TimelineView(.periodic(from: .now, by: 14)) { ctx in
            let n = Int(ctx.date.timeIntervalSince1970 / 14) % max(1, tips.count)
            (Text(t("Tipp: ", "Tip: ")).bold() + Text(tips[n])).font(.callout).fixedSize(horizontal: false, vertical: true)
        }
    }
}

/// „Was möchtest du auf dem Server machen?“: je Vorhaben das Modell für seine Karte
struct RemoteChoose: View {
    let row: RemoteCenter.Row
    let chosen: [String]
    @ObservedObject var act: RemoteAct
    let onStart: ([String]) -> Void
    var onBack: (() -> Void)?

    @EnvironmentObject private var state: AppState
    @State private var on: Set<String> = []
    @State private var other: [String: String] = [:]
    @State private var filled = false

    private var offer: RemoteAuto.Offer? { try? RemoteAuto.offer(row.id) }

    private func model(_ x: RemoteAuto.Offer.Item) -> (id: String, model: RemoteKit.Model, missing: Double, installed: Bool, choice: RemoteKit.Choice)? {
        let id = other[x.id] ?? x.model.id
        guard let m = RemoteKit.shared?.model(id) else { return nil }
        let here = RemoteModels.shared.installed(m, on: row.id)
        let choice = id == x.model.id ? x.model : x.alternatives.first { $0.id == id } ?? x.model
        return (id, m, here ? 0 : id == x.model.id ? x.missingGB : m.sizeGB, here, choice)
    }

    var body: some View {
        if let offer {
            let picked = offer.items.filter { on.contains($0.id) }.compactMap(model)
            let unique = Dictionary(picked.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
            let need = offer.programGB + unique.values.reduce(0) { $0 + $1.missing }
            let blocked = unique.values.contains { !$0.installed && !$0.model.gated.isEmpty && Settings.hfToken == nil }
            let full = need > offer.freeGB - 1
            VStack(alignment: .leading, spacing: 10) {
                Text(t("Was möchtest du auf dem Server machen?", "What do you want to make on the server?")).fontWeight(.semibold)
                ForEach(offer.items) { x in item(x) }
                Text(full ? t("Zu viel für die Platte: nötig sind \(FlowFormat.gb(need)), frei sind \(FlowFormat.gb(offer.freeGB)).", "Too much for the disk: \(FlowFormat.gb(need)) needed, \(FlowFormat.gb(offer.freeGB)) free.")
                     : t("Der Server lädt zusammen \(FlowFormat.gb(need)), frei sind dort \(FlowFormat.gb(offer.freeGB)). Deine Internetleitung bleibt frei.",
                         "The server downloads \(FlowFormat.gb(need)) in total; \(FlowFormat.gb(offer.freeGB)) are free there. Your own internet connection stays free."))
                    .font(.callout).foregroundStyle(full ? Color.orange : Color.secondary).fixedSize(horizontal: false, vertical: true)
                RemoteErrorText(text: act.error)
                HStack {
                    Button(act.busy == "start" ? t("Startet …", "Starting …") : t("Alles automatisch einrichten", "Set everything up automatically")) { onStart(Array(unique.keys)) }
                        .buttonStyle(.borderedProminent).controlSize(.large)
                        .disabled(act.busy != nil || unique.isEmpty || blocked || full || !row.server.driverOK)
                    if let onBack { Button(t("Zurück", "Back"), action: onBack).controlSize(.large) }
                }
                Text(t("Danach laufen Programme, Modelle, Umschalten und ein Probebild von selbst nacheinander.", "After that, programs, models, switching over and a test image run one after another by themselves."))
                    .font(.caption).foregroundStyle(.secondary)
            }
            .onAppear {
                guard !filled else { return }
                filled = true
                on = chosen.isEmpty ? Set(offer.suggested) : Set(offer.items.filter { chosen.contains($0.model.id) }.map(\.id))
            }
        } else {
            Text(t("Zu dieser Karte gibt es keinen Vorschlag.", "There is no suggestion for this card.")).foregroundStyle(.secondary)
        }
    }

    private func line(_ x: RemoteAuto.Offer.Item) -> String {
        guard let m = model(x) else { return x.task.reason.text }
        var parts = [m.model.name, m.installed ? t("schon auf dem Server", "already on the server") : FlowFormat.gb(m.missing)]
        if let s = m.choice.seconds { parts.append("\(FlowFormat.eta(s)) \(m.choice.per)") }
        return parts.joined(separator: " · ")
    }

    private func item(_ x: RemoteAuto.Offer.Item) -> some View {
        let m = model(x), active = on.contains(x.id)
        return VStack(alignment: .leading, spacing: 3) {
            Toggle(isOn: Binding(get: { active }, set: { if $0 { on.insert(x.id) } else { on.remove(x.id) } })) {
                Text(x.task.title.text)
            }
            .disabled(m == nil || act.busy != nil)
            Text(line(x)).font(.caption).foregroundStyle(.secondary).padding(.leading, 20).fixedSize(horizontal: false, vertical: true)
            if active, let m, !m.installed, !m.model.gated.isEmpty {
                RemoteGatedNote(repos: m.model.gated, free: x.alternatives.compactMap { RemoteKit.shared?.model($0.id) }.first { $0.gated.isEmpty }) { other[x.id] = $0 }
                    .padding(.leading, 20)
            }
        }
    }
}

/// Gesperrte Modelle: Lizenz annehmen, Token eintragen, oder das freie Modell nehmen
struct RemoteGatedNote: View {
    @EnvironmentObject private var state: AppState
    let repos: [String]
    var free: RemoteKit.Model?
    var onFree: (String) -> Void = { _ in }

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            HStack(spacing: 6) {
                Text(t("Vorher einmal die Lizenz annehmen:", "Accept the license once first:"))
                ForEach(repos, id: \.self) { r in Link("\(r) ↗", destination: URL(string: "https://huggingface.co/\(r)")!) }
            }
            HStack(spacing: 6) {
                if Settings.hfToken == nil {
                    Text(t("Dein Token fehlt noch.", "Your token is still missing.")).foregroundStyle(.orange)
                    Button(t("Token eintragen", "Enter the token")) { state.selectedTab = "settings" }.buttonStyle(.link)
                }
                Link(t("Anleitung ↗", "Guide ↗"), destination: URL(string: RemoteText.guide + t("de/HUGGINGFACE.md", "HUGGINGFACE.md"))!)
                if let free { Button(t("Ohne Konto: \(free.name) nehmen", "Without an account: use \(free.name)")) { onFree(free.id) }.buttonStyle(.link) }
            }
        }
        .font(.caption)
    }
}
