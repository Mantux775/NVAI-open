import Foundation

/// Der Stand für REST, in derselben Form wie unter Windows (GET /api/remote), damit Skripte und Agenten beides lesen
enum RemoteView {
    static func state() -> [String: Any] {
        ["servers": RemoteStore.shared.servers.map(server), "active": RemoteStore.shared.active?.id as Any? ?? NSNull(),
         "here": ["name": SystemInfo.chip, "vram_gb": SystemInfo.memoryGB] as [String: Any]]
    }

    static func server(_ s: RemoteServer) -> [String: Any] {
        func v(_ x: Any?) -> Any { x ?? NSNull() }
        let snap = RemoteSnapshot.shared, connected = snap.isConnected(s.id)
        let known = s.setupSignature != nil && !s.ready
        var out: [String: Any] = [
            "id": s.id, "name": s.name, "host": s.host, "port": s.port, "user": s.user, "provider": v(s.provider),
            "provider_name": v(s.providerName), "manage_url": v(s.manageURL), "price_h": v(s.priceH), "currency": v(s.currency), "added": s.added,
            "cards": s.cards, "os": v(s.os), "cpus": v(s.cpus), "ram_gb": v(s.ramGB), "disk_free_gb": v(s.diskFreeGB), "disk_total_gb": v(s.diskTotalGB),
            "driver_ok": s.driverOK, "warnings": s.warnings, "connected": connected, "error": v(snap.error(s.id)),
            "uptime_s": v(connected ? s.uptimeS.map { Int($0 + max(0, Date().timeIntervalSince1970 - s.seen)) } : nil),
            "ready": s.ready, "outdated": known, "checked": v(s.seen > 0 ? s.seen : nil), "remind": RemoteWatch.reminds(s), "up": RemoteWatch.up(s),
            "others": RemoteOthers.known(s),
            "services": s.services.map { ["port": $0.port, "name": $0.name, "state": $0.state, "own": $0.own] as [String: Any] },
            "open": s.openServices.map { ["port": $0.port, "name": $0.name] as [String: Any] },
        ]
        out["card"] = s.card.map { ["index": 0, "name": $0.name, "vram_total_gb": $0.vramGB, "compute_cap": v($0.computeCap), "driver": $0.driver ?? "",
                                    "vram_used_mb": v(snap.usage(s.id)?.usedMB)] as [String: Any] } ?? ["name": "", "vram_total_gb": 0] as [String: Any]
        out["installing"] = v(snap.install(s.id).map { ["progress": $0.progress, "stage": $0.stage, "error": v($0.error)] as [String: Any] })
        out["auto"] = v(auto(s))
        out["power"] = v(power(s))
        out["idle"] = v(RemoteWatch.idle(s).map { ["minutes": $0.minutes, "cost": v($0.cost)] as [String: Any] })
        if let u = snap.usage(s.id) { out["usage"] = ["util": u.util, "power_w": u.power, "power_limit_w": u.limit, "vram_used_mb": u.usedMB, "vram_total_mb": u.totalMB] }
        return out
    }

    private static func auto(_ s: RemoteServer) -> [String: Any]? {
        func image(_ id: String?) -> Any { id.flatMap { AssetSnapshot.shared.get($0) }.map { "/files/\($0.filename)" } ?? NSNull() }
        if let r = RemoteAuto.run(s.id) {
            return ["state": r.active ? "running" : r.error != nil ? "error" : "done", "error": r.error as Any? ?? NSNull(), "models": r.models,
                    "steps": r.steps.map { ["id": $0.id, "status": $0.status, "progress": $0.progress, "text": $0.text, "seconds": $0.seconds as Any? ?? NSNull()] as [String: Any] },
                    "image": image(r.asset), "seconds": r.seconds as Any? ?? NSNull()]
        }
        guard let a = s.auto else { return nil }
        return ["state": a.done == nil ? "paused" : "done", "models": a.models, "steps": [Any](), "image": image(a.asset), "seconds": a.seconds as Any? ?? NSNull()]
    }

    private static func power(_ s: RemoteServer) -> [String: Any]? {
        guard let provider = s.provider, let page = RemoteProvider.keyPage[provider] else { return nil }
        func v(_ x: Any?) -> Any { x ?? NSNull() }
        let seen = RemoteSnapshot.shared.provider(s.id)
        return ["key": RemoteSecret.has(provider), "key_url": page, "status": v(seen?.status), "alive": v(seen?.alive), "locked": seen?.locked ?? false,
                "checked": v(seen?.at), "frozen_pct": v(s.frozenPct), "stopped_pct": v(s.stoppedPct), "starts": RemoteProvider.recentStarts(s), "stops": RemoteProvider.recentStops(s), "auto_start": s.autoStart,
                "blocked_until": v(RemoteProvider.blockedUntil(s)),
                "starting": RemoteCenter.Row.starting(s),
                "asleep": v(s.asleep.map { ["at": $0.at, "why": $0.why, "state": $0.frozen ? "frozen" : "stopped"] as [String: Any] })]
    }
}
