#!/bin/zsh
# Day chain 27: addons app20/app21 (sweep-user = app1-user with the helper that has 'alive'; helper scripts sweepA/sweepB: 21 system
# apps each opened through FrontBoard for ~40 s) once app19 is built; after night26: sweepA and sweepB = r32 + v105 (use4 + helper,
# ping 1300), photos every 20 s for 1400 s.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
until /usr/bin/grep -q 'ADDON-app19' /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bki6jo1xc.output 2>/dev/null; do sleep 20; done
cd $P && export PATH=~/x910-build/27/bin27:~/x910-build/27/bin:$PATH
for A in app20:sweepA app21:sweepB; do
  python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg sweep-user metal1/kernel.macho.gpuaddon metal1/kernel.macho.trustcache ${A%%:*} apps app1-apps etc/x910 ${A##*:}-etc fw adsp1/fwdir audio audio1-stage progressui logo1/stage > rounds/addon-${A%%:*}.log 2>&1; echo "ADDON-${A%%:*} rc=$?"
done
until /usr/bin/grep -q 'NIGHT26-DONE\|PERF-INPUTS-MISSING' /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bki6jo1xc.output 2>/dev/null && [ ! -f $R/HOLD-night27 ]; do sleep 30; done
for L in sweepA:app20 sweepB:app21; do
  N=${L%%:*}; A=${L##*:}
  [ -f $P/r32-kernel.macho ] && [ -f $P/$A/wifi-addon.json ] || { echo "$N-INPUTS-MISSING"; continue; }
  for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
  echo "=== ROUND $N $(date +%H:%M)"
  PHOTOS_TOTAL=1400 PHOTOS_EVERY=20 zsh $R/round.sh $P/r32-kernel.macho "$C/x910-ufs-root-v105-ipados27-sweep.toml" $N $P/$A 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
  echo "ROUND-$N-END $(date +%H:%M)"
done
echo NIGHT27-DONE
