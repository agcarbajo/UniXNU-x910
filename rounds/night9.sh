#!/bin/zsh
# Night chain 9: after night8 (bl4), bl5 = r28 (IOMFB brightness intercept) + v86 + app12.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
N8=/private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bxhvehgzi.output
until /usr/bin/grep -q NIGHT8-DONE $N8 2>/dev/null && [ -f $P/r28-kernel.macho ] && [ -f $P/app12/wifi-addon.json ]; do sleep 30; done
for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND bl5 $(date +%H:%M)"
zsh $R/round.sh $P/r28-kernel.macho "$C/x910-ufs-root-v86-ipados27-bl1.toml" bl5 $P/app12 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-bl5-END $(date +%H:%M)"
echo NIGHT9-DONE
