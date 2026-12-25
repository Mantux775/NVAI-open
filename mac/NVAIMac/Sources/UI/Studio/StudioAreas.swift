import SwiftUI

/// Raster des offenen Projekts wie panels/Studio.tsx unter Windows: Material | Monitor | Eigenschaften, Trennlinie, Zeitleisten.
/// Per Kapsel-Knopf reichen Material bzw. Eigenschaften bis ganz nach unten, Trennlinie und Zeitleisten rücken zur Seite
/// (Windows seit 1.9.3, Mac seit 1.11).
///
/// Ein eigenes Layout statt zweier Stapel: Jeder Bereich bleibt beim Umschalten dieselbe Ansicht. Beim Umhängen in einen anderen
/// Stapel gingen sonst Suche, offener Ordner, Rollstand und halb getippter Text verloren.
struct StudioAreas: Layout {
    /// Teiler zwischen den Spalten und über den Zeitleisten
    static let divider: CGFloat = 5
    static let splitter: CGFloat = 6

    var bin: CGFloat
    var side: CGFloat
    var timeline: CGFloat
    var tallBin: Bool
    var tallSide: Bool

    /// Reihenfolge wie die Ansichten darin: Material, Teiler, Monitor, Teiler, Eigenschaften, Trennlinie, Zeitleisten
    func rects(_ size: CGSize) -> [CGRect] {
        let d = Self.divider
        let upper = max(0, size.height - timeline - Self.splitter)
        let binHeight = tallBin ? size.height : upper
        let sideHeight = tallSide ? size.height : upper
        let left = tallBin ? bin + d : 0
        let right = tallSide ? side + d : 0
        let lower = max(0, size.width - left - right)
        return [
            CGRect(x: 0, y: 0, width: bin, height: binHeight),
            CGRect(x: bin, y: 0, width: d, height: binHeight),
            CGRect(x: bin + d, y: 0, width: max(0, size.width - bin - side - 2 * d), height: upper),
            CGRect(x: size.width - side - d, y: 0, width: d, height: sideHeight),
            CGRect(x: size.width - side, y: 0, width: side, height: sideHeight),
            CGRect(x: left, y: upper, width: lower, height: Self.splitter),
            CGRect(x: left, y: upper + Self.splitter, width: lower, height: timeline),
        ]
    }

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        proposal.replacingUnspecifiedDimensions(by: CGSize(width: 1000, height: 700))
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for (view, r) in zip(subviews, rects(bounds.size)) {
            view.place(at: CGPoint(x: bounds.minX + r.minX, y: bounds.minY + r.minY), anchor: .topLeading, proposal: ProposedViewSize(r.size))
        }
    }
}

extension View {
    /// Genau so groß wie der Bereich: Was innen mehr Platz verlangt, wird abgeschnitten, statt die Nachbarn zu verdrängen
    func area(_ r: CGRect, _ alignment: Alignment = .topLeading) -> some View {
        frame(width: max(0, r.width), height: max(0, r.height), alignment: alignment).clipped()
    }
}

/// Kapsel-Knopf: zieht das Material bzw. die Eigenschaften bis ganz nach unten, noch ein Klick legt die Zeitleiste wieder darunter.
/// Das Symbol, eine unten zu einem Drittel gefüllte Kapsel, zeigt den Bereich, der bis nach unten reicht.
struct StudioTallButton: View {
    enum Area { case media, properties }
    let area: Area
    let active: Bool
    let action: () -> Void

    private var title: String {
        switch (area, active) {
        case (.media, true): return t("Zeitleiste wieder unter das Material", "Timeline back under the media")
        case (.media, false): return t("Material bis ganz nach unten, die Zeitleiste rückt zur Seite", "Media all the way down, the timeline moves aside")
        case (.properties, true): return t("Zeitleiste wieder unter die Eigenschaften", "Timeline back under the properties")
        case (.properties, false): return t("Eigenschaften bis ganz nach unten, die Zeitleiste rückt zur Seite", "Properties all the way down, the timeline moves aside")
        }
    }

    var body: some View {
        Button(action: action) {
            ZStack {
                Capsule().stroke(lineWidth: 1.3)
                Capsule().mask(alignment: .bottom) { Rectangle().frame(height: 5) }
            }
            .frame(width: 8, height: 14)
            .foregroundStyle(active ? Color.green : Color.primary)
            .frame(width: 22, height: 20)
            .background(active ? Color.green.opacity(0.18) : .clear, in: RoundedRectangle(cornerRadius: 4))
            .contentShape(Rectangle())
        }
        .buttonStyle(.borderless)
        .help(title)
        .accessibilityLabel(title)
        .accessibilityAddTraits(active ? .isSelected : [])
    }
}
