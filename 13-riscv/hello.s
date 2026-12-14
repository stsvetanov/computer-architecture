# hello.s - "Hello" in RISC-V assembly, talking straight to Linux.
#
# Chapter 13, Sections 13.6-13.7. A freestanding program with its own _start
# that makes two system calls via `ecall`: write() to print a string, and
# exit(). No C library is involved. RV64 Linux syscall numbers: write = 64,
# exit = 93; arguments go in a0, a1, a2 and the syscall number in a7.
#
# Build and run (needs the cross toolchain + QEMU, see README):
#   riscv64-linux-gnu-gcc -nostdlib -static -o hello hello.s
#   qemu-riscv64 ./hello

        .section .rodata
msg:    .ascii "Hello from RISC-V assembly!\n"
        .equ   len, . - msg

        .section .text
        .global _start
_start:
        li   a7, 64          # syscall number: write
        li   a0, 1           # fd 1 = stdout
        la   a1, msg         # buffer
        li   a2, len         # length
        ecall                # write(1, msg, len)

        li   a7, 93          # syscall number: exit
        li   a0, 0           # exit status 0
        ecall                # exit(0)
