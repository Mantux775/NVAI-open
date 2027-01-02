"""NVAI-open: Qwen-Image, FLUX 3 und Krea 2 schneller (seit 1.16.0), dieselbe Rechnung mit weniger Wegen durch den Speicher.

Gemessen auf einer RTX 5060 Ti (NVFP4): In einem Block von Qwen-Image (28,8 ms) brauchten die Matrizen 5 ms, die Aufmerksamkeit 13 ms und kleine
Zwischenschritte in 133 Aufrufen den Rest. Hier normiert, moduliert und wandelt je ein Kern in einem Durchgang nach FP4. Krea 2 rechnet drei
Matrizen je Block unkomprimiert, das war dort die halbe Zeit: Mit Summen in fp16 statt fp32 schafft eine GeForce-Karte sie doppelt so schnell. RTX 30 und 40
haben keine Rechenwerke für FP4 und rechnen dieselbe Datei ganz unkomprimiert, dort gilt das für alle Matrizen. In INT8-Dateien rechnet ComfyUI die Matrizen,
alles dazwischen und die Aufmerksamkeit machen die Kerne hier.

Qwen-Image tauscht seine Blöcke über patches_replace, FLUX 3 und Krea 2 haben diese Schnittstelle nicht, dort ersetzt ein Objekt-Patch die Funktion des
Blocks. Eine LoRA rechnet neben den Gewichten (nvai_ltx_fast.Beside). Der erste Block läuft zur Probe auch durch ComfyUI. Passt etwas nicht (andere
Karte, kein Triton, anderes Format, Ausnahme, Probe zu weit weg), rechnet ComfyUI wie bisher.
"""
import importlib.util
import logging
import os
import sys
import uuid

import torch

import comfy.model_management as mm
import comfy.ops


def _shared():
    """Kerne und Hilfen aus nvai_ltx_fast.py daneben, unter dem Namen, unter dem auch ComfyUI die Datei lädt"""
    name = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nvai_ltx_fast")
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, name + ".py")
        sys.modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[name])
    return sys.modules[name]


F = _shared()
triton, _up = F.triton, F._up
LOG = logging.getLogger("nvai")

if triton is not None:
    import triton.language as tl
    _store_fp4, _store_half, _room = F._store_fp4, F._store_half, F._room

    @triton.jit
    def _part(x_ptr, o_ptr, u_ptr, g_ptr, row, level, c, inside, D: tl.constexpr, ADD: tl.constexpr):
        """Ein Drittel der Zeilen, dabei x += (o + u) * g"""
        at = row.to(tl.int64)[:, None] * D + c[None, :]
        x = tl.load(x_ptr + at, mask=inside, other=0.0).to(tl.float32)
        if ADD > 0:
            o = tl.load(o_ptr + at, mask=inside, other=0.0).to(tl.float32)
            if ADD > 1:
                o += tl.load(u_ptr + at, mask=inside, other=0.0).to(tl.float32)
            y = (x + o * tl.load(g_ptr + level[:, None] + c[None, :], mask=inside, other=0.0)).to(x_ptr.dtype.element_ty)
            tl.store(x_ptr + at, y, mask=inside)
            x = y.to(tl.float32)
        return x

    @triton.jit
    def _size(x, mean, r, n_ptr, s_ptr, level, c, inside):
        t = level[:, None] + c[None, :]
        return tl.max(tl.abs((x - mean[:, None]) * r[:, None] * tl.load(n_ptr + t, mask=inside, other=0.0) + tl.load(s_ptr + t, mask=inside, other=0.0)), 1)

    @triton.jit
    def k_ready(x_ptr, o_ptr, u_ptr, g_ptr, n_ptr, s_ptr, i_ptr, m_ptr, r_ptr, top_ptr, N, eps, D: tl.constexpr, T: tl.constexpr, ADD: tl.constexpr,
                NORM: tl.constexpr, MEAN: tl.constexpr, M: tl.constexpr):
        """x += (o + u) * g; je Zeile Mittel und Kehrwert der Streuung; größter Betrag von norm(x) * n + s"""
        row = tl.program_id(0) * M + tl.arange(0, M)
        inside = (row < N)[:, None]
        level = tl.load(i_ptr + row, mask=row < N, other=0) * D
        c0 = tl.arange(0, T)
        a = _part(x_ptr, o_ptr, u_ptr, g_ptr, row, level, c0, inside, D, ADD)
        b = _part(x_ptr, o_ptr, u_ptr, g_ptr, row, level, c0 + T, inside, D, ADD)
        c = _part(x_ptr, o_ptr, u_ptr, g_ptr, row, level, c0 + 2 * T, inside, D, ADD)
        if NORM:
            mean = tl.zeros((M,), dtype=tl.float32)
            if MEAN:
                mean = (tl.sum(a, 1) + tl.sum(b, 1) + tl.sum(c, 1)) / D
            total = tl.sum(a * a, 1) + tl.sum(b * b, 1) + tl.sum(c * c, 1)
            r = tl.math.rsqrt(total / D - mean * mean + eps)
            most = tl.maximum(tl.maximum(_size(a, mean, r, n_ptr, s_ptr, level, c0, inside), _size(b, mean, r, n_ptr, s_ptr, level, c0 + T, inside)),
                              _size(c, mean, r, n_ptr, s_ptr, level, c0 + 2 * T, inside))
            tl.store(m_ptr + row, mean, mask=row < N)
            tl.store(r_ptr + row, r, mask=row < N)
            tl.store(top_ptr + tl.program_id(0), tl.max(tl.where(row < N, most, 0.0), 0))

    @triton.jit
    def k_modulated(x_ptr, n_ptr, s_ptr, i_ptr, m_ptr, r_ptr, scale_ptr, q_ptr, b_ptr, N, D: tl.constexpr, C: tl.constexpr, M: tl.constexpr,
                    FP4: tl.constexpr):
        """norm(x) * n + s als FP4 (1), als fp16 mit einem Maß je Stück (0) oder unverändert für ComfyUIs Schichten (2)"""
        row = tl.program_id(0) * M + tl.arange(0, M)
        inside = (row < N)[:, None]
        c0 = tl.program_id(1) * C
        c = c0 + tl.arange(0, C)[None, :]
        t = tl.load(i_ptr + row, mask=row < N, other=0)[:, None] * D + c
        x = tl.load(x_ptr + row.to(tl.int64)[:, None] * D + c, mask=inside, other=0.0).to(tl.float32)
        x = (x - tl.load(m_ptr + row, mask=row < N, other=0.0)[:, None]) * tl.load(r_ptr + row, mask=row < N, other=0.0)[:, None]
        y = x * tl.load(n_ptr + t, mask=inside, other=0.0) + tl.load(s_ptr + t, mask=inside, other=0.0)
        if FP4 == 1:
            _store_fp4(y, q_ptr, b_ptr, tl.load(scale_ptr), row, c0, inside, D, C, M)
        elif FP4 == 0:
            _store_half(y, q_ptr, b_ptr + tl.program_id(0) * (D // C) + tl.program_id(1), row.to(tl.int64)[:, None] * D + c, inside)
        else:
            tl.store(q_ptr + row.to(tl.int64)[:, None] * D + c, y.to(q_ptr.dtype.element_ty), mask=inside)

    @triton.jit
    def _bent(x_ptr, y_ptr, row, c, inside, D: tl.constexpr, HOW: tl.constexpr):
        """0: x; 1: gelu(x); 2: silu(x) * y, beide Hälften einer Zeile von x; 3: silu(x) * y; 4: x * sigmoid(y)"""
        at = row.to(tl.int64)[:, None] * (2 * D if HOW == 2 else D) + c[None, :]
        x = tl.load(x_ptr + at, mask=inside, other=0.0).to(tl.float32)
        if HOW == 1:
            x = x * tl.sigmoid(1.5957691216057308 * x * (1.0 + 0.044715 * x * x))  # (1 + tanh(z)) / 2 = sigmoid(2 z)
        elif HOW == 2:
            x = x * tl.sigmoid(x) * tl.load(x_ptr + at + D, mask=inside, other=0.0).to(tl.float32)
        elif HOW == 3:
            x = x * tl.sigmoid(x) * tl.load(y_ptr + at, mask=inside, other=0.0).to(tl.float32)
        elif HOW == 4:
            x = x * tl.sigmoid(tl.load(y_ptr + at, mask=inside, other=0.0).to(tl.float32))
        return x

    @triton.jit
    def k_most(x_ptr, y_ptr, top_ptr, N, grid, D: tl.constexpr, C: tl.constexpr, M: tl.constexpr, HOW: tl.constexpr):
        row = tl.program_id(0) * M + tl.arange(0, M)
        x = _bent(x_ptr, y_ptr, row, tl.program_id(1) * C + tl.arange(0, C), (row < N)[:, None], D, HOW)
        tl.store(top_ptr + tl.program_id(0) * grid + tl.program_id(1), tl.max(tl.max(tl.abs(x), 1), 0))

    @triton.jit
    def k_pack(x_ptr, y_ptr, scale_ptr, q_ptr, b_ptr, N, D: tl.constexpr, C: tl.constexpr, M: tl.constexpr, HOW: tl.constexpr, FP4: tl.constexpr):
        """Eingang einer Matrix als FP4 (1), als fp16 mit einem Maß je Stück (0) oder unverändert für ComfyUIs Schichten (2)"""
        row = tl.program_id(0) * M + tl.arange(0, M)
        inside = (row < N)[:, None]
        c0 = tl.program_id(1) * C
        c = c0 + tl.arange(0, C)
        y = _bent(x_ptr, y_ptr, row, c, inside, D, HOW)
        if FP4 == 1:
            _store_fp4(y, q_ptr, b_ptr, tl.load(scale_ptr), row, c0, inside, D, C, M)
        elif FP4 == 0:
            _store_half(y, q_ptr, b_ptr + tl.program_id(0) * (D // C) + tl.program_id(1), row.to(tl.int64)[:, None] * D + c[None, :], inside)
        else:
            tl.store(q_ptr + row.to(tl.int64)[:, None] * D + c[None, :], y.to(q_ptr.dtype.element_ty), mask=inside)

    @triton.jit
    def k_turn(x_ptr, w_ptr, p_ptr, o_ptr, N, eps, D: tl.constexpr, HD: tl.constexpr, M: tl.constexpr):
        """RMS-Norm je Kopf mit gelerntem Maß, dann die Drehung (Nachbarn bilden die Paare)"""
        row = tl.program_id(0).to(tl.int64) * M + tl.arange(0, M)
        inside = (row < N)[:, None]
        d = tl.arange(0, HD)
        at = row[:, None] * D + tl.program_id(1) * HD + d[None, :]
        x = tl.load(x_ptr + at, mask=inside, other=0.0).to(tl.float32)
        x = x * tl.math.rsqrt(tl.sum(x * x, 1) / HD + eps)[:, None] * tl.load(w_ptr + d)[None, :]
        xa, xb = tl.split(tl.reshape(x, (M, HD // 2, 2)))
        p = p_ptr + (row[:, None] * (HD // 2) + tl.arange(0, HD // 2)[None, :]) * 4
        ya = xa * tl.load(p, mask=inside, other=0.0).to(tl.float32) + xb * tl.load(p + 1, mask=inside, other=0.0).to(tl.float32)
        yb = xa * tl.load(p + 2, mask=inside, other=0.0).to(tl.float32) + xb * tl.load(p + 3, mask=inside, other=0.0).to(tl.float32)
        tl.store(o_ptr + at, tl.reshape(tl.join(ya, yb), (M, HD)).to(o_ptr.dtype.element_ty), mask=inside)

    @triton.jit
    def k_fit(v_ptr, m_ptr, o_ptr, N, D: tl.constexpr, HD: tl.constexpr, B: tl.constexpr, M: tl.constexpr):
        """v in fp16, jeder Kopf um eine Zweierpotenz kleiner, wenn eine Summe über B Werte bis m sonst keinen Platz hätte"""
        row = tl.program_id(0) * M + tl.arange(0, M)
        inside = (row < N)[:, None]
        at = row.to(tl.int64)[:, None] * D + tl.program_id(1) * HD + tl.arange(0, HD)[None, :]
        v = tl.load(v_ptr + at, mask=inside, other=0.0).to(tl.float32) * _room(tl.load(m_ptr + tl.program_id(1)).to(tl.float32) * B)
        tl.store(o_ptr + at, v.to(tl.float16), mask=inside)

    @triton.jit
    def k_attention(q_ptr, k_ptr, v_ptr, m_ptr, o_ptr, w_ptr, N, factor, D: tl.constexpr, KD: tl.constexpr, HD: tl.constexpr, W: tl.constexpr, B: tl.constexpr,
                    M: tl.constexpr):
        """Aufmerksamkeit eines Kopfes, Summen in fp16 je Stück zu B Schlüsseln, darüber in fp32. w: gelernte Maße der Normen, abwechselnd q und k.
        v kommt aus k_fit, m ist sein größter Betrag je Kopf: In Qwen-Image reicht er bis 18.000 und weiter, eine Summe über gleichmäßigen
        Hintergrund sprengte fp16, und das Bild wurde schwarz"""
        # |q · k| <= HD * max|wq| * max|wk|, in Qwens erstem Block bis 441.000: q um eine Zweierpotenz kleiner, bis kein Skalarprodukt fp16 sprengt
        reach = tl.max(tl.max(tl.abs(tl.reshape(tl.load(w_ptr + tl.arange(0, W * HD)), (W // 2, 2, HD))), 2), 0)
        less = tl.math.exp2(-tl.maximum(tl.math.ceil(tl.sum(tl.math.log2(reach * HD ** 0.5 + 1.0e-20), 0) - 15.0), 0.0))
        row = tl.program_id(0) * M + tl.arange(0, M)
        inside = (row < N)[:, None]
        e = tl.arange(0, HD)[None, :]
        d = tl.program_id(1) * HD + e
        f = tl.program_id(1) // (D // KD) * HD + e
        small = _room(tl.load(m_ptr + tl.program_id(1) // (D // KD)).to(tl.float32) * B)
        q = (tl.load(q_ptr + row.to(tl.int64)[:, None] * D + d, mask=inside, other=0.0).to(tl.float32) * less).to(tl.float16)
        most = tl.full((M,), -1.0e30, tl.float32)
        total = tl.zeros((M,), dtype=tl.float32)
        out = tl.zeros((M, HD), dtype=tl.float32)
        for n in range(0, N, B):
            col = n + tl.arange(0, B)
            there = (col < N)[:, None]
            at = col.to(tl.int64)[:, None] * KD + f
            k = tl.load(k_ptr + at, mask=there, other=0.0)
            s = tl.dot(q, tl.trans(k), out_dtype=tl.float16).to(tl.float32) * (factor / less)
            s = tl.where((col < N)[None, :], s, -1.0e30)
            top = tl.maximum(most, tl.max(s, 1))
            p = tl.math.exp2(s - top[:, None])
            keep = tl.math.exp2(most - top)
            total = total * keep + tl.sum(p, 1)
            v = tl.load(v_ptr + at, mask=there, other=0.0)
            out = out * keep[:, None] + tl.dot(p.to(tl.float16), v, out_dtype=tl.float16).to(tl.float32)
            most = top
        tl.store(o_ptr + row.to(tl.int64)[:, None] * D + d, (out / (total * small)[:, None]).to(o_ptr.dtype.element_ty), mask=inside)


LEAST = int(os.getenv("NVAI_IMAGE_LEAST") or 2000)  # darunter (512 x 512: 1024 Punkte) wartet die Karte auf den Prozessor

def _fp4():
    """Rechnet die Karte Matrizen in FP4 (RTX 50)? RTX 30 und 40 rechnen dieselbe Datei unkomprimiert, wie in ComfyUI, aber mit Summen in fp16."""
    return torch.cuda.get_device_capability(mm.get_torch_device())[0] >= 12


HOW = {"": 0, "gelu": 1, "swiglu": 2, "silu": 3, "sigmoid": 4}


def _wants_int8(attn, options):
    """Rechnet dieser Aufruf seine Aufmerksamkeit in INT8 (Schalter in NVAI-open, Knoten „Model Attention Backend“ oder Vermerk in der Datei)? Dann, womit
    er gezählt wird; False: nein, None: auf eine Art, die wir nicht kennen"""
    from comfy.ldm.modules import attention
    usual, own = attention.attention_comfy_kitchen_int8, options.get("optimized_attention_override")
    if own is not None:
        inside = getattr(own, "container_function", None)
        return getattr(inside, "nvai_int8", None) or (_quiet if inside is not None and inside is usual.container_function else None)
    chosen = attn.comfy_attention.function
    return False if chosen is None else _quiet if chosen is usual else None


def _quiet():
    """ComfyUIs eigener Knoten zählt nicht mit"""


def _way(linear, fp4):
    """Wer rechnet diese Matrix? 1: comfy-kitchen in FP4 mit unserem Eingang (RTX 50), 0: k_matrix unkomprimiert mit Summen in fp16 (Dateien in 16 Bit; NVFP4
    auf RTX 30 und 40 oder wo der Ersteller es so will), 2: ComfyUIs Schicht selbst (INT8 und alles andere), sie bekommt den Eingang fertig in bf16"""
    weight = linear.weight
    if (linear.weight_function or linear.bias_function or getattr(linear, "comfy_force_cast_weights", False) or getattr(linear, "comfy_force_forward", False)
            or getattr(linear, "pre_quant_scale", None) is not None):
        return 2
    if not isinstance(weight, comfy.ops.QuantizedTensor):
        return 0 if weight.dtype in (torch.bfloat16, torch.float16) else 2
    if linear.layout_type != "TensorCoreNVFP4Layout":
        return 2
    return 1 if fp4 and not getattr(linear, "_full_precision_mm", False) else 0


class Base:
    """Was die Blöcke der drei Modelle gemeinsam haben. Ein Bild des Stapels nach dem anderen, x in (Zeilen, Breite)."""
    names = ()
    mixed = True  # auch, wenn ComfyUI die Matrizen rechnet (INT8)

    def __init__(self, block):
        self.block, self.side, self.scales, self.int8, self.fp4, self.reach, self.ways = block, F.Beside(), {}, False, _fp4(), [], {}
        self.linears = [(n, block.get_submodule(n)) for n in self.names]

    def prepare(self, device):
        """Eingemessene Eingangsskalen der Datei auf die Karte, einmal vor dem Rechnen (nicht im Speicherplan eines Blocks)"""
        for _, linear in self.linears:
            known = getattr(linear, "input_scale", None)
            self.scales[linear] = (None, None) if known is None else (torch.tensor(float(known), dtype=torch.float32, device=device), float(known))
        return self

    def unfit(self, x, options):
        """Warum dieser Aufruf nicht passt, sonst leer"""
        if x.dtype != torch.bfloat16 or not x.is_contiguous() or mm.in_training:
            return f"Eingang {tuple(x.shape)} {x.dtype}"
        if x.shape[1] < LEAST:
            return f"{x.shape[1]} Punkte"
        self.int8, self.reach = _wants_int8(getattr(self.block, "attn", self.block), options), []
        if self.int8 is None or options.get("torus") or any(k in options.get("patches", {}) for k in ("attn1_patch", "attn1_output_patch")):
            return "eigene Aufmerksamkeit"
        self.ways = {linear: _way(linear, self.fp4) for _, linear in self.linears}  # vor Beside, das seine Schichten markiert
        if 2 in self.ways.values() and not self.mixed:
            name, linear = next((n, m) for n, m in self.linears if self.ways[m] == 2)
            return f"Schicht {name}: {type(linear.weight).__name__} {getattr(linear, 'layout_type', None)}, {len(linear.weight_function)} Zusätze"
        return ""

    def way(self, *linears):
        ways = {self.ways[m] if m in self.ways else _way(m, self.fp4) for m in linears}
        return ways.pop() if len(ways) == 1 else 2

    def scaled(self, to, top, *linears):
        """Skala der Datei für diesen Eingang, sonst aus dem größten Betrag, wie ComfyUI"""
        known = [self.scales[m][1] for m in linears]
        if any(k != known[0] for k in known):
            raise RuntimeError("verschiedene Eingangsskalen")
        to.scale, to.known = self.scales[linears[0]]
        if to.scale is None:
            to.scale = top.amax() / 2688.0
            to.known = float(to.scale) if self.side.now else None
        return to

    def ready(self, x, add, table, eps, mean, *linears, other=None):
        """x += Ausgabe * Tor; Eingang norm(x) * n + s für die genannten Schichten, mit other dazu einer für eine Schicht, die anders rechnet"""
        rows, width = x.shape
        n, s, index = table
        out, gate = add or (x, n)
        each = 2 if width > 3072 else 4
        m, r, top = torch.empty(rows, device=x.device), torch.empty(rows, device=x.device), torch.empty(_up(rows, each), device=x.device)
        k_ready[(_up(rows, each),)](x, out, x, gate, n, s, index, m, r, top, rows, eps, D=width, T=width // 3, ADD=1 if add else 0, NORM=True, MEAN=mean, M=each,
                                    num_warps=8)
        found = {}
        for way in (self.way(*linears), self.way(other) if other is not None else None):
            if way is not None and way not in found:
                to = found[way] = F._Input(rows, width, way, x.device)
                if way == 1:
                    self.scaled(to, top, *linears)
                k_modulated[(_up(rows, 32), width // 128)](x, n, s, index, m, r, to.scale if way == 1 else r, to.data, to.block, rows, D=width,
                                                           C=128, M=32, FP4=way, num_warps=4)
        to = found[self.way(*linears)]
        return to if other is None else (to, found[self.way(other)])

    def add(self, x, out, more, gate, index):
        """x += (Ausgabe + zweite Ausgabe) * Tor"""
        rows, width = x.shape
        k_ready[(_up(rows, 4),)](x, out, more if more is not None else out, gate, gate, gate, index, gate, gate, gate, rows, 0.0, D=width, T=width // 3,
                                 ADD=1 if more is None else 2, NORM=False, MEAN=False, M=4, num_warps=8)

    def packed(self, x, y, how, linear, rows=None):
        rows, width = rows or x.shape[0], linear.in_features
        y, way, how, grid = x if y is None else y, self.way(linear), HOW[how], width // 128
        to, fp4 = F._Input(rows, width, way, x.device), way == 1
        if fp4:
            top = None
            if self.scales[linear][0] is None:
                top = torch.empty(_up(rows, 32) * grid, device=x.device)
                k_most[(_up(rows, 32), grid)](x, y, top, rows, grid, D=width, C=128, M=32, HOW=how, num_warps=4)
            self.scaled(to, top, linear)
        k_pack[(_up(rows, 32), grid)](x, y, to.scale if fp4 else x, to.data, to.block, rows, D=width, C=128, M=32, HOW=how, FP4=way, num_warps=4)
        return to

    def full(self, into, linear):
        """Ausgabe samt LoRA"""
        y, low = self.exact(into, linear) if into.way == 0 else into.to(linear), self.side.low(linear, into)
        if low:
            h, up, factor = low
            F.k_beside[(_up(into.rows, 64), y.shape[1] // 128)](y, h, up, factor, into.rows, D=y.shape[1], R=up.shape[1], C=128, M=64, num_warps=4)
        return y

    def exact(self, into, linear):
        """Matrix unkomprimiert, wie ComfyUI sie hier auch rechnet, aber mit Summen in fp16"""
        with F._Weight(linear, into.data.device) as (weight, bias):
            weight = weight.to(dtype=torch.float16)
            weight = weight.dequantize() if isinstance(weight, comfy.ops.QuantizedTensor) else weight
            wide = weight.shape[0]
            out = torch.empty((into.rows, wide), dtype=torch.bfloat16, device=weight.device)
            bias = torch.zeros(wide, dtype=torch.bfloat16, device=weight.device) if bias is None else bias.contiguous()
            F.k_matrix[(_up(into.rows, 128), wide // 256)](into.data, into.block, weight.contiguous(), bias, out, into.rows, D=into.width, O=wide, C=256, KS=64, M=128,
                                                           num_warps=8, num_stages=3)
            return out

    def fine(self):
        """Format von q und k: fp16 für den eigenen Kern, für INT8 bf16 wie v"""
        return torch.bfloat16 if self.int8 else torch.float16

    def turned(self, x, weight, eps, pe, into=None):
        """RMS-Norm und Drehung; attend braucht danach die Maße, abwechselnd für q und k"""
        rows, width = x.shape
        into = torch.empty((rows, width), dtype=self.fine(), device=x.device) if into is None else into
        weight = weight.float().contiguous()
        self.reach.append(weight)
        k_turn[(_up(rows, 32), width // 128)](x, weight, pe, into, rows, float(eps), D=width, HD=128, M=32, num_warps=4)
        return into

    def attend(self, q, k, v, dtype=torch.bfloat16):
        (rows, width), reach = q.shape, torch.stack(self.reach)
        self.reach.clear()
        if self.int8:
            import comfy_kitchen
            q, k, v = (t.view(1, rows, -1, 128).transpose(1, 2) for t in (q, k, v))
            out = comfy_kitchen.int8_attention(q, k, v)[0].transpose(0, 1).reshape(rows, width)
            self.int8()
            return out
        out, most = torch.empty((rows, width), dtype=dtype, device=q.device), torch.linalg.vector_norm(v.view(rows, -1, 128), float("inf"), (0, 2))
        flat = v.view(torch.float16)  # an derselben Stelle
        k_fit[(_up(rows, 64), v.shape[1] // 128)](v, most, flat, rows, D=v.shape[1], HD=128, B=64, M=64, num_warps=4)
        k_attention[(_up(rows, 128), width // 128)](q, k, flat, most, out, reach, rows, 1.4426950408889634 / 128 ** 0.5, D=width, KD=k.shape[1], HD=128,
                                                    W=len(reach), B=64, M=128, num_warps=8, num_stages=2)
        return out


def _index(ends, device):
    """Zu welcher Zeile der Tabelle gehört welche Zeile von x: Abschnitte mit diesen Enden"""
    index = torch.zeros(ends[-1], dtype=torch.int32, device=device)
    for level, start in enumerate(ends[:-1], 1):
        index[start:] = level
    return index


class Qwen(Base):
    """Qwen-Image: das Bild über die Kerne oben, der Text über die Teile von ComfyUI. Reihenfolge wie QwenImageTransformerBlock."""
    names = ("attn.to_q", "attn.to_k", "attn.to_v", "attn.to_out.0", "img_mlp.net.0.proj", "img_mlp.net.2")

    def why(self, args, wrapped):
        img, pe = args["img"], args["pe"]
        free = dict(zip(wrapped.__code__.co_freevars, wrapped.__closure__ or ()))
        if any(n not in free for n in ("encoder_hidden_states_mask", "timestep_zero_index")):
            return "ComfyUI ruft die Blöcke anders auf"
        if any(free[n].cell_contents is not None for n in ("encoder_hidden_states_mask", "timestep_zero_index")):
            return "Maske im Text oder Vorlagen mit eigener Zeit"
        if args["vec"].shape[0] != img.shape[0] or pe.ndim != 6 or pe.shape[1] != 1 or pe.shape[2] != img.shape[1] + args["txt"].shape[1] or pe.shape[3:] != (64, 2, 2):
            return f"Drehung {tuple(pe.shape)}"
        return self.unfit(img, args["transformer_options"])

    def one(self, x, txt, img_mod, txt_mod, pe):
        b, a = self.block, self.block.attn
        rows, width = x.shape
        words, both, index = txt.shape[1], rows + txt.shape[1], _index([rows], x.device)
        shift1, scale1, gate1, shift2, scale2, gate2 = img_mod.float().view(6, width).contiguous().unbind(0)
        mod1, mod2 = txt_mod.chunk(2, dim=-1)
        quiet, gate = b._modulate(b.txt_norm1(txt), mod1)

        # das Bild in den ersten Zeilen, der Text dahinter: für die Aufmerksamkeit gleich
        q, k, v = (torch.empty((both, width), dtype=t, device=x.device) for t in (self.fine(), self.fine(), torch.bfloat16))
        pe_txt, pe_img = pe[:words].contiguous(), pe[words:].contiguous()
        for linear, norm, into in ((a.add_q_proj, a.norm_added_q, q), (a.add_k_proj, a.norm_added_k, k)):
            with norm.cast_weight(quiet) as (weight, _):
                self.turned(linear(quiet)[0], weight, norm.eps, pe_txt, into[rows:])
        v[rows:] = a.add_v_proj(quiet)[0]
        del quiet
        fp4 = self.ready(x, None, (1 + scale1, shift1, index), 1e-6, True, a.to_q, a.to_k, a.to_v)
        for linear, norm, into in ((a.to_q, a.norm_q, q), (a.to_k, a.norm_k, k)):
            with norm.cast_weight(x) as (weight, _):
                self.turned(self.full(fp4, linear), weight, norm.eps, pe_img, into)
        v[:rows] = self.full(fp4, a.to_v)
        del fp4
        out = self.attend(q, k, v)
        del q, k, v
        got = self.full(self.packed(out, None, "", a.to_out[0], rows), a.to_out[0])
        txt = txt + gate * a.to_add_out(out[None, rows:].to(txt.dtype))
        del out

        first, last = b.img_mlp.net[0].proj, b.img_mlp.net[2]
        fp4 = self.ready(x, (got, gate1), (1 + scale2, shift2, index), 1e-6, True, first)
        del got
        wide = self.full(fp4, first)
        del fp4
        got = self.full(self.packed(wide, None, "gelu", last), last)
        del wide
        self.add(x, got, None, gate2, index)
        quiet, gate = b._modulate(b.txt_norm2(txt), mod2)
        return torch.addcmul(txt, gate, b.txt_mlp(quiet))

    def __call__(self, args):
        img, txt, pe = args["img"], args["txt"], args["pe"]
        img_mod, txt_mod = self.block.img_mod(args["vec"]), self.block.txt_mod(args["vec"])
        out = [self.one(img[i], txt[i:i + 1], img_mod[i], txt_mod[i:i + 1], pe[min(i, pe.shape[0] - 1), 0]) for i in range(img.shape[0])]
        return {"img": img, "txt": out[0] if len(out) == 1 else torch.cat(out)}


class Flux3(Base):
    """FLUX 3: Aufmerksamkeit und Zwischenschicht nebeneinander unter einem Tor; je Abschnitt (Bild, Vorlagen, Text) andere Zeitwerte"""
    mixed = False  # INT8-Schichten wandeln ihren Eingang einzeln, ComfyUI fasst das hier zusammen: 27,4 gegen 29,9 ms je Block (RTX 4060)
    names = ("q_proj", "k_proj", "v_proj", "mlp_in", "attn_out", "mlp_out")

    def why(self, x, spans, pe, transformer_options={}):
        if self.block.fused_qkv or pe.ndim != 6 or pe.shape[1] != x.shape[1] or pe.shape[2] != 1 or pe.shape[3:] != (64, 2, 2):
            return f"Drehung {tuple(pe.shape)}"
        if spans[0][0] != 0 or spans[-1][1] != x.shape[1] or any(a[1] != b[0] for a, b in zip(spans, spans[1:])):
            return "Abschnitte mit Lücken"
        return self.unfit(x, transformer_options)

    def __call__(self, x, spans, pe, transformer_options={}):
        index = _index([end for _, end, _ in spans], x.device)
        for i in range(x.shape[0]):
            row = lambda t: torch.stack([getattr(mod, t)[min(i, getattr(mod, t).shape[0] - 1), 0] for _, _, mod in spans]).float()  # noqa: E731
            self.one(x[i], (1 + row("scale"), row("shift"), index), row("gate"), pe[min(i, pe.shape[0] - 1), :, 0].contiguous())
        return x

    def one(self, x, table, gate, pe):
        b = self.block
        fp4 = self.ready(x, None, table, 1e-6, True, b.q_proj, b.k_proj, b.v_proj, b.mlp_in)
        turned = []
        for linear, norm in ((b.q_proj, b.norm.query_norm), (b.k_proj, b.norm.key_norm)):
            with norm.cast_weight(x) as (weight, _):
                turned.append(self.turned(self.full(fp4, linear), weight, norm.eps, pe))
        v, wide = self.full(fp4, b.v_proj), self.full(fp4, b.mlp_in)
        del fp4
        out = self.attend(*turned, v)
        del turned, v
        got = self.full(self.packed(out, None, "", b.attn_out), b.attn_out)
        del out
        more = self.full(self.packed(wide, None, "swiglu", b.mlp_out), b.mlp_out)
        del wide
        self.add(x, got, more, gate, table[2])


class Krea2(Base):
    """Krea 2: Tor der Aufmerksamkeit, deren Ausgang und die letzte Matrix unkomprimiert, wie in der Datei vermerkt"""
    names = ("attn.wq", "attn.wk", "attn.wv", "attn.gate", "attn.wo", "mlp.gate", "mlp.up", "mlp.down")

    def why(self, x, vec, freqs, mask=None, timestep_zero_index=None, transformer_options={}):
        if mask is not None or freqs is None or freqs.ndim != 6 or freqs.shape[1] != 1 or freqs.shape[2] != x.shape[1] or freqs.shape[3:] != (64, 2, 2):
            return "Maske oder andere Drehung"
        return self.unfit(x, transformer_options)

    def __call__(self, x, vec, freqs, mask=None, timestep_zero_index=None, transformer_options={}):
        parts, size, two = self.block.mod(vec), x.shape[0], timestep_zero_index is not None
        index = _index([timestep_zero_index, x.shape[1]] if two else [x.shape[1]], x.device)
        for i in range(size):
            rows = [torch.cat((p[i], p[size + i])) if two else p[min(i, p.shape[0] - 1)] for p in parts]
            self.one(x[i], *(r.float().contiguous() for r in rows), index, freqs[min(i, freqs.shape[0] - 1), 0].contiguous())
        return x

    def one(self, x, scale1, shift1, gate1, scale2, shift2, gate2, index, pe):
        b, a, m = self.block, self.block.attn, self.block.mlp
        weight = lambda t: mm.cast_to(t, dtype=torch.float32, device=x.device) + 1.0  # noqa: E731
        fp4, exact = self.ready(x, None, ((1 + scale1) * weight(b.prenorm.scale), shift1, index), b.prenorm.eps, False, a.wq, a.wk, a.wv, other=a.gate)
        q = self.turned(self.full(fp4, a.wq), weight(a.qknorm.qnorm.scale), a.qknorm.qnorm.eps, pe)
        k = self.turned(self.full(fp4, a.wk), weight(a.qknorm.knorm.scale), a.qknorm.knorm.eps, pe)
        v = self.full(fp4, a.wv)
        del fp4
        gate = self.full(exact, a.gate)
        del exact
        out = self.attend(q, k, v, torch.float16)
        del q, k, v
        got = self.full(self.packed(out, gate, "sigmoid", a.wo), a.wo)
        del out, gate
        fp4 = self.ready(x, (got, gate1), ((1 + scale2) * weight(b.postnorm.scale), shift2, index), b.postnorm.eps, False, m.gate, m.up)
        del got
        gate, up = self.full(fp4, m.gate), self.full(fp4, m.up)
        del fp4
        got = self.full(self.packed(gate, up, "silu", m.down), m.down)
        del gate, up
        self.add(x, got, None, gate2, index)


STATE = {"off": {}, "proven": set()}  # off: je Modell, warum der schnelle Weg in dieser Sitzung ruht; proven: Modell, Ränge und Art der Aufmerksamkeit, die schon durchliefen
CLOSE_DB = 10.0  # so nah muss die Probe an ComfyUIs Ergebnis liegen


class Swap:
    """Ersatz für einen Block. Der erste läuft zur Probe auch durch ComfyUI: Geht unser Weg schief oder weicht er zu weit ab, übernimmt ComfyUI."""

    def __init__(self, fast, job):
        self.fast, self.job, self.kind = fast, job, type(fast).__name__

    def by_hook(self, args, extra):
        """Qwen-Image: patches_replace"""
        fresh = lambda: {**args, "img": args["img"].clone()}  # noqa: E731
        return self.run(self.fast.why(args, extra["original_block"]), lambda: self.fast(args), lambda: extra["original_block"](args), args["img"],
                        lambda: self.fast(fresh()), lambda out: out["img"])

    def forward(self, x, *args, **kwargs):
        """FLUX 3 und Krea 2: anstelle von block.forward"""
        block = self.fast.block
        return self.run(self.fast.why(x, *args, **kwargs), lambda: self.fast(x, *args, **kwargs), lambda: type(block).forward(block, x, *args, **kwargs), x,
                        lambda: self.fast(x.clone(), *args, **kwargs), lambda out: out)

    def run(self, why, ours, theirs, x, trial, image):
        off = STATE["off"].get(self.kind) or self.job.off
        with self.fast.side:
            if off or why:
                self.job.say(off or why)
                if (off or why) not in self.job.told:
                    self.job.told.add(off or why)
                    LOG.info("NVAIImageFast: %s, ComfyUI rechnet wie bisher", off or why)
                return theirs()
            if (self.kind, self.fast.side.ranks, bool(self.fast.int8)) in STATE["proven"]:
                self.job.say()
                try:
                    return ours()
                except mm.InterruptProcessingException:
                    raise
                except Exception as exc:  # noqa: BLE001 — der Block ist halb überschrieben, ein Zurück gibt es hier nicht
                    if not mm.is_oom(exc):
                        STATE["off"][self.kind] = f"{type(exc).__name__}: {str(exc)[:200]}"
                        LOG.warning("NVAIImageFast: rechnet ab dem nächsten Auftrag nicht mit (%s)", STATE["off"][self.kind])
                    raise
            return self.first(theirs, x, trial, image)

    def first(self, theirs, x, trial, image):
        """Der erste Block jeder Art läuft zur Probe auf beiden Wegen. Ist sie bestanden, gelten unsere Zahlen, sonst gäbe derselbe Seed gleich nach
        dem Start ein etwas anderes Bild als später. Sie kommen in ComfyUIs Ergebnis: Dessen Speicher darf den Block überleben, der der Probe nicht.
        Verglichen wird an jeder siebten Zeile."""
        before, mine, off = x[:, ::7].float(), None, ""
        try:
            mine = trial()
        except mm.InterruptProcessingException:
            raise
        except Exception as exc:  # noqa: BLE001 — jeder Fehler: ComfyUI rechnet den Block, und alle weiteren auch
            off = f"{type(exc).__name__}: {str(exc)[:200]}"
        result = theirs()
        if mine is not None:
            ref, out = image(result)[:, ::7].float(), image(mine)[:, ::7].float()
            near = float(10 * torch.log10((ref - before).square().mean() / (out - ref).square().mean().clamp_min(1e-20)))
            if near >= CLOSE_DB:  # auch NaN fällt hier durch
                STATE["proven"].add((self.kind, self.fast.side.ranks, bool(self.fast.int8)))
                LOG.info("NVAIImageFast: Probe %s, LoRA-Ränge %s: %.1f dB", self.kind, self.fast.side.ranks or "keine", near)
                for there, here in ((result[k], mine[k]) for k in result) if isinstance(result, dict) else ((result, mine),):
                    there.copy_(here)
            else:
                off = f"Probe {self.kind}: {near:.1f} dB"
        if off:
            STATE["off"][self.kind] = off
            LOG.warning("NVAIImageFast: rechnet nicht mit (%s), ComfyUI übernimmt", off)
        self.job.say(off)
        return result


def _blocks(net):
    """(Klasse, Name der Liste, Blöcke) für die Modelle, die wir kennen"""
    name = f"{type(net).__module__}.{type(net).__name__}"
    if name == "comfy.ldm.qwen_image.model.QwenImageTransformer2DModel":
        return [(Qwen, "transformer_blocks", net.transformer_blocks)]
    if name == "comfy.ldm.flux3.model.Flux3":
        return [(Flux3, "content_mode_blocks.image", net.content_mode_blocks["image"]), (Flux3, "single_blocks", net.single_blocks)]
    if name == "comfy.ldm.krea2.model.SingleStreamDiT":
        return [(Krea2, "blocks", net.blocks)]
    return []


def unfit(model):
    """Warum der schnelle Weg hier nicht geht, sonst leer"""
    if os.getenv("NVAI_IMAGE_FAST") == "0":
        return "abgeschaltet"
    if not torch.cuda.is_available() or torch.version.hip or torch.cuda.get_device_capability(mm.get_torch_device())[0] < 8:
        return "nur auf NVIDIA ab RTX 30"
    if not _blocks(model.get_model_object("diffusion_model")):
        return "kein Qwen-Image, FLUX 3 oder Krea 2"
    return "Triton fehlt" if triton is None else ""


class NVAIImageFast:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"model": ("MODEL",)}}

    RETURN_TYPES = ("MODEL",)
    FUNCTION = "patch"
    CATEGORY = "NVAI"
    DESCRIPTION = "Qwen-Image, FLUX 3 and Krea 2 : norm, modulation and conversion in one pass each, fp16 sums (same accuracy, less time). NVIDIA from RTX 30."

    def patch(self, model):
        try:
            why = unfit(model)
            if why:
                LOG.info("NVAIImageFast: %s, ComfyUI rechnet wie bisher", why)
                return (F.stand_by(model, why) if why == "Triton fehlt" else model,)
            m, job, taken, count = model.clone(), F.Job("NVAIImageFast"), 0, 0
            for kind, name, blocks in _blocks(m.get_model_object("diffusion_model")):
                if kind.__name__ in STATE["off"]:
                    return (F.stand_by(model, STATE["off"][kind.__name__]),)
                for i, block in enumerate(blocks):
                    fast = kind(block).prepare(mm.get_torch_device())
                    swap, found = Swap(fast, job), {}
                    for part, linear in fast.linears:
                        key = f"diffusion_model.{name}.{i}.{part}.weight"
                        loras = F._loras(m.patches.get(key), linear) if key in m.patches else []
                        if loras:
                            found[linear] = loras
                            del m.patches[key]
                    fast.side = F._kept_side(block, found)
                    taken, count = taken + len(found), count + 1
                    if kind is Qwen:
                        m.set_model_patch_replace(swap.by_hook, "dit", "double_block", i)
                    else:
                        m.add_object_patch(f"diffusion_model.{name}.{i}.forward", swap.forward)
            job.around(m)
        except Exception as exc:  # noqa: BLE001 — eine ComfyUI-Fassung mit anderem Aufbau
            LOG.warning("NVAIImageFast: %s: %s, ComfyUI rechnet wie bisher", type(exc).__name__, exc)
            return (model,)
        m.patches_uuid = uuid.uuid5(uuid.NAMESPACE_OID, f"{m.patches_uuid} beside" if m.patches else f"{id(m.model)} plain")
        LOG.info("NVAIImageFast: %d Blöcke, LoRA neben %d Gewichten, %d Einträge bleiben bei ComfyUI", count, taken, len(m.patches))
        return (m,)


NODE_CLASS_MAPPINGS = {"NVAIImageFast": NVAIImageFast}
NODE_DISPLAY_NAME_MAPPINGS = {"NVAIImageFast": "Image model blocks with fewer trips to memory (NVAI)"}
