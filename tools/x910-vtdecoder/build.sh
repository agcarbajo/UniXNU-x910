#!/bin/zsh
# Builds H8.videodecoder (the VideoToolbox plug-in over the Iris decode service) for iPadOS 27: an arm64e Mach-O bundle, ad hoc signed
# with an identifier (the owner trust cache lists it by cdhash, as the helper). The plug-in SPI comes from the shared cache at run time.
export DEVELOPER_DIR=/Applications/Xcode_26.6.app/Contents/Developer
cd "$(dirname "$0")" && xcrun -sdk iphoneos clang -arch arm64e -miphoneos-version-min=27.0 -bundle -Wall -Wextra -O2 -fvisibility=hidden \
  -framework CoreFoundation -framework CoreMedia -framework CoreVideo -framework IOKit -framework VideoToolbox -Wl,-undefined,dynamic_lookup \
  -o H8.videodecoder H8Decoder.c && codesign -f -s - -i org.unixnu.x910.h8decoder H8.videodecoder && ls -la H8.videodecoder && nm -gU H8.videodecoder | head
