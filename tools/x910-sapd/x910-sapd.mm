// SPDX-License-Identifier: MIT
// x910-sapd: pure native arm64e loopback SAP 200 HTTP request signer for SM-X910 iPadOS 27.
// Uses clean-room MIT apple-auth SapSession (C++20) + MbedTLS crypto.
// Zero Unicorn emulation, zero JIT/mprotect, zero proprietary binaries, zero DRM decryption.
// Listens strictly on 127.0.0.1:8099 (POST /sign, GET /health, GET /healthz).

#import <Foundation/Foundation.h>
#include <apple_auth/core.hpp>

#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#include <memory>
#include <mutex>
#include <string>
#include <vector>

static const uint16_t kDefaultPort = 8099;
static NSString *const kCertUrl = @"https://s.mzstatic.com/sap/setupCert.plist";
static NSString *const kSetupUrl = @"https://fpinit.itunes.apple.com/v1/signSapSetup/legacy";
static NSString *const kUserAgent = @"X910 sapd/1.0 (SAP client)";

static std::mutex gMu;
static std::unique_ptr<apple_auth::SapSession> gSession;
static time_t gSessionCreated = 0;

static NSData *http_request(NSString *urlStr, NSData *postBody, NSString *contentType, long *statusOut, std::string &errOut) {
    NSURL *url = [NSURL URLWithString:urlStr];
    if (!url) { errOut = "invalid url"; return nil; }
    NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:url
                                                       cachePolicy:NSURLRequestReloadIgnoringLocalCacheData
                                                   timeoutInterval:20.0];
    req.HTTPMethod = postBody ? @"POST" : @"GET";
    [req setValue:kUserAgent forHTTPHeaderField:@"User-Agent"];
    if (contentType) [req setValue:contentType forHTTPHeaderField:@"Content-Type"];
    if (postBody) req.HTTPBody = postBody;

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

    if (statusOut) *statusOut = httpResp ? (long)httpResp.statusCode : 0;
    if (netErr) { errOut = netErr.localizedDescription.UTF8String ?: "network error"; return nil; }
    if (!httpResp || httpResp.statusCode != 200 || !respData.length) {
        errOut = "HTTP " + std::to_string(httpResp ? (long)httpResp.statusCode : 0);
        return nil;
    }
    return respData;
}

static bool plist_extract_data(NSData *plistData, NSString *key, std::vector<uint8_t> &out) {
    id obj = [NSPropertyListSerialization propertyListWithData:plistData options:0 format:nil error:nil];
    if (![obj isKindOfClass:NSDictionary.class]) return false;
    id val = ((NSDictionary *)obj)[key];
    if (![val isKindOfClass:NSData.class] || [(NSData *)val length] == 0) return false;
    NSData *d = (NSData *)val;
    out.assign((const uint8_t *)d.bytes, (const uint8_t *)d.bytes + d.length);
    return true;
}

static bool ensure_session_locked(std::string &errOut) {
    time_t now = time(NULL);
    // Refresh session after 50 minutes to prevent server-side expiration
    if (gSession && gSession->ready() && (now - gSessionCreated) < 3000) {
        return true;
    }
    gSession.reset();

    long st = 0;
    NSData *certPlist = http_request(kCertUrl, nil, nil, &st, errOut);
    if (!certPlist) { errOut = "cert fetch: " + errOut; return false; }
    std::vector<uint8_t> cert;
    if (!plist_extract_data(certPlist, @"sign-sap-setup-cert", cert)) {
        errOut = "cert plist missing sign-sap-setup-cert";
        return false;
    }

    try {
        auto pending = std::make_unique<apple_auth::SapSession>(cert, apple_auth::SapPlatform::macos);
        auto reqBytes = pending->request();
        NSData *reqData = [NSData dataWithBytes:reqBytes.data() length:reqBytes.size()];
        NSDictionary *env = @{@"sign-sap-setup-buffer": reqData};
        NSData *xml = [NSPropertyListSerialization dataWithPropertyList:env
                                                                 format:NSPropertyListXMLFormat_v1_0
                                                                options:0
                                                                  error:nil];
        if (!xml) { errOut = "serialize sap setup plist failed"; return false; }

        NSData *replyPlist = http_request(kSetupUrl, xml, @"application/x-plist", &st, errOut);
        if (!replyPlist) { errOut = "sap setup post: " + errOut; return false; }
        std::vector<uint8_t> replyBuf;
        if (!plist_extract_data(replyPlist, @"sign-sap-setup-buffer", replyBuf)) {
            errOut = "setup plist missing sign-sap-setup-buffer";
            return false;
        }
        pending->finish(replyBuf);
        if (!pending->ready()) {
            errOut = "sap session not ready after finish";
            return false;
        }
        gSession = std::move(pending);
        gSessionCreated = now;
        fprintf(stderr, "x910-sapd: SAP 200 session established (cert=%zuB reply=%zuB)\n", cert.size(), replyBuf.size());
        return true;
    } catch (const std::exception &e) {
        errOut = std::string("sap exception: ") + e.what();
        return false;
    }
}

static void send_resp(int fd, int status, const char *ctype, const void *body, size_t len) {
    const char *reason = (status == 200) ? "OK" : (status == 404 ? "Not Found" : "Bad Gateway");
    char hdr[256];
    int hl = snprintf(hdr, sizeof(hdr),
                      "HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %zu\r\nConnection: close\r\n\r\n",
                      status, reason, ctype, len);
    (void)send(fd, hdr, (size_t)hl, 0);
    if (body && len > 0) (void)send(fd, body, len, 0);
}

static void handle_client(int fd) {
    @autoreleasepool {
        struct timeval tv = {10, 0};
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));

        std::vector<uint8_t> req;
        uint8_t tmp[4096];
        size_t hdrEnd = 0;
        size_t contentLen = 0;
        bool gotHdr = false;

        while (req.size() < 2 * 1024 * 1024) {
            ssize_t n = recv(fd, tmp, sizeof(tmp), 0);
            if (n <= 0) break;
            req.insert(req.end(), tmp, tmp + n);
            if (!gotHdr) {
                for (size_t i = 0; i + 3 < req.size(); i++) {
                    if (req[i] == '\r' && req[i + 1] == '\n' && req[i + 2] == '\r' && req[i + 3] == '\n') {
                        gotHdr = true;
                        hdrEnd = i + 4;
                        std::string h((const char *)req.data(), i);
                        // Case-insensitive Content-Length scan
                        std::string hl = h;
                        for (char &c : hl) if (c >= 'A' && c <= 'Z') c += ('a' - 'A');
                        size_t pos = hl.find("content-length:");
                        if (pos != std::string::npos) {
                            contentLen = (size_t)strtoull(hl.c_str() + pos + 15, NULL, 10);
                        }
                        break;
                    }
                }
            }
            if (gotHdr && req.size() >= hdrEnd + contentLen) break;
        }
        if (!gotHdr) { close(fd); return; }

        char method[16] = {}, path[128] = {};
        std::string firstLine((const char *)req.data(), std::min(hdrEnd, (size_t)256));
        if (sscanf(firstLine.c_str(), "%15s %127s", method, path) != 2) {
            close(fd);
            return;
        }
        char *q = strchr(path, '?');
        if (q) *q = '\0';

        if (!strcmp(path, "/health") || !strcmp(path, "/healthz")) {
            const char *ok = "{\"ok\":true,\"service\":\"x910-sapd\",\"arch\":\"arm64e\"}\n";
            send_resp(fd, 200, "application/json", ok, strlen(ok));
            close(fd);
            return;
        }

        if (!strcmp(path, "/sign") && !strcmp(method, "POST")) {
            size_t bodyAvail = req.size() > hdrEnd ? std::min(contentLen, req.size() - hdrEnd) : 0;
            std::span<const uint8_t> payload(req.data() + hdrEnd, bodyAvail);
            std::lock_guard<std::mutex> lk(gMu);
            std::string err;
            for (int attempt = 0; attempt < 2; attempt++) {
                if (!ensure_session_locked(err)) {
                    gSession.reset();
                    continue;
                }
                try {
                    auto sig = gSession->sign(payload);
                    if (!sig.empty()) {
                        send_resp(fd, 200, "application/octet-stream", sig.data(), sig.size());
                        close(fd);
                        return;
                    }
                } catch (const std::exception &e) {
                    err = e.what();
                    gSession.reset();
                }
            }
            fprintf(stderr, "x910-sapd: sign failed: %s\n", err.c_str());
            send_resp(fd, 502, "text/plain", err.c_str(), err.size());
            close(fd);
            return;
        }

        const char *nf = "not found\n";
        send_resp(fd, 404, "text/plain", nf, strlen(nf));
        close(fd);
    }
}

int main(int argc, char **argv) {
    signal(SIGPIPE, SIG_IGN);
    (void)argc; (void)argv;
    uint16_t port = kDefaultPort;
    const char *envPort = getenv("X910_SAPD_PORT");
    if (envPort && envPort[0]) {
        int p = atoi(envPort);
        if (p > 0 && p < 65536) port = (uint16_t)p;
    }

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
    fprintf(stderr, "x910-sapd: native arm64e SAP 200 signer listening on 127.0.0.1:%u\n", port);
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
