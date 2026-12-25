"""Gesang mit deiner Stimme (seit 1.11.0): ein Lied, neu gesungen mit der Stimme einer Aufnahme.

Melodie, Text, Betonung und Takt bleiben die des Liedes, der Stimmklang kommt aus der Aufnahme (gesprochen reicht). Ablauf:
Gesang und Begleitung trennen (Mel-Band RoFormer, MIT), Hall und Echo aus dem Gesang nehmen, die Stimme umwandeln
(SoulX-Singer-SVC, Apache-2.0), aus sechs Durchgängen je Gesangszeile den saubersten nehmen und neu mischen. Beide Modelle
rechnen über audio.cpp und Vulkan, also auf jeder Karte, und kommen in einem Download. Die Werkzeuge stehen in singing_tools.py.

Zwischenstände liegen in <Daten>/singing/<Lied>: Andere Lautstärke oder Raum mischt in Sekunden neu, eine andere Stimme braucht
keine neue Trennung, und ein abgebrochener Auftrag macht beim nächsten Durchgang weiter.

Gemessen auf einer RTX 5060 Ti mit einem englischen Rocksong (153 s): 6,5 min mit sechs Durchgängen, gut 2 min mit einem; ein
Durchgang 2,2 s Laden und 0,325 s je Sekunde Lied, 2,4 GB Grafikspeicher und 0,018 GB je Sekunde."""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import math
import shutil
import time
from pathlib import Path
from typing import Any

from . import audiocpp, cleanup, config, db, gpu, voices, workflows
from .i18n import t
from .schemas import Asset

MODEL_ID = "soulx-singer-svc"
REPO = "audio-cpp/SoulX-Singer-GGUF"
REV = "ded36295f789661e590e4bf6ad49a25470cf830d"
FILE = "SoulX-Singer-SVC-GGUF/soulx-singer-svc-q8_0.gguf"
WORKFLOW = "audiocpp_singing"
SPEC = "soulx_singer"                 # gibt es in audio.cpp seit 0.9.8
# Trennt Gesang und Begleitung: dieselben Gewichte wie Mel-RoFormer im Bereich „Audio“ (Ähnlichkeit 0,998, Unterschied −45 dB)
SEP_SPEC = "mel_band_roformer"
SEP_REPO, SEP_REV = "audio-cpp/audio.cpp-gguf", "b0cc520b36ebcf0434a97184224a670677379895"
SEP_FILE = "Mel-Band-RoFormer-GGUF/mel-band-roformer-f16.gguf"
SEP_RATE = 44100                      # die einzige Rate, die es nimmt
TOOL = Path(__file__).with_name("singing_tools.py")
CACHE = config.DATA_DIR / "singing"
CACHE_KEEP, CACHE_DAYS = 4, 14        # ein Lied belegt rund 2 MB je Sekunde
VERSION = 1                           # höher, wenn die Vorbereitung andere Ergebnisse gibt
MIN_SECONDS, MAX_SECONDS = 3.0, 600.0
PART_NAMES = {"voice": ("neue Stimme", "new voice"), "backing": ("Begleitung", "backing")}
PASSES = {"best": 6, "fast": 1}
FIRST_SEED = 11
GUIDANCE = 1.5
SHIFTS = {"original": 0, "octave_down": -12, "octave_up": 12}
SPEAK_TO_SING = 5                     # Halbtöne: Gesungen liegt eine Stimme meist etwas über dem Sprechen
# Gemessen (RTX 5060 Ti, 25.12.2026): Speicher und Zeit je Durchgang wachsen gerade mit der Länge
VRAM_BASE_GB, VRAM_PER_S = 2.4, 0.0183
PASS_LOAD_S, PASS_PER_S = 2.2, 0.325
SEP_LOAD_S, SEP_PER_S = 5.0, 0.1       # Trennen samt Umrechnen auf 44,1 kHz und zurück (das reine Trennen: 2 + 0,08 s je Sekunde Lied)
CPU_VOCALS_PER_S = 0.12               # Vorbereiten rechnet überall außer auf NVIDIA auf dem Prozessor (8 Threads, 32 s Lied: 7,7 s)
START_S = 5.0                         # Start des Auftrags und Einlesen, vor dem ersten Schritt

TESTED = ("Gemessen mit einem englischen Rocksong von 153 s (RTX 5060 Ti): 6,5 min mit sechs Durchgängen, gut 2 min mit einem, "
          "samt Trennen und Mischen")
TESTED_EN = ("Measured with an English rock song of 153 s (RTX 5060 Ti): 6.5 min with six passes, a good 2 min with one, separating "
             "and mixing included")

ENTRY: dict[str, Any] = {
    "id": MODEL_ID,
    "name": "SoulX-Singer SVC (Gesang mit deiner Stimme)",
    "kind": "singing",
    "family": "soulx_singer",
    "workflow": WORKFLOW,
    "files": [{"repo": REPO, "revision": REV, "file": FILE, "target": "audiocpp/SoulX-Singer-GGUF"},
              {"repo": SEP_REPO, "revision": SEP_REV, "file": SEP_FILE, "target": "audiocpp/Mel-Band-RoFormer-GGUF"}],
    "size_gb": 2.1,
    "vram_gb": 4,
    "license": "Apache-2.0",
    "commercial_ok": True,
    "best_for": "Ein Lied neu singen lassen, mit der Stimme einer Aufnahme",
    "description": (
        "SoulX-Singer von Soul AI Lab (2026) gibt einer Gesangsspur den Klang einer anderen Stimme: Melodie, Text, Betonung und "
        "Takt bleiben, die Stimme kommt aus einer kurzen Aufnahme, gesprochen reicht. NVAI-open trennt vorher Gesang und "
        "Begleitung, nimmt Hall und Echo weg, rechnet sechs Durchgänge, nimmt je Zeile den saubersten und mischt das Lied neu.\n\n"
        "Rechnet über audio.cpp und Vulkan auf jeder Karte. Am besten ist ein Lied mit einer führenden Stimme; Chöre und zweite "
        "Stimmen werden unsauber. Der Hersteller nennt Chinesisch, Englisch und Kantonesisch.\n\n" + TESTED + "."
    ),
    "pros": ["Deine Stimme singt, Melodie und Text bleiben", "Ein kurzer gesprochener Satz genügt als Vorlage",
             "Läuft auf jeder Karte über Vulkan, Apache-2.0"],
    "cons": ["Nur eine führende Stimme, Chöre werden unsauber", "Geprüft mit einem englischen Lied"],
    "features": {"max_seconds": MAX_SECONDS, "quality": ["best", "fast"], "recommended": {"quality": "best"}, "tested": TESTED},
}
MODELS: list[dict[str, Any]] = [ENTRY]

EN: dict[str, dict[str, Any]] = {
    MODEL_ID: {
        "name": "SoulX-Singer SVC (singing with your voice)",
        "best_for": "Have a song sung again with the voice from a recording",
        "description": (
            "SoulX-Singer by Soul AI Lab (2026) gives a vocal track the sound of another voice: melody, lyrics, phrasing and timing "
            "stay, the voice comes from a short recording, spoken is enough. NVAI-open first separates vocals and backing, removes "
            "reverb and echo, renders six passes, takes the cleanest one for every line and mixes the song again.\n\n"
            "Runs through audio.cpp and Vulkan on any card. A song with one lead voice works best; choirs and second voices come out "
            "unclean. The maker names Chinese, English and Cantonese.\n\n" + TESTED_EN + "."
        ),
        "pros": ["Your voice sings, melody and lyrics stay", "One short spoken sentence is enough as a sample",
                 "Runs on any card through Vulkan, Apache-2.0"],
        "cons": ["One lead voice only, choirs come out unclean", "Checked with one English song"],
        "features": {"tested": TESTED_EN},
    },
}


class SingingError(ValueError):
    """Was der Nutzer beheben kann; die Route macht daraus 422."""


# --------------------------------------------------------------------------------------------- Was fehlt noch?

def model_file(entry: dict[str, Any], n: int = 0) -> Path:
    """0 = SoulX-Singer (die Stimme), 1 = Mel-Band RoFormer (trennt Gesang und Begleitung)."""
    f = entry["files"][n]
    return config.COMFY_MODEL_DIR / f["target"] / workflows.file_name(f)


def needs() -> dict[str, Any]:
    """Fehlt vor dem ersten Lied noch das Modell? Stimme und Trennung kommen in einem Download; audio.cpp lädt der Auftrag selbst
    (58 MB, einmalig)."""
    from . import registry
    ready = registry.is_installed(registry.get_entry(MODEL_ID) or ENTRY)
    return {"ready": ready, "missing_gb": 0.0 if ready else ENTRY["size_gb"]}


def setup_jobs() -> list[Any]:
    """Laufender Download für den Gesang: Nach dem Neuladen der Seite steht er weiter da, ein zweiter Klick startet keinen neuen."""
    return [j for j in db.list_jobs(limit=50, kind="download", active=True) if ((j.params or {}).get("entry") or {}).get("id") == MODEL_ID]


def _shift_for(song_hz: float | None, voice_hz: float | None) -> int:
    """Automatische Tonlage: die Oktave, die der Stimme am nächsten liegt. Nur ganze Oktaven passen zur Begleitung."""
    if not song_hz or not voice_hz:
        return 0
    want = voice_hz * 2 ** (SPEAK_TO_SING / 12)
    return min((0, -12, 12), key=lambda s: (round(abs(12 * math.log2(song_hz * 2 ** (s / 12) / want)), 2), abs(s)))


def _part_seconds() -> float:
    """Wie lang ein Stück am Stück sein darf, damit es in den freien Grafikspeicher passt."""
    total = float(gpu.vram_gb() or 8.0)
    used = gpu.used_by_others_gb()
    free = total - (float(used) if used is not None else 1.0) - (0.4 if total <= 6 else 1.0)
    room = (free - VRAM_BASE_GB) / VRAM_PER_S
    if room < 15:
        raise RuntimeError(t(f"Zu wenig freier Grafikspeicher: Der Gesang braucht rund 3 GB, frei sind {max(0.0, free):.1f} GB. Andere "
                             "Programme schließen, die die Karte benutzen, und noch einmal starten.",
                             f"Not enough free graphics memory: the singing needs about 3 GB, {max(0.0, free):.1f} GB are free. Close "
                             "other programs that use the card and start again."))
    return min(MAX_SECONDS + 1, room)


def steps(seconds: float, passes: int, only: bool = False, prepared: bool = False, done: int = 0) -> dict[str, float]:
    """Sekunden je Schritt auf der Referenzkarte (gemessen), für den Balken und die Schätzung vorab. prepared: Trennen und
    Vorbereiten sind schon getan, done: so viele Durchgänge auch (Zwischenstand)."""
    return {"separate": 0.0 if only or prepared else SEP_LOAD_S + SEP_PER_S * seconds,
            "vocals": 0.0 if prepared else 4 + (0.1 if gpu.has_cuda() else CPU_VOCALS_PER_S) * seconds,
            "passes": (passes - done) * (PASS_LOAD_S + PASS_PER_S * seconds), "pick": 3 + 0.08 * seconds if passes > 1 else 2 + 0.01 * seconds, "mix": 2 + 0.06 * seconds}


def left(p: dict[str, Any], seconds: float) -> dict[str, float]:
    """Wie steps, aber ohne das, was von einem früheren Lauf schon daliegt: Eine andere Lautstärke mischt nur neu."""
    passes, only = PASSES.get(str(p.get("quality") or "best"), PASSES["best"]), bool(p.get("vocals_only"))
    separated, sung, done = False, None, 0
    with contextlib.suppress(SingingError, OSError):
        work = _work(_source(str(p.get("song_asset_id") or ""), "")[1], p)
        separated, sung = _ready(work, only)
        vdir = _voice_dir(work, _source(str(p.get("voice_asset_id") or ""), "")[1])
        vinfo = _load(vdir / "voice.json")
        if sung and vinfo:
            shift = _shift(p, sung, vinfo)
            done = sum((vdir / f"t{shift}_{FIRST_SEED + k}.wav").exists() for k in range(passes))
    return steps(seconds, passes, only or separated, bool(sung), done)


def needs_gpu(p: dict[str, Any]) -> bool:
    """Rechnet dieser Auftrag noch etwas auf der Karte? Andere Lautstärke oder Raum mischt nur auf dem Prozessor neu."""
    rest = left(p, 1.0)
    return any(rest[k] > 0 for k in ("separate", "vocals", "passes"))


def song_seconds(asset: Asset) -> float | None:
    """Länge eines Liedes: aus den Angaben, sonst aus der Datei."""
    meta = asset.meta or {}
    for key in ("seconds", "duration_s"):
        if isinstance(meta.get(key), (int, float)) and meta[key] > 0:
            return float(meta[key])
    from . import studio
    try:
        got = studio.probe(asset.id).get("duration")
        return studio.seconds(got) if got else None
    except (studio.StudioError, OSError, ValueError):
        return None


# --------------------------------------------------------------------------------------------- Zwischenstände

def _ready(work: Path, only: bool) -> tuple[bool, dict[str, Any] | None]:
    """(getrennt?, Angaben zur Gesangsspur) aus einem früheren Lauf. Ein Schritt zählt nur, wenn außer seiner Marke auch seine Dateien noch
    da sind: Aufräumprogramme löschen einzelne, und sonst fehlten sie erst nach allen Durchgängen beim Mischen."""
    def have(*names: str) -> bool:
        return all((work / n).exists() for n in names)
    sung = _load(work / "vocals.json") if have("vocals.wav", "vocals.npz") else None
    separated = only or (have("separated", "backing.wav") and (sung is not None or have("vocals_raw.wav")))
    return separated, sung if separated else None


def _stamp(path: Path) -> str:
    st = path.stat()
    return f"{path}|{st.st_size}|{st.st_mtime_ns}"


def _key(*parts: Any) -> str:
    return hashlib.sha1("|".join(str(x) for x in (VERSION, *parts)).encode()).hexdigest()[:16]


def _work(song_path: Path, p: dict[str, Any]) -> Path:
    """Ordner der Zwischenstände: Datei, Ausschnitt, reine Gesangsspur oder Lied."""
    end = p.get("end_s")
    return CACHE / _key(_stamp(song_path), float(p.get("start_s") or 0.0), None if end is None else float(end), bool(p.get("vocals_only")))


def _voice_dir(work: Path, voice_path: Path) -> Path:
    return work / f"voice_{_key(_stamp(voice_path))}"


def _shift(p: dict[str, Any], sung: dict[str, Any], voice: dict[str, Any]) -> int:
    mode = str(p.get("pitch") or "original")
    return SHIFTS[mode] if mode in SHIFTS else _shift_for(sung.get("pitch"), voice.get("pitch"))


def _load(path: Path) -> dict[str, Any] | None:
    with contextlib.suppress(OSError, ValueError):
        got = json.loads(path.read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else None
    return None


def _save(path: Path, data: dict[str, Any]) -> dict[str, Any]:
    part = path.with_suffix(".part")
    part.write_text(json.dumps(data), encoding="utf-8")
    part.replace(path)
    return data


def sweep(current: Path | None = None) -> None:
    """Nur die letzten Lieder behalten; der Ordner des laufenden Auftrags bleibt immer."""
    with contextlib.suppress(OSError):
        folders = sorted((d for d in CACHE.iterdir() if d.is_dir()), key=lambda d: d.stat().st_mtime, reverse=True)
        for i, d in enumerate(folders):
            if d != current and (i >= CACHE_KEEP or time.time() - d.stat().st_mtime > CACHE_DAYS * 86400):
                shutil.rmtree(d, ignore_errors=True)


# --------------------------------------------------------------------------------------------- Ablauf

class _Bar:
    """Ein Balken für den ganzen Auftrag: Jeder Schritt bekommt so viel davon, wie er Sekunden dauert."""

    def __init__(self, ctx: Any, seconds: dict[str, float]) -> None:
        self.ctx, self.seconds = ctx, seconds
        self.total = max(1.0, sum(seconds.values()))
        self.done = 0.0

    def span(self, name: str) -> tuple[float, float]:
        """Anfang und Breite des nächsten Schritts (für _run_tool)."""
        a, n = self.done / self.total, self.seconds.get(name, 0.0)
        self.done += n
        return min(0.99, a), min(0.99, n / self.total)

    @contextlib.asynccontextmanager
    async def ticking(self, name: str, label: str):  # type: ignore[no-untyped-def]
        """Schritte ohne eigene Meldung: Der Balken läuft nach der erwarteten Zeit und hält kurz vor dem Ende."""
        a, width = self.span(name)
        want, t0 = max(1.0, self.seconds.get(name, 1.0)), time.monotonic()

        async def tick() -> None:
            while True:
                x = (time.monotonic() - t0) / want
                self.ctx.progress(a + width * (x if x < 0.85 else 1 - 0.15 * math.exp((0.85 - x) / 0.15)), label)
                await asyncio.sleep(1.0)
        task = asyncio.create_task(tick())
        try:
            yield
        finally:
            task.cancel()


async def _tool(cmd: str, settings: dict[str, Any], ctx: Any, base: float = 0.0, span: float = 0.0) -> dict[str, Any]:
    from . import audio_lab
    return await audio_lab._run_tool(cmd, settings, ctx, base, span, "", None, TOOL)


def _source(asset_id: str, what: str) -> tuple[Asset, Path]:
    a = db.get_asset(asset_id)
    path = db.asset_file(a.filename) if a is not None else None
    if a is None or path is None or not path.exists():
        raise SingingError(t(f"{what} nicht gefunden.", f"{what} not found."))
    return a, path


def song_name(asset: Asset) -> str:
    meta = asset.meta or {}
    return Path(str(meta.get("original_name") or "")).stem or str(asset.prompt or "").strip()[:60] or Path(asset.filename).stem


async def run(entry: dict[str, Any], p: dict[str, Any], ctx: Any) -> tuple[list[tuple[str, Path]], dict[str, Any]]:
    """Ganzer Ablauf. Rückgabe: Dateien [(mix | voice | backing, Pfad im Asset-Ordner)] und Metadaten."""
    from . import audio_lab  # hängt an jobs und registry, die den Katalog und damit dieses Modul laden
    song, song_path = _source(str(p.get("song_asset_id") or ""), t("Lied", "Song"))
    voice, voice_path = _source(str(p.get("voice_asset_id") or ""), t("Stimme", "Voice"))
    only = bool(p.get("vocals_only"))
    start, end = float(p.get("start_s") or 0.0), p.get("end_s")
    passes = PASSES.get(str(p.get("quality") or "best"), PASSES["best"])
    work = _work(song_path, p)
    work.mkdir(parents=True, exist_ok=True)
    work.touch()
    await asyncio.to_thread(sweep, work)
    t0 = time.monotonic()

    # 1. Lied und Stimmprobe einlesen
    info = _load(work / "song.json") if (work / "song.flac").exists() else None
    ctx.progress(0.0, t("liest das Lied", "reading the song"))
    if info is None:
        settings = {"src": str(song_path), "dst": str(work / "song.flac"), "start": start, "end": end,
                    "expect_s": (song.meta or {}).get("seconds") or (song.meta or {}).get("duration_s")}
        info = await _tool("song", settings, ctx, 0.0, 0.01)
        _save(work / "song.json", info)
    seconds = float(info["seconds"])
    if seconds < MIN_SECONDS:
        raise RuntimeError(t("Das Lied ist kürzer als 3 s oder hat keinen Ton.", "The song is shorter than 3 s or has no sound."))
    if seconds > MAX_SECONDS:
        raise RuntimeError(t("Höchstens 10 Minuten je Auftrag: bitte Anfang und Ende setzen.",
                             "At most 10 minutes per job: please set a start and an end."))
    vdir = _voice_dir(work, voice_path)
    vdir.mkdir(exist_ok=True)
    vinfo = _load(vdir / "voice.json") if (vdir / "ref.wav").exists() else None
    if vinfo is None:
        vinfo = _save(vdir / "voice.json", await _tool("voice", {"src": str(voice_path), "dst": str(vdir / "ref.wav")}, ctx, 0.01, 0.0))
    if float(vinfo.get("seconds") or 0) < 2:
        raise RuntimeError(t("Die Stimmprobe ist zu kurz: mindestens 2 s, am besten 10 bis 20 s.",
                             "The voice sample is too short: at least 2 s, best 10 to 20 s."))

    bar = _Bar(ctx, left(p, seconds))
    freeing = t("gibt den Grafikspeicher frei", "freeing graphics memory")
    separated, sung = _ready(work, only)
    if sung is None:
        ctx.progress(0.01, freeing)
        await audio_lab._free_gpu(_Quiet(ctx))

    # 2. Gesang und Begleitung trennen
    raw, backing = work / "vocals_raw.wav", work / "backing.wav"
    if only:
        raw = work / "song.flac"
    elif not separated:
        await ensure_audiocpp(ctx)
        label = t("trennt Gesang und Begleitung", "separating vocals and backing")
        async with bar.ticking("separate", label):
            await _separate(entry, work, raw, backing, label, ctx)
        (work / "separated").touch()

    # 3. Gesangsspur vorbereiten
    base, span = bar.span("vocals")
    if sung is None:
        sung = await _tool("vocals", {"src": str(raw), "dst": str(work / "vocals.wav"), "npz": str(work / "vocals.npz")}, ctx, base, span)
        _save(work / "vocals.json", sung)
    if sung.get("silent") or float(sung.get("sung_s") or 0) < 1:
        raise RuntimeError(t("In diesem Lied oder Abschnitt ist kein Gesang zu hören.",
                             "No singing can be heard in this song or section."))

    # 4. Umwandeln: mehrere Durchgänge, daneben schon messen
    shift = _shift(p, sung, vinfo)
    if left(p, seconds)["passes"]:  # sonst steht jeder Durchgang schon da: geladene Bild- und Videomodelle bleiben
        await ensure_audiocpp(ctx)
        ctx.progress(bar.done / bar.total, freeing)
        await audio_lab._free_gpu(_Quiet(ctx))
    takes = await _passes(entry, work, vdir, shift, passes, seconds, ctx, bar)

    # 5. Je Zeile den saubersten Durchgang, dann mischen
    base, span = bar.span("pick")
    ctx.progress(base, t("wählt je Zeile den saubersten Durchgang", "choosing the cleanest pass for every line"))
    chosen = await _tool("pick", {"npz": str(work / "vocals.npz"), "takes": takes, "shift": shift,
                                  "dst": str(vdir / f"voice{shift}_{passes}.wav")}, ctx, base, 0.0)
    base, span = bar.span("mix")
    out = _outputs(p, only)
    mixed = await _tool("mix", {
        "voice": str(vdir / f"voice{shift}_{passes}.wav"), "backing": None if only else str(backing), "seconds": seconds,
        "lufs": info.get("lufs"), "beat_s": info.get("beat_s"), "voice_db": float(p.get("voice_db") or 0.0),
        "room": 1.0 if p.get("room") is None else float(p["room"]), "dst": str(out["mix"]),
        **{f"{k}_out": str(v) for k, v in out.items() if k != "mix"}}, ctx, base, span)
    meta = {
        "engine": "audio.cpp (Vulkan)", "seconds": round(seconds, 2), "duration_s": round(seconds, 2), "audio": True,
        "lufs": mixed.get("lufs"), "original_name": f"{song_name(song)} ({voices.name_of(voice)}).flac"[:120],
        "singing": {"song_asset_id": song.id, "song": song_name(song), "voice_asset_id": voice.id, "voice": voices.name_of(voice),
                    "start_s": start or None, "end_s": end, "vocals_only": only or None, "pitch": str(p.get("pitch") or "original"), "shift": shift,
                    "quality": "fast" if passes == 1 else "best", "passes": passes, "voice_db": float(p.get("voice_db") or 0.0),
                    "room": 1.0 if p.get("room") is None else float(p["room"]), "lines": chosen.get("lines"),
                    "mark": chosen.get("mark"), "gen_s": round(time.monotonic() - t0, 1)}}
    return list(out.items()), meta


def _outputs(p: dict[str, Any], only: bool) -> dict[str, Path]:
    base = db.new_id("sing")
    names = ["mix"] + (["voice", "backing"] if p.get("stems") and not only else [])
    return {n: cleanup.expect(config.ASSET_DIR / (f"{base}.flac" if n == "mix" else f"{base}_{n}.flac")) for n in names}


async def ensure_audiocpp(ctx: Any) -> None:
    await audiocpp.ensure_spec(SPEC, t("Der Gesang", "The singing"), ctx.progress)


async def _separate(entry: dict[str, Any], work: Path, raw: Path, backing: Path, label: str, ctx: Any) -> None:
    """Mel-Band RoFormer nimmt nur 44,1 kHz: umrechnen, den Gesang holen, zurück auf 48 kHz. Die Begleitung ist das Lied ohne
    ihn, so bleiben auch ihre höchsten Töne."""
    tmp = work / "separating"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    try:
        await _tool("rate", {"src": str(work / "song.flac"), "dst": str(tmp / "song.wav"), "rate": SEP_RATE}, _Quiet(ctx))
        args = [str(audiocpp.exe()), "--task", "sep", "--family", SEP_SPEC, "--model", str(model_file(entry, 1)), "--backend", "vulkan",
                "--threads", "4", "--audio", str(tmp / "song.wav"), "--out-dir", str(tmp / "out"), "--out-format", "float32"]
        rc, tail = await audiocpp._run(args, entry, label, lambda _f, _s: None, lambda: None, set())
        vocals = tmp / "out" / "vocals.wav"
        if rc != 0 or not vocals.exists() or vocals.stat().st_size < 1000:
            raise audiocpp._failed(tail)
        await _tool("apart", {"src": str(work / "song.flac"), "vocals": str(vocals), "voice": str(raw), "backing": str(backing)}, _Quiet(ctx))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


async def _convert(entry: dict[str, Any], src: Path, ref: Path, dst: Path, seed: int, shift: int, label: str) -> None:
    part = dst.with_name(dst.stem + ".part.wav")
    args = [str(audiocpp.exe()), "--task", "svc", "--family", SPEC, "--model", str(model_file(entry)), "--backend", "vulkan",
            "--threads", "4", "--audio", str(src), "--voice-ref", str(ref), "--out", str(part),
            "--request-option", f"seed={seed}", "--request-option", f"guidance_scale={GUIDANCE:g}",
            "--request-option", f"pitch_shift={shift}"]
    rc, tail = await audiocpp._run(args, entry, label, lambda _f, _s: None, lambda: part.unlink(missing_ok=True), set())
    if rc != 0 or not part.exists() or part.stat().st_size < 1000:
        part.unlink(missing_ok=True)
        raise audiocpp._failed(tail)
    part.replace(dst)


async def _passes(entry: dict[str, Any], work: Path, vdir: Path, shift: int, passes: int, seconds: float, ctx: Any,
                  bar: _Bar) -> list[dict[str, str]]:
    """Die Durchgänge nacheinander, jeder mit eigenem Startwert; fertige aus einem früheren Lauf bleiben. Gemessen wird schon
    neben dem nächsten Durchgang (Prozessor)."""
    takes = [{"file": str(vdir / f"t{shift}_{FIRST_SEED + k}.wav"), "npz": str(vdir / f"t{shift}_{FIRST_SEED + k}.npz")} for k in range(passes)]
    todo = [not Path(take["file"]).exists() for take in takes]
    limit = _part_seconds() if any(todo) else seconds  # nur neu mischen braucht keinen freien Grafikspeicher
    parts: list[dict[str, Any]] = []
    if seconds > limit:
        parts = (await _tool("split", {"src": str(work / "vocals.wav"), "max_s": limit, "dir": str(work)}, ctx, bar.done / bar.total))["parts"]
    for k in range(passes):
        bar.seconds[f"pass{k}"] = bar.seconds["passes"] / sum(todo) if todo[k] else 0.0
    measuring: list[asyncio.Task[Any]] = []

    async def measure(take: dict[str, str]) -> None:
        await _tool("measure", {"src": take["file"], "npz": take["npz"], "shift": shift}, _Quiet(ctx))
    try:
        for k, take in enumerate(takes):
            if not todo[k]:  # fertig aus einem früheren Lauf, höchstens noch nicht gemessen
                if passes > 1 and not Path(take["npz"]).exists():
                    measuring.append(asyncio.create_task(measure(take)))
                continue
            label = (t("singt mit der neuen Stimme", "singing with the new voice") if passes == 1 else
                     t(f"singt mit der neuen Stimme, Durchgang {k + 1} von {passes}",
                       f"singing with the new voice, pass {k + 1} of {passes}"))
            async with bar.ticking(f"pass{k}", label):
                dst = Path(take["file"])
                if parts:
                    done = []
                    for i, part in enumerate(parts):
                        piece = vdir / f"t{shift}_{FIRST_SEED + k}_part{i:02d}.wav"
                        await _convert(entry, Path(part["file"]), vdir / "ref.wav", piece, FIRST_SEED + k, shift, label)
                        done.append({**part, "file": str(piece)})
                    await _tool("join", {"parts": done, "dst": str(dst), "seconds": seconds}, _Quiet(ctx))
                    for piece in done:
                        Path(piece["file"]).unlink(missing_ok=True)
                else:
                    await _convert(entry, work / "vocals.wav", vdir / "ref.wav", dst, FIRST_SEED + k, shift, label)
            if passes > 1:
                measuring.append(asyncio.create_task(measure(take)))
        for task in measuring:
            await task
        return takes
    finally:
        for task in measuring:
            task.cancel()
        await asyncio.gather(*measuring, return_exceptions=True)


class _Quiet:
    """Für Werkzeuge neben dem laufenden Durchgang: Abbrechen ja, eigener Fortschritt nein."""

    def __init__(self, ctx: Any) -> None:
        self._ctx = ctx

    def progress(self, *_a: Any, **_k: Any) -> None:
        return None

    def should_stop(self) -> bool:
        return bool(self._ctx.should_stop())
