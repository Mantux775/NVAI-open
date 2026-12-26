# Abmelden: das Rechenprogramm und den Schlüssel dieses Macs entfernen. Nutzt kein anderer Rechner den Server mit NVAI-open
# (kein weiterer Schlüssel „nvai-open“), auch ComfyUI und die Modelle; sonst bleiben sie für ihn liegen.
@STOP@
f="$HOME/.ssh/authorized_keys"
n=$(grep -F 'nvai-open' "$f" 2>/dev/null | grep -vcF '@BLOB@')
rm -rf "$HOME/nvai-remote/app"
if [ "${n:-0}" = 0 ]; then
@CLEAN@
else echo "shared=1"; fi
@REMOVE@
