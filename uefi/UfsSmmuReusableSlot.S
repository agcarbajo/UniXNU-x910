// v19: allow unrelated reuse of slot 0 after retiring the exact UFS duplicate.
// X910 v14 observed SMR0 and SMR8 both exactly match SID 0x60.
// Retain entry 8; invalidate only the reviewed duplicate 0, with idle queues.
// No S2CR, context bank, page table, global control or fault register writes.
.text
.global ufs_dma_gate
ufs_dma_gate:
    sub sp, sp, #0x200
    stp x0, x1, [sp]
    stp x2, x3, [sp, #0x10]
    stp x4, x5, [sp, #0x20]
    stp x6, x7, [sp, #0x30]
    stp x8, x9, [sp, #0x40]
    stp x10, x11, [sp, #0x50]
    stp x12, x13, [sp, #0x60]
    stp x14, x15, [sp, #0x70]
    stp x16, x17, [sp, #0x80]
    stp x18, x30, [sp, #0x90]
    mrs x8, nzcv
    str x8, [sp, #0xa0]
    bl reconcile
    str w0, [sp, #0xa8]
    ldr x8, [sp, #0xa0]
    msr nzcv, x8
    ldp x0, x1, [sp]
    ldp x2, x3, [sp, #0x10]
    ldp x4, x5, [sp, #0x20]
    ldp x6, x7, [sp, #0x30]
    ldp x8, x9, [sp, #0x40]
    ldp x10, x11, [sp, #0x50]
    ldp x12, x13, [sp, #0x60]
    ldp x14, x15, [sp, #0x70]
    ldp x16, x17, [sp, #0x80]
    ldp x18, x30, [sp, #0x90]
    // Use a scratch register only on the error path; success preserves all.
    ldr w16, [sp, #0xa8]
    cbnz w16, declined
    ldr x16, [sp, #0x80]
    add sp, sp, #0x200
    dmb sy
    b vendor_send_continue
declined:
    add sp, sp, #0x200
    b vendor_send_error

reconcile:
    stp x29, x30, [sp, #-0x20]!
    stp x19, x20, [sp, #0x10]
    mov x20, #0x15000000
    mov w17, #1
    ldr w8, [x20, #0x20]
    ldr w9, =0x4c017e69
    cmp w8, w9
    b.ne reject
    mov w17, #2
    ldr w8, [x20, #0x24]
    ldr w9, =0x60000046
    cmp w8, w9
    b.ne reject
    mov w17, #3
    ldr w8, [x20]
    ldr w9, =0x250406
    cmp w8, w9
    b.ne reject
    mov w17, #6
    ldr w8, [x20, #0x820]
    mov w9, #0x60
    movk w9, #0x8000, lsl #16
    cmp w8, w9
    b.ne reject
    mov w17, #7
    ldr w8, [x20, #0xc20]
    cmp w8, #8
    b.ne reject
    // Check every matching stream. Entry 0 is owned only when it is the
    // original exact UFS duplicate with S2CR0=0; foreign mappings are retained.
    mov w17, #10
    mov w11, wzr
scan:
    add w9, w11, #0x200
    ldr w8, [x20, w9, uxtw #2]
    tbz w8, #31, next
    ubfx w9, w8, #16, #15
    eor w10, w8, #0x60
    bic w10, w10, w9
    tst w10, #0x7fff
    b.ne next
    cmp w11, #8
    b.eq next
    cbnz w11, reject
    mov w9, #0x60
    movk w9, #0x8000, lsl #16
    cmp w8, w9
    b.ne reject
    mov w17, #8
    ldr w8, [x20, #0xc00]
    cbnz w8, reject
    mov w17, #10
next:
    add w11, w11, #1
    cmp w11, #0x69
    b.lo scan
    ldr w8, [x20, #0x800]
    mov w9, #0x60
    movk w9, #0x8000, lsl #16
    cmp w8, w9
    b.ne no_handoff
    mov w17, #8
    ldr w8, [x20, #0xc00]
    cbnz w8, reject
    // Empty queues are required only before changing the original duplicate.
    ldr x9, [x19, #8]
    mov w17, #4
    mov x10, #0x4058
    ldr w8, [x9, x10]
    cbnz w8, reject
    mov w17, #5
    mov x10, #0x4078
    ldr w8, [x9, x10]
    cbnz w8, reject
    mov w19, #1
    ldr w3, [x20, #0x48]
    ldr w4, [x20, #0x50]
    ldr w5, [x20, #0x54]
    ldr w6, [x20, #0x58]
    adr x2, preflight_format
    bl report
    // Logging may dispatch callbacks: verify ownership again before the write.
    mov w17, #9
    ldr w8, [x20, #0x800]
    mov w9, #0x60
    movk w9, #0x8000, lsl #16
    cmp w8, w9
    b.ne reject
    mov w17, #8
    ldr w8, [x20, #0xc00]
    cbnz w8, reject
    // The preflight log could also have allowed another request to start.
    ldr x9, [sp, #0x10]
    ldr x9, [x9, #8]
    mov w17, #4
    mov x10, #0x4058
    ldr w8, [x9, x10]
    cbnz w8, reject
    mov w17, #5
    mov x10, #0x4078
    ldr w8, [x9, x10]
    cbnz w8, reject
    mov w8, #0x60
    dsb sy
    str w8, [x20, #0x800]
    dsb sy
    mov w17, #11
    ldr w8, [x20, #0x800]
    cmp w8, #0x60
    b.ne reject
    b verified
no_handoff:
    mov w19, wzr
verified:
    mov w17, #12
    ldr w8, [x20, #0x820]
    mov w9, #0x60
    movk w9, #0x8000, lsl #16
    cmp w8, w9
    b.ne reject
    mov w17, #13
    ldr w8, [x20, #0xc20]
    cmp w8, #8
    b.ne reject
    // After handoff, or a later foreign reuse of slot 0, require exactly
    // the retained UFS entry. Invalid SMRs and other SIDs do not own UFS.
    mov w17, #14
    mov w11, wzr
    mov w12, wzr
verify_scan:
    add w9, w11, #0x200
    ldr w8, [x20, w9, uxtw #2]
    tbz w8, #31, verify_next
    ubfx w9, w8, #16, #15
    eor w10, w8, #0x60
    bic w10, w10, w9
    tst w10, #0x7fff
    b.ne verify_next
    cmp w11, #8
    b.ne reject
    mov w12, #1
verify_next:
    add w11, w11, #1
    cmp w11, #0x69
    b.lo verify_scan
    cbz w12, reject
    ldr w8, [x20, #0x820]
    mov w9, #0x60
    movk w9, #0x8000, lsl #16
    cmp w8, w9
    b.ne reject
    ldr w8, [x20, #0xc20]
    cmp w8, #8
    b.ne reject
    cbz w19, quiet_success
    adr x2, success_format
    bl report
quiet_success:
    mov w0, wzr
    b done
reject:
    mov w3, w17
    mov w4, w8
    adr x2, reject_stage_format
    cmp w17, #8
    b.ne report_reject
    ldr w5, [x20, #0x800]
    ldr w6, [x20, #0xc20]
    adr x2, reject_slot_format
report_reject:
    bl report
    adr x2, reject_format
    bl report
    mov w0, #-5
done:
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp], #0x20
    ret
report:
    str x30, [sp, #-16]!
    // Buffer lies in the outer gate's reserved area, clear of saved registers.
    add x0, sp, #0x100
    mov x1, #0x80
    bl vendor_snprintf
    add x0, sp, #0x100
    mov w1, wzr
    bl vendor_log
    ldr x30, [sp], #16
    ret
success_format:
    .asciz "X910 SMMU unique SID60: SMR0 invalid; SMR8 retained; DMA allowed"
preflight_format:
    .asciz "X910 SMMU unique preflight: GFSR=%x SYN=%x:%x:%x; checking SMR0"
reject_stage_format:
    .asciz "X910 SMMU guard failure: stage=%x value=%x"
reject_slot_format:
    .asciz "X910 SMMU guard failure: stage=%x value=%x SMR0=%x S2CR8=%x"
reject_format:
    .asciz "X910 SMMU unique guard rejected layout/queue/readback; DMA blocked"
    .ltorg
