/* One-shot fallback for an absent platform RTC. Seed is real host UTC handed
 * over immediately before a controlled boot. Native time setters stay intact.
 */
#include <pexpert/device_tree.h>
#include <string.h>
static uint32_t x910_utc_seed_used;
static void x910_boot_utc_fallback(clock_sec_t *secs, clock_usec_t *microsecs) {
    if (*secs != 0 || x910_utc_seed_used) { return; }
    DTEntry entry;
    const void *property = NULL;
    unsigned int length = 0;
    if (SecureDTLookupEntry(NULL, "/chosen", &entry) != kSuccess ||
        SecureDTGetProperty(entry, "unixnu-utc-seconds", &property, &length) != kSuccess ||
        !property || length != sizeof(uint64_t)) { return; }
    uint64_t seed = 0;
    memcpy(&seed, property, sizeof(seed));
    if (seed < UINT64_C(1577836800) || seed > UINT64_C(4102444799)) { return; }
    if (!__sync_bool_compare_and_swap(&x910_utc_seed_used, 0, 1)) { return; }
    *secs = (clock_sec_t)seed;
    *microsecs = 0;
}
