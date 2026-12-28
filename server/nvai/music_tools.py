"""Werkzeuge fürs Musikvideo (seit 1.9.3; erprobt im Music Clip „Hanging Eleven“, notizen/musikclip-ablauf.md).
Läuft im Python von ComfyUI (numpy, PyAV), nicht im Server. Ausgabe: eine JSON-Zeile auf stdout.

  excerpt <song> <ziel.wav> <start_s> <dauer_s>
      Ausschnitt des Songs als WAV (48 kHz, Stereo). Beginnt er vor dem Songanfang, kommt vorn Stille dazu, endet er
      nach dem Songende, hinten. Für „Lippensynchron zum Song“: LTX-2.5 bekommt den Ausschnitt samt Vorlauf als Ton und
      bewegt Lippen, Hände und Schnitt dazu.
  sync <auftrag.json>
      Einstieg je Clip aus seinem eigenen Ton messen: LTX-2.5 baut den vorgegebenen Song im Clip nach (im Music Clip
      Treffer 0,99 gegen das Original), sein Ton gegen den Song auf der Zeitleiste zeigt den Versatz. log-Mel-Spektren
      (16 kHz, Schritt 5 ms, je Bild normiert), bester Versatz ±1 s; kurze Stücke (unter 1,5 s) über den ganzen Take.
      Auftrag: {"song": Pfad, "song_start_s", "song_in_s", "song_speed", "clips": [{"id", "path", "start_s", "in_s",
      "out_s"}]}. Antwort je Clip: lag_s (> 0: der Clip ist dem Song voraus), score, second, in_correct_s.
  analyze <song>
      Tempo, Schläge und Takte (4/4) aus der Einsatzkurve (spektraler Fluss): Dauer, BPM (mit halbem und doppeltem
      Tempo zur Wahl), Schlag- und Taktlänge, erste Eins, Liste der Schläge und Takte."""
import json
import sys
import wave
from pathlib import Path

import numpy as np

SR = 16000
HOP = 80          # 5 ms
NFFT = 1024
MELS = 64
SEARCH_S = 1.0


def decode(path: str, sr: int, channels: int = 1) -> np.ndarray:
    """Ton einer Datei als float32, `channels` 1 (Länge n) oder 2 (n × 2); ohne Tonspur leer."""
    import av
    chunks: list[np.ndarray] = []
    with av.open(str(path)) as c:
        if not c.streams.audio:
            return np.zeros((0,) if channels == 1 else (0, 2), np.float32)
        st = c.streams.audio[0]
        res = av.AudioResampler(format="flt", layout="mono" if channels == 1 else "stereo", rate=sr)
        for frame in c.decode(st):
            for f in res.resample(frame):
                chunks.append(f.to_ndarray().reshape(-1))
        try:
            for f in res.resample(None):
                chunks.append(f.to_ndarray().reshape(-1))
        except Exception:  # noqa: BLE001 - ältere PyAV ohne Leeren
            pass
    x = np.concatenate(chunks).astype(np.float32) if chunks else np.zeros(0, np.float32)
    return x if channels == 1 else x[: len(x) // 2 * 2].reshape(-1, 2)


def excerpt(song: str, out: str, start_s: float, dur_s: float) -> dict:
    sr = 48000
    x = decode(song, sr, 2)
    a = int(round(start_s * sr))
    n = max(1, int(round(dur_s * sr)))
    pad_front = max(0, -a)
    part = x[max(0, a): max(0, a) + n - pad_front]
    y = np.zeros((n, 2), np.float32)
    y[pad_front: pad_front + len(part)] = part
    pcm = (np.clip(y, -1.0, 1.0) * 32767.0).astype("<i2")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return {"out": str(out), "duration_s": round(n / sr, 4), "silence_front_s": round(pad_front / sr, 4),
            "song_duration_s": round(len(x) / sr, 3)}


def _mel_bank() -> np.ndarray:
    def hz2mel(f):
        return 2595 * np.log10(1 + f / 700)

    def mel2hz(m):
        return 700 * (10 ** (m / 2595) - 1)
    pts = mel2hz(np.linspace(hz2mel(40), hz2mel(7600), MELS + 2))
    bins = np.floor((NFFT + 1) * pts / SR).astype(int)
    fb = np.zeros((MELS, NFFT // 2 + 1), dtype=np.float32)
    for i in range(MELS):
        a, b, c = bins[i], bins[i + 1], bins[i + 2]
        for k in range(a, b):
            fb[i, k] = (k - a) / max(1, b - a)
        for k in range(b, c):
            fb[i, k] = (c - k) / max(1, c - b)
    return fb


def logmel(x: np.ndarray) -> np.ndarray:
    """Frames × Mels, je Frame mittelwertfrei und normiert: nur die Klangform zählt, nicht die Lautstärke."""
    fb, win = _mel_bank(), np.hanning(NFFT).astype(np.float32)
    if len(x) < NFFT:
        x = np.pad(x, (0, NFFT - len(x)))
    n = 1 + (len(x) - NFFT) // HOP
    idx = np.arange(NFFT)[None, :] + HOP * np.arange(n)[:, None]
    spec = np.abs(np.fft.rfft(x[idx] * win, axis=1)) ** 2
    m = np.log(spec @ fb.T + 1e-8)
    m -= m.mean(axis=1, keepdims=True)
    m /= np.linalg.norm(m, axis=1, keepdims=True) + 1e-8
    return m


def best_lag(clip_m: np.ndarray, song_m: np.ndarray, song_at0: int) -> tuple[float, float, float]:
    """Bester Versatz (s) des Clip-Stücks gegen den Song um `song_at0` (Song-Frame, der zum ersten Clip-Frame laut
    Zeitleiste spielt), dazu Treffer und zweitbester Gipfel außerhalb ±60 ms (Takt-Wiederholungen)."""
    r = int(SEARCH_S * SR / HOP)
    scores = np.full(2 * r + 1, -1.0)
    for k, lag in enumerate(range(-r, r + 1)):
        a = song_at0 + lag
        if a < 0 or a + len(clip_m) > len(song_m):
            continue
        scores[k] = float(np.mean(np.sum(clip_m * song_m[a:a + len(clip_m)], axis=1)))
    i = int(np.argmax(scores))
    mask = np.abs(np.arange(len(scores)) - i) > int(0.06 * SR / HOP)
    second = float(np.max(scores[mask])) if mask.any() else -1.0
    return (i - r) * HOP / SR, float(scores[i]), second


def sync(job_path: str) -> dict:
    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    song = decode(job["song"], SR)
    song_m = logmel(song)
    speed = float(job.get("song_speed") or 1.0)
    out = {}
    for c in job["clips"]:
        song_now = float(job["song_in_s"]) + (float(c["start_s"]) - float(job["song_start_s"])) * speed
        # Der Clip beginnt vor dem Song oder kurz nach dessen Anfang (die erste Szene eines Musikvideos): erst so weit im
        # Song messen, dass auch ein Versatz nach vorn (SEARCH_S) noch im Song liegt. Bis 1.13.0 blieb er unter 0,3 s ganz
        # außen vor und nach einem Verschieben des Songs als Einziger daneben
        length = float(c["out_s"]) - float(c["in_s"])
        skip_s = max(0.0, 0.3 + SEARCH_S - song_now)
        if length - skip_s < 1.5:
            skip_s = max(0.0, 0.3 - song_now)
        if skip_s > 0 and length - skip_s < 1.0:
            out[c["id"]] = {"skip": "before_song"}
            continue
        song_now += skip_s
        x = decode(c["path"], SR)
        if len(x) < SR * 0.3 or float(np.sqrt(np.mean(x ** 2))) < 1e-4:
            out[c["id"]] = {"skip": "no_sound"}
            continue
        cm = logmel(x)
        i_s, o_s = float(c["in_s"]), float(c["out_s"])
        f0, f1 = int((i_s + skip_s) * SR / HOP), min(len(cm), int(o_s * SR / HOP))
        whole = f1 - f0 < int(1.5 * SR / HOP)
        if whole:  # kurzes Stück im Schnitt: über den ganzen Take messen (gleiche Zuordnung, nur mehr Ton)
            g0 = int(0.25 * SR / HOP)
            s0 = int(song_now * SR / HOP) - (f0 - g0)
            f0, f1 = g0, len(cm) - int(0.1 * SR / HOP)
        else:
            s0 = int(song_now * SR / HOP)
        if f1 - f0 < 20:
            out[c["id"]] = {"skip": "too_short"}
            continue
        lag, score, second = best_lag(cm[f0:f1], song_m, s0)
        double = False
        alt = float(c.get("alt_s") or 0.0)
        if alt > 0:
            # Take aus 1.9.3/1.9.4 mit doppeltem Vorlauf (studio._double_lead_s): Der Song liegt dort um den Vorlauf
            # (1,33 s) später als erwartet, außerhalb von ±SEARCH_S; zusätzlich um diesen Versatz suchen
            lag2, score2, second2 = best_lag(cm[f0:f1], song_m, s0 - int(round(alt * SR / HOP)))
            if score2 > score:
                lag, score, second, double = lag2 - alt, score2, second2, True
        out[c["id"]] = {"lag_s": round(lag, 3), "score": round(score, 3), "second": round(second, 3),
                        "in_s": round(i_s, 3), "in_correct_s": round(i_s - lag, 3), "whole_take": whole,
                        "double_lead": double}
    return {"clips": out}


def _comb(onset: np.ndarray, fps: float, period_s: float, phases: int = 32) -> tuple[float, float]:
    """Mittlere Einsatz-Stärke auf einem Schlag-Raster der Periode `period_s` bei der besten Phase: (Wert, Phase in
    Frames). Über den ganzen Song, deshalb genau genug für das Tempo (ein Raster, das um 1 % daneben liegt, trifft
    nach 50 Schlägen zwischen die Schläge)."""
    p = period_s * fps
    best, best_ph = -1.0, 0.0
    for ph in np.linspace(0, p, phases, endpoint=False):
        pos = np.round(np.arange(ph, len(onset) - 1, p)).astype(int)
        if not len(pos):
            continue
        val = float(onset[pos].mean())
        if val > best:
            best, best_ph = val, ph
    return best, best_ph


def analyze(song: str) -> dict:
    sr, n_fft, hop = 22050, 2048, 256
    x = decode(song, sr)
    dur = len(x) / sr
    if len(x) < n_fft * 4:
        return {"duration_s": round(dur, 3), "error": "too_short"}
    win = np.hanning(n_fft).astype(np.float32)
    n = 1 + (len(x) - n_fft) // hop
    spec = np.empty((n, n_fft // 2 + 1), np.float32)
    for a in range(0, n, 2048):  # stückweise, damit lange Songs den Speicher nicht sprengen
        b = min(n, a + 2048)
        idx = np.arange(n_fft)[None, :] + hop * np.arange(a, b)[:, None]
        spec[a:b] = np.abs(np.fft.rfft(x[idx] * win, axis=1))
    logs = np.log1p(10.0 * spec)
    flux = np.maximum(0.0, np.diff(logs, axis=0)).sum(axis=1)
    flux = np.concatenate([[0.0], flux])
    flux -= np.convolve(flux, np.ones(16) / 16, mode="same")  # örtlichen Mittelwert abziehen
    onset = np.maximum(flux, 0.0)
    onset /= onset.max() + 1e-9
    fps = sr / hop
    # Tempo: Autokorrelation der Einsatzkurve zwischen 60 und 200 BPM, leicht gewichtet um 120 BPM (log-normal)
    ac = np.correlate(onset, onset, mode="full")[len(onset) - 1:]
    lags = np.arange(len(ac))
    bpm_of = np.where(lags > 0, 60.0 * fps / np.maximum(lags, 1), 0.0)
    valid = (bpm_of >= 60) & (bpm_of <= 200)
    weight = np.exp(-0.5 * (np.log2(np.maximum(bpm_of, 1) / 120.0) / 1.0) ** 2)
    score = np.where(valid, ac * weight, -1.0)
    lag = int(np.argmax(score))
    # Feinabgleich zwischen den Nachbarn (parabolisch)
    if 1 <= lag < len(ac) - 1:
        y0, y1, y2 = ac[lag - 1], ac[lag], ac[lag + 1]
        den = y0 - 2 * y1 + y2
        frac = 0.5 * (y0 - y2) / den if abs(den) > 1e-12 else 0.0
    else:
        frac = 0.0
    period = (lag + frac) / fps
    # Feinsuche ±4 % in 0,05-%-Schritten über den ganzen Song (die Autokorrelation allein lag 3 % daneben)
    cands = period * np.linspace(0.96, 1.04, 161)
    vals = [_comb(onset, fps, pc, 24)[0] for pc in cands]
    period = float(cands[int(np.argmax(vals))])
    # Doppeltes Tempo, wenn die Zwischenschläge fast so stark sind wie die Schläge (schneller Rock, Punk)
    on_beat, ph = _comb(onset, fps, period, 48)
    mid = np.round(np.arange(ph + period * fps / 2, len(onset) - 1, period * fps)).astype(int)
    off_beat = float(onset[mid].mean()) if len(mid) else 0.0
    doubled = off_beat >= 0.7 * on_beat and 60.0 / period * 2 <= 220
    if doubled:
        period /= 2
    bpm = 60.0 / period
    # Phase: der Kamm aus Schlägen, der die meiste Einsatz-Energie trifft
    _, best_phase = _comb(onset, fps, period, 64)
    p_frames = period * fps
    beat_frames = np.arange(best_phase, len(onset), p_frames)
    # Fenster-Mitte: Bild i deckt i·hop bis i·hop + n_fft ab, ein Einsatz zählt in der Mitte (sonst 46 ms zu früh;
    # gegen den Beat-Tracker von librosa am Music-Clip-Song blieben danach rund 35 ms)
    beats = beat_frames / fps + n_fft / (2 * sr)
    # Eins: von vier möglichen Lagen die mit der meisten Tiefen-Energie (Bassdrum, Bass) auf den Schlägen
    low = spec[:, : max(2, int(150 * n_fft / sr))].sum(axis=1)
    low_at = low[np.clip(np.round(beat_frames).astype(int), 0, len(low) - 1)]
    k = int(np.argmax([low_at[j::4].mean() if len(low_at[j::4]) else 0.0 for j in range(4)]))
    downbeats = beats[k::4]
    # Raster für Schnittlängen: Takt oder halber/doppelter Takt, so dass eine Einheit 1 bis 2,2 s dauert (beim
    # halbierten Tempo ist der „Takt“ zwei echte Takte; Szenen von 4 bis 6 s sind dann zwei bis vier Einheiten)
    grid = 4 * period
    while grid > 2.2:
        grid /= 2
    while grid < 1.0:
        grid *= 2
    return {"duration_s": round(dur, 3), "bpm": round(bpm, 2), "doubled": bool(doubled),
            "off_beat_ratio": round(off_beat / max(on_beat, 1e-9), 2), "bpm_half": round(bpm / 2, 2),
            "bpm_double": round(bpm * 2, 2), "beat_s": round(period, 4), "bar_s": round(4 * period, 4),
            "grid_s": round(grid, 4),
            "first_beat_s": round(float(beats[0]), 3) if len(beats) else 0.0,
            "first_downbeat_s": round(float(downbeats[0]), 3) if len(downbeats) else 0.0,
            "beats": [round(float(b), 3) for b in beats[:4000]],
            "downbeats": [round(float(b), 3) for b in downbeats[:1000]]}


def main(argv: list[str]) -> None:
    cmd = argv[0]
    if cmd == "excerpt":
        res = excerpt(argv[1], argv[2], float(argv[3]), float(argv[4]))
    elif cmd == "sync":
        res = sync(argv[1])
    elif cmd == "analyze":
        res = analyze(argv[1])
    else:
        raise SystemExit(f"unknown command {cmd}")
    print(json.dumps(res))


if __name__ == "__main__":
    main(sys.argv[1:])
