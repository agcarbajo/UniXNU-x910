#!/usr/bin/env bash
# round.sh NAME PREVNAME [noboot]: wait for CI on x910-v6, build candidate NAME, install over PREVNAME, reboot, wait for the return, read the report.
N=$1; P=$2; NOBOOT=$3
cd "C:/Users/agcar/Desktop/Aplicaciones/Custom Roms/GALAXY TAB S9 ULTRA/iPad OS"
export PYTHONIOENCODING=utf8
K=$(gh run list -R agcarbajo/UniXNU-q2q -b x910-v6 -L 1 --json databaseId --jq '.[0].databaseId'); echo "run $K $(date +%T)"
gh run watch $K -R agcarbajo/UniXNU-q2q --exit-status --interval 45 >/dev/null 2>&1; echo "ci=$? $(date +%T)"
rm -rf artifacts/xnu-macos/$N; gh run download $K -R agcarbajo/UniXNU-q2q -D artifacts/xnu-macos/$N
A=$(ls -d artifacts/xnu-macos/$N/q2q*); head -2 $A/source-build-report.json | tail -1 | cut -c1-40
grep -nE " error:|does not apply|patch failed|RuntimeError" $A/ci-build.log | head -6 | cut -c1-220
grep -q BUILT $A/source-build-report.json || { echo NOTBUILT; exit 1; }
sed -E "s#xnu-macos/[a-z0-9-]+/#xnu-macos/$N/#g; s#xnu-ufs-root-gpu-[a-z0-9]+#xnu-ufs-root-gpu-$N#g" artifacts/.tmp/v9.sh > artifacts/.tmp/$N.sh
powershell -NoProfile -Command "wsl.exe -u root bash '/mnt/c/Users/agcar/Desktop/Aplicaciones/Custom Roms/GALAXY TAB S9 ULTRA/iPad OS/artifacts/.tmp/$N.sh'" | tail -6 | cut -c1-110
adb wait-for-recovery
R=$(ls -d artifacts/xnu-ufs-root-gpu-$P/deploy-* | tail -1)/record.json; O=artifacts/gpu-userland-v8
python tools/update_ufs_root.py artifacts/xnu-ufs-root-gpu-$N --previous "$R" --owner-trust $O/owner-trust.bundle --gpu-addon $O/x910.gpuaddon 2>&1 | tail -1 | cut -c1-160
sha256sum artifacts/xnu-ufs-root-gpu-$N/kernel.macho | cut -c1-16
MSYS_NO_PATHCONV=1 adb shell 'mkdir -p /tmp/rb; mount -t vfat /dev/block/sda36 /tmp/rb; sha256sum /tmp/rb/EFI/UniXNU/X910/kernel-ufs-root.macho | cut -c1-16; umount /tmp/rb'
[ "$NOBOOT" = noboot ] && { echo "installed, not rebooted"; exit 0; }
adb reboot; sleep 25; S=$(date +%s); timeout 520 adb wait-for-recovery; echo "return rc=$? after $(( $(date +%s)-S+25 )) s $(date +%T)"
MSYS_NO_PATHCONV=1 adb shell 'cat /proc/uptime; sha256sum /dev/block/sda10 | cut -c1-16; dd if=/dev/block/sda10 bs=4096 skip=128 count=1 2>/dev/null | head -c 700 | tr -d "\000"; echo'
python tools/scan_x910_report_file.py "$PWD/artifacts/.tmp/$N.json" | tail -1
python - "$N" <<'EOF'
import json,re,sys
d=json.load(open(f'artifacts/.tmp/{sys.argv[1]}.json',encoding='utf8'))
print('\n'.join(x[:170] for x in d['gpu_rows'] if '%' not in x and x.startswith(('GPUU','GPUF','GPUT','GPUW0','GPUB','GPUX','GPUI','GPUJ'))))
ts=[float(m) for x in d['reports'] if x['round']>=1000 for m in re.findall(r'\[\s*(\d+\.\d+)\]',x['text'])]; print('msg',max(ts) if ts else None)
print([(x['round'],x['uptime']) for x in d['reports'] if x['round']<1000])
EOF
date +%T
