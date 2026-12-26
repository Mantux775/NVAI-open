import AVFoundation
import SwiftUI

/// Eine Fassung im Vergleichsfenster
struct CompareItem: Identifiable, Equatable {
    let id: String
    var label: String
    /// zweite Zeile: Größe, Seed, Dateiname
    var note = ""
    var url: URL
    var video: Bool
    /// Vorlauf in Sekunden, den der Schnitt überspringt: Alle Fassungen beginnen beim gleichen Moment
    var lead = 0.0
    var fps = 0.0
    /// nur zum Vergleich, nicht wählbar
    var fixed = false

    static func comparable(_ r: AssetRecord) -> Bool { !StudioMaterial.isAudio(r) && r.kind != "mesh" }

    init?(_ r: AssetRecord, label: String, note: String = "", fixed: Bool = false) {
        guard Self.comparable(r) else { return nil }
        id = r.id
        (self.label, self.note, self.fixed) = (label, note, fixed)
        url = AssetStore.shared.fileURL(r.filename)
        video = StudioMaterial.isVideo(r)
        lead = r.meta["lead_in_s"]?.doubleValue ?? 0
        fps = r.meta["fps"]?.doubleValue ?? 0
    }

    /// „1920 × 1088“, soweit bekannt
    static func size(_ r: AssetRecord) -> String {
        guard let w = r.meta["width"]?.intValue, let h = r.meta["height"]?.intValue, w > 0, h > 0 else { return "" }
        return "\(w) × \(h)"
    }

    /// Fassungen aus Ergebnissen. Bei lauter Fassungen desselben Modells steht auf den Reitern nur der Seed, der Name dann in der
    /// Bildzeile.
    static func list(_ records: [AssetRecord], label: ((AssetRecord, Int) -> String)? = nil) -> [CompareItem] {
        func name(_ r: AssetRecord) -> String {
            ClipInfo.short(RemoteKit.shared?.model(r.modelID)?.name ?? r.meta["model_name"]?.stringValue ?? r.modelID)
        }
        let seeds = records.compactMap { $0.meta["seed"]?.intValue }
        let one = records.count > 1 && Set(records.map(name)).count == 1 && seeds.count == records.count && Set(seeds).count == seeds.count
        return records.enumerated().compactMap { i, r in
            let own = [one ? "" : name(r), r.meta["seed"]?.intValue.map { "Seed \($0)" } ?? ""].filter { !$0.isEmpty }.joined(separator: " · ")
            let text = label?(r, i) ?? own
            return CompareItem(r, label: text.isEmpty ? t("Fassung \(i + 1)", "Version \(i + 1)") : text,
                               note: [one ? name(r) : "", size(r), (r.filename as NSString).lastPathComponent].filter { !$0.isEmpty }.joined(separator: " · "))
        }
    }
}

/// Knopf „Vergleichen“ über mehreren Ergebnissen. Nachbearbeitetes (fertig gerechnet, geschärft, restauriert) bekommt sein Original
/// als „Vorher“ dazu, deshalb gibt es ihn dort schon bei einem Ergebnis.
struct CompareButton: View {
    let assets: [AssetRecord]
    var title = ""
    var label: ((AssetRecord, Int) -> String)?
    var chosen: () -> [String] = { [] }
    var chooseLabel = t("Diese Fassung nehmen", "Use this version")
    var choose: ((String) -> Void)?

    private var items: [CompareItem] {
        guard let first = assets.first(where: CompareItem.comparable) else { return [] }
        let video = StudioMaterial.isVideo(first)
        let same = assets.filter { CompareItem.comparable($0) && StudioMaterial.isVideo($0) == video }
        var sources: [AssetRecord] = []
        for r in same {
            guard sources.count < 4, let id = r.meta["source_asset_id"]?.stringValue, !same.contains(where: { $0.id == id }),
                  !sources.contains(where: { $0.id == id }), let s = AssetSnapshot.shared.get(id),
                  CompareItem.comparable(s), StudioMaterial.isVideo(s) == video else { continue }
            sources.append(s)
        }
        return CompareItem.list(same, label: label) + sources.compactMap { CompareItem($0, label: t("Vorher", "Before"), note: CompareItem.size($0), fixed: true) }
    }

    var body: some View {
        let items = items
        if items.count > 1 {
            Button("⇄ " + t("Vergleichen", "Compare")) {
                StageDesk.shared.comparison = .init(title: title, items: items, chosen: chosen, chooseLabel: chooseLabel, choose: choose)
            }
            .help(t("Übereinander legen: Zifferntasten schalten an derselben Stelle und im selben Moment um, bis 200 %",
                    "Put on top of each other: number keys switch at the same spot and the same moment, up to 200 %"))
        }
    }
}

@MainActor
final class CompareModel: ObservableObject {
    enum Zoom: Int, CaseIterable { case fit, one, two }

    let c: StageDesk.Comparison
    var items: [CompareItem] { c.items }
    @Published private(set) var index: Int
    /// sichtbare Ebene: wechselt erst, wenn die neue Fassung an der richtigen Stelle steht
    @Published private(set) var shown: Int
    @Published var zoom = Zoom.fit
    @Published var center = CGPoint(x: 0.5, y: 0.42)
    @Published private(set) var playing = true
    @Published private(set) var sound = false
    /// gemeinsame Zeit ab dem Vorlauf
    @Published private(set) var now = 0.0
    @Published private(set) var length = 0.0
    @Published private(set) var failed: Set<String> = []
    @Published private(set) var sizes: [String: CGSize] = [:]
    private(set) var players: [String: AVPlayer] = [:]
    private(set) var images: [String: CGImage] = [:]
    private var lengths: [String: Double] = [:]
    private var waiting = true, seeking = false
    private var ticker: Timer?
    weak var canvas: CompareCanvas?

    init(_ c: StageDesk.Comparison) {
        self.c = c
        let first = max(0, min(c.start, c.items.count - 1))
        (index, shown) = (first, first)
    }

    var item: CompareItem { items[index] }
    var loading: Bool { shown != index || sizes[item.id] == nil && !failed.contains(item.id) }

    func start() {
        guard ticker == nil else { return }
        for item in items {
            Task { [weak self] in
                let size = item.video ? await Self.measure(item.url) : nil
                let picture = item.video ? nil : await Task.detached { try? ImageFiles.load(item.url) }.value
                guard let self, self.ticker != nil else { return }
                if let size {
                    self.lengths[item.id] = size.seconds
                    let p = AVPlayer(url: item.url)
                    p.isMuted = true
                    self.players[item.id] = p
                    self.sizes[item.id] = size.size
                } else if let picture {
                    self.images[item.id] = picture
                    self.sizes[item.id] = CGSize(width: picture.width, height: picture.height)
                } else {
                    self.failed.insert(item.id)
                }
                self.waiting = true
                self.canvas?.place()
            }
        }
        ticker = Timer.scheduledTimer(withTimeInterval: 1 / 30, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.tick() }
        }
    }

    func stop() {
        ticker?.invalidate()
        ticker = nil
        players.values.forEach { $0.pause() }
    }

    private nonisolated static func measure(_ url: URL) async -> (size: CGSize, seconds: Double)? {
        let asset = AVURLAsset(url: url)
        guard let track = try? await asset.loadTracks(withMediaType: .video).first,
              let (size, turn) = try? await track.load(.naturalSize, .preferredTransform), let d = try? await asset.load(.duration) else { return nil }
        let box = CGRect(origin: .zero, size: size).applying(turn)
        return (CGSize(width: abs(box.width), height: abs(box.height)), d.seconds)
    }

    func go(_ i: Int) {
        guard items.indices.contains(i), i != index else { return }
        index = i
        waiting = true
        tick()
    }

    /// Die gewünschte Fassung an dieselbe Stelle setzen, dann erst zeigen und die alte anhalten
    private func settle() {
        let i = index, item = items[i]
        guard item.video else {
            guard sizes[item.id] != nil || failed.contains(item.id) else { return }
            waiting = false
            appear(i)
            return
        }
        guard let p = players[item.id], !seeking else { return }
        if p.currentItem?.status == .failed { failed.insert(item.id) }
        guard p.currentItem?.status == .readyToPlay else { return }
        waiting = false
        seeking = true
        let end = max(0, (lengths[item.id] ?? 0) - item.lead)
        if now >= end { now = 0 }
        // Läuft die alte Fassung weiter, ist sie bis zum Zeigen rund zwei Bilder voraus
        jump(p, item.lead + now + (playing && now > 0 ? 0.06 : 0)) { [weak self] in
            guard let self else { return }
            self.seeking = false
            guard self.index == i else { return }
            self.length = end
            self.appear(i)
            if self.playing { p.play() }
        }
    }

    private func appear(_ i: Int) {
        for (k, other) in items.enumerated() where k != i { players[other.id]?.pause() }
        shown = i
        if !items[i].video { length = 0 }
        listen()
        canvas?.place()
    }

    private func jump(_ p: AVPlayer, _ s: Double, _ then: @escaping @MainActor () -> Void) {
        p.seek(to: CMTime(seconds: s, preferredTimescale: 600_000), toleranceBefore: .zero, toleranceAfter: .zero) { _ in
            Task { @MainActor in then() }
        }
    }

    private func tick() {
        if waiting { settle() }
        guard !seeking, playing, items[shown].video, shown == index, let p = players[items[shown].id] else { return }
        let lead = items[shown].lead, at = p.currentTime().seconds - lead
        if p.timeControlStatus == .paused, at >= length - 0.08 {  // am Ende von vorn, ohne den Vorlauf
            seeking = true
            jump(p, lead) { [weak self] in
                self?.seeking = false
                if self?.playing == true { p.play() }
            }
        } else if at.isFinite {
            now = max(0, at)
        }
    }

    private func listen() { for (k, i) in items.enumerated() { players[i.id]?.isMuted = !(sound && k == shown) } }

    func play(_ on: Bool) {
        playing = on
        guard let p = players[items[shown].id] else { return }
        if on { p.play() } else { p.pause() }
    }

    func seek(_ s: Double) {
        guard items[shown].video, let p = players[items[shown].id] else { return }
        play(false)
        now = max(0, min(s, length - 0.001))
        jump(p, items[shown].lead + now) {}
    }

    /// Ein Bild weiter oder zurück, auf die Mitte des Bildes
    func step(_ d: Int) {
        let fps = items[shown].fps > 0 ? items[shown].fps : 24
        seek(((now * fps + 0.01).rounded(.down) + Double(d) + 0.5) / fps)
    }

    func toggleSound() {
        sound.toggle()
        listen()
    }

    func nextZoom() { zoom = Zoom(rawValue: (zoom.rawValue + 1) % Zoom.allCases.count) ?? .fit }

    func choose() {
        guard let choose = c.choose, !item.fixed else { return }
        choose(item.id)
        objectWillChange.send()
    }

    func key(_ e: NSEvent) -> Bool {
        let k = (e.charactersIgnoringModifiers ?? "").lowercased()
        if let n = Int(k), k.count == 1 { go((n + 9) % 10); return true }
        switch e.keyCode {
        case 53: StageDesk.shared.close()
        case 36, 76: choose()
        case 49: if item.video { play(!playing) }
        case 123: if item.video { step(-1) } else { go((index - 1 + items.count) % items.count) }
        case 124: if item.video { step(1) } else { go((index + 1) % items.count) }
        case 126: go((index - 1 + items.count) % items.count)
        case 125: go((index + 1) % items.count)
        default:
            if k == "m" { toggleSound() } else if k == "z" { nextZoom() } else { return false }
        }
        return true
    }

    // MARK: Lage im Fenster

    /// Alle Fassungen auf die Bildgröße der größten bringen, Mitte auf Mitte: gleiche Stelle im Bild, auch bei 720p gegen 1080p
    var largest: CGSize { items.compactMap { sizes[$0.id] }.max { $0.width * $0.height < $1.width * $1.height } ?? .zero }

    func scale(_ area: CGSize, _ backing: CGFloat) -> CGFloat {
        let ref = largest
        guard ref.width > 0 else { return 1 }
        return zoom == .fit ? min(area.width / ref.width, area.height / ref.height) : CGFloat(zoom.rawValue) / backing
    }

    /// Stelle im Bild (0 bis 1), die in der Mitte des Fensters liegt
    var middle: CGPoint { zoom == .fit ? CGPoint(x: 0.5, y: 0.5) : center }

    func frame(_ id: String, _ area: CGSize, _ backing: CGFloat) -> CGRect? {
        let ref = largest
        guard let s = sizes[id], ref.width > 0, s.width > 0 else { return nil }
        let k = scale(area, backing), f = min(ref.width / s.width, ref.height / s.height) * k, mid = middle
        func snap(_ v: CGFloat) -> CGFloat { (v * backing).rounded() / backing }
        let w = s.width * f, h = s.height * f
        let x = area.width / 2 - mid.x * ref.width * k + (ref.width * k - w) / 2
        let top = area.height / 2 - mid.y * ref.height * k + (ref.height * k - h) / 2
        return CGRect(x: snap(x), y: snap(area.height - top - h), width: w, height: h)  // Ursprung unten links
    }
}

/// Die Ebenen übereinander, als Core-Animation-Ebenen: So bleibt die alte Fassung stehen, bis die neue da ist
final class CompareCanvas: NSView {
    private let m: CompareModel
    private var layers: [String: CALayer] = [:]
    private var before: String?
    private var drag: (at: NSPoint, center: CGPoint, moved: Bool)?
    private var wheel: CGFloat = 0

    init(_ m: CompareModel) {
        self.m = m
        super.init(frame: .zero)
        wantsLayer = true
        layer?.backgroundColor = NSColor.black.cgColor
        layer?.masksToBounds = true
        m.canvas = self
    }

    required init?(coder: NSCoder) { nil }

    override func layout() {
        super.layout()
        place()
    }

    private var backing: CGFloat { window?.backingScaleFactor ?? 2 }

    func place() {
        guard bounds.width > 1, let host = layer else { return }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        let top = m.items[m.shown].id
        for item in m.items {
            guard let r = m.frame(item.id, bounds.size, backing) else { continue }
            let l = layers[item.id] ?? make(item)
            if l.superlayer == nil { host.addSublayer(l) }
            l.frame = r
            l.zPosition = item.id == top ? 2 : item.id == before ? 1 : 0
            l.isHidden = item.id != top && item.id != before
        }
        CATransaction.commit()
        if before != top {
            let old = before
            before = top
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak self] in
                guard let self, let old, old != self.before else { return }
                self.layers[old]?.isHidden = true
            }
        }
    }

    private func make(_ item: CompareItem) -> CALayer {
        let l: CALayer
        if let p = m.players[item.id] {
            let v = AVPlayerLayer(player: p)
            v.videoGravity = .resize
            l = v
        } else {
            l = CALayer()
            l.contents = m.images[item.id]
            l.contentsGravity = .resize
            l.minificationFilter = .trilinear
        }
        layers[item.id] = l
        return l
    }

    // MARK: Klick vergrößert an der Stelle bzw. passt wieder ein, Ziehen verschiebt, das Mausrad wechselt die Stufe

    override var acceptsFirstResponder: Bool { true }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }

    private func spot(_ e: NSEvent) -> CGPoint {
        let p = convert(e.locationInWindow, from: nil), k = m.scale(bounds.size, backing), ref = m.largest, mid = m.middle
        guard ref.width > 0 else { return mid }
        func unit(_ v: CGFloat) -> CGFloat { max(0, min(1, v)) }
        return CGPoint(x: unit(mid.x + (p.x - bounds.midX) / (ref.width * k)), y: unit(mid.y + (bounds.midY - p.y) / (ref.height * k)))
    }

    override func mouseDown(with e: NSEvent) { drag = (e.locationInWindow, m.center, false) }

    override func mouseDragged(with e: NSEvent) {
        guard let d = drag else { return }
        let dx = e.locationInWindow.x - d.at.x, dy = e.locationInWindow.y - d.at.y
        if abs(dx) + abs(dy) > 4 { drag?.moved = true }
        if drag?.moved == true { pan(d.center, dx, dy) }
    }

    override func mouseUp(with e: NSEvent) {
        defer { drag = nil }
        guard let d = drag, !d.moved else { return }
        if m.zoom == .fit {
            m.center = spot(e)
            m.zoom = .one
        } else {
            m.zoom = .fit
        }
        place()
    }

    private func pan(_ from: CGPoint, _ dx: CGFloat, _ dy: CGFloat) {
        guard m.zoom != .fit else { return }
        let k = m.scale(bounds.size, backing), ref = m.largest
        m.center = CGPoint(x: max(0, min(1, from.x - dx / (ref.width * k))), y: max(0, min(1, from.y + dy / (ref.height * k))))
        place()
    }

    /// Mausrad: eine Stufe größer oder kleiner. Trackpad: zwei Finger verschieben das vergrößerte Bild, Spreizen wechselt die Stufe
    override func scrollWheel(with e: NSEvent) {
        if e.hasPreciseScrollingDeltas { pan(m.center, e.scrollingDeltaX, -e.scrollingDeltaY) } else if e.scrollingDeltaY != 0 { zoom(e.scrollingDeltaY > 0 ? 1 : -1, e) }
    }

    override func magnify(with e: NSEvent) {
        if e.phase == .began { wheel = 0 }
        wheel += e.magnification
        guard abs(wheel) > 0.18 else { return }
        zoom(wheel > 0 ? 1 : -1, e)
        wheel = 0
    }

    private func zoom(_ d: Int, _ e: NSEvent) {
        guard let next = CompareModel.Zoom(rawValue: m.zoom.rawValue + d) else { return }
        if m.zoom == .fit { m.center = spot(e) }
        m.zoom = next
        place()
    }
}

private struct CompareSurface: NSViewRepresentable {
    @ObservedObject var m: CompareModel
    func makeNSView(context: Context) -> CompareCanvas { CompareCanvas(m) }
    func updateNSView(_ v: CompareCanvas, context: Context) { v.place() }
}

/// Fassungen eines Bildes oder Videos übereinander: umschalten mit den Zifferntasten, an derselben Stelle in voller Auflösung, Videos
/// im gleichen Moment. Es spielt immer nur die sichtbare.
struct CompareView: View {
    @StateObject private var m: CompareModel
    @ObservedObject private var studio = StudioModel.shared

    init(comparison: StageDesk.Comparison) { _m = StateObject(wrappedValue: CompareModel(comparison)) }

    var body: some View {
        let chosen = m.c.chosen()
        VStack(spacing: 0) {
            HStack(spacing: 8) {
                if !m.c.title.isEmpty { Text(m.c.title).font(.headline).lineLimit(1).truncationMode(.tail).frame(maxWidth: 260, alignment: .leading) }
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 6) { ForEach(Array(m.items.enumerated()), id: \.element.id) { i, item in tab(i, item, chosen) } }.padding(2)
                }
                Button(t("Schließen (Esc)", "Close (Esc)")) { StageDesk.shared.close() }.fixedSize()
            }
            .padding(.horizontal, 12).padding(.vertical, 8)
            CompareSurface(m: m).overlay(alignment: .bottomLeading) { caption }
            HStack(spacing: 8) {
                if m.item.video { transport }
                zoomButtons
                Text(t("Zifferntasten schalten um, Klick vergrößert die Stelle", "Number keys switch, a click enlarges the spot"))
                    .font(.caption).foregroundStyle(.secondary).lineLimit(1).layoutPriority(-1)
                if !m.item.video { Spacer() }
                if m.c.choose != nil {
                    Button(chosen.contains(m.item.id) ? t("✓ Gewählt", "✓ Chosen") : m.c.chooseLabel) { m.choose() }
                        .buttonStyle(.borderedProminent).tint(.green).disabled(m.item.fixed).fixedSize()
                        .help(m.item.fixed ? t("Nur zum Vergleich", "For comparison only") : t("Eingabetaste", "Enter"))
                }
            }
            .padding(.horizontal, 12).padding(.vertical, 8)
        }
        .background(Color(white: 0.11).contentShape(Rectangle()).onTapGesture {})
        .environment(\.colorScheme, .dark)
        .modifier(StageKeys { m.key($0) })
        .onAppear { m.start() }
        .onDisappear { m.stop() }
    }

    private func tab(_ i: Int, _ item: CompareItem, _ chosen: [String]) -> some View {
        Button { m.go(i) } label: {
            HStack(spacing: 5) {
                if i < 10 {
                    Text(verbatim: "\((i + 1) % 10)").font(.caption2.monospaced()).padding(.horizontal, 4).padding(.vertical, 1)
                        .overlay(RoundedRectangle(cornerRadius: 3).stroke(Color.secondary.opacity(0.6)))
                }
                Text(verbatim: item.label + (chosen.contains(item.id) ? " ✓" : "")).lineLimit(1)
            }
            .padding(.horizontal, 8).padding(.vertical, 4)
            .overlay(RoundedRectangle(cornerRadius: 6).stroke(i == m.index ? Color.green : Color.secondary.opacity(0.35), lineWidth: i == m.index ? 1.5 : 1))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain).help(item.note)
    }

    private var caption: some View {
        HStack(spacing: 8) {
            Text(verbatim: m.item.label).font(.callout.weight(.semibold))
            if !m.item.note.isEmpty { Text(verbatim: m.item.note).font(.caption).foregroundStyle(.secondary) }
            if m.failed.contains(m.item.id) {
                Text(t("Die Datei lässt sich nicht öffnen.", "The file cannot be opened.")).font(.caption).foregroundStyle(.orange)
            } else if m.loading {
                Text(t("lädt …", "loading …")).font(.caption).foregroundStyle(.secondary)
            }
        }
        .padding(.horizontal, 10).padding(.vertical, 5)
        .background(Color.black.opacity(0.65), in: RoundedRectangle(cornerRadius: 6)).padding(10)
        .allowsHitTesting(false)
    }

    @ViewBuilder private var transport: some View {
        Button(m.playing ? t("Pause", "Pause") : t("Abspielen", "Play")) { m.play(!m.playing) }.fixedSize().help(t("Leertaste", "Space"))
        Button("◂") { m.step(-1) }.help(t("Ein Bild zurück (Pfeil links)", "One frame back (left arrow)"))
        Button("▸") { m.step(1) }.help(t("Ein Bild weiter (Pfeil rechts)", "One frame forward (right arrow)"))
        Slider(value: Binding(get: { min(m.now, m.length) }, set: { m.seek($0) }), in: 0...max(0.01, m.length)).controlSize(.small).frame(minWidth: 120)
        Text(verbatim: FlowFormat.num(m.now, 2) + " s").font(.caption.monospacedDigit()).frame(width: 52, alignment: .trailing)
        Button(m.sound ? t("Ton an", "Sound on") : t("Ton aus", "Sound off")) { m.toggleSound() }.fixedSize().help(t("Taste M", "Key M"))
    }

    private var zoomButtons: some View {
        HStack(spacing: 4) {
            ForEach(CompareModel.Zoom.allCases, id: \.rawValue) { z in
                Button { m.zoom = z } label: {
                    Text(z == .fit ? t("Einpassen", "Fit") : "\(z.rawValue * 100) %").font(.callout).padding(.horizontal, 7).padding(.vertical, 3)
                        .overlay(RoundedRectangle(cornerRadius: 5).stroke(m.zoom == z ? Color.green : Color.secondary.opacity(0.35), lineWidth: m.zoom == z ? 1.5 : 1))
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .help(z == .fit ? t("Ganz sichtbar (Taste Z wechselt)", "Fit to the window (key Z cycles)")
                      : z == .one ? t("Ein Bildpunkt je Bildschirmpunkt der größten Fassung; ziehen verschiebt", "One picture pixel per screen pixel of the largest version; drag to move")
                      : t("Doppelt so groß wie 100 %; ziehen verschiebt", "Twice the size of 100 %; drag to move"))
            }
        }
        .fixedSize()
    }
}
