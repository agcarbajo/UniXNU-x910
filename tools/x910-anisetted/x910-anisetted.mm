// SPDX-License-Identifier: MIT
// x910-anisetted: clean-room loopback Anisette HTTP daemon for SM-X910 iPadOS 27.
// Uses MIT apple-auth (C++20 ADI provisioning/OTP/kbsync) + MbedTLS crypto.
// Strictly binds to 127.0.0.1:6969, lazy-provisions on first request, zero DRM/decryption code.

#import <Foundation/Foundation.h>
#include <CommonCrypto/CommonDigest.h>
#include <apple_auth/core.hpp>
#include <apple_auth/store_core.hpp>

#include <arpa/inet.h>
#include <ctype.h>
#include <errno.h>
#include <netinet/in.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include <map>
#include <memory>
#include <mutex>
#include <optional>
#include <string>
#include <vector>

static const uint16_t kDefaultPort = 6969;
static const char *kDefaultStateDir = "/private/var/db/x910-adi";
static const int kIdentitySchemaVersion = 2;
static NSString *const kGsaClientInfo = @"<MacBookPro13,3> <Mac OS X;26.6;25F84> <com.apple.AuthKit/1 (com.apple.akd/1.0)>";
static NSString *const kGsaUserAgent = @"akd/1.0 CFNetwork/811.5.4 Darwin/16.7.0";
static NSString *const kStoreUserAgent = @"Configurator/2.17 (Macintosh; OS X 15.2; 24C101) AppleWebKit/0620.1.16.11.6";
static NSString *const kStoreFinishUrl = @"https://auth.itunes.apple.com/auth/v1/otp/1.5/finish";

struct DaemonState {
    std::mutex mu;
    std::string state_dir;
    apple_auth::HardwareId hardware{};
    std::string device_id;
    std::string guid;
    std::string routing_info = "17106176";
    std::optional<apple_auth::Profile> gs_profile;
    std::optional<apple_auth::Profile> store_profile;
    std::map<std::string, apple_auth::Profile> store_hw_profiles;
    std::map<uint64_t, apple_auth::Profile> md_profiles;
    std::map<uint32_t, std::unique_ptr<apple_auth::ProvisioningSession>> pending_sessions;
    uint32_t next_sid = 0;
    bool identity_loaded = false;
    std::vector<std::string> diag_lines;
};

static DaemonState gState;

static std::string iso_utc_now(int64_t now_sec) {
    time_t t = (time_t)now_sec;
    struct tm gmt{};
    gmtime_r(&t, &gmt);
    char buf[32];
    snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02dZ",
             gmt.tm_year + 1900, gmt.tm_mon + 1, gmt.tm_mday,
             gmt.tm_hour, gmt.tm_min, gmt.tm_sec);
    return std::string(buf);
}

static std::string sha256_hex_lower(const std::string &in) {
    uint8_t digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(in.data(), (CC_LONG)in.size(), digest);
    static const char kHex[] = "0123456789abcdef";
    std::string out(CC_SHA256_DIGEST_LENGTH * 2, '\0');
    for (size_t i = 0; i < CC_SHA256_DIGEST_LENGTH; ++i) {
        out[i * 2] = kHex[(digest[i] >> 4) & 0xf];
        out[i * 2 + 1] = kHex[digest[i] & 0xf];
    }
    return out;
}

static bool hex_to_bytes(const std::string &hex, std::vector<uint8_t> &out) {
    out.clear();
    if (hex.empty() || (hex.size() & 1u) != 0u) return false;
    out.reserve(hex.size() / 2);
    auto nib = [](unsigned char c) -> int {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'a' && c <= 'f') return c - 'a' + 10;
        if (c >= 'A' && c <= 'F') return c - 'A' + 10;
        return -1;
    };
    for (size_t i = 0; i < hex.size(); i += 2) {
        int hi = nib((unsigned char)hex[i]);
        int lo = nib((unsigned char)hex[i + 1]);
        if (hi < 0 || lo < 0) { out.clear(); return false; }
        out.push_back((uint8_t)((hi << 4) | lo));
    }
    return true;
}

static std::string bytes_to_hex_upper(const uint8_t *data, size_t len) {
    static const char kHex[] = "0123456789ABCDEF";
    std::string out(len * 2, '\0');
    for (size_t i = 0; i < len; ++i) {
        out[i * 2] = kHex[(data[i] >> 4) & 0xf];
        out[i * 2 + 1] = kHex[data[i] & 0xf];
    }
    return out;
}

static bool write_file_atomic(const std::string &path, const void *data, size_t len) {
    std::string tmp = path + ".tmp";
    FILE *f = fopen(tmp.c_str(), "wb");
    if (!f) return false;
    bool ok = (len == 0) || (fwrite(data, 1, len, f) == len);
    fflush(f);
    fsync(fileno(f));
    fclose(f);
    if (!ok) { unlink(tmp.c_str()); return false; }
    chmod(tmp.c_str(), 0600);
    return rename(tmp.c_str(), path.c_str()) == 0;
}

static bool read_file_all(const std::string &path, std::vector<uint8_t> &out) {
    FILE *f = fopen(path.c_str(), "rb");
    if (!f) return false;
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (sz <= 0 || sz > 1024 * 1024) { fclose(f); return false; }
    out.resize((size_t)sz);
    bool ok = fread(out.data(), 1, (size_t)sz, f) == (size_t)sz;
    fclose(f);
    return ok;
}

static void mkdir_p_0700(const std::string &dir) {
    NSString *ns = [NSString stringWithUTF8String:dir.c_str()];
    [[NSFileManager defaultManager] createDirectoryAtPath:ns
                              withIntermediateDirectories:YES
                                               attributes:@{NSFilePosixPermissions: @(0700)}
                                                    error:nil];
}

static void save_identity_locked() {
    mkdir_p_0700(gState.state_dir);
    NSData *hwData = [NSData dataWithBytes:gState.hardware.data() length:gState.hardware.size()];
    NSDictionary *dict = @{
        @"schema": @(kIdentitySchemaVersion),
        @"hardware_b64": [hwData base64EncodedStringWithOptions:0],
        @"device_id": [NSString stringWithUTF8String:gState.device_id.c_str()],
        @"guid": [NSString stringWithUTF8String:gState.guid.c_str()],
        @"routing_info": [NSString stringWithUTF8String:gState.routing_info.c_str()],
    };
    NSData *json = [NSJSONSerialization dataWithJSONObject:dict options:0 error:nil];
    if (json) {
        write_file_atomic(gState.state_dir + "/identity.json", json.bytes, json.length);
    }
}

static void ensure_identity_locked() {
    if (gState.identity_loaded) return;
    mkdir_p_0700(gState.state_dir);
    mkdir_p_0700(gState.state_dir + "/gs");
    mkdir_p_0700(gState.state_dir + "/store");
    mkdir_p_0700(gState.state_dir + "/store_hw");
    mkdir_p_0700(gState.state_dir + "/md");

    std::vector<uint8_t> raw;
    if (read_file_all(gState.state_dir + "/identity.json", raw)) {
        NSData *d = [NSData dataWithBytes:raw.data() length:raw.size()];
        id obj = [NSJSONSerialization JSONObjectWithData:d options:0 error:nil];
        if ([obj isKindOfClass:NSDictionary.class]) {
            NSDictionary *dict = (NSDictionary *)obj;
            int schema = [dict[@"schema"] isKindOfClass:NSNumber.class] ? [dict[@"schema"] intValue] : 0;
            NSString *hwB64 = dict[@"hardware_b64"];
            NSString *devId = dict[@"device_id"];
            NSString *guid = dict[@"guid"];
            NSString *rinfo = dict[@"routing_info"];
            NSData *hw = hwB64 ? [[NSData alloc] initWithBase64EncodedString:hwB64 options:0] : nil;
            if (schema == kIdentitySchemaVersion && hw && hw.length == gState.hardware.size() &&
                devId.length > 0 && guid.length > 0) {
                memcpy(gState.hardware.data(), hw.bytes, gState.hardware.size());
                gState.device_id = devId.UTF8String;
                gState.guid = guid.UTF8String;
                if (rinfo.length > 0) gState.routing_info = rinfo.UTF8String;
                gState.identity_loaded = true;
            } else {
                // Schema upgrade (v1 -> v2 with 64-hex SHA-256 X-Apple-I-MD-LU): wipe stale ADI files
                fprintf(stderr, "x910-anisetted: upgrading identity schema %d -> %d (reprovisioning ADI)\n",
                        schema, kIdentitySchemaVersion);
                unlink((gState.state_dir + "/gs/adi.pb").c_str());
                unlink((gState.state_dir + "/store/adi.pb").c_str());
            }
        }
    }
    if (!gState.identity_loaded) {
        arc4random_buf(gState.hardware.data(), gState.hardware.size());
        NSString *uuid = [[NSUUID UUID] UUIDString].uppercaseString;
        gState.device_id = uuid.UTF8String;
        uint8_t gbuf[6];
        arc4random_buf(gbuf, sizeof(gbuf));
        char ghex[16];
        snprintf(ghex, sizeof(ghex), "%02x%02x%02x%02x%02x%02x",
                 gbuf[0], gbuf[1], gbuf[2], gbuf[3], gbuf[4], gbuf[5]);
        gState.guid = ghex;
        gState.routing_info = "17106176";
        gState.identity_loaded = true;
        save_identity_locked();
    }

    // Try loading persisted profiles if present
    std::vector<uint8_t> buf;
    if (!gState.gs_profile && read_file_all(gState.state_dir + "/gs/adi.pb", buf)) {
        try {
            gState.gs_profile = apple_auth::Profile::import_file(buf, gState.hardware, "adi.pb");
        } catch (...) {
            gState.gs_profile.reset();
        }
    }
    buf.clear();
    if (!gState.store_profile && read_file_all(gState.state_dir + "/store/adi.pb", buf)) {
        try {
            gState.store_profile = apple_auth::Profile::import_file(buf, gState.hardware, "adi.pb");
        } catch (...) {
            gState.store_profile.reset();
        }
    }
}

static NSDictionary *http_plist_request(NSString *urlStr, NSDictionary *bodyPlist, NSDictionary *headers, long *outStatus, std::string &errOut) {
    NSURL *url = [NSURL URLWithString:urlStr];
    if (!url) { errOut = "invalid url"; return nil; }
    NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:url
                                                       cachePolicy:NSURLRequestReloadIgnoringLocalCacheData
                                                   timeoutInterval:20.0];
    req.HTTPMethod = bodyPlist ? @"POST" : @"GET";
    for (NSString *k in headers) {
        [req setValue:headers[k] forHTTPHeaderField:k];
    }
    if (bodyPlist) {
        NSError *serErr = nil;
        NSData *xml = [NSPropertyListSerialization dataWithPropertyList:bodyPlist
                                                                 format:NSPropertyListXMLFormat_v1_0
                                                                options:0
                                                                  error:&serErr];
        if (!xml) {
            errOut = serErr ? serErr.localizedDescription.UTF8String : "plist serialize failed";
            return nil;
        }
        req.HTTPBody = xml;
    }

    NSURLSessionConfiguration *cfg = [NSURLSessionConfiguration ephemeralSessionConfiguration];
    cfg.timeoutIntervalForRequest = 20.0;
    cfg.timeoutIntervalForResource = 25.0;
    NSURLSession *sess = [NSURLSession sessionWithConfiguration:cfg];

    __block NSData *respData = nil;
    __block NSHTTPURLResponse *httpResp = nil;
    __block NSError *netErr = nil;
    dispatch_semaphore_t sem = dispatch_semaphore_create(0);
    [[sess dataTaskWithRequest:req completionHandler:^(NSData *data, NSURLResponse *response, NSError *error) {
        respData = data;
        if ([response isKindOfClass:NSHTTPURLResponse.class]) httpResp = (NSHTTPURLResponse *)response;
        netErr = error;
        dispatch_semaphore_signal(sem);
    }] resume];
    dispatch_semaphore_wait(sem, dispatch_time(DISPATCH_TIME_NOW, 26LL * NSEC_PER_SEC));
    [sess invalidateAndCancel];

    if (outStatus) *outStatus = httpResp ? (long)httpResp.statusCode : 0;
    if (netErr) {
        errOut = netErr.localizedDescription.UTF8String ?: "network error";
        return nil;
    }
    if (!httpResp || httpResp.statusCode != 200 || !respData.length) {
        errOut = "HTTP " + std::to_string(httpResp ? (long)httpResp.statusCode : 0);
        return nil;
    }
    NSError *parseErr = nil;
    id plist = [NSPropertyListSerialization propertyListWithData:respData options:0 format:nil error:&parseErr];
    if (![plist isKindOfClass:NSDictionary.class]) {
        errOut = parseErr ? parseErr.localizedDescription.UTF8String : "invalid plist response";
        return nil;
    }
    return (NSDictionary *)plist;
}

static NSDictionary *gsa_control_headers_locked(int64_t now_sec) {
    NSString *devId = [NSString stringWithUTF8String:gState.device_id.c_str()];
    std::string luHex = sha256_hex_lower(gState.device_id);
    NSString *lu = [NSString stringWithUTF8String:luHex.c_str()];
    return @{
        @"User-Agent": kGsaUserAgent,
        @"Content-Type": @"application/x-www-form-urlencoded",
        @"Accept": @"*/*",
        @"X-MMe-Client-Info": kGsaClientInfo,
        @"X-Mme-Device-Id": devId,
        @"X-Apple-I-MD-LU": lu,
        @"X-Apple-Client-App-Name": @"Setup",
        @"X-Apple-I-Client-Time": [NSString stringWithUTF8String:iso_utc_now(now_sec).c_str()],
        @"X-Apple-I-TimeZone": @"UTC",
        @"X-Apple-Locale": @"en_US",
    };
}

static bool extract_b64_or_data(id val, std::vector<uint8_t> &out) {
    NSData *d = nil;
    if ([val isKindOfClass:NSData.class]) {
        d = (NSData *)val;
    } else if ([val isKindOfClass:NSString.class]) {
        d = [[NSData alloc] initWithBase64EncodedString:(NSString *)val options:NSDataBase64DecodingIgnoreUnknownCharacters];
    }
    if (!d || d.length == 0) return false;
    out.assign((const uint8_t *)d.bytes, (const uint8_t *)d.bytes + d.length);
    return true;
}

static bool ensure_gs_provisioned_locked(std::string &errOut) {
    ensure_identity_locked();
    if (gState.gs_profile) return true;

    int64_t now = (int64_t)time(NULL);
    NSDictionary *hdrs = gsa_control_headers_locked(now);
    long status = 0;
    NSDictionary *lookup = http_plist_request(@"https://gsa.apple.com/grandslam/GsService2/lookup", nil, hdrs, &status, errOut);
    if (!lookup) { errOut = "lookup failed: " + errOut; return false; }
    NSDictionary *urls = lookup[@"urls"];
    NSString *startUrl = [urls isKindOfClass:NSDictionary.class] ? urls[@"midStartProvisioning"] : nil;
    NSString *endUrl = [urls isKindOfClass:NSDictionary.class] ? urls[@"midFinishProvisioning"] : nil;
    if (!startUrl.length || !endUrl.length) { errOut = "missing provisioning urls"; return false; }

    NSDictionary *emptyBody = @{@"Header": @{}, @"Request": @{}};
    NSDictionary *startResp = http_plist_request(startUrl, emptyBody, hdrs, &status, errOut);
    if (!startResp) { errOut = "midStartProvisioning failed: " + errOut; return false; }
    NSDictionary *sResp = startResp[@"Response"];
    if (![sResp isKindOfClass:NSDictionary.class]) { errOut = "missing start Response"; return false; }
    std::vector<uint8_t> spim;
    if (!extract_b64_or_data(sResp[@"spim"], spim)) { errOut = "missing spim"; return false; }

    try {
        apple_auth::ProvisioningSession sess(spim, gState.hardware, (uint32_t)now, apple_auth::ProfilePlatform::mac);
        std::string cpimB64 = apple_auth::base64(sess.request());
        NSDictionary *finBody = @{
            @"Header": @{},
            @"Request": @{@"cpim": [NSString stringWithUTF8String:cpimB64.c_str()]},
        };
        NSDictionary *finResp = http_plist_request(endUrl, finBody, hdrs, &status, errOut);
        if (!finResp) { errOut = "midFinishProvisioning failed: " + errOut; return false; }
        NSDictionary *fResp = finResp[@"Response"];
        if (![fResp isKindOfClass:NSDictionary.class]) { errOut = "missing finish Response"; return false; }

        std::vector<uint8_t> ptm, tk;
        if (!extract_b64_or_data(fResp[@"ptm"], ptm) || !extract_b64_or_data(fResp[@"tk"], tk) || tk.size() != 16) {
            errOut = "missing ptm or tk";
            return false;
        }
        apple_auth::Block trust_key{};
        memcpy(trust_key.data(), tk.data(), 16);
        auto completed = sess.finish(ptm, trust_key);
        auto exported = completed.export_file(gState.hardware, "adi.pb");
        NSString *rinfo = fResp[@"X-Apple-I-MD-RINFO"];
        if ([rinfo isKindOfClass:NSString.class] && rinfo.length > 0) {
            gState.routing_info = rinfo.UTF8String;
        }
        save_identity_locked();
        write_file_atomic(gState.state_dir + "/gs/adi.pb", exported.data(), exported.size());
        gState.gs_profile = std::move(completed);
        fprintf(stderr, "x910-anisetted: GrandSlam ADI provisioned OK (rinfo=%s schema=%d)\n",
                gState.routing_info.c_str(), kIdentitySchemaVersion);
        return true;
    } catch (const std::exception &e) {
        errOut = std::string("gs provision exception: ") + e.what();
        return false;
    }
}

static bool ensure_store_provisioned_locked(std::string &errOut) {
    ensure_identity_locked();
    if (gState.store_profile) return true;

    int64_t now = (int64_t)time(NULL);
    NSDictionary *hdrs = gsa_control_headers_locked(now);
    long status = 0;
    NSDictionary *lookup = http_plist_request(@"https://gsa.apple.com/grandslam/GsService2/lookup", nil, hdrs, &status, errOut);
    if (!lookup) { errOut = "store lookup failed: " + errOut; return false; }
    NSDictionary *urls = lookup[@"urls"];
    NSString *startUrl = [urls isKindOfClass:NSDictionary.class] ? urls[@"midStartProvisioning"] : nil;
    if (!startUrl.length) { errOut = "missing midStartProvisioning"; return false; }

    NSDictionary *emptyBody = @{@"Header": @{}, @"Request": @{}};
    NSDictionary *startResp = http_plist_request(startUrl, emptyBody, hdrs, &status, errOut);
    if (!startResp) { errOut = "store start failed: " + errOut; return false; }
    NSDictionary *sResp = startResp[@"Response"];
    std::vector<uint8_t> spim;
    if (![sResp isKindOfClass:NSDictionary.class] || !extract_b64_or_data(sResp[@"spim"], spim)) {
        errOut = "store missing spim";
        return false;
    }

    try {
        apple_auth::ProvisioningSession sess(spim, gState.hardware, (uint32_t)now, apple_auth::ProfileKind::store);
        std::string cpimB64 = apple_auth::base64(sess.request());
        NSDictionary *storeHdrs = @{
            @"User-Agent": kStoreUserAgent,
            @"Content-Type": @"application/x-apple-plist",
            @"Accept": @"*/*",
            @"X-Apple-Store-Front": @"143454-8,29",
        };
        NSDictionary *finBody = @{
            @"clientData": [NSString stringWithUTF8String:cpimB64.c_str()],
            @"guid": [NSString stringWithUTF8String:gState.guid.c_str()],
        };
        NSDictionary *finResp = http_plist_request(kStoreFinishUrl, finBody, storeHdrs, &status, errOut);
        if (!finResp) { errOut = "store finish failed: " + errOut; return false; }

        std::vector<uint8_t> settingInfo, tk;
        if (!extract_b64_or_data(finResp[@"settingInfo"], settingInfo) ||
            !extract_b64_or_data(finResp[@"transportKey"], tk) || tk.size() != 16) {
            errOut = "store missing settingInfo or transportKey";
            return false;
        }
        apple_auth::Block trust_key{};
        memcpy(trust_key.data(), tk.data(), 16);
        auto completed = sess.finish(settingInfo, trust_key);
        auto exported = completed.export_file(gState.hardware, "adi.pb");
        write_file_atomic(gState.state_dir + "/store/adi.pb", exported.data(), exported.size());
        gState.store_profile = std::move(completed);
        fprintf(stderr, "x910-anisetted: Store AMD ADI provisioned OK\n");
        return true;
    } catch (const std::exception &e) {
        errOut = std::string("store provision exception: ") + e.what();
        return false;
    }
}

static apple_auth::Profile *ensure_store_hw_provisioned_locked(
    const apple_auth::HardwareId &hw20,
    const std::string &guidUpper40,
    std::string &errOut) {
    ensure_identity_locked();
    auto it = gState.store_hw_profiles.find(guidUpper40);
    if (it != gState.store_hw_profiles.end()) {
        return &it->second;
    }
    std::string dir = gState.state_dir + "/store_hw/" + guidUpper40;
    std::vector<uint8_t> buf;
    if (read_file_all(dir + "/adi.pb", buf)) {
        try {
            auto prof = apple_auth::Profile::import_file(buf, hw20, "adi.pb");
            auto res = gState.store_hw_profiles.emplace(guidUpper40, std::move(prof));
            return &res.first->second;
        } catch (...) {
            // Reprovision below
        }
    }

    int64_t now = (int64_t)time(NULL);
    NSDictionary *hdrs = gsa_control_headers_locked(now);
    long status = 0;
    NSDictionary *lookup = http_plist_request(@"https://gsa.apple.com/grandslam/GsService2/lookup", nil, hdrs, &status, errOut);
    if (!lookup) { errOut = "store_hw lookup failed: " + errOut; return nullptr; }
    NSDictionary *urls = lookup[@"urls"];
    NSString *startUrl = [urls isKindOfClass:NSDictionary.class] ? urls[@"midStartProvisioning"] : nil;
    if (!startUrl.length) { errOut = "missing midStartProvisioning"; return nullptr; }

    NSDictionary *emptyBody = @{@"Header": @{}, @"Request": @{}};
    NSDictionary *startResp = http_plist_request(startUrl, emptyBody, hdrs, &status, errOut);
    if (!startResp) { errOut = "store_hw start failed: " + errOut; return nullptr; }
    NSDictionary *sResp = startResp[@"Response"];
    std::vector<uint8_t> spim;
    if (![sResp isKindOfClass:NSDictionary.class] || !extract_b64_or_data(sResp[@"spim"], spim)) {
        errOut = "store_hw missing spim";
        return nullptr;
    }

    try {
        apple_auth::ProvisioningSession sess(spim, hw20, (uint32_t)now, apple_auth::ProfileKind::store);
        std::string cpimB64 = apple_auth::base64(sess.request());
        NSDictionary *storeHdrs = @{
            @"User-Agent": kStoreUserAgent,
            @"Content-Type": @"application/x-apple-plist",
            @"Accept": @"*/*",
            @"X-Apple-Store-Front": @"143454-8,29",
        };
        NSDictionary *finBody = @{
            @"clientData": [NSString stringWithUTF8String:cpimB64.c_str()],
            @"guid": [NSString stringWithUTF8String:guidUpper40.c_str()],
        };
        NSDictionary *finResp = http_plist_request(kStoreFinishUrl, finBody, storeHdrs, &status, errOut);
        if (!finResp) {
            errOut = "store_hw finish failed: " + errOut;
            return nullptr;
        }
        std::vector<uint8_t> settingInfo, tk;
        if (!extract_b64_or_data(finResp[@"settingInfo"], settingInfo) ||
            !extract_b64_or_data(finResp[@"transportKey"], tk) || tk.size() != 16) {
            errOut = "store_hw missing settingInfo or transportKey";
            return nullptr;
        }
        apple_auth::Block trust_key{};
        memcpy(trust_key.data(), tk.data(), 16);
        auto completed = sess.finish(settingInfo, trust_key);
        auto exported = completed.export_file(hw20, "adi.pb");
        mkdir_p_0700(dir);
        write_file_atomic(dir + "/adi.pb", exported.data(), exported.size());
        auto res = gState.store_hw_profiles.insert_or_assign(guidUpper40, std::move(completed));
        fprintf(stderr, "x910-anisetted: Store HW40 AMD ADI provisioned OK (len=%zu)\n", guidUpper40.size());
        return &res.first->second;
    } catch (const std::exception &e) {
        errOut = std::string("store_hw provision exception: ") + e.what();
        return nullptr;
    }
}

static apple_auth::Profile *load_md_profile_locked(uint64_t dsid) {
    ensure_identity_locked();
    auto it = gState.md_profiles.find(dsid);
    if (it != gState.md_profiles.end()) {
        return &it->second;
    }
    std::string p = gState.state_dir + "/md/" + std::to_string(dsid) + "/adi.pb";
    std::vector<uint8_t> buf;
    if (!read_file_all(p, buf)) return nullptr;
    try {
        auto prof = apple_auth::Profile::import_file(buf, gState.hardware, "adi.pb");
        auto res = gState.md_profiles.emplace(dsid, std::move(prof));
        return &res.first->second;
    } catch (...) {
        return nullptr;
    }
}

static std::map<std::string, std::string> parse_query(const std::string &q) {
    std::map<std::string, std::string> out;
    size_t pos = 0;
    while (pos < q.size()) {
        size_t amp = q.find('&', pos);
        std::string part = (amp == std::string::npos) ? q.substr(pos) : q.substr(pos, amp - pos);
        size_t eq = part.find('=');
        if (eq != std::string::npos && eq > 0) {
            out[part.substr(0, eq)] = part.substr(eq + 1);
        }
        if (amp == std::string::npos) break;
        pos = amp + 1;
    }
    return out;
}

static bool parse_u64(const std::string &s, uint64_t &out) {
    if (s.empty() || s.size() > 20) return false;
    uint64_t v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        uint64_t nv = v * 10ULL + (uint64_t)(c - '0');
        if (nv < v) return false;
        v = nv;
    }
    out = v;
    return true;
}

static std::string sanitize_diag_line(const std::string &raw) {
    std::string cleaned;
    cleaned.reserve(raw.size() < 240 ? raw.size() : 240);
    for (size_t i = 0; i < raw.size() && cleaned.size() < 240; ++i) {
        unsigned char c = (unsigned char)raw[i];
        if (c == '\r' || c == '\n') continue;
        cleaned.push_back((c >= 32 && c < 127) ? (char)c : ' ');
    }
    std::string out;
    out.reserve(cleaned.size() + 16);
    size_t i = 0;
    while (i < cleaned.size()) {
        if (cleaned[i] == ' ') {
            out.push_back(' ');
            ++i;
            continue;
        }
        size_t j = i;
        while (j < cleaned.size() && cleaned[j] != ' ') ++j;
        std::string tok = cleaned.substr(i, j - i);
        bool hasAt = (tok.find('@') != std::string::npos);
        size_t secretChars = 0;
        for (char c : tok) {
            if (isalnum((unsigned char)c) || c == '+' || c == '/' || c == '=') ++secretChars;
        }
        if (hasAt) {
            out.append("<email>");
        } else if (tok.size() >= 28 && secretChars == tok.size()) {
            out.append("<redacted>");
        } else {
            out.append(tok);
        }
        i = j;
    }
    return out;
}

static void send_json(int fd, int status, NSDictionary *obj) {
    NSData *body = [NSJSONSerialization dataWithJSONObject:obj options:0 error:nil] ?: [NSData data];
    const char *reason = (status == 200) ? "OK" : (status == 400 ? "Bad Request" : (status == 404 ? "Not Found" : "Internal Server Error"));
    char hdr[256];
    int hl = snprintf(hdr, sizeof(hdr),
                      "HTTP/1.1 %d %s\r\nContent-Type: application/json\r\nContent-Length: %lu\r\nConnection: close\r\n\r\n",
                      status, reason, (unsigned long)body.length);
    (void)send(fd, hdr, (size_t)hl, 0);
    if (body.length > 0) (void)send(fd, body.bytes, body.length, 0);
}

static void handle_client(int fd) {
    @autoreleasepool {
        struct timeval tv = {8, 0};
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));

        std::string raw;
        raw.reserve(4096);
        char buf[4096];
        size_t header_end = std::string::npos;
        size_t content_len = 0;
        const size_t kMaxReqBytes = 262144;

        while (raw.size() < kMaxReqBytes) {
            ssize_t n = recv(fd, buf, sizeof(buf), 0);
            if (n <= 0) break;
            raw.append(buf, (size_t)n);
            if (header_end == std::string::npos) {
                size_t p = raw.find("\r\n\r\n");
                if (p != std::string::npos) {
                    header_end = p + 4;
                    std::string hdrs = raw.substr(0, p);
                    for (size_t i = 0; i < hdrs.size(); ++i) hdrs[i] = (char)tolower((unsigned char)hdrs[i]);
                    size_t cl = hdrs.find("content-length:");
                    if (cl != std::string::npos) {
                        content_len = (size_t)strtoull(hdrs.c_str() + cl + 15, nullptr, 10);
                        if (content_len > kMaxReqBytes) {
                            send_json(fd, 400, @{@"ok": @NO, @"error": @"body too large"});
                            close(fd);
                            return;
                        }
                    }
                }
            }
            if (header_end != std::string::npos && raw.size() >= header_end + content_len) {
                break;
            }
        }
        if (header_end == std::string::npos) { close(fd); return; }

        char method[16] = {}, rawPath[512] = {};
        if (sscanf(raw.c_str(), "%15s %511s", method, rawPath) != 2) {
            send_json(fd, 400, @{@"ok": @NO, @"error": @"bad request"});
            close(fd);
            return;
        }
        std::string fullPath(rawPath);
        std::string path = fullPath;
        std::map<std::string, std::string> query;
        size_t qpos = fullPath.find('?');
        if (qpos != std::string::npos) {
            path = fullPath.substr(0, qpos);
            query = parse_query(fullPath.substr(qpos + 1));
        }
        std::vector<uint8_t> reqBody;
        if (content_len > 0 && raw.size() >= header_end + content_len) {
            reqBody.assign((const uint8_t *)raw.data() + header_end,
                           (const uint8_t *)raw.data() + header_end + content_len);
        }

        if (path == "/health") {
            send_json(fd, 200, @{@"ok": @YES, @"service": @"x910-anisetted", @"schema": @(kIdentitySchemaVersion)});
            close(fd);
            return;
        }

        if (path == "/reprovision") {
            std::lock_guard<std::mutex> lk(gState.mu);
            ensure_identity_locked();
            gState.gs_profile.reset();
            unlink((gState.state_dir + "/gs/adi.pb").c_str());
            std::string err;
            if (!ensure_gs_provisioned_locked(err)) {
                send_json(fd, 502, @{@"ok": @NO, @"error": [NSString stringWithUTF8String:err.c_str()]});
            } else {
                send_json(fd, 200, @{@"ok": @YES, @"reprovisioned": @YES});
            }
            close(fd);
            return;
        }

        if (path == "/" || path == "/anisette") {
            std::lock_guard<std::mutex> lk(gState.mu);
            std::string err;
            if (!ensure_gs_provisioned_locked(err)) {
                send_json(fd, 502, @{@"ok": @NO, @"error": [NSString stringWithUTF8String:err.c_str()]});
                close(fd);
                return;
            }
            int64_t now = (int64_t)time(NULL);
            uint32_t ctr = apple_auth::time_counter(now);
            std::string otp = gState.gs_profile->otp_header(ctr);
            std::string mid = gState.gs_profile->machine_id_header();
            NSString *devId = [NSString stringWithUTF8String:gState.device_id.c_str()];
            std::string luHex = sha256_hex_lower(gState.device_id);
            NSString *lu = [NSString stringWithUTF8String:luHex.c_str()];
            send_json(fd, 200, @{
                @"ok": @YES,
                @"X-Apple-I-MD": [NSString stringWithUTF8String:otp.c_str()],
                @"X-Apple-I-MD-M": [NSString stringWithUTF8String:mid.c_str()],
                @"X-Apple-I-MD-RINFO": [NSString stringWithUTF8String:gState.routing_info.c_str()],
                @"X-Apple-I-MD-LU": lu,
                @"X-Apple-I-Client-Time": [NSString stringWithUTF8String:iso_utc_now(now).c_str()],
                @"X-Apple-I-TimeZone": @"UTC",
                @"X-Apple-Locale": @"es_ES",
                @"X-X910-GSA-Client-Info": kGsaClientInfo,
                @"X-X910-GSA-Device-Id": devId,
            });
            close(fd);
            return;
        }

        if (path == "/store") {
            std::lock_guard<std::mutex> lk(gState.mu);
            std::string err;
            auto hit = query.find("hw");
            if (hit != query.end() && !hit->second.empty()) {
                std::vector<uint8_t> hwVec;
                if (!hex_to_bytes(hit->second, hwVec) || hwVec.size() != 20) {
                    send_json(fd, 400, @{@"ok": @NO, @"error": @"hw must be 40 hex chars"});
                    close(fd);
                    return;
                }
                apple_auth::HardwareId hw20{};
                memcpy(hw20.data(), hwVec.data(), 20);
                std::string guidUpper40 = bytes_to_hex_upper(hw20.data(), 20);
                apple_auth::Profile *prof = ensure_store_hw_provisioned_locked(hw20, guidUpper40, err);
                if (!prof) {
                    send_json(fd, 502, @{@"ok": @NO, @"error": [NSString stringWithUTF8String:err.c_str()]});
                    close(fd);
                    return;
                }
                int64_t now = (int64_t)time(NULL);
                uint32_t ctr = apple_auth::time_counter(now);
                std::string otp = prof->otp_header(ctr);
                std::string mid = prof->machine_id_header();
                send_json(fd, 200, @{
                    @"ok": @YES,
                    @"X-Apple-AMD": [NSString stringWithUTF8String:otp.c_str()],
                    @"X-Apple-AMD-M": [NSString stringWithUTF8String:mid.c_str()],
                    @"X-Apple-AMD-RINFO": [NSString stringWithUTF8String:gState.routing_info.c_str()],
                });
                close(fd);
                return;
            }
            if (!ensure_store_provisioned_locked(err)) {
                send_json(fd, 502, @{@"ok": @NO, @"error": [NSString stringWithUTF8String:err.c_str()]});
                close(fd);
                return;
            }
            int64_t now = (int64_t)time(NULL);
            uint32_t ctr = apple_auth::time_counter(now);
            std::string otp = gState.store_profile->otp_header(ctr);
            std::string mid = gState.store_profile->machine_id_header();
            send_json(fd, 200, @{
                @"ok": @YES,
                @"X-Apple-AMD": [NSString stringWithUTF8String:otp.c_str()],
                @"X-Apple-AMD-M": [NSString stringWithUTF8String:mid.c_str()],
                @"X-Apple-AMD-RINFO": [NSString stringWithUTF8String:gState.routing_info.c_str()],
            });
            close(fd);
            return;
        }

        if (path == "/store/erase") {
            std::lock_guard<std::mutex> lk(gState.mu);
            ensure_identity_locked();
            auto hit = query.find("hw");
            if (hit != query.end() && !hit->second.empty()) {
                std::vector<uint8_t> hwVec;
                if (hex_to_bytes(hit->second, hwVec) && hwVec.size() == 20) {
                    std::string guidUpper40 = bytes_to_hex_upper(hwVec.data(), 20);
                    gState.store_hw_profiles.erase(guidUpper40);
                    unlink((gState.state_dir + "/store_hw/" + guidUpper40 + "/adi.pb").c_str());
                }
                send_json(fd, 200, @{@"ok": @YES});
                close(fd);
                return;
            }
            gState.store_profile.reset();
            unlink((gState.state_dir + "/store/adi.pb").c_str());
            send_json(fd, 200, @{@"ok": @YES});
            close(fd);
            return;
        }

        if (path == "/md") {
            std::lock_guard<std::mutex> lk(gState.mu);
            auto dit = query.find("dsid");
            if (dit != query.end()) {
                uint64_t dsid = 0;
                if (!parse_u64(dit->second, dsid) || dsid == 0) {
                    send_json(fd, 400, @{@"ok": @NO, @"error": @"invalid dsid"});
                    close(fd);
                    return;
                }
                apple_auth::Profile *prof = load_md_profile_locked(dsid);
                if (!prof) {
                    send_json(fd, 404, @{@"ok": @NO, @"error": @"unprovisioned"});
                    close(fd);
                    return;
                }
                int64_t now = (int64_t)time(NULL);
                uint32_t ctr = apple_auth::time_counter(now);
                send_json(fd, 200, @{
                    @"ok": @YES,
                    @"X-Apple-MD": [NSString stringWithUTF8String:prof->otp_header(ctr).c_str()],
                    @"X-Apple-MD-M": [NSString stringWithUTF8String:prof->machine_id_header().c_str()],
                });
                close(fd);
                return;
            }
            // No dsid param: fallback to device store profile
            std::string err;
            if (!ensure_store_provisioned_locked(err)) {
                send_json(fd, 502, @{@"ok": @NO, @"error": [NSString stringWithUTF8String:err.c_str()]});
                close(fd);
                return;
            }
            int64_t now = (int64_t)time(NULL);
            uint32_t ctr = apple_auth::time_counter(now);
            send_json(fd, 200, @{
                @"ok": @YES,
                @"X-Apple-MD": [NSString stringWithUTF8String:gState.store_profile->otp_header(ctr).c_str()],
                @"X-Apple-MD-M": [NSString stringWithUTF8String:gState.store_profile->machine_id_header().c_str()],
            });
            close(fd);
            return;
        }

        if (path == "/md/erase") {
            std::lock_guard<std::mutex> lk(gState.mu);
            ensure_identity_locked();
            uint64_t dsid = 0;
            auto dit = query.find("dsid");
            if (dit == query.end() || !parse_u64(dit->second, dsid) || dsid == 0) {
                send_json(fd, 400, @{@"ok": @NO, @"error": @"missing dsid"});
                close(fd);
                return;
            }
            gState.md_profiles.erase(dsid);
            unlink((gState.state_dir + "/md/" + std::to_string(dsid) + "/adi.pb").c_str());
            send_json(fd, 200, @{@"ok": @YES});
            close(fd);
            return;
        }

        if (path == "/store/start" || path == "/md/start") {
            std::lock_guard<std::mutex> lk(gState.mu);
            ensure_identity_locked();
            if (reqBody.empty()) {
                send_json(fd, 400, @{@"ok": @NO, @"error": @"empty spim"});
                close(fd);
                return;
            }
            try {
                uint32_t now = (uint32_t)time(NULL);
                auto sess = std::make_unique<apple_auth::ProvisioningSession>(
                    reqBody, gState.hardware, now, apple_auth::ProfileKind::store);
                std::string cpimB64 = apple_auth::base64(sess->request());
                if (gState.pending_sessions.size() > 32) {
                    gState.pending_sessions.erase(gState.pending_sessions.begin());
                }
                uint32_t sid = ++gState.next_sid;
                if (sid == 0) sid = ++gState.next_sid;
                gState.pending_sessions[sid] = std::move(sess);
                send_json(fd, 200, @{
                    @"ok": @YES,
                    @"session_id": @(sid),
                    @"cpim": [NSString stringWithUTF8String:cpimB64.c_str()],
                });
            } catch (const std::exception &e) {
                send_json(fd, 500, @{@"ok": @NO, @"error": [NSString stringWithUTF8String:e.what()]});
            }
            close(fd);
            return;
        }

        if (path == "/store/finish" || path == "/md/finish") {
            std::lock_guard<std::mutex> lk(gState.mu);
            ensure_identity_locked();
            uint64_t sid64 = 0;
            auto sit = query.find("session_id");
            if (sit == query.end() || !parse_u64(sit->second, sid64) || sid64 == 0 || sid64 > UINT32_MAX) {
                send_json(fd, 400, @{@"ok": @NO, @"error": @"missing session_id"});
                close(fd);
                return;
            }
            uint64_t dsid = 0;
            if (path == "/md/finish") {
                auto dit = query.find("dsid");
                if (dit == query.end() || !parse_u64(dit->second, dsid) || dsid == 0) {
                    send_json(fd, 400, @{@"ok": @NO, @"error": @"missing dsid"});
                    close(fd);
                    return;
                }
            }
            auto it = gState.pending_sessions.find((uint32_t)sid64);
            if (it == gState.pending_sessions.end()) {
                send_json(fd, 404, @{@"ok": @NO, @"error": @"unknown session_id"});
                close(fd);
                return;
            }
            NSData *bodyData = [NSData dataWithBytes:reqBody.data() length:reqBody.size()];
            id parsed = bodyData.length ? [NSJSONSerialization JSONObjectWithData:bodyData options:0 error:nil] : nil;
            if (![parsed isKindOfClass:NSDictionary.class]) {
                send_json(fd, 400, @{@"ok": @NO, @"error": @"invalid json"});
                close(fd);
                return;
            }
            NSDictionary *dict = (NSDictionary *)parsed;
            std::vector<uint8_t> si, tk;
            if (!extract_b64_or_data(dict[@"settingInfo"], si) ||
                !extract_b64_or_data(dict[@"transportKey"], tk) || tk.size() != 16) {
                send_json(fd, 400, @{@"ok": @NO, @"error": @"missing settingInfo/transportKey"});
                close(fd);
                return;
            }
            try {
                apple_auth::Block trust_key{};
                memcpy(trust_key.data(), tk.data(), 16);
                auto completed = it->second->finish(si, trust_key);
                gState.pending_sessions.erase(it);
                auto exported = completed.export_file(gState.hardware, "adi.pb");
                if (path == "/store/finish") {
                    mkdir_p_0700(gState.state_dir + "/store");
                    write_file_atomic(gState.state_dir + "/store/adi.pb", exported.data(), exported.size());
                    gState.store_profile = std::move(completed);
                    fprintf(stderr, "x910-anisetted: /store/finish persisted OK\n");
                } else {
                    std::string dir = gState.state_dir + "/md/" + std::to_string(dsid);
                    mkdir_p_0700(dir);
                    write_file_atomic(dir + "/adi.pb", exported.data(), exported.size());
                    gState.md_profiles.insert_or_assign(dsid, std::move(completed));
                    fprintf(stderr, "x910-anisetted: /md/finish persisted OK (dsid present)\n");
                }
                send_json(fd, 200, @{@"ok": @YES});
            } catch (const std::exception &e) {
                gState.pending_sessions.erase(it);
                send_json(fd, 500, @{@"ok": @NO, @"error": [NSString stringWithUTF8String:e.what()]});
            }
            close(fd);
            return;
        }

        if (path == "/kbsync") {
            std::lock_guard<std::mutex> lk(gState.mu);
            ensure_identity_locked();
            uint64_t dsid = 0;
            auto dit = query.find("dsid");
            if (dit == query.end() || !parse_u64(dit->second, dsid) || dsid == 0) {
                send_json(fd, 400, @{@"ok": @NO, @"error": @"missing dsid"});
                close(fd);
                return;
            }
            std::vector<uint8_t> hwBytes;
            auto hit = query.find("hw");
            if (hit != query.end() && !hit->second.empty()) {
                std::vector<uint8_t> parsedHw;
                if (hex_to_bytes(hit->second, parsedHw) && (parsedHw.size() == 6 || parsedHw.size() == 20)) {
                    hwBytes = std::move(parsedHw);
                }
            }
            if (hwBytes.empty()) {
                if (!hex_to_bytes(gState.guid, hwBytes) || hwBytes.size() != 6) {
                    hwBytes.assign(gState.hardware.begin(), gState.hardware.begin() + 6);
                }
            }
            try {
                auto pkt = apple_auth::generate_kbsync(dsid, hwBytes);
                std::string b64 = apple_auth::base64(pkt);
                std::string guidUpper = bytes_to_hex_upper(hwBytes.data(), hwBytes.size());
                send_json(fd, 200, @{
                    @"ok": @YES,
                    @"kbsync": [NSString stringWithUTF8String:b64.c_str()],
                    @"guid": [NSString stringWithUTF8String:guidUpper.c_str()],
                });
            } catch (const std::exception &e) {
                send_json(fd, 500, @{@"ok": @NO, @"error": [NSString stringWithUTF8String:e.what()]});
            }
            close(fd);
            return;
        }

        if (path == "/diag") {
            if (strcmp(method, "POST") == 0) {
                std::string bodyStr(reqBody.begin(), reqBody.end());
                std::string line = sanitize_diag_line(bodyStr);
                if (!line.empty()) {
                    time_t now = time(NULL);
                    struct tm gmt{};
                    gmtime_r(&now, &gmt);
                    char ts[16];
                    snprintf(ts, sizeof(ts), "%02d:%02d:%02d ", gmt.tm_hour, gmt.tm_min, gmt.tm_sec);
                    std::lock_guard<std::mutex> lk(gState.mu);
                    gState.diag_lines.push_back(std::string(ts) + line);
                    if (gState.diag_lines.size() > 200) {
                        gState.diag_lines.erase(gState.diag_lines.begin());
                    }
                }
                send_json(fd, 200, @{@"ok": @YES});
                close(fd);
                return;
            }
            std::vector<std::string> copyLines;
            {
                std::lock_guard<std::mutex> lk(gState.mu);
                copyLines = gState.diag_lines;
                auto cit = query.find("clear");
                if (cit != query.end() && cit->second == "1") {
                    gState.diag_lines.clear();
                }
            }
            NSMutableArray *arr = [NSMutableArray arrayWithCapacity:copyLines.size()];
            for (const auto &s : copyLines) {
                [arr addObject:[NSString stringWithUTF8String:s.c_str()] ?: @""];
            }
            send_json(fd, 200, @{@"ok": @YES, @"count": @(arr.count), @"lines": arr});
            close(fd);
            return;
        }

        send_json(fd, 404, @{@"ok": @NO, @"error": @"not found"});
        close(fd);
    }
}

int main(int argc, char **argv) {
    signal(SIGPIPE, SIG_IGN);
    const char *envDir = getenv("X910_ADI_DIR");
    gState.state_dir = (envDir && envDir[0]) ? envDir : kDefaultStateDir;
    uint16_t port = kDefaultPort;
    const char *envPort = getenv("X910_ADI_PORT");
    if (envPort && envPort[0]) {
        int p = atoi(envPort);
        if (p > 0 && p < 65536) port = (uint16_t)p;
    }
    (void)argc; (void)argv;

    int sfd = socket(AF_INET, SOCK_STREAM, 0);
    if (sfd < 0) { perror("socket"); return 1; }
    int one = 1;
    setsockopt(sfd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
    struct sockaddr_in addr{};
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    addr.sin_port = htons(port);
    if (bind(sfd, (struct sockaddr *)&addr, sizeof(addr)) != 0) {
        perror("bind 127.0.0.1");
        return 1;
    }
    if (listen(sfd, 16) != 0) {
        perror("listen");
        return 1;
    }
    fprintf(stderr, "x910-anisetted: listening on 127.0.0.1:%u (state=%s schema=%d)\n",
            port, gState.state_dir.c_str(), kIdentitySchemaVersion);
    for (;;) {
        int cfd = accept(sfd, NULL, NULL);
        if (cfd < 0) {
            if (errno == EINTR) continue;
            usleep(50000);
            continue;
        }
        handle_client(cfd);
    }
    return 0;
}
