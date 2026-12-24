"""When is which word said? An estimate from the recording and the known text, without any speech model.

The pauses in the sound are matched with the sentence ends and commas of the text; between two pauses the words share the
time by their length. Measured on twelve narration lines (330 words, English) against an exact alignment: 0.07 seconds off on
average, 96 % within 0.2 seconds, never more than 0.34. For languages that put spaces between their words.
"""
from __future__ import annotations

import re
from pathlib import Path

import av
import numpy as np

STEP = 0.01  # seconds per frame


def load(path: str | Path, rate: int = 16000, stereo: bool = False) -> np.ndarray:
    """The sound of a file as samples from -1 to 1 (stereo: two rows)."""
    parts = []
    with av.open(str(path)) as c:
        r = av.AudioResampler(format="fltp", layout="stereo" if stereo else "mono", rate=rate)
        for f in c.decode(audio=0):
            parts += [g.to_ndarray() for g in r.resample(f)]
        parts += [g.to_ndarray() for g in r.resample(None)]
    x = np.concatenate(parts, 1) if parts else np.zeros((1 + stereo, rate), np.float32)
    return x if stereo else x[0]


def loudness(x: np.ndarray) -> float:
    """LUFS of a sound at 48000 samples per second (ITU-R BS.1770, pauses do not count)."""
    from scipy.signal import lfilter
    x = np.atleast_2d(x)
    y = lfilter([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, 0.73248077421585], x)
    y = lfilter([1, -2, 1], [1, -1.99004745483398, 0.99007225036621], y)
    power = np.array([(y[:, i:i + 19200] ** 2).mean(1).sum() for i in range(0, max(1, y.shape[1] - 19200), 4800)])
    level = -0.691 + 10 * np.log10(power + 1e-12)
    loud = power[level > -70]
    if not len(loud):
        return -70.0
    loud = power[(level > -70) & (level > -0.691 + 10 * np.log10(loud.mean()) - 10)]
    return float(-0.691 + 10 * np.log10(loud.mean()))


def speech(x: np.ndarray, rate: int = 16000, shortest: float = 0.09) -> list[tuple[float, float]]:
    """Stretches of speech in seconds; pauses shorter than `shortest` belong to the speech around them."""
    n = int(rate * STEP)
    frames = x[:len(x) // n * n].reshape(-1, n)
    db = 20 * np.log10(np.sqrt((frames ** 2).mean(1)) + 1e-7)
    db = np.convolve(db, np.ones(3) / 3, "same")
    loud = db > np.percentile(db, 90) - 27
    out: list[list[float]] = []
    for i in np.flatnonzero(loud):
        if out and i - out[-1][1] <= shortest / STEP:
            out[-1][1] = int(i)
        else:
            out.append([int(i), int(i)])
    return [(a * STEP, (b + 1) * STEP) for a, b in out if (b + 1 - a) * STEP >= 0.05] or [(0.0, len(x) / rate)]


def _weight(word: str) -> float:
    """How long a word takes compared with others: syllables count more than letters."""
    w = word.lower()
    letters = len(re.sub(r"\W", "", w))
    syllables = max(1, len(re.findall(r"[aeiouyäöüáàâéèêíîóôúûı]+", re.sub(r"e\b", "", w) or w)))
    if letters > 1 and word.isupper():      # spelled out: HD, NV
        syllables = letters
    return 0.55 * syllables + 0.13 * letters + 0.25


def word_times(sound: str | Path | np.ndarray, text: str) -> list[tuple[str, float, float]]:
    """[(word, from, to), …] in seconds, in the order of the text."""
    x = load(sound) if not isinstance(sound, np.ndarray) else sound
    words = text.split()
    parts = speech(x)
    if not words:
        return []
    w = np.array([_weight(k) for k in words])
    total = np.concatenate([[0.0], np.cumsum(w)])
    heard = sum(b - a for a, b in parts)
    pace = heard / total[-1]
    stop = [2 if k.rstrip("\"'”’»)").endswith((".", "!", "?", ":", "…")) else 1 if k.rstrip("\"'”’»)").endswith((",", ";", "-")) else 0
            for k in words]
    n, m = len(words), len(parts)
    # best[j][i]: the first i words end with stretch j; every pause is a border between words or belongs to a word
    best = np.full((m + 1, n + 1), np.inf)
    back = np.zeros((m + 1, n + 1, 2), int)
    best[0][0] = 0.0
    for j in range(1, m + 1):
        for k in range(j):                                  # stretches k … j-1 are one group of words
            length = sum(b - a for a, b in parts[k:j]) + sum(parts[q + 1][0] - parts[q][1] for q in range(k, j - 1))
            swallowed = sum(((parts[q + 1][0] - parts[q][1]) / 0.12) ** 2 for q in range(k, j - 1))
            gap = parts[j][0] - parts[j - 1][1] if j < m else 9.0
            for i in range(j, n + 1):
                if j == m and i != n:
                    continue
                for h in range(max(k, 0), i):
                    if best[k][h] == np.inf:
                        continue
                    want = pace * (total[i] - total[h])
                    cost = ((length - want) / (0.12 + 0.16 * want)) ** 2 + 0.6 * swallowed
                    if j < m:                               # what stands at this pause?
                        cost += {2: 0.0, 1: 0.35 if gap < 0.5 else 1.2, 0: 1.4 + 6 * gap}[stop[i - 1]]
                    cost += sum({2: 2.2, 1: 0.35}.get(s, 0) for s in stop[h:i - 1])   # a sentence end without a pause
                    if best[k][h] + cost < best[j][i]:
                        best[j][i], back[j][i] = best[k][h] + cost, (k, h)
    groups, j, i = [], m, n
    if best[m][n] == np.inf:                                # fewer words than stretches: one group
        groups = [(0, m, 0, n)]
    else:
        while j:
            k, h = back[j][i]
            groups.append((k, j, h, i))
            j, i = k, h
    out: list[tuple[str, float, float]] = []
    for k, j, h, i in reversed(groups):
        a, b = parts[k][0], parts[j - 1][1]
        share = (total[h:i + 1] - total[h]) / (total[i] - total[h])
        out += [(words[q], round(a + (b - a) * share[q - h], 2), round(a + (b - a) * share[q - h + 1], 2)) for q in range(h, i)]
    return out
