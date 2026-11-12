#!/bin/zsh
# The use addon recipe (iris10a, 2026-11-11): make-use-addon.sh NAME [USERDIR] [APPSDIR]. Log in rounds/addon-NAME.log.
set -u
N=$1; U=${2:-apps53-user}; AP=${3:-apps3-stage}; cd ~/x910-build/27/x910-payload || exit 1
export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
rm -rf $N
X910_JOB_ENV='{"com.apple.iconservices.iconservicesagent":{"FORCE_SOFTWARE_RENDERER":"0","CI_ENABLE_METAL_GPU":"1"},"com.apple.backboardd":{"CA_MAIN_DISPLAY_ORIENTATION":"1","NB_SURFACE_PROXY":"1","TU_SLIM_GMEM":"1","M2V_SHADOW_COPY_BACK":"1","M2V_PADDED_IN_PLACE":"1","M2V_READ_OVERSHOOT":"1","M2V_HEAP_DEVICE_SIZES":"1"}}' python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg $U ${GLBASE:-gl62base}/kernel.macho.gpuaddon ${GLBASE:-gl62base}/kernel.macho.trustcache $N apps $AP etc/x910 use24-etc etc/restore iconrestore1 fw iris1-fwdir audio audio5-stage progressui logo1/stage hexfs sensors-hexfs videodecoders ${VD:-vd8-stage} ${=EXTRA_PAIRS:-} > rounds/addon-$N.log 2>&1
echo "addon $?"; ls -la $N | awk '{print $5, $9}'; tail -2 rounds/addon-$N.log | cut -c1-200
