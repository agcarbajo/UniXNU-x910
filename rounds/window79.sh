#!/bin/zsh
# window79: perf18 = r58 (r56 + reboot1 + ping cap 24 h: watchdog pings stop 120 s into a kernel reboot) + v154 (v153 + log-gpu=1: pipeline journal)
# + addon perf18a (gl26: the journal names each pipeline's Turnip shader hashes) + ADT $ADT (bl10 8 GiB if ram8 booted, else bl9).
# window77: the A/B again with the use-state job environment (perf13b-perf16 lacked it): perf17c = r56 + v153 + perf17c (gl25:
# spares capped, IB log off), perf17b = r55 + v153 + perf17b (gl23: render server alone on the high ring, interrupt-driven switches).
# Baseline: perf13a/perf15a (r50 + v145 + perf10a). Each also: memory, telemetry, Geometry Dash 45 s with its GL status lines.
# (window72 was: a clean A/B of the GPU latency work on the same Data state and the same app opens (Settings, Photos, App Store, Notes, twice;
# Safari left out: since the owner's session it restores their pages, a different load from perf10b's). A: perf13a = r50 + v145 + addon
# perf10a (gl21, as perf10b). B: perf13b = r55 + v153 + addon perf12b (gl23: render server alone on the high ring, telemetry.log; helper
# with mem and a safe oslog). B also: memory over time, telemetry, Geometry Dash 45 s, and last (it once crashed the helper) Weather
# with its log. Each round restores use15.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
opens() {
  echo "OPENS-BEGIN $(date +%H:%M:%S)" >> $L
  for round in 1 2; do
    for app in com.apple.Preferences com.apple.mobileslideshow com.apple.AppStore com.apple.mobilenotes; do
      rem "open-fbs $app"; sleep 4; rem "homebutton"; sleep 3
    done
  done
  echo "OPENS-END $(date +%H:%M:%S)" >> $L
}
ADT=${ADT:-$HOME/x910-build/27/x910-payload-bl10/kernel.macho.adt}
for LBL in perf18; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  # ram1: the test menu loads its own loader file (largest-run fallback); the use menu keeps DarwinBootArm64e.efi.
  LDR=$HOME/x910-build/27/loader-work/artifacts/darwinboot-arm64e/DarwinBootArm64e.efi
  (cd "${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}" && python3 tools/update_x910_esp_file.py EFI/UniXNU/X910/DarwinBootArm64e-ram1.efi $LDR --expect absent --record artifacts/esp-loader-ram1 2>&1 | grep -E '"status"|Error|refus' ) || true
  MENU="$C/x910-ufs-root-v155-ipados27-perf18r.toml"
  K=$P/r58-kernel.macho; A=$P/perf18a
  (cd $R && SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; continue; }
  rem "waitready 400"; sleep 15; rem "homebutton"; sleep 5; shot home
  rem "mem 15"
  opens
  sleep 8
  rem --out $R/prof/$LBL/frames-opens.trace "cat /private/var/mobile/Library/Caches/com.apple.backboardd/m2v/frames.trace"
  M2V=/private/var/mobile/Library/Caches/com.apple.backboardd/m2v
  rem "ls $M2V"
  for f in $(grep -a -o 'pipelines-[0-9]*\.log' $L | sort -u); do rem --out $R/prof/$LBL/$f "cat $M2V/$f"; done
  # Measurement only (owner 2026-11-08: Liquid Glass stays; the goal is the real iPad's look): the same opens with Reduce Transparency,
  # then switched back off at once. The trace file only grows, so frames-rt.trace's records past frames-opens.trace's length are phase B.
  rem "a11y rt 1"; sleep 5; opens; sleep 8; rem "a11y rt 0"; rem "a11y"
  rem --out $R/prof/$LBL/frames-rt.trace "cat $M2V/frames.trace"
  if true; then
    rem "mem 15"
    rem "open-fbs com.robtop.geometryjump"; sleep 45; shot gd-045; rem "mem 15"; rem "homebutton"; sleep 5
    rem --out $R/prof/$LBL/telemetry.log "cat /private/var/mobile/Library/Caches/com.apple.backboardd/m2v/telemetry.log"
    rem --out $R/prof/$LBL/telemetry-root.log "cat /private/var/root/Library/Caches/com.apple.backboardd/m2v/telemetry.log"
    rem "find /private/var/mobile/Containers/Data/Application glesir 5"
    for d in $(grep -o 'find /[^ ]*/glesir$' $L | awk '{print $2}' | sort -u); do
      rem --out $R/prof/$LBL/gd-problems.log "cat $d/problems.log"
    done
    rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  fi
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW79-DONE
