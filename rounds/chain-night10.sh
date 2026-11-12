#!/bin/zsh
# Queue (2026-11-10 05:17): sw7a addon now; after sw6 (chain2): ram3 (151), sw7 (152), perf51a (149), perf52a (150), perf48a/b (146),
# perf50a (148), perf49a (147), perf47a/b (145). A file rounds/STOP-CHAIN stops it before the next round.
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
( cd $P && export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" && rm -rf sw7a &&
  X910_JOB_ENV='{"com.apple.backboardd":{"CA_MAIN_DISPLAY_ORIENTATION":"1","NB_SURFACE_PROXY":"1","TU_SLIM_GMEM":"1","M2V_SHADOW_COPY_BACK":"1","M2V_PADDED_IN_PLACE":"1","M2V_READ_OVERSHOOT":"1","M2V_HEAP_DEVICE_SIZES":"1"},"com.apple.iconservices.iconservicesagent":{"FORCE_SOFTWARE_RENDERER":"0","CI_ENABLE_METAL_GPU":"1"}}' python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg apps19-user gl60base/kernel.macho.gpuaddon gl60base/kernel.macho.trustcache sw7a apps gd120-apps etc/x910 use14t-etc fw adsp1/fwdir audio audio3-stage progressui logo1/stage > $R/addon-sw7a.log 2>&1; echo "sw7a exit $?" ) &
until grep -q "CHAIN2 sw6 end\|CHAIN2-STOP" $R/chain-night2.out 2>/dev/null; do sleep 15; done
for w in 151 152 149 150 146 148 147 145; do
  [ -f $R/STOP-CHAIN ] && { echo "CHAIN10 stopped before window$w"; exit 0; }
  [ $w = 152 ] && { wait; until [ -f $P/sw7a/wifi-addon.json ] || ! pgrep -f "make-x910-wifi-addon27.py.* sw7a " >/dev/null; do sleep 10; done; }
  cd $R && X910_ROOT=~/x910-work/ipados zsh window$w.sh > window$w.out 2>&1; echo "CHAIN10 window$w end $(date +%H:%M:%S) $(tail -1 window$w.out)"
done
