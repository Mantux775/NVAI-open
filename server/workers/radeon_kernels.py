"""Prüft NVAI-opens eigene Rechenkerne auf einer Radeon, bevor ComfyUI sie benutzt (seit 1.18.0).

Die Kerne (nvai/comfy_nodes/nvai_ltx_decode.py und nvai_ltx_fast.py) sind auf GeForce-Karten gemessen. Für Radeons ab RDNA 3 sind sie übersetzt und in einem Emulator
nachgerechnet, eine echte Karte hatten wir nicht. Deshalb rechnet jeder Zuschnitt hier einmal auf der Karte, in einem eigenen Prozess: Stürzt dabei
etwas ab, ist kein Clip verloren. Geprüft wird gegen den Prozessor in FP32, danach die Zeit gemessen; der schnellste richtige Zuschnitt gilt. Jeder
Start rechnet nur Millisekunden, denn Windows setzt den Grafiktreiber zurück, wenn einer über 2 s braucht. Die Kerne der Blöcke (blocks) haben einen
festen Zuschnitt; bestehen sie nicht, bleibt das schnelle Dekodieren trotzdem frei.

Aufruf (nvai/radeon_kernels.py, mit dem Python von ComfyUI):  python radeon_kernels.py <nvai_ltx_decode.py> <ergebnis.json> <Schlüssel>
Der Schlüssel (Karte, Treiber, Pakete) steht im Ergebnis, step sagt bei einem Absturz, woran. --cuda: dasselbe auf einer GeForce, nur für Tests.
"""
import importlib.util
import json
import math
import os
import sys
import time
import types

BEGAN = time.time()
ENOUGH_DB = 55.0      # so nah an der genauen Rechnung muss ein Kern liegen; im Emulator waren es 66 bis 88 dB
SHORT_S = 0.15        # so lange darf ein Start im Betrieb höchstens rechnen
MOST_POINTS = 1 << 22
DEADLINE_S = 150      # danach keine weiteren Zuschnitte: Was bis dahin geprüft ist, genügt


class Layer:
    """Eine Schicht, so weit die Startstellen der Blöcke sie brauchen"""

    def __init__(self, weight, bias):
        self.weight, self.bias = weight, bias


class PlainWeight:
    """Steht für comfy.ops.CastBiasWeightContext: Gewicht und Bias liegen hier schon auf der Karte."""

    def __init__(self, linear, *_, **__):
        self.linear = linear

    def __enter__(self):
        return self.linear.weight, self.linear.bias

    def __exit__(self, *_):
        return None


def load_node(path):
    """Eine Knotendatei ohne ComfyUI laden: Gebraucht werden nur ihre Kerne."""
    for name in ("comfy", "comfy.model_management", "comfy.utils", "comfy.ops"):
        sys.modules.setdefault(name, types.ModuleType(name))
        if "." in name:
            setattr(sys.modules["comfy"], name.split(".")[1], sys.modules[name])
    sys.modules["comfy.ops"].CastBiasWeightContext = PlainWeight
    sys.modules["comfy.ops"].QuantizedTensor = type("QuantizedTensor", (), {})
    spec = importlib.util.spec_from_file_location(os.path.splitext(os.path.basename(path))[0], path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    node_path, out_path = sys.argv[1], sys.argv[2]
    result = {"ok": False, "key": sys.argv[3] if len(sys.argv) > 3 else "", "step": "import", "tried": [], "shapes": {}, "most": {}, "rates": {}, "blocks": False}

    def save(**more):
        result.update(more, seconds=round(time.time() - BEGAN, 1))
        with open(out_path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(result, f, indent=1)
        os.replace(out_path + ".tmp", out_path)

    save()
    import torch
    import triton

    if not torch.cuda.is_available():
        save(error="PyTorch sees no graphics card")
        return 1
    props = torch.cuda.get_device_properties(0)
    arch = getattr(props, "gcnArchName", "").split(":")[0]
    save(card=props.name, arch=arch, torch=torch.__version__, hip=getattr(torch.version, "hip", None), triton=triton.__version__)
    if not arch.startswith(("gfx11", "gfx12")) and "--cuda" not in sys.argv:
        save(error=f"no matrix units: {arch or props.name}")
        return 1
    node = load_node(node_path)
    if node.triton is None:
        save(error="Triton could not be loaded")
        return 1
    device, D, HID, WINDOW = torch.device("cuda:0"), 256, 1024, (11, 11, 11)
    PT, PH = 8, 12
    torch.manual_seed(5)
    dev = lambda x: x.to(device).contiguous()
    # Werte in der Größe wie im Decoder; die Gewichte sind klein, damit FP16 nicht überläuft
    weight, bias = (torch.randn(D, D) * 0.06).half(), torch.randn(D) * 0.1
    norm = 1 + torch.randn(D) * 0.1, torch.randn(D) * 0.05
    scale = torch.rand(64) * 0.125 + 0.05
    gate, up, down = (torch.randn(D, HID) * 0.06).half(), (torch.randn(D, HID) * 0.06).half(), (torch.randn(HID, D) * 0.03).half()
    on = {k: tuple(dev(x) for x in v) for k, v in
          {"weight": (weight, bias), "norm": norm, "scale": (scale,), "mlp": (gate, up, down)}.items()}
    rms = lambda x: (x.square().mean(-1, keepdim=True) + 1e-6).rsqrt()

    def tables(T, H, W):
        """Drehung je Achse wie in fast_tile"""
        return [torch.stack([a.cos(), a.sin()], -1).contiguous() for a in
                (torch.arange(n).float()[:, None] * 10000.0 ** (-torch.arange(p).float() / p)[None] for n, p in ((T, PT), (H, PH), (W, 32 - PT - PH)))]

    def distance(ours, exact):
        ours, exact = ours.float().cpu(), exact.float()
        if not bool(torch.isfinite(ours).all()):
            return -math.inf
        return float(20 * torch.log10(exact.abs().max() / (ours - exact).square().mean().sqrt().clamp_min(1e-12)))

    # Je Kern: data(T, H, W) legt Werte an, run rechnet auf der Karte und gibt das Ergebnis, exact rechnet die Zeilen `rows` auf dem Prozessor
    def add_case(T, H, W):
        n = T * H * W
        a, x = torch.randn(n, D).half(), (torch.randn(n, D) * 3).bfloat16()
        ga, gx = dev(a), dev(x)

        def run(k):
            out = gx.clone()
            k.add(ga, on["weight"], out, n)
            return out
        return run, lambda r: x[r].float() + a[r].float() @ weight.float() + bias

    def head_case(T, H, W, turned):
        n = T * H * W
        x = (torch.randn(n, D) * 3).bfloat16()
        gx, rope = dev(x), tables(T, H, W)
        grope = [dev(r) for r in rope]

        def run(k):
            out = torch.empty((n, D), dtype=torch.float16, device=device)
            k.head(gx, on["norm"], on["weight"], on["scale"][0], grope, out, 0, T, H, W, turned)
            return out

        def exact(r):
            v = x[r].float()
            s = (v * rms(v) * norm[0] + norm[1]) @ weight.float() + bias
            if not turned:
                return s
            s = s.view(len(r), 4, 64)
            s = s * rms(s) * scale
            f = torch.cat([rope[0][r // (H * W)], rope[1][r // W % H], rope[2][r % W]], 1)[:, None]
            a, b = s[..., ::2], s[..., 1::2]
            return torch.stack([a * f[..., 0] - b * f[..., 1], a * f[..., 1] + b * f[..., 0]], -1).reshape(len(r), D)
        return run, exact

    def mlp_case(T, H, W):
        n = T * H * W
        x = (torch.randn(n, D) * 3).bfloat16()
        gx = dev(x)

        def run(k):
            out = gx.clone()
            k.mlp(out, on["norm"], on["mlp"], n)
            return out

        def exact(r):
            v = x[r].float()
            y = v * rms(v) * norm[0] + norm[1]
            return v + (torch.nn.functional.silu(y @ gate.float()) * (y @ up.float())) @ down.float()
        return run, exact

    def attention_case(T, H, W):
        n, window = T * H * W, tuple(min(w, s) for w, s in zip(WINDOW, (T, H, W)))
        q, k_, v = (torch.randn(n, D) * 0.35).half(), (torch.randn(n, D) * 0.9).half(), torch.randn(n, D).half()
        gq, gk, gv = dev(q), dev(k_), dev(v)

        def run(k):
            out = gq.clone()
            k.attention(out, gk, gv, T, H, W, 0, T, T, window)
            return out

        def exact(rows):
            keys, values, out = k_.view(T, H, W, 4, 64).float(), v.view(T, H, W, 4, 64).float(), []
            at = lambda p, size, most: min(max(p - size // 2, 0), most - size)
            for r in rows.tolist():
                a, b, c = at(r // (H * W), window[0], T), at(r // W % H, window[1], H), at(r % W, window[2], W)
                part = lambda e: e[a:a + window[0], b:b + window[1], c:c + window[2]].reshape(-1, 4, 64)
                near = torch.einsum("hd,nhd->nh", q[r].view(4, 64).float(), part(keys)).softmax(0)
                out.append(torch.einsum("nh,nhd->hd", near, part(values)).reshape(-1))
            return torch.stack(out)
        return run, exact

    def seconds(run, kernels):
        torch.cuda.synchronize(device)
        began = time.perf_counter()
        out = run(kernels)
        torch.cuda.synchronize(device)
        return out, time.perf_counter() - began

    def right(entry, cases) -> float:
        """Ein Zuschnitt klein gerechnet und mit der genauen Rechnung verglichen; gibt Sekunden je Punkt (grob), wirft bei einem falschen Ergebnis"""
        name, kernels = entry["kernel"], node.Kernels({**node.SHAPES, entry["kernel"]: entry["shape"]})
        took = 0.0
        for case in cases:
            T, H, W = 13, 14, 18
            run, exact = case(T, H, W)
            out, _ = seconds(run, kernels)  # übersetzt beim ersten Mal
            rows = torch.randperm(T * H * W)[:96 if name == "attention" else 2048]
            entry["db"] = round(min(entry.get("db", math.inf), distance(out[rows.to(device)], exact(rows))), 1)
            if not entry["db"] >= ENOUGH_DB:
                raise ArithmeticError(f"only {entry['db']} dB")
            _, t = seconds(run, kernels)
            took = max(took, t / (T * H * W))
        return took

    def measure(entries, cases, took):
        """Zeiten der richtigen Zuschnitte mit so vielen Punkten, dass ein Start rund 40 ms rechnet (höchstens 24 x 96 x 160). Reihum in drei
        Runden, je Zuschnitt zählt die schnellste: Die Karte taktet erst unter Last hoch, sonst schnitte der erste am schlechtesten ab."""
        points = min(24 * 96 * 160, int(0.04 / max(took, 1e-10)))
        H, W = (48, 64) if points < 12 * 96 * 160 else (96, 160)
        T = max(12, points // (H * W))
        best = [[math.inf] * len(cases) for _ in entries]
        for c, case in enumerate(cases):
            run, _ = case(T, H, W)
            for turn in range(4):
                for i, entry in enumerate(entries):
                    _, t = seconds(run, node.Kernels({**node.SHAPES, entry["kernel"]: entry["shape"]}))
                    if turn:
                        best[i][c] = min(best[i][c], t / (T * H * W))
        for entry, times in zip(entries, best):
            entry["ns"] = round(1e9 * sum(times) / len(times), 2)
            entry["rate"] = round(1 / max(times))

    plan = {"add": [add_case], "head": [lambda *s: head_case(*s, True), lambda *s: head_case(*s, False)], "mlp": [mlp_case],
            "attention": [attention_case]}
    for name, cases in plan.items():
        good, took, why = [], 0.0, ""
        for i, shape in enumerate(node.RADEON_SHAPES[name]):
            if good and time.time() - BEGAN > DEADLINE_S:
                break
            entry = {"kernel": name, "shape": shape}
            result["tried"].append(entry)
            save(step=f"{name} {i + 1}/{len(node.RADEON_SHAPES[name])}")  # stürzt es jetzt ab, steht hier, woran
            try:
                took = max(took, right(entry, cases))
                good.append(entry)
            except Exception as e:  # dieser Zuschnitt läuft hier nicht, der nächste vielleicht
                why = entry["error"] = f"{type(e).__name__}: {e}"[:400]
            torch.cuda.empty_cache()
        if not good:
            save(error=f"{name}: {why}"[:500])
            return 1
        save(step=f"{name}: time")
        measure(good, cases, took)
        torch.cuda.empty_cache()
        best = max(good, key=lambda e: e["rate"])
        result["shapes"][name], result["rates"][name] = best["shape"], best["rate"]
        result["most"][name] = int(max(1 << 14, min(MOST_POINTS, best["rate"] * SHORT_S)))
    try:
        check_blocks(torch, device, distance, lambda what: save(step=f"blocks {what}"), result)
        result["blocks"] = True
    except Exception as e:
        result["blocks_error"] = f"{type(e).__name__}: {e}"[:400]
    save(ok=True, step="done")
    return 0


def check_blocks(torch, device, distance, tell, result) -> None:
    """Die Kerne der LTX-Blöcke, so wie nvai_ltx_fast.Block sie startet, mit echter Breite gegen den Prozessor. Wirft beim ersten falschen."""
    from contextlib import nullcontext
    os.environ["NVAI_RADEON_TEST"] = "1"  # mit --cuda derselbe Zuschnitt wie auf einer Radeon
    node = load_node(os.path.join(os.path.dirname(sys.argv[1]), "nvai_ltx_fast.py"))
    bf, D, N, RANK, HEAD = torch.bfloat16, 4096, 2100, 64, 128
    dev = lambda x: x.to(device).contiguous()
    linear = Layer(dev((torch.randn(32, D) * 0.02).to(bf)), dev((torch.randn(32) * 0.1).to(bf)))
    block = object.__new__(node.Block)
    block.ways, block.side, block.scales, block.found = {linear: 2}, node.Beside(), {}, {}
    x, out = (torch.randn(N, D) * 3).to(bf), (torch.randn(N, D) * 2).to(bf)
    n, s, g = 1 + torch.randn(3, D) * 0.1, torch.randn(3, D) * 0.05, torch.randn(3, D) * 0.3
    at = torch.randint(0, 3, (N,)).int()
    down, up, factor = (torch.randn(RANK, D) / D ** 0.5).half(), (torch.randn(D, RANK) * 0.3).half(), 0.7
    rows = torch.randperm(N)[:512]
    norm, level, X = tuple(dev(v) for v in (n, s, at)), at[rows].long(), x[rows].float()
    size = (X.square().mean(1, keepdim=True) + 1e-6).rsqrt()

    def near(name, ours, exact):
        found = round(distance(ours[rows.to(device)], exact), 1)
        result["tried"].append({"kernel": name, "db": found})
        if not found >= ENOUGH_DB:
            raise ArithmeticError(f"{name}: only {found} dB")

    tell("step")
    block.side.now[linear] = dev(down), dev(up), factor
    into = node._Input(N, D, 2, device)
    into.data.copy_(dev(x))
    low = block.side.low(linear, into)
    low_exact = (X * 0.125) @ down.float().T
    near("down", low[0], low_exact)
    beside = low_exact @ up.float().T * factor * 8.0
    y = dev(x)
    r = block.step(y, (dev(out), dev(g), norm[2], low))
    added = X + (out[rows].float() + beside) * g[level]
    near("step", y, added)
    near("step norm", r[:, None], (added.to(bf).float().square().mean(1, keepdim=True) + 1e-6).rsqrt())
    near("beside", block.full(into, linear, lambda _: dev(out)), out[rows].float() + beside)
    tell("modulated")
    into, r = block.modulated(dev(x), norm, None, linear)
    mod = X * size * n[level] + s[level]
    near("modulated", into.data, mod)
    near("gates", block.gates(dev(x), norm, r, linear), 2 * torch.sigmoid(mod.to(bf).float() @ linear.weight.float().cpu().T + linear.bias.float().cpu()))
    tell("rope")
    weight = (1 + torch.randn(D) * 0.1).to(bf)
    part = types.SimpleNamespace(cast_weight=lambda _: nullcontext((dev(weight), None)))
    plain = X * (X.square().mean(1, keepdim=True) + 1e-5).rsqrt() * weight.float()
    near("rms", block.rope(dev(x), part, None, dev(torch.zeros_like(x))), plain)
    axes, rates = 3, torch.rand(D // 2 // 3) * 50
    turn = node.Turn(dev(rates), dev(torch.rand(N, axes) * 2 - 1), D // 2 - rates.numel() * axes, HEAD)
    table = turn.table(slice(None)).cpu()[rows]
    a, b = plain.view(len(rows), D // HEAD, 2, HEAD // 2).unbind(2)
    turned = torch.stack([a * table[..., 0, 0] + b * table[..., 0, 1], a * table[..., 1, 0] + b * table[..., 1, 1]], 2).reshape(len(rows), D)
    near("turn", block.rope(dev(x), part, turn, dev(torch.zeros_like(x))), turned)
    near("rope", block.rope(dev(x), part, (turn.table(slice(None))[None].to(bf), True), dev(torch.zeros_like(x))), turned)
    tell("value")
    gates = torch.rand(N, D // HEAD) * 2
    near("value", block.value(dev(x), dev(gates), HEAD, False, linear).data, X * gates[rows].repeat_interleave(HEAD, 1))
    for name, extra in (("gelu", None), ("gelu with LoRA", low)):
        v = X + (beside if extra else 0)
        near(name, block.value(dev(x), dev(gates), HEAD, True, linear, extra).data, torch.nn.functional.gelu(v, approximate="tanh"))


if __name__ == "__main__":
    sys.exit(main())
