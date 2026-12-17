"""PyTorch auf einer Radeon absichern, für alles, was NVAI-open außerhalb von ComfyUI rechnet: die Sprach-Worker und die
Audio-Werkzeuge (seit 1.9.10). Auf NVIDIA ändert prepare() nichts.

Zwei Fehler der Windows-Pakete von ROCm, denen ComfyUI selbst ausweicht, unsere eigenen Prozesse bis 1.9.9 aber nicht:

1. MIOpen übersetzt BatchNorm, LSTM und GRU erst beim ersten Gebrauch, und in den Paketen bis ROCm 10.0 fehlt ihm dafür
   eine C++-Kopfdatei ('type_traits' file not found). PyTorch meldet nur „miopenStatusUnknownError“ (ROCm/MIOpen#3956,
   ROCm/TheRock#9206; behoben in ROCm/rocm-libraries#13437). Unter ROCm steht torch.backends.cudnn.enabled für MIOpen:
   Abgeschaltet rechnet PyTorch diese Schichten mit eigenen Kernen. Chatterbox auf einer RTX 5060 Ti ohne cuDNN: gleiche
   Zeit je Take, gleiche Stimmähnlichkeit.
2. Flash-Attention (AOTriton) gibt sich auf manchen Karten (RX 9060 XT) als nutzbar aus und scheitert erst beim Rechnen
   (hipErrorInvalidValue). PyTorchs „Efficient Attention“ läuft unter ROCm ebenfalls über AOTriton. Gewöhnliche
   Matrixprodukte statt dessen: rund 10 % mehr Zeit je Take.

Dazu lesbare Meldungen: Ein unerwarteter Fehler in einem Worker kam beim Nutzer als „Internal Server Error“ an, der
Grund stand nur im Protokoll.

Eigenständig wie die Worker: importiert nichts aus `nvai`, torch und fastapi erst beim Aufruf.
"""
from __future__ import annotations

import os
import re
import traceback
from pathlib import Path
from typing import Any, Callable

_state: dict[str, Any] | None = None

# Woran man einen Fehler der Karte oder ihres Treibers erkennt (Text der Ausnahme, klein geschrieben)
_GPU_WORDS = ("miopen", "hip error", "hiperror", "cuda", "cudnn", "cublas", "cufft", "rocblas", "hipblas", "rocfft",
              "hipfft", "comgr", "out of memory")


def prepare(tag: str, attention: str = "plain") -> dict[str, Any]:
    """Vor dem ersten Modell auf der Karte aufrufen; weitere Aufrufe tun nichts. Gibt zurück, was gilt (leer auf NVIDIA
    und ohne Karte), und schreibt auf einer Radeon eine Zeile ins Protokoll.

    attention: "plain" = immer gewöhnliche Matrixprodukte (kurze Folgen wie Sprache, dort bringt Flash-Attention nichts);
    "probe" = Flash-Attention behalten, wenn sie auf dieser Karte dasselbe rechnet (lange Folgen im Audio-Bereich)."""
    global _state
    import torch

    if _state is not None or not getattr(torch.version, "hip", None) or not torch.cuda.is_available():
        return _state or {}
    if os.environ.get("NVAI_ENABLE_MIOPEN") != "1":  # nur für Messungen
        torch.backends.cudnn.enabled = False
    why = "" if attention == "plain" else _flash_problem(torch)
    plain = attention == "plain" or bool(why)
    if plain:
        _use_plain_attention(torch)
    _state = {"card": torch.cuda.get_device_name(0), "rocm": str(torch.version.hip), "torch": torch.__version__,
              "miopen": bool(torch.backends.cudnn.enabled), "attention": "plain" if plain else "flash"}
    if why:
        _state["flash_problem"] = why
    print(f"[{tag}] Radeon: {_state['card']}, ROCm {_state['rocm']}, PyTorch {_state['torch']}; "
          f"MIOpen {'an' if _state['miopen'] else 'aus'}, Attention {_state['attention']}"
          + (f" (Flash-Attention: {why})" if why else ""), flush=True)
    return _state


def state() -> dict[str, Any]:
    return dict(_state or {})


def _use_plain_attention(torch: Any) -> None:
    from torch.nn.attention import SDPBackend, sdpa_kernel

    functional = torch.nn.functional
    original = functional.scaled_dot_product_attention

    def scaled_dot_product_attention(*args: Any, **kwargs: Any) -> Any:
        # Je Aufruf und ganz innen gesetzt: gilt so auch in Code, der Flash-Attention ausdrücklich einschaltet (der
        # Perceiver in Chatterbox tut das per sdp_kernel, ein Schalter für den ganzen Prozess reicht dort nicht)
        with sdpa_kernel(SDPBackend.MATH):
            return original(*args, **kwargs)

    functional.scaled_dot_product_attention = scaled_dot_product_attention
    torch.backends.cuda.enable_flash_sdp(False)  # für Aufrufe aus C++, die nicht durch die Funktion oben gehen
    torch.backends.cuda.enable_mem_efficient_sdp(False)
    torch.backends.cuda.enable_math_sdp(True)


def _flash_problem(torch: Any) -> str:
    """Rechnet kleine Attention-Aufrufe einmal auf dem Weg, den PyTorch selbst wählt, und einmal mit gewöhnlichen
    Matrixprodukten. Leer, wenn beides übereinstimmt, sonst der Grund."""
    from torch.nn.attention import SDPBackend, sdpa_kernel

    sdpa = torch.nn.functional.scaled_dot_product_attention
    try:
        rng = torch.Generator().manual_seed(1)
        mask = torch.ones(96, 96, dtype=torch.bool, device="cuda").tril()
        for dtype in (torch.float32, torch.bfloat16, torch.float16):
            q, k, v = (torch.randn(2, 4, 96, 64, generator=rng).to("cuda", dtype) for _ in range(3))
            for m in (None, mask):  # ohne Maske nimmt PyTorch Flash-, mit Maske Efficient-Attention
                fast = sdpa(q, k, v, attn_mask=m)
                with sdpa_kernel(SDPBackend.MATH):
                    plain = sdpa(q, k, v, attn_mask=m)
                torch.cuda.synchronize()
                diff = float((fast.float() - plain.float()).abs().max())  # holt auch einen nur vorgemerkten Fehler ab
                if not diff < 0.02:  # so herum auch bei NaN
                    return f"rechnet falsch, Abweichung {diff:.3g} mit {str(dtype).replace('torch.', '')}"
        return ""
    except Exception as exc:  # noqa: BLE001 - genau dafür ist die Probe da
        why = short(exc)
    try:  # einen noch vorgemerkten Fehler der Karte hier abholen, nicht beim ersten Modell
        torch.cuda.synchronize()
        torch.zeros(1, device="cuda").add_(1).item()
    except Exception:  # noqa: BLE001
        pass
    return why


def gpu_failed(exc: BaseException) -> bool:
    """Kommt der Fehler von der Karte, ihrem Treiber oder ihren Bibliotheken (dann hilft Rechnen auf dem Prozessor)?"""
    return isinstance(exc, RuntimeError) and any(word in str(exc).lower() for word in _GPU_WORDS)


def short(exc: BaseException, limit: int = 220) -> str:
    """Art, Text und Stelle eines Fehlers in einer Zeile: „RuntimeError: miopenStatusUnknownError (functional.py:2813
    batch_norm)“."""
    text = " ".join(str(exc).split())
    memory = re.match(r".*?out of memory\. Tried to allocate [\d.]+ \w+", text)
    if memory:  # dahinter zählt PyTorch unter Windows alle Prozesse mit unsinnigen Werten auf
        text = memory.group(0)
    if len(text) > limit:
        text = text[:limit].rstrip() + " …"
    frames = traceback.extract_tb(exc.__traceback__)
    where = f" ({Path(frames[-1].filename).name}:{frames[-1].lineno} {frames[-1].name})" if frames else ""
    return f"{type(exc).__name__}: {text}{where}" if text else f"{type(exc).__name__}{where}"


def report_errors(app: Any, log_name: str, lang: Callable[[], str]) -> None:
    """Unerwartete Fehler eines Workers als lesbare Meldung zurückgeben statt „Internal Server Error“. Der volle
    Ablauf steht weiter im Protokoll des Workers: Starlette wirft die Ausnahme nach der Antwort noch einmal."""
    from fastapi.responses import JSONResponse

    @app.exception_handler(Exception)
    async def _unexpected(_request: Any, exc: Exception) -> Any:
        why = short(exc)
        detail = (f"{why}. Der ganze Ablauf steht in {log_name} im Datenordner; „Problem melden“ nimmt ihn mit."
                  if lang() == "de" else
                  f"{why}. The full trace is in {log_name} in the data folder; “Report a problem” includes it.")
        return JSONResponse({"detail": detail}, status_code=500)
