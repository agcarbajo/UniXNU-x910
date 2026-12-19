// SPDX-License-Identifier: MIT
// Fixed directory metadata from the checked 24A446 volume. No recursion,
// file contents, mode changes or persistent Data access.
#pragma once
struct X910SeedDir { const char *path; uid_t uid; gid_t gid; mode_t mode; };
static const struct X910SeedDir x910_seed_dirs[] = {
    {"/private/var", 0, 0, 0755},
    {"/private/var/mobile", 501, 501, 0711},
    {"/private/var/mobile/Library", 501, 501, 0711},
    {"/private/var/mobile/Library/Preferences", 501, 501, 0755},
    {"/private/var/mobile/Library/Caches", 501, 501, 0700},
    {"/private/var/mobile/Library/Logs", 501, 501, 0775},
    {"/private/var/mobile/Media", 501, 501, 0750},
    {"/private/var/root", 0, 0, 0755},
    {"/private/var/root/Library", 0, 0, 0755},
    {"/private/var/root/Library/Preferences", 0, 0, 0755},
    {"/private/var/db", 0, 0, 0755},
    {"/private/var/db/com.apple.xpc.launchd", 0, 0, 0755},
    {"/private/var/tmp", 0, 0, 01777},
    {"/private/var/Keychains", 64, 0, 0755},
    {"/private/var/preferences", 0, 0, 0755},
    {"/private/var/installd", 33, 33, 0755},
    {"/private/var/networkd", 24, 24, 0755},
    {"/private/var/run", 0, 1, 0775},
    {"/private/var/log", 0, 0, 0755},
    {"/private/var/logs", 0, 0, 0755},
    {"/private/var/MobileDevice", 0, 0, 0755},
    {"/private/var/wireless", 25, 25, 0755},
    {"/private/var/db/fpsd", 501, 501, 0750},
};
static const uint8_t x910_seed_digest[32] = {
    0xd6, 0xe4, 0xe6, 0x73, 0x30, 0x89, 0x35, 0x5a,
    0xa0, 0x62, 0xf6, 0x84, 0xd7, 0x5c, 0xc1, 0x7a,
    0x78, 0x60, 0x6a, 0x9a, 0xdb, 0x02, 0xf8, 0x4f,
    0xa3, 0xc4, 0xc7, 0xcc, 0x2e, 0x11, 0x6b, 0xe4,
};
#define X910_SEED_DIRS (sizeof(x910_seed_dirs) / sizeof(x910_seed_dirs[0]))
_Static_assert(X910_SEED_DIRS < 31, "directory masks use positive int bits");

extern volatile int native_owner_data_status, native_owner_data_stage, native_owner_data_readonly;
extern volatile uint32_t native_ram_block_x910_ram_mode, native_data_persist_state;
extern volatile uint64_t native_data_persist_first_lba, native_data_persist_loaded, native_data_persist_writes;
extern uint64_t native_owner_data_seed_size;
extern uint8_t native_owner_data_seed_sha256[32];
extern unsigned native_ufs_store_mode(void);

// Only the five service-owned directories are eligible for repair in
// this trial. All other entries provide a read-only comparison.
#define X910_SERVICES ((1<<13) | (1<<15) | (1<<16) | (1<<21) | (1<<22))
static int x910_seed_updated, x910_seed_verified, x910_seed_error;
static int x910_seed_original, x910_seed_raw, x910_seed_other, x910_seed_mode, x910_seed_point;
SYSCTL_INT(_kern, OID_AUTO, x910_seed_original, CTLFLAG_RD | CTLFLAG_LOCKED,
    &x910_seed_original, 0, "Directories with stock attributes before launchd");
SYSCTL_INT(_kern, OID_AUTO, x910_seed_raw, CTLFLAG_RD | CTLFLAG_LOCKED,
    &x910_seed_raw, 0, "Directories matching the recorded seed before launchd");
SYSCTL_INT(_kern, OID_AUTO, x910_seed_other, CTLFLAG_RD | CTLFLAG_LOCKED,
    &x910_seed_other, 0, "Directories with unrecognized owners");
SYSCTL_INT(_kern, OID_AUTO, x910_seed_mode, CTLFLAG_RD | CTLFLAG_LOCKED,
    &x910_seed_mode, 0, "Directories with unexpected mode");
SYSCTL_INT(_kern, OID_AUTO, x910_seed_point, CTLFLAG_RD | CTLFLAG_LOCKED,
    &x910_seed_point, 0, "Index and phase for first failure or zero on success");
SYSCTL_INT(_kern, OID_AUTO, x910_seed_updated, CTLFLAG_RD | CTLFLAG_LOCKED,
    &x910_seed_updated, 0, "Scratch directories changed before launchd");
SYSCTL_INT(_kern, OID_AUTO, x910_seed_verified, CTLFLAG_RD | CTLFLAG_LOCKED,
    &x910_seed_verified, 0, "Scratch directories with verified owners");
SYSCTL_INT(_kern, OID_AUTO, x910_seed_error, CTLFLAG_RD | CTLFLAG_LOCKED,
    &x910_seed_error, 0, "First scratch directory errno");

static bool x910_is_pinned_ram_seed(void) {
    int persist = -1, disklog = -1, reset = 0;
    return PE_parse_boot_argn("sheng-data-persist", &persist, sizeof(persist)) &&
        persist == 0 && native_ufs_store_mode() == 0 &&
        PE_parse_boot_argn("sheng-log", &disklog, sizeof(disklog)) && disklog == 0 &&
        !PE_parse_boot_argn("sheng-data-reset", &reset, sizeof(reset)) &&
        native_data_persist_loaded == 0 && native_data_persist_writes == 0 &&
        native_data_persist_state == 0 && native_data_persist_first_lba == 0 &&
        native_ram_block_x910_ram_mode == 1 && native_owner_data_stage == 4 &&
        native_owner_data_status == 0 && native_owner_data_readonly == 0 &&
        native_owner_data_seed_size == (16ULL << 30) &&
        !memcmp(native_owner_data_seed_sha256, x910_seed_digest, sizeof(x910_seed_digest));
}

// All descriptors are obtained before the first ownership change. Refuse
// symlinks, crossing a mount, unknown ownership, and unexpected mode bits.
static int x910_seed_stat(proc_t p, uint64_t scratch, int fd, struct stat64 *st) {
    struct fstat64_args args = {.fd=fd, .ub=scratch+0x800};
    int32_t result = 0;
    int err = sys_fstat64(p, &args, &result);
    return err ? err : copyin(args.ub, st, sizeof(*st));
}
static bool x910_seed_dir_matches(const struct stat64 *st, const struct X910SeedDir *dir, dev_t dev) {
    return st->st_dev == dev && S_ISDIR(st->st_mode) &&
        (st->st_mode & 07777) == dir->mode && st->st_uid == dir->uid && st->st_gid == dir->gid;
}
static void x910_repair_unknown_owners(proc_t p, uint64_t scratch) {
    int32_t result = 0;
    for (unsigned i = 0; i < X910_SEED_DIRS; i++) {
        const struct X910SeedDir *dir = &x910_seed_dirs[i];
        struct open_args op = {.path=scratch, .flags=O_RDONLY|O_DIRECTORY|O_NOFOLLOW_ANY};
        struct stat64 st = {0};
        if (copyout(dir->path, scratch, strlen(dir->path)+1) != 0) continue;
        if (open(p, &op, &result) != 0) continue;
        int fd = result;
        if (x910_seed_stat(p, scratch, fd, &st) == 0 && S_ISDIR(st.st_mode) &&
            st.st_uid == 99 && st.st_gid == 99) {
            struct fchown_args owner = {.fd=fd, .uid=(int)dir->uid, .gid=(int)dir->gid};
            if (fchown(p, &owner, &result) == 0) x910_seed_updated |= (1 << i);
        }
        struct close_args cl = {.fd=fd};
        (void)sys_close(p, &cl, &result);
    }
}
static void x910_seed_owners(proc_t p, uint64_t scratch) {
    if (!x910_is_pinned_ram_seed()) {
        x910_repair_unknown_owners(p, scratch);
        return;
    }
    int fds[X910_SEED_DIRS];
    unsigned opened = 0;
    int32_t result = 0;
    int err = 0, pending = 0;
    dev_t dev = 0;
    for (unsigned i = 0; i < X910_SEED_DIRS; i++) {
        const struct X910SeedDir *dir = &x910_seed_dirs[i];
        struct open_args op = {.path=scratch, .flags=O_RDONLY|O_DIRECTORY|O_NOFOLLOW_ANY};
        struct stat64 st = {0};
        x910_seed_point = 100 + (int)i;
        if ((err = copyout(dir->path, scratch, strlen(dir->path)+1)) ||
            (err = open(p, &op, &result))) goto done;
        fds[opened++] = result;
        x910_seed_point = 200 + (int)i;
        if ((err = x910_seed_stat(p, scratch, fds[i], &st))) goto done;
        if (!i) dev = st.st_dev;
        x910_seed_point = 300 + (int)i;
        if (st.st_dev != dev || !S_ISDIR(st.st_mode)) { err = EINVAL; goto done; }
        if (x910_seed_dir_matches(&st, dir, dev)) x910_seed_original |= 1 << i;
        else if ((st.st_mode & 07777) != dir->mode) x910_seed_mode |= 1 << i;
        // macOS stat substitutes the caller for APFS unknown ownership.
        // Match only the pair verified on the pinned inode, including its mode.
        else if (i ? (st.st_uid == 99 && st.st_gid == 99) :
                     (st.st_uid == 501 && st.st_gid == 20)) x910_seed_raw |= 1 << i;
        else x910_seed_other |= 1 << i;
    }
    x910_seed_point = 400;
    if ((x910_seed_mode | x910_seed_other) & X910_SERVICES) { err=EINVAL; goto done; }
    pending = x910_seed_raw & X910_SERVICES;
    for (unsigned i = 0; i < opened; i++) {
        const struct X910SeedDir *dir = &x910_seed_dirs[i];
        struct stat64 st = {0};
        if (!(X910_SERVICES & (1<<i))) continue;
        x910_seed_point = 500 + (int)i;
        if (pending & (1 << i)) {
            struct fchown_args owner = {.fd=fds[i], .uid=(int)dir->uid, .gid=(int)dir->gid};
            if ((err = fchown(p, &owner, &result))) goto done;
            x910_seed_updated |= 1 << i;
            x910_seed_point = 600 + (int)i;
        }
        if ((err = x910_seed_stat(p, scratch, fds[i], &st))) goto done;
        if (!x910_seed_dir_matches(&st, dir, dev)) { err = EINVAL; goto done; }
        x910_seed_verified |= 1 << i;
    }
    x910_seed_point = 0;
done:
    while (opened) {
        struct close_args cl = {.fd=fds[--opened]};
        int rc = sys_close(p, &cl, &result);
        if (!err) err = rc;
    }
    x910_seed_error = err;
}
