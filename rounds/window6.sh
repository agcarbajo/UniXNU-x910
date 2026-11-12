#!/bin/zsh
# Window 6: after perf0 (r34, pid 32510) returns and restores: perf0b = r32 + v103 (r32 control: tells r34 from the Data state after rot1,
# and the r32 baseline), then perf1b = r32 + v104 (sheng-gpu-dcvs-min=6), app19 for both. Stops after perf0b if launchd died.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds; ROOT="/Volumes/DATA/Proyectos/x910/iPad OS"
# (perf0 restore already done)
for L in perf0b:v103:perf0 perf1b:v104:perf1; do
  N=${L%%:*}; r=${L#*:}; V=${r%%:*}; M=${r#*:}
  for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
  echo "=== ROUND $N $(date +%H:%M)"
  zsh $R/round.sh $P/r32-kernel.macho "$C/x910-ufs-root-$V-ipados27-$M.toml" $N $P/app19 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
  echo "ROUND-$N-END $(date +%H:%M)"
  S=$(ls -td "$ROOT"/artifacts/ipados27-logs/$N/untagged-* 2>/dev/null | head -1)
  if [ -n "$S" ] && /usr/bin/grep -q 'No service cache' $S/msgbuf.txt; then echo "$N-LAUNCHD-DIED"; break; fi
done
echo WINDOW6-DONE
