@ Bench entry points for the maths routines (run with phgame.armtime).

        .text
        .global start
start:
init_entry:
        bl      init_squares
init_done:
        mov     r0, r0
mul_entry:
        bl      mul16
mul_done:
        mov     r0, r0
mul_inline:                             @ the five instructions, inline (no BL/return)
        add     r2, r0, r1
        sub     r3, r0, r1
        ldr     r2, [r11, r2, lsl #2]
        ldr     r3, [r11, r3, lsl #2]
        sub     r0, r2, r3
mul_inline_done:
        mov     r0, r0
udiv16_entry:
        bl      udiv16
udiv16_done:
        mov     r0, r0
udiv12_entry:
        bl      udiv12
udiv12_done:
        mov     r0, r0
udiv5_entry:
        bl      udiv5
udiv5_done:
        mov     r0, r0
shiftadd_entry:                         @ for comparison: 16-step shift-and-add, R0 * R1 (R1 >= 0)
        mov     r2, #0
        mov     r3, #16
1:      movs    r1, r1, lsr #1
        addcs   r2, r2, r0
        mov     r0, r0, lsl #1
        subs    r3, r3, #1
        bne     1b
        mov     r0, r2
shiftadd_done:
        mov     r0, r0
