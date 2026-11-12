// Adopt idle inherited queues before replacing their DMA base addresses.
// Never clear doorbells, abort tasks, reset HCE or change link/rail settings.
.text
.global ufs_queue_handoff
ufs_queue_handoff:
    sub sp, sp, #0xd0
    stp x29, x30, [sp]
    stp x19, x20, [sp, #0x10]
    stp x21, x22, [sp, #0x20]
    stp x23, x24, [sp, #0x30]
    mov x19, x0
    ldr x21, [x19, #8]
    ldr x23, [x19, #0x10]
    ldr x24, [x19, #0x18]
    mov w20, #2
    cbz x23, failure
    cbz x24, failure
    tst x23, #0x3ff
    b.ne failure
    tst x24, #0x3ff
    b.ne failure
    bl queues_idle
    mov w20, #1
    cbnz w0, failure
    mov w9, #0x4060
    ldr w3, [x21, x9]
    mov w10, #0x4080
    ldr w4, [x21, x10]
    adr x2, before_format
    bl print_state
    mov w9, #0x4060
    ldr w8, [x21, x9]
    tbz w8, #0, stop_task
    bic w8, w8, #1
    str w8, [x21, x9]
stop_task:
    mov w9, #0x4080
    ldr w8, [x21, x9]
    tbz w8, #0, stopping
    bic w8, w8, #1
    str w8, [x21, x9]
stopping:
    dsb sy
    mov w22, #10000
stop_poll:
    mov w9, #0x4060
    ldr w8, [x21, x9]
    mov w9, #0x4080
    ldr w10, [x21, x9]
    orr w8, w8, w10
    tbz w8, #0, stopped
    subs w22, w22, #1
    b.eq stop_error
    mov w0, #1
    bl vendor_stall
    b stop_poll
stop_error:
    mov w20, #3
    b failure
stopped:
    bl queues_idle
    mov w20, #1
    cbnz w0, failure
    lsr x3, x23, #32
    mov w4, w23
    lsr x5, x24, #32
    mov w6, w24
    adr x2, bases_format
    bl print_state
    mov w9, #0x4050
    str w23, [x21, x9]
    mov w9, #0x4054
    lsr x8, x23, #32
    str w8, [x21, x9]
    mov w9, #0x4070
    str w24, [x21, x9]
    mov w9, #0x4074
    lsr x8, x24, #32
    str w8, [x21, x9]
    dsb sy
    mov w20, #4
    mov w9, #0x4050
    ldr w8, [x21, x9]
    mov w9, #0x4054
    ldr w10, [x21, x9]
    orr x8, x8, x10, lsl #32
    cmp x8, x23
    b.ne failure
    mov w9, #0x4070
    ldr w8, [x21, x9]
    mov w9, #0x4074
    ldr w10, [x21, x9]
    orr x8, x8, x10, lsl #32
    cmp x8, x24
    b.ne failure
    adr x2, installed_format
    bl print_state
    mov w0, wzr
    b finish
failure:
    mov w3, w20
    adr x2, error_format
    bl print_state
    mov w0, #-5
finish:
    ldp x23, x24, [sp, #0x30]
    ldp x21, x22, [sp, #0x20]
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp]
    add sp, sp, #0xd0
    ret
queues_idle:
    mov w9, #0x4058
    ldr w8, [x21, x9]
    mov w9, #0x4078
    ldr w10, [x21, x9]
    orr w0, w8, w10
    ret
print_state:
    str x30, [sp, #-16]!
    add x0, sp, #0x50
    mov x1, #0x80
    bl vendor_snprintf
    add x0, sp, #0x50
    mov w1, wzr
    bl vendor_log
    ldr x30, [sp], #16
    ret
before_format:
    .asciz "X910 DMA handoff: idle queues RSR=%x/%x; stopping"
bases_format:
    .asciz "X910 DMA bases: UTRL=%x:%x TM=%x:%x"
installed_format:
    .asciz "X910 DMA bases installed; queues stopped"
error_format:
    .asciz "X910 DMA handoff refused: reason=%x"

.macro stage name, offset, target
    .org \offset
    .global \name
\name:
    sub sp, sp, #0xd0
    stp x29, x30, [sp]
    stp x19, x20, [sp, #0x10]
    mov x19, x0
    adr x2, begin_\name
    bl print_state
    mov x0, x19
    bl \target
    mov w20, w0
    mov w3, w0
    adr x2, end_\name
    bl print_state
    mov w0, w20
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp]
    add sp, sp, #0xd0
    ret
begin_\name:
    .asciz "X910 UFS \name begin"
end_\name:
    .asciz "X910 UFS \name done: status=%x"
.endm
stage hba_init, 0x500, vendor_hba_init
stage power_setup, 0x600, vendor_power_setup

.macro uic_trace name, offset
    .org \offset
    .global \name
\name:
    sub sp, sp, #0x140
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
    mrs x9, nzcv
    str x9, [sp, #0xa0]
    mov w3, w1
    mov w4, w2
    mov x1, #0x80
    adr x2, label_\name
    add x0, sp, #0xb0
    bl vendor_snprintf
    add x0, sp, #0xb0
    mov w1, wzr
    bl vendor_log
    ldr x9, [sp, #0xa0]
    msr nzcv, x9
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
    add sp, sp, #0x140
    b vendor_uic
label_\name:
    .asciz "X910 UFS \name: cmd=%x attr=%x"
.endm
uic_trace init_uic_1, 0x800
uic_trace init_uic_2, 0xa00
uic_trace init_uic_3, 0xc00
