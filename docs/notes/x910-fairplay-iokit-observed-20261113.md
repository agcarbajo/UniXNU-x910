# Original fairplayd.A2: successful IOKit calls followed by exit(0)

On 2026-11-13 a single signed-out SM-X910 hardware boot measured the original
`fairplayd.A2` at the port's actual XNU IOKit server boundaries. **An IOKit open
failure is not the cause of termination in the PID-matched execution observed.**
Later rounds identified the failing provider operation and recovered local daemon startup. The native catalogs remain unresolved.

## Native AMS and CoreLocation follow-up

The isolated helper now pumps the main run loop. A guarded call to the original
Music-profile AMSBag initially waited indefinitely; a helper stackshot located
its encoder in AMSUserAgent's FairPlay device-type query. Comparing only the
helper's in-flight Mach destination to allowlisted bootstrap rights identified
`com.apple.fairplayd.versioned`. No message bodies or identities were read.

An experimental **own launchd-cache copy** reserves that raw MIG name until the
original daemon checks in (`HideUntilCheckIn`, `ResetAtClose`). KeepAlive, the
original executable, XPC endpoint and all other services/jobs remain intact.
This is an availability diagnostic, not a FairPlay repair. The genuine client
receives service-unavailable rather than an endless queue wait; the original
AMSBag then reports loaded/not expired. Catalogs still fail.

Original AppStore's main thread separately waited in a synchronous CoreLocation
request. locationd was enabled/running, but its silo queues waited behind a
worker spinning in libdispatch's enqueuer path. The same-build
[upstream investigation](https://github.com/Lakr233/vphone-cli/blob/main/Research/Guest/locationd_27_0_1_startup_race.md)
provided a scheduling-only fallback. A copied port kernel, gated by `xclq=1`,
mounts one read-only config overlay with `CLAutoCohort.Enabled=false`.
The sealed system image, location consent and original Apple executables are
unchanged. On hardware the active flag is false, locationd and AppStore main
threads return to their run loops, and AppStore renders its navigation and
“No se puede conectar”. This fixes the observed startup wait, **not the catalog**.

Fixed-label/numeric-only logging from the original AppStore and Music processes
now identifies `AMSFairPlayGetHardwareInfo` failure **-42023**, followed by token
encoding failure. Original AMS code maps missing hardware info to AMSError 12;
a separate branch uses the same code for SAP initialization failure. This does
not establish that credentials are required or that physical hardware is the
cause: fairplayd still exits before serving clients. No account, key, signature,
license or hardware-info buffer was recorded. The next diagnostic captures only
executable-relative return-address offsets at the selector-21 checkpoint and exit.

One candidate exceeded DarwinBoot's 1023-character argument limit and returned
to UEFI before its watchdog was armed. After physical return to TWRP, use28 was
restored and verified. The offline gate now validates ASCII argument lengths
against the actual firmware buffer; the corrected test entry uses 1018 bytes.
Subsequent completed CoreLocation/Mescal rounds restored all five use28 files.
Private evidence stays under `~/x910-work/amsdirect-20261113/` (0700); no native
catalog success, protected playback or account login is claimed.

### Caller and internal-boundary narrowing

Two selected daemon lifetimes per boot now unwind successfully at selector 21
(nine frames, including three offsets inside the original executable) and exit
(five frames, none inside that executable, with a valid main-image base).
The original executable remains untouched; its flattened control flow has not
been reconstructed and the exit condition is still unproven.

The original 24A446 fixed-output wrapper and native wrapper agree on argument
version 2, 248-byte span, and eleven relevant scalar/structure field offsets.
Both callExternalMethod implementations use byte 0x9b bit 1, with legacy/new
virtual slots 0x540/0x5d0. No argument-layout patch is justified by these checks.

Copied AES adapters preserve every original provider call/result; their only
addition is an integer-return observer. Copied registry methods preserve object
identity, ownership and locks, recording only fixed /product path/property
availability. No AES-adapter or selected registry events appeared first in the
selector-21 caller window, then in the two daemons' broader synchronous IOKit
initialization windows. This excludes neither other threads nor internal crypto
implementations. All snapshots were complete and unsaturated. Every completed
round restored use28 and returned to TWRP.

The local diagnostic ADT lacks product-id; the same-board public 24A446 firmware
contains it. No observed query supports attributing the failure to that omission,
and no product-id or device identity has been added. Next, code-pointer metadata
identifies the actual selected UserClient implementation before its original
authenticated virtual call; only module-relative offsets are retained.

### Confirmed inner provider error, separate from transport success

Runtime vtable metadata resolves through the **relocated native kernel** to
IOUserClient::externalMethod, then the original FairPlay UserClient's legacy
method table. The RELEASE fileset reference is a naming/matching input, not a
second running kernel. Initial region-only labels must be resolved against the
emitted fileset before attributing them to a module.

The original selector-21 action accepts 552-byte input/output structures, calls
the provider, stores that provider's int32 result at output offset **0x224**, and
then returns transport status 0. A guarded observer reads **only that status
word**, with exact size, in-band, successful-transport and class checks. An
optimized ASan/UBSan test leaves the other 548 bytes unreadable and verifies
unchanged output and return behavior. On hardware, three observed daemon
lifetimes consistently reported **0xffff5a5e (-42402)** before clean exit.
No public error meaning has been established; the Mac security tool also labels
it unknown. Do not reinterpret transport success as successful initialization,
or infer that account credentials will resolve this error.

A separate controlled ADT candidate copied only the non-unique product-id from
the same public j820ap/24A446/iPad17,3 firmware configuration. Exact inverse-byte
comparison preserved every other ADT byte, including both X910-LOCAL serial
fields. The runtime registry reported the expected 20-byte data property, but
provider status remained -42402 and the daemon still exited. The helper lost
communication during network readiness, so native catalogs were not validated
in that round. Use28 was restored and verified; this is **not a qualified fix**
and the following diagnostic returns to the original diagnostic ADT.

Next capture begins at the original exec name activation for two daemon
lifetimes, recording syscall/trap numbers and statuses without arguments. It
also records only non-nullness of the original UserClient's provider/context
words (known offsets, class-size guard), never their values or contents. This
will distinguish missing connection state from an earlier initialization error.

### Full process metadata and real driver boot dependencies

The first two daemon lifetimes were observed from exec through clean exit in a
complete unsaturated 1748-event snapshot. Provider and context are non-null both
before and after selector 21, which still reports -42402. Early syscall errors
include expected probes: sys_crossarch_trap ENOTSUP and gettid ESRCH for a thread
without credential override. workq_kernreturn's -2 is EJUSTRETURN, not a POSIX
failure; the report now separates that kernel convention. Missing open/sysctl
results and Mach receive timeouts alone do not establish causality; no filenames,
MIB values, arguments or message data were collected.

A separate static 16-slot boot observer, gated by caller code range validated
against the emitted original FairPlay text, records **calendar seconds 0** and
four completed **IOAESAccelerator lookups with no service** before the helper
snapshot. The per-kind capture is unsaturated. These are actual executed calls,
not inferences from imports. They do not yet establish which dependency caused
-42402. TWRP's UTC agrees with host UTC within seconds, while its Qualcomm RTC
counter is relative rather than Unix epoch. Both completed rounds restored use28.

A copied clock-unit experiment now provides a one-shot /chosen UTC handoff only
when PEGetUTCTimeOfDay returns zero. The seed is refreshed from the Mac's real
UTC immediately before installing the diagnostic ADT; existing time setters,
valid platform time, TLS/authentication and FairPlay checks remain unchanged.
This corrects a missing RTC integration, not certificate validation. Bounds,
missing-property and one-shot tests pass. Hardware outcome is still pending.

### Real UTC result and faster owner-authorized iterations

An RTC-zero fallback during normal calendar initialization produced real UTC
by helper startup, but the driver had already queried time earlier. A generic
early-calendar path now supplies the same host UTC seed plus elapsed uptime
until the native calendar is initialized; valid platform time still wins.
The first attempted early-time boot produced no helper observation. A focused
verbose run of that same compiled candidate subsequently reached the helper:
the original FairPlay driver's **first calendar call received real UTC**, not
zero. Its inner selector-21 status remained **-42402** in three lifetimes and
two sampled exits remained clean. IOAESAccelerator searches still found no
service. Correcting early UTC therefore does not resolve the provider failure.

CoreLocation's independent-queue flag remains experimental: a later real-UTC
round again blocked AppStore's main thread in CoreLocation despite the active
flag being false. Earlier responsive runs do not qualify it as a reliable fix.

The owner subsequently explicitly authorized fast iterations without use28
restoration or full hash audits between rounds. The current tablet is TWRP
with the diagnostic candidate retained, not approved use28. The last iteration
changed only kernel, UTC ADT and menu; addon/trustcache were retained. Existing
stable artifacts/backups remain available. Writes stay limited to the verified
ESP target; watchdog and X910-LOCAL stay enabled. No account credentials used.
Private artifact storage was relocated to another local APFS volume after a
byte-for-byte comparison; original paths resolve through a directory symlink.

### SoftwareAES integrated with caller-supplied keys

The existing local upstream `SoftwareAES` component was located, copied and
compiled with the actual 24A446 arm64e kernel recipe. The iOS-17 header needed
one ABI correction: getAlgorithmName is declared by IOCryptoAccelerator in this
firmware. All **181** compiled virtual slot authentication descriptors then
matched the original. Original protected constructor/destructor aliases were
qualified; ten owned branch adapters and the original metaclass data binding
preserve original Apple code and PAC checks. Normal late OSMetaClass registration
runs behind the experimental `-xa` flag. The reproducible builder and source are
in `scripts/x910_prepare_software_aes27.py` and `diagnostics/software-aes27/`.

Hardware selftests pass AES-128/192/256 CBC known answers, descriptor/raw/in-place
interfaces, bounds and refusal of hardware sources. The service publishes at
stage 4. The first real daemon lookups now find IOAESAccelerator, but the original
provider still returns **-42402**. Four completed operations are selftests; two
real calls are refused. The first two original daemon threads each record
**source selector 2201, encrypt operation 0, kIOReturnUnsupported 0xe00002c7**
inside selector 21, followed by inner status -42402 and clean exit. These are
source/operation identifiers, not key values. No key/IV/data buffer was logged.

The original generic API canonicalizes source-kind bit 31 and uses that bit
around descriptor preparation. A narrowly scoped marked-software-key case was
implemented and tested with the same NIST ciphertext; plain and marked hardware
selectors remain refused. That compatibility improvement does not resolve 2201.

Original AppleS8000AES initializes the key-description table pointer at parent
+0x98 to the static table whose first record names **2201** and root selector
**2000 (UID)**. The table has 13 records of 24 bytes. Original createSpecialKeys
reads each record's root selector and invokes its original AES API to derive the
128-bit special key. Only descriptor identifiers, pointer assignment and control
flow were inspected: seed and derived-key bytes were not read in this capture. The caller-supplied key
mode cannot perform this UID-rooted operation.

The public legacy IOAES interface identifies 0x7d0 as UID and 0x7d1 as UIDPlus;
this is corroborating nomenclature, not a claim that the legacy structure is the
full 24A446 ABI. Apple documents hardware UID roots and non-extractability in
[Platform Security](https://support.apple.com/en-gb/guide/security/sec59b0b31ff/web).
Read-only SM8550 inspection found smcinvoke, qcom_scm and qcom_ice interfaces.
The examined upstream ICE/SCM API concerns wrapped storage keys, not a validated
replacement for this UID-rooted AES contract. No secure-world key operation,
key generation, KeyMint/RPMB operation or Android-data modification was issued.
A legitimate equivalent UID provider has not been established; account credentials
do not supply that missing operation. Native catalogs are still not qualified,
and separate AMS/network/CoreLocation issues are not declared resolved.

Final observed hardware state for these rounds is **TWRP, diagnostic retained**,
per the owner's faster-iteration instruction. No use28 restoration or full hash
sweep was performed between fast candidates. The original stable backup remains
available. Candidate paths and current state are recorded privately in
`CURRENT-HARDWARE.json`; source and reproduction instructions are retained here.

### Local software provider and original daemon readiness

With the owner-authorized `-xu` boot gate, the provider derives selector 2201
from a random, persisted 256-bit local software root and the firmware's fixed
16-byte derivation context. The diagnostic mode uses the same AES primitive.
It exposes creation/load and return status only. The source and offline tests
cover storage validation, the derivation, and refusal of other hardware sources.

Signed-out tests on X910 measured AES operation status **0** and original
FairPlay selector-21 inner status **0**, including a repeat boot that reused the
software root. The original daemon remained alive for about 196 seconds and
its main thread waited in dispatch. The native AMS user-agent probe completed
and the bag reported loaded and unexpired. The helper's separate HTTPS probe
still returned -1009 in a later round. The Apple logo persisted while
SpringBoard and backboardd waited on LaunchServices. Neither storefront,
sign-in, nor content licensing was validated.

## Follow-up: post-IOKit exit and AMS controls

Three further signed-out, sequential hardware rounds tested the post-selector-21
boundary and anonymous network control. Each round independently restored and
verified all five use28 ESP files before any next boot. The final device state
was visually confirmed TWRP, battery 97%, without temporary ESP mounts. The
private evidence root is `~/x910-work/postiokit-20261113/` (0700).

For the first two daemon PIDs reaching a successful selector 21 **in each boot**,
the same thread recorded this complete observed continuation:

1. Successful selector 21 return and diagnostic arming.
2. Normal return from Mach trap 47 (`mach_msg2_trap`), status 0: the trap carrying
   the IOKit call was already in progress when this probe armed.
3. BSD syscall 1 (`exit`) entered.
4. `exit1` requested with encoded exit status 0; the PID's continuation capture
   then closed permanently.

No intervening completed BSD syscall or normal Mach dispatch error was recorded.
This shows an explicit userspace exit request at that point. It does **not**
identify the userspace condition, response semantics or intended blocking
behavior that made the daemon leave. Pure userspace work, fast platform calls
and other uninstrumented paths remain outside this probe. The `exit1` marker
observes the request, not final teardown; the native kernel logs retained later
clean exits as well.

The second and third rounds additionally observed output size metadata around
the unchanged original external-method dispatch. In one complete unsaturated
snapshot, 18 daemon processes each reported:

| Selector | Requested inband output | Reported inband output | Descriptor output |
|---|---:|---:|---:|
| 22 | 4 bytes | 4 bytes | 0 |
| 23 | 4 bytes | 4 bytes | 0 |
| 21 | 552 bytes | 552 bytes | 0 |

No response bytes were read. An unchanged reported capacity does not establish
that every byte was written, that payload contents are valid, or that the
user-client ABI and driver semantics are correct in every respect.

The larger dynamically allocated diagnostic buffer did not saturate: the
second final snapshot held 422 events and the third held 514, both with
`full=0` and `allocation_failed=0`. Publication ordering was strengthened; host
checks cover concurrent slot publication, quota/activation and preserved return
values. The active baseline source and build objects remained unchanged.

### AMSBag and network controls

The anonymous ephemeral-session GET to `https://bag.itunes.apple.com/bag.xml`
initially returned NSURLErrorDomain **-1009**, then later returned **HTTP 200**.
The final controlled round explicitly waited for HTTP 200 **before** opening
Music and App Store. The first two readiness checks were -1009; the third was
200. A final GET after the observation window was also 200. TLS validation and diagnostic identity were unchanged; no cookies or credentials were supplied.

Music still showed **Cargando…** after the observation window with public
connectivity established before launch. An initial App Store attempt showed a
blank view. A late App Store attempt left Home Screen, so that attempt is not
counted as an app-ready or catalog-rendering result. No native catalog success
was established. The helper control does not establish that an app-specific
network policy or signed AMS request would succeed.

The public OSLog metadata collector freezes its bounded ledger and publishes
quality counters **before** asynchronous cancellation. An explicit
`amsdiag-stop` avoids relying on cancellation or timer completion for the final
read. Its first hardware version returned an active, unfinished capture; that
incomplete capture was not used for a missing-completion claim. A host test
extracts the actual finish block and checks that it publishes and returns even
when cancellation blocks.

The closed third capture observed 129,347 stream events and emitted 96 fixed
metadata classifications: 82 XPC mentions, 8 FairPlay/Mescal mentions, 4 other
bag mentions and 2 public bag URL mentions. It retained a quality summary
(bad_header=1, bad_timestamp=0, decode_error=0). **No bag request lifecycle was
reconstructed**: task ordinals/start/end correlation were unavailable in this
window. These counts neither identify an XPC failure nor show which dependency
blocks AMSBag. No raw messages, task hex IDs, PIDs, private log fields or
response payloads were exported.

### Validation and remaining investigation

The copied ARM64e IOUserClient, syscall, Mach dispatcher and exit units compile;
the helper compiles and is locally signed. Control relinking still matches the
original baseline except LC_UUID; prelink closure, missing references, stubs and
early security initialization match r106. Every candidate used the existing
seal and deployed-loader ASan/UBSan structural validation. **22 focused tests
pass**, including metadata redaction, size decoding, LP64 trap-name selection
and blocking-cancellation behavior. No Apple executable or authorization check
was modified. Fixed app preparation targets only exact Music/AppStore names;
no daemon or data/cache clearing is part of that control.

The immediate next boundary is the original caller's handling of selector 21's
reply (including its intended return/blocking contract), plus a directly
correlated original AMSBag preparation/completion observation. An IOReturn of
zero, a preserved size, an XPC mention and an anonymous HTTP 200 are separate
facts. Their combination is not proof of one common root cause. Credentials,
subscriptions, downloads, installation and playback remain untested/unfixed.

## Direct evidence

The first snapshot, before saturation, held 102 events from six daemon PIDs.
Each process completed the same sequence:

| Boundary | Input metadata | Return |
|---|---|---|
| `is_io_service_open_extended` | connect type 0; exact FairPlayIOKit service class | Mach 0, IOKit output 0 |
| `is_io_connect_method` | selector 22 | IOReturn 0 |
| `is_io_connect_method` | selector 23 | IOReturn 0 |
| `is_io_connect_method` | selector 21 | IOReturn 0 |

Thus this snapshot contains **six successful opens and eighteen successful
method returns**. No argument or result buffers were collected. These are
boundary return statuses, not proof that returned payloads, cryptographic
operations, licensing, XPC service readiness or authenticated playback work.

An own-helper control added five events, taking the next snapshot to 107 with
`full=0` and `allocation_failed=0`. That process's `newUserClient` returned
`0xe00002c2`; the open routine returned Mach 0 with that IOKit output. This is
explicitly a different process and is not evidence of an Apple-daemon failure.
No change to permissions or entitlements was made to obtain success.

Later snapshots reached the 128-event capacity and set `full=1`. Their retained
prefix contains seven complete successful open/three-method sequences and the
start of another open. The kernel's existing exit diagnostics retained five
separate daemon exit PIDs, all status 0 / reason namespace 0 / reason code 0.
**One PID matches a complete successful IOKit sequence and a clean kernel exit.**
A second matches an incomplete prefix and a clean exit; no missing calls are
inferred. The earliest six process samples have no retained matching exit row.
PIDs and raw logs remain private on the Mac and are not reproduced here.

Both original apps opened. OBS showed App Store's blank view and Music's empty
Inicio view. Catalog, sign-in, downloads, installation and licensed playback
remain unverified/unfixed. No Apple credentials or license requests were used.

## Source and host qualification

The reviewed code is the actual patched XNU 12377.121.6 tree used locally for
r106. The source-presence auditor previously skipped it because `out` was
excluded; direct probes now find both the downloaded feed and prepared sources.
The source unit was backed up and copied; the active source, baseline objects
and approved artifacts were not overwritten.

- The copied IOUserClient translation unit compiled for ARM64e using its actual
  Xcode compile database; the diagnostic helper compiled and was locally signed.
- The control relink reproduced the original unsealed kernel byte-for-byte
  except its single generated LC_UUID. The candidate replaced only the copied
  IOUserClient object in a private file list and linked successfully.
- Prelink's selected closure, missing references, stub list and early security
  initialization exactly matched r106. Unchanged layout validation passed.
- A static event array initially caused a prelink `__DATA` overlap. That rejected
  candidate never reached hardware. A bounded lazy allocation keeps the
  original `__DATA` segment size and records allocation failure explicitly.
- The candidate addon changed exactly the owned helper entry. All other packed
  entries and every original trust module were preserved; an engineering module
  was appended for the signed helper's actual CodeDirectory hash.
- Existing entry patch/seal and deployed-loader structural validation passed
  (`RESULT PASS owned=1`, ASan/UBSan). Twelve focused host tests pass, including
  return preservation, allocation failure, concurrent publication, saturation,
  read-only access, bundle preservation and redacted result/PID correlation.

See [observer implementation and limitations](../../diagnostics/iokit-observer/README.md).
The generic functions, task checks, MACF/entitlement checks, virtual dispatch,
arguments, cleanup and return values were preserved. No Apple executable was
patched. The first diagnostic allocation and metadata recording perturb timing;
identical timing is not claimed.

## Hardware recovery

A local preparation guard first stopped before ESP writes/boot because its ADT
check ran before copying the file. The check was moved after candidate assembly;
there was **one actual hardware boot**, not a second hardware attempt.

Preflight confirmed a single recovery device, the SM-X910 boot model despite
TWRP's generic product label, battery 100%, exact use28 ESP/local hashes, verified
private backups, sufficient host space, working OBS and recovery tools. Both
synthetic ADT serial fields were parsed and exactly equal to `X910-LOCAL`. The
test menu had the 720-second watchdog and passed the loader argument bounds.

The local round used the existing round/restoration mechanism with extra
fail-closed gates for candidate hashes, individual installer return codes and
all five installed-file readbacks before boot. Its logs and observations remain
private. The primary reboot command did not produce a transport acknowledgment,
and a separate authenticated 7911 rescue connection timed out. Recovery was
subsequently observed after about 374 seconds from boot; the precise cause of
that return is not established. Do not label it a watchdog or panic return.

The existing restorer selected **use28**, reported independent file readbacks,
then RESTORE-DONE and ROUND-DONE. A subsequent independent read-only check
confirmed all five approved ESP hashes. OBS visually confirmed TWRP, battery
97%, and the final mount check found no ESP/temporary mounts. No further boot
was started. Android, Ubuntu and GPT were not written by the diagnostic tools.

Private evidence root: `~/x910-work/iokit-observer-20261113/` (mode 0700).
Native kernel log: the local ipados artifacts folder for this one boot, also
private. No raw kernel logs, Apple binaries, sidecars, identities or credentials
are included in this repository.

## Initial investigation handoff (superseded by follow-up above)

This is the observed-return-success branch of the investigation. Further work
should measure initialization **after** the successful 22/23/21 sequence and
before exit: generic XPC/Mach lifecycle and other real dependencies, without
payloads or changes to checks. Independently track original AMSBag tasks rather
than assuming FairPlay alone causes the blank catalog. Existing Mach-name
registration is still not evidence of an XPC reply.

A future probe needs enough dynamically allocated capacity to avoid the observed
128-event saturation and should retain process lifecycle markers in the same
buffer. Neither buffer saturation nor missing historical exit logs justifies
an absence claim or a change to authorization/cryptographic policy.
