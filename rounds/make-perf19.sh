#!/bin/zsh
# perf19a: plugin gl28 (gl26 + translator patch 0034 + display surface twins, NB_SURFACE_PROXY=1) swapped in place into metal1's base (gl27base), then perf18b's addon recipe
# (apps6-user, use14t-etc, backboardd with the use-state orientation env plus TU_DEBUG=perf and its mesa.log).
set -u
P=~/x910-build/27/x910-payload; cd $P || exit 1
export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
B=~/x910-build/27/UniXNU-ipados27/build/adreno-metal-plugin27/NativeAdrenoMetal.bundle
rm -rf gl27base && python3 rounds/inplace_base.py $B gl27base > rounds/addon-gl27base.log 2>&1 || { echo GL27BASE-FAILED; tail -3 rounds/addon-gl27base.log; exit 1; }
rm -rf perf19a
X910_JOB_ENV='{"com.apple.backboardd":{"CA_MAIN_DISPLAY_ORIENTATION":"1","NB_SURFACE_PROXY":"1","TU_DEBUG":"perf","MESA_LOG_FILE":"/private/var/mobile/Library/Caches/com.apple.backboardd/m2v/mesa.log"},"com.apple.iconservices.iconservicesagent":{"FORCE_SOFTWARE_RENDERER":"0","CI_ENABLE_METAL_GPU":"1"}}' python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg apps6-user gl27base/kernel.macho.gpuaddon gl27base/kernel.macho.trustcache perf19a apps app1-apps etc/x910 use14t-etc fw adsp1/fwdir audio audio3-stage progressui logo1/stage > rounds/addon-perf19a.log 2>&1 || { echo PERF19A-FAILED; tail -5 rounds/addon-perf19a.log; exit 1; }
python3 -c "import json,sys;print(json.dumps(json.load(open(sys.argv[1]))['launchd_cache']['job_environment']))" perf19a/wifi-addon.json
echo "PERF19A-READY $(shasum -a 256 perf19a/kernel.macho.gpuaddon | cut -c1-16)"
