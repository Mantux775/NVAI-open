import SwiftUI

/// Guide Light (seit 1.15.0, wie GuideLight.tsx unter Windows; Nutzer 31.12.2026: „Das ist unser Guide Light, es soll zur Orientierung
/// helfen“): ein weicher Punkt, der kurz neben einem Feld aufleuchtet, das jetzt dran ist. Er kommt groß und diffus (20 pt), zieht
/// sich auf 7 pt zusammen, bleibt kurz und blendet langsam aus. Er verschiebt nichts, fängt keine Klicks und erscheint nur nach
/// einem Anlass, nie von allein.
///
/// Ein neues Licht: GuideLight(id: "…") neben die Beschriftung setzen und beim Anlass GuideLights.glow("…") aufrufen.
@MainActor
final class GuideLights: ObservableObject {
    static let shared = GuideLights()
    /// Zählt jeden Wunsch, damit offene Lichter nachsehen
    @Published private(set) var stamp = 0
    private var wanted: [String: Date] = [:]
    /// So lange wartet ein Wunsch auf sein Feld, falls die Ansicht erst noch aufgeht
    private static let wait: TimeInterval = 6

    static func glow(_ id: String) {
        shared.wanted[id] = Date()
        shared.stamp += 1
    }

    fileprivate func take(_ id: String) -> Bool {
        guard let at = wanted.removeValue(forKey: id) else { return false }
        return Date().timeIntervalSince(at) < Self.wait
    }
}

struct GuideLight: View {
    let id: String
    @ObservedObject private var lights = GuideLights.shared
    @Environment(\.accessibilityReduceMotion) private var calm
    @Environment(\.colorScheme) private var scheme
    @State private var opacity = 0.0
    @State private var scale: CGFloat = 1
    @State private var blur: CGFloat = 0.6
    @State private var glowing: Task<Void, Never>?

    /// Weiß; auf hellem Grund wäre er unsichtbar, dort die Akzentfarbe
    private var color: Color { scheme == .dark ? .white : .accentColor }

    var body: some View {
        Circle().fill(color)
            .shadow(color: color.opacity(0.5), radius: 3)
            .frame(width: 7, height: 7)
            .scaleEffect(scale).blur(radius: blur).opacity(opacity)
            .allowsHitTesting(false).accessibilityHidden(true)
            .onAppear { look() }
            .onChange(of: lights.stamp) { _, _ in look() }
            .onDisappear { glowing?.cancel() }
    }

    private func look() {
        guard lights.take(id) else { return }
        glowing?.cancel()
        glowing = Task { @MainActor in
            (opacity, scale, blur) = (0, calm ? 1 : 3.1, calm ? 0.6 : 2.2)
            try? await Task.sleep(for: .milliseconds(30))
            withAnimation(.easeOut(duration: 0.4)) { (opacity, scale, blur) = calm ? (1, 1, 0.6) : (0.55, 2.86, 1.8) }
            try? await Task.sleep(for: .milliseconds(410))
            guard !Task.isCancelled else { return }
            withAnimation(.easeInOut(duration: 1.05)) { (opacity, scale, blur) = (1, 1, 0.6) }
            try? await Task.sleep(for: .milliseconds(2340))
            guard !Task.isCancelled else { return }
            withAnimation(.easeIn(duration: 1.85)) { opacity = 0 }
        }
    }
}
