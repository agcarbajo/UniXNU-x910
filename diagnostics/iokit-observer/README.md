# X910 IOKit initialization observer

This diagnostic observes the port's kernel boundary. It does not modify Apple
executables, user-client authorization, dispatch arguments, returned values,
licenses, certificates, identity or authentication. Hardware results must be
reported separately from successful compilation and host tests.

The actual source is XNU 12377.121.6, feed commit
`ac9718fb1af618d5ce8678d0dc6e8a58f252216f`, prepared under the UniXNU
`out/<device>/<os>/<configuration>/tree/.cache/xnu-work` layout. The source
presence auditor now probes that layout and `out/feeds/xnu-*` before its bounded
fallback walk. Its previous exclusion of `out` caused the false negative.

## Reviewed ABI and hook locations

`osfmk/device/device.defs` declares `io_service_open_extended` with **two**
results: the Mach/server return and the IOKit `result` output. The current tree
has no separate `is_io_service_open` implementation. Apple's
[IOKitUser wrapper](https://github.com/apple-oss-distributions/IOKitUser/blob/main/IOKitLib.c)
returns the server error when nonzero, otherwise the IOKit output. The installed
24A446 userspace binary itself is not patched or assumed identical to upstream.

`iokit/Kernel/IOUserClient.cpp:is_io_service_open_extended` checks the service
cast, owning task and current task; MACF service authorization; unsupported
properties; `service->newUserClient`; client class, reservation and locking;
user-client entitlement/MACF/filter policies; and owner registration. Early
returns do not initialize the IOKit output, so the observer marks it invalid
instead of reading it. The final return records both local values after the
original output assignments.

`IOService.cpp:IOService::newUserClient` has raw-pointer and OSSharedPtr
overloads. The reviewed five-argument virtual raw-pointer call can be overridden
by a genuine driver. Its default path allocates the client class, calls
`initWithTask`, `attach`, and `start`. No assumptions are made about which path
the original FairPlay driver takes.

`IOConnectCallStructMethod` wraps `IOConnectCallMethod` upstream; the observed
fixed-output server path is `is_io_connect_method`, which applies the existing
filter then calls `IOUserClient::callExternalMethod`. That dispatches the
IOUserClient2022 opaque ABI or the legacy virtual method according to `uc2022`.
The probe leaves this branch, locking, arguments and cleanup unchanged.
**Variable-output, async, traps, matching calls, and MIG rejection before the
server routine are outside this probe's coverage.**

## Records and attribution

The diagnostic candidate adds read-only `kern.x910_iokit_observer`. Its bounded
append-only buffer holds the **first 2048 events**, is allocated lazily, and is
never overwritten. A failed allocation sets `allocation_failed`; saturation
sets `full`. Each slot has one writer and release/acquire publication. An
in-flight slot is returned as `pending`, never interpreted as a complete event.
The sysctl cannot change state or reset the buffer. The helper's `iokitdiag`
command reads only this node, at most 512 KiB, without write parameters.

Records contain sequence, absolute tick, PID, thread ID, operation, phase, connect type or
selector, return codes, and validity. They contain no buffers, object pointers,
entitlements, accounts, keys or licenses. `tick` is not wall-clock time or
milliseconds. Per-thread ordering is preserved, but sequence reservation order
across threads need not equal timestamp order.

Process attribution uses the **exact** current process name (`proc_selfname`,
17-byte buffer) and current PID. `fairplayd.A2` fits without truncation. Names
with a shared prefix do not match. This is process attribution, not a new
cryptographic verification of executable identity. Correlate PIDs with the
original launchd contract and the existing kernel's `sheng-exit`/`[exit]` rows;
PID reuse across boots must never be correlated. Our helper control has separate
operation numbers and must never be attributed to the Apple daemon.

| Operation | Meaning |
|---|---|
| 1 / 101 | daemon / own-helper open |
| 2 / 102 | daemon / own-helper fixed-output method |

| Phase | Meaning |
|---|---|
| 0 | routine entered |
| 10 / 11 | valid service cast: exact FairPlayIOKit class / another class |
| 2 | immediately before `newUserClient` |
| 3 | immediately after it; `result` holds its actual IOReturn |
| 4 | immediately before the existing method filter |
| 5 | immediately before existing external-method dispatch |
| 9 | routine return; open's `valid=1` means both results are initialized |

For method returns, `kr` is the routine's actual IOReturn and `valid=0` means
there is no separate output result. An open with `kr=0, result!=0, valid=1` is a
failed open. A successful Mach name lookup is unrelated to this success test.

The first observed call incurs a small buffer allocation; subsequent events use
bounded atomic operations and a clock read. All calls also perform a process
name check. Timing is therefore perturbed, and no timing equivalence is claimed.

## Preparation and qualification

- `scripts/x910_prepare_iokit_observer.py` requires a new output directory, backs
  up the input unit, inserts the header into a **copy**, and rejects unexpected
  function/return shapes. With the matching Xcode compile database it builds
  only the copied translation unit. Adjacent private includes resolve against
  the original source directory; no source/build outputs are overwritten.
- `scripts/x910_relink_iokit_observer.py` first reproduces the original unsealed
  kernel and compares all bytes except the single `LC_UUID`. Only then does it
  replace the one object in a private file list and link the candidate. Existing
  objects and archives remain read-only. Prelink must independently confirm
  that closure, missing references, stubs and security initialization are the
  same as the baseline; segment-overlap validation must pass unchanged.
- `scripts/x910_package_iokit_helper.py` replaces exactly `wifi-bin/x910-helper`
  in a copy of the SHA-approved addon, preserving every other compressed entry.
  It verifies the helper signature and appends a version-2 engineering trust
  module for the actual SHA256 CodeDirectory hash using the project's existing
  trust-bundle contract. Original trust modules remain byte-for-byte intact.
- Existing entry-probe, source-kernel seal and `run_adt.py` validation remain
  mandatory. A loader PASS is structural host evidence, not successful boot.
- Host tests exercise actual observer code with ASan/UBSan, signed/unsigned
  return values, process filtering, allocation failure, read-only access,
  concurrent publication, saturation, preserved addon bytes and trust modules.
  They do not prove identical hardware timing or validate the FairPlay driver.

The private experiment folder keeps source backups, build commands, candidates,
logs and photos. Publish only source changes and sanitized findings. Hardware
requires all owner-specified preflight gates, X910-LOCAL ADT, 720-second watchdog,
one boot, and independently verified five-file use28 restoration in TWRP.

An empty result proves nothing unless the diagnostic is working (positive
control), allocation and capacity are intact, and the genuine process lifetime
is independently observed. Do not infer that all IOKit calls or AMS failures
are covered by these two entry points.

## Post-selector-21 continuation probe

After a successful fixed-output selector 21 return, only the first two daemon
PIDs are armed for extra metadata. Operation 8 marks arming. Copied
`systemcalls.c` observes syscall entry (operation 3/phase 0) and computed errno
(3/9), including the alternate `unix_syscall_return` path. Copied
`bsd_arm64.c` observes trap entry (4/0) and normal return (4/9); traps returning
port names use operation 7 with presence 0/1 instead of the port value.
`kern_exit.c:exit1` records an exit request (5/9, encoded rv), then permanently
closes that PID's continuation slot. This marker is an exit request, not proof
of final teardown. All hooks are void calls; original calls, return variables,
policy checks and saved-state handling remain intact.

The extra probe records only syscall/trap numbers and errors, never arguments,
file paths, returned values or message bodies. Thread IDs distinguish concurrent
calls. Blocking Mach calls that resume through a continuation may have entry
without a matching normal return; that alone is not an error. Errors such as
ENOENT or EINVAL may be expected feature probes and do not establish cause.

The helper's `amsdiag 10..120` passively captures public OSLog events from fixed
service roles. Private log fields are explicitly cleared. It emits only fixed
state numbers, timestamps and an ephemeral task ordinal (task IDs/PIDs remain
in RAM). States are 1=bag encoding/start, 2=finish, 3=error, 4=other bag event,
5=FairPlay/Mescal mention, 6=XPC mention, 7=public bag URL mention. A mention is
not a completed XPC request or causal attribution. Decoder/stream quality must
be retained, and missing events do not prove a blocked network request.

For selectors 22/23/21, operation 9 records requested (phase 6) and reported
(phase 7) output sizes around the unchanged dispatch. Its `kr` field is inband
byte count and `result` is descriptor byte count, **not return codes**. It never
reads response bytes, and an unchanged size does not prove the driver wrote or
validated all those bytes.

`amsdiag-stop` freezes the private metadata ledger and publishes its quality
summary before asynchronous stream cancellation. It is idempotent and avoids
depending on cancellation completion or timer delivery for the final read.
`amsdiag-get` only reads the ledger. `amsdiag-fresh-apps` sends SIGTERM only to
exact process names Music and AppStore, for controlled signed-out reopening;
it does not target services, use prefix matching or clear data/caches.
