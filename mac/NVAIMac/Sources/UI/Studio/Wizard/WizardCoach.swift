import SwiftUI

/// Frage beim Start des Studios und bei einem neuen Projekt (Kästchen „Nicht mehr anzeigen“)
struct WizardAsk: View {
    let onAnswer: (_ start: Bool, _ never: Bool) -> Void
    @State private var never = false

    static let neverKey = "studio.wizard.never"
    static var wanted: Bool { !UserDefaults.standard.bool(forKey: neverKey) }

    var body: some View {
        let kept = WizardDesk.main.e.worthKeeping
        VStack(alignment: .leading, spacing: 12) {
            Text("✨ " + (kept ? t("Weitermachen, wo du warst?", "Carry on where you left off?") : t("Soll ich dich durch dein Video führen?", "Shall I guide you through your video?")))
                .font(.title3.weight(.semibold))
            Text(kept ? t("Deine Eingaben im Assistenten sind noch da.", "Your entries in the assistant are still here.")
                 : t("In sieben kurzen Schritten: Idee, Szenen und, wenn du willst, eine Figur wählst du; Modelle und Prompts schlägt der Assistent vor.",
                     "In seven short steps: you choose the idea, the scenes and, if you like, a character; the assistant suggests the models and prompts."))
                .font(.callout).fixedSize(horizontal: false, vertical: true)
            Toggle(t("Nicht mehr anzeigen", "Don't show again"), isOn: $never)
            HStack {
                Spacer()
                Button(t("Nein, danke", "No, thanks")) { onAnswer(false, never) }.keyboardShortcut(.cancelAction)
                Button(t("Ja, führ mich", "Yes, guide me")) { onAnswer(true, never) }
                    .buttonStyle(.borderedProminent).tint(.green).keyboardShortcut(.defaultAction)
            }
        }
        .padding(20)
        .frame(width: 440)
    }
}

/// Kurze Hinweise nach dem Assistenten: was jetzt im Studio passiert und wie es weitergeht
struct WizardCoach: View {
    let running: Int
    /// Szenen ohne Take: Gleich nach dem Assistenten sind die Aufträge noch unterwegs, dann ist noch nichts fertig
    let missing: Int
    /// Die Szenen entstehen als Entwürfe: Vor dem Export gehört „⇧ Final“ dazu
    let drafts: Bool
    let onClose: () -> Void
    /// Bis der erste Auftrag läuft, zählen die Szenen ohne Take; danach nur noch, was läuft (abgebrochen heißt nicht „entsteht“)
    @State private var seen = false

    private var steps: [String] {
        var out = [t("Takes prüfen: eine Szene anklicken, rechts unter „Takes“. Gefällt einer nicht: „Neu erzeugen“.",
                     "Check the takes: click a scene, see \"Takes\" on the right. Don't like one: \"Generate again\".")]
        if drafts {
            out.append(t("„⇧ Final“ an der Szene macht aus dem Entwurf den fertigen, scharfen Clip. Alle auf einmal: oben „Entwürfe fertig rechnen“.",
                         "\"⇧ Final\" at the scene turns the draft into the finished, sharp clip. All at once: \"Finalize the drafts\" at the top."))
        }
        out.append(t("„Übernehmen ↓“ legt alles in den Schnitt.", "\"Conform ↓\" puts everything into the edit."))
        out.append(t("Format wählen und „Exportieren“.", "Pick a format and \"Export\"."))
        return out
    }

    var body: some View {
        let left = running > 0 ? running : seen ? 0 : missing
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text("✨ " + t("So geht es weiter", "What happens next")).font(.headline)
                Spacer()
                Button(action: onClose) { Image(systemName: "xmark") }.buttonStyle(.borderless).help(t("Schließen", "Close")).accessibilityLabel(t("Schließen", "Close"))
            }
            Text("1. " + (left > 0
                 ? t("Die Szenen entstehen (\(left) offen). Den Fortschritt siehst du oben neben „Übernehmen“.",
                     "The scenes are being made (\(left) left). You see the progress at the top next to \"Conform\".")
                 : drafts ? t("Die Entwürfe sind fertig.", "The drafts are done.") : t("Die Szenen sind fertig.", "The scenes are done.")))
                .foregroundStyle(left > 0 ? Color.green : Color.secondary)
            ForEach(Array(steps.enumerated()), id: \.offset) { i, s in Text("\(i + 2). \(s)") }
        }
        .font(.callout)
        .fixedSize(horizontal: false, vertical: true)
        .padding(12)
        .frame(width: 340, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 10).fill(.background))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color.green.opacity(0.6)))
        .shadow(radius: 10)
        .onChange(of: running, initial: true) { _, now in if now > 0 { seen = true } }
    }
}
