@ Multiplication for the ARM1, which has no MUL: quarter squares.
@
@   a * b = q(a + b) - q(a - b),  q(n) = floor(n * n / 4)
@
@ exact, because a + b and a - b have the same parity. The table holds q(n)
@ for -65534 <= n <= 65534, centred on R11 (512 KB of the AES's 4 MB), so
@ operands up to |32767| work, signed, and the product is a full 32 bits.
@
@ init_squares builds the table with q(n + 1) = q(n) + floor((n + 1) / 2).

        .equ    QMAX, 65534

        .text
        .global init_squares, mul16

init_squares:                           @ R11 = the table's centre; corrupts R0-R3
        mov     r0, #0                  @ n
        mov     r1, #0                  @ q(n)
        ldr     r3, =QMAX
1:      str     r1, [r11, r0, lsl #2]
        rsb     r2, r0, #0
        str     r1, [r11, r2, lsl #2]   @ q(-n) = q(n)
        add     r0, r0, #1
        add     r1, r1, r0, lsr #1
        cmp     r0, r3
        bls     1b
        mov     pc, r14

mul16:                                  @ R0 = R0 * R1 (|R0|, |R1| <= 32767); corrupts R2, R3
        add     r2, r0, r1
        sub     r3, r0, r1
        ldr     r2, [r11, r2, lsl #2]
        ldr     r3, [r11, r3, lsl #2]
        sub     r0, r2, r3
        mov     pc, r14

        .ltorg
