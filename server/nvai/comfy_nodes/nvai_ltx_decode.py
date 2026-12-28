"""Nahtloses Dekodieren für den Diffusions-Decoder von LTX-2.4/2.5 (`CausalDiffusionVAE`, ltx-2.5-video-vae-bf16).

Befund 5.12.2026: ComfyUIs „VAE Decode (Tiled)“ zerlegt das Video in Zeitblöcke (64 Bilder) und dekodiert jeden Block
für sich. Der Decoder dieses VAE ist selbst ein Diffusionsmodell, das in einem Schritt aus Rauschen dekodiert; er
erfindet Feinheiten wie Gesichtszüge und Haut. Jeder Block bekam eigenes Rauschen (Seed 0 je Aufruf) und eigenen
Zusammenhang, dazu die Schalter für Anfang und Ende des Videos (`drop_leading_frame`, `pad_trailing`) auch mitten im Video.
An jeder Blockgrenze (bei 121 Bildern die Bilder 56 und 112) wechselten deshalb Gesicht und Feinzeichnung, das Bild an
der Naht war eine Überlagerung beider Fassungen (Schärfe 14-23 % unter den Nachbarn, Geisterbild). ComfyUIs Vorlagen
(Überlappung 16) blenden dieselben zwei Fassungen über 9 Bilder ineinander.

Dieser Knoten:
- gibt jedem Bild sein eigenes, festes Rauschen (Seed je Bildnummer) und jeder Kachel daraus ihren Ausschnitt: An
  derselben Stelle sieht jede Kachel dasselbe Rauschen, egal wie gekachelt wird,
- dekodiert zeitlich am Stück, solange es in den Grafikspeicher passt, sonst in Zeitblöcken mit 3 Latent-Bildern
  (24 Bildern) Überblendung und den Schaltern nur dort, wo das Video wirklich anfängt bzw. endet,
- kachelt räumlich gleichmäßig (keine schmale Restkachel am Rand) und blendet linear über.
Andere VAEs gehen durch ComfyUIs gekacheltes Dekodieren; das Faltungs-VAE von LTX-2.5 („schnelles Dekodieren“, seit
1.7.0) dabei zeitlich am Stück, sonst hat es dieselben Nähte.
"""
from __future__ import annotations

import contextlib
import logging
import math
import time

import torch

import comfy.model_management as mm
import comfy.utils

LOG = logging.getLogger("nvai")
SEED = 0                     # Grundwert des Rauschens; Bild f bekommt SEED + f
TEMPORAL_OVERLAP_LATENTS = 3  # Überblendung zwischen Zeitblöcken: 3 Latent-Bilder = 24 Bilder


def is_diffusion_vae(vae) -> bool:
    m = getattr(vae, "first_stage_model", None)
    dec = getattr(m, "decoder", None)
    return (type(m).__name__ == "CausalDiffusionVAE" and hasattr(dec, "forward_pre_diffusion")
            and hasattr(dec, "forward_diff_step") and hasattr(m, "per_channel_statistics"))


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


def ramps(parts: list[tuple[int, int]], length: int) -> list[torch.Tensor]:
    """Lineare Überblendung je Kachel entlang einer Achse, auf Summe 1 normiert (Teilung der Eins)."""
    out = []
    for i, (a, b) in enumerate(parts):
        w = torch.ones(b - a, dtype=torch.float32)
        lead = parts[i - 1][1] - a if i > 0 else 0
        trail = b - parts[i + 1][0] if i + 1 < len(parts) else 0
        if lead > 0:
            w[:lead] *= (torch.arange(lead, dtype=torch.float32) + 1) / (lead + 1)
        if trail > 0:
            w[b - a - trail:] *= torch.flip((torch.arange(trail, dtype=torch.float32) + 1) / (trail + 1), [0])
        out.append(w)
    total = torch.zeros(length, dtype=torch.float32)
    for (a, b), w in zip(parts, out):
        total[a:b] += w
    return [w / total[a:b] for (a, b), w in zip(parts, out)]


def frame_range(a: int, b: int, scale: int) -> tuple[int, int]:
    """Bilder, die die Latent-Bilder [a, b) ergeben: Latent 0 ist ein Bild, jedes weitere `scale` Bilder."""
    return (0 if a == 0 else scale * a - (scale - 1)), scale * b - (scale - 1)


def noise_tile(batch: int, height: int, width: int, f0: int, f1: int, ys: slice, xs: slice, device, dtype):
    """Rauschen der Bilder f0..f1-1 im Ausschnitt (ys, xs): je Bild aus einem eigenen Seed, auf der Karte erzeugt
    (ein ganzes Bild je Aufruf, das kostet Millisekunden) und dann zugeschnitten."""
    try:
        g = torch.Generator(device=device)
    except RuntimeError:
        g, device_gen = torch.Generator(device="cpu"), "cpu"
    else:
        device_gen = device
    frames = []
    for f in range(f0, f1):
        g.manual_seed(SEED + f)
        full = torch.randn((batch, 3, height, width), generator=g, device=device_gen, dtype=torch.float32)
        frames.append(full[:, :, ys, xs].to(device=device, dtype=dtype))
    return torch.stack(frames, dim=2)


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


class NVAILTXDecode:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "samples": ("LATENT",), "vae": ("VAE",),
            "tile_size": ("INT", {"default": 512, "min": 256, "max": 4096, "step": 32}),
            "overlap": ("INT", {"default": 64, "min": 0, "max": 1024, "step": 32}),
            "temporal_size": ("INT", {"default": 0, "min": 0, "max": 4096, "step": 8,
                                      "tooltip": "Bilder je Zeitblock; 0 = am Stück, solange es in den Speicher passt"}),
        }}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "decode"
    CATEGORY = "video/NVAI-open"

    def decode(self, samples, vae, tile_size=512, overlap=64, temporal_size=0):
        latent = samples["samples"]
        if getattr(latent, "is_nested", False):
            latent = latent.unbind()[0]
        if not is_diffusion_vae(vae) or latent.ndim != 5:
            import nodes  # anderes VAE: ComfyUIs gekacheltes Dekodieren
            if latent.ndim == 5 and temporal_size == 0:
                # Faltungs-VAE („schnelles Dekodieren“, seit 1.7.0): zeitlich am Stück, nur räumlich gekachelt. In
                # Zeitblöcken hat es dieselben Nähte (gemessen 5.12.2026: Bild 56 bei 0,79 der Schärfe der Nachbarn),
                # weil jeder Block sein erstes Latent-Bild wie den Anfang eines Videos dekodiert.
                t0 = time.time()
                whole = 8 * int(latent.shape[2]) + 64  # länger als das Video: ComfyUI teilt dann zeitlich nicht
                out = nodes.VAEDecodeTiled().decode(vae, samples, tile_size, overlap, whole, 8)
                LOG.info("NVAILTXDecode: Faltungs-VAE am Stück, %d Latent-Bilder in %.1f s", latent.shape[2],
                         time.time() - t0)
                return out
            return nodes.VAEDecodeTiled().decode(vae, samples, tile_size, overlap,
                                                 temporal_size or 64, 24)
        return (self._decode(latent, vae, tile_size, overlap, temporal_size),)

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
        ys, xs = spans(lh, tile, ov), spans(lw, tile, ov)
        th, tw = max(b - a for a, b in ys), max(b - a for a, b in xs)
        # Zeitblöcke: am Stück, solange die Schätzung des VAE für eine Kachel ins Budget passt
        device = vae.device
        per_latent = vae.memory_used_decode((batch, chans, 1, th, tw), vae.vae_dtype)
        total = mm.get_total_memory(device)
        budget = max(1.5e9, 0.8 * total - vae.patcher.model_size() - 1.0e9)
        if temporal_size > 0:
            t_tile = max(2, temporal_size // t_scale)
        else:
            t_tile = max(4, int(budget // max(per_latent, 1)))
        ts = spans(lt, t_tile, TEMPORAL_OVERLAP_LATENTS)
        tt = max(b - a for a, b in ts)
        need = vae.memory_used_decode((batch, chans, tt, th, tw), vae.vae_dtype)

        f_spans = [frame_range(a, b, t_scale) for a, b in ts]
        w_t = ramps(f_spans, n_frames)
        w_y = ramps([(a * s_scale, b * s_scale) for a, b in ys], height)
        w_x = ramps([(a * s_scale, b * s_scale) for a, b in xs], width)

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
                        x_t = noise_tile(batch, height, width, f0, f1, py, px, device, z.dtype)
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
