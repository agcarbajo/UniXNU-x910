#!/bin/zsh
# window13 (changed 02:55 for the owner's Mac reboot): launch3 only (r42 + v126 = launch2 with sheng-gpu-dcvs=3; app28 = the 8-launch
# script). It needs no photos: the Mac may reboot once the tablet is booting (round.sh then dies; the tablet returns to TWRP alone by
# the loader watchdog). round_finish.sh launch3 <menu> pulls the log, scrubs the passphrase and restores use9 afterwards.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r42-kernel.macho "$C/x910-ufs-root-v126-ipados27-launch3.toml" launch3 $P/app28 > $R/round-launch3.log 2>&1
echo "LAUNCH3-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-launch3.log
