"""Studio: Projekte mit zwei Zeitleisten (Nutzer 26.10.2026, Anleitung docs/STUDIO.md).

Komposition: Szenen mit Prompt, Modell und Dauer auf Bahnen (Bild/Video, Sprecher, Musik, Klang), dazu Marker, die
sagen, was wohin soll. Schnitt: die echten Clips auf Spuren (V1 unten, V2 … darueber, A1, A2 …; Spuren lassen sich
hinzufuegen, entfernen, ausblenden und stumm schalten) mit In/Out, Geschwindigkeit, Uebergang und Lautstaerke. Ein
Clip bleibt mit seiner Szene verbunden: Wird sie neu erzeugt, tauscht er beim Uebernehmen sein Material und behaelt
den Schnitt, soweit das neue Material reicht.

Geschwindigkeit wie bei FilmCraft: In/Out bleiben Medienzeit, die Laenge auf der Zeitleiste ist (Out − In) durch die
Geschwindigkeit (clip_length); 0,5 = halb so schnell, doppelt so lang.

Zeit in ganzzahligen Ticks wie bei FilmCraft (254 016 000 000 je Sekunde: teilt jede Bild- und Abtastrate, kein
Rundungsfehler bei 29,97 fps). Befehle nehmen Zeiten in Ticks (`start`, `duration`, `at`, `in`, `out`) oder in
Sekunden (`start_s`, `duration_s`, `at_s` …), wie FilmCraft `time`/`seconds`.

Jede Aenderung ist ein Befehl (`apply`); Oberflaeche, REST und MCP nutzen dieselben. Rueckgaengig/Wiederholen haelt
je Projekt bis zu 100 Staende im Speicher (Sitzungszustand wie bei FilmCraft). Projekte liegen als JSON in
DATA_DIR/studio/, Geloeschtes wandert nach studio/papierkorb/. Ihr Material liegt seit 0.5.15 je Projekt in einem
eigenen Ordner assets/Studio/<Projektname> (siehe „Projektordner“).
"""
from __future__ import annotations

import asyncio
import contextlib
import contextvars
import copy
import difflib
import json
import logging
import math
import os
import re
import subprocess
import shutil
import tempfile
import threading
import time
import traceback
import zipfile
from pathlib import Path
from typing import Any, Callable

from pydantic import ValidationError

from . import (card_facts, card_trash, card_variant, cast, catalog, cleanup, comfy, config, db, drafts, i18n, jobs, memo, preselect, registry, scene_values,
               styles, workflows)
from . import clip_info, imagesize, still_text, text_presets, voices
from .i18n import t
from .loras import BASES as LORA_BASES, bases_for as lora_bases_for, compatible as lora_fits
from .schemas import (GenerateAudioRequest, GenerateImageRequest, GenerateSpeechRequest, GenerateVideoRequest, Job,
                      RestoreImageRequest)

log = logging.getLogger(__name__)

TICKS_PER_SECOND = 254_016_000_000
UNDO_LIMIT = 100
VERSION = 1

# Bahnen der Komposition und die Spur, auf die das Uebernehmen ihre Takes legt. Sprecherzeilen bekommen seit 0.5.22 eine
# eigene Tonspur „Stimme“ (Spur mit "lane": "voice", siehe _voice_track); A1 nur, wenn keine Tonspur mehr dazupasst.
LANES = ("video", "voice", "music", "sfx")
LANE_TRACK = {"video": "V1", "voice": "A1", "music": "A2", "sfx": "A2"}
NEW_VOICE_TRACK = "+voice"  # Ziel „neue Spur Stimme“, bis _voice_track sie beim Übernehmen anlegt
# Ziel „neue Spur Klang“ (seit 0.5.31): Musik und Geräusche teilten sich A2, jedes Geräusch schnitt beim Übernehmen
# ein Loch in die Musik (die seit 0.5.30 den ganzen Film lang ist)
NEW_SFX_TRACK = "+sfx"
TRACKS = [{"id": "V2", "kind": "video"}, {"id": "V1", "kind": "video"},
          {"id": "A1", "kind": "audio"}, {"id": "A2", "kind": "audio"}]
MARKER_KINDS = ("place", "transition", "chain", "audio", "ai", "note")
MARKER_COLORS = {"place": "blue", "transition": "yellow", "chain": "green", "audio": "cyan", "ai": "purple",
                 "note": "gray"}
MAX_TRACKS = 8  # je Art
# Klassische Übergänge, gerechnet in Vorschau und Export (nichts davon erzeugt die KI): Überblendung, Abblende über
# Schwarz bzw. Weiß, Wischblende von links. Der Ton blendet bei allen über.
TRANSITION_KINDS = ("dissolve", "dip_black", "dip_white", "wipe")
SPEED_MIN, SPEED_MAX = 0.1, 10.0  # 10 bis 1000 %
SCALE_MIN, SCALE_MAX = 0.1, 8.0  # Skalieren (seit 0.5.16): 10 bis 800 %
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
DEFAULT_IMAGE_SECONDS = 5.0

_lock = threading.RLock()
_undo: dict[str, list[dict[str, Any]]] = {}
_redo: dict[str, list[dict[str, Any]]] = {}
# Anschluss-Szenen, die auf ihre Vorlage warten: (Projekt, Szene) -> Task (nur im Speicher, wie FilmCraft den
# Sitzungszustand). Mit dem Projekt (seit 1.9.16): Eine Kopie des Projekts hat dieselben Szenen-IDs
_chain_tasks: dict[tuple[str, str], asyncio.Task] = {}
CHAIN_POLL_SECONDS = 2.0


class StudioError(ValueError):
    """Ungueltiger Befehl oder Parameter; die API macht daraus 422 bzw. 404."""


class NotFound(StudioError):
    pass


# ------------------------------------------------------------------------------------------------ Zeit

def ticks(seconds: float) -> int:
    return int(round(float(seconds) * TICKS_PER_SECOND))


def seconds(value: int) -> float:
    return value / TICKS_PER_SECOND


def _time(a: dict[str, Any], key: str, default: int | None = None) -> int | None:
    """Zeit aus `key` (Ticks) oder `key_s` (Sekunden)."""
    for name, to_ticks in ((key, int), (f"{key}_s", ticks)):
        if a.get(name) is not None:
            value = to_ticks(scene_values.number(a[name], name))
            if abs(value) > scene_values.MAX_S * TICKS_PER_SECOND:
                raise StudioError(t(f"{name}: höchstens 24 Stunden. {key} zählt in Ticks, {key}_s in Sekunden.",
                                    f"{name}: at most 24 hours. {key} counts in ticks, {key}_s in seconds."))
            return value
    return default


def _rows(a: dict[str, Any], key: str) -> list[dict[str, Any]]:
    """Liste von Objekten aus einem Befehl; leer, wenn sie fehlt."""
    rows = a.get(key) or []
    if not isinstance(rows, (list, tuple)) or not all(isinstance(x, dict) for x in rows):
        raise StudioError(t(f"{key}: Liste von Objekten erwartet.", f"{key}: a list of objects is expected."))
    return list(rows)


def frame_ticks(p: dict[str, Any]) -> int:
    num, den = p["settings"]["fps"]
    return TICKS_PER_SECOND * den // num


# ---------------------------------------------------------------------------------------- Speicherort

def _dir() -> Path:
    d = config.DATA_DIR / "studio"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _path(pid: str) -> Path:
    if not pid or any(c in pid for c in "/\\.:"):
        raise NotFound(t(f"Unbekanntes Projekt: {pid}", f"Unknown project: {pid}"))
    return _dir() / f"{pid}.json"


def _replace(tmp: Path, path: Path) -> None:
    """os.replace mit kurzem Wiederholen (db.replace_file). Unter Windows scheitert es mit WinError 5, solange ein
    anderer die Datei offen hat: Gemessen 27.10.2026 im Funktionstest von 0.5.14 las die offene Weboberfläche gerade
    die Projektliste (`list_projects`), als der nächste Befehl das eben angelegte Projekt speicherte (500 statt 200)."""
    db.replace_file(tmp, path)


def _save(p: dict[str, Any]) -> None:
    path = _path(p["id"])
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(p, ensure_ascii=False, indent=1, allow_nan=False), encoding="utf-8")
    _replace(tmp, path)
    # Die Oberflaeche laedt nach, auch wenn Claude per MCP oder ein fertiger Auftrag das Projekt geaendert hat
    jobs.publish({"type": "studio.changed", "project_id": p["id"], "updated_at": p.get("updated_at")})


def load(pid: str) -> dict[str, Any]:
    path = _path(pid)
    if not path.exists():
        raise NotFound(t(f"Unbekanntes Projekt: {pid}", f"Unknown project: {pid}"))
    return scene_values.heal(json.loads(path.read_text(encoding="utf-8")))


def _read_project(f: Path) -> dict[str, Any] | None:
    """Eine Projektdatei, oder None. Neben den Projekten liegt während eines Exports dessen Plan (<job>.plan.json):
    Vor 0.5.15 brach die Projektliste daran mit KeyError ab."""
    try:
        p = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return p if isinstance(p, dict) and p.get("id") and isinstance(p.get("scenes"), list) else None


def _all_projects() -> list[dict[str, Any]]:
    return [p for f in _dir().glob("*.json") if (p := _read_project(f)) is not None]


def card_library() -> list[dict[str, Any]]:
    """Charakterkarten aller Projekte, das zuletzt geänderte zuerst (seit 1.10.0; Nutzer 23.12.2026: „ich soll wie in der szene
    loras oder Card s hinzufügen können“): was die Auswahl im Assistenten und im Projekt zeigt. In ein Projekt kommt eine
    davon mit character.add {from_card: {project, id}}."""
    out = []
    for f in sorted(_dir().glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True):
        p = _read_project(f)
        for c in (p or {}).get("characters") or []:
            img = _chosen_cast(c, "main") or next((i for i in c.get("images") or [] if i.get("chosen")), None)
            asset = db.get_asset(img["asset_id"]) if img else None
            record, said, accent = _card_recording(p, c)
            out.append({"project": p["id"], "project_name": p["name"], "id": c["id"], "name": c.get("name") or "",
                        "kind": c.get("kind") or "person", "description": c.get("description") or "",
                        "facts": c.get("facts") or {}, "asset_id": asset.id if asset else None, "url": asset.url if asset else None,
                        "loras": c.get("loras") or [],
                        "voice": bool(c.get("voice") or c.get("voice_from") or c.get("voice_asset_id")),
                        "voice_url": record.url if record is not None else None,
                        "voice_asset_id": record.id if record is not None else None, "voice_text": said,
                        # Sprache einer eigenen Aufnahme (seit 1.10.1): Daran hängt, ob ihr Akzent bleiben kann
                        "voice_language": str((((record.meta or {}) if record is not None else {}).get("recorded") or {}).get("language") or ""),
                        "accent": accent})
    return out


def _card_recording(q: dict[str, Any], c: dict[str, Any]) -> tuple[Any, str, str]:
    """Woran die Stimme einer Karte hängt, samt dem Text darin und dem Akzent: ihre Aufnahme oder die der Sprecher-Szene, die
    sie in ihrem Projekt vorgibt (sonst deren Take); ohne Aufnahme (None, "", …), wenn sie nur beschrieben ist."""
    if not c.get("voice_from"):
        return ((db.get_asset(c["voice_asset_id"]) if c.get("voice_asset_id") else None), str(c.get("voice_text") or ""),
                str(c.get("accent") or "keep"))
    scene = next((s for s in q["scenes"] if s["id"] == c["voice_from"]), {})
    take = db.get_asset(scene["take"]) if scene.get("take") else None
    root = _voice_root(take, c.get("language"))
    if root is not None:                                               # seit 1.12.4 die Aufnahme dahinter (_voice_request)
        return db.get_asset(root[0]), root[1], root[2]
    meta = (take.meta or {}) if take is not None else {}
    return take, str(meta.get("text") or "") if meta.get("speech") else str((scene.get("params") or {}).get("voice_text") or ""), "keep"


def list_projects() -> list[dict[str, Any]]:
    out = []
    for f in sorted(_dir().glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True):
        p = _read_project(f)
        if p is None:
            continue
        out.append({"id": p["id"], "name": p["name"], "updated_at": p.get("updated_at"),
                    "scenes": len(p.get("scenes", [])), "clips": len(p.get("clips", [])),
                    "duration_s": round(seconds(edit_duration(p)), 2), "folder": p.get("folder"),
                    "loras": p.get("settings", {}).get("loras") or []})
    return out


def _next_new_name() -> str:
    """„New 1“, „New 2“ …: Ohne Namen heißt ein Projekt so, mit der nächsten Zahl (Nutzer 26.10.2026, in beiden
    Sprachen gleich)."""
    numbers = [int(m.group(1)) for info in list_projects() if (m := re.fullmatch(r"New (\d+)", info["name"]))]
    return f"New {max(numbers, default=0) + 1}"


def create(name: str = "", width: int = 1920, height: int = 1080, fps: tuple[int, int] = (24, 1)) -> dict[str, Any]:
    now = time.time()
    p = {"version": VERSION, "id": db.new_id("stu"), "name": name.strip() or _next_new_name(),
         "created_at": now, "updated_at": now,
         "settings": {"width": int(width), "height": int(height), "fps": [int(fps[0]), int(fps[1])],
                      "sample_rate": 48000, "video_quality": "dfr",
                      "ducking": True},  # seit 1.9.16 an; wirkt nur, wo ein Satz der Bahn „Sprecher“ auf Musik trifft
         "scenes": [], "markers": [], "tracks": copy.deepcopy(TRACKS), "clips": [], "media": {}, "characters": []}
    with _lock:
        project_folder(p)
        _save(p)
    return p


def delete(pid: str) -> None:
    """In den Papierkorb des Studios, nicht endgueltig. Der Projektordner bleibt samt Material (im Material dann ohne
    Projekt); ist er leer, verschwindet er."""
    path = _path(pid)
    if not path.exists():
        raise NotFound(t(f"Unbekanntes Projekt: {pid}", f"Unknown project: {pid}"))
    trash = _dir() / "papierkorb"
    trash.mkdir(exist_ok=True)
    p = _read_project(path) or {}
    folder = p.get("folder")
    with _lock:
        for c in p.get("characters") or []:  # Einträge zurückgeholter Karten: Gelöscht wird das Projekt, nicht die Karte
            card_trash.drop(_dir(), pid, c["id"])
        _replace(path, trash / f"{pid}-{int(time.time())}.json")
        _undo.pop(pid, None)
        _redo.pop(pid, None)
        target = db.asset_file(folder) if folder and not db.folder_counts().get(folder) else None
        if target is not None:
            try:
                target.rmdir()  # nur ein wirklich leerer Ordner
            except OSError:
                pass


# ------------------------------------------------------------------------------ Projektordner (seit 0.5.15)
#
# Nutzer 27.10.2026: „jedes Projekt in Studio soll einen eigenen Unterordner für seine Assets bekommen, sonst wird es
# sehr unübersichtlich. Es ist egal, wenn die dann nicht im Verlauf erscheinen.“ Echte Ordner unter
# assets/Studio/<Projektname>; Umbenennen nimmt den Ordner mit. Was das Studio für ein Projekt erzeugt (Takes),
# exportiert, als letztes Bild für einen Anschluss ablegt oder was im Projektordner hochgeladen wird, landet dort; der
# Verlauf zeigt es mit dem Ordnernamen (später gewünscht: „dann soll Verlauf auch die Unterordner von Studio
# miteinbeziehen“), und Erzeugtes mit project_id kommt ebenfalls hinein. Beim ersten Start mit Ordnern (migrate_folders) wandert, was nur ein Projekt nutzt,
# hinein; was mehrere Projekte nutzen oder ein Auftrag im Verlauf als Vorlage braucht, bleibt.

FOLDER_ROOT = "Studio"
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
# Projekte, deren Ordner noch den alten Namen trägt (Windows gab ihn beim Umbenennen nicht frei, etwa während eines
# Exports): Projekt-ID -> Zeit des letzten Versuchs; refresh versucht es wieder
_rename_later: dict[str, float] = {}
RENAME_RETRY_SECONDS = 30.0
# Asset-IDs in den Parametern eines Auftrags (ast_…, auch Uploads und Importiertes)
ASSET_ID = re.compile(r"\b[a-z]{2,5}_[0-9a-f]{12}\b")


def _folder_label(name: str) -> str:
    """Ordnername aus dem Projektnamen: ohne Zeichen, die Windows nicht erlaubt, höchstens 60 Zeichen."""
    label = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name).strip().rstrip(". ")[:60].rstrip(". ") or "Projekt"
    if label.split(".")[0].upper() in _RESERVED:
        label += "_"
    return label


def _known_folders(projects: list[dict[str, Any]] | None = None) -> set[str]:
    """Belegte Projektordner: auf der Platte, in der Datenbank und in den Projekten."""
    root = config.ASSET_DIR / FOLDER_ROOT
    found = {f"{FOLDER_ROOT}/{d.name}" for d in root.iterdir() if d.is_dir()} if root.is_dir() else set()
    found |= {f for f in db.folder_counts() if f.startswith(FOLDER_ROOT + "/") and f.count("/") == 1}
    found |= {p["folder"] for p in (projects if projects is not None else _all_projects()) if p.get("folder")}
    return found


def _free_folder(label: str, current: str | None = None) -> str:
    """Ein Ordner unter Studio/, den noch kein anderes Projekt hat (Windows unterscheidet keine Groß- und
    Kleinschreibung): „Name“, sonst „Name (2)“ …"""
    taken = {f.casefold() for f in _known_folders() if f != current}
    for n in range(1, 10_000):
        candidate = f"{FOLDER_ROOT}/{label}" + (f" ({n})" if n > 1 else "")
        if candidate.casefold() not in taken:
            return candidate
    raise StudioError(t("Kein freier Ordnername.", "No free folder name."))


def project_folder(p: dict[str, Any]) -> str:
    """Der Ordner des Projekts relativ zum Asset-Ordner (Studio/<Name>), angelegt, wenn er fehlt. Einen neu vergebenen
    Namen trägt die Funktion in p ein; speichern muss der Aufrufer."""
    if not p.get("folder"):
        p["folder"] = _free_folder(_folder_label(p["name"]))
    path = db.asset_file(p["folder"])
    if path is not None:
        path.mkdir(parents=True, exist_ok=True)
    return p["folder"]


def restore_folder(folder: str) -> bool:
    """Den Ordner eines Projekts neu anlegen, wenn er fehlt (im Explorer gelöscht). False: gehört zu keinem Projekt."""
    if not any(p.get("folder") == folder for p in _all_projects()):
        return False
    path = db.asset_file(folder)
    if path is not None:
        path.mkdir(parents=True, exist_ok=True)
    return path is not None


def _follow_name(p: dict[str, Any]) -> None:
    """Den Ordner nach dem Projektnamen umbenennen. Gibt Windows ihn nicht frei (eine Datei darin ist gerade offen,
    etwa beim Export), bleibt der alte Name, und refresh versucht es später wieder."""
    current = project_folder(p)
    wanted = _free_folder(_folder_label(p["name"]), current)
    if wanted != current:
        if _folder_busy(p):
            _rename_later[p["id"]] = time.time()  # nach dem Auftrag holt refresh das nach
            return
        try:
            db.rename_folder(current, wanted)
        except OSError:
            _rename_later[p["id"]] = time.time()
            return
        p["folder"] = wanted
    _rename_later.pop(p["id"], None)


def _folder_busy(p: dict[str, Any]) -> bool:
    """Wartet oder läuft ein Auftrag, der Dateien im Projektordner über feste Pfade liest (Export, VHS)? Dann darf der
    Ordner nicht umbenannt werden, der Auftrag fände seine Dateien sonst nicht mehr."""
    folder = p.get("folder") or ""
    for job in db.list_jobs(limit=1000, active=True):
        if job.status not in ("queued", "running"):
            continue
        if job.kind == "studio_export" and job.params.get("project_id") == p["id"]:
            return True
        if job.kind in ("vhs", "vhs_clean") and folder:
            src = db.get_asset(str(job.params.get("asset_id") or ""))
            if src is not None and (src.folder == folder or src.folder.startswith(folder + "/")):
                return True
    return False


def folder_list() -> list[dict[str, Any]]:
    """Die Projektordner fürs Material, nach Namen: auch leere und die gelöschter Projekte (dann ohne Projekt)."""
    projects = _all_projects()
    by_folder = {p["folder"]: p for p in projects if p.get("folder")}
    counts = db.folder_counts()
    out = []
    for folder in sorted(_known_folders(projects), key=str.casefold):
        p = by_folder.get(folder)
        items, last = counts.get(folder, (0, None))
        if p is None and not items:
            continue  # leer und ohne Projekt
        out.append({"path": folder, "name": folder.split("/", 1)[1], "items": items, "updated_at": last,
                    "project_id": p["id"] if p else None, "project_name": p["name"] if p else None})
    return out


def clip_owner(asset_id: str) -> str | None:
    """Name des Projekts, in dessen Schnitt das Asset als Clip liegt, sonst None."""
    for p in _all_projects():
        if any(c.get("asset_id") == asset_id for c in p.get("clips", [])):
            return p.get("name") or p.get("id")
    return None


def source_owner(asset_id: str) -> str | None:
    """Name des Projekts, das das Asset als Vorlage einer Szene oder Figur nutzt (_source_assets), sonst None. Takes
    zählen nicht: Schlechte Takes löscht man in der Medienleiste, refresh nimmt sie dann aus der Szene."""
    for p in _all_projects():
        if asset_id in _source_assets(p):
            return p.get("name") or p.get("id")
    return None


def used_asset_ids(trash: bool = False) -> set[str]:
    """Alles, was ein Studio-Projekt benutzt (Clips, Takes, Vorlagen): Den Verlauf zu leeren löscht es nicht mit. trash: auch,
    was gelöschte Karten brauchen, solange sie sich wiederherstellen lassen."""
    used = {a for p in _all_projects() for a in _used_assets(p)}
    if trash:
        used |= {a for r in card_trash.rows(_dir()) for a in _card_assets(r["card"])}
    return used


def _place_job_assets(job: Job, asset_ids: list[str]) -> None:
    """Haken für jobs.place_assets, bevor job.done rausgeht: Was ein Auftrag des Studios erzeugt hat (Takes,
    Exporte), liegt danach im Projektordner. Unter der Sperre, damit kein Umbenennen dazwischenkommt."""
    if job.kind == "txt2img":  # Prüfschritt für Bilder (seit 1.9.1): Gesichter messen, bevor jemand eins wählt
        for asset_id in asset_ids:
            try:
                check_image(asset_id)
            except Exception:  # noqa: BLE001 - ohne Messung bleibt nur der Hinweis aus
                traceback.print_exc()
    pid = (job.params or {}).get("studio_project")
    if not pid:
        return
    with _lock:
        try:
            p = load(pid)
        except NotFound:
            return  # Projekt inzwischen gelöscht: bleibt im Verlauf
        if not p.get("folder"):
            project_folder(p)
            _save(p)
        folder = project_folder(p)
        for asset_id in asset_ids:
            try:
                db.move_asset(asset_id, folder)
            except (OSError, ValueError):
                traceback.print_exc()  # bleibt im Verlauf
        # Fassung in anderem Format (seit 1.9.5): geschärften Zuschnitt einsetzen; „Startbild erzeugen“ (seit 1.9.16)
        if _reframe_done(p, job, asset_ids) or _start_done(p, job, asset_ids):
            p["updated_at"] = time.time()
            _save(p)
    if job.kind == "txt2video":
        for asset_id in asset_ids:
            try:
                check_seam(asset_id)
            except Exception:  # noqa: BLE001 - ohne Messung bleibt nur der Hinweis aus
                traceback.print_exc()
        # Produkt mit echtem Druck (seit 1.6.0): Szenen mit params.print_auto bekommen den Druck nach dem Abgleich
        if any((s.get("params") or {}).get("print_auto") for s in p["scenes"]):
            _soon(_refresh_later(pid))
    # Prüfschritt (seit 1.9.0): jedes neue Video, bevor jemand den Take wählt. Nicht der exportierte Film (seit 1.10.1): Er ist
    # kein Take, und das Messen hielt den Auftrag nach dem Schreiben der Datei bei 99 % fest (rund 1 s je Sekunde 1080p)
    for asset_id in asset_ids if job.kind != "studio_export" else ():
        try:
            check_take(asset_id)
        except Exception:  # noqa: BLE001 - ohne Messung bleibt nur der Hinweis aus
            traceback.print_exc()


def _soon(coro: Any) -> None:
    """Coroutine auf der Schleife des Servers starten, auch aus einem Arbeits-Thread (ohne laufenden Server: nichts)."""
    loop = jobs._loop
    if loop is None or loop.is_closed():
        coro.close()
        return
    asyncio.run_coroutine_threadsafe(coro, loop)


async def _refresh_later(pid: str) -> None:
    """Kurz nach job.done abgleichen: Erst dann steht der Auftrag als fertig in der Datenbank."""
    await asyncio.sleep(1.5)
    try:
        await asyncio.to_thread(refresh, pid)
    except NotFound:
        pass


async def _print_auto(pid: str, scene_id: str) -> None:
    """Druck wiederherstellen für einen frischen Take (print_auto). Ein Fehler steht danach an der Szene."""
    try:
        await text_restore(pid, scene_id)
    except Exception as exc:  # noqa: BLE001 - die Szene zeigt ihn, der Take bleibt
        with _lock:
            try:
                p = load(pid)
            except NotFound:
                return
            for s in p["scenes"]:
                if s["id"] == scene_id:
                    s["error"] = t(f"Druck wiederherstellen: {exc}", f"Restore print: {exc}")
                    p["updated_at"] = time.time()
                    _save(p)


def _print_due(s: dict[str, Any]) -> bool:
    """Braucht der gewählte Take dieser Szene noch den echten Druck? Nur Videos mit Vorlage (params.print_auto), die
    noch nicht wiederhergestellt sind und nicht schon einmal dran waren (print_auto_done), ohne laufenden Auftrag."""
    q = s.get("params") or {}
    if not q.get("print_auto") or not q.get("print_ref_asset_id") or not s.get("take") or s.get("jobs"):
        return False
    if s.get("print_auto_done") == s["take"]:
        return False
    take = db.get_asset(s["take"])
    if take is None or (take.meta or {}).get("text_restore") or comfy.kind_for(Path(take.filename)) != "video":
        return False
    return True


jobs.place_assets = _place_job_assets

# Übergangsprüfung (seit 1.6.0, langes Video aus einem Szenario): Ab hier springt das Bild sichtbar. Gemessen an neun
# Ketten aus dem Studio des Nutzers (Dezember 2026): Bildwechsel am Ende des Anlaufs höchstens 1,1 % des Tonwertumfangs,
# übliche Bewegung 0-2,8 %. Gewarnt wird erst, wenn beides zutrifft: mindestens SEAM_STEP Prozent und mindestens
# SEAM_JUMP-mal so viel wie die übliche Bewegung im Clip (ruhige Clips haben fast keine, dort zählt nur der erste Wert).
SEAM_STEP = 2.5
SEAM_JUMP = 3.0


def check_seam(asset_id: str) -> dict[str, Any] | None:
    """Übergang eines verketteten Takes messen (video_tools.py seam) und in meta.seam ablegen: carry (hielten die
    übernommenen Bilder), step und jump (Bildwechsel am Ende des Anlaufs, absolut und gegen die übliche Bewegung), drift
    und contrast nur als Angabe. Aus den verlustfreien Kopien, wenn es sie gibt. None ohne Kette."""
    take = db.get_asset(asset_id)
    meta = (take.meta or {}) if take is not None else {}
    carry = int(meta.get("carry_frames") or 0)
    source = db.get_asset(meta["chain_asset_id"]) if meta.get("chain_asset_id") else None
    if take is None or source is None or carry < 2:
        return None

    def best(a: Any) -> Path:
        master = (a.meta or {}).get("master")
        if master:
            found = db.asset_file(master)
            if found is not None and found.exists():
                return found
        return config.ASSET_DIR / a.filename

    script = Path(__file__).with_name("video_tools.py")
    proc = subprocess.run([str(comfy.comfy_python()), "-I", str(script), "seam", str(best(source)), str(best(take)),
                           str(carry)], capture_output=True, text=True, errors="replace", timeout=300,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    result = json.loads(proc.stdout.strip().splitlines()[-1])
    result["source"] = source.id
    db.update_asset_meta(asset_id, {"seam": result})
    return result


def scene_seam(p: dict[str, Any], s: dict[str, Any]) -> dict[str, Any] | None:
    """Hinweis „Übergang springt“ (seit 1.6.0, nur abgeleitet): Der gewählte Take einer Anschluss-Szene springt am Ende
    seines Anlaufs sichtbar (meta.seam, check_seam). „So lassen“ merkt sich den Take in params.seam_keep."""
    if s.get("lane") != "video" or not s.get("chain_from") or not s.get("take"):
        return None
    take = db.get_asset(s["take"])
    seam = ((take.meta or {}) if take is not None else {}).get("seam") or {}
    if (s.get("params") or {}).get("seam_keep") == s["take"]:
        return None
    if float(seam.get("step") or 0) < SEAM_STEP or float(seam.get("jump") or 0) < SEAM_JUMP:
        return None
    return {"take": s["take"], "step": seam.get("step"), "jump": seam.get("jump"), "source": seam.get("source")}


# Prüfschritt vor jeder Auswahl (seit 1.9.0; Music Clip 9.12.2026: 10 von 13 Mängeln, die der Nutzer im Schnitt
# notierte, waren an Standbildern nicht zu sehen). Geeicht an 21 Clips mit seinen Notizen (notizen/musikclip-ablauf.md):
CHECK_FROZEN = 0.15     # Anteil starrer Bildwechsel: „steht still“/„gefroren“ 3 von 3 darüber, alle übrigen 18 ≤ 0,05
CHECK_STILL_PART = 0.2  # ein Drittel, in dem Mitte und Rand darunter bleiben (px/Bild): 4 von 4 Stillstand-Notizen,
                        # kein Fehlalarm (nächster unauffälliger Clip 0,22)
CHECK_STILL = 0.3       # ganzes Bild darunter: steht fast still
CHECK_TOP = 1.2         # … außer das stärkste Prozent der Bildpunkte bewegt sich so stark: kleines Motiv vor ruhigem Hintergrund (seit
                        # 1.12.1; 26.12.2026: Schmetterling still 0,6 und 0,8, mit Flügelschlag 1,6 und 1,9; stehende Fahrzeuge
                        # höchstens 1,1, ruhige Sprecher 0,9 bis 1,6)
CHECK_TOP_PART = 0.6    # ein Drittel, in dem auch dieses Prozent steht
CHECK_RIM_STILL = 0.15  # nur der Rand darunter, die Mitte bewegt sich: Hintergrund steht (bei Fahrten ein Mangel)
CHECK_SMALL_FACE = 40   # Augenabstand in px bei 1080 Zeilen: darunter zerfiel das Gesicht, sobald sich der Kopf bewegte
                        # (Music Clip 10.12.: 34 px, 2 von 2 beim Kopfschlagen; früher unter 30 px 2 von 2, 33 px ruhig gut)
CHECK_TIGHT_FACE = 70   # bis hier knapp: ab 72 px hielten 9 von 9 Gesangs-Clips auch beim Singen und Brüllen
CHECK_FACE_SURE = 0.84  # beste Sicherheit im Clip, ab der ein Treffer ein Gesicht ist (seit 1.12.1; 26.12.2026 an 229 Clips:
                        # Radnaben, Rost, Blumen höchstens 0,82, echte Gesichter mindestens 0,85, auch mit 12 px Augenabstand)
CHECK_FACE_SURE_IMAGE = 0.8  # im Einzelbild nur für Treffer mit 30 bis 100 px: Räder, Lampen, Spiegel höchstens 0,79, echte
                        # ab 0,81. Kleinere echte Gesichter liegen selbst unter 0,8, größere geben ohnehin keinen Hinweis
FIX_SMALL_FACE = 30     # Nachrechnen erst ab hier: kleinere nachgerechnete Gesichter saßen schief (e09/e15)
BAND_LEAD_IN_S = 2.7    # Vorlauf, wenn jemand zum Song spielt („nur Begleitung“, _lead_frames): mit 1,4 s war beim
                        # Einstieg noch keiner im Takt (Treffer 0,09-0,26 in 5 Entwürfen), so waren es 8 von 12 (0,48-0,82);
                        # gemessen am 28.12.2026, Hände und Besen im Bild gegen die Schläge des Lieds (notizen/video.md)
LEAD_IN_S = 1.4         # Vorlauf (seit 1.9.2): LTX-2.5-Szenen mit Startbild so viel länger rechnen, der Schnitt steigt
                        # danach ein (settings.lead_in_s); Music Clip 10.12.: 30 Clips mit Vorlauf, Einstieg meist 1,4 s
                        # (0,5-1,5 s), im fertigen Schnitt stand keiner mehr am Anfang still
CHECK_SLOW_START = 0.5  # Sekunden, die der Anfang steht (seit 1.9.1, Music Clip 10.12.: LTX-2.5 lief nach dem Startbild
                        # 0,6–1,2 s an; im Schnitt standen e05, e13, e17, e21 0,3–0,7 s, der Nutzer: „viele clips stehen am
                        # anfang“): im Schnitt später einsteigen oder mit Vorlauf neu erzeugen
CHECK_VERSION = 3


_is_video = db.is_video


def check_take(asset_id: str) -> dict[str, Any] | None:
    """Bewegung und Gesichter eines Video-Takes messen (face_fix.check_video) und in meta.check ablegen. None für
    Nicht-Videos oder wenn die Messung scheitert; dann fehlt nur der Hinweis."""
    asset = db.get_asset(asset_id)
    if not _is_video(asset):
        return None
    path = config.ASSET_DIR / asset.filename
    if not path.exists():
        return None
    from .face_fix import check_video  # erst hier: face_fix zieht jobs und comfy nach
    try:
        result = check_video(path)
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
        traceback.print_exc()
        return None
    db.update_asset_meta(asset_id, {"check": result})
    return result


def take_flags(check: dict[str, Any] | None, lead_s: float = 0.0) -> list[dict[str, Any]]:
    """Hinweise aus meta.check (Schwellen CHECK_*). code: still (Bild steht fast still), still_part (Drittel parts
    0/1/2 = Anfang/Mitte/Ende stehen), frozen (Anteil starrer Bildwechsel), rim_still (Hintergrund steht, nur die Mitte
    bewegt sich), slow_start (der Anfang steht value Sekunden, seit 1.9.1), small_face/tight_face (Augenabstand bei
    1080 Zeilen). level warn = sichtbarer Mangel wahrscheinlich,
    info = ansehen. Fahrtrichtung und Stillstand in Nahaufnahmen erkennt die Messung nicht (Richtung steht in rim_dx)."""
    if not isinstance(check, dict) or not isinstance(check.get("motion"), dict):
        return []
    m, f = check["motion"], check.get("faces") or {}
    flags: list[dict[str, Any]] = []
    quiet = m["mid"] < CHECK_STILL and m["rim"] < CHECK_STILL
    small = quiet and float(m.get("top") or 0) >= CHECK_TOP  # nur ein kleines Motiv bewegt sich: Dafür zählen seine eigenen Werte
    if quiet and not small:
        flags.append({"code": "still", "level": "warn", "value": round(max(m["mid"], m["rim"]), 2)})
    else:
        parts = (m.get("top_thirds") or []) if small else [max(a, b) for a, b in zip(m.get("mid_thirds") or [], m.get("rim_thirds") or [])]
        low = [i for i, v in enumerate(parts) if v < (CHECK_TOP_PART if small else CHECK_STILL_PART)]
        if low:
            flags.append({"code": "still_part", "level": "warn", "parts": low,
                          "value": round(min(parts[i] for i in low), 2)})
        if m["rim"] < CHECK_RIM_STILL:
            flags.append({"code": "rim_still", "level": "info", "value": round(m["rim"], 2)})
    if float(m.get("frozen") or 0) >= CHECK_FROZEN:
        flags.append({"code": "frozen", "level": "warn", "value": round(float(m["frozen"]), 2)})
    # Mit Vorlauf (seit 1.9.2) zählt der Stillstand erst ab dem Einstieg: den Anfang überspringt der Schnitt
    still_s = float(m.get("top_start_s" if small else "start_still_s") or 0) - lead_s
    if still_s >= CHECK_SLOW_START and not any(x["code"] == "still" for x in flags):
        flags.append({"code": "slow_start", "level": "warn", "value": round(still_s, 2)})
    eyes = f.get("eyes_median")
    if isinstance(eyes, (int, float)) and _is_face(f):
        if eyes < CHECK_SMALL_FACE:
            flags.append({"code": "small_face", "level": "warn", "value": eyes})
        elif eyes < CHECK_TIGHT_FACE:
            flags.append({"code": "tight_face", "level": "info", "value": eyes})
    return flags


def _is_face(found: dict[str, Any]) -> bool:
    """Ist das, was die Messung im Clip fand, wirklich ein Gesicht (seit 1.12.1)? Räder, Rost und Blumen gaben sonst den Hinweis
    „Gesicht klein“. Messungen von vor 1.12.1 haben keine Sicherheit: Dort zählt, wie oft etwas gefunden wurde (von 19 Clips mit
    Treffern in höchstens 30 % der Messungen zeigte einer ein Gesicht)."""
    if (sure := found.get("score")) is not None:
        return float(sure) >= CHECK_FACE_SURE
    hits, samples = int(found.get("found") or 0), int(found.get("samples") or 0)
    return hits >= 2 and hits > 0.3 * samples


def _picture_faces(faces: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Die Gesichter eines Bildes aus meta.faces, ohne das, was nur so aussieht (CHECK_FACE_SURE_IMAGE), größtes zuerst."""
    return [f for f in (faces or {}).get("faces") or []
            if float(f.get("score", 1.0)) >= CHECK_FACE_SURE_IMAGE or not 30 <= float(f["eyes_1080"]) < 100]


IMAGE_FACES_VERSION = 2  # 2 (26.12.2026): winzige Gesichter erst nach dem zweiten Blick
_measuring: set[str] = set()  # Bilder, deren Messung gerade im Hintergrund läuft (_hints)


def _is_image(asset: Any) -> bool:
    """Ein Bild-Asset, auch ein hochgeladenes."""
    return asset is not None and (asset.kind == "image" or (asset.kind == "upload"
                                                             and comfy.kind_for(Path(asset.filename)) == "image"))


def check_image(asset_id: str) -> dict[str, Any] | None:
    """Gesichter eines Bildes messen (face_tools.image_faces) und in meta.faces ablegen (seit 1.9.1). None für
    Nicht-Bilder oder wenn die Messung scheitert; dann fehlt nur der Hinweis."""
    asset = db.get_asset(asset_id)
    if not _is_image(asset):
        return None
    path = config.ASSET_DIR / asset.filename
    if not path.exists():
        return None
    from .face_fix import face_python, image_faces  # erst hier: face_fix zieht jobs und comfy nach; misst im OpenCV-Python
    if not face_python().exists():
        return None  # ComfyUI (noch) nicht eingerichtet: Der Hinweis fehlt dann, mehr nicht
    try:
        result = image_faces(path)
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
        traceback.print_exc()
        return None
    result["version"] = IMAGE_FACES_VERSION
    db.update_asset_meta(asset_id, {"faces": result})
    return result


def image_faces_of(asset: Any) -> dict[str, Any] | None:
    """meta.faces eines Bildes in der aktuellen Fassung, sonst None (nicht gemessen)."""
    faces = (asset.meta or {}).get("faces") if asset is not None else None
    return faces if isinstance(faces, dict) and faces.get("version") == IMAGE_FACES_VERSION else None


def image_face_flags(faces: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Hinweise aus meta.faces eines Bildes, Schwellen wie bei Videos (Augenabstand bei 1080 Zeilen): small_face
    (warn), wenn das größte Gesicht unter CHECK_SMALL_FACE liegt, tight_face (info) bis CHECK_TIGHT_FACE; side_faces
    (info), wenn daneben weitere Gesichter unter CHECK_SMALL_FACE liegen (Nebenfiguren: im Video werden ihre Augen
    defekt, in e15 bemängelt)."""
    fs = _picture_faces(faces if isinstance(faces, dict) else None)
    if not fs:
        return []
    main = float(fs[0]["eyes_1080"])
    flags: list[dict[str, Any]] = []
    if main < CHECK_SMALL_FACE:
        flags.append({"code": "small_face", "level": "warn", "value": main})
    elif main < CHECK_TIGHT_FACE:
        flags.append({"code": "tight_face", "level": "info", "value": main})
    side = [float(f["eyes_1080"]) for f in fs[1:] if float(f["eyes_1080"]) < CHECK_SMALL_FACE]
    if side and main >= CHECK_SMALL_FACE:
        flags.append({"code": "side_faces", "level": "info", "value": min(side), "count": len(side)})
    return flags


def start_face_hint(faces: dict[str, Any] | None) -> str | None:
    """Hinweis am Startbild einer Videoszene, wenn sein größtes Gesicht zu klein ist (seit 1.9.1)."""
    flags = {f["code"]: f for f in image_face_flags(faces)}
    if "small_face" in flags:
        v = round(flags["small_face"]["value"])
        return t(f"Startbild: Gesicht zu klein (Augenabstand {v} px). Gemessen: unter {CHECK_SMALL_FACE} px zerfiel das "
                 f"Gesicht im Video, sobald sich der Kopf bewegte; ab etwa {CHECK_TIGHT_FACE} px hielt es auch beim Singen "
                 "und Brüllen. Die Einstellung näher neu erzeugen: halbnah oder näher, nur die Personen, die es braucht.",
                 f"Start image: face too small ({v} px between the eyes). Measured: under {CHECK_SMALL_FACE} px the face "
                 f"fell apart in the video as soon as the head moved; from about {CHECK_TIGHT_FACE} px it held even while "
                 "singing and shouting. Create the shot again closer: medium shot or closer, only the people it needs.")
    if "tight_face" in flags:
        v = round(flags["tight_face"]["value"])
        return t(f"Startbild: Gesicht knapp (Augenabstand {v} px). Das hält, wenn der Kopf ruhig bleibt; für Gesang, "
                 f"Brüllen oder Kopfbewegung näher heran (ab etwa {CHECK_TIGHT_FACE} px hielt es in jedem gemessenen Clip).",
                 f"Start image: face on the small side ({v} px between the eyes). It holds while the head stays calm; for "
                 f"singing, shouting or head movement go closer (from about {CHECK_TIGHT_FACE} px it held in every "
                 "measured clip).")
    if "side_faces" in flags:
        n = flags["side_faces"]["count"]
        if n == 1:
            return t("Startbild: ein kleines Nebengesicht. Im Video werden seine Augen oft defekt: weiter weg und abgewandt, "
                     "weglassen oder näher ran.",
                     "Start image: one small face besides the main one. Its eyes often break in the video: further away and "
                     "turned away, leave it out, or move closer.")
        return t(f"Startbild: {n} kleine Nebengesichter. Im Video werden ihre Augen oft defekt: weniger Personen, "
                 "weiter weg und abgewandt, oder näher ran.",
                 f"Start image: {n} small faces besides the main one. Their eyes often break in the video: fewer "
                 "people, further away and turned away, or move closer.")
    return None


def start_crop_hint(asset: Any, width: int, height: int) -> str | None:
    """Hinweis an einer Videoszene, deren Startbild ein anderes Seitenverhältnis hat als der Clip (seit 1.10.0): Alle Wege
    schneiden es mittig zu, bis 1.9.16 ohne ein Wort. Unter 6 % (832 × 1216 gegen 9:16 sind 18 %, 1344 × 768 gegen 16:9 2 %)
    bleibt es still."""
    meta = asset.meta or {}
    faces = meta.get("faces") if isinstance(meta.get("faces"), dict) else {}
    w, h = int(meta.get("width") or faces.get("cols") or 0), int(meta.get("height") or faces.get("rows") or 0)
    if min(w, h, width, height) <= 0:
        return None
    have, want = w / h, width / height
    lost = 1 - min(have, want) / max(have, want)
    if lost < 0.06:
        return None
    gone = round(lost * 100)
    if have < want:
        return t(f"Das Startbild ({w} × {h}) hat ein anderes Format als der Clip: Oben und unten fallen zusammen {gone} % weg. Soll alles "
                 "drauf bleiben, das Bild mit „Erweitern“ ins Filmformat bringen.",
                 f"The start image ({w} × {h}) has a different format from the clip: {gone} % is cut off at the top and bottom. To keep "
                 "all of it, bring the picture to the film's format with “Extend picture”.")
    return t(f"Das Startbild ({w} × {h}) hat ein anderes Format als der Clip: Links und rechts fallen zusammen {gone} % weg. Soll alles "
             "drauf bleiben, das Bild mit „Erweitern“ ins Filmformat bringen.",
             f"The start image ({w} × {h}) has a different format from the clip: {gone} % is cut off at the left and right. To keep all "
             "of it, bring the picture to the film's format with “Extend picture”.")


def _measure_later(asset_id: str, pid: str) -> None:
    """Bild im Hintergrund messen (Startbild ohne meta.faces, z. B. hochgeladen) und die Ansicht neu melden."""
    if asset_id in _measuring:
        return
    _measuring.add(asset_id)

    def run() -> None:
        try:
            if check_image(asset_id) is not None:
                jobs.publish({"type": "studio.changed", "project_id": pid, "updated_at": time.time()})
        except Exception:  # noqa: BLE001 - ohne Messung bleibt nur der Hinweis aus
            traceback.print_exc()
        finally:
            _measuring.discard(asset_id)

    threading.Thread(target=run, daemon=True, name="nvai-image-faces").start()


def small_face_for_fix(asset_id: str, face_index: int = 0, face_from_left: int | None = None) -> float | None:
    """„Gesicht nachrechnen“ an einem Bild (seit 1.9.1): Augenabstand des Gesichts, das der Auftrag nähme
    (face_fix.pick_face), wenn er unter FIX_SMALL_FACE Pixeln liegt, sonst None. Nachgerechnete Gesichter
    dieser Größe saßen schief (Music Clip e09/e15, Nutzer: „das funktioniert nicht mit kleinen korrekturen“)."""
    asset = db.get_asset(asset_id)
    if not _is_image(asset):
        return None
    faces = image_faces_of(asset) or check_image(asset_id)
    if not faces or not faces.get("faces"):
        return None
    from .face_fix import detect_faces, pick_face
    try:
        boxes = detect_faces(config.ASSET_DIR / asset.filename)
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
        return None
    if not boxes:
        return None
    box = boxes[pick_face(boxes, {"face_index": face_index, "face_from_left": face_from_left})]
    for f in faces["faces"]:
        cx, cy = f["x"] + f["w"] / 2, f["y"] + f["h"] / 2
        if box["x"] <= cx <= box["x"] + box["w"] and box["y"] <= cy <= box["y"] + box["h"]:
            return float(f["eyes"]) if float(f["eyes"]) < FIX_SMALL_FACE else None
    return None


# Seit 1.9.5 rechnet face_fix Gesichter unter FIX_SMALL_FACE über die ganze Person nach; abgelehnt wird nur darunter
FIX_TINY_FACE = 8


def small_face_fix_message(eyes: float) -> str:
    return t(f"Das Gesicht ist zu klein zum Nachrechnen (Augenabstand {round(eyes)} px, ab {FIX_TINY_FACE} px): Darin "
             "steckt kein Gesicht mehr. Die Einstellung näher neu erzeugen, halbnah mit großem Gesicht.",
             f"The face is too small to recompute ({round(eyes)} px between the eyes, from {FIX_TINY_FACE} px): there "
             "is no face left in it. Create the shot again closer, a medium shot with a large face.")


def take_check_view(asset: Any) -> dict[str, Any] | None:
    """Prüfung eines Takes für Oberfläche und MCP: Hinweise und die Messwerte dazu, None ohne Messung. Bilder (seit
    1.9.1): nur die Gesichter (meta.faces), mid/rim 0."""
    if _is_image(asset):
        faces = image_faces_of(asset)
        if faces is None:
            return None
        fs = _picture_faces(faces)
        return {"flags": image_face_flags(faces), "mid": 0.0, "rim": 0.0, "rim_dx": 0.0, "frozen": None,
                "faces": len(fs), "samples": 1, "eyes": fs[0]["eyes_1080"] if fs else None, "image": True}
    if asset is not None and str((asset.meta or {}).get("voice_reference") or "").startswith("klang (Wortlaut"):
        # Stimme aus einer Aufnahme, deren Text nicht passt (seit 1.10.1): nur der Klang ist übernommen
        return {"flags": [{"code": "voice_text", "level": "warn"}], "mid": 0.0, "rim": 0.0, "rim_dx": 0.0, "frozen": None,
                "faces": 0, "samples": 0, "eyes": None}
    check = (asset.meta or {}).get("check") if asset is not None else None
    if not isinstance(check, dict) or not isinstance(check.get("motion"), dict):
        return None
    m, f = check["motion"], check.get("faces") or {}
    lead = clip_info.lead_in(asset)
    real = _is_face(f)
    return {"flags": take_flags(check, lead), "mid": m["mid"], "rim": m["rim"], "rim_dx": m["rim_dx"],
            "frozen": m.get("frozen"), "faces": f.get("found", 0) if real else 0, "samples": f.get("samples", 0),
            "eyes": f.get("eyes_median") if real else None}


def check_takes(pid: str) -> dict[str, Any]:
    """Alle Video-Takes und Videoclips eines Projekts prüfen, die noch keine Messung haben (Takes von vor 1.9.0)."""
    p = load(pid)
    ids = list(dict.fromkeys([a for s in p["scenes"] if s.get("lane") == "video" for a in s.get("takes") or []]
                             + [c["asset_id"] for c in p["clips"]]))
    done, flagged = 0, {}
    starts = [(s.get("params") or {}).get("image_asset_id") for s in p["scenes"] if s.get("lane") == "video"]
    for asset_id in dict.fromkeys([a for a in ids + starts if a]):  # Bilder (seit 1.9.1): Takes und Startbilder
        asset = db.get_asset(asset_id)
        if not _is_image(asset):
            continue
        if image_faces_of(asset) is None and check_image(asset_id) is not None:
            done += 1
        codes = [x["code"] for x in image_face_flags(image_faces_of(db.get_asset(asset_id)))]
        if codes:
            flagged[asset_id] = codes
    for asset_id in ids:
        asset = db.get_asset(asset_id)
        if not _is_video(asset):
            continue
        if ((asset.meta or {}).get("check") or {}).get("version") != CHECK_VERSION:
            if check_take(asset_id) is None:
                continue
            done += 1
            asset = db.get_asset(asset_id)
        view = take_check_view(asset)
        if view and view["flags"]:
            flagged[asset_id] = [x["code"] for x in view["flags"]]
    if done:
        jobs.publish({"type": "studio.changed", "project_id": pid, "updated_at": time.time()})
    return {"measured": done, "flagged": flagged}


def check_seams(pid: str) -> dict[str, Any]:
    """Alle Anschluss-Takes eines Projekts messen, die noch keine Messung haben (Takes von vor 1.6.0)."""
    p = load(pid)
    done, flagged = 0, []
    for s in p["scenes"]:
        if s.get("lane") != "video" or not s.get("chain_from") or not s.get("take"):
            continue
        take = db.get_asset(s["take"])
        if take is None:
            continue
        if not (take.meta or {}).get("seam") and check_seam(take.id):
            done += 1
        if scene_seam(p, s):
            flagged.append(s["id"])
    if done:
        jobs.publish({"type": "studio.changed", "project_id": pid, "updated_at": time.time()})
    return {"measured": done, "flagged": flagged}


def _job_resumed(job: Job) -> None:
    """Haken für jobs.on_resume (seit 1.6.0): Ein abgebrochener Auftrag einer Szene läuft wieder (Fortsetzen nach
    Absturz oder Stopp). Die Szene, deren letzter Auftrag er war (scene.last_job), wartet wieder auf ihn."""
    pid = (job.params or {}).get("studio_project")
    if not pid or job.kind == "studio_export":
        return
    with _lock:
        try:
            p = load(pid)
        except NotFound:
            return
        for s in p["scenes"]:
            if s.get("last_job") == job.id:
                if job.id not in s.setdefault("jobs", []):
                    s["jobs"].append(job.id)
                s["error"] = None
                s.pop("cancelled", None)
                p["updated_at"] = time.time()
                _save(p)
                return


jobs.on_resume = _job_resumed


def _resumable_job(s: dict[str, Any], kind: str, params: dict[str, Any]) -> str | None:
    """Der letzte abgebrochene Auftrag der Szene, wenn er genau diesen Auftrag rechnete (gleiche Art und Einstellungen,
    nur der Seed des Laufs kam dazu) und einen Zwischenstand hat: Erzeugen setzt ihn dann fort, statt von vorn."""
    job = db.get_job(s["last_job"]) if s.get("last_job") else None
    if job is None or job.kind != kind or job.status not in ("cancelled", "error"):
        return None
    state = jobs.resume_state(job)
    if not state or not state.get("stages"):
        return None
    mine = {k: v for k, v in (job.params or {}).items() if k != "run_seed"}
    return job.id if mine == json.loads(json.dumps(params, default=str)) else None


def migration_plan(projects: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Was der Umzug in die Projektordner verschieben würde: je Projekt-ID die Asset-IDs, die nur dieses Projekt nutzt
    (auch die Vorlagen seiner Aufträge, Exporte, letzte Bilder), ohne was ein Auftrag im Verlauf als Vorlage braucht
    und ohne was schon in einem Ordner liegt. Liest nur die Datenbank."""
    assets = {a.id: a for a in db.list_assets(limit=10_000_000)}
    refs: dict[str, set[str]] = {}

    def ref(asset_id: str, pids: set[str]) -> None:
        refs.setdefault(asset_id, set()).update(pids)

    for p in projects:  # Clips, Takes, Start- und Endbilder, vorgegebener Ton, Referenzen
        for asset_id in _used_assets(p):
            ref(asset_id, {p["id"]})
    # Aufträge des Studios: neue tragen studio_project, ältere erkennt man an ihren Takes. Ihre Vorlagen (etwa das
    # letzte Bild der Szene davor) gehören zum Projekt; was ein Auftrag im Verlauf braucht, bleibt im Verlauf.
    takes = {a for p in projects for s in p["scenes"] for a in s.get("takes") or []}
    studio_jobs = {assets[a].job_id for a in takes if a in assets and assets[a].job_id}
    history_needs: set[str] = set()
    for job in db.list_jobs(limit=10_000_000):
        if job.kind == "download":
            continue
        found = set(ASSET_ID.findall(json.dumps(job.params))) - set(job.asset_ids)
        if job.id in studio_jobs or job.params.get("studio_project") or job.kind == "studio_export":
            owners = set().union(*(refs.get(a, set()) for a in job.asset_ids))
            for asset_id in found:
                ref(asset_id, owners)
        else:
            history_needs |= found
    for a in assets.values():
        meta = a.meta or {}
        if meta.get("studio_project"):  # Export
            ref(a.id, {meta["studio_project"]})
        if meta.get("studio_last_frame_of"):  # letztes Bild für einen Anschluss, auch wenn der Auftrag scheiterte
            ref(a.id, refs.get(meta["studio_last_frame_of"], set()))
    plan: dict[str, list[str]] = {p["id"]: [] for p in projects}
    for asset_id, owners in refs.items():
        a = assets.get(asset_id)
        if len(owners) != 1 or asset_id in history_needs or a is None or a.folder \
                or a.kind not in ("image", "video", "audio", "upload"):
            continue
        (owner,) = owners
        if owner in plan:
            plan[owner].append(asset_id)
    return plan


def migrate_folders() -> dict[str, int]:
    """Beim Start: Projekte von vor 0.5.15 bekommen ihren Ordner, und was nur sie nutzen, wandert hinein (Nutzer
    27.10.2026: „Hineinverschieben“, migration_plan). Es bleibt, wo es ist: was mehrere Projekte nutzen, was ein
    Auftrag im Verlauf als Vorlage braucht (Startbild, Referenz …) und was schon in einem Ordner liegt. Gibt je Projekt
    die Zahl der verschobenen Assets zurück."""
    projects = _all_projects()
    todo = [p for p in projects if not p.get("folder")]
    if not todo:
        return {}
    plan = migration_plan(projects)
    moved: dict[str, int] = {}
    for old in todo:
        path = _path(old["id"])
        with _lock:
            p = _read_project(path)
            if p is None or p.get("folder"):
                continue
            folder = project_folder(p)
            count = 0
            for asset_id in plan.get(p["id"], []):
                try:
                    db.move_asset(asset_id, folder)
                    count += 1
                except (OSError, ValueError):
                    continue  # unter Windows gerade offen oder die Datei fehlt: bleibt im Verlauf
            mtime = path.stat().st_mtime
            _save(p)
            os.utime(path, (mtime, mtime))  # die Projektliste sortiert nach Änderung: Reihenfolge behalten
            moved[p["name"]] = count
    return moved


# -------------------------------------------------------------------------------------------- Medien

def _asset_path(asset_id: str) -> tuple[Any, Path]:
    asset = db.get_asset(asset_id)
    if asset is None:
        raise StudioError(t(f"Dieses Material gibt es nicht (mehr): {asset_id}", f"There is no such media (any more): {asset_id}"))
    path = config.ASSET_DIR / asset.filename
    if not path.exists():
        name = str((asset.meta or {}).get("original_name") or path.name)
        raise StudioError(t(f"Die Datei „{name}“ fehlt: gelöscht oder verschoben.",
                            f'The file "{name}" is missing: deleted or moved.'))
    return asset, path


def _source_path(asset_id: str) -> Path:
    """Die beste Quelle eines Assets: der verlustfreie Master (meta.master), sonst die Datei selbst. Export und
    Anschluss-Startbild lesen daraus, damit nur der Export selbst komprimiert."""
    asset, path = _asset_path(asset_id)
    return jobs.master_path(asset) or path


def probe(asset_id: str) -> dict[str, Any]:
    """Art, Dauer, Format eines Assets; Bilder haben keine eigene Dauer. Laeuft in video_tools.py (PyAV)."""
    asset, path = _asset_path(asset_id)
    if asset.kind == "image" or path.suffix.lower() in IMAGE_SUFFIXES:
        return {"kind": "image", "duration": None}
    if asset.kind not in ("video", "audio", "upload"):
        raise StudioError(t(f"{asset_id} ist weder Bild, Video noch Ton.", f"{asset_id} is not an image, video or audio."))
    script = Path(__file__).with_name("video_tools.py")
    try:
        proc = subprocess.run([str(comfy.comfy_python()), "-I", str(script), "probe", str(path)], capture_output=True,
                              text=True, errors="replace", timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        raise StudioError(t("ComfyUI fehlt oder ist unvollständig, ohne es lassen sich Videos und Ton nicht lesen: das "
                            "Setup von NVAI-open noch einmal ausführen.",
                            "ComfyUI is missing or incomplete, and videos and sound cannot be read without it: run the "
                            "NVAI-open setup again.")) from None
    if proc.returncode != 0:
        raise StudioError(t(f"Datei nicht lesbar: {asset.filename}", f"Cannot read file: {asset.filename}"))
    info = json.loads(proc.stdout.strip().splitlines()[-1])
    kind = "video" if info.get("video") else "audio"
    out = {"kind": kind, "duration": ticks(info["seconds"]) if info.get("seconds") else None,
           "audio": bool(info.get("audio"))}
    if kind == "video":
        out.update(width=info.get("width"), height=info.get("height"), fps=info.get("fps"))
    return out


def _media(p: dict[str, Any], asset_id: str) -> dict[str, Any]:
    """Medieninfo aus dem Projekt-Cache, sonst einmal gemessen."""
    m = p.setdefault("media", {})
    if asset_id not in m:
        m[asset_id] = probe(asset_id)
    return m[asset_id]


# ----------------------------------------------------------------------------------------- Abfragen

def _find(items: list[dict[str, Any]], item_id: str, what: str) -> dict[str, Any]:
    for it in items:
        if it["id"] == item_id:
            return it
    raise NotFound(t(f"Unbekannte {what}: {item_id}", f"Unknown {what}: {item_id}"))


def _ref_scene(p: dict[str, Any], scene_id: str, de: str, en: str) -> dict[str, Any]:
    """Die Szene, auf die eine andere verweist (Anschluss, Satz, Stimme). Gibt es sie nicht mehr, nennt der Fehler den
    Verweis statt einer internen Kennung (scene.delete räumt Verweise auf, ältere Projekte und Pakete nicht immer)."""
    found = next((x for x in p["scenes"] if x["id"] == scene_id), None)
    if found is None:
        raise StudioError(t(f"{de} gibt es nicht mehr: bitte neu wählen.", f"{en} no longer exists: please choose another one."))
    return found


def clip_speed(c: dict[str, Any]) -> float:
    return float(c.get("speed") or 1.0)  # Projekte vor der Geschwindigkeit kennen das Feld nicht


def clip_length(c: dict[str, Any]) -> int:
    """Länge auf der Zeitleiste: Material (Out − In) durch die Geschwindigkeit."""
    return int(round((c["out"] - c["in"]) / clip_speed(c)))


def clip_end(c: dict[str, Any]) -> int:
    return c["start"] + clip_length(c)


def _media_at(c: dict[str, Any], offset: int) -> int:
    """Medienzeit, die `offset` Ticks nach dem Clipanfang auf der Zeitleiste läuft."""
    return c["in"] + int(round(offset * clip_speed(c)))


def edit_duration(p: dict[str, Any]) -> int:
    """Ende des letzten Clips oder Textblocks (seit 1.9.0: ein Abspann darf nach dem letzten Bild über Schwarz laufen)."""
    return max([clip_end(c) for c in p.get("clips", [])]
               + [x["start"] + x["duration"] for x in p.get("texts") or []], default=0)


def composition_duration(p: dict[str, Any]) -> int:
    return max((s["start"] + s["duration"] for s in p.get("scenes", [])), default=0)


def _lane_end(p: dict[str, Any], lane: str) -> int:
    return max((s["start"] + s["duration"] for s in p["scenes"] if s["lane"] == lane), default=0)


# ------------------------------------------------------------------------------------------- Befehle

Command = Callable[[dict[str, Any], dict[str, Any]], Any]
COMMANDS: dict[str, Command] = {}
HELP: dict[str, str] = {}


def command(name: str, help_text: str) -> Callable[[Command], Command]:
    def deco(fn: Command) -> Command:
        COMMANDS[name] = fn
        HELP[name] = help_text
        return fn
    return deco


class _Fields(dict):
    """params eines Befehls, die sich merken, wonach der Befehl gefragt hat (seit 1.10.0). Ein Feld, das kein Befehl kennt
    („asset“ statt „asset_id“), blieb bis 1.9.16 ohne Meldung wirkungslos: Der Agent hielt die Änderung für erledigt."""

    def __init__(self, raw: dict[str, Any]) -> None:
        super().__init__(raw)
        self.seen: set[str] = set()

    def get(self, key: str, default: Any = None) -> Any:
        self.seen.add(key)
        return super().get(key, default)

    def __getitem__(self, key: str) -> Any:
        self.seen.add(key)
        return super().__getitem__(key)

    def __contains__(self, key: object) -> bool:
        self.seen.add(str(key))
        return super().__contains__(key)

    def pop(self, key: str, *default: Any) -> Any:
        self.seen.add(key)
        return super().pop(key, *default)

    def _all(self) -> None:
        self.seen.update(super().keys())

    def __iter__(self) -> Any:
        self._all()
        return super().__iter__()

    def keys(self) -> Any:
        self._all()
        return super().keys()

    def items(self) -> Any:
        self._all()
        return super().items()

    def values(self) -> Any:
        self._all()
        return super().values()


# character.add geht seine Felder selbst durch; hier steht, welche es kennt
_KNOWN_FIELDS = {"character.add": {
    "from_lora", "from_card", "voice_card", "variant", "scene", "name", "loras", "voice", "voice_text", "accent", "language", "voice_from",
    "voice_asset_id", "kind", "facts", "description", "style", "style_id", "refs", "settings", "prompts"}}
# Sammelt während apply, welche Felder ohne Wirkung blieben (auch aus jedem Befehl eines batch)
_ignored: contextvars.ContextVar[list[str] | None] = contextvars.ContextVar("studio_ignored", default=None)


def _note_ignored(name: str, given: dict[str, Any], a: _Fields) -> None:
    """Felder, die der Befehl nicht benutzt hat, mit dem Namen, der gemeint sein könnte: „clip.add: asset (asset_id?)“."""
    out = _ignored.get()
    if out is None:
        return
    known = _KNOWN_FIELDS.get(name) or a.seen
    rows = [(key, key, known) for key in given if key not in known]
    if name in ("scene.add", "scene.update") and isinstance(given.get("params"), dict):
        rows += [(f"params.{key}", key, scene_values.KNOWN) for key in given["params"] if key not in scene_values.KNOWN]
    for shown, key, names in rows:
        near = difflib.get_close_matches(str(key), [x for x in names if x != key and x not in given], n=1, cutoff=0.6)
        out.append(f"{name}: {shown}" + (f" ({near[0]}?)" if near else ""))


def _run_command(p: dict[str, Any], name: str, params: Any) -> Any:
    """Einen Befehl ausführen. Passt ein Wert nicht, kommt ein lesbarer Satz statt „Internal Server Error“ (seit 1.9.16),
    und das Projekt bleibt, wie es war."""
    if params is not None and not isinstance(params, dict):
        raise StudioError(t(f"{name}: params ist ein Objekt {{Name: Wert}}.", f"{name}: params is an object {{name: value}}."))
    given = dict(params or {})
    a = _Fields(given)
    try:
        result = COMMANDS[name](p, a)
        _note_ignored(name, given, a)
        return result
    except StudioError:
        raise
    except scene_values.BadValue as exc:
        raise StudioError(f"{name}: {exc}") from exc
    except (TypeError, ValueError, KeyError, AttributeError, IndexError, OverflowError) as exc:
        log.warning("Studio: Befehl %s mit unpassendem Wert", name, exc_info=True)
        raise StudioError(t(f"{name}: Ein Wert passt nicht zu seinem Feld ({type(exc).__name__}: {exc}). Die Felder nennt "
                            "GET /api/studio/commands.",
                            f"{name}: a value does not fit its field ({type(exc).__name__}: {exc}). GET /api/studio/commands "
                            "lists the fields.")) from exc


def current(pid: str) -> dict[str, Any]:
    """Das Projekt mit allen fertigen Aufträgen (seit 1.9.16). Takes trägt sonst erst der nächste Abruf ein, den die
    Oberfläche ständig macht, ein Agent aber nicht: Sein „Übernehmen“ gleich nach dem Rechnen legte nichts in den
    Schnitt, und der Export nahm statt der fertigen Clips noch die Entwürfe."""
    with _lock:
        p = load(pid)
        open_jobs = [j for x in (*p["scenes"], *(p.get("characters") or [])) for j in x.get("jobs") or []]
        return refresh(pid) if open_jobs else p


def apply(pid: str, name: str, params: dict[str, Any] | None = None, ignored: list[str] | None = None) -> tuple[dict[str, Any], Any]:
    """Befehl ausfuehren, speichern, den alten Stand auf den Rueckgaengig-Stapel legen. ignored sammelt Felder, die der
    Befehl nicht benutzt hat (seit 1.10.0)."""
    if name not in COMMANDS:
        raise StudioError(t(f"Unbekannter Befehl: {name}", f"Unknown command: {name}"))
    with _lock:
        p = current(pid)
        before = copy.deepcopy(p)
        token = _ignored.set(ignored)
        try:
            result = _run_command(p, name, params)
        finally:
            _ignored.reset(token)
        if ignored:
            log.info("Studio: ohne Wirkung: %s", "; ".join(ignored[:12]))
        _tidy_links(p)
        p["updated_at"] = time.time()
        _save(p)
        if p["name"] != before["name"]:
            # Ordner erst umbenennen, wenn der Befehl (auch jeder in einem batch) gelungen und gespeichert ist; sonst
            # stünde das Projekt auf dem alten Ordner und das Material im neuen
            _follow_name(p)
            _save(p)
        stack = _undo.setdefault(pid, [])
        stack.append(before)
        del stack[:-UNDO_LIMIT]
        _redo.pop(pid, None)
    return p, result


def undo(pid: str) -> dict[str, Any]:
    with _lock:
        stack = _undo.get(pid) or []
        if not stack:
            raise StudioError(t("Nichts zum Rückgängigmachen.", "Nothing to undo."))
        current = load(pid)
        p = stack.pop()
        _keep_generation(p, current)
        _keep_folder(p, current)
        _redo.setdefault(pid, []).append(current)
        p["updated_at"] = time.time()
        _save(p)
    return p


def redo(pid: str) -> dict[str, Any]:
    with _lock:
        stack = _redo.get(pid) or []
        if not stack:
            raise StudioError(t("Nichts zum Wiederholen.", "Nothing to redo."))
        current = load(pid)
        p = stack.pop()
        _keep_generation(p, current)
        _keep_folder(p, current)
        _undo.setdefault(pid, []).append(current)
        p["updated_at"] = time.time()
        _save(p)
    return p


def _keep_generation(restored: dict[str, Any], current: dict[str, Any]) -> None:
    """Was Erzeugungsauftraege eingetragen haben, ist kein Befehl: Rueckgaengig und Wiederholen behalten neue Takes,
    laufende Auftraege und wartende Anschluesse, statt sie mit dem alten Stand zu verlieren."""
    now = {s["id"]: s for s in current["scenes"]}
    fit: list[dict[str, Any]] = []
    for s in restored["scenes"]:
        c = now.get(s["id"])
        if c is None:
            continue
        # Neu ist nur ein Take mit Material: Ein Auftrag legt seins immer an. Ein fehlender (etwa aus einem Import, den
        # „Reparieren“ entfernt hat) kam sonst mit Wiederholen zurück
        new_takes = [a for a in c["takes"] if a not in s["takes"] and _asset_ok(a)]
        s["takes"] = s["takes"] + new_takes
        s["jobs"] = list(c.get("jobs") or [])
        s["error"] = c.get("error")
        # last_job seit 1.8.1 auch: sonst bot Erzeugen nach Rückgängig das Fortsetzen nicht mehr an
        old_run = s.get("start_run") or {}
        for key in ("waiting_for", "cancelled", "last_job", "start_run", "start_made"):
            if c.get(key):
                s[key] = copy.deepcopy(c[key])
            else:
                s.pop(key, None)
        run = s.get("start_run") or {}
        prm = s.setdefault("params", {})
        if (run.get("picked") and not (old_run.get("token") == run.get("token") and old_run.get("done"))
                and (prm.get("image_asset_id") or None) == run.get("before") and _asset_ok(run["picked"])):
            # Das Startbild kam nach dem gemerkten Stand: behalten wie einen neuen Take
            now_img = (c.get("params") or {}).get("image_asset_id")
            prm["image_asset_id"] = now_img if now_img in run.get("variants", []) else run["picked"]
        # Ein Take aus einem Auftrag nach dem gemerkten Stand gilt (seit 1.8.1): Vorher blieb der alte gewählt, wenn die
        # Szene schon einen hatte, und Rückgängig einer ganz anderen Aktion wählte den neuen wieder ab
        if c.get("take") and (not s.get("take") or c["take"] in new_takes):
            s["take"] = c["take"]
            fit.append(s)
    # Charakterkarten ebenso (seit 1.9.16): Rückgängig irgendeines Befehls nahm sonst alle Bilder mit, die eine Karte seit
    # dem gemerkten Stand bekommen hatte. Ein Bild von vorher, das dort fehlt, hat ein Befehl entfernt: Es bleibt weg.
    cards = {c["id"]: c for c in current.get("characters") or []}
    for c in restored.get("characters") or []:
        cur = cards.get(c["id"])
        if cur is None:
            continue
        images = c.setdefault("images", [])
        known = {i["id"] for i in images}
        for rec in cur.get("images") or []:
            if (rec["id"] not in known and rec.get("job_id") and float(rec.get("at") or 0) > float(restored.get("updated_at") or 0)
                    and _asset_ok(rec["asset_id"])):
                rec = copy.deepcopy(rec)
                images.append(rec)
                if rec.get("chosen"):
                    rec["chosen"] = False
                    _choose_cast(images, rec, only_if_none=True)
        c["jobs"] = copy.deepcopy(cur.get("jobs") or [])
        c["error"] = cur.get("error")
    restored["media"] = {**restored.get("media", {}), **current.get("media", {})}
    for s in fit:
        _fit_voice(restored, s)  # Sprecher-Szene: so lang wie ihr Take


def _keep_folder(restored: dict[str, Any], current: dict[str, Any]) -> None:
    """Der Ordner ist kein Befehl: Er liegt auf der Platte, wie ihn der letzte Stand benannt hat, und folgt dann dem
    zurückgeholten Namen."""
    if current.get("folder"):
        restored["folder"] = current["folder"]
    _follow_name(restored)


def history(pid: str) -> dict[str, int]:
    return {"undo": len(_undo.get(pid) or []), "redo": len(_redo.get(pid) or [])}


PROJECT_FIELDS = ("name", "width", "height", "fps", "video_quality", "ducking", "music_first", "lead_in_s", "loras",
                  "style", "style_text")


@command("project.update", "Name oder Einstellungen: name, width, height, fps [num, den], video_quality (dfr = höchste Qualität: "
         "LTX-2.5 mit DFR, MiniMax H3 mit zwei Durchgängen | standard = schneller | draft = erst Entwürfe: von jeder "
         "Videoszene nur die erste Stufe, die guten rechnet POST …/generate {final: true} danach fertig, seit 1.10.0 genau "
         "diese Clips; Wege ohne eigene erste Stufe im kleinen Format des Modells; je Szene params.quality \"draft\"), "
         "ducking (true: Musik unter den Sätzen der Spur „Stimme“ im Export leiser; in neuen Projekten seit 1.9.16 an), music_first (true: Ton der Videos "
         "und Geräusche bleibt im Export mindestens 6 dB unter der Musik, seit 1.9.2), lead_in_s (Vorlauf von "
         "LTX-2.5-Szenen mit Startbild in Sekunden, 0 bis 3, Vorgabe 1.4, 0 = aus), loras [{model_id, strength}] "
         "(Aussehen des Projekts, seit 1.9.15: gelten in jeder Bild- und Videoszene, zu deren Modell sie passen, auch "
         "in ihren Startbildern; ersetzt die Liste; eine Szene schaltet sie mit params.loras_off [model_id] ab), style "
         "(Stil des Films, seit 1.9.16: Kennung aus GET /api/studio/cast → styles, etwa anim3d, painted, watercolor; gilt "
         "für alle Charakterkarten ohne eigenen Stil und vorn im Prompt jeder Bild- und Videoszene samt Startbild; eine "
         "Szene weicht mit params.style ab, \"none\" = ohne; leer = kein Stil), style_text (eigene Worte: ergänzen den Stil, "
         "ohne style sind sie der Stil; aus einem Bild liest sie POST /api/prompt/expand mit target \"style\")")
def _project_update(p: dict[str, Any], a: dict[str, Any]) -> None:
    # Ein Feld, das es nicht gibt (etwa alles unter „settings“), blieb bis 1.9.15 ohne ein Wort wirkungslos
    unknown = [k for k in a if k not in PROJECT_FIELDS]
    if unknown:
        raise StudioError(t(f"project.update kennt {', '.join(unknown)} nicht. Felder: {', '.join(PROJECT_FIELDS)}.",
                            f"project.update does not know {', '.join(unknown)}. Fields: {', '.join(PROJECT_FIELDS)}."))
    if "name" in a:
        p["name"] = scene_values.text(a["name"], "name", 200).strip() or p["name"]  # den Ordner benennt apply erst nach dem Speichern um
    s = p["settings"]
    for key in ("width", "height"):
        if key in a:
            value = int(scene_values.number(a[key], key))
            if not 128 <= value <= 7680 or value % 2:
                raise StudioError(t(f"{key} muss gerade sein, 128 bis 7680.", f"{key} must be even, 128 to 7680."))
            s[key] = value
    if "fps" in a:
        num, den = (int(a["fps"][0]), int(a["fps"][1])) if isinstance(a["fps"], (list, tuple)) else (int(a["fps"]), 1)
        if num <= 0 or den <= 0 or not 1 <= num / den <= 120:
            raise StudioError(t("Bildrate 1 bis 120.", "Frame rate 1 to 120."))
        s["fps"] = [num, den]
    if "video_quality" in a:
        if a["video_quality"] not in ("dfr", "standard", "draft"):
            raise StudioError(t("Videoqualität: dfr, standard oder draft.", "Video quality: dfr, standard or draft."))
        s["video_quality"] = a["video_quality"]
    if "ducking" in a:
        s["ducking"] = bool(a["ducking"])
    if "music_first" in a:
        s["music_first"] = bool(a["music_first"])
    if "lead_in_s" in a:
        value = float(a["lead_in_s"] or 0)
        if not 0 <= value <= 3:
            raise StudioError(t("Vorlauf: 0 bis 3 Sekunden.", "Lead-in: 0 to 3 seconds."))
        s["lead_in_s"] = round(value, 2)
    if "loras" in a:
        s["loras"] = _character_loras(a["loras"])
    _style_fields(s, a, "style")


def _style_fields(target: dict[str, Any], a: dict[str, Any], key: str) -> None:
    """Stil aus styles.py (Projekt: key „style“, Karte: „style_id“, dort heißen die eigenen Worte seit 1.9.0 schon „style“)
    und die eigenen Worte des Projekts (style_text); leer = weg."""
    if key in a:
        value = str(a[key] or "")
        if value and styles.get(value) is None:
            known = ", ".join(s.id for s in styles.STYLES)
            raise StudioError(t(f"Stil {value} gibt es nicht ({known}).", f"No style {value} ({known})."))
        if value:
            target[key] = value
        else:
            target.pop(key, None)
    if key == "style" and "style_text" in a:
        value = " ".join(str(a["style_text"] or "").split())[:2000]
        if value:
            target["style_text"] = value
        else:
            target.pop("style_text", None)


# ---------------------------------------------------------------------------------------- Figuren (seit 0.5.24)
#
# Nutzer 12.11.2026: „lora charachter muss auch im studio zuweisbar sein. inklusive stimme.“ Eine Figur gehört zum
# Projekt: Name, LoRAs für ihr Aussehen (je Szene greifen die, die zum Modell passen; ihre Trigger-Wörter kommen vorn
# in den Prompt) und eine Stimme wie bei Sprecher-Szenen (beschreiben, gleich wie eine Sprecher-Szene, aus einer
# Aufnahme). Bild- und Videoszenen nennen in params.characters, wer zu sehen ist, Sprecher-Szenen in
# params.character, wer spricht. Eine Videoszene mit params.audio_from (eine Sprecher-Szene) bekommt deren Take als
# Ton: LTX-2.5 bewegt die Lippen dazu, die Figur spricht im Video mit ihrer Stimme.

VOICE_KEYS = ("voice", "voice_from", "voice_asset_id", "voice_text", "accent", "language")


def characters(p: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["id"]: c for c in p.get("characters") or []}


def _character_loras(value: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in scene_values.loras(value) if value else []:
        model_id = item["model_id"]
        entry = registry.get_entry(model_id)
        if entry is None or entry.get("kind") != "lora":
            raise StudioError(t(f"Unbekannte LoRA: {model_id}", f"Unknown LoRA: {model_id}"))
        strength = float(item["strength"])
        # bis 3 wie beim Generieren (LoraRef): selbst trainierte LoRAs brauchen manchmal mehr (Somi mit alpha 1: 2,5)
        if not 0.0 <= strength <= 3.0:
            raise StudioError(t("LoRA-Stärke 0 bis 3.", "LoRA strength 0 to 3."))
        if all(x["model_id"] != model_id for x in out):
            out.append({"model_id": model_id, "strength": round(strength, 3)})
    return out


def _character_fields(p: dict[str, Any], c: dict[str, Any], a: dict[str, Any]) -> None:
    if "name" in a:
        name = str(a["name"] or "").strip()
        if not name:
            raise StudioError(t("Die Figur braucht einen Namen.", "The character needs a name."))
        c["name"] = name[:80]
    if "loras" in a:
        c["loras"] = _character_loras(a["loras"])
    if a.get("voice_card"):  # nur die Stimme einer anderen Karte, auch aus einem anderen Projekt (seit 1.10.0)
        c.update(_card_voice(p, *_card_source(p, a["voice_card"])))
    for key in ("voice", "voice_text"):
        if key in a:
            c[key] = str(a[key] or "")
    if "language" in a:
        c["language"] = str(a["language"] or "auto")
    if "accent" in a:  # Akzent der Aufnahme (seit 1.10.1)
        if a["accent"] not in (None, "", "keep", "remove"):
            raise StudioError(t("accent ist keep (Akzent der Aufnahme behalten) oder remove (entfernen).",
                                "accent is keep (keep the accent of the recording) or remove."))
        c["accent"] = a["accent"] or "keep"
    if "voice_from" in a:
        source = a["voice_from"] or None
        if source is not None and _find(p["scenes"], source, t("Szene", "scene"))["lane"] != "voice":
            raise StudioError(t("Die Vorlage der Stimme muss eine Sprecher-Szene sein.",
                                "The voice reference must be a narrator scene."))
        c["voice_from"] = source
    if "voice_asset_id" in a:
        asset_id = a["voice_asset_id"] or None
        if asset_id is not None:
            _media(p, asset_id)  # gibt es die Aufnahme?
        c["voice_asset_id"] = asset_id
        _voice_here(p, c, a)
    # Charakterblätter (seit 1.9.0, cast.py): Art, Beschreibung, eigener Stil, Vorlagen, Vorgaben, eigene Prompts
    if "kind" in a:
        kind = str(a["kind"] or "person")
        if kind not in cast.ROLES:
            raise StudioError(t(f"Art {kind} gibt es nicht ({', '.join(cast.ROLES)}).",
                                f"No kind {kind} ({', '.join(cast.ROLES)})."))
        c["kind"] = kind
    if "facts" in a or ("kind" in a and c.get("facts")):  # Angaben je Art (seit 1.10.0, card_facts.py): nur die genannten ändern
        given = a.get("facts") or {}
        try:
            c["facts"] = card_facts.clean(c.get("kind") or "person",
                                          {**(c.get("facts") or {}), **given} if isinstance(given, dict) else given)
        except ValueError as exc:
            raise StudioError(t(f"Angabe {exc.args[0]}: möglich sind {exc.args[1]}.", f"Detail {exc.args[0]}: possible are {exc.args[1]}.")) from exc
    for key in ("description", "style"):
        if key in a:
            c[key] = str(a[key] or "")[:4000]
    _style_fields(c, a, "style_id")
    if "refs" in a:
        refs = list(dict.fromkeys(str(x) for x in (a["refs"] or []) if x))
        for asset_id in refs:
            if db.get_asset(asset_id) is None:
                raise StudioError(t(f"Vorlage {asset_id} gibt es nicht.", f"No reference {asset_id}."))
        c["refs"] = refs[:8]
    if "settings" in a:
        cur = dict(c.get("settings") or {})
        for key, value in (a["settings"] or {}).items():
            if key in ("model_id", "count", "seed", "face_fix"):
                cur[key] = value
        c["settings"] = cur
    if "variant" in a:  # neue Varianten legt character.add an
        if a["variant"]:
            raise StudioError(t("Eine Karte lässt sich nur von ihrer Vorlage lösen (variant: null). Eine Variante legt character.add an.",
                                "A card can only be detached from its source (variant: null). character.add creates a variant."))
        c.pop("variant", None)
    if "prompts" in a:  # eigener Prompt je Ansicht; leer = Vorlage aus cast.build_prompt
        c["prompts"] = {str(k): str(v) for k, v in (a["prompts"] or {}).items() if str(v or "").strip()}


@command("character.add", "Figur anlegen: name, loras [{model_id, strength}] (ihr Aussehen; je Szene greifen die, "
         "die zum Modell passen, ihre Trigger-Wörter kommen in den Prompt), Stimme wie bei Sprecher-Szenen: voice "
         "(Beschreibung), voice_from (Sprecher-Szene als Vorlage), voice_asset_id und voice_text (Aufnahme), accent (keep|remove: "
         "Akzent der Aufnahme behalten oder entfernen, seit 1.10.1), language. "
         "Zuordnen: Bild- und Videoszenen params.characters [ids] (wer zu sehen ist; Karten mit Bildern gehen seit 1.9.1 "
         "als Referenzen samt Beschreibung ins Startbild bzw. Standbild, die Ansichten je Karte in params.cast_views "
         "{Karten-id: [main, closeup, side …]}, sonst Nahaufnahme + Hauptbild; params.same_place = true, seit 1.10.1: das "
         "Startbild entsteht aus dem letzten Bild der Szene davor, neu kommt nur, wer dort noch nicht zu sehen ist; Aufbau nach "
         "Vorlage für Standbild und Startbild, seit 1.11.0: params.controlnet_image_asset_id, controlnet_preprocess "
         "canny|pose|sketch|none, controlnet_strength (leer: Skizze 0.5, sonst 0.8)), Sprecher-Szenen "
         "params.character (wer spricht), Videoszenen params.audio_from (Sprecher-Szene, deren Take der Ton wird). "
         "Charakterblätter (seit 1.9.0): kind (person|vehicle|prop|group), facts (seit 1.10.0, gehen in jeden Prompt; genannte "
         "ändern, null entfernt: person {gender: male|female, age: Jahre, being: human|animal|creature, stage: young|adult|old für "
         "Tiere und Wesen}, vehicle {type, era, color, condition: new|clean|used|worn|broken, drive: left|right}, prop {type, size, "
         "material, color, condition}, group {count, who: men|women|mixed|children, ages: young|adult|old|mixed, role}), "
         "description (englisch: Aussehen, Bauweise, Merkmale), style_id (Stil aus GET /api/studio/cast → styles, seit 1.9.16; sonst gilt der des Projekts, ohne beide "
         "ein Studiofoto; mit einem Foto in refs wird die Person umgestaltet und bleibt erkennbar), style (eigene Worte: "
         "ergänzen den Stil, ohne style_id sind sie der Stil und gehen vor den des Projekts), refs [asset ids] "
         "(Vorlagen: Foto der Person, Requisit), settings "
         "{model_id, count, seed, face_fix}, prompts {Ansicht: eigener Prompt}; Bilder erzeugt "
         "POST /api/studio/projects/{id}/characters/{cid}/generate. Figur aus einer LoRA (seit 1.9.15): from_lora "
         "[LoRA-ID] füllt Name, LoRA samt passender Stärke und, bei hier trainierten, Beschreibung und Bild aus dem "
         "Datensatz; was sonst angegeben ist, geht vor. from_card {project, id} (seit 1.10.0) übernimmt eine Karte aus einem "
         "anderen Projekt samt gewählten Bildern, LoRAs und Stimme (Liste: GET /api/studio/cards), voice_card {project, id} "
         "nur ihre Stimme (auch bei character.update). variant (seit 1.10.0): neue Karte aus einer Karte, {of: Karten-ID oder "
         "{project, id}, mode: same (dieselbe Figur in anderer Kleidung, dasselbe Stück verändert) | match (passende neue Figur "
         "bzw. passendes Stück im gleichen Look), change: was anders ist (englisch), look: nur bei same, Karten-ID oder {project, "
         "id}, von der Kleidung, Farben und Material kommen}, dazu facts und name; danach das Hauptbild erzeugen (role main), es "
         "entsteht nach den Bildern dieser Karten. scene [Szenen-ID] nimmt "
         "die neue Figur gleich in diese Bild- oder Videoszene")
def _character_add(p: dict[str, Any], a: dict[str, Any]) -> dict[str, str]:
    chars = p.setdefault("characters", [])
    c = {"id": db.new_id("chr"), "name": "", "loras": [], "voice": "", "voice_from": None, "voice_asset_id": None,
         "voice_text": "", "language": "auto"}
    scene = _find(p["scenes"], str(a["scene"]), t("Szene", "scene")) if a.get("scene") else None
    if scene is not None and scene["lane"] != "video":
        raise StudioError(t("Figuren im Bild gibt es nur in Bild- und Videoszenen.",
                            "Only image and video scenes show characters."))
    if a.get("variant") and (a.get("from_card") or a.get("from_lora")):
        raise StudioError(t("Eine Variante entsteht aus einer Karte: variant ohne from_card und from_lora angeben.",
                            "A variant is made from a card: give variant without from_card and from_lora."))
    lora = str(a.get("from_lora") or "")
    given, picture = _lora_card(lora) if lora else ({}, None)
    images: list[dict[str, Any]] = []
    if a.get("from_card"):
        given, images = _card_from(p, a["from_card"])
        if origin := _card_source(p, a["from_card"])[1].get("variant"):
            c["variant"] = _variant_copy(p, origin)
    if a.get("variant"):
        given, c["variant"] = _card_variant(p, a["variant"], a.get("facts"))
        a = {k: v for k, v in a.items() if k != "facts"}
    if a.get("voice_card"):
        given = {k: v for k, v in given.items() if k not in VOICE_KEYS}
    a = {**given, **{k: v for k, v in a.items() if k not in ("from_lora", "from_card", "variant", "scene")}}
    _character_fields(p, c, {"name": a.get("name") or t(f"Figur {len(chars) + 1}", f"Character {len(chars) + 1}"),
                             **{k: v for k, v in a.items() if k != "name"}})
    if images:
        c["images"] = images
    if picture is not None:
        _training_picture(p, c, *picture)
    chars.append(c)
    if scene is not None:
        params = scene.setdefault("params", {})
        params["characters"] = [*(params.get("characters") or []), c["id"]]
    return {"id": c["id"]}


# Was ein kopiertes Bild oder eine kopierte Aufnahme an Angaben behält; Verweise auf andere Dateien bleiben zurück
_COPY_META = ("width", "height", "faces", "original_name", "from_training", "speech", "text", "voice", "language", "duration_s",
              "recorded", "seconds", "voice_id")


def _copy_into(a: Any, folder: str) -> Any:
    """Kopie eines Assets in einem Ordner; None, wenn die Datei fehlt."""
    name = f"{folder}/{db.new_id('upl')}{Path(a.filename).suffix.lower()}"
    try:
        shutil.copyfile(config.ASSET_DIR / a.filename, config.ASSET_DIR / name)
    except OSError:
        return None
    meta = {k: v for k, v in (a.meta or {}).items() if k in _COPY_META}
    if voices.is_voice(a):
        meta["voice_id"] = a.id
    return db.create_asset(kind=a.kind, filename=name, prompt=a.prompt, model_id=a.model_id or "", meta={**meta, "copied_from": a.id})


def _asset_copy(p: dict[str, Any], asset_id: Any) -> Any:
    """Kopie eines Bildes oder einer Aufnahme im Ordner dieses Projekts; None, wenn es das Original nicht mehr gibt."""
    a = db.get_asset(str(asset_id)) if asset_id else None
    return _copy_into(a, project_folder(p)) if a is not None else None


def voice_in_folder(voice_id: str, folder: str) -> Any:
    """Eine Stimme aus „Meine Stimmen“ im Projektordner (seit 1.11.0): die Kopie, die dort schon liegt, sonst eine neue. So ist
    das Paket eines Projekts vollständig, und eine gelöschte Stimme fehlt keiner Szene."""
    a = db.get_asset(voice_id)
    if a is None:
        return None
    here = next((x for x in db.voice_copies(voice_id) if x.folder == folder and (config.ASSET_DIR / x.filename).exists()), None)
    if here is not None:
        return here
    target = db.asset_file(folder)
    if target is None or (not target.is_dir() and not restore_folder(folder)):
        return None
    return _copy_into(a, folder)


def _voice_here(p: dict[str, Any], owner: dict[str, Any], given: Any) -> None:
    """Zeigt voice_asset_id einer Szene (params) oder Figur auf „Meine Stimmen“, gilt danach die Kopie im Projektordner; nennt
    der Befehl (given) keinen Text dazu, der vorgelesene, damit die Sprechweise bleibt."""
    a = db.get_asset(str(owner["voice_asset_id"])) if owner.get("voice_asset_id") else None
    if not voices.is_voice(a):
        return
    copy_ = voice_in_folder(a.id, project_folder(p))
    if copy_ is None:
        raise StudioError(t("Diese Stimme ließ sich nicht ins Projekt kopieren.", "This voice could not be copied into the project."))
    owner["voice_asset_id"] = copy_.id
    if not str((given or {}).get("voice_text") or "").strip():
        owner["voice_text"] = str(((a.meta or {}).get("recorded") or {}).get("said") or "")


def _card_source(p: dict[str, Any], source: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """{project, id} → (Projekt, Karte)"""
    src = source if isinstance(source, dict) else {}
    q = p if src.get("project") == p["id"] else load(str(src.get("project") or ""))
    return q, _find(q.get("characters") or [], str(src.get("id") or ""), t("Karte", "card"))


def _card_voice(p: dict[str, Any], q: dict[str, Any], c: dict[str, Any]) -> dict[str, Any]:
    """Stimme der Karte c aus Projekt q für p: ihre Beschreibung und die Aufnahme als Kopie."""
    record, said, accent = _card_recording(q, c)
    copy = _asset_copy(p, record.id) if record is not None else None
    return {"voice": c.get("voice") or "", "voice_from": None, "voice_asset_id": copy.id if copy is not None else None,
            "voice_text": said if copy is not None else "", "accent": accent}


def _card_details(p: dict[str, Any], q: dict[str, Any], c: dict[str, Any]) -> dict[str, Any]:
    """Angaben der Karte c aus Projekt q für p, ohne Bilder und Stimme."""
    fields: dict[str, Any] = {k: c[k] for k in ("name", "kind", "facts", "description", "style_id", "style", "settings", "prompts",
                                               "language") if c.get(k)}
    fields["loras"] = [x for x in c.get("loras") or [] if registry.get_entry(x["model_id"]) is not None]
    if not (c.get("style_id") or c.get("style")):  # Stil aus ihrem Film: Die Bilder sind schon so gezeichnet
        film = {"style_id": q["settings"].get("style"), "style": q["settings"].get("style_text")}
        here = {"style_id": p["settings"].get("style"), "style": p["settings"].get("style_text")}
        if film != here:
            fields.update({k: v for k, v in film.items() if v})
    return fields


def _card_from(p: dict[str, Any], source: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Angaben und gewählte Bilder einer Karte aus einem anderen Projekt (seit 1.10.0). Die Kopie steht für sich: Bilder,
    Vorlagen und die Aufnahme der Stimme kommen in den Ordner dieses Projekts, das andere lässt sich danach löschen."""
    q, c = _card_source(p, source)
    fields = _card_details(p, q, c)
    refs = [_asset_copy(p, x) for x in c.get("refs") or []]
    fields["refs"] = [a.id for a in refs if a is not None]
    fields.update(_card_voice(p, q, c))
    images = []
    for img in c.get("images") or []:
        asset = _asset_copy(p, img["asset_id"]) if img.get("chosen") else None
        if asset is not None:
            images.append({**_cast_record(img["role"], asset, img.get("prompt") or "", dict(img.get("settings") or {})), "chosen": True})
    return fields, images


def _variant_copy(p: dict[str, Any], v: dict[str, Any]) -> dict[str, Any]:
    """Herkunft einer Variante mit Kopien der Bilder ihrer Vorlagen in diesem Projekt."""
    out = copy.deepcopy(v)
    for part in (out["of"], out.get("look")):
        if part and part.get("asset_id"):
            asset = _asset_copy(p, part["asset_id"])
            part["asset_id"] = asset.id if asset is not None else None
    return out


def _card_variant(p: dict[str, Any], spec: Any, facts: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """Angaben und Herkunft einer neuen Karte aus einer vorhandenen (seit 1.10.0, card_variant.py). Dieselbe Figur behält LoRAs
    und Stimme, eine passende neue bekommt sie nicht. Die Bilder der Vorlagen gehören danach zu diesem Projekt."""
    if not isinstance(spec, dict) or not spec.get("of"):
        raise StudioError(t("variant braucht of: die Karte, aus der die neue entsteht.", "variant needs of: the card the new one is made from."))

    def source(ref: Any) -> tuple[dict[str, Any], dict[str, Any]]:
        return _card_source(p, ref if isinstance(ref, dict) else {"project": p["id"], "id": ref})

    q, base = source(spec["of"])
    other, look = source(spec["look"]) if spec.get("look") else (None, None)
    kind, mode = base.get("kind") or "person", str(spec.get("mode") or "same")
    try:
        # Unbekanntes fällt hier auf; None (entfernen) kennt clean() nicht
        keep = {k: v for k, v in facts.items() if v is not None} if isinstance(facts, dict) else facts or {}
        given = {**card_facts.clean(kind, keep), **{k: None for k, v in (facts.items() if isinstance(facts, dict) else ()) if v in (None, "")}}
    except ValueError as exc:
        raise StudioError(t(f"Angabe {exc.args[0]}: möglich sind {exc.args[1]}.", f"Detail {exc.args[0]}: possible are {exc.args[1]}.")) from exc
    try:
        fields, record = card_variant.plan(base, mode, spec.get("change"), given, look, _card_drawn(q, base),
                                           _card_drawn(other, look) if look is not None else False)
        card_variant.check({"kind": kind, **fields, "variant": record}, fields["description"])
    except card_variant.VariantError as exc:
        raise StudioError(str(exc)) from exc
    for part, home in ((record["of"], q), (record["look"], other)):
        if part and part["asset_id"] and home is not p:
            copied = _asset_copy(p, part["asset_id"])
            if copied is None:
                raise StudioError(t(f"Das Bild von „{part['name']}“ gibt es nicht mehr.", f"The picture of “{part['name']}” no longer exists."))
            part["asset_id"] = copied.id
    details = _card_details(p, q, base)
    settings = dict(details.get("settings") or {})
    if record["of"]["asset_id"] and settings.get("model_id") and not _takes_references(registry.get_entry(settings["model_id"])):
        settings.pop("model_id")  # das Modell ihrer LoRA nimmt keine Bilder
    out = {k: details[k] for k in ("kind", "style_id", "style") if details.get(k)}
    out |= {**({"settings": settings} if settings else {}), **fields}
    if mode == "same":
        out |= {"loras": details["loras"], "language": base.get("language") or "auto",
                **({k: base.get(k) for k in VOICE_KEYS} if q is p else _card_voice(p, q, base))}
        if q is p:  # Requisiten der Figur; ihre Fotos zeigen noch die alte Kleidung
            props = {i["asset_id"] for x in p.get("characters") or [] if x["id"] != base["id"] for i in x.get("images") or []}
            out["refs"] = [x for x in base.get("refs") or [] if x in props]
        stem = cast.spoken(base.get("name") or "") or t("Figur", "Character")
        names = {c.get("name") for c in p.get("characters") or []}
        out["name"] = next(n for i in range(2, 1000) if (n := f"{stem} ({i})") not in names)
    else:
        word = {"person": t("Figur", "Character"), "vehicle": t("Fahrzeug", "Vehicle"), "prop": t("Requisit", "Prop"), "group": t("Gruppe", "Group")}[kind]
        out["name"] = f"{word} {sum(1 for c in p.get('characters') or [] if (c.get('kind') or 'person') == kind) + 1}"
    return out, record


def _lora_card(model_id: str) -> tuple[dict[str, Any], tuple[Path, str] | None]:
    """Angaben einer Karte aus einer LoRA (seit 1.9.15; Nutzer 22.12.2026: „ein character soll auch als lora eingebunden
    werden können“, „bei einer szene auch“): Name, LoRA mit ihrer Stärke, bei hier trainierten dazu die Beschreibung
    (ohne sie kamen die Ohren rosa statt blau) und das Bild, das der Nutzer beim Training behalten hat."""
    from . import lora_train  # erst hier: zieht den Trainer und jobs nach
    entry = registry.get_entry(model_id)
    if entry is None or entry.get("kind") != "lora":
        raise StudioError(t(f"Unbekannte LoRA: {model_id}", f"Unknown LoRA: {model_id}"))
    known = lora_train.character_of(entry)
    name = re.sub(r"\s*\([^()]*\)\s*$", "", str(entry.get("name") or "")).strip() or model_id
    strength = float(registry.features_for(entry).get("strength") or 0.8)
    fields = {"name": name, "loras": [{"model_id": model_id, "strength": strength}],
              "description": cast.looks_from_training(known["class_word"], known["notes"])}
    return fields, (known["picture"], known["picture_model"]) if known["picture"] else None


def lora_figure(model_id: str) -> dict[str, Any]:
    """Was „+ Figur aus LoRA“ einträgt, vor dem Anlegen (Assistent, seit 1.10.0): Name, Beschreibung, und ob ein Bild aus dem
    Training dazukommt."""
    fields, picture = _lora_card(model_id)
    return {"model_id": model_id, "name": fields["name"], "description": fields["description"], "picture": picture is not None}


def _training_picture(p: dict[str, Any], c: dict[str, Any], path: Path, model_id: str) -> None:
    """Das Trainingsbild als Hauptbild der Karte, kopiert in den Projektordner. Damit halten auch Modelle mit
    Referenzbildern (FLUX 3) die Figur, etwa zusammen mit Karten ohne LoRA."""
    name = f"{project_folder(p)}/{db.new_id('upl')}{path.suffix.lower() or '.png'}"
    try:
        shutil.copyfile(path, config.ASSET_DIR / name)
    except OSError:
        return  # ohne Bild bleibt die Karte eine reine LoRA-Figur
    asset = db.create_asset(kind="upload", filename=name, prompt=c["name"], model_id=model_id,
                            meta={"original_name": path.name, "from_training": True})
    c["images"] = [{**_cast_record("main", asset, "", {"from_training": True}), "chosen": True}]


@command("character.update", "Figur ändern: id + name, loras (ersetzt die Liste), voice, voice_from, voice_asset_id, "
         "voice_text, accent (keep|remove), language; Charakterblätter: kind, facts, description, style_id, style, refs, settings, prompts; variant: null "
         "löst eine Variante von ihrer Vorlage, ihr Hauptbild entsteht dann wie bei jeder Karte")
def _character_update(p: dict[str, Any], a: dict[str, Any]) -> None:
    _character_fields(p, _find(p.get("characters") or [], a.get("id", ""), t("Figur", "character")), a)


@command("character.delete", "Figur löschen: id. Es ist dieselbe Karte im Studio und unter Generieren, sie verschwindet an beiden "
         "Stellen und aus den Szenen, die sie nutzen; Kopien in anderen Projekten bleiben. Einen Tag lang (seit 1.11.0) steht sie im "
         "Verlauf und kommt mit character.restore zurück")
def _character_delete(p: dict[str, Any], a: dict[str, Any]) -> None:
    c = _find(p.get("characters") or [], a.get("id", ""), t("Figur", "character"))
    card_trash.put(_dir(), p, c)
    p["characters"].remove(c)
    for s in p["scenes"]:
        params = s.get("params") or {}
        if params.get("character") == c["id"]:
            params["character"] = None
        if c["id"] in (params.get("characters") or []):
            params["characters"] = [x for x in params["characters"] if x != c["id"]]


@command("character.restore", "Gelöschte Karte zurückholen, bis einen Tag nach dem Löschen (seit 1.11.0): id, samt ihrem Platz in den "
         "Szenen; gibt es ihr Projekt nicht mehr, dessen ID als project (Liste: GET /api/studio/cards/deleted)")
def _character_restore(p: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    cid = str(a.get("id") or "")
    r = card_trash.get(_dir(), str(a.get("project") or p["id"]), cid)
    if r is None:
        raise NotFound(t("Diese Karte lässt sich nicht mehr wiederherstellen: Das geht nur einen Tag lang.",
                         "This card can no longer be restored: that works for one day only."))
    chars = p.setdefault("characters", [])
    if any(c["id"] == cid for c in chars):  # schon zurück, etwa mit Rückgängig
        return {"id": cid, "scenes": 0}
    if r["project"] != p["id"]:
        card_trash.move(_dir(), r, p)
    c, scenes = r["card"], {s["id"]: s for s in p["scenes"]}
    c["images"] = [i for i in c.get("images") or [] if _asset_ok(i["asset_id"])]
    for i in c["images"]:  # fehlt das gewählte Bild einer Ansicht inzwischen, gilt ein anderes
        _choose_cast(c["images"], i, only_if_none=True)
    c["refs"] = [x for x in c.get("refs") or [] if _asset_ok(x)]
    if c.get("voice_from") and c["voice_from"] not in scenes:
        c["voice_from"] = None
    if c.get("voice_asset_id") and not _asset_ok(c["voice_asset_id"]):
        c["voice_asset_id"], c["voice_text"] = None, ""
    chars.insert(min(int(r.get("index") or 0), len(chars)), c)
    back = 0
    for place in r.get("scenes") or []:
        s = scenes.get(place["id"])
        if s is None:
            continue
        params = s.setdefault("params", {})
        seen = [x for x in params.get("characters") or [] if x != cid]
        if place.get("at") is not None:
            params["characters"] = [*seen[:place["at"]], cid, *seen[place["at"]:]]
        if place.get("speaks") and not params.get("character"):  # inzwischen kann jemand anders sprechen
            params["character"] = cid
        back += 1
    return {"id": cid, "scenes": back}


def deleted_cards() -> list[dict[str, Any]]:
    """Gelöschte Karten für den Verlauf (seit 1.11.0), das zuletzt Gelöschte zuerst: Name, Bild, Projekt und bis wann sie sich
    wiederherstellen lassen. pictures zählt die für sie erzeugten Bilder."""
    home, out = {p["id"]: p for p in _all_projects()}, []
    for r in card_trash.rows(_dir()):
        p, c = home.get(r["project"]), r["card"]
        if p is not None and any(x["id"] == c["id"] for x in p.get("characters") or []):
            continue
        img = _chosen_cast(c, "main") or next((i for i in c.get("images") or [] if i.get("chosen")), None)
        asset = db.get_asset(img["asset_id"]) if img else None
        out.append({"project": r["project"], "id": c["id"], "name": c.get("name") or "", "kind": c.get("kind") or "person",
                    "project_name": p["name"] if p else r.get("project_name") or "", "project_exists": p is not None,
                    "folder": (p or r).get("folder") or "", "asset_id": asset.id if asset else None, "url": asset.url if asset else None,
                    "pictures": len(_made_pictures(c)), "scenes": len(r.get("scenes") or []),
                    "deleted_at": r["deleted_at"], "expires_at": r["expires_at"]})
    return out


def _made_pictures(c: dict[str, Any]) -> list[Any]:
    """Vorhandene Bilder, die für diese Karte erzeugt wurden (nicht von Hand übernommene oder hochgeladene)"""
    found = (db.get_asset(i["asset_id"]) for i in c.get("images") or [] if i.get("job_id"))
    return [a for a in found if a is not None]


def delete_card_forever(pid: str, cid: str, pictures: bool = False) -> dict[str, Any]:
    """Eine gelöschte Karte endgültig löschen; pictures: auch die für sie erzeugten Bilder, soweit sie nichts anderes nutzt."""
    r = card_trash.get(_dir(), pid, cid)
    if r is None:
        raise NotFound(t("Diese Karte gibt es nicht mehr.", "This card no longer exists."))
    with _lock:
        path = _path(pid)
        p = _read_project(path) if path.exists() else None
        if p is not None and any(c["id"] == cid for c in p.get("characters") or []):
            raise StudioError(t("Die Karte ist wieder im Projekt; dort löschen.", "The card is back in its project; delete it there."))
        card_trash.drop(_dir(), pid, cid)
    gone = freed = kept = 0
    if pictures:
        keep = used_asset_ids(trash=True) | db.needed_by_jobs()
        for asset in _made_pictures(r["card"]):
            if asset.id in keep:
                kept += 1
                continue
            ok, size = db.delete_asset(asset.id)
            gone, freed = gone + int(ok), freed + size
            if asset.job_id and not db.assets_for_job(asset.job_id):  # sonst bliebe ein leerer Eintrag im Verlauf
                db.delete_job(asset.job_id)
    return {"ok": True, "pictures": gone, "kept": kept, "freed_mb": round(freed / 1024 / 1024, 2)}


@command("character.image", "Bild einer Karte (Charakterblätter, seit 1.9.0): id (Karte) + image_id und chosen=true "
         "(für seine Ansicht wählen) oder delete=true (aus der Karte nehmen, die Datei bleibt im Projektordner); "
         "image_id darf auch die Asset-ID des Bilds sein; oder id + asset_id + role: ein vorhandenes Bild als Ansicht übernehmen")
def _character_image(p: dict[str, Any], a: dict[str, Any]) -> dict[str, str] | None:
    c = _find(p.get("characters") or [], a.get("id", ""), t("Karte", "card"))
    images = c.setdefault("images", [])
    if a.get("asset_id"):
        role = str(a.get("role") or "main")
        have = next((i for i in images if i.get("asset_id") == a["asset_id"] and i["role"] == role), None)
        if have is not None:                    # liegt schon als diese Ansicht in der Karte: nicht doppelt aufnehmen
            if a.get("chosen", True):
                _choose_cast(images, have)
            return {"image_id": have["id"]}
        if role != "sheet" and cast.role_info(c.get("kind") or "person", role) is None:
            raise StudioError(t(f"Ansicht {role} gibt es bei dieser Art nicht.", f"No view {role} for this kind."))
        asset = db.get_asset(str(a["asset_id"]))
        if asset is None or comfy.kind_for(config.ASSET_DIR / asset.filename) != "image":
            raise StudioError(t("Nur Bilder lassen sich als Ansicht übernehmen.", "Only images can become a view."))
        rec = _cast_record(role, asset, asset.prompt or "", {"added": True})
        images.append(rec)
        _choose_cast(images, rec, only_if_none=True)
        return {"image_id": rec["id"]}
    # Agenten kennen die Bilder an der Asset-ID: So nennen sie cast_generate und das Auswahlfenster (27.12.2026: „Unknown image: ast_…“,
    # und die Karte behielt das falsche Bild)
    wanted = a.get("image_id", "")
    img = next((i for i in reversed(images) if wanted and i.get("asset_id") == wanted), None) or _find(images, wanted, t("Bild", "image"))
    if a.get("delete"):
        images.remove(img)
        if img.get("chosen"):
            rest = [i for i in images if i["role"] == img["role"]]
            if rest:
                rest[-1]["chosen"] = True
        return None
    if a.get("chosen"):
        _choose_cast(images, img)
    return None


def _voice_settings(p: dict[str, Any], s: dict[str, Any]) -> dict[str, Any]:
    """Stimme einer Sprecher-Szene: die ihrer Figur (params.character), sonst ihre eigenen Angaben. Ist die Szene
    selbst die Vorlage der Figur (voice_from), spricht sie nach deren übrigen Angaben."""
    params = s.get("params") or {}
    c = characters(p).get(params.get("character") or "")
    if c is None:
        return {k: params.get(k) for k in VOICE_KEYS}
    out = {k: c.get(k) for k in VOICE_KEYS}
    if out.get("voice_from") == s["id"]:
        out["voice_from"] = None
    return out


# So viele LoRAs nimmt ein Auftrag (schemas.GenerateImageRequest/GenerateVideoRequest.loras)
MAX_LORAS = 8


def _lora_usable(model_id: str, entry: dict[str, Any]) -> dict[str, Any] | None:
    """Der Katalogeintrag einer LoRA, wenn sie geladen ist und zum Modell `entry` passt."""
    lora = registry.get_entry(model_id)
    return lora if lora is not None and registry.is_installed(lora) and lora_fits(lora, entry) else None


def _card_loras(c: dict[str, Any], entry: dict[str, Any] | None, off: set[str] | tuple[str, ...] = ()) -> list[
        tuple[dict[str, Any], str]]:
    """LoRAs einer Karte, die geladen sind und zum Modell passen, je mit ihrem Trigger-Wort; off: in dieser Szene
    abgeschaltet (params.loras_off)."""
    out = []
    for ref in c.get("loras") or []:
        lora = _lora_usable(ref["model_id"], entry) if entry is not None and ref["model_id"] not in off else None
        if lora is not None:
            out.append((ref, str(lora.get("trigger") or "").strip()))
    return out


def _takes_references(entry: dict[str, Any] | None) -> int:
    """Wie viele Referenzbilder ein Bildmodell als Vorlage nimmt; Krea 2 nimmt sie nur als Stil, das zählt nicht."""
    feats = registry.features_for(entry) if entry else {}
    return 0 if feats.get("reference_kind") == "style" else int(feats.get("references") or 0)


def _cards_held(cards: list[dict[str, Any]], entry: dict[str, Any] | None, off: set[str] | tuple[str, ...] = (),
                pictures: bool = True) -> list[dict[str, Any]]:
    """Karten, deren Aussehen dieses Modell zusammen in einem Bild hält: über ihre Bilder beliebig viele, über LoRAs nur
    die mit derselben LoRA (die größte Gruppe, bei Gleichstand die erste). Figuren aus zwei verschiedenen LoRAs vermischten sich (22.12.2026,
    Qwen-Image-2512: In beiden Testbildern bekam die zweite Zähne und Brauen der ersten; FLUX 3 hielt beide nach den
    Bildern der Karten auseinander und brauchte 100 statt 465 s)."""
    shown = [bool(pictures and c.get("images") and _takes_references(entry)) for c in cards]
    ids = [set() if by_pic else {ref["model_id"] for ref, _ in _card_loras(c, entry, off)} for c, by_pic in zip(cards, shown)]
    group = max(ids, key=lambda g: sum(1 for x in ids if x and x <= g), default=set())
    return [c for c, by_pic, own in zip(cards, shown, ids) if by_pic or (own and own <= group)]


def _character_look(p: dict[str, Any], s: dict[str, Any], model_id: str | None, params: dict[str, Any],
                    start: bool = False) -> tuple[list[dict[str, Any]], str]:
    """LoRAs und Prompt einer Bild- oder Videoszene: erst ihre eigenen (params.loras), dann das Aussehen des Projekts
    (settings.loras, seit 1.9.15; Nutzer 22.12.2026: „in den clips default“), dann die ihrer Figuren
    (params.characters). Von Projekt und Figuren gelten nur geladene, die zum Modell passen; ihre Trigger-Wörter kommen
    vorn in den Prompt, wenn er sie noch nicht enthält. Was die Szene in params.loras_off nennt, fällt weg.
    `start`: für das Startbild einer Videoszene; ihre eigenen LoRAs gehören zum Videomodell und gehen nur mit, wenn sie
    auch zum Bildmodell passen (bis 1.9.14 brach „Startbild erzeugen“ dann mit „passt nicht zu …“ ab)."""
    out = [dict(x) for x in params.get("loras") or []]
    prompt = s["prompt"]
    entry = registry.get_entry(model_id) if model_id else None
    if entry is None:
        return ([] if start else out), prompt
    if start:
        out = [x for x in out if _lora_usable(str(x.get("model_id") or ""), entry)]
    triggers: list[str] = []
    chars = characters(p)
    off = set(params.get("loras_off") or [])
    refs = [r for r in p["settings"].get("loras") or [] if r["model_id"] not in off]
    for cid in params.get("characters") or []:
        refs += [r for r in (chars.get(cid) or {}).get("loras") or [] if r["model_id"] not in off]
    for ref in refs:
        lora = _lora_usable(ref["model_id"], entry)
        if lora is None or any(x.get("model_id") == ref["model_id"] for x in out):
            continue
        out.append({"model_id": ref["model_id"], "strength": float(ref.get("strength", 0.8))})
        trigger = str(lora.get("trigger") or "").strip()
        if trigger and trigger.lower() not in prompt.lower() and trigger not in triggers:
            triggers.append(trigger)
    if len(out) > MAX_LORAS:
        raise StudioError(t(f"{len(out)} LoRAs in dieser Szene (eigene, Projekt und Figuren zusammen); möglich sind "
                            f"{MAX_LORAS}. In der Szene welche abschalten.",
                            f"{len(out)} LoRAs in this scene (its own, the project's and the characters'); the limit "
                            f"is {MAX_LORAS}. Switch some off in the scene."))
    if triggers:
        prompt = f"{', '.join(triggers)}, {prompt}"
    return out, prompt


def _spoken_in_video(p: dict[str, Any]) -> set[str]:
    """Sprecher-Szenen, deren Take eine Videoszene als Ton nimmt (params.audio_from): Der Satz klingt dann schon im
    Video; Übernehmen legt ihn nicht noch einmal auf die Spur „Stimme“."""
    voice = {s["id"] for s in p["scenes"] if s["lane"] == "voice"}
    return {src for s in p["scenes"] if _speaks(s) and (src := (s.get("params") or {}).get("audio_from")) in voice}


# ---------------------------------------------------------------------------------------- Szenen

SCENE_FIELDS = ("title", "prompt", "kind", "model_id", "lane", "chain_from", "lyrics")


@command("batch", "Mehrere Befehle als ein Schritt (ein Rückgängig), etwa beim Einfügen mehrerer Clips: commands "
         "[{command, params}]; scheitert einer, bleibt alles beim Alten")
def _batch(p: dict[str, Any], a: dict[str, Any]) -> dict[str, list[Any]]:
    results = []
    for item in _rows(a, "commands"):
        name = str(item.get("command", ""))
        if name == "batch" or name not in COMMANDS:
            raise StudioError(t(f"Unbekannter Befehl im Stapel: {name}", f"Unknown command in the batch: {name}"))
        results.append(_run_command(p, name, item.get("params")))
    return {"results": results}


# Vorwahl für Szenen, die der Nutzer von Hand anlegt (seit 0.5.30; Nutzer 21.11.2026: „auch logik für den user im
# studio, wenn er manuell szenen erstellt“): je Bahn der Zweck in catalog.PREFERRED, nach dessen Rangfolge auch der
# Assistent wählt. Ist weder ein hier empfohlenes Modell noch die beste Familie geladen, bleibt es beim aktiven.
BEST_PURPOSE = {("video", "video"): "video", ("voice", "audio"): "speech", ("music", "audio"): "music",
                ("sfx", "audio"): "sfx"}


def _best_model(lane: str, kind: str) -> str | None:
    """Die für diese Karte empfohlene geladene Fassung der besten Familie der Bahn (NVFP4 auf RTX 50, sonst INT8 …, auf
    Vulkan-Karten die GGUF-Fassung)."""
    purpose = BEST_PURPOSE.get((lane, kind))
    best = registry.best_model(purpose) if purpose else None
    if best is None or not (best.recommended or best.family == catalog.PREFERRED[purpose][0]):
        return None
    return best.id


def _model_slot(lane: str, kind: str) -> str:
    """Wofür ein Modell gilt: Video und Standbild der Bildbahn getrennt, sonst die Bahn (Musik, Geräusche, Sprecher)."""
    return kind if lane == "video" else lane


@command("scene.add", "Szene anlegen: lane (video|voice|music|sfx), prompt, title, kind (video|image|audio), "
         "model_id (ohne Angabe die beste geladene Fassung der Bahn: LTX-2.5, Qwen3-TTS, Stable Audio 3, Stable Audio "
         "Open; sonst das aktive Modell), start/start_s (sonst hinten an der Bahn), duration/duration_s (Vorgabe 5 s, in "
         "einer Lücke bis zur nächsten Szene, "
         "Musik so lang wie der Film, mindestens 10 s, Geräusche 4 s), params; takes und take übernehmen vorhandenes "
         "Material (Einfügen einer kopierten Szene). Bahn voice: prompt ist der gesprochene Text, params voice "
         "(Beschreibung der Stimme), voice_from (Szenen-ID: gleiche Stimme wie deren Take), voice_asset_id und "
         "voice_text (Stimme aus einer Aufnahme), accent (keep|remove: ihren Akzent behalten oder entfernen, seit 1.10.1), "
         "language (auto|de|en|...), seed; die Länge folgt dem Take")
def _scene_add(p: dict[str, Any], a: dict[str, Any]) -> dict[str, str]:
    def voice_length(start: int) -> int:
        """Sprechersatz ohne Länge (seit 1.9.16): bis zum Ende der Videoszene über ihm, sonst 5 s, nie in den nächsten
        Satz hinein. Die Oberfläche nahm bis dahin 10 s und versperrte damit die Bahn für die Sätze der nächsten Szenen;
        nach dem Erzeugen ist der Satz so lang wie sein Take."""
        over = next((s for s in p["scenes"] if s["lane"] == "video" and s["start"] <= start < s["start"] + s["duration"]), None)
        length = over["start"] + over["duration"] - start if over else ticks(5)
        after = [s["start"] - start for s in p["scenes"] if s["lane"] == "voice" and s["start"] > start]
        return max(ticks(1), min([length, *after]))

    def video_length(start: int) -> int:
        """Videoszene ohne Länge: 5 s, in einer Lücke nur bis zur nächsten Szene (seit 1.10.1). Mit festen 5 s lag eine
        dazwischen geschobene Szene über der folgenden."""
        after = [s["start"] - start for s in p["scenes"] if s["lane"] == "video" and s["start"] > start]
        return max(ticks(1), min([ticks(5), *after]))

    lane = a.get("lane", "video")
    if lane not in LANES:
        raise StudioError(t(f"Bahn {lane} gibt es nicht ({', '.join(LANES)}).", f"No lane {lane} ({', '.join(LANES)})."))
    start = _time(a, "start", _lane_end(p, lane))
    # Musik bis zum Ende des Films ab ihrem Start (vorher Filmlänge ab dem Start: zu lang, Export endete schwarz)
    default = {"music": max(ticks(10), composition_duration(p) - max(0, start)), "sfx": ticks(4),
               "voice": voice_length(max(0, start))}.get(lane) or video_length(max(0, start))
    duration = _time(a, "duration", default)
    if duration <= 0:
        raise StudioError(t("Die Dauer muss größer als 0 sein.", "The duration must be greater than 0."))
    kind = a.get("kind") or ("video" if lane == "video" else "audio")
    if kind not in ("video", "image", "audio"):
        raise StudioError(t("kind ist video, image oder audio.", "kind is video, image or audio."))
    takes = [str(x) for x in a.get("takes") or []]  # beim Einfügen einer kopierten Szene
    for asset_id in takes:
        _media(p, asset_id)
    take = a.get("take") if a.get("take") in takes else (takes[-1] if takes else None)
    # Ohne Angabe (von Hand angelegt): das beste geladene Modell der Bahn wie im Assistenten; eine eingefügte Szene und
    # der Assistent nennen model_id selbst (auch null = aktives Modell)
    model_id = a["model_id"] if "model_id" in a else _best_model(lane, kind)
    scene = {"id": db.new_id("sc"), "lane": lane, "start": max(0, start), "duration": duration,
             **{key: scene_values.text(a.get(key), key) for key in ("title", "prompt", "lyrics")}, "kind": kind,
             "model_id": scene_values.field("model_id", model_id), "params": scene_values.params(a.get("params")),
             "chain_from": scene_values.field("chain_from", a.get("chain_from")), "takes": takes, "take": take, "jobs": [],
             "error": None}
    _voice_here(p, scene["params"], a.get("params"))
    _measure_sound(p, scene)
    p["scenes"].append(scene)
    p["scenes"].sort(key=lambda s: (LANES.index(s["lane"]), s["start"]))
    return {"id": scene["id"]}


@command("scene.paste", "Kopierte Szenen einfügen: items [{id, lane, kind, title, prompt, model_id, lyrics, params, start, "
         "duration, takes, take, chain_from}], links [{id, chain_from|audio_from|voice_from}] und clips [{id, scene_id}] für "
         "Verweise anderer Szenen und Clips auf ausgeschnittene. Verweise zwischen den Szenen folgen den neuen IDs; was es "
         "in diesem Projekt nicht gibt (Szene, Figur), fällt weg. Eine ausgeschnittene Szene behält ihre ID")
def _scene_paste(p: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    here = {s["id"] for s in p["scenes"]}
    cards = {c["id"] for c in p.get("characters") or []}
    new_id: dict[str, str] = {}
    made: list[dict[str, Any]] = []
    for item in _rows(a, "items"):
        added = _find(p["scenes"], _scene_add(p, item)["id"], t("Szene", "scene"))
        old = str(item.get("id") or "")
        if old and old not in here and old not in new_id.values():  # ausgeschnitten: die Szene kommt zurück
            added["id"] = old
        new_id[old] = added["id"]
        made.append(added)
    ids = {s["id"] for s in p["scenes"]}

    def target(ref: Any) -> str | None:
        ref = new_id.get(str(ref), str(ref)) if ref else None
        return ref if ref in ids else None

    for s in made:
        s["chain_from"] = target(s.get("chain_from"))
        prm = s["params"]
        for key in ("audio_from", "voice_from", "audio_from_kept"):
            if prm.get(key):
                prm[key] = target(prm[key])
        if (prm.get("way_kept") or {}).get("chain_from"):
            prm["way_kept"] = {**prm["way_kept"], "chain_from": target(prm["way_kept"]["chain_from"])}
        if prm.get("characters"):
            prm["characters"] = [c for c in prm["characters"] if c in cards]
        if prm.get("character") and prm["character"] not in cards:
            prm["character"] = None
    for link in _rows(a, "links"):
        s = next((x for x in p["scenes"] if x["id"] == link.get("id")), None)
        if s is None:
            continue
        if link.get("chain_from") and not s.get("chain_from"):
            s["chain_from"] = target(link["chain_from"])
        for key in ("audio_from", "voice_from"):
            if link.get(key) and not s["params"].get(key):
                s["params"][key] = target(link[key])
    for c in _rows(a, "clips"):
        clip = next((x for x in p["clips"] if x["id"] == c.get("id")), None)
        if clip is not None and not clip.get("scene_id"):
            clip["scene_id"] = target(c.get("scene_id"))
    return {"ids": [s["id"] for s in made]}


@command("scene.update", "Felder ändern: id und title, prompt, kind, model_id, lane, chain_from, params "
         "(wird zusammengeführt, z. B. image_asset_id, reference_asset_ids, end_image_asset_id, loop, guide_asset_id "
         "[Layout-Video, LTX-2.5], audio_prompt [Kandinsky 6], quality [standard|dfr], temporal_upscale [48 fps, nur dfr], "
         "fast_decode [LTX-2.5: Faltungs-VAE, schneller, etwas kontrastreicher], "
         "own_kernels [false: ohne die eigenen Rechenkerne (Triton), gleich genau, langsamer], "
         "motion_speed [Zeitlupe], loras [{model_id, strength}], loras_off [LoRAs des Projekts oder einer Figur, die hier "
         "nicht gelten; eine Figur mit LoRA und Bildern kommt dann aus ihren Bildern], "
         "seed, characters [Figuren-IDs im Bild], audio_from "
         "[Sprecher-Szene, deren Take der Ton eines Videos wird], song_sync [true: LTX-2.5 bekommt den Song an der Stelle "
         "der Szene samt Vorlauf als Ton, Lippen, Hände und Bewegung folgen ihm (wer singt, Mund sichtbar); \"backing\": "
         "derselbe Ausschnitt ohne Gesang (Band, Action: Schläge im Takt, keine fremden Münder singen mit; vorher "
         "Gesang trennen); Song als Audioclip auf einer Tonspur, seit 1.9.3], chain_keep [{take, source}: „So lassen“ für eine "
         "veraltete Anschluss-Szene, siehe stale], seam_keep [Take-ID: „So lassen“ für einen springenden Übergang, siehe seam]; "
         "Bahn voice: character [Figur, deren Stimme spricht], "
         "voice, voice_from, voice_asset_id, voice_text, accent, language), start/start_s, duration/duration_s")
def _scene_update(p: dict[str, Any], a: dict[str, Any]) -> None:
    s = _find(p["scenes"], a.get("id", ""), t("Szene", "scene"))
    before = (s["lane"], s["kind"])
    model_before = s.get("model_id")
    for key in SCENE_FIELDS:
        if key in a:
            s[key] = scene_values.field(key, a[key])
    if s["lane"] == "video" and model_before and s.get("model_id") and s["model_id"] != model_before:
        # Größe und Qualität schreibt nur „⇧ Final“ bzw. die Wahl des vorigen Modells: Ein anderes Modell rechnet in seinem
        # eigenen Format (bis 1.9.15 rechnete Wan danach 1920 × 1088, und LTX-2.5 lehnte „Bestes Bild“ ab)
        old, new = (registry.get_entry(str(x)) or {} for x in (model_before, s["model_id"]))
        if old.get("family") != new.get("family"):
            for key in ("width", "height"):
                s["params"].pop(key, None)
            if s["params"].get("quality") in ("refine", "dfr"):
                s["params"].pop("quality")
    if s["lane"] not in LANES:
        raise StudioError(t(f"Bahn {s['lane']} gibt es nicht.", f"No lane {s['lane']}."))
    if s["lane"] != before[0] and "kind" not in a:
        # Nur die Bahn genannt (seit 1.9.16): Die Art folgt ihr; zurück auf der Videobahn gilt wieder Standbild oder Video
        if before[0] == "video":
            s["params"]["kind_kept"] = before[1]
        s["kind"] = (s["params"].pop("kind_kept", None) or "video") if s["lane"] == "video" else "audio"
    if (s["lane"], s["kind"]) != before and "model_id" not in a:
        # Art oder Bahn gewechselt (Video → Standbild, Musik → Geräusch): Das vorgewählte Modell passt nicht mehr (ein
        # Bildauftrag mit LTX-2.5 scheiterte). Seit 1.9.15 merkt sich die Szene das Modell je Art: Wer zurückwechselt,
        # bekommt seine Wahl wieder; sonst wie beim Anlegen das beste der neuen Art, sonst das aktive
        kept = dict(s["params"].get("model_kept") or {})
        if s.get("model_id"):
            kept[_model_slot(*before)] = s["model_id"]
        back = kept.pop(_model_slot(s["lane"], s["kind"]), None)
        entry = registry.get_entry(str(back)) if back else None
        s["model_id"] = (back if entry is not None and registry.is_installed(entry)
                         else _best_model(s["lane"], s["kind"]))
        s["params"]["model_kept"] = kept or None
    if s["lane"] == before[0] == "video" and s["kind"] != before[1]:
        _take_of_kind(s, before[1])
    s["params"].update(scene_values.params(a.get("params")))
    _voice_here(p, s["params"], a.get("params"))
    _measure_sound(p, s)
    start = _time(a, "start")
    if start is not None:
        s["start"] = max(0, start)
    duration = _time(a, "duration")
    if duration is not None:
        if duration <= 0:
            raise StudioError(t("Die Dauer muss größer als 0 sein.", "The duration must be greater than 0."))
        if duration != s["duration"]:
            _remember_laid(p, s)
        s["duration"] = duration
    p["scenes"].sort(key=lambda x: (LANES.index(x["lane"]), x["start"]))


def _remember_laid(p: dict[str, Any], s: dict[str, Any]) -> None:
    """Vor einer neuen Länge der Szene (seit 1.12.4): Liegt ihr Clip noch so, wie Übernehmen ihn gelegt hat, merkt er sich
    seinen Schnitt (clip.laid = [in, out], _untouched). Eine Musik, die länger ist als ihre Szene, galt sonst nach dem Ziehen
    als „von dir geschnitten“: Die neue, längere endete im Schnitt dort, wo die alte geendet hatte."""
    linked = [c for c in p["clips"] if c.get("scene_id") == s["id"]]
    if not _follows_take(s) or len(linked) != 1:
        return
    c = linked[0]
    with contextlib.suppress(StudioError):
        # in einer Kopie: _conform_targets rückt Ton-Szenen an ihre Audio-Marker
        if _untouched(p, s, _conform_targets(copy.deepcopy(p))[s["id"]][0], c):
            c["laid"] = [c["in"], c["out"]]
        else:
            c.pop("laid", None)


def _take_of_kind(s: dict[str, Any], old_kind: str) -> None:
    """Video → Standbild oder zurück (seit 1.9.16): Gewählt ist danach ein Take der neuen Art, der dort zuletzt gewählte,
    sonst der jüngste, sonst keiner. Vorher galt das Video nach dem Wechsel als fertiges Standbild: „Bild fertig“, der große
    Knopf bot kein neues Bild an, und „Übernehmen“ legte wieder das Video in den Schnitt."""
    kept = dict(s["params"].get("take_kept") or {})
    if s.get("take"):
        kept[old_kind] = s["take"]
    want = kept.pop(s["kind"], None)
    fits = [x for x in s.get("takes") or [] if db.is_video(db.get_asset(x)) == (s["kind"] == "video")]
    s["take"] = want if want in fits else fits[-1] if fits else None
    s["params"]["take_kept"] = kept or None


@command("scene.delete", "Szene löschen: id; verbundene Clips im Schnitt bleiben, verlieren nur die Verbindung")
def _scene_delete(p: dict[str, Any], a: dict[str, Any]) -> None:
    s = _find(p["scenes"], a.get("id", ""), t("Szene", "scene"))
    p["scenes"].remove(s)
    for c in p["clips"]:
        if c.get("scene_id") == s["id"]:
            c["scene_id"] = None
    for other in p["scenes"]:
        if other.get("chain_from") == s["id"]:
            other["chain_from"] = None
        if other.get("waiting_for") == s["id"]:
            other.pop("waiting_for")  # der wartende Task sieht das und endet
        if (other.get("params") or {}).get("audio_from") == s["id"]:
            other["params"]["audio_from"] = None
        if (other.get("params") or {}).get("voice_from") == s["id"]:
            other["params"]["voice_from"] = None  # sonst „Unbekannte Szene“ beim Erzeugen
        if (other.get("params") or {}).get("audio_from_kept") == s["id"]:  # gemerkt, solange der Song führt
            other["params"].pop("audio_from_kept")
    for c in p.get("characters") or []:
        if c.get("voice_from") == s["id"]:
            c["voice_from"] = None  # die Figur behält ihre übrigen Angaben zur Stimme


@command("scene.take", "Take wählen oder hinzufügen: id, asset_id (ein Asset aus dem Verlauf wird zum Take)")
def _scene_take(p: dict[str, Any], a: dict[str, Any]) -> None:
    s = _find(p["scenes"], a.get("id", ""), t("Szene", "scene"))
    asset_id = a.get("asset_id", "")
    _media(p, asset_id)  # prueft, dass es das Asset gibt und es lesbar ist
    # Fertige Aufträge der Szene erst einsammeln (ohne ihren Take zu wählen): sonst setzte der nächste Abgleich den
    # neuesten Take und überschrieb diese Wahl
    _collect_jobs(p, s, choose=False)
    if asset_id not in s["takes"]:
        s["takes"].append(asset_id)
    s["take"] = asset_id
    s["error"] = None
    s.pop("cancelled", None)
    _fit_voice(p, s)
    _start_from_take(s, asset_id)


def _start_from_take(s: dict[str, Any], asset_id: str) -> None:
    """Das Startbild der Szene folgt dem gewählten Take (seit 1.9.5): Entstand er aus einem anderen Startbild (Bild
    nachgebessert, Take von außen übernommen), zeigte die Szene sonst ein veraltetes Bild; im Musikvideo bei 34 von 43
    Szenen noch das alte Gitter, während die Takes aus den gitterfreien Fassungen stammten."""
    if s.get("lane") != "video":
        return
    asset = db.get_asset(asset_id)
    base = (asset.meta or {}).get("image_asset_id") if asset is not None else None
    if base and db.get_asset(base) is not None:
        prm = s.setdefault("params", {})
        if prm.get("way") == "text":  # die Szene ist auf „Nur Text“ gestellt: nur für das Zurückwechseln merken
            prm["way_kept"] = {**(prm.get("way_kept") or {}), "image_asset_id": base}
        else:
            prm["image_asset_id"] = base


def _fit_voice(p: dict[str, Any], s: dict[str, Any]) -> None:
    """Eine Sprecher-Szene ist so lang wie ihr Take (seit 0.5.21): Wie lang ein Satz wird, bestimmt die Stimme, und
    Übernehmen legt Clips in der Länge ihrer Szene; zu kurz geplant, fehlte sonst das Satzende."""
    if s["lane"] != "voice" or not s.get("take"):
        return
    try:
        duration = _media(p, s["take"])["duration"]
    except StudioError:
        return
    if duration:
        s["duration"] = max(frame_ticks(p), int(duration))


# ------------------------------------------------------------------------------------------ Marker

@command("marker.add", "Marker setzen: at/at_s, kind (place|transition|chain|audio|ai|note), name, comment, "
         "duration/duration_s, params (place: scene_id, track; transition: seconds; audio: scene_id)")
def _marker_add(p: dict[str, Any], a: dict[str, Any]) -> dict[str, str]:
    kind = a.get("kind", "note")
    if kind not in MARKER_KINDS:
        raise StudioError(t(f"Markerart {kind} gibt es nicht ({', '.join(MARKER_KINDS)}).",
                            f"No marker kind {kind} ({', '.join(MARKER_KINDS)})."))
    at = _time(a, "at", 0)
    marker = {"id": db.new_id("mk"), "at": max(0, at), "duration": max(0, _time(a, "duration", 0)), "kind": kind,
              **{key: scene_values.text(a.get(key), key, 2000) for key in ("name", "comment")},
              "color": scene_values.text(a.get("color"), "color", 40) or MARKER_COLORS[kind],
              "params": dict(a.get("params") or {}), "done": False}
    p["markers"].append(marker)
    p["markers"].sort(key=lambda m: m["at"])
    _apply_transition_marker(p, marker)
    return {"id": marker["id"]}


@command("marker.update", "Marker ändern: id und at/at_s, duration/duration_s, kind, name, comment, color, params, done")
def _marker_update(p: dict[str, Any], a: dict[str, Any]) -> None:
    m = _find(p["markers"], a.get("id", ""), t("Marker", "marker"))
    for key in ("name", "comment", "color"):
        if key in a:
            m[key] = scene_values.text(a[key], key, 2000)
    if "done" in a:
        m["done"] = bool(a["done"])
    if "kind" in a:
        if a["kind"] not in MARKER_KINDS:
            raise StudioError(t(f"Markerart {a['kind']} gibt es nicht.", f"No marker kind {a['kind']}."))
        m["kind"] = a["kind"]
    if not m.get("color"):  # neue Art ohne eigene Farbe: die Farbe der Art
        m["color"] = MARKER_COLORS[m["kind"]]
    if isinstance(a.get("params"), dict):
        m["params"].update(a["params"])
    at = _time(a, "at")
    if at is not None:
        m["at"] = max(0, at)
    duration = _time(a, "duration")
    if duration is not None:
        m["duration"] = max(0, duration)
    p["markers"].sort(key=lambda x: x["at"])
    if any(k in a for k in ("at", "at_s", "duration", "duration_s", "kind", "params")):
        _apply_transition_marker(p, m)


@command("marker.delete", "Marker löschen: id. Eine Überblendung, die er gesetzt hat, bleibt am Clip")
def _marker_delete(p: dict[str, Any], a: dict[str, Any]) -> None:
    m = _find(p["markers"], a.get("id", ""), t("Marker", "marker"))
    p["markers"].remove(m)
    for c in p["clips"]:
        if (c.get("transition") or {}).get("marker") == m["id"]:
            c["transition"].pop("marker")


def _apply_transition_marker(p: dict[str, Any], m: dict[str, Any]) -> bool:
    """Übergang-Marker wirken sofort (Nutzer 27.10.2026: „Überblendungen wirken sofort, wenn ich sie anlege“): auf
    den Videoclip, der am Marker (± eine halbe Sekunde) beginnt, untere Spur zuerst. Wandert der Marker oder ändert
    er Art oder Dauer, wandert die Überblendung mit; liegt dort noch kein Clip, setzt sie das Übernehmen."""
    for c in p["clips"]:
        if (c.get("transition") or {}).get("marker") == m["id"]:
            c["transition"] = None
    if m["kind"] != "transition":
        return False
    duration = m["duration"] or ticks(float(m["params"].get("seconds", 0.5)))
    kind = m["params"].get("transition") or "dissolve"
    half = ticks(0.5)
    video = [c for c in p["clips"] if _track(p, c["track"])["kind"] == "video"]
    for c in sorted(video, key=lambda c: (_track_number(c["track"]), c["start"])):
        if abs(c["start"] - m["at"]) <= half and c["start"] > 0:
            c["transition"] = {**_transition(p, c, {"kind": kind if kind in TRANSITION_KINDS else "dissolve",
                                                    "duration": duration}), "marker": m["id"]}
            return True
    return False


# ------------------------------------------------------------------------------------------- Schnitt

def _track(p: dict[str, Any], track_id: str) -> dict[str, Any]:
    for tr in p["tracks"]:
        if tr["id"] == track_id:
            return tr
    raise StudioError(t(f"Spur {track_id} gibt es nicht.", f"No track {track_id}."))


def _tracks_of(p: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    return [tr for tr in p["tracks"] if tr["kind"] == kind]


def _track_number(track_id: str) -> int:
    return int(track_id[1:])


def _track_or_highest(p: dict[str, Any], wanted: str | None, kind: str) -> str:
    """Die gewünschte Spur, wenn es sie gibt, sonst die mit der höchsten Nummer dieser Art (A2 entfernt → A1)."""
    ids = [tr["id"] for tr in _tracks_of(p, kind)]
    return wanted if wanted in ids else max(ids, key=_track_number)


def _lane_track_id(p: dict[str, Any], lane: str) -> str | None:
    return next((tr["id"] for tr in p["tracks"] if tr.get("lane") == lane), None)


def _voice_track_id(p: dict[str, Any]) -> str | None:
    return _lane_track_id(p, "voice")


def _lane_track(p: dict[str, Any], lane: str) -> str:
    """Die Tonspur einer Bahn: „Stimme“ für Sprecherzeilen (Nutzer 3.11.2026: „es sollte es in einer neuen audio track
    anlegen mit namen Stimme (wieder entfernbar) weitere takes landen dann auch hier“), seit 0.5.31 ebenso „Klang“.
    Fehlt sie, kommt sie unten als neue Tonspur dazu; wer sie entfernt, bekommt sie beim nächsten Übernehmen wieder.
    Sind schon MAX_TRACKS Tonspuren da, landet der Take wie früher auf A1 (Stimme) bzw. A2 (Geräusche)."""
    have = _lane_track_id(p, lane)
    if have:
        return have
    audio = _tracks_of(p, "audio")
    if len(audio) >= MAX_TRACKS:
        return _track_or_highest(p, LANE_TRACK[lane], "audio")
    track = {"id": f"A{len(audio) + 1}", "kind": "audio", "hidden": False, "muted": False, "lane": lane}
    p["tracks"].append(track)
    _order_tracks(p)
    return track["id"]


def _voice_track(p: dict[str, Any]) -> str:
    return _lane_track(p, "voice")


def _plain_track(p: dict[str, Any], wanted: str, kind: str) -> str:
    """Wie _track_or_highest, aber ohne die Spuren einer Bahn („Stimme“, „Klang“): Nach dem Entfernen von A2 rückte
    sonst die Spur „Stimme“ auf A2 nach, und Musik landete darauf."""
    ids = [tr["id"] for tr in _tracks_of(p, kind) if not tr.get("lane")]
    if not ids:
        return _track_or_highest(p, wanted, kind)
    return wanted if wanted in ids else max(ids, key=_track_number)


def _track_info(p: dict[str, Any], track_id: str, new: bool = False) -> dict[str, Any]:
    """Name der Spur für den Plan des Übernehmens: nur die Spuren „Stimme“ und „Klang“ haben einen."""
    tr = next((x for x in p["tracks"] if x["id"] == track_id), None)
    names = {"voice": t("Stimme", "Voice"), "sfx": t("Klang", "Sounds")}
    if tr is None or tr.get("lane") not in names:
        return {}
    return {"track_name": names[tr["lane"]], **({"track_new": True} if new else {})}


def _order_tracks(p: dict[str, Any]) -> None:
    """Textspuren ganz oben (T2 über T1, seit 1.9.0), darunter die Videospuren von oben nach unten (V3, V2, V1), dann die
    Tonspuren (A1, A2 …), wie in der Ansicht."""
    p["tracks"] = (sorted(_tracks_of(p, "text"), key=lambda tr: -_track_number(tr["id"]))
                   + sorted(_tracks_of(p, "video"), key=lambda tr: -_track_number(tr["id"]))
                   + sorted(_tracks_of(p, "audio"), key=lambda tr: _track_number(tr["id"])))


def _renumber(p: dict[str, Any], kind: str) -> None:
    """Spuren einer Art lückenlos nummerieren (V1 bleibt unten); Clips und Platzieren-Marker ziehen mit."""
    prefix = {"video": "V", "audio": "A", "text": "T"}[kind]
    ordered = sorted(_tracks_of(p, kind), key=lambda tr: _track_number(tr["id"]))
    mapping = {tr["id"]: f"{prefix}{i + 1}" for i, tr in enumerate(ordered)}
    for tr in ordered:
        tr["id"] = mapping[tr["id"]]
    for c in p["clips"]:
        c["track"] = mapping.get(c["track"], c["track"])
    for x in p.get("texts") or []:  # Textblöcke (seit 1.9.0)
        x["track"] = mapping.get(x["track"], x["track"])
    for m in p["markers"]:
        if m["params"].get("track") in mapping:
            m["params"]["track"] = mapping[m["params"]["track"]]


# ------------------------------------------------------------------------------------- Textspur (seit 1.9.0)
# Nutzer 9.12.2026: „ich muss im studio unter edit einen "Text" track erstellen können dort mit dem werkzeug zum
# platzieren im vorschau fenster kann ich dann mehrere textblöcke direkt platzieren, in den einstellungen tippe ich dann
# den text und wähle schriftart und animations keys. und ein paar weitere sinnvolle elemente.“
# Textblöcke liegen in p["texts"] (nicht in p["clips"]: die haben immer ein Asset) auf Spuren der Art "text". Maße sind
# Anteile des Bilds, damit Vorschau und Export jeder Größe gleich aussehen: x, y = Mitte des Blocks (Anteil von Breite
# und Höhe), size = Schriftgröße als Anteil der Bildhöhe, Kontur, Schatten und Kasten als Anteil der Schriftgröße.
# Die Vorschau (studio/textRender.ts) und der Export (studio_render.draw_texts) rechnen Animationen gleich.

TEXT_ANIMS = ("none", "fade", "slide_up", "slide_down", "slide_left", "slide_right", "zoom", "pop", "type")
TEXT_ALIGN = ("left", "center", "right")
TEXT_KEY_FIELDS = ("x", "y", "scale", "opacity", "rotation")
TEXT_DEFAULTS: dict[str, Any] = {
    "text": "Text", "font": "Arial", "bold": True, "italic": False, "size": 0.08, "color": "#ffffff", "opacity": 1.0,
    "align": "center", "line_height": 1.15, "uppercase": False, "letter_spacing": 0.0,
    "stroke": {"width": 0.0, "color": "#000000"},
    "shadow": {"on": True, "color": "#000000", "opacity": 0.6, "blur": 0.08, "dx": 0.0, "dy": 0.05},
    "box": {"on": False, "color": "#000000", "opacity": 0.55, "pad": 0.35, "radius": 0.2},
    "x": 0.5, "y": 0.5,
    "anim_in": {"kind": "fade", "seconds": 0.4}, "anim_out": {"kind": "fade", "seconds": 0.4},
}
# Jede Vorlage gibt das ganze Aussehen: TEXT_DEFAULTS, darüber ihre eigenen Werte (_text_look). Text und Zeit bleiben, bei
# den mitgelieferten auch die Keys. Eigene Vorlagen des Nutzers (text_presets.py) bringen Lage und Keys mit.
TEXT_PRESETS: dict[str, dict[str, Any]] = {
    # das Aussehen eines neuen Textblocks, zurück von jeder anderen Vorlage (seit 1.10.0)
    "clean": {},
    # groß in der Mitte, zoomt herein
    "title": {"size": 0.12, "bold": True, "y": 0.45, "uppercase": True, "letter_spacing": 0.04,
              "stroke": {"width": 0.04, "color": "#000000"}, "anim_in": {"kind": "zoom", "seconds": 0.6},
              "anim_out": {"kind": "fade", "seconds": 0.5}},
    # Untertitel unten mit Kasten (über der Zone, die YouTube unten verdeckt)
    "subtitle": {"size": 0.05, "bold": False, "y": 0.86, "shadow": {"on": False},
                 "box": {"on": True, "opacity": 0.6}, "anim_in": {"kind": "fade", "seconds": 0.2},
                 "anim_out": {"kind": "fade", "seconds": 0.2}},
    # Bauchbinde links unten, gleitet herein
    "lower_third": {"size": 0.055, "bold": True, "align": "left", "x": 0.25, "y": 0.8,
                    "box": {"on": True, "opacity": 0.7, "color": "#111111"},
                    "anim_in": {"kind": "slide_right", "seconds": 0.5}, "anim_out": {"kind": "fade", "seconds": 0.4}},
    # Abspann/Hinweis klein unten mittig (etwa die Namensnennung bei CC-BY-Musik)
    "credits": {"size": 0.035, "bold": False, "y": 0.92, "anim_in": {"kind": "fade", "seconds": 0.8},
                "anim_out": {"kind": "fade", "seconds": 0.8}},
    # Schreibmaschine: Buchstabe für Buchstabe
    "typewriter": {"size": 0.06, "bold": False, "font": "Consolas", "anim_in": {"kind": "type", "seconds": 1.5},
                   "anim_out": {"kind": "fade", "seconds": 0.3}},
}
_HEX = re.compile(r"#[0-9a-fA-F]{6}")


def _num(v: Any, lo: float, hi: float, what: str) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise StudioError(t(f"{what}: Zahl erwartet.", f"{what}: a number is expected.")) from None
    if not lo <= f <= hi:
        raise StudioError(t(f"{what}: {lo} bis {hi}.", f"{what}: {lo} to {hi}."))
    return f


def _color(v: Any, what: str) -> str:
    if not isinstance(v, str) or not _HEX.fullmatch(v):
        raise StudioError(t(f"{what}: Farbe als #rrggbb.", f"{what}: color as #rrggbb."))
    return v.lower()


def _text_fields(x: dict[str, Any], a: dict[str, Any]) -> None:
    """Stil und Lage eines Textblocks aus einem Befehl übernehmen (nur angegebene Felder, geprüft)."""
    if "text" in a:
        x["text"] = str(a["text"] or "")[:2000]
    if "font" in a:
        font = str(a["font"] or "").strip()
        if not font:
            raise StudioError(t("font: Schriftname fehlt.", "font: font name missing."))
        x["font"] = font[:80]
    for key in ("bold", "italic", "uppercase"):
        if key in a:
            x[key] = bool(a[key])
    if "size" in a:
        x["size"] = _num(a["size"], 0.01, 0.5, "size")
    if "color" in a:
        x["color"] = _color(a["color"], "color")
    if "opacity" in a:
        x["opacity"] = _num(a["opacity"], 0.0, 1.0, "opacity")
    if "align" in a:
        if a["align"] not in TEXT_ALIGN:
            raise StudioError(t("align: left, center oder right.", "align: left, center or right."))
        x["align"] = a["align"]
    if "line_height" in a:
        x["line_height"] = _num(a["line_height"], 0.6, 3.0, "line_height")
    if "letter_spacing" in a:
        x["letter_spacing"] = _num(a["letter_spacing"], -0.2, 1.0, "letter_spacing")
    for key in ("x", "y"):
        if key in a:
            x[key] = _num(a[key], -1.0, 2.0, key)
    if "stroke" in a:
        st = {**x.get("stroke", TEXT_DEFAULTS["stroke"]), **(a["stroke"] or {})}
        x["stroke"] = {"width": _num(st["width"], 0.0, 0.3, "stroke.width"), "color": _color(st["color"], "stroke.color")}
    if "shadow" in a:
        sh = {**x.get("shadow", TEXT_DEFAULTS["shadow"]), **(a["shadow"] or {})}
        x["shadow"] = {"on": bool(sh["on"]), "color": _color(sh["color"], "shadow.color"),
                       "opacity": _num(sh["opacity"], 0.0, 1.0, "shadow.opacity"),
                       "blur": _num(sh["blur"], 0.0, 0.5, "shadow.blur"),
                       "dx": _num(sh["dx"], -0.5, 0.5, "shadow.dx"), "dy": _num(sh["dy"], -0.5, 0.5, "shadow.dy")}
    if "box" in a:
        bx = {**x.get("box", TEXT_DEFAULTS["box"]), **(a["box"] or {})}
        x["box"] = {"on": bool(bx["on"]), "color": _color(bx["color"], "box.color"),
                    "opacity": _num(bx["opacity"], 0.0, 1.0, "box.opacity"), "pad": _num(bx["pad"], 0.0, 2.0, "box.pad"),
                    "radius": _num(bx["radius"], 0.0, 1.0, "box.radius")}
    for key in ("anim_in", "anim_out"):
        if key in a:
            an = {**x.get(key, TEXT_DEFAULTS[key]), **(a[key] or {})}
            if an["kind"] not in TEXT_ANIMS:
                raise StudioError(t(f"{key}.kind: {', '.join(TEXT_ANIMS)}.", f"{key}.kind: {', '.join(TEXT_ANIMS)}."))
            x[key] = {"kind": an["kind"], "seconds": _num(an["seconds"], 0.0, 10.0, f"{key}.seconds")}
    if "keys" in a:
        keys = []
        for k in a["keys"] or []:
            at = _time(k, "at")
            if at is None or at < 0:
                raise StudioError(t("keys: at/at_s (Zeit im Block) fehlt.", "keys: at/at_s (time in the block) missing."))
            keys.append({"at": at, **_key_values(k)})
        x["keys"] = sorted(keys, key=lambda k: k["at"])


def _text_look(x: dict[str, Any], preset: Any) -> None:
    """Vorlage auf einen Textblock: das ganze Aussehen, unabhängig davon, was vorher eingestellt war (seit 1.10.0; bis
    1.9.16 setzte jede nur ihre eigenen Werte, nach „Untertitel“ behielt „Titel“ den Kasten). clean und die eigenen Vorlagen
    des Nutzers setzen auch die Keys: Skalierung und Drehung stehen nur dort."""
    key = str(preset)
    own = None if key in TEXT_PRESETS else text_presets.find(key)
    if own is None and key not in TEXT_PRESETS:
        names = ", ".join([*TEXT_PRESETS, *(f"„{r['name']}“" for r in text_presets.rows())])
        raise StudioError(t(f"Vorlage {key} gibt es nicht ({names}).", f"No preset {key} ({names})."))
    x.update({k: v for k, v in copy.deepcopy(TEXT_DEFAULTS).items() if k != "text"})
    if own is not None or key == "clean":
        x["keys"] = []
    _text_fields(x, copy.deepcopy(own["look"] if own is not None else TEXT_PRESETS[key]))


def text_look(fields: dict[str, Any]) -> dict[str, Any]:
    """Alles, was ein Textblock außer Text und Zeit hat, geprüft: der Inhalt einer eigenen Vorlage."""
    x = {**copy.deepcopy(TEXT_DEFAULTS), "keys": []}
    _text_fields(x, copy.deepcopy({k: v for k, v in fields.items() if k in x and k != "text"}))
    return {k: v for k, v in x.items() if k != "text"}


def text_look_of(pid: str, text_id: str) -> dict[str, Any]:
    return text_look(_find(load(pid).get("texts") or [], text_id, t("Text", "text")))


def _key_values(k: dict[str, Any]) -> dict[str, float]:
    out = {}
    limits = {"x": (-1.0, 2.0), "y": (-1.0, 2.0), "scale": (0.05, 10.0), "opacity": (0.0, 1.0),
              "rotation": (-360.0, 360.0)}
    for f in TEXT_KEY_FIELDS:
        if k.get(f) is not None:
            out[f] = _num(k[f], *limits[f], f)
    return out


def _text_free_track(p: dict[str, Any], start: int, end: int, skip: str | None = None) -> str | None:
    """Erste Textspur (T1, T2 …), auf der von start bis end nichts liegt."""
    for tr in sorted(_tracks_of(p, "text"), key=lambda tr: _track_number(tr["id"])):
        if not any(x["track"] == tr["id"] and x["id"] != skip and x["start"] < end and x["start"] + x["duration"] > start
                   for x in p.get("texts") or []):
            return tr["id"]
    return None


def _text_check_place(p: dict[str, Any], x: dict[str, Any]) -> None:
    if _track(p, x["track"])["kind"] != "text":
        raise StudioError(t("Textblöcke liegen nur auf Textspuren.", "Text blocks only go on text tracks."))
    for o in p.get("texts") or []:
        if o is not x and o["track"] == x["track"] and o["start"] < x["start"] + x["duration"] \
                and o["start"] + o["duration"] > x["start"]:
            raise StudioError(t(f"Auf {x['track']} liegt dort schon ein Text: andere Zeit oder andere Textspur.",
                                f"{x['track']} already has a text there: choose another time or text track."))


@command("text.add", "Textblock anlegen (seit 1.9.0): start/start_s, duration/duration_s (Vorgabe 3 s), track (Textspur; "
         "ohne Angabe die erste freie, sonst eine neue), preset (clean|title|subtitle|lower_third|credits|typewriter "
         "oder der Name einer eigenen Vorlage des Nutzers; gibt das ganze Aussehen, clean = das eines neuen Textes), text, "
         "font, bold, italic, size (Anteil der Bildhöhe), color (#rrggbb), opacity, align (left|center|right), "
         "line_height, letter_spacing, uppercase, x/y (Mitte des Blocks, Anteil von Breite/Höhe), stroke {width, color}, "
         "shadow {on, color, opacity, blur, dx, dy}, box {on, color, opacity, pad, radius} (Maße als Anteil der "
         "Schriftgröße), anim_in/anim_out {kind: none|fade|slide_up|slide_down|slide_left|slide_right|zoom|pop|type, "
         "seconds}, keys [{at/at_s im Block, x, y, scale, opacity, rotation}]")
def _text_add(p: dict[str, Any], a: dict[str, Any]) -> dict[str, str]:
    start = max(0, _time(a, "start", 0))
    duration = _time(a, "duration", ticks(3.0))
    if duration < frame_ticks(p):
        raise StudioError(t("Der Text muss mindestens ein Bild lang stehen.", "The text must last at least one frame."))
    x: dict[str, Any] = {"id": db.new_id("tx"), "track": "", "start": start, "duration": duration,
                         **copy.deepcopy(TEXT_DEFAULTS), "keys": []}
    if a.get("preset"):
        _text_look(x, a["preset"])
    _text_fields(x, a)
    track = a.get("track") or _text_free_track(p, start, start + duration)
    if track is None:
        track = _track_add(p, {"kind": "text"})["id"]
    x["track"] = track
    p.setdefault("texts", []).append(x)
    _text_check_place(p, x)
    p["texts"].sort(key=lambda o: (o["track"], o["start"]))
    return {"id": x["id"], "track": track}


@command("text.update", "Textblock ändern: id + Felder wie text.add (preset seit 1.10.0: Text und Zeit bleiben), dazu "
         "start/start_s, duration/duration_s und track (verschieben; auf der Zielspur darf dort nichts liegen)")
def _text_update(p: dict[str, Any], a: dict[str, Any]) -> None:
    x = _find(p.get("texts") or [], a.get("id", ""), t("Text", "text"))
    old = copy.deepcopy(x)
    if a.get("preset"):
        _text_look(x, a["preset"])
    if _time(a, "start") is not None:
        x["start"] = max(0, _time(a, "start"))
    if _time(a, "duration") is not None:
        x["duration"] = max(frame_ticks(p), _time(a, "duration"))
    if a.get("track"):
        x["track"] = str(a["track"])
    _text_fields(x, a)
    try:
        _text_check_place(p, x)
    except StudioError:
        x.update(old)
        raise
    p["texts"].sort(key=lambda o: (o["track"], o["start"]))


SUBTITLE_LINES_MAX = 2  # Zeilen je Einblendung; längere Sätze laufen in mehreren Einblendungen nacheinander


def _subtitle_chunks(text: str, chars: int) -> list[str]:
    """Satz in Einblendungen zu höchstens SUBTITLE_LINES_MAX Zeilen mit je etwa chars Zeichen teilen (an Wortgrenzen;
    ein Wort, das allein länger ist, bekommt seine Zeile)."""
    lines: list[str] = []
    for word in text.split():
        if lines and len(lines[-1]) + 1 + len(word) <= chars:
            lines[-1] += " " + word
        else:
            lines.append(word)
    return ["\n".join(lines[i:i + SUBTITLE_LINES_MAX]) for i in range(0, len(lines), SUBTITLE_LINES_MAX)]


@command("text.subtitles", "Untertitel einblenden (seit 1.9.1): jeder gesprochene Satz des Schnitts (wie im SRT-Export: "
         "Sprecher-Szenen, Videos mit Satz) wird ein Textblock mit der Vorlage subtitle auf einer eigenen Textspur, "
         "umbrochen nach der Bildbreite, lange Sätze in mehreren Einblendungen. Ersetzt früher so angelegte Untertitel "
         "(eigene Blöcke bleiben). Optional size (Anteil der Bildhöhe), y (Lage, Anteil der Höhe)")
def _text_subtitles(p: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    lines = subtitle_lines(p)
    if not lines:
        raise StudioError(t("Im Schnitt spricht niemand: keine Sprecher-Szene und kein Video mit Satz.",
                            "Nobody speaks in the edit: no narrator scene and no video with a line."))
    s = p["settings"]
    portrait = s["height"] > s["width"]
    size = _num(a["size"], 0.01, 0.2, "size") if a.get("size") is not None else (0.034 if portrait else 0.05)
    y = _num(a["y"], 0.0, 1.0, "y") if a.get("y") is not None else (0.8 if portrait else 0.86)
    # Zeichen je Zeile: 86 % der Bildbreite, ein Zeichen im Mittel gut eine halbe Schrifthöhe breit
    chars = max(12, int(s["width"] * 0.86 / (size * s["height"] * 0.52)))
    old = [x for x in p.get("texts") or [] if x.get("auto") == "subtitles"]
    track = old[0]["track"] if old else None
    # Von Hand korrigierte Blöcke (seit 1.9.3, Untertitel aus der Originalaufnahme: Whisper verhört sich): gleicher
    # Ausgangstext → die Korrektur kommt wieder an den neuen Block
    fixed: dict[str, list[str]] = {}
    for x in sorted(old, key=lambda o: o["start"]):
        if x.get("auto_text") and x.get("text") != x["auto_text"]:
            fixed.setdefault(x["auto_text"], []).append(x["text"])
    p["texts"] = [x for x in p.get("texts") or [] if x.get("auto") != "subtitles"]
    if track is None or any(x["track"] == track for x in p["texts"]):
        track = _track_add(p, {"kind": "text"})["id"]
    fields = {**copy.deepcopy(TEXT_PRESETS["subtitle"]), "size": size, "y": y}
    frame = frame_ticks(p)
    made: list[dict[str, Any]] = []
    for start, end, sentence in lines:
        parts = _subtitle_chunks(sentence, chars)
        words = [max(1, len(part.split())) for part in parts]
        at = start
        for part, n in zip(parts, words):
            span = (end - start) * n / sum(words)
            begin = ticks(at)
            # Sätze, die sich überlappen (Sprecher über einem Video mit Satz): der vorige Block endet, wo dieser beginnt
            if made and made[-1]["start"] + made[-1]["duration"] > begin:
                if begin - made[-1]["start"] >= frame:
                    made[-1]["duration"] = begin - made[-1]["start"]
                else:
                    begin = made[-1]["start"] + made[-1]["duration"]
            x: dict[str, Any] = {"id": db.new_id("tx"), "track": track, "start": begin,
                                 "duration": max(frame, ticks(at + span) - begin), **copy.deepcopy(TEXT_DEFAULTS),
                                 "keys": [], "auto": "subtitles"}
            _text_fields(x, fields)
            x["text"] = part
            x["auto_text"] = part
            if fixed.get(part):
                x["text"] = fixed[part].pop(0)
            made.append(x)
            at += span
    p["texts"].extend(made)
    count = len(made)
    p["texts"].sort(key=lambda o: (o["track"], o["start"]))
    return {"track": track, "count": count}


@command("text.transcript", "Untertitel aus der Originalaufnahme eintragen (seit 1.9.3; legt REST POST …/transcribe an, "
         "nicht direkt aufrufen): clip, language, lines [[Anfang_s, Ende_s, Text]] in der Zeit der Datei; ersetzt frühere "
         "Sätze desselben Clips und baut die Untertitel-Textspur neu (wie text.subtitles)")
def _text_transcript(p: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    cid = str(a.get("clip") or "")
    _find(p["clips"], cid, t("Clip", "clip"))
    lines = [[float(x[0]), float(x[1]), " ".join(str(x[2]).split())] for x in a.get("lines") or []
             if isinstance(x, (list, tuple)) and len(x) == 3 and str(x[2]).strip()]
    if not lines:
        raise StudioError(t("Keine Sätze zum Eintragen.", "No lines to add."))
    p.setdefault("transcripts", {})[cid] = {"language": str(a.get("language") or ""), "lines": lines,
                                            "at": time.time()}
    return _text_subtitles(p, {})


@command("social.add", "Social-Paket eintragen (seit 1.9.1; legt REST POST …/social an, nicht direkt aufrufen): "
         "platforms, fit, text, language, exports {Vorlage: Auftrag}")
def _social_add(p: dict[str, Any], a: dict[str, Any]) -> dict[str, str]:
    pack = {"id": db.new_id("soc"), "created_at": time.time(), "platforms": list(a.get("platforms") or []),
            "fit": a.get("fit") or "blur", "text": str(a.get("text") or ""), "language": a.get("language") or "en",
            "exports": dict(a.get("exports") or {}), "warnings": list(a.get("warnings") or []), "approved_at": None}
    pack["text_file"] = _social_text_file(p, pack)
    p.setdefault("social", []).append(pack)
    return {"id": pack["id"], "text_file": pack["text_file"]}


@command("social.update", "Social-Paket ändern: id + text (Begleittext) und/oder approved (true = vom Nutzer "
         "freigegeben, false = Freigabe zurücknehmen). Freigeben nur auf ausdrücklichen Wunsch des Nutzers; gepostet "
         "wird nie automatisch")
def _social_update(p: dict[str, Any], a: dict[str, Any]) -> None:
    pack = _find(p.get("social") or [], a.get("id", ""), t("Paket", "package"))
    if "text" in a and str(a.get("text") or "") != pack.get("text"):
        pack["text"] = str(a.get("text") or "")
        pack["approved_at"] = None  # freigegeben war der alte Text
    if "approved" in a:
        pack["approved_at"] = time.time() if a.get("approved") else None
    pack["text_file"] = _social_text_file(p, pack)
    return None


@command("social.delete", "Social-Paket aus der Liste nehmen: id (die Videos und die Textdatei bleiben im Projektordner)")
def _social_delete(p: dict[str, Any], a: dict[str, Any]) -> None:
    pack = _find(p.get("social") or [], a.get("id", ""), t("Paket", "package"))
    p["social"] = [x for x in p.get("social") or [] if x is not pack]
    return None


@command("text.delete", "Textblöcke löschen: id oder ids")
def _text_delete(p: dict[str, Any], a: dict[str, Any]) -> dict[str, int]:
    ids = set(a.get("ids") or ([a["id"]] if a.get("id") else []))
    if not ids:
        raise StudioError(t("id oder ids fehlt.", "id or ids is missing."))
    before = len(p.get("texts") or [])
    p["texts"] = [x for x in p.get("texts") or [] if x["id"] not in ids]
    return {"removed": before - len(p["texts"])}


@command("text.key", "Animations-Key eines Textblocks: id + at/at_s (Zeit auf der Schnitt-Zeitleiste) und Werte x, y, "
         "scale, opacity, rotation (setzt oder ergänzt den Key an dieser Stelle); delete=true entfernt ihn, clear=true "
         "alle. Zwischen Keys linear; ohne Key gelten die Werte des Blocks")
def _text_key(p: dict[str, Any], a: dict[str, Any]) -> dict[str, int]:
    x = _find(p.get("texts") or [], a.get("id", ""), t("Text", "text"))
    if a.get("clear"):
        x["keys"] = []
        return {"keys": 0}
    at = _time(a, "at")
    if at is None:
        raise StudioError(t("at/at_s fehlt.", "at/at_s is missing."))
    rel = min(max(0, at - x["start"]), x["duration"])
    half = frame_ticks(p) // 2
    keys = x.setdefault("keys", [])
    near = next((k for k in keys if abs(k["at"] - rel) <= half), None)
    if a.get("delete"):
        if near is not None:
            keys.remove(near)
        return {"keys": len(keys)}
    values = _key_values(a)
    if not values:
        raise StudioError(t("Kein Wert für den Key (x, y, scale, opacity, rotation).",
                            "No value for the key (x, y, scale, opacity, rotation)."))
    if near is None:
        keys.append({"at": rel, **values})
    else:
        near.update(values)
    keys.sort(key=lambda k: k["at"])
    return {"keys": len(keys)}


@command("track.add", "Spur hinzufügen: kind (video|audio|text). Eine neue Videospur kommt oben dazu (V3 über V2), eine "
         "Tonspur unten (A3 unter A2), eine Textspur ganz oben (T1, T2 …, seit 1.9.0)")
def _track_add(p: dict[str, Any], a: dict[str, Any]) -> dict[str, str]:
    kind = a.get("kind", "video")
    if kind not in ("video", "audio", "text"):
        raise StudioError(t("kind ist video, audio oder text.", "kind is video, audio or text."))
    have = _tracks_of(p, kind)
    if len(have) >= MAX_TRACKS:
        raise StudioError(t(f"Höchstens {MAX_TRACKS} Spuren je Art.", f"At most {MAX_TRACKS} tracks of each kind."))
    prefix = {"video": "V", "audio": "A", "text": "T"}[kind]
    track = {"id": f"{prefix}{len(have) + 1}", "kind": kind, "hidden": False, "muted": False}
    p["tracks"].append(track)
    _order_tracks(p)
    return {"id": track["id"]}


@command("track.delete", "Spur entfernen: id. Ihre Clips gehen mit (Rückgängig holt beides zurück); V1 und A1 "
         "bleiben immer (wie bei FilmCraft). Die Spuren darüber bzw. darunter rücken nach (V3 wird V2). Die Spur "
         "„Stimme“ (lane voice) legt das nächste Übernehmen einer Sprecherzeile wieder an")
def _track_delete(p: dict[str, Any], a: dict[str, Any]) -> dict[str, int]:
    tr = _track(p, a.get("id", ""))
    if tr["kind"] == "text":  # Textspur (seit 1.9.0): ihre Blöcke gehen mit, auch T1 lässt sich entfernen
        before = len(p.get("texts") or [])
        p["texts"] = [x for x in p.get("texts") or [] if x["track"] != tr["id"]]
        p["tracks"].remove(tr)
        _renumber(p, "text")
        _order_tracks(p)
        return {"texts_removed": before - len(p["texts"])}
    if _track_number(tr["id"]) == 1:
        raise StudioError(t("V1 und A1 bleiben immer.", "V1 and A1 always stay."))
    before = len(p["clips"])
    p["clips"] = [c for c in p["clips"] if c["track"] != tr["id"]]
    for m in p["markers"]:
        if m["params"].get("track") == tr["id"]:
            m["params"].pop("track")  # Platzieren-Marker fällt auf die oberste Spur zurück
    p["tracks"].remove(tr)
    _renumber(p, tr["kind"])
    _order_tracks(p)
    return {"clips_removed": before - len(p["clips"])}


@command("track.update", "Spur schalten: id, hidden (Bild der Videospur aus), muted (Ton der Spur aus, bei Videospuren "
         "der Ton ihrer Clips). Gilt für Vorschau und Export")
def _track_update(p: dict[str, Any], a: dict[str, Any]) -> None:
    tr = _track(p, a.get("id", ""))
    if "hidden" in a and tr["kind"] in ("video", "text"):
        tr["hidden"] = bool(a["hidden"])
    if "muted" in a:
        tr["muted"] = bool(a["muted"])


def _overwrite(p: dict[str, Any], clip: dict[str, Any], keep_ids: set[str] | frozenset[str] = frozenset()) -> None:
    """Wie „Überschreiben“ in jedem Schnittprogramm: Was auf derselben Spur unter dem Clip liegt, wird gekürzt,
    geteilt oder entfernt. `keep_ids`: Clips, die mitverschoben werden und sich deshalb nicht gegenseitig kürzen."""
    s, e = clip["start"], clip_end(clip)
    keep = []
    for c in p["clips"]:
        if (c is clip or c["id"] in keep_ids or c["track"] != clip["track"] or clip_end(c) <= s
                or c["start"] >= e):
            keep.append(c)
            continue
        if c["start"] >= s and clip_end(c) <= e:
            continue  # ganz verdeckt
        if c["start"] < s and clip_end(c) > e:  # teilen
            tail = copy.deepcopy(c)
            tail["id"] = db.new_id("cl")
            tail["in"] = _media_at(c, e - c["start"])
            tail["start"] = e
            tail["transition"] = None
            c["out"] = _media_at(c, s - c["start"])
            keep += [c, tail]
        elif c["start"] < s:  # Ende kürzen
            c["out"] = _media_at(c, s - c["start"])
            keep.append(c)
        else:  # Anfang kürzen
            c["in"] = _media_at(c, e - c["start"])
            c["start"] = e
            c["transition"] = None
            keep.append(c)
    p["clips"] = keep
    p["clips"].sort(key=lambda c: (c["track"], c["start"]))


def _check_speed(value: Any) -> float:
    try:
        speed = float(value)
    except (TypeError, ValueError):
        raise StudioError(t("speed ist eine Zahl (1.0 = 100 %).", "speed is a number (1.0 = 100 %).")) from None
    if not SPEED_MIN <= speed <= SPEED_MAX:
        raise StudioError(t(f"Geschwindigkeit {SPEED_MIN * 100:.0f} bis {SPEED_MAX * 100:.0f} %.",
                            f"Speed {SPEED_MIN * 100:.0f} to {SPEED_MAX * 100:.0f} %."))
    return speed


# ------------------------------------------------------------------------------------------ Skalieren
# Seit 0.5.16 (Nutzer 29.10.2026: „Studio braucht ‚scale‘ tool. und keypoints um scale animation zu setzen“). Ein Clip
# hat eine Skalierung (1.0 = 100 %), einen Fokuspunkt (anchor, 0 bis 1 je Achse: der Punkt bleibt beim Skalieren an
# seiner Stelle, wie transform-origin im Browser) und wahlweise Keyframes. Die Keyframes hängen an der Medienzeit
# (wie in/out), damit sie beim Schneiden, Trimmen und bei anderem Tempo am Inhalt bleiben; dazwischen linear, davor
# und danach gilt der erste bzw. letzte Wert. Ohne Keyframes gilt `scale`.

def _check_scale(value: Any) -> float:
    try:
        scale = float(value)
    except (TypeError, ValueError):
        raise StudioError(t("scale ist eine Zahl (1.0 = 100 %).", "scale is a number (1.0 = 100 %).")) from None
    if not SCALE_MIN <= scale <= SCALE_MAX:
        raise StudioError(t(f"Skalierung {SCALE_MIN * 100:.0f} bis {SCALE_MAX * 100:.0f} %.",
                            f"Scale {SCALE_MIN * 100:.0f} to {SCALE_MAX * 100:.0f} %."))
    return scale


def _check_anchor(value: Any) -> list[float]:
    try:
        x, y = (float(v) for v in value)
    except (TypeError, ValueError):
        raise StudioError(t("anchor ist [x, y] mit Werten von 0 bis 1 (0.5, 0.5 = Mitte).",
                            "anchor is [x, y] with values from 0 to 1 (0.5, 0.5 = center).")) from None
    return [min(1.0, max(0.0, x)), min(1.0, max(0.0, y))]


def _check_keys(value: Any) -> list[dict[str, Any]]:
    """Keyframes aus einer Liste [{at: Medienzeit in Ticks oder at_s, value}], nach Zeit sortiert, ohne Doppel."""
    if not isinstance(value, list):
        raise StudioError(t("scale_keys ist eine Liste [{at_s, value}].", "scale_keys is a list [{at_s, value}]."))
    keys: dict[int, float] = {}
    for k in value:
        at = _time(k, "at") if isinstance(k, dict) else None
        if at is None:
            raise StudioError(t("Jeder Keyframe braucht at oder at_s (Medienzeit).",
                                "Each keyframe needs at or at_s (media time)."))
        keys[at] = _check_scale(k.get("value"))
    return [{"at": at, "value": keys[at]} for at in sorted(keys)]


def clip_scale_at(c: dict[str, Any], media: int) -> float:
    """Skalierung zur Medienzeit `media` (Ticks): linear zwischen Keyframes, sonst `scale`."""
    keys = c.get("scale_keys") or []
    if not keys:
        return float(c.get("scale") or 1.0)
    if media <= keys[0]["at"]:
        return keys[0]["value"]
    for a, b in zip(keys, keys[1:]):
        if media <= b["at"]:
            f = (media - a["at"]) / max(1, b["at"] - a["at"])
            return a["value"] + (b["value"] - a["value"]) * f
    return keys[-1]["value"]


def _new_clip(p: dict[str, Any], track: str, asset_id: str, start: int, length: int | None = None,
              in_point: int = 0, scene_id: str | None = None, speed: Any = 1.0,
              out_point: int | None = None) -> dict[str, Any]:
    """Neuer Clip; `length` ist die Länge auf der Zeitleiste, `out_point` (statt length) das Ende in Medienzeit."""
    tr = _track(p, track)
    if tr["kind"] == "text":  # sonst läge er unsichtbar zwischen den Textblöcken
        raise StudioError(t("Auf Textspuren liegen nur Textblöcke.", "Text tracks only hold text blocks."))
    media = _media(p, asset_id)
    if tr["kind"] == "audio" and media["kind"] == "image":
        raise StudioError(t("Ein Bild gehört auf eine Videospur.", "An image belongs on a video track."))
    if tr["kind"] == "video" and media["kind"] == "audio":
        raise StudioError(t("Ton gehört auf eine Tonspur.", "Audio belongs on an audio track."))
    speed = 1.0 if media["kind"] == "image" else _check_speed(speed)
    available = None if media["kind"] == "image" else (media["duration"] or 0) - in_point  # Medienzeit
    if out_point is not None:
        material = out_point - in_point
    elif length is not None:
        material = int(round(length * speed))
    else:
        material = available if available else ticks(DEFAULT_IMAGE_SECONDS)
    if available is not None:
        material = min(material, available)
    if material <= 0:
        raise StudioError(t("Der Clip hätte keine Länge.", "The clip would have no length."))
    return {"id": db.new_id("cl"), "track": track, "asset_id": asset_id, "scene_id": scene_id, "start": max(0, start),
            "in": in_point, "out": in_point + material, "speed": speed, "gain_db": 0.0, "muted": False,
            "transition": None}


def _transition(p: dict[str, Any], c: dict[str, Any], spec: dict[str, Any] | None) -> dict[str, Any] | None:
    """Übergang am Anfang eines Clips: Art und Dauer (höchstens die Länge des Clips, mindestens ein Bild)."""
    if spec is None:
        return None
    kind = spec.get("kind") or "dissolve"
    if kind not in TRANSITION_KINDS:
        raise StudioError(t(f"Übergang {kind} gibt es nicht ({', '.join(TRANSITION_KINDS)}).",
                            f"No transition {kind} ({', '.join(TRANSITION_KINDS)})."))
    duration = _time(spec, "duration", ticks(0.5))
    return {"kind": kind, "duration": max(frame_ticks(p), min(duration, clip_length(c)))}


@command("clip.add", "Clip auf eine Spur legen (überschreibt Darunterliegendes): track (V1, V2 … A1, A2 …), asset_id, "
         "start/start_s, in/in_s, duration/duration_s (Länge auf der Zeitleiste) oder out/out_s (Medienzeit); "
         "wahlweise speed, gain_db, muted, transition, scale, anchor, scale_keys; beim Einfügen eines kopierten oder "
         "ausgeschnittenen Clips dazu id (gilt, wenn es sie nicht mehr gibt), scene_id, link, detached_from, "
         "source_asset_id mit reverse/mirror")
def _clip_add(p: dict[str, Any], a: dict[str, Any]) -> dict[str, str]:
    # Ohne eigenen Einstieg beginnt ein Take mit Vorlauf (seit 1.9.2) nach dem Vorlauf
    clip = _new_clip(p, a.get("track", "V1"), a.get("asset_id", ""), _time(a, "start", edit_duration(p)),
                     _time(a, "duration"), _time(a, "in", _lead_ticks(a.get("asset_id"))), speed=a.get("speed", 1.0),
                     out_point=_time(a, "out"))
    # Ein ausgeschnittener Clip kommt unter seiner alten Kennung zurück, damit sein abgetrennter Ton (detached_from) ihn findet
    if re.fullmatch(r"cl_[0-9a-f]{6,32}", str(a.get("id") or "")) and not any(c["id"] == a["id"] for c in p["clips"]):
        clip["id"] = a["id"]
    if "gain_db" in a:
        clip["gain_db"] = max(-60.0, min(12.0, float(a["gain_db"])))
    if "muted" in a:
        clip["muted"] = bool(a["muted"])
    _apply_scale(p, clip, a)
    # Einfügen eines kopierten Clips (seit 1.9.16): asset_id ist dann schon die gedrehte Datei; ohne ihre Herkunft stand
    # „Rückwärts“ auf aus, noch einmal umschalten drehte sie zurück, und „Übernehmen“ ersetzte sie
    derived = ((db.get_asset(clip["asset_id"]).meta or {}).get("derived") or {}) if db.get_asset(clip["asset_id"]) else {}
    if derived.get("from") and (a.get("reverse") or a.get("mirror")) and a.get("source_asset_id") == derived["from"]:
        clip.update(source_asset_id=derived["from"], reverse=bool(derived.get("reverse")), mirror=bool(derived.get("mirror")))
    if a.get("link"):
        clip["link"] = str(a["link"])[:40]
    if a.get("detached_from") and any(c["id"] == a["detached_from"] for c in p["clips"]):
        clip["detached_from"] = a["detached_from"]
    if a.get("scene_id") and any(s["id"] == a["scene_id"] for s in p["scenes"]):
        clip["scene_id"] = a["scene_id"]
    if a.get("transition"):
        clip["transition"] = _transition(p, clip, a["transition"])
    p["clips"].append(clip)
    _overwrite(p, clip)
    return {"id": clip["id"]}


# Verknüpfte Clips (clip.link, seit 3.12.2026; wie FilmCraft clip.link): gleiches "link" an jedem Clip der Gruppe.
# Verschieben, Löschen und Schneiden nehmen die Partner mit, Trimmen nicht; unlinked=true wirkt nur auf die genannten
# Clips (Alt in der Oberfläche).

def _linked(p: dict[str, Any], ids: list[str]) -> list[str]:
    """ids samt ihren verknüpften Partnern, ohne Doppel."""
    groups = {c["link"] for c in p["clips"] if c["id"] in ids and c.get("link")}
    out = list(dict.fromkeys(ids))
    return out + [c["id"] for c in p["clips"] if c.get("link") in groups and c["id"] not in out]


def _tidy_links(p: dict[str, Any]) -> None:
    """Eine Verknüpfung mit nur noch einem Clip (nach Löschen, Ersetzen, Übernehmen) ist keine mehr."""
    count: dict[str, int] = {}
    for c in p["clips"]:
        if c.get("link"):
            count[c["link"]] = count.get(c["link"], 0) + 1
    for c in p["clips"]:
        if c.get("link") and count[c["link"]] < 2:
            del c["link"]


@command("clip.move", "Clip verschieben: id mit start/start_s und/oder track, oder mehrere zugleich mit moves "
         "[{id, start/start_s, track}]. Überschreibt am Ziel, die mitverschobenen Clips kürzen sich nicht gegenseitig. "
         "Verknüpfte Clips (clip.link) gehen um denselben Versatz mit, auf ihrer Spur; unlinked=true nur die genannten")
def _clip_move(p: dict[str, Any], a: dict[str, Any]) -> None:
    moves = _rows(a, "moves") or [{k: a[k] for k in ("id", "start", "start_s", "track") if k in a}]
    if not a.get("unlinked"):
        given = {mv.get("id") for mv in moves}
        for mv in list(moves):
            c = _find(p["clips"], mv.get("id", ""), t("Clip", "clip"))
            start = _time(mv, "start")
            if not c.get("link") or start is None:
                continue
            for o in p["clips"]:
                if o.get("link") == c["link"] and o["id"] not in given:
                    moves.append({"id": o["id"], "start": max(0, o["start"] + start - c["start"])})
                    given.add(o["id"])
    plan = []
    for mv in moves:  # erst alles prüfen, dann verschieben
        c = _find(p["clips"], mv.get("id", ""), t("Clip", "clip"))
        if mv.get("track"):
            if _track(p, mv["track"])["kind"] != _track(p, c["track"])["kind"]:
                raise StudioError(t("Video bleibt auf Video-, Ton auf Tonspuren.",
                                    "Video stays on video, audio on audio tracks."))
        plan.append((c, _time(mv, "start"), mv.get("track")))
    for c, start, track in plan:
        if start is not None:
            c["start"] = max(0, start)
        if track:
            c["track"] = track
    moved = {c["id"] for c, _, _ in plan}
    for c, _, _ in plan:
        _overwrite(p, c, moved)


@command("clip.trim", "Clip trimmen: id und edge (start|end) mit to/to_s (Zeitleistenposition), oder in/out "
         "(Medienzeit)")
def _clip_trim(p: dict[str, Any], a: dict[str, Any]) -> None:
    c = _find(p["clips"], a.get("id", ""), t("Clip", "clip"))
    media = _media(p, c["asset_id"])
    limit = None if media["kind"] == "image" else media["duration"]
    speed = clip_speed(c)
    to = _time(a, "to")
    if a.get("edge") == "start" and to is not None:
        c["in"] = _media_at(c, to - c["start"])
        c["start"] = to
    elif a.get("edge") == "end" and to is not None:
        c["out"] = _media_at(c, to - c["start"])
    else:
        if _time(a, "in") is not None:
            new_in = _time(a, "in")
            c["start"] += int(round((new_in - c["in"]) / speed))  # das Bild bleibt an seiner Stelle
            c["in"] = new_in
        if _time(a, "out") is not None:
            c["out"] = _time(a, "out")
    if c["in"] < 0 and media["kind"] == "image":  # ein Standbild hat keinen Anfang: Es wird nach links länger
        c["in"], c["out"] = 0, c["out"] - c["in"]
    if c["in"] < 0:  # nicht vor den Anfang des Materials
        c["start"] -= int(round(c["in"] / speed))
        c["in"] = 0
    if limit is not None and c["out"] > limit:
        c["out"] = limit
    if c["start"] < 0:
        c["in"] -= int(round(c["start"] * speed))
        c["start"] = 0
    if clip_length(c) < frame_ticks(p):
        raise StudioError(t("Ein Clip braucht mindestens ein Bild.", "A clip needs at least one frame."))
    _overwrite(p, c)


@command("clip.razor", "Schneiden: at/at_s; track (sonst alle Spuren). Mit track schneidet es verknüpfte Clips an "
         "derselben Stelle mit (unlinked=true nicht); die hinteren Teile bleiben untereinander verknüpft")
def _clip_razor(p: dict[str, Any], a: dict[str, Any]) -> dict[str, list[str]]:
    at = _time(a, "at")
    if at is None:
        raise StudioError(t("at oder at_s fehlt.", "at or at_s is missing."))
    inside = [c for c in p["clips"] if c["start"] < at < clip_end(c)]
    hit = [c for c in inside if not a.get("track") or c["track"] == a["track"]]
    groups = {c["link"] for c in hit if c.get("link")}
    if not a.get("unlinked"):
        cut = {c["id"] for c in hit}
        hit += [c for c in inside if c.get("link") in groups and c["id"] not in cut]
    tail_link = {g: db.new_id("lk") for g in groups}
    new_ids = []
    for c in hit:
        tail = copy.deepcopy(c)
        tail["id"] = db.new_id("cl")
        tail["in"] = _media_at(c, at - c["start"])
        tail["start"] = at
        tail["transition"] = None
        if c.get("link") in tail_link:
            tail["link"] = tail_link[c["link"]]
        c["out"] = tail["in"]
        p["clips"].append(tail)
        new_ids.append(tail["id"])
    p["clips"].sort(key=lambda c: (c["track"], c["start"]))
    return {"ids": new_ids}


@command("clip.delete", "Clips löschen: ids (Liste) oder id; ripple=true schließt die Lücke auf der Spur. "
         "Verknüpfte Clips (clip.link) gehen mit, unlinked=true nur die genannten")
def _clip_delete(p: dict[str, Any], a: dict[str, Any]) -> None:
    ids = list(a.get("ids") or ([a["id"]] if a.get("id") else []))
    if not a.get("unlinked"):
        ids = _linked(p, ids)
    for clip_id in ids:
        c = _find(p["clips"], clip_id, t("Clip", "clip"))
        p["clips"].remove(c)
        if a.get("ripple"):
            gap = clip_length(c)
            for other in p["clips"]:
                if other["track"] == c["track"] and other["start"] >= clip_end(c):
                    other["start"] -= gap


def _set_speed(p: dict[str, Any], c: dict[str, Any], value: Any, overlap: str | None) -> None:
    """Neue Geschwindigkeit; In und Out bleiben, die Länge auf der Zeitleiste ändert sich. Wird der Clip länger und
    stößt an einen späteren Clip derselben Spur, entscheidet `overlap` (Nutzer 27.10.2026: „es soll mich warnen,
    wenn es beim Verlängern mit anderen Clips kollidiert“): clamp (endet am nächsten Clip, wie FilmCraft ohne
    Ripple), ripple (schiebt die späteren Clips der Spur nach hinten, wie FilmCraft mit Ripple) oder overwrite
    (überdeckt sie). Ohne Angabe wird abgelehnt und die Meldung nennt die betroffenen Clips; die Oberfläche fragt
    vorher nach."""
    if _media(p, c["asset_id"])["kind"] == "image":
        raise StudioError(t("Ein Standbild hat keine Geschwindigkeit; seine Länge ändert man direkt.",
                            "A still image has no speed; change its length directly."))
    speed = _check_speed(value)
    old_end = clip_end(c)
    c["speed"] = speed
    new_end = clip_end(c)
    if new_end <= old_end:
        return  # kürzer: dahinter entsteht eine Lücke
    later = [o for o in p["clips"] if o is not c and o["track"] == c["track"] and o["start"] >= c["start"]]
    hit = [o for o in later if o["start"] < new_end]
    if not hit:
        return
    if overlap == "clamp":
        c["out"] = _media_at(c, min(o["start"] for o in hit) - c["start"])
        if clip_length(c) < frame_ticks(p):
            raise StudioError(t("Bis zum nächsten Clip ist kein Platz.", "There is no room before the next clip."))
    elif overlap == "overwrite":
        _overwrite(p, c)
    elif overlap == "ripple":
        for o in later:
            o["start"] += new_end - old_end
    else:
        names = ", ".join(_clip_label(p, o) for o in hit[:3])
        raise StudioError(t(
            f"Mit {speed * 100:.0f} % wird der Clip {seconds(new_end - old_end):.2f} s länger und stößt an "
            f"{len(hit)} Clip(s) ({names}). overlap angeben: clamp (endet am nächsten Clip), ripple (die späteren "
            f"Clips der Spur rücken nach hinten) oder overwrite (überdecken).",
            f"At {speed * 100:.0f} % the clip becomes {seconds(new_end - old_end):.2f} s longer and runs into "
            f"{len(hit)} clip(s) ({names}). Give overlap: clamp (end at the next clip), ripple (push the later clips "
            f"of the track) or overwrite (cover them)."))


def _clip_label(p: dict[str, Any], c: dict[str, Any]) -> str:
    scene = next((s for s in p["scenes"] if s["id"] == c.get("scene_id")), None)
    if scene and scene.get("title"):
        return scene["title"]
    asset = db.get_asset(c["asset_id"])
    label = (asset.prompt or asset.meta.get("original_name") or asset.filename) if asset else c["asset_id"]
    return label if len(label) <= 40 else label[:39].rstrip() + "…"


def _apply_scale(p: dict[str, Any], c: dict[str, Any], a: dict[str, Any]) -> None:
    """scale, anchor und scale_keys aus einem Befehl übernehmen (nur Videospuren)."""
    if not any(k in a for k in ("scale", "anchor", "scale_keys")):
        return
    if _track(p, c["track"])["kind"] != "video":
        raise StudioError(t("Skalieren geht nur auf Videospuren.", "Scaling only works on video tracks."))
    if "scale" in a:
        c["scale"] = _check_scale(a["scale"])
    if "anchor" in a:
        c["anchor"] = _check_anchor(a["anchor"])
    if "scale_keys" in a:
        c["scale_keys"] = _check_keys(a["scale_keys"] or [])


def clip_source(c: dict[str, Any]) -> str:
    """Das Asset, aus dem der Clip stammt: bei „Rückwärts“/„Spiegeln“ das Original, sonst das Clip-Asset selbst."""
    return c.get("source_asset_id") or c["asset_id"]


def _derived_media(p: dict[str, Any], src_id: str, reverse: bool, mirror: bool) -> str:
    """Rückwärts und/oder gespiegelt abgeleitetes Video (seit 1.9.0; Anlass Music Clip 9.12.2026: Laster fuhr rückwärts,
    Räder drehten rückwärts, Flamme lief rückwärts). Ganze Datei samt verlustfreiem Master (Export liest daraus), im
    Projektordner, je Quelle und Schalterstellung einmal (p["derived"]). Vorschau und Export brauchen so nichts Neues:
    Sie sehen nur ein anderes Asset."""
    if not reverse and not mirror:
        return src_id
    cache = p.setdefault("derived", {})
    key = f"{src_id}|{int(reverse)}|{int(mirror)}"
    have = db.get_asset(cache.get(key, "")) if cache.get(key) else None
    if have is not None and (config.ASSET_DIR / have.filename).exists():
        return have.id
    asset, path = _asset_path(src_id)
    if _media(p, src_id)["kind"] != "video":
        raise StudioError(t("Rückwärts und Spiegeln gehen nur bei Videoclips.",
                            "Reverse and mirror only work on video clips."))
    folder = project_folder(p)
    stem = f"{db.new_id('rv').split('_', 1)[1]}_nvai_{'rev' if reverse else ''}{'mir' if mirror else ''}"
    script = Path(__file__).with_name("video_tools.py")

    def run(src: Path, rel: str, kind: str) -> None:
        proc = subprocess.run([str(comfy.comfy_python()), "-I", str(script), "transform", str(src),
                               str(config.ASSET_DIR / rel), "1" if reverse else "0", "1" if mirror else "0",
                               str(workflows.VIDEO_CRF), kind], capture_output=True, text=True, errors="replace", timeout=1800,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if proc.returncode != 0:
            raise StudioError(t(f"Rückwärts/Spiegeln fehlgeschlagen: {proc.stderr.strip()[-300:]}",
                                f"Reverse/mirror failed: {proc.stderr.strip()[-300:]}"))

    rel = f"{folder}/{stem}.mp4"
    run(path, rel, "mp4")
    # Nebendateien der Quelle (Vorschau, Druckspur, Untertitel …) gehören nicht dazu: Die Seite zeigte sonst die
    # ungespiegelte Vorschau, und Löschen des Clips nahm der Quelle ihre Dateien
    meta = {k: v for k, v in (asset.meta or {}).items() if k not in {*db.FILE_KEYS, "derived", "check"}}
    master = jobs.master_path(asset)
    if master is not None:
        master_rel = f"{folder}/{stem}_master.mkv"
        run(master, master_rel, "master")
        meta["master"] = master_rel
    meta["derived"] = {"from": src_id, "reverse": reverse, "mirror": mirror}
    new = db.create_asset(kind="video", filename=rel, prompt=asset.prompt or "", model_id=asset.model_id, meta=meta)
    cache[key] = new.id
    return new.id


def _apply_flip(p: dict[str, Any], c: dict[str, Any], a: dict[str, Any]) -> None:
    """reverse und mirror aus einem Befehl übernehmen (nur Videoclips). Rückwärts spiegelt In/Out und die
    Skalier-Keyframes in der Medienzeit (derselbe Ausschnitt, nur rückwärts), Spiegeln den Fokuspunkt waagerecht."""
    if "reverse" not in a and "mirror" not in a:
        return
    rev = bool(a.get("reverse", c.get("reverse", False)))
    mir = bool(a.get("mirror", c.get("mirror", False)))
    if rev == bool(c.get("reverse")) and mir == bool(c.get("mirror")):
        return
    if _track(p, c["track"])["kind"] != "video":
        raise StudioError(t("Rückwärts und Spiegeln gehen nur auf Videospuren.",
                            "Reverse and mirror only work on video tracks."))
    src = clip_source(c)
    media = _media(p, src)
    if media["kind"] != "video" or not media.get("duration"):
        raise StudioError(t("Rückwärts und Spiegeln gehen nur bei Videoclips.",
                            "Reverse and mirror only work on video clips."))
    new_id = _derived_media(p, src, rev, mir)
    if rev != bool(c.get("reverse")):
        dur = media["duration"]
        c["in"], c["out"] = max(0, dur - c["out"]), dur - c["in"]
        if c.get("scale_keys"):
            c["scale_keys"] = sorted(({**k, "at": max(0, dur - k["at"])} for k in c["scale_keys"]),
                                     key=lambda k: k["at"])
    if mir != bool(c.get("mirror")) and c.get("anchor"):
        c["anchor"] = [round(1.0 - float(c["anchor"][0]), 4), c["anchor"][1]]
    c["asset_id"] = new_id
    _media(p, new_id)
    if rev or mir:
        c["source_asset_id"], c["reverse"], c["mirror"] = src, rev, mir
    else:
        for k in ("source_asset_id", "reverse", "mirror"):
            c.pop(k, None)


@command("clip.update", "Clip ändern: id, gain_db, muted, transition (Übergang am Anfang: {kind: dissolve|dip_black|"
         "dip_white|wipe, duration/duration_s} oder null), speed (0.1 bis 10, 1.0 = 100 %) mit overlap "
         "(clamp|ripple|overwrite), falls der längere Clip an den nächsten stößt; Videospuren auch scale (0.1 bis 8, "
         "1.0 = 100 %, gilt ohne Keyframes), anchor [x, y] (Fokuspunkt 0 bis 1, Vorgabe Mitte), scale_keys "
         "(alle Keyframes neu: [{at/at_s Medienzeit, value}], [] löscht sie), reverse (rückwärts abspielen, Bild und "
         "Ton) und mirror (waagerecht spiegeln), je true/false; beide rechnen einmal eine abgeleitete Datei samt "
         "verlustfreier Kopie (seit 1.9.0)")
def _clip_update(p: dict[str, Any], a: dict[str, Any]) -> None:
    c = _find(p["clips"], a.get("id", ""), t("Clip", "clip"))
    if "gain_db" in a:
        c["gain_db"] = max(-60.0, min(12.0, float(a["gain_db"])))
    if "muted" in a:
        c["muted"] = bool(a["muted"])
    _apply_flip(p, c, a)
    _apply_scale(p, c, a)
    if "speed" in a:
        _set_speed(p, c, a["speed"], a.get("overlap"))
    if "transition" in a:
        c["transition"] = _transition(p, c, a["transition"])
    elif c.get("transition"):  # die Länge kann sich geändert haben
        c["transition"]["duration"] = min(c["transition"]["duration"], clip_length(c))


@command("clip.detach_audio", "Ton trennen: id oder ids von Videoclips mit Ton. Der Ton kommt als eigener Clip mit "
         "derselben Lage, In/Out, Geschwindigkeit und Lautstärke auf die erste Tonspur, die dort frei ist (sonst eine "
         "neue), und der Videoclip wird stumm. Danach lässt sich der Ton für sich schneiden, verschieben und mischen; "
         "clip.link verknüpft beide wieder")
def _clip_detach_audio(p: dict[str, Any], a: dict[str, Any]) -> dict[str, list[str]]:
    # Nutzer 3.12.2026: „audio Spur aus dem generiertem video im edit trennen und bearbeiten können, rechtsklick auf den
    # video klip und trennen“. Wie FilmCraft „Unlink“; dort liegen Bild und Ton von Anfang an auf eigenen Spuren.
    ids = list(dict.fromkeys(a.get("ids") or ([a["id"]] if a.get("id") else [])))
    if not ids:
        raise StudioError(t("id oder ids fehlt.", "id or ids is missing."))
    new_ids = []
    for clip_id in ids:
        c = _find(p["clips"], clip_id, t("Clip", "clip"))
        name = _clip_label(p, c)
        if _track(p, c["track"])["kind"] != "video":
            raise StudioError(t(f"„{name}“ liegt schon auf einer Tonspur.", f"“{name}” is already on an audio track."))
        media = _media(p, c["asset_id"])
        if media["kind"] != "video" or not media.get("audio"):
            raise StudioError(t(f"„{name}“ hat keinen Ton.", f"“{name}” has no sound."))
        if c.get("muted"):
            raise StudioError(t(f"„{name}“ ist stumm geschaltet: erst „Ton an“, dann trennen.",
                                f"“{name}” is muted: unmute it first, then detach."))
        start, end = c["start"], clip_end(c)
        track = next((tr["id"] for tr in _tracks_of(p, "audio")
                      if not any(o["track"] == tr["id"] and o["start"] < end and clip_end(o) > start for o in p["clips"])),
                     None)
        if track is None:
            track = _track_add(p, {"kind": "audio"})["id"]
        # detached_from (seit 1.8.1): Übernimmt die Szene später einen neuen Take, wechselt dieser Ton mit (_conform)
        audio = {"id": db.new_id("cl"), "track": track, "asset_id": c["asset_id"], "scene_id": None, "start": start,
                 "in": c["in"], "out": c["out"], "speed": c.get("speed", 1.0), "gain_db": c.get("gain_db", 0.0),
                 "muted": False, "transition": None, "detached_from": c["id"]}
        p["clips"].append(audio)
        c["muted"] = True
        new_ids.append(audio["id"])
    p["clips"].sort(key=lambda x: (x["track"], x["start"]))
    return {"ids": new_ids}


@command("clip.link", "Clips verknüpfen oder die Verknüpfung aufheben: ids. Verknüpfte Clips verschieben, löschen und "
         "schneiden sich gemeinsam. unlink=true hebt die Verknüpfung auf; ohne Angabe schaltet es um wie FilmCraft "
         "(alle schon in einer Gruppe: aufheben, sonst verknüpfen)")
def _clip_link(p: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    # Nutzer 3.12.2026: „wenn ich mehrere elemente ausgewählt habe wie ein video klip und ein paar audio clips, dann
    # bietet es mir an die zu kombinieren“
    ids = list(dict.fromkeys(a.get("ids") or ([a["id"]] if a.get("id") else [])))
    clips = [_find(p["clips"], i, t("Clip", "clip")) for i in ids]
    links = {c.get("link") for c in clips}
    unlink = a.get("unlink")
    if unlink is None:
        unlink = len(links) == 1 and None not in links
    if unlink:
        groups = {c["link"] for c in clips if c.get("link")}
        for c in p["clips"]:
            if c.get("link") in groups:
                del c["link"]
        return {"link": None}
    if len(clips) < 2:
        raise StudioError(t("Zum Verknüpfen mindestens zwei Clips auswählen.", "Select at least two clips to link."))
    link = db.new_id("lk")
    members = set(_linked(p, ids))  # ganze Gruppen zusammenführen, keine zerfällt halb
    for c in p["clips"]:
        if c["id"] in members:
            c["link"] = link
    return {"link": link}


@command("clip.key", "Keyframe der Skalierung: id und at/at_s (Position auf der Zeitleiste) mit value (0.1 bis 8, "
         "1.0 = 100 %) setzt oder ersetzt ihn, mit delete=true löscht ihn; clear=true löscht alle Keyframes des Clips")
def _clip_key(p: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    c = _find(p["clips"], a.get("id", ""), t("Clip", "clip"))
    if _track(p, c["track"])["kind"] != "video":
        raise StudioError(t("Skalieren geht nur auf Videospuren.", "Scaling only works on video tracks."))
    keys = list(c.get("scale_keys") or [])
    if a.get("clear"):
        c["scale_keys"] = []
        return {"keys": 0}
    at = _time(a, "at")
    if at is None or not c["start"] <= at <= clip_end(c):
        raise StudioError(t("at oder at_s muss im Clip liegen.", "at or at_s must lie inside the clip."))
    media = _media_at(c, at - c["start"])
    near = int(round(frame_ticks(p) * clip_speed(c) / 2))  # innerhalb eines halben Bildes gilt als derselbe
    keys = [k for k in keys if abs(k["at"] - media) > near]
    if not a.get("delete"):
        keys.append({"at": media, "value": _check_scale(a.get("value", clip_scale_at(c, media)))})
    c["scale_keys"] = sorted(keys, key=lambda k: k["at"])
    return {"keys": len(c["scale_keys"]), "at": media}


# ------------------------------------------------------- Köpfe in der Überblendung angleichen (seit 1.1.0)

def _fit_point(x: float, y: float, vw: int, vh: int, width: int, height: int) -> tuple[float, float]:
    """Punkt im Video (Pixel) ins Projektbild, wie studio_render.fit: füllend bei fast gleichem Seitenverhältnis
    (5 %), sonst einpassend, mittig."""
    cover = abs((vw / vh) / (width / height) - 1.0) <= 0.05
    s = (max if cover else min)(width / vw, height / vh)
    return x * s + (width - round(vw * s)) / 2, y * s + (height - round(vh * s)) / 2


def _align_plan(rows: list[tuple[int, tuple[float, float], tuple[float, float]]], n: int, width: int,
                height: int) -> dict[str, Any]:
    """Verschiebung des auslaufenden Kopfes (Augenmitte) über die Überblendung, kleinste Zoom-Rampe dafür.
    Befund: Die doppelten Augen kamen vom Auseinanderlaufen (ein Kopf +15 px nach rechts, der andere −25 px nach
    links), nicht von der Größe (~4 %). Gewicht je Bild: wie sichtbar der Doppel ist (Mitte am
    stärksten). Der Anker liegt vom Kopf aus entgegen der Verschiebung am Bildrand: längster Hebel, kleinster Zoom; ein
    Bildpunkt X landet bei A + s (X − A), s wächst linear von 1 auf 1 + c."""
    wts = [min(k / n, 1 - k / n) + 0.05 for k, _, _ in rows]
    fk = [k / n for k, _, _ in rows]
    den = sum(w * f * f for w, f in zip(wts, fk))
    if den <= 0:
        raise StudioError(t("Zu wenige Bilder mit Augen in beiden Clips.", "Too few frames with eyes in both clips."))
    vx = sum(w * f * (pb[0] - pa[0]) for w, f, (_, pa, pb) in zip(wts, fk, rows)) / den
    vy = sum(w * f * (pb[1] - pa[1]) for w, f, (_, pa, pb) in zip(wts, fk, rows)) / den
    sw = sum(wts)
    px = sum(w * pa[0] for w, (_, pa, _) in zip(wts, rows)) / sw
    py = sum(w * pa[1] for w, (_, pa, _) in zip(wts, rows)) / sw
    before = sum(w * math.hypot(pb[0] - pa[0], pb[1] - pa[1]) for w, (_, pa, pb) in zip(wts, rows)) / sw
    mag = math.hypot(vx, vy)
    if mag < 2.0:
        raise StudioError(t(f"Die Köpfe liegen in der Überblendung schon übereinander (im Mittel {before:.0f} px).",
                            f"The heads already line up in the crossfade ({before:.0f} px on average)."))
    ux, uy = -vx / mag, -vy / mag
    reach = [(width - px) / ux if ux > 1e-9 else -px / ux if ux < -1e-9 else math.inf,
             (height - py) / uy if uy > 1e-9 else -py / uy if uy < -1e-9 else math.inf]
    dist = max(1.0, min(reach))
    c = min(0.2, mag / dist)  # (s − 1) · Abstand = Verschiebung; über 20 % Zoom nur teilweise
    ax, ay = px + ux * dist, py + uy * dist
    after = 0.0
    for w, f, (_, pa, pb) in zip(wts, fk, rows):
        s = 1 + c * f
        after += w * math.hypot(pb[0] - (ax + s * (pa[0] - ax)), pb[1] - (ay + s * (pa[1] - ay)))
    return {"anchor": [round(min(1.0, max(0.0, ax / width)), 4), round(min(1.0, max(0.0, ay / height)), 4)],
            "scale": round(1 + c, 4), "before_px": round(before, 1), "after_px": round(after / sw, 1),
            "frames": len(rows)}


@command("clip.align_faces", "Köpfe in der Überblendung angleichen (seit 1.1.0): id des einlaufenden Clips mit "
         "Überblendung am Anfang. Misst die Augen beider Clips über die Überblendung und setzt am auslaufenden Clip "
         "anchor (am Bildrand) und scale_keys hinter seinem Ende (1,0 → 1 + c), so dass sein Kopf mitwandert. Nicht "
         "für schon skalierte Clips")
def _clip_align_faces(p: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    c = _find(p["clips"], a.get("id", ""), t("Clip", "clip"))
    tr = c.get("transition") or {}
    if tr.get("kind") != "dissolve" or not tr.get("duration"):
        raise StudioError(t("Der Clip hat am Anfang keine Überblendung.", "The clip has no crossfade at its start."))
    if _track(p, c["track"])["kind"] != "video":
        raise StudioError(t("Nur auf Videospuren.", "Only on video tracks."))
    half = frame_ticks(p) // 2
    prev = next((x for x in p["clips"] if x is not c and x["track"] == c["track"]
                 and abs(clip_end(x) - c["start"]) <= half), None)
    if prev is None:
        raise StudioError(t("Direkt vor dem Clip liegt keiner, aus dem er überblendet.",
                            "No clip ends right where this one starts."))
    if prev.get("scale_keys") or float(prev.get("scale") or 1.0) != 1.0:  # ein Anker allein wirkt nicht
        raise StudioError(t("Der auslaufende Clip ist schon skaliert: erst seine Skalierung zurücksetzen.",
                            "The outgoing clip is already scaled: reset its scaling first."))
    width, height = int(p["settings"]["width"]), int(p["settings"]["height"])
    num, den = p["settings"]["fps"]
    dur = int(tr["duration"])
    n = max(4, round(dur / TICKS_PER_SECOND * num / den))
    sa, sb = clip_speed(prev), clip_speed(c)
    ta = [(prev["out"] + dur * sa * k / n) / TICKS_PER_SECOND for k in range(n + 1)]
    tb = [(c["in"] + dur * sb * k / n) / TICKS_PER_SECOND for k in range(n + 1)]
    from .face_fix import measure_eyes  # erst hier: face_fix zieht jobs und comfy nach
    try:
        ma, mb = measure_eyes(_source_path(prev["asset_id"]), ta), measure_eyes(_source_path(c["asset_id"]), tb)
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        raise StudioError(str(exc)) from None
    rows = []
    for k, (fa, fb) in enumerate(zip(ma["frames"], mb["frames"])):
        if fa.get("eyes") and fb.get("eyes"):
            rows.append((k, _fit_point(fa["eyes"][0], fa["eyes"][1], ma["width"], ma["height"], width, height),
                         _fit_point(fb["eyes"][0], fb["eyes"][1], mb["width"], mb["height"], width, height)))
    if len(rows) < 3:
        raise StudioError(t("Zu wenige Bilder, in denen beide Clips ein Gesicht mit Augen zeigen.",
                            "Too few frames in which both clips show a face with eyes."))
    plan = _align_plan(rows, n, width, height)
    _apply_scale(p, prev, {"anchor": plan["anchor"], "scale_keys": [
        {"at": prev["out"], "value": 1.0}, {"at": prev["out"] + round(dur * sa), "value": plan["scale"]}]})
    return {"clip": prev["id"], **plan}


# ---------------------------------------------------------------------------------------- Übernehmen

def _conform_targets(p: dict[str, Any]) -> dict[str, tuple[int, str]]:
    """Wohin das Übernehmen jede Szene legt: Platzieren-Marker (Vorgabe V2, sonst die oberste Spur), sonst an den
    Szenenanfang auf die Spur ihrer Bahn. Audio-Marker verschieben dabei die Ton-Szene an die Marke (in `p`).
    Sprecherzeilen zielen auf die Spur „Stimme“; fehlt sie, steht NEW_VOICE_TRACK da, angelegt wird sie erst für einen
    neuen Clip (_voice_track)."""
    scenes = {s["id"]: s for s in p["scenes"]}
    for m in p["markers"]:
        if m["kind"] == "audio" and m["params"].get("scene_id") in scenes:
            scenes[m["params"]["scene_id"]]["start"] = m["at"]
    voice = _voice_track_id(p) or NEW_VOICE_TRACK
    sfx = _lane_track_id(p, "sfx") or NEW_SFX_TRACK
    targets = {s["id"]: (s["start"], voice if s["lane"] == "voice" else sfx if s["lane"] == "sfx" else
                         _plain_track(p, LANE_TRACK[s["lane"]], "video" if s["lane"] == "video" else "audio"))
               for s in p["scenes"]}
    for m in p["markers"]:
        if m["kind"] == "place" and m["params"].get("scene_id") in scenes:
            targets[m["params"]["scene_id"]] = (m["at"], _track_or_highest(p, m["params"].get("track") or "V2", "video"))
    return targets


def _speaks(s: dict[str, Any]) -> bool:
    """Eine Videoszene, die den Satz einer Sprecher-Szene als Ton nimmt (params.audio_from, seit 0.5.24). Nur mit
    LTX-2.5 und LongCat (_hears): Nach dem Wechsel auf ein anderes Modell bleibt die Angabe stehen, wirkt aber nicht
    (_job_request), und der Satz kommt beim Übernehmen wieder als eigener Clip auf die Spur „Stimme“."""
    return (s["lane"] == "video" and s.get("kind") == "video" and bool((s.get("params") or {}).get("audio_from"))
            and _hears(_known_model(s.get("model_id"), "video")))


def _own_sound(s: dict[str, Any]) -> bool:
    """Eine Videoszene mit vorgegebenem Ton (params.audio_asset_id, etwa ein abgenommener Satz; LTX-2.5 und LongCat)."""
    return (s["lane"] == "video" and s.get("kind") == "video" and bool((s.get("params") or {}).get("audio_asset_id"))
            and not _speaks(s) and not _sings(s) and _hears(_known_model(s.get("model_id"), "video")))


def _own_sound_s(p: dict[str, Any], s: dict[str, Any]) -> float:
    """Länge des vorgegebenen Tons in Sekunden; 0.0 ohne oder solange sie nicht gemessen ist (scene.add und scene.update
    messen beim Setzen, Anzeigen lesen nur)."""
    media = (p.get("media") or {}).get(s["params"]["audio_asset_id"]) if _own_sound(s) else None
    return round(seconds(media["duration"]), 2) if media and media.get("duration") else 0.0


def _sings(s: dict[str, Any]) -> bool:
    """Eine Videoszene, die dem Song folgt (params.song_sync, seit 1.9.3, nur LTX-2.5): Sie bekommt den Song an ihrer
    Stelle samt Vorlauf als Ton, Lippen und Bewegung folgen ihm; im Schnitt liegt ihr Clip stumm über dem Song."""
    return (s["lane"] == "video" and s.get("kind") == "video" and bool((s.get("params") or {}).get("song_sync"))
            and _ltx25(_known_model(s.get("model_id"), "video")))


def _song_at(p: dict[str, Any], at: int) -> dict[str, Any] | None:
    """Der Audioclip, der bei `at` (Ticks) läuft: Tonspuren der Reihe nach (A1 zuerst), zuerst reines Ton-Material (der
    Song eines Musikvideos), sonst der Ton eines Videos auf einer Tonspur (seit 1.9.3: Originalton einer Dialogszene, per
    „Ton trennen“ aus einer MOV-Aufnahme; ein Tester wollte die Lippen auf die unveränderte Aufnahme legen). Sprecher und
    Geräusche aus Szenen sind nie der Song (seit 1.9.16; Song.tsx canBeSong)."""
    fallback = None
    spoken = {s["id"] for s in p.get("scenes") or [] if s.get("lane") in ("voice", "sfx")}
    for tr in p["tracks"]:
        if tr["kind"] != "audio":
            continue
        for c in p["clips"]:
            if c["track"] == tr["id"] and c["start"] <= at < clip_end(c) and c.get("scene_id") not in spoken:
                try:
                    m = _media(p, c["asset_id"])
                except StudioError:
                    continue
                if m["kind"] == "audio":
                    return c
                if m["kind"] == "video" and m.get("audio") and fallback is None and not c.get("muted"):
                    fallback = c
    return fallback


def _song_excerpt(p: dict[str, Any], s: dict[str, Any], at: int, seconds: float) -> str:
    """Ausschnitt des Songs ab `at` (Zeitleiste, Ticks; vor dem Songanfang Stille) für `seconds` als WAV im Projektordner
    (seit 1.9.3). Der Song ist der Audioclip, der beim Anfang der Szene läuft."""
    song = _song_at(p, s["start"])
    if song is None:
        raise StudioError(t("„Lippensynchron zum Song“ braucht den Song als Audioclip auf einer Tonspur an der Stelle "
                            "der Szene (Song in die Medien laden und auf A1 ziehen).",
                            "“Lip sync to the song” needs the song as an audio clip on a sound track where the scene "
                            "is (load the song into the media and drag it onto A1)."))
    start_s = _media_at(song, at - song["start"]) / TICKS_PER_SECOND
    # „nur Begleitung“ (song_sync = "backing"): derselbe Ausschnitt aus dem Song ohne Gesang, damit keine fremden
    # Münder mitsingen (Music Clip: Gesangseinstellungen den Song, alle übrigen das Instrumental)
    backing = (s.get("params") or {}).get("song_sync") == "backing"
    source = song["asset_id"]
    if backing:
        from . import music_video
        source = music_video.backing_of(song["asset_id"]) or ""
        if not source:
            raise StudioError(t("Für „nur Begleitung“ fehlt der Song ohne Gesang: in den Projekteinstellungen unter "
                                "„Musikvideo“ auf „Gesang trennen“ (rund 1 min).",
                                "“Backing only” needs the song without vocals: in the project settings under “Music "
                                "video”, click “Separate the vocals” (about 1 min)."))
    folder = project_folder(p)
    name = f"{folder}/{db.new_id('song')}.wav" if folder else f"{db.new_id('song')}.wav"
    script = Path(__file__).with_name("music_tools.py")
    proc = subprocess.run([str(comfy.comfy_python()), "-I", str(script), "excerpt", str(_source_path(source)),
                           str(config.ASSET_DIR / name), f"{start_s:.4f}", f"{seconds:.4f}"], capture_output=True,
                          text=True, errors="replace", timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode != 0:
        raise StudioError(t("Den Song-Ausschnitt konnte ich nicht schneiden.", "Could not cut the song excerpt.")
                          + f" {(proc.stderr or '')[-300:]}")
    label = (t(f"Begleitung für „{s.get('title') or ''}“ ab {start_s:.2f} s",
               f"Backing for \"{s.get('title') or ''}\" from {start_s:.2f} s") if backing else
             t(f"Song für „{s.get('title') or ''}“ ab {start_s:.2f} s",
               f"Song for \"{s.get('title') or ''}\" from {start_s:.2f} s"))
    badge = _publish_badge_model([song["asset_id"]])
    meta = {"song_excerpt_of": song["asset_id"], "song_from_s": round(start_s, 3), "duration_s": round(seconds, 3),
            "studio_scene": s["id"], **({"backing": True} if backing else {}), **({"badge_model": badge} if badge else {})}
    return db.create_asset(kind="upload", filename=name, prompt=label, model_id=badge, meta=meta).id


def _clip_length_for(p: dict[str, Any], s: dict[str, Any], start: int, at: int) -> int:
    """Länge des Clips einer Szene auf der Zeitleiste: bis zum Szenenende. Spricht die Szene einen Satz, der länger ist
    als sie, ist ihr Take länger (jobs: das Video folgt dem Ton); dann so lang wie der Take (docs/STUDIO.md: „the clip
    gets the line's length“; bis 0.5.30 endete der Satz im Schnitt mitten im Wort)."""
    length = start + s["duration"] - at
    if _speaks(s):
        try:
            media = _media(p, s["take"])
        except StudioError:
            return length
        if media["kind"] == "video" and media["duration"]:
            # meta.lip_delay_ms (seit 1.11.0): So viel länger rechnet LTX, damit die letzte Silbe noch zu den Lippen kommt. Im
            # Schnitt bleibt es Reserve, sonst schöbe jeder gesprochene Satz die nächste Szene weiter
            spare = ticks(float(_timing_meta(s["take"], ("lead_in_s", "lip_delay_ms")).get("lip_delay_ms") or 0) / 1000)
            length = max(length, int(media["duration"]) - _lead_ticks(s["take"]) - spare)
    return length


def _follows_take(s: dict[str, Any]) -> bool:
    """Szenen, deren Länge ihr Take bestimmt: Sprecher, Musik, Geräusche und Videos, die einen Satz sprechen."""
    return s["lane"] != "video" or _speaks(s)


def _refit(p: dict[str, Any], s: dict[str, Any], start: int, c: dict[str, Any]) -> tuple[int, int]:
    """Länge, die ein unveränderter Clip mit dem neuen Take bekommt, und die Länge, die der Take bräuchte (Ticks). Er
    wächst höchstens bis zum nächsten Clip seiner Spur."""
    want = _clip_length_for(p, s, start, _chain_start(p, c["track"], s["take"], start))
    after = min((d["start"] for d in p["clips"] if d["track"] == c["track"] and d["start"] > c["start"]), default=None)
    room = want if after is None else max(after - c["start"], clip_length(c))
    return min(want, room), want


def _timing_meta(asset_id: str | None, keys: tuple[str, ...] = ("lead_in_s",)) -> dict[str, Any]:
    """Angaben zur Zeitleiste eines Takes: seine Meta, oder bei einer Nachbearbeitung ohne eigenen Vorlauf (Gesicht
    nachrechnen, Produktdruck, Hochskalieren) die der Herkunft, solange die Bildzahl gleich bleibt. Bis 1.9.5 erbten
    Nachbearbeitungen meta.lead_in_s nicht: Das Übernehmen setzte ihren Einstieg um den Vorlauf früher (Shorts
    12.12.2026: 15 Clips von 1,333 auf 0 s, das stehende Startbild im Schnitt, der Song 1,33 s daneben)."""
    return clip_info.timing_meta(asset_id, keys) if asset_id else {}


def _lead_ticks(asset_id: str | None) -> int:
    """Vorlauf eines Takes (seit 1.9.2, meta.lead_in_s): so viel überspringt der Schnitt am Anfang. Bei einem Upload ohne
    Vorlauf sein erstes Bild (meta.first_s, main._measured): Manche MP4 beginnen ein, zwei Bilder nach null."""
    lead = float(_timing_meta(asset_id).get("lead_in_s") or 0.0)
    if lead <= 0 and asset_id and (own := db.get_asset(asset_id)) is not None:
        lead = float((own.meta or {}).get("first_s") or 0.0)
    return ticks(lead) if lead > 0 else 0


def _double_lead_s(asset_id: str | None) -> float:
    """Vorlauf, den ein Song-Take aus 1.9.3/1.9.4 doppelt bekam (seit 1.9.5 behoben, jobs audio_lead_included): Der
    Songausschnitt enthielt den Vorlauf schon, der Auftrag setzte trotzdem Stille davor, das Video ist um den Vorlauf
    länger als der Ausschnitt und der Song darin um ihn verschoben. 0.0 für alle anderen Takes. edit.song_sync sucht bei
    solchen zusätzlich um diesen Versatz (sein Fenster ±1 s reicht für 1,33 s nicht). Nachbearbeitungen mit gleicher
    Bildzahl tragen den Ton ihrer Herkunft und zählen wie sie."""
    meta = _timing_meta(asset_id, ("lead_in_s", "audio_asset_id"))
    lead = float(meta.get("lead_in_s") or 0.0)
    excerpt = db.get_asset(meta["audio_asset_id"]) if lead > 0 and meta.get("audio_asset_id") else None
    em = (excerpt.meta if excerpt is not None else None) or {}
    if not em.get("song_excerpt_of") or not em.get("duration_s") or not meta.get("duration_s"):
        return 0.0
    return round(lead, 4) if float(meta["duration_s"]) - float(em["duration_s"]) >= lead - 0.05 else 0.0


def _brief(text: Any, limit: int = 40) -> str:
    """Kurzer Titel aus einem Prompt (seit 1.12.4): am Wortende gekürzt, mit Auslassungspunkten statt mitten im Wort."""
    line = " ".join(str(text or "").split())
    if len(line) <= limit:
        return line
    cut = line.rfind(" ", 0, limit + 1)
    return line[:cut if cut >= limit // 2 else limit].rstrip(" ,.;:-–") + "…"


def _conform_order(p: dict[str, Any], targets: dict[str, tuple[int, str]]) -> list[dict[str, Any]]:
    """Reihenfolge, in der das Übernehmen neue Clips legt (_conform, der Plan rechnet in derselben). Takes mit
    übernommenem Anfang (Latent-Kette) zuletzt und nach Zeit: Ihre Vorlage liegt dann schon im Schnitt, und eine später
    gelegte Vorlage überdeckt ihren Anfang nicht. Videos, die einen Satz sprechen, nach den übrigen: Ist der Satz länger
    als die Szene, überdeckt ihr Clip den Anfang der nächsten Szene, statt dass deren Clip den Satz abschneidet."""
    chained = {s["id"] for s in p["scenes"] if s.get("take") and _carry_ticks(s["take"])}
    speaking = {s["id"] for s in p["scenes"] if _speaks(s)}
    return sorted(p["scenes"], key=lambda s: (s["id"] in chained, s["id"] in speaking,
                                              targets[s["id"]][0] if s["id"] in chained else 0))


def conform_plan(p: dict[str, Any]) -> dict[str, Any]:
    """Was „Übernehmen“ täte, ohne etwas zu ändern (Nutzer 27.10.2026: „es soll erkennen, wenn die Clips schon
    generiert worden sind … ich kann mit der Checkbox wählen, welche überschrieben werden“).

    Je Szene mit Take ein Eintrag: `create` (noch kein verbundener Clip; `overlaps` nennt die Clips, die er überdecken
    würde, `in_edit`, wenn der Take schon als Clip im Schnitt liegt), `replace` (verbundene Clips bekommen den neuen
    Take; `edited`, wenn ihre Länge nicht mehr der Szene entspricht oder sie geschnitten sind) oder `same`. `default`
    ist der Vorschlag für das Häkchen."""
    q = copy.deepcopy(p)
    targets = _conform_targets(q)
    voice_before = _voice_track_id(q)
    sfx_before = _lane_track_id(q, "sfx")
    in_edit = {c["asset_id"] for c in q["clips"]} | {clip_source(c) for c in q["clips"]}  # auch rückwärts (1.9.0)
    items, without = [], 0
    spoken = _spoken_in_video(q)
    # Wie _conform: in dessen Reihenfolge, und neue Clips aus diesem Übernehmen zählen für die folgenden mit (dort liegen
    # sie dann schon im Schnitt). Sonst meldete der Plan „keine Überdeckung“, und _conform übersprang die Szene doch,
    # etwa den nächsten Sprechersatz, wenn der vorige länger geworden ist.
    created: list[dict[str, Any]] = []
    for s in _conform_order(q, targets):
        if s["id"] in spoken and not any(c.get("scene_id") == s["id"] for c in q["clips"]):
            continue  # klingt schon im Video (params.audio_from einer Videoszene)
        if not s.get("take"):
            without += 1
            continue
        start, track = targets[s["id"]]
        linked = [c for c in q["clips"] if c.get("scene_id") == s["id"]]
        if not linked and track in (NEW_VOICE_TRACK, NEW_SFX_TRACK):
            # in der Kopie: die Spur, die das Übernehmen anlegen würde
            track = _lane_track(q, "voice" if track == NEW_VOICE_TRACK else "sfx")
        before = voice_before if s["lane"] == "voice" else sfx_before
        base = {"scene_id": s["id"], "title": s.get("title") or _brief(s.get("prompt")) or s["id"],
                "lane": s["lane"], "track": track, **_track_info(q, track, new=before is None)}
        if linked:
            changed = any(clip_source(c) != s["take"] for c in linked)
            edited = len(linked) > 1 or not _untouched(q, s, start, linked[0])
            fit = {}
            if changed and not edited and _follows_take(s):  # neuer Satz, neue Länge (_swap_take)
                length, want = _refit(q, s, start, linked[0])
                if abs(length - clip_length(linked[0])) > frame_ticks(q):
                    fit["new_length_s"] = round(seconds(length), 3)
                if want - length > frame_ticks(q):  # der nächste Clip beginnt vorher
                    fit["cut_s"] = round(seconds(want - length), 3)
            items.append({**{k: v for k, v in base.items() if not k.startswith("track")}, **fit,
                          **_track_info(q, linked[0]["track"]),
                          "action": "replace" if changed else "same", "clip_ids": [c["id"] for c in linked],
                          "track": linked[0]["track"], "start_s": round(seconds(linked[0]["start"]), 3),
                          "length_s": round(seconds(sum(clip_length(c) for c in linked)), 3),
                          "scene_s": round(seconds(s["duration"]), 3), "edited": edited,
                          "default": changed and not edited})
            continue
        try:
            at, skip = _chain_place({**q, "clips": q["clips"] + created}, track, s["take"], start)
            clip = _new_clip(q, track, s["take"], at, _clip_length_for(q, s, start, at), _lead_ticks(s["take"]) + skip,
                             s["id"])
        except StudioError as exc:
            items.append({**base, "action": "error", "error": str(exc), "default": False})
            continue
        # wie in _conform: die gewollte Überlappung einer Latent-Kette vor dem Szenenanfang ist kein Überdecken
        overlaps = [{"clip_id": c["id"], "title": _clip_label(q, c),
                     "seconds": round(seconds(min(clip_end(c), clip_end(clip)) - max(c["start"], start)), 3)}
                    for c in q["clips"] + created
                    if c["track"] == track and c["start"] < clip_end(clip) and clip_end(c) > start]
        # Spricht das Video einen Satz, der länger ist als die Szene, soll es den Anfang der nächsten neuen Szene
        # überdecken (_conform_order): dafür ist das Häkchen vorgewählt, für Vorhandenes im Schnitt nicht
        own = {c["id"] for c in created}
        over_new_only = bool(overlaps) and _speaks(s) and all(o["clip_id"] in own for o in overlaps)
        created.append(clip)
        dup = s["take"] in in_edit
        items.append({**base, "action": "create", "start_s": round(seconds(start), 3),
                      "length_s": round(seconds(clip_length(clip)), 3), "overlaps": overlaps, "in_edit": dup,
                      "default": (not overlaps or over_new_only) and not dup})
    order = {s["id"]: i for i, s in enumerate(q["scenes"])}
    items.sort(key=lambda it: order.get(it["scene_id"], 0))  # angezeigt in der Reihenfolge der Szenen
    transitions = sum(1 for m in q["markers"] if m["kind"] == "transition")
    return {"items": items, "without_take": without, "transition_markers": transitions,
            "spoken_in_video": len([x for x in spoken if not any(c.get("scene_id") == x for c in q["clips"])])}


def _swap_take(p: dict[str, Any], s: dict[str, Any], linked: list[dict[str, Any]], start: int | None = None) -> int:
    """Clips einer Szene im Schnitt auf ihren gewählten Take umstellen; Schnitt, Länge und Effekte bleiben. Mit `start`
    (Übernehmen) bekommt ein unveränderter Sprechersatz die Länge des neuen Takes: Bis 1.9.15 behielt er die alte, und
    ein länger gesprochener Satz brach im Schnitt mitten im Wort ab."""
    updated = 0
    for c in linked:
        if clip_source(c) != s["take"]:
            media = _media(p, s["take"])
            carry_was, carry = _carry_ticks(clip_source(c)), _carry_ticks(s["take"])
            lead_was = _lead_ticks(clip_source(c))
            fresh = (start is not None and len(linked) == 1 and _follows_take(s) and clip_speed(c) == 1.0
                     and not c.get("reverse") and not c.get("mirror") and _untouched(p, s, start, c)
                     and _carry_ticks(clip_source(c)) == _carry_ticks(s["take"]))
            was = (c["in"], c["out"])
            # Vorlauf (seit 1.9.2): Der Einstieg rückt um den Unterschied der Vorläufe von altem und neuem Take,
            # der eigene Schnitt (später einsteigen, früher enden) und die Länge im Schnitt bleiben
            shift = 0 if c.get("reverse") or media["kind"] != "video" else (
                _lead_ticks(s["take"]) - _lead_ticks(clip_source(c)))
            c["asset_id"] = s["take"]
            if c.get("reverse") or c.get("mirror"):  # seit 1.9.0: der neue Take läuft genauso
                c["source_asset_id"] = s["take"]
                c["asset_id"] = _derived_media(p, s["take"], bool(c.get("reverse")), bool(c.get("mirror")))
            if carry != carry_was and media["kind"] == "video" and not c.get("reverse") and not c.get("mirror"):
                updated += 1 + _swap_chained(p, c, media, lead_was + carry_was, _lead_ticks(s["take"]) + carry, carry_was, carry)
                continue
            moved = max(0, c["in"] + shift) - c["in"]
            c["in"] += moved
            c["out"] += moved
            if fresh:
                c["out"] = c["in"] + _refit(p, s, start, c)[0]
                c.pop("laid", None)
            if media["kind"] != "image" and media["duration"]:
                c["out"] = min(c["out"], media["duration"])
                c["in"] = min(c["in"], max(0, c["out"] - frame_ticks(p)))
            updated += 1
            # Abgetrennter Ton dieses Clips (seit 1.8.1) wechselt mit, Lautstärke und eigener Schnitt bleiben;
            # vorher lief der alte Satz unter dem neuen Bild. Hat der neue Take keinen Ton, bleibt der alte.
            if media["kind"] == "video" and media.get("audio"):
                for d in p["clips"]:
                    # c["asset_id"]: bei „Rückwärts“ die umgedrehte Datei, deren Ton mit umgedreht ist
                    if d.get("detached_from") == c["id"] and d["asset_id"] != c["asset_id"]:
                        d["asset_id"] = c["asset_id"]
                        if fresh and (d["in"], d["out"]) == was:  # gleicher Schnitt wie das Bild: wächst mit
                            d["in"], d["out"] = c["in"], c["out"]
                            updated += 1
                            continue
                        d_moved = max(0, d["in"] + moved) - d["in"]  # synchron mit dem Bild
                        d["in"] += d_moved
                        d["out"] += d_moved
                        if media["duration"]:
                            d["out"] = min(d["out"], media["duration"])
                            d["in"] = min(d["in"], max(0, d["out"] - frame_ticks(p)))
                        updated += 1
    return updated


def _swap_chained(p: dict[str, Any], c: dict[str, Any], media: dict[str, Any], zero_was: int, zero: int, carry_was: int,
                  carry: int) -> int:
    """Take-Tausch, bei dem sich der übernommene Anfang ändert (Anschluss nachträglich gesetzt oder gelöst, seit 1.10.0).
    zero: wo im Take die Szene beginnt (Vorlauf plus übernommene Bilder). Jedes Bild bleibt an seiner Stelle der Szene; zeigte
    der Clip übernommene Bilder vor dem Szenenanfang, die der neue Take nicht hat, beginnt er später und der Clip davor
    bekommt sein Ende zurück. Bis 1.9.16 lief die letzte Sekunde der Vorlage nach einem gesetzten Anschluss zweimal, nach
    einem gelösten fehlte die letzte Sekunde der Szene. Liefert, wie viele abgetrennte Tonclips mitgegangen sind."""
    speed = clip_speed(c)
    was = (c["start"], c["in"], c["out"])
    before = min(max(0, zero_was - c["in"]), carry_was)  # so viele übernommene Bilder zeigt er vor dem Szenenanfang
    cut = before - min(before, carry)
    gap = int(round(cut / speed))
    c["in"] = max(0, c["in"] + zero - zero_was + cut)
    c["out"] += zero - zero_was
    c["start"] += gap
    if media.get("duration"):
        c["out"] = min(c["out"], media["duration"])
    c["out"] = max(c["out"], c["in"] + frame_ticks(p))
    if gap:
        if (c.get("transition") or {}).get("kind") == "dissolve" and c["transition"]["duration"] <= carry_was:
            c["transition"] = {**c["transition"], "duration": carry} if carry else None
        for d in p["clips"]:
            if d is not c and d["track"] == c["track"] and clip_end(d) == was[0]:
                room = _media(p, d["asset_id"])
                more = d["out"] + int(round(gap * clip_speed(d)))
                d["out"] = more if room["kind"] == "image" or not room.get("duration") else min(more, max(d["out"], room["duration"]))
    count = 0
    for d in p["clips"]:
        if d.get("detached_from") == c["id"] and d["asset_id"] != c["asset_id"] and media.get("audio"):
            d["asset_id"] = c["asset_id"]
            if (d["start"], d["in"], d["out"]) == was:
                d["start"], d["in"], d["out"] = c["start"], c["in"], c["out"]
            else:  # eigener Schnitt: gleicher Inhalt an gleicher Stelle
                d["in"] = max(0, d["in"] + zero - zero_was)
                d["out"] = max(d["out"] + zero - zero_was, d["in"] + frame_ticks(p))
                if media.get("duration"):
                    d["out"] = min(d["out"], media["duration"])
            count += 1
    return count


def _join_chain(p: dict[str, Any], s: dict[str, Any], c: dict[str, Any], start: int) -> bool:
    """Ein unveränderter Clip, dessen neuer Take an die Szene davor anschließt: liegen wie ein neu gelegter, also mit der
    Überblendung über die übernommenen Bilder. False, wenn seine Vorlage nicht direkt davor liegt (harter Einstieg bleibt)."""
    if any(d.get("detached_from") == c["id"] for d in p["clips"]):
        return False  # abgetrennter Ton: Während der Überblendung fehlte er
    others = {**p, "clips": [d for d in p["clips"] if d is not c]}
    at, skip = _chain_place(others, c["track"], s["take"], start)
    if skip or at >= c["start"]:
        return False
    end = clip_end(c)
    c["in"], c["start"] = _lead_ticks(s["take"]), at
    c["out"] = min(c["in"] + end - at, _media(p, s["take"])["duration"] or c["out"])
    _overwrite(p, c)
    c["transition"] = {"kind": "dissolve", "duration": min(_carry_ticks(s["take"]), clip_length(c))}
    return True


@command("edit.conform", "Komposition übernehmen: legt die gewählten Takes in den Schnitt, tauscht neu erzeugtes "
         "Material in verbundenen Clips aus und wertet die Marker aus (place, transition, audio). Wahlweise nur "
         "scenes [ids]; neue Clips, die andere überdecken würden, dann nur für die Szenen in overwrite [ids]. "
         "Vorher zeigt GET /api/studio/projects/{id}/conform (MCP: studio_get mit conform_plan), was passieren würde")
def _conform(p: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    created = updated = transitions = 0
    only = set(a["scenes"]) if isinstance(a.get("scenes"), list) else None
    allowed = set(a.get("overwrite") or [])
    skipped: list[str] = []
    targets = _conform_targets(p)
    spoken = _spoken_in_video(p)
    for s in _conform_order(p, targets):  # Latent-Ketten und sprechende Videos zuletzt, wie im Plan
        if not s.get("take") or (only is not None and s["id"] not in only):
            continue
        start, track = targets[s["id"]]
        linked = [c for c in p["clips"] if c.get("scene_id") == s["id"]]
        if s["id"] in spoken and not linked:
            continue  # der Satz klingt schon im Video, das ihn als Ton nimmt (params.audio_from, seit 0.5.24)
        if linked:
            c = linked[0]
            joins = (len(linked) == 1 and _carry_ticks(s["take"]) and not _carry_ticks(clip_source(c)) and clip_speed(c) == 1.0
                     and not c.get("reverse") and not c.get("mirror") and _untouched(p, s, start, c))
            updated += _swap_take(p, s, linked, start)
            if joins and _join_chain(p, s, c, start):
                transitions += 1
            continue
        if track == NEW_VOICE_TRACK:
            track = _voice_track(p)  # erste Sprecherzeile im Schnitt: Spur „Stimme“ anlegen
        elif track == NEW_SFX_TRACK:
            track = _lane_track(p, "sfx")  # erstes Geräusch im Schnitt: Spur „Klang“ anlegen
        # Latent-Kette: Der Take beginnt mit der letzten Sekunde seiner Vorlage; er liegt um diese Bilder früher, der
        # Clip davor wird dort gekürzt und läuft unter einer Überblendung genau dieser Länge aus (studio_render).
        # Liegt dort eine andere Szene (Zwischenschnitt), steigt er stattdessen nach diesen Bildern ein (_chain_place).
        carry = _carry_ticks(s["take"])
        at, skip = _chain_place(p, track, s["take"], start)
        clip = _new_clip(p, track, s["take"], at, _clip_length_for(p, s, start, at), _lead_ticks(s["take"]) + skip, s["id"])
        if _sings(s):
            clip["muted"] = True  # sein Ton ist der nachgebaute Song; der echte läuft auf der Tonspur (seit 1.9.3)
        # Überdecken zählt erst ab dem Szenenanfang: die gewollte Überlappung ist kein Überschreiben
        covers = any(c["track"] == track and c["start"] < clip_end(clip) and clip_end(c) > start for c in p["clips"])
        if covers and only is not None and s["id"] not in allowed:
            skipped.append(s["id"])  # der Nutzer hat das Überschreiben hier nicht erlaubt
            continue
        p["clips"].append(clip)
        _overwrite(p, clip)
        if carry and not skip and any(c is not clip and c["track"] == track and clip_end(c) == clip["start"] for c in p["clips"]):
            clip["transition"] = {"kind": "dissolve", "duration": min(carry, clip_length(clip))}
            transitions += 1
        created += 1
    # Übergang-Marker: Überblendung auf den Clip, der dort (± eine halbe Sekunde) beginnt
    for m in p["markers"]:
        if m["kind"] == "transition" and _apply_transition_marker(p, m):
            transitions += 1
    p["clips"].sort(key=lambda c: (c["track"], c["start"]))
    return {"created": created, "updated": updated, "transitions": transitions, "skipped": skipped}


@command("edit.song_sync", "An den Song angleichen (seit 1.9.3): misst bei Videoclips mit eigenem Ton (ein Clip, der "
         "dem Song folgt, trägt ihn nachgebaut) den Versatz gegen den Song auf der Tonspur und rückt den Einstieg so, "
         "dass Lippen und Schläge auf dem Song sitzen; Start und Länge im Schnitt bleiben. clips [IDs]: genau diese; "
         "ohne: alle, deren Einstieg noch vom Übernehmen stammt oder die schon angeglichen wurden (ein von Hand "
         "verschobener Einstieg, etwa auf die Handlung statt auf den Gesang, bleibt: skip own_in_point). min_ms "
         "(Vorgabe 21), min_score (0,8). Antwort: je Clip Versatz in ms und ob er gerückt wurde")
def _song_sync_cmd(p: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    only = set(a["clips"]) if isinstance(a.get("clips"), list) else None
    min_s = float(a.get("min_ms", 21)) / 1000.0
    min_score = float(a.get("min_score", 0.8))
    jobs: dict[str, dict[str, Any]] = {}
    report: dict[str, Any] = {}
    for c in p["clips"]:
        tr = next((x for x in p["tracks"] if x["id"] == c["track"]), None)
        if tr is None or tr["kind"] != "video" or (only is not None and c["id"] not in only):
            continue
        if c.get("reverse") or clip_speed(c) != 1.0:
            continue  # rückwärts oder mit Tempo passt der eigene Ton nicht mehr zur Zeitleiste
        try:
            m = _media(p, c["asset_id"])
        except StudioError:
            continue
        if m["kind"] != "video" or not m.get("audio"):
            continue
        song = _song_at(p, c["start"] + clip_length(c) // 2)
        if song is None:
            continue
        if only is None and not c.get("song_synced") and abs(c["in"] - _lead_ticks(clip_source(c))) > frame_ticks(p):
            # Einstieg von Hand gesetzt (Music Clip: Einstellungen ohne Gesang beginnen bewusst bei der Handlung);
            # ausdrücklich gewählt (clips) wird auch er angeglichen
            report[c["id"]] = {"lag_ms": None, "score": None, "skip": "own_in_point", "changed": False}
            continue
        job = jobs.setdefault(song["id"], {"song": str(_source_path(song["asset_id"])),
                                           "song_start_s": song["start"] / TICKS_PER_SECOND,
                                           "song_in_s": song["in"] / TICKS_PER_SECOND, "song_speed": clip_speed(song),
                                           "clips": []})
        job["clips"].append({"id": c["id"], "path": str(_source_path(c["asset_id"])), "start_s": c["start"] / TICKS_PER_SECOND,
                             "in_s": c["in"] / TICKS_PER_SECOND, "out_s": c["out"] / TICKS_PER_SECOND,
                             "alt_s": _double_lead_s(clip_source(c))})
    if not jobs:
        if report:
            return {"changed": 0, "clips": report}
        raise StudioError(t("Kein Videoclip mit eigenem Ton über einem Song auf einer Tonspur.",
                            "No video clip with its own sound over a song on a sound track."))
    script = Path(__file__).with_name("music_tools.py")
    changed = 0
    for job in jobs.values():
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(job, f)
            job_file = f.name
        try:
            proc = subprocess.run([str(comfy.comfy_python()), "-I", str(script), "sync", job_file], capture_output=True,
                                  text=True, errors="replace", timeout=1800, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        finally:
            Path(job_file).unlink(missing_ok=True)
        if proc.returncode != 0:
            raise StudioError(t("Messen gegen den Song ging nicht.", "Measuring against the song failed.")
                              + f" {(proc.stderr or '')[-300:]}")
        result = json.loads(proc.stdout.strip().splitlines()[-1])["clips"]
        for cid, r in result.items():
            c = _find(p["clips"], cid, t("Clip", "clip"))
            entry = {"lag_ms": round(1000 * r["lag_s"]) if "lag_s" in r else None, "score": r.get("score"),
                     "skip": r.get("skip"), "changed": False}
            if "lag_s" in r and abs(r["lag_s"]) > min_s and r["score"] >= min_score:
                media = _media(p, c["asset_id"])
                length = c["out"] - c["in"]
                new_in = max(0, int(round(r["in_correct_s"] * TICKS_PER_SECOND)))
                if media.get("duration"):
                    new_in = min(new_in, max(0, int(media["duration"]) - length))
                if new_in != c["in"]:
                    c["in"], c["out"] = new_in, new_in + length
                    entry["changed"] = True
                    changed += 1
            if "lag_s" in r and r["score"] >= min_score:
                c["song_synced"] = True  # gemessen: weitere „alle angleichen“ dürfen ihn wieder rücken
            report[cid] = entry
    return {"changed": changed, "clips": report}


def analyze_song(asset_id: str) -> dict[str, Any]:
    """Tempo, Schläge und Takte eines Songs (seit 1.9.3, für den Assistenten „Musikvideo“ und MCP): music_tools.py im
    Python von ComfyUI."""
    script = Path(__file__).with_name("music_tools.py")
    proc = subprocess.run([str(comfy.comfy_python()), "-I", str(script), "analyze", str(_source_path(asset_id))],
                          capture_output=True, text=True, errors="replace", timeout=900,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode != 0:
        raise StudioError(t("Den Song konnte ich nicht analysieren.", "Could not analyze the song.")
                          + f" {(proc.stderr or '')[-300:]}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


# --------------------------------------------------------------------------- Abgleich mit den Aufträgen

def _collect_jobs(p: dict[str, Any], s: dict[str, Any], choose: bool) -> bool:
    """Fertige Aufträge einer Szene als Takes eintragen. choose: der neueste wird gewählt (Abgleich); ohne bleibt die
    Wahl, und Fehler alter Aufträge zählen nicht mehr (scene.take). Liefert, ob sich etwas geändert hat."""
    changed = False
    pending = []
    for job_id in s.get("jobs", []):
        job = db.get_job(job_id)
        if job is not None and job.status in ("queued", "running"):
            pending.append(job_id)
            continue
        changed = True
        if job is not None and job.status in ("cancelled", "error"):
            s["last_job"] = job_id  # seit 1.6.0: Erzeugen setzt ihn fort, wenn er einen Zwischenstand hat
        if job is None or job.status == "cancelled":
            # Abgebrochen (Stopp, Verlauf, Serverneustart) oder wartend gelöscht: Wer auf diese Szene wartet, nimmt
            # dann nicht ihren alten Take (_chain_later)
            if choose:
                s["cancelled"] = True
        elif job.status == "done":
            if s.get("last_job") and s["last_job"] != job_id:
                old = db.get_job(s["last_job"])
                if old is None or old.status == "done" or not jobs.resume_state(old):
                    s.pop("last_job", None)
            for asset_id in job.asset_ids:
                if asset_id not in s["takes"]:
                    s["takes"].append(asset_id)
            if job.asset_ids and choose:
                s["take"] = _best_of(job.asset_ids)
                s["error"] = None
                draft = (job.params or {}).get("studio_final")
                if draft:  # „⇧ Final“ (seit 1.9.16): gewählt war schon der Entwurf, im Schnitt tritt das Final an seine Stelle
                    s.setdefault("params", {})["take_ok"] = s["take"]
                    clips = [c for c in p.get("clips") or [] if c.get("scene_id") == s["id"] and not c.get("reverse")
                             and not c.get("mirror") and (draft is True or clip_source(c) == draft)]
                    with contextlib.suppress(StudioError):  # Datei nicht lesbar: „Übernehmen“ tauscht später
                        _swap_take(p, s, clips)
                _fit_voice(p, s)
            s.pop("cancelled", None)
        elif job.status == "error" and choose:
            s["error"] = job.error
    if pending != s.get("jobs", []):
        s["jobs"] = pending
        changed = True
    return changed


# ---------------------------------------------------------------------- Charakterblätter (seit 1.9.0)

CAST_SETTINGS = ("model_id", "width", "height", "steps", "cfg", "sampler", "scheduler", "batch_size",
                 "upsample_prompt", "reference_asset_ids", "loras", "hires", "negative_prompt", "denoise")


def _cast_record(role: str, asset: Any, prompt: str, settings: dict[str, Any], job_id: str | None = None,
                 fixed_from: str | None = None) -> dict[str, Any]:
    rec = {"id": db.new_id("ci"), "role": role, "asset_id": asset.id, "prompt": prompt, "settings": settings,
           "chosen": False, "job_id": job_id, "at": time.time()}
    if fixed_from:
        rec["fixed_from"] = fixed_from
    return rec


def _choose_cast(images: list[dict[str, Any]], img: dict[str, Any], only_if_none: bool = False) -> None:
    """img für seine Ansicht wählen; only_if_none: nur, wenn dort noch nichts gewählt ist."""
    if only_if_none and any(i.get("chosen") for i in images if i["role"] == img["role"] and i is not img):
        return
    for i in images:
        if i["role"] == img["role"]:
            i["chosen"] = i is img


def _cast_settings(job: Any, asset: Any) -> dict[str, Any]:
    """Einstellungen eines Bilds für die Karte: was der Auftrag bekam, dazu Modell, Seed und ausgebauter Prompt."""
    params, meta = job.params or {}, asset.meta or {}
    if job.kind == "face_fix":
        return {"face_fix": True, "reference_asset_id": params.get("reference_asset_id"),
                "source_asset_id": params.get("asset_id"), "model_id": asset.model_id, "seed": meta.get("seed")}
    out = {k: params[k] for k in CAST_SETTINGS if params.get(k) not in (None, "", [], False)}
    out["model_id"] = asset.model_id or out.get("model_id")
    if meta.get("seed") is not None:
        out["seed"] = meta["seed"]
    if meta.get("caption"):
        out["caption"] = str(meta["caption"])[:3000]
    # seit 1.9.16 immer, auch leer („ohne Stil“): Fehlt die Angabe, ist das Bild älter, und niemand weiß es
    if "style" in (params.get("cast") or {}):
        out["style"] = params["cast"]["style"]
    return out


def _collect_cast(p: dict[str, Any], c: dict[str, Any], auto_face: list[tuple[str, str]]) -> bool:
    """Fertige Aufträge einer Karte als Bilder eintragen, mit Prompt und Einstellungen (wie _collect_jobs bei Szenen).
    Das erste neue Bild einer Ansicht ohne Wahl wird gewählt; ein nachgerechnetes Gesicht ersetzt die Wahl, wenn sein
    Vorbild gewählt war. Personen-Ansichten mit face_fix kommen in auto_face (Karte, Bild): refresh startet
    _cast_auto_face erst nach dem Speichern (vorher fand es das neue Bild nicht, Test 9.12.)."""
    changed = False
    pending = []
    images = c.setdefault("images", [])
    for entry in c.get("jobs") or []:
        job = db.get_job(entry.get("job", ""))
        if job is not None and job.status in ("queued", "running"):
            pending.append(entry)
            continue
        changed = True
        if job is None or job.status == "cancelled":
            continue
        if job.status == "error":
            c["error"] = job.error
            continue
        c["error"] = None
        new = []
        for asset_id in job.asset_ids:
            if any(i["asset_id"] == asset_id for i in images):
                continue
            asset = db.get_asset(asset_id)
            if asset is None:
                continue
            rec = _cast_record(entry["role"], asset, entry.get("prompt") or (job.params or {}).get("prompt") or "",
                               _cast_settings(job, asset), job.id, entry.get("fixed_from"))
            images.append(rec)
            new.append(rec)
        if not new:
            continue
        source = next((i for i in images if i["id"] == entry.get("fixed_from")), None)
        _choose_cast(images, new[0], only_if_none=not (source is not None and source.get("chosen")))
        if entry.get("face_fix") and not entry.get("fixed_from"):
            auto_face.extend((c["id"], rec["id"]) for rec in new)
    alive = [i for i in images if db.get_asset(i["asset_id"]) is not None]
    if len(alive) != len(images):
        for role in {i["role"] for i in alive}:
            same = [i for i in alive if i["role"] == role]
            if not any(i.get("chosen") for i in same):
                same[-1]["chosen"] = True
        c["images"] = alive
        changed = True
    if pending != (c.get("jobs") or []):
        c["jobs"] = pending
        changed = True
    return changed


def _cast_model(model_id: str | None, need_refs: bool) -> str:
    """Bildmodell einer Karte: das angegebene, sonst das empfohlene geladene mit Referenzbildern (FLUX 3)."""
    models = [m for m in registry.list_models("image") if m.installed and m.runnable and m.usable is not False]
    entry = registry.get_entry(model_id) if model_id else None
    if entry is not None and not registry.usable_here(entry):
        model_id = None  # die Karte stammt von einem Rechner mit einer anderen Grafikkarte: das Modell für diese
    if model_id:
        m = next((x for x in models if x.id == model_id), None)
        if m is None:
            raise StudioError(t(f"Modell {model_id} ist nicht geladen.", f"Model {model_id} is not downloaded."))
        if need_refs and not (m.features or {}).get("references"):
            raise StudioError(t(f"{m.name} nimmt keine Referenzbilder; die Ansichten brauchen das Hauptbild als "
                                "Vorlage (FLUX 3 Klein).",
                                f"{m.name} takes no reference images; the views need the main image as their "
                                "reference (FLUX 3 Klein)."))
        return m.id
    refs = [m for m in models if (m.features or {}).get("references")]
    best = (next((m for m in refs if m.family == "flux3" and m.recommended), None)
            or next((m for m in refs if m.recommended), None) or (refs[0] if refs else None))
    if best is None:
        raise StudioError(t("Für Charakterblätter fehlt ein Bildmodell mit Referenzbildern: FLUX 3 Klein unter "
                            "„Modelle“ laden.",
                            "Character sheets need an image model that takes reference images: download FLUX 3 "
                            "Klein under “Models”."))
    return best.id


def _chosen_cast(c: dict[str, Any], role: str) -> dict[str, Any] | None:
    return next((i for i in c.get("images") or [] if i["role"] == role and i.get("chosen")), None)


def _card_look(c: dict[str, Any], model_id: str | None = None) -> tuple[str | None, list[dict[str, Any]], list[str]]:
    """Womit das Hauptbild einer Karte mit LoRA entsteht (seit 1.9.15): Bildmodell, LoRAs, Trigger. Das eigene Modell
    der Karte gilt, wenn eine ihrer LoRAs dazu passt, sonst (es rechnet dann nur die Ansichten) das geladene, zu dem die
    meisten passen. Passt keins, (None, [], []): Dann rechnet die Karte wie eine ohne LoRA; ebenso eine Variante, deren
    Vorlage ein Bild hat (card_variant.py)."""
    if not c.get("loras") or card_variant.pictures(c):
        return None, [], []
    best, best_fit = None, []
    own = registry.get_entry(model_id) if model_id else None
    if own is not None and registry.usable_here(own) and (fit := _card_loras(c, own)):
        best, best_fit = model_id, fit
    else:
        for mid, entry in _start_candidates([c]):
            if len(fit := _card_loras(c, entry)) > len(best_fit):
                best, best_fit = mid, fit
    return (best, [{"model_id": r["model_id"], "strength": float(r.get("strength", 0.8))} for r, _ in best_fit],
            list(dict.fromkeys(tr for _, tr in best_fit if tr)))


def _film_style(p: dict[str, Any]) -> styles.Style | None:
    """Stil des Projekts (seit 1.9.16): settings.style aus der Liste und settings.style_text in eigenen Worten."""
    s = p.get("settings") or {}
    return styles.resolve(s.get("style"), s.get("style_text"))


def _card_style(p: dict[str, Any], c: dict[str, Any]) -> styles.Style | None:
    """Stil einer Karte (seit 1.9.16): der eigene, sonst der des Projekts. Eine Figur aus einer LoRA bringt ihren Stil mit;
    für sie gilt nur, was in der Karte selbst steht."""
    return styles.resolve(c.get("style_id"), c.get("style")) or (None if c.get("loras") else _film_style(p))


def _card_drawn(p: dict[str, Any], c: dict[str, Any]) -> bool:
    return cast.is_drawn(_card_style(p, c))


def _cast_refs(p: dict[str, Any], c: dict[str, Any], role: str) -> dict[str, Any]:
    """Referenzbilder einer Ansicht in Reihenfolge und ihre Rolle: erst das gewählte Hauptbild (außer beim Hauptbild
    selbst), dann die Vorlagen der Karte. mine: Bilder der Figur selbst (Fotos),
    things: Bilder anderer Karten (Requisiten) mit deren Beschreibung; was die Beschreibung schon selbst nennt („the jacket
    from the second image“), bleibt ihr überlassen. Ist die Figur gezeichnet, geht das Foto nur beim Hauptbild mit, in den
    Ansichten zöge es sie zum Foto zurück."""
    style = _card_style(p, c)
    drawn = cast.is_drawn(style)
    main = _chosen_cast(c, "main") if role != "main" else None
    # Das Hauptbild einer Variante entsteht nach den Bildern ihrer Vorlagen (seit 1.10.0)
    refs: list[str] = [main["asset_id"]] if main else card_variant.pictures(c) if role == "main" else []
    others = {i["asset_id"]: x for x in p.get("characters") or [] if x["id"] != c["id"] for i in x.get("images") or []}
    desc = c.get("description") or ""
    mine: list[int] = []
    things: list[tuple[int, str]] = []
    for asset_id in c.get("refs") or []:
        if db.get_asset(asset_id) is None or asset_id in refs or (main and drawn and asset_id not in others):
            continue
        refs.append(asset_id)
        at = len(refs) - 1
        if at < len(cast.ORDINALS) and re.search(rf"\b{cast.ORDINALS[at]}\s+(?:image|picture|photo)", desc, re.IGNORECASE):
            continue
        card = others.get(asset_id)
        if card is None:
            mine.append(at)
        elif card.get("kind") == "prop":
            things.append((at, card_facts.looks(card) or card.get("name") or ""))
    return {"refs": refs, "style": style, "mine": mine, "things": things}


def cast_prompt(p: dict[str, Any], c: dict[str, Any], role: str) -> str:
    """Prompt, mit dem die Ansicht gerechnet würde: eigener Prompt der Karte, sonst die Vorlage (cast.py)."""
    own = (c.get("prompts") or {}).get(role)
    if own:
        return own
    model, _, triggers = _card_look(c, (c.get("settings") or {}).get("model_id")) if role == "main" else (None, [], [])
    if model:
        return cast.build_prompt(c, role, with_main=False, triggers=triggers, style=_card_style(p, c))
    r = _cast_refs(p, c, role)
    if role == "main" and card_variant.pictures(c):
        return card_variant.prompt(c, r["style"], r["mine"], r["things"])
    return cast.build_prompt(c, role, with_main=role != "main", style=r["style"], mine=r["mine"], things=r["things"])


async def cast_generate(pid: str, cid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Bilder einer Ansicht erzeugen (Auftrag txt2img mit studio_project und cast): Hauptbild aus der Beschreibung
    (und den Vorlagen), jede andere Ansicht mit dem gewählten Hauptbild als erstem Bild. Ergebnisse trägt
    _collect_cast mit Prompt und Einstellungen in die Karte ein. body: role, count (1–4), model_id, seed, width,
    height, prompt (nur für diesen Lauf), face_fix (Personen vorn/Dreiviertel, Vorgabe an)."""
    from .schemas import GenerateImageRequest

    p = await asyncio.to_thread(refresh, pid)
    c = _find(p.get("characters") or [], cid, t("Karte", "card"))
    kind, role = c.get("kind") or "person", str(body.get("role") or "main")
    info = cast.role_info(kind, role)
    if info is None:
        raise StudioError(t(f"Ansicht {role} gibt es bei dieser Art nicht.", f"No view {role} for this kind."))
    if any(e.get("role") == role for e in c.get("jobs") or []):
        raise StudioError(t("Diese Ansicht rechnet gerade.", "This view is computing right now."))
    settings = {**(c.get("settings") or {}), **{k: body[k] for k in ("model_id", "count", "seed", "face_fix")
                                                 if body.get(k) is not None}}
    main = _chosen_cast(c, "main")
    if role != "main" and main is None:
        raise StudioError(t("Erst ein Hauptbild erzeugen und wählen: Die Ansichten entstehen mit ihm als Vorlage.",
                            "Generate and choose a main image first: the views use it as their reference."))
    refs = (await asyncio.to_thread(_cast_refs, p, c, role))["refs"]
    # Karte mit LoRA (seit 1.9.15): das Hauptbild rechnet das Modell der LoRA mit ihr und ihrem Trigger; die Ansichten
    # danach wie immer aus dem Hauptbild. Vorlagen gehen nur mit, wenn dieses Modell welche nimmt
    model_id, look, triggers = (await asyncio.to_thread(_card_look, c, settings.get("model_id")) if role == "main"
                                else (None, [], []))
    if model_id:
        refs = refs[:_takes_references(registry.get_entry(model_id))]
    else:
        model_id = await asyncio.to_thread(_cast_model, settings.get("model_id"), bool(refs))
    if not card_facts.looks(c) and not refs and not look and not body.get("prompt"):
        raise StudioError(t("Fülle die Angaben aus, beschreibe die Karte (Aussehen, Bauweise, Merkmale) oder gib eine Vorlage an.",
                            "Fill in the details, describe the card (looks, construction, features) or add a reference."))
    own = body.get("prompt") or (c.get("prompts") or {}).get(role)
    prompt = str(body.get("prompt") or "").strip() or cast_prompt(p, c, role)
    if role == "main" and c.get("variant"):
        gone = next((x for x in (c["variant"]["of"], c["variant"].get("look")) if x and x.get("asset_id") and db.get_asset(x["asset_id"]) is None), None)
        if gone:
            raise StudioError(t(f"Das Bild der Vorlage „{gone['name']}“ gibt es nicht mehr. Die Karte von ihrer Vorlage lösen und beschreiben, oder eine "
                                "neue Variante anlegen.",
                                f"The picture of its source “{gone['name']}” no longer exists. Detach the card from its source and describe it, or create "
                                "a new variant."))
        try:
            card_variant.check(c, prompt)
        except card_variant.VariantError as exc:
            raise StudioError(str(exc)) from exc
        if (safe := card_variant.safety(c)) and safe not in prompt:  # auch im eigenen Prompt
            prompt = f"{prompt} {safe}"
    absent = [tr for tr in triggers if tr.lower() not in prompt.lower()]  # eigener Prompt ohne das Trigger-Wort
    if absent:
        prompt = f"{', '.join(absent)}, {prompt}"
    width, height = int(body.get("width") or info[0]), int(body.get("height") or info[1])
    count = max(1, min(4, int(settings.get("count") or 2)))
    seed = settings.get("seed")
    # Eigene Fotos der Karte mit 1 MP statt der Vorwahl 0,5 (seit 1.11.0): Von einem Ganzkörperfoto blieben fürs Gesicht rund
    # 80 px. Ähnlichkeit 0,80 statt 0,69, mit Kopf und Schultern 0,91 statt 0,90; vier Bilder 83 statt 59 s
    rec_mp = (registry.features_for(registry.get_entry(model_id)).get("recommended") or {}).get("reference_megapixels")
    sharp = bool(rec_mp and rec_mp < 1 and any(x in (c.get("refs") or []) for x in refs))
    req = GenerateImageRequest(prompt=prompt, model_id=model_id, width=width, height=height, batch_size=count,
                               seed=int(seed) if seed not in (None, "") else None,
                               upsample_prompt=None if role == "main" and not own and card_variant.expands(c) else False,
                               reference_asset_ids=refs, loras=look, **({"reference_megapixels": 1.0} if sharp else {}))
    style = _card_style(p, c)
    # drawn: kein Foto. „Gesicht nachrechnen“ bleibt dann im Stil des Bilds und sucht kein echtes Foto dahinter
    params = {**req.model_dump(), "studio_project": pid,
              "cast": {"character_id": cid, "role": role, "style": (style.id or "own") if style else "",
                       **({"drawn": True} if c.get("loras") or _card_drawn(p, c) else {})}}
    params.pop("project_id", None)
    job = await jobs.submit("txt2img", params)
    face = bool(settings.get("face_fix", True)) and (kind, role) in cast.FACE_FIX_ROLES
    with _lock:
        p = load(pid)
        c = _find(p.get("characters") or [], cid, t("Karte", "card"))
        c.setdefault("jobs", []).append({"job": job.id, "role": role, "prompt": prompt, "face_fix": face})
        c["error"] = None
        p["updated_at"] = time.time()
        _save(p)
    jobs.publish({"type": "studio.changed", "project_id": pid, "updated_at": time.time()})
    return {"job": job.id, "role": role, "prompt": prompt, "model_id": model_id, "width": width, "height": height,
            "count": count, "references": refs, "loras": look, "face_fix": face}


async def cast_face(pid: str, cid: str, image_id: str) -> dict[str, Any]:
    """Gesicht eines Kartenbilds nachrechnen (face_fix mit der gewählten Nahaufnahme, sonst dem Hauptbild als
    Vorlage); das Ergebnis kommt als neues Bild derselben Ansicht in die Karte und ersetzt die Wahl."""
    p = await asyncio.to_thread(refresh, pid)
    c = _find(p.get("characters") or [], cid, t("Karte", "card"))
    img = _find(c.get("images") or [], image_id, t("Bild", "image"))
    ref = next((r for r in (_chosen_cast(c, "closeup"), _chosen_cast(c, "main")) if r and r["id"] != img["id"]), None)
    if ref is None:
        raise StudioError(t("Erst eine Nahaufnahme oder ein Hauptbild wählen: Das Gesicht kommt von dort.",
                            "Choose a close-up or main image first: the face comes from there."))
    job = await jobs.submit("face_fix", {"asset_id": img["asset_id"], "reference_asset_id": ref["asset_id"],
                                         "studio_project": pid, "face_index": 0,
                                         **({"drawn": True} if c.get("loras") or _card_drawn(p, c) else {}),
                                         "cast": {"character_id": cid, "role": img["role"]}})
    with _lock:
        p = load(pid)
        c = _find(p.get("characters") or [], cid, t("Karte", "card"))
        c.setdefault("jobs", []).append({"job": job.id, "role": img["role"], "prompt": img.get("prompt") or "",
                                         "fixed_from": img["id"]})
        p["updated_at"] = time.time()
        _save(p)
    jobs.publish({"type": "studio.changed", "project_id": pid, "updated_at": time.time()})
    return {"job": job.id}


async def _cast_auto_face(pid: str, cid: str, image_id: str) -> None:
    """Nach dem Malen einer Personen-Ansicht: ist das Gesicht klein (Kasten unter cast.FACE_FIX_BELOW px), gleich
    nachrechnen. Fehler bleiben ohne Folgen; das Bild ist dann einfach nicht nachgerechnet."""
    try:
        from . import face_fix
        p = await asyncio.to_thread(load, pid)
        c = _find(p.get("characters") or [], cid, t("Karte", "card"))
        img = _find(c.get("images") or [], image_id, t("Bild", "image"))
        asset = db.get_asset(img["asset_id"])
        if asset is None:
            return
        await asyncio.to_thread(face_fix._opencv_python)
        faces = (await face_fix._run("detect", config.ASSET_DIR / asset.filename))["faces"]
        if faces and faces[0]["h"] < cast.FACE_FIX_BELOW:
            await cast_face(pid, cid, image_id)
    except Exception:  # noqa: BLE001 - ohne Nachrechnen bleibt das gemalte Bild
        traceback.print_exc()


def cast_sheet(pid: str, cid: str) -> dict[str, Any]:
    """Blatt aus den gewählten Bildern zusammensetzen (cast.compose_sheet, ohne KI) und als Ansicht „sheet“ in die
    Karte legen: für Videomodelle, die eine Figur aus einem Referenzbild lernen (MiniMax H3 <Picture 1>)."""
    with _lock:
        p = load(pid)
        c = _find(p.get("characters") or [], cid, t("Karte", "card"))
        chosen = {i["role"]: i for i in c.get("images") or [] if i.get("chosen") and i["role"] != "sheet"}
        folder = project_folder(p)
    paths = {}
    for role, img in chosen.items():
        asset = db.get_asset(img["asset_id"])
        if asset is not None and (config.ASSET_DIR / asset.filename).exists():
            paths[role] = config.ASSET_DIR / asset.filename
    person = (c.get("kind") or "person") == "person"
    if "main" not in paths and not (person and "closeup" in paths):  # Personen zeigen links die Nahaufnahme
        raise StudioError(t("Erst ein Hauptbild wählen.", "Choose a main image first."))
    rel = f"{folder}/{db.new_id('sh').split('_', 1)[1]}_nvai_cast_sheet.png"
    info = cast.compose_sheet(paths, c.get("kind") or "person", config.ASSET_DIR / rel)
    asset = db.create_asset(kind="image", filename=rel, prompt=c.get("name") or "", model_id="",
                            meta={"width": info["width"], "height": info["height"],
                                  "cast_sheet": {"character_id": cid, "roles": info["roles"],
                                                 "images": {r: chosen[r]["id"] for r in info["roles"]}}})
    with _lock:
        p = load(pid)
        c = _find(p.get("characters") or [], cid, t("Karte", "card"))
        images = c.setdefault("images", [])
        rec = _cast_record("sheet", asset, "", {"composed_from": {r: chosen[r]["id"] for r in info["roles"]}})
        images.append(rec)
        _choose_cast(images, rec)
        p["updated_at"] = time.time()
        _save(p)
    jobs.publish({"type": "studio.changed", "project_id": pid, "updated_at": time.time()})
    return {"image_id": rec["id"], "asset_id": asset.id, "roles": info["roles"]}


# Vorgabe, wenn keine Ansichten genannt sind: Personen mit Nahaufnahme (Gesicht) und Hauptbild (Körper, Kleidung)
START_ROLES = {"person": ("closeup", "main"), "vehicle": ("main",), "prop": ("main",), "group": ("main",)}


def cast_start_refs(p: dict[str, Any], picks: list[dict[str, Any]], model_id: str | None = None,
                    limit: int | None = None, offset: int = 0, off: Any = (), text: str = "") -> dict[str, Any]:
    """Figuren für ein Startbild (seit 1.9.0, Nutzer 9.12.2026: „unter generate image, muss ich ja den character für ein
    startbild auch auswählen können“): aus Karten und ihren Ansichten die Referenzbilder in Reihenfolge, je Karte ein
    Satz für den Prompt („The person from the first and second images: <Beschreibung>.“, FLUX 3 spricht Referenzen so
    an), die LoRAs der Karten, die zum Modell passen, samt Triggern, und je Person die Gesichtsvorlage (gewählte
    Nahaufnahme, sonst Hauptbild) für „Gesicht nachrechnen“. picks: [{character_id, roles?}] in der gewünschten
    Reihenfolge; ohne roles START_ROLES. Je Ansicht das gewählte Bild, sonst das neueste dieser Ansicht. offset (seit
    1.9.2, Fläche füllen): so viele Bilder stehen davor (das Ausgangsbild), Sätze und index zählen ab dort weiter.
    Seit 1.9.15 auch Karten ohne Bild (Figur aus LoRA, nur Beschreibung): Ihr Trigger steht mit der Beschreibung in einem
    Satz. unheld nennt die Karten, deren Aussehen dieses Modell weder über Bilder noch über eine LoRA hält, mixed die aus
    verschiedenen LoRAs, die sich in einem Bild vermischen (_cards_held). off: LoRAs, die in der Szene abgeschaltet
    sind. text (seit 1.10.0): der Text der Szene; nennt er eine Karte beim Namen, beginnt ihr Satz damit („Lena is the
    person from the first image: …“), sonst wüsste das Modell bei zwei Figuren nicht, wer von ihnen Lena ist."""
    chars = characters(p)
    off = set(off)
    entry = registry.get_entry(model_id) if model_id else None
    # Wie das Modell Referenzen nennt: FLUX 3 „the first image“, MiniMax-H3-Image „<Picture 1>“ (seit 1.9.2), Qwen-Image 2.1
    # „<image1>“ (seit 1.9.16)
    label = {"picture": "<Picture {}>", "image": "<image{}>"}.get(
        registry.features_for(entry).get("reference_label") or "" if entry is not None else "")
    refs: list[str] = []
    items: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    sentences: list[str] = []
    loras: list[dict[str, Any]] = []
    triggers: list[str] = []
    front: list[str] = []  # Trigger von Karten, deren Bilder mitgehen: vorn im Prompt
    faces: list[dict[str, Any]] = []
    unheld: list[dict[str, Any]] = []
    by_lora: list[dict[str, Any]] = []  # ohne Bild im Auftrag, das Aussehen kommt nur aus der LoRA
    for pick in picks:
        c = chars.get(str(pick.get("character_id") or ""))
        if c is None:
            raise NotFound(t("Karte nicht gefunden.", "Card not found."))
        kind = c.get("kind") or "person"
        name = c.get("name") or ""
        roles = [r for r in (pick.get("roles") or START_ROLES.get(kind, ("main",))) if isinstance(r, str)]
        if not c.get("images") and (c.get("loras") or card_facts.looks(c)):
            roles = []  # Figur aus LoRA oder nur beschrieben: kein Bild, das fehlen könnte
        idx: list[int] = []
        seen: set[str] = set()  # Ansichten, die wirklich mitgehen
        for role in dict.fromkeys(roles):
            img = _chosen_cast(c, role) or max((i for i in c.get("images") or [] if i["role"] == role),
                                                key=lambda i: i.get("at") or 0, default=None)
            if img is None or db.get_asset(img["asset_id"]) is None:
                missing.append({"character_id": c["id"], "name": name, "role": role})
                continue
            if img["asset_id"] in refs:
                idx.append(refs.index(img["asset_id"]))
                seen.add(role)
                continue
            if limit is not None and len(refs) >= limit:
                dropped.append({"character_id": c["id"], "name": name, "role": role})
                continue
            seen.add(role)
            refs.append(img["asset_id"])
            idx.append(len(refs) - 1)
            items.append({"character_id": c["id"], "name": name, "kind": kind, "role": role,
                          "asset_id": img["asset_id"], "index": len(refs) - 1 + offset})
        desc = card_facts.looks(c).rstrip(".")
        fit = [(ref, tr) for ref, tr in _card_loras(c, entry, off) if all(x["model_id"] != ref["model_id"] for x in loras)]
        loras += [{"model_id": ref["model_id"], "strength": float(ref.get("strength", 0.8))} for ref, _ in fit]
        own = list(dict.fromkeys(tr for _, tr in fit if tr and tr not in triggers))
        triggers += own
        if entry is not None and not idx and not _card_loras(c, entry, off):
            unheld.append({"character_id": c["id"], "name": name, "kind": kind, "loras": bool(c.get("loras")),
                           "images": bool(c.get("images"))})
        elif _card_loras(c, entry, off) and not (idx and _takes_references(entry)):
            by_lora.append(c)
        if idx:
            front += own
            subject = cast.subject_of(c, _card_drawn(p, c))
            nums = sorted({i + offset for i in idx})
            where = " and ".join(label.format(i + 1) for i in nums) if label else cast.ordinals(nums)
            head = f"{subject} from {where}"
            head = f"{cast.spoken(name)} is {head}" if cast.called(name, text) else head[0].upper() + head[1:]
            if kind in ("person", "group") and seen == {"back"}:
                # nur die Rückenansicht gewählt (seit 1.9.16): ohne Augen, Brille und Bart, sonst schaut die Figur mit
                # dem Hinterkopf in die Kamera
                head += ", seen from directly behind so that only the back of the head is visible"
                desc = cast.from_behind(desc).rstrip(".")
            if desc.split(" ", 1)[0] in ("A", "An", "The"):  # nur den Artikel klein, Namen bleiben
                desc = desc[0].lower() + desc[1:]
            sentences.append(f"{head}: {desc}." if desc else f"{head}.")
        elif own or desc:  # ohne Bild: die Beschreibung, mit dem Trigger ihrer LoRA in einem Satz
            sentences.append(cast.by_name(name, own, desc) if cast.called(name, text) else cast.lead_in(own, desc))
        if kind == "person":
            face = _chosen_cast(c, "closeup") or _chosen_cast(c, "main")
            if face is not None:
                faces.append({"character_id": c["id"], "name": name, "asset_id": face["asset_id"]})
    prompt = " ".join(sentences)
    if front:
        prompt = f"{', '.join(front)}. {prompt}".strip()
    mixed = by_lora if len(_cards_held(by_lora, entry, off, pictures=False)) < len(by_lora) else []
    return {"reference_asset_ids": refs, "prompt": prompt, "loras": loras, "triggers": triggers, "faces": faces,
            "style": style.lead("image") if (style := _film_style(p)) else "",
            "items": items, "missing": missing, "dropped": dropped, "unheld": unheld,
            "mixed": [{"character_id": c["id"], "name": c.get("name") or "", "images": bool(c.get("images"))} for c in mixed]}


def _scene_style(p: dict[str, Any], s: dict[str, Any]) -> styles.Style | None:
    """Stil einer Szene: der eigene (params.style, „none“ = ohne), sonst der des Films."""
    own = str((s.get("params") or {}).get("style") or "")
    return None if own == "none" else styles.get(own) or _film_style(p)


def _styled(p: dict[str, Any], s: dict[str, Any], prompt: str, kind: str, cast_text: str = "") -> str:
    """Prompt einer Szene mit dem Stil des Films vorn (seit 1.9.16; settings.style, je Szene params.style, „none“ = ohne),
    dahinter die Sätze ihrer Charakterkarten. Steht schon ein Stil der Liste davor (Assistent), ersetzt er ihn."""
    style = _scene_style(p, s)
    if not cast_text:
        return styles.apply(prompt, style, kind)
    if style is None:
        return f"{cast_text} {prompt}".strip()
    return f"{style.lead(kind)} {cast_text} {styles.strip(prompt)}".strip()


def _scene_cast(p: dict[str, Any], s: dict[str, Any], model_id: str | None, text: str = "",
                offset: int = 0) -> tuple[list[str], str]:
    """Charakterkarten einer Bild- oder Videoszene (params.characters, seit 1.9.0) als Referenzbilder und Sätze für ein
    Startbild oder Standbild: je Karte die Ansichten aus params.cast_views, sonst START_ROLES (nur vorhandene). Nimmt
    das Modell keine Referenzbilder oder hat die Karte keine (Figur aus LoRA, seit 1.9.15), nur die Beschreibung, mit dem
    Trigger ihrer LoRA in einem Satz. Die LoRAs selbst hängt _character_look an. text: der Text des Bildes, wenn es nicht
    der Prompt der Szene ist (cast_start_refs). offset: so viele Vorlagen stehen schon davor („Gleicher Ort“)."""
    params = s.get("params") or {}
    chars = characters(p)
    views = params.get("cast_views") or {}
    picks = []
    for cid in params.get("characters") or []:
        c = chars.get(cid)
        if not c:
            continue
        have = {i["role"] for i in c.get("images") or []}
        if not have:
            if c.get("loras") or card_facts.looks(c):
                picks.append({"character_id": cid, "roles": []})
            continue
        roles = [r for r in (views.get(cid) or START_ROLES.get(c.get("kind") or "person", ("main",))) if r in have]
        if not roles:
            roles = ["main"] if "main" in have else sorted(have)[:1]
        picks.append({"character_id": cid, "roles": roles})
    if not picks:
        return [], ""
    # Krea 2 nimmt Referenzen nur als Stilvorlage: dort nur die Beschreibungen
    limit = max(0, _takes_references(registry.get_entry(model_id) if model_id else None) - offset)
    res = cast_start_refs(p, picks, model_id, limit, offset, off=params.get("loras_off") or (), text=text or s.get("prompt") or "")
    return res["reference_asset_ids"], res["prompt"]


def _characters_summary(p: dict[str, Any]) -> list[dict[str, Any]]:
    """Figuren und Karten kompakt für MCP: Art, Beschreibung, gewählte Bilder je Ansicht, laufende Aufträge."""
    out = []
    for c in p.get("characters") or []:
        row = {k: v for k, v in c.items() if k not in ("images", "jobs", "prompts", "settings")}
        if c.get("images"):
            row["chosen"] = {i["role"]: i["asset_id"] for i in c["images"] if i.get("chosen")}
            row["images"] = len(c["images"])
        if c.get("jobs"):
            row["computing"] = [e["role"] for e in c["jobs"]]
        if c.get("settings"):
            row["settings"] = c["settings"]
        out.append(row)
    return out


def refresh(pid: str) -> dict[str, Any]:
    """Fertige Erzeugungsaufträge als Takes eintragen (auch wenn Claude per MCP erzeugen ließ). Kein Befehl:
    landet nicht auf dem Rückgängig-Stapel."""
    with _lock:
        p = load(pid)
        changed = False
        for s in p["scenes"]:
            if _collect_jobs(p, s, choose=True):
                changed = True
            # Takes, deren Datei gelöscht wurde (Material oder Verlauf), fallen weg
            alive = [a for a in s["takes"] if db.get_asset(a) is not None]
            if alive != s["takes"]:
                s["takes"] = alive
                if s.get("take") not in alive:
                    s["take"] = alive[-1] if alive else None
                changed = True
            if _reframe_fallback(s) or _start_lost(p, s):
                changed = True
            # Wartende Anschluss-Szene ohne lebenden Task (Server neu gestartet): wieder freigeben
            if s.get("waiting_for") and (pid, s["id"]) not in _chain_tasks:
                s.pop("waiting_for")
                changed = True
        auto_face: list[tuple[str, str]] = []
        for c in p.get("characters") or []:  # Charakterblätter (seit 1.9.0)
            if (c.get("jobs") or c.get("images")) and _collect_cast(p, c, auto_face):
                changed = True
        folder = p.get("folder")
        if not folder:
            project_folder(p)
        elif pid in _rename_later and time.time() - _rename_later[pid] > RENAME_RETRY_SECONDS:
            _follow_name(p)
        changed = changed or p.get("folder") != folder
        due = [s["id"] for s in p["scenes"] if _print_due(s)]
        for s in p["scenes"]:
            if s["id"] in due:
                s["print_auto_done"] = s["take"]
                changed = True
        if changed:
            for s in p["scenes"]:
                for asset_id in s["takes"]:
                    try:
                        _media(p, asset_id)
                    except StudioError:
                        pass
            p["updated_at"] = time.time()
            _save(p)
    for cid, image_id in auto_face:  # erst jetzt: das Bild steht gespeichert im Projekt
        _soon(_cast_auto_face(pid, cid, image_id))
    for sid in due:
        _soon(_print_auto(pid, sid))
    return p


def scene_status(s: dict[str, Any]) -> str:
    if s.get("jobs"):
        return "running"
    if s.get("waiting_for"):
        return "waiting"
    if s.get("error"):
        return "error"
    return "done" if s.get("take") else "empty"


def _chain_source(asset_id: str | None) -> str | None:
    """Von welchem Take seiner Vorlage ein Anschluss-Take ausging: bei der Latent-Kette meta.chain_asset_id, sonst war
    das letzte Bild der Vorlage sein Startbild (meta.image_asset_id, dort meta.studio_last_frame_of). None, wenn es sich
    nicht sagen lässt (eingefügter Take, Take von vor dem Anschluss)."""
    take = db.get_asset(asset_id) if asset_id else None
    meta = (take.meta or {}) if take is not None else {}
    if meta.get("chain_asset_id"):
        return str(meta["chain_asset_id"])
    image = db.get_asset(meta["image_asset_id"]) if meta.get("image_asset_id") else None
    source = (image.meta or {}).get("studio_last_frame_of") if image is not None else None
    return str(source) if source else None


def _origin(asset_id: str | None, timing: bool = False) -> str | None:
    """Das Video, aus dem ein hochskalierter Take stammt (meta.upscale mit source_asset_id, auch mehrfach), sonst das
    Asset selbst. Seit 1.2.3: Hochskalieren macht einen neuen Take, der für Anschlüsse derselbe ist wie sein Quellvideo
    (gleiche Bilder, nur größer), sonst gälte die Folgeszene als veraltet und die Naht fände ihre Vorlage nicht mehr.
    Ebenso ein Take mit wiederhergestelltem Produktdruck (meta.text_restore, seit 2.12.2026): gleiche Bilder, nur der
    Druck ist der echte. Und ein finalisierter Take (meta.finalized_from; MiniMax seit 1.9.15, der fertige Clip zu einem
    Entwurf seit 1.10.0): gleiche Bewegung. Und ein nachgerechnetes Gesicht (meta.face_fix, seit 1.9.16). timing=True geht
    auch durch „Im Video tauschen“ (meta.video_edit): gleiche Zeitleiste, aber ein anderes Aussehen, für einen Anschluss
    also nicht dasselbe."""
    seen: set[str] = set()
    while asset_id and asset_id not in seen:
        seen.add(asset_id)
        a = db.get_asset(asset_id)
        meta = (a.meta or {}) if a is not None else {}
        source = meta.get("finalized_from")
        if not source and (meta.get("upscale") or meta.get("text_restore") or meta.get("face_fix")
                           or (timing and meta.get("video_edit"))):
            source = meta.get("source_asset_id")
        if not source:
            break
        asset_id = str(source)
    return asset_id


def scene_stale(p: dict[str, Any], s: dict[str, Any]) -> dict[str, Any] | None:
    """Veraltet (seit 0.5.42, Konzept „NVAI im Fluss“, Bildschirm E; Oberflächentest 26.11.2026: „Wird eine Szene neu
    erzeugt, behalten Anschluss-Szenen ihr altes Ende ohne Hinweis“): Der Take einer Anschluss-Szene ging von einem
    anderen Take ihrer Vorlage aus als dem jetzt gewählten, die Szene beginnt also noch mit dem alten Ende. „So lassen“
    merkt sich genau dieses Paar in params.chain_keep ({take, source}); ein neuer Take auf einer der beiden Seiten zeigt
    den Hinweis wieder. `p` mit aufgelösten Anschluss-Markern (view, summary). Antwort: source (Szene), take (ihr
    gewählter Take), used (der, von dem diese Szene ausging), why (take: neuer Take der Vorlage; scene: der Anschluss
    zeigt inzwischen auf eine andere Szene) und reason (Text)."""
    if s.get("lane") != "video" or s.get("kind") != "video" or not s.get("chain_from") or not s.get("take"):
        return None
    source = next((x for x in p["scenes"] if x["id"] == s["chain_from"]), None)
    now = source.get("take") if source is not None else None
    used = _chain_source(s["take"]) if now else None
    if not used or _origin(used) == _origin(now):
        return None
    keep = (s.get("params") or {}).get("chain_keep")
    if isinstance(keep, dict) and keep.get("take") == s["take"] and keep.get("source") == now:
        return None
    name = source.get("title") or _brief(source.get("prompt")) or source["id"]
    # Der alte Take gehört einer anderen Szene: Der Anschluss wurde umgestellt (eine eingefügte Kopie teilt die Takes
    # ihrer Vorlage, deshalb zählt die eigene Vorlage zuerst)
    other = None if used in (source.get("takes") or []) else next(
        (x for x in p["scenes"] if x is not source and used in (x.get("takes") or [])), None)
    if other is not None:
        old = other.get("title") or _brief(other.get("prompt")) or other["id"]
        reason = t(f"Diese Szene schließt jetzt an „{name}“ an, beginnt aber noch mit dem Ende von „{old}“.",
                   f"This scene now continues “{name}” but still begins with the end of “{old}”.")
    else:
        reason = t(f"„{name}“ hat einen neuen Take. Diese Szene schließt daran an und beginnt noch mit dem alten Ende.",
                   f"“{name}” has a new take. This scene continues from it and still begins with the old ending.")
    return {"source": source["id"], "take": now, "used": used, "why": "scene" if other is not None else "take",
            "reason": reason}


def scene_carry(p: dict[str, Any], s: dict[str, Any]) -> str | None:
    """Szene, deren Ende der gewählte Take einer Videoszene fortsetzt (Latent-Kette oder letztes Bild), auch wenn der
    Anschluss aus einem Marker kam und chain_from nie gespeichert wurde; sonst None. Seit 0.5.42 lassen sich Szenen in
    der Kartenreihe umordnen: Liegt diese Szene danach nicht mehr direkt hinter ihr, warnt die Oberfläche, weil die Naht
    beim Übernehmen dann über die falsche Szene blendet."""
    if s.get("lane") != "video" or s.get("kind") != "video" or not s.get("take"):
        return None
    used = _chain_source(s["take"])
    if not used:
        return None
    own = next((x for x in p["scenes"] if x["id"] == s.get("chain_from") and used in (x.get("takes") or [])), None)
    src = own or next((x for x in p["scenes"] if x is not s and used in (x.get("takes") or [])), None)
    return src["id"] if src is not None else None


# ------------------------------------------------------------------------------------------- Erzeugen

def _refined(p: dict[str, Any], params: dict[str, Any], feats: dict[str, Any]) -> bool:
    """Rechnet eine MiniMax-Szene in „Bestes Bild“ (features.refine, seit 1.9.15: zwei Durchgänge)? Zuerst zählt die Szene
    (params.quality), sonst das Projekt: „Höchste Qualität“ nimmt es, wo es vorgewählt ist. Mit einem eigenen kleineren
    Format (1344 × 768 und darunter) bleibt es ein Durchgang."""
    if not feats.get("refine"):
        return False
    if params.get("quality") in ("refine", "standard", "draft"):
        return params["quality"] == "refine"
    if params.get("width") and max(int(params["width"]), int(params.get("height") or 0)) <= 1344:
        return False
    return (p["settings"].get("video_quality", "dfr") == "dfr"
            and (feats.get("recommended") or {}).get("quality") == "refine")


def _drafting(p: dict[str, Any], params: dict[str, Any]) -> bool:
    """Rechnet diese Videoszene gerade als Entwurf? Zuerst zählt die Szene (params.quality „draft“ seit 1.10.0, oder ihre
    eigene Wahl der höchsten Qualität), sonst das Projekt."""
    own = params.get("quality")
    return own == "draft" or (p["settings"].get("video_quality") == "draft" and own not in ("dfr", "refine"))


def _as_final(p: dict[str, Any]) -> dict[str, Any]:
    """Das Projekt, als stünde es auf höchster Qualität: So wird der fertige Clip zu einem Entwurf gerechnet."""
    return {**p, "settings": {**p["settings"], "video_quality": "dfr"}}


def _draft_view(p: dict[str, Any], s: dict[str, Any], entry: dict[str, Any] | None,
                feats: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """Echter Entwurf (seit 1.10.0, drafts.py): Rechnet die Szene gerade als Entwurf und hat ihr Weg eine eigene erste Stufe,
    dann Projekt und Parameter des *fertigen* Clips; der Auftrag bekommt sie samt `draft` und hört nach dieser Stufe auf.
    None: kein Entwurf, oder einer im kleinen Format wie bis 1.9.16 (Endbild und Schleife bei LTX-2.5, andere Modelle)."""
    params = s.get("params") or {}
    if entry is None or not feats.get("draft_stage") or not _drafting(p, params):
        return None
    final_p = _as_final(p)
    final_params = {k: v for k, v in params.items() if not (k == "quality" and v == "draft")}
    quality = _video_quality(final_p, final_params, entry, feats)
    if drafts.stage(entry, {**final_params, "quality": quality}) is None:
        return None
    return final_p, final_params


def _video_quality(p: dict[str, Any], params: dict[str, Any], entry: dict[str, Any], feats: dict[str, Any]) -> str | None:
    """Qualität einer Videoszene (seit 1.9.16 an einer Stelle: Auftrag, Anzeige und „⇧ Final“): zuerst die Wahl der Szene,
    sonst die des Projekts („Beste“ = der beste gemessene Weg auf dieser Karte). LTX-2.5: DFR nur, wo Modell, Karte und Weg
    es können (nicht mit Endbild, Schleife, Layout; auf Radeons ist Standard vorgewählt); MiniMax H3: „Bestes Bild“ oder ein
    Durchgang. None = das Modell kennt keine Wahl."""
    if entry.get("family") == "ltx25":
        plain = any(params.get(k) for k in ("end_image_asset_id", "loop", "guide_asset_id"))
        own = params.get("quality")
        if own == "draft":  # Entwurf ohne eigene erste Stufe (Endbild, Schleife …): im kleinen Format, _video_size
            return "standard"
        if own and own != "refine":  # „refine“ stammt von einer Szene, die vorher MiniMax H3 rechnete
            return "standard" if own == "dfr" and plain else str(own)
        best = (p["settings"].get("video_quality", "dfr") == "dfr" and feats.get("dfr") and not plain
                and (feats.get("recommended") or {}).get("quality") != "standard")
        return "dfr" if best else "standard"
    if feats.get("refine"):
        return "refine" if _refined(p, params, feats) else "standard"
    return None


def _video_size(model_id: str | None, p: dict[str, Any], params: dict[str, Any]) -> dict[str, int]:
    """Format einer Videoszene im Seitenverhältnis des Projekts: das beste des Modells auf dieser Karte (preselect.video_box;
    LTX-2.5 1920 × 1088, auf Radeons 1280 × 704, MiniMax H3 in einem Durchgang 1344 × 768, Wan 2.2 A14B 1280 × 720, ohne
    Vorwahl 832 × 480), LTX-2.5 in Projekten unter 1080p höchstens 1280 × 704. Rechnet die Szene als Entwurf und hat ihr
    Weg keine eigene erste Stufe (_draft_view), im kleinen Entwurfsformat des Modells (features.draft_final, seit 1.9.16)."""
    w, h = p["settings"]["width"], p["settings"]["height"]
    if params.get("width") and params.get("height"):
        own = {"width": int(params["width"]), "height": int(params["height"])}
        # „⇧ Final“ schrieb bis 1.9.15 auch in Hochformat-Projekten 1920 × 1088 an die Szene: hochkant rechnen
        if h > w and (own["width"], own["height"]) == (1920, 1088):
            own = {"width": 1088, "height": 1920}
        return own
    entry = registry.get_entry(model_id) if model_id else None
    feats = registry.features_for(entry) if entry else {}
    if _refined(p, params, feats):
        return preselect.refine_size(w, h)
    best, grid = preselect.video_box(entry, feats)
    # LTX-2.5 folgt dem Projekt: 1080p-Projekte (1920 × 1080, 1080 × 1920, auch 1080 × 1080 und 1080 × 1350) im besten
    # Format der Karte, kleinere in 720p. Über Vulkan (seit 1.5.0) nie in Projektgröße: auf einer RX 580 wären das Stunden
    if ((entry or {}).get("family") == "ltx25" and (entry or {}).get("engine") != "sdcpp"
            and max(w, h) < 1900 and min(w, h) < 1000 and max(best) > 1280):
        best = (1280, 704)
    draft = (feats.get("draft_final") or {}).get("draft")
    if draft and _drafting(p, params) and draft["w"] * draft["h"] < best[0] * best[1]:
        best = (draft["w"], draft["h"])
    return preselect.fit_size(w, h, best, grid)


def _image_size(p: dict[str, Any], params: dict[str, Any], model_id: str | None = None) -> dict[str, int]:
    """Im Seitenverhältnis des Projekts so viele Bildpunkte wie die Vorwahl des Modells (features.recommended.size,
    etwa Qwen-Image 1,76 MP, FLUX 3 2 MP), sonst rund 1 MP (preselect.image_size)."""
    if params.get("width") and params.get("height"):
        return {"width": int(params["width"]), "height": int(params["height"])}
    w, h = p["settings"]["width"], p["settings"]["height"]
    entry = registry.get_entry(model_id) if model_id else None
    feats = registry.features_for(entry) if entry else {}
    rec = (feats.get("recommended") or {}).get("size")
    # MiniMax H3-Image arbeitet erst ab 4 MP und darf dafür über 2048 je Seite (features.max_side): 16:9 = 2720 × 1536
    return preselect.image_size(w, h, rec[0] * rec[1] if rec else preselect.IMAGE_PIXELS,
                              int(feats.get("max_side") or preselect.IMAGE_MAX_SIDE))


def _last_frame_asset(asset_id: str, title: str = "", folder: str = "") -> str:
    """Letztes Bild eines Videos als Upload-Asset (Startbild für „Anschluss“), in der Medienleiste beschriftet; liegt
    im Projektordner."""
    if not _asset_ok(asset_id):
        raise StudioError(t("Der Clip der vorherigen Szene fehlt: Seine Datei wurde gelöscht oder verschoben. Die Szene davor "
                            "neu erzeugen oder einen anderen Take wählen.",
                            "The clip of the previous scene is missing: its file was deleted or moved. Generate the previous "
                            "scene again or choose another take."))
    path = _source_path(asset_id)
    name = f"{folder}/{db.new_id('upl')}.png" if folder else f"{db.new_id('upl')}.png"
    script = Path(__file__).with_name("video_tools.py")
    proc = subprocess.run([str(comfy.comfy_python()), "-I", str(script), "last-frame", str(path),
                           str(config.ASSET_DIR / name)], capture_output=True, text=True, errors="replace", timeout=300,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode != 0:
        raise StudioError(t("Letztes Bild nicht lesbar.", "Cannot read the last frame."))
    label = t(f"Letztes Bild von „{title}“", f'Last frame of "{title}"') if title else t("Letztes Bild", "Last frame")
    badge = _publish_badge_model([asset_id])
    meta = {"studio_last_frame_of": asset_id, **({"badge_model": badge} if badge else {})}
    return db.create_asset(kind="upload", filename=name, prompt=label, model_id=badge, meta=meta).id


def _frame_asset(asset_id: str, sec: float, folder: str, label: str) -> str | None:
    """Das Bild eines Videos bei `sec` als Bild im Zielordner, None, wenn es sich nicht lesen lässt. Erbt die
    Veröffentlichungs-Marke."""
    name = f"{folder}/{db.new_id('upl')}.png" if folder else f"{db.new_id('upl')}.png"
    script = Path(__file__).with_name("video_tools.py")
    proc = subprocess.run([str(comfy.comfy_python()), "-I", str(script), "frame-at", str(_source_path(asset_id)),
                           str(config.ASSET_DIR / name), f"{sec:.4f}"], capture_output=True, text=True, errors="replace",
                          timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode != 0:
        return None
    badge = _publish_badge_model([asset_id])
    meta = {"studio_still_of": asset_id, "media_s": round(sec, 4), **({"badge_model": badge} if badge else {})}
    return db.create_asset(kind="upload", filename=name, prompt=label, model_id=badge, meta=meta).id


def scene_before(p: dict[str, Any], s: dict[str, Any]) -> dict[str, Any] | None:
    """Die Szene der Bildbahn, die zuletzt vor dieser beginnt."""
    rows = [x for x in p["scenes"] if x["lane"] == "video" and x["id"] != s["id"] and x["start"] < s["start"]]
    return max(rows, key=lambda x: x["start"], default=None)


def _last_shown(p: dict[str, Any], s: dict[str, Any]) -> str | None:
    """Das Bild, mit dem eine Szene im Film endet: das letzte Bild ihres Clips im Schnitt, sonst das ihres Takes nach Vorlauf
    und Länge der Szene; ein Standbild ist es selbst, ohne Take das Startbild. Ein schon gespeichertes Bild wird
    wiederverwendet."""
    take = s.get("take") if _asset_ok(s.get("take")) else None
    if take is None:
        start = (s.get("params") or {}).get("image_asset_id")
        return start if _asset_ok(start) else None
    if _is_image(db.get_asset(take)):
        return take
    frame = frame_ticks(p)
    clip = next((c for c in p["clips"] if c.get("scene_id") == s["id"] and c["asset_id"] == take and c["track"].startswith("V")), None)
    at = (_media_at(clip, clip_length(clip) - frame) if clip
          else ticks(float(_timing_meta(take).get("lead_in_s") or 0.0)) + s["duration"] - frame)
    whole = int(_media(p, take).get("duration") or 0)
    sec = max(0, min(at, whole - frame) if whole else at) / TICKS_PER_SECOND
    for a in db.list_assets(limit=50, query=take, media="image"):
        m = a.meta or {}
        if m.get("studio_still_of") == take and abs(float(m.get("media_s") or -1) - sec) < 0.02 and _asset_ok(a.id):
            return a.id
    title = _brief(s.get("title") or s.get("prompt") or s["id"])
    return _frame_asset(take, sec, project_folder(p), t(f"Letztes Bild von „{title}“", f'Last frame of "{title}"'))


# „Gleicher Ort wie die Szene davor“ (seit 1.10.1): Das letzte Bild der Szene davor geht als erste Vorlage mit, Karten nur für
# die, die dort noch nicht zu sehen sind. Gemessen am 24.12.2026 mit FLUX 3 (1920 × 1088, zwei Varianten): Zimmer, Kamera, Licht
# und die drei Schlafenden blieben, der Vater kam aus seiner Karte dazu, 97 s; nur aus vier Karten entstand ein anderes
# Zimmer in 242 s. Ohne Stilsatz (das Bild trägt den Look) und ohne Ausbau (er erfand sonst Neues dazu).
SAME_PLACE = ("Keep {first} unchanged: the same place, the same camera position and framing, the same light and colors, the same "
              "furniture and objects, and everyone who is already there with the same face, clothes, size and pose. Everyone new "
              "has the same visual style and is lit by the same light. Only what is new in the following description is added.")


def _same_look(p: dict[str, Any], s: dict[str, Any], first: str, people: bool) -> str:
    """Satz für „Gleicher Ort“: So ist das Neue gezeichnet. Nur mit „the same visual style“ kam ein neuer Vater fotografischer
    heraus als die Figuren daneben (gemessen 24.12.2026, FLUX 3 Klein). Der Gesichtssatz des Stils bleibt weg: „Big shining eyes“ zog
    den Blick zur Kamera, die Augenform bringt die Karte mit. Ein fotografischer Stil braucht den Satz nicht."""
    own = str((s.get("params") or {}).get("style") or "")
    style = None if own == "none" else styles.get(own) or _film_style(p)
    if style is None or style.photo or not style.medium:
        return ""
    film = f"Everyone new is a character of {style.film}" if people and style.film else "Everything new belongs to the same film"
    return f"{film}, drawn in exactly the same way as what is already in {first}, never as a photo. {style.medium}"


def _same_place(p: dict[str, Any], s: dict[str, Any]) -> tuple[str, set[str]]:
    """Vorlage für „Gleicher Ort“: das letzte Bild der Szene davor und die Karten, die darin schon zu sehen sind (nur von
    hinten gezeigte zählen nicht: ihr Gesicht kennt das Bild nicht)."""
    before = scene_before(p, s)
    asset = _last_shown(p, before) if before is not None else None
    if asset is None:
        raise StudioError(t("„Gleicher Ort“ braucht ein Bild der Szene davor: erst deren Clip oder Startbild erzeugen.",
                            '"Same place" needs a picture of the scene before: generate its clip or start image first.'))
    q = before.get("params") or {}
    views = q.get("cast_views") or {}
    return asset, {c for c in q.get("characters") or [] if set(views.get(c) or ("main",)) != {"back"}}


def still_at(pid: str, clip_id: str, at: int) -> str:
    """„Standbild hier ins Material“ (seit 27.11.2026): das Bild eines Videoclips an der Stelle `at` (Zeitleiste, Ticks)
    als Bild im Projektordner, beschriftet mit Zeit und Clip. Für den Rollenwechsel von Hand: das Bild am Schnittpunkt
    wird mit „✎ Überarbeiten“ zur nächsten Rolle und dann Startbild des nächsten Clips. Erbt die Veröffentlichungs-Marke."""
    p = load(pid)
    c = _find(p["clips"], clip_id, t("Clip", "clip"))
    if _media(p, c["asset_id"])["kind"] != "video":
        raise StudioError(t("Ein Standbild geht nur aus einem Videoclip.", "A still only comes from a video clip."))
    at = max(c["start"], min(int(at), c["start"] + clip_length(c) - frame_ticks(p)))
    media_s = _media_at(c, at - c["start"]) / TICKS_PER_SECOND
    src = db.get_asset(c["asset_id"])
    title = _brief(src.prompt if src is not None else "") or c["asset_id"]
    sec = f"{media_s:.2f}"
    found = _frame_asset(c["asset_id"], media_s, project_folder(p),
                         t(f"Bild bei {sec.replace('.', ',')} s von „{title}“", f'Frame at {sec} s of "{title}"'))
    if found is None:
        raise StudioError(t("Standbild nicht lesbar.", "Cannot read the still."))
    return found


def _publish_badge_model(asset_ids: list[str]) -> str:
    """model_id eines verwendeten Modells, dessen Ergebnisse nicht veröffentlicht werden dürfen (MiniMax H3), auch über
    Abgeleitetes (hochgerechnete Clips: meta.badge_model), sonst "". Export und letztes Bild tragen sie weiter.
    Unabhängig vom Lizenzhaken: Verlauf und Material prüfen ihn bei jeder Anzeige (vorher wurde er beim Anlegen
    geprüft, ein später widerrufener Haken blieb dann unsichtbar)."""
    for aid in asset_ids:
        badge = registry.badge_model_of(db.get_asset(aid))
        if badge:
            return badge
    return ""


def _best_of(asset_ids: list[str]) -> str:
    """Der Take, den eine Szene nach einem Auftrag bekommt: bewertete Takes (Chatterbox, seit 1.9.8: meta.rank 1 = richtige
    Wörter und ähnlichste Stimme) den besten, sonst wie bisher den letzten."""
    for asset_id in asset_ids:
        asset = db.get_asset(asset_id)
        if asset is not None and (asset.meta or {}).get("rank") == 1:
            return asset_id
    return asset_ids[-1]


def _known_model(model_id: str | None, kind: str) -> str | None:
    """Das Modell der Szene, wenn es es noch gibt, es zur Art passt (nach einem Wechsel der Art stand sonst ein
    Videomodell an einer Standbild-Szene) und auf dieser Karte rechnet, sonst das aktive (etwa nach dem Entfernen von
    ACE-Step, seit 1.9.16 auch nach einem Kartenwechsel und in Projekten von einem anderen Rechner; die Szene behält ihre
    Wahl für den Fall, dass die alte Karte wiederkommt)."""
    entry = registry.get_entry(model_id) if model_id else None
    if entry is not None and entry.get("kind") == kind and registry.usable_here(entry):
        there = None if registry.is_installed(entry) else registry.version_there(entry)
        return there["id"] if there else model_id  # Remote-GPU: dasselbe Modell in der Fassung, die dort liegt
    return registry.get_active_model(kind)


# Was nur LTX-2.5 kann (jobs._check_video_options lehnt es bei anderen Modellen ab): Wird eine Szene auf Kandinsky 6, Wan
# oder MiniMax umgestellt, bleibt es in ihren params, geht aber nicht mit in den Auftrag, wie Layout-Video und
# Tonbeschreibung. Sonst scheiterte jeder Lauf an einer Wahl, die die Oberfläche bei diesen Modellen gar nicht zeigt.
LTX25_ONLY = ("quality", "temporal_upscale", "motion_speed", "end_image_asset_id", "loop", "audio_asset_id",
              "lip_delay_ms", "fast_decode", "img_compression")


def _ltx25(model_id: str | None) -> bool:
    entry = registry.get_entry(model_id) if model_id else None
    return entry is not None and entry.get("family") == "ltx25"


def _hears(model_id: str | None) -> bool:
    """Nimmt das Videomodell einen vorgegebenen Ton, dem Bild und Lippen folgen (features.audio_input: LTX-2.5, LongCat)?"""
    entry = registry.get_entry(model_id) if model_id else None
    return entry is not None and bool((entry.get("features") or {}).get("audio_input"))


def _dependencies(p: dict[str, Any], s: dict[str, Any]) -> list[str]:
    """Szenen, auf deren Take diese wartet: die Vorlage eines Anschlusses (Video), die Szene, deren Stimme eine
    Sprecher-Szene übernimmt (params.voice_from, seit 0.5.21, auch über ihre Figur) und die Sprecher-Szene, deren Satz
    eine Videoszene spricht (params.audio_from, seit 0.5.24, nur mit LTX-2.5 und LongCat)."""
    if s["lane"] == "voice":
        source = _voice_settings(p, s).get("voice_from")
        return [source] if source else []
    deps = [s["chain_from"]] if s.get("chain_from") else []
    audio = (s.get("params") or {}).get("audio_from")
    if _speaks(s) and audio not in deps:
        deps.append(audio)
    return deps


def _voice_root(take: Any, language: Any = None) -> tuple[str, str, str] | None:
    """Woher ein gesprochener Take seine Stimme hat (seit 1.12.4): die Aufnahme dahinter, bei einer Kette der erste Take, als
    (Asset, Wortlaut, Akzent). None: Er ist selbst der Anfang (beschriebene Stimme, eigene Datei), oder die Vorlage ist weg
    oder gäbe in dieser Sprache nur den Stimmklang (dann ist der Take mit seinem Text die genauere)."""
    found, seen = None, set()
    while take is not None and take.id not in seen:
        seen.add(take.id)
        meta = take.meta or {}
        used = meta.get("voice_reference")
        ref = db.get_asset(str(meta["voice_asset_id"])) if meta.get("speech") and meta.get("voice_asset_id") else None
        if ref is None or not (isinstance(used, dict) or str(used or "").startswith("text")) or not db.asset_file(ref.filename).exists():
            break
        accent = "remove" if meta.get("accent") == "remove" else "keep"
        said = str(meta.get("voice_text") or ((ref.meta or {}).get("recorded") or {}).get("said") or "").strip()
        if accent == "remove" or not said:  # ohne Wortlaut trifft nur Chatterbox die Sprechweise
            model = registry.pick_speech_model(language, None, {**(ref.meta or {}), "model_id": ref.model_id}, False, accent)
            if (registry.get_entry(model or "") or {}).get("family") != "chatterbox":
                break
        found = (ref.id, said, accent)
        take = ref
    return found


def _voice_request(p: dict[str, Any], s: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    """Sprecher-Szene: Der Prompt ist der Text. Die Stimme kommt aus params.voice (Beschreibung), params.voice_from
    (gleiche Stimme wie eine andere Sprecher-Szene: die Aufnahme hinter deren gewähltem Take, sonst der Take selbst, je mit
    Text) oder
    params.voice_asset_id (eine Aufnahme, mit params.voice_text wortgenau); mit params.character aus der Figur
    (_voice_settings). Ohne Angabe wählt das Modell selbst."""
    if not registry.get_active_model("speech"):
        raise StudioError(t("Kein Sprachmodell installiert: unter „Modelle“ Qwen3-TTS (Stimme aus einer Beschreibung) "
                            "oder Chatterbox (Stimme aus einer Aufnahme, 19 Sprachen) laden.",
                            "No speech model installed: download Qwen3-TTS (a voice from a description) or Chatterbox "
                            "(a voice from a recording, 19 languages) under “Models”."))
    voice = _voice_settings(p, s)
    # Seit 1.9.8: das Modell der Szene nur, wenn es ihre Sprache spricht; sonst wählt jobs._tts nach Sprache und Stimme
    # (Türkisch, Stimme aus einer echten Aufnahme: Chatterbox)
    lang = str(voice.get("language") or "auto").lower()
    own = registry.get_entry(s["model_id"]) if s.get("model_id") else None
    model_id = s["model_id"] if (own is not None and own.get("kind") == "speech" and registry.usable_here(own)
                                 and (lang == "auto" or lang in registry.speech_languages(own))) else None
    voice_asset, voice_text = voice.get("voice_asset_id") or None, str(voice.get("voice_text") or "")
    # ein Take als Vorlage klingt schon, wie er soll; die Wahl gilt der Aufnahme
    accent = "remove" if voice.get("accent") == "remove" and not voice.get("voice_from") else "keep"
    if voice.get("voice_from"):
        source = _ref_scene(p, voice["voice_from"], "Die Szene, deren Stimme diese übernimmt,", "The scene whose voice this one takes")
        if source["lane"] != "voice" or source["id"] == s["id"]:
            raise StudioError(t("„Gleiche Stimme wie“ braucht eine andere Sprecher-Szene.",
                                "“Same voice as” needs another narrator scene."))
        if not source.get("take"):
            raise StudioError(t("Die Szene, deren Stimme diese übernimmt, hat noch keinen Take.",
                                "The scene whose voice this one takes over has no take yet."))
        take = db.get_asset(source["take"])
        meta = (take.meta or {}) if take is not None else {}
        voice_asset = source["take"]
        # Wortgenau nur, wenn die Vorlage selbst gesprochen wurde (meta.text); bei einer fremden Aufnahme der Text,
        # den ihre Szene dafür nennt, sonst nur der Stimmklang
        voice_text = meta.get("text") if meta.get("speech") else str((source.get("params") or {}).get("voice_text") or "")
        # Seit 1.12.4: Die Aufnahme trifft die Stimme besser als der kurze Take, der aus ihr entstand (Ähnlichkeit zu einer
        # anderen Aufnahme, 5 Sätze: Qwen3-TTS 0,961 statt 0,941, Chatterbox 0,950 statt 0,903; notizen/audio.md)
        root = _voice_root(take, lang)
        if root is not None:
            voice_asset, voice_text, accent = root
            own = source.get("params") or {}
            if own.get("voice_asset_id") == voice_asset:  # derselbe Ausschnitt der Aufnahme
                params = {**{k: own[k] for k in ("voice_start_s", "voice_end_s") if own.get(k) is not None}, **params}
    if model_id and voice_asset and lang != "auto":
        # Stimme aus einer echten Aufnahme (kein Take von Qwen3-TTS) oder mit Akzent, der bleiben soll: das Modell wählt
        # jobs._tts nach Messung, auch wenn die Szene noch das Modell trägt, das bei ihrem Anlegen aktiv war
        ref = db.get_asset(voice_asset)
        ref_family = str((registry.get_entry(ref.model_id) or {}).get("family") or "") if ref and ref.model_id else ""
        if (ref is None or not (ref.meta or {}).get("speech") or ref_family != "qwen3_tts"
                or registry.kept_accent(lang, ref.meta)):
            model_id = None
    extra = {k: params[k] for k in ("takes", "exaggeration", "cfg_weight", "voice_start_s", "voice_end_s")
             if params.get(k) is not None}
    req = GenerateSpeechRequest(text=s["prompt"], voice=str(voice.get("voice") or ""), voice_asset_id=voice_asset,
                                voice_text=voice_text or "", language=voice.get("language") or "auto", accent=accent,
                                seed=params.get("seed"), model_id=model_id, **extra)
    return {**req.model_dump(), "studio_project": p["id"]}


def _scene_frames(secs: float, entry: dict[str, Any] | None, feats: dict[str, Any]) -> tuple[int, int]:
    """Bildrate und Bildzahl für eine Szene dieser Länge: auf dem Raster des Modells aufgerundet, damit der Take die ganze
    Szene füllt (seit 0.5.26, für alle Raster seit 1.9.16: MiniMax rundete auf den nächsten Wert, eine 4-s-Szene bekam 90
    statt 107 Bilder und am Ende 0,25 s Schwarz), und in den Grenzen des Modells (Wan 2.2 A14B: 81 Bilder = 5 s)."""
    fps = int(feats.get("fps") or 16)
    frames = workflows.frames_to_fill(secs, fps, (entry or {}).get("workflow"))
    highest = min(workflows.LTX25_MAX_FRAMES, int(feats.get("max_frames") or workflows.LTX25_MAX_FRAMES))
    return fps, min(highest, max(int(feats.get("min_frames") or 9), frames))


def _lead_frames(p: dict[str, Any], s: dict[str, Any], params: dict[str, Any], model_id: str | None, frames: int,
                 fps: float, step: int) -> int:
    """Vorlauf einer LTX-2.5-Szene mit Startbild in Bildern (settings.lead_in_s, sonst LEAD_IN_S). Wer zum Song spielt
    („nur Begleitung“), bekommt BAND_LEAD_IN_S: Er braucht rund 2 s, bis er im Takt ist. Nicht, wenn vor der Szene noch gar
    nichts vom Song zu hören ist, und nicht, wenn der Clip damit nicht mehr in den Grafikspeicher passt."""
    lead_s = float(p["settings"].get("lead_in_s", LEAD_IN_S) or 0.0)
    if lead_s <= 0:
        return 0
    usual = max(step, round(lead_s * fps / step) * step)
    longer = round(BAND_LEAD_IN_S * fps / step) * step
    if params.get("song_sync") != "backing" or longer <= usual:
        return usual
    song = _song_at(p, s["start"])
    if song is None or s["start"] - song["start"] <= ticks(lead_s):
        return usual
    entry = registry.get_entry(model_id) if model_id else None
    feats = registry.features_for(entry or {})
    fits = registry.ltx_fits(feats, params).get(registry.ltx_limit(_video_quality(p, params, entry or {}, feats), params.get("temporal_upscale")))
    size = _video_size(model_id, p, params)
    if frames + longer > workflows.LTX25_MAX_FRAMES or fits and (frames + longer) * size["width"] * size["height"] / 1e6 > fits:
        return usual
    return longer


def _speaking_line(s: dict[str, Any]) -> str:
    """Der Prompt für eine Videoszene ohne Text, wenn ihr Modell nur eine Aufnahme sprechen lässt (LongCat): Foto und
    Aufnahme reichen dort, wie unter „Generieren“. Sonst leer."""
    if s["lane"] != "video" or s.get("kind") == "image":
        return ""
    entry = registry.get_entry(_known_model(s.get("model_id"), "video") or "")
    return str((registry.features_for(entry) if entry else {}).get("speaking_prompt") or "")


def _job_request(p: dict[str, Any], s: dict[str, Any], dry: bool = False) -> tuple[str, dict[str, Any]]:
    """Die Anfrage, wie sie auch /api/generate/* bekäme (dieselbe Prüfung durch das Schema). `dry` (Schätzung, seit
    0.5.42): nichts anlegen, das letzte Bild einer Vorlage nur als vorhanden annehmen."""
    params = dict(s.get("params") or {})
    if not s.get("prompt", "").strip():
        s = {**s, "prompt": _speaking_line(s)}
        if not s["prompt"]:
            raise StudioError(t("Die Szene hat noch keinen Prompt.", "The scene has no prompt yet."))
    secs = seconds(s["duration"])
    if s["lane"] == "voice":
        return "tts", _voice_request(p, s, params)
    if s["lane"] in ("music", "sfx"):
        want = round(min(secs, 300.0), 2)
        model_id = _known_model(s.get("model_id"), "audio")
        if model_id != s.get("model_id"):  # ohne eigene Wahl eins, das die Länge schafft (seit 1.9.16)
            model_id = registry.audio_model_for(want)
        try:
            jobs.check_audio_length({"seconds": want, "model_id": model_id})
        except ValueError as exc:
            raise StudioError(str(exc)) from exc
        req = GenerateAudioRequest(prompt=s["prompt"], model_id=model_id,
                                   seconds=want,
                                   **{k: v for k, v in params.items() if k in ("seed", "bpm", "key_scale",
                                                                               "time_signature", "steps", "cfg")})
        return "txt2audio", {**req.model_dump(), "studio_project": p["id"]}
    if s["kind"] == "image":
        model_id = _known_model(s.get("model_id"), "image")
        shape = _structure(params)
        if shape:
            model_id = structure_model(model_id)
            if params.get("reference_asset_ids"):  # dieses Modell nimmt keine Referenzbilder; der Auftrag bräche damit ab
                params.pop("reference_asset_ids")
        # Figuren im Bild (seit 0.5.24): ihre LoRAs, die zum Modell passen, und ihre Trigger-Wörter; seit 1.9.0 dazu
        # die Bilder ihrer Karten als Referenzen, wenn die Szene keine eigenen hat
        refs, cast_text = ([], "") if params.get("reference_asset_ids") else _scene_cast(p, s, model_id)
        look, prompt = _character_look(p, {**s, "prompt": _styled(p, s, s["prompt"], "image", cast_text)}, model_id, params)
        req = GenerateImageRequest(prompt=prompt, model_id=model_id, **_image_size(p, params, model_id), loras=look,
                                   **{k: v for k, v in params.items() if k in ("seed", "steps", "cfg",
                                                                               "negative_prompt",
                                                                               "reference_asset_ids",
                                                                               "reference_megapixels", "own_kernels")
                                      and v is not None and not (k == "reference_asset_ids" and refs)},
                                   **({"reference_asset_ids": refs} if refs else {}), **shape)
        return "txt2img", {**req.model_dump(), "studio_project": p["id"]}
    model_id = _known_model(s.get("model_id"), "video")
    entry = registry.get_entry(model_id) if model_id else None
    feats = registry.features_for(entry) if entry else {}
    draft = _draft_view(p, s, entry, feats)
    if draft is not None:  # Entwurf mit eigener erster Stufe: der Auftrag ist der des fertigen Clips
        p, params = draft
    fps, frames = _scene_frames(secs, entry, feats)
    step = workflows.frame_grid((entry or {}).get("workflow"))[0]
    # audio_asset_id: ein vorgegebener Ton, etwa ein schon abgenommener Satz, damit die Stimme gleich bleibt (Nutzer
    # 27.10.); die Länge kommt dann vom Ton. Referenzbilder und Beschleuniger für Modelle, die sie nennen (MiniMax
    # H3); was die Szene offen lässt, ergänzt der Server mit der Empfehlung des Modells (recommended).
    extra = {k: v for k, v in params.items() if k in ("seed", "steps", "cfg", "negative_prompt",
                                                      "end_image_asset_id", "quality", "motion_speed",
                                                      "audio_asset_id", "lip_delay_ms", "loop", "temporal_upscale", "crf",
                                                      "img_compression",
                                                      "reference_asset_ids", "sparse_attention", "int8_attention", "step_cache",
                                                      "own_kernels", "recommended", "fast_decode", "minimax_format")
             and v is not None}  # zurückgesetzte Felder der Szene (null): die Vorgabe des Modells
    if _ltx25(model_id):
        # „Bestes Bild“ stammt von einer Szene, die vorher MiniMax H3 rechnete: hier gilt die Vorgabe des Projekts. DFR
        # geht nicht mit Endbild, Schleife und Layout („⇧ Final“ schrieb es bis 1.9.15 trotzdem an die Szene, und jeder
        # weitere Lauf scheiterte)
        dropped = extra.get("quality") == "dfr"
        extra["quality"] = _video_quality(p, params, entry or {}, feats)
        if dropped and extra["quality"] != "dfr":
            extra.pop("temporal_upscale", None)
    else:
        for key in LTX25_ONLY:
            # Endbild: auch Wan 2.2 Rapid AIO und MiniMax H3 (bis 1.9.15 fiel es hier ohne Hinweis weg), Schleife MiniMax H3,
            # Startbild-Kompression LTX-2.3
            if key != "quality" and feats.get({"end_image_asset_id": "end_image", "audio_asset_id": "audio_input"}.get(key, key)):
                continue
            extra.pop(key, None)
        if feats.get("refine"):  # MiniMax H3 (seit 1.9.15): „Bestes Bild“ oder ein Durchgang, ausdrücklich
            extra["quality"] = _video_quality(p, params, entry or {}, feats)
    # Figuren im Bild (seit 0.5.24): ihre LoRAs, die zum Modell passen, und ihre Trigger-Wörter
    look, prompt = _character_look(p, {**s, "prompt": _styled(p, s, s["prompt"], "video")}, model_id, params)
    if look:
        extra["loras"] = look
    # Kandinsky 6: was zu hören ist, getrennt vom Bild (seit 0.5.40 auch im Studio)
    if feats.get("audio_prompt") and str(params.get("audio_prompt") or "").strip():
        extra["audio_prompt"] = str(params["audio_prompt"])
    # Layout-To-Render (LTX-2.5, seit 0.5.40 auch im Studio): ein grobes Layout-Video gibt Kamera und Bewegung vor. Das
    # geht nicht mit DFR; was sonst nicht dazu passt (Endbild, Schleife, Ton), nennt der Auftrag.
    if entry and entry.get("family") == "ltx25" and params.get("guide_asset_id"):
        extra["guide_asset_id"] = params["guide_asset_id"]
    elif entry and feats.get("guide_video") and params.get("guide_asset_id"):
        # MiniMax H3, Referenz-Fassung (seit 1.8.5): das Vorlagenvideo als <Video 1>, dazu die Referenzbilder
        extra["guide_asset_id"] = params["guide_asset_id"]
    if _speaks(s):
        # Die Figur spricht ihren Satz aus der Sprecher-Szene (deren Take, in der Stimme der Figur); LTX-2.5 bewegt
        # die Lippen dazu, die Länge kommt vom Ton
        source = _ref_scene(p, params["audio_from"], "Die Sprecher-Szene für den Ton", "The narrator scene for the sound")
        if source["lane"] != "voice":
            raise StudioError(t("„Was im Bild gesprochen wird“ braucht eine Sprecher-Szene.",
                                "“What is spoken in the picture” needs a voice scene."))
        if not source.get("take"):
            raise StudioError(t("Die Sprecher-Szene für den Ton hat noch keinen Take: sie zuerst erzeugen.",
                                "The narrator scene for the sound has no take yet: generate it first."))
        extra["audio_asset_id"] = source["take"]
        # Seit 0.5.26: Ist die Szene länger als der Satz, füllt das Video die Szene (der Ton bekommt Stille dahinter);
        # vorher endete es mit dem Ton, und im Schnitt blieb bis zur nächsten Szene eine schwarze Lücke
        extra["audio_pad"] = True
    elif _own_sound(s):
        extra["audio_pad"] = True  # ebenso bei einem vorgegebenen Ton (seit 1.10.0)
    elif feats.get("needs_sound"):
        raise StudioError(t(
            f"„{entry['name']}“ bewegt den Mund zu einer Aufnahme: Bitte dieser Szene unter „Vorlagen und Ton“ einen Satz der "
            "Sprecherstimme oder eine Aufnahme geben, oder für Szenen ohne Sprache LTX-2.5 wählen.",
            f"“{registry.display_name(entry)}” moves the mouth to a recording: please give this scene a line of the narrator voice "
            "or a recording under “References and sound”, or choose LTX-2.5 for scenes without speech."))
    image_id = params.get("image_asset_id")
    chain_id = None
    sings = _sings(s)
    if sings and _speaks(s):
        raise StudioError(t("Eine Szene folgt entweder dem Song oder einem gesprochenen Satz, nicht beidem.",
                            "A scene follows either the song or a spoken line, not both."))
    if entry is not None and workflows.start_use(entry) is None:
        # Reines Text- oder Referenzmodell: Das Startbild der Szene bleibt gemerkt und unbenutzt (die Seite sagt es dort);
        # ein Anschluss ließe sich gar nicht erfüllen
        image_id = None
        if s.get("chain_from"):
            raise StudioError(t(
                f"{entry['name']} nimmt kein Startbild und kann nicht an die Szene davor anschließen. Ein Modell mit "
                "Startbild wählen (LTX-2.5) oder den Anschluss lösen.",
                f"{entry['name']} takes no start image and cannot continue the scene before. Choose a model with a start "
                "image (LTX-2.5) or remove the chain."))
    if s.get("chain_from"):
        source = _ref_scene(p, s["chain_from"], "Die Szene, an die diese anschließt,", "The scene this one continues")
        if not source.get("take"):
            raise StudioError(t("Für den Anschluss braucht die vorherige Szene erst ein Video.",
                                "For the chain, the previous scene needs a video first."))
        take = db.get_asset(source["take"])
        # Latent-Kette (seit 0.5.17): Mit LTX-2.5 beginnt der Anschluss mit der letzten Sekunde der Vorlage (fest
        # übernommen) und setzt deren Bewegung fort; beim Übernehmen blendet der Schnitt über genau diese Bilder.
        # Gemessen 30.10.: Die Naht ragte nur 1,4-1,6-fach über die Nachbarschritte, mit dem letzten Bild als
        # Startbild 1,9-2,5-fach. Sonst (anderes Modell, Endbild, Schleife, Ton, 48 fps) wie bisher das letzte Bild.
        latent = (entry is not None and entry.get("family") == "ltx25" and take is not None and take.kind == "video"
                  and float((take.meta or {}).get("fps") or 24) <= 30
                  and not sings
                  and not any(extra.get(k) for k in ("end_image_asset_id", "loop", "audio_asset_id",
                                                     "temporal_upscale", "guide_asset_id")))
        if latent:
            chain_id = source["take"]
            # Nach den übernommenen Bildern mindestens die ganze Szene neu rechnen (aufrunden statt runden), sonst
            # fehlten bei Längen, die nicht auf 8 Bilder aufgehen, am Ende Bilder; das Übernehmen schneidet den Rest ab
            frames = min(workflows.LTX25_MAX_FRAMES,
                         max(9, -(-int(round(secs * fps * 1000)) // (step * 1000)) * step + 1))
        else:
            image_id = (source["take"] if dry
                        else _last_frame_asset(source["take"], source.get("title") or "", project_folder(p)))
    # Vorlauf (seit 1.9.2; Music Clip 10.12.2026: LTX-2.5 stand nach dem Startbild 0,6-1,2 s, im Film standen Clips
    # 0,3-0,7 s): mit Startbild rund 1,4 s länger rechnen, der Schnitt steigt danach ein (meta.lead_in_s). Nicht mit
    # Endbild, Schleife oder Layout-Video (dort zählt das Ende bzw. die Vorlage) und nicht in der Latent-Kette
    if (_ltx25(model_id) and image_id and not chain_id
            and not any(extra.get(k) for k in ("end_image_asset_id", "loop", "guide_asset_id"))
            and (lead_frames := _lead_frames(p, s, params, model_id, frames, fps, step))):
        frames = min(workflows.LTX25_MAX_FRAMES, frames + lead_frames)
        extra["lead_in_s"] = round(lead_frames / fps, 4)
    if sings:
        # Lippensynchron zum Song (seit 1.9.3; Music Clip: jede Einstellung bekam ihren Songabschnitt samt 1,4 s Song
        # davor, LTX-2.5 baute ihn im Clip nach, Treffer 0,99, die Lippen saßen auf dem Gesang)
        lead_ticks = ticks(float(extra.get("lead_in_s") or 0.0))
        extra["audio_asset_id"] = ("dry" if dry else
                                   _song_excerpt(p, s, s["start"] - lead_ticks, frames / fps))
        extra["audio_lead_included"] = True  # der Ausschnitt beginnt schon am Vorlauf (seit 1.9.5, vorher doppelt)
        if params.get("song_sync") == "backing" and extra.get("lip_delay_ms") is None:
            extra["lip_delay_ms"] = workflows.LTX25_BEAT_DELAY_MS
        extra.pop("audio_pad", None)
    if draft is not None:
        extra["draft"] = True
    req = GenerateVideoRequest(prompt=prompt, model_id=model_id, frames=frames, fps=fps,
                               image_asset_id=None if chain_id else image_id, chain_asset_id=chain_id,
                               **_video_size(model_id, p, params), **extra)
    return "txt2video", {**req.model_dump(), "studio_project": p["id"]}


def _carry_ticks(asset_id: str) -> int:
    """Latent-Kette (seit 0.5.17): Länge des Anfangs, den ein Take von seiner Vorlage übernommen hat (meta.carry_frames
    mit chain_asset_id, bei der Bildrate des Takes), sonst 0. Verlängerte Videos tragen nur carry_frames, die sind
    schon zusammengefügt."""
    a = db.get_asset(asset_id)
    meta = (a.meta or {}) if a is not None else {}
    n = int(meta.get("carry_frames") or 0)
    if not n or not meta.get("chain_asset_id"):
        return 0
    return ticks(n / float(meta.get("fps") or 24))


def _chain_start(p: dict[str, Any], track: str, asset_id: str, start: int) -> int:
    """Wo ein Take beim Übernehmen beginnt, dessen Szene bei `start` liegt. Latent-Kette: Seine ersten Bilder sind die
    letzten seiner Vorlage. Liegt die Vorlage auf derselben Spur und läuft bis dorthin, beginnt er bildgenau, wo diese
    Bilder in ihr laufen (ihr Take ist mit 8n+1 Bildern meist ein Bild länger als ihre Szene; um ein Bild versetzt
    zeigte die Überblendung jede Bewegung doppelt), sonst um die Überlappung vor dem Szenenanfang."""
    carry = _carry_ticks(asset_id)
    if not carry:
        return start
    source = (db.get_asset(asset_id).meta or {}).get("chain_asset_id")
    for c in p["clips"]:
        # die Vorlage auch hochskaliert im Schnitt (_origin)
        if c["track"] != track or _origin(c["asset_id"], True) != _origin(source, True) or clip_speed(c) != 1.0:
            continue
        at = c["start"] - c["in"] + (_media(p, source)["duration"] or 0) - carry
        if c["start"] < at <= clip_end(c) and abs(at - (start - carry)) <= ticks(0.5):
            return at
    return start - carry


def _chain_place(p: dict[str, Any], track: str, asset_id: str, start: int) -> tuple[int, int]:
    """(Start, übersprungener Anfang) eines neuen Clips, dessen Szene bei `start` liegt. Latent-Kette mit der Vorlage direkt
    davor: _chain_start, der Clip beginnt mit den übernommenen Bildern unter einer Überblendung. Liegt dort etwas anderes
    (Zwischenschnitt A, X, B mit B an A) oder nichts, beginnt er am Szenenanfang nach den übernommenen Bildern: Bis 1.9.16
    lief die letzte Sekunde von A über dem Ende von X noch einmal."""
    carry = _carry_ticks(asset_id)
    if not carry:
        return start, 0
    source = _origin((db.get_asset(asset_id).meta or {}).get("chain_asset_id"), True)
    before = [c for c in p["clips"] if c["track"] == track and c["start"] < start
              and clip_end(c) >= start - carry - ticks(0.5)]  # auch schon um die Überblendung gekürzt
    last = max(before, key=lambda c: c["start"], default=None)
    if last is None or _origin(clip_source(last), True) != source:
        return start, carry
    return _chain_start(p, track, asset_id, start), 0


def _measure_sound(p: dict[str, Any], s: dict[str, Any]) -> None:
    """Länge eines vorgegebenen Tons einmal messen und merken (_own_sound_s); nicht lesbar: der Auftrag sagt es."""
    if _own_sound(s):
        with contextlib.suppress(StudioError):
            _media(p, s["params"]["audio_asset_id"])


def _untouched(p: dict[str, Any], s: dict[str, Any], start: int, c: dict[str, Any]) -> bool:
    """Liegt der Clip noch so, wie Übernehmen ihn gelegt hat: ab Medienanfang (LTX-2.5 mit Startbild: nach dem Vorlauf,
    bis 1.9.15 galten solche Clips als bearbeitet und neue Takes kamen nicht in den Schnitt) und so lang wie seine Szene.
    Latent-Kette:
    Ein Take mit übernommenem Anfang ist um die Überlappung länger, seine Vorlage endet dort, wo er beginnt."""
    enter, carry = c["in"] - _lead_ticks(clip_source(c)), _carry_ticks(clip_source(c))
    skipped = carry > 0 and abs(enter - carry) <= frame_ticks(p)  # nach den übernommenen Bildern eingestiegen (_chain_place)
    if abs(enter) > frame_ticks(p) and not skipped:  # Einstieg nach dem Vorlauf ist der Normalfall
        return False
    expected = start + s["duration"] - (start if skipped else _chain_start(p, c["track"], c["asset_id"], start))
    if abs(clip_length(c) - expected) <= frame_ticks(p):
        return True
    if _follows_take(s) and clip_speed(c) == 1.0:
        if c.get("laid") == [c["in"], c["out"]]:  # seine Szene ist seitdem länger oder kürzer (_remember_laid)
            return True
        # Ein Satz ist so lang wie sein Take, und die Szene folgt schon dem neuen (_fit_voice): Spielt der Clip seinen
        # eigenen Take bis zum Ende, hat ihn niemand geschnitten. Bis 1.9.15 galt jeder neu gesprochene Satz als „von dir
        # geschnitten“ und war beim Übernehmen nicht vorgewählt
        with contextlib.suppress(StudioError):
            own = int(_media(p, clip_source(c))["duration"] or 0)
            if own and abs(c["out"] - own) <= frame_ticks(p):
                return True
            # vom nächsten Clip begrenzt (_refit); wer selbst genau dort geschnitten hat, bekommt dasselbe wieder
            if own > c["out"] and any(d is not c and d["track"] == c["track"] and d["start"] == clip_end(c) for d in p["clips"]):
                return True
    follower = next((d for d in p["clips"] if d["track"] == c["track"] and d["start"] == clip_end(c)), None)
    if (follower is None or (follower.get("transition") or {}).get("kind") != "dissolve"
            or not _carry_ticks(follower["asset_id"]) or clip_length(c) >= expected):
        return False
    return (db.get_asset(follower["asset_id"]).meta or {}).get("chain_asset_id") == c["asset_id"]


def _resolve_chain_markers(p: dict[str, Any]) -> None:
    """Anschluss-Marker: Die Videoszene, die am Marker (± eine halbe Sekunde) beginnt, startet mit dem letzten Bild
    der Videoszene davor, wenn sie nicht schon eine eigene Vorlage hat."""
    half = ticks(0.5)
    video = [s for s in p["scenes"] if s["lane"] == "video"]
    for m in p["markers"]:
        if m["kind"] != "chain":
            continue
        after = next((s for s in video if abs(s["start"] - m["at"]) <= half), None)
        before = [s for s in video if s["start"] + s["duration"] <= m["at"] + half and s is not after]
        if after is not None and before and not after.get("chain_from") and after["kind"] == "video":
            after["chain_from"] = max(before, key=lambda s: s["start"])["id"]
            after["chain_marker"] = m["id"]  # nur abgeleitet, wird nicht gespeichert


def _busy(s: dict[str, Any]) -> bool:
    return bool(s.get("jobs") or s.get("waiting_for"))


KIND_ORDER = {"audio": 0, "speech": 0, "image": 1, "video": 2}


def _job_kind(s: dict[str, Any]) -> str:
    if s["lane"] == "voice":
        return "speech"
    if s["lane"] != "video":
        return "audio"
    return "image" if s["kind"] == "image" else "video"


def _model_of(s: dict[str, Any]) -> str:
    return _known_model(s.get("model_id"), _job_kind(s)) or ""


# Szenen, die ein Aufruf von generate gerade abschickt, je Projekt (seit 1.8.1, Doppelklick)
_generating: dict[str, set[str]] = {}


async def generate(pid: str, scene_ids: list[str] | None = None, final: bool = False) -> dict[str, Any]:
    """Aufträge für die Szenen abschicken (alle ohne Take, wenn keine genannt sind). Fehler je Szene, kein Abbruch.
    Eine Anschluss-Szene, deren Vorlage gerade erst entsteht, wartet darauf und wird danach abgeschickt.
    final (seit 1.9.16) = „⇧ Final“: aus den Entwürfen unter den Szenen (ohne scene_ids aus allen) die fertigen Clips; was
    kein Entwurf ist, bleibt, wie es ist."""
    mine: set[str] = set()
    finals: dict[str, dict[str, Any]] = {}
    if final:
        def find() -> dict[str, dict[str, Any]]:
            p = refresh(pid)
            _resolve_chain_markers(p)
            return _finals(p, scene_ids)
        finals = await asyncio.to_thread(find)
        scene_ids = list(finals)
        if not finals:
            return {"jobs": {}, "waiting": {}, "errors": {}}
    try:
        return await _generate(pid, scene_ids, mine, finals)
    finally:
        _generating.get(pid, set()).difference_update(mine)


def _finals(p: dict[str, Any], scene_ids: list[str] | None = None) -> dict[str, dict[str, Any]]:
    """Szenen, deren Entwurf sich jetzt fertig rechnen lässt (ohne scene_ids alle), Vorlagen vor ihren Anschlüssen, mit dem,
    was ihr Auftrag braucht (_scene_request). Eine Anschluss-Szene zählt mit, wenn ihre Vorlage im selben Zug fertig wird.
    An der Szene ändert sich nichts (bis 1.9.16 schrieb „⇧ Final“ Format und Qualität hinein): „Neu erzeugen“ rechnet in
    einem Projekt auf „Entwurf“ danach wieder einen Entwurf. `p` mit aufgelösten Anschluss-Markern."""
    out: dict[str, dict[str, Any]] = {}
    for s in _deps_first(p, p["scenes"]):
        if (scene_ids and s["id"] not in scene_ids) or _busy(s):
            continue
        fin = scene_final(p, s, frozenset(out))
        if not fin or fin.get("why") or fin.get("done"):
            continue
        take = db.get_asset(s["take"])
        out[s["id"]] = {"take": s["take"], "set": fin.get("set") or {},
                        "seed": ((take.meta or {}) if take is not None else {}).get("seed")}
    return out


def planned(settings: dict[str, Any], scene: dict[str, Any]) -> dict[str, Any]:
    """Der Videoauftrag einer Szene, die es noch nicht gibt (Assistent, seit 1.10.0): Format, Weg, Vorlauf und Bildzahl aus
    derselben Rechnung wie später beim Erzeugen. scene: seconds, model_id, params, band (jemand spielt zu einem Song, der
    schon läuft). Es wird nichts angelegt."""
    p = {"id": "", "settings": {"width": 1920, "height": 1080, "fps": [24, 1], "video_quality": "dfr", **settings},
         "scenes": [], "characters": [], "tracks": [], "clips": [], "markers": [], "media": {}}
    s = {"id": "", "lane": "video", "kind": "video", "prompt": "-", "start": 0, "model_id": scene.get("model_id"),
         "params": dict(scene.get("params") or {}), "duration": ticks(float(scene["seconds"]))}
    if scene.get("band") and _ltx25(scene.get("model_id")):
        s["start"] = ticks(60)
        s["params"]["song_sync"] = "backing"
        p["tracks"] = [{"id": "A1", "kind": "audio"}]
        p["media"]["-"] = {"kind": "audio", "audio": True}
        p["clips"] = [{"id": "-", "track": "A1", "asset_id": "-", "start": 0, "in": 0, "out": ticks(120), "speed": 1}]
    return _job_request(p, s, dry=True)[1]


def _scene_request(p: dict[str, Any], s: dict[str, Any], final: dict[str, Any] | None = None,
                   dry: bool = False) -> tuple[str, dict[str, Any]]:
    """Der Auftrag einer Szene (_job_request) oder, mit final (aus _finals), der fertige Clip zu ihrem Entwurf: ab dessen
    erster Stufe (drafts.py), bei einem Entwurf im kleinen Format die Szene noch einmal groß mit seinem Seed. Auch für
    Anschluss-Szenen, die auf ihre Vorlage warten; bis 1.9.16 rechneten die einen neuen Clip statt des geprüften Entwurfs."""
    if final is None:
        return _job_request(p, s, dry)
    take = db.get_asset(final["take"])
    if drafts.is_draft(take):
        if not dry and (why := drafts.problem(take)):
            raise StudioError(why)
        # Die Rechenkerne gehören nicht zum Bild, das der Entwurf festlegt: Es gilt, was die Szene jetzt sagt
        kind, params = "txt2video", {**drafts.request(take), "studio_project": p["id"], "own_kernels": (s.get("params") or {}).get("own_kernels")}
        if not dry:
            # Begann der Entwurf mit dem letzten Bild eines anderen Entwurfs, nimmt der fertige Clip das des fertigen
            start = db.get_asset(params.get("image_asset_id") or "")
            was = (start.meta or {}).get("studio_last_frame_of") if start is not None else None
            now = drafts.final_of(was) if was else None
            if now and now != was:
                params["image_asset_id"] = _last_frame_asset(now, "", project_folder(p))
    else:
        kind, params = _job_request(_as_final(p), {**s, "params": {**(s.get("params") or {}), **final["set"]}}, dry)
        if final.get("seed") is not None:
            params["seed"] = final["seed"]
    # dieser Entwurf: Das Ergebnis löst ihn ab, ohne zweite Auswahl und auch im Schnitt (_collect_jobs)
    return kind, {**params, "studio_final": final["take"]}


def _deps_first(p: dict[str, Any], scenes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Reihenfolge behalten, aber jede Vorlage, die mit abgeschickt wird, vor ihre Anschluss-Szene ziehen (seit 1.8.1:
    Szenen mit Vorlage standen nach Art und Modell sortiert; kam eine Folgeszene so vor ihrer Vorlage dran, rechnete sie
    sofort los, am alten Ende der Vorlage oder mit dem Fehler, die Vorlage habe noch kein Video)."""
    by_id = {s["id"]: s for s in scenes}
    out: list[dict[str, Any]] = []
    seen: set[str] = set()

    def visit(s: dict[str, Any]) -> None:
        if s["id"] in seen:
            return
        seen.add(s["id"])
        for d in _dependencies(p, s):
            if d in by_id:
                visit(by_id[d])
        out.append(s)

    for s in scenes:
        visit(s)
    return out


def error_text(exc: BaseException) -> str:
    """Fehlertext für eine Szene. Ein Wert, den die Prüfung ablehnt (etwa language „english“ statt „en“ von einem
    Agenten), stand bis 1.9.15 als „1 validation error for GenerateSpeechRequest …“ samt Link auf pydantic dort."""
    if not isinstance(exc, ValidationError):
        return str(exc)
    out = []
    for e in exc.errors(include_url=False)[:4]:
        ctx, kind = e.get("ctx") or {}, str(e.get("type"))
        low, high = ctx.get("ge", ctx.get("gt")), ctx.get("le", ctx.get("lt"))
        if kind == "literal_error":
            allowed = str(ctx.get("expected") or "").replace(" or ", ", ")
            what = t(f"„{e.get('input')}“ geht nicht, möglich sind {allowed}",
                     f"“{e.get('input')}” does not work, possible are {allowed}")
        elif low is not None:
            what = t(f"{e.get('input')} ist zu klein, mindestens {low}", f"{e.get('input')} is too small, at least {low}")
        elif high is not None:
            what = t(f"{e.get('input')} ist zu groß, höchstens {high}", f"{e.get('input')} is too large, at most {high}")
        elif ctx.get("multiple_of"):
            what = t(f"{e.get('input')} geht nicht auf, nötig ist ein Vielfaches von {ctx['multiple_of']}",
                     f"{e.get('input')} does not fit, it must be a multiple of {ctx['multiple_of']}")
        elif kind == "string_too_long":
            what = t(f"zu lang, höchstens {ctx.get('max_length')} Zeichen", f"too long, at most {ctx.get('max_length')} characters")
        elif kind == "too_long":
            what = t(f"zu viele, höchstens {ctx.get('max_length')}", f"too many, at most {ctx.get('max_length')}")
        else:
            what = str(e.get("msg") or "").removeprefix("Value error, ")
        where = ".".join(str(x) for x in e.get("loc") or ())
        out.append(f"{where}: {what}" if where else what)
    return "; ".join(out)


async def _generate(pid: str, scene_ids: list[str] | None, mine: set[str],
                    finals: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    finals = finals or {}
    p = await asyncio.to_thread(refresh, pid)
    _resolve_chain_markers(p)
    # Auch genannte Szenen nur ohne laufenden Auftrag (Rechtsklick „Erzeugen“ auf eine Auswahl schickte sonst laufende
    # Szenen doppelt, bei LTX-2.5 mit DFR rund 6 min)
    wanted = [s for s in p["scenes"] if not s.get("waiting_for") and not s.get("jobs")
              and (s["id"] in scene_ids if scene_ids else not s.get("take"))]
    # Doppelklick (seit 1.8.1): Szenen, die ein anderer Aufruf gerade abschickt, nicht noch einmal. Die Job-IDs stehen
    # erst am Ende in den Szenen; ein zweiter Aufruf dazwischen schickte jede Szene doppelt (bei DFR je rund 5 min).
    sending = _generating.setdefault(pid, set())
    wanted = [s for s in wanted if s["id"] not in sending]
    mine.update(s["id"] for s in wanted)
    sending |= mine
    # Reihenfolge in der GPU-Schlange: Ton und Bilder zuerst (kurz, schnelle Rückmeldung), dann Videos nach Modell,
    # Anschluss-Szenen zuletzt. So folgt ein Anschluss direkt auf seine Vorlage, ohne dass das Videomodell
    # dazwischen für ein Bild- oder Tonmodell entladen wird.
    wanted.sort(key=lambda s: (bool(_dependencies(p, s)), KIND_ORDER.get(_job_kind(s), 9), _model_of(s), s["start"]))
    wanted = _deps_first(p, wanted)
    by_id = {s["id"]: s for s in p["scenes"]}
    submitted: dict[str, str] = {}
    waiting: dict[str, str] = {}
    errors: dict[str, str] = {}
    for s in wanted:
        # Auf die erste Vorlage warten, die gerade entsteht (Anschluss, Stimme, Satz für die Lippen)
        source = next((by_id[d] for d in _dependencies(p, s) if d in by_id
                       and (d in submitted or d in waiting or _busy(by_id[d]))), None)
        if source is not None:
            waiting[s["id"]] = source["id"]
            continue
        try:
            kind, params = await asyncio.to_thread(_scene_request, p, s, finals.get(s["id"]))
            # Abgebrochen mit Zwischenstand und unverändert (seit 1.6.0): dort weiterrechnen statt von vorn
            again = _resumable_job(s, kind, params)
            job = await jobs.resume_job(again) if again else await jobs.submit(kind, params)
            submitted[s["id"]] = job.id
        except Exception as exc:  # noqa: BLE001 - Fehler gehört an die Szene
            errors[s["id"]] = error_text(exc)
    with _lock:
        p = load(pid)
        for s in p["scenes"]:
            if s["id"] in submitted:
                if submitted[s["id"]] not in s.setdefault("jobs", []):
                    s["jobs"].append(submitted[s["id"]])
                s["error"] = None
                s.pop("cancelled", None)
            elif s["id"] in waiting:
                s["waiting_for"] = waiting[s["id"]]
                s["error"] = None
                s.pop("cancelled", None)
                # Unter der Sperre anlegen: ein refresh aus einem anderen Thread hielte die Szene sonst für verwaist
                _chain_tasks[(pid, s["id"])] = asyncio.create_task(
                    _chain_later(pid, s["id"], waiting[s["id"]], finals.get(s["id"])), name=f"nvai-studio-chain-{s['id']}")
            elif s["id"] in errors:
                s["error"] = errors[s["id"]]
        p["updated_at"] = time.time()
        _save(p)
    return {"jobs": submitted, "waiting": waiting, "errors": errors}


def _person_refs(params: dict[str, Any], model_id: str | None) -> list[str]:
    """Referenzbilder eines Auftrags, die eine Person zeigen können: nicht die Stilvorlagen (Krea 2 mit Stil-LoRA)."""
    entry = registry.get_entry(model_id) if model_id else None
    # Aufgelöst: reference_kind steht bei Krea 2 unter with_optional und gilt erst mit der Stil-Referenz-Datei
    if entry is not None and registry.features_for(entry).get("reference_kind") == "style":
        return []
    return [a for a in params.get("reference_asset_ids") or [] if a and db.get_asset(a) is not None]


# Herkunft eines abgeleiteten Assets: Standbild aus dem Schnitt, letztes Bild (Anschluss), hochgerechnet oder
# nachgerechnet (source_asset_id), Video aus einem Startbild (image_asset_id)
_PHOTO_TRAIL = ("studio_still_of", "studio_last_frame_of", "source_asset_id", "image_asset_id")


def _photo_of_asset(asset_id: str | None, depth: int = 0) -> str | None:
    """Das Originalfoto, aus dem ein Bild oder Take entstand, rückwärts über die Herkunft: schon einmal nachgerechnet
    (meta.reference_asset_id), ein Bildauftrag mit Personen-Referenz (Person aus einem Foto: FLUX 3 mit dem Foto;
    Überarbeiten eines Standbilds), Standbild und letztes Bild zu ihrem Clip, ein Video zu seinem Startbild. Ein
    hochgeladenes Bild ohne Herkunft ist das Foto (auch der Zuschnitt aus „Person aus einem Foto“); ein Standbild ist
    keines, es zeigt nur das Gesicht des vorigen Clips."""
    asset = db.get_asset(asset_id) if asset_id else None
    if asset is None or depth > 30:
        return None
    meta = asset.meta or {}
    if meta.get("face_fix") and meta.get("reference_asset_id") and db.get_asset(meta["reference_asset_id"]):
        return str(meta["reference_asset_id"])
    trail = [meta[k] for k in _PHOTO_TRAIL if meta.get(k)]
    if asset.kind == "upload" and not trail and Path(asset.filename).suffix.lower() in IMAGE_SUFFIXES:
        return asset.id
    job = db.get_job(asset.job_id) if asset.job_id else None
    if job is not None and ((job.params or {}).get("cast") or {}).get("drawn"):
        return asset.id  # gezeichnete Figur (seit 1.9.16): ihr eigenes Bild ist die Vorlage, nicht das Foto dahinter
    if job is not None and job.kind == "txt2img":
        refs = _person_refs(job.params or {}, (job.params or {}).get("model_id"))
        if refs:
            # Gesicht zuletzt („Ergebnisbild zuerst, Gesicht danach“); ein erzeugtes Porträt ohne eigene Herkunft ist
            # selbst die Vorlage
            return _photo_of_asset(refs[-1], depth + 1) or refs[-1]
    if job is not None and job.kind == "txt2video" and (job.params or {}).get("image_asset_id"):
        trail.append(job.params["image_asset_id"])
    for source in trail:
        found = _photo_of_asset(str(source), depth + 1)
        if found:
            return found
    return None


def _face_photo(p: dict[str, Any], s: dict[str, Any], depth: int = 0) -> str | None:
    """Originalfoto der Person einer Szene für „Gesicht nachrechnen“: gemerkt (params.face_ref_asset_id), sonst über die
    Herkunft des gewählten Takes (_photo_of_asset), sonst die Referenzen der Szene außer Stilvorlagen, sonst die
    Herkunft ihres Startbilds, sonst das der Szene, an die sie anschließt (dieselbe Person)."""
    q = s.get("params") or {}
    ref = q.get("face_ref_asset_id")
    if ref and db.get_asset(ref) is not None:
        return str(ref)
    # Karten der Szene (seit 1.9.5; Nutzer 11.12.2026: „teilweise falsche Bilder für die face korrektur“; die Ableitung
    # nahm oft eine Fahrzeugkarte unter den Referenzen): die erste Person mit Foto entscheidet; sind Karten gewählt, aber
    # keine Person, ist kein Gesicht zu sehen
    chosen = [c for c in (characters(p).get(x) for x in q.get("characters") or []) if c]
    people = [c for c in chosen if (c.get("kind") or "person") == "person"]
    if len(people) > 1:
        return None  # mehrere Personen (seit 1.9.16): wessen Gesicht, sagt der Nutzer (scene_face „people“)
    for c in people:
        photo = _card_face(p, c)
        if photo:
            return photo
    if chosen and not people:
        return None
    found = _photo_of_asset(s.get("take"))
    if found:
        return found
    own = _person_refs(q, _model_of(s))
    if own:
        return _photo_of_asset(own[-1]) or own[-1]
    found = _photo_of_asset(q.get("image_asset_id"))
    if found:
        return found
    if s.get("chain_from") and depth < 20:
        src = next((x for x in p["scenes"] if x["id"] == s["chain_from"]), None)
        if src is not None:
            return _face_photo(p, src, depth + 1)
    return None


def _card_face(p: dict[str, Any], c: dict[str, Any]) -> str | None:
    """Gesichtsfoto einer Personenkarte: die Vorlage (meist das echte Foto), sonst die gewählte Nahaufnahme, sonst
    Vorder-, Dreiviertelansicht oder Hauptbild. Eine gezeichnete Figur (seit 1.9.16) nur nach ihren eigenen Bildern: das
    Foto setzte ihr sonst ein echtes Gesicht ein."""
    for asset_id in [] if _card_drawn(p, c) else c.get("refs") or []:
        asset = db.get_asset(asset_id)
        if asset is not None and comfy.kind_for(config.ASSET_DIR / asset.filename) == "image":
            return str(asset_id)
    images = [i for i in c.get("images") or [] if i.get("asset_id")]
    for role in ("closeup", "front", "three_quarter", "main"):
        hit = (next((i for i in images if i.get("role") == role and i.get("chosen")), None)
               or next((i for i in images if i.get("role") == role), None))
        if hit and db.get_asset(hit["asset_id"]) is not None:
            return str(hit["asset_id"])
    return None


def scene_face(p: dict[str, Any], s: dict[str, Any]) -> dict[str, Any] | None:
    """Für den Vorschlag „Gesicht nachrechnen“ (seit 28.11.2026), nur abgeleitet: photo = Originalfoto der Person
    (_face_photo, None = unbekannt), done = der gewählte Take ist schon nachgerechnet. None ohne Bild- oder Video-Take."""
    if s.get("lane") != "video" or not s.get("take"):
        return None
    take = db.get_asset(s["take"])
    if take is None:
        return None
    meta = take.meta or {}
    q = s.get("params") or {}
    people = [c for c in (characters(p).get(x) for x in q.get("characters") or [])
              if c and (c.get("kind") or "person") == "person"]
    # talking (seit 1.8.1): Ein sprechendes Foto bekommt kein Gesicht-Nachrechnen und keinen Druck (die Lippen stünden)
    out = {"photo": _face_photo(p, s), "done": bool(meta.get("face_fix")), "talking": bool(meta.get("talking_photo"))}
    if any(_card_drawn(p, c) for c in people):
        out["drawn"] = True  # gezeichnete Figur (seit 1.9.16): das Gesicht kommt aus ihrer Karte, nicht aus dem Foto
    if len(people) > 1:  # mehrere Personen (seit 1.9.16): erst die Person wählen, dann ihr Gesicht im Bild
        out["people"] = [{"name": c.get("name") or "", "asset_id": face} for c in people
                         if (face := _card_face(p, c))]
    return out


def _upscale_limits() -> dict[str, int]:
    """Grenzen des Hochskalierens (features des Katalogeintrags, jobs._video_upscale): Faktor, Eingang, Pixel mal Bilder."""
    model_id = registry.get_active_model("video_upscale")
    entry = (registry.get_entry(model_id) if model_id else None) or next(
        (e for e in registry.all_entries() if e.get("kind") == "video_upscale"), None)
    feats = registry.features_for(entry) if entry else {}
    return {"scale": int(feats.get("scale") or 2), "max_input": int(feats.get("max_input_pixels") or 1920 * 1088),
            "max_pf": int(feats.get("max_output_pixel_frames") or 3840 * 2176 * 121)}


def scene_upscale(p: dict[str, Any], s: dict[str, Any]) -> dict[str, Any] | None:
    """Vorschlag „Hochskalieren“ (Nutzer 30.11.2026: „upscaling sollte immer empfohlen werden im studio und generieren,
    wenn möglich und die Auflösung unter 1080p liegt“), nur abgeleitet: from und to in Pixeln. None, wenn der gewählte
    Take kein Video unter 1080p ist, schon hochskaliert ist oder für einen Durchgang zu groß bzw. zu lang wäre
    (Grenzen wie jobs._video_upscale). Ob ein Modell geladen ist, entscheidet die Oberfläche (wie in Generieren)."""
    if s.get("lane") != "video" or s.get("kind") != "video" or not s.get("take"):
        return None
    take = db.get_asset(s["take"])
    if take is None or take.kind != "video":
        return None
    meta = take.meta or {}
    w, h = int(meta.get("width") or 0), int(meta.get("height") or 0)
    if w <= 0 or h <= 0 or min(w, h) >= 1080 or meta.get("upscale"):
        return None
    lim = _upscale_limits()
    fps = float(meta.get("fps") or 24)
    frames = int(meta.get("frames") or 0) or round(float(meta.get("duration_s") or meta.get("seconds") or 0) * fps)
    k = lim["scale"]
    if w * h > lim["max_input"] or (frames and frames > lim["max_pf"] // (w * h * k * k)):
        return None
    return {"from": [w, h], "to": [w * k, h * k]}


async def upscale(pid: str, scene_id: str) -> dict[str, Any]:
    """Hochskalieren am gewählten Take einer Szene (seit 1.2.3, wie face_fix): Auftrag video_upscale mit dem aktiven
    Modell (RelayVSR ×2); der Auftrag hängt an der Szene, das Ergebnis wird beim Abgleich ein neuer, gewählter Take, der
    alte bleibt. Für Anschlüsse gilt der neue Take als derselbe (_origin)."""
    p = await asyncio.to_thread(refresh, pid)
    s = _find(p["scenes"], scene_id, t("Szene", "scene"))
    if s.get("jobs"):
        raise StudioError(t("Die Szene rechnet gerade.", "The scene is computing right now."))
    if not s.get("take"):
        raise StudioError(t("Die Szene hat noch keinen Take.", "The scene has no take yet."))
    if scene_upscale(p, s) is None:
        raise StudioError(t("Der gewählte Take ist kein Video unter 1080p, das sich in einem Durchgang hochskalieren "
                            "lässt.", "The chosen take is not a video below 1080p that can be upscaled in one run."))
    model_id = registry.get_active_model("video_upscale")
    entry = registry.get_entry(model_id) if model_id else None
    if entry is None or not registry.is_installed(entry):
        raise StudioError(t("Erst ein Modell zum Hochskalieren laden (RelayVSR unter „Modelle“).",
                            "Download a model for upscaling first (RelayVSR under “Models”)."))
    take = db.get_asset(s["take"])
    job = await jobs.submit("video_upscale", {"asset_id": s["take"], "model_id": model_id, "studio_project": pid,
                                              "prompt": (take.prompt if take else "") or s.get("prompt") or ""})
    with _lock:
        p = load(pid)
        s = _find(p["scenes"], scene_id, t("Szene", "scene"))
        s.setdefault("jobs", []).append(job.id)
        s["error"] = None
        p["updated_at"] = time.time()
        _save(p)
    return {"job": job.id}


def scene_render(p: dict[str, Any], s: dict[str, Any]) -> dict[str, Any] | None:
    """Größe und Qualität, in der die Videoszene jetzt gerechnet würde (seit 1.9.16, nur abgeleitet), mit den Regeln des
    Auftrags. Bis 1.9.15 baute die Oberfläche sie nach und nannte bei Wan 2.2 „480p“ statt 720p und bei Anschlüssen das
    Format des Projekts statt das der Vorlage. Bei einem Entwurf, aus dem der fertige Clip weiterrechnet (seit 1.10.0), quality
    „draft“ und unter final die Größe und Qualität danach."""
    if s.get("lane") != "video" or s.get("kind") != "video":
        return None
    model_id = _known_model(s.get("model_id"), "video")
    entry = registry.get_entry(model_id) if model_id else None
    if entry is None:
        return None
    params, feats = s.get("params") or {}, registry.features_for(entry)
    view = _draft_view(p, s, entry, feats)
    draft = view is not None
    if view is not None:
        p, params = view
    size, quality = _video_size(model_id, p, params), _video_quality(p, params, entry, feats)
    if quality == "refine":
        from . import tela
        size = dict(zip(("width", "height"), tela.refine_sizes(size["width"], size["height"])[1]))
    elif entry.get("family") == "ltx25" and s.get("chain_from"):
        source = next((x for x in p["scenes"] if x["id"] == s["chain_from"]), None)
        take = db.get_asset(source["take"]) if source and source.get("take") else None
        m = (take.meta or {}) if take is not None else {}
        if planned := drafts.final_size(take):  # an einen Entwurf angeschlossen wird sie selbst einer (jobs._prepare_chain)
            size = {"width": planned[0], "height": planned[1]}
            draft = draft or drafts.stage(entry, {**params, "quality": quality}) is not None
        elif m.get("width") and m.get("height"):  # der Anschluss übernimmt Format und Bildrate seiner Vorlage
            size = {"width": int(m["width"]), "height": int(m["height"])}
    if not draft:
        return {**size, "quality": quality}
    small = drafts.size(entry, size["width"], size["height"])
    return {"width": small[0], "height": small[1], "quality": "draft", "final": {**size, "quality": quality}}


def scene_final(p: dict[str, Any], s: dict[str, Any], with_scenes: frozenset[str] = frozenset()) -> dict[str, Any] | None:
    """„⇧ Final“ (seit 1.9.16 vom Server, nur abgeleitet): Der gewählte Take ist ein Entwurf. Seit 1.10.0 heißt das meist: die
    erste Stufe des fertigen Clips (drafts.py), der daraus weiterrechnet; sonst ein kleinerer Clip des Modells
    (features.draft_final), den dieselbe Szene mit seinem Seed groß rechnet (set = ihre Werte dafür). why = warum es gerade
    nicht geht, after = nur, weil erst diese Szene davor fertig sein muss, done = der fertige Clip, wenn es ihn schon gibt.
    None, wenn der Take schon final ist. with_scenes: Szenen, die im selben Zug fertig gerechnet werden. Bis 1.9.15 schrieb der
    Knopf fest 1920 × 1088 mit DFR: Hochformat wurde quer, und Schleife, Endbild und Layout brachen ab."""
    if s.get("lane") != "video" or s.get("kind") != "video" or not s.get("take"):
        return None
    take = db.get_asset(s["take"])
    if drafts.is_draft(take):
        d = take.meta["draft"]
        out: dict[str, Any] = {"width": int(d["width"]), "height": int(d["height"]), "quality": d.get("quality")}
        if (done := drafts.final_of(take.id)) is not None:
            return {**out, "done": done}
        used = _chain_source(take.id)
        source = next((x for x in p["scenes"] if x is not s and used and used in (x.get("takes") or [])), None)
        if why := drafts.problem(take, chained=source is not None and source["id"] in with_scenes):
            out["why"] = why
            if source is not None and not drafts.problem(take, chained=True):
                out["after"] = source["id"]
        return out
    model_id = _known_model(s.get("model_id"), "video")
    entry = registry.get_entry(model_id) if model_id else None
    if entry is None or take is None:
        return None
    p = _as_final(p)
    feats, m = registry.features_for(entry), take.meta or {}
    df = feats.get("draft_final")
    w, h = int(m.get("width") or 0), int(m.get("height") or 0)
    if not df or not w or not h or (registry.get_entry(take.model_id or "") or {}).get("family") != entry.get("family"):
        return None
    final, params = df["final"], s.get("params") or {}
    pw, ph = int(p["settings"]["width"]), int(p["settings"]["height"])
    if final.get("quality") == "refine":
        if (m.get("refine") or {}).get("way"):
            return None
        from . import tela
        tw, th = tela.refine_sizes(pw, ph)[1]
        quality, fields = "refine", {"width": None, "height": None}
    else:
        # das Projektformat, auf 1080p gebracht (720 × 720 -> 1088 × 1088), auf dem Raster des Modells
        k = min(1920 / max(pw, ph), 1080 / min(pw, ph))
        size = preselect.fit_size(round(pw * k), round(ph * k), (final["w"], final["h"]), 64 if entry.get("family") == "ltx25" else 32)
        tw, th = size["width"], size["height"]
        own = _video_size(model_id, p, {"quality": final.get("quality")}) != size
        fields = {"width": tw if own else None, "height": th if own else None}
        quality = final.get("quality")
        if quality == "dfr" and (not feats.get("dfr") or any(params.get(k) for k in ("end_image_asset_id", "loop",
                                                                                      "guide_asset_id"))):
            quality = "standard"
    if w * h >= 0.9 * tw * th:
        return None
    out = {"width": tw, "height": th, "quality": quality, "set": {**fields, **({"quality": quality} if quality else {})}}
    if df.get("final_max_frames"):
        out["max_frames"] = df["final_max_frames"]
    if entry.get("family") == "ltx25" and s.get("chain_from") and s["chain_from"] not in with_scenes:
        now = scene_render(p, {**s, "params": {**params, **out["set"]}})
        if now and now["width"] * now["height"] < 0.9 * tw * th:
            out["why"] = t("Anschluss: Format und erste Bilder kommen von der Szene davor. Erst jene final rechnen.",
                           "Chained: size and first frames come from the scene before. Render that one as final first.")
            out["after"] = s["chain_from"]
    return out


def scene_finalize(s: dict[str, Any]) -> dict[str, Any] | None:
    """„Finalisieren“ (seit 1.9.15), nur abgeleitet: Der gewählte Take ist ein MiniMax-Clip aus „Bestes Bild“. done = er ist
    schon finalisiert; why = warum es gerade nicht geht (Latent oder Startbild fehlt …). None für alle anderen Takes."""
    if s.get("lane") != "video" or s.get("kind") != "video" or not s.get("take"):
        return None
    take = db.get_asset(s["take"])
    way = ((take.meta or {}).get("refine") or {}).get("way") if take is not None else None
    if not way:
        return None
    if way == "full":
        return {"done": True}
    from . import finalize  # erst hier: finalize zieht jobs und comfy nach
    why = finalize.problem(take)
    return {"done": False, "why": why} if why else {"done": False}


async def finalize_take(pid: str, scene_id: str, lips: bool = True) -> dict[str, Any]:
    """Finalisieren am gewählten Take einer Szene (seit 1.9.15, finalize.py): nur der zweite Durchgang neu, mit den vollen
    Stufen von NVIDIAs Refiner. Der Auftrag hängt an der Szene, das Ergebnis wird beim Abgleich ein neuer, gewählter Take,
    der alte bleibt. Ein Entwurf (seit 1.10.0) wird wie mit „⇧ Final“ fertig gerechnet."""
    from . import finalize
    p = await asyncio.to_thread(refresh, pid)
    s = _find(p["scenes"], scene_id, t("Szene", "scene"))
    if s.get("jobs"):
        raise StudioError(t("Die Szene rechnet gerade.", "The scene is computing right now."))
    if not s.get("take"):
        raise StudioError(t("Die Szene hat noch keinen Take.", "The scene has no take yet."))
    take = db.get_asset(s["take"])
    why = finalize.problem(take)
    if why:
        raise StudioError(why)
    if drafts.is_draft(take):
        r = await generate(pid, [scene_id], final=True)
        if r["errors"].get(scene_id):
            raise StudioError(r["errors"][scene_id])
        return {"job": r["jobs"].get(scene_id)}
    job = await jobs.submit("video_finalize", {"asset_id": s["take"], "lips": bool(lips), "studio_project": pid,
                                               "model_id": take.model_id, "prompt": take.prompt or s.get("prompt") or ""})
    with _lock:
        p = load(pid)
        s = _find(p["scenes"], scene_id, t("Szene", "scene"))
        s.setdefault("jobs", []).append(job.id)
        s["error"] = None
        p["updated_at"] = time.time()
        _save(p)
    return {"job": job.id}


def talking_face_fix_message() -> str:
    """Seit 1.8.1: Ein sprechendes Foto nachgerechnet hätte das stille Gesicht aus dem Foto, die Lippen stünden."""
    return t("Ein sprechendes Foto lässt sich nicht nachrechnen: Das Gesicht käme still aus dem Foto, die Lippen "
             "bewegten sich nicht mehr.",
             "A talking photo cannot be recomputed: the face would come still from the photo, and the lips would stop "
             "moving.")


async def face_fix(pid: str, scene_id: str, reference_asset_id: str | None = None, method: str = "photo",
                   region: str = "auto", face_from_left: int | None = None) -> dict[str, Any]:
    """Gesicht nachrechnen am gewählten Take einer Szene (seit 28.11.2026, face_fix.py): Auftrag face_fix mit dem
    Originalfoto (angegeben, sonst _face_photo: gemerkt, Referenz, Herkunft des Startbilds, Anschluss); der Auftrag
    hängt an der Szene, das Ergebnis wird beim Abgleich ein neuer, gewählter Take (der alte bleibt). Das Foto merkt
    sich die Szene für das nächste Mal. Mehrere Personen (seit 1.9.16): face_from_left sagt, wessen Gesicht im Bild
    gemeint ist; sonst bekäme das deutlichste Gesicht das Foto der ersten Person."""
    p = await asyncio.to_thread(refresh, pid)
    s = _find(p["scenes"], scene_id, t("Szene", "scene"))
    if s.get("jobs"):
        raise StudioError(t("Die Szene rechnet gerade.", "The scene is computing right now."))
    if not s.get("take"):
        raise StudioError(t("Die Szene hat noch keinen Take.", "The scene has no take yet."))
    take = db.get_asset(s["take"])
    if face_from_left is None and (scene_face(p, s) or {}).get("people"):
        raise StudioError(t("Mehrere Personen im Bild: erst wählen, wessen Gesicht gemeint ist (von links gezählt, "
                            "face_from_left).",
                            "Several people in the picture: first choose whose face is meant (counted from the left, "
                            "face_from_left)."))
    left = {} if face_from_left is None else {"face_from_left": face_from_left}
    if method == "video":
        # Mit Ton (seit 1.8.7): ohne Foto, der Ton des Takes führt die Lippen
        if take is None or (take.kind != "video" and comfy.kind_for(Path(take.filename)) != "video"):
            raise StudioError(t("„Mit Ton nachrechnen“ geht nur bei Videos.", "“Recompute with sound” only works on videos."))
        job = await jobs.submit("face_fix", {"asset_id": s["take"], "method": "video",
                                             "region": region if region in ("mouth", "face") else "auto",
                                             "studio_project": pid, "prompt": s.get("prompt") or "", "face_index": 0,
                                             **left})
        with _lock:
            p = load(pid)
            s = _find(p["scenes"], scene_id, t("Szene", "scene"))
            s.setdefault("jobs", []).append(job.id)
            s.setdefault("params", {}).update({"face_method": "video", **left})
            s["error"] = None
            p["updated_at"] = time.time()
            _save(p)
        return {"job": job.id}
    if take is not None and (take.meta or {}).get("talking_photo"):
        raise StudioError(talking_face_fix_message())
    ref = reference_asset_id or await asyncio.to_thread(_face_photo, p, s)
    if not ref or db.get_asset(ref) is None:
        raise StudioError(t("Erst ein Originalfoto der Person wählen.", "Choose an original photo of the person first."))
    # Seit 1.9.5 rechnet face_fix kleine Gesichter in Bildern über die ganze Person nach; nur winzige bleiben abgelehnt
    if (small := await asyncio.to_thread(small_face_for_fix, s["take"], 0, face_from_left)) is not None \
            and small < FIX_TINY_FACE:
        raise StudioError(small_face_fix_message(small))
    # Gezeichneter Film (seit 1.12.1): auch ohne Auftrag hinter den Bildern, etwa nach dem Import des Projekts
    people = [c for c in (characters(p).get(x) for x in (s.get("params") or {}).get("characters") or []) if c]
    drawn = cast.is_drawn(_scene_style(p, s)) or any(_card_drawn(p, c) for c in people)
    job = await jobs.submit("face_fix", {"asset_id": s["take"], "reference_asset_id": ref, "studio_project": pid,
                                         "prompt": s.get("prompt") or "", "face_index": 0, **left, **({"drawn": True} if drawn else {})})
    with _lock:
        p = load(pid)
        s = _find(p["scenes"], scene_id, t("Szene", "scene"))
        s.setdefault("jobs", []).append(job.id)
        s.setdefault("params", {}).update({"face_ref_asset_id": ref, **left})
        s["error"] = None
        p["updated_at"] = time.time()
        _save(p)
    return {"job": job.id, "reference_asset_id": ref}


async def video_edit(pid: str, scene_id: str, mode: str, instruction: str = "", image_asset_id: str | None = None,
                     match_pose: bool = True, keep_audio: bool = True) -> dict[str, Any]:
    """Im Video tauschen am gewählten Take einer Szene (seit 1.8.7, video_edit.py): restyle, pose_edit oder motion
    (bei motion macht die Person aus image_asset_id die Bewegung des Takes nach). Der Auftrag hängt an der Szene, das
    Ergebnis wird beim Abgleich ein neuer, gewählter Take; der alte bleibt."""
    p = await asyncio.to_thread(refresh, pid)
    s = _find(p["scenes"], scene_id, t("Szene", "scene"))
    if s.get("jobs"):
        raise StudioError(t("Die Szene rechnet gerade.", "The scene is computing right now."))
    take = db.get_asset(s["take"]) if s.get("take") else None
    if take is None or (take.kind != "video" and comfy.kind_for(Path(take.filename)) != "video"):
        raise StudioError(t("Die Szene hat noch keinen Video-Take.", "The scene has no video take yet."))
    mode = mode if mode in ("restyle", "pose_edit", "motion") else "restyle"
    if mode != "motion" and not instruction.strip():
        raise StudioError(t("Was soll sich ändern? Eine Anweisung fehlt.", "What should change? An instruction is missing."))
    if mode == "motion" and (not image_asset_id or db.get_asset(image_asset_id) is None):
        raise StudioError(t("Erst ein Foto oder Video der Person wählen.", "Choose a photo or video of the person first."))
    job = await jobs.submit("video_edit", {"asset_id": s["take"], "mode": mode, "instruction": instruction.strip(),
                                           "image_asset_id": image_asset_id, "match_pose": match_pose,
                                           "keep_audio": keep_audio, "studio_project": pid, "user_prompt": "",
                                           "prompt": instruction.strip() or s.get("prompt") or ""})
    with _lock:
        p = load(pid)
        s = _find(p["scenes"], scene_id, t("Szene", "scene"))
        s.setdefault("jobs", []).append(job.id)
        q = s.setdefault("params", {})
        q["edit_mode"], q["edit_instruction"] = mode, instruction.strip()
        if image_asset_id:
            q["edit_person_asset_id"] = image_asset_id
        s["error"] = None
        p["updated_at"] = time.time()
        _save(p)
    return {"job": job.id}


async def text_restore(pid: str, scene_id: str, reference_asset_id: str | None = None,
                       mask_asset_id: str | None = None, search_boxes: dict | None = None,
                       soften: float | None = None, replace: str | None = None) -> dict[str, Any]:
    """Produktdruck wiederherstellen am gewählten Take einer Szene (seit 2.12.2026, text_restore.py, wie face_fix):
    Auftrag text_restore mit der Vorlage (angegeben, sonst die gemerkte der Szene) und optional einer Maske; das
    Ergebnis wird beim Abgleich ein neuer, gewählter Take (der alte bleibt). Vorlage und Maske merkt sich die Szene,
    ebenso (seit 3.12.2026) Weichheit, Art des Ersetzens und die Suchbereiche, diese je Video (params.print_boxes:
    Asset des Originals -> {Bild: [x0, y0, x1, y1]}; ein schon wiederhergestellter Take rechnet vom Original aus)."""
    p = await asyncio.to_thread(refresh, pid)
    s = _find(p["scenes"], scene_id, t("Szene", "scene"))
    if s.get("jobs"):
        raise StudioError(t("Die Szene rechnet gerade.", "The scene is computing right now."))
    if not s.get("take"):
        raise StudioError(t("Die Szene hat noch keinen Take.", "The scene has no take yet."))
    take = db.get_asset(s["take"])
    # auch ein hochgeladener Clip (Art „upload“) als Take
    if take is None or comfy.kind_for(Path(take.filename)) != "video":
        raise StudioError(t("Der gewählte Take ist kein Video.", "The chosen take is not a video."))
    q = s.get("params") or {}
    ref = reference_asset_id or q.get("print_ref_asset_id")
    if not ref or db.get_asset(ref) is None:
        raise StudioError(t("Erst eine Vorlage wählen: ein scharfes Bild derselben Produktseite.",
                            "Choose a reference first: a sharp picture of the same product side."))
    mask = mask_asset_id if mask_asset_id is not None else q.get("print_mask_asset_id")
    if mask and db.get_asset(mask) is None:
        mask = None
    tm = take.meta or {}
    key = (tm.get("source_asset_id") if tm.get("text_restore") else None) or s["take"]
    all_boxes = dict(q.get("print_boxes") or {})
    raw = search_boxes if search_boxes is not None else (all_boxes.get(key) or all_boxes.get(s["take"]) or {})
    boxes = {str(int(float(f))): [float(v) for v in b] for f, b in (raw or {}).items()
             if isinstance(b, (list, tuple)) and len(b) == 4}
    try:
        soft = float(soften if soften is not None else q.get("print_soften", 1.0))
    except (TypeError, ValueError):
        soft = 1.0
    soft = min(1.5, max(0.0, soft))
    mode = replace or q.get("print_replace") or "label"
    if mode not in ("label", "print only", "whole area"):
        mode = "label"
    job = await jobs.submit("text_restore", {"asset_id": s["take"], "reference_asset_id": ref,
                                             "mask_asset_id": mask or None, "studio_project": pid,
                                             "search_boxes": boxes or None, "soften": soft, "replace": mode,
                                             "prompt": (take.prompt or "") or s.get("prompt") or ""})
    with _lock:
        p = load(pid)
        s = _find(p["scenes"], scene_id, t("Szene", "scene"))
        s.setdefault("jobs", []).append(job.id)
        s.setdefault("params", {})["print_ref_asset_id"] = ref
        s["params"]["print_mask_asset_id"] = mask or None
        stored = dict(s["params"].get("print_boxes") or {})
        if boxes:
            stored[key] = boxes
        else:
            stored.pop(key, None)
        s["params"]["print_boxes"] = stored
        s["params"]["print_soften"] = soft
        s["params"]["print_replace"] = mode
        s["error"] = None
        p["updated_at"] = time.time()
        _save(p)
    return {"job": job.id, "reference_asset_id": ref}


async def cancel(pid: str) -> dict[str, Any]:
    """Erzeugen abbrechen (Knopf neben „Übernehmen“, Nutzer 31.10.2026: „neben dem Übernehmen button soll es den
    forschritt anzeigen und dor kann ich es auch abrechen“): alle wartenden und laufenden Aufträge der Szenen, dazu die
    Anschluss-Szenen, die noch auf ihre Vorlage warten. Fertige Takes bleiben."""
    await asyncio.to_thread(refresh, pid)
    # Erst die wartenden Anschluss-Szenen anhalten, dann die Aufträge: Sonst sah ein Anschluss, der während des
    # Abbrechens nachschaute, seine eben abgebrochene Vorlage als fertig an und schickte seinen Auftrag noch ab
    with _lock:
        p = load(pid)
        for s in p["scenes"]:
            if s.pop("waiting_for", None) is not None:
                task = _chain_tasks.pop((pid, s["id"]), None)
                if task is not None:
                    task.cancel()
        p["updated_at"] = time.time()
        _save(p)
    cancelled = []
    for s in p["scenes"]:
        run = s.get("start_run") or {}
        for job_id in [*(s.get("jobs") or []), *([run["job"]] if run.get("job") and not run.get("done") else [])]:
            job = db.get_job(job_id)
            if job is not None and job.status in ("queued", "running"):
                if (await jobs.cancel_job(job_id)).get("ok"):  # nicht, wenn er beim Anhalten doch fertig wurde
                    cancelled.append(job_id)
    await asyncio.to_thread(refresh, pid)
    return {"cancelled": cancelled}


async def _chain_later(pid: str, scene_id: str, source_id: str, final: dict[str, Any] | None = None) -> None:
    """Wartet, bis die Vorlage einer Anschluss-Szene fertig ist, und schickt dann deren Auftrag ab (final: den fertigen Clip
    zu ihrem Entwurf, _scene_request). Hat die Szene zwei Vorlagen (Anschluss und Satz für die Lippen, seit 0.5.24), wartet
    sie danach auf die zweite. Endet still, wenn Szene oder Projekt gelöscht oder umgestellt wurden."""
    try:
        while True:
            await asyncio.sleep(CHAIN_POLL_SECONDS)
            try:
                p = await asyncio.to_thread(refresh, pid)
            except NotFound:
                return
            _resolve_chain_markers(p)  # ein Anschluss aus einem Marker wird nicht gespeichert
            by_id = {s["id"]: s for s in p["scenes"]}
            s, source = by_id.get(scene_id), by_id.get(source_id)
            if s is None or s.get("waiting_for") != source_id:
                return
            if source is not None and _busy(source):
                continue
            job_id, error, next_id = None, None, None
            audio_source = (s.get("params") or {}).get("audio_from")
            if source is not None and source.get("cancelled"):
                # Ihr Auftrag wurde abgebrochen: nicht mit ihrem alten Take weitermachen
                error = (t("Die Szene, deren Stimme diese übernimmt, wurde abgebrochen: sie zuerst neu erzeugen.",
                           "The scene whose voice this one takes over was cancelled: generate it again first.")
                         if s["lane"] == "voice" else
                         t("Die Sprecher-Szene, deren Satz diese Szene spricht, wurde abgebrochen: sie zuerst neu "
                           "erzeugen.",
                           "The narrator scene whose line this scene speaks was cancelled: generate it again first.")
                         if source_id == audio_source else
                         t("Die Szene, an die diese anschließt, wurde abgebrochen: sie zuerst neu erzeugen.",
                           "The scene this one continues from was cancelled: generate it again first."))
            elif source is None or source.get("error") or not source.get("take"):
                error = (t("Die Szene, deren Stimme diese übernimmt, ist fehlgeschlagen.",
                           "The scene whose voice this one takes over failed.") if s["lane"] == "voice" else
                         t("Die Sprecher-Szene, deren Satz diese Szene spricht, ist fehlgeschlagen.",
                           "The narrator scene whose line this scene speaks failed.") if source_id == audio_source else
                         t("Die Szene, an die diese anschließt, ist fehlgeschlagen.",
                           "The scene this one continues from failed."))
            else:
                next_id = next((d for d in _dependencies(p, s) if d != source_id and d in by_id
                                and _busy(by_id[d])), None)
                if next_id is None:
                    if s["lane"] == "video" and source_id != audio_source:
                        s["chain_from"] = source_id  # auch wenn der Anschluss nur aus einem Marker kam
                    try:
                        kind, params = await asyncio.to_thread(_scene_request, p, s, final)
                        job_id = (await jobs.submit(kind, params)).id
                    except Exception as exc:  # noqa: BLE001 - Fehler gehört an die Szene
                        error = error_text(exc)
            with _lock:
                p = load(pid)
                s = next((x for x in p["scenes"] if x["id"] == scene_id), None)
                if s is None:
                    return
                if next_id is not None:
                    # Die zweite Vorlage entsteht noch: auf sie weiterwarten
                    s["waiting_for"] = source_id = next_id
                    p["updated_at"] = time.time()
                    _save(p)
                    continue
                s.pop("waiting_for", None)
                if job_id:
                    s.setdefault("jobs", []).append(job_id)
                    s["error"] = None
                    s.pop("cancelled", None)
                else:
                    s["error"] = error
                p["updated_at"] = time.time()
                _save(p)
            return
    finally:
        if _chain_tasks.get((pid, scene_id)) is asyncio.current_task():
            _chain_tasks.pop((pid, scene_id), None)


# --------------------------------------------------------------------------------------------- Export

PRESETS: dict[str, dict[str, Any]] = {
    # 24 Mbit/s: gemessen 42,8 dB PSNR gegen den Master (12 Mbit/s: 42,3, 40: 43,0), die Grenze von 4:2:0 liegt
    # bei 43,9 dB; mehr Bitrate kauft kaum noch etwas
    "youtube-1080p": {"label": ("YouTube 1080p (H.264)", "YouTube 1080p (H.264)"), "codec": "h264",
                      "width": 1920, "height": 1080, "bitrate": 24_000_000},
    "youtube-2160p": {"label": ("YouTube 4K (H.265)", "YouTube 4K (H.265)"), "codec": "hevc",
                      "width": 3840, "height": 2160, "bitrate": 40_000_000},
    # Hochformat und Feed (seit 1.9.1 „blur“: ganzes Bild vor unscharfem Hintergrund statt schwarzer Balken)
    "shorts-1080x1920": {"label": ("Hochformat 1080 × 1920 (Shorts, Reels, TikTok)",
                                   "Vertical 1080 × 1920 (Shorts, Reels, TikTok)"),
                         "codec": "h264", "width": 1080, "height": 1920, "bitrate": 10_000_000, "fit": "blur"},
    "feed-1080x1350": {"label": ("Feed 1080 × 1350 (4:5, Instagram, Facebook)",
                                 "Feed 1080 × 1350 (4:5, Instagram, Facebook)"),
                       "codec": "h264", "width": 1080, "height": 1350, "bitrate": 10_000_000, "fit": "blur"},
    "square-1080x1080": {"label": ("Quadratisch 1080 × 1080 (1:1)", "Square 1080 × 1080 (1:1)"),
                         "codec": "h264", "width": 1080, "height": 1080, "bitrate": 10_000_000, "fit": "blur"},
    "project": {"label": ("Projektformat (H.264)", "Project format (H.264)"), "codec": "h264", "bitrate": None},
    "av1-1080p": {"label": ("AV1 1080p (klein)", "AV1 1080p (small)"), "codec": "av1", "width": 1920,
                  "height": 1080, "bitrate": 6_000_000},
    # Ohne Qualitätsverlust weiterverarbeiten: FFV1 ist verlustfrei (Ton als Float-PCM), ProRes 4444 liest jedes
    # Schnittprogramm (Ton 24 Bit). Beide spielt kein Browser ab: Sie sind zum Herunterladen.
    "master": {"label": ("Master verlustfrei (MKV, FFV1)", "Lossless master (MKV, FFV1)"), "codec": "ffv1",
               "bitrate": None, "ext": "mkv"},
    "prores": {"label": ("ProRes 4444 (MOV, für Schnittprogramme)", "ProRes 4444 (MOV, for editing software)"),
               "codec": "prores", "bitrate": None, "ext": "mov"},
}


FITS = ("fit", "fill", "blur")  # Einpassen in ein anderes Seitenverhältnis (studio_render.py)
# Sicherheitsränder für Texte in Fassungen fürs Social-Paket (seit 1.9.1): oben, rechts, unten, links als Anteil des
# Ausgabebilds. Richtwerte nach den Vorlagen der Plattformen: Im Hochformat verdecken TikTok und Reels rechts die
# Knöpfe (Gefällt mir, Kommentar, Teilen) und unten Konto, Begleittext und Ton, oben die Reiter.
SAFE_AREAS: dict[str, tuple[float, float, float, float]] = {
    "shorts-1080x1920": (0.08, 0.12, 0.20, 0.06),
    "feed-1080x1350": (0.04, 0.04, 0.07, 0.04),
    "square-1080x1080": (0.04, 0.04, 0.07, 0.04),
    "youtube-1080p": (0.04, 0.04, 0.08, 0.04),
}


def presets() -> list[dict[str, Any]]:
    return [{"id": k, "label": t(*v["label"]), "codec": v["codec"], "ext": v.get("ext", "mp4"),
             "fit": v.get("fit", "fit")} for k, v in PRESETS.items()]


def _clip_file(c: dict[str, Any]) -> bool:
    """Ist die Datei da, aus der der Export diesen Clip liest?"""
    try:
        return _source_path(c["asset_id"]).exists()
    except StudioError:
        return False


def render_plan(p: dict[str, Any], preset: str, fit: str | None = None, safe: bool = False) -> dict[str, Any]:
    """Was studio_render.py braucht: Dateipfade, Clips in Sekunden, Ausgabeformat. fit: Einpassen in ein anderes
    Seitenverhältnis (fit, fill, blur; ohne Angabe die Vorgabe der Vorlage). safe: Texte bleiben in den
    Sicherheitsrändern der Vorlage (SAFE_AREAS, Social-Paket)."""
    if fit is not None and fit not in FITS:
        raise StudioError(t(f"Unbekannte Art einzupassen: {fit}", f"Unknown fit: {fit}"))
    if preset not in PRESETS:
        raise StudioError(t(f"Unbekannte Vorlage: {preset}", f"Unknown preset: {preset}"))
    if not p["clips"]:
        raise StudioError(t("Der Schnitt ist leer: erst Szenen übernehmen oder Clips anlegen.",
                            "The edit is empty: conform scenes or add clips first."))
    pr = PRESETS[preset]
    s = p["settings"]
    tracks = {tr["id"]: tr for tr in p["tracks"]}
    gone = sorted((c for c in p["clips"] if not _clip_file(c)), key=lambda c: c["start"])
    if gone:
        at = f"{seconds(gone[0]['start']):.1f}"
        more = len(gone) - 1
        raise StudioError(t(
            f"Im Schnitt fehlt Material: „{_clip_label(p, gone[0])}“ bei {at.replace('.', ',')} s"
            + (t(f" und {more} weitere", f" and {more} more") if more else "") + ". Die Datei wurde gelöscht oder verschoben: den Clip (rot in der "
            "Zeitleiste) löschen oder ersetzen.",
            f'Media is missing in the edit: "{_clip_label(p, gone[0])}" at {at} s' + (t(f" und {more} weitere", f" and {more} more") if more else "")
            + ". The file was deleted or moved: delete or replace the clip (red in the timeline)."))
    clips = []
    for c in p["clips"]:
        path = _source_path(c["asset_id"])
        media = _media(p, c["asset_id"])
        track = tracks.get(c["track"], {})
        clips.append({"track": c["track"], "path": str(path), "media": media["kind"], "audio": media.get("audio", False),
                      "start": seconds(c["start"]), "in": seconds(c["in"]), "out": seconds(c["out"]),
                      "speed": clip_speed(c), "gain_db": c.get("gain_db", 0.0),
                      # Skalieren: Keyframes in Sekunden Medienzeit, wie in/out
                      "scale": float(c.get("scale") or 1.0), "anchor": c.get("anchor") or [0.5, 0.5],
                      "scale_keys": [{"t": seconds(k["at"]), "v": k["value"]} for k in c.get("scale_keys") or []],
                      # stumm geschaltete Spur: ihr Ton fehlt, auch der Ton von Videoclips
                      "muted": bool(c.get("muted") or track.get("muted")),
                      # Ducking (seit 1.7.0): Sätze der Spur „Stimme“ drücken reine Tonclips auf Spuren ohne Bahn (Musik)
                      "role": ("voice" if track.get("lane") == "voice"
                               else "music" if media["kind"] == "audio" and not track.get("lane") else "other"),
                      "transition": ({"kind": c["transition"]["kind"],
                                      "seconds": seconds(c["transition"]["duration"])} if c.get("transition") else None)})
    texts = []  # Textspur (seit 1.9.0): sichtbare Blöcke in Sekunden, mit der Schriftdatei für PIL
    hidden_text = {tr["id"] for tr in p["tracks"] if tr["kind"] == "text" and tr.get("hidden")}
    from . import fonts  # erst hier: liest den Schriftenkatalog nur, wenn exportiert wird
    for x in p.get("texts") or []:
        if x["track"] in hidden_text or not str(x.get("text") or "").strip():
            continue
        texts.append({**{k: v for k, v in x.items() if k not in ("start", "duration", "keys")},
                      "start": seconds(x["start"]), "duration": seconds(x["duration"]),
                      "keys": [{**k, "at": seconds(k["at"])} for k in x.get("keys") or []],
                      "font_path": fonts.resolve(x.get("font") or "Arial", bool(x.get("bold")), bool(x.get("italic"))),
                      "layer": _track_number(x["track"])})
    lossless_audio = pr["codec"] in ("ffv1", "prores")  # PCM schwingt nicht über wie AAC
    # Ausgeblendete Videospuren fehlen im Bild (ihr Ton bleibt, solange die Spur nicht stumm ist)
    visible = [tr["id"] for tr in p["tracks"] if not tr.get("hidden")]
    return {"width": pr.get("width") or s["width"], "height": pr.get("height") or s["height"], "fps": s["fps"],
            "sample_rate": s.get("sample_rate", 48000), "codec": pr["codec"], "bitrate": pr["bitrate"],
            "duration": seconds(edit_duration(p)), "tracks": visible, "clips": clips, "texts": texts,
            "loudness": -14.0, "ceiling_db": -1.0 if lossless_audio else -2.5,
            "ducking": bool(s.get("ducking")), "music_first": bool(s.get("music_first")),
            "fit": fit or pr.get("fit", "fit"),
            "project_size": [s["width"], s["height"]],
            **({"safe_area": list(SAFE_AREAS[preset])} if safe and preset in SAFE_AREAS else {})}


_levels: dict[str, tuple[str, dict[str, Any]]] = {}  # Projekt -> (Schlüssel des Tons, Kurven)
_levels_locks: dict[str, asyncio.Lock] = {}


async def levels(pid: str) -> dict[str, Any]:
    """Wie weit der Export Musik (Ducking) und Effekte (unter der Musik) an jeder Stelle absenkt, für die Vorschau:
    {"step": 0.05, "music": […], "other": […]}, {} ohne Absenkung. Bis 1.13.0 klang beides in der Vorschau lauter als im
    fertigen Film. Gerechnet wird nur, wenn sich am Ton des Schnitts etwas geändert hat."""
    p = await asyncio.to_thread(current, pid)
    ducking, under = bool(p["settings"].get("ducking")), bool(p["settings"].get("music_first"))
    if not p["clips"] or not (ducking or under):
        return {}
    try:
        plan = await asyncio.to_thread(render_plan, p, "youtube-1080p")
    except StudioError:  # es fehlt Material: der Export sagt es, die Vorschau spielt ohne Absenkung weiter
        return {}
    keep = ("path", "media", "audio", "start", "in", "out", "speed", "gain_db", "muted", "role", "transition", "track")
    clips = [{k: c[k] for k in keep} for c in plan["clips"] if not c["muted"] and (c["media"] == "audio" or c["audio"])]
    roles = {c["role"] for c in clips}
    if "music" not in roles or not ((ducking and "voice" in roles) or (under and "other" in roles)):
        return {}
    small = {"duration": plan["duration"], "ducking": ducking, "music_first": under, "clips": clips}
    key = json.dumps(small, sort_keys=True)
    async with _levels_locks.setdefault(pid, asyncio.Lock()):
        if pid in _levels and _levels[pid][0] == key:
            return _levels[pid][1]
        plan_path = config.DATA_DIR / "studio" / f"{db.new_id('lvl')}.plan.json"
        await asyncio.to_thread(plan_path.write_text, key, encoding="utf-8")
        try:
            proc = await asyncio.create_subprocess_exec(
                str(comfy.comfy_python()), "-I", str(Path(__file__).with_name("studio_render.py")), "--levels", str(plan_path),
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            try:
                out, err = await asyncio.wait_for(proc.communicate(), 180)
            except asyncio.TimeoutError:
                await cleanup.stop(proc)
                return {}
            if proc.returncode != 0:
                print(f"[nvai] Absenkung für die Vorschau nicht gerechnet: {err.decode(errors='replace')[-300:]}", flush=True)
                return {}
            found = json.loads(out.decode("utf-8", errors="replace").strip().splitlines()[-1])
        except (OSError, ValueError, IndexError):
            return {}
        finally:
            plan_path.unlink(missing_ok=True)
        _levels[pid] = (key, found)
        return found


# Dateien, die kein Browser abspielt: Sie bekommen eine H.264-Vorschau (meta.preview)
NO_BROWSER = {".mkv", ".mov", ".avi", ".wmv", ".flv", ".mxf", ".mts", ".m2ts", ".ts",
              ".mpg", ".mpeg", ".m2v", ".vob", ".dv"}  # MPEG-2 und DV aus VHS-Aufnahmen (seit 0.5.16)
_previews: set[str] = set()


async def make_preview(asset_id: str) -> None:
    """Vorschau für ein hochgeladenes Video im Hintergrund (kein Auftrag im Verlauf); fertig meldet assets.changed. Auch für ein
    MP4 oder WebM, dessen Zeitachse deutlich nach 0 beginnt (video_tools.probe „start“, seit 1.10.0): Der Browser zeigt es in
    der Zeit der Datei, Schnitt und Export zählen ab ihrem Anfang."""
    if asset_id in _previews:
        return
    _previews.add(asset_id)
    try:
        asset = db.get_asset(asset_id)
        if asset is None or (asset.meta or {}).get("preview"):
            return
        src = config.ASSET_DIR / asset.filename
        name = f"{asset.folder}/{src.stem}.preview.mp4" if asset.folder else f"{src.stem}.preview.mp4"
        script = Path(__file__).with_name("video_tools.py")
        proc = await asyncio.create_subprocess_exec(
            str(comfy.comfy_python()), "-I", str(script), "preview", str(src), str(config.ASSET_DIR / name),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        await proc.communicate()
        if proc.returncode == 0 and (config.ASSET_DIR / name).exists():
            await asyncio.to_thread(db.update_asset_meta, asset_id, {"preview": name})
            jobs.publish({"type": "assets.changed"})
    finally:
        _previews.discard(asset_id)


async def _unlink_soon(paths: list[Path], timeout: float = 15.0) -> None:
    """Dateien eines eben beendeten Renderers löschen. Er läuft hinter dem Starter des ComfyUI-venv als eigener
    Prozess, den Windows erst kurz nach dem Starter beendet; bis dahin hält er seine Dateien offen, und ein einmaliger
    Löschversuch scheiterte still (im vollen Funktionstest von 1.2.1 und 1.2.2 blieb so die 48-Byte-Vorschau eines
    abgebrochenen Exports liegen). Deshalb bis `timeout` alle halbe Sekunde erneut."""
    deadline = time.monotonic() + timeout
    left = list(paths)
    while True:
        still = []
        for f in left:
            try:
                f.unlink(missing_ok=True)
            except OSError:
                still.append(f)
        left = still
        if not left or time.monotonic() >= deadline:
            break
        await asyncio.sleep(0.5)
    for f in left:
        log.warning("Rest eines abgebrochenen Exports nicht löschbar: %s", f.name)


@jobs.register("studio_export")
async def _export(job: Job, ctx: jobs.JobContext) -> list[str]:
    """studio_render.py im ComfyUI-venv (PyAV mit NVENC/AMF/QSV, NumPy); Fortschritt als JSON-Zeilen."""
    pid = job.params["project_id"]
    preset = job.params.get("preset", "youtube-1080p")
    p = await asyncio.to_thread(current, pid)
    plan = await asyncio.to_thread(render_plan, p, preset, job.params.get("fit"), bool(job.params.get("safe")))
    stem = db.new_id("stx")
    name = f"{stem}.{PRESETS[preset].get('ext', 'mp4')}"
    out = config.ASSET_DIR / name
    # MKV (FFV1) und ProRes spielt kein Browser: dieselben Bilder zusätzlich als H.264-Vorschau
    preview = config.ASSET_DIR / f"{stem}.preview.mp4" if out.suffix.lower() in NO_BROWSER else None
    plan_path = config.DATA_DIR / "studio" / f"{job.id}.plan.json"
    plan_path.write_text(json.dumps({**plan, "lang": i18n.lang()}), encoding="utf-8")  # Stufen in der Sprache
    script = Path(__file__).with_name("studio_render.py")
    proc = await asyncio.create_subprocess_exec(
        str(comfy.comfy_python()), "-I", str(script), str(plan_path), str(out), *([str(preview)] if preview else []),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    result: dict[str, Any] = {}
    # stderr nebenher leeren, sonst kann ein voller Puffer den Renderer anhalten
    err_task = asyncio.create_task(proc.stderr.read()) if proc.stderr else None
    ok = False
    try:
        assert proc.stdout is not None
        async with cleanup.stoppable(proc, ctx.should_stop):
            async for raw in proc.stdout:
                line = raw.decode(errors="replace").strip()
                if not line.startswith("{"):
                    continue
                msg = json.loads(line)
                if "progress" in msg:
                    ctx.progress(float(msg["progress"]), msg.get("stage", t("rendert", "rendering")))
                if msg.get("done"):
                    result = msg
        err = (await err_task).decode(errors="replace") if err_task else ""
        if await proc.wait() != 0 or not out.exists():
            raise RuntimeError(t(f"Export fehlgeschlagen: {err[-400:]}", f"Export failed: {err[-400:]}"))
        ok = True
    finally:
        if proc.returncode is None:
            await cleanup.stop(proc)  # erst danach gibt Windows die halbe Datei frei
        plan_path.unlink(missing_ok=True)
        if not ok:
            # Abgebrochen oder gescheitert: die halbe Ausgabe hat keinen Eintrag und wäre sonst unsichtbarer Ballast
            await _unlink_soon([f for f in (out, preview) if f is not None])
    meta = {"studio_project": pid, "preset": preset, **result}
    if preview is not None and preview.exists():
        meta["preview"] = preview.name
    # Untertitel (seit 1.6.0): jede gesprochene Zeile als SRT neben dem Film (YouTube und Player nehmen sie so)
    lines = srt_lines(p)
    if lines:
        sub = config.ASSET_DIR / f"{stem}.srt"
        sub.write_text(srt(lines), encoding="utf-8")
        meta["subtitles"] = sub.name
    # Enthält der Schnitt Material eines Modells, dessen Ergebnisse nicht veröffentlicht werden dürfen (MiniMax H3, auch
    # hochgerechnet), trägt auch der Export dessen rote Marke
    badge = _publish_badge_model([c["asset_id"] for c in p["clips"]])
    if badge:
        meta["badge_model"] = badge
    asset = db.create_asset(kind="video", filename=name, job_id=job.id, prompt=p["name"], model_id=badge, meta=meta)
    return [asset.id]


_QUOTE = re.compile(r"[\"“„]([^\"“”„]{2,})[\"”“]")


def subtitle_lines(p: dict[str, Any]) -> list[tuple[float, float, str]]:
    """Untertitel aus dem Schnitt (seit 1.6.0, langes Video aus einem Szenario): jeder gesprochene Satz mit Anfang und
    Ende auf der Zeitleiste. Ein Clip einer Sprecher-Szene trägt ihren Satz (der Prompt ist der Text); ein Video, das
    den Satz einer Sprecher-Szene spricht (params.audio_from), dessen Satz; sonst der zitierte Text im Prompt eines
    Videos mit Ton (LTX-2.5: says "…"). Stumm geschaltete Spuren und Clips zählen nicht; ausgeblendete Videospuren
    schon, ihr Ton bleibt im Export (seit 1.8.1, wie render_plan)."""
    by_take = {a: s for s in p["scenes"] for a in s.get("takes") or []}
    by_id = {s["id"]: s for s in p["scenes"]}
    silent = {tr["id"] for tr in p.get("tracks") or [] if tr.get("muted")}
    # Clips mit Sätzen aus der Originalaufnahme (seit 1.9.3) und ihre verknüpften Partner: dort gilt das Gehörte, nicht
    # der Satz der Szene (sonst stünde er doppelt da)
    heard = set((p.get("transcripts") or {}))
    heard_links = {c.get("link") for c in p["clips"] if c["id"] in heard and c.get("link")}
    out: list[tuple[float, float, str]] = []
    prev_clip_end = 0.0
    for c in sorted(p["clips"], key=lambda c: c["start"]):
        if c.get("track") in silent or c.get("muted"):
            continue
        if c["id"] in heard or (c.get("link") and c.get("link") in heard_links):
            continue
        # erst die Szene, mit der der Clip verbunden ist (seit 1.9.1: derselbe Take in zwei Szenen ordnete sonst den Satz
        # der falschen zu), sonst die Szene, deren Take er ist
        s = by_id.get(c.get("scene_id") or "") or by_take.get(c.get("asset_id"))
        if s is None:
            continue
        text = ""
        if s.get("lane") == "voice":
            text = s.get("prompt") or ""
        elif s.get("lane") == "video":
            src = by_id.get((s.get("params") or {}).get("audio_from") or "")
            text = (src.get("prompt") if src else "") or " ".join(_QUOTE.findall(s.get("prompt") or ""))
        text = " ".join(text.split())
        if not text:
            continue
        start, end = seconds(c["start"]), seconds(clip_end(c))
        clip_stop = end
        # Lesedauer: rund 2,5 Wörter je Sekunde plus Luft, nie über den Clip hinaus
        end = min(end, start + max(1.5, len(text.split()) / 2.5 + 0.8))
        # derselbe Satz als Ton und als Bild, oder ein geschnittener Clip, dessen zweiter Teil direkt anschließt: einmal
        # (seit 1.8.1 gegen das Ende des Clips gemessen, nicht der Lesedauer; vorher stand der Satz zweimal da)
        if out and out[-1][2] == text and start - max(out[-1][1], prev_clip_end) < 0.5:
            out[-1] = (out[-1][0], max(out[-1][1], end), text)
        else:
            out.append((start, end, text))
        prev_clip_end = clip_stop
    # Untertitel aus der Originalaufnahme (seit 1.9.3, text.transcript): Sätze in der Zeit der Datei, mit dem jetzigen
    # Stand des Clips auf die Zeitleiste umgerechnet; nur das genutzte Stück, stumme Clips und Spuren nicht
    clips = {c["id"]: c for c in p["clips"]}
    for cid, tr in (p.get("transcripts") or {}).items():
        c = clips.get(cid)
        if c is None or c.get("muted") or c.get("track") in silent:
            continue
        in_s, out_s, speed = seconds(c["in"]), seconds(c["out"]), clip_speed(c)
        for a, b, text in tr.get("lines") or []:
            a, b = max(float(a), in_s), min(float(b), out_s)
            if b - a >= 0.2 and text:
                out.append((seconds(c["start"]) + (a - in_s) / speed, seconds(c["start"]) + (b - in_s) / speed, text))
    out.sort(key=lambda x: x[0])
    return out


def srt_lines(p: dict[str, Any]) -> list[tuple[float, float, str]]:
    """Zeilen fürs SRT (seit 1.9.3): die Untertitel-Blöcke einer sichtbaren Textspur, wie sie im Bild stehen (samt
    Korrekturen von Hand), sonst die gesprochenen Sätze (subtitle_lines)."""
    hidden = {tr["id"] for tr in p.get("tracks") or [] if tr["kind"] == "text" and tr.get("hidden")}
    blocks = [x for x in p.get("texts") or [] if x.get("auto") == "subtitles" and x["track"] not in hidden
              and str(x.get("text") or "").strip()]
    if blocks:
        return [(seconds(x["start"]), seconds(x["start"] + x["duration"]), str(x["text"]).strip())
                for x in sorted(blocks, key=lambda o: o["start"])]
    return subtitle_lines(p)


def srt(lines: list[tuple[float, float, str]]) -> str:
    def stamp(x: float) -> str:
        ms = int(round(x * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    return "\n".join(f"{i}\n{stamp(a)} --> {stamp(b)}\n{text}\n" for i, (a, b, text) in enumerate(lines, 1))


async def export(pid: str, preset: str, fit: str | None = None, safe: bool = False) -> Job:
    p = await asyncio.to_thread(current, pid)
    await asyncio.to_thread(render_plan, p, preset, fit, safe)  # Fehler sofort, nicht erst im Auftrag
    return await jobs.submit("studio_export", {"project_id": pid, "preset": preset, "studio_project": pid,
                                               **({"fit": fit} if fit else {}), **({"safe": True} if safe else {})})


# ------------------------------------------------------------------ Social-Paket (seit 1.9.1, Wunsch aus Issue #5)
#
# Aus einem Projekt die Fassungen je Plattform (gleiche Formate nur einmal), ein Begleittext mit Hashtags vom lokalen
# Sprachmodell in der gewünschten Sprache und ein Freigabe-Vermerk. Gepostet wird nichts: Die Plattformen nehmen
# Videos nur über eigene, geprüfte Entwickler-Apps an; das Paket lädt der Nutzer selbst hoch.

SOCIAL_PLATFORMS: dict[str, dict[str, Any]] = {
    "tiktok": {"label": "TikTok", "preset": "shorts-1080x1920", "max_s": 600},
    "instagram_reels": {"label": "Instagram Reels", "preset": "shorts-1080x1920", "max_s": 180},
    "instagram_feed": {"label": "Instagram Feed", "preset": "feed-1080x1350", "max_s": 60},
    "facebook_reels": {"label": "Facebook Reels", "preset": "shorts-1080x1920", "max_s": 90},
    "facebook_feed": {"label": "Facebook Feed", "preset": "feed-1080x1350", "max_s": 240},
    # Querformat für Facebook-Videos (Wunsch aus #5: Fassungen 9:16, 4:5 bzw. 1:1 und 16:9)
    "facebook_video": {"label": "Facebook Video 16:9", "preset": "youtube-1080p", "max_s": 14400},
}
SOCIAL_LANGS = {"de": "German", "en": "English", "tr": "Turkish", "fr": "French", "zh": "Chinese (simplified)",
                "es": "Spanish", "it": "Italian"}


def social_platforms() -> list[dict[str, Any]]:
    return [{"id": k, "label": v["label"], "preset": v["preset"], "max_s": v["max_s"],
             "size": f"{PRESETS[v['preset']]['width']} × {PRESETS[v['preset']]['height']}"}
            for k, v in SOCIAL_PLATFORMS.items()]


# Muster für den Begleittext je Sprache (seit 1.12.1), aus einer anderen Geschichte: nur die Form soll abfärben
SOCIAL_EXAMPLE = {
    "en": ("Who put the old boat on top of the hill?", "Two brothers find it after the storm, and now they want to know how it got there.",
           "#shortstory #oldboat #brothers #afterthestorm #adventure"),
    "de": ("Wer hat das alte Boot auf den Hügel gestellt?", "Zwei Brüder finden es nach dem Sturm und wollen jetzt wissen, wie es dorthin kam.",
           "#Kurzgeschichte #AltesBoot #Brüder #NachDemSturm #Abenteuer"),
    "tr": ("Eski tekneyi tepeye kim koydu?", "İki kardeş onu fırtınadan sonra buluyor ve oraya nasıl geldiğini öğrenmek istiyor.",
           "#kısahikâye #eskitekne #kardeşler #fırtınadansonra #macera"),
    "fr": ("Qui a posé le vieux bateau en haut de la colline ?", "Deux frères le trouvent après la tempête et veulent savoir comment il est arrivé là.",
           "#histoirecourte #vieuxbateau #frères #aprèslatempête #aventure"),
    "zh": ("是谁把旧船放到了山顶上？", "暴风雨过后，两兄弟发现了它，他们想知道它是怎么到那里的。", "#短故事 #旧船 #兄弟 #暴风雨过后 #冒险"),
    "es": ("¿Quién puso el viejo barco en lo alto de la colina?", "Dos hermanos lo encuentran después de la tormenta y quieren saber cómo llegó hasta allí.",
           "#historiacorta #viejobarco #hermanos #despuésdelatormenta #aventura"),
    "it": ("Chi ha messo la vecchia barca in cima alla collina?", "Due fratelli la trovano dopo la tempesta e vogliono sapere come è arrivata lassù.",
           "#raccontobreve #vecchiabarca #fratelli #dopolatempesta #avventura"),
}


def _told(p: dict[str, Any]) -> list[str]:
    """Die gesprochenen Sätze des Films der Reihe nach: aus dem Schnitt, sonst aus den Sprecher-Szenen."""
    told = [x for _a, _b, x in subtitle_lines(p)] or [
        str(s.get("prompt") or "") for s in sorted((x for x in p["scenes"] if x.get("lane") == "voice"), key=lambda x: x["start"])]
    return [x for x in (" ".join(t_.split())[:240] for t_ in told) if x]


def social_translated(p: dict[str, Any], language: str) -> bool:
    """Erst auf Englisch schreiben, dann übersetzen? Ja, wenn die Geschichte in einer anderen Sprache erzählt wird als der Text
    werden soll. Gemessen 26.12.2026 an einer englischen Geschichte (Qwen3.5-9B): direkt „Ein leuchtendes Schloss und ein
    gemeinsamer Traum wachten alle auf“, französisch brachte der Vater die Kekse; übersetzt stimmten beide."""
    if language not in SOCIAL_LANGS or language == "en":
        return False
    from . import minimax_prompt
    told = " ".join(_told(p))
    return not told or minimax_prompt.language(told, "") != SOCIAL_LANGS[language].split()[0]


def social_translation(text: str, language: str) -> str:
    """Nachricht für die Übersetzung (Ziel „social_translate“)"""
    lang = SOCIAL_LANGS.get(language, SOCIAL_LANGS["en"])
    return f"Language: {lang}\n\n{text}\n\nTranslate this post into {lang}."


def social_message(p: dict[str, Any], language: str) -> str:
    """Nachricht ans Sprachmodell (Ziel „social“): Sprache, Titel und die Geschichte. Die Geschichte sind die Sätze, die im
    Film gesprochen werden; Bild-Prompts, gekürzt, nur wenn kaum jemand spricht (seit 1.12.1: alle Prompts gaben eine
    Bildbeschreibung statt eines Beitrags)."""
    key = language if language in SOCIAL_LANGS else "en"
    lang = SOCIAL_LANGS[key]
    told = _told(p)
    lines = [f"Language: {lang}", f"Title: {p.get('name') or ''}"]
    if told:
        lines += ["The story, as it is told in it:", *(f"- {x}" for x in told[:16])]
    if len(told) < 3:
        shown = [" ".join(str(s.get("prompt") or "").split())[:200]
                 for s in sorted((x for x in p["scenes"] if x.get("lane") == "video"), key=lambda x: x["start"])]
        lines += ["What is seen in it:", *([f"- {x}" for x in shown if x][:8] or ["- (no scene descriptions)"])]
    lines += ["", "Example of the form, from another story:", *SOCIAL_EXAMPLE[key], "",
              f"Now write the three lines for this story in {lang}."]
    return "\n".join(lines)


async def social_package(pid: str, platforms: list[str], fit: str, text: str, language: str,
                         subtitles: bool = False) -> dict[str, Any]:
    """Paket anlegen: je benötigtem Format ein Export (Warteschlange „render“), der Text als Datei im Projektordner,
    der Eintrag in p["social"] (Befehl social.add, rückgängig machbar). Zu lange Schnitte je Plattform stehen in
    warnings; der Export läuft trotzdem (die Plattform lehnt beim Hochladen ab). Texte bleiben in den
    Sicherheitsrändern jeder Fassung (SAFE_AREAS). subtitles: vorher die gesprochenen Sätze als Untertitel auf die
    Textspur legen (Befehl text.subtitles, ersetzt frühere; viele schauen ohne Ton)."""
    chosen = [x for x in dict.fromkeys(platforms) if x in SOCIAL_PLATFORMS]
    if not chosen:
        raise StudioError(t("Mindestens eine Plattform wählen.", "Choose at least one platform."))
    if fit not in FITS:
        raise StudioError(t(f"Unbekannte Art einzupassen: {fit}", f"Unknown fit: {fit}"))
    p = await asyncio.to_thread(current, pid)
    length = seconds(edit_duration(p))
    warnings = [t(f"{SOCIAL_PLATFORMS[x]['label']}: höchstens {SOCIAL_PLATFORMS[x]['max_s']} s, der Schnitt hat "
                  f"{round(length)} s.", f"{SOCIAL_PLATFORMS[x]['label']}: at most {SOCIAL_PLATFORMS[x]['max_s']} s, "
                  f"the edit has {round(length)} s.") for x in chosen if length > SOCIAL_PLATFORMS[x]["max_s"]]
    if subtitles:
        if subtitle_lines(p):
            await asyncio.to_thread(apply, pid, "text.subtitles", {})
        else:
            warnings.append(t("Keine Untertitel: Im Schnitt spricht niemand (keine Sprecher-Szene, kein Video mit Satz).",
                              "No subtitles: nobody speaks in the edit (no narrator scene, no video with a line)."))
    exports: dict[str, str] = {}
    for preset in dict.fromkeys(SOCIAL_PLATFORMS[x]["preset"] for x in chosen):
        exports[preset] = (await export(pid, preset, fit, safe=True)).id
    _p, result = await asyncio.to_thread(apply, pid, "social.add", {"platforms": chosen, "fit": fit,
                                                                     "text": text.strip(), "language": language,
                                                                     "exports": exports, "warnings": warnings})
    return {**result, "exports": exports, "warnings": warnings}


def _social_text_file(p: dict[str, Any], pack: dict[str, Any]) -> str:
    """Begleittext als Datei im Projektordner (Social <Datum Uhrzeit>.txt), mit Plattformen und Freigabe."""
    folder = project_folder(p)
    stamp = time.strftime("%Y-%m-%d %H-%M", time.localtime(pack["created_at"]))
    name = f"{folder}/Social {stamp}.txt"
    path = db.asset_file(name)
    if path is not None:
        approved = (t(f"Freigegeben am {time.strftime('%d.%m.%Y %H:%M', time.localtime(pack['approved_at']))}",
                      f"Approved on {time.strftime('%Y-%m-%d %H:%M', time.localtime(pack['approved_at']))}")
                    if pack.get("approved_at") else t("Noch nicht freigegeben", "Not approved yet"))
        labels = ", ".join(SOCIAL_PLATFORMS[x]["label"] for x in pack["platforms"] if x in SOCIAL_PLATFORMS)
        path.write_text(f"{labels}\n{approved}\n\n{pack.get('text') or ''}\n", encoding="utf-8")
    return name


# ------------------------------------------------------------------------ Projekt als Paket (Nutzer 27.10.2026)
#
# „+“ neben der Projektauswahl: Neu, Exportieren, Importieren. Ein Paket ist ein ZIP mit nvai-studio.json (Projekt
# und Angaben aller benutzten Assets) und den Dateien unter files/: Clips, Takes, Start- und Endbilder, vorgegebener
# Ton, die H.264-Vorschauen und auf Wunsch die verlustfreien Kopien (groß: 1080p rund 32 MB je Sekunde). Gepackt
# wird ohne Kompression (Videos sind schon komprimiert). Beim Import bleiben die Asset-IDs; was es dort schon gibt,
# wird nicht noch einmal kopiert, das Projekt bekommt eine neue ID.

PACKAGE_FORMAT = "nvai-studio"
PACKAGE_MANIFEST = "nvai-studio.json"
SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,150}$")


def _way_kept(params: dict[str, Any]) -> list[str]:
    """Start- und Endbild oder Layout-Video, die ein Wechsel des Wegs aus der Szene nahm (params.way_kept, seit 1.9.15):
    Sie rechnen nicht mit, kommen aber beim Zurückwechseln wieder und gehören deshalb weiter zum Projekt."""
    kept = params.get("way_kept")
    return [str(kept[k]) for k in ("image_asset_id", "end_image_asset_id", "guide_asset_id")
            if kept.get(k)] if isinstance(kept, dict) else []


# Felder einer Szene, die auf ein Asset zeigen, eine Liste für Löschschutz, Paket, Vorschau und Reparieren (seit 1.9.16).
# Vorher fehlten je nach Stelle das Originalfoto für „Gesicht nachrechnen“, das Foto der Person für „Im Video tauschen“ und
# das Quellbild einer Fassung in anderem Format: „Verlauf leeren“ löschte sie, und im Paket waren sie nicht dabei.
SCENE_ASSETS = ("image_asset_id", "end_image_asset_id", "guide_asset_id", "audio_asset_id", "voice_asset_id",
                "extend_asset_id", "face_ref_asset_id", "edit_person_asset_id", "print_ref_asset_id", "print_mask_asset_id",
                "controlnet_image_asset_id")


def _source_assets(p: dict[str, Any]) -> set[str]:
    """Vorlagen der Szenen und Figuren: Start- und Endbild, vorgegebener Ton, Aufnahme für die Stimme, Layout-Video,
    Referenzen und die Stimmen der Figuren aus einer Aufnahme (seit 0.5.24; die LoRA-Dateien selbst sind Modelle)."""
    ids: set[str] = set()
    for s in p["scenes"]:
        params = s.get("params") or {}
        ids.update(str(params[k]) for k in SCENE_ASSETS if params.get(k))
        ids.update(a for a in params.get("reference_asset_ids") or [] if a)
        ids.update(_way_kept(params))
        # Fassung in anderem Format: das abgenommene Quellbild, seit 1.12.4 auch das des Endbilds
        crop = params.get("reframe") or {}
        ids.update(x for x in (crop.get("source"), (crop.get("end") or {}).get("source")) if x)
    for c in p.get("characters") or []:
        ids |= _card_assets(c)
    return ids


def _card_assets(c: dict[str, Any]) -> set[str]:
    """Was eine Figur an Dateien braucht: ihre Aufnahme, die Bilder und Vorlagen der Karte (Charakterblätter, seit 1.9.0)"""
    return ({c["voice_asset_id"]} if c.get("voice_asset_id") else set()) | {i["asset_id"] for i in c.get("images") or []} \
        | set(c.get("refs") or []) | set(card_variant.pictures(c))


def _used_assets(p: dict[str, Any]) -> list[str]:
    ids = {c["asset_id"] for c in p["clips"]} | {clip_source(c) for c in p["clips"]} | _source_assets(p)
    for s in p["scenes"]:
        ids.update(s.get("takes") or [])
        # auch die nicht gewählten Startbilder: Im Paket fehlten sie, auf dem anderen Rechner gab es keine Alternative mehr
        ids.update(s.get("start_made") or [])
        ids.update((s.get("start_run") or {}).get("variants") or [])
    return sorted(ids)


def _package_files(p: dict[str, Any], masters: bool) -> tuple[list[dict[str, Any]], list[Path]]:
    assets, files = [], []
    for asset_id in _used_assets(p):
        asset = db.get_asset(asset_id)
        if asset is None or not (config.ASSET_DIR / asset.filename).exists():
            continue  # gelöscht: im Projekt steht der Clip dann als fehlend
        meta = dict(asset.meta or {})
        names = [asset.filename] + [meta[k] for k in ("preview",) if meta.get(k)]
        for key in ("master", "latent"):  # latent: MiniMax „Bestes Bild“, daraus finalisiert auch ein anderer Rechner
            if masters and meta.get(key):
                names.append(meta[key])
            else:
                meta.pop(key, None)
        names = [n for n in names if (config.ASSET_DIR / n).exists()]
        if meta.get("preview") not in names:
            meta.pop("preview", None)
        for key in ("preview", "master", "latent"):  # im ZIP liegen alle Dateien unter files/<Name>, ohne Projektordner
            if meta.get(key):
                meta[key] = Path(meta[key]).name
        assets.append({"id": asset.id, "kind": asset.kind, "filename": Path(asset.filename).name,
                       "prompt": asset.prompt, "model_id": asset.model_id, "meta": meta, "created_at": asset.created_at})
        files += [config.ASSET_DIR / n for n in names]
    return assets, files


def package_info(pid: str) -> dict[str, Any]:
    """Größe eines Pakets mit und ohne verlustfreie Kopien, für die Auswahl in der Oberfläche."""
    p = current(pid)
    _, light = _package_files(p, False)
    _, full = _package_files(p, True)
    return {"name": p["name"], "files": len(light), "bytes": sum(f.stat().st_size for f in light),
            "master_bytes": sum(f.stat().st_size for f in full) - sum(f.stat().st_size for f in light)}


def build_package(pid: str, masters: bool = False) -> tuple[Path, str]:
    """ZIP auf die Platte (Studio-Ordner, Unterordner pakete) und der Dateiname zum Herunterladen."""
    p = current(pid)
    assets, files = _package_files(p, masters)
    folder = _dir() / "pakete"
    folder.mkdir(exist_ok=True)
    path = folder / f"{p['id']}-{int(time.time())}.zip"
    manifest = {"format": PACKAGE_FORMAT, "version": 1, "exported_at": time.time(), "masters": masters,
                "project": p, "assets": assets}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
        z.writestr(PACKAGE_MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=1))
        for f in dict.fromkeys(files):
            z.write(f, f"files/{f.name}")
    slug = re.sub(r"[^\w.-]+", "_", p["name"]).strip("._") or p["id"]
    return path, f"{slug}.nvai-studio.zip"


def _unique_name(name: str, folder: str = "") -> str:
    """Ein freier Dateiname im Ordner, relativ zum Asset-Ordner."""
    stem, suffix = Path(name).stem, Path(name).suffix

    def rel(n: str) -> str:
        return f"{folder}/{n}" if folder else n

    while (config.ASSET_DIR / rel(name)).exists():
        name = f"{stem}-{db.new_id('imp')[4:12]}{suffix}"
    return rel(name)


def import_package(path: Path) -> dict[str, Any]:
    """Paket (ZIP) oder nur das Projekt (JSON) einlesen; gibt das neue Projekt zurück."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            try:
                manifest = json.loads(z.read(PACKAGE_MANIFEST).decode("utf-8"))
            except KeyError:
                raise StudioError(t("Kein Studio-Paket: nvai-studio.json fehlt.",
                                    "Not a Studio package: nvai-studio.json is missing.")) from None
            members = set(z.namelist())
            p = _imported_project(manifest)
            for a in manifest.get("assets") or []:
                _import_asset(z, members, a, p["folder"])
    else:
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise StudioError(t("Weder Studio-Paket (.zip) noch Projekt (.json).",
                                "Neither a Studio package (.zip) nor a project (.json).")) from None
        if "project" not in manifest:  # eine nackte Projektdatei aus studio/
            manifest = {"format": PACKAGE_FORMAT, "project": manifest}
        p = _imported_project(manifest)
    with _lock:
        _save(p)
    return p


def _imported_project(manifest: dict[str, Any]) -> dict[str, Any]:
    """Das Projekt aus einem Paket mit neuer ID, freiem Namen und eigenem Ordner (noch nicht gespeichert)."""
    p = manifest.get("project")
    if manifest.get("format") != PACKAGE_FORMAT or not isinstance(p, dict) or not isinstance(p.get("clips"), list):
        raise StudioError(t("Das ist kein Studio-Projekt.", "This is not a Studio project."))
    now = time.time()
    names = {info["name"] for info in list_projects()}
    name = str(p.get("name") or "Import")
    if name in names:
        name = next(f"{name} ({i})" for i in range(2, 1000) if f"{name} ({i})" not in names)
    p.update(id=db.new_id("stu"), name=name, created_at=now, updated_at=now, version=VERSION)
    p.setdefault("tracks", copy.deepcopy(TRACKS))
    p.setdefault("markers", [])
    p.setdefault("scenes", [])
    p.setdefault("media", {})
    for s in p["scenes"]:  # Aufträge gehören zur anderen Installation
        s["jobs"] = []
        s.pop("waiting_for", None)
        run = s.get("start_run") or {}
        if run.get("done") and run.get("variants"):  # fertige Varianten bleiben zur Wahl stehen
            run.pop("job", None)
        else:
            s.pop("start_run", None)
    p.pop("folder", None)  # der Ordner der anderen Installation
    project_folder(p)
    return p


def _import_asset(z: zipfile.ZipFile, members: set[str], a: dict[str, Any], folder: str = "") -> None:
    """Ein Asset aus dem Paket: vorhandenes bleibt, sonst Dateien kopieren und unter derselben ID eintragen."""
    asset_id = str(a.get("id", ""))
    if not re.fullmatch(r"[a-z]{2,5}_[0-9a-f]{6,32}", asset_id) or a.get("kind") not in ("image", "video", "audio",
                                                                                        "upload"):
        return
    existing = db.get_asset(asset_id)
    if existing is not None and (config.ASSET_DIR / existing.filename).exists():
        _import_extras(z, members, a, existing)
        return
    meta = dict(a.get("meta") or {})
    renamed: dict[str, str] = {}
    for key in ("filename", "preview", "master", "latent"):
        name = a.get("filename") if key == "filename" else meta.get(key)
        if not name:
            continue
        if not SAFE_NAME.match(str(name)) or f"files/{name}" not in members:
            if key == "filename":
                return  # ohne Datei kein Asset
            meta.pop(key, None)
            continue
        target = _unique_name(str(name), folder)
        with z.open(f"files/{name}") as src, open(config.ASSET_DIR / target, "wb") as dst:
            shutil.copyfileobj(src, dst, 1 << 20)
        renamed[key] = target
    for key in ("preview", "master", "latent"):
        if key in renamed:
            meta[key] = renamed[key]
    meta["imported"] = True
    db.insert_asset(asset_id, a["kind"], renamed["filename"], str(a.get("prompt") or ""), str(a.get("model_id") or ""),
                    meta, float(a.get("created_at") or time.time()))


def _import_extras(z: zipfile.ZipFile, members: set[str], a: dict[str, Any], existing: Any) -> None:
    """Das Asset gibt es schon: eine fehlende verlustfreie Kopie oder Vorschau aus dem Paket ergänzen (erst ein Paket
    ohne Kopien importiert, später eins mit)."""
    have = existing.meta or {}
    changes = {}
    for key in ("master", "preview", "latent"):
        name = (a.get("meta") or {}).get(key)
        if not name or (have.get(key) and (config.ASSET_DIR / have[key]).exists()):
            continue
        if not SAFE_NAME.match(str(name)) or f"files/{name}" not in members:
            continue
        target = _unique_name(str(name), existing.folder)  # neben das vorhandene Asset
        with z.open(f"files/{name}") as src, open(config.ASSET_DIR / target, "wb") as dst:
            shutil.copyfileobj(src, dst, 1 << 20)
        changes[key] = target
    if changes:
        db.update_asset_meta(existing.id, changes)


# --------------------------------------------------------------------------------------- Hinweise je Szene

# Was der Assistent von selbst richtig setzt und bei Szenen von Hand leicht fehlt (seit 0.5.30): Die Oberfläche zeigt
# die Hinweise unter den Eigenschaften der Szene, MCP in summary(). Sprache wie NON_EN im Assistenten (Wizard.tsx).
NON_EN = re.compile(r"[äöüßÄÖÜ]|\b(der|das|und|ein|eine|einen|eines|einem|einer|mit|auf|bei|vom|zum|zur|dem|des|ist|"
                    r"sind|nicht|sich|unter|hinter|nach|aus|wird|steht|geht|zieht|hebt|langsam|seine|ihre|alten|alte|"
                    r"kleine|kleiner|große|großen|hellem|dunklen)\b", re.IGNORECASE)
# Gesprochenes in Anführungszeichen darf in jeder Sprache stehen (seit 1.5.0: ein deutscher Satz im englischen Prompt
# löste sonst den Hinweis aus)
QUOTED = re.compile(r"[\"“„«»][^\"“”„«»]*[\"”“«»]")
# Videomodelle mit eigenem Ton (wizard.SOUND_FAMILIES nennt die des Assistenten); MiniMax H3 macht Stereoton
SOUND_FAMILIES = ("ltx25", "ltx23", "kandinsky6", "minimax_h3", "minimax_h3_ref2va", "minimax_h3_fast",
                  "minimax_h3_tiny", "ltx25_gguf", "magi2")


def _vram_gb() -> float | None:
    try:
        from . import hardware
        return hardware.profile().get("vram_gb")
    except Exception:  # noqa: BLE001 - ohne Karte keine Hinweise zum Grafikspeicher
        return None


_PART_SHOT = re.compile(r"\b(?:close[- ]?ups?|close shot|extreme close|macro|detail shot)\b"
                        r"|\bover (?:its|the) (?:\w+ ){0,3}(?:hood|bonnet)\b", re.IGNORECASE)
_VEHICLE_PART = re.compile(r"\b(?:wheels?|tires?|tyres?|hubcaps?|hood|bonnet|bumpers?|grilles?|headlights?|mirrors?|"
                           r"doors?|windows?|windscreen|windshield|dashboard|steering wheel|gear (?:lever|stick|knob)|"
                           r"pedals?|footwell|radio|exhaust|fenders?|tailgate|trunk(?: lid)?|roof rack|scoop)\b",
                           re.IGNORECASE)


def _hint_texts(p: dict[str, Any], s: dict[str, Any], vram: float | None) -> list[str]:
    return [i18n.decimals(h) for h in _hints(p, s, vram)]


def _hints(p: dict[str, Any], s: dict[str, Any], vram: float | None) -> list[str]:
    out: list[str] = []
    params = s.get("params") or {}
    # Eine Vorlage, deren Datei weg ist (seit 1.9.16). Start- und Endbild und Layout einer Videoszene sagt schon ihr Zustand.
    still = s["lane"] == "video" and s.get("kind") == "image"
    needed = [(k, params.get(k)) for k in ("audio_asset_id", "voice_asset_id", "controlnet_image_asset_id",
                                           *(("image_asset_id",) if still else ()))]
    needed += [("reference_asset_ids", a) for a in params.get("reference_asset_ids") or []]
    for key in dict.fromkeys(k for k, a in needed if a and not _asset_ok(a)):
        name = jobs.input_name(key, "txt2img" if still else "")
        out.append(t(f"{name} fehlt: Die Datei wurde gelöscht oder verschoben. Neu wählen oder entfernen.",
                     f"{name} is missing: the file was deleted or moved. Choose another one or remove it."))
    if s["lane"] == "voice":  # der Text eines Sprechersatzes bleibt in seiner Sprache
        return out
    text = s.get("prompt") or ""
    if text.strip() and NON_EN.search(QUOTED.sub(" ", text)):
        out.append(t("Der Prompt ist nicht englisch. Die Modelle verstehen ganze englische Sätze am besten: „Prompt "
                     "ausbauen“ übersetzt und ergänzt ihn.",
                     "The prompt is not in English. The models understand whole English sentences best: “Expand "
                     "prompt” translates and completes it."))
    if s["lane"] == "video" and s.get("kind") == "image" and (hint := _look_hint(p, s)):
        out.append(hint)
    if s["lane"] != "video" or s.get("kind") != "video":
        return out
    model_id = _known_model(s.get("model_id"), "video")
    family = str((registry.get_entry(model_id) or {}).get("family") or "") if model_id else ""
    # Ein Entwurf, aus dem der fertige Clip weiterrechnet (seit 1.10.0): Die Grenzen sind die des fertigen Clips
    plan_p, plan = (_draft_view(p, s, registry.get_entry(model_id), registry.features_for(registry.get_entry(model_id) or {}))
                    or (p, params)) if model_id else (p, params)
    size = _video_size(model_id, plan_p, plan)
    chained = s.get("chain_from") or s.get("chain_marker")
    # Gerechnete Länge samt Vorlauf (seit 1.9.5; wie _job_request: LTX-2.5 mit Startbild, ohne Anschluss, Endbild,
    # Schleife und Layout), beim Anschluss samt der Sekunde aus dem Clip davor (seit 1.10.0)
    lead = (float(p["settings"].get("lead_in_s", LEAD_IN_S) or 0.0)
            if family == "ltx25" and params.get("image_asset_id") and not chained
            and not any(params.get(k) for k in ("end_image_asset_id", "loop", "guide_asset_id")) else 0.0)
    if lead and params.get("song_sync") == "backing":
        entry = registry.get_entry(model_id)
        fps, frames = _scene_frames(seconds(s["duration"]), entry, registry.features_for(entry or {}))
        lead = max(lead, _lead_frames(plan_p, s, plan, model_id, frames, fps, workflows.frame_grid((entry or {}).get("workflow"))[0]) / fps)
    carry = 1.0 if family == "ltx25" and chained else 0.0
    sound = _own_sound_s(p, s)
    rendered = max(seconds(s["duration"]), min(sound, workflows.LTX25_MAX_SECONDS)) + lead + carry
    if sound > seconds(s["duration"]) + 0.3:
        out.append(t(f"Der vorgegebene Ton dauert {sound:.1f} s, die Szene {seconds(s['duration']):.1f} s: Gerechnet wird der ganze Ton "
                     "(höchstens 20 s), im Schnitt endet der Clip mit der Szene mitten im Ton. Die Szene so lang machen wie den Ton "
                     "oder den Ton kürzen.",
                     f"The given sound lasts {sound:.1f} s and the scene {seconds(s['duration']):.1f} s: the whole sound is rendered "
                     "(20 s at most), and in the edit the clip ends with the scene, in the middle of the sound. Make the scene as long "
                     "as the sound, or shorten the sound."))
    feats = registry.features_for(registry.get_entry(model_id) or {}) if model_id else {}
    if feats.get("max_frames") and not params.get("audio_from"):
        longest = int(feats["max_frames"]) / float(feats.get("fps") or (24 if family.startswith("ltx") else 16))
        if seconds(s["duration"]) > longest + 0.1:
            name = str((registry.get_entry(model_id) or {}).get("name") or model_id)
            out.append(t(f"{name} rechnet höchstens {longest:.1f} s am Stück, die Szene ist {seconds(s['duration']):.1f} s lang: "
                         "Der Rest bliebe im Film schwarz. Die Szene kürzen, teilen und mit „Anschluss an“ verbinden oder "
                         "ein Modell mit längeren Clips nehmen (LTX-2.5 bis 20 s).",
                         f"{name} renders at most {longest:.1f} s in one go, and the scene is {seconds(s['duration']):.1f} s "
                         "long: the rest would stay black in the film. Shorten the scene, split it and link the parts with "
                         "“Chain to”, or use a model with longer clips (LTX-2.5 up to 20 s)."))
    if feats.get("refine") and vram and vram < 23 and _video_quality(plan_p, plan, registry.get_entry(model_id) or {}, feats) == "refine":
        most = int((feats.get("draft_final") or {}).get("final_max_frames") or 0)
        limit = most / float(feats.get("fps") or 24)
        over = most and _scene_frames(seconds(s["duration"]), registry.get_entry(model_id), feats)[1] > most
        if over and feats["draft_final"].get("final_beyond") == "unmeasured":
            out.append(t(f"„Bestes Bild“ ist auf Karten bis 16 GB bis {limit:.1f} s am Stück gemessen, die Szene ist "
                         f"{seconds(s['duration']):.1f} s lang: Darüber kann der Speicher ausgehen. Besser die Szene teilen.",
                         f"“Best picture” is measured up to {limit:.1f} s in one go on cards with up to 16 GB, and the scene is "
                         f"{seconds(s['duration']):.1f} s long: beyond that the memory can run out. Better split the scene."))
        elif over:
            out.append(t(f"„Bestes Bild“ läuft auf Karten bis 16 GB bis {limit:.1f} s am Stück, die Szene ist "
                         f"{seconds(s['duration']):.1f} s lang: Darüber kann das Bild mittendrin springen. Die Szene teilen oder "
                         "ihre Qualität auf „Ein Durchgang“ stellen (768p, am Stück bis 13,7 s).",
                         f"“Best picture” runs up to {limit:.1f} s in one go on cards with up to 16 GB, and the scene is "
                         f"{seconds(s['duration']):.1f} s long: beyond that the picture can jump midway. Split the scene or "
                         "set its quality to “One pass” (768p, up to 13.7 s in one go)."))
    dfr = _video_quality(plan_p, plan, registry.get_entry(model_id) or {}, feats) == "dfr" if model_id else False
    # Zu lang für den Grafikspeicher dieser Karte (features.mp_frames, seit 1.16.0: 16 GB halten 20 s in 1080p mit DFR, 8 GB 10 s)
    area = size["width"] * size["height"] / 1e6 * float(feats.get("fps") or 24)
    fits = registry.ltx_fits(feats, plan)
    most = fits.get(registry.ltx_limit("dfr" if dfr else "", plan.get("temporal_upscale")), 0) / area
    if most and rendered > most + 0.05:
        part = (t(f" (die Szene plus {lead:.1f} s Vorlauf, die der Schnitt überspringt)",
                  f" (the scene plus a lead-in of {lead:.1f} s that the edit skips)") if lead else
                t(" (die Szene plus 1 s aus dem Clip davor)", " (the scene plus 1 s of the clip before)") if carry else "")
        usual = (feats.get("mp_frames") or {}).get(registry.ltx_limit("dfr" if dfr else "", plan.get("temporal_upscale")), 0) / area
        other = (t(" Oder die eigenen Rechenkerne (Triton) wieder einschalten: Sie brauchen weniger davon.",
                   " Or switch the own compute kernels (Triton) back on: they need less of it.")
                 if most < rendered <= usual + 0.05 else
                 t(" Oder die Qualität dieser Szene auf Standard stellen.", " Or set the quality of this scene to Standard.")
                 if dfr and rendered <= fits["standard"] / area else
                 t(" Oder das Projekt auf 1280 × 720 stellen.", " Or set the project to 1280 × 720.")
                 if max(size["width"], size["height"]) >= 1900 else "")
        short = max(1.0, int((most - lead - carry) * 10) / 10)
        out.append(t(f"Zu lang für den Grafikspeicher dieser Karte: Gerechnet werden {rendered:.1f} s{part}, bis {most:.1f} s passen "
                     f"hinein, darüber dauert es ein Vielfaches. Die Szene auf {short:.1f} s kürzen oder teilen und mit "
                     f"„Anschluss an“ verbinden.{other}",
                     f"Too long for the graphics memory of this card: {rendered:.1f} s are rendered{part}, up to {most:.1f} s fit, "
                     f"beyond that it takes many times longer. Shorten the scene to {short:.1f} s, or split it and link the "
                     f"parts with “Chain to”.{other}"))
    if params.get("image_asset_id") and s.get("kind") == "video":  # Gesichter im Startbild (seit 1.9.1)
        start = db.get_asset(params["image_asset_id"])
        if _is_image(start):
            faces = image_faces_of(start)
            if faces is None:
                _measure_later(start.id, p["id"])
            elif (hint := start_face_hint(faces)) is not None:
                out.append(hint)
            if not chained and (hint := start_crop_hint(start, size["width"], size["height"])):
                out.append(hint)
    # Figur ohne Startbild, außer das Videomodell kennt jede über ihre LoRA (seit 1.9.15)
    shown = [c for c in _picked_cards(p, params) if c.get("images") or c.get("loras") or card_facts.looks(c)]
    own = registry.get_entry(model_id) if shown and model_id else None
    known = bool(shown) and own is not None and len(
        _cards_held(shown, own, set(params.get("loras_off") or []), pictures=False)) == len(shown)
    if not params.get("image_asset_id") and not chained and not known and (hint := _look_hint(p, s)):
        out.append(hint)
    # Entsteht das Startbild gerade, fehlt es nicht (seit 1.9.16; bis dahin stand der Rat, es zu erzeugen, daneben)
    run = s.get("start_run") or {}
    making = bool(run) and not run.get("done") and not run.get("error")
    if params.get("characters") and not params.get("image_asset_id") and not chained and not known and not making:
        out.append(t("Figur ohne Startbild: Das Videomodell erfindet dann ein Gesicht. „Startbild erzeugen“ oder ein "
                     "Bild aus dem Material auf „Startbild“ ziehen.",
                     "Character without a start image: the video model then invents a face. Use “Generate start "
                     "image” or drag a picture from the media onto “Start image”."))
    # Nahaufnahme eines Fahrzeugteils mit Fahrzeugkarte (seit 1.9.5; Musikvideo-Shorts 11.12.2026): „Startbild erzeugen“
    # klebte das ganze Fahrzeug der Karte als Miniatur ein, ohne Karte stimmte das Fahrzeug nicht (Breite, Scheiben, Seite)
    shot = re.split(r"(?<=[.!?:])\s+", text.strip(), maxsplit=1)[0] if text.strip() else ""
    cards = characters(p)
    if (not params.get("image_asset_id") and not chained and _PART_SHOT.search(shot) and _VEHICLE_PART.search(text)
            and any((cards.get(c) or {}).get("kind") == "vehicle" for c in params.get("characters") or [])):
        out.append(t("Nahaufnahme eines Fahrzeugteils mit Fahrzeugkarte: „Startbild erzeugen“ setzt das ganze Fahrzeug "
                     "dann gern als Miniatur ein, ohne Karte stimmt das Fahrzeug nicht. Besser das Startbild aus einem "
                     "abgenommenen Bild des Fahrzeugs schneiden oder mit ihm als Vorlage bearbeiten.",
                     "Close shot of a vehicle part with a vehicle card: “Generate start image” then tends to paste the "
                     "whole vehicle in as a miniature, and without the card the vehicle comes out wrong. Better cut the "
                     "start image from an approved picture of the vehicle or edit one with it as the reference."))
    if family in SOUND_FAMILIES and not params.get("audio_from") and "no speech" not in text.lower():
        end = s["start"] + s["duration"]
        if any(v["lane"] == "voice" and v["start"] < end and v["start"] + v["duration"] > s["start"]
               for v in p["scenes"]):
            out.append(t("Unter dieser Szene liegt ein Sprechersatz, und das Videomodell macht eigenen Ton, auch "
                         "Stimmen. Für Erzählung „Quiet ambient sound, no speech.“ in den Prompt schreiben; spricht die "
                         "Figur im Bild, unter „Was im Bild gesprochen wird“ den Satz wählen.",
                         "A spoken line lies under this scene, and the video model makes its own sound, voices "
                         "included. For narration add “Quiet ambient sound, no speech.” to the prompt; if the character "
                         "speaks on screen, choose the line under “What is spoken in the picture”."))
    return out


# ------------------------------------------------------------------------------------ Startbild erzeugen

_candidates: tuple[float, list[tuple[str, dict[str, Any]]]] = (0.0, [])


def _start_candidates(cards: list[dict[str, Any]] | tuple[()] = ()) -> list[tuple[str, dict[str, Any]]]:
    """Geladene Bildmodelle für Startbilder und Karten: je Familie des Assistenten die empfohlene Fassung, in deren
    Reihenfolge. Kurz gemerkt: Die Projektansicht fragt je Szene mit Figuren danach. Nimmt keins davon die LoRA einer
    Karte (SDXL, Z-Image, FLUX.1 …), kommt ein geladenes Bildmodell dieser Basis dazu, das aktive zuerst."""
    global _candidates
    now = time.monotonic()
    if not _candidates[1] or now - _candidates[0] >= 3.0:
        out = []
        models = registry.list_models("image")
        loaded = [m for m in models if m.installed and m.runnable and m.usable is not False
                  and m.family in catalog.PREFERRED["start_images"] and not m.id.startswith(catalog.DRAFT_ONLY)]
        families: set[str] = set()
        for m in sorted(loaded, key=lambda m: registry.preference(m, "start_images")):
            entry = registry.get_entry(m.id)
            if entry is not None and m.family not in families:
                families.add(m.family)
                out.append((m.id, entry))
        _candidates = (now, out)
    out = list(_candidates[1])
    bases = {str(x.get("family")) for c in cards for r in c.get("loras") or []
             if (x := registry.get_entry(r["model_id"])) is not None and registry.is_installed(x)}
    for base in sorted(bases - {b for _, e in out for b in lora_bases_for(e)}):
        fits = [(m.id, e) for m in registry.list_models("image") if m.installed and m.runnable and m.usable is not False
                and (e := registry.get_entry(m.id)) is not None and base in lora_bases_for(e)]
        active = registry.get_active_model("image")
        if fits:
            out.append(next((x for x in fits if x[0] == active), fits[0]))
    return out


def _picked_cards(p: dict[str, Any], params: dict[str, Any]) -> list[dict[str, Any]]:
    chars = characters(p)
    return [chars[cid] for cid in params.get("characters") or [] if cid in chars]


def _start_image_model(p: dict[str, Any], s: dict[str, Any]) -> str | None:
    """Bildmodell für ein Startbild: die empfohlene geladene Fassung der ersten Familie des Assistenten
    (catalog.PREFERRED). Mit Karten in der Szene das, das die meisten von ihnen hält (über eine LoRA oder
    ihre Bilder als Referenz, seit 1.9.15; Figuren aus verschiedenen LoRAs vermischen sich, _cards_held); bei Gleichstand
    das, zu dem mehr ihrer LoRAs passen. Ohne Karten entscheidet das Aussehen des Projekts (settings.loras, seit
    1.9.15)."""
    params = s.get("params") or {}
    off = set(params.get("loras_off") or [])
    picked = [c for c in _picked_cards(p, params) if c.get("images") or any(r["model_id"] not in off for r in c.get("loras") or [])]
    looks = {"loras": p["settings"].get("loras") or []}
    best, best_fit = None, (-1, -1)
    for mid, entry in _start_candidates(picked):
        fit = ((len(_cards_held(picked, entry, off)), sum(len(_card_loras(c, entry, off)) for c in picked))
               if picked else (0, len(_card_loras(looks, entry, off))))
        if fit > best_fit:
            best, best_fit = mid, fit
    return best or registry.get_active_model("image")


def _look_hint(p: dict[str, Any], s: dict[str, Any]) -> str | None:
    """Karten mit LoRA, deren Aussehen das Bild dieser Szene nicht hält oder vermischt (seit 1.9.15), samt dem, was
    hilft."""
    params = s.get("params") or {}
    off = set(params.get("loras_off") or [])
    cards = [c for c in _picked_cards(p, params) if c.get("loras") or c.get("images")]
    if not any(c.get("loras") for c in cards):
        return None
    still = s.get("kind") == "image"
    mid = _known_model(s.get("model_id"), "image") if still else _start_image_model(p, s)
    entry = registry.get_entry(mid) if mid else None
    held = _cards_held(cards, entry, off)
    lost = [c for c in cards if c not in held]
    if entry is None or not lost:
        return None

    def plain(e: dict[str, Any]) -> str:  # ohne den deutschen Zusatz in Klammern („volle 50 Schritte“)
        return re.sub(r"\s*\([^()]*\)\s*$", "", str(e.get("name") or e["id"]))
    names, model, cands = ", ".join(c["name"] for c in lost), plain(entry), _start_candidates(cards)
    better = next((e for _, e in cands if len(_cards_held(cards, e, off)) == len(cards)), None)
    if any(_card_loras(c, entry, off) for c in lost):
        mixed = ", ".join(c["name"] for c in cards if _card_loras(c, entry, off))
        if still and better is not None:
            return t(f"{mixed} kommen aus verschiedenen LoRAs, {model} vermischt sie in einem Bild. {plain(better)} hält "
                     "sie nach den Bildern der Karten auseinander: besser dieses Modell wählen.",
                     f"{mixed} come from different LoRAs, and {model} mixes them in one picture. {plain(better)} keeps "
                     "them apart using the pictures on the cards: better choose that model.")
        return t(f"{mixed} kommen aus verschiedenen LoRAs und vermischen sich in einem Bild. Hat jede Karte ein Hauptbild "
                 "(Generieren → Charakterblätter), hält FLUX 3 sie auseinander. Sonst nur eine davon je Bild zeigen.",
                 f"{mixed} come from different LoRAs and mix in one picture. Once every card has a main image (Generate → "
                 "Character sheets), FLUX 3 keeps them apart. Otherwise show only one of them per picture.")
    if still and better is not None:
        return t(f"{model} kennt {names} nur aus der Beschreibung, {plain(better)} hält das Aussehen: besser dieses Modell "
                 "wählen.",
                 f"{model} knows {names} only from the description, {plain(better)} keeps the look: better choose that "
                 "model.")
    alone = [c for c in lost if not c.get("images") and not any(_card_loras(c, e) for _, e in cands)]
    if alone:
        names = ", ".join(c["name"] for c in alone)
        bases = list(dict.fromkeys(str(x.get("family")) for c in alone for r in c["loras"]
                                   if (x := registry.get_entry(r["model_id"])) is not None))
        label = ", ".join(LORA_BASES.get(b, b) for b in bases)
        if any(b in lora_bases_for(e) for b in bases for e in registry.all_entries() if e.get("kind") == "image"):
            return t(f"Kein geladenes Bildmodell nimmt die LoRA von {names} (Basis {label}): Bilder entstehen dann nur nach "
                     "der Beschreibung. Ein passendes Modell unter „Modelle“ laden oder der Karte ein Hauptbild geben.",
                     f"No downloaded image model takes the LoRA of {names} (base {label}): pictures then follow the "
                     "description only. Download a fitting model under “Models” or give the card a main image.")
        return t(f"Die LoRA von {names} gehört zu einem Videomodell ({label}): Bilder entstehen nur nach der Beschreibung. "
                 "Ein Hauptbild auf der Karte hält das Aussehen auch dort.",
                 f"The LoRA of {names} belongs to a video model ({label}): pictures follow the description only. A main "
                 "image on the card keeps the look there too.")
    return t(f"Kein geladenes Bildmodell hält alle Figuren dieser Szene: {model} kennt {names} nur aus der Beschreibung. "
             "Hat jede Karte ein Hauptbild (Generieren → Charakterblätter, bei einer LoRA-Figur entsteht es mit der "
             "LoRA), hält FLUX 3 alle über ihre Bilder.",
             f"No downloaded image model keeps every character of this scene: {model} knows {names} only from the "
             "description. Once every card has a main image (Generate → Character sheets; for a LoRA character it is made "
             "with the LoRA), FLUX 3 keeps all of them through their pictures.")


def _best_start(asset_ids: list[str]) -> str:
    """Welche Variante das Startbild wird: die erste, außer ihr größtes Gesicht ist zu klein und eine andere hat ein
    größeres (wie faces.ts; gemessen hat check_image)."""
    def eyes(asset_id: str) -> float | None:
        found = (image_faces_of(db.get_asset(asset_id)) or {}).get("faces") or []
        return float(found[0]["eyes_1080"]) if found else None
    first = eyes(asset_ids[0])
    if first is None or first >= CHECK_SMALL_FACE:
        return asset_ids[0]
    return max(asset_ids, key=lambda a: eyes(a) or 0.0)


def _start_done(p: dict[str, Any], job: Job, asset_ids: list[str]) -> bool:
    """Für _place_job_assets: die Varianten von „Startbild erzeugen“ an der Szene eintragen und die bessere als Startbild
    einsetzen, wenn inzwischen kein anderes gewählt wurde. Bis 1.9.15 tat das die Oberfläche: Wer das Fenster neu lud oder
    das Projekt wechselte, fand die Bilder nur noch im Material."""
    params = job.params or {}
    sid = params.get("studio_start")
    s = next((x for x in p["scenes"] if x["id"] == sid), None) if sid else None
    run = (s or {}).get("start_run") or {}
    if s is None or not asset_ids or run.get("token") != params.get("studio_start_token"):
        return False  # Szene gelöscht oder inzwischen neu gestartet: die Bilder bleiben im Material
    run["variants"], run["done"] = list(asset_ids), True
    run.pop("error", None)
    # alle Startbilder dieser Szene, auch die früherer Versuche: So heißen sie in Material und Aufträgen weiter
    # „Szene 2 · Startbild“ statt wie der Anfang des Prompts
    s["start_made"] = list(dict.fromkeys([*(s.get("start_made") or []), *asset_ids]))[-40:]
    prm = s.setdefault("params", {})
    pick = _best_start(asset_ids)
    if prm.get("way") == "text" and run.get("way") != "text":
        # während des Laufs auf „Nur Text“ gestellt: für das Zurückwechseln merken, nicht einschalten
        kept = dict(prm.get("way_kept") or {})
        if (kept.get("image_asset_id") or None) == run.get("before"):
            prm["way_kept"] = {**kept, "image_asset_id": pick}
    elif (prm.get("image_asset_id") or None) == run.get("before"):
        prm["image_asset_id"] = run["picked"] = pick
        if prm.get("way") == "text":
            prm["way"] = "start"
    return True


def _start_lost(p: dict[str, Any], s: dict[str, Any]) -> bool:
    """Startbild-Lauf ohne Ergebnis (refresh): abgebrochen, gescheitert oder vom Neustart des Servers beendet."""
    run = s.get("start_run")
    if not run or run.get("done") or run.get("error"):
        return False
    if not run.get("job"):
        if time.time() - float(run.get("at") or 0) < 60:
            return False  # wird gerade abgeschickt
        s.pop("start_run")
        return True
    job = db.get_job(run["job"])
    if job is not None and job.status in ("queued", "running"):
        return False
    if job is not None and job.status == "done" and _start_done(p, job, [a.id for a in db.assets_for_job(job.id)]):
        return True
    run["error"] = (job.error if job is not None and job.status == "error" else None) or t("Abgebrochen.", "Cancelled.")
    return True


async def submit_start_image(pid: str, sid: str, own: dict[str, Any] | None = None) -> Job:
    """„Startbild erzeugen“ (seit 0.5.30): zwei Varianten für eine Videoszene, wie die Startbilder des Assistenten, im
    Projektordner; Figuren der Szene mit ihren LoRAs und Trigger-Wörtern. Die bessere wird das Startbild (_start_done),
    die andere steht daneben zur Wahl. `own` (Assistent, seit 1.9.16): fertiger Bild-Prompt mit Vorlagen und Größe; dazu
    kommt nur noch das Aussehen des Projekts. Mit own.cast (seit 1.10.0) ist own.prompt nur der Text der Szene, ihre Karten
    kommen wie sonst als Referenzbilder und Sätze davor."""
    own = own or {}
    given = str(own.get("prompt") or "").strip()
    p = load(pid)
    s = _find(p["scenes"], sid, t("Szene", "scene"))
    if s["lane"] != "video" or s.get("kind") != "video":
        raise StudioError(t("Ein Startbild gibt es nur für Videoszenen.", "Only video scenes have a start image."))
    if not given and not s.get("prompt", "").strip():
        raise StudioError(t("Die Szene hat noch keinen Prompt.", "The scene has no prompt yet."))
    model_id = own.get("model_id") or _start_image_model(p, s)
    if not model_id:
        raise StudioError(t("Kein Bildmodell geladen (Modelle → Bild).",
                            "No image model is downloaded (Models → Image)."))
    params = dict(s.get("params") or {})
    place: dict[str, Any] = {}
    shape = {} if given else _structure(params)
    if shape and params.get("same_place"):
        raise StudioError(t("„Gleicher Ort“ und „Aufbau nach Vorlage“ gehen nicht zusammen: Eins von beiden ausschalten.",
                            '"Same place" and "Structure from a template" do not work together: switch one of them off.'))
    if shape:
        model_id = structure_model(model_id)
    if params.get("same_place") and not given:
        first, seen = await asyncio.to_thread(_same_place, p, s)
        if not _takes_references(registry.get_entry(model_id)):  # Modell nach den LoRAs der Karten: nimmt keine Vorlage
            model_id = next((mid for mid, e in _start_candidates() if _takes_references(e)), None)
            if model_id is None:
                raise StudioError(t("„Gleicher Ort“ braucht ein Bildmodell, das Referenzbilder nimmt, etwa FLUX 3 Image Klein.",
                                    '"Same place" needs an image model that takes reference images, such as FLUX 3 Image Klein.'))
        text = still_text.still_prompt(s["prompt"])
        new = {**s, "params": {**params, "characters": [c for c in params.get("characters") or [] if c not in seen]}}
        refs, cast_text = _scene_cast(p, new, model_id, text, offset=1)
        refs = [first, *refs]
        kind = registry.features_for(registry.get_entry(model_id)).get("reference_label") or ""
        name = {"picture": "<Picture 1>", "image": "<image1>"}.get(kind, "the first image")
        cards = [c for c in (characters(p).get(i) for i in new["params"]["characters"]) if c]
        drawn = _same_look(p, s, name, not cards or any((c.get("kind") or "person") in ("person", "group") for c in cards))
        base = " ".join(x for x in (SAME_PLACE.format(first=name), cast_text, drawn, styles.strip(text)) if x)
        # Genau das Format der Vorlage: 1920 × 1072 zu 1920 × 1088 verschöbe den Ausschnitt
        wh = imagesize.size(config.ASSET_DIR / db.get_asset(first).filename)
        side = int(registry.features_for(registry.get_entry(model_id)).get("max_side") or preselect.IMAGE_MAX_SIDE)
        fits = wh is not None and all(x % 16 == 0 and x <= side for x in wh)
        place = {"upsample_prompt": False, **({"width": wh[0], "height": wh[1]} if fits else {})}
    elif given and not own.get("cast"):
        refs, base = list(own.get("reference_asset_ids") or []), _styled(p, s, given, "image")
    else:
        # Charakterkarten der Szene (seit 1.9.0): ihre Ansichten als Referenzbilder, ihre Beschreibung vor den Prompt
        text = given or still_text.still_prompt(s["prompt"])
        refs, cast_text = _scene_cast(p, s, model_id, text)
        base = _styled(p, s, text, "image", cast_text)
    look, prompt = _character_look(p, {**s, "prompt": base}, model_id, params, start=True)
    size = next(({"width": x["width"], "height": x["height"]} for x in (own, place) if x.get("width") and x.get("height")),
                None) or _image_size(p, {}, model_id)
    ausbau = next((x["upsample_prompt"] for x in (own, place) if "upsample_prompt" in x), None)
    req = GenerateImageRequest(prompt=prompt, model_id=model_id, **size, loras=look, batch_size=own.get("batch_size", 2),
                               **({"reference_asset_ids": refs} if refs else {}),
                               **({"upsample_prompt": ausbau} if ausbau is not None else {}), **shape)
    return await _start_job(pid, sid, req.model_dump())


async def _start_job(pid: str, sid: str, params: dict[str, Any], kind: str | None = None) -> Job:
    """Bildauftrag, dessen Ergebnis das Startbild der Videoszene wird (scene.start_run, eingesetzt von _start_done). kind
    „extend“ (seit 1.11.0) = das vorhandene Startbild wird erweitert, sonst entstehen neue Varianten."""
    token = db.new_id("st")

    def note(change: Callable[[dict[str, Any]], None]) -> None:
        with _lock:
            q = load(pid)
            x = next((x for x in q["scenes"] if x["id"] == sid), None)
            if x is not None:
                change(x)
                q["updated_at"] = time.time()
                _save(q)

    def begin(x: dict[str, Any]) -> None:
        prm = x.get("params") or {}
        x["start_run"] = {"token": token, "at": time.time(), "before": prm.get("image_asset_id") or None, "way": prm.get("way"),
                          **({"kind": kind} if kind else {})}

    def end(x: dict[str, Any]) -> None:
        if (x.get("start_run") or {}).get("token") == token:
            x.pop("start_run")
    note(begin)
    try:
        job = await jobs.submit("txt2img", {**params, "studio_project": pid, "studio_start": sid,
                                            "studio_start_token": token})
    except BaseException:
        note(end)
        raise

    def sent(x: dict[str, Any]) -> None:
        if (x.get("start_run") or {}).get("token") == token:
            x["start_run"]["job"] = job.id
    note(sent)
    return job


# ----------------------------------------------------------------- Aufbau nach Vorlage, Bild erweitern (seit 1.11.0)

STRUCTURE_KEYS = ("controlnet_image_asset_id", "controlnet_preprocess", "controlnet_strength", "controlnet_start", "controlnet_end")


def _structure(params: dict[str, Any]) -> dict[str, Any]:
    """Aufbau nach Vorlage an einer Szene: was davon in den Bildauftrag geht, leer ohne Vorlage."""
    if not params.get("controlnet_image_asset_id"):
        return {}
    return {k: params[k] for k in STRUCTURE_KEYS if params.get(k) is not None}


def structure_model(prefer: str | None) -> str:
    """Bildmodell für einen Aufbau nach Vorlage: das der Szene, wenn es Vorlagen nimmt, sonst das empfohlene geladene
    (Qwen-Image-2512). FLUX 3 und die anderen kennen kein ControlNet; die Oberfläche sagt den Wechsel dazu."""
    if prefer and registry.controlnet_for(registry.get_entry(prefer)):
        return prefer
    found = next((mid for mid, e in _start_candidates() if registry.controlnet_for(e)), None)
    if found is None:
        raise StudioError(t("Aufbau nach Vorlage braucht Qwen-Image-2512: unter „Modelle“ → „Bild“ laden.",
                            'Structure from a template needs Qwen-Image-2512: download it under "Models" → "Image".'))
    return found


EXTEND_PROMPT = ("The same scene continues seamlessly beyond the edges, in the same style, with the same lighting and the same "
                 "perspective.")
EXTEND_MIN = 0.02  # unter 2 % der Seite füllt das Bild den Rahmen schon


def _extend_model() -> str:
    """Bildmodell zum Erweitern: eins, das per Referenz weitermalt (FLUX 3: nahtlos), sonst eins mit Maske (Qwen, SDXL: die
    Kante am alten Rand bleibt eher zu sehen)."""
    active = registry.get_active_model("image")
    found = [*_start_candidates(), *([(active, registry.get_entry(active))] if active else [])]
    for way in ("reference", "mask"):
        for mid, e in found:
            if e is not None and registry.features_for(e).get("outpaint") == way:
                return mid
    raise StudioError(t("Zum Erweitern fehlt ein Bildmodell, das es kann: FLUX 3 Image Klein unter „Modelle“ → „Bild“ laden.",
                        'Extending needs an image model that can do it: download FLUX 3 Image Klein under "Models" → "Image".'))


def extend_plan(p: dict[str, Any], s: dict[str, Any], own: dict[str, Any]) -> dict[str, Any]:
    """Wie das Bild einer Szene im Rahmen des Projekts sitzt und was drumherum dazukommt: asset_id, model_id, width, height,
    outpaint [links, oben, rechts, unten] und outpaint_fit (Größe, auf die das Bild vorher kommt)."""
    if s["lane"] != "video":
        raise StudioError(t("Erweitern gibt es nur für Bild- und Videoszenen.", "Only picture and video scenes can be extended."))
    asset_id = own.get("asset_id") or (s.get("take") if s.get("kind") == "image" else (s.get("params") or {}).get("image_asset_id"))
    asset = db.get_asset(asset_id) if asset_id and _asset_ok(asset_id) else None
    dims = imagesize.size(config.ASSET_DIR / asset.filename) if asset is not None and _is_image(asset) else None
    if dims is None:
        raise StudioError(t("Die Szene hat noch kein Bild, das sich erweitern lässt.", "The scene has no picture yet that could be extended."))
    model_id = _extend_model()
    size = _image_size(p, {}, model_id)
    w, h = size["width"], size["height"]
    k = min(w / dims[0], h / dims[1]) * min(1.0, max(0.3, float(own.get("scale") or 1.0)))
    fw, fh = min(w, round(dims[0] * k)), min(h, round(dims[1] * k))
    if w - fw < EXTEND_MIN * w and h - fh < EXTEND_MIN * h:
        raise StudioError(t("Das Bild füllt den Rahmen schon. Kleiner stellen, dann kommt rundum etwas dazu.",
                            "The picture already fills the frame. Make it smaller, and something is added all around."))
    # Ein Rest von höchstens 2 % auf einer Achse bekommt keinen eigenen Durchgang: das Bild wird um diese Pixel gestreckt
    fw = w if w - fw < EXTEND_MIN * w else fw
    fh = h if h - fh < EXTEND_MIN * h else fh
    x, y = (min(1.0, max(0.0, float(own[key] if own.get(key) is not None else 0.5))) for key in ("x", "y"))
    left, top = round((w - fw) * x), round((h - fh) * y)
    return {"asset_id": asset_id, "model_id": model_id, "width": w, "height": h, "outpaint_fit": [fw, fh],
            "outpaint": [left, top, w - fw - left, h - fh - top]}


async def submit_extend(pid: str, sid: str, own: dict[str, Any], comfy_up: bool = False) -> dict[str, Any]:
    """Bild erweitern (Nutzer 24.12.2026: „Standbilder im Studio: ControlNet und Erweitern umsetzen“): Das Ergebnis hat immer
    das Format des Projekts. Videoszene: Es wird das Startbild (scene.start_run). Standbild: ein neuer, gewählter Take, der alte
    bleibt. own.dry rechnet nichts und nennt dazu die Zeit."""
    from . import estimate  # erst hier: estimate liest registry und hardware, studio wird früh importiert
    p = await asyncio.to_thread(refresh, pid)
    s = _find(p["scenes"], sid, t("Szene", "scene"))
    plan = extend_plan(p, s, own)
    entry = registry.get_entry(plan["model_id"]) or {}
    text = str(own.get("prompt") or "").strip().rstrip(".")
    req = GenerateImageRequest(
        prompt=f"{text}. {EXTEND_PROMPT}" if text else EXTEND_PROMPT, model_id=plan["model_id"], image_asset_id=plan["asset_id"],
        width=plan["width"], height=plan["height"], outpaint=plan["outpaint"], outpaint_fit=plan["outpaint_fit"], denoise=1.0,
        batch_size=1, **({"upsample_prompt": True} if registry.features_for(entry).get("upsampler") else {}))
    plan["model_name"] = registry.display_name(entry) if entry else plan["model_id"]
    plan["seamless"] = registry.features_for(entry).get("outpaint") == "reference"
    if own.get("dry"):
        return {"plan": plan, "estimate": await asyncio.to_thread(estimate.one, "txt2img", req.model_dump(), comfy_up)}
    if s.get("jobs"):
        raise StudioError(t("Die Szene rechnet gerade.", "The scene is computing right now."))
    if s.get("kind") != "image":
        run = s.get("start_run") or {}
        if run and not run.get("done") and not run.get("error"):
            raise StudioError(t("Das Startbild dieser Szene entsteht gerade.", "The start image of this scene is being made right now."))
        return {"plan": plan, "job": await _start_job(pid, sid, req.model_dump(), "extend")}
    job = await jobs.submit("txt2img", {**req.model_dump(), "studio_project": pid})
    with _lock:
        p = load(pid)
        s = _find(p["scenes"], sid, t("Szene", "scene"))
        s.setdefault("jobs", []).append(job.id)
        s["error"] = None
        p["updated_at"] = time.time()
        _save(p)
    return {"plan": plan, "job": job}


# ----------------------------------------------------------------- Fassung in anderem Format (seit 1.9.5)

# Nutzer 11.12.2026 (Musikvideo → Shorts): Neu erzeugte Hochformat-Startbilder erfanden die Fahrzeuge neu (Breite,
# Scheiben, Seite), Erweitern wiederholte das Motiv (ein zweiter Kopf). Ein Ausschnitt aus dem abgenommenen Startbild,
# mit SeedVR2 geschärft, erfindet nichts; so wurden 41 von 42 Einstellungen abgenommen. Die Lage wählt
# reframe_tools.py (Gesichter, dann Kanten, Zug zur Mitte); liegt ein Gesicht oder viel Kante auf dem Rand, steht das in
# params.reframe.cut, denn Angeschnittenes erfindet das Videomodell, sobald es ins Bild kommt.
REFORMATS: dict[str, tuple[int, int]] = {"9:16": (1080, 1920), "1:1": (1080, 1080), "4:5": (1080, 1350),
                                          "16:9": (1920, 1080)}
# Was in der neuen Fassung nicht mehr passt: Bilder und Flächen im alten Format, feste Maße, Freigaben der alten Takes
_REFRAME_DROP_PARAMS = ("image_asset_id", "end_image_asset_id", "guide_asset_id", "way_kept", "width", "height",
                        "print_boxes", "print_mask_asset_id", "take_ok")


def _reframe_tool(*args: Any) -> dict[str, Any]:
    """reframe_tools.py im Python mit OpenCV (wie der Prüfschritt der Gesichter), eine JSON-Zeile zurück."""
    from .face_fix import _opencv_python  # erst hier: face_fix zieht jobs und comfy nach
    script = Path(__file__).with_name("reframe_tools.py")
    proc = subprocess.run([str(_opencv_python()), "-I", str(script), *(str(a) for a in args)], capture_output=True,
                          text=True, errors="replace", timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode != 0:
        raise StudioError(t(f"Ausschnitt nicht möglich: {proc.stderr[-300:]}",
                            f"Cannot cut the frame: {proc.stderr[-300:]}"))
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _reframe_source(src: dict[str, Any], s: dict[str, Any], folder: str) -> str | None:
    """Das abgenommene Bild einer Szene der Vorlage: bei Videoszenen das Startbild des gewählten Takes, sonst das der
    Szene, sonst ein Bild des Takes an seinem Einstieg im Schnitt (als eigenes Bild im Zielordner); bei Standbildern der
    Take selbst. None, wenn es nichts Abgenommenes gibt (die Szene bleibt dann ohne Startbild)."""
    take = db.get_asset(s["take"]) if s.get("take") else None
    if s.get("kind") == "image":
        return s["take"] if _is_image(take) else None
    base = (take.meta or {}).get("image_asset_id") if take is not None else None
    if base and _is_image(db.get_asset(base)):
        return base
    img = (s.get("params") or {}).get("image_asset_id")
    if img and _is_image(db.get_asset(img)):
        return img
    if take is None or not _is_video(take):
        return None
    clip = next((c for c in src["clips"] if c.get("scene_id") == s["id"] and c["asset_id"] == s["take"]
                 and c["track"].startswith("V")), None)
    sec = (clip["in"] / TICKS_PER_SECOND) if clip else clip_info.lead_in(take)
    return _frame_asset(s["take"], sec, folder,
                        t(f"Bild bei {sec:.2f} s von „{s['title'][:40]}“".replace(".", ","), f'Frame at {sec:.2f} s of "{s["title"][:40]}"'))


def _reframe_strip(src_id: str, width: int, height: int, folder: str, title: str,
                   center: float | None = None) -> tuple[str, dict[str, Any]]:
    """Ausschnitt im Seitenverhältnis width:height aus dem Bild src_id als neues Bild im Zielordner (ungeschärft)."""
    _, path = _asset_path(src_id)
    win = _reframe_tool("window", path, width, height, *(() if center is None else (f"{float(center):.4f}",)))
    name = f"{folder}/{db.new_id('upl')}.png" if folder else f"{db.new_id('upl')}.png"
    _reframe_tool("crop", path, config.ASSET_DIR / name, win["x0"], win["y0"], win["w"], win["h"])
    badge = _publish_badge_model([src_id])
    label = t(f"Ausschnitt {width} × {height} aus „{title[:40]}“", f'{width} × {height} crop of "{title[:40]}"')
    meta = {"studio_reframe_of": src_id, "window": {k: win[k] for k in ("x0", "y0", "w", "h", "axis", "center", "cut")},
            **({"badge_model": badge} if badge else {})}
    return db.create_asset(kind="upload", filename=name, prompt=label, model_id=badge, meta=meta).id, win


def _reframe_end(src_id: str | None, width: int, height: int, folder: str, title: str,
                 center: float | None) -> tuple[str, str, dict[str, Any]] | None:
    """Endbild einer Szene „Start und Ende“ (seit 1.12.1): an derselben Stelle geschnitten wie das Startbild, sonst wanderte das
    Bild im Clip zur Seite. (Quelle, Zuschnitt, Fenster); None ohne Endbild."""
    if not src_id or not _is_image(db.get_asset(src_id)):
        return None
    return (src_id, *_reframe_strip(src_id, width, height, folder, title, center))


async def _reframe_apply(pid: str, sid: str, src_id: str, strip: str, win: dict[str, Any], sharpen: bool,
                         end: tuple[str, str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """Zuschnitt in die Szene eintragen; mit sharpen einen SeedVR2-Auftrag auf das Zielformat, dessen Ergebnis
    _place_job_assets einsetzt (nur das des letzten Zuschnitts: Marke token), sonst gleich den Zuschnitt. Ist kein Modell
    zum Schärfen geladen, gilt der Zuschnitt ungeschärft mit Hinweis (reframe.unsharp; bis 1.9.15 blieb die Szene dann
    für immer ohne Startbild); scheitert das Schärfen, holt _reframe_fallback das nach."""
    token = db.new_id("rf")
    unsharp = None
    if sharpen and not await asyncio.to_thread(registry.get_active_model, "upscale"):
        sharpen = False
        unsharp = t("Nicht geschärft: Dafür fehlt SeedVR2 (unter „Modelle“ laden, dann hier neu schneiden).",
                    "Not sharpened: SeedVR2 is missing (download it under “Models”, then cut again here).")
    with _lock:
        q = load(pid)
        s = _find(q["scenes"], sid, t("Szene", "scene"))
        width, height = int(q["settings"]["width"]), int(q["settings"]["height"])
        prm = s.setdefault("params", {})
        prm["reframe"] = {"source": src_id, "strip": strip, "token": token, "center": win.get("center"),
                          "box": [win["x0"], win["y0"], win["w"], win["h"]], "size": [win["cols"], win["rows"]],
                          "axis": win.get("axis"), "cut": win.get("cut") or {}, "auto": bool(win.get("auto")),
                          "sharp": None, **({"unsharp": unsharp} if unsharp else {}),
                          **({"end": {"source": end[0], "strip": end[1], "sharp": None, "cut": end[2].get("cut") or {}}} if end else {})}
        if not sharpen:
            _reframe_set(s, strip)
            if end:
                prm["end_image_asset_id"] = end[1]
        q["updated_at"] = time.time()  # sonst lädt die offene Seite nicht nach und bietet neue Startbilder an
        _save(q)
    if not sharpen:
        return {"scene": sid, "strip": strip, "job": None, **prm["reframe"]}
    async def sharper(image: str, w: dict[str, Any], **extra: Any) -> tuple[Job, float]:
        scale = round(min(4.0, max(1.0, width / max(w["w"], 1), height / max(w["h"], 1))), 3)
        req = RestoreImageRequest(image_asset_id=image, repair=False, colorize=False, sharpen=True, scale=scale)
        return await jobs.submit("restore", {**req.model_dump(), "studio_project": pid, "studio_reframe": sid,
                                             "studio_reframe_token": token, **extra}), scale

    job, scale = await sharper(strip, win)
    last = (await sharper(end[1], end[2], studio_reframe_end=True))[0] if end else None
    with _lock:
        q = load(pid)
        s = next((x for x in q["scenes"] if x["id"] == sid), None)
        info = ((s or {}).get("params") or {}).get("reframe") or {}
        if info.get("token") == token:
            info["job"] = job.id
            if last:
                info["end"]["job"] = last.id
            _save(q)
    return {"scene": sid, "strip": strip, "job": job.id, "scale": scale, "cut": win.get("cut") or {}}


def _reframe_fallback(s: dict[str, Any]) -> bool:
    """Schärfen abgebrochen oder gescheitert: der Zuschnitt gilt ungeschärft, mit Grund (refresh)."""
    info = (s.get("params") or {}).get("reframe") or {}
    changed = False
    for part in (info, info.get("end") or {}):
        if not part.get("job") or part.get("sharp") or part.get("unsharp") or not part.get("strip"):
            continue
        job = db.get_job(part["job"])
        if job is not None and job.status not in ("error", "cancelled") or db.get_asset(part["strip"]) is None:
            continue
        if part is info:
            _reframe_set(s, part["strip"])
        else:
            s["params"]["end_image_asset_id"] = part["strip"]
        why = (job.error if job is not None and job.status == "error" else None) or t("abgebrochen", "cancelled")
        part["unsharp"] = t(f"Nicht geschärft: {why[:200]}", f"Not sharpened: {why[:200]}")
        changed = True
    return changed


def _reframe_set(s: dict[str, Any], asset_id: str) -> None:
    """Ergebnis eines Zuschnitts einsetzen: bei Videoszenen als Startbild, bei Standbildern als Take."""
    if s.get("kind") == "image":
        s["takes"] = [x for x in s.get("takes") or [] if x != asset_id] + [asset_id]
        s["take"] = asset_id
    else:
        s.setdefault("params", {})["image_asset_id"] = asset_id


def _reframe_done(p: dict[str, Any], job: Job, asset_ids: list[str]) -> bool:
    """Für _place_job_assets: Ergebnis eines Schärfe-Auftrags von „Fassung in anderem Format“ einsetzen."""
    sid = (job.params or {}).get("studio_reframe")
    if not sid or not asset_ids:
        return False
    s = next((x for x in p["scenes"] if x["id"] == sid), None)
    info = ((s or {}).get("params") or {}).get("reframe") or {}
    if s is None or info.get("token") != (job.params or {}).get("studio_reframe_token"):
        return False  # inzwischen neu zugeschnitten: das ältere Ergebnis bleibt nur im Material
    if (job.params or {}).get("studio_reframe_end"):
        if not info.get("end"):
            return False
        s["params"]["end_image_asset_id"] = info["end"]["sharp"] = asset_ids[0]
        return True
    _reframe_set(s, asset_ids[0])
    info["sharp"] = asset_ids[0]
    return True


async def reformat(pid: str, fmt: str = "9:16", name: str = "", sharpen: bool = True) -> dict[str, Any]:
    """Fassung in anderem Format: neues Projekt mit Karten, Szenen (Zeiten, Prompts, Einstellungen), Ton, Texten und
    Markern der Vorlage im Format fmt; Videoszenen bekommen als Startbild einen Ausschnitt ihres abgenommenen Bildes
    (mit sharpen über SeedVR2 auf das Zielformat geschärft), ein Endbild denselben Ausschnitt, Standbilder ihn als Take. Videos rechnet es
    nicht; die Szenen stehen danach bereit zum Prüfen und Erzeugen. Die Zuschnitte laufen im Hintergrund weiter."""
    if fmt not in REFORMATS:
        raise StudioError(t(f"Unbekanntes Format: {fmt} (möglich: {', '.join(REFORMATS)})",
                            f"Unknown format: {fmt} (possible: {', '.join(REFORMATS)})"))
    src = current(pid)
    width, height = REFORMATS[fmt]
    sw, sh = int(src["settings"]["width"]), int(src["settings"]["height"])
    if abs(width / height - sw / sh) < 0.01:
        raise StudioError(t("Das Projekt hat schon dieses Format.", "The project already has this format."))
    fps = src["settings"].get("fps") or [24, 1]
    q = create(name.strip() or f"{src['name']} · {fmt}", width, height, (int(fps[0]), int(fps[1])))
    # Schrift ist ein Anteil der Bildhöhe: im Hochformat sonst dreimal so breit wie im Querformat
    k = min(3.0, max(0.3, math.sqrt((width / height) / (sw / sh))))
    with _lock:
        q = load(q["id"])
        q["settings"] = {**copy.deepcopy(src["settings"]), "width": width, "height": height}
        q["characters"] = copy.deepcopy(src.get("characters") or [])
        q["markers"] = copy.deepcopy(src.get("markers") or [])
        q["tracks"] = copy.deepcopy(src["tracks"])
        q["clips"] = [copy.deepcopy(c) for c in src["clips"] if not c["track"].startswith("V")]
        for c in q["clips"]:
            c.pop("link", None)
        kept = {c["asset_id"] for c in q["clips"]}
        q["media"] = {aid: copy.deepcopy(m) for aid, m in (src.get("media") or {}).items() if aid in kept}
        texts = copy.deepcopy(src.get("texts") or [])
        for x in texts:
            x["size"] = round(min(0.5, max(0.004, float(x.get("size") or 0.05) * k)), 4)
        q["texts"] = texts
        scenes = copy.deepcopy(src["scenes"])
        for s in scenes:
            if s.get("lane") != "video":
                continue  # Stimme, Musik, Klang behalten ihre Takes: Ton passt in jedes Format
            s["take"], s["takes"], s["error"], s["jobs"] = None, [], None, []
            for key in ("cancelled", "waiting_for", "last_job", "start_run", "start_made"):
                s.pop(key, None)  # im Original abgebrochen: die Fassung zeigte „abgebrochen“ statt „Startbild fehlt“
            for key in _REFRAME_DROP_PARAMS:
                (s.get("params") or {}).pop(key, None)
        q["scenes"] = scenes
        q["reformat_of"] = {"project": src["id"], "format": fmt}
        _save(q)
    _soon(_reframe_all(src["id"], q["id"], sharpen))
    todo = [s["id"] for s in q["scenes"] if s.get("lane") == "video"]
    return {"project": q["id"], "name": q["name"], "width": width, "height": height, "scenes": len(todo)}


async def _reframe_all(src_id: str, pid: str, sharpen: bool) -> None:
    """Zuschnitte aller Videoszenen nacheinander (je Bild unter einer Sekunde, dazu SeedVR2 in der Warteschlange)."""
    try:
        src = load(src_id)
        q = load(pid)
    except NotFound:
        return
    width, height = int(q["settings"]["width"]), int(q["settings"]["height"])
    folder = project_folder(q)
    by_id = {s["id"]: s for s in src["scenes"]}
    def mark(sid: str | None, info: dict[str, Any] | None) -> None:
        """Ergebnis ohne Zuschnitt festhalten (übersprungen, Fehler) bzw. mit sid=None das Ende aller Zuschnitte, damit
        MCP und Oberfläche „noch nicht dran“ von „übersprungen“ unterscheiden."""
        with _lock:
            try:
                q2 = load(pid)
            except NotFound:
                return
            if sid is None:
                q2.setdefault("reformat_of", {})["crops_done"] = True
            else:
                sc = next((x for x in q2["scenes"] if x["id"] == sid), None)
                if sc is None:
                    return
                sc.setdefault("params", {})["reframe"] = info
            q2["updated_at"] = time.time()
            _save(q2)

    for s in q["scenes"]:
        if s.get("lane") != "video" or s["id"] not in by_id:
            continue
        try:
            source = await asyncio.to_thread(_reframe_source, src, by_id[s["id"]], folder)
            if source is None:
                mark(s["id"], {"skipped": True})  # nichts Abgenommenes: bleibt ohne Startbild
                continue
            title = s.get("title") or ""
            strip, win = await asyncio.to_thread(_reframe_strip, source, width, height, folder, title)
            end = await asyncio.to_thread(_reframe_end, (by_id[s["id"]].get("params") or {}).get("end_image_asset_id"), width,
                                          height, folder, title, win.get("center"))
            await _reframe_apply(pid, s["id"], source, strip, win, sharpen, end)
        except (StudioError, NotFound, OSError, ValueError, subprocess.SubprocessError) as e:
            mark(s["id"], {"error": str(e)[:300]})
    mark(None, None)


async def reframe_scene(pid: str, sid: str, center: float | None = None, sharpen: bool = True) -> dict[str, Any]:
    """Ausschnitt einer Szene aus „Fassung in anderem Format“ neu setzen: center 0–1 entlang der Schiebeachse
    (0 = links bzw. oben), None = automatisch; danach wie beim Anlegen geschärft und eingesetzt."""
    q = load(pid)
    s = _find(q["scenes"], sid, t("Szene", "scene"))
    info = (s.get("params") or {}).get("reframe") or {}
    source = info.get("source")
    if not source:
        raise StudioError(t("Diese Szene stammt nicht aus „Fassung in anderem Format“.",
                            'This scene does not come from "Version in another format".'))
    width, height = int(q["settings"]["width"]), int(q["settings"]["height"])
    folder, title = project_folder(q), s.get("title") or ""
    strip, win = await asyncio.to_thread(_reframe_strip, source, width, height, folder, title, center)
    end = await asyncio.to_thread(_reframe_end, (info.get("end") or {}).get("source"), width, height, folder, title, win.get("center"))
    return await _reframe_apply(pid, sid, source, strip, win, sharpen, end)


# --------------------------------------------------------------------------------------- Für die API

_derive_failed: set[tuple[str, str]] = set()


def _derived(what: str, s: dict[str, Any], make: Callable[[], Any]) -> Any:
    """Eine abgeleitete Angabe einer Szene. Scheitert sie an einem unerwarteten Wert, fehlt nur sie (seit 1.9.16): Vorher
    antwortete die ganze Projektansicht mit einem Fehler, und das Projekt ließ sich nicht mehr öffnen."""
    try:
        return make()
    except Exception:  # noqa: BLE001 - jede Ursache, ins Protokoll einmal je Szene
        if (what, s["id"]) not in _derive_failed:
            _derive_failed.add((what, s["id"]))
            log.exception("Studio: „%s“ von Szene %s nicht ermittelt", what, s["id"])
        return None


@memo.scope
def view(p: dict[str, Any]) -> dict[str, Any]:
    """Projekt plus abgeleitete Angaben für Oberfläche und MCP."""
    out = copy.deepcopy(p)
    _resolve_chain_markers(out)  # Anschluss aus Markern anzeigen (chain_marker), ohne ihn zu speichern
    vram = _vram_gb()
    for s in out["scenes"]:
        s["status"] = scene_status(s)
        s["hints"] = _derived("hints", s, lambda: _hint_texts(out, s, vram)) or []
        for key, make in (
                ("stale", lambda: scene_stale(out, s)),  # veraltete Anschluss-Szene (seit 0.5.42)
                ("seam", lambda: scene_seam(out, s)),  # Übergang springt (seit 1.6.0)
                ("carry_from", lambda: scene_carry(out, s)),  # wessen Ende der Take fortsetzt (seit 0.5.42)
                ("face", lambda: scene_face(out, s)),  # Foto der Person, Take schon nachgerechnet (seit 28.11.2026)
                ("finalize", lambda: scene_finalize(s)),  # MiniMax-Take aus „Bestes Bild“ (seit 1.9.15)
                ("render", lambda: scene_render(out, s)), ("final", lambda: scene_final(out, s))):  # seit 1.9.16
            value = _derived(key, s, make)
            if value:
                s[key] = value
        # Kein abgeleitetes „upscale“ mehr (seit 7.12.2026, Nutzer: „hochskalieren keine gute lösung“): die
        # Empfehlung vom 30.11. ist zurückgenommen; POST …/upscale bleibt als Werkzeug (prüft scene_upscale selbst).
    for c in out.get("characters") or []:  # Angaben und Beschreibung als ein Text (seit 1.10.1), für „Prompt ausbauen“
        c["looks"] = _derived("looks", c, lambda: card_facts.looks(c)) or ""
    # Szenen, die „⇧ Final“ für das ganze Projekt jetzt rechnet (seit 1.10.0), Vorlagen vor ihren Anschlüssen
    out["finals"] = _derived("finals", p, lambda: list(_finals(out))) or []
    faces = {s["face"]["photo"] for s in out["scenes"] if (s.get("face") or {}).get("photo")}
    out["tps"] = TICKS_PER_SECOND
    out["edit_duration"] = edit_duration(p)
    out["composition_duration"] = composition_duration(p)
    out["history"] = history(p["id"])
    # Adresse und Art aller verwendeten Assets: Vorschaubilder und Abspielen in der Oberfläche; dazu die Aufnahmen, aus
    # denen Figuren ihre Stimme nehmen (Auswahl „Aufnahme“ in den Figuren), und die Start- und Endbilder der Szenen
    # (Feld „Startbild“ in den Eigenschaften, seit 0.5.27)
    used = ({a for s in p["scenes"] for a in s["takes"]} | {c["asset_id"] for c in p["clips"]} | _source_assets(p)
            | faces  # Fotos für „Gesicht nachrechnen“ (Vorschau im Feld „Originalfoto“)
            | {a for s in p["scenes"] for a in (s.get("start_run") or {}).get("variants") or []}
            # eigene Aufnahmen im Projektordner (seit 1.10.0): stehen in „aus einer Aufnahme“, auch wenn sie gerade niemand nimmt
            | ({a.id for a in db.list_assets(kind="upload", media="audio", folder=p["folder"], limit=60)} if p.get("folder") else set()))
    assets = {}
    for asset_id in used:
        asset = db.get_asset(asset_id)
        # Auch die Datei muss da sein (seit 1.9.16): im Explorer gelöscht, stand sie hier noch, und die Oberfläche zeigte
        # „Startbild gewählt“ und „im Schnitt“ über leeren Kacheln
        if asset is not None and (config.ASSET_DIR / asset.filename).exists():
            assets[asset_id] = {"url": asset.url, "kind": p.get("media", {}).get(asset_id, {}).get("kind", asset.kind),
                                # Ton: der ganze Satz bzw. Prompt, er steht groß über dem Abspieler (TakeViewer)
                                "prompt": asset.prompt[:1000 if asset.kind == "audio" else 120]}
            if (asset.meta or {}).get("preview"):
                assets[asset_id]["preview"] = db.file_url(asset.meta["preview"])
            if (asset.meta or {}).get("original_name"):  # hochgeladene Dateien (Song im Musikvideo, seit 1.9.3)
                assets[asset_id]["name"] = str(asset.meta["original_name"])[:120]
            if (asset.meta or {}).get("recorded"):  # im Rekorder gesprochen (seit 1.10.1): vorgelesener Text und Sprache
                assets[asset_id]["recorded"] = {**asset.meta["recorded"], "at": asset.created_at}
            if (asset.meta or {}).get("voice_id"):  # Kopie einer Stimme aus „Meine Stimmen“ (seit 1.11.0)
                assets[asset_id]["voice_id"] = asset.meta["voice_id"]
            # für die Suchbereiche beim Druck wiederherstellen (seit 3.12.2026): Größe und Bildrate des Videos, bei
            # einem wiederhergestellten Take Herkunft, Stand je Einstellung, Suchbereiche und die Verfolgung. Hochgeladene
            # Videos haben das nicht in meta: dann aus der Messung des Projekts (media, Dauer in Ticks); ohne Bildrate
            # rechnete die Oberfläche mit 24 fps und lag bei einer Bildschirmaufnahme mit 30 fps ein Viertel daneben
            m = asset.meta or {}
            med = (p.get("media") or {}).get(asset_id) or {}
            fps = m.get("fps") or med.get("fps")
            if isinstance(fps, (list, tuple)) and len(fps) == 2 and fps[1]:
                fps = fps[0] / fps[1]
            if isinstance(fps, (int, float)) and fps > 0:
                assets[asset_id]["fps"] = float(fps)
            if isinstance(m.get("seed"), (int, float)) and not isinstance(m.get("seed"), bool):
                assets[asset_id]["seed"] = m["seed"]
            if lead := clip_info.lead_in(asset):  # Vergleichsfenster (seit 1.9.15): Takes beginnen beim gleichen Moment
                assets[asset_id]["lead_in_s"] = lead
            w_, h_ = (m.get("width"), m.get("height")) if m.get("width") and m.get("height") else (med.get("width"),
                                                                                                    med.get("height"))
            if w_ and h_:
                assets[asset_id]["width"], assets[asset_id]["height"] = int(w_), int(h_)
            if isinstance(m.get("duration_s"), (int, float)):
                assets[asset_id]["duration_s"] = float(m["duration_s"])
            elif isinstance(med.get("duration"), (int, float)) and med["duration"] > 0:
                assets[asset_id]["duration_s"] = med["duration"] / TICKS_PER_SECOND
            chk = take_check_view(asset)  # Prüfschritt (seit 1.9.0)
            if chk:
                assets[asset_id]["check"] = chk
            made = _derived("made", {"id": asset_id}, lambda: clip_info.info(asset))  # Klammer neben dem Clip-Namen (seit 1.10.1)
            if made:
                assets[asset_id]["made"] = made
            tr = m.get("text_restore")
            if isinstance(tr, dict):
                assets[asset_id]["print"] = {
                    "source": m.get("source_asset_id"), "shots": tr.get("shot_list") or [],
                    "boxes": tr.get("search_boxes") or {}, "restored": tr.get("restored"),
                    "track": db.file_url(m["print_track"]) if m.get("print_track") else None}
    out["assets"] = assets
    for c in out["clips"]:
        c["missing"] = c["asset_id"] not in assets  # Datei gelöscht: Clip rot, Export nennt ihn
    return out


def _take_checks(s: dict[str, Any]) -> dict[str, list[str]]:
    """Hinweise des Prüfschritts je Take einer Videoszene (Codes wie take_flags) für die MCP-Zusammenfassung."""
    if s.get("lane") not in ("video", "voice"):
        return {}
    out = {}
    for asset_id in s.get("takes") or []:
        view = take_check_view(db.get_asset(asset_id))
        if view and view["flags"]:
            out[asset_id] = [x["code"] for x in view["flags"]]
    return out


@memo.scope
def summary(p: dict[str, Any]) -> dict[str, Any]:
    """Kompakt für MCP: Zeiten in Sekunden, ohne Medien-Cache."""
    p = copy.deepcopy(p)
    _resolve_chain_markers(p)
    vram = _vram_gb()
    return {
        "id": p["id"], "name": p["name"], "settings": p["settings"],
        "folder": str(config.ASSET_DIR / p["folder"]) if p.get("folder") else None,
        "scenes": [{"id": s["id"], "lane": s["lane"], "start_s": round(seconds(s["start"]), 3),
                    "duration_s": round(seconds(s["duration"]), 3), "title": s["title"], "prompt": s["prompt"],
                    "kind": s["kind"], "model_id": s.get("model_id"), "chain_from": s.get("chain_from"),
                    "status": scene_status(s), "waiting_for": s.get("waiting_for"), "take": s.get("take"),
                    "takes": len(s["takes"]), "error": s.get("error"),
                    # Figuren (seit 0.5.24): wer zu sehen ist, wer spricht, welcher Satz der Ton eines Videos ist
                    **{k: (s.get("params") or {})[k] for k in ("characters", "character", "audio_from")
                       if (s.get("params") or {}).get(k)},
                    # Hinweise wie in der Oberfläche (seit 0.5.30): zu lang für die Karte, Figur ohne Startbild …
                    **({"hints": h} if (h := _derived("hints", s, lambda: _hint_texts(p, s, vram))) else {}),
                    # Veraltete Anschluss-Szene (seit 0.5.42): beginnt noch mit dem alten Ende ihrer Vorlage; carry_from:
                    # Szene, deren Ende der Take fortsetzt
                    **({"stale": st} if (st := _derived("stale", s, lambda: scene_stale(p, s))) else {}),
                    # Übergang springt sichtbar (seit 1.6.0, check_seam)
                    **({"seam": sm} if (sm := _derived("seam", s, lambda: scene_seam(p, s))) else {}),
                    # Prüfschritt (seit 1.9.0): Hinweise je Take, nur wo es welche gibt
                    **({"take_checks": tc} if (tc := _take_checks(s)) else {}),
                    # Größe und Qualität des nächsten Laufs; final: der Take ist ein Entwurf, generate mit final rechnet
                    # ihn fertig (seit 1.9.16)
                    **({"render": rd} if (rd := _derived("render", s, lambda: scene_render(p, s))) else {}),
                    **({"final": fn} if (fn := _derived("final", s, lambda: scene_final(p, s))) else {}),
                    **({"carry_from": cf} if (cf := _derived("carry_from", s, lambda: scene_carry(p, s))) else {})}
                   for s in p["scenes"]],
        "characters": _characters_summary(p),
        "markers": [{"id": m["id"], "at_s": round(seconds(m["at"]), 3), "kind": m["kind"], "name": m["name"],
                     "comment": m["comment"], "params": m["params"], "done": m["done"]} for m in p["markers"]],
        "tracks": [{"id": tr["id"], "kind": tr["kind"], **{k: True for k in ("hidden", "muted") if tr.get(k)},
                    **({"lane": tr["lane"], "name": t("Stimme", "Voice")} if tr.get("lane") == "voice" else {})}
                   for tr in p["tracks"]],
        "clips": [{"id": c["id"], "track": c["track"], "start_s": round(seconds(c["start"]), 3),
                   "end_s": round(seconds(clip_end(c)), 3), "asset_id": c["asset_id"], "scene_id": c.get("scene_id"),
                   **({"speed": clip_speed(c)} if clip_speed(c) != 1.0 else {}),
                   **({"scale": c["scale"]} if c.get("scale") not in (None, 1.0) else {}),
                   **({"anchor": c["anchor"]} if c.get("anchor") and c["anchor"] != [0.5, 0.5] else {}),
                   **({"scale_keys": [{"at_s": round(seconds(k["at"]), 3), "value": k["value"]}
                                      for k in c["scale_keys"]]} if c.get("scale_keys") else {}),
                   "transition": c.get("transition") and {"kind": c["transition"]["kind"],
                                                          "seconds": round(seconds(c["transition"]["duration"]), 3)}}
                  for c in p["clips"]],
        "duration_s": round(seconds(edit_duration(p)), 3),
    }


def estimate_scenes(pid: str, scene_ids: list[str] | None, comfy_up: bool, final: bool = False) -> dict[str, dict[str, Any]]:
    """Geschätzte Rechenzeit je Szene (seit 0.5.42, Konzept „NVAI im Fluss“: „Ein Knopf sagt den nächsten Schritt, er
    nennt Aktion und Zeit“). Gebaut aus derselben Anfrage wie beim Erzeugen (`_job_request`), nur gelesen. Ohne
    `scene_ids` alle Szenen ohne Take. Szenen, deren Anfrage noch nicht geht (kein Prompt, Vorlage fehlt), bekommen
    `error` statt einer Zeit. final (seit 1.9.16) = die Entwürfe darunter fertig gerechnet (generate mit final)."""
    from . import estimate  # erst hier: estimate liest registry und hardware, studio wird früh importiert

    p = load(pid)
    _resolve_chain_markers(p)
    finals = _finals(p, scene_ids) if final else {}
    if final:
        wanted = [s for s in p["scenes"] if s["id"] in finals]
    else:
        wanted = [s for s in p["scenes"] if (s["id"] in scene_ids if scene_ids else not s.get("take"))]
    out: dict[str, dict[str, Any]] = {}
    for s in wanted:
        try:
            kind, params = _scene_request(p, s, finals.get(s["id"]), dry=True)
        except Exception as exc:  # noqa: BLE001 - je Szene, die anderen bekommen ihre Zeit
            out[s["id"]] = {"seconds": None, "source": "unknown", "runs": 0, "cold": {}, "error": error_text(exc)}
            continue
        out[s["id"]] = {**estimate.one(kind, params, comfy_up), "kind": kind}
    return out


# ------------------------------------------------------------------------------------------- Prüfen und reparieren
# Projekt prüfen (Nutzer 6.12.2026: „ich habe windows project in mac importiert, dort kann ich die szenen nicht neu
# berechnen, weil er das model nicht ändern lässt. import sollte auch fehler abgreifen und vorschlagen zu reparieren wenn
# was defekt ist.“): was auf diesem Rechner nicht rechnet oder ins Leere zeigt, etwa ein Projekt aus NVAI-open für Mac
# (Modelle wie ltxv-2b-0.9.8-distilled, z-image-turbo-q4, qwen3-tts-mlx). Gleiche Form wie StudioRepair.swift auf dem
# Mac; der Import liefert den Bericht gleich mit, GET …/check jederzeit, project.repair wendet an (ein Schritt, Rückgängig).

# Einstellungen, die zu einem bestimmten Modell gehören: Fällt das Modell weg, fallen sie mit (das Format folgt dann dem
# Projekt)
VIDEO_TUNING = ("steps", "cfg", "sampler", "scheduler", "shift", "int8_attention", "sparse_attention", "step_cache", "own_kernels", "turbo",
                "fast_decode", "quality", "width", "height", "fps", "frames")
IMAGE_TUNING = ("steps", "cfg", "sampler", "scheduler", "shift", "int8_attention", "width", "height", "hires",
                "upsample_prompt", "own_kernels")
AUDIO_TUNING = ("steps", "cfg")
# Modelle von NVAI-open für Mac, für lesbare Meldungen (die IDs gibt es hier nicht)
_MAC_NAMES = (("ltxv-2b", "LTX-Video 2B"), ("ltxv-13b", "LTX-Video 13B"), ("ltx-2.5-distilled-q8", "LTX-2.5 (MLX)"),
              ("ltx-2.3-distilled", "LTX-2.3 (MLX)"), ("flux2-klein-4b", "FLUX.2 Klein 4B"),
              ("z-image-turbo-q4", "Z-Image Turbo"), ("coreml-", "Stable Diffusion (Core ML)"),
              ("qwen3-tts-mlx", "Qwen3-TTS (MLX)"), ("stable-audio-3-medium-mlx", "Stable Audio 3 (MLX)"))


def _foreign_name(model_id: str) -> str:
    name = next((n for prefix, n in _MAC_NAMES if model_id.startswith(prefix)), "")
    return f"{name} ({model_id})" if name else model_id


def _asset_ok(asset_id: Any) -> bool:
    """Gibt es das Asset samt Datei?"""
    if not isinstance(asset_id, str) or not asset_id:
        return False
    a = db.get_asset(asset_id)
    return a is not None and (config.ASSET_DIR / a.filename).exists()


def _check_title(p: dict[str, Any], s: dict[str, Any]) -> str:
    same = [x for x in p.get("scenes") or [] if x.get("lane") == s.get("lane")]
    num = next((i + 1 for i, x in enumerate(same) if x["id"] == s["id"]), 1)
    lane = s.get("lane")
    if lane == "video":
        head = t(f"Standbild {num}", f"Still {num}") if s.get("kind") == "image" else t(f"Szene {num}", f"Scene {num}")
    elif lane == "voice":
        head = t(f"Stimme {num}", f"Voice {num}")
    elif lane == "music":
        head = t(f"Musik {num}", f"Music {num}")
    else:
        head = t(f"Klang {num}", f"Sound {num}")
    name = s.get("title") or _brief(s.get("prompt"))
    return f"{head} · {name}" if name else head


def _check_kind(s: dict[str, Any]) -> str:
    if s.get("lane") == "video":
        return "image" if s.get("kind") == "image" else "video"
    return "speech" if s.get("lane") == "voice" else "audio"


def _active_name(kind: str) -> str:
    entry = registry.get_entry(registry.get_active_model(kind) or "")
    return registry.localized(entry)["name"] if entry else t("das aktive Modell", "the active model")


def _issues(p: dict[str, Any]) -> list[dict[str, Any]]:
    """Alle Befunde mit der Reparatur (_action); check() gibt sie ohne _action heraus."""
    out: list[dict[str, Any]] = []
    # Aussehen des Projekts (seit 1.9.15): unbekannte LoRAs übergehen die Szenen still, deshalb hier nennen
    unknown = [str(lo.get("model_id")) for lo in p["settings"].get("loras") or []
               if registry.get_entry(str(lo.get("model_id") or "")) is None]
    if unknown:
        out.append({"id": f"{p['id']}:loras", "scope": "project", "target": p["id"], "title": p["name"],
                    "problem": t(f"LoRA des Projekts gibt es auf diesem Rechner nicht: {', '.join(unknown)}.",
                                 f"A LoRA of the project does not exist on this computer: {', '.join(unknown)}."),
                    "fix": t("Aus dem Projekt nehmen.", "Remove it from the project."), "can_fix": True,
                    "_action": {"type": "project_loras", "ids": unknown}})
    for s in p.get("scenes") or []:
        params = dict(s.get("params") or {})
        title = _check_title(p, s)

        def add(key: str, problem: str, fix: str, action: dict[str, Any] | None, s: dict[str, Any] = s,
                title: str = title) -> None:
            out.append({"id": f"{s['id']}:{key}", "scope": "scene", "target": s["id"], "title": title,
                        "problem": problem, "fix": fix, "can_fix": action is not None, "_action": action})

        kind = _check_kind(s)
        mid = s.get("model_id")
        if mid and registry.get_entry(str(mid)) is None:
            tuning = VIDEO_TUNING if kind == "video" else IMAGE_TUNING if kind == "image" else AUDIO_TUNING
            keys = [k for k in tuning if k in params]
            old = (t(f"; was zum alten Modell gehörte ({', '.join(keys)}), fällt weg",
                     f"; what belonged to the old model ({', '.join(keys)}) is dropped") if keys else "")
            label = {"video": t("Das Videomodell", "The video model"), "image": t("Das Bildmodell", "The image model"),
                     "speech": t("Das Sprachmodell", "The speech model"), "audio": t("Das Tonmodell", "The sound model")}[kind]
            add("model", t(f"{label} {_foreign_name(str(mid))} gibt es auf diesem Rechner nicht.",
                           f"{label} {_foreign_name(str(mid))} does not exist on this computer."),
                t(f"Mit dem aktiven Modell rechnen ({_active_name(kind)}){old}.",
                  f"Use the active model ({_active_name(kind)}){old}."),
                {"type": "model", "scene": s["id"], "keys": keys})
            for k in keys:
                params.pop(k, None)
        for key in SCENE_ASSETS:
            aid = params.get(key)
            if isinstance(aid, str) and aid and not _asset_ok(aid):
                add(f"ref:{key}", t(f"{jobs.input_name(key)} fehlt, die Datei wurde gelöscht oder verschoben ({aid}).",
                                    f"{jobs.input_name(key)} is missing, its file was deleted or moved ({aid})."),
                    t("Verweis entfernen; die Szene rechnet dann aus Text.",
                      "Remove the reference; the scene then computes from text.") if key == "image_asset_id"
                    else t("Verweis entfernen.", "Remove the reference."),
                    {"type": "ref", "scene": s["id"], "key": key, "asset": aid})
                params.pop(key, None)
        for aid in [a for a in params.get("reference_asset_ids") or [] if isinstance(a, str)]:
            if not _asset_ok(aid):
                add(f"ref:reference_asset_ids:{aid}", t(f"Referenzbild fehlt ({aid}).", f"Reference image is missing ({aid})."),
                    t("Aus den Referenzen nehmen.", "Remove it from the references."),
                    {"type": "ref", "scene": s["id"], "key": "reference_asset_ids", "asset": aid})
        unknown = [str(lo.get("model_id")) for lo in params.get("loras") or []
                   if isinstance(lo, dict) and registry.get_entry(str(lo.get("model_id") or "")) is None]
        if unknown:
            add("loras", t(f"LoRA gibt es auf diesem Rechner nicht: {', '.join(unknown)}.",
                           f"LoRA does not exist on this computer: {', '.join(unknown)}."),
                t("Aus der Szene nehmen.", "Remove it from the scene."), {"type": "loras", "scene": s["id"], "ids": unknown})
        gone = [a for a in s.get("takes") or [] if not _asset_ok(a)]
        take_gone = bool(s.get("take")) and not _asset_ok(s.get("take"))
        if gone or take_gone:
            n = max(len(gone), 1 if take_gone else 0)
            add("takes", t(f"{n} Take(s) fehlen in der Ablage.", f"{n} take(s) are missing from the library."),
                t("Aus der Liste nehmen; als Take gilt der letzte vorhandene.",
                  "Remove them from the list; the last existing one becomes the take."), {"type": "takes", "scene": s["id"]})
    for c in p.get("clips") or []:
        aid = c.get("asset_id")
        if aid and not _asset_ok(aid):
            out.append({"id": f"{c['id']}:media", "scope": "clip", "target": c["id"],
                        "title": t(f"Clip auf {c.get('track')}", f"Clip on {c.get('track')}"),
                        "problem": t(f"Das Material fehlt ({aid}).", f"Its media is missing ({aid})."),
                        "fix": t("Clip entfernen.", "Remove the clip."), "can_fix": True,
                        "_action": {"type": "clip", "clip": c["id"]}})
    return out


def check(p: dict[str, Any]) -> list[dict[str, Any]]:
    """Was in diesem Projekt auf diesem Rechner nicht rechnet oder ins Leere zeigt: je Befund id, scope (scene|clip|project),
    target, title, problem, fix und can_fix. project.repair wendet die gewählten an."""
    return [{k: v for k, v in i.items() if k != "_action"} for i in _issues(p)]


@command("project.repair", "Prüfbericht anwenden (GET /api/studio/projects/{id}/check): fremde Modelle aufs aktive "
         "dieses Rechners, deren Einstellungen und Verweise ins Leere entfernen, fehlende Takes und Clips ohne Material "
         "aufräumen. ids [ids aus dem Bericht], ohne Angabe alle behebbaren. Antwort: fixed, left (übrige Befunde)")
def _repair(p: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    wanted = set(a["ids"]) if isinstance(a.get("ids"), list) else None
    todo = [i for i in _issues(p) if i["can_fix"] and (wanted is None or i["id"] in wanted)]
    scenes = {s["id"]: s for s in p.get("scenes") or []}
    drop: set[str] = set()
    for i in todo:
        act = i["_action"]
        s = scenes.get(act.get("scene", ""))
        params = s.setdefault("params", {}) if s is not None else {}
        if act["type"] == "model" and s is not None:
            s["model_id"] = None
            for k in act["keys"]:
                params.pop(k, None)
        elif act["type"] == "ref" and s is not None:
            if act["key"] == "reference_asset_ids":
                left = [x for x in params.get("reference_asset_ids") or [] if x != act["asset"]]
                if left:
                    params["reference_asset_ids"] = left
                else:
                    params.pop("reference_asset_ids", None)
            else:
                params.pop(act["key"], None)
        elif act["type"] == "project_loras":
            p["settings"]["loras"] = [lo for lo in p["settings"].get("loras") or []
                                      if str(lo.get("model_id")) not in act["ids"]]
        elif act["type"] == "loras" and s is not None:
            left = [lo for lo in params.get("loras") or []
                    if not (isinstance(lo, dict) and str(lo.get("model_id")) in act["ids"])]
            if left:
                params["loras"] = left
            else:
                params.pop("loras", None)
        elif act["type"] == "takes" and s is not None:
            left = [x for x in s.get("takes") or [] if _asset_ok(x)]
            s["takes"] = left
            if s.get("take") and not _asset_ok(s["take"]):
                s["take"] = left[-1] if left else None
        elif act["type"] == "clip":
            drop.add(act["clip"])
    if drop:
        p["clips"] = [c for c in p.get("clips") or [] if c["id"] not in drop]
    return {"fixed": len(todo), "left": check(p)}
