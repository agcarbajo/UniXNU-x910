/* Own-port diagnostics only. No payloads, entitlements or policy changes.
 * Append-only slots: one writer each, release/acquire publication, no reuse.
 * Explicitly diagnostic build; include only in an isolated IOUserClient.cpp.
 */
#include <sys/sysctl.h>
#include <mach/mach_time.h>
#include <kern/thread.h>
#include <kern/backtrace.h>
#include <ptrauth.h>
#define X910_IO_CAPACITY 2048

struct X910IOEvent {
    uint64_t time, tid;
    uint32_t pid, operation, phase, argument, transport, result, valid;
    uint32_t ready;
};
static X910IOEvent *x910_io_events;
static uint32_t x910_io_allocation_failed;
static uint32_t x910_io_count;
static uint32_t x910_io_full;
static uint32_t x910_io_init_succeeded;
static uint64_t x910_mescal_probe_thread;
static uint32_t x910_mescal_probe_count;
static uint32_t x910_mescal_send_count;
static uint32_t x910_mescal_daemon_failures;
static uint32_t x910_mescal_probe_pid, x910_mescal_delivery_count;
static uint32_t x910_mescal_vmm_count;
static void x910_io_record(uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);

extern "C" bool x910_mescal_trace_active(void);
extern "C" void x910_mescal_trace_receiver(int receiver);
extern "C" bool x910_mescal_delivery_window(void);
extern "C" uint32_t x910_mescal_delivery_class(uint32_t sender);
extern "C" void x910_mescal_delivery_result(uint32_t category, uint32_t status, uint32_t envelope);
bool x910_mescal_delivery_window(void) {
    return __atomic_load_n(&x910_mescal_probe_thread, __ATOMIC_ACQUIRE) != 0;
}
uint32_t x910_mescal_delivery_class(uint32_t sender) {
    if (!x910_mescal_delivery_window() || !sender) { return 0; }
    if (sender == __atomic_load_n(&x910_mescal_probe_pid, __ATOMIC_RELAXED)) {
        char name[17] = {};
        proc_selfname(name, sizeof(name));
        return !strcmp(name, "fairplayd.A2") ? 1 : 0;
    }
    if (!x910_mescal_trace_active()) { return 0; }
    auto proc = proc_find((int)sender);
    const bool named = proc && !strcmp(proc_best_name(proc), "fairplayd.A2");
    if (proc) { proc_rele(proc); }
    return named ? 2 : 0;
}
void x910_mescal_delivery_result(uint32_t category, uint32_t status, uint32_t envelope) {
    if (category && __atomic_fetch_add(&x910_mescal_delivery_count, 1, __ATOMIC_RELAXED) < 48) {
        x910_io_record((uint32_t)proc_selfpid(), 27, 9, category, status, envelope, 1);
    }
}
extern "C" void x910_mescal_vmm_result(int value, int status);
void x910_mescal_vmm_result(int value, int status) {
    if (!x910_mescal_delivery_window()) { return; }
    char name[17] = {};
    proc_selfname(name, sizeof(name));
    const uint32_t role = x910_mescal_trace_active() ? 1 :
        !strcmp(name, "fairplayd.A2") ? 2 :
        !strcmp(name, "mobilegestaltd") ? 3 : 0;
    if (role && __atomic_fetch_add(&x910_mescal_vmm_count, 1, __ATOMIC_RELAXED) < 24) {
        x910_io_record((uint32_t)proc_selfpid(), 28, 9, role, (uint32_t)status, value != 0, status == 0);
    }
}
bool x910_mescal_trace_active(void) {
    const uint64_t target = __atomic_load_n(&x910_mescal_probe_thread, __ATOMIC_ACQUIRE);
    return target && thread_tid(current_thread()) == target;
}
void x910_mescal_trace_receiver(int receiver) {
    if (!x910_mescal_trace_active() ||
        __atomic_fetch_add(&x910_mescal_send_count, 1, __ATOMIC_RELAXED) >= 48) { return; }
    auto proc = receiver > 0 ? proc_find(receiver) : nullptr;
    const char *name = proc ? proc_best_name(proc) : "";
    const uint32_t category = !strcmp(name, "fairplayd.A2") ? 1 :
        !strcmp(name, "fairplaydeviceidentityd") ? 2 : receiver == 1 ? 3 :
        !strcmp(name, "securityd") ? 4 : !strcmp(name, "mobilegestaltd") ? 5 :
        !strcmp(name, "adid") ? 6 : receiver <= 0 ? 7 : 0;
    if (proc) { proc_rele(proc); }
    x910_io_record((uint32_t)proc_selfpid(), 25, 0, category, 0, 0, 1);
}

static void
x910_io_record(uint32_t pid, uint32_t operation, uint32_t phase,
    uint32_t argument, uint32_t transport, uint32_t result, uint32_t valid)
{
    X910IOEvent *events = __atomic_load_n(&x910_io_events, __ATOMIC_ACQUIRE);
    if (!events) {
        auto *fresh = (X910IOEvent *)IOMallocZero(X910_IO_CAPACITY * sizeof(X910IOEvent));
        if (!fresh) {
            __atomic_store_n(&x910_io_allocation_failed, 1, __ATOMIC_RELAXED);
            return;
        }
        X910IOEvent *expected = nullptr;
        if (!__atomic_compare_exchange_n(&x910_io_events, &expected, fresh,
                false, __ATOMIC_RELEASE, __ATOMIC_ACQUIRE)) {
            IOFree(fresh, X910_IO_CAPACITY * sizeof(X910IOEvent));
            events = expected;
        } else { events = fresh; }
    }
    uint32_t slot = __atomic_load_n(&x910_io_count, __ATOMIC_RELAXED);
    do {
        if (slot >= X910_IO_CAPACITY) {
            __atomic_store_n(&x910_io_full, 1, __ATOMIC_RELAXED);
            return;
        }
    } while (!__atomic_compare_exchange_n(&x910_io_count, &slot, slot + 1,
        false, __ATOMIC_ACQ_REL, __ATOMIC_RELAXED));
    X910IOEvent *e = &events[slot];
    e->time = mach_absolute_time();
    e->tid = thread_tid(current_thread());
    e->pid = pid; e->operation = operation; e->phase = phase;
    e->argument = argument; e->transport = transport;
    e->result = result; e->valid = valid;
    __atomic_store_n(&e->ready, 1, __ATOMIC_RELEASE);
}

extern "C" uintptr_t vm_kernel_slide;
struct X910BootEvent { uint64_t time; uint32_t kind, phase, caller, value, ready; };
static X910BootEvent x910_boot_events[16];
static uint32_t x910_boot_count, x910_boot_kind_count[3], x910_boot_fullmask;
static bool x910_boot_offset(uintptr_t caller, uint32_t *offset) {
    caller = (uintptr_t)ptrauth_strip((void *)caller, ptrauth_key_return_address);
    // Validated against the actual emitted FairPlay __text before each boot.
    uintptr_t base = UINT64_C(0xfffffff007004000) + vm_kernel_slide + UINT64_C(0x2c5d670);
    if (caller < base || caller - base >= UINT64_C(0x238d3c)) { return false; }
    *offset = (uint32_t)(caller - base); return true;
}
extern "C" int x910_boot_caller(uintptr_t caller);
extern "C" int x910_boot_caller(uintptr_t caller) { uint32_t off; return x910_boot_offset(caller, &off); }
static void x910_boot_record(uintptr_t caller, uint32_t kind, uint32_t phase, uint32_t value) {
    if (kind < 1 || kind > 2) { return; }
    uint32_t off, count = __atomic_load_n(&x910_boot_kind_count[kind], __ATOMIC_RELAXED);
    if (!x910_boot_offset(caller, &off)) { return; }
    do {
        if (count >= 8) { __atomic_fetch_or(&x910_boot_fullmask, 1U << kind, __ATOMIC_RELAXED); return; }
    } while (!__atomic_compare_exchange_n(&x910_boot_kind_count[kind], &count, count + 1,
        false, __ATOMIC_ACQ_REL, __ATOMIC_RELAXED));
    uint32_t slot = __atomic_fetch_add(&x910_boot_count, 1, __ATOMIC_ACQ_REL);
    if (slot >= 16) { return; }
    X910BootEvent *e = &x910_boot_events[slot];
    e->time = mach_absolute_time(); e->kind = kind; e->phase = phase; e->caller = off; e->value = value;
    __atomic_store_n(&e->ready, 1, __ATOMIC_RELEASE);
}
static void x910_internal_event(uint32_t, uint32_t, uint32_t);
extern "C" void x910_boot_io_event(uintptr_t caller, uint32_t phase, uint32_t present);
extern "C" void x910_boot_io_event(uintptr_t caller, uint32_t phase, uint32_t present) {
    uint32_t off;
    if (x910_boot_offset(caller, &off) && phase == 9) { x910_internal_event(19, 1, present != 0); }
    x910_boot_record(caller, 1, phase, present != 0);
}
extern "C" void x910_boot_clock(uintptr_t caller, uint64_t seconds);
extern "C" void x910_boot_clock(uintptr_t caller, uint64_t seconds) {
    x910_boot_record(caller, 2, seconds <= UINT32_MAX ? 9 : 0, seconds <= UINT32_MAX ? (uint32_t)seconds : 0);
}

extern "C" int x910_software_aes_metadata(char *, size_t) __attribute__((weak_import));

static int
x910_io_read SYSCTL_HANDLER_ARGS
{
    if (req->newptr) { return EPERM; }
    const uint32_t count = __atomic_load_n(&x910_io_count, __ATOMIC_ACQUIRE);
    const X910IOEvent *events = __atomic_load_n(&x910_io_events, __ATOMIC_ACQUIRE);
    char line[512];
    int n = snprintf(line, sizeof(line), "v1 count=%u full=%u allocation_failed=%u\n", count,
        __atomic_load_n(&x910_io_full, __ATOMIC_RELAXED),
        __atomic_load_n(&x910_io_allocation_failed, __ATOMIC_RELAXED));
    int error = SYSCTL_OUT(req, line, n);
    for (uint32_t i = 0; !error && i < count; ++i) {
        const X910IOEvent *e = &events[i];
        if (!__atomic_load_n(&e->ready, __ATOMIC_ACQUIRE)) {
            n = snprintf(line, sizeof(line), "seq=%u pending=1\n", i);
        } else {
            n = snprintf(line, sizeof(line),
                "seq=%u tick=%llu pid=%u op=%u phase=%u arg=%u kr=0x%x result=0x%x valid=%u tid=%llu\n",
                i, (unsigned long long)e->time, e->pid, e->operation,
                e->phase, e->argument, e->transport, e->result, e->valid, (unsigned long long)e->tid);
        }
        error = SYSCTL_OUT(req, line, n);
    }
    if (!error) {
        uint32_t boot_count = __atomic_load_n(&x910_boot_count, __ATOMIC_ACQUIRE);
        n = snprintf(line, sizeof(line), "boot_v1 count=%u fullmask=%u\n", boot_count,
            __atomic_load_n(&x910_boot_fullmask, __ATOMIC_RELAXED));
        error = SYSCTL_OUT(req, line, n);
        for (uint32_t i = 0; !error && i < boot_count && i < 16; ++i) {
            const X910BootEvent *e = &x910_boot_events[i];
            if (!__atomic_load_n(&e->ready, __ATOMIC_ACQUIRE)) { n = snprintf(line, sizeof(line), "bootseq=%u pending=1\n", i); }
            else { n = snprintf(line, sizeof(line), "bootseq=%u kind=%u phase=%u caller=0x%x tick=%llu value=%u\n", i,e->kind,e->phase,e->caller,(unsigned long long)e->time,e->value); }
            error = SYSCTL_OUT(req, line, n);
        }
    }
    if (!error && x910_software_aes_metadata) {
        n = x910_software_aes_metadata(line, sizeof(line));
        if (n > 0 && (size_t)n < sizeof(line)) { error = SYSCTL_OUT(req, line, n); }
    }
    if (!error) { error = SYSCTL_OUT(req, "", 1); }
    return error;
}
SYSCTL_PROC(_kern, OID_AUTO, x910_iokit_observer,
    CTLTYPE_STRING | CTLFLAG_RD | CTLFLAG_LOCKED,
    nullptr, 0, x910_io_read, "A", "Bounded port IOKit diagnostic, no payloads");

// The diagnostic helper arms only its current thread around its own call to
// the stock initializer. The trace uses only transport metadata.
static int x910_mescal_trace_control SYSCTL_HANDLER_ARGS {
    if (!req->newptr) { return EPERM; }
    char name[17] = {};
    proc_selfname(name, sizeof(name));
    if (strcmp(name, "x910-helper")) { return EPERM; }
    uint32_t command = 0;
    int error = SYSCTL_IN(req, &command, sizeof(command));
    if (error) { return error; }
    uint64_t thread = thread_tid(current_thread());
    if (command == 1) {
        uint64_t empty = 0;
        if (!__atomic_compare_exchange_n(&x910_mescal_probe_thread, &empty, thread,
                false, __ATOMIC_RELEASE, __ATOMIC_RELAXED)) { return EBUSY; }
        __atomic_store_n(&x910_mescal_probe_count, 0, __ATOMIC_RELAXED);
        __atomic_store_n(&x910_mescal_send_count, 0, __ATOMIC_RELAXED);
        __atomic_store_n(&x910_mescal_daemon_failures, 0, __ATOMIC_RELAXED);
        __atomic_store_n(&x910_mescal_delivery_count, 0, __ATOMIC_RELAXED);
        __atomic_store_n(&x910_mescal_vmm_count, 0, __ATOMIC_RELAXED);
        __atomic_store_n(&x910_mescal_probe_pid, (uint32_t)proc_selfpid(), __ATOMIC_RELEASE);
    } else if (command == 0) {
        if (!__atomic_compare_exchange_n(&x910_mescal_probe_thread, &thread, 0,
                false, __ATOMIC_RELEASE, __ATOMIC_RELAXED)) { return EPERM; }
    } else {
        return EINVAL;
    }
    return 0;
}
SYSCTL_PROC(_kern, OID_AUTO, x910_mescal_trace_control,
    CTLTYPE_INT | CTLFLAG_WR | CTLFLAG_LOCKED,
    nullptr, 0, x910_mescal_trace_control, "I", "Own helper Mach transport observation");

// Scope numeric internal-call results to the IOKit initialization calls of
// two original-daemon lifetimes, on the SAME thread. No arguments are read.
struct X910InitScope { uint32_t pid, active; uint64_t tid; };
static X910InitScope x910_init_scope[2];
static void x910_init_scope_enter(unsigned i) {
    uint32_t inactive = 0;
    if (__atomic_compare_exchange_n(&x910_init_scope[i].active, &inactive, 2,
            false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
        __atomic_store_n(&x910_init_scope[i].tid, thread_tid(current_thread()), __ATOMIC_RELAXED);
        __atomic_store_n(&x910_init_scope[i].active, 1, __ATOMIC_RELEASE);
    }
}
static void x910_init_scope_begin(uint32_t pid) {
    for (unsigned i = 0; i < 2; ++i) {
        uint32_t seen = __atomic_load_n(&x910_init_scope[i].pid, __ATOMIC_ACQUIRE);
        if (seen == pid) { x910_init_scope_enter(i); return; }
        if (!seen && __atomic_compare_exchange_n(&x910_init_scope[i].pid, &seen, pid,
                false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
            x910_init_scope_enter(i); return;
        }
        if (seen == pid) { x910_init_scope_enter(i); return; }
    }
}
static void x910_init_scope_end(uint32_t pid) {
    for (unsigned i = 0; i < 2; ++i) {
        if (__atomic_load_n(&x910_init_scope[i].active, __ATOMIC_ACQUIRE) == 1 &&
            __atomic_load_n(&x910_init_scope[i].pid, __ATOMIC_RELAXED) == pid &&
            __atomic_load_n(&x910_init_scope[i].tid, __ATOMIC_RELAXED) == thread_tid(current_thread())) {
            __atomic_store_n(&x910_init_scope[i].active, 0, __ATOMIC_RELEASE);
        }
    }
}
static bool x910_current_scope(uint32_t *observed_pid) {
    if (!__atomic_load_n(&x910_io_events, __ATOMIC_ACQUIRE)) { return false; }
    if (__atomic_load_n(&x910_init_scope[0].active, __ATOMIC_ACQUIRE) != 1 &&
        __atomic_load_n(&x910_init_scope[1].active, __ATOMIC_ACQUIRE) != 1) { return false; }
    uint32_t pid = (uint32_t)proc_selfpid();
    for (unsigned i = 0; i < 2; ++i) {
        if (__atomic_load_n(&x910_init_scope[i].active, __ATOMIC_ACQUIRE) == 1 &&
            __atomic_load_n(&x910_init_scope[i].pid, __ATOMIC_RELAXED) == pid &&
            __atomic_load_n(&x910_init_scope[i].tid, __ATOMIC_RELAXED) == thread_tid(current_thread())) {
            *observed_pid = pid; return true;
        }
    }
    return false;
}
static void x910_internal_event(uint32_t operation, uint32_t number, uint32_t status) {
    uint32_t pid;
    // Exact daemon name checked at scope entry; no allocation or lock here.
    if (x910_current_scope(&pid)) { x910_io_record(pid, operation, 9, number, status, 0, 0); }
}
static void x910_dispatch_classify(uintptr_t code, uint32_t *module, uint32_t *offset) {
    // The fileset relocates every component. Retain only an offset from the
    // collection root; resolve module ownership using the emitted image later.
    const uintptr_t collection = UINT64_C(0xfffffff007004000) + vm_kernel_slide;
    *module = 0; *offset = 0;
    if (code >= collection && code - collection < UINT64_C(0x8000000)) {
        *module = 2; *offset = (uint32_t)(code - collection);
    }
}
extern "C++" {
template <typename Client>
static void x910_dispatch_target(Client *client, uint32_t selector, bool version2022) {
    uint32_t pid;
    if (!x910_current_scope(&pid)) { return; }
    const bool expected = !strcmp(client->getMetaClass()->getClassName(), "com_apple_driver_FairPlayIOKitUserClient");
    x910_io_record(pid, 15, 0, selector, expected, version2022, 1);
    // Read COPIES of vtable code-pointer metadata only. Never substitute them
    // into dispatch: the original authenticated call below remains unchanged.
    uintptr_t raw_table = 0; memcpy(&raw_table, client, sizeof(raw_table));
    uintptr_t table = (uintptr_t)ptrauth_strip((void *)raw_table, ptrauth_key_asda);
    uint32_t module = 0, offset = 0;
    if ((table >> 63) && !(table & 7)) {
        uintptr_t raw_code = 0;
        memcpy(&raw_code, (const char *)table + (version2022 ? 0x5d0 : 0x540), sizeof(raw_code));
        uintptr_t code = (uintptr_t)ptrauth_strip((void *)raw_code, ptrauth_key_asia);
        x910_dispatch_classify(code, &module, &offset);
    }
    x910_io_record(pid, 15, 1, module, offset, selector, 1);
}
} // C++ linkage for the read-only diagnostic template
extern "C" void x910_aes_request_event(uint32_t kind, uint32_t operation, uint32_t status);
extern "C" void x910_aes_request_event(uint32_t kind, uint32_t operation, uint32_t status) {
    uint32_t pid;
    if (x910_current_scope(&pid)) { x910_io_record(pid, 20, 9, kind, status, operation, 1); }
}
extern "C" void x910_crypto_event(uint32_t number, uint32_t status);
extern "C" void x910_crypto_event(uint32_t number, uint32_t status) { x910_internal_event(12, number, status); }
extern "C" void x910_registry_event(uint32_t number, uint32_t present);
extern "C" void x910_registry_event(uint32_t number, uint32_t present) { x910_internal_event(14, number, present != 0); }

// Only the first two successful selector-21 daemon lifetimes are armed.
// finished slots are never reused; no syscall arguments or returned payloads.
extern "C" uintptr_t x910_post_main_base(void);
static void x910_post_capture(uint32_t pid, uint32_t operation) {
    // Only metadata; canonicalize the COPIED diagnostic addresses, never a
    // process register, return address or authentication check in execution.
    uintptr_t frames[12] = {};
    struct backtrace_user_info info = BTUINFO_INIT;
    const uintptr_t base = x910_post_main_base();
    unsigned count = backtrace_user(frames, 12, nullptr, &info);
    if (count > 12) { count = 12; }
    x910_io_record(pid, operation, 0, count, (uint32_t)info.btui_error, base != 0, 1);
    for (unsigned j = 0; base && j < count; ++j) {
        uintptr_t pc = frames[j] & UINT64_C(0x0000ffffffffffff);
        if (pc >= base && pc - base < 14532608 /* original __TEXT span */) {
            x910_io_record(pid, operation, 1, j, (uint32_t)(pc - base), 0, 0);
        }
    }
}
static uint32_t x910_pre_pids[2], x910_pre_started[2], x910_pre_finished[2];
extern "C" void x910_pre_arm(uint32_t pid);
extern "C" void x910_pre_arm(uint32_t pid) {
    // Called after the original exec name update. Atomics only: no allocation,
    // logging, task inspection or permission changes inside image activation.
    if (!pid) { return; }
    for (unsigned i = 0; i < 2; ++i) {
        uint32_t seen = __atomic_load_n(&x910_pre_pids[i], __ATOMIC_ACQUIRE);
        if (seen == pid) { return; }
        if (!seen && __atomic_compare_exchange_n(&x910_pre_pids[i], &seen, pid,
                false, __ATOMIC_RELEASE, __ATOMIC_RELAXED)) { return; }
        if (seen == pid) { return; }
    }
}
static uint32_t x910_post_pids[2];
static uint32_t x910_post_finished[2];
static void x910_post_arm(uint32_t pid) {
    for (unsigned i = 0; i < 2; ++i) {
        uint32_t seen = __atomic_load_n(&x910_post_pids[i], __ATOMIC_ACQUIRE);
        if (seen == pid) { return; }
        if (!seen && __atomic_compare_exchange_n(&x910_post_pids[i], &seen, pid,
                false, __ATOMIC_RELEASE, __ATOMIC_RELAXED)) {
            x910_io_record(pid, 8, 0, 21, 0, 0, 0);
            x910_post_capture(pid, 11);
            return;
        }
        if (seen == pid) { return; }
    }
}
extern "C" void x910_post_event(uint32_t operation, uint32_t phase,
    uint32_t number, uint32_t status);
extern "C" void x910_post_event(uint32_t operation, uint32_t phase,
    uint32_t number, uint32_t status) {
    // Limit this window to ordinary BSD failures with plausible dependency
    // relevance in the original daemon. This is correlation, not a reply log.
    if (operation == 3 && phase == 9 &&
        (status == ENOENT || status == ENXIO || status == EACCES ||
         status == EPERM || status == ENODEV || status == EIO) &&
        __atomic_load_n(&x910_mescal_probe_thread, __ATOMIC_ACQUIRE)) {
        char name[17] = {};
        proc_selfname(name, sizeof(name));
        if (!strcmp(name, "fairplayd.A2") &&
            __atomic_fetch_add(&x910_mescal_daemon_failures, 1, __ATOMIC_RELAXED) < 48) {
            x910_io_record((uint32_t)proc_selfpid(), 26, 9, number, status, 0, 1);
        }
    }
    if (operation == 4 && phase == 9 && (number == 31 || number == 32 || number == 47)) {
        uint64_t target = __atomic_load_n(&x910_mescal_probe_thread, __ATOMIC_ACQUIRE);
        if (target && thread_tid(current_thread()) == target) {
            uint32_t count = __atomic_fetch_add(&x910_mescal_probe_count, 1, __ATOMIC_RELAXED);
            if (count < 48) { x910_io_record((uint32_t)proc_selfpid(), 24, 9, number, status, 0, 1); }
        }
    }
    // A healthy daemon keeps running and otherwise fills the buffer with
    // ordinary traps before a later IOKit request or launchd replacement.
    if (operation != 5 && __atomic_load_n(&x910_io_init_succeeded, __ATOMIC_ACQUIRE)) { return; }
    if (!__atomic_load_n(&x910_post_pids[0], __ATOMIC_ACQUIRE) &&
        !__atomic_load_n(&x910_pre_pids[0], __ATOMIC_ACQUIRE)) { return; }
    uint32_t pid = (uint32_t)proc_selfpid();
    int pre = -1, post = -1;
    for (unsigned i = 0; i < 2; ++i) {
        if (__atomic_load_n(&x910_pre_pids[i], __ATOMIC_ACQUIRE) == pid &&
            !__atomic_load_n(&x910_pre_finished[i], __ATOMIC_ACQUIRE)) { pre = (int)i; }
        if (__atomic_load_n(&x910_post_pids[i], __ATOMIC_ACQUIRE) == pid &&
            !__atomic_load_n(&x910_post_finished[i], __ATOMIC_ACQUIRE)) { post = (int)i; }
    }
    if (pre < 0 && post < 0) { return; }
    char name[17] = {}; proc_selfname(name, sizeof(name));
    if (strcmp(name, "fairplayd.A2")) { return; }
    if (pre >= 0) {
        uint32_t first = 0;
        if (__atomic_compare_exchange_n(&x910_pre_started[pre], &first, 1,
                false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) { x910_io_record(pid, 18, 0, 0, 0, 0, 0); }
    }
    x910_io_record(pid, operation, phase, number, status, 0, 0);
    if (operation == 5) {
        if (pre >= 0) { __atomic_store_n(&x910_pre_finished[pre], 1, __ATOMIC_RELEASE); }
        if (post >= 0) { __atomic_store_n(&x910_post_finished[post], 1, __ATOMIC_RELEASE); }
        x910_post_capture(pid, 10);
    }
}

class X910IOTrace {
    uint32_t pid, operation, argument;
public:
    X910IOTrace(uint32_t op, uint32_t arg) : pid(0), operation(op), argument(arg) {
        char name[17] = {};
        proc_selfname(name, sizeof(name));
        if (strcmp(name, "x910-helper") == 0) {
            operation += 100; // Explicit own-helper control; never attribute to daemon.
            pid = (uint32_t)proc_selfpid();
            phase(0);
        } else if (strcmp(name, "fairplayd.A2") == 0) {
            pid = (uint32_t)proc_selfpid();
            phase(0);
        }
    }
    void phase(uint32_t p) const {
        if (pid) {
            if ((operation == 1 && p == 2) || (operation == 2 && p == 5)) { x910_init_scope_begin(pid); }
            x910_io_record(pid, operation, p, argument, 0, 0, 0);
        }
    }
    void shape(uint32_t p, uint32_t inband, uint32_t descriptor) const {
        if (pid && operation == 2 && (argument == 21 || argument == 22 || argument == 23)) {
            x910_io_record(pid, 9, p, argument, inband, descriptor, 0);
        }
    }
    void protocol_context(uint32_t phase, const void *client, uint32_t object_size,
        bool expected_class) const {
        if (!pid || operation != 2 || argument != 21) { return; }
        if (!expected_class || !client || object_size < 0xe8) {
            x910_io_record(pid, 17, phase, 21, 0, 0, 0); return;
        }
        // Original action loads provider/context words at +0xd8/+0xe0. Only
        // non-nullness is retained, never their values or pointed-to contents.
        uintptr_t provider = 0, context = 0;
        memcpy(&provider, (const uint8_t *)client + 0xd8, sizeof(provider));
        memcpy(&context, (const uint8_t *)client + 0xe0, sizeof(context));
        x910_io_record(pid, 17, phase, 21, provider != 0, context != 0, 1);
    }
    void protocol_status(kern_return_t outer, const void *output, uint32_t size,
        bool inband, bool expected_class) const {
        if (!pid || operation != 2 || argument != 21) { return; }
        // Original 24A446 selector-21 action stores its provider's int32 result
        // at +0x224, then returns transport success. This is NOT payload data.
        if (outer || !expected_class || !inband || !output || size != 0x228) {
            x910_io_record(pid, 16, 0, 21, (uint32_t)outer, 0, 0); return;
        }
        uint32_t status = 0;
        memcpy(&status, (const uint8_t *)output + 0x224, sizeof(status));
        x910_io_record(pid, 16, 9, 21, status, 0, 1);
        if (status == 0) { __atomic_store_n(&x910_io_init_succeeded, 1, __ATOMIC_RELEASE); }
    }
    void status(uint32_t p, kern_return_t result) const {
        if (pid) { x910_io_record(pid, operation, p, argument, 0, (uint32_t)result, 1); }
    }
    kern_return_t finish(kern_return_t kr) const {
        if (pid && (operation == 1 || operation == 2)) { x910_init_scope_end(pid); }
        if (pid) {
            x910_io_record(pid, operation, 9, argument, (uint32_t)kr, 0, 0);
            if (operation == 2 && argument == 21 && kr == 0) { x910_post_arm(pid); }
        }
        return kr;
    }
    kern_return_t finish(kern_return_t kr, kern_return_t result) const {
        if (pid && (operation == 1 || operation == 2)) { x910_init_scope_end(pid); }
        if (pid) { x910_io_record(pid, operation, 9, argument, (uint32_t)kr, (uint32_t)result, 1); }
        return kr;
    }
};
