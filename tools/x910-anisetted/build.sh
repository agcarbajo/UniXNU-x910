#!/bin/sh
# Build arm64e x910-anisetted (loopback 127.0.0.1:6969 ADI/Anisette daemon).
# Requires external clean-room builds of apple-auth (MIT) and MbedTLS:
#   APPLE_AUTH_DIR=/path/to/apple-auth
#   MBEDTLS_DIR=/path/to/mbedtls
#   APPLE_AUTH_LIB=/path/to/libapple_auth_ios.a
#   MBEDTLS_LIB_DIR=/path/to/mbedtls-ios-libs
set -eu

DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$DIR"

: "${APPLE_AUTH_DIR:?Set APPLE_AUTH_DIR to your apple-auth checkout}"
: "${APPLE_AUTH_LIB:?Set APPLE_AUTH_LIB to libapple_auth_ios.a}"
: "${MBEDTLS_DIR:?Set MBEDTLS_DIR to your mbedtls checkout}"
: "${MBEDTLS_LIB_DIR:?Set MBEDTLS_LIB_DIR to directory containing libmbed*.a}"

if [ -n "${DEVELOPER_DIR:-}" ]; then
    export DEVELOPER_DIR
fi
SDK=$(xcrun --sdk iphoneos --show-sdk-path)
OUT="${1:-$DIR/x910-anisetted}"

xcrun --sdk iphoneos clang++ \
    -arch arm64e \
    -isysroot "$SDK" \
    -miphoneos-version-min=18.0 \
    -std=gnu++20 -O2 -Wall -Wextra -fobjc-arc \
    -I"$APPLE_AUTH_DIR/include" \
    -I"${APPLE_AUTH_GEN_INCLUDE:-$APPLE_AUTH_DIR/include}" \
    -I"$MBEDTLS_DIR/include" \
    x910-anisetted.mm \
    "$APPLE_AUTH_LIB" \
    "$MBEDTLS_LIB_DIR/libmbedtls.a" \
    "$MBEDTLS_LIB_DIR/libmbedx509.a" \
    "$MBEDTLS_LIB_DIR/libmbedcrypto.a" \
    -framework Foundation -framework Security -lz \
    -o "$OUT"

codesign --force --sign - --identifier org.unixnu.x910.anisetted \
    --entitlements "$DIR/entitlements.plist" "$OUT"
echo "built and signed: $OUT"
