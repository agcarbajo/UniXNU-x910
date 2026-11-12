#!/bin/zsh
# window132: g6 = Lanczos 2x isolated per axis with the compute specialization log (bridge 0048, plugin gl59, helper gest7 aspect). Was: window131: g5 = Core Image downscale isolated (helper gest6 citest MODE:FILTER:SCALE:W:H counts opaque/white pixels): GPU vs software, SmithGossett vs Lanczos, square vs wide. Addon g5a = gl58 + use env + apps12-user. Restores use21.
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
connect() { HOST=""; for i in {1..90}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
ADT=$HOME/x910-build/27/x910-payload-bl12r/kernel.macho.adt
M2V=/private/var/mobile/Library/Caches/com.apple.backboardd/m2v
for LBL in g10; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  MENU="$C/x910-ufs-root-v168-ipados27-q2test.toml"
  K=$P/r65-kernel.macho; A=$P/g8a
  echo "START $(date +%H:%M:%S)" >> $L
  (cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=150 PHOTOS_EVERY=5 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; echo "$LBL-NOREMOTE"; continue; }
  rem "waitready 400"; sleep 5
  rem "sysctl hw.activecpu"; rem "sysctl hw.ncpu"
  rem "homebutton"; sleep 8; shot home; rem "mem 15"
  rem "citest metal:lz:0.5:232:174:1:cg IR3_SHADER_DEBUG=disasm;MESA_SHADER_CACHE_DISABLE=true;NATIVE_METAL_SHARED_CACHE_DIR=/private/var/root/x910-ci-cold-a"
  rem "citest metal:lz:0.3333:232:174:1:cg IR3_SHADER_DEBUG=disasm;MESA_SHADER_CACHE_DISABLE=true;NATIVE_METAL_SHARED_CACHE_DIR=/private/var/root/x910-ci-cold-b"
  for pid in $(grep -a -o 'citest metal[^ ]* env [^ ]* pid [0-9]*' $L | awk '{print $NF}'); do
    rem --out $R/prof/$LBL/citest-$pid.txt "cat /private/var/mobile/Library/Logs/x910-citest-$pid.txt"
  done
  rem --out $R/prof/$LBL/telemetry-end.log "cat $M2V/telemetry.log"
  rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
  twrp && python3 $R/diag27_pull.py "${X910_ROOT:-/tmp}/artifacts/ipados27-logs/$LBL/log.bin" $R/prof/$LBL/diag > $R/prof/$LBL/diag-pull.log 2>&1; echo "DIAG $(tail -1 $R/prof/$LBL/diag-pull.log)"
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW136-DONE
