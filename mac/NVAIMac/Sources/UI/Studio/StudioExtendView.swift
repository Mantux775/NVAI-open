import SwiftUI

/// Bild einer Szene erweitern: Das Bild sitzt im Rahmen des Projekts, die schraffierte Fläche wird dazu gemalt. Ziehen legt fest, wo
/// es sitzt.
struct StudioExtendView: View {
    struct Target: Identifiable, Equatable {
        let scene: String, asset: String
        var id: String { scene + asset }
    }

    @ObservedObject var model: StudioModel
    let target: Target
    @Environment(\.dismiss) private var dismiss
    @State private var dims: (width: Int, height: Int)?
    @State private var picture: CGImage?
    @State private var margin = false
    @State private var scale: Double?
    @State private var x = 0.5
    @State private var y = 0.5
    @State private var from: (x: Double, y: Double)?
    @State private var text = ""
    @State private var estimate: JobEstimate?
    @State private var problem = ""
    @State private var busy = false

    private var project: StudioProject? { model.project }
    private var scene: StudioScene? { project?.scenes.first { $0.id == target.scene } }
    private var width: Double { Double(project?.settings.width ?? 1920) }
    private var height: Double { Double(project?.settings.height ?? 1080) }
    /// So groß passt das Bild gerade in den Rahmen
    private var fit: Double { dims.map { min(width / Double($0.width), height / Double($0.height)) } ?? 1 }
    /// Stimmt das Seitenverhältnis schon, fängt es mit 80 % an: Bei 100 % gäbe es nichts zu malen
    private var full: Bool {
        dims.map { abs(1 - Double($0.width) * fit / width) < StudioExtend.least && abs(1 - Double($0.height) * fit / height) < StudioExtend.least } ?? false
    }
    private var size: Double { scale ?? (full ? 0.8 : 1) }
    private var w: Double { dims.map { min(1, Double($0.width) * fit * size / width) } ?? 1 }
    private var h: Double { dims.map { min(1, Double($0.height) * fit * size / height) } ?? 1 }
    private var roomX: Bool { 1 - w > StudioExtend.least }
    private var roomY: Bool { 1 - h > StudioExtend.least }
    private var wish: StudioExtend.Wish { .init(asset: target.asset, scale: size, x: x, y: y, prompt: text) }
    private var plan: Result<StudioExtend.Plan, Error> {
        Result {
            guard let project, let scene else { throw StudioError(t("Die Szene gibt es nicht mehr.", "The scene no longer exists.")) }
            return try StudioExtend.plan(project, scene, wish, size: dims)
        }
    }

    var body: some View {
        let plan = plan, ready = try? plan.get()
        VStack(alignment: .leading, spacing: 10) {
            Text(t("Bild erweitern", "Extend the image")).font(.title3.weight(.semibold))
            Text(t("Dein Bild bleibt, wie es ist. Die schraffierte Fläche wird dazu gemalt, bis der Rahmen des Projekts gefüllt ist. Zieh das Bild an die Stelle, an der es sitzen soll.",
                   "Your picture stays as it is. The hatched area is painted around it until the project frame is filled. Drag the picture to where it should sit."))
                .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            frame.frame(maxWidth: .infinity).frame(height: min(380, 640 * height / width))
            NumSlider(label: t("Größe im Rahmen", "Size in the frame"), value: size, range: 0.3...1, step: 0.01, reset: full ? 0.8 : 1, factor: 100, unit: " %",
                      live: true) { scale = $0 }
                .help(t("Kleiner heißt: weiter weg, rundum kommt mehr dazu", "Smaller means further away: more is added all around"))
            if roomX {
                NumSlider(label: t("Lage: links bis rechts", "Position: left to right"), value: x, range: 0...1, step: 0.01, reset: 0.5, factor: 100, unit: " %",
                          live: true) { x = $0 }
            }
            if roomY {
                NumSlider(label: t("Lage: oben bis unten", "Position: top to bottom"), value: y, range: 0...1, step: 0.01, reset: 0.5, factor: 100, unit: " %",
                          live: true) { y = $0 }
            }
            VStack(alignment: .leading, spacing: 3) {
                Text(t("Was außen zu sehen sein soll (freiwillig, am besten englisch)", "What should be seen outside (optional)")).font(.caption).foregroundStyle(.secondary)
                TextField(t("Leer: Die Szene geht einfach weiter. Oder etwa: tall pine trees on both sides, a lake on the right",
                            "Empty: the scene simply continues. Or for example: tall pine trees on both sides, a lake on the right"), text: $text, axis: .vertical)
                    .lineLimit(2...4).textFieldStyle(.roundedBorder)
            }
            notes(plan)
            HStack {
                Spacer()
                Button(t("Abbrechen", "Cancel")) { dismiss() }.keyboardShortcut(.cancelAction)
                Button(eta.isEmpty ? t("Erweitern", "Extend picture") : t("Erweitern", "Extend picture") + " · " + eta) { run() }
                    .buttonStyle(.borderedProminent).tint(.green).disabled(busy || ready == nil || dims == nil)
            }
        }
        .padding(18).frame(width: 680)
        .task { load() }
        .task(id: ready.map { "\($0.width)x\($0.height) \($0.edges)" } ?? "") {
            guard let ready else { return }
            try? await Task.sleep(nanoseconds: 250_000_000)
            if !Task.isCancelled { estimate = await StudioExtend.estimate(ready, wish) }
        }
    }

    private var eta: String { FlowFormat.eta(estimate?.total) }

    @ViewBuilder private func notes(_ plan: Result<StudioExtend.Plan, Error>) -> some View {
        let still = scene?.kind == "image"
        VStack(alignment: .leading, spacing: 4) {
            switch plan {
            case .failure(let error): Text(error.localizedDescription).foregroundStyle(.orange)
            case .success(let r):
                Text(verbatim: "\(r.width) × \(r.height), \(r.model.name)"
                    + (r.model.server.flatMap { id in RemoteStore.shared.servers.first { $0.id == id }?.name }.map { " · Remote: \($0)" } ?? "") + ". "
                    + (still ? t("Das Ergebnis wird ein neuer Take, der jetzige bleibt.", "The result becomes a new take, the current one stays.")
                       : t("Das Ergebnis wird das Startbild, das jetzige bleibt daneben zur Wahl.", "The result becomes the start image, the current one stays next to it to choose from.")))
                    .foregroundStyle(.secondary)
                if !r.model.seamless {
                    Text(t("Dieses Modell malt den Rand eher als eigene Szene an. Nahtloser wird es mit FLUX 3 Image Klein.",
                           "This model tends to paint the border as a separate scene. FLUX 3 Image Klein makes it seamless.")).foregroundStyle(.orange)
                }
                if let dims, Double(r.fit[0]) / Double(dims.width) > 1.3 {
                    let grown = FlowFormat.num(Double(r.fit[0]) / Double(dims.width), 1)
                    Text(t("Das Bild ist klein und wird dafür auf das \(grown)-Fache vergrößert, es wirkt dann weicher. Unter „Restaurieren“ lässt es sich vorher schärfen.",
                           "The picture is small and gets enlarged \(grown)× for this, so it looks softer. You can sharpen it first under \"Restore\".")).foregroundStyle(.orange)
                }
            }
            if margin {
                Text(t("Hat dein Bild einen eigenen Rand, etwa weißes Papier oder einen Rahmen? Dann wird es ganz neu gemalt, auch Gesichter. Schneide den Rand vorher ab, wenn es bleiben soll, wie es ist.",
                       "Does your picture have a margin of its own, such as white paper or a frame? Then all of it is painted anew, faces too. Crop the margin off first if it should stay as it is."))
                    .foregroundStyle(.orange)
            }
            if !problem.isEmpty { Text(problem).foregroundStyle(.red).textSelection(.enabled) }
        }
        .font(.caption).fixedSize(horizontal: false, vertical: true)
    }

    private var frame: some View {
        GeometryReader { g in
            ZStack(alignment: .topLeading) {
                Hatching()
                if let picture {
                    Image(decorative: picture, scale: 1).resizable()
                        .frame(width: g.size.width * w, height: g.size.height * h)
                        .overlay(Rectangle().stroke(Color.green, lineWidth: 1.5))
                        .offset(x: g.size.width * (1 - w) * x, y: g.size.height * (1 - h) * y)
                        .gesture(DragGesture(minimumDistance: 1).onChanged { d in
                            let start = from ?? (x, y)
                            from = start
                            x = roomX ? min(1, max(0, start.x + d.translation.width / (g.size.width * (1 - w)))) : 0.5
                            y = roomY ? min(1, max(0, start.y + d.translation.height / (g.size.height * (1 - h)))) : 0.5
                        }.onEnded { _ in from = nil })
                } else {
                    ProgressView().frame(maxWidth: .infinity, maxHeight: .infinity)
                }
            }
            .clipShape(RoundedRectangle(cornerRadius: 5))
            .overlay(RoundedRectangle(cornerRadius: 5).stroke(Color.secondary.opacity(0.5)))
        }
        .aspectRatio(width / height, contentMode: .fit)
    }

    private func load() {
        guard let r = AssetSnapshot.shared.get(target.asset), let image = try? ImageFiles.load(AssetStore.shared.fileURL(r.filename)) else {
            problem = t("Das Bild fehlt (gelöscht?).", "The image is missing (deleted?).")
            return
        }
        (dims, picture, margin) = ((image.width, image.height), image, Self.hasMargin(image))
    }

    private func run() {
        guard let pid = project?.id else { return }
        (busy, problem) = (true, "")
        let wish = wish, sid = target.scene
        Task {
            do {
                _ = try await StudioExtend.submit(model.store, pid, sceneID: sid, wish)
                await AppState.shared.refresh()
                model.watchJobs()
                dismiss()
            } catch {
                (problem, busy) = (error.localizedDescription, false)
            }
        }
    }

    /// Hat das Bild wohl einen eigenen Rand (weißes Papier, ein Rahmen)? Der äußerste Streifen ist dann auf allen vier Seiten fast
    /// einfarbig und überall gleich.
    private static func hasMargin(_ image: CGImage) -> Bool {
        let n = 96
        guard let px = Outpaint.rgba(image, width: n, height: n, draw: { $0.draw(image, in: CGRect(x: 0, y: 0, width: n, height: n)) }) else { return false }
        let at: [(Int) -> Int] = [{ $0 * n }, { $0 }, { $0 * n + n - 1 }, { (n - 1) * n + $0 }]
        let sides = at.map { spot -> (middle: [Int], plain: Double) in
            let strip = (0..<n).map { i in (0..<3).map { Int(px[spot(i) * 4 + $0]) } }
            let middle = (0..<3).map { k in strip.map { $0[k] }.sorted()[n / 2] }
            let even = strip.filter { v in (0..<3).allSatisfy { abs(v[$0] - middle[$0]) <= 16 } }
            return (middle, Double(even.count) / Double(n))
        }
        return sides.allSatisfy { s in s.plain >= 0.6 && (0..<3).allSatisfy { abs(s.middle[$0] - sides[0].middle[$0]) <= 24 } }
    }
}

/// Schräg gestreifte Fläche: Hier kommt etwas dazu
private struct Hatching: View {
    var body: some View {
        Canvas { ctx, size in
            ctx.fill(Path(CGRect(origin: .zero, size: size)), with: .color(Color(white: 0.16)))
            var lines = Path()
            for x in stride(from: -size.height, to: size.width, by: 12) {
                lines.move(to: CGPoint(x: x, y: size.height))
                lines.addLine(to: CGPoint(x: x + size.height, y: 0))
            }
            ctx.stroke(lines, with: .color(Color(white: 0.34)), lineWidth: 3)
        }
    }
}
