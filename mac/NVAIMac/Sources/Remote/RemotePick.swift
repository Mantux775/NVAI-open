import Foundation

/// Welches Modell der Server für eine Aufgabe nimmt, wenn der Nutzer keins gewählt hat
enum RemotePick {
    /// Das empfohlene geladene Modell eines Vorhabens (start_images, image, video, speaking …) für die Karte des Servers
    static func model(_ id: String, _ tasks: [String]) -> String? {
        guard let kit = RemoteKit.shared, let server = try? RemoteStore.shared.get(id), let plan = kit.plan(for: server.card) else { return nil }
        for task in tasks {
            guard let x = plan.tasks.first(where: { $0.id == task }) else { continue }
            let ready = x.models.filter { c in kit.model(c.id).map { RemoteModels.shared.installed($0, on: id) } ?? false }
            if let best = ready.first(where: \.recommended) ?? ready.first { return best.id }
        }
        return nil
    }

    /// Das empfohlene Modell eines Vorhabens für die Karte des Servers, auch wenn es dort noch fehlt
    static func suggested(_ id: String, _ tasks: [String]) -> String? {
        guard let kit = RemoteKit.shared, let server = try? RemoteStore.shared.get(id), let plan = kit.plan(for: server.card) else { return nil }
        for task in tasks {
            guard let list = plan.tasks.first(where: { $0.id == task })?.models, let best = list.first(where: \.recommended) ?? list.first else { continue }
            return best.id
        }
        return nil
    }

    static func image(_ id: String) -> String? {
        model(id, ["start_images", "image"]) ?? RemoteModels.shared.ready(id).first { $0.kind == "image" }?.id
    }

    static func video(_ id: String) -> String? {
        model(id, ["video"]) ?? RemoteModels.shared.ready(id).first { $0.kind == "video" }?.id
    }
}
