"""Andere Grafikkarte als bei der Einrichtung (seit 1.9.15; GitHub-Issue #10: Radeon RX 7900 XT ausgebaut, Intel Arc
eingebaut. Nutzer 22.12.2026: „nvai hat die änderung nicht gemerkt, es sollte vorschlagen alles dementsprechend
einzurichten“).

Das Setup richtet PyTorch für eine Kartenfamilie ein: CUDA (NVIDIA), ROCm mit den Kernen dieser Radeon oder Vulkan samt
PyTorch für den Prozessor (ältere Radeon, Intel Arc). Nach einem Kartenwechsel rechnete NVAI-open bis 1.9.14 nicht, auf
dem Prozessor oder weiter über Vulkan, ohne es zu sagen. Hier steht, wofür eingerichtet ist (installed_build), was die
Karte braucht (needed, fits) und was die Oberfläche anbietet (status):

- "setup": Die Karte braucht eine andere Einrichtung. „Jetzt umstellen“ startet das Setup-Skript (start_setup), danach
  startet NVAI-open neu. Bis dahin startet kein ComfyUI (blocker), denn es stürzte beim Start ab; „Später“ hebt das auf.
- "missing": Die Karte, für die eingerichtet ist, meldet Windows nicht, da ist nur eingebaute Grafik (Laptop im
  Sparmodus, Stecker, Steckplatz). Hier umzustellen wäre meist falsch, deshalb zuerst der Hinweis.
- "driver": Eine Grafikkarte steckt im Rechner, ihr Treiber fehlt noch.
- "new": Die Einrichtung passt, die Karte ist aber neu: andere Modelle sind hier besser, der Assistent zeigt sie.

Welche Karten schon da waren, steht in <Daten>/setup.json (card, cards_seen); wer zwischen zwei Karten wechselt (eGPU),
wird je Karte nur einmal gefragt. Ohne Eintrag (bis 1.9.14) gilt die Karte beim ersten Start als bekannt, wenn die
Einrichtung zu ihr passt.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from typing import Any

from . import config, display, gpu, remote
from .i18n import lang, t

STATE_FILE = config.DATA_DIR / "setup.json"
RESULT_FILE = config.DATA_DIR / "setup_result.json"  # {"ok", "error", "at"} von install-runtime.ps1 -Relaunch
SCRIPT = config.ROOT / "install-runtime.ps1"
SEEN_MAX = 8
# Was die Umstellung ungefähr lädt (GB), aus den Kopfzeilen der Pakete am 22.12.2026: CUDA torch 1,99 dazu Jeveration
# und Sprache; ROCm 10 0,99 und je Karte 0,24 bis 0,36 (scheitert die Prüfung, 2,2 mit ROCm 7.2.1); Vulkan torch für
# den Prozessor 0,13, sd.cpp 0,03, audio.cpp 0,06
DOWNLOAD_GB = {"cuda": 2.5, "rocm": 1.3, "vulkan": 0.3}
FAMILY = {"cuda": "NVIDIA (CUDA)", "rocm": "AMD Radeon (ROCm)", "cpu": "Vulkan"}
DRIVER_PAGES = {"nvidia": "https://www.nvidia.com/drivers", "amd": "https://www.amd.com/support",
                "intel": "https://www.intel.com/content/www/us/en/download/785597/intel-arc-graphics-windows.html"}

_build: dict[str, Any] | None = None
_adapters: tuple[float, list[dict[str, Any]]] = (0.0, [])
_kind: tuple[float, str | None] = (0.0, None)


# ------------------------------------------------------------------------------------------ was eingerichtet ist

def installed_build() -> dict[str, Any]:
    """{"kind": "cuda" | "rocm" | "cpu" | None, "torch", "targets"}: der PyTorch-Bau im ComfyUI-venv laut dist-info,
    ohne Import, bei ROCm 10 samt den Karten (gfx-Ziele), deren Kerne da sind. ROCm 7.2.1 bringt alle in einem Paket mit,
    targets ist dann leer. None: kein venv gefunden. Testschalter NVAI_SIMULATE_TORCH="2.13.0+rocm10.0.0;gfx1100"."""
    global _build
    if _build is not None:
        return _build
    sim = os.getenv("NVAI_SIMULATE_TORCH", "").strip()
    if sim:
        version, _, rest = sim.partition(";")
        targets = {x for x in re.split(r"[\s,;]+", rest) if x}
    else:
        from . import report
        version = report._torch_version()
        site = config.COMFY_ROOT / ".venv" / "Lib" / "site-packages"
        targets = {m.group(1) for d in site.glob("amd_torch_device_gfx*.dist-info")
                   if (m := re.match(r"amd_torch_device_(gfx[0-9a-f]+)-", d.name))}
    kind = (None if version == "?" else "cuda" if "+cu" in version else "rocm" if "rocm" in version else "cpu")
    _build = {"kind": kind, "torch": version, "targets": targets if kind == "rocm" else set()}
    return _build


def needed(card: dict[str, Any]) -> str:
    """Was diese Karte zum Rechnen braucht: "cuda", "rocm" oder "vulkan" (Intel Arc, Radeon ohne ROCm, seit 1.9.16 eine
    GeForce, die älter ist als GTX 16 und RTX 20)."""
    if card["vendor"] == "nvidia":
        return "vulkan" if gpu.nvidia_unsupported(card) else "cuda"
    if card["vendor"] == "intel" or gpu.amd_unsupported(card["name"]):
        return "vulkan"
    return "rocm"


def _same(a: str, b: str) -> bool:
    return " ".join(a.lower().split()) == " ".join(b.lower().split())


def _judged(card: dict[str, Any]) -> bool:
    """Hat das Setup gerade diese Karte geprüft und sich entschieden (gpu_mode.json: Vulkan, Prozessor oder ROCm zur
    Wahl)? Dann ist die Einrichtung richtig, auch wenn PyTorch auf ihr nicht rechnet."""
    note = gpu._gpu_mode_note()
    return bool(note.get("mode")) and any(_same(str(c), card["name"]) for c in note.get("cards") or [])


def fits(card: dict[str, Any]) -> bool:
    """Passt die Einrichtung zu dieser Karte?"""
    build = installed_build()
    if build["kind"] is None or _judged(card):
        return True
    need = needed(card)
    if need == "vulkan":
        # Vulkan-Programme und PyTorch für den Prozessor liegen schon da (vorher eine andere Karte ohne CUDA/ROCm): Es
        # fehlt nur der Vermerk, den schreibt engine.recheck_card
        from . import engine
        return build["kind"] == "cpu" and engine.installed("vulkan")
    if build["kind"] != need:
        return False
    return need == "cuda" or not build["targets"] or not card.get("arch") or card["arch"] in build["targets"]


# ------------------------------------------------------------------------------------------ welche Karten bekannt sind

def _load() -> dict[str, Any]:
    try:
        saved = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return saved if isinstance(saved, dict) else {}
    except (OSError, ValueError):
        return {}


def refresh() -> None:
    """Nach einer anderen Kartenwahl sofort neu urteilen."""
    global _kind
    _kind = (0.0, None)


def _save(values: dict[str, Any]) -> None:
    refresh()
    data = {**_load(), **values}
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _key(card: dict[str, Any]) -> str:
    return f"{' '.join(card['name'].split())}|{round(float(card.get('vram_total_gb') or 0))}"


def main_card() -> dict[str, Any] | None:
    """Die rechnende Karte (die für Bilder und Videos; ohne eigene Wahl die stärkste), wie hardware.profile."""
    return gpu.detect()


def _own(card: dict[str, Any]) -> bool:
    """Eigene Karte, nicht die Grafik im Prozessor?"""
    return gpu.is_arc(card["name"]) if card["vendor"] == "intel" else not gpu.is_integrated(card["name"])


def remember() -> None:
    """Beim Serverstart: ohne Eintrag die jetzige Karte als bekannt merken, wenn die Einrichtung zu ihr passt."""
    card = main_card()
    if sys.platform == "win32" and card is not None and not _load().get("card") and fits(card):
        _store(card)


def _store(card: dict[str, Any]) -> None:
    """Diese Karte und alle anderen im Rechner sind bekannt (seit 1.9.15 auch die, auf denen NVAI-open nicht rechnet)."""
    here = list(dict.fromkeys([*(_key(c) for c in gpu.choices() if c is not card), _key(card)]))
    seen = [k for k in _load().get("cards_seen") or [] if k not in here]
    _save({"card": {"name": card["name"], "vram_gb": card.get("vram_total_gb"), "vendor": card["vendor"], "key": _key(card)},
           "cards_seen": [*seen, *here][-SEEN_MAX:], "card_later": None})


def _unknown() -> list[dict[str, Any]]:
    """Karten im Rechner, die NVAI-open noch nicht kennt, die rechnende zuerst."""
    saved, main = _load(), main_card()
    known = saved.get("cards_seen") or [(saved.get("card") or {}).get("key")]
    return [c for c in [main, *gpu.choices()] if c is not None and _key(c) not in known]


def acknowledge(later: bool = False) -> None:
    """Der Assistent wurde geschlossen: Passt die Einrichtung, gilt die Karte als bekannt. later: „Später“ bei "setup"
    oder "missing", dann öffnet sich nichts mehr von selbst und nichts ist gesperrt, der Hinweis bleibt."""
    card = main_card()
    if later:
        _save({"card_later": _key(card) if card else "-"})
    elif card is not None and fits(card):
        _store(card)


# ------------------------------------------------------------------------------------------ was die Oberfläche zeigt

def _devices() -> list[dict[str, Any]]:
    """display.adapters, so lange gemerkt wie die Kartenliste (/api/health fragt alle paar Sekunden)."""
    global _adapters
    if gpu.simulated_card():
        return []
    if not _adapters[0] or time.time() - _adapters[0] > gpu._TTL:
        _adapters = (time.time(), display.adapters())
    return _adapters[1]


def _last_error() -> str | None:
    """Woran die letzte Umstellung scheiterte, oder None."""
    try:
        result = json.loads(RESULT_FILE.read_text(encoding="utf-8-sig"))
        return None if result.get("ok") else str(result.get("error") or "?")
    except (OSError, ValueError, AttributeError):
        return None


def _before(card: dict[str, Any] | None, build: str | None) -> str | None:
    """Name der Karte, für die eingerichtet wurde: gemerkt, sonst (Update von 1.9.14 nach dem Wechsel) der Rest, den eine
    ausgebaute Karte in der Registry hinterlässt."""
    saved = _load().get("card") or {}
    name = str(saved.get("name") or "")
    if name and not (card and _same(name, card["name"])):
        return name
    if gpu.simulated_card():
        return None
    vendors = {"cuda": ("nvidia",), "rocm": ("amd",), "cpu": ("amd", "intel")}.get(build or "", ())
    here = {a["name"] for a in _devices()}
    gone = {a["name"] for a in display._registered() if a["vendor"] in vendors and a["name"] not in here and a["driver"] and _own(a)}
    return gone.pop() if len(gone) == 1 else None  # bei mehreren wäre es geraten


def kind() -> str | None:
    """"setup", "missing", "driver", "new" oder None (siehe oben). Eine Sekunde gemerkt: gpu.cpu_mode fragt je
    Modellliste hunderte Male."""
    global _kind
    if time.monotonic() - _kind[0] < 1.0:
        return _kind[1]
    with remote.here():  # es geht immer um die Karte in diesem PC
        _kind = (time.monotonic(), _find_kind())
    return _kind[1]


def _find_kind() -> str | None:
    if sys.platform != "win32" or (build := installed_build()["kind"]) is None:
        return None
    card = main_card()
    own = card is not None and _own(card)
    if not own and any(a["missing_driver"] for a in _devices()):
        return "driver"
    if card is not None and fits(card):
        return "new" if _load().get("card") and _unknown() else None
    if card is None and (build == "cpu" or gpu._gpu_mode_note().get("mode") == "cpu"):
        return None  # ohne eigene Karte eingerichtet, so wollte es das Setup
    return "setup" if own else "missing"


def status() -> dict[str, Any] | None:
    """Steht etwas an? {"kind", "card", "vendor", "vram_gb", "before", "needs", "download_gb", "can_run", "later",
    "title", "text", "action", "url", "error"} oder None. Texte in der Sprache der Anfrage; url: Treiberseite des
    Herstellers; error: Die letzte Umstellung brach ab (ohne Pfad, /api/health ist auch ohne Zugangsschlüssel lesbar)."""
    what = kind()
    if what is None:
        return None
    card, build = main_card(), installed_build()["kind"]
    out: dict[str, Any] = {"kind": what, "card": card["name"] if card else None, "vendor": card["vendor"] if card else None,
                           "vram_gb": card.get("vram_total_gb") if card else None, "needs": None, "download_gb": None,
                           "can_run": False, "action": None, "before": None, "url": None, "error": None,
                           "later": _later(card)}
    if what == "driver":
        bare = next(a for a in _devices() if a["missing_driver"])
        maker = display.VENDOR_NAMES[bare["vendor"]]
        return {**out, "vendor": bare["vendor"], "url": DRIVER_PAGES[bare["vendor"]],
                "title": t(f"Treiber für die Grafikkarte von {maker} fehlt", f"The driver of the {maker} graphics card is missing"),
                "text": t(f"Im Rechner steckt eine Grafikkarte von {maker}, Windows nutzt für sie aber noch den Basistreiber. "
                          f"Den aktuellen Treiber von {maker} installieren und NVAI-open neu starten.",
                          f"This computer has a graphics card by {maker}, but Windows still uses its basic driver. Install the "
                          f"current driver from {maker} and restart NVAI-open.")}
    before = _before(card, build)
    if what == "new" and (fresh := _unknown()) and _key(fresh[0]) != _key(card):
        # Eine weitere Karte steckt daneben, gerechnet wird wie bisher (Nutzer 22.12.2026: „bei multi gpu soll ich auch
        # auswählen können auf welchem“)
        return {**out, "before": before, "later": False,
                "title": t(f"Weitere Grafikkarte: {nice(fresh[0])}", f"Another graphics card: {nice(fresh[0])}"),
                "text": t(f"Sie nimmt der {nice(card)} von selbst Arbeit ab, sobald mehreres in der Schlange steht. Was sie "
                          "übernimmt, stellst du unter „Modelle“ → „Deine Hardware“ ein.",
                          f"It takes work off the {nice(card)} by itself as soon as several things are in the queue. What it takes "
                          "over is set under “Models” → “Your hardware”.")
                if (helps := gpu.second_state())["on"] and helps["name"] == fresh[0]["name"] else
                t(f"NVAI-open rechnet weiter auf {nice(card)}. Unter „Auf welcher Karte rechnen?“ kannst du wechseln.",
                  f"NVAI-open keeps computing on {nice(card)}. Under “Which card should compute?” you can switch.")}
    if what == "new":
        best = t("Der Assistent zeigt, welche Modelle auf dieser Karte am besten laufen.",
                 "The assistant shows which models run best on this card.")
        if gpu.chosen_vendor() == card["vendor"]:
            return {**out, "before": before, "later": False,
                    "title": t(f"NVAI-open rechnet jetzt auf {nice(card)}", f"NVAI-open now computes on {nice(card)}"),
                    "text": (t(f"Vorher: {before}. ", f"Before: {before}. ") if before else "") + best}
        return {**out, "before": before, "later": False,
                "title": t(f"Neue Grafikkarte: {nice(card)}", f"New graphics card: {nice(card)}"),
                "text": t("NVAI-open rechnet schon auf ihr. ", "NVAI-open already computes on it. ")
                + (t(f"Vorher steckte hier: {before}. ", f"Before, this computer had: {before}. ") if before else "") + best}
    was = before or FAMILY[build]
    if failed := _last_error():
        out["error"] = t(f"Die letzte Umstellung brach ab: {failed} Einzelheiten stehen in install.log im Datenordner "
                         "(Modelle → Speicherorte).",
                         f"The last switch did not finish: {failed} Details are in install.log in the data folder "
                         "(Models → Storage locations).")
    if what == "missing":
        need = needed(card) if card else None
        text = t(f"NVAI-open ist für {was} eingerichtet, Windows meldet diese Karte gerade nicht. Im Laptop den Spar- oder "
                 "iGPU-Modus ausschalten; sonst Stromstecker, Steckplatz und Treiber prüfen. Danach NVAI-open neu starten.",
                 f"NVAI-open is set up for {was}, but Windows does not report this card right now. On a laptop switch off the "
                 "eco or iGPU mode; otherwise check the power cable, the slot and the driver. Then restart NVAI-open.")
        if card:
            text += " " + t(f"Ist sie ausgebaut, lässt sich NVAI-open auf {nice(card)} umstellen.",
                            f"If it was removed, NVAI-open can be switched to {nice(card)}.")
        return {**out, "before": was, "needs": need, "download_gb": DOWNLOAD_GB.get(need or ""),
                "can_run": bool(card) and can_run(), "action": t("Trotzdem umstellen", "Switch anyway") if card else None,
                "title": t("Die Grafikkarte wird nicht gefunden", "The graphics card is not found"), "text": text}
    need = needed(card)
    how = {"cuda": t("Diese Karte rechnet mit CUDA", "This card computes with CUDA"),
           "rocm": t("Diese Karte rechnet mit ROCm", "This card computes with ROCm"),
           "vulkan": t("Bilder, Videos und Ton rechnen auf dieser Karte über Vulkan",
                       "On this card, images, videos and sound compute through Vulkan")}[need]
    size = DOWNLOAD_GB[need]
    size_de, size_en = f"{size:.1f}".replace(".", ","), f"{size:.1f}"
    if can_run():
        what = t(f"„Jetzt umstellen“ lädt rund {size_de} GB, richtet alles für sie ein und startet NVAI-open neu. Modelle und "
                 "Projekte bleiben.",
                 f"“Switch now” downloads about {size_en} GB, sets everything up for it and restarts NVAI-open. Models and "
                 "projects stay.")
    else:
        what = by_hand(need)
    if build == "cuda" and need == "vulkan" and card["vendor"] == "nvidia" and not before:
        # Eine GTX 1080 steckte schon immer hier, bis 1.9.15 richtete das Setup sie wie eine RTX ein
        return {**out, "needs": need, "download_gb": size, "can_run": can_run(), "action": t("Jetzt umstellen", "Switch now"),
                "title": t(f"Umstellen auf Vulkan: {nice(card)}", f"Switch to Vulkan: {nice(card)}"),
                "text": t(f"PyTorch mit CUDA 13 rechnet erst ab GTX 16 und RTX 20. {how}. {what}",
                          f"PyTorch with CUDA 13 needs a GTX 16, an RTX 20 or newer. {how}. {what}")}
    picked = gpu.chosen_vendor() == card["vendor"]  # selbst gewählt, dann ist sie nicht unbedingt neu
    return {**out, "before": was, "needs": need, "download_gb": size, "can_run": can_run(),
            "action": t("Jetzt umstellen", "Switch now"),
            "title": t(f"Umstellen auf {nice(card)}", f"Switch to {nice(card)}") if picked else
            t(f"Neue Grafikkarte: {nice(card)}", f"New graphics card: {nice(card)}"),
            "text": t(f"NVAI-open ist noch für {was} eingerichtet. {how}. {what}",
                      f"NVAI-open is still set up for {was}. {how}. {what}")}


def by_hand(need: str) -> str:
    """Die Fassung aus dem Quellcode stellt sich nicht selbst um; ihr Skript richtet nur NVIDIA-Karten ein."""
    if need == "cuda":
        return t("Dafür scripts\\setup_comfyui.ps1 noch einmal ausführen (NVAI-open läuft hier nicht aus dem Setup).",
                 "For that, run scripts\\setup_comfyui.ps1 again (this NVAI-open does not come from the setup).")
    return t("Das geht nur mit dem Setup von GitHub (NVAI-open läuft hier aus dem Quellcode).",
             "That only works with the setup from GitHub (this NVAI-open runs from the source code).")


def options() -> list[dict[str, Any]]:
    """Die Karten für „Auf welcher Karte rechnen?“ (seit 1.9.15): alle eigenen im Rechner. active: rechnet (oder ist dafür
    gewählt); compute: cuda, rocm oder vulkan; ready: die Einrichtung passt schon, sonst lädt das Umstellen download_gb."""
    main, out = main_card(), []
    for c in gpu.choices():
        need, ready = needed(c), fits(c)
        # RX 5000 und RX 6500/6400: das Setup lädt ROCm dazu, gerechnet wird über Vulkan, solange niemand ROCm wählt
        way = "vulkan" if c["vendor"] == "amd" and c.get("arch") in gpu.AMD_EXPERIMENTAL else need
        out.append({"vendor": c["vendor"], "index": c["index"], "name": c["name"], "vram_gb": c.get("vram_total_gb"),
                    "active": main is not None and (c["vendor"], c["index"]) == (main["vendor"], main["index"]),
                    "compute": way, "ready": ready, "download_gb": None if ready else DOWNLOAD_GB[need],
                    "by_hand": None if ready or can_run() else by_hand(need)})
    return out


def nice(card: dict[str, Any]) -> str:
    """„Intel(R) Arc(TM) Pro B70 Graphics“ → „Intel Arc Pro B70“ für die Texte (cardName in GpuPicker.tsx kürzt noch mehr)"""
    return " ".join(re.sub(r"(Arc.*) Graphics$", r"\1", re.sub(r"\((?:R|TM)\)", " ", card["name"], flags=re.I)).split())


def _later(card: dict[str, Any] | None) -> bool:
    return _load().get("card_later") == (_key(card) if card else "-")


def pending() -> bool:
    """Passt die Einrichtung nicht zur Karte, und wurde nicht „Später“ gewählt? Dann meldet gpu.cpu_mode "needs_setup",
    und ComfyUI startet nicht (blocker)."""
    return kind() in ("setup", "missing") and not _later(main_card())


def blocker() -> str | None:
    """Warum ComfyUI jetzt nicht starten soll, oder None. Mit PyTorch für eine andere Kartenfamilie stürzte es beim Start
    ab oder rechnete stundenlang auf dem Prozessor."""
    st = status() if pending() else None
    if st is None:
        return None
    where = t("Oben in der Leiste auf die Grafikkarte klicken, dann „Einrichten …“.",
              "Click the graphics card in the top bar, then “Set up …”.")
    return f"{st['title']}. {st['text']} {where}"


# ------------------------------------------------------------------------------------------ umstellen

def can_run() -> bool:
    """Kann NVAI-open sich selbst umstellen? Nur in der Setup-Fassung, dort liegt das Skript daneben."""
    from . import folders
    return sys.platform == "win32" and folders.managed() and SCRIPT.exists()


def command() -> list[str]:
    """Aufruf des Setup-Skripts wie über „NVAI-open reparieren“, dazu -Relaunch: beendet NVAI-open vorher und startet es
    danach wieder, auch nach einem Fehler."""
    root = config.ROOT
    cmd = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT), "-App", str(root),
           "-DataDir", str(config.DATA_DIR), "-Lang", "de" if lang() == "de" else "en", "-Relaunch"]
    # Beide Ordner legt das Setup nur an, wenn sie dort gewählt waren. 3D überspringt das Skript ohne NVIDIA-Karte selbst;
    # wechselt jemand später zu NVIDIA, kommt es so dazu
    if (root / "external" / "triposg").is_dir():
        cmd.append("-With3D")
    if (root / "addon" / "requirements.lock").exists():
        cmd.append("-WithAddon")
    return cmd


def start_setup(vendor: str | None = None, index: int | None = None) -> dict[str, Any]:
    """„Jetzt umstellen“: das Setup-Skript in einem eigenen, sichtbaren Fenster starten (es zeigt den Fortschritt der
    Downloads). vendor und index: erst diese Karte wählen („Auf welcher Karte rechnen?“); das Skript liest die Wahl aus
    gpus.json. Wirft ValueError, wenn hier nichts umzustellen ist oder NVAI-open nicht aus dem Setup kommt; die Wahl
    bleibt dann, wie sie war."""
    before = gpu._stored()
    try:
        if vendor is not None:
            gpu.set_assignment({"vendor": vendor, "index": index})
        elif gpu.chosen_vendor() and (card := main_card()) and gpu.chosen_vendor() != card["vendor"]:
            gpu.set_assignment({"vendor": card["vendor"]})  # die gewählte Karte steckt nicht mehr im Rechner
        refresh()
        return _start()
    except (ValueError, OSError):
        if gpu._stored() != before:
            gpu._store_assignment(before)
            refresh()
        raise


def _start() -> dict[str, Any]:
    st = status()
    if st is None or st["kind"] not in ("setup", "missing") or not st["needs"]:
        raise ValueError(t("Die Einrichtung passt schon zur Grafikkarte.", "The setup already fits the graphics card."))
    if not can_run():
        raise ValueError(by_hand(st["needs"]))
    if not _load().get("card"):  # Update nach dem Wechsel: Nach dem Neustart soll der Assistent die Modelle zeigen
        _save({"card": {"name": st["before"] or "", "vendor": None, "vram_gb": None, "key": "-"}, "cards_seen": ["-"]})
    elif (card := main_card()) is not None:  # ebenso, wenn sie schon länger neben der anderen steckt und nun gewählt ist
        _save({"cards_seen": [k for k in _load().get("cards_seen") or [] if k != _key(card)] or ["-"]})
    RESULT_FILE.unlink(missing_ok=True)
    env = {k: v for k, v in os.environ.items() if k not in ("NVAI_DATA_DIR", "NVAI_MODEL_DIR")}
    # Die Programmdateien des venv sind gleich frei: Das Skript beendet zuerst diesen Server
    subprocess.Popen(command(), cwd=str(config.ROOT), env=env, close_fds=True,
                     creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    return {"ok": True, "needs": st["needs"], "download_gb": st["download_gb"]}
