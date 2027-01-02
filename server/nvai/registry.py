"""Modell-Registry: Katalog, Download, Loeschen, aktives Modell je Kategorie.

Ein Modell besteht aus 1..n Dateien (moderne Video-Modelle sind in Diffusion-Model,
Text-Encoder und VAE aufgeteilt). Installiert = alle Pflichtdateien liegen lokal; optionale
schalten nur Zusatzfunktionen frei (siehe is_installed).
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import contextlib
import time
from pathlib import Path
from typing import Any, Callable

from huggingface_hub import hf_hub_download, snapshot_download

from . import catalog, config, content, gpu, i18n, loras, memo, own_models, workflows
from . import remote, remote_models
from . import components as parts
from .catalog import ALL_MODELS
from .i18n import t

try:
    from .catalog_en import EN as _EN, SIZE_LABELS as _SIZE_LABELS
except ImportError:   # die englischen Texte fehlen noch -- dann bleibt alles deutsch
    _EN, _SIZE_LABELS = {}, {}
from .schemas import ModelFile, ModelInfo

log = logging.getLogger(__name__)

_USER_CATALOG = config.DATA_DIR / "custom_models.json"
_ACTIVE_FILE = config.DATA_DIR / "active_models.json"
_FAVORITES_FILE = config.DATA_DIR / "favorites.json"
_LICENSES_FILE = config.DATA_DIR / "licenses.json"
_state_lock = threading.RLock()


# ----------------------------------------------------------- Favoriten

def get_favorites() -> set[str]:
    if _FAVORITES_FILE.exists():
        try:
            return set(json.loads(_FAVORITES_FILE.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, TypeError):
            return set()
    return set()


def set_favorite(model_id: str, value: bool) -> bool:
    """Markiert ein Modell als Favorit. Gibt den neuen Zustand zurueck."""
    with _state_lock:
        favs = get_favorites()
        if value:
            favs.add(model_id)
        else:
            favs.discard(model_id)
        config.ensure_dirs()
        _FAVORITES_FILE.write_text(json.dumps(sorted(favs), indent=2), encoding="utf-8")
        return value


# ----------------------------------------------------------- Genehmigungen

def get_licenses() -> set[str]:
    """Lizenzen (Name wie im Katalog), für die der Nutzer eine eigene Genehmigung bestätigt hat. Betrifft nur Modelle
    mit harter Lizenzgrenze (license_badge): Mit Bestätigung entfallen Warnung und rote Marken."""
    if _LICENSES_FILE.exists():
        try:
            return set(json.loads(_LICENSES_FILE.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, TypeError):
            return set()
    return set()


def set_license(license_name: str, value: bool) -> bool:
    """Bestätigt oder widerruft die Genehmigung für eine Lizenz; gilt für alle Modelle mit diesem Lizenznamen."""
    with _state_lock:
        confirmed = get_licenses()
        if value:
            confirmed.add(license_name)
        else:
            confirmed.discard(license_name)
        config.ensure_dirs()
        _LICENSES_FILE.write_text(json.dumps(sorted(confirmed), indent=2), encoding="utf-8")
        return value


def badge_model_of(asset: Any) -> str:
    """Modell mit Veröffentlichungs-Marke (output_badge, etwa MiniMax H3), aus dem ein Asset stammt: das eigene Modell
    oder die weitergereichte Herkunft (meta.badge_model: Hochrechnen, Export, letztes Bild, Bearbeiten …), sonst "".
    Gilt unabhängig vom Lizenzhaken: Ob die Marke gezeigt wird, prüft die Anzeige jedes Mal mit license_confirmed
    (Nutzer 27.11.: „es sollte immer wieder überprüft werden“; hochgerechnete MiniMax-Clips trugen bis dahin keine)."""
    if asset is None:
        return ""
    entry = get_entry(asset.model_id) if asset.model_id else None
    if entry and entry.get("output_badge"):
        return str(asset.model_id)
    return str((asset.meta or {}).get("badge_model") or "")


# ------------------------------------------------------------- Katalog

def _load_user_catalog() -> list[dict[str, Any]]:
    if _USER_CATALOG.exists():
        try:
            return json.loads(_USER_CATALOG.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []
    return []


def _save_user_catalog(entries: list[dict[str, Any]]) -> None:
    config.ensure_dirs()
    _USER_CATALOG.write_text(json.dumps(entries, indent=2), encoding="utf-8")


_CATALOG_IDS = {e["id"] for e in ALL_MODELS}


@memo.once
def all_entries() -> list[dict[str, Any]]:
    # Ein Nutzereintrag mit der ID eines festen Eintrags (etwa eine empfohlene LoRA, die vorher
    # ueber die Suche geladen wurde) tritt hinter den festen zurueck -- sonst stuende sie doppelt da.
    return ALL_MODELS + [_with_base(e) for e in _load_user_catalog() if e["id"] not in _CATALOG_IDS]


def _same_license(tag: str | None, license_: str | None) -> bool:
    """Meint die Lizenzangabe eines Repos („krea-2-community-license“) die Lizenz des Katalogmodells („Krea 2 Community License“)?"""
    def words(x: str | None) -> set[str]:
        return {w for w in re.split(r"[^a-z0-9]+", (x or "").lower()) if w and w != "license" and not re.fullmatch(r"v?\d+", w)}
    return len(words(tag)) >= 2 and words(tag) <= words(license_)


def _with_base(e: dict[str, Any]) -> dict[str, Any]:
    """Eigenes Modell mit fremder Diffusionsdatei (seit 1.15.0): Gespeichert ist nur, was anders ist. Text-Encoder, VAE, Ablauf
    und Vorgaben kommen jedes Mal frisch vom Katalogmodell `based_on`, Verbesserungen dort gelten damit auch hier."""
    if not e.get("based_on"):
        return e
    base = next((x for x in ALL_MODELS if x["id"] == e["based_on"]), None)
    if base is None:  # aus dem Katalog genommen: Der Eintrag bleibt sichtbar und löschbar, rechnet aber nicht mehr
        return {**e, "workflow": None}
    kept = [f for f in base["files"] if f["target"] != "diffusion_models" or f.get("optional")]
    parts = max(0.0, float(base.get("size_gb") or 0) - float(base.get("model_gb") or 0)) if base.get("model_gb") else 0.0
    own = float(e.get("model_gb") or 0)
    vram = float(base.get("vram_gb") or 0)
    if own and base.get("model_gb"):
        vram = max(4.0, round(vram + own - float(base["model_gb"])))
    features = {**(base.get("features") or {}), **(e.get("own_features") or {})}
    if base.get("features", {}).get("recommended") or (e.get("own_features") or {}).get("recommended"):
        features["recommended"] = {**(base.get("features", {}).get("recommended") or {}), **((e.get("own_features") or {}).get("recommended") or {})}
    # Kommerziell nur, wenn beide es erlauben: Eine Feinabstimmung bleibt an die Lizenz ihres Grundmodells gebunden. Nennt das
    # Repo dieselbe Lizenz („krea-2-community-license“), gilt das Urteil über das Grundmodell
    return {**base, **e, "kind": base["kind"], "family": base["family"], "workflow": base["workflow"], "files": e["files"] + kept,
            "commercial_ok": bool(base.get("commercial_ok")) and (bool(e.get("commercial_ok")) or _same_license(e.get("license"), base.get("license"))),
            "features": features, "vram_gb": vram, "size_gb": round(own + parts, 2), "pros": [], "cons": []}


def get_entry(model_id: str) -> dict[str, Any] | None:
    for e in all_entries():
        if e["id"] == model_id:
            return e
    return None


def file_path(f: dict[str, Any]) -> Path:
    """Zielpfad einer Modelldatei bzw. eines Snapshot-Ordners.

    Normalfall: ComfyUI sucht flach in models/<target>/, der Repo-Unterordner
    wird also abgeschnitten. Mit "as" laesst sich der Zielname erzwingen.

    Snapshot-Modus (`"snapshot": True`): das ganze Repo landet als Ordner unter
    data/models/<target>/ -- noetig fuer Worker, die from_pretrained() nutzen.

    "local" (seit 1.15.0): Datei des Nutzers irgendwo auf diesem PC (own_models), nie verschieben oder loeschen.
    """
    if f.get("local"):
        return Path(f["local"])
    if f.get("snapshot"):
        return config.MODELS_DIR / f["target"]
    name = f.get("as") or Path(f["file"]).name
    if remote.active() and remote_models.rel(f):
        # Rechnet eine Remote-GPU, liegt die Datei dort. Dieser Pfad ist nur ein Name zum Vergleichen (geteilte Dateien),
        # auf diesem PC gibt es ihn nicht; ob sie da ist, sagt file_there
        return config.DATA_DIR / "remote" / "models" / f["target"] / name
    return config.COMFY_MODEL_DIR / f["target"] / name


# Diese Arten rechnen immer auf diesem PC (eigene Programme neben ComfyUI)
LOCAL_KINDS = {"3d", "speech", "singing", "talking_photo"}


def can_remote(entry: dict[str, Any]) -> bool:
    """Lässt sich dieses Modell auf eine Remote-GPU laden? Nur, was über ComfyUI läuft."""
    if entry.get("family") == "magi2":
        return False  # auf einem gemieteten Server nicht gemessen; 134 GB müssten erst dorthin
    return entry.get("kind") not in LOCAL_KINDS and all(remote_models.rel(f) for f in entry["files"])


def audio_here() -> bool:
    """Musik und Geräusche rechnen auf diesem PC, wenn dem gewählten Server jedes Tonmodell fehlt und hier eins liegt (seit
    1.12.1). Sie dauern hier Sekunden; bis dahin brach der Auftrag mit „Kein Audio-Modell installiert“ ab. Ist der Server
    ausdrücklich gemeint (remote.at: seine Modellliste, ein Download dorthin), gilt nur, was dort liegt."""
    if remote.pinned() or not remote.active():
        return False

    def look() -> bool:
        need = [[f for f in e["files"] if not f.get("optional")] for e in all_entries() if e.get("kind") == "audio" and can_remote(e)]
        if any(all(_file_installed(f) for f in files) for files in need):
            return False
        with remote.here():
            return any(all(_file_installed(f) for f in files) for files in need)
    return bool(memo.value("audio_here", look))


def _kinds_here() -> set[str]:
    """Modellarten, für die auf diesem PC gewählt wird, auch wenn ein Server rechnet."""
    return LOCAL_KINDS | ({"audio"} if audio_here() else set())


def runs_remote(entry: dict[str, Any]) -> bool:
    """Rechnet dieses Modell gerade auf einer Remote-GPU? Nur, was über ComfyUI läuft; Ton siehe audio_here."""
    return bool(remote.active()) and can_remote(entry) and not (entry.get("kind") == "audio" and audio_here())


def where(entry: dict[str, Any]) -> contextlib.AbstractContextManager[None]:
    """Karte, Speicher und Dateien des Rechners, auf dem dieses Modell rechnet."""
    return remote.here() if remote.active() and not runs_remote(entry) else contextlib.nullcontext()


def file_there(f: dict[str, Any]) -> bool:
    """Liegt die Datei dort, wo gerechnet wird (dieser PC oder die Remote-GPU)?"""
    return _file_installed(f)


def file_relevant(f: dict[str, Any]) -> bool:
    """Gilt diese Datei auf diesem Rechner? "min_compute"/"max_compute" (seit 1.9.11 bzw. 1.9.12) beschränken eine
    optionale Datei auf NVIDIA in diesem Bereich der Rechenfähigkeit, "max_ram_gb"/"max_vram_gb" (1.9.12) auf Rechner
    mit höchstens so viel Arbeits- bzw. Grafikspeicher: etwa die NVFP4-Fassung von MiniMax für tela auf Blackwell (12.0)
    und seine INT4-Fassung auf RTX 30/40 mit höchstens 32 GB Arbeitsspeicher (minimax.TELA_INT4_LIMITS). "tela" (1.13.0): nur,
    wenn MiniMax hier gerade mit tela rechnet. "second_card" (1.16.0): nur, wenn eine zweite Karte die Prompts liest und die
    große Fassung dort nicht hineinpasst. Wo sie nicht gilt, lädt der Download sie nicht, sie fehlt nicht als
    Zusatzfunktion, und tela nimmt sie nicht."""
    lo, hi = f.get("min_compute"), f.get("max_compute")
    if lo or hi:
        cap = gpu.compute_cap()
        if gpu.vendor() != "nvidia" or cap is None:
            return False
        if (lo and cap < float(lo)) or (hi and cap >= float(hi)):
            return False
    if f.get("max_ram_gb"):
        ram = gpu.ram_gb()
        if ram is None or ram > float(f["max_ram_gb"]):
            return False
    if f.get("max_vram_gb"):
        vram = (gpu.detect() or {}).get("vram_total_gb")
        if not vram or float(vram) > float(f["max_vram_gb"]):
            return False
    if f.get("tela"):
        from . import tela
        return tela.active()
    if f.get("second_card"):
        from . import jobs
        card = gpu.second_card("text")
        return card is not None and (card.get("vram_total_gb") or 0) < jobs.UPSAMPLER_NEED_GB["int8"]
    return True


SNAPSHOT_PARTIAL = ".nvai-unvollstaendig"


def _file_installed(f: dict[str, Any]) -> bool:
    if remote.active() and remote_models.rel(f):
        return remote_models.size(f) is not None
    p = file_path(f)
    if f.get("snapshot"):
        # Ein Ordner allein sagt nichts -- die Marker-Datei entscheidet. Solange der Download läuft oder abgebrochen ist,
        # liegt SNAPSHOT_PARTIAL darin (seit 1.9.16): config.json kommt als Erstes, das Modell galt vorher als geladen
        return (p / f.get("check", "config.json")).exists() and not (p / SNAPSHOT_PARTIAL).exists()
    return p.exists()


def _size_gb(p: Path) -> float:
    if p.is_dir():
        total = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    elif p.is_file():
        total = p.stat().st_size
    else:
        return 0.0
    return round(total / 1024**3, 2)


def entry_files(entry: dict[str, Any]) -> list[ModelFile]:
    out = []
    for f in entry["files"]:
        p = file_path(f)
        installed = _file_installed(f)
        far = remote_models.size(f)
        if f.get("optional") and not installed and not file_relevant(f):
            continue  # gilt hier nicht (seit 1.9.12): sonst bot „Zusätze laden“ eine Datei an, die hier nie lädt
        out.append(ModelFile(
            repo=f["repo"], file=f.get("local") or f.get("file") or f"{f['target']}/ (ganzes Repo)",
            target=f["target"],
            installed=installed, local_path=str(p) if installed and far is None else None,
            size_gb=(round(far / 1024**3, 2) if far is not None else _size_gb(p)) if installed else None,
            optional=f.get("optional"),
        ))
    return out


def is_installed(entry: dict[str, Any]) -> bool:
    """Alle Pflichtdateien da. Optionale ("optional": Name der Funktion) schalten nur eine
    Zusatzfunktion frei, etwa das Detail-IC-LoRA fuer DFR bei LTX-2.5 -- das liegt in einem eigenen
    Repo mit eigener Freigabe auf Hugging Face; ohne sie soll das Modell trotzdem laufen."""
    with where(entry):
        return all(_file_installed(f) for f in entry["files"] if not f.get("optional"))


def optional_status(entry: dict[str, Any]) -> dict[str, bool]:
    """Je Zusatzfunktion: sind ihre optionalen Dateien da?"""
    out: dict[str, bool] = {}
    for f in entry["files"]:
        if f.get("optional") and file_relevant(f):
            out[f["optional"]] = out.get(f["optional"], True) and _file_installed(f)
    return out


def _hardware_limits(feats: dict[str, Any]) -> None:
    """Beschleuniger mit Mindest-Architektur (features.min_compute: Name -> CUDA compute capability, etwa sol-attn 8.0)
    gelten nur auf passenden NVIDIA-Karten; auf aelteren Karten und auf AMD fallen sie aus der Auswahl
    (sparse_attention, int8_attention) und aus der Empfehlung (recommended). Ausnahme seit 1.6.0: INT8-Attention auf
    Radeons mit Matrix-Einheiten, wenn der Testschalter in comfy_start.json sie freigibt (hardware.amd_int8_attention)."""
    from . import hardware
    need = feats["min_compute"]
    cap = gpu.compute_cap()
    amd_int8 = cap is None and "int8_attention" in need and hardware.amd_int8_attention()

    def ok(name: str) -> bool:
        if name == "int8_attention" and amd_int8:
            return True
        return name not in need or (cap is not None and cap >= float(need[name]))

    feats["sparse_attention"] = [m for m in feats.get("sparse_attention") or [] if ok(m)]
    if feats.get("int8_attention") and not ok("int8_attention"):
        feats["int8_attention"] = False
    rec = dict(feats.get("recommended") or {})
    if rec.get("sparse_attention") and rec["sparse_attention"] not in feats["sparse_attention"]:
        rec.pop("sparse_attention")
    if rec.get("int8_attention") and not feats.get("int8_attention"):
        rec.pop("int8_attention")
    feats["recommended"] = rec


# LTX-2.5 auf einer Radeon mit ROCm (seit 1.6.0): 1280 x 704 ohne DFR vorwählen statt 1080p mit DFR
RADEON_LTX_SIZE = [1280, 704]


def _radeon_presets(entry: dict[str, Any], feats: dict[str, Any]) -> dict[str, Any]:
    """Vorwahl für Radeons mit ROCm: LTX-2.5 in 1280 x 704 und ohne DFR. Die Vorwahl 1080p mit DFR ist auf der
    Referenzkarte gemessen (bis 1.9.16 rund 330 s für 5 s, 15,5 bis 15,8 von 16 GB; seit 1.10.0 240 s, 14,9 GB). Auf einer RX 9060 XT 16 GB
    brauchten 5 s in 1280 x 704 schon rund 6 min, und bei einem 1080p-Video stürzte Windows bei 66 % ab
    (PFN_LIST_CORRUPT; GitHub-Issue #5, 4.12.2026). 1080p bleibt dort wählbar, nur nicht vorgewählt; unter 1080p
    empfiehlt die Oberfläche ohnehin das Hochskalieren."""
    rec = feats.get("recommended") or {}
    size = rec.get("size") or []
    if (entry.get("family") != "ltx25" or entry.get("engine") == "sdcpp" or len(size) != 2
            or size[0] * size[1] <= RADEON_LTX_SIZE[0] * RADEON_LTX_SIZE[1]
            or gpu.vendor() != "amd" or gpu.cpu_mode()):
        return feats
    feats = dict(feats)
    feats["recommended"] = {**rec, "size": list(RADEON_LTX_SIZE), "quality": "standard"}
    # Größer als das läuft auf Radeons noch nicht sicher durch: Generieren warnt unter der Formatwahl (seit 1.6.2),
    # Agenten lesen es aus list_models
    feats["size_caution"] = {"max": list(RADEON_LTX_SIZE)}
    # Entwurf und Final wären hier dasselbe Format; bis 1.9.15 bot das Studio „⇧ Final“ in 1080p mit DFR an
    feats.pop("draft_final", None)
    return feats


# LTX-2.5: wie viel Fläche mal Bilder in den Grafikspeicher passt (seit 1.10.0, mit comfy.share_ltx_times). Gemessen am
# 23.12.2026 mit NVFP4 auf der RTX 5060 Ti, ComfyUI für kleinere Karten auf deren Speicher begrenzt: DFR in 1920 × 1088
# braucht mit 121 Bildern im schweren Schritt 8,0 GB über der Grundlast, lief mit 12 GB in 263 s und mit 16 GB bis 193
# Bilder (8 s, 522 s); 241 Bilder lagerten aus. Standard: mit 16 GB liefen 241 Bilder (10 s), 289 lagerten aus; mit 8 GB
# liefen 121 (193 s). Vor 1.10.0 lagerte schon ein 5-s-Clip mit DFR auf 16 GB teilweise und auf 12 GB ganz aus.
# Je Qualität: Megapixel mal Bilder je GB, und was vom Speicher vorher abgeht (Gerade durch die Messpunkte)
LTX_MP_FRAMES = {"dfr": (31.0, 1.8), "standard": (30.6, -0.8)}
# Mit den eigenen Blöcken (seit 1.16.0, NVIDIA ab RTX 30, hardware.ltx_way) braucht der schwere Schritt weniger Speicher.
# Gemessen am 1.1.2027 in 1920 × 1088 bei voller Last, ein Teil der Karte belegt wie mit Monitor und Browser:
# 16 GB (RTX 5060 Ti): 20 s DFR in 566 s, 1,5 GB belegt
# 12 GB (dieselbe Karte, 5 GB gesperrt): 15 s DFR in 398 s
# 8 GB (RTX 4060, Datei W4A8): 10 s DFR in 418 s, 15 s Standard in 479 s, 1,2 GB belegt
# DFR: Gerade durch 16 und 8 GB, 12 GB liegt darauf; Standard braucht rund 0,63-mal so viele Punkte wie DFR
# Unter 7,5 GB ungemessen, dort gilt die alte Gerade
LTX_MP_FRAMES_OWN = {"dfr": (63.6, 0.05), "standard": (31.9, -15.75)}
# DFR mit 48 B/s: Die dritte Stufe hält die doppelten Bilder und die Keyframes der zweiten, bei 5 s in 1080p 93.840 statt 51.000 Punkte
LTX_48_LOAD = 1.85
LTX_FREE_GB = 23.0                                # ab hier keine Grenze: ungemessen, 5 bis 10 s passen sicher
SMALL_LTX_1080_GB = 7.5
SMALL_LTX_SIZE = [1280, 704]


def ltx_mp_frames(vram: float | None, model_id: str = "", own: bool = True) -> dict[str, int] | None:
    """Größtes Produkt aus Megapixeln und Bildern je Qualität, mit dem LTX-2.5 nicht in den Arbeitsspeicher ausweicht.
    own=False: ohne die eigenen Rechenkerne, sie brauchen weniger Grafikspeicher als ComfyUIs Weg."""
    from . import hardware
    if not vram or vram >= LTX_FREE_GB:
        return None
    lines = LTX_MP_FRAMES_OWN if own and vram >= SMALL_LTX_1080_GB and hardware.ltx_way(model_id) else LTX_MP_FRAMES
    most = {k: max(0, int((vram - base) * per)) for k, (per, base) in lines.items()}
    return {**most, "dfr48": int(most["dfr"] / LTX_48_LOAD)}


def ltx_limit(quality: Any, temporal: Any) -> str:
    """Welche der Grenzen in features.mp_frames für einen Auftrag gilt."""
    return "standard" if quality != "dfr" else "dfr48" if temporal else "dfr"


def ltx_fits(feats: dict[str, Any], p: dict[str, Any]) -> dict[str, int]:
    """Die Grenzen aus features für einen Auftrag: Wählt er die eigenen Rechenkerne ab (own_kernels), gelten die engeren."""
    return (p.get("own_kernels") is False and feats.get("mp_frames_plain")) or feats.get("mp_frames") or {}


def _small_card_presets(entry: dict[str, Any], feats: dict[str, Any]) -> dict[str, Any]:
    """LTX-2.5 auf NVIDIA-Karten: features.mp_frames nennt die Grenze dieser Karte (Hinweise in Generieren und Studio).
    Passt die Vorwahl (1080p mit DFR, 5 s) nicht hinein (RTX 20 unter 10 GB, ab RTX 30 unter 8 GB): ohne DFR, ab 8 GB in
    1080p, darunter 1280 × 704. DFR bleibt wählbar (dfr_caution); „⇧ Final“ rechnet dort 1080p Standard."""
    rec = feats.get("recommended") or {}
    vram = gpu.vram_gb()
    fits = ltx_mp_frames(vram, entry["id"])
    if (entry.get("family") != "ltx25" or entry.get("engine") == "sdcpp" or not vram or not fits
            or gpu.vendor() != "nvidia" or gpu.cpu_mode()):
        return feats
    feats = dict(feats)
    feats["mp_frames"] = fits
    plain = ltx_mp_frames(vram, entry["id"], own=False)
    if plain != fits:
        feats["mp_frames_plain"] = plain  # ohne die eigenen Rechenkerne (Auftrag mit own_kernels false)
    w, h = rec.get("size") or (0, 0)
    if rec.get("quality") != "dfr" or w * h / 1e6 * int(feats.get("default_frames") or 121) <= fits["dfr"]:
        return feats
    full_hd = vram >= SMALL_LTX_1080_GB
    feats["recommended"] = {**rec, "quality": "standard", **({} if full_hd else {"size": list(SMALL_LTX_SIZE)})}
    feats["dfr_caution"] = True
    feats["dfr_needs_gb"] = next((g for g in range(4, 24) if (ltx_mp_frames(g, entry["id"]) or fits)["dfr"] >= w * h / 1e6 * 121), 10)
    pair = feats.pop("draft_final", None)
    if pair and full_hd:
        feats["draft_final"] = {**pair, "final": {**pair["final"], "quality": "standard"}}
    return feats


def features_for(entry: dict[str, Any]) -> dict[str, Any]:
    """Was ein Modell beim Generieren kann, siehe _features_for; in einem Aufruf mit memo.scope je Eintrag einmal."""
    # Der Eintrag liegt mit im Gemerkten: Solange lebt er, und seine id() bekommt kein anderer
    return dict(memo.value(("features", id(entry)), lambda: (entry, _features_for(entry)))[1])


def _features_for(entry: dict[str, Any]) -> dict[str, Any]:
    """Was ein Modell beim Generieren kann -- abgeleitet aus seinem Workflow, ergaenzt um
    die Angaben im Katalogeintrag ("features").

    Schluessel:
      steps, cfg          Standardwerte des Workflows
      negative_prompt     wirkt der negative Prompt? Nur bei CFG > 1
      default_negative    greift, wenn keiner angegeben ist
      upsampler           baut ein Prompt-Upsampler den Prompt vorher aus (FLUX 3)
      references          wie viele Referenzbilder es nimmt (0 = keine)
      reference_kind      "style": Referenzen geben nur den Stil vor (Krea 2); sonst wird bearbeitet
      missing             Zusatzfunktion -> Hugging-Face-Seite, solange ihre optionalen Dateien fehlen
      bbox                Platzierung per Bounding-Box-Tabelle im Prompt
      img2img             Startbild + denoise
      mask                Inpainting mit mask_asset_id (laeuft ueber den Startbild-Pfad)
      hires               zweiter Durchgang sinnvoll
      text_rendering      Schrift im Bild gelingt
      sizes               zusaetzliche, fuer dieses Modell empfohlene Formate
      prompt_hint         Kurzanleitung zum Prompt, deutsch
      placeholder         Beispielprompt
      own_kernels         rechnet auf dieser Karte mit den eigenen Rechenkernen (Triton), je Auftrag abwählbar
    """
    wf = entry.get("workflow")
    if entry.get("kind") != "image" or wf not in workflows.IMAGE_WORKFLOWS:
        feats = dict(entry.get("features") or {})
        if entry.get("kind") == "video":  # Bildrate und Länge nennt jedes Videomodell (seit 1.9.16)
            if use := workflows.start_use(entry):
                feats["start_image"] = use  # „required“ oder „optional“; ohne: nimmt keins
            feats.setdefault("fps", workflows.video_fps(wf))
            feats.setdefault("default_frames", workflows.VIDEO_FRAMES.get(wf or "", 49))
            if wf in workflows.VIDEO_MAX_FRAMES:
                feats.setdefault("max_frames", workflows.VIDEO_MAX_FRAMES[wf])
        fixed = workflows.FIXED_SETTINGS.get(wf or "", ())
        if fixed:
            feats["fixed"] = list(fixed)
        # Zusatzfunktionen mit optionalen Dateien gelten nur, wenn die Dateien da sind; sonst steht
        # unter "missing" die Seite, auf der die Freigabe bzw. der Download wartet.
        for name, ok in optional_status(entry).items():
            feats[name] = bool(feats.get(name, True)) and ok
            if not ok:
                repo = next(f["repo"] for f in entry["files"] if f.get("optional") == name)
                feats.setdefault("missing", {})[name] = f"https://huggingface.co/{repo}"
        if i18n.lang() != "de" and feats.get("sizes"):
            feats["sizes"] = [s | {"label": i18n.tr_en(_SIZE_LABELS.get(s.get("label", ""), s.get("label", "")))}
                              for s in feats["sizes"]]
        if entry.get("kind") in ("video", "audio") and wf in workflows.DEFAULTS:
            # Wirkt der negative Prompt? Nur bei CFG > 1 (seit 1.9.16 auch hier; vorher stand das Feld bei LTX-2.5 und Stable
            # Audio 3, ohne etwas zu tun). Wan 2.2 A14B rechnet mit den Lightning-LoRAs mit CFG 1
            cfg = 1.0 if feats.get("lightning") else float(workflows.DEFAULTS[wf]["cfg"])
            feats["negative_prompt"] = "negative_prompt" not in fixed and cfg > 1.0
        if feats.get("min_compute"):
            _hardware_limits(feats)
        if entry.get("family") in ("ltx25", "longcat_avatar") and feats.get("sparse_attention"):
            from . import tela
            if not tela.comfy_current():  # Spark kennt ComfyUI erst ab 0.50
                feats["sparse_attention"] = []
                feats["recommended"] = {k: v for k, v in (feats.get("recommended") or {}).items() if k != "sparse_attention"}
        if entry.get("kind") == "lora" and entry.get("trained"):  # Vorgabe der Regler überall (seit 1.9.15)
            feats.setdefault("strength", loras.trained_strength(entry["trained"].get("settings")))
        # MiniMax „Final“ (1080p) auf Karten unter 24 GB: mit tela bis 7,3 s am Stück, mit ComfyUI ab 0.50 bis 10,1 s, davor 3 s.
        # Gemessen mit der Startbild-Fassung; bei der Referenz-Fassung verlängern die Bilder die Folge, dort bleibt die alte Grenze
        if (feats.get("draft_final") or {}).get("final_max_frames") and not feats.get("references"):
            from . import minimax, tela
            most = (minimax.TELA_FINAL_FRAMES if tela.handles(entry, "video")
                    else minimax.COMFY_FINAL_FRAMES if tela.comfy_refines() else None)
            if most:  # darüber: tela teilt in Fenster (das Bild kann springen), ComfyUI ist dort nicht gemessen
                feats["draft_final"] = feats["draft_final"] | {
                    "final_max_frames": most, "final_beyond": "jump" if tela.handles(entry, "video") else "unmeasured"}
        if "refine" in feats:
            _minimax_refine(entry, feats)
        # LTX in ComfyUI: Kompression des Startbilds wählbar (seit 1.9.2), Vorgabe workflows.LTX_IMG_COMPRESSION
        if wf in ("ltx25", "ltx23"):
            feats.setdefault("img_compression", workflows.LTX_IMG_COMPRESSION)
        # Entwurf aus der ersten Stufe, „Final“ rechnet dort weiter (seit 1.10.0, drafts.py; MiniMax H3: _minimax_refine)
        if wf == "ltx25":
            feats["draft_stage"] = True
        return _own_kernels(entry, _vulkan_presets(entry, _radeon_presets(entry, _small_card_presets(entry, feats))))
    d = workflows.defaults_for(wf)
    base: dict[str, Any] = {
        "steps": d["steps"], "cfg": d["cfg"], "negative_prompt": d["cfg"] > 1.0,
        "default_negative": workflows.DEFAULT_NEGATIVES.get(wf, ""),
        "upsampler": False, "references": 0, "bbox": False,
        "img2img": True, "hires": True, "text_rendering": False, "sizes": [],
        "prompt_hint": "", "placeholder": "",
    }
    merged = base | (entry.get("features") or {})
    if wf in workflows.FIXED_SETTINGS:  # was dieser Weg fest vorgibt: kein Feld dafür
        merged["fixed"] = list(workflows.FIXED_SETTINGS[wf])
    # Zusatzfunktionen mit optionalen Dateien (seit 0.5.10: Stil-Referenz fuer Krea 2) gelten erst,
    # wenn die Dateien da sind; "with_optional" sagt, was sie freischalten. Fehlen sie, steht unter
    # "missing" die Seite, von der sie kommen (Laden: das Modell unter "Modelle" erneut laden).
    extra = merged.pop("with_optional", {})
    for name, ok in optional_status(entry).items():
        merged[name] = ok
        if ok:
            merged |= extra.get(name, {})
        else:
            repo = next(f["repo"] for f in entry["files"] if f.get("optional") == name)
            merged.setdefault("missing", {})[name] = f"https://huggingface.co/{repo}"
    # Masken (Inpainting): True laeuft ueber denselben Startbild-Pfad wie Bild-zu-Bild.
    # "reference" (seit 0.5.6): Bearbeitungsmodelle wie FLUX 3 fuellen ueber ein grau markiertes
    # Referenzbild, NVAI-open richtet das Ergebnis aus (jobs._prepare_inpaint_reference). Getestet mit
    # FLUX 3; die anderen Bearbeitungsmodelle stehen im Katalog ausdruecklich auf False.
    merged.setdefault("mask", "reference" if merged.get("references") else bool(merged.get("img2img")))
    # Outpainting: "reference" (Bearbeitungsmodell, nahtlos), "mask" (Qwen u. a., oft mit
    # Kante am alten Bildrand) oder None. Siehe jobs._prepare_outpaint.
    merged.setdefault("outpaint", "reference" if merged.get("references") else
                      "mask" if merged.get("mask") else None)
    if i18n.lang() != "de" and merged.get("sizes"):
        merged["sizes"] = [s | {"label": i18n.tr_en(_SIZE_LABELS.get(s.get("label", ""), s.get("label", "")))}
                           for s in merged["sizes"]]
    # Aufbau nach Vorlage (seit 1.11.0): das ControlNet dieser Familie, ob es geladen ist und ob es Haltungen lesen kann
    if cn := controlnet_for(entry):
        merged["controlnet"] = {"model_id": cn["id"], "installed": is_installed(cn), "pose": optional_status(cn).get("pose", False)}
    return _own_kernels(entry, _vulkan_presets(entry, merged))


def _own_kernels(entry: dict[str, Any], feats: dict[str, Any]) -> dict[str, Any]:
    """features.own_kernels (seit 1.19.0): Dieses Modell rechnet hier mit eigenen Rechenkernen, der Schalter dafür gehört in die Feineinstellung."""
    from . import own_kernels
    return {**feats, "own_kernels": True} if own_kernels.offered(entry) else feats


def controlnet_for(entry: dict[str, Any] | None) -> dict[str, Any] | None:
    """Das ControlNet zu einem Bildmodell („Aufbau nach Vorlage“), None, wenn es keins nimmt."""
    if entry is None or entry.get("kind") != "image" or entry.get("workflow") not in workflows.CONTROLNET_WORKFLOWS:
        return None
    return next((e for e in catalog.CONTROLNET_MODELS if e.get("family") == entry.get("family")), None)


def _minimax_refine(entry: dict[str, Any], feats: dict[str, Any]) -> None:
    """„Bestes Bild“ von MiniMax H3 (seit 1.9.15): rechnet mit tela oder ComfyUI ab 0.50 und nur mit beiden Zusatzdateien (oben
    in features_for schon geprüft). Dann stehen seine Formate vorn, „Final“ nimmt es, und vorgewählt ist es, wenn der
    Arbeitsspeicher reicht (im Lauf waren 30 bis 37 GB belegt)."""
    from . import minimax, tela
    if not tela.refine_here(entry):
        feats["refine"] = False
        feats["missing"] = {k: v for k, v in (feats.get("missing") or {}).items() if k != "refine"}
    if not feats["refine"]:
        return
    feats["draft_stage"] = tela.draft_ok(entry)  # Entwurf = erster Durchgang, „Final“ rechnet nur den zweiten (seit 1.10.0)
    labels = [s if i18n.lang() == "de" else s | {"label": i18n.tr_en(_SIZE_LABELS.get(s["label"], s["label"]))}
              for s in minimax.REFINE_SIZES]
    feats["sizes"] = labels + list(feats.get("sizes") or [])
    best = minimax.REFINE_SIZES[0]
    if feats.get("draft_final"):
        feats["draft_final"] = feats["draft_final"] | {"final": {"w": best["w"], "h": best["h"], "quality": "refine"}}
    ram = gpu.ram_gb()
    if ram is None or ram >= minimax.REFINE_MIN_RAM_GB:
        feats["recommended"] = {**(feats.get("recommended") or {}), "size": [best["w"], best["h"]], "quality": "refine"}


def _vulkan_presets(entry: dict[str, Any], feats: dict[str, Any]) -> dict[str, Any]:
    """Karten ohne CUDA/ROCm mit Vulkan-Engine: eigene Vorgaben (catalog.VULKAN_RECOMMENDED; Generieren setzt sie beim
    Modellwechsel, Studio und MCP fuer offene Angaben), und was die Engine nicht kann, faellt aus der Auswahl. Auf NVIDIA
    mit sd.cpp (Wahl unter „Deine Hardware“) bleibt alles sichtbar: was sd.cpp fehlt, rechnet dort ComfyUI
    (sdcpp.handles)."""
    rec = catalog.VULKAN_RECOMMENDED.get(entry.get("id", ""))
    if rec is None:
        return feats
    from . import sdcpp
    # Radeon mit ROCm und 8 GB (seit 1.5.0): die GGUF-Modelle rechnen dort auch über Vulkan, mit denselben Vorgaben
    gguf_here = entry.get("engine") == "sdcpp" and sdcpp.gguf_card()
    if not gguf_here and (not gpu.cpu_mode() or not sdcpp.active()):
        return feats
    feats = dict(feats)
    preset = dict(rec)
    large = catalog.VULKAN_LARGE.get(entry["id"])
    if large and (gpu.vram_gb() or 0) >= large[0]:
        preset.update(large[1])
    frames = preset.pop("frames", None)
    if frames:
        feats["default_frames"] = frames
    feats["recommended"] = {**(feats.get("recommended") or {}), **preset}
    if feats.get("controlnet"):
        feats["controlnet"] = False
    return feats


def _custom_texts(entry: dict[str, Any]) -> dict[str, Any]:
    """Texte eines selbst hinzugefuegten Modells -- erst bei der Ausgabe in der Sprache der
    Anfrage erzeugt, damit sie nicht in der Sprache der Registrierung haengen bleiben."""
    repo = entry["files"][0]["repo"]
    if entry.get("based_on") or repo == own_models.LOCAL:
        return _own_texts(entry)
    manual = entry.get("best_for") == "manuell hinzugefügt"
    texts: dict[str, Any] = {
        "best_for": t("manuell hinzugefügt", "added manually") if manual
        else t("von Hugging Face hinzugefügt", "added from Hugging Face"),
        "description": t(f"Aus der Suche hinzugefügt: https://huggingface.co/{repo}\n\n"
                         "Die Lizenz bitte im Repo prüfen, bevor Bilder veröffentlicht werden.",
                         f"Added from the search: https://huggingface.co/{repo}\n\n"
                         "Please check the license in the repo before publishing images."),
        "cons": [t("Nicht von NVAI-open getestet; die Lizenz steht nur im Repo",
                   "Not tested by NVAI-open; the license is only stated in the repo")],
    }
    if entry.get("kind") == "lora":
        base = loras.BASES.get(entry["family"], entry["family"])
        source = entry.get("source_url") or f"https://huggingface.co/{repo}"
        texts.update({
            "best_for": t(f"LoRA für {base}", f"LoRA for {base}"),
            "description": t(f"LoRA für {base}, hinzugefügt aus {source}\n\nDie Lizenz bitte dort "
                             "prüfen, bevor Ergebnisse veröffentlicht werden.",
                             f"LoRA for {base}, added from {source}\n\nPlease check the license "
                             "there before publishing results."),
            "cons": [t("Nicht von NVAI-open getestet; die Lizenz steht nur an der Quelle",
                       "Not tested by NVAI-open; the license is only stated at the source")],
        })
        if entry.get("uploaded"):
            # Vom Rechner hinzugefuegt (seit 0.5.24), meist selbst trainiert: kein Repo, keine Quelle
            name = entry["files"][0]["file"]
            texts.update({
                "best_for": t(f"Eigene LoRA für {base}", f"Own LoRA for {base}"),
                "description": t(
                    f"Vom Rechner hinzugefügt: {name}. Für Ergebnisse gilt die Lizenz des Grundmodells; stammt "
                    "die Datei aus dem Netz, auch die Lizenz von dort.",
                    f"Added from this computer: {name}. Results fall under the license of the base model; if "
                    "the file comes from the web, also under its license there."),
                "cons": [t("Nicht von NVAI-open getestet", "Not tested by NVAI-open")],
                "license": t("eigene Datei", "own file"),
            })
        expert = lora_expert(entry)
        if expert in ("high", "low"):
            texts["best_for"] += t(f", nur {expert.capitalize()}-Noise-Experte",
                                   f", {expert} noise expert only")
    if entry.get("license") == "siehe Repo":
        texts["license"] = t("siehe Repo", "see repo")
    if entry.get("family") == "sd15":
        texts["features"] = (entry.get("features") or {}) | {"prompt_hint": t(
            "SD 1.5 ist auf 512 × 512 trainiert; größere Formate erzeugen doppelte Motive.",
            "SD 1.5 is trained on 512 × 512; larger sizes produce duplicated subjects.")}
    return texts


def _own_texts(entry: dict[str, Any]) -> dict[str, Any]:
    """Texte eines eigenen Modells (own_models): Datei auf diesem PC oder Diffusionsmodell aus einem Repo"""
    f = entry["files"][0]
    here = f["repo"] == own_models.LOCAL
    base = next((e for e in ALL_MODELS if e["id"] == entry.get("based_on")), None)
    shown = localized(base) if base else {}
    where = t(f"Datei auf diesem PC: {f.get('local')}. NVAI-open liest sie dort und verschiebt oder löscht sie nie.",
              f"File on this PC: {f.get('local')}. NVAI-open reads it there and never moves or deletes it.") if here else t(
        f"Von https://huggingface.co/{f['repo']}", f"From https://huggingface.co/{f['repo']}")
    label = shown.get("name", "")
    out: dict[str, Any] = {
        "best_for": (t(f"Eigenes Modell, Aufbau wie {label}", f"Own model, built like {label}") if base else
                     t("Eigenes Modell auf diesem PC", "Own model on this PC")),
        "description": where + (t(f"\n\nText-Encoder, VAE, Ablauf und Voreinstellungen kommen von „{label}“. Passen Schritte oder CFG nicht, "
                                  "stehen die richtigen Werte meist auf der Modellseite.",
                                  f"\n\nThe text encoder, VAE, workflow and presets come from “{label}”. If steps or CFG don't fit, the "
                                  "right values are mostly on the model's page.") if base else ""),
        "cons": [t("Nicht von NVAI-open getestet; Lizenz bitte an der Quelle prüfen", "Not tested by NVAI-open; please check the license at its source")],
        "license": t("Lizenz an der Quelle prüfen", "check the license at its source") if entry.get("license") in ("siehe Repo", "siehe Quelle", "", None) else entry["license"],
    }
    if entry.get("kind") == "lora":
        out["best_for"] = t(f"Eigene LoRA für {loras.BASES.get(entry['family'], entry['family'])}", f"Own LoRA for {loras.BASES.get(entry['family'], entry['family'])}")
    if base:
        feats = {**(shown.get("features") or {}), **(entry.get("own_features") or {})}
        out |= {"features": feats | {"recommended": entry["features"]["recommended"]} if entry["features"].get("recommended") else feats}
        out |= {k: shown[k] for k in ("warning", "license_badge", "output_badge") if shown.get(k)}
    return out


def display_name(entry: dict[str, Any]) -> str:
    """Modellname in der Sprache der Anfrage -- fuer Meldungen, Fortschritt und Asset-Meta."""
    return localized(entry)["name"]


def localized(entry: dict[str, Any]) -> dict[str, Any]:
    """Katalogeintrag in der Sprache der Anfrage. catalog.py ist die deutsche Quelle,
    catalog_en.py liefert die englischen Texte; was dort fehlt, bleibt deutsch. Chinesisch und
    Franzoesisch (seit 0.5.39) uebersetzen die englischen Texte ueber das Sprachpaket."""
    if entry.get("custom"):
        return entry | _custom_texts(entry)
    if i18n.lang() == "de":
        return entry
    over = _EN.get(entry["id"])
    if not over:
        return entry
    out = dict(entry)
    for key in ("name", "best_for", "description", "pros", "cons", "warning", "license", "license_badge",
                "output_badge"):
        if key in over:
            out[key] = over[key]
    if "features" in over:
        out["features"] = (entry.get("features") or {}) | over["features"]
    if i18n.lang() in i18n.PACK_LANGUAGES:
        for key in _PACK_FIELDS:
            if isinstance(v := out.get(key), str):
                out[key] = i18n.tr_en(v)
            elif isinstance(v, list):
                out[key] = [i18n.tr_en(x) if isinstance(x, str) else x for x in v]
        feats = out.get("features") or {}
        if any(isinstance(feats.get(k), str) for k in _PACK_FEATURES):
            out["features"] = feats | {k: i18n.tr_en(feats[k]) for k in _PACK_FEATURES if isinstance(feats.get(k), str)}
    return out


# Felder mit englischem Text aus catalog_en, die das Sprachpaket kennt (packaging/tools/langpacks.py: CATALOG_*);
# Modell- und Lizenznamen bleiben.
_PACK_FIELDS = ("best_for", "description", "pros", "cons", "warning", "license_badge", "output_badge")
_PACK_FEATURES = ("prompt_hint", "tested")


def installed_files() -> set[Path]:
    """Alle Dateien, die ein vollstaendig installiertes Modell braucht (aufgeloeste Pfade)."""
    keep: set[Path] = set()
    upsampler_in_use = False
    for e in all_entries():
        if is_installed(e):
            for f in e["files"]:
                with contextlib.suppress(OSError), where(e):
                    keep.add(file_path(f).resolve())
                upsampler_in_use |= "prompt_upsampler" in f.get("file", "")
    if upsampler_in_use:
        # Die Upsampler-Fassungen sind austauschbar (jobs.prompt_upsampler waehlt nach Karte); die
        # kleine w4a8 gehoert im Katalog zu flux3-klein-int8 und waere sonst ein "Rest".
        for e in all_entries():
            for f in e["files"]:
                if "prompt_upsampler" in f.get("file", "") and _file_installed(f):
                    with contextlib.suppress(OSError):
                        keep.add(file_path(f).resolve())
    return keep


def own_leftovers(entry: dict[str, Any], shared: set[Path]) -> list[Path]:
    """Was von einem nicht vollstaendigen Modell wirklich ihm allein gehoert: vorhandene Dateien,
    die kein installiertes Modell braucht, und Download-Fragmente (*.incomplete).

    Geteilte Dateien (Text-Encoder, VAE eines installierten Modells) zaehlen nicht. Vorher galt
    jedes Modell mit irgendeiner vorhandenen Datei als "unvollstaendig"; das Aufraeumen durfte die
    geteilten Dateien zu Recht nicht loeschen, meldete aber trotzdem "aufgeraeumt" -- und beim
    naechsten Mal dieselben Modelle wieder (Nutzermeldung 23.10.2026).
    """
    out: list[Path] = []
    for f in entry["files"]:
        p = file_path(f)
        with contextlib.suppress(OSError):
            if _file_installed(f) and p.resolve() not in shared:
                out.append(p)
        if not f.get("snapshot") and p.parent.exists():
            out.extend(p.parent.glob(f"{p.stem}*.incomplete"))
    return out


def to_info(entry: dict[str, Any], favorites: set[str] | None = None,
            shared: set[Path] | None = None) -> ModelInfo:
    with where(entry):
        return _to_info(entry, favorites, shared)


def _to_info(entry: dict[str, Any], favorites: set[str] | None, shared: set[Path] | None) -> ModelInfo:
    files = entry_files(entry)
    installed = all(f.installed for f in files if not f.optional)
    partial = False
    if not installed:
        partial = bool(own_leftovers(entry, installed_files() if shared is None else shared))
    favs = get_favorites() if favorites is None else favorites
    text = localized(entry)
    return ModelInfo(
        favorite=entry["id"] in favs,
        id=entry["id"],
        name=text["name"],
        kind=entry["kind"],
        family=entry["family"],
        workflow=entry.get("workflow"),
        files=files,
        size_gb=entry["size_gb"],
        vram_gb=entry.get("vram_gb", 0),
        license=text["license"],
        commercial_ok=entry["commercial_ok"] or (
            bool(entry.get("custom")) and commercial_from_license(entry.get("license"))),
        warning=text.get("warning", ""),
        license_badge=text.get("license_badge", ""),
        output_badge=text.get("output_badge", ""),
        # Lizenzname aus dem Katalog (nicht übersetzt): eine Bestätigung gilt für alle Modelle dieser Lizenz
        license_confirmed=bool(entry.get("license_badge")) and entry.get("license", "") in get_licenses(),
        best_for=text.get("best_for", ""),
        description=text.get("description", ""),
        pros=text.get("pros", []),
        cons=text.get("cons", []),
        installed=installed,
        partially_installed=partial,
        remote=(remote.active() or {}).get("name", "") if runs_remote(entry) else "",
        instead="" if installed else (version_there(entry) or {}).get("id", ""),
        disk_gb=round(sum(f.size_gb or 0 for f in files), 2),
        runnable=installed and entry.get("workflow") is not None,
        fits_vram=_fits(entry),
        features=features_for(text),
        lora_bases=list(loras.bases_for(entry)),
        trigger=entry.get("trigger", ""),
        source_url=entry.get("source_url", ""),
        components=parts.for_entry(entry),  # Lizenzen der mitgeladenen Teile (seit 1.8.3, components.py)
        custom=bool(entry.get("custom")) and entry["id"] not in _CATALOG_IDS,
        uploaded=bool(entry.get("uploaded")),
        local=any(f.get("local") for f in entry["files"]),
        based_on=entry.get("based_on"),
        trained=entry.get("trained"),
        expert=lora_expert(entry),
        **gpu_advice(entry),
        **content.lookup(entry["id"]),
        **gated_info(entry, installed),
    )


# ------------------------------------------------------------ Gesperrte Repos (seit 0.5.12)

_ACCESS: dict[tuple[str, str], tuple[float, str]] = {}
# Laufende Abfragen je Repo. Bei langsamem Hugging Face wartete die Modellliste bis 0.5.39 bis zu 8 s je Repo
# nacheinander; jetzt hoechstens _ACCESS_WAIT ab Beginn der Abfrage, der Rest laeuft im Hintergrund weiter.
_ACCESS_RUNNING: dict[tuple[str, str], tuple[float, threading.Event]] = {}
_ACCESS_LOCK = threading.Lock()
_ACCESS_WAIT = 1.5


def gated_info(entry: dict[str, Any], installed: bool) -> dict[str, Any]:
    """Gesperrte Repos der Pflichtdateien und je Repo der Zugriffsstand. Schon geladene Modelle prüft es nicht."""
    repos = sorted({f["repo"] for f in entry.get("files", [])
                    if not f.get("optional") and f.get("repo") in catalog.GATED_REPOS})
    if not repos:
        return {}
    probe = {f["repo"]: f for f in entry["files"] if f.get("repo") in repos}
    access = {} if installed else {r: gated_access(r, probe[r]["file"]) for r in repos}
    return {"gated_repos": repos, "gated_access": access}


def gated_access(repo: str, file: str) -> str:
    """Hat der hinterlegte Token Zugriff auf `repo`? Fragt eine Datei des Repos per HEAD ab (ohne sie zu laden):
    Weiterleitung oder 200 = "granted", 401/403 = "missing". Ohne Token "no_token", bei Netzfehlern "unknown".
    Ergebnisse gelten 10 Minuten, fehlender Zugriff nur 20 Sekunden (die Freigabe kommt sofort nach der Zustimmung).
    Antwortet Hugging Face nicht schnell, gilt der letzte bekannte Stand, sonst "unknown"."""
    import hashlib

    token = hf_token()
    if not token:
        return "no_token"
    key = (hashlib.sha256(token.encode()).hexdigest()[:16], repo)
    with _ACCESS_LOCK:
        hit = _ACCESS.get(key)
        if hit and time.time() - hit[0] < (600 if hit[1] == "granted" else 20):
            return hit[1]
        run = _ACCESS_RUNNING.get(key)
        if run is None:
            run = _ACCESS_RUNNING[key] = (time.monotonic(), threading.Event())
            threading.Thread(target=_probe_access, args=(key, repo, file, token, run[1]), daemon=True,
                             name="nvai-hf-access").start()
    run[1].wait(max(0.0, run[0] + _ACCESS_WAIT - time.monotonic()))
    hit = _ACCESS.get(key) or hit
    return hit[1] if hit else "unknown"


def _probe_access(key: tuple[str, str], repo: str, file: str, token: str, done: threading.Event) -> None:
    import httpx

    state = "unknown"
    try:
        r = httpx.head(f"https://huggingface.co/{repo}/resolve/main/{file}",
                       headers={"Authorization": f"Bearer {token}"}, follow_redirects=False, timeout=8)
        state = "granted" if r.status_code < 400 else "missing" if r.status_code in (401, 403) else "unknown"
    except (httpx.HTTPError, OSError):
        pass
    finally:
        with _ACCESS_LOCK:
            _ACCESS[key] = (time.time(), state)
            _ACCESS_RUNNING.pop(key, None)
        done.set()


def prefetch_access() -> None:
    """Beim Start im Hintergrund: alle noetigen Abfragen gleichzeitig anstossen, damit die Modellliste sie fertig
    vorfindet, statt sie beim ersten Oeffnen nacheinander zu machen."""
    if not hf_token():
        return
    todo = {f["repo"]: f["file"] for e in all_entries() if not is_installed(e) for f in e.get("files", [])
            if not f.get("optional") and f.get("repo") in catalog.GATED_REPOS}
    for repo, file in todo.items():
        threading.Thread(target=gated_access, args=(repo, file), daemon=True, name="nvai-hf-prefetch").start()


def _precision(entry: dict[str, Any]) -> str | None:
    """Rechenformat des Hauptmodells, aus den Dateinamen: nvfp4, fp8 oder int8."""
    # Optionale Dateien zählen nicht (seit 1.9.12): Die NVFP4-Fassung von tela im MiniMax-Eintrag machte dessen INT8
    # sonst zu „NVFP4“, und RTX 30/40 bekamen den falschen Hinweis „keine FP4-Einheiten“.
    names = " ".join(f["file"].lower() for f in entry.get("files", [])
                     if f.get("target") in ("diffusion_models", "checkpoints") and not f.get("optional"))
    if entry.get("precision"):  # eigene Modelle: aus dem Dateikopf (arch.precision), Namen sind dort frei gewählt
        return entry["precision"] if entry["precision"] in ("nvfp4", "fp8", "int8") else None
    for fmt in ("nvfp4", "fp8", "int8"):
        if fmt in names:
            return fmt
    return None


_VERSION = re.compile(r"-(nvfp4|int8|fp8|bf16|w4a8|fp16)(?=-|$)")


def _versions(entry: dict[str, Any]) -> list[dict[str, Any]]:
    """Die anderen Fassungen desselben Modells (NVFP4, INT8, FP8, bf16, W4A8), leer = es gibt nur diese eine. Bis 1.9.15
    hiess es auch bei Modellen mit einer einzigen Fassung „hier ist die INT8-Fassung gedacht“."""
    base = _VERSION.sub("", entry["id"])
    return [e for e in ALL_MODELS if e["id"] != entry["id"] and e.get("kind") == entry.get("kind")
            and _VERSION.sub("", e["id"]) == base]


def _version_label(entry: dict[str, Any]) -> str:
    """„INT8“, „W4A8“ … aus der Kennung, sonst aus den Dateinamen; ohne Angabe rechnet ein Eintrag in bf16."""
    m = _VERSION.search(entry["id"])
    fmt = m.group(1) if m else (_precision(entry) or "bf16")
    return fmt if fmt == "bf16" else fmt.upper()


def version_there(entry: dict[str, Any]) -> dict[str, Any] | None:
    """Dasselbe Modell in einer anderen Fassung, die auf der aktiven Remote-GPU liegt und dort rechnet, die empfohlene zuerst.
    So laufen Projekte weiter, deren Szenen die Fassung für diesen PC nennen."""
    if not remote.active() or entry.get("custom"):
        return None
    rows = [e for e in _versions(entry) if e["id"] != entry["id"] and e.get("workflow") == entry.get("workflow")
            and is_installed(e) and usable_here(e)]
    return next((e for e in rows if gpu_advice(e).get("recommended")), rows[0] if rows else None)


def _better_version(entry: dict[str, Any], picks: list[str], formats: tuple[str, ...]) -> str:
    """Name der Fassung, die auf dieser Karte statt dieser gedacht ist: die empfohlene (picks), sonst die erste in einem
    der Formate; "" = es gibt keine andere."""
    others = _versions(entry)
    best = next((e for e in others if e["id"] in picks), None)
    if best is not None:
        return _version_label(best)
    return next((lbl for f in formats for lbl in [_version_label(e) for e in others] if lbl.lower() == f), "")


def card_version(family: str, kind: str = "image") -> dict[str, Any] | None:
    """Die Fassung dieser Modellfamilie fuer diese Karte: die empfohlene, sonst die erste, die hier rechnet; None = keine.
    Fuer Meldungen wie „dafuer fehlt FLUX 3“, die bis 1.9.15 immer NVFP4 (RTX 50) und INT8 nannten."""
    rows = [e for e in ALL_MODELS if e.get("family") == family and e.get("kind") == kind and usable_here(e)]
    return next((e for e in rows if gpu_advice(e).get("recommended")), rows[0] if rows else None)


def gpu_advice(entry: dict[str, Any]) -> dict[str, Any]:
    """Empfehlung und Hinweis fuer die erkannte Karte.

    RTX 50 (compute capability ab 10) rechnet NVFP4 in Hardware. Aeltere Karten laden
    NVFP4 zwar, entpacken es aber Schicht fuer Schicht nach bf16 (comfy/ops.py) -- das
    spart Speicher, kostet aber Tempo. FP8 rechnet erst ab RTX 40 (8.9) in Hardware.
    INT8 laeuft ab RTX 20 (7.5) ueberall nativ.
    """
    if entry.get("family") == "jeveration":
        return _jeveration_advice()
    mode = gpu.cpu_mode()
    if mode:
        # Karte ohne CUDA/ROCm (aeltere Radeon, Intel, seit 0.5.35 ueber Vulkan): vor der Herstellerweiche, sonst
        # bekaeme eine Intel-Karte gar keinen Hinweis
        return _no_rocm_advice(entry, mode)
    info = gpu.detect()
    if info and info.get("vendor") == "amd":
        return _amd_advice(entry, info)
    if entry.get("engine") == "sdcpp":  # sichtbar nur auf Karten ohne Tensor-Einheiten (sdcpp.gguf_card, seit 1.9.16)
        return _gguf_advice(entry, "CUDA")
    if entry.get("kind") == "3d" and entry.get("workflow"):
        from . import folders, mesh_workers
        worker = mesh_workers.BY_WORKFLOW.get(entry["workflow"])
        if folders.managed() and worker is not None and not worker.is_set_up():
            # TRELLIS.2 steckt nicht im Setup, TripoSG nur in der vollständigen Installation (seit 1.9.16): vorher lud man
            # 16 bzw. 7 GB und las erst beim Rechnen von einem Skript, das es in der installierten Fassung nicht gibt
            return {"recommended": False, "usable": worker.key != "trellis2", "gpu_note": worker.setup_hint()}
    cc = info.get("compute_cap") if info else None
    if cc is None:
        return {"recommended": False, "gpu_note": ""}
    if info and gpu.no_tensor_cores(info) and entry.get("kind") in ("image", "video"):
        return {"recommended": False, "gpu_note": t(
            f"{info['name']} hat keine Tensor-Einheiten: Das Modell rechnet hier in FP32 und braucht grob 30-mal so lang "
            "wie auf einer RTX 5060 Ti. Gedacht sind die GGUF-Modelle, die über Vulkan rechnen.",
            f"{info['name']} has no tensor cores: the model computes in FP32 here and takes roughly 30 times as long as "
            "on an RTX 5060 Ti. The GGUF models, which compute through Vulkan, are meant for this card.")}
    fp4 = cc >= 10.0
    picks = list(catalog.RECOMMENDED_FP4 if fp4 else catalog.RECOMMENDED_OLDER)
    slow = not fp4 and (info.get("pcie_gbps") or 99.0) <= SLOW_PCIE_GBPS
    swap = _slow_bus_swap(info) if slow else {}
    picks = [swap.get(i, i) for i in picks]
    w4a8 = _w4a8_swap(info) if not fp4 and cc >= 8.0 else {}
    picks = [w4a8.get(i, i) for i in picks]
    note = ""
    fmt = _precision(entry)
    link = f"PCIe {info.get('pcie_gen')} x{info.get('pcie_width')}, {_dec(info.get('pcie_gbps'))} GB/s"
    link_en = f"PCIe {info.get('pcie_gen')} x{info.get('pcie_width')}, {info.get('pcie_gbps')} GB/s"
    if fmt == "nvfp4" and not fp4 and entry["id"] in swap.values():
        note = t(f"{info['name']} hat keine FP4-Einheiten und hängt an einem langsamen Anschluss ({link}). "
                 "Die INT8-Fassung passt nicht in den Grafikspeicher und müsste bei jedem Schritt über den "
                 "Anschluss nachgeladen werden; diese NVFP4-Fassung passt hinein und ist hier schneller "
                 "(gemessen: RTX 4060 am Riser, Krea 2 46 statt 82 s).",
                 f"{info['name']} has no FP4 units and sits on a slow connection ({link_en}). The INT8 "
                 "version does not fit into the graphics memory and would be streamed over the connection "
                 "at every step; this NVFP4 version fits and is faster here (measured: RTX 4060 on a "
                 "riser, Krea 2 46 instead of 82 s).")
    elif fmt == "nvfp4" and not fp4:
        better = _better_version(entry, picks, ("int8", "w4a8", "fp8", "bf16"))
        note = t(f"{info['name']} hat keine FP4-Einheiten: das Modell läuft, aber langsamer als auf RTX 50.",
                 f"{info['name']} has no FP4 units: the model runs, but slower than on RTX 50.")
        if better in ("INT8", "W4A8"):
            note += " " + t(f"Gedacht ist hier die {better}-Fassung; INT8-Kerne waren gemessen auch dann schneller, wenn "
                            "das Modell nicht ganz in den Grafikspeicher passte (Krea 2 mit 8 GB: 13 statt 25 s, "
                            "Qwen-Image-2512 mit 16 GB: 119 statt 214 s).",
                            f"The {better} version is meant for this card; measured, INT8 kernels were faster even when "
                            "the model did not fit completely into the graphics memory (Krea 2 with 8 GB: 13 instead of "
                            "25 s, Qwen-Image-2512 with 16 GB: 119 instead of 214 s).")
        elif not better:
            note += " " + t("Eine andere Fassung gibt es von diesem Modell nicht.",
                            "There is no other version of this model.")
    elif fmt == "int8" and entry["id"] in swap:
        note = t(f"Passt nicht in die {_dec(info.get('vram_total_gb'))} GB von {info['name']}, und der "
                 f"Anschluss ist langsam ({link}): Die NVFP4-Fassung ist hier schneller (gemessen: RTX 4060 "
                 "am Riser, Krea 2 46 statt 82 s).",
                 f"Does not fit into the {info.get('vram_total_gb')} GB of {info['name']}, and the "
                 f"connection is slow ({link_en}): the NVFP4 version is faster here (measured: RTX 4060 on "
                 "a riser, Krea 2 46 instead of 82 s).")
    elif fmt == "fp8" and cc < 8.9:
        note = t(f"{info['name']} hat keine FP8-Einheiten: das Modell wird hochgerechnet "
                 "und läuft langsamer.",
                 f"{info['name']} has no FP8 units: the model is upcast and runs slower.")
    elif entry["id"] in w4a8 and float((get_entry(w4a8[entry["id"]]) or {}).get("model_gb") or 0) > float(
            info.get("vram_total_gb") or 0):
        # Seit 1.8.1 ehrlich auf kleinen Karten: W4A8 ist dort die kleinste Fassung, passt aber auch nicht ganz
        note = t(f"Passt nicht in die {_dec(info.get('vram_total_gb'))} GB von {info['name']}: Die W4A8-Fassung "
                 "(12,5 GB, dieselben INT8-Kerne) ist die kleinste und hier empfohlen; ganz passt auch sie nicht, "
                 "ComfyUI lädt Teile nach (langsamer).",
                 f"Does not fit into the {info.get('vram_total_gb')} GB of {info['name']}: the W4A8 version (12.5 GB, "
                 "the same INT8 kernels) is the smallest and recommended here; it does not fit entirely either, "
                 "ComfyUI loads parts as needed (slower).")
    elif entry["id"] in w4a8:
        note = t(f"Passt nicht in die {_dec(info.get('vram_total_gb'))} GB von {info['name']}: Die W4A8-Fassung "
                 "(12,5 GB, dieselben INT8-Kerne) passt hinein und ist hier empfohlen.",
                 f"Does not fit into the {info.get('vram_total_gb')} GB of {info['name']}: the W4A8 version (12.5 GB, "
                 "the same INT8 kernels) fits and is recommended here.")
    elif entry["id"] in catalog.W4A8_TWINS.values() and cc < 8.0:
        note = t(f"{info['name']} rechnet W4A8 nicht mit INT8-Kernen, sondern entpackt jede Schicht: langsamer. "
                 "Hier ist die INT8-Fassung gedacht.",
                 f"{info['name']} does not compute W4A8 with INT8 kernels but unpacks every layer: slower. The INT8 "
                 "version is meant for this card.")
    elif entry["id"] in catalog.W4A8_TWINS.values() and fp4:
        note = t("Auf RTX 50 so schnell wie die NVFP4-Fassung (gemessen auf einer RTX 5060 Ti: 5 s in 720p 60 statt "
                 "62 s) und 11 GB kleiner; wer NVFP4 schon hat, braucht sie nicht.",
                 "On RTX 50 as fast as the NVFP4 version (measured on an RTX 5060 Ti: 5 s at 720p in 60 instead of "
                 "62 s) and 11 GB smaller; if you already have NVFP4, you do not need it.")
    elif entry.get("family") == "longcat_avatar" and float(info.get("vram_total_gb") or 0) < 15:
        picks = [i for i in picks if i != entry["id"]]
        note = t(f"Mit {_dec(info.get('vram_total_gb'))} GB nicht gemessen: Ab 16 GB rechnet LongCat ohne Zeitverlust, mit weniger "
                 "lädt ComfyUI Teile nach, das dauert länger. Hier ist LTX-2.5 mit der Aufnahme als Ton empfohlen.",
                 f"Not measured with {info.get('vram_total_gb')} GB: from 16 GB LongCat computes without losing time, with less "
                 "ComfyUI loads parts as needed, which takes longer. Here LTX-2.5 with the recording as its sound is recommended.")
    elif entry.get("family") == "magi2":
        picks = [i for i in picks if i != entry["id"]]
        note = _magi2_note(info)
    from . import tela
    # MiniMax: INT4 auf RTX 30/40 mit höchstens 32 GB Arbeitsspeicher (seit 1.9.12), „Bestes Bild“ (seit 1.9.15)
    for hint in (tela.int4_note(entry), tela.refine_note(entry)):
        if hint:
            note = f"{note} {hint}".strip()
    return {"recommended": entry["id"] in picks, "gpu_note": note}


# Empfehlung nach Anschluss (gemessen 25.10.2026, Karte ohne FP4-Einheiten): INT8 war schneller, auch wenn es
# nicht ganz in den Grafikspeicher passte -- nachgestellte RTX 40 an PCIe 4.0 x8: Krea 2 mit 8 GB 13 statt
# 25 s, Qwen-Image-2512 mit 16 GB 119 statt 214 s. Nur am langsamen Anschluss (RTX 4060 am Riser, PCIe 3.0
# x4 = 3,9 GB/s) lohnte NVFP4, wenn nur diese Fassung in den Speicher passte (Krea 2: 46 statt 82 s); passte
# keine, gewann INT8 (Qwen-Image-2512: 653 statt 1095 s).
SLOW_PCIE_GBPS = 4.0


def _dec(value: Any) -> str:
    return str(value).replace(".", ",") if value is not None else "?"


def _slow_bus_swap(info: dict[str, Any]) -> dict[str, str]:
    """INT8-ID -> NVFP4-ID der Paare, bei denen nur die NVFP4-Fassung in den Grafikspeicher passt
    (catalog: model_gb = Hauptdatei in 10^9 Byte)."""
    vram = float(info.get("vram_total_mb") or 0) * 1024 * 1024 / 1e9
    by_id = {e["id"]: e for e in all_entries()}
    swap: dict[str, str] = {}
    for old_id in catalog.RECOMMENDED_OLDER:
        old = by_id.get(old_id)
        if not old or not old.get("model_gb"):
            continue
        twin = next((by_id[i] for i in catalog.RECOMMENDED_FP4
                     if i in by_id and by_id[i].get("family") == old.get("family")), None)
        if twin and twin.get("model_gb") and old["model_gb"] > vram >= twin["model_gb"]:
            swap[old_id] = twin["id"]
    return swap


def _w4a8_swap(info: dict[str, Any]) -> dict[str, str]:
    """INT8-ID -> W4A8-ID (catalog.W4A8_TWINS, seit 1.8.0), wenn die INT8-Fassung nicht in den Grafikspeicher passt
    (RTX 30/40 bis 16 GB); mit 24 GB bleibt INT8."""
    vram = float(info.get("vram_total_mb") or 0) * 1024 * 1024 / 1e9
    by_id = {e["id"]: e for e in all_entries()}
    out: dict[str, str] = {}
    for old_id, new_id in catalog.W4A8_TWINS.items():
        old, new = by_id.get(old_id), by_id.get(new_id)
        if old and new and float(old.get("model_gb") or 0) > vram:
            out[old_id] = new_id
    return out


def _jeveration_advice() -> dict[str, Any]:
    """Jeveration (seit 1.2.0) rechnet in bfloat16 mit Triton-Kernen (flash-linear-attention): nur NVIDIA, ab RTX 30
    (compute capability 8.0), und belegt 11,2 GB (Kopf und Decoder in bfloat16, Worttabelle im Arbeitsspeicher), also
    eine Karte mit 16 GB."""
    info = gpu.detect() if not gpu.cpu_mode() else None
    if not info or info.get("vendor") != "nvidia":
        return {"recommended": False, "usable": False, "gpu_note": t(
            "Jeveration braucht eine NVIDIA-Karte (CUDA und Triton) mit 16 GB, ab RTX 30.",
            "Jeveration needs an NVIDIA card (CUDA and Triton) with 16 GB, RTX 30 or newer.")}
    if (info.get("compute_cap") or 0) < 8.0:
        return {"recommended": False, "usable": False, "gpu_note": t(
            f"{info['name']} rechnet kein bfloat16 in Hardware: Jeveration braucht eine RTX 30 oder neuer.",
            f"{info['name']} has no bfloat16 in hardware: Jeveration needs an RTX 30 or newer.")}
    if (info.get("vram_total_gb") or 0) < 15:
        return {"recommended": False, "usable": False, "gpu_note": t(
            "Jeveration belegt rund 11,2 GB Grafikspeicher und startet erst mit einer 16-GB-Karte.",
            "Jeveration takes about 11.2 GB of graphics memory and starts only on a 16 GB card.")}
    return {"recommended": False, "usable": True, "gpu_note": ""}


def _gguf_advice(entry: dict[str, Any], rest: str) -> dict[str, Any]:
    """GGUF-Modelle, die auf einer Karte mit CUDA oder ROCm (`rest`) zusätzlich über Vulkan rechnen (sdcpp.gguf_card)."""
    rec = (catalog.VULKAN_SDCPP_ADVICE.get(entry["id"]) or ("", "", False))[2]
    short = _ram_short(entry["id"])
    note = t("Rechnet über die Vulkan-Engine (stable-diffusion.cpp) im Grafikspeicher dieser Karte; die übrigen "
             f"Modelle rechnen weiter mit {rest}.",
             "Computes through the Vulkan engine (stable-diffusion.cpp) within this card's graphics memory; the "
             f"other models keep computing with {rest}.")
    return {"recommended": rec and not short, "usable": True, "gpu_note": " ".join(x for x in (note, short) if x)}


def _amd_advice(entry: dict[str, Any], info: dict[str, Any]) -> dict[str, Any]:
    """AMD-Karten (ROCm, experimentell seit 0.5). Radeon RX 9000 (RDNA4) ab 15 GB bekommt die FP8- bzw.
    bf16-Fassungen (catalog.RECOMMENDED_AMD_RDNA4: FP8 rechnet dort in Hardware, NVFP4 nicht, für INT8-ConvRot
    gibt es auf gfx1201 Berichte über schwarze Bilder); RDNA3 und kleinere Karten die INT8-Fassungen, die
    comfy-kitchen dort mit eigenen Kernen rechnet. Berichtet haben bisher Karten mit RDNA4 (RX 9060 XT 16 GB)."""
    mode = gpu.cpu_mode()
    if mode:
        return _no_rocm_advice(entry, mode)
    if entry.get("engine") == "sdcpp":
        # GGUF-Modelle, sichtbar nur auf Radeons mit ROCm und höchstens 8 GB (sdcpp.gguf_card, seit 1.5.0)
        return _gguf_advice(entry, "ROCm")
    if entry.get("kind") == "3d":
        return {"recommended": False, "usable": False, "gpu_note": t(
            "3D braucht derzeit eine NVIDIA-Karte ab GTX 16 oder RTX 20: TripoSG und TRELLIS.2 nutzen CUDA-Erweiterungen.",
            "3D currently needs an NVIDIA card, GTX 16, RTX 20 or newer: TripoSG and TRELLIS.2 use CUDA extensions.")}
    if entry.get("family") == "kandinsky6":
        return {"recommended": False, "usable": False, "gpu_note": t(
            "Kandinsky 6 braucht derzeit eine NVIDIA-Karte ab RTX 20: Das Knotenpaket rechnet INT8 mit CUDA-Tensor-Cores.",
            "Kandinsky 6 currently needs an NVIDIA card, RTX 20 or newer: its node package computes INT8 with CUDA tensor "
            "cores.")}
    if entry.get("family") == "magi2":
        return {"recommended": False, "usable": False, "gpu_note": t(
            "MAGI-2 braucht hier eine NVIDIA-Karte: Auf Radeons ist es laut den Machern der Knoten ein Versuch, und NVAI-open hat es "
            "dort nicht gemessen.",
            "MAGI-2 needs an NVIDIA card here: on Radeon cards it is an experiment according to the makers of the nodes, and "
            "NVAI-open has not measured it there.")}
    if entry.get("family") == "longcat_avatar":
        # GitHub ComfyUI #18055 (RX 7800 XT 16 GB, Windows): der erste Lauf eines frischen Programms brach oft ab, der zweite
        # lief fast immer; eine große Auslagerungsdatei nahm den Fehler weitgehend weg. Für NVAI-open noch nicht gemessen.
        return {"recommended": False, "gpu_note": t(
            "Auf Radeons noch nicht getestet und dort langsam. Aus dem ComfyUI-Projekt gibt es Berichte, dass der erste Lauf "
            "abbricht und der zweite durchläuft; eine große Auslagerungsdatei von Windows (rund 80 GB) half dort. Für "
            "gesprochene Szenen bleibt hier LTX-2.5 der sichere Weg.",
            "Not tested on Radeon cards yet, and slow there. The ComfyUI project has reports that the first run breaks off and "
            "the second one gets through; a large Windows page file (about 80 GB) helped there. For spoken scenes LTX-2.5 stays "
            "the safe way here.")}
    generation = gpu.rdna(info.get("arch"))
    rdna4_large = generation == 4 and (info.get("vram_total_gb") or 0) >= 15
    picks = catalog.RECOMMENDED_AMD_RDNA4 if rdna4_large else catalog.RECOMMENDED_OLDER
    fmt = _precision(entry)
    # Nur konkrete Hinweise je Modell; dass AMD noch ungetestet ist, sagt der AMD-Kasten der Modellseite einmal
    # (Nutzer 26.10.: Hinweise „nicht zu viel, aber begleitend“; der Satz stand vorher orange auf jeder Karte).
    note = ""
    if fmt == "nvfp4":
        better = _better_version(entry, picks, ("fp8", "bf16", "int8") if rdna4_large else ("int8", "bf16", "fp8"))
        note = t("NVFP4 ist ein NVIDIA-Format: auf AMD wird es Schicht für Schicht entpackt und "
                 "läuft deutlich langsamer, falls überhaupt.",
                 "NVFP4 is an NVIDIA format: on AMD it is unpacked layer by layer and runs much "
                 "slower, if at all.")
        note += " " + (t(f"Gedacht ist hier die {better}-Fassung.", f"The {better} version is meant for this card.")
                       if better else t("Eine andere Fassung gibt es von diesem Modell nicht.",
                                        "There is no other version of this model."))
    elif fmt == "int8" and rdna4_large and entry["id"] not in picks:
        better = _better_version(entry, picks, ("fp8", "bf16"))
        note = (t(f"Auf {info['name']} (RDNA4) empfiehlt NVAI-open die {better}-Fassung: Für INT8-ConvRot gibt es auf "
                  "dieser Karte Berichte über schwarze Bilder.",
                  f"On {info['name']} (RDNA4) NVAI-open recommends the {better} version: there are reports of black images "
                  "with INT8 ConvRot on this card.") if better else
                t("Für INT8-ConvRot gibt es auf Karten mit RDNA4 Berichte über schwarze Bilder; eine andere Fassung gibt es "
                  "von diesem Modell nicht.",
                  "There are reports of black images with INT8 ConvRot on RDNA4 cards; there is no other version of this "
                  "model."))
    elif fmt == "int8" and rdna4_large:
        # LTX-2.5 gibt es nur als NVFP4, INT8-ConvRot und bf16 (44 GB): INT8 ist hier die einzige brauchbare Fassung.
        note = t(f"Auf {info['name']} die einzige passende Fassung.",
                 f"The only suitable version on {info['name']}.")
        if entry.get("family") == "ltx25":
            # seit 1.6.0, zur Vorwahl in _radeon_presets (Messwerte aus GitHub-Issue #5)
            note += " " + t("Vorgewählt ist 1280 × 704: Auf einer RX 9060 XT 16 GB brauchten 5 s mit Ton rund 6 min, "
                            "und ein 1080p-Lauf endete dort mit einem Absturz von Windows.",
                            "1280 × 704 is preselected: on an RX 9060 XT 16 GB, 5 s with sound took about 6 minutes, "
                            "and a 1080p run ended in a Windows crash there.")
    elif fmt == "fp8" and generation in (2, 3):
        better = _better_version(entry, picks, ("int8",))
        note = t(f"{info['name']} (RDNA{generation}) hat keine FP8-Einheiten: das Modell wird hochgerechnet und läuft "
                 "langsamer.",
                 f"{info['name']} (RDNA{generation}) has no FP8 units: the model is upcast and runs slower.")
        if better:
            note += " " + t(f"Gedacht ist hier die {better}-Fassung.", f"The {better} version is meant for this card.")
    return {"recommended": entry["id"] in picks, "gpu_note": note}


def _fits(entry: dict[str, Any]) -> str:
    """Passt das Modell in den Grafikspeicher? Ueber die Vulkan-Engine gilt fuer die empfohlenen Modelle die Messung
    (SDXL lief mit dem Budget einer 8-GB-Karte), nicht die grobe VRAM-Angabe des Katalogs (8 GB = „nein“ auf 8 GB)."""
    if entry.get("id") in catalog.VULKAN_GOOD or entry.get("id") in catalog.VULKAN_RECOMMENDED:
        from . import sdcpp
        if sdcpp.active() or (entry.get("engine") == "sdcpp" and sdcpp.gguf_card()):
            return "ja"
    if entry.get("engine") == "audiocpp":  # gemessen mit dem Budget einer 8-GB-Karte, Musik und Geraeusch in rund 8 s
        from . import audiocpp
        if audiocpp.active():
            return "ja"
    if gpu.cpu_mode() and not usable_here(entry):
        return "nein"  # laeuft auf dieser Karte gar nicht; „mit Auslagern“ waere irrefuehrend
    return gpu.fits(entry.get("vram_gb", 0))


def _ram_short(eid: str) -> str:
    """Hat der Rechner zu wenig Arbeitsspeicher für ein Modell der Vulkan-Engine (catalog.VULKAN_MIN_RAM_GB)? Dann der
    Satz dazu, sonst "". Rechner mit 32 GB melden gut 31 GB, deshalb 1 GB Spielraum."""
    need = catalog.VULKAN_MIN_RAM_GB.get(eid)
    have = gpu.ram_gb()
    if not need or not have or have + 1.0 >= need:
        return ""
    return t(f"Dieser Rechner hat {have:.0f} GB Arbeitsspeicher, empfohlen sind ab {need} GB.",
             f"This computer has {have:.0f} GB of system RAM; {need} GB or more are recommended.")


def _magi2_note(info: dict[str, Any]) -> str:
    """Was MAGI-2 auf dieser NVIDIA-Karte erwartet: Grafik- und Arbeitsspeicher unter dem Gemessenen (16 und 64 GB)."""
    vram, ram = float(info.get("vram_total_gb") or 0), gpu.ram_gb() or 0
    if vram and vram < 11.5:
        return t(f"Laut den Machern der Knoten ab 12 GB Grafikspeicher, diese Karte hat {_dec(vram)} GB.",
                 f"According to the makers of the nodes it needs 12 GB of video memory or more; this card has {vram:g} GB.")
    if ram and ram < 60:
        return t(f"Gemessen mit 64 GB Arbeitsspeicher. Mit {ram:.0f} GB kommt fast alles bei jedem Schritt von der SSD: Es geht laut "
                 "den Machern ab 32 GB, dauert aber je nach SSD länger.",
                 f"Measured with 64 GB of system RAM. With {ram:.0f} GB almost everything comes from the SSD at every step: "
                 "according to the makers it works from 32 GB, but takes longer depending on the SSD.")
    return ""


def _no_rocm_advice(entry: dict[str, Any], mode: dict[str, Any]) -> dict[str, Any]:
    """Karten ohne CUDA und ROCm (aeltere Radeons RX 5000/Vega/Polaris, Intel, GeForce vor der GTX 16; GitHub-Issue
    #3). Bilder und Videos rechnen ueber die Vulkan-Engine (catalog.VULKAN_GOOD, VULKAN_SDCPP_ADVICE, Wan 2.1 1.3B), Ton
    und Sprecherstimme ueber audio.cpp, sonst auf dem Prozessor; ohne Vulkan-Engine rechnet alles auf dem Prozessor. Die
    uebrigen Modelle brauchen CUDA- bzw. ROCm-Kerne. "usable": laeuft hier ueberhaupt."""
    from . import sdcpp
    eid, kind = entry["id"], entry.get("kind")
    vulkan = sdcpp.active()
    if kind == "lora":
        return {"recommended": False, "gpu_note": "", "usable": True}
    if kind == "talking_photo":
        # Sprechendes Foto (seit 1.8.0): TalkingHead rechnet über audio.cpp und Vulkan, auf jeder Karte gleich. Sah
        # audio.cpp beim Einrichten keine Karte, läuft es hier nicht (seit 1.8.1; vorher angeboten, dann gescheitert)
        from . import engine
        if engine.load().get("audio_no_card"):
            return {"recommended": False, "usable": False, "gpu_note": t(
                "audio.cpp sieht hier keine Grafikkarte über Vulkan; TalkingHead braucht eine.",
                "audio.cpp sees no graphics card through Vulkan here; TalkingHead needs one.")}
        return {"recommended": True, "usable": True, "gpu_note": t(
            "Läuft über Vulkan (audio.cpp) wie auf NVIDIA; gemessen auf einer RTX 5060 Ti: 7,8 s Sprache in 42 s, "
            "langsamere Karten brauchen länger.",
            "Runs through Vulkan (audio.cpp) as on NVIDIA; measured on an RTX 5060 Ti: 7.8 s of speech in 42 s, slower "
            "cards take longer.")}
    if kind == "singing":  # Gesang mit deiner Stimme (seit 1.11.0): ebenso
        from . import engine
        if engine.load().get("audio_no_card"):
            return {"recommended": False, "usable": False, "gpu_note": t(
                "audio.cpp sieht hier keine Grafikkarte über Vulkan; der Gesang braucht eine.",
                "audio.cpp sees no graphics card through Vulkan here; the singing needs one.")}
        return {"recommended": True, "usable": True, "gpu_note": t(
            "Läuft über Vulkan (audio.cpp) wie auf NVIDIA; gemessen auf einer RTX 5060 Ti: 30 s eines Lieds in rund 110 s, "
            "langsamere Karten brauchen länger.",
            "Runs through Vulkan (audio.cpp) as on NVIDIA; measured on an RTX 5060 Ti: 30 s of a song in about 110 s, slower "
            "cards take longer.")}
    from . import audiocpp
    vk_audio = audiocpp.active()
    if kind == "speech" and vk_audio and entry.get("family") == "qwen3_tts":
        return {"recommended": True, "usable": True, "gpu_note": t(
            "Läuft über Vulkan (audio.cpp): rund 7 s Sprache in 21 s auf einer Vergleichskarte ohne Matrix-Einheiten; "
            "langsamere Karten brauchen länger.",
            "Runs through Vulkan (audio.cpp): about 7 s of speech in 21 s on a comparison card without matrix units; "
            "slower cards take longer.")}
    if kind == "3d":
        return {"recommended": False, "usable": False, "gpu_note": t(
            "3D braucht derzeit eine NVIDIA-Karte ab GTX 16 oder RTX 20: TripoSG und TRELLIS.2 nutzen CUDA-Erweiterungen.",
            "3D currently needs an NVIDIA card, GTX 16, RTX 20 or newer: TripoSG and TRELLIS.2 use CUDA extensions.")}
    if kind == "speech":
        return {"recommended": False, "usable": False, "gpu_note": t(
            "Braucht CUDA oder ROCm; auf dieser Karte nicht verfügbar.",
            "Needs CUDA or ROCm; not available on this card.")}
    if eid in catalog.VULKAN_SDCPP_ADVICE:
        # GGUF-Modelle fuer diese Karten (seit 3.12.2026): rechnen nur ueber die Vulkan-Engine, nie auf dem Prozessor
        de, en, rec = catalog.VULKAN_SDCPP_ADVICE[eid]
        large = catalog.VULKAN_ADVICE_LARGE.get(eid)
        if large and (gpu.vram_gb() or 0) >= large[0]:
            (de, en), rec = large[1:], True
        if not vulkan:
            return {"recommended": False, "usable": False, "gpu_note": t(
                "Braucht die Vulkan-Engine (stable-diffusion.cpp).", "Needs the Vulkan engine (stable-diffusion.cpp).")}
        short = _ram_short(eid)
        return {"recommended": rec and not short, "usable": True, "gpu_note": " ".join(x for x in (t(de, en), short) if x)}
    if eid in catalog.VULKAN_GOOD:
        de, en = catalog.VULKAN_GOOD[eid] if vulkan else (
            "Rechnet hier auf dem Prozessor und braucht viele Minuten.",
            "Computes on the processor here and takes many minutes.")
        return {"recommended": True, "usable": True, "gpu_note": t(de, en)}
    if kind == "image" and entry.get("custom") and entry.get("workflow") in sdcpp.IMAGE_WORKFLOWS:
        # Eigene Checkpoints aus der Suche (SDXL, SD 1.5) rechnet die Engine wie die aus dem Katalog; bis 1.9.15 galten sie
        # hier als „nicht für diese Karte“ und ließen sich nirgends wählen
        return {"recommended": False, "usable": True, "gpu_note": t(
            "Läuft über Vulkan (stable-diffusion.cpp).", "Runs through Vulkan (stable-diffusion.cpp).") if vulkan else t(
            "Rechnet hier auf dem Prozessor und braucht viele Minuten.",
            "Computes on the processor here and takes many minutes.")}
    if kind == "audio" and entry.get("engine") == "audiocpp":
        return {"recommended": True, "usable": True, "gpu_note": t(
            "Läuft über Vulkan (audio.cpp). Gemessen auf einer Vergleichskarte ohne Matrix-Einheiten: 6 s Geräusch "
            "bzw. 30 s Musik in rund 8 s; langsamere Karten brauchen länger.",
            "Runs through Vulkan (audio.cpp). Measured on a comparison card without matrix units: a 6 s sound effect "
            "or 30 s of music in about 8 s; slower cards take longer.")}
    if kind == "audio":
        # Ton aus ComfyUI rechnet auf diesen Karten auf dem Prozessor
        if vk_audio:
            return {"recommended": False, "usable": True, "gpu_note": t(
                "Rechnet hier auf dem Prozessor. Schneller über Vulkan: Stable Audio 3 (Vulkan) unter „Modelle“.",
                "Computes on the processor here. Faster through Vulkan: Stable Audio 3 (Vulkan) under \"Models\".")}
        return {"recommended": eid in ("stable-audio-open-1.0", "stable-audio-3-medium"), "usable": True,
                "gpu_note": t("Rechnet auf dem Prozessor und braucht dort länger.",
                              "Computes on the processor and takes longer there.")}
    if vulkan and entry.get("workflow") in sdcpp.VIDEO_WORKFLOWS:
        # das Videomodell dieser Karten: vorgeschlagen (Generieren, Studio, Modelle), aber als langsam markiert
        return {"recommended": True, "usable": True, "gpu_note": t(
            "Langsam auf dieser Karte. Läuft über die Vulkan-Engine (stable-diffusion.cpp): 2 s Video in 832 × 480 "
            "in rund 3 min auf der Vergleichskarte, ohne Matrix-Einheiten und FP16 in rund 16 min; langsamere "
            "Karten brauchen länger.",
            "Slow on this card. Runs through the Vulkan engine (stable-diffusion.cpp): 2 s of video at 832 × 480 in "
            "about 3 min on the comparison card, in about 16 min without matrix units and FP16; slower cards take "
            "longer.")}
    if kind == "video":
        return {"recommended": False, "usable": False, "gpu_note": t(
            "Rechnet auf dieser Karte nicht. Video geht hier über die Vulkan-Engine: LTX-2.5 (Vulkan) mit Ton, Wan 2.2 "
            "TI2V 5B (Vulkan) oder Wan 2.1 T2V 1.3B.",
            "Does not compute on this card. Video works here through the Vulkan engine: LTX-2.5 (Vulkan) with sound, "
            "Wan 2.2 TI2V 5B (Vulkan) or Wan 2.1 T2V 1.3B.") if vulkan else t(
            "Video geht ohne Vulkan-Engine auf dem Prozessor praktisch nicht.",
            "Without the Vulkan engine, video is practically impossible on the processor.")}
    return {"recommended": False, "usable": False, "gpu_note": t(
        "Nicht für diese Karte: Das Modell braucht PyTorch mit CUDA oder ROCm (NVFP4, INT8, FP8). Hier rechnen die als "
        "empfohlen markierten Modelle über Vulkan.",
        "Not for this card: the model needs PyTorch with CUDA or ROCm (NVFP4, INT8, FP8). Here the models marked as "
        "recommended compute through Vulkan.")}


def _visible(entry: dict[str, Any]) -> bool:
    """Eintraege fuer audio.cpp (Vulkan) nur auf Karten ohne CUDA/ROCm, auf denen das Setup audio.cpp eingerichtet hat;
    sonst rechnen dieselben Modelle schneller ueber ComfyUI und stuenden doppelt in der Liste. Ebenso die GGUF-Modelle
    fuer stable-diffusion.cpp (catalog.VULKAN_IMAGE_MODELS, seit 3.12.2026): nur, wo es ueber Vulkan rechnet, weil
    PyTorch die Karte nicht nutzt."""
    if entry.get("engine") == "sdcpp":
        from . import sdcpp
        # seit 1.5.0 auch auf Radeons mit ROCm und höchstens 8 GB, seit 1.9.16 auf der GTX 16 (sdcpp.gguf_card)
        return (gpu.cpu_mode() is not None and sdcpp.active()) or sdcpp.gguf_card()
    if entry.get("kind") == "controlnet":
        # Nur, wenn hier ein Bildmodell rechnet, das es nimmt: Die beiden für SD 3.5 haben keins mehr (seit 1.9.16), und über
        # Vulkan geht keins. Schon Geladenes bleibt sichtbar, damit es sich löschen lässt.
        return is_installed(entry) or (gpu.cpu_mode() is None and any(
            controlnet_for(e) is entry and usable_here(e) for e in catalog.IMAGE_MODELS))
    if entry.get("kind") == "3d" and entry.get("workflow") is None:
        return is_installed(entry)  # Hunyuan3D, InstantMesh, TRELLIS 1: Dafür rechnet hier nichts (seit 1.9.16 ausgeblendet)
    if entry.get("engine") != "audiocpp":
        return True
    from . import audiocpp
    return audiocpp.active()


def usable_here(entry: dict[str, Any]) -> bool:
    """Rechnet das Modell auf dieser Karte? Ohne CUDA/ROCm nur, was ueber Vulkan oder den Prozessor geht; seit 1.9.16
    gelten auch die Absagen fuer Radeons mit ROCm (3D, Kandinsky 6) und fuer Jeveration."""
    return bool(memo.value(("usable", entry["id"]), lambda: gpu_advice(entry).get("usable", True) is not False))


def not_here(entry: dict[str, Any]) -> str:
    """Satz zu einem Modell, das auf dieser Karte nicht rechnet (Karte getauscht, Projekt oder Einstellungen von einem
    anderen Rechner), mit dem, was hier geht (seit 1.9.16)."""
    kind = entry.get("kind") or ""
    lead = t(f"„{display_name(entry)}“ rechnet auf dieser Karte nicht.",
             f"“{display_name(entry)}” does not compute on this card.")
    purpose = catalog.ACTIVE_PURPOSE.get(kind)
    order = catalog.PREFERRED.get(purpose or "", ())
    here = [e for e in all_entries() if e.get("kind") == kind and e.get("workflow") and not e.get("custom")
            and _visible(e) and usable_here(e)]
    if not purpose or not here:
        return f"{lead} {gpu_advice(entry).get('gpu_note') or ''}".strip()
    loaded = best_model(purpose)
    if loaded is not None:
        return lead + t(f" Bitte ein anderes wählen, zum Beispiel „{loaded.name}“.",
                        f" Please choose another one, for example “{loaded.name}”.")
    fit = min(here, key=lambda e: (not gpu_advice(e).get("recommended"),
                                   order.index(e["family"]) if e.get("family") in order else len(order)))
    return lead + t(f" Für sie eignet sich „{display_name(fit)}“, zu laden unter „Modelle“.",
                    f" “{display_name(fit)}” suits this card; download it under “Models”.")


def preference(m: ModelInfo, purpose: str) -> int:
    """Rang des Modells fuer einen Zweck (catalog.PREFERRED, seit 1.9.16): je kleiner, desto eher nimmt NVAI-open es von
    selbst. Entwurfs- und Base-Fassungen zuletzt, dann NVFP4 auf Karten ohne FP4-Einheiten, dann nicht Empfohlenes,
    dann was hier laenger als catalog.CEILING_S rechnet, danach die Rangfolge der Familien. Die Oberflaeche bekommt
    dieselbe Zahl mit (ModelInfo.rank)."""
    if purpose in m.rank:
        return m.rank[purpose]
    set_ranks([m])
    return m.rank.get(purpose, 10 ** 6)


def set_ranks(models: list[ModelInfo]) -> None:
    """ModelInfo.rank und .auto_for fuer diese Modelle: Rang je Zweck ihrer Art, und die Zwecke, fuer die NVAI-open sie
    von selbst nimmt (Familie in catalog.PREFERRED, keine Entwurfsfassung)."""
    from . import hardware
    todo = [m for m in models if m.kind in catalog.PURPOSE_KIND.values()]
    if not todo:
        return
    est = hardware.estimates(todo)
    fp4 = (gpu.compute_cap() or 0) >= 10.0
    for m in todo:
        # nur für Empfohlenes: hardware.estimates schätzt andere Fassungen nur, wenn die empfohlene nicht in der Liste
        # steht, und der Rang soll in jeder Liste derselbe sein
        secs = (est.get(m.id) or {}).get("seconds") or 0 if m.recommended else 0
        for purpose, kind in catalog.PURPOSE_KIND.items():
            if kind != m.kind:
                continue
            families = catalog.PREFERRED[purpose]
            draft = m.id.startswith(catalog.DRAFT_ONLY) or m.id in catalog.NOT_AUTO_FOR.get(purpose, ())
            steps = (draft, "nvfp4" in m.id and not fp4 and not m.recommended, not m.recommended,
                     secs > catalog.CEILING_S.get(purpose, 10 ** 9),
                     m.kind == "3d" and m.fits_vram == "nein")  # TRELLIS.2 braucht rund 14 GB, TripoSG 10
            m.rank[purpose] = sum(100 << (len(steps) - 1 - i) for i, s in enumerate(steps) if s) + (
                families.index(m.family) if m.family in families else len(families))
            if m.family in families and not draft and purpose not in m.auto_for:
                m.auto_for.append(purpose)


def best_model(purpose: str, models: list[ModelInfo] | None = None) -> ModelInfo | None:
    """Das geladene Modell, das NVAI-open fuer diesen Zweck (catalog.PREFERRED) von selbst nimmt, oder None, wenn keins
    geladen ist, das hier rechnet."""
    kind = catalog.PURPOSE_KIND[purpose]
    here = [m for m in (installed_models(kind) if models is None else models)
            if m.kind == kind and m.installed and m.runnable and m.usable is not False]
    return min(here, key=lambda m: preference(m, purpose)) if here else None


@memo.scope
def list_models(kind: str | None = None) -> list[ModelInfo]:
    # Favoriten einmal laden statt je Eintrag von der Platte lesen.
    favs = get_favorites()
    shared = installed_files()
    # Seit 1.9.15 zuerst nach der Art filtern: Die Seite fragt beim Laden acht Arten einzeln ab, und jede Abfrage baute
    # den ganzen Katalog auf (je 0,15 s, zusammen über eine Sekunde Wartezeit für alles dahinter).
    infos = [to_info(e, favs, shared) for e in all_entries() if (not kind or e["kind"] == kind) and _visible(e)]
    set_ranks(infos)
    # Favoriten nach oben, sonst Reihenfolge des Katalogs beibehalten.
    return sorted(infos, key=lambda m: not m.favorite)


@memo.scope
def installed_models(kind: str) -> list[ModelInfo]:
    """Lauffaehige Modelle einer Art. Baut nur diese auf: Ueber list_models entstand jedes Mal der ganze Katalog, und
    fuer nicht geladene gesperrte Modelle fragte schon /api/health beim Start Hugging Face (bis 0.5.39)."""
    favs = get_favorites()
    infos = [to_info(e, favs) for e in all_entries()
             if e["kind"] == kind and e.get("workflow") is not None and _visible(e) and is_installed(e)]
    set_ranks(infos)
    return sorted((m for m in infos if m.runnable), key=lambda m: not m.favorite)


# ------------------------------------------------------------ Download

def hf_token() -> str | None:
    """Umgebungsvariable oder der per `hf auth login` bzw. Weboberflaeche gespeicherte Token.

    Bis 0.1 nur die Variable -- /api/health meldete dann hf_token false, obwohl der
    Download ueber den gespeicherten Token klappte.
    """
    from huggingface_hub import get_token
    return os.getenv("HF_TOKEN") or os.getenv("HUGGING_FACE_HUB_TOKEN") or get_token()


class DownloadCancelled(Exception):
    """Der Nutzer hat den Download abgebrochen. Fertige Dateien bleiben liegen, "Fortsetzen" laedt nur, was fehlt;
    die gerade ladende Datei beginnt neu (huggingface_hub verwirft ihren Teil beim Abbruch)."""


def _progress_tqdm(on_progress: Callable[[float, str], None], prefix: str, base: float, span: float,
                   should_stop: Callable[[], bool] | None = None):
    """tqdm-Ersatz, der HF-Fortschritt in den Job-Fortschritt uebersetzt.

    Gedrosselt auf ganze Prozent -- sonst schreibt ein 16-GB-Download tausende
    SQLite-Updates und flutet den WebSocket.
    """
    from tqdm.auto import tqdm as _tqdm

    class JobTqdm(_tqdm):  # type: ignore[misc]
        _last_pct = -1

        def update(self, n: float | None = 1) -> bool | None:
            # Bei jedem Datenblock (wenige MB) nachfragen -- so endet ein Abbruch in Sekunden,
            # nicht erst nach einer 10-GB-Datei.
            if should_stop and should_stop():
                raise DownloadCancelled()
            result = super().update(n)
            total = getattr(self, "total", None)
            if total:
                pct = int(self.n * 100 / total)
                if pct != self._last_pct:
                    self._last_pct = pct
                    gb = 1024**3
                    on_progress(
                        base + span * min(self.n / total, 1.0),
                        f"{prefix}: {self.n / gb:.1f} / {total / gb:.1f} GB",
                    )
            return result

    return JobTqdm


def clean_partial(entry: dict[str, Any], protect_ids: list[str] | None = None) -> int:
    """Raeumt Reste einer abgebrochenen Installation weg: Zieldateien,
    .incomplete-Fragmente und den HF-Cache im Zielordner.

    Gibt die Anzahl entfernter Dateien zurueck. Wird vor einem Neuladen
    aufgerufen -- Fortsetzen ist bei kaputten Fragmenten unzuverlaessiger
    als ein sauberer Neustart.
    """
    import shutil
    removed = 0
    # Dateien und Zwischenordner laufender Downloads bleiben (seit 1.8.1; protect_ids = jobs.models_downloading())
    keep = in_use_snapshot(entry["id"], protect_ids)
    busy = {(file_path(of).parent, of.get("repo")) for e in all_entries() if e["id"] in set(protect_ids or [])
            for of in e["files"]}
    for f in entry["files"]:
        if f.get("local"):
            continue
        dest = file_path(f)
        if dest.exists() and not _shared_with_other_installed(entry["id"], f, keep=keep):
            try:
                if dest.is_dir():  # Snapshot-Ordner; bis 1.9.15 blieb er stehen, „neu laden“ räumte nichts weg
                    shutil.rmtree(dest)
                else:
                    dest.unlink()
                removed += 1
            except OSError:
                pass
        # Fragmente und Metadaten von huggingface_hub: der eigene Zwischenordner (seit 1.8.1) und der alte gemeinsame
        # Cache im Zielordner; beides nicht, solange ein Download dorthin schreibt
        stage = _stage_dir(f) if not f.get("snapshot") else None
        if stage is not None and stage.exists() and (dest.parent, f.get("repo")) not in busy:
            shutil.rmtree(stage, ignore_errors=True)
            removed += 1
        cache = dest.parent / ".cache" / "huggingface"
        if cache.exists() and not protect_ids:
            shutil.rmtree(cache, ignore_errors=True)
            removed += 1
        for stray in dest.parent.glob(f"{dest.stem}*.incomplete"):
            try:
                stray.unlink()
                removed += 1
            except OSError:
                pass
    return removed


def civitai_token() -> str | None:
    """Civitai-API-Schluessel des Nutzers (viele Downloads brauchen einen). Umgebung vor Datei."""
    token = os.getenv("CIVITAI_TOKEN", "").strip()
    if token:
        return token
    p = config.DATA_DIR / "civitai_token"
    try:
        return p.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def _download_url(url: str, dest: Path, label: str, base: float, span: float,
                  on_progress: Callable[[float, str], None] | None,
                  should_stop: Callable[[], bool] | None) -> None:
    import httpx

    headers = {}
    token = civitai_token()
    if token and "civitai.com" in url:
        headers["Authorization"] = f"Bearer {token}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    with httpx.stream("GET", url, headers=headers, follow_redirects=True, timeout=60) as r:
        if r.status_code in (401, 403):
            raise RuntimeError(i18n.t(
                "Civitai verlangt für diesen Download einen API-Schlüssel – unter „Modelle“ → "
                "„Civitai“ eintragen.",
                "Civitai requires an API key for this download – enter it under “Models” → “Civitai”."))
        r.raise_for_status()
        total = int(r.headers.get("content-length") or 0)
        done = 0
        last = 0.0
        with open(part, "wb") as fh:
            for chunk in r.iter_bytes(1 << 20):
                if should_stop and should_stop():
                    fh.close()
                    part.unlink(missing_ok=True)
                    raise DownloadCancelled()
                fh.write(chunk)
                done += len(chunk)
                if on_progress and total and time.monotonic() - last > 0.5:
                    last = time.monotonic()
                    on_progress(base + span * done / total,
                                f"{label}: {done / 1e9:.2f} / {total / 1e9:.2f} GB")
    part.replace(dest)


def download(
    entry: dict[str, Any],
    on_progress: Callable[[float, str], None] | None = None,
    clean: bool = False,
    should_stop: Callable[[], bool] | None = None,
) -> list[Path]:
    """Laedt alle Dateien eines Modells. Blockierend -- gehoert in einen Worker-Thread.

    clean=True raeumt vorher Reste weg und laedt alles frisch.
    """
    if runs_remote(entry):
        if clean:
            delete(entry)
        return remote_models.download(entry, on_progress, should_stop)
    if clean:
        if on_progress:
            on_progress(0.0, t("räume alten Stand auf", "clearing the old state"))
        clean_partial(entry)

    files = entry["files"]
    sizes = [f.get("size") for f in files]
    if not all(sizes):
        sizes = [1] * len(files)
    whole, begun = sum(sizes) or 1, 0  # Anteil am Balken: nach Größe, wenn das Modell sie nennt, sonst jede Datei gleich viel
    paths: list[Path] = []
    failed: list[str] = []  # Zusätze, die nicht an der Freigabe scheiterten

    for i, f in enumerate(files):
        if should_stop and should_stop():
            raise DownloadCancelled()
        base, span = begun / whole, sizes[i] / whole
        begun += sizes[i]
        dest = file_path(f)
        label = f"{i + 1}/{len(files)} " + (
            f["target"] if f.get("snapshot") else Path(f["file"]).name
        )

        if _file_installed(f):
            if on_progress:
                on_progress(base + span, i18n.t(f"{label}: bereits vorhanden", f"{label}: already there"))
            paths.append(dest)
            continue

        if on_progress:
            on_progress(base, i18n.t(f"{label}: startet", f"{label}: starting"))

        if f.get("optional") and not file_relevant(f):
            # Gilt auf diesem Rechner nicht (min_compute seit 1.9.11; max_compute, max_ram_gb, max_vram_gb seit 1.9.12)
            if on_progress:
                on_progress(base + span, i18n.t(f"{label}: gilt auf diesem Rechner nicht, übersprungen",
                                                   f"{label}: does not apply to this computer, skipped"))
            continue
        if f.get("optional"):
            # Optionale Dateien (eigene Freigabe auf Hugging Face, etwa das Detail-IC-LoRA von
            # LTX-2.5) duerfen fehlen: der Rest des Modells laeuft, die Funktion bleibt aus.
            try:
                paths.extend(_download_file(f, dest, label, base, span, on_progress, should_stop))
            except DownloadCancelled:
                raise
            except Exception as exc:  # noqa: BLE001 - Freigabe fehlt, Netz, Repo verschoben
                log.warning("optionale Datei %s uebersprungen: %s", f.get("file"), exc)
                if not isinstance(exc, AccessMissing):
                    # Netz weg, Platte voll …: Bis 1.9.15 stand auch dann „Freigabe fehlt“ da, und der Download hieß fertig
                    failed.append(f"{f.get('file')}: {exc}")
                    continue
                if on_progress:
                    on_progress(base + span, i18n.t(
                        f"{label}: übersprungen – Freigabe auf https://huggingface.co/{f['repo']} fehlt",
                        f"{label}: skipped – access to https://huggingface.co/{f['repo']} is missing"))
            continue

        paths.extend(_download_file(f, dest, label, base, span, on_progress, should_stop))

    if failed:
        raise RuntimeError(i18n.t(
            f"Das Modell ist geladen, aber diese Zusätze nicht: {'; '.join(failed)[:600]}. Noch einmal laden holt nur, was "
            "fehlt.", f"The model is downloaded, but these extras are not: {'; '.join(failed)[:600]}. Downloading again only "
            "fetches what is missing."))
    if on_progress:
        on_progress(1.0, t("fertig", "done"))
    return paths


class AccessMissing(RuntimeError):
    """Das Repo auf Hugging Face ist gesperrt und die Freigabe fehlt."""


def access_missing(f: dict[str, Any]) -> AccessMissing:
    return AccessMissing(i18n.t(
        f"Kein Zugriff auf {f['repo']}: Das Repo ist gesperrt. Auf https://huggingface.co/{f['repo']} die Lizenz akzeptieren "
        "(mit dem Konto, dessen Token in NVAI-open hinterlegt ist) und erneut laden. Anleitung mit Bildern: "
        f"{catalog.HF_GUIDE_URL['de']}",
        f"No access to {f['repo']}: the repo is gated. Accept the license on https://huggingface.co/{f['repo']} (with the "
        "account whose token is stored in NVAI-open) and download again. Illustrated guide: "
        f"{catalog.HF_GUIDE_URL['en']}"))


def _download_file(f: dict[str, Any], dest: Path, label: str, base: float, span: float,
                   on_progress: Callable[[float, str], None] | None,
                   should_stop: Callable[[], bool] | None) -> list[Path]:
    """Eine Datei bzw. ein Snapshot-Ordner eines Katalogeintrags nach `dest`."""
    # Direkte URL (Civitai): ohne huggingface_hub, gestreamt in eine .part-Datei.
    if f.get("url"):
        _download_url(f["url"], dest, label, base, span, on_progress, should_stop)
        return [dest]

    kwargs: dict[str, Any] = {}
    if on_progress:
        kwargs["tqdm_class"] = _progress_tqdm(on_progress, label, base, span, should_stop)
    token = hf_token()
    if token:
        kwargs["token"] = token

    # Snapshot: ganzes Repo als Ordner -- fuer Worker mit from_pretrained().
    if f.get("snapshot"):
        dest.mkdir(parents=True, exist_ok=True)
        (dest / SNAPSHOT_PARTIAL).touch()
        snapshot_download(
            repo_id=f["repo"],
            local_dir=str(dest),
            allow_patterns=f.get("allow_patterns"),
            # eine feste Revision (seit 1.2.0, Jeveration): das Repo darf sich ändern, ohne dass hier etwas anderes ankommt
            revision=f.get("revision"),
            **kwargs,
        )
        (dest / SNAPSHOT_PARTIAL).unlink(missing_ok=True)
        return [dest]

    dest.parent.mkdir(parents=True, exist_ok=True)
    stage = _stage_dir(f)
    try:
        cached = hf_hub_download(
            repo_id=f["repo"],
            filename=f["file"],
            local_dir=str(stage),
            revision=f.get("revision"),
            **kwargs,
        )
    except Exception as exc:  # noqa: BLE001 - huggingface_hub meldet Sperren als eigene Fehlerklassen
        if type(exc).__name__ in ("GatedRepoError", "RepositoryNotFoundError") or " 403 " in f" {exc} ":
            raise access_missing(f) from exc
        raise
    # Repos mit Unterordnern (split_files/...) landen verschachtelt -> flach ziehen,
    # damit ComfyUI die Datei in models/<target>/ findet.
    cached_path = Path(cached)
    if cached_path.resolve() != dest.resolve():
        cached_path.replace(dest)
    import shutil
    shutil.rmtree(stage, ignore_errors=True)  # Metadaten von huggingface_hub, leere Repo-Unterordner
    _prune_empty(stage.parent, dest.parent)
    return [dest]


def _stage_dir(f: dict[str, Any]) -> Path:
    """Eigener Zwischenordner je Repo für hf_hub_download (seit 1.8.1). huggingface_hub legt die Datei zuerst unter
    ihrem Repo-Pfad ab; direkt im Zielordner traf dieser Pfad die Datei eines anderen Modells (Chroma `ae.safetensors`
    als flux_ae = die VAE von Z-Image Turbo GGUF) und verschob oder überschrieb sie. Gleicher Datenträger wie das Ziel,
    also nur ein Umbenennen; abgebrochene Downloads setzen hier wieder an."""
    return file_path(f).parent / ".nvai-download" / re.sub(r"[^A-Za-z0-9._-]+", "--", f["repo"])


def _prune_empty(start: Path, stop: Path) -> None:
    """Raeumt leere Zwischenordner auf, die durch Repo-Unterpfade entstanden sind."""
    cur = start
    while cur != stop and cur.is_dir():
        try:
            next(cur.iterdir())
            return
        except StopIteration:
            parent = cur.parent
            cur.rmdir()
            cur = parent
        except OSError:
            return


def delete(entry: dict[str, Any], protect_ids: list[str] | None = None) -> dict[str, Any]:
    """Loescht die Modelldateien von der Platte. Der Katalogeintrag bleibt,
    damit man dasselbe Modell spaeter erneut laden kann.

    protect_ids: Modelle, deren Dateien tabu sind -- typischerweise solche, fuer
    die gerade ein Download laeuft. Sonst zieht man einem laufenden Job seine
    bereits geladenen Dateien unter den Fuessen weg.
    """
    if remote.active() and not runs_remote(entry):  # es liegt auf diesem PC, auch wenn gerade ein Server gewählt ist
        with remote.here():
            return delete(entry, protect_ids)
    removed, freed, failed = [], 0.0, []
    # Einmal vorab festhalten, was andere Modelle brauchen: waehrend des Loeschens
    # faellt ein Modell schon nach der ersten fehlenden Datei aus "installiert"
    # heraus und wuerde die restlichen geteilten Dateien nicht mehr schuetzen.
    keep = in_use_snapshot(entry["id"], protect_ids)
    if runs_remote(entry):
        return _delete_remote(entry, keep)
    for f in entry["files"]:
        if f.get("local"):  # gehört dem Nutzer und bleibt, wo es ist; der Endpunkt nimmt nur den Eintrag aus der Liste
            continue
        p = file_path(f)
        if not p.exists():
            continue
        # Snapshot-Ordner am Stueck entfernen.
        if f.get("snapshot"):
            import shutil

            size = _size_gb(p)
            shutil.rmtree(p, ignore_errors=True)
            if p.exists():
                failed.append(t(f"{p.name}: konnte nicht vollständig gelöscht werden", f"{p.name}: could not be deleted completely"))
            else:
                removed.append(p.name + "/")
                freed += size * 1024**3
            continue
        # Von mehreren Modellen geteilte Dateien (z.B. der umt5-Encoder) nicht
        # loeschen, solange ein anderes installiertes Modell sie noch braucht.
        if _shared_with_other_installed(entry["id"], f, protect_ids, keep=keep):
            failed.append(t(f"{p.name}: wird von einem anderen Modell benutzt", f"{p.name}: used by another model"))
            continue
        try:
            size = p.stat().st_size
            p.unlink()
            removed.append(p.name)
            freed += size
        except PermissionError:
            # Windows gibt eine geladene Datei nicht frei -- ComfyUI haelt sie noch.
            failed.append(t(f"{p.name}: in Benutzung. Erst „VRAM leeren“, dann erneut versuchen.",
                             f"{p.name}: in use. First “Free VRAM”, then try again."))
        except OSError as exc:
            failed.append(f"{p.name}: {exc}")

    # Cache von huggingface_hub im Zielordner mit aufraeumen
    for f in entry["files"]:
        cache = file_path(f).parent / ".cache" / "huggingface"
        if cache.exists() and not f.get("local"):
            import shutil
            shutil.rmtree(cache, ignore_errors=True)

    with _state_lock:
        active = _load_active()
        if active.get(entry["kind"]) == entry["id"] and removed:
            active.pop(entry["kind"], None)
            _save_active(active)

    return {
        "removed": removed,
        "freed_gb": round(freed / 1024**3, 2),
        "failed": failed,
    }


def _delete_remote(entry: dict[str, Any], keep: set[Path]) -> dict[str, Any]:
    """Wie delete, auf der Remote-GPU: geteilte Dateien bleiben. Aus einem Thread aufrufen."""
    server = remote.active() or {}
    mine = [(f, str(remote_models.rel(f))) for f in entry["files"] if _file_installed(f)]
    gone = [path for f, path in mine if file_path(f).resolve() not in keep]
    freed = remote.wait(remote_models.delete(server["id"], gone))
    with _state_lock:
        active = _load_active()
        if active.get(entry["kind"]) == entry["id"] and gone:
            active.pop(entry["kind"], None)
            _save_active(active)
    return {"removed": [Path(x).name for x in gone], "freed_gb": freed, "failed": [
        t(f"{Path(path).name}: wird von einem anderen Modell benutzt", f"{Path(path).name}: used by another model")
        for _, path in mine if path not in gone]}


def in_use_snapshot(exclude: str, protect_ids: list[str] | None = None) -> set[Path]:
    """Alle Dateien, die andere Modelle brauchen -- EINMAL vor dem Loeschen erfasst.

    Wichtig, dass das ein Schnappschuss ist: waehrend eines Loeschlaufs
    verschwinden Dateien, und ein Modell gilt schon nach der ersten fehlenden
    Datei nicht mehr als installiert. Live geprueft wuerde der Schutz also
    mitten im Lauf wegfallen und die restlichen geteilten Dateien mitreissen.
    """
    protected = set(protect_ids or [])
    keep: set[Path] = set()
    for e in all_entries():
        if e["id"] == exclude:
            continue
        if not is_installed(e) and e["id"] not in protected:
            continue
        for of in e["files"]:
            with contextlib.suppress(OSError), where(e):
                keep.add(file_path(of).resolve())
    return keep


def _shared_with_other_installed(
    model_id: str, f: dict[str, Any], protect_ids: list[str] | None = None,
    keep: set[Path] | None = None,
) -> bool:
    """Braucht ein anderes Modell diese Datei?

    `keep` ist der Schnappschuss aus in_use_snapshot(); ohne ihn wird live
    geprueft, was nur ausserhalb eines laufenden Loeschvorgangs sicher ist.
    """
    target = file_path(f)
    if keep is not None:
        with contextlib.suppress(OSError):
            return target.resolve() in keep
        return False
    return target.resolve() in in_use_snapshot(model_id, protect_ids)


def _slug(text: str) -> str:
    """Teil einer Modell-ID: Emojis und Satzzeichen aus Civitai-Namen werden zu "_"."""
    return re.sub(r"[^\w.-]+", "_", text.lower()).strip("_") or "lora"


# Lizenzen, unter denen Ergebnisse verkauft werden duerfen. Civitai nennt die Freigaben als
# Liste; "Image" heisst: erzeugte Bilder duerfen kommerziell genutzt werden.
_COMMERCIAL_LICENSES = {"apache-2.0", "mit", "cc-by-4.0", "cc0-1.0", "bsd-3-clause"}


def commercial_from_license(license_: str | None) -> bool:
    text = (license_ or "").strip()
    if text.lower().startswith("civitai:"):
        return "image" in {x.strip().lower() for x in text.split(":", 1)[1].split(",")}
    return text.lower() in _COMMERCIAL_LICENSES


def register_custom(
    repo: str, file: str, target: str = "checkpoints",
    kind: str = "image", family: str = "sdxl", workflow: str | None = "sdxl",
    license_: str | None = None, size_gb: float | None = None,
    trigger: str = "", source_url: str | None = None, url: str | None = None,
) -> dict[str, Any]:
    """Nimmt ein freies HF-Repo in den Nutzer-Katalog auf (Suche oder von Hand).

    LoRAs (kind "lora") landen in loras/, family ist ihre LoRA-Basis (loras.BASES). Mit url
    (Civitai) wird direkt von dort geladen; repo ist dann nur ein Name fuer die Anzeige.
    """
    prefix = "lora" if kind == "lora" else "custom"
    model_id = f"{prefix}-{_slug(repo.split('/')[-1])}-{_slug(Path(file).stem)}"
    fixed = next((e for e in ALL_MODELS if e["id"] == model_id), None)
    if fixed is not None:   # schon im festen Katalog (empfohlene LoRA): kein zweiter Eintrag
        return fixed
    entries = _load_user_catalog()
    for e in entries:
        if e["id"] == model_id:
            return e
    entry = {
        "id": model_id,
        "name": f"{repo} / {Path(file).name}",
        "kind": kind,
        "family": family,
        "workflow": workflow,
        "files": [{"repo": repo, "file": file, "target": target}],
        "size_gb": size_gb or 0.0,
        "vram_gb": {"sdxl": 8, "sd15": 4}.get(family, 0),
        "license": license_ or "siehe Repo",
        "commercial_ok": commercial_from_license(license_),
        "best_for": "von Hugging Face hinzugefügt",
        "description": (f"Aus der Suche hinzugefügt: https://huggingface.co/{repo}\n\n"
                        "Die Lizenz bitte im Repo prüfen, bevor Bilder veröffentlicht werden."),
        "pros": [],
        "cons": ["Nicht von NVAI-open getestet; die Lizenz steht nur im Repo"],
        "custom": True,
    }
    if kind == "lora":
        source = source_url or f"https://huggingface.co/{repo}"
        entry.update({
            "workflow": None, "vram_gb": 0, "trigger": trigger, "source_url": source,
            "best_for": loras.BASES.get(family, family),
            "description": (f"LoRA für {loras.BASES.get(family, family)}, hinzugefügt aus {source}\n\n"
                            "Die Lizenz bitte dort prüfen, bevor Ergebnisse veröffentlicht werden."),
        })
        if url:
            entry["files"][0]["url"] = url
    if family == "sd15":
        from .hfsearch import SD15_SIZES
        # Der Prompt-Hinweis kommt sprachabhaengig aus _custom_texts.
        entry["features"] = {"sizes": SD15_SIZES}
    entries.append(entry)
    _save_user_catalog(entries)
    return entry


def register_own(files: list[dict[str, Any]], name: str, kind: str, family: str, workflow: str | None, based_on: str | None = None,
                 model_gb: float = 0.0, precision: str = "", license_: str | None = None, source_url: str = "", trigger: str = "",
                 settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """Eigenes Modell in den Nutzer-Katalog (own_models, seit 1.15.0): Datei auf diesem PC oder Diffusionsmodell aus einem Repo,
    das mit Text-Encoder, VAE und Ablauf des Katalogmodells `based_on` rechnet."""
    here = files[0]["repo"] == own_models.LOCAL
    head = ("lora" if kind == "lora" else "own") if here else "custom"
    stem = Path(files[0]["file"]).stem
    base_id = f"{head}-{_slug(stem)}" if here else f"{head}-{_slug(files[0]['repo'].split('/')[-1])}-{_slug(stem)}"
    with _state_lock:
        entries = _load_user_catalog()
        key = [(f["repo"], f.get("local") or f["file"]) for f in files]
        same = next((e for e in entries if [(f["repo"], f.get("local") or f["file"]) for f in e["files"]] == key), None)
        if same is not None:
            return _with_base(same)
        taken = _CATALOG_IDS | {e["id"] for e in entries}
        model_id, i = base_id, 2
        while model_id in taken:
            model_id, i = f"{base_id}-{i}", i + 1
        entry: dict[str, Any] = {
            "id": model_id, "name": _clean_name(name) or stem, "kind": kind, "family": family, "workflow": workflow, "files": files,
            "size_gb": model_gb, "model_gb": model_gb, "vram_gb": {"sdxl": 8, "sd15": 4}.get(family, 0) if kind != "lora" else 0,
            "license": license_ or "siehe Quelle", "commercial_ok": commercial_from_license(license_), "best_for": "", "description": "",
            "pros": [], "cons": [], "trigger": (trigger or "").strip()[:300], "source_url": source_url, "precision": precision,
            "custom": True, "added": own_models.date()}
        if based_on:
            entry["based_on"] = based_on
        if settings:
            entry["own_features"] = {k: v for k, v in settings.items() if k in ("steps", "cfg")}
        if family == "sd15" and kind != "lora":
            from .hfsearch import SD15_SIZES
            entry["features"] = {"sizes": SD15_SIZES}
        entries.append(entry)
        _save_user_catalog(entries)
    return _with_base(entry)


def remove_custom(model_id: str) -> bool:
    entries = _load_user_catalog()
    rest = [e for e in entries if e["id"] != model_id]
    if len(rest) == len(entries):
        return False
    _save_user_catalog(rest)
    return True


# ------------------------------------------------------- eigene LoRA-Dateien (seit 0.5.24)
#
# Reddit-Frage 12.11.2026: „Is there any way to use the Loras you trained locally“. Eine Datei vom Rechner wird wie
# eine geladene LoRA behandelt: Eintrag im Nutzer-Katalog, Datei in loras/, die Basis (family) entscheidet, unter
# welchen Modellen sie erscheint. Die Zuordnung laesst sich spaeter aendern, auch fuer LoRAs aus der Suche.

UPLOAD_REPO = "upload"   # steht in files[].repo: die Datei kam vom Rechner, nicht aus einem Repo


def lora_dir() -> Path:
    return config.COMFY_MODEL_DIR / "loras"


def lora_expert(entry: dict[str, Any]) -> str:
    """Wan 14B: an welchen Experten die LoRA geht ("high", "low", "both"); bei anderen Basen leer."""
    if entry.get("kind") != "lora" or entry.get("family") != "wan-14b" or not entry.get("files"):
        return ""
    return loras.expert_for(entry, workflows.file_name(entry["files"][0])) or "both"


def _sentence(text: str) -> str:
    return text.rstrip(". ") + "."


def lora_models(base: str | None) -> list[str]:
    """Namen der Bild- und Videomodelle, die LoRAs dieser Basis nehmen, auch selbst hinzugefügte (etwa ein SD-1.5-Checkpoint
    aus der Suche). Gibt es keins, erschiene eine LoRA dieser Basis nirgends."""
    if not base:
        return []
    return [display_name(e) for e in all_entries()
            if e.get("kind") in ("image", "video") and base in loras.bases_for(e)]


def inspect_lora(header: dict[str, Any], file_name: str = "") -> dict[str, Any]:
    """Was eine Datei ist und wozu sie passt, aus ihrem safetensors-Kopf (vor dem Hochladen).

    family: am Kopf erkannte LoRA-Basis (None = nicht erkannt); suggested: sonst ein Vorschlag aus den Metadaten,
    den der Nutzer bestaetigt; catalog: Namen der Katalogmodelle, die sie nehmen; expert: High/Low laut Dateiname.
    """
    from .hfsearch import classify   # spaet: hfsearch importiert registry

    keys = [k for k in header if k != "__metadata__"]
    stem = Path(file_name.replace("\\", "/")).name
    if stem.lower().endswith(loras.SUFFIX):
        stem = stem[:-len(loras.SUFFIX)]
    out: dict[str, Any] = {"ok": False, "lora": False, "family": None, "suggested": None, "catalog": [],
                           "verdict": "", "trigger": "", "expert": None, "name": stem}
    if not loras.is_lora(keys):
        _, what = classify(keys)
        return out | {"verdict": t(f"Keine LoRA. Die Datei ist: {what}", f"Not a LoRA. The file is: {what}")}
    base, why = loras.detect(header, stem)
    targets = lora_models(base)
    hint = None if base else loras.metadata_base_hint(header)
    if base and targets:
        verdict = t(f"{_sentence(why)} Läuft mit: {', '.join(targets)}.",
                    f"{_sentence(why)} Runs with: {', '.join(targets)}.")
    elif base:
        verdict = t(f"{_sentence(why)} Im Katalog gibt es dafür kein Modell.",
                    f"{_sentence(why)} There is no model for it in the catalog.")
    elif hint:
        label = loras.BASES.get(hint, hint)
        verdict = t(f"{_sentence(why)} Laut den Metadaten der Datei vermutlich {label}: bitte bestätigen.",
                    f"{_sentence(why)} According to the file's metadata probably {label}: please confirm.")
    else:
        verdict = t(f"{_sentence(why)} Bitte von Hand zuordnen.", f"{_sentence(why)} Please assign it by hand.")
    # Name: der Dateiname. Titel aus den Metadaten waren an echten Dateien oft nichtssagend ("lora", "Qwen Image
    # LoRA", gemessen 12.11.2026 an 28 LoRAs).
    return out | {"ok": bool(base and targets), "lora": True, "family": base, "suggested": base or hint,
                  "catalog": targets, "verdict": verdict, "trigger": loras.trigger_from_metadata(header),
                  "expert": loras.expert_of(stem)}


def no_model_for(family: str) -> str:
    """Meldung, wenn kein Modell LoRAs dieser Basis nimmt: Hinzufügen und Zuordnen werden dann abgelehnt (die
    Oberfläche bietet solche Basen gar nicht an, die NVAI-open-App für den Mac lehnt sie ebenso ab)."""
    label = loras.BASES.get(family, family)
    return t(f"Für {label} gibt es hier kein Modell; die LoRA würde nirgends erscheinen. Gehört sie zu einem anderen "
             "Modell, die Zuordnung angeben.",
             f"There is no model for {label} here; the LoRA would show up nowhere. If it belongs to another model, "
             "give that assignment.")


def _clean_name(name: str) -> str:
    """Anzeigename ohne Schraegstriche (die LoRA-Auswahl kuerzt Namen sonst auf den Teil nach dem letzten "/")."""
    return re.sub(r"\s*[\\/]+\s*", " - ", name or "").strip(" -")[:120]


def _taken_lora_names() -> set[str]:
    """Belegte Dateinamen in loras/ (kleingeschrieben, Windows unterscheidet nicht): vorhandene Dateien und die
    Dateien aller Katalogeintraege, auch noch nicht geladener (sonst hielte eine spaetere empfohlene LoRA die
    hochgeladene Datei fuer schon geladen)."""
    names = {workflows.file_name(f).lower() for e in all_entries() for f in e["files"]
             if f.get("target") == "loras" and not f.get("snapshot")}
    folder = lora_dir()
    if folder.is_dir():
        names |= {p.name.lower() for p in folder.iterdir()}
    return names


def _free_lora_name(name: str) -> str:
    taken = _taken_lora_names()
    stem = name[:-len(loras.SUFFIX)]
    candidate, i = name, 2
    while candidate.lower() in taken:
        candidate, i = f"{stem}-{i}{loras.SUFFIX}", i + 1
    return candidate


def add_upload(part: Path, file_name: str, family: str, name: str, trigger: str = "", expert: str = "",
               size_bytes: int = 0, sha256: str = "") -> tuple[dict[str, Any], bool]:
    """Legt eine fertig hochgeladene, gepruefte Datei (part, liegt schon in loras/) unter einem freien Namen ab und
    nimmt sie in den Nutzer-Katalog auf. Ist dieselbe Datei (gleiche SHA-256) schon da, bleibt es bei der einen
    Kopie, sie bekommt nur die neuen Angaben. Gibt (Eintrag, schon_vorhanden) zurueck."""
    if family not in loras.BASES:
        raise ValueError(t(f"Unbekannte LoRA-Basis: {family}", f"Unknown LoRA base: {family}"))
    with _state_lock:
        same = next((e for e in _load_user_catalog() if e.get("uploaded") and sha256
                     and e.get("sha256") == sha256 and is_installed(e)), None)
        if same is not None:
            part.unlink(missing_ok=True)
            return update_lora(same["id"], family=family, trigger=trigger or None, name=name or None,
                               expert=expert or None), True
        final = _free_lora_name(file_name)
        os.replace(part, lora_dir() / final)
        entries = _load_user_catalog()
        taken = _CATALOG_IDS | {e["id"] for e in entries}
        base_id = f"lora-upload-{_slug(final[:-len(loras.SUFFIX)])}"
        model_id, i = base_id, 2
        while model_id in taken:
            model_id, i = f"{base_id}-{i}", i + 1
        entry: dict[str, Any] = {
            "id": model_id,
            "name": _clean_name(name) or final[:-len(loras.SUFFIX)],
            "kind": "lora",
            "family": family,
            "workflow": None,
            "files": [{"repo": UPLOAD_REPO, "file": final, "target": "loras"}],
            "size_gb": round(size_bytes / 1024**3, 2),
            "vram_gb": 0,
            # Selbst trainiert gehoert die LoRA dem Nutzer; was fuer Ergebnisse gilt, sagt die Beschreibung
            # (_custom_texts): die Lizenz des Grundmodells und gegebenenfalls die der Quelle.
            "license": "eigene Datei",
            "commercial_ok": True,
            "best_for": "", "description": "", "pros": [], "cons": [],
            "trigger": (trigger or "").strip()[:300],
            "source_url": "",
            "custom": True,
            "uploaded": True,
            "sha256": sha256,
            "added": time.strftime("%Y-%m-%d"),
        }
        if expert in loras.EXPERTS:
            entry["expert"] = expert
        entries.append(entry)
        _save_user_catalog(entries)
    return entry, False


def update_lora(model_id: str, family: str | None = None, trigger: str | None = None, name: str | None = None,
                expert: str | None = None) -> dict[str, Any]:
    """Zuordnung einer LoRA aus dem Nutzer-Katalog aendern (hochgeladen oder aus der Suche): Basis = unter welchen
    Modellen sie erscheint, Trigger-Woerter, Anzeigename, bei Wan 14B der Experte ("" = nach Dateiname).
    None laesst ein Feld, wie es ist. Die festen Katalog-LoRAs sind gemessen zugeordnet und bleiben so."""
    if family is not None and family not in loras.BASES:
        raise ValueError(t(f"Unbekannte LoRA-Basis: {family}", f"Unknown LoRA base: {family}"))
    if family is not None and not lora_models(family):
        raise ValueError(no_model_for(family))
    if expert is not None and expert not in ("", *loras.EXPERTS):
        raise ValueError(t(f"Unbekannter Experte: {expert} (high, low oder both)",
                           f"Unknown expert: {expert} (high, low or both)"))
    with _state_lock:
        if model_id in _CATALOG_IDS:
            raise ValueError(t("Diese LoRA gehört zum festen Katalog; ihre Zuordnung ist geprüft und bleibt fest.",
                               "This LoRA belongs to the fixed catalog; its assignment is tested and stays fixed."))
        entries = _load_user_catalog()
        entry = next((e for e in entries if e["id"] == model_id and e.get("kind") == "lora"), None)
        if entry is None:
            raise LookupError(t(f"Unbekannte LoRA: {model_id}", f"Unknown LoRA: {model_id}"))
        if family is not None:
            entry["family"] = family
        if trigger is not None:
            entry["trigger"] = trigger.strip()[:300]
        if name is not None and _clean_name(name):
            entry["name"] = _clean_name(name)
        if expert == "":
            entry.pop("expert", None)
        elif expert is not None:
            entry["expert"] = expert
        _save_user_catalog(entries)
    return entry


def annotate_lora(model_id: str, data: dict[str, Any]) -> None:
    """Zusatzangaben an einer LoRA des Nutzer-Katalogs, etwa trained (Lauf, Zwischenstand, Bilder, Einstellungen) fuer
    selbst trainierte LoRAs (lora_train.adopt)."""
    with _state_lock:
        entries = _load_user_catalog()
        entry = next((e for e in entries if e["id"] == model_id and e.get("kind") == "lora"), None)
        if entry is not None:
            entry.update(data)
            _save_user_catalog(entries)


# ------------------------------------------------------- aktives Modell

def _read_active(path: Path) -> dict[str, str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _remote_active_file() -> Path | None:
    """Eigene Wahl je Remote-GPU: Dort passen andere Fassungen als hier (INT8 statt NVFP4)."""
    server = remote.active()
    return config.DATA_DIR / "remote" / f"active_{server['id']}.json" if server else None


def _load_active() -> dict[str, str]:
    mine, far = _read_active(_ACTIVE_FILE), _remote_active_file()
    if far is None:
        return mine
    here = _kinds_here()
    return {**{k: v for k, v in _read_active(far).items() if k not in here}, **{k: v for k, v in mine.items() if k in here}}


def _save_active(data: dict[str, str]) -> None:
    config.ensure_dirs()
    far = _remote_active_file()
    if far is not None:
        here = _kinds_here()
        far.parent.mkdir(parents=True, exist_ok=True)
        # was der Server für eine Art gewählt hatte, die gerade hier rechnet, behält er
        kept = {k: v for k, v in _read_active(far).items() if k in here}
        far.write_text(json.dumps({**kept, **{k: v for k, v in data.items() if k not in here}}, indent=2), encoding="utf-8")
        mine = {k: v for k, v in _read_active(_ACTIVE_FILE).items() if k not in here}
        data = {**mine, **{k: v for k, v in data.items() if k in here}}
    _ACTIVE_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def audio_model_for(seconds: float | None, model_id: str | None = None) -> str | None:
    """Das Tonmodell für ein Stück dieser Länge (seit 1.9.16): das genannte, sonst das aktive. Schafft das aktive die Länge
    nicht (features.max_seconds, Stable Audio Open 47 s), das beste geladene, das sie schafft; bis dahin rechnete es ein
    Musikstück von 60 s ohne Hinweis über seine Grenze hinaus."""
    chosen = model_id or get_active_model("audio")
    if model_id or not chosen or not seconds or seconds <= audio_limit(chosen):
        return chosen
    longer = [m for m in list_models("audio") if m.installed and m.runnable and m.usable is not False
              and seconds <= audio_limit(m.id)]
    return min(longer, key=lambda m: preference(m, "music")).id if longer else chosen


def audio_limit(model_id: str | None) -> float:
    """Längstes Stück eines Tonmodells in Sekunden (300 = Grenze der Oberfläche)."""
    entry = get_entry(model_id) if model_id else None
    return float(((entry or {}).get("features") or {}).get("max_seconds") or 300)


def get_active_model(kind: str = "image") -> str | None:
    """Aktives Modell je Kategorie: das gewaehlte, solange es geladen ist und hier rechnet, sonst das beste geladene
    (best_model; bis 1.9.15 das erste im Katalog, bei Bildern SDXL neben Qwen-Image)."""
    with _state_lock:
        active = _load_active()
        chosen = active.get(kind)
        if chosen:
            entry = get_entry(chosen)
            if entry and is_installed(entry) and usable_here(entry):
                return chosen
        purpose = catalog.ACTIVE_PURPOSE.get(kind)
        if purpose:
            pick = best_model(purpose)
            if pick is not None:
                return pick.id
        runnable = installed_models(kind)
        # auch ohne ein hier rechnendes Modell eins nennen: Der Auftrag sagt dann, warum es nicht geht
        pick = next((m for m in runnable if m.recommended and m.usable is not False), None) or next(
            (m for m in runnable if m.usable is not False), None) or (runnable[0] if runnable else None)
        return pick.id if pick else None


def speech_languages(entry: dict[str, Any] | None) -> list[str]:
    return list(((entry or {}).get("features") or {}).get("languages") or [])


def kept_accent(language: str | None, clone_meta: dict[str, Any] | None, accent: str | None = None) -> str:
    """Sprache, in der der Akzent einer Stimmprobe bleiben soll und kann, sonst '' (seit 1.10.1; Nutzer 24.12.2026: „wenn ich
    english mit dialekt rede, soll auswählbar sein dialekt behalten oder entfernen“). Dafür muss der Wortlaut der Probe
    bekannt und sie in der Sprache des Textes gesprochen sein: eine Aufnahme aus dem Rekorder (meta.recorded) oder ein Take,
    der ihn schon behalten hat (meta.accent_kept) und ihn an die nächsten Sätze weitergibt."""
    meta, lang = clone_meta or {}, (language or "auto").lower()
    rec = meta.get("recorded") or {}
    spoken = str(meta.get("accent_kept") or (rec.get("language") if str(rec.get("said") or "").strip() else "") or "")
    return spoken if spoken and accent != "remove" and lang in ("auto", spoken) else ""


def pick_speech_model(language: str | None, model_id: str | None = None, clone_meta: dict[str, Any] | None = None,
                      described: bool = False, accent: str | None = None) -> str | None:
    """Das Sprachmodell für einen Auftrag (seit 1.9.8), damit ohne Suchen das beste Ergebnis herauskommt:

    - ausdrücklich gewählt (model_id): dieses;
    - eigene Aufnahme in der Sprache des Textes, deren Akzent bleiben soll (kept_accent): Qwen3-TTS mit ihrem Wortlaut
      (gemessen 24.12.2026 an vier starken Akzenten: er bleibt, die Stimme 0,93-0,97 ähnlich; Chatterbox spricht fast ohne
      ihn, 0,80-0,95);
    - Stimme aus einer echten Aufnahme (clone_meta: Meta der Aufnahme, kein Take von Qwen3-TTS) und eine Sprache, die
      Chatterbox spricht: Chatterbox (gemessen 14.12.2026: dieselbe Stimme 0,90-0,96 ähnlich, Qwen3-TTS 0,47-0,95);
    - sonst das aktive, wenn es die Sprache spricht (bei einer beschriebenen Stimme Qwen3-TTS, Chatterbox kann keine
      Beschreibung);
    - sonst ein installiertes, das die Sprache spricht (Türkisch: Chatterbox).
    Spricht keines die Sprache, das aktive; der Auftrag meldet dann, welches Modell fehlt."""
    if model_id:
        return model_id
    lang = (language or "auto").lower()
    active = get_active_model("speech")
    usable = [m.id for m in installed_models("speech") if usable_here(get_entry(m.id) or {"id": m.id})]

    def family(mid: str | None) -> str:
        return str((get_entry(mid) or {}).get("family") or "") if mid else ""

    def speaks(mid: str | None) -> bool:
        # „Automatisch“ erkennt nur Qwen3-TTS; Chatterbox braucht die Sprache (seit 1.9.16 hier berücksichtigt: War es das
        # aktive Modell, scheiterte jeder Satz ohne Sprache)
        if lang == "auto":
            return bool(mid) and family(mid) != "chatterbox"
        return bool(mid) and lang in speech_languages(get_entry(mid))

    chatterbox = next((m for m in usable if family(m) == "chatterbox"), None)
    qwen = next((m for m in usable if family(m) == "qwen3_tts"), None)
    if lang != "auto" and speaks(qwen) and kept_accent(lang, clone_meta, accent):
        return qwen
    if clone_meta is not None and lang != "auto" and speaks(chatterbox):
        from_qwen = bool(clone_meta.get("speech")) and family(clone_meta.get("model_id")) == "qwen3_tts"
        if not from_qwen:
            return chatterbox
    if speaks(active) and not (described and clone_meta is None and family(active) == "chatterbox" and speaks(qwen)):
        return active
    order = ([qwen, chatterbox] if clone_meta is None else [chatterbox, qwen]) + usable
    return next((m for m in order if speaks(m)), active)


def speech_missing_hint(language: str | None) -> str:
    """Hinweis, wenn kein installiertes Sprachmodell die Sprache spricht."""
    lang = (language or "").lower()
    for e in all_entries():
        if e.get("kind") == "speech" and lang in speech_languages(e) and not is_installed(e):
            return t(f"Für diese Sprache ({lang}) unter „Modelle“ {e['name']} laden.",
                     f"For this language ({lang}) download {e['name']} under “Models”.")
    return t(f"Kein Sprachmodell spricht {lang}.", f"No speech model speaks {lang}.")


def get_active_models() -> dict[str, str | None]:
    return {k: get_active_model(k) for k in ("image", "audio", "speech", "video", "3d")}


def set_active_model(model_id: str) -> str:
    entry = get_entry(model_id)
    if entry is None:
        raise ValueError(t(f"Unbekanntes Modell: {model_id}", f"Unknown model: {model_id}"))
    with _state_lock:
        active = _load_active()
        active[entry["kind"]] = model_id
        _save_active(active)
    return entry["kind"]
