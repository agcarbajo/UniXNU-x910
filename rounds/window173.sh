#!/bin/zsh
# window173: use23t = the use23 candidate: use22 + rotation: kernel r79 (FastRPC sensors attach + kern.x910_fastrpc/kern.x910_ssc,
# ldob1/ldob16 on, QRTR RESUME_TX fix) sealed with menu v178 entry 1 (= v175 + x910-fastrpc=2), ADT bl13, addon use23a (use21a recipe +
# hexagonrpcd + HexagonFS + helper gest22 with etc/x910/autorot: the file server and accelerometer autorotation start by themselves).
# Checks the boot autorotation (helper.out, rpcd log, service 0x190, SSC packets) and that the use state still works (GD, Settings).
# window173: use23t = the use22 candidate end to end (r67 sealed with menu v175 entry 1: loader q3, 12 GiB window across the RBIN reserve, ADT bl13, addon use21a). Checks: memory, 8 CPUs, widgets, GD, Settings, Safari. Restores use21 (use22 goes on after approval).
# Was: window124: q2 = quiet boot without colours: r65 (r64 + sigp1: a core recovered by sheng_sigp_recover before its interrupts were on no longer stops in the boot assertion) + loader q2 (q1 + hand-off marks black). Was: window123: q1 = quiet boot + Home Screen layout restore + second apps4 boot. r64 sealed with menu v167 (v166 = x910-apps=4, loader
# DarwinBootArm64e-q1.efi: ram1 without its DEBUG/info lines and with the screen cleared before the hand-off), entry probe without the
# blue/magenta bars (PROBE_EXTRA=--no-bars, panic screen kept), ADT bl12r, addon q1a (use20a + helper gest5 with restoreicons + the
# pre-gd4 IconState.plist in ngpu/etc/restore: gd4's synthetic drag moved Music from the dock into page 1). First thing after boot:
# restoreicons (SIGKILLs SpringBoard). Checks: Music back in the dock, widgets, Geometry Dash, boot photos every 5 s. Restores use20.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..90}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
ADT=$HOME/x910-build/27/x910-payload-bl13/kernel.macho.adt
M2V=/private/var/mobile/Library/Caches/com.apple.backboardd/m2v
for LBL in use23t; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  MENU="$C/x910-ufs-root-v178-ipados27-use23.toml"
  K=$P/r79-kernel.macho; A=$P/use23a
  echo "START $(date +%H:%M:%S)" >> $L
  (cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=10 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; echo "$LBL-NOREMOTE"; continue; }
  rem "waitready 400"; sleep 5
  for k in {1..18}; do rem "ioprop /chosen x910-qrtr-text"; tail -1 $L | grep -q "190:" && break; sleep 10; done
  rem "sysctl hw.activecpu"; rem "sysctl hw.ncpu"
  rem "homebutton"; sleep 8; shot home; rem "mem 15"
  rem "open-fbs com.robtop.geometryjump"; sleep 30; shot gd-30s; rem "mem 15"
  rem "homebutton"; sleep 5; shot home2
  rem "open-fbs com.apple.Preferences"; sleep 10; shot settings
  rem "touchrot 0"; rem "edge 1"; rem "liftlag 12"; rem "swipe 0.50 0.998 0.50 0.900 350"; sleep 2.5; shot dock; rem "liftlag 0"; rem "edge 0"
  rem "homebutton"; sleep 4; rem "mem 15"
  rem "ioprop /chosen x910-qrtr-text"; rem "ioprop /chosen x910-ssc-stats"; rem "ioprop /chosen x910-sensor-rails"; rem "ioprop /chosen x910-servloc-text"
  rem "filetail /private/var/mobile/Library/Logs/x910-helper.out 2500"; rem "filetail /private/var/mobile/Library/Logs/x910-rpcd.log 600"
  sleep 20; rem "ioprop /chosen x910-ssc-stats"
  rem --out $R/prof/$LBL/telemetry-end.log "cat $M2V/telemetry.log"
  rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
  twrp && python3 $R/diag27_pull.py "${X910_ROOT:-/tmp}/artifacts/ipados27-logs/$LBL/log.bin" $R/prof/$LBL/diag > $R/prof/$LBL/diag-pull.log 2>&1; echo "DIAG $(tail -1 $R/prof/$LBL/diag-pull.log)"
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW173-DONE
