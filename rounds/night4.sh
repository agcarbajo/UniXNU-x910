#!/bin/zsh
# Night chain 4: after night3, bl3 = r23 (backlight key trace) + v86 (helper 8 min) + app9 (helper v4: bl/blinfo).
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
N3=/private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/boz70x17k.output
until /usr/bin/grep -q NIGHT3-DONE $N3 2>/dev/null && [ -f $P/r23-kernel.macho ] && [ -f $P/app9/kernel.macho.gpuaddon ]; do sleep 30; done
for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND bl3 $(date +%H:%M)"
zsh $R/round.sh $P/r23-kernel.macho "$C/x910-ufs-root-v86-ipados27-bl1.toml" bl3 $P/app9 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-bl3-END $(date +%H:%M)"
echo NIGHT4-DONE
