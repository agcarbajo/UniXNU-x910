# Auto-rotation on SM-X910 / iPadOS 27 — verified facts (research agent, 2026-11-07 ~05:50)
[V] verified in a file/source, [I] inferred.

## Sensor and bus
- [V] Accel+gyro = ST LSM6DSO. Samsung configs kailua_lsm6dso_0_0.json / lsm6dso_0.json in the Ubuntu port package
  work/followup-20261018/ubuntu-gts9u-hardware_1.4.0-4_arm64.deb (DISCO LOCAL, Ubuntu-26.04-galaxy-companion); ADSP firmware has
  sns_lsm6dso_sensor.c / lsm6dso_fifo.c.
- [V] lsm6dso_0_platform.config: bus_type=3 bus_instance=1 slave 0x6B i3c_address 0x0A, 400-12500 kHz, dri_irq 0x780049 (chip pin,
  trigger 3), rail /pmic/client/sensor_vddio, ODR 20-833 Hz, orient x=-y y=+x z=+z. [I] bus_type 3 = I3C on the sensor DSP's bus.
- [V] No AP-side DT node (sm8550-samsung-gts9uwifi.dts). Samsung kernel reaches it only via DSP messages (drivers/adsp_factory).
- [V] DTS keeps PM8550B L1B (1.8 V) and L16B (3.0 V) always on ("sensors PD watchdog" otherwise).

## Ubuntu (works: rotation solved, 9.76 m/s² on Z flat)
- [V] /dev/fastrpc-adsp -> hexagonrpcd -f /dev/fastrpc-adsp -d adsp -s -R /usr/share/qcom/sm8550/Samsung/gts9uwifi -> libssc 0.4.4 ->
  iio-sensor-proxy 3.9 (ssc-accel). Mount matrix ACCEL_MOUNT_MATRIX=0,1,0;-1,0,0;0,0,1 (61-gts9u-sensor-mount-matrix.rules).

## SSC path
- [V] Sensors run on the ADSP sensor PD msm/adsp/sensor_pd, instance 74 (adsps.jsn); no SLPI on SM8550. ShengQrtr.c lists the PD.
- [V] Attach: GLINK channel fastrpcglink-apps-dsp, FASTRPC_IOCTL_INIT_ATTACH_SNS (PD 2, SENSORS_PD; Linux drivers/misc/fastrpc.c);
  DTS fastrpc compute-cb@3..7, SMMU streams 0x1003+ (mask 0x80), 0x1063+. hexagonrpcd serves the DSP's reverse file calls (apps_std)
  from the HexagonFS root.
- [V] Sensor client: QMI service 0x190 (400) over QRTR (libqmi qmi-service-ssc.json): request 0x20 (TLV 0x01 protobuf, TLV 0x10 report
  type), indications 0x21/0x22 (TLV 0x01 client id, TLV 0x02 data). Protobuf (libssc): SUID lookup sensor 0xABABABABABABABAB both halves,
  msg 512 lookup req / 768 answer, 513 enable stream, 10 disable, 1025 measurement.
- [V] Our [qrtr] row has no 190: service (sensor PD not started).
- [V] HexagonFS files: dsp/adsp/libsns_{device_mode,direct_channel,dynamic_loader,remote_proc_state}_skel.so, sns_tppe.so;
  sensors/config/*.json (37); sensors/registry/* (incl. empty sensors_registry, sns_reg_config); sensors/sns_reg.conf, sns_reg_version;
  socinfo/{hw_platform=MTP, soc_id=519, platform_subtype, platform_subtype_id, platform_version}; adsps.jsn.

## iPadOS 24A446
- [V] backboardd BKOrientationManager takes orientation from CoreMotion CMDeviceOrientationManager ("Updating device orientation from
  CoreMotion to: ...").
- [V] locationd computes it: CLOrientationNotifier, CLOrientationDetector::calcOrientation, fed by CLAccelerometer::onAccelerometerIohidEvent.
- [V] locationd CLAccelerometer::openHidDevice ~0x10023f3d0: HID spec (0xff00, 3) = AppleVendor page, accelerometer usage, at 0x101bd5100,
  matcher 0x101828f88, optional LocationID (user default IMULocationID, else 0x69304d52 when platform bit 38 set, 0x100a69200).
  [I] matching keys PrimaryUsagePage/PrimaryUsage (+LocationID).
- [V] IOHIDFamily: Primary usage pair = first DeviceUsagePairs entry; IOHIDEventDriver parses Sensor-page (0x20) AccelerationAxisX/Y/Z,
  builds accelerometerEvent, publishes SupportsAccelEvents, handles ReportInterval.
- Fallback already in place: helper BKSHIDServicesSetDeviceOrientationForAutomation (rot1-rot3).

## Implied work (my summary)
1. Kernel fastrpc over GLINK fastrpcglink-apps-dsp + attach SENSORS_PD + a reverse-RPC (apps_std) file server for the HexagonFS tree.
2. QMI 0x190 client: SUID lookup "accel", enable stream, decode protobuf samples (hand-rolled varint/fixed decoding).
3. Orientation: either a kernel HID service with usage pair (0xff00,3) for locationd, or samples exposed to the helper, which calls the
   BKS orientation SPI with hysteresis (simplest first).
