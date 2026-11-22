@ live.s: the terrain orbit rendered on the ARM, frame by frame (render.s),
@ and streamed to the host (host/hframe.asm) through R1, raw: per frame a
@ line count (at most 254), then x0 y0 x1 y1 per line, then the cells to
@ clear (dirty.s: those the frame two back touched); &FF to stop.
@
@ The build (phgame.live) defines the layout: GEOM (where the geometry blob
@ must sit, its pointers being absolute), CTX, STACK_TOP, WORK and WORK_END
@ (the per-frame caches, cleared once), SQUARES, NPOSES, LOOPS (0: for
@ ever), CTX_BYTES and CTX_LINES (phgame.armgeom.CTX).

        .equ    TUBE, 0x1000000
        .equ    R1STATUS, 0x00
        .equ    R1DATA, 0x04
        .equ    MAGIC, 0xFE
        .equ    POSE_BYTES, 48          @ eye (3 words), then the basis (9): CTX + 4 onwards

        .text
        .global start, geom_blob
start:
        ldr     r13, =STACK_TOP
        ldr     r11, =SQUARES
        bl      init_squares
        ldr     r0, =WORK               @ the caches' stamps start clear
        ldr     r1, =WORK_END
        mov     r2, #0
        mov     r3, #0
        mov     r4, #0
        mov     r5, #0
        mov     r6, #0
        mov     r7, #0
        mov     r8, #0
        mov     r9, #0
1:      stmia   r0!, {r2-r9}
        cmp     r0, r1
        blo     1b
        ldr     r0, =ctx_template       @ the context: pointers and constants
        ldr     r1, =CTX
        mov     r12, #CTX_BYTES / 32
2:      ldmia   r0!, {r2-r9}
        stmia   r1!, {r2-r9}
        subs    r12, r12, #1
        bne     2b
        mov     r12, #TUBE
        adr     r4, vdu_setup           @ MODE 2, cursor off, then take R1
        mov     r5, #vdu_setup_end - vdu_setup
3:      ldrb    r0, [r4], #1
        bl      put
        subs    r5, r5, #1
        bne     3b
        mov     r0, #MAGIC
        bl      put
        mov     r8, #LOOPS
orbit:
        mov     r7, #0                  @ the pose
frame:
        ldr     r10, =CTX
        ldr     r0, [r10]               @ a new frame stamp
        add     r0, r0, #1
        str     r0, [r10]
        ldr     r0, =poses
        add     r0, r0, r7, lsl #5
        add     r0, r0, r7, lsl #4
        add     r9, r10, #4
        ldmia   r0!, {r1-r6}
        stmia   r9!, {r1-r6}
        ldmia   r0, {r1-r6}
        stmia   r9, {r1-r6}
        stmfd   r13!, {r7, r8}
        bl      render_frame
        ldmfd   r13!, {r7, r8}
        mov     r12, #TUBE
        ldr     r4, [r10, #CTX_LINES]
        ldr     r5, [r4], #4            @ the line count
        cmp     r5, #254
        movhi   r5, #254
        mov     r0, r5
        bl      put
        movs    r5, r5, lsl #2
        beq     sent
4:      ldrb    r0, [r4], #1
        bl      put
        subs    r5, r5, #1
        bne     4b
sent:
        ldr     r0, [r10]               @ the clear: the runs this buffer's last frame
        and     r0, r0, #1              @ touched (two frames back; at first, all of it)
        adr     r4, clears
        add     r4, r4, r0, lsl #10
        ldrb    r5, [r4]
        mov     r0, r5
        bl      put
        cmp     r5, #255
        beq     3f
        adds    r5, r5, r5, lsl #1
        beq     3f
        add     r6, r4, #1
2:      ldrb    r0, [r6], #1
        bl      put
        subs    r5, r5, #1
        bne     2b
3:      mov     r0, r4                  @ then this frame's, for two frames on
        stmfd   r13!, {r7, r8}
        bl      dirty_runs
        ldmfd   r13!, {r7, r8}
        add     r7, r7, #1
        cmp     r7, #NPOSES
        blo     frame
        cmp     r8, #0
        beq     orbit
        subs    r8, r8, #1
        bne     orbit
        mov     r12, #TUBE              @ (dirty_runs used R12)
        mov     r0, #0xFF
        bl      put
        swi     0x11                    @ Exit

put:                                    @ R0 to R1, waiting for room; R12 = TUBE
        ldrb    r1, [r12, #R1STATUS]
        tst     r1, #0x40
        beq     put
        strb    r0, [r12, #R1DATA]
        mov     pc, r14

vdu_setup:
        .byte   22, 2, 23, 1, 0, 0, 0, 0, 0, 0, 0, 0
vdu_setup_end:
        .align  2
        .ltorg
clears:                                 @ two run lists (phgame.dirty), 1 KB apart
        .byte   255
        .space  1023
        .byte   255
        .space  1023
        .org    GEOM - 0x8000
geom_blob:
        .incbin "live-geometry.bin"
poses:
        .incbin "live-poses.bin"
ctx_template:
        .incbin "live-context.bin"
