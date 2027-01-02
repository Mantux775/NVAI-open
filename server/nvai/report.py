"""Fehlerbericht fuer GitHub: Systemangaben, letzte Auftraege und Logauszuege, anonymisiert.

Der Bericht ist reiner Text, damit der Nutzer vor dem Hochladen sieht, was drinsteht. Nicht
enthalten: Prompts, Bilder, Dateinamen von Uploads. Ersetzt werden Benutzer- und Rechnername,
Benutzerordner, Daten- und Programmordner, E-Mail-Adressen, IP-Adressen (ausser localhost),
MAC-Adressen, Hugging-Face-Token, der API-Token und lange Hex-Ketten.
"""
from __future__ import annotations

import getpass
import json
import os
import platform
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from . import __version__, comfy, config, db, gpu, logtail, registry

ISSUES_URL = "https://github.com/Mantux775/NVAI-open/issues/new"

# Logs im Datenordner und wie viele Zeilen vom Ende jeweils mitgehen.
LOGS = [
    ("nvai-server.log", 300),
    ("comfyui.log", 200),
    ("comfyui-text.log", 100),
    ("comfyui-second.log", 120),  # ComfyUI der zweiten Karte (seit 1.16.0) und das beider Karten (seit 1.17.0)
    ("comfyui-pair.log", 80),
    ("comfyui-remote.log", 120),  # ComfyUI auf einer Remote-GPU (seit 1.12.0), geholt nach einem Fehler, ohne Adresse und Benutzer
    ("triposg.log", 80),
    ("trellis2.log", 80),
    ("chatterbox.log", 120),  # Sprach-Worker (seit 1.9.10 dabei): Ladezeiten, Takes, Fehler mit Ablauf; keine Texte
    ("qwen3tts.log", 80),
    ("jeveration.log", 60),
    ("radeon-kernels.log", 60),  # Prüfung der eigenen Rechenkerne auf einer Radeon (seit 1.18.0)
    ("sdcpp.log", 80),  # Vulkan-Engine (stable-diffusion.cpp, seit 0.5.34): Aufrufe, Fehler, Zeiten
    ("audiocpp.log", 80),  # Ton und Sprache ueber Vulkan (audio.cpp, seit 0.5.35)
    ("tela.log", 80),  # MiniMax H3 ueber tela (seit 1.9.11): Befehlszeilen ohne Prompt (@prompt.txt), Schritte, Fehler
    ("install.log", 120),
]

# PowerShell-Transkript (install.log): Kopfzeilen mit Benutzer, Rechner und Prozess fliegen ganz raus.
_TRANSCRIPT_HEADER = re.compile(
    r"^\s*(Benutzername|RunAs-Benutzer|Username|RunAs User|Computer|Machine|Hostanwendung|Host Application|"
    r"Prozess-ID|Process ID|Konfigurationsname|Configuration Name)\s*:", re.IGNORECASE)


def _identities() -> list[tuple[str, str, bool]]:
    """(Text, Ersatz, nur als ganzes Wort) -- laengste zuerst, damit C:\\Users\\name vor name
    ersetzt wird. Namen nur als ganzes Wort: ein Benutzer "max" soll "maximal" nicht zerlegen."""
    pairs: list[tuple[str, str, bool]] = []
    home = str(Path.home())
    for value, label in ((str(config.DATA_DIR), "<DATA>"), (str(config.ROOT), "<APP>"),
                         (str(config.MODELS_DIR), "<MODELS>"), (home, "<HOME>")):
        if value and len(value) > 3:
            # ComfyUI schreibt Pfade auch als Python- oder JSON-Text, mit doppelten Schrägstrichen und \u00fc (seit 1.12.4)
            pairs += [(v, label, False) for v in (value, value.replace("\\", "/"), value.replace("\\", "\\\\"),
                                                  json.dumps(value)[1:-1])]
    names = {getpass.getuser(), os.getenv("USERNAME", ""), os.getenv("USER", "")}
    hosts = {socket.gethostname(), os.getenv("COMPUTERNAME", ""), os.getenv("USERDOMAIN", "")}
    pairs += [(n, "<USER>", True) for n in names if len(n) >= 2]
    pairs += [(h, "<PC>", True) for h in hosts if len(h) >= 2]
    secrets = [registry.hf_token() or "", config.API_TOKEN or ""]
    pairs += [(s, "<TOKEN>", False) for s in secrets if len(s) >= 8]
    return sorted(set(pairs), key=lambda p: -len(p[0]))


_PATTERNS = [
    (re.compile(r"hf_[A-Za-z0-9]{20,}"), "<HF-TOKEN>"),
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "<EMAIL>"),
    (re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b"), "<MAC>"),
    (re.compile(r"\b(?!127\.0\.0\.1\b)(?!0\.0\.0\.0\b)(?:\d{1,3}\.){3}\d{1,3}\b"), "<IP>"),
    (re.compile(r"\b[0-9a-fA-F]{32,}\b"), "<HEX>"),
    # Benutzerordner, die nicht der eigene sind (etwa aus fremden Pfaden in Tracebacks)
    # (erst samt Leerzeichen bis zum nächsten Schrägstrich: „C:\Users\Eva Muster\AppData“)
    (re.compile(r"([A-Za-z]:[\\/]+Users[\\/]+)[^\\/\r\n\"'<>|:*?]+(?=[\\/])", re.IGNORECASE), r"\1<USER>"),
    (re.compile(r"([A-Za-z]:[\\/]+Users[\\/]+)[^\\/\s\"'<>]+", re.IGNORECASE), r"\1<USER>"),
    (re.compile(r"(/Users/|/home/)[^/\s\"']+"), r"\1<USER>"),
]


_VERSION_BEFORE = re.compile(r"version(?:\s+is)?[\s:='\"(\[v]*$", re.IGNORECASE)


def anonymize(text: str) -> str:
    for value, label, whole_word in _identities():
        pattern = re.escape(value)
        if whole_word:
            pattern = rf"(?<![A-Za-z0-9]){pattern}(?![A-Za-z0-9])"
        text = re.sub(pattern, label, text, flags=re.IGNORECASE)
    for pattern, label in _PATTERNS:
        if label == "<IP>":
            # "SerializationVersion: 1.1.0.1" ist keine Adresse; nur direkt hinter dem Wort, nicht irgendwo danach
            text = pattern.sub(lambda m: m.group(0) if _VERSION_BEFORE.search(text[max(0, m.start() - 24):m.start()])
                               else label, text)
        else:
            text = pattern.sub(label, text)
    return text


# Zugriffszeilen von uvicorn ("GET /files/Studio/<Projekt>/… HTTP/1.1"): Pfade unter /files nennen Projekt- und
# Dateinamen, Suchanfragen (?q=…, &folder=…) eigene Begriffe; beides kann Personennamen enthalten
_ACCESS_FILES = re.compile(r"(\"[A-Z]+ /files/)[^\" ]*")
_ACCESS_QUERY = re.compile(r"(\"[A-Z]+ /[^\" ?]*)\?[^\" ]*")


def _tail(path: Path, lines: int) -> list[str]:
    out = []
    for line in logtail.tail(path, lines):
        if _TRANSCRIPT_HEADER.match(line):
            continue
        line = re.sub(r"\x1b\[[0-9;]*m", "", line)  # ANSI-Farben aus ComfyUI-Logs, auf GitHub unlesbar
        line = _ACCESS_QUERY.sub(r"\1?…", _ACCESS_FILES.sub(r"\1<FILE>", line))
        out.append(line)
    return out


def _driver() -> str:
    """Treiber der Karte, auf der NVAI-open rechnet. nvidia-smi nur bei NVIDIA (seit 1.9.15): neben einer Arc oder Radeon
    kann eine kleine GeForce stecken, deren Treiber sagt hier nichts."""
    if gpu.vendor() in (None, "", "nvidia"):
        try:
            out = subprocess.run(["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
                                 capture_output=True, text=True, errors="replace", timeout=8,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if out.returncode == 0 and out.stdout.strip():
                return "NVIDIA " + out.stdout.strip().splitlines()[0]
        except (OSError, subprocess.SubprocessError):
            pass
    cards = [c for c in gpu.list_gpus() if c.get("driver")]
    maker = {"intel": "Intel", "nvidia": "NVIDIA"}.get(str(cards[0].get("vendor")), "AMD") if cards else ""
    return f"{maker} {cards[0]['driver']}" if cards else "?"


def _card_lines() -> list[str]:
    """Alle Grafikgeräte, die Windows meldet, was ausgebaute Karten hinterließen, und ob die Einrichtung passt (seit
    1.9.15). In GitHub-Issue #10 stand nur die längst ausgebaute Radeon im Bericht."""
    from . import card_change, display
    if sys.platform != "win32":
        return []
    present = display.adapters()
    names = {a["name"] for a in present}
    out = ["Adapters:     " + ("; ".join(f"{a['name']} (driver {a['driver'] or 'missing'})" for a in present) or "none")]
    gone = sorted({a["name"] for a in display._registered() if a["driver"] and a["name"] not in names})
    if gone:
        out.append("Removed:      " + "; ".join(gone))
    change = card_change.status()
    if change:
        build = card_change.installed_build()
        out.append(f"Card change:  {change['kind']}, set up for {build['kind']}"
                   + (f" ({', '.join(sorted(build['targets']))})" if build["targets"] else "")
                   + (f", needs {change['needs']}" if change["needs"] else "") + (", later chosen" if change["later"] else ""))
    return out


def _torch_version() -> str:
    """PyTorch im ComfyUI-venv laut dist-info, ohne Import: zeigt die CUDA- oder ROCm-Fassung (2.14.1+cu130,
    2.13.0+rocm…). Steht sonst nur am Anfang von comfyui.log, der nach vielen Aufträgen aus dem Bericht fällt."""
    venv = config.COMFY_ROOT / ".venv"
    for site in [venv / "Lib" / "site-packages", *venv.glob("lib/python*/site-packages")]:
        found = sorted(site.glob("torch-*.dist-info"))
        if found:
            return found[-1].name[len("torch-"):-len(".dist-info")]
    return "?"


def _ram_gb() -> str:
    from . import gpu
    gb = gpu.ram_gb()
    return f"{gb:.0f} GB" if gb else "?"


def _fmt_time(ts: float | None) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)) if ts else "-"


# ---------------------------------------------------------------- seit 1.6.0: was in GitHub-Issue #5 und #6 fehlte

_SECRET_KEY = re.compile(r"TOKEN|KEY|SECRET|PASSWORD|PASSWD|AUTH", re.IGNORECASE)


def _masked(env: dict[str, Any]) -> str:
    return " ".join(f"{k}={'***' if _SECRET_KEY.search(k) else v}" for k, v in sorted(env.items())) or "-"


def _comfy_launch() -> list[str]:
    """Womit ComfyUI zuletzt lief: Argumente und geänderte Umgebung (AMD-Vorgaben, comfy_start.json). Aus diesem
    Serverlauf, sonst die letzten „Args:“/„Env:“-Zeilen in comfyui.log (auch aus dem Lauf vor einem Absturz)."""
    out: list[str] = []
    launch = comfy.MAIN.launch
    if launch:
        out.append(f"ComfyUI args: {' '.join(str(a) for a in launch['args'])}")
        out.append(f"ComfyUI env:  {_masked(launch['env'])}")
    else:
        path = config.DATA_DIR / "comfyui.log"
        try:
            with path.open("rb") as f:
                f.seek(max(0, path.stat().st_size - 4 * 1024 * 1024))
                lines = f.read().decode("utf-8", errors="replace").splitlines()
        except OSError:
            lines = []
        start = max((i for i, ln in enumerate(lines) if ln.startswith("Start 20")), default=None)
        if start is not None:
            out.append(f"ComfyUI last: {lines[start][6:].strip()}")
            for ln in lines[start + 1:start + 4]:
                if ln.startswith("Args: "):
                    out.append(f"ComfyUI args: {ln[6:].strip()}")
                elif ln.startswith("Env: "):
                    env = dict(x.split("=", 1) for x in ln[5:].split() if "=" in x)
                    out.append(f"ComfyUI env:  {_masked(env)}")
    raw = None
    try:
        raw = (config.DATA_DIR / "comfy_start.json").read_text(encoding="utf-8-sig").strip()
    except OSError:
        pass
    if raw:
        try:
            import json
            data = json.loads(raw)
            if isinstance(data, dict) and isinstance(data.get("env"), dict):
                data["env"] = {k: ("***" if _SECRET_KEY.search(str(k)) else v) for k, v in data["env"].items()}
            raw = json.dumps(data, ensure_ascii=False)
        except ValueError:
            raw = raw[:400] + " (not valid JSON)"
        out.append(f"comfy_start.json: {raw[:600]}")
    return out


def _models_drive() -> str:
    """Laufwerk des Modellordners: Anschluss (NVMe, SATA, USB), Art (SSD, HDD), freier Platz und eine kurze Lesemessung
    am größten Modell ohne Windows-Cache, wie im Einrichtungsassistenten."""
    from . import setup_assistant as sa
    models_dir = config.COMFY_MODEL_DIR
    letter = sa._letter(models_dir)
    drive = sa._drives().get(letter) or {}
    sample = sa._largest_model(models_dir)
    speed = sa.read_speed(sample, limit_mb=384, limit_s=2.5) if sample else None
    kind = " ".join(x for x in (drive.get("bus"), drive.get("media")) if x) or "?"
    parts = [f"{letter or '?'}: {kind}"]
    if drive.get("model"):
        parts.append(str(drive["model"]))
    if drive.get("free_gb") is not None:
        parts.append(f"{drive['free_gb']} GB free")
    parts.append(f"read {speed:.0f} MB/s" if speed else "read speed not measured")
    return ", ".join(parts)


# Häufige Bugchecks bei GPU-Last; die Nummer steht in jedem Fall im Bericht
_BUGCHECKS = {
    0x0A: "IRQL_NOT_LESS_OR_EQUAL", 0x1A: "MEMORY_MANAGEMENT", 0x1E: "KMODE_EXCEPTION_NOT_HANDLED",
    0x3B: "SYSTEM_SERVICE_EXCEPTION", 0x4E: "PFN_LIST_CORRUPT", 0x50: "PAGE_FAULT_IN_NONPAGED_AREA",
    0x7E: "SYSTEM_THREAD_EXCEPTION_NOT_HANDLED", 0x9F: "DRIVER_POWER_STATE_FAILURE",
    0xD1: "DRIVER_IRQL_NOT_LESS_OR_EQUAL", 0xEF: "CRITICAL_PROCESS_DIED", 0x10E: "VIDEO_MEMORY_MANAGEMENT_INTERNAL",
    0x113: "VIDEO_DXGKRNL_FATAL_ERROR", 0x116: "VIDEO_TDR_FAILURE", 0x117: "VIDEO_TDR_TIMEOUT_DETECTED",
    0x119: "VIDEO_SCHEDULER_INTERNAL_ERROR", 0x124: "WHEA_UNCORRECTABLE_ERROR", 0x133: "DPC_WATCHDOG_VIOLATION",
    0x139: "KERNEL_SECURITY_CHECK_FAILURE", 0x1A8: "BUGCODE_ID_DRIVER",
}
_EVENTS_PS = (
    "$since = (Get-Date).AddDays(-30); $out = @(); "
    "try { Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='Microsoft-Windows-WER-SystemErrorReporting';"
    " Id=1001; StartTime=$since} -MaxEvents 5 -ErrorAction Stop | ForEach-Object { $out += [pscustomobject]@{"
    "Kind='bugcheck'; Time=$_.TimeCreated.ToString('s'); Code=''; Text=[string]$_.Message} } } catch {}; "
    "try { Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='Microsoft-Windows-Kernel-Power'; Id=41;"
    " StartTime=$since} -MaxEvents 5 -ErrorAction Stop | ForEach-Object { $out += [pscustomobject]@{Kind='power';"
    " Time=$_.TimeCreated.ToString('s'); Code=[string]$_.Properties[0].Value; Text=''} } } catch {}; "
    "try { Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='Display'; Id=4101; StartTime=$since}"
    " -MaxEvents 5 -ErrorAction Stop | ForEach-Object { $out += [pscustomobject]@{Kind='tdr';"
    " Time=$_.TimeCreated.ToString('s'); Code=''; Text=[string]$_.Message} } } catch {}; "
    "ConvertTo-Json -InputObject $out -Compress"
)


def _bugcheck_name(code: int) -> str:
    return _BUGCHECKS.get(code, "")


def _windows_events() -> list[str]:
    """Abstürze der letzten 30 Tage aus dem Windows-Ereignisprotokoll: Bluescreens mit Code (etwa 0x4E
    PFN_LIST_CORRUPT), unerwartetes Ausschalten (Kernel-Power 41: Strom weg oder Rechner hing) und zurückgesetzte
    Grafiktreiber (TDR, Ereignis 4101). Ohne Inhalte, nur Zeit, Code und Treibername."""
    if sys.platform != "win32":
        return []
    try:
        proc = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _EVENTS_PS],
                              capture_output=True, text=True, errors="replace", timeout=25,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        import json
        data = json.loads(proc.stdout.strip() or "[]")
    except (OSError, subprocess.SubprocessError, ValueError):
        return ["(Windows event log not readable)"]
    rows = data if isinstance(data, list) else [data]
    out = []
    for ev in sorted(rows, key=lambda e: str(e.get("Time") or ""), reverse=True):
        when = str(ev.get("Time") or "?").replace("T", " ")
        kind = ev.get("Kind")
        if kind == "bugcheck":
            m = re.search(r"0x[0-9a-fA-F]{8}", str(ev.get("Text") or ""))
            code = int(m.group(0), 16) if m else None
            name = _bugcheck_name(code) if code is not None else ""
            out.append(f"{when}  blue screen {m.group(0) if m else '?'} {name}".rstrip())
        elif kind == "power":
            try:
                code = int(str(ev.get("Code") or "0"))
            except ValueError:
                code = 0
            out.append(f"{when}  unexpected shutdown (Kernel-Power 41"
                       + (f", bugcheck 0x{code:08x} {_bugcheck_name(code)})".rstrip() if code else
                          ", no bugcheck: power cut or hang)"))
        elif kind == "tdr":
            m = re.search(r"\b(amdkmdag|nvlddmkm|atikmdag|igdkmd\w*|\w*kmd\w*)\b", str(ev.get("Text") or ""),
                          re.IGNORECASE)
            out.append(f"{when}  graphics driver reset (TDR, {m.group(1) if m else 'display driver'})")
    return out or ["(none in the last 30 days)"]


def _job_lines(j: Any) -> list[str]:
    """Zeile eines Auftrags samt Einstellungen und Fehler (ohne Prompt)."""
    params = j.params or {}
    took = f"{(j.finished_at - j.started_at):.0f} s" if j.finished_at and j.started_at else "-"
    model = params.get("model_id") or "-"
    size = f"{params.get('width')}x{params.get('height')}" if params.get("width") else ""
    out = [f"{_fmt_time(j.created_at)}  {str(j.kind):<14} {str(j.status):<9} {took:>6}  {model} {size}".rstrip()]
    detail = _job_detail(j)
    if detail:
        out.append("    " + detail)
    if j.error:
        out.append("    error: " + str(j.error).strip().replace("\n", "\n    "))
    return out


def _job_detail(j: Any) -> str:
    """Einstellungen eines Auftrags ohne Prompt und ohne Dateien: Länge, Weg, Vorlagen ja/nein, Beschleuniger, Seed,
    und ob er unterbrochen wurde oder Zwischenstände hat."""
    from . import resume
    p = j.params or {}
    bits: list[str] = []
    if p.get("frames") and p.get("fps"):
        try:
            bits.append(f"{int(p['frames'])} frames @ {float(p['fps']):g} fps")
        except (TypeError, ValueError):
            pass
    if p.get("quality") and p.get("quality") != "standard":
        bits.append(str(p["quality"]))
    for key, label in (("image_asset_id", "start image"), ("end_image_asset_id", "end image"), ("loop", "loop"),
                       ("chain_asset_id", "chained"), ("extend_asset_id", "extend"), ("audio_asset_id", "audio in"),
                       ("guide_asset_id", "layout"), ("temporal_upscale", "48 fps"), ("int8_attention", "int8 attn"),
                       ("hires", "hires"), ("mask_asset_id", "mask"), ("draft", "draft (first stage)"),
                       ("draft_asset_id", "final from a draft")):
        if p.get(key):
            bits.append(label)
    if p.get("reference_asset_ids"):
        bits.append(f"{len(p['reference_asset_ids'])} ref")
    for key in ("steps", "cfg", "batch_size"):
        if p.get(key) not in (None, "", 1 if key == "batch_size" else None):
            bits.append(f"{key}={p[key]}")
    if p.get("loras"):
        bits.append(f"{len(p['loras'])} lora")
    seed = p.get("seed") if p.get("seed") is not None else p.get("run_seed")
    if seed is not None:
        bits.append(f"seed={seed}")
    if getattr(j, "interrupted", False):
        bits.append(f"INTERRUPTED at {round((j.progress or 0) * 100)} %")
    elif j.status in ("cancelled", "error") and j.progress:
        bits.append(f"stopped at {round(j.progress * 100)} %")
    saved = resume.info(j.id) if j.status in ("cancelled", "error") else None
    if saved:
        bits.append(f"saved stages {'+'.join(saved['stages'])}")
    return ", ".join(bits)


def build(description: str) -> dict[str, Any]:
    """Bericht als Text plus Kurzangaben fuer den Issue-Text. Scheitert er (13.12.2026: „Internal Server Error“ auf
    einer Radeon direkt nach einem abgebrochenen Auftrag, Grund unbekannt), kommt ein kurzer Bericht mit dem Grund,
    statt dass der Nutzer gar nichts in der Hand hat."""
    try:
        return _build(description)
    except Exception as exc:  # noqa: BLE001 - der kurze Bericht nennt den Fehler
        return _fallback(description, exc)


def _safe(what: str, fn: Any, problems: list[str], default: Any) -> Any:
    """Einen Teil des Berichts holen; scheitert er, steht der Grund unter „Report problems“ und es geht weiter."""
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 - der Bericht entsteht auch ohne diesen Teil
        problems.append(f"{what}: {type(exc).__name__}: {exc}")
        return default


def _fallback(description: str, exc: BaseException) -> dict[str, Any]:
    """Kurzer Bericht, wenn der volle scheitert: Version, System, der Fehler samt Aufrufstelle, die letzten Fehler der
    Aufträge und das Ende des Server-Logs. Jeder Teil abgesichert."""
    import traceback
    problems: list[str] = []
    now = time.time()
    local = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now))
    offset = time.strftime("%z", time.localtime(now))
    graphics = _safe("graphics", lambda: "; ".join(str(g.get("name") or "?") for g in gpu.list_gpus()) or "none found",
                     problems, "?")
    vendor = _safe("vendor", lambda: gpu.vendor() or "?", problems, "?")
    driver = _safe("driver", _driver, problems, "?")
    torch_version = _safe("torch", _torch_version, problems, "?")
    trace = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).strip().splitlines()[-40:]
    out = ["NVAI-open problem report (short: the full report failed)", "=" * 56,
           f"Created:      {local} (UTC{offset[:3]}:{offset[3:]})", "", "Description", "-----------",
           description.strip() or "(none)", "", "System", "------",
           f"NVAI-open:    {__version__}", f"OS:           {platform.platform()}",
           f"Python:       {platform.python_version()}", f"Graphics:     {graphics}", f"Vendor:       {vendor}",
           f"Driver:       {driver}", f"PyTorch:      {torch_version}", "",
           "Why the full report failed", "--------------------------", *trace, ""]
    errors = _safe("jobs", lambda: [f"{_fmt_time(j.created_at)}  {j.kind}  {(j.error or '').strip()[:400]}"
                                    for j in db.list_jobs(limit=25) if j.status == "error"][:8], problems, [])
    out += ["Recent job errors", "-----------------", *(errors or ["(none)"]), ""]
    tail = _safe("nvai-server.log", lambda: _tail(config.DATA_DIR / "nvai-server.log", 150), problems, [])
    if tail:
        out += [f"nvai-server.log (last {len(tail)} lines)", "-" * 38, *tail, ""]
    if problems:
        out += ["Report problems", "---------------", *problems]
    try:
        text = anonymize("\n".join(out)) + "\n"
    except Exception:  # noqa: BLE001 - dann eben ohne Anonymisieren der Namen, nur die Muster
        text = "\n".join(out) + "\n"
        for pattern, label in _PATTERNS:
            text = pattern.sub(label, text)
    return {
        "filename": f"nvai-report-{time.strftime('%Y%m%d-%H%M%S', time.localtime(now))}.txt",
        "text": text,
        "created_at": now,
        "summary": {"version": __version__, "os": platform.platform(), "graphics": graphics, "driver": driver,
                    "torch": torch_version, "last_error": f"report failed: {type(exc).__name__}: {exc}"[:600],
                    "time": f"{local} (UTC{offset[:3]}:{offset[3:]})"},
        "issues_url": ISSUES_URL,
    }


def _build(description: str) -> dict[str, Any]:
    problems: list[str] = []
    now = time.time()
    local = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now))
    utc = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))
    offset = time.strftime("%z", time.localtime(now))
    gpus = gpu.list_gpus()
    gpu_text = "; ".join(f"GPU {g['index']}: {g['name']} ({g.get('vram_total_gb', '?')} GB"
                         + (f", {g['arch']}" if g.get("arch") else "") + ")" for g in gpus) or "none found"
    torch_version = _torch_version()
    jobs = db.list_jobs(limit=25)
    last_error = next((j.error for j in jobs if j.status == "error" and j.error), None)

    out: list[str] = [
        "NVAI-open problem report",
        "========================",
        f"Created:      {local} (UTC{offset[:3]}:{offset[3:]}) / {utc}",
        "",
        "Description",
        "-----------",
        description.strip() or "(none)",
        "",
        "System",
        "------",
        f"NVAI-open:    {__version__} ({'setup' if 'Programs' in str(config.ROOT) else 'source'})",
        f"ComfyUI:      {comfy.installed_version() or '?'}",
        f"OS:           {platform.platform()}",
        f"Python:       {platform.python_version()}",
        f"RAM:          {_ram_gb()}",
        f"Graphics:     {gpu_text}",
        f"Vendor:       {gpu.vendor() or '?'}",
        f"Driver:       {_driver()}",
        f"PyTorch:      {torch_version}",
    ]
    try:
        models_drive = _models_drive()
    except Exception as exc:  # noqa: BLE001 - der Bericht entsteht auch ohne diese Zeile
        models_drive = f"? ({type(exc).__name__})"
    try:
        out += _card_lines()
    except Exception as exc:  # noqa: BLE001 - der Bericht entsteht auch ohne diese Zeilen
        out.append(f"Adapters:     ? ({type(exc).__name__})")
    out.append(f"Models:       {models_drive}")
    out += _comfy_launch()
    if len(gpus) > 1:
        out.append(f"Assignment:   {gpu.assignment()} (separate text backend: {gpu.separate_text_backend()}, "
                   f"second card: {gpu.second_state()})")
    mode = gpu.cpu_mode()
    if mode:
        # Karte ohne CUDA/ROCm (GitHub-Issue #3): Bilder und Videos ueber die Vulkan-Engine, sonst der Prozessor
        from . import audiocpp, sdcpp
        compute = ("images and video through the Vulkan engine (stable-diffusion.cpp)" if sdcpp.active() else
                   "images and video on the processor")
        compute += ("; sound and voice through audio.cpp (Vulkan)" if audiocpp.active() else
                    "; sound on the processor")
        out.append(f"Compute:      {compute} (reason: {mode.get('reason')})")
        plan = sdcpp.vram_plan() if sdcpp.active() else None
        if plan:
            # Grenze der Vulkan-Engine (GitHub-Issue #10, seit 1.9.15): woraus sie ermittelt ist, eigene Wahl, Treibergrenze
            own = plan["choice_gb"] is not None
            used = "?" if plan["used_gb"] is None else f"{plan['used_gb']:g}"
            out.append(f"Vulkan memory: {plan['limit_gb']:g} GB ({'own setting, ' if own else 'automatic, '}"
                       f"recommended {plan['recommended_gb']:g}; card {plan['total_gb']:g}, other programs {used}), "
                       f"largest tensor {gpu.vulkan_tensor_limit() >> 30} GiB")
    optional = gpu.rocm_optional()
    if optional is not None:
        # RX 5000, RX 6500/6400 (seit 0.5.38): ROCm eingerichtet und geprueft, gewaehlt oder nicht
        targets = ", ".join(str(x) for x in optional.get("targets") or []) or "?"
        out.append(f"ROCm:         set up for {targets} (experimental), "
                   + ("chosen: ComfyUI computes on the card" if not mode else "not chosen (Vulkan is the default)"))
    if not mode:
        from . import engine, sdcpp
        eff = engine.effective()
        if eff["engine"] == "sdcpp":
            # Wahl unter „Deine Hardware“ (seit 0.5.35): SDXL und Wan 2.1 1.3B ueber sd.cpp, der Rest ueber ComfyUI
            out.append(f"Engine:       stable-diffusion.cpp ({eff['backend']}, "
                       f"{'ready' if sdcpp.active() else 'not installed yet'}) for SDXL and Wan 2.1 1.3B; ComfyUI for the rest")
    active = registry.get_active_models()
    installed = sorted(e["id"] for e in registry.all_entries() if registry.is_installed(e))
    out += [
        f"Active:       {', '.join(f'{k}={v}' for k, v in active.items() if v) or '-'}",
        f"Installed:    {', '.join(installed) or '-'}",
        "",
        "Recent jobs (newest first, without prompts)",
        "-------------------------------------------",
    ]
    for j in jobs:
        out += _safe(f"job {getattr(j, 'id', '?')}", lambda j=j: _job_lines(j), problems,
                     [f"{_fmt_time(getattr(j, 'created_at', None))}  {getattr(j, 'kind', '?')} (not readable)"])
    if not jobs:
        out.append("(none)")
    events = _safe("windows events", _windows_events, problems, [])
    if events:
        out += ["", "Windows: crashes, power loss, driver resets (last 30 days)",
                "---------------------------------------------------------", *events]
    for name, lines in LOGS:
        tail = _safe(name, lambda name=name, lines=lines: _tail(config.DATA_DIR / name, lines), problems, [])
        if not tail:
            continue
        out += ["", f"{name} (last {len(tail)} lines)", "-" * (len(name) + 20), *tail]
    if problems:
        out += ["", "Report problems (these parts are missing above)", "-----------------------------------------------",
                *problems]
    text = anonymize("\n".join(out)) + "\n"
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    return {
        "filename": f"nvai-report-{stamp}.txt",
        "text": text,
        "created_at": now,
        "summary": {
            "version": __version__,
            "os": platform.platform(),
            "graphics": anonymize(gpu_text),
            "driver": _driver(),
            "torch": torch_version,
            "last_error": anonymize(last_error.strip())[:600] if last_error else None,
            # seit 1.6.0: Laufwerk der Modelle und der letzte Absturz von Windows (Bluescreen, Strom weg)
            "models": anonymize(models_drive),
            "crash": next((e for e in events if "blue screen" in e or "unexpected" in e), None),
            "time": f"{local} (UTC{offset[:3]}:{offset[3:]})",
        },
        "issues_url": ISSUES_URL,
    }
