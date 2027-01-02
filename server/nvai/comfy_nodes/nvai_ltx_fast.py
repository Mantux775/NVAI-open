"""NVAI-open: LTX-2.5 schneller auf NVIDIA ab RTX 30 (seit 1.16.0) und Radeon ab RDNA 3 (seit 1.18.0), dieselbe Rechnung mit weniger Wegen durch den Speicher.

Gemessen auf einer RTX 5060 Ti (NVFP4, 1920 x 1088, DFR): Von 385 ms je Modellblock entfielen nur rund 200 ms auf Matrizen und
Aufmerksamkeit. Der Rest ging in Zwischenschritte, die jedes Mal 400 MB und mehr lesen und schreiben: Zeitwerte auf alle Punkte ausbreiten,
normieren, modulieren, den größten Betrag suchen, nach FP4 wandeln (für q, k und v dreimal dasselbe), Tore, Zurückaddieren. Hier macht
das je ein Kern in einem Durchgang. Die sechs letzten Blöcke liegen unkomprimiert in 16 Bit vor; sie rechnen mit Summen in fp16 statt
fp32, das ist auf GeForce-Karten doppelt so schnell. In den Dateien für RTX 30 und 40 (W4A8, INT8) rechnet ComfyUI die Matrizen, die
Kerne machen alles dazwischen (RTX 4060: 7 %, mit der Detail-LoRA 30 % weniger Zeit je Block). So auch auf einer Radeon, dort ungemessen:
Die Kerne laufen nur, wenn workers/radeon_kernels.py sie auf der Karte geprüft hat und der erste Block nicht langsamer ist als ComfyUIs.

Eine LoRA rechnet neben den Gewichten: Eingang @ Gewicht + (Eingang @ down) @ up. ComfyUI rechnet sie in jedem Schritt neu in jedes
Gewicht hinein, das nicht auf der Karte bleibt, und rundet sie dabei auf FP4 (Block mit der Detail-LoRA 464 -> 286 ms, 9,2 -> 10,1 dB).

Der Knoten ersetzt die Blöcke über ComfyUIs eigene Schnittstelle (patches_replace, dit/double_block) und nur für das Bild; Ton und
Text laufen durch die Teile von ComfyUI. Der erste Block jeder Bauart läuft zur Probe auch durch ComfyUI. Passt etwas nicht (andere Karte,
kein Triton, anderes Format, Ausnahme, Probe zu weit weg), rechnet ComfyUI wie bisher, ebenso unter LEAST Punkten. Aufbau der FP4-Daten wie in comfy_kitchen (Apache-2.0, Comfy Org): Blöcke zu 16 Werten, Skalen in Kacheln zu 128 x 4.
"""
import contextlib
import copy
import itertools
import json
import logging
import math
import os
import sys
import threading
import time
import uuid
import weakref

import torch

import comfy.model_management as mm
import comfy.ops

try:
    import triton
    import triton.language as tl
except Exception:  # ohne Triton rechnet ComfyUI wie bisher
    triton = None

LOG = logging.getLogger("nvai")


def on_radeon():
    return bool(getattr(torch.version, "hip", None)) or os.environ.get("NVAI_RADEON_TEST") == "1"


def radeon_ok(device):
    """Hat diese Radeon die Prüfung der Kerne bestanden? Die Datei gibt NVAI-open nur mit, solange sie zu Karte und Paketen passt."""
    try:
        with open(os.environ["NVAI_RADEON_KERNELS"], encoding="utf-8") as f:
            found = json.load(f)
        return found["blocks"] is True and found["arch"] == torch.cuda.get_device_properties(device).gcnArchName.split(":")[0]
    except (KeyError, OSError, ValueError, TypeError, AttributeError):
        return False


if triton is not None:
    @triton.jit
    def _pack(y, total):
        """Zwei benachbarte Werte je Byte nach FP4 (E2M1), gerade Stelle im oberen Halbbyte. y: (M, K, 16), total: (M, K)"""
        y = tl.where(total[:, :, None] < 1e-10, 0.0, y / tl.where(total < 1e-10, 1.0, total)[:, :, None])
        even, odd = tl.split(tl.reshape(y, (y.shape[0], y.shape[1] * 8, 2)))
        return tl.inline_asm_elementwise(asm="""
        {
            .reg .b8 fp4;
            .reg .b16 r;
            cvt.rn.satfinite.e2m1x2.f32 fp4, $1, $2;
            mov.b16 r, {fp4, 0};
            mov.u16 $0, r;
        }
        """, constraints="=h,f,f", args=[even, odd], dtype=tl.int16, is_pure=True, pack=1).to(tl.uint8)

    @triton.jit
    def _store_fp4(y, q_ptr, b_ptr, scale, row, c0, inside, D: tl.constexpr, C: tl.constexpr, M: tl.constexpr):
        """Zeilen row, Spalten c0 .. c0+C-1 (Vielfaches von 64) als FP4 ablegen, die Skalen je 16 Werte in Kacheln zu 128 x 4"""
        K: tl.constexpr = C // 16
        y = tl.reshape(y, (M, K, 16))
        fp8 = tl.minimum(tl.max(tl.abs(y), 2) / 6.0 / scale, 448.0).to(tl.float8e4nv)
        packed = _pack(y, scale * fp8.to(tl.float32))
        tl.store(q_ptr + (row.to(tl.int64) * (D // 2))[:, None] + c0 // 2 + tl.arange(0, C // 2)[None, :], packed, mask=inside)
        k = c0 // 16 + tl.arange(0, K)
        at = ((row // 128).to(tl.int64) * (D // 64) * 512 + (row % 32) * 16 + ((row % 128) // 32) * 4)[:, None] + ((k // 4) * 512 + k % 4)[None, :]
        tl.store(b_ptr + at, fp8, mask=inside)

    @triton.jit
    def _room(most):
        """Zweierpotenz bis 1, mit der eine Summe bis most in fp16 Platz hat (größter Wert dort 65504)"""
        return tl.math.exp2(-tl.maximum(tl.math.ceil(tl.math.log2(most + 1.0e-20) - 15.0), 0.0))

    @triton.jit
    def _store_half(y, q_ptr, t_ptr, at, inside):
        """y in fp16, das Stück auf höchstens 8 gebracht; die Zweierpotenz dazu steht in t. Eine Summe über 64 Werte hat dann in fp16 Platz,
        solange kein Gewicht größer als 127 ist"""
        times = tl.math.exp2(tl.math.ceil(tl.math.log2(tl.max(tl.max(tl.abs(y), 1), 0) + 1.0e-20)) - 3.0)
        tl.store(q_ptr + at, (y / times).to(q_ptr.dtype.element_ty), mask=inside)
        tl.store(t_ptr, times)

    @triton.jit
    def _beside(h_ptr, u_ptr, factor, row, c, inside, R: tl.constexpr, M: tl.constexpr, C: tl.constexpr):
        """Beitrag einer LoRA zu den Spalten c einer Ausgabe: h @ up, h kommt aus k_down"""
        y = tl.zeros((M, C), dtype=tl.float32)
        for r0 in range(0, R, 32):
            r = r0 + tl.arange(0, 32)[None, :]
            y = tl.dot(tl.load(h_ptr + row[:, None] * R + r, mask=inside, other=0.0), tl.trans(tl.load(u_ptr + c[:, None] * R + r)), acc=y)
        return y * factor

    @triton.jit
    def k_down(x_ptr, b_ptr, a_ptr, h_ptr, N, D: tl.constexpr, R: tl.constexpr, FP4: tl.constexpr, KS: tl.constexpr, M: tl.constexpr):
        """Eingang @ down der LoRA; ein Eingang in FP4 wird dafür gelesen, wie ihn auch die Matrix sieht (geteilt durch 2688 * Skala)"""
        row = tl.program_id(0) * M + tl.arange(0, M)
        inside = (row < N)[:, None]
        r = tl.program_id(1) * 32 + tl.arange(0, 32)
        y = tl.zeros((M, 32), dtype=tl.float32)
        for ks in range(0, D, KS):
            if FP4 == 1:
                pair = tl.load(x_ptr + (row.to(tl.int64) * (D // 2))[:, None] + ks // 2 + tl.arange(0, KS // 2)[None, :], mask=inside, other=0).to(tl.int32)
                v = tl.interleave(pair >> 4, pair & 15)
                size = v & 7
                size = tl.where(size < 4, size, (2 + (size & 1)) << (size >> 2) << ((size >> 1) & 1))
                x = tl.where(v >= 8, -size, size).to(tl.float32) * (0.5 / 2688.0)
                k = ks // 16 + tl.arange(0, KS // 16)
                at = ((row // 128).to(tl.int64) * (D // 64) * 512 + (row % 32) * 16 + ((row % 128) // 32) * 4)[:, None] + ((k // 4) * 512 + k % 4)[None, :]
                part = tl.load(b_ptr + at, mask=inside, other=0.0).to(tl.float32)
                x = tl.reshape(tl.reshape(x, (M, KS // 16, 16)) * part[:, :, None], (M, KS))
            elif FP4 == 0:
                part = tl.program_id(0) * (M // 32) + tl.arange(0, M // 32)
                part = tl.load(b_ptr + part * (D // 128) + ks // 128, mask=part * 32 < N, other=0.0) * 0.125
                x = tl.load(x_ptr + row.to(tl.int64)[:, None] * D + ks + tl.arange(0, KS)[None, :], mask=inside, other=0.0).to(tl.float32)
                x = tl.reshape(tl.reshape(x, (M // 32, 32, KS)) * part[:, None, None], (M, KS))
            else:
                x = tl.load(x_ptr + row.to(tl.int64)[:, None] * D + ks + tl.arange(0, KS)[None, :], mask=inside, other=0.0).to(tl.float32) * 0.125
            y = tl.dot(x.to(tl.float16), tl.trans(tl.load(a_ptr + r[:, None] * D + ks + tl.arange(0, KS)[None, :])), acc=y)
        tl.store(h_ptr + row[:, None] * R + r[None, :], y.to(tl.float16), mask=inside)

    @triton.jit
    def k_beside(y_ptr, h_ptr, u_ptr, factor, N, D: tl.constexpr, R: tl.constexpr, C: tl.constexpr, M: tl.constexpr):
        """Ausgabe += LoRA"""
        row = tl.program_id(0) * M + tl.arange(0, M)
        inside = (row < N)[:, None]
        c = tl.program_id(1) * C + tl.arange(0, C)
        at = y_ptr + row.to(tl.int64)[:, None] * D + c[None, :]
        y = tl.load(at, mask=inside, other=0.0).to(tl.float32) + _beside(h_ptr, u_ptr, factor, row, c, inside, R, M, C)
        tl.store(at, y.to(y_ptr.dtype.element_ty), mask=inside)

    @triton.jit
    def k_step(x_ptr, o_ptr, g_ptr, gi_ptr, r_ptr, h_ptr, u_ptr, factor, N, D: tl.constexpr, R: tl.constexpr, ADD: tl.constexpr, NORM: tl.constexpr,
               KS: tl.constexpr, M: tl.constexpr):
        """x += o * g, o samt LoRA; danach der Kehrwert der mittleren Größe je Zeile"""
        row = tl.program_id(0) * M + tl.arange(0, M)
        inside = (row < N)[:, None]
        total = tl.zeros((M,), dtype=tl.float32)
        level = tl.zeros((M,), dtype=tl.int32)
        if ADD:
            level = tl.load(gi_ptr + row, mask=row < N, other=0) * D
        for ks in range(0, D, KS):
            c = ks + tl.arange(0, KS)
            at = row.to(tl.int64)[:, None] * D + c[None, :]
            x = tl.load(x_ptr + at, mask=inside, other=0.0).to(tl.float32)
            if ADD:
                o = tl.load(o_ptr + at, mask=inside, other=0.0).to(tl.float32)
                if R > 0:
                    o += _beside(h_ptr, u_ptr, factor, row, c, inside, R, M, KS)
                y = (x + o * tl.load(g_ptr + level[:, None] + c[None, :], mask=inside, other=0.0)).to(x_ptr.dtype.element_ty)
                tl.store(x_ptr + at, y, mask=inside)
                x = y.to(tl.float32)
            if NORM:
                total += tl.sum(x * x, 1)
        if NORM:
            tl.store(r_ptr + row, tl.math.rsqrt(total / D + 1.0e-6), mask=row < N)

    @triton.jit
    def k_most(x_ptr, n_ptr, s_ptr, ni_ptr, r_ptr, top_ptr, N, grid, D: tl.constexpr, C: tl.constexpr, M: tl.constexpr):
        """größter Betrag von norm(x) * n + s, nur ohne eingemessene Skala in der Datei"""
        row = tl.program_id(0) * M + tl.arange(0, M)
        inside = (row < N)[:, None]
        c = tl.program_id(1) * C + tl.arange(0, C)[None, :]
        t = tl.load(ni_ptr + row, mask=row < N, other=0)[:, None] * D + c
        x = tl.load(x_ptr + row.to(tl.int64)[:, None] * D + c, mask=inside, other=0.0).to(tl.float32)
        y = x * tl.load(r_ptr + row, mask=row < N, other=0.0)[:, None] * tl.load(n_ptr + t, mask=inside, other=0.0) + tl.load(s_ptr + t, mask=inside, other=0.0)
        tl.store(top_ptr + tl.program_id(0) * grid + tl.program_id(1), tl.max(tl.max(tl.abs(y), 1), 0))

    @triton.jit
    def k_modulated(x_ptr, n_ptr, s_ptr, ni_ptr, r_ptr, scale_ptr, q_ptr, b_ptr, N, D: tl.constexpr, C: tl.constexpr, M: tl.constexpr,
                    FP4: tl.constexpr):
        """norm(x) * n + s als FP4 (1), als fp16 mit einem Maß je Stück (0) oder unverändert für ComfyUIs Matrizen (2)"""
        row = tl.program_id(0) * M + tl.arange(0, M)
        inside = (row < N)[:, None]
        c0 = tl.program_id(1) * C
        c = c0 + tl.arange(0, C)[None, :]
        t = tl.load(ni_ptr + row, mask=row < N, other=0)[:, None] * D + c
        x = tl.load(x_ptr + row.to(tl.int64)[:, None] * D + c, mask=inside, other=0.0).to(tl.float32)
        r = tl.load(r_ptr + row, mask=row < N, other=0.0)[:, None]
        y = x * r * tl.load(n_ptr + t, mask=inside, other=0.0) + tl.load(s_ptr + t, mask=inside, other=0.0)
        if FP4 == 1:
            _store_fp4(y, q_ptr, b_ptr, tl.load(scale_ptr), row, c0, inside, D, C, M)
        elif FP4 == 0:
            _store_half(y, q_ptr, b_ptr + tl.program_id(0) * (D // C) + tl.program_id(1), row.to(tl.int64)[:, None] * D + c, inside)
        else:
            tl.store(q_ptr + row.to(tl.int64)[:, None] * D + c, y.to(q_ptr.dtype.element_ty), mask=inside)

    @triton.jit
    def k_gates(x_ptr, n_ptr, s_ptr, ni_ptr, r_ptr, w_ptr, b_ptr, g_ptr, N, D: tl.constexpr, H: tl.constexpr, KS: tl.constexpr, M: tl.constexpr):
        """2 * sigmoid((norm(x) * n + s) @ W + b), ein Tor je Kopf"""
        row = tl.program_id(0) * M + tl.arange(0, M)
        inside = (row < N)[:, None]
        r = tl.load(r_ptr + row, mask=row < N, other=0.0)[:, None]
        e = tl.arange(0, KS)
        h = tl.arange(0, H)[None, :]
        level = tl.load(ni_ptr + row, mask=row < N, other=0)[:, None] * D
        a = tl.zeros((M, H), dtype=tl.float32)
        for ks in range(0, D, KS):
            t = level + ks + e[None, :]
            x = tl.load(x_ptr + row.to(tl.int64)[:, None] * D + ks + e[None, :], mask=inside, other=0.0).to(tl.float32)
            y = x * r * tl.load(n_ptr + t, mask=inside, other=0.0) + tl.load(s_ptr + t, mask=inside, other=0.0)
            a = tl.dot(y.to(tl.bfloat16), tl.load(w_ptr + (ks + e)[:, None] * H + h), acc=a)
        tl.store(g_ptr + row[:, None] * H + h, 2.0 * tl.sigmoid(a + tl.load(b_ptr + h)), mask=inside)

    @triton.jit
    def k_rope(x_ptr, w_ptr, p_ptr, o_ptr, N, D: tl.constexpr, O: tl.constexpr, HD: tl.constexpr, ROPE: tl.constexpr, M: tl.constexpr):
        """RMS-Norm über die ganze Zeile, dann je Kopf die Drehung (erste und zweite Hälfte bilden die Paare)"""
        row = tl.program_id(0).to(tl.int64) * M + tl.arange(0, M)
        inside = (row < N)[:, None]
        d = tl.arange(0, D)[None, :]
        at = row[:, None] * D + d
        x = tl.load(x_ptr + at, mask=inside, other=0.0).to(tl.float32)
        x = x * tl.math.rsqrt(tl.sum(x * x, 1) / D + 1.0e-5)[:, None] * tl.load(w_ptr + d)
        if ROPE:
            P: tl.constexpr = HD // 2
            Q: tl.constexpr = D // HD
            j = tl.arange(0, D // 2)[None, :]
            p = p_ptr + (row[:, None] * (D // 2) + j) * 4
            xa, xb = tl.split(tl.trans(tl.reshape(x, (M, Q, 2, P)), 0, 1, 3, 2))
            xa = tl.reshape(xa, (M, D // 2))
            xb = tl.reshape(xb, (M, D // 2))
            ya = xa * tl.load(p, mask=inside, other=0.0).to(tl.float32) + xb * tl.load(p + 1, mask=inside, other=0.0).to(tl.float32)
            yb = xa * tl.load(p + 2, mask=inside, other=0.0).to(tl.float32) + xb * tl.load(p + 3, mask=inside, other=0.0).to(tl.float32)
            y = tl.join(tl.reshape(ya, (M, Q, P)), tl.reshape(yb, (M, Q, P)))
            x = tl.reshape(tl.trans(y, 0, 1, 3, 2), (M, D))
        tl.store(o_ptr + row[:, None] * O + d, x.to(o_ptr.dtype.element_ty), mask=inside)

    @triton.jit
    def k_turn(x_ptr, w_ptr, f_ptr, p_ptr, o_ptr, N, D: tl.constexpr, O: tl.constexpr, HD: tl.constexpr, AX: tl.constexpr, PAD: tl.constexpr,
               M: tl.constexpr):
        """Wie k_rope, aber die Drehung entsteht hier: Winkel = Ort auf einer der AX Achsen mal Frequenz, in FP32. Die fertige Tabelle wäre doppelt
        so groß wie das Bild selbst, müsste je Aufruf gelesen werden und läge den ganzen Schritt auf der Karte."""
        row = tl.program_id(0).to(tl.int64) * M + tl.arange(0, M)
        inside = (row < N)[:, None]
        d = tl.arange(0, D)[None, :]
        x = tl.load(x_ptr + row[:, None] * D + d, mask=inside, other=0.0).to(tl.float32)
        x = x * tl.math.rsqrt(tl.sum(x * x, 1) / D + 1.0e-5)[:, None] * tl.load(w_ptr + d)
        P: tl.constexpr = HD // 2
        Q: tl.constexpr = D // HD
        j = tl.arange(0, D // 2)
        i = tl.maximum(j - PAD, 0)
        angle = tl.load(f_ptr + i // AX)[None, :] * tl.load(p_ptr + row[:, None] * AX + (i % AX)[None, :], mask=inside, other=0.0)
        angle = tl.where(j[None, :] < PAD, 0.0, angle)
        c, r = tl.math.cos(angle), tl.math.sin(angle)
        xa, xb = tl.split(tl.trans(tl.reshape(x, (M, Q, 2, P)), 0, 1, 3, 2))
        xa = tl.reshape(xa, (M, D // 2))
        xb = tl.reshape(xb, (M, D // 2))
        y = tl.join(tl.reshape(xa * c - xb * r, (M, Q, P)), tl.reshape(xa * r + xb * c, (M, Q, P)))
        tl.store(o_ptr + row[:, None] * O + d, tl.reshape(tl.trans(y, 0, 1, 3, 2), (M, D)).to(o_ptr.dtype.element_ty), mask=inside)

    @triton.jit
    def _value(x_ptr, g_ptr, h_ptr, u_ptr, factor, row, c, inside, D: tl.constexpr, HD: tl.constexpr, GELU: tl.constexpr, R: tl.constexpr,
               C: tl.constexpr, M: tl.constexpr):
        x = tl.load(x_ptr + row.to(tl.int64)[:, None] * D + c[None, :], mask=inside, other=0.0).to(tl.float32)
        if R > 0:
            x += _beside(h_ptr, u_ptr, factor, row, c, inside, R, M, C)
        if GELU:
            return x * tl.sigmoid(1.5957691216057308 * x * (1.0 + 0.044715 * x * x))  # (1 + tanh(z)) / 2 = sigmoid(2 z)
        return x * tl.load(g_ptr + row[:, None] * (D // HD) + c[None, :] // HD, mask=inside, other=0.0)

    @triton.jit
    def k_top(x_ptr, g_ptr, h_ptr, u_ptr, factor, top_ptr, N, grid, D: tl.constexpr, HD: tl.constexpr, R: tl.constexpr, C: tl.constexpr,
              M: tl.constexpr, GELU: tl.constexpr):
        """größter Betrag von x * Tor oder gelu(x)"""
        row = tl.program_id(0) * M + tl.arange(0, M)
        y = _value(x_ptr, g_ptr, h_ptr, u_ptr, factor, row, tl.program_id(1) * C + tl.arange(0, C), (row < N)[:, None], D, HD, GELU, R, C, M)
        tl.store(top_ptr + tl.program_id(0) * grid + tl.program_id(1), tl.max(tl.max(tl.abs(y), 1), 0))

    @triton.jit
    def k_value(x_ptr, g_ptr, h_ptr, u_ptr, factor, scale_ptr, q_ptr, b_ptr, N, D: tl.constexpr, HD: tl.constexpr, R: tl.constexpr,
                C: tl.constexpr, M: tl.constexpr, GELU: tl.constexpr, FP4: tl.constexpr):
        """x * Tor oder gelu(x) als FP4 (1), als fp16 mit einem Maß je Stück (0) oder unverändert für ComfyUIs Matrizen (2)"""
        row = tl.program_id(0) * M + tl.arange(0, M)
        inside = (row < N)[:, None]
        c0 = tl.program_id(1) * C
        c = c0 + tl.arange(0, C)
        y = _value(x_ptr, g_ptr, h_ptr, u_ptr, factor, row, c, inside, D, HD, GELU, R, C, M)
        if FP4 == 1:
            _store_fp4(y, q_ptr, b_ptr, tl.load(scale_ptr), row, c0, inside, D, C, M)
        elif FP4 == 0:
            _store_half(y, q_ptr, b_ptr + tl.program_id(0) * (D // C) + tl.program_id(1), row.to(tl.int64)[:, None] * D + c[None, :], inside)
        else:
            tl.store(q_ptr + row.to(tl.int64)[:, None] * D + c[None, :], y.to(q_ptr.dtype.element_ty), mask=inside)

    @triton.jit
    def k_matrix(a_ptr, t_ptr, w_ptr, b_ptr, o_ptr, N, D: tl.constexpr, O: tl.constexpr, C: tl.constexpr, KS: tl.constexpr, M: tl.constexpr):
        """a @ W + b in 16 Bit: je KS Werte in fp16 aufsummiert (auf GeForce doppelt so schnelle Rechenwerke), darüber in fp32, also genauer als bf16. a und
        sein Maß t kommen aus _store_half"""
        row = tl.program_id(0).to(tl.int64) * M + tl.arange(0, M)
        inside = (row < N)[:, None]
        o = tl.program_id(1) * C + tl.arange(0, C)
        e = tl.arange(0, KS)
        part = tl.program_id(0) * (M // 32) + tl.arange(0, M // 32)
        y = tl.zeros((M, C), dtype=tl.float32)
        for ks in range(0, D, KS):
            a = tl.load(a_ptr + row[:, None] * D + ks + e[None, :], mask=inside, other=0.0)
            w = tl.load(w_ptr + o[:, None] * D + ks + e[None, :])
            times = tl.load(t_ptr + part * (D // 128) + ks // 128, mask=part * 32 < N, other=0.0)
            more = tl.dot(a, tl.trans(w), out_dtype=tl.float16).to(tl.float32)
            y += tl.reshape(tl.reshape(more, (M // 32, 32, C)) * times[:, None, None], (M, C))
        tl.store(o_ptr + row[:, None] * O + o[None, :], (y + tl.load(b_ptr + o)[None, :]).to(o_ptr.dtype.element_ty), mask=inside)


def _up(a, b):
    return (a + b - 1) // b


def _plain(linear):
    """Schicht ohne Sonderwege? Dann liefert CastBiasWeightContext Gewicht und Bias fertig; eine LoRA rechnet Beside daneben."""
    return (not linear.weight_function and not linear.bias_function and not getattr(linear, "comfy_force_cast_weights", False)
            and not getattr(linear, "_full_precision_mm", False) and not getattr(linear, "comfy_force_forward", False)
            and getattr(linear, "pre_quant_scale", None) is None
            and (isinstance(linear.weight, comfy.ops.QuantizedTensor) and linear.layout_type == "TensorCoreNVFP4Layout"
                 or not isinstance(linear.weight, comfy.ops.QuantizedTensor) and linear.weight.dtype in (torch.bfloat16, torch.float16)))


def _way(linear):
    """Wer rechnet diese Matrix? 1: comfy-kitchen in FP4 mit unserem Eingang, 0: k_matrix in 16 Bit, 2: ComfyUIs Schicht selbst (INT8, W4A8 und alles
    andere), sie bekommt den Eingang fertig in bf16. Der FP4-Kern braucht eine RTX 50, die Schicht sagt das über _full_precision_mm. Auf einer Radeon
    immer 2: FP4 gibt es dort nicht, und Summen in fp16 sind nicht schneller."""
    if on_radeon():
        return 2
    return (1 if isinstance(linear.weight, comfy.ops.QuantizedTensor) else 0) if _plain(linear) else 2


class _Weight(comfy.ops.CastBiasWeightContext):
    def __init__(self, linear, device):
        super().__init__(linear, None, dtype=torch.bfloat16, device=device, bias_dtype=torch.bfloat16, offloadable=True,
                         compute_dtype=torch.bfloat16, want_requant=True)


class _Known(comfy.ops.CastBiasWeightContext):
    """Dasselbe für INT8 und W4A8, so wie ComfyUIs Schicht es selbst holt"""
    def __init__(self, linear, device):
        super().__init__(linear, None, dtype=linear.weight.dtype, device=device, bias_dtype=torch.bfloat16, offloadable=True,
                         compute_dtype=torch.bfloat16, want_requant=True)


@contextlib.contextmanager
def _matrix(linear, way, device):
    """Eine Matrix als Funktion eines _Input. Ihr Gewicht wird einmal geholt und gilt für alle Stücke; wessen Eingang ComfyUI erst umrechnet
    (fp8, GGUF), den rechnet seine Schicht Stück für Stück selbst. In beiden Fällen ohne den Zusatz von Beside: Die LoRA addieren unsere Kerne."""
    if way == 2 and not _only_weight(linear):
        yield lambda to: type(linear).forward(linear, to.data[None])[0]
        return
    with (_Known if way == 2 else _Weight)(linear, device) as (weight, bias):
        if way == 2:
            weight = weight.to(dtype=torch.bfloat16)
            yield lambda to: torch.nn.functional.linear(to.data[None], weight, bias)[0]
            return
        if isinstance(weight, comfy.ops.QuantizedTensor) != (way == 1):
            raise RuntimeError("Gewicht und Eingang in verschiedenen Formaten")
        if way == 1:
            yield lambda to: torch.nn.functional.linear(to.packed(), weight, bias)
            return
        out = weight.shape[0]
        weight = weight.to(torch.float16).contiguous()
        bias = torch.zeros(out, dtype=torch.bfloat16, device=device) if bias is None else bias.contiguous()

        def run(to):
            y = torch.empty((to.rows, out), dtype=torch.bfloat16, device=device)
            k_matrix[(_up(to.rows, 128), out // 256)](to.data, to.block, weight, bias, y, to.rows, D=to.width, O=out, C=256, KS=64, M=128,
                                                      num_warps=8, num_stages=3)
            return y
        yield run


def _only_weight(linear):
    """Rechnet ComfyUI hier mit gewandeltem Gewicht und unverändertem Eingang (INT8 und W4A8)?"""
    return (isinstance(linear.weight, comfy.ops.QuantizedTensor) and getattr(linear, "layout_type", None) is not None
            and not getattr(linear, "_full_precision_mm", False) and not getattr(linear, "comfy_force_cast_weights", False)
            and not linear.weight_function and not linear.bias_function and getattr(linear, "pre_quant_scale", None) is None
            and not comfy.ops.QUANT_ALGOS.get(getattr(linear, "quant_format", None), {}).get("quantize_input", True))


STRIPE = int(os.getenv("NVAI_LTX_STRIPE") or 16384)  # so viele Punkte auf einmal rechnet die Zwischenschicht, Vielfaches von 128 (Kacheln der Kerne)
LEAST = int(os.getenv("NVAI_LTX_LEAST") or 6000)  # darunter wartet die Karte auf den Prozessor, dort ist ComfyUIs Weg schneller (720p, erste Stufe: 3520)
RANKS = 256  # darüber rechnet ComfyUI die LoRA wie gewohnt in die Gewichte


def _loras(patches, linear):
    """Alle Einträge eines Gewichts schlichte LoRAs? Dann (down, up, Stärke) je LoRA, sonst nichts"""
    found = []
    for entry in patches or ():
        strength, adapter, base, offset, function = entry
        parts = getattr(adapter, "weights", None)
        if getattr(adapter, "name", "") != "lora" or base != 1.0 or offset is not None or function is not None or not isinstance(parts, (tuple, list)):
            return []
        up, down, alpha, mid, dora, *rest = parts
        if mid is not None or dora is not None or any(p is not None for p in rest) or up.ndim != 2 or down.ndim != 2 \
                or up.shape[1] != down.shape[0] or (up.shape[0], down.shape[1]) != (linear.out_features, linear.in_features):
            return []
        found.append((down, up, float(strength) * (float(alpha) / down.shape[0] if alpha is not None else 1.0)))
    return found if 0 < sum(d.shape[0] for d, _, _ in found) <= RANKS else []


PIECE = 8192  # so viele Punkte auf einmal rechnet die LoRA neben einer Schicht von ComfyUI


class Beside:
    """LoRAs eines Blocks neben den Gewichten: Ausgabe = Eingang @ Gewicht + (Eingang @ down) @ up. ComfyUI rechnet sie sonst in jedem Schritt neu in
    jedes Gewicht, das nicht auf der Karte bleibt (Gewicht nach 16 Bit, addieren, zurück nach FP4), und lädt beim Wechsel der LoRA das Modell neu."""

    def __init__(self):
        self.parts, self.now, self.ranks = {}, {}, ()

    def add(self, linear, found):
        """Alle LoRAs einer Schicht als eine, in fp16; Ränge auf Vielfache von 32 aufgefüllt. Jeder Rang hat die Länge 1: Eingang @ down wird so nie größer
        als der Eingang selbst (fp16 fasst 65.504), und eine schwache LoRA neben einer starken fällt nicht in den Bereich, in dem fp16 Stellen verliert"""
        down = torch.cat([d.float() for d, _, _ in found])
        rank = down.norm(dim=1, keepdim=True).clamp(min=1e-30)
        up = torch.cat([u.float() * f for _, u, f in found], 1) * rank.T
        most = up.abs().amax().clamp(min=1e-30)
        more = -down.shape[0] % 32
        down, up = torch.nn.functional.pad(down / rank, (0, 0, 0, more)), torch.nn.functional.pad(up / most, (0, more))
        self.parts[linear] = (down.half().contiguous(), up.half().contiguous(), float(most))

    def pack(self):
        """Ein Stück Speicher je Block, fest im RAM: ein Weg zur Karte statt zwanzig"""
        self.ranks = tuple(sorted({d.shape[0] for d, _, _ in self.parts.values()}))
        if self.parts:
            flat = torch.cat([t.flatten() for d, u, _ in self.parts.values() for t in (d, u)])
            try:
                flat = flat.pin_memory()
            except RuntimeError:
                pass
            self.flat, at = flat, 0
            for linear, (d, u, factor) in self.parts.items():
                self.parts[linear] = (at, d.shape, at + d.numel(), u.shape, factor)
                at += d.numel() + u.numel()
        return self

    def __enter__(self):
        if self.parts:
            flat = self.flat.to(mm.get_torch_device(), non_blocking=True)
            for linear, (d0, d, u0, u, factor) in self.parts.items():
                self.now[linear] = (flat[d0:d0 + d.numel()].view(d), flat[u0:u0 + u.numel()].view(u), factor)
                linear.forward, linear.comfy_force_forward = self.forward(linear, linear.forward), True
        return self

    def __exit__(self, *_):
        for linear in self.now:
            del linear.forward, linear.comfy_force_forward
        self.now.clear()

    def forward(self, linear, usual):
        def run(x, *args, **kwargs):
            down, up, factor = self.now[linear]
            y, wide = usual(x, *args, **kwargs), up.float()
            for a in range(0, x.shape[-2], PIECE):  # am Stück hielte ein langer Clip den Eingang dreimal (je 3 GB)
                low = torch.nn.functional.linear((x[..., a:a + PIECE, :] * 0.125).to(down.dtype), down)
                y[..., a:a + PIECE, :].add_(torch.nn.functional.linear(low.float(), wide).to(y.dtype), alpha=factor * 8.0)
            return y
        return run

    def low(self, linear, into):
        """(h, up, Faktor) für die Kerne; None ohne LoRA auf dieser Schicht"""
        if linear not in self.now:
            return None
        down, up, factor = self.now[linear]
        h = torch.empty((into.rows, down.shape[0]), dtype=torch.float16, device=down.device)
        k_down[(_up(into.rows, 64), down.shape[0] // 32)](into.data, into.block, down, h, into.rows, D=into.width, R=down.shape[0],
                                                          FP4=into.way, KS=64, M=64, num_warps=4)
        return h, up, factor * (2688.0 * into.known if into.fp4 else 8.0)


class _Input:
    """Eingang einer oder mehrerer Matrizen, einmal gewandelt (_way): FP4 mit Skalen, fp16 mit einem Maß je Stück oder bf16 für ComfyUIs Schichten"""

    def __init__(self, rows, width, way, device):
        self.rows, self.width, self.way, self.fp4 = rows, width, int(way), int(way) == 1
        if self.fp4:
            self.data = torch.empty((_up(rows, 16) * 16, width // 2), dtype=torch.uint8, device=device)
            self.data[rows:].zero_()
            self.block = torch.empty((_up(rows, 128) * 128, width // 16), dtype=torch.float8_e4m3fn, device=device)
            self.block[-128:].zero_()
            self.scale = self.known = None
        else:
            self.data = torch.empty((rows, width), dtype=torch.bfloat16 if self.way == 2 else torch.float16, device=device)
            self.block = self.data if self.way == 2 else torch.empty((_up(rows, 32), width // 128), device=device)
            self.scale = self.known = None

    def packed(self):
        from comfy_kitchen.tensor import TensorCoreNVFP4Layout
        params = TensorCoreNVFP4Layout.Params(scale=self.scale, orig_dtype=torch.bfloat16, orig_shape=(self.rows, self.width), block_scale=self.block)
        return comfy.ops.QuantizedTensor(self.data, "TensorCoreNVFP4Layout", params)

    def to(self, linear):
        with _matrix(linear, self.way, self.data.device) as run:
            return run(self)

    def part(self, a, z):
        """Zeilen a bis z, a ein Vielfaches von 128. FP4 hat hinter der letzten Zeile Nullen bis zur vollen Kachel, die bleiben dabei"""
        to = copy.copy(self)
        to.rows = z - a
        to.data = self.data[a:_up(z, 16) * 16] if self.fp4 else self.data[a:z]
        to.block = self.block[a:_up(z, 128) * 128] if self.fp4 else to.data if self.way == 2 else self.block[a // 32:_up(z, 32)]
        return to


class Turn:
    """Drehung der Bildfelder als Ort und Frequenz. Für ComfyUIs eigenen Block gibt es sie auch fertig (full): außerhalb des Speicherplans, weil
    sie dann bis zum Ende des Schritts bleibt. Ein Turn darf sich nie selbst festhalten (Ring): Den räumt Python irgendwann weg, und
    wird Speicher des Plans in einem anderen Block oder in einer Pause frei, endet das ganze Programm bei der nächsten Freigabe."""

    def __init__(self, rates, where, pad, head, make=None):
        self.rates, self.where, self.pad, self.head, self.make, self.kept = rates, where, pad, head, make, None

    def part(self, rows):
        return Turn(self.rates, self.where[rows], self.pad, self.head)

    def full(self):
        if self.kept is None:
            with aside():
                self.kept = self.make() if self.make else (self.table(slice(None))[None].to(torch.bfloat16), True)
        return self.kept

    def table(self, rows):
        """Diese Zeilen ausgerechnet, so wie ComfyUI seine Tabelle baut"""
        angle = (self.rates[:, None] * self.where[rows][:, None, :]).flatten(1)
        angle = torch.nn.functional.pad(angle, (self.pad, 0)).unflatten(1, (-1, self.head // 2))
        return torch.stack((angle.cos(), -angle.sin(), angle.sin(), angle.cos()), dim=-1).unflatten(-1, (2, 2))


def turns(net, original):
    """Ersatz für _precompute_freqs_cis: für lange Reihen von Feldern eine Turn. Stimmt sie an 64 Stellen nicht mit ComfyUIs Tabelle überein
    (andere Fassung, andere Anordnung), bleibt es bei der Tabelle."""
    from comfy.ldm.lightricks import model as lt
    fits = {}

    def precompute(grid, dim, out_dtype, theta=10000.0, max_pos=(20, 2048, 2048), use_middle_indices_grid=False, num_attention_heads=32):
        def usual(part=grid):
            return original(part, dim=dim, out_dtype=out_dtype, theta=theta, max_pos=list(max_pos), use_middle_indices_grid=use_middle_indices_grid,
                            num_attention_heads=num_attention_heads)
        key = (dim, grid.shape[1], num_attention_heads, use_middle_indices_grid)
        if grid.shape[0] != 1 or grid.shape[2] < LEAST or STATE["off"] or fits.get(key) is False:
            return usual()
        rates = net.freq_grid_generator(theta, grid.shape[1], dim, grid.device).to(grid.device, torch.float32)
        where = lt.generate_freqs(torch.ones(1, device=grid.device), grid, max_pos, use_middle_indices_grid)[0].float().contiguous()
        turn = Turn(rates, where, dim // 2 - rates.numel() * grid.shape[1], dim // num_attention_heads, usual)
        if key not in fits:
            some = torch.linspace(0, grid.shape[2] - 1, 64, device=grid.device).long()
            (matrix, split), mine = usual(grid[:, :, some]), turn.table(some) if turn.pad >= 0 else None
            fits[key] = bool(split) and mine is not None and matrix.shape[1:] == mine.shape and float((mine - matrix[0]).abs().max()) < 0.01
            if not fits[key]:
                LOG.info("NVAILTXFast: Drehtabellen bleiben, wie ComfyUI sie baut (%s)", key)
                return usual()
        return turn
    return precompute


class Block:
    """Ein Modellblock: das Bild über die Kerne oben, Ton und Text über die Teile von ComfyUI. Reihenfolge wie BasicAVTransformerBlock."""

    def __init__(self, block):
        self.block, self.scales, self.built, self.found = block, {}, None, {}
        self.ways, self.kind = {}, ""
        self.linears = [(f"{a}.{m}", getattr(getattr(block, a), m) if m != "to_out" else getattr(block, a).to_out[0])
                        for a in ("attn1", "attn2", "audio_to_video_attn", "video_to_audio_attn") for m in ("to_q", "to_k", "to_v", "to_out")]
        self.linears += [("ff.0", block.ff.net[0].proj), ("ff.2", block.ff.net[2])]
        self.side = Beside()

    def prepare(self, device):
        """Eingemessene Eingangsskalen der Datei auf die Karte, einmal vor dem Rechnen (nicht im Speicherplan eines Blocks)"""
        for _, linear in self.linears:
            known = getattr(linear, "input_scale", None)
            self.scales[linear] = (None, None) if known is None else (torch.tensor(float(known), dtype=torch.float32, device=device), float(known))
        return self

    def scale(self, to, *linears):
        """Skala der Datei für einen Eingang, wie ComfyUI sie benutzt; False = selbst messen"""
        known = [self.scales[m][1] for m in linears]
        if any(k != known[0] for k in known):
            raise RuntimeError("verschiedene Eingangsskalen")
        to.scale, to.known = self.scales[linears[0]]
        return to.scale is not None

    def measured(self, to, top):
        """Ohne Skala in der Datei: aus dem größten Betrag, wie ComfyUI"""
        to.scale = top.amax() / 2688.0
        to.known = float(to.scale) if self.side.now else None

    def unfit(self, args):
        """Warum dieser Aufruf nicht passt, sonst leer. Der Aufbau (Schichten, Köpfe) ändert sich nicht und wird einmal geprüft."""
        b, t = self.block, args["transformer_options"]
        vx, ax = args["img"]
        if vx.shape[0] != 1 or vx.dtype != torch.bfloat16 or not vx.is_contiguous() or ax.numel() == 0 or mm.in_training:
            return f"Eingang {tuple(vx.shape)} {vx.dtype}, Ton {tuple(ax.shape)}"
        if vx.shape[1] < LEAST:
            return f"{vx.shape[1]} Punkte"
        if t.get("stg_skip_self_attn") or any(t.get(k) is False for k in ("run_vx", "run_ax", "a2v_cross_attn", "v2a_cross_attn")):
            return "Führung ohne einen Teil der Blöcke"
        if any(self.index(args[k], vx.shape[1]) is None for k in ("v_timestep", "v_cross_scale_shift_timestep", "v_cross_gate_timestep")):
            return "Zeitwerte je Punkt"
        if self.built is None:
            self.built = ("anderer Blockaufbau" if not b.cross_attention_adaln or b.attn1.to_gate_logits is None or b.attn1.dim_head != 128 else "")
        if self.built:
            return self.built
        self.ways = {linear: _way(linear) for _, linear in self.linears}  # vor Beside, das seine Schichten markiert
        first = b.attn1.to_q
        self.kind = ("fp16", "fp4", str(getattr(first, "layout_type", None) or first.weight.dtype))[self.ways[first]] + ("+" if 2 in self.ways.values() else "")
        return ""

    def way(self, *linears):
        ways = {self.ways[m] if m in self.ways else _way(m) for m in linears}
        return ways.pop() if len(ways) == 1 else 2

    def index(self, t, rows):
        """Welcher Zeitwert gilt für welche Zeile: einer für alle, einer je Bild oder (nvai_ltx_time.py) einer je Rauschpegel. None = je Zeile einer.
        Lebt nur für diesen Aufruf: ComfyUI plant den Speicher je Block und bricht ab, wenn einer etwas aus einem früheren Block freigibt."""
        known = getattr(t, "index", None)
        count = (t.data if hasattr(t, "patches_per_frame") else t).shape[1]
        per = rows if count == 1 else t.patches_per_frame if hasattr(t, "patches_per_frame") else 1
        if count > 512 or (known.numel() if known is not None else (per or 1) * count) != rows:
            return None
        key = (rows, per if known is None else id(known))
        if key not in self.found:
            self.found[key] = (torch.arange(rows, device=mm.get_torch_device()) // per if known is None else known).to(torch.int32).contiguous()
        return self.found[key]

    def values(self, table, t, count, rows):
        """Verschiebung, Maß und Tor je Zeitwert statt je Zeile, dazu die Zuordnung"""
        data = (t.data if hasattr(t, "patches_per_frame") else t).reshape(-1, count, table.shape[-1])
        return (table.to(data.device, data.dtype)[None] + data).float().transpose(0, 1).contiguous().unbind(0), self.index(t, rows)

    def step(self, x, add=None, norm=True):
        """x += out * Tor (add: Ausgabe, Tor, Zuordnung, LoRA); dann der Kehrwert der Größe je Zeile"""
        rows, width = x.shape
        out, gate, levels, low = add or (x, x, x, None)
        h, up, factor = low or (x, x, 0.0)
        r = torch.empty(rows, device=x.device) if norm else x
        k_step[(_up(rows, 16),)](x, out, gate, levels, r, h, up, factor, rows, D=width, R=up.shape[1] if low else 0, ADD=add is not None, NORM=norm, KS=128, M=16,
                                 num_warps=4)
        return r

    def modulated(self, x, norm, add, *linears):
        """x += add; Eingang norm(x) * n + s für alle genannten Schichten, dazu die Kehrwerte je Zeile"""
        rows, width = x.shape
        way = self.way(*linears)
        fp4, r, to = way == 1, self.step(x, add), _Input(rows, width, way, x.device)
        n, s, index = norm
        if fp4 and not self.scale(to, *linears):
            grid = width // 128
            top = torch.empty(_up(rows, 32) * grid, device=x.device)
            k_most[(_up(rows, 32), grid)](x, n, s, index, r, top, rows, grid, D=width, C=128, M=32, num_warps=4)
            self.measured(to, top)
        k_modulated[(_up(rows, 32), width // 128)](x, n, s, index, r, to.scale if fp4 else r, to.data, to.block, rows,
                                                  D=width, C=128, M=32, FP4=way, num_warps=4)
        return to, r

    def full(self, into, linear, run=None):
        """Ausgabe samt LoRA; run: die schon geholte Matrix, wenn mehrere Stücke sie brauchen"""
        y, low = run(into) if run else into.to(linear), self.side.low(linear, into)
        if low:
            h, up, factor = low
            k_beside[(_up(into.rows, 64), y.shape[1] // 128)](y, h, up, factor, into.rows, D=y.shape[1], R=up.shape[1], C=128, M=64, num_warps=4)
        return y

    def gates(self, x, norm, r, linear):
        rows, width = x.shape
        n, s, index = norm
        out = torch.empty((rows, linear.weight.shape[0]), device=x.device)
        tile, piece = (64, 32) if on_radeon() else (128, 64)  # RDNA hat 64 KB gemeinsamen Speicher je Gruppe, mit 128 Zeilen bräuchte der Kern 85
        with _Weight(linear, x.device) as (weight, bias):
            k_gates[(_up(rows, tile),)](x, n, s, index, r, weight.t().contiguous(), bias.contiguous(), out, rows, D=width, H=out.shape[1], KS=piece,
                                        M=tile, num_warps=4, num_stages=1)
        return out

    def rope(self, x, norm, pe, to=None):
        """In x selbst oder in die Spalten to eines breiteren Stücks"""
        rows, width = x.shape
        to = x if to is None else to
        with norm.cast_weight(x) as (weight, _):
            if isinstance(pe, Turn):
                k_turn[(_up(rows, 2),)](x, weight.to(x.dtype).contiguous(), pe.rates, pe.where, to, rows, D=width, O=to.stride(0), HD=pe.head,
                                        AX=pe.where.shape[1], PAD=pe.pad, M=2, num_warps=8)
                return to
            matrix = pe[0] if pe is not None else x
            if pe is not None and not pe[1]:
                raise RuntimeError("Drehung in anderer Anordnung")
            head = 2 * matrix.shape[-3] if pe is not None else 64
            k_rope[(_up(rows, 2),)](x, weight.to(x.dtype).contiguous(), matrix.contiguous(), to, rows, D=width, O=to.stride(0), HD=head,
                                    ROPE=pe is not None, M=2, num_warps=8)
        return to

    def out(self, y, gates, linear, head):
        """to_out(y * Tor je Kopf), die LoRA kommt beim Addieren dazu (step)"""
        into = self.value(y, gates, head, False, linear)
        return into.to(linear), self.side.low(linear, into)

    def value(self, y, gates, head, gelu, linear, low=None):
        rows, width = y.shape
        way = self.way(linear)
        fp4, to = way == 1, _Input(rows, width, way, y.device)
        h, up, factor = low or (y, y, 0.0)
        grid, rank = width // 128, up.shape[1] if low else 0
        if fp4 and not self.scale(to, linear):
            top = torch.empty(_up(rows, 32) * grid, device=y.device)
            k_top[(_up(rows, 32), grid)](y, gates, h, up, factor, top, rows, grid, D=width, HD=head, R=rank, C=128, M=32, GELU=gelu, num_warps=4)
            self.measured(to, top)
        # FP4 mit LoRA in 16 Zeilen je Kachel: Mit 32 übersetzt Triton 3.8 das Packen nach einer Matrix falsch (jede zweite Hälfte bliebe leer)
        tile = 16 if low and fp4 else 32
        k_value[(_up(rows, tile), grid)](y, gates, h, up, factor, to.scale if fp4 else gates, to.data, to.block, rows, D=width, HD=head,
                                        R=rank, C=128, M=tile, GELU=gelu, FP4=way, num_warps=4)
        return to

    def streamed(self, into, attn, pe, mask, options):
        """Spark mit q, k und v in Stücken: ComfyUIs Kern wandelt jedes gleich nach INT8, am Stück lägen alle drei zugleich in 16 Bit auf der Karte.
        Seine Norm je Kopf wird zur Eins (x / sqrt(Mittel + 2^40) * 2^20), seine Drehung auch: Norm und Drehung macht k_rope, denn LTX normiert
        über alle Köpfe und dreht jeden anders. None: Hier rechnet der übliche Weg (kein Spark, zu wenige Punkte, Maske)."""
        sparse = options.get("chunked_attention_override")
        if sparse is None or mask is not None:
            return None
        rows, width = into[0].rows, attn.to_q.out_features
        one = torch.full((attn.dim_head,), 2.0 ** 20, dtype=torch.bfloat16, device=into[0].data.device)
        still = torch.eye(2, device=one.device).expand(1, 1, rows, attn.dim_head // 32, 2, 2)

        def pieces(size):
            all_rows = into[0]
            device = all_rows.data.device
            with _matrix(attn.to_q, all_rows.way, device) as q, _matrix(attn.to_k, all_rows.way, device) as k, _matrix(attn.to_v, all_rows.way, device) as v:
                for a in range(0, rows, size):
                    z = min(a + size, rows)
                    piece, turn = all_rows.part(a, z), pe.part(slice(a, z)) if isinstance(pe, Turn) else (pe[0].narrow(1, a, z - a), *pe[1:])
                    wide = torch.empty((z - a, 3 * width), dtype=torch.bfloat16, device=device)
                    self.rope(self.full(piece, attn.to_q, q), attn.q_norm, turn, wide[:, :width])
                    self.rope(self.full(piece, attn.to_k, k), attn.k_norm, turn, wide[:, width:2 * width])
                    wide[:, 2 * width:] = self.full(piece, attn.to_v, v)
                    yield wide
            into.clear()
        # Unter einer bekannten Kennung nähme der Kern das Maß der Werte vom vorigen Aufruf, beim ersten Clip nach dem Start also von der Probe; der wich
        # dann bei gleichem Seed in Kleinigkeiten ab. Mit neuer Kennung misst er jedes Stück selbst: gleich genau, gleich schnell, ohne Gedächtnis
        out = sparse(pieces, attn.heads, still, one, one, 2.0 ** 40, {**options, "block_index": (id(self.block), next(CALLS))})
        return None if out is None else out[0]

    def middle(self, x, norm, gate, at):
        """Zwischenschicht in Stücken: Zwischen ihren beiden Matrizen ist sie viermal so breit, am Stück wäre sie der größte Posten im Block"""
        first, last, rows = self.block.ff.net[0].proj, self.block.ff.net[2], x.shape[0]
        into, _ = self.modulated(x, norm, None, first)
        with _matrix(first, into.way, x.device) as widen, _matrix(last, self.way(last), x.device) as narrow:
            for a in range(0, rows, STRIPE):
                z = min(a + STRIPE, rows)
                piece = into.part(a, z)
                wide, low = widen(piece), self.side.low(first, piece)
                piece = self.value(wide, wide, 128, True, last, low)
                del wide
                out, low = narrow(piece), self.side.low(last, piece)
                del piece
                self.step(x[a:z], (out, gate, at[a:z], low), False)
                del out, low

    def attend(self, attn, qkv, mask, options):
        """Leert die Liste: Hält niemand sonst q, k und v, gibt ComfyUIs INT8-Attention sie frei, sobald sie gewandelt sind (je 0,8 GB bei 10 s)"""
        from comfy.ldm.lightricks import model as lt
        attention = comfy.ldm.modules.attention
        q, k, v = (t[None] if t.ndim == 2 else t for t in qkv)
        qkv.clear()
        if isinstance(mask, lt.GuideAttentionMask):
            return lt._attention_with_guide_mask(q, k, v, attn.heads, mask, attn_precision=attn.attn_precision, transformer_options=options,
                                                 preferred_attention=attn.comfy_attention)[0]
        q, k, v = attention.AttentionTensorContainer(q), attention.AttentionTensorContainer(k), attention.AttentionTensorContainer(v)
        return attention.optimized_attention(q, k, v, attn.heads, mask=mask, attn_precision=attn.attn_precision, transformer_options=options,
                                             preferred_attention=attn.comfy_attention)[0]

    def __call__(self, a):
        from comfy.ldm.lightricks import model as lt
        b, options = self.block, a["transformer_options"]
        (vx, ax), v_pe = a["img"], a["v_pe"]
        x = vx[0]
        rows = x.shape[0]
        rms = comfy.ldm.common_dit.rms_norm
        t, at = self.values(b.scale_shift_table, a["v_timestep"], 9, rows)

        # Bild auf sich selbst
        norm = (1 + t[1], t[0], at)
        into, r = self.modulated(x, norm, None, b.attn1.to_q, b.attn1.to_k, b.attn1.to_v)
        gates = self.gates(x, norm, r, b.attn1.to_gate_logits)
        into, mask = [into], a.get("self_attention_mask")
        out = self.streamed(into, b.attn1, v_pe, mask, options)
        if out is None:
            into = into[0]
            qkv = [self.rope(self.full(into, b.attn1.to_q), b.attn1.q_norm, v_pe), self.rope(self.full(into, b.attn1.to_k), b.attn1.k_norm, v_pe),
                   self.full(into, b.attn1.to_v)]
            del into
            out = self.attend(b.attn1, qkv, mask, options)
        out, low = self.out(out, gates, b.attn1.to_out[0], b.attn1.dim_head)

        # Bild auf den Text
        norm = (1 + t[7], t[6], at)
        into, r = self.modulated(x, norm, (out, t[2], at, low), b.attn2.to_q)
        del out, low
        gates = self.gates(x, norm, r, b.attn2.to_gate_logits)
        qkv = [self.rope(self.full(into, b.attn2.to_q), b.attn2.q_norm, None)]
        del into
        prompt = a["v_prompt_timestep"]
        shift, scale = (b.prompt_scale_shift_table[None, None].to(device=vx.device, dtype=vx.dtype) + prompt.reshape(1, prompt.shape[1], 2, -1)).unbind(dim=2)
        text = a["v_context"] * (1 + scale) + shift
        qkv += [b.attn2.k_norm(b.attn2.to_k(text)), b.attn2.to_v(text)]
        out = self.attend(b.attn2, qkv, a["attention_mask"], options)
        del text
        out, low = self.out(out, gates, b.attn2.to_out[0], b.attn2.dim_head)
        left = (out, t[8], at, low)

        # Ton auf sich selbst und auf den Text
        a_time = a["a_timestep"]
        shift, scale = b.get_ada_values(b.audio_scale_shift_table, 1, a_time, slice(0, 2))
        got = b.audio_attn1(rms(ax) * (1 + scale) + shift, pe=a["a_pe"], transformer_options=options)
        ax.addcmul_(got, b.get_ada_values(b.audio_scale_shift_table, 1, a_time, slice(2, 3))[0])
        ax.add_(b._apply_text_cross_attention(ax, a["a_context"], b.audio_attn2, b.audio_scale_shift_table, b.audio_prompt_scale_shift_table,
                                              a_time, a["a_prompt_timestep"], a["attention_mask"], options))
        tone = rms(ax)

        # Ton zum Bild
        attn = b.audio_to_video_attn
        c, at_c = self.values(b.scale_shift_table_a2v_ca_video[:4], a["v_cross_scale_shift_timestep"], 4, rows)
        g, at_g = self.values(b.scale_shift_table_a2v_ca_video[4:], a["v_cross_gate_timestep"], 1, rows)
        sound = b.get_ada_values(b.scale_shift_table_a2v_ca_audio[:4, :], 1, a["a_cross_scale_shift_timestep"])
        norm = (1 + c[0], c[1], at_c)
        into, r = self.modulated(x, norm, left, attn.to_q)
        del out, low, left
        gates = self.gates(x, norm, r, attn.to_gate_logits)
        qkv = [self.rope(self.full(into, attn.to_q), attn.q_norm, a["v_cross_pe"])]
        del into
        heard = tone * (1 + sound[0]) + sound[1]
        qkv += [lt.apply_rotary_emb(attn.k_norm(attn.to_k(heard)), a["a_cross_pe"]), attn.to_v(heard)]
        out = self.attend(attn, qkv, None, options)
        out, low = self.out(out, gates, attn.to_out[0], attn.dim_head)
        del gates

        # Bild zum Ton
        attn = b.video_to_audio_attn
        norm = (1 + c[2], c[3], at_c)
        into, _ = self.modulated(x, norm, (out, g[0], at_g, low), attn.to_k, attn.to_v)
        del out, low
        qkv = [self.rope(self.full(into, attn.to_k), attn.k_norm, a["v_cross_pe"]), self.full(into, attn.to_v)]
        del into
        heard = tone * (1 + sound[2]) + sound[3]
        qkv.insert(0, lt.apply_rotary_emb(attn.q_norm(attn.to_q(heard)), a["a_cross_pe"]))
        got = self.attend(attn, qkv, None, options)
        got = got.view(1, ax.shape[1], attn.heads, attn.dim_head) * (2.0 * torch.sigmoid(attn.to_gate_logits(heard))).unsqueeze(-1)
        got = attn.to_out(got.view(1, ax.shape[1], -1))
        ax.addcmul_(got, b.get_ada_values(b.scale_shift_table_a2v_ca_audio[4:, :], 1, a["a_cross_gate_timestep"])[0])

        # Zwischenschicht
        self.middle(x, (1 + t[4], t[3], at), t[5], at)

        shift, scale = b.get_ada_values(b.audio_scale_shift_table, 1, a_time, slice(3, 5))
        got = b.audio_ff(rms(ax) * (1 + scale) + shift)
        ax.addcmul_(got, b.get_ada_values(b.audio_scale_shift_table, 1, a_time, slice(5, 6))[0])
        return vx, ax


CALLS = itertools.count()
STATE = {"off": "", "proven": set()}  # off: warum der schnelle Weg in dieser Sitzung ruht; proven: Formate, die schon einmal durchliefen


KEPT = weakref.WeakKeyDictionary()  # je Block die zuletzt benutzte LoRA, fertig umgerechnet: Der nächste Clip mit derselben spart 1 s


def _kept_side(block, found):
    """Hält auch die Matrizen der LoRA fest, damit ihre Kennungen eindeutig bleiben"""
    same = [(id(linear), id(down), id(up), factor) for linear, loras in found.items() for down, up, factor in loras]
    if found and KEPT.get(block, (None,))[0] == same:
        return KEPT[block][2]
    side = Beside()
    for linear, loras in found.items():
        side.add(linear, loras)
    if found:
        KEPT[block] = (same, found, side.pack())
    return side.pack() if not found else side


TRIAL = 16384   # so viele Felder rechnet die Probe auf beiden Wegen, genug für die sparsame Attention (ab 12 288)
CLOSE_DB = 6.0  # so nah muss die Probe an ComfyUIs Ergebnis liegen; üblich sind 15 bis 30 dB, ein falsch übersetzter Kern lag unter 5
REASONS = (("Punkte", "small"), ("Triton fehlt", "triton"), ("langsamer", "slower"), ("Probe", "check"), ("unendliche Werte", "check"))


def tell(part, why=""):
    """NVAI-open melden, wer diesen Teil rechnet (server/nvai/own_kernels.py): ohne Grund unsere Kerne, sonst ComfyUI. Stört den Lauf nie."""
    try:
        from server import PromptServer
        to = PromptServer.instance
        to.send_sync("nvai_kernels", {"part": part, "why": why and next((code for text, code in REASONS if text in why), "other")}, to.client_id)
    except Exception:  # noqa: BLE001
        pass


def stand_by(model, why):
    """Unsere Blöcke rechnen hier nicht, obwohl die Karte sie kann (Triton fehlt, Probe nicht bestanden): bei jedem Lauf melden."""
    from comfy.patcher_extension import WrappersMP

    def told(executor, *args, **kwargs):
        tell("steps", why)
        return executor(*args, **kwargs)
    m = model.clone()
    m.add_wrapper_with_key(WrappersMP.OUTER_SAMPLE, "nvai_fast", told)
    return m


class Job:
    """Was die Blöcke eines Auftrags gemeinsam wissen. Dazu das Netz um jeden Schritt des Modells: Enthält sein Ergebnis unendliche Werte
    (in 16 Bit ist bei 65504 Schluss, ein Bild wäre schwarz), rechnet ComfyUI ihn und den Rest des Laufs. Der nächste Lauf beginnt wieder mit
    unseren Blöcken (fresh): ComfyUI hebt den Knoten zwischen zwei Aufträgen auf."""

    def __init__(self, name):
        self.name, self.told, self.off, self.said = name, set(), "", set()

    def say(self, why=""):
        """Je Lauf einmal melden, wer die Blöcke rechnet; ändert es sich unterwegs, noch einmal"""
        if why not in self.said:
            self.said.add(why)
            tell("steps", why)

    def __call__(self, executor, *args, **kwargs):
        out = executor(*args, **kwargs)
        parts = out if isinstance(out, (list, tuple)) else out.unbind() if getattr(out, "is_nested", False) else (out,)
        if self.off or all(bool(torch.isfinite(p).all()) for p in parts if torch.is_tensor(p)):
            return out
        self.off = "unendliche Werte"
        LOG.warning("%s: unendliche Werte in einem Schritt, ComfyUI rechnet ihn und den Rest dieses Laufs", self.name)
        return executor(*args, **kwargs)

    def fresh(self, executor, *args, **kwargs):
        self.off, self.said = "", set()
        return executor(*args, **kwargs)

    def around(self, model):
        from comfy.patcher_extension import WrappersMP
        model.add_wrapper_with_key(WrappersMP.OUTER_SAMPLE, "nvai_fast", self.fresh)
        model.add_wrapper_with_key(WrappersMP.APPLY_MODEL, "nvai_fast", self)


@contextlib.contextmanager
def aside(tidy=True):
    """Außerhalb von ComfyUIs Speicherplan rechnen und den Platz danach zurückgeben: Der Plan merkt sich je Block den vollsten Augenblick und behält
    so viel Speicher bis zum Ende der Stufe. Mit der Probe darin waren es bei 5 s in 1080p 6 GB, bei 12 s lagerte Windows aus.
    Die Pause ist ein Schalter, kein Zähler, und comfy_kitchen schaltet ihn um jede eigene Anforderung: Deshalb gilt der Plan hier so lange als
    nicht laufend, dann lässt es ihn in Ruhe."""
    plan = getattr(sys.modules.get("comfy.model_prefetch"), "MALLOC_GRAPHS", {}).get(threading.get_ident())
    plan = plan if getattr(plan, "_comfy_active", False) else None
    if plan is not None:
        plan.pause()
        plan._comfy_active = False
    try:
        yield
    finally:
        if tidy:
            mm.soft_empty_cache()
        if plan is not None:
            plan._comfy_active = True
            plan.resume()


class Swap:
    """Ersatz für einen Block. Der erste Block jeder Bauart läuft zur Probe auch durch ComfyUI: Geht unser Weg schief oder
    weicht er zu weit ab, übernimmt ComfyUI diesen und alle weiteren."""

    def __init__(self, block, job):
        self.fast, self.job = Block(block), job

    def __call__(self, args, extra):
        try:
            why = STATE["off"] or self.job.off or self.fast.unfit(args)
            with self.fast.side:
                if why:
                    self.job.say(why)
                    if why not in self.job.told:
                        self.job.told.add(why)
                        LOG.info("NVAILTXFast: %s, ComfyUI rechnet wie bisher", why)
                    return self.theirs(args, extra)
                if (self.fast.kind, self.fast.side.ranks) in STATE["proven"]:
                    self.job.say()
                    try:
                        return {"img": self.fast(args)}
                    except mm.InterruptProcessingException:
                        raise
                    except Exception as exc:  # noqa: BLE001 — der Block ist halb überschrieben, ein Zurück gibt es hier nicht
                        if not mm.is_oom(exc):
                            STATE["off"] = f"{type(exc).__name__}: {str(exc)[:200]}"
                            LOG.warning("NVAILTXFast: rechnet ab dem nächsten Auftrag nicht mit (%s)", STATE["off"])
                        raise
                return self.first(args, extra)
        finally:
            self.fast.found.clear()

    def theirs(self, args, extra):
        """ComfyUIs Block. Bei langen Clips läuft auch dort die Zwischenschicht in Stücken: Mit der W4A8-Datei war die Karte bei 10 s in 1080p sonst
        voll, und das Rechenprogramm brach hart ab."""
        args = {**args, **{k: args[k].full() for k in ("v_pe", "v_cross_pe") if isinstance(args.get(k), Turn)}}
        rows, ff = args["img"][0].shape[1], self.fast.block.ff
        if rows <= 4 * STRIPE or "forward" in vars(ff):
            return extra["original_block"](args)
        usual = ff.forward

        def pieces(x):
            out = torch.empty_like(x)
            for a in range(0, rows, 2 * STRIPE):
                out[:, a:a + 2 * STRIPE] = usual(x[:, a:a + 2 * STRIPE])
            return out
        ff.forward = pieces
        try:
            return extra["original_block"](args)
        finally:
            del ff.forward

    def short(self, args):
        """Derselbe Aufruf mit TRIAL Feldern, als wäre der Clip kürzer: die eine Hälfte vom Anfang, die andere vom Ende, denn dort liegen die Vorlagen.
        Kopien, weil beide Wege ihre Eingänge überschreiben."""
        (vx, ax), rows = args["img"], args["img"][0].shape[1]
        count = min(rows, TRIAL)
        frames = {v.patches_per_frame for v in args.values() if (getattr(v, "patches_per_frame", None) or 1) > 1}
        size = frames.pop() if frames else 1
        count -= count % size
        if args.get("self_attention_mask") is not None or frames or rows % size or count < LEAST:
            count = rows  # selten: dann mit allen Feldern
        end = count // size // 2 * size if count < rows else 0
        pick = torch.cat((torch.arange(count - end), torch.arange(rows - end, rows))).to(vx.device)
        out = {**args, "img": (vx[:, pick], ax.clone())}
        for name, v in args.items() if count < rows else ():
            if isinstance(v, Turn):
                out[name] = v.part(pick)
            elif name in ("v_pe", "v_cross_pe"):
                out[name] = (v[0].index_select(1, pick), *v[1:])
            elif hasattr(v, "patches_per_frame"):  # Zeitwerte je Pegel (nvai_ltx_time.py), je Einzelbild oder einer für alle
                if getattr(v, "index", None) is not None:
                    out[name] = type(v)(v.data, v.index[pick])
                elif v.data.shape[1] > 1:
                    out[name] = type(v)(v.data[:, pick[::v.patches_per_frame] // v.patches_per_frame], v.patches_per_frame, True)
            elif name.startswith("v_") and torch.is_tensor(v) and v.ndim == 3 and v.shape[1] == rows:
                out[name] = v[:, pick]
        return out

    def times(self, args, extra):
        """Beide Wege noch zweimal mit den Feldern der Probe, je die kürzere Zeit in ms (erst der eigene). Nur auf einer Radeon, wo das Tempo niemand kennt"""
        took = [math.inf, math.inf]
        for _ in range(2):
            for i, way in enumerate((self.fast, lambda a: self.theirs(a, extra))):
                trial = self.short(args)
                torch.cuda.synchronize()
                began = time.perf_counter()
                way(trial)
                torch.cuda.synchronize()
                took[i] = min(took[i], 1000 * (time.perf_counter() - began))
                self.fast.found.clear()
        return took

    def first(self, args, extra):
        """Probe mit einem Teil der Felder; verglichen wird an jeder siebten Zeile, was der Block am Bild ändert. Dann rechnet den Block, wer recht hat."""
        out, trial = None, self.short(args)
        before = trial["img"][0][:, ::7].float()
        try:
            out = self.fast(trial)[0][:, ::7].float()
        except mm.InterruptProcessingException:
            raise
        except Exception as exc:  # noqa: BLE001 — jeder Fehler: ComfyUI rechnet den Block, und alle weiteren auch
            STATE["off"] = f"{type(exc).__name__}: {str(exc)[:200]}"
        finally:
            self.fast.found.clear()
        del trial
        if out is not None:
            ref = self.theirs(self.short(args), extra)["img"][0][:, ::7].float()
            near = float(10 * torch.log10((ref - before).square().mean() / (out - ref).square().mean().clamp_min(1e-20)))
            if near >= CLOSE_DB:  # auch NaN fällt hier durch
                STATE["proven"].add((self.fast.kind, self.fast.side.ranks))
                LOG.info("NVAILTXFast: Probe %s, LoRA-Ränge %s: %.1f dB", self.fast.kind, self.fast.side.ranks or "keine", near)
                if on_radeon():
                    mine, usual = self.times(args, extra)
                    LOG.info("NVAILTXFast: Radeon-Probe, ComfyUIs Block %.1f ms, eigene Kerne %.1f ms", usual, mine)
                    if mine > 1.05 * usual:
                        STATE["off"] = f"auf dieser Radeon langsamer: {mine:.1f} statt {usual:.1f} ms"
            else:
                STATE["off"] = f"Probe {self.fast.kind}: {near:.1f} dB"
            del ref
        del before, out
        with aside():  # auch die Drehtabellen der Probe zurückgeben
            pass
        self.job.say(STATE["off"])
        if STATE["off"]:
            LOG.warning("NVAILTXFast: rechnet nicht mit (%s), ComfyUI übernimmt", STATE["off"])
            return self.theirs(args, extra)
        return {"img": self.fast(args)}


def unfit(model):
    """Warum der schnelle Weg hier nicht geht, sonst leer"""
    if os.getenv("NVAI_LTX_BLOCKS") == "0":
        return "abgeschaltet"
    if not torch.cuda.is_available():
        return "keine Grafikkarte"
    if on_radeon():
        if not radeon_ok(mm.get_torch_device()):
            return "auf dieser Radeon nicht geprüft"
    elif torch.cuda.get_device_capability(mm.get_torch_device())[0] < 8:
        return "nur auf NVIDIA ab RTX 30"
    try:
        from comfy.ldm.lightricks.av_model import LTXAVModel
        net = model.get_model_object("diffusion_model")
        if not isinstance(net, LTXAVModel):
            return "kein LTX-2.x mit Ton"
    except Exception as exc:  # noqa: BLE001 — eine ComfyUI-Fassung mit anderem Aufbau
        return f"{type(exc).__name__}: {exc}"
    return "Triton fehlt" if triton is None else STATE["off"]


class NVAILTXFast:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"model": ("MODEL",)}}

    RETURN_TYPES = ("MODEL",)
    FUNCTION = "patch"
    CATEGORY = "NVAI"
    DESCRIPTION = "LTX-2.x on NVIDIA from RTX 30: norm, modulation, conversion and gates in one pass each (same accuracy, less time and memory)."

    def patch(self, model):
        why = unfit(model)
        if why:
            LOG.info("NVAILTXFast: %s, ComfyUI rechnet wie bisher", why)
            return (stand_by(model, why) if why in ("Triton fehlt", STATE["off"]) else model,)
        m, job, taken = model.clone(), Job("NVAILTXFast"), 0
        for i, block in enumerate(m.get_model_object("diffusion_model").transformer_blocks):
            swap = Swap(block, job)
            swap.fast.prepare(mm.get_torch_device())
            found = {}
            for name, linear in block.named_modules():
                key = f"diffusion_model.transformer_blocks.{i}.{name}.weight"
                loras = _loras(m.patches.get(key), linear) if key in m.patches and hasattr(linear, "in_features") else []
                if loras:
                    found[linear] = loras
                    del m.patches[key]
            swap.fast.side = _kept_side(block, found)
            taken += len(found)
            m.set_model_patch_replace(swap, "dit", "double_block", i)
        job.around(m)
        try:
            key = "diffusion_model._precompute_freqs_cis"
            m.add_object_patch(key, turns(m.get_model_object("diffusion_model"), m.get_model_object(key)))
        except Exception as exc:  # noqa: BLE001 — dann bleiben die Tabellen
            LOG.info("NVAILTXFast: Drehtabellen bleiben, wie ComfyUI sie baut (%s)", exc)
        # Gleiche Kennung = gleiche Gewichte: Dann lädt ComfyUI zwischen erster und zweiter Stufe nichts neu, auch wenn nur eine die LoRA hat
        m.patches_uuid = uuid.uuid5(uuid.NAMESPACE_OID, f"{m.patches_uuid} beside" if m.patches else f"{id(m.model)} plain")
        LOG.info("NVAILTXFast: %d Blöcke, LoRA neben %d Gewichten, %d Einträge bleiben bei ComfyUI", i + 1, taken, len(m.patches))
        return (m,)


NODE_CLASS_MAPPINGS = {"NVAILTXFast": NVAILTXFast}
NODE_DISPLAY_NAME_MAPPINGS = {"NVAILTXFast": "LTX blocks with fewer trips to memory (NVAI)"}
