/* Own-port diagnostics only. No payloads, entitlements or policy changes.
 * Append-only slots: one writer each, release/acquire publication, no reuse.
 * Explicitly diagnostic build; include only in an isolated IOUserClient.cpp.
 */
#include <sys/sysctl.h>
#include <mach/mach_time.h>

struct X910IOEvent {
    uint64_t time;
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
        auto *fresh = (X910IOEvent *)IOMallocZero(128 * sizeof(X910IOEvent));
        if (!fresh) {
            __atomic_store_n(&x910_io_allocation_failed, 1, __ATOMIC_RELAXED);
            return;
        }
        X910IOEvent *expected = nullptr;
        if (!__atomic_compare_exchange_n(&x910_io_events, &expected, fresh,
                false, __ATOMIC_RELEASE, __ATOMIC_ACQUIRE)) {
            IOFree(fresh, 128 * sizeof(X910IOEvent));
            events = expected;
        } else { events = fresh; }
    }
    uint32_t slot = __atomic_load_n(&x910_io_count, __ATOMIC_RELAXED);
    do {
        if (slot >= 128) {
            __atomic_store_n(&x910_io_full, 1, __ATOMIC_RELAXED);
            return;
        }
    } while (!__atomic_compare_exchange_n(&x910_io_count, &slot, slot + 1,
        false, __ATOMIC_RELAXED, __ATOMIC_RELAXED));
    X910IOEvent *e = &events[slot];
    e->time = mach_absolute_time();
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
                "seq=%u tick=%llu pid=%u op=%u phase=%u arg=%u kr=0x%x result=0x%x valid=%u\n",
                i, (unsigned long long)e->time, e->pid, e->operation,
                e->phase, e->argument, e->transport, e->result, e->valid);
        }
        error = SYSCTL_OUT(req, line, n);
    }
    if (!error) { error = SYSCTL_OUT(req, "", 1); }
    return error;
}
SYSCTL_PROC(_kern, OID_AUTO, x910_iokit_observer,
    CTLTYPE_STRING | CTLFLAG_RD | CTLFLAG_LOCKED,
    nullptr, 0, x910_io_read, "A", "Bounded port IOKit diagnostic, no payloads");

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
    void status(uint32_t p, kern_return_t result) const {
        if (pid) { x910_io_record(pid, operation, p, argument, 0, (uint32_t)result, 1); }
    }
    kern_return_t finish(kern_return_t kr) const {
        if (pid) { x910_io_record(pid, operation, 9, argument, (uint32_t)kr, 0, 0); }
        return kr;
    }
    kern_return_t finish(kern_return_t kr, kern_return_t result) const {
        if (pid) { x910_io_record(pid, operation, 9, argument, (uint32_t)kr, (uint32_t)result, 1); }
        return kr;
    }
};
