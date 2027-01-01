# Richtet das ComfyUI-Backend in einem EIGENEN venv ein.
# Getrennt vom Server-venv, damit Torch-Dependencies nichts anderes zerlegen.
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$comfy = Join-Path $repo "external\comfyui"

if (-not (Test-Path $comfy)) { throw "ComfyUI fehlt unter $comfy" }

Write-Host "== venv (Python 3.12) ==" -ForegroundColor Cyan
uv venv --python 3.12 (Join-Path $comfy ".venv")
$py = Join-Path $comfy ".venv\Scripts\python.exe"

# RTX 50-Serie ist Blackwell / sm_120: aeltere Torch-Builds ohne cu128 werfen
# "no kernel image is available for execution on the device".
# cu130 statt cu128: darunter schaltet ComfyUI das CUDA-Backend von comfy_kitchen ab.
# NVFP4 laeuft dann ueber den eager-Pfad, dessen Aktivierungs-Quantisierung den
# FP4-Vorteil komplett auffrisst (gemessen 5,9 statt 0,18 ms je 4096x3072-Block).
# Braucht einen Treiber ab 580.
Write-Host "== PyTorch (CUDA 13.0, Blackwell) ==" -ForegroundColor Cyan
# Ohne torchaudio: ComfyUI 0.42.1 und NVAI-open importieren es nicht, und fuer cu130 gibt es es nur bis 2.11
# (ABI passt nicht zu torch 2.14). Das Setup nimmt die getestete Fassung aus packaging/windows/locks/comfyui.lock.
uv pip install --python $py torch torchvision --index-url https://download.pytorch.org/whl/cu130

Write-Host "== ComfyUI-Requirements ==" -ForegroundColor Cyan
uv pip install --python $py -r (Join-Path $comfy "requirements.txt")

# Gesicht nachrechnen (seit 28.11.2026, server/nvai/face_tools.py): Haar-Kaskaden und ECC-Verfolgung; OpenCV 5 hat
# keine Haar-Kaskaden mehr. Ohne Abhängigkeiten, damit numpy bleibt, wie ComfyUI es braucht.
uv pip install --python $py --no-deps "opencv-python-headless>=4.10,<5"

# LTX-2.5 schneller dekodieren und auf RTX 50 schneller rechnen (seit 1.16.0, server/nvai/comfy_nodes/nvai_ltx_decode.py
# und nvai_ltx_fast.py): eigene Kerne in Triton (MIT). Fassung passend zu PyTorch 2.14 (triton 3.8), ohne Visual Studio.
uv pip install --python $py --no-deps "triton-windows==3.8.0.post29"

Write-Host "== Check ==" -ForegroundColor Cyan
& $py -c "import torch; print('torch', torch.__version__); print('cuda', torch.cuda.is_available()); print('device', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'n/a'); print('capability', torch.cuda.get_device_capability(0) if torch.cuda.is_available() else 'n/a')"

Write-Host "`nFertig. Start: scripts\start.ps1" -ForegroundColor Green
