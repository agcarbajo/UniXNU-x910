#!/bin/zsh
# Window 8 (after fix1, owner present): files3 = r36 + v115 (use4 args minus sheng-dpu/x910-apps, x910-audio=1, sheng-gpu-dcvs=2, log-display/log-power; ping 1800) + app25 (mp3 into Files) for the owner, then: every round on r36 (addon-truncate fix). perf0c = r36 + v103 (baseline: use4 minus apps + log-power/display +
# helper), perf2 = r36 + v112 (sheng-gpu-dcvs=2: frame-aware GPU governor + fence target at swap validation), perf3 = r36 + v113 (perf2 +
# sheng-cpufreq-min=1100), all with app19 (Safari/Settings scroll script); then sweepA/sweepB = r36 + v105 + app20/app21.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
while pgrep -f 'round.sh .*r36-kernel.macho .*use4t.toml fix1' >/dev/null; do sleep 10; done
for L in files3:v115:files3:app25:2100:30 perf0c:v103:perf0:app19:840:40 perf2:v112:perf2:app19:840:40 perf3:v113:perf3:app19:840:40 sweepA:v105:sweep:app20:1400:20 sweepB:v105:sweep:app21:1400:20; do
  N=${L%%:*}; r=${L#*:}; V=${r%%:*}; r=${r#*:}; M=${r%%:*}; r=${r#*:}; AD=${r%%:*}; r=${r#*:}; PT=${r%%:*}; PE=${r#*:}
  [ -f $P/$AD/wifi-addon.json ] || { echo "$N-ADDON-MISSING"; continue; }
  for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
  echo "=== ROUND $N $(date +%H:%M)"
  PHOTOS_TOTAL=$PT PHOTOS_EVERY=$PE zsh $R/round.sh $P/r36-kernel.macho "$C/x910-ufs-root-$V-ipados27-$M.toml" $N $P/$AD 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-260
  echo "ROUND-$N-END $(date +%H:%M)"
done
echo WINDOW7-DONE
