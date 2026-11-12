// SPDX-License-Identifier: BSD-2-Clause-Patent
// H.264 sequence parameter set rewrite (ITU-T H.264 7.3.2.1.1 and E.1.1): the same SPS with bitstream_restriction_flag = 1 and
// max_num_reorder_frames = 0, so a decoder hands every picture over as soon as it is decoded (decode order) instead of holding
// pictures back for display order. VideoToolbox's clients reorder by timestamp themselves, and WebKit's MSE player sends one frame
// and waits for its picture before the next. Everything up to the restriction is copied bit for bit. Pure C, no allocation: the same
// file compiles into the host test.
#include <stddef.h>
#include <stdint.h>
#include <string.h>

typedef struct { const uint8_t *data; size_t bits, at; int bad; } SpsReader;
typedef struct { uint8_t *data; size_t capacity, at; int bad; } SpsWriter;
static unsigned spsBit(SpsReader *r) {
    if (r->at >= r->bits) { r->bad = 1; return 0; }
    const unsigned b = (r->data[r->at >> 3] >> (7 - (r->at & 7))) & 1;
    r->at++;
    return b;
}
static void spsPut(SpsWriter *w, unsigned bit) {
    if ((w->at >> 3) >= w->capacity) { w->bad = 1; return; }
    if (!(w->at & 7)) w->data[w->at >> 3] = 0;
    if (bit) w->data[w->at >> 3] |= (uint8_t)(0x80 >> (w->at & 7));
    w->at++;
}
// Each helper reads a field and, when w is not NULL, writes the same bits.
static uint32_t spsU(SpsReader *r, SpsWriter *w, unsigned n) {
    uint32_t v = 0;
    for (unsigned i = 0; i < n; i++) { const unsigned b = spsBit(r); if (w) spsPut(w, b); v = v << 1 | b; }
    return v;
}
static uint32_t spsUe(SpsReader *r, SpsWriter *w) {
    unsigned zeros = 0;
    for (;;) { const unsigned b = spsBit(r); if (w) spsPut(w, b); if (b || r->bad) break; if (++zeros > 31) { r->bad = 1; break; } }
    return (1u << zeros) - 1 + spsU(r, w, zeros);
}
static int32_t spsSe(SpsReader *r, SpsWriter *w) { const uint32_t k = spsUe(r, w); return (k & 1) ? (int32_t)((k + 1) / 2) : -(int32_t)(k / 2); }
static void spsPutUe(SpsWriter *w, uint32_t v) {
    unsigned bits = 0;
    for (uint32_t x = v + 1; x > 1; x >>= 1) bits++;
    for (unsigned i = 0; i < bits; i++) spsPut(w, 0);
    for (int i = (int)bits; i >= 0; i--) spsPut(w, ((v + 1) >> i) & 1);
}
static void spsHrd(SpsReader *r, SpsWriter *w) {
    const uint32_t count = spsUe(r, w);
    spsU(r, w, 4); spsU(r, w, 4);
    for (uint32_t i = 0; i <= count && i < 32 && !r->bad; i++) { spsUe(r, w); spsUe(r, w); spsU(r, w, 1); }
    spsU(r, w, 5); spsU(r, w, 5); spsU(r, w, 5); spsU(r, w, 5);
}
// in: one SPS NAL unit (header byte first, emulation prevention bytes in place). Returns the bytes written to out, 0 when the SPS
// cannot be parsed or does not fit (the caller then uses the original). *reorder gets the stream's own max_num_reorder_frames
// (-1: not stated).
static size_t spsRewriteNoReorder(const uint8_t *in, size_t length, uint8_t *out, size_t capacity, int *reorder) {
    uint8_t rbsp[512], fresh[640];
    if (length < 5 || length > sizeof rbsp || (in[0] & 0x1f) != 7) return 0;
    size_t n = 0;
    for (size_t i = 1; i < length; i++) {   // without the header byte and the emulation prevention bytes
        if (i + 2 < length + 0 && i >= 3 && in[i] == 3 && in[i - 1] == 0 && in[i - 2] == 0) continue;
        rbsp[n++] = in[i];
    }
    SpsReader r = {rbsp, n * 8, 0, 0};
    SpsWriter w = {fresh, sizeof fresh, 0, 0};
    const uint32_t profile = spsU(&r, &w, 8);
    spsU(&r, &w, 8); spsU(&r, &w, 8); spsUe(&r, &w);
    if (profile == 100 || profile == 110 || profile == 122 || profile == 244 || profile == 44 || profile == 83 || profile == 86 || profile == 118 ||
        profile == 128 || profile == 138 || profile == 139 || profile == 134 || profile == 135) {
        const uint32_t chroma = spsUe(&r, &w);
        if (chroma == 3) spsU(&r, &w, 1);
        spsUe(&r, &w); spsUe(&r, &w); spsU(&r, &w, 1);
        if (spsU(&r, &w, 1))
            for (unsigned i = 0; i < (chroma != 3 ? 8u : 12u) && !r.bad; i++)
                if (spsU(&r, &w, 1)) {
                    int last = 8, next = 8;
                    for (unsigned j = 0; j < (i < 6 ? 16u : 64u) && !r.bad; j++) {
                        if (next) next = (last + spsSe(&r, &w) + 256) % 256;
                        last = next ? next : last;
                    }
                }
    }
    spsUe(&r, &w);
    const uint32_t pocType = spsUe(&r, &w);
    if (pocType == 0) spsUe(&r, &w);
    else if (pocType == 1) {
        spsU(&r, &w, 1); spsSe(&r, &w); spsSe(&r, &w);
        const uint32_t cycle = spsUe(&r, &w);
        for (uint32_t i = 0; i < cycle && i < 256 && !r.bad; i++) spsSe(&r, &w);
    }
    const uint32_t references = spsUe(&r, &w);
    spsU(&r, &w, 1); spsUe(&r, &w); spsUe(&r, &w);
    if (!spsU(&r, &w, 1)) spsU(&r, &w, 1);
    spsU(&r, &w, 1);
    if (spsU(&r, &w, 1)) { spsUe(&r, &w); spsUe(&r, &w); spsUe(&r, &w); spsUe(&r, &w); }
    const unsigned vui = spsU(&r, NULL, 1);
    if (r.bad) return 0;
    spsPut(&w, 1);                                        // vui_parameters_present_flag
    uint32_t buffering = references ? references : 1;
    int restricted = 0;
    if (reorder) *reorder = -1;
    if (vui) {
        if (spsU(&r, &w, 1) && spsU(&r, &w, 8) == 255) { spsU(&r, &w, 16); spsU(&r, &w, 16); }      // aspect ratio
        if (spsU(&r, &w, 1)) spsU(&r, &w, 1);                                                        // overscan
        if (spsU(&r, &w, 1)) { spsU(&r, &w, 3); spsU(&r, &w, 1); if (spsU(&r, &w, 1)) spsU(&r, &w, 24); }   // video signal type
        if (spsU(&r, &w, 1)) { spsUe(&r, &w); spsUe(&r, &w); }                                       // chroma location
        if (spsU(&r, &w, 1)) { spsU(&r, &w, 32); spsU(&r, &w, 32); spsU(&r, &w, 1); }                // timing
        const unsigned nal = spsU(&r, &w, 1);
        if (nal) spsHrd(&r, &w);
        const unsigned vcl = spsU(&r, &w, 1);
        if (vcl) spsHrd(&r, &w);
        if (nal || vcl) spsU(&r, &w, 1);
        spsU(&r, &w, 1);                                                                             // pic_struct_present_flag
        restricted = (int)spsU(&r, NULL, 1);
        if (r.bad) return 0;
        spsPut(&w, 1);                                                                               // bitstream_restriction_flag
        if (restricted) {
            spsU(&r, &w, 1); spsUe(&r, &w); spsUe(&r, &w); spsUe(&r, &w); spsUe(&r, &w);
            const uint32_t own = spsUe(&r, NULL);
            buffering = spsUe(&r, NULL);
            if (r.bad) return 0;
            if (reorder) *reorder = (int)own;
            spsPutUe(&w, 0); spsPutUe(&w, buffering ? buffering : 1);
        }
    } else {
        for (int i = 0; i < 8; i++) spsPut(&w, 0);        // no aspect ratio, overscan, signal type, chroma location, timing, HRDs, pic_struct
        spsPut(&w, 1);                                    // bitstream_restriction_flag
    }
    if (!restricted) {
        spsPut(&w, 1); spsPutUe(&w, 2); spsPutUe(&w, 1); spsPutUe(&w, 16); spsPutUe(&w, 16);   // the standard's defaults
        spsPutUe(&w, 0); spsPutUe(&w, buffering);
    }
    spsPut(&w, 1);                                        // rbsp_stop_one_bit, then alignment zeros
    while (w.at & 7) spsPut(&w, 0);
    if (w.bad) return 0;
    size_t o = 0, zeros = 0;
    if (capacity < 1) return 0;
    out[o++] = in[0];
    for (size_t i = 0; i < w.at / 8; i++) {               // emulation prevention back in
        if (zeros >= 2 && fresh[i] <= 3) { if (o >= capacity) return 0; out[o++] = 3; zeros = 0; }
        if (o >= capacity) return 0;
        out[o++] = fresh[i];
        zeros = fresh[i] ? 0 : zeros + 1;
    }
    return o;
}
