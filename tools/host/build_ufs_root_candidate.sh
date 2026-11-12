#!/usr/bin/env bash
# Build a NativeUfs (ipadosroot) candidate from a downloaded CI artifact, in WSL:
#   tools/build_ufs_root_candidate.sh <ci artifact dir> <ci run id> <output dir>
# Panic screen, Apple prelink (APFS/AMFI/PMGR/Sandbox), storage-binding recheck, UFS root ADT with the
# static+system trust cache, then the owner key and signed manifests written into the policy carrier.
set -euo pipefail
artifact=$1 run=$2 out=$3
# X910_ROOT / X910_PY / X910_TMPDIR override the WSL defaults (used from macOS); unset, behaviour is unchanged.
root=${X910_ROOT:-/mnt/x910-ipados}
py=${X910_PY:-/home/agcar/.local/bin/python3.12}
cd "$root"
# WSL's own disk is full: keep compiler/tool temporaries on the Windows volume.
export TMPDIR=${X910_TMPDIR:-$root/artifacts/.tmp}
mkdir -p "$TMPDIR"
source=${out}-source
"$py" tools/prepare_source_xnu_test.py --prelinked-crypto --artifact "$artifact" --ci-run "$run" --mode console --output "$source" >/dev/null
display_args=()
if [ "${X910_DISPLAY:-0}" = 1 ]; then display_args+=(--display); fi
# X910_GPU=1: also prelink the original IOGPUFamily/IOSurface, the parent of the staged NativeAdreno accelerator (Metal stage).
if [ "${X910_GPU:-0}" = 1 ]; then display_args+=(--gpu); fi
# X910_HID=1: also prelink the original IOHIDFamily/IOHIDEventDriver, the parents of the touch digitizer.
if [ "${X910_HID:-0}" = 1 ]; then display_args+=(--hid); fi
"$py" tools/prepare_apfs_trustcache_candidate.py --native "$source/kernel.macho" --out "$out" --pmgr --native-pan --native-aes --sandbox "${display_args[@]}" >/dev/null
rm -f "$out/restore-apfs.img"
"$py" tools/audit_x910_storage_bindings.py --candidate "$out" --imports "$artifact/native-ufs-objects/x910-native-ufs-imports.json" \
  --out "$out/storage-bindings-recheck.json" >/dev/null
"$py" - "$out/storage-bindings-recheck.json" <<'PY'
import json, sys
a = json.load(open(sys.argv[1]))['bindings']
b = json.load(open('artifacts/xnu-macos/ufs-phase1/x910-storage-bindings.json'))['bindings']
if a != b:
    raise SystemExit('Storage bindings differ in this candidate')
print('storage bindings identical')
PY
"$py" tools/prepare_ufs_root_adt.py "$out" ${ADT_ARGS:-} >/dev/null
cp "$out/kernel.macho" "$out/kernel.unfilled.macho"
# X910_ZAP=1: the tablet's own Adreno zap shader into the GPU stage's empty carrier (kernels from C34 on).
if [ "${X910_ZAP:-0}" = 1 ]; then python3 tools/fill_x910_zap_carrier.py "$out/kernel.macho"; fi
python3 tools/fill_x910_policy_carrier.py "$out/kernel.macho"
