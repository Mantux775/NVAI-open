"""Was ein Auftrag angefangen hat, endet mit ihm (seit 1.9.16).

Bis 1.9.15 rechneten die Hilfsprogramme (Ausrichten, Videowerkzeug, Gesicht, Speichern) nach „Abbrechen“ weiter, und halbe
oder überzählige Dateien blieben ohne Eintrag im Asset-Ordner liegen. Jetzt gilt für alle Aufträge dasselbe:

- communicate() beendet das Programm, wenn der Auftrag abgebrochen wird oder die Zeit abläuft.
- expect() merkt eine Datei vor. Endet der Auftrag abgebrochen oder mit einem Fehler, räumt settle() sie weg, außer sie
  gehört schon einem Asset.
- keep() nimmt eine Datei davon aus: ein fertig gerechneter Clip, der sich nur nicht speichern ließ.

Den Rahmen setzt jobs._run_one mit begin() und settle(). Die Liste hängt am Kontext des Auftrags und geht deshalb auch mit
asyncio.to_thread mit; außerhalb eines Auftrags (Vorschau, REST) ist expect() wirkungslos.
"""
from __future__ import annotations

import asyncio
import contextlib
import shutil
import tempfile
import time
from contextvars import ContextVar
from pathlib import Path
from typing import AsyncIterator, Callable

from . import config, db

_files: ContextVar[list[Path] | None] = ContextVar("nvai_job_files", default=None)


def begin() -> None:
    """Neuer Auftrag, leere Liste."""
    _files.set([])


def expect(path: Path) -> Path:
    """Datei des laufenden Auftrags vormerken; gibt den Pfad zurück."""
    files = _files.get()
    if files is not None:
        files.append(Path(path))
    return path


def keep(path: Path) -> Path:
    """Diese Datei bleibt, auch wenn der Auftrag scheitert."""
    files = _files.get()
    if files is not None:
        files[:] = [f for f in files if f != Path(path)]
    return path


def _owned(path: Path) -> bool:
    try:
        return db.owns_file(path.relative_to(config.ASSET_DIR).as_posix())
    except ValueError:  # liegt nicht im Asset-Ordner: Zwischendatei
        return False


def settle() -> int:
    """Aufräumen nach einem abgebrochenen oder gescheiterten Auftrag; gibt die Zahl der entfernten Dateien zurück. Im
    Thread rufen: Ein eben beendetes Programm hält seine Datei unter Windows noch einen Augenblick offen."""
    files = _files.get()
    gone = 0
    for path in list(dict.fromkeys(files or [])):
        for attempt in range(6):
            try:
                if path.is_file() and not _owned(path):
                    path.unlink()
                    gone += 1
                break
            except OSError:
                time.sleep(0.25)
    if files:
        files.clear()
    return gone


async def stop(proc: asyncio.subprocess.Process) -> None:
    """Programm beenden und auf sein Ende warten (höchstens 10 s)."""
    if proc.returncode is None:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
    with contextlib.suppress(asyncio.TimeoutError):
        await asyncio.wait_for(proc.wait(), 10)


@contextlib.asynccontextmanager
async def stoppable(proc: asyncio.subprocess.Process, should_stop: Callable[[], bool] | None) -> AsyncIterator[None]:
    """Um die Leseschleife eines Hilfsprogramms: Abbrechen beendet es auch in stillen Abschnitten (Ton mischen, Farben
    messen, seit 1.10.0). Aufträge der Schnitt-Schlange erfahren den Abbruch nur über should_stop, und das prüfte bis
    1.9.16 erst die nächste Ausgabezeile. Nach einem Abbruch endet der Block mit CancelledError."""
    async def watch() -> None:
        while proc.returncode is None:
            await asyncio.sleep(0.4)
            if should_stop is not None and should_stop():
                with contextlib.suppress(ProcessLookupError):
                    proc.kill()
                return

    watcher = asyncio.create_task(watch()) if should_stop is not None else None
    try:
        yield
        if should_stop is not None and should_stop():
            raise asyncio.CancelledError
    finally:
        if watcher is not None:
            watcher.cancel()


async def communicate(proc: asyncio.subprocess.Process, timeout: float | None = None) -> tuple[bytes, bytes]:
    """proc.communicate(), aber mit Ende: Abbruch und Zeitüberschreitung beenden auch das Programm. Das bloße await brach
    nur das Warten ab."""
    try:
        return await asyncio.wait_for(proc.communicate(), timeout)
    except BaseException:
        await stop(proc)
        raise


def keep_raw(raw: Path, stem: str) -> Path:
    """Ein gerechneter Clip ließ sich nicht speichern: Rohdatei (und Ton daneben) in den Asset-Ordner; ist dort kein Platz
    mehr, bleibt sie im Temp-Ordner. Gibt den Ort zurück; ohne Ort der Fehler des letzten Versuchs."""
    last: OSError | None = None
    for folder in (config.ASSET_DIR, Path(tempfile.gettempdir())):
        kept = folder / f"{stem}_raw{raw.suffix}"
        try:
            shutil.move(str(raw), str(kept))
        except OSError as exc:
            last = exc
            with contextlib.suppress(OSError):
                kept.unlink(missing_ok=True)
            continue
        wav = raw.with_suffix(".wav")
        if wav != raw and wav.exists():
            with contextlib.suppress(OSError):
                shutil.move(str(wav), str(kept.with_suffix(".wav")))
        return keep(kept)
    assert last is not None
    raise last
