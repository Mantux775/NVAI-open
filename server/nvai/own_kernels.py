"""Eigene Rechenkerne (Triton) je Auftrag: abwählen, mitlesen, belegen (seit 1.19.0).

Die Kerne stecken in comfy_nodes/nvai_ltx_fast.py (Schritte von LTX-2.x), nvai_ltx_decode.py (Dekoder von LTX-2.5) und nvai_image_fast.py
(Qwen-Image, FLUX 3, Krea 2). Bis 1.18.0 stand nur im Protokoll von ComfyUI, ob sie rechnen (Nutzer 2.1.2027: „nirgendwo ersichtlich“), und
abwählen ließen sie sich nicht. Jetzt
- nennt features.own_kernels die Modelle, die sie auf dieser Karte nutzen (offered),
- schaltet own_kernels=false sie für einen Auftrag ab (wanted): Schritte und Dekodieren rechnet dann ComfyUI auf seinem Weg,
- melden die Knoten, wer wirklich rechnet (told): im Lauf steht „· Triton“ hinter dem Schritt (MARK), danach meta.own_kernels am Ergebnis.

meta.own_kernels: {"steps": "own" | "part" | "comfyui", "decode": "own" | "comfyui", "why": Kürzel} oder {"off": true}, wenn sie abgewählt
waren. Kürzel: small (so wenige Punkte, dass ComfyUI schneller ist), triton (fehlt), check (Probe nicht bestanden), slower (auf dieser Radeon),
memory, other. Kommt nichts an (Lauf aus ComfyUIs Zwischenspeicher, Modell ohne eigene Kerne), fehlt der Eintrag."""
from __future__ import annotations

from contextvars import ContextVar
from typing import Any

MARK = " · Triton"
PARTS = ("steps", "decode")
# je Auftrag eine Mitschrift (jobs._run_one); ohne sie gilt die Vorgabe: an
_run: ContextVar[dict[str, Any] | None] = ContextVar("nvai_own_kernels", default=None)


def begin(params: dict[str, Any] | None) -> None:
    """Neuer Auftrag, leere Mitschrift"""
    _run.set({"wanted": (params or {}).get("own_kernels") is not False, "skipped": False, "steps": [], "decode": []})


def wanted() -> bool:
    run = _run.get()
    return run is None or run["wanted"]


def skipped() -> None:
    """Dieser Graph hätte sie gehabt, der Auftrag wählt sie ab."""
    if (run := _run.get()) is not None:
        run["skipped"] = True


def told(data: dict[str, Any], now: dict[str, bool]) -> None:
    """Meldung eines Knotens. `now` gehört dem einen Lauf in ComfyUI: Welcher Teil rechnet gerade mit den eigenen Kernen?"""
    part, why = data.get("part"), str(data.get("why") or "")
    if part not in PARTS:
        return
    now[part] = not why
    if (run := _run.get()) is not None:
        run[part].append(why)


def meta(entry: dict[str, Any] | None = None) -> dict[str, Any]:
    """Für die Angaben am Ergebnis; leer, wenn es nichts zu sagen gibt, auch bei Modellen und Karten, für die es keine eigenen Kerne gibt."""
    run = _run.get()
    if run is None:
        return {}
    if run["skipped"]:
        return {"own_kernels": {"off": True}}
    out: dict[str, Any] = {}
    if run["steps"]:
        own = [not why for why in run["steps"]]
        out["steps"] = "own" if all(own) else "part" if any(own) else "comfyui"
    if run["decode"]:  # fällt der schnelle Weg unterwegs aus, zählt der, der fertig wurde
        out["decode"] = "comfyui" if run["decode"][-1] else "own"
    if set(out.values()) == {"comfyui"} and entry is not None and not offered(entry):
        return {}
    if out and (why := next((w for part in PARTS for w in run[part] if w), "")):
        out["why"] = why
    return {"own_kernels": out} if out else {}


def offered(entry: dict[str, Any]) -> bool:
    """Rechnet dieses Modell auf dieser Karte (oder dem gemieteten Server) mit eigenen Kernen? Auf einer Radeon nur, solange ihre Prüfung
    nicht durchgefallen ist und der Schalter im Menü der Karte an ist."""
    from . import hardware, radeon_kernels, remote
    family = entry.get("family") or ""
    if entry.get("kind") not in ("image", "video") or entry.get("engine") == "sdcpp":
        return False
    cap = float((remote.card() or {}).get("compute_cap") or 0.0) if remote.active() else None
    if family == "ltx25":
        return bool(hardware.ltx_way(entry["id"], cap)) or (cap is None and radeon_kernels.state()["status"] in ("ok", "pending"))
    return bool(hardware.image_way(entry["id"], family, cap))
