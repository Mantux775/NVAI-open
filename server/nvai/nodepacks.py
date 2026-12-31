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


# MAGI-2 (seit 1.15.0): die Knoten von Alisson Pereira dos Anjos, MAGI Model Community License v1.0 (nur nicht kommerziell),
# deshalb nie im Setup. Code am festen Commit gelesen: ins Netz geht nur der Bauknoten (entropack_builder.py, hier weggelassen),
# Prozesse sind nur nvidia-smi und ffmpeg. Angemeldet werden die Knoten, die NVAI-open braucht (magi2_node.py als __init__.py).
MG_REPO = "alisson-anjos/MAGI-2-ComfyUI"
MG_COMMIT = "0da35047acda70ace3acd2d5fbf1fa16e7436679"  # 0.2.10, 31.12.2026
MG_FILES = {
    "LICENSE": "c00b2ca0614dfd10165748d87413e9c9fabf2675a17f5ffdb4651f6beb459616",
    "NOTICE": "5393a1cec9500eb22ad139e1afaa8aa385286247438d76f1f43a0f87bf9d02c4",
    "nodes.py": "5928d37d69280f36af208e9d24d29caebdd7a55d49321f83acd3c9398c2bc47a",
    "backend/__init__.py": "751bab15eb7c395a80f8edf99d30b670ecaffacb051ed083962f342518fd5d6d",
    "backend/advisor.py": "c06a06ed6ae8cec722b6dc9c851ed7eeb20c99b26f1a5cf2e33e4933a1a89eda",
    "backend/attention.py": "21700ea370d83ba7fead631a44af909c8f51d50783d62fa95577a7ef0a7a320f",
    "backend/card_memory.py": "7b14311a3eb6148d06669f3d43dc546dd2e6049027e26234cc9387bd540499a6",
    "backend/clips.py": "bdb27544c781bb17247dc04a2847c6f26e6f57d2a6a1ff92c7eae46bb60fa872",
    "backend/entropack_kernels.py": "b47ae46203b3b205c92e4276b992bcde5d344d029e1afbc7c2269f85103a9165",
    "backend/entropack_ops.py": "d96e4d242812872d004f8ea3c41b8de31c621ee669989d14e2463165ef629857",
    "backend/entropack_telemetry.py": "b72f60802ea2810b952a0bdf74cd4b37b976cb80a36b9c5dffdbfaf7c74ff3f3",
    "backend/expert_kernels.py": "6541bacc099ec2f4cee91a2cb202bdb279ca506746ba879a90cbd325f5a006c2",
    "backend/film.py": "11467926c801d8fea04d22594dd0dbabc6b60945899b9f9f7c45920899c0a64a",
    "backend/gate_budget.py": "7b2adee80671ce9650d6ded8d23f75aec5ee1615c422c38fbf44ea739d417c9c",
    "backend/head_stream.py": "a4822aead2ff30ce3658008a3efdc110ca28349f067157ee8761d496058b5856",
    "backend/int8_experts.py": "99bac7bba13a88c65f4bbd2a6df5744187bf4a48ce5d8d98566877265aa78318",
    "backend/kept_ram.py": "5425a862ac8edeee232558639cedf9ada1505e66ee0d88d350430a912b033b48",
    "backend/kitchen.py": "f5d33e2805253ed411170e10fccd60e0eb2e190f62cd5270e98809ab16806046",
    "backend/local_attention.py": "84a2814f4a7e2f1124b86727554515d417b9f7f99a12b3c9ac0824155446f1b7",
    "backend/long_video.py": "fe1774bd5bf70c0919b15311ba6197134e1bff8e57a62f1300a4e98147282eaa",
    "backend/lora.py": "900437f5b2685cfb148487b6bdfb7afecc2fd315ed329c312af4f2009dd1fe06",
    "backend/monitor.py": "7006cef76441d413cce01cd63b046483a02b9d11582650f7654e5902f21e73ee",
    "backend/paths.py": "db0ddcd14449017fc73c0d41419f1b15aa387ac94c223078d42b455a8ad9bf61",
    "backend/pipeline.py": "bff9535782804ff95975e393ad8edaa49599179f0b78845466fe008a1df5c45c",
    "backend/pread_safetensors.py": "f1214d1714b4ec7302c99dbcf063e13382dc33cc789b5833af721bfced12381c",
    "backend/progressive_experts.py": "75250aaeaef53bc2ffbe6c0541aa78eff0eeaaf0f3579a0ac5ba280d7d9d032b",
    "backend/prompt_format.py": "bef03bb6e29e828460d7f6f68ef9917b2fc05df8723c2de9c0acae2441c6f2f3",
    "backend/qwen_w4a8.py": "81a067f9c1b51ff155b24ed1c0261f6abec6c97110b33cc1b6ba2a06291252cd",
    "backend/refiner.py": "7c2d50d6b86531e85ce7788b4ba01661b8496b227465f1b4be3f8cbeb69844a5",
    "backend/refiner_quant.py": "8e5bbfff7a1a98c92f72a77c7bfac6fca5aba4b964f0f4f43cf0967fd1f5aa8c",
    "backend/rocm_guard.py": "7089fe8cfd62a603c5812a2af7ce3033aa3ad8cd231767a61b14e66924db39b7",
    "backend/samplers.py": "27a3e58318fc3eecb6de06c18710733b017e2ce3d93cf62d38db77180ce3b3d2",
    "backend/saved_clip.py": "5d7f8398aa67f949aff27f77e9635795a85a6515f389891ad2a2b88871bedc55",
    "backend/similar_attention.py": "c81e103bfc59e93493d27e22bb9f33c2aea6c3fd1af326e0fe8a49b494240ff0",
    "backend/slab_plan.py": "f46b080a2474a28827e4e2f9cde4dd97260f3a9fff414cfe8d92907f4f52fc49",
    "backend/small_start.py": "098c346b29f540091142f1a6135d79768d1c2a23b2fce91cdbcb0d6af8a89e9e",
    "backend/speed.py": "46a83e7a9382bc4ba434b4d78f8dbc65c7ae7dca56409a77ffc778272bd3c511",
    "backend/stream_kernels.py": "712495c2e3718d83d64fe9a9c938a1e65e4edf783cf406d5bd2726236f070f30",
    "backend/times.py": "e81d3a13a2f6a643192884a55d8ba4c7e7426e94f7b2ca1a377669ce40070f33",
    "backend/unipc_rf.py": "879ec93e78224da92fb2b920be3ab22c32c57978d9418b05c3e64559fe7a83c1",
    "backend/w4a8_ops.py": "4cd410e30c5a66b2986dcda20e1d28132d4dc9d41ff0c7862de6dfd391cfa25c",
    "backend/native/__init__.py": "722915f466f5814c89ae67db2b1db8429e27ac1ac6edf63970c9090fda4f03b7",
    "backend/native/config.py": "171c7e91cc9526240ac80b5b7f59384ee3d7758dcf367e312c832528e353fec8",
    "backend/native/ear_vae.py": "6e56551c5eeb0ec492fead1f5227b6b9cb4fb2834f14440d4efc7de8cf7bc8ee",
    "backend/native/magi2.json": "a55873e29743ea1680e962b656a108ee77ae0f04c1467ac5e72fc00796f0a1da",
    "backend/native/parallel.py": "431f6bf3f723a2bfb61b1dbf7c6ec5aa7fa2ddaab2fb10ae882be5eba68d4010",
    "backend/native/references.py": "bf06b6a6120cc8d9b06d4f883525ab7f9784f4de5addd8526f477ebe2b0abb14",
    "backend/native/sampling.py": "fc32be9ea052fa5f913b1853293ceb1349fc54b9cf4f967b6c2aa14bf98fa8f3",
    "backend/native/sequence.py": "de467a18bebdce85f7e1241defcb86335b9f8ec12c3ad3931c5b2fe0b799aaa1",
    "backend/native/text_encoder.py": "aec1d9a0c635ab0b6bf15c9b5ac339c2c57c4ed7f5b653e14164e3db8155b623",
    "backend/native/transformer.py": "bcb00d9831d96c096452b07847cea05dc68424c6322f0b72b16022ac1a947e5e",
    "backend/native/turbo_vaed.py": "b6f2ad63303ad960db1ea1aafd3e402303e38eece3c7cec9fa57b374e750453b",
    "backend/native/vae2_2.py": "1bc692d4296fe0c3c6a8614bf1586fe8d32ab227899104eeadc9e177823e9c20",
    "backend/native/licenses/Apache-2.0.txt": "cbd20acc4a1183ebadd4a791839db13d9ea48034fa1fe032f4e7cb4a1d08bd95",
}
MG_DIR = "nvai_magi2"
MG_NODES = ("MAGI2Sampler", "MAGI2Refiner", "MAGI2Decode")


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


def mg_dir() -> Path:
    return config.COMFY_ROOT / "custom_nodes" / MG_DIR


async def ensure_magi2() -> bool:
    """Die MAGI-2-Knoten wie oben: True = neu abgelegt, ComfyUI muss neu starten."""
    init = Path(__file__).with_name("magi2_node.py").read_text(encoding="utf-8")
    return await _install(MG_REPO, MG_COMMIT, MG_FILES, mg_dir(), init)
