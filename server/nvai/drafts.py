"""Entwürfe, aus denen der fertige Clip weiterrechnet (seit 1.10.0).

LTX-2.5 rechnet ein Video in zwei oder drei Stufen (erst in halber Größe, dann in voller), MiniMax H3 mit „Bestes Bild“ in
zwei Durchgängen. In der ersten Stufe entstehen Bewegung, Einstellung und Ton, danach kommt nur noch Detail dazu. Ein Entwurf
(`draft` am Auftrag) hört nach dieser ersten Stufe auf, dekodiert sie als kleines Video und hebt ihr Latent auf
(meta.latent). Gefällt er, rechnet „⇧ Final“ genau dort weiter: derselbe Clip, dieselbe Bewegung, derselbe Ton, nur schärfer.
Entwurf und Final dauern zusammen kaum länger als der fertige Clip auf direktem Weg.

Bis 1.9.16 war ein Entwurf ein eigener, kleinerer Clip, und „Final“ rechnete ihn mit demselben Seed noch einmal groß: ähnlich,
aber nicht gleich. Diesen Weg gibt es weiter, wo es keine erste Stufe gibt (Endbild und Schleife bei LTX-2.5, andere Modelle,
die Vulkan-Engine) und für ältere Entwürfe.

Am Entwurf steht unter meta.draft der ganze Auftrag des fertigen Clips. Fehlt das Latent (gelöscht, aus einem Paket ohne
Zwischenstände), rechnet „Final“ mit denselben Angaben ganz neu: dieselbe erste Stufe, nur dauert es länger.
"""
from __future__ import annotations

import copy
import json
import shutil
import struct
from pathlib import Path
from typing import Any

from . import cleanup, config, db, registry, resume
from .i18n import t

# Wege von LTX-2.5 ohne eigene erste Stufe (workflows._build_ltx2): Endbild und Schleife rechnen in einem Zug in voller Größe,
# Layout-To-Render und Verlängern haben ihren eigenen Ablauf
_LTX_ONE_STAGE = ("guide_asset_id", "end_image_asset_id", "loop", "extend_asset_id")
# Gehört zum Entwurfslauf, nicht zum fertigen Clip
_RUN_KEYS = ("draft", "draft_asset_id", "run_seed", "run_engine", "ignore_busy_gpu", "studio_final", "stage_latent")
# Was die Vorwahl des Modells offen gelassener Felder ergab: Der fertige Clip muss genau damit weiterrechnen, auch wenn sich
# die Vorwahl inzwischen geändert hat
_RESOLVED = ("quality", "loras", "int8_attention", "sparse_attention", "step_cache", "lip_delay_ms")


def stage(entry: dict[str, Any], p: dict[str, Any]) -> str | None:
    """Die Stufe, nach der ein Entwurf dieses Auftrags aufhört („d1“/„s1“ LTX-2.5, „pass1“ MiniMax H3); None, wenn dieser Weg
    keine hat. p.quality muss schon feststehen (preselect, jobs._apply_recommended)."""
    if not registry.features_for(entry).get("draft_stage"):
        return None
    if entry.get("workflow") == "ltx25":
        if any(p.get(k) for k in _LTX_ONE_STAGE) or p.get("quality") == "full":
            return None
        return "d1" if p.get("quality") == "dfr" else "s1"
    return "pass1" if p.get("quality") == "refine" else None


def size(entry: dict[str, Any], w: int, h: int) -> tuple[int, int]:
    """Größe des Entwurfs zu einem fertigen Clip in w × h: LTX-2.5 die halbe. MiniMax H3 schon die volle: Sein erster Durchgang
    rechnet kleiner, vergrößert aber noch das Latent, und daraus kommt die Vorschau (weich, aber in der Größe des fertigen Clips)."""
    if entry.get("workflow") == "ltx25":
        return int(w) // 2, int(h) // 2
    from . import tela
    return tela.refine_sizes(w, h)[1]


def why_not(entry: dict[str, Any], p: dict[str, Any]) -> str:
    """Meldung für einen verlangten Entwurf, den dieser Weg nicht hat, mit dem kleinen Format als Ausweg."""
    small = (registry.features_for(entry).get("draft_final") or {}).get("draft") or {"w": 832, "h": 480}
    a, b = max(small["w"], small["h"]), min(small["w"], small["h"])
    out = t(f" Stattdessen klein rechnen, etwa {a} × {b}, und den besten Clip danach groß.",
            f" Render small instead, such as {a} × {b}, and the best clip large afterwards.")
    if entry.get("workflow") == "ltx25" and p.get("extend_asset_id"):
        return t("Beim Verlängern gibt es keinen Entwurf: Das neue Stück braucht das Format des Videos.",
                 "Extending has no draft: the new piece needs the size of the video.")
    if entry.get("workflow") == "ltx25":
        return t("Mit Endbild, Schleife oder Layout-Video rechnet LTX-2.5 anders, ein Entwurf mit eigener erster Stufe geht dort "
                 "nicht.", "With an end image, a loop or a layout video LTX-2.5 computes differently; a draft with its own "
                           "first stage does not work there.") + out
    return t("Dieses Modell rechnet hier keinen Entwurf, aus dem der fertige Clip weiterginge.",
             "This model computes no draft here that the finished clip could continue from.") + out


# ----------------------------------------------------------------------------------------- Entwurf

def meta(raw: dict[str, Any], p: dict[str, Any], stage_name: str, asked: dict[str, Any]) -> dict[str, Any]:
    """meta.draft: die Stufe, Größe und Qualität des fertigen Clips und der Auftrag dafür. raw = der Auftrag, wie er kam,
    p = mit allem, was unterwegs feststand, asked = Größe, Länge und Bildrate vor Anschluss und Ton (die rechnet der
    fertige Clip selbst wieder dazu)."""
    request = {k: copy.deepcopy(v) for k, v in raw.items() if k not in _RUN_KEYS}
    request.update({k: v for k, v in asked.items() if v is not None})
    request.update({k: copy.deepcopy(p.get(k)) for k in _RESOLVED if p.get(k) is not None})
    request["recommended"] = False  # alles, was die Vorwahl füllt, steht jetzt ausdrücklich da
    return {"stage": stage_name, "width": int(p["width"]), "height": int(p["height"]), "quality": p.get("quality"),
            "request": request}


def keep(resume_dir: str | None, stage_name: str, clip: Path) -> str | None:
    """Das gesicherte Latent der ersten Stufe neben den Clip legen; der Dateiname für meta.latent. Fehlt es oder ist kein
    Platz, bleibt der Entwurf trotzdem gültig (siehe oben)."""
    src = Path(resume_dir) / f"{stage_name}{resume.SUFFIX}" if resume_dir else None
    if src is None or resume._header(src) is None:
        return None
    dst = clip.with_name(f"{clip.stem}_latent{resume.SUFFIX}")
    try:
        shutil.move(str(src), str(cleanup.expect(dst)))
    except OSError as exc:
        print(f"[NVAI-open] draft latent not kept: {exc}")
        dst.unlink(missing_ok=True)
        return None
    return dst.name


def keep_first(p: dict[str, Any], clip: Path) -> str | None:
    """Die erste Stufe eines Clips aus „Bestes Bild“ (MiniMax H3 in ComfyUI) neben ihn legen; daraus rechnet „Finalisieren“.
    Beim „Final“ aus einem Entwurf ist es dessen Latent, als eigene Kopie: Der Entwurf lässt sich danach löschen."""
    if not p.get("stage_latent"):
        return keep(p.get("resume_dir"), "pass1", clip)
    dst = clip.with_name(f"{clip.stem}_latent{resume.SUFFIX}")
    try:
        shutil.copyfile(p["stage_latent"], cleanup.expect(dst))
    except OSError as exc:
        print(f"[NVAI-open] first stage not kept: {exc}")
        dst.unlink(missing_ok=True)
        return None
    return dst.name


# Kopf der Latent-Dateien, die tela schreibt und liest (--canvas): „video“ und „audio“ ohne Stapel-Dimension
TELA_LATENT = {"format": "tela_av_latent_v1", "family": "h3"}


def for_tela(src: Path, dst: Path) -> None:
    """Die erste Stufe so nach dst legen, wie tela sie liest. ComfyUI (Knoten NVAILatentCheckpoint) speichert dieselben Zahlen
    unter anderen Namen und mit einer Stapel-Dimension davor: Nur der Dateikopf ändert sich, der Rest wird kopiert. So geht es
    in beide Richtungen weiter, auch wenn der Rechenweg inzwischen gewechselt hat (umgekehrt liest nvai_video.latent_from_file)."""
    with src.open("rb") as f:
        head = json.loads(f.read(struct.unpack("<Q", f.read(8))[0]))
        head.pop("__metadata__", None)
        if set(head) == {"samples.0", "samples.1"}:
            if any(x["dtype"] != "F32" or x["shape"][0] != 1 for x in head.values()):
                raise RuntimeError(t(f"Mit dieser ersten Stufe rechnet tela nicht weiter: {src.name}",
                                     f"tela cannot continue from this first stage: {src.name}"))
            new = {name: {**head[key], "shape": head[key]["shape"][1:]} for name, key in (("video", "samples.0"), ("audio", "samples.1"))}
            raw = json.dumps({"__metadata__": TELA_LATENT, **new}).encode("utf-8")
            raw += b" " * (-len(raw) % 8)
            with dst.open("wb") as out:
                out.write(struct.pack("<Q", len(raw)) + raw)
                shutil.copyfileobj(f, out, 1 << 20)
            return
    shutil.copyfile(src, dst)


def is_draft(asset: Any) -> bool:
    """Ein Entwurf mit dem Auftrag für den fertigen Clip (seit 1.10.0)."""
    return bool(asset is not None and isinstance((asset.meta or {}).get("draft"), dict)
                and (asset.meta["draft"].get("request")))


def latent_path(asset: Any) -> Path | None:
    """Das behaltene Latent eines Clips (meta.latent), wenn es noch da ist."""
    name = (asset.meta or {}).get("latent") if asset is not None else None
    path = config.ASSET_DIR / name if name else None
    return path if path is not None and path.exists() else None


def final_size(asset: Any) -> tuple[int, int] | None:
    """Größe des fertigen Clips zu einem Entwurf; None, wenn es keiner ist."""
    if not is_draft(asset):
        return None
    d = asset.meta["draft"]
    return int(d["width"]), int(d["height"])


# ------------------------------------------------------------------------------------------- Final

def final_of(asset_id: str | None) -> str | None:
    """Der fertige Clip zu einem Entwurf, wenn es ihn gibt; für alles andere der Clip selbst."""
    asset = db.get_asset(asset_id) if asset_id else None
    if not is_draft(asset):
        return asset_id if asset is not None else None
    done = db.get_asset(str((asset.meta or {}).get("final_asset_id") or ""))
    return done.id if done is not None and (config.ASSET_DIR / done.filename).exists() else None


def problem(asset: Any, chained: bool = False) -> str:
    """Warum sich aus diesem Entwurf gerade kein fertiger Clip rechnen lässt; leer, wenn es geht. chained: Der Clip davor wird
    im selben Zug fertig gerechnet."""
    if asset is None or not (config.ASSET_DIR / asset.filename).exists():
        return t("Video nicht gefunden.", "Video not found.")
    entry = registry.get_entry(asset.model_id or "")
    if entry is None or not (registry.is_installed(entry) or registry.version_there(entry)):  # version_there: INT8 auf dem Server
        name = (asset.meta or {}).get("model_name") or asset.model_id or ""
        return t(f"Das Modell des Entwurfs ist nicht mehr da ({name}): unter „Modelle“ laden.",
                 f"The draft's model is no longer there ({name}): download it under “Models”.")
    req = asset.meta["draft"]["request"]
    for key, de, en in (("image_asset_id", "Startbild", "start image"), ("end_image_asset_id", "Endbild", "end image"),
                        ("audio_asset_id", "vorgegebene Ton", "given sound")):
        src = db.get_asset(req[key]) if req.get(key) else None
        if req.get(key) and (src is None or not (config.ASSET_DIR / src.filename).exists()):
            return t(f"Das {de} des Entwurfs ist gelöscht; ohne es geht es nicht weiter." if key != "audio_asset_id" else
                     f"Der {de} des Entwurfs ist gelöscht; ohne ihn geht es nicht weiter.",
                     f"The draft's {en} has been deleted; it cannot continue without it.")
    chain = req.get("chain_asset_id")
    if not chain and req.get("image_asset_id"):
        # Das Studio schließt auch über das letzte Bild an (kein Vorlauf aus dem Clip davor); ist jener gelöscht, gibt es das
        # Bild trotzdem noch
        start = db.get_asset(req["image_asset_id"])
        before = (start.meta or {}).get("studio_last_frame_of") if start is not None else None
        chain = before if before and db.get_asset(before) is not None else None
    if chain and not chained and final_of(chain) is None:
        gone = db.get_asset(chain) is None
        return t("Der Clip, an den dieser anschließt, ist gelöscht." if gone else
                 "Anschluss: Erst den Clip davor fertig rechnen, sein Ende ist hier der Anfang.",
                 "The clip this one continues from has been deleted." if gone else
                 "Chained: finish the clip before it first, its end is the beginning here.")
    return ""


def request(asset: Any) -> dict[str, Any]:
    """Der Auftrag (txt2video), der aus dem Entwurf den fertigen Clip macht: mit seinem Latent ab der zweiten Stufe, ohne es
    ganz neu mit denselben Angaben."""
    out = copy.deepcopy(asset.meta["draft"]["request"])
    for k in _RUN_KEYS:
        out.pop(k, None)
    entry = registry.get_entry(asset.model_id or "") or {}
    if entry and not registry.is_installed(entry):
        entry = registry.version_there(entry) or entry
    feats = registry.features_for(entry) if entry else {}
    out["model_id"] = entry.get("id") or asset.model_id
    out["seed"] = (asset.meta or {}).get("seed")
    if out.get("int8_attention") and not feats.get("int8_attention"):  # auf einer anderen Karte gerechnet
        out["int8_attention"] = None
    if out.get("step_cache") and not feats.get("step_cache"):
        out["step_cache"] = None
    sparse = feats.get("sparse_attention") or []
    if out.get("sparse_attention") and out["sparse_attention"] not in sparse:  # etwa Spark auf einem Server mit älterem ComfyUI
        out["sparse_attention"] = "sol-attn" if "sol-attn" in sparse else None
    if out.get("audio_asset_id") and out.get("lip_delay_ms") is None:
        out["lip_delay_ms"] = 0  # Entwurf vor 1.11.0: sein Mund folgt dem Ton ohne Ausgleich, der fertige Clip dann auch
    if out.get("chain_asset_id"):
        out["chain_asset_id"] = final_of(out["chain_asset_id"]) or out["chain_asset_id"]
    if latent_path(asset) is not None:
        out["draft_asset_id"] = asset.id
    return out


def source(p: dict[str, Any]) -> Any:
    """Beim Rechnen des fertigen Clips: der Entwurf zu p.draft_asset_id; sein Latent steht danach in p.stage_latent."""
    asset = db.get_asset(p["draft_asset_id"])
    if not is_draft(asset):
        raise RuntimeError(t(f"Entwurf nicht gefunden: {p['draft_asset_id']}", f"Draft not found: {p['draft_asset_id']}"))
    path = latent_path(asset)
    if path is not None:
        p["stage_latent"] = str(path)
    return asset


def check_size(asset: Any, w: int, h: int) -> None:
    """Der fertige Clip muss so groß sein, wie der Entwurf geplant war, sonst passt sein Latent nicht (etwa wenn der Clip, an
    den er anschließt, inzwischen ein anderer ist)."""
    want = final_size(asset)
    if want and want != (int(w), int(h)):
        raise RuntimeError(t(
            f"Der Entwurf ist für {want[0]} × {want[1]} gerechnet, sein Anschluss hat {w} × {h}: die Szene neu erzeugen.",
            f"The draft was made for {want[0]} × {want[1]}, the clip it continues from has {w} × {h}: generate the scene "
            "again."))
