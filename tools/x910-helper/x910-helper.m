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
//   unlock                    unlock the screen (SpringBoard's own unlock, then edge swipes), checking the lock state after each try
//   alive <name>              report the pids whose process name starts with <name> (16 characters), or none
//   log <text>                a line in the report
// Touches are dispatched into the HID event system (IOHIDEventSystemClient of the admin type: entitlement
// com.apple.private.hid.client.admin) as display-integrated digitizer events, the way the on-screen touch tester apps do; backboardd
// treats them as the touch screen's. The report goes to /private/var/ngpu/etc/x910/helper.out (Data), each line prefixed X910HELPER,
// so it can be found in the Data page store from TWRP without mounting anything.
#import <Foundation/Foundation.h>
#include <dlfcn.h>
#include <mach/mach_time.h>
#include <IOKit/IOKitLib.h>
#include <unistd.h>

typedef struct __IOHIDEventSystemClient *IOHIDEventSystemClientRef;
typedef struct __IOHIDEvent *IOHIDEventRef;
static IOHIDEventSystemClientRef (*pClientCreateWithType)(CFAllocatorRef, int, CFDictionaryRef);
static IOHIDEventRef (*pCreateDigitizerEvent)(CFAllocatorRef, uint64_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, float, float, float,
                                              float, float, Boolean, Boolean, uint32_t);
static IOHIDEventRef (*pCreateFingerEvent)(CFAllocatorRef, uint64_t, uint32_t, uint32_t, uint32_t, float, float, float, float, float, Boolean,
                                           Boolean, uint32_t);
static void (*pAppendEvent)(IOHIDEventRef, IOHIDEventRef, uint32_t);
static void (*pSetIntegerValue)(IOHIDEventRef, uint32_t, int);
static void (*pSetSenderID)(IOHIDEventRef, uint64_t);
static void (*pDispatchEvent)(IOHIDEventSystemClientRef, IOHIDEventRef);

static NSFileHandle *gReport;
static void report(NSString *format, ...) {
    va_list args; va_start(args, format);
    NSString *text = [[NSString alloc] initWithFormat:format arguments:args];
    va_end(args);
    NSString *line = [NSString stringWithFormat:@"X910HELPER %.1f %@\n", [[NSDate date] timeIntervalSince1970], text];
    @synchronized (gReport) {   // log1: the log stream reports from its own queue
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
static bool ensureClient(void) {
    for (unsigned tries = 0; !gClient && tries < 60; ++tries) {
        gClient = pClientCreateWithType(kCFAllocatorDefault, 0 /* admin */, NULL);
        if (gClient) {report(@"HID client %p after %u tries", gClient, tries); break;}
        if (!tries) report(@"HID client not yet available, retrying");
        sleep(2);
    }
    return gClient != NULL;
}
static void finger(float x, float y, bool down, bool moving) {
    if (!ensureClient()) return;
    const uint64_t now = mach_absolute_time();
    // touch2: digitizer event mask = what changed (1 range, 2 touch, 4 position): touch down and lift both change range and touch (3),
    // a move only the position (4). The old masks (move 7, lift 2) left the contact in range and the lock screen never took the swipe.
    const uint32_t mask = moving ? 4 : 3;
    IOHIDEventRef parent = pCreateDigitizerEvent(kCFAllocatorDefault, now, 3 /* hand */, 0, 0, mask, 0, x, y, 0, 0, 0, down, down, 0);
    IOHIDEventRef child = pCreateFingerEvent(kCFAllocatorDefault, now, 1, 2, mask, x, y, 0, 0, 0, down, down, 0);
    if (!parent || !child) { report(@"event creation failed"); return; }
    pSetIntegerValue(parent, (11u << 16) | 0x19, 1);
    if (pSetSenderID) pSetSenderID(parent, 0x8000000817319375ULL);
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
static void swipe(float x1, float y1, float x2, float y2, unsigned ms) {
    const unsigned steps = ms / 6 + 1;
    finger(x1, y1, true, false);
    for (unsigned i = 1; i <= steps; ++i) {
        const float t = (float)i / steps;
        finger(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, true, true);
        usleep(ms * 1000 / steps);
    }
    finger(x2, y2, false, false);
    report(@"swipe %.3f %.3f -> %.3f %.3f %u ms (events %u)", x1, y1, x2, y2, ms, gTouchCount);
}

#include <sys/sysctl.h>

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
        size_t pathAt = 32, messageAt = 56;
        const char *path = *(const char *const *)((const char *)entry + pathAt);
        if ((uintptr_t)path < 0x100000000ull || (uintptr_t)path > 0x7fffffffffffull) {
            pathAt = 24; messageAt = 48; path = *(const char *const *)((const char *)entry + pathAt);
        }
        if (seen <= 2) report(@"oslog entry type %x pid %d path@%zu %p", type, *(const int32_t *)((const char *)entry + 4), pathAt, path);
        if ((uintptr_t)path < 0x100000000ull || (uintptr_t)path > 0x7fffffffffffull) return true;   // not the expected layout
        NSString *image = [@(path) lastPathComponent];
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
int main(void) {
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
        if (tweaks) applyTweaks();
        if (!tests) { importFiles(); return 0; }
        dispatch_async(dispatch_get_global_queue(0, 0), ^{ importFiles(); });
        NSString *script = [NSString stringWithContentsOfFile:[dir stringByAppendingPathComponent:@"helper.txt"] encoding:NSUTF8StringEncoding error:nil];
        if (!script) { report(@"no script"); return 0; }
        bool hid = false;
        for (NSString *raw in [script componentsSeparatedByString:@"\n"]) {
            NSString *line = [raw stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceCharacterSet]];
            if (!line.length || [line hasPrefix:@"#"]) continue;
            NSArray<NSString *> *w = [line componentsSeparatedByString:@" "];
            NSString *cmd = w[0];
            if ([cmd isEqualToString:@"sleep"] && w.count > 1) { sleep((unsigned)[w[1] intValue]); }
            else if ([cmd isEqualToString:@"log"]) { report(@"%@", [line substringFromIndex:4]); if ([line isEqualToString:@"log end"]) break; }   // bl4: a rewritten script kept the old file's tail
            else if ([cmd isEqualToString:@"open-app"] && w.count > 1) {
                id ws = workspace();
                BOOL ok = ws ? (BOOL)(uintptr_t)[ws performSelector:@selector(openApplicationWithBundleID:) withObject:w[1]] : NO;
                report(@"open-app %@ -> %d", w[1], ok);
            } else if ([cmd isEqualToString:@"open-fbs"] && w.count > 1) {
                // FrontBoard's own launch request (entitlement com.apple.frontboard.launchapplications), as SpringBoard's clients use it.
                dlopen("/System/Library/PrivateFrameworks/FrontBoardServices.framework/FrontBoardServices", RTLD_NOW);
                Class svc = NSClassFromString(@"FBSSystemService");
                id service = svc ? [svc performSelector:@selector(sharedService)] : nil;
                if (!service) { report(@"FBSSystemService missing"); continue; }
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
                if (!hid) hid = loadHid();
                if (hid) tap([w[1] floatValue], [w[2] floatValue]);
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
            } else if ([cmd isEqualToString:@"press"] && w.count > 3) {
                if (!hid) hid = loadHid();
                if (hid) press([w[1] floatValue], [w[2] floatValue], (unsigned)[w[3] intValue]);
            } else if ([cmd isEqualToString:@"swipe"] && w.count > 5) {
                if (!hid) hid = loadHid();
                if (hid) swipe([w[1] floatValue], [w[2] floatValue], [w[3] floatValue], [w[4] floatValue], (unsigned)[w[5] intValue]);
            } else report(@"unknown: %@", line);
        }
        report(@"end");
    }
    return 0;
}
