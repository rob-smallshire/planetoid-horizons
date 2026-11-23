@ sprite.s: the ship's sprite, exactly as phgame.sprites.ship_sprite.
@
@ ship_sprite: R12 -> the flight block (flight.s), R10 = the renderer's
@ context (its eye and basis set by camera_pose), R11 = the quarter-squares
@ table, R9 -> a sprite list (a count word, then five words a sprite: left,
@ top, number, width, height). Appends the ship's sprite if it is wholly on
@ the screen below the scanner. Corrupts R0-R8.
@
@ The ship's point (its altitude along u) to camera space and projected
@ (render.s project); the sprite: (view * 3 + level, climbing or diving by
@ the climb rate) * 5 + the rotation nearest its bank (sprites.ship_sprite);
@ placed by its anchor.

        .include "sprite-tables.s"

        .equ    CTX_EYE, 4
        .equ    CTX_BASIS, 16
        .equ    FL_U, 0
        .equ    FL_H, 12
        .equ    FL_ALT, 24
        .equ    FL_BANK, 32
        .equ    FL_CLIMB, 36
        .equ    PLAYFIELD_TOP, 32

        .text
        .global ship_sprite, reticle_sprite

        .macro  qmul rd, ra, rb, t1, t2
        add     \t1, \ra, \rb
        sub     \t2, \ra, \rb
        ldr     \t1, [r11, \t1, lsl #2]
        ldr     \t2, [r11, \t2, lsl #2]
        sub     \rd, \t1, \t2
        .endm

ship_sprite:
        stmfd   r13!, {r9, r10, r12, r14}
        ldr     r4, [r12, #FL_ALT]      @ the ship's point, less the eye: R5 R6 R7
        mov     r4, r4, asr #4
        .irp    c, 0, 4, 8
        ldr     r0, [r12, #FL_U + \c]
        mov     r0, r0, asr #14
        qmul    r0, r0, r4, r1, r2
        mov     r0, r0, asr #14
        ldr     r1, [r10, #CTX_EYE + \c]
        sub     r0, r0, r1
        str     r0, [r13, #-4]!
        .endr
        ldmfd   r13!, {r5, r6, r7}      @ (pushed x, y, z: popped z, y, x)
        mov     r0, r5
        mov     r5, r7
        mov     r7, r0
        add     r8, r10, #CTX_BASIS     @ to camera space: three rows
        .irp    k, 0, 1, 2
        ldmia   r8!, {r0, r1, r2}
        qmul    r3, r0, r5, r4, r14
        qmul    r0, r1, r6, r4, r14
        add     r3, r3, r0
        qmul    r0, r2, r7, r4, r14
        add     r3, r3, r0
        mov     r3, r3, asr #14
        str     r3, [r13, #-4]!
        .endr
        ldmfd   r13!, {r5, r6, r7}      @ z, y, x
        mov     r0, r5
        mov     r5, r7
        mov     r7, r0
        cmp     r7, #0
        ble     9f                      @ behind the camera
        bl      project                 @ -> X16 Y16 iz
        mov     r4, #0                  @ the kind: climbing, diving or level (or landed)
        ldr     r0, [r12, #SHIP_FL_LANDED]
        cmp     r0, #0
        bne     1f
        ldr     r0, [r12, #FL_CLIMB]
        ldr     r1, =SHIP_CLIMBING
        cmp     r0, r1
        movgt   r4, #5
        cmn     r0, #SHIP_DIVING
        movlt   r4, #10
1:      ldr     r0, [r12, #SHIP_FL_VIEW] @ the view: 15 sprites each
        rsb     r0, r0, r0, lsl #4
        add     r4, r4, r0
        ldr     r0, [r12, #FL_BANK]     @ the rotation: 2 - round(2 bank)
        mov     r0, r0, lsl #1
        add     r0, r0, #1 << 13
        mov     r0, r0, asr #14
        rsb     r0, r0, #2
        cmp     r0, #0
        movlt   r0, #0
        cmp     r0, #4
        movgt   r0, #4
        add     r4, r4, r0              @ the sprite
        ldr     r0, =ship_sprite_sizes
        add     r0, r0, r4, lsl #4
        ldmia   r0, {r0, r1, r2, r3}    @ ax ay w h
        add     r5, r5, #8              @ its anchor, rounded to a pixel; its top left
        rsb     r5, r0, r5, asr #4
        add     r6, r6, #8
        rsb     r6, r1, r6, asr #4
        cmp     r5, #0                  @ wholly on the screen, below the scanner
        blt     9f
        add     r0, r5, r2
        cmp     r0, #160
        bgt     9f
        cmp     r6, #PLAYFIELD_TOP
        blt     9f
        add     r0, r6, r3
        cmp     r0, #256
        bgt     9f
        ldr     r0, [r9]                @ appended to the list
        add     r1, r0, #1
        str     r1, [r9]
        add     r0, r0, r0, lsl #2
        add     r0, r9, r0, lsl #2
        add     r0, r0, #4
        mov     r1, r4
        stmia   r0, {r5, r6}
        add     r0, r0, #8
        stmia   r0, {r1, r2, r3}
9:      ldmfd   r13!, {r9, r10, r12, pc}

        .ltorg

@ reticle_sprite: as ship_sprite, the aiming reticle (a trial): where the laser
@ would end, unstopped, LASER_LEN along the nose from the ship (game.s
@ fire_laser's start and direction, tilted with the climb), projected; appended
@ if wholly on the screen below the scanner (sprites.reticle_sprite).
@ Corrupts R0-R8.
reticle_sprite:
        stmfd   r13!, {r9, r10, r12, r14}
        mov     r8, #0                  @ the beam's tilt (game_ref.beam_tilt): f, the climb's share
        ldr     r0, [r12, #SHIP_FL_LANDED]
        cmp     r0, #0
        bne     rb_f
        ldr     r0, [r12, #FL_CLIMB]
        cmp     r0, #0
        blt     rb_down
        ldr     r1, =BEAM_KU
        qmul    r8, r0, r1, r2, r3
        mov     r8, r8, asr #11
        cmp     r8, #1 << 14
        movgt   r8, #1 << 14
        b       rb_f
rb_down:
        ldr     r1, =BEAM_KD
        qmul    r8, r0, r1, r2, r3
        mov     r8, r8, asr #10
        cmn     r8, #1 << 14
        ldrlt   r8, =-(1 << 14)
rb_f:   ldr     r1, =LASER_SIN          @ sin: LASER_SIN f; cos: 1 - sin^2 / 2
        qmul    r8, r8, r1, r2, r3
        mov     r8, r8, asr #14
        qmul    r7, r8, r8, r2, r3
        mov     r7, r7, asr #15
        rsb     r7, r7, #1 << 14
        ldr     r4, [r12, #FL_ALT]      @ its end, less the eye: R5 R6 R7
        mov     r4, r4, asr #4
        .irp    c, 0, 4, 8
        ldr     r0, [r12, #FL_U + \c]
        mov     r0, r0, asr #14         @ u
        qmul    r1, r0, r4, r2, r3      @ the start: u a
        mov     r1, r1, asr #14
        qmul    r0, r0, r8, r2, r3      @ the direction: h cos + u sin
        ldr     r5, [r12, #FL_H + \c]
        mov     r5, r5, asr #14
        qmul    r5, r5, r7, r2, r3
        add     r0, r0, r5
        mov     r0, r0, asr #14
        ldr     r6, =LASER_LEN          @ the end: the start + the direction LASER_LEN
        qmul    r0, r0, r6, r2, r3
        add     r1, r1, r0, asr #14
        ldr     r0, [r10, #CTX_EYE + \c]
        sub     r0, r1, r0
        str     r0, [r13, #-4]!
        .endr
        ldmfd   r13!, {r5, r6, r7}      @ (pushed x, y, z: popped z, y, x)
        mov     r0, r5
        mov     r5, r7
        mov     r7, r0
        add     r8, r10, #CTX_BASIS     @ to camera space: three rows
        .irp    k, 0, 1, 2
        ldmia   r8!, {r0, r1, r2}
        qmul    r3, r0, r5, r4, r14
        qmul    r0, r1, r6, r4, r14
        add     r3, r3, r0
        qmul    r0, r2, r7, r4, r14
        add     r3, r3, r0
        mov     r3, r3, asr #14
        str     r3, [r13, #-4]!
        .endr
        ldmfd   r13!, {r5, r6, r7}      @ z, y, x
        mov     r0, r5
        mov     r5, r7
        mov     r7, r0
        cmp     r7, #0
        ble     9f                      @ behind the camera
        bl      project                 @ -> X16 Y16 iz
        mov     r4, #RETICLE_SPRITE
        ldr     r0, =ship_sprite_sizes + RETICLE_SPRITE * 16
        ldmia   r0, {r0, r1, r2, r3}    @ ax ay w h
        add     r5, r5, #8              @ its anchor, rounded to a pixel; its top left
        rsb     r5, r0, r5, asr #4
        add     r6, r6, #8
        rsb     r6, r1, r6, asr #4
        cmp     r5, #0                  @ wholly on the screen, below the scanner
        blt     9f
        add     r0, r5, r2
        cmp     r0, #160
        bgt     9f
        cmp     r6, #PLAYFIELD_TOP
        blt     9f
        add     r0, r6, r3
        cmp     r0, #256
        bgt     9f
        ldr     r0, [r9]                @ appended to the list
        add     r1, r0, #1
        str     r1, [r9]
        add     r0, r0, r0, lsl #2
        add     r0, r9, r0, lsl #2
        add     r0, r0, #4
        mov     r1, r4
        stmia   r0, {r5, r6}
        add     r0, r0, #8
        stmia   r0, {r1, r2, r3}
9:      ldmfd   r13!, {r9, r10, r12, pc}

        .ltorg
