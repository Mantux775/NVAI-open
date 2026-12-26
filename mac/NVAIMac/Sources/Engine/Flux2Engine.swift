import Foundation
import CoreGraphics
import Flux2Core
import Flux2Chains
import FluxTextEncoders

/// Was die Engine rechnen soll.
enum EngineMode: Sendable {
    case text
    /// Referenzbilder als Bedingung (FLUX.2: 1 bis 3); das Bild entsteht neu.
    case references([CGImage])
    /// Klassisches Bild-zu-Bild: startet beim Ausgangsbild, `strength` wie NVAI-opens `denoise`.
    case imageToImage(CGImage, strength: Float, references: [CGImage])
    /// Füllen: weiß in der Maske wird neu gerechnet, schwarz bleibt bitgleich.
    case inpaint(CGImage, mask: CGImage, references: [CGImage])

    var name: String {
        switch self {
        case .text: return "txt2img"
        case .references: return "references"
        case .imageToImage: return "img2img"
        case .inpaint: return "inpaint"
        }
    }
}

struct EngineJob: Sendable {
    var mode: EngineMode
    var prompt: String
    var width: Int
    var height: Int
    var steps: Int
    var guidance: Float
    var seed: UInt64
}

/// FLUX.2 Klein über flux-2-swift-mlx. Hält die Pipeline zwischen Aufträgen geladen;
/// den Text-Encoder entlädt das Paket nach jedem Bild selbst.
///
/// Abbrechen: Die lokale Kopie des Pakets prüft nach jedem Rechenschritt auf Abbruch des Tasks
/// (Packages/flux-2-swift-mlx/NVAI-OPEN-CHANGES.md); die Warteschlange bricht dafür ihren Task ab.
actor Flux2Engine {
    static let shared = Flux2Engine()

    private var pipeline: Flux2Pipeline?
    private var loadedModelID: String?
    /// LoRAs, die im geladenen Transformer stecken (das Paket verrechnet sie beim Laden fest).
    private var loadedLoRAs: [LoRAChoice] = []
    /// Wie viele Schichten die LoRAs verändert haben und wie viele LoRA-Paare nicht passten (seit 0.5.5: eigene Dateien;
    /// eine LoRA für eine andere Modellgröße wirkt dann nicht, statt die App zu beenden). Das Paket verrechnet die LoRAs
    /// erst, wenn es beim ersten Bild den Transformer lädt (`loadModels` lädt nur herunter); gelesen wird deshalb nach
    /// dem Bild (gemessen 12.11.2026: direkt nach `loadModels` stand der Zähler noch auf 0).
    private(set) var loraMerge: (layers: Int, skipped: Int)?

    func loraMergeResult() -> (layers: Int, skipped: Int)? { loraMerge }

    /// Beide Register zeigen auf denselben Ordner, wie in der CLI des Pakets.
    nonisolated static func configureModelsDirectory(_ url: URL) {
        try? FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        ModelRegistry.customModelsDirectory = url
        TextEncoderModelDownloader.customModelsDirectory = url
        TextEncoderModelDownloader.reconfigureHubApi()
        // Gewichte über den fortsetzbaren Downloader (seit 0.5.10, Paketänderung in NVAI-OPEN-CHANGES.md): Ein
        // abgebrochener Download von FLUX.2 Klein (mehrere GB) setzt fort, statt bei null anzufangen
        Flux2ModelDownloader.fileLoader = { url, headers, destination, bytes in
            let tmp = try await Downloader().lade(url, headers: headers) { stand in bytes(stand.geladen, stand.gesamt) }
            try? FileManager.default.removeItem(at: destination)
            try FileManager.default.moveItem(at: tmp, to: destination)
        }
    }

    func currentModelID() -> String? { loadedModelID }

    /// Lädt fehlende Dateien von Hugging Face und das Modell in den Speicher, mit diesen LoRAs verrechnet. Eine
    /// andere LoRA-Auswahl lädt den Transformer neu (verrechnete Gewichte lassen sich nicht wieder abziehen).
    func load(_ model: CatalogModel, loras: [LoRAChoice] = [],
              progress: @escaping @Sendable (Double, String) -> Void) async throws {
        if loadedModelID == model.id, pipeline != nil, loadedLoRAs == loras { return }
        await unload()
        let p = Flux2Pipeline(
            model: .klein4B,
            quantization: Flux2QuantizationConfig(textEncoder: model.encoder, transformer: model.transformer),
            vaeVariant: .smallDecoder   // Apache-2.0; die Standard-VAE ist nur nicht-kommerziell
        )
        if SystemInfo.memoryGB <= 16 {
            p.memoryProfile = .conservative
        }
        for choice in loras {
            guard let lora = LoRACatalog.find(choice.id), lora.installed else { continue }
            try p.loadLoRA(LoRAConfig(filePath: lora.localURL.path, scale: Float(choice.strength)))
        }
        Flux2WeightLoader.lastMergeCount = 0
        Flux2WeightLoader.lastMergeSkipped = 0
        try await p.loadModels(progressCallback: progress)
        pipeline = p
        loadedModelID = model.id
        loadedLoRAs = loras
        loraMerge = nil
    }

    /// Nach einem Bild: Ergebnis des Verrechnens festhalten (einmal je Laden, dann im Protokoll).
    private func noteMerge() {
        guard !loadedLoRAs.isEmpty else { return }
        let now = (layers: Flux2WeightLoader.lastMergeCount, skipped: Flux2WeightLoader.lastMergeSkipped)
        guard loraMerge == nil || (loraMerge!.layers == 0 && now.layers > 0) else { return }
        loraMerge = now
        AppLog.info("FLUX.2 LoRAs \(loadedLoRAs.map(\.id).joined(separator: ", ")): \(now.layers) layers merged, \(now.skipped) pairs skipped")
    }

    func unload() async {
        if let p = pipeline {
            await p.clearAll()
        }
        pipeline = nil
        loadedModelID = nil
        loadedLoRAs = []
        loraMerge = nil
    }

    /// „Prompt ausbauen“: Qwen3-4B, der Text-Encoder von FLUX.2 Klein, schreibt aus ein paar Worten
    /// eine volle Bildbeschreibung (BFLs Systemprompt für Text zu Bild, ohne Denkmodus). Braucht keinen
    /// eigenen Download. Auf Macs bis 16 GB wird das Bildmodell vorher entladen.
    /// Für Video (seit 0.4.8) mit eigenem Systemprompt aus `PromptTargets`, danach gekürzt wie unter Windows.
    func expand(_ prompt: String, model: CatalogModel, target: PromptTarget = .image) async throws -> String {
        if SystemInfo.memoryGB <= 16 { await unload() }
        let encoder = KleinTextEncoder(variant: .klein4B, quantization: model.encoder)
        try await encoder.load()
        defer { encoder.unload() }
        if let system = PromptTargets.system(target) {
            // Szenen und Drehbuch: die Hauptfigur steht in jeder Zeile mit denselben Wörtern
            let raw = try encoder.upsamplePrompt(PromptTargets.userText(target, prompt), systemMessage: system, repetitionPenalty: target.raw ? 1 : 1.1)
            return PromptTargets.clean(target, raw)
        }
        var text = try encoder.upsamplePrompt(prompt).trimmingCharacters(in: .whitespacesAndNewlines)
        // Qwen3 setzt die ganze Beschreibung gern in Anführungszeichen (gemessen auf dem M1).
        // Nur dieses äußere Paar entfernen; Schrift im Bild steht laut Systemprompt in eigenen.
        if text.count > 2, text.hasPrefix("\""), text.hasSuffix("\""), !text.dropFirst().dropLast().contains("\"") {
            text = String(text.dropFirst().dropLast()).trimmingCharacters(in: .whitespacesAndNewlines)
        }
        return text
    }

    func generate(_ job: EngineJob, onProgress: @escaping @Sendable (Int, Int) -> Void) async throws -> CGImage {
        let image = try await render(job, onProgress: onProgress)
        noteMerge()  // erst jetzt hat das Paket den Transformer geladen und die LoRAs verrechnet
        return image
    }

    private func render(_ job: EngineJob, onProgress: @escaping @Sendable (Int, Int) -> Void) async throws -> CGImage {
        guard let p = pipeline else { throw APIError(500, t("Kein Modell geladen.", "No model loaded.")) }
        // FLUX.2 rechnet in Vielfachen von 16 (VAE 8 × Patch 2, LatentUtils.validateDimensions); nur der Weg über
        // Anfangs-Latents (Bild zu Bild, Füllen) verlangt laut Paket 32. Bis 0.5.8 galt 32 für alles: 1360 × 768 wurde
        // 1344 × 768 und 1088 × 720 beim Restaurieren 1088 × 704, danach nur in einer Richtung zurückgestreckt.
        // Das Ergebnis bringt die Warteschlange danach auf die bestellte Größe.
        let step: Int
        switch job.mode {
        case .text, .references: step = 16
        case .imageToImage, .inpaint: step = 32
        }
        let w = max(256, (job.width / step) * step)
        let h = max(256, (job.height / step) * step)
        switch job.mode {
        case .text:
            return try await p.generateWithResult(
                mode: .textToImage, prompt: job.prompt, height: h, width: w, steps: job.steps,
                guidance: job.guidance, seed: job.seed, upsamplePrompt: false, checkpointInterval: nil,
                onProgress: onProgress, onCheckpoint: nil
            ).image
        case .references(let refs):
            return try await p.generateWithResult(
                mode: .imageToImage(images: Array(refs.prefix(3))), prompt: job.prompt, height: h, width: w,
                steps: job.steps, guidance: job.guidance, seed: job.seed, upsamplePrompt: false,
                checkpointInterval: nil, onProgress: onProgress, onCheckpoint: nil
            ).image
        case .imageToImage(let image, let strength, let refs):
            let initLatents = try await p.encodeImageToPackedSequence(image, targetHeight: h, targetWidth: w)
            let mode: Flux2GenerationMode = refs.isEmpty ? .textToImage : .imageToImage(images: Array(refs.prefix(3)))
            return try await p.generateWithResult(
                mode: mode, prompt: job.prompt, height: h, width: w, steps: job.steps,
                guidance: job.guidance, seed: job.seed, upsamplePrompt: false, checkpointInterval: nil,
                initLatents: initLatents, strength: max(0.05, min(1, strength)),
                onProgress: onProgress, onCheckpoint: nil
            ).image
        case .inpaint(let image, let mask, let refs):
            let chain = Flux2MaskedInpaintingChain(
                pipeline: p, prompt: job.prompt, image: image, mask: mask,
                maskConvention: .grayscaleWhiteInpaint,
                referenceImages: refs.isEmpty ? nil : Array(refs.prefix(3)),
                steps: job.steps, guidance: job.guidance, seed: job.seed, strength: 1.0,
                compositeOnOriginal: true,   // außerhalb der Maske bitgleich
                // die bestellte Fläche: aus der abgerundeten rechnete die Kette noch einmal kleiner (1488 × 704 → 1472 × 672)
                maxPixels: max(job.width * job.height, 256 * 256),
                onProgress: onProgress
            )
            return try await chain.run().image
        }
    }
}
