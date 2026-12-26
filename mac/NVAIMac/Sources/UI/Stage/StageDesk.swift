import AppKit
import SwiftUI

/// Großansichten über dem ganzen Fenster: Takes, Startbild und Auswahlliste zum Blättern (StageView) und Fassungen übereinander
/// (CompareView). Beide legt `StageHost` über alle Reiter.
@MainActor
final class StageDesk: ObservableObject {
    static let shared = StageDesk()

    struct Line: Equatable {
        let warn: Bool
        let text: String
    }

    /// Bilder, Videos oder Töne nacheinander. Die Angaben sind Funktionen: Kommt ein Take dazu oder ändert sich die Wahl, stimmt
    /// die Ansicht beim nächsten Zeichnen.
    struct Show: Identifiable {
        let id = UUID()
        var ids: () -> [String]
        var start = 0
        var chosen: () -> [String] = { [] }
        /// Der gewählte ist schon eingesetzt, aber noch nicht bestätigt: Dann lässt er sich hier auch noch wählen
        var unconfirmed: () -> Bool = { false }
        var heading: (_ index: Int, _ chosen: Bool) -> String
        var text: (AssetRecord) -> String = { _ in "" }
        var lines: (String) -> [Line] = { _ in [] }
        var pickLabel = t("Wählen", "Choose")
        /// ohne `pick` nur ansehen
        var pick: ((String) -> Void)?
        var closesOnPick = false
    }

    struct Comparison: Identifiable {
        let id = UUID()
        var title = ""
        var items: [CompareItem]
        var start = 0
        var chosen: () -> [String] = { [] }
        var chooseLabel = t("Diese Fassung nehmen", "Use this version")
        var choose: ((String) -> Void)?
    }

    @Published var show: Show?
    @Published var comparison: Comparison?

    var isOpen: Bool { show != nil || comparison != nil }

    func close() {
        show = nil
        comparison = nil
    }
}

/// Liegt über allen Reitern und zeigt, was offen ist
struct StageHost: View {
    @ObservedObject private var desk = StageDesk.shared

    var body: some View {
        ZStack {
            if let c = desk.comparison {
                CompareView(comparison: c).id(c.id)
            } else if let s = desk.show {
                StageView(show: s).id(s.id)
            }
        }
        .frame(maxWidth: desk.isOpen ? .infinity : 0, maxHeight: desk.isOpen ? .infinity : 0)
    }
}

/// Tasten einer Großansicht: Sie hört vor dem Studio und gibt nichts weiter. Sonst schlösse Esc die Ansicht und wählte zugleich die
/// Szene ab, die Pfeile blätterten und schöben den Abspielkopf, und Entf löschte die Szene dahinter. Durch gehen nur Tab, die
/// F-Tasten und die Befehle des Programms (beenden, ausblenden, Fenster).
struct StageKeys: ViewModifier {
    let handle: @MainActor (NSEvent) -> Bool
    @State private var monitor: Any?

    func body(content: Content) -> some View {
        content
            .onAppear {
                guard monitor == nil else { return }
                NSApp.keyWindow?.makeFirstResponder(nil)  // ein Textfeld dahinter bekäme die Ziffern
                monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { e in
                    guard let w = e.window, w.sheetParent == nil, w.attachedSheet == nil, NSApp.modalWindow == nil else { return e }
                    if e.keyCode == 48 || e.modifierFlags.contains(.function) && (e.specialKey.map(Self.isFunctionKey) ?? false) { return e }
                    if e.modifierFlags.contains(.command) {
                        return "qhmw,".contains((e.charactersIgnoringModifiers ?? "").lowercased().first ?? " ") ? e : nil
                    }
                    _ = MainActor.assumeIsolated { handle(e) }
                    return nil
                }
            }
            .onDisappear {
                if let monitor { NSEvent.removeMonitor(monitor) }
                monitor = nil
            }
    }

    private static func isFunctionKey(_ k: NSEvent.SpecialKey) -> Bool {
        (NSF1FunctionKey...NSF35FunctionKey).contains(k.rawValue)
    }
}

/// Hintergrund und Knöpfe der Großansichten
struct StageBackdrop: View {
    let close: () -> Void
    var body: some View {
        Color.black.opacity(0.93).contentShape(Rectangle()).onTapGesture(perform: close)
    }
}
