#!/bin/zsh
# make_addon.sh BASE OUT [JOBENV-JSON]: addon OUT from the current plugin build (base dir BASE via inplace_base.py) with the test job env.
BASE=$1; OUT=$2; ENV=${3:-'{"com.apple.backboardd":{"CA_MAIN_DISPLAY_ORIENTATION":"1","NB_SURFACE_PROXY":"1","TU_SLIM_GMEM":"1"},"com.apple.iconservices.iconservicesagent":{"FORCE_SOFTWARE_RENDERER":"0","CI_ENABLE_METAL_GPU":"1"}}'}
cd ~/x910-build/27/x910-payload && export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
rm -rf $BASE $OUT && python3 rounds/inplace_base.py ~/x910-build/27/UniXNU-ipados27/build/adreno-metal-plugin27/NativeAdrenoMetal.bundle $BASE > rounds/addon-$BASE.log 2>&1 || { echo "base failed"; exit 1; }
X910_JOB_ENV="$ENV" python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg ${USER_STAGE:-apps6-user} $BASE/kernel.macho.gpuaddon $BASE/kernel.macho.trustcache $OUT apps gd120-apps etc/x910 use14t-etc fw adsp1/fwdir audio audio3-stage progressui logo1/stage ${=EXTRA:-} > rounds/addon-$OUT.log 2>&1; rc=$?
echo "addon $OUT exit $rc"; ls -la $OUT | head
