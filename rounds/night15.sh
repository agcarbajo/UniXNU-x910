#!/bin/zsh
# Night chain 15: after night14 (ui4), bl6b = r27 + v86 + app12 with the ident2 ADT (root model iPad8,12), restoring the use state after.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
until /usr/bin/grep -l NIGHT14-DONE /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/*.output >/dev/null 2>&1; do sleep 30; done
for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND bl6b $(date +%H:%M)"
zsh $R/round.sh $P/r27-kernel.macho "$C/x910-ufs-root-v86-ipados27-bl1.toml" bl6b $P/app12 ~/x910-build/27/x910-payload-ident2/kernel.macho.adt 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-bl6b-END $(date +%H:%M)"
echo NIGHT15-DONE
