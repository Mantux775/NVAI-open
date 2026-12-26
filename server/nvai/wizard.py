"""Assistent im Studio (seit 0.5.28; Nutzer 14.11.2026: „es soll auch anhand meiner hardware mir die modelle
vorschlagen, mit warscheinlicher berechnungszeit, und eher die top modelle vorschlagen, auch wenn die langsamer
laufen, quallität zählt“).

- **Modelle:** je Aufgabe (Bild, Video, Stimme, Musik) die beste Fassung, die der Server für diese Karte empfiehlt
  (NVFP4 auf RTX 50, INT8 auf älteren, AMD-Fassungen auf Radeon), auch wenn sie langsamer ist. Daneben stehen die
  anderen Modelle, die den Ablauf tragen, zur Wahl (Nutzer 14.11.: „der assistent soll auch model auswählen lassen,
  aber der beste ist vorgewählt, und wenn kein noch da anfragen zum herunterladen“); fehlende lädt die Oberfläche
  nach Rückfrage über den normalen Download. Modelle mit harter Lizenzgrenze (MiniMax H3) stehen erst zur Wahl, wenn
  der Nutzer ihre Lizenz unter „Modelle“ bestätigt hat (seit 1.9.12; Nutzer: „es soll möglich sein minimax in
  filmassistent auszuwählen“); LTX-2.5 bleibt vorgewählt.
- **Zeiten:** zuerst aus eigenen Läufen auf diesem Rechner (Median, je Bild, je Satz), sonst aus
  Referenzmessungen auf einer RTX 5060 Ti 16 GB geteilt durch die geschätzte Geschwindigkeit der Karte
  (Hardware-Katalog, hardware.py). Reicht der Grafikspeicher nicht (gpu.fits „nein“) und ist er kleiner als bei der
  Referenz, lädt ComfyUI je Schritt nach: grob anderthalbmal so lang (an PCIe 4.0 x8 kaum langsamer, am langsamen
  Anschluss deutlich). Die Videos schätzt seit 1.10.0 dieselbe Rechnung wie im Studio (estimate.one mit dem Auftrag, den
  die Szene später bekommt).
- **Drei Wege für die Videos** (seit 1.10.0; Nutzer 23.12.2026: „dann unter Models soll es mir auch die option anbieten
  mit "fast drafts" and then "finalise"“): gleich fertig in bester Qualität, erst schnelle Entwürfe und danach
  finalisieren, oder schneller in einfacherer Qualität. Zur Wahl steht nur, was sich auf dieser Karte mit diesem Modell
  wirklich unterscheidet.
"""
from __future__ import annotations

import re
import statistics
from typing import Any

from . import catalog, db, hardware, preselect, registry, workflows
from .hardware import MODEL_REF, REF_VRAM_GB

# Gemessen auf RTX 5060 Ti 16 GB (NVFP4-Fassungen), Sekunden; Quellen: Datenbank der Installation 13.11.2026
# (Kurzfilm mit Somi), notizen/laufzeiten.md
REF = {
    "character": 22.0,        # FLUX 3 Klein: 2 Entwürfe in rund 1 MP aus Text (21,4–21,9 s je Auftrag)
    "character_ref": 48.0,    # dasselbe mit einer Vorlage als Referenzbild (47–49 s)
    "start_image": 77.0,      # FLUX 3 Klein mit Referenz: 2 Bilder 1920 × 1088 (74–80 s)
    "voice_line": 7.0,        # Qwen3-TTS 1.7B je Satz, warm
    "voice_load": 45.0,       # erster Satz nach dem Start: Modell laden
    "music": 10.0,            # Stable Audio 3 Medium, 60 s Musik (8–11 s)
    "export": 0.8,            # Studio-Export YouTube 1080p je Sekunde Film (30 s in 24 s), Video-Encoder der Karte
}
# Die Wege für die Videos und die Einstellung, die das Projekt dafür bekommt (settings.video_quality)
WAYS = (("best", "dfr"), ("draft", "draft"), ("fast", "standard"))
# Je Aufgabe: Art im Katalog und die Familien zur Wahl, die beste zuerst (an ihr sind die Zeiten in REF gemessen).
# Bild: die vier empfohlenen Modelle, sie verstehen Prompts in ganzen englischen Sätzen (CLIP-Familien nicht, Qwen-Image
# 2.1 ist nicht kommerziell). Video: dazu jedes andere Modell, das ein Startbild nimmt (jede Szene bekommt eins).
ROLES = {
    "image": ("image", catalog.PREFERRED["start_images"]),
    # Video: LTX-2.5 vorn, MiniMax H3 gleich dahinter (seit 1.9.12, nur mit bestätigter Lizenz, siehe _fits)
    "video": ("video", ("ltx25", "ltx25_gguf", "minimax_h3", "minimax_h3_fast")),
    # Stimme: Qwen3-TTS spricht nach Beschreibung; Chatterbox (seit 1.9.16) spricht Sprachen, die dort fehlen (Türkisch,
    # Niederländisch, Polnisch …), mit seiner eingebauten Stimme
    "speech": ("speech", catalog.PREFERRED["speech"]),
    "music": ("audio", ("stable_audio3",)),
}
# Base-Fassung von FLUX 3 (brachte nichts) und Qwens Lightning-Fassung (nur für Entwürfe)
SKIP = catalog.DRAFT_ONLY
# Videomodelle, die den Ton mit dem Bild erzeugen (MiniMax H3 seit 1.9.12: Stereoton, wie studio.SOUND_FAMILIES)
SOUND_FAMILIES = {"ltx25", "ltx23", "kandinsky6", "ltx25_gguf", "minimax_h3", "minimax_h3_fast", "minimax_h3_ref2va",
                  "minimax_h3_tiny"}
# Fassungen desselben Modells (NVFP4, INT8 …) stehen nur einmal zur Wahl
# w4a8 seit 1.8.1: LTX-2.5 W4A8 gehört zur Gruppe von NVFP4 und INT8 (sonst schlug der Assistent auf RTX 30/40 die
# NVFP4-Fassung vor, weil dort weder NVFP4 noch INT8 empfohlen sind)
_QUANT = re.compile(r"-(nvfp4|int8|w4a8|fp8|bf16|fp16)$")


def _fits(role: str, m: Any, feats: dict[str, Any], refs: bool, ignore_license: bool = False,
          language: str | None = None) -> bool:
    """Trägt das Modell den Ablauf des Assistenten? `refs`: Die Startbilder entstehen aus einem Entwurf oder Porträt
    als Referenzbild (mit Figur). `ignore_license`: ohne die Lizenzgrenze prüfen (license_hidden). `language`: Sprache
    der Sätze (None oder auto = noch offen)."""
    kind, families = ROLES[role]
    if m.kind != kind or m.id.startswith(SKIP):
        return False
    # Harte Lizenzgrenze (MiniMax: ganze Länder ausgeschlossen, auch die EU): nur, wenn der Nutzer die Lizenz unter
    # „Modelle“ bestätigt hat (seit 1.9.12; bis 1.9.11 nie, auch nicht mit bestätigter Lizenz)
    if m.license_badge and not getattr(m, "license_confirmed", False) and not ignore_license:
        return False
    # Was auf dieser Karte nicht rechnet, nie vorschlagen (seit 1.5.0: auf einer RX 580 stand sonst LTX-2.5 in NVFP4
    # vorn, das dort nicht läuft, statt der Vulkan-Fassung)
    if getattr(m, "usable", True) is False:
        return False
    if feats.get("needs_sound"):
        return False  # LongCat: nur Szenen, in denen jemand eine Aufnahme spricht, kein Modell für einen ganzen Film
    if role == "video":
        return (m.workflow in workflows.I2V_WORKFLOWS | workflows.OPTIONAL_START_WORKFLOWS
                or bool(feats.get("start_image")))
    if m.family not in families:
        return False
    if role == "speech" and language and language != "auto" and language not in (feats.get("languages") or [language]):
        return False
    if role == "image" and refs:
        # Krea 2 nimmt Referenzen nur als Stilvorlage, eine Figur hält es damit nicht
        return int(feats.get("references") or 0) > 0 and feats.get("reference_kind") != "style"
    return True


def _option(m: Any, feats: dict[str, Any]) -> dict[str, Any]:
    gated = [] if m.installed else [r for r in m.gated_repos if m.gated_access.get(r) != "granted"]
    return {"id": m.id, "name": m.name, "family": m.family, "installed": bool(m.installed),
            "runnable": bool(m.runnable), "partial": bool(m.partially_installed), "recommended": bool(m.recommended),
            "size_gb": m.size_gb, "vram_gb": m.vram_gb, "fits_vram": m.fits_vram, "dfr": bool(feats.get("dfr")),
            "commercial_ok": bool(m.commercial_ok), "license": m.license, "sound": m.family in SOUND_FAMILIES,
            "lipsync": bool(feats.get("audio_input")), "loop": bool(feats.get("loop")), "gated": gated}


def options(role: str, refs: bool = False, language: str | None = None, first: str | None = None,
            recording: bool = False) -> list[dict[str, Any]]:
    """Was der Assistent für eine Aufgabe zur Wahl stellt, die beste Familie zuerst (sie ist vorgewählt). Je Modell eine
    Fassung: die für diese Karte empfohlene, wenn sie geladen ist, sonst eine geladene (die läuft gleich, statt einen
    zweiten Download zu verlangen), sonst die empfohlene, sonst die erste. Qualität vor Tempo: Die beste Familie bleibt
    vorn, auch wenn sie fehlt und eine andere geladen ist. `first` (seit 1.10.0): dieses Modell vorn, auch wenn es sonst nicht
    dabei wäre (das Bildmodell, das die LoRA einer Figur nimmt). `recording`: Alle Stimmen kommen aus Aufnahmen, die Chatterbox
    spricht (registry.pick_speech_model)."""
    kind, families = ROLES[role]
    groups: dict[str, list[Any]] = {}
    feats: dict[str, dict[str, Any]] = {}
    for m in registry.list_models(kind):
        entry = registry.get_entry(m.id) or {}
        f = registry.features_for(entry) if entry else {}
        if _fits(role, m, f, refs, language=language):
            groups.setdefault(_QUANT.sub("", m.id), []).append(m)
            feats[m.id] = f
    out = []
    for cands in groups.values():
        m = (next((x for x in cands if x.recommended and x.installed), None)
             or next((x for x in cands if x.installed), None)
             or next((x for x in cands if x.recommended), None) or cands[0])
        out.append(_option(m, feats[m.id]))
    if first and all(o["id"] != first for o in out):
        m = next((x for x in registry.list_models(kind) if x.id == first), None)
        if m is not None:
            out.append(_option(m, registry.features_for(registry.get_entry(first) or {})))
    rank = {f: i for i, f in enumerate(families)}
    if role == "speech" and recording and language and language != "auto":
        rank["chatterbox"] = -1
    # Bilder: hier empfohlene zuerst (FLUX 3 über Vulkan ist auf kleinen Karten zu langsam, catalog.VULKAN_LARGE)
    out.sort(key=lambda o: (o["id"] != first, role == "image" and not o["recommended"], rank.get(o["family"], len(families))))
    return out


def _figure_cards(figures: Any) -> list[dict[str, Any]]:
    """Die Figuren des Vorhabens als Karten (seit 1.10.0): {} = neu, bekommt aus Entwürfen ein Hauptbild; {"lora": id} mit dem
    Trainingsbild, wenn es eins gibt; {"card": {"project", "id"}} die Karte aus ihrem Projekt."""
    from . import studio  # erst hier: studio wird früh importiert und zieht viel nach
    out = []
    for i, f in enumerate(figures if isinstance(figures, list) else []):
        f = f if isinstance(f, dict) else {}
        picture = [{"role": "main", "chosen": True, "asset_id": ""}]
        c: dict[str, Any] = {"images": picture, "loras": []}
        try:
            if f.get("lora"):
                fields, photo = studio._lora_card(str(f["lora"]))
                c = {"images": picture if photo else [], "loras": fields["loras"]}
            elif isinstance(f.get("card"), dict):
                card = studio.characters(studio.load(str(f["card"].get("project"))))[str(f["card"].get("id"))]
                c = {"images": card.get("images") or [], "loras": card.get("loras") or []}
        except (studio.StudioError, KeyError):
            pass  # inzwischen gelöscht: wie eine neue Figur
        out.append({"id": f"f{i}", "kind": "person", **c})
    return out


def _figure_model(cards: list[dict[str, Any]]) -> str | None:
    """Das geladene Bildmodell, das alle Figuren zusammen hält, wenn eine davon aus einer LoRA kommt (dieselbe Wahl wie beim
    Startbild, studio._start_image_model). None: die übliche Reihenfolge, neue Figuren brauchen ein Modell mit Referenzbildern."""
    if not any(c["loras"] for c in cards):
        return None
    from . import studio
    mid = studio._start_image_model({"settings": {}, "characters": cards}, {"params": {"characters": [c["id"] for c in cards]}})
    entry = registry.get_entry(mid) if mid else None
    return mid if entry and len(studio._cards_held(cards, entry)) == len(cards) else None


def license_hidden(role: str, refs: bool = False) -> list[str]:
    """Namen geladener Modelle, die nur fehlen, weil ihre Lizenz noch nicht bestätigt ist (MiniMax H3, seit 1.9.12).
    Der Assistent sagt dazu, wo man sie bestätigt (Anlass eine Frage auf Reddit: MiniMax war geladen, der Assistent
    schlug trotzdem LTX-2.5 zum Herunterladen vor, ohne zu sagen, warum)."""
    kind, _families = ROLES[role]
    names: dict[str, str] = {}
    for m in registry.list_models(kind):
        if not m.license_badge or m.license_confirmed or not (m.installed or m.partially_installed):
            continue
        entry = registry.get_entry(m.id) or {}
        if _fits(role, m, registry.features_for(entry) if entry else {}, refs, ignore_license=True):
            names.setdefault(_QUANT.sub("", m.id), m.name)
    return list(names.values())


def _factor(role: str, model: dict[str, Any] | None) -> float | None:
    """Wie lange dieses Modell gegenüber der Familie braucht, an der REF gemessen ist (1.0 für sie selbst); None = keine
    Schätzung. Bildmodelle grob aus den Referenzzeiten je Modell (alle um 1 MP mit ihren Standardschritten gemessen)."""
    if not model:
        return None
    best_family = ROLES[role][1][0]
    if model["family"] == best_family:
        return 1.0
    if role == "speech":
        # Chatterbox rechnet je Satz drei Fassungen und behält die beste (jobs._tts_chatterbox): warm rund 5 s je Fassung
        # samt Bewertung, die ersten drei kalt 62 s (notizen/audio.md)
        return 3.0 if model["family"] == "chatterbox" else None
    if role != "image":
        return None
    own = MODEL_REF.get(model["id"]) or MODEL_REF.get(model["family"])
    base = MODEL_REF.get(best_family)
    return own[0] / base[0] if own and base else None


def _history(model_id: str, kind: str, unit) -> tuple[float | None, int]:
    """Median der letzten Läufe dieses Modells auf diesem Rechner, je Einheit (`unit(params) -> Anzahl` oder None,
    wenn der Lauf nicht vergleichbar ist)."""
    samples = []
    for k, params, started, finished in db.recent_done_jobs(kind, 400):
        if params.get("model_id") != model_id or not started or not finished:
            continue
        n = unit(params)
        if n:
            samples.append((finished - started) / n)
        if len(samples) >= 20:
            break
    return (statistics.median(samples), len(samples)) if len(samples) >= 2 else (None, len(samples))


def _mp(p: dict[str, Any]) -> float:
    return float(p.get("width") or 0) * float(p.get("height") or 0) / 1e6


def _clips(req: dict[str, Any]) -> list[tuple[float, bool]]:
    """Länge jeder Videoszene in Sekunden und ob sie mit einem eigenen Startbild beginnt (Anschlüsse nicht). Ohne `clips` die
    Summe (video_seconds) in Szenen zu rund 5 s."""
    raw = req.get("clips")
    if isinstance(raw, list) and raw:
        out = []
        for x in raw[:400]:
            d = x if isinstance(x, dict) else {"seconds": x}
            try:
                secs = float(d.get("seconds") or 0)
            except (TypeError, ValueError):
                continue
            if 0 < secs <= 600:
                out.append((round(secs, 3), d.get("start") is not False))
        return out
    total = float(req.get("video_seconds") or 0)
    n = max(1, round(total / 5))
    return [(round(total / n, 3), True)] * n if total > 0 else []


def _project_settings(req: dict[str, Any]) -> dict[str, Any]:
    """Format und Vorlauf: beim Einfügen (project_id) die des Projekts, sonst 1080p quer oder hochkant wie beim Anlegen."""
    from . import studio
    if req.get("project_id"):
        try:
            s = studio.load(str(req["project_id"]))["settings"]
            return {k: s[k] for k in ("width", "height", "lead_in_s") if s.get(k) is not None}
        except studio.StudioError:
            pass
    w, h = (1080, 1920) if req.get("format") == "portrait" else (1920, 1080)
    return {"width": w, "height": h}


def _add_up(parts: list[dict[str, Any]]) -> tuple[float | None, str, int]:
    """Summe mehrerer Schätzungen: Sekunden (None, sobald eine fehlt), die unsicherste Quelle, die wenigsten Läufe."""
    if not parts or any(x.get("seconds") is None for x in parts):
        return None, "unknown", 0
    order = ("history", "estimate", "rough")
    source = max((str(x.get("source") or "rough") for x in parts), key=lambda x: order.index(x) if x in order else 2)
    return sum(float(x["seconds"]) for x in parts), source, min(int(x.get("runs") or 0) for x in parts)


def _way(way: str, video: dict[str, Any], clips: list[tuple[float, bool]], settings: dict[str, Any], looped: bool,
         prof: dict[str, Any]) -> dict[str, Any]:
    """Ein Weg für alle Videoszenen: Einstellung des Projekts, Größe und Qualität der Clips, Zeit. Bei Entwürfen dazu Größe und
    Zeit der Entwürfe; width und height nennen immer den fertigen Clip (in dessen Größe entstehen auch die Startbilder)."""
    from . import drafts, estimate, studio
    quality = dict(WAYS)[way]
    entry = registry.get_entry(video["id"]) or {}
    seen: dict[tuple[float, bool], tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]] = {}
    for clip in clips or [(5.0, True)]:
        if clip in seen:
            continue
        secs, start = clip
        scene = {"seconds": secs, "model_id": video["id"],
                 "params": {**({"image_asset_id": "-"} if start else {}), **({"loop": True} if looped else {})}}
        asked = studio.planned({**settings, "video_quality": quality}, scene)
        done, rest = asked, {}
        if way == "draft":
            done = studio.planned({**settings, "video_quality": "dfr"}, scene)
            # Ein echter Entwurf ist die erste Stufe des fertigen Clips, sonst rechnet „⇧ Final“ den Clip ganz neu
            rest = estimate.one("txt2video", {**done, **({"draft_asset_id": "-"} if asked.get("draft") else {})}, True, prof)
        seen[clip] = (asked, done, estimate.one("txt2video", asked, True, prof), rest)
    asked, done = next(iter(seen.values()))[:2]
    seconds, source, runs = _add_up([seen[c][2] for c in clips])
    out = {"id": way, "quality": quality, "clip_quality": done.get("quality"), "refine": done.get("quality") == "refine",
           "width": int(done["width"]), "height": int(done["height"]), "seconds": seconds, "source": source, "runs": runs,
           "draft": None, "final_seconds": None}
    if way == "draft":
        w, h = drafts.size(entry, asked["width"], asked["height"]) if asked.get("draft") else (asked["width"], asked["height"])
        final, fsource, fruns = _add_up([seen[c][3] for c in clips])
        out.update(draft={"width": int(w), "height": int(h), "same_clip": bool(asked.get("draft"))}, final_seconds=final,
                   final_source=fsource, final_runs=fruns)
    return out


def _ways(video: dict[str, Any], clips: list[tuple[float, bool]], settings: dict[str, Any], looped: bool,
          prof: dict[str, Any]) -> list[dict[str, Any]]:
    """Die Wege, die sich mit diesem Modell auf dieser Karte wirklich unterscheiden; „best“ immer."""
    best = _way("best", video, clips, settings, looped, prof)
    draft = _way("draft", video, clips, settings, looped, prof)
    fast = _way("fast", video, clips, settings, looped, prof)
    out = [best]
    if draft["draft"]["same_clip"] or draft["draft"]["width"] * draft["draft"]["height"] < 0.9 * best["width"] * best["height"]:
        out.append(draft)
    if any(fast[k] != best[k] for k in ("clip_quality", "width", "height")):
        out.append(fast)
    return out


def plan(req: dict[str, Any]) -> dict[str, Any]:
    """Modelle, Bildgröße, Qualität und geschätzte Rechenzeit für ein Vorhaben des Assistenten.
    req: format ('landscape'|'portrait'), quality ('best'|'draft'|'fast', siehe WAYS), character (Zahl der Figuren, deren
    Entwürfe noch kommen; true = 1), character_ref (bool), cast (bool: Startbilder mit Figur oder Porträt als Referenz),
    figures (die Figuren, _figure_cards), start_images (Anzahl), clips (je Videoszene {seconds, start: beginnt mit einem
    Startbild}, sonst video_seconds als Summe), voice_lines (Anzahl), recording (bool: eine Stimme kommt aus einer Aufnahme),
    music (bool), models ({Aufgabe: Modell-ID}, eigene Wahl; was nicht passt, fällt auf die beste zurück), language (Sprache
    der Sätze), photo (bool: Weg mit Foto, die Szenen laufen dann als Schleife, wenn das Videomodell das kann), project_id
    (beim Einfügen: Format und Vorlauf dieses Projekts).
    Antwort: models (gewählt), options (zur Wahl), best (vorgewählt), ways (die Wege für die Videos mit Größe und Zeit) und way
    (der gewählte; fehlt der gewünschte, „best“), quality (Einstellung des Projekts dafür), clip_quality (so rechnen die
    Szenen), width und height (der fertige Clip), figures_held (das Bildmodell hält alle Figuren zugleich), license_hidden
    (geladene Videomodelle, die erst mit bestätigter Lizenz zur Wahl stehen)."""
    prof = hardware.profile()
    refs = bool(req.get("cast") or req.get("character") or req.get("character_ref"))
    wanted = req.get("models") if isinstance(req.get("models"), dict) else {}
    language = str(req.get("language") or "") or None
    cards = _figure_cards(req.get("figures"))
    figure_model = _figure_model(cards)
    opts = {role: options(role, refs, language, figure_model if role == "image" else None, bool(req.get("recording")))
            for role in ROLES}
    models = {role: next((o for o in lst if o["id"] == wanted.get(role)), None) or (lst[0] if lst else None)
              for role, lst in opts.items()}
    sp = prof["speed"] or 1.0
    video = models.get("video") or {}
    clips = _clips(req)
    # Weg mit Foto: Jede Szene läuft als Schleife, wenn das Videomodell das kann (Wizard.tsx)
    ways = (_ways(video, clips, _project_settings(req), bool(req.get("photo")) and bool(video.get("loop")), prof)
            if video else [])
    way = next((x for x in ways if x["id"] == req.get("quality")), ways[0] if ways else None)
    if way:
        w, h = way["width"], way["height"]
    else:  # kein Videomodell auf dieser Karte: die Startbilder trotzdem im Format des Projekts
        size = preselect.fit_size(*(_project_settings(req)[k] for k in ("width", "height")), (1920, 1088), 64)
        w, h = size["width"], size["height"]
    # Hält das Bildmodell alle Figuren zugleich? Sonst nimmt jede Szene das, das zu ihren Figuren passt
    held = True
    if any(c["loras"] for c in cards) and models.get("image"):
        from . import studio
        held = len(studio._cards_held(cards, registry.get_entry(models["image"]["id"]))) == len(cards)
    notes: list[str] = [] if held else ["figures_split"]
    # Nachladen kostet nur gegenüber der Referenz Zeit: dort ist es in den Messwerten schon enthalten (LTX-2.5 meldet auch
    # auf 16 GB „nein“ und wurde so gemessen)
    smaller = bool(prof["vram_gb"]) and prof["vram_gb"] < REF_VRAM_GB - 0.5
    if video and video.get("fits_vram") == "nein" and smaller:
        notes.append("vram_video")
    if not prof["catalog_id"] and prof["name"]:
        notes.append("unknown_gpu")
    if prof["vendor"] == "amd":
        notes.append("amd_rough")

    def est(ref_key: str, n: float, role: str, hist_kind: str | None = None, unit=None):
        """Sekunden, Quelle (history, estimate, rough = aus einem anderen Modell hochgerechnet, unknown), Läufe"""
        model = models.get(role)
        own, count = (_history(model["id"], hist_kind, unit) if model and hist_kind and unit else (None, 0))
        if own is not None:
            return own * n, "history", count
        f = _factor(role, model)
        if f is None or prof.get("cpu_mode"):  # auf dem Prozessor gilt keine Zeit der Referenzkarte
            return None, "unknown", 0
        base = REF[ref_key] * n / hardware.speed_for(prof, (model or {}).get("family") or "") * f
        if model and model.get("fits_vram") == "nein" and smaller:
            base *= 1.5  # passt nicht ganz in den Grafikspeicher, wird je Schritt nachgeladen (gpu.fits)
        return base, ("estimate" if f == 1.0 else "rough"), 0

    steps = []

    def add(key: str, s: float | None, src: str, n: int) -> None:
        steps.append({"key": key, "seconds": round(s) if s is not None else None, "source": src, "runs": n})

    if req.get("character"):
        key = "character_ref" if req.get("character_ref") else "character"
        add("character", *est(key, 2 * max(1, int(req["character"])), "image", "txt2img",
                              lambda p: (p.get("batch_size") or 1) / 2 if _mp(p) < 1.4 else None))
    if req.get("start_images"):
        add("start_images", *est("start_image", int(req["start_images"]), "image", "txt2img",
                                 lambda p: (p.get("batch_size") or 1) / 2 if _mp(p) > 1.8 else None))
    if req.get("voice_lines"):
        s, src, n = est("voice_line", int(req["voice_lines"]), "speech", "tts", lambda p: 1)
        if src in ("estimate", "rough"):
            s += REF["voice_load"] / sp
        add("voice", s, src, n)
    if req.get("music"):
        add("music", *est("music", 1, "music", "txt2audio", lambda p: 1))
    if clips:
        add("export", REF["export"] * sum(secs for secs, _ in clips), "estimate", 0)
    others = sum(x["seconds"] or 0 for x in steps)
    for x in ways:  # der ganze Film auf diesem Weg, Entwürfe samt ihrem fertigen Clip
        parts = [x["seconds"], *([x["final_seconds"]] if x["draft"] else [])]
        x["total_seconds"] = None if None in parts else round(others + sum(parts))
        for k in ("seconds", "final_seconds"):
            x[k] = round(x[k]) if x[k] is not None else None
    if clips and way:
        add("videos", way["seconds"], way["source"], way["runs"])
        if way["draft"]:
            add("finals", way["final_seconds"], way["final_source"], way["final_runs"])
    if any(x["seconds"] is None for x in steps):
        notes.append("time_unknown")
    return {"device": prof, "models": models, "options": opts,
            "best": {role: lst[0]["id"] if lst else None for role, lst in opts.items()},
            "width": w, "height": h, "ways": ways, "way": way["id"] if way else "best",
            "quality": way["quality"] if way else "dfr", "clip_quality": way["clip_quality"] if way else None,
            "refine": bool(way and way["refine"]), "steps": steps, "figures_held": held,
            "total_seconds": sum(x["seconds"] or 0 for x in steps), "notes": notes,
            "license_hidden": license_hidden("video", refs)}
