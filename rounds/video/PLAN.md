# X910 iPadOS 27: hardware video decode (plan, 2026-11-11)

Owner's goal: videos play smoothly system-wide and in Safari; today they are decoded in software.

## What iPadOS 27 has (24A446 shared cache)

- Decoders registered with VideoToolbox: `AVD.videodecoder` (Apple's hardware decoder, needs the AppleAVD kext and hardware: not
  usable here), `H264H8`, `JPEGH1`, `MP4VH8` (older hardware paths), `AV1SW.videodecoder`, `VCH263`, `VCPMP4V`; codecs
  `H264SW.videocodec` (software H.264), `VCPHEVC.videocodec` (software HEVC), `ave.videoencoder`.
- No software VP9 decoder: YouTube in Safari serves avc1 (seen 2026-11-09: H.264 1080p24 decoded by videocodecd in software).

## Step 0 (first thing with the tablet): measure before building

The night of 2026-11-11 removed 3-5 cores of idle CPU burn (audiomxd/launchd/logd loop) and initialised the Edge scheduler; software
H.264 1080p may already play well. Measure in a use27 boot:

1. Safari on a 1080p H.264 page (YouTube watch URL, tap play: landscape ~0.52,0.47) and a local MP4 through the Files/Photos player.
2. Helper `top 8 25` while playing: videocodecd / com.apple.WebKit.GPU / WebContent / backboardd shares; `mem 12`.
3. Frame cadence of the compositor (rounds/prof/report.py on a traced boot) and the Turnip pass list: a 420v/420f IOSurface layer
   should be sampled directly (two-plane path in the translator), not shadow-copied per frame.
4. If videocodecd is the bound: it is a single process; check how many threads decode (sshot videocodecd).

Decide from that whether the bottleneck is the decoder (then hardware decode pays) or the path around it (copies, memory, jetsam).

## Hardware path (SM8550 "Iris" video core)

Kernel (new driver, built like AdspProbe/WifiProbe from existing pieces):

- Firmware: Samsung's `vpu30_4v.mbn` (vendor partition, read-only source) through QcomMdt + SCM PAS (id 9), as the ADSP load.
- Power and clocks: videocc (mvs0c, mvs0), GDSCs, RPMh/ICC votes; SMMU stream IDs of the video node (sm8550.dtsi `video-codec@aa00000`).
- HFI gen2 over the shared interface queues (Linux drivers/media/platform/qcom/iris: iris_hfi_gen2_*, iris_vpu3): session open,
  H.264 first, then HEVC, VP9, AV1 as the firmware allows.
- Buffers: input bitstream from a kernel buffer; output NV12 into IOSurface pages mapped for the video core (as
  native_ufs_dpu_map does for the display), so frames reach Core Animation without a copy.

User space:

- A `X910Video.videodecoder` bundle in `/System/Library/VideoDecoders` (addon union, ad hoc signed + trust cache), registered as a
  hardware decoder for avc1/hvc1/vp09/av01, implementing the VTVideoDecoder class (StartSession, DecodeFrame, CopyProperty...;
  the callback table is the one of Apple's public Professional Video Workflow plug-in SDK) over an IOKit user client of the driver.
- With a VP9/AV1 hardware decoder registered, Safari's media capability answers change and YouTube can serve VP9/AV1 (higher
  resolutions at lower bitrate).

Order of work: step 0 -> firmware boot + HFI version handshake (a round shows the firmware's version string) -> decode one H.264
elementary stream to a file in the kernel driver (compare hashes with ffmpeg) -> IOSurface output -> the VideoToolbox bundle ->
Safari. Each stage is a round with a helper command; nothing in it touches Android or Ubuntu partitions.
