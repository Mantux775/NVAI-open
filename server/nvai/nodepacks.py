"""ComfyUI-Knoten, die NVAI-open bei Bedarf von GitHub nachlaedt, statt sie mitzuliefern (seit 0.5.36).

Nutzer 22.11.2026: „lade das knotenpaket bei bedarf von github nach“. Layout-To-Render (IC-LoRA fuer LTX-2.5) und seit
1.9.13 auch „Im Video tauschen“ (Aussehen aendern, Bewegung uebernehmen: Union-Control) brauchen die Knoten
LTXICLoRALoaderModelOnly und LTXAddVideoICLoRAGuide aus Lightricks' ComfyUI-LTXVideo. Das Paket steht unter der LTX-2
Community License, nicht MIT, deshalb liegt es weder im Setup noch im oeffentlichen Repo: Der erste Auftrag, der sie
braucht, laedt die noetigen Dateien vom festen Commit, prueft jede gegen ihre SHA-256 und legt sie mit
der Lizenzdatei nach custom_nodes/nvai_ltxv_iclora. Nur diese Dateien, mit eigener __init__.py: Das ganze Paket laedt
beim Start Module, die colour-science, kornia, openimageio und diffusers brauchen, die im ComfyUI-venv fehlen.
"""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import httpx

from . import config
from .i18n import t

LTXV_REPO = "Lightricks/ComfyUI-LTXVideo"
LTXV_COMMIT = "ced6bad92b82f90028e1e1fd5a37527302550fc5"  # 12.11.2026
LTXV_FILES = {
    "iclora.py": "5737824a18438b6b5782836f1c606e47caa175d9efa93f56c4cbf9f91b5c72e5",
    "iclora_attention.py": "830248fb9e978bdcf61c4fc37f1ce4bf71ec37df40623890e7329594e096c0c9",
    "latents.py": "09c52b496ac183527682c77fd038eccbaca6894c75a33ea0c4bb0fdc2073bc16",
    "nodes_registry.py": "2e7d02a6d94faceb4e2d8fed0e0b9a7085dccec84d1c1e90ba4383705bf57982",
    "tiled_fusion_plan.py": "2a0358d011b875fcd7225859b8771caa7133f36b02ce2c47eeec82f6c2f84421",
    "LICENSE": "7c8ef302fa1444a3a5650c2dfa09c6927a52b233202431023abb32519f354397",
}
LTXV_DIR = "nvai_ltxv_iclora"
LTXV_NODES = ("LTXAddVideoICLoRAGuide", "LTXICLoRALoaderModelOnly")
INIT = f'''# NVAI-open: nur die IC-LoRA-Knoten aus Lightricks' ComfyUI-LTXVideo (Commit {LTXV_COMMIT[:7]}), bei Bedarf von
# GitHub geladen (server/nvai/nodepacks.py). Die Dateien dieses Ordners ausser dieser stehen unter der LTX-2 Community
# License (LICENSE).
from . import iclora  # noqa: F401  (traegt die Knoten in nodes_registry ein)
from .nodes_registry import NODE_CLASS_MAPPINGS as _ALL, NODE_DISPLAY_NAME_MAPPINGS as _NAMES

_KEEP = {LTXV_NODES!r}
NODE_CLASS_MAPPINGS = {{k: v for k, v in _ALL.items() if k in _KEEP}}
NODE_DISPLAY_NAME_MAPPINGS = {{k: v for k, v in _NAMES.items() if k in _KEEP}}
'''


# H3 Ripple (seit 1.9.4): WepeNerds Knoten, die ein oder
# mehrere bearbeitete Bilder eines Clips auf den ganzen Clip übertragen (MiniMax H3 FL2VA mit der Pika-Flex- und der
# Ripple-LoRA), Bewegung, Timing und Ton bleiben. MIT. Nur die Dateien der Ripple-Knoten mit eigener __init__.py: Das
# ganze Paket meldet Web-Routen und Browser-Teile an, die NVAI-open nicht braucht. Code am festen Commit geprüft: keine
# Prozesse, kein Netz, Dateien nur im Eingangsordner von ComfyUI.
WN_REPO = "WepeNerd/ComfyUI-WepeNerd"
WN_COMMIT = "bc7a4d4460f1a2f04cb4d05d1df4fd4b8ff52107"  # 19.11.2026
WN_FILES = {
    "ripple_node.py": "d469462889449a15fb67d5ec2b8fec4fa072bfbf228af5b0aaa7ff2186c5bd24",
    "ripple_core.py": "fa4277eee5e5a94660bf4a448e91b3ca604834198581a82789f8d84b9e90a115",
    "load_video_node.py": "14074778aa733e3f69fb6ee6af2d8559d9cf050a3b19dc13824c42b70a913006",
    "frame_number_node.py": "ef14fc2d6fe1376e1128f9b0cde547b03e57d6cb8612e9ae166aec10c378ab44",
    "frame_number_presets.json": "2c3dab40bf9e434fd857256a5afc1153f5804a0b188bdeb5d782937d40c78f05",
    "save_video_node.py": "dfcb166e7a08b18f8a949fac2d08382ded5fdd9d1abd6ac9121f916811fb5f9e",
    "LICENSE": "65865fa99d8c6f0e31619b035d4496ef945c4cd49547e08921b79201b4a53394",
}
WN_DIR = "nvai_wepenerd_ripple"
WN_NODES = ("WN_RippleClip", "WN_RippleApply", "WN_RippleOutput")
WN_INIT = f'''# NVAI-open: nur die H3-Ripple-Knoten aus WepeNerds ComfyUI-WepeNerd (Commit {WN_COMMIT[:7]}, MIT, siehe LICENSE),
# bei Bedarf von GitHub geladen (server/nvai/nodepacks.py).
from .ripple_node import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS  # noqa: F401
'''


# LongCat-Video-Avatar 1.6 (seit 1.12.0): PedroMarinhoDevs Knoten, GPL-3.0 (Teile MIT, siehe NOTICE), deshalb wie das Paket
# von Lightricks nie im Setup. Code am festen Commit gelesen: kein Netz, keine Prozesse, Dateien nur in ComfyUIs Ordner für
# Zwischendateien. ComfyUI selbst kann LongCat noch nicht (Pull Request 17831 offen). Den Ablauf rechnet der eigene Knoten
# NVAILongCatAvatar (longcat_node.py, hier als __init__.py daneben gelegt).
LC_REPO = "PedroMarinhoDev/ComfyUI-LongCat-Avatar"
LC_COMMIT = "31fbd2209aeaa4c81534a23266f635832336d211"
LC_FILES = {
    "nodes.py": "3e162984c52fe31611bdd28584000a53e39c81b75d210383c90b65aadde88a82",
    "longcat_avatar/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "longcat_avatar/distill.py": "f8efd5c32c5865452b2f93d40186b60521a1d88e188ac660bc10a6bc7bc61c6e",
    "longcat_avatar/loader.py": "6105486f8382c966a6cfb5b5a86709ab6128014f3545a4a53a990dac5db22b7a",
    "longcat_avatar/model.py": "cb2d899801ae1feaf02d305f4af6834f13d775fe0105e5de6d64c8837441e032",
    "longcat_avatar/model_base.py": "72a57841226ac2c30e1258b9e590e7340e0266e65498b2871df040d7ca39dc79",
    "longcat_avatar/video_io.py": "2b51fafbdc43b314ac44fe858e85a9058828a3a2935c04b0dc9b48aadbcddc6f",
    "LICENSE": "e57f1c320b8cf8798a7d2ff83a6f9e06a33a03585f6e065fea97f1d86db84052",
    "LICENSE-MIT": "dfdbf36556065706ef8b26e5866acb85209b6465af0395578d38b63470e0bed0",
    "NOTICE": "c83d5b810d7ef2769287b2b48dab4e9cd26f08993f222df74251802527212cc3",
}
LC_DIR = "nvai_longcat_avatar"
LC_NODES = ("NVAILongCatAvatar", "LongCatAvatarModelLoader", "LongCatAvatarAudioEncode")


def _installed(dest: Path, files: dict[str, str]) -> bool:
    if not (dest / "__init__.py").exists():
        return False
    for name, sha in files.items():
        f = dest / name
        if not f.exists() or hashlib.sha256(f.read_bytes()).hexdigest() != sha:
            return False
    return True


async def _install(repo: str, commit: str, files: dict[str, str], dest: Path, init: str) -> bool:
    """Legt die Dateien vom festen Commit ab, wenn sie fehlen oder abweichen, jede gegen ihre SHA-256 geprüft. True =
    neu abgelegt, ComfyUI muss dann neu starten, um sie zu laden."""
    if _installed(dest, files):
        own = dest / "__init__.py"
        if own.read_text(encoding="utf-8") == init:
            return False
        own.write_text(init, encoding="utf-8")  # nur unsere eigene Datei hat sich mit einem Update geändert
        return True
    tmp = dest.with_name(dest.name + ".new")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=httpx.Timeout(60.0, connect=30.0)) as client:
            for name, sha in files.items():
                r = await client.get(f"https://raw.githubusercontent.com/{repo}/{commit}/{name}")
                r.raise_for_status()
                if hashlib.sha256(r.content).hexdigest() != sha:
                    raise RuntimeError(t(f"{repo}: {name} hat nicht die erwartete Prüfsumme",
                                         f"{repo}: {name} does not have the expected checksum"))
                (tmp / name).parent.mkdir(parents=True, exist_ok=True)
                (tmp / name).write_bytes(r.content)
        (tmp / "__init__.py").write_text(init, encoding="utf-8")
        shutil.rmtree(dest, ignore_errors=True)
        tmp.rename(dest)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return True


def ltxv_dir() -> Path:
    return config.COMFY_ROOT / "custom_nodes" / LTXV_DIR


async def ensure_ltxv_iclora() -> bool:
    """Legt die Layout-Knoten ab, wenn sie fehlen oder nicht dem festen Stand entsprechen. True = neu abgelegt, ComfyUI
    muss dann neu starten, um sie zu laden."""
    return await _install(LTXV_REPO, LTXV_COMMIT, LTXV_FILES, ltxv_dir(), INIT)


def wn_dir() -> Path:
    return config.COMFY_ROOT / "custom_nodes" / WN_DIR


async def ensure_wepenerd_ripple() -> bool:
    """Die H3-Ripple-Knoten wie oben: True = neu abgelegt, ComfyUI muss neu starten."""
    return await _install(WN_REPO, WN_COMMIT, WN_FILES, wn_dir(), WN_INIT)


def lc_dir() -> Path:
    return config.COMFY_ROOT / "custom_nodes" / LC_DIR


async def ensure_longcat() -> bool:
    """Die LongCat-Knoten wie oben: True = neu abgelegt, ComfyUI muss neu starten."""
    init = Path(__file__).with_name("longcat_node.py").read_text(encoding="utf-8")
    return await _install(LC_REPO, LC_COMMIT, LC_FILES, lc_dir(), init)
