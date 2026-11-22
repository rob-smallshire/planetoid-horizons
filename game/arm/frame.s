@ ARM side of the frame experiment: stream a recorded orbit of terrain line
@ lists to the host through R1, raw, LOOPS times; then &FF to stop, and Exit.
@ The stream (phgame.dirty.stream): per frame a count, x0 y0 x1 y1 per line,
@ how many of the last lines are yellow and green, the sprites (a count, 3 bytes each), then the clear: R, and R runs of 3
@ bytes (none if R = 255).
@ LOOPS comes from the build (--defsym); 0 loops for ever (stop with Break).

        .equ    TUBE, 0x1000000
        .equ    R1STATUS, 0x00
        .equ    R1DATA, 0x04
        .equ    R2STATUS, 0x08
        .equ    R2DATA, 0x0C
        .equ    MAGIC, 0xFE
        .ifndef LOOPS
        .equ    LOOPS, 1
        .endif

        .text
        .global start
start:
        mov     r12, #TUBE
        adr     r4, vdu_setup           @ MODE 2, cursor off
        mov     r5, #vdu_setup_end - vdu_setup
1:      ldrb    r0, [r4], #1
        bl      put
        subs    r5, r5, #1
        bne     1b
        mov     r0, #MAGIC
        bl      put
        mov     r8, #LOOPS
orbit:
        adr     r4, lines
        ldr     r9, lines_end_addr
frame:
        ldrb    r5, [r4], #1            @ the frame's line count
        mov     r0, r5
        bl      put
        add     r5, r5, r5              @ 4 bytes a line
        adds    r5, r5, r5
        beq     colours
2:      ldrb    r0, [r4], #1
        bl      put
        subs    r5, r5, #1
        bne     2b
colours:
        ldrb    r0, [r4], #1            @ how many of the last lines are yellow, green
        bl      put
        ldrb    r0, [r4], #1
        bl      put
sprites:
        ldrb    r5, [r4], #1            @ the sprites (3 bytes each)
        mov     r0, r5
        bl      put
        adds    r5, r5, r5, lsl #1
        beq     clears
4:      ldrb    r0, [r4], #1
        bl      put
        subs    r5, r5, #1
        bne     4b
clears:
        ldrb    r5, [r4], #1            @ the runs to clear
        mov     r0, r5
        bl      put
        cmp     r5, #255
        beq     frame_done
        adds    r5, r5, r5, lsl #1      @ 3 bytes a run
        beq     frame_done
3:      ldrb    r0, [r4], #1
        bl      put
        subs    r5, r5, #1
        bne     3b
frame_done:
        cmp     r4, r9
        blo     frame
        cmp     r8, #0              @ LOOPS = 0: for ever
        beq     orbit
        subs    r8, r8, #1
        bne     orbit
        mov     r0, #0xFF
        bl      put
        mov     r12, #TUBE              @ R2 empty before the Executive has it back:
9:      ldrb    r0, [r12, #R2STATUS]    @ the host's keys, until its &FF
        tst     r0, #0x80
        beq     9b
        ldrb    r0, [r12, #R2DATA]
        cmp     r0, #0xFF
        bne     9b
        swi     0x11                    @ Exit

put:                                    @ R0 to R1, waiting for room
        ldrb    r1, [r12, #R1STATUS]
        tst     r1, #0x40
        beq     put
        strb    r0, [r12, #R1DATA]
        mov     pc, r14

vdu_setup:
        .byte   22, 2, 23, 1, 0, 0, 0, 0, 0, 0, 0, 0
vdu_setup_end:
        .align  2
lines_end_addr:
        .word   lines_end
lines:
        .incbin "terrain-stream.bin"
lines_end:
        .align  2
