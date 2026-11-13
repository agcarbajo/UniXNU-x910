/* Public-message classification only: return fixed states, never message text. */
#ifndef X910_AMSDIAG_STATE_H
#define X910_AMSDIAG_STATE_H
#include <string.h>
static unsigned x910_ams_state(const char *s) {
    if (!s) return 0;
    if (strstr(s, "AMSBagNetworkTask")) {
        if (strstr(s,"Encoding request") || strstr(s,"Starting request") || strstr(s,"Sending request")) return 1;
        if (strstr(s,"Finished") || strstr(s,"Completed") || strstr(s,"Succeeded")) return 2;
        if (strstr(s,"Failed") || strstr(s,"Error") || strstr(s,"cancelled") || strstr(s,"timed out")) return 3;
        return 4;
    }
    if (strstr(s,"fairplay") || strstr(s,"FairPlay") || strstr(s,"Mescal")) return 5;
    if (strstr(s,"XPC") || strstr(s,"xpc") || strstr(s,"mach-lookup")) return 6;
    if (strstr(s,"bag.itunes.apple.com")) return 7;
    return 0;
}
#endif
