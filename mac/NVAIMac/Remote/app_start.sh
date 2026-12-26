# Rechenprogramm starten. Neuer Schlüssel bei jedem Start, freie Anschlüsse ab 8230 (Programm) und 8188 (ComfyUI).
B="$HOME/nvai-remote"; A="$B/app"; cd "$A" || { echo "failed=dir"; exit 0; }
umask 077
# eigene Knoten auf den Stand des Programms bringen; Pakete anderer Rechner bleiben liegen. Ohne nodes.signature gleicht die
# Windows-Fassung ihre beim nächsten Mal von selbst ab.
C="$B/ComfyUI/custom_nodes"; mkdir -p "$C"; n=0
for f in server/nvai/comfy_nodes/*.py; do cmp -s "$f" "$C/$(basename "$f")" || { cp "$f" "$C/" && n=1; }; done
[ $n = 0 ] || rm -f "$B/nodes.signature"
head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' > schluessel
W=$(venv/bin/python - <<'@@P'
import os, socket
out = []
for first in (8230, 8188):
    for p in range(first, first + 40):
        s = socket.socket()
        if os.name == "posix":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", p))
        except OSError:
            continue
        finally:
            s.close()
        out.append(str(p))
        break
print(" ".join(out))
@@P
)
W=$(printf %s "$W" | tr -d '\r'); P=${W% *}; Q=${W#* }
[ -n "$P" ] && [ -n "$Q" ] || { echo "failed=port"; exit 0; }
printf %s "$(cat signature 2>/dev/null)" > laeuft
rm -f programm.log
(setsid nohup venv/bin/python "$A/serve.py" --port "$P" --comfy-port "$Q" > programm.log 2>&1 < /dev/null & echo $! > start.pid)
i=0; while [ $i -lt 240 ]; do
  s=$(grep -am1 '^state=' programm.log 2>/dev/null | tr -d '\r'); [ -n "$s" ] && break
  i=$((i + 1)); sleep 0.25
  [ $i -lt 8 ] || kill -0 "$(cat start.pid)" 2>/dev/null || break
done
echo "$s"; echo "port=$P"; echo "key=$(cat schluessel)"
[ -n "$s" ] || { echo "failed=start"; echo "log=$(tail -n 12 programm.log 2>/dev/null | tr '\n' '|' | tail -c 900)"; }
