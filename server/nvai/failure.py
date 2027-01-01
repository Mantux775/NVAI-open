"""Aus einer Ausnahme den Satz machen, den man am Auftrag liest (seit 1.9.16).

Vorher stand dort „RuntimeError: …“, bei voller Platte „OSError: [Errno 28] No space left on device“, bei einem
abgestürzten Rechenprogramm „ConnectionClosedError: …“ und bei einem Hilfsprogramm das Ende seines Tracebacks, mitten im
Satz abgeschnitten. Der erste Absatz sagt jetzt, was los ist und was hilft; das Original folgt nach einer Leerzeile (die
Oberfläche klappt es unter „Einzelheiten“ ein). Der vollständige Traceback steht weiter im Log des Servers.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import httpx

from . import logtail
from .i18n import t

MAX_DETAIL = 700


class Explained(RuntimeError):
    """Der Text sagt schon, was los ist; text() lässt ihn, wie er ist."""


# Was in einer Meldung steht, egal von welchem Programm sie kommt (Python, ComfyUI, tela, sd.cpp, ffmpeg)
_FULL = ("no space left on device", "not enough space on the disk", "disk is full", "disk full", "errno 28]",
         "winerror 112]", "os error 112)", "os error 28)", "nicht genug speicherplatz auf dem datenträger",
         "nicht genügend speicherplatz auf dem datenträger")
_PAGEFILE = ("paging file is too small", "auslagerungsdatei ist zu klein", "winerror 1455", "os error 1455")
_RAM = ("bad allocation", "std::bad_alloc", "bad_alloc", "defaultcpuallocator", "unable to allocate")
# tela rechnet vor jedem großen Schritt nach: „needs 0.70 GiB host RAM, but only 0.00 GiB headroom is available
# (available=30.56 GiB, commit_available=1.37 GiB, …)“. commit_available ist, was Windows noch zusagt
_HEADROOM = re.compile(r"host ram, but only [\d.]+ gib headroom.*?\bavailable=([\d.]+) gib.*?commit_available=([\d.]+) gib", re.S)
_LOST = ("gpu is lost", "devicelost", "device lost", "device_lost", "device removed", "device_removed", "device_hung",
         "launch timed out and was terminated")
_VRAM = ("out of memory", "allocation on device", "outofdevicememory", "ran out of memory on your gpu",
         "failed to allocate vulkan", "failed to allocate cuda")

_FRAME = re.compile(r'File "[^"]*", line \d+|^\s*\^+\s*$|site-packages[\\/]|^Traceback ', re.M)
# Eine Ausnahme am Zeilenanfang: „ValueError: …“, „av.error.InvalidDataError: …“
_EXC = re.compile(r"^(?:[A-Za-z_][\w.]*\.)?[A-Z]\w*(?:Error|Exception|Interrupt|Warning)\b(?::.*)?$")
# Meldungen, die NVAI-open selbst formuliert, sind schon lesbar; diese hier kommen aus dem Programm
_INTERNAL = (TypeError, KeyError, AttributeError, IndexError, NameError, AssertionError, ZeroDivisionError,
             UnicodeError, RecursionError, NotImplementedError)


def _detail(text: str) -> str:
    text = text.strip()
    return text if len(text) <= MAX_DETAIL else "… " + text[-MAX_DETAIL:]


def tidy(text: str) -> str:
    """Das Ende eines Tracebacks auf seine letzte Zeile bringen („Videowerkzeug fehlgeschlagen: …“ + stderr)."""
    if not _FRAME.search(text):
        return text
    lines = [x.rstrip() for x in text.splitlines() if x.strip()]
    last = next((x.strip() for x in reversed(lines) if _EXC.match(x.strip())), lines[-1].strip() if lines else "")
    head = re.match(r"([^\n:]{3,120}?):\s", text)
    if head and not _FRAME.search(head.group(0)) and not last.startswith(head.group(1)):
        return f"{head.group(1)}: {last}"
    return last


def _drive(path: object) -> str:
    try:
        return Path(str(path)).drive if path else ""
    except (OSError, ValueError):
        return ""


def _known(text: str, path: object = None) -> str | None:
    """Der Satz für eine bekannte Ursache, sonst None."""
    low = text.lower()
    if any(x in low for x in _FULL):
        where = _drive(path)
        return t(f"{'Auf Laufwerk ' + where if where else 'Auf dem Laufwerk'} ist kein Platz mehr. Platz schaffen (unter "
                 "„Modelle“ lassen sich nicht gebrauchte löschen), dann noch einmal starten.",
                 f"There is no space left on {'drive ' + where if where else 'the drive'}. Make room (unused models can be "
                 "deleted under \"Models\"), then start again.")
    if any(x in low for x in _PAGEFILE):
        return t("Der Arbeitsspeicher hat nicht gereicht, und Windows konnte die Auslagerungsdatei nicht vergrößern. Andere "
                 "Programme schließen und auf dem Systemlaufwerk Platz schaffen; ist die Auslagerungsdatei fest eingestellt "
                 "oder aus, ihre Größe wieder Windows überlassen.",
                 "The computer ran out of memory, and Windows could not enlarge the page file. Close other programs and make "
                 "room on the system drive; if the page file has a fixed size or is off, let Windows manage it again.")
    if m := _HEADROOM.search(low):
        free, granted = float(m.group(1)), float(m.group(2))
        if granted < free:
            return t(f"Windows sagte keinen Arbeitsspeicher mehr zu, obwohl noch {free:.0f} GB frei waren: Die laufenden "
                     "Programme haben zusammen schon alles reserviert. Andere Programme schließen (auch eine zweite Kopie von "
                     "NVAI-open), dann noch einmal starten; ist die Auslagerungsdatei fest eingestellt oder aus, ihre Größe "
                     "wieder Windows überlassen.",
                     f"Windows would not grant any more memory although {free:.0f} GB were still free: the running programs "
                     "together have already reserved all of it. Close other programs (also a second copy of NVAI-open), then "
                     "start again; if the page file has a fixed size or is off, let Windows manage it again.")
        return t("Der Arbeitsspeicher hat nicht gereicht. Andere Programme schließen, dann noch einmal starten; hilft das "
                 "nicht, einen kürzeren Clip oder ein kleineres Format wählen.",
                 "The computer ran out of memory. Close other programs, then start again; if that does not help, choose a "
                 "shorter clip or a smaller size.")
    if any(x in low for x in _LOST):
        return t("Die Grafikkarte hat mitten im Rechnen aufgehört zu antworten. Den Rechner neu starten, dann noch einmal "
                 "versuchen; passiert es öfter, eine Übertaktung zurücknehmen und den Grafiktreiber erneuern.",
                 "The graphics card stopped responding while computing. Restart the computer and try again; if it happens "
                 "more often, undo any overclocking and update the graphics driver.")
    if any(x in low for x in _RAM):
        return t("Der Arbeitsspeicher hat nicht gereicht. Andere Programme schließen und noch einmal starten.",
                 "The computer ran out of memory. Close other programs and start again.")
    if any(x in low for x in _VRAM):
        return t("Der Grafikspeicher hat nicht gereicht. Meist hilft es, andere Programme auf der Karte zu schließen (Spiel, "
                 "Video im Browser); sonst ein kleineres Format, einen kürzeren Clip oder weniger Bilder auf einmal wählen.",
                 "There was not enough graphics memory. Closing other programs that use the card usually helps (a game, a "
                 "video in the browser); otherwise choose a smaller size, a shorter clip or fewer pictures at once.")
    return None


def _lost_engine(log: list[str]) -> str:
    """Das Rechenprogramm antwortet mitten im Auftrag nicht mehr; steht der Grund im Log, gehört er dazu."""
    why = logtail.reason(log)
    # PyTorch half sich noch einmal selbst, ComfyUIs Speicherplan gilt danach aber als gescheitert, und der Prozess endet bei der nächsten
    # Freigabe (notizen/tempo.md, „Fallen“). Im Log stehen dahinter über hundert Zeilen Absturzbericht
    full = any("recovered from an allocation failure" in line for line in log)
    head = _known("out of memory" if full else "\n".join(log[-40:])) or t("Das Rechenprogramm hat mitten im Auftrag aufgehört zu antworten. Noch einmal "
                                            "starten; NVAI-open startet es dafür neu.",
                                            "The compute program stopped responding in the middle of the job. Start again; "
                                            "NVAI-open restarts it for that.")
    return f"{head}\n\n{why}" if why else head


def text(exc: BaseException, kind: str = "", log: list[str] | None = None) -> str:
    """Der Text für den Auftrag. `kind`: seine Art (ein Download hat mit dem Rechenprogramm nichts zu tun), `log`: die
    letzten Zeilen des Rechenprogramms."""
    said = str(exc).strip()
    if isinstance(exc, Explained) or getattr(exc, "explained", False):
        return said
    if said and any(ord(c) < 9 for c in said):
        said = re.sub(r"[\x00-\x08]", "", said)
    if isinstance(exc, MemoryError):
        return _known("bad allocation") or said
    path = getattr(exc, "filename", None) if isinstance(exc, OSError) else None
    if known := _known(said, path):
        return said if known in said else f"{known}\n\n{_detail(tidy(said))}"
    if isinstance(exc, PermissionError):
        return t(f"Kein Zugriff auf „{path or said}“. Hat ein anderes Programm die Datei offen, oder ist der Ordner "
                 "schreibgeschützt?", f"No access to \"{path or said}\". Is the file open in another program, or is the "
                 "folder read-only?")
    if isinstance(exc, FileNotFoundError):
        if path is None and "WinError 2]" in said:  # ein Programm ließ sich nicht starten
            return t("Es fehlt ein Programm, das NVAI-open zum Rechnen braucht: „NVAI-open reparieren“ im Startmenü "
                     "ausführen.", "A program that NVAI-open needs for computing is missing: run \"Repair NVAI-open\" from "
                     "the Start menu.") + f"\n\n{said}"
        if path is not None:
            return t(f"Diese Datei fehlt: {path}", f"This file is missing: {path}")
    if isinstance(exc, (httpx.TransportError, ConnectionError)) or type(exc).__name__.startswith("ConnectionClosed"):
        if kind == "download":
            return t("Die Verbindung zum Server der Modelle ist abgerissen. Noch einmal laden; schon Geladenes bleibt.",
                     "The connection to the model server broke off. Download again; what is already there is kept.") \
                + (f"\n\n{_detail(said)}" if said else "")
        return _lost_engine(log or [])
    if isinstance(exc, sqlite3.Error):
        return t(f"Die Datenbank von NVAI-open lässt sich nicht schreiben ({said}).",
                 f"The database of NVAI-open cannot be written ({said}).")
    if isinstance(exc, _INTERNAL) or not said:
        what = f"{type(exc).__name__}: {said}" if said else type(exc).__name__
        return t("Im Programm ist etwas schiefgegangen. „Problem melden“ oben legt die Ursache in den Bericht.",
                 "Something went wrong in the program. \"Report a problem\" at the top puts the cause into the report.") \
            + f"\n\n{_detail(what)}"
    return tidy(said)


def stopped(name: str, tail: list[str]) -> Explained:
    """Ein Rechenprogramm (tela, sd.cpp, audio.cpp) brach ab: bekannter Grund als Satz, darunter seine letzten Zeilen."""
    lines = [x.rstrip() for x in tail if x.strip()][-12:]
    head = _known("\n".join(lines)) or t(f"{name} hat abgebrochen.", f"{name} stopped.")
    return Explained("\n\n".join(x for x in (head, "\n".join(lines)) if x))


def crashed(name: str, tail: list[str]) -> str:
    """Ein Worker (Stimme, 3D, Jeveration) endete mitten im Auftrag."""
    head = _known("\n".join(tail[-40:])) or t(
        f"{name} ist beim Rechnen abgestürzt. Noch einmal starten; NVAI-open startet es dafür neu.",
        f"{name} crashed while computing. Start again; NVAI-open restarts it for that.")
    lines = logtail.reason(tail) or "\n".join(x for x in tail[-6:] if x.strip())
    return f"{head}\n\n{lines}" if lines else head


def not_started(name: str, log: list[str], ended: bool) -> str:
    """Ein Rechenprogramm kam nicht hoch: beendet (Grund aus dem Log) oder noch beim Laden."""
    if not ended:
        return t(f"{name} ist beim Start noch nicht fertig geworden; von einer langsamen Festplatte dauert der erste Start "
                 "länger. Noch einmal starten.",
                 f"{name} has not finished starting yet; from a slow drive the first start takes longer. Start again.")
    why = logtail.reason(log)
    head = _known("\n".join(log[-40:])) or t(
        f"{name} startet nicht. Oft hilft „NVAI-open reparieren“ im Startmenü; „Problem melden“ oben legt das ganze Log in "
        "den Bericht.", f"{name} does not start. \"Repair NVAI-open\" in the Start menu often helps; \"Report a problem\" at "
        "the top puts the whole log into the report.")
    return f"{head}\n\n{why}" if why else head
