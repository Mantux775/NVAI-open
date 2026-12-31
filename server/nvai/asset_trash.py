"""Papierkorb des Verlaufs (seit 1.15.0).

Nutzer 31.12.2026: „dann noch in dem verlauf, neben verlauf leeren noch ein knopf mit dem mülleimer.“

Was jemand im Verlauf löscht (eine Datei, einen Eintrag, alles mit „Verlauf leeren“), liegt noch einen Tag im Papierkorb, wie
seit 1.11.0 die Charakterkarten (card_trash.py). Die Dateien wandern nach <Asset-Ordner>/.papierkorb/<ID>/: dasselbe Laufwerk,
also ohne Kopieren. Die Zeilen der Datenbank kommen in die Tabelle trash, deshalb sehen sie Verlauf, Studio und Aufträge nicht
mehr. Hält Windows eine Datei gerade offen, bleibt sie liegen, wo sie ist; Zurückholen und Leeren finden sie dort."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from . import card_trash, config, db
from .schemas import Asset

KEEP_S = card_trash.KEEP_S
FOLDER = ".papierkorb"


def _move(src: Path, dst: Path) -> bool:
    dst.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(4):
        try:
            os.replace(src, dst)
            return True
        except OSError:
            if attempt < 3:
                time.sleep(0.15)
    return False


def _tidy(name: str) -> None:
    """Den leeren Ordner eines Eintrags entfernen."""
    path = db.asset_file(name)
    if path is not None and path.parent.parent.name == FOLDER:
        try:
            path.parent.rmdir()
        except OSError:
            pass


def put(assets: list[Asset]) -> int:
    """Assets in den Papierkorb legen und aus der Tabelle assets nehmen. Der Auftrag dazu muss noch in der Datenbank stehen: Er
    kommt mit, damit der Eintrag im Verlauf samt Prompt und Einstellungen zurückkann. Gibt die Bytes der Dateien zurück."""
    drop(before=time.time() - KEEP_S)
    jobs: dict[str, str | None] = {}
    total, now = 0, time.time()
    for a in assets:
        with db._lock:
            row = db._c().execute("SELECT * FROM assets WHERE id = ?", (a.id,)).fetchone()
            if a.job_id and a.job_id not in jobs:
                job = db._c().execute("SELECT * FROM jobs WHERE id = ?", (a.job_id,)).fetchone()
                jobs[a.job_id] = json.dumps(dict(job)) if job else None
        if row is None:
            continue
        files, size = [], 0
        for name in db._asset_files(a):
            path = db.asset_file(name)
            if path is None or not path.exists():
                continue
            try:
                size += path.stat().st_size
            except OSError:
                pass
            there = f"{FOLDER}/{a.id}/{path.name}"
            files.append([name, there if _move(path, config.ASSET_DIR / there) else name])
        with db._lock:
            db._c().execute("INSERT OR REPLACE INTO trash (id, deleted_at, bytes, asset, job, files) VALUES (?,?,?,?,?,?)",
                            (a.id, now, size, json.dumps(dict(row)), jobs.get(a.job_id or ""), json.dumps(files)))
            db._c().execute("DELETE FROM assets WHERE id = ?", (a.id,))
        total += size
    with db._lock:
        db._c().commit()
    return total


def _rows(ids: list[str] | None = None) -> list[dict[str, Any]]:
    with db._lock:
        rows = [dict(r) for r in db._c().execute("SELECT * FROM trash ORDER BY deleted_at DESC, rowid DESC").fetchall()]
    if ids is None:
        return rows
    wanted = set(ids)
    return [r for r in rows if r["id"] in wanted]


def size() -> dict[str, Any]:
    """Anzahl und Bytes, ohne die Einträge zu lesen (Marke am Knopf)."""
    with db._lock:
        r = db._c().execute("SELECT COUNT(*) AS n, COALESCE(SUM(bytes), 0) AS b FROM trash WHERE deleted_at > ?",
                            (time.time() - KEEP_S,)).fetchone()
    return {"count": r["n"], "bytes": r["b"]}


def listing() -> list[dict[str, Any]]:
    """Was noch keinen Tag im Papierkorb liegt, das zuletzt Gelöschte zuerst; Älteres verschwindet dabei von der Platte."""
    drop(before=time.time() - KEEP_S)
    out = []
    for r in _rows():
        asset, files = json.loads(r["asset"]), json.loads(r["files"])
        job = json.loads(r["job"]) if r["job"] else {}
        params = json.loads(job.get("params") or "{}")
        here = dict((a, b) for a, b in files).get(asset["filename"])
        meta = json.loads(asset.get("meta") or "{}")
        out.append({
            "id": r["id"], "kind": asset["kind"], "name": Path(asset["filename"]).name, "folder": asset.get("folder") or "",
            "prompt": asset.get("prompt") or str(params.get("prompt") or params.get("text") or ""),
            "url": db.file_url(here) if here else None, "width": meta.get("width"), "height": meta.get("height"),
            "model_id": asset.get("model_id") or "", "created_at": asset["created_at"], "bytes": r["bytes"],
            "deleted_at": r["deleted_at"], "expires_at": r["deleted_at"] + KEEP_S,
        })
    return out


def _insert(table: str, row: dict[str, Any]) -> None:
    """Zeile eintragen, mit den Spalten, die es heute gibt (der Papierkorb kann vor einem Update gefüllt worden sein)."""
    have = {r["name"] for r in db._c().execute(f"PRAGMA table_info({table})")}
    cols = [c for c in row if c in have]
    db._c().execute(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})", [row[c] for c in cols])


def restore(ids: list[str] | None = None) -> list[str]:
    """Zurückholen, ohne ids alles. Datei, Prompt und Einstellungen stehen danach im Verlauf, wo sie waren; ist ihr Name im
    Projektordner inzwischen vergeben, bekommt sie einen freien. Gibt die IDs zurück."""
    back = []
    for r in _rows(ids):
        asset, files = json.loads(r["asset"]), json.loads(r["files"])
        meta = json.loads(asset.get("meta") or "{}")
        for original, there in files:
            src, dst = db.asset_file(there), db.asset_file(original)
            if src is None or dst is None or src == dst or not src.exists():
                continue
            if dst.exists():
                dst = db._free_path(dst)
            if not _move(src, dst):
                dst = src  # gerade offen: bleibt im Papierkorb-Ordner liegen, der Eintrag zeigt dorthin
            name = dst.relative_to(config.ASSET_DIR).as_posix()
            if name != original:
                if asset["filename"] == original:
                    asset["filename"] = name
                meta = {k: name if v == original else v for k, v in meta.items()}
            _tidy(there)
        asset["meta"] = json.dumps(meta)
        with db._lock:
            if db._c().execute("SELECT 1 FROM assets WHERE id = ?", (r["id"],)).fetchone() is None:
                job_id = asset.get("job_id")
                known = db._c().execute("SELECT asset_ids FROM jobs WHERE id = ?", (job_id,)).fetchone() if job_id else None
                if known is not None:
                    have = json.loads(known["asset_ids"] or "[]")
                    if r["id"] not in have:
                        db._c().execute("UPDATE jobs SET asset_ids = ? WHERE id = ?", (json.dumps([*have, r["id"]]), job_id))
                elif r["job"]:
                    _insert("jobs", {**json.loads(r["job"]), "asset_ids": json.dumps([r["id"]])})
                else:
                    asset["job_id"] = None
                _insert("assets", asset)
            db._c().execute("DELETE FROM trash WHERE id = ?", (r["id"],))
            db._c().commit()
        back.append(r["id"])
    return back


def drop(ids: list[str] | None = None, before: float | None = None) -> tuple[int, int]:
    """Endgültig löschen: diese, sonst alle, mit before nur, was vorher hineinkam. Gibt Anzahl und freie Bytes zurück."""
    n = freed = 0
    for r in _rows(ids):
        if before is not None and r["deleted_at"] > before:
            continue
        for _, there in json.loads(r["files"]):
            if db.owns_file(there):  # derselbe Name gehört inzwischen einer anderen Datei des Verlaufs
                continue
            freed += db._unlink(there)
            _tidy(there)
        with db._lock:
            db._c().execute("DELETE FROM trash WHERE id = ?", (r["id"],))
            db._c().commit()
        n += 1
    return n, freed
