"""Baut Remote/build/: was NVAI-open für Mac für die Remote-GPU mitbringt (seit 1.12.0).

Der Mac rechnet auf einem gemieteten Server mit demselben Programm wie NVAI-open für Windows: Der Python-Teil aus server/nvai
geht unverändert hinüber, dazu dieselben Skripte zum Einrichten, dieselbe Liste der Pakete und derselbe Katalog der Modelle.
Damit nichts von Hand abgeschrieben wird, entsteht alles aus dem Quelltext:

  app.tar.gz            server/nvai + serve.py + prores.py + app-linux.lock (~/nvai-remote/app auf dem Server)
  comfyui-linux.lock    Pakete für ComfyUI, wie unter Windows
  remote.json           Skripte (remote*.py), Kennungen, Katalog der Modelle für den Server, Vorschlag je Karte, dazu die
                        Texte für das Sprachmodell, die Windows und Mac teilen („Szenen vorschlagen“)

Aufruf im Python von server/ (vor scripts/sync.sh bzw. vor dem Bauen, sobald sich an server/ etwas geändert hat):

  server/.venv/Scripts/python.exe -X utf8 mac/NVAIMac/scripts/make-remote.py            (macOS, Linux: server/.venv/bin/python)
  … make-remote.py --check      nur prüfen, ob Remote/build/ zum Quelltext passt (Rückgabe 1, wenn nicht)
"""
from __future__ import annotations

import atexit
import gzip
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent.parent          # mac/NVAIMac
SERVER = HERE.parent.parent / "server"
SRC, OUT = HERE / "Remote", HERE / "Remote" / "build"
KANDINSKY_COMMIT = "0209499c3bd350c109238af5be31a8ab8e1eb7ef"  # wie packaging/windows/build-setup.ps1
SKIP = {"__pycache__", ".git"}
# Karten, für die der Vorschlag vorab berechnet wird: Rechenfähigkeit (RTX 20, 30, 40, 50) und Speicher in GB. Der Mac nimmt die
# nächstkleinere Stufe der Karte im Server.
CARDS = {7.5: ("NVIDIA GeForce RTX 2080 Ti", (11, 24, 48)), 8.6: ("NVIDIA GeForce RTX 3090", (10, 12, 16, 24, 48)),
         8.9: ("NVIDIA GeForce RTX 4080 SUPER", (12, 16, 24, 32, 48)), 12.0: ("NVIDIA GeForce RTX 5090", (12, 16, 24, 32, 48))}


def _lf(path: Path) -> bytes:
    return path.read_bytes().replace(b"\r\n", b"\n")


def program_files() -> list[tuple[str, bytes]]:
    """Der Python-Teil unverändert (Textdateien mit einheitlichem Zeilenende, damit die Kennung nicht vom Rechner abhängt)."""
    out: list[tuple[str, bytes]] = []
    root = SERVER / "nvai"
    for p in sorted(root.rglob("*")):
        if p.is_file() and not SKIP & set(p.parts) and p.suffix not in (".pyc", ".log"):
            data = p.read_bytes()
            out.append((f"server/nvai/{p.relative_to(root).as_posix()}", data if b"\0" in data[:4096] else data.replace(b"\r\n", b"\n")))
    out += [(name, _lf(SRC / name)) for name in ("serve.py", "prores.py", "app-linux.lock")]
    return out


# Pfade dieses Rechners, Heimnetz und Adressen: uv schreibt den Pfad der pyproject.toml in die Kommentare der Lock-Datei
_PRIVATE = re.compile(rb"\b[A-Za-z]:[/\\](?![/\\])\w|/(?:Users|home)/\w|\b192\.168\.\d|[\w.+-]+@[\w-]+\.[a-z]{2,}")


def private() -> list[str]:
    """Stellen in Remote/, die nicht ins öffentliche Repo gehören."""
    out = []
    for p in sorted(x for x in SRC.iterdir() if x.is_file()):
        for n, line in enumerate(p.read_bytes().splitlines(), 1):
            if _PRIVATE.search(line):
                out.append(f"{p.name}:{n}: {line.decode('utf-8', 'replace').strip()[:120]}")
    return out


def packed(files: list[tuple[str, bytes]]) -> bytes:
    """tar.gz, das bei gleichem Inhalt Byte für Byte gleich bleibt."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, data in files:
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.mtime = len(data), 0o644, 0
            tar.addfile(info, io.BytesIO(data))
    return gzip.compress(raw.getvalue(), 9, mtime=0)


def signature(files: list[tuple[str, bytes]], scripts: str) -> str:
    h = hashlib.sha256(scripts.encode())
    for name, data in files:
        h.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
    return h.hexdigest()[:16]


def scripts(app_signature: str = "@SIG@") -> dict[str, str]:
    """Skripte für den Server, unverändert aus remote*.py, dazu die eigenen aus Remote/*.sh."""
    from nvai import remote, remote_models, remote_setup
    own = {p.stem: _lf(p).decode("utf-8") for p in sorted(SRC.glob("*.sh"))}
    # ComfyUI einrichten wie Windows. Anders ist nur der Schritt „nodes“: Die eigenen Knoten legt das Rechenprogramm beim
    # Start von ComfyUI ab, und Pakete, die ein anderer Rechner dort ablegte, bleiben liegen.
    setup = remote_setup._script()
    a, b = setup.index("step nodes\n"), setup.index("step check\n")
    setup = setup[:a] + "step nodes\nmkdir -p ComfyUI/custom_nodes && rm -f nodes.signature\n" + setup[b:]
    fill = lambda text: text.replace("@PY@", remote_setup.PYTHON).replace("__K6__", KANDINSKY_COMMIT).replace("@SIG@", app_signature)  # noqa: E731
    percent = lambda text: text.replace("%(blob)s", "@BLOB@").replace("%(line)s", "@LINE@").replace("%%", "%")  # noqa: E731
    # Ohne Prozessnummer läuft nichts: `kill -0 ""` gilt in Bash 5.3 als Erfolg, das Einrichten begönne dort nie
    state = remote_setup._STATE
    assert '[ -n "$p" ] && kill -0 "$p"' in state, "remote_setup._STATE"
    forget = own["forget"].replace("@STOP@", own["app_stop"].strip("\n")).replace("@CLEAN@", remote._CLEAN.strip("\n")).replace("@REMOVE@", percent(remote._REMOVE_KEY).strip("\n"))
    return {
        "probe": remote._PROBE, "install_key": percent(remote._INSTALL_KEY), "forget": forget,
        "setup": setup, "setup_state": state, "stop_comfyui": remote_setup._STOP, "use": remote_setup._USE,
        "list": remote_models._LIST, "sizes": remote_models._SIZES, "fetch": remote_models._FETCH, "fetch_state": remote_models._FETCH_STATE,
        "app_setup": fill(own["app_setup"]), "app_state": own["app_state"], "app_start": own["app_start"], "app_stop": own["app_stop"]}


def catalog() -> list[dict[str, Any]]:
    """Modelle, die auf dem Server rechnen können, mit ihren Dateien (Repo, Datei, Zielpfad). Namen und Texte zeigt die App aus
    der Antwort des Rechenprogramms; hier steht, was sie zum Laden und Aufräumen auch ohne es braucht."""
    from nvai import catalog as cat
    from nvai import i18n, registry, remote_models

    def both(e: dict[str, Any], key: str) -> dict[str, str]:
        x = {}
        for lang in ("de", "en"):
            with i18n.language(lang):
                x[lang] = registry.localized(e).get(key) or ""
        return x

    out = []
    for e in cat.ALL_MODELS:
        if not registry.can_remote(e):
            continue
        files = []
        for f in e["files"]:
            x = {"path": remote_models.rel(f), "name": Path(f["file"]).name}
            for k in ("repo", "file", "url", "revision", "optional", "min_compute", "max_compute", "max_ram_gb", "max_vram_gb"):
                if f.get(k):
                    x[k] = f[k]
            files.append(x)
        gated = sorted({f["repo"] for f in e["files"] if f.get("repo") in cat.GATED_REPOS})
        x = {"id": e["id"], "name": both(e, "name"), "kind": e["kind"], "family": e.get("family"), "size_gb": e.get("size_gb"),
             "license": both(e, "license"), "commercial_ok": bool(e.get("commercial_ok")), "about": both(e, "best_for"), "gated": gated, "files": files}
        if e.get("license_badge"):  # ganze Länder ausgeschlossen (MiniMax): laden erst, wenn der Nutzer eine eigene Lizenz bestätigt
            x.update(badge=both(e, "license_badge"), warning=both(e, "warning"), license_id=e["license"])
        out.append(x)
    return out


PLAN = r'''
import json, sys
sys.path.insert(0, sys.argv[1])
from nvai import catalog, gpu, i18n, registry, setup_assistant
gpu.compute_cap = lambda *a, **k: float(sys.argv[2])
out = {}
for lang in ("de", "en"):
    with i18n.language(lang):
        tasks = [x for x in setup_assistant.plan()["tasks"] if catalog.PURPOSE_KIND[x["task"]] not in registry.LOCAL_KINDS]
    for x in tasks:
        t = out.setdefault(x["task"], {"task": x["task"], "title": {}, "reason": {}, "models": []})
        t["title"][lang] = x["title"]
        if x.get("reason"):
            t["reason"][lang] = x["reason"]
        for i, m in enumerate(([x["model"]] if x.get("model") else []) + (x.get("alternatives") or [])):
            if len(t["models"]) <= i:
                t["models"].append({"id": m["id"], "recommended": m["recommended"], "commercial_ok": m["commercial_ok"], "note": {},
                                    "seconds": (m.get("estimate") or {}).get("seconds"), "rough": bool((m.get("estimate") or {}).get("rough")),
                                    "of": {}})
            t["models"][i]["note"][lang] = m["gpu_note"]
            t["models"][i]["of"][lang] = (m.get("estimate") or {}).get("task") or ""
print("@@" + json.dumps(list(out.values())))
'''


def model_texts() -> dict[str, Any]:
    """Anweisungen und Beispiele für das Sprachmodell, die der Mac auch ohne Server braucht. Sie stehen nur in server/nvai."""
    from nvai import minimax_prompt, prompt_targets, studio, wizard
    return {"outline": {"system": prompt_targets.SYSTEM["outline"], "boat": wizard._BOAT, "lamp": wizard._LAMP},
            "storyboard": {"system": prompt_targets.SYSTEM["storyboard"]},
            "social": {"system": prompt_targets.SYSTEM["social"], "translate": prompt_targets.SYSTEM["social_translate"],
                       "langs": studio.SOCIAL_LANGS, "example": {k: list(v) for k, v in studio.SOCIAL_EXAMPLE.items()}},
            "words": {name: sorted(words) for name, words in minimax_prompt._WORDS.items()}}


# Tipps, die auf dem Mac ins Leere zeigen: Karten von AMD, Vulkan, Browser, Werkzeuge, die es dort (noch) nicht gibt
NOT_ON_MAC = {
    "Jeveration: erst Entwürfe, dann fertigstellen", "Z-Image Turbo (Vulkan): Platz über dem Kopf",
    "LTX-2.5 auf RTX 30/40 bis 16 GB: W4A8", "Grafikspeicher: Video-Tabs zu", "Radeon: 1280 × 704",
    "Studio: Musik unter Sprache leiser", "Verlustfreie Kopie anlassen",
    "Musikvideo: Lippen zum echten Song", "Musikvideo auf 16 GB: Länge samt Vorlauf", "Doppelte Augen in der Überblendung",
    "MiniMax H3: Lizenz, Tempo, Zeitlupe", "MiniMax H3 Referenz: Blocking und Charakterblätter",
    "MiniMax H3 Referenz: Aussehen aus einem Video"}


def tips() -> dict[str, list[list[str]]]:
    """„Empfohlene Einstellungen“ aus der Windows-Oberfläche für Aufträge auf dem Server: je Reiter [Titel DE, EN, Text DE, EN]."""
    s = (SERVER.parent / "frontend" / "src" / "components" / "Recommendations.tsx").read_text(encoding="utf-8")
    s = s[s.index("const TIPS"):s.index("export function Recommendations")]

    def pair(at: int) -> list[str]:
        """t('…' + '…', '…') ab der öffnenden Klammer"""
        out, i = [""], at
        while True:
            c = s[i]
            if c in "'\"":
                j = i + 1
                while s[j] != c:
                    j += 2 if s[j] == "\\" else 1
                out[-1] += re.sub(r"\\(.)", r"\1", s[i + 1:j])
                i = j + 1
            elif c == ",":
                out.append("")
                i += 1
            elif c == ")":
                return [x for x in out if x]
            elif c == "+" or c.isspace():
                i += 1
            elif s.startswith("//", i):
                i = s.index("\n", i)
            else:
                raise SystemExit(f"Recommendations.tsx: unerwartet {s[i:i + 40]!r}")

    out: dict[str, list[list[str]]] = {}
    marks = [(m.start(), m[1].strip("'")) for m in re.finditer(r"^  ('?\w+'?): \[", s, re.M)] + [(len(s), "")]
    for (a, mode), (b, _) in zip(marks, marks[1:]):
        if mode not in ("image", "video", "audio", "restore"):
            continue
        part = [(m[1], pair(m.end())) for m in re.finditer(r"(head|text): t\(", s[:b]) if m.start() >= a]
        rows = [[*h, *x] for (_, h), (_, x) in zip(part[::2], part[1::2])]
        if any(len(r) != 4 for r in rows) or len(part) % 2:
            raise SystemExit(f"Recommendations.tsx: {mode} passt nicht")
        out[mode] = [r for r in rows if r[0] not in NOT_ON_MAC]
    return out


def plans() -> list[dict[str, Any]]:
    """Vorschlag je Vorhaben (setup_assistant.plan) für jede Stufe von CARDS, in einem eigenen Prozess mit nachgestellter Karte."""
    todo = [(cap, name, gb) for cap, (name, sizes) in CARDS.items() for gb in sizes]
    running = []
    out: list[dict[str, Any]] = []

    def collect() -> None:
        cap, gb, proc, tmp = running.pop(0)
        text, err = proc.communicate(timeout=240)
        tmp.cleanup()
        line = next((x[2:] for x in text.splitlines() if x.startswith("@@")), None)
        if line is None:
            raise SystemExit(f"plan {cap} {gb} GB:\n{err[-3000:]}")
        out.append({"compute_cap": cap, "vram_gb": gb, "tasks": json.loads(line)})

    for cap, name, gb in todo:
        tmp = tempfile.TemporaryDirectory(prefix="nvai-plan-", ignore_cleanup_errors=True)
        env = {k: v for k, v in os.environ.items() if not k.startswith("NVAI_")}
        env.update(NVAI_DATA_DIR=tmp.name, NVAI_COMFY_ROOT=tmp.name + "/ComfyUI", NVAI_MODEL_DIR=tmp.name + "/models",
                   NVAI_SIMULATE_GPU=f"{name}:{gb}", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", HF_HUB_OFFLINE="1")
        proc = subprocess.Popen([sys.executable, "-c", PLAN, str(SERVER), str(cap)], env=env, text=True, encoding="utf-8",
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        running.append((cap, gb, proc, tmp))
        if len(running) >= 3:
            collect()
    while running:
        collect()
    return sorted(out, key=lambda x: (x["compute_cap"], x["vram_gb"]))


def build() -> dict[str, bytes]:
    if "NVAI_DATA_DIR" not in os.environ:  # nie die Daten einer laufenden Installation
        home = tempfile.TemporaryDirectory(prefix="nvai-make-remote-", ignore_cleanup_errors=True)
        atexit.register(home.cleanup)
        os.environ["NVAI_DATA_DIR"] = home.name
    sys.path.insert(0, str(SERVER))
    from nvai import __version__, remote_setup
    files = program_files()
    texts = scripts()
    sig = signature(files, texts["app_setup"])
    data = {
        "version": __version__, "comfyui": remote_setup.COMFY_VERSION, "signature": remote_setup.signature(), "app_signature": sig,
        "share": remote_setup._SHARE, "packages_mb": remote_setup.PACKAGES_MB, "scripts": scripts(sig), "models": catalog(), "plans": plans(),
        "texts": model_texts(), "tips": tips()}
    return {"app.tar.gz": packed(files), "comfyui-linux.lock": _lf(remote_setup.LOCK),
            "remote.json": (json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n").encode("utf-8")}


def main() -> int:
    if found := private():
        print("Nicht fürs öffentliche Repo, in Remote/:\n  " + "\n  ".join(found))
        return 1
    made = build()
    if "--check" in sys.argv:
        old = [name for name, data in made.items() if not (OUT / name).is_file() or (OUT / name).read_bytes() != data]
        print("veraltet: " + ", ".join(old) if old else "Remote/build/ passt zum Quelltext")
        return 1 if old else 0
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in made.items():
        (OUT / name).write_bytes(data)
        print(f"{name:22} {len(data):>9} Bytes")
    d = json.loads(made["remote.json"])
    print("Tipps: " + ", ".join(f"{k} {len(v)}" for k, v in d["tips"].items()))
    print(f"NVAI-open {d['version']}, ComfyUI {d['comfyui']}, Kennungen {d['signature']} / {d['app_signature']}, "
          f"{len(d['models'])} Modelle, {len(d['plans'])} Kartenstufen")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
