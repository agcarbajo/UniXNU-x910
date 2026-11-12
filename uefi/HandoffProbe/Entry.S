// SPDX-License-Identifier: BSD-2-Clause-Patent
.section .text.entry,"ax"
.global _start
_start:
  // DarwinBoot supplies boot_args PA in x0. Use our own owned-RAM stack.
  adrp x1, __stack_top
  add x1, x1, :lo12:__stack_top
  mov sp, x1
  bl probe_main
1:
  wfe
  b 1b
