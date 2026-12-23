"""Hält den Rechner wach, solange ein Auftrag läuft (seit 1.9.16).

Windows schläft nach seiner Frist ohne Eingaben ein, auch wenn die Grafikkarte gerade rechnet; auf Laptops sind das oft
nur Minuten. Ein langer Clip, eine Nacht mit mehreren Szenen oder ein großer Download brach dann mittendrin ab. Der
Bildschirm darf ausgehen. Was der Nutzer selbst auslöst (Deckel zuklappen, „Energie sparen“), bleibt seine Sache, und im
Akkubetrieb beendet Windows die Bitte auf Geräten mit Modern Standby nach einigen Minuten: lange Läufe am Netzteil.
"""
from __future__ import annotations

import contextlib
import sys
from typing import Iterator

_CONTINUOUS = 0x80000000  # ES_CONTINUOUS: gilt, bis dieser Thread es zurücknimmt oder endet
_SYSTEM_REQUIRED = 0x00000001  # ES_SYSTEM_REQUIRED: kein Energiesparen aus Untätigkeit
_holders = 0


def _set(on: bool) -> int | None:
    """Zustand dieses Threads setzen, der vorige kommt zurück. Immer aus demselben Thread rufen (Ereignisschleife)."""
    if sys.platform != "win32":
        return None
    import ctypes
    try:
        call = ctypes.WinDLL("kernel32").SetThreadExecutionState
        call.argtypes, call.restype = [ctypes.c_uint32], ctypes.c_uint32
        return int(call(_CONTINUOUS | (_SYSTEM_REQUIRED if on else 0)))
    except (AttributeError, OSError):
        return None  # dann schläft der Rechner eben wie eingestellt


@contextlib.contextmanager
def hold() -> Iterator[None]:
    """Um jeden Auftrag (jobs._worker_loop); mehrere Schlangen gleichzeitig zählen mit."""
    global _holders
    _holders += 1
    if _holders == 1:
        _set(True)
    try:
        yield
    finally:
        _holders -= 1
        if _holders == 0:
            _set(False)
