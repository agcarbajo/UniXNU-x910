#!/usr/bin/env bash
set -euo pipefail
repo=/home/agcar/unixnu-gts9u-20261022
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
test -f "$repo/x910-ufs-overlay.json"
mkdir -p "$here/artifacts/build"
cd "$repo"
export PATH="$repo/.venv/bin:$PATH"
export CLANGPDB_AARCH64_PREFIX=aarch64-linux-gnu-
export PYTHONHASHSEED=0
export SOURCE_DATE_EPOCH=1792627200
python3 build_uefi.py -d gts9u -r DEBUG > "$here/artifacts/build/build.log" 2>&1
cp Build/gts9uPkg/DEBUG_CLANGPDB/FV/SILICIUM_UEFI.fd "$here/artifacts/build/"
cp BootShim/BootShim.bin "$here/artifacts/build/"
cp Build/gts9uPkg/DEBUG_CLANGPDB/AARCH64/{MassStorage,X910MassStorageReadOnly,X910UfsBoot,UniXNU,DarwinBoot,PartitionDxe,X910NativeClockProbe,BdsDxe,BootManagerMenuApp}.efi "$here/artifacts/build/"
cp Binaries/dm2q/QcomPkg/Drivers/ClockDxe/ClockDxe.patched.efi "$here/artifacts/build/ClockDxe.efi"
tail -20 "$here/artifacts/build/build.log"
