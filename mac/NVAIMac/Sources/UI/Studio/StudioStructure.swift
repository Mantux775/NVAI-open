import SwiftUI

/// Was eine Vorlage vorgibt (ControlNet), wie in components/Structure.tsx: Ein Bild gibt Haltung, Umrisse oder Tiefe vor, der Prompt
/// den Inhalt
enum StructureMode: String, CaseIterable, Identifiable {
    case canny, pose, sketch, none
    var id: String { rawValue }

    /// Vorwahl je Art, wie `workflows.structure_strength` (Skizzen wirken mit 80 % flach)
    var strength: Double { self == .sketch ? 0.5 : 0.8 }

    var label: String {
        switch self {
        case .canny: return t("Umrisse", "Outlines")
        case .pose: return t("Haltung", "Pose")
        case .sketch: return t("Skizze", "Sketch")
        case .none: return t("Fertige Vorlage", "Finished template")
        }
    }

    var hint: String {
        switch self {
        case .canny: return t("Foto oder Zeichnung: Das neue Bild folgt den Kanten, also Form, Lage und Größe. Für Fahrzeuge, Gebäude und Gegenstände.",
                              "Photo or drawing: the new picture follows the edges, that is shape, position and size. For vehicles, buildings and objects.")
        case .pose: return t("Foto mit Personen: Nur ihre Haltung zählt, samt Händen und Blickrichtung. Kleidung, Gesicht und Ort kommen aus dem Prompt.",
                             "Photo with people: only their pose counts, including hands and the way they look. Clothes, face and place come from the prompt.")
        case .sketch: return t("Deine eigene Skizze: dunkle Striche auf hellem Grund, grob genügt. Mit 50 % steht alles, wo du es gezeichnet hast. Mehr folgt jedem Strich, wirkt aber flach.",
                               "Your own sketch: dark strokes on a light background, rough is enough. At 50 % everything is where you drew it. More follows every stroke, but looks flat.")
        case .none: return t("Schon vorbereitet, etwa in Blender: Tiefenkarte (nah = hell), weiße Linien auf Schwarz, Strichfiguren oder ein Graubild.",
                             "Already prepared, for example in Blender: depth map (near = bright), white lines on black, stick figures or a grey picture.")
        }
    }
}

/// Art der Vorlage und wie streng sie gilt
struct StructureFields: View {
    let mode: StructureMode
    let strength: Double
    let onMode: (StructureMode) -> Void
    let onStrength: (Double) -> Void

    var body: some View {
        FlowWrap(spacing: 6) {
            ForEach(StructureMode.allCases) { m in FlowToggle(label: m.label, on: mode == m, help: m.hint) { if mode != m { onMode(m) } } }
        }
        Text(mode.hint).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        NumSlider(label: t("Wie streng", "How strict"), value: strength, range: 0.3...1, step: 0.05, reset: mode.strength, factor: 100, unit: " %",
                  hard: 0.3...1.5, live: true, onChange: onStrength)
            .help(t("Vorgewählt ist der gemessene Wert für diese Art von Vorlage; weniger lässt dem Modell mehr Freiheit",
                    "The measured value for this kind of template is preselected; less gives the model more freedom"))
    }
}

/// Bildmodell und Zusatz für einen Aufbau nach Vorlage. Auf dem Mac selbst gibt es dafür keins, auf einer Remote-GPU Qwen-Image-2512.
struct StructureSetup {
    let model: FlowModel
    let net: FlowModel?
    /// SDPose für „Haltung“ liegt bereit
    let pose: Bool

    var seat: StudioRemote.Seat? {
        model.remote.map { StudioRemote.Seat(server: $0.id, name: $0.name, model: model.id, installed: model.installed) }
    }

    /// Das Modell der Szene, wenn es Vorlagen nimmt, sonst das empfohlene (wie `studio.structure_model`)
    static func find(chosen: String? = nil) -> StructureSetup? {
        guard let server = RemoteStore.shared.active, server.usable else { return nil }
        let rows = RemoteCatalog.shared.all(server.id).filter { x in
            x["kind"]?.stringValue == "image" && x["features"]?["controlnet"]?.objectValue != nil && x["usable"]?.boolValue != false
        }
        func id(_ x: JSONValue) -> String { x["id"]?.stringValue ?? "" }
        func here(_ x: JSONValue) -> Bool { x["installed"]?.boolValue == true }
        let able = rows.filter { !id($0).hasSuffix("-lightning") }, best = { (x: JSONValue) in x["recommended"]?.boolValue == true }
        guard let row = rows.first(where: { id($0) == chosen && here($0) }) ?? able.first(where: { here($0) && best($0) }) ?? able.first(where: here)
            ?? able.first(where: best) ?? able.first, let model = flow(server, id(row)) else { return nil }
        let net = row["features"]?["controlnet"]
        return StructureSetup(model: model, net: net?["model_id"]?.stringValue.flatMap { flow(server, $0) }, pose: net?.truthy("pose") ?? false)
    }

    private static func flow(_ server: RemoteServer, _ id: String) -> FlowModel? {
        guard let m = RemoteKit.shared?.model(id) else { return nil }
        return StudioRemote.flowModel(StudioRemote.Seat(server: server.id, name: server.name, model: id, installed: RemoteModels.shared.installed(m, on: server.id)))
    }
}

/// „Aufbau nach Vorlage“ an einer Szene: eine Skizze, eine Haltung oder ein Foto gibt vor, wo was steht. Gilt für Standbilder und für
/// „Startbild erzeugen“.
struct SceneStructure: View {
    @ObservedObject var model: StudioModel
    @ObservedObject private var center = RemoteCenter.shared
    let project: StudioProject
    let scene: StudioScene
    let update: (StudioParams) -> Void

    private var id: String? { scene.params["controlnet_image_asset_id"]?.stringValue.flatMap { $0.isEmpty ? nil : $0 } }
    private var mode: StructureMode { StructureMode(rawValue: scene.params["controlnet_preprocess"]?.stringValue ?? "") ?? .canny }
    private var strength: Double { scene.params["controlnet_strength"]?.doubleValue ?? mode.strength }
    private func set(_ q: [String: JSONValue]) { update(["params": .object(q)]) }

    var body: some View {
        let setup = StructureSetup.find(chosen: scene.kind == "image" ? scene.modelID : nil)
        if setup != nil || id != nil {
            PropSection(id: "scene.structure", title: t("Aufbau nach Vorlage", "Structure from a template"),
                        summary: id == nil ? t("Skizze, Haltung oder Foto bestimmt, wo was steht", "a sketch, a pose or a photo sets where things are")
                            : "\(mode.label), \(Int((strength * 100).rounded())) %") {
                VStack(alignment: .leading, spacing: 7) {
                    SceneAssetSlot(model: model, project: project, label: t("Vorlage", "Template"),
                                   empty: t("Skizze, Foto oder Bild aus dem Material hierher ziehen", "Drag a sketch, a photo or an image from the media here"),
                                   assetID: id) { new in
                        var q: [String: JSONValue] = ["controlnet_image_asset_id": new.map(JSONValue.string) ?? .null]
                        if new != nil { q["same_place"] = .null }
                        set(q)
                    }
                    if id != nil {
                        StructureFields(mode: mode, strength: strength,
                                        onMode: { set(["controlnet_preprocess": .string($0.rawValue), "controlnet_strength": .null]) },
                                        onStrength: { set(["controlnet_strength": abs($0 - mode.strength) < 0.001 ? .null : .double($0)]) })
                        if let setup { notes(setup) } else {
                            Text(t("Auf diesem Mac rechnet kein Bildmodell mit Vorlage, auf einer Remote-GPU schon. Entfernen, dann entsteht das Bild aus dem Prompt.",
                                   "No image model on this Mac computes with a template, a remote GPU does. Remove it, then the picture is made from the prompt."))
                                .font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
                        }
                    }
                }
            }
        }
    }

    @ViewBuilder private func notes(_ setup: StructureSetup) -> some View {
        let still = scene.kind == "image", name = setup.model.name
        let pictures = !(scene.params["characters"]?.arrayValue ?? []).isEmpty || still && !(scene.params["reference_asset_ids"]?.arrayValue ?? []).isEmpty
        Text((still ? t("Das Standbild rechnet damit \(name).", "The still is computed with \(name).")
              : t("„Startbild erzeugen“ rechnet damit \(name).", "\"Generate start image\" uses \(name) for it.")) + " "
             + t("Beschreib im Prompt genau, was zu sehen sein soll: Die Vorlage gibt nur den Aufbau vor.",
                 "Describe exactly what should be seen in the prompt: the template only sets the structure."))
            .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        if pictures {
            Text(t("\(name) nimmt neben der Vorlage keine Referenzbilder: Charakterkarten wirken hier nur mit ihrer Beschreibung.",
                   "\(name) takes no reference images next to the template: character cards only work through their description here."))
                .font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
        }
        if !setup.model.installed { ModelNeedView(model: setup.model, why: t("für den Aufbau nach Vorlage", "for the structure from a template"), compact: true) }
        if let net = setup.net, !net.installed || mode == .pose && !setup.pose {
            ModelNeedView(model: net, why: net.installed ? t("für „Haltung“ fehlt noch SDPose", "SDPose is still missing for \"Pose\"") : t("als Zusatz dazu", "as the add-on to it"),
                          compact: true)
        }
    }
}
