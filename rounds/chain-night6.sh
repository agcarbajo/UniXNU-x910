#!/bin/zsh
# Reordered queue (2026-11-10 04:50): addons perf50a (CA_DISABLE_TILE_SHADERS) and perf49a (forcecb) after the perf48a build; then after
# sw6 (chain2) and kernel r66: perf48a/b (window146), perf50a (window148), perf49a (window147), perf47a/b (window145).
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
while pgrep -f "make-x910-wifi-addon27.py.* perf48a " > /dev/null; do sleep 10; done
[ -f $P/perf48a/wifi-addon.json ] && echo "perf48a built" || echo "perf48a MISSING"
cd $P && export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
BASE='"CA_MAIN_DISPLAY_ORIENTATION":"1","NB_SURFACE_PROXY":"1","TU_SLIM_GMEM":"1","M2V_SHADOW_COPY_BACK":"1","M2V_PADDED_IN_PLACE":"1","M2V_READ_OVERSHOOT":"1","M2V_HEAP_DEVICE_SIZES":"1","TU_CP_STAMPS":"1"'
AG='"com.apple.iconservices.iconservicesagent":{"FORCE_SOFTWARE_RENDERER":"0","CI_ENABLE_METAL_GPU":"1"}'
for spec in 'perf50a:,"CA_DISABLE_TILE_SHADERS":"1"' 'perf49a:,"TU_DEBUG":"forcecb"'; do
  L=${spec%%:*}; X=${spec#*:}; rm -rf $L
  X910_JOB_ENV="{\"com.apple.backboardd\":{$BASE$X},$AG}" python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg apps17-user gl60base/kernel.macho.gpuaddon gl60base/kernel.macho.trustcache $L apps gd120-apps etc/x910 use14t-etc fw adsp1/fwdir audio audio3-stage progressui logo1/stage > $R/addon-$L.log 2>&1
  echo "$L exit $?"
done
until grep -q "CHAIN2 sw6 end\|CHAIN2-STOP" $R/chain-night2.out 2>/dev/null; do sleep 15; done
until grep -q "BUILD-r66-OK\|BUILD-r66-FAILED" $R/build-r66.out 2>/dev/null; do sleep 15; done
if grep -q "BUILD-r66-OK" $R/build-r66.out; then
  cd $R && X910_ROOT=~/x910-work/ipados zsh window146.sh > window146.out 2>&1; echo "CHAIN6 perf48 end $(date +%H:%M:%S) $(tail -1 window146.out)"
  cd $R && X910_ROOT=~/x910-work/ipados zsh window148.sh > window148.out 2>&1; echo "CHAIN6 perf50 end $(date +%H:%M:%S) $(tail -1 window148.out)"
  cd $R && X910_ROOT=~/x910-work/ipados zsh window147.sh > window147.out 2>&1; echo "CHAIN6 perf49 end $(date +%H:%M:%S) $(tail -1 window147.out)"
else
  echo CHAIN6-r66-FAILED
fi
cd $R && X910_ROOT=~/x910-work/ipados zsh window145.sh > window145.out 2>&1; echo "CHAIN6 perf47 end $(date +%H:%M:%S) $(tail -1 window145.out)"
