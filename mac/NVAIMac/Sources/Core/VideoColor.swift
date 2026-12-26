import AVFoundation
import CoreImage

/// Farben von Videobildern (seit 1.12.1). Ein Bild aus einem Video trägt den Farbraum BT.709; Core Image rechnete es beim Lesen
/// nach sRGB um, geschrieben wurde es wieder als BT.709. Im Export kamen Mitteltöne dadurch heller heraus (128 → 139), und das
/// letzte Bild eines Clips war als Startbild des nächsten zu hell. Jetzt bleiben die Werte, wie sie im Video stehen, so rechnet
/// auch die Windows-Fassung. HDR und BT.2020 (iPhone) wandelt weiter Core Image.
enum VideoColor {
    static let sRGB = CGColorSpace(name: CGColorSpace.sRGB)!
    /// So zeigen macOS und seine Abspieler ein Video in BT.709
    static let shown = CGColorSpace(name: CGColorSpace.coreMedia709)!

    /// Farbangaben für AVAssetWriter
    static let tags: [String: Any] = [AVVideoColorPrimariesKey: AVVideoColorPrimaries_ITU_R_709_2,
                                      AVVideoTransferFunctionKey: AVVideoTransferFunction_ITU_R_709_2,
                                      AVVideoYCbCrMatrixKey: AVVideoYCbCrMatrix_ITU_R_709_2]

    /// Videobild mit unveränderten Werten
    static func image(_ buffer: CVPixelBuffer) -> CIImage {
        CIImage(cvPixelBuffer: buffer, options: plain(buffer) ? [.colorSpace: sRGB] : nil)
    }

    private static func plain(_ buffer: CVPixelBuffer) -> Bool {
        func tag(_ key: CFString) -> String? { CVBufferCopyAttachment(buffer, key, nil) as? String }
        if let p = tag(kCVImageBufferColorPrimariesKey), p == (kCVImageBufferColorPrimaries_ITU_R_2020 as String) || p == (kCVImageBufferColorPrimaries_P3_D65 as String) {
            return false
        }
        guard let f = tag(kCVImageBufferTransferFunctionKey) else { return true }
        return ![kCVImageBufferTransferFunction_SMPTE_ST_2084_PQ, kCVImageBufferTransferFunction_ITU_R_2100_HLG, kCVImageBufferTransferFunction_Linear]
            .contains { f == ($0 as String) }
    }

    /// Einzelbild aus einem Video (AVAssetImageGenerator) als gewöhnliches Bild mit denselben Werten
    static func still(_ image: CGImage) -> CGImage {
        guard let name = image.colorSpace?.name, name == CGColorSpace.coreMedia709 || name == CGColorSpace.itur_709 else { return image }
        return image.copy(colorSpace: sRGB) ?? image
    }
}
