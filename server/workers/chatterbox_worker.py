"""Chatterbox-Worker: Sprache aus Text mit einer Stimme aus einer Aufnahme, in 19 Sprachen (seit 1.9.8).

Chatterbox Multilingual V3 von Resemble AI (Code und Gewichte MIT): klont eine Stimme aus rund 10 s Aufnahme ohne
Training und spricht dabei die Sprachen, die Qwen3-TTS fehlen, vor allem Türkisch (ar, da, el, fi, hi, ms, nl, no, pl,
sv, sw, tr). Gemessen am 14.12.2026 (RTX 5060 Ti, PyTorch 2.14 aus ComfyUI): 3 s türkische Sprache in 4,7 s, Spitze
3,6 GB; Stimmähnlichkeit zum echten Sprecher 0,92-0,96 (WavLM-SV), so nah wie seine eigenen Aufnahmen untereinander
(0,93-0,99). Jede Ausgabe trägt das unhörbare Wasserzeichen Perth (Resemble AI, MIT): bleibt drin.

Läuft in einem EIGENEN venv und Prozess (external/chatterbox/.venv, Lock locks/chatterbox.lock), weil Chatterbox
transformers 5.2.0 und diffusers 0.29.0 pinnt. PyTorch kommt aus dem venv von ComfyUI (CHATTERBOX_TORCH_SITE hinten an
sys.path, wie bei Qwen3-TTS), der Code von Chatterbox und Perth unverändert aus external/chatterbox/code (Commits in
packaging/windows/build-setup.ps1). torchaudio 2.11.1 im eigenen venv läuft mit PyTorch 2.14 (Resample, kaldi.fbank,
Spectrogram geprüft); gespeichert wird mit soundfile (torchaudio.save bräuchte torchcodec).

Auf einer Radeon (seit 1.9.10, torch_guard.py): ohne MIOpen und ohne Flash-Attention, sonst scheiterte schon die
Stimmprobe im Sprecher-Encoder („miopenStatusUnknownError“). Kann die Karte trotzdem einen Schritt nicht rechnen oder
reicht ihr Speicher nicht, rechnet der Auftrag auf dem Prozessor weiter: gleiches Modell, gemessen 21 statt 5 s je Take
(6 Threads eines Ryzen 7 5700X); das Ergebnis trägt dann computed_on = "cpu" und den Grund.

Ablauf eines Auftrags:
1. Stimmprobe: aus der Aufnahme (Ton oder Video) das 10-s-Fenster mit dem meisten Sprechen, an einer Pause begonnen,
   auf -20 LUFS (Chatterbox nimmt für den Klang die ersten 10 s, für die Sprechweise die ersten 6 s). Oder der
   Ausschnitt ref_start_s..ref_end_s.
2. takes Takes mit seed, seed+1, ...; Ränder gekürzt, Spitze auf -1 dBFS.
3. Bewertung, wenn die Modelle da sind: Stimmähnlichkeit zur Stimmprobe (WavLM-base-plus-sv, das Maß aus der Messung)
   und die Wörter (Whisper large-v3 aus dem Bereich „Audio“). Takes mit falschen Wörtern (oft Namen) rutschen nach
   hinten, sonst zählt die Ähnlichkeit.

Dieses Modul importiert bewusst nichts aus `nvai`. Konfiguration aus der Umgebung:

    CHATTERBOX_PORT        Port (Standard 8204)
    CHATTERBOX_ROOT        external/chatterbox (darin code/)
    CHATTERBOX_TORCH_SITE  site-packages mit torch (das venv von ComfyUI)

Schnittstelle wie die anderen Worker: GET /health, POST /unload, POST /generate, POST /cancel (wirkt zwischen zwei
Takes; ein Take dauert wenige Sekunden).
"""
from __future__ import annotations

import gc
import os
import random
import re
import sys
import threading
import time
import traceback
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

PORT = int(os.environ.get("CHATTERBOX_PORT", "8204"))
ROOT = Path(os.environ.get("CHATTERBOX_ROOT") or Path(__file__).resolve().parent)
_code = ROOT / "code"
if _code.is_dir() and str(_code) not in sys.path:
    sys.path.insert(0, str(_code))  # vorn: der geprüfte Stand von Chatterbox und Perth
_torch_site = os.environ.get("CHATTERBOX_TORCH_SITE", "")
if _torch_site and Path(_torch_site).is_dir() and _torch_site not in sys.path:
    sys.path.append(_torch_site)  # hinten: eigene Pakete gehen vor

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import torch  # noqa: E402
from fastapi import FastAPI, HTTPException  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

import perth  # noqa: E402

if perth.PerthImplicitWatermarker is None:  # Perth schluckt Importfehler; ohne Wasserzeichen wird nicht gesprochen
    raise SystemExit("Perth-Wasserzeichen nicht ladbar (torchaudio?) - Chatterbox startet nicht ohne Wasserzeichen")

from chatterbox.mtl_tts import SUPPORTED_LANGUAGES, ChatterboxMultilingualTTS, Conditionals  # noqa: E402

import torch_guard  # noqa: E402  - liegt neben diesem Skript

app = FastAPI(title="NVAI-open Chatterbox-Worker")

_lock = threading.Lock()
_cancel = threading.Event()
_ui = {"lang": "en"}
torch_guard.report_errors(app, "chatterbox.log", lambda: _ui["lang"])
_model: ChatterboxMultilingualTTS | None = None
_model_path: str | None = None
_model_device: str | None = None
_cpu_reason: str | None = None  # gesetzt = dieser Prozess rechnet auf dem Prozessor, weil die Karte versagt hat
_default_conds: Conditionals | None = None
_load_s = 0.0
_sv: dict[str, Any] = {}    # path, extractor, model (WavLM-SV)
_asr: dict[str, Any] = {}   # path, processor, model (Whisper)

REF_WINDOW_S = 10.0         # Chatterbox nimmt für den Klang die ersten 10 s der Probe
REF_SCAN_MAX_S = 180.0      # so viel einer langen Aufnahme wird nach dem besten Fenster durchsucht
REF_LUFS = -20.0


class _Cancelled(Exception):
    pass


def _t(de: str, en: str) -> str:
    return de if _ui["lang"] == "de" else en


# ----------------------------------------------------------------------------------------------------- Modelle

def _device() -> str:
    if _cpu_reason is not None:
        return "cpu"
    if not torch.cuda.is_available():
        raise HTTPException(503, _t("Chatterbox braucht eine NVIDIA- oder AMD-Grafikkarte (CUDA/ROCm).",
                                    "Chatterbox needs an NVIDIA or AMD graphics card (CUDA/ROCm)."))
    return "cuda"


def _load(path: str) -> ChatterboxMultilingualTTS:
    global _model, _model_path, _model_device, _default_conds, _load_s
    if _model is not None and _model_path == path and _model_device == _device():
        return _model
    _unload_all()
    folder = Path(path)
    missing = [n for n in ("t3_mtl23ls_v3.safetensors", "s3gen.pt", "ve.pt", "conds.pt",
                           "grapheme_mtl_merged_expanded_v1.json") if not (folder / n).exists()]
    if missing:
        raise HTTPException(404, _t(f"Modellordner unvollständig: {path} (fehlt: {', '.join(missing)})",
                                    f"Model folder incomplete: {path} (missing: {', '.join(missing)})"))
    device = _device()
    if device == "cuda":
        torch_guard.prepare("chatterbox")
    t0 = time.time()
    model = ChatterboxMultilingualTTS.from_local(folder, device, t3_model="v3")
    _model, _model_path, _model_device, _load_s = model, path, device, time.time() - t0
    _default_conds = model.conds  # die eingebaute Stimme, wenn keine Aufnahme kommt
    print(f"[chatterbox] geladen in {_load_s:.1f} s ({device}): {path}", flush=True)
    return model


def _unload_all() -> None:
    global _model, _model_path, _model_device, _default_conds
    _model, _model_path, _model_device, _default_conds = None, None, None, None
    _sv.clear()
    _asr.clear()
    gc.collect()
    if torch.cuda.is_available():
        try:
            torch.cuda.empty_cache()
        except RuntimeError:  # nach einem schweren Fehler der Karte; der Prozessor rechnet trotzdem weiter
            traceback.print_exc()


def _seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed % (2**32))
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


# ---------------------------------------------------------------------------------------------------- Stimmprobe

def _decode(path: str, max_s: float) -> tuple[np.ndarray, int]:
    """Ton einer Datei als Mono-float32: WAV/FLAC/OGG per soundfile, Videos und MP3/AAC per PyAV aus dem venv von
    ComfyUI (liegt über CHATTERBOX_TORCH_SITE mit auf sys.path). Höchstens max_s Sekunden."""
    try:
        info = sf.info(path)
        frames = int(min(info.frames, max_s * info.samplerate))
        data, sr = sf.read(path, frames=frames, dtype="float32", always_2d=True)
        return data.mean(axis=1), int(sr)
    except Exception:  # noqa: BLE001 - soundfile kennt keine Videos und kein MP3/AAC
        pass
    import av  # noqa: PLC0415

    chunks: list[np.ndarray] = []
    with av.open(path) as container:
        if not container.streams.audio:
            raise HTTPException(422, _t("Die Aufnahme hat keine Tonspur.", "The recording has no audio track."))
        stream = container.streams.audio[0]
        sr = int(stream.rate or 24000)
        resampler = av.AudioResampler(format="flt", layout="mono", rate=sr)
        for frame in container.decode(stream):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
            if sum(c.shape[0] for c in chunks) > max_s * sr:
                break
    if not chunks:
        raise HTTPException(422, _t("Die Tonspur der Aufnahme ist leer.", "The audio track of the recording is empty."))
    return np.concatenate(chunks).astype(np.float32)[: int(max_s * sr)], sr


def _frame_levels(mono: np.ndarray, sr: int, hop_s: float = 0.02) -> tuple[np.ndarray, int]:
    hop = max(1, int(sr * hop_s))
    n = mono.shape[0] // hop
    frames = mono[: n * hop].reshape(n, hop)
    rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
    return 20 * np.log10(rms), hop


def _best_window(mono: np.ndarray, sr: int, length_s: float) -> tuple[float, float, float]:
    """Das Fenster mit dem meisten Sprechen: 20-ms-Rahmen über (lauteste 5 % - 30 dB) zählen als Sprache; das Fenster
    beginnt an einer Pause (Rahmen unter der Schwelle), damit kein Wort angeschnitten wird. Gibt (Start, Ende, Anteil
    Sprache) in Sekunden zurück."""
    db, hop = _frame_levels(mono, sr)
    if db.size == 0:
        return 0.0, mono.shape[0] / sr, 0.0
    voiced = db > (np.percentile(db, 95) - 30.0)
    win = int(length_s * sr / hop)
    if voiced.size <= win:
        return 0.0, mono.shape[0] / sr, float(voiced.mean())
    csum = np.concatenate([[0], np.cumsum(voiced)])
    scores = (csum[win:] - csum[:-win]) / win
    starts = np.nonzero(~voiced[: scores.size])[0]  # nur an einer Pause beginnen
    if starts.size == 0:
        starts = np.arange(scores.size)
    best = int(starts[np.argmax(scores[starts])])
    return best * hop / sr, (best + win) * hop / sr, float(scores[best])


def _prepare_reference(path: str, start: float | None, end: float | None, work: Path) -> tuple[str, dict[str, Any]]:
    import pyloudnorm  # noqa: PLC0415

    mono, sr = _decode(path, REF_SCAN_MAX_S if start is None else max(end or 0.0, start + REF_WINDOW_S) + 1.0)
    if mono.size < 2 * sr:
        raise HTTPException(422, _t("Die Aufnahme ist kürzer als zwei Sekunden; acht bis zehn Sekunden sind gut.",
                                    "The recording is shorter than two seconds; eight to ten seconds work well."))
    if start is not None:
        a = max(0.0, float(start))
        b = min(mono.shape[0] / sr, float(end) if end else a + REF_WINDOW_S)
        if b - a < 2.0:
            raise HTTPException(422, _t("Der Ausschnitt ist kürzer als zwei Sekunden.",
                                        "The excerpt is shorter than two seconds."))
        _, _, share = _best_window(mono[int(a * sr): int(b * sr)], sr, b - a)
        auto = False
    else:
        a, b, share = _best_window(mono, sr, REF_WINDOW_S)
        auto = True
    clip = mono[int(a * sr): int(b * sr)].astype(np.float32)
    meter = pyloudnorm.Meter(sr)
    try:
        loud = float(meter.integrated_loudness(clip))
        if np.isfinite(loud):
            clip = pyloudnorm.normalize.loudness(clip, loud, REF_LUFS)
    except ValueError:  # zu kurz für eine Lautheitsmessung
        pass
    peak = float(np.abs(clip).max())
    if peak > 0.99:
        clip = clip * (0.99 / peak)
    work.mkdir(parents=True, exist_ok=True)
    out = work / "chatterbox_reference.wav"
    sf.write(str(out), clip.astype(np.float32), sr, subtype="PCM_16", format="WAV")
    info = {"start_s": round(a, 2), "end_s": round(b, 2), "speech_share": round(share, 2), "auto": auto,
            "seconds_in_recording": round(mono.shape[0] / sr, 1)}
    if share < 0.6:
        info["warning"] = _t(
            "Wenig Sprache in der Stimmprobe (unter 60 %): einen Ausschnitt wählen, in dem die Person durchgehend "
            "spricht, ohne Musik und Geräusche.",
            "Little speech in the voice sample (under 60 %): pick an excerpt where the person talks throughout, "
            "without music or noise.")
    return str(out), info


# --------------------------------------------------------------------------------------------------- Bewertung

def _sv_embed(path_or_wav: Any, sr: int | None = None) -> torch.Tensor | None:
    if not _sv:
        return None
    import librosa  # noqa: PLC0415

    if isinstance(path_or_wav, str):
        y, _ = librosa.load(path_or_wav, sr=16000)
    else:
        y = librosa.resample(np.asarray(path_or_wav, dtype=np.float32), orig_sr=sr, target_sr=16000)
    with torch.no_grad():
        inputs = _sv["extractor"](y, sampling_rate=16000, return_tensors="pt").to(_sv["device"])
        e = _sv["model"](**inputs).embeddings[0].float()
    return torch.nn.functional.normalize(e, dim=-1)


def _load_sv(path: str | None) -> bool:
    if not path or not (Path(path) / "config.json").exists():
        return False
    if _sv.get("path") == path:
        return True
    from transformers import AutoFeatureExtractor, WavLMForXVector  # noqa: PLC0415

    device = _device()
    _sv.update(path=path, device=device, extractor=AutoFeatureExtractor.from_pretrained(path),
               model=WavLMForXVector.from_pretrained(path).to(device).eval())
    return True


def _load_asr(path: str | None) -> bool:
    if not path or not (Path(path) / "config.json").exists():
        return False
    if _asr.get("path") == path:
        return True
    from transformers import WhisperForConditionalGeneration, WhisperProcessor  # noqa: PLC0415

    device = _device()
    dtype = torch.float16 if device == "cuda" else torch.float32
    _asr.update(path=path, device=device, dtype=dtype, processor=WhisperProcessor.from_pretrained(path),
                model=WhisperForConditionalGeneration.from_pretrained(path, dtype=dtype).to(device).eval())
    return True


def _transcribe(wav: np.ndarray, sr: int, language: str) -> str:
    import librosa  # noqa: PLC0415

    y = librosa.resample(np.asarray(wav, dtype=np.float32), orig_sr=sr, target_sr=16000)
    proc, model = _asr["processor"], _asr["model"]
    feats = proc(y, sampling_rate=16000, return_tensors="pt").input_features.to(_asr["device"], _asr["dtype"])
    with torch.no_grad():
        ids = model.generate(feats, language=language, task="transcribe", max_new_tokens=220)
    return proc.batch_decode(ids, skip_special_tokens=True)[0].strip()


def _words(text: str) -> list[str]:
    """Wörter zum Vergleichen: ohne Satzzeichen und Akzente, klein (türkisches İ/ı wie i)."""
    text = text.replace("İ", "i").replace("I", "ı").casefold().replace("ı", "i")
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return re.findall(r"\w+", text)


def _word_errors(expected: str, heard: str) -> float:
    a, b = _words(expected), _words(heard)
    if not a:
        return 0.0
    sm = SequenceMatcher(a=a, b=b, autojunk=False)
    same = sum(block.size for block in sm.get_matching_blocks())
    return round(1.0 - same / max(len(a), len(b)), 3)


# ----------------------------------------------------------------------------------------------------- Ausgabe

def _tidy(wav: np.ndarray, sr: int, peak_dbfs: float) -> tuple[np.ndarray, float]:
    """Ränder kürzen und Pegel angleichen wie bei Qwen3-TTS: 20-ms-Fenster unter Spitze - 45 dB gelten als Stille;
    0,15 s Vorlauf und 0,3 s Nachlauf bleiben. Spitze auf peak_dbfs, höchstens +20 dB."""
    peak = float(np.abs(wav).max())
    if peak <= 0:
        return wav, 0.0
    win = max(1, sr // 50)
    floor = peak * 10 ** (-45 / 20)
    n = wav.shape[0]
    nwin = (n + win - 1) // win
    pad = np.zeros(nwin * win, dtype=np.float32)
    pad[:n] = np.abs(wav)
    loud = np.nonzero(pad.reshape(nwin, win).max(axis=1) >= floor)[0]
    if loud.size:
        start = max(0, int(loud[0] * win - 0.15 * sr))
        end = min(n, int((loud[-1] + 1) * win + 0.3 * sr))
        wav = wav[start:end]
    gain = min(10 ** (peak_dbfs / 20) / peak, 10.0)
    return (wav * gain).astype(np.float32), round(20 * float(np.log10(gain)), 2)


class GenerateRequest(BaseModel):
    model_path: str = Field(..., description="Ordner mit t3_mtl23ls_v3.safetensors, s3gen.pt, ve.pt, conds.pt")
    text: str = Field(..., min_length=1, max_length=1500)
    output_path: str = Field(..., description="Datei des ersten Takes; weitere bekommen _2, _3 ... angehängt")
    language: str = "en"
    ref_audio_path: str | None = Field(None, description="Aufnahme der Stimme (Ton oder Video); ohne: eingebaute Stimme")
    ref_start_s: float | None = Field(None, ge=0, description="Ausschnitt der Aufnahme; leer = bestes 10-s-Fenster")
    ref_end_s: float | None = Field(None, ge=0)
    work_dir: str | None = None
    seed: int | None = None
    takes: int = Field(1, ge=1, le=6)
    exaggeration: float = Field(0.5, ge=0.25, le=2.0, description="Ausdruck: 0,5 ruhig, 0,7 angespannt")
    cfg_weight: float = Field(0.5, ge=0.0, le=1.0, description="Bindung an die Stimmprobe/Tempo; 0,3 bei mehr Ausdruck")
    temperature: float = Field(0.8, gt=0.05, le=2.0)
    accent: str = Field("keep", description="keep: Akzent der Stimmprobe bleibt; remove: Aussprache wie ein Muttersprachler")
    sv_model_path: str | None = Field(None, description="WavLM-base-plus-sv: Ähnlichkeit je Take zur Stimmprobe")
    asr_model_path: str | None = Field(None, description="Whisper large-v3: Wörter je Take prüfen")
    peak_dbfs: float = Field(-1.0, le=0.0)
    lang: str = Field("en", description="Sprache der Meldungen (de/en)")


@app.get("/health")
def health() -> dict[str, Any]:
    info: dict[str, Any] = {
        "ok": True, "loaded": _model_path, "torch": torch.__version__, "cuda": torch.cuda.is_available(),
        "torch_from": str(Path(torch.__file__).parent.parent), "languages": sorted(SUPPORTED_LANGUAGES),
        "rank_model": _sv.get("path"), "asr_model": _asr.get("path"),
        "computes_on": _model_device, "cpu_reason": _cpu_reason, "radeon": torch_guard.state(),
    }
    if torch.cuda.is_available():
        info["device"] = torch.cuda.get_device_name(0)
        info["vram_allocated_mb"] = round(torch.cuda.memory_allocated() / 2**20)
    return info


@app.post("/unload")
def unload() -> dict[str, bool]:
    with _lock:
        _unload_all()
    return {"ok": True}


@app.post("/cancel")
def cancel() -> dict[str, bool]:
    _cancel.set()
    return {"ok": True}


def _without_accent(model: Any) -> Conditionals:
    """Akzent entfernen (seit 1.10.1): Die Sprechweise (Sprachtoken der Probe) kommt von der eingebauten Stimme, Klang und
    Sprecher-Merkmal bleiben die der Aufnahme. Messwerte: notizen/audio.md."""
    own, built_in = model.conds, _default_conds
    t3 = type(own.t3)(speaker_emb=own.t3.speaker_emb, cond_prompt_speech_tokens=built_in.t3.cond_prompt_speech_tokens,
                      emotion_adv=own.t3.emotion_adv).to(device=model.device)
    return Conditionals(t3, own.gen)


def _speak(req: GenerateRequest, language: str, seed: int) -> dict[str, Any]:
    """Laden, Stimmprobe, Takes und Bewertung auf dem Gerät, das gerade gilt (_device)."""
    model = _load(req.model_path)
    on_gpu = _model_device == "cuda"
    if on_gpu:
        torch.cuda.reset_peak_memory_stats()
    ref_info: dict[str, Any] | None = None
    ref_emb = None
    if req.ref_audio_path:
        if not Path(req.ref_audio_path).exists():
            raise HTTPException(422, _t(f"Aufnahme fehlt: {req.ref_audio_path}",
                                        f"Recording missing: {req.ref_audio_path}"))
        ref_path, ref_info = _prepare_reference(
            req.ref_audio_path, req.ref_start_s, req.ref_end_s,
            Path(req.work_dir or Path(req.output_path).parent / ".tts-ref"))
        model.prepare_conditionals(ref_path, exaggeration=req.exaggeration)
        if req.accent == "remove":
            model.conds = _without_accent(model)
        ranked = _load_sv(req.sv_model_path)
        ref_emb = _sv_embed(ref_path) if ranked else None
    else:
        model.conds = _default_conds
    check_words = _load_asr(req.asr_model_path)

    out0 = Path(req.output_path)
    out0.parent.mkdir(parents=True, exist_ok=True)
    takes: list[dict[str, Any]] = []
    t_all = time.time()
    for k in range(req.takes):
        if _cancel.is_set():
            raise _Cancelled()
        _seed(seed + k)
        t0 = time.time()
        wav_t = model.generate(req.text, language_id=language, exaggeration=req.exaggeration,
                               cfg_weight=req.cfg_weight, temperature=req.temperature)
        gen_s = time.time() - t0
        wav = wav_t.squeeze(0).detach().cpu().numpy().astype(np.float32)
        if wav.size == 0 or not np.isfinite(wav).all():
            raise HTTPException(500, _t("Das Modell lieferte keinen gültigen Ton.",
                                        "The model returned no valid audio."))
        wav, gain_db = _tidy(wav, model.sr, req.peak_dbfs)
        out = out0 if k == 0 else out0.with_name(f"{out0.stem}_{k + 1}{out0.suffix}")
        tmp = out.with_name(out.name + ".part")
        sf.write(str(tmp), wav, model.sr, subtype="PCM_16", format="WAV")
        os.replace(tmp, out)
        take: dict[str, Any] = {"output_path": str(out), "seed": seed + k, "gen_s": round(gen_s, 2),
                                "seconds": round(wav.shape[0] / model.sr, 3), "gain_db": gain_db}
        if ref_emb is not None:
            e = _sv_embed(wav, model.sr)
            take["similarity"] = round(float(e @ ref_emb), 3)
        if check_words:
            heard = _transcribe(wav, model.sr, language)
            take["heard"] = heard
            take["word_errors"] = _word_errors(req.text, heard)
            take["words_ok"] = take["word_errors"] <= 0.15
        takes.append(take)
        print(f"[chatterbox] {language} Take {k + 1}/{req.takes}: {take['seconds']:.1f} s Ton in "
              f"{gen_s:.1f} s, Ähnlichkeit {take.get('similarity')}, Wortfehler {take.get('word_errors')}",
              flush=True)
    # Reihenfolge: richtige Wörter vor falschen, dann die ähnlichste Stimme
    order = sorted(range(len(takes)), key=lambda i: (not takes[i].get("words_ok", True),
                                                      -(takes[i].get("similarity") or 0.0), i))
    ranked_takes = [takes[i] | {"rank": r + 1} for r, i in enumerate(order)]
    result: dict[str, Any] = {
        "takes": ranked_takes, "sample_rate": int(model.sr), "language": language, "seed": seed,
        "gen_s": round(time.time() - t_all, 2), "load_s": round(_load_s, 2),
        "ranked_by": [x for x, on in (("words", check_words), ("similarity", ref_emb is not None)) if on],
        "exaggeration": req.exaggeration, "cfg_weight": req.cfg_weight, "temperature": req.temperature,
        "watermark": "perth",
    }
    if ref_info is not None:
        result["reference"] = ref_info
        result["accent"] = req.accent
    if on_gpu:
        result["vram_peak_mb"] = round(torch.cuda.max_memory_allocated() / 2**20)
    else:
        result |= {"computed_on": "cpu", "computed_on_reason": _cpu_reason}
    return result


@app.post("/generate")
def generate(req: GenerateRequest) -> dict[str, Any]:
    global _cpu_reason
    with _lock:
        _ui["lang"] = "de" if req.lang == "de" else "en"
        _cancel.clear()
        language = req.language.lower()
        if language not in SUPPORTED_LANGUAGES:
            raise HTTPException(422, _t(f"Sprache nicht unterstützt: {req.language}. Möglich: "
                                        f"{', '.join(sorted(SUPPORTED_LANGUAGES))}",
                                        f"Language not supported: {req.language}. Possible: "
                                        f"{', '.join(sorted(SUPPORTED_LANGUAGES))}"))
        seed = req.seed if req.seed is not None else random.randrange(2**31)
        no_memory = False
        try:
            try:
                return _speak(req, language, seed)
            except RuntimeError as exc:
                if _cpu_reason is not None or not torch_guard.gpu_failed(exc):
                    raise
                traceback.print_exc()
                reason, no_memory = torch_guard.short(exc), isinstance(exc, torch.cuda.OutOfMemoryError)
            # Erst hier, nach dem except: So lange die Ausnahme lebt, hält sie das Modell auf der Karte fest
            _unload_all()
            _cpu_reason = reason
            print(f"[chatterbox] Die Grafikkarte konnte das nicht rechnen ({reason}); weiter auf dem Prozessor", flush=True)
            return _speak(req, language, seed)
        except _Cancelled:
            raise HTTPException(409, "abgebrochen") from None
        finally:
            _cancel.clear()
            if no_memory:  # nur gerade kein Platz auf der Karte: der nächste Auftrag versucht sie wieder
                _cpu_reason = None


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
