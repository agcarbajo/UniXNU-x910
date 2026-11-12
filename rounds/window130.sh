#!/bin/zsh
# window130: g4 = g3 with shallow searches, the helper dumping too (apps11-user plist env), and the compiler reply cache pulled. Was: window129: g3 = stitched-library capture from iconservicesagent (NB_STITCH_DUMP=1, plugin gl58, CI Metal). Was: window128: g2 = Settings icon glyphs with Core Image in software for iconservicesagent (FORCE_SOFTWARE_RENDERER=1, CI_ENABLE_METAL_GPU=0; addon g2a = gl57 + use env). Wide SF Symbol glyphs (wifi, camera...) are blank with CI on Metal (perf45a icontest white 0). r65 + v168. Restores use21.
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
for LBL in g4; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  MENU="$C/x910-ufs-root-v168-ipados27-q2test.toml"
  K=$P/r65-kernel.macho; A=$P/g4a
  echo "START $(date +%H:%M:%S)" >> $L
  (cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=150 PHOTOS_EVERY=5 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; echo "$LBL-NOREMOTE"; continue; }
  rem "waitready 400"; sleep 5
  rem "sysctl hw.activecpu"; rem "sysctl hw.ncpu"
  rem "homebutton"; sleep 8; shot home; rem "mem 15"
  rem "iconpurge"; rem "killproc iconservicesagent"; rem "killproc Preferences"; sleep 5
  rem "homebutton"; sleep 10; shot home2
  rem "open-fbs com.apple.Preferences"; sleep 15; shot settings; sleep 10; shot settings2; rem "homebutton"; sleep 4
  rem "icontest wifi,battery,camera,control-center,gear,search,display,airplay-video"
  # glyph1: the stitched libraries. Shallow searches only (a deep find killed the helper in g3); the frontend's own log line names
  # each dump ("stitched library dumped to ...") in the helper's stderr (/var/log/x910-helper.log) and in the agent's log.
  rem --out $R/prof/$LBL/helper-stderr.log "cat /var/log/x910-helper.log"
  for root in /private/var/mobile/Library/Caches /private/var/root/Library/Caches; do rem "find $root stitch 4"; rem "find $root native-metal-shaders 3"; done
  mkdir -p $R/prof/$LBL/stitch $R/prof/$LBL/replies
  for d in $( (grep -a -o 'find /[^ ]*/stitch$' $L; grep -a -o 'dumped to /[^ ]*' $R/prof/$LBL/helper-stderr.log 2>/dev/null | sed 's#dumped to #find #; s#/[^/]*$##') | awk '{print $2}' | sort -u); do
    python3 $R/x910_remote.py --host "$HOST" "ls $d" > $R/prof/$LBL/stitch/ls-$(echo $d | tr / _).txt 2>&1
    for f in $(awk '$1=="-" {print $3}' $R/prof/$LBL/stitch/ls-$(echo $d | tr / _).txt); do rem --out $R/prof/$LBL/stitch/$f "cat $d/$f"; done
  done
  for d in $(grep -a -o 'find /[^ ]*/native-metal-shaders$' $L | awk '{print $2}' | sort -u); do
    n=$(echo $d | tr / _); python3 $R/x910_remote.py --host "$HOST" "ls $d" > $R/prof/$LBL/replies/ls$n.txt 2>&1
    mkdir -p $R/prof/$LBL/replies/$n
    for f in $(awk '$1=="-" {print $3}' $R/prof/$LBL/replies/ls$n.txt | head -400); do rem --out $R/prof/$LBL/replies/$n/$f "cat $d/$f"; done
  done
  rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
  twrp && python3 $R/diag27_pull.py "${X910_ROOT:-/tmp}/artifacts/ipados27-logs/$LBL/log.bin" $R/prof/$LBL/diag > $R/prof/$LBL/diag-pull.log 2>&1; echo "DIAG $(tail -1 $R/prof/$LBL/diag-pull.log)"
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW130-DONE
