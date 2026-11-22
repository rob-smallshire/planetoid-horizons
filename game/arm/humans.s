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

        .equ    CTX_EYE, 4
        .equ    CTX_BASIS, 16
        .equ    CTX_ZNEAR, 60
        .equ    PLAYFIELD_TOP, 64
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
        .global human_sprites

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
0:      ldmia   r12, {r1, r2, r3}
        qmul    r0, r1, r4, r7, r0
        qmul    r1, r2, r5, r7, r1
        add     r0, r0, r1
        qmul    r1, r3, r6, r7, r1
        add     r0, r0, r1
        cmp     r0, r9
        subge   r1, r12, #H_D
        stmgeia r14!, {r1, r8}
        add     r12, r12, #HUMAN_BYTES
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
        ldr     r0, [r9]
        add     r12, r0, #1
        str     r12, [r9]
        add     r0, r0, r0, lsl #2
        add     r0, r9, r0, lsl #2
        add     r0, r0, #4
        stmia   r0, {r4, r5, r6, r7, r8} @ left, top, number, width, height
        b       a_loop
done:
        ldmfd   r13!, {r9, r10, r11, pc}

@ R0 -> a world point -> R5 R6 R7 = camera x y z, as humans_ref.to_camera.
@ Corrupts R0-R4, R8, R9.
cam_point:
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
        bgt     ch_out                  @ the eye outside it: no
        add     r0, r12, #H_TOP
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

        .ltorg
        .align  2
hv:     .space  HV_DRAWN + 4 * MAX_DRAWN
cands:  .space  32 * HUMANS
cptrs:  .space  4 * HUMANS
hlist:  .space  8 * HUMANS
