# Stand auf dem Server: eingerichtet, Rechenprogramm abgelegt, läuft es?
B="$HOME/nvai-remote"; A="$B/app"
echo "setup=$(cat "$B/setup.json" 2>/dev/null | tr -d '\n')"; echo "app=$(cat "$A/signature" 2>/dev/null)"
p=$(cat "$A/programm.pid" 2>/dev/null)
if [ -n "$p" ] && grep -qa "app/serve.py" "/proc/$p/cmdline" 2>/dev/null; then
  echo "pid=$p"; echo "port=$(cat "$A/programm.port" 2>/dev/null)"; echo "key=$(cat "$A/schluessel" 2>/dev/null)"; echo "runs=$(cat "$A/laeuft" 2>/dev/null)"
fi
