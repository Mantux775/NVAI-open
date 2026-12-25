import AVFoundation

/// Ein Mikrofon über AVCaptureSession: Geräte, Pegel und die Aufnahme als Mono mit 48 kHz. macOS bearbeitet den Ton dabei
/// nicht (keine Echo- oder Rauschunterdrückung, beide verändern den Stimmklang).
final class Microphone: NSObject, AVCaptureAudioDataOutputSampleBufferDelegate, @unchecked Sendable {
    static let sampleRate = 48_000

    private let session = AVCaptureSession()
    private let queue = DispatchQueue(label: "nvai.microphone")
    private let lock = NSLock()
    private var samples: [Float] = []
    private var keeping = false
    private var peak: Float = 0

    static var devices: [AVCaptureDevice] {
        AVCaptureDevice.DiscoverySession(deviceTypes: [.microphone, .external], mediaType: .audio, position: .unspecified).devices
    }

    /// Öffnen und den Pegel mitlaufen lassen; aufgehoben wird erst nach `begin`
    func open(_ id: String) async throws {
        try await withCheckedThrowingContinuation { (done: CheckedContinuation<Void, Error>) in
            queue.async { [self] in
                do {
                    guard let device = AVCaptureDevice(uniqueID: id) ?? AVCaptureDevice.default(for: .audio) else {
                        throw APIError(422, Self.missing)
                    }
                    let input = try AVCaptureDeviceInput(device: device)
                    let output = AVCaptureAudioDataOutput()
                    output.audioSettings = [AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: Self.sampleRate, AVNumberOfChannelsKey: 1,
                                            AVLinearPCMBitDepthKey: 32, AVLinearPCMIsFloatKey: true, AVLinearPCMIsBigEndianKey: false,
                                            AVLinearPCMIsNonInterleaved: false]
                    output.setSampleBufferDelegate(self, queue: queue)
                    session.beginConfiguration()
                    session.inputs.forEach(session.removeInput)
                    session.outputs.forEach(session.removeOutput)
                    let fits = session.canAddInput(input) && session.canAddOutput(output)
                    if fits {
                        session.addInput(input)
                        session.addOutput(output)
                    }
                    session.commitConfiguration()
                    guard fits else {
                        throw APIError(422, t("Dieses Mikrofon lässt sich nicht öffnen: \(device.localizedName)", "This microphone cannot be opened: \(device.localizedName)"))
                    }
                    session.startRunning()
                    done.resume()
                } catch {
                    done.resume(throwing: error)
                }
            }
        }
    }

    static var missing: String {
        t("Kein Mikrofon gefunden. Steck eins an und versuch es noch einmal.", "No microphone found. Plug one in and try again.")
    }

    func close() {
        queue.async { [self] in if session.isRunning { session.stopRunning() } }
        lock.withLock {
            keeping = false
            samples = []
            peak = 0
        }
    }

    func begin() {
        lock.withLock {
            samples = []
            keeping = true
        }
    }

    func end() -> [Float] {
        lock.withLock {
            keeping = false
            defer { samples = [] }
            return samples
        }
    }

    /// Größter Ausschlag seit dem letzten Aufruf
    func level() -> Float {
        lock.withLock {
            defer { peak = 0 }
            return peak
        }
    }

    func captureOutput(_ output: AVCaptureOutput, didOutput buffer: CMSampleBuffer, from connection: AVCaptureConnection) {
        guard let block = CMSampleBufferGetDataBuffer(buffer) else { return }
        let count = CMBlockBufferGetDataLength(block) / MemoryLayout<Float>.size
        guard count > 0 else { return }
        var chunk = [Float](repeating: 0, count: count)
        let status = chunk.withUnsafeMutableBytes { raw in
            CMBlockBufferCopyDataBytes(block, atOffset: 0, dataLength: count * MemoryLayout<Float>.size, destination: raw.baseAddress!)
        }
        guard status == 0 else { return }
        let top = chunk.reduce(Float(0)) { max($0, abs($1)) }
        lock.withLock {
            peak = max(peak, top)
            // etwas über die Höchstlänge hinaus, der Rekorder beendet selbst
            if keeping, samples.count < Self.sampleRate * 40 { samples.append(contentsOf: chunk) }
        }
    }
}
