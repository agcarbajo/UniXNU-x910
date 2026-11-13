# Original fairplayd.A2: successful IOKit calls followed by exit(0)

On 2026-11-13 a single signed-out SM-X910 hardware boot measured the original
`fairplayd.A2` at the port's actual XNU IOKit server boundaries. **An IOKit open
failure is not the cause of termination in the PID-matched execution observed.**
The reason for termination and the blank native catalogs remain unresolved.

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

## Next investigation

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
