// Host test of SpsRewrite.h: rewrites every SPS of an Annex B file and writes the stream with the new ones; prints each change.
#include <stdio.h>
#include <stdlib.h>
#include "SpsRewrite.h"
int main(int argc, char **argv) {
    if (argc < 3) return 2;
    FILE *f = fopen(argv[1], "rb"); fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    uint8_t *d = malloc((size_t)n); fread(d, 1, (size_t)n, f); fclose(f);
    FILE *o = fopen(argv[2], "wb");
    long i = 0, start = -1; int count = 0;
    for (;;) {
        long sc = -1;
        for (long k = i; k + 3 <= n; k++) if (d[k] == 0 && d[k + 1] == 0 && d[k + 2] == 1) { sc = k; break; }
        long end = sc < 0 ? n : (sc > 0 && d[sc - 1] == 0 ? sc - 1 : sc);
        if (start >= 0) {
            uint8_t out[700]; int reorder = -2; size_t m = 0;
            if ((d[start] & 0x1f) == 7) { m = spsRewriteNoReorder(d + start, (size_t)(end - start), out, sizeof out, &reorder); if (count++ < 3) printf("SPS %ld bytes -> %zu, own reorder %d\n", end - start, m, reorder); }
            fwrite("\0\0\0\1", 1, 4, o);
            if (m) fwrite(out, 1, m, o); else fwrite(d + start, 1, (size_t)(end - start), o);
        }
        if (sc < 0) break;
        start = sc + 3; i = start;
    }
    fclose(o);
    return 0;
}
