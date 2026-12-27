import SwiftUI

/// Ausschnitt einer Szene aus „Fassung in anderem Format“ (wie Reframe in Inspector.tsx unter Windows): das abgenommene Bild mit dem
/// Rahmen darauf, ein Regler entlang der Schiebeachse, hier neu schneiden oder die Lage wieder selbst wählen lassen. Warnt, wenn am
/// Rand etwas angeschnitten ist.
struct StudioReframePanel: View {
    @ObservedObject var model: StudioModel
    let project: StudioProject
    let scene: StudioScene
    @State private var place: Double?
    @State private var busy = false
    @State private var error: String?

    private var info: JSONValue { scene.params["reframe"] ?? .null }
    private var center: Double { ((info["center"]?.doubleValue ?? 0.5) * 100).rounded() / 100 }
    private var at: Double { place ?? center }

    private struct Frame { let cols: Double, rows: Double, w: Double, h: Double, x: Bool
        var span: Double { max(0, x ? cols - w : rows - h) }
    }

    private var frame: Frame? {
        guard let box = info["box"]?.arrayValue?.compactMap(\.doubleValue), box.count == 4,
              let size = info["size"]?.arrayValue?.compactMap(\.doubleValue), size.count == 2, size[0] > 0, size[1] > 0 else { return nil }
        return Frame(cols: size[0], rows: size[1], w: box[2], h: box[3], x: info["axis"]?.stringValue != "y")
    }

    var body: some View {
        if let failed = info["error"]?.stringValue {
            warn(t("Ausschnitt nicht möglich: ", "Crop failed: ") + failed)
        } else if let source = info["source"]?.stringValue, let frame {
            VStack(alignment: .leading, spacing: 6) {
                Text(t("Ausschnitt aus dem abgenommenen Bild", "Crop of the approved picture")).font(.caption).foregroundStyle(.secondary)
                if let asset = AssetSnapshot.shared.get(source) { picture(asset, frame) }
                if frame.span > 0 {
                    NumSlider(label: t("Lage des Ausschnitts", "Position of the crop"), value: at, range: 0...1, step: 0.01, reset: center, factor: 100,
                              unit: " %", live: true) { place = $0 }
                }
                HStack(spacing: 6) {
                    Button(busy ? t("Schneidet …", "Cutting …") : t("Hier neu schneiden", "Cut here")) { cut(at) }
                        .disabled(busy || frame.span <= 0)
                        .help(t("Schneidet an dieser Stelle neu, schärft mit SeedVR2 und setzt das Ergebnis als Startbild ein",
                                "Cuts again at this place, sharpens with SeedVR2 and sets the result as the start image"))
                    Button(t("Automatisch", "Automatic")) { cut(nil) }
                        .disabled(busy)
                        .help(t("Lage wieder selbst wählen lassen (Gesichter, sonst die Stelle mit den meisten Details)",
                                "Let the Studio choose the place again (faces, otherwise the spot with the most detail)"))
                }
                .controlSize(.small)
                if let plain = info["unsharp"]?.stringValue ?? info["end"]?["unsharp"]?.stringValue {
                    warn(plain)
                } else if StudioReframe.isOpen(scene) {
                    Text(t("Wird mit SeedVR2 geschärft …", "Being sharpened with SeedVR2 …")).font(.caption).foregroundStyle(.secondary)
                }
                let own = StudioReframe.Cut(info["cut"]), end = StudioReframe.Cut(info["end"]?["cut"])
                if own.start || own.end {
                    warn(t("Am Rand des Ausschnitts liegt viel Bild: Prüfe, ob das Motiv ganz drin ist. Angeschnittenes erfindet das Videomodell, sobald es ins Bild kommt.",
                           "A lot of picture sits on the edge of the crop: check that the subject is whole. The video model invents what is cut off as soon as it moves in."))
                }
                if own.facesOutside {
                    warn(t("Kein Gesicht liegt ganz im Ausschnitt: den Rahmen auf die Person schieben.", "No face is whole in the crop: move the frame onto the person."))
                }
                if end.any {
                    warn(t("Am Rand des Endbilds liegt viel Bild: Prüfe, ob dort jemand nur halb zu sehen ist.",
                           "A lot of picture sits on the edge of the end image: check that nobody is only half in it."))
                }
                if let error { warn(error) }
            }
            .padding(8)
            .background(Color.secondary.opacity(0.07), in: RoundedRectangle(cornerRadius: 7))
            .onChange(of: scene.id) { _, _ in (place, error) = (nil, nil) }
            .onChange(of: info["token"]?.stringValue) { _, _ in place = nil }
        }
    }

    private func warn(_ text: String) -> some View {
        Text(text).font(.caption).foregroundStyle(.orange).textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
    }

    private func picture(_ asset: AssetRecord, _ f: Frame) -> some View {
        AssetThumbnail(asset: asset, maxSide: 640)
            .aspectRatio(f.cols / f.rows, contentMode: .fit)
            .overlay {
                GeometryReader { g in
                    let start = (at * f.span).rounded()
                    let rect = CGRect(x: f.x ? start / f.cols * g.size.width : 0, y: f.x ? 0 : start / f.rows * g.size.height,
                                      width: f.x ? f.w / f.cols * g.size.width : g.size.width, height: f.x ? g.size.height : f.h / f.rows * g.size.height)
                    Path { p in
                        p.addRect(CGRect(origin: .zero, size: g.size))
                        p.addRect(rect)
                    }
                    .fill(Color.black.opacity(0.55), style: FillStyle(eoFill: true))
                    Rectangle().strokeBorder(Color.green, lineWidth: 2).frame(width: rect.width, height: rect.height).offset(x: rect.minX, y: rect.minY)
                }
                .allowsHitTesting(false)
            }
            .frame(maxWidth: .infinity, maxHeight: 220)
    }

    private func cut(_ center: Double?) {
        (busy, error) = (true, nil)
        Task {
            do { _ = try await StudioReframe.again(model.store, project.id, scene: scene.id, center: center) } catch { self.error = error.localizedDescription }
            busy = false
            model.watchJobs()  // der Stand kommt über den Speicher, die Schärfung verfolgt das Studio
        }
    }
}
