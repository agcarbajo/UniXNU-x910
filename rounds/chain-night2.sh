#!/bin/zsh
# After chain-night1 (perf46, ESP q3, ram2): build sw6a (use env + apps18-user helper gest11), run sw6 (window144).
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
until grep -q "PERF46-ADDONS-DONE" $R/build-perf46.out 2>/dev/null; do sleep 10; done
cd $P && export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" && rm -rf sw6a
X910_JOB_ENV='{"com.apple.backboardd":{"CA_MAIN_DISPLAY_ORIENTATION":"1","NB_SURFACE_PROXY":"1","TU_SLIM_GMEM":"1","M2V_SHADOW_COPY_BACK":"1","M2V_PADDED_IN_PLACE":"1","M2V_READ_OVERSHOOT":"1","M2V_HEAP_DEVICE_SIZES":"1"},"com.apple.iconservices.iconservicesagent":{"FORCE_SOFTWARE_RENDERER":"0","CI_ENABLE_METAL_GPU":"1"}}' python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg apps18-user gl60base/kernel.macho.gpuaddon gl60base/kernel.macho.trustcache sw6a apps gd120-apps etc/x910 use14t-etc fw adsp1/fwdir audio audio3-stage progressui logo1/stage > $R/addon-sw6a.log 2>&1
echo "sw6a exit $?"
until grep -q "CHAIN ram2 end\|CHAIN-STOP" $R/chain-night1.out 2>/dev/null; do sleep 15; done
grep -q "WINDOW143-DONE" $R/window143.out || { echo CHAIN2-STOP-ram2; exit 1; }
cd $R && X910_ROOT=~/x910-work/ipados zsh window144.sh > window144.out 2>&1
echo "CHAIN2 sw6 end $(date +%H:%M:%S) $(tail -1 window144.out)"
