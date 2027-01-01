"""Zweite Spur (seit 1.16.0): Rechnet dieser Auftrag auf der zweiten Karte, während die Hauptkarte mit einem langen beschäftigt ist?

Eigenes kleines Modul, damit gpu, comfy, memo und jobs sie ohne Ringimport lesen. In der zweiten Spur meint „die Karte“ überall die
zweite: ihr ComfyUI (Port 8190), ihr Speicher, ihre Rechenwerke (gpu.index_for, gpu.detect, comfy.main)."""
from __future__ import annotations

import contextlib
from contextvars import ContextVar
from typing import Iterator

second: ContextVar[bool] = ContextVar("nvai_second_lane", default=False)
pair: ContextVar[bool] = ContextVar("nvai_both_cards", default=False)  # ein Auftrag rechnet auf beiden Karten (seit 1.17.0, jobs._claim_pair)
ahead: ContextVar[bool] = ContextVar("nvai_text_ahead", default=False)  # liest nur den Prompt eines wartenden Auftrags (jobs._read_ahead)


class OnlyText(Exception):
    """Der Prompt eines wartenden Auftrags ist gelesen; den Rest rechnet später die Hauptkarte."""


@contextlib.contextmanager
def on_second() -> Iterator[None]:
    token = second.set(True)
    try:
        yield
    finally:
        second.reset(token)


@contextlib.contextmanager
def on_pair() -> Iterator[None]:
    token = pair.set(True)
    try:
        yield
    finally:
        pair.reset(token)


@contextlib.contextmanager
def on_main() -> Iterator[None]:
    token = second.set(False)
    try:
        yield
    finally:
        second.reset(token)
