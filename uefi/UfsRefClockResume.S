// Experimental X910 post-link resume with the Qualcomm device ref-clock gate.
// TX_FSM (0x41, TX lane 0): Qualcomm Linux uses 1 for Hibern8.
// Do not issue Hibern8 exit against a link that is already awake.
.text
.global ufs_link_resume
ufs_link_resume:
    sub sp, sp, #0xc0
    stp x29, x30, [sp, #0]
    stp x19, x20, [sp, #0x10]
    stp x21, x22, [sp, #0x20]
    mov x19, x0
    // Qualcomm HW v4/v5: REG_UFS_CFG1 bit26 gates the DEVICE reference clock.
    // It is independent of the nine GCC branch gates. No PLL/rate/rail change.
    ldr x8, [x19, #8]
    mov w9, #0x40e4
    ldr w3, [x8, x9]
    lsr w10, w3, #28
    cmp w10, #4
    b.lo unknown_hw
    cmp w10, #5
    b.hi unknown_hw
    mov w9, #0x40dc
    ldr w22, [x8, x9]
    orr w21, w22, #0x04000000
    cmp w21, w22
    b.eq ref_log
    str w21, [x8, x9]
    dsb sy
    ldr w21, [x8, x9]
ref_log:
    mov w4, w22
    mov w5, w21
    adr x2, ref_format
    bl print_state
    tbz w21, #26, not_awake
    tbnz w22, #26, ref_ready
    mov w0, #10
    bl vendor_stall
ref_ready:
    // Read only: inherited RCG CFG words, for checking rates against timers.
    mov w8, #0x100000
    mov w9, #0x7034
    movk w9, #7, lsl #16
    ldr w3, [x8, x9]
    mov w9, #0x709c
    movk w9, #7, lsl #16
    ldr w4, [x8, x9]
    mov w9, #0x7084
    movk w9, #7, lsl #16
    ldr w5, [x8, x9]
    mov w9, #0x70b8
    movk w9, #7, lsl #16
    ldr w6, [x8, x9]
    adr x2, rcg_format
    bl print_state
    bl read_tx_fsm
    mov w20, w0
    cbnz w0, finish
    ldr w3, [sp, #0x30]
    adr x2, state_format
    bl print_state
    ldr w8, [sp, #0x30]
    cbz w8, not_awake
    cmp w8, #1
    b.ne peer_begin
    mov x0, x19
    mov w1, #0
    bl vendor_hibern8
    mov w22, w0
    // Verify actual state even if the completion interrupt was missing.
    bl read_tx_fsm
    mov w20, w0
    cbnz w0, finish
    mov w3, w22
    ldr w4, [sp, #0x30]
    adr x2, wake_format
    bl print_state
    ldr w8, [sp, #0x30]
    cmp w8, #1
    b.ls not_awake
peer_begin:
    mov w21, #3
peer_retry:
    mov x0, x19
    bl vendor_peer_capability
    mov w20, w0
    cbz w0, finish
    subs w21, w21, #1
    b.eq finish
    // Retry completed transient UIC failures, not timeouts or invalid attrs.
    ldr x8, [x19, #8]
    mov w9, #0x4020
    ldr w10, [x8, x9]
    tbz w10, #10, finish
    mov w9, #0x4098
    ldr w8, [x8, x9]
    and w8, w8, #0xff
    sub w8, w8, #8
    cmp w8, #2
    b.hi finish
    mov w0, #1000
    bl vendor_stall
    b peer_retry
unknown_hw:
    adr x2, unknown_format
    bl print_state
not_awake:
    mov w20, #-5
finish:
    mov w0, w20
    ldp x21, x22, [sp, #0x20]
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp, #0]
    add sp, sp, #0xc0
    ret

// Helper's caller stack is the wrapper stack plus the saved helper LR.
read_tx_fsm:
    str x30, [sp, #-16]!
    mov x0, x19
    mov w1, #1
    mov w2, #0x410000
    mov w3, #0
    add x4, sp, #0x40
    str wzr, [x4]
    bl vendor_uic
    ldr x30, [sp], #16
    ret

print_state:
    str x30, [sp, #-16]!
    add x0, sp, #0x50
    mov x1, #0x80
    bl vendor_snprintf
    add x0, sp, #0x50
    mov w1, #0
    bl vendor_log
    ldr x30, [sp], #16
    ret
state_format:
    .asciz "X910 link: TX_FSM=%x"
wake_format:
    .asciz "X910 wake: status=%x TX_FSM=%x"
ref_format:
    .asciz "X910 refclk: HW=%x CFG1=%x -> %x"
rcg_format:
    .asciz "X910 RCG: AXI=%x UNI=%x ICE=%x AUX=%x"
unknown_format:
    .asciz "X910 refclk: unsupported HW=%x; no gate write"
