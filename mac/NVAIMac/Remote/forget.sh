# Abmelden und dort aufräumen. Nutzt ein anderer Rechner den Server noch mit NVAI-open (ein weiterer Schlüssel „nvai-open“), geht nur
# der Schlüssel dieses Macs: Ein zweiter Mac rechnet mit demselben Programm, ein PC mit Windows mit demselben ComfyUI.
f="$HOME/.ssh/authorized_keys"
n=$(grep -F ' nvai-open' "$f" 2>/dev/null | grep -vcF '@BLOB@')
if [ "${n:-0}" = 0 ]; then
@STOP@
@CLEAN@
else echo "shared=1"; fi
@REMOVE@
