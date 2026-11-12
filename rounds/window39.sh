#!/bin/zsh
# window39: performance A/B on the app-launch test (launch1's 8 launches, portrait), r48 + addon perf7 (helper + GL frontend plugin with Turnip sheng-tum=l support, swapped in place),
# perf6 = v134 (launch3 args - sheng-buttons) and perf6l = v135 (+ sheng-tum=l: Turnip renders the passes that load the linear display surface
# in system memory). round.sh restores use12 after each.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
for X in v134-ipados27-perf6:perf7 v135-ipados27-perf6l:perf7l; do
  twrp || { echo NO-TWRP; exit 1; }
  cd $R && SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r48-kernel.macho "$C/x910-ufs-root-${X%%:*}.toml" ${X##*:} $P/perf7 > $R/round-${X##*:}.log 2>&1
  echo "${X##*:}-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG|active intervals|intervals by fps|peak' $R/round-${X##*:}.log
done
twrp || { echo NO-TWRP; exit 1; }
