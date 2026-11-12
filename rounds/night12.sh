#!/bin/zsh
# Night chain 12: after night11 (ui3), bl6 = r27 + v86 + app12 with the ident2 ADT (root model iPad8,12): does CoreBrightness adopt the
# backlight (L req from backboardd, "fb:" keys) with an LCD iPad identity? The round restores the use state (use5) and its ADT after.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
N11=/private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/be2zboe14.output
until /usr/bin/grep -q NIGHT11-DONE $N11 2>/dev/null; do sleep 30; done
[ -f ~/x910-build/27/x910-payload-ident2/kernel.macho.adt ] || { echo NO-IDENT2-ADT; exit 1; }
for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND bl6 $(date +%H:%M)"
zsh $R/round.sh $P/r27-kernel.macho "$C/x910-ufs-root-v86-ipados27-bl1.toml" bl6 $P/app12 ~/x910-build/27/x910-payload-ident2/kernel.macho.adt 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-bl6-END $(date +%H:%M)"
echo NIGHT12-DONE
