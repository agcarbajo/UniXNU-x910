#!/bin/zsh
# Builds x910-helper for iPadOS 27: arm64e (an arm64 build never ran as the root launchd job: bl1-bl3), ad hoc signed with the
# entitlements and the identifier org.unixnu.x910.helper. Stage it into x910-payload/app1-user/bin before building an addon.
export DEVELOPER_DIR=/Applications/Xcode_26.6.app/Contents/Developer
cd "$(dirname "$0")" && xcrun -sdk iphoneos clang -arch arm64e -miphoneos-version-min=27.0 -fobjc-arc -Wall -O2 -framework Foundation -framework VideoToolbox -framework CoreMedia -framework CoreVideo -framework IOKit -framework CoreImage -framework ImageIO -framework CoreGraphics -framework Metal -framework QuartzCore -framework OpenGLES -framework IOSurface -framework Security -framework Network -framework CFNetwork -o x910-helper x910-helper.m && codesign -s - -f -i org.unixnu.x910.helper --entitlements entitlements.plist x910-helper && echo helper-built
