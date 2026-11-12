#!/bin/zsh
# Window 10: use8t = r39 + v117 + app27 once the addon build (pid 54850) and r39 are done.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
while kill -0 54850 2>/dev/null; do sleep 10; done
until /usr/bin/grep -q 'BUILD-r39' /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bpfuhken8.output 2>/dev/null; do sleep 15; done
[ -f $P/r39-kernel.macho ] && [ -f $P/app27/wifi-addon.json ] || { echo USE8T-INPUTS-MISSING; ls $P/app27; exit 1; }
for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND use8t $(date +%H:%M)"
PHOTOS_TOTAL=1000 PHOTOS_EVERY=20 zsh $R/round.sh $P/r39-kernel.macho "$C/x910-ufs-root-v117-ipados27-use8t.toml" use8t $P/app27 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-300
echo ROUND-use8t-END
