r"""NVAI-open: measurement run for AMD Radeon cards (ComfyUI with ROCm).

What it does
    Runs the same short video jobs through the REST API of the installed NVAI-open, once per start
    configuration of ComfyUI. Each configuration is written to <data>/comfy_start.json, NVAI-open is
    restarted, the jobs are timed, and a table is written. At the end (also after Ctrl+C or an error)
    your own comfy_start.json is put back and NVAI-open is restarted with it.

How to start it (NVAI-open 1.5.0 or newer installed, LTX-2.5 INT8 downloaded, no other jobs running)
    "%LOCALAPPDATA%\Programs\NV-AI\server\.venv\Scripts\python.exe" amd_measure.py

    Any Python 3.9+ works; the script only uses the standard library. Without options it runs the
    "quick" plan (about 30 to 45 minutes on a Radeon RX 9060 XT). Other plans:
        --plan smoke     three short jobs, only to see that the script works on your computer
        --plan kernels   LTX-2.5 with and without NVAI-open's own compute kernels (RX 7000 and RX 9000, NVAI-open
                         1.18.0 or newer), two clips each; add --frames 121 for clips of 5 s
        --plan loop      only the loop diagnosis (start image is also the end image)
        --plan full      every configuration below (well over an hour)
        --only a,b       pick configurations by name (see --list)
        --wan            also time Wan 2.2 I2V A14B where it is installed (adds roughly 10 minutes per configuration)
        --frames N       clip length for the timing jobs (default 49 = 2 s; 121 = 5 s)
        --list           show plans and configurations, then exit
        --dry-run        show what would run, change nothing

Result
    <data>/amd_measure/<date>/results.md (table), results.json (everything), and one ComfyUI log excerpt
    per configuration. Please attach results.md to the GitHub issue; it contains no prompts of yours,
    no file names and no user name.

Why each configuration is in here (measured = on a Radeon in NVAI-open, source = published by someone
else, guess = follows from reading the code, nobody measured it yet):
    defaults        what NVAI-open 1.5.0+ starts by itself on a Radeon: --disable-pinned-memory,
                    --disable-comfy-compiler, GPU_RESOURCE_CACHE_SIZE=64. Reference for everything else.
    int8_attention  INT8 attention from comfy-kitchen instead of PyTorch attention (AOTriton). The
                    kernel for Radeons with matrix cores ships with ComfyUI 0.46 (comfy-kitchen 0.2.41,
                    backends/hip). On an NVIDIA card it made LTX-2.5 1.3 times and Wan 2.2 A14B 1.75 to
                    1.85 times as fast with an equivalent picture. guess for Radeon: never measured there.
                    It also takes the masked attention of the loop path away from PyTorch, which is
                    where the loop crashed ("CUDA error: invalid argument").
    ck_flash        PyTorch attention through AMD's Composable Kernel instead of AOTriton
                    (TORCH_ROCM_FA_PREFER_CK=1). source: AMD's blog "Understanding Attention Algorithms
                    and Their Backends" (July 2026) measured +18 to +20 % for Wan 2.2 A14B on an RX 9070
                    XT under Linux with an internal PyTorch build and calls it unsupported on RDNA.
                    measured on an RX 9060 XT under Windows: the kernel is missing (hipErrorInvalidValue)
                    and ComfyUI falls back to its slow sub-quadratic attention. Skipped on RDNA 4 unless
                    named with --only.
    miopen          Convolutions through MIOpen (COMFYUI_ENABLE_MIOPEN=1, MIOPEN_FIND_MODE=FAST). ComfyUI
                    switches MIOpen off on RDNA 3 and 4 by default. Only the VAE (decoding) is affected.
                    guess: a user report of a much faster video VAE on an R9700, unverified.
    no_dynamic_vram ComfyUI's older memory management (--disable-dynamic-vram). guess: fallback if the
                    dynamic one (comfy-aimdo) misbehaves; the earlier aborts in issue #5 came from it.
    no_async        --disable-async-offload, as in the reporter's own earlier configuration. guess.
    reserve_vram    --reserve-vram 3. source: AMD's guide for Radeon RX 9000 (March 2026, Linux)
                    recommends it for 16 GB cards.
    no_smart_memory --disable-smart-memory. source: on a Radeon RX 9070 XT under Windows it made the same
                    error text ("CUDA error: invalid argument", hipErrorInvalidValue) go away when a video
                    VAE was loaded (Hugging Face, Comfy-Org/MiniMax-H3, discussion 17). HIP reports errors
                    late, so the loop crash may not sit where the stack trace points.
    tunableop       PYTORCH_TUNABLEOP_ENABLED=1: PyTorch on ROCm tries its matrix multiplications with
                    rocBLAS and hipBLASLt and keeps the faster one (the first run tunes, so it is run three
                    times). guess: the INT8 layers of LTX-2.5 do not go through these libraries, so little
                    is expected here; it matters more for the bf16 image models.
    no_own_kernels  ComfyUI's own way instead of NVAI-open's compute kernels for LTX-2.5 (RDNA 3 and 4, since
                    1.18.0 part of the defaults there once the card has passed their check). On GeForce cards they
                    decode in a third of the time. guess for Radeon: compiled and recomputed in an emulator,
                    never timed on a real card. The first clip of "defaults" includes their check.
    serialize       AMD_SERIALIZE_KERNEL=3: every kernel runs synchronously, so an error names the real
                    operation. Slow; only used for the loop diagnosis.
    split_attention --use-split-cross-attention: no PyTorch SDPA at all. Slow; only used to tell
                    whether the loop crash sits in PyTorch's masked attention.

Nothing here changes a default of NVAI-open. A configuration becomes a default only after a run like
this one shows that it is faster and gives the same picture.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
import zlib
from pathlib import Path

PROMPT = ("A wide shot of a small red fishing boat rocking gently on a calm harbor at sunrise, gulls fly over the "
          "water, soft waves lap against the wooden pier, the camera slowly pushes in. Gulls cry, water laps.")
PROMPT_LOOP = ("The sun stands low over a calm sea, small waves roll towards the sandy beach and the clouds drift "
               "slowly to the right, the camera holds still. Waves wash softly over the sand.")
PROMPT_WAN = "Small waves roll towards the sandy beach, the clouds drift slowly to the right, the camera holds still."

# name -> comfy_start.json. "int8_attention": true needs NVAI-open 1.6.0; an older version ignores the key, and the
# script then uses ComfyUI's own switch --use-ck-attention (INT8 attention for every model), see int8_ready().
CONFIGS: dict[str, dict] = {
    "defaults": {},
    "int8_attention": {"int8_attention": True},
    "ck_flash": {"env": {"TORCH_ROCM_FA_PREFER_CK": "1"}},
    "miopen": {"env": {"COMFYUI_ENABLE_MIOPEN": "1", "MIOPEN_FIND_MODE": "FAST"}},
    "no_dynamic_vram": {"args": ["--disable-dynamic-vram"]},
    "no_async": {"args": ["--disable-async-offload"]},
    "reserve_vram": {"args": ["--reserve-vram", "3"]},
    "no_smart_memory": {"args": ["--disable-smart-memory"]},
    "tunableop": {"env": {"PYTORCH_TUNABLEOP_ENABLED": "1"}},
    "serialize": {"env": {"AMD_SERIALIZE_KERNEL": "3"}},
    "no_own_kernels": {"env": {"NVAI_RADEON_KERNELS": ""}},
    "split_attention": {"args": ["--use-split-cross-attention"]},
}
# plan -> [(configuration, jobs)]. Jobs: t2v = text to video, run twice (first run loads the model);
# loop25/49/121 = loop with this many frames in 1024 x 1024 (121 is the job that crashed); wan = Wan 2.2 I2V A14B.
PLANS: dict[str, list[tuple[str, list[str]]]] = {
    "smoke": [("defaults", ["t2v", "loop25"]), ("int8_attention", ["t2v"])],
    "quick": [("defaults", ["t2v", "t2v", "loop121", "loop25"]),
              ("int8_attention", ["t2v", "t2v", "loop121"]),
              ("ck_flash", ["t2v", "t2v"]),
              ("miopen", ["t2v", "t2v"])],
    "kernels": [("defaults", ["t2v", "t2v"]), ("no_own_kernels", ["t2v", "t2v"])],
    "loop": [("defaults", ["loop25", "loop49", "loop121"]),
             ("int8_attention", ["loop121"]),
             ("no_smart_memory", ["loop121"]),
             ("serialize", ["loop121"]),
             ("split_attention", ["loop25", "loop121"])],
    "full": [("defaults", ["t2v", "t2v", "i2v", "loop25", "loop49", "loop121"]),
             ("int8_attention", ["t2v", "t2v", "i2v", "loop121"]),
             ("ck_flash", ["t2v", "t2v", "loop121"]),
             ("miopen", ["t2v", "t2v"]),
             ("no_dynamic_vram", ["t2v", "t2v"]),
             ("no_async", ["t2v", "t2v"]),
             ("reserve_vram", ["t2v", "t2v"]),
             ("no_smart_memory", ["t2v", "t2v", "loop121"]),
             ("tunableop", ["t2v", "t2v", "t2v"]),
             ("serialize", ["loop121"]),
             ("split_attention", ["loop25", "loop121"])],
}
RDNA4 = re.compile(r"RX\s*90\d\d|R9700", re.I)   # Radeon RX 9000 and AI PRO R9700
JOB_LIMIT_S = 45 * 60          # a job that runs longer is cancelled and counted as "timeout"
_ANSI = re.compile(r"\x1b\[[0-9;]*m")   # color codes in the ComfyUI log
LOG_MARKS = ("attention", "Prompt executed", "error", "Error", "Traceback", "AMD arch", "ROCm version", "pinned",
             "DynamicVRAM", "comfy_kitchen backend hip", "pytorch version", "Total VRAM", "cudnn", "compiler",
             "fast_disk", "HIP", "invalid argument", "it/s", "s/it")


# ------------------------------------------------------------------ installation

def installed() -> dict[str, str]:
    """Folders and port of the installed NVAI-open (the setup writes them to HKCU\\Software\\NV-AI)."""
    out: dict[str, str] = {}
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\NV-AI") as key:
            for name in ("InstallDir", "DataDir", "Port", "Version"):
                try:
                    out[name] = str(winreg.QueryValueEx(key, name)[0])
                except OSError:
                    pass
    except (ImportError, OSError):
        pass
    return out


class Api:
    def __init__(self, port: int) -> None:
        self.base = f"http://127.0.0.1:{port}"

    def call(self, method: str, path: str, body: dict | None = None, timeout: float = 60.0):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"} if data else {})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"{method} {path}: HTTP {e.code} {e.read().decode('utf-8', 'replace')[:400]}") from e
        return json.loads(raw) if raw else None

    def alive(self) -> dict | None:
        try:
            return self.call("GET", "/api/version", timeout=3.0)
        except (OSError, RuntimeError, ValueError):
            return None

    def upload_png(self, name: str, png: bytes) -> str:
        boundary = uuid.uuid4().hex
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
                "Content-Type: image/png\r\n\r\n").encode() + png + f"\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request(self.base + "/api/upload", data=body, method="POST",
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())["id"]


def restart(inst: Path, api: Api) -> None:
    """Restart NVAI-open with the launcher of the installation (it also ends ComfyUI); returns when it answers."""
    py = inst / "server" / ".venv" / "Scripts" / "python.exe"
    subprocess.run([str(py), "-m", "nvai.launcher", "--restart", "--quiet"], cwd=str(inst / "server"), timeout=300,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    deadline = time.time() + 120
    while time.time() < deadline:
        if api.alive():
            return
        time.sleep(1.0)
    raise RuntimeError("NVAI-open did not come back after the restart")


# ------------------------------------------------------------------ start image

def start_image(width: int = 1024, height: int = 1024) -> bytes:
    """A plain synthetic picture (sky, sun, sea, beach) as PNG, written with the standard library only: the loop path
    needs a start image, and none of yours should leave your computer or end up in the results."""
    rows = bytearray()
    horizon, shore = int(height * 0.55), int(height * 0.78)
    sx, sy, sr = int(width * 0.68), int(height * 0.38), int(height * 0.06)
    for y in range(height):
        rows.append(0)
        for x in range(width):
            if y < horizon:
                f = y / horizon
                r, g, b = int(70 + 150 * f), int(120 + 90 * f), int(190 + 30 * f)
                d2 = (x - sx) ** 2 + (y - sy) ** 2
                if d2 < sr * sr:
                    r, g, b = 255, 236, 170
                elif d2 < (3 * sr) ** 2:
                    k = 1.0 - (d2 ** 0.5 - sr) / (2 * sr)
                    r, g, b = int(r + (255 - r) * k * 0.6), int(g + (230 - g) * k * 0.6), int(b + (170 - b) * k * 0.4)
            elif y < shore:
                f = (y - horizon) / (shore - horizon)
                wave = 10 if ((y * 7 + x // 9) % 23) < 2 else 0
                r, g, b = int(40 + 30 * f) + wave, int(90 + 50 * f) + wave, int(140 + 40 * f) + wave
            else:
                f = (y - shore) / (height - shore)
                grain = ((x * 31 + y * 17) % 13) - 6
                r, g, b = int(200 - 25 * f) + grain, int(175 - 25 * f) + grain, int(130 - 20 * f) + grain
            rows += bytes((max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b))))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows), 6)) + chunk(b"IEND", b""))


# ------------------------------------------------------------------ jobs

def job_body(name: str, ltx: str, wan: str | None, image_id: str | None, frames: int, seed: int) -> dict | None:
    if name == "t2v":
        return {"model_id": ltx, "prompt": PROMPT, "width": 1280, "height": 704, "frames": frames, "fps": 24,
                "seed": seed, "quality": "standard", "master": False}
    if name == "i2v" and image_id:
        return {"model_id": ltx, "prompt": PROMPT_LOOP, "width": 1024, "height": 1024, "frames": frames, "fps": 24,
                "seed": seed, "quality": "standard", "master": False, "image_asset_id": image_id}
    if name.startswith("loop") and image_id:
        return {"model_id": ltx, "prompt": PROMPT_LOOP, "width": 1024, "height": 1024, "frames": int(name[4:]),
                "fps": 24, "seed": seed, "quality": "standard", "master": False, "image_asset_id": image_id,
                "loop": True}
    if name == "wan" and wan and image_id:
        return {"model_id": wan, "prompt": PROMPT_WAN, "width": 1280, "height": 720, "frames": 33, "fps": 16,
                "seed": seed, "master": False, "image_asset_id": image_id}
    return None


def run_job(api: Api, body: dict) -> dict:
    t0 = time.time()
    job = api.call("POST", "/api/generate/video", body)
    jid, stages, last, last_full = job["id"], [], None, None
    first_step = last_step = None  # seconds until the first sampling step and until the last change of a step
    while True:
        try:
            j = api.call("GET", f"/api/jobs/{jid}", timeout=30.0)
        except (OSError, RuntimeError, ValueError) as e:  # server gone (crash, blue screen recovery): report it
            return {"status": "lost", "error": str(e)[:300], "wall_s": round(time.time() - t0, 1), "stages": stages}
        full = j.get("stage") or ""
        now = round(time.time() - t0, 1)
        if full != last_full and any(w in full for w in ("Step ", "Schritt ")):
            first_step = now if first_step is None else first_step
            last_step = now
        last_full = full
        # the stage reads "Pass 1/2", a middle dot, "Step 3/8": remember when the part before the dot changes
        stage = full.split("·")[0].strip() if "·" in full else full.split(" ")[0]
        if stage != last:
            stages.append([now, full])
            last = stage
        if j["status"] in ("done", "error", "cancelled"):
            break
        if time.time() - t0 > JOB_LIMIT_S:
            try:
                api.call("POST", f"/api/jobs/{jid}/cancel")
            except (OSError, RuntimeError):
                pass
            return {"status": "timeout", "wall_s": round(time.time() - t0, 1), "stages": stages}
        time.sleep(1.0)
    out = {"status": j["status"], "wall_s": round(time.time() - t0, 1), "stages": stages}
    if first_step is not None and last_step is not None:
        # loading and prompt encoding / sampling / decoding and saving (the last step is counted with the sampling)
        out["phases_s"] = [first_step, round(last_step - first_step, 1), round(out["wall_s"] - last_step, 1)]
    if j.get("started_at") and j.get("finished_at"):
        out["compute_s"] = round(j["finished_at"] - j["started_at"], 1)
    if j.get("error"):
        out["error"] = scrub(str(j["error"]))[:1500]
    return out


def scrub(text: str) -> str:
    """Take the Windows user name out of paths (C:\\Users\\<name>\\...), so the results can be posted as they are."""
    home = str(Path.home())
    user = os.environ.get("USERNAME") or Path.home().name
    for old, new in ((home, "%USERPROFILE%"), (home.replace("\\", "/"), "%USERPROFILE%"),
                     (home.replace("\\", "\\\\"), "%USERPROFILE%")):
        idx = text.lower().find(old.lower())
        while old and idx >= 0:
            text = text[:idx] + new + text[idx + len(old):]
            idx = text.lower().find(old.lower(), idx + len(new))
    if user and len(user) > 2:
        for sep in ("\\", "/"):
            text = text.replace(f"Users{sep}{user}{sep}", f"Users{sep}<user>{sep}")
    return text


def log_excerpt(api: Api, lines: int = 8000) -> list[str]:
    """Lines of the ComfyUI log since its last start that say how it computes (start options, attention, memory,
    speed, errors). No prompts are in there. If it gets long, the beginning (start options, card) and the end stay."""
    try:
        text = api.call("GET", f"/api/backend/log?lines={lines}", timeout=30.0)["log"]
    except (OSError, RuntimeError, ValueError, KeyError, TypeError):
        return []
    text = text.replace("\r", "\n")
    start = max(text.rfind("\nStart "), 0 if text.startswith("Start ") else -1)
    text = scrub(text[start:].lstrip("\n") if start >= 0 else text)
    keep: list[str] = []
    for line in text.splitlines():
        line = _ANSI.sub("", line).strip()
        if len(line) > 400:
            line = line[:400] + " ..."
        if line.startswith(("Start ", "Args:", "Env:")) or any(m in line for m in LOG_MARKS):
            if "%|" in line and "100%" not in line:
                continue  # progress bars: keep only the finished ones (they carry the speed)
            if keep and keep[-1] == line:
                continue
            keep.append(line)
    if len(keep) > 400:
        keep = keep[:80] + ["..."] + keep[-320:]
    return keep


# ------------------------------------------------------------------ main

INT8_FALLBACK = {"args": ["--use-ck-attention"]}


def int8_ready(api: Api, model_id: str) -> bool:
    """Does this NVAI-open know the switch {"int8_attention": true} (1.6.0+)? Then the video model lists INT8
    attention as a feature now. Older versions ignore the key; there ComfyUI's own flag --use-ck-attention does it
    (INT8 attention for every model, not only the video model)."""
    try:
        models = api.call("GET", "/api/models?kind=video")
    except (OSError, RuntimeError, ValueError):
        return False
    feats = next(((m.get("features") or {}) for m in models if m.get("id") == model_id), {})
    return bool(feats.get("int8_attention"))


def restore_interrupted(data: Path, start_file: Path, dry_run: bool) -> None:
    """A run that Windows ended (crash, restart) could not put your comfy_start.json back. The oldest unfinished run
    still holds your own file (later ones would only hold the measuring configuration it left behind)."""
    markers = sorted((data / "amd_measure").glob("*/running.json"))
    if not markers:
        return
    folder = markers[0].parent
    try:
        info = json.loads(markers[0].read_text(encoding="utf-8"))
    except ValueError:
        info = {}
    saved = folder / "comfy_start.original.json"
    if saved.exists():
        how = f"restored from {saved}"
        if not dry_run:
            start_file.write_bytes(saved.read_bytes())
    elif info.get("had_original") is False:
        how = "removed (there was none before that run)"
        if not dry_run:
            start_file.unlink(missing_ok=True)
    else:
        how = "left as it is (no backup found)"
    if not dry_run:
        for m in markers:
            m.replace(m.with_name("interrupted.json"))
    print(f"The run {folder.name} did not finish (Windows crash or restart?). "
          f"Your comfy_start.json {'would be' if dry_run else 'was'} {how}.")


def write_results(folder: Path, meta: dict, rows: list[dict]) -> None:
    (folder / "results.json").write_text(json.dumps({"meta": meta, "rows": rows}, indent=1), encoding="utf-8")
    lines = ["# NVAI-open measurement run (Radeon)", "",
             f"- NVAI-open {meta.get('version')}, ComfyUI {meta.get('comfyui')}, card: {meta.get('gpu')}",
             f"- video model: {meta.get('ltx')}, Wan: {meta.get('wan') or 'not installed or not asked for'}",
             f"- plan: {meta.get('plan')}, timing clip: {meta.get('frames')} frames in 1280 x 704, "
             "loop jobs in 1024 x 1024", "",
             "| configuration | job | result | seconds (job) | load + prompt | sampling | decode + save | error |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        ph = r.get("phases_s") or ["", "", ""]
        err = (r.get("error") or "").replace("\n", " ").replace("|", "/")[:160]
        lines.append(f"| {r['config']} | {r['job']} | {r['status']} | {r.get('compute_s', r.get('wall_s', ''))} | "
                     f"{ph[0]} | {ph[1]} | {ph[2]} | {err} |")
    lines += ["", "The first t2v run of a configuration includes starting ComfyUI and loading the model, the second "
              "one does not. The three phases are taken from the progress line, to the second.", "",
              "Start options used per configuration:", ""]
    for name, cfg in meta.get("configs", {}).items():
        lines.append(f"- `{name}`: `{json.dumps(cfg)}`")
    (folder / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="Time NVAI-open video jobs on a Radeon with several ComfyUI start "
                                             "configurations and restore your own afterwards.")
    ap.add_argument("--plan", choices=sorted(PLANS), default="quick")
    ap.add_argument("--only", default="", help="configurations by name, comma separated")
    ap.add_argument("--wan", action="store_true", help="also time Wan 2.2 I2V A14B")
    ap.add_argument("--frames", type=int, default=49)
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--data", default="", help="data folder, if not from the registry")
    ap.add_argument("--install", default="", help="program folder, if not from the registry")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if a.list:
        for plan, steps in PLANS.items():
            print(f"{plan}:")
            for name, jobs in steps:
                print(f"  {name:16} {', '.join(jobs)}   {json.dumps(CONFIGS[name])}")
        return 0

    reg = installed()
    inst = Path(a.install or reg.get("InstallDir") or "")
    data = Path(a.data or reg.get("DataDir") or "")
    port = a.port or int(reg.get("Port") or 8101)
    if not (inst / "server" / ".venv" / "Scripts" / "python.exe").exists() or not data.is_dir():
        print("NVAI-open installation not found. Pass --install <program folder> and --data <data folder>.")
        return 2
    api = Api(port)
    info = api.alive()
    if info is None:
        print(f"NVAI-open does not answer on port {port}. Start it first.")
        return 2
    if info.get("name") != "NV-AI":
        print(f"Port {port} is answered by something else than NVAI-open.")
        return 2
    version = tuple(int(x) for x in str(info.get("version", "0")).split(".")[:3] if x.isdigit())
    if version < (1, 5, 0):
        print(f"NVAI-open {info.get('version')} is too old: comfy_start.json needs 1.5.0 or newer.")
        return 2
    if api.call("GET", "/api/jobs?active=true"):
        print("There are jobs running or waiting. Let them finish first.")
        return 2
    models = api.call("GET", "/api/models?kind=video")
    have = {m["id"] for m in models if m.get("installed")}
    ltx = next((m for m in ("ltx25-distilled-int8", "ltx25-distilled-nvfp4") if m in have), None)
    wan = "wan22-i2v-a14b" if a.wan and "wan22-i2v-a14b" in have else None
    if ltx is None:
        print("LTX-2.5 (ltx25-distilled-int8) is not installed. Download it under Models first.")
        return 2
    health = api.call("GET", "/api/health")
    gpu = ", ".join(f"{g.get('name')} {g.get('vram_total_gb')} GB" for g in health.get("gpus") or []) or "unknown"

    steps = PLANS[a.plan]
    if a.only:
        names = [n.strip() for n in a.only.split(",") if n.strip()]
        unknown = [n for n in names if n not in CONFIGS]
        if unknown:
            print(f"Unknown configuration: {', '.join(unknown)} (see --list)")
            return 2
        by = dict(steps)
        steps = [(n, by.get(n) or ["t2v", "t2v"]) for n in names]
    if not a.only and RDNA4.search(gpu) and any(n == "ck_flash" for n, _ in steps):
        steps = [(n, jobs) for n, jobs in steps if n != "ck_flash"]
        print("ck_flash skipped: Composable Kernel attention is missing on RDNA 4 (see --help).")
    if wan:
        steps = [(n, jobs + (["wan"] if n in ("defaults", "int8_attention", "ck_flash") else [])) for n, jobs in steps]
    start_file = data / "comfy_start.json"
    restore_interrupted(data, start_file, a.dry_run)
    original = start_file.read_bytes() if start_file.exists() else None
    own: dict | None = None
    if original:
        try:
            own = json.loads(original.decode("utf-8-sig"))
        except ValueError:
            own = None
    configs = {n: json.loads(json.dumps(CONFIGS[n])) for n, _ in steps}
    if isinstance(own, dict) and own and not a.only and a.plan != "loop":
        # your own start options, timed the same way: are they faster than what NVAI-open starts by itself?
        steps = steps + [("yours", ["t2v", "t2v"])]
        configs["yours"] = own
    print(f"NVAI-open {info.get('version')} on port {port}, card: {gpu}, model: {ltx}")
    for name, jobs in steps:
        print(f"  {name:16} {', '.join(jobs)}   {json.dumps(configs[name])}")
    if a.dry_run:
        return 0

    folder = data / "amd_measure" / time.strftime("%Y-%m-%d_%H%M")
    folder.mkdir(parents=True, exist_ok=True)
    if original is not None:
        (folder / "comfy_start.original.json").write_bytes(original)
    # removed once your own file is back; if Windows ends the run first, the next run restores it (see above)
    (folder / "running.json").write_text(json.dumps({"had_original": original is not None}), encoding="utf-8")
    meta = {"version": info.get("version"), "comfyui": info.get("comfyui"), "gpu": gpu, "ltx": ltx, "wan": wan,
            "plan": a.plan if not a.only else f"only {a.only}", "frames": a.frames, "configs": configs}
    rows: list[dict] = []
    # uploaded once, before the first restart: assets survive a restart
    square = api.upload_png("amd_measure_start.png", start_image()) if any(
        j not in ("t2v", "wan") for _, jobs in steps for j in jobs) else None
    wide = api.upload_png("amd_measure_start_wide.png", start_image(1280, 720)) if wan else None
    try:
        for name, jobs in steps:
            print(f"\n== {name}: {json.dumps(configs[name])}")
            start_file.write_text(json.dumps(configs[name], indent=1), encoding="utf-8")
            restart(inst, api)
            if configs[name].get("int8_attention") and not int8_ready(api, ltx):
                configs[name] = dict(INT8_FALLBACK)
                print(f"   this version does not know the switch, using {json.dumps(INT8_FALLBACK)}")
                start_file.write_text(json.dumps(configs[name], indent=1), encoding="utf-8")
                restart(inst, api)
            for i, job in enumerate(jobs):
                body = job_body(job, ltx, wan, wide if job == "wan" else square, a.frames, seed=4242 + i)
                if body is None:
                    continue
                print(f"   {job} ...", end="", flush=True)
                res = run_job(api, body)
                res.update({"config": name, "job": job + (" (first)" if job == "t2v" and i == 0 else "")})
                rows.append(res)
                print(f" {res['status']} {res.get('compute_s', res.get('wall_s'))} s"
                      + (f"  {res['error'][:120]}" if res.get("error") else ""))
                write_results(folder, meta, rows)
                if res["status"] != "done":
                    # after a HIP error the ComfyUI process is unusable: restart before the next job
                    (folder / f"log_{name}_{job}.txt").write_text("\n".join(log_excerpt(api)), encoding="utf-8")
                    if res["status"] == "lost":
                        time.sleep(20)
                    restart(inst, api)
            (folder / f"log_{name}.txt").write_text("\n".join(log_excerpt(api)), encoding="utf-8")
    except KeyboardInterrupt:
        print("\nInterrupted.")
    except Exception as e:  # noqa: BLE001 - whatever happens, your start options come back below
        print(f"\nStopped: {e}")
    finally:
        if original is None:
            start_file.unlink(missing_ok=True)
        else:
            start_file.write_bytes(original)
        (folder / "running.json").unlink(missing_ok=True)
        print("\nYour own comfy_start.json is back in place. Restarting NVAI-open with it ...")
        try:
            restart(inst, api)
        except Exception as e:  # noqa: BLE001
            print(f"Please start NVAI-open yourself ({e}).")
        write_results(folder, meta, rows)
    print(f"Results: {folder / 'results.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
