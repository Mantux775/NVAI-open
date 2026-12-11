"""Untertitel aus der Originalaufnahme (seit 1.9.3; ein Tester: türkischer Dialog, der unverändert bleiben soll, mit
genauen türkischen Untertiteln). Ein Ton- oder Videoclip des Schnitts wird mit Whisper large-v3 aus dem Bereich „Audio“
erkannt (Sprache wählbar, „auto“ erkennt sie selbst); die Sätze kommen zeitgenau als Untertitel auf eine Textspur (im
Export eingebrannt) und ins SRT des Exports. Läuft im Hintergrund weiter; die Oberfläche fragt den Stand ab.

Ablauf: Audio-Projekt aus der Datei des Clips (einmal je Datei, gemerkt in meta.audio_project), Transkription ohne
Übersetzung, Sätze auf die Zeitleiste umrechnen (Einstieg, Tempo, Ausstieg des Clips), Befehl text.transcript.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from . import audio_forensic, audio_lab, db, studio
from .i18n import t
from .music_video import MusicVideoError, _wait

log = logging.getLogger("nvai.transcript")

# Sprachen in der Oberfläche (Whisper kennt viele mehr; „auto“ erkennt selbst)
LANGUAGES = ["auto", "tr", "de", "en", "fr", "es", "it", "pt", "nl", "pl", "ru", "uk", "ar", "fa", "zh", "ja", "ko", "hi"]
_runs: dict[str, dict[str, Any]] = {}


def _key(pid: str, clip_id: str) -> str:
    return f"{pid}:{clip_id}"


def state(pid: str, clip_id: str) -> dict[str, Any]:
    return dict(_runs.get(_key(pid, clip_id)) or {"status": "none"})


def _ready() -> str | None:
    if not audio_lab.env_ready():
        return t("Für Untertitel aus dem Ton fehlt die Audio-Umgebung: einmal im Bereich „Audio“ einrichten.",
                 "Subtitles from the sound need the audio environment: set it up once in the “Audio” area.")
    try:
        m = audio_lab.manifest(audio_forensic.ASR_MODEL)
    except Exception:  # noqa: BLE001
        m = None
    if not m or not audio_lab.model_installed(m):
        return t("Für Untertitel aus dem Ton fehlt die Spracherkennung (Whisper large-v3): im Bereich „Audio“ laden.",
                 "Subtitles from the sound need the speech recognition (Whisper large-v3): download it in the “Audio” area.")
    return None


async def start(pid: str, clip_id: str, language: str = "auto") -> dict[str, Any]:
    p = await asyncio.to_thread(studio.load, pid)
    c = next((x for x in p["clips"] if x["id"] == clip_id), None)
    if c is None:
        raise MusicVideoError(t("Unbekannter Clip.", "Unknown clip."))
    if c.get("reverse"):
        raise MusicVideoError(t("Ein rückwärts laufender Clip lässt sich nicht transkribieren.",
                                "A clip that plays backwards cannot be transcribed."))
    media = studio._media(p, studio.clip_source(c))
    if not (media["kind"] == "audio" or (media["kind"] == "video" and media.get("audio"))):
        raise MusicVideoError(t("Dieser Clip hat keinen Ton.", "This clip has no sound."))
    missing = _ready()
    if missing:
        raise MusicVideoError(missing)
    key = _key(pid, clip_id)
    if (_runs.get(key) or {}).get("status") == "running":
        return dict(_runs[key])
    lang = (language or "auto").strip().lower()[:8] or "auto"
    _runs[key] = {"status": "running", "started": time.time(), "language": lang}
    asyncio.get_running_loop().create_task(_run(pid, clip_id, lang))
    return dict(_runs[key])


async def _audio_project(asset_id: str) -> str:
    """Audio-Projekt der Datei, eingelesen; ein früheres derselben Datei wird wiederverwendet."""
    a = db.get_asset(asset_id)
    known = (a.meta or {}).get("audio_project") if a else None
    if known:
        try:
            ap = audio_lab.load(known)
            if ap.get("status") == "ready":
                return known
        except Exception:  # noqa: BLE001 - gelöscht oder unlesbar: neu anlegen
            pass
    label = ((a.meta or {}).get("original_name") if a else None) or (a.filename.rsplit("/", 1)[-1] if a else asset_id)
    ap = await audio_lab.create_project(asset_id, None, name=t(f"Untertitel: {label}", f"Subtitles: {label}"))
    if ap.get("job_id"):
        await _wait(ap["job_id"])
    db.update_asset_meta(asset_id, {"audio_project": ap["id"]})
    return ap["id"]


_END = (".", "!", "?", "…", "。", "！", "？")


def _sentences(seg: dict[str, Any], text: str) -> list[list[Any]]:
    """Ein Whisper-Abschnitt (bis 30 s, oft mehrere Sätze) als Sätze mit eigener Zeit aus den Wortzeiten; ohne
    Wortzeiten der ganze Abschnitt."""
    words = [w for w in seg.get("words") or []
             if isinstance(w, (list, tuple)) and len(w) >= 3 and w[0] is not None and w[1] is not None
             and str(w[2]).strip()]
    whole = [[round(float(seg["start"]), 3), round(float(seg["end"]), 3), text]]
    if len(words) < 2:
        return whole
    glue = "" if " " not in text.strip() else " "  # Chinesisch und Japanisch ohne Leerzeichen
    out, cur = [], []
    for w in words:
        cur.append(w)
        token = str(w[2]).strip()
        # Satzende, oder ein langer Satz an einem Komma
        if token.endswith(_END) or (len(cur) >= 14 and token.endswith((",", ";", ":", "，"))):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    lines = [[round(float(c[0][0]), 3), round(float(c[-1][1]), 3), glue.join(str(w[2]).strip() for w in c)]
             for c in out]
    return [x for x in lines if x[2] and x[1] > x[0]] or whole


async def _run(pid: str, clip_id: str, lang: str) -> None:
    key = _key(pid, clip_id)
    try:
        p = await asyncio.to_thread(studio.load, pid)
        c = next(x for x in p["clips"] if x["id"] == clip_id)
        asset_id = studio.clip_source(c)
        ap_id = await _audio_project(asset_id)
        # „any“: Whisper erkennt die Sprache frei (das „auto“ des Bereichs Audio wählt nur zwischen Tagalog und Englisch)
        job = await audio_forensic.submit_transcribe(ap_id, {"tracks": ["t_orig"], "translate": False,
                                                             "source_lang": "any" if lang == "auto" else lang})
        await _wait(job.id, 7200)
        doc = audio_forensic.load_transcript(ap_id)
        # Sätze in der Zeit der Datei; auf die Zeitleiste rechnet subtitle_lines mit dem jeweiligen Stand des Clips um
        # (verschoben oder gekürzt, die Untertitel folgen)
        lines = []
        for s in sorted(doc.get("segments") or [], key=lambda x: x.get("start", 0.0)):
            text = " ".join(str(s.get("text") or "").split())
            if not text or s.get("status") == "deleted" or s.get("track") not in (None, "t_orig"):
                continue
            lines.extend(_sentences(s, text))
        if not lines:
            raise MusicVideoError(t("Whisper hat in diesem Stück keine Sprache gefunden.",
                                    "Whisper found no speech in this part."))
        _, result = await asyncio.to_thread(studio.apply, pid, "text.transcript",
                                            {"clip": clip_id, "language": lang, "lines": lines})
        _runs[key] = {"status": "done", "lines": len(lines), "blocks": (result or {}).get("count"), "language": lang,
                      "track": (result or {}).get("track")}
    except Exception as e:  # noqa: BLE001 - der Stand zeigt den Fehler
        log.exception("Untertitel aus %s/%s gescheitert", pid, clip_id)
        _runs[key] = {"status": "error", "error": str(e)[:400], "language": lang}
