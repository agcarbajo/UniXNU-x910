#!/bin/zsh
# window19: rot4 = r44 + v130 (use10t args) + addon app34 (use10 landscape + helper touches as the touch screen's service; lock-screen
# long press = wallpaper editor, home and Control Center swipes) + ADT bl8. Photos every 10 s. Restores the use state.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && PHOTOS_TOTAL=720 PHOTOS_EVERY=10 zsh round.sh $P/r44-kernel.macho "$C/x910-ufs-root-v130-ipados27-use10t.toml" rot4 $P/app34 $P/bl8k/kernel.macho.adt > $R/round-rot4.log 2>&1
echo "ROT4-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-rot4.log
