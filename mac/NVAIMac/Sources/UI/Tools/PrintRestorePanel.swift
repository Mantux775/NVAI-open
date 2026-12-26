import AVFoundation
import SwiftUI

/// Einzelne Bilder eines Videos, genau getroffen. Kommen neue Wünsche schneller, als Bilder gelesen werden, zählt der letzte
@MainActor
final class FrameReader: ObservableObject {
    @Published private(set) var image: CGImage?
    private var generator: AVAssetImageGenerator?
    private var url: URL?
    private var wanted = 0.0
    private var shown = -1.0
    private var reading = false

    func open(_ url: URL) {
        guard url != self.url else { return }
        let g = AVAssetImageGenerator(asset: AVURLAsset(url: url))
        g.appliesPreferredTrackTransform = true
        g.requestedTimeToleranceBefore = .zero
        g.requestedTimeToleranceAfter = .zero
        (self.url, generator, image, shown) = (url, g, nil, -1)
    }

    func show(_ seconds: Double) {
        wanted = max(0, seconds)
        guard !reading else { return }
        reading = true
        Task {
            while let g = generator, wanted != shown {
                let at = wanted, file = url
                let got = try? await g.image(at: CMTime(seconds: at, preferredTimescale: 90_000)).image
                guard file == url else { continue }
                if let got { image = got }
                shown = at
            }
            reading = false
        }
    }
}

/// Auf einem Bild ein Rechteck aufziehen: Anteile am Bild, Ursprung oben links. `rects` liegen schon da
struct RectDrag: View {
    let rects: [CGRect]
    var color = Color.green
    /// kleiner ist ein Klick ohne Ziehen
    var least = 0.02
    let done: (CGRect) -> Void
    @State private var drag: CGRect?

    var body: some View {
        GeometryReader { g in
            ZStack(alignment: .topLeading) {
                Color.clear.contentShape(Rectangle())
                    .gesture(DragGesture(minimumDistance: 2)
                        .onChanged { drag = FillRects.share($0.startLocation, $0.location, g.size) }
                        .onEnded { v in
                            let r = FillRects.share(v.startLocation, v.location, g.size)
                            drag = nil
                            if r.width >= least, r.height >= least { done(r) }
                        })
                ForEach(rects.indices, id: \.self) { i in frame(rects[i], g.size) }
                if let drag { frame(drag, g.size) }
            }
        }
    }

    private func frame(_ r: CGRect, _ s: CGSize) -> some View {
        Rectangle().fill(color.opacity(0.18)).overlay(Rectangle().strokeBorder(color, lineWidth: 2)).allowsHitTesting(false)
            .frame(width: max(1, r.width * s.width), height: max(1, r.height * s.height))
            .offset(x: r.minX * s.width, y: r.minY * s.height)
    }
}

/// Das Etikett auf der Vorlage als Rechteck aufziehen; beim Loslassen wird daraus eine Maske
struct LabelRect: View {
    let reference: AssetRecord
    let mask: String?
    let folder: String?
    let set: (String?) -> Void
    static let maskName = "label_mask.png"
    @State private var shown: CGRect?
    @State private var busy = false
    @State private var problem = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            AssetThumbnail(asset: reference, maxSide: 1100)
                .overlay { RectDrag(rects: mask == nil && !busy ? [] : [shown].compactMap { $0 }, least: 0.03) { r in Task { await finish(r) } } }
                .clipShape(RoundedRectangle(cornerRadius: 6))
                .frame(maxWidth: 460, maxHeight: 320, alignment: .leading)
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Text(busy ? t("Maske wird angelegt …", "Creating the mask …")
                     : mask != nil ? t("Etikett markiert: nur dort wird der Druck ersetzt.", "Label marked: the print is replaced only there.")
                     : t("Bei einem Foto: ein Rechteck um allen Druck des Etiketts ziehen. Ein Packshot auf schlichtem Grund geht ohne.",
                         "For a photo: drag a rectangle around all the print on the label. A packshot on a plain background works without."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 0)
                if mask != nil, !busy {
                    Button(t("Markierung entfernen", "Remove the mark")) {
                        shown = nil
                        set(nil)
                    }
                    .controlSize(.small).fixedSize()
                }
            }
            if !problem.isEmpty { Text(problem).font(.caption).foregroundStyle(.orange) }
        }
        // Eine Maske vom letzten Mal: wo das Etikett liegt, steht in ihr
        .task(id: mask) { shown = mask.flatMap { AssetSnapshot.shared.get($0) }.flatMap { FillRects.bounds(AssetStore.shared.fileURL($0.filename)) } ?? shown }
    }

    private func finish(_ r: CGRect) async {
        (shown, busy, problem) = (r, true, "")
        defer { busy = false }
        do {
            guard let size = ImageFiles.pixelSize(AssetStore.shared.fileURL(reference.filename)) else {
                throw APIError(500, t("Maske ließ sich nicht erzeugen.", "Could not create the mask."))
            }
            let made = try await AssetStore.shared.addUpload(data: FillRects.mask([r], width: size.width, height: size.height), originalName: Self.maskName)
            if let folder { await AssetStore.shared.tag([made.id], project: folder) }
            set(made.id)
        } catch {
            problem = (error as? LocalizedError)?.errorDescription ?? String(describing: error)
        }
    }
}

extension VideoTools.Shot.State {
    var color: Color {
        switch self {
        case .kept: return .gray
        case .found: return .green
        case .weak: return .orange
        case .miss: return .red
        }
    }
}

/// Leiste über dem Video: je Einstellung des letzten Laufs ein Abschnitt; ein Klick springt in ihre Mitte
private struct ShotStrip: View {
    let shots: [VideoTools.Shot]
    let boxes: [Int: [Int]]
    let frame: Int
    let seek: (Int) -> Void

    private func help(_ s: VideoTools.Shot, _ i: Int) -> String {
        let found = t("gefunden in \(s.found) von \(s.b - s.a) Bildern", "found in \(s.found) of \(s.b - s.a) frames")
            + (s.fit.map { t(", Passung \(FlowFormat.num($0, 2))", ", fit \(FlowFormat.num($0, 2))") } ?? "")
        let label: String
        switch s.state {
        case .kept: label = t("unverändert: der Clip zeichnet den Druck schon richtig", "left as it is: the clip already draws the print right")
        case .found: label = found
        case .weak: label = t("unsicher, \(found)", "unsure, \(found)")
        case .miss: label = t("nicht gefunden: hier einen Suchbereich ziehen", "not found: drag a search box here")
        }
        return t("Einstellung \(i + 1) (Bild \(s.a)–\(s.b - 1)): \(label)", "Shot \(i + 1) (frames \(s.a)–\(s.b - 1)): \(label)")
    }

    var body: some View {
        GeometryReader { g in
            let all = Double(max(1, shots.reduce(0) { $0 + $1.b - $1.a })), room = Double(g.size.width) - Double(shots.count - 1) * 2
            HStack(spacing: 2) {
                ForEach(Array(shots.enumerated()), id: \.element.id) { i, s in
                    Button { seek(s.middle) } label: {
                        Text(verbatim: "\(i + 1)").font(.caption2.weight(.semibold)).foregroundStyle(.white)
                            .frame(width: max(8, room * Double(s.b - s.a) / all), height: 20)
                            .background(s.state.color.opacity(0.75))
                            .overlay(alignment: .bottom) { if boxes.keys.contains(where: s.holds) { Rectangle().fill(Color.cyan).frame(height: 3) } }
                            .overlay { if s.holds(frame) { Rectangle().strokeBorder(Color.white, lineWidth: 2) } }
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain).help(help(s, i)).accessibilityLabel(help(s, i))
                }
            }
            .clipShape(RoundedRectangle(cornerRadius: 4))
        }
        .frame(height: 20)
        .accessibilityElement(children: .contain).accessibilityLabel(t("Einstellungen", "Shots"))
    }
}

/// Suchbereiche je Einstellung: ein Bild des Videos wählen und ein grobes Rechteck um das Produkt ziehen. In der schmalen Spalte
/// ist das Produkt klein, darum „Groß ziehen“
struct SearchBoxes: View {
    let video: AssetRecord
    let clip: VideoTools.Clip
    let shots: [VideoTools.Shot]
    let boxes: [Int: [Int]]
    let set: ([Int: [Int]]) -> Void
    @StateObject private var reader = FrameReader()
    @State private var frame = 0
    @State private var large = false

    private var total: Int { max(1, clip.frames) }
    private var hint: String {
        t("Ein Bild der Einstellung wählen und ein grobes Rechteck um das Produkt ziehen, höchstens etwa sechsmal so groß wie das Etikett. Eines je Einstellung.",
          "Pick a frame of the shot and drag a rough rectangle around the product, at most about six times the size of the label. One per shot.")
    }

    private func seek(_ f: Int) {
        frame = min(total - 1, max(0, f))
        reader.show((Double(frame) + 0.5) / max(1, clip.fps))
    }

    private func shot(_ f: Int) -> VideoTools.Shot? { shots.first { $0.holds(f) } }

    /// der Suchbereich dieses Bildes, bei bekannten Einstellungen der dieser Einstellung
    private var visible: [CGRect] {
        guard clip.width > 0, clip.height > 0 else { return [] }
        let now = shot(frame)
        return boxes.filter { f, _ in f == frame || (now != nil && shot(f) == now) }.map { _, b in
            CGRect(x: Double(b[0]) / Double(clip.width), y: Double(b[1]) / Double(clip.height),
                   width: Double(b[2] - b[0]) / Double(clip.width), height: Double(b[3] - b[1]) / Double(clip.height))
        }
    }

    private func finish(_ r: CGRect) {
        guard clip.width > 0, clip.height > 0 else { return }
        // ein Suchbereich je Einstellung: einer in derselben wird ersetzt
        let now = shot(frame)
        var next = boxes.filter { f, _ in now.map { !$0.holds(f) } ?? true }
        let w = Double(clip.width), h = Double(clip.height)
        next[frame] = [r.minX * w, r.minY * h, r.maxX * w, r.maxY * h].map { Int($0.rounded()) }
        set(next)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            if large {
                Text(t("Wird in der großen Ansicht bearbeitet …", "Being edited in the large view …")).font(.caption).foregroundStyle(.secondary)
            } else {
                editor
                Button("⤢ " + t("Groß ziehen", "Draw large")) { large = true }.controlSize(.small)
                    .help(t("Video groß zeigen: kleine Produkte lassen sich so genauer umrahmen", "Show the video large: small products are easier to frame"))
            }
        }
        .task(id: "\(video.id) \(clip.frames)") {
            reader.open(AssetStore.shared.fileURL(video.filename))
            // erster Halt: die erste Einstellung ohne Fund und ohne Suchbereich, dann die erste unsichere, sonst der Anfang
            let stop = shots.first { $0.state == .miss && !$0.box } ?? shots.first { $0.state == .weak && !$0.box }
            seek(stop?.middle ?? frame)
        }
        .sheet(isPresented: $large) { sheet }
    }

    private var sheet: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .firstTextBaseline, spacing: 12) {
                Text(t("Suchbereiche ziehen", "Draw search boxes")).font(.headline).fixedSize()
                Text(hint).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 0)
                Button(t("Fertig", "Done")) { large = false }.keyboardShortcut(.defaultAction).fixedSize()
            }
            ScrollView { editor.padding(1) }
        }
        .padding(16).frame(width: 1120, height: 800).solidSheet()
        .onExitCommand { large = false }
    }

    private var editor: some View {
        VStack(alignment: .leading, spacing: 6) {
            if shots.count > 1 { ShotStrip(shots: shots, boxes: boxes, frame: frame, seek: seek) }
            picture.overlay { RectDrag(rects: visible, color: .cyan, done: finish) }
                .clipShape(RoundedRectangle(cornerRadius: 6))
                .frame(maxWidth: large ? .infinity : 460, maxHeight: large ? 560 : 300, alignment: large ? .center : .leading)
            HStack(alignment: .bottom, spacing: 6) {
                Button { seek(frame - 1) } label: { Image(systemName: "chevron.left") }.disabled(frame <= 0).help(t("Ein Bild zurück", "One frame back"))
                NumSlider(label: t("Bild im Video", "Frame in the video"), value: Double(frame), range: 0...Double(max(1, total - 1)), step: 1, digits: 0, live: true) { seek(Int($0.rounded())) }
                Button { seek(frame + 1) } label: { Image(systemName: "chevron.right") }.disabled(frame >= total - 1).help(t("Ein Bild weiter", "One frame on"))
            }
            if boxes.isEmpty {
                Text(t("Kein Suchbereich: die Suche läuft im ganzen Bild. ", "No search box: the search covers the whole frame. ") + (large ? "" : hint))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            } else {
                ForEach(boxes.keys.sorted(), id: \.self) { f in row(f) }
            }
        }
    }

    @ViewBuilder private var picture: some View {
        if let image = reader.image {
            Image(decorative: image, scale: 1).resizable().aspectRatio(contentMode: .fit)
        } else {
            Rectangle().fill(.quaternary).aspectRatio(clip.height > 0 ? CGFloat(clip.width) / CGFloat(clip.height) : 16 / 9, contentMode: .fit)
        }
    }

    private func row(_ f: Int) -> some View {
        HStack(spacing: 8) {
            Button(t("Bild \(f) (\(FlowFormat.num(Double(f) / max(1, clip.fps), 2)) s)", "Frame \(f) (\(FlowFormat.num(Double(f) / max(1, clip.fps), 2)) s)")) { seek(f) }
                .buttonStyle(.link).help(t("Zu diesem Bild springen", "Go to this frame"))
            Text(verbatim: (boxes[f] ?? []).map(String.init).joined(separator: ", ")).foregroundStyle(.secondary).monospacedDigit()
            Button {
                var next = boxes
                next[f] = nil
                set(next)
            } label: { Image(systemName: "xmark") }
                .controlSize(.small).help(t("Suchbereich entfernen", "Remove the search box"))
        }
        .font(.caption)
    }
}

/// Stand des letzten Laufs: gefundene Einstellungen, wo ein Suchbereich fehlt, und das Video der Verfolgung
struct PrintResult: View {
    let info: VideoTools.PrintInfo
    let boxes: [Int: [Int]]

    private func range(_ s: VideoTools.Shot) -> String { "\(s.a)–\(s.b - 1)" }

    var body: some View {
        let shots = info.shots, missed = shots.filter { $0.state == .miss }, weak = shots.filter { $0.state == .weak && !$0.box }
        let kept = shots.filter(\.kept).count, open = VideoTools.missed(shots, boxes)
        VStack(alignment: .leading, spacing: 4) {
            Text((shots.isEmpty ? t("\(info.restored ?? 0) Bilder wiederhergestellt", "\(info.restored ?? 0) frames restored")
                  : t("Druck in \(shots.count - missed.count) von \(shots.count) Einstellungen gefunden", "Print found in \(shots.count - missed.count) of \(shots.count) shots"))
                 + (kept > 0 ? t(", \(kept) unverändert (das Video zeichnet ihn dort schon richtig)", ", \(kept) left as they are (the video already draws it right there)") : "") + ".")
                .fixedSize(horizontal: false, vertical: true)
            if !open.isEmpty {
                Text(t("Nicht gefunden in Bild \(open.map(range).joined(separator: ", ")): dort einen Suchbereich ziehen und neu rechnen.",
                       "Not found in frames \(open.map(range).joined(separator: ", ")): drag a search box there and run it again."))
                    .foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
            }
            if !weak.isEmpty {
                Text(t("Unsicher in Bild \(weak.map(range).joined(separator: ", ")): in der Verfolgung prüfen. Sitzt der Druck falsch, dort einen Suchbereich ziehen und neu rechnen.",
                       "Unsure in frames \(weak.map(range).joined(separator: ", ")): check the tracking. If the print sits in the wrong place, drag a search box there and run it again."))
                    .foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
            }
            if let track = info.track {
                Button(t("Verfolgung ansehen", "View tracking")) { NSWorkspace.shared.open(track) }.buttonStyle(.link)
            }
        }
        .font(.caption)
    }
}

private struct PrintTips: View {
    @State private var open = false

    private var tips: [String] {
        [t("Vorlage: dieselbe Produktseite, scharf und gerade von vorn. Ein Packshot auf schlichtem Grund geht ohne Markierung; bei einem Foto ein Rechteck um allen Druck ziehen.",
           "Reference: the same product side, sharp and straight on. A packshot on a plain background needs no mark; for a photo, drag a rectangle around all the print."),
         t("Erst ohne Suchbereich rechnen. Danach zeigt die Leiste über dem Video je Einstellung, ob der Druck gefunden wurde; nur wo nicht (rot), ein grobes Rechteck um das Produkt ziehen und neu rechnen.",
           "Run it without a search box first. Afterwards the bar above the video shows per shot whether the print was found; only where it was not (red), drag a rough rectangle around the product and run it again."),
         t("Kleine Produkte neben einem Gesicht findet die Suche am sichersten, wenn dasselbe Produkt in einer anderen Einstellung groß zu sehen ist: Dann sucht sie es so, wie das Video es zeichnet. Ohne eine solche Einstellung gleich einen Suchbereich ziehen.",
           "Small products next to a face are found most reliably when the same product is seen large in another shot: the search then looks for it the way the video draws it. Without such a shot, draw a search box right away."),
         t("Dreht sich das Etikett um mehr als etwa 30°, braucht diese Seite eine eigene Vorlage. Nahaufnahmen, in denen das Video den Druck schon richtig zeichnet, bleiben unverändert.",
           "If the label turns by more than about 30°, that side needs its own reference. Close-ups in which the video already draws the print right stay as they are."),
         t("„Verfolgung ansehen“ zeigt grün, wo der Druck sitzt, orange, wo es unsicher war, hellblau die Suchbereiche.",
           "\"View tracking\" shows in green where the print sits, in orange where it was unsure, in light blue the search boxes.")]
    }

    var body: some View {
        DisclosureGroup(t("Tipps für das beste Ergebnis", "Tips for the best result"), isExpanded: $open) {
            VStack(alignment: .leading, spacing: 5) {
                ForEach(tips, id: \.self) { x in
                    HStack(alignment: .firstTextBaseline, spacing: 6) {
                        Text(verbatim: "•")
                        Text(x).fixedSize(horizontal: false, vertical: true)
                    }
                }
            }
            .font(.caption).foregroundStyle(.secondary).padding(.top, 4)
        }
        .font(.callout)
    }
}

/// „Druck wiederherstellen“ (wie components/PrintRestore.tsx unter Windows): Vorlage, Etikett, Suchbereiche, Art und Schärfe.
/// `slot` wählt die Vorlage; Änderungen gehen sofort hinaus
struct PrintRestorePanel<Slot: View>: View {
    @ObservedObject private var center = RemoteCenter.shared
    /// das Video, wie es der Nutzer sieht (vielleicht schon einmal wiederhergestellt)
    let asset: AssetRecord
    let form: VideoTools.Print
    /// Stand des letzten Laufs, auch wenn gerade das Original gewählt ist
    let info: VideoTools.PrintInfo?
    let folder: String?
    let busy: Bool
    let change: (VideoTools.Print) -> Void
    let run: () -> Void
    @ViewBuilder let slot: Slot
    @State private var clip = VideoTools.Clip()
    @State private var boxesOpen = false

    private func edit(_ body: (inout VideoTools.Print) -> Void) {
        var next = form
        body(&next)
        change(next)
    }

    var body: some View {
        let source = VideoTools.original(asset), place = VideoTools.place()
        let reference = form.reference.flatMap { AssetSnapshot.shared.get($0) }
        VStack(alignment: .leading, spacing: 8) {
            slot
            if let reference {
                LabelRect(reference: reference, mask: form.mask, folder: folder) { id in edit { $0.mask = id } }.id(reference.id)
            }
            if let info { PrintResult(info: info, boxes: form.boxes) }
            DisclosureGroup(isExpanded: $boxesOpen) {
                SearchBoxes(video: source, clip: clip, shots: info?.shots ?? [], boxes: form.boxes) { b in edit { $0.boxes = b } }
                    .padding(.top, 4).id(source.id)
            } label: {
                Text(t("Suchbereiche", "Search boxes") + (form.boxes.isEmpty ? t(" · keiner, die Suche läuft im ganzen Bild", " · none, the search covers the whole frame")
                                                          : t(" · \(form.boxes.count) gezogen", " · \(form.boxes.count) drawn")))
                    .font(.callout).lineLimit(1).truncationMode(.tail)
            }
            options
            PrintTips()
            if place == nil { NoServerNote(what: t("Produktdruck wiederherstellen", "Restoring a product print")) }
            HStack(alignment: .firstTextBaseline, spacing: 10) {
                Button("🏷️ " + t("Druck wiederherstellen", "Restore the print"), action: run)
                    .buttonStyle(.borderedProminent).tint(.green).disabled(busy || reference == nil || place == nil)
                Text(t("rund 1 min je 5 s Video in 720p, auf dem Prozessor des Servers", "about 1 min per 5 s of 720p video, on the server's processor"))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
        }
        .task(id: source.id) {
            clip = await VideoTools.clip(source)
            boxesOpen = !form.boxes.isEmpty || info?.shots.contains { $0.state == .miss } == true
        }
    }

    private var options: some View {
        FlowWrap(spacing: 14) {
            HStack(spacing: 6) {
                Text(t("Ersetzen", "Replace")).font(.caption).foregroundStyle(.secondary)
                Picker("", selection: Binding(get: { form.replace }, set: { v in edit { $0.replace = v } })) {
                    Text(t("Druckfläche (empfohlen)", "Print area (recommended)")).tag("label")
                    Text(t("nur der Druck", "print only")).tag("print only")
                    Text(t("ganze markierte Fläche", "whole marked area")).tag("whole area")
                }
                .labelsHidden().fixedSize()
                .help(t("Druckfläche: die ganze Fläche mit Druck einmal je Einstellung, ohne Schimmern und Kanten. Nur der Druck: Flicken um die Buchstaben (ältere Art). Ganze Fläche: alles Markierte.",
                        "Print area: the whole printed area once per shot, without shimmer or edges. Print only: patches around the letters (the older way). Whole area: everything marked."))
            }
            HStack(spacing: 6) {
                Text(t("Schärfe", "Sharpness")).font(.caption).foregroundStyle(.secondary)
                Picker("", selection: Binding(get: { form.soften >= 0.75 ? 1.0 : form.soften >= 0.25 ? 0.5 : 0 }, set: { v in edit { $0.soften = v } })) {
                    Text(t("wie der Clip (empfohlen)", "like the clip (recommended)")).tag(1.0)
                    Text(t("etwas schärfer", "a little sharper")).tag(0.5)
                    Text(t("scharf", "sharp")).tag(0.0)
                }
                .labelsHidden().fixedSize()
                .help(t("Wie der Clip: der Druck so weich wie das Video ringsum, das wirkt echt. Schärfer fällt auf, wenn das Video weich ist.",
                        "Like the clip: the print as soft as the video around it, which looks real. Sharper stands out when the video is soft."))
            }
        }
    }
}
