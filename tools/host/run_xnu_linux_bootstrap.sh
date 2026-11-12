#!/usr/bin/env bash
set -euo pipefail
export X910_LINUX_ROOT=/mnt/x910-ipados/artifacts/xnu-linux
project=/mnt/x910-ipados
tree="$X910_LINUX_ROOT/tree"
export PATH="$X910_LINUX_ROOT/host/bin:/home/agcar/.local/bin:$PATH"
cp "$project/tools/xnu-linux/host-clang" "$X910_LINUX_ROOT/host/bin/"
chmod +x "$X910_LINUX_ROOT/host/bin/host-clang"
export CC=xnu-clang CXX=xnu-clang++ HOST_CC=host-clang
export HOST_FLEX=flex HOST_BISON=bison HOST_GM4=m4
export HOST_CODESIGN=true HOST_CODESIGN_ALLOCATE=true
export HOST_OS_VERSION=13.4 HOST_SDKROOT=/
export XCRUN=xcrun LOGCOLORS=n DO_CTFMERGE=0 JOBS=4
export XNU_BOOTSTRAP=1 XNU_BOOT_PROGRESS=0
export XNU_SOURCE_CORECRYPTO14=1 XNU_SOURCE_PTHREAD=1
export XNU_ARM_DT_PLATFORM=1 XNU_ARMCPU=1 XNU_NATIVE_ARCH_TIMER=1
export XNU_CRYPTO_BOOTSTRAP=prelinked XNU_NATIVE_UFS=0 XNU_NATIVE_ADRENO=0
cd "$tree"
python3.12 "$project/tools/patch_xnu_linux.py"
python3.12 scripts/prepare-xnu-source.py
# Linux equivalents of the source staging operations before the actual make.
mkdir -p .cache/fakeroot/usr/local/libexec .cache/fakeroot/usr/local/include
cp -a refer/AvailabilityVersions/availability* .cache/fakeroot/usr/local/libexec/
chmod +x .cache/fakeroot/usr/local/libexec/availability*
cp -a refer/libplatform/include/. .cache/fakeroot/usr/local/include/
cp -a refer/libplatform/private/. .cache/fakeroot/usr/local/include/
export XNU_AVAILABILITY_PL="$tree/.cache/fakeroot/usr/local/libexec/availability.pl"
export KERNEL_SDKROOT="$tree/.cache/fakeroot"
make -C .cache/xnu-work installhdrs SDKROOT=iphoneos ARCH_CONFIGS=ARM64 \
  MACHINE_CONFIGS=BCM2837 KERNEL_CONFIGS=DEVELOPMENT \
  RC_DARWIN_KERNEL_VERSION=23.6.0 RC_ProjectSourceVersion=10063.141.1 \
  MEMORY_SIZE="$(( $(getconf _PHYS_PAGES) * $(getconf PAGE_SIZE) ))" \
  MAKEJOBS=-j4 BUILD_WERROR=0 \
  OBJROOT="$tree/build/xnu/obj" SYMROOT="$tree/build/xnu/sym" DSTROOT="$KERNEL_SDKROOT"
