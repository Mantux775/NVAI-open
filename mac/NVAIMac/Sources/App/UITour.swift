import AppKit
import AVFoundation
import SwiftUI

/// Prüfstand der Oberfläche (`--tour <datei.json>`): führt eine Liste von Schritten aus und fotografiert das eigene Fenster.
/// Klicks, Ziehen und Tasten sind echte Ereignisse durch die Fensterverwaltung der App, gesucht wird über die Bedienungshilfen:
/// Was verdeckt oder abgeschnitten ist, lässt sich so auch hier nicht drücken.
///
///     [{"tab": "models"}, {"klick": "Remote-GPU"}, {"warte": 1}, {"foto": "/pfad/a.png"}, {"liste": "Remote"}]
@MainActor
enum UITour {
    static func run(_ path: String) async {
        guard let data = FileManager.default.contents(atPath: path), let steps = JSON.parse(data)?.arrayValue else {
            AppLog.error("Tour: \(path) not readable")
            return
        }
        // Ohne ein Hilfsprogramm baut SwiftUI den Baum der Bedienungshilfen nicht auf; so tut es das
        for a in ["AXEnhancedUserInterface", "AXManualAccessibility"] {
            (NSApp as NSObject).accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: a))
        }
        for _ in 0..<40 where main == nil { await rest(0.25) }
        NSApp.activate(ignoringOtherApps: true)
        main?.makeKeyAndOrderFront(nil)
        await rest(1)
        for (i, step) in steps.enumerated() {
            for key in (step.objectValue ?? [:]).keys.sorted() {
                let note = await run(key, step[key] ?? .null, step)
                AppLog.info("Tour \(i) \(key): \(note)")
            }
        }
        AppLog.info("Tour finished: \(steps.count) steps")
    }

    private static func rest(_ s: Double) async { try? await Task.sleep(nanoseconds: UInt64(s * 1e9)) }

    private static var main: NSWindow? {
        NSApp.windows.first { $0.isVisible && $0.frame.width > 400 && $0.sheetParent == nil && !$0.isKind(of: NSPanel.self) && $0.parent == nil }
    }

    private static func run(_ key: String, _ v: JSONValue, _ step: JSONValue) async -> String {
        let state = AppState.shared, text = v.stringValue ?? ""
        switch key {
        case "sprache":
            Lang.setting = text
            state.language = text
            await rest(0.8)
            return text
        case "tab":
            state.selectedTab = text
            await rest(1)
            return text
        case "karte":
            state.openCast(text)
            await rest(0.8)
            return text
        case "aufgabe":
            state.focusGenerate(text)
            await rest(0.8)
            return text
        case "prompt":
            state.flowPrefill = text
            await rest(0.4)
            return "\(text.count)"
        case "startbild":
            state.flowStart = nil
            await rest(0.2)
            state.flowStart = text
            await rest(0.6)
            return text
        case "wahl":  // {"modell": id, "weg": "ends", "ende": ast_, "layout": ast_, "weiter": ast_, "ton": ast_, "hier": "video"}
            guard let d = RemoteDraft.current else { return "kein Formular" }
            let o = v.objectValue ?? [:]
            if let id = o["modell"]?.stringValue, let m = state.flowModels.first(where: { $0.id == id && $0.remote != nil }) {
                for mode in [MakerMode.image, .video, .restore, .sound] where RemoteDraft.fits(m, mode) { d.pick(mode, id) }
            }
            if let w = o["weg"]?.stringValue.flatMap(MakerWay.init) { d.way = w }
            if let id = o["ende"]?.stringValue { d.endID = id }
            if let id = o["layout"]?.stringValue { d.layoutID = id }
            if let id = o["weiter"]?.stringValue { d.extendID = id }
            if let id = o["ton"]?.stringValue { d.soundID = id.isEmpty ? nil : id }
            if let mode = o["hier"]?.stringValue.flatMap(MakerMode.init) { d.here.insert(mode) }
            await rest(0.8)
            return o.keys.sorted().joined(separator: ", ")
        case "studio":
            await StudioModel.shared.open(text)
            await rest(2)
            return StudioModel.shared.project?.name ?? "-"
        case "einfuegen":  // „Szenario hier …“ aus dem Menü der Zeitleiste, an dieser Sekunde
            StudioModel.shared.wizardAt = step["einfuegen"]?.doubleValue ?? 0
            StudioModel.shared.wizardRequest += 1
            await rest(1.5)
            return "-"
        case "menue":  // [Knopf, "Fassung in anderem Format", "Hochformat 9:16"]: Eintrag eines Menüs auslösen
            return await menu(v.arrayValue ?? [])
        case "waehle":
            StudioModel.shared.snapshotSelect(text)
            await rest(1.2)
            return text
        case "remote":
            RemoteCenter.shared.pane = text
            state.selectedTab = "models"
            await rest(0.5)
            RemoteCenter.shared.openSection += 1
            await rest(1.5)
            return text
        case "schnell":
            NotificationCenter.default.post(name: .remoteQuick, object: nil)
            await rest(1)
            return "ok"
        case "warte":
            await rest(v.doubleValue ?? 1)
            return "ok"
        case "fertig":  // bis kein Auftrag mehr läuft, höchstens so viele Sekunden
            let t0 = Date()
            await rest(1)
            while state.jobs.contains(where: { !$0.isFinished }), Date().timeIntervalSince(t0) < v.doubleValue ?? 60 { await rest(0.5) }
            await rest(1.2)
            return "\(Int(Date().timeIntervalSince(t0))) s, \(state.jobs.first.map { "\($0.kind) \($0.status) \($0.error ?? "")" } ?? "-")"
        case "fenster":
            guard let w = main, let a = v.arrayValue?.compactMap(\.doubleValue), a.count == 2 else { return "-" }
            var f = w.frame
            f.origin.y += f.height - a[1]
            f.size = NSSize(width: a[0], height: a[1])
            w.setFrame(f, display: true)
            await rest(0.8)
            return "\(Int(w.frame.width)) × \(Int(w.frame.height))"
        case "foto":
            shoot(text)
            return text
        case "liste":
            return "\n" + all().filter { text.isEmpty || $0.label.localizedCaseInsensitiveContains(text) }.prefix(120)
                .map { "    \($0.role) „\($0.label.prefix(90))“ \(Int($0.frame.midX)),\(Int($0.frame.midY)) \(Int($0.frame.width))×\(Int($0.frame.height))\($0.on ? "" : " aus")" }.joined(separator: "\n")
        case "baum":
            var lines: [String] = []
            func walk(_ e: Any, _ depth: Int) {
                guard lines.count < 90, depth < 40 else { return }
                lines.append(String(repeating: " ", count: 4 + depth) + "\(type(of: e)) \(string(e, "accessibilityRole")) „\(string(e, "accessibilityLabel").prefix(40))“ \(children(e).count)")
                for c in children(e) { walk(c, depth + 1) }
            }
            if let w = main { walk(w, 0) }
            return "\n" + lines.joined(separator: "\n")
        case "farben":  // [x, y, Breite, Höhe] im obersten Fenster: Ansichten mit Schrift, Farbe, Material
            return "\n" + colours(v, step["foto_teile"]?.stringValue).joined(separator: "\n")
        case "foto_teile": return "-"
        case "klick":
            return await click(v, nth: step["n"]?.intValue ?? 0)
        case "zeige":  // Zeiger darüber legen, ohne zu drücken
            guard let p = place(v, nth: step["n"]?.intValue ?? 0) else { return "nicht gefunden" }
            post(.mouseMoved, p.at, p.window)
            hover(p.at, p.window)
            await rest(1.2)
            return "\(p.at)"
        case "ziehe":
            guard let a = v.arrayValue?.compactMap(\.doubleValue), a.count == 4, let w = stack().first ?? main else { return "-" }
            let from = NSPoint(x: a[0], y: w.frame.height - a[1]), to = NSPoint(x: a[2], y: w.frame.height - a[3])
            post(.leftMouseDown, from, w)
            for k in 1...12 {
                post(.leftMouseDragged, NSPoint(x: from.x + (to.x - from.x) * Double(k) / 12, y: from.y + (to.y - from.y) * Double(k) / 12), w)
                await rest(0.02)
            }
            post(.leftMouseUp, to, w)
            await rest(0.5)
            return "ok"
        case "rolle":  // [x, y, Punkte nach unten]
            guard let a = v.arrayValue?.compactMap(\.doubleValue), a.count == 3 else { return "-" }
            return await scroll(a)
        case "tippe":
            for c in text { press(String(c), 0) }
            await rest(0.4)
            return "\(text.count)"
        case "taste":
            let codes: [String: (UInt16, String)] = ["leer": (49, " "), "links": (123, "\u{F702}"), "rechts": (124, "\u{F703}"), "enter": (36, "\r"), "esc": (53, "\u{1B}"), "tab": (48, "\t"), "entf": (51, "\u{7F}")]
            guard let c = codes[text] else { return "unbekannt" }
            press(c.1, c.0, shift: step["umschalt"]?.boolValue == true)
            await rest(0.4)
            return text
        case "stand":  // was im Studio gerade gilt: Der Videospieler fehlt auf den Selbstfotos
            let m = StudioModel.shared
            var parts = ["Schnitt \(String(format: "%.3f", Double(m.playhead) / Double(Studio.ticksPerSecond))) s\(m.playing ? " spielt" : "")"]
            if let r = m.source {
                let at = m.sourcePlayer?.currentTime().seconds ?? -1
                parts.append("Quelle \(r.id) \(String(format: "%.3f", at)) s\((m.sourcePlayer?.timeControlStatus ?? .paused) != .paused ? " spielt" : "")")
            }
            if !m.selected.isEmpty { parts.append("gewählt \(m.kind) \(m.selected.count)") }
            if let n = m.message { parts.append("Meldung „\(n.text)“\(n.stays ? " bleibt" : "")") }
            if StageDesk.shared.isOpen { parts.append("Großansicht offen") }
            // Videoebenen: Auf den Selbstfotos fehlt ihr Bild, hier steht, ob sie eines haben
            var layers = [main?.contentView?.layer].compactMap { $0 }
            while let l = layers.popLast() {
                layers += l.sublayers ?? []
                guard let v = l as? AVPlayerLayer, let p = v.player else { continue }
                parts.append("Video[\(v.isHidden ? "verdeckt" : "vorn") z\(Int(v.zPosition)) \(v.isReadyForDisplay ? "Bild da" : "kein Bild") \(Int(v.bounds.width))×\(Int(v.bounds.height))"
                    + " \(String(format: "%.3f", p.currentTime().seconds)) s Tempo \(p.rate) \(p.isMuted ? "stumm" : "Ton")]")
            }
            return parts.joined(separator: ", ")
        case "vorschauton":  // Was die Vorschau spielt, als 48 kHz Stereo (Float, verschränkt): zum Vergleich mit dem Export
            guard let p = StudioModel.shared.project, let item = await PreviewRenderer.audioItem(p), let path = v.stringValue else { return "kein Ton" }
            do {
                let reader = try AVAssetReader(asset: item.asset)
                let out = AVAssetReaderAudioMixOutput(audioTracks: try await item.asset.loadTracks(withMediaType: .audio), audioSettings: [
                    AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: 48000, AVNumberOfChannelsKey: 2, AVLinearPCMBitDepthKey: 32,
                    AVLinearPCMIsFloatKey: true, AVLinearPCMIsNonInterleaved: false, AVLinearPCMIsBigEndianKey: false])
                out.audioMix = item.audioMix
                out.audioTimePitchAlgorithm = .spectral
                reader.add(out)
                reader.startReading()
                var data = Data()
                while let b = out.copyNextSampleBuffer() {
                    guard let block = CMSampleBufferGetDataBuffer(b) else { continue }
                    var part = Data(count: CMBlockBufferGetDataLength(block))
                    part.withUnsafeMutableBytes { _ = CMBlockBufferCopyDataBytes(block, atOffset: 0, dataLength: $0.count, destination: $0.baseAddress!) }
                    data.append(part)
                }
                try data.write(to: URL(fileURLWithPath: path))
                let ramps = item.audioMix?.inputParameters.count ?? 0
                return "\(data.count / 8) Proben, \(ramps) Spuren"
            } catch { return error.localizedDescription }
        case "beenden":
            NSApp.perform(#selector(NSApplication.terminate(_:)), with: nil, afterDelay: 0.1)
            await rest(1.5)
            return "ok"
        default: return "-"
        }
    }

    /// Sichtbare Fenster, das oberste zuerst; Aufklappfenster fehlen in `orderedWindows`
    private static func stack() -> [NSWindow] {
        let seen = NSApp.windows.filter { $0.isVisible && $0.alphaValue > 0 && $0.frame.width > 20 }
        return seen.sorted { ($0.level.rawValue, $0.parent != nil ? 1 : 0, -$0.orderedIndex) > ($1.level.rawValue, $1.parent != nil ? 1 : 0, -$1.orderedIndex) }
    }

    // MARK: Elemente

    struct Found {
        let label: String
        let role: String
        let frame: NSRect  // Bildschirm, Ursprung unten links
        let window: NSWindow
        let on: Bool
    }

    /// Die Knoten von SwiftUI kennen die Methoden, erfüllen das Protokoll aber erst zur Laufzeit: über Schlüssel fragen
    nonisolated private static func ask(_ e: Any, _ method: String, key: String? = nil) -> Any? {
        guard let o = e as? NSObject, o.responds(to: Selector(method)) else { return nil }
        return o.value(forKey: key ?? method)
    }
    nonisolated private static func string(_ e: Any, _ method: String) -> String { (ask(e, method) as? String) ?? "" }
    nonisolated private static func children(_ e: Any) -> [Any] { (ask(e, "accessibilityChildren") as? [Any]) ?? [] }

    /// Alles mit einer Beschriftung in den sichtbaren Fenstern der App, die obersten zuerst
    static func all() -> [Found] {
        stack().flatMap { w -> [Found] in
            var out: [Found] = [], seen = 0
            func walk(_ e: Any, _ depth: Int) {
                seen += 1
                guard depth < 60, seen < 12000 else { return }
                let label = ["accessibilityLabel", "accessibilityTitle", "accessibilityValue", "accessibilityPlaceholderValue"].lazy.map { string(e, $0) }.first { !$0.isEmpty } ?? ""
                if !label.isEmpty {
                    out.append(Found(label: label, role: string(e, "accessibilityRole"), frame: (ask(e, "accessibilityFrame") as? NSValue)?.rectValue ?? .zero, window: w,
                                     on: (ask(e, "isAccessibilityEnabled", key: "accessibilityEnabled") as? NSNumber)?.boolValue ?? true))
                }
                for c in children(e) { walk(c, depth + 1) }
            }
            walk(w, 0)
            return out
        }
    }

    /// Punkt im Fenster: [x, y] von oben links oder der Text eines Elements (genau, sonst enthalten; Bedienelemente zuerst)
    private static func place(_ v: JSONValue, nth: Int) -> (at: NSPoint, window: NSWindow)? {
        if let a = v.arrayValue?.compactMap(\.doubleValue), a.count == 2 { return under(a[0], a[1]) }
        guard let text = v.stringValue else { return nil }
        let list = all().filter { $0.frame.width > 0 && $0.window.frame.contains(NSPoint(x: $0.frame.midX, y: $0.frame.midY)) }
        let controls: Set<String> = ["AXButton", "AXCheckBox", "AXRadioButton", "AXPopUpButton", "AXMenuButton", "AXDisclosureTriangle", "AXSlider", "AXTextField", "AXTextArea", "AXLink", "AXMenuItem"]
        let exact = list.filter { $0.label == text }, near = list.filter { $0.label.contains(text) }
        let hits = exact.filter { controls.contains($0.role) } + exact.filter { !controls.contains($0.role) } + near.filter { controls.contains($0.role) } + near.filter { !controls.contains($0.role) }
        guard nth < hits.count else { return nil }
        let f = hits[nth]
        return (f.window.convertPoint(fromScreen: NSPoint(x: f.frame.midX, y: f.frame.midY)), f.window)
    }

    /// Stelle des Hauptfensters, von oben links wie auf dem Foto; liegt dort ein Blatt davor, gehört sie ihm
    private static func under(_ x: Double, _ y: Double) -> (at: NSPoint, window: NSWindow)? {
        guard let w = main else { return nil }
        let at = NSPoint(x: x, y: w.frame.height - y), screen = w.convertPoint(toScreen: at)
        if let sheet = w.attachedSheet, sheet.frame.contains(screen) { return (sheet.convertPoint(fromScreen: screen), sheet) }
        return (at, w)
    }

    /// Eintrag eines Menüs auslösen, über Untermenüs, der Anfang des Titels reicht. SwiftUI füllt ein Menü erst beim Öffnen: Es wird
    /// angeklickt, im Moment des Öffnens der Eintrag ausgelöst und das Menü gleich geschlossen. Offen hielte es diesen Ablauf an
    private static func menu(_ v: [JSONValue]) async -> String {
        let path = v.dropFirst().compactMap(\.stringValue)
        guard let button = v.first, !path.isEmpty, let p = place(button, nth: 0) else { return "Knopf nicht gefunden" }
        picked = nil
        let watch = NotificationCenter.default.addObserver(forName: NSMenu.didBeginTrackingNotification, object: nil, queue: nil) { note in
            guard let root = note.object as? NSMenu else { return }
            RunLoop.main.perform(inModes: [.eventTracking]) {
                MainActor.assumeIsolated {
                    if picked == nil { picked = pick(root, path) }
                    root.cancelTracking()
                }
            }
        }
        post(.leftMouseDown, p.at, p.window)
        post(.leftMouseUp, p.at, p.window)
        await rest(3.5)
        NotificationCenter.default.removeObserver(watch)
        return "\(picked ?? "kein Menü ging auf") → \(StudioModel.shared.project?.name ?? "-") | \(StudioModel.shared.notice ?? StudioModel.shared.problem ?? "-")"
    }

    private static var picked: String?

    private static func pick(_ root: NSMenu, _ path: [String]) -> String {
        var menu = root
        for (k, name) in path.enumerated() {
            if k > 0 { menu.delegate?.menuNeedsUpdate?(menu); menu.update() }
            guard let i = menu.items.firstIndex(where: { $0.title.hasPrefix(name) }) else { return "„\(name)“ fehlt in \(menu.items.map(\.title))" }
            guard menu.items[i].isEnabled else { return "„\(name)“ ist aus" }
            let title = menu.items[i].title
            if k == path.count - 1 { menu.performActionForItem(at: i); return "ausgelöst: \(title)" }
            guard let next = menu.items[i].submenu else { return "„\(title)“ ohne Untermenü" }
            menu = next
        }
        return "-"
    }

    private static func click(_ v: JSONValue, nth: Int) async -> String {
        guard let p = place(v, nth: nth) else { return "nicht gefunden" }
        if p.window.canBecomeKey, !p.window.isKeyWindow { p.window.makeKey() }  // das tut sonst die Fensterverwaltung
        post(.leftMouseDown, p.at, p.window)
        post(.leftMouseUp, p.at, p.window)
        await rest(0.9)
        return "\(Int(p.at.x)),\(Int(p.window.frame.height - p.at.y))"
    }

    // MARK: Ereignisse

    private static var count = 0

    /// Ohne echten Mauszeiger kommt über Tracking-Flächen nichts: die unter der Stelle selbst benachrichtigen
    /// Flächen, in denen der nachgestellte Zeiger gerade liegt: Betreten zählt einmal, sonst endet das Zeigen für SwiftUI nie
    private static var entered: Set<ObjectIdentifier> = []

    private static func hover(_ at: NSPoint, _ w: NSWindow) {
        guard let root = w.contentView?.superview ?? w.contentView else { return }
        var views = [root], seen = 0
        while let v = views.popLast() {
            views += v.subviews
            for area in v.trackingAreas {
                let box = area.options.contains(.inVisibleRect) ? v.visibleRect : area.rect
                guard let owner = area.owner as? NSResponder else { continue }
                let inside = v.convert(box, to: nil).contains(at)
                let was = entered.contains(ObjectIdentifier(area))
                if inside { entered.insert(ObjectIdentifier(area)) } else { entered.remove(ObjectIdentifier(area)) }
                if inside != was, let e = NSEvent.enterExitEvent(with: inside ? .mouseEntered : .mouseExited, location: at, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                                  windowNumber: w.windowNumber, context: nil, eventNumber: 0, trackingNumber: Int(bitPattern: ObjectIdentifier(area)), userData: nil) {
                    if inside { owner.mouseEntered(with: e) } else { owner.mouseExited(with: e) }
                }
                if inside, let e = NSEvent.mouseEvent(with: .mouseMoved, location: at, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                                      windowNumber: w.windowNumber, context: nil, eventNumber: 0, clickCount: 0, pressure: 0) {
                    owner.mouseMoved(with: e)
                    seen += 1
                }
            }
        }
        AppLog.info("Tour hover: \(seen) areas")
    }

    private static func post(_ type: NSEvent.EventType, _ at: NSPoint, _ w: NSWindow) {
        count += 1
        guard let e = NSEvent.mouseEvent(with: type, location: at, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: w.windowNumber,
                                         context: nil, eventNumber: count, clickCount: type == .mouseMoved ? 0 : 1, pressure: type == .leftMouseUp ? 0 : 1) else { return }
        NSApp.postEvent(e, atStart: false)
    }

    private static func press(_ chars: String, _ code: UInt16, shift: Bool = false) {
        guard let w = stack().first(where: \.canBecomeKey) ?? NSApp.keyWindow ?? main else { return }
        for kind in [NSEvent.EventType.keyDown, .keyUp] {
            guard let e = NSEvent.keyEvent(with: kind, location: .zero, modifierFlags: shift ? .shift : [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: w.windowNumber,
                                           context: nil, characters: chars, charactersIgnoringModifiers: chars, isARepeat: false, keyCode: code) else { continue }
            NSApp.postEvent(e, atStart: false)
        }
    }

    private static func scroll(_ a: [Double]) async -> String {
        guard let (at, w) = under(a[0], a[1]), let root = w.contentView else { return "-" }
        var best: NSScrollView?
        func walk(_ v: NSView) {
            if let s = v as? NSScrollView, s.convert(s.bounds, to: nil).contains(at), !s.isHiddenOrHasHiddenAncestor,
               (s.documentView?.frame.height ?? 0) > s.contentView.bounds.height + 1 { best = s }
            v.subviews.forEach(walk)
        }
        walk(root)
        guard let s = best, let doc = s.documentView else { return "nichts zum Rollen" }
        let most = max(0, doc.frame.height - s.contentView.bounds.height), now = s.contentView.bounds.origin.y
        let to = min(most, max(0, now + (doc.isFlipped ? a[2] : -a[2])))
        s.contentView.scroll(to: NSPoint(x: s.contentView.bounds.origin.x, y: to))
        s.reflectScrolledClipView(s.contentView)
        await rest(0.6)
        return "\(Int(now)) → \(Int(to)) von \(Int(most))"
    }

    // MARK: Farben

    private static func colours(_ v: JSONValue, _ folder: String?) -> [String] {
        guard let a = v.arrayValue?.compactMap(\.doubleValue), a.count == 4, let w = stack().first else { return ["-"] }
        let area = NSRect(x: a[0], y: w.frame.height - a[1] - a[3], width: a[2], height: a[3])
        var out = ["    \(type(of: w)) \(Int(w.frame.width))×\(Int(w.frame.height)) \(w.effectiveAppearance.name.rawValue), App \(NSApp.effectiveAppearance.name.rawValue)"]
        func value(_ c: NSColor?, _ x: NSView) -> String {
            var s = "-"
            x.effectiveAppearance.performAsCurrentDrawingAppearance {
                if let c = c?.usingColorSpace(.sRGB) { s = [c.redComponent, c.greenComponent, c.blueComponent, c.alphaComponent].map { String(format: "%.2f", $0) }.joined(separator: "/") }
            }
            return s
        }
        func walk(_ x: NSView, _ depth: Int) {
            let r = x.convert(x.bounds, to: nil)
            guard r.intersects(area), depth < 60, out.count < 160 else { return }
            var line = String(repeating: " ", count: 4 + min(depth, 30)) + "\(type(of: x)) \(Int(r.minX)),\(Int(w.frame.height - r.maxY)) \(Int(r.width))×\(Int(r.height))"
            if x.isHidden { line += " versteckt" }
            if x.alphaValue < 1 { line += " alpha \(x.alphaValue)" }
            var words = ""
            if let f = x as? NSTextField { words = f.stringValue; line += " „\(words.prefix(40))“ Farbe \(value(f.textColor, x)) \(f.font.map { "\($0.fontName) \($0.pointSize)" } ?? "-")" }
            if let b = x as? NSButton { line += " Knopf „\(b.title)“ Farbe \(value(b.contentTintColor ?? .controlTextColor, x))" }
            if let g = x as? NSSegmentedControl { line += " gewählt \(g.selectedSegment) „\(g.selectedSegment >= 0 ? g.label(forSegment: g.selectedSegment) ?? "" : "")“" }
            if let e = x as? NSVisualEffectView { line += " Material \(e.material.rawValue) \(e.state.rawValue)" }
            if let c = x.layer?.backgroundColor, let n = NSColor(cgColor: c) { line += " Grund \(value(n, x))" }
            for l in x.layer?.sublayers ?? [] {
                if let t = l as? CATextLayer { line += " Textebene „\((t.string as? NSAttributedString)?.string ?? t.string as? String ?? "?")“ \(t.foregroundColor.flatMap { NSColor(cgColor: $0) }.map { value($0, x) } ?? "-")" }
            }
            out.append(line)
            if let folder, !words.isEmpty, let rep = x.bitmapImageRepForCachingDisplay(in: x.bounds) {
                x.cacheDisplay(in: x.bounds, to: rep)
                try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: (folder as NSString).expandingTildeInPath + "_\(out.count).png"))
            }
            x.subviews.forEach { walk($0, depth + 1) }
        }
        if let root = w.contentView?.superview ?? w.contentView { walk(root, 0) }
        return out
    }

    // MARK: Foto

    private static func effects(_ v: NSView) -> [NSVisualEffectView] {
        (v as? NSVisualEffectView).map { [$0] } ?? v.subviews.flatMap(effects)
    }

    /// Hauptfenster samt allem, was darüber liegt (Blatt, Aufklappfenster)
    static func shoot(_ path: String) {
        guard let base = main else { return }
        let over = stack().reversed().filter { $0 !== base && $0.frame.intersects(base.frame) }
        func rep(_ w: NSWindow) -> NSBitmapImageRep? {
            guard let v = w.contentView?.superview ?? w.contentView, let r = v.bitmapImageRepForCachingDisplay(in: v.bounds) else { return nil }
            v.cacheDisplay(in: v.bounds, to: r)
            return r
        }
        guard let ground = rep(base) else { return }
        let image = NSImage(size: base.frame.size)
        image.addRepresentation(ground)
        let out = NSImage(size: base.frame.size)
        out.lockFocus()
        image.draw(in: NSRect(origin: .zero, size: base.frame.size))
        for w in over {
            // Vom Aufklappfenster nur den Inhalt: Sein Rahmen ist eine Maske und käme bunt heraus
            let own = w.appearance
            w.appearance = base.effectiveAppearance
            defer { w.appearance = own }
            guard let v = w.contentView, let r = v.bitmapImageRepForCachingDisplay(in: v.bounds) else { continue }
            v.layoutSubtreeIfNeeded()
            // Das Material hinter einem Blatt gibt es nur auf dem Bildschirm: Ohne es malt die Schrift sich doppelt oder weiß auf weiß
            let materials = effects(v.superview ?? v).filter { !$0.isHidden }
            materials.forEach { $0.isHidden = true }
            defer { materials.forEach { $0.isHidden = false } }
            v.cacheDisplay(in: v.bounds, to: r)
            let at = v.convert(v.bounds, to: nil).offsetBy(dx: w.frame.minX - base.frame.minX, dy: w.frame.minY - base.frame.minY)
            base.effectiveAppearance.performAsCurrentDrawingAppearance {
                NSColor.windowBackgroundColor.setFill()
                NSBezierPath(roundedRect: at.insetBy(dx: -1, dy: -1), xRadius: 10, yRadius: 10).fill()
            }
            r.draw(in: at)
        }
        out.unlockFocus()
        guard let tiff = out.tiffRepresentation, let png = NSBitmapImageRep(data: tiff)?.representation(using: .png, properties: [:]) else { return }
        try? png.write(to: URL(fileURLWithPath: (path as NSString).expandingTildeInPath))
    }
}
