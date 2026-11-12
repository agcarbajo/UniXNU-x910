#!/bin/zsh
# perf48a addon (use env + TU_CP_STAMPS=1) after the sw6a build; then after chain3 (perf47) and kernel r66: perf48a/b (window146).
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
until grep -q "sw6a exit" $R/chain-night2.out 2>/dev/null; do sleep 10; done
cd $P && export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" && rm -rf perf48a
X910_JOB_ENV='{"com.apple.backboardd":{"CA_MAIN_DISPLAY_ORIENTATION":"1","NB_SURFACE_PROXY":"1","TU_SLIM_GMEM":"1","M2V_SHADOW_COPY_BACK":"1","M2V_PADDED_IN_PLACE":"1","M2V_READ_OVERSHOOT":"1","M2V_HEAP_DEVICE_SIZES":"1","TU_CP_STAMPS":"1"},"com.apple.iconservices.iconservicesagent":{"FORCE_SOFTWARE_RENDERER":"0","CI_ENABLE_METAL_GPU":"1"}}' python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg apps17-user gl60base/kernel.macho.gpuaddon gl60base/kernel.macho.trustcache perf48a apps gd120-apps etc/x910 use14t-etc fw adsp1/fwdir audio audio3-stage progressui logo1/stage > $R/addon-perf48a.log 2>&1
echo "perf48a exit $?"
until grep -q "CHAIN3 perf47 end" $R/chain-night3.out 2>/dev/null; do sleep 15; done
until grep -q "BUILD-r66-OK\|BUILD-r66-FAILED" $R/build-r66.out 2>/dev/null; do sleep 15; done
grep -q "BUILD-r66-OK" $R/build-r66.out || { echo CHAIN4-STOP-r66; exit 1; }
cd $R && X910_ROOT=~/x910-work/ipados zsh window146.sh > window146.out 2>&1
echo "CHAIN4 perf48 end $(date +%H:%M:%S) $(tail -1 window146.out)"
