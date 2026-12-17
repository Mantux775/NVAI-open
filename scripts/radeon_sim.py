"""Einen Worker oder ein Audio-Werkzeug auf einer NVIDIA-Karte so starten, als liefe es auf einer Radeon unter Windows mit
ROCm 10.0: Die zwei bekannten Fehler der Pakete treten auf, sonst rechnet die Karte normal (siehe
server/workers/torch_guard.py). Für Tests ohne Radeon; ersetzt keine Messung auf einer echten.

    python radeon_sim.py <skript.py> [Schalter ...] [-- Argumente des Skripts]

Schalter:
    hip       torch.version.hip gesetzt: der Code erkennt eine Radeon
    miopen    BatchNorm mit weight/bias, LSTM und GRU scheitern, so lange torch.backends.cudnn.enabled an ist
    flash     Attention scheitert, so lange PyTorch Flash- oder Efficient-Attention nehmen darf
    tot       BatchNorm scheitert immer: prüft den Rückfall auf den Prozessor
    absturz   der Prozess stirbt beim ersten BatchNorm: prüft die Meldung des Servers
    eng       nur 12 % des Grafikspeichers: echter OutOfMemoryError
    tool      für audio_tools.py und forensic_tools.py (laufen mit -I und holen sich ihren Ordner selbst)

Zu starten mit dem Python und den Umgebungsvariablen des Workers (CHATTERBOX_TORCH_SITE, QWEN3TTS_TORCH_SITE bzw.
NVAI_AUDIO_TORCH_SITE zeigen auf die site-packages mit PyTorch). Beispiel mit der simulierten Karte aus dem Bericht:

    python radeon_sim.py ..\\server\\workers\\chatterbox_worker.py hip miopen flash
"""
from __future__ import annotations

import os
import runpy
import sys
import traceback
from pathlib import Path

script = Path(sys.argv[1]).resolve()
cut = sys.argv.index("--") if "--" in sys.argv else len(sys.argv)
what = set(sys.argv[2:cut])
sys.argv = [str(script), *sys.argv[cut + 1:]]
if "tool" not in what:
    sys.path[0] = str(script.parent)  # wie bei „python <skript>“
for key in ("CHATTERBOX_TORCH_SITE", "QWEN3TTS_TORCH_SITE", "NVAI_AUDIO_TORCH_SITE"):
    site = os.environ.get(key, "")
    if site and site not in sys.path:
        sys.path.append(site)

import torch  # noqa: E402
import torch.nn.functional as F  # noqa: E402


def fail(what_failed: str, message: str) -> None:
    frames = [f for f in traceback.extract_stack()[:-2] if f"{os.sep}torch{os.sep}" not in f.filename][-4:]
    print(f"[sim] {what_failed} scheitert: " + " > ".join(f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in frames),
          flush=True)
    raise RuntimeError(message)


if "hip" in what:
    torch.version.hip = "10.0.0"

if what & {"miopen", "tot", "absturz"}:
    real_batch_norm = torch.batch_norm

    def batch_norm(x, weight, bias, *args, **kwargs):
        if x.is_cuda and "absturz" in what:
            print("[sim] Prozess stirbt", flush=True)
            os._exit(3)
        if x.is_cuda and "tot" in what:
            fail("BatchNorm, auch ohne MIOpen", "HIP error: the operation cannot be performed in the present state")
        if x.is_cuda and "miopen" in what and weight is not None and bias is not None and torch.backends.cudnn.enabled:
            fail("BatchNorm", "miopenStatusUnknownError")
        return real_batch_norm(x, weight, bias, *args, **kwargs)

    torch.batch_norm = batch_norm

if "miopen" in what:
    for name in ("lstm", "gru"):
        def rnn(x, *args, _real=getattr(torch._VF, name), _name=name.upper(), **kwargs):
            if x.is_cuda and torch.backends.cudnn.enabled:
                fail(_name, "miopenStatusUnknownError")
            return _real(x, *args, **kwargs)

        setattr(torch._VF, name, rnn)

if "flash" in what:
    real_attention = F.scaled_dot_product_attention

    def attention(query, *args, **kwargs):
        if query.is_cuda and (torch.backends.cuda.flash_sdp_enabled() or torch.backends.cuda.mem_efficient_sdp_enabled()):
            fail("Flash-Attention", "CUDA error: invalid argument (hipErrorInvalidValue)")
        return real_attention(query, *args, **kwargs)

    F.scaled_dot_product_attention = attention

if "eng" in what:
    torch.cuda.set_per_process_memory_fraction(0.12)

print(f"[sim] {' '.join(sorted(what))}; starte {script}", flush=True)
runpy.run_path(str(script), run_name="__main__")
