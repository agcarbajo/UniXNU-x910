#!/bin/zsh
# Window 5: after night26c (perf0/perf1 on r34): perf2 = r35 + v112 (perf0 with sheng-gpu-dcvs=2: frame-aware GPU governor and fence
# target at swap validation) and perf3 = r35 + v113 (perf2 + sheng-cpufreq-min=1100), app19; then releases night27 (sweeps).
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
until /usr/bin/grep -q 'NIGHT26-DONE\|PERF-INPUTS-MISSING' /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bki6jo1xc.output 2>/dev/null && [ -f $P/r35-kernel.macho ]; do sleep 30; done
for L in perf2:v112 perf3:v113; do
  N=${L%%:*}; V=${L##*:}
  for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
  echo "=== ROUND $N $(date +%H:%M)"
  zsh $R/round.sh $P/r35-kernel.macho "$C/x910-ufs-root-$V-ipados27-$N.toml" $N $P/app19 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
  echo "ROUND-$N-END $(date +%H:%M)"
done
rm -f $R/HOLD-night27
echo WINDOW5-DONE
