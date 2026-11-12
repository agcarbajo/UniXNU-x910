#!/bin/zsh
# Day chain 19: after amp1, bl7 = r27 + v86 + app14 with the bl7 ADT (/backlight + /core-brightness nodes of the real iPad17,3,
# dcp-brightness-node = 0): does CoreBrightness now drive the AppleARMBacklight service? (L req beyond the helper's two, L keys calls.)
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
until /usr/bin/grep -l NIGHT18-DONE /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/*.output >/dev/null 2>&1; do sleep 30; done
[ -f ~/x910-build/27/x910-payload-bl7/kernel.macho.adt ] || { echo NO-BL7-ADT; exit 1; }
for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND bl7 $(date +%H:%M)"
zsh $R/round.sh $P/r27-kernel.macho "$C/x910-ufs-root-v86-ipados27-bl1.toml" bl7 $P/app14 ~/x910-build/27/x910-payload-bl7/kernel.macho.adt 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-bl7-END $(date +%H:%M)"
echo NIGHT19-DONE
