@ game.s: the game's frame, exactly as phgame.game_ref.game_frame: the ship's
@ collisions, deaths and returns; spawning raiders from the motherships; each
@ raider seeking a human, taking it and carrying it to a mothership, or
@ patrolling, and colliding with the ship; falling humans; the particles.
@
@ game_frame: R12 -> the game's block (game_ref.BLOCK), R1 -> the radial
@ index (radial.s), R2 -> the flight block (flight.s; 0: no ship), R11 = the
@ quarter-squares table. Corrupts R0-R9.

        .include "game-tables.s"

        .equ    R_STATE, 0              @ a raider (game_ref.RAIDER_WORDS)
        .equ    R_D, 4
        .equ    R_ALT, 16
        .equ    R_TARGET, 20
        .equ    R_CARRY, 24
        .equ    R_PHASE, 28
        .equ    R_GROUND, 32
        .equ    R_WANDER, 36
        .equ    P_LIFE, 24              @ a particle: x y z, vx vy vz, life, colour
        .equ    P_COLOUR, 28
        .equ    FREE, 0
        .equ    SEEK, 1
        .equ    ABDUCT, 2
        .equ    PATROL, 3
        .equ    SHIP_BYTES, 28          @ g_ships: direction, dock, dock height
        .equ    S_DOCK, 12
        .equ    S_DOCKALT, 24
        .equ    BURST_BYTES, 12         @ g_bursts: count, speed, 4 colours
        .equ    FL_U, 0                 @ the flight block (flight_ref.BLOCK)
        .equ    FL_H, 12
        .equ    FL_KEYS, 52
        .equ    FL_ALT, 24
        .equ    FL_SPEED, 28
        .equ    FL_CLIMB, 36
        .equ    FL_CAM_ALT, 40
        .equ    FL_GROUND, 56

        .equ    GV_BLOB, 0              @ the working variables (gv)
        .equ    GV_K, 4
        .equ    GV_REC, 8
        .equ    GV_CRUISE, 12
        .equ    GV_FLIGHT, 16
        .equ    GV_BURST, 20
        .equ    GV_N, 24
        .equ    GV_C, 28
        .equ    GV_LEN, 32              @ the laser: its length, then (in lv) its vectors
        .equ    GV_BEST, 36
        .equ    GV_BESTT, 40
        .equ    GV_I, 44
        .equ    GV_LO, 48
        .equ    GV_HI, 52
        .equ    ONE, 1 << 27

        .text
        .global game_frame, g_ships, g_bob

@ The frame's sound n (game_ref.SND_*): its bit set in G_SOUNDS. R12 -> the game's block;
@ no register or flag changed.
        .macro  sound n
        stmfd   r13!, {r0}
        ldr     r0, [r12, #G_SOUNDS]
        orr     r0, r0, #1 << \n
        str     r0, [r12, #G_SOUNDS]
        ldmfd   r13!, {r0}
        .endm

        .macro  qmul rd, ra, rb, t1, t2
        add     \t1, \ra, \rb
        sub     \t2, \ra, \rb
        ldr     \t1, [r11, \t1, lsl #2]
        ldr     \t2, [r11, \t2, lsl #2]
        sub     \rd, \t1, \t2
        .endm

@ rd = (the vector at pa) . (the vector at pb), 2.28; t1-t4 scratch, all distinct.
        .macro  dot28 rd, pa, pb, t1, t2, t3, t4
        ldr     \t3, [\pa]
        ldr     \t4, [\pb]
        qmul    \rd, \t3, \t4, \t1, \t2
        ldr     \t3, [\pa, #4]
        ldr     \t4, [\pb, #4]
        qmul    \t3, \t3, \t4, \t1, \t2
        add     \rd, \rd, \t3
        ldr     \t3, [\pa, #8]
        ldr     \t4, [\pb, #8]
        qmul    \t3, \t3, \t4, \t1, \t2
        add     \rd, \rd, \t3
        .endm

@ rd -> human ri's direction (in the block).
        .macro  human_dir rd, ri
        add     \rd, r12, #G_HD
        add     \rd, \rd, \ri, lsl #3
        add     \rd, \rd, \ri, lsl #2
        .endm

game_frame:
        stmfd   r13!, {r10, r12, r14}
        ldr     r0, =gv
        str     r1, [r0, #GV_BLOB]
        str     r2, [r0, #GV_FLIGHT]
        ldr     r0, [r12, #G_FRAME]
        add     r0, r0, #1
        str     r0, [r12, #G_FRAME]
        cmp     r0, #1                  @ the frame's sounds: none yet, but the game's start
        moveq   r1, #1 << SND_START
        movne   r1, #0
        str     r1, [r12, #G_SOUNDS]
        ldr     r0, [r12, #G_FRAME3]
        add     r0, r0, #1
        cmp     r0, #GROUND_EVERY
        movhs   r0, #0
        str     r0, [r12, #G_FRAME3]
        ldr     r0, =gv                 @ the HUD: shown or hidden on H's press
        ldr     r0, [r0, #GV_FLIGHT]
        cmp     r0, #0
        ldrne   r0, [r0, #FL_KEYS]
        ldr     r1, [r12, #G_PREV_KEYS]
        str     r0, [r12, #G_PREV_KEYS]
        tst     r0, #KEY_HUD
        beq     1f
        tst     r1, #KEY_HUD
        bne     1f
        ldr     r0, [r12, #G_HUD]
        eor     r0, r0, #1
        str     r0, [r12, #G_HUD]
1:      add     r0, r12, #G_POPUPS      @ the score popups age
        mov     r1, #MAX_POPUPS
3:      ldr     r2, [r0, #16]
        subs    r2, r2, #1
        strge   r2, [r0, #16]
        add     r0, r0, #POPUP_BYTES
        subs    r1, r1, #1
        bne     3b
        ldr     r0, =gv                 @ the ship
        ldr     r0, [r0, #GV_FLIGHT]
        cmp     r0, #0
        blne    ship_frame
        mov     r9, #0                  @ each mothership: its next raider due?
s_loop: add     r1, r12, #G_SPAWN
        ldr     r0, [r1, r9, lsl #2]
        subs    r0, r0, #1
        str     r0, [r1, r9, lsl #2]
        bgt     s_next
        bl      alive
        cmp     r0, #MAX_RAIDERS
        bhs     s_next
        mov     r0, r9
        bl      spawn
        mov     r0, #SPAWN_LO
        mov     r1, #SPAWN_SPAN
        bl      rand_range
        add     r1, r12, #G_SPAWN
        str     r0, [r1, r9, lsl #2]
s_next: add     r9, r9, #1
        cmp     r9, #NSHIPS
        blo     s_loop
        mov     r8, #0                  @ each raider in turn
r_loop: add     r9, r12, #G_RAIDERS
        mov     r0, #RAIDER_BYTES
        qmul    r0, r0, r8, r1, r2
        add     r9, r9, r0
        ldr     r0, [r9, #R_STATE]
        cmp     r0, #FREE
        beq     r_next
        ldr     r0, =gv
        str     r8, [r0, #GV_K]
        str     r9, [r0, #GV_REC]
        bl      raider_frame
        bl      raider_hits_ship
        ldr     r0, =gv
        ldr     r8, [r0, #GV_K]
r_next: add     r8, r8, #1
        cmp     r8, #MAX_RAIDERS
        blo     r_loop
        bl      beams_frame             @ the laser's beams in flight
        mov     r8, #0                  @ the humans: in the tractor beam, falling, cargo
h_loop: add     r0, r12, #G_HUMANS
        ldr     r0, [r0, r8, lsl #2]
        cmp     r0, #TRACTOR
        bne     1f
        mov     r0, r8
        bl      human_reeled
        b       h_next
1:      cmp     r0, #FALLING
        bne     2f
        mov     r0, r8
        bl      tractor_takes           @ caught by the beam?
        beq     h_next
        mov     r0, r8
        bl      human_falls
        b       h_next
2:      cmp     r0, #CARGO
        bne     h_next
        ldr     r9, =gv
        ldr     r9, [r9, #GV_FLIGHT]
        cmp     r9, #0
        beq     h_next
        human_dir r1, r8                @ under the ship
        .irp    c, 0, 4, 8
        ldr     r0, [r9, #FL_U + \c]
        mov     r0, r0, asr #14
        str     r0, [r1, #\c]
        .endr
        ldr     r0, [r9, #FL_ALT]
        ldr     r1, =CARGO_BELOW
        sub     r0, r0, r1
        add     r1, r12, #G_HR
        str     r0, [r1, r8, lsl #2]
h_next: add     r8, r8, #1
        cmp     r8, #NHUMANS
        blo     h_loop
        add     r0, r12, #G_PARTICLES   @ the particles
        mov     r8, #MAX_PARTICLES
1:      ldr     r1, [r0, #P_LIFE]
        cmp     r1, #0
        beq     2f
        sub     r1, r1, #1
        str     r1, [r0, #P_LIFE]
        ldmia   r0, {r1-r6}
        add     r1, r1, r4
        add     r2, r2, r5
        add     r3, r3, r6
        stmia   r0, {r1-r3}
2:      add     r0, r0, #PARTICLE_BYTES
        subs    r8, r8, #1
        bne     1b
        mov     r0, #0                  @ the ship shown: flying, and not invulnerable
        bl      flying                  @ or in the shown half of its blink
        bne     3f
        ldr     r1, [r12, #G_INVULN]
        cmp     r1, #0
        moveq   r0, #1
        beq     3f
        ldr     r1, [r12, #G_FRAME]
        tst     r1, #2
        moveq   r0, #1
3:      ldr     r1, [r12, #G_DEAD]      @ or flashing as it dies
        cmp     r1, #SHRAP_START
        movgt   r0, #1
        str     r0, [r12, #G_SHOWN]
        ldmfd   r13!, {r10, r12, pc}
        .ltorg

@ -> EQ if the ship is flying (not dead, lives left), else NE. Corrupts R1.
flying:
        ldr     r1, [r12, #G_DEAD]
        cmp     r1, #0
        movne   pc, r14                 @ dead: NE
        ldr     r1, [r12, #G_LIVES]
        cmp     r1, #0
        moveq   r1, #1                  @ no lives: NE
        movne   r1, #0
        cmp     r1, #0
        mov     pc, r14

@ R0 -> the flight block: the ship's frame, as game_ref.ship_frame. Corrupts R0-R9.
ship_frame:
        stmfd   r13!, {r14}
        mov     r9, r0
        ldr     r1, [r12, #G_COOL]      @ the laser's timers
        subs    r1, r1, #1
        strge   r1, [r12, #G_COOL]
        ldr     r1, [r12, #G_DEAD]
        cmp     r1, #0
        beq     2f
        subs    r1, r1, #1              @ dead: its return
        str     r1, [r12, #G_DEAD]
        cmp     r1, #SHRAP_START        @ (the ship bursts: its sound)
        bne     sf_noburst
        sound   SND_SHIP
sf_noburst:
        cmp     r1, #0
        ldmnefd r13!, {pc}
        ldr     r0, [r12, #G_LIVES]
        cmp     r0, #0
        ldmeqfd r13!, {pc}
        ldr     r0, [r9, #FL_GROUND]    @ at max(RESPAWN_ALT, the ground + RESPAWN_CLEAR),
        mov     r0, r0, lsl #4          @ stopped, invulnerable
        ldr     r1, =RESPAWN_CLEAR
        add     r0, r0, r1
        ldr     r1, =RESPAWN_ALT
        cmp     r0, r1
        movlt   r0, r1
        str     r0, [r9, #FL_ALT]
        str     r0, [r9, #FL_CAM_ALT]
        mov     r0, #0
        str     r0, [r9, #FL_SPEED]
        str     r0, [r9, #FL_CLIMB]
        str     r0, [r9, #FL_AIM]
        mov     r0, #INVULN_FRAMES
        str     r0, [r12, #G_INVULN]
        ldmfd   r13!, {pc}
2:      ldr     r0, [r12, #G_LIVES]
        cmp     r0, #0
        ldmeqfd r13!, {pc}
        ldr     r0, [r12, #G_INVULN]
        subs    r0, r0, #1
        movlt   r0, #0
        str     r0, [r12, #G_INVULN]
        ldr     r0, [r9, #FL_KEYS]      @ fire, if the laser is ready
        tst     r0, #KEY_FIRE
        beq     3f
        ldr     r0, [r12, #G_COOL]
        cmp     r0, #0
        bne     3f
        stmfd   r13!, {r9}
        bl      fire_laser
        ldmfd   r13!, {r9}
        cmp     r0, #0                  @ (fired: none free, not)
        movne   r0, #LASER_COOL
        strne   r0, [r12, #G_COOL]
        beq     sf_nofire
        sound   SND_LASER
sf_nofire:
3:      ldr     r0, [r12, #G_INVULN]
        cmp     r0, #0
        ldmnefd r13!, {pc}
        ldr     r0, [r9, #FL_GROUND]    @ below the ground: destroyed
        ldr     r1, [r9, #FL_ALT]
        cmp     r1, r0, lsl #4
        bge     4f
        bl      kill_ship
        ldmfd   r13!, {pc}
4:      ldr     r2, [r12, #G_CARGO]     @ with cargo, low: delivered
        cmp     r2, #0
        ldmltfd r13!, {pc}
        sub     r1, r1, r0, lsl #4
        ldr     r3, =DELIVER
        cmp     r1, r3
        ldmgefd r13!, {pc}
        mvn     r3, #0
        str     r3, [r12, #G_CARGO]
        add     r3, r12, #G_HUMANS
        mov     r1, #MOVED
        str     r1, [r3, r2, lsl #2]
        human_dir r3, r2                @ set down beneath the ship
        .irp    c, 0, 4, 8
        ldr     r1, [r9, #FL_U + \c]
        mov     r1, r1, asr #14
        str     r1, [r3, #\c]
        .endr
        add     r1, r12, #G_HR
        mov     r4, r0, lsl #4
        str     r4, [r1, r2, lsl #2]
        ldr     r1, [r12, #G_SCORE]
        add     r1, r1, #SCORE_DELIVERED
        str     r1, [r12, #G_SCORE]
        ldr     r1, [r12, #G_SAVED]
        add     r1, r1, #1
        str     r1, [r12, #G_SAVED]
        sound   SND_LANDED
        stmfd   r13!, {r0, r3}          @ its 500
        mov     r0, r2
        mov     r1, #P500
        bl      popup
        ldmfd   r13!, {r0, r3}
        .irp    c, 0, 4, 8              @ its burst on the ground
        ldr     r1, [r3, #\c]
        qmul    r1, r1, r0, r4, r5
        mov     r1, r1, asr #14
        .if     \c == 0
        mov     r6, r1
        .elseif \c == 4
        mov     r7, r1
        .else
        mov     r8, r1
        .endif
        .endr
        mov     r4, r6
        mov     r5, r7
        mov     r6, r8
        ldr     r0, =g_bursts + 3 * BURST_BYTES
        bl      explode_at
        ldmfd   r13!, {pc}


@ R9 -> the flight block: a beam fired into a free slot, as game_ref.fire_laser:
@ from the ship LASER_LEN straight along its nose (the heading, tilted up or
@ down with the nose-up and nose-down sprites: flight_ref.ship_pitch), as long
@ as the terrain lets it be (LASER_SAMPLES inside tests, then LASER_REFINE
@ halvings); beams_frame runs it out. -> R0 = 1 if fired, 0 if no slot was
@ free. Corrupts R0-R10.
        .equ    B_LEN, 24               @ a beam: origin, direction (1.14), length, head,
        .equ    B_HEAD, 28              @ tail, live (game_ref.BEAM_WORDS)
        .equ    B_TAIL, 32
        .equ    B_LIVE, 36
fire_laser:
        stmfd   r13!, {r14}
        add     r0, r12, #G_BEAMS       @ a free slot (none: not fired)
        mov     r1, #MAX_BEAMS
fl_scan:
        ldr     r2, [r0, #B_LIVE]
        cmp     r2, #0
        beq     fl_free
        add     r0, r0, #BEAM_BYTES
        subs    r1, r1, #1
        bne     fl_scan
        mov     r0, #0
        ldmfd   r13!, {pc}
fl_free:
        ldr     r1, =gv
        str     r0, [r1, #GV_LEN]       @ (the slot)
        ldr     r10, =lv                @ lv: u, h, start, d, -, unit (3 words each)
        .irp    c, 0, 4, 8
        ldr     r0, [r9, #FL_U + \c]
        mov     r0, r0, asr #14
        str     r0, [r10, #\c]
        ldr     r0, [r9, #FL_H + \c]
        mov     r0, r0, asr #14
        str     r0, [r10, #12 + \c]
        .endr
        ldr     r8, [r9, #FL_AIM]       @ its tilt: sin LASER_SIN aim - LASER_BIAS, cos 1 - sin^2 / 2
        ldr     r1, =LASER_SIN
        qmul    r8, r8, r1, r2, r3
        mov     r8, r8, asr #14
        ldr     r1, =LASER_BIAS
        sub     r8, r8, r1
        qmul    r7, r8, r8, r2, r3
        mov     r7, r7, asr #15
        rsb     r7, r7, #1 << 14
        ldr     r0, [r9, #FL_ALT]
        mov     r6, r0, asr #4          @ a, world units
        mov     r5, #0
1:      ldr     r0, [r10, r5]           @ start = u a; d = (h cos + u sin) LASER_LEN
        qmul    r1, r0, r6, r2, r3
        mov     r1, r1, asr #14
        add     r4, r10, r5
        str     r1, [r4, #24]
        qmul    r0, r0, r8, r2, r3
        ldr     r2, [r4, #12]
        qmul    r2, r2, r7, r3, r4
        add     r0, r0, r2
        mov     r0, r0, asr #14         @ the direction, 1.14
        add     r4, r10, r5
        str     r0, [r4, #60]
        ldr     r2, =LASER_LEN
        qmul    r0, r0, r2, r3, r4
        mov     r0, r0, asr #14
        add     r4, r10, r5
        str     r0, [r4, #36]           @ d
        add     r5, r5, #4
        cmp     r5, #12
        blo     1b
        mov     r0, #0                  @ along it: the first point inside the terrain
        ldr     r1, =gv
        str     r0, [r1, #GV_LO]
        str     r0, [r1, #GV_I]
2:      ldr     r1, =gv
        ldr     r0, [r1, #GV_I]
        cmp     r0, #LASER_SAMPLES
        bhs     l_whole
        add     r2, r0, #1
        str     r2, [r1, #GV_I]
        ldr     r2, =g_lsamp
        ldr     r0, [r2, r0, lsl #2]    @ t, 0.12
        str     r0, [r1, #GV_HI]
        bl      beam_inside
        ldr     r1, =gv
        ldrne   r0, [r1, #GV_HI]        @ outside: on
        strne   r0, [r1, #GV_LO]
        bne     2b
        mov     r8, #LASER_REFINE       @ inside: halvings between the last outside and it
3:      ldr     r1, =gv
        ldr     r0, [r1, #GV_LO]
        ldr     r2, [r1, #GV_HI]
        add     r0, r0, r2
        mov     r0, r0, asr #1
        stmfd   r13!, {r0, r8}
        bl      beam_inside
        ldmfd   r13!, {r0, r8}
        ldr     r1, =gv
        streq   r0, [r1, #GV_HI]
        strne   r0, [r1, #GV_LO]
        subs    r8, r8, #1
        bne     3b
        ldr     r0, [r1, #GV_HI]        @ its length: to there
        b       l_store
l_whole:
        ldr     r0, =LASER_LEN          @ its length: all of it (LASER_LEN: 1 << 12, so t is length)
l_store:
        ldr     r1, =gv
        ldr     r9, [r1, #GV_LEN]
        ldr     r10, =lv
        add     r1, r10, #24            @ origin
        ldmia   r1, {r2, r3, r4}
        stmia   r9, {r2, r3, r4}
        add     r1, r10, #60            @ direction
        ldmia   r1, {r2, r3, r4}
        add     r1, r9, #12
        stmia   r1, {r2, r3, r4}
        str     r0, [r9, #B_LEN]
        mov     r0, #0
        str     r0, [r9, #B_HEAD]
        str     r0, [r9, #B_TAIL]
        mov     r0, #1
        str     r0, [r9, #B_LIVE]
        ldmfd   r13!, {pc}

@ Each beam in flight, as game_ref.beams_frame: freed once its head has reached
@ its end; else its head runs out HEAD_STEP (to its end at most) and its tail
@ TAIL_STEP behind it; the nearest raider within reach of the head's new
@ stretch is destroyed, and the beam ends at it. Corrupts R0-R10.
beams_frame:
        stmfd   r13!, {r14}
        add     r10, r12, #G_BEAMS
        mov     r0, #MAX_BEAMS
        ldr     r1, =gv
        str     r0, [r1, #GV_I]
bf_loop:
        ldr     r0, =gv
        str     r10, [r0, #GV_HI]       @ (the slot)
        ldr     r0, [r10, #B_LIVE]
        cmp     r0, #0
        beq     bf_next
        ldr     r1, [r10, #B_HEAD]
        ldr     r2, [r10, #B_LEN]
        cmp     r1, r2
        movge   r0, #0
        strge   r0, [r10, #B_LIVE]
        bge     bf_next
        ldr     r0, =gv
        str     r1, [r0, #GV_LO]        @ the head was
        str     r10, [r0, #GV_LEN]      @ (the beam)
        add     r1, r1, #HEAD_STEP
        cmp     r1, r2
        movgt   r1, r2
        str     r1, [r10, #B_HEAD]
        ldr     r3, [r10, #B_TAIL]
        add     r3, r3, #TAIL_STEP
        cmp     r3, r1
        movgt   r3, r1
        str     r3, [r10, #B_TAIL]
        mvn     r1, #0
        str     r1, [r0, #GV_BEST]
        mov     r8, #0
bf_r:   add     r9, r12, #G_RAIDERS     @ each raider about
        mov     r0, #RAIDER_BYTES
        qmul    r0, r0, r8, r1, r2
        add     r9, r9, r0
        ldr     r0, [r9, #R_STATE]
        cmp     r0, #FREE
        beq     bf_rn
        bl      game_position           @ off = it - the origin
        ldr     r1, =gv
        ldr     r10, [r1, #GV_LEN]
        ldmia   r10, {r0, r1, r2}
        sub     r4, r4, r0
        sub     r5, r5, r1
        sub     r6, r6, r2
        ldr     r0, =lw
        stmia   r0, {r4, r5, r6}
        add     r1, r10, #12
        dot28   r7, r0, r1, r2, r3, r4, r5 @ t = off . direction >> 14
        mov     r7, r7, asr #14
        ldr     r2, =gv
        ldr     r3, [r2, #GV_LO]        @ within the head's new stretch?
        cmp     r7, r3
        blt     bf_rn
        ldr     r3, [r10, #B_HEAD]
        cmp     r7, r3
        bgt     bf_rn
        ldr     r0, =lw                 @ miss = off - direction t >> 14
        add     r1, r10, #12
        mov     r6, #0
1:      ldr     r2, [r1, r6]
        qmul    r2, r2, r7, r3, r4
        ldr     r3, [r0, r6]
        sub     r3, r3, r2, asr #14
        str     r3, [r0, r6]
        add     r6, r6, #4
        cmp     r6, #12
        blo     1b
        dot28   r2, r0, r0, r3, r4, r5, r6
        ldr     r3, =LASER_HIT2
        cmp     r2, r3
        bge     bf_rn
        ldr     r1, =gv                 @ the nearest so far?
        ldr     r0, [r1, #GV_BEST]
        cmp     r0, #0
        blt     2f
        ldr     r0, [r1, #GV_BESTT]
        cmp     r7, r0
        bge     bf_rn
2:      str     r9, [r1, #GV_BEST]
        str     r7, [r1, #GV_BESTT]
bf_rn:  add     r8, r8, #1
        cmp     r8, #MAX_RAIDERS
        blo     bf_r
        ldr     r1, =gv
        ldr     r9, [r1, #GV_BEST]
        cmp     r9, #0
        blt     bf_next
        bl      kill_raider             @ destroyed; the beam ends at it
        ldr     r1, =gv
        ldr     r10, [r1, #GV_LEN]
        ldr     r7, [r1, #GV_BESTT]
        str     r7, [r10, #B_LEN]
        str     r7, [r10, #B_HEAD]
        ldr     r0, [r10, #B_TAIL]
        cmp     r0, r7
        movgt   r0, r7
        str     r0, [r10, #B_TAIL]
bf_next:
        ldr     r1, =gv
        ldr     r10, [r1, #GV_HI]
        add     r10, r10, #BEAM_BYTES
        ldr     r0, [r1, #GV_I]
        subs    r0, r0, #1
        str     r0, [r1, #GV_I]
        bne     bf_loop
        ldmfd   r13!, {pc}

@ R0 = t (0.12) -> R4 R5 R6 = start + (d t >> 12), world units. Corrupts R0-R3, R7.
beam_point:
        ldr     r7, =lv
        .irp    c, 0, 4, 8
        ldr     r1, [r7, #36 + \c]
        qmul    r1, r1, r0, r2, r3
        ldr     r2, [r7, #24 + \c]
        .if     \c == 0
        add     r4, r2, r1, asr #12
        .elseif \c == 4
        add     r5, r2, r1, asr #12
        .else
        add     r6, r2, r1, asr #12
        .endif
        .endr
        mov     pc, r14

@ R0 = t (0.12): EQ if the beam's point there is inside the terrain, else NE.
@ Corrupts R0-R10.
beam_inside:
        stmfd   r13!, {r14}
        bl      beam_point
        bl      inside_terrain
        ldmfd   r13!, {pc}

@ R4 R5 R6 = a point (world units): EQ if inside the terrain (game_ref.
@ inside_terrain: beneath every core plane of its cell, or inside one of its
@ pyramids), else NE. Corrupts R0-R10.
inside_terrain:
        stmfd   r13!, {r12, r14}
        ldr     r12, =gv
        ldr     r12, [r12, #GV_BLOB]
        bl      radial_cell             @ R7 = the cell's word, R8 -> its entries
        mov     r9, r7, lsr #3
        and     r9, r9, #15             @ the core: beneath every candidate plane?
1:      subs    r9, r9, #1
        blt     it_in
        ldr     r0, [r8], #4
        add     r0, r12, r0
        bl      plane_at
        cmp     r1, #ONE
        blt     1b
        add     r8, r8, r9, lsl #2      @ (past the core's other entries)
        and     r9, r7, #7              @ the pyramids
2:      subs    r9, r9, #1
        blt     it_out
        ldr     r10, [r8], #4
        add     r10, r12, r10
        mov     r7, #4                  @ within its walls
3:      mov     r0, r10
        bl      plane_at
        cmp     r1, #0
        ble     2b
        add     r10, r10, #12
        subs    r7, r7, #1
        bne     3b
        mov     r7, #4                  @ beneath its gauges
4:      mov     r0, r10
        bl      plane_at
        cmp     r1, #ONE
        bge     2b
        add     r10, r10, #12
        subs    r7, r7, #1
        bne     4b
it_in:  cmp     r0, r0
        ldmfd   r13!, {r12, pc}
it_out: movs    r0, #1
        ldmfd   r13!, {r12, pc}

@ R0 -> a plane (1.14), R4 R5 R6 = a point -> R1 = their dot product. Corrupts R2, R3.
plane_at:
        stmfd   r13!, {r0, r14}
        ldr     r14, [r0]
        qmul    r1, r14, r4, r2, r3
        ldr     r14, [r0, #4]
        qmul    r14, r14, r5, r2, r3
        add     r1, r1, r14
        ldr     r14, [r0, #8]
        qmul    r14, r14, r6, r2, r3
        add     r1, r1, r14
        ldmfd   r13!, {r0, pc}
        .ltorg

@ R9 -> the flight block -> R4 R5 R6 = where the ship is, world units. Corrupts R0-R3.
ship_point:
        ldr     r0, [r9, #FL_ALT]
        mov     r0, r0, asr #4
        .irp    c, 0, 4, 8
        ldr     r1, [r9, #FL_U + \c]
        mov     r1, r1, asr #14
        qmul    r1, r1, r0, r2, r3
        .if     \c == 0
        mov     r4, r1, asr #14
        .elseif \c == 4
        mov     r5, r1, asr #14
        .else
        mov     r6, r1, asr #14
        .endif
        .endr
        mov     pc, r14

@ R9 -> the flight block: the ship destroyed: its death begins, its shrapnel's
@ velocities made (game_ref.kill_ship). Corrupts R0-R8.
kill_ship:
        stmfd   r13!, {r14}
        stmfd   r13!, {r9}
        bl      ship_point
        add     r0, r12, #G_SHRAP_AT    @ the shrapnel: from where it is,
        stmia   r0, {r4, r5, r6}
        add     r8, r12, #G_SHRAP       @ each block's velocity, as Planetoid's
        mov     r7, #NSHRAP
1:      bl      rand
        mov     r1, r0, lsr #28         @ across: (2-9) 8, either way
        and     r1, r1, #7
        add     r1, r1, #2
        mov     r1, r1, lsl #3
        tst     r0, #1 << 27
        rsbne   r1, r1, #0
        mov     r2, r0, lsr #21         @ up or down: (10-73) 8
        and     r2, r2, #63
        add     r2, r2, #10
        mov     r2, r2, lsl #3
        tst     r0, #1 << 20
        rsbne   r2, r2, #0
        stmia   r8!, {r1, r2}
        subs    r7, r7, #1
        bne     1b
        mov     r0, #DEAD_FRAMES
        str     r0, [r12, #G_DEAD]
        ldr     r0, [r12, #G_LIVES]
        sub     r0, r0, #1
        str     r0, [r12, #G_LIVES]
        ldmfd   r13!, {r9}
        ldr     r2, [r12, #G_CARGO]     @ its cargo falls
        cmp     r2, #0
        ldmltfd r13!, {pc}
        mvn     r0, #0
        str     r0, [r12, #G_CARGO]
        add     r0, r12, #G_HUMANS
        mov     r1, #FALLING
        str     r1, [r0, r2, lsl #2]
        human_dir r3, r2
        .irp    c, 0, 4, 8
        ldr     r1, [r9, #FL_U + \c]
        mov     r1, r1, asr #14
        str     r1, [r3, #\c]
        .endr
        ldr     r0, [r9, #FL_ALT]
        add     r1, r12, #G_HR
        str     r0, [r1, r2, lsl #2]
        add     r1, r12, #G_HDROP
        str     r0, [r1, r2, lsl #2]
        add     r1, r12, #G_HV
        mov     r0, #0
        str     r0, [r1, r2, lsl #2]
        ldmfd   r13!, {pc}

@ GV_REC -> a raider: if it is still about and the ship flies, not invulnerable,
@ within reach of it: both destroyed. Corrupts R0-R9.
raider_hits_ship:
        stmfd   r13!, {r14}
        ldr     r9, =gv
        ldr     r9, [r9, #GV_REC]
        ldr     r0, [r9, #R_STATE]
        cmp     r0, #FREE
        ldmeqfd r13!, {pc}
        ldr     r0, =gv
        ldr     r0, [r0, #GV_FLIGHT]
        cmp     r0, #0
        ldmeqfd r13!, {pc}
        bl      flying
        ldmnefd r13!, {pc}
        ldr     r0, [r12, #G_INVULN]
        cmp     r0, #0
        ldmnefd r13!, {pc}
        bl      game_position           @ the raider, less the ship
        stmfd   r13!, {r4, r5, r6}
        ldr     r9, =gv
        ldr     r9, [r9, #GV_FLIGHT]
        bl      ship_point
        ldmfd   r13!, {r0, r1, r2}
        sub     r4, r0, r4
        sub     r5, r1, r5
        sub     r6, r2, r6
        qmul    r0, r4, r4, r1, r2
        qmul    r1, r5, r5, r2, r3
        add     r0, r0, r1
        qmul    r1, r6, r6, r2, r3
        add     r0, r0, r1
        ldr     r1, =SHIP_HIT2
        cmp     r0, r1
        ldmgefd r13!, {pc}
        ldr     r9, =gv
        ldr     r9, [r9, #GV_REC]
        bl      kill_raider
        ldr     r9, =gv
        ldr     r9, [r9, #GV_FLIGHT]
        bl      kill_ship
        ldmfd   r13!, {pc}

@ R9 -> a raider: destroyed, scoring; its captive falls. Corrupts R0-R8.
kill_raider:
        stmfd   r13!, {r9, r14}
        sound   SND_HIT
        sound   SND_EXPLODE
        bl      game_position
        ldr     r0, =g_bursts + BURST_BYTES @ the raider's burst
        bl      explode_at
        ldmfd   r13!, {r9}
        ldr     r0, [r12, #G_SCORE]
        add     r0, r0, #SCORE_RAIDER
        str     r0, [r12, #G_SCORE]
        ldr     r0, [r9, #R_CARRY]
        cmp     r0, #0
        blt     1f
        add     r1, r12, #G_HUMANS      @ its captive falls from beneath it
        mov     r2, #FALLING
        str     r2, [r1, r0, lsl #2]
        add     r1, r12, #G_HD
        add     r1, r1, r0, lsl #3
        add     r1, r1, r0, lsl #2
        add     r2, r9, #R_D
        ldmia   r2, {r2, r3, r4}
        stmia   r1, {r2, r3, r4}
        ldr     r2, [r9, #R_ALT]
        ldr     r3, =HOVER
        sub     r2, r2, r3
        add     r1, r12, #G_HR
        str     r2, [r1, r0, lsl #2]
        add     r1, r12, #G_HDROP
        str     r2, [r1, r0, lsl #2]
        add     r1, r12, #G_HV
        mov     r2, #0
        str     r2, [r1, r0, lsl #2]
1:      mov     r0, #FREE
        str     r0, [r9, #R_STATE]
        mvn     r0, #0
        str     r0, [r9, #R_TARGET]
        str     r0, [r9, #R_CARRY]
        ldmfd   r13!, {pc}


@ R9 -> the flight block -> tv: the ship's frame h, side (h x u), u (1.14),
@ and its point (world units). Corrupts R0-R8.
ship_axes:
        stmfd   r13!, {r14}
        ldr     r8, =tv
        .irp    c, 0, 4, 8
        ldr     r0, [r9, #FL_H + \c]
        mov     r0, r0, asr #14
        str     r0, [r8, #\c]
        ldr     r0, [r9, #FL_U + \c]
        mov     r0, r0, asr #14
        str     r0, [r8, #24 + \c]
        .endr
        ldmia   r8, {r0, r1, r2}        @ h
        add     r3, r8, #24
        ldmia   r3, {r3, r4, r5}        @ u
        qmul    r6, r1, r5, r8, r14     @ side = h x u, each component >> 14
        qmul    r7, r2, r4, r8, r14
        sub     r6, r6, r7
        mov     r6, r6, asr #14
        ldr     r8, =tv
        str     r6, [r8, #12]
        qmul    r6, r2, r3, r8, r14
        qmul    r7, r0, r5, r8, r14
        sub     r6, r6, r7
        mov     r6, r6, asr #14
        ldr     r8, =tv
        str     r6, [r8, #16]
        qmul    r6, r0, r4, r8, r14
        qmul    r7, r1, r3, r8, r14
        sub     r6, r6, r7
        mov     r6, r6, asr #14
        ldr     r8, =tv
        str     r6, [r8, #20]
        bl      ship_point
        ldr     r8, =tv + 36
        stmia   r8, {r4, r5, r6}
        ldmfd   r13!, {pc}

@ R0 = a falling human: if the ship flies, has no cargo, and the human is in the
@ tractor beam's cone: held (TRACTOR), its offset in the ship's frame; EQ. Else
@ NE. Corrupts R0-R10.
tractor_takes:
        stmfd   r13!, {r8, r14}
        mov     r10, r0
        ldr     r9, =gv
        ldr     r9, [r9, #GV_FLIGHT]
        cmp     r9, #0
        beq     t_no
        bl      flying
        bne     t_no
        ldr     r0, [r12, #G_CARGO]
        cmp     r0, #0
        bge     t_no
        bl      ship_axes
        bl      human_rel               @ rel = it - the ship (tw)
        ldr     r0, =tw                 @ below = -(rel . u) >> 14
        ldr     r1, =tv + 24
        dot28   r7, r0, r1, r2, r3, r4, r5
        mov     r7, r7, asr #14
        rsb     r7, r7, #0
        ldr     r1, =TRACTOR_CAPTURE
        cmn     r7, r1
        blt     t_no
        ldr     r1, =TRACTOR_RANGE
        cmp     r7, r1
        bgt     t_no
        ldr     r0, =tw                 @ lat = rel + u below >> 14
        ldr     r1, =tv + 24
        mov     r6, #0
1:      ldr     r2, [r1, r6]
        qmul    r2, r2, r7, r3, r4
        ldr     r3, [r0, r6]
        add     r3, r3, r2, asr #14
        str     r3, [r0, r6]
        add     r6, r6, #4
        cmp     r6, #12
        blo     1b
        dot28   r5, r0, r0, r1, r2, r3, r4 @ |lat|^2
        movs    r0, r7                  @ reach = BASE + (max(0, below) tan) >> 14
        movlt   r0, #0
        ldr     r1, =TRACTOR_TAN
        qmul    r0, r0, r1, r2, r3
        mov     r0, r0, asr #14
        add     r0, r0, #TRACTOR_BASE
        qmul    r0, r0, r0, r2, r3
        cmp     r5, r0
        bgt     t_no
        add     r0, r12, #G_HUMANS      @ held
        mov     r1, #TRACTOR
        str     r1, [r0, r10, lsl #2]
        add     r0, r12, #G_HV
        mov     r1, #0
        str     r1, [r0, r10, lsl #2]
        bl      human_rel               @ its offset: rel . h, side, u (>> 14)
        add     r8, r12, #G_HK
        add     r8, r8, r10, lsl #3
        add     r8, r8, r10, lsl #2
        ldr     r6, =tv
        mov     r7, #3
2:      ldr     r0, =tw
        dot28   r1, r0, r6, r2, r3, r4, r5
        mov     r1, r1, asr #14
        str     r1, [r8], #4
        add     r6, r6, #12
        subs    r7, r7, #1
        bne     2b
        cmp     r0, r0
        ldmfd   r13!, {r8, pc}
t_no:   movs    r0, #1
        ldmfd   r13!, {r8, pc}

@ R10 = a human, tv the ship's frame: tw = its point - the ship's (world).
@ Corrupts R0-R5.
human_rel:
        add     r0, r12, #G_HR
        ldr     r1, [r0, r10, lsl #2]
        mov     r1, r1, asr #4
        human_dir r0, r10
        ldr     r4, =tw
        .irp    c, 0, 4, 8
        ldr     r2, [r0, #\c]
        qmul    r2, r2, r1, r3, r5
        mov     r2, r2, asr #14
        ldr     r3, =tv + 36 + \c
        ldr     r3, [r3]
        sub     r2, r2, r3
        str     r2, [r4, #\c]
        .endr
        mov     pc, r14

@ R0 = a human in the tractor beam: reeled in, held in the ship's frame; cargo
@ when near (+500, and its popup); falling if the ship no longer flies.
@ Corrupts R0-R10.
human_reeled:
        stmfd   r13!, {r8, r14}
        mov     r10, r0
        ldr     r9, =gv
        ldr     r9, [r9, #GV_FLIGHT]
        cmp     r9, #0
        beq     1f
        bl      flying
        beq     2f
1:      add     r0, r12, #G_HUMANS      @ let fall
        mov     r1, #FALLING
        str     r1, [r0, r10, lsl #2]
        add     r0, r12, #G_HR
        ldr     r1, [r0, r10, lsl #2]
        add     r0, r12, #G_HDROP
        str     r1, [r0, r10, lsl #2]
        add     r0, r12, #G_HV
        mov     r1, #0
        str     r1, [r0, r10, lsl #2]
        ldmfd   r13!, {r8, pc}
2:      add     r8, r12, #G_HK          @ its offset: d0 = |k|, d1 = max(0, d0 - PULL)
        add     r8, r8, r10, lsl #3
        add     r8, r8, r10, lsl #2
        dot28   r0, r8, r8, r1, r2, r3, r4
        bl      isqrt
        mov     r7, r0                  @ d0
        ldr     r1, =TRACTOR_PULL
        subs    r6, r0, r1
        movlt   r6, #0                  @ d1
        mov     r5, #0                  @ k = k d1 / d0 (0 if d0 is)
3:      ldr     r0, [r8, r5]
        cmp     r7, #0
        moveq   r0, #0
        beq     4f
        qmul    r0, r0, r6, r1, r2
        stmfd   r13!, {r5}
        movs    r4, r0
        rsbmi   r0, r0, #0
        mov     r1, r7
        bl      udiv15
        cmp     r4, #0
        rsblt   r0, r0, #0
        ldmfd   r13!, {r5}
4:      str     r0, [r8, r5]
        add     r5, r5, #4
        cmp     r5, #12
        blo     3b
        stmfd   r13!, {r6}
        bl      ship_axes               @ its point: the ship + h k0 + side k1 + u k2
        add     r8, r12, #G_HK
        add     r8, r8, r10, lsl #3
        add     r8, r8, r10, lsl #2
        ldr     r6, =tv
        mov     r7, #0
5:      ldr     r0, [r6, r7]            @ h_c k0 + side_c k1 + u_c k2
        ldr     r1, [r8]
        qmul    r0, r0, r1, r2, r3
        add     r1, r6, #12
        ldr     r1, [r1, r7]
        ldr     r2, [r8, #4]
        qmul    r1, r1, r2, r3, r4
        add     r0, r0, r1
        add     r1, r6, #24
        ldr     r1, [r1, r7]
        ldr     r2, [r8, #8]
        qmul    r1, r1, r2, r3, r4
        add     r0, r0, r1
        add     r1, r6, #36
        ldr     r1, [r1, r7]
        add     r0, r1, r0, asr #14
        ldr     r1, =tw
        str     r0, [r1, r7]
        add     r7, r7, #4
        cmp     r7, #12
        blo     5b
        ldr     r1, =tw                 @ its height and direction
        dot28   r0, r1, r1, r2, r3, r4, r5
        bl      isqrt
        mov     r5, r0
        add     r1, r12, #G_HR
        mov     r0, r0, lsl #4
        str     r0, [r1, r10, lsl #2]
        human_dir r8, r10
        ldr     r7, =tw
        mov     r6, #0
6:      ldr     r0, [r7, r6]
        mov     r1, r5
        bl      sdiv15
        str     r0, [r8, r6]
        add     r6, r6, #4
        cmp     r6, #12
        blo     6b
        ldmfd   r13!, {r6}              @ near enough: cargo
        ldr     r1, =TRACTOR_CAPTURE
        cmp     r6, r1
        ldmgefd r13!, {r8, pc}
        add     r0, r12, #G_HUMANS
        mov     r1, #CARGO
        str     r1, [r0, r10, lsl #2]
        str     r10, [r12, #G_CARGO]
        ldr     r0, [r12, #G_SCORE]
        add     r0, r0, #SCORE_CAUGHT
        str     r0, [r12, #G_SCORE]
        sound   SND_CAUGHT
        mov     r0, r10                 @ its 500
        mov     r1, #P500
        bl      popup
        ldmfd   r13!, {r8, pc}
        .ltorg

@ R0 = a falling human: drifting down, to land, or to die if dropped from too
@ high. Corrupts R0-R7.
human_falls:
        stmfd   r13!, {r8, r9, r14}
        mov     r8, r0
        add     r0, r12, #G_HD
        add     r0, r0, r8, lsl #3
        add     r0, r0, r8, lsl #2
        mov     r9, r0
        bl      ground                  @ R0: the ground beneath it, A16
        add     r1, r12, #G_HV
        ldr     r2, [r1, r8, lsl #2]
        add     r2, r2, #FALL_ACCEL
        ldr     r3, =FALL_TERMINAL
        cmp     r2, r3
        movgt   r2, r3
        str     r2, [r1, r8, lsl #2]
        add     r1, r12, #G_HR
        ldr     r3, [r1, r8, lsl #2]
        sub     r3, r3, r2
        str     r3, [r1, r8, lsl #2]
        cmp     r3, r0
        ldmgtfd r13!, {r8, r9, pc}
        add     r2, r12, #G_HDROP       @ landed: from too high?
        ldr     r2, [r2, r8, lsl #2]
        sub     r2, r2, r0
        ldr     r3, =SAFE_DROP
        cmp     r2, r3
        ble     1f
        sound   SND_EXPLODE
        add     r1, r12, #G_HUMANS      @ lost
        mov     r2, #LOST
        str     r2, [r1, r8, lsl #2]
        ldr     r1, [r12, #G_LOST]
        add     r1, r1, #1
        str     r1, [r12, #G_LOST]
        mov     r0, r0, asr #4          @ the burst on the ground: (d ground >> 14) << 4
        .irp    c, 0, 4, 8
        ldr     r1, [r9, #\c]
        qmul    r1, r1, r0, r2, r3
        mov     r1, r1, asr #14
        .if     \c == 0
        mov     r4, r1
        .elseif \c == 4
        mov     r5, r1
        .else
        mov     r6, r1
        .endif
        .endr
        ldr     r0, =g_bursts + 2 * BURST_BYTES
        bl      explode_at
        ldmfd   r13!, {r8, r9, pc}
1:      add     r1, r12, #G_HUMANS      @ safe: on the ground there
        mov     r2, #MOVED
        str     r2, [r1, r8, lsl #2]
        add     r1, r12, #G_HR
        str     r0, [r1, r8, lsl #2]
        sound   SND_LANDED
        ldr     r1, [r12, #G_SCORE]     @ 250, and its popup
        add     r1, r1, #SCORE_LANDED
        str     r1, [r12, #G_SCORE]
        mov     r0, r8
        mov     r1, #P250
        bl      popup
        ldmfd   r13!, {r8, r9, pc}

@ R0 = a human, R1 = the kind (P250, P500): Planetoid's floating score, POPUP_UP
@ above the human, into the first free slot (none free: none), as
@ game_ref.popup. Corrupts R0-R7.
popup:
        add     r2, r12, #G_POPUPS
        add     r3, r2, #MAX_POPUPS * POPUP_BYTES
1:      ldr     r4, [r2, #16]
        cmp     r4, #0
        beq     2f
        add     r2, r2, #POPUP_BYTES
        cmp     r2, r3
        blo     1b
        mov     pc, r14
2:      str     r1, [r2, #12]
        mov     r4, #POPUP_FRAMES
        str     r4, [r2, #16]
        add     r4, r12, #G_HR          @ a = its height + POPUP_UP, world units
        ldr     r4, [r4, r0, lsl #2]
        mov     r4, r4, asr #4
        add     r4, r4, #POPUP_UP
        add     r5, r12, #G_HD          @ the point: d a >> 14
        add     r5, r5, r0, lsl #3
        add     r5, r5, r0, lsl #2
        .irp    c, 0, 4, 8
        ldr     r6, [r5, #\c]
        qmul    r6, r6, r4, r7, r3
        mov     r6, r6, asr #14
        str     r6, [r2, #\c]
        .endr
        mov     pc, r14

@ R0 -> a burst (g_bursts), R4 R5 R6 = a point (world units): its particles from
@ there (sixteenths), as game_ref.explode. Corrupts R0-R8.
explode_at:
        stmfd   r13!, {r9, r10, r14}
        ldr     r1, =gv
        str     r0, [r1, #GV_BURST]
        mov     r4, r4, lsl #4
        mov     r5, r5, lsl #4
        mov     r6, r6, lsl #4
        ldr     r1, =pv
        stmia   r1, {r4, r5, r6}
        mov     r0, #0
        ldr     r1, =gv
        str     r0, [r1, #GV_N]         @ the particles made
        str     r0, [r1, #GV_C]         @ the colour's turn
e_loop: ldr     r1, =gv
        ldr     r0, [r1, #GV_BURST]
        ldr     r2, [r0]                @ its count
        ldr     r3, [r1, #GV_N]
        cmp     r3, r2
        bhs     e_done
        add     r10, r12, #G_PARTICLES  @ a free slot
        mov     r2, #MAX_PARTICLES
1:      ldr     r3, [r10, #P_LIFE]
        cmp     r3, #0
        beq     2f
        add     r10, r10, #PARTICLE_BYTES
        subs    r2, r2, #1
        bne     1b
        b       e_done
2:      ldr     r7, =wv                 @ a random direction
        mov     r6, #3
3:      bl      rand
        mov     r0, r0, lsr #17
        sub     r0, r0, #16384
        str     r0, [r7], #4
        subs    r6, r6, #1
        bne     3b
        ldr     r7, =wv
        dot28   r0, r7, r7, r1, r2, r3, r4
        bl      isqrt
        movs    r5, r0
        moveq   r0, #16384              @ (none: along x)
        moveq   r5, #16384
        streq   r0, [r7]
        moveq   r0, #0
        streq   r0, [r7, #4]
        streq   r0, [r7, #8]
        mov     r6, #0                  @ its unit vector
4:      ldr     r0, [r7, r6]
        mov     r1, r5
        bl      sdiv15
        str     r0, [r7, r6]
        add     r6, r6, #4
        cmp     r6, #12
        blo     4b
        bl      rand                    @ its speed: base (0.4 + random)
        mov     r0, r0, lsr #17
        ldr     r1, =gv
        ldr     r1, [r1, #GV_BURST]
        ldr     r1, [r1, #4]
        qmul    r0, r1, r0, r2, r3
        ldr     r2, =13107
        qmul    r1, r1, r2, r3, r4
        add     r0, r0, r1
        mov     r5, r0, asr #15
        ldr     r0, =pv                 @ the slot: the point, then the velocity
        ldmia   r0, {r1, r2, r3}
        stmia   r10, {r1, r2, r3}
        mov     r6, #0
5:      ldr     r0, [r7, r6]
        qmul    r0, r0, r5, r1, r2
        mov     r0, r0, asr #14
        add     r1, r10, r6
        str     r0, [r1, #12]
        add     r6, r6, #4
        cmp     r6, #12
        blo     5b
        bl      rand                    @ its life: 8 to 13 frames
        mov     r0, r0, lsr #17
        mov     r1, #6
        qmul    r0, r0, r1, r2, r3
        mov     r0, r0, asr #15
        add     r0, r0, #8
        str     r0, [r10, #P_LIFE]
        ldr     r1, =gv                 @ its colour, in turn
        ldr     r0, [r1, #GV_BURST]
        add     r0, r0, #8
        ldr     r2, [r1, #GV_C]
        ldrb    r3, [r0, r2]
        str     r3, [r10, #P_COLOUR]
        add     r2, r2, #1              @ (past the last: the first again)
        cmp     r2, #4
        movhs   r2, #0
        ldrb    r3, [r0, r2]
        cmp     r3, #0
        moveq   r2, #0
        str     r2, [r1, #GV_C]
        ldr     r2, [r1, #GV_N]
        add     r2, r2, #1
        str     r2, [r1, #GV_N]
        b       e_loop
e_done: ldmfd   r13!, {r9, r10, pc}
        .ltorg

@ -> R0 = the raiders alive. Corrupts R1-R3.
alive:
        mov     r0, #0
        add     r1, r12, #G_RAIDERS
        mov     r2, #MAX_RAIDERS
1:      ldr     r3, [r1], #RAIDER_BYTES
        cmp     r3, #FREE
        addne   r0, r0, #1
        subs    r2, r2, #1
        bne     1b
        mov     pc, r14

@ R0 = a mothership: a raider from its lowest point into the first free slot.
@ Corrupts R0-R8.
spawn:
        stmfd   r13!, {r9, r14}
        add     r9, r12, #G_RAIDERS
        mov     r2, #MAX_RAIDERS
1:      ldr     r3, [r9]
        cmp     r3, #FREE
        beq     2f
        add     r9, r9, #RAIDER_BYTES
        subs    r2, r2, #1
        bne     1b
        ldmfd   r13!, {r9, pc}
2:      sound   SND_WARP
        ldr     r1, =g_ships
        mov     r2, #SHIP_BYTES
        qmul    r0, r0, r2, r3, r4
        add     r1, r1, r0
        mov     r0, #SEEK
        str     r0, [r9, #R_STATE]
        ldmia   r1, {r2, r3, r4}        @ its direction
        add     r0, r9, #R_D
        stmia   r0, {r2, r3, r4}
        ldr     r0, [r1, #S_DOCKALT]
        str     r0, [r9, #R_ALT]
        mvn     r0, #0
        str     r0, [r9, #R_TARGET]
        str     r0, [r9, #R_CARRY]
        mov     r0, #0
        str     r0, [r9, #R_PHASE]
        add     r1, r9, #R_WANDER
        mov     r2, #0
        mov     r3, #0
        stmia   r1, {r0, r2, r3}
        add     r0, r9, #R_D            @ the ground beneath it
        bl      ground
        str     r0, [r9, #R_GROUND]
        ldmfd   r13!, {r9, pc}

@ R0 -> a direction (1.14) -> R0 = the terrain's radius there, A16. Corrupts R1-R3.
ground:
        stmfd   r13!, {r14}
        ldr     r1, =gv
        ldr     r1, [r1, #GV_BLOB]
        bl      terrain_radius
        mov     r0, r0, lsl #4
        ldmfd   r13!, {pc}

@ -> R0 = the next random word (xorshift). Keeps R1-R14.
rand:
        ldr     r0, [r12, #G_RNG]
        eor     r0, r0, r0, lsl #13
        eor     r0, r0, r0, lsr #17
        eor     r0, r0, r0, lsl #5
        str     r0, [r12, #G_RNG]
        mov     pc, r14

@ R0 = lo, R1 = span -> R0 = lo + (the next random word's top 15 bits) span >> 15.
@ Corrupts R1-R4.
rand_range:
        stmfd   r13!, {r0, r14}
        bl      rand
        mov     r0, r0, lsr #17
        qmul    r0, r0, r1, r3, r4
        ldmfd   r13!, {r1, r14}
        add     r0, r1, r0, asr #15
        mov     pc, r14


@ GV_REC -> a raider, GV_K its slot: its frame. Corrupts R0-R10.
raider_frame:
        stmfd   r13!, {r14}
        ldr     r9, =gv
        ldr     r9, [r9, #GV_REC]
        ldr     r0, [r9, #R_PHASE]      @ the bob's phase
        add     r0, r0, #1
        cmp     r0, #NBOB
        movhs   r0, #0
        str     r0, [r9, #R_PHASE]
        ldr     r0, [r12, #G_FRAME3]    @ its ground, every third frame
        ldr     r1, =gv
        ldr     r1, [r1, #GV_K]
        add     r0, r0, r1
1:      cmp     r0, #GROUND_EVERY       @ (frame3 + k) mod 3 = 0?
        subhs   r0, r0, #GROUND_EVERY
        bhs     1b
        cmp     r0, #0
        bne     2f
        add     r0, r9, #R_D
        bl      ground
        str     r0, [r9, #R_GROUND]
2:      ldr     r0, [r9, #R_GROUND]     @ cruise = max(ground + CLEAR, CRUISE)
        ldr     r1, =CLEAR
        add     r0, r0, r1
        ldr     r1, =CRUISE
        cmp     r0, r1
        movlt   r0, r1
        ldr     r1, =gv
        str     r0, [r1, #GV_CRUISE]
        ldr     r0, [r9, #R_STATE]
        cmp     r0, #ABDUCT
        beq     rf_abduct
        ldr     r0, [r9, #R_TARGET]     @ seek or patrol: its human still on the ground?
        cmp     r0, #0
        blt     1f
        add     r1, r12, #G_HUMANS
        ldr     r1, [r1, r0, lsl #2]
        cmp     r1, #GROUND
        cmpne   r1, #MOVED
        beq     2f
1:      bl      nearest_free
        str     r0, [r9, #R_TARGET]
        cmp     r0, #0
        movge   r1, #SEEK
        movlt   r1, #PATROL
        str     r1, [r9, #R_STATE]
2:      ldr     r0, [r9, #R_TARGET]
        cmp     r0, #0
        blt     rf_patrol
        human_dir r10, r0               @ towards it
        add     r1, r12, #G_HR
        ldr     r6, [r1, r0, lsl #2]    @ hover = its height + HOVER
        ldr     r1, =HOVER
        add     r6, r6, r1
        str     r6, [r13, #-4]!
        add     r0, r9, #R_D
        mov     r1, r10
        ldr     r2, =seek_step
        bl      towards
        ldr     r6, [r13], #4
        add     r0, r9, #R_D
        dot28   r7, r0, r10, r1, r2, r3, r4 @ c28
        ldr     r1, =NEAR_COS28         @ near it: down to hover, else cruise
        cmp     r7, r1
        movgt   r0, r6
        ldrle   r0, =gv
        ldrle   r0, [r0, #GV_CRUISE]
        ldr     r1, =CLIMB
        bl      climb_to
        ldr     r1, =TAKE_COS28         @ over it and low enough: take it
        cmp     r7, r1
        ble     rf_clamp
        ldr     r0, [r9, #R_ALT]
        subs    r0, r0, r6
        rsbmi   r0, r0, #0
        ldr     r1, =HOVER
        cmp     r0, r1
        bge     rf_clamp
        mov     r0, #ABDUCT
        str     r0, [r9, #R_STATE]
        ldr     r0, [r9, #R_TARGET]
        str     r0, [r9, #R_CARRY]
        add     r1, r12, #G_HUMANS
        mov     r2, #CARRIED
        str     r2, [r1, r0, lsl #2]
        mvn     r0, #0
        str     r0, [r9, #R_TARGET]
        b       rf_clamp
rf_patrol:
        add     r0, r9, #R_WANDER       @ a new heading: at first, and now and then
        ldmia   r0, {r1, r2, r3}
        orr     r1, r1, r2
        orrs    r1, r1, r3
        beq     1f
        bl      rand
        ldr     r1, =WANDER_CHANCE
        cmp     r0, r1
        bhs     2f
1:      bl      wander_from
2:      add     r0, r9, #R_D
        add     r1, r9, #R_WANDER
        ldr     r2, =patrol_step
        bl      towards
        ldr     r0, =gv
        ldr     r0, [r0, #GV_CRUISE]
        ldr     r1, =CLIMB
        bl      climb_to
        b       rf_clamp
rf_abduct:
        ldr     r10, =g_ships           @ the nearest mothership (the first of equals)
        add     r0, r9, #R_D
        dot28   r8, r10, r0, r1, r2, r3, r4
        mov     r6, r10
        mov     r5, #NSHIPS - 1
1:      add     r10, r10, #SHIP_BYTES
        add     r0, r9, #R_D
        dot28   r7, r10, r0, r1, r2, r3, r4
        cmp     r7, r8
        movgt   r8, r7
        movgt   r6, r10
        subs    r5, r5, #1
        bne     1b
        mov     r10, r6
        add     r0, r9, #R_D            @ towards it, up to its dock
        mov     r1, r10
        ldr     r2, =carry_step
        bl      towards
        ldr     r0, [r10, #S_DOCKALT]
        ldr     r1, =CARRY_CLIMB
        bl      climb_to
        bl      game_position           @ docked? (within the dock's reach)
        ldr     r0, [r10, #S_DOCK]
        sub     r4, r4, r0
        ldr     r0, [r10, #S_DOCK + 4]
        sub     r5, r5, r0
        ldr     r0, [r10, #S_DOCK + 8]
        sub     r6, r6, r0
        qmul    r0, r4, r4, r1, r2
        qmul    r1, r5, r5, r2, r3
        add     r0, r0, r1
        qmul    r1, r6, r6, r2, r3
        add     r0, r0, r1
        ldr     r1, =DOCK2
        cmp     r0, r1
        bge     rf_clamp
        ldr     r0, [r9, #R_CARRY]      @ the captive lost; the raider leaves play
        add     r1, r12, #G_HUMANS
        mov     r2, #LOST
        str     r2, [r1, r0, lsl #2]
        ldr     r0, [r12, #G_LOST]
        add     r0, r0, #1
        str     r0, [r12, #G_LOST]
        mov     r0, #FREE
        str     r0, [r9, #R_STATE]
        mvn     r0, #0
        str     r0, [r9, #R_CARRY]
        ldmfd   r13!, {pc}
rf_clamp:
        ldr     r0, [r9, #R_GROUND]     @ never below HOVER over the ground
        ldr     r1, =HOVER
        add     r0, r0, r1
        ldr     r1, [r9, #R_ALT]
        cmp     r1, r0
        strlt   r0, [r9, #R_ALT]
        ldmfd   r13!, {pc}

@ R9 -> a raider, R0 = the height it wants, R1 = its most a frame: its height
@ that far towards it. Corrupts R0, R2.
climb_to:
        ldr     r2, [r9, #R_ALT]
        sub     r0, r0, r2
        cmp     r0, r1
        movgt   r0, r1
        cmn     r0, r1
        rsblt   r0, r1, #0
        add     r0, r2, r0
        str     r0, [r9, #R_ALT]
        mov     pc, r14

@ R9 -> a raider -> R4 R5 R6 = where it is, world units. Corrupts R0-R3.
game_position:
        ldr     r0, [r9, #R_ALT]
        mov     r0, r0, asr #4
        ldr     r1, [r9, #R_D]
        qmul    r4, r1, r0, r2, r3
        mov     r4, r4, asr #14
        ldr     r1, [r9, #R_D + 4]
        qmul    r5, r1, r0, r2, r3
        mov     r5, r5, asr #14
        ldr     r1, [r9, #R_D + 8]
        qmul    r6, r1, r0, r2, r3
        mov     r6, r6, asr #14
        mov     pc, r14

@ R9 -> a raider, GV_K its slot -> R0 = the nearest human on the ground that no
@ other raider seeks (the first of equals), or -1. Corrupts R1-R8, R10.
nearest_free:
        stmfd   r13!, {r14}
        mvn     r8, #0                  @ the best so far, its c28 in R7
        mov     r7, #0
        mov     r6, #0                  @ the human
n_loop: add     r0, r12, #G_HUMANS
        ldr     r0, [r0, r6, lsl #2]
        cmp     r0, #GROUND
        cmpne   r0, #MOVED
        bne     n_next
        add     r0, r12, #G_RAIDERS     @ sought by another?
        mov     r1, #0
1:      ldr     r2, =gv
        ldr     r2, [r2, #GV_K]
        cmp     r1, r2
        beq     2f
        ldr     r2, [r0, #R_STATE]
        cmp     r2, #FREE
        beq     2f
        ldr     r2, [r0, #R_TARGET]
        cmp     r2, r6
        beq     n_next
2:      add     r0, r0, #RAIDER_BYTES
        add     r1, r1, #1
        cmp     r1, #MAX_RAIDERS
        blo     1b
        human_dir r10, r6
        add     r0, r9, #R_D
        dot28   r5, r10, r0, r1, r2, r3, r4
        cmp     r8, #0
        blt     3f
        cmp     r5, r7
        ble     n_next
3:      mov     r8, r6
        mov     r7, r5
n_next: add     r6, r6, #1
        cmp     r6, #NHUMANS
        blo     n_loop
        mov     r0, r8
        ldmfd   r13!, {pc}

@ R9 -> a raider: a new heading about 0.5 rad from its direction, at random:
@ its direction plus a random vector (each coordinate ((rand >> 18) - 8192) / 2),
@ normalised. Corrupts R0-R8.
wander_from:
        stmfd   r13!, {r14}
        add     r8, r9, #R_D
        ldr     r7, =wv
        mov     r6, #3
1:      bl      rand
        mov     r0, r0, lsr #18
        sub     r0, r0, #1 << 13
        mov     r0, r0, asr #1
        ldr     r1, [r8], #4
        add     r0, r0, r1
        str     r0, [r7], #4
        subs    r6, r6, #1
        bne     1b
        ldr     r7, =wv
        dot28   r0, r7, r7, r1, r2, r3, r4
        bl      isqrt
        mov     r5, r0                  @ |v|
        add     r8, r9, #R_WANDER
        mov     r6, #3
2:      ldr     r0, [r7], #4
        mov     r1, r5
        bl      sdiv15
        str     r0, [r8], #4
        subs    r6, r6, #1
        bne     2b
        ldmfd   r13!, {pc}

@ R0 = v, R1 = n (0 < n <= 32767, |v| <= n) -> R0 = (v << 14) / n, truncated
@ towards zero (render_ref.idiv). Corrupts R1-R4.
sdiv15:
        stmfd   r13!, {r14}
        movs    r4, r0
        rsbmi   r0, r0, #0
        mov     r0, r0, lsl #14
        bl      udiv15
        cmp     r4, #0
        rsblt   r0, r0, #0
        ldmfd   r13!, {pc}

@ R0 -> d (a unit 1.14 direction, updated), R1 -> t, R2 -> a step (cos 1.14,
@ sin 1.14, cos 2.28): d moved towards t along their great circle by the step,
@ or to t if nearer, as game_ref.towards. Corrupts R0-R8.
towards:
        stmfd   r13!, {r9, r10, r14}
        mov     r9, r0
        mov     r10, r1
        mov     r8, r2
        dot28   r7, r9, r10, r1, r2, r3, r4
        ldr     r0, [r8, #8]
        cmp     r7, r0
        blt     1f
        ldmia   r10, {r0, r1, r2}       @ nearer than the step: there
        stmia   r9, {r0, r1, r2}
        ldmfd   r13!, {r9, r10, pc}
1:      mov     r7, r7, asr #14         @ c
        ldr     r6, =wv                 @ w = t - c d
        mov     r5, #0
2:      ldr     r0, [r9, r5]
        qmul    r0, r7, r0, r1, r2
        ldr     r1, [r10, r5]
        sub     r0, r1, r0, asr #14
        str     r0, [r6, r5]
        add     r5, r5, #4
        cmp     r5, #12
        blo     2b
        dot28   r0, r6, r6, r1, r2, r3, r4
        bl      isqrt
        movs    r5, r0                  @ |w|
        ldmeqfd r13!, {r9, r10, pc}
        mov     r7, #0                  @ d' = d cos + (w / |w|) sin
3:      ldr     r0, [r6, r7]
        mov     r1, r5
        bl      sdiv15
        ldr     r1, [r8, #4]
        qmul    r0, r0, r1, r2, r3
        ldr     r1, [r9, r7]
        ldr     r2, [r8]
        qmul    r1, r1, r2, r3, r4
        add     r0, r0, r1
        mov     r0, r0, asr #14
        str     r0, [r6, r7]            @ (w is done with)
        add     r7, r7, #4
        cmp     r7, #12
        blo     3b
        dot28   r0, r6, r6, r1, r2, r3, r4 @ renormalised: d' (3 - |d'|^2) / 2
        mov     r1, #3 << 28
        sub     r0, r1, r0
        mov     r5, r0, asr #15
        mov     r7, #0
4:      ldr     r0, [r6, r7]
        qmul    r0, r0, r5, r1, r2
        mov     r0, r0, asr #14
        str     r0, [r9, r7]
        add     r7, r7, #4
        cmp     r7, #12
        blo     4b
        ldmfd   r13!, {r9, r10, pc}

        .ltorg
        .align  2
seek_step:
        .word   SEEK_COS14, SEEK_SIN14, SEEK_COS28
carry_step:
        .word   CARRY_COS14, CARRY_SIN14, CARRY_COS28
patrol_step:
        .word   PATROL_COS14, PATROL_SIN14, PATROL_COS28
gv:     .space  56
lv:     .space  72                      @ the laser: u, h, start, d, end, unit
lw:     .space  12
tv:     .space  48                      @ the ship's frame: h, side, u, its point
tw:     .space  12
g_lsamp:                                @ the laser's samples along it, 0.12
        .word   341, 682, 1024, 1365, 1706, 2048, 2389, 2730, 3072, 3413, 3754, 4096
wv:     .space  12
pv:     .space  12
