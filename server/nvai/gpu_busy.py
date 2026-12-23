"""Ist die GPU frei? (seit 1.9.11) Fremde Prozesse auf der Grafikkarte vor langen Aufträgen erkennen und melden.

Nutzer 19.12.2026: „GPU FREI? AUCH IM STUDIO!!!!!“ Anlass: Ein
Vergleichslauf rechnete neben einem ruhenden KI-Worker eines anderen Projekts; früher halbierten Video-Tabs in Chrome
das Tempo von LTX-2.5 (notizen/gpu.md). Was die eigene Arbeit ist, zählt nicht: der Server selbst und alles, was von ihm
abstammt (ComfyUI, Worker, tela, sd.cpp, audio.cpp).

Quelle unter Windows: die Leistungsindikatoren „GPU Engine“ (Last je Prozess und Engine, auch für Radeon und Intel) und
„GPU Process Memory“ (Speicher auf der Karte je Prozess), dazu die Prozessliste mit Elternprozess für den eigenen Baum. Ein
PowerShell-Aufruf mit zwei Proben im Abstand von 1 s, rund 2–3 s; das Ergebnis gilt 10 s. Andere Systeme: frei.

Belegt heißt: ein fremder Prozess mit mindestens BUSY_PCT % Last auf den Rechen-Engines (3D, Compute, CUDA, Video), oder
ein fremder Prozess, der mindestens BUSY_VRAM_GB GB Grafikspeicher hält. Fenster und Desktop (dwm, explorer, csrss …)
melden wir mit, sie machen die Karte aber nicht „belegt“.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from typing import Any

from .i18n import t

BUSY_PCT = 5.0       # Chrome mit Video-Tab: wenige Prozent 3D/Video genügten, um LTX-2.5 zu halbieren
BUSY_VRAM_GB = 2.0   # fremder Speicher, der einem 16-GB-Video spürbar Blöcke im Grafikspeicher kostet
LIST_VRAM_MB = 200   # ab hier taucht ein fremder Prozess in der Liste auf
CACHE_S = 10.0
# Desktop und Fenstersystem: immer etwas Last, kein Grund zu warten
DESKTOP = {"dwm", "csrss", "explorer", "system", "idle", "textinputhost", "shellexperiencehost", "searchhost",
           "startmenuexperiencehost", "applicationframehost", "lockapp", "shellhost", "widgets", "ctfmon",
           "systemsettings", "crossdeviceresume", "windowsterminal", "conhost", "openconsole", "msedgewebview2"}
# Terminals zeichnen ihre Ausgabe mit 3–8 % 3D-Last (gemessen 19.12. mit laufender gputaskman-Anzeige): kein Grund zu warten
# Engine-Namen kommen klein geschrieben aus den Zählern (engtype_3d, engtype_compute_0, engtype_cuda …); Copy zählt nicht
COMPUTE_ENGINES = ("3d", "compute", "cuda", "video", "graphics")

_SCRIPT = r"""
param([int]$Root)
$ErrorActionPreference = 'SilentlyContinue'
$procs = Get-CimInstance Win32_Process | Select-Object ProcessId, ParentProcessId, Name
$children = @{}
foreach ($p in $procs) { $k = [int]$p.ParentProcessId; if (-not $children.ContainsKey($k)) { $children[$k] = @() }; $children[$k] += [int]$p.ProcessId }
$own = @{}; $todo = New-Object System.Collections.Stack; $todo.Push($Root)
while ($todo.Count -gt 0) { $x = $todo.Pop(); if ($own.ContainsKey($x)) { continue }; $own[$x] = $true; if ($children.ContainsKey($x)) { foreach ($c in $children[$x]) { if ($c -ne $x) { $todo.Push($c) } } } }
$names = @{}; foreach ($p in $procs) { $names[[int]$p.ProcessId] = $p.Name }
$eng = Get-Counter '\GPU Engine(*)\Utilization Percentage' -SampleInterval 1 -MaxSamples 2
$util = @{}
foreach ($set in $eng) { foreach ($s in $set.CounterSamples) {
  if ($s.InstanceName -match 'pid_(\d+)_.*engtype_([A-Za-z0-9]+)') {
    $id = [int]$Matches[1]; $type = $Matches[2]
    if (-not $util.ContainsKey($id)) { $util[$id] = @{} }
    if (-not $util[$id].ContainsKey($type)) { $util[$id][$type] = 0.0 }
    $util[$id][$type] += $s.CookedValue / 2.0
  } } }
$mem = Get-Counter '\GPU Process Memory(*)\Local Usage'
if (-not $mem) { $mem = Get-Counter '\GPU Process Memory(*)\Dedicated Usage' }
$ded = @{}
foreach ($s in $mem.CounterSamples) { if ($s.InstanceName -match 'pid_(\d+)_') { $id = [int]$Matches[1]; $ded[$id] = $ded[$id] + $s.CookedValue } }
$ids = @($util.Keys) + @($ded.Keys) | Sort-Object -Unique
$out = foreach ($id in $ids) {
  $e = @{}; if ($util.ContainsKey($id)) { foreach ($k in $util[$id].Keys) { $e[$k] = [math]::Round($util[$id][$k], 1) } }
  [pscustomobject]@{ pid = $id; name = [string]$names[$id]; own = [bool]$own.ContainsKey($id); engines = $e;
                     vram_mb = [math]::Round(($ded[$id]) / 1MB, 0) }
}
@($out) | ConvertTo-Json -Depth 4 -Compress
"""

_cache: dict[str, Any] = {}
_lock = threading.Lock()


def _total_vram_mb() -> float:
    from . import gpu
    try:
        return float(gpu.vram_gb() or 0) * 1024
    except Exception:  # noqa: BLE001
        return 0.0


def _port_owners() -> set[int]:
    """Prozesse, die auf den Ports unserer Rechner lauschen (ComfyUI, 3D, Sprache, Entwürfe). Lief einer davon schon,
    als dieser Server startete (Neustart nach einem Absturz, ComfyUI von Hand), stammt er nicht vom Server ab, rechnet
    aber für ihn: Bis 1.9.15 hielt die Prüfung ihn für ein fremdes Programm und sperrte lange Aufträge."""
    from urllib.parse import urlsplit

    from . import config, mesh_workers
    ports = {urlsplit(u).port for u in (config.COMFY_URL, config.COMFY_TEXT_URL)}
    ports |= {w.port for w in mesh_workers.all_workers()}
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, timeout=10,
                             errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    pids = set()
    for line in out.splitlines():
        col = line.split()
        # lauschend = keine Gegenstelle („0.0.0.0:0“); das Wort dafür ist je Windows-Sprache ein anderes
        if len(col) >= 5 and col[2].endswith(":0") and col[-1].isdigit() and col[1].rpartition(":")[2].isdigit() \
                and int(col[1].rpartition(":")[2]) in ports:
            pids.add(int(col[-1]))
    return pids


def snapshot() -> list[dict[str, Any]]:
    """Alle Prozesse mit GPU-Last oder -Speicher (eigene mit own=True). Leer außerhalb von Windows oder bei Fehlern."""
    if sys.platform != "win32":
        return []
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
             "& {" + _SCRIPT + "} -Root " + str(os.getpid())],
            capture_output=True, text=True, timeout=25, encoding="utf-8", errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        data = json.loads(proc.stdout.strip() or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    rows = data if isinstance(data, list) else [data]
    total = _total_vram_mb()
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        vram = float(r.get("vram_mb") or 0)
        # „Local Usage“ statt „Dedicated Usage“ (seit 1.10.0): Der zweite Zähler nannte für dwm 12,5 statt 0,5 GB (gemessen
        # 23.12.2026) und für Launcher über 50 GB; was nicht in die Karte passt, bleibt trotzdem draußen
        if total and vram > total:
            vram = 0.0
        engines = {k: float(v) for k, v in (r.get("engines") or {}).items()}
        name = str(r.get("name") or "").removesuffix(".exe")
        out.append({"pid": int(r.get("pid") or 0), "name": name, "own": bool(r.get("own")),
                    "load_pct": round(sum(v for k, v in engines.items() if k.lower().startswith(COMPUTE_ENGINES)), 1),
                    "engines": {k: v for k, v in engines.items() if v >= 0.5}, "vram_mb": round(vram)})
    return out


def check(force: bool = False) -> dict[str, Any]:
    """{"free", "busy": [...], "others": [...], "checked_at", "text"}: busy = fremde Prozesse, die die Karte belegen,
    others = alle fremden mit nennenswerter Last oder ab LIST_VRAM_MB Speicher. Höchstens alle CACHE_S Sekunden neu."""
    with _lock:
        if not force and _cache and time.time() - _cache.get("checked_at", 0) < CACHE_S:
            return dict(_cache)
        rows = snapshot()
        if any(not r["own"] and r["name"].lower().startswith(("python", "tela", "sd-server")) for r in rows):
            ours = _port_owners()
            rows = [{**r, "own": True} if r["pid"] in ours else r for r in rows]
        others = [r for r in rows if not r["own"] and (r["load_pct"] >= 1.0 or r["vram_mb"] >= LIST_VRAM_MB)]
        busy = [r for r in others if r["name"].lower() not in DESKTOP
                and (r["load_pct"] >= BUSY_PCT or r["vram_mb"] >= BUSY_VRAM_GB * 1024)]
        others.sort(key=lambda r: (-r["load_pct"], -r["vram_mb"]))
        busy.sort(key=lambda r: (-r["load_pct"], -r["vram_mb"]))
        result = {"free": not busy, "busy": busy, "others": others, "checked_at": time.time(),
                  "supported": sys.platform == "win32", "text": describe(busy)}
        _cache.clear()
        _cache.update(result)
        return dict(result)


def describe(busy: list[dict[str, Any]]) -> str:
    """Kurzer Satz für Fortschrittszeile, Hinweis und MCP: „GPU nicht frei: game.exe 87 %, python.exe 2,1 GB“."""
    if not busy:
        return ""
    parts = []
    for r in busy[:4]:
        bits = []
        if r["load_pct"] >= BUSY_PCT:
            bits.append(f"{r['load_pct']:.0f} %")
        if r["vram_mb"] >= 100:
            bits.append(f"{r['vram_mb'] / 1024:.1f} GB")
        parts.append(f"{r['name']} (PID {r['pid']}" + (", " + ", ".join(bits) if bits else "") + ")")
    return t("GPU nicht frei: ", "GPU not free: ") + "; ".join(parts)


def last() -> dict[str, Any] | None:
    """Das letzte Ergebnis ohne neue Messung (für die häufige Statusabfrage); None, solange noch nie geprüft wurde."""
    with _lock:
        return dict(_cache) if _cache else None
