"""Jeveration-Worker: Bilder in einem einzigen Vorwärtslauf eines Sprachmodells (Text zu Bild, 512 x 512).

Jeveration (Liu, Li, Zhang, Wang 2026, Apache-2.0, https://github.com/Carol-lyh/Jeveration) ist ein eingefrorenes
Qwen3.5-4B mit Adaptern: Prompt und 128 leere Bild-Token gehen in EINEN Durchlauf, jedes Token wird ein Code aus
TA-TiTok, ein Decoder macht daraus 512 x 512 Pixel. Gemessen auf der RTX 5060 Ti (29.11.2026): 193-235 ms je Bild,
gute Anordnung und gutes Licht, keine Schrift. In NVAI-open der schnelle Entwurf vor dem Fertigstellen mit einem
großen Bildmodell (Bild zu Bild).

Läuft in einem EIGENEN venv und Prozess (external/jeveration/.venv): Jeveration braucht transformers 5.12.1 und
flash-linear-attention mit Triton, ComfyUI pinnt anderes. PyTorch kommt wie bei der Sprecherstimme aus dem venv von
ComfyUI (JEVERATION_TORCH_SITE hinten an sys.path), triton-windows im eigenen venv passt dazu. Der Code von Jeveration
liegt unverändert unter external/jeveration/code (Commit cf74be3).

Dieses Modul importiert nichts aus `nvai`. Konfiguration aus der Umgebung:

    JEVERATION_PORT        Port (Standard 8203)
    JEVERATION_ROOT        Ordner mit code/ (external/jeveration)
    JEVERATION_MODEL       Modellordner mit jeveration/, qwen3.5-4b/, tatitok/, clip/
    JEVERATION_TORCH_SITE  site-packages mit torch (das venv von ComfyUI)
    JEVERATION_PARK_GB     Ab so viel Arbeitsspeicher parkt /unload das Modell im RAM, sonst gibt es alles frei (40)
    JEVERATION_IDLE_S      Geparkt länger als das: ganz freigeben (900)

Schnittstelle wie die anderen Worker: GET /health, POST /generate, POST /unload, POST /cancel.

Gemessene Fallen, die hier eingebaut sind:
- Nur der Decoder für Text zu Bild: Beide Decoder zugleich (15,1 GB) ließen Windows auslagern, 3,6 statt 0,2 s je Bild.
- Der Bildencoder von Qwen3.5 (0,6 GB) bleibt im Arbeitsspeicher, Text zu Bild braucht ihn nicht.
- Bildkopf und Decoder liegen in bfloat16 auf der Karte (sie rechnen ohnehin unter autocast), Qwens Worttabelle im
  Arbeitsspeicher, mit einer Kopie auf der Karte, wenn dort danach noch Luft ist: 11,2 statt 13,9 GB. Neben einem
  Desktop mit 2,5-2,9 GB passte die alte Fassung nicht mehr auf 16 GB.
- Jeveras LoRA-Adapter (Rang 256 auf allen 200 Linear-Schichten des Rückgrats, in float32: 1,82 GB) sind beim Laden in
  die bfloat16-Gewichte eingerechnet, dazu die übrigen float32-Gewichte von Decoder und CLIP-Textturm in bfloat16:
  196 -> 140 ms je Bild, 12,0 -> 9,8 GB (gemessen 30.11.2026, RTX 5060 Ti). Nicht mehr pixelgleich zur Pipeline des
  Projekts, aber gleichwertig: Die Code-Wahrscheinlichkeiten liegen KL 0,0017 auseinander, der wahrscheinlichste Code
  stimmt bei 91-96 % überein; das Entschlüsseln allein 50-56 dB PSNR.
- Alle torch-Aufrufe laufen in EINEM Thread: In wechselnden Threads ließ jedes Hin und Zurück zwischen Grafikkarte und
  Arbeitsspeicher 12,6 GB RAM liegen (PyTorchs Speicherverwaltung unter Windows).
- Freien Grafikspeicher misst nvidia-smi: torch sieht unter Windows (WDDM) den Speicher anderer Prozesse nicht sicher.
"""
from __future__ import annotations

import gc
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

PORT = int(os.environ.get("JEVERATION_PORT", "8203"))
ROOT = Path(os.environ.get("JEVERATION_ROOT", Path(__file__).resolve().parent))
PARK_GB = float(os.environ.get("JEVERATION_PARK_GB", "40"))
IDLE_S = float(os.environ.get("JEVERATION_IDLE_S", "900"))
_torch_site = os.environ.get("JEVERATION_TORCH_SITE", "")
if _torch_site and Path(_torch_site).is_dir() and _torch_site not in sys.path:
    sys.path.append(_torch_site)  # hinten: eigene Pakete (transformers 5.12.1, Triton) gehen vor
sys.path.insert(0, str(ROOT / "code"))
os.environ.setdefault("HF_HUB_OFFLINE", "1")  # alles kommt aus dem Modellordner
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

import torch  # noqa: E402
import uvicorn  # noqa: E402
from fastapi import FastAPI, HTTPException  # noqa: E402
from PIL import Image  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

import torch_guard  # noqa: E402  - liegt neben diesem Skript

# Freier Grafikspeicher, den Laden und Zurückholen brauchen (nvidia-smi, GiB). Gemessen 29.11.2026 am Prozess selbst
# (gputaskman), Kopf und Decoder in bfloat16, Worttabelle im Arbeitsspeicher: Spitze 11,24 GiB samt CUDA-Kontext, geparkt
# 0,18 GiB; dazu 0,4 GiB Puffer, denn mit 0,1 GiB Puffer lief er neben einem Browser mit 1,7 GB über (1,2 statt 0,2 s
# je Bild). Die Umgebungsvariablen sind für Messungen.
NEED_LOAD_GIB = float(os.environ.get("JEVERATION_NEED_LOAD_GIB", "11.7"))
NEED_GIB = float(os.environ.get("JEVERATION_NEED_GIB", "11.5"))
TABLE_SPARE_GIB = float(os.environ.get("JEVERATION_TABLE_SPARE_GIB", "0.6"))  # Luft, die nach der Tabelle bleiben muss
WARM_PROMPT = "A stone cottage with a thatched roof and a flower garden in the countryside."

_ui = {"lang": "en"}


def _t(de: str, en: str) -> str:
    return de if _ui["lang"] == "de" else en


class _GpuThread:
    """Ein dauerhafter Thread für alles, was torch-Speicher anlegt oder verschiebt (siehe Kopf)."""

    def __init__(self) -> None:
        self.q: queue.Queue = queue.Queue()
        threading.Thread(target=self._loop, daemon=True, name="jeveration-gpu").start()

    def _loop(self) -> None:
        while True:
            fn, args, box, done = self.q.get()
            try:
                box["result"] = fn(*args)
            except BaseException as exc:  # an den Aufrufer
                box["error"] = exc
            done.set()

    def run(self, fn: Callable[..., Any], *args: Any) -> Any:
        box: dict[str, Any] = {}
        done = threading.Event()
        self.q.put((fn, args, box, done))
        done.wait()
        if "error" in box:
            raise box["error"]
        return box.get("result")


GPU = _GpuThread()
_lock = threading.Lock()  # ein Auftrag nach dem anderen
_state: dict[str, Any] = {"pipe": None, "where": None, "model_dir": None, "parked_at": None, "load_s": None}


def _free_gib() -> float:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        dev = int(os.environ.get("CUDA_VISIBLE_DEVICES", "0").split(",")[0] or 0)
        used, total = (float(x) for x in out.splitlines()[dev].split(","))
        return (total - used) / 1024
    except Exception:
        return torch.cuda.mem_get_info()[0] / 2**30


def _ram_gib() -> float:
    try:
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + \
                       [(n, ctypes.c_ulonglong) for n in ("total", "avail", "pt", "pa", "vt", "va", "ea")]

        m = MEMORYSTATUSEX()
        m.dwLength = ctypes.sizeof(m)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.total / 2**30
    except Exception:
        return 64.0


def _paths(model_dir: Path) -> dict[str, str]:
    return {"weights": str(model_dir / "jeveration" / "jeveration.pt"),
            "decoder": str(model_dir / "jeveration" / "decoder512.pt"),
            "backbone": str(model_dir / "qwen3.5-4b"), "tatitok": str(model_dir / "tatitok"),
            "clip": str(model_dir / "clip")}


def _need_room(need: float, wait_s: float = 8.0) -> None:
    """Genug freier Grafikspeicher? ComfyUI gibt seinen Speicher nach /free erst einen Moment später frei (in der
    Installation 29.11.2026: 12,6 GB frei beim Nachsehen, kurz danach 15 GB): deshalb bis `wait_s` warten, bevor es
    ein Fehler ist."""
    end = time.monotonic() + wait_s
    free = _free_gib()
    while free < need and time.monotonic() < end:
        time.sleep(0.5)
        free = _free_gib()
    if free < need:
        raise HTTPException(507, _t(
            f"Nur {free:.1f} GB Grafikspeicher frei, Jeveration braucht rund {need:.1f} GB. Läuft ein Spiel oder ein "
            "anderes KI-Programm?",
            f"Only {free:.1f} GB of VRAM are free, Jeveration needs about {need:.1f} GB. Is a game or another AI app "
            "running?"))


def _merge_lora(model: Any) -> int:
    """Jeveras LoRA-Adapter einrechnen: Jeveration legt auf jede Linear-Schicht des Qwen-Rückgrats (200) einen Adapter
    mit Rang 256 und rechnet ihn bei jedem Bild in float32 mit (y = W x + B A x, Faktor 1). Einmal W' = W + B A in
    bfloat16 gerechnet, sind 1,82 GB frei und jedes Bild braucht 29 % weniger Zeit. -> Zahl der Schichten"""
    from jeveration.backbone import LoRALinear
    n = 0
    with torch.no_grad():
        for parent in list(model.lm.modules()):
            for name, child in list(parent.named_children()):
                if isinstance(child, LoRALinear):
                    w = child.base.weight
                    delta = (child.lora_B.float() @ child.lora_A.float()) * child.scale
                    w.copy_((w.float() + delta.to(w.device)).to(w.dtype))
                    setattr(parent, name, child.base)
                    n += 1
    torch.cuda.empty_cache()
    return n


def _rest_bf16(module: torch.nn.Module) -> int:
    """übrige float32-Gewichte (Faltungen, Attention-Projektionen, Einbettungen) auf bfloat16, außer Normierungen (die
    rechnet autocast in float32): autocast rechnet sie ohnehin in bfloat16 -> Zahl der umgestellten Parameter"""
    norms = (torch.nn.LayerNorm, torch.nn.GroupNorm, torch.nn.BatchNorm2d)
    n = 0
    for m in module.modules():
        if not isinstance(m, norms):
            for prm in m.parameters(recurse=False):
                if prm.dtype == torch.float32:
                    prm.data = prm.data.to(torch.bfloat16)
                    n += prm.numel()
    return n


def _linear_bf16(module: torch.nn.Module) -> int:
    """Linear-Schichten eines Bausteins auf bfloat16 -> Zahl der umgestellten Parameter"""
    n = 0
    for m in module.modules():
        if isinstance(m, torch.nn.Linear) and m.weight.dtype == torch.float32:
            m.to(torch.bfloat16)
            n += sum(p.numel() for p in m.parameters(recurse=False))
    return n


class _CpuEmbedding(torch.nn.Module):
    """Qwens Worttabelle (1,2 GB) liegt im Arbeitsspeicher und kommt nur als Kopie auf die Karte, wenn dort danach noch
    Luft bleibt (`to_gpu_if_room`). Text zu Bild schlägt damit je Bild die rund 100 Token des Prompts nach; die Werte sind
    in beiden Fällen dieselben (8 von 8 Seeds pixelgleich). Über den Arbeitsspeicher kostete es 16-31 ms je Bild, weil die
    Karte dafür jedes Mal auf den Prozessor wartet (gemessen 29.11.2026: 207-223 statt 191-192 ms), sonst nichts.
    Die Tabelle ist absichtlich kein Parameter, damit .to("cuda") sie beim Laden und Zurückholen nicht mitnimmt."""

    def __init__(self, weight: torch.Tensor) -> None:
        super().__init__()
        self.table = weight.detach().to("cpu")
        self.on_gpu: torch.Tensor | None = None

    @property
    def weight(self) -> torch.Tensor:  # prompts.build_prefix fragt nach dem Datentyp
        return self.table

    def gib(self) -> float:
        return self.table.numel() * self.table.element_size() / 2**30

    def forward(self, ids: torch.Tensor) -> torch.Tensor:
        if self.on_gpu is not None and self.on_gpu.device == ids.device:
            return torch.nn.functional.embedding(ids, self.on_gpu)
        return torch.nn.functional.embedding(ids.to("cpu"), self.table).to(ids.device)


def _load_pipeline(p: dict[str, str]) -> Any:
    """Wie JeverationPipeline.__init__ (Commit cf74be3), nur für Text zu Bild und mit weniger Grafikspeicher:
    - Qwens Bildencoder bleibt im Arbeitsspeicher, Text zu Bild braucht ihn nicht (0,6 GB).
    - Bildkopf und TA-TiTok-Decoder rechnen bei Text zu Bild ganz unter autocast(bfloat16); PyTorch wandelte ihre
      float32-Gewichte dafür bei jedem Durchlauf um. Sie kommen deshalb schon in bfloat16 auf die Karte (der Decoder
      bis auf die Normierungen), vor dem Hochladen, damit auch das Laden keine Spitze hat. Der CLIP-Textturm rechnet
      in bfloat16 (einmal je Prompt, sein Ergebnis geht in float32 weiter).
    - Die LoRA-Adapter des Rückgrats werden nach dem Laden eingerechnet (_merge_lora).
    Bild zu Bild rechnet den Kopf in float32 und ginge mit so geladenem Modell nicht; der Worker kann nur Text zu Bild."""
    import warnings

    from jeveration import pipeline as jp

    dev = torch.device("cuda")
    torch.backends.cuda.matmul.allow_tf32 = True  # wie die Pipeline: TF32 an, so wurde der Checkpoint bewertet
    torch.backends.cudnn.allow_tf32 = True
    lm, visual = jp.load_backbone(p["backbone"], torch.bfloat16)
    lm.embed_tokens = _CpuEmbedding(lm.embed_tokens.weight)  # nicht im Jeveration-Checkpoint, nur nachgeschlagen
    model = jp.Jeveration(lm, visual).eval()
    _linear_bf16(model.head)
    vis, model.visual = model.visual, None
    try:
        model.to(dev)
    finally:
        model.visual = vis
    left = jp.fix_kernel_configs()
    if left:
        warnings.warn(f"{len(left)} linear-attention kernel(s) keep their autotuning: "
                      f"{', '.join(n.rsplit('.', 1)[-1] for n in left)}")
    lat_mean, lat_std = model.load_weights(p["weights"])
    _merge_lora(model)
    tok = jp.load_text_tokenizer(p["backbone"])
    codec = jp.ImageCodec(p["tatitok"], p["clip"])
    codec.load_decoder(p["decoder"])  # entsteht beim Codebuch, also noch im Arbeitsspeicher
    _rest_bf16(codec.decoder)
    codec.clip.to(torch.bfloat16)
    codec.to(dev)
    model.set_codebook(codec.codebook, lat_mean, lat_std)
    pipe = jp.JeverationPipeline.__new__(jp.JeverationPipeline)
    pipe.device, pipe.model, pipe.codec = dev, model, codec
    pipe.ptok, pipe.sptok = jp.PromptTokenizer(tok), jp.SourcePromptTokenizer(tok)
    return pipe


def _unload_all() -> None:
    _state.update(pipe=None, where=None, parked_at=None)
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def _to_gpu(model_dir: Path) -> float:
    """Jeveration auf die Karte (laden oder aus dem Arbeitsspeicher zurück) -> Sekunden dafür"""
    if not torch.cuda.is_available():
        raise HTTPException(503, _t("PyTorch sieht keine NVIDIA-Karte mit CUDA.", "PyTorch sees no NVIDIA GPU with CUDA."))
    if _state["pipe"] is not None and _state["model_dir"] != str(model_dir):
        _unload_all()
    if _state["where"] == "gpu":
        return 0.0
    t = time.perf_counter()
    if _state["pipe"] is None:
        _need_room(NEED_LOAD_GIB)
        pipe = _load_pipeline(_paths(model_dir))
        torch.cuda.empty_cache()
        with torch.inference_mode():  # der erste Aufruf übersetzt die Triton-Kernel
            pipe.text_to_image([WARM_PROMPT], pipe.generator(0))
        _state.update(pipe=pipe, model_dir=str(model_dir))
        print(f"[jeveration] geladen und aufgewaermt in {time.perf_counter() - t:.1f} s", flush=True)
    else:
        _need_room(NEED_GIB)
        pipe = _state["pipe"]
        vis, pipe.model.visual = pipe.model.visual, None  # der Bildencoder bleibt im Arbeitsspeicher
        try:
            pipe.model.to("cuda")
            pipe.codec.to("cuda")
        finally:
            pipe.model.visual = vis
        torch.cuda.synchronize()
        print(f"[jeveration] aus dem Arbeitsspeicher zurueck in {time.perf_counter() - t:.1f} s", flush=True)
    _table_to_gpu_if_room(_state["pipe"])
    _state.update(where="gpu", parked_at=None)
    return time.perf_counter() - t


def _table_to_gpu_if_room(pipe: Any) -> None:
    """Nach dem Laden (also mit belegtem Rechenspeicher gemessen): die Worttabelle auch auf die Karte, wenn danach noch
    TABLE_SPARE_GIB frei bleiben; sonst bleibt sie im Arbeitsspeicher (22 ms mehr je Bild statt Auslagern)."""
    emb = getattr(pipe.model.lm, "embed_tokens", None)
    if not isinstance(emb, _CpuEmbedding) or emb.on_gpu is not None:
        return
    free = _free_gib()
    if free >= emb.gib() + TABLE_SPARE_GIB:
        emb.on_gpu = emb.table.to("cuda")
        print(f"[jeveration] Worttabelle auf der Karte ({free:.1f} GB waren frei)", flush=True)
    else:
        print(f"[jeveration] Worttabelle bleibt im Arbeitsspeicher ({free:.1f} GB frei)", flush=True)


def _park() -> str:
    """Grafikkarte frei machen: mit genug Arbeitsspeicher dort parken (zurück in rund 2,5 s), sonst ganz entladen"""
    if _state["pipe"] is None:
        return "empty"
    if _state["where"] == "gpu" and _ram_gib() >= PARK_GB:
        pipe = _state["pipe"]
        emb = getattr(pipe.model.lm, "embed_tokens", None)
        if isinstance(emb, _CpuEmbedding):
            emb.on_gpu = None  # die Kopie; die Tabelle selbst liegt im Arbeitsspeicher
        pipe.model.to("cpu")
        pipe.codec.to("cpu")
        torch.cuda.synchronize()
        torch.cuda.empty_cache()
        _state.update(where="ram", parked_at=time.time())
        return "ram"
    if _state["where"] == "ram":
        return "ram"
    _unload_all()
    return "unloaded"


def _draw(model_dir: Path, prompt: str, seeds: list[int], out_dir: Path, prefix: str) -> dict[str, Any]:
    load_s = _to_gpu(model_dir)
    pipe = _state["pipe"]
    out_dir.mkdir(parents=True, exist_ok=True)
    files, ms = [], []
    with torch.inference_mode():
        for i, seed in enumerate(seeds):
            t = time.perf_counter()
            img = pipe.text_to_image([prompt], pipe.generator(int(seed)))[0]  # kommt auf der CPU an: Zeit bis zu den Pixeln
            ms.append(round((time.perf_counter() - t) * 1000))
            path = out_dir / f"{prefix}_{i + 1}.png"
            tmp = path.with_name(path.name + ".part")
            Image.fromarray(img).save(tmp, format="PNG")
            os.replace(tmp, path)
            files.append(str(path))
    return {"files": files, "seeds": seeds, "ms": ms, "load_s": round(load_s, 2)}


app = FastAPI(title="NVAI-open Jeveration worker")
torch_guard.report_errors(app, "jeveration.log", lambda: _ui["lang"])


class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=4000)
    seeds: list[int] = Field(..., min_length=1, max_length=16)
    output_dir: str
    prefix: str = Field("jeveration", pattern=r"^[A-Za-z0-9_\-]+$")
    model_dir: str | None = None
    lang: str = "en"


@app.get("/health")
def health() -> dict[str, Any]:
    # "loaded" heißt wie bei den anderen Workern: liegt im Grafikspeicher (die VRAM-Anzeige von NVAI-open liest das);
    # im Arbeitsspeicher geparkt zählt nicht
    info: dict[str, Any] = {"ok": True, "where": _state["where"], "loaded": _state["where"] == "gpu",
                            "torch": torch.__version__, "torch_from": str(Path(torch.__file__).parent.parent),
                            "cuda": torch.cuda.is_available()}
    if torch.cuda.is_available():
        info["device"] = torch.cuda.get_device_name(0)
    return info


@app.post("/unload")
def unload() -> dict[str, Any]:
    with _lock:
        return {"ok": True, "now": GPU.run(_park)}


@app.post("/cancel")
def cancel() -> dict[str, bool]:
    return {"ok": True}  # ein Bild dauert 0,2 s: nichts anzuhalten


@app.post("/generate")
def generate(req: GenerateRequest) -> dict[str, Any]:
    model_dir = Path(req.model_dir or os.environ.get("JEVERATION_MODEL", ""))
    with _lock:
        _ui["lang"] = "de" if req.lang == "de" else "en"
        missing = [k for k, v in _paths(model_dir).items() if not Path(v).exists()]
        if missing:
            raise HTTPException(422, _t(f"Modelldateien fehlen in {model_dir}: {', '.join(missing)}",
                                        f"Model files missing in {model_dir}: {', '.join(missing)}"))
        t0 = time.time()
        result = GPU.run(_draw, model_dir, req.prompt, list(req.seeds), Path(req.output_dir), req.prefix)
        result["total_s"] = round(time.time() - t0, 2)
        return result


def _idle_watch() -> None:
    """Länger geparkt als JEVERATION_IDLE_S: den Arbeitsspeicher zurückgeben"""
    while True:
        time.sleep(30)
        parked = _state["parked_at"]
        if parked and time.time() - parked > IDLE_S and _lock.acquire(blocking=False):
            try:
                if _state["where"] == "ram":
                    GPU.run(_unload_all)
                    print("[jeveration] nach langer Pause ganz entladen", flush=True)
            finally:
                _lock.release()


if __name__ == "__main__":
    threading.Thread(target=_idle_watch, daemon=True).start()
    print(f"[jeveration] torch {torch.__version__} aus {Path(torch.__file__).parent.parent}, Port {PORT}", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
