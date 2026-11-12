#!/bin/zsh
# Night chain 6: after night5 (adsp10), ui2 = r25 + v86 (helper, 8 min) + app11 (helper v5: HID retry, bl/blinfo, Safari scroll, GD).
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
N5=/private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/b3u91r300.output
until /usr/bin/grep -q NIGHT5-DONE $N5 2>/dev/null && [ -f $P/app11/kernel.macho.gpuaddon ]; do sleep 30; done
for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND ui2 $(date +%H:%M)"
zsh $R/round.sh $P/r25-kernel.macho "$C/x910-ufs-root-v86-ipados27-bl1.toml" ui2 $P/app11 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-ui2-END $(date +%H:%M)"
echo NIGHT6-DONE
