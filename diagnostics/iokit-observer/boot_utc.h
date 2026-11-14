/* Real host UTC at boot handoff, used only while the platform RTC is absent.
 * No validation changes; native time setters and valid calendar values win.
 */
#include <pexpert/device_tree.h>
#include <string.h>
static uint32_t x910_utc_seed_used;
static bool x910_boot_utc_read(clock_sec_t *secs, clock_usec_t *microsecs) {
    DTEntry entry;
    const void *property = NULL;
    unsigned int length = 0;
    if (SecureDTLookupEntry(NULL, "/chosen", &entry) != kSuccess ||
        SecureDTGetProperty(entry, "unixnu-utc-seconds", &property, &length) != kSuccess ||
        !property || length != sizeof(uint64_t)) { return false; }
    uint64_t seed = 0;
    memcpy(&seed, property, sizeof(seed));
    if (seed < UINT64_C(1577836800) || seed > UINT64_C(4102444799)) { return false; }
    clock_sec_t uptime = 0;
    clock_usec_t usecs = 0;
    clock_get_system_microtime(&uptime, &usecs);
    if (uptime > UINT64_C(604800) || usecs >= 1000000 || seed + uptime > UINT64_C(4102444799)) { return false; }
    *secs = (clock_sec_t)(seed + uptime);
    *microsecs = usecs;
    return true;
}
static void x910_boot_utc_early(bool calendar_initialized, clock_sec_t *secs, clock_usec_t *microsecs) {
    if (!calendar_initialized && *secs < UINT64_C(1577836800)) {
        (void)x910_boot_utc_read(secs, microsecs);
    }
}
static void x910_boot_utc_fallback(clock_sec_t *secs, clock_usec_t *microsecs) {
    if (*secs != 0 || x910_utc_seed_used) { return; }
    clock_sec_t seed;
    clock_usec_t usecs;
    if (!x910_boot_utc_read(&seed, &usecs)) { return; }
    if (!__sync_bool_compare_and_swap(&x910_utc_seed_used, 0, 1)) { return; }
    *secs = seed;
    *microsecs = usecs;
}
