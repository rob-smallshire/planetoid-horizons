@ motherships.s: the motherships' lines, exactly as phgame.motherships_ref.frame_lines.
@
@ mothership_lines: R10 = the renderer's context after render_frame (its eye,
@ basis, finished skyline and line list), R11 = the quarter-squares table.
@ Appends the lines of the motherships present (ms_present -> a word each, 0:
@ absent; at first, all present) to the frame's, yellow then green, then those
@ white (ms_white -> a word each, 1: white, game_ref's Game.white; at first,
@ none) in white, each after a colour marker, and sets the list's count. Their octahedra at ms_geom (->
@ ms_table at first; live.s: the game's, which moves them). With CTX_FAR (the
@ planetoid gone), one farther than it (less its half-height) from the eye, a
@ coordinate, is not drawn. Corrupts R0-R9, R12.
@
@ For each mothership, its faces' sides of the eye (front if n . eye >
@ offset) and its vertices in camera space; then, yellow edges then green,
@ each edge with a front face clipped (clip_camera), projected (project) and
@ drawn where it is above the skyline (sky_edge). No terrain is ever behind
@ a mothership: they are above the camera's highest point.

        .include "motherships-tables.s"

        .equ    CTX_EYE, 4
        .equ    CTX_BASIS, 16
        .equ    CTX_A, 100
        .equ    CTX_B, 112
        .equ    CTX_LINES, 184
        .equ    CTX_LPTR, 188
        .equ    CTX_EREC, 192
        .equ    CTX_FX, 52
        .equ    CTX_FY, 56
        .equ    CTX_ZNEAR, 60
        .equ    CTX_FAR, 2632
        .equ    CTX_HORIZON, 256
        .equ    SHIP_BYTES, 4 * (18 + 32 + 3) @ a mothership's table entry: vertices,
                                        @ faces, centre
        .equ    WORK_BYTES, 4 * (8 + 18)  @ its work: fronts, camera vertices

        .equ    MV_SHIP, 0              @ the working variables (mv)
        .equ    MV_EDGE, 4
        .equ    MV_EEND, 8
        .equ    MV_PASS, 12
        .equ    MV_WHITE, 16            @ the pass's motherships: white (1) or not (0)

        .text
        .global mothership_lines, emit_marker, line_count, ms_present, ms_geom, ms_white
        .equ    MAX_LINES, 1024

        .macro  qmul rd, ra, rb, t1, t2
        add     \t1, \ra, \rb
        sub     \t2, \ra, \rb
        ldr     \t1, [r11, \t1, lsl #2]
        ldr     \t2, [r11, \t2, lsl #2]
        sub     \rd, \t1, \t2
        .endm

mothership_lines:
        stmfd   r13!, {r14}
        ldr     r0, [r10, #CTX_EYE]     @ the eye above their lowest point (the vantage):
        qmul    r4, r0, r0, r2, r3      @ unhidden, the skyline all sky (motherships_ref.above)
        ldr     r0, [r10, #CTX_EYE + 4]
        qmul    r0, r0, r0, r2, r3
        add     r4, r4, r0
        ldr     r0, [r10, #CTX_EYE + 8]
        qmul    r0, r0, r0, r2, r3
        add     r4, r4, r0
        ldr     r0, =MS_LOW2
        cmp     r4, r0
        ble     0f
        mov     r0, #4096               @ (Y_MAX)
        add     r1, r10, #CTX_HORIZON
        mov     r2, #160
4:      str     r0, [r1], #4
        subs    r2, r2, #1
        bne     4b
0:
        ldr     r12, =ms_geom           @ each mothership: its fronts and camera vertices
        ldr     r12, [r12]
        ldr     r9, =ms_work
        mov     r8, #NSHIPS
1:      stmfd   r13!, {r8, r9, r12}
        ldr     r0, =ms_present         @ absent (game_ref's Game.present): nothing of it
        ldr     r0, [r0]
        rsb     r1, r8, #NSHIPS
        ldr     r0, [r0, r1, lsl #2]
        cmp     r0, #0
        beq     ms_out
        ldr     r0, [r10, #CTX_FAR]     @ far, in space?
        cmp     r0, #0
        beq     5f
        ldr     r1, =MS_HALF
        sub     r0, r0, r1
        ldr     r1, [r12, #4 * 50]
        ldr     r2, [r10, #CTX_EYE]
        sub     r1, r1, r2
        cmp     r1, r0
        bgt     ms_out
        cmn     r1, r0
        blt     ms_out
        ldr     r1, [r12, #4 * 51]
        ldr     r2, [r10, #CTX_EYE + 4]
        sub     r1, r1, r2
        cmp     r1, r0
        bgt     ms_out
        cmn     r1, r0
        blt     ms_out
        ldr     r1, [r12, #4 * 52]
        ldr     r2, [r10, #CTX_EYE + 8]
        sub     r1, r1, r2
        cmp     r1, r0
        bgt     ms_out
        cmn     r1, r0
        blt     ms_out
5:      add     r0, r12, #4 * 50        @ its centre: its bounding sphere wholly outside a
        bl      ms_cam                  @ clip plane (as render_ref.frustum_sides, each
        ldr     r1, =MS_HALF            @ less its radius times at least its normal's
        ldr     r0, [r10, #CTX_ZNEAR]   @ length)? then nothing of it is drawn
        sub     r0, r7, r0
        cmn     r0, r1
        blt     ms_out
        ldr     r1, =MS_CULL
        ldr     r2, [r10, #CTX_FX]
        qmul    r2, r2, r5, r3, r4      @ fx x
        mov     r3, r7, lsl #10
        add     r3, r3, r7, lsl #8      @ 1280 z
        add     r0, r3, r2
        cmn     r0, r1
        blt     ms_out
        sub     r0, r3, r2
        sub     r0, r0, r7
        cmn     r0, r1
        blt     ms_out
        ldr     r2, [r10, #CTX_FY]
        qmul    r2, r2, r6, r3, r4      @ fy y
        mov     r3, r7, lsl #11         @ 2048 z
        sub     r0, r3, r2
        cmn     r0, r1
        blt     ms_out
        add     r0, r3, r2
        sub     r0, r0, r7
        cmn     r0, r1
        blt     ms_out
        ldmia   r13, {r8, r9, r12}
        add     r0, r10, #CTX_EYE
        ldmia   r0, {r4, r5, r6}
        add     r7, r12, #4 * 18        @ its faces
        mov     r8, #8
2:      ldmia   r7!, {r0, r1, r2, r3}   @ normal, offset
        qmul    r0, r0, r4, r14, r0
        qmul    r1, r1, r5, r14, r1
        add     r0, r0, r1
        qmul    r2, r2, r6, r14, r2
        add     r0, r0, r2
        cmp     r0, r3
        movgt   r0, #1
        movle   r0, #0
        str     r0, [r9], #4
        subs    r8, r8, #1
        bne     2b
        mov     r8, #6                  @ its vertices, to camera space
3:      stmfd   r13!, {r8, r9, r12}
        mov     r0, r12
        bl      ms_cam
        ldmfd   r13!, {r8, r9, r12}
        stmia   r9!, {r5, r6, r7}
        add     r12, r12, #12
        subs    r8, r8, #1
        bne     3b
        ldmfd   r13!, {r8, r9, r12}
4:      add     r12, r12, #SHIP_BYTES
        add     r9, r9, #WORK_BYTES
        subs    r8, r8, #1
        bne     1b
        b       ms_edges_now
ms_out: ldmfd   r13!, {r8, r9, r12}     @ (out of view: no face a front face)
        mov     r0, #0
        mov     r1, #0
        mov     r2, #0
        mov     r3, #0
        stmia   r9, {r0, r1, r2, r3}
        add     r4, r9, #16
        stmia   r4, {r0, r1, r2, r3}
        b       4b
ms_edges_now:
        ldr     r0, =mv                 @ the yellow edges, then the green, each behind
        mov     r1, #0                  @ a colour marker, of those not white
        str     r1, [r0, #MV_WHITE]
        mov     r0, #3
        mov     r2, #YELLOW_EDGES
        bl      ms_group
        mov     r0, #2
        mov     r1, #YELLOW_EDGES
        mov     r2, #NEDGES
        bl      ms_group
        ldr     r0, =mv                 @ then every edge of those white, in white
        mov     r1, #1
        str     r1, [r0, #MV_WHITE]
        mov     r0, #7
        mov     r1, #0
        mov     r2, #NEDGES
        bl      ms_group
        bl      line_count
        ldmfd   r13!, {pc}

@ R0 = a colour, R1 R2 = edges: a colour marker, then the edges' lines (the
@ marker taken back if none). Corrupts R0-R9, R12.
ms_group:
        stmfd   r13!, {r1, r2, r14}
        bl      emit_marker
        ldmfd   r13!, {r0, r1}
        ldr     r2, [r10, #CTX_LPTR]
        str     r2, [r13, #-4]!
        bl      ms_pass
        ldr     r0, [r10, #CTX_LPTR]
        ldr     r1, [r13], #4
        cmp     r0, r1
        subeq   r1, r1, #4              @ nothing after the marker: back past it
        streq   r1, [r10, #CTX_LPTR]
        ldmfd   r13!, {pc}

@ R0 = a colour: a colour marker (MARKER, colour, 0, 0) onto the frame's lines,
@ if there is room (as emit_run). Corrupts R0-R2.
emit_marker:
        ldr     r2, [r10, #CTX_LPTR]
        ldr     r1, [r10, #CTX_LINES]
        add     r1, r1, #4 * MAX_LINES
        add     r1, r1, #4
        cmp     r2, r1
        movhs   pc, r14
        mov     r1, #255
        orr     r0, r1, r0, lsl #8
        str     r0, [r2], #4
        str     r2, [r10, #CTX_LPTR]
        mov     pc, r14

@ The frame's line count from its end, as the skyline's end sets it.
@ Corrupts R0, R1.
line_count:
        ldr     r0, [r10, #CTX_LPTR]
        ldr     r1, [r10, #CTX_LINES]
        sub     r0, r0, r1
        sub     r0, r0, #4
        mov     r0, r0, lsr #2
        str     r0, [r1]
        mov     pc, r14

@ Edges R0 to R1 (exclusive) of every mothership, in turn: those with a front
@ face clipped, projected and drawn above the skyline. Corrupts R0-R9, R12.
ms_pass:
        stmfd   r13!, {r14}
        ldr     r2, =mv
        str     r0, [r2, #MV_PASS]
        str     r1, [r2, #MV_EEND]
        mov     r3, #0
        str     r3, [r2, #MV_SHIP]
p_ship: ldr     r2, =mv
        ldr     r0, [r2, #MV_PASS]
        str     r0, [r2, #MV_EDGE]
        ldr     r0, =ms_white           @ (not of the pass's: none of its edges)
        ldr     r0, [r0]
        ldr     r1, [r2, #MV_SHIP]
        ldr     r0, [r0, r1, lsl #2]
        ldr     r1, [r2, #MV_WHITE]
        cmp     r0, r1
        bne     p_next
p_edge: ldr     r2, =mv
        ldr     r0, [r2, #MV_EDGE]
        ldr     r1, [r2, #MV_EEND]
        cmp     r0, r1
        bhs     p_next
        add     r1, r0, #1
        str     r1, [r2, #MV_EDGE]
        ldr     r1, =ms_edges
        add     r1, r1, r0, lsl #4
        ldmia   r1, {r4, r5, r6, r7}    @ vertex a, vertex b, face, face
        ldr     r0, [r2, #MV_SHIP]
        ldr     r9, =ms_work
        mov     r1, #WORK_BYTES
        qmul    r0, r0, r1, r2, r3
        add     r9, r9, r0              @ the mothership's work: fronts, then vertices
        ldr     r0, [r9, r6, lsl #2]
        ldr     r1, [r9, r7, lsl #2]
        orrs    r0, r0, r1
        beq     p_edge                  @ both its faces back faces
        add     r9, r9, #4 * 8
        add     r4, r4, r4, lsl #1
        add     r0, r9, r4, lsl #2
        ldmia   r0, {r0, r1, r2}
        add     r3, r10, #CTX_A
        stmia   r3, {r0, r1, r2}
        add     r5, r5, r5, lsl #1
        add     r0, r9, r5, lsl #2
        ldmia   r0, {r0, r1, r2}
        add     r3, r10, #CTX_B
        stmia   r3, {r0, r1, r2}
        bl      clip_camera
        cmp     r0, #0
        blt     p_edge
        add     r0, r10, #CTX_A         @ its ends on screen: a screen record
        ldmia   r0, {r5, r6, r7}
        bl      project
        ldr     r0, =ms_rec + 4
        stmia   r0, {r5, r6, r7}
        add     r0, r10, #CTX_B
        ldmia   r0, {r5, r6, r7}
        bl      project
        ldr     r0, =ms_rec + 16
        stmia   r0, {r5, r6, r7}
        ldr     r0, =ms_rec
        str     r0, [r10, #CTX_EREC]
        bl      sky_edge
        b       p_edge
p_next: ldr     r2, =mv
        ldr     r0, [r2, #MV_SHIP]
        add     r0, r0, #1
        str     r0, [r2, #MV_SHIP]
        cmp     r0, #NSHIPS
        blo     p_ship
        ldmfd   r13!, {pc}

@ R0 -> a world point -> R5 R6 R7 = camera x y z, as motherships_ref.to_camera.
@ Corrupts R0-R4, R8, R9.
ms_cam:
        ldmia   r0, {r5, r6, r7}
        ldr     r0, [r10, #CTX_EYE]
        sub     r5, r5, r0
        ldr     r0, [r10, #CTX_EYE + 4]
        sub     r6, r6, r0
        ldr     r0, [r10, #CTX_EYE + 8]
        sub     r7, r7, r0
        add     r8, r10, #CTX_BASIS
        .irp    k, 0, 1, 2
        ldmia   r8!, {r0, r1, r2}
        qmul    r3, r0, r5, r4, r9
        qmul    r0, r1, r6, r4, r9
        add     r3, r3, r0
        qmul    r0, r2, r7, r4, r9
        add     r3, r3, r0
        mov     r3, r3, asr #14
        str     r3, [r13, #-4]!
        .endr
        ldmfd   r13!, {r5, r6, r7}      @ (pushed x, y, z: popped z, y, x)
        mov     r0, r5
        mov     r5, r7
        mov     r7, r0
        mov     pc, r14

        .ltorg
        .align  2
mv:     .space  20
ms_rec: .space  4 * 7                   @ a screen record: stamp, xa ya iza, xb yb izb
ms_work:
        .space  WORK_BYTES * NSHIPS
ms_geom:                                @ -> the motherships' octahedra (live.s: the game's)
        .word   ms_table
ms_present:                             @ -> each mothership's presence (live.s: the game's)
        .word   ms_all
ms_all: .rept   NSHIPS
        .word   1
        .endr
ms_white:                               @ -> each mothership's whiteness (live.s: the game's)
        .word   ms_none
ms_none:
        .rept   NSHIPS
        .word   0
        .endr
