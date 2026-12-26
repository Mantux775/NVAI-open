"""Makes a tutorial video about NVAI-open: sharp pictures of the app, a calm camera, a narrator, finished in the Studio.

    tutorial new     <folder>               a new work folder with a small example
    tutorial open    <folder>               opens the recording copy, to prepare a project in it by hand
    tutorial record  <folder> [part …]      takes the pictures (shots.py)
    tutorial speak   <folder> [line …]      speaks the lines (tutorial.json); named lines are spoken again
    tutorial clips   <folder> [line …]      renders what each line shows (clips.py); --sheet: only a contact sheet
    tutorial film    <folder>               puts everything into a Studio project and exports it
    tutorial pictures <folder>              cut-outs with numbers for the written guide (pictures.py)
    tutorial check   <folder>               contact sheets, loudness and hidden details of the finished film

On Windows `.\\tutorial` in this folder (tutorial.cmd) starts it with the right Python. README.md explains every step.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from app import Api, Copy, find_app, own_url  # noqa: E402

ME = ".\\tutorial" if os.name == "nt" else "python tutorial.py"      # how it is called, for the hints
VOICE = ("voice", "voice_from", "voice_asset_id", "voice_text", "accent", "language")
MUSIC_DB = -12.0                                         # music under the voice, it also gets quieter while someone speaks


@dataclass
class Line:
    """One sentence of the narrator, for the functions in clips.py."""
    number: int
    text: str
    length: float                                        # seconds until the last word ends
    words: list = field(default_factory=list)            # [[word, from, to], …]
    voice: float = 0.15                                  # second in the clip at which the sentence starts

    def clip(self, rest: float = 0.4, voice: float = 0.15, dissolve: float = 0.0):
        """A clip as long as this sentence plus a short rest."""
        from composer import Clip
        self.voice = voice
        return Clip(voice + self.length + rest, voice, dissolve)

    def at(self, word: str, nth: int = 1) -> float:
        """The second in the clip at which this word starts."""
        plain = lambda s: re.sub(r"[\W_]+", "", s).lower()
        hits = [a for w, a, _ in self.words if plain(w) == plain(word)]
        if len(hits) < nth:
            raise SystemExit(f"Line {self.number} has no word {word!r} (number {nth}): {self.text}")
        return self.voice + hits[nth - 1]

    @property
    def end(self) -> float:
        return self.voice + self.length


class Work:
    """The work folder of one tutorial."""

    def __init__(self, folder: str):
        self.path = Path(folder).resolve()
        if not (self.path / "tutorial.json").exists():
            raise SystemExit(f"No tutorial.json in {self.path}. Start with: {ME} new <folder>")
        try:
            self.plan = json.loads((self.path / "tutorial.json").read_text(encoding="utf-8-sig"))
            self.lines: list[str] = self.plan["lines"]
        except (ValueError, KeyError) as e:              # a comma too much, a quotation mark too few
            raise SystemExit(f"tutorial.json cannot be read: {e}") from None
        self.language = self.plan.get("language") or "en"
        self.say: dict[str, str] = self.plan.get("say") or {}
        if bad := next((k for k in self.say if len(k.split()) != 1), None):
            raise SystemExit(f"\"say\" in tutorial.json takes single words, not {bad!r}")
        self.title = self.plan.get("title") or self.path.name

    def __truediv__(self, name: str) -> Path:
        return self.path / name

    def script(self, name: str):
        """shots.py, clips.py or pictures.py of the work folder."""
        if not (self.path / f"{name}.py").exists():
            raise SystemExit(f"{name}.py is missing in {self.path}. The example has one: {HERE / 'example'}")
        spec = importlib.util.spec_from_file_location(f"work_{name}", self.path / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def state(self, **new) -> dict:
        """What the tool created in your NVAI-open: project, scenes, uploaded files."""
        file = self.path / "studio.json"
        d = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
        if new:
            d.update(new)
            file.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        return d

    def spoken(self, text: str) -> str:
        """The text as the voice should say it: "say": {"NVAI-open": "NV AI open"}."""
        for written, sound in self.say.items():
            text = text.replace(written, sound)
        return text

    def words(self, text: str, times: list) -> list[list]:
        """The words with their times, spelled as in the line again (what is said may have more words than what is written)."""
        out, i = [], 0
        for word in text.split():
            n = len(self.spoken(word).split())
            out.append([word, round(float(times[i][1]), 3), round(float(times[i + n - 1][2]), 3)])
            i += n
        return out

    def numbers(self, names: list[str]) -> list[int]:
        n = [int(x) for x in names] or list(range(1, len(self.lines) + 1))
        if bad := [x for x in n if not 1 <= x <= len(self.lines)]:
            raise SystemExit(f"There is no line {bad[0]}, tutorial.json has {len(self.lines)} lines.")
        return n

    def line(self, n: int) -> Line:
        file = self.path / "voice" / "words.json"
        d = json.loads(file.read_text(encoding="utf-8")).get(str(n)) if file.exists() else None
        if not d or d["text"] != self.lines[n - 1]:
            raise SystemExit(f"Line {n} is not spoken yet. First: {ME} speak {self.path}")
        return Line(n, d["text"], d["length"], d["words"])

    def privacy(self):
        """The words that must not be in a picture. Your own NVAI-open knows the names of your own LoRAs."""
        from recorder import Privacy
        own, loras = Api(own_url()), []
        if own.alive():
            loras = [str(m.get(k) or "") for m in own("/api/models") if m.get("uploaded") for k in ("name", "trigger")]
        return Privacy(self.plan.get("private") or [], loras, self.plan.get("allowed") or [])


# ------------------------------------------------------------------------------------------ new, open, record

def new(folder: str) -> None:
    target = Path(folder).resolve()
    if target.exists() and any(target.iterdir()):
        raise SystemExit(f"{target} is not empty.")
    if HERE.parents[2] in target.parents:
        raise SystemExit("Choose a folder outside of the program, so nothing of yours gets into it.")
    shutil.copytree(HERE / "example", target, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    print(f"{target}\n  tutorial.json  the lines, the voice, the music, the link\n  shots.py       what is recorded\n"
          f"  clips.py       what each line shows\n  pictures.py    pictures for a written guide\nTry it: {ME} record {target}")


def open_copy(work: Work, app: Path) -> None:
    import webbrowser
    with Copy(work.path, app) as api:
        print(f"The recording copy runs at {api.url}. It shows only what you put into it.")
        webbrowser.open(api.url)
        try:
            input("Prepare the project there, then press Enter here to close the copy. ")
        except (EOFError, KeyboardInterrupt):
            print()


def record(work: Work, app: Path, names: list[str]) -> None:
    from recorder import Recorder
    module = work.script("shots")
    parts = {n: f for n, f in vars(module).items() if inspect.iscoroutinefunction(f) and not n.startswith("_")
             and f.__module__ == module.__name__}
    if unknown := [n for n in names if n not in parts]:
        raise SystemExit(f"shots.py has no part {unknown[0]!r}, only: {', '.join(parts)}")

    async def run(api: Api) -> None:
        sound = work.plan.get("microphone")
        async with Recorder(api, work / "shots", work.plan.get("interface") or work.language, work.privacy(),
                            str(work / sound) if sound else None) as b:
            for n in names or parts:
                before = b.count
                await parts[n](b)
                print(f"{n}: {b.count - before} pictures", flush=True)

    with Copy(work.path, app) as api:
        asyncio.run(run(api))
    print(f"Look at them before you go on: {work / 'shots'}")


# ----------------------------------------------------------------------------------------------- speak

def _project(work: Work, api: Api) -> dict:
    """The Studio project of this tutorial in your own NVAI-open, made on the first call."""
    st = work.state()
    if st.get("project") not in {p["id"] for p in api("/api/studio/projects")}:
        p = api("/api/studio/projects", {"name": f"Tutorial {work.title}", "width": 2560, "height": 1440, "fps": [48, 1]})
        st = {"project": p["id"]}
        (work / "studio.json").write_text(json.dumps(st, indent=1), encoding="utf-8")
    return api(f"/api/studio/projects/{st['project']}")


def _do(api: Api, project: dict, command: str, **params):
    return api(f"/api/studio/projects/{project['id']}/command", {"command": command, "params": params})


def _own_files(work: Work) -> list[Path] | None:
    """voice/01.wav, 02.wav … when "voice" is empty: the lines you recorded yourself."""
    if work.plan.get("voice"):
        return None
    files = [next((p for p in sorted((work / "voice").glob(f"{n:02d}.*")) if p.suffix.lower() in (".wav", ".mp3", ".m4a", ".flac")), None)
             for n in range(1, len(work.lines) + 1)]
    if None in files:
        raise SystemExit(f"\"voice\" is empty in tutorial.json, so line {files.index(None) + 1} must be recorded by you: "
                         f"{work / 'voice'}{os.sep}{files.index(None) + 1:02d}.wav")
    return files


def _spoken(api: Api, project: str, scenes: list[str]) -> dict:
    """Waits until these scenes are done and returns the project."""
    left = None
    while True:
        p = api(f"/api/studio/projects/{project}")
        n = sum(s["id"] in scenes and s["status"] in ("queued", "running", "waiting") for s in p["scenes"])
        if not n:
            if left:
                print(" " * 60, end="\r")
            return p
        if n != left:
            print(f"Speaking, {n} of {len(scenes)} lines left ".ljust(60), end="\r", flush=True)
            left = n
        time.sleep(1.0)


def speak(work: Work, names: list[str]) -> None:
    """Every line becomes a voice scene in the Studio. There you can listen, have a line spoken again and choose another take;
    afterwards `speak` fetches the chosen ones."""
    from words import load, word_times
    api = Api(own_url())
    p = _project(work, api)
    own, voice = _own_files(work), work.plan.get("voice") or {}
    how = {"language": work.language}
    if voice.get("recording"):
        st, file, said = work.state(), work / voice["recording"], (voice.get("text") or "").strip()
        if not file.is_file():
            raise SystemExit(f"The recording is missing: {file}")
        if not said:
            raise SystemExit("\"voice\" needs \"text\": write down word for word what is said in the recording.")
        spoken = voice.get("language") or work.language
        mark = [voice["recording"], file.stat().st_mtime, said, spoken]
        if st.get("recording", {}).get("mark") != mark:  # with its words and language the app can keep the accent
            st = work.state(recording={"mark": mark, "id": api.upload(file, file.name, p["folder"], said=said, language=spoken)})
        how |= {"voice_asset_id": st["recording"]["id"], "voice_text": said, "accent": voice.get("accent") or "keep"}
    scenes = {s["title"]: s for s in p["scenes"] if s["lane"] == "voice"}
    changed = [f"Line {n:02d}" for n, text in enumerate(work.lines, 1) if f"Line {n:02d}" in scenes and scenes[f"Line {n:02d}"]["prompt"] != work.spoken(text)]
    again, start, todo = set(work.numbers(names)) if names else set(), 0.0, []
    new_voice = [voice, work.language] != work.state().get("voice", [voice, work.language])
    if new_voice or (voice.get("description") and (1 in again or "Line 01" in changed)):
        again = set(range(1, len(work.lines) + 1))       # the first line sets the voice of all others
    work.state(voice=[voice, work.language])
    for n, text in enumerate(work.lines, 1):
        s = scenes.get(f"Line {n:02d}")
        params = dict(how)
        if voice.get("description"):
            params |= {"voice": voice["description"]} if n == 1 else {"voice_from": first}
        if s is None:
            s = _do(api, p, "scene.add", lane="voice", kind="audio", title=f"Line {n:02d}", prompt=work.spoken(text), start_s=start,
                    duration_s=max(2.0, len(text) / 14), params=params)["result"]
        elif s["title"] in changed or new_voice:
            _do(api, p, "scene.update", id=s["id"], prompt=work.spoken(text), params={**dict.fromkeys(VOICE), **params})
            again.add(n)
        if n == 1:
            first = s["id"]
        start += 30
        if own:
            mark = own[n - 1].stat().st_mtime
            if work.state().get("own", {}).get(str(n)) != mark:
                asset = api.upload(own[n - 1], own[n - 1].name, p["folder"])
                _do(api, p, "scene.take", id=s["id"], asset_id=asset)
                work.state(own={**work.state().get("own", {}), str(n): mark})
        elif n in again or not s.get("take"):
            todo.append(s["id"])
    if todo:
        errors = api(f"/api/studio/projects/{p['id']}/generate", {"scene_ids": todo}).get("errors")
        if errors:
            raise SystemExit("\n".join(map(str, errors.values())))
    p = _spoken(api, p["id"], todo)
    out = {}
    for n, text in enumerate(work.lines, 1):
        s = next(s for s in p["scenes"] if s["title"] == f"Line {n:02d}")
        if not s.get("take"):
            raise SystemExit(f"Line {n} was not spoken: {s.get('error') or 'cancelled'}")
        take = p["assets"][s["take"]]["url"]
        file = own[n - 1] if own else api.download(take, work / "voice" / f"{n:02d}{Path(take).suffix}")
        times = work.words(text, word_times(load(str(file)), work.spoken(text)))
        out[str(n)] = {"text": text, "length": times[-1][2], "words": times}
        print(f"{n:2}  {out[str(n)]['length']:5.1f} s  {text[:90]}")
    (work / "voice").mkdir(exist_ok=True)
    (work / "voice" / "words.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Listen to the lines in the Studio, project “{p['name']}”. Another take there: run speak again to fetch it.")


# ----------------------------------------------------------------------------------------------- clips

def _clip(work: Work, n: int):
    import composer
    composer.use(work / "shots")
    module = work.script("clips")
    make = getattr(module, f"line_{n}", None)
    if make is None:
        raise SystemExit(f"clips.py has no function line_{n}(line)")
    return make(work.line(n))


def _standing(n: int, c) -> None:
    for t, seconds in c.standing():
        print(f"Line {n}: the video ends at {t:.1f} s, then its last picture stands still for {seconds:.1f} s. That looks frozen.", flush=True)


def clips(work: Work, names: list[str], sheet: bool) -> None:
    todo = work.numbers(names)
    if len(todo) > 1:                                    # three at a time
        def one(n: int) -> int:
            return subprocess.call([sys.executable, "-X", "utf8", str(HERE / "tutorial.py"), "clips", str(work.path), str(n),
                                    *(["--sheet"] if sheet else [])])
        with ThreadPoolExecutor(3) as pool:
            if any(list(pool.map(one, todo))):
                raise SystemExit(1)
        return
    n = todo[0]
    c = _clip(work, n)
    _standing(n, c)
    if sheet:
        print(c.sheet(work / "clips" / f"{n:02d}.jpg"))
        return
    target = c.render(work / "clips" / f"{n:02d}.mp4")
    target.with_suffix(".json").write_text(json.dumps({"seconds": c.seconds, "voice": c.voice, "dissolve": c.dissolve, "link": c.link, "sounds": c.sounds}), encoding="utf-8")
    print(f"{target}  {c.seconds:.2f} s", flush=True)


# ------------------------------------------------------------------------------------------------ film

def _music(work: Work, api: Api, p: dict, seconds: float) -> Path | None:
    """The piece in the length of the film, softly in and out. "music" is a description or a file in the work folder."""
    import numpy as np
    from scipy.io import wavfile
    from words import load
    wish = work.plan.get("music")
    if not wish:
        return None
    source = work / wish
    if len(wish) > 200 or not source.is_file():
        st = work.state().get("music") or {}
        if st.get("text") != wish or st.get("seconds", 0) < seconds:
            long = min(300, round(seconds * 1.15 + 5))
            job = api("/api/generate/audio", {"prompt": wish, "seconds": long, "project_id": p["id"]})
            api.wait(job["id"], "Music")
            asset = api(f"/api/jobs/{job['id']}/assets")[0]
            st = {"text": wish, "seconds": long, "file": asset["filename"]}
            work.state(music=st)
        source = work / "film" / f"music{Path(st['file']).suffix}"
        api.download(st["file"], source)
    x = load(str(source), 48000, stereo=True)
    n = round(seconds * 48000)
    if x.shape[1] < n:                                   # too short: start again from the beginning
        x = np.tile(x, (1, n // x.shape[1] + 1))
    x = x[:, :n].copy()
    a, b = round(1.2 * 48000), min(n // 2, 4 * 48000)
    x[:, :a] *= np.sin(np.linspace(0, np.pi / 2, a, dtype=np.float32)) ** 2
    x[:, -b:] *= np.cos(np.linspace(0, np.pi / 2, b, dtype=np.float32)) ** 2
    target = work / "film" / "music_film.wav"
    wavfile.write(target, 48000, np.clip(x.T, -1, 1))
    return target


def _subtitles(work: Work, starts: list[float], target: Path) -> None:
    """Short subtitles along the words, for the upload (they are not in the picture)."""
    stamp = lambda s: f"{int(s // 3600):02d}:{int(s % 3600 // 60):02d}:{int(s % 60):02d},{round(s * 1000) % 1000:03d}"
    out = []
    for n, start in enumerate(starts, 1):
        part: list = []
        words = work.line(n).words
        for k, w in enumerate(words):
            part.append(w)
            text = " ".join(x[0] for x in part)
            rest = " ".join(x[0] for x in words[k + 1:])
            if not rest or (w[0][-1] in ".!?…" and len(text) > 12) or (w[0][-1] in ",;:" and len(text) > 26) or len(text) > 62:
                if len(text) > 42:                       # two rows, broken near the middle
                    at = min((i for i, z in enumerate(text) if z == " "), key=lambda i: abs(i - len(text) / 2))
                    text = text[:at] + "\n" + text[at + 1:]
                out.append((start + part[0][1], start + part[-1][2] + 0.1, text))
                part = []
    until = [a for a, _, _ in out[1:]] + [out[-1][1]]     # none stays longer than until the next one
    target.write_text("\n".join(f"{i}\n{stamp(a)} --> {stamp(min(b, u))}\n{text}\n" for i, ((a, b, text), u) in enumerate(zip(out, until), 1)),
                      encoding="utf-8", newline="\n")


def _cut(p: dict) -> str:
    """Tells whether somebody changed the cut by hand since the last run."""
    cut = [sorted(p["clips"], key=lambda c: c["id"]), sorted(p.get("texts") or [], key=lambda x: x["id"])]
    return hashlib.sha256(json.dumps(cut, sort_keys=True).encode()).hexdigest()


def film(work: Work, bitrate: float, anew: bool = False) -> None:
    """Lays clips, voice, music and the link into the Studio project, exports it and writes the file for the upload."""
    import statistics
    import av
    from words import load, loudness
    todo = work.numbers([])
    parts = []
    for n in todo:                                       # everything there? Only then touch the Studio
        file = work / "clips" / f"{n:02d}.json"
        if not file.exists():
            raise SystemExit(f"Clip {n} is missing. First: {ME} clips {work.path}")
        parts.append(json.loads(file.read_text(encoding="utf-8")))
    api = Api(own_url())
    p = _project(work, api)
    st = work.state()
    grid = lambda s: round(s * 48) / 48                  # whole frames, otherwise a black one flashes at a joint
    starts, t = [], 0.0
    for part in parts:
        starts.append(t)
        t += grid(part["seconds"])
    length = grid(t)
    (work / "film").mkdir(exist_ok=True)

    # everything of an earlier run out of the edit, then the files that belonged to it; never a cut made by hand
    if (p["clips"] or p.get("texts")) and st.get("cut") not in ("", _cut(p)) and not anew:
        raise SystemExit(f"You changed the cut of “{p['name']}” in the Studio, and `film` starts it over. Export it there if it is\n"
                         f"finished. To start over anyway: {ME} film {work.path} --anew")
    work.state(cut="")
    if p["clips"]:
        _do(api, p, "clip.delete", ids=[c["id"] for c in p["clips"]], unlinked=True)
    if p.get("texts"):
        _do(api, p, "text.delete", ids=[x["id"] for x in p["texts"]])
    for asset in st.get("files", []):
        api(f"/api/assets/{asset}", method="DELETE")
    work.state(files=[])
    _do(api, p, "project.update", width=2560, height=1440, fps=[48, 1])
    music = _music(work, api, p, length)
    files = []
    for n, (part, start) in enumerate(zip(parts, starts), 1):
        files.append(api.upload(work / "clips" / f"{n:02d}.mp4", f"Clip {n:02d}.mp4", p["folder"]))
        work.state(files=files)
        soft = {"transition": {"kind": "dissolve", "duration_s": part["dissolve"]}} if part["dissolve"] and n > 1 else {}
        _do(api, p, "clip.add", track="V1", asset_id=files[-1], start_s=grid(start), in_s=0, duration_s=grid(part["seconds"]), **soft)
    scenes = [next(s for s in p["scenes"] if s["title"] == f"Line {n:02d}") for n in todo]
    voice = [grid(a + part["voice"]) for a, part in zip(starts, parts)]
    for n, s in reversed(list(enumerate(scenes))):       # out of the way first, so no line pushes another one
        _do(api, p, "scene.update", id=s["id"], start_s=length + 60 * (n + 1))
    for s, at in zip(scenes, voice):
        _do(api, p, "scene.update", id=s["id"], start_s=at)
    _do(api, p, "edit.conform", scenes=[s["id"] for s in scenes])
    p = api(f"/api/studio/projects/{p['id']}")
    levels = [loudness(load(str(next((work / "voice").glob(f"{n:02d}.*"))), 48000)) for n in todo]
    for s, level in zip(scenes, levels):                 # every line equally loud
        gain = max(-6.0, min(6.0, statistics.median(levels) - level))
        for c in (c for c in p["clips"] if c.get("scene_id") == s["id"]):
            _do(api, p, "clip.update", id=c["id"], gain_db=round(gain, 1))
    if music:
        files.append(api.upload(music, "Music.wav", p["folder"]))
        work.state(files=files)
        _do(api, p, "clip.add", track="A2", asset_id=files[-1], start_s=0, in_s=0, duration_s=length, gain_db=MUSIC_DB)
    for part, start in zip(parts, starts):               # sounds of the film itself, A1 is free: the voice has its own track
        for s in part.get("sounds") or []:
            files.append(api.upload(Path(s["file"]), Path(s["file"]).name, p["folder"]))
            work.state(files=files)
            _do(api, p, "clip.add", track="A1", asset_id=files[-1], start_s=grid(start + s["t"]), in_s=s["start"], gain_db=s["gain_db"],
                **({"duration_s": s["seconds"]} if s["seconds"] else {}))
    if work.plan.get("link"):
        at = grid(starts[-1] + (parts[-1].get("link") or 0.3))
        _do(api, p, "text.add", preset="clean", text=work.plan["link"], start_s=at, duration_s=grid(length - at), size=0.07, shadow={"on": False},
            anim_in={"kind": "fade", "seconds": 0.6}, anim_out={"kind": "fade", "seconds": 0.8})

    work.state(cut=_cut(api(f"/api/studio/projects/{p['id']}")))
    job = api(f"/api/studio/projects/{p['id']}/export", {"preset": "project"})
    api.wait(job["id"], "Export")
    exported = api(f"/api/jobs/{job['id']}/assets")
    raw = api.download(next(a["filename"] for a in exported if a["filename"].endswith(".mp4")), work / "film" / "export.mp4")
    for a in exported:                                   # it lies in the work folder now, not a second time in your Studio
        api(f"/api/assets/{a['id']}", method="DELETE")
    name = re.sub(r"[^\w\-]+", "_", work.title).strip("_") or "tutorial"
    target = work / "film" / f"{name}.mp4"
    from fractions import Fraction
    from composer import VideoWriter
    with av.open(str(raw)) as source:                    # smaller for the upload, the sound stays as it is
        v, a = source.streams.video[0], next(iter(source.streams.audio), None)
        v.thread_type = "AUTO"
        with VideoWriter(target, v.width, v.height, Fraction(v.average_rate), round(bitrate * 1e6), sound=a) as out:
            for packet in source.demux(*[x for x in (v, a) if x]):
                if packet.stream is a:
                    if packet.dts is not None:
                        out.add_sound(packet)
                    continue
                for f in packet.decode():
                    out.add_frame(f)
    _subtitles(work, voice, target.with_suffix(".srt"))
    work.state(film=target.name, starts=starts, length=length)
    print(f"{target}  {length:.1f} s, {target.stat().st_size / 1e6:.0f} MB\n{target.with_suffix('.srt')}\n"
          f"The project “{p['name']}” stays in your Studio, cut it there as you like.")
    check(work)


def check(work: Work) -> None:
    """What to look at before the upload: the whole film, every joint, the sound and the hidden details of the file."""
    import av
    import numpy as np
    from composer import contact_sheet
    from words import load, loudness
    st = work.state()
    if not st.get("film"):
        raise SystemExit(f"No film yet. First: {ME} film {work.path}")
    file = work / "film" / st["film"]
    length = st["length"]
    overall = [0.75 + 1.5 * i for i in range(int(length / 1.5))]
    joints = [s + d for s in st["starts"][1:] for d in (-0.06, 0.06, 0.15, 0.35)]
    wanted, got = sorted({*overall, *joints}), {}
    with av.open(str(file)) as c:
        details = {**c.metadata, **{f"{s.type} {k}": v for s in c.streams for k, v in s.metadata.items()}}
        v = c.streams.video[0]
        v.thread_type = "AUTO"
        k = 0
        for f in c.decode(v):
            while k < len(wanted) and float(f.pts * f.time_base) >= wanted[k] - 1e-3:
                got[wanted[k]] = f.reformat(480, 480 * f.height // f.width).to_ndarray(format="bgr24")
                k += 1
            if k == len(wanted):
                break
    for i in range(0, len(overall), 24):
        print(contact_sheet([(t, got[t]) for t in overall[i:i + 24] if t in got], work / "film" / f"look_{i // 24 + 1}.jpg"))
    if joints:
        print(contact_sheet([(t, got[t]) for t in joints if t in got], work / "film" / "look_joints.jpg"))
    dark = [round(t, 1) for t in wanted if t in got and t < st["starts"][-1] and got[t].mean() < 3]
    x = load(str(file), 48000, stereo=True)
    print(f"Loudness {loudness(x):.1f} LUFS, peak {20 * np.log10(np.abs(x).max() + 1e-9):.1f} dB" + (f", black pictures at {dark}" if dark else ""))
    print("Hidden details of the file:", ", ".join(f"{k}: {v}" for k, v in details.items()) or "none")
    texts = file.with_suffix(".srt").read_text(encoding="utf-8") + "\n" + "\n".join(map(str, [*details.values(), work.title, *work.lines]))
    if found := work.privacy().find(texts):
        raise SystemExit("Private words in the file or the subtitles:\n" + "\n".join(f"  {a}: {b!r}" for a, b in found))
    print("No private words in the file and the subtitles. Faces, pictures and voices no program can judge for you: look at the sheets.")


# ------------------------------------------------------------------------------------------------ start

def _right_python(app: str | None) -> None:
    """aiohttp, av, cv2, numpy and scipy come with ComfyUI: start again with its Python if this one lacks them."""
    if all(importlib.util.find_spec(m) for m in ("aiohttp", "av", "cv2", "numpy", "scipy", "PIL")):
        return
    root = find_app(app) / "external" / "comfyui" / ".venv"
    python = root / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if python.exists() and not os.environ.get("TUTORIAL_AGAIN"):
        raise SystemExit(subprocess.call([str(python), "-X", "utf8", *sys.argv], env={**os.environ, "TUTORIAL_AGAIN": "1"}))
    raise SystemExit("This Python lacks something: pip install aiohttp av opencv-python-headless numpy scipy pillow")


def main() -> None:
    a = argparse.ArgumentParser(prog=ME, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("command", choices=["new", "open", "record", "speak", "clips", "pictures", "film", "check"], metavar="command")
    a.add_argument("folder", help="the work folder of the tutorial, outside of the program")
    a.add_argument("names", nargs="*", help="only these parts or lines")
    a.add_argument("--app", help="folder of the NVAI-open to record (default: the installed one, otherwise this repository)")
    a.add_argument("--sheet", action="store_true", help="clips: only a contact sheet, much faster")
    a.add_argument("--anew", action="store_true", help="film: start the cut over although you changed it in the Studio")
    a.add_argument("--mbit", type=float, default=36, help="film: size of the file for the upload in Mbit/s (default 36)")
    o = a.parse_args()
    if o.command == "new":
        return new(o.folder)
    _right_python(o.app)
    sys.path.insert(0, str(Path(o.folder).resolve()))
    work = Work(o.folder)
    if o.command == "open":
        open_copy(work, find_app(o.app))
    elif o.command == "record":
        record(work, find_app(o.app), o.names)
    elif o.command == "speak":
        speak(work, o.names)
    elif o.command == "clips":
        clips(work, o.names, o.sheet)
    elif o.command == "pictures":
        import composer
        import doc_pictures
        composer.use(work / "shots")
        doc_pictures.TARGET = work / "pictures"
        work.script("pictures")
    elif o.command == "film":
        film(work, o.mbit, o.anew)
    else:
        check(work)


if __name__ == "__main__":
    main()
