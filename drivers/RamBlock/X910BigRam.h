// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 fork: run a seed above 2 GiB from RAM when no read-write store is open this boot.
//
// Upstream serves a disk above 2 GiB (SeedDisk.h) only through the read-write persistent store (DirectDisk.h); without it its writes
// wait (kIOReturnNotReady). The X910 proves the store read-only first (sheng-data-persist=1), so Data must be writable in RAM: the seed's
// nonzero pages, already imported into the SeedDisk arrays and already hashed by seedIdentity, move into a RamSparseDisk page table
// (one pointer per 4 KiB page) and the sparse path (SparseDisk.h ramSparseIO) serves every later read and write from RAM.
#pragma once
#include <stdint.h>
#include "SparseDisk.h"
#include "SeedDisk.h"

// The largest logical disk the RAM path takes: the page table costs 8 bytes per 4 KiB page (64 MiB at 32 GiB).
static constexpr uint64_t kX910BigRamMaxBytes = 32ULL << 30;

// Fills `table` (logical / 4096 zeroed pointers, the caller's allocation) from `big`. On success the page pointers are owned by `table`;
// `big`'s two arrays stay the caller's to free. Fails, leaving `table` to be freed, on an index outside the disk or a repeated index.
static bool x910BigToSparse(const SeedDisk &big, uint8_t **table, uint64_t logical)
{
  if (!table || !logical || (logical & 4095) || logical > kX910BigRamMaxBytes || big.bytes != logical) return false;
  for (uint64_t k = 0; k < big.count; ++k) {
    if (big.index[k] >= logical / 4096 || table[big.index[k]]) return false;
    table[big.index[k]] = big.page[k];
  }
  return true;
}
