"""Weitere Modelle auf Hugging Face finden -- mit Pruefung vor dem Laden.

Wie in NVAILocal: erst suchen (Repos samt Dateinamen), dann eine Datei pruefen, bevor
Gigabytes fliessen. Geprueft wird der safetensors-Kopf -- je nach Modell einige hundert
KB, per Range-Anfrage -- und daraus die Architektur bestimmt. Zum Laden angeboten wird nur,
was ein vorhandener Workflow sicher rechnet: vollstaendige SDXL-Checkpoints (dazu
gehoeren Pony, Illustrious, NoobAI, Juggernaut, RealVis ...) und SD-1.5-Checkpoints.
LoRAs werden am Dateikopf einer Architektur zugeordnet (loras.detect) und laufen mit jedem
passenden Katalogmodell. Reine Diffusionsmodelle (Feinabstimmungen von Qwen-Image, FLUX 3, Krea 2, Wan,
LTX-2.5 ...) rechnen seit 1.15.0 mit Text-Encoder, VAE und Ablauf des Katalogmodells mit demselben Aufbau
(own_models.judge, arch.match). Was hier nicht laeuft, sagt warum: GGUF, zerlegte diffusers-Ordner, Aufbauten
ohne Ablauf in NVAI-open.
"""
from __future__ import annotations

import json
import re
import struct
from typing import Any
from urllib.parse import quote

import httpx
from huggingface_hub import get_token

from . import loras, memo
from .i18n import t

API = "https://huggingface.co/api/models"
# Unterordner des Diffusers-Formats -- deren Einzeldateien sind keine Checkpoints.
_DIFFUSERS_DIRS = ("unet/", "text_encoder/", "text_encoder_2/", "text_encoder_3/", "vae/",
                   "transformer/", "tokenizer/", "tokenizer_2/", "scheduler/", "safety_checker/")
_HEADER_LIMIT = 64 * 1024 * 1024   # groesster plausibler safetensors-Kopf

SD15_SIZES = [
    {"label": "512 × 512 — SD 1.5 nativ", "w": 512, "h": 512},
    {"label": "512 × 768 — Hochformat", "w": 512, "h": 768},
    {"label": "768 × 512 — Querformat", "w": 768, "h": 512},
]


def _auth() -> dict[str, str]:
    token = get_token()
    return {"Authorization": f"Bearer {token}"} if token else {}


# Woran ein Dateiname als Teil eines Modells zu erkennen ist (Ordner im ComfyUI-Layout oder
# typische Namen). Alles andere gilt als moeglicher Checkpoint und laesst sich pruefen.
_PART_HINTS: list[tuple[str, tuple[str, ...]]] = [
    ("lora", ("loras/", "lora")),
    ("text_encoder", ("text_encoders/", "clip/", "t5xxl", "umt5", "clip_l", "clip_g",
                      "qwen_2.5_vl", "qwen2.5_vl", "qwen3vl", "qwen3_", "qwen3.5_", "gemma", "llava",
                      "mistral_3")),
    ("vae", ("vae/", "vae_", "_vae", "vae.")),
    ("controlnet", ("controlnet/", "model_patches/", "controlnet")),
    ("upscaler", ("upscale_models/", "esrgan", "upscaler")),
    ("diffusion", ("diffusion_models/", "unet/")),
]


def part_kind(path: str) -> str:
    """Grobe Art einer Datei nach Pfad und Namen: lora, text_encoder, vae, controlnet,
    upscaler, diffusion -- oder checkpoint, wenn nichts dagegen spricht."""
    low = path.lower()
    for kind, hints in _PART_HINTS:
        if any(h in low for h in hints):
            return kind
    return "checkpoint"


def _base_model(tags: list[str]) -> str:
    for prefix in ("base_model:adapter:", "base_model:finetune:", "base_model:quantized:", "base_model:"):
        for tag in tags:
            if tag.startswith(prefix) and ":" not in tag[len(prefix):]:
                return tag[len(prefix):]
    return ""


def lora_targets(base: str | None) -> list[str]:
    """Namen der Katalogmodelle, die LoRAs dieser Basis nehmen."""
    from . import registry   # spaet, registry importiert dieses Modul

    if not base:
        return []
    return [registry.display_name(e) for e in registry.all_entries()
            if base in loras.bases_for(e) and not e.get("custom")]


_REPO = re.compile(r"^(?:https?://)?(?:www\.)?(?:huggingface\.co|hf\.co)/([\w.-]+/[\w.-]+)", re.I)
_SHARD = re.compile(r"-\d{5}-of-\d{5}\.safetensors$", re.I)


def repo_from(query: str) -> str | None:
    """Repo aus einer Adresse (huggingface.co/…) oder aus „besitzer/name“"""
    q = query.strip()
    if m := _REPO.match(q):
        return m.group(1).removesuffix(".git")
    return q if re.fullmatch(r"[\w.-]+/[\w.-]+", q) else None


def _best_first(names: list[str]) -> list[str]:
    """Dateien eines Repos, die für diese Karte passendste zuerst: das Format, das sie am schnellsten rechnet, dann die kürzeren
    Namen (ohne Zusätze). Je Repo prüft die Oberfläche die erste von selbst."""
    from . import gpu

    info = gpu.detect() or {}
    cc = float(info.get("compute_cap") or 0)
    order = (["nvfp4", "int8", "w4a8", "fp8", "bf16", "fp16"] if cc >= 10 else ["fp8", "bf16", "fp16", "int8"] if info.get("vendor") == "amd"
             else ["int8", "w4a8", "fp8", "bf16", "fp16", "nvfp4"])

    def rank(n: str) -> tuple[int, int, str]:
        low = n.lower()
        return next((i for i, x in enumerate(order) if x in low), len(order)), len(n), low
    return sorted(names, key=rank)


async def search(query: str, limit: int = 20, lora_only: bool = False) -> list[dict[str, Any]]:
    """Repos samt ihren safetensors-Dateien, jede Datei mit ihrer vermuteten Art. Eine Repo-Adresse (oder „besitzer/name“)
    liefert genau dieses Repo.

    `files` sind moegliche Checkpoints (pruefbar, vielleicht ladbar), `parts` die erkannten
    Modellteile. `kind` sagt, was das Repo im Ganzen ist: "checkpoint", "parts" (Diffusionsmodell, rechnet mit den
    Teilen eines Katalogmodells), "lora" oder "other" (nichts Ladbares). `check` ist die Datei, die sich fuer diese Karte
    zuerst zu pruefen lohnt, `catalog` sind Katalogmodelle, die aus diesem Repo laden.
    """
    from . import registry   # spaet, registry importiert dieses Modul

    expand = [("expand[]", x) for x in ("siblings", "cardData", "downloads", "likes", "gated", "pipeline_tag", "tags")]
    params = [("search", query), ("limit", str(limit)), ("sort", "downloads"), ("direction", "-1"), *expand]
    if lora_only:
        params.append(("filter", "lora"))
    repo = repo_from(query)
    async with httpx.AsyncClient(timeout=20, headers=_auth()) as c:
        rows: list[dict[str, Any]] = []
        if repo:
            r = await c.get(f"{API}/{repo}", params=expand)
            if r.status_code == 200:
                rows = [r.json()]
                lora_only = False
        if not rows:
            if repo:
                params[0] = ("search", repo.split("/")[1])
            r = await c.get(API, params=params)
            r.raise_for_status()
            rows = r.json()
    from_repo: dict[str, list[dict[str, str]]] = {}
    known: set[tuple[str, str]] = set()   # Dateien, die ein Katalogmodell laedt: nicht noch einmal einzeln anbieten
    for e in registry.all_entries():
        if e.get("custom"):
            continue
        known |= {(str(f.get("repo")).lower(), f.get("file") or "") for f in e["files"]}
        for r_ in {f.get("repo") for f in e["files"] if f["target"] in ("diffusion_models", "checkpoints", "loras") or e["files"][0] is f}:
            if r_:
                from_repo.setdefault(str(r_).lower(), []).append({"id": e["id"], "name": registry.display_name(e)})
    results = []
    for m in rows:
        tags = m.get("tags") or []
        lora_repo = "lora" in tags or any(x.startswith("base_model:adapter:") for x in tags)
        names = [s["rfilename"] for s in m.get("siblings") or []]
        files, parts = [], []
        pieces = [n for n in names if _SHARD.search(n)]
        for n in names:
            if not n.lower().endswith(".safetensors") or n.startswith(_DIFFUSERS_DIRS) or n in pieces \
                    or (str(m["id"]).lower(), n) in known:
                continue
            kind = "lora" if lora_repo else part_kind(n)
            if kind == "checkpoint":
                files.append(n)
            else:
                parts.append({"file": n, "kind": kind})
        if files:
            repo_kind = "checkpoint"
        elif any(p["kind"] == "diffusion" for p in parts):
            repo_kind = "parts"
        elif any(p["kind"] == "lora" for p in parts):
            repo_kind = "lora"
        else:
            repo_kind = "other"
        note = ""
        if repo_kind == "parts":
            note = ""  # das Urteil steht nach der Prüfung an der Datei
        lora_base = loras.hf_base_hint(_base_model(tags)) if repo_kind == "lora" else None
        if repo_kind == "lora":
            targets = lora_targets(lora_base)
            note = (t(f"LoRA, laut Repo für {', '.join(targets)} – vor dem Laden prüfen.",
                      f"LoRA, according to the repo for {', '.join(targets)} – check before loading.")
                    if targets else
                    t("LoRA – Datei prüfen, dann zeigt NVAI-open, zu welchem Modell sie passt.",
                      "LoRA – check a file and NVAI-open shows which model it fits."))
        elif repo_kind == "other":
            if "model_index.json" in names or pieces:
                note = t("Liegt hier nur zerlegt (diffusers). NVAI-open braucht das Modell in einer Datei; solche Fassungen heißen "
                         "meist „… ComfyUI“ oder „… repackaged“.",
                         "Only in pieces here (diffusers). NVAI-open needs the model in a single file; such versions are mostly called "
                         "“… ComfyUI” or “… repackaged”.")
            elif any(n.lower().endswith(".gguf") for n in names):
                note = t("Nur GGUF. Solche Dateien rechnet NVAI-open nur aus dem Katalog; nimm eine safetensors-Fassung.",
                         "GGUF only. NVAI-open computes such files from the catalog only; use a safetensors version.")
            elif parts:
                note = t("Nur einzelne Bausteine (Text-Encoder, VAE, ControlNet …), kein Modell.",
                         "Only single components (text encoder, VAE, ControlNet …), no model.")
            else:
                note = t("Keine safetensors-Datei.", "No safetensors file.")
        card = m.get("cardData") or {}
        license_ = card.get("license") or ""
        if isinstance(license_, list):
            license_ = ", ".join(license_)
        if license_ == "other" and card.get("license_name"):
            license_ = card["license_name"]
        results.append({
            "repo": m["id"],
            "downloads": m.get("downloads") or 0,
            "likes": m.get("likes") or 0,
            "license": license_,
            "gated": bool(m.get("gated")),
            "pipeline_tag": m.get("pipeline_tag") or "",
            "files": _best_first(files)[:12],
            "parts": parts[:24],
            "kind": repo_kind,
            "check": "" if str(m["id"]).lower() in from_repo else (
                _best_first(files) or _best_first([p["file"] for p in parts if p["kind"] == "diffusion"])
                or [p["file"] for p in parts if p["kind"] == "lora"] or [""])[0],
            "catalog": from_repo.get(str(m["id"]).lower(), [])[:6],
            "single": bool(pieces) or "model_index.json" in names,
            "base_model": _base_model(tags),
            "lora_base": lora_base,
            "trigger": _card_trigger(card),
            "note": note,
        })
    if lora_only:
        results = [r for r in results if r["kind"] == "lora"]
    return results


async def _read(c: httpx.AsyncClient, url: str, start: int, end: int) -> tuple[bytes, int | None]:
    """Bytes start..end (inklusive). Liefert auch die Gesamtgroesse aus Content-Range.

    Gestreamt und hart begrenzt: Ignoriert ein Server den Range-Header und schickt die
    ganze Datei, bricht das nach den gewuenschten Bytes ab statt Gigabytes zu laden.
    """
    want = end - start + 1
    async with c.stream("GET", url, headers={"Range": f"bytes={start}-{end}"}) as r:
        if r.status_code in (401, 403):
            raise PermissionError(r.status_code)
        r.raise_for_status()
        total = None
        content_range = r.headers.get("content-range", "")
        if "/" in content_range:
            tail = content_range.rsplit("/", 1)[1]
            total = int(tail) if tail.isdigit() else None
        # 200 statt 206: Range ignoriert, die Datei kommt ab Byte 0. Civitais CDN macht das
        # bei derselben Datei mal so, mal so (gemessen) -- dann bis start ueberspringen.
        skip = start if r.status_code == 200 else 0
        if skip and total is None and r.headers.get("content-length", "").isdigit():
            total = int(r.headers["content-length"])
        buf = bytearray()
        async for chunk in r.aiter_bytes():
            buf += chunk
            if len(buf) >= skip + want:
                break
    return bytes(buf[skip:skip + want]), total


def classify(keys: list[str]) -> tuple[str, str]:
    """(Familie, Beschreibung) aus den Tensor-Namen eines Checkpoints."""
    def has(prefix: str) -> bool:
        return any(k.startswith(prefix) for k in keys)

    if loras.is_lora(keys):
        return "lora", t("LoRA.", "LoRA.")
    unet = has("model.diffusion_model.")
    vae = has("first_stage_model.")
    if has("conditioner.embedders.1.") and unet:
        if vae:
            return "sdxl", t("SDXL-Checkpoint (wie Pony, Illustrious, Juggernaut) – läuft mit dem SDXL-Workflow.",
                              "SDXL checkpoint (like Pony, Illustrious, Juggernaut) – runs with the SDXL workflow.")
        return "sdxl-unet", t("Nur die SDXL-UNet ohne Text-Encoder und VAE – nicht unterstützt.",
                                "SDXL UNet only, without text encoder and VAE – not supported.")
    if has("cond_stage_model.transformer.text_model.") and unet and vae:
        return "sd15", t("Stable-Diffusion-1.5-Checkpoint – läuft, am besten mit 512 × 512.",
                          "Stable Diffusion 1.5 checkpoint – runs, best at 512 × 512.")
    if has("cond_stage_model.model."):
        return "sd2", t("Stable Diffusion 2 – nicht unterstützt.", "Stable Diffusion 2 – not supported.")
    if has("model.diffusion_model.double_blocks.") and (has("text_encoders.") or vae):
        return "flux", t("FLUX-Checkpoint mit Text-Encoder und VAE – über die Suche nicht ladbar.",
                         "FLUX checkpoint with text encoder and VAE – cannot be loaded from the search.")
    if has("double_blocks.") or has("model.diffusion_model.double_blocks."):
        return "flux", t("Diffusionsmodell der FLUX-Familie. Für diesen Aufbau hat NVAI-open keinen Ablauf.",
                          "Diffusion model of the FLUX family. NVAI-open has no workflow for this structure.")
    if has("joint_blocks.") or has("model.diffusion_model.joint_blocks."):
        return "sd3", t("SD3-Diffusionsmodell – nicht unterstützt.", "SD3 diffusion model – not supported.")
    part = _classify_part(keys)
    if part:
        return part
    return "unbekannt", t("Dieser Aufbau ist NVAI-open nicht bekannt, deshalb läuft die Datei hier nicht.",
                          "NVAI-open doesn't know this structure, so the file doesn't run here.")


# Diffusionsmodelle, die nur als Teil laufen: (Familie, Anzeigename, Schluessel, die alle da
# sein muessen). Die Schluessel stammen aus ComfyUIs model_detection.py; geprueft wird ohne
# die ueblichen Praefixe. Reihenfolge zaehlt -- Qwen-Image 2.1 vor Qwen-Image, FLUX.3 und
# FLUX.2 vor FLUX.1.
_DIFFUSION_FAMILIES: list[tuple[str, str, tuple[str, ...]]] = [
    ("qwenimage21", "Qwen-Image 2.1", ("txt_in.text_norm.weight", "modulation.1.weight", "img_in.weight")),
    ("qwenimage", "Qwen-Image", ("txt_norm.weight", "img_in.weight")),
    ("flux3", "FLUX.3", ("content_mode_blocks.image.0.attn_out.weight",)),
    ("flux2", "FLUX.2", ("double_stream_modulation_img.lin.weight",)),
    ("chroma", "Chroma", ("distilled_guidance_layer.",)),
    ("flux", "FLUX.1", ("double_blocks.", "img_in.weight")),
    ("hunyuanvideo", "HunyuanVideo", ("txt_in.individual_token_refiner.blocks.0.norm1.weight",)),
    ("wan", "Wan", ("head.modulation",)),
    ("ltxv", "LTX-Video", ("adaln_single.emb.timestep_embedder.linear_1.bias",)),
    ("hidream", "HiDream", ("caption_projection.0.linear.weight",)),
    ("zimage", "Z-Image / Lumina 2", ("cap_embedder.1.weight",)),
    ("ace", "ACE-Step", ("genre_embedder.weight",)),
    ("stable_audio", "Stable Audio", ("transformer.rotary_pos_emb.inv_freq",)),
]
_PREFIXES = ("model.diffusion_model.", "diffusion_model.", "model.", "")


def _classify_part(keys: list[str]) -> tuple[str, str] | None:
    """Erkennt Bausteine neuerer Modelle: Diffusionsmodell, Text-Encoder, VAE, ControlNet."""
    keyset = set(keys)

    def has(name: str) -> bool:
        for p in _PREFIXES:
            full = p + name
            if name.endswith("."):
                if any(k.startswith(full) for k in keys):
                    return True
            elif full in keyset:
                return True
        return False

    def starts(prefix: str) -> bool:
        return any(k.startswith(prefix) for k in keys)

    for family, label, needed in _DIFFUSION_FAMILIES:
        if all(has(n) for n in needed):
            return f"diffusion:{family}", t(
                f"Diffusionsmodell von {label}. Für genau diesen Aufbau hat NVAI-open keinen Ablauf, deshalb läuft es hier nicht.",
                f"{label} diffusion model. NVAI-open has no workflow for exactly this structure, so it doesn't run here.")
    if starts("controlnet_blocks.") or starts("input_hint_block.") or starts("control_model."):
        return "controlnet", t("ControlNet – nur zusammen mit einem passenden Modell nutzbar.",
                               "ControlNet – only usable together with a matching model.")
    if starts("lora_te") or any(".lora." in k or "lora_" in k for k in keys[:200]):
        return "lora", t("LoRA.", "LoRA.")
    if starts("decoder.") and (starts("encoder.") or starts("decoder.conv_in") or starts("decoder.conv1")
                               or starts("decoder.head")):
        return "vae", t("VAE – Baustein eines Modells, allein nicht nutzbar.",
                        "VAE – a model component, not usable on its own.")
    if starts("encoder.block.0.layer.0.SelfAttention."):
        return "text_encoder", t("Text-Encoder (T5) – Baustein eines Modells, allein nicht nutzbar.",
                                 "Text encoder (T5) – a model component, not usable on its own.")
    if starts("text_model.encoder.") or starts("text_projection"):
        return "text_encoder", t("Text-Encoder (CLIP) – Baustein eines Modells, allein nicht nutzbar.",
                                 "Text encoder (CLIP) – a model component, not usable on its own.")
    if starts("model.layers.") or starts("model.language_model.") or starts("language_model."):
        vision = starts("model.visual.") or starts("visual.") or starts("vision_tower.")
        label = t("Sprachmodell mit Bildverständnis", "vision language model") if vision \
            else t("Sprachmodell", "language model")
        return "text_encoder", t(
            f"Text-Encoder ({label}, z. B. für Qwen-Image oder FLUX) – Baustein eines Modells, "
            "allein nicht nutzbar.",
            f"Text encoder ({label}, e.g. for Qwen-Image or FLUX) – a model component, "
            "not usable on its own.")
    return None


SUPPORTED = {"sdxl", "sd15"}


def read_header(repo: str, file: str, revision: str = "main") -> tuple[dict[str, Any], int | None]:
    """Kopf einer safetensors-Datei auf Hugging Face samt Dateigröße (für packaging/tools/arch_templates.py, ohne Schleife)"""
    url = f"https://huggingface.co/{repo}/resolve/{revision}/{quote(file)}"
    with httpx.Client(timeout=40, follow_redirects=True, headers=_auth()) as c:
        def part(a: int, b: int) -> tuple[bytes, int | None]:
            r = c.get(url, headers={"Range": f"bytes={a}-{b}"})
            r.raise_for_status()
            tail = r.headers.get("content-range", "").rsplit("/", 1)[-1]
            return r.content[:b - a + 1], int(tail) if tail.isdigit() else None
        raw, total = part(0, 7)
        (n,) = struct.unpack("<Q", raw)
        if not 0 < n <= _HEADER_LIMIT:
            raise ValueError(file)
        return json.loads(part(8, 7 + n)[0]), total


async def inspect(repo: str, file: str) -> dict[str, Any]:
    url = f"https://huggingface.co/{repo}/resolve/main/{quote(file)}"
    base = {"repo": repo, "file": file, "ok": False, "family": None, "workflow": None,
            "size_gb": None, "verdict": ""}
    if not file.lower().endswith(".safetensors"):
        return {**base, "verdict": t("Nur .safetensors-Dateien lassen sich prüfen und laden.",
                                      "Only .safetensors files can be checked and loaded.")}
    if _SHARD.search(file):
        return {**base, "verdict": t("Teil eines zerlegten Modells (diffusers), allein nicht nutzbar.",
                                      "One piece of a split model (diffusers), not usable on its own.")}
    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True, headers=_auth()) as c:
            head, total = await _read(c, url, 0, 7)
            (n,) = struct.unpack("<Q", head)
            if not 0 < n <= _HEADER_LIMIT:
                return {**base, "verdict": t("Keine gültige safetensors-Datei.", "Not a valid safetensors file.")}
            raw, _ = await _read(c, url, 8, 8 + n - 1)
    except PermissionError:
        return {**base, "verdict": t("Gesperrt (gated): Lizenz auf Hugging Face akzeptieren "
                                      "und den Token in NVAI-open hinterlegen.",
                                      "Gated: accept the license on Hugging Face "
                                      "and enter your token in NVAI-open.")}
    except (httpx.HTTPError, struct.error) as e:
        return {**base, "verdict": t(f"Prüfung fehlgeschlagen: {e}", f"Check failed: {e}")}
    try:
        header = json.loads(raw)
    except ValueError:
        return {**base, "verdict": t("Keine gültige safetensors-Datei.", "Not a valid safetensors file.")}
    size_gb = round(total / 1e9, 2) if total else None
    if loras.is_lora([k for k in header if k != "__metadata__"]):
        return await _inspect_lora(repo, file, header, size_gb, base)
    from . import own_models

    seen = own_models.judge(header, f"{repo}/{file}")
    out = {**base, **seen, "size_gb": size_gb}
    if seen.get("pair"):
        names = await _repo_files(repo)
        other = own_models.partner(file.split("/")[-1], [n.split("/")[-1] for n in names if n.rsplit("/", 1)[0] == file.rsplit("/", 1)[0]
                                                         or "/" not in n])
        second = next((n for n in names if n.split("/")[-1] == other), None) if other else None
        if second is None:
            return {**out, "ok": False, "verdict": t(
                "Wan 2.2 A14B besteht aus zwei Dateien (High- und Low-Noise). Die zweite fehlt in diesem Repo.",
                "Wan 2.2 A14B consists of two files (high and low noise). The second one is missing in this repo.")}
        out |= {"second": second, "size_gb": round((size_gb or 0) * 2, 2)}
    return out


async def _repo_files(repo: str) -> list[str]:
    async with httpx.AsyncClient(timeout=15, headers=_auth()) as c:
        r = await c.get(f"{API}/{repo}", params=[("expand[]", "siblings")])
        r.raise_for_status()
    return [s["rfilename"] for s in r.json().get("siblings") or []]


def _card_trigger(card: dict[str, Any]) -> str:
    """Trigger-Woerter aus der Modellkarte (Diffusers-Trainer schreiben instance_prompt)."""
    value = card.get("instance_prompt") or ""
    if isinstance(value, list):
        value = ", ".join(str(v) for v in value)
    return str(value).strip()[:200]


async def _inspect_lora(repo: str, file: str, header: dict[str, Any], size_gb: float | None,
                        base: dict[str, Any]) -> dict[str, Any]:
    from . import own_models

    seen = own_models.judge(header, f"{repo}/{file}")
    trigger = ""
    try:
        async with httpx.AsyncClient(timeout=15, headers=_auth()) as c:
            r = await c.get(f"{API}/{repo}", params=[("expand[]", "cardData")])
            if r.status_code == 200:
                trigger = _card_trigger(r.json().get("cardData") or {})
    except httpx.HTTPError:
        pass
    return {**base, **seen, "size_gb": size_gb, "trigger": trigger or seen["trigger"]}


# Erkannte Familie -> Familien im Katalog, die dieselbe Architektur rechnen.
_CATALOG_FAMILIES = {
    "qwenimage21": ("qwenimage21",), "qwenimage": ("qwenimage",), "flux3": ("flux3",), "flux": ("flux",), "chroma": ("chroma",),
    "wan": ("wan", "wan22"), "ltxv": ("ltxv",), "zimage": ("zimage",), "ace": ("ace", "ace15"),
    "stable_audio": ("stable_audio",), "hunyuanvideo": ("hunyuanvideo15",), "sd3": ("sd3",),
}


def catalog_models(family: str) -> list[str]:
    """Namen der Katalogmodelle derselben Architektur -- ohne Zubehoer wie ControlNets."""
    from . import registry   # spaet, registry importiert dieses Modul

    wanted = _CATALOG_FAMILIES.get(family.removeprefix("diffusion:"), ())
    return [registry.display_name(e) for e in registry.all_entries()
            if e.get("family") in wanted and e.get("kind") in ("image", "video", "audio")]
