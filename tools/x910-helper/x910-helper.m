#include "amsdiag_state.h"
// SPDX-License-Identifier: BSD-2-Clause-Patent
// x910-helper: an unattended test driver for iPadOS 27 on the X910, run by launchd (org.unixnu.x910.helper, user mobile) from the
// owner addon (/usr/libexec through the wifi-bin union). It reads /private/var/ngpu/etc/x910/helper.txt, one command per line:
//   sleep <s>                 wait
//   open-app <bundle id>      LSApplicationWorkspace openApplicationWithBundleID: (as a Home Screen tap would)
//   open-url <url>            LSApplicationWorkspace openURL: (Safari for http/https)
//   tap <x> <y>               a finger down/up at normalized screen coordinates (0..1, landscape as shown)
//   press <x> <y> <ms>        a finger held for <ms> milliseconds (long press)
//   bl <level>                set {brightness: level, FadePeriod: 0} on the AppleARMBacklight service (0..2047), as CoreBrightness would
//   blinfo                    report the services with backlight-control and the main framebuffer's brightness properties
//   sound <id>                AudioServicesPlaySystemSound(id) (e.g. 1104 keyboard tick), through the audio server like any app
//   bks                       report BKSDisplayBrightnessGetCurrent (backboardd's idea of the user brightness, 0..1)
//   bksset <0..1>             BKSDisplayBrightnessSet, as the Control Center slider does
//   bkswatch <s> [forward]    poll BKSDisplayBrightnessGetCurrent for <s> seconds, report changes; with 'forward', set the panel level too
//   swipe <x1> <y1> <x2> <y2> <ms>   a finger drag over <ms> milliseconds (16 steps per 100 ms)
//   pinch <x> <y> <start-radius> <end-radius> <ms>   horizontal two-finger zoom around a normalized point
//   oslog <s> <names> [flags] [max]  live unified-log lines of the processes named (comma list, image name contains), flags hex (0x100)
//   orient <n>                BKSHIDServicesSetDeviceOrientationForAutomation(n): 1 portrait, 3/4 landscape (rot1)
//   orientwait <n> [s]        orient <n> every 2 s until BKHIDServicesGetCurrentDeviceOrientation() == n (rot2)
//   touchrot <k>              rotate later touch coordinates (rot3; see finger())
//   sysctl NAME [VALUE]       read (or set, an int) a sysctl; vm.freeze_enabled is set 0 at every start
//   regapps                   register the owner's apps (/private/var/ngpu/apps) with LaunchServices (apps4)
//   unlock                    unlock the screen (SpringBoard's own unlock, then edge swipes), checking the lock state after each try
//   alive <name>              report the pids whose process name starts with <name> (16 characters), or none
//   log <text>                a line in the report
// Touches are dispatched into the HID event system (IOHIDEventSystemClient of the admin type: entitlement
// com.apple.private.hid.client.admin) as display-integrated digitizer events, the way the on-screen touch tester apps do; backboardd
// treats them as the touch screen's. The report goes to /private/var/ngpu/etc/x910/helper.out (Data), each line prefixed X910HELPER,
// so it can be found in the Data page store from TWRP without mounting anything.
#import <Foundation/Foundation.h>
#import <objc/runtime.h>
#import <objc/message.h>
#include <dlfcn.h>
#include <mach/mach_time.h>
#include <CommonCrypto/CommonDigest.h>
#include <mach/mach.h>
#include <time.h>
#include <IOKit/IOKitLib.h>
#include <unistd.h>
extern int reboot(int);   /* fast1: <sys/reboot.h> is not in the iOS SDK */
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <ifaddrs.h>
#include <dirent.h>
#include <sys/stat.h>
#import <CoreImage/CoreImage.h>
#import <ImageIO/ImageIO.h>
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>
#import <objc/message.h>
#include <mach-o/dyld.h>
#include <spawn.h>
#include <sys/wait.h>
#include <grp.h>
extern char **environ;

typedef struct __IOHIDEventSystemClient *IOHIDEventSystemClientRef;
typedef struct __IOHIDEvent *IOHIDEventRef;
static IOHIDEventSystemClientRef (*pClientCreateWithType)(CFAllocatorRef, int, CFDictionaryRef);
// gest2: IOHIDFloat is double on 64-bit. These were declared with float until 2026-11-09, so every synthetic tap and swipe passed its
// coordinates in s registers that IOHIDFamily read as doubles (a denormal ~0): all of them landed at (0,0) (t1 touchlog).
static IOHIDEventRef (*pCreateDigitizerEvent)(CFAllocatorRef, uint64_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, double, double, double,
                                              double, double, Boolean, Boolean, uint32_t);
static IOHIDEventRef (*pCreateFingerEvent)(CFAllocatorRef, uint64_t, uint32_t, uint32_t, uint32_t, double, double, double, double, double, Boolean,
                                           Boolean, uint32_t);
static void (*pAppendEvent)(IOHIDEventRef, IOHIDEventRef, uint32_t);
static void (*pSetIntegerValue)(IOHIDEventRef, uint32_t, int);
static void (*pSetSenderID)(IOHIDEventRef, uint64_t);
static void (*pDispatchEvent)(IOHIDEventSystemClientRef, IOHIDEventRef);

static NSFileHandle *gReport;
static int gRemoteFd = -1;   // remote1: the connected client while it runs a command (report lines go to it too)
static void report(NSString *format, ...) {
    va_list args; va_start(args, format);
    NSString *text = [[NSString alloc] initWithFormat:format arguments:args];
    va_end(args);
    NSString *line = [NSString stringWithFormat:@"X910HELPER %.1f %@\n", [[NSDate date] timeIntervalSince1970], text];
    @synchronized (gReport) {   // log1: the log stream reports from its own queue
        if (gRemoteFd >= 0) { NSData *d = [line dataUsingEncoding:NSUTF8StringEncoding]; (void)write(gRemoteFd, d.bytes, d.length); }
        // night11: a child that reports to its stdout pipe (lskeep) died here: synchronizeFile throws on a pipe.
        @try { [gReport writeData:[line dataUsingEncoding:NSUTF8StringEncoding]]; [gReport synchronizeFile]; } @catch (NSException *e) { }
    }
}

static id workspace(void) {
    dlopen("/System/Library/Frameworks/CoreServices.framework/CoreServices", RTLD_NOW);
    dlopen("/System/Library/Frameworks/MobileCoreServices.framework/MobileCoreServices", RTLD_NOW);
    Class cls = NSClassFromString(@"LSApplicationWorkspace");
    if (!cls) { report(@"LSApplicationWorkspace missing"); return nil; }
    return [cls performSelector:@selector(defaultWorkspace)];
}

static bool loadHid(void) {
    void *h = dlopen("/System/Library/Frameworks/IOKit.framework/IOKit", RTLD_NOW);
    if (!h) { report(@"IOKit missing: %s", dlerror()); return false; }
    pClientCreateWithType = dlsym(h, "IOHIDEventSystemClientCreateWithType");
    pCreateDigitizerEvent = dlsym(h, "IOHIDEventCreateDigitizerEvent");
    pCreateFingerEvent = dlsym(h, "IOHIDEventCreateDigitizerFingerEvent");
    pAppendEvent = dlsym(h, "IOHIDEventAppendEvent");
    pSetIntegerValue = dlsym(h, "IOHIDEventSetIntegerValue");
    pSetSenderID = dlsym(h, "IOHIDEventSetSenderID");
    pDispatchEvent = dlsym(h, "IOHIDEventSystemClientDispatchEvent");
    if (!pClientCreateWithType || !pCreateDigitizerEvent || !pCreateFingerEvent || !pAppendEvent || !pSetIntegerValue || !pDispatchEvent) {
        report(@"HID symbols missing %p %p %p %p %p %p", pClientCreateWithType, pCreateDigitizerEvent, pCreateFingerEvent, pAppendEvent,
               pSetIntegerValue, pDispatchEvent);
        return false;
    }
    return true;
}

static IOHIDEventSystemClientRef gClient;
static uint32_t gTouchCount;
// One finger: eventMask bits range 1, touch 2, position 4; the parent's IsDisplayIntegrated field (digitizer type 11 << 16 | 0x19).
// The admin client cannot be created before the HID event system is up (bl1/bl2: a script that touched at ~170 s after boot never
// unlocked, while the same swipe at ~240 s did): creation is retried for up to two minutes.
// rot4: the sender of the synthetic touches. backboardd rotates a digitizer's points by the GraphicsOrientation it keeps for that
// sender (com.apple.backboardd BKDigitizerPersistentServiceProperties: page 13, display <builtin>); a made-up sender gets no transform,
// so in the rotated canvas (CA_MAIN_DISPLAY_ORIENTATION=1) rot2/rot3's swipes and long press did nothing whatever the mapping. The
// touch screen's own IOHIDEventService (PrimaryUsagePage 0x0d, DisplayIntegrated) is used when found; touchsender fixed reverts.
static uint64_t gTouchSender;
static uint64_t touchSender(void) {
    if (gTouchSender) return gTouchSender;
    uint64_t found = 0;
    io_iterator_t it = IO_OBJECT_NULL;
    if (IOServiceGetMatchingServices(kIOMainPortDefault, IOServiceMatching("IOHIDEventService"), &it) == KERN_SUCCESS) {
        for (io_service_t s; !found && (s = IOIteratorNext(it)); IOObjectRelease(s)) {
            CFTypeRef page = IORegistryEntryCreateCFProperty(s, CFSTR("PrimaryUsagePage"), kCFAllocatorDefault, 0);
            CFTypeRef integrated = IORegistryEntryCreateCFProperty(s, CFSTR("DisplayIntegrated"), kCFAllocatorDefault, 0);
            int v = 0;
            if (page && CFGetTypeID(page) == CFNumberGetTypeID()) CFNumberGetValue((CFNumberRef)page, kCFNumberIntType, &v);
            const bool touchscreen = v == 0x0d && integrated && CFGetTypeID(integrated) == CFBooleanGetTypeID() && CFBooleanGetValue((CFBooleanRef)integrated);
            if (touchscreen) IORegistryEntryGetRegistryEntryID(s, &found);
            if (page) CFRelease(page);
            if (integrated) CFRelease(integrated);
        }
        IOObjectRelease(it);
    }
    gTouchSender = found ? found : 0x8000000817319375ULL;
    report(@"touch sender %#llx (%@)", gTouchSender, found ? @"the touch screen's service" : @"fixed");
    return gTouchSender;
}
static bool ensureClient(void) {
    for (unsigned tries = 0; !gClient && tries < 60; ++tries) {
        gClient = pClientCreateWithType(kCFAllocatorDefault, 0 /* admin */, NULL);
        if (gClient) {report(@"HID client %p after %u tries", gClient, tries); break;}
        if (!tries) report(@"HID client not yet available, retrying");
        sleep(2);
    }
    return gClient != NULL;
}
// rot3: with CA_MAIN_DISPLAY_ORIENTATION=1 the real touch screen's events are rotated by backboardd for its display, but the helper's
// (fixed sender ID, no display association) arrive in the portrait canvas frame: rot2's swipes and long press did nothing. touchrot <k>
// maps the script's coordinates (as seen on the landscape panel) before dispatch: 1 (x,y)->(y,1-x), 2 (1-y,x), 3 (1-x,1-y), 0 none.
static int gTouchRot;
static uint32_t gEdgeMask;
// gest2: `liftlag <n>` repeats the last position n times (8 ms apart, mask without the position bit) before a swipe's lift, as the
// GT9916 does on hardware (t1 touchlog: every real lift came one 7-12 ms frame after a frame with the finger frozen at its last position).
static unsigned gLiftLag;
static void finger(float x, float y, bool down, bool moving);
static void stationary(float x, float y);
// night11: a synthetic touch reaches the kernel's governors as the digitizer's reports do (kern.x910_boost, kernel r93+; absent
// on older kernels, where the write fails and nothing changes).
extern int sysctlbyname(const char *, void *, size_t *, void *, size_t);
static void touchBoost(void) { uint32_t one = 1; sysctlbyname("kern.x910_boost", NULL, NULL, &one, sizeof one); }
static void rotateTouch(float *x, float *y) {
    const float u = *x, v = *y;
    if (gTouchRot == 1) { *x = v; *y = 1 - u; }
    else if (gTouchRot == 2) { *x = 1 - v; *y = u; }
    else if (gTouchRot == 3) { *x = 1 - u; *y = 1 - v; }
}
static void finger(float x, float y, bool down, bool moving) {
    if (!ensureClient()) return;
    touchBoost();
    rotateTouch(&x, &y);
    const uint64_t now = mach_absolute_time();
    // touch2: digitizer event mask = what changed (1 range, 2 touch, 4 position): touch down and lift both change range and touch (3),
    // a move only the position (4). The old masks (move 7, lift 2) left the contact in range and the lock screen never took the swipe.
    // gest1: `edge 1` marks the contact as starting at a screen edge (kIOHIDDigitizerEventFromEdgeTip 0x800, what the kernel driver adds
    // for real contacts that begin within ~3 mm of an edge): without it SpringBoard's home/switcher recognizers never begin.
    const uint32_t mask = (moving ? 4 : 3) | gEdgeMask;
    IOHIDEventRef parent = pCreateDigitizerEvent(kCFAllocatorDefault, now, 3 /* hand */, 0, 0, mask, 0, x, y, 0, 0, 0, down, down, 0);
    IOHIDEventRef child = pCreateFingerEvent(kCFAllocatorDefault, now, 1, 2, mask, x, y, 0, 0, 0, down, down, 0);
    if (!parent || !child) { report(@"event creation failed"); return; }
    pSetIntegerValue(parent, (11u << 16) | 0x19, 1);
    if (pSetSenderID) pSetSenderID(parent, touchSender());
    pAppendEvent(parent, child, 0);
    pDispatchEvent(gClient, parent);
    CFRelease(child); CFRelease(parent);
    ++gTouchCount;
}
// One frame of a contact that stays where it was: touch and range held, no change bits (what the controller sends before a lift).
static void stationary(float x, float y) {
    if (!ensureClient()) return;
    rotateTouch(&x, &y);
    const uint64_t now = mach_absolute_time();
    IOHIDEventRef parent = pCreateDigitizerEvent(kCFAllocatorDefault, now, 3, 0, 0, gEdgeMask, 0, x, y, 0, 0, 0, true, true, 0);
    IOHIDEventRef child = pCreateFingerEvent(kCFAllocatorDefault, now, 1, 2, gEdgeMask, x, y, 0, 0, 0, true, true, 0);
    if (!parent || !child) { report(@"event creation failed"); if (parent) CFRelease(parent); if (child) CFRelease(child); return; }
    pSetIntegerValue(parent, (11u << 16) | 0x19, 1);
    if (pSetSenderID) pSetSenderID(parent, touchSender());
    pAppendEvent(parent, child, 0);
    pDispatchEvent(gClient, parent);
    CFRelease(child); CFRelease(parent);
    ++gTouchCount;
}
static void tap(float x, float y) {
    finger(x, y, true, false); usleep(60000); finger(x, y, false, false);
    report(@"tap %.3f %.3f (events %u)", x, y, gTouchCount);
}
static void press(float x, float y, unsigned ms) {
    finger(x, y, true, false);
    for (unsigned held = 0; held < ms; held += 50) {usleep(50000); finger(x, y, true, true);}
    finger(x, y, false, false);
    report(@"press %.3f %.3f %u ms (events %u)", x, y, ms, gTouchCount);
}
// gest4: `drag x1 y1 x2 y2 hold_ms move_ms`: touch down, stay still for hold_ms (a long press that lifts an icon), move to (x2, y2)
// in move_ms, stay still 150 ms, lift: the owner's dock icon drag (drop to make a window) for the drop-position bug.
static void drag(float x1, float y1, float x2, float y2, unsigned holdMs, unsigned moveMs) {
    finger(x1, y1, true, false);
    for (unsigned held = 0; held < holdMs; held += 8) {usleep(8000); stationary(x1, y1);}
    const unsigned steps = moveMs / 8 + 1;
    for (unsigned i = 1; i <= steps; ++i) {
        const float t = (float)i / steps;
        finger(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, true, true);
        usleep(8000);
    }
    for (unsigned held = 0; held < 150; held += 8) {usleep(8000); stationary(x2, y2);}
    finger(x2, y2, false, false);
    report(@"drag %.3f %.3f -> %.3f %.3f hold %u move %u ms (events %u)", x1, y1, x2, y2, holdMs, moveMs, gTouchCount);
}
static void swipe(float x1, float y1, float x2, float y2, unsigned ms) {
    if (!ensureClient()) return;
    const unsigned steps = ms / 6 + 1;
    const uint64_t start = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) / 1000;
    finger(x1, y1, true, false);
    for (unsigned i = 1; i <= steps; ++i) {
        const float t = (float)i / steps;
        finger(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, true, true);
        usleep(ms * 1000 / steps);
    }
    for (unsigned i = 0; i < gLiftLag; ++i) {stationary(x2, y2); usleep(8000);}
    finger(x2, y2, false, false);
    report(@"gesture swipe start_us=%llu end_us=%llu", start, clock_gettime_nsec_np(CLOCK_UPTIME_RAW) / 1000);
    report(@"swipe %.3f %.3f -> %.3f %.3f %u ms liftlag %u (events %u)", x1, y1, x2, y2, ms, gLiftLag, gTouchCount);
}

static bool pinchFrame(float x, float y, float radius, bool down, uint32_t mask) {
    float leftX = x - radius, leftY = y, rightX = x + radius, rightY = y;
    rotateTouch(&x, &y);
    rotateTouch(&leftX, &leftY);
    rotateTouch(&rightX, &rightY);
    const uint64_t now = mach_absolute_time();
    IOHIDEventRef hand = pCreateDigitizerEvent(kCFAllocatorDefault, now, 3, 0, 0, mask, 0, x, y, 0, 0, 0, down, down, 0);
    IOHIDEventRef left = pCreateFingerEvent(kCFAllocatorDefault, now, 1, 2, mask, leftX, leftY, 0, 0, 0, down, down, 0);
    IOHIDEventRef right = pCreateFingerEvent(kCFAllocatorDefault, now, 2, 3, mask, rightX, rightY, 0, 0, 0, down, down, 0);
    const bool ready = hand && left && right;
    if (ready) {
        touchBoost();
        pSetIntegerValue(hand, (11u << 16) | 0x19, 1);
        if (pSetSenderID) pSetSenderID(hand, touchSender());
        pAppendEvent(hand, left, 0);
        pAppendEvent(hand, right, 0);
        pDispatchEvent(gClient, hand);
        ++gTouchCount;
    }
    if (left) CFRelease(left);
    if (right) CFRelease(right);
    if (hand) CFRelease(hand);
    return ready;
}

static void pinch(float x, float y, float from, float to, int ms) {
    const float radius = from > to ? from : to;
    if (!(from > 0 && to > 0 && from != to && x - radius >= 0 && x + radius <= 1 && y >= 0 && y <= 1)
            || ms < 50 || ms > 3000) {
        report(@"pinch invalid coordinates, radii, or duration");
        return;
    }
    if (!ensureClient()) return;
    const uint64_t start = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) / 1000;
    if (!pinchFrame(x, y, from, true, 3)) {
        report(@"pinch could not create touch-down event");
        return;
    }
    const int steps = ms / 8 + 1;
    float last = from;
    bool moved = true;
    for (int step = 1; step <= steps; ++step) {
        usleep(ms * 1000 / steps);
        const float next = from + (to - from) * (float)step / steps;
        moved = pinchFrame(x, y, next, true, 4);
        if (!moved) break;
        last = next;
    }
    const bool lifted = pinchFrame(x, y, last, false, 3);
    report(@"gesture pinch start_us=%llu end_us=%llu complete=%d",
           start, clock_gettime_nsec_np(CLOCK_UPTIME_RAW) / 1000, moved && lifted);
}

// gest1: touchlog <s> <path>: every digitizer event the HID system receives (the kernel driver's and anyone else's) for <s> seconds, one
// line each: time since start (us), sender id, the collection's event mask, then per finger: index, identity, mask, touch, range, x, y
// (0..1, the driver's frame). Read with rounds/prof/touchlog.py: report intervals, jitter, path noise, edge flags of real swipes.
static void (*pRegisterEventCallback)(IOHIDEventSystemClientRef, void (*)(void *, void *, void *, IOHIDEventRef), void *, void *);
static void (*pScheduleWithRunLoop)(IOHIDEventSystemClientRef, CFRunLoopRef, CFStringRef);
static void (*pUnscheduleFromRunLoop)(IOHIDEventSystemClientRef, CFRunLoopRef, CFStringRef);
static uint32_t (*pGetType)(IOHIDEventRef);
static uint64_t (*pGetTimeStamp)(IOHIDEventRef);
static CFArrayRef (*pGetChildren)(IOHIDEventRef);
static double (*pGetFloatValue)(IOHIDEventRef, uint32_t);
static CFIndex (*pGetIntegerValue)(IOHIDEventRef, uint32_t);
static uint64_t (*pGetSenderID)(IOHIDEventRef);
static FILE *gTouchLog; static uint64_t gTouchLogStart; static unsigned gTouchLogEvents;
static void touchLogEvent(void *target, void *refcon, void *sender, IOHIDEventRef event) {
    (void)target; (void)refcon; (void)sender;
    if (!gTouchLog || !event || pGetType(event) != 11) return;
    static mach_timebase_info_data_t tb; if (!tb.denom) mach_timebase_info(&tb);
    const uint64_t t = pGetTimeStamp(event);
    fprintf(gTouchLog, "%llu %llx %lx", (unsigned long long)((t - gTouchLogStart) * tb.numer / tb.denom / 1000),
            (unsigned long long)(pGetSenderID ? pGetSenderID(event) : 0), (long)pGetIntegerValue(event, 0xB0007));
    CFArrayRef children = pGetChildren(event);
    const CFIndex n = children ? CFArrayGetCount(children) : 0;
    fprintf(gTouchLog, " %ld", (long)n);
    for (CFIndex i = 0; i < n; ++i) {
        IOHIDEventRef c = (IOHIDEventRef)CFArrayGetValueAtIndex(children, i);
        fprintf(gTouchLog, " | %ld %ld %lx %ld %ld %.5f %.5f", (long)pGetIntegerValue(c, 0xB0005), (long)pGetIntegerValue(c, 0xB0006),
                (long)pGetIntegerValue(c, 0xB0007), (long)pGetIntegerValue(c, 0xB0009), (long)pGetIntegerValue(c, 0xB0008),
                pGetFloatValue(c, 0xB0000), pGetFloatValue(c, 0xB0001));
    }
    if (!n) fprintf(gTouchLog, " | - - - %ld %ld %.5f %.5f", (long)pGetIntegerValue(event, 0xB0009), (long)pGetIntegerValue(event, 0xB0008),
                    pGetFloatValue(event, 0xB0000), pGetFloatValue(event, 0xB0001));
    fputc('\n', gTouchLog); gTouchLogEvents++;
}
static void touchLog(unsigned seconds, NSString *path) {
    void *h = dlopen("/System/Library/Frameworks/IOKit.framework/IOKit", RTLD_NOW);
    pRegisterEventCallback = dlsym(h, "IOHIDEventSystemClientRegisterEventCallback");
    pScheduleWithRunLoop = dlsym(h, "IOHIDEventSystemClientScheduleWithRunLoop");
    pUnscheduleFromRunLoop = dlsym(h, "IOHIDEventSystemClientUnscheduleFromRunLoop");
    pGetType = dlsym(h, "IOHIDEventGetType"); pGetTimeStamp = dlsym(h, "IOHIDEventGetTimeStamp");
    pGetChildren = dlsym(h, "IOHIDEventGetChildren"); pGetFloatValue = dlsym(h, "IOHIDEventGetFloatValue");
    pGetIntegerValue = dlsym(h, "IOHIDEventGetIntegerValue"); pGetSenderID = dlsym(h, "IOHIDEventGetSenderID");
    if (!pClientCreateWithType) pClientCreateWithType = dlsym(h, "IOHIDEventSystemClientCreateWithType");
    if (!pRegisterEventCallback || !pScheduleWithRunLoop || !pGetType || !pGetTimeStamp || !pGetChildren || !pGetFloatValue || !pGetIntegerValue
        || !pClientCreateWithType) { report(@"touchlog: HID symbols missing"); return; }
    IOHIDEventSystemClientRef client = pClientCreateWithType(kCFAllocatorDefault, 1 /* monitor */, NULL);
    if (!client) client = pClientCreateWithType(kCFAllocatorDefault, 0 /* admin */, NULL);
    if (!client) { report(@"touchlog: no HID client"); return; }
    gTouchLog = fopen(path.UTF8String, "w");
    if (!gTouchLog) { report(@"touchlog: cannot open %@", path); CFRelease(client); return; }
    setvbuf(gTouchLog, NULL, _IOLBF, 0);   // whole lines on disk: the file is read while it records
    gTouchLogStart = mach_absolute_time(); gTouchLogEvents = 0;
    pRegisterEventCallback(client, touchLogEvent, NULL, NULL);
    pScheduleWithRunLoop(client, CFRunLoopGetCurrent(), kCFRunLoopDefaultMode);
    report(@"touchlog: recording %u s into %@", seconds, path);
    CFRunLoopRunInMode(kCFRunLoopDefaultMode, seconds, false);
    if (pUnscheduleFromRunLoop) pUnscheduleFromRunLoop(client, CFRunLoopGetCurrent(), kCFRunLoopDefaultMode);
    FILE *f = gTouchLog; gTouchLog = NULL; fclose(f); CFRelease(client);
    report(@"touchlog: %u digitizer events", gTouchLogEvents);
}

#include <sys/sysctl.h>
#include <stddef.h>
#include <sys/time.h>
#include <time.h>
#include <os/activity.h>
#include <os/log.h>
extern int proc_name(int pid, void *buffer, uint32_t buffersize);
static void iokitObserverRead(void);
static void sysctlInt(NSString *name, NSString *value);   // below main's helpers: vm.freeze_enabled off at start, `sysctl`

// log1: live unified-log lines through libsystem_trace's private activity stream (the SPI lldb's DarwinLog uses: ActivityStreamSPI.h),
// for the processes whose image path contains one of the comma-separated names, for <s> seconds, at most <max> lines. Entry layout:
// type (u32), pid, proc_id (u64), proc_imageuuid, proc_imagepath (pointers), activity_id, parent_id (u64), then the message union at
// +48. Types 0x400/0x480 are log messages; os_log_copy_formatted_message renders one.
typedef void *XStream;
typedef bool (^XStreamBlock)(void *entry, int error);
// ActivityStreamSPI.h's os_log_message_s common prefix. The outer iOS 27 entry layout is still
// validated at runtime; these fields only describe the message union after the selected offset.
typedef struct {
    uint64_t trace_id;
    uint64_t timestamp;
    uint64_t thread;
    const uint8_t *image_uuid;
    const char *image_path;
    struct timeval tv_gmt;
    int32_t tz_minuteswest;
    int32_t tz_dsttime;
    uint32_t offset;
    const char *format;
    const uint8_t *buffer;
    size_t buffer_size;
    const uint8_t *private_data;
    size_t private_data_size;
    const char *subsystem;
    const char *category;
    uint32_t oversize_id;
    uint8_t ttl;
    bool persisted;
} X910OSLogMessagePrefix;
_Static_assert(offsetof(X910OSLogMessagePrefix, tv_gmt) == 40, "OSLog common timestamp offset changed");
_Static_assert(offsetof(X910OSLogMessagePrefix, format) == 72, "OSLog message prefix offset changed");
_Static_assert(offsetof(X910OSLogMessagePrefix, subsystem) == 112, "OSLog subsystem offset changed");
_Static_assert(offsetof(X910OSLogMessagePrefix, category) == 120, "OSLog category offset changed");
_Static_assert(offsetof(X910OSLogMessagePrefix, oversize_id) == 128, "OSLog message tail offset changed");
_Static_assert(sizeof(X910OSLogMessagePrefix) == 136, "OSLog message prefix size changed");

static bool copyTaskBytes(const void *source, void *destination, size_t size) {
    if (!source || !destination || !size) return false;
    const uintptr_t address = (uintptr_t)source;
    if (address < 0x100000000ull || address > 0x7fffffffffull - size) return false;
    vm_size_t copied = 0;
    return vm_read_overwrite(mach_task_self(), (vm_address_t)address, (vm_size_t)size,
                             (vm_address_t)destination, &copied) == KERN_SUCCESS && copied == size;
}

static bool readableUserRange(const void *address, size_t size) {
    if (!size) return true;
    const uintptr_t start = (uintptr_t)address;
    if (!address || start < 0x100000000ull || start > 0x7fffffffffull - size) return false;
    size_t offset = 0;
    while (offset < size) {
        uint8_t probe = 0;
        if (!copyTaskBytes((const void *)(start + offset), &probe, sizeof probe)) return false;
        const size_t pageRoom = 4096 - ((start + offset) & 4095);
        const size_t step = (size - offset) < pageRoom ? (size - offset) : pageRoom;
        offset += step;
    }
    return true;
}

static NSString *stringFromTaskPointer(const char *source) {
    if (!source) return nil;
    const uintptr_t address = (uintptr_t)source;
    if (address < 0x100000000ull || address > 0x7fffffffffull - 128) return nil;
    char value[128] = {};
    size_t copied = 0;
    while (copied < sizeof value - 1) {
        const uintptr_t current = address + copied;
        const size_t pageRoom = 4096 - (current & 4095);
        const size_t request = (sizeof value - 1 - copied) < pageRoom ? (sizeof value - 1 - copied) : pageRoom;
        vm_size_t got = 0;
        if (vm_read_overwrite(mach_task_self(), (vm_address_t)current, (vm_size_t)request,
                              (vm_address_t)(value + copied), &got) != KERN_SUCCESS || !got) return nil;
        const char *end = memchr(value + copied, 0, got);
        if (end) {
            const size_t length = (size_t)(end - value);
            return length ? [[NSString alloc] initWithBytes:value length:length encoding:NSUTF8StringEncoding] : @"";
        }
        copied += got;
    }
    return copied ? [[NSString alloc] initWithBytes:value length:copied encoding:NSUTF8StringEncoding] : nil;
}

static bool validOSLogMessagePrefix(const X910OSLogMessagePrefix *message) {
    if (!message->format || message->buffer_size > 64 * 1024 || message->private_data_size > 1024 * 1024) return false;
    if (!stringFromTaskPointer(message->format)) return false;
    if (message->buffer_size && !readableUserRange(message->buffer, message->buffer_size)) return false;
    if (message->subsystem && !readableUserRange(message->subsystem, 1)) return false;
    if (message->category && !readableUserRange(message->category, 1)) return false;
    return true;
}

static NSString *processNameForPID(pid_t pid, NSMutableDictionary<NSNumber *, NSString *> *cache) {
    NSNumber *key = @(pid);
    @synchronized (cache) {
        NSString *cached = cache[key];
        if (cached) return cached.length ? cached : nil;
        char name[64] = {};
        const int length = proc_name(pid, name, sizeof name);
        NSString *resolved = length > 0 ? [NSString stringWithUTF8String:name] : @"";
        cache[key] = resolved ?: @"";
        return resolved.length ? resolved : nil;
    }
}

// Fixed signed-out test apps only. Preserve data and leave every daemon alone.
static void amsDiagFreshApps(void) {
    int mib[3] = { CTL_KERN, KERN_PROC, KERN_PROC_ALL }; size_t size = 0;
    if (sysctl(mib,3,NULL,&size,NULL,0)) { report(@"amsdiag apps query failed"); return; }
    size += 32 * sizeof(struct kinfo_proc);
    struct kinfo_proc *procs = malloc(size);
    if (!procs || sysctl(mib,3,procs,&size,NULL,0)) { free(procs); report(@"amsdiag apps query failed"); return; }
    unsigned stopped = 0, errors = 0;
    for (size_t i = 0; i < size/sizeof(*procs); ++i) {
        const char *name = procs[i].kp_proc.p_comm;
        if (strcmp(name,"Music") && strcmp(name,"AppStore")) continue;
        if (kill(procs[i].kp_proc.p_pid,SIGTERM) == 0) ++stopped; else ++errors;
    }
    free(procs);
    report(@"amsdiag fixed apps stopped=%u errors=%u",stopped,errors);
}

static NSMutableArray<NSString *> *gAmsDiagRecords;
static int gAmsDiagActive;
static void (^gAmsDiagFinish)(void);
static void amsDiagStore(NSMutableArray<NSString *> *records, NSString *line) {
    @synchronized(records) { if (records.count < 514) [records addObject:line]; else if ([line hasPrefix:@"oslogbg "]) records[513]=line; }
}
static void amsDiagGet(void) {
    NSMutableArray<NSString *> *records = gAmsDiagRecords;
    if (!records) { report(@"amsdiag no capture"); return; }
    NSArray<NSString *> *snapshot;
    @synchronized(records) { snapshot = [records copy]; }
    report(@"amsdiag snapshot active=%d lines=%lu", __atomic_load_n(&gAmsDiagActive,__ATOMIC_ACQUIRE), (unsigned long)snapshot.count);
    for (NSString *line in snapshot) report(@"%@",line);
}

#include "ams_error_metadata.h"
#include "ams_catalog_metadata.h"

static NSString *catalogActivityOrdinal(uint64_t activity, NSMutableDictionary<NSNumber *, NSNumber *> *groups) {
    if (!activity) return @"none";
    @synchronized (groups) {
        NSNumber *key = @(activity);
        NSNumber *group = groups[key];
        if (!group && groups.count < 128) {
            group = @(groups.count + 1);
            groups[key] = group;
        }
        return group.stringValue ?: @"unavailable";
    }
}

static NSString *catalogActivityFields(const void *entry, size_t pathAt, size_t messageAt,
                                       NSMutableDictionary<NSNumber *, NSNumber *> *groups) {
    // Restrict this read to the packed 24A446 entry layout. A missing image path
    // does not independently establish the location of the outer activity fields.
    uint64_t ids[2] = {};
    if (pathAt != 28 || messageAt != 52 ||
        !copyTaskBytes((const char *)entry + pathAt + sizeof(void *), ids, sizeof ids))
        return @"activity=unavailable parent=unavailable";
    NSString *activity = catalogActivityOrdinal(ids[0], groups);
    NSString *parent = catalogActivityOrdinal(ids[1], groups);
    return [NSString stringWithFormat:@"activity=%@ parent=%@", activity, parent];
}

static void catalogActivityControl(void) {
    os_log_t log = os_log_create("org.unixnu.x910.activity-control", "catalog");
    os_activity_t first = os_activity_create("x910 catalog control A", OS_ACTIVITY_NONE, OS_ACTIVITY_FLAG_DEFAULT);
    os_activity_t second = os_activity_create("x910 catalog control B", OS_ACTIVITY_NONE, OS_ACTIVITY_FLAG_DEFAULT);
    os_activity_t child = os_activity_create("x910 catalog control child", first, OS_ACTIVITY_FLAG_DEFAULT);
    os_activity_apply(OS_ACTIVITY_NONE, ^{ os_log(log, "outside"); });
    os_activity_apply(first, ^{
        os_log(log, "group_a1");
        os_log(log, "group_a2");
    });
    os_activity_apply(second, ^{ os_log(log, "group_b"); });
    os_activity_apply(child, ^{ os_log(log, "child_a"); });
}

static bool oslogFor(unsigned seconds, NSString *names, uint32_t flags, int most, bool background, bool metadataOnly, pid_t specificPID) {
    __block int metadataClosed = 0;
    const bool storefrontTrace = metadataOnly && [names containsString:@"jetpackassetd"];
    const bool ownTrace = metadataOnly && specificPID == getpid() && [names isEqualToString:@"x910-helper"];
    const bool catalogTrace = storefrontTrace || ownTrace ||
        (metadataOnly && ([names containsString:@"musicd"] || [names containsString:@"Podcasts"] ||
                          [names containsString:@"iBooks"] || [names containsString:@"MobileStore"]));
    NSMutableArray<NSString *> *metadataRecords = metadataOnly ? [NSMutableArray array] : nil;
    if (metadataOnly) { gAmsDiagRecords = metadataRecords; amsDiagStore(metadataRecords,@"amsdiag started"); }
    dlopen("/System/Library/PrivateFrameworks/LoggingSupport.framework/LoggingSupport", RTLD_NOW);   // the SPI lives there on 27
    XStream (*forPid)(pid_t, uint32_t, XStreamBlock) = (XStream (*)(pid_t, uint32_t, XStreamBlock))dlsym(RTLD_DEFAULT, "os_activity_stream_for_pid");
    void (*resume)(XStream) = (void (*)(XStream))dlsym(RTLD_DEFAULT, "os_activity_stream_resume");
    void (*cancel)(XStream) = (void (*)(XStream))dlsym(RTLD_DEFAULT, "os_activity_stream_cancel");
    char *(*format)(void *) = (char *(*)(void *))dlsym(RTLD_DEFAULT, "os_log_copy_formatted_message");
    if (!forPid || !resume || !cancel || !format) { report(@"oslog: symbols missing"); return false; }
    NSArray<NSString *> *want = [names componentsSeparatedByString:@","];
    NSMutableDictionary<NSNumber *, NSString *> *nameCache = [NSMutableDictionary dictionary];
    NSMutableSet<NSNumber *> *sampledUnknownPIDs = [NSMutableSet set];
    __block uint64_t lines = 0, seen = 0, pathValid = 0, procNameFallback = 0, pidUnresolved = 0;
    __block uint64_t filtered = 0, invalidEntry = 0, invalidOffset = 0, invalidHeader = 0;
    __block uint64_t invalidTimestamp = 0, decodeError = 0, unknownSampled = 0, unknownSuppressed = 0, nameMismatch = 0;
    NSMutableDictionary<NSString *, NSNumber *> *amsTasks = [NSMutableDictionary dictionary];
    NSRegularExpression *amsTaskRE = metadataOnly ? [NSRegularExpression regularExpressionWithPattern:@"AMSBagNetworkTask\\s*\\[([A-Fa-f0-9]{6,16})\\]" options:0 error:nil] : nil;
    NSRegularExpression *httpResponseRE = catalogTrace ? [NSRegularExpression
        regularExpressionWithPattern:@"\\breceived response, status ([1-5][0-9]{2})\\b" options:0 error:nil] : nil;
    NSRegularExpression *httpSummaryRE = catalogTrace ? [NSRegularExpression
        regularExpressionWithPattern:@"\\bresponse_status=([1-5][0-9]{2}|0)(?=[,}])" options:0 error:nil] : nil;
    NSRegularExpression *httpConnectionRE = catalogTrace ? [NSRegularExpression
        regularExpressionWithPattern:@"\\bconnection=([1-9][0-9]{0,9})(?=[,}])" options:0 error:nil] : nil;
    NSMutableDictionary<NSString *, NSNumber *> *httpTasks = catalogTrace ? [NSMutableDictionary dictionary] : nil;
    NSMutableDictionary<NSNumber *, NSNumber *> *activityGroups = catalogTrace ? [NSMutableDictionary dictionary] : nil;
    NSMutableDictionary<NSString *, NSString *> *connectionHosts = catalogTrace ? [NSMutableDictionary dictionary] : nil;
    NSMutableSet<NSString *> *ambiguousConnections = catalogTrace ? [NSMutableSet set] : nil;
NSRegularExpression *errorRE=[NSRegularExpression regularExpressionWithPattern:@"(NSURLErrorDomain|AMSErrorDomain|ASDErrorDomain|SSHTTPErrorDomain|NSOSStatusErrorDomain|kCFErrorDomainOSStatus|NSPOSIXErrorDomain)[^\\r\\n]{0,24}?[Cc]ode[ =:]+(-?[0-9]+)" options:0 error:nil];
    XStream stream = forPid(specificPID, flags, ^bool(void *entry, int error) {
        if (metadataOnly && __atomic_load_n(&metadataClosed,__ATOMIC_ACQUIRE)) return true;
        if (error || !entry) return true;
        uint32_t type = 0; int32_t pid = 0;
        if (!copyTaskBytes(entry, &type, sizeof type) ||
            !copyTaskBytes((const char *)entry + sizeof type, &pid, sizeof pid) || pid < 0) {
            __sync_fetch_and_add(&invalidEntry, 1); return true;
        }
        if (type != 0x400 && type != 0x480) return true;
        __sync_fetch_and_add(&seen, 1);
        NSString *processName = metadataOnly && specificPID>0 ? names : processNameForPID(pid, nameCache);
        if (metadataOnly && !processName.length) __sync_fetch_and_add(&pidUnresolved,1);
        bool wanted = false;
        if (processName.length) {
            for (NSString *n in want) if (n.length && [processName containsString:n]) { wanted = true; break; }
            if (!wanted) { __sync_fetch_and_add(&filtered, 1); return true; }
        } else if (!metadataOnly) {
            NSNumber *unknownKey = @(pid); bool keepSample = false;
            @synchronized (sampledUnknownPIDs) {
                if (![sampledUnknownPIDs containsObject:unknownKey] && sampledUnknownPIDs.count < 32) {
                    [sampledUnknownPIDs addObject:unknownKey]; keepSample = true;
                }
            }
            __sync_fetch_and_add(&pidUnresolved, 1);
            if (keepSample) __sync_fetch_and_add(&unknownSampled, 1);
            else { __sync_fetch_and_add(&unknownSuppressed, 1); return true; }
        }
        // log2: iPadOS 27's entry holds the image UUID inline (16 bytes), so the path pointer is at +32 and the message at +56
        // (log1 read +24 and saw the UUID's second half); the older layout (+24 / +48) is still accepted.
        // gest2 (t1: 0 lines of 390802, +24 held 0xa25a4c00000001): the first pointer among +24..+48 whose bytes read as an absolute
        // path is the image path, and the message union starts 24 bytes after it (activity and parent ids) in every layout seen.
        // perf12: some entries hold no path at all (a crash in strlen on 0x5d9b00000000 killed the helper mid-round): the bytes are
        // copied with vm_read_overwrite (which fails on an unmapped address instead of faulting) and must look like an absolute path.
        static const size_t kPathOffsets[] = {28, 32, 24, 40, 48};   // ipadn11: 28 on 24A446 (packed header: pointers start at +20)
        size_t pathAt = 0, messageAt = 0;
        const char *path = NULL;
        char pathCopy[256] = {};
        for (size_t k = 0; k < sizeof kPathOffsets / sizeof kPathOffsets[0] && !pathAt; ++k) {
            const char *candidate = NULL;
            if (!copyTaskBytes((const char *)entry + kPathOffsets[k], &candidate, sizeof candidate)) continue;
            if ((uintptr_t)candidate < 0x100000000ull || (uintptr_t)candidate > 0x7fffffffffffull) continue;
            vm_size_t got = 0;
            const size_t room = 4096 - ((uintptr_t)candidate & 4095);
            memset(pathCopy, 0, sizeof pathCopy);
            if (vm_read_overwrite(mach_task_self(), (vm_address_t)candidate, room < sizeof pathCopy - 1 ? room : sizeof pathCopy - 1,
                                  (vm_address_t)pathCopy, &got) != KERN_SUCCESS || pathCopy[0] != '/') continue;
            path = candidate; pathAt = kPathOffsets[k]; messageAt = pathAt + 24;
        }
        if (!metadataOnly && seen <= 2) report(@"oslog entry type %x pid %d path@%zu %p", type, pid, pathAt, path);
        NSString *pathName = path ? [@(pathCopy) lastPathComponent] : nil;
        NSString *image = processName.length ? processName : pathName;
        if (path) __sync_fetch_and_add(&pathValid, 1);
        else if (processName.length) { __sync_fetch_and_add(&procNameFallback, 1); messageAt = 56; }
        else messageAt = 56;
        if (!metadataOnly && !processName.length && pathName.length) {
            for (NSString *n in want) if (n.length && [pathName containsString:n]) { wanted = true; break; }
            if (!wanted) { __sync_fetch_and_add(&filtered, 1); return true; }
        }
        if (!processName.length && !pathName.length) {
            image = [NSString stringWithFormat:@"unknown[%d]", pid];
        }
        if (!metadataOnly && pathName.length && processName.length && ![pathName isEqualToString:processName] &&
            ![pathName containsString:processName] && ![processName containsString:pathName]) {
            __sync_fetch_and_add(&nameMismatch, 1); return true;
        }
        if (!(messageAt == 48 || messageAt == 52 || messageAt == 56 || messageAt == 64 || messageAt == 72)) {
            __sync_fetch_and_add(&invalidOffset, 1); return true;
        }
        X910OSLogMessagePrefix messagePrefix = {};
        if (!copyTaskBytes((const char *)entry + messageAt, &messagePrefix, sizeof messagePrefix)) {
            __sync_fetch_and_add(&invalidHeader, 1); return true;
        }
        // ipadn7: entries without an image path (every one on this build) were read at +56 and failed the timestamp test; take the
        // first of the known offsets whose prefix holds a plausible time of day.
        if (!path) {   // ipadn11: no readable path: the 24A446 layout has the message at +52
            X910OSLogMessagePrefix p = {};
            if (copyTaskBytes((const char *)entry + 52, &p, sizeof p) && p.timestamp && p.tv_gmt.tv_sec > 946684800LL && p.tv_gmt.tv_sec < 4102444800LL) { messagePrefix = p; messageAt = 52; }
        }
        // ipadn12: on 24A446 16 bytes follow `offset` (format at +88, buffer +96, size +104, private +112/+120, subsystem +128, category +136).
        uint8_t raw[256] = {}; bool packed = false;
        if (messageAt == 52 && copyTaskBytes((const char *)entry + 52, raw, sizeof raw)) {
            packed = true;
            memcpy(&messagePrefix.format, raw + 88, 8); memcpy(&messagePrefix.buffer, raw + 96, 8); memcpy(&messagePrefix.buffer_size, raw + 104, 8);
            messagePrefix.private_data = NULL; messagePrefix.private_data_size = 0;
            memcpy(&messagePrefix.subsystem, raw + 128, 8); memcpy(&messagePrefix.category, raw + 136, 8);
            memset(raw + 112, 0, 16);
        }
        const int64_t eventSeconds = (int64_t)messagePrefix.tv_gmt.tv_sec;
        const int64_t eventMicroseconds = (int64_t)messagePrefix.tv_gmt.tv_usec;
        if (!messagePrefix.timestamp || eventSeconds < 946684800LL || eventSeconds > 4102444800LL ||
            eventMicroseconds < 0 || eventMicroseconds >= 1000000LL) {
            __sync_fetch_and_add(&invalidTimestamp, 1); return true;
        }
        if (!validOSLogMessagePrefix(&messagePrefix)) {
            __sync_fetch_and_add(&invalidHeader, 1); return true;
        }
        NSString *subsystem = stringFromTaskPointer(messagePrefix.subsystem) ?: @"-";
        NSString *category = stringFromTaskPointer(messagePrefix.category) ?: @"-";
        if (metadataOnly && !processName.length) {
            NSString *lower = subsystem.lowercaseString;
            if (![lower containsString:@"applemediaservices"] && ![lower containsString:@"storeservices"] &&
                ![lower containsString:@"fairplay"]) {
                __sync_fetch_and_add(&filtered, 1); return true;
            }
        }
        if (__sync_fetch_and_add(&lines, 0) >= (uint64_t)most) return true;
        const bool catalogNetwork = catalogTrace &&
            ([subsystem caseInsensitiveCompare:@"com.apple.CFNetwork"] == NSOrderedSame ||
             [subsystem caseInsensitiveCompare:@"com.apple.network"] == NSOrderedSame);
        if (catalogNetwork) {
            NSString *formatText = stringFromTaskPointer(messagePrefix.format);
            if ([formatText containsString:@"Request Headers"] || [formatText containsString:@"Request Body"] ||
                [formatText containsString:@"response with headers"] || [formatText containsString:@"response body"]) return true;
        }
        X910OSLogMessagePrefix publicMessage = messagePrefix;
        publicMessage.private_data = NULL;
        publicMessage.private_data_size = 0;
        char *message = packed ? format(raw) : format(&publicMessage);
        if (message) {
            const size_t messageLength = strnlen(message, 4096);
            NSString *text = messageLength && messageLength < 4096 ?
                [[NSString alloc] initWithBytes:message length:messageLength encoding:NSUTF8StringEncoding] : nil;
            free(message);
            if (!text.length) { __sync_fetch_and_add(&decodeError, 1); return true; }
            if (metadataOnly) {
                const bool catalogProcess = catalogTrace && processName.length && [want containsObject:processName];
                if (ownTrace && pid == getpid() && [subsystem isEqualToString:@"org.unixnu.x910.activity-control"] &&
                    [@[@"outside", @"group_a1", @"group_a2", @"group_b", @"child_a"] containsObject:text]) {
                    NSString *fields = catalogActivityFields(entry, pathAt, messageAt, activityGroups);
                    @synchronized(metadataRecords) {
                        if (!__atomic_load_n(&metadataClosed, __ATOMIC_ACQUIRE))
                            amsDiagStore(metadataRecords, [NSString stringWithFormat:@"catalogactivitycontrol marker=%@ %@", text, fields]);
                    }
                }
                for(NSTextCheckingResult *match in [errorRE matchesInString:text options:0 range:NSMakeRange(0,text.length)]) {
                    NSString *domain=[text substringWithRange:[match rangeAtIndex:1]];
                    NSInteger code=[[text substringWithRange:[match rangeAtIndex:2]] integerValue];
                    NSMutableArray *tags=[NSMutableArray array];
                    NSString *lower=text.lowercaseString;
                    for(NSString *term in @[@"authentication",@"account",@"bag",@"missing",@"network",@"mescal",@"signature",@"anisette",@"url",@"token",@"forbidden",@"unauthorized",@"certificate",@"timeout",@"not found"])
                        if([lower containsString:term])[tags addObject:term];
                    @synchronized(metadataRecords) { if(!__atomic_load_n(&metadataClosed,__ATOMIC_ACQUIRE))
                        amsDiagStore(metadataRecords,[NSString stringWithFormat:@"amsreason domain=%@ code=%ld tags=%@",domain,(long)code,[tags componentsJoinedByString:@","]]); }
                    @synchronized(metadataRecords) { if(!__atomic_load_n(&metadataClosed,__ATOMIC_ACQUIRE))
                        amsDiagStore(metadataRecords,[NSString stringWithFormat:@"amserror domain=%@ code=%ld",domain,(long)code]); }
                }
                for (NSString *record in x910AMSFailureMetadata(text)) {
                    NSString *attributed = record;
                    if (catalogProcess) {
                        NSString *fields = catalogActivityFields(entry, pathAt, messageAt, activityGroups);
                        attributed = [record stringByAppendingFormat:@" process=%@ event_us=%lld %@",
                            processName, (long long)(eventSeconds * 1000000 + eventMicroseconds), fields];
                    }
                    @synchronized(metadataRecords) {
                        if (!__atomic_load_n(&metadataClosed,__ATOMIC_ACQUIRE)) amsDiagStore(metadataRecords, attributed);
                    }
                }
                if (catalogProcess && catalogNetwork && [subsystem caseInsensitiveCompare:@"com.apple.network"] == NSOrderedSame) {
                    NSArray<NSString *> *connection = catalogConnectionStart(text);
                    if (connection) {
                        NSString *key = [NSString stringWithFormat:@"%d:%@", pid, connection[0]];
                        @synchronized (connectionHosts) {
                            NSString *known = connectionHosts[key];
                            if (known && ![known isEqualToString:connection[1]]) [ambiguousConnections addObject:key];
                            if (!known && connectionHosts.count < 128) connectionHosts[key] = connection[1];
                        }
                    }
                }
                if (catalogProcess) {
                    struct x910_catalog_status status = x910AMSCatalogStatus(text);
                    if (status.status) {
                        NSString *fields = catalogActivityFields(entry, pathAt, messageAt, activityGroups);
                        @synchronized(metadataRecords) {
                            if (!__atomic_load_n(&metadataClosed,__ATOMIC_ACQUIRE)) {
                                amsDiagStore(metadataRecords, [NSString stringWithFormat:@"catalogstatus process=%@ service=%@ status=%ld route=%@ origin=%@ endpoint=%lu published_origin=%d published_path=%d %@ peer=%lu punctuation_candidate=%lu",
                                    processName, status.service, (long)status.status, status.route, status.origin,
                                    (unsigned long)status.endpoint, status.publishedOrigin, status.publishedPath, fields,
                                    (unsigned long)status.peer, (unsigned long)status.punctuationCandidate]);
                            }
                        }
                    }
                }
                if (catalogProcess && catalogNetwork &&
                    ([text hasPrefix:@"Task <"] || [text hasPrefix:@"AppSSO will manage "])) {
                    NSTextCheckingResult *response = [httpResponseRE firstMatchInString:text options:0 range:NSMakeRange(0, text.length)];
                    NSString *event = nil;
                    if (response.numberOfRanges == 2) {
                        event = [NSString stringWithFormat:@"http_response status=%@", [text substringWithRange:[response rangeAtIndex:1]]];
                    } else if ([text containsString:@" summary for "]) {
                        NSTextCheckingResult *summary = [httpSummaryRE firstMatchInString:text options:0 range:NSMakeRange(0, text.length)];
                        if (summary.numberOfRanges == 2) {
                            NSString *source = @"unknown";
                            if ([text containsString:@"cache_hit=true"] || [text containsString:@"cache_hit=1"]) source = @"cache";
                            else if ([text containsString:@"cache_hit=false"] || [text containsString:@"cache_hit=0"]) source = @"network";
                            event = [NSString stringWithFormat:@"summary status=%@ source=%@", [text substringWithRange:[summary rangeAtIndex:1]], source];
                            if ([source isEqualToString:@"network"]) {
                                NSTextCheckingResult *connection = [httpConnectionRE firstMatchInString:text options:0 range:NSMakeRange(0, text.length)];
                                if (connection) {
                                    NSString *key = [NSString stringWithFormat:@"%d:%@", pid, [text substringWithRange:[connection rangeAtIndex:1]]];
                                    @synchronized (connectionHosts) {
                                        NSString *host = connectionHosts[key];
                                        if (host.length && ![ambiguousConnections containsObject:key]) {
                                            event = [event stringByAppendingFormat:@" connection_service=%@", catalogServiceForHost(host)];
                                        }
                                    }
                                }
                            }
                        }
                    } else if ([text containsString:@" resuming, timeouts("]) {
                        event = @"resumed";
                    } else if ([text containsString:@" upload started"]) {
                        event = @"upload_started";
                    } else if ([text containsString:@" finished successfully"]) {
                        event = @"finished_successfully";
                    } else {
                        event = catalogTransportChallenge(text);
                        if (!event && [text containsString:@" finished with error"]) event = @"finished_with_error";
                    }
                    if (event) {
                        @synchronized(metadataRecords) {
                            if (!__atomic_load_n(&metadataClosed,__ATOMIC_ACQUIRE)) {
                                NSString *task = catalogTransportTaskKey(text);
                                NSNumber *ordinal = nil;
                                if (task) {
                                    NSString *key = [NSString stringWithFormat:@"%d:%@", pid, task];
                                    ordinal = httpTasks[key];
                                    if (!ordinal && httpTasks.count < 64) {
                                        ordinal = @(httpTasks.count + 1);
                                        httpTasks[key] = ordinal;
                                    }
                                }
                                NSString *fields = catalogActivityFields(entry, pathAt, messageAt, activityGroups);
                                amsDiagStore(metadataRecords, [NSString stringWithFormat:@"catalogtransport process=%@ stage=%@ task=%lu event_us=%lld %@",
                                    processName, event, (unsigned long)ordinal.unsignedIntegerValue,
                                    (long long)(eventSeconds * 1000000 + eventMicroseconds), fields]);
                            }
                        }
                    }
                }
                if (catalogProcess && (storefrontTrace || [processName isEqualToString:@"itunesstored"] ||
                    [processName isEqualToString:@"Music"] || [processName isEqualToString:@"itunescloudd"] ||
                    [processName isEqualToString:@"musicd"])) {
                    NSString *lower = text.lowercaseString;
                    NSString *storeState = catalogStorefrontMarker(lower);
                    if (!storeState && [lower containsString:@"guid"] &&
                        ([lower containsString:@"bag was not provided"] || [lower containsString:@"no bag provided"] ||
                         [lower containsString:@"bag is missing"])) storeState = @"guid_bag_absent";
                    else if (!storeState && [lower containsString:@"guid"] &&
                             ([lower containsString:@"skipping"] || [lower containsString:@"failed"])) storeState = @"guid_not_added";
                    else if (!storeState && [lower containsString:@"prewarm"]) storeState =
                        [lower containsString:@"cancel"] ? @"prewarm_cancel" : @"prewarm";
                    else if (!storeState && [lower containsString:@"appsso"]) storeState = @"app_sso";
                    if (storeState) {
                        NSString *fields = catalogActivityFields(entry, pathAt, messageAt, activityGroups);
                        @synchronized (metadataRecords) {
                            if (!__atomic_load_n(&metadataClosed, __ATOMIC_ACQUIRE)) {
                                amsDiagStore(metadataRecords, [NSString stringWithFormat:@"storetrace process=%@ stage=%@ event_us=%lld %@",
                                    processName, storeState, (long long)(eventSeconds * 1000000 + eventMicroseconds), fields]);
                            }
                        }
                    }
                }
                unsigned state = x910_ams_state(text.UTF8String);
                if (!state) return true;
                // Never emit decoded text, category, subsystem, PID, task hex or pointers.
                unsigned ordinal = 0;
                NSTextCheckingResult *match = [amsTaskRE firstMatchInString:text options:0 range:NSMakeRange(0,text.length)];
                if (match.numberOfRanges == 2) {
                    NSString *key = [NSString stringWithFormat:@"%d:%@",pid,[text substringWithRange:[match rangeAtIndex:1]]];
                    @synchronized(amsTasks) {
                        NSNumber *known = amsTasks[key];
                        if (!known && amsTasks.count < 128) { known = @(amsTasks.count + 1); amsTasks[key] = known; }
                        ordinal = known.unsignedIntValue;
                    }
                }
                @synchronized(metadataRecords) {
                    if (!__atomic_load_n(&metadataClosed,__ATOMIC_ACQUIRE)) {
                        amsDiagStore(metadataRecords,[NSString stringWithFormat:@"amsdiag event=%lld.%06lld state=%u task=%u", (long long)eventSeconds,
                            (long long)eventMicroseconds, state, ordinal]);
                        __sync_fetch_and_add(&lines,1);
                    }
                }
                return true;
            }
            if (text.length > 300) text = [text substringToIndex:300];
            report(@"log event=%lld.%06lld process=%@[%d] type=0x%x source=%@ subsystem=%@ category=%@: %@",
                   (long long)eventSeconds, (long long)eventMicroseconds, image, pid, type,
                   path ? (processName.length ? @"imagepath+proc_name" : @"imagepath") :
                          (processName.length ? @"proc_name" : @"unresolved"), subsystem, category, text);
            __sync_fetch_and_add(&lines, 1);
        } else __sync_fetch_and_add(&decodeError, 1);
        return true;
    });
    if (!stream) { report(@"oslog: no stream (flags %x)", flags); return false; }
    resume(stream);
    if (background) {   // oslogbg: the script goes on; the stream ends by itself after <s> seconds
        void (^finishCapture)(void) = ^{
            if (metadataOnly) {
                @synchronized(metadataRecords) {
                    if (!__sync_bool_compare_and_swap(&metadataClosed,0,1)) return;
                }
            } else cancel(stream);
            NSString *summary = [NSString stringWithFormat:@"oslogbg %u s %@ flags %x: events %llu lines %llu imagepath %llu proc_name %llu unresolved_pid %llu unknown_sampled %llu unknown_suppressed %llu name_mismatch %llu filtered %llu bad_entry %llu bad_offset %llu bad_header %llu bad_timestamp %llu decode_error %llu",
                   seconds, names, flags, (unsigned long long)seen, (unsigned long long)lines,
                   (unsigned long long)pathValid, (unsigned long long)procNameFallback,
                   (unsigned long long)pidUnresolved, (unsigned long long)unknownSampled,
                   (unsigned long long)unknownSuppressed, (unsigned long long)nameMismatch, (unsigned long long)filtered,
                   (unsigned long long)invalidEntry, (unsigned long long)invalidOffset,
                   (unsigned long long)invalidHeader, (unsigned long long)invalidTimestamp,
                   (unsigned long long)decodeError];
            if (metadataOnly) {
                amsDiagStore(metadataRecords,summary);
                __atomic_store_n(&gAmsDiagActive,0,__ATOMIC_RELEASE);
                // Cancellation may block on this port. Freeze and publish first.
                dispatch_async(dispatch_get_global_queue(0,0), ^{ cancel(stream); });
            } else report(@"%@",summary);
        };
        if (metadataOnly) gAmsDiagFinish = finishCapture;
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)seconds * NSEC_PER_SEC), dispatch_get_global_queue(0, 0), finishCapture);
        return true;
    }
    sleep(seconds);
    cancel(stream);
    usleep(100000);
    report(@"oslog %u s %@ flags %x: events %llu lines %llu imagepath %llu proc_name %llu unresolved_pid %llu unknown_sampled %llu unknown_suppressed %llu name_mismatch %llu filtered %llu bad_entry %llu bad_offset %llu bad_header %llu bad_timestamp %llu decode_error %llu",
           seconds, names, flags, (unsigned long long)seen, (unsigned long long)lines,
           (unsigned long long)pathValid, (unsigned long long)procNameFallback,
           (unsigned long long)pidUnresolved, (unsigned long long)unknownSampled,
           (unsigned long long)unknownSuppressed, (unsigned long long)nameMismatch, (unsigned long long)filtered,
           (unsigned long long)invalidEntry, (unsigned long long)invalidOffset,
           (unsigned long long)invalidHeader, (unsigned long long)invalidTimestamp,
           (unsigned long long)decodeError);
    return true;
}

static bool parseUnsignedBounded(const char *text, unsigned minimum, unsigned maximum, unsigned *value) {
    if (!text || !text[0] || !value) return false;
    char *end = NULL; errno = 0;
    const unsigned long parsed = strtoul(text, &end, 10);
    if (errno || end == text || !end || *end || parsed < minimum || parsed > maximum) return false;
    *value = (unsigned)parsed;
    return true;
}

static bool validOSLogProcessList(NSString *names) {
    if (!names.length || names.length > 512) return false;
    NSArray<NSString *> *parts = [names componentsSeparatedByString:@","];
    if (!parts.count || parts.count > 32) return false;
    NSCharacterSet *allowed = [NSCharacterSet characterSetWithCharactersInString:
                               @"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-"];
    for (NSString *part in parts) {
        if (!part.length || part.length > 32 || [part rangeOfCharacterFromSet:allowed.invertedSet].location != NSNotFound) return false;
    }
    return true;
}

// Standalone diagnostic entry point. It deliberately bypasses the normal helper startup path,
// including sysctl changes, applyTweaks(), importFiles(), and the TCP 7910 listener.
static int oslogOnceMain(int argc, char **argv) {
    unsigned duration = 0, maxLines = 2500;
    NSString *names = nil;
    for (int i = 2; i < argc; i++) {
        if (!strcmp(argv[i], "--duration") && i + 1 < argc) {
            if (!parseUnsignedBounded(argv[++i], 1, 90, &duration)) return 2;
        } else if (!strcmp(argv[i], "--processes") && i + 1 < argc) {
            names = [NSString stringWithUTF8String:argv[++i]];
        } else if (!strcmp(argv[i], "--max") && i + 1 < argc) {
            if (!parseUnsignedBounded(argv[++i], 1, 3000, &maxLines)) return 2;
        } else {
            return 2;
        }
    }
    if (!duration || !validOSLogProcessList(names)) {
        fprintf(stderr, "usage: x910-helper --oslog-once --duration 1..90 --processes name[,name...] [--max 1..3000]\n");
        return 2;
    }
    report(@"oslog-once start duration=%u processes=%@ max=%u flags=0x180", duration, names, maxLines);
    if (!oslogFor(duration, names, 0x180, (int)maxLines, false, false, -1)) return 1;
    report(@"oslog-once complete");
    return 0;
}

// apps1 sweep: whether a process whose short name (p_comm, 16 characters) starts with <name> is running, e.g. after open-fbs, so a
// launch that dies at once is told from one that stays.
static void alive(NSString *name) {
    int mib[3] = {CTL_KERN, KERN_PROC, KERN_PROC_ALL};
    size_t len = 0;
    if (sysctl(mib, 3, NULL, &len, NULL, 0)) { report(@"alive %@: sysctl failed", name); return; }
    len += 32 * sizeof(struct kinfo_proc);
    struct kinfo_proc *procs = malloc(len);
    if (!procs || sysctl(mib, 3, procs, &len, NULL, 0)) { free(procs); report(@"alive %@: sysctl failed", name); return; }
    const char *want = name.UTF8String;
    const size_t wantLen = strlen(want) < MAXCOMLEN ? strlen(want) : MAXCOMLEN;
    NSMutableArray *pids = [NSMutableArray array];
    for (size_t i = 0; i < len / sizeof(struct kinfo_proc); ++i)
        if (!strncmp(procs[i].kp_proc.p_comm, want, wantLen)) [pids addObject:@(procs[i].kp_proc.p_pid)];
    free(procs);
    report(@"alive %@ -> %@", name, pids.count ? [pids componentsJoinedByString:@","] : @"none");
}

// perf11: memory by process (phys_footprint from proc_pid_rusage, top N) and the system's page counts (vm_statistics64, 4 KiB pages
// here): the owner's use15 session hit page shortage at ~10 min with backboardd at 3.2 GB resident and 4.6 GB wired.
#include <sys/resource.h>
extern int proc_listallpids(void *buffer, int buffersize);
extern int proc_pid_rusage(int pid, int flavor, rusage_info_t *buffer);
#include <mach/mach_host.h>
static void memReport(int top) {
    vm_statistics64_data_t vm = {}; mach_msg_type_number_t count = HOST_VM_INFO64_COUNT;
    host_statistics64(mach_host_self(), HOST_VM_INFO64, (host_info64_t)&vm, &count);
    vm_size_t page = 0; host_page_size(mach_host_self(), &page);
    const double mb = (double)page / 1048576.0;
    NSMutableString *row = [NSMutableString stringWithFormat:@"mem free %.0f active %.0f inactive %.0f wired %.0f compressed %.0f speculative %.0f MB |",
        vm.free_count * mb, vm.active_count * mb, vm.inactive_count * mb, vm.wire_count * mb, vm.compressor_page_count * mb, vm.speculative_count * mb];
    int n = proc_listallpids(NULL, 0); if (n <= 0) { report(@"%@ no pids", row); return; }
    pid_t *pids = calloc((size_t)n + 64, sizeof(pid_t)); n = proc_listallpids(pids, (int)((n + 64) * sizeof(pid_t)));
    NSMutableArray *list = [NSMutableArray array];
    for (int i = 0; i < n; i++) {
        struct rusage_info_v4 ri = {};
        if (proc_pid_rusage(pids[i], RUSAGE_INFO_V4, (rusage_info_t *)&ri)) continue;
        char name[64] = ""; proc_name(pids[i], name, sizeof name);
        [list addObject:@[@(ri.ri_phys_footprint), @(pids[i]), @(name)]];
    }
    free(pids);
    [list sortUsingComparator:^NSComparisonResult(NSArray *a, NSArray *b) {return [b[0] compare:a[0]];}];
    for (int i = 0; i < (int)list.count && i < top; i++)
        [row appendFormat:@" %@[%@] %.0f", list[i][2], list[i][1], [list[i][0] doubleValue] / 1048576.0];
    report(@"%@", row);
}

// night11: CPU by process over a window (proc_pid_rusage user+system time, mach units), with wakeups: who keeps the cores busy while
// the tablet looks idle (launchd at ~90 % of a core in perf60a). `top SECONDS N`.
#include <mach/mach_time.h>
static bool lsKeepCheck(NSTimeInterval started, bool write);
static void topReport(int seconds, int top) {
    if (seconds < 1) seconds = 1; if (seconds > 30) seconds = 30;
    mach_timebase_info_data_t tb; mach_timebase_info(&tb);
    int cap = proc_listallpids(NULL, 0) + 256; if (cap <= 256) { report(@"top: no pids"); return; }
    pid_t *pids = calloc((size_t)cap, sizeof(pid_t));
    NSMutableDictionary *before = [NSMutableDictionary dictionary];
    int n = proc_listallpids(pids, (int)(cap * sizeof(pid_t)));
    for (int i = 0; i < n; i++) {
        struct rusage_info_v4 ri = {};
        if (proc_pid_rusage(pids[i], RUSAGE_INFO_V4, (rusage_info_t *)&ri)) continue;
        before[@(pids[i])] = @[@(ri.ri_user_time + ri.ri_system_time), @(ri.ri_interrupt_wkups + ri.ri_pkg_idle_wkups), @(ri.ri_proc_start_abstime)];
    }
    const uint64_t t0 = mach_absolute_time();
    sleep((unsigned)seconds);
    const double span = (double)(mach_absolute_time() - t0);
    n = proc_listallpids(pids, (int)(cap * sizeof(pid_t)));
    NSMutableArray *list = [NSMutableArray array]; double total = 0; int fresh = 0;
    for (int i = 0; i < n; i++) {
        struct rusage_info_v4 ri = {};
        if (proc_pid_rusage(pids[i], RUSAGE_INFO_V4, (rusage_info_t *)&ri)) continue;
        NSArray *b = before[@(pids[i])];
        const BOOL same = b && [b[2] unsignedLongLongValue] == ri.ri_proc_start_abstime;
        if (!same) fresh++;
        const double cpu = (double)(ri.ri_user_time + ri.ri_system_time - (same ? [b[0] unsignedLongLongValue] : 0));
        const uint64_t wk = ri.ri_interrupt_wkups + ri.ri_pkg_idle_wkups - (same ? [b[1] unsignedLongLongValue] : 0);
        char name[64] = ""; proc_name(pids[i], name, sizeof name);
        total += cpu;
        [list addObject:@[@(cpu), @(pids[i]), @(name), @(wk), @(same)]];
    }
    free(pids);
    [list sortUsingComparator:^NSComparisonResult(NSArray *a, NSArray *b) {return [b[0] compare:a[0]];}];
    NSMutableString *row = [NSMutableString stringWithFormat:@"top %d s: %d procs (%d new), all %.0f%% of one core |", seconds, n, fresh, 100.0 * total / span];
    for (int i = 0; i < (int)list.count && i < top; i++)
        [row appendFormat:@" %@[%@]%@ %.1f%% wk %@", list[i][2], list[i][1], [list[i][4] boolValue] ? @"" : @"*", 100.0 * [list[i][0] doubleValue] / span, list[i][3]];
    (void)tb;
    report(@"%@", row);
}

static io_service_t backlightService(void) {
    io_service_t s = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("AppleARMBacklight"));
    if (!s) s = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("X910Backlight"));
    return s;
}
static void blInfo(void) {
    io_service_t s = backlightService();
    if (!s) { report(@"blinfo: no AppleARMBacklight/X910Backlight service"); }
    else {
        io_name_t cls = ""; IOObjectGetClass(s, cls);
        CFTypeRef control = IORegistryEntryCreateCFProperty(s, CFSTR("backlight-control"), kCFAllocatorDefault, 0);
        CFTypeRef params = IORegistryEntryCreateCFProperty(s, CFSTR("IODisplayParameters"), kCFAllocatorDefault, 0);
        report(@"blinfo: service class %s conforms=%d control=%@ params=%@", cls, IOObjectConformsTo(s, "AppleARMBacklight"), control, params);
        if (control) CFRelease(control); if (params) CFRelease(params);
        IOObjectRelease(s);
    }
    io_service_t fb = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("IOMobileFramebuffer"));
    if (fb) {
        io_name_t cls = ""; IOObjectGetClass(fb, cls);
        CFTypeRef level = IORegistryEntryCreateCFProperty(fb, CFSTR("IOMFBBrightnessLevel"), kCFAllocatorDefault, 0);
        report(@"blinfo: framebuffer class %s IOMFBBrightnessLevel=%@", cls, level);
        if (level) CFRelease(level);
        IOObjectRelease(fb);
    } else report(@"blinfo: no IOMobileFramebuffer service");
}
static void blSet(int level) {
    io_service_t s = backlightService();
    if (!s) { report(@"bl: no backlight service"); return; }
    NSDictionary *props = @{@"brightness": @(level), @"FadePeriod": @0};
    // Not in the iOS SDK headers (it is in IOKit's export list): looked up at run time.
    kern_return_t (*setProps)(io_registry_entry_t, CFTypeRef) = dlsym(RTLD_DEFAULT, "IORegistryEntrySetCFProperties");
    kern_return_t kr = setProps ? setProps(s, (__bridge CFTypeRef)props) : 0xdead;
    report(@"bl %d -> %x", level, kr);
    IOObjectRelease(s);
}

// BackBoardServices' brightness client (what Control Center and Settings use): looked up at run time.
static float (*pBksGet)(void); static void (*pBksSet)(float, int);
static bool loadBks(void) {
    if (pBksGet) return true;
    void *h = dlopen("/System/Library/PrivateFrameworks/BackBoardServices.framework/BackBoardServices", RTLD_NOW);
    if (!h) { report(@"BackBoardServices missing: %s", dlerror()); return false; }
    pBksGet = dlsym(h, "BKSDisplayBrightnessGetCurrent"); pBksSet = dlsym(h, "BKSDisplayBrightnessSet");
    if (!pBksGet || !pBksSet) { report(@"BKS symbols missing %p %p", pBksGet, pBksSet); return false; }
    return true;
}
static void bksWatch(unsigned seconds, bool forward) {
    if (!loadBks()) return;
    float last = -1; unsigned same = 0;
    for (unsigned i = 0; i < seconds * 4; ++i) {
        float v = pBksGet();
        if (v != last) { report(@"bks %.3f", v); last = v; same = 0; if (forward) blSet((int)(v * 2047)); }
        else if (++same == 40) { report(@"bks steady %.3f", v); }
        usleep(250000);
    }
}
#include <sys/stat.h>
// Runs only when the boot arguments carry x910-helper=1 (test rounds); the use menus ship the same addon without it.
static bool enabledByBootArgs(void) {
    char args[1024] = ""; size_t n = sizeof args;
    if (sysctlbyname("kern.bootargs", args, &n, NULL, 0) != 0) return false;
    return strstr(args, "x910-helper=1") != NULL;
}
static bool bootArgHas(const char *needle) {
    char args[1024] = ""; size_t n = sizeof args;
    if (sysctlbyname("kern.bootargs", args, &n, NULL, 0) != 0) return false;
    return strstr(args, needle) != NULL;
}
// x910-tweaks=1 (use menus too): persistent preferences the owner would otherwise set by hand. Safari's "Prefer Page Rendering Updates
// near 60fps" feature flag (WebKit PreferPageRenderingUpdatesNear60FPSEnabled, on by default: Safari renders at 60 on a 120 Hz panel) is
// turned off in Safari's defaults under the three key forms WebKit's feature-flag UIs use. Written straight into mobile's plist (merged,
// atomically, owned by mobile) at boot, before cfprefsd has loaded the domain.
static void applyTweaks(void) {
    NSString *path = @"/private/var/mobile/Library/Preferences/com.apple.mobilesafari.plist";
    NSMutableDictionary *prefs = [NSMutableDictionary dictionaryWithContentsOfFile:path] ?: [NSMutableDictionary dictionary];
    NSArray *keys = @[@"WebKitPreferPageRenderingUpdatesNear60FPSEnabled", @"WebKitExperimentalPreferPageRenderingUpdatesNear60FPSEnabled",
                      @"WebKitInternalDebugPreferPageRenderingUpdatesNear60FPSEnabled"];
    bool changed = false;
    for (NSString *key in keys) { if (![prefs[key] isKindOfClass:NSNumber.class] || [prefs[key] boolValue]) { prefs[key] = @NO; changed = true; } }
    if (!changed) { report(@"tweaks: safari keys already set"); return; }
    NSError *error = nil;
    NSData *data = [NSPropertyListSerialization dataWithPropertyList:prefs format:NSPropertyListBinaryFormat_v1_0 options:0 error:&error];
    BOOL ok = data && [data writeToFile:path options:NSDataWritingAtomic error:&error];
    if (ok) chown(path.fileSystemRepresentation, 501, 501), chmod(path.fileSystemRepresentation, 0644);
    report(@"tweaks: safari 120 fps keys -> %d %@", ok, error ?: @"");
}
// files1 (use menus too): every file the addon puts in /private/var/ngpu/etc/x910/files goes into the Files app's "On My iPad"
// (the FileProvider LocalStorage app group container, "File Provider Storage"), owned by mobile, unless a file of the same name and size
// is already there. The container may not exist until Files or its provider runs: it is looked for every 10 s for up to 20 min.
// files2: files3 never found the container (its "File Provider Storage" appeared only when Safari saved a download into it, at
// AppGroup/<uuid>/File Provider Storage/Downloads): match the identifier loosely, accept the group that already holds a
// "File Provider Storage" directory, and report the identifiers seen when nothing matches.
static NSString *localStorage(bool reportMiss) {
    NSString *root = @"/private/var/mobile/Containers/Shared/AppGroup";
    NSFileManager *fm = [NSFileManager defaultManager];
    NSMutableArray *seen = [NSMutableArray array];
    for (NSString *uuid in [fm contentsOfDirectoryAtPath:root error:nil] ?: @[]) {
        NSString *dir = [root stringByAppendingPathComponent:uuid];
        if ([fm fileExistsAtPath:[dir stringByAppendingPathComponent:@"File Provider Storage"]]) return dir;
        NSDictionary *meta = [NSDictionary dictionaryWithContentsOfFile:[dir stringByAppendingPathComponent:@".com.apple.mobile_container_manager.metadata.plist"]];
        NSString *ident = [meta[@"MCMMetadataIdentifier"] isKindOfClass:NSString.class] ? meta[@"MCMMetadataIdentifier"] : nil;
        if ([ident rangeOfString:@"FileProvider.LocalStorage" options:NSCaseInsensitiveSearch].location != NSNotFound) return dir;
        if ([ident rangeOfString:@"FileProvider" options:NSCaseInsensitiveSearch].location != NSNotFound) [seen addObject:ident];
    }
    if (reportMiss) report(@"files: no LocalStorage group yet; FileProvider groups seen: %@", seen.count ? [seen componentsJoinedByString:@","] : @"none");
    return nil;
}
static void importFiles(void) {
    NSFileManager *fm = [NSFileManager defaultManager];
    NSString *source = @"/private/var/ngpu/etc/x910/files";
    NSArray<NSString *> *names = [fm contentsOfDirectoryAtPath:source error:nil];
    if (!names.count) return;
    NSString *group = nil;
    for (int i = 0; i < 120 && !(group = localStorage(i == 0 || i == 119)); ++i) sleep(10);
    if (!group) { report(@"files: no LocalStorage container after 20 min"); return; }
    NSString *dest = [group stringByAppendingPathComponent:@"File Provider Storage"];
    if (![fm fileExistsAtPath:dest]) {
        [fm createDirectoryAtPath:dest withIntermediateDirectories:YES attributes:nil error:nil];
        chown(dest.fileSystemRepresentation, 501, 501); chmod(dest.fileSystemRepresentation, 0755);
    }
    for (NSString *name in names) {
        NSString *from = [source stringByAppendingPathComponent:name], *to = [dest stringByAppendingPathComponent:name];
        NSDictionary *a = [fm attributesOfItemAtPath:from error:nil], *b = [fm attributesOfItemAtPath:to error:nil];
        if (b && [a[NSFileSize] isEqual:b[NSFileSize]]) { report(@"files: %@ already there", name); continue; }
        [fm removeItemAtPath:to error:nil];
        NSError *error = nil;
        BOOL ok = [fm copyItemAtPath:from toPath:to error:&error];
        if (ok) chown(to.fileSystemRepresentation, 501, 501), chmod(to.fileSystemRepresentation, 0644);
        report(@"files: %@ -> %@ %d %@", name, dest, ok, error ?: @"");
    }
}
// unlock1: the owner had to unlock use7t by hand (the swipe alone did not). Ask SpringBoard whether the screen is locked
// (SBSGetScreenLockStatus(BOOL *passcode) returns the lock state), then try, re-checking after each: SBSOpenSensitiveURLAndUnlock (the
// unlock path SpringBoard itself offers; entitlement com.apple.springboard.opensensitiveurl), a swipe from the very bottom edge, a slower
// longer one. Every attempt and the final state go to the report.
static void unlockDevice(void) {
    void *h = dlopen("/System/Library/PrivateFrameworks/SpringBoardServices.framework/SpringBoardServices", RTLD_NOW);
    BOOL (*lockStatus)(BOOL *) = h ? (BOOL (*)(BOOL *))dlsym(h, "SBSGetScreenLockStatus") : NULL;
    BOOL (*openUnlock)(CFURLRef, BOOL) = h ? (BOOL (*)(CFURLRef, BOOL))dlsym(h, "SBSOpenSensitiveURLAndUnlock") : NULL;
    if (!lockStatus) { report(@"unlock: SBSGetScreenLockStatus missing"); return; }
    BOOL passcode = NO, locked = lockStatus(&passcode);
    report(@"unlock: locked %d passcode %d", locked, passcode);
    for (int attempt = 0; attempt < 4 && locked; ++attempt) {
        NSString *how = @"";
        if (attempt == 0 && openUnlock) {
            BOOL ok = openUnlock((__bridge CFURLRef)[NSURL URLWithString:@"prefs:root=General"], YES);
            how = [NSString stringWithFormat:@"SBSOpenSensitiveURLAndUnlock -> %d", ok];
        } else if (attempt <= 1) {
            swipe(0.5f, 0.995f, 0.5f, 0.35f, 250); how = @"edge swipe 0.995";
        } else if (attempt == 2) {
            swipe(0.5f, 0.98f, 0.5f, 0.2f, 600); how = @"edge swipe 0.98 slow";
        } else {
            tap(0.5f, 0.5f); usleep(500000); swipe(0.5f, 0.999f, 0.5f, 0.3f, 350); how = @"tap + swipe 0.999";
        }
        sleep(3);
        locked = lockStatus(&passcode);
        report(@"unlock attempt %d (%@): locked %d", attempt, how, locked);
    }
}
// ico2 (icons-missing front F2): citest <def|sw|gl> <env|->  the CoreUI icon rasterizer's CIContext sequence in a spawned child;
// icontest <a,b,...> com.apple.graphic-icon.<a> through iconservicesagent (PNGs in Logs/x910-icons); envof <name> CI_/FORCE_ env;
// iconls / iconpurge the IconServices store (root only).
// Child: the exact CoreUI icon-rasterizer sequence ([[CIContext alloc] init] + CIAppleSmithGossettScale + createCGImage,
// CoreUI 0x1bb595264..0x1bb595364 in 24A446), or the two alternative backends.
// gest6 (glyph1): MODE[:FILTER[:SCALE[:W[:H]]]] -- MODE metal (default context), sw (software) or gl; FILTER sg
// (CIAppleSmithGossettScale, CoreUI's glyph downscale), lz (CILanczosScaleTransform) or none; the input is a W x H image (default
// 174 x 174), transparent with a white rounded rectangle inset by a fifth; prints the output's size, opaque and white pixels.
static int ciChild(const char *arg) {
    @autoreleasepool {
        NSArray<NSString *> *p = [@(arg) componentsSeparatedByString:@":"];
        NSString *mode = p[0], *filter = p.count > 1 ? p[1] : @"sg";
        double scale = p.count > 2 ? p[2].doubleValue : 58.0 / 174.0;
        size_t w = p.count > 3 ? (size_t)p[3].integerValue : 174, h = p.count > 4 ? (size_t)p[4].integerValue : 174;
        double aspect = p.count > 5 ? p[5].doubleValue : 1.0;   // CILanczosScaleTransform: x scale = scale * aspect
        NSString *src = p.count > 6 ? p[6] : @"cg";   // cg: the RGBA8 image as is; gamma: through CIGammaAdjust first (an RGBAh
                                                       // intermediate); color: a generated white rectangle (no uploaded texture)
        NSDictionary *opt = nil;
        if ([mode isEqualToString:@"sw"]) opt = @{@"software_renderer": @2};
        else if ([mode isEqualToString:@"gl"]) opt = @{@"kCIContextUseMetalRenderer": @NO};
        CIContext *ctx = opt ? [CIContext contextWithOptions:opt] : [[CIContext alloc] init];
        printf("ctx %s\n", ctx ? ctx.description.UTF8String : "nil"); fflush(stdout);
        if (!ctx) return 2;
        CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB();
        CGContextRef bc = CGBitmapContextCreate(NULL, w, h, 8, w * 4, cs, (CGBitmapInfo)kCGImageAlphaPremultipliedLast);
        CGContextClearRect(bc, CGRectMake(0, 0, w, h));
        CGContextSetRGBFillColor(bc, 1, 1, 1, 1);
        CGPathRef path = CGPathCreateWithRoundedRect(CGRectMake(w / 5.0, h / 5.0, w * 3 / 5.0, h * 3 / 5.0), w / 20.0, h / 20.0, NULL);
        CGContextAddPath(bc, path); CGContextFillPath(bc); CGPathRelease(path);
        CGImageRef srcImage = CGBitmapContextCreateImage(bc); CGContextRelease(bc);
        CIImage *in = [CIImage imageWithCGImage:srcImage]; CGImageRelease(srcImage);
        if ([src isEqualToString:@"gamma"]) in = [in imageByApplyingFilter:@"CIGammaAdjust" withInputParameters:@{@"inputPower": @1.02}];
        else if ([src isEqualToString:@"color"])
            in = [[CIImage imageWithColor:[CIColor colorWithRed:1 green:1 blue:1]] imageByCroppingToRect:CGRectMake(w / 5.0, h / 5.0, w * 3 / 5.0, h * 3 / 5.0)];
        CIImage *out = in;
        if ([filter isEqualToString:@"sg"] || [filter isEqualToString:@"lz"]) {
            CIFilter *f = [CIFilter filterWithName:[filter isEqualToString:@"sg"] ? @"CIAppleSmithGossettScale" : @"CILanczosScaleTransform"];
            if (!f) { printf("no filter %s\n", filter.UTF8String); return 3; }
            [f setValue:in forKey:kCIInputImageKey];
            [f setValue:@(scale) forKey:kCIInputScaleKey];
            if ([filter isEqualToString:@"lz"]) [f setValue:@(aspect) forKey:kCIInputAspectRatioKey];
            out = f.outputImage;
        }
        CGImageRef cg = [ctx createCGImage:out fromRect:out.extent];
        if (!cg) { printf("createCGImage nil\n"); return 4; }
        size_t ow = CGImageGetWidth(cg), oh = CGImageGetHeight(cg);
        uint8_t *px = calloc(ow * oh, 4);
        CGContextRef rc = CGBitmapContextCreate(px, ow, oh, 8, ow * 4, cs, (CGBitmapInfo)kCGImageAlphaPremultipliedLast);
        CGContextDrawImage(rc, CGRectMake(0, 0, ow, oh), cg);
        unsigned long opaque = 0, white = 0, any = 0;
        for (size_t i = 0; i < ow * oh; i++) {
            const uint8_t *q = px + 4 * i;
            if (q[3]) any++;
            if (q[3] > 200) { opaque++; if (q[0] > 230 && q[1] > 230 && q[2] > 230) white++; }
        }
        printf("%s %s %s scale %.4f aspect %.3f in %zux%zu -> cg %zux%zu alpha>0 %lu opaque %lu white %lu\n", mode.UTF8String, filter.UTF8String, src.UTF8String, scale, aspect, w, h,
               ow, oh, any, opaque, white);
        free(px); CGContextRelease(rc); CGImageRelease(cg); CGColorSpaceRelease(cs);
        return 0;
    }
}


// gest9 (switcher1): catest KIND:RADIUS[:SIZE[:BG]] -- Core Animation's own blur in a child, through CARenderer into a shared BGRA8
// Metal texture: KIND none, blur (gaussianBlur filter on a 4-colour image layer), blurn (the same with inputNormalizeEdges, as the
// materials use) or backdrop / backdropn (a CABackdropLayer over the centre half with that filter, as the switcher's home screen
// backdrop). Prints the centre / quadrant pixels, the average colour, transparent and near-black counts.
static int caChild(const char *arg) {
    @autoreleasepool {
        setvbuf(stdout, NULL, _IONBF, 0);
        NSArray<NSString *> *p = [@(arg) componentsSeparatedByString:@":"];
        NSString *kind = p[0];
        double radius = p.count > 1 ? p[1].doubleValue : 30.0;
        size_t W = p.count > 2 ? (size_t)p[2].integerValue : 512, H = p.count > 3 ? (size_t)p[3].integerValue : W;
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) { printf("no device\n"); return 2; }
        id<MTLCommandQueue> q = [dev newCommandQueue];
        if ([kind isEqualToString:@"mips"]) {   // gest10: blit generateMipmaps on a solid BGRA8 / RGBA16F texture, levels read back
            for (int fmt = 0; fmt < 2; fmt++) {
                MTLPixelFormat pf = fmt ? MTLPixelFormatRGBA16Float : MTLPixelFormatBGRA8Unorm;
                size_t bpp = fmt ? 8 : 4;
                MTLTextureDescriptor *md = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:pf width:W height:H mipmapped:YES];
                md.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead; md.storageMode = MTLStorageModeShared;
                id<MTLTexture> mt = [dev newTextureWithDescriptor:md];
                uint8_t *fill = malloc(W * H * bpp);
                for (size_t i = 0; i < W * H; i++) {
                    if (fmt) { uint16_t *h = (uint16_t *)(fill + 8 * i); h[0] = 0x3a66; h[1] = 0x3666; h[2] = 0x2e66; h[3] = 0x3c00; }   // 0.8 0.4 0.1 1
                    else { fill[4 * i] = 50; fill[4 * i + 1] = 100; fill[4 * i + 2] = 200; fill[4 * i + 3] = 255; }
                }
                [mt replaceRegion:MTLRegionMake2D(0, 0, W, H) mipmapLevel:0 withBytes:fill bytesPerRow:W * bpp];
                id<MTLCommandBuffer> mc = [q commandBuffer]; id<MTLBlitCommandEncoder> mb = [mc blitCommandEncoder];
                [mb generateMipmapsForTexture:mt]; [mb endEncoding]; [mc commit]; [mc waitUntilCompleted];
                printf("mips fmt %s levels %lu status %ld:", fmt ? "rgba16f" : "bgra8", (unsigned long)mt.mipmapLevelCount, (long)mc.status);
                for (NSUInteger l = 0; l < mt.mipmapLevelCount; l++) {
                    uint8_t v[8] = {0};
                    size_t lw = MAX(W >> l, 1), lh = MAX(H >> l, 1);
                    [mt getBytes:v bytesPerRow:lw * bpp fromRegion:MTLRegionMake2D(lw / 2, lh / 2, 1, 1) mipmapLevel:l];
                    if (fmt) printf(" L%lu %04x,%04x,%04x,%04x", (unsigned long)l, ((uint16_t *)v)[0], ((uint16_t *)v)[1], ((uint16_t *)v)[2], ((uint16_t *)v)[3]);
                    else printf(" L%lu %d,%d,%d,%d", (unsigned long)l, v[2], v[1], v[0], v[3]);
                }
                printf("\n"); free(fill);
            }
            return 0;
        }
        MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:W height:H mipmapped:NO];
        td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
        td.storageMode = MTLStorageModeShared;
        id<MTLTexture> tex = [dev newTextureWithDescriptor:td];
        CARenderer *r = [CARenderer rendererWithMTLTexture:tex options:@{kCARendererMetalCommandQueue: q}];
        printf("dev %s tex %p renderer %p\n", dev.name.UTF8String, (__bridge void *)tex, (__bridge void *)r);
        if (!tex || !r) return 3;
        CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB();
        CGContextRef bc = CGBitmapContextCreate(NULL, W, H, 8, W * 4, cs, (CGBitmapInfo)kCGImageAlphaPremultipliedLast);
        const CGFloat cols[4][3] = {{1, 0, 0}, {0, 1, 0}, {0, 0, 1}, {1, 1, 0}};
        for (int i = 0; i < 4; i++) {
            CGContextSetRGBFillColor(bc, cols[i][0], cols[i][1], cols[i][2], 1);
            CGContextFillRect(bc, CGRectMake((i & 1) * W / 2.0, (i >> 1) * H / 2.0, W / 2.0, H / 2.0));
        }
        CGImageRef img = CGBitmapContextCreateImage(bc); CGContextRelease(bc);
        Class Filter = NSClassFromString(@"CAFilter");
        id f = nil;
        if (![kind isEqualToString:@"none"] && Filter) {
            f = ((id (*)(id, SEL, id))objc_msgSend)(Filter, sel_registerName("filterWithType:"), @"gaussianBlur");
            [f setValue:@(radius) forKey:@"inputRadius"];
            if ([kind hasSuffix:@"n"]) [f setValue:@YES forKey:@"inputNormalizeEdges"];
        }
        [CATransaction begin];
        [CATransaction setDisableActions:YES];
        CALayer *root = [CALayer layer]; root.frame = CGRectMake(0, 0, W, H);
        root.backgroundColor = CGColorGetConstantColor(kCGColorBlack);
        CALayer *il = [CALayer layer]; il.frame = root.bounds; il.contents = (__bridge id)img;
        [root addSublayer:il];
        if ([kind hasPrefix:@"blur"] && f) [il setValue:@[f] forKey:@"filters"];
        if ([kind hasPrefix:@"backdrop"]) {
            Class BD = NSClassFromString(@"CABackdropLayer");
            CALayer *bd = BD ? [[BD alloc] init] : nil;
            printf("backdrop class %p layer %p\n", (__bridge void *)BD, (__bridge void *)bd);
            if (bd) { bd.frame = CGRectMake(W / 4.0, H / 4.0, W / 2.0, H / 2.0); if (f) [bd setValue:@[f] forKey:@"filters"]; [root addSublayer:bd]; }
        }
        [CATransaction commit];
        [CATransaction flush];
        // gest10: clear the target to grey through Metal first and read it back the same two ways (getBytes and a blit into a
        // shared buffer), so an empty result tells a readback failure from a renderer that drew nothing.
        {
            MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
            rp.colorAttachments[0].texture = tex; rp.colorAttachments[0].loadAction = MTLLoadActionClear;
            rp.colorAttachments[0].storeAction = MTLStoreActionStore; rp.colorAttachments[0].clearColor = MTLClearColorMake(0.5, 0.5, 0.5, 1);
            id<MTLCommandBuffer> c0 = [q commandBuffer]; [[c0 renderCommandEncoderWithDescriptor:rp] endEncoding]; [c0 commit]; [c0 waitUntilCompleted];
            uint8_t pre[16] = {0}; [tex getBytes:pre bytesPerRow:W * 4 fromRegion:MTLRegionMake2D(W / 2, H / 2, 1, 1) mipmapLevel:0];
            printf("pre-clear getBytes %d,%d,%d,%d\n", pre[2], pre[1], pre[0], pre[3]);
        }
        r.layer = root; r.bounds = CGRectMake(0, 0, W, H);
        [CATransaction flush];
        for (int frame = 0; frame < 3; frame++) {
            [r beginFrameAtTime:CACurrentMediaTime() timeStamp:NULL];
            CGRect ub = r.updateBounds;
            [r addUpdateRect:r.bounds];
            [r render];
            [r endFrame];
            printf("frame %d updateBounds %.0f,%.0f %.0fx%.0f next %.3f\n", frame, ub.origin.x, ub.origin.y, ub.size.width, ub.size.height, r.nextFrameTime);
            usleep(20000);
        }
        id<MTLCommandBuffer> cb = [q commandBuffer];
        id<MTLBuffer> rb = [dev newBufferWithLength:W * H * 4 options:MTLResourceStorageModeShared];
        id<MTLBlitCommandEncoder> be = [cb blitCommandEncoder];
        [be copyFromTexture:tex sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0, 0, 0) sourceSize:MTLSizeMake(W, H, 1)
                   toBuffer:rb destinationOffset:0 destinationBytesPerRow:W * 4 destinationBytesPerImage:W * H * 4];
        [be endEncoding];
        [cb commit]; [cb waitUntilCompleted];
        uint8_t *px = calloc(W * H, 4);
        [tex getBytes:px bytesPerRow:W * 4 fromRegion:MTLRegionMake2D(0, 0, W, H) mipmapLevel:0];
        { const uint8_t *b = (const uint8_t *)rb.contents + 4 * ((H / 2) * W + W / 2);
          printf("blit centre %d,%d,%d,%d getBytes centre %d,%d,%d,%d\n", b[2], b[1], b[0], b[3],
                 px[4 * ((H / 2) * W + W / 2) + 2], px[4 * ((H / 2) * W + W / 2) + 1], px[4 * ((H / 2) * W + W / 2)], px[4 * ((H / 2) * W + W / 2) + 3]); }
        unsigned long transparent = 0, black = 0; double sum[4] = {0};
        for (size_t i = 0; i < W * H; i++) {
            const uint8_t *c = px + 4 * i;
            if (!c[3]) transparent++;
            if (c[0] < 12 && c[1] < 12 && c[2] < 12) black++;
            for (int k = 0; k < 4; k++) sum[k] += c[k];
        }
        #define PX(x, y) px[4 * ((y) * W + (x)) + 2], px[4 * ((y) * W + (x)) + 1], px[4 * ((y) * W + (x)) + 0], px[4 * ((y) * W + (x)) + 3]
        printf("%s r %.1f %zux%zu centre rgba %d,%d,%d,%d q1 %d,%d,%d,%d q2 %d,%d,%d,%d q3 %d,%d,%d,%d q4 %d,%d,%d,%d edge %d,%d,%d,%d "
               "avg %.0f,%.0f,%.0f,%.0f transparent %lu black %lu\n", kind.UTF8String, radius, W, H, PX(W / 2, H / 2), PX(W / 4, H / 4),
               PX(3 * W / 4, H / 4), PX(W / 4, 3 * H / 4), PX(3 * W / 4, 3 * H / 4), PX(W / 2, H / 4 + 4),
               sum[2] / (W * H), sum[1] / (W * H), sum[0] / (W * H), sum[3] / (W * H), transparent, black);
        #undef PX
        free(px); CGImageRelease(img); CGColorSpaceRelease(cs);
        return 0;
    }
}


// gest11 (switcher2): snaptest -- the render server snapshot SpringBoard's home screen backdrop takes (SBCreateSnapshotBelowWindowWithOptions:
// _UIRenderingBufferCreate + CARenderServerSnapshot, a quarter-scale transform, then UIImage _initWithIOSurface). In a child: the main
// display's name, then CARenderServerRenderDisplay and CARenderServerSnapshot (mode display, scale 1 and 0.25) into BGRA IOSurfaces and
// a _UIRenderingBufferCreate surface; each prints its result, the surface's format and how many pixels are not black.
#include <IOSurface/IOSurfaceRef.h>
static void snapCount(const char *what, IOSurfaceRef sf, long ok) {
    if (!sf) { printf("%s: no surface (ok %ld)\n", what, ok); return; }
    IOSurfaceLock(sf, kIOSurfaceLockReadOnly, NULL);
    const uint8_t *b = (const uint8_t *)IOSurfaceGetBaseAddress(sf);
    size_t w = IOSurfaceGetWidth(sf), h = IOSurfaceGetHeight(sf), row = IOSurfaceGetBytesPerRow(sf), bpe = IOSurfaceGetBytesPerElement(sf);
    unsigned long lit = 0, alpha = 0, n = 0; unsigned long sum[4] = {0};
    size_t bx0 = SIZE_MAX, by0 = SIZE_MAX, bx1 = 0, by1 = 0;
    for (size_t y = 0; y < h; y += 2) for (size_t x = 0; x < w; x += 2) {
        const uint8_t *q = b + y * row + x * bpe; n++;
        if (bpe == 4) { if (q[0] > 16 || q[1] > 16 || q[2] > 16) { lit++; if (x < bx0) bx0 = x; if (y < by0) by0 = y; if (x > bx1) bx1 = x; if (y > by1) by1 = y; }
                        if (q[3]) alpha++; for (int k = 0; k < 4; k++) sum[k] += q[k]; }
    }
    if (lit) printf("%s: lit box x %zu..%zu y %zu..%zu\n", what, bx0, bx1, by0, by1);
    uint32_t fmt = IOSurfaceGetPixelFormat(sf);
    printf("%s: ok %ld surface %zux%zu fmt %c%c%c%c bpe %zu row %zu: lit %lu/%lu alpha %lu avg bgra %lu,%lu,%lu,%lu\n", what, ok, w, h,
           (fmt >> 24) & 255, (fmt >> 16) & 255, (fmt >> 8) & 255, fmt & 255, bpe, row, lit, n, alpha, n ? sum[0] / n : 0, n ? sum[1] / n : 0,
           n ? sum[2] / n : 0, n ? sum[3] / n : 0);
    IOSurfaceUnlock(sf, kIOSurfaceLockReadOnly, NULL);
}
// gest12: the same surface read by the GPU (a Metal texture over the IOSurface, blitted into a shared buffer): content here but black
// through IOSurfaceLock = the CPU sees stale cache lines of what the GPU wrote.
static void snapGpuCount(const char *what, IOSurfaceRef sf) {
    static id<MTLDevice> dev; static id<MTLCommandQueue> q;
    if (!dev) { dev = MTLCreateSystemDefaultDevice(); q = [dev newCommandQueue]; }
    if (!sf || !dev) { printf("%s gpu: no surface/device\n", what); return; }
    size_t w = IOSurfaceGetWidth(sf), h = IOSurfaceGetHeight(sf);
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:w height:h mipmapped:NO];
    td.usage = MTLTextureUsageShaderRead; td.storageMode = MTLStorageModeShared;
    id<MTLTexture> t = [dev newTextureWithDescriptor:td iosurface:sf plane:0];
    id<MTLBuffer> b = [dev newBufferWithLength:w * h * 4 options:MTLResourceStorageModeShared];
    if (!t || !b) { printf("%s gpu: texture %p buffer %p\n", what, (__bridge void *)t, (__bridge void *)b); return; }
    id<MTLCommandBuffer> cb = [q commandBuffer]; id<MTLBlitCommandEncoder> be = [cb blitCommandEncoder];
    [be copyFromTexture:t sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0, 0, 0) sourceSize:MTLSizeMake(w, h, 1)
               toBuffer:b destinationOffset:0 destinationBytesPerRow:w * 4 destinationBytesPerImage:w * h * 4];
    [be endEncoding]; [cb commit]; [cb waitUntilCompleted];
    const uint8_t *p = (const uint8_t *)b.contents; unsigned long lit = 0, n = 0; unsigned long sum[3] = {0};
    for (size_t y = 0; y < h; y += 2) for (size_t x = 0; x < w; x += 2) {
        const uint8_t *c = p + 4 * (y * w + x); n++;
        if (c[0] > 16 || c[1] > 16 || c[2] > 16) lit++;
        for (int k = 0; k < 3; k++) sum[k] += c[k];
    }
    printf("%s gpu read: status %ld lit %lu/%lu avg bgr %lu,%lu,%lu\n", what, (long)cb.status, lit, n, n ? sum[0] / n : 0, n ? sum[1] / n : 0, n ? sum[2] / n : 0);
}
static IOSurfaceRef snapSurface(size_t w, size_t h) {
    NSDictionary *props = @{(id)kIOSurfaceWidth: @(w), (id)kIOSurfaceHeight: @(h), (id)kIOSurfaceBytesPerElement: @4,
                            (id)kIOSurfacePixelFormat: @((uint32_t)'BGRA'), (id)kIOSurfaceBytesPerRow: @(((w * 4) + 63) & ~63UL)};
    return IOSurfaceCreate((__bridge CFDictionaryRef)props);
}
static int snapChild(const char *arg) {
    @autoreleasepool {
        setvbuf(stdout, NULL, _IONBF, 0);
        Class D = NSClassFromString(@"CADisplay");
        id main = D ? ((id (*)(id, SEL))objc_msgSend)(D, sel_registerName("mainDisplay")) : nil;
        NSString *name = main ? ((id (*)(id, SEL))objc_msgSend)(main, sel_registerName("name")) : nil;
        CGRect bounds = main ? ((CGRect (*)(id, SEL))objc_msgSend)(main, sel_registerName("bounds")) : CGRectZero;
        printf("display %s bounds %.0fx%.0f\n", name ? name.UTF8String : "?", bounds.size.width, bounds.size.height);
        if (!name) name = @"LCD";
        size_t W = bounds.size.width > 0 ? (size_t)bounds.size.width : 2960, H = bounds.size.height > 0 ? (size_t)bounds.size.height : 1848;
        void *qc = dlopen("/System/Library/Frameworks/QuartzCore.framework/QuartzCore", RTLD_NOW);
        int (*renderDisplay)(mach_port_t, CFStringRef, IOSurfaceRef, int, int) = qc ? dlsym(qc, "CARenderServerRenderDisplay") : NULL;
        bool (*snapshot)(mach_port_t, CFDictionaryRef) = qc ? dlsym(qc, "CARenderServerSnapshot") : NULL;
        CFStringRef *kMode = qc ? dlsym(qc, "kCASnapshotMode") : NULL, *kModeDisplay = qc ? dlsym(qc, "kCASnapshotModeDisplay") : NULL;
        CFStringRef *kDest = qc ? dlsym(qc, "kCASnapshotDestination") : NULL, *kName = qc ? dlsym(qc, "kCASnapshotDisplayName") : NULL;
        CFStringRef *kTransform = qc ? dlsym(qc, "kCASnapshotTransform") : NULL;
        if (!strcmp(arg, "displays") && renderDisplay && D) {   // gest21: every CA display the client sees, each rendered by name
            NSArray *all = ((id (*)(id, SEL))objc_msgSend)(D, sel_registerName("displays"));
            printf("displays %lu\n", (unsigned long)all.count);
            NSMutableArray *names = [NSMutableArray array];
            for (id d in all) {
                NSString *n = ((id (*)(id, SEL))objc_msgSend)(d, sel_registerName("name"));
                unsigned did = [d respondsToSelector:sel_registerName("displayId")] ? ((unsigned (*)(id, SEL))objc_msgSend)(d, sel_registerName("displayId")) : 0;
                id uid = [d respondsToSelector:sel_registerName("uniqueId")] ? ((id (*)(id, SEL))objc_msgSend)(d, sel_registerName("uniqueId")) : nil;
                CGRect b = ((CGRect (*)(id, SEL))objc_msgSend)(d, sel_registerName("bounds"));
                printf("display %s id %u unique %s bounds %.0fx%.0f class %s\n", n.UTF8String ?: "?", did, [[uid description] UTF8String] ?: "-",
                       b.size.width, b.size.height, object_getClassName(d));
                if (n) [names addObject:n];
            }
            for (NSString *extra in @[@"LCD", @"TVOut", @"External", @"Main", @"Virtual", @"Twin"]) if (![names containsObject:extra]) [names addObject:extra];
            for (NSString *n in names) {
                IOSurfaceRef sf = snapSurface(W, H);
                int kr = renderDisplay(0, (__bridge CFStringRef)n, sf, 0, 0);
                char what[160]; snprintf(what, sizeof what, "RenderDisplay %s (kr %d)", n.UTF8String, kr);
                snapCount(what, sf, kr == 0);
                if (sf) CFRelease(sf);
            }
            return 0;
        }
        printf("symbols renderDisplay %p snapshot %p keys %p %p %p %p %p\n", renderDisplay, snapshot, kMode, kModeDisplay, kDest, kName, kTransform);
        NSString *which = @(arg);
        if (renderDisplay && ([which isEqualToString:@"all"] || [which isEqualToString:@"render"])) {
            IOSurfaceRef sf = snapSurface(W, H);
            int kr = renderDisplay(0, (__bridge CFStringRef)name, sf, 0, 0);
            snapCount("RenderDisplay full", sf, kr); snapGpuCount("RenderDisplay full", sf); snapCount("RenderDisplay full (CPU again)", sf, kr); if (sf) CFRelease(sf);
        }
        if (snapshot && kMode && kModeDisplay && kDest && kName && kTransform) {
            for (int quarter = 0; quarter < 2; quarter++) {
                IOSurfaceRef sf = quarter ? snapSurface(W / 4, H / 4) : snapSurface(W, H);
                NSMutableDictionary *o = [@{(__bridge id)*kMode: (__bridge id)*kModeDisplay, (__bridge id)*kDest: (__bridge id)sf,
                                           (__bridge id)*kName: name} mutableCopy];
                if (quarter) { CATransform3D t = CATransform3DMakeScale(0.25, 0.25, 1); o[(__bridge id)*kTransform] = [NSValue valueWithCATransform3D:t]; }
                bool ok = snapshot(0, (__bridge CFDictionaryRef)o);
                snapCount(quarter ? "Snapshot display x0.25" : "Snapshot display x1", sf, ok);
                snapGpuCount(quarter ? "Snapshot display x0.25" : "Snapshot display x1", sf); if (sf) CFRelease(sf);
            }
            // gest13: the display is portrait-native under CA_MAIN_DISPLAY_ORIENTATION=1: a portrait destination, and the landscape one
            // with a quarter turn (both signs) about the origin moved back into the frame.
            {
                IOSurfaceRef sf = snapSurface(H, W);
                NSDictionary *o = @{(__bridge id)*kMode: (__bridge id)*kModeDisplay, (__bridge id)*kDest: (__bridge id)sf, (__bridge id)*kName: name};
                bool ok = snapshot(0, (__bridge CFDictionaryRef)o);
                snapCount("Snapshot display portrait", sf, ok); if (sf) CFRelease(sf);
                if (renderDisplay) { IOSurfaceRef pf = snapSurface(H, W); int kr = renderDisplay(0, (__bridge CFStringRef)name, pf, 0, 0);
                                     snapCount("RenderDisplay portrait", pf, kr); if (pf) CFRelease(pf); }
            }
            for (int sign = -1; sign <= 1; sign += 2) {
                IOSurfaceRef sf = snapSurface(W, H);
                CATransform3D t = CATransform3DMakeRotation(sign * M_PI_2, 0, 0, 1);
                t = CATransform3DConcat(t, CATransform3DMakeTranslation(sign > 0 ? W : 0, sign > 0 ? 0 : H, 0));
                NSDictionary *o = @{(__bridge id)*kMode: (__bridge id)*kModeDisplay, (__bridge id)*kDest: (__bridge id)sf, (__bridge id)*kName: name,
                                    (__bridge id)*kTransform: [NSValue valueWithCATransform3D:t]};
                bool ok = snapshot(0, (__bridge CFDictionaryRef)o);
                snapCount(sign > 0 ? "Snapshot display rot+90" : "Snapshot display rot-90", sf, ok); if (sf) CFRelease(sf);
            }
            // gest16 (sw12): which snapshot option brings the other processes' contexts back: each key alone set to YES or NO.
            {
                const char *keys[][2] = {{"kCASnapshotIgnoreDisableUpdateMasks", "1"}, {"kCASnapshotEnforceSecureMode", "0"},
                                         {"kCASnapshotIgnoreRootAccessibilityFilters", "1"}, {"kCASnapshotIgnoreLayerFixup", "1"},
                                         {"kCASnapshotIgnoreContextualAssistanceLayers", "1"}, {"kCASnapshotSelfGenerated", "1"},
                                         {"kCASnapshotEnforceSecureMode", "1"}, {"kCASnapshotTrackBackdropReuseFailures", "1"}};
                for (unsigned k = 0; k < sizeof keys / sizeof *keys; k++) {
                    CFStringRef *key = qc ? dlsym(qc, keys[k][0]) : NULL;
                    if (!key) { printf("%s: no symbol\n", keys[k][0]); continue; }
                    IOSurfaceRef sf = snapSurface(W / 4, H / 4);
                    CATransform3D t = CATransform3DMakeScale(0.25, 0.25, 1);
                    NSDictionary *o = @{(__bridge id)*kMode: (__bridge id)*kModeDisplay, (__bridge id)*kDest: (__bridge id)sf, (__bridge id)*kName: name,
                                        (__bridge id)*kTransform: [NSValue valueWithCATransform3D:t], (__bridge id)*key: @(keys[k][1][0] == '1')};
                    bool ok = snapshot(0, (__bridge CFDictionaryRef)o);
                    char what[96]; snprintf(what, sizeof what, "Snapshot x0.25 %s=%s", keys[k][0] + 11, keys[k][1]);
                    snapCount(what, sf, ok); if (sf) CFRelease(sf);
                }
            }
            // gest14: is the snapshot the whole display drawn tiny at the centre? Zoom x60 about the centre and save PNGs (the zoomed one
            // and the plain one's centre 128x128) to Logs/x910-snap-*.png.
            for (int zoom = 0; zoom < 2; zoom++) {
                IOSurfaceRef sf = snapSurface(W, H);
                NSMutableDictionary *o = [@{(__bridge id)*kMode: (__bridge id)*kModeDisplay, (__bridge id)*kDest: (__bridge id)sf, (__bridge id)*kName: name} mutableCopy];
                if (zoom) {
                    CATransform3D t = CATransform3DMakeTranslation(-(CGFloat)W / 2, -(CGFloat)H / 2, 0);
                    t = CATransform3DConcat(t, CATransform3DMakeScale(60, 60, 1));
                    t = CATransform3DConcat(t, CATransform3DMakeTranslation((CGFloat)W / 2, (CGFloat)H / 2, 0));
                    o[(__bridge id)*kTransform] = [NSValue valueWithCATransform3D:t];
                }
                bool ok = snapshot(0, (__bridge CFDictionaryRef)o);
                snapCount(zoom ? "Snapshot display zoom x60" : "Snapshot display plain", sf, ok);
                IOSurfaceLock(sf, kIOSurfaceLockReadOnly, NULL);
                size_t cw = zoom ? W : 128, ch = zoom ? H : 128, cx = zoom ? 0 : W / 2 - 64, cy = zoom ? 0 : H / 2 - 64;
                CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB();
                const uint8_t *base = (const uint8_t *)IOSurfaceGetBaseAddress(sf) + cy * IOSurfaceGetBytesPerRow(sf) + cx * 4;
                CGContextRef bc = CGBitmapContextCreate((void *)base, cw, ch, 8, IOSurfaceGetBytesPerRow(sf), cs,
                                                        (CGBitmapInfo)(kCGImageAlphaPremultipliedFirst | kCGBitmapByteOrder32Little));
                CGImageRef img = bc ? CGBitmapContextCreateImage(bc) : NULL;
                NSString *path = zoom ? @"/private/var/mobile/Library/Logs/x910-snap-zoom.png" : @"/private/var/mobile/Library/Logs/x910-snap-centre.png";
                CGImageDestinationRef dst = img ? CGImageDestinationCreateWithURL((__bridge CFURLRef)[NSURL fileURLWithPath:path], CFSTR("public.png"), 1, NULL) : NULL;
                if (dst) { CGImageDestinationAddImage(dst, img, NULL); printf("png %s %d\n", path.UTF8String, CGImageDestinationFinalize(dst)); CFRelease(dst); }
                if (img) CGImageRelease(img); if (bc) CGContextRelease(bc); CGColorSpaceRelease(cs);
                IOSurfaceUnlock(sf, kIOSurfaceLockReadOnly, NULL); if (sf) CFRelease(sf);
            }
            void *uik = dlopen("/System/Library/PrivateFrameworks/UIKitCore.framework/UIKitCore", RTLD_NOW);
            CFTypeRef (*rb)(CGSize, NSDictionary *) = uik ? dlsym(uik, "_UIRenderingBufferCreate") : NULL;
            printf("_UIRenderingBufferCreate %p\n", rb);
            if (rb) {
                CFTypeRef buf = rb(CGSizeMake(W / 4, H / 4), @{});
                IOSurfaceRef sf = (buf && CFGetTypeID(buf) == IOSurfaceGetTypeID()) ? (IOSurfaceRef)buf : NULL;
                if (!sf) printf("rendering buffer %p is not an IOSurface\n", buf);
                else {
                    NSMutableDictionary *o = [@{(__bridge id)*kMode: (__bridge id)*kModeDisplay, (__bridge id)*kDest: (__bridge id)sf,
                                               (__bridge id)*kName: name} mutableCopy];
                    CATransform3D t = CATransform3DMakeScale(0.25, 0.25, 1); o[(__bridge id)*kTransform] = [NSValue valueWithCATransform3D:t];
                    bool ok = snapshot(0, (__bridge CFDictionaryRef)o);
                    snapCount("Snapshot display x0.25 into _UIRenderingBuffer", sf, ok);
                }
                if (buf) CFRelease(buf);
            }
        }
        return 0;
    }
}

static void ciTestFlag(NSString *mode, NSString *envSpec, const char *flag);
static void ciTest(NSString *mode, NSString *envSpec) { ciTestFlag(mode, envSpec, "--citest"); }
static void ciTestFlag(NSString *mode, NSString *envSpec, const char *flag) {
    char me[PATH_MAX]; uint32_t n = sizeof me;
    if (_NSGetExecutablePath(me, &n)) { report(@"citest: no path"); return; }
    NSMutableArray<NSString *> *env = [NSMutableArray array];
    for (char **e = environ; *e; e++) if (strncmp(*e, "CI_", 3)) [env addObject:@(*e)];
    if (![envSpec isEqualToString:@"-"]) [env addObjectsFromArray:[envSpec componentsSeparatedByString:@";"]];
    char **envp = calloc(env.count + 1, sizeof(char *));
    for (NSUInteger i = 0; i < env.count; i++) envp[i] = (char *)env[i].UTF8String;
    int fds[2]; pipe(fds);
    posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa);
    posix_spawn_file_actions_adddup2(&fa, fds[1], 1);
    posix_spawn_file_actions_adddup2(&fa, fds[1], 2);
    char *argv[] = {me, (char *)flag, (char *)mode.UTF8String, NULL};
    pid_t pid = 0; int rc = posix_spawn(&pid, me, &fa, NULL, argv, envp);
    close(fds[1]);
    NSMutableData *buf = [NSMutableData data]; char chunk[512]; ssize_t got;
    while ((got = read(fds[0], chunk, sizeof chunk)) > 0 && buf.length < 262144) [buf appendBytes:chunk length:(NSUInteger)got];
    close(fds[0]);
    int st = 0; if (!rc) waitpid(pid, &st, 0);
    NSString *how = WIFSIGNALED(st) ? [NSString stringWithFormat:@"signal %d", WTERMSIG(st)] : [NSString stringWithFormat:@"exit %d", WEXITSTATUS(st)];
    // ci2: the child's whole output (with SHENG_LOG_GPU=1 the Metal bridge's own messages) in Logs/x910-citest-<pid>.txt
    [buf writeToFile:[NSString stringWithFormat:@"/private/var/mobile/Library/Logs/x910-%s-%d.txt", flag + 2, pid] atomically:NO];
    if (buf.length > 4096) [buf setLength:4096];
    NSString *text = [[NSString alloc] initWithData:buf encoding:NSUTF8StringEncoding] ?: @"";
    // the driver log of the child, if it compiled anything: /var/mobile/Library/Caches/org.unixnu.metal/pipelines-<pid>.log
    report(@"%s %@ env %@ pid %d rc %d %@ | %@", flag + 2, mode, envSpec, pid, rc, how, [text stringByReplacingOccurrencesOfString:@"\n" withString:@" / "]);
    posix_spawn_file_actions_destroy(&fa); free(envp);
}

static void iconTest(NSString *list) {
    dlopen("/System/Library/PrivateFrameworks/IconServices.framework/IconServices", RTLD_NOW);
    Class TypeIcon = NSClassFromString(@"ISTypeIcon"), Desc = NSClassFromString(@"ISImageDescriptor");
    if (!TypeIcon || !Desc) { report(@"icontest: IconServices classes missing"); return; }
    id desc = ((id (*)(id, SEL, CGSize, CGFloat))objc_msgSend)([Desc alloc], sel_registerName("initWithSize:scale:"), CGSizeMake(29, 29), 2.0);
    NSString *dir = @"/private/var/mobile/Library/Logs/x910-icons";
    [[NSFileManager defaultManager] createDirectoryAtPath:dir withIntermediateDirectories:YES attributes:nil error:nil];
    for (NSString *name in [list componentsSeparatedByString:@","]) {
        @autoreleasepool {
            NSString *uti = [@"com.apple.graphic-icon." stringByAppendingString:name];
            id icon = ((id (*)(id, SEL, id))objc_msgSend)([TypeIcon alloc], sel_registerName("initWithType:"), uti);
            CFAbsoluteTime t0 = CFAbsoluteTimeGetCurrent();
            id img = icon ? ((id (*)(id, SEL, id))objc_msgSend)(icon, sel_registerName("prepareImageForDescriptor:"), desc) : nil;
            double ms = (CFAbsoluteTimeGetCurrent() - t0) * 1000.0;
            CGImageRef cg = [img respondsToSelector:sel_registerName("CGImage")] ? ((CGImageRef (*)(id, SEL))objc_msgSend)(img, sel_registerName("CGImage")) : NULL;
            size_t w = cg ? CGImageGetWidth(cg) : 0, h = cg ? CGImageGetHeight(cg) : 0;
            unsigned long opaque = 0, white = 0;
            if (cg && w && h) {
                uint8_t *px = calloc(w * h, 4);
                CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB();
                CGContextRef c = CGBitmapContextCreate(px, w, h, 8, w * 4, cs, (CGBitmapInfo)kCGImageAlphaPremultipliedLast);
                CGContextDrawImage(c, CGRectMake(0, 0, w, h), cg);
                for (size_t i = 0; i < w * h; i++) {
                    const uint8_t *p = px + 4 * i;
                    if (p[3] > 200) { opaque++; if (p[0] > 230 && p[1] > 230 && p[2] > 230) white++; }   // white = the glyph
                }
                CGContextRelease(c); CGColorSpaceRelease(cs); free(px);
                NSURL *url = [NSURL fileURLWithPath:[dir stringByAppendingFormat:@"/%@.png", name]];
                CGImageDestinationRef d = CGImageDestinationCreateWithURL((__bridge CFURLRef)url, CFSTR("public.png"), 1, NULL);
                if (d) { CGImageDestinationAddImage(d, cg, NULL); CGImageDestinationFinalize(d); CFRelease(d); }
            }
            // IFPlaceholderImage = the agent produced nothing; opaque>0 && white==0 = enclosure without glyph
            report(@"icon %@ %@ %zux%zu opaque %lu white %lu %.0f ms", name, img ? NSStringFromClass([img class]) : @"nil", w, h, opaque, white, ms);
        }
    }
}

static void envOf(NSString *name) {   // the CI_/FORCE_ environment of the processes named (p_comm prefix, as alive); root for other uids
    int mib0[3] = {CTL_KERN, KERN_PROC, KERN_PROC_ALL}; size_t len = 0;
    if (sysctl(mib0, 3, NULL, &len, NULL, 0)) { report(@"envof %@: sysctl failed", name); return; }
    len += 32 * sizeof(struct kinfo_proc);
    struct kinfo_proc *procs = malloc(len);
    if (!procs || sysctl(mib0, 3, procs, &len, NULL, 0)) { free(procs); report(@"envof %@: sysctl failed", name); return; }
    const char *want = name.UTF8String; const size_t wantLen = strlen(want) < MAXCOMLEN ? strlen(want) : MAXCOMLEN;
    for (size_t i = 0; i < len / sizeof(struct kinfo_proc); ++i) {
        if (strncmp(procs[i].kp_proc.p_comm, want, wantLen)) continue;
        const pid_t pid = procs[i].kp_proc.p_pid;
        int mib[3] = {CTL_KERN, KERN_PROCARGS2, pid}; size_t sz = 0;
        if (sysctl(mib, 3, NULL, &sz, NULL, 0) || !sz) { report(@"envof %@ %d: sysctl errno %d", name, pid, errno); continue; }
        char *b = malloc(sz);
        if (sysctl(mib, 3, b, &sz, NULL, 0)) { report(@"envof %@ %d: sysctl errno %d", name, pid, errno); free(b); continue; }
        int argc = *(int *)b; char *p = b + sizeof(int), *end = b + sz;
        p += strlen(p); while (p < end && !*p) p++;                       // exec path + padding
        for (int a = 0; a < argc && p < end; a++) p += strlen(p) + 1;    // argv
        NSMutableArray *vars = [NSMutableArray array];
        while (p < end && *p) { if (!strncmp(p, "CI_", 3) || !strncmp(p, "FORCE_", 6)) [vars addObject:@(p)]; p += strlen(p) + 1; }
        report(@"envof %@ %d: %@", name, pid, vars.count ? [vars componentsJoinedByString:@" "] : @"(no CI_/FORCE_ vars)");
        free(b);
    }
    free(procs);
}

static NSString *const kIconStore = @"/private/var/containers/Shared/SystemGroup/systemgroup.com.apple.lsd.iconscache/Library";
static void iconLs(void) {
    NSDirectoryEnumerator *e = [[NSFileManager defaultManager] enumeratorAtPath:kIconStore];
    int k = 0; for (NSString *f in e) { if (k++ > 60) break; report(@"iconls %@ %@", f, e.fileAttributes[NSFileSize]); }
    if (!k) report(@"iconls: empty or unreadable");
}
static void iconPurge(void) {   // root; only the Caches subtree (the store), then the agent reopens an empty store on demand
    NSString *caches = [kIconStore stringByAppendingPathComponent:@"Caches"];
    NSError *err = nil;
    for (NSString *f in [[NSFileManager defaultManager] contentsOfDirectoryAtPath:caches error:&err] ?: @[]) {
        BOOL ok = [[NSFileManager defaultManager] removeItemAtPath:[caches stringByAppendingPathComponent:f] error:&err];
        report(@"iconpurge %@ %d %@", f, ok, ok ? @"" : err.localizedDescription);
    }
}

// rot3: the use state's landscape: with etc/x910/orientation (a digit, 4 = LandscapeRight with CA_MAIN_DISPLAY_ORIENTATION=1 on backboardd)
// the device orientation is sent every 5 s for `seconds`. rot2: a set at the helper's start (~90 s, before SpringBoard) reported success
// but the lock screen stayed sideways until the next set at ~240 s, so it is repeated until SpringBoard has surely taken it.
static int bootOrientation(void) {
    NSString *text = [NSString stringWithContentsOfFile:@"/private/var/ngpu/etc/x910/orientation" encoding:NSUTF8StringEncoding error:nil];
    const int n = text ? [text intValue] : 0;
    return n >= 1 && n <= 4 ? n : 0;
}
static volatile int gAutorot;
// gest23: autorotation sense fixes without a rebuild: bit 0 swaps landscape left/right, bit 1 portrait/upside down. Kept in
// /private/var/mobile/Library/Logs/x910-autorot-flip (Data, read at each run), set with the remote command `autorotflip N`.
// gest29 (owner, 2026-11-10 evening, with use25): portrait right, both landscapes 180 degrees off. After the gest28 quarter turn the
// landscape results come from the raw portrait reading, so bit 1 (raw portrait 1 <-> 2) is the default: final landscape 3 <-> 4.
static const int kAutorotFlipDefault = 2;
static volatile int gAutorotFlip = kAutorotFlipDefault;
static NSString *const kAutorotFlipPath = @"/private/var/mobile/Library/Logs/x910-autorot-flip";
// gest28 (owner, 2026-11-10 16:50): with use24 the interface always came out turned 90 degrees to the left, whatever the pose (lock fine).
// The orientation from gravity is turned by gAutorotTurn quarter turns along the device's clockwise cycle 1 -> 4 -> 2 -> 3 (portrait,
// landscape right, upside down, landscape left); 3 = one step back, which undoes a report one step ahead (UI 90 degrees left).
// Logs/x910-autorot-turn (0-3, remote `autorotturn N`) overrides it without a rebuild.
static volatile int gAutorotTurn = 3;
static NSString *const kAutorotTurnPath = @"/private/var/mobile/Library/Logs/x910-autorot-turn";
static int autorotTurned(int o) {
    static const int cycle[4] = {1, 4, 2, 3};
    for (int i = 0; i < 4; i++) if (cycle[i] == o) return cycle[(i + (gAutorotTurn & 3)) & 3];
    return o;
}   // gest18: autorot owns the device orientation while it runs (the hold below steps aside)
static void holdOrientation(int n, unsigned seconds) {
    void *h = dlopen("/System/Library/PrivateFrameworks/BackBoardServices.framework/BackBoardServices", RTLD_NOW);
    void (*setOrientation)(uint8_t) = h ? (void (*)(uint8_t))dlsym(h, "BKSHIDServicesSetDeviceOrientationForAutomation") : NULL;
    int (*getOrientation)(void) = h ? (int (*)(void))dlsym(h, "BKHIDServicesGetCurrentDeviceOrientation") : NULL;
    if (!setOrientation) { report(@"orientation: no symbol"); return; }
    unsigned sets = 0;
    for (CFAbsoluteTime t0 = CFAbsoluteTimeGetCurrent(); CFAbsoluteTimeGetCurrent() - t0 < seconds; sleep(5)) {if (!gAutorot) {setOrientation((uint8_t)n); ++sets;}}
    report(@"orientation %d held for %u s (%u sets), now %d", n, seconds, sets, getOrientation ? getOrientation() : -1);
    // use10: then every 30 s for good (a restarted backboardd starts unrotated; there is no accelerometer yet).
    for (;;) {sleep(30); if (!gAutorot) setOrientation((uint8_t)n);}
}

// ci3: load a metallib with the system Metal device (the port's bridge) and report the library or the bridge's own refusal (Core Image only
// logs "Failed to load 'ci_stdlib' Metal library"; the NSError carries nmb_last_error()). Function names count too.
static void mtlLib(NSString *path) {
    void *h = dlopen("/System/Library/Frameworks/Metal.framework/Metal", RTLD_NOW);
    id (*createDevice)(void) = h ? (id (*)(void))dlsym(h, "MTLCreateSystemDefaultDevice") : NULL;
    id dev = createDevice ? createDevice() : nil;
    if (!dev) { report(@"mtllib: no device"); return; }
    NSError *err = nil;
    id lib = ((id (*)(id, SEL, id, NSError **))objc_msgSend)(dev, sel_registerName("newLibraryWithURL:error:"), [NSURL fileURLWithPath:path], &err);
    NSArray *names = lib ? ((id (*)(id, SEL))objc_msgSend)(lib, sel_registerName("functionNames")) : nil;
    report(@"mtllib %@ -> %@ functions %lu error %@", path.lastPathComponent, lib ? @"ok" : @"nil", (unsigned long)names.count,
           err ? [err.localizedDescription substringToIndex:MIN(err.localizedDescription.length, (NSUInteger)600)] : @"-");
}

// ci5: why Core Image says "Failed to load 'ci_stdlib' Metal library" (ci-re NOTES §6): its loader is
// [[NSBundle bundleForClass:CIKernelLibrary] URLForResource:name withExtension:@"metallib"] then newLibraryWithURL:error:. In a child:
// the bundle, each URL, the queue's device, CI's own loader, and how many ci_* a readdir of the framework (a union of two volumes) shows.
static int ciBundleChild(void) {
    @autoreleasepool {
        dlopen("/System/Library/Frameworks/CoreImage.framework/CoreImage", RTLD_NOW);
        Class K = NSClassFromString(@"CIKernelLibrary");
        NSBundle *b = K ? [NSBundle bundleForClass:K] : nil;
        printf("bundle %s\n", b.bundlePath.UTF8String ?: "(nil)");
        for (NSString *n in @[@"ci_stdlib", @"ci_filters", @"ci_stdlib_stitchable", @"CoreImage", @"default"])
            printf("url %s %s\n", n.UTF8String, [b URLForResource:n withExtension:@"metallib"].path.UTF8String ?: "(nil)");
        void *h = dlopen("/System/Library/Frameworks/Metal.framework/Metal", RTLD_NOW);
        id (*createDevice)(void) = h ? (id (*)(void))dlsym(h, "MTLCreateSystemDefaultDevice") : NULL;
        id dev = createDevice ? createDevice() : nil;
        id q = dev ? ((id (*)(id, SEL))objc_msgSend)(dev, sel_registerName("newCommandQueue")) : nil;
        id qd = q ? ((id (*)(id, SEL))objc_msgSend)(q, sel_registerName("device")) : nil;
        printf("dev %p queue %p queue.device %p\n", (__bridge void *)dev, (__bridge void *)q, (__bridge void *)qd);
        fflush(stdout);
        if (K && qd) {
            id lib = ((id (*)(id, SEL, id, id))objc_msgSend)(K, sel_registerName("internalLibraryWithName:device:"), @"ci_stdlib", qd);
            printf("internalLibraryWithName ci_stdlib -> %p\n", (__bridge void *)lib);
        }
        DIR *dp = opendir("/System/Library/Frameworks/CoreImage.framework"); int all = 0, ci = 0; struct dirent *e;
        while (dp && (e = readdir(dp))) { all++; if (!strncmp(e->d_name, "ci_", 3)) ci++; }
        if (dp) closedir(dp);
        printf("readdir %d entries, %d ci_*\n", all, ci);
        struct stat st; printf("stat ci_stdlib.metallib %d\n", stat("/System/Library/Frameworks/CoreImage.framework/ci_stdlib.metallib", &st));
        fflush(stdout);
        return 0;
    }
}

// fast1: the rounds slept 200-240 s before the first action (SpringBoard's lock screen comes up at ~150-230 s); waitready polls
// SBSGetScreenLockStatus until SpringBoard answers locked (then 3 s more), at most [s] seconds.
static void waitReady(unsigned most) {
    void *h = dlopen("/System/Library/PrivateFrameworks/SpringBoardServices.framework/SpringBoardServices", RTLD_NOW);
    BOOL (*lockStatus)(BOOL *) = h ? (BOOL (*)(BOOL *))dlsym(h, "SBSGetScreenLockStatus") : NULL;
    CFAbsoluteTime t0 = CFAbsoluteTimeGetCurrent(); BOOL passcode = NO, locked = NO;
    // night11 (use27t, perf66a): SBSGetScreenLockStatus is a synchronous XPC to SpringBoard; with SpringBoard's main thread stuck
    // at boot it never returned, the remote server (one client at a time) stayed in it, and no `reboot` could reach the tablet.
    // Each call now runs on its own thread and is given up after the time left.
    __block BOOL answered = NO, lockedNow = NO;
    while (lockStatus && CFAbsoluteTimeGetCurrent() - t0 < most) {
        dispatch_semaphore_t done = dispatch_semaphore_create(0);
        answered = NO;
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            BOOL code = NO; const BOOL l = lockStatus(&code);
            lockedNow = l; answered = YES; dispatch_semaphore_signal(done);
        });
        const double left = most - (CFAbsoluteTimeGetCurrent() - t0);
        if (dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, (int64_t)((left > 1 ? left : 1) * NSEC_PER_SEC)))) break;   // no answer
        locked = lockedNow;
        if (locked) break;
        sleep(3);
    }
    (void)passcode;
    if (answered) sleep(3);
    report(@"waitready -> locked %d after %.0f s%@", locked, CFAbsoluteTimeGetCurrent() - t0, answered ? @"" : @" (SpringBoard does not answer)");
}
// fast1: end the round as soon as its script is done: a reboot returns the tablet to TWRP (the loader's misc arm), instead of waiting
// for the watchdog ping (600-720 s).
// a11y1 (2026-11-08): the two Accessibility switches that change how much the render server draws, set as Settings does
// (libAccessibility): `a11y rt 0|1` Reduce Transparency (EnhanceBackgroundContrast: solid materials instead of blurred glass) and
// `a11y rm 0|1` Reduce Motion (cross-fades instead of zooms); `a11y` alone reports both.
static void a11ySet(NSString *which, int value) {
    void *h = dlopen("/usr/lib/libAccessibility.dylib", RTLD_NOW);
    if (!h) { report(@"a11y no libAccessibility"); return; }
    typedef unsigned char (*Get)(void); typedef void (*Set)(unsigned char);
    Get rtGet = (Get)dlsym(h, "_AXSEnhanceBackgroundContrastEnabled"), rmGet = (Get)dlsym(h, "_AXSReduceMotionEnabled");
    Set rtSet = (Set)dlsym(h, "_AXSSetEnhanceBackgroundContrastEnabled"), rmSet = (Set)dlsym(h, "_AXSSetReduceMotionEnabled");
    if (which && value >= 0) {
        if ([which isEqualToString:@"rt"] && rtSet) rtSet(value ? 1 : 0);
        else if ([which isEqualToString:@"rm"] && rmSet) rmSet(value ? 1 : 0);
        else { report(@"a11y unknown %@", which); return; }
        usleep(300000);
    }
    report(@"a11y reduce-transparency %d reduce-motion %d (uid %d)", rtGet ? rtGet() : -1, rmGet ? rmGet() : -1, getuid());
}

// perf19 (2026-11-08): what the system says of the display's frame rate. Geometry Dash 2.208 paces itself by UIScreen's
// maximumFramesPerSecond (CADisableMinimumFrameDuration set) and ran at exactly 60 while the render server ran at 120: `dispinfo` prints
// CADisplay's rate properties and its modes (KVC, each guarded), to see which source says 60.
static NSString *kvc(id o, NSString *key) {
    @try { id v = [o valueForKey:key]; return v ? [NSString stringWithFormat:@"%@", v] : @"nil"; }
    @catch (NSException *e) { return @"-"; }
}
static void dispInfo(void) {
    Class cls = NSClassFromString(@"CADisplay");
    id main = cls ? ((id (*)(id, SEL))objc_msgSend)((id)cls, NSSelectorFromString(@"mainDisplay")) : nil;
    if (!main) { report(@"dispinfo no CADisplay main display"); return; }
    NSMutableString *row = [NSMutableString string];
    for (NSString *k in @[@"name", @"maximumFramesPerSecond", @"minimumFrameDuration", @"refreshRate", @"heartbeatRate", @"bounds",
                           @"nativeSize", @"latency", @"preferredFramesPerSecond", @"processId", @"displayType"])
        [row appendFormat:@" %@=%@", k, kvc(main, k)];
    id mode = [main valueForKey:@"currentMode"];
    [row appendFormat:@" | current %@x%@ %@ Hz", kvc(mode, @"width"), kvc(mode, @"height"), kvc(mode, @"refreshRate")];
    NSArray *modes = nil;
    @try { modes = [main valueForKey:@"availableModes"]; } @catch (NSException *e) {}
    [row appendFormat:@" | modes %lu:", (unsigned long)modes.count];
    for (id m in modes) [row appendFormat:@" %@x%@@%@", kvc(m, @"width"), kvc(m, @"height"), kvc(m, @"refreshRate")];
    report(@"dispinfo%@", row);
}

// perf19 (2026-11-08): the rate a display link gets here. `dlrate [fps] [seconds]` makes a CADisplayLink on the main display
// (CADisplay's own displayLinkWithTarget:selector:), asks preferredFrameRateRange {fps, fps, fps} (0: the default), runs it on a thread
// of its own and reports the callbacks per second and the link's duration/targetTimestamp spacing: whether the system hands a client 120.
@interface X910LinkCounter : NSObject
@property(atomic) unsigned ticks;
@property(atomic) double first, last, sumStep;
@end
@implementation X910LinkCounter
- (void)tick:(id)link {
    double ts = ((double (*)(id, SEL))objc_msgSend)(link, NSSelectorFromString(@"timestamp"));
    if (!self.ticks) self.first = ts; else self.sumStep += ts - self.last;
    self.last = ts; self.ticks = self.ticks + 1;
}
@end
typedef struct { float minimum, maximum, preferred; } X910FrameRateRange;
static NSString *dlRate(int fps, int seconds) {
    if (seconds <= 0 || seconds > 20) seconds = 3;
    Class linkClass = NSClassFromString(@"CADisplayLink");
    SEL make = NSSelectorFromString(@"displayLinkWithTarget:selector:");
    if (!linkClass || ![linkClass respondsToSelector:make]) return @"dlrate no CADisplayLink";
    X910LinkCounter *counter = [X910LinkCounter new];
    __block NSString *problem = nil;
    __block BOOL made = NO;
    dispatch_semaphore_t done = dispatch_semaphore_create(0);
    NSThread *thread = [[NSThread alloc] initWithBlock:^{
        @try {
            id link = ((id (*)(id, SEL, id, SEL))objc_msgSend)((id)linkClass, make, counter, @selector(tick:));
            made = link != nil;
            SEL range = NSSelectorFromString(@"setPreferredFrameRateRange:");
            if (link && fps > 0 && [link respondsToSelector:range]) {
                X910FrameRateRange r = {(float)fps, (float)fps, (float)fps};
                ((void (*)(id, SEL, X910FrameRateRange))objc_msgSend)(link, range, r);
            }
            SEL add = NSSelectorFromString(@"addToRunLoop:forMode:");
            if (link && [link respondsToSelector:add])
                ((void (*)(id, SEL, id, id))objc_msgSend)(link, add, [NSRunLoop currentRunLoop], NSRunLoopCommonModes);
            [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:seconds]];
            if (link && [link respondsToSelector:@selector(invalidate)]) ((void (*)(id, SEL))objc_msgSend)(link, @selector(invalidate));
        } @catch (NSException *e) {
            problem = [NSString stringWithFormat:@"%@: %@", e.name, e.reason];
        }
        dispatch_semaphore_signal(done);
    }];
    [thread start];
    if (dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, (int64_t)(seconds + 5) * NSEC_PER_SEC))) return @"dlrate timed out";
    const unsigned n = counter.ticks;
    return [NSString stringWithFormat:@"dlrate asked %d: %u callbacks in %d s = %.1f/s, mean step %.2f ms%@%@", fps, n, seconds, n / (double)seconds,
           n > 1 ? 1000.0 * counter.sumStep / (n - 1) : 0.0, made ? @"" : @" (no link)", problem ? [@" " stringByAppendingString:problem] : @""];
}

static void rebootNow(void) {
    report(@"reboot now (RB_QUICK)");
    sync(); usleep(300000);
    int rc = reboot(0x404); /* RB_AUTOBOOT | RB_NOSYNC | RB_QUICK */
    if (rc != 0) rc = reboot(0);
    report(@"reboot returned %d errno %d", rc, errno);
}

static void grabPngNow(void) {
    @autoreleasepool {
        Class D = NSClassFromString(@"CADisplay");
        id main = D ? ((id (*)(id, SEL))objc_msgSend)(D, sel_registerName("mainDisplay")) : nil;
        NSString *name = main ? ((id (*)(id, SEL))objc_msgSend)(main, sel_registerName("name")) : nil;
        if (!name) name = @"LCD";
        CGRect bounds = main ? ((CGRect (*)(id, SEL))objc_msgSend)(main, sel_registerName("bounds")) : CGRectMake(0, 0, 2960, 1848);
        size_t W = bounds.size.width > 0 ? (size_t)bounds.size.width : 2960;
        size_t H = bounds.size.height > 0 ? (size_t)bounds.size.height : 1848;
        size_t tw = W / 2, th = H / 2;
        void *qc = dlopen("/System/Library/Frameworks/QuartzCore.framework/QuartzCore", RTLD_NOW);
        bool (*snapshot)(mach_port_t, CFDictionaryRef) = qc ? dlsym(qc, "CARenderServerSnapshot") : NULL;
        int (*renderDisplay)(mach_port_t, CFStringRef, IOSurfaceRef, int, int) = qc ? dlsym(qc, "CARenderServerRenderDisplay") : NULL;
        CFStringRef *kMode = qc ? dlsym(qc, "kCASnapshotMode") : NULL;
        CFStringRef *kModeDisplay = qc ? dlsym(qc, "kCASnapshotModeDisplay") : NULL;
        CFStringRef *kDest = qc ? dlsym(qc, "kCASnapshotDestination") : NULL;
        CFStringRef *kName = qc ? dlsym(qc, "kCASnapshotDisplayName") : NULL;
        CFStringRef *kTransform = qc ? dlsym(qc, "kCASnapshotTransform") : NULL;
        IOSurfaceRef sf = NULL;
        bool ok = false;
        if (snapshot && kMode && kModeDisplay && kDest && kName && kTransform) {
            sf = snapSurface(tw, th);
            if (sf) {
                CATransform3D t = CATransform3DMakeScale(0.5, 0.5, 1.0);
                NSDictionary *o = @{(__bridge id)*kMode: (__bridge id)*kModeDisplay,
                                    (__bridge id)*kDest: (__bridge id)sf,
                                    (__bridge id)*kName: name,
                                    (__bridge id)*kTransform: [NSValue valueWithCATransform3D:t]};
                ok = snapshot(0, (__bridge CFDictionaryRef)o);
            }
        }
        if (!ok && renderDisplay) {
            if (sf) { CFRelease(sf); sf = NULL; }
            tw = W; th = H;
            sf = snapSurface(tw, th);
            if (sf) ok = (renderDisplay(0, (__bridge CFStringRef)name, sf, 0, 0) == 0);
        }
        if (!ok || !sf) {
            if (sf) CFRelease(sf);
            report(@"grabpng failed");
            return;
        }
        IOSurfaceLock(sf, kIOSurfaceLockReadOnly, NULL);
        void *base = IOSurfaceGetBaseAddress(sf);
        size_t bpr = IOSurfaceGetBytesPerRow(sf);
        size_t sw = IOSurfaceGetWidth(sf), sh = IOSurfaceGetHeight(sf);
        CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB();
        CGContextRef ctx = CGBitmapContextCreate(base, sw, sh, 8, bpr, cs,
            kCGImageAlphaPremultipliedFirst | kCGBitmapByteOrder32Little);
        CGImageRef img = ctx ? CGBitmapContextCreateImage(ctx) : NULL;
        NSMutableData *png = [NSMutableData data];
        if (img) {
            CGImageDestinationRef dst = CGImageDestinationCreateWithData((__bridge CFMutableDataRef)png, CFSTR("public.png"), 1, NULL);
            if (dst) {
                CGImageDestinationAddImage(dst, img, NULL);
                CGImageDestinationFinalize(dst);
                CFRelease(dst);
            }
            CGImageRelease(img);
        }
        if (ctx) CGContextRelease(ctx);
        if (cs) CGColorSpaceRelease(cs);
        IOSurfaceUnlock(sf, kIOSurfaceLockReadOnly, NULL);
        CFRelease(sf);
        if (png.length < 64) { report(@"grabpng encode_failed"); return; }
        NSString *b64 = [png base64EncodedStringWithOptions:0];
        report(@"grabpng ok %lux%lu bytes=%lu", (unsigned long)sw, (unsigned long)sh, (unsigned long)png.length);
        report(@"PNG_B64_START %@ PNG_B64_END", b64);
    }
}

static void authProbeNow(void) {
    @autoreleasepool {
        // 1. Directory ownership audit (metadata only)
        const char *dirs[] = {
            "/private/var/Keychains", "/private/var/installd", "/private/var/networkd",
            "/private/var/wireless", "/private/var/db/fpsd", "/private/var/db/adi",
            "/private/var/mobile/Library/FairPlay", "/private/var/db/com.apple.xpc.launchd"
        };
        for (size_t i = 0; i < sizeof(dirs)/sizeof(dirs[0]); i++) {
            struct stat st;
            if (lstat(dirs[i], &st) == 0)
                report(@"authprobe dir %s uid=%u gid=%u mode=%04o", dirs[i], st.st_uid, st.st_gid, (unsigned)(st.st_mode & 07777));
            else
                report(@"authprobe dir %s errno=%d", dirs[i], errno);
        }
        // 2. AKDevice BAA & Anisette (zero credentials, anonymous device provisioning check)
        dlopen("/System/Library/PrivateFrameworks/AuthKit.framework/AuthKit", RTLD_NOW);
        Class akDevCls = NSClassFromString(@"AKDevice");
        if (akDevCls) {
            id dev = ((id (*)(id, SEL))objc_msgSend)(akDevCls, sel_registerName("currentDevice"));
            BOOL baa = (dev && [dev respondsToSelector:sel_registerName("isStrongDeviceIdentitySupported")])
                ? ((BOOL (*)(id, SEL))objc_msgSend)(dev, sel_registerName("isStrongDeviceIdentitySupported")) : -1;
            BOOL virtualDev = (dev && [dev respondsToSelector:sel_registerName("isVirtualMachine")])
                ? ((BOOL (*)(id, SEL))objc_msgSend)(dev, sel_registerName("isVirtualMachine")) : -1;
            report(@"authprobe AKDevice strongIdentity=%d virtualMachine=%d", (int)baa, (int)virtualDev);
        } else {
            report(@"authprobe AKDevice class_missing");
        }
        Class aniCls = NSClassFromString(@"AKAnisetteProvisioningController");
        if (aniCls) {
            id ctrl = [[aniCls alloc] init];
            dispatch_semaphore_t sem = dispatch_semaphore_create(0);
            __block NSString *aniSummary = @"timeout";
            if ([ctrl respondsToSelector:sel_registerName("anisetteDataWithCompletion:")]) {
                void (^cb)(id, NSError *) = ^(id data, NSError *err) {
                    if (data) {
                        NSString *mid = [data respondsToSelector:sel_registerName("machineID")] ? ((id (*)(id, SEL))objc_msgSend)(data, sel_registerName("machineID")) : nil;
                        NSString *otp = [data respondsToSelector:sel_registerName("oneTimePassword")] ? ((id (*)(id, SEL))objc_msgSend)(data, sel_registerName("oneTimePassword")) : nil;
                        aniSummary = [NSString stringWithFormat:@"ok mid_len=%lu otp_len=%lu", (unsigned long)mid.length, (unsigned long)otp.length];
                    } else {
                        aniSummary = [NSString stringWithFormat:@"err domain=%@ code=%ld", err.domain ?: @"nil", (long)err.code];
                    }
                    dispatch_semaphore_signal(sem);
                };
                ((void (*)(id, SEL, id))objc_msgSend)(ctrl, sel_registerName("anisetteDataWithCompletion:"), cb);
                dispatch_semaphore_wait(sem, dispatch_time(DISPATCH_TIME_NOW, 15 * NSEC_PER_SEC));
            } else {
                aniSummary = @"selector_missing";
            }
            report(@"authprobe AKAnisette %@", aniSummary);
        } else {
            report(@"authprobe AKAnisette class_missing");
        }
        // 3. ACAccountStore account types
        dlopen("/System/Library/Frameworks/Accounts.framework/Accounts", RTLD_NOW);
        Class acCls = NSClassFromString(@"ACAccountStore");
        if (acCls) {
            id store = [[acCls alloc] init];
            for (NSString *tid in @[@"com.apple.account.AppleAccount", @"com.apple.account.iTunesStore", @"com.apple.account.idms"]) {
                id at = ((id (*)(id, SEL, id))objc_msgSend)(store, sel_registerName("accountTypeWithAccountTypeIdentifier:"), tid);
                report(@"authprobe ACAccountType %@ present=%d", tid, at != nil);
            }
        }
        // 4. Synthetic SecAccessControl Keychain tests (immediately deleted)
        NSData *dummy = [@"x910-acl-dummy" dataUsingEncoding:NSUTF8StringEncoding];
        struct { const char *name; CFTypeRef prot; SecAccessControlCreateFlags flags; } cases[] = {
            {"cku_plain", kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly, 0},
            {"akpu_plain", kSecAttrAccessibleWhenPasscodeSetThisDeviceOnly, 0},
            {"akpu_passcode", kSecAttrAccessibleWhenPasscodeSetThisDeviceOnly, kSecAccessControlDevicePasscode},
            {"cku_userpres", kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly, kSecAccessControlUserPresence},
        };
        for (size_t i = 0; i < sizeof(cases)/sizeof(cases[0]); i++) {
            NSString *acct = [NSString stringWithFormat:@"acltest-%s", cases[i].name];
            NSDictionary *delQ = @{(__bridge id)kSecClass: (__bridge id)kSecClassGenericPassword,
                                   (__bridge id)kSecAttrService: @"com.unixnu.x910.acltest",
                                   (__bridge id)kSecAttrAccount: acct};
            SecItemDelete((__bridge CFDictionaryRef)delQ);
            NSMutableDictionary *addQ = [delQ mutableCopy];
            addQ[(__bridge id)kSecValueData] = dummy;
            SecAccessControlRef acl = NULL;
            CFErrorRef cfErr = NULL;
            if (cases[i].flags != 0) {
                acl = SecAccessControlCreateWithFlags(NULL, cases[i].prot, cases[i].flags, &cfErr);
                if (acl) addQ[(__bridge id)kSecAttrAccessControl] = (__bridge id)acl;
            } else {
                addQ[(__bridge id)kSecAttrAccessible] = (__bridge id)cases[i].prot;
            }
            OSStatus stAdd = SecItemAdd((__bridge CFDictionaryRef)addQ, NULL);
            NSMutableDictionary *getQ = [delQ mutableCopy];
            getQ[(__bridge id)kSecReturnData] = @YES;
            CFTypeRef outRef = NULL;
            OSStatus stGet = (stAdd == errSecSuccess) ? SecItemCopyMatching((__bridge CFDictionaryRef)getQ, &outRef) : -1;
            BOOL matched = (stGet == errSecSuccess && outRef && [(__bridge NSData *)outRef isEqualToData:dummy]);
            if (outRef) CFRelease(outRef);
            SecItemDelete((__bridge CFDictionaryRef)delQ);
            if (acl) CFRelease(acl);
            if (cfErr) CFRelease(cfErr);
            report(@"authprobe kc %s acl=%d add=%d get=%d match=%d", cases[i].name, acl != NULL, (int)stAdd, (int)stGet, matched);
        }
    }
}

// ci6: the Home button as a keyboard event (consumer page 0x0c, Menu 0x40): rotation does not touch buttons, so it reaches the Home
// Screen where synthetic swipes do nothing (CA_MAIN_DISPLAY_ORIENTATION=1, rot3/rot4).
static void homeButton(void) {
    if (!loadHid() || !ensureClient()) return;
    void *h = dlopen("/System/Library/Frameworks/IOKit.framework/IOKit", RTLD_NOW);
    IOHIDEventRef (*createKey)(CFAllocatorRef, uint64_t, uint32_t, uint32_t, Boolean, uint32_t) =
        h ? (IOHIDEventRef (*)(CFAllocatorRef, uint64_t, uint32_t, uint32_t, Boolean, uint32_t))dlsym(h, "IOHIDEventCreateKeyboardEvent") : NULL;
    if (!createKey) { report(@"homebutton: no IOHIDEventCreateKeyboardEvent"); return; }
    for (int down = 1; down >= 0; --down) {
        IOHIDEventRef e = createKey(kCFAllocatorDefault, mach_absolute_time(), 0x0c, 0x40, (Boolean)down, 0);
        if (!e) continue;
        if (pSetSenderID) pSetSenderID(e, 0x8000000817319376ULL);
        pDispatchEvent(gClient, e);
        CFRelease(e);
        usleep(80000);
    }
    report(@"homebutton sent");
}
// ci6: SIGTERM to every process named (p_comm prefix) — iconservicesagent re-renders after iconpurge; launchd restarts it on demand.
static NSArray *signalProc(NSString *name, int sig);
static void killProc(NSString *name) {
    NSArray *killed = signalProc(name, SIGTERM);
    report(@"killproc %@ -> %@", name, killed.count ? [killed componentsJoinedByString:@","] : @"none");
}
// gest5: put a saved Home Screen layout back (IconState.plist from SRC, mobile 0644, renamed into place), then SIGKILL SpringBoard so
// its in-memory layout is never written over it; the relaunched SpringBoard reads the restored file.
static void restoreIcons(NSString *src) {
    NSString *dst = @"/private/var/mobile/Library/SpringBoard/IconState.plist", *tmp = [dst stringByAppendingString:@".x910"];
    NSData *d = [NSData dataWithContentsOfFile:src];
    if (!d.length || ![NSPropertyListSerialization propertyListWithData:d options:0 format:NULL error:nil]) { report(@"restoreicons %@ -> unreadable", src); return; }
    if (![d writeToFile:tmp atomically:NO]) { report(@"restoreicons %@ -> write failed", src); return; }
    chown(tmp.fileSystemRepresentation, 501, 501); chmod(tmp.fileSystemRepresentation, 0644);
    if (rename(tmp.fileSystemRepresentation, dst.fileSystemRepresentation)) { report(@"restoreicons %@ -> rename errno %d", src, errno); return; }
    NSArray *killed = signalProc(@"SpringBoard", SIGKILL);
    report(@"restoreicons %@ -> %lu bytes, SpringBoard %@", src, (unsigned long)d.length, killed.count ? [killed componentsJoinedByString:@","] : @"none");
}
static NSArray *signalProc(NSString *name, int sig) {
    int mib[3] = {CTL_KERN, KERN_PROC, KERN_PROC_ALL}; size_t len = 0;
    if (sysctl(mib, 3, NULL, &len, NULL, 0)) return @[];
    len += 32 * sizeof(struct kinfo_proc);
    struct kinfo_proc *procs = malloc(len);
    if (!procs || sysctl(mib, 3, procs, &len, NULL, 0)) { free(procs); return @[]; }
    const char *want = name.UTF8String; const size_t wantLen = strlen(want) < MAXCOMLEN ? strlen(want) : MAXCOMLEN;
    NSMutableArray *killed = [NSMutableArray array];
    for (size_t i = 0; i < len / sizeof(struct kinfo_proc); ++i)
        if (!strncmp(procs[i].kp_proc.p_comm, want, wantLen) && procs[i].kp_proc.p_pid != getpid()) {
            kill(procs[i].kp_proc.p_pid, sig); [killed addObject:@(procs[i].kp_proc.p_pid)];
        }
    free(procs);
    return killed;
}

// ci4: a child of the helper runs args (its own stdout/stderr captured, whole output in Logs/x910-<tag>-<pid>.txt); ci3's in-process
// mtllib got the helper killed by jetsam (launchd's 6 MB inactive limit for daemons) as soon as Metal loaded.
// gest17 (rot4): runbg LOG PATH [ARGS...] starts PATH as the helper's user (root) with stdout/stderr appended to LOG and does not wait;
// filetail PATH [BYTES] reports the file's last BYTES (default 2000, at most 3500) with newlines as " / ".
static void runBg(NSArray<NSString *> *w) {
    int fd = open(w[1].UTF8String, O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (fd < 0) { report(@"runbg: open %@: %s", w[1], strerror(errno)); return; }
    posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa);
    posix_spawn_file_actions_adddup2(&fa, fd, 1);
    posix_spawn_file_actions_adddup2(&fa, fd, 2);
    char **argv = calloc(w.count, sizeof(char *));
    for (NSUInteger i = 2; i < w.count; i++) argv[i - 2] = (char *)w[i].UTF8String;
    pid_t pid = 0; int rc = posix_spawn(&pid, w[2].UTF8String, &fa, NULL, argv, environ);
    close(fd); posix_spawn_file_actions_destroy(&fa); free(argv);
    report(@"runbg %@ pid %d rc %d (%s)", w[2], pid, rc, rc ? strerror(rc) : "ok");
}
static void fileTail(NSString *path, unsigned bytes) {
    if (!bytes || bytes > 3500) bytes = bytes ? 3500 : 2000;
    NSData *d = [NSData dataWithContentsOfFile:path];
    if (!d) { report(@"filetail %@: unreadable", path); return; }
    NSUInteger from = d.length > bytes ? d.length - bytes : 0;
    NSString *t = [[NSString alloc] initWithData:[d subdataWithRange:NSMakeRange(from, d.length - from)] encoding:NSUTF8StringEncoding] ?: @"(not utf8)";
    report(@"filetail %@ (%lu B) | %@", path, (unsigned long)d.length, [t stringByReplacingOccurrencesOfString:@"\n" withString:@" / "]);
}
// gest18 (rot R3): the Qualcomm sensor core client of libssc over kern.x910_ssc (kernel r72: our QRTR port to the sensors' QMI service
// 0x190). QMI control 0x20 carries a protobuf SscClientRequest (TLV 0x01, u16 length prefix) with report type large (TLV 0x10 = 1);
// reports come as indications 0x21/0x22 (TLV 0x02 = SscClientResponse). ssc SECONDS RATE [TYPE] looks up TYPE's sensor id (SUID sensor
// 0xABAB.., msg 512 -> 768), enables its stream (513, SscEnableConfigRequest sample_rate) and reports the samples (1025) once a second.
// With orient=1 (autorot) it also turns the UI: gravity -> device orientation with hysteresis (rotation lock is SpringBoard's job).
typedef struct { uint8_t b[1024]; uint32_t n; } PB;
static void pbByte(PB *p, uint8_t v) { if (p->n < sizeof p->b) p->b[p->n++] = v; }
static void pbVar(PB *p, uint64_t v) { do { uint8_t c = v & 0x7f; v >>= 7; pbByte(p, c | (v ? 0x80 : 0)); } while (v); }
static void pbKey(PB *p, unsigned field, unsigned wire) { pbVar(p, (field << 3) | wire); }
static void pbF32(PB *p, unsigned field, uint32_t v) { pbKey(p, field, 5); for (int i = 0; i < 4; i++) pbByte(p, (v >> (8 * i)) & 0xff); }
static void pbF64(PB *p, unsigned field, uint64_t v) { pbKey(p, field, 1); for (int i = 0; i < 8; i++) pbByte(p, (v >> (8 * i)) & 0xff); }
static void pbBytes(PB *p, unsigned field, const void *d, uint32_t n) { pbKey(p, field, 2); pbVar(p, n); for (uint32_t i = 0; i < n; i++) pbByte(p, ((const uint8_t *)d)[i]); }
static void pbSub(PB *p, unsigned field, const PB *sub) { pbBytes(p, field, sub->b, sub->n); }
// A protobuf field walker: returns 1 and the next field (wire 0: v; 1/5: v; 2: d/n), 0 at the end or on a malformed buffer.
typedef struct { const uint8_t *d; uint32_t n, at; } PR;
static int prVar(PR *r, uint64_t *v) { *v = 0; for (int s = 0; s < 64 && r->at < r->n; s += 7) { uint8_t c = r->d[r->at++]; *v |= (uint64_t)(c & 0x7f) << s; if (!(c & 0x80)) return 1; } return 0; }
static int prNext(PR *r, unsigned *field, unsigned *wire, uint64_t *v, const uint8_t **d, uint32_t *n) {
    uint64_t key; if (r->at >= r->n || !prVar(r, &key)) return 0;
    *field = (unsigned)(key >> 3); *wire = key & 7; *d = NULL; *n = 0;
    if (*wire == 0) return prVar(r, v);
    if (*wire == 1 || *wire == 5) { unsigned k = *wire == 1 ? 8 : 4; if (r->at + k > r->n) return 0; *v = 0; for (unsigned i = 0; i < k; i++) *v |= (uint64_t)r->d[r->at + i] << (8 * i); *d = r->d + r->at; r->at += k; return 1; }
    if (*wire == 2) { uint64_t len; if (!prVar(r, &len) || r->at + len > r->n) return 0; *d = r->d + r->at; *n = (uint32_t)len; r->at += (uint32_t)len; return 1; }
    return 0;
}
static uint16_t gSscTxn = 1;
static int sscSend(uint64_t low, uint64_t high, uint32_t msgId, const PB *body) {
    PB uid = {0}, cfg = {0}, req = {0}, all = {0};
    pbF64(&uid, 1, low); pbF64(&uid, 2, high);
    pbKey(&cfg, 1, 0); pbVar(&cfg, 1); pbKey(&cfg, 2, 0); pbVar(&cfg, 0);   // processor APSS, suspend mode wakeup
    if (body) pbBytes(&req, 2, body->b, body->n);
    pbSub(&all, 1, &uid); pbF32(&all, 2, msgId); pbSub(&all, 3, &cfg); pbSub(&all, 4, &req);
    uint8_t q[1100]; uint32_t n = 7;
    q[n++] = 0x01; uint16_t tl = (uint16_t)(2 + all.n); q[n++] = tl & 0xff; q[n++] = tl >> 8; q[n++] = all.n & 0xff; q[n++] = all.n >> 8;
    memcpy(q + n, all.b, all.n); n += all.n;
    q[n++] = 0x10; q[n++] = 1; q[n++] = 0; q[n++] = 1;   // report type large
    const uint16_t txn = gSscTxn++, len = (uint16_t)(n - 7);
    q[0] = 0; q[1] = txn & 0xff; q[2] = txn >> 8; q[3] = 0x20; q[4] = 0; q[5] = len & 0xff; q[6] = len >> 8;
    int32_t rc = -9; size_t rl = sizeof rc;
    if (sysctlbyname("kern.x910_ssc", &rc, &rl, q, n)) return -errno;
    return rc;
}
static NSString *hexOf(const uint8_t *d, uint32_t n, uint32_t cap) {
    NSMutableString *s = [NSMutableString string]; for (uint32_t i = 0; i < n && i < cap; i++) [s appendFormat:@"%02x", d[i]]; return s;
}
static void (*gSampleHook)(const float g[3]);
static int hidAccelSetup(void);
static int gHidVerbose;   // gest24: every accelerometer sample (m/s2, SSC frame) also goes here when set
static int sscRun(unsigned seconds, float rate, NSString *type, int orient) {   // seconds 0: for good (boot autorot, quiet)
    const uint64_t kSuid = 0xABABABABABABABABull;
    PB look = {0}; const char *t = type.UTF8String; pbBytes(&look, 1, t, (uint32_t)strlen(t)); pbKey(&look, 2, 0); pbVar(&look, 1);
    int rc = sscSend(kSuid, kSuid, 512, &look);
    if (seconds || rc) report(@"ssc lookup %@ -> %d", type, rc);
    if (rc) return -1;
    uint64_t sLow = 0, sHigh = 0; int enabled = 0; unsigned samples = 0, msgs = 0, other = 0, lastShown = 0; float g[3] = {0, 0, 0};
    int cur = 0, cand = 0; unsigned candSince = 0;
    // gest22: start from the use orientation (etc/x910/orientation, 4) so a tablet lying flat keeps it; change only on clear gravity.
    void (*setOrientation)(uint8_t) = NULL;
    if (orient) {
        gAutorot = 1;
        NSString *flip = [NSString stringWithContentsOfFile:kAutorotFlipPath encoding:NSUTF8StringEncoding error:nil];
        gAutorotFlip = flip ? ([flip intValue] & 3) : kAutorotFlipDefault;
        NSString *turn = [NSString stringWithContentsOfFile:kAutorotTurnPath encoding:NSUTF8StringEncoding error:nil];
        if (turn) gAutorotTurn = [turn intValue] & 3;
    }
    if (orient) { void *h = dlopen("/System/Library/PrivateFrameworks/BackBoardServices.framework/BackBoardServices", RTLD_NOW); setOrientation = h ? (void (*)(uint8_t))dlsym(h, "BKSHIDServicesSetDeviceOrientationForAutomation") : NULL; }
    if (setOrientation) { cur = cand = bootOrientation() ? bootOrientation() : 4; setOrientation((uint8_t)cur); }
    const uint64_t t0 = mach_absolute_time(); mach_timebase_info_data_t tb; mach_timebase_info(&tb);
    for (;;) {
        const unsigned ms = (unsigned)((mach_absolute_time() - t0) * tb.numer / tb.denom / 1000000);
        if (seconds && ms > seconds * 1000) break;
        if (!seconds && !enabled && ms > 15000) { gAutorot = 0; return -2; }   // no answer to the lookup: the caller retries
        uint8_t buf[4 + 2048]; size_t bl = sizeof buf;
        if (sysctlbyname("kern.x910_ssc", buf, &bl, NULL, 0)) { report(@"ssc pop: %s", strerror(errno)); gAutorot = 0; return -3; }
        uint32_t got; memcpy(&got, buf, 4);
        if (!got) { usleep(seconds ? 20000 : 60000); if (seconds && ms / 1000 != lastShown && samples) { lastShown = ms / 1000; report(@"ssc %@ t=%u s samples %u g %.2f %.2f %.2f orient %d", type, lastShown, samples, g[0], g[1], g[2], cur); } continue; }
        msgs++;
        const uint8_t *m = buf + 4; if (got < 7) continue;
        const uint8_t kind = m[0]; const uint16_t mid = m[3] | m[4] << 8; const uint32_t tlen = m[5] | m[6] << 8;
        if (msgs <= 6) report(@"ssc msg type %u id 0x%x len %u: %@", kind, mid, tlen, hexOf(m, got, 48));
        const uint8_t *data = NULL; uint32_t dn = 0;
        for (uint32_t at = 7; at + 3 <= got && at + 3 <= 7 + tlen;) {
            const uint8_t ty = m[at]; const uint32_t l = m[at + 1] | m[at + 2] << 8; at += 3; if (at + l > got) break;
            if ((mid == 0x21 || mid == 0x22) && ty == 0x02 && l >= 2) { dn = m[at] | m[at + 1] << 8; data = m + at + 2; if (dn > l - 2) dn = l - 2; }
            if (mid == 0x20 && ty == 0x02 && l >= 4 && (m[at] | m[at + 1])) report(@"ssc response result %u error %u", m[at] | m[at + 1] << 8, m[at + 2] | m[at + 3] << 8);
            at += l;
        }
        if (!data) continue;
        PR r = {data, dn, 0}; unsigned f, wt; uint64_t v; const uint8_t *d; uint32_t n; uint64_t uLow = 0, uHigh = 0;
        while (prNext(&r, &f, &wt, &v, &d, &n)) {
            if (f == 1 && wt == 2) { PR u = {d, n, 0}; unsigned f2, w2; uint64_t v2; const uint8_t *d2; uint32_t n2; while (prNext(&u, &f2, &w2, &v2, &d2, &n2)) { if (f2 == 1) uLow = v2; else if (f2 == 2) uHigh = v2; } }
            if (f != 2 || wt != 2) continue;
            PR e = {d, n, 0}; unsigned f2, w2; uint64_t v2; const uint8_t *d2; uint32_t n2; uint32_t emsg = 0; const uint8_t *pd = NULL; uint32_t pn = 0;
            while (prNext(&e, &f2, &w2, &v2, &d2, &n2)) { if (f2 == 1) emsg = (uint32_t)v2; else if (f2 == 3 && w2 == 2) { pd = d2; pn = n2; } }
            if (emsg == 768 && pd) {   // SscSuidResponse: the first sensor id of our type
                PR s2 = {pd, pn, 0}; unsigned f3, w3; uint64_t v3; const uint8_t *d3; uint32_t n3;
                while (prNext(&s2, &f3, &w3, &v3, &d3, &n3)) if (f3 == 2 && w3 == 2 && !sLow && !sHigh) {
                    PR u = {d3, n3, 0}; unsigned f4, w4; uint64_t v4; const uint8_t *d4; uint32_t n4;
                    while (prNext(&u, &f4, &w4, &v4, &d4, &n4)) { if (f4 == 1) sLow = v4; else if (f4 == 2) sHigh = v4; }
                }
                report(@"ssc suid %@ low 0x%llx high 0x%llx", type, sLow, sHigh);
                if ((sLow || sHigh) && !enabled) {
                    PB en = {0}; uint32_t bits; memcpy(&bits, &rate, 4); pbF32(&en, 1, bits);
                    rc = sscSend(sLow, sHigh, 513, &en); enabled = 1; report(@"ssc enable %.1f Hz -> %d", rate, rc);
                }
            } else if (emsg == 1025 && pd && uLow == sLow && uHigh == sHigh) {
                PR s2 = {pd, pn, 0}; unsigned f3, w3; uint64_t v3; const uint8_t *d3; uint32_t n3; unsigned k = 0;
                while (prNext(&s2, &f3, &w3, &v3, &d3, &n3)) if (f3 == 1) {
                    if (w3 == 5 && k < 3) { uint32_t b = (uint32_t)v3; memcpy(&g[k++], &b, 4); }
                    else if (w3 == 2) for (uint32_t i = 0; i + 4 <= n3 && k < 3; i += 4) memcpy(&g[k++], d3 + i, 4);
                }
                samples++;
                if (gSampleHook) gSampleHook(g);
                if (setOrientation) {   // Linux mount matrix 0,1,0;-1,0,0;0,0,1: device x = sensor y, device y = -sensor x
                    // gest22: iio-sensor-proxy's reading of that frame (Ubuntu on this tablet): y < 0 normal, y > 0 bottom up, x > 0 right
                    // edge up (= UIKit landscape left, 3), x < 0 left edge up (landscape right, 4). Only clear tilts count (|dz| < 7 m/s2).
                    const float dx = g[1], dy = -g[0], dz = g[2];
                    int raw = 0;
                    if (fabsf(dz) < 7.0f) {
                        if (fabsf(dy) > fabsf(dx) * 1.4f && fabsf(dy) > 4.0f) raw = ((dy > 0) ^ ((gAutorotFlip >> 1) & 1)) ? 2 : 1;  // portrait
                        else if (fabsf(dx) > fabsf(dy) * 1.4f && fabsf(dx) > 4.0f) raw = ((dx > 0) ^ (gAutorotFlip & 1)) ? 3 : 4;  // landscape
                    }
                    const int want = raw ? autorotTurned(raw) : cur;   // gest28: the 90-degree correction
                    if (want != cand) { cand = want; candSince = ms; }
                    if (cand && cand != cur && ms - candSince > 400) { cur = cand; setOrientation((uint8_t)cur); report(@"ssc orient -> %d (g %.2f %.2f %.2f)", cur, g[0], g[1], g[2]); }
                }
            } else if (other++ < 6) report(@"ssc event msg %u (%u B) from 0x%llx", emsg, pn, uLow);
        }
    }
    if (enabled) report(@"ssc disable -> %d", sscSend(sLow, sHigh, 10, NULL));
    gAutorot = 0;
    report(@"ssc end %@: %u messages, %u samples, last g %.2f %.2f %.2f orient %d", type, msgs, samples, g[0], g[1], g[2], cur);
    return 0;
}
// gest19 (rot R4): with etc/x910/autorot the helper starts the sensors itself at boot: waits for kern.x910_ssc (kernel r72, registered once
// the sensors domain is attached), starts /usr/libexec/hexagonrpcd (log Logs/x910-rpcd.log) and keeps `autorot` running for good,
// retrying while the sensors' service is not up and restarting the file server if it exits.
static void autorotBoot(void) {
    int mib[8]; size_t n = 8; unsigned waited = 0;
    while (sysctlnametomib("kern.x910_ssc", mib, &n) && waited < 1800) { sleep(5); waited += 5; n = 8; }
    if (waited >= 1800) { report(@"autorot boot: no kern.x910_ssc after %u s", waited); return; }
    report(@"autorot boot: kern.x910_ssc after %u s", waited);
    if ([[NSFileManager defaultManager] fileExistsAtPath:@"/private/var/ngpu/etc/x910/hidaccel"]) {   // gest26: CoreMotion's accelerometer
        gHidVerbose = 0;
        report(@"autorot boot: HID accelerometer service %d", hidAccelSetup());
    }
    pid_t rpcd = 0; unsigned tries = 0;
    for (;;) {
        if (!rpcd || kill(rpcd, 0)) {
            // gest22: a fresh log each boot (the file server logs every file the DSP opens, ~1 MB a boot)
            int fd = open("/private/var/mobile/Library/Logs/x910-rpcd.log", O_WRONLY | O_CREAT | (rpcd ? O_APPEND : O_TRUNC), 0644);
            posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa);
            if (fd >= 0) { posix_spawn_file_actions_adddup2(&fa, fd, 1); posix_spawn_file_actions_adddup2(&fa, fd, 2); }
            char *argv[] = {"/usr/libexec/hexagonrpcd", "-f", "/dev/null", "-d", "adsp", "-s", "-R", "/private/var/ngpu/hexfs", NULL};
            int rc = posix_spawn(&rpcd, argv[0], &fa, NULL, argv, environ);
            if (fd >= 0) close(fd);
            posix_spawn_file_actions_destroy(&fa);
            report(@"autorot boot: hexagonrpcd pid %d rc %d", rpcd, rc);
            if (rc) rpcd = 0;
        }
        const int r = sscRun(0, 10.0f, @"accel", 1);
        if (++tries <= 3 || tries % 60 == 0) report(@"autorot boot: run %u ended %d", tries, r);
        sleep(r == -1 ? 1 : 2);   // gest29: the sensors service usually appears within seconds of the file server
    }
}
// gest24 (native rotation path, prototype): a user-space HID virtual service in backboardd's event system that looks like an iPad's
// accelerometer (PrimaryUsagePage 0xff00, PrimaryUsage 3) and carries the SSC samples as accelerometer events in G (Apple's frame:
// face up z = -1). locationd finds its sensors through IOHIDEventSystemClient matching (its imports), so CoreMotion (and from it the
// device orientation and apps' CMMotionManager) may read it. `--hidaccel SECONDS` runs it in a child; each property locationd asks for
// or sets is logged. `--cmaccel SECONDS` reads CMMotionManager's accelerometer in another child to see whether the chain reaches it.
typedef void (*VSNotify)(void *target, void *refcon, void *svc, uint32_t type, CFDictionaryRef prop);
typedef Boolean (*VSSetProp)(void *target, void *refcon, void *svc, CFStringRef key, CFTypeRef val);
typedef CFTypeRef (*VSCopyProp)(void *target, void *refcon, void *svc, CFStringRef key);
typedef void *(*VSCopyEvent)(void *target, void *refcon, void *svc, uint32_t type, void *matching, uint32_t options);
typedef int (*VSSetOutput)(void *target, void *refcon, void *svc, void *event);
typedef struct { VSNotify notify; VSSetProp setProperty; VSCopyProp copyProperty; VSCopyEvent copyEvent; VSSetOutput setOutputEvent; } VSCallbacks;
static void *gVsvc;
static Boolean (*pVsDispatch)(void *svc, void *event);
static void *(*pAccelEvent)(CFAllocatorRef, uint64_t, double, double, double, uint32_t);
static unsigned gHidSent, gHidAsked;
static int gHidVerbose = 1;
static void vsNotify(void *t, void *r, void *svc, uint32_t type, CFDictionaryRef prop) { printf("vs notify %u %s\n", type, prop ? [[(__bridge NSDictionary *)prop description] UTF8String] : "-"); }
static Boolean vsSetProp(void *t, void *r, void *svc, CFStringRef key, CFTypeRef val) { printf("vs set %s = %s\n", [(__bridge NSString *)key UTF8String], val ? [[(__bridge id)val description] UTF8String] : "-"); return true; }
static CFTypeRef vsCopyProp(void *t, void *r, void *svc, CFStringRef key) {
    NSString *k = (__bridge NSString *)key; id v = nil;
    if ([k isEqualToString:@"PrimaryUsagePage"]) v = @0xff00;
    else if ([k isEqualToString:@"PrimaryUsage"]) v = @3;
    else if ([k isEqualToString:@"DeviceUsagePairs"]) v = @[@{@"DeviceUsagePage": @0xff00, @"DeviceUsage": @3}];
    else if ([k isEqualToString:@"Built-In"]) v = @YES;
    else if ([k isEqualToString:@"Transport"]) v = @"SPU";
    else if ([k isEqualToString:@"Product"]) v = @"X910 accelerometer";
    else if ([k isEqualToString:@"PhysicalDeviceUniqueID"]) v = @"org.unixnu.x910.accel";
    else if ([k isEqualToString:@"SupportsAccelEvents"] || [k isEqualToString:@"Accel"]) v = @YES;
    if (gHidAsked++ < 200) printf("vs copy %s -> %s\n", k.UTF8String, v ? [[v description] UTF8String] : "(none)");
    return v ? CFBridgingRetain(v) : NULL;
}
static void *vsCopyEvent(void *t, void *r, void *svc, uint32_t type, void *matching, uint32_t options) { printf("vs copyEvent type %u\n", type); return NULL; }
static int vsSetOutput(void *t, void *r, void *svc, void *event) { return 0; }
static void hidHook(const float g[3]) {
    if (!gVsvc || !pVsDispatch || !pAccelEvent) return;
    // the SSC frame through the Linux mount matrix (portrait-native frame), then Apple's sign (gravity reads -1 G on the down axis)
    const double ax = -g[1] / 9.80665, ay = g[0] / 9.80665, az = -g[2] / 9.80665;
    void *ev = pAccelEvent(kCFAllocatorDefault, mach_absolute_time(), ax, ay, az, 0);
    if (!ev) return;
    const Boolean ok = pVsDispatch(gVsvc, ev);
    CFRelease(ev);
    if (gHidSent++ < 3 || (gHidVerbose && gHidSent % 100 == 1)) printf("vs dispatch #%u ok %d g %.3f %.3f %.3f\n", gHidSent, ok, ax, ay, az);
}
static int hidAccelSetup(void) {
    void *iokit = dlopen("/System/Library/Frameworks/IOKit.framework/IOKit", RTLD_NOW);
    void *(*clientCreate)(CFAllocatorRef, int, CFDictionaryRef) = dlsym(iokit, "IOHIDEventSystemClientCreateWithType");
    void (*setQueue)(void *, dispatch_queue_t) = dlsym(iokit, "IOHIDEventSystemClientSetDispatchQueue");
    void (*activate)(void *) = dlsym(iokit, "IOHIDEventSystemClientActivate");
    void *(*vsCreate)(void *, void *, VSCallbacks, void *, void *) = dlsym(iokit, "IOHIDVirtualServiceClientCreate");
    pVsDispatch = dlsym(iokit, "IOHIDVirtualServiceClientDispatchEvent");
    pAccelEvent = dlsym(iokit, "IOHIDEventCreateAccelerometerEvent");
    printf("hidaccel symbols client %p queue %p activate %p vs %p dispatch %p accel %p\n", clientCreate, setQueue, activate, vsCreate, pVsDispatch, pAccelEvent);
    if (!clientCreate || !vsCreate || !pVsDispatch || !pAccelEvent) return 2;
    void *client = clientCreate(kCFAllocatorDefault, 4, NULL);   // simple client
    printf("hidaccel client %p\n", client);
    if (!client) return 3;
    dispatch_queue_t q = dispatch_queue_create("x910.hidaccel", DISPATCH_QUEUE_SERIAL);
    if (setQueue) setQueue(client, q);
    if (activate) activate(client);
    VSCallbacks cb = {vsNotify, vsSetProp, vsCopyProp, vsCopyEvent, vsSetOutput};
    gVsvc = vsCreate(client, NULL, cb, NULL, NULL);
    printf("hidaccel virtual service %p\n", gVsvc);
    if (!gVsvc) return 4;
    gSampleHook = hidHook;
    return 0;
}
static int hidAccelChild(unsigned seconds) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    const int rc = hidAccelSetup();
    if (rc) return rc;
    sscRun(seconds, 25.0f, @"accel", 0);
    printf("hidaccel end: %u events dispatched, %u property questions\n", gHidSent, gHidAsked);
    return 0;
}
// gest26 (owner 2026-11-10: "lo que tengas que hacer para que funcione"): locationd back. sheng-lite disabled it during bring-up and
// launchd keeps that in its own /private/var/db/com.apple.xpc.launchd/disabled.plist on Data (the kernel's policy writer runs before Data is
// mounted, so it can no longer undo it). With etc/x910/enable-locationd the helper removes the label from that file at each boot; launchd
// reads it at its next start, so locationd runs from the following boot (CoreMotion, location).
static void enableLaunchdJob(NSString *label) {
    NSString *path = @"/private/var/db/com.apple.xpc.launchd/disabled.plist";
    NSData *d = [NSData dataWithContentsOfFile:path];
    NSMutableDictionary *m = d ? [NSPropertyListSerialization propertyListWithData:d options:NSPropertyListMutableContainers format:NULL error:nil] : nil;
    if (![m isKindOfClass:[NSMutableDictionary class]]) { report(@"enablejob %@: %@ unreadable", label, path); return; }
    struct stat st0 = {0}; stat(path.fileSystemRepresentation, &st0);
    if (!m[label] || ![m[label] boolValue]) {
        // BootWatchdogPolicy already manages disabled.plist on every boot; clear any stale UF_IMMUTABLE lock instead of re-locking.
        if (st0.st_flags & UF_IMMUTABLE) chflags(path.fileSystemRepresentation, st0.st_flags & ~UF_IMMUTABLE);
        report(@"enablejob %@: not disabled (%lu entries, flags 0x%x)", label, (unsigned long)m.count, st0.st_flags);
        return;
    }
    [m removeObjectForKey:label];
    if (st0.st_flags & UF_IMMUTABLE) chflags(path.fileSystemRepresentation, st0.st_flags & ~UF_IMMUTABLE);
    NSData *out = [NSPropertyListSerialization dataWithPropertyList:m format:NSPropertyListXMLFormat_v1_0 options:0 error:nil];
    NSString *tmp = [path stringByAppendingString:@".x910"];
    if (!out || ![out writeToFile:tmp atomically:NO]) { report(@"enablejob %@: write failed", label); return; }
    chown(tmp.fileSystemRepresentation, 0, 0); chmod(tmp.fileSystemRepresentation, 0644);
    if (rename(tmp.fileSystemRepresentation, path.fileSystemRepresentation)) { report(@"enablejob %@: rename errno %d", label, errno); return; }
    const int fl = chflags(path.fileSystemRepresentation, UF_IMMUTABLE) ? errno : 0;   // gest27: launchd may not write its old state back
    report(@"enablejob %@: removed from %@ (%lu entries left; locked %d; effective at the next boot)", label, path, (unsigned long)m.count, fl);
}
// gest30 (Apple services baseline, 2026-11-10): read-only probes of the native auth / keychain / FairPlay stack. Nothing here prints a
// secret: keychain probes store a fixed public test value, MobileGestalt identifiers are reported by length only.
#import <Security/Security.h>
static void disableLaunchdJob(NSString *label) {
    NSString *path = @"/private/var/db/com.apple.xpc.launchd/disabled.plist";
    NSData *d = [NSData dataWithContentsOfFile:path];
    NSMutableDictionary *m = d ? [NSPropertyListSerialization propertyListWithData:d options:NSPropertyListMutableContainers format:NULL error:nil] : nil;
    if (![m isKindOfClass:[NSMutableDictionary class]]) { report(@"disablejob %@: %@ unreadable", label, path); return; }
    if ([m[label] boolValue]) { report(@"disablejob %@: already disabled", label); return; }
    m[label] = @YES;
    struct stat st0 = {0}; stat(path.fileSystemRepresentation, &st0);
    if (st0.st_flags & UF_IMMUTABLE) chflags(path.fileSystemRepresentation, st0.st_flags & ~UF_IMMUTABLE);
    NSData *out = [NSPropertyListSerialization dataWithPropertyList:m format:NSPropertyListXMLFormat_v1_0 options:0 error:nil];
    NSString *tmp = [path stringByAppendingString:@".x910"];
    if (!out || ![out writeToFile:tmp atomically:NO]) { report(@"disablejob %@: write failed", label); return; }
    chown(tmp.fileSystemRepresentation, 0, 0); chmod(tmp.fileSystemRepresentation, 0644);
    if (rename(tmp.fileSystemRepresentation, path.fileSystemRepresentation)) { report(@"disablejob %@: rename errno %d", label, errno); return; }
    const int fl = chflags(path.fileSystemRepresentation, UF_IMMUTABLE) ? errno : 0;
    report(@"disablejob %@: added (%lu entries; locked %d; effective at the next boot)", label, (unsigned long)m.count, fl);
}
static void listJobs(NSString *sub) {
    NSData *d = [NSData dataWithContentsOfFile:@"/private/var/db/com.apple.xpc.launchd/disabled.plist"];
    NSDictionary *m = d ? [NSPropertyListSerialization propertyListWithData:d options:0 format:NULL error:nil] : nil;
    NSMutableArray *hit = [NSMutableArray array];
    for (NSString *k in [m.allKeys sortedArrayUsingSelector:@selector(compare:)])
        if (!sub.length || [k rangeOfString:sub options:NSCaseInsensitiveSearch].location != NSNotFound) [hit addObject:[NSString stringWithFormat:@"%@=%@", k, m[k]]];
    report(@"jobs %@: %lu entries, %lu match: %@", sub, (unsigned long)m.count, (unsigned long)hit.count, [hit componentsJoinedByString:@" "]);
}
static void ioClass(NSString *name) {
    io_iterator_t it = 0;
    kern_return_t kr = IOServiceGetMatchingServices(kIOMainPortDefault, IOServiceMatching(name.UTF8String), &it);
    if (kr) { report(@"ioclass %@: kr 0x%x", name, kr); return; }
    NSMutableArray *found = [NSMutableArray array]; io_service_t s;
    while ((s = IOIteratorNext(it))) {
        io_name_t cls = {0}; IOObjectGetClass(s, cls);
        CFTypeRef uc = IORegistryEntryCreateCFProperty(s, CFSTR("IOUserClientClass"), kCFAllocatorDefault, 0);
        CFTypeRef busy = IORegistryEntryCreateCFProperty(s, CFSTR("IOMatchedPersonality"), kCFAllocatorDefault, 0);
        uint32_t state = 0; IOServiceGetBusyState(s, &state);
        [found addObject:[NSString stringWithFormat:@"%s(uc=%@ busy=%u pers=%d)", cls, uc ? (__bridge id)uc : @"-", state, busy != NULL]];
        if (uc) CFRelease(uc); if (busy) CFRelease(busy);
        IOObjectRelease(s);
    }
    IOObjectRelease(it);
    report(@"ioclass %@: %lu %@", name, (unsigned long)found.count, [found componentsJoinedByString:@" "]);
}
static void ioOpen(NSString *name, uint32_t type) {
    io_service_t s = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching(name.UTF8String));
    if (!s) { report(@"ioopen %@: no service", name); return; }
    io_connect_t c = 0; kern_return_t kr = IOServiceOpen(s, mach_task_self(), type, &c);
    report(@"ioopen %@ type %u: kr 0x%x", name, type, kr);
    if (!kr) IOServiceClose(c);
    IOObjectRelease(s);
}
// One-shot lookup of original launchd MachServices; no XPC messages or DRM
// requests are sent. May cause launchd demand activation as a side effect.
// Fixed allowlist rejects user-supplied service names.
static void machLookup(NSString *name) {
    static NSArray<NSString *> *allowed = nil;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        allowed = @[
            @"com.apple.fairplayd",
            @"com.apple.fairplayd.versioned",
            @"com.apple.fairplayd.xpc",
            @"com.apple.fairplaydeviceidentityd",
            @"com.apple.unfreed",
            @"com.apple.xpc.amsengagementd",
            @"com.apple.AppSSO.service-xpc",
            @"com.apple.cfnetwork.AuthBrokerAgent",
            @"com.apple.jetpackassetd.xpc",
            @"com.apple.storekit.configuration.xpc"
        ];
    });
    if (![allowed containsObject:name]) {
        report(@"machlookup: disallowed service");
        return;
    }
    mach_port_t bootstrap = MACH_PORT_NULL;
    kern_return_t kr = task_get_bootstrap_port(mach_task_self(), &bootstrap);
    if (kr != KERN_SUCCESS || !MACH_PORT_VALID(bootstrap)) {
        report(@"machlookup %@: bootstrap-port kr 0x%x", name, kr);
        return;
    }
    mach_port_t endpoint = MACH_PORT_NULL;
    // iPhoneOS SDK does not ship <servers/bootstrap.h>; resolve the
    // public bootstrap runtime symbol without adding private SDK headers.
    typedef kern_return_t (*BootstrapLookupFn)(mach_port_t, const char *, mach_port_t *);
    BootstrapLookupFn lookup = (BootstrapLookupFn)dlsym(RTLD_DEFAULT, "bootstrap_look_up");
    if (!lookup) {
        report(@"machlookup %@: bootstrap symbol unavailable", name);
        mach_port_deallocate(mach_task_self(), bootstrap);
        return;
    }
    kr = lookup(bootstrap, name.UTF8String, &endpoint);
    const int found = (kr == KERN_SUCCESS && MACH_PORT_VALID(endpoint));
    report(@"machlookup %@: kr 0x%x present=%d", name, kr, found);
    if (MACH_PORT_VALID(endpoint))
        mach_port_deallocate(mach_task_self(), endpoint);
    mach_port_deallocate(mach_task_self(), bootstrap);
}

// kctest write|read: one generic password per accessibility class with a fixed public value ("x910-kctest-<class>"), so a later boot can
// check that the items persisted and still decrypt (software wrap key from the ADT identity, AppleKeyStoreState 5454637).
static void kcTest(NSString *mode) {
    NSDictionary *classes = @{@"ak": (__bridge id)kSecAttrAccessibleAfterFirstUnlock, @"aku": (__bridge id)kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly,
                              @"ck": (__bridge id)kSecAttrAccessibleWhenUnlocked, @"cku": (__bridge id)kSecAttrAccessibleWhenUnlockedThisDeviceOnly,
                              @"akpu": (__bridge id)kSecAttrAccessibleWhenPasscodeSetThisDeviceOnly};
    NSMutableArray *res = [NSMutableArray array];
    for (NSString *k in [classes.allKeys sortedArrayUsingSelector:@selector(compare:)]) {
        NSData *val = [[NSString stringWithFormat:@"x910-kctest-%@", k] dataUsingEncoding:NSUTF8StringEncoding];
        NSDictionary *q = @{(__bridge id)kSecClass: (__bridge id)kSecClassGenericPassword, (__bridge id)kSecAttrService: @"org.unixnu.x910.kctest",
                            (__bridge id)kSecAttrAccount: k, (__bridge id)kSecAttrAccessGroup: @"org.unixnu.x910.helper"};
        OSStatus del = 0, add = 0;
        if ([mode isEqualToString:@"write"]) {
            del = SecItemDelete((__bridge CFDictionaryRef)q);
            NSMutableDictionary *a = [q mutableCopy]; a[(__bridge id)kSecValueData] = val; a[(__bridge id)kSecAttrAccessible] = classes[k];
            add = SecItemAdd((__bridge CFDictionaryRef)a, NULL);
        }
        NSMutableDictionary *r = [q mutableCopy]; r[(__bridge id)kSecReturnData] = @YES; r[(__bridge id)kSecMatchLimit] = (__bridge id)kSecMatchLimitOne;
        CFTypeRef out = NULL; OSStatus get = SecItemCopyMatching((__bridge CFDictionaryRef)r, &out);
        BOOL same = out && [(__bridge NSData *)out isEqualToData:val];
        if (out) CFRelease(out);
        [res addObject:[NSString stringWithFormat:@"%@:del %d add %d get %d %@", k, (int)del, (int)add, (int)get, same ? @"match" : @"-"]];
    }
    report(@"kctest %@: %@", mode, [res componentsJoinedByString:@" | "]);
}
static void mgProbe(NSArray<NSString *> *keys) {
    void *h = dlopen("/usr/lib/libMobileGestalt.dylib", RTLD_NOW);
    CFTypeRef (*copy)(CFStringRef, CFDictionaryRef) = h ? (CFTypeRef (*)(CFStringRef, CFDictionaryRef))dlsym(h, "MGCopyAnswer") : NULL;
    if (!copy) { report(@"mg: no MGCopyAnswer"); return; }
    NSSet *idKeys = [NSSet setWithArray:@[@"UniqueDeviceID", @"SerialNumber", @"MLBSerialNumber", @"UniqueChipID", @"DieId", @"WifiAddress", @"BluetoothAddress", @"EthernetMacAddress", @"InverseDeviceID"]];
    NSMutableArray *res = [NSMutableArray array];
    for (NSString *k in keys) {
        CFTypeRef v = copy((__bridge CFStringRef)k, NULL);
        id o = (__bridge id)v; NSString *s;
        if (!o) s = @"nil";
        else if ([idKeys containsObject:k]) s = [NSString stringWithFormat:@"<%@ len %lu>", [o class], (unsigned long)([o respondsToSelector:@selector(length)] ? [o length] : 0)];
        else s = [[o description] stringByReplacingOccurrencesOfString:@"\n" withString:@" "];
        if (s.length > 160) s = [s substringToIndex:160];
        [res addObject:[NSString stringWithFormat:@"%@=%@", k, s]];
        if (v) CFRelease(v);
    }
    report(@"mg %@", [res componentsJoinedByString:@" | "]);
}
// https URL: an anonymous GET (no cookies, no credentials, no device headers) to check DNS, TLS trust (trustd) and reachability.
static void httpsProbe(NSString *url) {
    NSURLSessionConfiguration *cfg = [NSURLSessionConfiguration ephemeralSessionConfiguration];
    cfg.timeoutIntervalForRequest = 20; cfg.HTTPShouldSetCookies = NO; cfg.URLCache = nil;
    NSURLSession *s = [NSURLSession sessionWithConfiguration:cfg];
    dispatch_semaphore_t done = dispatch_semaphore_create(0);
    __block NSString *line = @"timeout";
    [[s dataTaskWithURL:[NSURL URLWithString:url] completionHandler:^(NSData *d, NSURLResponse *r, NSError *e) {
        NSHTTPURLResponse *h = (NSHTTPURLResponse *)r;
        if (e) line = [NSString stringWithFormat:@"error %@ %ld %@", e.domain, (long)e.code, e.localizedDescription];
        else {
            line = [NSString stringWithFormat:@"HTTP %ld, %lu bytes, type %@, storefront %@", (long)h.statusCode, (unsigned long)d.length,
                    h.allHeaderFields[@"Content-Type"] ?: @"-", h.allHeaderFields[@"x-set-apple-store-front"] ?: @"-"];
            if (h.statusCode == 200 && [url isEqualToString:@"https://bag.itunes.apple.com/bag.xml"] &&
                [h.URL.absoluteString isEqualToString:url]) {
                NSDictionary *bag = catalogPublicBagDictionary(d);
                NSString *header = [h valueForHTTPHeaderField:@"x-set-apple-store-front"];
                line = [line stringByAppendingFormat:@" public_bag_urls=%lu %@",
                        (unsigned long)catalogLoadPublicBag(bag), catalogPublicRegion(bag, header)];
            }
        }
        dispatch_semaphore_signal(done);
    }] resume];
    dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, 30 * NSEC_PER_SEC));
    [s invalidateAndCancel];
    report(@"https %@: %@", url, line);
}
#include "public_network_probe.h"
// bgdl1 (2026-11-11): bgdl URL [seconds] [default]: a download task in a background NSURLSession (nsurlsessiond does the transfer), as apps
// that download large files do; with `default`, the same in an in-process session. Reports the delegate's calls.
@interface X910BgDl : NSObject <NSURLSessionDownloadDelegate>
@property dispatch_semaphore_t done; @property int64_t last; @property int calls;
@end
@implementation X910BgDl
- (void)URLSession:(NSURLSession *)s downloadTask:(NSURLSessionDownloadTask *)t didWriteData:(int64_t)b totalBytesWritten:(int64_t)w totalBytesExpectedToWrite:(int64_t)e {
    self.calls++; if (self.calls <= 3 || w - self.last >= (4 << 20)) { self.last = w; report(@"bgdl progress %lld of %lld (call %d)", w, e, self.calls); }
}
- (void)URLSession:(NSURLSession *)s downloadTask:(NSURLSessionDownloadTask *)t didFinishDownloadingToURL:(NSURL *)u {
    NSDictionary *a = [[NSFileManager defaultManager] attributesOfItemAtPath:u.path error:nil];
    report(@"bgdl finished file %@ size %@ status %ld", u.path, a[NSFileSize], (long)[(NSHTTPURLResponse *)t.response statusCode]);
}
- (void)URLSession:(NSURLSession *)s task:(NSURLSessionTask *)t didCompleteWithError:(NSError *)e {
    report(@"bgdl complete error %@ %ld %@ (received %lld, calls %d)", e.domain ?: @"none", (long)e.code, e.localizedDescription ?: @"", t.countOfBytesReceived, self.calls);
    dispatch_semaphore_signal(self.done);
}
- (void)URLSession:(NSURLSession *)s didBecomeInvalidWithError:(NSError *)e { report(@"bgdl session invalid %@ %ld %@", e.domain, (long)e.code, e.localizedDescription); dispatch_semaphore_signal(self.done); }
@end
static void bgDownload(NSString *url, int seconds, bool inProcess) {
    X910BgDl *d = [X910BgDl new]; d.done = dispatch_semaphore_create(0);
    NSString *ident = [NSString stringWithFormat:@"org.unixnu.x910.helper.bgdl.%d.%u", getpid(), arc4random()];
    NSURLSessionConfiguration *cfg = inProcess ? [NSURLSessionConfiguration defaultSessionConfiguration]
                                               : [NSURLSessionConfiguration backgroundSessionConfigurationWithIdentifier:ident];
    cfg.URLCache = nil;
    NSURLSession *s = [NSURLSession sessionWithConfiguration:cfg delegate:d delegateQueue:nil];
    NSURLSessionDownloadTask *t = [s downloadTaskWithURL:[NSURL URLWithString:url]];
    report(@"bgdl start %@ %@ task %@", inProcess ? @"default" : ident, url, t);
    [t resume];
    for (int i = 0; i < seconds; i += 5) {
        if (!dispatch_semaphore_wait(d.done, dispatch_time(DISPATCH_TIME_NOW, 5 * NSEC_PER_SEC))) { [s finishTasksAndInvalidate]; return; }
        report(@"bgdl at %d s: state %ld received %lld expected %lld calls %d error %@", i + 5, (long)t.state, t.countOfBytesReceived, t.countOfBytesExpectedToReceive, d.calls, t.error);
    }
    report(@"bgdl timed out"); [s invalidateAndCancel];
}
// ipadn9: logstore SECONDS NAMES [MAX] [TEXT]: the last SECONDS of the unified log for the processes named (comma list, exact names), through
// OSLogStore (the public API; entitlement com.apple.logging.local-store). TEXT keeps only messages containing it.
static void logStore(int seconds, NSString *names, int most, NSString *needle) {
    dlopen("/System/Library/Frameworks/OSLog.framework/OSLog", RTLD_NOW);
    Class cls = NSClassFromString(@"OSLogStore");
    NSError *e = nil;
    id store = ((id (*)(id, SEL, NSError **))objc_msgSend)(cls, NSSelectorFromString(@"localStoreAndReturnError:"), &e);
    if (!store) { report(@"logstore: no store (%@ %ld %@)", e.domain, (long)e.code, e.localizedDescription); return; }
    id pos = ((id (*)(id, SEL, NSTimeInterval))objc_msgSend)(store, NSSelectorFromString(@"positionWithTimeIntervalSinceEnd:"), -(NSTimeInterval)seconds);
    NSPredicate *p = [NSPredicate predicateWithFormat:@"process IN %@", [names componentsSeparatedByString:@","]];
    id en = ((id (*)(id, SEL, NSUInteger, id, id, NSError **))objc_msgSend)(store, NSSelectorFromString(@"entriesEnumeratorWithOptions:position:predicate:error:"), 0, pos, p, &e);
    if (!en) { report(@"logstore: no enumerator (%@ %ld %@)", e.domain, (long)e.code, e.localizedDescription); return; }
    int n = 0, all = 0; NSDateFormatter *f = [NSDateFormatter new]; f.dateFormat = @"HH:mm:ss.SSS";
    for (id entry in (id<NSFastEnumeration>)en) {
        all++;
        NSString *m = [entry respondsToSelector:@selector(composedMessage)] ? [entry performSelector:@selector(composedMessage)] : nil;
        if (!m.length || (needle && ![m localizedCaseInsensitiveContainsString:needle])) continue;
        if (n >= most) continue;
        n++;
        NSString *proc = [entry respondsToSelector:@selector(process)] ? [entry performSelector:@selector(process)] : @"-";
        NSString *cat = [entry respondsToSelector:@selector(category)] ? [entry performSelector:@selector(category)] : @"-";
        if (m.length > 420) m = [m substringToIndex:420];
        report(@"L %@ %@ [%@] %@", [f stringFromDate:[entry performSelector:@selector(date)]], proc, cat, [m stringByReplacingOccurrencesOfString:@"\n" withString:@" | "]);
    }
    report(@"logstore %d s %@: %d entries, %d lines", seconds, names, all, n);
}
// gest31: objcls FRAMEWORK SUBSTR lists the classes (and their instance methods) of a loaded framework; anisette [provision] asks akd for
// anisette data the way AuthKit clients do (AKAnisetteProvisioningController). Only lengths and error codes are reported, never values.
#import <objc/runtime.h>
static void objcClasses(NSString *fw, NSString *sub) {
    NSString *path = [NSString stringWithFormat:@"/System/Library/PrivateFrameworks/%@.framework/%@", fw, fw];
    if (!dlopen(path.UTF8String, RTLD_NOW)) path = [NSString stringWithFormat:@"/System/Library/Frameworks/%@.framework/%@", fw, fw];
    dlopen(path.UTF8String, RTLD_NOW);
    unsigned n = 0; const char **names = objc_copyClassNamesForImage(path.UTF8String, &n);
    NSMutableString *out = [NSMutableString string];
    for (unsigned i = 0; i < n; i++) {
        if (![@(names[i]) localizedCaseInsensitiveContainsString:sub]) continue;
        [out appendFormat:@"[%s:", names[i]];
        unsigned m = 0; Method *ms = class_copyMethodList(objc_getClass(names[i]), &m);
        for (unsigned k = 0; k < m; k++) [out appendFormat:@" %s", sel_getName(method_getName(ms[k]))];
        free(ms); [out appendString:@"] "];
    }
    free(names);
    report(@"objcls %@ %@ (%u classes): %@", fw, sub, n, out.length > 3400 ? [out substringToIndex:3400] : out);
}
#include "amsbag_probe.h"
static NSArray<NSString *> *storefrontStates(void) {
    return @[@"available_es", @"available", @"absent", @"framework_unavailable", @"getter_unavailable", @"objc_exception"];
}

static NSString *legacyStorefrontStatus(void) {
    @try {
        dlopen("/System/Library/PrivateFrameworks/StoreServices.framework/StoreServices", RTLD_LAZY);
        Class deviceClass = NSClassFromString(@"SSDevice");
        SEL currentDevice = NSSelectorFromString(@"currentDevice");
        SEL identifier = NSSelectorFromString(@"storeFrontIdentifier");
        if (!amsProbeObjectMethod(deviceClass, currentDevice, 2)) return @"framework_unavailable";
        id device = ((id (*)(id, SEL))objc_msgSend)(deviceClass, currentDevice);
        if (!amsProbeObjectMethod(device, identifier, 2)) return @"getter_unavailable";
        id storefront = ((id (*)(id, SEL))objc_msgSend)(device, identifier);
        return [storefront isKindOfClass:NSString.class] && [storefront length] > 0 ? @"available" : @"absent";
    } @catch (NSException *exception) {
        return @"objc_exception";
    }
}

static NSArray<NSString *> *storeProductStates(void) {
    return @[@"metadata_loaded", @"framework_unavailable", @"method_unavailable", @"failed_without_error",
             @"error_storekit", @"error_appstored", @"error_media_services", @"error_network",
             @"error_cocoa", @"error_other", @"objc_exception", @"callback_timeout"];
}

// Reserve child exit codes 32–63 for a StoreKit error value in 0–31.
static const unsigned storeProductErrorBase = 32;
static const unsigned storeProductErrorCount = 32;

// Fetch the public Apple Books listing through StoreKit without presenting
// a view controller or starting a purchase. Run UIKit in an isolated child.
static NSString *storeProductStatus(NSInteger *storeKitCode) {
    @try {
        void *framework = dlopen("/System/Library/Frameworks/StoreKit.framework/StoreKit", RTLD_NOW);
        Class viewClass = NSClassFromString(@"SKStoreProductViewController");
        NSString *__unsafe_unretained *itemKey = framework ?
            (NSString *__unsafe_unretained *)dlsym(framework, "SKStoreProductParameterITunesItemIdentifier") : NULL;
        if (!viewClass || !itemKey || !*itemKey) return @"framework_unavailable";
        __attribute__((objc_precise_lifetime)) id controller = [viewClass new];
        SEL load = NSSelectorFromString(@"loadProductWithParameters:completionBlock:");
        if (![controller respondsToSelector:load]) return @"method_unavailable";

        __block NSString *result;
        __block NSInteger resultCode = NSNotFound;
        void (^completion)(BOOL, NSError *) = ^(BOOL loaded, NSError *error) {
            dispatch_async(dispatch_get_main_queue(), ^{
                if (loaded) result = @"metadata_loaded";
                else if (!error) result = @"failed_without_error";
                else {
                    NSError *underlying = error.userInfo[NSUnderlyingErrorKey];
                    NSError *reported = [underlying isKindOfClass:NSError.class] ? underlying : error;
                    NSString *domain = reported.domain;
                    NSDictionary<NSString *, NSString *> *labels = @{
                        @"SKErrorDomain": @"error_storekit",
                        @"ASDErrorDomain": @"error_appstored",
                        @"ASDServerErrorDomain": @"error_appstored",
                        @"AMSErrorDomain": @"error_media_services",
                        NSURLErrorDomain: @"error_network",
                        NSCocoaErrorDomain: @"error_cocoa"
                    };
                    result = labels[domain] ?: @"error_other";
                    if ([domain isEqualToString:@"SKErrorDomain"]) resultCode = reported.code;
                }
            });
        };
        ((void (*)(id, SEL, NSDictionary *, void (^)(BOOL, NSError *)))objc_msgSend)(
            controller, load, @{*itemKey: @364709193}, completion);
        NSTimeInterval deadline = NSProcessInfo.processInfo.systemUptime + 12;
        while (!result && NSProcessInfo.processInfo.systemUptime < deadline) {
            if (CFRunLoopRunInMode(kCFRunLoopDefaultMode, 0.1, true) == kCFRunLoopRunFinished) usleep(20000);
        }
        *storeKitCode = resultCode;
        return result ?: @"callback_timeout";
    } @catch (NSException *exception) {
        return @"objc_exception";
    }
}

static void storefrontUIDProbe(NSString *kind) {
    const bool legacy = [kind isEqualToString:@"legacy"];
    const bool product = [kind isEqualToString:@"product"];
    const bool initialize = [kind isEqualToString:@"initializer"];
    NSString *label = initialize ? @"ams_init_uid" : product ? @"store_product" : legacy ? @"storefront_legacy" : @"storefront_uid";
    char executable[PATH_MAX];
    uint32_t size = sizeof executable;
    if (_NSGetExecutablePath(executable, &size) != 0 || getuid() != 0 || geteuid() != 0) {
        report(@"%@ unavailable", label);
        return;
    }
    NSArray<NSString *> *states = initialize ? amsInitializerStates() : product ? storeProductStates() : storefrontStates();
    for (NSString *context in @[@"root", @"mobile"]) {
        const bool mobile = [context isEqualToString:@"mobile"];
        char *arguments[] = { executable, mobile ? "--storefront-mobile" : "--storefront-root",
            initialize ? "initializer" : product ? "product" : legacy ? "legacy" : NULL, NULL };
        pid_t child;
        int rc = posix_spawn(&child, executable, NULL, NULL, arguments, environ);
        int status = 0;
        if (rc) {
            report(@"%@ context=%@ state=spawn_failed", label, context);
            continue;
        }
        pid_t waited;
        do {
            waited = waitpid(child, &status, 0);
        } while (waited == -1 && errno == EINTR);
        NSString *state = @"child_failed";
        if (waited == child && WIFEXITED(status)) {
            unsigned result = WEXITSTATUS(status);
            if (product && result >= storeProductErrorBase && result < storeProductErrorBase + storeProductErrorCount) {
                report(@"%@ context=%@ state=error_storekit code=%u", label, context, result - storeProductErrorBase);
                continue;
            }
            if (result < states.count) state = states[result];
            else if (result == 12) state = @"uid_unavailable";
        } else if (waited == child && WIFSIGNALED(status) && WTERMSIG(status) == SIGALRM) {
            state = @"timeout";
        }
        report(@"%@ context=%@ state=%@", label, context, state);
    }
}
#include "app_crash_probe.h"

static void anisetteProbe(BOOL provision) {
    dlopen("/System/Library/PrivateFrameworks/AuthKit.framework/AuthKit", RTLD_NOW);
    Class C = NSClassFromString(@"AKAnisetteProvisioningController");
    if (!C) { report(@"anisette: no AKAnisetteProvisioningController"); return; }
    id c = [[C alloc] init];
    SEL sel = provision ? NSSelectorFromString(@"provisionWithCompletion:") : NSSelectorFromString(@"anisetteDataWithCompletion:");
    if (![c respondsToSelector:sel]) { report(@"anisette: %@ does not respond to %@", C, NSStringFromSelector(sel)); return; }
    dispatch_semaphore_t done = dispatch_semaphore_create(0);
    __block NSString *line = @"timeout 60 s";
    void (^cb)(id, NSError *) = ^(id data, NSError *e) {
        if (provision) line = [NSString stringWithFormat:@"provision ok=%@ error %@ %ld %@", data, e.domain ?: @"-", (long)e.code, e.localizedDescription ?: @""];
        else {
            NSUInteger mid = 0, otp = 0; id rinfo = nil;
            @try { mid = [[data valueForKey:@"machineID"] length]; otp = [[data valueForKey:@"oneTimePassword"] length]; rinfo = [data valueForKey:@"routingInfo"]; } @catch (id x) {}
            line = [NSString stringWithFormat:@"data %@ (MID len %lu, OTP len %lu, routing %@) error %@ %ld %@", data ? NSStringFromClass([data class]) : @"nil",
                    (unsigned long)mid, (unsigned long)otp, rinfo ? @"set" : @"-", e.domain ?: @"-", (long)e.code, e.localizedDescription ?: @""];
        }
        dispatch_semaphore_signal(done);
    };
    if (provision) ((void (*)(id, SEL, void (^)(BOOL, NSError *)))objc_msgSend)(c, sel, ^(BOOL ok, NSError *e) { cb(@(ok), e); });
    else ((void (*)(id, SEL, id))objc_msgSend)(c, sel, cb);
    dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, 60 * NSEC_PER_SEC));
    report(@"anisette %@: %@", provision ? @"provision" : @"fetch", line);
}
static int cmAccelChild(unsigned seconds) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    dlopen("/System/Library/Frameworks/CoreMotion.framework/CoreMotion", RTLD_NOW);
    Class MM = NSClassFromString(@"CMMotionManager");
    if (!MM) { printf("cmaccel: no CMMotionManager\n"); return 2; }
    id mm = [[MM alloc] init];
    BOOL avail = ((BOOL (*)(id, SEL))objc_msgSend)(mm, sel_registerName("isAccelerometerAvailable"));
    printf("cmaccel available %d\n", avail);
    ((void (*)(id, SEL, double))objc_msgSend)(mm, sel_registerName("setAccelerometerUpdateInterval:"), 0.1);
    ((void (*)(id, SEL))objc_msgSend)(mm, sel_registerName("startAccelerometerUpdates"));
    for (unsigned i = 0; i < seconds * 2; i++) {
        usleep(500000);
        id data = ((id (*)(id, SEL))objc_msgSend)(mm, sel_registerName("accelerometerData"));
        if (data && i % 2 == 1) {
            typedef struct { double x, y, z; } X910Accel;
            X910Accel a = ((X910Accel (*)(id, SEL))objc_msgSend)(data, sel_registerName("acceleration"));
            printf("cmaccel t=%.1f x %.3f y %.3f z %.3f\n", (i + 1) / 2.0, a.x, a.y, a.z);
        } else if (!data && i % 4 == 3) printf("cmaccel t=%.1f no data\n", (i + 1) / 2.0);
    }
    ((void (*)(id, SEL))objc_msgSend)(mm, sel_registerName("stopAccelerometerUpdates"));
    return 0;
}
// gest25: lsdir DIR SUBSTR lists the files of DIR (one level) whose name contains SUBSTR, newest first: "name size mtime" (at most 20).
static void lsDir(NSString *dir, NSString *sub) {
    NSFileManager *fm = [NSFileManager defaultManager];
    NSMutableArray *rows = [NSMutableArray array];
    for (NSString *n in [fm contentsOfDirectoryAtPath:dir error:nil]) {
        if (sub.length && [n rangeOfString:sub].location == NSNotFound) continue;
        NSDictionary *a = [fm attributesOfItemAtPath:[dir stringByAppendingPathComponent:n] error:nil];
        [rows addObject:@{@"n": n, @"s": a[NSFileSize] ?: @0, @"t": a[NSFileModificationDate] ?: [NSDate distantPast]}];
    }
    [rows sortUsingComparator:^NSComparisonResult(NSDictionary *x, NSDictionary *y) { return [y[@"t"] compare:x[@"t"]]; }];
    NSMutableString *out = [NSMutableString stringWithFormat:@"lsdir %@ %@: %lu", dir, sub, (unsigned long)rows.count];
    for (NSUInteger i = 0; i < rows.count && i < 20; i++) [out appendFormat:@" | %@ %@ %.0f", rows[i][@"n"], rows[i][@"s"], [rows[i][@"t"] timeIntervalSince1970]];
    report(@"%@", out);
}

// iris2 (2026-11-11): "irisdec PATH [MAX] [DUMP]" = one H.264 stream through the kernel's video decoder (IOService X910VideoDecoder,
// package/X910Iris.cpp). PATH is an X9AU file (rounds/video/make_x9au.py: "X9AU", codec, width, height, then per access unit
// u32 bytes, u64 timestamp, Annex B bytes). Every access unit is queued, pictures are taken as they come (their buffer goes straight
// back), then a drain. Picture DUMP (0-based, -1 none) is written as visible NV12 to Library/Logs/iris-frame.nv12. Runs as a child.
struct X910IrisFrame { uint32_t status, index, generation, offset, dataSize, width, height, stride, scanlines, cropLeft, cropTop, picture, flags, regionBytes, failure, reserved; uint64_t pts; };
// iris3: a diary that survives a freeze: every step appended to Library/Logs/irisdec.log and synced at once, with the driver's
// counters (selector 6: [4] access units queued, [5] pictures, [6] settings changes, [7]/[8] errors, [9] window bytes, [10] failures).
static void irisNote(io_connect_t c, const char *format, ...) __attribute__((format(printf, 2, 3)));
static void irisNote(io_connect_t c, const char *format, ...) {
    static int fd = -1;
    if (fd < 0) fd = open("/private/var/mobile/Library/Logs/irisdec.log", O_WRONLY | O_CREAT | O_APPEND, 0644);
    char line[320]; va_list args; va_start(args, format);
    int n = snprintf(line, sizeof line, "%.3f ", CFAbsoluteTimeGetCurrent());
    n += vsnprintf(line + n, sizeof line - (size_t)n, format, args);
    va_end(args);
    uint32_t st[16] = {0}; size_t bytes = sizeof st;
    if (c && !IOConnectCallStructMethod(c, 6, NULL, 0, st, &bytes))
        n += snprintf(line + n, sizeof line - (size_t)n, " | q %u pic %u chg %u err %u/%x win %uK fail %u irq %u", st[4], st[5], st[6], st[7], st[8], st[9] >> 10, st[10], st[1]);
    if (n > (int)sizeof line - 2) n = sizeof line - 2;
    line[n++] = '\n';
    if (fd >= 0) { (void)write(fd, line, (size_t)n); fsync(fd); }
}
// vid1: "irismon SECONDS" = a thread that appends the decode service's counters to the diary whenever they change (100 ms steps,
// synced), so a freeze during Safari playback shows how far the VideoToolbox plug-in's session got.
static void irisMonitor(int seconds) {
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        io_service_t service = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("X910VideoDecoder"));
        io_connect_t c = 0;
        if (!service || IOServiceOpen(service, mach_task_self(), 0, &c)) { irisNote(0, "MON no service"); return; }
        irisNote(c, "MON start %d s", seconds);
        uint32_t last[16] = {0};
        for (int i = 0; i < seconds * 10; i++) {
            uint32_t st[16] = {0}; size_t bytes = sizeof st;
            if (!IOConnectCallStructMethod(c, 6, NULL, 0, st, &bytes) && (st[2] != last[2] || st[3] != last[3] || st[4] != last[4] || st[5] / 30 != last[5] / 30 || st[6] != last[6] || st[7] != last[7] || st[10] != last[10])) {
                irisNote(0, "MON opened %u closed %u q %u pic %u chg %u err %u/%x win %uK fail %u drop %u", st[2], st[3], st[4], st[5], st[6], st[7], st[8], st[9] >> 10, st[10], st[11]);
                memcpy(last, st, sizeof last);
            }
            usleep(100000);
        }
        irisNote(c, "MON end");
        IOServiceClose(c);
    });
}
static int irisDecChild(const char *path, int maxUnits, int dump, int pauseMs, uint32_t property, uint32_t value, uint32_t port) {
    @autoreleasepool {
        NSData *file = [NSData dataWithContentsOfFile:@(path) options:NSDataReadingMappedAlways error:nil];
        const uint8_t *b = file.bytes;
        if (file.length < 16 || memcmp(b, "X9AU", 4)) { printf("irisdec: %s is not an X9AU file (%lu bytes)\n", path, (unsigned long)file.length); return 1; }
        uint32_t head[3]; memcpy(head, b + 4, 12);
        io_service_t service = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("X910VideoDecoder"));
        io_connect_t c = 0;
        kern_return_t kr = service ? IOServiceOpen(service, mach_task_self(), 0, &c) : KERN_FAILURE;
        if (kr) { printf("irisdec: service %u open %x\n", service, kr); return 1; }
        uint64_t open[3] = {head[0], head[1], head[2]};
        irisNote(c, "START %s max %d dump %d pause %d", path, maxUnits, dump, pauseMs);
        uint64_t open6[6] = {head[0], head[1], head[2], property, value, port};
        kr = property ? IOConnectCallScalarMethod(c, 0, open6, 6, NULL, NULL) : IOConnectCallScalarMethod(c, 0, open, 3, NULL, NULL);
        irisNote(c, "open -> %x (property %x = %u port %u)", kr, property, value, port);
        if (kr) { printf("irisdec: session open %x (codec %u %ux%u)\n", kr, head[0], head[1], head[2]); IOServiceClose(c); return 1; }
        __block mach_vm_address_t map = 0; __block mach_vm_size_t mapBytes = 0; __block uint32_t mapGeneration = 0;
        __block unsigned pictures = 0, outOfOrder = 0, corrupt = 0; unsigned units = 0, busy = 0; __block uint64_t lastPts = 0;
        uint64_t sumStore[3] = {0, 0, 0}, *sums = sumStore;
        __block struct X910IrisFrame first = {0}; __block double firstAt = 0; double start = CFAbsoluteTimeGetCurrent(); int status = 1; kern_return_t failed = 0;
        // Takes every picture that is ready (waiting up to `wait` ms for the first); returns the last status seen.
        int (^take)(uint32_t) = ^int(uint32_t wait) {
            for (;;) {
                struct X910IrisFrame f; size_t size = sizeof f; uint64_t w = wait;
                kern_return_t r = IOConnectCallMethod(c, 2, &w, 1, NULL, 0, NULL, NULL, &f, &size);
                if (r) { printf("irisdec: dequeue %x\n", r); return 3; }
                if (f.status) { if (f.status != 1) irisNote(c, "dequeue status %u failure %x", f.status, f.failure); return (int)f.status; }
                if (pictures < 3) irisNote(c, "picture %u: index %u gen %u offset %u size %u %ux%u stride %u/%u type %x", pictures, f.index, f.generation, f.offset, f.dataSize, f.width, f.height, f.stride, f.scanlines, f.picture);
                if (!map || mapGeneration != f.generation) {
                    if (map) IOConnectUnmapMemory64(c, 0, mach_task_self(), map);
                    map = 0; mapBytes = 0;
                    r = IOConnectMapMemory64(c, 0, mach_task_self(), &map, &mapBytes, kIOMapAnywhere | kIOMapReadOnly);
                    irisNote(c, "map -> %x at %llx bytes %llu", r, (unsigned long long)map, (unsigned long long)mapBytes);
                    if (r) { printf("irisdec: map %x\n", r); return 3; }
                    mapGeneration = f.generation;
                }
                const uint8_t *y = (const uint8_t *)map + f.offset, *uv = y + (size_t)f.stride * f.scanlines;
                if (!pictures) { first = f; firstAt = CFAbsoluteTimeGetCurrent() - start; }
                if (pictures < 3) irisNote(c, "reading picture %u (first luma %u)", pictures, y[0]);
                if (pictures < 3) for (uint32_t row = 0; row < f.height; row += 8) for (uint32_t x = 0; x < f.width; x += 8) sums[pictures] += y[(size_t)row * f.stride + x];
                if ((int)pictures == dump) {
                    NSMutableData *out = [NSMutableData dataWithCapacity:(NSUInteger)f.width * f.height * 3 / 2];
                    for (uint32_t row = 0; row < f.height; row++) [out appendBytes:y + (size_t)(row + f.cropTop) * f.stride + f.cropLeft length:f.width];
                    for (uint32_t row = 0; row < f.height / 2; row++) [out appendBytes:uv + (size_t)(row + f.cropTop / 2) * f.stride + (f.cropLeft & ~1u) length:f.width];
                    [out writeToFile:@"/private/var/mobile/Library/Logs/iris-frame.nv12" atomically:YES];
                }
                if (pictures && f.pts < lastPts) outOfOrder++;
                if (f.picture & 0x80000000u) corrupt++;
                lastPts = f.pts; pictures++;
                uint64_t back[2] = {f.index, f.generation};
                IOConnectCallScalarMethod(c, 3, back, 2, NULL, NULL);
                wait = 0;
            }
        };
        // MAX < 0: the session is only opened and closed.
        for (size_t at = 16; maxUnits >= 0 && at + 12 <= file.length && (maxUnits == 0 || (int)units < maxUnits);) {
            uint32_t bytes; uint64_t pts; memcpy(&bytes, b + at, 4); memcpy(&pts, b + at + 4, 8);
            if (!bytes || at + 12 + bytes > file.length) break;
            uint64_t in[2] = {pts, 0};
            for (int tries = 0;; tries++) {
                kr = IOConnectCallMethod(c, 1, in, 2, b + at + 12, bytes, NULL, NULL, NULL, NULL);
                if (kr != kIOReturnBusy || tries == 5) break;
                busy++; status = take(100);
            }
            if (units < 6 || kr) irisNote(c, "unit %u (%u bytes) -> %x", units, bytes, kr);
            if (kr) { failed = kr; break; }
            units++; at += 12 + bytes;
            if (pauseMs > 0 && units <= 8) { usleep((useconds_t)pauseMs * 1000); irisNote(c, "after unit %u", units - 1); }
            // PAUSE < 0: a drain after the first -PAUSE units, its end awaited, then the rest: does decoding go on correctly after one?
            if (pauseMs < 0 && (int)units == -pauseMs) {
                IOConnectCallScalarMethod(c, 4, NULL, 0, NULL, NULL);
                for (int i = 0; i < 40 && status != 2 && status != 3; i++) status = take(50);
                irisNote(c, "mid drain after %u units: %u pictures, status %d", units, pictures, status);
                status = 1;
            }
            status = take(0);
            if (status == 3) break;
        }
        double fed = CFAbsoluteTimeGetCurrent() - start;
        irisNote(c, "fed %u units, %u pictures, status %d", units, pictures, status);
        if (status != 3 && !failed && maxUnits >= 0) {
            kr = IOConnectCallScalarMethod(c, 4, NULL, 0, NULL, NULL);
            irisNote(c, "drain -> %x", kr);
            for (int i = 0; i < 40 && status != 2 && status != 3; i++) status = take(100);
        }
        double total = CFAbsoluteTimeGetCurrent() - start;
        uint32_t stats[16] = {0}; size_t statBytes = sizeof stats;
        IOConnectCallStructMethod(c, 6, NULL, 0, stats, &statBytes);
        printf("irisdec: prop %x: %u units in %.0f ms, %u pictures in %.0f ms = %.1f fps (first after %.0f ms), %ux%u in %ux%u crop %u,%u, out of order %u, corrupt %u, busy %u, "
               "end status %d decode error %x, luma sums %llu %llu %llu | irq %u opened %u closed %u queued %u delivered %u changes %u errors %u (%x) window %u KiB failures %u\n",
               property, units, fed * 1000, pictures, total * 1000, total > 0 ? pictures / total : 0, firstAt * 1000, first.width, first.height, first.stride, first.scanlines,
               first.cropLeft, first.cropTop, outOfOrder, corrupt, busy, status, failed, sums[0], sums[1], sums[2], stats[1], stats[2], stats[3], stats[4], stats[5],
               stats[6], stats[7], stats[8], stats[9] >> 10, stats[10]);
        irisNote(c, "closing: %u pictures, status %d", pictures, status);
        IOConnectCallScalarMethod(c, 5, NULL, 0, NULL, NULL);
        irisNote(c, "closed");
        IOServiceClose(c);
    }
    return 0;
}

// vid2: "vtdec PATH [MAX] [DUMP]" = the X9AU stream through VideoToolbox, as Safari's GPU process does it: a VTDecompressionSession
// (remote, in videocodecd, since this process has no in-process entitlement), asynchronous with temporal processing, bi-planar 4:2:0
// IOSurface output. Reports which decoder served it (hardware or not), pictures, speed, errors and luma sums of the pictures with
// the three lowest timestamps; picture DUMP (by arrival) goes to Library/Logs/vt-frame.nv12.
#import <VideoToolbox/VideoToolbox.h>
#import <CoreMedia/CoreMedia.h>
static int vtDecChild(const char *path, int maxUnits, int dump) {
    @autoreleasepool {
        NSData *file = [NSData dataWithContentsOfFile:@(path) options:NSDataReadingMappedAlways error:nil];
        const uint8_t *b = file.bytes;
        if (file.length < 16 || memcmp(b, "X9AU", 4)) { printf("vtdec: %s is not an X9AU file\n", path); return 1; }
        // Units as (type, pointer, length) lists; the parameter sets of the first unit make the format description.
        const uint8_t *sps = NULL, *pps = NULL; size_t spsBytes = 0, ppsBytes = 0;
        CMVideoFormatDescriptionRef format = NULL; VTDecompressionSessionRef session = NULL;
        __block unsigned pictures = 0, errors = 0, dropped = 0; __block OSStatus lastError = 0; __block double firstAt = 0;
        uint64_t sumStore[3] = {0, 0, 0}, *sums = sumStore; int64_t lowStore[3] = {INT64_MAX, INT64_MAX, INT64_MAX}, *lows = lowStore;
        __block size_t outW = 0, outH = 0; __block OSType outType = 0;
        NSLock *lock = [NSLock new];
        double start = CFAbsoluteTimeGetCurrent(); unsigned units = 0; OSStatus decodeError = 0;
        NSMutableData *avcc = [NSMutableData data];
        for (size_t at = 16; at + 12 <= file.length && (maxUnits <= 0 || (int)units < maxUnits);) {
            uint32_t bytes; uint64_t pts; memcpy(&bytes, b + at, 4); memcpy(&pts, b + at + 4, 8);
            if (!bytes || at + 12 + bytes > file.length) break;
            const uint8_t *u = b + at + 12; at += 12 + bytes;
            avcc.length = 0;
            for (size_t i = 0; i + 3 < bytes;) {   // start codes -> 4-byte lengths, without delimiters and parameter sets
                size_t sc = (u[i] == 0 && u[i + 1] == 0 && u[i + 2] == 1) ? 3 : (i + 4 < bytes && u[i] == 0 && u[i + 1] == 0 && u[i + 2] == 0 && u[i + 3] == 1) ? 4 : 0;
                if (!sc) { i++; continue; }
                size_t from = i + sc, to = from;
                while (to + 3 < bytes && !(u[to] == 0 && u[to + 1] == 0 && (u[to + 2] == 1 || (u[to + 2] == 0 && u[to + 3] == 1)))) to++;
                if (to + 3 >= bytes) to = bytes;
                int type = u[from] & 0x1f;
                if (type == 7 && !sps) { sps = u + from; spsBytes = to - from; }
                else if (type == 8 && !pps) { pps = u + from; ppsBytes = to - from; }
                else if (type != 7 && type != 8 && type != 9) { uint32_t n = htonl((uint32_t)(to - from)); [avcc appendBytes:&n length:4]; [avcc appendBytes:u + from length:to - from]; }
                i = to;
            }
            if (!session) {
                if (!sps || !pps) { printf("vtdec: no parameter sets in the first unit\n"); return 1; }
                const uint8_t *sets[2] = {sps, pps}; size_t sizes[2] = {spsBytes, ppsBytes};
                OSStatus st = CMVideoFormatDescriptionCreateFromH264ParameterSets(NULL, 2, sets, sizes, 4, &format);
                NSDictionary *dest = @{(id)kCVPixelBufferPixelFormatTypeKey: @(kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange), (id)kCVPixelBufferIOSurfacePropertiesKey: @{}};
                if (!st) st = VTDecompressionSessionCreate(NULL, format, NULL, (__bridge CFDictionaryRef)dest, NULL, &session);
                if (st || !session) { printf("vtdec: session %d\n", (int)st); return 1; }
            }
            if (!avcc.length) continue;
            CMBlockBufferRef block = NULL; CMSampleBufferRef sample = NULL;
            CMBlockBufferCreateWithMemoryBlock(NULL, NULL, avcc.length, NULL, NULL, 0, avcc.length, kCMBlockBufferAssureMemoryNowFlag, &block);
            CMBlockBufferReplaceDataBytes(avcc.bytes, block, 0, avcc.length);
            CMSampleTimingInfo timing = {CMTimeMake(1, 60), CMTimeMake((int64_t)(pts / 1000), 1000000), kCMTimeInvalid}; size_t size = avcc.length;
            CMSampleBufferCreateReady(NULL, block, format, 1, 1, &timing, 1, &size, &sample);
            VTDecodeInfoFlags info = 0;
            OSStatus st = VTDecompressionSessionDecodeFrameWithOutputHandler(session, sample, kVTDecodeFrame_EnableAsynchronousDecompression | kVTDecodeFrame_EnableTemporalProcessing, &info,
                ^(OSStatus status, VTDecodeInfoFlags flags, CVImageBufferRef image, CMTime time, CMTime duration) {
                    [lock lock];
                    if (status) { errors++; lastError = status; }
                    else if (!image) dropped++;
                    else {
                        if (!pictures) { firstAt = CFAbsoluteTimeGetCurrent() - start; outW = CVPixelBufferGetWidth(image); outH = CVPixelBufferGetHeight(image); outType = CVPixelBufferGetPixelFormatType(image); }
                        int64_t t = time.value; int slot = -1;
                        for (int k = 0; k < 3; k++) if (t < lows[k]) { slot = k; break; }
                        const BOOL want = slot >= 0 || (int)pictures == dump;
                        if (want && !CVPixelBufferLockBaseAddress(image, kCVPixelBufferLock_ReadOnly)) {
                            const uint8_t *y = CVPixelBufferGetBaseAddressOfPlane(image, 0); size_t row = CVPixelBufferGetBytesPerRowOfPlane(image, 0), h = CVPixelBufferGetHeight(image), w = CVPixelBufferGetWidth(image);
                            if (slot >= 0) {
                                uint64_t sum = 0; for (size_t r = 0; r < h; r += 8) for (size_t x = 0; x < w; x += 8) sum += y[r * row + x];
                                for (int k = 2; k > slot; k--) { lows[k] = lows[k - 1]; sums[k] = sums[k - 1]; }
                                lows[slot] = t; sums[slot] = sum;
                            }
                            if ((int)pictures == dump) {
                                NSMutableData *out = [NSMutableData data]; const uint8_t *uv = CVPixelBufferGetBaseAddressOfPlane(image, 1); size_t rowUV = CVPixelBufferGetBytesPerRowOfPlane(image, 1);
                                for (size_t r = 0; r < h; r++) [out appendBytes:y + r * row length:w];
                                for (size_t r = 0; r < h / 2; r++) [out appendBytes:uv + r * rowUV length:w];
                                [out writeToFile:@"/private/var/mobile/Library/Logs/vt-frame.nv12" atomically:YES];
                            }
                            CVPixelBufferUnlockBaseAddress(image, kCVPixelBufferLock_ReadOnly);
                        }
                        pictures++;
                    }
                    [lock unlock];
                });
            CFRelease(sample); CFRelease(block);
            if (st) { decodeError = st; break; }
            units++;
        }
        double fed = CFAbsoluteTimeGetCurrent() - start;
        OSStatus waited = session ? VTDecompressionSessionWaitForAsynchronousFrames(session) : -1;
        double total = CFAbsoluteTimeGetCurrent() - start;
        CFBooleanRef hw = NULL; if (session) VTSessionCopyProperty(session, kVTDecompressionPropertyKey_UsingHardwareAcceleratedVideoDecoder, NULL, &hw);
        printf("vtdec: hardware %d, %u units in %.0f ms, %u pictures in %.0f ms = %.1f fps (first after %.0f ms), %zux%zu type %c%c%c%c, errors %u (last %d), dropped %u, "
               "decode error %d wait %d, luma sums %llu %llu %llu\n", hw == kCFBooleanTrue, units, fed * 1000, pictures, total * 1000, total > 0 ? pictures / total : 0, firstAt * 1000,
               outW, outH, (char)(outType >> 24), (char)(outType >> 16), (char)(outType >> 8), (char)outType, errors, (int)lastError, dropped, (int)decodeError, (int)waited,
               sums[0], sums[1], sums[2]);
        if (session) { VTDecompressionSessionInvalidate(session); CFRelease(session); }
    }
    return 0;
}
static void spawnReport(NSString *tag, NSArray<NSString *> *args) {
    char me[PATH_MAX]; uint32_t n = sizeof me;
    if (_NSGetExecutablePath(me, &n)) { report(@"%@: no path", tag); return; }
    int fds[2]; pipe(fds);
    posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa);
    posix_spawn_file_actions_adddup2(&fa, fds[1], 1);
    posix_spawn_file_actions_adddup2(&fa, fds[1], 2);
    char **argv = calloc(args.count + 2, sizeof(char *)); argv[0] = me;
    for (NSUInteger i = 0; i < args.count; i++) argv[i + 1] = (char *)args[i].UTF8String;
    pid_t pid = 0; int rc = posix_spawn(&pid, me, &fa, NULL, argv, environ);
    close(fds[1]);
    NSMutableData *buf = [NSMutableData data]; char chunk[512]; ssize_t got;
    while ((got = read(fds[0], chunk, sizeof chunk)) > 0 && buf.length < 262144) [buf appendBytes:chunk length:(NSUInteger)got];
    close(fds[0]);
    int st = 0; if (!rc) waitpid(pid, &st, 0);
    NSString *how = WIFSIGNALED(st) ? [NSString stringWithFormat:@"signal %d", WTERMSIG(st)] : [NSString stringWithFormat:@"exit %d", WEXITSTATUS(st)];
    [buf writeToFile:[NSString stringWithFormat:@"/private/var/mobile/Library/Logs/x910-%@-%d.txt", tag, pid] atomically:NO];
    if (buf.length > 4096) [buf setLength:4096];
    NSString *text = [[NSString alloc] initWithData:buf encoding:NSUTF8StringEncoding] ?: @"";
    report(@"%@ pid %d rc %d %@ | %@", tag, pid, rc, how, [text stringByReplacingOccurrencesOfString:@"\n" withString:@" / "]);
    posix_spawn_file_actions_destroy(&fa); free(argv);
}

// gest20 (switcher): snapctx SECONDS shows a solid red 600x400 layer (and a green IOSurface-backed one beside it) in a remote CAContext of
// the helper at a high level, then runs snaptest while they are on screen: if the snapshot holds the red box, other processes' contexts
// are captured and only their IOSurface contents go missing (the green one tells which); if not, the render server leaves out every
// context but its own.
static void snapCtx(unsigned seconds) {
    void *qc = dlopen("/System/Library/Frameworks/QuartzCore.framework/QuartzCore", RTLD_NOW);
    Class C = NSClassFromString(@"CAContext");
    if (!qc || !C) { report(@"snapctx: no CAContext"); return; }
    NSMutableDictionary *opts = [NSMutableDictionary dictionary];
    CFStringRef *kHit = dlsym(qc, "kCAContextIgnoresHitTest"), *kName = dlsym(qc, "kCAContextDisplayName");
    CFStringRef *kDisp = dlsym(qc, "kCAContextDisplayable");   // gest21: without it the context never reached the screen (rot5)
    if (kHit) opts[(__bridge NSString *)*kHit] = @YES;
    if (kDisp) opts[(__bridge NSString *)*kDisp] = @YES;
    Class D = NSClassFromString(@"CADisplay");
    id main = D ? ((id (*)(id, SEL))objc_msgSend)(D, sel_registerName("mainDisplay")) : nil;
    NSString *dname = main ? ((id (*)(id, SEL))objc_msgSend)(main, sel_registerName("name")) : nil;
    if (kName && dname) opts[(__bridge NSString *)*kName] = dname;
    id ctx = ((id (*)(Class, SEL, id))objc_msgSend)(C, sel_registerName("remoteContextWithOptions:"), opts);
    if (!ctx) { report(@"snapctx: no context (%@)", opts); return; }
    CGColorSpaceRef cs = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CGFloat red[4] = {1, 0, 0, 1};
    [CATransaction begin];
    CALayer *root = [CALayer layer]; root.frame = CGRectMake(0, 0, 2960, 1848);
    CALayer *box = [CALayer layer]; box.frame = CGRectMake(200, 200, 600, 400);
    CGColorRef c = CGColorCreate(cs, red); box.backgroundColor = c; CGColorRelease(c);
    [root addSublayer:box];
    // the green one carries IOSurface contents, as other processes' layers do
    NSDictionary *props = @{(id)kIOSurfaceWidth: @600, (id)kIOSurfaceHeight: @400, (id)kIOSurfaceBytesPerElement: @4, (id)kIOSurfacePixelFormat: @((uint32_t)'BGRA')};
    IOSurfaceRef sf = IOSurfaceCreate((__bridge CFDictionaryRef)props);
    if (sf) {
        IOSurfaceLock(sf, 0, NULL);
        uint32_t *px = IOSurfaceGetBaseAddress(sf); size_t row = IOSurfaceGetBytesPerRow(sf) / 4;
        for (size_t y = 0; y < 400; y++) for (size_t x = 0; x < 600; x++) px[y * row + x] = 0xff00ff00;
        IOSurfaceUnlock(sf, 0, NULL);
        CALayer *img = [CALayer layer]; img.frame = CGRectMake(900, 200, 600, 400); img.contents = (__bridge id)sf;
        [root addSublayer:img];
    }
    ((void (*)(id, SEL, id))objc_msgSend)(ctx, sel_registerName("setLayer:"), root);
    ((void (*)(id, SEL, float))objc_msgSend)(ctx, sel_registerName("setLevel:"), 1e7f);
    [CATransaction commit]; [CATransaction flush];
    unsigned cid = ((unsigned (*)(id, SEL))objc_msgSend)(ctx, sel_registerName("contextId"));
    report(@"snapctx context %u on %@ (iosurface %p), snaptest follows", cid, dname, sf);
    sleep(2);
    spawnReport(@"snaptest", @[@"--snaptest", @"all"]);
    if (seconds > 2) sleep(seconds - 2);
    [CATransaction begin]; ((void (*)(id, SEL, id))objc_msgSend)(ctx, sel_registerName("setLayer:"), nil); [CATransaction commit]; [CATransaction flush];
    ((void (*)(id, SEL))objc_msgSend)(ctx, sel_registerName("invalidate"));
    if (sf) CFRelease(sf);
    CGColorSpaceRelease(cs);
    report(@"snapctx done");
}

// diag1: opens a Metal device from a given build of the plugin and Turnip, in a child (the system's own plugin stays the known-good one): the
// plugin's native_bridge_metal_open with NMB_LOG_STDERR=1, then a queue and an empty command buffer. Finds which build breaks the device.
#import <Metal/Metal.h>
static int devChild(const char *exe, const char *turnip) {
    setenv("NMB_LOG_STDERR", "1", 1);
    setvbuf(stdout, NULL, _IONBF, 0);
    void *h = dlopen(exe, RTLD_NOW | RTLD_LOCAL);
    if (!h) { printf("dlopen %s: %s\n", exe, dlerror()); return 2; }
    id (*openDevice)(const char *, const char *, uint64_t, void (*)(const char *, const char *)) =
        (id (*)(const char *, const char *, uint64_t, void (*)(const char *, const char *)))dlsym(h, "native_bridge_metal_open");
    const char *(*lastError)(void) = (const char *(*)(void))dlsym(h, "nmb_last_error");
    if (!openDevice) { printf("no native_bridge_metal_open\n"); return 3; }
    uint64_t registryID = 0;
    io_service_t service = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("IOAccelerator"));
    if (service) { IORegistryEntryGetRegistryEntryID(service, &registryID); IOObjectRelease(service); }
    char cache[256]; snprintf(cache, sizeof cache, "/private/var/tmp/x910-devtest-%d", getpid()); mkdir(cache, 0700);
    int result = 1;
    @autoreleasepool {
        uint64_t t0 = mach_absolute_time();
        id<MTLDevice> device = openDevice(turnip, cache, registryID, NULL);
        mach_timebase_info_data_t tb; mach_timebase_info(&tb);
        printf("open %s + %s -> %s in %llu ms; name %s; last error %s\n", exe, turnip, device ? "DEVICE" : "nil",
               (unsigned long long)((mach_absolute_time() - t0) * tb.numer / tb.denom / 1000000), device ? device.name.UTF8String : "-",
               lastError ? lastError() : "?");
        if (device) {
            id<MTLCommandQueue> queue = [device newCommandQueue];
            id<MTLCommandBuffer> cb = [queue commandBuffer];
            [cb commit]; [cb waitUntilCompleted];
            printf("queue %s; empty command buffer status %ld error %s; GL: descriptor queue %s, framebuffer bits %lu\n", queue ? "ok" : "nil",
                   (long)cb.status, cb.error ? cb.error.description.UTF8String : "-",
                   [device respondsToSelector:@selector(newCommandQueueWithDescriptor:)] ? "yes" : "no",
                   [device respondsToSelector:@selector(maxFramebufferStorageBits)] ? ((unsigned long (*)(id, SEL))objc_msgSend)(device, @selector(maxFramebufferStorageBits)) : 0ul);
            result = 0;
        }
    }
    return result;
}

// diag3: Metal's own path to the plugin, step by step, in a child with NMB_LOG_STDERR=1: the system default device and the device list,
// then the bundle by hand (load, principal class, the publish file beside it, the image path dladdr gives the plugin) and its
// initWithAcceleratorPort: on the IOAcceleratorES service.
@protocol X910AccelInit
- (id)initWithAcceleratorPort:(unsigned)port;
@end
static int mtlDevChild(const char *bundlePath) {
    setenv("NMB_LOG_STDERR", "1", 1);
    setvbuf(stdout, NULL, _IONBF, 0);
    @autoreleasepool {
        id<MTLDevice> d = MTLCreateSystemDefaultDevice();
        printf("MTLCreateSystemDefaultDevice -> %s (%s)\n", d ? "DEVICE" : "nil", d ? d.name.UTF8String : "-");
        NSArray *all = MTLCopyAllDevices();
        printf("MTLCopyAllDevices -> %lu\n", (unsigned long)all.count);
        NSString *path = @(bundlePath);
        NSBundle *b = [NSBundle bundleWithPath:path];
        NSError *err = nil;
        BOOL loaded = [b loadAndReturnError:&err];
        printf("bundle %s: %s load %d error %s principal %s\n", bundlePath, b ? "found" : "nil", loaded, err ? err.description.UTF8String : "-",
               NSStringFromClass(b.principalClass).UTF8String ?: "-");
        NSString *publish = [[path stringByDeletingLastPathComponent] stringByAppendingPathComponent:@"NativeAdrenoMetal.publish"];
        printf("publish %s access %d\n", publish.UTF8String, access(publish.fileSystemRepresentation, R_OK));
        void *sym = dlsym(RTLD_DEFAULT, "native_bridge_metal_open");
        Dl_info info = {};
        if (sym && dladdr(sym, &info)) printf("plugin image %s\n", info.dli_fname);
        else printf("plugin image: native_bridge_metal_open not found\n");
        io_service_t service = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("IOAcceleratorES"));
        printf("IOAcceleratorES service %u\n", service);
        Class cls = b.principalClass;
        if (cls && service) {
            id dev = [(id<X910AccelInit>)[cls alloc] initWithAcceleratorPort:service];
            printf("initWithAcceleratorPort -> %s\n", dev ? [NSStringFromClass([dev class]) UTF8String] : "nil");
        }
    }
    return 0;
}

// prof1: a CPU sampler for the render server (where does backboardd's frame time go?). In a child: task_for_pid, the image list
// (dyld_all_image_infos: shared cache base and every image's load address and path), then every 1/HZ s the PC and LR of each thread
// that is running, with its thread ID; thread names once. Lines: "cache BASE", "img ADDR PATH", "name TID NAME", "s TICK TID PC LR".
// Symbolized on the Mac (rounds/prof/symbolize.py).
#include <mach/mach.h>
#include <mach-o/dyld_images.h>
extern kern_return_t task_read_for_pid(mach_port_t target_tport, int pid, mach_port_t *t);
static pid_t pidByName(const char *want) {
    int mib[3] = {CTL_KERN, KERN_PROC, KERN_PROC_ALL};
    size_t len = 0;
    if (sysctl(mib, 3, NULL, &len, NULL, 0)) return 0;
    len += 32 * sizeof(struct kinfo_proc);
    struct kinfo_proc *procs = malloc(len);
    pid_t found = 0;
    if (procs && !sysctl(mib, 3, procs, &len, NULL, 0))
        for (size_t i = 0; i < len / sizeof(struct kinfo_proc); ++i)
            if (!strncmp(procs[i].kp_proc.p_comm, want, MAXCOMLEN)) { found = procs[i].kp_proc.p_pid; break; }
    free(procs);
    return found;
}
static void storeCodeSigningStatus(void) {
    // CS_OPS_STATUS only. Do not fetch signing material or modify process flags.
    int (*status)(pid_t, unsigned int, void *, size_t) = dlsym(RTLD_DEFAULT, "csops");
    if (!status) { report(@"store_cs status_api_unavailable"); return; }
    for (NSString *name in @[@"AppStore", @"jetpackassetd", @"storekitd", @"appstored", @"amsaccountsd", @"fairplayd.A2", @"SpringBoard"]) {
        pid_t pid = pidByName(name.UTF8String);
        uint32_t flags = 0;
        if (!pid) report(@"store_cs process=%@ absent", name);
        else if (status(pid, 0, &flags, sizeof flags)) report(@"store_cs process=%@ errno=%d", name, errno);
        else report(@"store_cs process=%@ valid=%d platform=%d signed=%d", name,
                    !!(flags & UINT32_C(0x00000001)), !!(flags & UINT32_C(0x04000000)), !!(flags & UINT32_C(0x20000000)));
    }
}
static bool readRemote(mach_port_t task, uint64_t at, void *out, size_t size) {
    vm_size_t got = 0;
    return vm_read_overwrite(task, (vm_address_t)at, size, (vm_address_t)out, &got) == KERN_SUCCESS && got == size;
}
static int sampleChild(const char *name, int seconds, int hz, const char *outPath) {
    setvbuf(stdout, NULL, _IONBF, 0);
    pid_t pid = pidByName(name);
    if (!pid) { printf("sample: no %s\n", name); return 2; }
    // A platform process's control port is refused (prof1: task_for_pid(backboardd) 5); its read port is enough to read threads and memory.
    mach_port_t task = MACH_PORT_NULL;
    kern_return_t kr = task_read_for_pid(mach_task_self(), pid, &task);
    if (kr != KERN_SUCCESS) {
        kern_return_t kr2 = task_for_pid(mach_task_self(), pid, &task);
        if (kr2 != KERN_SUCCESS) { printf("sample: task_read_for_pid(%d) %d, task_for_pid %d\n", pid, kr, kr2); return 3; }
    }
    FILE *f = fopen(outPath, "w");
    if (!f) { printf("sample: cannot write %s\n", outPath); return 4; }
    struct task_dyld_info di; mach_msg_type_number_t count = TASK_DYLD_INFO_COUNT;
    unsigned images = 0;
    if (task_info(task, TASK_DYLD_INFO, (task_info_t)&di, &count) == KERN_SUCCESS) {
        struct dyld_all_image_infos all;
        if (readRemote(task, di.all_image_info_addr, &all, sizeof all)) {
            fprintf(f, "cache %llx\n", (unsigned long long)all.sharedCacheBaseAddress);
            for (uint32_t i = 0; i < all.infoArrayCount && i < 4096; ++i) {
                struct dyld_image_info info;
                if (!readRemote(task, (uint64_t)all.infoArray + i * sizeof info, &info, sizeof info)) break;
                char path[512] = {};
                for (size_t k = 0; k < sizeof path - 1; k += 64) {
                    if (!readRemote(task, (uint64_t)info.imageFilePath + k, path + k, 64)) break;
                    if (memchr(path + k, 0, 64)) break;
                }
                fprintf(f, "img %llx %s\n", (unsigned long long)info.imageLoadAddress, path); images++;
            }
        }
    }
    const int ticks = seconds * hz;
    unsigned long samples = 0;
    NSMutableSet *named = [NSMutableSet set];
    for (int t = 0; t < ticks; ++t) {
        thread_act_array_t threads; mach_msg_type_number_t n = 0;
        if (task_threads(task, &threads, &n) != KERN_SUCCESS) break;
        for (mach_msg_type_number_t i = 0; i < n; ++i) {
            thread_identifier_info_data_t ident; mach_msg_type_number_t ic = THREAD_IDENTIFIER_INFO_COUNT;
            uint64_t tid = thread_info(threads[i], THREAD_IDENTIFIER_INFO, (thread_info_t)&ident, &ic) == KERN_SUCCESS ? ident.thread_id : 0;
            thread_extended_info_data_t ext; mach_msg_type_number_t ec = THREAD_EXTENDED_INFO_COUNT;
            if (thread_info(threads[i], THREAD_EXTENDED_INFO, (thread_info_t)&ext, &ec) == KERN_SUCCESS) {
                if (![named containsObject:@(tid)]) { [named addObject:@(tid)]; fprintf(f, "name %llu %s\n", (unsigned long long)tid, ext.pth_name); }
                if (ext.pth_run_state != TH_STATE_RUNNING) { mach_port_deallocate(mach_task_self(), threads[i]); continue; }
            }
            arm_thread_state64_t st; mach_msg_type_number_t sc = ARM_THREAD_STATE64_COUNT;
            if (thread_get_state(threads[i], ARM_THREAD_STATE64, (thread_state_t)&st, &sc) == KERN_SUCCESS) {
                fprintf(f, "s %d %llu %llx %llx\n", t, (unsigned long long)tid, (unsigned long long)arm_thread_state64_get_pc(st),
                        (unsigned long long)arm_thread_state64_get_lr(st));
                samples++;
            }
            mach_port_deallocate(mach_task_self(), threads[i]);
        }
        vm_deallocate(mach_task_self(), (vm_address_t)threads, n * sizeof(thread_act_t));
        usleep(1000000 / hz);
    }
    fclose(f);
    printf("sample %s pid %d: %u images, %lu samples over %d ticks -> %s\n", name, pid, images, samples, ticks, outPath);
    return 0;
}

// prof2: the task ports of a platform process are refused even to root with the entitlements (glp2: task_read_for_pid -1,
// task_for_pid 5), so backboardd is sampled with stackshots (root + com.apple.private.stackshot): every 1/HZ s one kcdata stackshot of
// that pid, its first with the image load info. Records: "SSHT", tick (u32), mach time (u64), size (u32), then the kcdata bytes.
typedef struct stackshot_config stackshot_config_t;
extern stackshot_config_t *stackshot_config_create(void);
extern int stackshot_config_set_pid(stackshot_config_t *, int);
extern int stackshot_config_set_flags(stackshot_config_t *, uint64_t);
extern int stackshot_capture_with_config(stackshot_config_t *);
extern void *stackshot_config_get_stackshot_buffer(stackshot_config_t *);
extern uint32_t stackshot_config_get_stackshot_size(stackshot_config_t *);
extern int stackshot_config_dealloc_buffer(stackshot_config_t *);
extern int stackshot_config_dealloc(stackshot_config_t *);
static int sshotChild(const char *name, int seconds, int hz, const char *outPath) {
    setvbuf(stdout, NULL, _IONBF, 0);
    pid_t pid = !strcmp(name,"@parent") ? getppid() : pidByName(name);
    if (!pid) { printf("sshot: no %s\n", name); return 2; }
    FILE *f = fopen(outPath, "wb");
    if (!f) { printf("sshot: cannot write %s\n", outPath); return 4; }
    const uint64_t kcdata = 0x10000, loadinfo = 0x02, noIO = 0x800000;
    // Wait ownership is metadata only; never capture memory or message bodies.
    const uint64_t waitinfo = (!strcmp(name,"locationd") || !strcmp(name,"AppStore") || !strcmp(name,"Music")) ? 0x1000000 : 0;
    unsigned shots = 0, failed = 0; int lastErr = 0; uint64_t bytes = 0, spent = 0;
    mach_timebase_info_data_t tb; mach_timebase_info(&tb);
    for (int t = 0; t < seconds * hz; ++t) {
        stackshot_config_t *c = stackshot_config_create();
        if (!c) break;
        stackshot_config_set_pid(c, pid);
        stackshot_config_set_flags(c, kcdata | noIO | waitinfo | (shots == 0 ? loadinfo : 0));
        const uint64_t t0 = mach_absolute_time();
        int err = stackshot_capture_with_config(c);
        const uint64_t now = mach_absolute_time(); spent += now - t0;
        if (err) { failed++; lastErr = err; }
        else {
            uint32_t size = stackshot_config_get_stackshot_size(c);
            const void *buf = stackshot_config_get_stackshot_buffer(c);
            uint32_t tick = (uint32_t)t;
            fwrite("SSHT", 1, 4, f); fwrite(&tick, 4, 1, f); fwrite(&now, 8, 1, f); fwrite(&size, 4, 1, f); fwrite(buf, 1, size, f);
            shots++; bytes += size;
        }
        stackshot_config_dealloc(c);
        usleep(1000000 / hz);
    }
    fclose(f);
    printf("sshot %s pid %d: %u shots (%llu bytes, %llu us each), %u failed (last %d) -> %s\n", name, pid, shots, (unsigned long long)bytes,
           shots ? (unsigned long long)(spent * tb.numer / tb.denom / 1000 / (shots + failed)) : 0ULL, failed, lastErr, outPath);
    return shots ? 0 : 5;
}

@protocol X910EAGL
- (instancetype)initWithAPI:(NSUInteger)api;
@end
// gl1: OpenGL ES on this port (Geometry Dash's cocos2d-x died at launch on std::string(glGetString(GL_VENDOR)) = NULL, gd2; Core
// Image's GL context is nil, ico2). In a spawned child: EAGLContext for ES3 and ES2, make it current, the GL strings and glGetError.
// gl7: Geometry Dash logged "Failed to make complete framebuffer object 0x8CDD" (GL_FRAMEBUFFER_UNSUPPORTED). The framebuffers cocos2d
// makes, one at a time, with glCheckFramebufferStatus for each: a colour renderbuffer, with packed depth-stencil, with depth 16, a colour
// texture, and a colour renderbuffer from a CAEAGLLayer drawable (renderbufferStorage:fromDrawable:).
#define GLES_SILENCE_DEPRECATION 1
#import <QuartzCore/QuartzCore.h>
#import <OpenGLES/EAGLDrawable.h>
static void fboChecks(void *h, id ctx) {
    void (*genF)(int, unsigned *) = (void (*)(int, unsigned *))dlsym(h, "glGenFramebuffers");
    void (*bindF)(unsigned, unsigned) = (void (*)(unsigned, unsigned))dlsym(h, "glBindFramebuffer");
    void (*genR)(int, unsigned *) = (void (*)(int, unsigned *))dlsym(h, "glGenRenderbuffers");
    void (*bindR)(unsigned, unsigned) = (void (*)(unsigned, unsigned))dlsym(h, "glBindRenderbuffer");
    void (*storR)(unsigned, unsigned, int, int) = (void (*)(unsigned, unsigned, int, int))dlsym(h, "glRenderbufferStorage");
    void (*attR)(unsigned, unsigned, unsigned, unsigned) = (void (*)(unsigned, unsigned, unsigned, unsigned))dlsym(h, "glFramebufferRenderbuffer");
    unsigned (*status)(unsigned) = (unsigned (*)(unsigned))dlsym(h, "glCheckFramebufferStatus");
    void (*genT)(int, unsigned *) = (void (*)(int, unsigned *))dlsym(h, "glGenTextures");
    void (*bindT)(unsigned, unsigned) = (void (*)(unsigned, unsigned))dlsym(h, "glBindTexture");
    void (*texImg)(unsigned, int, int, int, int, int, unsigned, unsigned, const void *) =
        (void (*)(unsigned, int, int, int, int, int, unsigned, unsigned, const void *))dlsym(h, "glTexImage2D");
    void (*attT)(unsigned, unsigned, unsigned, unsigned, int) = (void (*)(unsigned, unsigned, unsigned, unsigned, int))dlsym(h, "glFramebufferTexture2D");
    unsigned (*err)(void) = (unsigned (*)(void))dlsym(h, "glGetError");
    if (!genF || !bindF || !genR || !bindR || !storR || !attR || !status || !genT || !bindT || !texImg || !attT || !err) { printf("fbo: missing GL entry points\n"); return; }
    enum { FB = 0x8D40, RB = 0x8D41, COLOR0 = 0x8CE0, DEPTH = 0x8D00, STENCIL = 0x8D20, RGBA8 = 0x8058, D24S8 = 0x88F0, D16 = 0x81A5, T2D = 0x0DE1 };
    const char *names[4] = {"rgba8", "rgba8+d24s8", "rgba8+d16", "tex-rgba"};
    const unsigned depths[4] = {0, D24S8, D16, 0};
    for (int i = 0; i < 4; ++i) {
        unsigned fb = 0, rb = 0, db = 0, tex = 0;
        genF(1, &fb); bindF(FB, fb);
        if (i == 3) { genT(1, &tex); bindT(T2D, tex); texImg(T2D, 0, 0x1908, 256, 256, 0, 0x1908, 0x1401, NULL); attT(FB, COLOR0, T2D, tex, 0); }
        else { genR(1, &rb); bindR(RB, rb); storR(RB, RGBA8, 256, 256); attR(FB, COLOR0, RB, rb); }
        if (depths[i]) {
            genR(1, &db); bindR(RB, db); storR(RB, depths[i], 256, 256); attR(FB, DEPTH, RB, db);
            if (depths[i] == D24S8) attR(FB, STENCIL, RB, db);
        }
        printf("fbo %s: status 0x%x error 0x%x\n", names[i], status(FB), err());
    }
    // A drawable, as an app's CAEAGLLayer gives one.
    CAEAGLLayer *layer = [CAEAGLLayer layer];
    layer.bounds = CGRectMake(0, 0, 320, 240);
    layer.drawableProperties = @{kEAGLDrawablePropertyRetainedBacking: @NO, kEAGLDrawablePropertyColorFormat: kEAGLColorFormatRGBA8};
    unsigned fb = 0, rb = 0;
    genF(1, &fb); bindF(FB, fb); genR(1, &rb); bindR(RB, rb);
    BOOL ok = ((BOOL (*)(id, SEL, unsigned long, id))objc_msgSend)(ctx, sel_registerName("renderbufferStorage:fromDrawable:"), (unsigned long)RB, layer);
    attR(FB, COLOR0, RB, rb);
    printf("fbo drawable: storage %d status 0x%x error 0x%x\n", ok, status(FB), err());
    fflush(stdout);
}

// gl12: a whole GL draw in the child: ES2 context, a 64x64 RGBA8 framebuffer cleared blue, a GLSL program drawing a red triangle over
// the centre, then glReadPixels of the centre and a corner (expected red and blue), with the plugin's refusals on stderr.
#import <OpenGLES/ES2/gl.h>
static void glDrawCheck(void) {
    GLuint fb = 0, rb = 0; glGenFramebuffers(1, &fb); glBindFramebuffer(GL_FRAMEBUFFER, fb);
    glGenRenderbuffers(1, &rb); glBindRenderbuffer(GL_RENDERBUFFER, rb); glRenderbufferStorage(GL_RENDERBUFFER, 0x8058, 64, 64);
    glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_RENDERBUFFER, rb);
    printf("draw: fbo status 0x%x\n", glCheckFramebufferStatus(GL_FRAMEBUFFER));
    glViewport(0, 0, 64, 64); glClearColor(0, 0, 1, 1); glClear(GL_COLOR_BUFFER_BIT);
    const char *vs = "attribute vec4 p; void main() { gl_Position = p; }";
    const char *fs = "precision mediump float; uniform vec4 c; void main() { gl_FragColor = c; }";
    GLuint v = glCreateShader(GL_VERTEX_SHADER), f = glCreateShader(GL_FRAGMENT_SHADER);
    glShaderSource(v, 1, &vs, NULL); glCompileShader(v); glShaderSource(f, 1, &fs, NULL); glCompileShader(f);
    GLint ok = 0; char log[512] = "";
    glGetShaderiv(v, GL_COMPILE_STATUS, &ok); if (!ok) { glGetShaderInfoLog(v, sizeof log, NULL, log); printf("draw: VS %s\n", log); }
    glGetShaderiv(f, GL_COMPILE_STATUS, &ok); if (!ok) { glGetShaderInfoLog(f, sizeof log, NULL, log); printf("draw: FS %s\n", log); }
    GLuint prog = glCreateProgram(); glAttachShader(prog, v); glAttachShader(prog, f); glBindAttribLocation(prog, 0, "p"); glLinkProgram(prog);
    glGetProgramiv(prog, GL_LINK_STATUS, &ok); printf("draw: link %d\n", ok);
    glUseProgram(prog); glUniform4f(glGetUniformLocation(prog, "c"), 1, 0, 0, 1);
    const GLfloat tri[] = {-0.5f, -0.5f, 0, 1, 0.5f, -0.5f, 0, 1, 0, 0.5f, 0, 1};
    GLuint vb = 0; glGenBuffers(1, &vb); glBindBuffer(GL_ARRAY_BUFFER, vb); glBufferData(GL_ARRAY_BUFFER, sizeof tri, tri, GL_STATIC_DRAW);
    glEnableVertexAttribArray(0); glVertexAttribPointer(0, 4, GL_FLOAT, GL_FALSE, 0, 0);
    glDrawArrays(GL_TRIANGLES, 0, 3);
    GLubyte centre[4] = {}, corner[4] = {};
    glReadPixels(32, 28, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, centre); glReadPixels(1, 62, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, corner);
    printf("draw: centre %u,%u,%u,%u corner %u,%u,%u,%u error 0x%x\n", centre[0], centre[1], centre[2], centre[3], corner[0], corner[1],
           corner[2], corner[3], glGetError());
    fflush(stdout);
    // gd1: a wide line, as Geometry Dash draws in its levels (glLineWidth 4, GL_LINES across row 10, green). Plugin gl21 refused the
    // whole command buffer and GL then waited forever in its next flush; the child's alarm turns such a hang into SIGALRM.
    glLineWidth(4.0f); glUniform4f(glGetUniformLocation(prog, "c"), 0, 1, 0, 1);
    const GLfloat line[] = {-1.0f, -0.6875f, 0, 1, 1.0f, -0.6875f, 0, 1};
    glBufferData(GL_ARRAY_BUFFER, sizeof line, line, GL_STATIC_DRAW);
    glDrawArrays(GL_LINES, 0, 2);
    GLubyte on[4] = {}, off[4] = {};
    glReadPixels(32, 10, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, on); glReadPixels(32, 20, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, off);
    printf("line: on %u,%u,%u,%u off %u,%u,%u,%u error 0x%x\n", on[0], on[1], on[2], on[3], off[0], off[1], off[2], off[3], glGetError());
    glFinish();
    printf("line: finished\n");
    fflush(stdout);
}

static int glChild(void) {
    setenv("NMB_LOG_STDERR", "1", 1);
    alarm(30);   // gd1: a GL wait that never ends shows as SIGALRM in the parent's report
    @autoreleasepool {
        void *h = dlopen("/System/Library/Frameworks/OpenGLES.framework/OpenGLES", RTLD_NOW);
        printf("OpenGLES %s\n", h ? "loaded" : dlerror());
        Class EAGL = NSClassFromString(@"EAGLContext");
        if (!EAGL) { printf("no EAGLContext class\n"); return 2; }
        const unsigned char *(*glGetStringP)(unsigned) = h ? (const unsigned char *(*)(unsigned))dlsym(h, "glGetString") : NULL;
        unsigned (*glGetErrorP)(void) = h ? (unsigned (*)(void))dlsym(h, "glGetError") : NULL;
        int rc = 3;
        for (int api = 3; api >= 2; --api) {
            // gl-re F0: through a declared init (X910EAGL below) so ARC knows init consumed the allocation; the cast objc_msgSend released
            // the freed object again when init failed (the SIGSEGV of gl1).
            id ctx = [(id<X910EAGL>)[EAGL alloc] initWithAPI:(NSUInteger)api];
            printf("ES%d ctx %s\n", api, ctx ? [[ctx description] UTF8String] : "nil");
            fflush(stdout);
            if (!ctx) continue;
            BOOL cur = ((BOOL (*)(id, SEL, id))objc_msgSend)(EAGL, sel_registerName("setCurrentContext:"), ctx);
            printf("ES%d current %d\n", api, cur);
            if (glGetStringP) {
                const unsigned names[4] = {0x1F00, 0x1F01, 0x1F02, 0x8B8C};
                for (unsigned i = 0; i < 4; ++i) { const unsigned char *str = glGetStringP(names[i]); printf("ES%d 0x%x = %s\n", api, names[i], str ? (const char *)str : "(null)"); }
            }
            if (glGetErrorP) printf("ES%d glGetError 0x%x\n", api, glGetErrorP());
            if (api == 2) { fboChecks(h, ctx); glDrawCheck(); }
            fflush(stdout);
            rc = 0;
        }
        return rc;
    }
}
static void glTest(void) {
    char me[PATH_MAX]; uint32_t n = sizeof me;
    if (_NSGetExecutablePath(me, &n)) { report(@"gltest: no path"); return; }
    int fds[2]; pipe(fds);
    posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa);
    posix_spawn_file_actions_adddup2(&fa, fds[1], 1);
    posix_spawn_file_actions_adddup2(&fa, fds[1], 2);
    char *argv[] = {me, "--gltest", "x", NULL};
    pid_t pid = 0; int rc = posix_spawn(&pid, me, &fa, NULL, argv, environ);
    close(fds[1]);
    NSMutableData *buf = [NSMutableData data]; char chunk[512]; ssize_t got;
    while ((got = read(fds[0], chunk, sizeof chunk)) > 0 && buf.length < 8192) [buf appendBytes:chunk length:(NSUInteger)got];
    close(fds[0]);
    int st = 0; if (!rc) waitpid(pid, &st, 0);
    NSString *how = WIFSIGNALED(st) ? [NSString stringWithFormat:@"signal %d", WTERMSIG(st)] : [NSString stringWithFormat:@"exit %d", WEXITSTATUS(st)];
    NSString *text = [[NSString alloc] initWithData:buf encoding:NSUTF8StringEncoding] ?: @"";
    report(@"gltest pid %d rc %d %@ | %@", pid, rc, how, [text stringByReplacingOccurrencesOfString:@"\n" withString:@" / "]);
    posix_spawn_file_actions_destroy(&fa);
}

// wid2: how a path and its file ID resolve through the /Applications union layers (LaunchServices records bundles by volume and file ID
// and finds a plug-in's containing app from them): stat, statfs, getattrlist IDs, fsgetpath back from them, realpath, F_GETPATH and
// CoreFoundation's file reference URL round trip.
#include <sys/attr.h>
#include <sys/mount.h>
#include <sys/fsgetpath.h>
static void pathInfo(NSString *p) {
    const char *path = p.fileSystemRepresentation;
    struct stat st = {}; int sr = stat(path, &st);
    struct statfs sf = {}; int fr = statfs(path, &sf);
    struct attrlist al = {ATTR_BIT_MAP_COUNT, 0, ATTR_CMN_DEVID | ATTR_CMN_FSID | ATTR_CMN_OBJID | ATTR_CMN_FILEID, 0, 0, 0, 0};
    struct __attribute__((packed)) { uint32_t len; dev_t dev; fsid_t fsid; fsobj_id_t obj; uint64_t fileid; } a = {};
    int ar = getattrlist(path, &al, &a, sizeof a, 0);
    char back1[1024] = "", back2[1024] = "", rp[1024] = "", gp[1024] = "";
    fsid_t afsid = a.fsid; ssize_t b1 = ar ? -2 : fsgetpath(back1, sizeof back1, &afsid, a.fileid);
    fsid_t sfsid = sf.f_fsid; ssize_t b2 = fr ? -2 : fsgetpath(back2, sizeof back2, &sfsid, (uint64_t)st.st_ino);
    char *r = realpath(path, rp);
    int fd = open(path, O_RDONLY); int gr = fd >= 0 ? fcntl(fd, F_GETPATH, gp) : -2; if (fd >= 0) close(fd);
    NSURL *url = [NSURL fileURLWithPath:p]; NSURL *ref = [url fileReferenceURL]; NSURL *round = [ref filePathURL];
    id fileRes = nil, volRes = nil; [url getResourceValue:&fileRes forKey:NSURLFileResourceIdentifierKey error:nil];
    [url getResourceValue:&volRes forKey:NSURLVolumeIdentifierKey error:nil];
    report(@"pathinfo %@: stat %d dev %#x ino %llu | statfs %d fsid %#x:%#x on %s from %s type %s flags %#x | attr %d devid %#x fsid %#x:%#x objid %u.%u fileid %llu"
           @" | fsgetpath(attr) %zd %s | fsgetpath(statfs,ino) %zd %s | realpath %s | F_GETPATH %d %s | ref %@ -> %@ | fileres %@ volres %@",
           p, sr, (unsigned)st.st_dev, (unsigned long long)st.st_ino, fr, (unsigned)sf.f_fsid.val[0], (unsigned)sf.f_fsid.val[1], sf.f_mntonname,
           sf.f_mntfromname, sf.f_fstypename, (unsigned)sf.f_flags, ar, (unsigned)a.dev, (unsigned)a.fsid.val[0], (unsigned)a.fsid.val[1],
           a.obj.fid_objno, a.obj.fid_generation, (unsigned long long)a.fileid, b1, b1 > 0 ? back1 : "-", b2, b2 > 0 ? back2 : "-",
           r ? rp : "-", gr, gr == 0 ? gp : "-", ref.absoluteString, round.path, fileRes, volRes);
}

// gl6: where a sandboxed app kept a file (its container's UUID is not known here): every path under DIR, at most DEPTH levels down, whose
// last component is NAME. Symbolic links are not followed.
static void findName(NSString *dir, NSString *name, int depth) {
    NSDirectoryEnumerator *e = [[NSFileManager defaultManager] enumeratorAtURL:[NSURL fileURLWithPath:dir] includingPropertiesForKeys:nil
                                                                       options:0 errorHandler:^BOOL(NSURL *u, NSError *err) { return YES; }];
    unsigned found = 0;
    for (NSURL *u in e) {
        if ((int)e.level > depth) { [e skipDescendants]; continue; }
        if ([u.lastPathComponent isEqualToString:name]) { report(@"find %@", u.path); if (++found >= 40) break; }
    }
    report(@"find %@ %@ depth %d: %u", dir, name, depth, found);
}

static bool gHid;
// remote1: one script/remote command; false for "log end".

// apps4: the owner's apps (the addon's apps/, in Data at /private/var/ngpu/apps) registered with LaunchServices as system apps with their
// data containers, as uicache does, so no union over /Applications or CoreServices is needed: with x910-apps=1 the staged apps'
// widgets lost their app, with =2 Geometry Dash was launched but never came to the foreground (its display link never fired), and a
// bind over a staged app's directory (=3) was not registered (LaunchServices found the covered bundle by file ID). The kernel drops
// LaunchServices' store at every boot, so this runs at every helper start once etc/x910/register-apps exists (and as `regapps`).
static NSDictionary *codeEntitlements(NSString *executable) {
    typedef int32_t (*CreateFn)(CFURLRef, uint32_t, CFDictionaryRef, CFTypeRef *);
    typedef int32_t (*InfoFn)(CFTypeRef, uint32_t, CFDictionaryRef *);
    void *sec = dlopen("/System/Library/Frameworks/Security.framework/Security", RTLD_NOW);
    CreateFn create = sec ? (CreateFn)dlsym(sec, "SecStaticCodeCreateWithPathAndAttributes") : NULL;
    InfoFn info = sec ? (InfoFn)dlsym(sec, "SecCodeCopySigningInformation") : NULL;
    CFStringRef *key = sec ? (CFStringRef *)dlsym(sec, "kSecCodeInfoEntitlementsDict") : NULL;
    if (!create || !info || !key) return nil;
    CFTypeRef code = NULL; CFDictionaryRef signing = NULL; NSDictionary *result = nil;
    if (create((__bridge CFURLRef)[NSURL fileURLWithPath:executable], 0, NULL, &code) == 0 && code &&
        info(code, 1u << 1 /* kSecCSSigningInformation */, &signing) == 0 && signing) {
        id ents = ((__bridge NSDictionary *)signing)[(__bridge NSString *)*key];
        if ([ents isKindOfClass:[NSDictionary class]]) result = ents;
    }
    if (signing) CFRelease(signing);
    if (code) CFRelease(code);
    return result;
}
static void registerOwnerApps(void) {
    NSString *root = @"/private/var/ngpu/apps";
    Class wsClass = NSClassFromString(@"LSApplicationWorkspace"), proxyClass = NSClassFromString(@"LSApplicationProxy");
    dlopen("/System/Library/PrivateFrameworks/MobileContainerManager.framework/MobileContainerManager", RTLD_NOW);
    Class containerClass = NSClassFromString(@"MCMAppDataContainer");
    if (!wsClass || !proxyClass) { report(@"regapps: no LaunchServices classes"); return; }
    id ws = ((id (*)(Class, SEL))objc_msgSend)(wsClass, sel_registerName("defaultWorkspace"));
    SEL proxyFor = sel_registerName("applicationProxyForIdentifier:");
    unsigned waited = 0;
    for (; waited < 180; ++waited) {   // lsd rebuilds its database after boot: wait until Settings is in it
        id p = ((id (*)(Class, SEL, NSString *))objc_msgSend)(proxyClass, proxyFor, @"com.apple.Preferences");
        if (p && [[p valueForKey:@"isInstalled"] boolValue]) break;
        sleep(1);
    }
    for (NSString *name in [[NSFileManager defaultManager] contentsOfDirectoryAtPath:root error:nil]) {
        if (![name hasSuffix:@".app"]) continue;
        NSString *path = [root stringByAppendingPathComponent:name];
        NSDictionary *plist = [NSDictionary dictionaryWithContentsOfFile:[path stringByAppendingPathComponent:@"Info.plist"]];
        NSString *bid = plist[@"CFBundleIdentifier"], *exe = plist[@"CFBundleExecutable"];
        if (!bid || !exe) { report(@"regapps %@: no identifier or executable", name); continue; }
        NSString *container = nil; NSError *error = nil; BOOL existed = NO;
        if (containerClass) {
            id c = ((id (*)(Class, SEL, NSString *, BOOL, BOOL *, NSError **))objc_msgSend)(containerClass,
                sel_registerName("containerWithIdentifier:createIfNecessary:existed:error:"), bid, YES, &existed, &error);
            container = [[c valueForKey:@"url"] path];
        }
        NSMutableDictionary *d = [NSMutableDictionary dictionary];
        d[@"ApplicationType"] = @"System"; d[@"CFBundleIdentifier"] = bid; d[@"CodeInfoIdentifier"] = bid;
        d[@"CompatibilityState"] = @0; d[@"IsDeletable"] = @NO; d[@"Path"] = path; d[@"IsAdHocSigned"] = @YES;
        d[@"SignerOrganization"] = @"Apple Inc."; d[@"SignerIdentity"] = @"Apple iPhone OS Application Signing";
        d[@"SignatureVersion"] = @132352; d[@"LSInstallType"] = @1; d[@"HasMIDBasedSINF"] = @0; d[@"MissingSINF"] = @0;
        d[@"FamilyID"] = @0; d[@"IsOnDemandInstallCapable"] = @0;
        NSDictionary *ents = codeEntitlements([path stringByAppendingPathComponent:exe]);
        if (ents) { d[@"Entitlements"] = ents; if (ents[@"com.apple.developer.team-identifier"]) d[@"TeamIdentifier"] = ents[@"com.apple.developer.team-identifier"]; }
        if (container) {
            d[@"Container"] = container; d[@"IsContainerized"] = @YES;
            d[@"EnvironmentVariables"] = @{@"CFFIXED_USER_HOME": container, @"HOME": container, @"TMPDIR": [container stringByAppendingPathComponent:@"tmp"]};
        }
        // apps4b: iPadOS 27's lsd refused the system-type dictionary (use15r: NO); try a user-type one, then the URL form.
        BOOL ok = ((BOOL (*)(id, SEL, NSDictionary *))objc_msgSend)(ws, sel_registerName("registerApplicationDictionary:"), d);
        const char *how = "system dictionary";
        if (!ok) {
            d[@"ApplicationType"] = @"User"; d[@"IsDeletable"] = @YES;
            ok = ((BOOL (*)(id, SEL, NSDictionary *))objc_msgSend)(ws, sel_registerName("registerApplicationDictionary:"), d);
            how = "user dictionary";
        }
        if (!ok && [ws respondsToSelector:sel_registerName("registerApplication:")]) {
            ok = ((BOOL (*)(id, SEL, NSURL *))objc_msgSend)(ws, sel_registerName("registerApplication:"), [NSURL fileURLWithPath:path]);
            how = "URL";
        }
        id proxy = ((id (*)(Class, SEL, NSString *))objc_msgSend)(proxyClass, proxyFor, bid);
        report(@"regapps %@ (%@) -> %d (%s) after %u s; container %@ (existed %d%@%@); entitlements %lu; installed %@ type %@", bid, path, ok,
               how, waited, container ?: @"-", existed, error ? @", " : @"", error ? error.localizedDescription : @"", (unsigned long)ents.count,
               [proxy valueForKey:@"isInstalled"], [proxy valueForKey:@"applicationType"]);
    }
}
// apps5 (2026-11-11): every app of the addon's apps/ (Data: /private/var/ngpu/apps) other than Geometry Dash (which the kernel copies)
// goes into /private/var/ngpu/apps4, the directory the kernel unions over /Applications, when it is missing there or its executable
// or Info.plist differ in size; then LaunchServices is told about /Applications/NAME.app (it also finds it by itself at the next boot).
// This is how the owner's extra apps (TrollStore, iPadn) are installed: their binaries are in the owner trust cache through the addon.
static void syncOwnerApps(bool force) {   // force (remote `syncapps force`): also compare the seal and update an existing copy in place
    NSFileManager *fm = [NSFileManager defaultManager];
    NSString *from = @"/private/var/ngpu/apps", *to = @"/private/var/ngpu/apps4";
    if (![fm fileExistsAtPath:to]) return;
    NSMutableArray<NSString *> *fresh = [NSMutableArray array];
    for (NSString *name in [fm contentsOfDirectoryAtPath:from error:nil]) {
        if (![name hasSuffix:@".app"] || [name isEqualToString:@"GeometryJump.app"]) continue;
        NSString *src = [from stringByAppendingPathComponent:name], *dst = [to stringByAppendingPathComponent:name];
        NSString *exe = [NSDictionary dictionaryWithContentsOfFile:[src stringByAppendingPathComponent:@"Info.plist"]][@"CFBundleExecutable"];
        if (!exe) continue;
        unsigned long long (^size)(NSString *) = ^unsigned long long(NSString *path) { return [[fm attributesOfItemAtPath:path error:nil] fileSize]; };
        if ([fm fileExistsAtPath:dst] && size([src stringByAppendingPathComponent:exe]) == size([dst stringByAppendingPathComponent:exe]) &&
            size([src stringByAppendingPathComponent:@"Info.plist"]) == size([dst stringByAppendingPathComponent:@"Info.plist"])) {
            if (!force) continue;
            // yt5: a re-signed library inside the bundle changes neither size: the seal (CodeResources) tells.
            // yt10: mapped, not read: two 3 MB seals read into memory ended the helper without a crash report (yt9; its memory limit).
            NSData *sa = [NSData dataWithContentsOfFile:[src stringByAppendingPathComponent:@"_CodeSignature/CodeResources"] options:NSDataReadingMappedAlways error:nil];
            NSData *sb = [NSData dataWithContentsOfFile:[dst stringByAppendingPathComponent:@"_CodeSignature/CodeResources"] options:NSDataReadingMappedAlways error:nil];
            report(@"syncapps %@: seal %lu / %lu bytes, %@", name, (unsigned long)sa.length, (unsigned long)sb.length, [sa isEqualToData:sb] ? @"same" : @"differs");
            if (sa && sb && [sa isEqualToData:sb]) continue;
        }
        NSError *error = nil;
        BOOL ok = YES;
        if (![fm fileExistsAtPath:dst] || !force) {
            // yt12: at boot (not forced) an existing copy whose executable or Info.plist changed size is removed and copied again.
            if ([fm fileExistsAtPath:dst]) { report(@"syncapps %@: removing the old copy", name); BOOL gone = [fm removeItemAtPath:dst error:&error]; report(@"syncapps %@: removed %d %@", name, gone, error ? error.localizedDescription : @""); error = nil; }
            report(@"syncapps %@: copying", name);
            ok = [fm copyItemAtPath:src toPath:dst error:&error];
        } else {
            // yt8: an existing copy is brought up to date file by file, in place, without removing anything: removing the bundle from
            // the directory the kernel unions over /Applications left the system stuck at the lock screen (yt6, yt7).
            report(@"syncapps %@: updating in place", name);
            unsigned changed = 0, failed = 0;
            for (NSString *rel in [fm enumeratorAtPath:src]) { @autoreleasepool {
                NSString *a = [src stringByAppendingPathComponent:rel], *b = [dst stringByAppendingPathComponent:rel];
                BOOL dir = NO;
                if (![fm fileExistsAtPath:a isDirectory:&dir]) continue;
                if (dir) { if (![fm fileExistsAtPath:b]) [fm createDirectoryAtPath:b withIntermediateDirectories:YES attributes:nil error:nil]; continue; }
                NSData *da = [NSData dataWithContentsOfFile:a options:NSDataReadingMappedAlways error:nil];
                if (!da) continue;
                if (size(b) == da.length && [fm fileExistsAtPath:b] && [da isEqualToData:[NSData dataWithContentsOfFile:b options:NSDataReadingMappedAlways error:nil] ?: [NSData data]]) continue;
                report(@"syncapps write %@ (%lu bytes)", rel, (unsigned long)da.length);
                if ([da writeToFile:b atomically:NO]) changed++; else failed++;
            } }
            report(@"syncapps %@: %u files written, %u failed", name, changed, failed);
            ok = !failed;
        }
        report(@"syncapps %@ -> %d %@", name, ok, error ? error.localizedDescription : @"");
        if (ok) [fresh addObject:name];
    }
    if (!fresh.count) return;
    Class wsClass = NSClassFromString(@"LSApplicationWorkspace"), proxyClass = NSClassFromString(@"LSApplicationProxy");
    if (!wsClass || !proxyClass) return;
    for (unsigned waited = 0; waited < 180; ++waited) {   // lsd rebuilds its database after boot: wait until Settings is in it
        id p = ((id (*)(Class, SEL, NSString *))objc_msgSend)(proxyClass, sel_registerName("applicationProxyForIdentifier:"), @"com.apple.Preferences");
        if (p && [[p valueForKey:@"isInstalled"] boolValue]) break;
        sleep(1);
    }
    id ws = ((id (*)(Class, SEL))objc_msgSend)(wsClass, sel_registerName("defaultWorkspace"));
    for (NSString *name in fresh) {
        NSURL *url = [NSURL fileURLWithPath:[@"/Applications" stringByAppendingPathComponent:name]];
        BOOL ok = [ws respondsToSelector:sel_registerName("registerApplication:")] && ((BOOL (*)(id, SEL, NSURL *))objc_msgSend)(ws, sel_registerName("registerApplication:"), url);
        report(@"syncapps register %@ -> %d", url.path, ok);
    }
}
static void catalogRegistration(void) {
    Class proxyClass = NSClassFromString(@"LSApplicationProxy");
    SEL findProxy = NSSelectorFromString(@"applicationProxyForIdentifier:");
    if (![proxyClass respondsToSelector:findProxy]) {
        (void)workspace();
        proxyClass = NSClassFromString(@"LSApplicationProxy");
    }
    if (![proxyClass respondsToSelector:findProxy]) {
        report(@"catalog_registration unavailable");
        return;
    }
    for (NSString *app in @[@"AppStore", @"Music", @"Preferences"]) {
        NSString *identifier = [@"com.apple." stringByAppendingString:app];
        NSString *expected = [NSString stringWithFormat:@"/Applications/%@.app", app];
        @try {
            id proxy = ((id (*)(id, SEL, id))objc_msgSend)(proxyClass, findProxy, identifier);
            BOOL installed = [[proxy valueForKey:@"isInstalled"] boolValue];
            BOOL system = [[proxy valueForKey:@"applicationType"] isEqualToString:@"System"];
            NSURL *url = [proxy valueForKey:@"bundleURL"];
            NSString *path = url.isFileURL ? url.path : nil;
            BOOL canonical = [path isEqualToString:expected];
            struct stat actual, target;
            BOOL sameNode = path && !stat(path.fileSystemRepresentation, &actual) &&
                            !stat(expected.fileSystemRepresentation, &target) &&
                            actual.st_dev == target.st_dev && actual.st_ino == target.st_ino;
            report(@"catalog_registration app=%@ installed=%d system=%d canonical=%d same_node=%d",
                   app, installed, system, canonical, sameNode);
        } @catch (NSException *exception) {
            report(@"catalog_registration app=%@ query_failed", app);
        }
    }
}

static void catalogExtensionRegistration(void) {
    id ws = workspace();
    SEL query = NSSelectorFromString(@"pluginsWithIdentifiers:protocols:version:");
    if (![ws respondsToSelector:query]) {
        report(@"catalog_extensions unavailable");
        return;
    }
    NSDictionary<NSString *, NSString *> *extensions = @{
        @"settings_control": @"com.apple.Preferences.SettingsImportExtension",
        @"appstore_widgets": @"com.apple.AppStore.Widgets",
        @"appstore_event": @"com.apple.AppStoreDaemon.AppStoreEventServiceExtension",
        @"music_widgets": @"com.apple.Music.MusicWidgets",
        @"music_cloud_setup": @"com.apple.Music.StoreFlowExtension",
        @"ams_followup": @"com.apple.AppleMediaServices.FollowUpExtension"
    };
    for (NSString *label in [extensions.allKeys sortedArrayUsingSelector:@selector(compare:)]) {
        @try {
            NSString *identifier = extensions[label];
            id plugins = ((id (*)(id, SEL, id, id, id))objc_msgSend)(ws, query, @[identifier], @[], nil);
            if (![plugins isKindOfClass:NSArray.class]) {
                report(@"catalog_extension kind=%@ state=unavailable", label);
                continue;
            }
            NSUInteger matches = 0;
            for (id plugin in plugins) {
                if ([[plugin valueForKey:@"bundleIdentifier"] isEqualToString:identifier]) matches++;
            }
            NSString *state = matches == 0 ? @"absent" : matches == 1 ? @"present" : @"multiple";
            report(@"catalog_extension kind=%@ state=%@", label, state);
        } @catch (NSException *exception) {
            report(@"catalog_extension kind=%@ state=query_failed", label);
        }
    }
}

static NSArray<NSString *> *catalogBootArguments(void) {
    char arguments[4096] = {};
    size_t size = sizeof(arguments) - 1;
    if (sysctlbyname("kern.bootargs", arguments, &size, NULL, 0) != 0) return nil;
    return [@(arguments) componentsSeparatedByCharactersInSet:NSCharacterSet.whitespaceCharacterSet];
}

static void catalogBootLayout(void) {
    NSArray<NSString *> *tokens = catalogBootArguments();
    if (!tokens) {
        report(@"catalog_boot unavailable");
        return;
    }
    report(@"catalog_boot volatile=%d disk_log_off=%d apps4=%d",
           [tokens containsObject:@"sheng-data-persist=0"], [tokens containsObject:@"sheng-log=0"],
           [tokens containsObject:@"x910-apps=4"]);
    NSFileManager *files = NSFileManager.defaultManager;
    for (NSString *app in @[@"AppStore", @"Music"]) {
        NSString *bundle = [app stringByAppendingPathExtension:@"app"];
        NSString *plist = [bundle stringByAppendingPathComponent:@"Info.plist"];
        report(@"catalog_boot app=%@ canonical=%d copied=%d",
               app, [files fileExistsAtPath:[@"/Applications" stringByAppendingPathComponent:plist]],
               [files fileExistsAtPath:[@"/private/var/ngpu/apps4" stringByAppendingPathComponent:plist]]);
    }
}

// Fixed public system files only. No account data or caller-supplied paths.
static void catalogBuildDigest(NSString *label, const void *data, size_t length) {
    if (!data || !length || length > 128 * 1024 * 1024) {
        report(@"catalog_build item=%@ sha256=unavailable", label);
        return;
    }
    unsigned char sha[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(data, (CC_LONG)length, sha);
    NSMutableString *hex = [NSMutableString stringWithCapacity:sizeof(sha) * 2];
    for (size_t i = 0; i < sizeof(sha); i++) [hex appendFormat:@"%02x", sha[i]];
    report(@"catalog_build item=%@ sha256=%@", label, hex);
}

static void catalogBuildCheck(void) {
    NSDictionary<NSString *, NSString *> *paths = @{
        @"appstore_binary": @"/Applications/AppStore.app/AppStore",
        @"appstore_info": @"/Applications/AppStore.app/Info.plist",
        @"appstore_resources": @"/Applications/AppStore.app/_CodeSignature/CodeResources",
        @"music_binary": @"/Applications/Music.app/Music",
        @"music_info": @"/Applications/Music.app/Info.plist",
        @"music_resources": @"/Applications/Music.app/_CodeSignature/CodeResources",
        @"cache_index": @"/System/Library/Caches/com.apple.dyld/dyld_shared_cache_arm64e"
    };
    for (NSString *label in paths) {
        @autoreleasepool {
            NSData *data = [NSData dataWithContentsOfFile:paths[label] options:NSDataReadingMappedIfSafe error:nil];
            catalogBuildDigest(label, data.bytes, data.length);
        }
    }
    // The helper's own mapped cache, independent of the file visible on disk.
    bool (*getUUID)(unsigned char *) = dlsym(RTLD_DEFAULT, "_dyld_get_shared_cache_uuid");
    unsigned char uuid[16] = {};
    catalogBuildDigest(@"cache_uuid_sha256", uuid, getUUID && getUUID(uuid) ? sizeof(uuid) : 0);
}

static void catalogClockSync(NSString *seconds) {
    NSArray<NSString *> *tokens = catalogBootArguments();
    if (![tokens containsObject:@"sheng-data-persist=0"] || [tokens containsObject:@"sheng-data-persist=2"]) {
        report(@"catalog_clock state=not_volatile");
        return;
    }
    NSCharacterSet *digits = [NSCharacterSet characterSetWithCharactersInString:@"0123456789"];
    long long hostUTC = seconds.longLongValue;
    if (seconds.length != 10 || [seconds rangeOfCharacterFromSet:digits.invertedSet].location != NSNotFound ||
        hostUTC < 1577836800 || hostUTC >= 4102444800) {
        report(@"catalog_clock state=invalid_time");
        return;
    }
    if (llabs((long long)time(NULL) - hostUTC) < 60) {
        report(@"catalog_clock state=already_current");
        return;
    }
    struct timeval actual = { .tv_sec = (time_t)hostUTC };
    int status = settimeofday(&actual, NULL);
    int error = status ? errno : 0;
    report(@"catalog_clock state=%@ errno=%d", status == 0 ? @"updated" : @"failed", error);
}

static void acctStatusReport(void);
static void autorotStatusReport(void);
static bool runLine(NSString *line) {
        NSArray<NSString *> *w = [line componentsSeparatedByString:@" "];
        NSString *cmd = w[0];
        if ([cmd isEqualToString:@"sleep"] && w.count > 1) { sleep((unsigned)[w[1] intValue]); }
        else if ([cmd isEqualToString:@"log"]) { report(@"%@", [line substringFromIndex:4]); if ([line isEqualToString:@"log end"]) return false; }   // bl4: a rewritten script kept the old file's tail
        else if ([cmd isEqualToString:@"open-app"] && w.count > 1) {
            id ws = workspace();
            BOOL ok = ws ? (BOOL)(uintptr_t)[ws performSelector:@selector(openApplicationWithBundleID:) withObject:w[1]] : NO;
            report(@"open-app %@ -> %d", w[1], ok);
        } else if ([cmd isEqualToString:@"open-fbs"] && w.count > 1) {
            touchBoost();
            // FrontBoard's own launch request (entitlement com.apple.frontboard.launchapplications), as SpringBoard's clients use it.
            dlopen("/System/Library/PrivateFrameworks/FrontBoardServices.framework/FrontBoardServices", RTLD_NOW);
            Class svc = NSClassFromString(@"FBSSystemService");
            id service = svc ? [svc performSelector:@selector(sharedService)] : nil;
            if (!service) { report(@"FBSSystemService missing"); return true; }
            __block NSString *outcome = @"pending";
            dispatch_semaphore_t done = dispatch_semaphore_create(0);
            void (^result)(NSError *) = ^(NSError *error) { outcome = error ? [error description] : @"ok"; dispatch_semaphore_signal(done); };
            NSDictionary *options = @{@"__UnlockDevice": @YES, @"__PromptUnlockDevice": @YES};
            SEL sel = NSSelectorFromString(@"openApplication:options:withResult:");
            if ([service respondsToSelector:sel]) {
                NSMethodSignature *sig = [service methodSignatureForSelector:sel];
                NSInvocation *inv = [NSInvocation invocationWithMethodSignature:sig];
                [inv setTarget:service]; [inv setSelector:sel];
                NSString *bundle = w[1]; id block = [result copy];
                [inv setArgument:&bundle atIndex:2]; [inv setArgument:&options atIndex:3]; [inv setArgument:&block atIndex:4];
                [inv invoke];
                dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, 15 * NSEC_PER_SEC));
            } else outcome = @"no openApplication:options:withResult:";
            report(@"open-fbs %@ -> %@", w[1], outcome);
        } else if ([cmd isEqualToString:@"open-url"] && w.count > 1) {
            id ws = workspace();
            NSURL *url = [NSURL URLWithString:w[1]];
            BOOL ok = ws ? (BOOL)(uintptr_t)[ws performSelector:@selector(openURL:) withObject:url] : NO;
            report(@"open-url %@ -> %d", w[1], ok);
        } else if ([cmd isEqualToString:@"tap"] && w.count > 2) {
            if (!gHid) gHid = loadHid();
            if (gHid) tap([w[1] floatValue], [w[2] floatValue]);
        } else if ([cmd isEqualToString:@"bl"] && w.count > 1) { blSet([w[1] intValue]);
        } else if ([cmd isEqualToString:@"sound"] && w.count > 1) {
            void *at = dlopen("/System/Library/Frameworks/AudioToolbox.framework/AudioToolbox", RTLD_NOW);
            void (*play)(uint32_t) = at ? dlsym(at, "AudioServicesPlaySystemSound") : NULL;
            if (play) play((uint32_t)[w[1] intValue]);
            report(@"sound %@ -> %d", w[1], play != NULL);
        } else if ([cmd isEqualToString:@"bks"]) { if (loadBks()) report(@"bks %.3f", pBksGet());
        } else if ([cmd isEqualToString:@"bksset"] && w.count > 1) { if (loadBks()) { pBksSet([w[1] floatValue], 1); report(@"bksset %.3f -> %.3f", [w[1] floatValue], pBksGet()); }
        } else if ([cmd isEqualToString:@"bkswatch"] && w.count > 1) { bksWatch((unsigned)[w[1] intValue], w.count > 2);
        } else if ([cmd isEqualToString:@"blinfo"]) { blInfo();
        } else if ([cmd isEqualToString:@"alive"] && w.count > 1) { alive(w[1]);
        } else if ([cmd isEqualToString:@"unlock"]) { unlockDevice();
        } else if ([cmd isEqualToString:@"amsipc"] && w.count<=2) { amsProbeIPCService(w.count==2?w[1]:@"helper");
        } else if ([cmd isEqualToString:@"appcrash"] && w.count==2) { appCrashBrief(w[1]);
        } else if ([cmd isEqualToString:@"amsbag-detail"] && w.count==1) { amsBagProbeDetail();
        } else if ([cmd isEqualToString:@"amsua-start"] && w.count==1) { amsUAProbeStart();
        } else if ([cmd isEqualToString:@"amsua-state"] && w.count==1) { amsUAProbeState();
        } else if ([cmd isEqualToString:@"amsbag-meta"] && w.count==1) { amsBagProbeMetadata();
        } else if ([cmd isEqualToString:@"amsbag-start"] && w.count==1) { amsBagProbeStart(X910BagMusicConfig);
        } else if ([cmd isEqualToString:@"storefront-start"] && w.count == 1) { storefrontProbeStart();
        } else if ([cmd isEqualToString:@"storefront-state"] && w.count == 1) { storefrontProbeState();
        } else if ([cmd isEqualToString:@"storefront-uid"] && w.count == 1) { storefrontUIDProbe(nil);
        } else if ([cmd isEqualToString:@"storefront-legacy"] && w.count == 1) { storefrontUIDProbe(@"legacy");
        } else if ([cmd isEqualToString:@"store-product"] && w.count == 1) { storefrontUIDProbe(@"product");
        } else if ([cmd isEqualToString:@"catalog-registration"] && w.count == 1) { catalogRegistration();
        } else if ([cmd isEqualToString:@"catalog-extensions"] && w.count == 1) { catalogExtensionRegistration();
        } else if ([cmd isEqualToString:@"catalog-boot"] && w.count == 1) { catalogBootLayout();
        } else if ([cmd isEqualToString:@"catalog-build"] && w.count == 1) { catalogBuildCheck();
        } else if ([cmd isEqualToString:@"catalog-clock-sync"] && w.count == 2) { catalogClockSync(w[1]);
        } else if ([cmd isEqualToString:@"store-account-types-start"] && w.count == 1) { storeAccountTypesStart();
        } else if ([cmd isEqualToString:@"store-account-types-state"] && w.count == 1) { storeAccountTypesState();
        } else if ([cmd isEqualToString:@"store-codesigning"] && w.count == 1) { storeCodeSigningStatus();
        } else if ([cmd isEqualToString:@"amsbag-token-setup-start"] && w.count==1) { amsBagProbeStart(X910BagTokenSetup);
        } else if ([cmd isEqualToString:@"amsbag-mescal-cert-start"] && w.count==1) { amsBagProbeStart(X910BagMescalCertificate);
        } else if ([cmd isEqualToString:@"amsbag-mescal-setup-start"] && w.count==1) { amsBagProbeStart(X910BagMescalSetup);
        } else if ([cmd isEqualToString:@"amsbag-signing-start"] && w.count==1) { amsBagProbeStart(X910BagSigningConfig);
        } else if ([cmd isEqualToString:@"appstore-bag-start"] && w.count == 1) { amsBagProbeStart(X910BagAppStoreRegion);
        } else if ([cmd isEqualToString:@"appstore-directory-start"] && w.count == 1) { amsBagProbeStart(X910BagAppStoreDirectory);
        } else if ([cmd isEqualToString:@"appstore-region-start"] && w.count == 1) { amsBagProbeStart(X910BagAppStoreIdentifier);
        } else if ([cmd isEqualToString:@"music-directory-start"] && w.count == 1) { amsBagProbeStart(X910BagMusicDirectory);
        } else if ([cmd isEqualToString:@"music-region-start"] && w.count == 1) { amsBagProbeStart(X910BagMusicIdentifier);
        } else if ([cmd isEqualToString:@"ams-init-uid"] && w.count==1) {
            NSArray<NSString *> *args = catalogBootArguments();
            if ([args containsObject:@"sheng-data-persist=0"] && [args containsObject:@"sheng-log=0"] &&
                ![args containsObject:@"sheng-data-persist=1"] && ![args containsObject:@"sheng-data-persist=2"]) {
                storefrontUIDProbe(@"initializer");
            } else report(@"ams_init_uid unavailable");
        } else if ([cmd isEqualToString:@"amsmescal-init"] && w.count==1) { amsMescalInitStart();
        } else if ([cmd isEqualToString:@"amsmescal-state"] && w.count==1) { amsMescalInitState();
        } else if ([cmd isEqualToString:@"amsmescal-log"] && w.count==1) {
            if (!__sync_bool_compare_and_swap(&gAmsDiagActive,0,1)) {
                report(@"amsdiag capture already active");
            } else if (!oslogFor(20,@"x910-helper",0x180,128,true,true,getpid())) {
                __atomic_store_n(&gAmsDiagActive,0,__ATOMIC_RELEASE);
                report(@"amsmescal log unavailable");
            } else {
                report(@"amsmescal log started own_process_only");
            }
        } else if ([cmd isEqualToString:@"amsbag-state"] && w.count==1) { amsBagProbeState();
        } else if ([cmd isEqualToString:@"amsapp-start"] && w.count==3 && ( [w[1] isEqualToString:@"Music"] || [w[1] isEqualToString:@"AppStore"])) {
            unsigned seconds=(unsigned)[w[2] intValue];pid_t selected=pidByName(w[1].UTF8String);
            if(!selected || seconds<10 || seconds>120){report(@"amsapp target_not_running_or_duration_invalid");}
            else if(!__sync_bool_compare_and_swap(&gAmsDiagActive,0,1)){report(@"amsapp capture already active");}
            else if(!oslogFor(seconds,w[1],0x180,512,true,true,selected)) {
                __atomic_store_n(&gAmsDiagActive,0,__ATOMIC_RELEASE);report(@"amsapp stream unavailable");
            } else report(@"amsapp started target=%@",w[1]);
        } else if ([cmd isEqualToString:@"catalog-activity-control"] && w.count == 1) {
            if (!__sync_bool_compare_and_swap(&gAmsDiagActive, 0, 1)) {
                report(@"amsdiag capture already active");
            } else if (!oslogFor(15, @"x910-helper", 0x1a0, 128, true, true, getpid())) {
                __atomic_store_n(&gAmsDiagActive, 0, __ATOMIC_RELEASE);
                report(@"catalog-activity-control unavailable");
            } else {
                dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 600 * NSEC_PER_MSEC),
                               dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{ catalogActivityControl(); });
                report(@"catalog-activity-control started");
            }
        } else if ([cmd isEqualToString:@"amsdiag-fresh-apps"] && w.count == 1) { amsDiagFreshApps();
        } else if (([cmd isEqualToString:@"storetrace-start"] || [cmd isEqualToString:@"musictrace-start"] ||
                    [cmd isEqualToString:@"bookstrace-start"] || [cmd isEqualToString:@"podcaststrace-start"] ||
                    [cmd isEqualToString:@"itunestrace-start"]) && w.count == 2) {
            NSString *trace = [cmd substringToIndex:cmd.length - @"-start".length];
            NSDictionary<NSString *, NSString *> *scopes = @{
                @"musictrace": @"Music,musicd,itunescloudd,mediaplaybackd,amsaccountsd,itunesstored,fairplayd.A2",
                @"storetrace": @"AppStore,jetpackassetd,storekitd,appstored,amsaccountsd,accountsd,itunesstored,fairplayd.A2",
                @"bookstrace": @"Books,iBooks,bookassetd,amsaccountsd,itunesstored,fairplayd.A2",
                @"podcaststrace": @"Podcasts,podcastsd,amsaccountsd,itunesstored,fairplayd.A2",
                @"itunestrace": @"MobileStore,Store,storekitd,appstored,amsaccountsd,itunesstored,fairplayd.A2"
            };
            unsigned seconds = (unsigned)[w[1] intValue];
            if (seconds < 10 || seconds > 120) { report(@"%@ invalid duration", trace); }
            else if (!__sync_bool_compare_and_swap(&gAmsDiagActive, 0, 1)) { report(@"amsdiag capture already active"); }
            else if (!oslogFor(seconds, scopes[trace], 0x1a0, 512, true, true, -1)) {
                __atomic_store_n(&gAmsDiagActive, 0, __ATOMIC_RELEASE);
                report(@"%@ stream unavailable", trace);
            } else report(@"%@ started", trace);
        } else if ([cmd isEqualToString:@"amsdiag"] && w.count == 2) {
            unsigned seconds = (unsigned)[w[1] intValue];
            if (seconds < 10 || seconds > 120) { report(@"amsdiag invalid duration"); }
            else if (!__sync_bool_compare_and_swap(&gAmsDiagActive,0,1)) { report(@"amsdiag capture already active"); }
            else {
                report(@"amsdiag start duration=%u",seconds);
                if (!oslogFor(seconds, @"Music,AppStore,amsaccountsd,appstored,itunesstored,fairplayd.A2", 0x180, 512, true, true, -1)) {
                    amsDiagStore(gAmsDiagRecords,@"amsdiag stream unavailable");
                    __atomic_store_n(&gAmsDiagActive,0,__ATOMIC_RELEASE);
                }
            }
        } else if ([cmd isEqualToString:@"amsdiag-stop"] && w.count == 1) {
            if (gAmsDiagFinish) gAmsDiagFinish();
            amsDiagGet();
        } else if ([cmd isEqualToString:@"amsdiag-get"] && w.count == 1) { amsDiagGet();
        } else if (([cmd isEqualToString:@"oslog"] || [cmd isEqualToString:@"oslogbg"]) && w.count > 2) {
            unsigned flags = 0x100; int most = 300;
            if (w.count > 3) flags = (unsigned)strtoul(w[3].UTF8String, NULL, 16);
            if (w.count > 4) most = [w[4] intValue];
            oslogFor((unsigned)[w[1] intValue], w[2], flags, most, [cmd isEqualToString:@"oslogbg"], false, -1);
        } else if ([cmd isEqualToString:@"orient"] && w.count > 1) {
            // rot1: backboardd's automation SPI (entitlement com.apple.backboardd.setDeviceOrientation): device orientation 1 portrait,
            // 3 landscapeLeft (home on the right), 4 landscapeRight. With CA_MAIN_DISPLAY_ORIENTATION=1 on backboardd the display is
            // portrait-native and the UI turns to landscape on 3 (or 4), as a real iPad turned on its side.
            void *h = dlopen("/System/Library/PrivateFrameworks/BackBoardServices.framework/BackBoardServices", RTLD_NOW);
            void (*setOrientation)(long) = h ? (void (*)(long))dlsym(h, "BKSHIDServicesSetDeviceOrientationForAutomation") : NULL;
            if (setOrientation) setOrientation([w[1] intValue]);
            report(@"orient %d -> %@", [w[1] intValue], setOrientation ? @"sent" : @"no symbol");
        } else if ([cmd isEqualToString:@"screeninfo"]) {
            // What the display advertises to apps (Geometry Dash sets its frame target from the screen's maximum frames per second):
            // every zero-argument numeric getter of CADisplay's main display whose name mentions rate, frame or fps, read through the runtime.
            Class display = NSClassFromString(@"CADisplay");
            id main = display ? [display performSelector:NSSelectorFromString(@"mainDisplay")] : nil;
            NSMutableString *row = [NSMutableString stringWithFormat:@"screeninfo %@", main ? @"" : @"no CADisplay"];
            for (Class c = main ? [main class] : Nil; c && c != [NSObject class]; c = class_getSuperclass(c)) {
                unsigned n = 0; Method *methods = class_copyMethodList(c, &n);
                for (unsigned i = 0; i < n; i++) {
                    SEL sel = method_getName(methods[i]); NSString *name = NSStringFromSelector(sel);
                    if ([name containsString:@":"] || method_getNumberOfArguments(methods[i]) != 2) continue;
                    NSString *low = name.lowercaseString;
                    if (![low containsString:@"rate"] && ![low containsString:@"frame"] && ![low containsString:@"fps"]) continue;
                    char type[16] = {}; method_getReturnType(methods[i], type, sizeof type);
                    if (type[0] == 'd') [row appendFormat:@" %@=%.3f", name, ((double (*)(id, SEL))objc_msgSend)(main, sel)];
                    else if (type[0] == 'f') [row appendFormat:@" %@=%.3f", name, (double)((float (*)(id, SEL))objc_msgSend)(main, sel)];
                    else if (strchr("qQiIlLsScCB", type[0])) [row appendFormat:@" %@=%lld", name, ((long long (*)(id, SEL))objc_msgSend)(main, sel)];
                }
                free(methods);
            }
            id mode = [main respondsToSelector:NSSelectorFromString(@"currentMode")] ? [main valueForKey:@"currentMode"] : nil;
            report(@"%@ mode=%@", row, mode);
        } else if ([cmd isEqualToString:@"mem"]) { memReport(w.count > 1 ? [w[1] intValue] : 12);
        } else if ([cmd isEqualToString:@"lskeep"]) { spawnReport(@"lskeep", @[@"--lskeep", @"0", @"0"]);
        } else if ([cmd isEqualToString:@"top"]) { topReport(w.count > 1 ? [w[1] intValue] : 5, w.count > 2 ? [w[2] intValue] : 20);
        } else if ([cmd isEqualToString:@"waitready"]) { waitReady(w.count > 1 ? (unsigned)[w[1] intValue] : 300);
        } else if ([cmd isEqualToString:@"reboot"]) { rebootNow();
        } else if ([cmd isEqualToString:@"grabpng"]) { grabPngNow();
        } else if ([cmd isEqualToString:@"auth-probe"]) { spawnReport(@"authprobe", @[@"--auth-probe"]);
        } else if ([cmd isEqualToString:@"dispinfo"]) { dispInfo();
        } else if ([cmd isEqualToString:@"dlrate"]) { spawnReport(@"dlrate", @[@"--dlrate", w.count > 1 ? w[1] : @"120", w.count > 2 ? w[2] : @"3"]);
        } else if ([cmd isEqualToString:@"a11y"]) { a11ySet(w.count > 2 ? w[1] : nil, w.count > 2 ? [w[2] intValue] : -1);
        } else if ([cmd isEqualToString:@"homebutton"]) { touchBoost(); homeButton();
        } else if ([cmd isEqualToString:@"killproc"] && w.count > 1) { killProc(w[1]);
        } else if ([cmd isEqualToString:@"restoreicons"] && w.count > 1) { restoreIcons(w[1]);
        } else if ([cmd isEqualToString:@"product-meta"] && w.count == 1) {
            io_registry_entry_t e=IORegistryEntryFromPath(kIOMainPortDefault,"IODeviceTree:/product");
            CFTypeRef value=e?IORegistryEntryCreateCFProperty(e,CFSTR("product-id"),kCFAllocatorDefault,0):NULL;
            BOOL data=value && CFGetTypeID(value)==CFDataGetTypeID();
            report(@"productmeta node_present=%d property_present=%d data_type=%d byte_count=%ld",e!=0,value!=NULL,data,data?(long)CFDataGetLength(value):0L);
            if(value)CFRelease(value);if(e)IOObjectRelease(e);
        } else if ([cmd isEqualToString:@"ioprop"] && w.count > 2) {
            // gest15 (rot2): one property of an IODeviceTree entry (the kernel publishes x910-fastrpc-stats/-text on /chosen): its bytes
            // as little-endian int32s and as text.
            io_registry_entry_t e = IORegistryEntryFromPath(kIOMainPortDefault, [NSString stringWithFormat:@"IODeviceTree:%@", w[1]].UTF8String);
            CFTypeRef v = e ? IORegistryEntryCreateCFProperty(e, (__bridge CFStringRef)w[2], kCFAllocatorDefault, 0) : NULL;
            if (e) IOObjectRelease(e);
            if (!v) report(@"ioprop %@ %@: none (entry %u)", w[1], w[2], e);
            else if (CFGetTypeID(v) == CFDataGetTypeID()) {
                NSData *d = (__bridge NSData *)v; const uint8_t *b = d.bytes; NSMutableString *ints = [NSMutableString string], *text = [NSMutableString string];
                for (NSUInteger i = 0; i + 4 <= d.length && i < 256; i += 4) [ints appendFormat:@" %d", *(const int32_t *)(b + i)];
                for (NSUInteger i = 0; i < d.length && i < 1024; i++) [text appendFormat:@"%c", (b[i] >= 32 && b[i] < 127) ? b[i] : '.'];
                report(@"ioprop %@ %@: %lu bytes ints%@ | text %@", w[1], w[2], (unsigned long)d.length, ints, text);
            } else report(@"ioprop %@ %@: %@", w[1], w[2], (__bridge id)v);
            if (v) CFRelease(v);
        } else if ([cmd isEqualToString:@"snaptest"]) { spawnReport(@"snaptest", @[@"--snaptest", w.count > 1 ? w[1] : @"all"]);
        } else if ([cmd isEqualToString:@"vtdec"] && w.count > 1) { spawnReport(@"vtdec", @[@"--vtdec", w[1], w.count > 2 ? w[2] : @"0", w.count > 3 ? w[3] : @"-1"]);
        } else if ([cmd isEqualToString:@"irismon"]) { irisMonitor(w.count > 1 ? [w[1] intValue] : 120); report(@"irismon started");
        } else if ([cmd isEqualToString:@"irisdec"] && w.count > 1) { spawnReport(@"irisdec", @[@"--irisdec", w[1], w.count > 2 ? w[2] : @"0", w.count > 3 ? w[3] : @"-1", w.count > 4 ? w[4] : @"0", w.count > 5 ? w[5] : @"0", w.count > 6 ? w[6] : @"1", w.count > 7 ? w[7] : @"1"]);
        } else if ([cmd isEqualToString:@"catest"] && w.count > 2) { ciTestFlag(w[1], w[2], "--catest");
        } else if ([cmd isEqualToString:@"catest"] && w.count > 1) { spawnReport(@"catest", @[@"--catest", w[1]]);
        } else if ([cmd isEqualToString:@"cibundle"]) { spawnReport(@"cibundle", @[@"--cibundle"]);
        } else if ([cmd isEqualToString:@"mtllib"] && w.count > 1) { spawnReport(@"mtllib", @[@"--mtllib", w[1]]);
        } else if ([cmd isEqualToString:@"gltest"]) { glTest();
        } else if ([cmd isEqualToString:@"sshot"] && w.count > 4) { spawnReport(@"sshot", @[@"--sshot", w[1], w[2], w[3], w[4]]);
        } else if ([cmd isEqualToString:@"sshotbg"] && w.count > 4) {
            // perf10: the same stackshots in the background, so the remote client can drive the device (app opens) meanwhile.
            NSArray *args = @[@"--sshot", w[1], w[2], w[3], w[4]];
            dispatch_async(dispatch_get_global_queue(0, 0), ^{ spawnReport(@"sshot", args); });
            report(@"sshotbg %@ started", w[1]);
        } else if ([cmd isEqualToString:@"sample"] && w.count > 4) { spawnReport(@"sample", @[@"--sample", w[1], w[2], w[3], w[4]]);
        } else if ([cmd isEqualToString:@"find"] && w.count > 3) { findName(w[1], w[2], [w[3] intValue]);
        } else if ([cmd isEqualToString:@"mtldev"] && w.count > 1) { spawnReport(@"mtldev", @[@"--mtldev", w[1]]);
        } else if ([cmd isEqualToString:@"devtest"] && w.count > 2) { spawnReport(@"devtest", @[@"--devtest", w[1], w[2]]);
        } else if ([cmd isEqualToString:@"pathinfo"] && w.count > 1) { pathInfo([line substringFromIndex:9]);
        } else if ([cmd isEqualToString:@"touchsender"] && w.count > 1) {
            gTouchSender = [w[1] isEqualToString:@"fixed"] ? 0x8000000817319375ULL : 0; report(@"touch sender -> %#llx", touchSender());
        } else if ([cmd isEqualToString:@"touchrot"] && w.count > 1) { gTouchRot = [w[1] intValue] & 3; report(@"touchrot %d", gTouchRot);
        } else if ([cmd isEqualToString:@"edge"] && w.count > 1) { gEdgeMask = [w[1] intValue] ? 0x800 : 0; report(@"edge mask %#x", gEdgeMask);
        } else if ([cmd isEqualToString:@"liftlag"] && w.count > 1) { gLiftLag = (unsigned)[w[1] intValue]; report(@"liftlag %u", gLiftLag);
        } else if ([cmd isEqualToString:@"drag"] && w.count > 6) {
            if (!gHid) gHid = loadHid();
            if (gHid) drag([w[1] floatValue], [w[2] floatValue], [w[3] floatValue], [w[4] floatValue], (unsigned)[w[5] intValue], (unsigned)[w[6] intValue]);
        } else if ([cmd isEqualToString:@"touchlog"] && w.count > 2) {
            // In its own thread: swipes and other commands run while it records.
            const unsigned seconds = (unsigned)[w[1] intValue]; NSString *path = w[2];
            [NSThread detachNewThreadWithBlock:^{ touchLog(seconds, path); }];
        } else if ([cmd isEqualToString:@"orientwait"] && w.count > 1) {
            // rot2: set the device orientation every 2 s until backboardd reports it (the first sets can land before
            // backboardd's HID orientation manager exists), for at most [s] seconds (default 120).
            void *h = dlopen("/System/Library/PrivateFrameworks/BackBoardServices.framework/BackBoardServices", RTLD_NOW);
            void (*setOrientation)(uint8_t) = h ? (void (*)(uint8_t))dlsym(h, "BKSHIDServicesSetDeviceOrientationForAutomation") : NULL;
            int (*getOrientation)(void) = h ? (int (*)(void))dlsym(h, "BKHIDServicesGetCurrentDeviceOrientation") : NULL;
            if (!setOrientation || !getOrientation) { report(@"orientwait: no symbol"); return true; }
            const int want = [w[1] intValue], most = w.count > 2 ? [w[2] intValue] : 120;
            int now = -1, tries = 0;
            for (CFAbsoluteTime t0 = CFAbsoluteTimeGetCurrent(); CFAbsoluteTimeGetCurrent() - t0 < most; ) {
                setOrientation((uint8_t)want); tries++; usleep(300000);
                if ((now = getOrientation()) == want) break;
                sleep(2);
            }
            report(@"orientwait %d -> now %d after %d tries", want, now, tries);
        } else if ([cmd isEqualToString:@"press"] && w.count > 3) {
            if (!gHid) gHid = loadHid();
            if (gHid) press([w[1] floatValue], [w[2] floatValue], (unsigned)[w[3] intValue]);
        } else if ([cmd isEqualToString:@"swipe"] && w.count > 5) {
            if (!gHid) gHid = loadHid();
            if (gHid) swipe([w[1] floatValue], [w[2] floatValue], [w[3] floatValue], [w[4] floatValue], (unsigned)[w[5] intValue]);
        } else if ([cmd isEqualToString:@"pinch"] && w.count == 6) {
            if (!gHid) gHid = loadHid();
            if (gHid) pinch([w[1] floatValue], [w[2] floatValue], [w[3] floatValue], [w[4] floatValue], [w[5] intValue]);
        } else if ([cmd isEqualToString:@"citest"] && w.count > 2) { ciTest(w[1], w[2]);
        } else if ([cmd isEqualToString:@"icontest"] && w.count > 1) { iconTest(w[1]);
        } else if ([cmd isEqualToString:@"envof"] && w.count > 1) { envOf(w[1]);
        } else if ([cmd isEqualToString:@"iokitdiag"] && w.count == 1) { iokitObserverRead();
        } else if ([cmd isEqualToString:@"sysctl"] && w.count > 1) { sysctlInt(w[1], w.count > 2 ? w[2] : nil);
        } else if ([cmd isEqualToString:@"regapps"]) { registerOwnerApps();
        } else if ([cmd isEqualToString:@"syncapps"]) { syncOwnerApps(w.count > 1); report(@"syncapps done");
        } else if ([cmd isEqualToString:@"iconls"]) { iconLs();
        } else if ([cmd isEqualToString:@"iconpurge"]) { iconPurge();
        } else if ([cmd isEqualToString:@"ssc"] && w.count > 2) { sscRun((unsigned)[w[1] intValue], [w[2] floatValue], w.count > 3 ? w[3] : @"accel", 0);
        } else if ([cmd isEqualToString:@"autorot"] && w.count > 1) { sscRun((unsigned)[w[1] intValue], w.count > 2 ? [w[2] floatValue] : 25.0f, @"accel", 1);
        } else if ([cmd isEqualToString:@"snapctx"]) { snapCtx(w.count > 1 ? (unsigned)[w[1] intValue] : 10);
        } else if ([cmd isEqualToString:@"autorotflip"] && w.count > 1) {
            gAutorotFlip = [w[1] intValue] & 3;
            [[NSString stringWithFormat:@"%d\n", gAutorotFlip] writeToFile:kAutorotFlipPath atomically:YES encoding:NSUTF8StringEncoding error:nil];
            report(@"autorotflip %d (saved)", gAutorotFlip);
        } else if ([cmd isEqualToString:@"hidaccel"] && w.count > 1) {   // gest24: the child in the background, its output in Logs/x910-hidaccel.log
            char me[PATH_MAX]; uint32_t n = sizeof me;
            if (!_NSGetExecutablePath(me, &n)) runBg(@[@"runbg", @"/private/var/mobile/Library/Logs/x910-hidaccel.log", [NSString stringWithUTF8String:me], @"--hidaccel", w[1]]);
        } else if ([cmd isEqualToString:@"cmaccel"] && w.count > 1) { spawnReport(@"cmaccel", @[@"--cmaccel", w[1]]);
        } else if ([cmd isEqualToString:@"lsdir"] && w.count > 1) { lsDir(w[1], w.count > 2 ? w[2] : @"");
        } else if ([cmd isEqualToString:@"enablejob"] && w.count > 1) { enableLaunchdJob(w[1]);
        } else if ([cmd isEqualToString:@"disablejob"] && w.count > 1) { disableLaunchdJob(w[1]);
        } else if ([cmd isEqualToString:@"jobs"]) { listJobs(w.count > 1 ? w[1] : @"");
        } else if ([cmd isEqualToString:@"ioclass"] && w.count > 1) { ioClass(w[1]);
        } else if ([cmd isEqualToString:@"ioopen"] && w.count > 1) { ioOpen(w[1], w.count > 2 ? (uint32_t)[w[2] intValue] : 0);
        } else if ([cmd isEqualToString:@"machlookup"] && w.count > 1) { machLookup(w[1]);
        } else if ([cmd isEqualToString:@"kctest"] && w.count > 1) { kcTest(w[1]);
        } else if ([cmd isEqualToString:@"mg"] && w.count > 1) { mgProbe([w subarrayWithRange:NSMakeRange(1, w.count - 1)]);
        } else if ([cmd isEqualToString:@"public-net"] && w.count == 1) { publicNetworkProbe();
        } else if ([cmd isEqualToString:@"public-proxy"] && w.count == 1) { publicProxyProbe();
        } else if ([cmd isEqualToString:@"public-net-renew"] && w.count == 1) { publicNetworkRenew();
        } else if ([cmd isEqualToString:@"https"] && w.count > 1) { httpsProbe(w[1]);
        } else if ([cmd isEqualToString:@"urlapps"] && w.count > 1) {
            id ws = [NSClassFromString(@"LSApplicationWorkspace") performSelector:NSSelectorFromString(@"defaultWorkspace")];
            NSArray *apps = [ws performSelector:NSSelectorFromString(@"applicationsAvailableForOpeningURL:") withObject:[NSURL URLWithString:w[1]]];
            NSMutableString *o = [NSMutableString string];
            for (id a in apps) [o appendFormat:@" %@", [a performSelector:NSSelectorFromString(@"bundleIdentifier")]];
            report(@"urlapps %@ ->%@ (%lu)", w[1], o, (unsigned long)apps.count);
        } else if ([cmd isEqualToString:@"logstore"] && w.count > 2) { logStore([w[1] intValue], w[2], w.count > 3 ? [w[3] intValue] : 200, w.count > 4 ? w[4] : nil);
        } else if ([cmd isEqualToString:@"bgdl"] && w.count > 1) { bgDownload(w[1], w.count > 2 ? [w[2] intValue] : 40, w.count > 3);
        } else if ([cmd isEqualToString:@"objcls"] && w.count > 2) { objcClasses(w[1], w[2]);
        } else if ([cmd isEqualToString:@"anisette"]) { anisetteProbe(w.count > 1 && [w[1] isEqualToString:@"provision"]);
        } else if ([cmd isEqualToString:@"autorotturn"] && w.count > 1) {
            gAutorotTurn = [w[1] intValue] & 3;
            [[NSString stringWithFormat:@"%d\n", gAutorotTurn] writeToFile:kAutorotTurnPath atomically:YES encoding:NSUTF8StringEncoding error:nil];
            report(@"autorotturn %d (saved)", gAutorotTurn);
        } else if ([cmd isEqualToString:@"runbg"] && w.count > 2) { runBg(w);
        } else if ([cmd isEqualToString:@"filetail"] && w.count > 1) { fileTail(w[1], w.count > 2 ? (unsigned)[w[2] intValue] : 0);
        } else if ([cmd isEqualToString:@"acct-status"]) { acctStatusReport();
        } else if ([cmd isEqualToString:@"autorot-status"]) { autorotStatusReport();
        } else report(@"unknown: %@", line);
    return true;
}

// remote1 (owner's idea, 2026-11-07): control from the Mac over Wi-Fi once iPadOS is up. Only with etc/x910/remote (a random token made on
// the Mac, never in the report): TCP 7910; the first line must be the token; then each line is a script command (its report lines come
// back, then "END"), or "cat <path>" ("OK <bytes>" + the bytes), "ls <path>", "ip", "quit". One client at a time.
static NSString *ipList(void) {
    struct ifaddrs *ifs = NULL; NSMutableArray *a = [NSMutableArray array];
    if (!getifaddrs(&ifs)) {
        for (struct ifaddrs *i = ifs; i; i = i->ifa_next)
            if (i->ifa_addr && i->ifa_addr->sa_family == AF_INET && strcmp(i->ifa_name, "lo0")) {
                char b[INET_ADDRSTRLEN]; inet_ntop(AF_INET, &((struct sockaddr_in *)i->ifa_addr)->sin_addr, b, sizeof b);
                [a addObject:[NSString stringWithFormat:@"%s=%s", i->ifa_name, b]];
            }
        freeifaddrs(ifs);
    }
    return a.count ? [a componentsJoinedByString:@" "] : @"none";
}
static void sendAll(int fd, const void *p, size_t n) { const char *c = p; while (n) { ssize_t w = write(fd, c, n); if (w <= 0) return; c += w; n -= (size_t)w; } }
static void sendText(int fd, NSString *t) { NSData *d = [t dataUsingEncoding:NSUTF8StringEncoding]; sendAll(fd, d.bytes, d.length); }
static void acctStatusReport(void) {
    @autoreleasepool {
        dlopen("/System/Library/Frameworks/Accounts.framework/Accounts", RTLD_NOW);
        dlopen("/System/Library/PrivateFrameworks/AppleMediaServices.framework/AppleMediaServices", RTLD_NOW);
        Class acCls = NSClassFromString(@"ACAccountStore");
        if (!acCls) { report(@"acct-status: ACAccountStore missing"); return; }
        id store = [[acCls alloc] init];
        NSMutableArray *parts = [NSMutableArray array];
        for (NSString *tid in @[@"com.apple.account.AppleAccount", @"com.apple.account.iTunesStore", @"com.apple.account.idms"]) {
            id at = ((id (*)(id, SEL, id))objc_msgSend)(store, sel_registerName("accountTypeWithAccountTypeIdentifier:"), tid);
            NSArray *accts = at ? ((id (*)(id, SEL, id))objc_msgSend)(store, sel_registerName("accountsWithAccountType:"), at) : nil;
            unsigned activeCnt = 0;
            unsigned nonLocalCnt = 0;
            NSString *sf = @"-";
            for (id a in accts ?: @[]) {
                BOOL isLocal = [a respondsToSelector:sel_registerName("ams_isLocalAccount")]
                    ? ((BOOL (*)(id, SEL))objc_msgSend)(a, sel_registerName("ams_isLocalAccount")) : NO;
                if (!isLocal) nonLocalCnt++;
                BOOL act = [a respondsToSelector:sel_registerName("isActive")]
                    ? ((BOOL (*)(id, SEL))objc_msgSend)(a, sel_registerName("isActive")) : NO;
                if (act && !isLocal) activeCnt++;
                if (!isLocal && [sf isEqualToString:@"-"] && [a respondsToSelector:sel_registerName("ams_storefront")]) {
                    id s = ((id (*)(id, SEL))objc_msgSend)(a, sel_registerName("ams_storefront"));
                    if ([s isKindOfClass:NSString.class] && [(NSString *)s length] > 0) sf = s;
                }
            }
            NSString *shortTid = [[tid componentsSeparatedByString:@"."] lastObject] ?: tid;
            [parts addObject:[NSString stringWithFormat:@"%@:total=%lu,nonlocal=%u,active=%u,sf=%@",
                              shortTid, (unsigned long)accts.count, nonLocalCnt, activeCnt, sf]];
        }
        // Also check active iTunes account via AMS helper if available
        BOOL amsActivePresent = NO;
        NSString *amsSf = @"-";
        if ([store respondsToSelector:sel_registerName("ams_activeiTunesAccount")]) {
            id a = ((id (*)(id, SEL))objc_msgSend)(store, sel_registerName("ams_activeiTunesAccount"));
            if (a) {
                amsActivePresent = YES;
                if ([a respondsToSelector:sel_registerName("ams_storefront")]) {
                    id s = ((id (*)(id, SEL))objc_msgSend)(a, sel_registerName("ams_storefront"));
                    if ([s isKindOfClass:NSString.class] && [(NSString *)s length] > 0) amsSf = s;
                }
            }
        }
        report(@"acct-status %@ | ams_active=%d ams_sf=%@", [parts componentsJoinedByString:@" ; "], amsActivePresent, amsSf);
    }
}

static void autorotStatusReport(void) {
    @autoreleasepool {
        void *h = dlopen("/System/Library/PrivateFrameworks/BackBoardServices.framework/BackBoardServices", RTLD_NOW);
        int (*getOrientation)(void) = h ? (int (*)(void))dlsym(h, "BKHIDServicesGetCurrentDeviceOrientation") : NULL;
        int curOrient = getOrientation ? getOrientation() : -1;
        int mib[8]; size_t n = 8;
        BOOL hasSsc = (sysctlnametomib("kern.x910_ssc", mib, &n) == 0);
        report(@"autorot-status gAutorot=%d orient=%d ssc=%d flip=%d turn=%d hidSent=%u hidAsked=%u",
               (int)gAutorot, curOrient, hasSsc ? 1 : 0, (int)gAutorotFlip, (int)gAutorotTurn, gHidSent, gHidAsked);
        alive(@"hexagonrpcd");
        alive(@"locationd");
        fileTail(@"/private/var/mobile/Library/Logs/x910-helper.out", 1800);
        fileTail(@"/private/var/mobile/Library/Logs/x910-rpcd.log", 800);
    }
}

static NSString *matchProcsSubstr(NSArray<NSString *> *needles) {
    int mib[3] = {CTL_KERN, KERN_PROC, KERN_PROC_ALL}; size_t len = 0;
    if (sysctl(mib, 3, NULL, &len, NULL, 0)) return @"none";
    len += 32 * sizeof(struct kinfo_proc);
    struct kinfo_proc *procs = malloc(len);
    if (!procs || sysctl(mib, 3, procs, &len, NULL, 0)) { free(procs); return @"none"; }
    NSMutableArray *hits = [NSMutableArray array];
    for (size_t i = 0; i < len / sizeof(struct kinfo_proc); ++i) {
        NSString *comm = [NSString stringWithUTF8String:procs[i].kp_proc.p_comm];
        for (NSString *n in needles) {
            if ([comm rangeOfString:n options:NSCaseInsensitiveSearch].location != NSNotFound) {
                [hits addObject:[NSString stringWithFormat:@"%@:%d", comm, procs[i].kp_proc.p_pid]];
                break;
            }
        }
    }
    free(procs);
    return hits.count ? [hits componentsJoinedByString:@","] : @"none";
}

static void akSigninEphemeral(int c, FILE *in, NSInteger serviceType) {
    char *uBuf = NULL, *pBuf = NULL; size_t uCap = 0, pCap = 0;
    ssize_t uGot = getline(&uBuf, &uCap, in);
    ssize_t pGot = getline(&pBuf, &pCap, in);
    if (uGot <= 0 || pGot <= 0) {
        if (uBuf) { memset(uBuf, 0, uCap); free(uBuf); }
        if (pBuf) { memset(pBuf, 0, pCap); free(pBuf); }
        sendText(c, @"AK_SIGNIN_RESULT status=bad_input\nEND\n");
        return;
    }
    NSString *email = [[[NSString alloc] initWithBytes:uBuf length:(NSUInteger)uGot encoding:NSUTF8StringEncoding]
                       stringByTrimmingCharactersInSet:[NSCharacterSet newlineCharacterSet]];
    NSString *pwd = [[[NSString alloc] initWithBytes:pBuf length:(NSUInteger)pGot encoding:NSUTF8StringEncoding]
                     stringByTrimmingCharactersInSet:[NSCharacterSet newlineCharacterSet]];
    memset(uBuf, 0, uCap); free(uBuf);
    memset(pBuf, 0, pCap); free(pBuf);

    dlopen("/System/Library/PrivateFrameworks/AuthKit.framework/AuthKit", RTLD_NOW);
    Class ctxCls = NSClassFromString(@"AKAppleIDAuthenticationContext");
    Class ctrlCls = NSClassFromString(@"AKAppleIDAuthenticationController");
    if (!ctxCls || !ctrlCls) {
        sendText(c, @"AK_SIGNIN_RESULT status=class_missing\nEND\n");
        return;
    }
    id ctx = [[ctxCls alloc] init];
    id ctrl = [[ctrlCls alloc] init];
    if ([ctx respondsToSelector:sel_registerName("setUsername:")])
        ((void (*)(id, SEL, id))objc_msgSend)(ctx, sel_registerName("setUsername:"), email);
    if ([ctx respondsToSelector:sel_registerName("_setPassword:")]) {
        ((void (*)(id, SEL, id))objc_msgSend)(ctx, sel_registerName("_setPassword:"), pwd);
    } else {
        @try { [ctx setValue:pwd forKey:@"_password"]; } @catch (NSException *e) {}
    }
    if ([ctx respondsToSelector:sel_registerName("setIsUsernameEditable:")])
        ((void (*)(id, SEL, BOOL))objc_msgSend)(ctx, sel_registerName("setIsUsernameEditable:"), NO);
    if (serviceType > 0 && [ctx respondsToSelector:sel_registerName("setServiceType:")])
        ((void (*)(id, SEL, NSInteger))objc_msgSend)(ctx, sel_registerName("setServiceType:"), serviceType);
    if ([ctx respondsToSelector:sel_registerName("setAuthenticationType:")])
        ((void (*)(id, SEL, NSUInteger))objc_msgSend)(ctx, sel_registerName("setAuthenticationType:"), 2);

    dispatch_semaphore_t sem = dispatch_semaphore_create(0);
    __block NSString *resultLine = nil;
    void (^done)(NSDictionary *, NSError *) = ^(NSDictionary *res, NSError *err) {
        if (err) {
            NSError *u = [err.userInfo[NSUnderlyingErrorKey] isKindOfClass:NSError.class] ? err.userInfo[NSUnderlyingErrorKey] : nil;
            resultLine = [NSString stringWithFormat:@"AK_SIGNIN_RESULT status=error domain=%@ code=%ld underlying=%@:%ld\n",
                          err.domain ?: @"nil", (long)err.code, u.domain ?: @"none", (long)(u ? u.code : 0)];
        } else {
            resultLine = [NSString stringWithFormat:@"AK_SIGNIN_RESULT status=authenticated count=%lu\n", (unsigned long)res.count];
        }
        dispatch_semaphore_signal(sem);
    };
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        ((void (*)(id, SEL, id, id))objc_msgSend)(ctrl, sel_registerName("authenticateWithContext:completion:"), ctx, done);
    });
    long waited = dispatch_semaphore_wait(sem, dispatch_time(DISPATCH_TIME_NOW, 22LL * NSEC_PER_SEC));
    if (waited == 0 && resultLine) {
        sendText(c, [resultLine stringByAppendingString:@"END\n"]);
    } else {
        NSString *alerts = matchProcsSubstr(@[@"AKSecondFactor", @"AKAppSSO", @"AuthKit", @"UserNotification"]);
        sendText(c, [NSString stringWithFormat:@"AK_SIGNIN_RESULT status=pending_2fa_or_ui alerts=%@\nEND\n", alerts]);
    }
}

static void hidSendKey(IOHIDEventRef (*createKey)(CFAllocatorRef, uint64_t, uint32_t, uint32_t, Boolean, uint32_t),
                       uint32_t usage, uint32_t modUsage) {
    if (modUsage) {
        IOHIDEventRef md = createKey(kCFAllocatorDefault, mach_absolute_time(), 0x07, modUsage, true, 0);
        if (md) { if (pSetSenderID) pSetSenderID(md, 0x8000000817319376ULL); pDispatchEvent(gClient, md); CFRelease(md); }
        usleep(20000);
    }
    for (int down = 1; down >= 0; --down) {
        IOHIDEventRef e = createKey(kCFAllocatorDefault, mach_absolute_time(), 0x07, usage, (Boolean)down, 0);
        if (e) { if (pSetSenderID) pSetSenderID(e, 0x8000000817319376ULL); pDispatchEvent(gClient, e); CFRelease(e); }
        usleep(25000);
    }
    if (modUsage) {
        IOHIDEventRef mu = createKey(kCFAllocatorDefault, mach_absolute_time(), 0x07, modUsage, false, 0);
        if (mu) { if (pSetSenderID) pSetSenderID(mu, 0x8000000817319376ULL); pDispatchEvent(gClient, mu); CFRelease(mu); }
        usleep(20000);
    }
}

static void hidTypeEphemeral(int c, FILE *in, BOOL spanishLayout) {
    char *tBuf = NULL; size_t tCap = 0;
    ssize_t got = getline(&tBuf, &tCap, in);
    if (got <= 0) {
        if (tBuf) { memset(tBuf, 0, tCap); free(tBuf); }
        sendText(c, @"HIDTYPE_RESULT ok=0\nEND\n");
        return;
    }
    while (got > 0 && (tBuf[got - 1] == '\n' || tBuf[got - 1] == '\r')) tBuf[--got] = '\0';
    if (!loadHid() || !ensureClient()) {
        memset(tBuf, 0, tCap); free(tBuf);
        sendText(c, @"HIDTYPE_RESULT ok=0 err=no_hid\nEND\n");
        return;
    }
    void *h = dlopen("/System/Library/Frameworks/IOKit.framework/IOKit", RTLD_NOW);
    IOHIDEventRef (*createKey)(CFAllocatorRef, uint64_t, uint32_t, uint32_t, Boolean, uint32_t) =
        h ? (IOHIDEventRef (*)(CFAllocatorRef, uint64_t, uint32_t, uint32_t, Boolean, uint32_t))dlsym(h, "IOHIDEventCreateKeyboardEvent") : NULL;
    if (!createKey) {
        memset(tBuf, 0, tCap); free(tBuf);
        sendText(c, @"HIDTYPE_RESULT ok=0 err=no_sym\nEND\n");
        return;
    }
    unsigned sent = 0;
    for (ssize_t i = 0; i < got; ++i) {
        unsigned char ch = (unsigned char)tBuf[i];
        uint32_t usage = 0, mod = 0;
        if (ch >= 'a' && ch <= 'z') { usage = 0x04 + (ch - 'a'); }
        else if (ch >= 'A' && ch <= 'Z') { usage = 0x04 + (ch - 'A'); mod = 0xE1; }
        else if (ch >= '1' && ch <= '9') { usage = 0x1E + (ch - '1'); }
        else if (ch == '0') { usage = 0x27; }
        else if (ch == '.') { usage = 0x37; }
        else if (ch == '-') { usage = spanishLayout ? 0x38 : 0x2D; }
        else if (ch == '_') { usage = spanishLayout ? 0x38 : 0x2D; mod = 0xE1; }
        else if (ch == '@') { usage = 0x1F; mod = spanishLayout ? 0xE6 : 0xE1; }
        else if (ch == '\t') { usage = 0x2B; }
        else if (ch == '\\' && i + 1 < got && tBuf[i + 1] == 'n') { usage = 0x28; ++i; }
        if (usage) { hidSendKey(createKey, usage, mod); ++sent; }
    }
    memset(tBuf, 0, tCap); free(tBuf);
    sendText(c, [NSString stringWithFormat:@"HIDTYPE_RESULT ok=1 sent=%u\nEND\n", sent]);
}

#include <os/lock.h>

typedef struct {
    char proc[32];
    char action[32];
    uint64_t itemID;
    NSInteger svc;
    char *uBuf;
    size_t uCap;
    char *pBuf;
    size_t pCap;
    bool pending;
} X910InAppQueue;

static os_unfair_lock gInAppLock = OS_UNFAIR_LOCK_INIT;
static X910InAppQueue gInAppQ = {};

static void inAppQueueClearLocked(void) {
    if (gInAppQ.uBuf) { memset(gInAppQ.uBuf, 0, gInAppQ.uCap); free(gInAppQ.uBuf); gInAppQ.uBuf = NULL; gInAppQ.uCap = 0; }
    if (gInAppQ.pBuf) { memset(gInAppQ.pBuf, 0, gInAppQ.pCap); free(gInAppQ.pBuf); gInAppQ.pBuf = NULL; gInAppQ.pCap = 0; }
    memset(gInAppQ.proc, 0, sizeof(gInAppQ.proc));
    memset(gInAppQ.action, 0, sizeof(gInAppQ.action));
    gInAppQ.itemID = 0;
    gInAppQ.svc = 0;
    gInAppQ.pending = false;
}

static void inAppActionQueue(int c, NSString *procName, NSString *actionName, uint64_t itemID) {
    if (!procName.length || !actionName.length) {
        sendText(c, @"INAPP_ACTION ok=0\nEND\n");
        return;
    }
    os_unfair_lock_lock(&gInAppLock);
    inAppQueueClearLocked();
    strlcpy(gInAppQ.proc, procName.UTF8String, sizeof(gInAppQ.proc));
    strlcpy(gInAppQ.action, actionName.UTF8String, sizeof(gInAppQ.action));
    gInAppQ.itemID = itemID;
    gInAppQ.pending = true;
    os_unfair_lock_unlock(&gInAppLock);
    sendText(c, [NSString stringWithFormat:@"INAPP_ACTION ok=1 proc=%@ action=%@ item=%llu\nEND\n", procName, actionName, (unsigned long long)itemID]);
}

static void inAppSigninQueue(int c, FILE *in, NSString *procName, NSInteger svc) {
    char *uBuf = NULL, *pBuf = NULL; size_t uCap = 0, pCap = 0;
    ssize_t uGot = getline(&uBuf, &uCap, in);
    ssize_t pGot = getline(&pBuf, &pCap, in);
    if (uGot <= 0 || pGot <= 0 || !procName.length) {
        if (uBuf) { memset(uBuf, 0, uCap); free(uBuf); }
        if (pBuf) { memset(pBuf, 0, pCap); free(pBuf); }
        sendText(c, @"INAPP_QUEUED ok=0\nEND\n");
        return;
    }
    while (uGot > 0 && (uBuf[uGot - 1] == '\n' || uBuf[uGot - 1] == '\r')) uBuf[--uGot] = '\0';
    while (pGot > 0 && (pBuf[pGot - 1] == '\n' || pBuf[pGot - 1] == '\r')) pBuf[--pGot] = '\0';
    os_unfair_lock_lock(&gInAppLock);
    inAppQueueClearLocked();
    strlcpy(gInAppQ.proc, procName.UTF8String, sizeof(gInAppQ.proc));
    gInAppQ.svc = svc;
    gInAppQ.uBuf = uBuf; gInAppQ.uCap = uCap;
    gInAppQ.pBuf = pBuf; gInAppQ.pCap = pCap;
    gInAppQ.pending = true;
    os_unfair_lock_unlock(&gInAppLock);
    sendText(c, @"INAPP_QUEUED ok=1\nEND\n");
}

static void fetchAnisettedDiag(int c, BOOL clearAfter) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) { sendText(c, @"{\"ok\":false,\"error\":\"socket\"}\nEND\n"); return; }
    struct timeval tv = {5, 0};
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
    struct sockaddr_in a = {};
    a.sin_len = sizeof(a); a.sin_family = AF_INET;
    a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    a.sin_port = htons(6969);
    if (connect(fd, (struct sockaddr *)&a, sizeof(a)) != 0) {
        close(fd);
        sendText(c, @"{\"ok\":false,\"error\":\"connect\"}\nEND\n");
        return;
    }
    const char *req = clearAfter
        ? "GET /diag?clear=1 HTTP/1.1\r\nHost: 127.0.0.1:6969\r\nConnection: close\r\n\r\n"
        : "GET /diag HTTP/1.1\r\nHost: 127.0.0.1:6969\r\nConnection: close\r\n\r\n";
    (void)send(fd, req, strlen(req), 0);
    NSMutableData *resp = [NSMutableData data];
    char buf[2048]; ssize_t n;
    while ((n = recv(fd, buf, sizeof(buf), 0)) > 0 && resp.length < 131072) {
        [resp appendBytes:buf length:(NSUInteger)n];
    }
    close(fd);
    NSData *sep = [@"\r\n\r\n" dataUsingEncoding:NSASCIIStringEncoding];
    NSRange r = [resp rangeOfData:sep options:0 range:NSMakeRange(0, resp.length)];
    NSData *body = (r.location != NSNotFound)
        ? [resp subdataWithRange:NSMakeRange(NSMaxRange(r), resp.length - NSMaxRange(r))]
        : nil;
    NSString *bodyStr = body.length ? [[NSString alloc] initWithData:body encoding:NSUTF8StringEncoding] : nil;
    sendText(c, [(bodyStr ?: @"{\"ok\":false,\"error\":\"empty\"}") stringByAppendingString:@"\nEND\n"]);
}

static void handleInAppPollClient(int fd) {
    struct timeval tv = {3, 0};
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
    char req[512] = {};
    ssize_t n = recv(fd, req, sizeof(req) - 1, 0);
    if (n <= 0) { close(fd); return; }
    char wantProc[32] = {};
    const char *p = strstr(req, "proc=");
    if (p) {
        p += 5;
        size_t i = 0;
        while (i < sizeof(wantProc) - 1 && p[i] && p[i] != ' ' && p[i] != '&' && p[i] != '\r' && p[i] != '\n') {
            wantProc[i] = p[i];
            ++i;
        }
        wantProc[i] = '\0';
    }
    NSData *json = nil;
    os_unfair_lock_lock(&gInAppLock);
    if (gInAppQ.pending && wantProc[0] && strcmp(gInAppQ.proc, wantProc) == 0 && gInAppQ.action[0] != '\0') {
        NSString *actStr = [NSString stringWithUTF8String:gInAppQ.action] ?: @"";
        uint64_t itemID = gInAppQ.itemID;
        inAppQueueClearLocked();
        os_unfair_lock_unlock(&gInAppLock);
        json = [NSJSONSerialization dataWithJSONObject:@{@"pending": @YES, @"action": actStr, @"item_id": @(itemID)} options:0 error:nil];
    } else if (gInAppQ.pending && wantProc[0] && strcmp(gInAppQ.proc, wantProc) == 0 && gInAppQ.uBuf && gInAppQ.pBuf) {
        NSString *uStr = [NSString stringWithUTF8String:gInAppQ.uBuf] ?: @"";
        NSString *pStr = [NSString stringWithUTF8String:gInAppQ.pBuf] ?: @"";
        NSInteger svc = gInAppQ.svc;
        inAppQueueClearLocked();
        os_unfair_lock_unlock(&gInAppLock);
        json = [NSJSONSerialization dataWithJSONObject:@{@"pending": @YES, @"service_type": @(svc), @"u": uStr, @"p": pStr} options:0 error:nil];
    } else {
        os_unfair_lock_unlock(&gInAppLock);
        json = [@"{\"pending\":false}" dataUsingEncoding:NSUTF8StringEncoding];
    }
    if (!json) json = [@"{\"pending\":false}" dataUsingEncoding:NSUTF8StringEncoding];
    char hdr[192];
    int hl = snprintf(hdr, sizeof(hdr),
                      "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %lu\r\nConnection: close\r\n\r\n",
                      (unsigned long)json.length);
    (void)send(fd, hdr, (size_t)hl, 0);
    if (json.length) (void)send(fd, json.bytes, json.length, 0);
    close(fd);
}

static void remoteClient(int c, NSString *token) {
    FILE *in = fdopen(dup(c), "r");
    if (!in) return;
    char *buf = NULL; size_t cap = 0; ssize_t got;
    bool authed = false;
    while ((got = getline(&buf, &cap, in)) > 0) {
        NSString *line = [[[NSString alloc] initWithBytes:buf length:(NSUInteger)got encoding:NSUTF8StringEncoding]
                          stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
        if (!authed) {
            if (line.length != token.length || ![line isEqualToString:token]) { sendText(c, @"DENIED\n"); report(@"remote: denied a client"); break; }
            authed = true; sendText(c, [NSString stringWithFormat:@"X910 remote ready %@\n", ipList()]); report(@"remote: client authenticated");
            continue;
        }
        if (!line.length) continue;
        if ([line isEqualToString:@"quit"]) break;
        @autoreleasepool {
            if ([line hasPrefix:@"ak-signin-ephemeral"]) {
                NSArray<NSString *> *parts = [line componentsSeparatedByCharactersInSet:[NSCharacterSet whitespaceCharacterSet]];
                NSInteger svc = (parts.count > 1) ? [parts[1] integerValue] : 2;
                akSigninEphemeral(c, in, svc);
            } else if ([line hasPrefix:@"inapp-signin-ephemeral"]) {
                NSArray<NSString *> *parts = [line componentsSeparatedByCharactersInSet:[NSCharacterSet whitespaceCharacterSet]];
                NSString *proc = (parts.count > 1) ? parts[1] : @"AppStore";
                NSInteger svc = (parts.count > 2) ? [parts[2] integerValue] : 2;
                inAppSigninQueue(c, in, proc, svc);
            } else if ([line hasPrefix:@"inapp-action "]) {
                NSArray<NSString *> *parts = [line componentsSeparatedByCharactersInSet:[NSCharacterSet whitespaceCharacterSet]];
                NSString *proc = (parts.count > 1) ? parts[1] : @"AppStore";
                NSString *act = (parts.count > 2) ? parts[2] : @"";
                uint64_t itemID = (parts.count > 3) ? strtoull(parts[3].UTF8String, NULL, 10) : 0ULL;
                inAppActionQueue(c, proc, act, itemID);
            } else if ([line isEqualToString:@"anidiag"]) {
                fetchAnisettedDiag(c, NO);
            } else if ([line isEqualToString:@"anidiag-clear"]) {
                fetchAnisettedDiag(c, YES);
            } else if ([line hasPrefix:@"hidtype-ephemeral"]) {
                BOOL isEs = ([line rangeOfString:@"es"].location != NSNotFound);
                hidTypeEphemeral(c, in, isEs);
            } else if ([line hasPrefix:@"cat "]) {
                NSData *d = [NSData dataWithContentsOfFile:[line substringFromIndex:4] options:NSDataReadingMappedAlways error:nil];
                if (d && d.length <= 256u * 1024 * 1024) { sendText(c, [NSString stringWithFormat:@"OK %lu\n", (unsigned long)d.length]); sendAll(c, d.bytes, d.length); }
                else sendText(c, @"ERR cannot read\n");
            } else if ([line hasPrefix:@"ls "]) {
                NSString *dir = [line substringFromIndex:3]; NSMutableString *out = [NSMutableString string];
                for (NSString *n in [[NSFileManager defaultManager] contentsOfDirectoryAtPath:dir error:nil] ?: @[]) {
                    NSDictionary *at = [[NSFileManager defaultManager] attributesOfItemAtPath:[dir stringByAppendingPathComponent:n] error:nil];
                    [out appendFormat:@"%@ %@ %@\n", at.fileType == NSFileTypeDirectory ? @"d" : @"-", at[NSFileSize] ?: @0, n];
                }
                [out appendString:@"END\n"]; sendText(c, out);
            } else if ([line isEqualToString:@"ip"]) {
                sendText(c, [ipList() stringByAppendingString:@"\nEND\n"]);
            } else {
                @synchronized (gReport) { gRemoteFd = c; }
                runLine(line);
                @synchronized (gReport) { gRemoteFd = -1; }
                sendText(c, @"END\n");
            }
        }
    }
    free(buf); fclose(in);
}
static bool startRemote(void) {
    NSString *token = [[NSString stringWithContentsOfFile:@"/private/var/ngpu/etc/x910/remote" encoding:NSUTF8StringEncoding error:nil]
                       stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    if (token.length < 16) return false;
    // night11: a second listener (7911) that only reboots, on its own thread: the main remote serves one client at a time and a
    // command stuck in a system call (waitready against a hung SpringBoard) left the tablet at the Apple logo for the 4 h of the
    // use menu's watchdog pings. Protocol: the token line, then the line "reboot".
    dispatch_async(dispatch_queue_create("x910.rescue", DISPATCH_QUEUE_SERIAL), ^{
        int s = socket(AF_INET, SOCK_STREAM, 0); int one = 1;
        setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
        struct sockaddr_in a = {0}; a.sin_len = sizeof a; a.sin_family = AF_INET; a.sin_port = htons(7911); a.sin_addr.s_addr = htonl(INADDR_ANY);
        if (s < 0 || bind(s, (struct sockaddr *)&a, sizeof a) || listen(s, 2)) { if (s >= 0) close(s); return; }
        for (;;) {
            int c = accept(s, NULL, NULL);
            if (c < 0) { if (errno != EINTR) sleep(1); continue; }
            struct timeval tv = {10, 0}; setsockopt(c, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
            char buf[512] = {0}; size_t n = 0; ssize_t got;
            while (n < sizeof buf - 1 && (got = read(c, buf + n, sizeof buf - 1 - n)) > 0) { n += (size_t)got; if (strstr(buf, "reboot")) break; }
            NSArray<NSString *> *lines = [@(buf) componentsSeparatedByCharactersInSet:[NSCharacterSet newlineCharacterSet]];
            const bool ok = lines.count >= 2 && [[lines[0] stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceCharacterSet]] isEqualToString:token] &&
                [[lines[1] stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceCharacterSet]] isEqualToString:@"reboot"];
            (void)write(c, ok ? "REBOOTING\n" : "DENIED\n", ok ? 10 : 7);
            close(c);
            if (ok) { sync(); usleep(300000); if (reboot(0x404) != 0) reboot(0); }
        }
    });
    dispatch_async(dispatch_queue_create("x910.remote", DISPATCH_QUEUE_SERIAL), ^{
        int s = socket(AF_INET, SOCK_STREAM, 0); int one = 1;
        setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
        struct sockaddr_in a = {0}; a.sin_len = sizeof a; a.sin_family = AF_INET; a.sin_port = htons(7910); a.sin_addr.s_addr = htonl(INADDR_ANY);
        if (s < 0 || bind(s, (struct sockaddr *)&a, sizeof a) || listen(s, 16)) { report(@"remote: socket/bind/listen errno %d", errno); if (s >= 0) close(s); return; }
        report(@"remote: listening on 7910 (%@)", ipList());
        for (;;) {
            int c = accept(s, NULL, NULL);
            if (c < 0) { if (errno != EINTR) sleep(1); continue; }
            int on = 1;
            setsockopt(c, SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof on);
            setsockopt(c, SOL_SOCKET, SO_KEEPALIVE, &on, sizeof on);
            struct timeval tv = {15, 0};
            setsockopt(c, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
            setsockopt(c, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);
            remoteClient(c, token);
            close(c);
        }
    });
    if (bootArgHas("x910-loader-misc=1")) {
        dispatch_async(dispatch_queue_create("x910.inappq", DISPATCH_QUEUE_SERIAL), ^{
            int s = socket(AF_INET, SOCK_STREAM, 0); int one = 1;
            setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
            struct sockaddr_in a = {0}; a.sin_len = sizeof a; a.sin_family = AF_INET;
            a.sin_port = htons(7912); a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
            if (s < 0 || bind(s, (struct sockaddr *)&a, sizeof a) || listen(s, 8)) { if (s >= 0) close(s); return; }
            for (;;) {
                int c = accept(s, NULL, NULL);
                if (c < 0) { if (errno != EINTR) sleep(1); continue; }
                int on = 1; setsockopt(c, SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof on);
                @autoreleasepool { handleInAppPollClient(c); }
            }
        });
    }
    return true;
}

// X910 2026-11-09: the memorystatus freezer (vm.freeze_enabled) froze AppStore at 209 s (perf22) and 216 s (perf24), and the system
// froze 1-2 s after each: apps stayed "pending", the render server got no more work, the network went later. It writes frozen apps to
// swap on the Data volume. Off at every start, as root, before any app goes to the background; `sysctl NAME [VALUE]` reads or sets one.
// Reads only the own-port diagnostic node. No arbitrary sysctl names or writes.
static void iokitObserverRead(void) {
    const size_t cap = 512 * 1024;
    char *buf = calloc(cap, 1);
    if (!buf) { report(@"iokitdiag allocation failed"); return; }
    size_t length = cap;
    int rc = sysctlbyname("kern.x910_iokit_observer", buf, &length, NULL, 0);
    if (rc || length == 0 || length > cap || buf[length - 1] != 0) {
        report(@"iokitdiag unavailable rc=%d errno=%d", rc, rc ? errno : 0);
    } else {
        NSString *text = [[NSString alloc] initWithBytes:buf length:length-1 encoding:NSUTF8StringEncoding];
        if (!text) { report(@"iokitdiag invalid response"); }
        else for (NSString *line in [text componentsSeparatedByString:@"\n"]) {
            if (line.length) { report(@"iokitdiag %@", line); }
        }
    }
    free(buf);
}

static void sysctlInt(NSString *name, NSString *value) {
    int old = -1; size_t len = sizeof old;
    const int got = sysctlbyname(name.UTF8String, &old, &len, NULL, 0);
    if (!value) { report(@"sysctl %@ = %d (rc %d errno %d)", name, old, got, got ? errno : 0); return; }
    int set = value.intValue;
    const int rc = sysctlbyname(name.UTF8String, NULL, NULL, &set, sizeof set);
    report(@"sysctl %@ was %d, set %d -> rc %d errno %d", name, old, set, rc, rc ? errno : 0);
}

// night11 lskeep: the kernel (patch x910-ls-keep) drops LaunchServices' database at boot unless /private/var/ngpu/ls-keep holds this
// boot's app arguments; the rebuild loads the system for minutes after every boot. The marker is written here once the database
// lists the apps and lsd has saved it after the owner apps registered (the file's date), so a boot that ends early keeps none.
static unsigned bootArgValue(const char *name) {
    char args[1024] = ""; size_t n = sizeof args;
    if (sysctlbyname("kern.bootargs", args, &n, NULL, 0) != 0) return 0;
    for (const char *at = args; (at = strstr(at, name)) != NULL; at += strlen(name))
        if (at == args || at[-1] == ' ') return (unsigned)strtoul(at + strlen(name), NULL, 0);
    return 0;
}
static NSString *lsKeepPath(void) {
    return [NSString stringWithFormat:@"/private/var/ngpu/ls-keep-%u-%u", bootArgValue("x910-apps="), bootArgValue("owner-staged-apps=")];
}
static NSTimeInterval lsStoreNewest(unsigned long long *size, unsigned *files) {
    NSFileManager *fm = [NSFileManager defaultManager]; NSTimeInterval newest = 0;
    for (NSString *parent in @[@"/private/var/mobile/Containers/Data/InternalDaemon", @"/private/var/containers/Data/InternalDaemon", @"/private/var/containers/Data/System"])
        for (NSString *c in [fm contentsOfDirectoryAtPath:parent error:nil]) {
            NSString *caches = [NSString stringWithFormat:@"%@/%@/Library/Caches", parent, c];
            for (NSString *f in [fm contentsOfDirectoryAtPath:caches error:nil]) {
                if (![f hasPrefix:@"com.apple.LaunchServices-"]) continue;
                NSDictionary *a = [fm attributesOfItemAtPath:[caches stringByAppendingPathComponent:f] error:nil];
                const NSTimeInterval t = [a[NSFileModificationDate] timeIntervalSince1970];
                if (files) ++*files;
                if (t > newest) { newest = t; if (size) *size = [a[NSFileSize] unsignedLongLongValue]; }
            }
        }
    return newest;
}
static bool lsKeepCheck(NSTimeInterval started, bool write) {
    id ws = workspace();
    NSArray *apps = [ws respondsToSelector:NSSelectorFromString(@"allInstalledApplications")] ? [ws performSelector:NSSelectorFromString(@"allInstalledApplications")] : nil;
    bool safari = false;
    for (id proxy in apps) { id b = [proxy valueForKey:@"bundleIdentifier"]; if ([b isKindOfClass:[NSString class]] && [b isEqualToString:@"com.apple.mobilesafari"]) safari = true; }
    unsigned long long size = 0; unsigned files = 0;
    const NSTimeInterval saved = lsStoreNewest(&size, &files), now = [[NSDate date] timeIntervalSince1970];
    // perf64a: lsd saved its store once, 50 s after the helper's start (7 s after the owner apps registered), and not again.
    bool owner = true;
    if ([[NSFileManager defaultManager] fileExistsAtPath:@"/private/var/ngpu/apps/GeometryJump.app"]) {
        owner = false;
        for (id proxy in apps) { id b = [proxy valueForKey:@"bundleIdentifier"]; if ([b isKindOfClass:[NSString class]] && [b isEqualToString:@"com.robtop.geometryjump"]) owner = true; }
    }
    const bool ok = apps.count >= 40 && safari && owner && saved > started + 30 && size > (1u << 20);
    // The kernel only looks the marker up by name (r94: its text never compared equal there).
    NSString *marker = lsKeepPath();
    bool wrote = false;
    if (ok && write) wrote = [@"kept\n" writeToFile:marker atomically:YES encoding:NSUTF8StringEncoding error:nil];
    report(@"lskeep: apps %lu safari %d store files %u size %llu saved %.0f s after start (now %.0f) -> %@", (unsigned long)apps.count, safari, files, size,
           saved ? saved - started : -1.0, now - started, ok ? (write ? (wrote ? @"marked" : @"marker not written") : @"whole") : @"not yet");
    return ok && (wrote || !write);
}
// The check runs in a child (`--lskeep STARTED WRITE`): the first version ran in the helper itself and the helper died with it
// (perf63a, connection refused 120 s after its start), which lost the round's remote.
static void lsKeepBoot(void) {
    // use27t: the first boot whose kernel kept the store stayed at the Apple logo (SpringBoard's main thread in a synchronous
    // ActivityKit XPC, as in perf66a). Until that is understood the marker is made only with etc/x910/ls-keep, and one left by an
    // earlier helper is removed, so the kernel drops the store at every boot as before.
    if (![[NSFileManager defaultManager] fileExistsAtPath:@"/private/var/ngpu/etc/x910/ls-keep"]) {
        for (NSString *n in [[NSFileManager defaultManager] contentsOfDirectoryAtPath:@"/private/var/ngpu" error:nil])
            if ([n hasPrefix:@"ls-keep"]) [[NSFileManager defaultManager] removeItemAtPath:[@"/private/var/ngpu" stringByAppendingPathComponent:n] error:nil];
        return;
    }
    if (bootArgHas("x910-ls-drop=1")) return;
    const NSTimeInterval started = [[NSDate date] timeIntervalSince1970];
    sleep(120);
    for (int k = 0; k < 24; k++) {
        spawnReport(@"lskeep", @[@"--lskeep", [NSString stringWithFormat:@"%.0f", started], @"1"]);
        if ([[NSFileManager defaultManager] fileExistsAtPath:lsKeepPath()]) return;
        sleep(30);
    }
}

int main(int argc, char **argv) {
    const bool legacyStorefront = argc == 3 && !strcmp(argv[2], "legacy");
    const bool storeProduct = argc == 3 && !strcmp(argv[2], "product");
    const bool initializeAMS = argc == 3 && !strcmp(argv[2], "initializer");
    const bool storefrontChild = argc == 2 || legacyStorefront || storeProduct || initializeAMS;
    if (storefrontChild && !strcmp(argv[1], "--storefront-mobile")) {
        alarm(5);
        if (getuid() != 0 || geteuid() != 0 || setgroups(0, NULL) != 0 || setgid(501) != 0 || setuid(501) != 0 ||
            setenv("HOME", "/private/var/mobile", 1) != 0 || unsetenv("CFFIXED_USER_HOME") != 0) return 12;
        char *arguments[] = { argv[0], "--storefront-user", initializeAMS ? "initializer" : storeProduct ? "product" : legacyStorefront ? "legacy" : NULL, NULL };
        execv(argv[0], arguments);
        return 12;
    }
    if (storefrontChild && (!strcmp(argv[1], "--storefront-user") || !strcmp(argv[1], "--storefront-root"))) {
        uid_t expected = !strcmp(argv[1], "--storefront-user") ? 501 : 0;
        if (getuid() != expected || geteuid() != expected) return 12;
        alarm(storeProduct ? 16 : 10);
        @autoreleasepool {
            NSInteger storeKitCode = NSNotFound;
            NSString *status = initializeAMS ? amsInitializerChild() : storeProduct ? storeProductStatus(&storeKitCode) : legacyStorefront ? legacyStorefrontStatus() : storefrontStatus();
            if (storeProduct && storeKitCode >= 0 && storeKitCode < storeProductErrorCount)
                return (int)(storeProductErrorBase + storeKitCode);
            NSArray<NSString *> *states = initializeAMS ? amsInitializerStates() : storeProduct ? storeProductStates() : storefrontStates();
            NSUInteger result = [states indexOfObject:status];
            return result == NSNotFound ? 12 : (int)result;
        }
    }
    if (argc > 1 && !strcmp(argv[1], "--auth-probe")) {
        @autoreleasepool {
            alarm(25);
            gReport = [NSFileHandle fileHandleWithStandardOutput];
            authProbeNow();
        }
        return 0;
    }
    if (argc > 1 && !strcmp(argv[1], "--oslog-once")) {
        @autoreleasepool {
            gReport = [NSFileHandle fileHandleWithStandardOutput];
            return oslogOnceMain(argc, argv);
        }
    }
    if (argc > 3 && !strcmp(argv[1], "--lskeep")) { @autoreleasepool { gReport = [NSFileHandle fileHandleWithStandardOutput]; return lsKeepCheck(atof(argv[2]), atoi(argv[3]) != 0) ? 0 : 1; } }
    if (argc > 2 && !strcmp(argv[1], "--citest")) return ciChild(argv[2]);
    if (argc > 2 && !strcmp(argv[1], "--catest")) return caChild(argv[2]);
    if (argc > 2 && !strcmp(argv[1], "--snaptest")) return snapChild(argv[2]);
    if (argc > 4 && !strcmp(argv[1], "--vtdec")) return vtDecChild(argv[2], atoi(argv[3]), atoi(argv[4]));
    if (argc > 8 && !strcmp(argv[1], "--irisdec")) return irisDecChild(argv[2], atoi(argv[3]), atoi(argv[4]), atoi(argv[5]), (uint32_t)strtoul(argv[6], NULL, 16), (uint32_t)atoi(argv[7]), (uint32_t)atoi(argv[8]));
    if (argc > 2 && !strcmp(argv[1], "--hidaccel")) { @autoreleasepool { return hidAccelChild((unsigned)atoi(argv[2])); } }
    if (argc > 2 && !strcmp(argv[1], "--cmaccel")) { @autoreleasepool { return cmAccelChild((unsigned)atoi(argv[2])); } }
    if (argc > 1 && !strcmp(argv[1], "--gltest")) return glChild();
    if (argc > 3 && !strcmp(argv[1], "--devtest")) return devChild(argv[2], argv[3]);
    if (argc > 2 && !strcmp(argv[1], "--mtldev")) return mtlDevChild(argv[2]);
    if (argc > 5 && !strcmp(argv[1], "--sshot")) return sshotChild(argv[2], atoi(argv[3]), atoi(argv[4]), argv[5]);
    if (argc > 3 && !strcmp(argv[1], "--dlrate")) { @autoreleasepool { printf("%s\n", dlRate(atoi(argv[2]), atoi(argv[3])).UTF8String); } return 0; }
    if (argc > 5 && !strcmp(argv[1], "--sample")) { @autoreleasepool { return sampleChild(argv[2], atoi(argv[3]), atoi(argv[4]), argv[5]); } }
    if (argc > 1 && !strcmp(argv[1], "--cibundle")) return ciBundleChild();
    if (argc > 2 && !strcmp(argv[1], "--mtllib")) { @autoreleasepool { gReport = [NSFileHandle fileHandleWithStandardOutput]; mtlLib(@(argv[2])); } return 0; }
    @autoreleasepool {
        // The tweaks apply at every boot (the use menus have no room for another argument); x910-notweaks=1 turns them off.
        const bool tweaks = !bootArgHas("x910-notweaks=1"), tests = enabledByBootArgs();
        if (!tweaks && !tests) return 0;
        NSString *dir = @"/private/var/ngpu/etc/x910"; NSString *reportDir = @"/private/var/mobile/Library/Logs"; [[NSFileManager defaultManager] createDirectoryAtPath:reportDir withIntermediateDirectories:YES attributes:nil error:nil];
        // files2: keep earlier boots' reports (the file was truncated at every start); start over past 1 MB.
        NSString *reportPath = [reportDir stringByAppendingPathComponent:@"x910-helper.out"];
        NSDictionary *reportAttrs = [[NSFileManager defaultManager] attributesOfItemAtPath:reportPath error:nil];
        if (!reportAttrs || [reportAttrs[NSFileSize] unsignedLongLongValue] > 1024 * 1024)
            [[NSFileManager defaultManager] createFileAtPath:reportPath contents:nil attributes:nil];
        gReport = [NSFileHandle fileHandleForWritingAtPath:[reportDir stringByAppendingPathComponent:@"x910-helper.out"]];
        [gReport seekToEndOfFile];
        report(@"start uid %d pid %d", getuid(), getpid());
        sysctlInt(@"vm.freeze_enabled", @"0");
        if (tweaks) applyTweaks();
        const int orientation = bootOrientation();
        const bool remote = startRemote();
        if ([[NSFileManager defaultManager] fileExistsAtPath:[dir stringByAppendingPathComponent:@"enable-locationd"]]) enableLaunchdJob(@"com.apple.locationd");
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{ lsKeepBoot(); });
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{ syncOwnerApps(false); });
        if ([[NSFileManager defaultManager] fileExistsAtPath:[dir stringByAppendingPathComponent:@"autorot"]])
            dispatch_async(dispatch_get_global_queue(0, 0), ^{ autorotBoot(); });
        if ([[NSFileManager defaultManager] fileExistsAtPath:[dir stringByAppendingPathComponent:@"register-apps"]])
            dispatch_async(dispatch_get_global_queue(0, 0), ^{ registerOwnerApps(); });
        if (!tests) {
            importFiles();
            if (orientation) dispatch_async(dispatch_get_global_queue(0,0), ^{ holdOrientation(orientation,300); });
            if (remote) for (;;) CFRunLoopRunInMode(kCFRunLoopDefaultMode,30,true);
            return 0;
        }
        if (orientation) dispatch_async(dispatch_get_global_queue(0, 0), ^{ holdOrientation(orientation, 300); });
        dispatch_async(dispatch_get_global_queue(0, 0), ^{ importFiles(); });
        NSString *script = [NSString stringWithContentsOfFile:[dir stringByAppendingPathComponent:@"helper.txt"] encoding:NSUTF8StringEncoding error:nil];
        if (!script) { report(@"no script"); return 0; }
        for (NSString *raw in [script componentsSeparatedByString:@"\n"]) {
            NSString *line = [raw stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceCharacterSet]];
            if (!line.length || [line hasPrefix:@"#"]) continue;
            if (!runLine(line)) break;
        }
        report(@"end");
        if (remote) for (;;) CFRunLoopRunInMode(kCFRunLoopDefaultMode,30,true); // serve Foundation/GCD callbacks
    }
    return 0;
}
