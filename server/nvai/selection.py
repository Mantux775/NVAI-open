"""Auswahlrunden: Kandidaten (Bilder, Videos, Ton) zum Anklicken für den Nutzer (seit 1.9.11).

Nutzer 26.11.2026: „lasse mich vor jedem video generieren die bilder anschauen und wählen, am besten eine html öfnen bei
der ich es anklicken kann. deine entscheidungen waren oft daneben“; 18.12.2026: „baue die bilder auswahl für MCP ein,
wie wir es machen in: http://127.0.0.1:8131/“. Bisher baute Claude dafür jedes Mal eine eigene Seite im Scratchpad.
Jetzt legt ein Agent eine Runde an (MCP `ask_user_choice`, REST POST /api/selection), die Oberfläche zeigt sie als
Fenster mit Lupe, großer Ansicht, Anmerkung und „Keins passt“, und der Agent liest die Antwort (`choice_result`).
Gruppen mit `scene_id` und `apply` tragen die Wahl gleich im Studio ein: „start_image“ als Startbild der Szene,
„take“ als gewählten Take.

Ablage: <Daten>/selection/<id>.json, eine Datei je Runde.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

from . import clip_info, config, db
from .i18n import t

DIR = config.DATA_DIR / "selection"
APPLY = ("start_image", "take")
MAX_GROUPS = 40
MAX_CANDIDATES = 24
_lock = threading.Lock()
_IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
_VIDEO = {".mp4", ".webm", ".mov", ".mkv"}
_AUDIO = {".wav", ".mp3", ".flac", ".ogg", ".m4a"}


class SelectionError(ValueError):
    pass


def _path(rid: str) -> Path:
    if not rid.startswith("sel_") or not rid[4:].isalnum():
        raise SelectionError(t(f"Unbekannte Auswahlrunde: {rid}", f"Unknown selection round: {rid}"))
    return DIR / f"{rid}.json"


def _media(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    return "image" if suffix in _IMAGE else "video" if suffix in _VIDEO else "audio" if suffix in _AUDIO else "other"


def _item(raw: Any, where: str) -> dict[str, Any]:
    """Ein Kandidat oder Vergleichsbild: {"asset_id", "label"?, "note"?} oder nur die Asset-ID als Text."""
    if isinstance(raw, str):
        raw = {"asset_id": raw}
    if not isinstance(raw, dict) or not str(raw.get("asset_id") or "").strip():
        raise SelectionError(t(f"{where}: asset_id fehlt", f"{where}: asset_id missing"))
    aid = str(raw["asset_id"]).strip()
    asset = db.get_asset(aid)
    if asset is None:
        raise SelectionError(t(f"{where}: Asset nicht gefunden: {aid}", f"{where}: asset not found: {aid}"))
    return {"asset_id": aid, "label": str(raw.get("label") or "")[:200], "note": str(raw.get("note") or "")[:400]}


def create(spec: dict[str, Any]) -> dict[str, Any]:
    """Neue Runde aus {"title", "intro"?, "project_id"?, "groups": [{"id"?, "title", "text"?, "candidates": [...],
    "compare"?: [...], "scene_id"?, "apply"?: "start_image"|"take", "multi"?: bool}]}. Kurzform für eine einzige
    Entscheidung (seit 1.9.15): "groups" ist einfach die Liste der Kandidaten."""
    groups_in = spec.get("groups")
    if isinstance(groups_in, list) and groups_in and all(
            isinstance(g, str) or (isinstance(g, dict) and g.get("asset_id") and "candidates" not in g) for g in groups_in):
        groups_in = [{"title": str(spec.get("title") or t("Auswahl", "Choice")), "candidates": groups_in}]
    if not isinstance(groups_in, list) or not groups_in:
        raise SelectionError(t("Mindestens eine Gruppe mit Kandidaten angeben.", "Give at least one group with candidates."))
    if len(groups_in) > MAX_GROUPS:
        raise SelectionError(t(f"Höchstens {MAX_GROUPS} Gruppen je Runde.", f"At most {MAX_GROUPS} groups per round."))
    project_id = str(spec.get("project_id") or "") or None
    groups: list[dict[str, Any]] = []
    seen: set[str] = set()
    for i, g in enumerate(groups_in):
        if not isinstance(g, dict):
            raise SelectionError(t(f"Gruppe {i + 1} ist kein Objekt.", f"Group {i + 1} is not an object."))
        gid = str(g.get("id") or f"g{i + 1}")[:40]
        if gid in seen:
            raise SelectionError(t(f"Gruppen-ID doppelt: {gid}", f"Duplicate group id: {gid}"))
        seen.add(gid)
        cands = g.get("candidates")
        if not isinstance(cands, list) or not cands:
            raise SelectionError(t(f"Gruppe {gid}: keine Kandidaten", f"Group {gid}: no candidates"))
        if len(cands) > MAX_CANDIDATES:
            raise SelectionError(t(f"Gruppe {gid}: höchstens {MAX_CANDIDATES} Kandidaten",
                                   f"Group {gid}: at most {MAX_CANDIDATES} candidates"))
        apply = g.get("apply") or None
        if apply is not None and apply not in APPLY:
            raise SelectionError(t(f"Gruppe {gid}: apply ist start_image oder take", f"Group {gid}: apply is start_image or take"))
        scene_id = str(g.get("scene_id") or "") or None
        if apply and not (scene_id and project_id):
            raise SelectionError(t(f"Gruppe {gid}: apply braucht project_id und scene_id",
                                   f"Group {gid}: apply needs project_id and scene_id"))
        groups.append({"id": gid, "title": str(g.get("title") or gid)[:200], "text": str(g.get("text") or "")[:1000],
                       "candidates": [_item(c, f"{gid}/{k + 1}") for k, c in enumerate(cands)],
                       "compare": [_item(c, f"{gid}/compare {k + 1}") for k, c in enumerate(g.get("compare") or [])][:6],
                       "scene_id": scene_id, "apply": apply, "multi": bool(g.get("multi"))})
    if project_id:
        from . import studio  # erst hier: studio zieht viel nach
        try:
            p = studio.load(project_id)
        except Exception as exc:  # noqa: BLE001 - die Meldung des Studios reicht
            raise SelectionError(str(exc)) from exc
        ids = {s["id"] for s in p["scenes"]}
        for g in groups:
            if g["scene_id"] and g["scene_id"] not in ids:
                raise SelectionError(t(f"Gruppe {g['id']}: Szene {g['scene_id']} gibt es im Projekt nicht",
                                       f"Group {g['id']}: scene {g['scene_id']} is not in the project"))
    rnd = {"id": db.new_id("sel"), "title": str(spec.get("title") or t("Auswahl", "Choice"))[:200],
           "intro": str(spec.get("intro") or "")[:2000], "project_id": project_id, "groups": groups,
           "status": "open", "created_at": time.time(), "answer": None, "applied": {}}
    DIR.mkdir(parents=True, exist_ok=True)
    with _lock:
        _path(rnd["id"]).write_text(json.dumps(rnd, ensure_ascii=False, indent=1), encoding="utf-8")
    return rnd


def load(rid: str) -> dict[str, Any]:
    path = _path(rid)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SelectionError(t(f"Unbekannte Auswahlrunde: {rid}", f"Unknown selection round: {rid}")) from None


def _save(rnd: dict[str, Any]) -> None:
    with _lock:
        _path(rnd["id"]).write_text(json.dumps(rnd, ensure_ascii=False, indent=1), encoding="utf-8")


def view(rnd: dict[str, Any]) -> dict[str, Any]:
    """Für die Oberfläche: je Kandidat Adresse, Vorschaubild, Dateiname und Art (image, video, audio)."""
    def item(c: dict[str, Any]) -> dict[str, Any]:
        a = db.get_asset(c["asset_id"])
        if a is None:
            return {**c, "missing": True}
        return {**c, "url": a.url, "thumb_url": a.thumb_url, "filename": Path(a.filename).name,
                "media": _media(a.filename), "width": (a.meta or {}).get("width"),
                "height": (a.meta or {}).get("height"),
                # erzeugte Videos und Uploads nennen ihre Länge duration_s, Töne seconds (bis 1.9.15 stand hier nie eine)
                "duration": next(((a.meta or {}).get(k) for k in ("duration_s", "seconds", "duration") if (a.meta or {}).get(k)), None),
                "lead_in_s": clip_info.lead_in(a) or None, "fps": (a.meta or {}).get("fps")}
    return {**rnd, "groups": [{**g, "candidates": [item(c) for c in g["candidates"]],
                               "compare": [item(c) for c in g.get("compare") or []]} for g in rnd["groups"]]}


def brief(rnd: dict[str, Any]) -> dict[str, Any]:
    return {"id": rnd["id"], "title": rnd["title"], "status": rnd["status"], "created_at": rnd["created_at"],
            "groups": len(rnd["groups"]), "project_id": rnd.get("project_id")}


def list_rounds(status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    if not DIR.is_dir():
        return []
    out = []
    for path in DIR.glob("sel_*.json"):
        try:
            rnd = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if status is None or rnd.get("status") == status:
            out.append(brief(rnd))
    out.sort(key=lambda r: r["created_at"], reverse=True)
    return out[:limit]


def answer(rid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Antwort aus der Oberfläche: {"picks": {gruppe: asset_id | [asset_ids]}, "notes": {gruppe: text},
    "redo": [gruppen]}. Jede Gruppe braucht eine Wahl oder „Keins passt“. Trägt die Wahl mit apply im Studio ein."""
    rnd = load(rid)
    if rnd["status"] != "open":
        raise SelectionError(t("Diese Auswahl ist schon abgeschickt.", "This choice was already sent."))
    picks_in = body.get("picks") or {}
    redo = [str(g) for g in body.get("redo") or []]
    notes = {str(k): str(v)[:2000] for k, v in (body.get("notes") or {}).items() if str(v).strip()}
    picks: dict[str, list[str]] = {}
    for g in rnd["groups"]:
        raw = picks_in.get(g["id"])
        chosen = [raw] if isinstance(raw, str) else [str(x) for x in raw or []]
        allowed = {c["asset_id"] for c in g["candidates"]}
        chosen = [x for x in chosen if x in allowed]
        if not g["multi"]:
            chosen = chosen[:1]
        if chosen:
            picks[g["id"]] = chosen
        elif g["id"] not in redo:
            raise SelectionError(t(f"„{g['title']}“: bitte ein Bild wählen oder „Keins passt“ ankreuzen.",
                                   f"“{g['title']}”: please pick one or tick “None fits”."))
    rnd["answer"] = {"picks": picks, "notes": notes, "redo": [g for g in redo if g not in picks], "at": time.time()}
    rnd["status"] = "answered"
    rnd["applied"] = _apply(rnd)
    _save(rnd)
    return rnd


def _apply(rnd: dict[str, Any]) -> dict[str, Any]:
    """Wahl mit apply ins Studio-Projekt: Startbild (params.image_asset_id) bzw. gewählter Take, als ein Schritt."""
    pid = rnd.get("project_id")
    commands = []
    applied: dict[str, Any] = {}
    for g in rnd["groups"]:
        chosen = (rnd["answer"]["picks"].get(g["id"]) or [None])[0]
        if not (pid and g.get("apply") and g.get("scene_id") and chosen):
            continue
        if g["apply"] == "start_image":
            commands.append({"command": "scene.update", "params": {"id": g["scene_id"],
                                                                   "params": {"image_asset_id": chosen}}})
        else:
            commands.append({"command": "scene.take", "params": {"id": g["scene_id"], "asset_id": chosen}})
        applied[g["id"]] = {"scene_id": g["scene_id"], "apply": g["apply"], "asset_id": chosen}
    if commands:
        from . import studio
        try:
            studio.apply(pid, "batch", {"commands": commands})
        except Exception as exc:  # noqa: BLE001 - die Wahl bleibt gespeichert, der Agent sieht den Fehler
            return {"error": str(exc)}
    return applied


def cancel(rid: str) -> dict[str, Any]:
    rnd = load(rid)
    if rnd["status"] == "open":
        rnd["status"] = "cancelled"
        _save(rnd)
    return rnd
