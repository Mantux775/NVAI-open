"""Schreibt server/nvai/arch_templates.json: den Aufbau jedes Katalogmodells, das Text-Encoder, VAE und Ablauf für fremde
Diffusionsdateien stellen kann (arch.py). Nach neuen Bild-, Video- oder Tonmodellen im Katalog neu laufen lassen.

Gelesen werden nur die Dateiköpfe: aus dem Modellordner, sonst per Range-Anfrage von Hugging Face (gesperrte Repos brauchen ein
Token mit bestätigter Lizenz).  Aufruf: server/.venv/Scripts/python.exe -X utf8 packaging/tools/arch_templates.py [Modellordner]"""
import concurrent.futures as cf
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if len(sys.argv) > 1:
    os.environ["NVAI_MODEL_DIR"] = sys.argv[1]
sys.path.insert(0, str(ROOT / "server"))
from nvai import arch, hfsearch, registry  # noqa: E402

OUT = ROOT / "server/nvai/arch_templates.json"


def head(job):
    entry, f = job
    path = registry.file_path(f)
    try:
        return entry["id"], arch.read_file(path) if path.exists() else hfsearch.read_header(f["repo"], f["file"], f.get("revision") or "main")[0]
    except Exception as e:  # noqa: BLE001 - ein fehlendes Repo soll die übrigen nicht aufhalten
        print("  fehlt:", entry["id"], f"{type(e).__name__}: {str(e)[:90]}")
        return entry["id"], None


jobs = [(e, f) for e in registry.ALL_MODELS if e.get("workflow") in arch.WORKFLOWS and e["kind"] in ("image", "video", "audio")
        for f in e["files"] if f["target"] == "diffusion_models" and not f.get("optional") and f["file"].endswith(".safetensors")
        and "rt_detr" not in f["file"]]
templates: list[dict] = []
with cf.ThreadPoolExecutor(4) as pool:
    for model_id, header in pool.map(head, jobs):
        if header is None:
            continue
        sig = arch.signature(arch.shapes(header))
        same = next((x for x in templates if arch.likeness(x, sig) > 0.97 and x["blocks"] == sig["blocks"]
                     and arch.same_edges(x["outer"], sig["outer"])), None)
        if same is None:
            templates.append({"ids": [model_id], **sig})
        elif model_id not in same["ids"]:
            same["ids"].append(model_id)
OUT.write_text(json.dumps({"templates": templates}, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
print(len(templates), "Aufbauten,", OUT.stat().st_size // 1024, "KB")
for x in templates:
    print(" ", x["ids"])
