#!/bin/zsh
# The tail of round.sh for a round whose Mac side died after the tablet started booting (Mac reboot): wait for TWRP, pull the log,
# report fps and helper lines, scrub the Wi-Fi passphrase from the Data store, restore the use state. Usage: round_finish.sh LABEL MENU.toml
set -u
LABEL=$1; MENU=$2
P=~/x910-build/27/x910-payload; ROOT="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}"; RD=$P/rounds; W=$P/${LABEL}k
export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && break; sleep 15; done
adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version | grep -q . || { echo NO-TWRP; exit 1; }
cd "$ROOT" || exit 1
python3 tools/x910_log27_pull.py $LABEL 2>&1 | tail -1
D=$(ls -d artifacts/ipados27-logs/$LABEL/untagged-* | head -1)
python3 tools/x910_fps27.py $D | cut -c1-300
SCAN_MAX=400 python3 $RD/scan27_str.py X910HELPER 2>&1 | tail -400 | cut -c1-200
python3 $RD/scrub27_psk.py --write 2>&1 | tail -3
zsh $RD/restore-use2.sh $W $MENU
echo ROUND-FINISH-DONE
