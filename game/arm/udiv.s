@ Unsigned division for the ARM1, unrolled restoring, for a known quotient size.
@
@ Entry udivN computes R0 / R1 for a quotient of at most N bits (R0 < R1 << N),
@ with R1 <= 32767. Each bit is CMP, SUBCS, ADC: 3 S cycles (9 ticks).
@ Out: R0 = quotient, R3 = remainder. Corrupts R2. Bounds are the caller's
@ to guarantee; the reference renderer (phgame.render_ref) asserts them.

        .text
        .global udiv16, udiv15, udiv12, udiv5

        .macro  step k
        cmp     r0, r1, lsl #\k
        subcs   r0, r0, r1, lsl #\k
        adc     r2, r2, r2
        .endm

udiv16: mov     r2, #0
        step    15
        b       1f
udiv15: mov     r2, #0
1:      step    14
        step    13
        step    12
        b       2f
udiv12: mov     r2, #0
2:      step    11
        step    10
        step    9
        step    8
        step    7
        step    6
        step    5
        b       3f
udiv5:  mov     r2, #0
3:      step    4
        step    3
        step    2
        step    1
        step    0
        mov     r3, r0
        mov     r0, r2
        mov     pc, r14
