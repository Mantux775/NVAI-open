#!/usr/bin/env bash
# Copies the source from this machine to the build Mac and generates the Xcode project there.
# The source of truth is this folder; never edit on the Mac: ~/NVAIMac/Sources is replaced
# on every sync.
#
#   MAC_HOST=my-mac mac/NVAIMac/scripts/sync.sh      # an ssh alias, or user@host
#
# Requires XcodeGen on the Mac (XCODEGEN, default: xcodegen on PATH or ~/tools/xcodegen/bin).
# Package.resolved (pinned package versions) is copied to where Xcode expects it.
set -euo pipefail
host="${MAC_HOST:?set MAC_HOST to the ssh alias (or user@host) of the build Mac}"
here="$(cd "$(dirname "$0")/.." && pwd)"
cd "$here"
# The review app in Resources is a copy of frontend/dist/NVAI-Pruefer.html (npm run build). Warn when it lags behind
# (since 1.8.2: the Mac copy had stayed at an old build, and fixes to the forensics workspace were missing on the Mac).
dist="$here/../../frontend/dist/NVAI-Pruefer.html"
if [ -f "$dist" ] && ! cmp -s "$dist" Resources/NVAI-Pruefer.html; then
  echo "WARNING: Resources/NVAI-Pruefer.html differs from frontend/dist/NVAI-Pruefer.html; copy it after npm run build" >&2
fi
# The remote GPU ships files generated from ../../server; without them the project does not build
if [ ! -f Remote/build/remote.json ]; then
  echo "Remote/build is missing: run  python mac/NVAIMac/scripts/make-remote.py  first" >&2
  exit 1
fi
files=(project.yml Sources Resources Remote scripts Packages)
[ -f Package.resolved ] && files+=(Package.resolved)
tar -czf - "${files[@]}" | ssh -o BatchMode=yes "$host" '
  set -e
  mkdir -p ~/NVAIMac && cd ~/NVAIMac
  rm -rf Sources scripts Packages Remote
  tar -xzf -
  XCODEGEN=${XCODEGEN:-$(command -v xcodegen || echo ~/tools/xcodegen/bin/xcodegen)}
  "$XCODEGEN" generate --quiet
  if [ -f Package.resolved ]; then
    mkdir -p NVAIMac.xcodeproj/project.xcworkspace/xcshareddata/swiftpm
    cp Package.resolved NVAIMac.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/Package.resolved
  fi
  echo "Synced: ~/NVAIMac"
'
