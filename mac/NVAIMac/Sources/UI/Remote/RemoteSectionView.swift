import SwiftUI

/// Aufklappreiter „Remote-GPU“ unter „Modelle“ (seit 1.12.0, unter Windows components/RemoteSection.tsx): anmelden, einrichten,
/// umschalten, Modelle und Speicher des Servers, Sicherheit, Kosten, Anbieter.
struct RemoteSectionView: View {
    @ObservedObject private var center = RemoteCenter.shared
    @AppStorage("remote.open") private var open = false
    @State private var which: String?
    @State private var adding = false
    @State private var checking: Set<String> = []
    @State private var refused: [String: String] = [:]

    private var rows: [RemoteCenter.Row] { center.rows }
    private var row: RemoteCenter.Row? { rows.first { $0.id == which } ?? center.active ?? rows.first }
    private var risky: Bool { rows.contains { !$0.server.openServices.isEmpty } }

    private var panes: [(id: String, title: String)] {
        var out = [("server", t("Server", "Server"))]
        if !rows.isEmpty { out.append(("models", t("Modelle und Speicher", "Models and storage"))) }
        out.append(("security", (risky ? "⚠ " : "") + t("Sicherheit", "Security")))
        out.append(("providers", t("Anbieter", "Providers")))
        return out
    }
    private var pane: String { panes.contains { $0.id == center.pane } ? center.pane : "server" }

    var body: some View {
        GroupBox {
            VStack(alignment: .leading, spacing: 12) {
                head
                if open {
                    Divider()
                    tabs
                    if ["models", "security"].contains(pane), rows.count > 1 { servers }
                    content
                }
            }
            .padding(6)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .onChange(of: open) { _, now in if now { look() } }
        .onChange(of: center.openSection) { _, _ in open = true; look() }
        .onAppear { if open { look() } }
    }

    private var head: some View {
        Button { open.toggle() } label: {
            HStack(spacing: 10) {
                Image(systemName: "server.rack").font(.title2).foregroundStyle(center.activeID == nil ? Color.secondary : Color.teal)
                VStack(alignment: .leading, spacing: 2) {
                    Text(t("Remote-GPU", "Remote GPU")).font(.headline)
                    Text(summary).font(.caption).foregroundStyle(.secondary).multilineTextAlignment(.leading)
                }
                Spacer(minLength: 8)
                if risky { Label(t("Server offen", "Server is open"), systemImage: "exclamationmark.triangle.fill").font(.caption).foregroundStyle(.orange) }
                Image(systemName: open ? "chevron.up" : "chevron.down").foregroundStyle(.secondary)
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityHint(open ? t("Zuklappen", "Collapse") : t("Aufklappen", "Expand"))
    }

    private var summary: String {
        guard let r = center.active ?? rows.first else {
            return t("Auf einem gemieteten Server mit NVIDIA-Karte rechnen, wenn dieser Mac nicht reicht", "Compute on a rented server with an NVIDIA card when this Mac is not enough")
        }
        var parts = [r.server.name, RemoteText.vram(r.server), center.activeID != r.id ? t("gerade nicht gewählt", "not selected right now") : r.connected ? t("rechnet", "computes") : t("gewählt", "selected"),
                     r.connected ? t("verbunden", "connected") : r.server.asleep?.word ?? t("nicht verbunden", "not connected")]
        if let free = r.server.diskFreeGB { parts.append(t("\(Int(free)) GB frei", "\(Int(free)) GB free")) }
        if rows.count > 1 { parts.append(t("und \(rows.count - 1) weitere", "and \(rows.count - 1) more")) }
        return parts.joined(separator: " · ")
    }

    private var tabs: some View {
        HStack {
            // Eigene Knöpfe statt der Segmente: Ein roter Punkt in der Ecke zeigt, wo Modelle und Platz des Servers stehen
            HStack(spacing: 2) {
                ForEach(panes, id: \.id) { p in
                    Button { center.pane = p.id } label: {
                        Text(p.title).padding(.horizontal, 12).padding(.vertical, 4)
                            .background(RoundedRectangle(cornerRadius: 6).fill(pane == p.id ? Color.accentColor : Color.clear))
                            .foregroundStyle(pane == p.id ? Color.white : Color.primary)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityAddTraits(pane == p.id ? .isSelected : [])
                    .overlay(alignment: .topTrailing) {
                        if p.id == "models", pane != p.id {
                            Circle().fill(Color.red).frame(width: 8, height: 8).offset(x: 1, y: -2).allowsHitTesting(false).accessibilityHidden(true)
                        }
                    }
                }
            }
            .padding(2)
            .background(RoundedRectangle(cornerRadius: 8).fill(Color.primary.opacity(0.07)))
            .fixedSize()
            Spacer(minLength: 8)
            Link(t("Anleitung ↗", "Guide ↗"), destination: RemoteText.guideURL).font(.callout)
        }
    }

    private var servers: some View {
        Picker(t("Server", "Server"), selection: Binding(get: { row?.id ?? "" }, set: { which = $0 })) {
            ForEach(rows) { Text($0.server.name).tag($0.id) }
        }
        .fixedSize()
    }

    @ViewBuilder private var content: some View {
        switch pane {
        case "models": modelsPane
        case "security": RemoteSecurityView(row: row, checking: row.map { checking.contains($0.id) } ?? false) { if let id = row?.id { check(id) } }
        case "providers": RemoteHostersView()
        default: serverPane
        }
    }

    @ViewBuilder private var modelsPane: some View {
        if let r = row {
            if r.server.usable {
                RemoteModelsPane(row: r).id(r.id)
            } else {
                HStack(spacing: 6) {
                    Text(t("Dieser Server ist noch nicht eingerichtet.", "This server is not set up yet."))
                    Button(t("Zum Einrichten", "Set it up")) { center.pane = "server" }.buttonStyle(.link)
                }
            }
        }
    }

    @ViewBuilder private var serverPane: some View {
        Text(t("Reicht dieser Mac nicht, rechnet ein gemieteter Server mit NVIDIA-Karte. Deine Projekte und Ergebnisse liegen weiter nur auf diesem Mac.",
               "When this Mac is not enough, a rented server with an NVIDIA card does the computing. Your projects and results still live on this Mac only."))
            .foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        if rows.isEmpty { RemoteWay { center.pane = "providers" } } else { RemoteWhereChoice().frame(maxWidth: 620) }
        ForEach(rows) { r in
            RemoteServerCard(row: r, checking: checking.contains(r.id), refused: refused[r.id]) { check(r.id) }
        }
        RemotePrivacyNote()
        if rows.isEmpty || adding {
            RemoteRegisterForm(onDone: { adding = false }, onCancel: rows.isEmpty ? nil : { adding = false })
        } else {
            Button(t("Weitere Remote-GPU anmelden …", "Register another remote GPU …")) { adding = true }
        }
    }

    // MARK: Nachsehen

    /// Beim Aufklappen: Server, die länger nicht gefragt wurden, neu prüfen. Ein angehaltener oder eingefrorener wird davon nicht wach.
    private func look() {
        let now = Date().timeIntervalSince1970
        for r in rows where !r.connected || now - r.server.seen > 600 {
            if r.install != nil || r.run?.active == true { continue }
            check(r.id)
        }
    }

    private func check(_ id: String) {
        guard !checking.contains(id) else { return }
        checking.insert(id)
        refused[id] = nil
        Task { @MainActor in
            do { _ = try await RemoteProvider.shared.check(id) } catch { refused[id] = RemoteText.message(error) }
            checking.remove(id)
            center.refresh()
        }
    }
}

// MARK: - Ein Server

struct RemoteServerCard: View {
    let row: RemoteCenter.Row
    let checking: Bool
    let refused: String?
    let onCheck: () -> Void

    @StateObject private var act = RemoteAct()
    @State private var guide = false
    @State private var editing = false
    @State private var leaving = false
    @State private var clean = false
    @State private var host = ""
    @State private var port = ""
    @State private var price = ""

    private var server: RemoteServer { row.server }
    private var outdated: Bool { !server.ready && server.setupSignature != nil }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 8) {
                Circle().fill(row.connected ? Color.green : Color.secondary.opacity(0.5)).frame(width: 9, height: 9)
                Text(server.name).fontWeight(.semibold)
                Text(status).font(.callout).foregroundStyle(.secondary)
                Spacer(minLength: 0)
            }
            Text(facts).font(.callout).fixedSize(horizontal: false, vertical: true)
            ForEach(server.warnings, id: \.self) { RemoteWarning(text: $0) }
            ForEach(server.openServices) { o in
                RemoteWarning(text: t("\(o.name) auf Port \(o.port) antwortet ohne Passwort. Schütze es mit einem Passwort oder schalte es ab, und lass die Firewall deines Anbieters an. NVAI-open braucht es nicht.",
                                      "\(o.name) on port \(o.port) answers without a password. Protect it with a password or switch it off, and leave your provider’s firewall on. NVAI-open does not need it."))
            }
            setup
            if server.ready || RemoteProvider.supported(server.provider) { RemotePowerView(row: row) }
            RemoteErrorText(text: act.error ?? (checking || row.asleep ? nil : refused ?? row.error))
            actions
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .overlay(RoundedRectangle(cornerRadius: 10).strokeBorder(Color.secondary.opacity(0.3)))
    }

    private var status: String {
        if row.connected {
            let time = RemoteText.running(server)
            return [t("verbunden", "connected"), time].filter { !$0.isEmpty }.joined(separator: " · ")
        }
        return checking ? t("verbinde …", "connecting …") : row.starting ? t("startet …", "starting …") : server.asleep?.word ?? t("nicht verbunden", "not connected")
    }

    private var facts: String {
        var out: [String] = []
        if let c = server.card { out.append("\(RemoteText.card(c.name)), \(RemoteText.vram(server))") }
        if let os = server.os { out.append(os) }
        if let ram = server.ramGB { out.append("\(ram) GB RAM") }
        if let free = server.diskFreeGB { out.append(t("\(Int(free)) GB frei", "\(Int(free)) GB free")) }
        if let d = server.card?.driver { out.append(t("Treiber \(d)", "driver \(d)")) }
        if let u = row.usage, row.working { out.append(t("Karte zu \(u.util) % ausgelastet, \(u.power) W", "card at \(u.util)%, \(u.power) W")) }
        return out.joined(separator: " · ")
    }

    @ViewBuilder private var setup: some View {
        if let i = row.install, i.error == nil {
            VStack(alignment: .leading, spacing: 4) {
                Text("\(i.stage.isEmpty ? t("Wird eingerichtet", "Setting up") : i.stage) · \(Int(i.progress * 100)) %").font(.callout)
                ProgressView(value: i.progress).frame(maxWidth: 420)
            }
        } else if server.auto != nil || row.run != nil || guide || (!server.ready && !outdated) {
            RemoteAutoView(row: row, onClose: guide && server.auto == nil && row.run == nil ? { guide = false } : nil)
        } else if outdated {
            VStack(alignment: .leading, spacing: 6) {
                RemoteErrorText(text: row.install?.error)
                Text(t("Auf dem Server liegt noch der Stand einer früheren Version von NVAI-open. Dein nächster Auftrag dort bringt ihn von selbst auf den neuen, oder du machst es jetzt. Deine Modelle dort bleiben.",
                       "The server still has the state of an earlier version of NVAI-open. Your next job there brings it up to date by itself, or do it now. Your models there stay.")).font(.callout).fixedSize(horizontal: false, vertical: true)
                Button(t("Server aktualisieren", "Update the server")) { act.run("setup") { await RemoteSetup.shared.begin(server.id) } }
                    .buttonStyle(.borderedProminent).disabled(act.busy != nil || !server.driverOK)
            }
        } else {
            Button(t("Weitere Vorhaben einrichten: Modelle laden und testen …", "Set up more: download models and test …")) { guide = true }.buttonStyle(.link)
        }
    }

    @ViewBuilder private var actions: some View {
        if editing { edit } else if leaving { leave } else {
            HStack(spacing: 8) {
                Button(checking ? t("Prüft …", "Checking …") : row.connected ? t("Neu prüfen", "Check again") : t("Verbinden", "Connect")) { act.error = nil; onCheck() }
                    .disabled(checking)
                Button(t("Adresse oder Preis ändern …", "Change address or price …")) {
                    host = server.host; port = String(server.port); price = server.priceH.map { server.amount($0) } ?? ""
                    editing = true
                }
                if let url = server.manageURL.flatMap(URL.init), let who = server.providerName {
                    // Mit API-Schlüssel gibt es dafür „Jetzt anhalten“
                    Link(row.connected && !RemoteProvider.usable(server) ? t("Bei \(who) anhalten ↗", "Stop it at \(who) ↗") : t("Zu \(who) ↗", "Go to \(who) ↗"), destination: url)
                }
                Button(t("Abmelden …", "Unregister …")) { clean = false; leaving = true }
            }
            .disabled(act.busy != nil)
        }
    }

    private var edit: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .bottom, spacing: 10) {
                RemoteField(title: t("Adresse", "Address"), text: $host).frame(minWidth: 240)
                RemoteField(title: "Port", text: $port).frame(width: 90)
                RemoteField(title: t("Preis je Stunde", "Price per hour"), text: $price, hint: t("0,64 €", "$0.64")).frame(width: 130)
            }
            HStack {
                Button(act.busy == "save" ? t("Speichert …", "Saving …") : t("Speichern und verbinden", "Save and connect")) {
                    act.run("save") {
                        _ = try await Remote.update(server.id, ["host": .string(host), "port": .string(port), "price_h": .string(price)])
                        editing = false
                        _ = try await RemoteProvider.shared.check(server.id)
                    }
                }
                .buttonStyle(.borderedProminent)
                Button(t("Abbrechen", "Cancel")) { editing = false }
            }
            .disabled(act.busy != nil)
        }
    }

    private var leave: some View {
        VStack(alignment: .leading, spacing: 8) {
            Toggle(isOn: $clean) {
                Text(t("Vorher auf dem Server aufräumen: Modelle und alles von NVAI-open löschen, Schlüssel austragen",
                       "Clean up on the server first: delete the models and everything from NVAI-open, remove the key"))
                    .fixedSize(horizontal: false, vertical: true)
            }
            Text((clean ? t("Die Modelle dort musst du danach neu laden. Benutzt noch ein anderer Rechner mit NVAI-open den Server, bleiben sie für ihn liegen.",
                            "You have to download the models there again afterwards. If another computer still uses the server with NVAI-open, they stay there for it.")
                  : t("Modelle und Zugang bleiben auf dem Server. Meldest du ihn wieder an, geht es ohne Passwort gleich weiter.",
                      "The models and the access stay on the server. If you register it again, it continues right away, without a password."))
                 + t(" Beim Anbieter läuft er weiter und kostet, bis du ihn dort anhältst.", " At the provider it keeps running and costs money until you stop it there."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            HStack {
                Button(act.busy != "forget" ? t("Abmelden", "Unregister") : clean ? t("Räumt auf …", "Cleaning up …") : t("Moment …", "One moment …"), role: .destructive) {
                    act.run("forget") { _ = try await Remote.forget(server.id, clean: clean) }
                }
                Button(t("Abbrechen", "Cancel")) { leaving = false }
            }
        }
        .disabled(act.busy != nil)
    }
}

/// Beschriftetes Eingabefeld
struct RemoteField: View {
    let title: String
    @Binding var text: String
    var hint = ""
    var secret = false

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(title).font(.caption).foregroundStyle(.secondary)
            if secret { SecureField("", text: $text, prompt: Text(hint)).textFieldStyle(.roundedBorder) } else {
                TextField("", text: $text, prompt: Text(hint)).textFieldStyle(.roundedBorder).autocorrectionDisabled()
            }
        }
        .labelsHidden()
    }
}

// MARK: - Anmelden

/// Der SSH-Befehl des Anbieters füllt Adresse, Port und Benutzer. Das Passwort wird nur dieses eine Mal gebraucht.
struct RemoteRegisterForm: View {
    let onDone: () -> Void
    var onCancel: (() -> Void)?

    @StateObject private var act = RemoteAct()
    @State private var host = ""
    @State private var port = ""
    @State private var user = ""
    @State private var password = ""
    @State private var price = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 9) {
            Text(t("Server anmelden", "Register the server")).fontWeight(.semibold)
            Text(t("Der Server muss beim Anbieter laufen. Dort steht unter „SSH“ ein Befehl zum Kopieren, einfach ins erste Feld einfügen.",
                   "The server has to be running at the provider. Under “SSH” it shows a command to copy; just paste it into the first field."))
                .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            RemoteField(title: t("Adresse oder SSH-Befehl", "Address or SSH command"), text: $host, hint: "ssh name@connect01.example.com -p 22001")
                .frame(maxWidth: 520)
                .onChange(of: host) { _, now in spread(now) }
            HStack(alignment: .bottom, spacing: 10) {
                RemoteField(title: "Port", text: $port, hint: "22").frame(width: 80)
                RemoteField(title: t("Benutzer", "User"), text: $user).frame(width: 140)
                RemoteField(title: t("Passwort", "Password"), text: $password, secret: true).frame(width: 170)
                RemoteField(title: t("Preis je Stunde (freiwillig)", "Price per hour (optional)"), text: $price, hint: t("0,64 €", "$0.64")).frame(width: 170)
            }
            Text(t("Das Passwort wird nur dieses eine Mal gebraucht: NVAI-open trägt damit seinen eigenen Schlüssel ein und speichert es nicht.",
                   "The password is needed only this once: NVAI-open uses it to add its own key and does not store it."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            RemoteKeyHint()
            RemoteErrorText(text: act.error)
            HStack {
                Button(act.busy != nil ? t("Verbindet und prüft …", "Connecting and checking …") : t("Verbinden und prüfen", "Connect and check"), action: send)
                    .buttonStyle(.borderedProminent)
                    .disabled(act.busy != nil || host.trimmingCharacters(in: .whitespaces).isEmpty || user.trimmingCharacters(in: .whitespaces).isEmpty)
                if let onCancel { Button(t("Abbrechen", "Cancel"), action: onCancel).disabled(act.busy != nil) }
                if act.busy != nil { ProgressView().controlSize(.small) }
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color.secondary.opacity(0.07)))
    }

    /// „ssh name@adresse -p 22001“ eingefügt: gleich auf die Felder verteilen
    private func spread(_ text: String) {
        guard let x = RemoteInput.split(text) else { return }
        user = x.user
        if let p = x.port { port = p }
        if host != x.host { host = x.host }
    }

    private func send() {
        act.run("go") {
            _ = try await Remote.register(["host": .string(host), "port": .string(port), "user": .string(user), "password": .string(password), "price_h": .string(price)])
            password = ""
            onDone()
        }
    }
}

/// Anbieter, die einen SSH-Schlüssel statt eines Passworts wollen
struct RemoteKeyHint: View {
    @State private var open = false
    @State private var key = ""
    @State private var copied = false

    var body: some View {
        DisclosureGroup(isExpanded: $open) {
            VStack(alignment: .leading, spacing: 6) {
                Text(t("Diese Zeile beim Anbieter als SSH-Schlüssel eintragen, bei manchen vor dem Mieten. Das Passwort oben bleibt dann leer.",
                       "Add this line as an SSH key at the provider, with some of them before renting. Then leave the password above empty."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                HStack(alignment: .top) {
                    Text(key).font(.system(.caption, design: .monospaced)).textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
                    Button(copied ? t("Kopiert ✓", "Copied ✓") : t("Kopieren", "Copy")) {
                        NSPasteboard.general.clearContents()
                        NSPasteboard.general.setString(key, forType: .string)
                        copied = true
                        Task { try? await Task.sleep(for: .seconds(1.8)); copied = false }
                    }
                    .disabled(key.isEmpty)
                }
            }
            .padding(.top, 4)
        } label: {
            Text(t("Dein Anbieter verlangt einen SSH-Schlüssel statt eines Passworts?", "Does your provider want an SSH key instead of a password?")).font(.callout)
        }
        .task(id: open) { if open, key.isEmpty { key = (try? await RemoteKey.publicLine()) ?? "" } }
    }
}

// MARK: - Hinweise

struct RemoteBullets: View {
    let items: [String]
    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            ForEach(items, id: \.self) { x in
                HStack(alignment: .firstTextBaseline, spacing: 6) { Text("•"); Text(x).fixedSize(horizontal: false, vertical: true) }
            }
        }
        .font(.callout)
    }
}

/// Aufklappbar: Ist der Anbieter privat genug, und welche Regeln hat er?
struct RemotePrivacyNote: View {
    @State private var open = false

    var body: some View {
        DisclosureGroup(isExpanded: $open) {
            RemoteBullets(items: [
                t("Auf deinem Mac bleibt alles bei dir, auf einem gemieteten Server nicht mehr. Prompts, Bilder, Aufnahmen und eigene LoRAs eines Auftrags gehen dorthin, und wer den Rechner betreibt, kommt technisch daran.",
                  "On your Mac everything stays with you; on a rented server it no longer does. The prompts, pictures, recordings and own LoRAs of a job go there, and whoever runs the machine can technically get at them."),
                t("Informiere dich vorher: Wem gehört der Rechner? In welchem Land steht er? Was sagt die Datenschutzerklärung, und gibt es einen Vertrag zur Auftragsverarbeitung (AVV)?",
                  "Inform yourself first: who owns the machine? Which country is it in? What does the privacy policy say, and is there a data processing agreement (DPA)?"),
                t("Fotos und Stimmen anderer Menschen nur hochladen, wenn sie einverstanden sind.", "Upload photos and voices of other people only if they agree."),
                t("Auf dem Server laufen ComfyUI und das Rechenprogramm von NVAI-open. Beide hören nur auf dem Server selbst zu, das Programm antwortet nur mit einem Schlüssel, der bei jedem Start neu ist. Ist ein Auftrag fertig, holt der Mac das Ergebnis und löscht dort alles, was dazu gehört.",
                  "ComfyUI and NVAI-open’s job program run on the server. Both listen only on the server itself, and the program only answers with a key that is new at every start. When a job is done, the Mac fetches the result and deletes everything that belongs to it there."),
                t("Die Verbindung ist verschlüsselt (SSH). Dein Hugging-Face-Token verlässt diesen Mac nicht.", "The connection is encrypted (SSH). Your Hugging Face token never leaves this Mac."),
                t("Jeder Anbieter hat eigene Regeln. Lies sie, bevor du mietest: wie oft ein Server starten darf, was verboten ist und was ein angehaltener kostet.",
                  "Every provider has its own rules. Read them before you rent: how often a server may start, what is forbidden and what a stopped one costs."),
                t("Trooper.AI zum Beispiel sperrt einen Server zwölf Stunden lang, wenn er in drei Stunden dreimal eingefroren und wieder gestartet wird, und verbietet Port-Scans. NVAI-open friert deshalb nie ein und bietet es auch nicht an; anhalten kannst du ihn von hier.",
                  "Trooper.AI, for example, blocks a server for twelve hours when it is frozen and started again three times within three hours, and it forbids port scans. That is why NVAI-open never freezes a server and does not offer it either; you can stop it from here."),
                t("Der Server kostet, solange er läuft, auch wenn nichts rechnet. NVAI-open erinnert dich daran. Kündigen kannst du ihn nur beim Anbieter, anhalten dort auch.",
                  "The server costs money as long as it runs, even when nothing computes. NVAI-open reminds you of it. You can only cancel it at the provider, and stop it there too."),
            ])
            .padding(.top, 6)
        } label: {
            Text(t("Wichtiger Hinweis: Ist der Anbieter privat genug für dich, und welche Regeln hat er?", "Important: is the provider private enough for you, and what are its rules?")).fontWeight(.medium)
                .fixedSize(horizontal: false, vertical: true)
        }
    }
}

/// Ist ComfyUI oder Jupyter auf dem Server für Fremde offen, und wie er zu bleibt
struct RemoteSecurityView: View {
    let row: RemoteCenter.Row?
    let checking: Bool
    let onCheck: () -> Void

    var body: some View {
        if let r = row { result(r) }
        VStack(alignment: .leading, spacing: 6) {
            Text(t("So bleibt dein Server zu", "Keep your server closed")).fontWeight(.semibold)
            RemoteBullets(items: [
                t("Lass die Firewall deines Anbieters an. NVAI-open braucht nur den SSH-Zugang und keinen weiteren offenen Port. Eine Sperre auf deine eigene Adresse ist nicht nötig, bei vielen Anschlüssen ändert sie sich jede Nacht.",
                  "Leave your provider’s firewall on. NVAI-open only needs the SSH access and no other open port. There is no need to limit it to your own address; on many connections that changes every night."),
                t("Ein vorinstalliertes ComfyUI oder Jupyter nie ohne Passwort laufen lassen: Passwort setzen oder abschalten. Wer es erreicht, rechnet auf deine Kosten und kommt an deine Dateien. NVAI-open bringt sein eigenes ComfyUI mit, das nur auf dem Server selbst zuhört.",
                  "Never leave a preinstalled ComfyUI or Jupyter running without a password: set one or switch it off. Anyone who reaches it computes at your expense and can get at your files. NVAI-open brings its own ComfyUI, which only listens on the server itself."),
                t("Ein SSH-Schlüssel ist sicherer als ein Passwort. NVAI-open trägt seinen beim Anmelden ein. Bietet dein Anbieter an, die Anmeldung mit Passwort abzuschalten, geht das danach; behalte aber einen zweiten Weg hinein, etwa seine Web-Konsole.",
                  "An SSH key is safer than a password. NVAI-open adds its own when you register. If your provider lets you switch off password login, you can do that afterwards; but keep a second way in, for example its web console."),
                t("Passwort und API-Schlüssel des Anbieters nie weitergeben. Mit dem Schlüssel lassen sich Server auf deine Rechnung mieten.",
                  "Never pass on the provider’s password or API key. With the key, servers can be rented on your bill."),
                t("Brauchst du ihn nicht mehr? Beim Abmelden „Vorher auf dem Server aufräumen“ ankreuzen, dann den Server beim Anbieter kündigen.",
                  "No longer need it? Tick “Clean up on the server first” when you unregister it, then cancel the server at the provider."),
            ])
        }
    }

    private struct Line: Identifiable { var id: String; var ok: Bool; var text: String }

    private func lines(_ s: RemoteServer) -> [Line] {
        let own = s.services.first(where: \.own), others = s.services.filter { !$0.own }
        var out: [Line] = []
        if own?.state == "open" {
            out.append(Line(id: "own", ok: false, text: t("Das ComfyUI von NVAI-open lauscht nach außen. Das sollte nie so sein: bitte unter „Server“ neu prüfen und danach melden.",
                                                          "NVAI-open’s own ComfyUI listens to the outside. That should never happen: please check again under “Server”, then report it.")))
        } else {
            out.append(Line(id: "own", ok: true, text: own != nil
                ? t("Das ComfyUI von NVAI-open ist nur über die verschlüsselte Verbindung dieses Macs erreichbar.", "NVAI-open’s own ComfyUI is reachable only through this Mac’s encrypted connection.")
                : t("Das ComfyUI von NVAI-open läuft gerade nicht. Rechnet es, ist es nur über die verschlüsselte Verbindung dieses Macs erreichbar.", "NVAI-open’s own ComfyUI is not running right now. When it computes, it is reachable only through this Mac’s encrypted connection.")))
        }
        for x in others {
            let text = x.state == "open"
                ? t("\(x.name) auf Port \(x.port) antwortet jedem ohne Passwort. Setze eines oder schalte es ab; NVAI-open braucht es nicht.", "\(x.name) on port \(x.port) answers anyone without a password. Set one or switch it off; NVAI-open does not need it.")
                : x.state == "login" ? t("\(x.name) auf Port \(x.port) verlangt eine Anmeldung.", "\(x.name) on port \(x.port) asks for a login.")
                : t("\(x.name) auf Port \(x.port) ist nur vom Server selbst erreichbar.", "\(x.name) on port \(x.port) is reachable only from the server itself.")
            out.append(Line(id: "\(x.port)", ok: x.state != "open", text: text))
        }
        if s.seen > 0, others.isEmpty { out.append(Line(id: "none", ok: true, text: t("Kein weiteres ComfyUI und kein Jupyter gefunden.", "No other ComfyUI and no Jupyter found."))) }
        return out
    }

    private func result(_ r: RemoteCenter.Row) -> some View {
        let s = r.server, bad = !s.openServices.isEmpty
        return VStack(alignment: .leading, spacing: 7) {
            HStack {
                Label(bad ? t("Nicht geschützt: Hier kommt jeder ohne Passwort hinein", "Not protected: anyone can get in here without a password")
                      : s.seen > 0 ? t("Geschützt: Kein ComfyUI antwortet ohne Passwort", "Protected: no ComfyUI answers without a password") : t("Noch nicht geprüft", "Not checked yet"),
                      systemImage: bad ? "lock.open.fill" : "lock.fill")
                    .fontWeight(.semibold).foregroundStyle(bad ? Color.orange : Color.primary)
                Spacer()
                Button(checking ? t("Prüft …", "Checking …") : t("Jetzt prüfen", "Check now"), action: onCheck).disabled(checking)
            }
            ForEach(lines(s)) { x in
                HStack(alignment: .firstTextBaseline, spacing: 6) {
                    Text(x.ok ? "✓" : "⚠")
                    Text(x.text).fixedSize(horizontal: false, vertical: true)
                }
                .font(.callout).foregroundStyle(x.ok ? Color.primary : Color.orange)
            }
            Text((s.seen > 0 ? t("Geprüft: \(RemoteText.clock(s.seen)). ", "Checked: \(RemoteText.clock(s.seen)). ") : "")
                 + (!checking && !r.connected ? t("Der Server antwortet gerade nicht. ", "The server is not answering right now. ") : "")
                 + t("NVAI-open sieht nach, wenn du diesen Bereich öffnest und wenn du dorthin umschaltest. Ob eine Firewall davor steht, lässt sich von hier nicht erkennen.",
                     "NVAI-open checks when you open this section and when you switch to the server. Whether a firewall protects it cannot be seen from here."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .overlay(RoundedRectangle(cornerRadius: 10).strokeBorder(bad ? Color.orange : Color.secondary.opacity(0.3)))
    }
}

/// Aus den Seiten der Anbieter, gelesen am 25.12.2026. Die Reihenfolge ist keine Wertung.
struct RemoteHostersView: View {
    private struct Hoster: Identifiable { var id: String; var url: String; var text: String }

    private var hosters: [Hoster] { [
        Hoster(id: "Trooper.AI", url: "https://www.trooper.ai/", text: t(
            "Deutschland, Rechenzentren in Deutschland, den Niederlanden und Frankreich. Eigener Rechner je Mieter, Abrechnung nach Stunden, Anmeldung mit Passwort. Angehalten kostet er weiter 35 %. Eingefroren sind es 10 %, aber nach drei Starts daraus in drei Stunden bleibt er zwölf Stunden gesperrt.",
            "Germany, data centers in Germany, the Netherlands and France. A machine of your own, billed by the hour, login with a password. Stopped it still costs 35 %. Frozen it is 10 %, but after three starts from frozen within three hours it stays blocked for twelve.")),
        Hoster(id: "Verda", url: "https://verda.com/", text: t(
            "Finnland (früher DataCrunch), Rechenzentren in Helsinki und Hamburg. 32 GB ab rund 1 US-$ je Stunde, Anmeldung mit SSH-Schlüssel. Auch ausgeschaltet kostet der Server weiter, bis du ihn löschst.",
            "Finland (formerly DataCrunch), data centers in Helsinki and Hamburg. 32 GB from about US$1 per hour, login with an SSH key. A shut-down server keeps costing money until you delete it.")),
        Hoster(id: "Hetzner", url: "https://www.hetzner.com/dedicated-rootserver/matrix-gpu/", text: t(
            "Deutschland, der GPU-Server mit 24 GB (GEX45) steht in Helsinki. Eigener Rechner für rund 214 € im Monat oder 0,34 € je Stunde, dazu einmal 209 € Einrichtung, alles ohne MwSt. Eher für Dauernutzer.",
            "Germany; the GPU server with 24 GB (GEX45) is in Helsinki. A machine of your own for about €214 per month or €0.34 per hour plus €209 setup once, all without VAT. Rather for constant use.")),
        Hoster(id: "RunPod", url: "https://www.runpod.io/", text: t(
            "USA, Abrechnung nach Sekunden, RTX 4090 ab 0,89 US-$ und RTX 5090 ab 1,39 US-$ je Stunde. „Secure Cloud“ nehmen, diese Rechner stehen in Rechenzentren; in der „Community Cloud“ gehören sie anderen Leuten. Anmeldung mit SSH-Schlüssel.",
            "USA, billed by the second, RTX 4090 from US$0.89 and RTX 5090 from US$1.39 per hour. Take “Secure Cloud”, those machines are in data centers; in the “Community Cloud” they belong to other people. Login with an SSH key.")),
        Hoster(id: "Vast.ai", url: "https://vast.ai/", text: t(
            "USA, ein Marktplatz: Die Rechner gehören Firmen und Privatleuten. Für alles Persönliche nur „Secure Cloud“ wählen. Anmeldung mit SSH-Schlüssel, der Speicherplatz kostet auch angehalten.",
            "USA, a marketplace: the machines belong to companies and private people. For anything personal, choose “Secure Cloud” only. Login with an SSH key; the storage costs money even when stopped.")),
    ] }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(t("Anbieter, die passen (niemand davon sponsert uns)", "Providers that fit (none of them sponsors us)")).fontWeight(.semibold)
            Text(t("Eine Orientierung, keine Garantie. Gelesen auf den Seiten der Anbieter am 25.12.2026, Preise ändern sich. Nötig sind Linux, eine NVIDIA-Karte und voller SSH-Zugang.",
                   "A starting point, not a guarantee. Read on the providers’ pages on 25 December 2026; prices change. You need Linux, an NVIDIA card and full SSH access."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            Text(t("Jeder Anbieter hat eigene Regeln: wie oft ein Server starten darf, was verboten ist und was ein angehaltener kostet. Lies sie, bevor du mietest.",
                   "Every provider has its own rules: how often a server may start, what is forbidden and what a stopped one costs. Read them before you rent."))
                .font(.callout).fixedSize(horizontal: false, vertical: true)
            ForEach(hosters) { h in
                VStack(alignment: .leading, spacing: 1) {
                    Link("\(h.id) ↗", destination: URL(string: h.url)!).fontWeight(.medium)
                    Text(h.text).font(.callout).fixedSize(horizontal: false, vertical: true)
                }
            }
        }
    }
}

// MARK: - Kosten im Griff

/// Regeln, die man kennen muss, bevor man anhält und startet: aus den Bedingungen (4.3 bis 4.8), der Seite über die Zustände (beide
/// gelesen am 26.12.2026) und der Sperrmeldung des Anbieters. NVAI-open friert nie ein und bietet es nicht an.
struct RemoteRules: View {
    let provider: String
    let who: String

    /// Auch in der Erinnerung und beim Beenden. `at`: wo sonst unklar bliebe, was „dort“ meint
    static func short(_ provider: String?, at who: String? = nil) -> String? {
        guard provider == "trooper" else { return nil }
        if let who {
            return t("Friere ihn bei \(who) besser nicht ein: Nach dem dritten Mal in drei Stunden bleibt er zwölf Stunden gesperrt.",
                     "Better not freeze it at \(who): after the third time within three hours it stays blocked for twelve.")
        }
        return t("Friere ihn dort besser nicht ein: Nach dem dritten Mal in drei Stunden bleibt er zwölf Stunden gesperrt.",
                 "Better not freeze it there: after the third time within three hours it stays blocked for twelve.")
    }

    private static var known: [String: (url: String, list: [String])] { [
        "trooper": ("https://www.trooper.ai/terms", [
            t("Angehalten bleibt die Karte für dich reserviert, der Server startet schnell wieder und kostet bei Abrechnung nach Stunden 35 %. Nach sechs Tagen am Stück darf der Anbieter ihn selbst einfrieren.",
              "Stopped, the card stays reserved for you, the server starts again quickly and costs 35 % when billed by the hour. After six days in a row the provider may freeze it itself."),
            t("Eingefroren kostet er nur 10 %, aber nach drei Starts daraus in drei Stunden, oder neun in zwölf, bleibt er zwölf Stunden gesperrt. NVAI-open friert deshalb nie ein und bietet es nicht an.",
              "Frozen it costs only 10 %, but after three starts from frozen within three hours, or nine within twelve, it stays blocked for twelve hours. That is why NVAI-open never freezes it and does not offer it."),
            t("Port-Scans sind verboten, und wer Server oft löscht oder zurücksetzt, kann sein Konto verlieren. Lösche ihn also nicht, um eine Sperre zu umgehen.",
              "Port scans are forbidden, and deleting or resetting servers often can cost you your account. So do not delete one to get around a block."),
        ]),
    ] }

    var body: some View {
        if let r = Self.known[provider] {
            VStack(alignment: .leading, spacing: 4) {
                Text(t("Regeln von \(who)", "Rules of \(who)")).fontWeight(.semibold)
                ForEach(r.list, id: \.self) { x in
                    HStack(alignment: .firstTextBaseline, spacing: 6) { Text("•"); Text(x).fixedSize(horizontal: false, vertical: true) }
                }
                if let url = URL(string: r.url) { Link(t("Bedingungen des Anbieters ↗", "Terms of the provider ↗"), destination: url) }
            }
            .font(.callout)
            .padding(10)
            .frame(maxWidth: .infinity, alignment: .leading)
            .overlay { RoundedRectangle(cornerRadius: 8).strokeBorder(Color.secondary.opacity(0.35)) }
        }
    }
}

/// Erinnern, für einen Auftrag starten, auf Klick anhalten (nie von selbst, nie einfrieren). Ohne Anbindung an den Anbieter bleibt es beim Erinnern.
struct RemotePowerView: View {
    let row: RemoteCenter.Row
    @StateObject private var act = RemoteAct()
    @State private var open = false
    @State private var asking = false
    @State private var key = ""

    private var s: RemoteServer { row.server }
    private var who: String { s.providerName ?? "" }
    private var hasKey: Bool { RemoteProvider.usable(s) }

    private func set(_ edit: @escaping (inout RemoteServer) -> Void) { RemoteStore.shared.update(s.id, edit) }

    private var remind: some View {
        Toggle(t("Erinnern, wenn dort 20 Minuten nichts gerechnet hat", "Remind me when nothing has computed there for 20 minutes"),
               isOn: Binding(get: { RemoteWatch.reminds(s) }, set: { on in set { $0.remind = on } }))
    }

    var body: some View {
        if RemoteProvider.supported(s.provider) {
            DisclosureGroup(isExpanded: $open) { inside.padding(.top, 6) } label: {
                HStack(spacing: 6) {
                    Text(t("Kosten im Griff: erinnern, starten, anhalten", "Costs under control: remind, start, stop")).fontWeight(.medium)
                    if hasKey { Text(short).font(.caption).foregroundStyle(.secondary) }
                }
            }
            // Antwortet er nicht und fehlt der Schlüssel, steht hier die Lösung: aufgeklappt zeigen
            .onAppear { if row.asleep || (!hasKey && !row.connected && row.error != nil) { open = true } }
            .onChange(of: row.asleep) { _, now in if now { open = true } }
        } else {
            VStack(alignment: .leading, spacing: 4) {
                remind
                HStack(spacing: 4) {
                    Text(t("Er kostet, solange er läuft. Anhalten geht nur beim Anbieter.", "It costs money as long as it runs. You can only stop it at the provider."))
                    if let url = s.manageURL.flatMap(URL.init) { Link("\(who) ↗", destination: url) }
                }
                .font(.caption).foregroundStyle(.secondary)
            }
        }
    }

    private var short: String {
        row.seen?.status.isEmpty == false ? "· \(who): \(Self.status(row.seen?.status ?? ""))" : ""
    }

    private static func status(_ x: String) -> String {
        switch x {
        case "running": return t("läuft", "running")
        case "frozen": return t("eingefroren", "frozen")
        case "stopped": return t("angehalten", "stopped")
        case "pending": return t("startet", "starting")
        default: return x
        }
    }

    private func slept(_ a: RemoteServer.Asleep) -> String {
        let at = RemoteText.clock(a.at)
        let what = a.why == "provider" ? (a.frozen ? t("Bei \(who) eingefroren.", "Frozen at \(who).") : t("Bei \(who) angehalten.", "Stopped at \(who)."))
            : a.frozen ? t("Seit \(at) eingefroren.", "Frozen since \(at).") : t("Seit \(at) angehalten.", "Stopped since \(at).")
        if let until = RemoteProvider.blockedUntil(s) {
            let clock = RemoteText.clock(until)
            return what + " " + t("Nach drei Starts aus dem Eingefrorenen in drei Stunden sperrt \(who) den nächsten: Er startet voraussichtlich ab \(clock) wieder. Solange rechnet dieser Mac, wenn du „Dieser Mac“ wählst.",
                                  "After three starts from frozen within three hours \(who) blocks the next one: it probably starts again from \(clock). Meanwhile this Mac computes if you choose “This Mac”.")
        }
        return s.autoStart && hasKey ? what + " " + t("Der nächste Auftrag startet ihn wieder.", "The next job starts it again.") : what
    }

    @ViewBuilder private var inside: some View {
        VStack(alignment: .leading, spacing: 9) {
            if row.starting {
                Text(t("Er startet gerade, das dauert meist zwei bis drei Minuten.", "It is starting, that usually takes two to three minutes."))
                    .fixedSize(horizontal: false, vertical: true)
            } else if let a = s.asleep { Text(slept(a)).fixedSize(horizontal: false, vertical: true) } else if let until = RemoteProvider.blockedUntil(s) {
                let clock = RemoteText.clock(until)
                Text(t("Das war der dritte Start aus dem Eingefrorenen in drei Stunden. Friere ihn bei \(who) jetzt nicht ein, sonst startet er erst ab etwa \(clock) wieder.",
                       "That was the third start from frozen within three hours. Do not freeze it at \(who) now, otherwise it does not start again before about \(clock)."))
                    .foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
            } else if RemoteProvider.recentStarts(s) == 2 {
                Text(t("In den letzten drei Stunden schon zweimal aus dem Eingefrorenen gestartet. Friere ihn bei \(who) nicht noch einmal ein: Nach dem dritten Start bleibt er bis zu zwölf Stunden gesperrt.",
                       "Started from frozen twice within the last three hours already. Do not freeze it at \(who) again: after the third start it stays blocked for up to twelve hours."))
                    .foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
            }
            if hasKey { managed } else { keyForm }
            RemoteErrorText(text: act.error, calm: act.calm)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder private var managed: some View {
        Toggle(t("Von selbst starten, wenn ein Auftrag dorthin geht (dauert meist zwei bis drei Minuten)", "Start it automatically when a job goes there (usually takes two to three minutes)"),
               isOn: Binding(get: { s.autoStart }, set: { on in set { $0.autoStart = on } }))
        remind
        Text(costs).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        RemoteRules(provider: s.provider ?? "", who: who)
        let running = row.connected || (row.seen?.status == "running" && !row.asleep)
        if running && asking {
            RemoteStopAsk(server: s, busy: act.busy == "off", onStop: { warned in
                act.run("off") {
                    defer { asking = false }
                    try await RemoteRoutes.power(s.id, on: false, force: warned)
                }
            }, onCancel: { asking = false })
            .disabled(act.busy != nil)
            .onDisappear { asking = false }  // auch wenn er inzwischen steht: Nach dem nächsten Start soll sie nicht ungefragt dastehen
        } else { buttons(running) }
    }

    private func buttons(_ running: Bool) -> some View {
        HStack {
            if running {
                Button(t("Jetzt anhalten", "Stop now")) { act.error = nil; asking = true }
            } else {
                Button(act.busy == "on" ? t("Startet, meist zwei bis drei Minuten …", "Starting, usually two to three minutes …") : s.priceH.map { t("Starten (\(s.amount($0))/h)", "Start (\(s.amount($0))/h)") } ?? t("Starten", "Start")) {
                    act.run("on") { try await RemoteRoutes.power(s.id, on: true) }
                }
                .buttonStyle(.borderedProminent)
            }
            Button(t("Schlüssel vergessen", "Forget the key")) { act.run("key") { try await RemoteProvider.shared.saveKey(s.provider ?? "", nil) } }.buttonStyle(.borderless)
            if act.busy == "on" { ProgressView().controlSize(.small) }
        }
        .disabled(act.busy != nil)
    }

    private var costs: String {
        var out = t("Von selbst hält NVAI-open ihn nie an, auch nicht beim Beenden: Er läuft und kostet, bis du „Jetzt anhalten“ anklickst.",
                    "NVAI-open never stops it by itself, not even when you close it: it runs and costs money until you click “Stop now”.")
        if let p = s.priceH, let f = s.stoppedPct, f > 0 {
            out += t(" Angehalten kostet er noch \(s.amount(p * f / 100)) je Stunde, wenn nach Stunden abgerechnet wird.", " Stopped it still costs \(s.amount(p * f / 100)) per hour if it is billed by the hour.")
        }
        return out + t(" Brauchst du ihn nicht mehr, kündige ihn beim Anbieter.", " If you no longer need it, cancel it at the provider.")
    }

    @ViewBuilder private var keyForm: some View {
        Text(t("Mit deinem API-Schlüssel startest du den Server bei \(who) von hier und hältst ihn hier wieder an; ein Auftrag dorthin startet ihn auch. Einen neuen Port trägt NVAI-open selbst nach.",
               "With your API key you start and stop the server at \(who) from here; a job for it starts it, too. NVAI-open also picks up a new port by itself."))
            .fixedSize(horizontal: false, vertical: true)
        if let page = s.provider.flatMap({ RemoteProvider.keyPage[$0] }).flatMap(URL.init) {
            Link(t("Schlüssel erstellen (READ + WRITE) ↗", "Create a key (READ + WRITE) ↗"), destination: page)
        }
        HStack {
            SecureField("", text: $key, prompt: Text(t("API-Schlüssel", "API key"))).textFieldStyle(.roundedBorder).frame(maxWidth: 320).labelsHidden()
            Button(act.busy == "key" ? t("Prüft …", "Checking …") : t("Prüfen und merken", "Check and keep")) {
                let given = key.trimmingCharacters(in: .whitespacesAndNewlines)
                act.run("key") {
                    try await RemoteProvider.shared.saveKey(s.provider ?? "", given)
                    key = ""
                    _ = try? await RemoteProvider.shared.status(s.id, ask: true)
                }
            }
            .buttonStyle(.borderedProminent).disabled(act.busy != nil || key.trimmingCharacters(in: .whitespaces).count < 10)
        }
        Text(t("Er liegt im Schlüsselbund dieses Macs und geht nur an \(who). NVAI-open mietet und kündigt damit nichts.",
               "It is kept in this Mac’s keychain and only goes to \(who). NVAI-open does not rent or cancel anything with it."))
            .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        remind
        RemoteRules(provider: s.provider ?? "", who: who)
    }
}
