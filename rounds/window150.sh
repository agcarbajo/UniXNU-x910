#!/bin/zsh
# window150: perf52a = QuartzCore low latency off in the render server (CA_DISABLE_LOW_LATENCY=1): in perf46a frames commit ~6 ms after the previous latch (~2.3 ms before the next), so any frame over ~2.3 ms of GPU misses its vsync; r66 without lean, CP stamps. Was window149: perf51a = QuartzCore triple-buffered latency forced in the render server (CA_FORCE_TRIPLE_BUFFERED_LATENCY=1): perf46a had the GPU 61 % busy in animation buckets, swaps at most 2 deep and frames finishing ~10 ms waiting for the next latch; r66 without lean, CP stamps. Was window147: perf49a = Turnip concurrent binning forced on in the render server (TU_DEBUG=forcecb; drirc tu_allow_concurrent_binning defaults to false, so BR bins every pass itself), r66 without lean, CP stamps; compare with perf48b. Was window146: perf48a / perf48b = kernel r66 with the lean framed prologue (sheng-gpu-lean=1: no UCHE flush/invalidate + WFI before every submission) vs r66 without it, both with Turnip CP stamps (TU_CP_STAMPS=1, addon perf48a) so cpsplit.py splits head/between/inside/tail. Was window145: perf47a / perf47b = GPU ring preemption off (sheng-gpu-preempt=0, one ring: no CONTEXT_SWITCH_YIELD at every submission, no save/restore between the render server and apps) / mode 1 (only low/background work on ring 1), use env (addon perf46a). Jobs >= 8 ms in perf45a: 60 % of their GPU span outside every record (head ~2.6 ms, tail ~2.1 ms per job). Was window142: perf46a / perf46b = render server GMEM (use env) vs TU_DEBUG=sysmem (no binning: BV/BR head/tail waits and GMEM loads/stores gone, more DRAM traffic), Windowed Apps opens twice + GD + switcher. Was window127: perf45a = perf44a + translator 0047 relaxed half (M2V_RELAXED_HALF=1) in backboardd AND iconservicesagent (plugin gl57); at the end the Settings icons after a purge (wide SF Symbol glyphs blank: Core Image Metal downsample suspected).
# Was: window126: perf44a / perf44b = surface twin A/B on today's stack (r65, menu v168: apps4 + loader q2 + GPU trace, ADT bl12r, no colour
# bars). perf44a = use env (NB_SURFACE_PROXY=1) + TU_CP_STAMPS; perf44b = the same without the twin. Why: in perf43 the long render-server
# jobs spend ~50 % of their CP time outside every traced record, mostly 4-7 ms stalls between the end of a command buffer whose last work
# is the twin copy-back (img>buf 2960x1848) and the next command buffer (no other process's job overlaps). The twin was judged on pass
# time in perf29/perf30, before 0044 removed the heap shadows. Same opens twice (warm + measured), GD 30 s. Restores the use state.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
opens() {
  echo "OPENS-BEGIN $(date +%H:%M:%S)" >> $L
  for app in com.apple.Preferences com.apple.mobileslideshow com.apple.AppStore com.apple.mobilenotes; do
    rem "open-fbs $app"; sleep 4; rem "homebutton"; sleep 3
  done
  echo "OPENS-END $(date +%H:%M:%S)" >> $L
}
ADT=$HOME/x910-build/27/x910-payload-bl12r/kernel.macho.adt
M2V=/private/var/mobile/Library/Caches/com.apple.backboardd/m2v
for LBL in ${=LABELS:-perf52a}; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  case $LBL in perf48a) MENU="$C/x910-ufs-root-v173-ipados27-lean.toml";; *) MENU="$C/x910-ufs-root-v168-ipados27-q2test.toml";; esac
  K=$P/r66-kernel.macho; A=$P/${ADDON:-$LBL}
  (cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; continue; }
  rem "waitready 400"; sleep 15; rem "homebutton"; sleep 5; shot home; rem "mem 15"
  opens
  sleep 5
  rem --out $R/prof/$LBL/frames-warm.trace "cat $M2V/frames.trace"
  opens
  sleep 8
  rem --out $R/prof/$LBL/frames-opens.trace "cat $M2V/frames.trace"
  rem --out $R/prof/$LBL/telemetry-opens.log "cat $M2V/telemetry.log"
  rem "mem 15"
  rem "open-fbs com.robtop.geometryjump"; sleep 30; shot gd-030; rem "mem 15"; rem "homebutton"; sleep 5
  # The app switcher over an open app (owner: its background is black; is the twin's stale surface what its blur samples?).
  rem "open-fbs com.apple.mobilenotes"; sleep 5; rem "touchrot 0"; rem "edge 1"; rem "liftlag 80"; rem "swipe 0.50 0.998 0.50 0.62 500"; sleep 2; shot switcher; sleep 2; shot switcher2; rem "liftlag 0"; rem "edge 0"; rem "homebutton"; sleep 4
  rem --out $R/prof/$LBL/frames-end.trace "cat $M2V/frames.trace"
  rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
  twrp && python3 $R/diag27_pull.py "${X910_ROOT:-/tmp}/artifacts/ipados27-logs/$LBL/log.bin" $R/prof/$LBL/diag > $R/prof/$LBL/diag-pull.log 2>&1; echo "DIAG $(tail -1 $R/prof/$LBL/diag-pull.log)"
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW150-DONE
