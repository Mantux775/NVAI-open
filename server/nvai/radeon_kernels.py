"""NVAI-opens eigene Rechenkerne auf einer Radeon ab RDNA 3 freigeben (seit 1.18.0).

Auf GeForce-Karten dekodieren sie LTX-2.5 in einem Drittel der Zeit (comfy_nodes/nvai_ltx_decode.py) und sparen je Rechenschritt einen Teil der Wege
durch den Speicher (nvai_ltx_fast.py). Für Radeons sind sie übersetzt und in einem
Emulator nachgerechnet, eine echte Karte hatten wir nicht. Deshalb prüft sie jeder Rechner selbst, vor dem ersten Clip von LTX-2.5 und einmal je
Karte, Treiber und Paketfassung: workers/radeon_kernels.py rechnet sie in einem eigenen Prozess klein nach und misst, welcher Zuschnitt dort am
schnellsten ist. Nur ein bestandenes Ergebnis gibt sie für ComfyUI frei (NVAI_RADEON_KERNELS), und der Knoten vergleicht dann noch am echten Decoder
beide Wege, Bild und Zeit. Geht etwas davon schief, rechnet ComfyUI wie bisher.

Ergebnis in <Daten>/radeon_kernels.json. Es steht schon vor dem Start der Prüfung als „nicht bestanden“ da: Stürzt dabei der Treiber oder der Rechner
ab, wiederholt sie sich nicht. Schalter im Klappmenü der Karte: attention.json {"kernels": false}.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

from . import attention, config, gpu
from .i18n import t

LOG = logging.getLogger("nvai")
NODE = Path(__file__).parent / "comfy_nodes" / "nvai_ltx_decode.py"
BLOCKS = NODE.with_name("nvai_ltx_fast.py")
WORKER = Path(__file__).parents[1] / "workers" / "radeon_kernels.py"
NODE_CLASS = "NVAILTXDecode"
CHECK_S = 300.0


def _file() -> Path:
    return config.DATA_DIR / "radeon_kernels.json"


def log_path() -> Path:
    return config.DATA_DIR / "radeon-kernels.log"


def _testing() -> bool:
    """Prüfstand: derselbe Ablauf auf einer GeForce (mit NVAI_SIMULATE_GPU="AMD Radeon …:16")"""
    return os.environ.get("NVAI_RADEON_TEST") == "1"


def _site() -> Path:
    return config.COMFY_ROOT / ".venv" / "Lib" / "site-packages"


def _version(package: str) -> str | None:
    """Fassung laut dist-info, ohne den Import von PyTorch"""
    for d in _site().glob(f"{package}-*.dist-info"):
        return d.name[len(package) + 1:-len(".dist-info")]
    return None


def supported() -> bool:
    """Eine Radeon mit Matrix-Einheiten rechnet, und Triton ist da (ROCm 10; die Umgebung mit ROCm 7.2.1 hat es nicht)."""
    return bool(attention.radeon_arch()) and _version("triton_windows") is not None


def key() -> str:
    """Wozu ein Ergebnis gehört. Ändert sich etwas davon, gilt es nicht mehr."""
    card = gpu.detect() or {}
    return "|".join([str(card.get("arch")), str(card.get("name")), f"torch {_version('torch')}", f"triton {_version('triton_windows')}",
                     f"driver {card.get('driver')}", hashlib.sha256(b"".join(f.read_bytes() for f in (NODE, BLOCKS, WORKER))).hexdigest()[:12]])


def result() -> dict[str, Any] | None:
    """Das Ergebnis der Prüfung für genau diese Karte und diese Pakete, sonst None"""
    try:
        found = json.loads(_file().read_text(encoding="utf-8"))
        return found if isinstance(found, dict) and found.get("key") == key() else None
    except (OSError, ValueError):
        return None


def needed() -> bool:
    return supported() and attention.settings()["kernels"] and (_testing() or not gpu.simulated_card()) and result() is None


def environment() -> dict[str, str]:
    """Zusätzliche Umgebung für ComfyUI: nur mit bestandener Prüfung und eingeschaltetem Schalter"""
    if not supported() or not attention.settings()["kernels"] or not (result() or {}).get("ok"):
        return {}
    return {"NVAI_RADEON_KERNELS": str(_file()), **_compiler()}


def _compiler() -> dict[str, str]:
    """Triton übersetzt für jeden Kern einen kleinen Starter in C. Für Radeons nimmt es dafür clang-cl aus ROCm, und der braucht Visual Studio. Der
    mitgelieferte TinyCC kommt ohne aus; auf GeForce-Karten nimmt Triton ihn ohnehin."""
    tcc = _site() / "triton" / "runtime" / "tcc" / "tcc.exe"
    return {"CC": str(tcc)} if tcc.exists() else {}


def _write(data: dict[str, Any]) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(data, indent=1), encoding="utf-8")


def check() -> dict[str, Any]:
    """Die Prüfung, ein bis zwei Minuten. Ruft ready() in einem Thread auf, solange ComfyUI nicht rechnet."""
    from . import comfy
    mine = key()
    _write({"ok": False, "step": "start", "key": mine, "at": time.time()})
    args = [str(comfy.comfy_python()), "-X", "utf8", str(WORKER), str(NODE), str(_file()), mine]
    env = {**os.environ, **_compiler()}
    if _testing():
        args.append("--cuda")
    elif (hip := gpu.hip_main_device()) is not None:  # dieselbe Karte wie ComfyUI, nicht die Radeon im Prozessor
        env["HIP_VISIBLE_DEVICES"] = str(hip)
    began, why = time.time(), ""
    with log_path().open("a", encoding="utf-8", errors="replace") as log:
        log.write(f"\n{'=' * 60}\n{time.strftime('%Y-%m-%d %H:%M:%S')} {mine}\n")
        log.flush()
        try:
            code = subprocess.run(args, cwd=str(config.DATA_DIR), stdout=log, stderr=subprocess.STDOUT, env=env, timeout=CHECK_S,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode
            why = "" if code in (0, 1) else f"exit code {code & 0xFFFFFFFF:#x}"
        except subprocess.TimeoutExpired:
            why = f"no answer after {CHECK_S:.0f} s"
        except OSError as e:
            why = f"{type(e).__name__}: {e}"
        found = result() or {"ok": False, "step": "start", "key": mine}
        if not found["ok"] and not found.get("error"):  # abgestürzt: step sagt, woran
            found["error"] = why or "ended without a result"
        found.update(at=time.time(), seconds=round(time.time() - began, 1))
        _write(found)
        log.write(f"{'ok' if found['ok'] else 'failed at ' + str(found.get('step'))}: {found.get('error') or found.get('shapes')}\n"
                  f"blocks: {'ok' if found.get('blocks') else found.get('blocks_error') or 'not checked'}\n")
    LOG.info("Eigene Kerne auf der Radeon: %s (%.0f s)", "geprüft" if found["ok"] else f"nicht frei, {found.get('error')}", found["seconds"])
    return found


async def ready(graph: dict[str, Any], on_progress: Callable[[float, str], None] | None) -> None:
    """Vor einem Lauf mit dem Dekodier-Knoten: fehlt die Prüfung für diese Karte, jetzt nachholen. ComfyUI macht so lange Platz: Es soll die Zeiten
    nicht stören, bei einem Absturz nichts verlieren und danach mit dem Ergebnis starten."""
    if not any(isinstance(n, dict) and n.get("class_type") == NODE_CLASS for n in graph.values()) or not await asyncio.to_thread(needed):
        return
    from . import comfy
    if on_progress:
        on_progress(0.0, t("prüft die schnellen Rechenkerne auf dieser Radeon (einmalig, ein bis zwei Minuten)",
                           "checks the fast compute kernels on this Radeon (once, one to two minutes)"))
    await comfy.main().shutdown()
    await asyncio.to_thread(check)
    await comfy.main().ensure()


def state() -> dict[str, Any]:
    """Fürs Klappmenü der Karte: status off, pending (Prüfung steht aus), ok oder failed; blocks: auch die Kerne der Rechenschritte sind frei; reason
    nennt den Grund auf Englisch."""
    if not supported():
        return {"supported": False, "on": False, "status": "off", "blocks": False, "reason": None}
    on, found = attention.settings()["kernels"], result()
    status = "off" if not on else "pending" if found is None else "ok" if found.get("ok") else "failed"
    return {"supported": True, "on": on, "status": status, "blocks": status == "ok" and found.get("blocks") is True, "reason": str(found.get("error") or "")[:300] if status == "failed" else None}


def reset() -> None:
    """Ein nicht bestandenes Ergebnis vergessen: Aus- und wieder Einschalten prüft neu."""
    if not (result() or {}).get("ok"):
        _file().unlink(missing_ok=True)
