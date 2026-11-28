@ humans.s: the humans' sprites, exactly as phgame.humans_ref.frame_humans.
@
@ human_sprites: R10 = the renderer's context (its eye and basis), R11 = the
@ quarter-squares table, R9 -> the sprite list (a count word, then five words
@ a sprite: left, top, number, width, height), R12 -> the radial index
@ (radial.s). Appends the sprites of the humans the terrain leaves in sight,
@ far to near (at most MAX_DRAWN, the nearest). Corrupts R0-R8, R12.
@
@ 1. Candidates: each human not beyond the horizon of the core's inscribed
@    sphere (one dot product against a threshold made once a frame), its feet
@    on the screen, big enough, its sprite (size step, rotation from its
@    radial's tip) wholly on the screen below the scanner, its test point in
@    view; sorted far to near by the feet's iz.
@ 2. Nearest first, until MAX_DRAWN: hidden if the segment from the eye to
@    the test point enters the core, or passes through one of the human's
@    blockers (fixed: the pyramids not wholly in its shadow), each an exact
@    clip by its 4 walls and 4 gauge planes, the test point's side of each
@    plane precomputed.

        .include "humans-tables.s"

        .equ    CTX_FRAME, 0
        .equ    CTX_EYE, 4
        .equ    CTX_BASIS, 16
        .equ    CTX_ZNEAR, 60
        .equ    CTX_FAR, 2632
        .equ    CTX_ORDER, 244
        .equ    CTX_LINES, 184
        .equ    CTX_LPTR, 188
        .equ    CTX_A, 100
        .equ    CTX_B, 112
        .equ    CYAN, 6
        .equ    PLAYFIELD_TOP, 32
        .equ    ONE, 1 << 27            @ a gauge plane: m . x = ONE (1.14 x world units)

        .equ    H_TIP, 12               @ a human (humans_ref.table_words): feet, tip,
        .equ    H_TOP, 24               @ test point, core plane, blockers' count, direction
        .equ    H_CORE, 36
        .equ    H_NBLOCK, 40
        .equ    H_D, 44
        .equ    H_BLOCKERS, 56          @ each: index, the order of its planes, their
        .equ    BLOCKER_BYTES, 40       @ values at the test point (inside where positive)

        .equ    C_DEPTH, 0              @ a candidate, 8 words
        .equ    C_INDEX, 4
        .equ    C_PX, 8
        .equ    C_PY, 12
        .equ    C_LEFT, 16
        .equ    C_TOP, 20
        .equ    C_N, 24
        .equ    C_REC, 28

        .equ    HV_BLOB, 0              @ the working variables (hv)
        .equ    HV_LIST, 4
        .equ    HV_CEND, 8
        .equ    HV_HI, 16
        .equ    HV_STEP, 20             @ step, x16, y16, iz: consecutive
        .equ    HV_X16, 24
        .equ    HV_Y16, 28
        .equ    HV_IZ, 32
        .equ    HV_N, 36                @ n, left, top: consecutive
        .equ    HV_LEFT, 40
        .equ    HV_TOPY, 44
        .equ    HV_PI, 48
        .equ    HV_CAND, 52
        .equ    HV_LPTR, 56             @ the list of humans not beyond the horizon
        .equ    HV_LEND, 60
        .equ    HV_NDRAWN, 68
        .equ    HV_DRAWN, 80            @ MAX_DRAWN candidate pointers

        .text
        .global human_sprites, object_sprites, effect_lines, popup_sprites, human_states, sprite_depths
        .global shrapnel_sprites, palette_lines, bracket_lines
        .global emit_line

        .macro  qmul rd, ra, rb, t1, t2
        add     \t1, \ra, \rb
        sub     \t2, \ra, \rb
        ldr     \t1, [r11, \t1, lsl #2]
        ldr     \t2, [r11, \t2, lsl #2]
        sub     \rd, \t1, \t2
        .endm

@ rd = (the vector at rp, 1.14) . (R4 R5 R6); t1-t3 scratch, all distinct.
        .macro  dot rd, rp, t1, t2, t3
        ldr     \t3, [\rp]
        qmul    \rd, \t3, r4, \t1, \t2
        ldr     \t3, [\rp, #4]
        qmul    \t3, \t3, r5, \t1, \t2
        add     \rd, \rd, \t3
        ldr     \t3, [\rp, #8]
        qmul    \t3, \t3, r6, \t1, \t2
        add     \rd, \rd, \t3
        .endm

human_sprites:
        stmfd   r13!, {r9, r10, r11, r14}
        ldr     r0, =hv
        str     r12, [r0, #HV_BLOB]
        str     r9, [r0, #HV_LIST]
        ldr     r1, =cands
        str     r1, [r0, #HV_CEND]
        add     r0, r10, #CTX_EYE       @ the horizon threshold: T = rho cos B
        ldmia   r0, {r4, r5, r6}        @ - sin B (sqrt(|e|^2 - rho^2) + 1) - margin
        qmul    r0, r4, r4, r2, r3
        qmul    r1, r5, r5, r2, r3
        add     r0, r0, r1
        qmul    r1, r6, r6, r2, r3
        add     r0, r0, r1
        ldr     r1, =HZ_RHO2
        subs    r0, r0, r1
        movlt   r0, #0
        bl      isqrt
        add     r0, r0, #1
        ldr     r1, =HZ_SINB
        qmul    r0, r0, r1, r2, r3
        ldr     r1, =HZ_RHO_COSB
        sub     r0, r1, r0
        sub     r9, r0, #HZ_MARGIN

        ldr     r12, =human_table + H_D @ those not beyond it (d . e >= T) onto a list:
        mov     r8, #0                  @ (the human, its index); the eye in R4-R6
        ldr     r14, =hlist
0:      ldr     r1, =human_states       @ (on the ground only, if the game says)
        ldr     r1, [r1]
        cmp     r1, #0
        ldrne   r1, [r1, r8, lsl #2]
        cmpne   r1, #0
        bne     5f
        ldmia   r12, {r1, r2, r3}
        qmul    r0, r1, r4, r7, r0
        qmul    r1, r2, r5, r7, r1
        add     r0, r0, r1
        qmul    r1, r3, r6, r7, r1
        add     r0, r0, r1
        cmp     r0, r9
        subge   r1, r12, #H_D
        stmgeia r14!, {r1, r8}
5:      add     r12, r12, #HUMAN_BYTES
        add     r8, r8, #1
        cmp     r8, #HUMANS
        blt     0b
        ldr     r0, =hv
        str     r14, [r0, #HV_LEND]
        ldr     r1, =hlist
        str     r1, [r0, #HV_LPTR]

@ ---- 1. the candidates
h_loop:
        ldr     r0, =hv
        ldr     r1, [r0, #HV_LPTR]
        ldr     r2, [r0, #HV_LEND]
        cmp     r1, r2
        bhs     h_done
        ldmia   r1!, {r2, r3}           @ a human, its index (LDM loads in register order)
        str     r1, [r0, #HV_LPTR]
        str     r3, [r0, #HV_HI]
        mov     r12, r2
        mov     r0, r12                 @ the feet: possibly on the screen
        bl      cam_point
        ldr     r0, [r10, #CTX_ZNEAR]
        cmp     r7, r0
        ble     h_next
        movs    r0, r5                  @ 8 |x| < 5 z
        rsbmi   r0, r0, #0
        add     r1, r7, r7, lsl #2
        cmp     r1, r0, lsl #3
        ble     h_next
        movs    r0, r6                  @ 2 |y| < z
        rsbmi   r0, r0, #0
        cmp     r7, r0, lsl #1
        ble     h_next
        bl      project                 @ R5 R6 R7 = X16 Y16 iz
        cmp     r5, #0                  @ and not clamped
        ble     h_next
        ldr     r0, =2559
        cmp     r5, r0
        bge     h_next
        cmp     r6, #0
        ble     h_next
        ldr     r0, =4095
        cmp     r6, r0
        bge     h_next
        ldr     r0, =SIZE_K             @ 4 x rows = (SIZE_K iz) >> 18
        qmul    r0, r0, r7, r1, r2
        mov     r0, r0, asr #18
        cmp     r0, #SMALLEST
        blt     h_next
        mov     r4, #0                  @ the size step's first sprite: 0, 5 or 10 on
        cmp     r0, #STEP_LIMIT_A
        movgt   r4, #5
        cmp     r0, #STEP_LIMIT_B
        movgt   r4, #10
        ldr     r0, =hv
        add     r1, r0, #HV_STEP
        stmia   r1, {r4, r5, r6, r7}    @ step, x16, y16, iz
        add     r0, r12, #H_TIP         @ the radial's tip
        bl      cam_point
        bl      in_view
        bne     h_next
        bl      project
        ldr     r0, =hv
        add     r3, r0, #HV_STEP
        ldmia   r3, {r4, r7, r8}        @ step, x16, y16
        sub     r5, r5, r7              @ dx
        sub     r6, r6, r8              @ dy
        rsbs    r1, r6, #0              @ b = -dy: up the screen
        ble     rot_flat
        movs    r0, r5                  @ a = |dx|
        rsbmi   r0, r0, #0
        ldr     r2, =ROT_NEAR
        qmul    r2, r0, r2, r3, r9
        mov     r6, #1000
        qmul    r6, r1, r6, r3, r9      @ 1000 b
        cmp     r2, r6
        movlt   r0, #2                  @ within 7.5 degrees: upright
        blt     rot_done
        ldr     r2, =ROT_FAR
        qmul    r2, r0, r2, r3, r9
        cmp     r2, r6
        bge     rot_wide
        cmp     r5, #0                  @ within 22.5: 15 degrees
        movgt   r0, #3
        movle   r0, #1
        b       rot_done
rot_wide:
        cmp     r5, #0
        movgt   r0, #4
        movle   r0, #0
        b       rot_done
rot_flat:
        cmp     r5, #0
        movge   r0, #4
        movlt   r0, #0
rot_done:
        add     r4, r4, r0
        add     r4, r4, #HUMAN_FIRST    @ the sprite
        ldr     r0, =sprite_sizes
        add     r0, r0, r4, lsl #4
        ldmia   r0, {r0, r1, r2, r3}    @ ax ay w h
        add     r5, r7, #8              @ its anchor, rounded to a pixel; its top left
        rsb     r5, r0, r5, asr #4
        add     r6, r8, #8
        rsb     r6, r1, r6, asr #4
        cmp     r5, #0                  @ wholly on the screen, below the scanner
        blt     h_next
        add     r0, r5, r2
        cmp     r0, #160
        bgt     h_next
        cmp     r6, #PLAYFIELD_TOP
        blt     h_next
        add     r0, r6, r3
        cmp     r0, #256
        bgt     h_next
        ldr     r0, =hv
        add     r1, r0, #HV_N
        stmia   r1, {r4, r5, r6}        @ n, left, top
        add     r0, r12, #H_TOP         @ the test point
        bl      cam_point
        bl      in_view
        bne     h_next
        bl      project
        ldr     r0, =hv
        ldr     r1, [r0, #HV_CEND]
        ldr     r2, [r0, #HV_IZ]
        ldr     r3, [r0, #HV_HI]
        stmia   r1!, {r2, r3, r5, r6}   @ depth, index, px16, py16
        add     r4, r0, #HV_N
        ldmia   r4, {r2, r3, r4}        @ n, left, top
        stmia   r1!, {r3, r4}           @ left, top
        stmia   r1!, {r2, r12}          @ n, the human
        str     r1, [r0, #HV_CEND]
h_next:
        b       h_loop
h_done:

        ldr     r0, =hv                 @ none: done
        ldr     r6, [r0, #HV_CEND]
        ldr     r4, =cands
        cmp     r6, r4
        beq     done
        ldr     r5, =cptrs              @ their pointers, sorted far to near (by depth;
        mov     r1, r4                  @ stable, so by index among equals)
        mov     r2, r5
1:      str     r1, [r2], #4
        add     r1, r1, #32
        cmp     r1, r6
        blo     1b
        str     r2, [r0, #HV_PI]        @ (the pointers' end: phase 3 walks back from it)
        add     r6, r5, #4              @ insertion sort: i from the second
s_outer:
        cmp     r6, r2
        bhs     s_done
        ldr     r7, [r6]                @ the one to insert, its depth
        ldr     r8, [r7, #C_DEPTH]
        mov     r3, r6                  @ j
s_inner:
        cmp     r3, r5
        beq     s_put
        ldr     r0, [r3, #-4]
        ldr     r1, [r0, #C_DEPTH]
        cmp     r1, r8
        ble     s_put
        str     r0, [r3], #-4
        b       s_inner
s_put:  str     r7, [r3]
        add     r6, r6, #4
        b       s_outer
s_done:

@ ---- 2. nearest first, until MAX_DRAWN: in sight?
        ldr     r0, =hv
        mov     r1, #0
        str     r1, [r0, #HV_NDRAWN]
v_loop:
        ldr     r0, =hv
        ldr     r1, [r0, #HV_PI]
        ldr     r2, =cptrs
        cmp     r1, r2
        beq     v_done
        sub     r1, r1, #4
        str     r1, [r0, #HV_PI]
        ldr     r1, [r1]
        str     r1, [r0, #HV_CAND]
        bl      visible
        cmp     r0, #0
        beq     v_loop
        ldr     r0, =hv
        ldr     r1, [r0, #HV_NDRAWN]
        add     r2, r0, #HV_DRAWN
        ldr     r3, [r0, #HV_CAND]
        str     r3, [r2, r1, lsl #2]
        add     r1, r1, #1
        str     r1, [r0, #HV_NDRAWN]
        cmp     r1, #MAX_DRAWN
        blt     v_loop
v_done:                                 @ onto the list far to near: the drawn in reverse
        ldr     r0, =hv
        ldr     r9, [r0, #HV_LIST]
        ldr     r1, [r0, #HV_NDRAWN]
        add     r2, r0, #HV_DRAWN
a_loop:
        subs    r1, r1, #1
        blt     done
        ldr     r3, [r2, r1, lsl #2]
        ldr     r4, [r3, #C_LEFT]
        ldr     r5, [r3, #C_TOP]
        ldr     r6, [r3, #C_N]
        ldr     r0, =sprite_sizes
        add     r0, r0, r6, lsl #4
        ldr     r7, [r0, #8]            @ w
        ldr     r8, [r0, #12]           @ h
        ldr     r0, [r3, #C_DEPTH]      @ (its depth, for sorting with the moving objects)
        bl      append_sprite
        b       a_loop
done:
        ldmfd   r13!, {r9, r10, r11, pc}
        .ltorg

@ R0 -> a world point -> R5 R6 R7 = camera x y z, as humans_ref.to_camera
@ (with CTX_FAR, the planetoid gone: 0 0 0 if farther than it from the eye, a
@ coordinate). Corrupts R0-R4, R8, R9.
cam_point:
        ldmia   r0, {r5, r6, r7}
        ldr     r0, [r10, #CTX_EYE]
        sub     r5, r5, r0
        ldr     r0, [r10, #CTX_EYE + 4]
        sub     r6, r6, r0
        ldr     r0, [r10, #CTX_EYE + 8]
        sub     r7, r7, r0
        ldr     r0, [r10, #CTX_FAR]
        cmp     r0, #0
        beq     2f
        .irp    rc, r5, r6, r7
        cmp     \rc, r0
        bgt     1f
        cmn     \rc, r0
        blt     1f
        .endr
2:      add     r8, r10, #CTX_BASIS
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
1:      mov     r5, #0                  @ (too far)
        mov     r6, #0
        mov     r7, #0
        mov     pc, r14

@ R5 R6 R7 = a camera point: EQ if in view (beyond the near plane, |x| and
@ |y| below z), else NE. Corrupts R0.
in_view:
        ldr     r0, [r10, #CTX_ZNEAR]
        cmp     r7, r0
        ble     1f
        movs    r0, r5
        rsbmi   r0, r0, #0
        cmp     r0, r7
        bge     1f
        movs    r0, r6
        rsbmi   r0, r0, #0
        cmp     r0, r7
        bge     1f
        cmp     r0, r0
        mov     pc, r14
1:      movs    r0, #1
        mov     pc, r14

@ HV_CAND -> a candidate: R0 = 1 if the terrain leaves its test point in
@ sight, else 0. Corrupts R1-R9, R12.
visible:
        stmfd   r13!, {r14}
        ldr     r0, =hv
        ldr     r1, [r0, #HV_CAND]
        ldr     r12, [r1, #C_REC]
        bl      core_hides
        cmp     r0, #0
        bne     v_hidden
        ldr     r1, [r12, #H_NBLOCK]    @ the blockers
        add     r0, r12, #H_BLOCKERS
1:      subs    r1, r1, #1
        blt     v_visible
        stmfd   r13!, {r0, r1}
        add     r1, r0, #4              @ its planes' order and values at the test point
        ldr     r0, [r0]                @ the pyramid
        bl      clip_k
        mov     r2, r0
        ldmfd   r13!, {r0, r1}
        cmp     r2, #0
        bne     v_hidden
        add     r0, r0, #BLOCKER_BYTES
        b       1b
v_visible:
        mov     r0, #1
        ldmfd   r13!, {pc}
v_hidden:
        mov     r0, #0
        ldmfd   r13!, {pc}

@ R12 -> a human: R0 = 1 if the segment from the eye to its test point enters
@ the core, as humans_ref.core_hides. Corrupts R1-R9.
core_hides:
        stmfd   r13!, {r10, r12, r14}
        ldr     r0, =hv
        ldr     r9, [r0, #HV_BLOB]
        ldr     r1, [r9, #12]           @ the core planes
        add     r1, r9, r1
        ldr     r2, [r12, #H_CORE]      @ the one beneath the human
        add     r2, r2, r2, lsl #1
        add     r1, r1, r2, lsl #2
        add     r0, r10, #CTX_EYE
        ldmia   r0, {r4, r5, r6}        @ e
        dot     r7, r1, r0, r2, r3
        cmp     r7, #ONE
        movgt   r0, #0                  @ the eye outside it: no
        ldmgtfd r13!, {r10, r12, pc}
        add     r0, r12, #H_TOP
        bl      core_segment
        ldmfd   r13!, {r10, r12, pc}
        .ltorg

@ R0 -> a point (world): R0 = 1 if the segment from the eye to it enters the
@ core: its point nearest the centre within the core's inscribed sphere, or
@ beneath every core plane of its cell (objects_ref.core_hides_point).
@ Corrupts R1-R9.
core_segment:
        stmfd   r13!, {r10, r12, r14}
        add     r1, r10, #CTX_EYE
        ldmia   r1, {r4, r5, r6}        @ e
        ldmia   r0, {r7, r8, r9}
        sub     r7, r7, r4              @ d = p - e
        sub     r8, r8, r5
        sub     r9, r9, r6
        qmul    r0, r7, r7, r2, r3      @ d . d
        qmul    r1, r8, r8, r2, r3
        add     r0, r0, r1
        qmul    r1, r9, r9, r2, r3
        add     r0, r0, r1
        str     r0, [r13, #-4]!
        qmul    r1, r4, r7, r2, r3      @ -e . d
        qmul    r0, r5, r8, r2, r3
        add     r1, r1, r0
        qmul    r0, r6, r9, r2, r3
        add     r1, r1, r0
        rsb     r1, r1, #0
        ldr     r0, [r13], #4
        cmp     r1, #0                  @ t, 0.12: the point nearest the centre
        movle   r0, #0
        ble     1f
        cmp     r1, r0
        movge   r0, #4096
        bge     1f
        mov     r2, r0                  @ (-e . d) / (d . d)
        mov     r0, r1
        mov     r1, r2
        stmfd   r13!, {r4-r9}
        bl      crossing
        ldmfd   r13!, {r4-r9}
1:      qmul    r1, r7, r0, r2, r3      @ x = e + (d t >> 12)
        add     r4, r4, r1, asr #12
        qmul    r1, r8, r0, r2, r3
        add     r5, r5, r1, asr #12
        qmul    r1, r9, r0, r2, r3
        add     r6, r6, r1, asr #12
        qmul    r0, r4, r4, r2, r3      @ within the core's inscribed sphere: inside
        qmul    r1, r5, r5, r2, r3
        add     r0, r0, r1
        qmul    r1, r6, r6, r2, r3
        add     r0, r0, r1
        ldr     r1, =CORE_IN2
        cmp     r0, r1
        blt     ch_in
        ldr     r12, =hv                @ else beneath every core plane of its cell?
        ldr     r12, [r12, #HV_BLOB]
        bl      radial_cell             @ R7 = its cell's word, R8 -> its entries
        mov     r9, r7, lsr #3
        and     r9, r9, #15             @ the core candidates: beneath every one?
2:      subs    r9, r9, #1
        blt     ch_in
        ldr     r0, [r8], #4
        add     r0, r12, r0
        dot     r1, r0, r2, r3, r7
        cmp     r1, #ONE
        blt     2b
ch_out: mov     r0, #0
        ldmfd   r13!, {r10, r12, pc}
ch_in:  mov     r0, #1
        ldmfd   r13!, {r10, r12, pc}

@ R0 = a pyramid's index, R1 -> the order of its planes (3 bits each, first
@ lowest, over a stop bit) and their values at a human's test point in that
@ order (inside where positive): R0 = 1 if the segment from the eye to the
@ test point passes through the pyramid's solid, as
@ humans_ref.segment_in_pyramid (the same in any order). Corrupts R1-R9.
clip_k:
        stmfd   r13!, {r10, r12, r14}
        add     r2, r10, #CTX_EYE       @ the eye, for every plane
        ldmia   r2, {r4, r5, r6}
        ldr     r2, =hv
        ldr     r3, [r2, #HV_BLOB]
        ldr     r9, [r3, #16]           @ the pyramids, 96 bytes each: 4 walls, 4 gauges
        add     r9, r3, r9
        add     r0, r0, r0, lsl #1
        add     r9, r9, r0, lsl #5
        ldr     r10, [r1], #4           @ the order
        mov     r12, r1                 @ -> the values at the test point
        mov     r0, #0                  @ the segment's t range, 0.12: [r13] lo, [r13, #4] hi
        mov     r1, #4096
        stmfd   r13!, {r0, r1}
c_plane:
        and     r0, r10, #7             @ the next plane
        mov     r10, r10, lsr #3
        add     r1, r0, r0, lsl #1
        add     r1, r9, r1, lsl #2
        dot     r7, r1, r2, r3, r8      @ f0: its value at the eye
        cmp     r0, #4                  @ a wall: inside where w . x > 0; a gauge
        rsbhs   r7, r7, #ONE            @ plane: where ONE - m . x > 0
        ldr     r8, [r12], #4           @ f1: at the test point
        cmp     r7, #0
        bgt     c_out
        cmp     r8, #0
        ble     c_miss                  @ both outside
        sub     r1, r7, r8              @ entering: lo = max(lo, t)
        mov     r0, r7
        bl      crossing
        ldmia   r13, {r2, r3}
        cmp     r0, r2
        movgt   r2, r0
        strgt   r0, [r13]
        b       c_check
c_out:  cmp     r8, #0
        bgt     c_next                  @ both inside
        sub     r1, r7, r8              @ leaving: hi = min(hi, t)
        mov     r0, r7
        bl      crossing
        ldmia   r13, {r2, r3}
        cmp     r0, r3
        movlt   r3, r0
        strlt   r0, [r13, #4]
c_check:
        cmp     r2, r3
        bge     c_miss
c_next: cmp     r10, #1                 @ (the stop bit alone: all eight)
        bne     c_plane
        mov     r0, #1
        b       1f
c_miss: mov     r0, #0
1:      add     r13, r13, #8
        ldmfd   r13!, {r10, r12, pc}

@ R0 = f0, R1 = den (the same sign, |f0| <= |den|, den not 0) -> R0 = f0 / den
@ in 0.12, as humans_ref.crossing: both halved (arithmetically) until |den|
@ fits 15 bits, then |f0| << 12 / |den|. Corrupts R1-R3.
crossing:
        stmfd   r13!, {r14}
1:      movs    r2, r1
        rsbmi   r2, r2, #0
        cmp     r2, #0x8000
        movhs   r0, r0, asr #1
        movhs   r1, r1, asr #1
        bhs     1b
        cmp     r0, #0
        rsblt   r0, r0, #0
        mov     r1, r2
        mov     r0, r0, lsl #12
        bl      udiv16
        ldmfd   r13!, {pc}


@ ---- the moving objects: the raiders and their captives, the humans moved, the
@ bullets, the foes and the mines (objects_ref)

        .equ    OV_GAME, 0              @ the working variables (ov)
        .equ    OV_ZS, 4
        .equ    OV_K, 8
        .equ    OV_REC, 12
        .equ    OV_A, 16
        .equ    OV_P, 20                @ 3 words
        .equ    OV_X16, 32
        .equ    OV_Y16, 36
        .equ    OV_IZ, 40
        .equ    OV_STEP, 44
        .equ    OV_CEND, 48
        .equ    OV_BOXED, 52
        .equ    OV_NBOX, 56
        .equ    OV_TOPP, 60             @ 3 words: a captive's test point
        .equ    OV_LEFT, 72             @ a candidate's sprite's left and top
        .equ    OV_TOPY, 76
        .equ    OV_DIR, 80              @ -> the object's direction (1.14)
        .equ    OV_HI, 84               @ the human, in the humans' loop
        .equ    OV_SEEN, 88             @ the next candidate's G_SEEN index + 1 (0: none)
        .equ    OV_BOXES, 92            @ the boxed pyramids' indices
        .equ    OC_BYTES, 40            @ a candidate: depth, left, top, n, point (3), x16, y16,
                                        @ its G_SEEN index + 1 (0: none)
        .equ    R_STATE, 0
        .equ    R_D, 4
        .equ    R_ALT, 16
        .equ    R_CARRY, 24
        .equ    R_PHASE, 28
        .equ    FL_U, 0
        .equ    FL_ALT, 24

@ object_sprites: R10 = the context (after render_frame), R11 = the squares,
@ R9 -> the sprite list (humans' already on it, with their depths), R12 -> the
@ radial index, R8 -> the game's block, R7 -> the flight block. Appends the
@ raiders and captives, the humans moved, the bullets, the foes and the mines in
@ sight (the list at most OBJECT_ROOM), then sorts the list far to near
@ (stably): as objects_ref.frame_sprites, but for the ship; and the game's
@ G_SEEN: the raiders and foes drawn. Corrupts R0-R8, R12.
object_sprites:
        stmfd   r13!, {r9, r10, r11, r14}
        ldr     r0, =brk                @ (no raiders drawn yet: bracket_lines')
        mov     r1, #0
        str     r1, [r0]
        add     r0, r8, #G_SEEN         @ (nor seen)
        mov     r2, #NSEEN
1:      str     r1, [r0], #4
        subs    r2, r2, #1
        bne     1b
        ldr     r0, =hv
        str     r12, [r0, #HV_BLOB]
        str     r9, [r0, #HV_LIST]
        ldr     r0, =ov
        str     r8, [r0, #OV_GAME]
        str     r1, [r0, #OV_SEEN]
        ldr     r1, =ocands
        str     r1, [r0, #OV_CEND]
        mvn     r1, #0
        str     r1, [r0, #OV_BOXED]
        ldr     r4, [r7, #FL_ALT]       @ the ship's depth, as sprite.s places it
        mov     r4, r4, asr #4
        add     r9, r0, #OV_P
        .irp    c, 0, 4, 8
        ldr     r1, [r7, #FL_U + \c]
        mov     r1, r1, asr #14
        qmul    r1, r1, r4, r2, r3
        mov     r1, r1, asr #14
        str     r1, [r9, #\c]
        .endr
        mov     r0, r9
        bl      cam_point
        ldr     r0, =ov
        str     r7, [r0, #OV_ZS]
        mov     r1, #0
        str     r1, [r0, #OV_K]
o_loop: ldr     r0, =ov                 @ each raider
        ldr     r1, [r0, #OV_K]
        cmp     r1, #MAX_RAIDERS
        bhs     o_humans
        ldr     r2, [r0, #OV_GAME]
        add     r2, r2, #G_RAIDERS
        mov     r3, #RAIDER_BYTES
        qmul    r3, r3, r1, r4, r5
        add     r12, r2, r3
        str     r12, [r0, #OV_REC]
        add     r1, r1, #1
        str     r1, [r0, #OV_K]
        ldr     r1, [r12, #R_STATE]
        cmp     r1, #0
        beq     o_loop
        add     r1, r12, #R_D
        str     r1, [r0, #OV_DIR]
        ldr     r1, [r12, #R_PHASE]     @ the raider: a = (alt + bob) >> 4
        ldr     r2, =g_bob
        ldr     r1, [r2, r1, lsl #2]
        ldr     r2, [r12, #R_ALT]
        add     r1, r1, r2
        mov     r1, r1, asr #4
        bl      object_at               @ on the screen? -> R5 R6 R7
        bne     o_captive
        ldr     r0, =ov                 @ its size step, relative to the ship's
        ldr     r0, [r0, #OV_ZS]
        qmul    r0, r0, r7, r1, r2
        mov     r0, r0, asr #15
        ldr     r1, =sprite_sizes
        ldr     r2, [r1, #2 * 16 + 8]   @ the ship's width
        mov     r2, r2, lsl #4
        qmul    r0, r0, r2, r3, r4
        mov     r0, r0, asr #6          @ the target width, 16ths of a pixel
        ldr     r1, =sprite_sizes + (RAIDER_FIRST + 2) * 16 + 8
        ldr     r2, [r1]                @ the smallest step's width
        cmp     r0, r2, lsl #3          @ under half of it: none
        blt     o_captive
        mov     r3, #0                  @ the nearest step (the first of equals)
        subs    r4, r0, r2, lsl #4
        rsbmi   r4, r4, #0
        mov     r5, #1
1:      add     r1, r1, #5 * 16
        ldr     r2, [r1]
        subs    r2, r0, r2, lsl #4
        rsbmi   r2, r2, #0
        cmp     r2, r4
        movlt   r4, r2
        movlt   r3, r5
        add     r5, r5, #1
        cmp     r5, #RAIDER_STEPS
        blo     1b
        add     r3, r3, r3, lsl #2
        add     r3, r3, #RAIDER_FIRST
        ldr     r0, =ov
        str     r3, [r0, #OV_STEP]
        bl      object_sprite           @ rotated, placed: a candidate
        bne     o_captive
        ldr     r0, =ov                 @ its point: the raider's; its slot
        ldr     r1, [r0, #OV_K]
        str     r1, [r0, #OV_SEEN]
        add     r0, r0, #OV_P
        bl      add_candidate
o_captive:
        ldr     r0, =ov
        ldr     r12, [r0, #OV_REC]
        ldr     r1, [r12, #R_CARRY]
        cmp     r1, #0
        blt     o_loop
        ldr     r1, [r12, #R_ALT]       @ the captive: a = (alt - HOVER) >> 4
        ldr     r2, =HOVER
        sub     r1, r1, r2
        mov     r1, r1, asr #4
        bl      human_object
        b       o_loop

o_humans:                               @ then the humans falling, or standing where they
        ldr     r0, =ov                 @ did not start
        mov     r1, #0
        str     r1, [r0, #OV_HI]
1:      ldr     r0, =ov
        ldr     r1, [r0, #OV_HI]
        cmp     r1, #HUMANS
        bhs     o_shots
        add     r2, r1, #1
        str     r2, [r0, #OV_HI]
        ldr     r2, [r0, #OV_GAME]
        add     r3, r2, #G_HUMANS
        ldr     r3, [r3, r1, lsl #2]
        cmp     r3, #FALLING            @ (falling, moved, held by the beam, cargo)
        blo     1b
        add     r3, r2, #G_HD
        add     r3, r3, r1, lsl #3
        add     r3, r3, r1, lsl #2
        str     r3, [r0, #OV_DIR]
        add     r3, r2, #G_HR
        ldr     r1, [r3, r1, lsl #2]
        mov     r1, r1, asr #4
        bl      human_object
        b       1b

@ OV_DIR -> a direction, R1 = a height (world): a human there (its feet), a
@ candidate if drawn (objects_ref.human_candidate). Corrupts R0-R9, R12.
human_object:
        stmfd   r13!, {r14}
        bl      object_at
        ldmnefd r13!, {pc}
        ldr     r0, =SIZE_K             @ sized as a human
        qmul    r0, r0, r7, r1, r2
        mov     r0, r0, asr #18
        cmp     r0, #SMALLEST
        ldmltfd r13!, {pc}
        mov     r3, #HUMAN_FIRST
        cmp     r0, #STEP_LIMIT_A
        addgt   r3, r3, #5
        cmp     r0, #STEP_LIMIT_B
        addgt   r3, r3, #5
        ldr     r0, =ov
        str     r3, [r0, #OV_STEP]
        bl      object_sprite
        ldmnefd r13!, {pc}
        ldr     r0, =ov                 @ its test point, TEST_UP above its feet
        ldr     r1, [r0, #OV_A]
        add     r1, r1, #TEST_UP
        ldr     r0, [r0, #OV_DIR]
        ldr     r2, =ov + OV_TOPP
        bl      along
        ldr     r0, =ov + OV_TOPP
        bl      cam_point
        bl      in_view
        ldmnefd r13!, {pc}
        bl      project
        ldr     r0, =ov
        str     r5, [r0, #OV_X16]
        str     r6, [r0, #OV_Y16]
        add     r0, r0, #OV_TOPP
        bl      add_candidate
        ldmfd   r13!, {pc}

o_shots:                                @ then the bullets: each its sprite, its top left
        ldr     r0, =ov                 @ at its point (unscaled)
        mov     r1, #0
        str     r1, [r0, #OV_HI]
1:      ldr     r0, =ov
        ldr     r1, [r0, #OV_HI]
        cmp     r1, #MAX_SHOTS
        bhs     o_foes
        add     r2, r1, #1
        str     r2, [r0, #OV_HI]
        ldr     r2, [r0, #OV_GAME]
        add     r2, r2, #G_SHOTS
        mov     r3, #SHOT_BYTES
        qmul    r3, r3, r1, r4, r5
        add     r2, r2, r3
        ldr     r3, [r2, #24]           @ in flight?
        cmp     r3, #0
        beq     1b
        ldmia   r2, {r3, r4, r5}        @ its point, world units
        mov     r3, r3, asr #4
        mov     r4, r4, asr #4
        mov     r5, r5, asr #4
        add     r2, r0, #OV_P
        stmia   r2, {r3, r4, r5}
        bl      point_at                @ on the screen?
        bne     1b
        ldr     r0, =ov
        mov     r1, #BULLET_SPRITE
        str     r1, [r0, #OV_STEP]
        bl      object_place            @ wholly, below the scanner?
        bne     1b
        ldr     r0, =ov + OV_P
        bl      add_candidate
        b       1b

o_foes:                                 @ then the foes: each its kind's sprite, upright
        ldr     r0, =ov                 @ (the bomber leaning), centred, its step by its depth
        mov     r1, #0
        str     r1, [r0, #OV_HI]
1:      ldr     r0, =ov
        ldr     r1, [r0, #OV_HI]
        cmp     r1, #MAX_FOES
        bhs     o_mines
        add     r2, r1, #1
        str     r2, [r0, #OV_HI]
        ldr     r2, [r0, #OV_GAME]
        add     r2, r2, #G_FOES
        mov     r3, #FOE_BYTES
        qmul    r3, r3, r1, r4, r5
        add     r12, r2, r3
        ldr     r3, [r12]               @ its kind (0: none)
        cmp     r3, #0
        beq     1b
        cmp     r3, #1                  @ its first step's sprite: the bomber's (kind 1)
        moveq   r3, #BOMBER_FIRST
        subne   r3, r3, #2              @ or the others' (kinds 2-4)
        addne   r3, r3, r3, lsl #1
        addne   r3, r3, #FOE_FIRST
        str     r3, [r0, #OV_STEP]
        add     r1, r12, #F_D           @ its point: along d, alt >> 4
        str     r1, [r0, #OV_DIR]
        ldr     r1, [r12, #F_ALT]
        mov     r1, r1, asr #4
        bl      object_at               @ on the screen? -> R7 = iz
        bne     1b
        ldr     r0, =ov                 @ the raider's width there (16ths), as raider_step's
        ldr     r0, [r0, #OV_ZS]
        qmul    r0, r0, r7, r1, r2
        mov     r0, r0, asr #15
        ldr     r1, =sprite_sizes
        ldr     r2, [r1, #2 * 16 + 8]   @ the ship's width
        mov     r2, r2, lsl #4
        qmul    r0, r0, r2, r3, r4
        mov     r0, r0, asr #6
        cmp     r0, #FOE_SMALLEST       @ (objects_ref.foe_step)
        blt     1b
        mov     r3, #0                  @ its size step
        cmp     r0, #FOE_HALF
        addge   r3, r3, #1
        cmp     r0, #FOE_ONE
        addge   r3, r3, #1
        ldr     r1, =ov
        ldr     r2, [r1, #OV_STEP]
        cmp     r2, #BOMBER_FIRST
        bne     2f
        subs    r3, r3, #1              @ the bomber: half size upright, else leaning as a
        blt     4f                      @ raider (1 + (step - 1) * 5 + its rotation)
        add     r3, r3, r3, lsl #2
        add     r2, r2, #1
        add     r2, r2, r3
        str     r2, [r1, #OV_STEP]
        bl      object_sprite           @ rotated, placed
        b       3f
2:      add     r2, r2, r3
4:      str     r2, [r1, #OV_STEP]
        bl      object_place            @ wholly, below the scanner?
3:      bne     1b
        ldr     r0, =ov                 @ (its G_SEEN index + 1)
        ldr     r1, [r0, #OV_HI]
        add     r1, r1, #MAX_RAIDERS
        str     r1, [r0, #OV_SEEN]
        ldr     r0, =ov + OV_P
        bl      add_candidate
        b       1b

o_mines:                                @ then the mines, drawn as bullets
        ldr     r0, =ov
        mov     r1, #0
        str     r1, [r0, #OV_HI]
1:      ldr     r0, =ov
        ldr     r1, [r0, #OV_HI]
        cmp     r1, #MAX_MINES
        bhs     o_test
        add     r2, r1, #1
        str     r2, [r0, #OV_HI]
        ldr     r2, [r0, #OV_GAME]
        add     r2, r2, #G_MINES
        add     r2, r2, r1, lsl #4      @ (MINE_BYTES: 16)
        ldr     r3, [r2, #12]           @ hanging?
        cmp     r3, #0
        beq     1b
        ldmia   r2, {r3, r4, r5}        @ its point, world units
        add     r2, r0, #OV_P
        stmia   r2, {r3, r4, r5}
        bl      point_at                @ on the screen?
        bne     1b
        ldr     r0, =ov
        mov     r1, #BULLET_SPRITE
        str     r1, [r0, #OV_STEP]
        bl      object_place            @ wholly, below the scanner?
        bne     1b
        ldr     r0, =ov + OV_P
        bl      add_candidate
        b       1b
        .ltorg

o_test: ldr     r0, =ov                 @ the candidates in sight onto the list
        ldr     r12, =ocands
1:      ldr     r1, [r0, #OV_CEND]
        cmp     r12, r1
        bhs     o_sort
        ldr     r1, =hv                 @ (the list full: no more)
        ldr     r1, [r1, #HV_LIST]
        ldr     r1, [r1]
        cmp     r1, #OBJECT_ROOM
        bhs     o_sort
        stmfd   r13!, {r12}
        add     r0, r12, #16            @ its point, x16, y16
        ldr     r1, [r12, #28]
        ldr     r2, [r12, #32]
        bl      visible_point
        ldmfd   r13!, {r12}
        cmp     r0, #0
        beq     2f
        ldr     r0, [r12, #36]          @ a raider or foe: seen
        subs    r0, r0, #1
        ldrge   r1, =ov
        ldrge   r1, [r1, #OV_GAME]
        addge   r1, r1, #G_SEEN
        movge   r2, #1
        strge   r2, [r1, r0, lsl #2]
        ldmia   r12, {r0, r4, r5, r6}   @ depth, left, top, n
        ldr     r1, =sprite_sizes
        add     r1, r1, r6, lsl #4
        ldr     r7, [r1, #8]
        ldr     r8, [r1, #12]
        ldr     r9, =hv
        ldr     r9, [r9, #HV_LIST]
        stmfd   r13!, {r7, r8, r12}
        bl      append_sprite
        ldmfd   r13!, {r7, r8, r12}
        ldr     r6, [r12, #12]          @ a raider or a bomber (issue #8)? onto bracket_lines'
        sub     r0, r6, #RAIDER_FIRST   @ list: left, top, width, height, its point
        cmp     r0, #RAIDER_STEPS * 5
        blo     3f
        sub     r0, r6, #BOMBER_FIRST
        cmp     r0, #1 + 5 * (FOE_STEPS - 1)
        bhs     2f
3:
        ldr     r0, =brk
        ldr     r1, [r0]
        add     r2, r1, #1
        str     r2, [r0]
        add     r0, r0, #4              @ (7 words each: 32 k - 4 k)
        add     r0, r0, r1, lsl #5
        sub     r0, r0, r1, lsl #2
        ldr     r1, [r12, #4]
        ldr     r2, [r12, #8]
        stmia   r0!, {r1, r2, r7, r8}
        add     r1, r12, #16
        ldmia   r1, {r2, r3, r4}
        stmia   r0, {r2, r3, r4}
2:      add     r12, r12, #OC_BYTES
        ldr     r0, =ov
        b       1b
o_sort: ldr     r9, =hv
        ldr     r9, [r9, #HV_LIST]
        bl      sort_sprites
        ldmfd   r13!, {r9, r10, r11, pc}
        .ltorg

@ OV_REC -> a raider, R1 = a height (world): its point there (OV_P, OV_A),
@ projected if on the screen: EQ and R5 R6 R7 = X16 Y16 iz (also OV_X16 OV_Y16
@ OV_IZ), else NE. Corrupts R0-R9, R12.
object_at:
        stmfd   r13!, {r14}
        ldr     r0, =ov
        str     r1, [r0, #OV_A]
        ldr     r0, [r0, #OV_DIR]
        ldr     r2, =ov + OV_P
        bl      along
        b       1f
@ OV_P = a point (world): as object_at.
point_at:
        stmfd   r13!, {r14}
1:      ldr     r0, =ov + OV_P
        bl      cam_point
        ldr     r0, [r10, #CTX_ZNEAR]   @ on the screen (humans_ref.on_screen)
        cmp     r7, r0
        ble     9f
        movs    r0, r5
        rsbmi   r0, r0, #0
        add     r1, r7, r7, lsl #2
        cmp     r1, r0, lsl #3
        ble     9f
        movs    r0, r6
        rsbmi   r0, r0, #0
        cmp     r7, r0, lsl #1
        ble     9f
        bl      project
        cmp     r5, #0                  @ and not clamped
        ble     9f
        ldr     r0, =2559
        cmp     r5, r0
        bge     9f
        cmp     r6, #0
        ble     9f
        ldr     r0, =4095
        cmp     r6, r0
        bge     9f
        ldr     r0, =ov
        str     r5, [r0, #OV_X16]
        str     r6, [r0, #OV_Y16]
        str     r7, [r0, #OV_IZ]
        cmp     r0, r0
        ldmfd   r13!, {pc}
9:      movs    r0, #1
        ldmfd   r13!, {pc}

@ OV_STEP = a sprite's first rotation (its kind and size step), OV_REC, OV_A,
@ OV_X16 OV_Y16: its rotation from its radial's tip, then placed wholly on the
@ screen below the scanner: EQ, OV_STEP = the sprite, OV_LEFT OV_TOPY its
@ left and top; else NE. Corrupts R0-R9, R12.
object_sprite:
        stmfd   r13!, {r14}
        ldr     r0, =ov
        ldr     r1, [r0, #OV_A]
        add     r1, r1, #TIP_UP
        ldr     r0, [r0, #OV_DIR]
        ldr     r2, =otip
        bl      along
        ldr     r0, =otip
        bl      cam_point
        bl      in_view
        bne     9f
        bl      project
        ldr     r0, =ov
        ldr     r1, [r0, #OV_X16]
        sub     r5, r5, r1              @ dx
        ldr     r1, [r0, #OV_Y16]
        sub     r6, r6, r1              @ dy
        bl      rot_of
        ldr     r1, =ov
        ldr     r2, [r1, #OV_STEP]
        add     r2, r2, r0
        str     r2, [r1, #OV_STEP]
        b       1f
@ OV_STEP = a sprite, OV_X16 OV_Y16 its anchor's place: as object_sprite, unrotated.
object_place:
        stmfd   r13!, {r14}
        ldr     r1, =ov
        ldr     r2, [r1, #OV_STEP]
1:      ldr     r0, =sprite_sizes
        add     r0, r0, r2, lsl #4
        ldmia   r0, {r0, r1, r2, r3}    @ ax ay w h
        ldr     r4, =ov
        ldr     r5, [r4, #OV_X16]
        add     r5, r5, #8
        rsb     r5, r0, r5, asr #4
        ldr     r6, [r4, #OV_Y16]
        add     r6, r6, #8
        rsb     r6, r1, r6, asr #4
        cmp     r5, #0
        blt     9f
        add     r0, r5, r2
        cmp     r0, #160
        bgt     9f
        cmp     r6, #PLAYFIELD_TOP
        blt     9f
        add     r0, r6, r3
        cmp     r0, #256
        bgt     9f
        str     r5, [r4, #OV_LEFT]
        str     r6, [r4, #OV_TOPY]
        cmp     r0, r0
        ldmfd   r13!, {pc}
9:      movs    r0, #1
        ldmfd   r13!, {pc}

@ R0 -> its point; OV_LEFT OV_TOPY, OV_IZ, OV_IZ, OV_STEP (the sprite), and for a
@ captive OV_X16 OV_Y16 of its point: a candidate (ocands). Corrupts R0-R4.
add_candidate:
        ldr     r1, =ov
        ldr     r2, [r1, #OV_CEND]
        ldr     r3, [r1, #OV_IZ]
        str     r3, [r2], #4            @ depth
        ldr     r3, [r1, #OV_LEFT]
        ldr     r4, [r1, #OV_TOPY]
        stmia   r2!, {r3, r4}           @ left, top
        ldr     r3, [r1, #OV_STEP]
        str     r3, [r2], #4            @ the sprite
        ldmia   r0, {r3, r4}
        stmia   r2!, {r3, r4}
        ldr     r3, [r0, #8]
        str     r3, [r2], #4            @ the point
        ldr     r3, [r1, #OV_X16]
        str     r3, [r2], #4
        ldr     r3, [r1, #OV_Y16]
        str     r3, [r2], #4
        ldr     r3, [r1, #OV_SEEN]      @ its raider slot + 1, once
        str     r3, [r2], #4
        mov     r3, #0
        str     r3, [r1, #OV_SEEN]
        str     r2, [r1, #OV_CEND]
        mov     pc, r14

@ R0 -> a direction (1.14), R1 = a height (world), R2 -> out: the point there,
@ as humans_ref.along. Corrupts R3-R6.
along:
        mov     r6, #3
1:      ldr     r3, [r0], #4
        qmul    r3, r3, r1, r4, r5
        mov     r3, r3, asr #14
        str     r3, [r2], #4
        subs    r6, r6, #1
        bne     1b
        mov     pc, r14

@ R5 = dx, R6 = dy (a radial's tip less its foot, on the screen, 16ths) ->
@ R0 = the rotation, as humans_ref.rotation. Corrupts R1-R3, R6, R9.
rot_of:
        rsbs    r1, r6, #0              @ b = -dy: up the screen
        ble     3f
        movs    r0, r5                  @ a = |dx|
        rsbmi   r0, r0, #0
        ldr     r2, =ROT_NEAR
        qmul    r2, r0, r2, r3, r9
        mov     r6, #1000
        qmul    r6, r1, r6, r3, r9      @ 1000 b
        cmp     r2, r6
        movlt   r0, #2
        movlt   pc, r14
        ldr     r2, =ROT_FAR
        qmul    r2, r0, r2, r3, r9
        cmp     r2, r6
        bge     2f
        cmp     r5, #0
        movgt   r0, #3
        movle   r0, #1
        mov     pc, r14
2:      cmp     r5, #0
        movgt   r0, #4
        movle   r0, #0
        mov     pc, r14
3:      cmp     r5, #0
        movge   r0, #4
        movlt   r0, #0
        mov     pc, r14

@ R0 = depth, R4-R8 = a sprite (left, top, number, width, height), R9 -> the
@ sprite list: appended, its depth alongside. Corrupts R0, R12.
append_sprite:
        stmfd   r13!, {r1}
        ldr     r1, [r9]
        ldr     r12, =sprite_depths
        str     r0, [r12, r1, lsl #2]
        add     r0, r1, #1
        str     r0, [r9]
        add     r1, r1, r1, lsl #2
        add     r1, r9, r1, lsl #2
        add     r1, r1, #4
        stmia   r1, {r4, r5, r6, r7, r8}
        ldmfd   r13!, {r1}
        mov     pc, r14

@ R9 -> the sprite list: sorted by depth (ascending iz: far first), stably.
@ Corrupts R0-R8, R12.
sort_sprites:
        stmfd   r13!, {r10, r11, r14}
        ldr     r12, [r9]               @ n
        ldr     r2, =sprite_depths
        mov     r3, #1                  @ i
1:      cmp     r3, r12
        ldmgefd r13!, {r10, r11, pc}
        ldr     r0, [r2, r3, lsl #2]    @ its depth
        add     r10, r3, r3, lsl #2
        add     r10, r9, r10, lsl #2
        add     r10, r10, #4
        ldmia   r10, {r4-r8}            @ and its sprite, aside
        ldr     r11, =stmp
        stmia   r11, {r4-r8}
        mov     r1, r3                  @ j
2:      cmp     r1, #0
        beq     3f
        sub     r11, r1, #1
        ldr     r11, [r2, r11, lsl #2]
        cmp     r11, r0
        ble     3f
        str     r11, [r2, r1, lsl #2]   @ depth[j] = depth[j - 1], and the sprite
        add     r10, r1, r1, lsl #2
        add     r10, r9, r10, lsl #2
        add     r10, r10, #4
        sub     r11, r10, #20
        ldmia   r11, {r4-r8}
        stmia   r10, {r4-r8}
        sub     r1, r1, #1
        b       2b
3:      str     r0, [r2, r1, lsl #2]
        add     r10, r1, r1, lsl #2
        add     r10, r9, r10, lsl #2
        add     r10, r10, #4
        ldr     r11, =stmp
        ldmia   r11, {r4-r8}
        stmia   r10, {r4-r8}
        add     r3, r3, #1
        b       1b
        .ltorg

@ R0 -> a point (world), R1 R2 = its x16 y16: R0 = 1 if the terrain leaves
@ it in sight, as objects_ref.visible_point. Corrupts R1-R9, R12.
visible_point:
        ldr     r3, [r10, #CTX_FAR]     @ (the planetoid gone: nothing hides anything)
        cmp     r3, #0
        movne   r0, #1
        movne   pc, r14
        stmfd   r13!, {r14}
        ldr     r3, =opt
        stmia   r3, {r1, r2}
        ldmia   r0, {r1, r2, r3}
        ldr     r0, =opt + 8
        stmia   r0, {r1, r2, r3}
        bl      core_segment
        cmp     r0, #0
        bne     8f
        ldr     r0, =ov                 @ the boxes, made once a frame when needed
        ldr     r1, [r0, #OV_BOXED]
        ldr     r2, [r10, #CTX_FRAME]
        cmp     r1, r2
        blne    make_boxes
        mov     r1, #0
1:      ldr     r0, =ov
        ldr     r2, [r0, #OV_NBOX]
        cmp     r1, r2
        bge     9f
        add     r2, r0, #OV_BOXES
        ldr     r0, [r2, r1, lsl #2]    @ a pyramid
        add     r1, r1, #1
        stmfd   r13!, {r1}
        ldr     r2, =boxes
        add     r2, r2, r0, lsl #4
        ldmib   r2, {r3, r4, r5}        @ x16 least, most, y16 least
        ldr     r6, =opt
        ldmia   r6, {r6, r7}            @ the point's x16 y16
        cmp     r6, r3
        blt     2f
        cmp     r6, r4
        bgt     2f
        cmp     r5, r7
        bge     2f
        bl      clip_point
        cmp     r0, #0
        addne   r13, r13, #4
        bne     8f
2:      ldmfd   r13!, {r1}
        b       1b
8:      mov     r0, #0
        ldmfd   r13!, {pc}
9:      mov     r0, #1
        ldmfd   r13!, {pc}
        .ltorg

@ R0 = a pyramid, opt + 8 -> a point: does the segment from the eye to it pass
@ through the pyramid? (its 8 planes' values at the point, then clip_k).
@ Corrupts R1-R9.
clip_point:
        stmfd   r13!, {r0, r14}
        ldr     r1, =hv
        ldr     r2, [r1, #HV_BLOB]
        ldr     r3, [r2, #16]
        add     r2, r2, r3
        add     r0, r0, r0, lsl #1
        add     r9, r2, r0, lsl #5      @ its planes
        ldr     r0, =opt + 8
        ldmia   r0, {r4, r5, r6}
        ldr     r8, =ptmp
        ldr     r0, =NATURAL_ORDER
        str     r0, [r8], #4
        mov     r7, #0
1:      dot     r0, r9, r1, r2, r3
        cmp     r7, #4
        rsbhs   r0, r0, #ONE
        str     r0, [r8], #4
        add     r9, r9, #12
        add     r7, r7, #1
        cmp     r7, #8
        blo     1b
        ldmfd   r13!, {r0}
        ldr     r1, =ptmp
        bl      clip_k
        ldmfd   r13!, {pc}
        .ltorg

@ The pyramids' screen boxes (stamp, x16 least, most, y16 least) from the
@ frame's ordered groups: each pyramid's entries on screen with a front face in
@ it; and the list of the pyramids boxed (OV_BOXES). Made once a frame, when
@ first needed. Corrupts R0-R9.
make_boxes:
        stmfd   r13!, {r10, r11, r12, r14}
        ldr     r0, =ov
        ldr     r9, [r10, #CTX_FRAME]
        str     r9, [r0, #OV_BOXED]
        mov     r1, #0
        str     r1, [r0, #OV_NBOX]
        ldr     r0, [r10, #CTX_ORDER]
        ldr     r8, [r0], #4            @ the order's end
b_group:
        cmp     r0, r8
        bhs     b_done
        ldr     r4, [r0], #4            @ a group
        ldr     r1, [r4, #8]            @ a pyramid?
        cmp     r1, #NPYR
        bhs     b_group
        ldr     r12, =boxes
        add     r12, r12, r1, lsl #4
        ldr     r5, [r4, #20]           @ its entries
        ldr     r6, [r4, #24]
        mvn     r4, #0x80000000         @ its box, in R4 R10 R11 (least, most, top):
        mvn     r10, #0                 @ none yet (x16 is never negative)
        mov     r11, r4
b_entry:
        subs    r6, r6, #1
        blt     b_end
        ldmia   r5!, {r1, r2, r3, r7, r14} @ record|drawable, frontA, faceA, frontB, faceB
        bic     r1, r1, #1
        ldr     r3, [r1]                @ on screen
        cmp     r3, r9
        bne     b_entry
        ldr     r3, [r2]                @ with a front face in the group
        cmp     r3, r9
        ldrne   r3, [r7]
        cmpne   r3, r9
        bne     b_entry
        ldr     r2, [r1, #4]            @ xa ya, xb yb
        ldr     r3, [r1, #8]
        ldr     r7, [r1, #16]
        ldr     r14, [r1, #20]
        cmp     r2, r4
        movlt   r4, r2
        cmp     r7, r4
        movlt   r4, r7
        cmp     r2, r10
        movgt   r10, r2
        cmp     r7, r10
        movgt   r10, r7
        cmp     r3, r11
        movlt   r11, r3
        cmp     r14, r11
        movlt   r11, r14
        b       b_entry
b_end:  cmp     r10, #0
        blt     b_group                 @ nothing on screen with a front face
        mov     r1, r9                  @ stamp, least, most, top (STM stores in
        mov     r2, r4                  @ register order)
        mov     r3, r10
        mov     r7, r11
        stmia   r12, {r1, r2, r3, r7}
        ldr     r1, =ov                 @ and the pyramid onto the list
        ldr     r2, [r1, #OV_NBOX]
        add     r3, r1, #OV_BOXES
        ldr     r7, =boxes
        sub     r7, r12, r7
        mov     r7, r7, lsr #4
        str     r7, [r3, r2, lsl #2]
        add     r2, r2, #1
        str     r2, [r1, #OV_NBOX]
        b       b_group
b_done:
        ldmfd   r13!, {r10, r11, r12, pc}


@ effect_lines: R10 = the context, R11 = the squares, R8 -> the game's block,
@ R7 -> the flight block, after object_sprites (its boxes): the ground cross
@ (cyan, while the ship flies) and the particles (by colour), each colour
@ group after a colour marker, onto the frame's lines; then their count. As
@ objects_ref.cross_lines and particle_lines. Corrupts R0-R9, R12.
        .equ    FL_GROUND, 56
        .equ    P_LIFE, 24
        .equ    P_COLOUR, 28
effect_lines:
        stmfd   r13!, {r14}
        ldr     r0, =ev
        str     r8, [r0, #0]
        str     r7, [r0, #4]
        ldr     r1, [r8, #G_GONE]       @ the cross: the planetoid there,
        cmp     r1, #0
        bne     x_none
        ldr     r1, [r8, #G_DEAD]       @ the ship flying?
        cmp     r1, #0
        bne     x_none
        ldr     r1, [r8, #G_LIVES]
        cmp     r1, #0
        beq     x_none
        ldr     r2, =ov                 @ beneath it: u, the ground
        add     r2, r2, #OV_P
        .irp    c, 0, 4, 8
        ldr     r1, [r7, #FL_U + \c]
        mov     r1, r1, asr #14
        str     r1, [r2, #\c]
        .endr
        ldr     r1, =ov + OV_P          @ (the direction, then where it points)
        ldr     r0, =ov
        str     r1, [r0, #OV_DIR]
        ldr     r0, =exu
        ldmia   r1, {r2, r3, r4}
        stmia   r0, {r2, r3, r4}
        ldr     r1, =exu
        ldr     r0, =ov
        str     r1, [r0, #OV_DIR]
        ldr     r1, [r7, #FL_GROUND]
        bl      object_at               @ its foot on the screen
        bne     x_none
        ldr     r0, =ev
        str     r5, [r0, #8]            @ x16 y16
        str     r6, [r0, #12]
        ldr     r0, =ev
        ldr     r7, [r0, #4]
        ldr     r1, [r7, #FL_GROUND]    @ a point just above it in sight?
        add     r1, r1, #CROSS_UP
        ldr     r0, =exu
        ldr     r2, =ov + OV_TOPP
        bl      along
        ldr     r0, =ov + OV_TOPP
        bl      cam_point
        bl      in_view
        bne     x_none
        bl      project
        mov     r1, r5
        mov     r2, r6
        ldr     r0, =ov + OV_TOPP
        bl      visible_point
        cmp     r0, #0
        beq     x_none
        ldr     r0, =ev
        ldr     r4, [r0, #8]            @ the pixel: x 1-158, y 66-253
        add     r4, r4, #8
        mov     r4, r4, asr #4
        ldr     r5, [r0, #12]
        add     r5, r5, #8
        mov     r5, r5, asr #4
        cmp     r4, #1
        blt     x_none
        cmp     r4, #158
        bgt     x_none
        cmp     r5, #PLAYFIELD_TOP + 2
        blt     x_none
        cmp     r5, #253
        bgt     x_none
        mov     r0, #CYAN
        bl      emit_marker
        sub     r0, r4, #1              @ (x - 1, y, x + 1, y)
        orr     r0, r0, r5, lsl #8
        add     r1, r4, #1
        orr     r0, r0, r1, lsl #16
        orr     r0, r0, r5, lsl #24
        bl      emit_line
        sub     r1, r5, #2              @ (x, y - 2, x, y + 2)
        orr     r0, r4, r1, lsl #8
        orr     r0, r0, r4, lsl #16
        add     r1, r5, #2
        orr     r0, r0, r1, lsl #24
        bl      emit_line
x_none: ldr     r0, =ev                 @ the laser's beams in flight, in the flash colour
        mov     r1, #0
        str     r1, [r0, #20]           @ the group's marker not yet out
        str     r1, [r0, #24]           @ the beam
b_loop: ldr     r0, =ev
        ldr     r1, [r0, #24]
        cmp     r1, #MAX_BEAMS
        bhs     l_none
        add     r2, r1, #1
        str     r2, [r0, #24]
        ldr     r8, [r0, #0]
        add     r9, r8, #G_BEAMS        @ (BEAM_BYTES 40 a beam)
        add     r9, r9, r1, lsl #5
        add     r9, r9, r1, lsl #3
        str     r9, [r0, #28]
        ldr     r2, [r9, #36]           @ live, its head beyond its tail?
        cmp     r2, #0
        beq     b_loop
        ldr     r3, [r9, #28]
        ldr     r4, [r9, #32]
        cmp     r3, r4
        ble     b_loop
        ldr     r0, =etq                @ its head's point
        bl      beam_at
        ldr     r0, =ev
        ldr     r9, [r0, #28]
        ldr     r3, [r9, #32]           @ its tail's
        ldr     r0, =etp
        bl      beam_at
        ldr     r0, =etp
        ldr     r1, =etq
        bl      world_line
        bne     b_loop
        ldr     r1, =ev
        str     r0, [r1, #32]           @ (the line)
        ldr     r0, =ev                 @ where it was fired, on the screen
        ldr     r0, [r0, #28]
        bl      cam_point
        ldr     r0, [r10, #CTX_ZNEAR]
        cmp     r7, r0
        ldr     r0, =ev
        ldr     r0, [r0, #32]
        bgt     2f
        bl      beam_line               @ (behind the camera: solid)
        b       b_loop
2:      bl      project
        mov     r1, r5, asr #4
        mov     r2, r6, asr #4
        ldr     r0, =ev
        ldr     r0, [r0, #32]
        bl      stipple
        b       b_loop
l_none: ldr     r0, =ev                 @ the tractor beam: the ship to each human it holds
        ldr     r7, [r0, #4]
        ldr     r4, [r7, #FL_ALT]       @ the ship's point (etp)
        mov     r4, r4, asr #4
        ldr     r9, =etp
        .irp    c, 0, 4, 8
        ldr     r1, [r7, #FL_U + \c]
        mov     r1, r1, asr #14
        qmul    r1, r1, r4, r2, r3
        mov     r1, r1, asr #14
        str     r1, [r9, #\c]
        .endr
        mov     r1, #0
        str     r1, [r0, #20]           @ the group's marker not yet out
        str     r1, [r0, #24]           @ the human
t_loop: ldr     r0, =ev
        ldr     r1, [r0, #24]
        cmp     r1, #HUMANS
        bhs     t_done
        add     r2, r1, #1
        str     r2, [r0, #24]
        ldr     r8, [r0, #0]
        add     r2, r8, #G_HUMANS
        ldr     r2, [r2, r1, lsl #2]
        cmp     r2, #TRACTOR
        bne     t_loop
        add     r2, r8, #G_HR           @ its point (etq)
        ldr     r4, [r2, r1, lsl #2]
        mov     r4, r4, asr #4
        add     r2, r8, #G_HD
        add     r2, r2, r1, lsl #3
        add     r2, r2, r1, lsl #2
        ldr     r9, =etq
        .irp    c, 0, 4, 8
        ldr     r1, [r2, #\c]
        qmul    r1, r1, r4, r3, r5
        mov     r1, r1, asr #14
        str     r1, [r9, #\c]
        .endr
        ldr     r0, =etp
        ldr     r1, =etq
        bl      world_line
        bne     t_loop
        ldr     r1, =ev
        ldr     r2, [r1, #20]
        cmp     r2, #0
        bne     1f
        mov     r2, #1
        str     r2, [r1, #20]
        stmfd   r13!, {r0}
        mov     r0, #CYAN
        bl      emit_marker
        ldmfd   r13!, {r0}
1:      bl      emit_line
        b       t_loop
t_done: mov     r9, #1                  @ the particles, colour by colour
p_colour:
        ldr     r0, =ev
        str     r9, [r0, #16]
        mov     r1, #0
        str     r1, [r0, #20]           @ the group's marker not yet out
        ldr     r8, [r0, #0]
        add     r12, r8, #G_PARTICLES
        mov     r1, #MAX_PARTICLES
        str     r1, [r0, #24]
p_loop: ldr     r0, =ev
        ldr     r1, [r0, #24]
        subs    r1, r1, #1
        blt     p_next
        str     r1, [r0, #24]
        ldr     r1, [r12, #P_LIFE]
        cmp     r1, #0
        beq     p_skip
        ldr     r1, [r12, #P_COLOUR]
        ldr     r2, [r0, #16]
        cmp     r1, r2
        bne     p_skip
        ldmia   r12, {r1, r2, r3}       @ the point, world units
        mov     r1, r1, asr #4
        mov     r2, r2, asr #4
        mov     r3, r3, asr #4
        ldr     r0, =exu
        stmia   r0, {r1, r2, r3}
        stmfd   r13!, {r12}
        bl      cam_point
        bl      screen_test
        ldmfd   r13!, {r12}
        bne     p_skip
        add     r4, r5, #8
        mov     r4, r4, asr #4
        add     r5, r6, #8
        mov     r5, r5, asr #4
        cmp     r4, #160
        bge     p_skip
        cmp     r5, #PLAYFIELD_TOP
        blt     p_skip
        cmp     r5, #256
        bge     p_skip
        ldr     r0, =ev                 @ the group's marker, first
        ldr     r1, [r0, #20]
        cmp     r1, #0
        bne     1f
        mov     r1, #1
        str     r1, [r0, #20]
        ldr     r0, [r0, #16]
        bl      emit_marker
1:      orr     r0, r4, r5, lsl #8      @ (x, y, x, y)
        orr     r0, r0, r0, lsl #16
        bl      emit_line
p_skip: add     r12, r12, #PARTICLE_BYTES
        b       p_loop
p_next: ldr     r0, =ev
        ldr     r9, [r0, #16]
        add     r9, r9, #1
        cmp     r9, #8
        blo     p_colour
        bl      line_count
        ldmfd   r13!, {pc}


@ R0 -> a world point, R1 -> another: the line between them clipped and
@ projected as the terrain's (objects_ref.world_line): EQ and R0 = the line
@ (x0 | y0 << 8 | x1 << 16 | y1 << 24), else NE. Corrupts R1-R9.
world_line:
        stmfd   r13!, {r14}
        str     r1, [r13, #-4]!
        bl      cam_point
        add     r0, r10, #CTX_A
        stmia   r0, {r5, r6, r7}
        ldr     r0, [r13], #4
        bl      cam_point
        add     r0, r10, #CTX_B
        stmia   r0, {r5, r6, r7}
        bl      clip_camera
        cmp     r0, #0
        blt     9f
        add     r0, r10, #CTX_A
        ldmia   r0, {r5, r6, r7}
        bl      project
        mov     r4, r5, asr #4          @ x0 | y0 << 8
        mov     r1, r6, asr #4
        orr     r4, r4, r1, lsl #8
        stmfd   r13!, {r4}
        add     r0, r10, #CTX_B
        ldmia   r0, {r5, r6, r7}
        bl      project
        ldmfd   r13!, {r4}
        mov     r5, r5, asr #4
        mov     r6, r6, asr #4
        orr     r0, r4, r5, lsl #16
        orr     r0, r0, r6, lsl #24
        cmp     r0, r0
        ldmfd   r13!, {pc}
9:      movs    r0, #1
        ldmfd   r13!, {pc}

@ R5 R6 R7 = a camera point: on the screen (humans_ref.on_screen) and projected
@ unclamped: EQ and R5 R6 R7 = X16 Y16 iz, else NE. Corrupts R0-R3, R8.
screen_test:
        stmfd   r13!, {r14}
        ldr     r0, [r10, #CTX_ZNEAR]
        cmp     r7, r0
        ble     9f
        movs    r0, r5
        rsbmi   r0, r0, #0
        add     r1, r7, r7, lsl #2
        cmp     r1, r0, lsl #3
        ble     9f
        movs    r0, r6
        rsbmi   r0, r0, #0
        cmp     r7, r0, lsl #1
        ble     9f
        bl      project
        cmp     r5, #0
        ble     9f
        ldr     r0, =2559
        cmp     r5, r0
        bge     9f
        cmp     r6, #0
        ble     9f
        ldr     r0, =4095
        cmp     r6, r0
        bge     9f
        cmp     r0, r0
        ldmfd   r13!, {pc}
9:      movs    r0, #1
        ldmfd   r13!, {pc}

@ popup_sprites: R10 = the context, R11 = the squares, R9 -> the sprite list,
@ R8 -> the game's block: Planetoid's floating scores (G_POPUPS) onto the list,
@ slot by slot, each where it appeared, unhidden and unscaled, if wholly on the
@ screen below the scanner and the list has room (MAX_SPRITES); as
@ objects_ref.popup_sprites. Corrupts R0-R8, R12.
popup_sprites:
        stmfd   r13!, {r14}
        add     r12, r8, #G_POPUPS
        add     r0, r12, #MAX_POPUPS * POPUP_BYTES
        ldr     r1, =pv
        str     r0, [r1]                @ the slots' end
u_loop: ldr     r0, [r12, #16]          @ frames left
        cmp     r0, #0
        beq     u_next
        ldr     r0, [r9]
        cmp     r0, #MAX_SPRITES
        bhs     u_next
        mov     r0, r12                 @ the point (world units)
        stmfd   r13!, {r9, r12}
        bl      cam_point
        bl      screen_test
        ldmfd   r13!, {r9, r12}
        bne     u_next
        ldr     r4, [r12, #12]          @ the sprite: the 250 or the 500
        add     r4, r4, #POPUP_FIRST
        ldr     r0, =sprite_sizes
        add     r0, r0, r4, lsl #4
        ldmia   r0, {r0, r1, r2, r3}    @ ax ay w h
        add     r5, r5, #8              @ its anchor, rounded to a pixel; its top left
        rsb     r5, r0, r5, asr #4
        add     r6, r6, #8
        rsb     r6, r1, r6, asr #4
        cmp     r5, #0                  @ wholly on the screen, below the scanner
        blt     u_next
        add     r0, r5, r2
        cmp     r0, #160
        bgt     u_next
        cmp     r6, #PLAYFIELD_TOP
        blt     u_next
        add     r0, r6, r3
        cmp     r0, #256
        bgt     u_next
        ldr     r0, [r9]                @ appended to the list
        add     r1, r0, #1
        str     r1, [r9]
        add     r0, r0, r0, lsl #2
        add     r0, r9, r0, lsl #2
        add     r0, r0, #4
        stmia   r0, {r5, r6}
        add     r0, r0, #8
        str     r4, [r0]                @ number, width, height
        str     r2, [r0, #4]
        str     r3, [r0, #8]
u_next: add     r12, r12, #POPUP_BYTES
        ldr     r0, =pv
        ldr     r0, [r0]
        cmp     r12, r0
        blo     u_loop
        ldmfd   r13!, {pc}

@ bracket_lines: R10 = the context, R11 = the squares, R8 -> the game's block,
@ R7 -> the flight block, after object_sprites (brk: the raiders it drew): the
@ range brackets (a trial), green, then yellow, each group after its
@ colour marker, onto the frame's lines; then their count (objects_ref.
@ bracket_lines). Corrupts R0-R9, R12.
        .equ    FL_H, 12
        .equ    BV_S, 0                 @ bv: the ship's point, the beam's direction,
        .equ    BV_D, 12                @ the colour this pass, its marker out, the next
        .equ    BV_COLOUR, 24           @ raider, its corners (x0 x1 y0 y1)
        .equ    BV_MARKED, 28
        .equ    BV_K, 32
        .equ    BV_BOX, 36
bracket_lines:
        stmfd   r13!, {r14}
        ldr     r0, [r8, #G_DEAD]       @ while the ship flies
        cmp     r0, #0
        bne     kb_done
        ldr     r0, [r8, #G_LIVES]
        cmp     r0, #0
        beq     kb_done
        ldr     r9, =bv
        ldr     r4, [r7, #FL_ALT]
        mov     r4, r4, asr #4
        ldr     r5, [r7, #FL_AIM]       @ the beam's tilt: sin, cos (game_ref.beam_tilt)
        ldr     r1, =LASER_SIN
        qmul    r5, r5, r1, r2, r3
        mov     r5, r5, asr #14
        ldr     r1, =LASER_BIAS         @ less the weapon's downward bias
        sub     r5, r5, r1
        qmul    r6, r5, r5, r2, r3
        mov     r6, r6, asr #15
        rsb     r6, r6, #1 << 14
        .irp    c, 0, 4, 8
        ldr     r0, [r7, #FL_U + \c]
        mov     r0, r0, asr #14
        qmul    r1, r0, r4, r2, r3      @ the ship's point: u alt
        mov     r1, r1, asr #14
        str     r1, [r9, #BV_S + \c]
        qmul    r0, r0, r5, r2, r3      @ the beam's direction: h cos + u sin
        ldr     r1, [r7, #FL_H + \c]
        mov     r1, r1, asr #14
        qmul    r1, r1, r6, r2, r3
        add     r0, r0, r1
        mov     r0, r0, asr #14
        str     r0, [r9, #BV_D + \c]
        .endr
        mov     r0, #2                  @ green, then yellow (beyond reach: none, red's
kb_pass:                                @ dropped)
        ldr     r9, =bv
        str     r0, [r9, #BV_COLOUR]
        mov     r0, #0
        str     r0, [r9, #BV_MARKED]
        str     r0, [r9, #BV_K]
kb_loop:
        ldr     r9, =bv
        ldr     r0, [r9, #BV_K]
        ldr     r1, =brk
        ldr     r2, [r1]
        cmp     r0, r2
        bhs     kb_next
        add     r2, r0, #1
        str     r2, [r9, #BV_K]
        add     r12, r1, #4             @ the raider: left, top, width, height, its point
        add     r12, r12, r0, lsl #5
        sub     r12, r12, r0, lsl #2
        ldmia   r12, {r4, r5, r6, r7}
        add     r0, r4, r6, lsr #1      @ centred in the middle of a 3 x 3 division?
        cmp     r0, #53
        blt     kb_loop
        cmp     r0, #106
        bgt     kb_loop
        add     r0, r5, r7, lsr #1      @ (objects_ref.BRACKET_Y: raised to the aim)
        cmp     r0, #51
        blt     kb_loop
        cmp     r0, #136
        bgt     kb_loop
        add     r0, r12, #16            @ t: (it - the ship) . the beam's direction >> 14
        ldmia   r0, {r1, r2, r3}
        ldr     r0, [r9, #BV_S]
        sub     r1, r1, r0
        ldr     r0, [r9, #BV_S + 4]
        sub     r2, r2, r0
        ldr     r0, [r9, #BV_S + 8]
        sub     r3, r3, r0
        ldr     r0, [r9, #BV_D]
        qmul    r8, r1, r0, r12, r14
        ldr     r0, [r9, #BV_D + 4]
        qmul    r1, r2, r0, r12, r14
        add     r8, r8, r1
        ldr     r0, [r9, #BV_D + 8]
        qmul    r1, r3, r0, r12, r14
        add     r8, r8, r1
        mov     r8, r8, asr #14
        mov     r0, #3                  @ its colour: behind, yellow; within reach,
        cmp     r8, #0                  @ green; beyond, red
        blt     1f
        mov     r0, #2
        cmp     r8, #LASER_LEN
        movgt   r0, #1
1:      ldr     r1, [r9, #BV_COLOUR]
        cmp     r0, r1
        bne     kb_loop
        sub     r0, r4, #2              @ its box: just outside its sprite, on the screen
        add     r1, r4, r6
        add     r1, r1, #1
        sub     r2, r5, #3
        add     r3, r5, r7
        add     r3, r3, #2
        cmp     r0, #0
        blt     kb_loop
        cmp     r1, #159
        bgt     kb_loop
        cmp     r2, #PLAYFIELD_TOP
        blt     kb_loop
        cmp     r3, #255
        bgt     kb_loop
        add     r12, r9, #BV_BOX
        stmia   r12, {r0, r1, r2, r3}
        ldr     r0, [r9, #BV_MARKED]    @ the colour's marker, first
        cmp     r0, #0
        bne     2f
        mov     r0, #1
        str     r0, [r9, #BV_MARKED]
        ldr     r0, [r9, #BV_COLOUR]
        bl      emit_marker
2:      ldr     r9, =bv
        ldr     r8, [r9, #BV_COLOUR]
        cmp     r8, #3                  @ dotted, yellow
        movne   r8, #0
        add     r12, r9, #BV_BOX
        ldmia   r12, {r0, r1, r2, r3}   @ x0 x1 y0 y1
        mov     r4, r0                  @ top left
        mov     r5, r2
        mov     r6, #1
        mov     r7, #1
        bl      bk_corner
        ldmia   r12, {r0, r1, r2, r3}   @ top right
        mov     r4, r1
        mov     r5, r2
        mvn     r6, #0
        mov     r7, #1
        bl      bk_corner
        ldmia   r12, {r0, r1, r2, r3}   @ bottom left
        mov     r4, r0
        mov     r5, r3
        mov     r6, #1
        mvn     r7, #0
        bl      bk_corner
        ldmia   r12, {r0, r1, r2, r3}   @ bottom right
        mov     r4, r1
        mov     r5, r3
        mvn     r6, #0
        mvn     r7, #0
        bl      bk_corner
        b       kb_loop
kb_next:
        ldr     r9, =bv
        ldr     r0, [r9, #BV_COLOUR]
        add     r0, r0, #1
        cmp     r0, #4
        blo     kb_pass
kb_done:
        bl      line_count
        ldmfd   r13!, {pc}

@ R4 R5 = a corner, R6 R7 = its arms' ways (+-1), R8 nonzero: dotted. Its arms, 2
@ pixels across and 3 rows up or down: lines; dotted, the corner and their ends.
@ Corrupts R0-R3.
bk_corner:
        stmfd   r13!, {r14}
        add     r2, r4, r6, lsl #1      @ cx + 2 sx
        add     r3, r7, r7, lsl #1
        add     r3, r5, r3              @ cy + 3 sy
        cmp     r8, #0
        bne     1f
        orr     r0, r4, r5, lsl #8      @ (cx, cy) - (cx + 2 sx, cy)
        orr     r0, r0, r2, lsl #16
        orr     r0, r0, r5, lsl #24
        stmfd   r13!, {r2, r3}
        bl      emit_line
        ldmfd   r13!, {r2, r3}
        orr     r0, r4, r5, lsl #8      @ (cx, cy) - (cx, cy + 3 sy)
        orr     r0, r0, r4, lsl #16
        orr     r0, r0, r3, lsl #24
        bl      emit_line
        ldmfd   r13!, {pc}
1:      orr     r0, r4, r5, lsl #8      @ dotted: (cx, cy), (cx + 2 sx, cy), (cx, cy + 3 sy)
        orr     r0, r0, r0, lsl #16
        stmfd   r13!, {r2, r3}
        bl      emit_line
        ldmfd   r13!, {r2, r3}
        orr     r0, r2, r5, lsl #8
        orr     r0, r0, r0, lsl #16
        stmfd   r13!, {r2, r3}
        bl      emit_line
        ldmfd   r13!, {r2, r3}
        orr     r0, r4, r3, lsl #8
        orr     r0, r0, r0, lsl #16
        bl      emit_line
        ldmfd   r13!, {pc}

@ shrapnel_sprites: R10 = the context, R11 = the squares, R9 -> the sprite list,
@ R8 -> the game's block: the ship's shrapnel while it flies, each block from
@ where the ship died, projected, at its age times its velocity on the screen;
@ unhidden, unscaled, wholly on the screen below the scanner, while the list has
@ room (objects_ref.shrapnel_sprites). Corrupts R0-R8, R12, R14 (saved).
shrapnel_sprites:
        stmfd   r13!, {r14}
        ldr     r0, [r8, #G_DEAD]
        rsb     r7, r0, #SHRAP_START    @ its age
        cmp     r7, #0
        ldmltfd r13!, {pc}
        cmp     r7, #SHRAP_FRAMES
        ldmgefd r13!, {pc}
        ldr     r1, =pv
        str     r7, [r1, #4]
        str     r8, [r1, #8]
        add     r0, r8, #G_SHRAP_AT     @ where the ship died, on the screen
        stmfd   r13!, {r9}
        bl      cam_point
        bl      screen_test
        ldmfd   r13!, {r9}
        ldmnefd r13!, {pc}
        add     r5, r5, #8
        mov     r5, r5, asr #4          @ x0
        add     r6, r6, #8
        mov     r6, r6, asr #4          @ y0
        ldr     r1, =pv
        ldr     r7, [r1, #4]
        ldr     r8, [r1, #8]
        add     r12, r8, #G_SHRAP
        mov     r8, #NSHRAP
k_loop: ldr     r4, [r9]                @ room?
        cmp     r4, #MAX_SPRITES
        bhs     k_done
        ldmia   r12!, {r4, r14}         @ vx, vy
        qmul    r4, r4, r7, r0, r1      @ x0 + (age vx >> 6) - ax: its left
        qmul    r14, r14, r7, r0, r1    @ y0 + (age vy >> 6) - ay: its top
        ldr     r0, =sprite_sizes + SHRAP_SPRITE * 16
        ldmia   r0, {r0, r1, r2, r3}    @ ax ay w h
        add     r4, r5, r4, asr #6
        sub     r4, r4, r0
        add     r14, r6, r14, asr #6
        sub     r14, r14, r1
        cmp     r4, #0                  @ wholly on the screen, below the scanner
        blt     k_next
        add     r0, r4, r2
        cmp     r0, #160
        bgt     k_next
        cmp     r14, #PLAYFIELD_TOP
        blt     k_next
        add     r0, r14, r3
        cmp     r0, #256
        bgt     k_next
        ldr     r0, [r9]                @ appended to the list
        add     r1, r0, #1
        str     r1, [r9]
        add     r0, r0, r0, lsl #2
        add     r0, r9, r0, lsl #2
        add     r0, r0, #4
        stmia   r0, {r4, r14}           @ left, top
        mov     r1, #SHRAP_SPRITE
        str     r1, [r0, #8]            @ number, width, height
        str     r2, [r0, #12]
        str     r3, [r0, #16]
k_next: subs    r8, r8, #1
        bne     k_loop
k_done: ldmfd   r13!, {pc}
        .ltorg

@ palette_lines: R10 = the context, R8 -> the game's block: the logical colours
@ to set as the frame is shown, as pseudo-lines (x0 PALETTE, logical, physical):
@ the background (white for the death's first frame and a smart bomb's flash), the ship's hull (red and
@ white by turns while it flashes), the shrapnel's metal (red from SHRAP_RED),
@ the terrain (the level's land colour: game_ref.land_colour);
@ then the music's state (x0 MUSIC, game_ref.music_byte: flight's piece, none,
@ or the battle's from the planet lost; x1 the nearest mothership's closeness,
@ its throb's); then the frame's
@ sounds (x0 SOUND, the sound's number, lowest first:
@ objects_ref.sound_lines); then the lines' count. The lines before are cut to
@ leave them room in the frame's 254 (objects_ref.fit). Corrupts R0-R3.
palette_lines:
        stmfd   r13!, {r14}
        ldr     r3, [r8, #G_SOUNDS]     @ the room: 254 less the palette's 4, the music's,
        mov     r0, #254 - 6            @ the whine's and the sounds
1:      movs    r3, r3, lsr #1
        subcs   r0, r0, #1
        bne     1b
        ldr     r1, [r10, #CTX_LINES]   @ the lines so far beyond it: cut
        add     r1, r1, #4
        add     r1, r1, r0, lsl #2
        ldr     r2, [r10, #CTX_LPTR]
        cmp     r2, r1
        strhi   r1, [r10, #CTX_LPTR]
        ldr     r3, [r8, #G_DEAD]
        mov     r1, #0
        cmp     r3, #DEAD_FRAMES
        moveq   r1, #7
        ldr     r2, [r8, #G_BLAST]      @ (and a smart bomb's flash)
        cmp     r2, #0
        movgt   r1, #7
        mov     r0, #PALETTE            @ (logical 0)
        orr     r0, r0, r1, lsl #16
        bl      emit_line
        mov     r1, #7
        cmp     r3, #SHRAP_START
        ble     1f
        tst     r3, #1
        movne   r1, #1
1:      ldr     r0, =PALETTE | (SHIP_COLOUR << 8)
        orr     r0, r0, r1, lsl #16
        bl      emit_line
        mov     r1, #7
        cmp     r3, #0
        ble     2f
        cmp     r3, #SHRAP_START - SHRAP_RED
        movle   r1, #1
2:      ldr     r0, =PALETTE | (METAL << 8)
        orr     r0, r0, r1, lsl #16
        bl      emit_line
        ldr     r1, [r8, #G_PHASE]      @ the terrain: white on alternate frames of the
        cmp     r1, #BEAMS              @ beams firing (after CLOSE_IN), and the debris'
        bne     6f                      @ first DEBRIS_WHITE
        ldr     r1, [r8, #G_PHASE_T]
        cmp     r1, #CLOSE_IN
        ble     6f
        tst     r1, #1
        movne   r1, #7
        bne     7f
6:      ldr     r1, [r8, #G_DEBRIS]
        sub     r1, r1, #1
        cmp     r1, #DEBRIS_WHITE
        movlo   r1, #7
        blo     7f
        ldr     r1, [r8, #G_LEVEL]      @ else the level's land colour, the next of
        sub     r1, r1, #1              @ h_lands every 4 levels and each planetoid won
        mov     r1, r1, asr #2
        ldr     r0, [r8, #G_SHIFT]
        add     r1, r1, r0
5:      subs    r1, r1, #NLAND
        bge     5b
        add     r1, r1, #NLAND
        ldr     r0, =h_lands
        ldrb    r1, [r0, r1]
7:      ldr     r0, =PALETTE | (TERRAIN << 8)
        orr     r0, r0, r1, lsl #16
        bl      emit_line
        ldr     r1, [r8, #G_PHASE]      @ the music's piece: flight's (none); the planet
        cmp     r1, #BEAMS              @ lost, hushed until the beams fire (CLOSE_IN,
        movgt   r1, #MUSIC_BATTLE       @ issue #18), then the battle's
        movlt   r1, #MUSIC_FLIGHT
        bne     8f
        ldr     r1, [r8, #G_PHASE_T]
        cmp     r1, #CLOSE_IN
        movle   r1, #MUSIC_HUSH
        movgt   r1, #MUSIC_BATTLE
8:      mov     r0, #MUSIC
        orr     r0, r0, r1, lsl #8
        ldr     r1, [r8, #G_NEAR]       @ (x1: the nearest mothership's closeness)
        orr     r0, r0, r1, lsl #16
        bl      emit_line
        ldr     r1, [r8, #G_WHINE]      @ the nearest carrier's: closeness, height, side
        mov     r0, #WHINE
        orr     r0, r0, r1, lsl #8
        ldr     r1, [r8, #G_WHINE_ALT]
        orr     r0, r0, r1, lsl #16
        ldr     r1, [r8, #G_WHINE_PAN]
        orr     r0, r0, r1, lsl #24
        bl      emit_line
        ldr     r3, [r8, #G_SOUNDS]     @ then the frame's sounds, lowest number first
        mov     r0, #SOUND              @ (x0 SOUND, the sound's number)
3:      movs    r3, r3, lsr #1
        bcc     4f
        stmfd   r13!, {r0, r3}
        bl      emit_line
        ldmfd   r13!, {r0, r3}
4:      add     r0, r0, #1 << 8
        cmp     r3, #0
        bne     3b
        bl      line_count
        ldmfd   r13!, {pc}

h_lands:                                @ game_ref.LAND_COLOURS
        .byte   1, 2, 3, 6, 5, 4, 7
        .align  2

@ R0 = a beam's line: onto the frame's lines, after the beams' colour marker
@ (FLASH) if this is their first. Corrupts R0-R2.
beam_line:
        stmfd   r13!, {r0, r14}
        ldr     r1, =ev
        ldr     r2, [r1, #20]
        cmp     r2, #0
        bne     1f
        mov     r2, #1
        str     r2, [r1, #20]
        mov     r0, #FLASH
        bl      emit_marker
1:      ldmfd   r13!, {r0}
        bl      emit_line
        ldmfd   r13!, {pc}

@ R9 -> a beam, R3 = s (world units), R0 -> 3 words: the point s along it
@ (game_ref.beam_point). Corrupts R1, R2, R4, R5.
beam_at:
        .irp    c, 0, 4, 8
        ldr     r1, [r9, #12 + \c]
        qmul    r1, r1, r3, r2, r4
        ldr     r5, [r9, #\c]
        add     r1, r5, r1, asr #14
        str     r1, [r0, #\c]
        .endr
        mov     pc, r14

@ R0 = a beam's visible line (x0 | y0 << 8 | x1 << 16 | y1 << 24, from its tail's
@ end to its head's), R1 R2 = where it was fired on the screen: its lit runs
@ (STIPPLE: Planetoid's, along the line's major axis from there) emitted
@ (objects_ref.stipple). Corrupts R0-R9.
        .equ    SV_LINE, 0              @ the stipple's variables (sv)
        .equ    SV_M0, 4
        .equ    SV_N0, 8
        .equ    SV_M1, 12
        .equ    SV_N1, 16
        .equ    SV_HORIZ, 20
        .equ    SV_K0, 24
        .equ    SV_K1, 28
        .equ    SV_STEP, 32
        .equ    SV_RUN, 36
        .equ    SV_OUT, 40
stipple:
        stmfd   r13!, {r14}
        ldr     r9, =sv
        str     r0, [r9, #SV_LINE]
        and     r3, r0, #255            @ x0 y0 x1 y1
        mov     r4, r0, lsr #8
        and     r4, r4, #255
        mov     r5, r0, lsr #16
        and     r5, r5, #255
        mov     r6, r0, lsr #24
        subs    r7, r5, r3
        rsbmi   r7, r7, #0
        subs    r8, r6, r4
        rsbmi   r8, r8, #0
        cmp     r7, r8
        movge   r0, #1                  @ along x (m: x, n: y), or along y
        movlt   r0, #0
        str     r0, [r9, #SV_HORIZ]
        movlt   r7, r3                  @ along y: m0 = y0, n0 = x0, m1 = y1, n1 = x1
        movlt   r3, r4
        movlt   r4, r7
        movlt   r7, r5
        movlt   r5, r6
        movlt   r6, r7
        movlt   r1, r2                  @ ma = ya
        str     r3, [r9, #SV_M0]
        str     r4, [r9, #SV_N0]
        str     r5, [r9, #SV_M1]
        str     r6, [r9, #SV_N1]
        ldr     r0, [r9, #SV_LINE]      @ (the line)
        subs    r7, r3, r1              @ k0 = |m0 - ma|, k1 = |m1 - ma|
        rsbmi   r7, r7, #0
        subs    r8, r5, r1
        rsbmi   r8, r8, #0
        str     r7, [r9, #SV_K0]
        str     r8, [r9, #SV_K1]
        cmp     r7, #32                 @ beyond the stipple: the line whole
        blt     1f
        bl      beam_line
        ldmfd   r13!, {pc}
1:      cmp     r5, r3                  @ the step along m
        movge   r0, #1
        mvnlt   r0, #0
        str     r0, [r9, #SV_STEP]
        mov     r0, #0
        str     r0, [r9, #SV_RUN]
2:      ldr     r9, =sv                 @ each lit run
        ldr     r0, [r9, #SV_RUN]
        cmp     r0, #8
        ldmhsfd r13!, {pc}
        add     r1, r0, #1
        str     r1, [r9, #SV_RUN]
        ldr     r1, =stipple_runs
        add     r1, r1, r0, lsl #1
        ldrb    r2, [r1]                @ a
        ldrb    r3, [r1, #1]            @ b
        ldr     r4, [r9, #SV_K0]
        ldr     r5, [r9, #SV_K1]
        cmp     r2, r4                  @ lo = max(a, k0)
        movlt   r2, r4
        cmp     r3, r5                  @ hi = min(b, k1)
        movgt   r3, r5
        cmp     r2, r3
        bgt     2b
        str     r3, [r9, #SV_OUT]       @ (hi)
        mov     r0, r2
        bl      stipple_end             @ -> R0 = x | y << 8, at lo
        str     r0, [r13, #-4]!
        ldr     r9, =sv
        ldr     r0, [r9, #SV_OUT]
        bl      stipple_end             @ at hi
        ldmfd   r13!, {r1}
        orr     r0, r1, r0, lsl #16
        bl      beam_line
        b       2b

@ R0 = k -> R0 = x | y << 8: the point of the line (sv) at k along its major axis
@ (m = m0 + step (k - k0), n = n0 + idiv((n1 - n0)(m - m0), m1 - m0)). Corrupts R0-R9.
stipple_end:
        stmfd   r13!, {r14}
        ldr     r9, =sv
        ldr     r1, [r9, #SV_K0]
        sub     r0, r0, r1
        ldr     r1, [r9, #SV_STEP]
        cmp     r1, #0
        rsblt   r0, r0, #0
        ldr     r6, [r9, #SV_M0]
        add     r7, r6, r0              @ m
        ldr     r8, [r9, #SV_N0]        @ n
        ldr     r1, [r9, #SV_M1]
        subs    r1, r1, r6              @ m1 - m0
        beq     3f
        ldr     r2, [r9, #SV_N1]
        sub     r2, r2, r8
        qmul    r0, r2, r0, r3, r4      @ (n1 - n0)(m - m0)
        eor     r5, r0, r1              @ (the quotient's sign)
        cmp     r0, #0
        rsblt   r0, r0, #0
        cmp     r1, #0
        rsblt   r1, r1, #0
        stmfd   r13!, {r5, r7, r8}
        bl      udiv12
        ldmfd   r13!, {r5, r7, r8}
        cmp     r5, #0
        rsblt   r0, r0, #0
        add     r8, r8, r0
3:      ldr     r9, =sv
        ldr     r0, [r9, #SV_HORIZ]
        cmp     r0, #0
        orrne   r0, r7, r8, lsl #8      @ along x: (m, n)
        orreq   r0, r8, r7, lsl #8      @ along y: (n, m)
        ldmfd   r13!, {pc}

@ R0 = a line (x0 | y0 << 8 | x1 << 16 | y1 << 24) onto the frame's lines, if
@ there is room (as emit_run). Corrupts R1, R2.
emit_line:
        ldr     r2, [r10, #CTX_LPTR]
        ldr     r1, [r10, #CTX_LINES]
        add     r1, r1, #4 * 1024
        add     r1, r1, #4
        cmp     r2, r1
        movhs   pc, r14
        str     r0, [r2], #4
        str     r2, [r10, #CTX_LPTR]
        mov     pc, r14
        .ltorg
        .ltorg
        .align  2
hv:     .space  HV_DRAWN + 4 * MAX_DRAWN
cands:  .space  32 * HUMANS
cptrs:  .space  4 * HUMANS
hlist:  .space  8 * HUMANS
human_states:                           @ -> the game's humans' states (0: on the ground), or 0
        .word   0
sprite_depths:                          @ each sprite's depth (iz), alongside the sprite list
        .space  4 * MAX_SPRITES
ov:     .space  OV_BOXES + 4 * NPYR
ocands: .space  OC_BYTES * (MAX_RAIDERS + HUMANS + MAX_SHOTS + MAX_FOES + MAX_MINES)   @ (each human at most once)
otip:   .space  12
opt:    .space  20                      @ a point's x16 y16, then the point
ptmp:   .space  36                      @ a point's values: the order, then 8
stmp:   .space  20
ev:     .space  36                      @ effect_lines' variables
sv:     .space  44                      @ stipple's
bv:     .space  52                      @ bracket_lines'
brk:    .space  4 + 28 * (MAX_RAIDERS + MAX_FOES)   @ the raiders and bombers object_sprites drew:
                                        @ left top w h point
stipple_runs:                           @ objects_ref.STIPPLE: Planetoid's lit runs (a, b)
        .byte   4, 5, 8, 8, 10, 11, 13, 15, 18, 22, 24, 27, 30, 31, 32, 255
        .align  2
pv:     .space  12                      @ popup_sprites': the slots' end; shrapnel_sprites': age, game
exu:    .space  12
etp:    .space  12
etq:    .space  12
boxes:  .fill   4 * NPYR, 4, -1         @ stamp (never a frame's, at first), x least, most, y least
