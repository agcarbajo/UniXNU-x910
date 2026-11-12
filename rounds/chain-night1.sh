#!/bin/zsh
# Night chain 2026-11-10: after sw5 (window141) -> perf46a/b (window142) -> install loader q3 on the ESP -> ram2 (window143).
R=~/x910-build/27/x910-payload/rounds
until grep -q "WINDOW141-DONE\|NO-TWRP" $R/window141.out 2>/dev/null; do sleep 10; done
until grep -q "PERF46-ADDONS-DONE" $R/build-perf46.out 2>/dev/null; do sleep 10; done
echo "CHAIN perf46 start $(date +%H:%M:%S)"
cd $R && X910_ROOT=~/x910-work/ipados zsh window142.sh > window142.out 2>&1
echo "CHAIN perf46 end $(date +%H:%M:%S) $(tail -1 window142.out)"
grep -q "WINDOW142-DONE" window142.out || { echo CHAIN-STOP-perf46; exit 1; }
cd ~/x910-work/ipados && adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version && python3 tools/update_x910_esp_file.py EFI/UniXNU/X910/DarwinBootArm64e-q3.efi ~/x910-build/27/loader-work/artifacts/darwinboot-arm64e-q3/DarwinBootArm64e.efi --expect absent --record artifacts/esp-loader-q3 > $R/esp-q3.out 2>&1
echo "CHAIN esp-q3 rc=$? $(grep -E '"status"' $R/esp-q3.out | head -2 | tr -d '\n')"
cd $R && X910_ROOT=~/x910-work/ipados zsh window143.sh > window143.out 2>&1
echo "CHAIN ram2 end $(date +%H:%M:%S) $(tail -1 window143.out)"
