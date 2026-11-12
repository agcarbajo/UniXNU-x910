// Bound the vendor's otherwise unbounded peer-UIC queue-drain wait.
// No doorbell, descriptor, queue run/stop or UIC register is written here.
.text
.global ufs_peer_queue_guard
ufs_peer_queue_guard:
    sub sp, sp, #0xc0
    stp x29, x30, [sp]
    stp x19, x20, [sp, #0x10]
    stp x21, x22, [sp, #0x20]
    mov x19, x0
    ldr x21, [x19, #8]
    mov w9, #0x4058
    ldr w3, [x21, x9]
    mov w9, #0x4078
    ldr w4, [x21, x9]
    mov w9, #0x4060
    ldr w5, [x21, x9]
    mov w9, #0x4080
    ldr w6, [x21, x9]
    adr x2, queues_format
    bl print_state
    mov w20, #0x86a0
    movk w20, #1, lsl #16 // 100000 polls, <=100000 delay calls
poll:
    mov w9, #0x4058
    ldr w3, [x21, x9]
    mov w9, #0x4078
    ldr w4, [x21, x9]
    orr w8, w3, w4
    cbz w8, ready
    subs w20, w20, #1
    b.eq timed_out
    mov w0, #1
    bl vendor_stall
    b poll
timed_out:
    mov w9, #0x4030
    ldr w5, [x21, x9]
    mov w9, #0x4034
    ldr w6, [x21, x9]
    adr x2, busy_format
    bl print_state
    mov w0, #-5
    b finish
ready:
    mov w0, #0
finish:
    ldp x21, x22, [sp, #0x20]
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp]
    add sp, sp, #0xc0
    ret

print_state:
    str x30, [sp, #-16]!
    add x0, sp, #0x40
    mov x1, #0x80
    bl vendor_snprintf
    add x0, sp, #0x40
    mov w1, #0
    bl vendor_log
    ldr x30, [sp], #16
    ret
queues_format:
    .asciz "X910 peer queues: DB=%x TMDB=%x RSR=%x/%x"
busy_format:
    .asciz "X910 peer busy: DB=%x TMDB=%x HCS=%x HCE=%x"

.org 0x300
.global ufs_peer_trace
ufs_peer_trace:
    sub sp, sp, #0xc0
    stp x29, x30, [sp]
    stp x19, x20, [sp, #0x10]
    mov x19, x0
    adr x2, begin_format
    bl print_state
    mov x0, x19
    bl vendor_peer_capability
    mov w20, w0
    mov w3, w0
    adr x2, done_format
    bl print_state
    mov w0, w20
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp]
    add sp, sp, #0xc0
    ret
begin_format:
    .asciz "X910 peer begin"
done_format:
    .asciz "X910 peer done: status=%x"
