#!/bin/zsh
# Day chain 24: after night23 (audio1), gd1 = r31 + v101 (apps1 args, exit trace for GeometryJump, log-sys, ping 480) + app17
# (app16 with the Geometry Dash helper script). Restores the use state after.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
until /usr/bin/grep -l 'NIGHT23-DONE' /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bzingb1lj.output >/dev/null 2>&1 && [ -f $P/app17/wifi-addon.json ] && [ ! -f $P/rounds/HOLD-night24 ]; do sleep 30; done
for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND gd1 $(date +%H:%M)"
zsh $R/round.sh $P/r31-kernel.macho "$C/x910-ufs-root-v101-ipados27-gd1.toml" gd1 $P/app17 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-gd1-END $(date +%H:%M)"
echo NIGHT24-DONE
