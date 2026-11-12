#!/bin/zsh
# window26: use11t = r45 + v130 (use10t args) + addon use11t + ADT bl8 (validation: Settings icons, widgets, Safari, brightness); then
# seal use11k (make-use11.sh r45). APPROVED by hand after the photos. Restores the use state.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && PHOTOS_TOTAL=780 PHOTOS_EVERY=15 zsh round.sh $P/r45-kernel.macho "$C/x910-ufs-root-v130-ipados27-use10t.toml" use11t $P/use11t $P/bl8k/kernel.macho.adt > $R/round-use11t.log 2>&1
echo "USE11T-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-use11t.log
zsh $R/make-use11.sh $P/r45-kernel.macho
