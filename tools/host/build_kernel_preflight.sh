#!/usr/bin/env bash
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
repo=/home/agcar/unixnu-gts9u-20261022
mkdir -p "$repo/X910KernelPreflight" "$here/artifacts/kernel-preflight"
cp "$here/firmware/KernelPreflight/"* "$repo/X910KernelPreflight/"
cd "$repo"
export WORKSPACE="$repo"
export PACKAGES_PATH="$repo:$repo/Mu_Basecore"
export EDK_TOOLS_PATH="$repo/Mu_Basecore/BaseTools"
export PATH="$repo/.venv/bin:$EDK_TOOLS_PATH/Bin/Mu-Basetools_extdep/Linux-x86:$EDK_TOOLS_PATH/BinWrappers/PosixLike:$PATH"
export CLANGPDB_AARCH64_PREFIX=aarch64-linux-gnu-
export SOURCE_DATE_EPOCH=1792627200
build -p X910KernelPreflight/KernelPreflight.dsc -a AARCH64 -t CLANGPDB -b DEBUG -n 4 > "$here/artifacts/kernel-preflight/build.log" 2>&1
cp Build/X910KernelPreflight/DEBUG_CLANGPDB/AARCH64/X910KernelPreflight.efi "$here/artifacts/kernel-preflight/"
tail -12 "$here/artifacts/kernel-preflight/build.log"
