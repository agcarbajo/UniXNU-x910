# SoftwareAES on 24A446

The upstream `SoftwareAES` implementation performs genuine AES-CBC for caller-supplied keys. This isolated adaptation has passed its runtime AES-128/192/256, descriptor, raw-buffer, in-place, bounds and hardware-key-refusal selftests on X910. The provider does not supply hardware UID or GID keys. The optional local software root described below is scoped to signed-out diagnostics.

The original 24A446 crypto parent declares `getAlgorithmName`; the adapted header reflects that hierarchy. All 181 compiled virtual slots match the original ARM64e authentication metadata. Original constructors, destructor, inherited methods and metaclass are reached through qualified bindings. No original Apple instructions or authentication checks are patched.

`PortStart.h` uses normal OSMetaClass registration after the original crypto family loads and publishes only after selftests pass. The experimental `-xa` switch enables caller-supplied keys. The separate `-xu` switch enables the local software root. Request metadata contains source and operation selectors, a fixed caller class for the last refusal, and status. It never includes keys, IVs or data buffers. `observer.h` attributes requests to two original daemon IOKit threads. The marked software-key case is normalized as in the original API. Hardware and special source kinds stay unsupported in the default caller-supplied key mode.

Build in isolation:

```sh
python3 scripts/x910_prepare_software_aes27.py \
  --unixnu /path/to/UniXNU \
  --compile-db /path/to/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json \
  --reference /path/to/24A446/kernelcache.decompressed \
  --objcopy /path/to/llvm-objcopy \
  --out /new/isolated/output
```

The report lists five owned objects for the candidate-only `--additional-object` inputs of `x910_relink_iokit_observer.py`. Build the copied exec unit with `x910_prepare_preinit_observer.py --software-aes`; it preserves the calendar/queue diagnostic integration and calls the flag-gated late start. Include the original IOCryptoAcceleratorFamily closure. Existing profiles and source objects are not modified.

On 24A446 the original FairPlay driver requests key source **2201**, derived
from hardware root selector **2000**. With `-xa` this returns unsupported and
the selector-21 inner status is **-42402**. In the explicit `-xu` experiment,
a 256-bit root generated on the tablet derives the local 2201 key using AES
and the fixed context in the original firmware descriptor. The root lives
in a root-owned 0600 file on the port's Data volume. An invalid existing file
fails closed. The build carries fixed contexts and no device key material.

On the Galaxy Tab S9 Ultra, both first creation and reuse on a later boot
passed the provider selftests. The original 2201 request and selector-21
inner status returned **0**, and `fairplayd.A2` remained alive waiting for
events. The native AMS user-agent probe completed and found a loaded bag.
The local root has no hardware-backed key protection. The hardware round
tested signed-out startup only. Apple account sign-in, license validation,
protected playback and the native storefronts are still unqualified.

The 24A446 signed-out experiment also covers source **2204** using the second
firmware context and the same local root. Two calls completed in the live
test before launching the apps. Both storefronts still failed to obtain
Mescal signatures. Completion of a local AES request does not qualify
an Apple signing session.
