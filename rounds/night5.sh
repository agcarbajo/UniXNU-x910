#!/bin/zsh
# Night chain 5: after night4 (bl3), adsp10 = r25 (prefetch, delay + printf markers) + v93 + app9.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
N4=/private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bdm0pgg7s.output
until /usr/bin/grep -q NIGHT4-DONE $N4 2>/dev/null && [ -f $P/r25-kernel.macho ]; do sleep 30; done
for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND adsp10 $(date +%H:%M)"
zsh $R/round.sh $P/r25-kernel.macho "$C/x910-ufs-root-v93-ipados27-adsp10.toml" adsp10 $P/app9 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-adsp10-END $(date +%H:%M)"
echo NIGHT5-DONE
