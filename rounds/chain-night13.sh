#!/bin/zsh
# Queue (2026-11-10 05:45): after sw8 (window153, running): make-use22 + use22t (154), perf53a vsync lock (156, kernel r68), perf51a (149),
# perf52a (150), perf48a/b (146), perf50a (148), perf49a (147), perf47a/b (145), sw9 (155). rounds/STOP-CHAIN3 stops it.
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
( while pgrep -f "make-x910-wifi-addon27.py" > /dev/null; do sleep 10; done; cd $P && rm -rf sw9a &&
  X910_JOB_ENV='{"com.apple.backboardd":{"NB_SURFACE_PROXY":"1","TU_SLIM_GMEM":"1","M2V_SHADOW_COPY_BACK":"1","M2V_PADDED_IN_PLACE":"1","M2V_READ_OVERSHOOT":"1","M2V_HEAP_DEVICE_SIZES":"1"},"com.apple.iconservices.iconservicesagent":{"FORCE_SOFTWARE_RENDERER":"0","CI_ENABLE_METAL_GPU":"1"}}' python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg apps20-user gl60base/kernel.macho.gpuaddon gl60base/kernel.macho.trustcache sw9a apps gd120-apps etc/x910 use14t-etc fw adsp1/fwdir audio audio3-stage progressui logo1/stage > $R/addon-sw9a.log 2>&1; echo "sw9a exit $?" ) &
while pgrep -f "window153.sh" > /dev/null; do sleep 10; done
echo "CHAIN13 sw8 done $(date +%H:%M:%S) $(tail -1 $R/window153.out)"
run() { [ -f $R/STOP-CHAIN3 ] && { echo "CHAIN13 stopped before window$1"; exit 0; }; cd $R && X910_ROOT=~/x910-work/ipados zsh window$1.sh > window$1.out 2>&1; echo "CHAIN13 window$1 end $(date +%H:%M:%S) $(tail -1 window$1.out)"; }
until grep -q "BUILD-r67-OK\|BUILD-r67-FAILED" $R/build-r67.out 2>/dev/null; do sleep 15; done
if grep -q "BUILD-r67-OK" $R/build-r67.out; then
  X910_ROOT=~/x910-work/ipados zsh $R/make-use22.sh $P/r67-kernel.macho > $R/make-use22.out 2>&1; echo "CHAIN13 make-use22: $(tail -1 $R/make-use22.out)"
  run 154
fi
until grep -q "BUILD-r68-OK\|BUILD-r68-FAILED" $R/build-r68.out 2>/dev/null; do sleep 15; done
grep -q "BUILD-r68-OK" $R/build-r68.out && run 156 || echo "CHAIN13 r68 build failed"
for w in 149 150 146 148 147 145; do run $w; done
wait
run 155
