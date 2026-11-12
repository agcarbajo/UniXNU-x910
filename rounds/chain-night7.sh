#!/bin/zsh
# Queue (2026-11-10 04:52): perf51a addon (CA_FORCE_TRIPLE_BUFFERED_LATENCY) after the perf49a build; after sw6 (chain2) and r66:
# perf51a (window149), perf48a/b (window146), perf50a (window148), perf49a (window147), perf47a/b (window145).
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
while pgrep -f "make-x910-wifi-addon27.py" > /dev/null; do sleep 10; done
for a in perf48a perf49a perf50a; do [ -f $P/$a/wifi-addon.json ] && echo "$a ok" || echo "$a MISSING"; done
cd $P && export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" && rm -rf perf51a
X910_JOB_ENV='{"com.apple.backboardd":{"CA_MAIN_DISPLAY_ORIENTATION":"1","NB_SURFACE_PROXY":"1","TU_SLIM_GMEM":"1","M2V_SHADOW_COPY_BACK":"1","M2V_PADDED_IN_PLACE":"1","M2V_READ_OVERSHOOT":"1","M2V_HEAP_DEVICE_SIZES":"1","TU_CP_STAMPS":"1","CA_FORCE_TRIPLE_BUFFERED_LATENCY":"1"},"com.apple.iconservices.iconservicesagent":{"FORCE_SOFTWARE_RENDERER":"0","CI_ENABLE_METAL_GPU":"1"}}' python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg apps17-user gl60base/kernel.macho.gpuaddon gl60base/kernel.macho.trustcache perf51a apps gd120-apps etc/x910 use14t-etc fw adsp1/fwdir audio audio3-stage progressui logo1/stage > $R/addon-perf51a.log 2>&1
echo "perf51a exit $?"
until grep -q "CHAIN2 sw6 end\|CHAIN2-STOP" $R/chain-night2.out 2>/dev/null; do sleep 15; done
until grep -q "BUILD-r66-OK\|BUILD-r66-FAILED" $R/build-r66.out 2>/dev/null; do sleep 15; done
if grep -q "BUILD-r66-OK" $R/build-r66.out; then
  for w in 149 146 148 147; do
    cd $R && X910_ROOT=~/x910-work/ipados zsh window$w.sh > window$w.out 2>&1; echo "CHAIN7 window$w end $(date +%H:%M:%S) $(tail -1 window$w.out)"
  done
else
  echo CHAIN7-r66-FAILED
fi
cd $R && X910_ROOT=~/x910-work/ipados zsh window145.sh > window145.out 2>&1; echo "CHAIN7 window145 end $(date +%H:%M:%S) $(tail -1 window145.out)"
