"""Werkzeuge für „Gesang mit deiner Stimme“ (seit 1.11.0, singing.py). Läuft im Python der Audio-Umgebung, solange die fehlt in
dem von ComfyUI (numpy, scipy, librosa, soundfile, PyAV, PyTorch), nicht im Server:
python -I -X utf8 singing_tools.py <befehl> <einstellungen.json>, Fortschritt und Ergebnis als JSON-Zeilen wie audio_tools.py.

  song     Lied oder Ausschnitt einlesen (FLAC, 48 kHz, Stereo), Länge, Lautheit und Schlaglänge (fürs Echo)
  voice    Stimmprobe (WAV, 48 kHz, Mono): Stille am Rand weg, höchstens 20 s mit Schnitt in einer Pause, mittlere Tonhöhe
  rate     Datei auf eine andere Abtastrate umrechnen (Mel-Band RoFormer nimmt nur 44,1 kHz)
  apart    den getrennten Gesang auf 48 kHz zurückrechnen, Begleitung = Lied ohne ihn
  vocals   Gesangsspur vorbereiten: Hall und Echo weg, lange gerade Töne beleben; Tonhöhe und Pegel je 10 ms
  split    Gesangsspur in Pausen teilen, wenn der Grafikspeicher für das ganze Lied nicht reicht; join setzt zusammen
  measure  einen Durchgang der Umwandlung messen (Tonhöhe, Pegel)
  pick     aus mehreren Durchgängen je Gesangszeile den saubersten nehmen
  mix      die neue Stimme in die Begleitung mischen

Warum so (gemessen an einem englischen Rocksong, Notizen „gesang“): Hall und Echo in der Gesangsspur hört die Umwandlung als
Töne und verschluckt sich; gerade gezogene Töne kommen künstlich heraus; jeder Durchgang verfehlt andere Stellen."""
from __future__ import annotations

import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).parent))
import audio_tools as at  # noqa: E402  (hängt auch das PyTorch von ComfyUI an den Suchpfad)

import numpy as np  # noqa: E402

L, emit = at.L, at.emit
SR = 48000                    # Lied, Spuren, Mischung
F0_SR, HOP = 24000, 240       # Messraster: 10 ms
F_LOW, F_HIGH = 65.0, 1000.0  # C2 bis H5: tiefe Männer- bis hohe Frauenstimme
REF_MAX_S = 20.0
WPE_FFT, WPE_HOP, WPE_TAPS, WPE_DELAY, WPE_ROUNDS = 1024, 256, 24, 6, 3
WPE_BLOCK_S, WPE_CONTEXT_S = 30.0, 3.0   # je 30 s ein eigenes Filter: Hall und Echo wechseln im Lied
VIBRATO_CENT, DRIFT_CENT, HELD_S = 22.0, 9.0, 0.28


_stage = ""


def progress(frac: float, stage: str = "") -> None:
    """Wie in audio_tools; ohne neuen Namen bleibt der letzte stehen."""
    global _stage
    _stage = stage or _stage
    at.progress(frac, _stage)


def _read(path: str | Path, sr: int) -> np.ndarray:
    """Tondatei als Mono (float32) mit Rate sr."""
    import librosa
    import soundfile as sf
    y, have = sf.read(str(path), dtype="float32", always_2d=True)
    y = y.mean(axis=1)
    return y if have == sr else librosa.resample(y, orig_sr=have, target_sr=sr, res_type="soxr_vhq")


def _write(path: str | Path, y: np.ndarray, sr: int, subtype: str = "FLOAT") -> None:
    import soundfile as sf
    path = Path(path)
    part = path.with_name(path.stem + ".part" + path.suffix)
    sf.write(str(part), y, sr, subtype=subtype)
    os.replace(part, path)


def _pitch(y: np.ndarray, low: float = F_LOW, high: float = F_HIGH) -> tuple[np.ndarray, np.ndarray]:
    """Tonhöhe (Hz, 0 = keine) und „klingt“ je 10 ms."""
    import librosa
    f, voiced, _ = librosa.pyin(y, fmin=low, fmax=high, sr=F0_SR, frame_length=2048, hop_length=HOP)
    return np.nan_to_num(f), np.asarray(voiced, bool)


def _level(y: np.ndarray) -> np.ndarray:
    import librosa
    return 20 * np.log10(librosa.feature.rms(y=y, frame_length=960, hop_length=HOP)[0] + 1e-6)


def _middle(f: np.ndarray, voiced: np.ndarray, level: np.ndarray) -> float | None:
    """Mittlere Tonhöhe der deutlich klingenden Stellen."""
    n = min(len(f), len(level))
    ok = voiced[:n] & (f[:n] > 0) & (level[:n] > np.percentile(level[:n], 95) - 26)
    return round(float(np.median(f[:n][ok])), 1) if ok.sum() > 20 else None


# --------------------------------------------------------------------------------------------- Einlesen

def cmd_song(s: dict[str, Any]) -> dict[str, Any]:
    import music_tools
    writer = at.Writer(Path(s["dst"]), SR, 2, None, None)
    loud = at.Loudness(SR, 2)
    end = s.get("end")
    n = 0
    for block in at.decode_blocks(s["src"], SR, 2, start=float(s.get("start") or 0.0), end=float(end) if end else None):
        writer.add(block)
        loud.add(block)
        n += len(block)
        progress(0.6 * min(1.0, n / SR / max(1.0, float(s.get("expect_s") or 300))), L("liest das Lied", "reading the song"))
    writer.close()
    beat = None
    try:
        beat = music_tools.analyze(str(s["dst"])).get("beat_s")
    except Exception:  # noqa: BLE001 - ohne Takt nimmt das Echo seine Vorgabe
        pass
    got = loud.result()
    return {"seconds": round(n / SR, 3), "lufs": got["lufs"], "peak_db": got["peak_db"], "beat_s": beat}


def _stereo(path: str | Path, sr: int) -> np.ndarray:
    """Tondatei mit allen Kanälen (float32, Zeilen = Zeit) und Rate sr."""
    import librosa
    import soundfile as sf
    y, have = sf.read(str(path), dtype="float32", always_2d=True)
    return y if have == sr else librosa.resample(y, orig_sr=have, target_sr=sr, res_type="soxr_vhq", axis=0)


def cmd_rate(s: dict[str, Any]) -> dict[str, Any]:
    _write(s["dst"], _stereo(s["src"], int(s["rate"])), int(s["rate"]))
    return {"ok": True}


def cmd_apart(s: dict[str, Any]) -> dict[str, Any]:
    song, got = _stereo(s["src"], SR), _stereo(s["vocals"], SR)
    voice = np.zeros_like(song)
    n = min(len(song), len(got))
    voice[:n] = got[:n] if got.shape[1] == song.shape[1] else got[:n].mean(axis=1, keepdims=True)
    # Gleitkomma: Ein laut gemastertes Lied ohne seinen Gesang geht über Vollaussteuerung
    _write(s["voice"], voice, SR)
    _write(s["backing"], song - voice, SR)
    return {"seconds": round(len(song) / SR, 3)}


def cmd_voice(s: dict[str, Any]) -> dict[str, Any]:
    parts = [b[:, 0] for b in at.decode_blocks(s["src"], SR, 1, end=120.0)]
    y = np.concatenate(parts) if parts else np.zeros(0, np.float32)
    if len(y) < SR:
        return {"seconds": round(len(y) / SR, 2), "pitch": None}
    h = SR // 50
    e = 20 * np.log10(np.sqrt((y[: len(y) // h * h].reshape(-1, h) ** 2).mean(axis=1)) + 1e-6)
    on = np.flatnonzero(e > np.percentile(e, 95) - 35)
    if len(on) == 0:
        return {"seconds": 0.0, "pitch": None}
    a, b = max(0, int(on[0]) * h - SR // 10), min(len(y), (int(on[-1]) + 1) * h + SR // 10)
    y = y[a:b]
    if len(y) > REF_MAX_S * SR:  # die Grenze liegt in der leisesten Stelle der letzten 6 s
        e = 20 * np.log10(np.sqrt((y[: len(y) // h * h].reshape(-1, h) ** 2).mean(axis=1)) + 1e-6)
        smooth = np.convolve(e, np.ones(7) / 7, "same")
        lo, hi = int((REF_MAX_S - 6) * SR / h), int(REF_MAX_S * SR / h)
        y = y[: (lo + int(np.argmin(smooth[lo:hi]))) * h]
    _write(s["dst"], y, SR, "PCM_24")
    x = _read(s["dst"], F0_SR)
    f, voiced = _pitch(x, 65.0, 500.0)
    return {"seconds": round(len(y) / SR, 2), "pitch": _middle(f, voiced, _level(x))}


# --------------------------------------------------------------------------------------------- Gesangsspur vorbereiten

def _device() -> str:
    """NVIDIA rechnet den Hall auf der Karte heraus; ROCm und alle anderen auf dem Prozessor (lineare Gleichungen mit komplexen
    Zahlen sind dort nicht überall umgesetzt)."""
    try:
        import torch
        torch.set_num_threads(max(1, min(8, (os.cpu_count() or 8) // 2)))
        return "cuda" if torch.cuda.is_available() and not getattr(torch.version, "hip", None) else "cpu"
    except Exception:  # noqa: BLE001
        return "cpu"


def _wpe(spec: np.ndarray, device: str) -> np.ndarray:
    """Nachhall je Frequenz aus den vergangenen Rahmen vorhersagen und abziehen (WPE, Nakatani 2010)."""
    import torch
    bins, frames = spec.shape
    out = np.empty_like(spec)
    for a in range(0, bins, 64):
        y = torch.from_numpy(spec[a:a + 64]).to(device)
        past = torch.zeros((y.shape[0], WPE_TAPS, frames), dtype=y.dtype, device=device)
        for k in range(WPE_TAPS):
            past[:, k, WPE_DELAY + k:] = y[:, : frames - WPE_DELAY - k]
        floor = 1e-3 * (y.abs() ** 2).mean(1, keepdim=True) + 1e-10
        eye = torch.eye(WPE_TAPS, dtype=y.dtype, device=device)
        dry = y
        for _ in range(WPE_ROUNDS):
            p = dry.abs() ** 2
            power = torch.maximum((torch.roll(p, 1, 1) + p + torch.roll(p, -1, 1)) / 3, floor)
            weighted = past / power[:, None]
            r = weighted @ past.conj().transpose(1, 2)
            q = weighted @ y.conj()[:, :, None]
            trace = r.diagonal(dim1=1, dim2=2).real.sum(1)
            r = r + eye * (1e-4 * trace / WPE_TAPS + 1e-9)[:, None, None]
            g = torch.linalg.solve(r, q)
            dry = y - (g.conj().transpose(1, 2) @ past)[:, 0]
        out[a:a + 64] = dry.cpu().numpy()
    return out


def _dry(y: np.ndarray, device: str) -> np.ndarray:
    """Hall- und Echofahnen weg: WPE in Blöcken von 30 s, danach senkt ein Expander nur die Ausklänge."""
    import librosa
    spec = librosa.stft(y, n_fft=WPE_FFT, hop_length=WPE_HOP).astype(np.complex64)
    total = spec.shape[1]
    block, around = int(WPE_BLOCK_S * SR / WPE_HOP), int(WPE_CONTEXT_S * SR / WPE_HOP)
    count = max(1, round(total / block))
    edges = [round(i * total / count) for i in range(count + 1)]
    out = np.zeros_like(spec)
    for i, (a, b) in enumerate(zip(edges, edges[1:])):
        lo, hi = max(0, a - around), min(total, b + around)
        part = _wpe(spec[:, lo:hi], device)
        w = np.ones(hi - lo, np.float32)  # weich in den Nachbarblock überblenden
        if lo < a:
            w[: 2 * around] = np.sin(np.linspace(0, np.pi / 2, 2 * around)) ** 2
        if hi > b:
            w[-2 * around:] = np.cos(np.linspace(0, np.pi / 2, 2 * around)) ** 2
        out[:, lo:hi] += part * w
        progress(0.35 * (i + 1) / count, L("nimmt Hall und Echo aus dem Gesang", "removing reverb and echo from the vocals"))
    x = librosa.istft(out, hop_length=WPE_HOP, length=len(y))
    # Pegel gegen den Gipfel der letzten 350 ms: mehr als 13 dB darunter und fallend = Ausklang
    rms = librosa.feature.rms(y=x, frame_length=1024, hop_length=WPE_HOP)[0]
    db = 20 * np.log10(rms + 1e-6)
    n = int(0.35 * SR / WPE_HOP)
    window = np.lib.stride_tricks.sliding_window_view
    peak = window(np.pad(db, (n, 0), constant_values=-200.0), n + 1).max(axis=1)
    ahead = window(np.pad(db, (0, 4), constant_values=-200.0), 5).max(axis=1)
    cut = -np.clip(np.clip(peak - db - 13, 0, None) * (ahead <= db + 3.0) * 2.0, 0, 40)
    gain = np.zeros_like(cut)
    now = 0.0
    for i, v in enumerate(cut):
        now = v if v > now else now + (v - now) * 0.35
        gain[i] = now
    x = x * np.interp(np.arange(len(x)), np.arange(len(gain)) * WPE_HOP, 10 ** (gain / 20))
    loud = x[np.abs(x) > 0.01]
    x = x * (0.08 / max(1e-6, float(np.sqrt(np.mean(loud ** 2))) if len(loud) else 1.0))
    return np.clip(x, -1, 1).astype(np.float32)


def _alive(y: np.ndarray, f: np.ndarray, voiced: np.ndarray) -> tuple[np.ndarray, np.ndarray, int]:
    """Lange, gerade gezogene Töne beleben: ein leichtes Vibrato und eine langsame Drift als winzige Zeitverschiebung (unter
    3 ms, die Stimme bleibt im Takt). Zurück: Ton, Tonhöhe danach, Zahl der gehaltenen Töne."""
    rng = np.random.default_rng(7)
    n = len(f)
    cents = 1200 * np.log2(np.maximum(f, 1) / 55)
    env = np.zeros(n)
    i = held = 0
    while i < n:
        if not voiced[i]:
            i += 1
            continue
        j = i + 1
        while j < n and voiced[j] and abs(cents[j] - np.median(cents[i:j])) < 60:
            j += 1
        d = (j - i) * HOP / F0_SR
        if d > HELD_S:  # setzt nach 0,18 s ein und blendet vor dem Ende aus
            t = np.arange(j - i) * HOP / F0_SR
            env[i:j] = np.clip((t - 0.18) / 0.25, 0, 1) * np.clip((d - t) / 0.08, 0, 1)
            held += 1
        i = max(j, i + 1)
    step = SR // 1000  # Verschiebung auf 1-ms-Raster
    t = np.arange(0, len(y) + step, step) / SR
    grid = np.arange(n) * HOP / F0_SR
    slow = np.arange(0, t[-1] + 1, 0.5)
    rate = 5.4 + 0.35 * np.interp(t, slow, rng.standard_normal(len(slow)))
    phase = 2 * np.pi * np.cumsum(rate) / 1000
    bend = (2 ** (VIBRATO_CENT / 1200) - 1) * np.interp(t, grid, env) * np.sin(phase)
    knots = np.arange(0, t[-1] + 1, 0.22)
    smooth = np.hanning(120)
    bend += np.convolve(np.interp(t, knots, rng.standard_normal(len(knots))) * (2 ** (DRIFT_CENT / 1200) - 1), smooth / smooth.sum(), "same")
    shift = np.cumsum(bend) / 1000
    wide = np.hanning(2501)  # nur Schwankungen unter 2,5 s bleiben, sonst liefe die Stimme aus dem Takt (43 ms je Lied)
    pad = len(wide) // 2
    slowly = np.convolve(np.pad(shift, pad, mode="edge"), wide / wide.sum(), "valid")
    shift = np.clip(shift - slowly, -0.003, 0.003)
    at_s = np.arange(len(y)) / SR
    out = np.interp(at_s + np.interp(at_s, t, shift), at_s, y).astype(np.float32)
    real = np.gradient(shift, 0.001)
    return out, f * (1 + np.interp(grid, t, real)), held


def cmd_vocals(s: dict[str, Any]) -> dict[str, Any]:
    device = _device()
    y = _read(s["src"], SR)
    if float(np.abs(y).max(initial=0.0)) < 1e-3:
        return {"silent": True}
    dry = _dry(y, device)
    progress(0.4, L("misst die Tonhöhe", "measuring the pitch"))
    import librosa
    x = librosa.resample(dry, orig_sr=SR, target_sr=F0_SR, res_type="soxr_hq")
    f, voiced = _pitch(x)
    level = _level(x)
    progress(0.9, L("belebt lange Töne", "enlivening long notes"))
    out, f, held = _alive(dry, f, voiced)
    _write(s["dst"], out, SR)
    np.savez(s["npz"], f=f, voiced=voiced, level=level)
    sung = float((voiced[: len(level)] & (level[: len(voiced)] > np.percentile(level, 95) - 26)).sum()) * HOP / F0_SR
    return {"seconds": round(len(out) / SR, 3), "pitch": _middle(f, voiced, level), "held": held, "sung_s": round(sung, 1), "device": device}


# --------------------------------------------------------------------------------------------- Abschnitte

def cmd_split(s: dict[str, Any]) -> dict[str, Any]:
    """Teile von höchstens max_s Sekunden, Grenzen an der leisesten Stelle, je 0,5 s Überlappung."""
    y = _read(s["src"], SR)
    limit = float(s["max_s"])
    h = SR // 50
    e = np.sqrt((y[: len(y) // h * h].reshape(-1, h) ** 2).mean(axis=1))
    e = np.convolve(e, np.ones(15) / 15, "same")
    edges = [0]
    while len(y) - edges[-1] > limit * SR:
        a, b = edges[-1] // h + int(limit * 0.6 * 50), edges[-1] // h + int((limit - 1) * 50)
        edges.append((a + int(np.argmin(e[a:b]))) * h)
    edges.append(len(y))
    parts = []
    for i, (a, b) in enumerate(zip(edges, edges[1:])):
        lo, hi = max(0, a - SR // 2), min(len(y), b + SR // 2)
        f = Path(s["dir"]) / f"part{i:02d}.wav"
        _write(f, y[lo:hi], SR)
        parts.append({"file": str(f), "from": a / SR, "to": b / SR, "lo": lo / SR, "seconds": (hi - lo) / SR})
    return {"parts": parts}


def cmd_join(s: dict[str, Any]) -> dict[str, Any]:
    total = int(float(s["seconds"]) * F0_SR)
    out = np.zeros(total, np.float32)
    f = F0_SR // 20
    for i, p in enumerate(s["parts"]):
        y = _read(p["file"], F0_SR)
        a, b, lo = int(p["from"] * F0_SR), min(total, int(p["to"] * F0_SR)), int(p["lo"] * F0_SR)
        first, last = max(0, a - f if i else a), min(total, b + f if i < len(s["parts"]) - 1 else b)
        x = np.pad(y, (0, max(0, last - lo - len(y))))[first - lo: last - lo].copy()
        if i:
            x[: 2 * f] *= np.sin(np.linspace(0, np.pi / 2, 2 * f)) ** 2
        if i < len(s["parts"]) - 1:
            x[-2 * f:] *= np.cos(np.linspace(0, np.pi / 2, 2 * f)) ** 2
        out[first:last] += x
    _write(s["dst"], out, F0_SR)
    return {"seconds": round(total / F0_SR, 3)}


# --------------------------------------------------------------------------------------------- Durchgänge messen, wählen

def cmd_measure(s: dict[str, Any]) -> dict[str, Any]:
    y = _read(s["src"], F0_SR)
    factor = 2 ** (float(s.get("shift") or 0) / 12)
    f, voiced = _pitch(y, max(45.0, F_LOW * min(1.0, factor)), min(1900.0, F_HIGH * max(1.0, factor)))
    np.savez(s["npz"], f=f, voiced=voiced, level=_level(y))
    return {"seconds": round(len(y) / F0_SR, 3)}


def _lines(level: np.ndarray) -> list[tuple[int, int]]:
    """Gesangszeilen: Stellen mit Ton, getrennt durch Pausen ab 0,16 s."""
    on = level > np.percentile(level, 95) - 32
    n, out, i, pause = len(on), [], 0, int(0.16 * F0_SR / HOP)
    while i < n:
        if not on[i]:
            i += 1
            continue
        j, quiet = i, 0
        while j < n and quiet < pause:
            quiet = 0 if on[j] else quiet + 1
            j += 1
        if (j - quiet - i) * HOP / F0_SR > 0.12:
            out.append((i, j - quiet))
        i = j
    return out


def _marks(src: Any, take: Any, lines: list[tuple[int, int]], shift: float) -> np.ndarray:
    """Note je Zeile, kleiner ist besser: fehlender Ton, falscher Ton (über 120 Cent), Abweichung, Lautstärkeverlauf, Löcher."""
    n = min(len(src["f"]), len(take["f"]), len(src["level"]), len(take["level"]))
    f, v, r = src["f"][:n], src["voiced"][:n], src["level"][:n] - np.percentile(src["level"], 95)
    g, w, q = take["f"][:n], take["voiced"][:n], take["level"][:n] - np.percentile(take["level"], 95)
    cents = 1200 * np.log2(np.maximum(g, 1) / np.maximum(f, 1)) - shift * 100
    out = np.zeros(len(lines))
    for z, (a, b) in enumerate(lines):
        s = slice(a, min(b, n))
        tone = v[s] & (r[s] > -26)
        if not tone.any():
            continue
        both = tone & w[s]
        missing = (tone & ~w[s]).sum() / tone.sum()
        off = np.abs(cents[s][both])
        out[z] = (missing + 1.2 * ((off > 120).mean() if both.any() else 1.0) + (np.median(off) if both.any() else 200) / 400
                  + 0.02 * np.abs(q[s] - r[s])[tone].mean() + 1.5 * (q[s] < r[s] - 14)[tone].mean())
    return out


def _quiet_gaps(y: np.ndarray, src: Any, lines: list[tuple[int, int]]) -> np.ndarray:
    """Zwischen den Zeilen erfindet die Umwandlung manchmal Laute (gemessen bis 19 dB über der Vorlage): dort höchstens so laut
    wie die Vorlage an derselben Stelle; echte Atmer bleiben."""
    level = _level(y)
    n = min(len(level), len(src["level"]))
    over = (level[:n] - np.percentile(level, 95)) - (src["level"][:n] - np.percentile(src["level"], 95)) - 3
    outside = np.ones(n, bool)
    for a, b in lines:
        outside[max(0, a - 6): b + 10] = False
    cut = np.where(outside, np.clip(over, 0, 40), 0.0)
    if not cut.any():
        return y
    w = np.hanning(9)
    cut = np.convolve(np.lib.stride_tricks.sliding_window_view(np.pad(cut, 3), 7).max(axis=1), w / w.sum(), "same")
    for a, b in lines:  # der Gesang selbst bleibt unberührt
        cut[a:b] = 0.0
    return (y * 10 ** (-np.interp(np.arange(len(y)), np.arange(n) * HOP, cut) / 20)).astype(np.float32)


def cmd_pick(s: dict[str, Any]) -> dict[str, Any]:
    src = np.load(s["npz"])
    waves = [_read(p["file"], F0_SR) for p in s["takes"]]
    lines = _lines(src["level"])
    length = min(len(w) for w in waves)
    if not lines or len(waves) == 1:  # nichts zu wählen
        _write(s["dst"], _quiet_gaps(waves[0][:length], src, lines) if lines else waves[0][:length], F0_SR)
        return {"lines": len(lines), "chosen": [0] * len(lines), "mark": None}
    takes = [np.load(p["npz"]) for p in s["takes"]]
    loud = [float(np.percentile(k["level"], 95)) for k in takes]
    marks = np.stack([_marks(src, k, lines, float(s["shift"])) for k in takes])
    best = marks.argmin(axis=0)
    borders = [0] + [int((lines[i][1] + lines[i + 1][0]) / 2 * HOP) for i in range(len(lines) - 1)] + [length]
    out = np.zeros(length, np.float32)
    fade = int(0.03 * F0_SR)
    for z, i in enumerate(best):
        a, b = min(borders[z], length), min(borders[z + 1], length)
        lo, hi = max(0, a - fade // 2), min(length, b + fade // 2)
        if hi - lo < 2 * fade:
            fade_here = max(1, (hi - lo) // 2)
        else:
            fade_here = fade
        w = np.ones(hi - lo, np.float32)
        if a > 0:
            w[:fade_here] = np.sin(np.linspace(0, np.pi / 2, fade_here)) ** 2
        if b < length:
            w[-fade_here:] = np.cos(np.linspace(0, np.pi / 2, fade_here)) ** 2
        out[lo:hi] += waves[i][lo:hi] * 10 ** ((float(np.median(loud)) - loud[i]) / 20) * w
    _write(s["dst"], _quiet_gaps(out, src, lines), F0_SR)
    weight = [b - a for a, b in lines]
    return {"lines": len(lines), "chosen": best.tolist(), "mark": round(float(np.average(marks.min(axis=0), weights=weight)), 3),
            "mark_single": round(float(np.mean([np.average(m, weights=weight) for m in marks])), 3)}


# --------------------------------------------------------------------------------------------- Mischen

def _follow(x: np.ndarray, attack: float, release: float) -> np.ndarray:
    """Hüllkurve mit Anstieg und Rückkehr (Sekunden) auf 1-ms-Raster."""
    a, r = math.exp(-0.001 / attack), math.exp(-0.001 / release)
    out = np.zeros(len(x))
    now = 0.0
    for i, v in enumerate(x):
        now = v + (a if v > now else r) * (now - v)
        out[i] = now
    return out


def _bell(x: np.ndarray, freq: float, gain_db: float, q: float) -> np.ndarray:
    from scipy.signal import sosfilt
    amp = 10 ** (gain_db / 40)
    w = 2 * np.pi * freq / SR
    al, c = np.sin(w) / (2 * q), np.cos(w)
    a0 = 1 + al / amp
    return sosfilt(np.array([[(1 + al * amp) / a0, -2 * c / a0, (1 - al * amp) / a0, 1, -2 * c / a0, (1 - al / amp) / a0]]), x)


def _finish(x: np.ndarray, target: float, dst: str) -> dict[str, Any]:
    """Auf target LUFS bringen, Spitzen bis −1,5 dB begrenzen, als FLAC (24 bit) schreiben. x: [Proben, Kanäle]"""
    from comfy_nodes import nvai_audio
    y = x.T.astype(np.float32)
    have = nvai_audio.loudness(y, SR)
    if have > -69:
        y = y * 10 ** ((target - have) / 20)
    y, down = nvai_audio.limit(y, SR, -1.5, 5.0, 60.0)
    _write(dst, y.T, SR, "PCM_24")
    return {"lufs": round(nvai_audio.loudness(y, SR), 1), "limited_db": round(down, 1)}


def cmd_mix(s: dict[str, Any]) -> dict[str, Any]:
    """Stimme als Leadgesang: Klangregler, Kompressor, kurzer Raum und ein leises Echo im Takt; während sie singt, geht die
    Begleitung in ihrem Bereich etwas zurück. voice_db: lauter oder leiser als die Vorgabe, room: 0 trocken, 1 Vorgabe."""
    import soundfile as sf
    from scipy.signal import butter, fftconvolve, sosfilt, sosfiltfilt
    v = _read(s["voice"], SR)
    total = int(round(float(s["seconds"]) * SR))
    v = np.pad(v, (0, max(0, total - len(v))))[:total].astype(np.float64)
    target = min(-12.0, max(-16.0, float(s.get("lufs") if s.get("lufs") is not None else -14.0)))
    if not s.get("backing"):  # nur Gesang: ohne Raum und Klangregler zurück, so laut wie die Vorlage
        return {**_finish(v[:, None], target, s["dst"]), "voice_db": None}
    b, _ = sf.read(str(s["backing"]), dtype="float64", always_2d=True)
    n = min(len(v), len(b))
    v, b = v[:n], b[:n] if b.shape[1] == 2 else np.repeat(b[:n], 2, axis=1)

    def envelope(x: np.ndarray) -> np.ndarray:
        return np.sqrt(np.convolve(x ** 2, np.ones(480) / 480, "same") + 1e-12)[::48]

    def full(e: np.ndarray) -> np.ndarray:
        return np.interp(np.arange(n), np.arange(len(e)) * 48, e)

    def db(x: np.ndarray) -> float:
        return float(20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9))

    progress(0.1, L("mischt die Stimme in die Begleitung", "mixing the voice into the backing"))
    v = sosfilt(butter(3, 75, "highpass", fs=SR, output="sos"), v)
    for freq, gain, q in ((280, -2.5, 1.0), (2800, 4.0, 0.8), (5200, 3.0, 0.9), (9500, 2.0, 0.8)):
        v = _bell(v, freq, gain, q)
    e = 20 * np.log10(envelope(v))
    over = np.clip(e - (np.percentile(e, 95) - 16), 0, None) * (1 - 1 / 3.0)  # Kompressor 3:1
    v = v * full(10 ** (-_follow(over, 0.004, 0.12) / 20))
    sings = envelope(v) > math.sqrt(float(np.mean(v ** 2))) * 0.25
    mask = np.pad(np.repeat(sings, 48)[:n], (0, max(0, n - 48 * len(sings))))
    if not mask.any():
        raise SystemExit(L("In der Umwandlung ist kein Gesang zu hören.", "No singing can be heard in the conversion."))
    progress(0.35)
    room = max(0.0, min(2.0, float(s.get("room") if s.get("room") is not None else 1.0)))
    wet = np.zeros((n, 2))
    if room > 0:
        rng = np.random.default_rng(3)
        t = np.arange(int(1.1 * SR)) / SR
        ir = np.stack([rng.standard_normal(len(t)) * 10 ** (-3 * t) for _ in range(2)], 1)
        ir[: int(0.018 * SR)] = 0
        ir = sosfilt(butter(2, [250, 6500], "bandpass", fs=SR, output="sos"), ir, axis=0)
        ir /= np.sqrt((ir ** 2).sum(0))
        wet += room * 10 ** (-17 / 20) * np.stack([fftconvolve(v, ir[:, k])[:n] for k in (0, 1)], 1)
        beat = float(s.get("beat_s") or 0.48)
        while beat > 0.72:
            beat /= 2
        while beat < 0.36:
            beat *= 2
        d = int(beat / 2 * SR)  # Achtel, links dann rechts
        echo = np.zeros((n, 2))
        if n > 2 * d:
            echo[d:, 0] = v[:-d]
            echo[2 * d:, 1] = v[: -2 * d] * 0.6
        wet += room * 10 ** (-22 / 20) * sosfilt(butter(2, [300, 4500], "bandpass", fs=SR, output="sos"), echo, axis=0)
    progress(0.6)
    level = -2.0 + float(s.get("voice_db") or 0.0)  # trockene Stimme gegen die Begleitung, während sie singt
    voice = 10 ** ((db(b[mask].mean(1)) + level - db(v[mask])) / 20) * (v[:, None] + wet)
    middle = sosfiltfilt(butter(2, [300, 4500], "bandpass", fs=SR, output="sos"), b, axis=0)
    down = full(_follow(sings * 1.0, 0.03, 0.25)) * (1 - 10 ** (-3.5 / 20))
    backing = b - middle * down[:, None]
    progress(0.8, L("schreibt das Lied", "writing the song"))
    out = {**_finish(voice + backing, target, s["dst"]), "voice_db": round(db(voice.mean(1)[mask]) - db(backing.mean(1)[mask]), 1)}
    if s.get("voice_out"):
        peak = float(np.abs(voice).max())
        _write(s["voice_out"], (voice / max(1.0, peak / 0.89)).astype(np.float32), SR, "PCM_24")
    if s.get("backing_out"):
        _write(s["backing_out"], (b / max(1.0, float(np.abs(b).max()))).astype(np.float32), SR, "PCM_24")
    return out


COMMANDS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "song": cmd_song, "voice": cmd_voice, "rate": cmd_rate, "apart": cmd_apart, "vocals": cmd_vocals, "split": cmd_split, "join": cmd_join,
    "measure": cmd_measure, "pick": cmd_pick, "mix": cmd_mix,
}


def main() -> None:
    settings = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    at.set_lang(settings.get("lang"))
    t0 = time.time()
    try:
        result = COMMANDS[sys.argv[1]](settings)
    except SystemExit as e:
        emit(error=str(e))
        raise SystemExit(2) from None
    result["seconds_used"] = round(time.time() - t0, 2)
    emit(result=result)


if __name__ == "__main__":
    main()
