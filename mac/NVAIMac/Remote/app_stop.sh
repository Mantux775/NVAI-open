# Rechenprogramm beenden, dazu das ComfyUI aus ~/nvai-remote (nie ein anderes).
B="$HOME/nvai-remote"; A="$B/app"
p=$(cat "$A/programm.pid" 2>/dev/null)
if [ -n "$p" ] && grep -qa "app/serve.py" "/proc/$p/cmdline" 2>/dev/null; then
  kill "$p" 2>/dev/null; i=0; while [ $i -lt 24 ] && kill -0 "$p" 2>/dev/null; do sleep 0.5; i=$((i + 1)); done
  kill -9 "$p" 2>/dev/null
fi
rm -f "$A/programm.pid" "$A/programm.port"
