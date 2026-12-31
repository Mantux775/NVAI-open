"""Eigene Modelle (seit 1.15.0): Dateien, die schon auf diesem PC liegen, und Funde von Hugging Face, die nur das
Diffusionsmodell enthalten.

Nutzer 31.12.2026: „Eigene schon heruntergeladene Modelle sollten auch eingebunden werden können.“ Die Datei bleibt, wo sie ist:
Der Eintrag merkt sich ihren Pfad (files[].local), ComfyUI bekommt den Ordner über extra_model_paths.yaml, gelöscht oder
verschoben wird sie nie. Text-Encoder, VAE, Ablauf und Einstellungen kommen vom Katalogmodell mit demselben Aufbau
(based_on, arch.match); registry.all_entries setzt beides zusammen."""
from __future__ import annotations

import contextvars
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from . import arch, config, loras
from .i18n import t

LOCAL = "local"  # steht in files[].repo: die Datei liegt auf diesem PC und gehört dem Nutzer
PATHS = "extra_model_paths.yaml"
MAX_FILES = 400
MAX_DEPTH = 6
SKIP_DIRS = {".git", ".cache", "node_modules", "$recycle.bin", "system volume information", "windows", "__pycache__", ".venv", "venv", "site-packages"}
# Diffusers-Ordner: ihre Einzeldateien sind Teile, keine Modelle
PARTS = ("text_encoder", "text_encoder_2", "text_encoder_3", "vae", "tokenizer", "scheduler", "safety_checker", "image_encoder", "text_encoders", "clip")
SHARD = re.compile(r"-\d{5}-of-\d{5}\.safetensors$", re.I)


def template(ids: list[str], name: str = "") -> dict[str, Any] | None:
    """Welches der Katalogmodelle mit diesem Aufbau stellt Text-Encoder, VAE und Ablauf? Ein geladenes zuerst (dann fehlt
    nichts mehr), sonst das für diese Karte empfohlene. „edit“ im Namen bekommt den Ablauf zum Bearbeiten, wenn es einen gibt."""
    from . import registry

    low = name.lower()
    found = [e for i in ids if (e := registry.get_entry(i)) and e.get("workflow") in arch.WORKFLOWS]
    edits = [e for e in found if "edit" in e["id"]]
    plain = [e for e in found if "edit" not in e["id"]]
    found = (edits if "edit" in low and edits else plain) or found
    if not found:
        return None
    for word in ("i2v", "distilled", "turbo"):  # Fassungen desselben Aufbaus mit eigenem Ablauf (Kandinsky 5, Boogu)
        some = [e for e in found if word in e["id"]]
        if some and len(some) < len(found):
            found = some if word in low else [e for e in found if word not in e["id"]]
    ready = [e for e in found if registry.is_installed(e)]
    if ready:
        return ready[0]
    good = [e for e in found if registry.gpu_advice(e).get("recommended")]
    return (good or found)[0]


def missing_gb(entry: dict[str, Any]) -> float:
    """Was zu einem Eintrag noch geladen werden muss: Text-Encoder und VAE, ohne die Diffusionsdatei"""
    from . import registry

    need = [f for f in entry["files"] if f["target"] != "diffusion_models" and not f.get("optional") and not registry.file_there(f)]
    if not need:
        return 0.0
    # Der Katalog kennt nur die Summe; ohne Größe je Datei zählt der Anteil neben dem Diffusionsmodell
    whole, model = float(entry.get("size_gb") or 0), float(entry.get("model_gb") or 0)
    parts = [f for f in entry["files"] if f["target"] != "diffusion_models" and not f.get("optional")]
    return round(max(0.3, (whole - model if model else whole * 0.4) * len(need) / max(1, len(parts))), 1)


def fast_settings(name: str) -> dict[str, Any]:
    """Schritte und CFG, die der Dateiname nennt („4steps“, „8-step“, „lightning“): Solche Fassungen rechnen ohne CFG"""
    m = re.search(r"(?<!\d)(\d{1,2})[-_ ]?steps?\b", name.lower())
    if m and 1 <= int(m.group(1)) <= 16:
        return {"steps": int(m.group(1)), "cfg": 1.0}
    return {"steps": 8, "cfg": 1.0} if re.search(r"lightning|lightx2v|hyper[-_]?sd", name.lower()) else {}


def slow_version(name: str, base: dict[str, Any]) -> bool:
    """„raw“, „base“ oder „dev“ im Dateinamen, während die Vorlage eine Turbo-Fassung mit wenigen Schritten ist"""
    from . import registry

    low = name.split("/")[-1].lower()
    steps = registry.features_for(base).get("steps") or 50
    return (steps <= 16 or "distilled" in base["id"]) and re.search(r"(?<![a-z])(raw|base|dev|undistilled)(?![a-z])", low) is not None and not re.search(
        r"turbo|distill|lightning|\d+[-_ ]?steps?|merge", low.replace("undistilled", ""))


def judge(header: dict[str, Any], name: str) -> dict[str, Any]:
    """Was ist das für eine Datei, und rechnet sie hier? {ok, kind, family, workflow, target, based_on, verdict, …}"""
    from . import hfsearch, registry

    keys = [k for k in header if k != "__metadata__"]
    out: dict[str, Any] = {"ok": False, "kind": None, "family": None, "workflow": None, "target": None, "based_on": None,
                           "based_on_name": "", "missing_gb": 0.0, "catalog": [], "verdict": "", "precision": "", "trigger": ""}
    if loras.is_lora(keys):
        base, why = loras.detect(header, name)
        targets = hfsearch.lora_targets(base)
        some = ", ".join(targets[:2]) + (t(f" und {len(targets) - 2} weiteren", f" and {len(targets) - 2} more") if len(targets) > 2 else "")
        verdict = (t(f"{why}. Läuft mit {some}.", f"{why}. Runs with {some}.") if targets else
                   t(f"{why}. Im Katalog gibt es dafür kein Modell.", f"{why}. There is no model for it in the catalog.") if base else why)
        return {**out, "ok": bool(targets), "kind": "lora", "family": base, "target": "loras", "catalog": targets, "verdict": verdict,
                "trigger": loras.trigger_from_metadata(header)}
    family, verdict = hfsearch.classify(keys)
    if family in hfsearch.SUPPORTED:
        return {**out, "ok": True, "kind": "image", "family": family, "workflow": "sdxl", "target": "checkpoints", "verdict": verdict,
                "precision": arch.precision(header)}
    found = arch.match(header)
    base = template(found["ids"], name) if found else None
    if found and base:
        label = registry.display_name(base)
        gb = missing_gb(base)
        text = t(f"Läuft hier: Aufbau von {label}.", f"Runs here: built like {label}.")
        text += (t(f" Text-Encoder und VAE lädt NVAI-open dazu (rund {gb:.0f} GB).".replace("rund 0 GB", "unter 1 GB"),
                   f" NVAI-open adds the text encoder and VAE (about {gb:.0f} GB).".replace("about 0 GB", "under 1 GB")) if gb else
                 t(" Text-Encoder und VAE sind schon da.", " The text encoder and VAE are already here."))
        if slow_version(name, base):
            text += t(" Der Name klingt nach der nicht destillierten Fassung: Sie braucht mehr Schritte und meist CFG, die Werte stehen auf ihrer Seite.",
                      " The name sounds like the undistilled version: it needs more steps and mostly CFG, the values are on its page.")
        if found["blocks"]:
            here, there = found["blocks"]
            text += t(f" Verkleinerte oder erweiterte Fassung ({here} statt {there} Blöcke), nicht getestet.",
                      f" Reduced or extended version ({here} instead of {there} blocks), not tested.")
        return {**out, "ok": True, "kind": base["kind"], "family": base["family"], "workflow": base["workflow"], "target": "diffusion_models",
                "based_on": base["id"], "based_on_name": label, "missing_gb": gb, "verdict": text, "precision": arch.precision(header),
                "pair": base["workflow"] in ("wan22_t2v", "wan22_i2v")}
    if any(k.endswith("._weight_scale") for k in keys) and "Tensor" in str(header.get("__metadata__") or ""):
        # torchao (unsloth „FP8“/„INT8“): andere Namen und Tensoren, ComfyUI liest sie nicht
        return {**out, "family": family, "verdict": t("Im Format von torchao gespeichert, das nur diffusers liest. Gebraucht wird eine Fassung für ComfyUI.",
                                                      "Saved in the torchao format, which only diffusers reads. A version for ComfyUI is needed.")}
    if family == "unbekannt" and any(k.startswith(("transformer_blocks.", "single_transformer_blocks.", "mode_blocks.")) for k in keys):
        return {**out, "family": family, "verdict": t("In der Schreibweise von diffusers gespeichert. Gebraucht wird eine Fassung für ComfyUI.",
                                                      "Saved with the names diffusers uses. A version for ComfyUI is needed.")}
    names = hfsearch.catalog_models(family)
    if names:
        verdict += t(f" Im Katalog: {', '.join(names)}.", f" In the catalog: {', '.join(names)}.")
    return {**out, "family": family, "catalog": names, "verdict": verdict}


# ------------------------------------------------------- Wan 2.2 A14B: zwei Experten

def noise(name: str) -> str:
    """high_noise oder low_noise nach dem Dateinamen, leer = weder noch"""
    low = name.lower()
    return "high_noise" if re.search(r"high|(?<![a-z])hn(?![a-z])", low) else "low_noise" if re.search(r"low|(?<![a-z])ln(?![a-z])", low) else ""


def partner(name: str, names: list[str]) -> str | None:
    """Die Gegendatei desselben Paares: gleicher Name mit high statt low und umgekehrt"""
    mine = noise(name)
    if not mine:
        return None

    def plain(x: str) -> str:
        return re.sub(r"high|low|(?<![a-z])[hl]n(?![a-z])", "*", x.lower())
    other = "low_noise" if mine == "high_noise" else "high_noise"
    return next((x for x in names if x != name and noise(x) == other and plain(x) == plain(name)), None)


# ------------------------------------------------------- Dateien auf diesem PC

def _walk(folder: Path) -> list[Path]:
    out: list[Path] = []
    stack = [(folder, 0)]
    while stack and len(out) < MAX_FILES:
        here, depth = stack.pop()
        try:
            entries = sorted(os.scandir(here), key=lambda e: e.name.lower())
        except OSError:
            continue
        for e in entries:
            try:
                if e.is_dir(follow_symlinks=False):
                    if depth < MAX_DEPTH and e.name.lower() not in SKIP_DIRS and not e.name.startswith("."):
                        stack.append((Path(e.path), depth + 1))
                elif e.name.lower().endswith(".safetensors") and e.stat().st_size > 5_000_000:
                    out.append(Path(e.path))
            except OSError:
                continue
    return out[:MAX_FILES]


def _known() -> dict[Path, dict[str, Any]]:
    """Dateien, die schon zu einem Modell gehören (Katalog oder eigene)"""
    from . import registry

    out: dict[Path, dict[str, Any]] = {}
    for e in registry.all_entries():
        for f in e["files"]:
            try:
                out.setdefault(registry.file_path(f).resolve(), e)
            except OSError:
                continue
    return out


def look(path: str) -> dict[str, Any]:
    """Eine Datei oder einen Ordner ansehen: jede Modelldatei mit Urteil. Gelesen werden nur die Dateiköpfe."""
    from . import registry

    p = Path(path.strip().strip('"')).expanduser()
    if not p.is_absolute() or not p.exists():
        raise ValueError(t(f"Nicht gefunden: {path}", f"Not found: {path}"))
    files = [p] if p.is_file() else _walk(p)
    known = _known()

    def one(f: Path) -> dict[str, Any]:
        size = f.stat().st_size
        base = {"path": str(f), "name": f.name, "size_gb": round(size / 1e9, 2), "added": "", "ok": False, "verdict": ""}
        if f.suffix.lower() == ".gguf":
            return {**base, "verdict": t("GGUF-Dateien rechnet NVAI-open nur aus dem Katalog.", "NVAI-open computes GGUF files from the catalog only.")}
        if not f.name.lower().endswith(".safetensors"):
            return {**base, "verdict": t("Nur .safetensors-Dateien.", "Only .safetensors files.")}
        if SHARD.search(f.name):
            return {**base, "verdict": t("Teil eines zerlegten Modells (diffusers). Gebraucht wird die Fassung in einer Datei, meist „für ComfyUI“.",
                                         "One piece of a split model (diffusers). The version in a single file is needed, mostly “for ComfyUI”.")}
        there = known.get(f.resolve())
        try:
            seen = judge(arch.read_file(f), f.name)
        except (OSError, ValueError, MemoryError):
            return {**base, "verdict": t("Keine gültige safetensors-Datei.", "Not a valid safetensors file.")}
        if there is not None:
            seen |= {"ok": False, "verdict": t(f"Schon dabei: {registry.display_name(there)}.", f"Already included: {registry.display_name(there)}.")}
        elif seen.get("pair") and not partner(f.name, [x.name for x in files if x.parent == f.parent]):
            seen |= {"ok": False, "verdict": t("Wan 2.2 A14B besteht aus zwei Dateien (High- und Low-Noise). Die zweite fehlt in diesem Ordner.",
                                               "Wan 2.2 A14B consists of two files (high and low noise). The second one is missing in this folder.")}
        return {**base, **seen, "added": there["id"] if there else ""}

    # Jede Datei mit eigener Kopie des Kontexts: Sprache und Merker der Anfrage gelten sonst im Thread nicht
    with ThreadPoolExecutor(6) as pool:
        rows = [w.result() for w in [pool.submit(contextvars.copy_context().run, one, f) for f in files]]
    # Wan-Paare als eine Zeile: die High-Noise-Datei steht, ihre Gegendatei hängt daran
    by_path = {r["path"]: r for r in rows}
    drop: set[str] = set()
    for r in rows:
        if r.get("pair") and r["ok"] and noise(r["name"]) == "high_noise":
            other = partner(r["name"], [x["name"] for x in rows if Path(x["path"]).parent == Path(r["path"]).parent])
            second = by_path.get(str(Path(r["path"]).parent / other)) if other else None
            if second:
                r["second"] = second["path"]
                r["size_gb"] = round(r["size_gb"] + second["size_gb"], 2)
                drop.add(second["path"])
    rows = [r for r in rows if r["path"] not in drop]
    order = {True: 0, False: 1}
    rows.sort(key=lambda r: (order[r["ok"]], not r["added"], r["name"].lower()))
    return {"path": str(p), "files": rows, "more": len(files) >= MAX_FILES}


def _comfy_name(path: Path, target: str) -> tuple[str, str]:
    """(Ordner, Name), unter denen ComfyUI die Datei findet. Es sucht zuerst im eigenen Modellordner und dann in den
    zusätzlichen: Gibt es denselben Namen dort schon, steht der Elternordner mit im Namen."""
    from . import registry

    taken = {config.COMFY_MODEL_DIR / target / path.name}
    for e in registry.all_entries():
        taken |= {Path(f["local"]) for f in e["files"] if f.get("local") and Path(f["local"]).name == path.name}
    clash = any(x.exists() and x.resolve() != path.resolve() for x in taken)
    if clash and path.parent.parent != path.parent:
        return str(path.parent.parent), os.path.join(path.parent.name, path.name)
    return str(path.parent), path.name


def local_file(path: Path, target: str, role: str = "") -> dict[str, Any]:
    root, name = _comfy_name(path, target)
    out = {"repo": LOCAL, "file": path.name, "target": target, "local": str(path), "root": root, "comfy": name}
    return out | ({"role": role} if role else {})


def add(path: str) -> dict[str, Any]:
    """Eine Datei von diesem PC als Modell oder LoRA einbinden; sie bleibt, wo sie ist"""
    from . import registry

    p = Path(path.strip().strip('"'))
    folder = look(str(p.parent)) if noise(p.name) else look(str(p))
    row = next((r for r in folder["files"] if Path(r["path"]) == p or (r.get("second") and Path(r["second"]) == p)), None)
    if row is None:
        raise ValueError(t(f"Nicht gefunden: {path}", f"Not found: {path}"))
    if row["added"]:
        return registry.get_entry(row["added"]) or {}
    if not row["ok"]:
        raise ValueError(row["verdict"])
    first = Path(row["path"])
    files = [local_file(first, row["target"], "high_noise" if row.get("second") else "")]
    if row.get("second"):
        files.append(local_file(Path(row["second"]), row["target"], "low_noise"))
    name = first.stem if not row.get("second") else re.sub(r"[-_. ]*(high|low)([-_ ]?noise)?", "", first.stem, flags=re.I) or first.stem
    return registry.register_own(files, name=name, kind=row["kind"], family=row["family"], workflow=row["workflow"], based_on=row["based_on"],
                                 model_gb=row["size_gb"], precision=row["precision"], trigger=row.get("trigger") or "",
                                 settings=fast_settings(first.name))


# ------------------------------------------------------- ComfyUI

def roots() -> dict[str, set[str]]:
    """Ordner eigener Modelle -> Modellarten darin, nur was noch da ist"""
    from . import registry

    out: dict[str, set[str]] = {}
    for e in registry.all_entries():
        for f in e["files"]:
            if f.get("local") and Path(f["local"]).exists():
                out.setdefault(f["root"], set()).add(f["target"])
    return out


def write_paths() -> Path | None:
    """extra_model_paths.yaml für ComfyUI schreiben; None, wenn es keine eigenen Modelle gibt"""
    found = roots()
    p = config.DATA_DIR / PATHS
    if not found:
        p.unlink(missing_ok=True)
        return None
    lines = ["# Schreibt NVAI-open: Ordner der eigenen Modelle (Reiter „Modelle“)"]
    for i, (root, targets) in enumerate(sorted(found.items())):
        lines += [f"nvai_{i}:", f"  base_path: {json.dumps(Path(root).as_posix(), ensure_ascii=False)}"] + [f"  {x}: ." for x in sorted(targets)]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def stamp() -> str:
    return json.dumps({k: sorted(v) for k, v in sorted(roots().items())})


def date() -> str:
    return time.strftime("%Y-%m-%d")
