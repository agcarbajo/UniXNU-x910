// Diagnostic run: capture UFS SID 0x60 mapping, then decline the first DMA.
// Read-only SMMU access within the 1 MiB window in the pinned X910 DTB.
// No translation-table walk, detach, bypass, fault clear or doorbell write.
.text
.global ufs_dma_gate
ufs_dma_gate:
    mov x0, x19
    mov x1, x20
    bl snapshot
    b vendor_send_error

snapshot:
    sub sp, sp, #0x100
    stp x29, x30, [sp]
    stp x19, x20, [sp, #0x10]
    stp x21, x22, [sp, #0x20]
    stp x23, x24, [sp, #0x30]
    stp x25, x26, [sp, #0x40]
    stp x27, x28, [sp, #0x50]
    mov x19, x0
    mov x20, x1
    ldr x8, [x19, #0x10]
    ldr x9, [x20, #0x18]
    lsr x3, x8, #32
    mov w4, w8
    lsr x5, x9, #32
    mov w6, w9
    adr x2, dma_format
    bl print_state
    mov x21, #0x15000000
    ldr w22, [x21, #0x20]
    ldr w23, [x21, #0x24]
    ldr w24, [x21]
    mov w3, w22
    mov w4, w23
    mov w5, w24
    adr x2, id_format
    bl print_state
    cmn w22, #1
    b.eq unsupported
    cmn w23, #1
    b.eq unsupported
    tbz w22, #27, unsupported
    tbnz w24, #3, unsupported // EXID interpretation needs separate review
    and w26, w22, #0xff
    cbz w26, unsupported
    mov w25, wzr
    mov w27, wzr
scan:
    add w9, w25, #0x200
    ldr w8, [x21, w9, uxtw #2]
    tbz w8, #31, next
    ubfx w9, w8, #16, #15
    mov w10, #0x60
    eor w10, w10, w8
    bic w10, w10, w9
    tst w10, #0x7fff
    b.ne next
    add w9, w25, #0x300
    ldr w28, [x21, w9, uxtw #2]
    mov w3, w25
    mov w4, w8
    mov w5, w28
    adr x2, match_format
    bl print_state
    add w27, w27, #1
    ubfx w8, w28, #16, #2
    cbnz w8, matched
    and w8, w28, #0xff
    and w9, w23, #0xff
    cmp w8, w9
    b.hs outside
    str w8, [sp, #0x60]
    ubfx w9, w23, #28, #3
    mov w10, #2
    lsl w9, w10, w9 // number of global pages
    add w9, w9, w8
    mov w10, #12
    mov w11, #16
    tst w23, #0x80000000
    csel w10, w11, w10, ne
    lsl x28, x9, x10
    add x9, x28, #0x70
    cmp x9, #0x100, lsl #12
    b.hi outside
    add x28, x21, x28
    mov w3, w8
    mov w4, w28
    ldr w5, [x28]
    mov x9, #1
    lsl x9, x9, x10
    add x9, x9, x8, lsl #2
    ldr w6, [x21, x9]
    adr x2, cb_format
    bl print_state
    ldr w3, [x28, #0x24]
    ldr w4, [x28, #0x20]
    ldr w5, [x28, #0x30]
    ldr w6, [x28, #0x58]
    adr x2, table_format
    bl print_state
    ldr w3, [x28, #0x64]
    ldr w4, [x28, #0x60]
    ldr w5, [x28, #0x68]
    adr x2, fault_format
    bl print_state
    b matched
outside:
    adr x2, outside_format
    bl print_state
matched:
    cmp w27, #4
    b.hs summary
next:
    add w25, w25, #1
    cmp w25, w26
    b.lo scan
summary:
    mov w3, w27
    adr x2, held_format
    bl print_state
    b finish
unsupported:
    adr x2, unsupported_format
    bl print_state
finish:
    mov w0, #-5
    ldp x27, x28, [sp, #0x50]
    ldp x25, x26, [sp, #0x40]
    ldp x23, x24, [sp, #0x30]
    ldp x21, x22, [sp, #0x20]
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp]
    add sp, sp, #0x100
    ret
print_state:
    str x30, [sp, #-16]!
    add x0, sp, #0x80
    mov x1, #0x80
    bl vendor_snprintf
    add x0, sp, #0x80
    mov w1, wzr
    bl vendor_log
    ldr x30, [sp], #16
    ret
dma_format:
    .asciz "X910 DMA held: UTRL=%x:%x UTRD=%x:%x"
id_format:
    .asciz "X910 SMMU ID0=%x ID1=%x CR0=%x SID=60"
match_format:
    .asciz "X910 SMMU match=%x SMR=%x S2CR=%x"
cb_format:
    .asciz "X910 SMMU CB=%x base=%x SCTLR=%x CBAR=%x"
table_format:
    .asciz "X910 SMMU TTBR0=%x:%x TCR=%x FSR=%x"
fault_format:
    .asciz "X910 SMMU FAR=%x:%x FSYNR=%x"
outside_format:
    .asciz "X910 SMMU CB outside decoded/mapped range; not read"
held_format:
    .asciz "X910 DMA blocked for mapping review; matches=%x"
unsupported_format:
    .asciz "X910 DMA blocked: unsupported SMMU layout"
