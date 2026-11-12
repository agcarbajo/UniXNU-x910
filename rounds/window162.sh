#!/bin/zsh
# window162: rot4 = rotation step R2: kernel r71 (rot3 + kern.x910_fastrpc, the FASTRPC_IOCTL_INVOKE of the sensors domain for root, 600 s
# per invoke) and addon rot4a (helper gest17 runbg/filetail, /usr/libexec/hexagonrpcd = linux-msm hexagonrpc da7a374 built for iPadOS with
# the sysctl shim ~/x910-work/rpcd-ios, HexagonFS tree sensors-hexfs at /private/var/ngpu/hexfs). Once the attach is published, the helper
# starts hexagonrpcd -s -d adsp -R /private/var/ngpu/hexfs; then: does the DSP read its files and does the SSC QMI service 0x190 come up
# (x910-qrtr-stats [14])? Menu v177, ADT bl12r as rot3. Was window161: rot3.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
LBL=rot4; L=$R/remote-$LBL.log; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
connect() { HOST=""; for i in {1..60}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
twrp || { echo NO-TWRP; exit 1; }
MENU="$C/x910-ufs-root-v177-ipados27-rot1.toml"
echo "START $(date +%H:%M:%S)" >> $L
(cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r71-kernel.macho "$MENU" $LBL $P/rot4a $HOME/x910-build/27/x910-payload-bl12r/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
if connect; then
  rem "waitready 400"; sleep 5; rem "homebutton"; shot home
  rem "ioprop /chosen x910-fastrpc-stats"; rem "sysctl kern.x910_fastrpc"
  rem "runbg /private/var/mobile/Library/Logs/x910-rpcd.log /usr/libexec/hexagonrpcd -f /dev/null -d adsp -s -R /private/var/ngpu/hexfs"
  for k in {1..12}; do sleep 15; rem "filetail /private/var/mobile/Library/Logs/x910-rpcd.log 1500"; rem "ioprop /chosen x910-qrtr-stats"; rem "ioprop /chosen x910-fastrpc-stats"; done
  rem "ioprop /chosen x910-qrtr-text"
  rem --out $R/remote-$LBL-rpcd.log "cat /private/var/mobile/Library/Logs/x910-rpcd.log"
  rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
fi
wait
echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW162-DONE
