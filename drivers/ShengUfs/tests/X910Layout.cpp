// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 window and partition checks (X910Layout.h): every iOS 27 window inside ipadosroot and clear of both iOS 17 regions,
// every overlapping or escaping window refused. Exhaustive at 64 MiB granularity plus the exact edges.
#include <cstdint>
#include <cstdio>
#include <cassert>
#include <initializer_list>
#include "../X910Layout.h"
using namespace x910;

static uint64_t lba (uint64_t offset) { return kPartitionFirstLba + offset / kBlock; }

int main ()
{
  // Measured iOS 17 facts.
  assert (kPartitionBytes == 136901033984ULL);
  const uint64_t root17 = 1 * kMiB + (6077580800ULL + kMiB - 1) / kMiB * kMiB + (3303014400ULL + kMiB - 1) / kMiB * kMiB;
  assert (root17 == kIos17RootEnd);                                         // write_ipados_root.py cursor
  const uint64_t data17 = (kIos17DataFirstLba - kPartitionFirstLba) * kBlock;
  assert (data17 >= kIos17DataStart && data17 + 4194433ULL * kBlock <= kPartitionBytes);
  printf ("17 root [0, %llu MiB), 17 Data at %.3f GiB .. %.3f GiB, partition %.3f GiB\n", (unsigned long long) (root17 / kMiB),
          data17 / double (kGiB), (data17 + 4194433ULL * kBlock) / double (kGiB), kPartitionBytes / double (kGiB));

  // Every 27 window: inside the partition, outside [0, 8948 MiB) and [111 GiB, end), pairwise disjoint.
  struct { const char *name; uint64_t base, bytes; } windows[] = {
    { "root27", kRoot27Base, kRoot27Bytes }, { "data27", kData27Base, kData27Bytes }, { "log27", kLog27Base, kLog27RegionBytes } };
  for (auto &w : windows) {
    assert (!checkRange (w.base, w.bytes));
    assert (w.base >= kIos17RootEnd && w.base + w.bytes <= kIos17DataStart && w.base + w.bytes <= kPartitionBytes);
    printf ("%-7s [%6.3f GiB, %6.3f GiB) ok\n", w.name, w.base / double (kGiB), (w.base + w.bytes) / double (kGiB));
  }
  for (auto &a : windows)
    for (auto &b : windows)
      if (&a != &b) assert (!overlaps (a.base, a.bytes, b.base, b.bytes));

  // Range checks at the edges of both protected regions and of the partition.
  assert (checkRange (0, kBlock));
  assert (checkRange (kIos17RootEnd - kBlock, kBlock));
  assert (!checkRange (kIos17RootEnd, kBlock));
  assert (checkRange (kIos17RootEnd - kBlock, 2 * kBlock));
  assert (!checkRange (kIos17DataStart - kBlock, kBlock));
  assert (checkRange (kIos17DataStart - kBlock, 2 * kBlock));
  assert (checkRange (kIos17DataStart, kBlock));
  assert (checkRange (kPartitionBytes - kBlock, kBlock));
  assert (checkRange (kPartitionBytes, kBlock));
  assert (checkRange (kRoot27Base, UINT64_MAX - kBlock + 1));               // overflow
  assert (checkRange (UINT64_MAX - kBlock + 1, kBlock));
  assert (checkRange (kRoot27Base + 512, kBlock) && checkRange (kRoot27Base, 512) && checkRange (kRoot27Base, 0));

  // Write windows: only inside their own fixed region.
  const uint64_t dataBlocks = 1 + 128 + 4194304;                          // NativeRamBlock windowBlocks (16 GiB)
  assert (!checkWriteLbas (data27FirstLba (), dataBlocks, Region::Data27));
  assert (!checkWriteLbas (data27FirstLba (), data27MaxBlocks (), Region::Data27));
  assert (checkWriteLbas (data27FirstLba (), data27MaxBlocks () + 1, Region::Data27));
  assert (checkWriteLbas (data27FirstLba () - 1, 2, Region::Data27));
  assert (!checkWriteLbas (export27FirstLba (), 65536 + 8192, Region::Log27));
  assert (checkWriteLbas (export27FirstLba (), 65536 + 8193, Region::Log27));
  assert (checkWriteLbas (export27FirstLba (), 1, Region::Data27));
  assert (checkWriteLbas (data27FirstLba (), 1, Region::Log27));
  assert (checkWriteLbas (data27FirstLba (), 1, static_cast<Region> (0)));
  assert (checkWriteLbas (data27FirstLba (), 0, Region::Data27));
  assert (checkWriteLbas (0, 1, Region::Data27) && checkWriteLbas (kPartitionFirstLba - 1, 1, Region::Data27));
  assert (checkWriteLbas (kPartitionLastLba + 1, 1, Region::Data27));
  assert (checkWriteLbas (data27FirstLba (), UINT64_MAX, Region::Data27));
  assert (checkWriteLbas (UINT64_MAX, 1, Region::Data27));
  // The 17 Data store and its log: refused, whatever the region kind.
  for (Region r : { Region::Data27, Region::Log27 }) {
    assert (checkWriteLbas (kIos17DataFirstLba, 4194433, r));
    assert (checkWriteLbas (kPartitionLastLba + 1 - 8192, 8192, r));        // upstream's log place (last 32 MiB)
    assert (checkWriteLbas (kPartitionLastLba + 1 - 262144 - 4194433, 4194433, r));   // upstream's store place (1 GiB reserve)
    assert (checkWriteLbas (kPartitionFirstLba, 1, r));                      // 17 manifest
    assert (checkWriteLbas (root27FirstLba (), 1, r));                       // 27 manifest
  }
  // Exhaustive sweep at 64 MiB: an allowed write lies inside its region and never in a protected or root range.
  unsigned allowed = 0, refused = 0;
  for (uint64_t offset = 0; offset <= kPartitionBytes + kGiB; offset += 64 * kMiB)
    for (uint64_t bytes : { kBlock, 64 * kMiB, kGiB, 17 * kGiB })
      for (Region r : { Region::Data27, Region::Log27 }) {
        const uint64_t first = kPartitionFirstLba + offset / kBlock;
        if (checkWriteLbas (first, bytes / kBlock, r)) { ++refused; continue; }
        ++allowed;
        assert (offset >= regionBase (r) && offset + bytes <= regionBase (r) + regionBytes (r));
        assert (offset >= kIos17RootEnd && offset + bytes <= kIos17DataStart);
        assert (!overlaps (offset, bytes, kRoot27Base, kRoot27Bytes));
      }
  assert (allowed && refused);

  // Partition identity.
  uint8_t type[16];
  for (unsigned i = 0; i < 16; ++i) type[i] = kPartitionType[i];
  assert (!checkPartition (kPartitionFirstLba, kPartitionLastLba, type));
  assert (checkPartition (kPartitionFirstLba + 1, kPartitionLastLba, type));
  assert (checkPartition (kPartitionFirstLba, kPartitionLastLba - 1, type));
  type[15] ^= 1;
  assert (checkPartition (kPartitionFirstLba, kPartitionLastLba, type));
  (void) lba;
  printf ("PASS: X910 layout: windows inside ipadosroot and clear of the 17 root/Data, %u allowed and %u refused sweep cases\n",
          allowed, refused);
}
