// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 fork: a seed above 2 GiB, moved from SeedDisk into the RAM page table (X910BigRam.h), reads exactly as the seed and takes writes.
// Usage: x910-big-ram [packed seed .dbr]  (without an argument a synthetic 3 GiB seed is used)
#include "../X910BigRam.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <vector>

struct Ops {
  std::vector<uint8_t> buffer;
  uint8_t *allocate() { return static_cast<uint8_t *>(calloc(1, 4096)); }
  uint64_t read(uint64_t at, void *p, uint64_t n) { memcpy(p, buffer.data() + at, n); return n; }
  uint64_t copy(uint64_t at, const void *p, uint64_t n) { memcpy(buffer.data() + at, p, n); return n; }
};
static void put32(std::vector<uint8_t> &b, size_t at, uint32_t v) { memcpy(b.data() + at, &v, 4); }
static void put64(std::vector<uint8_t> &b, size_t at, uint64_t v) { memcpy(b.data() + at, &v, 8); }

int main(int argc, char **argv) {
  std::vector<uint8_t> packed;
  if (argc > 1) {
    FILE *f = fopen(argv[1], "rb");
    assert(f);
    fseek(f, 0, SEEK_END);
    packed.resize(static_cast<size_t>(ftell(f)));
    fseek(f, 0, SEEK_SET);
    assert(fread(packed.data(), 1, packed.size(), f) == packed.size());
    fclose(f);
  } else {
    const uint64_t size = 3ULL << 30;
    packed.assign(32 + 2 * 16 + 3 * 4096, 0);
    memcpy(packed.data(), "DBRDISK1", 8); put32(packed, 8, 1); put32(packed, 12, 4096); put64(packed, 16, size); put64(packed, 24, 2);
    put64(packed, 32, 4096 * 5); put64(packed, 40, 4096 * 2); put64(packed, 48, size - 4096); put64(packed, 56, 4096);
    packed[64 + 3] = 0x11; packed[64 + 4096 + 9] = 0x22; packed[64 + 8192 + 4095] = 0x33;
  }
  uint64_t logical = 0, nonzero = 0;
  assert(ramPackedLayout(packed.data(), packed.size(), &logical) && logical > 0x80000000ULL);
  assert(seedCountNonzero(packed.data(), packed.size(), &nonzero));
  SeedDisk big;
  big.bytes = logical; big.capacity = nonzero;
  big.index = static_cast<uint64_t *>(calloc(nonzero ? nonzero : 1, 8));
  big.page = static_cast<uint8_t **>(calloc(nonzero ? nonzero : 1, sizeof(uint8_t *)));
  Ops ops;
  assert(seedImportSparse(big, packed.data(), packed.size(), ops) && big.count == nonzero);
  uint8_t **table = static_cast<uint8_t **>(calloc(logical / 4096, sizeof(uint8_t *)));
  assert(x910BigToSparse(big, table, logical));
  // A repeated index or a disk above the RAM limit is refused.
  if (big.count) {
    uint8_t **again = static_cast<uint8_t **>(calloc(logical / 4096, sizeof(uint8_t *)));
    again[big.index[0]] = big.page[0];
    assert(!x910BigToSparse(big, again, logical));
    free(again);
  }
  SeedDisk huge; huge.bytes = kX910BigRamMaxBytes + 4096;
  assert(!x910BigToSparse(huge, table, huge.bytes));
  RamSparseDisk disk = {table, logical, big.resident};
  // Every page reads as the seed: nonzero pages as SeedDisk::find, all others zero.
  uint64_t seen = 0;
  for (uint64_t i = 0; i < logical / 4096; ++i) {
    const uint8_t *want = big.find(i), *got = disk.find(i);
    assert((want == nullptr) == (got == nullptr));
    if (got) { assert(!memcmp(want, got, 4096)); ++seen; }
  }
  assert(seen == nonzero);
  // Writes land in RAM: across a seed page, into a zero page, and at the last byte of the disk.
  const uint64_t spots[3] = {big.count ? big.index[0] * 4096 + 100 : 0, 4096 * 3 + 7, logical - 512};
  for (uint64_t at : spots) {
    ops.buffer.assign(512, 0);
    for (size_t j = 0; j < 512; ++j) ops.buffer[j] = static_cast<uint8_t>(at + j);
    bool oom = false;
    assert(ramSparseIO(disk, true, at, 512, ops, oom) == 512 && !oom);
    std::vector<uint8_t> written = ops.buffer;
    ops.buffer.assign(512, 0xee);
    assert(ramSparseIO(disk, false, at, 512, ops, oom) == 512 && ops.buffer == written);
  }
  printf("x910-big-ram: PASS logical=%llu nonzero=%llu resident=%llu table=%llu bytes\n", (unsigned long long)logical,
         (unsigned long long)nonzero, (unsigned long long)disk.resident, (unsigned long long)(logical / 4096 * sizeof(uint8_t *)));
  return 0;
}
