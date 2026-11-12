#!/bin/zsh
# Queue (2026-11-10 06:40): sw10a addon now; after chain14 stops (STOP-CHAIN4, after perf49a): rot1 (157), sw10 (158), perf48a/b (146),
# perf50a rerun (148), perf47a/b (145), sw9 (155). rounds/STOP-CHAIN6 stops it.
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
( cd $P && export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" && rm -rf sw10a &&
  X910_JOB_ENV='{"com.apple.backboardd":{"CA_MAIN_DISPLAY_ORIENTATION":"1","NB_SURFACE_PROXY":"1","TU_SLIM_GMEM":"1","M2V_SHADOW_COPY_BACK":"1","M2V_PADDED_IN_PLACE":"1","M2V_READ_OVERSHOOT":"1","M2V_HEAP_DEVICE_SIZES":"1"},"com.apple.iconservices.iconservicesagent":{"FORCE_SOFTWARE_RENDERER":"0","CI_ENABLE_METAL_GPU":"1"}}' python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg apps21-user gl60base/kernel.macho.gpuaddon gl60base/kernel.macho.trustcache sw10a apps gd120-apps etc/x910 use14t-etc fw adsp1/fwdir audio audio3-stage progressui logo1/stage > $R/addon-sw10a.log 2>&1; echo "sw10a exit $?" ) &
while pgrep -f "chain-night14.sh" > /dev/null; do sleep 10; done
rm -f $R/STOP-CHAIN4
for w in 157 158 146 148 145 155; do
  [ -f $R/STOP-CHAIN6 ] && { echo "CHAIN16 stopped before window$w"; exit 0; }
  [ $w = 158 ] && wait
  cd $R && X910_ROOT=~/x910-work/ipados zsh window$w.sh > window$w.out 2>&1; echo "CHAIN16 window$w end $(date +%H:%M:%S) $(tail -1 window$w.out)"
done
