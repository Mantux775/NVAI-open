import SwiftUI

/// Meldung oder Fehler über der Arbeitsfläche. Bis 1.10 stand sie als Zeile unter der Werkzeugleiste und schob alles darunter
/// nach unten; jetzt liegt sie darüber, und kurze Meldungen gehen von selbst (Zeiten: StudioModel.holdMessage).
struct StudioMessageView: View {
    @ObservedObject var model: StudioModel

    var body: some View {
        if let m = model.message {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                if m.stays { Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange) }
                Text(verbatim: m.text).font(.callout).fixedSize(horizontal: false, vertical: true)
            }
            .padding(.horizontal, 12).padding(.vertical, 7)
            .background(Color(nsColor: .windowBackgroundColor), in: RoundedRectangle(cornerRadius: 8))
            .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(m.stays ? Color.orange.opacity(0.7) : Color.green.opacity(0.5)))
            .shadow(color: .black.opacity(0.45), radius: 10, y: 3)
            .contentShape(Rectangle())
            .onTapGesture { model.notice = nil }
            .onHover { model.holdMessage($0) }
            .help(t("Klick schließt", "Click to close"))
            .accessibilityElement(children: .combine)
            .accessibilityAddTraits(.isButton)
            .frame(maxWidth: 900)
            .padding(.horizontal, 40).padding(.top, 6)
        }
    }
}
