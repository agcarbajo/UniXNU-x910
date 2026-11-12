#!/bin/zsh
# iris1/iris2: a test addon = the perf72a recipe (gl60base, audio5-stage) with fw/ = adsp1/fwdir + everything in iris1-fw/ (the video
# EXTRA_PAIRS="videodecoders vd1-stage" adds the VideoToolbox plug-in. firmware fetched by fetch-vpu.sh, the X9AU test streams of rounds/video/make_x9au.py). Usage: make-iris-addon.sh [NAME] [USERDIR]
set -eu
N=${1:-iris1a}; U=${2:-apps47-user}; P=~/x910-build/27/x910-payload; cd $P
export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
rm -rf iris1-fwdir $N; mkdir iris1-fwdir; cp adsp1/fwdir/* iris1-fwdir/; cp iris1-fw/* iris1-fwdir/ 2>/dev/null || echo "NOTHING in iris1-fw"
ls -la iris1-fwdir
X910_JOB_ENV='{"com.apple.backboardd":{"CA_MAIN_DISPLAY_ORIENTATION":"1","NB_SURFACE_PROXY":"1","TU_SLIM_GMEM":"1","M2V_SHADOW_COPY_BACK":"1","M2V_PADDED_IN_PLACE":"1","M2V_READ_OVERSHOOT":"1","M2V_HEAP_DEVICE_SIZES":"1","TU_CP_STAMPS":"1"},"com.apple.iconservices.iconservicesagent":{"FORCE_SOFTWARE_RENDERER":"0","CI_ENABLE_METAL_GPU":"1"}}' python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg $U gl60base/kernel.macho.gpuaddon gl60base/kernel.macho.trustcache $N apps gd120-apps etc/x910 use14t-etc fw iris1-fwdir audio audio5-stage progressui logo1/stage ${=EXTRA_PAIRS:-} > rounds/addon-$N.log 2>&1
echo "ADDON-$N-OK"; ls -la $N
