"""FastAPI-Orchestrator. Einziger Einstiegspunkt fuer Frontend und MCP-Server."""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import ipaddress
import json
import re
import shutil
import signal
import sys
import time
import traceback
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, Form, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask
from starlette.requests import ClientDisconnect
from starlette.routing import Route

import httpx

from . import __version__, civitai, comfy, config, db, folders, hfsearch, i18n, imagesize, jobs, loras, mesh_workers, registry, report, studio, wizard, hardware
from . import asset_trash, card_facts, cast, clip_info, failure, scene_values, styles, video_stills
from . import arch, estimate, own_models
from . import setup_assistant
from . import scenario
from .i18n import t
from . import gpu as gpu_info
from . import audiocpp, engine, sdcpp, update
from . import card_change, drafts, gpu_busy, preselect, remote, remote_auto, remote_backend, remote_models, remote_provider, remote_setup, remote_watch
from . import selection, text_presets, voices, vram_guard
from .schemas import (
    CastDraftRequest,
    Asset,
    DeleteResult,
    OwnModelRequest,
    TrashRequest,
    DownloadRequest,
    ExpandPromptRequest,
    ScenarioPlanRequest,
    WizardScenesRequest,
    ProblemReport,
    ProblemReportRequest,
    ExpandPromptResult,
    LoraCheck,
    LoraUpdate,
    LoraUploadResult,
    Generate3DRequest,
    GenerateAudioRequest,
    ExtendImageRequest,
    GenerateImageRequest,
    GenerateSpeechRequest,
    FinalizeVideoRequest,
    GenerateVideoRequest,
    Job,
    ModelInfo,
    RestoreImageRequest,
    StartImageRequest,
    SingingRequest,
    TalkingPhotoRequest,
    UpscaleVideoRequest,
    CharacterSheetRequest,
    FaceFixRequest,
    VideoEditRequest,
    TextRestoreRequest,
    GreenscreenRequest,
    RippleRequest,
    VersionInfo,
    VhsAnalyzeRequest,
    VhsRequest,
)
from . import vhs  # noqa: E402  (registriert die Auftraege vhs und vhs_clean)
from . import face_fix  # noqa: E402,F401  (Auftrag face_fix: Gesicht nachrechnen, seit 28.11.2026)
from . import finalize  # noqa: E402  (Auftrag video_finalize: MiniMax-Clip finalisieren, seit 1.9.15)
from . import video_edit  # noqa: E402,F401  (Auftrag video_edit: Im Video tauschen, seit 1.8.7)
from . import character_sheet  # noqa: E402,F401  (Auftrag character_sheet: Charakterblatt, seit 1.8.5)
from . import text_restore  # noqa: E402,F401  (Auftrag text_restore: Produktdruck wiederherstellen, 2.12.2026)
from . import greenscreen  # noqa: E402  (Auftrag greenscreen: Startbild aus Greenscreen, seit 1.9.3)
from . import lora_train  # noqa: E402  (Bereich „LoRA erstellen/Bearbeiten“, Auftraege lora_*)
from . import audio_lab  # noqa: E402  (Bereich „Audio“, Auftraege audio_*)
from . import audio_forensic  # noqa: E402  (Ton-Forensik: Spektrogramm, Sprachaktivitaet, Transkript)
from . import audio_vdr  # noqa: E402  (VDR-Aufzeichnungen im Bereich „Audio“, Auftraege audio_vdr_*)
from . import audio_package  # noqa: E402  (Prüfpaket für die Prüf-App)


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.ensure_dirs()
    db.init()
    remote.set_loop(asyncio.get_running_loop())
    remote_backend.restore()
    remote_watch.start()
    try:
        db.delete_later_files()  # beim Löschen noch offene Dateien (Video lief gerade in der Oberfläche)
        await asyncio.to_thread(asset_trash.drop, None, time.time() - asset_trash.KEEP_S)  # Papierkorb: älter als ein Tag
    except Exception:  # noqa: BLE001 - Aufräumen darf den Start nicht verhindern
        traceback.print_exc()
    # Einmal je Projekt (vor 0.5.15 angelegt): Ordner anlegen, was nur dieses Projekt nutzt, hineinlegen
    try:
        await asyncio.to_thread(studio.migrate_folders)
    except Exception:  # noqa: BLE001 - der Server soll trotzdem starten; was nicht wanderte, bleibt im Verlauf
        traceback.print_exc()
    # Aufnahmen aus dem Rekorder von 1.10.1 kommen unter „Meine Stimmen“ (seit 1.11.0)
    try:
        await asyncio.to_thread(voices.migrate)
    except Exception:  # noqa: BLE001 - der Server soll trotzdem starten
        traceback.print_exc()
    # Abgeleitetes von vor dem 27.11.2026 (hochgerechnete MiniMax-Clips …) erbt die rote Marke seiner Quelle
    try:
        await asyncio.to_thread(jobs.backfill_badges)
    except Exception:  # noqa: BLE001 - der Server soll trotzdem starten
        traceback.print_exc()
    await jobs.start()
    lora_train.start_scheduler()  # vorgemerkte LoRA-Trainings zur Startzeit einreihen
    # Andere Grafikkarte als bei der Einrichtung (seit 1.9.15, card_change.py): beim ersten Start die Karte merken, bei
    # einer neuen die Vulkan-Nummer neu bestimmen. Danach ohne CUDA/ROCm: Vulkan-Engines nachladen, die das Setup nicht
    # einrichten konnte (GitHub-Issue #3)
    try:
        await asyncio.to_thread(engine.recheck_card)
        await asyncio.to_thread(card_change.remember)
        engine.start_repair()
    except Exception:  # noqa: BLE001 - der Server soll trotzdem starten
        traceback.print_exc()
    asyncio.get_running_loop().run_in_executor(None, registry.prefetch_access)  # Hugging Face fragen, ohne zu warten
    async with _mcp_http.running():
        yield
    await jobs.shutdown()
    comfy.stop()
    mesh_workers.stop_all()
    await remote_backend.shutdown()


app = FastAPI(title="NVAI-open", version=__version__, lifespan=lifespan)
# LoRA erstellen/Bearbeiten (seit 0.5.29): /api/lora-train/*, vor allen anderen Routen eingehaengt
app.include_router(lora_train.router)
app.include_router(audio_lab.router)
app.include_router(audio_forensic.router)
app.include_router(audio_vdr.router)
app.include_router(audio_package.router)

# Vertragsversion der REST-API (GET /api/version). Steigt nur, wenn bestehende
# Clients brechen: ein Endpunkt oder Feld faellt weg oder bedeutet etwas anderes.
# Neue Endpunkte und Felder lassen sie stehen -- die meldet API_FEATURES, damit ein
# Client nicht Felder schickt, die ein aelterer Server stillschweigend ignoriert.
# Den Stand haelt server/openapi.json fest; `python -m nvai.vertrag` prueft dagegen.
API_VERSION = 1
API_FEATURES = [
    "remote_gpu",      # /api/remote: gemieteten Server mit NVIDIA-Karte anmelden (seit 1.12.0)
    "model_features",  # GET /api/models: je Modell "features" (Regler, Formate, Faehigkeiten)
    "mask",            # generate/image: mask_asset_id (Inpainting)
    "mask_reference",  # ... auch mit Bearbeitungsmodellen (features.mask == "reference", FLUX 3)
    "mask_references",  # ... dort mit weiteren Referenzen, z. B. dem Porträt einer Figur (seit 1.9.2)
    "outpaint",        # generate/image: outpaint=[links, oben, rechts, unten] (Bild erweitern)
    "references",      # generate/image: reference_asset_ids (FLUX 3)
    "upsampler",       # generate/image: upsample_prompt; Asset-meta "caption"
    "upload",          # POST /api/upload
    "model_search",    # GET /api/models/search und /inspect: Hugging Face mit Pruefung
    "expand_prompt",   # POST /api/prompt/expand: Prompt fuer jedes Bildmodell ausbauen
    "expand_targets",  # ... auch fuer Video, Video mit Ton/Startbild, SFX, Musik und 3D (target)
    "gpus",            # GET/PUT /api/gpus: mehrere Karten, Aufgaben je Karte (experimentell)
    "gpus_auto",       # ... mit "recommended"/"auto", PUT {"auto": true}: staerkste Karte automatisch
    "report",          # POST /api/report: anonymisierter Fehlerbericht fuer GitHub
    "cancel_job",      # POST /api/jobs/{id}/cancel: einzelne Jobs abbrechen, Downloads sofort
    "folders",         # GET/PUT /api/settings/folders, POST /api/restart: Daten- und Modellordner
    "loras",           # LoRAs: Suche (kind=lora), Laden, loras=[{model_id, strength}] beim Generieren
    "civitai",         # GET /api/civitai/search, PUT /api/settings/civitai: LoRAs von Civitai
    "ltx25_full",      # generate/video mit LTX-2.5: end_image_asset_id, loop, quality=dfr,
                       # temporal_upscale, auto_duration, audio_asset_id, motion_speed (features des
                       # Modells sagen, was installiert ist); expand target video_multishot
    "recommended_loras",  # GET /api/models: LoRAs mit features.recommended_for (Empfehlungen je Familie)
    "video_extend",    # generate/video: extend_asset_id (LTX-2.5 setzt ein Video samt Ton fort)
    "mesh_front",      # generate/3d: project_front (Quellbild auf die Vorderseite des Meshes)
    "style_reference", # generate/image: Referenzbilder als Stilvorlage (features.reference_kind == "style")
    "restore",         # POST /api/image/restore: Foto restaurieren, einfaerben, schaerfen (Modellart "upscale")
    "restore_auto",    # ... repair_mode "auto": der FLUX-3-Upsampler waehlt nach der Art der Schaeden
    "restore_gentle",  # ... repair_mode "gentle": nur die Schaeden einsetzen (NVAI-open fuer Mac kann beides nicht)
    "history_pages",   # GET /api/jobs?offset=&exclude=download: der Verlauf blaettert in 50er-Schritten
    "studio",          # /api/studio/*: Projekte mit Komposition (Szenen, Marker) und Schnitt, Befehle, Export
    "asset_folders",   # Projektordner im Material: GET /api/folders, folder an Assets und Upload,
                       # GET /api/assets?folder= und /api/jobs?folder=, project_id beim Erzeugen (seit 0.5.15)
    "vhs",             # POST /api/vhs/analyze und /api/vhs/process: VHS-Videos aufwerten (seit 0.5.16)
    "studio_scale",    # Studio: scale, anchor, scale_keys an Clips und der Befehl clip.key (seit 0.5.16)
    "latent_chain",    # LTX-2.5: chain_asset_id, Verlaengern mit Uebertrag und Ueberblendung, Studio-Anschluss
                       # mit Ueberblendung beim Uebernehmen (seit 0.5.17)
    "recommended",     # features.recommended je Modell (Vorwahl fuers beste Ergebnis); generate/video:
                       # recommended, reference_asset_ids, sparse_attention, int8_attention (seit 0.5.18)
    "model_license",   # license_badge/output_badge/license_confirmed an Modellen, POST /api/models/{id}/license
    "studio_cancel",   # POST /api/studio/projects/{pid}/cancel: Erzeugen abbrechen (seit 0.5.19)
    "speech",          # POST /api/generate/speech: Sprecherstimme mit Qwen3-TTS (Modellart "speech"); Studio-Spur
                       # voice mit params voice, voice_from, voice_asset_id, voice_text, language (seit 0.5.21)
    "video_upscale",   # POST /api/video/upscale: Video verdoppeln mit RelayVSR (Modellart "video_upscale",
                       # seit 0.5.23, braucht ComfyUI ab 0.45)
    "lora_upload",     # eigene LoRA-Dateien: POST /api/loras/inspect (nur der Kopf) und /api/loras/upload (die Datei),
                       # PUT /api/loras/{id} (Zuordnung: family, trigger, name, expert); custom/uploaded/expert an
                       # Modellen, Ereignis models.changed (seit 0.5.24)
    "styles",          # Stile fuer Karten, Projekt und Szenen (style, style_text, style_id, params.style), Liste in
                       # GET /api/studio/cast; expand_prompt mit style und den Zielen describe, style (seit 1.9.16)
    "studio_characters",  # Studio-Figuren: Befehle character.add/update/delete (LoRAs + Stimme), Szenen-params
                          # characters, character, audio_from; Übernehmen-Plan mit spoken_in_video (seit 0.5.24)
    "card_facts",      # Angaben je Kartenart (Geschlecht, Alter, Typ …): character.add/update {facts}, GET /api/studio/cast → facts (1.10.0)
    "card_variants",   # neue Karte aus einer Karte: andere Kleidung, verändertes Stück, passende neue Figur (seit 1.10.0)
    "studio_cards",    # Karten aller Projekte: GET /api/studio/cards, übernehmen mit character.add from_card (seit 1.10.0)
    "trash",           # Papierkorb des Verlaufs: GET /api/trash, /api/trash/restore, /api/trash/empty (1.15.0)
    "own_models",      # Modelle auf diesem PC einbinden: POST /api/models/own/look, /own/add; Suche nennt based_on (1.15.0)
    "card_trash",      # gelöschte Karten bis einen Tag danach: GET/DELETE /api/studio/cards/deleted, character.restore (1.11.0)
    "audio_prompt",    # GenerateVideoRequest.audio_prompt: eigene Tonbeschreibung fuer Modelle mit
                       # features.audio_prompt (Kandinsky 6, seit 0.5.25); andere lehnen sie mit Hinweis ab
    "studio_song",     # Musikvideo (seit 1.9.3): POST /api/studio/song/analyze, Szenen-Schalter song_sync, Befehl edit.song_sync
    "studio_transcribe",  # Untertitel aus der Originalaufnahme (seit 1.9.3): POST/GET /api/studio/projects/{pid}/transcribe
    "studio_wizard",   # Assistent im Studio: POST /api/studio/wizard/plan (Karte aus dem Hardware-Katalog, Modelle je
                       # Aufgabe, geschätzte Rechenzeit; seit 0.5.28)
    "hardware_catalog",  # GET /api/hardware: erkannte Karte im Hardware-Katalog und typische Rechenzeit je Modell
                         # (Modelle-Seite, Generieren; seit 0.5.28)
    "audio_lab",       # /api/audio/*: Bereich „Audio“ (Stimme trennen, entrauschen, Filter, Export), seit 17.11.2026
    "audio_vdr",       # /api/audio/vdr/* und /api/audio/projects/{pid}/vdr/*: VDR-Import (Ship Blackbox) als Projekt
                       # mit Mono-Spuren, data/*.json (Reihen, Ereignisse, AIS, Bilder), Prüfsummen, Rohdaten
    "lora_train",      # /api/lora-train/*: eigene LoRAs fuer Qwen-Image-2512 trainieren (Datensaetze, Vorlage mit
                       # Qwen-Image-Edit-2511, musubi-tuner, Probebilder, Uebernehmen); Ereignis lora.changed, trained
                       # an Modellen (seit 0.5.29)
    "mcp_http",        # /mcp: dieselben MCP-Werkzeuge über HTTP (Streamable HTTP); GET /api/mcp: Adresse und
                       # stdio-Befehl für Agenten (seit 0.5.39)
    "lang_zh_fr",      # Accept-Language zh und fr: Meldungen und Modellkatalog über Sprachpakete (seit 0.5.39)
    "lang_tr",         # dasselbe für Türkisch (seit 1.5.0)
    "face_fix",        # POST /api/generate/face-fix und /api/studio/projects/{pid}/face-fix: Gesicht nachrechnen
                       # aus einem Originalfoto, Bild und Video (Auftrag face_fix, seit 28.11.2026)
    "studio_still",    # POST /api/studio/projects/{pid}/still: Standbild eines Clips ins Material (seit 27.11.2026)
    "ripple",          # H3 Ripple (seit 1.9.4): POST /api/generate/ripple, bearbeitete Bilder auf den ganzen Clip
    "greenscreen",     # Startbild aus Greenscreen (seit 1.9.3): POST /api/greenscreen/preview (JPEG), POST
                       # /api/generate/greenscreen (Auftrag greenscreen, nur CPU; output image oder video)
    "text_restore",    # POST /api/generate/text-restore und /api/studio/projects/{pid}/text-restore: echten Produkt-
                       # druck aus einer Vorlage zurück aufs Video (Auftrag text_restore, nur CPU, seit 2.12.2026)
    "update_check",    # GET /api/update: neuere NVAI-open-Version auf GitHub, mit Link zur Release-Seite (3.12.2026)
    "setup_assistant",  # GET/PUT /api/setup: Einrichtungsassistent (Rechner prüfen, Laufwerk messen, Modelle je
                        # Aufgabe, Stand nach Updates; seit 1.5.0)
    "talking_photo",   # POST /api/generate/talking-photo: ein Foto spricht eine Aufnahme oder einen Text (TalkingHead
                       # über audio.cpp, Auftrag talking_photo, Modellart talking_photo; seit 1.8.0)
    "singing",         # POST /api/generate/singing: ein Lied mit der Stimme einer Aufnahme (Auftrag singing, Modellart singing);
                       # GET /api/singing: was dafür noch fehlt, POST /api/singing/setup lädt es (seit 1.11.0)
    "minimax_guide",   # MiniMax H3 Ref2VA nimmt ein Vorlagenvideo (guide_asset_id, im Prompt <Video 1>; seit 1.8.5)
    "character_sheet",  # POST /api/generate/character-sheet: Charakterblatt mit nachgerechneten Gesichtern (1.8.5)
    "face_pass",       # face-fix mit method="video": LTX-2.5 rechnet das Gesicht mit dem Ton des Clips nach (1.8.7)
    "video_edit",      # POST /api/generate/video-edit und /api/studio/projects/{pid}/video-edit: Kleidung, Objekte,
                       # Haltung ändern oder Bewegung übernehmen (Auftrag video_edit, seit 1.8.7)
    "studio_reverse",  # clip.update reverse/mirror: Clip rückwärts oder gespiegelt (abgeleitete Datei, seit 1.9.0)
    "take_check",      # Prüfschritt: neue Video-Takes gemessen, take_checks in der Ansicht, POST …/check-takes (1.9.0)
    "cast_cards",      # Charakterblätter als Karten im Projekt (character.add kind, …/characters/{cid}/generate, 1.9.0)
    "studio_text",     # Textspuren: text.add/update/key/delete, GET /api/studio/fonts, Export zeichnet Text (1.9.0)
    "cast_start_refs", # POST /api/studio/projects/{pid}/cast/start-refs: Figuren für Startbilder (1.9.0)
    "image_face_check",# Bilder: Gesichter gemessen (meta.faces), GET /api/assets/{id}/faces, Startbild-Hinweis (1.9.1)
    "scene_cast",      # Studio-Szene: Charakterkarten params.characters + cast_views gehen ins Startbild (1.9.1)
    "social_package",  # Studio: Fassungen 9:16/4:5/1:1 (fit fill/blur), Begleittext, Paket mit Freigabe (1.9.1)
    "subtitles_track",  # Studio: text.subtitles legt die gesprochenen Sätze als Untertitel auf die Textspur (1.9.1);
                        # Social-Paket mit Sicherheitsrändern je Format und 16:9-Fassung (facebook_video)
    "studio_reformat",  # Studio: Fassung in anderem Format, POST …/reformat und …/scenes/{sid}/reframe (1.9.5)
    "face_fix_person",  # Gesicht nachrechnen in Bildern unter 30 px Augenabstand über die ganze Person (1.9.5)
    "vram_headroom",    # Speicherreserve: PUT /api/attention {"headroom": bool}, Zustand in GET /api/attention (1.9.5)
    "speech_clone",     # Chatterbox (1.9.8): Stimme aus Aufnahme in 19 Sprachen, takes/exaggeration/cfg_weight, Modell nach Sprache
    "masked_attention_chunks",  # Endbild/Schleife auf Radeons: maskierte Attention in Stücken (1.9.8)
    "selection_rounds",  # Auswahlrunden für Agenten: POST/GET /api/selection, …/{rid}/answer, DELETE (1.9.11)
    "gpu_busy",          # GET /api/gpu/check; Video und Studio antworten 409 detail.code "gpu_busy", ignore_busy_gpu (1.9.11)
    "minimax_engine",    # PUT /api/engine {"minimax_engine": "auto"|"tela"|"comfyui"}, Zustand GET /api/engine → minimax (1.9.11)
    "tela_int4",         # INT4-Fassung (W4A8) für tela auf RTX 30/40 mit höchstens 32 GB RAM, optionale Datei tela_int4 (1.9.12)
    "wizard_licensed",   # Assistent: Modelle mit Lizenzgrenze (MiniMax H3) mit bestätigter Lizenz, sonst license_hidden (1.9.12)
    "reference_stills",  # Standbilder aus einem Video als Referenzbilder: POST /api/video/reference-stills (1.9.14)
    "card_change",       # Andere Grafikkarte als bei der Einrichtung: health.card_setup, GET /api/setup → state.card,
                         # POST /api/setup/runtime (umstellen), PUT /api/setup {"later": true} (1.9.15)
    "minimax_refine",    # MiniMax H3 „Bestes Bild“: quality "refine" (features.refine), zwei Durchgänge mit NVIDIAs Refiner;
                         # POST /api/video/finalize (Auftrag video_finalize), auch …/studio/projects/{pid}/finalize (1.9.15)
    "voice_accent",      # Stimme aus einer Aufnahme: accent keep|remove (Sprecherstimme, sprechendes Foto, Studio); Aufnahmen aus
                         # dem Rekorder tragen Text und Sprache (POST /api/upload mit said und language, meta.recorded) (1.10.1)
    "upload_made",       # Womit ein hochgeladener Clip gerechnet ist: Feld „made“ (JSON) an POST /api/upload, nachträglich
                         # POST /api/assets/{id}/made; das Studio zeigt es neben dem Clip-Namen (1.10.1)
    "my_voices",         # Eigene Stimmen für alle Projekte: GET/POST /api/voices, PATCH/DELETE /api/voices/{id}; eine Aufnahme
                         # aus dem Rekorder (POST /api/upload mit said, dazu voice_name) kommt von selbst hinein (1.11.0)
    "structure",         # Aufbau nach Vorlage (ControlNet): controlnet_image_asset_id, controlnet_preprocess
                         # canny|pose|sketch|none, controlnet_strength; features.controlnet nennt, welches Modell es kann. Auch als
                         # params einer Studio-Szene (Standbild, Startbild) (1.11.0)
    "studio_extend",     # Studio: Bild einer Szene erweitern, POST …/scenes/{sid}/extend; generate/image: outpaint_fit (1.11.0)
    "wizard_scenes",     # Assistent: Szenen aus der Idee vorschlagen, POST /api/studio/wizard/scenes (1.12.1)
]


# ------------------------------------------------------- Zugriffsschutz
#
# Der eigene Rechner braucht keinen Token -- Weboberflaeche und MCP-Server schicken
# keinen mit. Andere Geraete (Mac-App, PhotoCraft-Bruecke, iOS-App) brauchen ihn im
# Header X-NVAI-Token, fuer alles ausser /api/health und /api/version: auch fuer
# /files und den Live-Feed /ws. Ist kein Token gesetzt, bedient der Server nur den
# eigenen Rechner, egal an welche Adresse uvicorn ihn bindet.
#
# Bis 0.1 galt der Token nur fuer /api/ und auch fuer den eigenen Rechner: mit
# gesetztem Token bekamen Weboberflaeche und MCP 401, /files und /ws waren offen.
OPEN_PATHS = ("/api/health", "/api/version")
_LOCAL_NAMES = {"localhost", "127.0.0.1", "::1"}
# Ein Proxy auf diesem Rechner (etwa `tailscale serve`) reicht fremde Anfragen ueber
# 127.0.0.1 weiter und setzt dabei einen dieser Header. Einen reinen TCP-Weiterleiter
# (netsh portproxy) erkennt man nicht -- fuer den Netzbetrieb gibt es start.ps1 -Lan.
_PROXY_HEADERS = ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-real-ip",
                  "tailscale-user-login")


def _hostname(value: str | None) -> str | None:
    """Rechnername aus einem Host- oder Origin-Header, ohne Port und Klammern."""
    if not value:
        return None
    return urlparse(value if "//" in value else f"//{value}").hostname


def _is_local(headers: Any, client: Any) -> bool:
    """Kommt die Anfrage wirklich von diesem Rechner?

    Neben dem Proxy gibt es zwei Faelle, die lokal aussehen und es nicht sind: eine
    fremde Webseite im Browser des Nutzers ruft 127.0.0.1 auf (der Origin-Header
    verraet sie), und beim DNS-Rebinding zeigt ein fremder Name auf 127.0.0.1 (der
    Host-Header verraet ihn).
    """
    try:
        ip = ipaddress.ip_address(client.host if client else "")
    except ValueError:
        return False
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if not ip.is_loopback or any(h in headers for h in _PROXY_HEADERS):
        return False
    if _hostname(headers.get("host")) not in _LOCAL_NAMES:
        return False
    origin = headers.get("origin")
    return origin is None or _hostname(origin) in _LOCAL_NAMES


def _token_ok(given: str | None) -> bool:
    if not (config.API_TOKEN and given):
        return False
    return hmac.compare_digest(given.encode(), config.API_TOKEN.encode())


def _authorized(headers: Any, client: Any) -> bool:
    return _is_local(headers, client) or _token_ok(headers.get("x-nvai-token"))


@app.middleware("http")
async def _require_token(request, call_next):
    if (request.method != "OPTIONS" and request.url.path not in OPEN_PATHS
            and not _authorized(request.headers, request.client)):
        if config.API_TOKEN:
            return JSONResponse({"detail": t("Zugriff verweigert: Token fehlt oder falsch.", "Access denied: token missing or wrong.")},
                                status_code=401)
        return JSONResponse(
            {"detail": t("NVAI-open bedient ohne Token nur den eigenen Rechner. "
                         "Für andere Geräte mit scripts\\start.ps1 -Lan starten.",
                         "Without a token NVAI-open only serves this computer. "
                         "Start it with scripts\\start.ps1 -Lan for other devices.")},
            status_code=403)
    return await call_next(request)


# Die Weboberflaeche selbst nie aus dem Browser-Cache: index.html verweist auf die
# Bundle-Dateien mit Hash im Namen. Hielt Chrome eine alte index.html vor, lief nach
# einem Frontend-Update stillschweigend das alte Bundle weiter (am 2026-10-18 gemessen).
# Die gehashten Bundles duerfen gecacht bleiben -- sie aendern bei jedem Build den Namen.
# Diese Bereiche meinen immer die Karte und die Modelle dieses PCs, auch wenn eine Remote-GPU rechnet (seit 1.12.0).
# Jede andere Anfrage tut es mit ?here=1: So setzt und lädt der Einrichtungsassistent die Modelle hier, nicht auf dem Server
_THIS_COMPUTER = ("/api/lora-train", "/api/audio", "/api/vhs", "/api/singing", "/api/generate/singing", "/api/generate/speech",
                  "/api/generate/talking-photo", "/api/generate/3d", "/api/voices", "/api/setup", "/api/gpus", "/api/studio/song")


@app.middleware("http")
async def _this_computer(request, call_next):
    if request.url.path.startswith(_THIS_COMPUTER) or request.query_params.get("here") == "1":
        with remote.here():
            return await call_next(request)
    return await call_next(request)


@app.middleware("http")
async def _no_cache_html(request, call_next):
    response = await call_next(request)
    if response.headers.get("content-type", "").startswith("text/html"):
        response.headers["Cache-Control"] = "no-cache"
    return response


# Zuletzt angemeldet = aeusserste Middleware: so gilt die Sprache schon fuer die
# Meldungen des Zugriffsschutzes. ?lang=de|en ueberstimmt den Header (Links, Tests).
@app.middleware("http")
async def _language(request, call_next):
    i18n.set_lang(request.query_params.get("lang")
                  or i18n.from_header(request.headers.get("accept-language")))
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    # Im LAN-Betrieb kommt die App als eigener Ursprung -- deshalb offen,
    # der Schutz liegt beim Token.
    allow_origins=["*"] if config.API_TOKEN else
    ["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ------------------------------------------------------- MCP über HTTP
#
# Seit 0.5.39 erreichen Agenten, die eine Adresse statt eines Befehls nehmen (WorkBuddy, Cursor, Claude Code mit
# --transport http ...), dieselben Werkzeuge wie über `python -m nvai.mcp_server` unter /mcp, ohne Pfade und
# NVAI_DATA_DIR. Es gilt der Zugriffsschutz oben: dieser Rechner ohne Token, andere Geräte mit X-NVAI-Token. Die
# DNS-Rebinding-Prüfung des SDK kennt nur localhost und sperrte den Netzbetrieb mit Token; dasselbe prüft schon
# _is_local, deshalb ist sie hier aus. Der Sitzungsverwalter des SDK läuft nur einmal je Instanz: Jeder Lebenszyklus
# (lifespan, auch in Tests) baut einen neuen. Das SDK lädt erst nach dem Start im Hintergrund: Sein Import kostet rund
# 0,6 s und hielt sonst die Oberfläche auf (gemessen 25.11.2026). Sitzungsverwalter samt Aufgabengruppe leben dafür in
# einer eigenen Aufgabe, die sie auch wieder schließt; wer /mcp vorher fragt, wartet kurz.
class _McpHttp:
    def __init__(self) -> None:
        self.handler: Any = None
        self._ready: asyncio.Event | None = None

    @asynccontextmanager
    async def running(self):
        ready, stop = asyncio.Event(), asyncio.Event()
        self._ready = ready
        task = asyncio.create_task(self._serve(ready, stop), name="nvai-mcp-http")
        try:
            yield
        finally:
            self.handler = None
            stop.set()
            await asyncio.wait({task}, timeout=15)
            if not task.done():
                task.cancel()
                await asyncio.wait({task}, timeout=5)

    @staticmethod
    def _load() -> tuple[Any, Any]:
        from mcp.server.transport_security import TransportSecuritySettings
        from . import mcp_server
        mcp_server.IN_SERVER = True  # Dateipfade aus dem eigenen Asset-Ordner, ohne Rückfrage (mcp_server._asset_dir)
        return mcp_server, TransportSecuritySettings(enable_dns_rebinding_protection=False)

    async def _serve(self, ready: asyncio.Event, stop: asyncio.Event) -> None:
        try:
            mcp_server, security = await asyncio.to_thread(self._load)
            if stop.is_set():
                return
            http_app = mcp_server.server.streamable_http_app(streamable_http_path="/mcp", transport_security=security)
            async with mcp_server.server.session_manager.run():
                self.handler = http_app.routes[0].endpoint
                ready.set()
                await stop.wait()
        except Exception:  # noqa: BLE001 - ohne MCP laufen Oberfläche und REST weiter
            traceback.print_exc()
        finally:
            ready.set()

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if self.handler is None and self._ready is not None:
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self._ready.wait(), 30)
        if self.handler is None:
            await JSONResponse({"detail": "MCP is not running"}, status_code=503)(scope, receive, send)
            return
        await self.handler(scope, receive, send)


_mcp_http = _McpHttp()
app.router.routes.append(Route("/mcp", endpoint=_mcp_http))


@app.get("/api/mcp")
async def mcp_info() -> dict[str, Any]:
    """Anschluss für KI-Agenten (seit 0.5.39): die Adresse für MCP über HTTP und, für Agenten, die nur Programme
    starten (stdio), Befehl und Umgebung. Die Weboberfläche zeigt beides unter Modelle."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and exe.with_name("python.exe").exists():
        exe = exe.with_name("python.exe")  # stdio braucht die Konsolenfassung
    base = f"http://127.0.0.1:{config.API_PORT}"
    return {"url": f"{base}/mcp", "command": str(exe), "args": ["-m", "nvai.mcp_server"],
            "env": {"NVAI_DATA_DIR": str(config.DATA_DIR), "NVAI_API_URL": base},
            "token": bool(config.API_TOKEN)}


# ----------------------------------------------------------- System

async def _port_open(port: int, timeout: float = 0.3) -> bool:
    """Lauscht auf diesem Port ueberhaupt jemand?

    Gemessen: eine HTTP-Anfrage an einen toten lokalen Port laeuft hier in den
    vollen Timeout (~1,5 s), weil die Verbindung verworfen statt abgelehnt wird.
    Ein blosser TCP-Verbindungsversuch scheitert in einem Bruchteil davon.
    """
    try:
        _, writer = await asyncio.wait_for(
            asyncio.open_connection("127.0.0.1", port), timeout
        )
        writer.close()
        with contextlib.suppress(Exception):
            await writer.wait_closed()
        return True
    except (OSError, asyncio.TimeoutError):
        return False


def _ui_flags() -> dict[str, bool]:
    """Bereiche der Oberfläche, die erst auf Wunsch erscheinen (seit 0.5.42): VHS ist ausgeblendet und erscheint nur,
    wenn `<Daten>/ui.json` es mit {"vhs": true} einschaltet. Die REST-Aufrufe unter /api/vhs bleiben immer da."""
    try:
        import json as _json
        data = _json.loads((config.DATA_DIR / "ui.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: bool(v) for k, v in data.items() if k in ("vhs",)} if isinstance(data, dict) else {}


@app.get("/api/version", response_model=VersionInfo)
async def version(request: Request) -> VersionInfo:
    """Wer antwortet hier, mit welchem Vertrag? Ohne Token abrufbar, damit ein Client
    vor der Anmeldung pruefen kann, ob er richtig ist -- und mit Token, ob er gilt."""
    return VersionInfo(
        name="NV-AI",
        version=__version__,
        api=API_VERSION,
        features=API_FEATURES,
        comfyui=comfy.installed_version(),
        auth="token" if config.API_TOKEN else "local",
        authorized=_authorized(request.headers, request.client),
        instance=config.INSTANCE_ID,
        ui=_ui_flags(),
    )


@app.get("/api/setup")
async def setup_get(analyze: bool = True, plan: bool = True) -> dict[str, Any]:
    """Einrichtungsassistent (seit 1.5.0): Stand (after_update = nach einem Update noch nicht geöffnet), je Aufgabe das
    Modell für diese Karte samt Alternativen, und mit analyze die Prüfung des Rechners (Karte, Treiber, PyTorch,
    Arbeitsspeicher, Laufwerk der Modelle mit Lesemessung; dauert einige Sekunden) mit Befunden und Empfehlungen.
    plan=false und analyze=false: nur der Stand (beim Laden der Oberfläche)."""
    def run() -> dict[str, Any]:
        out: dict[str, Any] = {"state": setup_assistant.state()}
        if plan:
            out["plan"] = setup_assistant.plan()
        if analyze:
            out["analysis"] = setup_assistant.analyze()
        return out
    return await asyncio.to_thread(run)


@app.put("/api/setup")
async def setup_put(body: dict[str, Any]) -> dict[str, Any]:
    """Assistent abgeschlossen: Modus (auto, expert) und Aufgaben mit der laufenden Version merken. later (seit 1.9.15):
    „Später“, wenn für eine neue Grafikkarte umzustellen wäre; der Hinweis bleibt, öffnet sich aber nicht mehr."""
    tasks = body.get("tasks")
    return await asyncio.to_thread(setup_assistant.save, body.get("mode"),
                                   [str(x) for x in tasks] if isinstance(tasks, list) else None, bool(body.get("later")))


@app.post("/api/setup/runtime")
async def setup_runtime(request: Request, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Auf die neue Grafikkarte umstellen (seit 1.9.15, card_change.py; GitHub-Issue #10): startet das Setup-Skript in
    einem eigenen Fenster. Es beendet NVAI-open, lädt PyTorch bzw. die Vulkan-Engines für diese Karte und startet
    NVAI-open neu. {"vendor": "intel", "index": 0}: vorher diese Karte wählen (GET /api/gpus → cards). Nur vom eigenen
    Rechner; 409, solange ein Auftrag oder ein Download läuft."""
    if not _is_local(request.headers, request.client):
        raise HTTPException(403, t("Umstellen geht nur vom eigenen Rechner aus.", "Switching is only allowed from this computer."))
    if any(j.status in ("running", "queued") for j in db.list_jobs(limit=1000, active=True)):
        raise HTTPException(409, t("Gerade läuft oder wartet ein Auftrag oder ein Download. Danach noch einmal versuchen.",
                                   "A job or a download is running or waiting. Please try again afterwards."))
    try:
        return await asyncio.to_thread(card_change.start_setup, (body or {}).get("vendor"), (body or {}).get("index"))
    except (ValueError, OSError) as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/update")
async def update_check(force: bool = False) -> dict[str, Any]:
    """Gibt es eine neuere NVAI-open-Version? available, latest, url (Release-Seite mit dem Setup). Fragt GitHub
    höchstens alle 12 Stunden, ohne Angaben über den Rechner; aus mit {"update_check": false} in <Daten>/ui.json."""
    return await asyncio.to_thread(update.check, force)


@app.post("/api/shutdown")
async def shutdown(request: Request) -> dict[str, Any]:
    """Beendet NVAI-open samt ComfyUI -- fuer den Beenden-Eintrag im Startmenue.
    Nur vom eigenen Rechner, auch mit gueltigem Token nicht von aussen."""
    if not _is_local(request.headers, request.client):
        raise HTTPException(403, t("Beenden geht nur vom eigenen Rechner aus.", "Shutdown is only allowed from this computer."))
    from . import serve
    if serve.server is not None:
        serve.server.should_exit = True
    else:
        # Gestartet ueber `uvicorn nvai.main:app` (start.ps1): wirkt wie Strg+C.
        signal.raise_signal(signal.SIGINT)
    return {"ok": True}


_STARTED = round(time.time(), 1)


@app.get("/api/health")
async def health(gpu: bool = False) -> dict[str, Any]:
    # ?gpu=1 merken, bevor gpu unten die Karte heißt: Von 1.9.11 bis 1.9.14 war es dadurch immer wahr, und bei offener
    # Seite zählte ein PowerShell-Aufruf alle 10 s die GPU-Prozesse (3 bis 4 s; so lange blieb die Leiste beim Laden leer)
    fresh = gpu
    # Die Statusabfragen gehen an Dienste, die meist gar nicht laufen -- ComfyUI und
    # die beiden Mesh-Worker. Nacheinander liefen sie jeweils in ihren Timeout und
    # summierten sich auf ueber acht Sekunden, waehrend das Frontend beim Start
    # darauf wartet. Jetzt zuerst ein schneller Portcheck, und nur wer antwortet,
    # wird ueberhaupt gefragt -- alles gleichzeitig.
    workers = mesh_workers.all_workers()
    comfy_port = urlparse(config.COMFY_URL).port or 8188
    open_flags = await asyncio.gather(
        _port_open(comfy_port), *(_port_open(w.port) for w in workers)
    )
    # eine Remote-GPU antwortet über ihren Tunnel, und nur, wenn die Verbindung schon steht
    comfy_up, worker_up = open_flags[0] or comfy.MAIN.remote, open_flags[1:]

    async def _worker_health(w: Any, up: bool) -> dict[str, Any] | None:
        return await w.health(timeout=1.5) if up else None

    async def _comfy_stats(up: bool) -> dict[str, Any] | None:
        return await comfy.system_stats(timeout=1.5) if up else None

    stats, *worker_health = await asyncio.gather(
        _comfy_stats(comfy_up),
        *(_worker_health(w, up) for w, up in zip(workers, worker_up)),
    )

    # Karte per nvidia-smi erkennen -- das geht auch ohne laufendes ComfyUI und ist
    # die Grundlage dafuer, dass die Modellliste sagen kann, was hier hineinpasst.
    card = gpu_info.detect()
    gpu = None
    far = await remote.sample() if remote.active() else None  # liest auch die Belegung, die usage() unten zeigt
    if stats and stats.get("devices"):
        d = stats["devices"][0]
        total_mb, free_mb = (round((d.get(k) or 0) / 1024 / 1024) for k in ("vram_total", "vram_free"))
        # Auf Radeons zählte ComfyUI beim Auslagern mehr freien Speicher, als die Karte hat („-6.9 / 16 GB“): dann unbekannt
        # ComfyUI meldet „cuda:0 NVIDIA GeForce RTX 5060 Ti : cudaMallocAsync“; im Menü steht nur der Name der Karte
        name = re.sub(r"^(?:cuda|xpu)(?::\d+)?\s+|\s+:\s*\w*$", "", str(d.get("name") or "")) or None
        gpu = {"name": name, "vram_total_mb": total_mb, "vram_free_mb": free_mb if free_mb <= total_mb else None}
    elif card:
        # Backend aus: Gesamtspeicher kennen wir trotzdem, den belegten liest nvidia-smi (AMD: unbekannt)
        used_mb = (await asyncio.to_thread(gpu_info.usage)).get(card.get("index", 0))
        gpu = {"name": card["name"], "vram_total_mb": card["vram_total_mb"],
               "vram_free_mb": card["vram_total_mb"] - used_mb if used_mb is not None else None}

    # Was liegt tatsaechlich im VRAM? ComfyUI verraet das nicht ueber die API,
    # deshalb fuehrt comfy.py selbst Buch; die Mesh-Worker melden es direkt.
    loaded: list[dict[str, Any]] = []
    if stats is not None and comfy.loaded_model():
        loaded.append({"backend": "ComfyUI", "model": comfy.loaded_model()})
    several = gpu_info.multi_gpu() and not remote.active()
    if several and loaded:
        loaded[0]["card"] = gpu_info.assignment()["image"]
    for w, h in zip(workers, worker_health):
        if h and h.get("loaded"):
            loaded.append({"backend": w.name, "model": w.name, **({"card": w.sits_on()} if several else {})})
    # ComfyUI der zweiten Karte (seit 1.17.0 auch hier): card sagt bei mehreren Karten, auf welcher das Modell liegt
    if several and comfy.SECOND.process_alive() and comfy.SECOND.loaded and (other := gpu_info.second_candidate()):
        loaded.append({"backend": "ComfyUI", "model": comfy.SECOND.loaded, "card": other["index"]})
    if several and comfy.PAIR.process_alive() and comfy.PAIR.loaded:  # MOSS-Image, auf beide verteilt
        loaded += [{"backend": "ComfyUI", "model": comfy.PAIR.loaded, "card": i} for i in gpu_info.both_cards()]

    return {
        "vram_loaded": loaded,
        "ok": True,
        # Auch ein lebender Prozess, der unter Last gerade nicht antwortet (seit 1.6.0, sonst stand „Backend starten“ da)
        "comfy_running": stats is not None or comfy.MAIN.process_alive(),
        "gpu": gpu,
        # Last, Leistung und Speicher jetzt (seit 1.9.11, nur NVIDIA): swapping = volle Last bei wenig Leistung, Windows
        # lagert Grafikspeicher aus (vram_guard)
        "gpu_now": far if remote.active() else await asyncio.to_thread(vram_guard.sample),
        # Rechnet eine Remote-GPU (seit 1.12.0)? {"id", "name", "connected"}, sonst null
        "remote": remote.now(),
        # Fremde Prozesse auf der GPU (seit 1.9.11): ?gpu=1 prüft neu (rund 3 s), sonst das letzte Ergebnis
        "gpu_busy": await asyncio.to_thread(gpu_busy.check, False) if fresh else gpu_busy.last(),
        # Startzeit dieses Servers (seit 1.9.15): Die Oberfläche erkennt daran nach dem Umstellen den neuen
        "started_at": _STARTED,
        "comfy_restart_pending": comfy.restart_pending,
        "active_models": await asyncio.to_thread(registry.get_active_models),  # kann Hugging Face fragen, s. o.
        "queue_depth": jobs.queue_depth(),
        "current_job": jobs.current_job_id(),
        # Wofür die zweite Karte gerade arbeitet (seit 1.16.0, lanes.py), sonst null: ein eigener Auftrag, ihre Hälfte des laufenden Bildes
        # oder der Prompt eines wartenden (beides seit 1.17.0); second_card = ihre Nummer
        "second_job": jobs.second_busy_with(),
        "second_card": (gpu_info.second_candidate() or {}).get("index") if several else None,
        "download_queue_depth": jobs.download_queue_depth(),
        "current_download": jobs.current_download_id(),
        "hf_token": registry.hf_token() is not None,
        # Alle Karten (experimentell seit 0.5): Hersteller, Speicher, wofuer sie rechnen.
        "gpus": _gpus_overview(),
        # Keine Karte, auf der PyTorch rechnet: ComfyUI laeuft auf dem Prozessor (GitHub-Issue #3); die Oberflaeche warnt
        # oben in der Leiste. {"reason": "amd_unsupported" | "no_gpu_compute", "cards": [...]} oder None.
        "cpu_mode": await asyncio.to_thread(gpu_info.cpu_mode),
        # Andere Grafikkarte als bei der Einrichtung (seit 1.9.15): kind setup | missing | driver | new, title, text, action
        "card_setup": await asyncio.to_thread(card_change.status),
        # Karten ohne CUDA/ROCm: Bilder und Videos ueber die Vulkan-Engine (stable-diffusion.cpp, Video seit 0.5.34,
        # Bilder seit 0.5.35), Ton und Sprache ueber audio.cpp (seit 0.5.35)
        "vulkan_engine": await asyncio.to_thread(lambda: sdcpp.backend() == "vulkan"),
        "vulkan_audio": await asyncio.to_thread(audiocpp.active),
        # Rechenweg (seit 0.5.35, engine.py): {"engine": "comfyui"|"sdcpp", "backend": "cuda"|"vulkan"|None}; die
        # Speicher-Anzeige oben zeigt sd.cpp an und oeffnet per Klick die Wahl
        "engine": await asyncio.to_thread(lambda: {**engine.effective(), "ready": sdcpp.active()
                                                   or engine.effective()["engine"] == "comfyui"}),
        "text_backend": {
            "separate": gpu_info.separate_text_backend(),
            "running": gpu_info.separate_text_backend() and await comfy.TEXT.is_running(timeout=0.5),
            "loaded": comfy.TEXT.loaded if gpu_info.separate_text_backend() else None,
        },
        # Wieviel VRAM einem Modell realistisch bleibt, und ab wann es eng wird.
        "vram_budget_gb": gpu_info.budget_gb(),
        # Eine Antwort des Workers heisst: er laeuft. Eine zweite Anfrage dafuer
        # waere nur ein weiterer Timeout.
        "mesh_workers": {
            w.key: {"name": w.name, "ready": (ready := w.is_set_up()), "running": h is not None,
                    "hint": "" if ready else w.setup_hint()}
            for w, h in zip(workers, worker_health)
        },
    }


@app.post("/api/backend/start")
async def backend_start() -> dict[str, Any]:
    if await comfy.is_running():
        return {"started": False, "reason": t("läuft bereits", "already running")}
    try:
        # ensure() statt start(): wartet, bis ComfyUI antwortet, und meldet sonst das Ende des Logs
        await comfy.MAIN.ensure()
    except RuntimeError as exc:
        return {"started": False, "reason": str(exc)}
    return {"started": True}


@app.get("/api/backend/log")
async def backend_log(lines: int = 60, worker: str = "comfy") -> dict[str, str]:
    """Letzte Logzeilen eines Backends -- erster Anlaufpunkt, wenn ein Job scheitert."""
    if worker == "comfy" and comfy.MAIN.remote:
        await comfy.MAIN.pull_log()
    if worker in mesh_workers.BY_WORKFLOW:
        tail = mesh_workers.BY_WORKFLOW[worker].log_tail(lines)
    elif worker in ("text", "second", "pair"):  # zweites ComfyUI für Sprachmodelle, der zweiten Karte, beider Karten (seit 1.17.0)
        tail = {"text": comfy.TEXT, "second": comfy.SECOND, "pair": comfy.PAIR}[worker].log_tail(lines)
    else:
        tail = comfy.log_tail(lines)
    return {"log": tail, "worker": worker}


# ------------------------------------------------------------- Grafikkarten

def _gpus_overview() -> list[dict[str, Any]]:
    """Alle Karten mit Belegung und den Aufgaben, die sie gerade haben."""
    cards = gpu_info.list_gpus()
    used = gpu_info.usage()
    roles = gpu_info.assignment()
    best = gpu_info.strongest()
    out = []
    for c in cards:
        out.append({
            **c,
            "vram_used_mb": used.get(c["index"]),
            "roles": [r for r in gpu_info.ROLES if roles[r] == c["index"]] if len(cards) > 1
            else list(gpu_info.ROLES),
            "strongest": c["index"] == best,
        })
    return out


@app.get("/api/gpus")
async def get_gpus() -> dict[str, Any]:
    """Karten und Zuordnung: image (Bildmodelle), text (Sprachmodelle: Prompt-Upsampler,
    Prompt ausbauen), mesh (3D). Experimentell seit 0.5."""
    from . import tela
    return {"gpus": _gpus_overview(), "assignment": gpu_info.assignment(),
            "recommended": gpu_info.recommended(), "auto": gpu_info.is_auto(),
            "vendor": gpu_info.vendor(),
            # Alle eigenen Karten im Rechner, auch anderer Hersteller (seit 1.9.15): „Auf welcher Karte rechnen?“
            "cards": await asyncio.to_thread(card_change.options), "chosen_vendor": gpu_info.chosen_vendor(),
            "separate_text_backend": gpu_info.separate_text_backend(),
            # Zweite Karte (seit 1.16.0): {"available", "on", "card", "name", "vram_gb", "uses": {"clips", "jobs", "text", "voice", "split"}}
            # "text": für welche Modelle sie Prompts liest und was dafür fehlt; "clips": ob ihr für MiniMax-Clips tela fehlt;
            # seit 1.17.0 "voice": welche geladenen Sprachmodelle sie spricht, "split": welche Bildmodelle beide Karten gemeinsam rechnen
            "second": {**gpu_info.second_state(), "text": await asyncio.to_thread(jobs.second_text_state),
                       "clips": await asyncio.to_thread(tela.second_state),
                       "voice": await asyncio.to_thread(jobs.second_voice_state),
                       "split": await asyncio.to_thread(jobs.second_split_state)},
            "upsampler": jobs.upsampler_fit()}


@app.put("/api/gpus")
async def put_gpus(body: dict[str, Any]) -> dict[str, Any]:
    """Neue Zuordnung speichern ({"image": 1, ...}, Teilangaben genuegen) oder mit
    {"auto": true} zur automatischen Verteilung zurueck. {"vendor": "intel", "index": 0} (seit 1.9.15) nimmt alles auf
    diese Karte; braucht sie eine andere Einrichtung, geht das nur mit POST /api/setup/runtime (409). Laufende Backends
    werden beendet und starten beim naechsten Job auf der neuen Karte -- deshalb nur, wenn gerade nichts rechnet.
    {"second": true|false} (seit 1.16.0): ob die zweite Karte mitrechnet, oder einzeln {"second": {"clips": true, "jobs": true,
    "text": false}} (Teilangaben genügen): clips = Clips parallel (fertige LTX-Clips dekodieren, MiniMax-Clips rechnen), jobs = Bilder,
    Töne und Prompts neben einem langen Auftrag, text = das Sprachmodell liest dort, voice = Sprecherstimmen, split = MOSS-Image auf beiden
    Karten zugleich (beide seit 1.17.0). Das geht jederzeit, ein laufender Auftrag dort wird noch fertig."""
    if set(body) == {"second"}:
        want = body["second"]
        try:
            await asyncio.to_thread(gpu_info.set_second, want if isinstance(want, dict) else bool(want))
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return await get_gpus()
    if jobs.current_job_id():
        raise HTTPException(409, t("Gerade läuft ein Job. Danach noch einmal versuchen.",
                                   "A job is running. Please try again afterwards."))
    want = body.get("vendor")
    card = next((c for c in await asyncio.to_thread(card_change.options)
                 if c["vendor"] == want and c["index"] == (body.get("index") or 0)), None)
    if card is not None and not card["ready"]:
        raise HTTPException(409, t(f"Für {card['name']} muss NVAI-open zuerst umgestellt werden.",
                                   f"NVAI-open has to be switched to {card['name']} first."))
    try:
        new = await asyncio.to_thread(gpu_info.set_assignment, body)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    card_change.refresh()
    if want is not None:
        await asyncio.to_thread(card_change.acknowledge)  # selbst gewählt: die Karten im Rechner sind bekannt
    await asyncio.to_thread(engine.recheck_card)  # Vulkan rechnet auf derselben Karte
    comfy.stop()
    workers = mesh_workers.all_workers()
    for w, runs in zip(workers, await asyncio.gather(*(w.is_running() for w in workers))):  # nacheinander dauerte das 1,2 s je Klick
        if runs:
            await w.unload()
        w.stop()
    return {"assignment": new, "auto": gpu_info.is_auto(),
            "separate_text_backend": gpu_info.separate_text_backend()}


# ------------------------------------------------------------- Remote-GPU

def _remote_local(request: Request) -> None:
    """Anmelden, ändern und umschalten nur vom eigenen Rechner: Dabei gehen Zugangsdaten an NVAI-open."""
    if not _is_local(request.headers, request.client):
        raise HTTPException(403, t("Das geht nur vom eigenen Rechner aus.", "This is only allowed from this computer."))


_REMOTE_STATUS = {"input": 400, "auth": 409, "host_key": 409, "busy": 409, "setup": 409, "provider": 409, "asleep": 409,
                  "resting": 409, "limit": 409}


async def _remote(work: Any) -> Any:
    """RemoteError als Antwort mit Klartext; code sagt der Oberfläche, worum es geht."""
    try:
        return await work
    except remote.RemoteError as exc:
        raise HTTPException(_REMOTE_STATUS.get(exc.code, 502), {"message": str(exc), "code": exc.code}) from exc


@app.get("/api/remote")
async def remote_state() -> dict[str, Any]:
    """Angemeldete Remote-GPUs (seit 1.12.0, remote.py): servers mit Karte, freiem Platz, Preis und Verbindung, active = die
    Kennung der Karte, auf der gerechnet wird (null = dieser PC)."""
    return await asyncio.to_thread(remote.state)


@app.get("/api/remote/key")
async def remote_key(request: Request) -> dict[str, str]:
    """Öffentlicher SSH-Schlüssel dieser Installation, für Anbieter, die ihn statt eines Passworts verlangen."""
    _remote_local(request)
    return {"public_key": await asyncio.to_thread(remote.public_key)}


@app.post("/api/remote")
async def remote_register(request: Request, body: dict[str, Any]) -> dict[str, Any]:
    """Gemieteten Linux-Server mit NVIDIA-Karte anmelden: {"host", "port", "user", "password", "price_h", "name"}. host nimmt
    auch den ganzen SSH-Befehl des Anbieters. Das Passwort wird einmal gebraucht, um den Schlüssel von NVAI-open
    einzutragen, und nie gespeichert; ohne Passwort muss der Server den Schlüssel schon kennen (GET /api/remote/key)."""
    _remote_local(request)
    return await _remote(remote.register(body))


@app.post("/api/remote/{server_id}/check")
async def remote_check(server_id: str) -> dict[str, Any]:
    """Verbinden und Karte, freien Platz und Laufzeit neu lesen. Antwortet er nicht und liegt ein API-Schlüssel vor, sagt der
    Anbieter, ob er angehalten oder eingefroren ist oder einen neuen Port hat."""
    return await _remote(remote_provider.check(server_id))


@app.post("/api/remote/{server_id}/setup")
async def remote_setup_start(request: Request, server_id: str) -> dict[str, Any]:
    """ComfyUI, PyTorch und die Knoten von NVAI-open auf dem Server einrichten (rund 4 GB, unter ~/nvai-remote). Läuft im
    Hintergrund; den Stand zeigt GET /api/remote je Server unter installing."""
    _remote_local(request)
    server = remote.get(server_id) if any(s["id"] == server_id for s in remote.servers()) else None
    if server is None:
        raise HTTPException(404, t("Diese Remote-GPU ist nicht angemeldet.", "This remote GPU is not registered."))
    if not server.get("driver_ok", True):
        raise HTTPException(409, t(f"Der Grafiktreiber des Servers ist zu alt, nötig ist {remote.MIN_DRIVER} oder neuer.",
                                   f"The server's graphics driver is too old; {remote.MIN_DRIVER} or newer is needed."))
    remote_setup.begin(server_id)
    return await asyncio.to_thread(remote.state)


@app.get("/api/remote/{server_id}/auto")
async def remote_auto_plan(server_id: str) -> dict[str, Any]:
    """Vorschlag für „Alles einrichten“: tasks (je Vorhaben das Modell für die Karte des Servers samt Alternativen, Größe, Lizenz
    und Zeit), suggested (vorgewählt, passt auf die Platte), program_gb und free_gb."""
    await _remote(_known_server(server_id))
    return await asyncio.to_thread(remote_auto.plan, server_id)


@app.post("/api/remote/{server_id}/auto")
async def remote_auto_start(request: Request, server_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Alles in einem Zug: ComfyUI und PyTorch auf dem Server, die Modelle {"models": [ids]}, Umschalten und ein Probebild
    („test“: false ohne). Läuft im Hintergrund; Stand in GET /api/remote je Server unter auto. Noch einmal aufgerufen geht es nach
    einem Fehler dort weiter, wo es stehen blieb."""
    _remote_local(request)
    server = await _remote(_known_server(server_id))
    if not server.get("driver_ok", True):
        raise HTTPException(409, t(f"Der Grafiktreiber des Servers ist zu alt, nötig ist {remote.MIN_DRIVER} oder neuer.",
                                   f"The server's graphics driver is too old; {remote.MIN_DRIVER} or newer is needed."))
    remote_auto.begin(server_id, [str(m) for m in body.get("models") or []], body.get("test") is not False)
    return await asyncio.to_thread(remote.state)


@app.delete("/api/remote/{server_id}/auto")
async def remote_auto_stop(request: Request, server_id: str) -> dict[str, Any]:
    """„Alles einrichten“ anhalten; was fertig ist, bleibt auf dem Server. Danach auch: den Hinweis „fertig“ wegräumen."""
    _remote_local(request)
    await _remote(_known_server(server_id))
    await _remote(remote_auto.cancel(server_id))
    return await asyncio.to_thread(remote.state)


async def _others_there(server_id: str) -> int:
    try:
        return await remote_backend.others(server_id) or 0
    except remote.RemoteError:
        return 0  # nicht erreichbar: Dann sagt nur der Anbieter etwas


@app.get("/api/remote/{server_id}/use")
async def remote_use(server_id: str) -> dict[str, int]:
    """others: So viele Läufe rechnet oder reiht dort gerade ein anderes NVAI-open ein (zweiter PC, Mac, jemand aus dem Team). Verbindet,
    wenn nötig."""
    await _remote(_known_server(server_id))
    return {"others": await _others_there(server_id)}


@app.get("/api/remote/{server_id}/power")
async def remote_power_state(server_id: str) -> dict[str, Any]:
    """Beim Anbieter nachsehen, ob der Server läuft (mit API-Schlüssel), und eine neue Adresse übernehmen."""
    server = await _remote(_known_server(server_id))
    if remote_provider.usable(server):
        await _remote(remote_provider.status(server_id))
    return await asyncio.to_thread(remote.state)


@app.put("/api/remote/{server_id}/power")
async def remote_power(request: Request, server_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Den Server beim Anbieter starten ({"on": true}) oder anhalten (false), mit dem API-Schlüssel des Nutzers und nur, wenn er es
    will. Eingefroren wird nie: Trooper.AI sperrt nach drei Starts aus dem Eingefrorenen in drei Stunden für zwölf (409 mit code
    "limit"). Ab dem Start kostet er wieder den vollen Preis, angehalten einen Teil. Anhalten nicht, solange dort etwas rechnet;
    rechnet dort ein anderes NVAI-open, 409 mit code "others", und "force": true hält trotzdem an."""
    _remote_local(request)
    server = await _remote(_known_server(server_id))
    if not remote_provider.usable(server):
        raise HTTPException(409, t("Dafür fehlt der API-Schlüssel deines Anbieters.", "The API key of your provider is missing for this."))
    if body.get("on"):
        await _remote(remote_provider.wake(server_id, asked=True))
        remote_watch.touch(server_id)
        await _remote(remote.check(server_id))
    else:
        if remote_watch.working(server_id):
            raise HTTPException(409, t("Dort rechnet oder lädt gerade noch etwas.", "Something is still computing or downloading there."))
        if not body.get("force") and await _others_there(server_id):
            raise HTTPException(409, {"code": "others", "message": t(
                "Dort rechnet gerade ein anderes NVAI-open. Anhalten bricht dessen Lauf ab.",
                "Another NVAI-open is computing there right now. Stopping cuts off its run.")})
        await _remote(remote_provider.stop(server_id))
    return await asyncio.to_thread(remote.state)


@app.post("/api/remote/{server_id}/keep")
async def remote_keep(request: Request, server_id: str) -> dict[str, Any]:
    """„Noch nicht“: Der Nutzer braucht den Server noch, die Uhr für die Erinnerung beginnt neu."""
    _remote_local(request)
    await _remote(_known_server(server_id))
    remote_watch.touch(server_id)
    return await asyncio.to_thread(remote.state)


@app.put("/api/remote/provider/{provider}/key")
async def remote_provider_key(request: Request, provider: str, body: dict[str, Any]) -> dict[str, Any]:
    """API-Schlüssel des Anbieters {"key": "…"} prüfen und verschlüsselt auf diesem PC merken; leer = vergessen. Damit startet NVAI-open
    den Server für einen Auftrag oder auf Klick und hält ihn auf Klick an. Er geht nur an den Anbieter und steht in keiner Antwort."""
    _remote_local(request)
    await _remote(remote_provider.save_key(provider, str(body.get("key") or "")))
    if body.get("key"):
        for s in remote.servers():
            if s.get("provider") == provider:
                try:
                    await remote_provider.status(s["id"])
                except remote.RemoteError as exc:
                    raise HTTPException(409, {"message": str(exc), "code": exc.code}) from exc
    return await asyncio.to_thread(remote.state)


async def _known_server(server_id: str) -> dict[str, Any]:
    return remote.get(server_id)


async def _ready_server(server_id: str) -> dict[str, Any]:
    server = remote.get(server_id)
    if not remote_setup.ready(server):
        raise remote.RemoteError("setup", t("Der Server ist noch nicht eingerichtet.", "The server is not set up yet."))
    return server


@app.get("/api/remote/{server_id}/models")
async def remote_model_list(server_id: str) -> dict[str, Any]:
    """Modelle, die auf dieser Remote-GPU rechnen können: models wie GET /api/models, aber installed, Empfehlung und Größe für
    ihre Karte, dazu estimates mit den Zeiten dort. Gilt auch, während dieser PC rechnet. Ist der Server angehalten oder nicht
    erreichbar, der Stand vom letzten Mal (seit 1.12.1)."""
    server = await _remote(_ready_server(server_id))
    if not remote_models.known(server_id) and not (server.get("asleep") and remote_models.there(server_id)):
        try:
            await remote_models.refresh(server_id)
        except remote.RemoteError as exc:
            if not remote_models.there(server_id):
                raise HTTPException(_REMOTE_STATUS.get(exc.code, 502), {"message": str(exc), "code": exc.code}) from exc

    def build() -> dict[str, Any]:
        models = [m for m in registry.list_models() if m.remote]
        return {"models": models, "estimates": hardware.estimates(models)}
    with remote.at(server_id):
        return await asyncio.to_thread(build)


@app.get("/api/remote/{server_id}/storage")
async def remote_storage(server_id: str) -> dict[str, Any]:
    """Platte des Servers in GB: total, used, free, davon models, program (ComfyUI und PyTorch von NVAI-open) und rest, dazu
    models, shared und loose mit der Größe je Modell bzw. Datei. Verbindet, wenn nötig."""
    await _remote(_ready_server(server_id))
    return await _remote(remote_models.storage(server_id))


@app.delete("/api/remote/{server_id}/models/{model_id}")
async def remote_model_delete(request: Request, server_id: str, model_id: str) -> DeleteResult:
    """Ein Modell von der Remote-GPU löschen; Dateien, die ein anderes dort braucht, bleiben."""
    _remote_local(request)
    entry = registry.get_entry(model_id)
    if entry is None:
        raise HTTPException(404, t(f"Unbekanntes Modell: {model_id}", f"Unknown model: {model_id}"))
    await _remote(_ready_server(server_id))
    if await _others_there(server_id):
        raise HTTPException(409, {"code": "others", "message": remote_setup.busy_text()})
    with remote.at(server_id):
        if blocking := jobs.model_in_use(model_id):
            raise HTTPException(409, t(f"Modell wird gerade von Job {blocking} benutzt.", f"Model is in use by job {blocking}."))
        await _remote(remote_models.refresh(server_id))
        result = await _remote(asyncio.to_thread(registry.delete, entry, protect_ids=[e["id"] for e in jobs.downloads_to(server_id)]))
    jobs.publish({"type": "models.changed"})
    return DeleteResult(model_id=model_id, **result)


@app.post("/api/remote/{server_id}/files/delete")
async def remote_files_delete(request: Request, server_id: str, body: dict[str, Any]) -> dict[str, float]:
    """Dateien aus loose (GET …/storage) auf dem Server löschen: {"paths": [...]}."""
    _remote_local(request)
    await _remote(_ready_server(server_id))
    freed = await _remote(remote_models.drop_loose(server_id, [str(p) for p in body.get("paths") or []]))
    jobs.publish({"type": "models.changed"})
    return {"freed_gb": freed}


@app.put("/api/remote/active")
async def remote_activate(request: Request, body: dict[str, Any]) -> dict[str, Any]:
    """Wo Bilder, Videos und Musik rechnen: {"id": Kennung einer eingerichteten Remote-GPU} oder {"id": null} für diesen PC.
    Nicht, solange ein Auftrag rechnet."""
    _remote_local(request)
    server_id = body.get("id") or None
    if server_id != remote.active_id():
        if jobs.current_job_id():
            raise HTTPException(409, t("Gerade rechnet ein Auftrag. Danach umschalten.",
                                       "A job is computing right now. Please switch afterwards."))
        await _remote(remote_backend.activate(str(server_id) if server_id else None))
    return await asyncio.to_thread(remote.state)


@app.patch("/api/remote/{server_id}")
async def remote_update(request: Request, server_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Name, Preis, Adresse oder Port ändern (war er eingefroren, vergeben manche Anbieter einen neuen Port). Dazu auto_start (starten,
    wenn ein Auftrag dorthin geht) und remind (erinnern, wenn dort nichts mehr rechnet). Von selbst hält NVAI-open ihn nie an."""
    _remote_local(request)
    return await _remote(remote.update(server_id, body))


@app.delete("/api/remote/{server_id}")
async def remote_forget(request: Request, server_id: str, clean: bool = False) -> dict[str, Any]:
    """Abmelden. Modelle und Schlüssel bleiben auf dem Server, neu anmelden geht dann ohne Passwort. clean=true löscht vorher dort
    ~/nvai-remote samt Modellen und trägt den Schlüssel aus; cleaned sagt, ob das ging. Der Server läuft beim Anbieter weiter und
    kostet weiter, bis er dort angehalten wird. Rechnet er gerade für NVAI-open, geht es erst danach."""
    _remote_local(request)
    if server_id == remote.active_id():
        if jobs.current_job_id():
            raise HTTPException(409, t("Gerade rechnet ein Auftrag. Danach abmelden.",
                                       "A job is computing right now. Please unregister the server afterwards."))
        await _remote(remote_backend.activate(None))  # beendet auch das ComfyUI dort, es belegte sonst weiter die Karte
    return await _remote(remote.forget(server_id, clean))


@app.get("/api/engine")
async def get_engine() -> dict[str, Any]:
    """Rechenweg fuer Bilder und Videos (seit 0.5.35, engine.py): die Wahl (engine, sdcpp_backend), was auf dieser Karte
    angeboten wird (nur Kompatibles), was gerade rechnet (effective) und ein laufender Download des Programms."""
    return await asyncio.to_thread(engine.state)


@app.put("/api/engine")
async def put_engine(body: dict[str, Any]) -> dict[str, Any]:
    """Wahl speichern ({"engine": "auto"|"comfyui"|"sdcpp", "sdcpp_backend": "auto"|"cuda"|"vulkan",
    "minimax_engine": "auto"|"tela"|"comfyui", "vulkan_vram_gb": Zahl|null}, Teilangaben genuegen). Gilt ab dem naechsten
    Auftrag; fehlt das Programm, laedt der Server es (state()["install"]). minimax_engine (seit 1.9.11, tela.py): Rechenweg
    fuer MiniMax H3. vulkan_vram_gb (seit 1.9.15): wie viel Grafikspeicher sd.cpp ueber Vulkan belegen darf, null oder 0 =
    automatisch (state()["vulkan_vram"]["recommended_gb"], aus dem freien Speicher ermittelt). {"install": "tela"} (seit
    1.16.0) laedt tela fuer die zweite Karte, ohne die Wahl fuer die staerkste zu aendern."""
    from . import tela
    if "install" in body:
        if body["install"] != "tela" or not await asyncio.to_thread(tela.card_ok):
            raise HTTPException(400, f"install: {body['install']}")
        if await asyncio.to_thread(engine.missing, "tela") is not None:
            engine.start_install("tela")
            if (engine.missing("tela") or {}).get("loading") is False:
                raise HTTPException(409, t("Gerade lädt schon ein anderes Programm. Danach noch einmal versuchen.",
                                           "Another program is downloading right now. Please try again afterwards."))
        return await asyncio.to_thread(engine.state)
    for key, allowed in (("engine", engine.ENGINES), ("sdcpp_backend", engine.BACKENDS),
                         ("minimax_engine", tela.ENGINES)):
        if body.get(key) is not None and body[key] not in allowed:
            raise HTTPException(400, f"{key}: {body[key]}")
    if "vulkan_vram_gb" in body:
        gb = body["vulkan_vram_gb"]
        if gb is not None and (isinstance(gb, bool) or not isinstance(gb, (int, float)) or not 0 <= gb <= 1024):
            raise HTTPException(400, f"vulkan_vram_gb: {gb}")
        await asyncio.to_thread(engine.set_vulkan_vram, gb)
        if not any(body.get(k) is not None for k in ("engine", "sdcpp_backend", "minimax_engine")):
            return await asyncio.to_thread(engine.state)
    # RX 5000, RX 6500/6400 (seit 0.5.38, gpu.rocm_optional): Der Wechsel zwischen ComfyUI mit ROCm und Vulkan aendert, ob
    # ComfyUI und die Worker auf der Karte oder dem Prozessor rechnen; sie starten danach neu (wie PUT /api/gpus).
    restart = (body.get("engine") is not None and await asyncio.to_thread(gpu_info.rocm_optional) is not None
               and await asyncio.to_thread(engine.rocm_chosen) != await asyncio.to_thread(engine.rocm_chosen, body["engine"]))
    if restart and jobs.current_job_id():
        raise HTTPException(409, t("Gerade läuft ein Job. Danach noch einmal versuchen.",
                                   "A job is running. Please try again afterwards."))
    try:
        state = engine.set_choice(body.get("engine"), body.get("sdcpp_backend"), body.get("minimax_engine"))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if restart:
        comfy.stop()
        for w in mesh_workers.all_workers():
            if await w.is_running():
                await w.unload()
            w.stop()
    return state


@app.post("/api/backend/free")
async def backend_free(body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Gibt den VRAM frei: ComfyUI entladen, Mesh-Worker entladen. {"restart": true} (seit 1.9.11) beendet ComfyUI und
    die Worker-Prozesse ganz, damit der nächste Auftrag frisch startet; läuft gerade ein GPU-Auftrag, geschieht das
    zwischen ihm und dem nächsten (vram_guard: im selben Prozess lagerte Windows auch nach dem Entladen aus)."""
    restart = bool((body or {}).get("restart"))
    await comfy.free_memory()
    freed = ["ComfyUI"]
    for w in mesh_workers.all_workers():
        if await w.is_running():
            await w.unload()
            if restart and w.job is None:
                await asyncio.to_thread(w.stop)
            freed.append(w.name)
    out: dict[str, Any] = {"ok": True, "freed": freed}
    if restart:
        if jobs.current_job_id():
            comfy.restart_pending = True
            out["restart"] = "after_current_job"
        else:
            await comfy.MAIN.shutdown()
            out["restart"] = "done"
    return out


# Vor /api/jobs/{job_id}/cancel: Routen gelten in der Reihenfolge ihrer Deklaration, sonst fing {job_id} „current“ ab
# (404 „Unbekannter Job: current“, der Stopp-Knopf der Kopfzeile brach nie etwas ab)
@app.post("/api/jobs/current/cancel")
async def cancel_current_job() -> dict[str, Any]:
    """Stoppt den laufenden GPU-Job. Downloads bleiben unberuehrt."""
    return await jobs.cancel_current()


@app.post("/api/jobs/{job_id}/cancel")
async def cancel_job(job_id: str) -> dict[str, Any]:
    """Einen Job abbrechen: wartende sofort, laufende Generierung sofort, laufende Downloads
    nach dem aktuellen Datenblock. Fertige Dateien eines Downloads bleiben fuers Fortsetzen."""
    if db.get_job(job_id) is None:
        raise HTTPException(404, t(f"Unbekannter Job: {job_id}", f"Unknown job: {job_id}"))
    return await jobs.cancel_job(job_id)


@app.get("/api/attention")
async def get_attention() -> dict[str, Any]:
    """Schalter für INT8-Attention im Klappmenü der Speicher-Anzeige (seit 1.6.0): radeon (RDNA 3/3.5/4, nur dort
    supported) und images (Qwen-Image, FLUX 3, Krea 2; NVIDIA ab SM 7.5 oder Radeon mit eingeschaltetem Schalter)."""
    from . import attention
    return await asyncio.to_thread(attention.state)


@app.put("/api/attention")
async def put_attention(body: dict[str, Any]) -> dict[str, Any]:
    """{"radeon": bool?, "images": bool?, "headroom": bool?, "kernels": bool?}. Die beiden ersten gelten ab dem nächsten Auftrag, ohne
    Neustart; headroom (Speicherreserve, seit 1.9.5) schreibt comfy_start.json, ComfyUI startet vor dem nächsten
    GPU-Auftrag damit neu (ein laufender rechnet zu Ende). kernels (eigene Rechenkerne auf einer Radeon, seit 1.18.0) ebenso;
    Einschalten prüft sie neu, wenn sie beim letzten Mal nicht bestanden haben."""
    from . import attention, radeon_kernels
    if isinstance(body.get("kernels"), bool):
        if body["kernels"]:
            await asyncio.to_thread(radeon_kernels.reset)
        await asyncio.to_thread(attention.save, kernels=body["kernels"])
        comfy.restart_pending = True
    radeon = body.get("radeon")
    images = body.get("images")
    if isinstance(body.get("headroom"), bool):
        await asyncio.to_thread(comfy.set_headroom, body["headroom"])
    await asyncio.to_thread(attention.save, radeon if isinstance(radeon, bool) else None,
                            images if isinstance(images, bool) else None)
    jobs.publish({"type": "models.changed"})  # Fähigkeiten und Vorwahl der Videomodelle hängen am Radeon-Schalter
    return await asyncio.to_thread(attention.state)


@app.post("/api/jobs/{job_id}/resume", response_model=Job)
async def resume_job(job_id: str) -> Job:
    """Abgebrochenen, abgestürzten oder fehlgeschlagenen Auftrag wieder anstellen (seit 1.6.0): dieselbe ID, dieselben
    Einstellungen, derselbe Seed. Mit Zwischenstand (job.resume.stages) rechnet er nach der letzten gesicherten Stufe
    weiter, sonst von vorn."""
    if db.get_job(job_id) is None:
        raise HTTPException(404, t(f"Unbekannter Job: {job_id}", f"Unknown job: {job_id}"))
    try:
        return await jobs.resume_job(job_id)
    except jobs.ResumeError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/jobs/{job_id}/dismiss")
async def dismiss_job(job_id: str) -> dict[str, Any]:
    """Unterbrochenen Auftrag nicht fortsetzen (seit 1.6.0): Hinweis weg, Zwischenstände gelöscht, Verlauf bleibt."""
    try:
        return await asyncio.to_thread(jobs.dismiss_job, job_id)
    except jobs.ResumeError as exc:
        raise HTTPException(409, str(exc)) from exc


# ----------------------------------------------------------- Modelle

@app.get("/api/models", response_model=list[ModelInfo])
async def get_models(kind: str | None = None) -> list[ModelInfo]:
    # im Thread: list_models fragt Hugging Face nach gesperrten Repos (bis 8 s je Repo ohne Netz); im Event-Loop stünde
    # solange der ganze Server (Fortschritt, Live-Feed, Abbrechen)
    return await asyncio.to_thread(registry.list_models, kind=kind)


@app.get("/api/settings/hf-token")
async def hf_token_status() -> dict[str, Any]:
    """Ist ein Hugging-Face-Token hinterlegt, und fuer wen? Fuer gated Repos wie FLUX 3."""
    token = registry.hf_token()
    if not token:
        return {"logged_in": False, "name": None}
    try:
        from huggingface_hub import whoami
        info = await asyncio.to_thread(whoami, token)
        return {"logged_in": True, "name": info.get("name")}
    except Exception:   # Netz weg oder Token ungueltig -- beides ist hier keine Ausnahme
        return {"logged_in": True, "name": None}


@app.post("/api/settings/hf-token")
async def set_hf_token(request: Request, body: dict[str, str]) -> dict[str, Any]:
    """Prueft den Token bei Hugging Face und speichert ihn wie `hf auth login`.
    Nur vom eigenen Rechner -- ein Token ist ein Geheimnis des Nutzers."""
    if not _is_local(request.headers, request.client):
        raise HTTPException(403, t("Den Token nur am eigenen Rechner eintragen.", "Enter the token on this computer only."))
    token = (body.get("token") or "").strip()
    from huggingface_hub import login, whoami
    try:
        info = await asyncio.to_thread(whoami, token)
    except Exception as e:
        raise HTTPException(400, t("Hugging Face lehnt den Token ab.", "Hugging Face rejected the token.")) from e
    await asyncio.to_thread(login, token=token, add_to_git_credential=False,
                            skip_if_logged_in=False)
    return {"logged_in": True, "name": info.get("name")}


@app.delete("/api/settings/hf-token")
async def delete_hf_token(request: Request) -> dict[str, Any]:
    if not _is_local(request.headers, request.client):
        raise HTTPException(403, t("Nur vom eigenen Rechner.", "Only from this computer."))
    from huggingface_hub import logout
    try:
        await asyncio.to_thread(logout)
    except Exception:   # war gar keiner gespeichert
        pass
    return {"logged_in": bool(registry.hf_token()), "name": None}


@app.get("/api/settings/civitai")
async def civitai_status() -> dict[str, Any]:
    """Ist ein Civitai-API-Schluessel hinterlegt, und fuer wen?"""
    token = registry.civitai_token()
    if not token:
        return {"logged_in": False, "name": None}
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.get("https://civitai.com/api/v1/me", headers={"Authorization": f"Bearer {token}"})
        name = r.json().get("username") if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        name = None
    return {"logged_in": True, "name": name}


@app.post("/api/settings/civitai")
async def set_civitai_token(request: Request, body: dict[str, str]) -> dict[str, Any]:
    """Prueft den Schluessel bei Civitai und legt ihn im Datenordner ab. Nur vom eigenen Rechner."""
    if not _is_local(request.headers, request.client):
        raise HTTPException(403, t("Den Schlüssel nur am eigenen Rechner eintragen.", "Enter the key on this computer only."))
    token = (body.get("token") or "").strip()
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.get("https://civitai.com/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    except httpx.HTTPError as e:
        raise HTTPException(502, t(f"Civitai nicht erreichbar: {e}", f"Civitai not reachable: {e}")) from e
    if r.status_code != 200 or not token:
        raise HTTPException(400, t("Civitai lehnt den Schlüssel ab.", "Civitai rejected the key."))
    path = config.DATA_DIR / "civitai_token"
    path.write_text(token, encoding="utf-8")
    return {"logged_in": True, "name": r.json().get("username")}


@app.delete("/api/settings/civitai")
async def delete_civitai_token(request: Request) -> dict[str, Any]:
    if not _is_local(request.headers, request.client):
        raise HTTPException(403, t("Nur vom eigenen Rechner.", "Only from this computer."))
    (config.DATA_DIR / "civitai_token").unlink(missing_ok=True)
    return {"logged_in": bool(registry.civitai_token()), "name": None}


@app.get("/api/civitai/search")
async def civitai_search(q: str = "", lora_base: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
    """LoRAs auf Civitai, mit Basis, Trigger-Woertern und passenden Katalogmodellen."""
    try:
        return await civitai.search(q, lora_base, min(max(limit, 1), 50))
    except httpx.HTTPError as e:
        raise HTTPException(502, t(f"Civitai nicht erreichbar: {e}", f"Civitai not reachable: {e}")) from e


@app.get("/api/civitai/check")
async def civitai_check(url: str, base_model: str = "") -> dict[str, Any]:
    """Prueft eine Civitai-LoRA vor dem Laden (mit Schluessel am Dateikopf)."""
    return await civitai.check(url, base_model)


@app.get("/api/models/search")
async def search_models(q: str, limit: int = 20, kind: str | None = None) -> list[dict[str, Any]]:
    """Weitere Modelle auf Hugging Face -- Repos samt Checkpoint-Dateien. kind=lora sucht nur LoRAs."""
    try:
        return await hfsearch.search(q, min(max(limit, 1), 50), lora_only=kind == "lora")
    except httpx.HTTPError as e:
        raise HTTPException(502, t(f"Hugging Face nicht erreichbar: {e}", f"Hugging Face not reachable: {e}")) from e


@app.get("/api/models/inspect")
async def inspect_model(repo: str, file: str) -> dict[str, Any]:
    """Prueft eine Datei vor dem Laden: Architektur aus dem safetensors-Kopf, Groesse."""
    return await hfsearch.inspect(repo, file)


def _own_from_repo(req: DownloadRequest) -> dict[str, Any]:
    """Diffusionsmodell aus einem Repo, das mit Text-Encoder, VAE und Ablauf eines Katalogmodells rechnet (seit 1.15.0)"""
    base = registry.get_entry(req.based_on or "")
    if base is None or base.get("workflow") not in arch.WORKFLOWS or base.get("custom"):
        raise HTTPException(400, t(f"Unbekanntes Modell: {req.based_on}", f"Unknown model: {req.based_on}"))
    pair = base["workflow"] in ("wan22_t2v", "wan22_i2v")
    if pair and not req.second:
        raise HTTPException(400, t("Wan 2.2 A14B braucht beide Dateien (High- und Low-Noise).", "Wan 2.2 A14B needs both files (high and low noise)."))
    files = []
    for name in [req.file, req.second] if pair else [req.file]:
        # Eigener Zielname: Viele Repos nennen ihre Datei gleich („model.safetensors“), im Modellordner lägen sie sonst übereinander
        short = Path(str(name)).name
        clash = config.COMFY_MODEL_DIR / "diffusion_models" / short
        generic = len(Path(short).stem) < 12 or clash.exists()
        f: dict[str, Any] = {"repo": req.repo, "file": name, "target": "diffusion_models"}
        if generic:
            f["as"] = f"{registry._slug(str(req.repo).split('/')[-1])}-{short}"
        if pair:
            f["role"] = own_models.noise(short)
        files.append(f)
    return registry.register_own(
        files, name=Path(str(req.file)).stem, kind=base["kind"], family=base["family"], workflow=base["workflow"], based_on=base["id"],
        model_gb=req.size_gb or 0.0, license_=req.license, source_url=f"https://huggingface.co/{req.repo}", precision=arch.by_name(str(req.file)),
        settings=own_models.fast_settings(str(req.file)))


# ------------------------------------------------- eigene Modelle auf diesem PC (seit 1.15.0, own_models.py)

@app.post("/api/models/own/look")
async def look_at_own_models(req: OwnModelRequest, request: Request) -> dict[str, Any]:
    """Datei oder Ordner auf diesem PC ansehen: Was ist jede Modelldatei, und rechnet sie hier? Liest nur Dateiköpfe."""
    if not _is_local(request.headers, request.client):
        raise HTTPException(403, t("Nur auf diesem PC möglich.", "Only possible on this PC."))
    try:
        with remote.here():  # was auf diesem PC liegt, auch wenn gerade ein Server gewählt ist
            return await asyncio.to_thread(own_models.look, req.path)
    except (ValueError, OSError) as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/models/own/add")
async def add_own_model(req: OwnModelRequest, request: Request) -> dict[str, Any]:
    """Eine Datei auf diesem PC einbinden; sie bleibt, wo sie ist. Fehlen Text-Encoder oder VAE, lädt POST /api/models/download
    mit der model_id sie dazu."""
    if not _is_local(request.headers, request.client):
        raise HTTPException(403, t("Nur auf diesem PC möglich.", "Only possible on this PC."))
    try:
        with remote.here():
            entry = await asyncio.to_thread(own_models.add, req.path)
            there = registry.is_installed(entry)
    except (ValueError, OSError) as e:
        raise HTTPException(400, str(e)) from e
    jobs.publish({"type": "models.changed"})
    # Mit gewähltem Server lädt niemand von selbst mehrere GB hinüber: Das bietet die Karte des Modells an
    return {"model_id": entry["id"], "name": registry.display_name(entry), "kind": entry["kind"], "installed": there or bool(remote.active_id())}


@app.post("/api/models/download", response_model=Job)
async def download_model(req: DownloadRequest) -> Job:
    if req.model_id:
        entry = registry.get_entry(req.model_id)
        if entry is None:
            raise HTTPException(404, t(f"Unbekanntes Modell: {req.model_id}", f"Unknown model: {req.model_id}"))
    elif req.repo and req.file:
        if req.kind == "lora" and req.family not in loras.BASES:
            raise HTTPException(400, t(f"Unbekannte LoRA-Basis: {req.family}", f"Unknown LoRA base: {req.family}"))
        target = "loras" if req.kind == "lora" else req.target
        # nur ein Unterordner des Modellordners (checkpoints, diffusion_models …), kein Pfad nach draußen
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", target or ""):
            raise HTTPException(400, t(f"Ungültiger Zielordner: {target}", f"Invalid target folder: {target}"))
        if req.based_on and req.kind != "lora":
            entry = _own_from_repo(req)
        else:
            entry = registry.register_custom(
                req.repo, req.file, target, req.kind, req.family,
                None if req.kind == "lora" else req.workflow,
                license_=req.license, size_gb=req.size_gb,
                trigger=req.trigger, source_url=req.source_url, url=req.url,
            )
    else:
        raise HTTPException(400, t("model_id oder repo+file erforderlich", "model_id or repo+file required"))
    gone = next((f for f in entry["files"] if f.get("local") and not Path(f["local"]).exists()), None)
    if gone is not None:
        raise HTTPException(400, t(f"Die Datei liegt nicht mehr hier: {gone['local']}", f"The file is no longer here: {gone['local']}"))
    if entry.get("uploaded") and not (req.server_id or remote.active_id()):  # auf eine Remote-GPU geht sie von hier hinüber
        raise HTTPException(400, t(
            "Diese LoRA kam vom Rechner und lässt sich nicht herunterladen. Fehlt die Datei, sie bitte erneut "
            "hinzufügen („Modelle“, „Eigene Dateien einbinden“).",
            "This LoRA came from this computer and cannot be downloaded. If the file is missing, please add it "
            "again (“Models”, “Add your own files”)."))
    if req.server_id:  # auf eine Remote-GPU, auch wenn gerade dieser PC oder eine andere rechnet
        await _remote(_ready_server(req.server_id))
        if entry.get("kind") in registry.LOCAL_KINDS or not all(remote_models.rel(f) for f in entry["files"]):
            raise HTTPException(400, t(f"„{registry.display_name(entry)}“ rechnet immer auf diesem PC.",
                                       f"“{registry.display_name(entry)}” always computes on this PC."))
    # dorthin, wo die Modellliste es zeigt: Ton kann auf diesem PC rechnen, auch wenn ein Server gewählt ist
    with remote.at(req.server_id or (remote.active_id() if registry.runs_remote(entry) else None)):
        return await jobs.submit(
            "download", {"entry": entry, "name": registry.display_name(entry), "clean": req.clean}
        )


@app.delete("/api/models/{model_id}", response_model=DeleteResult)
async def delete_model(model_id: str, forget: bool = False) -> DeleteResult:
    """Loescht die Modelldateien. `forget=true` entfernt zusaetzlich einen
    selbst hinzugefuegten Katalogeintrag."""
    entry = registry.get_entry(model_id)
    if entry is None:
        raise HTTPException(404, t(f"Unbekanntes Modell: {model_id}", f"Unknown model: {model_id}"))
    # Nur ein Job, der genau dieses Modell benutzt, darf blockieren.
    blocking = jobs.model_in_use(model_id)
    if blocking:
        raise HTTPException(409, t(f"Modell wird gerade von Job {blocking} benutzt.", f"Model is in use by job {blocking}."))

    # Dateien, die ein laufender Download gerade braucht, bleiben unangetastet.
    on_server = registry.runs_remote(entry)
    result = await asyncio.to_thread(registry.delete, entry, protect_ids=jobs.models_downloading())
    # Eine LoRA vom Rechner laesst sich nicht neu laden: ist ihre Datei weg, geht auch der Eintrag.
    # Ein eigenes Modell bleibt auf der Platte (registry.delete rührt es nicht an), hier geht nur der Eintrag.
    local = any(f.get("local") for f in entry["files"])
    # Auf einer Remote-GPU geht nur ihre Kopie: Die Datei auf diesem PC bleibt, also auch der Eintrag.
    if entry.get("custom") and (forget or (not on_server and (local or (entry.get("uploaded") and not result["failed"])))):
        registry.remove_custom(model_id)
    if entry.get("kind") == "lora" or local:
        jobs.publish({"type": "models.changed"})
    return DeleteResult(model_id=model_id, **result)


# ------------------------------------------------------- eigene LoRA-Dateien (seit 0.5.24)
#
# Reddit-Frage 12.11.2026: „Is there any way to use the Loras you trained locally“. Ablauf der Weboberflaeche:
# erst nur den Dateikopf pruefen (inspect), der Nutzer bestaetigt oder waehlt die Zuordnung, dann die Datei hochladen.

_UPLOAD_BLOCK = 8 * 1024 * 1024   # so viel sammeln, bevor im Thread geschrieben wird


async def _limited_body(request: Request, limit: int) -> bytes:
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise HTTPException(413, t("Zu groß für einen Dateikopf.", "Too large for a file header."))
    return bytes(data)


@app.post("/api/loras/inspect", response_model=LoraCheck)
async def lora_inspect(request: Request, file_name: str = "") -> LoraCheck:
    """Prueft eine LoRA-Datei vor dem Hochladen: Basis, passende Modelle, Trigger-Woerter. Der Koerper ist nur der
    Anfang der Datei, 8 Byte Kopflaenge und der safetensors-Kopf; die Weboberflaeche schneidet ihn aus der Datei."""
    try:
        if file_name:
            loras.file_name(file_name)
        header = loras.header_from_bytes(await _limited_body(request, loras.HEADER_LIMIT + 8))
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return LoraCheck(**await asyncio.to_thread(registry.inspect_lora, header, file_name))


def _write_block(fh: Any, digest: Any, block: bytes) -> None:
    fh.write(block)
    digest.update(block)


@app.post("/api/loras/upload", response_model=LoraUploadResult)
async def lora_upload(request: Request, file_name: str, family: str = "", name: str = "", trigger: str = "",
                      expert: str = "") -> LoraUploadResult:
    """Eigene LoRA-Datei (etwa selbst trainiert) nach models/loras/ legen und in den Katalog aufnehmen.

    Der Koerper ist die Datei selbst (application/octet-stream), die Angaben stehen in der Adresse: family =
    LoRA-Basis, also unter welchen Modellen sie erscheint (leer = wie am Dateikopf erkannt), name, trigger, bei
    Wan 2.2 A14B expert (high, low, both; leer = nach dem Dateinamen). Nur vollstaendige .safetensors-LoRAs; die
    gleiche Datei ein zweites Mal legt keine Kopie an, sie bekommt nur die neuen Angaben."""
    try:
        target = loras.file_name(file_name)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    if family and family not in loras.BASES:
        raise HTTPException(400, t(f"Unbekannte LoRA-Basis: {family}", f"Unknown LoRA base: {family}"))
    if expert and expert not in loras.EXPERTS:
        raise HTTPException(400, t(f"Unbekannter Experte: {expert} (high, low oder both)",
                                   f"Unknown expert: {expert} (high, low or both)"))
    folder = registry.lora_dir()
    folder.mkdir(parents=True, exist_ok=True)
    length = int(request.headers.get("content-length") or 0)
    free = shutil.disk_usage(folder).free
    if length and length > free - 256 * 1024**2:
        raise HTTPException(507, t(f"Zu wenig Platz in {folder}: {free / 1e9:.1f} GB frei, die Datei hat "
                                   f"{length / 1e9:.2f} GB.",
                                   f"Not enough space in {folder}: {free / 1e9:.1f} GB free, the file has "
                                   f"{length / 1e9:.2f} GB."))
    part = folder / f".{db.new_id('upl')}.part"
    digest = hashlib.sha256()
    size = 0
    try:
        fh = open(part, "wb")
        try:
            block = bytearray()
            async for chunk in request.stream():
                block += chunk
                if len(block) >= _UPLOAD_BLOCK:
                    await asyncio.to_thread(_write_block, fh, digest, bytes(block))
                    size += len(block)
                    block.clear()
            if block:
                await asyncio.to_thread(_write_block, fh, digest, bytes(block))
                size += len(block)
        except ClientDisconnect:   # abgebrochen (Knopf oder Seite zu): Teildatei weg, keine Fehlerspur im Log
            raise HTTPException(400, t("Hochladen abgebrochen.", "Upload cancelled.")) from None
        finally:
            fh.close()
        try:
            header = await asyncio.to_thread(loras.verify_file, part)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        check = await asyncio.to_thread(registry.inspect_lora, header, target)
        if not check["lora"]:
            raise HTTPException(400, check["verdict"])
        chosen = family or check["family"]
        if not chosen:
            raise HTTPException(400, t(
                f"{check['verdict']} Zuordnung mit family angeben: {', '.join(loras.BASES)}.",
                f"{check['verdict']} Give the assignment as family: {', '.join(loras.BASES)}."))
        if not registry.lora_models(chosen):
            raise HTTPException(400, registry.no_model_for(chosen))
        entry, existing = await asyncio.to_thread(
            registry.add_upload, part, target, chosen, name or check["name"], trigger or check["trigger"],
            expert, size, digest.hexdigest())
    finally:
        part.unlink(missing_ok=True)
    warning = ""
    if check["family"] and check["family"] != chosen:
        detected, given = (loras.BASES.get(b, b) for b in (check["family"], chosen))
        warning = t(f"Der Dateikopf passt zu {detected}, zugeordnet ist {given}. Passt eine LoRA nicht zum Modell, "
                    "wirkt sie meist gar nicht.",
                    f"The file header fits {detected}, it is assigned to {given}. A LoRA that does not fit the "
                    "model usually has no effect at all.")
    jobs.publish({"type": "models.changed"})
    return LoraUploadResult(model=await asyncio.to_thread(registry.to_info, entry), existing=existing,
                            warning=warning)


@app.put("/api/loras/{model_id}", response_model=ModelInfo)
async def lora_update(model_id: str, req: LoraUpdate) -> ModelInfo:
    """Zuordnung einer LoRA aus dem Nutzer-Katalog aendern (hochgeladen, Hugging Face, Civitai): family = unter
    welchen Modellen sie erscheint, dazu trigger, name und bei Wan 2.2 A14B expert."""
    try:
        entry = await asyncio.to_thread(registry.update_lora, model_id, req.family, req.trigger, req.name,
                                        req.expert)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    jobs.publish({"type": "models.changed"})
    return await asyncio.to_thread(registry.to_info, entry)


@app.post("/api/downloads/cancel")
async def cancel_downloads() -> dict[str, Any]:
    """Bricht alle wartenden und den laufenden Download ab (je Job: POST /api/jobs/{id}/cancel)."""
    cancelled, running = [], None
    for job in db.list_jobs(limit=100000, kind="download", active=True):
        if job.kind != "download" or job.status not in ("queued", "running"):
            continue
        await jobs.cancel_job(job.id)
        cancelled.append(job.id)
        if job.status == "running":
            running = job.id
    return {
        "ok": True, "cancelled": len(cancelled), "was_running": running,
        "note": t("Der laufende Download endet nach dem aktuellen Datenblock; fertige Dateien bleiben, "
                  "„Fortsetzen“ lädt nur, was fehlt.",
                  "The running download stops after the current block; finished files stay, and "
                  "“Resume” downloads only what is missing."),
    }


@app.post("/api/models/cleanup")
async def cleanup_partial() -> dict[str, Any]:
    """Loescht unvollstaendige Modellinstallationen samt Fragmenten und HF-Cache."""
    # eigener Faden: Die Modellliste fragt für gesperrte Modelle Hugging Face und stand ohne Netz bis zu 10 s, der ganze
    # Server mit ihr
    return await asyncio.to_thread(_cleanup_partial, list(jobs.models_downloading()))


def _cleanup_partial(active: list[str]) -> dict[str, Any]:
    cleaned = []
    for info in registry.list_models():
        if not info.partially_installed or info.id in active:
            continue
        entry = registry.get_entry(info.id)
        if entry is None:
            continue
        # Nur melden, was wirklich weg ist -- frueher stand hier die Groesse aller vorhandenen
        # Dateien, auch der geteilten, die gar nicht geloescht werden.
        # Dateien laufender Downloads zählen nicht (seit 1.8.1): Ein Modell, das sich Text-Encoder und VAE mit einem
        # gerade ladenden teilt, galt sonst als unvollständig, und das Aufräumen löschte die fertigen Dateien
        shared = registry.installed_files() | registry.in_use_snapshot(entry["id"], active)
        leftovers = registry.own_leftovers(entry, shared)
        size = sum(p.stat().st_size for p in leftovers if p.is_file())
        removed = registry.clean_partial(entry, protect_ids=active)
        gone = sum(p.stat().st_size for p in leftovers if p.is_file())
        if removed:
            cleaned.append({"model_id": info.id, "name": info.name,
                            "removed_items": removed, "freed_gb": round((size - gone) / 1024**3, 2)})
    return {"ok": True, "cleaned": cleaned,
            "freed_gb": round(sum(c["freed_gb"] for c in cleaned), 2)}


@app.post("/api/models/{model_id}/favorite")
async def toggle_favorite(model_id: str, payload: dict[str, bool] | None = None) -> dict[str, Any]:
    """Setzt oder entfernt die Favoriten-Markierung. Ohne Rumpf wird umgeschaltet."""
    if registry.get_entry(model_id) is None:
        raise HTTPException(404, t(f"Unbekanntes Modell: {model_id}", f"Unknown model: {model_id}"))
    value = (payload or {}).get("favorite")
    if value is None:
        value = model_id not in registry.get_favorites()
    return {"model_id": model_id, "favorite": registry.set_favorite(model_id, bool(value))}


@app.post("/api/models/{model_id}/license")
async def confirm_license(model_id: str, payload: dict[str, bool] | None = None) -> dict[str, Any]:
    """Der Nutzer bestätigt (confirmed: true) oder widerruft eine eigene Genehmigung für die Lizenz des Modells. Nur für
    Modelle mit harter Lizenzgrenze (license_badge); gilt für alle Modelle mit derselben Lizenz."""
    entry = registry.get_entry(model_id)
    if entry is None:
        raise HTTPException(404, t(f"Unbekanntes Modell: {model_id}", f"Unknown model: {model_id}"))
    if not entry.get("license_badge"):
        raise HTTPException(400, t("Für dieses Modell gibt es keine Genehmigung zu bestätigen.",
                                   "There is no permission to confirm for this model."))
    confirmed = registry.set_license(entry["license"], bool((payload or {}).get("confirmed")))
    return {"model_id": model_id, "license": entry["license"], "confirmed": confirmed}


@app.post("/api/models/active")
async def set_active(payload: dict[str, str]) -> dict[str, Any]:
    model_id = payload.get("model_id", "")
    entry = registry.get_entry(model_id)
    if entry is None:
        raise HTTPException(404, t(f"Unbekanntes Modell: {model_id}", f"Unknown model: {model_id}"))
    # Ein Modell, dessen Download läuft oder wartet, darf schon gewählt werden (seit 1.8.2, Einrichtungsassistent):
    # get_active_model nimmt bis zum Ende des Downloads ein lauffähiges anderes. Vorher brach der Assistent mit 409 ab.
    # Es zählt nur der Rechner, für den gewählt wird: Ein Download auf die Remote-GPU macht es hier nicht verfügbar
    loading = jobs.downloads_to(remote.active_id() if registry.runs_remote(entry) else None)
    if not registry.is_installed(entry) and all(e["id"] != model_id for e in loading):
        if registry.runs_remote(entry):
            server = remote.active() or {}
            name = registry.display_name(entry)
            raise HTTPException(409, t(f"„{name}“ liegt nicht auf „{server.get('name')}“, wo gerade gerechnet wird. Lade es dort oder wähle „Dieser PC“.",
                                       f"“{name}” is not on “{server.get('name')}”, which computes right now. Download it there or choose “This PC”."))
        raise HTTPException(409, t(f"Modell '{model_id}' ist nicht vollständig heruntergeladen", f"Model '{model_id}' is not fully downloaded"))
    kind = registry.set_active_model(model_id)
    return {"active_model": model_id, "kind": kind}


@app.get("/api/models/checkpoints")
async def comfy_checkpoints() -> dict[str, Any]:
    """Was ComfyUI wirklich sieht -- hilfreich bei 'Modell da, aber nicht nutzbar'."""
    return {"checkpoints": await comfy.list_checkpoints()}


# --------------------------------------------------------- Generieren

async def _gpu_free(ignore_busy_gpu: bool = False) -> None:
    """Für lange GPU-Aufträge ohne eigenes Feld (seit 1.9.16, Depends): ?ignore_busy_gpu=true rechnet trotzdem."""
    await _require_free_gpu(ignore_busy_gpu)


def _job_params(req: Any) -> dict[str, Any]:
    """Parameter eines Auftrags. Mit project_id kommen die Ergebnisse gleich in den Ordner des Studio-Projekts statt in
    den Verlauf (seit 0.5.15): Der Auftrag traegt dann studio_project wie die des Studios, jobs.place_assets legt die
    Dateien vor job.done dorthin. Unbekanntes Projekt: 404 (studio.NotFound)."""
    params = req.model_dump()
    pid = params.pop("project_id", None)
    if pid:
        studio.load(pid)
        params["studio_project"] = pid
    return params


@app.post("/api/generate/image", response_model=Job)
async def generate_image(req: GenerateImageRequest) -> Job:
    params = _job_params(req)
    await asyncio.to_thread(preselect.fill, "txt2img", params)
    return await jobs.submit("txt2img", params)


@app.post("/api/image/restore", response_model=Job)
async def restore_image(req: RestoreImageRequest) -> Job:
    """Foto restaurieren: Schaeden entfernen, einfaerben, schaerfen (jobs._restore)."""
    if db.get_asset(req.image_asset_id) is None:
        raise HTTPException(404, t(f"Foto nicht gefunden: {req.image_asset_id}",
                                   f"Photo not found: {req.image_asset_id}"))
    if not (req.repair or req.colorize or req.sharpen):
        raise HTTPException(422, t("Bitte mindestens einen Schritt wählen: Schäden entfernen, Einfärben oder "
                                   "Schärfen.", "Please choose at least one step: remove damage, colorize or "
                                   "sharpen."))
    return await jobs.submit("restore", _job_params(req))


@app.post("/api/video/reference-stills")
async def video_reference_stills(body: dict[str, Any]) -> dict[str, Any]:
    """Standbilder aus einem Video als Referenzbilder (seit 1.9.14): asset_id (Video, auch hochgeladen), count (1–9,
    Vorgabe 4), project_id (optional: Ablage im Projektordner). Wählt Bilder mit gut sichtbarem, scharfem Gesicht,
    verschieden in Zeit, Kopfdrehung und Ausschnitt, ohne Gesicht die schärfsten (nur CPU, video_stills). Für MiniMax H3
    Referenz: Aussehen aus dem Video, Bewegung aus dem Prompt (das Vorlagenvideo <Video 1> gibt dagegen die Bewegung
    vor). Antwort: assets (neue Bilder, das beste frontale zuerst), stills (Zeit, Augenabstand, Kopfdrehung je Bild)."""
    try:
        return await asyncio.to_thread(video_stills.reference_stills, str(body.get("asset_id") or ""),
                                       int(body.get("count") or video_stills.DEFAULT_COUNT),
                                       str(body.get("project_id") or "") or None)
    except video_stills.StillsError as e:
        raise HTTPException(422, str(e)) from e


@app.post("/api/video/finalize", response_model=Job)
async def finalize_video(req: FinalizeVideoRequest) -> Job:
    """Finalisieren (finalize.py). Aus einem Entwurf (seit 1.10.0, draft=true) wird der fertige Clip, gerechnet ab seiner ersten
    Stufe: LTX-2.5 und MiniMax H3. Ein fertiger Clip von MiniMax H3 („Bestes Bild“, seit 1.9.15) bekommt nur den zweiten
    Durchgang neu, mit den vollen Stufen von NVIDIAs Refiner, Lippen und Augen aus dem Clip."""
    asset = db.get_asset(req.asset_id)
    if asset is None:
        raise HTTPException(404, t(f"Video nicht gefunden: {req.asset_id}", f"Video not found: {req.asset_id}"))
    why = finalize.problem(asset)
    if why:
        raise HTTPException(409, why)
    with contextlib.nullcontext() if drafts.is_draft(asset) else remote.here():  # MiniMax finalisiert immer auf diesem PC
        await _require_free_gpu(req.ignore_busy_gpu)
    params = _job_params(req)
    for k in ("ignore_busy_gpu", "asset_id"):
        params.pop(k, None)
    return await finalize.submit(asset, **params)


@app.post("/api/video/upscale", response_model=Job, dependencies=[Depends(_gpu_free)])
async def upscale_video(req: UpscaleVideoRequest) -> Job:
    """Video hochskalieren (seit 0.5.23): RelayVSR verdoppelt Breite und Hoehe, Ton und Bildrate bleiben
    (jobs._video_upscale)."""
    asset = db.get_asset(req.asset_id)
    # auch ein hochgeladenes Video (Art „upload“): so lädt es das MCP-Werkzeug mit video_path hoch
    if asset is None or not (asset.kind == "video" or (
            asset.kind == "upload" and comfy.kind_for(Path(asset.filename)) == "video")):
        raise HTTPException(404, t(f"Video nicht gefunden: {req.asset_id}", f"Video not found: {req.asset_id}"))
    model_id = req.model_id or registry.get_active_model("video_upscale")
    entry = registry.get_entry(model_id) if model_id else None
    if entry is None or entry.get("kind") != "video_upscale" or not registry.is_installed(entry):
        raise HTTPException(409, t("Zum Hochskalieren fehlt RelayVSR: unter „Modelle“ laden (5,3 GB).",
                                   "Upscaling needs RelayVSR: download it under “Models” (5.3 GB)."))
    # Der Prompt des Quellvideos, damit der Verlauf den Auftrag auch ohne Ergebnis (Fehler) zuordnen kann.
    return await jobs.submit("video_upscale", {**_job_params(req), "prompt": asset.prompt or ""})


@app.post("/api/generate/talking-photo", response_model=Job, dependencies=[Depends(_gpu_free)])
async def generate_talking_photo(req: TalkingPhotoRequest) -> Job:
    """Sprechendes Foto (seit 1.8.0, jobs._talking_photo): ein Porträt spricht eine Aufnahme oder einen Text."""
    image = db.get_asset(req.image_asset_id)
    if image is None or comfy.kind_for(Path(image.filename)) != "image":
        raise HTTPException(404, t(f"Foto nicht gefunden: {req.image_asset_id}", f"Photo not found: {req.image_asset_id}"))
    if req.audio_asset_id:
        if db.get_asset(req.audio_asset_id) is None:
            raise HTTPException(404, t(f"Aufnahme nicht gefunden: {req.audio_asset_id}",
                                       f"Recording not found: {req.audio_asset_id}"))
    elif not req.text.strip():
        raise HTTPException(422, t("Es fehlt, was das Foto sagt: audio_asset_id oder text.",
                                   "Missing what the photo says: audio_asset_id or text."))
    else:
        # Mit Text spricht erst die Sprecherstimme: seit 1.8.1 vorab geprüft wie /api/generate/speech (vorher scheiterte
        # der Auftrag erst nach der Warteschlange)
        _check_speech(req.language, req.speech_model_id, req.voice_asset_id, req.voice, req.accent)
    from . import talkinghead
    photo = db.asset_file(image.filename)
    if photo is None or not talkinghead.photo_readable(photo):
        raise HTTPException(422, talkinghead.unreadable_photo())
    model_id = req.model_id or registry.get_active_model("talking_photo")
    entry = registry.get_entry(model_id) if model_id else None
    if entry is None or entry.get("kind") != "talking_photo" or not registry.is_installed(entry):
        raise HTTPException(409, t("Für das sprechende Foto fehlt TalkingHead: unter „Modelle“ laden (0,4 GB).",
                                   "The talking photo needs TalkingHead: download it under “Models” (0.4 GB)."))
    return await jobs.submit("talking_photo", {**_job_params(req), "prompt": req.text or ""})


@app.post("/api/generate/singing", response_model=Job)
async def generate_singing(req: SingingRequest, ignore_busy_gpu: bool = False) -> Job:
    """Gesang mit deiner Stimme (seit 1.11.0, singing.py): ein Lied, neu gesungen mit der Stimme einer Aufnahme. Ist die GPU
    belegt, 409 gpu_busy (?ignore_busy_gpu=true rechnet trotzdem); nicht, wenn nur neu zu mischen ist."""
    from . import singing, voices
    song, voice = db.get_asset(req.song_asset_id), db.get_asset(req.voice_asset_id)
    if song is None or song.kind not in ("audio", "video", "upload"):
        raise HTTPException(404, t(f"Lied nicht gefunden: {req.song_asset_id}", f"Song not found: {req.song_asset_id}"))
    if voice is None or voice.kind not in ("audio", "video", "upload"):
        raise HTTPException(404, t(f"Stimme nicht gefunden: {req.voice_asset_id}", f"Voice not found: {req.voice_asset_id}"))
    if req.end_s is not None and req.end_s - req.start_s < singing.MIN_SECONDS:
        raise HTTPException(422, t("Der Abschnitt muss mindestens 3 s lang sein.", "The section must be at least 3 s long."))
    state = await asyncio.to_thread(singing.needs)
    if not state["ready"]:
        raise HTTPException(409, t(f"Für den Gesang fehlt noch das Modell ({state['missing_gb']:g} GB): unter „Generieren“, „Gesang“ einmal laden.",
                                   f"The singing still needs its model ({state['missing_gb']:g} GB): download it once under “Generate”, "
                                   "“Singing”."))
    if await asyncio.to_thread(singing.needs_gpu, req.model_dump()):
        await _require_free_gpu(ignore_busy_gpu)
    return await jobs.submit("singing", {**_job_params(req), "prompt": f"{singing.song_name(song)} · {voices.name_of(voice)}"})


@app.get("/api/singing")
async def singing_state() -> dict[str, Any]:
    """Ist alles für den Gesang da (ready), sonst wie viel fehlt (missing_gb); laufende Downloads dafür (jobs) und die Grenzen
    je Auftrag."""
    from . import singing
    return {**await asyncio.to_thread(singing.needs), "jobs": await asyncio.to_thread(singing.setup_jobs), "max_seconds": singing.MAX_SECONDS, "min_seconds": singing.MIN_SECONDS,
            "passes": singing.PASSES}


@app.post("/api/singing/setup")
async def singing_setup() -> list[Job]:
    """Das Modell laden: SoulX-Singer samt Mel-Band RoFormer, das Gesang und Begleitung trennt (zusammen 2,1 GB)."""
    from . import singing
    out: list[Job] = await asyncio.to_thread(singing.setup_jobs)
    if not out and not (await asyncio.to_thread(singing.needs))["ready"]:
        out.append(await jobs.submit("download", {"entry": singing.ENTRY, "name": registry.display_name(singing.ENTRY), "clean": False}))
    return out


@app.get("/api/assets/{asset_id}/faces")
async def asset_faces(asset_id: str) -> dict[str, Any]:
    """Gesichter eines Bildes mit Augenabstand (Prüfschritt für Bilder, seit 1.9.1): Kasten, Augenabstand in Pixeln und
    auf 1080 Zeilen umgerechnet, größtes zuerst, dazu die Hinweise (small_face, tight_face, side_faces) und die
    Schwellen. Misst bei Bedarf und merkt es sich (meta.faces)."""
    asset = db.get_asset(asset_id)
    if asset is None:
        raise HTTPException(404, t(f"Asset nicht gefunden: {asset_id}", f"Asset not found: {asset_id}"))
    if not studio._is_image(asset):
        raise HTTPException(422, t("Gesichter misst diese Abfrage nur in Bildern; Videos prüft der Prüfschritt.",
                                   "This only measures faces in images; videos are covered by the take check."))
    faces = studio.image_faces_of(asset) or await asyncio.to_thread(studio.check_image, asset_id)
    if faces is None:
        raise HTTPException(500, t("Die Gesichter ließen sich nicht messen.", "The faces could not be measured."))
    # Räder, Lampen und Blumen, die YuNet mit wenig Sicherheit für ein Gesicht hält, zählen auch hier nicht (seit 1.12.1)
    return {"asset_id": asset_id, **faces, "faces": studio._picture_faces(faces), "flags": studio.image_face_flags(faces),
            "limits": {"small": studio.CHECK_SMALL_FACE, "tight": studio.CHECK_TIGHT_FACE}}


@app.get("/api/assets/{asset_id}/face-photo")
async def asset_face_photo(asset_id: str) -> dict[str, Any]:
    """Originalfoto, aus dem ein Bild oder Video entstand (für „Gesicht nachrechnen“, seit 28.11.2026), rückwärts über
    die Herkunft: Person aus einem Foto, Startbild, Standbild, schon einmal nachgerechnet. photo None = unbekannt (auch,
    wenn das Asset selbst das Foto ist)."""
    if db.get_asset(asset_id) is None:
        raise HTTPException(404, t(f"Asset nicht gefunden: {asset_id}", f"Asset not found: {asset_id}"))
    photo = await asyncio.to_thread(studio._photo_of_asset, asset_id)
    return {"photo": photo if photo != asset_id else None}


@app.post("/api/generate/face-fix", response_model=Job, dependencies=[Depends(_gpu_free)])
async def face_fix_job(req: FaceFixRequest) -> Job:
    """Gesicht nachrechnen (seit 28.11.2026, face_fix.py): Bild oder Video, Originalfoto als Vorlage. Ohne Foto sucht
    der Server es über die Herkunft (studio._photo_of_asset: Person aus einem Foto, Startbild, Standbild)."""
    asset = db.get_asset(req.asset_id)
    if asset is None:
        raise HTTPException(404, t(f"Bild oder Video nicht gefunden: {req.asset_id}",
                                   f"Image or video not found: {req.asset_id}"))
    if req.method == "video":
        # Mit Ton (seit 1.8.7): kein Foto nötig, das Videomodell rechnet aus dem Clip selbst nach
        if asset.kind != "video" and comfy.kind_for(Path(asset.filename)) != "video":
            raise HTTPException(422, t("„Mit Ton nachrechnen“ geht nur bei Videos.",
                                       "“Recompute with sound” only works on videos."))
        return await jobs.submit("face_fix", {**_job_params(req), "prompt": asset.prompt or ""})
    if (asset.meta or {}).get("talking_photo"):
        raise HTTPException(409, studio.talking_face_fix_message())
    # Kleine Gesichter in Bildern (seit 1.9.5): face_fix nimmt unter 30 px Augenabstand die ganze Person statt des
    # Kopfausschnitts (der saß schief, Music Clip e09/e15; 1.9.1–1.9.4 lehnte deshalb ab). Nur winzige bleiben abgelehnt.
    if (small := await asyncio.to_thread(studio.small_face_for_fix, req.asset_id, req.face_index,
                                         req.face_from_left)) is not None \
            and small < studio.FIX_TINY_FACE:
        raise HTTPException(422, studio.small_face_fix_message(small))
    ref_id = req.reference_asset_id or await asyncio.to_thread(studio._photo_of_asset, req.asset_id)
    ref = db.get_asset(ref_id) if ref_id and ref_id != req.asset_id else None
    if ref is None or comfy.kind_for(Path(ref.filename)) != "image":
        raise HTTPException(422, t("Als Vorlage ein Foto der Person wählen (unter „Person aus einem Foto“).",
                                   "Choose a photo of the person as the reference (under “Person from a photo”)."))
    return await jobs.submit("face_fix", {**_job_params(req), "reference_asset_id": ref.id,
                                          "prompt": asset.prompt or ""})


@app.post("/api/generate/video-edit", response_model=Job, dependencies=[Depends(_gpu_free)])
async def video_edit_job(req: VideoEditRequest) -> Job:
    """Im Video tauschen (seit 1.8.7, video_edit.py): restyle, pose_edit oder motion."""
    asset = db.get_asset(req.asset_id)
    if asset is None or (asset.kind != "video" and comfy.kind_for(Path(asset.filename)) != "video"):
        raise HTTPException(422, t("Bitte ein Video wählen.", "Please choose a video."))
    if req.mode in ("restyle", "pose_edit") and not req.instruction.strip():
        raise HTTPException(422, t("Was soll sich ändern? Eine Anweisung fehlt.",
                                   "What should change? An instruction is missing."))
    if req.mode == "motion" and (not req.image_asset_id or db.get_asset(req.image_asset_id) is None):
        raise HTTPException(422, t("Für „Bewegung übernehmen“ ein Foto oder Video der Person wählen.",
                                   "For “Take over the movement”, choose a photo or video of the person."))
    # prompt zeigt die Auftragsleiste; user_prompt ist nur, was der Nutzer selbst für LTX-2.5 geschrieben hat
    return await jobs.submit("video_edit", {**_job_params(req), "user_prompt": req.prompt,
                                            "prompt": req.instruction or req.prompt or asset.prompt or ""})


@app.post("/api/generate/character-sheet", response_model=Job, dependencies=[Depends(_gpu_free)])
async def character_sheet_job(req: CharacterSheetRequest) -> Job:
    """Charakterblatt (seit 1.8.5, character_sheet.py): Nahaufnahme und vier Ansichten einer Figur mit FLUX 3, die
    kleinen Gesichter mit der Nahaufnahme nachgerechnet; als Referenz fürs Video (<Picture 1> …)."""
    if not req.description.strip() and not req.photo_asset_id:
        raise HTTPException(422, t("Beschreibe die Figur (Aussehen, Alter, Haare, Kleidung) oder wähle ein Foto.",
                                   "Describe the character (looks, age, hair, clothing) or choose a photo."))
    if req.photo_asset_id:
        photo = db.get_asset(req.photo_asset_id)
        if photo is None or comfy.kind_for(Path(photo.filename)) != "image":
            raise HTTPException(404, t(f"Foto nicht gefunden: {req.photo_asset_id}",
                                       f"Photo not found: {req.photo_asset_id}"))
    return await jobs.submit("character_sheet", {**_job_params(req), "prompt": req.description})


@app.post("/api/greenscreen/preview")
async def greenscreen_preview(req: GreenscreenRequest, view: str = "composite") -> Response:
    """Startbild aus Greenscreen (seit 1.9.3): Vorschau als JPEG (größte Seite 960), ohne Asset; view=matte zeigt die
    Matte (weiß = Person)."""
    try:
        data = await greenscreen.preview({**req.model_dump(), "view": view})
    except greenscreen.GreenscreenError as e:
        raise HTTPException(422, str(e)) from e
    return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.post("/api/generate/greenscreen", response_model=Job)
async def greenscreen_job(req: GreenscreenRequest) -> Job:
    """Startbild aus Greenscreen (seit 1.9.3, greenscreen.py): Aufnahme freistellen, auf den Hintergrund setzen, Licht
    angleichen; Startbild (PNG) oder das ganze Video mit Ton. Nur CPU (Warteschlange render)."""
    try:
        greenscreen.settings_for(req.model_dump())
    except greenscreen.GreenscreenError as e:
        raise HTTPException(422, str(e)) from e
    src = db.get_asset(req.source_asset_id)
    return await jobs.submit("greenscreen", {**_job_params(req), "prompt": (src.prompt if src else "") or ""})


@app.post("/api/generate/ripple", response_model=Job, dependencies=[Depends(_gpu_free)])
async def ripple_job(req: RippleRequest) -> Job:
    """H3 Ripple (seit 1.9.4, jobs._ripple): ein oder mehrere bearbeitete Bilder eines Clips auf den ganzen Clip
    übertragen, mit MiniMax H3 FL2VA, der Pika-Flex- und der Ripple-LoRA. Bewegung, Timing und Ton bleiben."""
    src = db.get_asset(req.source_asset_id)
    if src is None or comfy.kind_for(Path(src.filename)) != "video":
        raise HTTPException(404, t(f"Video nicht gefunden: {req.source_asset_id}",
                                   f"Video not found: {req.source_asset_id}"))
    for a in req.anchors:
        img = db.get_asset(a.asset_id)
        if img is None or comfy.kind_for(Path(img.filename)) != "image":
            raise HTTPException(422, t(f"Bearbeitetes Bild nicht gefunden: {a.asset_id}",
                                       f"Edited frame not found: {a.asset_id}"))
    return await jobs.submit("ripple", {**_job_params(req), "prompt": src.prompt or ""})


@app.post("/api/generate/text-restore", response_model=Job)
async def text_restore_job(req: TextRestoreRequest) -> Job:
    """Produktdruck wiederherstellen (seit 2.12.2026, text_restore.py): den echten Druck aus einer scharfen Vorlage
    zurück auf ein Video, in dem das Videomodell ihn zerlaufen ließ. Nur CPU (Warteschlange render), neues Video."""
    asset = db.get_asset(req.asset_id)
    if asset is None or not (asset.kind == "video" or (
            asset.kind == "upload" and comfy.kind_for(Path(asset.filename)) == "video")):
        raise HTTPException(404, t(f"Video nicht gefunden: {req.asset_id}", f"Video not found: {req.asset_id}"))
    ref = db.get_asset(req.reference_asset_id)
    if ref is None or comfy.kind_for(Path(ref.filename)) != "image":
        raise HTTPException(422, t("Als Vorlage ein scharfes Bild derselben Produktseite wählen.",
                                   "Choose a sharp picture of the same product side as the reference."))
    if req.mask_asset_id:
        mask = db.get_asset(req.mask_asset_id)
        if mask is None or comfy.kind_for(Path(mask.filename)) != "image":
            raise HTTPException(422, t("Die Maske ist kein Bild.", "The mask is not an image."))
    return await jobs.submit("text_restore", {**_job_params(req), "prompt": asset.prompt or ""})


@app.post("/api/vhs/analyze")
async def vhs_analyze(req: VhsAnalyzeRequest) -> dict[str, Any]:
    """Format, Verflechtung, Halbbild-Reihenfolge und Raender eines digitalisierten Videos, dazu Vorgaben und eine
    grobe Zeitschaetzung (vhs.analyze)."""
    try:
        return await vhs.analyze(req.asset_id)
    except FileNotFoundError:
        raise HTTPException(404, t(f"Video nicht gefunden: {req.asset_id}", f"Video not found: {req.asset_id}"))
    except RuntimeError as exc:
        raise HTTPException(422, str(exc))


@app.post("/api/vhs/process", response_model=Job, dependencies=[Depends(_gpu_free)])
async def vhs_process(req: VhsRequest) -> Job:
    """VHS-Video aufwerten: klassisch (Auftrag vhs_clean) oder mit KI (Auftrag vhs, SeedVR2)."""
    asset = db.get_asset(req.asset_id)
    if asset is None:
        raise HTTPException(404, t(f"Video nicht gefunden: {req.asset_id}", f"Video not found: {req.asset_id}"))
    if req.ai and not any(getattr(m, "installed", False) for m in registry.list_models("upscale")):
        raise HTTPException(409, t("Für die KI fehlt SeedVR2: unter „Modelle“ laden.",
                                   "SeedVR2 is missing for the AI step: download it under “Models”."))
    if req.smooth and not vhs.rife_installed():
        raise HTTPException(409, t("Für „Takt glätten“ fehlt RIFE 4.26 (23 MB): im Reiter VHS oder unter „Modelle“ laden.",
                                   "“Smooth cadence” needs RIFE 4.26 (23 MB): download it in the VHS tab or under “Models”."))
    return await vhs.submit(_job_params(req))


@app.post("/api/generate/audio", response_model=Job)
async def generate_audio(req: GenerateAudioRequest) -> Job:
    p = _job_params(req)
    await asyncio.to_thread(preselect.fill, "txt2audio", p)
    try:
        await asyncio.to_thread(jobs.check_audio_length, p)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return await jobs.submit("txt2audio", p)


def _check_speech(language: str | None, model_id: str | None, voice_asset_id: str | None, voice: str, accent: str = "keep") -> str:
    """Prüft vorab, ob ein Sprachmodell den Auftrag sprechen kann, und gibt seine ID zurück (seit 1.9.8 gewählt nach
    Sprache und Stimme, registry.pick_speech_model: Türkisch und Stimmen aus echten Aufnahmen mit Chatterbox)."""
    clone_meta: dict[str, Any] | None = None
    if voice_asset_id:
        ref = db.get_asset(voice_asset_id)
        if ref is None:
            raise HTTPException(404, t(f"Aufnahme nicht gefunden: {voice_asset_id}",
                                       f"Recording not found: {voice_asset_id}"))
        clone_meta = {**(ref.meta or {}), "model_id": ref.model_id}
    mid = registry.pick_speech_model(language, model_id, clone_meta, bool((voice or "").strip()), accent)
    entry = registry.get_entry(mid) if mid else None
    if entry is None or entry.get("kind") != "speech":
        raise HTTPException(409, t("Kein Sprachmodell installiert. Unter „Modelle“ Qwen3-TTS (Stimme aus einer "
                                   "Beschreibung) oder Chatterbox (Stimme aus einer Aufnahme, 19 Sprachen) laden.",
                                   "No speech model installed. Download Qwen3-TTS (a voice from a description) or "
                                   "Chatterbox (a voice from a recording, 19 languages) under “Models”."))
    lang = (language or "auto").lower()
    if lang != "auto" and lang not in registry.speech_languages(entry):
        raise HTTPException(409, f"{entry['name']}: " + registry.speech_missing_hint(lang))
    if entry.get("family") == "chatterbox" and lang == "auto":
        raise HTTPException(422, t("Chatterbox braucht die Sprache des Textes (language, etwa tr, de oder en).",
                                   "Chatterbox needs the language of the text (language, e.g. tr, de or en)."))
    # Karten ohne CUDA/ROCm sprechen ueber audio.cpp (Vulkan, seit 0.5.35) und brauchen den Worker nicht
    if not audiocpp.handles(entry, "speech") and not mesh_workers.get(entry["workflow"]).is_set_up():
        raise HTTPException(409, mesh_workers.get(entry["workflow"]).setup_hint())
    return mid


@app.post("/api/generate/speech", response_model=Job)
async def generate_speech(req: GenerateSpeechRequest) -> Job:
    """Sprecherstimme (seit 0.5.21): Text zu Sprache mit Qwen3-TTS (Stimme aus einer Beschreibung oder Aufnahme) oder
    seit 1.9.8 Chatterbox (Stimme aus einer Aufnahme in 19 Sprachen, mehrere Takes, der beste zuerst)."""
    model_id = _check_speech(req.language, req.model_id, req.voice_asset_id, req.voice, req.accent)
    params = _job_params(req)
    params["model_id"] = model_id  # die Wahl festhalten: Verlauf und „Wiederholen“ zeigen, welches Modell sprach
    return await jobs.submit("tts", params)


async def _require_free_gpu(ignore: bool) -> None:
    """Vor langen GPU-Aufträgen (seit 1.9.11, gpu_busy.py; Nutzer 19.12.2026: „GPU FREI? AUCH IM STUDIO!!!!!“): Belegt
    ein fremdes Programm die Karte, 409 mit detail = {code: "gpu_busy", message, busy, others}; die Oberfläche fragt
    nach, MCP gibt es an den Agenten weiter. ignore = trotzdem rechnen. Rechnet eine Remote-GPU, ist die Karte in diesem PC
    egal; was immer hier rechnet, prüft in remote.here weiter."""
    if ignore or remote.active():
        return
    state = await asyncio.to_thread(gpu_busy.check, True)
    if not state["free"]:
        raise HTTPException(409, {"code": "gpu_busy", "message": state["text"] + t(
            ". Erst das Programm beenden oder trotzdem rechnen (ignore_busy_gpu).",
            ". Close the program first or compute anyway (ignore_busy_gpu)."),
            "busy": state["busy"], "others": state["others"]})


@app.get("/api/gpu/check")
async def gpu_check(force: bool = True) -> dict[str, Any]:
    """Ist die GPU frei? (seit 1.9.11) Fremde Prozesse mit Last oder Speicher auf der Karte; force=false nimmt das
    Ergebnis der letzten 10 s."""
    return await asyncio.to_thread(gpu_busy.check, force)


@app.post("/api/generate/video", response_model=Job)
async def generate_video(req: GenerateVideoRequest) -> Job:
    await _require_free_gpu(req.ignore_busy_gpu)
    params = _job_params(req)
    params.pop("ignore_busy_gpu", None)
    await asyncio.to_thread(preselect.fill, "txt2video", params)
    return await jobs.submit("txt2video", params)


@app.post("/api/generate/3d", response_model=Job)
async def generate_3d(req: Generate3DRequest) -> Job:
    """Bild zu Mesh. Laeuft in einem eigenen Worker-Prozess, nicht in ComfyUI."""
    if db.get_asset(req.image_asset_id) is None:
        raise HTTPException(404, t(f"Bild-Asset nicht gefunden: {req.image_asset_id}", f"Image asset not found: {req.image_asset_id}"))

    model_id = req.model_id or registry.get_active_model("3d")
    entry = registry.get_entry(model_id) if model_id else None
    if entry is None:
        raise HTTPException(409, t("Kein 3D-Modell installiert.", "No 3D model installed."))
    try:
        worker = mesh_workers.get(entry["workflow"])
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc
    if not worker.is_set_up():
        raise HTTPException(409, worker.setup_hint())
    return await jobs.submit("img23d", req.model_dump())


@app.get("/api/settings/folders")
async def get_folders() -> dict[str, Any]:
    """Daten- und Modellordner, freier Platz, und ob NVAI-open sie selbst setzen kann (Setup)."""
    return await asyncio.to_thread(folders.current)


@app.post("/api/settings/folders/check")
async def check_folder(body: dict[str, str]) -> dict[str, Any]:
    try:
        return await asyncio.to_thread(folders.check, body.get("path", ""))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/settings/folders/browse")
async def browse_folder(body: dict[str, str]) -> dict[str, Any]:
    """Oeffnet den Ordnerdialog von Windows auf diesem Rechner; path ist None bei Abbruch."""
    return {"path": await asyncio.to_thread(folders.browse, body.get("initial"))}


@app.put("/api/settings/folders")
async def put_folders(body: dict[str, str]) -> dict[str, Any]:
    """Neue Ordner speichern (Registry der Setup-Fassung); gelten nach POST /api/restart."""
    try:
        return await asyncio.to_thread(folders.save, body.get("data_dir"), body.get("models_dir"))
    except PermissionError as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/restart")
async def restart() -> dict[str, Any]:
    """Setup-Fassung neu starten (ueber den Starter). Laeuft ein Job, erst danach."""
    if not folders.managed():
        raise HTTPException(409, t("Neustart geht nur bei der installierten Fassung. Bitte NVAI-open selbst neu starten.",
                                   "Restart only works for the installed version. Please restart NVAI-open yourself."))
    # auch ein Export oder eine VHS-Aufbereitung in der eigenen Warteschlange: der Neustart bräche sie ab
    if jobs.current_job_id() or any(j.status == "running" and j.kind in jobs.RENDER_KINDS
                                    for j in db.list_jobs(limit=1000, active=True)):
        raise HTTPException(409, t("Gerade läuft ein Job. Danach noch einmal versuchen.",
                                   "A job is running. Please try again afterwards."))
    folders.restart()
    return {"ok": True}


@app.post("/api/report", response_model=ProblemReport)
async def problem_report(req: ProblemReportRequest) -> dict[str, Any]:
    """Anonymisierter Fehlerbericht: Systemangaben, letzte Auftraege ohne Prompts und die
    Enden der Logs. Die Weboberflaeche bietet ihn zum Herunterladen an und oeffnet ein
    vorausgefuelltes GitHub-Issue; hochgeladen wird hier nichts."""
    return await asyncio.to_thread(report.build, req.description)


@app.post("/api/prompt/expand", response_model=ExpandPromptResult)
async def expand_prompt(req: ExpandPromptRequest) -> ExpandPromptResult:
    """Prompt ausbauen: der Upsampler von FLUX 3 macht aus einer knappen Eingabe eine
    volle Bildbeschreibung -- fuer jedes Bildmodell, nicht nur FLUX 3. Mit target auch
    einen Video-, Ton- oder 3D-Prompt (prompt_targets.py). Nur Text.

    Blockiert bis fertig. Laeuft in der GPU-Queue, wartet also hinter einem laufenden
    Bild. Der Job wird danach geloescht, damit der Verlauf nur Bilder zeigt.
    """
    if jobs.text_writer(req.target) is None:
        raise HTTPException(409, jobs.needs_flux3("„Prompt ausbauen“", "“Expand prompt”"))
    for asset_id in req.reference_asset_ids:
        if db.get_asset(asset_id) is None:
            raise HTTPException(404, t(f"Bild-Asset nicht gefunden: {asset_id}",
                                       f"Image asset not found: {asset_id}"))
    started = time.monotonic()
    limit = 900.0
    job = await jobs.submit("expand_prompt", req.model_dump())
    current = None
    try:
        while True:
            await asyncio.sleep(0.3)
            current = db.get_job(job.id)
            if current is None or current.status in ("done", "error", "cancelled"):
                break
            if time.monotonic() - started > limit:
                # Hat er hinter anderen Auftraegen gewartet, das sagen: sonst wirkt der Upsampler kaputt
                queue = (t("in der Warteschlange", "in the queue") if gpu_info.separate_text_backend()
                         else t("in der Warteschlange der Grafikkarte", "in the GPU queue"))
                waited = ((current.started_at or time.time()) - current.created_at) / 60
                if current.started_at is None:
                    detail = t(f"Prompt ausbauen kam nicht dran: Es hat {limit / 60:.0f} min {queue} hinter anderen "
                               "Aufträgen gewartet. Später noch einmal versuchen.",
                               f"Expanding the prompt did not get its turn: it waited {limit / 60:.0f} min {queue} "
                               "behind other jobs. Please try again later.")
                elif waited >= 1:
                    detail = t(f"Prompt ausbauen dauerte zu lange, davon {waited:.0f} min {queue} hinter anderen "
                               "Aufträgen.",
                               f"Expanding the prompt took too long, {waited:.0f} min of it {queue} behind other "
                               "jobs.")
                else:
                    detail = t("Prompt ausbauen dauerte zu lange.", "Expanding the prompt took too long.")
                raise HTTPException(504, detail)
    finally:
        if not jobs.is_running(job.id):
            db.delete_job(job.id)
    if current is None or current.status != "done" or not current.params.get("expanded"):
        detail = (current.error if current else None) or t("abgebrochen", "cancelled")
        raise HTTPException(500, detail)
    text = current.params["expanded"]
    return ExpandPromptResult(prompt=req.prompt, expanded=text, seconds=round(time.monotonic() - started, 1),
                              facts=card_facts.guess(text) if req.target == "describe" else {})


async def _expand_text(params: dict[str, Any], limit: float = 900.0) -> str:
    """Einen Text-Auftrag des Upsamplers abschicken, warten und den Text zurückgeben (der Auftrag verschwindet danach
    aus dem Verlauf, wie bei /api/prompt/expand)."""
    job = await jobs.submit("expand_prompt", params)
    started = time.monotonic()
    current = None
    try:
        while True:
            await asyncio.sleep(0.3)
            current = db.get_job(job.id)
            if current is None or current.status in ("done", "error", "cancelled"):
                break
            if time.monotonic() - started > limit:
                raise HTTPException(504, t("Das Drehbuch dauerte zu lange (Warteschlange der Grafikkarte?).",
                                           "The storyboard took too long (GPU queue?)."))
    finally:
        if not jobs.is_running(job.id):
            db.delete_job(job.id)
    if current is None or current.status != "done":
        raise HTTPException(500, (current.error if current else None) or t("abgebrochen", "cancelled"))
    return str(current.params.get("expanded") or "")


@app.post("/api/studio/scenario/plan")
async def studio_scenario_plan(req: ScenarioPlanRequest) -> dict[str, Any]:
    """Langes Video aus einem Szenario (seit 1.6.0): Die KI teilt die Handlung in Einstellungen von 3 bis 5 s (Länge,
    Schnitt oder Anschluss, Bild-Prompt, gesprochener Satz). Höchstens vier Anschlüsse hintereinander, dann ein Schnitt
    mit neuem Startbild gegen Drift. Liefert das Modell nichts Lesbares, verteilt es die Sätze (fallback=true). Der
    Assistent im Studio legt daraus die Szenen an. Blockiert bis fertig (je Teil von rund einer Minute 1-3 min)."""
    if jobs.prompt_upsampler() is None:
        raise HTTPException(409, jobs.needs_flux3("Das Drehbuch aus einem Szenario", "The storyboard from a scenario"))
    started = time.monotonic()
    shots: list[dict[str, Any]] = []
    fallback = False
    for part, secs in scenario.parts(req.scenario, req.seconds):
        previous = shots[-1]["prompt"] if shots else ""
        text = await _expand_text({"prompt": scenario.compose(part, secs, req.style, req.character, previous),
                                   "target": "storyboard", "width": 1024, "height": 1024,
                                   "reference_asset_ids": []})
        found = scenario.parse(text)
        if not found:
            found, fallback = scenario.fallback(part, secs), True
        shots.extend(found)  # ein Teil darf an den vorigen anschließen (CONT), normalize prüft die Ketten
    shots = scenario.normalize(shots, req.seconds)
    return {"shots": shots, "seconds": sum(s["seconds"] for s in shots), "fallback": fallback,
            "took_s": round(time.monotonic() - started, 1), "max_continuations": scenario.MAX_CONT}


# --------------------------------------------------------------- Jobs

@app.get("/api/jobs", response_model=list[Job])
async def get_jobs(limit: int = 50, offset: int = 0, exclude: str | None = None, folder: str | None = None,
                   kind: str | None = None, active: bool = False, interrupted: bool = False,
                   asset_kind: str | None = None) -> list[Job]:
    """Neueste zuerst. `exclude=download` laesst Downloads weg (Verlauf, laedt in 50er-Schritten). `folder` (seit
    0.5.15): ohne die Angabe alles samt den Projektordnern des Studios, leer nur der allgemeine Verlauf,
    `Studio/<Name>` die Aufträge mit Dateien in diesem Projektordner. `kind` nur diese Art, `active=true` nur
    wartende und laufende Aufträge (etwa alle offenen Downloads). `interrupted=true` (seit 1.6.0) nur die von einem
    Absturz oder Neustart unterbrochenen, die noch nicht fortgesetzt oder verworfen sind. `asset_kind` (seit 1.9.16):
    nur Aufträge mit Ergebnissen dieser Art (image, video, audio, mesh). Abgebrochene und fehlgeschlagene tragen
    `resume` (Fortsetzen mit Zwischenstand oder Neu starten)."""
    found = db.list_jobs(limit=limit, offset=offset, exclude=exclude, folder=folder, kind=kind, active=active,
                         interrupted=interrupted, asset_kind=asset_kind)
    return [jobs.with_resume(j) for j in found]


@app.get("/api/jobs/{job_id}", response_model=Job)
async def get_job(job_id: str) -> Job:
    job = db.get_job(job_id)
    if job is None:
        raise HTTPException(404, t("Job nicht gefunden", "Job not found"))
    return jobs.with_resume(job)


@app.get("/api/jobs/{job_id}/assets", response_model=list[Asset])
async def get_job_assets(job_id: str) -> list[Asset]:
    # In der Reihenfolge, die der Auftrag zurueckgab (beim Verlaengern das ganze Video vor dem neuen
    # Stueck); was dort fehlt, wie bisher nach Anlagezeit dahinter.
    assets = db.assets_for_job(job_id)
    job = db.get_job(job_id)
    order = {aid: i for i, aid in enumerate(job.asset_ids if job else [])}
    return sorted(await asyncio.to_thread(db.mark_missing, assets), key=lambda a: order.get(a.id, len(order)))


# ------------------------------------------------------------- Assets

@app.get("/api/assets", response_model=list[Asset])
async def get_assets(kind: str | None = None, limit: int = 100, offset: int = 0, media: str | None = None,
                     q: str | None = None, folder: str | None = None, present: bool = False,
                     recorded: bool = False) -> list[Asset]:
    """Verlauf, neueste zuerst; `media` (image|video|audio|all) nimmt Uploads nach Endung dazu, `q` sucht in allen
    Assets (Prompt, Dateiname, Angaben). Das Material des Studios lädt so je 100 und sucht über alles. `folder`: nur
    dieser Ordner (leer = oberste Ebene, Studio/<Projekt> = ein Projektordner); ohne die Angabe alle. `present`: nur
    Einträge, deren Datei es noch gibt; sonst steht an den anderen `missing` (seit 1.9.16). `recorded`: nur im Rekorder
    aufgenommene Stimmen (seit 1.10.1)."""
    where = dict(kind=kind, media=media, query=q, folder=folder, recorded=recorded)
    limit, offset = max(1, limit), max(0, offset)
    if present:
        return await asyncio.to_thread(lambda: db.present_assets(limit, offset, **where))
    return await asyncio.to_thread(lambda: db.mark_missing(db.list_assets(limit=limit, offset=offset, **where)))


@app.get("/api/folders")
async def studio_folders() -> list[dict[str, Any]]:
    """Die Projektordner des Studios (Studio/<Name>) mit Projekt und Zahl der Dateien, auch leere und die gelöschter
    Projekte."""
    return await asyncio.to_thread(studio.folder_list)


@app.post("/api/folders/reveal")
async def folder_reveal(body: dict[str, Any], request: Request) -> dict[str, Any]:
    """Einen Projektordner im Explorer öffnen; nur auf diesem Rechner, nur Ordner aus GET /api/folders."""
    if not _is_local(request.headers, request.client):
        raise HTTPException(403, t("Den Speicherort öffnet nur der Rechner, auf dem NVAI-open läuft.",
                                   "Only the computer running NVAI-open can open the folder."))
    known = {f["path"] for f in await asyncio.to_thread(studio.folder_list)}
    path = db.asset_file(str(body.get("path", ""))) if body.get("path") in known else None
    if path is None or not path.is_dir():
        raise HTTPException(404, t("Ordner nicht gefunden", "Folder not found"))
    await asyncio.to_thread(folders.open_folder, path)
    return {"ok": True, "path": str(path)}


@app.get("/api/assets/{asset_id}", response_model=Asset)
async def get_asset(asset_id: str) -> Asset:
    asset = db.get_asset(asset_id)
    if asset is None:
        raise HTTPException(404, t("Asset nicht gefunden", "Asset not found"))
    return asset


@app.delete("/api/assets/{asset_id}")
async def delete_asset(asset_id: str, forever: bool = False) -> dict[str, Any]:
    """Loescht ein einzelnes Asset samt Datei. Es liegt noch einen Tag im Papierkorb (GET /api/trash), mit `forever` nicht.
    Was als Clip im Schnitt eines Studio-Projekts liegt, nicht (erst den Clip
    loeschen, wie in der Medienleiste des Studios): Sonst fehlte der Clip, etwa nach „Alle loeschen“ bei den Quellbildern.
    Ebenso nicht, was eine Szene oder Figur als Vorlage nutzt (Start- oder Endbild, Referenz, Ton, Layout, Stimme): Der
    naechste Lauf scheiterte sonst an einer fehlenden Datei. Takes darf man loeschen, die Szene verliert sie dann."""
    owner = await asyncio.to_thread(studio.clip_owner, asset_id)
    if owner:
        raise HTTPException(409, t(f"Liegt als Clip im Schnitt von „{owner}“. Erst den Clip im Studio löschen.",
                                   f"It is a clip in the edit of \"{owner}\". Delete the clip in the Studio first."))
    user = await asyncio.to_thread(studio.source_owner, asset_id)
    if user:
        raise HTTPException(409, t(
            f"Das Studio-Projekt „{user}“ nutzt es in einer Szene oder Figur (Start- oder Endbild, Referenz, Ton, "
            "Layout oder Stimme). Erst dort entfernen.",
            f"The Studio project \"{user}\" uses it in a scene or character (start or end image, reference, sound, "
            "layout or voice). Remove it there first."))
    if asset_id in await asyncio.to_thread(db.needed_by_jobs):  # seit 1.9.16; „Verlauf leeren“ schützte es schon
        raise HTTPException(409, t("Ein wartender oder laufender Auftrag braucht es noch. Erst den Auftrag abwarten oder "
                                   "abbrechen.", "A waiting or running job still needs it. Wait for the job or cancel it "
                                   "first."))
    ok, size = await asyncio.to_thread(db.delete_asset, asset_id, not forever)
    if not ok:
        raise HTTPException(404, t("Asset nicht gefunden", "Asset not found"))
    jobs.publish({"type": "assets.changed"})  # Material im Studio, Verlauf
    return {"ok": True, **_deleted(size, forever)}


def _deleted(size: int, forever: bool) -> dict[str, float]:
    """Was das Löschen brachte: endgültig freie MB oder die MB im Papierkorb, der sie einen Tag lang behält."""
    mb = round(size / 1024 / 1024, 2)
    return {"freed_mb": mb if forever else 0.0, "trash_mb": 0.0 if forever else mb}


@app.delete("/api/jobs/{job_id}")
async def delete_job(job_id: str, forever: bool = False) -> dict[str, Any]:
    """Loescht einen Verlaufseintrag mit allen erzeugten Dateien. Sie liegen noch einen Tag im Papierkorb (GET /api/trash),
    mit `forever` nicht."""
    job = db.get_job(job_id)
    # Auch Exporte und VHS-Aufbereitung (eigene Warteschlange) und Downloads: Ein laufender Auftrag liefe weiter und
    # legte am Ende ein Asset ohne Verlaufseintrag an. Wartende darf man löschen, sie werden dann übersprungen.
    if jobs.is_running(job_id) or (job is not None and job.status == "running"):
        raise HTTPException(409, t("Dieser Job läuft gerade. Erst abbrechen, dann löschen.",
                                   "This job is running right now. Cancel it first, then delete it."))
    # Was ein Studio-Projekt benutzt, bleibt (als Asset ohne Auftrag), sonst fehlte dort der Clip; sonst wird auch im
    # Projektordner gelöscht, der Verlauf zeigt die Ordner seit 0.5.15 mit
    keep = await asyncio.to_thread(studio.used_asset_ids) | await asyncio.to_thread(db.needed_by_jobs)
    ok, count, size = await asyncio.to_thread(db.delete_job, job_id, keep, False, not forever)
    if not ok:
        raise HTTPException(404, t("Job nicht gefunden", "Job not found"))
    jobs.publish({"type": "assets.changed"})
    return {"ok": True, "assets": count, **_deleted(size, forever)}


@app.delete("/api/history")
async def clear_history(kind: str | None = None, forever: bool = False) -> dict[str, Any]:
    """Leert den Verlauf -- alles oder nur einen Asset-Typ. Die Dateien liegen noch einen Tag im Papierkorb (GET /api/trash),
    mit `forever` nicht. Download-Jobs bleiben erhalten, die gehoeren zur Modellverwaltung."""
    # Nur eine laufende Generierung blockiert -- ein Modell-Download hat mit dem
    # Verlauf nichts zu tun und wird von clear_history ohnehin ausgespart.
    current = jobs.current_job_id()
    if current:
        running = db.get_job(current)
        if running and running.kind != "download":
            raise HTTPException(409, t("Es läuft gerade eine Generierung – bitte abwarten.", "A generation is running – please wait."))
    used = await asyncio.to_thread(studio.used_asset_ids, True)
    n_jobs, n_assets, size = await asyncio.to_thread(db.clear_history, kind, used, not forever)
    jobs.publish({"type": "assets.changed"})
    return {"ok": True, "jobs": n_jobs, "assets": n_assets, **_deleted(size, forever)}


@app.get("/api/trash")
async def trash_list(count_only: bool = False) -> dict[str, Any]:
    """Papierkorb des Verlaufs (seit 1.15.0): was in den letzten 24 Stunden gelöscht wurde. `count_only` nennt nur Anzahl und
    Größe. Gelöschte Charakterkarten: GET /api/studio/cards/deleted."""
    if count_only:
        return {**await asyncio.to_thread(asset_trash.size), "items": []}
    items = await asyncio.to_thread(asset_trash.listing)
    return {"count": len(items), "bytes": sum(i["bytes"] for i in items), "items": items}


@app.post("/api/trash/restore")
async def trash_restore(req: TrashRequest) -> dict[str, Any]:
    """Aus dem Papierkorb zurück in den Verlauf, samt Prompt und Einstellungen; ohne `ids` alles."""
    back = await asyncio.to_thread(asset_trash.restore, req.ids)
    if req.ids and not back:
        raise HTTPException(404, t("Liegt nicht mehr im Papierkorb", "It is no longer in the trash"))
    jobs.publish({"type": "assets.changed"})
    return {"ok": True, "restored": back}


@app.post("/api/trash/empty")
async def trash_empty(req: TrashRequest) -> dict[str, Any]:
    """Endgültig löschen, ohne `ids` den ganzen Papierkorb. Das lässt sich nicht rückgängig machen."""
    n, freed = await asyncio.to_thread(asset_trash.drop, req.ids)
    jobs.publish({"type": "assets.changed"})
    return {"ok": True, "assets": n, "freed_mb": round(freed / 1024 / 1024, 2)}


async def _measured(asset: Asset) -> Asset:
    """Größe und Länge eines Uploads an den Eintrag (seit 1.9.16), wie bei erzeugten: Auswahllisten nennen die Dauer, die
    Zeitangabe stimmt, Greenscreen erkennt Hochkant. Was sich nicht messen lässt, bleibt einfach ohne Angaben."""
    path = config.ASSET_DIR / asset.filename
    art = comfy.kind_for(path)
    found: dict[str, Any] = {}
    try:
        if art == "image":
            if dims := await asyncio.to_thread(imagesize.size, path):
                found = {"width": dims[0], "height": dims[1]}
        elif art in ("video", "audio"):
            info = await asyncio.wait_for(jobs._video_tool("probe", path), 20)
            secs = round(float(info.get("seconds") or 0), 2)
            if info.get("video"):
                num, den = info.get("fps") or (0, 1)
                found = {"width": info.get("width"), "height": info.get("height"), "frames": info.get("frames"),
                         "fps": round(num / (den or 1), 3), "duration_s": secs, "audio": bool(info.get("audio")),
                         "start": info.get("start"), "first_s": info.get("first")}
            else:
                found = {"seconds": secs}
    except Exception as exc:  # noqa: BLE001 - nur Beiwerk, der Upload selbst steht schon
        print(f"[nvai] Upload {asset.filename} nicht gemessen: {(str(exc).strip().splitlines() or [''])[-1][:200]}", flush=True)
    found = {k: v for k, v in found.items() if v not in (None, 0)}
    return (db.update_asset_meta(asset.id, found) or asset) if found else asset


@app.post("/api/upload", response_model=Asset)
async def upload(file: UploadFile, folder: str = Form(""), made: str = Form(""), said: str = Form(""),
                 language: str = Form(""), voice_name: str = Form("")) -> Asset:
    """Bild-Upload -- Grundlage fuer den spaeteren Bild-zu-3D-Pfad. `folder`: ein Projektordner (Studio/<Name>),
    in dem das Material des Studios gerade steht; ohne die Angabe die oberste Ebene. `made` (seit 1.10.1): JSON mit dem,
    womit ein anderes Programm den Clip gerechnet hat (siehe clip_info.clean). `said` und `language` (seit 1.10.1): Text und
    Sprache einer Stimmaufnahme aus dem Rekorder; daran erkennt die App eigene Aufnahmen (meta.recorded). Sie kommt unter
    „Meine Stimmen“ (seit 1.11.0, GET /api/voices, `voice_name` ist ihr Name), mit `folder` dazu als Kopie in den
    Projektordner; die Antwort ist dann diese Kopie."""
    info = _made(made) if made.strip() else None  # vor dem Kopieren: Ein Tippfehler lässt keine halbe Sache liegen
    config.ensure_dirs()
    suffix = Path(file.filename or "upload.png").suffix or ".png"
    folder = folder.replace("\\", "/").strip("/")
    project = folder if said.strip() else ""  # eine Stimme gehört allen Projekten
    if said.strip():
        if project and db.asset_file(project) is None:
            raise HTTPException(404, t(f"Ordner nicht gefunden: {project}", f"Folder not found: {project}"))
        voices.folder()
        folder = voices.FOLDER
    target = db.asset_file(folder) if folder else config.ASSET_DIR
    if target is None or (not target.is_dir() and not studio.restore_folder(folder)):
        raise HTTPException(404, t(f"Ordner nicht gefunden: {folder}", f"Folder not found: {folder}"))
    name = f"{folder}/{db.new_id('upl')}{suffix}" if folder else f"{db.new_id('upl')}{suffix}"
    dest = config.ASSET_DIR / name

    def _copy() -> None:  # im Thread: ein Band von mehreren GB fröre sonst den Server ein
        try:
            with dest.open("wb") as fh:
                shutil.copyfileobj(file.file, fh)
        except BaseException:
            with contextlib.suppress(OSError):
                dest.unlink(missing_ok=True)  # kein Platz mehr: keine halbe Datei ohne Eintrag liegen lassen
            raise

    try:
        await asyncio.to_thread(_copy)
    except OSError as exc:
        raise HTTPException(507, t(f"Die Datei ließ sich nicht speichern: {exc.strerror or exc}",
                                   f"The file could not be saved: {exc.strerror or exc}")) from exc
    asset = await _measured(db.create_asset(kind="upload", filename=name,
                                            meta={"original_name": file.filename, **({"made": info} if info else {}),
                                                  **({"recorded": {"said": said.strip()[:2000], "language": language.strip()[:5]}}
                                                     if said.strip() else {})}))
    if said.strip():
        asset = await asyncio.to_thread(voices.adopt, asset, voice_name)
        jobs.publish({"type": "voices.changed"})
        if project:
            asset = await asyncio.to_thread(studio.voice_in_folder, asset.id, project) or asset
    jobs.publish({"type": "assets.changed"})
    # MKV, MOV, AVI …: Vorschau für den Browser; ebenso MP4 und WebM, deren Zeitachse erst später beginnt
    if suffix.lower() in studio.NO_BROWSER or (asset.meta or {}).get("start"):
        asyncio.create_task(studio.make_preview(asset.id))
    return asset


# -------------------------------------------------- Meine Stimmen (seit 1.11.0)

@app.get("/api/voices")
def my_voices() -> list[dict[str, Any]]:
    """Eigene Stimmen für alle Projekte, nach Namen: [{id, name, url, filename, said, language, seconds, created_at}]. Die id gilt überall
    als voice_asset_id; ein Studio-Projekt legt sich beim Übernehmen eine Kopie in seinen Ordner."""
    return [voices.view(a) for a in voices.rows()]


@app.post("/api/voices")
async def my_voice_add(body: dict[str, Any]) -> dict[str, Any]:
    """Eine vorhandene Aufnahme (asset_id: hochgeladen, aus einem Projekt oder ein gesprochener Satz) als eigene Stimme behalten;
    dazu name, said (was darin gesagt wird, wortgenau) und language."""
    made = await asyncio.to_thread(voices.add, str(body.get("asset_id") or ""), body.get("name"), body.get("said"), body.get("language"))
    jobs.publish({"type": "voices.changed"})
    jobs.publish({"type": "assets.changed"})
    return voices.view(made)


@app.patch("/api/voices/{voice_id}")
async def my_voice_change(voice_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Umbenennen (name) oder Text und Sprache berichtigen (said, language); die Kopien in den Projekten ziehen mit."""
    done = await asyncio.to_thread(voices.change, voice_id, body.get("name"), body.get("said"), body.get("language"))
    jobs.publish({"type": "voices.changed"})
    jobs.publish({"type": "assets.changed"})
    return voices.view(done)


@app.delete("/api/voices/{voice_id}")
async def my_voice_delete(voice_id: str) -> dict[str, Any]:
    """Löschen; Projekte, die sie benutzen, behalten ihre Kopie."""
    freed = await asyncio.to_thread(voices.remove, voice_id)
    jobs.publish({"type": "voices.changed"})
    jobs.publish({"type": "assets.changed"})
    return {"ok": True, "freed_mb": round(freed / 1024 / 1024, 2)}


def _made(raw: Any) -> dict[str, Any]:
    """Angaben „made“ prüfen; Text ist JSON."""
    try:
        return clip_info.clean(json.loads(raw) if isinstance(raw, str) else raw)
    except ValueError as exc:
        raise HTTPException(422, t("„made“ ist kein JSON-Objekt.", '"made" is not a JSON object.')) from exc


@app.post("/api/assets/{asset_id}/made", response_model=Asset)
async def asset_made(asset_id: str, body: dict[str, Any]) -> Asset:
    """Nachtragen, womit ein hochgeladener Clip gerechnet ist (seit 1.10.1); {} nimmt die Angaben zurück."""
    asset = db.get_asset(asset_id)
    if asset is None:
        raise HTTPException(404, t("Asset nicht gefunden", "Asset not found"))
    if asset.kind != "upload":
        raise HTTPException(422, t("Was NVAI-open selbst gerechnet hat, trägt seine Angaben schon.",
                                   "What NVAI-open rendered itself already carries its details."))
    done = db.update_asset_meta(asset_id, {"made": _made(body)})
    jobs.publish({"type": "assets.changed"})
    return done or asset


@app.post("/api/assets/{asset_id}/preview")
async def asset_preview(asset_id: str) -> dict[str, Any]:
    """Vorschau (H.264) für ein Video, das der Browser nicht abspielt, im Hintergrund erstellen; fertig meldet
    der Live-Feed assets.changed."""
    if db.get_asset(asset_id) is None:
        raise HTTPException(404, t("Asset nicht gefunden", "Asset not found"))
    asyncio.create_task(studio.make_preview(asset_id))
    return {"ok": True}


# ---------------------------------------------------------- Studio

@app.exception_handler(Exception)
async def _unexpected(request: Any, exc: Exception) -> JSONResponse:
    """Platte voll, kein Zugriff, Fehler im Programm: ein lesbarer Satz statt „Internal Server Error“ (seit 1.9.16). Den
    Traceback schreibt der Server wie bisher ins Log; diese Antwort entsteht außerhalb der Middleware, deshalb die Sprache
    hier."""
    i18n.set_lang(request.query_params.get("lang") or i18n.from_header(request.headers.get("accept-language")))
    return JSONResponse({"detail": failure.text(exc)}, status_code=500)


@app.exception_handler(scene_values.BadValue)
@app.exception_handler(jobs.MissingFile)
@app.exception_handler(text_presets.PresetError)
@app.exception_handler(voices.VoiceError)
@app.exception_handler(jobs.WrongCard)
@app.exception_handler(studio.StudioError)
async def _studio_error(request: Any, exc: ValueError) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=404 if isinstance(exc, studio.NotFound) else 422)


@app.get("/api/studio/projects")
async def studio_projects() -> list[dict[str, Any]]:
    return await asyncio.to_thread(studio.list_projects)


@app.post("/api/studio/projects")
async def studio_create(body: dict[str, Any]) -> dict[str, Any]:
    fps = body.get("fps") or [24, 1]
    p = await asyncio.to_thread(studio.create, str(body.get("name", "")), int(body.get("width", 1920)),
                                int(body.get("height", 1080)), (int(fps[0]), int(fps[1])))
    return await asyncio.to_thread(studio.view, p)


@app.get("/api/studio/projects/{pid}")
async def studio_get(pid: str, format: str = "full") -> dict[str, Any]:
    """Das Projekt; fertige Erzeugungsauftraege sind dabei schon als Takes eingetragen. format=summary: kompakt,
    Zeiten in Sekunden (fuer MCP)."""
    p = await asyncio.to_thread(studio.refresh, pid)
    return await asyncio.to_thread(studio.summary if format == "summary" else studio.view, p)


@app.delete("/api/studio/projects/{pid}")
async def studio_delete(pid: str) -> dict[str, Any]:
    """Projekt in den Papierkorb; seine wartenden und laufenden Aufträge enden mit (seit 1.9.16: Vorher rechnete die Karte
    stundenlang für ein Projekt weiter, das es nicht mehr gab)."""
    await asyncio.to_thread(studio.delete, pid)
    stopped = 0
    for job in await asyncio.to_thread(lambda: db.list_jobs(limit=1000, active=True)):
        if job.status in ("queued", "running") and (job.params or {}).get("studio_project") == pid:
            stopped += bool((await jobs.cancel_job(job.id)).get("ok"))
    return {"ok": True, "jobs_cancelled": stopped}


@app.post("/api/studio/projects/{pid}/command")
async def studio_command(pid: str, body: dict[str, Any], format: str = "full") -> dict[str, Any]:
    """Ein Befehl wie in GET /api/studio/commands, etwa {"command": "clip.razor", "params": {"at_s": 4.5}}. Felder, die der
    Befehl nicht benutzt hat, stehen in der Antwort unter ignored (seit 1.10.0)."""
    ignored: list[str] = []
    p, result = await asyncio.to_thread(studio.apply, pid, str(body.get("command", "")), body.get("params") or {}, ignored)
    return {"project": await asyncio.to_thread(studio.summary if format == "summary" else studio.view, p), "result": result,
            **({"ignored": ignored} if ignored else {})}


@app.get("/api/studio/projects/{pid}/check")
async def studio_check(pid: str) -> dict[str, Any]:
    """Projekt prüfen, ohne etwas zu ändern: fremde Modelle (etwa aus NVAI-open für Mac), Verweise ins Leere, fehlende
    Takes und Clips ohne Material, je mit Vorschlag. Anwenden mit dem Befehl project.repair."""
    p = await asyncio.to_thread(studio.load, pid)
    return {"issues": await asyncio.to_thread(studio.check, p)}


@app.get("/api/studio/projects/{pid}/levels")
async def studio_levels(pid: str) -> dict[str, Any]:
    """Wie weit der Export Musik und Effekte an jeder Stelle absenkt (Ducking, „Effekte unter der Musik“): step in Sekunden,
    je Teil („music“, „other“) eine Kurve von 0 bis 1. Damit klingt die Vorschau wie der fertige Film. {} ohne Absenkung."""
    return await studio.levels(pid)


@app.post("/api/studio/projects/{pid}/undo")
async def studio_undo(pid: str) -> dict[str, Any]:
    return await asyncio.to_thread(lambda: studio.view(studio.undo(pid)))


@app.post("/api/studio/projects/{pid}/redo")
async def studio_redo(pid: str) -> dict[str, Any]:
    return await asyncio.to_thread(lambda: studio.view(studio.redo(pid)))


@app.post("/api/studio/projects/{pid}/generate")
async def studio_generate(pid: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Auftraege fuer die genannten Szenen (scene_ids), sonst fuer alle ohne Take. Seit 1.9.11 vorher die Frage, ob die
    GPU frei ist (409 gpu_busy, body.ignore_busy_gpu = trotzdem). body.final (seit 1.9.16): statt dessen die Entwuerfe im
    Finalformat ihres Modells mit dem Seed des gewaehlten Takes (Szenen mit final in GET …/projects/{pid})."""
    await _require_free_gpu(bool((body or {}).get("ignore_busy_gpu")))
    return await studio.generate(pid, (body or {}).get("scene_ids"), bool((body or {}).get("final")))


@app.post("/api/studio/projects/{pid}/scenes/{sid}/start-image", response_model=Job)
async def studio_start_image(pid: str, sid: str, body: StartImageRequest | None = None) -> Job:
    """„Startbild erzeugen“ für eine Videoszene (seit 0.5.30): zwei Varianten im Projektordner, wie die Startbilder
    des Assistenten (Bildmodell nach den LoRAs der Figuren, Sätze über Ton weggelassen, Satz gegen Balken). Seit 1.9.16
    setzt der Server das bessere von selbst als Startbild ein (scene.start_run: job, variants, picked, error), wenn
    inzwischen kein anderes gewählt wurde."""
    return await studio.submit_start_image(pid, sid, body.model_dump(exclude_none=True) if body else None)


@app.post("/api/studio/projects/{pid}/scenes/{sid}/extend")
async def studio_extend(pid: str, sid: str, body: ExtendImageRequest | None = None) -> dict[str, Any]:
    """Bild einer Szene erweitern (seit 1.11.0): Es sitzt im Rahmen des Projekts (scale, x, y), FLUX 3 malt den Rest weiter.
    Bei einer Videoszene wird das Ergebnis das Startbild (scene.start_run mit kind „extend“), bei einem Standbild ein neuer,
    gewählter Take. dry: true rechnet nichts und nennt Modell, Größe, Ränder und Zeit. Antwort: {plan, estimate} bzw. {plan,
    job}."""
    b = (body or ExtendImageRequest()).model_dump()
    return await studio.submit_extend(pid, sid, b, await comfy.is_running(timeout=1.0) if b["dry"] else False)


@app.post("/api/studio/projects/{pid}/reformat")
async def studio_reformat(pid: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Fassung in anderem Format (seit 1.9.5): neues Projekt im Format body.format ("9:16", "1:1", "4:5", "16:9") mit
    Karten, Szenen, Ton und Texten; Startbilder als Ausschnitte der abgenommenen Startbilder, mit SeedVR2 geschärft
    (body.sharpen, Vorgabe an). Die Zuschnitte laufen danach im Hintergrund; Videos rechnet es nicht."""
    b = body or {}
    return await studio.reformat(pid, str(b.get("format") or "9:16"), str(b.get("name") or ""),
                                 bool(b.get("sharpen", True)))


@app.post("/api/studio/projects/{pid}/scenes/{sid}/reframe")
async def studio_reframe(pid: str, sid: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Ausschnitt einer Szene aus „Fassung in anderem Format“ neu setzen: body.center 0–1 (0 = links bzw. oben),
    fehlt er, wählt das Studio selbst; danach geschärft und als Startbild eingesetzt."""
    b = body or {}
    center = b.get("center")
    return await studio.reframe_scene(pid, sid, None if center is None else float(center), bool(b.get("sharpen", True)))


@app.post("/api/studio/projects/{pid}/cancel")
async def studio_cancel(pid: str) -> dict[str, Any]:
    """Erzeugen abbrechen: laufende und wartende Auftraege der Szenen, wartende Anschluss-Szenen (seit 0.5.19)."""
    return await studio.cancel(pid)


@app.post("/api/studio/projects/{pid}/video-edit", dependencies=[Depends(_gpu_free)])
async def studio_video_edit(pid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Im Video tauschen am Take einer Szene (seit 1.8.7): scene_id, mode (restyle | pose_edit | motion), instruction,
    image_asset_id (motion), match_pose, keep_audio. Das Ergebnis wird ein neuer Take."""
    return await studio.video_edit(pid, str(body.get("scene_id", "")), str(body.get("mode") or "restyle"),
                                   str(body.get("instruction") or ""), body.get("image_asset_id") or None,
                                   body.get("match_pose") is not False, body.get("keep_audio") is not False)


@app.post("/api/studio/projects/{pid}/face-fix", dependencies=[Depends(_gpu_free)])
async def studio_face_fix(pid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Gesicht nachrechnen am Take einer Szene (seit 28.11.2026): scene_id, reference_asset_id (sonst das gemerkte
    Foto der Szene bzw. ihre erste Referenz), face_from_left (bei mehreren Personen: das Gesicht von links gezählt,
    0 = ganz links; seit 1.9.16). Das Ergebnis wird ein neuer Take."""
    left = body.get("face_from_left")
    if left is not None and (not isinstance(left, int) or isinstance(left, bool) or not 0 <= left <= 19):
        raise HTTPException(422, t("face_from_left: eine Zahl von 0 (ganz links) bis 19.",
                                   "face_from_left: a number from 0 (far left) to 19."))
    return await studio.face_fix(pid, str(body.get("scene_id", "")), body.get("reference_asset_id") or None,
                                 method=str(body.get("method") or "photo"), region=str(body.get("region") or "auto"),
                                 face_from_left=left)


@app.post("/api/studio/projects/{pid}/text-restore")
async def studio_text_restore(pid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Produktdruck wiederherstellen am gewählten Take einer Szene (seit 2.12.2026): {scene_id, reference_asset_id,
    mask_asset_id, search_boxes, soften, replace} (die letzten drei seit 3.12.2026); was fehlt, nimmt die Szene von
    sich. Das Ergebnis wird ein neuer, gewählter Take, der alte bleibt."""
    boxes = body.get("search_boxes")
    return await studio.text_restore(pid, str(body.get("scene_id", "")), body.get("reference_asset_id") or None,
                                     body.get("mask_asset_id") or None,
                                     search_boxes=boxes if isinstance(boxes, dict) else None,
                                     soften=body.get("soften"), replace=body.get("replace") or None)


@app.post("/api/studio/projects/{pid}/finalize")
async def studio_finalize(pid: str, body: dict[str, Any]) -> dict[str, Any]:
    """MiniMax-Take einer Szene finalisieren (seit 1.9.15, finalize.py): scene_id, wahlweise lips (Vorgabe true) und
    ignore_busy_gpu. Nur Takes aus „Bestes Bild“ (scenes[].finalize); das Ergebnis wird ein neuer, gewählter Take."""
    await _require_free_gpu(bool(body.get("ignore_busy_gpu")))
    return await studio.finalize_take(pid, str(body.get("scene_id", "")), body.get("lips") is not False)


@app.post("/api/studio/projects/{pid}/upscale", dependencies=[Depends(_gpu_free)])
async def studio_upscale(pid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Take einer Szene hochskalieren (seit 1.2.3, RelayVSR ×2): scene_id. Nur für Videos unter 1080p, die in einem
    Durchgang passen; das Ergebnis wird ein neuer, gewählter Take, der alte bleibt. Seit 7.12.2026 nur noch Werkzeug,
    keine Empfehlung mehr (rundet bei Bewegung Kanten, schärft zu stark, erfindet Inhalte)."""
    return await studio.upscale(pid, str(body.get("scene_id", "")))


@app.post("/api/studio/projects/{pid}/seams")
async def studio_seams(pid: str) -> dict[str, Any]:
    """Übergänge prüfen (seit 1.6.0): misst jeden Anschluss-Take ohne Messung (neue misst das Studio gleich nach dem
    Erzeugen). Antwort: measured (Anzahl), flagged (Szenen, deren Übergang sichtbar springt; sie tragen `seam`)."""
    try:
        return await asyncio.to_thread(studio.check_seams, pid)
    except studio.NotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/studio/fonts")
async def studio_fonts(refresh: bool = False) -> dict[str, Any]:
    """Schriften für die Textspur (seit 1.9.0): installierte Familien mit fett/kursiv, Vorlagen und Animationen."""
    from . import fonts
    fams = await asyncio.to_thread(lambda: (fonts.catalog(refresh), fonts.families())[1])
    return {"families": fams, "presets": studio.TEXT_PRESETS, "defaults": studio.TEXT_DEFAULTS,
            "animations": list(studio.TEXT_ANIMS)}


def _text_preset_look(body: dict[str, Any]) -> dict[str, Any] | None:
    """Einstellungen einer eigenen Vorlage: aus einem Textblock (project_id + text_id) oder fertig (look)."""
    if body.get("project_id") and body.get("text_id"):
        return studio.text_look_of(str(body["project_id"]), str(body["text_id"]))
    return studio.text_look(body["look"]) if isinstance(body.get("look"), dict) else None


@app.get("/api/studio/text-presets")
def studio_text_presets() -> list[dict[str, Any]]:
    """Eigene Vorlagen für Textblöcke (seit 1.10.0), in allen Projekten: [{id, name, look}]. Anwenden mit text.add oder
    text.update {preset: id oder Name}."""
    return text_presets.rows()


@app.post("/api/studio/text-presets")
def studio_text_preset_add(body: dict[str, Any]) -> dict[str, Any]:
    """Vorlage speichern: name und dazu project_id + text_id (alle Einstellungen dieses Textblocks samt Lage und Keys) oder
    look (Felder wie bei text.add); id holt eine gelöschte unter ihrer Kennung zurück."""
    look = _text_preset_look(body)
    if look is None:
        raise HTTPException(422, t("Es fehlen project_id und text_id (oder look).", "project_id and text_id (or look) are missing."))
    return text_presets.add(body.get("name"), look, tuple(studio.TEXT_PRESETS), body.get("id"))


@app.patch("/api/studio/text-presets/{rid}")
def studio_text_preset_change(rid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Umbenennen (name) oder überschreiben (project_id + text_id bzw. look)."""
    return text_presets.change(rid, body.get("name"), _text_preset_look(body), tuple(studio.TEXT_PRESETS))


@app.delete("/api/studio/text-presets/{rid}")
def studio_text_preset_delete(rid: str) -> dict[str, Any]:
    """Löschen; die Antwort ist die gelöschte Vorlage, POST damit holt sie zurück."""
    return text_presets.remove(rid)


@app.get("/api/studio/cards")
def studio_cards() -> list[dict[str, Any]]:
    """Charakterkarten aller Projekte (seit 1.10.0) für „Karte aus einem anderen Projekt“; übernommen wird eine mit dem Befehl
    character.add {from_card: {project, id}}."""
    return studio.card_library()


@app.get("/api/studio/cards/deleted")
def studio_cards_deleted() -> list[dict[str, Any]]:
    """Gelöschte Charakterkarten, bis einen Tag nach dem Löschen (seit 1.11.0); zurück kommt eine mit dem Befehl
    character.restore {id} in ihrem Projekt, ohne ihr Projekt mit {id, project} in einem anderen."""
    return studio.deleted_cards()


@app.delete("/api/studio/cards/deleted/{project_id}/{card_id}")
def studio_card_delete_forever(project_id: str, card_id: str, pictures: bool = False) -> dict[str, Any]:
    """Eine gelöschte Karte endgültig löschen; pictures=true auch die für sie erzeugten Bilder, soweit sie nichts anderes nutzt."""
    res = studio.delete_card_forever(project_id, card_id, pictures)
    jobs.publish({"type": "assets.changed"})
    return res


@app.get("/api/studio/lora-figure/{model_id}")
def studio_lora_figure(model_id: str) -> dict[str, Any]:
    """Name und Beschreibung, die character.add mit from_lora aus dem Training übernimmt (seit 1.10.0)."""
    return studio.lora_figure(model_id)


@app.get("/api/studio/cast")
async def studio_cast_catalog() -> dict[str, Any]:
    """Charakterblätter (seit 1.9.0): Arten (person, vehicle, prop, group) mit ihren Ansichten und Formaten; seit 1.9.16
    dazu die Stile für Karten, Projekt und Szenen (styles: id, label, preview, image, video)."""
    return {**cast.catalog(), "styles": styles.catalog()}


@app.post("/api/studio/cast/prompt")
async def studio_cast_draft(req: CastDraftRequest) -> dict[str, str]:
    """Prompt für das Hauptbild einer Figur ohne Karte (seit 1.9.16): derselbe wie in den Charakterblättern."""
    try:
        facts = card_facts.clean(req.kind, req.facts)
    except ValueError as exc:
        raise HTTPException(422, t(f"Angabe {exc.args[0]}: möglich sind {exc.args[1]}.",
                                   f"Detail {exc.args[0]}: possible are {exc.args[1]}.")) from exc
    card = {"kind": req.kind, "description": req.description, "facts": facts}
    return {"looks": card_facts.looks(card),
            "prompt": cast.build_prompt(card, "main", False,
                                        style=styles.resolve(req.style, req.style_text), mine=[0] if req.photo else [])}


@app.post("/api/studio/projects/{pid}/characters/{cid}/prompt")
async def studio_cast_prompt(pid: str, cid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Prompt, mit dem eine Ansicht gerechnet würde (eigener Prompt der Karte oder die Vorlage): {role}."""
    try:
        p = await asyncio.to_thread(studio.load, pid)
    except studio.NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    c = next((x for x in p.get("characters") or [] if x["id"] == cid), None)
    if c is None:
        raise HTTPException(404, t("Karte nicht gefunden.", "Card not found."))
    role = str(body.get("role") or "main")
    if cast.role_info(c.get("kind") or "person", role) is None:
        raise HTTPException(422, t(f"Ansicht {role} gibt es bei dieser Art nicht.", f"No view {role} for this kind."))
    return {"role": role, "prompt": await asyncio.to_thread(studio.cast_prompt, p, c, role),
            "own": bool((c.get("prompts") or {}).get(role))}


@app.post("/api/studio/projects/{pid}/characters/{cid}/generate")
async def studio_cast_generate(pid: str, cid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Bilder einer Ansicht einer Karte erzeugen (seit 1.9.0): {role, count, model_id, seed, width, height, prompt,
    face_fix}. Hauptbild aus Beschreibung und Vorlagen, jede andere Ansicht mit dem gewählten Hauptbild als Vorlage;
    die Bilder kommen mit Prompt und Einstellungen in die Karte (characters[].images)."""
    try:
        return await studio.cast_generate(pid, cid, body)
    except studio.NotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/studio/projects/{pid}/characters/{cid}/face")
async def studio_cast_face(pid: str, cid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Gesicht eines Kartenbilds nachrechnen (face_fix mit Nahaufnahme oder Hauptbild als Vorlage): {image_id}."""
    try:
        return await studio.cast_face(pid, cid, str(body.get("image_id") or ""))
    except studio.NotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/studio/projects/{pid}/characters/{cid}/sheet")
async def studio_cast_sheet(pid: str, cid: str) -> dict[str, Any]:
    """Blatt aus den gewählten Bildern einer Karte zusammensetzen (ohne KI, für Referenz-Videomodelle)."""
    try:
        return await asyncio.to_thread(studio.cast_sheet, pid, cid)
    except studio.NotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/studio/projects/{pid}/cast/start-refs")
async def studio_cast_start_refs(pid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Figuren für ein Startbild (seit 1.9.0): {picks: [{character_id, roles?}], model_id?, limit?, offset?} →
    Referenzbilder in Reihenfolge, Prompt-Sätze („The person from the first image: …“), passende LoRAs samt Triggern,
    Gesichtsvorlagen, dazu style (seit 1.9.16): der Stil des Projekts als erster Satz. offset (seit 1.9.2): Bilder davor,
    etwa das Ausgangsbild beim Füllen („… from the second image“)."""
    try:
        p = await asyncio.to_thread(studio.load, pid)
        limit = body.get("limit")
        offset = max(0, min(15, int(body.get("offset") or 0)))
        return studio.cast_start_refs(p, list(body.get("picks") or []), body.get("model_id"),
                                      int(limit) if limit is not None else None, offset)
    except studio.NotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/studio/projects/{pid}/check-takes")
async def studio_check_takes(pid: str) -> dict[str, Any]:
    """Prüfschritt (seit 1.9.0): misst jeden Video-Take und Videoclip ohne Messung auf Bewegung (je Drittel, starre
    Bildwechsel, Hintergrund) und Gesichtsgröße; neue Takes misst das Studio gleich nach dem Erzeugen. Antwort: measured
    (Anzahl), flagged ({Asset-ID: [Hinweis-Codes]}); die Ansicht trägt je Asset `check`."""
    try:
        return await asyncio.to_thread(studio.check_takes, pid)
    except studio.NotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/studio/projects/{pid}/still", response_model=Asset)
async def studio_still(pid: str, body: dict[str, Any]) -> Asset:
    """Standbild eines Videoclips an einer Stelle der Zeitleiste ins Material (seit 27.11.2026): clip_id, at (Ticks).
    Für den Rollenwechsel von Hand: das Bild am Schnittpunkt wird mit „Überarbeiten“ zur nächsten Rolle."""
    asset_id = await asyncio.to_thread(studio.still_at, pid, str(body.get("clip_id", "")), int(body.get("at") or 0))
    asset = db.get_asset(asset_id)
    if asset is None:
        raise HTTPException(500, t("Standbild nicht gespeichert.", "Still not saved."))
    return asset


@app.post("/api/studio/projects/{pid}/export", response_model=Job)
async def studio_export(pid: str, body: dict[str, Any] | None = None) -> Job:
    return await studio.export(pid, str((body or {}).get("preset", "youtube-1080p")), (body or {}).get("fit") or None)


@app.get("/api/studio/social/platforms")
async def studio_social_platforms() -> list[dict[str, Any]]:
    """Plattformen des Social-Pakets (seit 1.9.1): Format, Vorlage, Höchstlänge."""
    return studio.social_platforms()


@app.post("/api/studio/projects/{pid}/social/text")
async def studio_social_text(pid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Begleittext mit Hashtags vorschlagen (seit 1.9.1): das Sprachmodell auf diesem Rechner schreibt aus Titel und
    erzählter Geschichte in der gewünschten Sprache (language: de, en, tr, fr, zh, es, it). Blockiert bis fertig."""
    if jobs.text_writer("social") is None:
        raise HTTPException(409, jobs.needs_flux3("Der Textvorschlag", "The suggested text"))
    language = str(body.get("language") or "en")
    p = await asyncio.to_thread(studio.load, pid)
    ask = {"width": 1024, "height": 1024, "reference_asset_ids": []}
    twice = studio.social_translated(p, language)
    text = await _expand_text({**ask, "prompt": studio.social_message(p, "en" if twice else language), "target": "social"}, limit=600.0)
    if twice:
        text = await _expand_text({**ask, "prompt": studio.social_translation(text, language), "target": "social_translate"}, limit=600.0)
    return {"text": text, "language": language}


@app.post("/api/studio/projects/{pid}/social")
async def studio_social_package(pid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Social-Paket anlegen (seit 1.9.1): {platforms, fit (fit|fill|blur), text, language, subtitles}. Exportiert je
    benötigtem Format einmal (Texte in den Sicherheitsrändern der Plattform), legt den Text als Datei in den
    Projektordner und den Eintrag unter social im Projekt an; subtitles=true legt vorher die gesprochenen Sätze als
    Untertitel auf die Textspur. Gepostet wird nichts; freigeben (social.update approved=true) nur der Nutzer."""
    platforms = body.get("platforms") or []
    if not isinstance(platforms, list):
        raise HTTPException(422, t("platforms muss eine Liste sein.", "platforms must be a list."))
    return await studio.social_package(pid, [str(x) for x in platforms], str(body.get("fit") or "blur"),
                                       str(body.get("text") or ""), str(body.get("language") or "en"),
                                       bool(body.get("subtitles")))


# ------------------------------------------------------------------ Auswahlrunden (seit 1.9.11, selection.py)

@app.post("/api/selection")
async def selection_create(body: dict[str, Any]) -> dict[str, Any]:
    """Neue Auswahlrunde für den Nutzer (MCP ask_user_choice): Gruppen mit Kandidaten (Asset-IDs), optional mit Studio-
    Szene und apply (start_image, take). Die Oberfläche öffnet sie als Fenster (Ereignis selection.created)."""
    try:
        rnd = await asyncio.to_thread(selection.create, body)
    except selection.SelectionError as exc:
        raise HTTPException(422, str(exc)) from None
    jobs.publish({"type": "selection.created", "id": rnd["id"]})
    return selection.view(rnd)


@app.get("/api/selection")
async def selection_list(status: str | None = None) -> list[dict[str, Any]]:
    """Runden, neueste zuerst; status=open nur die offenen."""
    return await asyncio.to_thread(selection.list_rounds, status)


@app.get("/api/selection/{rid}")
async def selection_get(rid: str) -> dict[str, Any]:
    try:
        return selection.view(await asyncio.to_thread(selection.load, rid))
    except selection.SelectionError as exc:
        raise HTTPException(404, str(exc)) from None


@app.post("/api/selection/{rid}/answer")
async def selection_answer(rid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Antwort der Oberfläche: {"picks": {gruppe: asset_id}, "notes": {gruppe: text}, "redo": [gruppen]}."""
    try:
        rnd = await asyncio.to_thread(selection.answer, rid, body)
    except selection.SelectionError as exc:
        raise HTTPException(422, str(exc)) from None
    jobs.publish({"type": "selection.answered", "id": rid})  # das Studio meldet seine Änderung selbst (studio._save)
    return selection.view(rnd)


@app.delete("/api/selection/{rid}")
async def selection_cancel(rid: str) -> dict[str, Any]:
    try:
        rnd = await asyncio.to_thread(selection.cancel, rid)
    except selection.SelectionError as exc:
        raise HTTPException(404, str(exc)) from None
    jobs.publish({"type": "selection.answered", "id": rid})
    return selection.brief(rnd)


@app.get("/api/studio/commands")
async def studio_commands() -> list[dict[str, str]]:
    return [{"command": name, "help": studio.HELP[name]} for name in studio.COMMANDS]


@app.get("/api/studio/presets")
async def studio_presets() -> list[dict[str, Any]]:
    return studio.presets()


@app.get("/api/hardware")
async def hardware_info() -> dict[str, Any]:
    """Hardware-Katalog (seit 0.5.28): die rechnende Karte und typische Rechenzeiten je Modell für sie."""
    def _info() -> dict[str, Any]:
        cat = hardware.catalog()
        return {"device": hardware.profile(), "estimates": hardware.estimates(registry.list_models()),
                "catalog": {"devices": len(cat.get("devices", [])), "generated": cat.get("generated")}}
    return await asyncio.to_thread(_info)


@app.post("/api/estimate")
async def estimate_jobs(body: dict[str, Any]) -> dict[str, Any]:
    """Geschätzte Rechenzeit je Auftrag (seit 0.5.42): {"items": [{"kind": "txt2video", "params": {…}}]} ergibt je
    Eintrag seconds (Rechenzeit, null = unbekannt), source (history, estimate, rough, unknown), runs und cold (Sekunden
    für Backend-Start und Modell-Laden, nur wenn sie anfallen). Die Knöpfe zeigen sie vor dem Start."""
    items = body.get("items") if isinstance(body.get("items"), list) else []
    up = await comfy.is_running(timeout=1.0)
    return {"items": await asyncio.to_thread(estimate.many, [i for i in items if isinstance(i, dict)], up)}


@app.post("/api/studio/projects/{pid}/estimate")
async def studio_estimate(pid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Geschätzte Rechenzeit je Szene (seit 0.5.42), aus derselben Anfrage wie beim Erzeugen; ohne scene_ids alle
    Szenen ohne Take. final (seit 1.9.16) = die Entwürfe, wie …/generate mit final sie rechnen würde."""
    ids = body.get("scene_ids")
    ids = [str(x) for x in ids] if isinstance(ids, list) else None
    up = await comfy.is_running(timeout=1.0)
    return {"scenes": await asyncio.to_thread(studio.estimate_scenes, pid, ids, up, bool(body.get("final")))}


@app.post("/api/studio/wizard/plan")
async def studio_wizard_plan(body: dict[str, Any]) -> dict[str, Any]:
    """Assistent (seit 0.5.28): Karte, Modelle je Aufgabe, Bildgröße, Qualität und geschätzte Rechenzeit."""
    return await asyncio.to_thread(wizard.plan, body)


@app.post("/api/studio/wizard/scenes")
async def studio_wizard_scenes(req: WizardScenesRequest) -> dict[str, Any]:
    """Szenen vorschlagen (seit 1.12.1): Aus der Idee schreibt das Sprachmodell auf diesem Rechner je Szene Ausschnitt,
    Handlung und, wenn gesprochen wird, den Satz, in der Sprache der Idee. Blockiert bis fertig (rund 5 bis 20 s)."""
    if jobs.text_writer("outline") is None:
        raise HTTPException(409, jobs.needs_flux3("„Szenen vorschlagen“", "“Suggest the scenes”"))
    asked = req.model_dump()
    asked["scenes"] = asked["scenes"] or [{}]
    started = time.monotonic()
    text = await _expand_text({"prompt": wizard.outline_message(asked), "target": "outline", "width": 1024, "height": 1024,
                               "reference_asset_ids": []})
    found = wizard.outline_scenes(text, asked)
    if not found:
        raise HTTPException(502, t("Das Sprachmodell hat keine lesbaren Szenen geliefert. Bitte noch einmal versuchen oder die Idee "
                                   "etwas genauer beschreiben.", "The language model returned no readable scenes. Please try again or "
                                   "describe the idea in a little more detail."))
    return {"scenes": found, "took_s": round(time.monotonic() - started, 1)}


@app.post("/api/studio/song/analyze")
async def studio_song_analyze(body: dict[str, Any]) -> dict[str, Any]:
    """Musikvideo (seit 1.9.3): Tempo, Schläge und Takte eines Songs aus den Medien ({asset_id}); der Assistent legt
    die Szenen danach aufs Takt-Raster."""
    try:
        return await asyncio.to_thread(studio.analyze_song, str(body.get("asset_id") or ""))
    except studio.StudioError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/studio/song/separate")
async def studio_song_separate(body: dict[str, Any]) -> dict[str, Any]:
    """Musikvideo (seit 1.9.3): Gesang vom Song trennen ({asset_id, project_id?}), läuft im Hintergrund weiter. Die
    Begleitung (Song ohne Gesang) kommt in den Projektordner und steht am Song; Szenen mit song_sync "backing" nehmen
    sie. Antwort: Stand wie GET."""
    from . import music_video
    folder = ""
    if body.get("project_id"):
        try:
            folder = studio.project_folder(studio.load(str(body["project_id"])))
        except studio.StudioError as e:
            raise HTTPException(404, str(e)) from e
    try:
        return await music_video.start(str(body.get("asset_id") or ""), folder)
    except music_video.MusicVideoError as e:
        raise HTTPException(400, str(e)) from e


@app.get("/api/studio/song/separate")
async def studio_song_separate_state(asset_id: str) -> dict[str, Any]:
    """Stand der Trennung: done (backing_asset_id), running, error (error), none (missing: was fehlt)."""
    from . import music_video
    return await asyncio.to_thread(music_video.state, asset_id)


@app.post("/api/studio/projects/{pid}/transcribe")
async def studio_transcribe(pid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Untertitel aus der Originalaufnahme (seit 1.9.3): Whisper large-v3 erkennt den Ton eines Clips ({clip_id,
    language: "auto" | "tr" | "de" | …}); die Sätze kommen zeitgenau auf die Untertitel-Textspur (im Export
    eingebrannt) und ins SRT. Läuft im Hintergrund weiter; Antwort: Stand wie GET."""
    from . import music_video, transcript
    try:
        return await transcript.start(pid, str(body.get("clip_id") or ""), str(body.get("language") or "auto"))
    except studio.StudioError as e:
        raise HTTPException(404, str(e)) from e
    except music_video.MusicVideoError as e:
        raise HTTPException(400, str(e)) from e


@app.get("/api/studio/projects/{pid}/transcribe")
async def studio_transcribe_state(pid: str, clip_id: str) -> dict[str, Any]:
    """Stand: running, done (lines, blocks, track), error (error), none. missing nennt, was für Whisper fehlt."""
    from . import transcript
    st = transcript.state(pid, clip_id)
    if st.get("status") == "none":
        st["missing"] = await asyncio.to_thread(transcript._ready)
        st["languages"] = transcript.LANGUAGES
    return st


@app.get("/api/studio/projects/{pid}/conform")
async def studio_conform_plan(pid: str) -> dict[str, Any]:
    """Was „Übernehmen“ täte (neue Clips, ausgetauschtes Material, Überdeckungen), ohne etwas zu ändern."""
    p = await asyncio.to_thread(studio.refresh, pid)
    return await asyncio.to_thread(studio.conform_plan, p)


@app.get("/api/studio/projects/{pid}/package/info")
async def studio_package_info(pid: str) -> dict[str, Any]:
    return await asyncio.to_thread(studio.package_info, pid)


@app.get("/api/studio/projects/{pid}/package")
async def studio_package(pid: str, masters: bool = False) -> FileResponse:
    """Projekt als ZIP mit allem Material zum Herunterladen (auf Wunsch mit den verlustfreien Kopien)."""
    path, name = await asyncio.to_thread(studio.build_package, pid, masters)
    return FileResponse(path, media_type="application/zip", filename=name,
                        background=BackgroundTask(path.unlink, missing_ok=True))


@app.post("/api/studio/import")
async def studio_import(file: UploadFile) -> dict[str, Any]:
    """Studio-Paket (.zip) oder Projektdatei (.json) einlesen; gibt das neue Projekt zurück."""
    folder = config.DATA_DIR / "studio" / "pakete"
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / f"import-{db.new_id('imp')}{Path(file.filename or 'x.zip').suffix.lower()}"
    try:
        with tmp.open("wb") as fh:
            await asyncio.to_thread(shutil.copyfileobj, file.file, fh, 1 << 20)
        p = await asyncio.to_thread(studio.import_package, tmp)
    finally:
        tmp.unlink(missing_ok=True)
    jobs.publish({"type": "assets.changed"})
    # Prüfbericht gleich mit: was hier nicht rechnet oder ins Leere zeigt (etwa ein Projekt aus der Mac-Fassung),
    # samt Vorschlag; der Befehl project.repair wendet ihn an
    return {**await asyncio.to_thread(studio.view, p), "issues": await asyncio.to_thread(studio.check, p)}


@app.post("/api/assets/{asset_id}/reveal")
async def asset_reveal(asset_id: str, request: Request) -> dict[str, Any]:
    """Speicherort im Explorer öffnen, die Datei markiert. Nur für diesen Rechner: Im LAN-Betrieb würde sonst ein
    anderes Gerät hier Fenster öffnen."""
    if not _is_local(request.headers, request.client):
        raise HTTPException(403, t("Den Speicherort öffnet nur der Rechner, auf dem NVAI-open läuft.",
                                   "Only the computer running NVAI-open can open the folder."))
    asset = db.get_asset(asset_id)
    path = config.ASSET_DIR / asset.filename if asset else None
    if path is None or not path.exists():
        raise HTTPException(404, t("Datei nicht gefunden", "File not found"))
    await asyncio.to_thread(folders.reveal, path)
    return {"ok": True, "path": str(path)}


# ---------------------------------------------------------- Live-Feed

@app.websocket("/ws")
async def ws_events(ws: WebSocket) -> None:
    # Die HTTP-Middleware sieht WebSockets nicht -- deshalb hier dieselbe Pruefung.
    # Schliessen vor accept() lehnt schon den Handshake ab (HTTP 403).
    if not _authorized(ws.headers, ws.client):
        await ws.close(code=1008)
        return
    await ws.accept()
    q = jobs.subscribe()
    try:
        while True:
            try:
                event = await asyncio.wait_for(q.get(), timeout=20.0)
            except TimeoutError:
                await ws.send_json({"type": "ping"})
                continue
            await ws.send_json(event)
    except WebSocketDisconnect:
        pass
    finally:
        jobs.unsubscribe(q)


# ------------------------------------------------------ Statische Files

# Typen, die Python selbst nicht kennt. Ohne den korrekten Typ liefert
# FileResponse application/octet-stream, womit manche Viewer nichts anfangen.
EXTRA_MIME = {
    ".glb": "model/gltf-binary",
    ".gltf": "model/gltf+json",
    ".webm": "video/webm",
    ".ply": "application/octet-stream",
}


# Im Schema stand vorher application/json -- geliefert wird aber die Datei selbst.
@app.get("/files/{filename:path}", response_class=FileResponse, responses={200: {
    "description": "Die Asset-Datei; der Typ folgt der Endung (png, wav, webm, glb ...). Seit 0.5.15 auch in einem "
                   "Unterordner (Studio/<Projekt>/…), je Abschnitt URL-kodiert",
    "content": {"image/*": {}, "audio/*": {}, "video/*": {}, "model/gltf-binary": {},
                "application/octet-stream": {}},
}})
async def serve_file(filename: str) -> FileResponse:
    # Kein Pfad-Traversal: nur Pfade innerhalb des Asset-Ordners (db.asset_file)
    path = db.asset_file(filename)
    if path is None or not path.is_file():
        raise HTTPException(404, t("Datei nicht gefunden", "File not found"))
    media_type = EXTRA_MIME.get(path.suffix.lower())
    return FileResponse(path, media_type=media_type)


_frontend_dist = config.ROOT / "frontend" / "dist"
if _frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(_frontend_dist), html=True), name="frontend")


def run() -> None:
    import uvicorn

    # Frist beim Beenden wie in serve.py: Ohne sie wartet uvicorn auf jede offene Verbindung, und ComfyUI bleibt liegen
    uvicorn.run(app, host=config.API_HOST, port=config.API_PORT, log_level="info", timeout_graceful_shutdown=5)


if __name__ == "__main__":
    run()
