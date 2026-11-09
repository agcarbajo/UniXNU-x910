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
#include <mach/mach.h>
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
#import <objc/message.h>
#include <mach-o/dyld.h>
#include <spawn.h>
#include <sys/wait.h>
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
        [gReport writeData:[line dataUsingEncoding:NSUTF8StringEncoding]];
        [gReport synchronizeFile];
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
static void finger(float x, float y, bool down, bool moving) {
    if (!ensureClient()) return;
    {const float u = x, v = y;
     if (gTouchRot == 1) {x = v; y = 1 - u;} else if (gTouchRot == 2) {x = 1 - v; y = u;} else if (gTouchRot == 3) {x = 1 - u; y = 1 - v;}}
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
    {const float u = x, v = y;
     if (gTouchRot == 1) {x = v; y = 1 - u;} else if (gTouchRot == 2) {x = 1 - v; y = u;} else if (gTouchRot == 3) {x = 1 - u; y = 1 - v;}}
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
    const unsigned steps = ms / 6 + 1;
    finger(x1, y1, true, false);
    for (unsigned i = 1; i <= steps; ++i) {
        const float t = (float)i / steps;
        finger(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, true, true);
        usleep(ms * 1000 / steps);
    }
    for (unsigned i = 0; i < gLiftLag; ++i) {stationary(x2, y2); usleep(8000);}
    finger(x2, y2, false, false);
    report(@"swipe %.3f %.3f -> %.3f %.3f %u ms liftlag %u (events %u)", x1, y1, x2, y2, ms, gLiftLag, gTouchCount);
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
static void sysctlInt(NSString *name, NSString *value);   // below main's helpers: vm.freeze_enabled off at start, `sysctl`

// log1: live unified-log lines through libsystem_trace's private activity stream (the SPI lldb's DarwinLog uses: ActivityStreamSPI.h),
// for the processes whose image path contains one of the comma-separated names, for <s> seconds, at most <max> lines. Entry layout:
// type (u32), pid, proc_id (u64), proc_imageuuid, proc_imagepath (pointers), activity_id, parent_id (u64), then the message union at
// +48. Types 0x400/0x480 are log messages; os_log_copy_formatted_message renders one.
typedef void *XStream;
typedef bool (^XStreamBlock)(void *entry, int error);
static void oslogFor(unsigned seconds, NSString *names, uint32_t flags, int most, bool background) {
    dlopen("/System/Library/PrivateFrameworks/LoggingSupport.framework/LoggingSupport", RTLD_NOW);   // the SPI lives there on 27
    XStream (*forPid)(pid_t, uint32_t, XStreamBlock) = (XStream (*)(pid_t, uint32_t, XStreamBlock))dlsym(RTLD_DEFAULT, "os_activity_stream_for_pid");
    void (*resume)(XStream) = (void (*)(XStream))dlsym(RTLD_DEFAULT, "os_activity_stream_resume");
    void (*cancel)(XStream) = (void (*)(XStream))dlsym(RTLD_DEFAULT, "os_activity_stream_cancel");
    char *(*format)(void *) = (char *(*)(void *))dlsym(RTLD_DEFAULT, "os_log_copy_formatted_message");
    if (!forPid || !resume || !cancel || !format) { report(@"oslog: symbols missing %p %p %p %p", forPid, resume, cancel, format); return; }
    NSArray<NSString *> *want = [names componentsSeparatedByString:@","];
    __block int lines = 0, seen = 0;
    XStream stream = forPid(-1, flags, ^bool(void *entry, int error) {
        if (error || !entry) return true;
        const uint32_t type = *(const uint32_t *)entry;
        if (type != 0x400 && type != 0x480) return true;
        seen++;
        // log2: iPadOS 27's entry holds the image UUID inline (16 bytes), so the path pointer is at +32 and the message at +56
        // (log1 read +24 and saw the UUID's second half); the older layout (+24 / +48) is still accepted.
        // gest2 (t1: 0 lines of 390802, +24 held 0xa25a4c00000001): the first pointer among +24..+48 whose bytes read as an absolute
        // path is the image path, and the message union starts 24 bytes after it (activity and parent ids) in every layout seen.
        // perf12: some entries hold no path at all (a crash in strlen on 0x5d9b00000000 killed the helper mid-round): the bytes are
        // copied with vm_read_overwrite (which fails on an unmapped address instead of faulting) and must look like an absolute path.
        static const size_t kPathOffsets[] = {32, 24, 40, 48};
        size_t pathAt = 0, messageAt = 0;
        const char *path = NULL;
        char pathCopy[256] = {};
        for (size_t k = 0; k < sizeof kPathOffsets / sizeof kPathOffsets[0] && !pathAt; ++k) {
            const char *candidate = *(const char *const *)((const char *)entry + kPathOffsets[k]);
            if ((uintptr_t)candidate < 0x100000000ull || (uintptr_t)candidate > 0x7fffffffffffull) continue;
            vm_size_t got = 0;
            const size_t room = 4096 - ((uintptr_t)candidate & 4095);
            memset(pathCopy, 0, sizeof pathCopy);
            if (vm_read_overwrite(mach_task_self(), (vm_address_t)candidate, room < sizeof pathCopy - 1 ? room : sizeof pathCopy - 1,
                                  (vm_address_t)pathCopy, &got) != KERN_SUCCESS || pathCopy[0] != '/') continue;
            path = candidate; pathAt = kPathOffsets[k]; messageAt = pathAt + 24;
        }
        if (seen <= 2) report(@"oslog entry type %x pid %d path@%zu %p", type, *(const int32_t *)((const char *)entry + 4), pathAt, path);
        if (!path) return true;
        NSString *image = [@(pathCopy) lastPathComponent];
        bool match = false;
        for (NSString *n in want) if (n.length && [image containsString:n]) { match = true; break; }
        if (!match || lines >= most) return true;
        char *message = format((char *)entry + messageAt);
        if (message) {
            NSString *text = @(message);
            if (text.length > 300) text = [text substringToIndex:300];
            report(@"log %@[%d]: %@", image, *(const int32_t *)((const char *)entry + 4), text);
            free(message); lines++;
        }
        return true;
    });
    if (!stream) { report(@"oslog: no stream (flags %x)", flags); return; }
    resume(stream);
    if (background) {   // oslogbg: the script goes on; the stream ends by itself after <s> seconds
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)seconds * NSEC_PER_SEC), dispatch_get_global_queue(0, 0), ^{
            cancel(stream);
            report(@"oslogbg %u s %@ flags %x: %d lines of %d messages", seconds, names, flags, lines, seen);
        });
        return;
    }
    sleep(seconds);
    cancel(stream);
    report(@"oslog %u s %@ flags %x: %d lines of %d messages", seconds, names, flags, lines, seen);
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
extern int proc_name(int pid, void *buffer, uint32_t buffersize);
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
static int ciChild(const char *mode) {
    @autoreleasepool {
        NSDictionary *opt = nil;
        if (!strcmp(mode, "sw")) opt = @{@"software_renderer": @2};            // initWithOptions 0x1a580df88: intValue == 2 -> SW context
        else if (!strcmp(mode, "gl")) opt = @{@"kCIContextUseMetalRenderer": @NO};
        CIContext *ctx = opt ? [CIContext contextWithOptions:opt] : [[CIContext alloc] init];
        printf("ctx %s\n", ctx ? ctx.description.UTF8String : "nil");
        fflush(stdout);
        if (!ctx) return 2;
        CIImage *in = [[CIImage imageWithColor:[CIColor colorWithRed:1 green:1 blue:1]] imageByCroppingToRect:CGRectMake(0, 0, 174, 174)];
        CIFilter *f = [CIFilter filterWithName:@"CIAppleSmithGossettScale"];
        if (!f) { printf("no CIAppleSmithGossettScale\n"); return 3; }
        [f setValue:in forKey:kCIInputImageKey];
        [f setValue:@(58.0 / 174.0) forKey:kCIInputScaleKey];
        CIImage *out = f.outputImage;
        CGImageRef cg = [ctx createCGImage:out fromRect:out.extent];
        if (!cg) { printf("createCGImage nil\n"); return 4; }
        printf("cg %zux%zu\n", CGImageGetWidth(cg), CGImageGetHeight(cg));
        CGImageRelease(cg);
        return 0;
    }
}

static void ciTest(NSString *mode, NSString *envSpec) {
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
    char *argv[] = {me, "--citest", (char *)mode.UTF8String, NULL};
    pid_t pid = 0; int rc = posix_spawn(&pid, me, &fa, NULL, argv, envp);
    close(fds[1]);
    NSMutableData *buf = [NSMutableData data]; char chunk[512]; ssize_t got;
    while ((got = read(fds[0], chunk, sizeof chunk)) > 0 && buf.length < 262144) [buf appendBytes:chunk length:(NSUInteger)got];
    close(fds[0]);
    int st = 0; if (!rc) waitpid(pid, &st, 0);
    NSString *how = WIFSIGNALED(st) ? [NSString stringWithFormat:@"signal %d", WTERMSIG(st)] : [NSString stringWithFormat:@"exit %d", WEXITSTATUS(st)];
    // ci2: the child's whole output (with SHENG_LOG_GPU=1 the Metal bridge's own messages) in Logs/x910-citest-<pid>.txt
    [buf writeToFile:[NSString stringWithFormat:@"/private/var/mobile/Library/Logs/x910-citest-%d.txt", pid] atomically:NO];
    if (buf.length > 4096) [buf setLength:4096];
    NSString *text = [[NSString alloc] initWithData:buf encoding:NSUTF8StringEncoding] ?: @"";
    // the driver log of the child, if it compiled anything: /var/mobile/Library/Caches/org.unixnu.metal/pipelines-<pid>.log
    report(@"citest %@ env %@ pid %d rc %d %@ | %@", mode, envSpec, pid, rc, how, [text stringByReplacingOccurrencesOfString:@"\n" withString:@" / "]);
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
static void holdOrientation(int n, unsigned seconds) {
    void *h = dlopen("/System/Library/PrivateFrameworks/BackBoardServices.framework/BackBoardServices", RTLD_NOW);
    void (*setOrientation)(uint8_t) = h ? (void (*)(uint8_t))dlsym(h, "BKSHIDServicesSetDeviceOrientationForAutomation") : NULL;
    int (*getOrientation)(void) = h ? (int (*)(void))dlsym(h, "BKHIDServicesGetCurrentDeviceOrientation") : NULL;
    if (!setOrientation) { report(@"orientation: no symbol"); return; }
    unsigned sets = 0;
    for (CFAbsoluteTime t0 = CFAbsoluteTimeGetCurrent(); CFAbsoluteTimeGetCurrent() - t0 < seconds; sleep(5)) {setOrientation((uint8_t)n); ++sets;}
    report(@"orientation %d held for %u s (%u sets), now %d", n, seconds, sets, getOrientation ? getOrientation() : -1);
    // use10: then every 30 s for good (a restarted backboardd starts unrotated; there is no accelerometer yet).
    for (;;) {sleep(30); setOrientation((uint8_t)n);}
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
    while (lockStatus && CFAbsoluteTimeGetCurrent() - t0 < most) {
        locked = lockStatus(&passcode);
        if (locked) break;
        sleep(3);
    }
    sleep(3);
    report(@"waitready -> locked %d after %.0f s", locked, CFAbsoluteTimeGetCurrent() - t0);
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
    report(@"reboot now");
    sync(); sleep(1);
    int rc = reboot(0);
    report(@"reboot returned %d errno %d", rc, errno);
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
static void killProc(NSString *name) {
    int mib[3] = {CTL_KERN, KERN_PROC, KERN_PROC_ALL}; size_t len = 0;
    if (sysctl(mib, 3, NULL, &len, NULL, 0)) return;
    len += 32 * sizeof(struct kinfo_proc);
    struct kinfo_proc *procs = malloc(len);
    if (!procs || sysctl(mib, 3, procs, &len, NULL, 0)) { free(procs); return; }
    const char *want = name.UTF8String; const size_t wantLen = strlen(want) < MAXCOMLEN ? strlen(want) : MAXCOMLEN;
    NSMutableArray *killed = [NSMutableArray array];
    for (size_t i = 0; i < len / sizeof(struct kinfo_proc); ++i)
        if (!strncmp(procs[i].kp_proc.p_comm, want, wantLen) && procs[i].kp_proc.p_pid != getpid()) {
            kill(procs[i].kp_proc.p_pid, SIGTERM); [killed addObject:@(procs[i].kp_proc.p_pid)];
        }
    free(procs);
    report(@"killproc %@ -> %@", name, killed.count ? [killed componentsJoinedByString:@","] : @"none");
}

// ci4: a child of the helper runs args (its own stdout/stderr captured, whole output in Logs/x910-<tag>-<pid>.txt); ci3's in-process
// mtllib got the helper killed by jetsam (launchd's 6 MB inactive limit for daemons) as soon as Metal loaded.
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
    pid_t pid = pidByName(name);
    if (!pid) { printf("sshot: no %s\n", name); return 2; }
    FILE *f = fopen(outPath, "wb");
    if (!f) { printf("sshot: cannot write %s\n", outPath); return 4; }
    const uint64_t kcdata = 0x10000, loadinfo = 0x02, noIO = 0x800000;
    unsigned shots = 0, failed = 0; int lastErr = 0; uint64_t bytes = 0, spent = 0;
    mach_timebase_info_data_t tb; mach_timebase_info(&tb);
    for (int t = 0; t < seconds * hz; ++t) {
        stackshot_config_t *c = stackshot_config_create();
        if (!c) break;
        stackshot_config_set_pid(c, pid);
        stackshot_config_set_flags(c, kcdata | noIO | (shots == 0 ? loadinfo : 0));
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
        } else if (([cmd isEqualToString:@"oslog"] || [cmd isEqualToString:@"oslogbg"]) && w.count > 2) {
            unsigned flags = 0x100; int most = 300;
            if (w.count > 3) flags = (unsigned)strtoul(w[3].UTF8String, NULL, 16);
            if (w.count > 4) most = [w[4] intValue];
            oslogFor((unsigned)[w[1] intValue], w[2], flags, most, [cmd isEqualToString:@"oslogbg"]);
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
        } else if ([cmd isEqualToString:@"waitready"]) { waitReady(w.count > 1 ? (unsigned)[w[1] intValue] : 300);
        } else if ([cmd isEqualToString:@"reboot"]) { rebootNow();
        } else if ([cmd isEqualToString:@"dispinfo"]) { dispInfo();
        } else if ([cmd isEqualToString:@"dlrate"]) { spawnReport(@"dlrate", @[@"--dlrate", w.count > 1 ? w[1] : @"120", w.count > 2 ? w[2] : @"3"]);
        } else if ([cmd isEqualToString:@"a11y"]) { a11ySet(w.count > 2 ? w[1] : nil, w.count > 2 ? [w[2] intValue] : -1);
        } else if ([cmd isEqualToString:@"homebutton"]) { homeButton();
        } else if ([cmd isEqualToString:@"killproc"] && w.count > 1) { killProc(w[1]);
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
        } else if ([cmd isEqualToString:@"citest"] && w.count > 2) { ciTest(w[1], w[2]);
        } else if ([cmd isEqualToString:@"icontest"] && w.count > 1) { iconTest(w[1]);
        } else if ([cmd isEqualToString:@"envof"] && w.count > 1) { envOf(w[1]);
        } else if ([cmd isEqualToString:@"sysctl"] && w.count > 1) { sysctlInt(w[1], w.count > 2 ? w[2] : nil);
        } else if ([cmd isEqualToString:@"regapps"]) { registerOwnerApps();
        } else if ([cmd isEqualToString:@"iconls"]) { iconLs();
        } else if ([cmd isEqualToString:@"iconpurge"]) { iconPurge();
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
            if ([line hasPrefix:@"cat "]) {
                NSData *d = [NSData dataWithContentsOfFile:[line substringFromIndex:4] options:NSDataReadingMappedIfSafe error:nil];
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
    dispatch_async(dispatch_queue_create("x910.remote", DISPATCH_QUEUE_SERIAL), ^{
        int s = socket(AF_INET, SOCK_STREAM, 0); int one = 1;
        setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
        struct sockaddr_in a = {0}; a.sin_len = sizeof a; a.sin_family = AF_INET; a.sin_port = htons(7910); a.sin_addr.s_addr = htonl(INADDR_ANY);
        if (s < 0 || bind(s, (struct sockaddr *)&a, sizeof a) || listen(s, 4)) { report(@"remote: socket/bind/listen errno %d", errno); if (s >= 0) close(s); return; }
        report(@"remote: listening on 7910 (%@)", ipList());
        for (;;) {
            int c = accept(s, NULL, NULL);
            if (c < 0) { if (errno != EINTR) sleep(1); continue; }
            int on = 1; setsockopt(c, SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof on);
            remoteClient(c, token);
            close(c);
        }
    });
    return true;
}

// X910 2026-11-09: the memorystatus freezer (vm.freeze_enabled) froze AppStore at 209 s (perf22) and 216 s (perf24), and the system
// froze 1-2 s after each: apps stayed "pending", the render server got no more work, the network went later. It writes frozen apps to
// swap on the Data volume. Off at every start, as root, before any app goes to the background; `sysctl NAME [VALUE]` reads or sets one.
static void sysctlInt(NSString *name, NSString *value) {
    int old = -1; size_t len = sizeof old;
    const int got = sysctlbyname(name.UTF8String, &old, &len, NULL, 0);
    if (!value) { report(@"sysctl %@ = %d (rc %d errno %d)", name, old, got, got ? errno : 0); return; }
    int set = value.intValue;
    const int rc = sysctlbyname(name.UTF8String, NULL, NULL, &set, sizeof set);
    report(@"sysctl %@ was %d, set %d -> rc %d errno %d", name, old, set, rc, rc ? errno : 0);
}

int main(int argc, char **argv) {
    if (argc > 2 && !strcmp(argv[1], "--citest")) return ciChild(argv[2]);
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
        if ([[NSFileManager defaultManager] fileExistsAtPath:[dir stringByAppendingPathComponent:@"register-apps"]])
            dispatch_async(dispatch_get_global_queue(0, 0), ^{ registerOwnerApps(); });
        if (!tests) { importFiles(); if (orientation) holdOrientation(orientation, 300); if (remote) for (;;) pause(); return 0; }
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
        if (remote) for (;;) pause();   // remote1: the server outlives the test script
    }
    return 0;
}
