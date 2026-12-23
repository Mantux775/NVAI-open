"""Standbilder aus einem Video als Referenzbilder (seit 1.9.14).

Anlass: Ein Tester wollte wie bei Cloud-Diensten einen Clip als Referenz geben, aus dem nur das Aussehen der Person
kommt, während die Bewegung neu aus dem Prompt entsteht (etwa aus einem Clip bis zur Hüfte ein Gang in ganzer Figur).
Das Vorlagenvideo von MiniMax H3 Referenz (<Video 1>) gibt dagegen Kamera und Bewegung vor. Hier werden Bilder mit gut
sichtbarem Gesicht aus dem Video gezogen und als Bilder angelegt (face_tools.py stills: scharf, möglichst groß,
verschieden in Zeit, Kopfdrehung und Ausschnitt; nur CPU, rund 5 s für einen Clip von 5 s in 720 × 1280). Die
Oberfläche legt sie als <Picture n> zu den Referenzen; der Prompt sagt dann, dass alle dieselbe Person zeigen.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from . import comfy, config, db, face_fix, jobs, registry, studio
from .i18n import t

MAX_COUNT = 9
DEFAULT_COUNT = 4


class StillsError(ValueError):
    """Eingabe passt nicht (kein Video, unbekanntes Asset): 422 statt 500."""


def _fmt_s(sec: float) -> str:
    return f"{sec:.2f}"


def reference_stills(asset_id: str, count: int = DEFAULT_COUNT, project_id: str | None = None) -> dict[str, Any]:
    """Bis zu `count` Standbilder des Videos `asset_id` als neue Bilder (kind upload, meta.still_of), das beste frontale
    zuerst, die übrigen nach der Zeit. Mit project_id im Projektordner, sonst auf der obersten Ebene. Gelesen wird der
    verlustfreie Master, wenn es einen gibt. Erbt die Veröffentlichungs-Marke des Videos (MiniMax H3)."""
    src = db.get_asset(asset_id)
    if src is None:
        raise StillsError(t(f"Asset nicht gefunden: {asset_id}", f"Asset not found: {asset_id}"))
    path = config.ASSET_DIR / src.filename
    # wie beim Hochskalieren: auch ein hochgeladenes Video (Art „upload“)
    if not (src.kind == "video" or (src.kind == "upload" and comfy.kind_for(path) == "video")) or not path.exists():
        raise StillsError(t("Standbilder gehen nur aus einem Video.", "Stills only come from a video."))
    source = jobs.master_path(src) or path
    count = max(1, min(MAX_COUNT, int(count or DEFAULT_COUNT)))
    folder = ""
    if project_id:
        p = studio.load(project_id)
        had = p.get("folder")
        folder = studio.project_folder(p)
        if not had:
            studio._save(p)
    tmp = Path(tempfile.mkdtemp(prefix="nvai_stills_", dir=config.DATA_DIR))
    try:
        proc = subprocess.run([str(face_fix._opencv_python()), "-I", str(face_fix.TOOLS), "stills", str(source),
                               str(tmp), str(count)], capture_output=True, text=True, errors="replace", timeout=900,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if proc.returncode != 0:
            raise RuntimeError(t(f"Standbilder fehlgeschlagen: {proc.stderr[-400:]}",
                                 f"Taking the stills failed: {proc.stderr[-400:]}"))
        info = json.loads(proc.stdout.strip().splitlines()[-1])
        title = (src.prompt[:40] if src.prompt else "") or Path(str((src.meta or {}).get("original_name") or "")).stem[:40] \
            or asset_id
        badge = registry.badge_model_of(src)
        assets, stills = [], []
        # rückwärts anlegen: Die Bildauswahl zeigt die neuesten zuerst, so steht <Picture 1> links
        for s in reversed(info.get("stills") or []):
            name = f"{folder}/{db.new_id('upl')}.png" if folder else f"{db.new_id('upl')}.png"
            dest = config.ASSET_DIR / name
            try:
                os.replace(s["file"], dest)
            except OSError:
                shutil.move(s["file"], dest)  # anderes Laufwerk (Datenordner per Junction)
            sec = _fmt_s(float(s["time"]))
            label = t(f"Standbild bei {sec.replace('.', ',')} s aus „{title}“", f'Still at {sec} s from "{title}"')
            meta: dict[str, Any] = {"still_of": asset_id, "media_s": s["time"], "reference_still": True}
            if s.get("eyes") is not None:
                meta.update(eyes=s["eyes"], frontal=bool(s.get("frontal")))
            if badge:
                meta["badge_model"] = badge
            a = db.create_asset(kind="upload", filename=name, prompt=label, model_id=badge, meta=meta)
            assets.append(a)
            stills.append({"asset_id": a.id, "time": s["time"], "eyes": s.get("eyes"), "yaw": s.get("yaw"),
                           "frontal": s.get("frontal"), "eyes_open": s.get("eyes_open")})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    assets.reverse()
    stills.reverse()
    if assets:
        jobs.publish({"type": "assets.changed"})
    return {"assets": assets, "stills": stills, "with_face": info.get("with_face", 0), "looked": info.get("looked", 0),
            "duration": info.get("duration"), "width": info.get("width"), "height": info.get("height")}
