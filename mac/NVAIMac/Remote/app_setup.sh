# NVAI-opens Rechenprogramm auf dem Server ablegen oder erneuern (läuft über sh -s, siehe RemoteSetup.swift).
# Vorher liegen app/app.tar.gz und bin/uv dort. Alles bleibt in ~/nvai-remote; Rechte als Verwalter braucht es nicht.
B="$HOME/nvai-remote"; A="$B/app"; cd "$A" || { echo "failed=dir"; exit 0; }
umask 077
export UV_PYTHON_INSTALL_DIR="$B/python" UV_CACHE_DIR="$A/cache" UV_PYTHON_PREFERENCE=only-managed UV_NO_PROGRESS=1 UV_HTTP_TIMEOUT=120
rm -rf neu && mkdir neu && tar -xzf app.tar.gz -C neu || { echo "failed=tar"; exit 0; }
venv/bin/python -c 'import sys; sys.exit(sys.version_info[:2] != tuple(map(int, "@PY@".split("."))))' 2>/dev/null \
  || { rm -rf venv; "$B/bin/uv" venv --python @PY@ venv 2>&1 || { echo "failed=python"; exit 0; }; }
"$B/bin/uv" pip sync --python venv/bin/python --require-hashes neu/app-linux.lock 2>&1 || { echo "failed=packages"; exit 0; }
rm -rf server serve.py prores.py signature && mv neu/* . && rm -rf neu cache app.tar.gz
# Kandinsky 6 rechnet mit einem eigenen Knotenpaket (MIT), das die Windows-Fassung im Setup mitbringt. Fehlt es, fehlt nur
# dieses Modell: kein Grund, das Einrichten abzubrechen.
C="$B/ComfyUI/custom_nodes"; K="$C/Comfyui-Kandinsky-T8"
if [ -d "$C" ] && [ ! -d "$K" ]; then
  rm -rf k6 && mkdir k6
  if { command -v curl >/dev/null 2>&1 && curl -fsSL --retry 3 -o k6.tar.gz "https://github.com/T8mars/Comfyui-Kandinsky-T8/archive/__K6__.tar.gz"; } \
     || { command -v wget >/dev/null 2>&1 && wget -q -t 3 -O k6.tar.gz "https://github.com/T8mars/Comfyui-Kandinsky-T8/archive/__K6__.tar.gz"; }; then
    tar -xzf k6.tar.gz -C k6 --strip-components=1 && rm -rf k6/example_inputs k6/tests k6/docs && mkdir -p k6/example_inputs && mv k6 "$K"
  fi
  rm -rf k6 k6.tar.gz
fi
printf %s "@SIG@" > signature; echo "ok=1"
