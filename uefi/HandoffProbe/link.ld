ENTRY(_start)
SECTIONS {
  . = 0xfffffff007005000;
  .text : { *(.text.entry) *(.text*) *(.rodata*) *(.data*) }
  . = ALIGN(0x1000);
  __bss_start = .;
  .bss (NOLOAD) : { *(.bss*) *(COMMON) . = ALIGN(16); . += 0x10000; __stack_top = .; }
  __image_end = ALIGN(0x1000);
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
