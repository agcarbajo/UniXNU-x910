// Diagnostics only: hook the existing UIC error reporter, then tail-call it.
// Pinned UFSDxe image uses RVA-relative BL relocation inside the same PE.
.text
.global ufs_uic_trace
ufs_uic_trace:
    sub sp, sp, #0x1a0
    stp x0, x1, [sp, #0x00]
    stp x2, x3, [sp, #0x10]
    stp x4, x5, [sp, #0x20]
    stp x6, x7, [sp, #0x30]
    stp x8, x9, [sp, #0x40]
    stp x10, x11, [sp, #0x50]
    stp x12, x13, [sp, #0x60]
    stp x14, x15, [sp, #0x70]
    stp x16, x17, [sp, #0x80]
    stp x18, x30, [sp, #0x90]
    ldr x8, [x0, #8]          // Vendor context holds PHY base (HCI = +0x4000).
    mov w9, #0x4090
    ldr w3, [x8, x9]
    mov w9, #0x4094
    ldr w4, [x8, x9]
    mov w9, #0x4098
    ldr w5, [x8, x9]
    mov w9, #0x409c
    ldr w6, [x8, x9]
    add x0, sp, #0xa0
    mov x1, #0x100
    adr x2, uic_format
    bl vendor_snprintf        // Existing vendor snprintf, format <= four args.
    add x0, sp, #0xa0
    mov w1, #0
    bl vendor_log             // Existing XBL text logger.
    ldr x8, [sp, #0]
    ldr x8, [x8, #8]
    mov w9, #0x4030
    ldr w3, [x8, x9]
    mov w9, #0x4020
    ldr w4, [x8, x9]
    mov w9, #0x4034
    ldr w5, [x8, x9]
    add x0, sp, #0xa0
    mov x1, #0x100
    adr x2, hba_format
    bl vendor_snprintf
    add x0, sp, #0xa0
    mov w1, #0
    bl vendor_log
    ldp x0, x1, [sp, #0x00]
    ldp x2, x3, [sp, #0x10]
    ldp x4, x5, [sp, #0x20]
    ldp x6, x7, [sp, #0x30]
    ldp x8, x9, [sp, #0x40]
    ldp x10, x11, [sp, #0x50]
    ldp x12, x13, [sp, #0x60]
    ldp x14, x15, [sp, #0x70]
    ldp x16, x17, [sp, #0x80]
    ldp x18, x30, [sp, #0x90]
    add sp, sp, #0x1a0
    b vendor_error            // Preserve error code and original return address.
uic_format:
    .asciz "X910 UIC fail: cmd=%x arg1=%x arg2=%x arg3=%x"
hba_format:
    .asciz "X910 HBA: HCS=%x IS=%x HCE=%x"
