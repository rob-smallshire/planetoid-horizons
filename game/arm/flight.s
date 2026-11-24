@ flight.s: the ship's flight and the chase camera, exactly as
@ phgame.flight_ref (which follows the browser prototype; docs/gameplay.md).
@
@ flight_tick: one 1/25 s tick. R12 -> the flight block (flight_ref.BLOCK:
@ u, h as 1.28 vectors; alt, speed, bank, climb; the camera's smoothed
@ altitude, clearance and climb; the keys; the terrain's radius beneath the
@ ship, looked up after the move (radial.s) when FL_RADIAL points to the
@ index; then soft landing, and the altitude's change, FL_RATE), R11 = the
@ quarter-squares table. With FL_SPACE (the planetoid gone: the game sets
@ it), the band the shell SPACE_FLOOR-SPACE_TOP (below its floor, the least
@ rising SPACE_PULL a tick), the ground GONE_GROUND, the camera's clearance
@ from 1.0 R. Corrupts R0-R9.
@
@ camera_pose: R12 -> the flight block, R10 = the renderer's context: writes
@ the context's eye and basis (render.s CTX_EYE, CTX_BASIS), and the ship's
@ view (FL_VIEW: flight_ref.view_step); the pitch PITCH_MIN at least; then
@ blended towards the vantage by its share (FL_VANTAGE, the game's, and FL_VM:
@ flight_ref.vantage_pose). Corrupts R0-R9.
@
@ Products are of 16-bit numbers (qmul); a 1.28 vector times a 16-bit number
@ is the sum of its 14-bit halves' products (scale28).

        .include "flight-tables.s"

        .equ    CTX_EYE, 4
        .equ    CTX_BASIS, 16

        .text
        .global flight_tick, camera_pose

@ rd = ra * rb, both 16-bit signed; t1, t2 scratch; rd may be ra.
        .macro  qmul rd, ra, rb, t1, t2
        add     \t1, \ra, \rb
        sub     \t2, \ra, \rb
        ldr     \t1, [r11, \t1, lsl #2]
        ldr     \t2, [r11, \t2, lsl #2]
        sub     \rd, \t1, \t2
        .endm

@ rd = rc (1.28) * rk (16-bit) >> sh, from rc's halves; t1-t3 scratch, all distinct.
        .macro  scale28 rd, rc, rk, sh, t1, t2, t3
        mov     \t3, \rc, asr #14
        qmul    \t3, \t3, \rk, \t1, \t2
        mov     \rd, \t3, asr #\sh - 14
        mov     \t3, \rc, lsl #18
        mov     \t3, \t3, lsr #18
        qmul    \t3, \t3, \rk, \t1, \t2
        add     \rd, \rd, \t3, asr #\sh
        .endm

@ x = x + ((((target - x) >> pre) * k + round) >> (16 - pre)); kreg holds k; t1-t3 scratch.
        .macro  ease x, target, kreg, pre, t1, t2, t3
        sub     \t3, \target, \x
        .if     \pre
        mov     \t3, \t3, asr #\pre
        .endif
        qmul    \t3, \t3, \kreg, \t1, \t2
        add     \t3, \t3, #1 << (15 - \pre)
        add     \x, \x, \t3, asr #16 - \pre
        .endm

flight_tick:
        stmfd   r13!, {r10, r12, r14}
        ldr     r9, [r12, #FL_KEYS]
@ bank eases towards +-1
        mov     r0, #0
        tst     r9, #KEY_LEFT
        addne   r0, r0, #1 << 14
        tst     r9, #KEY_RIGHT
        subne   r0, r0, #1 << 14
        ldr     r4, [r12, #FL_BANK]
        ldr     r5, =EASE_BANK
        ease    r4, r0, r5, 1, r1, r2, r3
        str     r4, [r12, #FL_BANK]
@ speed: thrust, reverse, or decay
        ldr     r4, [r12, #FL_SPEED]
        and     r0, r9, #KEY_THRUST | KEY_REVERSE
        cmp     r0, #KEY_THRUST
        bne     1f
        ldr     r1, =ACCEL
        add     r4, r4, r1
        ldr     r1, =MAX_SPEED
        cmp     r4, r1
        movgt   r4, r1
        b       3f
1:      cmp     r0, #KEY_REVERSE
        bne     2f
        ldr     r1, =ACCEL
        sub     r4, r4, r1
        ldr     r1, =MAX_SPEED
        cmn     r4, r1
        rsblt   r4, r1, #0
        b       3f
2:      ldr     r1, =DRAG
        qmul    r4, r4, r1, r2, r3
        mov     r4, r4, asr #14
3:      str     r4, [r12, #FL_SPEED]
@ climb eases towards its command; altitude within the floor and ceiling
        mov     r0, #0
        tst     r9, #KEY_UP
        ldrne   r1, =MAX_CLIMB
        addne   r0, r0, r1
        tst     r9, #KEY_DOWN
        ldrne   r1, =MAX_DESCENT
        subne   r0, r0, r1
        ldr     r4, [r12, #FL_CLIMB]
        ldr     r5, =EASE_CLIMB
        ease    r4, r0, r5, 0, r1, r2, r3
        str     r4, [r12, #FL_CLIMB]
        ldr     r0, [r12, #FL_ALT]
        str     r0, [r12, #FL_RATE]     @ (the old altitude, for the rate)
        ldr     r1, [r12, #FL_SPACE]
        cmp     r1, #0
        bne     0f
        add     r0, r0, r4
        ldr     r1, =ALT_MIN
        cmp     r0, r1
        movlt   r0, r1
        ldr     r1, =ALT_MAX
        cmp     r0, r1
        movgt   r0, r1
        b       1f
0:      ldr     r1, =SPACE_PULL         @ in space, the shell: at least min(its floor,
        add     r1, r0, r1              @ the old altitude + SPACE_PULL), dragged up;
        ldr     r2, =SPACE_FLOOR        @ at most its top
        cmp     r1, r2
        movgt   r1, r2
        add     r0, r0, r4
        ldr     r2, =SPACE_TOP
        cmp     r0, r2
        movgt   r0, r2
        cmp     r0, r1
        movlt   r0, r1
1:      str     r0, [r12, #FL_ALT]
@ turn: h about u (w = u x h, from the high halves)
        ldr     r0, [r12, #FL_U]
        ldr     r1, [r12, #FL_U + 4]
        ldr     r2, [r12, #FL_U + 8]
        mov     r0, r0, asr #14
        mov     r1, r1, asr #14
        mov     r2, r2, asr #14
        ldr     r3, [r12, #FL_H]
        ldr     r4, [r12, #FL_H + 4]
        ldr     r5, [r12, #FL_H + 8]
        mov     r3, r3, asr #14
        mov     r4, r4, asr #14
        mov     r5, r5, asr #14
        bl      cross14                 @ (r0 r1 r2) x (r3 r4 r5) -> r6 r7 r8
        mov     r6, r6, lsl #14
        mov     r7, r7, lsl #14
        mov     r8, r8, lsl #14
        add     r0, r12, #FL_W
        stmia   r0, {r6, r7, r8}
        ldr     r0, [r12, #FL_BANK]
        ldr     r1, =TURN
        qmul    r2, r0, r1, r3, r4
        mov     r2, r2, asr #14
        add     r0, r12, #FL_H
        add     r1, r12, #FL_W
        add     r3, r12, #FL_HR
        bl      rotate28                @ hr = h cos + w sin
@ advance along the great circle
        ldr     r0, [r12, #FL_SPEED]
        ldr     r1, =SPEED_TO_ANGLE
        qmul    r10, r0, r1, r2, r3
        mov     r10, r10, asr #16       @ the angle
        add     r0, r12, #FL_U
        add     r1, r12, #FL_HR
        add     r3, r12, #FL_UN
        mov     r2, r10
        bl      rotate28                @ un = u cos + hr sin
        add     r0, r12, #FL_UN
        bl      renormalise28
        add     r0, r12, #FL_HR
        add     r1, r12, #FL_U
        add     r3, r12, #FL_H2
        rsb     r2, r10, #0
        bl      rotate28                @ h2 = hr cos - u sin
        add     r0, r12, #FL_UN
        add     r1, r12, #FL_H2
        bl      dot28                   @ d = un . h2
        add     r6, r12, #FL_UN
        add     r7, r12, #FL_H2
        mov     r10, r0
        mov     r9, #3
4:      ldr     r0, [r6], #4            @ h2 - un d
        scale28 r1, r0, r10, 28, r2, r3, r4
        ldr     r0, [r7]
        sub     r0, r0, r1
        str     r0, [r7], #4
        subs    r9, r9, #1
        bne     4b
        add     r0, r12, #FL_H2
        bl      renormalise28
        add     r0, r12, #FL_UN         @ u, h = un, h2
        ldmia   r0, {r1-r6}
        add     r0, r12, #FL_U
        stmia   r0, {r1, r2, r3}
        add     r0, r12, #FL_H
        stmia   r0, {r4, r5, r6}
@ the ground beneath the ship, from the terrain index if there is one (none: GONE_GROUND in space)
        ldr     r1, [r12, #FL_SPACE]
        cmp     r1, #0
        movne   r1, #GONE_GROUND
        strne   r1, [r12, #FL_GROUND]
        bne     5f
        ldr     r1, [r12, #FL_RADIAL]
        cmp     r1, #0
        beq     5f
        ldr     r2, [r12, #FL_U]
        ldr     r3, [r12, #FL_U + 4]
        ldr     r4, [r12, #FL_U + 8]
        mov     r2, r2, asr #14
        mov     r3, r3, asr #14
        mov     r4, r4, asr #14
        add     r0, r12, #FL_W
        stmia   r0, {r2, r3, r4}
        bl      terrain_radius
        str     r0, [r12, #FL_GROUND]
5:
@ soft landing: touching the terrain slower than SOFT_SPEED sets the ship down on it
        ldr     r0, [r12, #FL_ALT]
        ldr     r1, [r12, #FL_GROUND]
        mov     r1, r1, lsl #4
        mov     r2, #0                  @ landed
        cmp     r0, r1
        bgt     6f
        ldr     r3, [r12, #FL_SPEED]
        cmp     r3, #0
        rsblt   r3, r3, #0
        ldr     r4, =SOFT_SPEED
        cmp     r3, r4
        bge     6f
        mov     r2, #1
        mov     r0, r1
        str     r0, [r12, #FL_ALT]
        ldr     r3, [r12, #FL_CLIMB]
        cmp     r3, #0
        movlt   r3, #0
        str     r3, [r12, #FL_CLIMB]
6:      str     r2, [r12, #FL_LANDED]
        ldr     r1, [r12, #FL_RATE]     @ the rate: the altitude's change
        sub     r0, r0, r1
        str     r0, [r12, #FL_RATE]
@ the aim: eased towards the climb's share of its maximum (0 landed)
        mov     r0, #0
        ldr     r1, [r12, #FL_LANDED]
        cmp     r1, #0
        bne     8f
        ldr     r1, [r12, #FL_CLIMB]
        cmp     r1, #0
        blt     7f
        ldr     r2, =AIM_KU
        qmul    r0, r1, r2, r3, r4
        mov     r0, r0, asr #11
        cmp     r0, #1 << 14
        movgt   r0, #1 << 14
        b       8f
7:      ldr     r2, =AIM_KD
        qmul    r0, r1, r2, r3, r4
        mov     r0, r0, asr #10
        cmn     r0, #1 << 14
        ldrlt   r0, =-(1 << 14)
8:      ldr     r4, [r12, #FL_AIM]
        ldr     r5, =EASE_AIM
        ease    r4, r0, r5, 1, r1, r2, r3
        str     r4, [r12, #FL_AIM]
@ the camera's smoothed altitude, clearance and rate of climb
        ldr     r4, [r12, #FL_CAM_ALT]
        ldr     r0, [r12, #FL_ALT]
        ldr     r5, =EASE_CAM_ALT
        ease    r4, r0, r5, 2, r1, r2, r3
        str     r4, [r12, #FL_CAM_ALT]
        ldr     r0, [r12, #FL_GROUND]
        ldr     r1, [r12, #FL_SPACE]    @ (in space: from 1.0 R)
        cmp     r1, #0
        movne   r0, #8192
        sub     r0, r4, r0, lsl #4
        ldr     r4, [r12, #FL_CAM_CLEAR]
        ldr     r5, =EASE_CAM_CLEAR
        ease    r4, r0, r5, 2, r1, r2, r3
        str     r4, [r12, #FL_CAM_CLEAR]
        ldr     r4, [r12, #FL_CAM_CLIMB]
        ldr     r0, [r12, #FL_RATE]
        ldr     r5, =EASE_CAM_CLIMB
        ease    r4, r0, r5, 0, r1, r2, r3
        str     r4, [r12, #FL_CAM_CLIMB]
        ldmfd   r13!, {r10, r12, pc}

@ (R0 R1 R2) x (R3 R4 R5), 1.14 -> R6 R7 R8. Corrupts R9, R14 (and the caller's link).
cross14:
        stmfd   r13!, {r10, r12, r14}
        qmul    r6, r1, r5, r9, r10
        qmul    r12, r2, r4, r9, r10
        sub     r6, r6, r12
        mov     r6, r6, asr #14
        qmul    r7, r2, r3, r9, r10
        qmul    r12, r0, r5, r9, r10
        sub     r7, r7, r12
        mov     r7, r7, asr #14
        qmul    r8, r0, r4, r9, r10
        qmul    r12, r1, r3, r9, r10
        sub     r8, r8, r12
        mov     r8, r8, asr #14
        ldmfd   r13!, {r10, r12, pc}

@ R0 -> a, R1 -> b (1.28), R2 = angle (2^-19 rad), R3 -> out: a cos + b sin,
@ as flight_ref.rotate28. Keeps R10, R12.
rotate28:
        stmfd   r13!, {r4-r12, r14}
        qmul    r4, r2, r2, r5, r6      @ t = angle^2 >> 19
        mov     r4, r4, asr #19
        qmul    r5, r2, r4, r6, r7      @ s19 = angle - ((angle t >> 19) 10923 >> 16)
        mov     r5, r5, asr #19
        ldr     r6, =10923
        qmul    r5, r5, r6, r7, r8
        sub     r5, r2, r5, asr #16
        mov     r12, #3
1:      ldr     r6, [r0], #4            @ x
        ldr     r7, [r1], #4            @ y
        scale28 r8, r6, r4, 20, r9, r10, r14
        sub     r6, r6, r8
        scale28 r8, r7, r5, 19, r9, r10, r14
        add     r6, r6, r8
        str     r6, [r3], #4
        subs    r12, r12, #1
        bne     1b
        ldmfd   r13!, {r4-r12, pc}

@ R0 -> a, R1 -> b (1.28) -> R0 = a . b (2.28), as flight_ref.dot28: the highs'
@ products, plus the high-low ones >> 14. Corrupts R1-R3.
dot28:
        stmfd   r13!, {r4-r10, r12, r14}
        mov     r4, #0
        mov     r5, #0
        mov     r12, #3
1:      ldr     r6, [r0], #4
        ldr     r7, [r1], #4
        mov     r8, r6, asr #14         @ highs
        mov     r9, r7, asr #14
        mov     r2, r6, lsl #18         @ lows
        mov     r2, r2, lsr #18
        mov     r3, r7, lsl #18
        mov     r3, r3, lsr #18
        qmul    r6, r8, r9, r10, r14
        add     r4, r4, r6
        qmul    r6, r8, r3, r10, r14
        add     r5, r5, r6
        qmul    r6, r2, r9, r10, r14
        add     r5, r5, r6
        subs    r12, r12, #1
        bne     1b
        add     r0, r4, r5, asr #14
        ldmfd   r13!, {r4-r10, r12, pc}

@ R0 -> v (1.28): v (1 - e / 2), e = |v|^2 - 1, in place. Corrupts R0-R3.
renormalise28:
        stmfd   r13!, {r4-r10, r12, r14}
        mov     r4, r0
        mov     r1, r0
        bl      dot28
        sub     r5, r0, #1 << 28
        mov     r12, #3
1:      ldr     r6, [r4]
        scale28 r7, r6, r5, 29, r8, r9, r10
        sub     r6, r6, r7
        str     r6, [r4], #4
        subs    r12, r12, #1
        bne     1b
        ldmfd   r13!, {r4-r10, r12, pc}

@ table[i] + ((table[i + 1] - table[i]) * frac >> sh): R0 -> table, R1 = i, R2 = frac -> R0.
@ Corrupts R1-R3.
        .macro  lerp sh
        add     r0, r0, r1, lsl #2
        ldmia   r0, {r0, r1}
        sub     r1, r1, r0
        qmul    r1, r1, r2, r3, r14
        add     r0, r0, r1, asr #\sh
        .endm

camera_pose:
        stmfd   r13!, {r10, r12, r14}
        ldr     r9, [r12, #FL_CAM_CLEAR] @ the clearance, world units, 0 to CLEAR_MAX
        mov     r9, r9, asr #4
        cmp     r9, #0
        movlt   r9, #0
        ldr     r0, =CLEAR_MAX
        cmp     r9, r0
        movgt   r9, r0
        ldr     r0, =pitch_table        @ the pitch: the clearance's, less the climb's
        mov     r1, r9, lsr #6
        and     r2, r9, #63
        lerp    6
        mov     r8, r0
        ldr     r1, [r12, #FL_CAM_ALT]  @ the low camera's share k, by the camera's height
        ldr     r0, =LOW_FROM
        rsb     r1, r0, r1, asr #4
        cmp     r1, #0
        movlt   r1, #0
        ldr     r0, =LOW_MAX
        cmp     r1, r0
        movgt   r1, r0
        and     r2, r1, #63
        mov     r1, r1, lsr #6
        ldr     r0, =low_table
        lerp    6
        str     r0, [r12, #FL_LOWK]
        ldr     r1, =LOW_PITCH          @ the pitch, towards the low camera's
        sub     r1, r1, r8
        qmul    r1, r1, r0, r2, r3
        add     r8, r8, r1, asr #14
        ldr     r0, [r12, #FL_CAM_CLIMB]
        ldr     r1, =CLIMB_TO_PITCH
        qmul    r0, r0, r1, r2, r3
        sub     r8, r8, r0, asr #13
        ldr     r0, =PITCH_MIN              @ PITCH_MIN at least
        cmp     r8, r0
        movlt   r8, r0
        add     r8, r8, #8192           @ its sine and cosine (tables from -0.5 rad, 1/64 apart)
        ldr     r0, =sin_table
        mov     r1, r8, lsr #8
        and     r2, r8, #255
        lerp    8
        mov     r6, r0                  @ sin
        ldr     r0, =cos_table
        mov     r1, r8, lsr #8
        and     r2, r8, #255
        lerp    8
        mov     r7, r0                  @ cos
        add     r0, r12, #FL_W          @ (kept: sin, cos, clearance)
        stmia   r0, {r6, r7, r9}
        ldr     r0, [r12, #FL_H]        @ h's and u's high halves
        ldr     r1, [r12, #FL_H + 4]
        ldr     r2, [r12, #FL_H + 8]
        mov     r0, r0, asr #14
        mov     r1, r1, asr #14
        mov     r2, r2, asr #14
        ldr     r3, [r12, #FL_U]
        ldr     r4, [r12, #FL_U + 4]
        ldr     r5, [r12, #FL_U + 8]
        mov     r3, r3, asr #14
        mov     r4, r4, asr #14
        mov     r5, r5, asr #14
        add     r6, r12, #FL_HR         @ (kept: h, u)
        stmia   r6, {r0-r5}
        bl      cross14                 @ r = h x u
        add     r0, r10, #CTX_BASIS
        stmia   r0, {r6, r7, r8}
        add     r0, r12, #FL_W          @ f = h cos - u sin
        ldmia   r0, {r6, r7}
        rsb     r6, r6, #0
        add     r9, r12, #FL_HR
        add     r10, r10, #CTX_BASIS + 24
        .irp    c, 0, 4, 8
        ldr     r0, [r9, #\c]           @ h
        qmul    r1, r0, r7, r2, r3
        ldr     r0, [r9, #12 + \c]      @ u
        qmul    r4, r0, r6, r2, r3
        add     r1, r1, r4
        mov     r1, r1, asr #14
        str     r1, [r10, #\c]
        .endr
        sub     r10, r10, #CTX_BASIS + 24
        add     r0, r10, #CTX_BASIS     @ up = r x f
        ldmia   r0, {r0, r1, r2}
        add     r3, r10, #CTX_BASIS + 24
        ldmia   r3, {r3, r4, r5}
        bl      cross14
        add     r0, r10, #CTX_BASIS + 12
        stmia   r0, {r6, r7, r8}
        ldr     r0, [r12, #FL_W + 8]    @ the eye: u (cam_alt + up) - h back
        ldr     r1, =CAM_BACK_PER_CLEAR
        qmul    r0, r0, r1, r2, r3
        ldr     r6, =CAM_BACK
        add     r6, r6, r0, asr #14     @ back
        ldr     r8, [r12, #FL_LOWK]
        ldr     r0, =LOW_BACK           @ towards the low camera's
        sub     r0, r0, r6
        qmul    r0, r0, r8, r2, r3
        add     r6, r6, r0, asr #14
        ldr     r7, [r12, #FL_CAM_ALT]
        ldr     r0, =CAM_UP
        add     r7, r0, r7, asr #4      @ lift
        ldr     r0, =LOW_TOP - CAM_UP   @ towards the low camera's
        qmul    r0, r0, r8, r2, r3
        add     r7, r7, r0, asr #14
        ldr     r0, [r12, #FL_ALT]      @ the view: the camera's elevation above the ship
        sub     r0, r7, r0, asr #4      @ (flight_ref.view_step)
        mov     r0, r0, lsl #10
        ldr     r1, =VIEW_TAN0
        qmul    r1, r6, r1, r2, r3
        mov     r8, #0
        cmp     r0, r1
        bgt     7f
        ldr     r1, =VIEW_TAN1
        qmul    r1, r6, r1, r2, r3
        mov     r8, #1
        cmp     r0, r1
        movle   r8, #2
7:      str     r8, [r12, #FL_VIEW]
        add     r9, r12, #FL_HR
        .irp    c, 0, 4, 8
        ldr     r0, [r9, #12 + \c]      @ u
        qmul    r1, r0, r7, r2, r3
        ldr     r0, [r9, #\c]           @ h
        qmul    r4, r0, r6, r2, r3
        sub     r1, r1, r4
        mov     r1, r1, asr #14
        str     r1, [r10, #CTX_EYE + \c]
        .endr
        bl      vantage                 @ towards the vantage, by its share
        ldmfd   r13!, {r10, r12, pc}

        .ltorg

@ The camera (the context's eye and basis) blended towards the vantage by its
@ share, smoothstep of FL_VANTAGE (none with no FL_VM), as
@ flight_ref.vantage_pose. R10 -> the context, R12 -> the flight block.
@ Corrupts R0-R9.
        .equ    VW_K, 0                 @ vw: the share; u; w, then away; ed; the vantage's
        .equ    VW_U, 4                 @ eye; its forward; the up hint; scratch
        .equ    VW_A, 16
        .equ    VW_ED, 28
        .equ    VW_EV, 40
        .equ    VW_FV, 52
        .equ    VW_UP, 64
        .equ    VW_T, 76
vantage:
        stmfd   r13!, {r10, r12, r14}
        ldr     r0, [r12, #FL_VANTAGE]
        cmp     r0, #0
        ldmlefd r13!, {r10, r12, pc}
        ldr     r1, [r12, #FL_VM]
        ldr     r2, [r12, #FL_VM + 4]
        ldr     r3, [r12, #FL_VM + 8]
        orr     r1, r1, r2
        orrs    r1, r1, r3
        ldmeqfd r13!, {r10, r12, pc}
        qmul    r1, r0, r0, r2, r3      @ vk = 3 w^2 - 2 w^3
        mov     r1, r1, asr #14
        qmul    r2, r1, r0, r3, r4
        mov     r2, r2, asr #14
        add     r1, r1, r1, lsl #1
        subs    r1, r1, r2, lsl #1
        ldmlefd r13!, {r10, r12, pc}
        ldr     r9, =vw
        str     r1, [r9, #VW_K]
        .irp    c, 0, 4, 8              @ u, 1.14
        ldr     r0, [r12, #FL_U + \c]
        mov     r0, r0, asr #14
        str     r0, [r9, #VW_U + \c]
        .endr
        mov     r8, #0                  @ c = u . M
        .irp    c, 0, 4, 8
        ldr     r0, [r9, #VW_U + \c]
        ldr     r1, [r12, #FL_VM + \c]
        qmul    r0, r0, r1, r2, r3
        add     r8, r8, r0
        .endr
        mov     r8, r8, asr #14
        .irp    c, 0, 4, 8              @ w = u - c M
        ldr     r0, [r12, #FL_VM + \c]
        qmul    r0, r8, r0, r2, r3
        ldr     r1, [r9, #VW_U + \c]
        sub     r1, r1, r0, asr #14
        str     r1, [r9, #VW_A + \c]
        .endr
        add     r0, r9, #VW_A
        bl      v_len
        movs    r7, r0                  @ sin: |w|
        beq     1f
        add     r0, r9, #VW_A           @ away: w, unit
        mov     r1, r0
        bl      v_unit
        b       2f
1:      .irp    c, 0, 4, 8              @ (none: back along the heading)
        ldr     r0, [r12, #FL_H + \c]
        mov     r0, r0, asr #14
        rsb     r0, r0, #0
        str     r0, [r9, #VW_A + \c]
        .endr
2:      ldr     r0, =VANTAGE_BC         @ the vantage's angle: the ship's plus VANTAGE_BEHIND
        ldr     r1, =VANTAGE_BS
        qmul    r5, r8, r0, r2, r3      @ cos = c cb - s sb
        qmul    r4, r7, r1, r2, r3
        sub     r5, r5, r4
        mov     r5, r5, asr #14
        qmul    r6, r7, r0, r2, r3      @ sin = s cb + c sb
        qmul    r4, r8, r1, r2, r3
        add     r6, r6, r4
        mov     r6, r6, asr #14
        ldr     r7, =VANTAGE_R
        ldr     r8, =VANTAGE_LOOK
        .irp    c, 0, 4, 8              @ ed = M cos + away sin; its eye ed R; M LOOK - eye
        ldr     r0, [r12, #FL_VM + \c]
        qmul    r1, r0, r5, r2, r3
        ldr     r4, [r9, #VW_A + \c]
        qmul    r4, r4, r6, r2, r3
        add     r1, r1, r4
        mov     r1, r1, asr #14
        str     r1, [r9, #VW_ED + \c]
        qmul    r1, r1, r7, r2, r3
        mov     r1, r1, asr #14
        str     r1, [r9, #VW_EV + \c]
        qmul    r0, r0, r8, r2, r3
        rsb     r0, r1, r0, asr #14
        str     r0, [r9, #VW_FV + \c]
        .endr
        add     r0, r9, #VW_FV
        mov     r1, r0
        bl      v_unit
        ldr     r7, [r9, #VW_K]         @ the blend: k1 = 1 - vk
        rsb     r8, r7, #1 << 14
        .irp    c, 0, 4, 8              @ the eye; the forward; the up hint
        ldr     r0, [r10, #CTX_EYE + \c]
        qmul    r0, r0, r8, r2, r3
        ldr     r1, [r9, #VW_EV + \c]
        qmul    r1, r1, r7, r2, r3
        add     r0, r0, r1
        mov     r0, r0, asr #14
        str     r0, [r10, #CTX_EYE + \c]
        ldr     r0, [r10, #CTX_BASIS + 24 + \c]
        qmul    r0, r0, r8, r2, r3
        ldr     r1, [r9, #VW_FV + \c]
        qmul    r1, r1, r7, r2, r3
        add     r0, r0, r1
        mov     r0, r0, asr #14
        str     r0, [r9, #VW_T + \c]
        ldr     r0, [r9, #VW_U + \c]
        qmul    r0, r0, r8, r2, r3
        ldr     r1, [r9, #VW_ED + \c]
        qmul    r1, r1, r7, r2, r3
        add     r0, r0, r1
        mov     r0, r0, asr #14
        str     r0, [r9, #VW_UP + \c]
        .endr
        add     r0, r9, #VW_T           @ f, unit
        add     r1, r10, #CTX_BASIS + 24
        bl      v_unit
        add     r0, r10, #CTX_BASIS + 24 @ r = f x up hint, unit
        ldmia   r0, {r0, r1, r2}
        add     r3, r9, #VW_UP
        ldmia   r3, {r3, r4, r5}
        bl      cross14
        ldr     r9, =vw
        add     r0, r9, #VW_T
        stmia   r0, {r6, r7, r8}
        add     r1, r10, #CTX_BASIS
        bl      v_unit
        add     r0, r10, #CTX_BASIS     @ up = r x f
        ldmia   r0, {r0, r1, r2}
        add     r3, r10, #CTX_BASIS + 24
        ldmia   r3, {r3, r4, r5}
        bl      cross14
        add     r0, r10, #CTX_BASIS + 12
        stmia   r0, {r6, r7, r8}
        ldmfd   r13!, {r10, r12, pc}

@ R0 -> a vector (16-bit components) -> R0 = its length (isqrt of the sum of
@ squares). Corrupts R1-R4.
v_len:
        ldr     r1, [r0]
        qmul    r4, r1, r1, r2, r3
        ldr     r1, [r0, #4]
        qmul    r1, r1, r1, r2, r3
        add     r4, r4, r1
        ldr     r1, [r0, #8]
        qmul    r1, r1, r1, r2, r3
        add     r0, r4, r1
        mov     r1, #0                  @ isqrt (render.s's)
        mov     r2, #1 << 30
1:      cmp     r2, r0
        movhi   r2, r2, lsr #2
        bhi     1b
2:      cmp     r2, #0
        beq     3f
        add     r3, r1, r2
        cmp     r0, r3
        subhs   r0, r0, r3
        movhs   r1, r1, lsr #1
        addhs   r1, r1, r2
        movlo   r1, r1, lsr #1
        mov     r2, r2, lsr #2
        b       2b
3:      mov     r0, r1
        mov     pc, r14

@ R0 -> a vector, R1 -> where to: it as a unit vector, 1.14 (flight_ref.unit14:
@ each c << 14 over its length, truncated). Keeps R7-R12.
v_unit:
        stmfd   r13!, {r7, r8, r9, r14}
        mov     r7, r0
        mov     r8, r1
        bl      v_len
        mov     r1, r0
        mov     r9, #3
1:      ldr     r0, [r7], #4
        movs    r6, r0
        rsbmi   r0, r0, #0
        mov     r0, r0, lsl #14
        bl      udiv15
        cmp     r6, #0
        rsblt   r0, r0, #0
        str     r0, [r8], #4
        subs    r9, r9, #1
        bne     1b
        ldmfd   r13!, {r7, r8, r9, pc}
        .ltorg

        .align  2
vw:     .space  88
