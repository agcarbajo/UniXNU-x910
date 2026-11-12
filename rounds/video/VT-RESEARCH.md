# VideoToolbox decoder plug-in research, iPadOS 27 (24A446, J817 family) — 2026-11-11

Read-only survey of the OS image. Nothing was run on a device. Sources:

- Root FS `/private/tmp/x/osm`; system cryptex `/Volumes/Rave24A446.J817J818J820J821SystemCryptex`
  (dyld shared cache `System/Library/Caches/com.apple.dyld/dyld_shared_cache_arm64e*`, WebKit appex bundles).
- Tools (kept in `~/x910-work/vt-research/`, 54 MB): `di.sh` = Xcode 26.6 `dyld_info -dyld_cache_path <cache> ...`
  (works on any image inside the cache without extracting it); `dsc.py` = own cache reader (VA read, chained-pointer
  decode incl. ptrauth key/discriminator, local symbols from the `.symbols` file, capstone disassembly with stub/string
  annotation); `xref.py`, `scanreg.py`, `strref.py` = call-site / registration / string-reference scanners.
  Nothing was extracted from the cache. All addresses below are unslid cache addresses.

Tags: **VERIFIED (how)** = read from this image; **RECALLED** = general knowledge, not checked here.

---

## 1. Decoders present in this image

### 1.1 On disk

- `/System/Library/VideoDecoders/` on the root FS holds only `AV1SW.metallib` and `AVDFaceTimeGPUAccelerate.metallib`;
  `/System/Library/VideoCodecs/` and `/System/Library/VideoEncoders/` are empty directories. VERIFIED (`ls`).
- There are **no bundles and no Info.plist**: every decoder is a single flat Mach-O whose install name is
  `/System/Library/VideoDecoders/<Name>.videodecoder` (or `/System/Library/VideoCodecs/<Name>.videocodec`), and all of them live
  inside the dyld shared cache. VERIFIED (cache image list, 4654 images, `dyld_info -all_dyld_cache`).

### 1.2 Decoder images in the shared cache

| Image (in cache) | Register export | Codec types registered | `VTIsHardwareAccelerated` | Gate |
|---|---|---|---|---|
| `VideoCodecs/H264SW.videocodec` | `VCPAVCRegisterDecoder` | `avc1` | false | none (dispatch_once, unconditional) |
| `VideoCodecs/VCPHEVC.videocodec` | `VCPHEVCRegisterDecoder` | `hvc1` | false | none (call_once) |
| `VideoDecoders/AV1SW.videodecoder` | `AV1RegisterDecoder` | `av01` | false | none at registration; see 1.4 |
| `VideoDecoders/VCPMP4V.videodecoder` | `VCPMP4VRegister` | `mp4v` | false | none |
| `VideoDecoders/VCH263.videodecoder` | `VCH263Register` | `h263` | false (sets `VTRating` explicitly) | none |
| `VideoDecoders/AVD.videodecoder` | `AVDRegister` | `hvc1`,`qhvc`,+1; `avc1`,`drmi`,`zavc`,`cavc`,+1; `vp09`,`qvp9`; `av01`,`qav1` | true (+`VTIsParavirtualizationAware`) | `AppleAVDCheckPlatform`: `IOServiceMatching("AppleAVD")`, CFNumber property `AVCSupported` (support bits); non-zero result = register nothing |
| `VideoDecoders/H264H8.videodecoder` | `H264H8Register` | `avc1`,`drmi`,`hvc1`,…,`eavc`,`zavc`,`cavc`,`qavc` | true | `AppleD5500CheckPlatform`: `IOServiceMatching("AppleD5500")`, property `HEVCSupported` |
| `VideoDecoders/MP4VH8.videodecoder` | `MP4VH8Register` | `mp4v`,`h263`,`s263` | true | `AppleD5500CheckPlatform` |
| `VideoDecoders/JPEGH1.videodecoder` | `JPEGH1Register` | `jpeg`,`dmb1`,`sjpg` | true (+ParavirtualizationAware) | none at registration; opens `AppleJPEGDriver` in StartSession |
| `VideoDecoders/AppleProResHWDecoder.videodecoder` / `AppleProResSWDecoder.videodecoder` | `ProResDecoderRegister` / `ProResSWDecoderRegister` | `ap4h`,`apch`,… | — | — |

VERIFIED (exports via `dyld_info -exports`; codec types and info keys by disassembling each register function and by
`scanreg.py`, which lists every call to `VTRegisterVideoDecoderWithInfo` with the fourcc loaded before it).
The two "+1" codec types of AVD were not decoded (constant loaded through a callee-saved register).

Linked libraries of a hardware plug-in (JPEGH1): IOSurface, CoreMedia, CoreFoundation, IOKit, CoreVideo, VideoToolbox, libSystem.
VERIFIED (`dyld_info -linked_dylibs`).

Decoders built into VideoToolbox itself (registered in `vtInitializeVideoDecoderRegistry` 0x18eb0d0ac): Dolby Vision wrappers
(`dvh1`,`dav1`,`cdh1`,`qdav`…), `AppleJPEGVideoDecoder`/`JPEGVideoDecoder` (`jpeg`,`dmb1`), `TestIPBVideoDecoder` (`ipb `),
`MuxedAlphaDecoder` (`muxa`,`qmux`), `DepthWrapperDecoder` (`dish`,`deph`), paravirtualized decoders. No H.264/HEVC/VP9/AV1
decoder lives in VideoToolbox. VERIFIED (disassembly outline of that function).

### 1.3 Software H.264 and HEVC: yes

- H.264: `H264SW.videocodec`, registers `avc1` with `{VTIsHardwareAccelerated: false}` unconditionally. HEVC: `VCPHEVC.videocodec`,
  `hvc1`, same. VERIFIED (disassembly of 0x24208bbb4 and 0x24225276c).
- **No software VP9 decoder is registered with VideoToolbox.** The only `vp09` registration in any plug-in is AVD's (hardware).
  VERIFIED (`scanreg.py` over all plug-ins). `libwebrtc.dylib` contains a libvpx-based one that WebKit can register in its own
  process (`webrtc::registerWebKitVP9Decoder()` 0x2b66a0380 = `VTRegisterVideoDecoder('vp09', createWebKitVP9Decoder)`), see section 4.

### 1.4 When VideoToolbox picks software

Selection is `VTSelectAndCreateVideoDecoderInstanceInternal` (0x18e8b60b8) with the filter
`vtFilterRegistryItemByCodecTypeAndVideoDecoderSpecification` (0x18edb0718) and the comparator `vtSortRegistryItemsByRating`
(0x18edb0b5c). All VERIFIED by reading the disassembly.

1. Specification pre-processing (iOS behaviour):
   - spec NULL or `EnableHardwareAcceleratedVideoDecoder` absent → a copy is made and the key is **set to true** (hardware is on by default);
   - key present and == `kCFBooleanFalse` → the key is removed (hardware decoders then fail the required-entry check below);
   - `RequireHardwareAcceleratedVideoDecoder == true` with Enable absent → Enable is set to true.
2. Filter, per registered decoder: `VTCodecType` (CFString or CFArray) must contain the codec; paravirtualization keys; if a
   process-wide allowed-decoder list exists (`VTRestrictVideoDecoders`) the decoder must be in it; a hardware decoder is rejected
   when `VTAvoidHardwareDecoders()` is set (process-wide restriction flag); with `RequireHardware…=true` a non-hardware decoder
   is rejected; a hardware decoder gets the implicit required entry `EnableHardwareAcceleratedVideoDecoder=true`
   (`VTRequiredSpecificationEntries` are compared against the spec by `vtCheckRequiredSpecificationKey`).
   Software `av01` is rejected unless the spec carries `EnableAppleOnlySWAV1=true` (or the spec is NULL).
   `vp09`/`qvp9`: outside the decode server the spec must carry `AllowAlternateDecoderSelection=true`, else −12906.
3. Sort: `IsPreferredInternalPlugin`, then ProWorkflow/ExtensionKit flags, then **`VTRating` descending**, then **hardware before
   software on equal rating**, then `IsAppExclusivePlugin`. `VTRegisterVideoDecoderWithInfo` adds `VTRating=0` when the info
   dictionary has none.
4. The first candidate whose factory succeeds is used. If its `StartSession` then fails, `VTDecompressionSessionCreateWithOptions`
   tears it down and calls the selector again with `startIndex = previous + 1` (0x18eafdef0): **automatic fallback to the next
   decoder, i.e. to H264SW**.

There is **no MobileGestalt or IORegistry test inside the selection**. Software is chosen simply because no hardware decoder
registered itself: on this hardware `AVDRegister` finds no `AppleAVD` service and `H264H8Register` no `AppleD5500`, so `avc1`
has only H264SW. VERIFIED for the code path; consistent with the 2026-11-09 observation in PLAN.md.

Other IOKit name tests found, none in the decode path: `hasVXD.vxdNames` in VideoToolbox (`AppleVXD375/390/393`) and
`FVDUtilsHEVCDecodeSupported.drivers` in MediaToolbox (`AppleD5500`, `AppleAVD`; virtual-display utilities). VERIFIED (data
pointer scan); their callers were not traced.

---

## 2. Discovery, registration and the plug-in ABI

### 2.1 Discovery: a hard-coded list, no directory scan, no plist

`vtLoadVideoDecodersGuts` (0x18ec28508; entered through `VTLoadVideoDecoders` or, when the `com.apple.coremedia`
preference `prefer_internal_codecs` is set, `VTLoadVideoDecodersPreferringInternalBundles`) calls
`vtTryToLoadVideoDecoder(path, symbol)` for a fixed list. `vtTryToLoadVideoDecoder` (0x18ec28730) is exactly
`h = dlopen(path, 4 /*RTLD_LOCAL*/); f = dlsym(h, symbol); if (f) f();` — the register function takes no arguments.
VERIFIED (full disassembly).

The list, in order (path → symbol), with presence in this cache:

| Path | Symbol | In cache |
|---|---|---|
| `/System/Library/VideoCodecs/H264SW.videocodec` | `VCPAVCRegisterDecoder` | yes |
| `/System/Library/VideoDecoders/VCH263.videodecoder` | `VCH263Register` | yes |
| `…/H264H2.videodecoder` | `H264H2Register` | **absent** |
| `…/MP4VH2.videodecoder` | `MP4VH2Register` | **absent** |
| `…/Slim.videodecoder` | `SLIMRegister` | **absent** |
| `…/JPEGH1.videodecoder` | `JPEGH1Register` | yes |
| `…/H264H4.videodecoder` | `H264H4Register` | **absent** |
| `…/MP4VH4.videodecoder` | `MP4VH4Register` | **absent** |
| `…/H264H6.videodecoder` | `H264H6Register` | **absent** |
| `…/MP4VH6.videodecoder` | `MP4VH6Register` | **absent** |
| `…/H264H8.videodecoder` | `H264H8Register` | yes |
| `…/MP4VH8.videodecoder` | `MP4VH8Register` | yes |
| `…/HEVCH8.videodecoder` | `HEVCH8Register` | **absent** |
| `…/H8.videodecoder` | `H8Register` | **absent** |
| `/System/Library/VideoCodecs/VCPHEVC.videocodec` | `VCPHEVCRegisterDecoder` | yes |
| `…/AVD.videodecoder` | `AVDRegister` | yes |
| `…/AVD.videodecoder_ps` | `AVDRegister` | **absent** |
| `…/ExampleIPB.videodecoder` | `ExampleIPBDecoderRegister` | **absent** |
| `…/BritannicusDecoder.videodecoder` | `BritannicusRegister` | **absent** |
| `…/VCPMP4V.videodecoder` | `VCPMP4VRegister` | yes |
| `…/AppleProResSWDecoder.videodecoder` | `ProResSWDecoderRegister` | yes |
| `…/AppleProResHWDecoder.videodecoder` (or `/AppleInternal/Library/VideoCodecs/AppleProResHWDecoder-Dev.videodecoder`) | `ProResDecoderRegister` | yes |
| `…/AV1SW.videodecoder` | `AV1RegisterDecoder` | yes |
| `/AppleInternal/Library/VideoCodecs/yzip.videocodec` | `yzipRegisterDecoder` | absent |

**Consequence: a new decoder must be a file at one of the absent paths exporting the matching symbol** (e.g.
`/System/Library/VideoDecoders/H8.videodecoder` exporting `_H8Register`, or `HEVCH8.videodecoder` / `_HEVCH8Register`).
A file with any other name is never loaded. `/System/Library/Video/Plug-Ins` is scanned only for temporal-filter,
motion-estimation and deghosting processors, not for decoders. VERIFIED (string references).

The registry is per process and is populated lazily (`vtPopulateVideoDecoderRegistry` → `vtInitializeVideoDecoderRegistry`,
FigThreadRunOnce) the first time a process selects a decoder or asks `VTIsHardwareDecodeSupported`. So the list above is
`dlopen`ed in **every** process that touches the registry, not only in the decode daemon. VERIFIED (call graph).

### 2.2 Registration API

- `OSStatus VTRegisterVideoDecoderWithInfo(FourCharCode codecType, CFDictionaryRef info, FactoryFn factory)` (0x18e8b6ac8, exported).
  `VTRegisterVideoDecoder(codecType, factory)` = same with `info = NULL`. VERIFIED.
- Info keys read or written by VideoToolbox (CFString values in brackets): `kVTVideoDecoder_IsHardwareAccelerated`
  ["VTIsHardwareAccelerated"], `kVTVideoDecoderInfo_Rating` ["VTRating", int32; added as 0 if absent],
  "CMClassImplementationID" (optional; ID becomes `<id>.<codec>`, else `com.apple.videotoolbox.videodecoder.anon-N`),
  `kVTVideoDecoder_CodecTypeKey` ["VTCodecType", set by VT], `kVTVideoDecoder_AllowSandboxedDecode` ["VTAllowSandboxedDecode",
  forced false], `kVTVideoDecoderInfo_RequiredSpecificationEntries` ["VTRequiredSpecificationEntries"],
  "VTIsParavirtualizationAware", "VTIsParavirtualized", "VTIsWrapperDecoder", "VTWrapsCodecType", "VTDecoderCapabilities",
  "IsPreferredInternalPlugin", "IsProWorkflowPlugin", "IsExtensionKit", "IsAppExclusivePlugin",
  "VTFactoryFunctionHasSpecificationArgument". The item is stored with `FigRegistryAddItem` under class ID
  `com.apple.videotoolbox.videodecoder`. VERIFIED (disassembly of the register/filter/sort functions).
- Factory: `OSStatus factory(FourCharCode codecType, CFAllocatorRef allocator, VTVideoDecoderRef *outDecoder)`.
  VERIFIED (call site 0x18e8b6800: x0 = codec, x1 = allocator, x2 = out; and `H1JPEGVideoDecoder_CreateInstance`).
  The factory pointer is passed signed `paciza` (IA key, zero discriminator) and called with `blraaz`.

### 2.3 Object and vtable layout (arm64e, with pointer-authentication schema)

Instance creation (identical in JPEGH1, VCH263, AVD): `CMDerivedObjectCreate(allocator, &kVTable, VTVideoDecoderGetClassID(), &obj)`,
then `CMBaseObjectGetDerivedStorage(obj)` for private state. In callbacks:
`CMBaseObjectGetDerivedStorage(VTVideoDecoderGetCMBaseObject(decoder))`. VERIFIED.

Layouts and discriminators, read from the raw chained fixups of `kH1JPEGVideoDecoder*`, `kAppleAVD_H264VideoDecoder*`,
`kParavirtualizedVideoDecoder*`, `kAppleD5500_*`, ProRes, VCH263, TestIPB (all agree), and cross-checked against the
`movk x17,#disc,lsl #48 ; autda/autia` sequences in VideoToolbox's callers. VERIFIED.
All function slots: key IA, address-diversified, discriminator as listed. Class pointers: key DA, address-diversified.

```
VTable (0x18 bytes)
  +0x00  reserved = 0
  +0x08  const CMBaseClass *baseClass                 DA, addr, disc 0xB911
  +0x10  const VTVideoDecoderClass *videoDecoderClass DA, addr, disc 0x2356

CMBaseClass (0x60 bytes)
  +0x00  version = 1
  +0x08  derivedStorageSize            (JPEGH1 0xF8, AVD H264 0x22E8)
  +0x10  equal                         NULL in every decoder
  +0x18  invalidate(CMBaseObjectRef)             disc 0x3AF8
  +0x20  finalize(CMBaseObjectRef)               disc 0x5680
  +0x28  copyDebugDescription(CMBaseObjectRef)   disc 0xF18E
  +0x30  copyProperty(obj, key, allocator, out)  disc 0x9725
  +0x38  setProperty(obj, key, value)            disc 0x2724
  +0x40..+0x58  NULL

VTVideoDecoderClass (0x60 bytes)
  +0x00  version   (1: JPEGH1, VCH263, TestIPB; 2: ProRes, DolbyVision; 4: AVD, D5500, Paravirtualized)
  +0x08  StartSession(decoder, VTVideoDecoderSession session, CMVideoFormatDescriptionRef fmt)          disc 0x7BE9
  +0x10  DecodeFrame(decoder, VTVideoDecoderFrame frame, CMSampleBufferRef sbuf, uint32 decodeFlags,
                     uint32 *infoFlagsOut)                                                               disc 0xAF83
  +0x18  CopySupportedPropertyDictionary(decoder, CFDictionaryRef *out)                                  disc 0x50EB
  +0x20  SetProperties                                                                                   disc 0x2568
  +0x28  CopySerializableProperties                                                                      disc 0xB0F8
  +0x30  CanAcceptFormatDescription(decoder, CMFormatDescriptionRef) -> Boolean                          disc 0x3F3C
  +0x38  FinishDelayedFrames(decoder)                                                                    disc 0xBFC3
  +0x40  StartTileSession                                                                                disc 0x9605
  +0x48  DecodeTile                                                                                      disc 0xBA86
  +0x50  FinishDelayedTiles                                                                              disc 0xECDB
  +0x58  DecodeFrameWithOptions(decoder, frame, sbuf, flags, options, infoFlagsOut)  (used only if version >= 4)  disc 0x7CD3
```

Argument lists of StartSession / DecodeFrame / CopySupportedPropertyDictionary / CanAcceptFormatDescription: VERIFIED from the
C++-mangled ProRes symbols and from VideoToolbox's call sites (`vtDecompressionDuctDecodeSingleFrame` 0x18e8bb1a0–0x18e8bb298,
`VTDecompressionSessionCreateWithOptions` 0x18eafde90). The version test `>= 4` before slot +0x58 is VERIFIED there too.
Argument lists of the slots +0x20, +0x28, +0x38..+0x50 were not decoded (names only). Only StartSession and DecodeFrame are
mandatory: VCH263 has nothing else, not even CopySupportedPropertyDictionary. A missing DecodeFrame gives −12782.

In C for arm64e (RECALLED syntax; values VERIFIED): declare each field with
`__ptrauth(ptrauth_key_asia, 1, 0x7BE9)` etc., class pointers with `__ptrauth(ptrauth_key_asda, 1, 0xB911)`, so that the static
initialisers get the same fixups. A vtable built with plain pointers or with other discriminators traps on the first call.

### 2.4 Session callbacks (exported by VideoToolbox; arguments VERIFIED at JPEGH1's call sites)

- `VTDecoderSessionSetPixelBufferAttributes(session, CFDictionaryRef attrs)` — called in StartSession (and again on a format change).
- `CVPixelBufferPoolRef VTDecoderSessionGetPixelBufferPool(session)` then `CVPixelBufferPoolCreatePixelBuffer(alloc, pool, &pb)`.
- `VTDecoderSessionCreatePixelBuffer(session, frame, &pb)` (and `…WithOptions`) — alternative to the two calls above.
- `VTDecoderSessionEmitDecodedFrame(session, frame, OSStatus status, uint32 infoFlags, CVImageBufferRef pb)` — may be called
  from another thread/queue after DecodeFrame returned (JPEGH1 emits from its IOKit notification queue in `jpeg_asyncDecodeComplete`).
- `VTDecoderSessionCleanUpAfterDecode(session)` — after each emit.
- `CFDictionaryRef VTDecoderSessionGetDestinationPixelBufferAttributes(session)`, `VTDecoderSessionCopyResolvedPixelBufferAttributes`,
  `VTDecoderSessionTrace`, `VTDecoderSessionEmitDecodedMultiImageFrame`, `VTDecoderSessionEmitDecodedTile`,
  `VTDecoderSessionRegisterCustomPixelFormat` also exist (exports).

Contract details not checked here (RECALLED): samples arrive as AVCC (length-prefixed NAL units) with parameter sets in the
format description's `avcC` atom; every input frame token must be emitted exactly once (with an error status or
`kVTDecodeInfo_FrameDropped` if nothing is produced); without the asynchronous flag in `decodeFlags` the frame should be
emitted before DecodeFrame returns.

### 2.5 Templates

- **`JPEGH1.videodecoder`** (12 KB of code, local symbols intact) is the closest template: a hardware decoder over an IOKit user
  client. `__initalizeService`: `IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("AppleJPEGDriver"))` +
  `IORegistryEntryGetProperty("AppleJPEGNumCores")`; `__openDriverConnection`: `IOServiceOpen`; StartSession builds the attributes
  dictionary (`PixelFormatType` array, `Width`, `Height`, `PlaneAlignment`, `BytesPerRowAlignment`, `ExtendedPixelsRight/Bottom`,
  `ExactBytesPerRow`, then `FigCreatePixelBufferAttributesWithIOSurfaceSupport`), calls `VTDecoderSessionSetPixelBufferAttributes`,
  creates an `IONotificationPort` on a dispatch queue and `IOConnectSetNotificationPort`; DecodeFrame takes a buffer from the
  session pool, passes `IOSurfaceGetID()` of input and output surfaces to the kernel with `IOConnectCallStructMethod`
  (`JPEGDeviceInterface_decodeJPEG`), and the completion handler emits the frame. VERIFIED (symbols + call outline).
- `VCH263.videodecoder` is the smallest complete software example (vtable with two methods); `TestIPBVideoDecoder_*` inside
  VideoToolbox is a software example with reordering. VERIFIED (symbols).

---

## 3. Where decoding runs

### 3.1 The rule

`VTDecompressionSessionCreateWithOptions` (0x18eafcbcc), VERIFIED by disassembly:

```
runInProcess = VTShouldRunVideoDecodersInProcess() ? 1 : (options[AllowClientProcessDecode] == true)
isServer     = VTVideoCodecService_ShouldUseSeparateCodecProcessForDecode() ? FigServer_IsVideocodecd()
                                                                            : FigServer_IsServerProcess()
if (isServer || runInProcess)  -> select and instantiate the plug-in in this process
else                           -> VTDecompressionSessionRemoteBridge_Create (remote session)
```

- `VTShouldRunVideoDecodersInProcess`: true if the process has the entitlement `com.apple.videotoolbox.decode-in-process`;
  forced back to false when the feature flag `CoreMedia/MediaplaybackdUseOutOfProcessDecode` is on and the process is mediaplaybackd.
- `ShouldUseSeparateCodecProcessForDecode` = feature flag `CoreMedia/SeparateCodecProcess` (and not a darwinOS product).
- Remote transport: XPC service `com.apple.coremedia.videocodecd.decompressionsession.xpc` (message `cre8` carrying the format
  description, the decoder specification, session options and destination attributes); the MIG variant
  (`com.apple.coremedia.videocodecd.decompressionsession`) is used only with feature flag `CoreMedia/SeparateCodecProcess_MIGDecode`.
- `/System/Library/FeatureFlags/Domain/CoreMedia.plist`: `SeparateCodecProcess = Enabled`, `SeparatePlayerProcess = Enabled`,
  `MediaplaybackdUseOutOfProcessDecode = DevelopmentPhase FeatureComplete`, no `SeparateCodecProcess_MIGDecode` entry.
  VERIFIED (plutil). That FeatureComplete means "on" in a release build is RECALLED.

### 3.2 videocodecd

- `/usr/libexec/videocodecd` (58 KB; imports `VTDecompressionSessionServerStartXPC`, `VTDecompressionSessionServerStart`,
  `VTCompressionSessionServerStart`, `FigCommonMediaProcessInitialization`). VERIFIED.
- `/System/Library/LaunchDaemons/com.apple.videocodecd.plist`: user `mobile`, MachServices
  `com.apple.coremedia.videocodecd.decompressionsession.xpc`, `…decompressionsession`, `…compressionsession`;
  `Disabled` only if `CoreMedia/SeparateCodecProcess` is off. VERIFIED.
- Entitlements (VERIFIED, `codesign -d --entitlements`):
  - sandbox: `com.apple.private.sandbox.profile:embedded = "temporary-sandbox"` (a profile compiled into the Sandbox kext;
    there is no `.sb` file for it in the image, so its file rules could not be read);
  - **IOKit allow-list** `com.apple.security.exception.iokit-user-client-class`: `IOSurfaceAcceleratorClient`,
    `IOSurfaceRootUserClient`, `AppleAVDUserClient`, `AppleAVEUserClient`, `AppleAVE2UserClient`, `AppleProResUserClient`,
    `AppleD5500UserClient`, `AppleVXD393UserClient`, `AppleJPEGDriverUserClient`,
    `AppleVideoToolboxParavirtualizationUserClient`, `AGXDeviceUserClient`, `IOGPUDeviceUserClient`;
  - also `com.apple.videotoolbox.hardwarevideodecoder`, `com.apple.videotoolbox.leghorn`, `com.apple.private.proreshw`,
    read-only preferences `com.apple.coremedia`, `com.apple.corevideo`, `com.apple.VideoProcessing`. The two `videotoolbox.*`
    names do not occur in VideoToolbox, CoreMedia, MediaToolbox or AVD.videodecoder strings (VERIFIED), so they are presumably
    checked by Apple's kernel drivers (RECALLED).
- On Apple's kernel a plug-in instantiated in videocodecd could `IOServiceOpen` a driver only if the **user-client class name**
  were in the list above (the sandbox `iokit-open` filter matches the IOUserClient class; RECALLED semantics).
  **In our port this is settled by the kernel instead**: a service carrying the property `NativeSandboxGrantProcess`
  (comma list of process names, or `*`) can be opened by those sandboxed processes (project fact supplied by the coordinator,
  not checked in this survey). The IOKit question therefore reduces to "which process instantiates the decoder", answered in
  3.3: **`videocodecd`** (and `mediaplaybackd` only if its out-of-process flag were off). The grant covers the driver open
  only; it does not cover loading the plug-in file (see risk 1).

### 3.3 The three clients

- (a) **Safari/WebKit**: media runs in `com.apple.WebKit.GPU`
  (`…SystemCryptex/System/Library/ExtensionKit/Extensions/GPUExtension.appex`). Its entitlements have **no**
  `com.apple.videotoolbox.decode-in-process`; sandbox profile name `com.apple.WebKit.GPU`; it does have
  `com.apple.developer.coremedia.allow-alternate-video-decoder-selection`. VERIFIED. Hence every VTDecompressionSession it
  creates is remote and the plug-in is instantiated in **videocodecd**. (AVSampleBufferDisplayLayer paths go through
  mediaplaybackd's video queue and end in videocodecd as well: RECALLED for the first hop.)
- (b) **AVPlayer / mediaplaybackd**: has `com.apple.videotoolbox.decode-in-process` and an IOKit allow-list of its own
  (includes `AppleAVDUserClient`, `AppleD5500UserClient`, `AppleVXD393UserClient`, `AppleJPEGDriverUserClient`,
  `IOSurfaceRootUserClient`…), but with `MediaplaybackdUseOutOfProcessDecode` on it also remotes to **videocodecd**.
  Other holders of the in-process entitlement found: `cameracaptured`, `continuitycaptured`, `ImageIOXPCService`. VERIFIED (grep
  of the entitlement string over `/usr/libexec`, XPC services).
- (c) Any client that passes the session option `AllowClientProcessDecode = true` decodes in its own process (MediaToolbox
  imports that key; which of its paths set it was not traced).

Net: **videocodecd is the process that must load the plug-in and open the driver.** mediaplaybackd is the second candidate
if the out-of-process flag were off.

---

## 4. WebKit without hardware decoders; what YouTube gets

All VERIFIED by disassembling WebCore/WebKit in the cache unless tagged.

- WebKit never requires hardware for decoding: WebCore/WebKit/libwebrtc reference only
  `kVTVideoDecoderSpecification_EnableHardwareAcceleratedVideoDecoder` (soft-link getter present, none for `Require…`).
  H.264 therefore decodes through VideoToolbox whatever is registered, today H264SW in videocodecd.
- VP9 gate: `WebCore::isVPCodecConfigurationRecordSupported` (0x1a397d334), used by
  `SourceBufferParserWebM::isContentTypeSupported` (MSE `isTypeSupported`), begins with
  `if (!VP9TestingOverrides.swVPDecodersAlwaysEnabled && !vp9HardwareDecoderAvailable()) return false;`
  then accepts profile 0/2, level ≤ 6.0, 8/10 bit. With hardware it returns true; with the software override it additionally
  requires no battery, or AC power, or a large screen (width × height × scale² > 2 211 840).
- `WebCore::vp9HardwareDecoderAvailable()` (0x1a0512030) = cached `VTIsHardwareDecodeSupported('vp09')`
  (`av1HardwareDecoderAvailableInProcess` does the same for `av01`). The value is computed **in the GPU process**
  (`GPUProcess::createGPUConnectionToWebProcess` calls both and hands them to WebContent in the connection info;
  `GPUProcessConnection::didInitialize` installs them).
- `VTIsHardwareDecodeSupported(codec)` (0x18eb0188c): builds `{RequireHardwareAcceleratedVideoDecoder: true}` (plus
  `AllowAlternateDecoderSelection: true` for `vp09` when the process is a media server or passes
  `VTIsVP9DecodeEnabledForCurrentProcess`), calls `VTSelectAndCreateVideoDecoderInstance(codec, alloc, spec, NULL)` and
  returns true for result 0 or −12913. With a NULL out-pointer the selector only checks that the filtered list is non-empty:
  **no decoder is instantiated and no driver is opened**. It consults nothing but the calling process's registry, i.e. whether
  some plug-in registered that codec with `VTIsHardwareAccelerated = true`.
- `VTIsVP9DecodeEnabledForCurrentProcess` = `gVP9DecoderIsAllowed` (set by
  `VTRegisterSupplementalVideoDecoderIfAvailable('vp09')`, which WebKit calls from `registerSupplementalVP9Decoder()` when the
  preference `VP9DecoderEnabled` is on) AND entitlement `com.apple.developer.coremedia.allow-alternate-video-decoder-selection`
  (the GPU process has it).
- Software VP9 in WebKit: `GPUProcess::updateGPUProcessPreferences` (0x19cbaf0ec) calls `registerWebKitVP9Decoder()` only if
  `shouldEnableSWVP9Decoder()` = `swVPDecodersAlwaysEnabled || (!vp9HardwareDecoderAvailable() && !systemHasBattery())`.
  A tablet with a battery never registers it by default (internal debug preference "Always enable VPx software decoders").
- **YouTube in Safari on this tablet gets H.264 (avc1)**: `vp09` is reported unsupported because no hardware VP9 decoder is
  registered, and AV1 likewise depends on `s_av1HardwareDecoderAvailable`. Matches the 2026-11-09 observation.
- If a plug-in registers `vp09`/`av01` as hardware **and the GPU process can load that plug-in**, the answers flip and YouTube
  can offer VP9/AV1. For that the plug-in file must be loadable under the `com.apple.WebKit.GPU` sandbox (file read +
  executable mapping of `/System/Library/VideoDecoders/…`); that profile is compiled, not readable here. Not needed for H.264.
- Related: `codecsMeetHardwareDecodeRequirements` also calls `VTIsHardwareDecodeSupported` for content types listed in the
  WebKit setting `MediaContentTypesRequiringHardwareSupport` (default value not found in the binary strings; RECALLED that it
  concerns HEVC-class types). MediaToolbox imports `VTIsHardwareDecodeSupported`, `VTCopyVP9DecoderCapabilitiesDictionary`
  and `VTSelectAndCreateVideoDecoderInstance` too; VideoToolbox's capability dictionaries are derived from the registry
  (`vtIsHardwareCodecAvailable`) plus `FigCreateModelSpecificPropertyList` and embedded tables.
- `VTRestrictVideoDecoders` (flags + allowed codec list, process-wide) is called by the WebContent process at start; it does not
  affect the GPU process or videocodecd.

---

## 5. Pixel formats and the buffer path

- H264SW emits `420v` / `420f` (constants next to its `VTDecoderSessionSetPixelBufferAttributes` call; `a2vy` also appears).
  JPEGH1 offers `420f` / `444f`. AVD's `createPixelFormatList` offers, for 8-bit 4:2:0, uncompressed `420f` alongside the
  compressed AGX formats `&8f0` / `&8v2` (and `[8f0`/`[8v2`), and for 10-bit `x420`/`xf20`/`&xf0`/`&xv2`…; the compressed ones are
  chosen only when the resolved destination attributes allow it (`InitPixelBufferCompressionSupported` vs
  `InitDisplayPixelBufferCompressionNotSupported`, `GetIOSurfaceTypeFromSessionPixelBufferAttributes`). VERIFIED (fourcc scan).
  So plain bi-planar `420v`/`420f` (NV12 layout) is a normal decoder output on this OS.
- Every decoder in the image, hardware or software, follows the same path: `VTDecoderSessionSetPixelBufferAttributes` once,
  then per frame a buffer from `VTDecoderSessionGetPixelBufferPool` (or `VTDecoderSessionCreatePixelBuffer`), then emit.
  The hardware ones pass `IOSurfaceGetID(CVPixelBufferGetIOSurface(pb))` to the kernel, which looks the surface up
  (AVD: `BufferPool::getBuffer`, `IOSurfaceLookup`; JPEGH1 as in 2.5). VERIFIED (xref scan).
- VideoToolbox does not insist that the emitted buffer comes from its pool: on emit,
  `vtDecompressionSessionCreateDestinationImageBufferForEmittedFrameIfNecessary` (0x18eb04888) tests
  `CVPixelBufferIsCompatibleWithAttributes(emitted, destinationAttributes)` and colour compatibility; if incompatible it takes a
  buffer from its own pool and runs a `VTPixelTransferSession` (a per-frame conversion/copy). VERIFIED.
  In practice the frame must still be an **IOSurface-backed** CVPixelBuffer compatible with the client's attributes, because it
  is handed from videocodecd to the client process by surface (RECALLED for the XPC hand-off; the server code uses
  pixel-buffer "memory origin/recipient" objects). Memory "we own" that is not an IOSurface cannot be emitted without a copy.
- The pool layout can be shaped by the decoder through the attributes it sets (JPEGH1 and AVD both set
  `BytesPerRowAlignment`, `PlaneAlignment`, `ExtendedPixelsRight/Bottom`; JPEGH1 also `ExactBytesPerRow`; AVD adds
  `IOSurfaceProperties` and `PreferRealTimeCacheModeIfEveryoneDoes`). That is the handle for making pool surfaces match the
  video core's NV12 stride/scanline alignment so the firmware can write into them directly. VERIFIED that the keys are used;
  that CoreVideo then yields exactly the Iris linear-NV12 layout is untested.

---

## Recommended minimal plan (H.264 first)

1. **Kernel**: the Iris driver publishes an IOService under a name of our own with the property
   **`NativeSandboxGrantProcess = "videocodecd,mediaplaybackd"`** (videocodecd is the one that matters; mediaplaybackd covers
   the in-process case of 3.1). Do not name the service `AppleAVD`, `AppleD5500`, `AppleJPEGDriver` or `AppleVXD375/390/393`:
   Apple's plug-ins match the first three by name and VideoToolbox's `hasVXD` tests the last three (effect of a positive
   `hasVXD` not traced). If the grant property were ever unavailable, the entitlement-only fallback is to name the IOUserClient
   subclass `AppleVXD393UserClient`, which is in both daemons' allow-lists and which no plug-in in this image opens (H264H8
   mentions VXD393 only in log strings; VERIFIED).
   Methods: open session(codec, width, height), queue bitstream, queue output surface by IOSurface ID, async
   completion through a notification port, flush, close. First version: decode into driver memory and copy NV12 into the
   locked pool surface in the plug-in (about 3 MB per 1080p frame); second version: map the pool IOSurface for the video core.
2. **Plug-in**: one arm64e Mach-O bundle installed through the addon union as
   **`/System/Library/VideoDecoders/H8.videodecoder`** exporting **`_H8Register`** (any other absent slot of table 2.1 works
   the same). `H8Register()`: if the driver service is absent (`IOServiceGetMatchingService`) register nothing; else
   `VTRegisterVideoDecoderWithInfo('avc1', {VTIsHardwareAccelerated: true, VTRating: 0 or higher}, factory)`.
   Factory + vtable exactly as 2.3 (version 1; StartSession, DecodeFrame, CopySupportedPropertyDictionary,
   plus CanAcceptFormatDescription / FinishDelayedFrames once reordering is handled), modelled on JPEGH1.
   StartSession: check profile/level/size and **return an error for anything the core cannot do** (VideoToolbox then falls back
   to H264SW by itself); set attributes `{PixelFormatType: ['420v','420f'], Width, Height, alignments, IOSurface support}`;
   `IOServiceOpen`. DecodeFrame: convert AVCC to Annex-B, take a pool buffer, submit, emit from the completion queue,
   `VTDecoderSessionCleanUpAfterDecode`. Link against VideoToolbox/CoreMedia/CoreVideo/IOKit/IOSurface; the plug-in SPI has no
   SDK headers, so declare the prototypes locally. Ad hoc sign and add to the owner trust cache as for the Metal plug-in.
3. **Processes**: only **videocodecd** has to load the file and open the driver for Safari and AVPlayer H.264 (so the grant
   list needs no WebKit process). Verify on the
   tablet in this order: plug-in mapped in videocodecd (helper `vmmap`-style listing or a log line from `H8Register`); a sandbox
   or AMFI denial in the kernel log if not; `IOServiceOpen` result; first frame.
4. **Later**: HEVC (`hvc1`), then `vp09`/`av01`. For VP9/AV1 to be offered to YouTube the same file must also load inside
   `com.apple.WebKit.GPU` (registration only; decode still happens in videocodecd), and for VP9 the spec/entitlement chain of
   section 4 applies (already satisfied by the GPU process).

### Open risks, in order

1. **Loading a non-cache file inside videocodecd.** On Apple hardware every path in the loader list resolves inside the shared
   cache; an on-disk `H8.videodecoder` needs (a) the `temporary-sandbox` profile to allow reading and executable-mapping a file
   under `/System/Library/VideoDecoders` and (b) AMFI/library validation to accept it (trust cache). (a) could not be read from
   the image (the directory does hold two `.metallib` files that decoders read, which suggests read access, but executable
   mapping is a separate rule). `NativeSandboxGrantProcess` solves the driver open, not this. If the mapping is denied, the
   fallbacks are a kernel-side grant for that path, or shipping the plug-in code in a file the profile already allows.
2. **Stateful firmware vs. VideoToolbox's frame contract.** Iris reorders internally and returns frames in display order with
   delay; VideoToolbox hands one frame token per sample and expects each token back. The token must travel with the bitstream
   buffer (timestamp/cookie), FinishDelayedFrames must drain, and decode-order output or zero display delay should be
   requested from the firmware if available (RECALLED; needs a test stream with B-frames).
3. arm64e pointer-authentication schema of the vtables (values are verified, the build must reproduce them exactly).
4. Pool surface layout vs. the core's NV12 alignment (only matters for the zero-copy step).
5. The GPU-process sandbox, only for the VP9/AV1 step.
