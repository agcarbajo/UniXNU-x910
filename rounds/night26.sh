#!/bin/zsh
# Day chain 26: addon app19 (app16 + the perf helper script: Safari and Settings scrolled) once app18 is built; after night25: perf0 =
# r32 + v103 (use4 + log-power/display + helper) and perf1 = r32 + v104 (perf0 + sheng-gpu-dcvs-min=6), both with app19.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
until /usr/bin/grep -q 'ADDON-app18' /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bl3h387zn.output 2>/dev/null; do sleep 20; done
cd $P && export PATH=~/x910-build/27/bin27:~/x910-build/27/bin:$PATH && python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg app1-user metal1/kernel.macho.gpuaddon metal1/kernel.macho.trustcache app19 apps app1-apps etc/x910 perf-etc fw adsp1/fwdir audio audio1-stage progressui logo1/stage > rounds/addon-app19.log 2>&1; echo "ADDON-app19 rc=$?"
until /usr/bin/grep -q 'NIGHT25-DONE\|R32-MISSING\|APP18-MISSING' /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bl3h387zn.output 2>/dev/null && [ ! -f $R/HOLD-night26 ]; do sleep 30; done
[ -f $P/r32-kernel.macho ] && [ -f $P/app19/wifi-addon.json ] || { echo PERF-INPUTS-MISSING; exit 1; }
for L in perf0:v103 perf1:v104; do
  N=${L%%:*}; V=${L##*:}
  for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
  echo "=== ROUND $N $(date +%H:%M)"
  zsh $R/round.sh $P/r32-kernel.macho "$C/x910-ufs-root-$V-ipados27-$N.toml" $N $P/app19 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
  echo "ROUND-$N-END $(date +%H:%M)"
done
echo NIGHT26-DONE
