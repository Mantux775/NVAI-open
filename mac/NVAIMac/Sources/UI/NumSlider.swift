import SwiftUI

/// Regler mit Zahl (seit 1.11.0, unter Windows components/NumSlider.tsx seit 1.9.15). Nutzer 22.12.2026: „wenn ich zum
/// beispiel zoom von einem clip geändert habe komme ich kaum wieder zurück auf 100% weil ich keine zahl sehe ich kann es
/// auch nicht eingeben, oder zurücksetzen. … ui muss bedienbar sein“. Deshalb hat jeder Regler
/// - die Zahl daneben, sie läuft beim Ziehen mit und lässt sich eintippen (Eingabetaste oder Verlassen übernimmt, Esc
///   verwirft),
/// - ↺ auf den Ausgangswert `reset`; beim Ziehen rastet er dort ein.
/// Gemeldet wird erst beim Loslassen: ein Schritt im Rückgängig statt eines je Pixel. Mit `live` schon beim Ziehen.
struct NumSlider: View {
    let label: String
    let value: Double
    let range: ClosedRange<Double>
    let step: Double
    /// Ausgangswert für ↺ und das Einrasten; ohne gibt es beides nicht
    var reset: Double?
    /// Anzeige = Wert × factor (0,5 → 50 %)
    var factor = 1.0
    var unit = ""
    /// Nachkommastellen der Zahl; ohne aus dem Schritt
    var digits: Int?
    /// Grenzen der eingetippten Zahl, wenn sie weiter gehen als der Regler
    var hard: ClosedRange<Double>?
    /// Pluszeichen vor positiven Werten (dB)
    var signed = false
    /// Zusatz hinter der Beschriftung („◆“, „Abspielkopf außerhalb“)
    var note = ""
    var disabled = false
    var live = false
    let onChange: (Double) -> Void

    @State private var draft: Double?
    @State private var dragging = false
    @State private var text = ""
    @State private var token = UUID()
    @State private var sent = UUID()
    @FocusState private var typing: Bool

    private var places: Int {
        if let digits { return digits }
        var v = (step * factor * 1e6).rounded() / 1e6
        var n = 0
        while n < 3, abs(v - v.rounded()) > 1e-6 {
            v *= 10
            n += 1
        }
        return n
    }

    private func format(_ x: Double) -> String {
        var s = String(format: "%.\(places)f", x * factor)
        if s.contains(".") {
            while s.hasSuffix("0") { s.removeLast() }
            if s.hasSuffix(".") { s.removeLast() }
        }
        if s == "-0" { s = "0" }
        if signed, x * factor > 0 { s = "+" + s }
        return Lang.current == .de ? s.replacingOccurrences(of: ".", with: ",") : s
    }

    private func same(_ a: Double, _ b: Double) -> Bool { abs(a - b) < 1e-6 }
    private func rounded(_ x: Double) -> Double { (x * 1e6).rounded() / 1e6 }
    private var shown: String { format(draft ?? value) }

    /// Übernehmen: bis der Befehl gespeichert ist, steht der neue Wert; scheitert er, kommt nach 1,5 s der alte zurück
    private func put(_ x: Double) {
        let bounds = hard ?? range
        let next = rounded(min(bounds.upperBound, max(bounds.lowerBound, x)))
        text = format(next)
        guard !same(next, value) else {
            draft = nil
            return
        }
        draft = next
        onChange(next)
        let mark = UUID()
        sent = mark
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { if sent == mark, !dragging { draft = nil } }
    }

    private func take(_ raw: String) {
        StudioModel.shared.registerEdit(token, nil)
        let clean = raw.replacingOccurrences(of: ",", with: ".").filter { $0.isNumber || $0 == "." || $0 == "-" }
        guard raw != shown, let n = Double(clean), n.isFinite else {
            text = shown
            return
        }
        put(n / factor)
    }

    private func slide(_ x: Double) {
        var next = range.lowerBound + ((x - range.lowerBound) / step).rounded() * step
        if let reset, abs(x - reset) <= (range.upperBound - range.lowerBound) * 0.015 { next = reset }
        next = rounded(min(range.upperBound, max(range.lowerBound, next)))
        if live { onChange(next) }
        draft = next
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 3) {
                Text(label + note).font(.caption).foregroundStyle(.secondary).lineLimit(1).truncationMode(.tail)
                Spacer(minLength: 2)
                TextField("", text: $text)
                    .textFieldStyle(.plain)
                    .multilineTextAlignment(.trailing)
                    .font(.caption.monospacedDigit())
                    .frame(width: 42)
                    .padding(.horizontal, 3).padding(.vertical, 1)
                    .background(Color(nsColor: .textBackgroundColor).opacity(0.7), in: RoundedRectangle(cornerRadius: 3))
                    .overlay(RoundedRectangle(cornerRadius: 3).stroke(typing ? Color.accentColor : Color.secondary.opacity(0.25)))
                    .focused($typing)
                    .onSubmit { take(text) }
                    .onExitCommand {
                        text = shown
                        typing = false
                    }
                    .onChange(of: typing) { _, now in if !now { take(text) } }
                    .accessibilityLabel(label)
                if !unit.isEmpty { Text(unit).font(.caption).foregroundStyle(.secondary) }
                if let reset {
                    Button { put(reset) } label: { Image(systemName: "arrow.counterclockwise").font(.system(size: 9)) }
                        .buttonStyle(.borderless)
                        .opacity(same(draft ?? value, reset) ? 0.25 : 1)
                        .disabled(same(draft ?? value, reset))
                        .help(t("Zurück auf \(format(reset)) \(unit)", "Back to \(format(reset)) \(unit)"))
                }
            }
            Slider(value: Binding(get: { min(range.upperBound, max(range.lowerBound, draft ?? value)) }, set: { slide($0) }), in: range) { editing in
                dragging = editing
                if !editing, let draft { put(draft) }
            }
            .controlSize(.small)
            .accessibilityLabel(label)
            .accessibilityValue(shown + unit)
        }
        .disabled(disabled)
        .opacity(disabled ? 0.5 : 1)
        .onAppear { text = shown }
        .onChange(of: shown) { _, now in if !typing { text = now } }
        .onChange(of: value) { _, _ in if !dragging { draft = nil } }
        // Getipptes vor Erzeugen und Export übernehmen, und wenn das Feld verschwindet (andere Auswahl)
        .onChange(of: text) { _, now in StudioModel.shared.registerEdit(token, typing && now != shown ? { take(now) } : nil) }
        .onDisappear {
            StudioModel.shared.registerEdit(token, nil)
            if typing, text != shown { take(text) }
        }
    }
}
