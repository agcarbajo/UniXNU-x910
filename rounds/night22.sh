#!/bin/zsh
# Day chain 22: after night21, amp2 = r30 + v99 (x910-amp=4: full CS35L45 initialisation, GLOBAL_EN off) + app14.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
until /usr/bin/grep -l 'NIGHT21-DONE\|USE5D-SKIPPED\|USE5-STAGE-FAILED' /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/*.output >/dev/null 2>&1 && [ -f $P/r30-kernel.macho ]; do sleep 30; done
for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND amp2 $(date +%H:%M)"
zsh $R/round.sh $P/r30-kernel.macho "$C/x910-ufs-root-v99-ipados27-amp2.toml" amp2 $P/app14 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-amp2-END $(date +%H:%M)"
echo NIGHT22-DONE
