#!/bin/zsh
# Day chain 26c (after window2) (r34, app19 already built): addon app19 (app16 + the perf helper script: Safari and Settings scrolled) once app18 is built; after night25: perf0 =
# r34 + v103 (use4 + log-power/display + helper) and perf1 = r34 + v104 (perf0 + sheng-gpu-dcvs-min=6), both with app19.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
until /usr/bin/grep -q 'WINDOW2-DONE' $WIN2 2>/dev/null; do sleep 30; done
[ -f $P/r34-kernel.macho ] && [ -f $P/app19/wifi-addon.json ] || { echo PERF-INPUTS-MISSING; exit 1; }
for L in perf0:v103 perf1:v104; do
  N=${L%%:*}; V=${L##*:}
  for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
  echo "=== ROUND $N $(date +%H:%M)"
  zsh $R/round.sh $P/r34-kernel.macho "$C/x910-ufs-root-$V-ipados27-$N.toml" $N $P/app19 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
  echo "ROUND-$N-END $(date +%H:%M)"
done
echo NIGHT26-DONE
