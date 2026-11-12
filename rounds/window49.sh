#!/bin/zsh
# window49: Core Animation knobs A/B on the app-launch test (launch1's 8 launches, portrait; production plugin metal1; r49 + v134):
# perf8a baseline, perf8b CA_BACKDROP_SCALE=0.5 (glass backdrops at half resolution), perf8c CA_FORCE_TRIPLE_BUFFERED_LATENCY=1.
# Compare with flipcmp.py. round.sh restores use13 after each.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
for N in perf8a perf8b perf8c; do
  twrp || { echo NO-TWRP; exit 1; }
  cd $R && SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r49-kernel.macho "$C/x910-ufs-root-v134-ipados27-perf6.toml" $N $P/$N > $R/round-$N.log 2>&1
  echo "$N-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG|active intervals|peak' $R/round-$N.log
done
twrp || { echo NO-TWRP; exit 1; }
python3 $R/flipcmp.py launch3 perf7 perf8a perf8b perf8c
