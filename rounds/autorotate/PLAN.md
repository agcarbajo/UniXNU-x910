# Auto-rotation and Bluetooth — implementation plan (2026-11-08)

Owner's goal: rotation and BT usable from iPadOS as on a real iPad. Research facts: FACTS.md (rotation), ../bt/ (BT strings), memory
note x910-bt-rotation-research. Inputs copied: x910-payload/sensors-hexfs (HexagonFS tree from the Ubuntu hardware .deb, 184 files),
x910-payload/bt-fw (qca/hmtbtfw20.tlv, hmtnv20.b21). Linux references: ../bt/linux (fastrpc.c, btqca.c, hci_qca.c, qcom_geni_serial.c,
gcc-sm8550.c, clk-rcg2.c); hexagonrpc/ (linux-msm/hexagonrpc master: listener, apps_std, remotectl).

## Rotation (kernel, package/X910FastRpc.cpp)
- R1 (kernel r59, x910-fastrpc=1/2): GLINK "fastrpcglink-apps-dsp" (DSP opens it), SMMU bypass for 0x1003/0x1083/0x1063 (same bank as
  audio's 0x1001/0x1081/0x1061; translating contexts reset the board), invoke buffer at X910UfsDma+0x22000 (56 KiB free; Device memory:
  32-bit volatile stores only), INIT_ATTACH(handle 1, sc 0x00010000, ctx 0x12, pid 0) with tgid; DSP addresses = pa | 3 << 32.
  Read: [fastrpc] st=6 ret=0 → attached. [qrtr] services list: does 190 appear?
- R2: listener in the kernel (hexagonrpcd's job): remotectl open "adsp_listener" (handle 0 method open), adsp_listener init2, then the
  next2 loop serving apps_std (fopen/fread/fclose/fseek/stat/opendir/readdir: rpcd's apps_std.c) from a HexagonFS tree shipped in the
  addon (x910-payload/sensors-hexfs under /private/var/ngpu/hexfs or the ESP), plus apps_mem if asked. Also adsp_default_listener
  register (rpcd.c register_fastrpc_listener). Registry must stay writable (sensors/registry) and dates normalised (Ubuntu trap).
- R3: SSC client over QRTR to service 0x190: SUID lookup (msg 512/768), enable accel stream (513), decode measurements (1025);
  protobuf by hand (libssc). Publish gravity (mount matrix x=-y, y=+x).
- R4: orientation into iPadOS: first the helper path (BKSHIDServicesSetDeviceOrientationForAutomation with hysteresis, honour the
  rotation lock; stop holdOrientation), later a native HID accelerometer service (0xff00, 3) for locationd.
- Rails: L1B 1.8 V and L16B 3.0 V must stay on (sensors PD watchdog otherwise) — check they are on in our boots before R2.

## Bluetooth (kernel, package/X910Bluetooth.cpp)
- B1 (kernel r59, x910-bt=1 read only / =2): QUP2 SE6 UART at 0x898000, RCG 0x1e760 → 7.3728 MHz, pins 76-79 func 1, BT_EN 81, FIFO
  mode 115200 8N1 CTS/RTS; sends EDL version request (01 00 fc 01 19) and HCI Read Local Version; [bt] row shows bytes.
- B2: rampatch download (EDL_PATCH_TLV_REQ 0x1e segments, hmtbtfw20.tlv) and NVM (hmtnv20.b21), baud switch to 3.2 Mbaud (VSC 0xfc48,
  RCG 51.2 MHz), BD address set (NVM address is null), HCI reset.
- B3: expose an H4 transport to iPadOS (/dev/uart.bluetooth or a device-tree bluetooth node with transport-encoding) and decide how
  bluetoothd/BlueTool accept a non-Broadcom chip (vendor command shim vs bluetoothd patch). Long, risky; scope with the owner.

## Test menu needs
- ADSP running: the use-entry args that start it (x910-audio=1 path; check sheng-adsp=2, x910-adsp-prefetch=1, x910-adsp-delay=90) and
  log-audio=1 for the [bt]/[fastrpc]/[qrtr] rows. Keep args <= 1023 bytes.
