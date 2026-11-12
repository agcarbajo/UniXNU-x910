#!/bin/zsh
# Queue (2026-11-10 06:55): addons rot2a (if missing) and sw11a (CA_DISABLE_SWAP_LAYERS) now; after chain16 stops (after sw10) and kernel
# r69: rot2 (159), sw11 (160), perf48a/b (146), perf50a (148), perf47a/b (145), sw9 (155). rounds/STOP-CHAIN8 stops it.
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
(
  while pgrep -f "make-x910-wifi-addon27.py" > /dev/null; do sleep 10; done
  cd $P
  [ -f rot2a/wifi-addon.json ] || { rm -rf rot2a; X910_JOB_ENV='{"com.apple.backboardd":{"CA_MAIN_DISPLAY_ORIENTATION":"1","NB_SURFACE_PROXY":"1","TU_SLIM_GMEM":"1","M2V_SHADOW_COPY_BACK":"1","M2V_PADDED_IN_PLACE":"1","M2V_READ_OVERSHOOT":"1","M2V_HEAP_DEVICE_SIZES":"1"},"com.apple.iconservices.iconservicesagent":{"FORCE_SOFTWARE_RENDERER":"0","CI_ENABLE_METAL_GPU":"1"}}' python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg apps22-user gl60base/kernel.macho.gpuaddon gl60base/kernel.macho.trustcache rot2a apps gd120-apps etc/x910 use14t-etc fw adsp1/fwdir audio audio3-stage progressui logo1/stage > $R/addon-rot2a.log 2>&1; echo "rot2a exit $?"; }
  rm -rf sw11a; X910_JOB_ENV='{"com.apple.backboardd":{"CA_MAIN_DISPLAY_ORIENTATION":"1","NB_SURFACE_PROXY":"1","TU_SLIM_GMEM":"1","M2V_SHADOW_COPY_BACK":"1","M2V_PADDED_IN_PLACE":"1","M2V_READ_OVERSHOOT":"1","M2V_HEAP_DEVICE_SIZES":"1","CA_DISABLE_SWAP_LAYERS":"1"},"com.apple.iconservices.iconservicesagent":{"FORCE_SOFTWARE_RENDERER":"0","CI_ENABLE_METAL_GPU":"1"}}' python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg apps22-user gl60base/kernel.macho.gpuaddon gl60base/kernel.macho.trustcache sw11a apps gd120-apps etc/x910 use14t-etc fw adsp1/fwdir audio audio3-stage progressui logo1/stage > $R/addon-sw11a.log 2>&1; echo "sw11a exit $?"
) &
while pgrep -f "chain-night16.sh" > /dev/null; do sleep 10; done
rm -f $R/STOP-CHAIN6
wait
run() { [ -f $R/STOP-CHAIN8 ] && { echo "CHAIN18 stopped before window$1"; exit 0; }; cd $R && X910_ROOT=~/x910-work/ipados zsh window$1.sh > window$1.out 2>&1; echo "CHAIN18 window$1 end $(date +%H:%M:%S) $(tail -1 window$1.out)"; }
until grep -q "BUILD-r69-OK\|BUILD-r69-FAILED" $R/build-r69.out 2>/dev/null; do sleep 15; done
grep -q "BUILD-r69-OK" $R/build-r69.out && run 159 || echo "CHAIN18 r69 failed"
for w in 160 146 148 145 155; do run $w; done
