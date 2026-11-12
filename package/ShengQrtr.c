/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* The IPC router link to the audio DSP (GLINK channel "IPCRTR", which the DSP opens) and the service locator on it. The DSP's protection
 * domains (audio, charger, sensors) ask the application processor's locator which domains provide a service before they start; the
 * battery manager runs in the charger domain. Started with sheng-adsp=2. Everything runs in the DSP thread's callbacks: each packet is
 * handled at once and any answer is queued with sheng_adsp_send, so nothing here waits. */
#include <stddef.h>
#include <stdint.h>
#include "QcomQrtr.h"
#include "ShengAdsp.h"

/* [0] stage (1 channel registered, 2 link up, 3 the DSP's hello, negative: registration failed), [1] packets in, [2] data packets in,
 * [3] bad packets, [4] packets out, [5] sends refused, [6] locator requests, [7] locator answers, [8] the DSP's node, [9] services the
 * DSP announced, [10] link ups, [11] link downs, [12] data for ports we do not have, [13] the last locator request's service name
 * length | its first byte << 8 */
volatile int32_t native_qrtr_stats[16];
/* the services the DSP announced, as service:instance in hex */
char native_qrtr_text[96];

enum {kLocalNode = 1, kLocatorPort = 1};

/* r74: as the device's pd-mapper files (apnhlos image/adspr, adsps, adspua, cdspr.jsn): every one of those domains provides tms/servreg */
static const char *const kAudio[] = {"avs/audio", "tms/servreg", NULL};
static const char *const kServreg[] = {"tms/servreg", NULL};
static const char *const kGps[] = {"gps/gps_service", NULL};
static const QcomPdDomain kDomains[] = {
    {"msm/adsp/audio_pd", 74, kAudio},   {"msm/adsp/root_pd", 74, kServreg}, {"msm/adsp/charger_pd", 74, NULL},
    {"msm/adsp/sensor_pd", 74, kServreg}, {"msm/cdsp/root_pd", 76, kServreg}, {"msm/modem/root_pd", 180, kGps},
};

static QcomQrtr gQrtr;
static ShengAdspChannel *gChannel;

/* r72: our client port for the sensors' QMI service 0x190 (SSC). The DSP thread copies each data packet sent to it into a small ring;
 * kern.x910_ssc (X910FastRpc.cpp) sends requests and pops what arrived. One producer (DSP thread), one consumer (the sysctl, serialised). */
enum {kSscService = 0x190, kClientPort = 0x4910, kRingSlots = 16, kSlotBytes = 2048};
static uint8_t *volatile gRing;   /* kRingSlots x kSlotBytes from the kernel heap (a static ring overlapped the fileset's retained segments) */
static uint32_t gRingLen[kRingSlots];
static volatile uint32_t gRingHead, gRingTail;
volatile int32_t native_ssc_stats[8];   /* [0] packets in, [1] dropped (ring full), [2] too long, [3] sent, [4] send failures, [5] no service */

static void sscReceive(void *context, QcomQrtr *q, uint32_t port, uint32_t node, uint32_t from, const uint8_t *data, uint32_t length)
{
    (void)context; (void)q; (void)port; (void)node; (void)from;
    native_ssc_stats[0]++;
    uint8_t *ring = gRing;
    if (!ring) {native_ssc_stats[1]++; return;}
    if (length > kSlotBytes) {native_ssc_stats[2]++; length = kSlotBytes;}
    const uint32_t head = gRingHead;
    if (head - gRingTail >= kRingSlots) {native_ssc_stats[1]++; return;}
    for (uint32_t i = 0; i < length; ++i) ring[(head % kRingSlots) * kSlotBytes + i] = data[i];
    gRingLen[head % kRingSlots] = length;
    __atomic_store_n(&gRingHead, head + 1, __ATOMIC_RELEASE);
}

/* The ring's memory (kRingSlots * kSlotBytes bytes), given once by X910FastRpc.cpp before kern.x910_ssc exists. */
void sheng_qrtr_ssc_ring(uint8_t *memory)
{
    __atomic_store_n(&gRing, memory, __ATOMIC_RELEASE);
}

/* 0 when queued, -1 without the service, -2 when the link refused it. */
int sheng_qrtr_ssc_send(const uint8_t *qmi, uint32_t length)
{
    const int i = qcom_qrtr_find_remote(&gQrtr, kSscService);
    if (i < 0) {native_ssc_stats[5]++; return -1;}
    if (qcom_qrtr_send_data(&gQrtr, kClientPort, gQrtr.remote[i].node, gQrtr.remote[i].port, qmi, length)) {native_ssc_stats[4]++; return -2;}
    native_ssc_stats[3]++;
    return 0;
}

/* The oldest received message into out (at most cap bytes): its length, 0 when none. */
uint32_t sheng_qrtr_ssc_pop(uint8_t *out, uint32_t cap)
{
    const uint32_t tail = gRingTail;
    if (!gRing || tail == __atomic_load_n(&gRingHead, __ATOMIC_ACQUIRE)) return 0;
    uint32_t n = gRingLen[tail % kRingSlots];
    if (n > cap) n = cap;
    for (uint32_t i = 0; i < n; ++i) out[i] = gRing[(tail % kRingSlots) * kSlotBytes + i];
    __atomic_store_n(&gRingTail, tail + 1, __ATOMIC_RELEASE);
    return n;
}

static int send(void *context, const uint8_t *packet, uint32_t length)
{
    (void)context;
    return sheng_adsp_send(gChannel, packet, length) ? -1 : 0;
}

static void hex(char *out, unsigned *at, unsigned cap, uint32_t value)
{
    char digits[8];
    unsigned n = 0;
    do {digits[n++] = "0123456789abcdef"[value & 15]; value >>= 4;} while (value && n < 8);
    while (n && *at + 1 < cap) out[(*at)++] = digits[--n];
}

static void counters(void)
{
    native_qrtr_stats[1] = (int32_t)gQrtr.rx_packets;
    native_qrtr_stats[2] = (int32_t)gQrtr.rx_data;
    native_qrtr_stats[3] = (int32_t)gQrtr.rx_bad;
    native_qrtr_stats[4] = (int32_t)gQrtr.tx_packets;
    native_qrtr_stats[5] = (int32_t)gQrtr.tx_refused;
    native_qrtr_stats[8] = gQrtr.hello_received ? (int32_t)gQrtr.remote_node : -1;
    native_qrtr_stats[9] = (int32_t)gQrtr.remote_count;
    native_qrtr_stats[12] = (int32_t)gQrtr.rx_unrouted;
    if (gQrtr.hello_received && native_qrtr_stats[0] == 2) native_qrtr_stats[0] = 3;
    unsigned at = 0;
    const unsigned cap = sizeof native_qrtr_text;
    for (uint32_t i = 0; i < gQrtr.remote_count && at + 4 < cap; ++i) {
        if (at) native_qrtr_text[at++] = ' ';
        hex(native_qrtr_text, &at, cap, gQrtr.remote[i].service);
        if (at + 1 < cap) native_qrtr_text[at++] = ':';
        hex(native_qrtr_text, &at, cap, gQrtr.remote[i].instance);
    }
    native_qrtr_text[at] = 0;
    /* rot3: [14] the sensors' QMI service 0x190 (SSC) announced: 1 + its index, [15] its node << 16 | port */
    native_qrtr_stats[14] = 0;
    for (uint32_t i = 0; i < gQrtr.remote_count; ++i)
        if (gQrtr.remote[i].service == 0x190) {native_qrtr_stats[14] = (int32_t)(i + 1);
            native_qrtr_stats[15] = (int32_t)((gQrtr.remote[i].node << 16) | (gQrtr.remote[i].port & 0xffff)); break;}
}

/* r73: what each locator request asked (message id, TLV 1 and TLV 2 text, answered or not), for IODeviceTree:/chosen x910-servloc-text */
char native_servloc_text[640];   /* r75: room for a whole failure reason (PFR) */
static unsigned gServlocAt;
static void servlocNote(const char *s, unsigned n)
{
    for (unsigned i = 0; i < n && gServlocAt + 2 < sizeof native_servloc_text; ++i)
        native_servloc_text[gServlocAt++] = (s[i] >= 32 && s[i] < 127) ? s[i] : '.';
    native_servloc_text[gServlocAt] = 0;
}

static void locator(void *context, QcomQrtr *q, uint32_t port, uint32_t node, uint32_t from, const uint8_t *data, uint32_t length)
{
    (void)context;
    uint8_t answer[480];
    QcomQmiMessage m;
    uint32_t size = 0;
    native_qrtr_stats[6]++;
    if (!qcom_qmi_parse(data, length, &m)) {
        const uint8_t *name = qcom_qmi_tlv(&m, 0x01, &size);
        if (name) native_qrtr_stats[13] = (int32_t)(size | (size ? (uint32_t)name[0] << 8 : 0));
    }
    const uint32_t n = qcom_servloc_answer(kDomains, sizeof kDomains / sizeof kDomains[0], data, length, answer, sizeof answer);
    const int sent = n && !qcom_qrtr_send_data(q, port, node, from, answer, n);
    if (sent) native_qrtr_stats[7]++;
    {
        QcomQmiMessage lm;
        char head[12];
        unsigned h = 0;
        const uint16_t id = qcom_qmi_parse(data, length, &lm) ? 0xffff : lm.message;
        head[h++] = '[';
        head[h++] = "0123456789abcdef"[(id >> 4) & 15]; head[h++] = "0123456789abcdef"[id & 15];
        head[h++] = sent ? '+' : (n ? '!' : '-');
        servlocNote(head, h);
        if (id != 0xffff) {
            uint32_t s1 = 0, s2 = 0;
            const uint8_t *t1 = qcom_qmi_tlv(&lm, 0x01, &s1), *t2 = qcom_qmi_tlv(&lm, 0x02, &s2);
            if (t1) servlocNote((const char *)t1, s1 > 40 ? 40 : s1);
            if (t2) {servlocNote("|", 1); servlocNote((const char *)t2, s2 > 400 ? 400 : s2);}
        }
        servlocNote("]", 1);
    }
}

static void linkState(void *context, int up)
{
    (void)context;
    if (up) {
        native_qrtr_stats[10]++;
        /* a fresh link: forget the old one's hello and services, keep ours */
        gQrtr.hello_sent = gQrtr.hello_received = 0;
        gQrtr.remote_count = 0;
        gQrtr.remote_node = QCOM_QRTR_NODE_BROADCAST;
        native_qrtr_stats[0] = 2;
        qcom_qrtr_start(&gQrtr);
    } else {
        native_qrtr_stats[11]++;
        native_qrtr_stats[0] = 1;
    }
    counters();
}

static void linkReceive(void *context, const uint8_t *data, uint32_t length)
{
    (void)context;
    qcom_qrtr_receive(&gQrtr, data, length);
    counters();
}

void sheng_qrtr_start(void)
{
    static const ShengAdspClient client = {linkState, linkReceive};
    qcom_qrtr_init(&gQrtr, kLocalNode, send, NULL);
    qcom_qrtr_add_service(&gQrtr, QCOM_SERVLOC_SERVICE, QCOM_SERVLOC_INSTANCE, kLocatorPort, locator, NULL);
    qcom_qrtr_add_service(&gQrtr, 0, 0, kClientPort, sscReceive, NULL);
    gChannel = sheng_adsp_channel("IPCRTR", 1024, 8, 0, &client, NULL);
    native_qrtr_stats[0] = gChannel ? 1 : -1;
}
