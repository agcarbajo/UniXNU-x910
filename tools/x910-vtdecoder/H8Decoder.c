// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 (2026-11-11): H8.videodecoder = a VideoToolbox hardware H.264 decoder over the kernel's Iris decode service (IOService
// X910VideoDecoder, package/X910Iris.cpp). VideoToolbox loads decoders from a fixed list of paths and symbols; the slot
// /System/Library/VideoDecoders/H8.videodecoder -> H8Register is unused on this OS (rounds/video/VT-RESEARCH.md), so this file is
// installed there through the owner addon. The plug-in SPI has no SDK headers: the prototypes and the arm64e pointer-authentication
// schema of the class tables below are the ones read from the OS image (VT-RESEARCH.md 2.2 to 2.4).
//
// Flow: StartSession opens a kernel session for the stream's size and sets the pixel buffer attributes ('420v' or '420f', bi-planar
// 4:2:0); DecodeFrame turns the sample's AVCC NAL units into Annex B (parameter sets in front of every IDR picture) and queues it
// with a cookie as its timestamp; one thread per session takes the pictures as the core delivers them (display order), copies the
// two planes from the mapped output buffers into a pool buffer and emits the frame of that cookie. An access unit the core reports
// as "no output", and whatever is still open at a flush or at the end, is emitted as dropped: every frame token is answered once.
#include <CoreFoundation/CoreFoundation.h>
#include <CoreMedia/CoreMedia.h>
#include <CoreVideo/CoreVideo.h>
#include <IOKit/IOKitLib.h>
#include <mach/mach.h>
#include <pthread.h>
#include <ptrauth.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "SpsRewrite.h"

typedef struct OpaqueVTVideoDecoder *VTVideoDecoderRef;
typedef struct OpaqueVTVideoDecoderSession *VTVideoDecoderSession;
typedef struct OpaqueVTVideoDecoderFrame *VTVideoDecoderFrame;
typedef struct OpaqueCMBaseObject *CMBaseObjectRef;
typedef uintptr_t CMBaseClassID;
extern OSStatus VTRegisterVideoDecoderWithInfo(FourCharCode codec, CFDictionaryRef info, OSStatus (*factory)(FourCharCode, CFAllocatorRef, VTVideoDecoderRef *));
extern CMBaseClassID VTVideoDecoderGetClassID(void);
extern CMBaseObjectRef VTVideoDecoderGetCMBaseObject(VTVideoDecoderRef decoder);
extern OSStatus CMDerivedObjectCreate(CFAllocatorRef allocator, const void *vtable, CMBaseClassID classID, CMBaseObjectRef *out);
extern void *CMBaseObjectGetDerivedStorage(CMBaseObjectRef object);
extern OSStatus VTDecoderSessionSetPixelBufferAttributes(VTVideoDecoderSession session, CFDictionaryRef attributes);
extern CVPixelBufferPoolRef VTDecoderSessionGetPixelBufferPool(VTVideoDecoderSession session);
extern OSStatus VTDecoderSessionEmitDecodedFrame(VTVideoDecoderSession session, VTVideoDecoderFrame frame, OSStatus status, uint32_t infoFlags, CVImageBufferRef image);

#define FN(disc) __ptrauth(ptrauth_key_asia, 1, disc)
#define DATA(disc) __ptrauth(ptrauth_key_asda, 1, disc)
typedef struct {
    uint64_t version;
    size_t derivedStorageSize;
    void *equal;
    OSStatus (*FN(0x3AF8) invalidate)(CMBaseObjectRef);
    void (*FN(0x5680) finalize)(CMBaseObjectRef);
    CFStringRef (*FN(0xF18E) copyDebugDescription)(CMBaseObjectRef);
    OSStatus (*FN(0x9725) copyProperty)(CMBaseObjectRef, CFStringRef, CFAllocatorRef, void *);
    OSStatus (*FN(0x2724) setProperty)(CMBaseObjectRef, CFStringRef, CFTypeRef);
    void *reserved[4];
} BaseClass;
typedef struct {
    uint64_t version;
    OSStatus (*FN(0x7BE9) startSession)(VTVideoDecoderRef, VTVideoDecoderSession, CMVideoFormatDescriptionRef);
    OSStatus (*FN(0xAF83) decodeFrame)(VTVideoDecoderRef, VTVideoDecoderFrame, CMSampleBufferRef, uint32_t, uint32_t *);
    OSStatus (*FN(0x50EB) copySupportedPropertyDictionary)(VTVideoDecoderRef, CFDictionaryRef *);
    void *FN(0x2568) setProperties;
    void *FN(0xB0F8) copySerializableProperties;
    Boolean (*FN(0x3F3C) canAcceptFormatDescription)(VTVideoDecoderRef, CMFormatDescriptionRef);
    OSStatus (*FN(0xBFC3) finishDelayedFrames)(VTVideoDecoderRef);
    void *FN(0x9605) startTileSession;
    void *FN(0xBA86) decodeTile;
    void *FN(0xECDB) finishDelayedTiles;
    void *FN(0x7CD3) decodeFrameWithOptions;
} DecoderClass;
typedef struct {
    void *reserved;
    const BaseClass *DATA(0xB911) base;
    const DecoderClass *DATA(0x2356) decoder;
} VTable;

// The kernel's picture record (package/X910Iris.cpp).
struct X910IrisFrame { uint32_t status, index, generation, offset, dataSize, width, height, stride, scanlines, cropLeft, cropTop, picture, flags, regionBytes, failure, reserved; uint64_t pts; };

enum { kSlots = 64 };
typedef struct {
    io_connect_t connect;
    VTVideoDecoderSession session;
    pthread_t thread;
    pthread_mutex_t lock;
    pthread_cond_t settled;
    int running, opened, failed, noOutput[kSlots];
    VTVideoDecoderFrame frame[kSlots];      // by cookie % kSlots; NULL = free
    uint64_t cookie[kSlots], nextCookie;
    unsigned open;                           // frames queued and not yet emitted
    int32_t width, height;
    int nalLength, sentParameterSets;
    uint8_t *parameterSets; size_t parameterBytes;
    uint8_t *scratch; size_t scratchBytes;
    mach_vm_address_t map; mach_vm_size_t mapBytes; uint32_t mapGeneration;
    unsigned decoded, emitted, dropped, idleSeen, drains;
    uint64_t drainCookie;                    // frames up to this cookie are settled when the drain ends
    int draining, replay, inCall, idlePolls;
    unsigned polls, lastLogged, copyFailures, hidden;
    int spsRewritten, ownReorder;                    // replay: a drain ended, so the core has lost its reference pictures
    uint8_t *gop; size_t gopBytes, gopCapacity; unsigned gopUnits, replays;   // the access units since the last IDR: u32 size + bytes each
} State;

static void logLine(io_connect_t connect, const char *format, ...) __attribute__((format(printf, 2, 3)));
static void logLine(io_connect_t connect, const char *format, ...) {
    char line[160];
    int n = snprintf(line, sizeof line, "%s[%d] ", getprogname(), getpid());
    va_list args; va_start(args, format);
    n += vsnprintf(line + n, sizeof line - (size_t)n, format, args);
    va_end(args);
    if (n > (int)sizeof line - 1) n = sizeof line - 1;
    io_connect_t own = 0;
    if (!connect) {
        io_service_t service = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("X910VideoDecoder"));
        if (!service || IOServiceOpen(service, mach_task_self(), 0, &own)) return;
        connect = own;
    }
    IOConnectCallStructMethod(connect, 7, line, (size_t)n, NULL, NULL);
    if (own) IOServiceClose(own);
}
static State *stateOf(VTVideoDecoderRef decoder) { return CMBaseObjectGetDerivedStorage(VTVideoDecoderGetCMBaseObject(decoder)); }

// A frame's token is answered: with its picture, or as dropped. Lock held.
static void settle(State *s, unsigned slot, OSStatus status, uint32_t info, CVImageBufferRef image) {
    VTVideoDecoderFrame frame = s->frame[slot];
    if (!frame) return;
    s->frame[slot] = NULL;
    if (s->open) s->open--;
    if (image) s->emitted++; else s->dropped++;
    pthread_mutex_unlock(&s->lock);
    VTDecoderSessionEmitDecodedFrame(s->session, frame, status, info, image);
    pthread_mutex_lock(&s->lock);
    pthread_cond_broadcast(&s->settled);
}
static void settleAll(State *s, OSStatus status) {
    for (unsigned i = 0; i < kSlots; i++) settle(s, i, status, 2 /* kVTDecodeInfo_FrameDropped */, NULL);
}
static void settleUpTo(State *s, uint64_t cookie) {
    for (unsigned i = 0; i < kSlots; i++) if (s->frame[i] && s->cookie[i] <= cookie) settle(s, i, 0, 2, NULL);
}
static CVPixelBufferRef copyPicture(State *s, const struct X910IrisFrame *f) {
    CVPixelBufferPoolRef pool = VTDecoderSessionGetPixelBufferPool(s->session);
    CVPixelBufferRef pb = NULL;
    const CVReturn cv = pool ? CVPixelBufferPoolCreatePixelBuffer(kCFAllocatorDefault, pool, &pb) : -1;
    if (cv || !pb) { if (s->emitted + s->dropped < 4) logLine(s->connect, "pool %p buffer %d", (void *)pool, (int)cv); return NULL; }
    if (CVPixelBufferLockBaseAddress(pb, 0)) { logLine(s->connect, "lock failed"); CVPixelBufferRelease(pb); return NULL; }
    if (!s->emitted) logLine(s->connect, "first picture %ux%u stride %u -> buffer %zux%zu planes %zu row %zu", f->width, f->height, f->stride,
                             CVPixelBufferGetWidth(pb), CVPixelBufferGetHeight(pb), CVPixelBufferGetPlaneCount(pb), CVPixelBufferGetBytesPerRowOfPlane(pb, 0));
    // The kernel copies each plane's visible rows straight into the buffer (selector 8): this process may not map the driver's memory.
    kern_return_t kr = CVPixelBufferGetPlaneCount(pb) == 2 ? 0 : kIOReturnUnsupported;
    for (int plane = 0; plane < 2 && !kr; plane++) {
        const size_t rowBytes = CVPixelBufferGetBytesPerRowOfPlane(pb, (size_t)plane), rows = CVPixelBufferGetHeightOfPlane(pb, (size_t)plane);
        const size_t have = plane ? f->height / 2 : f->height;
        if (rows < have || rowBytes < f->width) { kr = kIOReturnNoSpace; break; }
        uint64_t in[4] = {f->index, f->generation, (uint64_t)plane, rowBytes};
        size_t size = (have - 1) * rowBytes + f->width;
        kr = IOConnectCallMethod(s->connect, 8, in, 4, NULL, 0, NULL, NULL, CVPixelBufferGetBaseAddressOfPlane(pb, (size_t)plane), &size);
    }
    CVPixelBufferUnlockBaseAddress(pb, 0);
    if (kr) { if (s->emitted + s->dropped < 4) logLine(s->connect, "copy %x", kr); CVPixelBufferRelease(pb); return NULL; }
    return pb;
}
static void *pictureThread(void *context) {
    State *s = context;
    pthread_setname_np("x910.h8.pictures");
    pthread_mutex_lock(&s->lock);
    while (s->running) {
        pthread_mutex_unlock(&s->lock);
        struct X910IrisFrame f; size_t size = sizeof f; uint64_t wait = 30;
        kern_return_t kr = IOConnectCallMethod(s->connect, 2, &wait, 1, NULL, 0, NULL, NULL, &f, &size);
        // A picture is copied only when a frame waits for it (the units re-fed after a drain carry cookie 0).
        int wanted = 0;
        if (!kr && f.status == 0 && f.pts) {
            pthread_mutex_lock(&s->lock);
            const unsigned at = (unsigned)(f.pts % kSlots);
            wanted = s->frame[at] && s->cookie[at] == f.pts && !s->noOutput[at];
            pthread_mutex_unlock(&s->lock);
        }
        CVPixelBufferRef pb = wanted ? copyPicture(s, &f) : NULL;
        if (!kr && f.status == 0) { uint64_t back[2] = {f.index, f.generation}; IOConnectCallScalarMethod(s->connect, 3, back, 2, NULL, NULL); }
        pthread_mutex_lock(&s->lock);
        if (++s->polls % 64 == 0 && s->lastLogged != s->decoded + s->emitted) {   // a line about every 2 s while something moves
            s->lastLogged = s->decoded + s->emitted;
            logLine(s->connect, "in %u out %u drop %u open %u drains %u replays %u hid %u cpf %u", s->decoded, s->emitted, s->dropped, s->open, s->drains, s->replays, s->hidden, s->copyFailures);
        }
        if (kr || f.status == 3) {
            if (!s->failed) logLine(s->connect, "session failed kr %x type %x after %u pictures", kr, f.failure, s->emitted);
            s->failed = 1;
            settleAll(s, -12911 /* kVTVideoDecoderMalfunctionErr */);
            pthread_mutex_unlock(&s->lock); usleep(20000); pthread_mutex_lock(&s->lock);
        } else if (f.status == 0 || f.status == 4) {
            const unsigned slot = (unsigned)(f.pts % kSlots);
            if (f.pts && !(s->frame[slot] && s->cookie[slot] == f.pts) && s->emitted + s->dropped < 4)
                logLine(s->connect, "status %u for cookie %llu: no such frame (slot cookie %llu)", f.status, (unsigned long long)f.pts, (unsigned long long)s->cookie[slot]);
            if (s->frame[slot] && s->cookie[slot] == f.pts) {
                const int hide = s->noOutput[slot];
                if (hide) s->hidden++;
                if (f.status == 0 && !pb && !hide) s->copyFailures++;
                if (f.status == 0 && pb && !hide) settle(s, slot, 0, 1 /* kVTDecodeInfo_Asynchronous */, pb);
                else settle(s, slot, f.status == 0 && !pb && !hide ? -12904 /* allocation */ : 0, 1 | 2, NULL);
            }
        } else if (f.status == 2) {
            settleUpTo(s, s->drainCookie);   // the drain is over: nothing more comes for what was open when it began
            s->draining = 0; s->replay = 1;
        } else if (f.status == 1 && s->open && !s->draining && !s->failed) {
            // Nothing came and nothing new went in for a whole wait: the core is holding pictures for reordering while the client
            // waits for them (a preroll, a paused player, a synchronous decode). A drain makes it hand them over; decoding goes on.
            // (Five waits of 30 ms in a row, and no decode call in progress: a feeder that is merely blocked on the core's input
            // buffers during the stream's start is not idle; a drain there would cost the references for nothing.)
            if (s->idleSeen == s->decoded && !s->inCall) s->idlePolls++; else s->idlePolls = 0;
            // vweb2: 150 ms was far too eager: a player feeds in bursts with pauses of hundreds of ms, each pause drained the core and
            // each drain made the next frame re-decode its whole group of pictures: playback stalled after 2 s with half the frames
            // late. The pictures the core holds at the end of a burst are the last in display order, not due for a long while.
            if (s->idlePolls >= 33) {
                s->idlePolls = 0;
                s->draining = 1; s->drainCookie = s->nextCookie; s->drains++;
                pthread_mutex_unlock(&s->lock);
                IOConnectCallScalarMethod(s->connect, 4, NULL, 0, NULL, NULL);
                pthread_mutex_lock(&s->lock);
            }
            s->idleSeen = s->decoded;
        }
        if (pb) CVPixelBufferRelease(pb);
    }
    pthread_mutex_unlock(&s->lock);
    return NULL;
}

static int fullRange(CMFormatDescriptionRef format) {
    CFTypeRef v = CMFormatDescriptionGetExtension(format, CFSTR("FullRangeVideo"));
    return v && CFGetTypeID(v) == CFBooleanGetTypeID() && CFBooleanGetValue(v);
}
static OSStatus startSession(VTVideoDecoderRef decoder, VTVideoDecoderSession session, CMVideoFormatDescriptionRef format) {
    State *s = stateOf(decoder);
    const CMVideoDimensions size = CMVideoFormatDescriptionGetDimensions(format);
    s->session = session; s->width = size.width; s->height = size.height;
    size_t count = 0; int nal = 4;
    if (CMVideoFormatDescriptionGetH264ParameterSetAtIndex(format, 0, NULL, NULL, &count, &nal) || !count) return -12910;   // unsupported
    s->nalLength = nal;
    free(s->parameterSets); s->parameterSets = NULL; s->parameterBytes = 0;
    for (size_t i = 0; i < count; i++) {
        const uint8_t *set = NULL; size_t bytes = 0;
        if (CMVideoFormatDescriptionGetH264ParameterSetAtIndex(format, i, &set, &bytes, NULL, NULL) || !bytes) continue;
        // The SPS goes to the core rewritten to "no reordering" (SpsRewrite.h): a picture per access unit, at once.
        uint8_t fresh[700]; int own = -1;
        const size_t rewritten = (set[0] & 0x1f) == 7 ? spsRewriteNoReorder(set, bytes, fresh, sizeof fresh, &own) : 0;
        if ((set[0] & 0x1f) == 7) { s->spsRewritten = rewritten != 0; s->ownReorder = own; }
        if (rewritten) { set = fresh; bytes = rewritten; }
        s->parameterSets = realloc(s->parameterSets, s->parameterBytes + 4 + bytes);
        memcpy(s->parameterSets + s->parameterBytes, "\0\0\0\1", 4);
        memcpy(s->parameterSets + s->parameterBytes + 4, set, bytes);
        s->parameterBytes += 4 + bytes;
    }
    io_service_t service = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("X910VideoDecoder"));
    kern_return_t kr = service ? IOServiceOpen(service, mach_task_self(), 0, &s->connect) : KERN_FAILURE;
    uint64_t open[3] = {1, (uint64_t)size.width, (uint64_t)size.height};
    if (!kr) kr = IOConnectCallScalarMethod(s->connect, 0, open, 3, NULL, NULL);
    logLine(s->connect, "start %dx%d nal %d sets %zu full %d sps %d reorder %d -> %x", size.width, size.height, nal, count, fullRange(format), s->spsRewritten, s->ownReorder, kr);
    if (kr) { if (s->connect) IOServiceClose(s->connect); s->connect = 0; return -12913; }   // VideoToolbox then tries the next decoder
    s->opened = 1;
    const int32_t type = fullRange(format) ? '420f' : '420v';
    CFNumberRef typeNumber = CFNumberCreate(NULL, kCFNumberSInt32Type, &type), w = CFNumberCreate(NULL, kCFNumberSInt32Type, &size.width),
                h = CFNumberCreate(NULL, kCFNumberSInt32Type, &size.height);
    CFDictionaryRef surface = CFDictionaryCreate(NULL, NULL, NULL, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    const void *keys[4] = {kCVPixelBufferPixelFormatTypeKey, kCVPixelBufferWidthKey, kCVPixelBufferHeightKey, kCVPixelBufferIOSurfacePropertiesKey};
    const void *values[4] = {typeNumber, w, h, surface};
    CFDictionaryRef attributes = CFDictionaryCreate(NULL, keys, values, 4, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    const OSStatus status = VTDecoderSessionSetPixelBufferAttributes(session, attributes);
    CFRelease(attributes); CFRelease(surface); CFRelease(typeNumber); CFRelease(w); CFRelease(h);
    if (status) { logLine(s->connect, "pixel buffer attributes %d", (int)status); return status; }
    s->running = 1;
    if (pthread_create(&s->thread, NULL, pictureThread, s)) { s->running = 0; return -12904; }
    return 0;
}
static OSStatus decodeFrame(VTVideoDecoderRef decoder, VTVideoDecoderFrame frame, CMSampleBufferRef sample, uint32_t flags, uint32_t *infoOut) {
    State *s = stateOf(decoder);
    CMBlockBufferRef block = CMSampleBufferGetDataBuffer(sample);
    const size_t bytes = block ? CMBlockBufferGetDataLength(block) : 0;
    if (!s->opened || s->failed || !bytes) return -12911;
    const size_t need = bytes + s->parameterBytes + 4096 + bytes / 2;   // 3-byte lengths would grow by one byte a unit
    if (s->scratchBytes < 2 * need) { free(s->scratch); s->scratchBytes = 2 * need + 65536; s->scratch = malloc(s->scratchBytes); }
    uint8_t *in = s->scratch + s->scratchBytes - bytes, *out = s->scratch;
    if (!s->scratch || CMBlockBufferCopyDataBytes(block, 0, bytes, in)) return -12911;
    // Length-prefixed NAL units to start codes; the parameter sets once in front of every IDR picture's first slice.
    size_t at = 0, to = 0; int sets = 0;
    while (at + (size_t)s->nalLength <= bytes) {
        size_t length = 0;
        for (int i = 0; i < s->nalLength; i++) length = length << 8 | in[at + (size_t)i];
        at += (size_t)s->nalLength;
        if (!length || length > bytes - at) break;
        const int type = in[at] & 0x1f;
        if (type == 5 && !sets) { memcpy(out + to, s->parameterSets, s->parameterBytes); to += s->parameterBytes; sets = 1; }
        if (type == 7 || type == 8) sets = 1;   // carried in band
        memcpy(out + to, "\0\0\0\1", 4);
        size_t wrote = 0;
        if (type == 7) wrote = spsRewriteNoReorder(in + at, length, out + to + 4, 700, NULL);   // room: the scratch is twice the need
        if (!wrote) { memmove(out + to + 4, in + at, length); wrote = length; }
        to += 4 + wrote; at += length;
    }
    if (!to) return -12911;
    // The access units since the last IDR picture are kept: a drain (which is how a lone frame is got out of the core) throws the
    // core's reference pictures away, so the next frame that is not an IDR is preceded by those units again, with cookie 0: their
    // pictures match no frame and are discarded.
    pthread_mutex_lock(&s->lock);
    const int replay = s->replay && !sets && s->gopUnits;
    s->replay = 0;
    if (sets) { s->gopBytes = 0; s->gopUnits = 0; }
    pthread_mutex_unlock(&s->lock);
    if (replay) {
        s->replays++;
        for (size_t offset = 0; offset + 4 <= s->gopBytes;) {
            uint32_t unit; memcpy(&unit, s->gop + offset, 4);
            uint64_t zero[2] = {0, 0};
            kern_return_t rk = kIOReturnBusy;
            for (int tries = 0; tries < 4 && rk == kIOReturnBusy; tries++) rk = IOConnectCallMethod(s->connect, 1, zero, 2, s->gop + offset + 4, unit, NULL, NULL, NULL, NULL);
            offset += 4 + unit;
        }
    }
    if (s->gopBytes + 4 + to <= (48u << 20)) {
        if (s->gopBytes + 4 + to > s->gopCapacity) { s->gopCapacity = (s->gopBytes + 4 + to) * 2; s->gop = realloc(s->gop, s->gopCapacity); }
        if (s->gop) { const uint32_t unit = (uint32_t)to; memcpy(s->gop + s->gopBytes, &unit, 4); memcpy(s->gop + s->gopBytes + 4, out, to); s->gopBytes += 4 + to; s->gopUnits++; }
    }
    pthread_mutex_lock(&s->lock);
    // A free slot for this frame's cookie; when 64 are open the oldest must have been lost: it is answered as dropped.
    const uint64_t cookie = ++s->nextCookie; const unsigned slot = (unsigned)(cookie % kSlots);
    if (s->frame[slot]) settle(s, slot, 0, 1 | 2, NULL);
    s->frame[slot] = frame; s->cookie[slot] = cookie; s->noOutput[slot] = (flags & 2) != 0;   // kVTDecodeFrame_DoNotOutputFrame
    s->open++; s->decoded++; s->inCall++;
    const unsigned count = s->decoded;
    pthread_mutex_unlock(&s->lock);
    if (count <= 3) logLine(s->connect, "frame %u flags %x %zu bytes", count, flags, to);
    uint64_t scalars[2] = {cookie, 0};
    kern_return_t kr = kIOReturnBusy;
    for (int tries = 0; tries < 4 && kr == kIOReturnBusy; tries++) kr = IOConnectCallMethod(s->connect, 1, scalars, 2, out, to, NULL, NULL, NULL, NULL);
    pthread_mutex_lock(&s->lock); s->inCall--; pthread_mutex_unlock(&s->lock);
    if (kr) {
        pthread_mutex_lock(&s->lock);
        if (s->frame[slot] == frame) { s->frame[slot] = NULL; if (s->open) s->open--; }   // not ours any more: the error return answers it
        pthread_mutex_unlock(&s->lock);
        logLine(s->connect, "decode kr %x after %u", kr, s->decoded);
        return -12911;
    }
    if (infoOut) *infoOut = 1;   // kVTDecodeInfo_Asynchronous
    return 0;
}
static OSStatus finishDelayedFrames(VTVideoDecoderRef decoder) {
    State *s = stateOf(decoder);
    if (!s->opened) return 0;
    pthread_mutex_lock(&s->lock);
    if (s->open && !s->failed) {
        if (!s->draining) {
            s->draining = 1; s->drainCookie = s->nextCookie; s->drains++;
            pthread_mutex_unlock(&s->lock);
            IOConnectCallScalarMethod(s->connect, 4, NULL, 0, NULL, NULL);   // drain: the picture thread settles the rest at its end
            pthread_mutex_lock(&s->lock);
        }
        struct timespec until; clock_gettime(CLOCK_REALTIME, &until); until.tv_sec += 2;
        while (s->open && !s->failed && !pthread_cond_timedwait(&s->settled, &s->lock, &until)) {}
        if (s->open) settleAll(s, 0);
    }
    s->sentParameterSets = 0;
    pthread_mutex_unlock(&s->lock);
    return 0;
}
static Boolean canAcceptFormatDescription(VTVideoDecoderRef decoder, CMFormatDescriptionRef format) {
    State *s = stateOf(decoder);
    const CMVideoDimensions size = CMVideoFormatDescriptionGetDimensions(format);
    return size.width == s->width && size.height == s->height && !s->failed;   // another size: VideoToolbox makes a new decoder
}
static OSStatus copySupportedPropertyDictionary(VTVideoDecoderRef decoder, CFDictionaryRef *out) {
    (void)decoder;
    if (out) *out = CFDictionaryCreate(NULL, NULL, NULL, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    return 0;
}
static OSStatus invalidate(CMBaseObjectRef object) {
    State *s = CMBaseObjectGetDerivedStorage(object);
    if (s->running) {
        pthread_mutex_lock(&s->lock); s->running = 0; pthread_mutex_unlock(&s->lock);
        pthread_join(s->thread, NULL);
        pthread_mutex_lock(&s->lock); settleAll(s, 0); pthread_mutex_unlock(&s->lock);
    }
    if (s->connect) {
        logLine(s->connect, "end %dx%d: %u in, %u pictures, %u dropped, %u drains, %u replays", s->width, s->height, s->decoded, s->emitted, s->dropped, s->drains, s->replays);
        if (s->map) IOConnectUnmapMemory64(s->connect, 0, mach_task_self(), s->map);
        IOConnectCallScalarMethod(s->connect, 5, NULL, 0, NULL, NULL);
        IOServiceClose(s->connect);
    }
    s->connect = 0; s->map = 0; s->opened = 0;
    return 0;
}
static void finalize(CMBaseObjectRef object) {
    State *s = CMBaseObjectGetDerivedStorage(object);
    invalidate(object);
    free(s->parameterSets); free(s->scratch); free(s->gop);
    pthread_mutex_destroy(&s->lock); pthread_cond_destroy(&s->settled);
}
static CFStringRef copyDebugDescription(CMBaseObjectRef object) { (void)object; return CFSTR("X910 Iris H.264 decoder"); }
static OSStatus copyProperty(CMBaseObjectRef object, CFStringRef key, CFAllocatorRef allocator, void *out) { (void)object; (void)key; (void)allocator; (void)out; return -12787; }
static OSStatus setProperty(CMBaseObjectRef object, CFStringRef key, CFTypeRef value) { (void)object; (void)key; (void)value; return 0; }

static const BaseClass kBase = {1, sizeof(State), NULL, invalidate, finalize, copyDebugDescription, copyProperty, setProperty, {NULL, NULL, NULL, NULL}};
static const DecoderClass kDecoder = {1, startSession, decodeFrame, copySupportedPropertyDictionary, NULL, NULL, canAcceptFormatDescription, finishDelayedFrames,
                                      NULL, NULL, NULL, NULL};
static const VTable kVTable = {NULL, &kBase, &kDecoder};

static OSStatus factory(FourCharCode codec, CFAllocatorRef allocator, VTVideoDecoderRef *out) {
    CMBaseObjectRef object = NULL;
    (void)codec;
    const OSStatus status = CMDerivedObjectCreate(allocator, &kVTable, VTVideoDecoderGetClassID(), &object);
    if (status || !object) return status ? status : -12904;
    State *s = CMBaseObjectGetDerivedStorage(object);
    memset(s, 0, sizeof *s);
    pthread_mutex_init(&s->lock, NULL); pthread_cond_init(&s->settled, NULL);
    *out = (VTVideoDecoderRef)object;
    return 0;
}

__attribute__((visibility("default"))) void H8Register(void) {
    io_service_t service = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("X910VideoDecoder"));
    if (!service) return;   // no video core service in this boot: the software decoders stay alone
    IOObjectRelease(service);
    const int32_t rating = 1;
    CFNumberRef number = CFNumberCreate(NULL, kCFNumberSInt32Type, &rating);
    const void *keys[2] = {CFSTR("VTIsHardwareAccelerated"), CFSTR("VTRating")}, *values[2] = {kCFBooleanTrue, number};
    CFDictionaryRef info = CFDictionaryCreate(NULL, keys, values, 2, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    const OSStatus status = VTRegisterVideoDecoderWithInfo('avc1', info, factory);
    CFRelease(info); CFRelease(number);
    logLine(0, "H8Register avc1 %d", (int)status);
}
