#!/bin/zsh
# window161: rot3 = r70: rot2 (sensors PD attach answered 0 in 51 ms) + the IPC router counters/services on /chosen (x910-qrtr-stats [14] = SSC service 0x190 seen): does the sensors service come up without the file listener? Was window159: rot2 = rot1 again with kernel r69 (FastRPC stats published on IODeviceTree:/chosen: the UFS log carries no board rows on these boots) and helper gest15 ioprop polled every 20 s. Was window157: rot1 = rotation step R1 (rounds/autorotate/PLAN.md): kernel r68 with x910-fastrpc=2 (GLINK fastrpcglink-apps-dsp, SMMU bypass
# 0x1003/0x1083/0x1063, INIT_ATTACH of the sensors PD) and the ADSP started (x910-audio=1), log-audio=1 for the [fastrpc]/[qrtr]/[adsp]
# rows; menu v177 (= v168 - GPU trace + those args), addon perf48a, ADT bl12r. 3 minutes on Home, then the rows from the boot log.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
LBL=rot3; L=$R/remote-$LBL.log; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
connect() { HOST=""; for i in {1..60}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
twrp || { echo NO-TWRP; exit 1; }
MENU="$C/x910-ufs-root-v177-ipados27-rot1.toml"
echo "START $(date +%H:%M:%S)" >> $L
(cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r70-kernel.macho "$MENU" $LBL $P/rot2a $HOME/x910-build/27/x910-payload-bl12r/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
if connect; then
  rem "waitready 400"; sleep 10; rem "homebutton"; sleep 5; shot home; rem "mem 15"
  for k in {1..14}; do rem "ioprop /chosen x910-fastrpc-stats"; rem "ioprop /chosen x910-qrtr-stats"; rem "ioprop /chosen x910-qrtr-text"; sleep 25; done; shot later
  rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
fi
wait
echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
D=$(ls -dt ${X910_ROOT:-/tmp}/artifacts/ipados27-logs/$LBL/untagged-* 2>/dev/null | head -1)
[ -n "$D" ] && grep -a -h -E '^\[(fastrpc|qrtr|adsp|glink)' $D/slots.txt | tail -30
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW161-DONE
