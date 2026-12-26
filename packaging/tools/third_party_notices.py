"""Builds THIRD_PARTY_NOTICES.txt for the Windows setup and the repository.

    python packaging/tools/third_party_notices.py <output file> [--addon-licenses <file>]

The notices are generated from what is actually shipped, not maintained by hand:
- npm packages bundled into frontend/dist (runtime dependencies of frontend/package.json,
  followed recursively through node_modules, plus three.js as peer dependency of
  model-viewer), each with its full license text from node_modules;
- uv (bundled as tools/uv.exe), license texts from packaging/windows/licenses/uv;
- ComfyUI (GPL-3.0, its complete source is shipped in external/comfyui together with its
  LICENSE file);
- the FLUX 3 prompt-upsampler system prompts in server/nvai/flux3_pup_prompts.json, taken
  from Black Forest Labs' Apache-2.0 inference code;
- optionally a text file with the notices of the PhotoCraft add-on (--addon-licenses).
Python packages are not shipped: the setup downloads them from PyPI and the PyTorch index;
their exact versions are listed in packaging/windows/locks.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FRONTEND = REPO / "frontend"
LICENSE_NAMES = ("LICENSE", "LICENSE.md", "LICENSE.txt", "LICENCE", "license", "LICENSE-MIT")


def _license_text(pkg_dir: Path) -> str:
    text = "(No license file in the package; license field: see package.json.)"
    for name in LICENSE_NAMES:
        f = pkg_dir / name
        if f.exists():
            text = f.read_text(encoding="utf-8", errors="replace").strip()
            break
    # Apache-2.0 section 4(d): a NOTICE file has to travel with the code.
    for name in ("NOTICE", "NOTICE.md", "NOTICE.txt"):
        f = pkg_dir / name
        if f.exists():
            text += "\n\nNOTICE:\n" + f.read_text(encoding="utf-8", errors="replace").strip()
            break
    return text


def npm_packages() -> list[tuple[str, str, str, str]]:
    """(name, version, license, text) for all bundled runtime packages."""
    nm = FRONTEND / "node_modules"
    seen: dict[str, tuple[str, str, str, str]] = {}

    def walk(name: str) -> None:
        if name in seen:
            return
        pkg = nm.joinpath(*name.split("/"))
        meta_file = pkg / "package.json"
        if not meta_file.exists():
            return
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        if name.startswith("@types/"):
            return                           # type definitions are not bundled
        license_ = meta.get("license") or "see license text"
        seen[name] = (name, meta.get("version", "?"), license_, _license_text(pkg))
        for dep in (meta.get("dependencies") or {}):
            walk(dep)
        for dep in (meta.get("peerDependencies") or {}):
            walk(dep)                        # e.g. three.js for model-viewer

    for dep in json.loads((FRONTEND / "package.json").read_text(encoding="utf-8"))["dependencies"]:
        walk(dep)
    return sorted(seen.values())


def main(argv: list[str]) -> int:
    out = Path(argv[0])
    addon = None
    if "--addon-licenses" in argv:
        addon = Path(argv[argv.index("--addon-licenses") + 1])
    uv_dir = REPO / "packaging" / "windows" / "licenses" / "uv"
    parts = [
        "NVAI-open - Third-Party Notices",
        "==========================",
        "",
        "NVAI-open itself is licensed under the MIT License (see LICENSE). It ships or uses the",
        "following third-party components, each under its own license.",
        "",
        "ComfyUI - GNU General Public License v3.0",
        "  https://github.com/comfyanonymous/ComfyUI",
        "  The complete source code is included in external\\comfyui together with its LICENSE",
        "  file. NVAI-open runs ComfyUI as a separate program and talks to it over HTTP.",
        "",
        "uv - MIT or Apache-2.0 (at your option)",
        "  https://github.com/astral-sh/uv - bundled as tools\\uv.exe, license texts below.",
        "",
        "TripoSG - MIT (optional 3D component)",
        "  https://github.com/VAST-AI-Research/TripoSG - source in external\\triposg together",
        "  with its LICENSE and NOTICE files. Its Python environment is downloaded during setup",
        "  (it includes pymeshlab, GPL-3.0, installed from PyPI - not shipped with the setup).",
        "",
        "Kandinsky T8 ComfyUI nodes (Comfyui-Kandinsky-T8, since 0.5.25) - MIT",
        "  https://github.com/T8mars/Comfyui-Kandinsky-T8 - source in",
        "  external\\comfyui\\custom_nodes\\Comfyui-Kandinsky-T8 together with its LICENSE file and the",
        "  retained license of Kandinsky Lab's code (vendor\\K6_VIDEO_LICENSE, MIT). The Kandinsky 6 models",
        "  are downloaded on request; their audio decoder (MMAudio) is CC BY-NC 4.0 and the video VAE",
        "  (HunyuanVideo) is under the Tencent Hunyuan Community License (see the model list).",
        "",
        "Lightricks ComfyUI-LTXVideo, IC-LoRA nodes (since 0.5.36) - LTX-2 Community License",
        "  NOT included in NVAI-open: for Layout-To-Render the first job downloads iclora.py and the four",
        "  files it needs, with their LICENSE, from https://github.com/Lightricks/ComfyUI-LTXVideo at a pinned",
        "  commit with checked SHA-256 into external\\comfyui\\custom_nodes\\nvai_ltxv_iclora.",
        "",
        "ComfyUI-LongCat-Avatar (since 1.12.0) - GPL-3.0, parts MIT",
        "  https://github.com/PedroMarinhoDev/ComfyUI-LongCat-Avatar - NOT included in NVAI-open: the first job",
        "  with LongCat-Video-Avatar downloads the needed files with their LICENSE at a pinned commit with",
        "  checked SHA-256 into ComfyUI's custom_nodes, where ComfyUI, a separate program, runs them. The",
        "  models (LongCat-Video-Avatar 1.6 by Meituan, MIT) are downloaded on request.",
        "",
        "MiniMax H3-Tiny ComfyUI nodes (since 0.5.35) - Apache-2.0",
        "  https://github.com/fuyi25/MiniMax-H3-Tiny (comfyui/__init__.py), copied unchanged as",
        "  external\\comfyui\\custom_nodes\\nvai_h3tiny.py with a header naming the source. The H3-Tiny",
        "  weights are downloaded on request and are a derivative of MiniMax H3 under the MiniMax H3",
        "  Community License (see the model list).",
        "",
        "Narrator voice (Qwen3-TTS, since 0.5.21)",
        "  Its Python environment is downloaded during setup into external\\qwen3tts: faster-qwen3-tts",
        "  (MIT, https://github.com/andimarafioti/faster-qwen3-tts), qwen-tts-hf (Apache-2.0, based on",
        "  https://github.com/QwenLM/Qwen3-TTS), transformers (Apache-2.0) and others; exact versions in",
        "  locks\\qwen3tts.lock. It uses the PyTorch of the ComfyUI environment.",
        "",
        "Chatterbox Multilingual (since 1.9.8) - MIT, Copyright (c) 2025 Resemble AI",
        "  https://github.com/resemble-ai/chatterbox - its code, unmodified, at a pinned commit in",
        "  external\\chatterbox\\code\\chatterbox with LICENSE-chatterbox; Perth audio watermarking - MIT,",
        "  Copyright (c) Resemble AI, https://github.com/resemble-ai/Perth, its code and pretrained watermark",
        "  model, unmodified, at a pinned commit in external\\chatterbox\\code\\perth with LICENSE-perth.",
        "  Its Python environment is downloaded during setup into external\\chatterbox: transformers",
        "  (Apache-2.0), diffusers (Apache-2.0), torchaudio (BSD-2-Clause), s3tokenizer (Apache-2.0), librosa",
        "  (ISC), conformer (MIT) and others; exact versions in locks\\chatterbox.lock. It uses the PyTorch of",
        "  the ComfyUI environment. The models (Chatterbox, MIT; WavLM-base-plus-sv for rating takes, CC BY-SA",
        "  3.0) are downloaded on request and keep their own licenses (see the model list).",
        "",
        "Jeveration (since 1.2.0) - Apache-2.0, Copyright 2026 The Jeveration Authors",
        "  https://github.com/Carol-lyh/Jeveration - its inference code, unmodified, at a pinned commit in",
        "  external\\jeveration\\code together with its LICENSE, NOTICE and THIRD_PARTY_NOTICES.md files.",
        "  Its Python environment is downloaded during setup into external\\jeveration: transformers",
        "  (Apache-2.0), flash-linear-attention (MIT), triton-windows (MIT), open_clip (MIT), timm",
        "  (Apache-2.0) and others; exact versions in locks\\jeveration.lock. It uses the PyTorch of the",
        "  ComfyUI environment. The models (Jeveration, Qwen3.5-4B, TA-TiTok, CLIP) are downloaded on",
        "  request and keep their own licenses (see the model list).",
        "",
        "Vulkan engine (since 0.5.34) - stable-diffusion.cpp, MIT, Copyright (c) 2023 leejet; ggml, MIT,",
        "  Copyright (c) 2023-2026 The ggml authors; libwebp, BSD-3-Clause, Google",
        "  https://github.com/leejet/stable-diffusion.cpp - only on cards without CUDA or ROCm: its Windows",
        "  Vulkan release is downloaded during setup into external\\sdcpp (pinned SHA-256 in",
        "  install-runtime.ps1), with the license texts stable-diffusion.cpp.txt and ggml.txt.",
        "",
        "audio.cpp (since 0.5.35) - Apache-2.0, Copyright 2026 ShugoAI LLC; ggml, MIT",
        "  https://github.com/0xShug0/audio.cpp - only on cards without CUDA or ROCm: its Windows Vulkan",
        "  release is downloaded during setup into external\\audiocpp (pinned SHA-256 in install-runtime.ps1),",
        "  with its LICENSE file. The models it runs keep their own licenses (see the model list).",
        "",
        "tela (since 1.9.11) - Business Source License 1.1 with an Additional Use Grant, ScrapeGraphAI Inc.",
        "  (d/b/a Sfumato AI), https://github.com/sfumato-ai/tela - only on NVIDIA RTX 30, 40 and 50, for",
        "  MiniMax H3: its Windows release (CUDA 13) is downloaded on the first MiniMax job into external\\tela",
        "  (pinned SHA-256 in server\\nvai\\engine.py), with its LICENSE. Free for private use and for",
        "  individuals or companies below USD 1M in total finances, not as a hosted service; each release",
        "  becomes Apache-2.0 four years after it appeared. With it comes the FFmpeg 9.1 essentials build,",
        "  GPL-3.0, by Gyan Doshi (https://github.com/GyanD/codexffmpeg), which tela calls for MP4 files.",
        "",
        "YuNet face detector (since 1.8.7) - MIT, Copyright (c) 2020 Shiqi Yu",
        "  https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet - the model file",
        "  server\\nvai\\face_detection_yunet_2023mar.onnx, used by \"Recompute face with sound\".",
        "",
        "Python (python-build-standalone) - Python Software Foundation License",
        "  Downloaded by uv during setup into python\\, license included there.",
        "",
        "Python packages (PyTorch, FastAPI, uvicorn, Pillow, huggingface_hub and others)",
        "  Downloaded from PyPI and the PyTorch index during setup, not shipped with the setup.",
        "  Exact versions: locks\\server.lock, locks\\comfyui.lock, locks\\qwen3tts.lock,",
        "  locks\\chatterbox.lock and locks\\jeveration.lock. Each",
        "  package's license is",
        "  in its *.dist-info folder after installation. asyncssh, for a remote GPU, is used under the",
        "  Eclipse Public License 2.0 (https://github.com/ronf/asyncssh).",
        "",
        "FLUX 3 prompt-upsampler system prompts - Apache-2.0",
        "  server\\nvai\\flux3_pup_prompts.json and the planning logic in",
        "  server\\nvai\\flux3_prompt.py are derived from Black Forest Labs' FLUX 3 inference",
        "  code (Apache License 2.0). Copyright Black Forest Labs.",
        "",
        "Microsoft Edge WebView2 Runtime (PhotoCraft add-on only)",
        "  Downloaded from Microsoft during setup if missing; subject to Microsoft's license.",
        "  The add-on's Python packages (pywebview with the WebView2 SDK, pythonnet and others)",
        "  are installed from PyPI during setup; they are listed in the add-on section below.",
        "",
        "NVAI-open for Mac",
        "  The Swift packages of the Mac app (flux-2-swift-mlx, mlx-swift, ml-stable-diffusion,",
        "  swift-transformers and others) are listed with their full license texts in",
        "  mac/NVAIMac/Resources/Third-Party-Notices.txt, shown in the app under Licenses.",
        "",
        "Models",
        "  NVAI-open contains no model weights. Models are downloaded from Hugging Face on request;",
        "  each model has its own license, shown in NVAI-open's model list (for example Apache-2.0",
        "  for Qwen-Image-2512, FLUX Kommunity License v1.0 for FLUX 3 Image Klein).",
        "",
        "Web interface (bundled npm packages)",
    ]
    packages = npm_packages()
    for name, version, license_, _ in packages:
        parts.append(f"  {name} {version} - {license_}")
    parts += ["", "", "License texts", "=============", ""]
    for name in ("LICENSE-MIT", "LICENSE-APACHE"):
        f = uv_dir / name
        if f.exists():
            parts += [f"--- uv: {name} ---", f.read_text(encoding="utf-8").strip(), ""]
    for name, version, _, text in packages:
        parts += [f"--- {name} {version} ---", text, ""]
    if addon and addon.exists():
        parts += ["", "PhotoCraft add-on", "=================", "",
                  addon.read_text(encoding="utf-8").strip(), ""]
    out.write_text("\n".join(parts) + "\n", encoding="utf-8")
    print(f"{out}: {len(packages)} npm packages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
