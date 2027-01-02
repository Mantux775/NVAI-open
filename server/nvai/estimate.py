"""Geschätzte Rechenzeit je Auftrag (seit 0.5.42; Konzept „NVAI im Fluss“, 26.11.2026: „Ehrliche Zeit: vorher die
Schätzung aus dem Hardware-Katalog, währenddessen Phase und Restzeit“).

Zuerst aus eigenen Läufen auf diesem Rechner (Median je Einheit wie im Assistenten, nur vergleichbare Läufe desselben
Modells), sonst aus den Referenzmessungen (`hardware.MODEL_REF`, RTX 5060 Ti 16 GB) geteilt durch die geschätzte
Geschwindigkeit der Karte. Getrennt davon, was nur vor dem Rechnen anfällt: GPU-Backend starten und Modell laden
(Oberflächentest 26.11.2026: 32 s Start, 38 s Laden für Qwen-Image-2512).

Quelle je Schätzung: `history` (gemessen bei dir), `estimate` (Referenzmessung), `rough` (aus einer anderen Einstellung
hochgerechnet), `unknown` (keine Zahl, etwa auf dem Prozessor).
"""

from __future__ import annotations

import math
import statistics
import threading
import time
from typing import Any

import httpx

from . import comfy, db, gpu, hardware, lanes, longcat, magi2, memo, preselect, registry, remote, tela
from .hardware import MODEL_REF, REF_VRAM_GB

BACKEND_START_S = 32.0   # ComfyUI-Start im Oberflächentest 26.11.2026
LOAD_GB_PER_S = 0.37     # Qwen-Image-2512 NVFP4 (14 GB) lud in 38 s
EXPAND_S = 15.0          # Prompt ausbauen, warm 13–16 s
# Foto restaurieren, je Variante in 2 MP und je Schritt: 2 Varianten 150 s, mit Einfärben und 2x Schärfen 200 bis 207 s
# (RTX 5060 Ti, dazu das Laden); Schärfen allein 4 bis 10 s
RESTORE_S = {"repair": 72.0, "colorize": 28.0, "sharpen": 8.0}
# Gesicht nachrechnen (face_fix.py), warm auf der RTX 5060 Ti: aus dem Foto Bild 54 s, Video 3 s 75 s; mit Ton
# (LTX-2.5, Mund neu gezeichnet seit 1.11.0) seit 1.16.0 mit Spark und den eigenen Kernen
FACE_PHOTO_IMAGE_S = 55.0
FACE_PHOTO_VIDEO_S = 45.0         # ein Gesicht malen; dazu je Bild verfolgen und einsetzen (0,35 s), und seit 1.12.4 kommen
FACE_PHOTO_FRAME_S = 0.7          # je nach Bewegung bis zu drei weitere Stellen zu je 43 s dazu (153 Bilder: 99 bis 268 s)
FACE_PASS_S = 90.0         # für 121 Bilder (31.12.2026; bis 1.15.0 146 s auf demselben Rechner)
# Im Video tauschen (video_edit.py, seit 1.8.7): FLUX 3 für das erste Bild, dann LTX-2.5 zweistufig mit Posen. Gerade durch
# 5 s in 1920 × 1088 (298 s, 31.12.2026; bis 1.15.0 387 s) und 3 s in 1280 × 704 (bis 1.15.0 180 s, umgerechnet); „Haltung ändern“ ohne Posen
# halb so lang
VIDEO_EDIT_FLUX_S, VIDEO_EDIT_FLUX_S_PER_MP = 20.0, 17.0
VIDEO_EDIT_LTX_S, VIDEO_EDIT_LTX_S_PER_MPF = 56.0, 0.53   # Laden und je Million Pixel mal Bilder des Clips
VIDEO_EDIT_PAIR_S, VIDEO_EDIT_PAIR_S_PER_MP2 = 15.0, 23.0  # FLUX mit zwei Vorlagen (Person und erste Haltung): 110 s bei 2 MP
VIDEO_EDIT_KEEP_S_PER_MPF = 0.17   # Aussehen: Bewegung vorab lesen, Bereich finden und einsetzen (1.12.4: 1080p +45 s, Hafen +12 s)
VIDEO_EDIT_TEXT_S = 10.0           # die Beschreibung passend umschreiben (1.12.4); bei „Bewegung übernehmen“ dazu Haltung und Person in Worten
OWN_KERNELS = 0.57        # so viel vom Aufschlag für LTX-2.5 ohne die eigenen Kerne (hardware.ltx_slower) trifft Gesicht und Tauschen: 146 statt 90 s
VOICE_LOAD_S = 30.0      # Sprecherstimme: Programm starten (3 bis 20 s) und Modell laden (11 bis 16 s), 1.1.2027
VOICE_BACK_S = 12.0      # das Programm läuft, das Modell muss wieder in die Karte
MESH_COLD_S = 120.0      # TripoSG: ~60 s warm, ~180 s kalt
JEVERATION_COLD_S = 30.0  # Jeveration laden und aufwärmen: 17-35 s (29.11.2026)
JEVERATION_BACK_S = 2.5   # aus dem Arbeitsspeicher zurück (oder schon auf der Karte)

# Bezugsgrößen der Referenzmessungen (Aufgabe aus MODEL_REF): Megapixel und Sekunden je Messung
_TASK: dict[str, dict[str, float]] = {
    "image_1024": {"mp": 1024 * 1024 / 1e6},
    "image_1mp": {"mp": 1.0},
    "image_512": {"mp": 512 * 512 / 1e6},
    "video_5s_1080": {"mp": 1920 * 1088 / 1e6, "secs": 5.0},
    "video_5s_560": {"mp": 1280 * 560 / 1e6, "secs": 5.0},
    "video_5s_720": {"mp": 1280 * 720 / 1e6, "secs": 5.0},
    "video_5s_768": {"mp": 1344 * 768 / 1e6, "secs": 124 / 24},   # MiniMax H3: 124 Bilder bei 24 fps
    "video_5s_480": {"mp": 864 * 480 / 1e6, "secs": 5.0},   # Kandinsky 6: beide Referenzen liefen in 864 × 480
    "video_2s_480": {"mp": 832 * 480 / 1e6, "secs": 2.0},   # Vulkan-Engine (hardware.VULKAN_REF), Bilder je Modell
    "sfx_6s": {"secs": 6.0},
    "music_60s": {"secs": 60.0},
    "line": {},
    "mesh": {},
    "upscale_5s": {"mp": 1024 * 576 / 1e6, "secs": 5.0},
}

# LTX-2.5 je Weg gegenüber Standard mit Text oder Startbild (notizen/laufzeiten.md): DFR 107 s mit Spark in 1080p (31.12.2026, bis
# 1.15.0 188 s auf demselben Rechner; ohne INT8-Attention 786 statt 251 s).
_DFR = 1.42
# Über 5 s in 1080p wächst die Zeit schneller als die Länge (1.1.2027, mit Spark): DFR 8 s 172 s, 12 s 276, 15 s 375, 20 s 547 statt
# linear 171, 256, 319 und 425 s, Standard 15 s 264 statt 241 s. Je fünf Sekunden mehr:
_REF_MP_FRAMES = 1920 * 1088 / 1e6 * 121
_LONGER = {"dfr": 0.23, "standard": 0.16}
# Endbild und Schleife: acht Schritte in voller Auflösung statt acht in halber und drei in voller. Mit Spark (seit 1.16.0 auch dort,
# 1.1.2027) Schleife 1080p 5 s in 113 s gegenüber 81 s im Standardweg; ohne Spark wie bisher gemessen (30.11.2026: 104 statt 76–86 s)
_ENDS = {True: 1.4, False: 1.69}
# LTX-2.5 mit Spark gegenüber dichter Attention (28.12.2026, RTX 5060 Ti, 1920 × 1088, 5 s, gleicher Seed): 217 statt 249 s, 192
# statt 206 s. SPARK_RUN hängt am Rechenweg solcher Läufe (jobs._note_engine)
_SPARK = (32.6, 0.95, 0.0032, 0.68)  # Gerade durch die Messpunkte: ab (Tausend Tokens), Anteil dort, je Tausend weniger, mindestens
PAIR_RUN = "-pair"  # MOSS-Image auf beiden Karten (seit 1.17.0, jobs._claim_pair)
SPARK_RUN = "-spark"
# Was von der Zeit bis 1.15.0 bleibt, je nachdem, was die Karte von den eigenen Kernen nutzt (hardware.ltx_way): normal und mit
# „Schnell dekodieren“ (31.12.2026, RTX 5060 Ti: DFR in 1080p 188 → 107 s, 720p 63 → 38 s; in W4A8 und INT8 rund 112 s)
_LTX_LEFT = {"-b": (0.58, 0.67), "-d": (0.62, 0.84)}
# 48 B/s: dritte Stufe mit doppelt so vielen Punkten, dazu das doppelte Dekodieren (1.1.2027). Gerade durch zwei Messpunkte, je nach Größe
# (1 = 1080p mit 121 Bildern): RTX 5060 Ti 1080p 5 s 269 statt 108 s, RTX 4060 720p 4 s 149 statt 72 s; mit dichter dritter Stufe 586 und 208 s
_TEMPORAL = {True: (1.85, 0.64), False: (1.95, 2.3)}
_LAYOUT = 1.4            # eine Stufe in voller Auflösung, nicht gemessen
# MiniMax H3 Ref2VA mit Vorlagenvideo (seit 1.8.5): dessen Bildzeichen kommen zur Sequenz dazu, die Zeit je Schritt
# wächst fast quadratisch. Gemessen 6.12.: 8 s in 1344 × 768, Vorlage halbe Größe, zwei Blätter: 1860 s statt
# 748 s geschätzt ohne Vorlage (110 statt 19 s je Schritt)
_MINIMAX_GUIDE = 2.49
# MiniMax H3 „Bestes Bild“ (seit 1.9.15, zwei Durchgänge mit tela, beide INT8): 5,17 s in 1920 × 1056 in 395 s; ein
# Durchgang wüchse aus 306 s in 1344 × 768 linear auf 601 s (gemessen sogar 752 s)
_REFINE = 0.657
# in ComfyUI 0.50 (seit 1.13.0) 386 s; ein Durchgang wüchse dort aus 259 s linear auf 509 s
_REFINE_COMFY = 0.758
# „Finalisieren“: nur der zweite Durchgang mit den vollen Stufen und die Lippen, je 5,17 s in 2,03 MP: mit tela 228 und 34 s,
# in ComfyUI 0.50 247 und 38 s
FINALIZE_S, FINALIZE_LIPS_S = 228.0, 34.0
_FINALIZE_COMFY = (247.0, 38.0)
_EXTEND = 1.15           # die letzte Sekunde läuft als Vorlage mit, nicht gemessen
# Entwurf und Final (seit 1.10.0, drafts.py), als Anteil am ganzen Clip auf direktem Weg: die erste Stufe samt Dekodieren im
# kleinen Format, und der Rest ab ihrem Latent
# gemessen: DFR 38 und 82 von 107 s (seit 1.16.0; davor 84 und 232 von 240 s, Standard 59 und 145 von 174 s)
# MiniMax „Bestes Bild“: mit tela 303 und 161 von 418 s, in ComfyUI 0.50 246 und 191 von 386 s
_DRAFT_PART = {"dfr": 0.31, "standard": 0.3, "refine": 0.72, "refine_comfy": 0.64}
_FROM_DRAFT = {"dfr": 0.77, "standard": 0.66, "refine": 0.39, "refine_comfy": 0.5}
# Passt der Clip nicht mehr in den Grafikspeicher (registry.ltx_mp_frames), weicht Windows in den Arbeitsspeicher aus: vor
# 1.10.0 brauchten 6 s in 1080p mit DFR rund 1200 s statt der linear geschätzten 394 s
_SPILL = 3.0

_models_cache: tuple[float, Any, dict[str, Any]] | None = None
_models_lock = threading.Lock()


def _models() -> dict[str, Any]:
    """Modellliste mit `fits_vram` und `recommended`, zehn Sekunden zwischengespeichert (die Oberfläche fragt oft)."""
    global _models_cache
    with _models_lock:
        if _models_cache and time.monotonic() - _models_cache[0] < 10.0 and _models_cache[1] == memo.where():
            return _models_cache[2]
    infos = {m.id: m for m in registry.list_models()}
    with _models_lock:
        _models_cache = (time.monotonic(), memo.where(), infos)
    return infos


def _mp(p: dict[str, Any]) -> float:
    if p.get("quality") == "refine" and p.get("width") and p.get("height"):
        # „Bestes Bild“ (MiniMax H3): die Angabe nennt nur das Seitenverhältnis, gerechnet werden rund 2 MP
        from . import tela
        w, h = tela.refine_sizes(p["width"], p["height"])[1]
        return w * h / 1e6
    return float(p.get("width") or 0) * float(p.get("height") or 0) / 1e6


def _from_inputs(p: dict[str, Any], entry: dict[str, Any] | None = None) -> None:
    """Länge und Format, die der Auftrag aus seinen Vorlagen nimmt (seit 1.9.16, wie jobs._txt2video): mit „Ton vorgeben“ so
    lang wie die Aufnahme, beim Verlängern im Format und mit der Bildrate des Videos. Bis 1.9.15 zeigte der Knopf die Zeit
    für die eingestellte Länge und das eingestellte Format, die der Server gar nicht nimmt."""
    if p.get("audio_asset_id"):
        a = db.get_asset(str(p["audio_asset_id"]))
        meta = (a.meta or {}) if a is not None else {}
        secs = next((float(meta[k]) for k in ("seconds", "duration_s", "duration")
                     if isinstance(meta.get(k), (int, float)) and meta[k] > 0), 0.0)
        if secs:
            from . import workflows
            fps = float(p.get("fps") or 24)
            if (entry or {}).get("family") == longcat.FAMILY:  # nur Sprache, kein Vorlauf, stückweise
                need = math.ceil(min(secs, longcat.MAX_FRAMES / longcat.FPS) * longcat.FPS)
                p["frames"] = max(longcat.MIN_FRAMES, need, int(p.get("frames") or 0) if p.get("audio_pad") else 0)
                return
            secs += 0.0 if p.get("audio_lead_included") else float(p.get("lead_in_s") or 0.0) + workflows.lip_delay_ms(p) / 1000
            need = workflows.ltx_frames_for_seconds(min(secs, workflows.LTX25_MAX_SECONDS), fps, at_least=True)
            p["frames"] = max(int(p.get("frames") or 0), need) if p.get("audio_pad") else need
    if p.get("extend_asset_id"):
        a = db.get_asset(str(p["extend_asset_id"]))
        meta = (a.meta or {}) if a is not None else {}
        w, h, fps = (float(meta.get(k) or 0) for k in ("width", "height", "fps"))
        if w and h:
            p["width"], p["height"] = preselect.clip_size(int(w), int(h), entry)
        if fps:
            p["fps"] = fps / 2 if fps > 30 else fps


def _clip_seconds(p: dict[str, Any]) -> float:
    frames = float(p.get("frames") or 0)
    fps = float(p.get("fps") or 24)
    return frames / fps if frames and fps else float(p.get("seconds") or 5.0)


def _own(p: dict[str, Any]) -> bool:
    """Mit den eigenen Rechenkernen? Ohne nur, wenn der Auftrag sie abwählt (own_kernels, seit 1.19.0)."""
    return p.get("own_kernels") is not False


def _spills(p: dict[str, Any], entry: dict[str, Any], prof: dict[str, Any]) -> bool:
    """Weicht dieser LTX-2.5-Clip auf der Karte in den Arbeitsspeicher aus (100 % Last bei einem Viertel der Leistung)?"""
    fits = registry.ltx_mp_frames(prof.get("vram_gb"), entry["id"], _own(p)) if entry.get("family") == "ltx25" and not p.get("draft") else None
    way = registry.ltx_limit("dfr" if p.get("quality") == "dfr" or p.get("guide_asset_id") else "", p.get("temporal_upscale"))
    return bool(fits) and _mp(p) * float(p.get("frames") or 0) > fits[way]


def comfy_way(entry: dict[str, Any], p: dict[str, Any]) -> str:
    """Rechenweg in ComfyUI. LTX-2.5 mit DFR oder Layout rechnet seit 1.10.0 in 1080p bis dreimal so schnell
    (comfy.share_ltx_times): Läufe davor zählen für die Schätzung nicht mehr (jobs._note_engine). MiniMax H3 ebenso seit
    ComfyUI 0.50: mit Spark und Schritt-Cache nur noch gut die halbe Zeit."""
    if entry.get("family") in hardware.MINIMAX_FAMILIES and registry.features_for(entry).get("step_cache") \
            and p.get("step_cache") is not False:
        from . import tela
        return "comfyui-3" if tela.comfy_current() else "comfyui"
    if entry.get("family") == longcat.FAMILY:  # Spark und Stücke nur so lang wie nötig (longcat.work)
        return "comfyui" + SPARK_RUN if _spark(p, entry) else "comfyui-2"
    way = "comfyui-2" if entry.get("family") == "ltx25" and _guided(p) else "comfyui"
    if _own(p):  # seit 1.16.0 mit eigenem Dekoder und eigenen Blöcken; abgewählt gilt der Weg davor
        way += hardware.ltx_way(entry["id"]) if entry.get("family") == "ltx25" else hardware.image_way(entry.get("id") or "", entry.get("family") or "")
    if lanes.pair.get():
        way += PAIR_RUN
    return way + SPARK_RUN if _spark(p, entry) else way


def remote_way(entry: dict[str, Any], p: dict[str, Any], card: dict[str, Any] | None = None) -> str | None:
    """Rechenweg auf dem gemieteten Server: seine Karte, Läufe mit Spark für sich."""
    way = remote.way(card)
    if way and _own(p):
        cap = (card or remote.card() or {}).get("compute_cap") or 0.0
        way += hardware.ltx_way(entry["id"], cap) if entry.get("family") == "ltx25" else hardware.image_way(entry["id"], entry.get("family") or "", cap)
    return way + SPARK_RUN if way and _spark(p, entry) else way


def _guided(p: dict[str, Any]) -> bool:
    return p.get("quality") == "dfr" or bool(p.get("guide_asset_id"))


def _spark_gain(p: dict[str, Any]) -> float:
    """Was Spark bei LTX-2.5 an Zeit übrig lässt, nach den Tokens der zweiten Stufe: Dichte Attention wächst mit deren Quadrat,
    deshalb spart es bei langen Clips mehr. Ein Entwurf endet vor der Stufe, in der es wirkt."""
    if p.get("draft"):
        return 1.0
    ab, dort, je, unten = _SPARK
    tokens = _mp(p) * 1000 / 1024 * ((float(p.get("frames") or 121) - 1) / 8 + 1) * (1.56 if _guided(p) else 1.0)
    return 1.0 if tokens < 12.3 else min(1.0, max(unten, dort - je * (tokens - ab)))


def _alike(entry: dict[str, Any], p: dict[str, Any], way: str | None) -> dict[str | None, float]:
    """Rechenwege, deren Läufe für diesen Auftrag zählen, je mit dem Faktor darauf. LTX-2.5 mit und ohne Spark liegt nur
    ein paar Prozent auseinander: So bleiben die eigenen Läufe brauchbar, statt dass die Schätzung nach dem Update auf die
    Referenzkarte zurückfällt."""
    out: dict[str | None, float] = {way: 1.0}
    if entry.get("workflow") == "moss_image" and way:  # allein oder auf beiden Karten gerechnet (seit 1.17.0)
        from . import jobs
        alone = way.removesuffix(PAIR_RUN)
        out.update({alone: jobs.PAIR_LEFT} if way != alone else {alone + PAIR_RUN: 1 / jobs.PAIR_LEFT})
    if way and (entry.get("family") or "") in hardware.IMAGE_LEFT and way[-2:] in ("-b", "-d"):  # Bilder bis 1.15.0, noch ohne die eigenen Blöcke
        out[way[:-2]] = hardware.image_left(way, entry["family"], True)
    elif way and (entry.get("family") or "") in hardware.IMAGE_LEFT and not _own(p):  # abgewählt: Läufe mit den eigenen Blöcken zählen, umgerechnet
        out.update({way + own: 1 / hardware.image_left(way + own, entry["family"], True) for own in ("-b", "-d")})
    if entry.get("family") == "ltx25" and way and way != "tela":
        spark, now = way.endswith(SPARK_RUN), way.removesuffix(SPARK_RUN)
        names = {now: 1.0}
        for own, (left, left_fast) in _LTX_LEFT.items():
            if now.endswith(own):  # Läufe bis 1.15.0 und solche, die die eigenen Kerne abwählen
                names[now.removesuffix(own)] = left_fast if p.get("fast_decode") else left
            elif not _own(p):
                names[now + own] = 1 / (left_fast if p.get("fast_decode") else left)
        for name, left in names.items():
            out[name + SPARK_RUN] = left * (1.0 if spark else 1 / _spark_gain(p))
            out[name] = left * (_spark_gain(p) if spark else 1.0)
    return out


def _video_factor(p: dict[str, Any], entry: dict[str, Any] | None = None) -> tuple[float, bool]:
    """Faktor des Wegs gegenüber Standard und ob er nur grob geschätzt ist."""
    f, rough = 1.0, False
    way = p.get("quality") if p.get("quality") in ("dfr", "refine") else "standard"
    if (p.get("quality") or "standard") == "dfr":
        f *= _DFR
    if entry is not None and entry.get("family") == "ltx25" and not p.get("draft"):
        f *= 1.0 + _LONGER["dfr" if _guided(p) else "standard"] * max(0.0, _mp(p) * float(p.get("frames") or 0) / _REF_MP_FRAMES - 1.0)
    if p.get("quality") == "refine":
        from . import tela
        if entry is None or tela.handles(entry, "video", p):
            f *= _REFINE
        else:
            f, way = f * _REFINE_COMFY, "refine_comfy"
    if p.get("end_image_asset_id") or p.get("loop"):
        f *= _ENDS[_spark(p, entry)]
    if p.get("temporal_upscale"):
        base, more = _TEMPORAL[_spark(p, entry)]
        f *= base + more * min(2.0, _mp(p) * float(p.get("frames") or 0) / _REF_MP_FRAMES)
    if p.get("fast_decode"):
        # Faltungs-VAE statt Diffusions-Decoder (seit 1.7.0), seit 1.16.0 ohne Kacheln: 5 s in 1080p 20 statt 72 s, in 720p 8 statt
        # 29 s. Am ganzen Auftrag gemessen (31.12.2026): 720p Standard 56 statt 76 s (0,74), 1080p DFR samt Laden 187 statt 237 s,
        # in einer Reihe rund 152 statt 204 s (0,75); 1080p Standard aus den Dekodierzeiten rund 0,67. Auf einer Radeon bleibt es bei
        # Kacheln (gemessen 5.12.2026: 0,85 und 0,72, DFR 0,9 und 0,87)
        mp = min(1.0, max(0.0, (_mp(p) - 0.9) / 1.2))  # 0 bei 720p, 1 bei 1080p
        dfr = (p.get("quality") or "standard") == "dfr"
        if entry is not None and _own(p) and hardware.ltx_way(entry["id"]):
            f *= 0.95  # der eigene Dekoder (seit 1.16.0) braucht kaum länger: 1080p 23 statt 20 s, 720p 10 statt 8 s
        elif (gpu.detect() or {}).get("vendor") == "amd":
            f *= (0.9 - 0.03 * mp) if dfr else (0.85 - 0.13 * mp)
        else:
            f *= (0.8 - 0.05 * mp) if dfr else (0.74 - 0.07 * mp)
    if p.get("guide_asset_id"):
        f, rough = f * _LAYOUT, True
    if p.get("extend_asset_id"):
        f, rough = f * _EXTEND, True
    if p.get("draft"):
        f *= _DRAFT_PART[way]
    elif p.get("draft_asset_id"):
        f *= _FROM_DRAFT[way]
    return f, rough


# Referenzen als Bild-Token (13.12.2026): Bei diesen Familien rechnen die Vorlagen in derselben Folge wie das Bild mit,
# die Zeit wächst mit der Gesamtfläche und über die Attention fast quadratisch. Gemessen mit FLUX 3 auf der
# Referenzkarte (bekannter Prompt): 1 MP ohne Referenz 14 s, 1440² 26 s, 1920 × 1088 mit drei Referenzen zu 0,5 MP
# 49 s, zu 1 MP 86 s; das trifft t ≈ 7,6 + 4,1·T + 2,3·T² (T = Bild plus Referenzen in MP). Vorher pauschal +50 %:
# Ein Hauptbild mit fünf Referenzen und zwei Kandidaten schätzte eine RX 9060 XT auf rund 5 min, die Zeitgrenze
# (das Dreifache) brach es nach 20 min ab.
_REF_TOKEN_FAMILIES = {"flux3", "flux3_gguf", "flux2_klein", "qwenimage21", "qwenimageedit", "minimax_h3_image",
                       "hidream_o1", "boogu"}


def _area_step(mp: float) -> float:
    return 4.1 * mp + 2.3 * mp * mp


def _area_time(mp: float) -> float:
    return 7.6 + _area_step(mp)


# FLUX 3 auf der Referenzkarte, neuer Prompt: fester Teil (Prompt ausbauen, einlesen, dekodieren) je Auftrag, dazu je Bild
# die Zeit nach der Fläche; mit 1 MP ohne Referenz zusammen die 30 s aus MODEL_REF. An rund 700 Läufen geprüft (seit 1.9.16):
# Vorher wuchs alles mit Fläche, Zahl und Referenzen zugleich, zwei Bilder in 1920 × 1088 mit einer Referenz standen mit
# 179 statt 78 s da.
_FLUX3_FIXED_S = 23.2
_FLUX3_STEPS = 16


def _passes(p: dict[str, Any], entry: dict[str, Any] | None) -> tuple[float, float]:
    """Rechendurchgänge des Auftrags und der Vorgabe des Modells: Schritte, mit cfg über 1 doppelt."""
    from . import workflows
    known = str((entry or {}).get("workflow") or "") in workflows.DEFAULTS
    d = workflows.defaults_for_entry(entry) if entry and known else {}
    steps, cfg = float(d.get("steps") or 0), float(d.get("cfg") or 1.0)
    own = float(p.get("steps") or 0) or steps
    try:
        own_cfg = float(p["cfg"]) if p.get("cfg") is not None else cfg
    except (TypeError, ValueError):
        own_cfg = cfg
    return own * (2 if own_cfg > 1 else 1), steps * (2 if cfg > 1 else 1)


def _refs(p: dict[str, Any], entry: dict[str, Any] | None) -> list[str]:
    """Referenzbilder, die das Modell bekommt: Modelle mit Referenzen nehmen das Ausgangsbild als erste (jobs._txt2img)."""
    refs = [a for a in (p.get("reference_asset_ids") or []) if a]
    feats = (entry or {}).get("features") or {}
    src = p.get("image_asset_id")
    if src and src not in refs and feats.get("references") and feats.get("reference_kind") != "style":
        refs = [src, *refs]
    return refs


def _image_work(p: dict[str, Any], entry: dict[str, Any] | None, mp0: float = 1.0, measured: bool = False) -> float:
    """Aufwand eines Bildauftrags, gemessen an einem Bild mit mp0 Megapixeln in der Vorgabe des Modells (= 1). measured: Die Bezugszeit stammt
    von dieser Karte (hardware.DEVICE_REF) und enthält die eigenen Blöcke schon."""
    n = max(1, int(p.get("batch_size") or 1))
    mp = _mp(p) or mp0
    own, default = _passes(p, entry)
    family = (entry or {}).get("family") or ""
    # eigene Blöcke (seit 1.16.0); auf einem gemieteten Server gilt seine Karte
    way = hardware.image_way(entry["id"], family, (remote.card() or {}).get("compute_cap") or 0.0 if remote.active() else None) if entry else ""
    left = hardware.image_left(way, family)
    left = (1.0 if _own(p) else 1.0 / left) if measured else (left if _own(p) else 1.0)
    if (entry or {}).get("family") == "flux3":
        rounds = 2 if any(p.get("outpaint") or []) else 1
        per = _area_step(mp + len(_refs(p, entry)) * _ref_mp(p, entry)) * rounds * (own or _FLUX3_STEPS) / _FLUX3_STEPS * left
        return (_FLUX3_FIXED_S + n * per) / (_FLUX3_FIXED_S + _area_step(mp0))
    # Ein Zehntel hängt weder an der Zahl noch an den Schritten (Text, dekodieren): Qwen-Image mit Turbo-LoRA 23 statt 98 s
    ratio = own / default if own and default else 1.0
    return mp / mp0 * _image_factor(p, entry) * (0.1 + 0.9 * n * ratio) * left


def _ref_mp(p: dict[str, Any], entry: dict[str, Any] | None) -> float:
    """Fläche je Referenz wie in jobs._txt2img: eigene Angabe, sonst die Vorwahl des Modells (nicht beim Bearbeiten,
    Füllen und Erweitern), sonst 1 MP."""
    try:
        if p.get("reference_megapixels"):
            return float(p["reference_megapixels"])
    except (TypeError, ValueError):
        pass
    rec = (((entry or {}).get("features") or {}).get("recommended") or {}).get("reference_megapixels")
    if rec and not p.get("image_asset_id") and not p.get("mask_asset_id") and not any(p.get("outpaint") or []):
        return float(rec)
    return 1.0


def _image_factor(p: dict[str, Any], entry: dict[str, Any] | None = None) -> float:
    f = 1.0
    if p.get("hires"):
        f *= 1.5          # ~50 % mehr Zeit (CLAUDE.md, Schalter)
    refs = _refs(p, entry)
    if refs:
        if (entry or {}).get("family") in _REF_TOKEN_FAMILIES:
            main = _mp(p) or 1.0
            f *= max(1.5, _area_time(main + len(refs) * _ref_mp(p, entry)) / _area_time(main))
        else:
            f *= 1.5      # andere Wege (Stil-Referenzen): FLUX 3 mit einer Referenz ~45 s statt ~30 s
    if p.get("outpaint") and any(p.get("outpaint") or []):
        f *= 2.0          # zwei Durchgänge mit Ausrichten
    if p.get("controlnet_image_asset_id"):
        f *= 1.4          # fünf zusätzliche Blöcke je Schritt: 120 bis 126 s statt 87 s (Qwen-Image-2512, RTX 5060 Ti)
    return f


def _spark(p: dict[str, Any], entry: dict[str, Any] | None) -> bool:
    """Rechnet dieser Auftrag (LTX-2.5, LongCat) mit Spark? Ohne Angabe gilt die Vorwahl (jobs._apply_recommended), und nur, wo die
    Karte und ComfyUI es können (registry.features_for)."""
    if not entry or entry.get("family") not in ("ltx25", longcat.FAMILY):
        return False
    feats = registry.features_for(entry)
    wanted = p.get("sparse_attention")
    if wanted is None and p.get("recommended") is not False:
        wanted = (feats.get("recommended") or {}).get("sparse_attention")
    return wanted == "spark-attn" and wanted in (feats.get("sparse_attention") or [])


def _units(kind: str, p: dict[str, Any], entry: dict[str, Any] | None = None) -> float | None:
    """Wie viele Einheiten ein Auftrag umfasst: Bilder × MP, Clip-Sekunden × MP × Weg, Ton-Sekunden, Sätze."""
    if kind == "txt2img":
        return _image_work(p, entry)
    if kind == "txt2video":
        mp = _mp(p) or 0.9
        if p.get("model_id") == longcat.MODEL:  # nicht linear: in Sekunden der Referenz
            size = _TASK["video_5s_720"]
            return longcat.work(p.get("frames") or 121, mp / size["mp"], _spark(p, entry or registry.get_entry(longcat.MODEL))) * size["secs"] * size["mp"]
        if p.get("model_id") == magi2.MODEL:
            return magi2.work(p.get("frames") or magi2.DEFAULT_FRAMES, p.get("width"), p.get("height"))
        return _clip_seconds(p) * mp * _video_factor(p, entry)[0]
    if kind == "txt2audio":
        return float(p.get("seconds") or 10.0)
    if kind == "tts":
        # Chatterbox (seit 1.9.8) rechnet mehrere Takes in einem Auftrag, rund 5 s je Take; mit einer Aufnahme sind es
        # ohne Angabe drei (jobs._tts_chatterbox)
        takes = p.get("takes") or (3 if p.get("voice_asset_id") and str(p.get("model_id") or "").startswith(
            "chatterbox") else 1)
        return float(takes)
    if kind == "restore":
        return float(max(1, int(p.get("batch_size") or 1)))      # jede Variante ist ein eigener Durchgang
    if kind in ("img23d", "video_upscale", "expand_prompt"):
        return 1.0
    return None


def _signature(kind: str, p: dict[str, Any], entry: dict[str, Any] | None = None) -> tuple[Any, ...]:
    """Läufe gelten nur mit derselben Signatur als vergleichbar (Weg, Schalter)."""
    # Schritte und LoRAs gehören dazu: Eine Turbo-LoRA mit 4 statt 50 Schritten (Qwen-Image) drückte die Schätzung an
    # der Installation auf ein Drittel (63 statt ~200 s, 26.11.2026)
    if kind == "txt2video":
        return ((p.get("quality") or "standard"), bool(p.get("end_image_asset_id") or p.get("loop")),
                bool(p.get("guide_asset_id")), bool(p.get("extend_asset_id")), bool(p.get("temporal_upscale")),
                int(p.get("steps") or 0), bool(p.get("loras")), bool(p.get("fast_decode")),
                "draft" if p.get("draft") else "final" if p.get("draft_asset_id") else "")
    if kind == "txt2img":
        return (bool(p.get("hires")), bool(_refs(p, entry)), bool(p.get("mask_asset_id")),
                bool(p.get("outpaint") and any(p.get("outpaint") or [])), _passes(p, entry)[0],
                bool(p.get("loras")), bool(p.get("controlnet_image_asset_id")))
    if kind == "restore":
        return (bool(p.get("colorize")), bool(p.get("sharpen")), bool(p.get("repair", True)))
    return ()


def _history(kind: str, model_id: str, p: dict[str, Any]) -> tuple[float | None, int]:
    """Median Sekunden je Einheit aus den letzten vergleichbaren Läufen (mindestens zwei)."""
    entry = registry.get_entry(model_id) if kind == "txt2img" else None
    sig = _signature(kind, p, entry)
    mp = _mp(p)
    secs = _clip_seconds(p) if kind == "txt2video" else 0.0
    # MiniMax rechnet seit 1.9.11 wahlweise mit tela: nur Läufe desselben Rechenwegs zählen (jobs._run_tela merkt
    # run_engine; ältere Läufe ohne die Angabe waren ComfyUI)
    from . import tela
    model = registry.get_entry(model_id) or {}
    engine_now = remote_way(model, p) if model and registry.runs_remote(model) else "tela" if model and tela.handles(
        model, "image" if kind == "txt2img" else "video", p) else comfy_way(model, p)
    alike = _alike(model, p, engine_now)
    samples: list[float] = []
    for _k, params, started, finished in db.recent_done_jobs(kind, 300):
        if (params.get("model_id") or "") != model_id or not started or not finished:
            continue
        ran = params.get("run_engine") or "comfyui"
        if ran not in alike:
            continue
        if _signature(kind, params, entry) != sig:
            continue
        if bool(params.get("second_card")) != lanes.second.get() or params.get("decode_card"):
            continue  # ganz oder zum Teil auf der anderen Karte gerechnet (zweite Spur, seit 1.16.0)
        if mp and _mp(params) and not 0.5 <= _mp(params) / mp <= 2.0:
            continue  # zu andere Größe: die Zeit wächst nicht ganz linear
        if secs and not 0.5 <= _clip_seconds(params) / secs <= 2.0:
            # zu andere Länge: Laden, Text und Speichern wiegen bei kurzen Clips schwer. Aus Testclips von 1 bis 2 s
            # wurden für 5 s in 1280 × 704 so 175 s statt der gemessenen 76 s.
            continue
        n = _units(kind, params, entry)
        if n:
            samples.append((finished - started) * alike[ran] / n)
        if len(samples) >= 12:
            break
    return (statistics.median(samples), len(samples)) if len(samples) >= 2 else (None, len(samples))


def _vulkan(kind: str, entry: dict[str, Any], p: dict[str, Any], prof: dict[str, Any]) -> float | None:
    """Rechnet der Auftrag über die Vulkan-Engine (Karten ohne CUDA/ROCm, GGUF auf Radeons mit ROCm und 8 GB): Sekunden
    aus der Klassenmessung mal Leistungsfaktor der Karte (hardware.VULKAN_REF, seit 1.5.0), sonst None."""
    from . import sdcpp
    model_kind = {"txt2img": "image", "txt2video": "video"}.get(kind)
    if not model_kind or not entry.get("id"):
        return None
    if not prof.get("cpu_mode") and not (entry.get("engine") == "sdcpp" and sdcpp.gguf_card()):
        return None
    if not sdcpp.handles(entry, model_kind, p):
        return None
    ref = hardware.vulkan_reference(entry["id"], entry.get("family") or "", prof.get("name") or "")
    if ref is None:
        return None
    seconds, info = ref
    size = _TASK.get(info["task"], {})
    scale = (_mp(p) or size.get("mp", 1.0)) / size.get("mp", 1.0)
    if kind == "txt2img":
        return seconds * max(1, int(p.get("batch_size") or 1)) * scale * _image_factor(p, entry)
    frames = float(p.get("frames") or info.get("frames") or 33)
    fixed = float(info.get("fixed") or 0.0)  # Anteil, der nicht mit Format und Länge wächst: laden, Prompt, Ton, speichern
    return seconds * (fixed + (1 - fixed) * frames / float(info.get("frames") or 33) * scale)


def _reference(kind: str, entry: dict[str, Any], info: Any, p: dict[str, Any], prof: dict[str, Any]
               ) -> tuple[float | None, str]:
    """Sekunden aus der Referenzmessung, auf diese Karte umgerechnet."""
    vk = _vulkan(kind, entry, p, prof)
    if vk is not None:
        return vk, "rough"
    if prof.get("cpu_mode"):
        return None, "unknown"  # auf dem Prozessor gilt keine Zeit der Referenzkarte
    sp = prof.get("speed")
    source = "estimate" if sp and not prof.get("assumed") else "rough"
    sp = hardware.speed_for(prof, entry.get("family") or "")
    if kind == "expand_prompt":
        dev = hardware.device_ref("expand_prompt", "", prof.get("catalog_id"), prof.get("vram_gb"))
        return (dev[0], "estimate") if dev else (EXPAND_S / sp, source)
    if kind == "character_sheet":
        from . import character_sheet
        return character_sheet.estimate_seconds(p) / sp, source
    if kind == "restore":
        steps = {"repair": p.get("repair", True), "colorize": p.get("colorize"), "sharpen": p.get("sharpen")}
        each = sum(s for step, s in RESTORE_S.items() if steps[step])
        return each * (_units(kind, p) or 1.0) / sp, source
    ref = MODEL_REF.get(entry["id"]) or MODEL_REF.get(entry.get("family") or "")
    if not ref:
        return None, "unknown"
    # Auf diesem Kartenmodell gemessen (seit 1.8.3, hardware.DEVICE_REF): gilt statt Referenz durch Geschwindigkeit;
    # Format und Länge rechnet der Teil darunter von der Messung aus um (etwa LTX-2.5 aus 720p, die Referenz ist 1080p)
    dev = hardware.device_ref(entry["id"], entry.get("family") or "", prof.get("catalog_id"), prof.get("vram_gb"))
    if dev:
        ref, sp, source = dev, 1.0, "estimate"
    seconds, task = ref
    size = _TASK.get(task, {})
    if kind == "txt2img":
        seconds *= _image_work(p, entry, size.get("mp", 1.0), bool(dev))
        if lanes.pair.get():
            from . import jobs
            seconds *= jobs.PAIR_LEFT
    elif kind == "txt2video":
        scale = (_mp(p) or size.get("mp", 1.0)) / size.get("mp", 1.0)
        f, rough = _video_factor(p, entry)
        seconds *= (longcat.work(p.get("frames") or 121, scale, _spark(p, entry)) if entry.get("family") == longcat.FAMILY
                    else magi2.work(p.get("frames") or magi2.DEFAULT_FRAMES, p.get("width"), p.get("height"))
                    / magi2.REF_S if entry.get("family") == magi2.FAMILY
                    else _clip_seconds(p) / size.get("secs", 5.0) * scale) * f
        rough = rough or (entry.get("family") in hardware.ROUGH_REF and not dev)
        if (entry.get("family") or "") in hardware.MINIMAX_FAMILIES:
            # MiniMax H3: Schritte (Turbo-LoRA) und Beschleuniger, wie der Auftrag auf dieser Karte liefe
            factor = hardware.minimax_factor(entry, p)
            seconds *= factor
            if p.get("guide_asset_id"):
                seconds *= _MINIMAX_GUIDE / _LAYOUT  # gemessener Faktor statt des LTX-Layouts (_video_factor)
            if not hardware.int8_attention_here():
                source = "rough"  # ohne die Beschleuniger nur aus einer anderen Größe hochgerechnet
        else:
            if not dev or hardware.int8_attention_here():  # sonst steckt der Aufschlag schon in der Messung auf dieser Karte
                seconds *= hardware.no_int8_factor(entry["id"], entry.get("family") or "", p.get("int8_attention"))
            if entry.get("family") == "ltx25":
                slower = hardware.ltx_slower(entry["id"], _guided(p), _own(p))
                seconds *= (_spark_gain(p) if _spark(p, entry) else 1.0) * (slower / hardware.ltx_slower(entry["id"], _guided(p)) if dev else slower)
            if _spills(p, entry, prof):
                seconds, rough = seconds * _SPILL, True
        if rough:
            source = "rough"
    elif kind == "txt2audio":
        seconds *= float(p.get("seconds") or 10.0) / size.get("secs", 10.0)
    elif kind == "video_upscale":
        seconds *= 1.0  # Eingang unbekannt: die Referenz (5 s, 1024 × 576)
        source = "rough"
    if (info is not None and not dev and getattr(info, "fits_vram", "") == "nein" and (prof.get("vram_gb") or 99) < REF_VRAM_GB - 0.5
            and not (kind == "txt2video" and (entry.get("family") or "") in hardware.MINIMAX_FAMILIES
                     and tela.handles(entry, "video", p))):
        seconds *= 1.5  # passt nicht ganz in den Grafikspeicher, wird je Schritt nachgeladen (hardware.estimates)
    return seconds / sp, source


def _jeveration_where() -> str | None:
    """Wo Jeveration gerade liegt: "gpu", "ram" oder None (nicht geladen). Fragt /health des Workers; läuft im Thread
    (estimate.many, studio.estimate_scenes), deshalb synchron mit kurzer Frist."""
    from . import mesh_workers
    try:
        r = httpx.get(f"{mesh_workers.JEVERATION.url}/health", timeout=0.5)
        return r.json().get("where") if r.status_code == 200 else None
    except (httpx.HTTPError, OSError, ValueError):
        return None


def _cold(kind: str, entry: dict[str, Any] | None, comfy_up: bool) -> dict[str, float]:
    """Was vor dem Rechnen noch anfällt: GPU-Backend starten, Modell laden (nur grob)."""
    out: dict[str, float] = {}
    if kind == "txt2img" and entry is not None and entry.get("family") == "jeveration":
        # eigener Worker statt ComfyUI: kalt 17-35 s laden und aufwärmen, aus dem Arbeitsspeicher rund 2,5 s
        from . import mesh_workers
        proc = mesh_workers.JEVERATION._proc
        where = _jeveration_where() if proc is not None and proc.poll() is None else None
        out["load"] = 0.0 if where == "gpu" else JEVERATION_BACK_S if where == "ram" else JEVERATION_COLD_S
    elif kind in ("txt2img", "txt2video", "txt2audio", "restore", "video_upscale", "expand_prompt"):
        if not comfy_up:
            out["start"] = BACKEND_START_S
        if entry is not None and comfy.loaded_model() != entry.get("name"):
            size = float(entry.get("vram_gb") or entry.get("size_gb") or 0)
            if size:
                out["load"] = round(min(150.0, max(10.0, size / LOAD_GB_PER_S)), 1)
    elif kind == "tts":
        from . import mesh_workers
        w = mesh_workers.BY_WORKFLOW.get((entry or {}).get("workflow") or "")
        out["load"] = VOICE_LOAD_S if w is None or not w.alive() or w.elsewhere() else 0.0 if w.holds else VOICE_BACK_S
    elif kind == "img23d":
        out["load"] = MESH_COLD_S
    return {k: v for k, v in out.items() if v}


# Sprechendes Foto (seit 1.8.0), gemessen auf der RTX 5060 Ti über Vulkan, Foto 1920 × 1088, samt Laden: 7,8 s Sprache
# „Genau“ 42 s, „Schnell“ 17 s (5,0 bzw. 2,0 s je Sekunde Sprache und 3 s Laden); MP4 und verlustfreie Kopie rund 1,2 s
# je Sekunde. Ohne Aufnahme kommt die Sprecherstimme dazu; ihre Länge aus dem Text (rund 14 Zeichen je Sekunde).
TALK_PER_S = {"full": 5.0, "fast": 2.0}
TALK_ENCODE_PER_S, TALK_LOAD_S, SPEECH_CHARS_PER_S = 1.2, 3.0, 14.0


def _talking_photo(p: dict[str, Any], comfy_up: bool, prof: dict[str, Any]) -> dict[str, Any]:
    speech_s: float | None = None
    extra = 0.0
    cold: dict[str, Any] = {}
    if p.get("audio_asset_id"):
        a = db.get_asset(str(p["audio_asset_id"]))
        meta = (a.meta or {}) if a is not None else {}
        for key in ("seconds", "duration_s", "duration"):
            if isinstance(meta.get(key), (int, float)) and meta[key] > 0:
                speech_s = float(meta[key])
                break
    elif str(p.get("text") or "").strip() or p.get("text_chars"):
        # Die Oberfläche schickt statt des Textes seine Länge (text_chars, gerundet), damit nicht jeder Tastendruck fragt
        # text_chars höchstens so lang wie ein erlaubter Text (seit 1.8.1; die Oberfläche schickt nur die Länge)
        chars = len(str(p.get("text") or "").strip()) or min(max(int(p.get("text_chars") or 0), 0), 1500)
        speech_s = chars / SPEECH_CHARS_PER_S
        tts = one("tts", {k: p.get(k) for k in ("voice", "voice_asset_id", "voice_text", "language")}
                  | {"text": p.get("text") or "x" * chars, "model_id": p.get("speech_model_id")}, comfy_up, prof)
        extra = float(tts.get("seconds") or 0.0)
        cold = dict(tts.get("cold") or {})  # Start der Sprecherstimme (seit 1.8.1 mitgezählt)
    if speech_s is None:
        return {"seconds": None, "source": "unknown", "runs": 0, "cold": {}, "model_id": p.get("model_id")}
    speech_s = min(speech_s, 30.0)
    per = TALK_PER_S["fast" if p.get("quality") == "fast" else "full"]
    secs = TALK_LOAD_S + (per + TALK_ENCODE_PER_S) * speech_s
    speed = prof.get("speed")
    source = "estimate"
    if prof.get("cpu_mode"):  # TalkingHead rechnet auf jeder Karte über Vulkan (audio.cpp)
        secs *= hardware.vulkan_factor(prof.get("name") or "")
    elif speed:
        secs /= float(speed)
    # Seit 1.8.1 über die Katalog-ID: Der Name von nvidia-smi („… RTX 5060 Ti“) traf REFERENCE_NAME nie
    if prof.get("catalog_id") != hardware.REFERENCE_ID:
        source = "rough"  # nur auf der Referenzkarte gemessen; Vulkan-Tempo anderer Karten weicht stärker ab
    return {"seconds": round(secs + extra, 1), "source": source, "runs": 0, "cold": cold,
            "model_id": p.get("model_id")}


def _singing(p: dict[str, Any], prof: dict[str, Any]) -> dict[str, Any]:
    """Gesang mit deiner Stimme (seit 1.11.0): Schritte aus singing.left (Zwischenstände zählen nicht noch einmal); song_s
    nennt die Oberfläche, sonst die Datei."""
    from . import singing
    asset = db.get_asset(str(p.get("song_asset_id") or "")) if p.get("song_asset_id") else None
    whole = float(p.get("song_s") or 0) or (singing.song_seconds(asset) if asset is not None else None)
    if not whole:
        return {"seconds": None, "source": "unknown", "runs": 0, "cold": {}, "model_id": p.get("model_id") or singing.MODEL_ID}
    length = max(1.0, min(whole, float(p.get("end_s") or whole)) - float(p.get("start_s") or 0.0))
    parts = singing.left(p, min(length, singing.MAX_SECONDS))
    speed = prof.get("speed")
    if prof.get("cpu_mode"):
        for k in ("separate", "passes"):
            parts[k] *= hardware.vulkan_factor(prof.get("name") or "")
    elif speed:
        parts = {k: v / float(speed) if k in ("separate", "passes") else v for k, v in parts.items()}
    return {"seconds": round(singing.START_S + sum(parts.values()), 1), "runs": 0, "cold": {}, "model_id": p.get("model_id") or singing.MODEL_ID,
            "source": "estimate" if prof.get("catalog_id") == hardware.REFERENCE_ID else "rough"}


def _own_kernels(src: Any) -> float:
    """Aufschlag für Gesicht und Tauschen, wenn diese Karte die eigenen Kerne für LTX-2.5 nicht oder nur zum Teil nutzt."""
    from . import face_fix
    try:
        entry = face_fix._ltx_entry(src)
    except (RuntimeError, AttributeError):
        return 1.0
    return 1.0 + OWN_KERNELS * (hardware.ltx_slower(entry["id"], True) - 1.0)


def _face_fix(p: dict[str, Any], comfy_up: bool, prof: dict[str, Any]) -> dict[str, Any]:
    """Gesicht nachrechnen: Messwerte je Weg, auf die Karte umgerechnet; mit Ton nach der Länge des Clips. Immer grob."""
    asset = db.get_asset(str(p.get("asset_id") or "")) if p.get("asset_id") else None
    if p.get("method") == "video":
        meta = (asset.meta or {}) if asset is not None else {}
        frames = int(meta.get("frames") or 0) or round(float(meta.get("duration_s") or 5.0) * float(meta.get("fps") or 24))
        secs = FACE_PASS_S * max(33, frames) / 121 * _own_kernels(asset)
    else:
        secs = FACE_PHOTO_IMAGE_S
        if asset is not None and asset.kind == "video":
            meta = asset.meta or {}
            frames = int(meta.get("frames") or 0) or round(float(meta.get("duration_s") or 5.0) * float(meta.get("fps") or 24))
            secs = FACE_PHOTO_VIDEO_S + FACE_PHOTO_FRAME_S * frames
    speed = prof.get("speed")
    cold = {} if comfy_up else {"start": BACKEND_START_S}
    return {"seconds": round(secs / float(speed or 1.0), 1), "source": "rough", "runs": 0, "cold": cold,
            "model_id": None}


def _video_edit(p: dict[str, Any], comfy_up: bool, prof: dict[str, Any]) -> dict[str, Any]:
    """Im Video tauschen: FLUX 3 plus LTX-2.5 nach Fläche und Länge des Videos (aus seinen Metadaten), grob."""
    asset = db.get_asset(str(p.get("asset_id") or "")) if p.get("asset_id") else None
    meta = (asset.meta or {}) if asset is not None else {}
    w, h = int(meta.get("width") or 1280), int(meta.get("height") or 720)
    frames = int(meta.get("frames") or 0) or round(float(meta.get("duration_s") or 5.0) * float(meta.get("fps") or 24))
    mode = str(p.get("mode") or "restyle")
    from . import clip_info, video_edit
    if asset is not None:  # vom Vorlauf fällt weg, was nicht mehr hineinpasst
        frames -= video_edit.plan(w, h, frames, float(meta.get("fps") or 24), clip_info.lead_in(asset), mode)[2]
    mp, mpf = min(2.0, w * h / 1e6), w * h * frames / 1e6
    ltx = (VIDEO_EDIT_LTX_S + VIDEO_EDIT_LTX_S_PER_MPF * mpf) * _own_kernels(asset)
    if mode == "motion":
        secs = ltx + 2 * VIDEO_EDIT_TEXT_S + (0.0 if p.get("match_pose") is False else
                                              VIDEO_EDIT_TEXT_S + VIDEO_EDIT_PAIR_S + VIDEO_EDIT_PAIR_S_PER_MP2 * mp ** 2)
    else:
        secs = (VIDEO_EDIT_FLUX_S + VIDEO_EDIT_FLUX_S_PER_MP * mp + VIDEO_EDIT_TEXT_S
                + (ltx * 0.5 if mode == "pose_edit" else ltx + VIDEO_EDIT_KEEP_S_PER_MPF * mpf))
    speed = prof.get("speed")
    cold = {} if comfy_up else {"start": BACKEND_START_S}
    return {"seconds": round(secs / float(speed or 1.0), 1), "source": "rough", "runs": 0, "cold": cold,
            "model_id": None}


def _video_finalize(p: dict[str, Any], comfy_up: bool, prof: dict[str, Any]) -> dict[str, Any]:
    """Finalisieren (finalize.submit): aus einem Entwurf der fertige Clip, sonst bei einem MiniMax-Clip zweiter Durchgang und
    Lippen nach Fläche und Länge."""
    asset = db.get_asset(str(p.get("asset_id") or "")) if p.get("asset_id") else None
    from . import drafts
    if drafts.is_draft(asset):
        return one("txt2video", drafts.request(asset), comfy_up, prof)
    meta = (asset.meta or {}) if asset is not None else {}
    mpf = float(meta.get("width") or 1920) * float(meta.get("height") or 1056) * float(meta.get("frames") or 124)
    scale = mpf / (1920 * 1056 * 124)
    speed = prof.get("speed")
    from . import minimax, tela
    entry = registry.get_entry(minimax.MODEL_ID)
    pass2, lips = (FINALIZE_S, FINALIZE_LIPS_S) if entry is None or tela.handles(entry, "video") else _FINALIZE_COMFY
    secs = pass2 * scale / float(speed or 1.0) + (lips * scale if p.get("lips", True) else 0.0)
    return {"seconds": round(secs, 1), "source": "estimate" if speed and not prof.get("assumed") else "rough",
            "runs": 0, "cold": {},
            "model_id": (asset.model_id if asset is not None else None)}


def one(kind: str, params: dict[str, Any], comfy_up: bool, prof: dict[str, Any] | None = None) -> dict[str, Any]:
    """Schätzung für einen Auftrag, wie ihn /api/generate/* bekäme. Antwort: seconds (Rechenzeit, None = unbekannt),
    source, runs (eigene Läufe in der Schätzung), cold (Sekunden für Start und Laden, nur wenn sie anfallen), filled (was der
    Auftrag offen lässt und der Server setzt, seit 1.9.16: preselect.fill und jobs._apply_recommended)."""
    if remote.active() and remote.runs_here(kind):  # rechnet auch mit einer Remote-GPU auf diesem PC
        with remote.here():
            return one(kind, params, comfy_up)
    if kind == "tts" and not lanes.second.get():
        from . import jobs
        if jobs.speaks_there(params or {}):  # die zweite Karte spricht (seit 1.17.0)
            with lanes.on_second():
                return one(kind, params, comfy_up)
    if kind == "txt2img" and not lanes.second.get() and not lanes.pair.get():
        from . import jobs
        if jobs.splits(params or {}):  # MOSS-Image auf beiden Karten (seit 1.17.0)
            with lanes.on_pair():
                return one(kind, params, comfy.PAIR.process_alive())
    p = dict(params or {})
    prof = prof or hardware.profile()
    if kind == "talking_photo":
        return _talking_photo(p, comfy_up, prof)
    if kind == "singing":
        return _singing(p, prof)
    if kind == "face_fix":
        return _face_fix(p, comfy_up, prof)
    if kind == "video_edit":
        return _video_edit(p, comfy_up, prof)
    if kind == "video_finalize":
        return _video_finalize(p, comfy_up, prof)
    kind_of_model = {"txt2img": "image", "txt2video": "video", "txt2audio": "audio", "tts": "speech",
                     "img23d": "3d"}.get(kind)
    model_id = (registry.audio_model_for(p.get("seconds"), p.get("model_id")) if kind == "txt2audio" else
                p.get("model_id") or (registry.get_active_model(kind_of_model) if kind_of_model else None)) or ""
    entry = registry.get_entry(model_id) if model_id else None
    if entry is not None and not hardware.computes_here(entry.get("kind") or "", entry.get("family") or ""):
        # rechnet auf dieser Karte nicht (Radeon mit ROCm: 3D und Kandinsky 6 brauchen NVIDIA): keine Zeit vortäuschen
        return {"seconds": None, "source": "unknown", "runs": 0, "cold": {}, "model_id": model_id, "unusable": True}
    filled = preselect.fill(kind, p, entry)
    if kind == "txt2video":
        _from_inputs(p, entry)
    seconds: float | None = None
    source, runs = "unknown", 0
    units = _units(kind, p, entry)
    # Jeveration ohne Verlauf: Die Laufzeit eines Auftrags enthält das Laden (kalt 30 s für acht Entwürfe von je
    # 0,2 s) und verzerrte den Median; das Laden steht ohnehin getrennt unter cold.
    if model_id and units and (entry or {}).get("family") != "jeveration":
        per, runs = _history(kind, model_id, p)
        if per is not None:
            seconds, source = per * units, "history"
    if seconds is None and (entry is not None or kind in ("restore", "expand_prompt", "character_sheet")):
        ref_p = p
        if kind == "txt2video" and entry is not None and p.get("recommended") is not False:
            # Wie jobs._txt2video: Was der Auftrag offen lässt, setzt die Vorwahl des Modells (Turbo-LoRA, Sparse
            # und INT8-Attention). Ohne das schätzte die Referenz einen anderen Lauf, als der Server rechnet. Der
            # Verlauf oben vergleicht weiter die Angaben, wie sie gespeichert sind.
            from . import jobs
            ref_p = dict(p)
            try:
                filled.update(jobs._apply_recommended(ref_p, entry))
            except Exception:  # noqa: BLE001 - dann eben ohne Vorwahl
                ref_p = p
        seconds, source = _reference(kind, entry or {"id": "", "family": ""}, _models().get(model_id), ref_p, prof)
    from . import tela
    # tela startet kein ComfyUI, und seine Zeiten enthalten das Laden schon
    own = kind == "txt2video" and entry is not None and tela.handles(entry, "video", p)
    cold = {} if own else _cold(kind, entry, comfy_up)
    if (entry or {}).get("family") == magi2.FAMILY:
        cold.pop("load", None)  # liest seine Gewichte in jedem Schritt von der SSD, das steckt in den Messwerten
    return {"seconds": round(seconds, 1) if seconds is not None else None, "source": source, "runs": runs,
            "cold": cold, "model_id": model_id or None, **({"filled": filled} if filled else {})}


def many(items: list[dict[str, Any]], comfy_up: bool) -> list[dict[str, Any]]:
    """Mehrere Schätzungen auf einmal (Knöpfe einer Seite), jede so, als liefe sie jetzt allein: Ob Start und Laden
    bei einer Folge mehrmals anfallen, entscheidet die Oberfläche."""
    prof = hardware.profile()
    out = []
    for it in items[:64]:
        kind = str(it.get("kind") or "")
        params = it.get("params") if isinstance(it.get("params"), dict) else {}
        try:
            out.append(one(kind, params, comfy_up, prof))
        except Exception as exc:  # noqa: BLE001 - eine Schätzung darf die anderen nicht mitnehmen
            out.append({"seconds": None, "source": "unknown", "runs": 0, "cold": {}, "error": str(exc)})
    return out
