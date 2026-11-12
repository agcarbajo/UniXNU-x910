# Auto-rotation on SM-X910 / iPadOS 27: status (2026-11-10 11:35)

The accelerometer reaches iPadOS. Round rot14 streamed ~26 samples/s. The use23t boot started the whole chain by itself and
kept landscape (orientation 4) while the tablet lay flat.

## Chain

1. **Kernel X910FastRpc.cpp (r79)**
   - x910-fastrpc=2 sets up GLINK `fastrpcglink-apps-dsp` and SMMU bypass for 0x1003/0x1083/0x1063.
   - It then sends INIT_ATTACH to the sensors PD (pd 2, tgid 4910).
   - **Before the attach**, `sensorRails()` votes PM8550B `ldob1` at 1800 mV and `ldob16` at 3000 mV through RPMh, on TCS 2.
     - The vote uses AudioProbe's `x910_rpmh_ldo_on` and shares a lock with micRail.
     - The limits come from Samsung's own regulators, read in TWRP: ldob1 is fixed at 1.8 V; ldob16 accepts 1.8–3.0 V.
     - Without the rails, the PD dies with `sns_thread_manager.c:471 ... SNS_SEE_I_0 exceeded processing time`.
   - `kern.x910_fastrpc` (root) is FASTRPC_IOCTL_INVOKE.
     - The waiter is woken by the answer (r76: thread_wakeup), about 0.19 ms per call.
     - IOSleep(1) polling had cost about 30 ms per call.
   - `kern.x910_ssc` (root) sends one QMI message to the sensors' service 0x190 from our QRTR client port 0x4910, or pops one
     reply. The pop uses a heap ring of 16 x 2 KB; a static ring broke the prelink with "__DATA overlaps".
   - IODeviceTree:/chosen publishes x910-fastrpc-stats, x910-qrtr-stats/-text, x910-ssc-stats, x910-servloc-text and
     x910-sensor-rails.
2. **ShengQrtr.c / QcomQrtr.c**
   - The locator answers `tms/servreg` for adsp root/sensor/audio and cdsp root, as the device's pd-mapper files list it
     (apnhlos image/*.jsn).
   - Locator requests are logged, including the PFR (msg 0x24) failure reasons.
   - RESUME_TX goes from the receiving port to the sender's node and port, as Linux does. Without that, only 5 reports arrived.
3. **hexagonrpcd (iOS port, ~/x910-work/rpcd-ios)**
   - Source: linux-msm/hexagonrpc da7a374.
   - A shim turns the ioctls into the sysctl.
   - It keeps serving after errors and fetches large input buffers (adsp_listener get_in_bufs2).
   - Writes go only to persist/sensors/registry.
   - **stat reports each config file's time as recorded in sns_reg_config.** Otherwise the DSP rebuilds its registry at every
     boot. That was the "dates normalised" trap.
   - It is shipped as /usr/libexec/hexagonrpcd, with the HexagonFS tree at /private/var/ngpu/hexfs (addon prefix `hexfs`).
4. **Helper**
   - `ssc SECONDS RATE TYPE` is libssc's protocol: QMI 0x20 with a protobuf in TLV 1; reports arrive as 0x22.
     - SUID lookup: 512 -> 768.
     - Enable 513, events 1025, disable 10.
   - `autorot SECONDS` maps gravity to BKSHIDServicesSetDeviceOrientationForAutomation.
   - With etc/x910/autorot, `autorotBoot` runs everything at boot: it waits for kern.x910_ssc, starts hexagonrpcd, and keeps
     autorot running at 10 Hz.
   - It starts from orientation 4 and holds it while flat; the boot hold steps aside meanwhile.
   - `autorotflip N` (gest23) flips the sense and is saved to Logs/x910-autorot-flip: bit 0 swaps left/right, bit 1 swaps
     portrait/upside down.

## Not verified yet

- Left/right sense with a physical rotation. The mapping follows iio-sensor-proxy on Ubuntu: dx = g[1], dy = -g[0];
  dx > 0 -> 3, dx < 0 -> 4, dy < 0 -> 1. If it is inverted, `autorotflip 1` fixes it without a rebuild.
- The system rotation lock. It should work: SpringBoard applies the lock to the interface orientation.
- Dock drag to windows: parked. The render-server snapshot problem is in ../../memory notes.

## Use state

- use23 candidate: `x910-payload/use23k` = r79 + menu v178 (v175 entry 1 + x910-fastrpc=2) + ADT bl13 + addon use23a.
  - use23a is the use21a recipe plus hexagonrpcd, HexagonFS and helper gest23 with etc/x910/autorot.
- restore-use2.sh prefers it only once `use23k/APPROVED` exists (the owner's OK). The default is still use22.

## Native path (CoreMotion), 2026-11-10 13:00

- Helper gest24 `hidaccel` publishes a user-space HID virtual service shaped like an iPad accelerometer (0xff00/3) and fills it
  with the SSC samples in G. The event system opens it ("DeviceOpenedByEventSystem = 1", BatchInterval) and takes the events.
- CoreMotion reports no accelerometer because **locationd never runs**: sheng-lite disabled it during bring-up.
  - r80's x910-locationd=1 does not help. The kernel writes the launchd policy before Data is mounted.
  - launchd keeps its own disabled.plist on Data, which still lists com.apple.locationd.
- Next step, with the owner's OK: drop com.apple.locationd from Data's
  /private/var/db/com.apple.xpc.launchd/disabled.plist, then retest `hidaccel` + `cmaccel`, and check the system for the old XPC
  wait cycle (identityservicesd stays disabled).

## 90-degree fix (use25, 2026-11-10 17:00)

- The owner reported, with use24: rotation follows the device and the rotation lock works, but the UI is always turned 90° to the left.
- Helper gest28 turns the computed orientation one step back along the clockwise cycle 1 → 4 → 2 → 3 (`gAutorotTurn = 3`).
  - The remote command `autorotturn N` (saved in Logs/x910-autorot-turn) adjusts it without a rebuild.
  - If the result is still wrong, try 1 (the opposite quarter turn) or 2.
- Not re-verified physically yet.
