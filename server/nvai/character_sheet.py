"""Charakterblatt (seit 1.8.5; Nutzer: „beim generieren einen abschnitt mit character sheets fürs video erstellen …
mit face korrekturen eingebaut und automatisiert“). Ein Blatt je Figur, als Referenz für Videos (MiniMax H3 Referenz,
im Prompt <Picture 1> …) und für Standbilder: links eine große Nahaufnahme, rechts vier Ansichten der ganzen Figur
(vorn, Dreiviertel, Profil, Rücken) auf hellgrauem Grund. FLUX 3 malt es ohne Prompt-Ausbau, damit Aufbau und Anzahl
bleiben, wie verlangt (der Ausbauer erfindet sonst Dazugedichtetes); auf Wunsch mit einem Foto als Vorlage fürs Gesicht.

Danach die Augen: In 1920 × 1280 sind die Köpfe der kleinen Ansichten 90–140 px hoch, darunter fehlen die Pupillen (an
den ersten acht Blättern in allen). Wie „Gesicht nachrechnen“ (face_fix) wird jedes kleine Gesicht vergrößert
ausgeschnitten, weichgezeichnet, mit FLUX 3 und der großen Nahaufnahme als Vorlage neu gemalt und deckungsgleich
zurückgesetzt (face_tools prepare/composite). Gefunden werden die Gesichter mit face_tools detect-all (frontal und
Profil); die Nahaufnahme ist das größte, nachgerechnet werden höchstens drei kleine rechts davon, die mit ähnlicher
Größe auf einer Höhe stehen (die Kopfzeile). Fehltreffer an Füßen oder Mänteln liegen nicht in dieser Zeile.
"""
from __future__ import annotations

import json
import random
import shutil
import statistics
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from . import comfy, config, db, face_fix, workflows
from .i18n import t
from .jobs import JobContext, _ensure_backend, _name, _restore_model, register
from .schemas import Job

WIDTH, HEIGHT = 1920, 1280
MAX_SMALL = 3          # vorn, Dreiviertel, Profil; die Rückenansicht hat kein Gesicht
# Gemessen auf einer RTX 5060 Ti 16 GB (6.12.2026, Auftrag mit zwei Blättern): Blatt 1920 × 1280 rund 29 s, je
# Gesicht rund 47 s (von Hand mit warmem FLUX 38 s), also rund 170 s je Blatt
SHEET_S, FACE_S = 29.0, 47.0
TEMPLATE = (
    "Photographic character reference sheet for a film production, shot in a neutral studio with soft even daylight "
    "on a plain light grey seamless background. {who} appears five times. On the left half, a large close-up portrait "
    "of the face, looking straight into the camera with a calm expression. On the right half, four smaller full-body "
    "views standing from head to toe, side by side in one row: facing the camera, a three-quarter view, a side "
    "profile facing right, and a view from behind. {description} Same face, hair and clothing in every view. No "
    "text, no labels, no frames.")


def prompt_for(description: str, photo: bool) -> str:
    who = "The same person as in the first image" if photo else "The same person"
    return TEMPLATE.format(who=who, description=description.strip().rstrip(".") + "." if description.strip() else "")


def pick_faces(faces: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Nahaufnahme (das größte Gesicht) und die kleinen Gesichter der Kopfzeile, links nach rechts."""
    if not faces:
        return None, []
    close = max(faces, key=lambda f: f["w"] * f["h"])
    cand = [f for f in faces if f is not close and f["x"] >= close["x"] + close["w"] and f["w"] < close["w"] * 0.5]
    if not cand:
        return close, []

    def cy(f: dict[str, Any]) -> float:
        return f["y"] + f["h"] / 2

    def near(a: dict[str, Any], b: dict[str, Any]) -> bool:
        return abs(cy(a) - cy(b)) < 0.6 * max(a["h"], b["h"]) and 0.6 < a["w"] / b["w"] < 1.6

    # die Zeile mit den meisten ähnlichen Köpfen; bei Gleichstand frontal und weiter oben
    best = max(cand, key=lambda f: (sum(near(f, g) for g in cand), f.get("kind") == "frontal", -cy(f)))
    row = sorted((f for f in cand if near(f, best)), key=lambda f: (f.get("kind") != "frontal", -f["score"]))
    out: list[dict[str, Any]] = []
    for f in row:  # nie zwei Kästen auf demselben Kopf
        if all(abs((f["x"] + f["w"] / 2) - (g["x"] + g["w"] / 2)) > 0.6 * max(f["w"], g["w"]) for g in out):
            out.append(f)
    return close, sorted(out[:MAX_SMALL], key=lambda f: f["x"])


async def _repair(ctx: JobContext, entry: dict[str, Any], sheet: Path, tmp: Path, seed: int, label: str,
                  span: tuple[float, float]) -> tuple[Path, dict[str, Any]]:
    """Kleine Gesichter eines Blatts nachrechnen; gibt das neue Blatt und was geschah zurück."""
    faces = (await face_fix._run("detect-all", sheet))["faces"]
    close, small = pick_faces(faces)
    info: dict[str, Any] = {"faces_found": len(faces), "closeup": close, "fixed": [], "seconds": []}
    if close is None or not small:
        return sheet, info
    ref_crop, ref_soft = tmp / "nah.png", tmp / "nah_weich.png"
    await face_fix._run("prepare", sheet, json.dumps(close), ref_crop, ref_soft)
    ref_name = comfy.stage_input(ref_crop)
    cur = sheet
    for k, face in enumerate(small):
        frac = span[0] + (span[1] - span[0]) * k / len(small)
        ctx.progress(frac, f"{label} · " + t(f"rechnet Gesicht {k + 1} von {len(small)} nach",
                                             f"recomputing face {k + 1} of {len(small)}"))
        crop, soft = tmp / f"k{k}.png", tmp / f"k{k}_weich.png"
        await face_fix._run("prepare", cur, json.dumps(face), crop, soft)
        pp = {"prompt": face_fix.PROMPT, "negative_prompt": "",
              "reference_images": [comfy.stage_input(soft), ref_name], "width": 1024, "height": 1024,
              "batch_size": 1, "seed": seed + 1 + k, "reference_megapixels": 1.0, "upsample_prompt": False}
        graph, _ = workflows.build(entry, pp)
        t0 = time.time()
        outs = await comfy.run_workflow(graph, timeout=900.0)
        if not outs:
            raise RuntimeError(t("ComfyUI lieferte kein Bild zurück.", "ComfyUI returned no image."))
        nxt = tmp / f"blatt_{k}.png"
        align = await face_fix._run("composite", cur, outs[0], crop, json.dumps(face), nxt)
        for f in outs:
            Path(f).unlink(missing_ok=True)
        info["fixed"].append({**face, "align": align})
        info["seconds"].append(round(time.time() - t0, 1))
        cur = nxt
    return cur, info


@register("character_sheet")
async def _character_sheet(job: Job, ctx: JobContext) -> list[str]:
    p = job.params
    description = str(p.get("description") or "").strip()
    photo = db.get_asset(p["photo_asset_id"]) if p.get("photo_asset_id") else None
    if p.get("photo_asset_id") and (photo is None or not (config.ASSET_DIR / photo.filename).exists()):
        raise RuntimeError(t("Foto nicht gefunden.", "Photo not found."))
    if not description and photo is None:
        raise RuntimeError(t("Beschreibe die Figur (Aussehen, Alter, Haare, Kleidung) oder wähle ein Foto.",
                             "Describe the character (looks, age, hair, clothing) or choose a photo."))
    count = max(1, min(4, int(p.get("count") or 2)))
    seed = int(p["seed"]) if p.get("seed") is not None else random.randint(0, 2 ** 31 - 1)
    entry = _restore_model({"model_id": p.get("model_id")})
    await face_fix._ensure_opencv(ctx)
    await _ensure_backend(ctx)
    comfy.set_loaded_model(_name(entry))
    prompt = prompt_for(description, photo is not None)
    tmp = Path(tempfile.mkdtemp(prefix="nvai_sheet_", dir=config.DATA_DIR))
    try:
        ctx.progress(0.03, t(f"malt {count} Charakterblätter", f"painting {count} character sheets") if count > 1
                     else t("malt ein Charakterblatt", "painting one character sheet"))
        pp: dict[str, Any] = {"prompt": prompt, "negative_prompt": "", "width": WIDTH, "height": HEIGHT,
                              "batch_size": count, "seed": seed, "upsample_prompt": False}
        if photo is not None:
            pp["reference_images"] = [comfy.stage_input(config.ASSET_DIR / photo.filename)]
            pp["reference_megapixels"] = 1.0
        graph, _ = workflows.build(entry, pp)
        t0 = time.time()

        def on_progress(frac: float, step: str) -> None:
            ctx.progress(0.03 + frac * 0.22, t("malt die Blätter", "painting the sheets") + f" · {step}")

        sheets = await comfy.run_workflow(graph, on_progress=on_progress, timeout=900.0)
        if not sheets:
            raise RuntimeError(t("ComfyUI lieferte kein Bild zurück.", "ComfyUI returned no image."))
        paint_s = round(time.time() - t0, 1)
        ids: list[str] = []
        for i, src in enumerate(sheets):
            local = tmp / f"roh_{i}.png"
            shutil.move(str(src), local)
            span = (0.25 + 0.75 * i / len(sheets), 0.25 + 0.75 * (i + 1) / len(sheets))
            label = t(f"Blatt {i + 1} von {len(sheets)}", f"sheet {i + 1} of {len(sheets)}")
            final, info = (await _repair(ctx, entry, local, tmp, seed + 100 * (i + 1), label, span)
                           if p.get("face_fix", True) else (local, {"fixed": []}))
            out = config.ASSET_DIR / f"{uuid.uuid4().hex[:12]}_nvai_sheet.png"
            shutil.copy(final, out)
            asset = db.create_asset(
                kind="image", filename=out.name, job_id=job.id, prompt=description or prompt, model_id=entry["id"],
                meta={"model_name": _name(entry), "seed": seed, "width": WIDTH, "height": HEIGHT, "caption": prompt,
                      "character_sheet": {"description": description, "photo_asset_id": photo.id if photo else None,
                                          "index": i, "faces_fixed": len(info.get("fixed") or []),
                                          "faces": info, "seconds": {"paint": paint_s,
                                                                     "faces": info.get("seconds") or []}}})
            ids.append(asset.id)
        return ids
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def estimate_seconds(p: dict[str, Any]) -> float:
    """Rechenzeit auf der Referenzkarte: je Blatt Malen und drei Gesichter (ohne Nachrechnen nur Malen)."""
    count = max(1, min(4, int(p.get("count") or 2)))
    faces = MAX_SMALL if p.get("face_fix", True) else 0
    return count * (SHEET_S + faces * FACE_S)
