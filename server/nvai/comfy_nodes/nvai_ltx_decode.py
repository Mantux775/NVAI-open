"""Nahtloses Dekodieren für den Diffusions-Decoder von LTX-2.4/2.5 (`CausalDiffusionVAE`, ltx-2.5-video-vae-bf16).

Befund 5.12.2026: ComfyUIs „VAE Decode (Tiled)“ zerlegt das Video in Zeitblöcke (64 Bilder) und dekodiert jeden Block
für sich. Der Decoder dieses VAE ist selbst ein Diffusionsmodell, das in einem Schritt aus Rauschen dekodiert; er
erfindet Feinheiten wie Gesichtszüge und Haut. Jeder Block bekam eigenes Rauschen (Seed 0 je Aufruf) und eigenen
Zusammenhang, dazu die Schalter für Anfang und Ende des Videos (`drop_leading_frame`, `pad_trailing`) auch mitten im Video.
An jeder Blockgrenze (bei 121 Bildern die Bilder 56 und 112) wechselten deshalb Gesicht und Feinzeichnung, das Bild an
der Naht war eine Überlagerung beider Fassungen (Schärfe 14-23 % unter den Nachbarn, Geisterbild). ComfyUIs Vorlagen
(Überlappung 16) blenden dieselben zwei Fassungen über 9 Bilder ineinander.

Dieser Knoten:
- gibt jedem Bildpunkt sein eigenes, festes Rauschen: An derselben Stelle sieht jede Kachel dasselbe, egal wie gekachelt
  wird, und seit 1.16.0 auch auf jeder Karte (noise_tile),
- dekodiert zeitlich am Stück, solange es in den Grafikspeicher passt. Reicht er dafür nicht, werden zuerst die Kacheln
  kleiner (seit 1.16.0): Auf 8 GB blieb die Schärfe so über alle 121 Bilder gleich, in Zeitblöcken fiel sie an der Naht
  auf das 0,91-fache. Erst danach Zeitblöcke mit 3 Latent-Bildern (24 Bildern) Überblendung und den Schaltern nur dort,
  wo das Video wirklich anfängt bzw. endet,
- kachelt räumlich gleichmäßig (keine schmale Restkachel am Rand) und ohne Nähte (seit 1.16.0). Am Rand einer Kachel sieht
  der Decoder nur die halbe Umgebung. Gemessen gegen das ungekachelte Bild (1920 x 1088, Mittel je 16er-Block, 99,9 %): in
  den äußersten 32 Pixeln bis zu 42 von 255 Stufen daneben, auch in den Farben, bis 64 Pixel 7 bis 12, danach unter 4.
  Kacheln überlappen deshalb um 128 Pixel, die äußersten 48 zählen nicht, dazwischen ein weicher Übergang. Fünf Szenen: 54
  bis 59 statt 46 bis 50 dB, größte Stufe 3 bis 5 statt 11 bis 24. Bei 5 s auf 16 GB kostet das keine Zeit, weil die
  Kacheln dafür größer sind (4 x 2 statt 5 x 3).
- rechnet die letzte Stufe seit 1.16.0 mit eigenen Kernen (fast_*), wo Triton läuft: NVIDIA ab RTX 30. Dort bleiben 95 % der Zeit: 8
  Blöcke, in denen jeder der 16 Mio. Punkte 11 x 11 x 11 Nachbarn ansieht. Gemessen mit einer Kachel von 576 x 608 und 121 Bildern auf einer
  RTX 5060 Ti: 8,0 -> 2,8 s, höchstens 1 von 255 Stufen Unterschied. Die Zeitscheiben brauchen dabei nur halb so viel Speicher, die Kacheln
  sind deshalb größer. Sonst rechnet weiter ComfyUIs Weg (comfy_kitchen.na3d).
- Radeon ab RDNA 3 (seit 1.18.0, auf einer echten Karte ungemessen): dieselben Kerne in einem Zuschnitt für 64 KB gemeinsamen Speicher. Sie
  rechnen erst, wenn workers/radeon_kernels.py sie auf der Karte geprüft hat und die Probe unten sie schneller findet als ComfyUIs Weg.
Das Faltungs-VAE von LTX-2.5 („schnelles Dekodieren“, seit 1.7.0) dekodiert ohne Kacheln, solange es in den Speicher passt
(whole_picture, seit 1.16.0), sonst gekachelt, aber zeitlich am Stück. Andere VAEs gehen durch ComfyUIs gekacheltes Dekodieren.
"""
from __future__ import annotations

import contextlib
import json
import logging
import math
import os
import time

import torch

import comfy.model_management as mm
import comfy.utils

try:
    import triton
    import triton.language as tl
except Exception:  # nur für den schnellen Weg nötig
    triton = None

LOG = logging.getLogger("nvai")
SEED = 0                     # Grundwert des Rauschens
TEMPORAL_OVERLAP_LATENTS = 3  # Überblendung zwischen Zeitblöcken: 3 Latent-Bilder = 24 Bilder
SMALLEST_TILE = 8            # 256 Pixel: kleiner sähe eine Kachel zu wenig Zusammenhang
EDGE = 48                    # so viele Pixel am Rand einer Kachel zählen nicht
SEAM = 3                     # was ein Latent-Punkt Naht bei der Wahl der Kacheln wiegt: lieber wenige lange als viele kurze


def is_diffusion_vae(vae) -> bool:
    m = getattr(vae, "first_stage_model", None)
    dec = getattr(m, "decoder", None)
    return (type(m).__name__ == "CausalDiffusionVAE" and hasattr(dec, "forward_pre_diffusion")
            and hasattr(dec, "forward_diff_step") and hasattr(m, "per_channel_statistics"))


def whole_picture(vae, latent: torch.Tensor) -> torch.Tensor | None:
    """Das Faltungs-VAE ohne Kacheln; None, wenn es nicht passt. ComfyUI rechnet es zeitlich in Stücken und schreibt sie gleich in den
    Arbeitsspeicher (comfy_has_chunked_io), der Grafikspeicher wächst deshalb kaum mit der Länge. Gemessen am 31.12.2026 mit ComfyUI
    0.50 in 1920 x 1088, samt VAE: 4,2 GB bei 9 Bildern, 5,5 GB bei 121, 6,2 GB bei 193. 121 Bilder in 19,3 statt 30,3 s (Kacheln
    zu 512 mit 64 Überlappung) und ohne deren Stufen (45 dB, bis 15 von 255). Nur mit CUDA: Auf einer Radeon ist es nicht gemessen."""
    if not getattr(vae.first_stage_model, "comfy_has_chunked_io", False) or not torch.cuda.is_available() \
            or getattr(torch.version, "hip", None) or torch.device(vae.device).type != "cuda":
        return None
    lt, lh, lw = latent.shape[2:]
    # Auch in 1280 x 704 waren es 5,5 GB: ComfyUI bemisst die Stücke nach dem Speicher der Karte, ab 24 GB sind sie anderthalbmal so groß
    longer = min(1.5, max(1.0, mm.get_total_memory(vae.device) / (16 * 1024 ** 3)))
    need = (2.8e9 + 0.09e9 * lt * max(1.0, lh * lw / (34 * 60))) * longer
    ctx = getattr(mm, "cuda_device_context", None)
    with (ctx(vae.device) if ctx else contextlib.nullcontext()):
        mm.load_models_gpu([vae.patcher], memory_required=need, force_full_load=vae.disable_offload)
        free = vae.patcher.get_free_memory(vae.device)
    if free < need:
        LOG.info("NVAILTXDecode: Faltungs-VAE in Kacheln, %.1f GB frei, %.1f GB nötig", free / 1e9, need / 1e9)
        return None
    images = vae.decode(latent)
    return images.reshape(-1, *images.shape[-3:])


def spans(length: int, tile: int, overlap: int) -> list[tuple[int, int]]:
    """Kacheln [a, b) über `length`: höchstens `tile` lang, gleichmäßig verteilt, je mindestens rund `overlap`
    überlappend. Anders als ComfyUI keine schmale Restkachel am Ende (die sähe kaum Zusammenhang)."""
    if length <= tile:
        return [(0, length)]
    overlap = max(0, min(overlap, tile // 2))
    n = math.ceil((length - overlap) / (tile - overlap))
    size = min(tile, math.ceil((length + (n - 1) * overlap) / n))
    starts = [math.floor(i * (length - size) / (n - 1)) for i in range(n)]
    return [(s, s + size) for s in starts]


def ramp(n: int, edge: int) -> torch.Tensor:
    """Anstieg über n Punkte: linear, mit `edge` ein weicher Übergang, bei dem die äußersten Punkte beider Seiten nicht zählen."""
    if edge <= 0:
        return (torch.arange(n, dtype=torch.float32) + 1) / (n + 1)
    skip = min(edge, n // 3)
    x = ((torch.arange(n, dtype=torch.float32) + 0.5 - skip) / (n - 2 * skip)).clamp(0, 1)
    return x * x * (3 - 2 * x)


def ramps(parts: list[tuple[int, int]], length: int, edge: int = 0) -> list[torch.Tensor]:
    """Überblendung je Kachel entlang einer Achse, auf Summe 1 normiert (Teilung der Eins)."""
    out = []
    for i, (a, b) in enumerate(parts):
        w = torch.ones(b - a, dtype=torch.float32)
        lead = parts[i - 1][1] - a if i > 0 else 0
        trail = b - parts[i + 1][0] if i + 1 < len(parts) else 0
        if lead > 0:
            w[:lead] *= ramp(lead, edge)
        if trail > 0:
            w[b - a - trail:] *= torch.flip(ramp(trail, edge), [0])
        out.append(w)
    total = torch.zeros(length, dtype=torch.float32)
    for (a, b), w in zip(parts, out):
        total[a:b] += w
    return [w / total[a:b].clamp_min(1e-6) for (a, b), w in zip(parts, out)]


def tile_shape(lh: int, lw: int, largest: int, overlap: int, fits) -> tuple[int, int] | None:
    """Höhe und Breite der Kacheln mit der kleinsten Rechenmenge (Überlappungen zählen doppelt, dazu etwas je Naht), die ins
    Budget passen; None, wenn nicht einmal die kleinste passt."""
    size = lambda length, n: length if n == 1 else math.ceil((length + (n - 1) * overlap) / n)
    best = None
    for ny in range(1, lh + 1):
        h = size(lh, ny)
        if ny > 1 and h < min(SMALLEST_TILE, largest):
            break
        for nx in range(1, lw + 1):
            w = size(lw, nx)
            if nx > 1 and w < min(SMALLEST_TILE, largest):
                break
            if h > largest or w > largest or not fits(h, w):
                continue
            work = ny * nx * h * w + SEAM * ((ny - 1) * lw + (nx - 1) * lh)
            if best is None or work < best[0]:
                best = (work, h, w)
    return best[1:] if best else None


def plan(lt: int, lh: int, lw: int, tile: int, overlap: int, block: int, cost, budget: float):
    """Zeitblöcke und Kacheln (ts, ys, xs) in Latent-Einheiten. `cost(t, h, w)` schätzt den Speicher einer Kachel, `tile` ist die
    größte erlaubte. Ohne festen Zeitblock (block 0) am Stück, solange eine Kachelform ins Budget passt, sonst Zeitblöcke."""
    overlap = max(0, min(overlap, tile // 2))
    long = block if block > 0 else lt
    shape = tile_shape(lh, lw, tile, overlap, lambda h, w: cost(long, h, w) <= budget)
    if shape is None and block <= 0:  # das Budget hat Reserve, und eine Naht zwischen Zeitblöcken sähe man in jedem Bild
        shape = tile_shape(lh, lw, tile, overlap, lambda h, w: cost(lt, h, w) <= 1.1 * budget)
    if shape is None:
        shape = tile_shape(lh, lw, min(tile, 14), overlap, lambda h, w: True)
        block = block if block > 0 else max(4, int(budget // max(cost(1, *shape), 1)))
    ys, xs = spans(lh, shape[0], overlap), spans(lw, shape[1], overlap)
    return ([(0, lt)] if block <= 0 else spans(lt, block, TEMPORAL_OVERLAP_LATENTS)), ys, xs


def frame_range(a: int, b: int, scale: int) -> tuple[int, int]:
    """Bilder, die die Latent-Bilder [a, b) ergeben: Latent 0 ist ein Bild, jedes weitere `scale` Bilder."""
    return (0 if a == 0 else scale * a - (scale - 1)), scale * b - (scale - 1)


def noise_tile(batch: int, f0: int, f1: int, ys: slice, xs: slice, device, dtype):
    """Rauschen der Bilder f0..f1-1 im Ausschnitt (ys, xs), normalverteilt und nur aus Seed, Bildnummer und Bildpunkt gerechnet
    (pcg4d aus Jarzynski und Olano 2020, dann Box-Muller). Bis 1.15.0 kam es aus torch.randn: Das zieht auf einer RTX 4060 aus
    demselben Seed andere Zahlen als auf einer RTX 5060 Ti (0,6 % gleich), derselbe Clip hatte je nach Karte andere Wellen und
    Barthaare (33 dB). Mit zwei Karten soll es egal sein, welche dekodiert. Ganzzahlen mit 32 Bit laufen dabei absichtlich über."""
    ganz = lambda r: torch.arange(r.start, r.stop, dtype=torch.int32, device=device)
    y, x = ganz(ys)[:, None], ganz(xs)[None, :]
    unit = lambda v: (((v >> 1) & 0x7FFFFFFF).float() + 0.5) * 2.0 ** -31  # (0, 1]
    def points(f: int, n: int) -> torch.Tensor:
        a, b, c, d = (v * 1664525 + 1013904223 for v in (x.expand(y.shape[0], -1), y.expand(-1, x.shape[1]),
                                                         torch.full_like(x, f).expand(y.shape[0], -1), torch.full_like(x, SEED + n).expand(y.shape[0], -1)))
        for last in (False, True):
            a = a + b * d; b = b + c * a; c = c + a * b; d = d + b * c
            if not last:
                a, b, c, d = (v ^ ((v >> 16) & 0xFFFF) for v in (a, b, c, d))
        r1, r2 = (torch.sqrt(-2.0 * torch.log(unit(v))) for v in (a, c))
        w1, w2 = (unit(v) * (2.0 * math.pi) for v in (b, d))
        return torch.stack((r1 * torch.cos(w1), r1 * torch.sin(w1), r2 * torch.cos(w2)))
    return torch.stack([torch.stack([points(f, n).to(dtype) for n in range(batch)]) for f in range(f0, f1)], dim=2)


def run_decoder(dec, z: torch.Tensor, x_t: torch.Tensor, drop_leading: bool, pad_trailing: bool) -> torch.Tensor:
    """NADiffusionDecoder.forward mit vorgegebenem Rauschen statt torch.randn (sonst gleich, Stand ComfyUI 0.46 bis 0.50)."""
    context = dec.forward_pre_diffusion(z, drop_leading_frame=drop_leading, pad_trailing=pad_trailing)
    if tuple(context.shape[1:4]) != (x_t.shape[2], x_t.shape[3] // dec.patch_size, x_t.shape[4] // dec.patch_size):
        raise RuntimeError(f"NVAILTXDecode: Rauschen {tuple(x_t.shape)} passt nicht zum Decoder {tuple(context.shape)}")
    batch = z.shape[0]
    timesteps = dec.default_inference_timesteps.to(z.device)
    steps = timesteps.shape[0]
    for i in range(steps):
        out = dec.forward_diff_step(context, x_t, timesteps[i].expand(batch))
        if dec.model_output_type == "x0":
            if i == steps - 1:
                return out
            velocity = (x_t.float() - out.float()) / timesteps[i]
        else:
            velocity = out.float()
            if i == steps - 1:
                return (x_t.float() - timesteps[i] * velocity).to(z.dtype)
        t_next = timesteps[i + 1] if i + 1 < steps else torch.zeros_like(timesteps[i])
        x_t = (x_t.float() - (timesteps[i] - t_next) * velocity).to(z.dtype)
    return x_t


# ---------------------------------------------------------------------------------------------------------------------------------------
# Schneller Weg (seit 1.16.0): dieselbe Rechnung wie ComfyUIs DiffusionNABlock, zusammengefasst in vier Kernen. Drei Dinge sparen Zeit:
# Eine Rechengruppe nimmt einen Würfel von 4 x 4 x 4 Punkten, deren Fenster sich fast ganz decken; Matrizen werden in fp16 summiert (auf
# GeForce-Karten doppelt so schnell wie in fp32); und Zwischenergebnisse bleiben in den Registern, statt durch den Speicher zu gehen.
# ---------------------------------------------------------------------------------------------------------------------------------------
if triton is not None:
    @triton.jit
    def fast_add(a_ptr, w_ptr, b_ptr, x_ptr, N, D: tl.constexpr, A: tl.constexpr, KS: tl.constexpr, M: tl.constexpr):
        """x += a @ W + b, je Gruppe M Punkte und A Ausgänge"""
        r = tl.program_id(0).to(tl.int64) * M + tl.arange(0, M)
        inside = (r < N)[:, None]
        j = tl.program_id(1) * A + tl.arange(0, A)
        e = tl.arange(0, KS)
        y = tl.zeros((M, A), dtype=tl.float32)
        for ks in range(0, D, KS):
            a = tl.load(a_ptr + r[:, None] * D + ks + e[None, :], mask=inside, other=0.0).to(tl.float32).to(tl.float16)
            y += tl.dot(a, tl.load(w_ptr + (ks + e[:, None]) * D + j[None, :]), out_dtype=tl.float16).to(tl.float32)
        p = x_ptr + r[:, None] * D + j[None, :]
        x = tl.load(p, mask=inside, other=0.0).to(tl.float32) + y + tl.load(b_ptr + j)[None, :]
        tl.store(p, x.to(x_ptr.dtype.element_ty), mask=inside)

    @triton.jit
    def fast_head(x_ptr, n_ptr, c_ptr, w_ptr, b_ptr, g_ptr, rt_ptr, rh_ptr, rw_ptr, o_ptr, N, first, H, W, D: tl.constexpr,
                  HD: tl.constexpr, PT: tl.constexpr, PH: tl.constexpr, ROPE: tl.constexpr, KS: tl.constexpr, M: tl.constexpr):
        """(norm(x) * n + c) @ W + b für einen Kopf; bei q und k dazu die RMS-Norm je Kopf und die Drehung nach der Lage des Punkts"""
        r = tl.program_id(0).to(tl.int64) * M + tl.arange(0, M)
        inside = (r < N)[:, None]
        head = tl.program_id(1) * HD
        e = tl.arange(0, HD)
        z = tl.arange(0, KS)
        square = tl.zeros((M,), dtype=tl.float32)
        for ks in range(0, D, KS):
            x = tl.load(x_ptr + r[:, None] * D + ks + z[None, :], mask=inside, other=0.0).to(tl.float32)
            square += tl.sum(x * x, 1)
        inv = tl.math.rsqrt(square / D + 1.0e-6)[:, None]
        a = tl.zeros((M, HD), dtype=tl.float32)
        for ks in range(0, D, KS):
            x = tl.load(x_ptr + r[:, None] * D + ks + z[None, :], mask=inside, other=0.0).to(tl.float32)
            y = x * inv * tl.load(n_ptr + ks + z)[None, :] + tl.load(c_ptr + ks + z)[None, :]
            a += tl.dot(y.to(tl.float16), tl.load(w_ptr + (ks + z[:, None]) * D + head + e[None, :]), out_dtype=tl.float16).to(tl.float32)
        a += tl.load(b_ptr + head + e)[None, :]
        if ROPE:
            P: tl.constexpr = HD // 2
            f = tl.arange(0, P)[None, :]
            s = r % (H * W)
            t = (first + r // (H * W))[:, None]
            h = (s // W)[:, None]
            w = (s % W)[:, None]
            zt = (f < PT) & inside
            zh = (f >= PT) & (f < PT + PH) & inside
            zw = (f >= PT + PH) & inside
            ot = (t * PT + f) * 2
            oh = (h * PH + f - PT) * 2
            ow = (w * (P - PT - PH) + f - PT - PH) * 2
            co = tl.load(rt_ptr + ot, mask=zt, other=0.0) + tl.load(rh_ptr + oh, mask=zh, other=0.0) + tl.load(rw_ptr + ow, mask=zw, other=0.0)
            si = (tl.load(rt_ptr + ot + 1, mask=zt, other=0.0) + tl.load(rh_ptr + oh + 1, mask=zh, other=0.0)
                  + tl.load(rw_ptr + ow + 1, mask=zw, other=0.0))
            a = a * tl.math.rsqrt(tl.sum(a * a, 1) / HD + 1.0e-6)[:, None] * tl.load(g_ptr + e)[None, :]
            a0, a1 = tl.split(tl.reshape(a, (M, P, 2)))
            a = tl.reshape(tl.join(a0 * co - a1 * si, a0 * si + a1 * co), (M, HD))
        tl.store(o_ptr + r[:, None] * D + head + e[None, :], a.to(o_ptr.dtype.element_ty), mask=inside)

    @triton.jit
    def fast_mlp(x_ptr, n_ptr, c_ptr, g_ptr, u_ptr, z_ptr, N, D: tl.constexpr, HID: tl.constexpr, C: tl.constexpr, KS: tl.constexpr,
                 M: tl.constexpr):
        """x += (silu(y @ G) * (y @ U)) @ Z mit y = norm(x) * n + c; die viermal so breite Zwischenschicht geht nie durch den Speicher"""
        r = tl.program_id(0).to(tl.int64) * M + tl.arange(0, M)
        inside = (r < N)[:, None]
        d = tl.arange(0, D)
        e = tl.arange(0, C)
        z = tl.arange(0, KS)
        p = x_ptr + r[:, None] * D
        out = tl.load(p + d[None, :], mask=inside, other=0.0).to(tl.float32)
        inv = tl.math.rsqrt(tl.sum(out * out, 1) / D + 1.0e-6)[:, None]
        for j in range(0, HID, C):
            g = tl.zeros((M, C), dtype=tl.float32)
            u = tl.zeros((M, C), dtype=tl.float32)
            for ks in range(0, D, KS):
                x = tl.load(p + ks + z[None, :], mask=inside, other=0.0).to(tl.float32)
                y = (x * inv * tl.load(n_ptr + ks + z)[None, :] + tl.load(c_ptr + ks + z)[None, :]).to(tl.float16)
                g += tl.dot(y, tl.load(g_ptr + (ks + z[:, None]) * HID + j + e[None, :]), out_dtype=tl.float16).to(tl.float32)
                u += tl.dot(y, tl.load(u_ptr + (ks + z[:, None]) * HID + j + e[None, :]), out_dtype=tl.float16).to(tl.float32)
            y = (g * tl.sigmoid(g) * u).to(tl.float16)
            out += tl.dot(y, tl.load(z_ptr + (j + e[:, None]) * D + d[None, :]), out_dtype=tl.float16).to(tl.float32)
        tl.store(p + d[None, :], out.to(x_ptr.dtype.element_ty), mask=inside)

    @triton.jit
    def fast_attention(q_ptr, k_ptr, v_ptr, T, H, W, first, count, RING, D: tl.constexpr, WT: tl.constexpr, WH: tl.constexpr,
                       WW: tl.constexpr, CT: tl.constexpr, CH: tl.constexpr, CW: tl.constexpr, KR: tl.constexpr, KW: tl.constexpr,
                       HD: tl.constexpr):
        """Umgebungs-Aufmerksamkeit der Bilder first .. first+count-1, das Ergebnis ersetzt q. Jeder Punkt sieht genau WT x WH x WW Nachbarn,
        am Rand nach innen geschoben (wie natten.na3d). k und v liegen im Ring: Bild t steht an Stelle t % RING."""
        M: tl.constexpr = CT * CH * CW
        N: tl.constexpr = KR * KW
        g = tl.program_id(1)
        head = tl.program_id(2) * HD
        rows = (H + CH - 1) // CH
        w0 = tl.program_id(0) * CW
        h0 = (g % rows) * CH
        t0 = first + (g // rows) * CT
        i = tl.arange(0, M)
        qw = w0 + i % CW
        qh = h0 + (i // CW) % CH
        qt = t0 + i // (CW * CH)
        inside = ((qw < W) & (qh < H) & (qt < first + count))[:, None]
        d = tl.arange(0, HD)[None, :]
        plane = H * W * D
        row = W * D
        p = q_ptr + ((qt - first).to(tl.int64) * plane + qh * row + qw * D + head)[:, None] + d
        q = tl.load(p, mask=inside, other=0.0)
        # Anfang des Fensters je Punkt, dann die Vereinigung über den Würfel
        ft = tl.minimum(tl.maximum(qt - WT // 2, 0), T - WT)
        fh = tl.minimum(tl.maximum(qh - WH // 2, 0), H - WH)[:, None]
        fw = tl.minimum(tl.maximum(qw - WW // 2, 0), W - WW)[:, None]
        t_lo = tl.minimum(tl.maximum(t0 - WT // 2, 0), T - WT)
        t_hi = tl.minimum(tl.maximum(tl.minimum(t0 + CT, first + count) - 1 - WT // 2, 0), T - WT) + WT
        h_lo = tl.minimum(tl.maximum(h0 - WH // 2, 0), H - WH)
        h_hi = tl.minimum(tl.maximum(tl.minimum(h0 + CH, H) - 1 - WH // 2, 0), H - WH) + WH
        w_lo = tl.minimum(tl.maximum(w0 - WW // 2, 0), W - WW)
        w_hi = tl.minimum(tl.maximum(tl.minimum(w0 + CW, W) - 1 - WW // 2, 0), W - WW) + WW
        j = tl.arange(0, N)
        kw = w_lo + j % KW
        kr = j // KW
        in_w = (kw[None, :] >= fw) & (kw[None, :] < fw + WW)
        column = kw * D + head
        acc = tl.zeros((M, HD), dtype=tl.float32)
        total = tl.zeros((M,), dtype=tl.float32)
        top = tl.full((M,), -1.0e9, dtype=tl.float32)
        for kt in range(t_lo, t_hi):
            in_t = ((kt >= ft) & (kt < ft + WT))[:, None]
            base = (kt % RING).to(tl.int64) * plane
            for h1 in range(h_lo, h_hi, KR):
                kh = h1 + kr
                o = (base + kh * row + column)[:, None] + d
                there = ((kh < h_hi) & (kw < w_hi))[:, None]
                k = tl.load(k_ptr + o, mask=there, other=0.0)
                qk = tl.dot(q, tl.trans(k), out_dtype=tl.float16).to(tl.float32)
                v = tl.load(v_ptr + o, mask=there, other=0.0)
                seen = in_w & in_t & (kh[None, :] >= fh) & (kh[None, :] < fh + WH)
                qk = tl.where(seen, qk * 1.4426950408889634, -1.0e20)
                new = tl.maximum(top, tl.max(qk, 1))
                a = tl.math.exp2(qk - new[:, None])
                old = tl.math.exp2(top - new)
                total = total * old + tl.sum(a, 1)
                acc = acc * old[:, None] + tl.dot(a.to(tl.float16), v, out_dtype=tl.float16).to(tl.float32)
                top = new
        tl.store(p, (acc / total[:, None]).to(q_ptr.dtype.element_ty), mask=inside)


FAST = {"off": "", "near": 0.0}   # off: Grund, warum der schnelle Weg in dieser Sitzung nicht mehr versucht wird; near: Probe in dB
CLOSE_DB = 45.0   # so nah muss die Probe an ComfyUIs Bild liegen; üblich sind 57 bis 64 dB
FAST_CUBE = (4, 4, 4)

# Zuschnitt der Kerne, auf einer RTX 5060 Ti und 4060 ausgemessen
SHAPES = {"add": {"A": 256, "KS": 64, "M": 64, "num_warps": 8}, "head": {"KS": 64, "M": 64, "num_warps": 8},
          "mlp": {"C": 64, "KS": 64, "M": 128, "num_warps": 8}, "attention": {"KR": 2, "num_warps": 2}}
# Zur Wahl auf einer Radeon ab RDNA 3: workers/radeon_kernels.py prüft sie auf der Karte und nimmt je Kern den schnellsten. Eine Gruppe hat dort
# höchstens 64 KB gemeinsamen Speicher (fast_mlp mit M=128 bräuchte 128), und mehr als 256 Register je Faden gehen durch den Speicher.
RADEON_SHAPES = {
    "add": [{"A": 256, "KS": 64, "M": 64, "num_warps": 8}, {"A": 128, "KS": 64, "M": 64, "num_warps": 8}, {"A": 64, "KS": 64, "M": 64, "num_warps": 4}],
    "head": [{"KS": 64, "M": 64, "num_warps": 8}, {"KS": 32, "M": 64, "num_warps": 4}, {"KS": 64, "M": 128, "num_warps": 8}],
    "mlp": [{"C": 64, "KS": 32, "M": 64, "num_warps": 8}, {"C": 32, "KS": 32, "M": 64, "num_warps": 8}, {"C": 64, "KS": 32, "M": 32, "num_warps": 4},
            {"C": 32, "KS": 64, "M": 32, "num_warps": 4}],
    "attention": [{"KR": 2, "num_warps": 2}, {"KR": 2, "num_warps": 4}, {"KR": 1, "num_warps": 2}],
}


def on_radeon() -> bool:
    return bool(getattr(torch.version, "hip", None)) or os.environ.get("NVAI_RADEON_TEST") == "1"


def radeon_kernels(device) -> dict | None:
    """Was die Prüfung auf dieser Radeon ergab: Zuschnitt je Kern und wie viele Punkte ein Start rechnen darf. None, wenn sie fehlt, nicht
    bestanden ist oder eine andere Karte betraf. Den Pfad gibt NVAI-open nur mit, solange das Ergebnis zu Karte und Paketen passt."""
    try:
        with open(os.environ["NVAI_RADEON_KERNELS"], encoding="utf-8") as f:
            found = json.load(f)
        arch = getattr(torch.cuda.get_device_properties(device), "gcnArchName", "").split(":")[0]
        return found if found["ok"] is True and found["arch"] == arch and set(found["shapes"]) == set(SHAPES) else None
    except (KeyError, OSError, ValueError, TypeError):
        return None


def tell(why: str = "") -> None:
    """NVAI-open melden, wer dekodiert (server/nvai/own_kernels.py): ohne Grund unsere Kerne, sonst ComfyUI. Stört den Lauf nie."""
    try:
        from server import PromptServer
        to = PromptServer.instance
        to.send_sync("nvai_kernels", {"part": "decode", "why": why}, to.client_id)
    except Exception:  # noqa: BLE001
        pass


def off_code() -> str:
    """Kürzel dafür, warum der schnelle Weg in dieser Sitzung ruht"""
    return "triton" if triton is None else "slower" if "langsamer" in FAST["off"] else "check" if "Probe" in FAST["off"] else "other" if FAST["off"] else ""


def fast_ok(vae, dec) -> bool:
    """Läuft der schnelle Weg hier? NVIDIA ab RTX 30 (gemessen) oder eine Radeon, auf der die Kerne die Prüfung bestanden haben; dazu bf16 und
    der Decoder mit einem Schritt."""
    if triton is None or FAST["off"] or os.environ.get("NVAI_LTX_FAST", "1") == "0":
        return False
    device = torch.device(vae.device)
    if device.type != "cuda" or vae.vae_dtype != torch.bfloat16:
        return False
    if radeon_kernels(device) is None if on_radeon() else torch.cuda.get_device_capability(device) < (8, 0):
        return False
    try:
        blocks = list(dec.diff_blocks)
        a, dim = blocks[0].attn, blocks[0].attn.dim
        return (dec.default_inference_timesteps.shape[0] == 1 and dec.model_output_type == "x0" and dim == 256 and a.head_dim == 64
                and blocks[0].mlp.w_gate.weight.shape[0] % 64 == 0 and len(dec.upsamples) == len(dec.det_stages)
                and all(tuple(b.attn.kernel_size) == tuple(a.kernel_size) for b in blocks))
    except (AttributeError, IndexError):  # anders aufgebauter Decoder
        return False


class FastBlock:
    """Gewichte eines DiffusionNABlock für die Kerne: Matrizen als [ein, aus] in fp16, Vektoren in fp32, Modulation schon verrechnet"""

    def __init__(self, block, modulation, device):
        mat = lambda w: w.detach().to(device=device, dtype=torch.float16).t().contiguous()
        vec = lambda v: v.detach().to(device=device, dtype=torch.float32).contiguous()
        table = vec(block.scale_shift_table)
        mod = [modulation[i].reshape(-1).float() + table[i] for i in range(5)]
        a = block.attn
        self.context = mat(block.context_proj.weight), vec(block.context_proj.bias)
        self.norm1 = (vec(block.norm1.weight) * (1 + mod[0]), mod[1].contiguous())
        self.norm2 = (vec(block.norm2.weight) * (1 + mod[3]), mod[4].contiguous())
        self.q, self.k, self.v = ((mat(w), vec(b)) for w, b in zip(a.qkv.weight.chunk(3, dim=0), a.qkv.bias.chunk(3)))
        self.q_norm, self.k_norm = vec(a.q_norm.weight) * a.scale, vec(a.k_norm.weight)
        self.proj = mat(a.proj.weight), vec(a.proj.bias)
        self.mlp = mat(block.mlp.w_gate.weight), mat(block.mlp.w_up.weight), mat(block.mlp.w_down.weight)


class Kernels:
    """Startet die vier Kerne in ihrem Zuschnitt. `most`: so viele Punkte rechnet ein Start höchstens, ohne Angabe alle auf einmal. Auf einer Radeon
    bleiben die Starts damit kurz: Windows setzt den Treiber zurück, wenn einer länger als 2 s braucht."""

    def __init__(self, shapes=None, most=None):
        self.shapes, self.most = shapes or SHAPES, most or {}

    def parts(self, name: str, n: int, size: int = 1, unit: int = 1) -> list[tuple[int, int]]:
        """[0, n) in Stücken; jedes der n Dinge hat `size` Punkte, `unit` davon gehören zusammen"""
        step = max(1, self.most[name] // (size * unit)) * unit if name in self.most else max(1, n)
        return [(a, min(n, a + step)) for a in range(0, n, step)]

    def add(self, what, weight, out, points: int) -> None:
        s, D = self.shapes["add"], what.shape[-1]
        for a, e in self.parts("add", points):
            fast_add[((e - a) // s["M"] + 1, D // s["A"])](what[a:], *weight, out[a:], e - a, D=D, **s)

    def head(self, x, norm, weight, scale, rope, out, first: int, frames: int, H: int, W: int, turned: bool) -> None:
        """q, k (gedreht) oder v der Bilder ab `first`; x und out beginnen mit diesem Bild"""
        s, D, plane = self.shapes["head"], x.shape[-1], H * W
        for a, e in self.parts("head", frames, plane):
            fast_head[((e - a) * plane // s["M"] + 1, D // 64)](
                x[a * plane:], *norm, *weight, scale, *rope, out[a * plane:], (e - a) * plane, first + a, H, W,
                D=D, HD=64, PT=rope[0].shape[1], PH=rope[1].shape[1], ROPE=turned, **s)

    def mlp(self, x, norm, weights, points: int) -> None:
        s, D = self.shapes["mlp"], x.shape[-1]
        for a, e in self.parts("mlp", points):
            fast_mlp[((e - a) // s["M"] + 1,)](x[a:], *norm, *weights, e - a, D=D, HID=weights[0].shape[1], **s)

    def attention(self, q, k, v, T: int, H: int, W: int, first: int, count: int, ring: int, window) -> None:
        s, D, plane = self.shapes["attention"], q.shape[-1], H * W
        WT, WH, WW = window
        CT, CH, CW = FAST_CUBE
        KW = 1
        while KW < WW + CW - 1:
            KW *= 2
        for a, e in self.parts("attention", count, plane, CT):
            fast_attention[((W + CW - 1) // CW, ((H + CH - 1) // CH) * ((e - a + CT - 1) // CT), D // 64)](
                q[a * plane:], k, v, T, H, W, first + a, e - a, ring, D=D, WT=WT, WH=WH, WW=WW, CT=CT, CH=CH, CW=CW, KW=KW, HD=64, **s)


def fast_stage5(blocks: list[FastBlock], x: torch.Tensor, context: torch.Tensor, window, rope, slab: int, tick, kernels: Kernels | None = None) -> None:
    """Die Blöcke der letzten Stufe, x (T, H, W, 256) wird an Ort und Stelle gerechnet. q, k und v stehen nur für `slab` Bilder und ihre
    Nachbarn bereit: k und v entstehen immer, bevor ihr Bild in x überschrieben wird."""
    T, H, W, D = x.shape
    plane = H * W
    window = tuple(min(w, n) for w, n in zip(window, (T, H, W)))
    WT, run = window[0], kernels or Kernels()
    slab, ring = min(slab, T), min(T, slab + WT - 1)
    q, k, v = (torch.empty((n * plane, D), dtype=torch.float16, device=x.device) for n in (slab, ring, ring))
    x, context = x.reshape(-1, D), context.reshape(-1, D)

    def head(b, which, norm, a, e, out, place):
        run.head(x[a * plane:], b.norm1, which, b.k_norm if norm is None else norm, rope, out[place * plane:], a, e - a, H, W, norm is not None)

    for b in blocks:
        mm.throw_exception_if_processing_interrupted()
        run.add(context, b.context, x, T * plane)
        ready = 0  # bis hierher stehen k und v im Ring
        for a in range(0, T, slab):
            e = min(T, a + slab)
            upto = min(T, max(e - 1 - WT // 2, 0) + WT)
            while ready < upto:  # am Ende des Rings vorn weiter
                n = min(upto - ready, ring - ready % ring)
                head(b, b.k, b.k_norm, ready, ready + n, k, ready % ring)
                head(b, b.v, None, ready, ready + n, v, ready % ring)
                ready += n
            head(b, b.q, b.q_norm, a, e, q, 0)
            run.attention(q, k, v, T, H, W, a, e - a, ring, window)
            run.add(q, b.proj, x[a * plane:], (e - a) * plane)
        run.mlp(x, b.norm2, b.mlp, T * plane)
        torch.cuda.synchronize(x.device)  # sonst liefe der Fortschritt der Karte davon
        tick()


def fast_slab(lt: int, t_scale: int = 8) -> int:
    return 8 if lt > 8 else 4


def fast_memory(dec, lt: int, lh: int, lw: int) -> float:
    """Speicher einer Kachel in Byte: Stufe 4 mit x, q, k, v und Ergebnis, oder die letzte Stufe mit x, Zusammenhang und Zeitscheiben"""
    frames, up = frame_range(0, lt, int(dec.temporal_upscale))[1], dec.upsamples[-1].stride
    s = int(dec.spatial_upscale) // dec.patch_size
    plane = lh * s * lw * s * 2 * dec.context_channels
    slab = fast_slab(lt)
    last = plane * (2 * frames + 1 + slab + 2 * (slab + dec.diff_blocks[0].attn.kernel_size[0] - 1))
    before = (frames + dec.trailing_pad_latent_frames * int(dec.temporal_upscale)) // up[0] + 1
    stage4 = 5 * before * (lh * s // up[1]) * (lw * s // up[2]) * 2 * dec.upsamples[-1].proj.weight.shape[1]
    return 1.03 * max(last, stage4) + 0.15e9


def fast_tile(dec, blocks, z: torch.Tensor, noise, drop_leading: bool, pad_trailing: bool, tick, kernels: Kernels | None = None):
    """Eine Kachel (Batch 1) dekodieren und ihre Bilder in Scheiben liefern: (erstes Bild, Pixel). `noise(f0, f1)` gibt das Rauschen."""
    pad = dec.trailing_pad_latent_frames if pad_trailing else 0
    if pad:
        z = torch.cat([z, z[:, :, -1:].expand(-1, -1, pad, -1, -1)], dim=2)
    mm.soft_empty_cache()  # freie, aber zu kleine Blöcke abgeben: Windows lagert sonst in den Hauptspeicher aus, statt einen Fehler zu melden
    c = dec.conv_in(z.permute(0, 2, 3, 4, 1))
    for i, stage in enumerate(dec.det_stages):
        for block in stage:
            c = block(c)
        if pad and i == len(dec.det_stages) - 1:  # die angehängten Bilder schon hier abschneiden, nicht erst im großen Raster
            c = c[:, :-(pad * int(dec.temporal_upscale) // dec.upsamples[i].stride[0])]
        if i == len(dec.det_stages) - 1:
            c = c.clone()
            mm.soft_empty_cache()
        c = dec.upsamples[i](c, drop_leading_frame=drop_leading)
    from comfy.ldm.lightricks.vae.na_diffusion_decoder import default_rope_dim_split, patchify, rope_inv_freqs, unpatchify
    _, T, H, W, D = c.shape
    device, p = c.device, dec.patch_size
    x = torch.empty((T, H, W, D), dtype=c.dtype, device=device)
    parts = [(a, min(T, a + 16)) for a in range(0, T, 16)]
    for a, e in parts:
        x[a:e] = dec.conv_in_x_t(patchify(noise(a, e), patch_size_hw=p).permute(0, 2, 3, 4, 1))[0]
    rope = []
    attn = dec.diff_blocks[0].attn
    for n, dim in zip((T, H, W), default_rope_dim_split(attn.head_dim)):
        angle = torch.arange(n, dtype=torch.float32, device=device)[:, None] * rope_inv_freqs(dim, attn.rope_base, device=device)[None, :]
        rope.append(torch.stack([angle.cos(), angle.sin()], dim=-1).contiguous())
    fast_stage5(blocks, x, c[0].contiguous(), attn.kernel_size, rope, fast_slab(z.shape[2]), tick, kernels)
    del c
    for a, e in parts:
        y = dec.conv_out(dec.norm_out(x[a:e][None]))
        yield a, unpatchify(y.permute(0, 4, 1, 2, 3), patch_size_hw=p)


class NVAILTXDecode:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "samples": ("LATENT",), "vae": ("VAE",),
            "tile_size": ("INT", {"default": 768, "min": 256, "max": 4096, "step": 32,
                                  "tooltip": "Größte Kachel; reicht der Speicher nicht, werden sie kleiner"}),
            "overlap": ("INT", {"default": 128, "min": 0, "max": 1024, "step": 32}),
            "temporal_size": ("INT", {"default": 0, "min": 0, "max": 4096, "step": 8,
                                      "tooltip": "Bilder je Zeitblock; 0 = am Stück, solange es in den Speicher passt"}),
        }, "optional": {
            "own_kernels": ("BOOLEAN", {"default": True, "tooltip": "Aus: Auch der Dekoder von LTX-2.5 rechnet auf ComfyUIs Weg"}),
        }}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "decode"
    CATEGORY = "video/NVAI-open"

    def decode(self, samples, vae, tile_size=768, overlap=128, temporal_size=0, own_kernels=True):
        latent = samples["samples"]
        if getattr(latent, "is_nested", False):
            latent = latent.unbind()[0]
        if not is_diffusion_vae(vae) or latent.ndim != 5:
            import nodes  # anderes VAE: ComfyUIs gekacheltes Dekodieren
            if latent.ndim == 5 and temporal_size == 0:
                # Faltungs-VAE („schnelles Dekodieren“, seit 1.7.0): zeitlich am Stück, räumlich nur gekachelt, wenn der Speicher
                # nicht reicht. In Zeitblöcken hat es dieselben Nähte (gemessen 5.12.2026: Bild 56 bei 0,79 der Schärfe der
                # Nachbarn), weil jeder Block sein erstes Latent-Bild wie den Anfang eines Videos dekodiert.
                t0 = time.time()
                images = whole_picture(vae, latent)
                if images is None:
                    whole = 8 * int(latent.shape[2]) + 64  # länger als das Video: ComfyUI teilt dann zeitlich nicht
                    out = nodes.VAEDecodeTiled().decode(vae, samples, tile_size, overlap, whole, 8)
                else:
                    out = (images,)
                LOG.info("NVAILTXDecode: Faltungs-VAE %s, %d Latent-Bilder in %.1f s", "in Kacheln" if images is None
                         else "ohne Kacheln", latent.shape[2], time.time() - t0)
                return out
            return nodes.VAEDecodeTiled().decode(vae, samples, tile_size, overlap,
                                                 temporal_size or 64, 24)
        if own_kernels and latent.shape[0] == 1 and temporal_size == 0:
            if fast_ok(vae, vae.first_stage_model.decoder):
                images = self._fast(latent, vae, overlap)
                if images is not None:
                    return (images,)
            elif off_code():
                tell(off_code())
        return (self._decode(latent, vae, tile_size, overlap, temporal_size),)

    def _fast(self, latent: torch.Tensor, vae, overlap: int) -> torch.Tensor | None:
        """Der schnelle Weg; None, wenn er hier nicht geht. Dann rechnet _decode wie bisher."""
        vae.throw_exception_if_invalid()
        m, device = vae.first_stage_model, torch.device(vae.device)
        dec = m.decoder
        t_scale, s_scale = int(dec.temporal_upscale), int(dec.spatial_upscale)
        _, _, lt, lh, lw = latent.shape
        n_frames, height, width = t_scale * lt - (t_scale - 1), lh * s_scale, lw * s_scale
        cost = lambda t, h, w: fast_memory(dec, t, h, w)
        ov = max(0, overlap // s_scale)
        limit = 0.95 * mm.get_total_memory(device) - vae.patcher.model_size() - 0.6e9
        kernels = Kernels()
        if on_radeon():  # vorsichtig wie _decode: Unter Windows hält HIP Speicher zurück, den es nicht als belegt meldet
            limit = 0.8 * mm.get_total_memory(device) - vae.patcher.model_size() - 1.0e9
            found = radeon_kernels(device)
            kernels = Kernels(found["shapes"], found["most"])
        ctx = getattr(mm, "cuda_device_context", None)
        for share in (1.0, 0.6):
            try:
                with (ctx(device) if ctx else contextlib.nullcontext()), torch.no_grad():
                    plan_for = lambda budget: plan(lt, lh, lw, max(lh, lw), ov, 0, cost, budget)
                    size = lambda parts: max(b - a for a, b in parts)
                    want = cost(*(size(parts) for parts in plan_for(limit * share)))
                    mm.load_models_gpu([vae.patcher], memory_required=want + 0.4e9, force_full_load=vae.disable_offload)
                    if not FAST["near"]:
                        near = self._probe(latent, vae, dec, kernels)
                        LOG.info("NVAILTXDecode: Probe %.1f dB", near)
                        if not near >= CLOSE_DB:  # auch NaN fällt hier durch
                            raise RuntimeError(f"Probe nur {near:.1f} dB")
                        FAST["near"] = near
                    free = vae.patcher.get_free_memory(device) - 0.4e9
                    ts, ys, xs = plan_for(min(limit * share, max(free, 1.0e9)))
                    started = time.monotonic()
                    LOG.info("NVAILTXDecode: %d Bilder %dx%d, schneller Weg, %d Zeitblöcke, Kacheln %dx%d (%d x %d Latent), Schätzung %.1f GB",
                             n_frames, width, height, len(ts), len(xs), len(ys), size(xs), size(ys), cost(size(ts), size(ys), size(xs)) / 1e9)
                    tell()
                    out = self._fast_tiles(latent, vae, dec, ts, ys, xs, n_frames, height, width, kernels)
                    LOG.info("NVAILTXDecode: fertig in %.1f s, Spitze %.1f GB", time.monotonic() - started, torch.cuda.max_memory_reserved(device) / 1e9)
                images = vae.process_output(out).to(dtype=vae.vae_output_dtype())
                return images.movedim(1, -1).reshape(-1, height, width, 3)
            except mm.OOM_EXCEPTION:
                LOG.warning("NVAILTXDecode: Speicher reichte für den schnellen Weg nicht (%d %%)", round(100 * share))
                mm.soft_empty_cache()
            except mm.InterruptProcessingException:
                raise
            except ArithmeticError as e:  # in 16 Bit ist bei 65504 Schluss: nur dieser Clip, der nächste läuft wieder schnell
                LOG.warning("NVAILTXDecode: %s, diesen Clip rechnet ComfyUIs Weg", e)
                tell("check")
                mm.soft_empty_cache()
                return None
            except Exception as e:  # Triton lässt sich hier nicht übersetzen, anderer Decoder: für diese Sitzung der bisherige Weg
                FAST["off"] = f"{type(e).__name__}: {e}"[:300]
                LOG.warning("NVAILTXDecode: schneller Weg geht hier nicht, es rechnet ComfyUIs Weg: %s", FAST["off"])
                tell(off_code())
                mm.soft_empty_cache()
                return None
        tell("memory")
        return None

    def _probe(self, latent: torch.Tensor, vae, dec, kernels: Kernels) -> float:
        """Einmal je Sitzung: die Mitte der ersten 17 Bilder auf beiden Wegen, Abstand in dB (unter 1 s). Die Kerne sind dieselben wie beim ganzen
        Clip. Gemessen ist der schnelle Weg nur auf RTX 40 und 50; übersetzt Triton ihn anderswo falsch, bliebe das sonst unbemerkt. Auf einer
        Radeon ist auch das Tempo ungemessen: dort beide Wege zweimal, die zweiten Zeiten zählen, und der langsamere bleibt aus."""
        device, dtype, scale = torch.device(vae.device), vae.vae_dtype, int(dec.spatial_upscale)
        t, h, w = (min(n, most) for n, most in zip(latent.shape[2:], (3, 8, 8)))
        y, x = (latent.shape[3] - h) // 2, (latent.shape[4] - w) // 2
        z = vae.first_stage_model.per_channel_statistics.un_normalize(latent[:, :, :t, y:y + h, x:x + w].to(device=device, dtype=dtype))
        noise = lambda a, b: noise_tile(1, a, b, slice(0, h * scale), slice(0, w * scale), device, dtype)
        their_way = lambda: run_decoder(dec, z, noise(0, int(dec.temporal_upscale) * (t - 1) + 1), drop_leading=True, pad_trailing=True)
        blocks = [FastBlock(b, self._modulation(dec, device, dtype), device) for b in dec.diff_blocks]
        our_way = lambda: torch.cat([pix for _, pix in fast_tile(dec, blocks, z, noise, True, True, lambda: None, kernels)], dim=2)
        theirs, ours = their_way(), our_way()
        if on_radeon():
            took = []
            for way in (their_way, our_way):
                torch.cuda.synchronize(device)
                started = time.perf_counter()
                way()
                torch.cuda.synchronize(device)
                took.append(time.perf_counter() - started)
            LOG.info("NVAILTXDecode: Radeon-Probe, ComfyUIs Weg %.2f s, eigene Kerne %.2f s", *took)
            if took[1] > 0.95 * took[0]:
                raise RuntimeError(f"auf dieser Radeon nicht schneller: {took[1]:.2f} statt {took[0]:.2f} s")
        return float(10 * torch.log10(4.0 / (ours.float() - theirs.float()).square().mean().clamp_min(1e-12)))  # Werte von -1 bis 1

    @staticmethod
    def _modulation(dec, device, dtype):
        t = dec.default_inference_timesteps.to(device)[0].expand(1)
        return dec.shared_adaln(dec.t_embedder(dec.timestep_scale_multiplier * t, dtype=dtype))

    def _fast_tiles(self, latent, vae, dec, ts, ys, xs, n_frames, height, width, kernels: Kernels) -> torch.Tensor:
        device, dtype = torch.device(vae.device), vae.vae_dtype
        t_scale, s_scale = int(dec.temporal_upscale), int(dec.spatial_upscale)
        f_spans = [frame_range(a, b, t_scale) for a, b in ts]
        w_t = ramps(f_spans, n_frames)
        w_y = ramps([(a * s_scale, b * s_scale) for a, b in ys], height, EDGE)
        w_x = ramps([(a * s_scale, b * s_scale) for a, b in xs], width, EDGE)
        torch.cuda.reset_peak_memory_stats(device)
        z = vae.first_stage_model.per_channel_statistics.un_normalize(latent.to(device=device, dtype=dtype))
        modulation = self._modulation(dec, device, dtype)
        blocks = [FastBlock(b, modulation, device) for b in dec.diff_blocks]
        out = torch.zeros((1, 3, n_frames, height, width), dtype=torch.float32, device=vae.output_device)
        pbar = comfy.utils.ProgressBar(len(ts) * len(ys) * len(xs) * len(blocks))
        for (a, b), (f0, f1), wt in zip(ts, f_spans, w_t):
            for (y0, y1), wy in zip(ys, w_y):
                for (x0, x1), wx in zip(xs, w_x):
                    py, px = slice(y0 * s_scale, y1 * s_scale), slice(x0 * s_scale, x1 * s_scale)
                    noise = lambda n0, n1: noise_tile(1, f0 + n0, f0 + n1, py, px, device, dtype)
                    area = (wy.view(-1, 1) * wx.view(1, -1)).to(device)
                    for n0, pix in fast_tile(dec, blocks, z[:, :, a:b, y0:y1, x0:x1], noise, a == 0, b == latent.shape[2],
                                             lambda: pbar.update(1), kernels):
                        n1 = n0 + pix.shape[2]
                        if not bool(torch.isfinite(pix.sum(dtype=torch.float32))):
                            raise ArithmeticError(f"unendliche Werte ab Bild {f0 + n0}")
                        out[:, :, f0 + n0:f0 + n1, py, px] += (pix.float() * area * wt[n0:n1].to(device).view(-1, 1, 1)).to(out.device)
        return out

    def _decode(self, latent: torch.Tensor, vae, tile_size: int, overlap: int, temporal_size: int) -> torch.Tensor:
        vae.throw_exception_if_invalid()
        m = vae.first_stage_model
        dec = m.decoder
        t_scale = int(dec.temporal_upscale)          # 8
        s_scale = int(dec.spatial_upscale)           # 32
        batch, chans, lt, lh, lw = latent.shape
        n_frames, height, width = t_scale * lt - (t_scale - 1), lh * s_scale, lw * s_scale

        tile = max(4, tile_size // s_scale)
        ov = max(0, overlap // s_scale)
        # Am Stück, solange die Schätzung des VAE für eine Kachelform ins Budget passt, sonst Zeitblöcke
        device = vae.device

        def cost(t: int, h: int, w: int) -> float:
            return vae.memory_used_decode((batch, chans, t, h, w), vae.vae_dtype)

        total = mm.get_total_memory(device)
        budget = max(1.5e9, 0.8 * total - vae.patcher.model_size() - 1.0e9)
        ts, ys, xs = plan(lt, lh, lw, tile, ov, max(2, temporal_size // t_scale) if temporal_size > 0 else 0, cost, budget)
        tt, th, tw = (max(b - a for a, b in parts) for parts in (ts, ys, xs))
        need = cost(tt, th, tw)

        f_spans = [frame_range(a, b, t_scale) for a, b in ts]
        w_t = ramps(f_spans, n_frames)
        w_y = ramps([(a * s_scale, b * s_scale) for a, b in ys], height, EDGE)
        w_x = ramps([(a * s_scale, b * s_scale) for a, b in xs], width, EDGE)

        out_device = vae.output_device
        out = torch.zeros((batch, 3, n_frames, height, width), dtype=torch.float32, device=out_device)
        pbar = comfy.utils.ProgressBar(len(ts) * len(ys) * len(xs))
        LOG.info("NVAILTXDecode: %d Bilder %dx%d, Zeitblöcke %s, Kacheln %dx%d (%d x %d Latent), Schätzung %.1f GB",
                 n_frames, width, height, [f"{f0}-{f1 - 1}" for f0, f1 in f_spans], len(xs), len(ys), tw, th,
                 need / 1e9)
        started = time.monotonic()
        ctx = getattr(mm, "cuda_device_context", None)
        with (ctx(device) if ctx else contextlib.nullcontext()):
            mm.load_models_gpu([vae.patcher], memory_required=need, force_full_load=vae.disable_offload)
            on_gpu = torch.device(device).type == "cuda"
            if on_gpu:
                torch.cuda.reset_peak_memory_stats(device)
            z = m.per_channel_statistics.un_normalize(latent.to(device=device, dtype=vae.vae_dtype))
            for (a, b), (f0, f1), wt in zip(ts, f_spans, w_t):
                for (y0, y1), wy in zip(ys, w_y):
                    for (x0, x1), wx in zip(xs, w_x):
                        mm.throw_exception_if_processing_interrupted()
                        py, px = slice(y0 * s_scale, y1 * s_scale), slice(x0 * s_scale, x1 * s_scale)
                        x_t = noise_tile(batch, f0, f1, py, px, device, z.dtype)
                        with torch.no_grad():
                            pix = run_decoder(dec, z[:, :, a:b, y0:y1, x0:x1], x_t,
                                              drop_leading=(a == 0), pad_trailing=(b == lt))
                        del x_t
                        w = (wt.view(-1, 1, 1) * wy.view(1, -1, 1) * wx.view(1, 1, -1)).to(pix.device)
                        out[:, :, f0:f1, py, px] += (pix.float() * w).to(out_device)
                        del pix, w
                        pbar.update(1)
            peak = torch.cuda.max_memory_allocated(device) if on_gpu else 0
        LOG.info("NVAILTXDecode: fertig in %.1f s, Spitze %.1f GB", time.monotonic() - started, peak / 1e9)
        images = vae.process_output(out).to(dtype=vae.vae_output_dtype())
        return images.movedim(1, -1).reshape(-1, height, width, 3)


NODE_CLASS_MAPPINGS = {"NVAILTXDecode": NVAILTXDecode}
NODE_DISPLAY_NAME_MAPPINGS = {"NVAILTXDecode": "NVAI-open LTX-2.5 Decode (seamless)"}
