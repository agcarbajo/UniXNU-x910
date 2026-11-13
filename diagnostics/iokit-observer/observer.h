/* Own-port diagnostics only. No payloads, entitlements or policy changes.
 * Append-only slots: one writer each, release/acquire publication, no reuse.
 * Explicitly diagnostic build; include only in an isolated IOUserClient.cpp.
 */
#include <sys/sysctl.h>
#include <mach/mach_time.h>
#include <kern/thread.h>
#include <kern/backtrace.h>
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

static int
x910_io_read SYSCTL_HANDLER_ARGS
{
    if (req->newptr) { return EPERM; }
    const uint32_t count = __atomic_load_n(&x910_io_count, __ATOMIC_ACQUIRE);
    const X910IOEvent *events = __atomic_load_n(&x910_io_events, __ATOMIC_ACQUIRE);
    char line[192];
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
    if (!error) { error = SYSCTL_OUT(req, "", 1); }
    return error;
}
SYSCTL_PROC(_kern, OID_AUTO, x910_iokit_observer,
    CTLTYPE_STRING | CTLFLAG_RD | CTLFLAG_LOCKED,
    nullptr, 0, x910_io_read, "A", "Bounded port IOKit diagnostic, no payloads");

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
    // Fast inactive path before the selector-21 checkpoint is reached.
    if (!__atomic_load_n(&x910_post_pids[0], __ATOMIC_ACQUIRE)) { return; }
    uint32_t pid = (uint32_t)proc_selfpid();
    for (unsigned i = 0; i < 2; ++i) {
        if (__atomic_load_n(&x910_post_pids[i], __ATOMIC_ACQUIRE) != pid ||
            __atomic_load_n(&x910_post_finished[i], __ATOMIC_ACQUIRE)) { continue; }
        char name[17] = {}; proc_selfname(name, sizeof(name));
        if (strcmp(name, "fairplayd.A2")) { return; }
        x910_io_record(pid, operation, phase, number, status, 0, 0);
        if (operation == 5) {
            __atomic_store_n(&x910_post_finished[i], 1, __ATOMIC_RELEASE);
            x910_post_capture(pid, 10);
        }
        return;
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
        if (pid) { x910_io_record(pid, operation, p, argument, 0, 0, 0); }
    }
    void shape(uint32_t p, uint32_t inband, uint32_t descriptor) const {
        if (pid && operation == 2 && (argument == 21 || argument == 22 || argument == 23)) {
            x910_io_record(pid, 9, p, argument, inband, descriptor, 0);
        }
    }
    void status(uint32_t p, kern_return_t result) const {
        if (pid) { x910_io_record(pid, operation, p, argument, 0, (uint32_t)result, 1); }
    }
    kern_return_t finish(kern_return_t kr) const {
        if (pid) {
            x910_io_record(pid, operation, 9, argument, (uint32_t)kr, 0, 0);
            if (operation == 2 && argument == 21 && kr == 0) { x910_post_arm(pid); }
        }
        return kr;
    }
    kern_return_t finish(kern_return_t kr, kern_return_t result) const {
        if (pid) { x910_io_record(pid, operation, 9, argument, (uint32_t)kr, (uint32_t)result, 1); }
        return kr;
    }
};
