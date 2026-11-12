#!/bin/zsh
# Night chain 8: after night7 (adsp11), bl4 = r27 (cached packet page) + v86 (helper 8 min) + app11.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
N7=/private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/by83e1xag.output
until /usr/bin/grep -q NIGHT7-DONE $N7 2>/dev/null && [ -f $P/r27-kernel.macho ]; do sleep 30; done
for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND bl4 $(date +%H:%M)"
zsh $R/round.sh $P/r27-kernel.macho "$C/x910-ufs-root-v86-ipados27-bl1.toml" bl4 $P/app11 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-bl4-END $(date +%H:%M)"
echo NIGHT8-DONE
