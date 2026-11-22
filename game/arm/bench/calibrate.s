@ Calibration loops with known cycle counts (ARM1 datasheet timings).
@ Data processing: 1S. Taken branch: 2S + 1N. Untaken branch: 1S. LDR: 1S + 1N + 1I.
@ S = 3 ticks, N = 6, I = 3; refresh adds 9 ticks in every 192.

        .text
        .global start
start:
alu_loop:                               @ R0 = count: (SUBS 1S) + (BNE 2S+1N) per pass: 15 ticks
        subs    r0, r0, #1
        bne     alu_loop
alu_done:
        mov     r0, r0
unrolled:                               @ 64 x ADD: 64S
        .rept   64
        add     r1, r1, r2
        .endr
unrolled_done:
        mov     r0, r0
ldr_loop:                               @ R0 = count, R3 = address: LDR is 1S+1N+1I
        ldr     r1, [r3]
        subs    r0, r0, #1
        bne     ldr_loop
ldr_done:
        mov     r0, r0
stm_block:                              @ STMIA of 8 registers: (n-1)S + 2N
        stmia   r3, {r4-r11}
stm_done:
        mov     r0, r0
