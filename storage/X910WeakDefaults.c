// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910: absence defaults for the weak imports of BootDiagExport.c, BootLatencyTrace.c and BootUiTraceProbe.c that sheng's 27 kernel
// defines in components (Adreno, GOP/legacy display, touch) or board patches (latency, exit and unnest traces) the X910 storage
// kernel does not build. A static kernel link cannot leave a weak import undefined. Same convention as the generated
// BootLogDefaults.c: weak hidden definitions, data zero, functions report absence; a real definition elsewhere wins. Nothing calls
// the functions without the sheng-diag/sheng-gpu-trace boot arguments, which the X910 entries do not pass.
#include <stdint.h>
struct bo_trace;
#define X910_WEAK __attribute__((weak, visibility("hidden")))
X910_WEAK void (*native_adreno_bo_hook)(const struct bo_trace *);
X910_WEAK volatile uint64_t (*native_adreno_tl)[8];
X910_WEAK volatile uint32_t native_adreno_tl_cap;
X910_WEAK volatile uint64_t native_gop_virtual;
X910_WEAK volatile uint64_t native_gop_wait_ring[64][3];
X910_WEAK volatile uint32_t native_gop_wait_ring_count;
X910_WEAK uint64_t native_gpu_role_thread(uint32_t a, uint32_t b) { (void)a; (void)b; return 0; }
X910_WEAK uint32_t native_gpu_trace_snapshot(void *a, uint32_t b) { (void)a; (void)b; return 0; }
X910_WEAK void native_legacy_direct_snapshot(void) {}
X910_WEAK volatile uint64_t (*native_legacy_ring)[2];
X910_WEAK volatile uint32_t native_legacy_ring_cap;
X910_WEAK volatile uint32_t native_legacy_ring_count;
X910_WEAK volatile uint64_t native_legacy_snap[64][2];
X910_WEAK volatile uint32_t native_legacy_snap_count;
X910_WEAK volatile uint32_t native_touch_report_count;
X910_WEAK volatile uint64_t *native_touch_report_ring;
X910_WEAK void (*sheng_unnest_hook)(uint64_t, uint64_t);
X910_WEAK void (*sheng_user_exit_hook)(int, int, uint32_t, uint64_t, const char *, const char *);
X910_WEAK void (*sheng_user_fault_hook)(int, const int64_t *, unsigned);
