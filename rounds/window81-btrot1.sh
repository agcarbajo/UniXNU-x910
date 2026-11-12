#!/bin/zsh
# window81: btrot1 = r59 (r58 + bt1: WCN7850 Bluetooth UART probe x910-bt=2, rot1: FastRPC sensors-domain attach x910-fastrpc=2) + menu v157
# (use16 args, ADSP via x910-audio=1, log-audio=1, wdt-ping 900) + addon use16a + ADT bl9. Reads [bt], [fastrpc], [qrtr] from the boot log;
# the helper's reboot at the end also exercises r58's stuck-reboot watchdog. round.sh restores use15 afterwards.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
LBL=btrot1; L=$R/remote-$LBL.log; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
twrp || { echo NO-TWRP; exit 1; }
MENU="$C/x910-ufs-root-v157-ipados27-btrot1.toml"
(cd $R && SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r59-kernel.macho "$MENU" $LBL $P/use16a $HOME/x910-build/27/x910-payload-bl9/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
if connect; then
  rem "waitready 400"; sleep 10; rem "homebutton"; sleep 5; shot home; rem "mem 15"
  sleep 180; shot later; rem "mem 15"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
fi
wait
echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
D=$(ls -dt ${X910_ROOT:-/tmp}/artifacts/ipados27-logs/$LBL/untagged-* 2>/dev/null | head -1)
[ -n "$D" ] && grep -a -h -E '^\[(bt|fastrpc|qrtr|adsp)\]' $D/slots.txt | tail -12
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW81-DONE
