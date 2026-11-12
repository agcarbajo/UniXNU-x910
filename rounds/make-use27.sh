#!/bin/zsh
# use27 (2026-11-11 night, candidate): kernel r9x (armcpu-edge on by default: full Edge scheduler + X3 preferred, ls-keep, GPU 719 MHz
# table, adaptive frame floors, kern.x910_boost) sealed with the v180 args, ADT bl13, addon use29a (use27a + helper top/touchBoost/rescue port, ls-keep off +
# audio5-stage: the BTAudioHALPlugin binary shadowed, so audiomxd no longer loops on bluetoothd). Usage: make-use27.sh KERNEL
# use26 (2026-11-10 17:25) = use25 with addon use27a (helper gest29: landscape sense swapped by default, autorotation flip 2; the owner saw
# portrait right and both landscapes 180 degrees off with use25; sensors lookup retried every 1 s). Same kernel r82, menu v180, ADT bl13.
# use25 (2026-11-10 17:00) = use24 with addon use26a (helper gest28: autorotation turned one quarter back, the owner saw the UI 90 degrees
# to the left in every pose; Logs/x910-autorot-turn / remote `autorotturn N` adjusts it). Same kernel r82, menu v180, ADT bl13. Usage: make-use25.sh KERNEL
# use24 (2026-11-10 14:00, owner asked to test rotation, charging and location in the system): kernel r82 (r79 rotation chain + SM5714
# charging: cable in 1 s, MUIC SDP/CDP/DCP, Type-C Rp up to 3 A, ENQ4FET, thermal guard) sealed with menu v180 (v178 + x910-battery=3),
# ADT bl13, addon use25a (use23a + helper gest27: locationd kept out of launchd's disabled.plist, HID accelerometer feed). Usage: make-use24.sh KERNEL
# use23 (2026-11-10, candidate, needs the owner's OK): use22 + rotation: kernel r72 (FastRPC sensors domain attach, kern.x910_fastrpc invoke + kern.x910_ssc QMI to the sensors' service 0x190) sealed with the v178 args (= v175 entry 1 + x910-fastrpc=2), ADT bl13, addon ${USE27_ADDON:-use29a} (use21a + hexagonrpcd with registry writes + HexagonFS tree at /private/var/ngpu/hexfs + helper gest21 with etc/x910/autorot: hexagonrpcd + accelerometer autorotation at boot). Usage: make-use23.sh KERNEL
# use22 (2026-11-10 night): use21 + 12 GiB window: kernel r67 (r65 + lean prologue option, off; compressor pool capped at 4 GiB over 8 GiB) sealed with the v175 args (= v169, loader q3: ram2 span over the UEFI RBIN reserve), ADT bl13 (darwinboot-memory-size 12 GiB), addon ${USE27_ADDON:-use29a}. Usage: make-use22.sh KERNEL
# Was: use20 (2026-11-09 night): kernel r63 (r62 + native 4K bootstrap page-table pool of 40 pages: windows up to 16 GiB) sealed with the v165 args (= v162; loader ram1), ADT bl12r (7.5 GiB window), addon ${USE27_ADDON:-use29a} (plugin gl56: bridge 0046 linked functions with constants = RenderBox icon glyphs). Usage: make-use20.sh KERNEL
# Was: use18 (2026-11-09 night): use17 with addon use18a (plugin gl52: translator 0039-0044 levers on in backboardd; perf42 animation time lost 44 % -> 32 %). Was: use17: kernel r58 sealed with the v156 entry-4 args (as use16), ADT ${USE17_ADT:-bl11} (bl9 + /defaults kern.vm_compressor=2: no swap, no freezer), addon use18a (2026-11-09 plugin: surface twin + slim GMEM + translator 0034-0038; helper apps6 with vm.freeze_enabled=0; Geometry Dash without its 60 cap). Usage: make-use17.sh KERNEL
# files: new helper, Speaker HAL plug-in, dasd placeholder, apps, logo, ADSP firmware; no test script), use4f's ADT and Data seed.
# restore-use2.sh prefers it once use9k/APPROVED exists (written after a verified boot). Usage: make-use9.sh KERNEL
set -u
KSRC=$1; P=~/x910-build/27/x910-payload; W=$P/use27k; S=~/x910-build/27/UniXNU-ipados27/scripts
M="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config/x910-ufs-root-v180-ipados27-use24.toml"
export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" DEVELOPER_DIR=/Applications/Xcode_26.6.app/Contents/Developer UNIXNU_UEFI="/Volumes/DATA/Proyectos/x910/iPad OS/sources/uefi-sheng"
rm -rf $W; mkdir -p $W && cd $W || exit 1
cp $KSRC kernel.macho && cp kernel.macho kernel.unsealed.macho
(python3 $S/patch-xnu-entry-probe.py --panic-screen --no-reset --no-bars kernel.macho > patch.log 2>&1 || python3 $S/patch-xnu-entry-probe.py --no-reset --no-bars kernel.macho > patch.log 2>&1)
python3 -c "
import re,sys;t=open(sys.argv[1]).read();e=[x for x in t.split('[[entry]]') if 'id = \"ipados27-test\"' in x][0];print(re.search(r'^args = \"(.*)\"$',e,re.M)[1],end='')" "$M" > kernel-args.txt
UNIXNU_XNU_ARCH=arm64e UNIXNU_IOS_VERSION=27.0 python3 $S/seal-source-crypto-kernel.py --kernel-args "$(cat kernel-args.txt)" kernel.macho > seal.log 2>&1 || { echo SEAL-FAILED; exit 1; }
cp ${USE27_ADT:-$HOME/x910-build/27/x910-payload-bl13/kernel.macho.adt} kernel.macho.adt && cp $P/use4fk/x910-data27.dbr . && cp $P/${USE27_ADDON:-use29a}/kernel.macho.gpuaddon $P/${USE27_ADDON:-use28a}/kernel.macho.trustcache .
unset DEVELOPER_DIR
/opt/local/bin/python3.12 ~/x910-build/loader-test/run_adt.py kernel.macho --adt kernel.macho.adt --trustcache kernel.macho.trustcache --gpuaddon kernel.macho.gpuaddon --initrd x910-data27.dbr > run_adt.log 2>&1
tail -1 run_adt.log | grep -q PASS && echo "USE27-READY $(shasum -a 256 kernel.macho | cut -c1-16)" || { echo USE27-RUN-ADT-FAILED; tail -3 run_adt.log; }
