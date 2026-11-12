#!/bin/zsh
# After chain11: sw9 (155) with an addon whose backboardd env lacks CA_MAIN_DISPLAY_ORIENTATION.
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
while pgrep -f "make-x910-wifi-addon27.py" > /dev/null; do sleep 10; done
( cd $P && export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" && rm -rf sw9a &&
  X910_JOB_ENV='{"com.apple.backboardd":{"NB_SURFACE_PROXY":"1","TU_SLIM_GMEM":"1","M2V_SHADOW_COPY_BACK":"1","M2V_PADDED_IN_PLACE":"1","M2V_READ_OVERSHOOT":"1","M2V_HEAP_DEVICE_SIZES":"1"},"com.apple.iconservices.iconservicesagent":{"FORCE_SOFTWARE_RENDERER":"0","CI_ENABLE_METAL_GPU":"1"}}' python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg apps20-user gl60base/kernel.macho.gpuaddon gl60base/kernel.macho.trustcache sw9a apps gd120-apps etc/x910 use14t-etc fw adsp1/fwdir audio audio3-stage progressui logo1/stage > $R/addon-sw9a.log 2>&1; echo "sw9a exit $?" )
while pgrep -f "chain-night11.sh" > /dev/null; do sleep 15; done
[ -f $R/STOP-CHAIN2 ] && { echo "CHAIN12 stopped"; exit 0; }
cd $R && X910_ROOT=~/x910-work/ipados zsh window155.sh > window155.out 2>&1; echo "CHAIN12 window155 end $(date +%H:%M:%S) $(tail -1 window155.out)"
