# x910-helper-arm64e

> x910-helper (root launchd test driver) must be built arm64e with identifier org.unixnu.x910.helper; an arm64 build silently never runs

The X910 iPadOS 27 test helper (`tools/x910-helper/x910-helper.m`, launchd job org.unixnu.x910.helper as root, in the owner addon) only runs when built **arm64e** (`-arch arm64e -miphoneos-version-min=27.0`) and ad hoc signed with `-i org.unixnu.x910.helper` + entitlements.plist. On 2026-11-06 three rounds (bl1-bl3) produced no helper report at all because the rebuilt binary was arm64; nothing in msgbuf said so. `tools/x910-helper/build.sh` does it right and stages into x910-payload/app1-user/bin. Addon files are zlib-compressed (NGPUADD2): grep on the addon finds nothing; extract with the scratch addon_extract.py logic (struct <IIQQ per entry).

**Why:** the original binary from the earlier session was arm64e; the difference was invisible until extracted from the old addon.

**How to apply:** always use build.sh; verify `file` says arm64e and the report pages appear in the Data store after a round. Related: [x910-ipados27-lessons](x910-ipados27-lessons.md).
