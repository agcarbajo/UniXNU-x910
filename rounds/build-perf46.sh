#!/bin/zsh
# Builds perf46a (use env) and perf46b (use env + TU_DEBUG=sysmem) after the running sw5a build: one addon build at a time (same OS image).
cd ~/x910-build/27/x910-payload
export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
until [ -f rounds/addon-sw5a.done ]; do sleep 5; done
BASE='"CA_MAIN_DISPLAY_ORIENTATION":"1","NB_SURFACE_PROXY":"1","TU_SLIM_GMEM":"1","M2V_SHADOW_COPY_BACK":"1","M2V_PADDED_IN_PLACE":"1","M2V_READ_OVERSHOOT":"1","M2V_HEAP_DEVICE_SIZES":"1"'
AG='"com.apple.iconservices.iconservicesagent":{"FORCE_SOFTWARE_RENDERER":"0","CI_ENABLE_METAL_GPU":"1"}'
for v in a b; do
  EXTRA=""; [ $v = b ] && EXTRA=',"TU_DEBUG":"sysmem"'
  rm -rf perf46$v
  X910_JOB_ENV="{\"com.apple.backboardd\":{$BASE$EXTRA},$AG}" python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg apps17-user gl60base/kernel.macho.gpuaddon gl60base/kernel.macho.trustcache perf46$v apps gd120-apps etc/x910 use14t-etc fw adsp1/fwdir audio audio3-stage progressui logo1/stage > rounds/addon-perf46$v.log 2>&1
  echo "perf46$v exit $?"
done
echo PERF46-ADDONS-DONE
