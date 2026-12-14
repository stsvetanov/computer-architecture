; addressing_modes.asm - x86-64 addressing modes, called from C.
;
; Chapter 5, Section 5.4 and Table 5.2. An addressing mode is the rule the
; CPU uses to find an operand. x86-64 has a rich set; this file shows the
; common ones as small functions that C can call. Assemble with NASM for the
; System V AMD64 ABI (Linux), where integer arguments arrive in
;   rdi, rsi, rdx, rcx, r8, r9   and the result is returned in rax.
;
; Build (see the Makefile):
;   nasm -f elf64 addressing_modes.asm -o addressing_modes.o
;   gcc addressing_main.c addressing_modes.o -o addressing

        global asm_immediate
        global asm_register_add
        global asm_load_global
        global asm_array_elem
        global asm_sum

        section .data
; A global the direct-addressing example reads.
the_answer: dq 42

        section .text

; long asm_immediate(void);
; IMMEDIATE addressing: the operand 1234 is encoded inside the instruction.
asm_immediate:
        mov     rax, 1234            ; immediate operand
        ret

; long asm_register_add(long a, long b);
; REGISTER addressing: both operands are already in registers (rdi, rsi).
asm_register_add:
        mov     rax, rdi             ; a
        add     rax, rsi             ; a + b
        ret

; long asm_load_global(void);
; DIRECT (RIP-relative) addressing: read a fixed memory location by label.
asm_load_global:
        mov     rax, [rel the_answer]
        ret

; long asm_array_elem(long *arr, long i);
; BASE + INDEX*SCALE addressing: arr in rdi, i in rsi, 8-byte elements.
; One instruction computes the address arr + i*8 and loads from it.
asm_array_elem:
        mov     rax, [rdi + rsi*8]   ; load arr[i]
        ret

; long asm_sum(long *arr, long n);
; A loop that uses INDEXED addressing to walk an array and add it up.
asm_sum:
        xor     rax, rax             ; sum = 0
        xor     rcx, rcx             ; i = 0
.loop:
        cmp     rcx, rsi             ; i < n ?
        jge     .done
        add     rax, [rdi + rcx*8]   ; sum += arr[i]   (base+index*scale)
        inc     rcx                  ; i++
        jmp     .loop
.done:
        ret
