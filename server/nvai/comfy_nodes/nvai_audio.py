"""NVAI-opens eigene ComfyUI-Knoten fuer Audio. NVAI-open kopiert diese Datei beim Start von ComfyUI nach
custom_nodes/ (comfy._install_nodes); ComfyUI laedt sie wie jede andere Erweiterung.

NVAIAudioLimiter: Spitzenbegrenzer vor dem Speichern. ACE-Step 1.5 liefert ungemasterten Klang mit
Spitzen bis +5,7 dBFS (gemessen 23.10.2026); der MP3-Encoder schneidet alles ueber 0 dB hart ab, das
klingt verzerrt und schwingt im MP3 wieder ueber. Der Limiter senkt nur die Spitzen ueber der Grenze ab:
Er schaut `lookahead_ms` voraus, damit die Absenkung schon vor dem Ausschlag beginnt, und regelt danach
mit `release_ms` weich zurueck. Was unter der Grenze bleibt, geht unveraendert durch.

NVAIAudioLift: Mindestlautheit fuer erzeugten Videoton. LTX-2.5 setzt leise beschriebene Szenen sehr leise um, ueber
ComfyUI wie ueber stable-diffusion.cpp (gemessen 16.12.2026, Fuchs im Schnee mit Kraehe, 832 x 480, Seeds 7 und 8:
ComfyUI -44,7/-45,8 LUFS, sd.cpp -55,4/-35,3; Schmied und bellender Hund auf beiden Wegen -13 bis -20 LUFS). Ist ein
Stueck leiser als `min_lufs`, hebt der Knoten es als Ganzes an: um den Abstand, hoechstens `max_gain_db` und nur so
weit, dass die Spitzen unter `ceiling_db` bleiben. Keine Kompression, die Dynamik bleibt; Lauteres geht unveraendert
durch. Lautheit nach ITU-R BS.1770-4 (`loudness`, auch fuer video_tools.finish_video).
"""
from __future__ import annotations

import numpy as np

try:  # ComfyUI stellt torch bereit; zum Testen geht es auch ohne
    import torch
except ImportError:  # pragma: no cover
    torch = None

BLOCK = 32  # Proben je Block fuer die Pegelkurve (bei 48 kHz 0,67 ms)


def gain_curve(x: np.ndarray, sample_rate: int, ceiling_db: float = -1.0, lookahead_ms: float = 5.0,
               release_ms: float = 80.0) -> np.ndarray:
    """Verstaerkung je Probe (<= 1), mit der x ([Kanaele, Proben]) unter ceiling_db bleibt.

    Sie entsteht blockweise und wird zwischen den Blockmitten linear verteilt. Gewaehrleistet ist die
    Grenze so: Jeder Block nimmt das Minimum des Bedarfs von einem Block davor bis `lookahead` Bloecke
    danach, darueber ein gleitender Mittelwert gleicher Laenge (sanfter Einsatz; vor dem Anfang mit dem
    ersten Wert aufgefuellt, sonst kaeme eine Spitze in den ersten Millisekunden durch) und ein Minimum
    ueber die Nachbarbloecke (fuer die Verteilung zwischen den Mitten). Die Rueckkehr darf nur
    langsamer sein, nie schneller.
    """
    ceil = 10.0 ** (ceiling_db / 20.0)
    channels, n = x.shape
    nb = -(-n // BLOCK)
    env = np.abs(np.pad(x, ((0, 0), (0, nb * BLOCK - n)))).reshape(channels, nb, BLOCK).max(axis=(0, 2))
    # in float64: mit float32 verlor der Mittelwert an der fuenften Stelle, die Grenze wurde um
    # 0,0004 dB ueberschritten (gemessen)
    need = np.minimum(1.0, ceil / np.maximum(env.astype(np.float64), 1e-9))

    la = max(1, int(round(lookahead_ms * sample_rate / 1000.0 / BLOCK)))
    window = np.lib.stride_tricks.sliding_window_view
    # Minimum ueber [k-1, k+la]
    g1 = window(np.pad(need, (1, la), constant_values=1.0), la + 2).min(axis=1)
    # gleitender Mittelwert ueber [k-la, k]: an jedem Ausschlag p liegen alle beteiligten g1 <= need[p]
    g2 = window(np.pad(g1, (la, 0), mode="edge"), la + 1).mean(axis=1)
    # Minimum ueber die Nachbarbloecke, damit die lineare Verteilung zwischen den Mitten haelt
    g3 = window(np.pad(g2, (1, 1), constant_values=1.0), 3).min(axis=1)

    r = float(np.exp(-BLOCK / (release_ms / 1000.0 * sample_rate)))
    g = np.empty(nb, dtype=np.float64)
    prev = 1.0
    for k in range(nb):
        prev = min(g3[k], 1.0 - (1.0 - prev) * r)
        g[k] = prev
    centres = np.arange(nb) * BLOCK + BLOCK / 2.0
    return np.interp(np.arange(n), centres, g).astype(np.float32)


def limit(x: np.ndarray, sample_rate: int, ceiling_db: float = -1.0, lookahead_ms: float = 5.0,
          release_ms: float = 80.0) -> tuple[np.ndarray, float]:
    """Begrenzt x ([Kanaele, Proben], float) auf ceiling_db. Gibt (Ergebnis, staerkste Absenkung in dB).
    Zum Schluss eine harte Grenze als Sicherung; die Verstaerkungskurve haelt sie schon selbst ein."""
    ceil = 10.0 ** (ceiling_db / 20.0)
    x = np.asarray(x, dtype=np.float32)
    if x.shape[1] == 0 or float(np.abs(x).max()) <= ceil:
        return x.copy(), 0.0
    gain = gain_curve(x, sample_rate, ceiling_db, lookahead_ms, release_ms)
    y = np.clip(x * gain, -ceil, ceil)
    return y, float(20.0 * np.log10(max(float(gain.min()), 1e-9)))


def k_filter(rate: int) -> tuple[tuple[np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray]]:
    """K-Filter nach ITU-R BS.1770 als zwei Biquads (Hochregal, Hochpass) fuer jede Abtastrate, mit den Formeln von
    libebur128 (auch ffmpegs ebur128): bei 48 kHz ergeben sie die Koeffizienten der Norm."""
    f0, gain_db, q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    k = np.tan(np.pi * f0 / rate)
    vh = 10.0 ** (gain_db / 20.0)
    vb = vh ** 0.4996667741545416
    a0 = 1.0 + k / q + k * k
    shelf = (np.array([(vh + vb * k / q + k * k) / a0, 2.0 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0]),
             np.array([1.0, 2.0 * (k * k - 1.0) / a0, (1.0 - k / q + k * k) / a0]))
    f0, q = 38.13547087602444, 0.5003270373238773
    k = np.tan(np.pi * f0 / rate)
    a0 = 1.0 + k / q + k * k
    high_pass = (np.array([1.0, -2.0, 1.0]), np.array([1.0, 2.0 * (k * k - 1.0) / a0, (1.0 - k / q + k * k) / a0]))
    return shelf, high_pass


def _iir(b: np.ndarray, a: np.ndarray, x: np.ndarray) -> np.ndarray:
    """Biquad ueber die letzte Achse, Anfangszustand null (wie scipy.signal.lfilter)."""
    try:
        from scipy.signal import lfilter
    except ImportError:  # pragma: no cover - ComfyUI bringt scipy mit; ohne: dieselbe Antwort ueber die FFT
        # Die Pole liegen bei Radius <= 0,995: nach 65536 Proben ist die Impulsantwort auf e^-326 abgeklungen, die
        # zyklische Faltung gleicht dann der linearen
        n = x.shape[-1]
        m = 1 << int(np.ceil(np.log2(n + 65536)))
        z = np.exp(-2j * np.pi * np.arange(m // 2 + 1) / m)
        h = np.polyval(b[::-1], z) / np.polyval(a[::-1], z)
        return np.fft.irfft(np.fft.rfft(x, m, axis=-1) * h, m, axis=-1)[..., :n]
    return lfilter(b, a, x, axis=-1)


def loudness(x: np.ndarray, sample_rate: int) -> float:
    """Integrierte Lautheit von x ([Kanaele, Proben] oder [Proben]) nach ITU-R BS.1770-4: K-Filter, 400-ms-Bloecke mit
    75 % Ueberlappung, Gates -70 LUFS und -10 LU. Stille und Stuecke unter 400 ms geben -70."""
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 1:
        x = x[None]
    (b1, a1), (b2, a2) = k_filter(int(sample_rate))
    y = _iir(b2, a2, _iir(b1, a1, x))
    block, step = int(0.4 * sample_rate), int(0.1 * sample_rate)
    if y.shape[1] < block:
        return -70.0
    sq = np.cumsum(np.pad(y ** 2, ((0, 0), (1, 0))), axis=1)
    starts = np.arange(0, y.shape[1] - block + 1, step)
    power = ((sq[:, starts + block] - sq[:, starts]) / block).sum(axis=0)
    lk = -0.691 + 10.0 * np.log10(np.maximum(power, 1e-12))
    gated = power[lk > -70.0]
    if gated.size == 0:
        return -70.0
    relative = -0.691 + 10.0 * np.log10(gated.mean()) - 10.0
    final = power[(lk > -70.0) & (lk > relative)]
    return float(-0.691 + 10.0 * np.log10(final.mean())) if final.size else -70.0


def lift_quiet(x: np.ndarray, sample_rate: int, min_lufs: float = -23.0, ceiling_db: float = -2.5,
               max_gain_db: float = 36.0) -> tuple[np.ndarray, float, float]:
    """Hebt x ([Kanaele, Proben], float) als Ganzes an, wenn es leiser als min_lufs ist: um den Abstand, hoechstens
    max_gain_db und nur so weit, dass die Spitzen unter ceiling_db bleiben. Stille bleibt Stille. Gibt (Ergebnis,
    Anhebung in dB, Lautheit vorher in LUFS)."""
    x = np.asarray(x, dtype=np.float32)
    if x.size == 0:
        return x.copy(), 0.0, -70.0
    lufs = loudness(x, sample_rate)
    peak = float(np.abs(x).max())
    if lufs <= -70.0 or lufs >= min_lufs or peak <= 0.0:
        return x.copy(), 0.0, lufs
    gain_db = min(min_lufs - lufs, max_gain_db, ceiling_db - 20.0 * float(np.log10(peak)))
    if gain_db <= 0.0:
        return x.copy(), 0.0, lufs
    return x * np.float32(10.0 ** (gain_db / 20.0)), float(gain_db), lufs


class NVAIAudioLimiter:
    """Spitzenbegrenzer fuer AUDIO (siehe Moduldoku)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "audio": ("AUDIO",),
            "ceiling_db": ("FLOAT", {"default": -1.0, "min": -12.0, "max": 0.0, "step": 0.1}),
            "lookahead_ms": ("FLOAT", {"default": 5.0, "min": 0.5, "max": 50.0, "step": 0.5}),
            "release_ms": ("FLOAT", {"default": 80.0, "min": 5.0, "max": 2000.0, "step": 5.0}),
        }}

    RETURN_TYPES = ("AUDIO",)
    FUNCTION = "run"
    CATEGORY = "audio/NVAI-open"
    DESCRIPTION = "Begrenzt Spitzen auf ceiling_db, bevor gespeichert wird (NVAI-open)."

    def run(self, audio, ceiling_db, lookahead_ms, release_ms):
        wave = audio["waveform"]
        sr = int(audio["sample_rate"])
        out = []
        for item in wave:  # [Batch, Kanaele, Proben]
            y, _ = limit(item.float().cpu().numpy(), sr, ceiling_db, lookahead_ms, release_ms)
            out.append(torch.from_numpy(y).to(wave.dtype))
        return ({"waveform": torch.stack(out), "sample_rate": sr},)


class NVAIAudioLift:
    """Mindestlautheit fuer erzeugten Videoton (siehe Moduldoku und lift_quiet)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "audio": ("AUDIO",),
            "min_lufs": ("FLOAT", {"default": -23.0, "min": -60.0, "max": -10.0, "step": 0.5}),
            "ceiling_db": ("FLOAT", {"default": -2.5, "min": -12.0, "max": 0.0, "step": 0.1}),
            "max_gain_db": ("FLOAT", {"default": 36.0, "min": 0.0, "max": 60.0, "step": 1.0}),
        }}

    RETURN_TYPES = ("AUDIO",)
    FUNCTION = "run"
    CATEGORY = "audio/NVAI-open"
    DESCRIPTION = "Hebt leisen Ton als Ganzes auf eine Mindestlautheit an, ohne Kompression (NVAI-open)."

    def run(self, audio, min_lufs, ceiling_db, max_gain_db):
        wave = audio["waveform"]
        sr = int(audio["sample_rate"])
        out = []
        for item in wave:  # [Batch, Kanaele, Proben]
            y, _, _ = lift_quiet(item.float().cpu().numpy(), sr, min_lufs, ceiling_db, max_gain_db)
            out.append(torch.from_numpy(y).to(wave.dtype))
        return ({"waveform": torch.stack(out), "sample_rate": sr},)


NODE_CLASS_MAPPINGS = {"NVAIAudioLimiter": NVAIAudioLimiter, "NVAIAudioLift": NVAIAudioLift}
NODE_DISPLAY_NAME_MAPPINGS = {"NVAIAudioLimiter": "NVAI-open Audio Limiter", "NVAIAudioLift": "NVAI-open Audio Lift"}
