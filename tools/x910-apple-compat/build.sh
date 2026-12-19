#!/bin/sh
# Build arm64e libx910-apple-compat.dylib for SM-X910 iPadOS 27.0.1 (24A446).
set -eu

DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$DIR"

if [ -n "${DEVELOPER_DIR:-}" ]; then
    export DEVELOPER_DIR
fi
SDK=$(xcrun --sdk iphoneos --show-sdk-path)
OUT="${1:-$DIR/libx910-apple-compat.dylib}"

xcrun --sdk iphoneos clang++ \
    -arch arm64e \
    -isysroot "$SDK" \
    -miphoneos-version-min=18.0 \
    -std=gnu++17 -O2 -Wall -Wextra -fobjc-arc -dynamiclib \
    -Wl,-not_for_dyld_shared_cache \
    -install_name /System/Library/Extensions/libx910-apple-compat.dylib \
    -framework Foundation -framework Security -framework UIKit -lz \
    x910_apple_compat.mm x910_compat_auth.mm x910_compat_store.mm \
    -o "$OUT"

codesign --force --sign - --identifier org.unixnu.x910.applecompat "$OUT"
echo "built and signed: $OUT"
