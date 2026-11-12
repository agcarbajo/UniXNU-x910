#!/usr/bin/env bash
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
repo=/home/agcar/unixnu-gts9u-20261022
mkdir -p "$repo/DarwinBootPortable" "$here/artifacts/handoff-probe/portable-loader"
cp "$here/firmware/HandoffProbe/DarwinBootPortable.dsc" "$repo/DarwinBootPortable/"
cd "$repo"
export WORKSPACE="$repo"
export PACKAGES_PATH="$repo:$repo/Mu_Basecore:$repo/External/UniXNU"
export EDK_TOOLS_PATH="$repo/Mu_Basecore/BaseTools"
export PATH="$repo/.venv/bin:$EDK_TOOLS_PATH/Bin/Mu-Basetools_extdep/Linux-x86:$EDK_TOOLS_PATH/BinWrappers/PosixLike:$PATH"
export CLANGPDB_AARCH64_PREFIX=aarch64-linux-gnu-
export SOURCE_DATE_EPOCH=1792627200
build -p DarwinBootPortable/DarwinBootPortable.dsc -a AARCH64 -t CLANGPDB -b DEBUG -n 4 > "$here/artifacts/handoff-probe/portable-loader/build.log" 2>&1
cp Build/DarwinBootPortable/DEBUG_CLANGPDB/AARCH64/DarwinBoot.efi "$here/artifacts/handoff-probe/portable-loader/"
