# X910 iPadOS 27 bring-up

This isolated format-2 device profile targets the Samsung Galaxy Tab S9 Ultra
SM-X910 and iPad Pro 13-inch `iPad17,3` iPadOS 27.0.1 build 24A446.

The first configuration builds a **source-only arm64e diagnostic kernel**.
It deliberately has no UFS, Data, GPU or touch activation and is not an
installable operating-system image. It does not inherit sheng partition
geometry, display carveouts, Novatek touch wiring, or Qualcomm firmware.

Priority after PAC and native entry qualification: X910 Goodix GT9916 touch,
WCN7850 Wi-Fi, Adreno 740 GPU and PMIC buttons, followed by power and audio.
The already verified iPadOS 17 port supplies board evidence, not ABI assumptions.

From the separate `sources/UniXNU-ipados27` checkout:

```sh
python3 unixnu defconfig x910_ipados27_minimal_defconfig -D ../../device-x910-ipados27 --os 27
python3 unixnu status -D ../../device-x910-ipados27 --os 27 --json
python3 unixnu build kernel -D ../../device-x910-ipados27 --os 27 --skip-prelink
```

The macOS CI builds only public source code and retains its native kernel and
diagnostics. It does not upload Apple images, caches, keys or firmware.
Local Apple inputs are verified separately with `tools/ipados27/fetch_inputs.py`
and the AEA decoder; neither operation writes to the tablet.

No deployment command is included. Keep existing Android, Ubuntu, GPT and Data
intact until the dedicated X910 root-layout and readback path is integrated.
