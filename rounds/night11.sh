#!/bin/zsh
# Night chain 11: after night10 (use5 validation), ui3 = r27 + v86 (helper 8 min) + app12 (late unlock, Settings, CC, Safari).
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
N10=/private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bypdqbnx2.output
until /usr/bin/grep -q NIGHT10-DONE $N10 2>/dev/null; do sleep 30; done
for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND ui3 $(date +%H:%M)"
zsh $R/round.sh $P/r27-kernel.macho "$C/x910-ufs-root-v86-ipados27-bl1.toml" ui3 $P/app12 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-ui3-END $(date +%H:%M)"
echo NIGHT11-DONE
