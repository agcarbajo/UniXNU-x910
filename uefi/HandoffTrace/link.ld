ENTRY(_start)
SECTIONS {
 . = 0;
 .text : { KEEP(*(.text.entry)) *(.text*) }
 .rodata : { *(.rodata*) }
 .data : { *(.data*) }
 . = ALIGN(16);
 __file_end = .;
 .bss (NOLOAD) : { *(.bss*) *(COMMON) }
 . = ALIGN(16);
 . += 16384;
 trace_stack_top = .;
 __image_end = .;
 /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
