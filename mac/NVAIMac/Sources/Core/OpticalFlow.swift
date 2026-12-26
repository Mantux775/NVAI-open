import Foundation

/// Bewegung zwischen zwei Bildern je Bildpunkt (Farnebäck 2003), Schritt für Schritt wie OpenCVs `calcOpticalFlowFarneback` mit
/// pyr_scale 0,5, levels 3, winsize 15, iterations 3, poly_n 5, poly_sigma 1,2: So bedeuten die Schwellen des Prüfschritts auf dem
/// Mac dasselbe wie unter Windows. Bilder nacheinander geben (`next`); die Auswertung des vorigen wird wieder benutzt.
final class OpticalFlow {
    let width: Int, height: Int
    private static let n = 5, sigma = 1.2, half = 7, rounds = 3  // Fenster 15 = 2 · 7 + 1
    private let g: [Float], xg: [Float], xxg: [Float]
    private let ig11: Float, ig03: Float, ig33: Float, ig55: Float

    private struct Level {
        let w: Int, h: Int, kernel: [Float]
    }
    private let levels: [Level]
    /// je Stufe die Näherung des vorigen Bilds
    private var before: [UnsafeMutablePointer<Float>] = []
    private let count: Int

    init(width: Int, height: Int) {
        (self.width, self.height, count) = (width, height, width * height)
        let n = Self.n
        var g = [Double](repeating: 0, count: 2 * n + 1), sum = 0.0
        for x in -n...n { g[x + n] = exp(-Double(x * x) / (2 * Self.sigma * Self.sigma)); sum += g[x + n] }
        for i in g.indices { g[i] /= sum }
        self.g = g.map(Float.init)
        xg = (-n...n).map { Float(Double($0) * g[$0 + n]) }
        xxg = (-n...n).map { Float(Double($0 * $0) * g[$0 + n]) }
        var a = 0.0, b = 0.0, c = 0.0
        for y in -n...n { for x in -n...n {
            let k = g[y + n] * g[x + n], xx = Double(x * x), yy = Double(y * y)
            a += k * xx; b += k * xx * xx; c += k * xx * yy
        } }
        let det = (b - c) * (b + c - 2 * a * a)
        (ig11, ig55, ig33, ig03) = (Float(1 / a), Float(1 / c), Float((b - a * a) / det), Float(-a * (b - c) / det))

        var most = 0, scale = 1.0
        while most < 3 {
            scale *= 0.5
            if Double(width) * scale < 32 || Double(height) * scale < 32 { break }
            most += 1
        }
        levels = (0...most).reversed().map { k in
            let s = pow(0.5, Double(k)), blur = (1 / s - 1) * 0.5
            let size = max(3, Int((blur * 5).rounded(.toNearestOrEven)) | 1)
            var kernel: [Double] = [0.25, 0.5, 0.25]
            if blur > 0 {
                kernel = (0..<size).map { i in let x = Double(i - size / 2); return exp(-x * x / (2 * blur * blur)) }
                let all = kernel.reduce(0, +)
                kernel = kernel.map { $0 / all }
            }
            return Level(w: Int((Double(width) * s).rounded(.toNearestOrEven)), h: Int((Double(height) * s).rounded(.toNearestOrEven)), kernel: kernel.map(Float.init))
        }
    }

    deinit { before.forEach { $0.deallocate() } }

    /// Fluss vom vorigen Bild zu diesem (x, y je Bildpunkt); nil beim ersten
    func next(_ gray: UnsafePointer<Float>) -> [Float]? {
        let now = levels.map { l -> UnsafeMutablePointer<Float> in
            let small = shrink(gray, l), r = UnsafeMutablePointer<Float>.allocate(capacity: l.w * l.h * 5)
            small.withUnsafeBufferPointer { expand($0.baseAddress!, l.w, l.h, r) }
            return r
        }
        defer { before.forEach { $0.deallocate() }; before = now }
        guard !before.isEmpty else { return nil }
        var flow: [Float] = [], last: Level?
        for (i, l) in levels.enumerated() {
            flow = last.map { Self.enlarge(flow, $0, l) } ?? [Float](repeating: 0, count: l.w * l.h * 2)
            var m = [Float](repeating: 0, count: l.w * l.h * 5)
            flow.withUnsafeMutableBufferPointer { f in
                m.withUnsafeMutableBufferPointer { m in
                    matrices(before[i], now[i], f.baseAddress!, m.baseAddress!, l.w, l.h)
                    for k in 0..<Self.rounds {
                        update(f.baseAddress!, m.baseAddress!, l.w, l.h)
                        if k < Self.rounds - 1 { matrices(before[i], now[i], f.baseAddress!, m.baseAddress!, l.w, l.h) }
                    }
                }
            }
            last = l
        }
        return flow
    }

    /// Weichzeichnen und verkleinern (GaussianBlur mit gespiegeltem Rand, dann bilinear)
    private func shrink(_ src: UnsafePointer<Float>, _ l: Level) -> [Float] {
        let w = width, h = height, k = l.kernel, r = k.count / 2
        var mid = [Float](repeating: 0, count: count), out = mid
        func mirror(_ i: Int, _ n: Int) -> Int { i < 0 ? -i : i >= n ? 2 * n - 2 - i : i }
        mid.withUnsafeMutableBufferPointer { mid in
            for y in 0..<h {
                let s = src + y * w, d = mid.baseAddress! + y * w
                for x in 0..<w {
                    var sum: Float = 0
                    if x >= r && x < w - r { for j in 0..<k.count { sum += k[j] * s[x + j - r] } } else { for j in 0..<k.count { sum += k[j] * s[mirror(x + j - r, w)] } }
                    d[x] = sum
                }
            }
            out.withUnsafeMutableBufferPointer { out in
                for y in 0..<h {
                    let d = out.baseAddress! + y * w
                    for j in 0..<k.count {
                        let s = mid.baseAddress! + mirror(y + j - r, h) * w, f = k[j]
                        for x in 0..<w { d[x] += f * s[x] }
                    }
                }
            }
        }
        return l.w == w && l.h == h ? out : Self.resize(out, w, h, 1, l.w, l.h)
    }

    /// Bilinear wie cv::resize
    private static func resize(_ src: [Float], _ w: Int, _ h: Int, _ channels: Int, _ dw: Int, _ dh: Int) -> [Float] {
        func steps(_ from: Int, _ to: Int) -> [(Int, Float)] {
            let s = Double(from) / Double(to)
            return (0..<to).map { i in
                let f = (Double(i) + 0.5) * s - 0.5, a = Int(floor(f))
                return a < 0 ? (0, 0) : a >= from - 1 ? (from - 1, 0) : (a, Float(f - Double(a)))
            }
        }
        let xs = steps(w, dw), ys = steps(h, dh)
        var out = [Float](repeating: 0, count: dw * dh * channels)
        src.withUnsafeBufferPointer { src in
            for (y, v) in ys.enumerated() {
                let a = v.0 * w, b = min(v.0 + 1, h - 1) * w
                for (x, u) in xs.enumerated() {
                    let p = u.0, q = min(u.0 + 1, w - 1)
                    for c in 0..<channels {
                        let top = src[(a + p) * channels + c] * (1 - u.1) + src[(a + q) * channels + c] * u.1
                        let low = src[(b + p) * channels + c] * (1 - u.1) + src[(b + q) * channels + c] * u.1
                        out[(y * dw + x) * channels + c] = top * (1 - v.1) + low * v.1
                    }
                }
            }
        }
        return out
    }

    private static func enlarge(_ flow: [Float], _ from: Level, _ to: Level) -> [Float] {
        resize(flow, from.w, from.h, 2, to.w, to.h).map { $0 * 2 }
    }

    /// Jede Umgebung als quadratische Fläche (FarnebackPolyExp)
    private func expand(_ src: UnsafePointer<Float>, _ w: Int, _ h: Int, _ dst: UnsafeMutablePointer<Float>) {
        let n = Self.n, store = UnsafeMutablePointer<Float>.allocate(capacity: (w + 2 * n) * 3), row = store + n * 3
        defer { store.deallocate() }
        for y in 0..<h {
            let own = src + y * w, g0 = g[n]
            for x in 0..<w { row[x * 3] = own[x] * g0; row[x * 3 + 1] = 0; row[x * 3 + 2] = 0 }
            for k in 1...n {
                let a = src + max(y - k, 0) * w, b = src + min(y + k, h - 1) * w
                let g0 = g[n + k], g1 = xg[n + k], g2 = xxg[n + k]
                for x in 0..<w {
                    let p = a[x] + b[x]
                    row[x * 3] += g0 * p; row[x * 3 + 1] += g1 * (b[x] - a[x]); row[x * 3 + 2] += g2 * p
                }
            }
            for x in 0..<(n * 3) { row[-1 - x] = row[2 - x]; row[w * 3 + x] = row[w * 3 + x - 3] }
            let d = dst + y * w * 5
            for x in 0..<w {
                let c = row + x * 3
                var b1 = c[0] * g0, b2: Float = 0, b3 = c[1] * g0, b4: Float = 0, b5 = c[2] * g0, b6: Float = 0
                for k in 1...n {
                    let r = c + k * 3, l = c - k * 3, gk = g[n + k], xk = xg[n + k], both = r[0] + l[0]
                    b1 += both * gk; b4 += both * xxg[n + k]; b2 += (r[0] - l[0]) * xk
                    b3 += (r[1] + l[1]) * gk; b6 += (r[1] - l[1]) * xk; b5 += (r[2] + l[2]) * gk
                }
                let o = d + x * 5
                o[1] = b2 * ig11; o[0] = b3 * ig11; o[3] = b1 * ig03 + b4 * ig33; o[2] = b1 * ig03 + b5 * ig33; o[4] = b6 * ig55
            }
        }
    }

    private static let border: [Float] = [0.14, 0.14, 0.4472, 0.4472, 0.4472]

    /// FarnebackUpdateMatrices
    private func matrices(_ r0: UnsafePointer<Float>, _ r1: UnsafePointer<Float>, _ flow: UnsafePointer<Float>, _ m: UnsafeMutablePointer<Float>, _ w: Int, _ h: Int) {
        let step = w * 5
        for y in 0..<h {
            for x in 0..<w {
                let i = y * w + x, dx = flow[i * 2], dy = flow[i * 2 + 1], a = r0 + i * 5
                var fx = Float(x) + dx, fy = Float(y) + dy
                let bx = floor(fx), by = floor(fy)
                fx -= bx; fy -= by
                var r2: Float = 0, r3: Float = 0, r4 = a[2], r5 = a[3], r6 = a[4] * 0.5
                if bx >= 0, by >= 0, bx < Float(w - 1), by < Float(h - 1) {
                    let p = r1 + Int(by) * step + Int(bx) * 5
                    let k0 = (1 - fx) * (1 - fy), k1 = fx * (1 - fy), k2 = (1 - fx) * fy, k3 = fx * fy
                    r2 = k0 * p[0] + k1 * p[5] + k2 * p[step] + k3 * p[step + 5]
                    r3 = k0 * p[1] + k1 * p[6] + k2 * p[step + 1] + k3 * p[step + 6]
                    let s4 = k0 * p[2] + k1 * p[7] + k2 * p[step + 2] + k3 * p[step + 7]
                    let s5 = k0 * p[3] + k1 * p[8] + k2 * p[step + 3] + k3 * p[step + 8]
                    let s6 = k0 * p[4] + k1 * p[9] + k2 * p[step + 4] + k3 * p[step + 9]
                    r4 = (a[2] + s4) * 0.5; r5 = (a[3] + s5) * 0.5; r6 = (a[4] + s6) * 0.25
                }
                r2 = (a[0] - r2) * 0.5 + r4 * dy + r6 * dx
                r3 = (a[1] - r3) * 0.5 + r6 * dy + r5 * dx
                if x < 5 || x >= w - 5 || y < 5 || y >= h - 5 {
                    var s: Float = 1
                    if x < 5 { s *= Self.border[x] }
                    if x >= w - 5 { s *= Self.border[w - x - 1] }
                    if y < 5 { s *= Self.border[y] }
                    if y >= h - 5 { s *= Self.border[h - y - 1] }
                    r2 *= s; r3 *= s; r4 *= s; r5 *= s; r6 *= s
                }
                let o = m + i * 5
                o[0] = r4 * r4 + r6 * r6; o[1] = (r4 + r5) * r6; o[2] = r5 * r5 + r6 * r6; o[3] = r4 * r2 + r6 * r3; o[4] = r6 * r2 + r5 * r3
            }
        }
    }

    /// FarnebackUpdateFlow_Blur: gleitende Summe über das Fenster, daraus die Verschiebung
    private func update(_ flow: UnsafeMutablePointer<Float>, _ m: UnsafePointer<Float>, _ w: Int, _ h: Int) {
        let r = Self.half, scale = 1.0 / Double((2 * r + 1) * (2 * r + 1)), pad = (r + 1) * 5, all = w * 5
        let store = UnsafeMutablePointer<Double>.allocate(capacity: all + 2 * pad), v = store + pad
        defer { store.deallocate() }
        for x in 0..<all { v[x] = Double(m[x]) * Double(r + 2) }
        for y in 1..<r {
            let s = m + min(y, h - 1) * all
            for x in 0..<all { v[x] += Double(s[x]) }
        }
        for y in 0..<h {
            let out = m + max(y - r - 1, 0) * all, new = m + min(y + r, h - 1) * all
            for x in 0..<all { v[x] += Double(new[x] - out[x]) }
            for x in 0..<pad { v[-1 - x] = v[4 - x]; v[all + x] = v[all + x - 5] }
            var a = v[0] * Double(r + 2), b = v[1] * Double(r + 2), c = v[2] * Double(r + 2), d = v[3] * Double(r + 2), e = v[4] * Double(r + 2)
            for x in 1..<r { a += v[x * 5]; b += v[x * 5 + 1]; c += v[x * 5 + 2]; d += v[x * 5 + 3]; e += v[x * 5 + 4] }
            let f = flow + y * w * 2
            for x in 0..<w {
                let p = v + (x + r) * 5, q = v + (x - r) * 5 - 5
                a += p[0] - q[0]; b += p[1] - q[1]; c += p[2] - q[2]; d += p[3] - q[3]; e += p[4] - q[4]
                let g11 = a * scale, g12 = b * scale, g22 = c * scale, h1 = d * scale, h2 = e * scale
                let idet = 1 / (g11 * g22 - g12 * g12 + 1e-3)
                f[x * 2] = Float((g11 * h2 - g12 * h1) * idet)
                f[x * 2 + 1] = Float((g22 * h1 - g12 * h2) * idet)
            }
        }
    }
}
