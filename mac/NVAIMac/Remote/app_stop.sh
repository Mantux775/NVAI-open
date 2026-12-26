# Rechenprogramm beenden, mit ihm sein ComfyUI (nie ein anderes). Rechnet darin gerade ein anderer Rechner, bleibt es für ihn an (serve.py).
B="$HOME/nvai-remote"; A="$B/app"
p=$(cat "$A/programm.pid" 2>/dev/null)
if [ -n "$p" ] && grep -qa "app/serve.py" "/proc/$p/cmdline" 2>/dev/null; then
  kill "$p" 2>/dev/null; i=0; while [ $i -lt 40 ] && kill -0 "$p" 2>/dev/null; do sleep 0.5; i=$((i + 1)); done
  kill -9 "$p" 2>/dev/null
fi
rm -f "$A/programm.pid" "$A/programm.port"
