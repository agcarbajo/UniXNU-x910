# x910-touch-lessons

> What made GT9916 touch work on iPadOS X910 (C42), non-obvious causes and shell/WSL pitfalls for later kernel work

Touch works in iPadOS since C42 (31 Oct 2026), menu entry 8 (1h). Non-obvious causes found on hardware:
- `kIOMemoryIncoherentIOFlush` does not reach DMA rings in high RAM: use `dc civac` by VA, as sheng does.
- Two SMMU streams need bypass groups: GPI 0xb6 and QUP wrapper DMA 0xa3. An unmatched stream resets the device (USFCFG).
- Event status 4 reads as `TX_SBE` (own reading of geni-se.h).

Owner approved only sheng's AWAttentionAwareness text fixup (in-memory, after signature validation); other sheng fixups stay unapproved.

**Why:** these took C30-C39 to find; related state in [x910-boot-progress](x910-boot-progress.md).
**How to apply:** the WSL bind `/mnt/x910-ipados` can vanish between `wsl.exe` calls, so bind and work in one call. Scripts editing `ci/X910LegacyDisplayProbe.cpp` must handle CRLF. `x910-ui-exit=1` panics on purpose when SpringBoard exits. `update_ufs_root.py` records inherit stale CI and readback fields.
