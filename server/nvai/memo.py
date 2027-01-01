"""Gemerktes für die Dauer eines Aufrufs (seit 1.9.16).

Vieles, was die Oberfläche anzeigt, fragt je Szene oder Modell dasselbe: welche Karte rechnet, was ein Modell kann, ob tela
aktiv ist. Jede Antwort liest kleine Dateien, und das ist einzeln schnell. Ein Projekt mit 43 Szenen kam so auf 3.500
Dateizugriffe und 0,56 s je Anzeige, also nach jedem Befehl im Studio. Innerhalb von `scope` bzw. `remember` antworten die mit
`once` markierten Fragen nur einmal; danach ist alles vergessen, Änderungen an Karte, Modellen oder Einstellungen gelten also
wie bisher sofort."""
from __future__ import annotations

import contextlib
import functools
from contextvars import ContextVar
from typing import Any, Callable, Iterator, TypeVar

from . import lanes

F = TypeVar("F", bound=Callable[..., Any])
_store: ContextVar[dict[Any, Any] | None] = ContextVar("nvai_memo", default=None)
# Wofür die Antwort gilt: dieser PC oder eine Remote-GPU (remote.py setzt es), beides kann in einem Aufruf vorkommen
context: Callable[[], Any] = lambda: None


def where() -> tuple[Any, bool]:
    """Wo gerade gerechnet wird: dieser PC oder eine Remote-GPU, Hauptkarte oder zweite Spur."""
    return context(), lanes.second.get()


@contextlib.contextmanager
def remember() -> Iterator[None]:
    """Ab hier bis zum Ende des Blocks merken; in einem größeren Aufruf gilt dessen Gedächtnis."""
    if _store.get() is not None:
        yield
        return
    token = _store.set({})
    try:
        yield
    finally:
        _store.reset(token)


def scope(fn: F) -> F:
    """Dekorator: Der ganze Aufruf merkt sich seine Antworten."""
    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        with remember():
            return fn(*args, **kwargs)
    return wrapper  # type: ignore[return-value]


def value(key: Any, make: Callable[[], Any]) -> Any:
    """Antwort zu `key`; außerhalb von remember() immer frisch gerechnet."""
    store = _store.get()
    if store is None:
        return make()
    key = (key, where())
    if key not in store:
        store[key] = make()
    return store[key]


def once(fn: F) -> F:
    """Dekorator für Fragen mit einfachen Argumenten, deren Antwort sich während eines Aufrufs nicht ändert und die niemand
    umschreibt."""
    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        return value((fn, args, tuple(sorted(kwargs.items()))), lambda: fn(*args, **kwargs))
    return wrapper  # type: ignore[return-value]
