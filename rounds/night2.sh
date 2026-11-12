#!/bin/zsh
# Night chain 2: after night1 (adsp7) ends, bl2 = r20 (backlight via DPU window, icon agent memlimit) + v86 (helper, 8 min) + app7.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
N1=/private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bm0izroib.output
until /usr/bin/grep -q NIGHT1-DONE $N1 2>/dev/null && [ -f $P/r20-kernel.macho ]; do sleep 30; done
for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND bl2 $(date +%H:%M)"
zsh $R/round.sh $P/r20-kernel.macho "$C/x910-ufs-root-v86-ipados27-bl1.toml" bl2 $P/app7 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-bl2-END $(date +%H:%M)"
