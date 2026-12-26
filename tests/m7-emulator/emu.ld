MEMORY { FLASH (rx): ORIGIN = 0x08000000, LENGTH = 8M  RAM (rwx): ORIGIN = 0x24000000, LENGTH = 4M }
_estack = 0x24400000;
SECTIONS { .text : { KEEP(*(.isr)) *(.text*) *(.rodata*) *(.ARM.*) } > FLASH .init_array : { __s = .; KEEP(*(.init_array*)) __e = .; } > FLASH .data : { *(.data*) } > RAM .bss : { __bss_start__ = .; *(.bss*) *(COMMON) __bss_end__ = .; end = .; } > RAM }
