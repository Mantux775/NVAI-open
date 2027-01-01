<#
  Builds packaging\windows\build\NVAI-open-Setup-<version>.exe.

    packaging\windows\build-setup.ps1 [-Addon <folder> | -WithoutAddon]

  Assembles build\stage - only what belongs into the setup - and runs Inno Setup:
    app\server            NVAI-open code (without venv), pyproject.toml, openapi.json
    app\frontend\dist     the built web interface (run "npm run build" in frontend first)
    app\external\comfyui  ComfyUI exactly at the tested tag (local git archive, otherwise
                          downloaded from GitHub)
    app\tools\uv.exe      fetches Python and the packages from app\locks during setup
    addon\                PhotoCraft add-on (bridge\, panel\, requirements.lock), optional
  The version comes from server\nvai\__init__.py.

  Requirements on the build machine: Inno Setup 6 (winget install JRSoftware.InnoSetup),
  uv on PATH, Python 3 for the notices generator.
  Add-on folder: -Addon, otherwise $env:NVAI_ADDON_DIR, otherwise photocraft-addon\dist\addon
  in this repository (built with photocraft-addon\tools\build_addon.py). A missing add-on stops the
  build at once; -WithoutAddon builds the setup without the PhotoCraft component on purpose.
#>
param([string]$Addon = "", [switch]$WithoutAddon)
$ErrorActionPreference = "Stop"

$here = $PSScriptRoot
$repo = (Resolve-Path (Join-Path $here "..\..")).Path
$build = Join-Path $here "build"
$stage = Join-Path $build "stage"
$app = Join-Path $stage "app"
$comfyTag = "v0.50.0"
if (-not $Addon) {
    $Addon = if ($env:NVAI_ADDON_DIR) { $env:NVAI_ADDON_DIR } else { Join-Path $repo "photocraft-addon\dist\addon" }
}
if (-not $WithoutAddon -and -not (Test-Path (Join-Path $Addon "requirements.lock"))) {
    throw "No PhotoCraft add-on in $Addon - pass -Addon <folder>, or -WithoutAddon to build the setup without it."
}

$version = (Select-String -Path "$repo\server\nvai\__init__.py" -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
$iscc = Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) { throw "Inno Setup missing: winget install JRSoftware.InnoSetup --scope user" }
$uvExe = (Get-Command uv -ErrorAction Stop).Source
$python = (Get-Command python -ErrorAction Stop).Source

function Copy-Tree($from, $to) {
    robocopy $from $to /E /XD __pycache__ .venv node_modules /XF *.pyc /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy ${from} -> ${to}: exit $LASTEXITCODE" }
}

Write-Host "NVAI-open ${version}: staging in $stage" -ForegroundColor Cyan
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory -Force $app | Out-Null

# Server (with the mesh workers: server\workers\triposg_worker.py)
Copy-Tree "$repo\server\nvai" "$app\server\nvai"
Copy-Tree "$repo\server\workers" "$app\server\workers"
Copy-Item "$repo\server\pyproject.toml", "$repo\server\openapi.json" "$app\server\"
# The guide for AI agents: the MCP tool guide(topic) reads it from <app>\docs (since 1.5.0)
New-Item -ItemType Directory -Force "$app\docs" | Out-Null
Copy-Item "$repo\docs\AGENTS_MCP.md" "$app\docs\"
# ... and since 1.7.0 the best settings by task, guide("best")
Copy-Item "$repo\docs\SETTINGS.md" "$app\docs\"
# ... since 1.9.3 the music video recipe, guide("music_video"), and the green screen page, guide("greenscreen")
Copy-Item "$repo\docs\MUSIC_VIDEO.md" "$app\docs\"
Copy-Item "$repo\docs\GREENSCREEN.md" "$app\docs\"
# ... since 1.9.14 the MiniMax H3 page with the overview for agents, guide("minimax")
Copy-Item "$repo\docs\MINIMAX_QUALITY.md" "$app\docs\"
Copy-Item "$repo\docs\PERFORMANCE.md" "$app\docs\"

# Web interface - must be built beforehand (npm run build); testers need no Node
# A plain `vite build` empties dist, and the check player goes missing with it: only `npm run build` makes both
foreach ($page in "index.html", "NVAI-Pruefer.html") {
    if (-not (Test-Path "$repo\frontend\dist\$page")) { throw "frontend\dist\$page missing: run 'cd frontend; npm run build' first." }
}
Copy-Tree "$repo\frontend\dist" "$app\frontend\dist"

# Source archives are kept in the build folder under their tag or commit: GitHub limits requests per network (22 Dec
# 2026: "429 rate-limited", the build stopped). Downloaded next to the target and renamed, so a broken-off download
# never counts as complete.
function Get-Archive([string]$url, [string]$file) {
    if (Test-Path $file) { Write-Host "  reusing $(Split-Path $file -Leaf)"; return }
    Invoke-WebRequest $url -OutFile "$file.part"
    Move-Item -Force "$file.part" $file
}

# ComfyUI from the tag, not from a working tree: no models, no venv, no outputs
$zip = Join-Path $build "comfyui-$comfyTag.zip"
$comfyDest = Join-Path $app "external\comfyui"
if (Test-Path "$repo\external\comfyui\.git") {
    git -C "$repo\external\comfyui" archive --format=zip -o $zip $comfyTag
    if ($LASTEXITCODE -ne 0) { throw "git archive $comfyTag failed" }
    Expand-Archive $zip $comfyDest
} else {
    Get-Archive "https://github.com/comfyanonymous/ComfyUI/archive/refs/tags/$comfyTag.zip" $zip
    $tmp = Join-Path $build "comfyui-extract"
    if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
    Expand-Archive $zip $tmp
    # The GitHub archive has one top folder (ComfyUI-0.46.0). Move-Item does not create the
    # parent folder (only Expand-Archive above does), so make app\external first.
    New-Item -ItemType Directory -Force (Split-Path $comfyDest) | Out-Null
    Move-Item (Get-ChildItem $tmp -Directory | Select-Object -First 1).FullName $comfyDest
    Remove-Item -Recurse -Force $tmp
}

# TripoSG (image to 3D, MIT) for the optional 3D component - same pinned commit as tested
$triposgCommit = "fc5c40990181e2a756c4e0b1c2f4d6b5202faf8c"
$triposgDest = Join-Path $stage "triposg"
$tzip = Join-Path $build "triposg-$($triposgCommit.Substring(0, 12)).zip"
if (Test-Path "$repo\external\triposg\.git") {
    git -C "$repo\external\triposg" archive --format=zip -o $tzip $triposgCommit
    if ($LASTEXITCODE -ne 0) { throw "git archive TripoSG failed" }
    Expand-Archive $tzip $triposgDest
} else {
    Get-Archive "https://github.com/VAST-AI-Research/TripoSG/archive/$triposgCommit.zip" $tzip
    $tmp = Join-Path $build "triposg-extract"
    if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
    Expand-Archive $tzip $tmp
    Move-Item (Get-ChildItem $tmp -Directory | Select-Object -First 1).FullName $triposgDest
    Remove-Item -Recurse -Force $tmp
}

# Kandinsky 6 (since 0.5.25): the node package Comfyui-Kandinsky-T8 (T8mars, MIT) in ComfyUI's custom_nodes, pinned
# to the tested commit (0.1.4). Without test evidence, tests and sample pictures (7 MB); example_inputs stays as an
# empty folder, otherwise the package warns at every start. Its only extra Python package (librosa) is in comfyui.lock.
$k6Commit = "0209499c3bd350c109238af5be31a8ab8e1eb7ef"
$k6zip = Join-Path $build "kandinsky-t8-$($k6Commit.Substring(0, 12)).zip"
if (-not (Test-Path $k6zip)) {
    Invoke-WebRequest "https://github.com/T8mars/Comfyui-Kandinsky-T8/archive/$k6Commit.zip" -OutFile $k6zip
}
$k6tmp = Join-Path $build "kandinsky-t8-extract"
if (Test-Path $k6tmp) { Remove-Item -Recurse -Force $k6tmp }
Expand-Archive $k6zip $k6tmp
$k6src = (Get-ChildItem $k6tmp -Directory | Select-Object -First 1).FullName
$k6dest = Join-Path $comfyDest "custom_nodes\Comfyui-Kandinsky-T8"
New-Item -ItemType Directory -Force (Join-Path $k6dest "example_inputs") | Out-Null
foreach ($item in @("__init__.py", "example_inputs.py", "model_downloads.py", "kandinsky6", "example_workflows", "web",
                    "vendor", "LICENSE", "README.md", "pyproject.toml", "requirements.txt", "MODEL_SOURCES.json")) {
    Copy-Item -Recurse (Join-Path $k6src $item) $k6dest
}
Remove-Item -Recurse -Force $k6tmp

# Jeveration (since 1.2.0, Apache-2.0): its inference code, unmodified, pinned to the tested commit, for the worker
# server\workers\jeveration_worker.py; only the package and its license files, not the docs and example pictures.
$jevCommit = "cf74be36efe522bdf49adc3326fe233190731812"
$jzip = Join-Path $build "jeveration-$($jevCommit.Substring(0, 12)).zip"
if (-not (Test-Path $jzip)) {
    Invoke-WebRequest "https://github.com/Carol-lyh/Jeveration/archive/$jevCommit.zip" -OutFile $jzip
}
$jtmp = Join-Path $build "jeveration-extract"
if (Test-Path $jtmp) { Remove-Item -Recurse -Force $jtmp }
Expand-Archive $jzip $jtmp
$jsrc = (Get-ChildItem $jtmp -Directory | Select-Object -First 1).FullName
$jdest = Join-Path $app "external\jeveration\code"
Copy-Tree (Join-Path $jsrc "jeveration") (Join-Path $jdest "jeveration")
foreach ($item in @("LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md", "README.md")) { Copy-Item (Join-Path $jsrc $item) $jdest }
Remove-Item -Recurse -Force $jtmp

# Chatterbox Multilingual (since 1.9.8, MIT) and its watermark Perth (MIT): their code, unmodified, pinned to the
# reviewed commits (14.12.2026: no subprocess/exec/eval, network only hf_hub_download from its own repo, every
# torch.load with weights_only), for server\workers\chatterbox_worker.py. PyPI has neither the V3 model code
# (chatterbox-tts 0.1.7) nor Perth 1.1.0; a small dist-info lets `importlib.metadata.version("chatterbox-tts")` work.
$cbCommit = "ab55923c27757c90cfcc407baa57dc25a7d25217"
$perthCommit = "ff1c8ac55a976971245cdd53c18d6131ca00d993"
$cbdest = Join-Path $app "external\chatterbox\code"
foreach ($pair in @(@("resemble-ai/chatterbox", $cbCommit, "chatterbox", "LICENSE-chatterbox"),
                    @("resemble-ai/Perth", $perthCommit, "perth", "LICENSE-perth"))) {
    $zip = Join-Path $build "$($pair[2])-$($pair[1].Substring(0, 12)).zip"
    if (-not (Test-Path $zip)) {
        Invoke-WebRequest "https://github.com/$($pair[0])/archive/$($pair[1]).zip" -OutFile $zip
    }
    $tmp = Join-Path $build "$($pair[2])-extract"
    if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
    Expand-Archive $zip $tmp
    $src = (Get-ChildItem $tmp -Directory | Select-Object -First 1).FullName
    Copy-Tree (Join-Path $src "src\$($pair[2])") (Join-Path $cbdest $pair[2])
    Copy-Item (Join-Path $src "LICENSE") (Join-Path $cbdest $pair[3])
    Remove-Item -Recurse -Force $tmp
}
Get-ChildItem $cbdest -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
$cbmeta = Join-Path $cbdest "chatterbox_tts-0.1.7.dist-info"
New-Item -ItemType Directory -Force $cbmeta | Out-Null
Set-Content -Path (Join-Path $cbmeta "METADATA") -Value "Metadata-Version: 2.1`nName: chatterbox-tts`nVersion: 0.1.7`n" -Encoding ascii -NoNewline

# uv, package lists, scripts, texts, licenses
New-Item -ItemType Directory -Force "$app\tools", "$app\locks", "$app\licenses" | Out-Null
Copy-Item $uvExe "$app\tools\uv.exe"
Copy-Item "$here\licenses\uv\*" "$app\tools\"
Copy-Item "$here\locks\*.lock" "$app\locks\"
Copy-Item "$here\install-runtime.ps1", "$here\stop-all.ps1", "$here\nvai-start.cmd", `
          "$here\GETTING_STARTED.txt", "$here\ERSTE_SCHRITTE.txt" $app
Copy-Item "$repo\LICENSE" "$app\LICENSE.txt"
Copy-Item "$repo\packaging\assets\nvai.ico" "$app\nvai.ico"

# Windows PowerShell 5.1 reads .ps1 without BOM as ANSI - the scripts are ASCII, checked here:
foreach ($ps1 in Get-ChildItem "$app\*.ps1") {
    if ([IO.File]::ReadAllBytes($ps1.FullName) | Where-Object { $_ -gt 127 }) { throw "$($ps1.Name) contains non-ASCII characters" }
}

# Add-on (optional)
$withAddon = 0
$addonNotices = $null
if (-not $WithoutAddon) {
    Copy-Tree $Addon (Join-Path $stage "addon")
    $withAddon = 1
    # The build output (<add-on source>\dist\addon) carries no notices; they sit in the source root.
    foreach ($candidate in @((Join-Path $Addon "THIRD_PARTY_NOTICES.txt"), (Join-Path $Addon "THIRD_PARTY.md"),
                             (Join-Path $Addon "..\..\THIRD_PARTY.md"))) {
        if (Test-Path $candidate) { $addonNotices = (Resolve-Path $candidate).Path; break }
    }
    if (-not $addonNotices) { Write-Warning "No THIRD_PARTY.md found for the add-on - its notices are missing." }
    Write-Host "Add-on: $Addon" -ForegroundColor Cyan
} else {
    Write-Warning "Building the setup without the PhotoCraft component (-WithoutAddon)."
}

# Third-party notices from what is actually shipped
$noticeArgs = @("$repo\packaging\tools\third_party_notices.py", "$app\THIRD_PARTY_NOTICES.txt")
if ($addonNotices) { $noticeArgs += @("--addon-licenses", $addonNotices) }
& $python @noticeArgs
if ($LASTEXITCODE -ne 0) { throw "third_party_notices.py failed" }

$size = (Get-ChildItem $stage -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("Staging: {0:N0} MB" -f $size)

& $iscc /Q "/DAppVersion=$version" "/DStageDir=$stage" "/DWithAddon=$withAddon" (Join-Path $here "nvai-setup.iss")
if ($LASTEXITCODE -ne 0) { throw "ISCC: exit $LASTEXITCODE" }
$exe = Join-Path $build "NVAI-open-Setup-$version.exe"
Write-Host ("Done: {0} ({1:N0} MB)" -f $exe, ((Get-Item $exe).Length / 1MB)) -ForegroundColor Green
