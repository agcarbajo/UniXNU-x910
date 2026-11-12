#!/bin/zsh
# window27: rem1 = r45 + v130 (use10t args) + addon app41 (use11 + the helper's remote server) + ADT bl8. While the round runs, the Mac
# finds the tablet on TCP 7910 and drives it over Wi-Fi (rounds/x910_remote.py); the session goes to rounds/remote-rem1.log.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"; L=$R/remote-rem1.log
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && (PHOTOS_TOTAL=720 PHOTOS_EVERY=20 zsh round.sh $P/r45-kernel.macho "$C/x910-ufs-root-v130-ipados27-use10t.toml" rem1 $P/app41 $P/bl8k/kernel.macho.adt > $R/round-rem1.log 2>&1; echo "REM1-ROUND-DONE $(date +%H:%M)") &
: > $L
for i in {1..45}; do
  sleep 20
  if python3 $R/x910_remote.py ip >> $L 2>&1; then echo "CONNECTED $(date +%H:%M:%S)" >> $L; break; fi
done
python3 $R/x910_remote.py "alive backboardd" "alive iconservicesagent" "bks" "bksset 0.6" "bks" "envof iconservicesagent" "icontest wifi,battery,camera" >> $L 2>&1
python3 $R/x910_remote.py "homebutton" >> $L 2>&1
sleep 15
python3 $R/x910_remote.py "open-fbs com.apple.mobilesafari" >> $L 2>&1
sleep 20
python3 $R/x910_remote.py --out $R/remote-rem1-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out" >> $L 2>&1
python3 $R/x910_remote.py "ls /private/var/mobile/Library/Logs" >> $L 2>&1
echo "REMOTE-DONE $(date +%H:%M:%S)" >> $L
wait
echo "REM1-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-rem1.log
