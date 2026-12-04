@ game.s: the game's frame, exactly as phgame.game_ref.game_frame: the ship's
@ collisions, deaths and returns; the level (its motherships arriving,
@ launching their raiders, departing; the tally; the next level); each
@ raider seeking a human, taking it and carrying it to a mothership, or
@ patrolling, shooting (from level 2, if seen) and colliding with the ship;
@ the other enemies (bombers and their mines, pods and their swarmers,
@ baiters); the laser's beams and the bullets; falling humans; the
@ particles; extra lives; the planet lost (its beams, the break-up, the
@ battle in space with its escorts and motherships to destroy, the new
@ planetoid after).
@
@ game_frame: R12 -> the game's block (game_ref.BLOCK), R1 -> the radial
@ index (radial.s), R2 -> the flight block (flight.s; 0: no ship), R11 = the
@ quarter-squares table. Corrupts R0-R9. (The motherships' stations are the
@ block's, G_SHIPS and G_MSGEOM, set from g_ships and g_geom as each level
@ starts and moved as the planet is lost.)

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
        .equ    SHIP_BYTES, 40          @ a station (G_SHIPS; g_ships the world's): direction, dock,
                                        @ dock height, centre
        .equ    S_DOCK, 12
        .equ    S_DOCKALT, 24
        .equ    S_CENTRE, 28
        .equ    BURST_BYTES, 12         @ g_bursts: count, speed, 4 colours
        .equ    FL_U, 0                 @ the flight block (flight_ref.BLOCK)
        .equ    FL_H, 12
        .equ    FL_KEYS, 52
        .equ    FL_ALT, 24
        .equ    FL_SPEED, 28
        .equ    FL_CLIMB, 36
        .equ    FL_CAM_ALT, 40
        .equ    FL_CAM_CLEAR, 44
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
        .equ    GV_SPD, 56              @ a bullet's speed, its ship's part (shoot_from)
        .equ    GV_VMAG, 60
        .equ    GV_BESTF, 64            @ the laser: the nearest foe hit (-1: none, or a raider)
        .equ    GV_ODDS, 68             @ a shooter's odds (shoot_from)
        .equ    GV_HIT2, 72             @ the laser: its reach squared, for raiders and foes or apexes
        .equ    GV_BESTM, 76            @ the nearest mothership hit (-1: none),
        .equ    GV_HULL, 80             @ on its hull (1) or its weak spot (0)
        .equ    FV_J, 0                 @ the foes' working variables (fv): the slot,
        .equ    FV_REC, 4               @ -> its record;
        .equ    FV_T, 8                 @ a baiter's station (3 words);
        .equ    FV_W, 20                @ two vectors (6 words);
        .equ    FV_U, 44                @ the ship's up (3 words);
        .equ    FV_STEP, 56             @ a step (3 words);
        .equ    FV_LJ, 68               @ launch_foe's: the slot, kind, height;
        .equ    FV_LKIND, 72
        .equ    FV_LALT, 76
        .equ    FV_KD, 80               @ kill_foe's: a pod's direction, height, ground
        .equ    FV_N, 100               @ (swarmers to release)
        .equ    FV_D, 104               @ launch_baiter's direction (3 words)
        .equ    FV_BYTES, 116
        .equ    SH_LIFE, 24             @ a bullet: x y z, vx vy vz (sixteenths), frames left
        .equ    ONE, 1 << 27

        .text
        .global game_frame, g_ships, g_bob, g_sines, start_level, g_sweep_ang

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
        .if     QUICK                   @ (testing, on the quick disc, Z and X held: H the planet
        and     r2, r0, #KEY_BOTH       @ lost, L one human left, C the level skipped)
        cmp     r2, #KEY_BOTH
        bne     0f
        bic     r2, r0, r1              @ (pressed this frame)
        str     r2, [r13, #-4]!
        tst     r2, #KEY_HUD
        blne    lose_planet_now
        ldr     r2, [r13]
        tst     r2, #KEY_FIRE
        blne    one_left_now
        ldr     r2, [r13], #4
        tst     r2, #KEY_REVERSE
        blne    skip_level_now
        b       1f
0:
        .endif
        tst     r0, #KEY_HUD
        beq     1f
        tst     r1, #KEY_HUD
        bne     1f
        ldr     r0, [r12, #G_HUD]
        eor     r0, r0, #1
        str     r0, [r12, #G_HUD]
1:      ldr     r0, [r12, #G_BLAST]     @ a smart bomb's flash: a frame less
        subs    r0, r0, #1
        strge   r0, [r12, #G_BLAST]
        ldr     r0, [r12, #G_PHASE]     @ the tally: only that, the world frozen
        cmp     r0, #TALLY
        bne     gf_play
        bl      tally_frame
        bl      extra_lives
        bl      music_frame
        ldmfd   r13!, {r10, r12, pc}
gf_play:
        add     r0, r12, #G_POPUPS      @ the score popups age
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
        bl      level_frame             @ the level: arriving, launching, departing
        ldr     r9, =gv                 @ the camera's vantage
        ldr     r9, [r9, #GV_FLIGHT]
        cmp     r9, #0
        blne    vantage_frame
        ldr     r9, =gv                 @ Shift: a smart bomb, if the ship flies
        ldr     r9, [r9, #GV_FLIGHT]
        cmp     r9, #0
        beq     1f
        ldr     r0, [r9, #FL_KEYS]
        tst     r0, #KEY_BOMB
        beq     1f
        bl      flying
        bleq    smart_bomb
1:      mov     r8, #0                  @ each raider in turn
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
        bl      raider_shoots
        bl      raider_hits_ship
        ldr     r0, =gv
        ldr     r8, [r0, #GV_K]
r_next: add     r8, r8, #1
        cmp     r8, #MAX_RAIDERS
        blo     r_loop
        bl      foes_frame              @ the other enemies, the mines, the baiters' coming
        bl      beams_frame             @ the laser's beams in flight
        bl      shots_frame             @ the raiders' bullets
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
        mov     r3, #0                  @ the wrecks: older (gone past WRECK_FRAMES), their
wf_ship:                                @ segments' middles a step out
        add     r1, r12, #G_WRECK
        ldr     r0, [r1, r3, lsl #2]
        cmp     r0, #0
        beq     wf_next
        add     r0, r0, #1
        cmp     r0, #WRECK_FRAMES
        movgt   r0, #0
        str     r0, [r1, r3, lsl #2]
        bgt     wf_next
        ldr     r1, =WRECK_SHIP_BYTES
        qmul    r4, r3, r1, r5, r6
        add     r4, r4, r12
        add     r4, r4, #G_WSEGS
        mov     r8, #WRECK_EDGES
1:      ldmia   r4, {r0, r1, r2, r5, r6, r7}
        add     r0, r0, r5
        add     r1, r1, r6
        add     r2, r2, r7
        stmia   r4, {r0, r1, r2}
        add     r4, r4, #WRECK_BYTES
        subs    r8, r8, #1
        bne     1b
wf_next:
        add     r3, r3, #1
        cmp     r3, #NSHIPS
        blo     wf_ship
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
        ldr     r3, [r12, #G_PHASE]     @ each mothership white: flashing, or in space with
        ldr     r2, [r12, #G_FRAME]     @ FRANTIC hits left or fewer, on odd frames
        cmp     r3, #SPACE
        movne   r2, #0
        and     r2, r2, #1
        mov     r3, #0
4:      add     r1, r12, #G_FLASH
        ldr     r0, [r1, r3, lsl #2]
        cmp     r0, #0
        movgt   r0, #1
        bgt     5f
        add     r1, r12, #G_HP
        ldr     r0, [r1, r3, lsl #2]
        cmp     r0, #FRANTIC
        movle   r0, r2
        ble     5f
        add     r1, r12, #G_SWEEP       @ or warning of its sweep (issue #5)
        add     r1, r1, r3, lsl #5
        sub     r1, r1, r3, lsl #2
        ldr     r0, [r1]
        cmp     r0, #SWEEP_TURN
        movle   r0, #0
        ble     5f
        cmp     r0, #SWEEP_SPAN
        movle   r0, r2
        movgt   r0, #0
5:      add     r1, r12, #G_WHITE
        str     r0, [r1, r3, lsl #2]
        add     r3, r3, #1
        cmp     r3, #NSHIPS
        blo     4b
        bl      extra_lives
        bl      music_frame
        ldmfd   r13!, {r10, r12, pc}
        .ltorg

@ The nearest mothership's closeness, for its throb, and the nearest carrier's,
@ for its whine (game_ref.music_frame). Corrupts R0-R10.
music_frame:
        stmfd   r13!, {r14}
        bl      near_frame
        bl      whine_frame
        ldmfd   r13!, {pc}

@ The nearest raider carrying a human (game_ref.whine_of): into G_WHINE its
@ closeness (0-63, smoothstepped), G_WHINE_ALT its height (0 at 1 R, 63 at a
@ dock), G_WHINE_PAN its side (0 left to 6 right); none, or without a ship or
@ from the planet lost, 0s. Corrupts R0-R10.
whine_frame:
        stmfd   r13!, {r14}
        mov     r0, #0
        str     r0, [r12, #G_WHINE]
        str     r0, [r12, #G_WHINE_ALT]
        str     r0, [r12, #G_WHINE_PAN]
        ldr     r9, =gv
        ldr     r9, [r9, #GV_FLIGHT]
        cmp     r9, #0
        beq     whf_done
        ldr     r0, [r12, #G_PHASE]
        cmp     r0, #BEAMS
        bge     whf_done
        bl      ship_axes               @ tv: h, side, u, its point
        ldr     r0, =whv                @ the nearest so far: WHINE_FAR, none
        ldr     r1, =WHINE_FAR
        mov     r2, #0
        stmia   r0, {r1, r2}
        add     r9, r12, #G_RAIDERS
        mov     r8, #MAX_RAIDERS
whf_raider:
        ldr     r0, [r9, #R_STATE]
        cmp     r0, #FREE
        beq     whf_next
        ldr     r0, [r9, #R_CARRY]
        cmp     r0, #0
        blt     whf_next
        bl      game_position           @ R4 R5 R6
        ldr     r0, =tv + 36
        ldmia   r0, {r1, r2, r3}
        sub     r4, r4, r1
        sub     r5, r5, r2
        sub     r6, r6, r3
        ldr     r0, =WHINE_FAR
        .irp    rc, r4, r5, r6
        cmp     \rc, r0
        bge     whf_next
        cmn     \rc, r0
        ble     whf_next
        .endr
        qmul    r0, r4, r4, r1, r2
        qmul    r1, r5, r5, r2, r3
        add     r0, r0, r1
        qmul    r1, r6, r6, r2, r3
        add     r0, r0, r1
        stmfd   r13!, {r4, r5, r6}
        bl      isqrt
        ldmfd   r13!, {r4, r5, r6}
        ldr     r1, =whv
        ldr     r2, [r1]
        cmp     r0, r2
        bhs     whf_next
        str     r0, [r1]                @ the nearest: its distance, it, its offset
        str     r9, [r1, #4]
        add     r2, r1, #8
        stmia   r2, {r4, r5, r6}
whf_next:
        add     r9, r9, #RAIDER_BYTES
        subs    r8, r8, #1
        bne     whf_raider
        ldr     r10, =whv
        ldr     r9, [r10, #4]
        cmp     r9, #0
        beq     whf_done
        ldr     r7, [r10]               @ d
        ldr     r0, =WHINE_FAR          @ its closeness
        sub     r0, r0, r7
        ldr     r1, =WHINE_K
        qmul    r0, r0, r1, r2, r3
        mov     r0, r0, lsr #16
        cmp     r0, #63
        movhi   r0, #63
        ldr     r1, =g_near_smooth
        ldr     r0, [r1, r0, lsl #2]
        str     r0, [r12, #G_WHINE]
        ldr     r0, [r9, #R_ALT]        @ its height
        mov     r0, r0, asr #4
        sub     r0, r0, #8192
        cmp     r0, #0
        movle   r0, #0
        ble     1f
        ldr     r1, =32767
        cmp     r0, r1
        movgt   r0, r1
        ldr     r1, =WHINE_ALT_K
        qmul    r0, r0, r1, r2, r3
        mov     r0, r0, lsr #16
        cmp     r0, #63
        movhi   r0, #63
1:      str     r0, [r12, #G_WHINE_ALT]
        add     r1, r10, #8             @ its side: (offset . side) >> 14, against
        ldr     r2, =tv + 12            @ d's thresholds (2i - 7) d, i 1-6
        dot28   r0, r1, r2, r3, r4, r5, r6
        mov     r0, r0, asr #14
        add     r0, r0, r0, lsl #1      @ 6 sd
        mov     r0, r0, lsl #1
        mov     r1, #0                  @ the side's count
        add     r2, r7, r7, lsl #2      @ -5d
        rsb     r2, r2, #0
        mov     r3, #6
2:      cmp     r0, r2
        addge   r1, r1, #1
        add     r2, r2, r7, lsl #1      @ (the next: 2d more)
        subs    r3, r3, #1
        bne     2b
        str     r1, [r12, #G_WHINE_PAN]
whf_done:
        ldmfd   r13!, {pc}
        .ltorg

@ The nearest present mothership's closeness to the ship (game_ref.near_of),
@ into G_NEAR: 0 (NEAR_FAR or farther) to 63 (NEAR_CLOSE or nearer),
@ smoothstepped (g_near_smooth); 0 without a ship or from the planet lost.
@ Corrupts R0-R10.
near_frame:
        stmfd   r13!, {r14}
        mov     r7, #0
        ldr     r9, =gv
        ldr     r9, [r9, #GV_FLIGHT]
        cmp     r9, #0
        beq     nf_done
        ldr     r0, [r12, #G_PHASE]
        cmp     r0, #BEAMS
        bge     nf_done
        bl      ship_point              @ R4 R5 R6
        ldr     r8, =NEAR_FAR           @ the nearest so far
        mov     r10, #0
nf_ship:
        add     r0, r12, #G_PRESENT
        ldr     r0, [r0, r10, lsl #2]
        cmp     r0, #0
        beq     nf_next
        mov     r0, #GEOM_WORDS * 4     @ its centre: its geometry's words 50-52
        qmul    r0, r0, r10, r1, r2
        add     r0, r0, r12
        add     r0, r0, #G_MSGEOM
        add     r0, r0, #200
        ldmia   r0, {r1, r2, r3}
        sub     r1, r1, r4
        sub     r2, r2, r5
        sub     r3, r3, r6
        ldr     r0, =NEAR_FAR           @ (each coordinate within it, then the distance)
        .irp    rc, r1, r2, r3
        cmp     \rc, r0
        bge     nf_next
        cmn     \rc, r0
        ble     nf_next
        .endr
        stmfd   r13!, {r4, r5, r6}
        qmul    r4, r1, r1, r5, r6
        qmul    r1, r2, r2, r5, r6
        add     r4, r4, r1
        qmul    r1, r3, r3, r5, r6
        add     r0, r4, r1
        bl      isqrt
        ldmfd   r13!, {r4, r5, r6}
        cmp     r0, r8
        movlo   r8, r0
nf_next:
        add     r10, r10, #1
        cmp     r10, #NSHIPS
        blo     nf_ship
        ldr     r0, =NEAR_FAR
        subs    r0, r0, r8
        ble     nf_done                 @ (none within NEAR_FAR)
        ldr     r1, =NEAR_K
        qmul    r0, r0, r1, r2, r3
        mov     r0, r0, lsr #16
        cmp     r0, #63
        movhi   r0, #63
        ldr     r1, =g_near_smooth
        ldr     r7, [r1, r0, lsl #2]
nf_done:
        str     r7, [r12, #G_NEAR]
        ldmfd   r13!, {pc}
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

@ R0 -> the flight block: the ship's frame, as game_ref.ship_frame. Corrupts R0-R10.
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
        ldr     r1, [r9, #FL_SPACE]     @ (in space, its clearance too)
        cmp     r1, #0
        subne   r0, r0, #1 << 17
        strne   r0, [r9, #FL_CAM_CLEAR]
        mov     r0, #INVULN_FRAMES
        str     r0, [r12, #G_INVULN]
        bl      respawn_reset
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
        ldr     r0, [r9, #FL_GROUND]    @ below the ground, or in a mothership: destroyed
        ldr     r1, [r9, #FL_ALT]
        cmp     r1, r0, lsl #4
        blt     sf_crash
        bl      in_mothership
        ldr     r0, [r9, #FL_GROUND]
        ldr     r1, [r9, #FL_ALT]
        bne     4f
sf_crash:
        bl      kill_ship               @ (flown in: it bursts at once, game_ref.crash_ship)
        mov     r0, #SHRAP_START
        str     r0, [r12, #G_DEAD]
        sound   SND_SHIP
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
@ TAIL_STEP behind it; the nearest raider or foe (a raider of equals) within
@ reach of the head's new stretch is destroyed, and the beam ends at it.
@ Corrupts R0-R10.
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
        str     r1, [r0, #GV_BESTF]
        str     r1, [r0, #GV_BESTM]
        ldr     r1, =LASER_HIT2
        str     r1, [r0, #GV_HIT2]
        mov     r8, #0
bf_r:   add     r9, r12, #G_RAIDERS     @ each raider about
        mov     r0, #RAIDER_BYTES
        qmul    r0, r0, r8, r1, r2
        add     r9, r9, r0
        ldr     r0, [r9, #R_STATE]
        cmp     r0, #FREE
        beq     bf_rn
        bl      game_position
        bl      beam_reaches            @ within reach of the head's new stretch?
        bne     bf_rn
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
        mov     r8, #0
bf_f:   add     r9, r12, #G_FOES        @ then each foe about (nearer: it; a raider of equals)
        mov     r0, #FOE_BYTES
        qmul    r0, r0, r8, r1, r2
        add     r9, r9, r0
        ldr     r0, [r9, #F_KIND]
        cmp     r0, #0
        beq     bf_fn
        bl      foe_position
        bl      beam_reaches
        bne     bf_fn
        ldr     r1, =gv
        ldr     r0, [r1, #GV_BEST]
        ldr     r2, [r1, #GV_BESTF]
        and     r0, r0, r2              @ (both -1: none yet)
        cmp     r0, #0
        blt     2f
        ldr     r0, [r1, #GV_BESTT]
        cmp     r7, r0
        bge     bf_fn
2:      mvn     r0, #0
        str     r0, [r1, #GV_BEST]
        str     r8, [r1, #GV_BESTF]
        str     r7, [r1, #GV_BESTT]
bf_fn:  add     r8, r8, #1
        cmp     r8, #MAX_FOES
        blo     bf_f
        ldr     r0, [r12, #G_PHASE]     @ in space, the motherships' apexes (nearer still)
        cmp     r0, #SPACE
        bne     bf_hits
        ldr     r1, =gv
        ldr     r0, =APEX_HIT2
        str     r0, [r1, #GV_HIT2]
        mov     r8, #0
bf_m:   add     r0, r12, #G_PRESENT
        ldr     r0, [r0, r8, lsl #2]
        cmp     r0, #0
        beq     bf_mn
        mov     r0, #SHIP_BYTES         @ its weak spot (its dock) first
        qmul    r0, r0, r8, r1, r2
        add     r0, r12, r0
        add     r0, r0, #G_SHIPS
        add     r0, r0, #S_DOCK
        ldmia   r0, {r4, r5, r6}
        bl      beam_reaches
        bne     bf_hull
        bl      bf_nearer
        bne     bf_hull
        mov     r0, #0
        b       bf_best
bf_hull:                                @ else its hull: the beam's nearest to its centre
        ldr     r1, =gv
        mvn     r0, #0x80000000         @ (any miss)
        str     r0, [r1, #GV_HIT2]
        mov     r0, #SHIP_BYTES
        qmul    r0, r0, r8, r1, r2
        add     r0, r12, r0
        add     r0, r0, #G_SHIPS
        add     r0, r0, #S_CENTRE
        ldmia   r0, {r4, r5, r6}
        bl      beam_reaches
        ldr     r1, =gv
        ldr     r0, =APEX_HIT2
        str     r0, [r1, #GV_HIT2]
        bne     bf_mn
        bl      bf_nearer
        bne     bf_mn
        ldr     r0, =GEOM_WORDS * 4     @ inside: |miss . a| over its axes at most HULL2
        qmul    r9, r8, r0, r1, r2
        add     r9, r9, r12
        add     r9, r9, #G_MSGEOM
        ldr     r10, =lw
        mov     r6, #0
        .irp    v, 0, 24, 36            @ (vertices 0, 2, 3: u, e1, e2)
        mov     r5, #0
        .irp    c, 0, 4, 8
        ldr     r0, [r9, #\v + \c]
        ldr     r1, [r9, #200 + \c]
        sub     r0, r0, r1
        ldr     r1, [r10, #\c]
        qmul    r0, r0, r1, r2, r3
        add     r5, r5, r0
        .endr
        cmp     r5, #0
        rsblt   r5, r5, #0
        add     r6, r6, r5
        .endr
        ldr     r0, =HULL2
        cmp     r6, r0
        bgt     bf_mn
        mov     r0, #1
bf_best:
        ldr     r1, =gv
        str     r0, [r1, #GV_HULL]
        mvn     r0, #0
        str     r0, [r1, #GV_BEST]
        str     r0, [r1, #GV_BESTF]
        str     r8, [r1, #GV_BESTM]
        str     r7, [r1, #GV_BESTT]
bf_mn:  add     r8, r8, #1
        cmp     r8, #NSHIPS
        blo     bf_m
bf_hits:
        ldr     r1, =gv
        ldr     r0, [r1, #GV_BESTM]
        cmp     r0, #0
        blt     5f
        ldr     r10, [r1, #GV_LEN]      @ hit at its apex: where, along the beam
        ldr     r7, [r1, #GV_BESTT]
        .irp    c, 0, 4, 8
        ldr     r2, [r10, #12 + \c]
        qmul    r2, r2, r7, r3, r4
        ldr     r3, [r10, #\c]
        add     r3, r3, r2, asr #14
        str     r3, [r13, #-4]!
        .endr
        ldmfd   r13!, {r4, r5, r6}      @ (pushed x, y, z: popped z, y, x)
        mov     r2, r4
        mov     r4, r6
        mov     r6, r2
        ldr     r1, =gv
        ldr     r1, [r1, #GV_HULL]
        cmp     r1, #0
        bne     6f
        bl      hit_mothership
        b       4f
6:      bl      hull_hit                @ its hull: no harm
        b       4f
5:      ldr     r0, [r1, #GV_BESTF]
        cmp     r0, #0
        blt     3f
        bl      kill_foe                @ destroyed; the beam ends at it
        b       4f
3:      ldr     r9, [r1, #GV_BEST]
        cmp     r9, #0
        blt     bf_next
        bl      kill_raider             @ destroyed; the beam ends at it
4:      ldr     r1, =gv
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

@ R7 = t along the beam: EQ if nearer than the best hit so far (or none), else
@ NE. Keeps R3-R14.
bf_nearer:
        ldr     r1, =gv
        ldr     r0, [r1, #GV_BEST]
        ldr     r2, [r1, #GV_BESTF]
        and     r0, r0, r2
        ldr     r2, [r1, #GV_BESTM]
        and     r0, r0, r2              @ (all -1: none yet)
        cmp     r0, #0
        bge     1f
        cmp     r0, r0
        mov     pc, r14
1:      ldr     r0, [r1, #GV_BESTT]
        cmp     r7, r0
        movlt   r0, #0
        movge   r0, #1
        cmp     r0, #0
        mov     pc, r14

@ R4 R5 R6 = where (world): a mothership's hull hit, away from its weak spot
@ (game_ref.hull_hit): a spark and a clunk, no harm. Corrupts R0-R8.
hull_hit:
        stmfd   r13!, {r14}
        sound   SND_CLUNK
        ldr     r0, =g_bursts + 9 * BURST_BYTES
        bl      explode_at
        ldmfd   r13!, {pc}

@ R4 R5 R6 = a point (world units), GV_LEN -> a beam, GV_LO where its head was:
@ EQ, R7 = t (its distance along the beam), if t is within the head's new
@ stretch and the point within the reach (GV_HIT2: LASER_HIT, or APEX_HIT) of
@ the beam there (game_ref.beams_frame); else NE. Corrupts R0-R7, R10.
beam_reaches:
        ldr     r1, =gv
        ldr     r10, [r1, #GV_LEN]
        ldmia   r10, {r0, r1, r2}       @ off = it - the origin
        sub     r4, r4, r0
        sub     r5, r5, r1
        sub     r6, r6, r2
        mov     r0, #2 * LASER_LEN      @ (out of reach: 16-bit products)
        .irp    rc, r4, r5, r6
        cmp     \rc, r0
        bgt     9f
        cmn     \rc, r0
        blt     9f
        .endr
        ldr     r0, =lw
        stmia   r0, {r4, r5, r6}
        add     r1, r10, #12
        dot28   r7, r0, r1, r2, r3, r4, r5 @ t = off . direction >> 14
        mov     r7, r7, asr #14
        ldr     r2, =gv
        ldr     r3, [r2, #GV_LO]        @ within the head's new stretch?
        cmp     r7, r3
        blt     9f
        ldr     r3, [r10, #B_HEAD]
        cmp     r7, r3
        bgt     9f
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
        ldr     r3, =gv
        ldr     r3, [r3, #GV_HIT2]
        cmp     r2, r3
        bge     9f
        cmp     r0, r0
        mov     pc, r14
9:      movs    r0, #1
        mov     pc, r14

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
@ pyramids), else NE; NE with the planetoid gone (game_ref.inside). R12 -> the
@ game's block. Corrupts R0-R10.
inside_terrain:
        ldr     r0, [r12, #G_GONE]
        cmp     r0, #0
        movnes  r0, #1
        movne   pc, r14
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

@ R9 -> the flight block: the ship's return after a death (game_ref.
@ respawn_reset): stopped; the bullets, mines and baiters gone; on the
@ planetoid, the raiders' captives freed (seeking afresh), every raider and
@ foe scattered from the ship (a swarmer to its far side), its ground looked
@ up, a foe's heading at random; each human carried, falling or in the
@ tractor beam set down on the ground there. Corrupts R0-R8, R10.
respawn_reset:
        stmfd   r13!, {r14}
        mov     r0, #0                  @ stopped
        .irp    w, FL_SPEED, FL_CLIMB, FL_AIM, FL_BANK, FL_RATE, FL_CAM_CLIMB, FL_LANDED
        str     r0, [r9, #\w]
        .endr
        add     r0, r12, #G_SHOTS       @ the bullets and mines gone
        mov     r1, #SHOT_BYTES * MAX_SHOTS
        bl      zero
        add     r0, r12, #G_MINES
        mov     r1, #MINE_BYTES * MAX_MINES
        bl      zero
        add     r8, r12, #G_FOES        @ and the baiters
        mov     r7, #MAX_FOES
1:      ldr     r0, [r8, #F_KIND]
        cmp     r0, #BAITER
        moveq   r0, r8
        moveq   r1, #FOE_BYTES
        bleq    zero
        add     r8, r8, #FOE_BYTES
        subs    r7, r7, #1
        bne     1b
        ldr     r0, [r12, #G_GONE]
        cmp     r0, #0
        ldmnefd r13!, {pc}
        ldr     r10, =rv                @ the ship's u (1.14)
        .irp    c, 0, 4, 8
        ldr     r0, [r9, #FL_U + \c]
        mov     r0, r0, asr #14
        str     r0, [r10, #\c]
        .endr
        add     r8, r12, #G_RAIDERS     @ each raider: its captive freed, seeking, scattered
        mov     r7, #MAX_RAIDERS
2:      ldr     r0, [r8, #R_STATE]
        cmp     r0, #FREE
        beq     3f
        ldr     r0, [r8, #R_CARRY]
        cmp     r0, #0
        blt     4f
        human_dir r1, r0
        add     r2, r8, #R_D
        ldmia   r2, {r2, r3, r4}
        stmia   r1, {r2, r3, r4}
4:      mov     r0, #SEEK
        str     r0, [r8, #R_STATE]
        mvn     r0, #0
        str     r0, [r8, #R_TARGET]
        str     r0, [r8, #R_CARRY]
        mov     r0, #0
        str     r0, [r8, #R_WANDER]
        str     r0, [r8, #R_WANDER + 4]
        str     r0, [r8, #R_WANDER + 8]
        ldr     r0, =SCATTER_NEAR28
        add     r1, r8, #R_D
        bl      scatter
        add     r0, r8, #R_D
        bl      ground
        str     r0, [r8, #R_GROUND]
3:      add     r8, r8, #RAIDER_BYTES
        subs    r7, r7, #1
        bne     2b
        add     r8, r12, #G_FOES        @ each foe scattered (a swarmer far), heading anew
        mov     r7, #MAX_FOES
5:      ldr     r0, [r8, #F_KIND]
        cmp     r0, #0
        beq     6f
        cmp     r0, #SWARMER
        moveq   r0, #0
        ldrne   r0, =SCATTER_NEAR28
        add     r1, r8, #F_D
        bl      scatter
        add     r0, r8, #F_D
        add     r1, r8, #F_H
        str     r7, [r13, #-4]!
        bl      random_tangent
        ldr     r7, [r13], #4
        add     r0, r8, #F_D
        bl      ground
        str     r0, [r8, #F_GROUND]
6:      add     r8, r8, #FOE_BYTES
        subs    r7, r7, #1
        bne     5b
        mov     r8, #0                  @ each human carried, falling or in the beam: set down
7:      add     r0, r12, #G_HUMANS
        ldr     r1, [r0, r8, lsl #2]
        cmp     r1, #CARRIED
        cmpne   r1, #FALLING
        cmpne   r1, #TRACTOR
        bne     8f
        mov     r1, #MOVED
        str     r1, [r0, r8, lsl #2]
        human_dir r0, r8
        bl      ground
        add     r1, r12, #G_HR
        str     r0, [r1, r8, lsl #2]
        mov     r0, #0
        add     r1, r12, #G_HV
        str     r0, [r1, r8, lsl #2]
        add     r1, r12, #G_HDROP
        str     r0, [r1, r8, lsl #2]
        add     r1, r12, #G_HK
        add     r1, r1, r8, lsl #3
        add     r1, r1, r8, lsl #2
        str     r0, [r1]
        str     r0, [r1, #4]
        str     r0, [r1, #8]
8:      add     r8, r8, #1
        cmp     r8, #NHUMANS
        blo     7b
        ldmfd   r13!, {pc}

@ R0 = a dot's threshold (2.28), R1 -> out: a random direction (random_tangent
@ across nothing), negated if its dot with rv (the ship's u, 1.14) is above
@ R0 (game_ref.scatter). Corrupts R0-R6.
scatter:
        stmfd   r13!, {r7, r8, r9, r10, r14}
        mov     r8, r0
        mov     r9, r1
        ldr     r0, =rv + 12            @ (nothing)
        bl      random_tangent
        ldr     r10, =rv
        dot28   r0, r9, r10, r1, r2, r3, r4
        cmp     r0, r8
        ble     1f
        ldmia   r9, {r0, r1, r2}
        rsb     r0, r0, #0
        rsb     r1, r1, #0
        rsb     r2, r2, #0
        stmia   r9, {r0, r1, r2}
1:      ldmfd   r13!, {r7, r8, r9, r10, pc}
        .ltorg

@ R9 -> the flight block -> EQ if the ship is inside a present mothership's
@ octahedron, or within about 0.03 R of it (game_ref.in_mothership), else NE.
@ Corrupts R0-R8, R10.
in_mothership:
        stmfd   r13!, {r14}
        bl      ship_point              @ R4 R5 R6
        mov     r8, #0
im_m:   add     r0, r12, #G_PRESENT
        ldr     r0, [r0, r8, lsl #2]
        cmp     r0, #0
        beq     im_next
        ldr     r0, =GEOM_WORDS * 4
        qmul    r10, r8, r0, r1, r2
        add     r10, r10, r12
        add     r10, r10, #G_MSGEOM
        ldr     r0, [r10, #200]         @ q: the offset from its centre
        sub     r4, r4, r0
        ldr     r0, [r10, #204]
        sub     r5, r5, r0
        ldr     r0, [r10, #208]
        sub     r6, r6, r0
        ldr     r0, =HULL_NEAR          @ (each coordinate within HULL_NEAR)
        .irp    rc, r4, r5, r6
        cmp     \rc, r0
        bge     im_out
        cmn     \rc, r0
        ble     im_out
        .endr
        mov     r7, #0
        .irp    v, 0, 24, 36            @ |q . a| over its axes (vertices 0, 2, 3)
        mov     r14, #0
        .irp    c, 0, 4, 8
        ldr     r0, [r10, #\v + \c]
        ldr     r1, [r10, #200 + \c]
        sub     r0, r0, r1
        .if     \c == 0
        qmul    r0, r0, r4, r2, r3
        .elseif \c == 4
        qmul    r0, r0, r5, r2, r3
        .else
        qmul    r0, r0, r6, r2, r3
        .endif
        add     r14, r14, r0
        .endr
        cmp     r14, #0
        rsblt   r14, r14, #0
        add     r7, r7, r14
        .endr
        ldr     r0, =SHIP_HULL
        cmp     r7, r0
        bgt     im_out
        cmp     r0, r0                  @ inside: EQ
        ldmfd   r13!, {pc}
im_out: ldr     r0, [r10, #200]         @ (the ship's point back)
        add     r4, r4, r0
        ldr     r0, [r10, #204]
        add     r5, r5, r0
        ldr     r0, [r10, #208]
        add     r6, r6, r0
im_next:
        add     r8, r8, #1
        cmp     r8, #NSHIPS
        blo     im_m
        cmp     r8, #0                  @ none: NE
        ldmfd   r13!, {pc}
        .ltorg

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
        mov     r0, #SHOT_NEAR          @ (each coordinate near, first: 16-bit products)
        .irp    rc, r4, r5, r6
        cmp     \rc, r0
        ldmgefd r13!, {pc}
        cmn     \rc, r0
        ldmlefd r13!, {pc}
        .endr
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

@ GV_REC -> a raider, GV_K its slot: perhaps it fires (game_ref.maybe_shoot): if
@ it is still about, its level's raiders shoot and it was seen (drawn) last
@ frame, as shoot_from, with SHOT_ODDS. Corrupts R0-R10.
raider_shoots:
        stmfd   r13!, {r14}
        ldr     r9, =gv
        ldr     r9, [r9, #GV_REC]
        ldr     r0, [r9, #R_STATE]
        cmp     r0, #FREE
        ldmeqfd r13!, {pc}
        ldr     r0, [r12, #G_PHASE]     @ (in space, any level, ESC_ODDS)
        cmp     r0, #SPACE
        beq     1f
        bl      plan_row
        ldr     r1, [r0, #PL_SHOOT]
        cmp     r1, #0
        ldmeqfd r13!, {pc}
1:      ldr     r1, =gv                 @ seen last frame?
        ldr     r0, [r1, #GV_K]
        add     r2, r12, #G_SEEN
        ldr     r2, [r2, r0, lsl #2]
        cmp     r2, #0
        ldmeqfd r13!, {pc}
        bl      game_position           @ the raider's point
        ldr     r0, [r12, #G_PHASE]
        cmp     r0, #SPACE
        ldreq   r0, =ESC_ODDS
        ldrne   r0, =SHOT_ODDS
        bl      shoot_from
        ldmfd   r13!, {pc}

@ R4 R5 R6 = a shooter's point (world; seen last frame), R0 = its odds (a
@ frame, of 2^32): perhaps it fires (game_ref.shoot_from): if the ship flies, a
@ bullet's slot is free and the ship within SHOT_RANGE, then with the odds: a
@ bullet aimed beside the ship (MISS_MIN on, in one of g_miss_dirs across its
@ side and up), at max(the distance, the level's least speed) sixteenths a
@ frame, the ship's velocity added; Planetoid's shooting sound.
@ Corrupts R0-R10.
shoot_from:
        stmfd   r13!, {r14}
        ldr     r1, =gv
        str     r0, [r1, #GV_ODDS]
        ldr     r0, =sw
        stmia   r0, {r4, r5, r6}
        bl      plan_row
        ldr     r0, [r0, #PL_SHOT_SPEED]
        ldr     r1, =gv
        str     r0, [r1, #GV_SPD]
        ldr     r0, [r1, #GV_FLIGHT]
        cmp     r0, #0
        ldmeqfd r13!, {pc}
        bl      flying
        ldmnefd r13!, {pc}
        add     r10, r12, #G_SHOTS      @ a free slot
        mov     r1, #MAX_SHOTS
1:      ldr     r2, [r10, #SH_LIFE]
        cmp     r2, #0
        beq     2f
        add     r10, r10, #SHOT_BYTES
        subs    r1, r1, #1
        bne     1b
        ldmfd   r13!, {pc}
2:      bl      ship_gap                @ the ship within range?
        ldmnefd r13!, {pc}
        bl      rand                    @ the odds
        ldr     r1, =gv
        ldr     r1, [r1, #GV_ODDS]
        cmp     r0, r1
        ldmhsfd r13!, {pc}
        bl      rand                    @ aimed beside the ship: one more word
        mov     r8, r0
        add     r0, r9, #FL_U           @ u and h (1.14)
        ldmia   r0, {r0, r1, r2}
        mov     r0, r0, asr #14
        mov     r1, r1, asr #14
        mov     r2, r2, asr #14
        add     r3, r9, #FL_H
        ldmia   r3, {r3, r4, r5}
        mov     r3, r3, asr #14
        mov     r4, r4, asr #14
        mov     r5, r5, asr #14
        ldr     r6, =sm
        stmia   r6, {r0, r1, r2}        @ u at sm, side = h x u at sm + 12
        qmul    r6, r4, r2, r6, r7
        qmul    r7, r5, r1, r7, r14
        sub     r6, r6, r7
        mov     r6, r6, asr #14
        ldr     r7, =sm + 12
        str     r6, [r7]
        qmul    r6, r5, r0, r6, r7
        qmul    r7, r3, r2, r7, r14
        sub     r6, r6, r7
        mov     r6, r6, asr #14
        ldr     r7, =sm + 16
        str     r6, [r7]
        qmul    r6, r3, r1, r6, r7
        qmul    r7, r4, r0, r7, r14
        sub     r6, r6, r7
        mov     r6, r6, asr #14
        ldr     r7, =sm + 20
        str     r6, [r7]
        and     r0, r8, #15             @ its direction: MISS_DIRS[low 4 bits]
        ldr     r1, =g_miss_dirs
        add     r1, r1, r0, lsl #3
        ldmia   r1, {r6, r7}            @ cos, sin
        mov     r0, r8, lsr #17         @ its size: MISS_MIN + (top 15 bits) MISS_SPAN >> 15
        ldr     r1, =MISS_SPAN
        qmul    r0, r0, r1, r2, r3
        mov     r8, r0, asr #15
        add     r8, r8, #MISS_MIN
        mov     r5, #0                  @ the gap += ((cos side + sin u) >> 14) miss >> 14
4:      ldr     r0, =sm + 12
        ldr     r0, [r0, r5]
        qmul    r0, r0, r6, r1, r2
        ldr     r1, =sm
        ldr     r1, [r1, r5]
        qmul    r1, r1, r7, r2, r3
        add     r0, r0, r1
        mov     r0, r0, asr #14
        qmul    r0, r0, r8, r1, r2
        ldr     r1, =sw + 12
        ldr     r2, [r1, r5]
        add     r2, r2, r0, asr #14
        str     r2, [r1, r5]
        add     r5, r5, #4
        cmp     r5, #12
        blo     4b
        ldr     r0, =sw + 12            @ its length
        ldmia   r0, {r4, r5, r6}
        qmul    r7, r4, r4, r1, r2
        qmul    r8, r5, r5, r1, r2
        add     r7, r7, r8
        qmul    r8, r6, r6, r1, r2
        add     r0, r7, r8
        bl      isqrt
        mov     r8, r0                  @ the distance
        ldr     r1, =gv                 @ the speed: at least the level's
        ldr     r0, [r1, #GV_SPD]
        cmp     r8, r0
        movgt   r0, r8
        str     r0, [r1, #GV_SPD]
        ldr     r0, [r9, #FL_SPEED]     @ the ship's speed: (speed (alt >> 4) >> 16) SHIP_V_K >> 14
        ldr     r2, [r9, #FL_ALT]
        mov     r2, r2, asr #4
        qmul    r0, r0, r2, r3, r4
        mov     r0, r0, asr #16
        ldr     r2, =SHIP_V_K
        qmul    r0, r0, r2, r3, r4
        mov     r0, r0, asr #14
        str     r0, [r1, #GV_VMAG]
        mov     r5, #0                  @ each coordinate
3:      ldr     r0, =sw + 12
        ldr     r0, [r0, r5]
        mov     r1, r8
        bl      sdiv15                  @ the gap's unit, 1.14
        ldr     r1, =gv
        ldr     r2, [r1, #GV_SPD]
        qmul    r0, r0, r2, r3, r4
        mov     r6, r0, asr #14
        add     r0, r9, #FL_H           @ plus the ship's: h vmag >> 14
        ldr     r0, [r0, r5]
        mov     r0, r0, asr #14
        ldr     r2, [r1, #GV_VMAG]
        qmul    r0, r0, r2, r3, r4
        add     r6, r6, r0, asr #14
        add     r0, r10, #12
        str     r6, [r0, r5]
        ldr     r0, =sw                 @ from the raider (sixteenths)
        ldr     r0, [r0, r5]
        mov     r0, r0, lsl #4
        str     r0, [r10, r5]
        add     r5, r5, #4
        cmp     r5, #12
        blo     3b
        mov     r0, #SHOT_LIFE
        str     r0, [r10, #SH_LIFE]
        sound   SND_FIRE
        ldmfd   r13!, {pc}

@ sw = a point (world units): EQ if the ship (GV_FLIGHT, flying) is within
@ SHOT_RANGE of it (each coordinate, then the distance, not 0), as
@ game_ref.ship_gap: sw + 12 the gap from it to the ship, R7 its square, R9 ->
@ the flight block; else NE. Corrupts R0-R9.
ship_gap:
        stmfd   r13!, {r14}
        ldr     r9, =gv
        ldr     r9, [r9, #GV_FLIGHT]
        bl      ship_point
        ldr     r0, =sw
        ldmia   r0, {r1, r2, r3}
        sub     r4, r4, r1              @ the gap, to the ship
        sub     r5, r5, r2
        sub     r6, r6, r3
        mov     r7, #SHOT_RANGE         @ each coordinate within range,
        .irp    rc, r4, r5, r6
        cmp     \rc, r7
        bgt     9f
        cmn     \rc, r7
        blt     9f
        .endr
        add     r0, r0, #12
        stmia   r0, {r4, r5, r6}
        qmul    r7, r4, r4, r1, r2      @ then the distance
        qmul    r8, r5, r5, r1, r2
        add     r7, r7, r8
        qmul    r8, r6, r6, r1, r2
        adds    r7, r7, r8
        beq     9f
        ldr     r1, =SHOT_RANGE2
        cmp     r7, r1
        bgt     9f
        cmp     r0, r0
        ldmfd   r13!, {pc}
9:      movs    r0, #1
        ldmfd   r13!, {pc}

@ Each bullet in flight, as game_ref.shots_frame: a step, a frame less to live;
@ gone when SHOT_FAR out or inside the terrain; else, hitting the flying ship
@ (not invulnerable): gone, SCORE_SHOT, the ship destroyed. Then where the ship
@ is, for the next frame's. Corrupts R0-R10.
shots_frame:
        stmfd   r13!, {r14}
        add     r10, r12, #G_SHOTS
        mov     r0, #MAX_SHOTS
        ldr     r1, =gv
        str     r0, [r1, #GV_I]
sh_loop:
        ldr     r0, [r10, #SH_LIFE]
        cmp     r0, #0
        beq     sh_next
        sub     r0, r0, #1
        str     r0, [r10, #SH_LIFE]
        ldmia   r10, {r0-r5}            @ x y z, vx vy vz
        mov     r7, r0, asr #4          @ where it was (world)
        mov     r8, r1, asr #4
        mov     r9, r2, asr #4
        ldr     r6, =sw
        stmia   r6, {r7, r8, r9}
        add     r0, r0, r3              @ its step
        add     r1, r1, r4
        add     r2, r2, r5
        stmia   r10, {r0, r1, r2}
        mov     r4, r0, asr #4          @ where it is
        mov     r5, r1, asr #4
        mov     r6, r2, asr #4
        mov     r7, #SHOT_FAR           @ far out: gone (in space, SHOT_FAR_SPACE)
        ldr     r0, [r12, #G_GONE]
        cmp     r0, #0
        ldrne   r7, =SHOT_FAR_SPACE
        .irp    rc, r4, r5, r6
        cmp     \rc, r7
        bge     sh_gone
        cmn     \rc, r7
        ble     sh_gone
        .endr
        ldr     r0, =sw + 12
        stmia   r0, {r4, r5, r6}
        stmfd   r13!, {r10}
        bl      inside_terrain          @ in the terrain: gone
        ldmfd   r13!, {r10}
        beq     sh_gone
        ldr     r9, =gv                 @ the ship hit?
        ldr     r9, [r9, #GV_FLIGHT]
        cmp     r9, #0
        beq     sh_next
        bl      flying
        bne     sh_next
        ldr     r0, [r12, #G_INVULN]
        cmp     r0, #0
        bne     sh_next
        stmfd   r13!, {r10}
        bl      shot_hits
        ldmfd   r13!, {r10}
        bne     sh_next
        mov     r0, #0
        str     r0, [r10, #SH_LIFE]
        ldr     r0, [r12, #G_SCORE]
        add     r0, r0, #SCORE_SHOT
        str     r0, [r12, #G_SCORE]
        ldr     r9, =gv
        ldr     r9, [r9, #GV_FLIGHT]
        stmfd   r13!, {r10}
        bl      kill_ship
        ldmfd   r13!, {r10}
        b       sh_next
sh_gone:
        mov     r0, #0
        str     r0, [r10, #SH_LIFE]
sh_next:
        add     r10, r10, #SHOT_BYTES
        ldr     r1, =gv
        ldr     r0, [r1, #GV_I]
        subs    r0, r0, #1
        str     r0, [r1, #GV_I]
        bne     sh_loop
        ldr     r9, [r1, #GV_FLIGHT]    @ where the ship is, for the next frame's
        cmp     r9, #0
        ldmeqfd r13!, {pc}
        bl      ship_point
        add     r0, r12, #G_SHIP_AT
        stmia   r0, {r4, r5, r6}
        ldmfd   r13!, {pc}

@ sw -> a bullet's step (where it was, where it is: world units), R9 -> the
@ flight block: EQ if it passes within SHOT_HIT of the ship's step (G_SHIP_AT
@ to now), as game_ref.shot_hits; else NE. Corrupts R0-R9.
shot_hits:
        stmfd   r13!, {r14}
        bl      ship_point
        ldr     r8, =sw
        ldr     r0, [r8, #12]           @ r1 = now's, relative to the ship
        sub     r4, r0, r4
        ldr     r0, [r8, #16]
        sub     r5, r0, r5
        ldr     r0, [r8, #20]
        sub     r6, r0, r6
        add     r0, r12, #G_SHIP_AT     @ r0 = then's, relative to the ship then
        ldmia   r0, {r0, r1, r2}
        ldr     r3, [r8]
        sub     r0, r3, r0
        ldr     r3, [r8, #4]
        sub     r1, r3, r1
        ldr     r3, [r8, #8]
        sub     r2, r3, r2
        mov     r3, #SHOT_NEAR          @ either far from the ship: no
        .irp    rc, r0, r1, r2, r4, r5, r6
        cmp     \rc, r3
        bge     shh_no
        cmn     \rc, r3
        ble     shh_no
        .endr
        sub     r4, r4, r0              @ d = r1 - r0
        sub     r5, r5, r1
        sub     r6, r6, r2
        add     r3, r8, #24
        stmia   r3, {r0, r1, r2, r4, r5, r6}
        add     r0, r8, #36
        dot28   r7, r0, r0, r1, r2, r3, r4 @ dd
        add     r6, r8, #24
        dot28   r9, r6, r0, r1, r2, r3, r4 @ -ed
        rsbs    r0, r9, #0
        movle   r0, #0                  @ t (0.12): 0, 1, or ed / dd
        ble     2f
        cmp     r0, r7
        movge   r0, #4096
        bge     2f
1:      cmp     r7, #0x8000             @ (humans_ref.crossing: halved to fit 15 bits)
        movhs   r0, r0, asr #1
        movhs   r7, r7, asr #1
        bhs     1b
        mov     r0, r0, lsl #12
        mov     r1, r7
        bl      udiv16
2:      mov     r9, r0
        mov     r7, #0                  @ x = r0 + (d t >> 12); |x|^2
        mov     r5, #0
3:      add     r6, r8, #36
        ldr     r0, [r6, r5]
        qmul    r0, r0, r9, r1, r2
        add     r6, r8, #24
        ldr     r1, [r6, r5]
        add     r0, r1, r0, asr #12
        qmul    r0, r0, r0, r1, r2
        add     r7, r7, r0
        add     r5, r5, #4
        cmp     r5, #12
        blo     3b
        ldr     r0, =SHOT_HIT2
        cmp     r7, r0
        bge     shh_no
        cmp     r0, r0
        ldmfd   r13!, {pc}
shh_no: movs    r0, #1
        ldmfd   r13!, {pc}
        .ltorg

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
        rsb     r3, r2, #MAX_RAIDERS    @ (its slot) not yet seen
        add     r4, r12, #G_SEEN
        mov     r5, #0
        str     r5, [r4, r3, lsl #2]
        add     r1, r12, #G_SHIPS       @ (the station, in the block)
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
        ldr     r0, [r12, #G_PHASE]     @ in space, an escort
        cmp     r0, #SPACE
        bleq    become_escort
        ldmfd   r13!, {r9, pc}

@ R0 -> a direction (1.14) -> R0 = the terrain's radius there, A16 (gone:
@ GONE_GROUND, game_ref.terrain_at). Corrupts R1-R3.
ground:
        ldr     r1, [r12, #G_GONE]
        cmp     r1, #0
        movne   r0, #GONE_GROUND << 4
        movne   pc, r14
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

@ -> R0 -> the level's plan (g_plans; from NPLANS on, the last), as
@ game_ref.plan_of. Corrupts R1-R3.
plan_row:
        ldr     r0, [r12, #G_LEVEL]
        cmp     r0, #NPLANS
        movgt   r0, #NPLANS
        subs    r0, r0, #1
        movlt   r0, #0
        mov     r1, #PLAN_BYTES
        qmul    r0, r0, r1, r2, r3
        ldr     r1, =g_plans
        add     r0, r0, r1
        mov     pc, r14

@ R0 = n: level n begins, as game_ref.start_level: the motherships at the
@ world's stations (stations_home); every 4th level (5, 9, ...), and on a new
@ planetoid, the humans restored (all on the ground where they started, the
@ cargo too); the plan's motherships to arrive, their complements and first
@ launches. Corrupts R0-R7.
start_level:
        stmfd   r13!, {r14}
        str     r0, [r12, #G_LEVEL]
        ldr     r1, =g_ships            @ the world's stations, and their octahedra
        add     r2, r12, #G_SHIPS
        mov     r3, #NSHIPS * SHIP_BYTES
        bl      copy_words
        ldr     r1, =g_geom
        add     r2, r12, #G_MSGEOM
        ldr     r3, =NSHIPS * GEOM_WORDS * 4
        bl      copy_words
        ldr     r1, =g_heads            @ and their drifts' headings
        add     r2, r12, #G_MSH
        mov     r3, #NSHIPS * 12
        bl      copy_words
        ldr     r0, [r12, #G_LEVEL]
        ldr     r1, [r12, #G_NEW_PLANET] @ a new planetoid: its humans
        cmp     r1, #0
        movne   r1, #0
        strne   r1, [r12, #G_NEW_PLANET]
        bne     0f
        subs    r1, r0, #1
        ble     2f
        tst     r1, #3
        bne     2f
0:      ldr     r2, =g_starts
        mov     r3, #0                  @ each human
1:      ldmia   r2!, {r4, r5, r6, r7}   @ its start: direction, height
        human_dir r0, r3
        stmia   r0, {r4, r5, r6}
        add     r0, r12, #G_HR
        str     r7, [r0, r3, lsl #2]
        mov     r4, #GROUND
        add     r0, r12, #G_HUMANS
        str     r4, [r0, r3, lsl #2]
        mov     r4, #0
        add     r0, r12, #G_HV
        str     r4, [r0, r3, lsl #2]
        add     r0, r12, #G_HDROP
        str     r4, [r0, r3, lsl #2]
        add     r0, r12, #G_HK
        add     r0, r0, r3, lsl #3
        add     r0, r0, r3, lsl #2
        str     r4, [r0]
        str     r4, [r0, #4]
        str     r4, [r0, #8]
        add     r3, r3, #1
        cmp     r3, #NHUMANS
        blo     1b
        mvn     r0, #0
        str     r0, [r12, #G_CARGO]
2:      bl      plan_row                @ each mothership: absent, its complement and
        mov     r3, #0                  @ first launch
3:      add     r1, r0, #PL_LEFT
        ldr     r2, [r1, r3, lsl #2]
        add     r1, r12, #G_LEFT
        str     r2, [r1, r3, lsl #2]
        add     r1, r0, #PL_FIRST
        ldr     r2, [r1, r3, lsl #2]
        add     r1, r12, #G_SPAWN
        str     r2, [r1, r3, lsl #2]
        mov     r2, #0
        add     r1, r12, #G_PRESENT
        str     r2, [r1, r3, lsl #2]
        add     r3, r3, #1
        cmp     r3, #NSHIPS
        blo     3b
        mov     r0, #ARRIVE
        str     r0, [r12, #G_PHASE]
        mov     r0, #0
        str     r0, [r12, #G_PHASE_T]
        str     r0, [r12, #G_LEVEL_T]
        ldmfd   r13!, {pc}

@ R0 = a mothership: it warps in or out, a burst at its centre and the
@ warp sound (game_ref.warp). Corrupts R0-R8.
warp:
        stmfd   r13!, {r14}
        sound   SND_WARP
        mov     r1, #SHIP_BYTES
        qmul    r0, r0, r1, r2, r3
        add     r1, r12, #G_SHIPS
        add     r1, r1, #S_CENTRE
        add     r1, r1, r0
        ldmia   r1, {r4, r5, r6}
        ldr     r0, =g_bursts + 4 * BURST_BYTES
        bl      explode_at
        ldmfd   r13!, {pc}

@ The level's phase, but the tally's, as game_ref.level_frame: arriving (the
@ motherships appearing at its end, the bombers and pods launched from them in
@ turn), attacking (each launching its raiders; departing when all are
@ launched and no raider, bomber, pod or swarmer is about, the motherships
@ gone; else, every human lost, the planet lost), departing (then the tally),
@ the planet lost (planet_lost_frame); the level's frames counted. Corrupts
@ R0-R10.
level_frame:
        stmfd   r13!, {r14}
        ldr     r0, [r12, #G_LEVEL_T]
        add     r0, r0, #1
        str     r0, [r12, #G_LEVEL_T]
        ldr     r0, [r12, #G_PHASE]
        cmp     r0, #ATTACK
        beq     lf_attack
        cmp     r0, #DEPART
        beq     lf_depart
        cmp     r0, #BEAMS
        bge     lf_planet
        ldr     r0, [r12, #G_PHASE_T]   @ arriving
        add     r0, r0, #1
        str     r0, [r12, #G_PHASE_T]
        cmp     r0, #WARP_FRAMES
        ldmltfd r13!, {pc}
        mov     r0, #ATTACK
        str     r0, [r12, #G_PHASE]
        mov     r0, #0
        str     r0, [r12, #G_PHASE_T]
        str     r0, [r12, #G_BAIT_T]
        bl      plan_row
        ldr     r9, [r0, #PL_SHIPS]
        mov     r8, #0
1:      cmp     r8, r9
        bhs     lf_launch
        add     r1, r12, #G_PRESENT
        mov     r0, #1
        str     r0, [r1, r8, lsl #2]
        mov     r0, r8
        stmfd   r13!, {r8, r9}
        bl      warp
        ldmfd   r13!, {r8, r9}
        add     r8, r8, #1
        b       1b
lf_launch:                              @ each mothership m: bombers m, m + ships, ...;
        mov     r8, #0                  @ then pods the same
1:      cmp     r8, r9
        ldmhsfd r13!, {pc}
        mov     r7, r8
2:      bl      plan_row
        ldr     r1, [r0, #PL_BOMBERS]
        cmp     r7, r1
        bge     3f
        mov     r0, #BOMBER
        bl      lf_one
        add     r7, r7, r9
        b       2b
3:      mov     r7, r8
4:      bl      plan_row
        ldr     r1, [r0, #PL_PODS]
        cmp     r7, r1
        bge     5f
        mov     r0, #POD
        bl      lf_one
        add     r7, r7, r9
        b       4b
5:      add     r8, r8, #1
        b       1b
@ R0 = a kind, R8 = a mothership: a foe of that kind launched from it. Keeps
@ R7-R9; corrupts R0-R6, R10.
lf_one:
        stmfd   r13!, {r7, r8, r9, r14}
        mov     r1, #SHIP_BYTES
        qmul    r2, r8, r1, r3, r4
        add     r1, r12, #G_SHIPS
        add     r1, r1, r2
        mvn     r2, #0
        bl      launch_foe
        ldmfd   r13!, {r7, r8, r9, pc}
lf_attack:
        bl      ms_drift                @ one a frame, drifting (issue #11)
        bl      alive                   @ none about: the soonest due (the first of
        cmp     r0, #0                  @ them) within EMPTY_LAUNCH (issue #16)
        bne     43f
        mvn     r4, #0x80000000
        mvn     r5, #0
        mov     r6, #0
41:     add     r1, r12, #G_LEFT
        ldr     r0, [r1, r6, lsl #2]
        cmp     r0, #0
        ble     42f
        add     r1, r12, #G_SPAWN
        ldr     r0, [r1, r6, lsl #2]
        cmp     r0, r4
        movlt   r4, r0
        movlt   r5, r6
42:     add     r6, r6, #1
        cmp     r6, #NSHIPS
        blo     41b
        cmp     r5, #0
        blt     43f
        ldr     r0, =EMPTY_LAUNCH
        cmp     r4, r0
        addgt   r1, r12, #G_SPAWN
        strgt   r0, [r1, r5, lsl #2]
43:     mov     r9, #0                  @ each mothership with raiders left: one due?
2:      add     r1, r12, #G_LEFT
        ldr     r0, [r1, r9, lsl #2]
        cmp     r0, #0
        ble     3f
        add     r1, r12, #G_SPAWN
        ldr     r0, [r1, r9, lsl #2]
        subs    r0, r0, #1
        str     r0, [r1, r9, lsl #2]
        bgt     3f
        bl      alive
        ldr     r1, [r12, #G_LEVEL]     @ (fewer about before BUSY_FROM)
        cmp     r1, #BUSY_FROM
        movlt   r1, #EARLY_RAIDERS
        movge   r1, #MAX_RAIDERS
        cmp     r0, r1
        bhs     3f
        mov     r0, r9
        bl      spawn
        add     r1, r12, #G_LEFT
        ldr     r0, [r1, r9, lsl #2]
        sub     r0, r0, #1
        str     r0, [r1, r9, lsl #2]
        bl      plan_row
        ldr     r0, [r0, #PL_INTERVAL]
        add     r1, r12, #G_SPAWN
        str     r0, [r1, r9, lsl #2]
3:      add     r9, r9, #1
        cmp     r9, #NSHIPS
        blo     2b
        add     r1, r12, #G_LEFT        @ all launched, and none about?
        mov     r2, #NSHIPS
        mov     r0, #0
4:      ldr     r3, [r1], #4
        orr     r0, r0, r3
        subs    r2, r2, #1
        bne     4b
        cmp     r0, #0
        bne     lf_lost
        bl      alive
        cmp     r0, #0
        bne     lf_lost
        add     r1, r12, #G_FOES        @ nor bomber, pod or swarmer?
        mov     r2, #MAX_FOES
7:      ldr     r3, [r1], #FOE_BYTES
        sub     r3, r3, #BOMBER
        cmp     r3, #SWARMER - BOMBER
        bls     lf_lost
        subs    r2, r2, #1
        bne     7b
        mov     r0, #DEPART             @ then departing: those present warp out
        str     r0, [r12, #G_PHASE]
        mov     r0, #0
        str     r0, [r12, #G_PHASE_T]
        mov     r8, #0
5:      add     r1, r12, #G_PRESENT
        ldr     r0, [r1, r8, lsl #2]
        cmp     r0, #0
        beq     6f
        mov     r0, #0
        str     r0, [r1, r8, lsl #2]
        mov     r0, r8
        stmfd   r13!, {r8}
        bl      warp
        ldmfd   r13!, {r8}
6:      add     r8, r8, #1
        cmp     r8, #NSHIPS
        blo     5b
        ldmfd   r13!, {pc}
lf_lost:                                @ (not departing) every human lost: the planet lost
        add     r1, r12, #G_HUMANS
        mov     r2, #NHUMANS
1:      ldr     r3, [r1], #4
        cmp     r3, #LOST
        ldmnefd r13!, {pc}
        subs    r2, r2, #1
        bne     1b
        bl      planet_lost
        ldmfd   r13!, {pc}
lf_planet:
        bl      planet_lost_frame
        ldmfd   r13!, {pc}
lf_depart:
        ldr     r0, [r12, #G_PHASE_T]
        add     r0, r0, #1
        str     r0, [r12, #G_PHASE_T]
        cmp     r0, #WARP_FRAMES
        blge    start_tally
        ldmfd   r13!, {pc}

@ Planetoid's tally begins (game_ref.start_tally), on a clean slate
@ (level_reset): the humans not lost to count, the bonus each (100 a level,
@ 500 from level 5). Corrupts R0-R10.
start_tally:
        stmfd   r13!, {r14}
        mov     r0, #TALLY
        str     r0, [r12, #G_PHASE]
        mov     r0, #0
        str     r0, [r12, #G_PHASE_T]
        bl      level_reset
        mov     r0, #0
        str     r0, [r12, #G_TALLIED]
        add     r1, r12, #G_HUMANS
        mov     r2, #NHUMANS
1:      ldr     r3, [r1], #4
        cmp     r3, #LOST
        addne   r0, r0, #1
        subs    r2, r2, #1
        bne     1b
        str     r0, [r12, #G_MEN]
        ldr     r0, [r12, #G_LEVEL]
        cmp     r0, #5
        movgt   r0, #5
        mov     r1, r0, lsl #6          @ 100 the level (64 + 32 + 4)
        add     r1, r1, r0, lsl #5
        add     r1, r1, r0, lsl #2
        str     r1, [r12, #G_BONUS]
        ldmfd   r13!, {pc}

@ Between levels, a clean slate (game_ref.level_reset): each human carried
@ (beneath its raider), falling, in the tractor beam or aboard (beneath the
@ ship) set down on the ground there; no cargo; the raiders, foes, bullets,
@ mines, beams, particles, popups, debris and wrecks gone; the laser cool;
@ none seen; no hits, flashes or whites; a death in progress at its last
@ frame. Corrupts R0-R10.
level_reset:
        stmfd   r13!, {r14}
        add     r9, r12, #G_RAIDERS     @ each raider: its captive beneath it; gone
        mov     r8, #MAX_RAIDERS
        mvn     r7, #0
1:      ldr     r0, [r9, #R_STATE]
        cmp     r0, #FREE
        beq     2f
        ldr     r0, [r9, #R_CARRY]
        cmp     r0, #0
        blt     2f
        human_dir r1, r0
        add     r2, r9, #R_D
        ldmia   r2, {r2, r3, r4}
        stmia   r1, {r2, r3, r4}
2:      mov     r0, #FREE
        str     r0, [r9, #R_STATE]
        str     r7, [r9, #R_TARGET]
        str     r7, [r9, #R_CARRY]
        add     r9, r9, #RAIDER_BYTES
        subs    r8, r8, #1
        bne     1b
        mov     r8, #0                  @ each human carried, falling, in the beam or aboard
3:      add     r0, r12, #G_HUMANS
        ldr     r1, [r0, r8, lsl #2]
        cmp     r1, #CARRIED
        cmpne   r1, #FALLING
        cmpne   r1, #TRACTOR
        cmpne   r1, #CARGO
        bne     5f
        cmp     r1, #CARGO              @ aboard: beneath the ship
        bne     4f
        ldr     r9, =gv
        ldr     r9, [r9, #GV_FLIGHT]
        cmp     r9, #0
        beq     4f
        human_dir r2, r8
        .irp    c, 0, 4, 8
        ldr     r0, [r9, #FL_U + \c]
        mov     r0, r0, asr #14
        str     r0, [r2, #\c]
        .endr
4:      add     r0, r12, #G_HUMANS      @ on the ground there
        mov     r1, #MOVED
        str     r1, [r0, r8, lsl #2]
        human_dir r0, r8
        bl      ground
        add     r1, r12, #G_HR
        str     r0, [r1, r8, lsl #2]
        mov     r0, #0
        add     r1, r12, #G_HV
        str     r0, [r1, r8, lsl #2]
        add     r1, r12, #G_HDROP
        str     r0, [r1, r8, lsl #2]
        add     r1, r12, #G_HK
        add     r1, r1, r8, lsl #3
        add     r1, r1, r8, lsl #2
        str     r0, [r1]
        str     r0, [r1, #4]
        str     r0, [r1, #8]
5:      add     r8, r8, #1
        cmp     r8, #NHUMANS
        blo     3b
        mvn     r0, #0
        str     r0, [r12, #G_CARGO]
        ldr     r10, =lr_zero           @ everything in flight, and the rest
6:      ldmia   r10!, {r0, r1}
        cmp     r1, #0
        beq     7f
        add     r0, r12, r0
        bl      zero
        b       6b
7:      mov     r0, #0
        str     r0, [r12, #G_DEBRIS]
        str     r0, [r12, #G_COOL]
        ldr     r0, [r12, #G_DEAD]      @ a death in progress: at its last frame
        cmp     r0, #1
        movgt   r0, #1
        strgt   r0, [r12, #G_DEAD]
        ldmfd   r13!, {pc}
lr_zero:                                @ (offset, bytes) each, then 0, 0
        .word   G_BEAMS, 4 * BEAM_WORDS * MAX_BEAMS, G_PARTICLES, PARTICLE_BYTES * MAX_PARTICLES
        .word   G_POPUPS, POPUP_BYTES * MAX_POPUPS, G_SHOTS, SHOT_BYTES * MAX_SHOTS
        .word   G_FOES, FOE_BYTES * MAX_FOES, G_MINES, MINE_BYTES * MAX_MINES
        .word   G_WSEGS, WRECK_SHIP_BYTES * NSHIPS, G_SEEN, 4 * NSEEN, G_HP, 4 * NSHIPS
        .word   G_FLASH, 4 * NSHIPS, G_WHITE, 4 * NSHIPS, G_WRECK, 4 * NSHIPS, 0, 0
        .ltorg

@ R1 -> words, R2 -> where to, R3 = their bytes (a multiple of 4, not 0):
@ copied. Corrupts R1-R4.
copy_words:
        ldr     r4, [r1], #4
        str     r4, [r2], #4
        subs    r3, r3, #4
        bne     copy_words
        mov     pc, r14

@ R0 -> words, R1 = their bytes (a multiple of 4, not 0): zeroed. Corrupts R0-R2.
zero:
        mov     r2, #0
1:      str     r2, [r0], #4
        subs    r1, r1, #4
        bne     1b
        mov     pc, r14

@ A frame of the tally (game_ref.tally_frame): the next human counted, the
@ bonus scored, until all are; TALLY_PAUSE frames after the last, the next
@ level. Corrupts R0-R7.
tally_frame:
        stmfd   r13!, {r14}
        ldr     r0, [r12, #G_PHASE_T]
        add     r0, r0, #1
        str     r0, [r12, #G_PHASE_T]
        ldr     r1, [r12, #G_TALLIED]
        ldr     r2, [r12, #G_MEN]
        cmp     r1, r2
        bge     1f
        add     r1, r1, #1
        str     r1, [r12, #G_TALLIED]
        ldr     r3, [r12, #G_SCORE]
        ldr     r4, [r12, #G_BONUS]
        add     r3, r3, r4
        str     r3, [r12, #G_SCORE]
1:      cmp     r1, r2
        ldmnefd r13!, {pc}
        add     r2, r2, #TALLY_PAUSE
        cmp     r0, r2
        ldmltfd r13!, {pc}
        ldr     r0, [r12, #G_LEVEL]
        add     r0, r0, #1
        bl      start_level
        ldmfd   r13!, {pc}

@ A life and a smart bomb for each EXTRA_LIFE points the score has passed,
@ while lives are left, with the reward sound (game_ref.extra_lives). Corrupts R0-R3.
extra_lives:
        ldr     r0, [r12, #G_LIVES]
        cmp     r0, #0
        movle   pc, r14
        ldr     r1, [r12, #G_SCORE]
        ldr     r2, [r12, #G_NEXT_LIFE]
        cmp     r1, r2
        movlt   pc, r14
        add     r0, r0, #1
        str     r0, [r12, #G_LIVES]
        ldr     r0, [r12, #G_BOMBS]     @ and a smart bomb
        add     r0, r0, #1
        str     r0, [r12, #G_BOMBS]
        ldr     r3, =EXTRA_LIFE
        add     r2, r2, r3
        str     r2, [r12, #G_NEXT_LIFE]
        sound   SND_REWARD
        b       extra_lives

@ R9 -> a raider, R5 = 1 (the motherships present) or 0 (all) -> R6 -> the
@ nearest's station (G_SHIPS) (the first of equals), or 0 if none. Corrupts R0-R8,
@ R10.
nearest_ship:
        stmfd   r13!, {r14}
        mov     r6, #0
        mov     r8, #1 << 31
        add     r10, r12, #G_SHIPS
        add     r14, r12, #G_PRESENT
1:      ldr     r0, [r14], #4
        cmp     r5, #0
        beq     2f
        cmp     r0, #0
        beq     3f
2:      add     r0, r9, #R_D
        dot28   r7, r10, r0, r1, r2, r3, r4
        cmp     r7, r8
        movgt   r8, r7
        movgt   r6, r10
3:      add     r10, r10, #SHIP_BYTES
        add     r0, r12, #G_SHIPS
        add     r0, r0, #NSHIPS * SHIP_BYTES
        cmp     r10, r0
        blo     1b
        ldmfd   r13!, {pc}
        .ltorg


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
        cmp     r0, #ESCORT
        beq     rf_escort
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
        bl      plan_row                @ (the level's seeking step)
        add     r2, r0, #PL_SEEK
        add     r0, r9, #R_D
        mov     r1, r10
        bl      towards
        ldr     r6, [r13], #4
        add     r0, r9, #R_D
        dot28   r7, r0, r10, r1, r2, r3, r4 @ c28
        bl      plan_row                @ near it: down to hover, else cruise, at the
        ldr     r1, [r0, #PL_CLIMB]     @ level's climb
        ldr     r2, =NEAR_COS28
        cmp     r7, r2
        movgt   r0, r6
        ldrle   r0, =gv
        ldrle   r0, [r0, #GV_CRUISE]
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
2:      bl      plan_row                @ (the level's patrolling step)
        add     r2, r0, #PL_PATROL
        add     r0, r9, #R_D
        add     r1, r9, #R_WANDER
        bl      towards
        ldr     r0, =gv
        ldr     r0, [r0, #GV_CRUISE]
        ldr     r1, =CLIMB
        bl      climb_to
        b       rf_clamp
rf_abduct:
        mov     r5, #1                  @ the nearest mothership present (the first of
        bl      nearest_ship            @ equals); none present, the nearest of all
        cmp     r6, #0
        moveq   r5, #0
        bleq    nearest_ship
        mov     r10, r6
        bl      plan_row                @ towards it, up to its dock, at the level's speeds
        add     r2, r0, #PL_CARRY
        add     r0, r9, #R_D
        mov     r1, r10
        bl      towards
        bl      plan_row
        ldr     r1, [r0, #PL_CARRY_CLIMB]
        ldr     r0, [r10, #S_DOCKALT]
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
rf_escort:
        ldr     r0, =gv                 @ (an escort: escort_moves, with a ship)
        ldr     r0, [r0, #GV_FLIGHT]
        cmp     r0, #0
        blne    escort_moves
        ldr     r9, =gv
        ldr     r9, [r9, #GV_REC]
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
@ or to t if nearer (their cosine, or t across d), as game_ref.towards.
@ Corrupts R0-R8.
towards:
        stmfd   r13!, {r9, r10, r14}
        mov     r9, r0
        mov     r10, r1
        mov     r8, r2
        dot28   r7, r9, r10, r1, r2, r3, r4
        ldr     r0, [r8, #8]
        cmp     r7, r0
        blt     1f
t_there:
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
        ldr     r0, [r8, #4]            @ t across d no further than the step: there
        cmp     r5, r0
        ble     t_there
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


@ ---- Planetoid's other enemies (game_ref.foes_frame): bombers and their mines,
@ pods and their swarmers, baiters

@ The foes, slot by slot (game_ref.foes_frame): each its flight (foe_moves), its
@ ground every GROUND_EVERY frames, kept FOE_CLEAR above it; flying into the
@ ship (not invulnerable): both destroyed. Planetoid's swarmer sound now and
@ then while swarmers are about. Then the mines; then, attacking from BAIT_FROM
@ frames into the level (with a ship), a baiter every BAIT_EVERY while fewer
@ than MAX_BAITERS are about. Corrupts R0-R10.
foes_frame:
        stmfd   r13!, {r14}
        mov     r0, #0
        ldr     r1, =fv
        str     r0, [r1, #FV_J]
ff_loop:
        ldr     r1, =fv
        ldr     r0, [r1, #FV_J]
        cmp     r0, #MAX_FOES
        bhs     ff_after
        add     r9, r12, #G_FOES
        mov     r2, #FOE_BYTES
        qmul    r2, r2, r0, r3, r4
        add     r9, r9, r2
        str     r9, [r1, #FV_REC]
        ldr     r2, [r9, #F_KIND]
        cmp     r2, #0
        beq     ff_next
        bl      foe_moves
        ldr     r1, =fv
        ldr     r9, [r1, #FV_REC]
        ldr     r0, [r12, #G_FRAME3]    @ its ground, every third frame
        ldr     r2, [r1, #FV_J]
        add     r0, r0, r2
1:      cmp     r0, #GROUND_EVERY       @ (frame3 + j) mod 3 = 0?
        subhs   r0, r0, #GROUND_EVERY
        bhs     1b
        cmp     r0, #0
        bne     2f
        add     r0, r9, #F_D
        bl      ground
        str     r0, [r9, #F_GROUND]
2:      ldr     r0, [r9, #F_GROUND]     @ never below FOE_CLEAR over it
        ldr     r1, =FOE_CLEAR
        add     r0, r0, r1
        ldr     r1, [r9, #F_ALT]
        cmp     r1, r0
        strlt   r0, [r9, #F_ALT]
        ldr     r0, =gv                 @ into the ship?
        ldr     r0, [r0, #GV_FLIGHT]
        cmp     r0, #0
        beq     ff_next
        bl      flying
        bne     ff_next
        ldr     r0, [r12, #G_INVULN]
        cmp     r0, #0
        bne     ff_next
        bl      foe_position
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
        bge     ff_next
        ldr     r1, =fv                 @ both destroyed
        ldr     r0, [r1, #FV_J]
        bl      kill_foe
        ldr     r9, =gv
        ldr     r9, [r9, #GV_FLIGHT]
        bl      kill_ship
ff_next:
        ldr     r1, =fv
        ldr     r0, [r1, #FV_J]
        add     r0, r0, #1
        str     r0, [r1, #FV_J]
        b       ff_loop
ff_after:
        add     r1, r12, #G_FOES        @ swarmers about: their sound, now and then
        mov     r2, #MAX_FOES
3:      ldr     r3, [r1, #F_KIND]
        cmp     r3, #SWARMER
        beq     4f
        add     r1, r1, #FOE_BYTES
        subs    r2, r2, #1
        bne     3b
        b       5f
4:      bl      rand
        ldr     r1, =SWARM_SND_ODDS
        cmp     r0, r1
        bhs     5f
        sound   SND_SWARMER
5:      bl      mines_frame
        ldr     r0, [r12, #G_PHASE]     @ the baiters' coming
        cmp     r0, #ATTACK
        ldmnefd r13!, {pc}
        ldr     r0, [r12, #G_LEVEL_T]
        ldr     r1, =BAIT_FROM
        cmp     r0, r1
        ldmlefd r13!, {pc}
        ldr     r0, =gv
        ldr     r0, [r0, #GV_FLIGHT]
        cmp     r0, #0
        ldmeqfd r13!, {pc}
        ldr     r0, [r12, #G_BAIT_T]
        sub     r0, r0, #1
        str     r0, [r12, #G_BAIT_T]
        cmp     r0, #0
        ldmgtfd r13!, {pc}
        add     r1, r12, #G_FOES        @ fewer than MAX_BAITERS?
        mov     r2, #MAX_FOES
        mov     r0, #0
6:      ldr     r3, [r1], #FOE_BYTES
        cmp     r3, #BAITER
        addeq   r0, r0, #1
        subs    r2, r2, #1
        bne     6b
        cmp     r0, #MAX_BAITERS
        ldmhsfd r13!, {pc}
        bl      launch_baiter
        ldmfd   r13!, {pc}
        .ltorg

@ R9 -> a foe, FV_J its slot: its flight by its kind (game_ref.foe_moves).
@ Corrupts R0-R10.
foe_moves:
        stmfd   r13!, {r14}
        ldr     r0, [r9, #F_KIND]
        cmp     r0, #POD
        beq     fm_pod
        cmp     r0, #SWARMER
        beq     fm_swarmer
        cmp     r0, #BAITER
        beq     fm_baiter
        ldr     r0, [r9, #F_PH]         @ a bomber: its phase on,
        ldr     r1, =BOMB_PH
        add     r0, r0, r1
        mov     r0, r0, lsl #16
        mov     r0, r0, lsr #16
        str     r0, [r9, #F_PH]
        bl      plan_row                @ along its circle,
        add     r0, r0, #PL_BOMB_STEP
        bl      along_foe
        ldr     r0, [r9, #F_PH]         @ its height on its sine
        bl      sin16
        ldr     r1, =BOMB_AMP
        qmul    r0, r0, r1, r2, r3
        ldr     r1, [r9, #F_BASE]
        add     r0, r1, r0, asr #14
        str     r0, [r9, #F_ALT]
        bl      foe_seen                @ seen: perhaps a mine
        ldmeqfd r13!, {pc}
        bl      foe_position
        bl      lay_mine
        ldmfd   r13!, {pc}
fm_pod: bl      plan_row                @ a pod: along its circle
        add     r0, r0, #PL_POD_STEP
        bl      along_foe
        ldmfd   r13!, {pc}
fm_swarmer:
        ldr     r0, [r9, #F_PH]         @ a swarmer: its phase on
        ldr     r1, =SWARM_PH
        add     r0, r0, r1
        mov     r0, r0, lsl #16
        mov     r0, r0, lsr #16
        str     r0, [r9, #F_PH]
        ldr     r8, =gv
        ldr     r8, [r8, #GV_FLIGHT]
        cmp     r8, #0
        beq     5f
        ldr     r10, =fv + FV_U         @ the ship's up (1.14)
        .irp    c, 0, 4, 8
        ldr     r0, [r8, #FL_U + \c]
        mov     r0, r0, asr #14
        str     r0, [r10, #\c]
        .endr
        add     r0, r9, #F_D
        dot28   r7, r0, r10, r1, r2, r3, r4 @ c28
        ldr     r0, [r9, #F_A]          @ coming: until near it; going: until far
        cmp     r0, #0
        beq     1f
        ldr     r1, =SWARM_NEAR28
        cmp     r7, r1
        movgt   r0, #0
1:      cmp     r0, #0
        bne     2f
        ldr     r1, =SWARM_TURN28
        cmp     r7, r1
        movlt   r0, #1
2:      str     r0, [r9, #F_A]
        cmp     r0, #0
        beq     5f
        mov     r7, r7, asr #14         @ coming: its heading at the ship, (u - c d) / |.|
        ldr     r6, =fv + FV_W
        mov     r5, #0
3:      add     r0, r9, #F_D
        ldr     r0, [r0, r5]
        qmul    r0, r7, r0, r1, r2
        ldr     r1, [r10, r5]
        sub     r0, r1, r0, asr #14
        str     r0, [r6, r5]
        add     r5, r5, #4
        cmp     r5, #12
        blo     3b
        dot28   r0, r6, r6, r1, r2, r3, r4
        bl      isqrt
        movs    r5, r0
        beq     5f
        mov     r7, #0
4:      ldr     r0, [r6, r7]
        mov     r1, r5
        bl      sdiv15
        add     r1, r9, #F_H
        str     r0, [r1, r7]
        add     r7, r7, #4
        cmp     r7, #12
        blo     4b
5:      bl      plan_row                @ along its circle
        add     r0, r0, #PL_SWARM_STEP
        bl      along_foe
        ldr     r8, =gv
        ldr     r8, [r8, #GV_FLIGHT]
        cmp     r8, #0
        ldmeqfd r13!, {pc}
        ldr     r0, [r9, #F_PH]         @ towards the ship's height, on its sine
        bl      sin16
        ldr     r1, =SWARM_AMP
        qmul    r0, r0, r1, r2, r3
        ldr     r1, [r8, #FL_ALT]
        add     r0, r1, r0, asr #14
        ldr     r1, =SWARM_CLIMB
        bl      foe_climb
        ldr     r0, [r9, #F_A]          @ coming and seen: perhaps it shoots
        cmp     r0, #0
        ldmeqfd r13!, {pc}
        bl      foe_seen
        ldmeqfd r13!, {pc}
        bl      foe_position
        ldr     r0, =SWARM_ODDS
        bl      shoot_from
        ldmfd   r13!, {pc}
fm_baiter:
        bl      baiter_moves
        ldmfd   r13!, {pc}
        .ltorg

@ R9 -> a foe, R0 = the height it wants, R1 = its most a frame: its height that
@ far towards it. Corrupts R0, R2.
foe_climb:
        ldr     r2, [r9, #F_ALT]
        sub     r0, r0, r2
        cmp     r0, r1
        movgt   r0, r1
        cmn     r0, r1
        rsblt   r0, r1, #0
        add     r0, r2, r0
        str     r0, [r9, #F_ALT]
        mov     pc, r14

@ FV_J = a foe's slot: NE if it was seen (drawn) last frame, else EQ.
@ Corrupts R0, R1.
foe_seen:
        ldr     r1, =fv
        ldr     r0, [r1, #FV_J]
        add     r1, r12, #G_SEEN
        add     r1, r1, #4 * MAX_RAIDERS
        ldr     r0, [r1, r0, lsl #2]
        cmp     r0, #0
        mov     pc, r14

@ R9 -> a baiter, FV_J its slot: its flight (game_ref.baiter_moves): a station
@ off a forward flank of the ship, kept pace with, swept across the nose now
@ and then, never nearer than BAIT_KEEP, at the height of the ship's beam at
@ its distance; shooting, if seen, on station or sweeping. Corrupts R0-R10.
baiter_moves:
        stmfd   r13!, {r14}
        ldr     r8, =gv
        ldr     r8, [r8, #GV_FLIGHT]
        cmp     r8, #0
        ldmeqfd r13!, {pc}
        ldr     r0, [r9, #F_PH]         @ its phases on
        ldr     r1, =BAIT_WOB_PH
        add     r0, r0, r1
        mov     r0, r0, lsl #16
        mov     r0, r0, lsr #16
        str     r0, [r9, #F_PH]
        ldr     r0, [r9, #F_PH2]
        ldr     r1, =BAIT_DZ_PH
        add     r0, r0, r1
        mov     r0, r0, lsl #16
        mov     r0, r0, lsr #16
        str     r0, [r9, #F_PH2]
        ldr     r0, [r9, #F_C]          @ on station long enough: a sweep
        sub     r0, r0, #1
        str     r0, [r9, #F_C]
        cmp     r0, #0
        bgt     1f
        ldr     r1, [r9, #F_B]
        cmp     r1, #0
        bne     1f
        ldr     r1, [r9, #F_BASE]       @ (its near flag, last frame's)
        cmp     r1, #0
        beq     1f
        ldr     r1, [r9, #F_A]
        cmp     r1, #0
        mvngt   r1, #0
        movle   r1, #1
        str     r1, [r9, #F_B]
        ldr     r0, =BAIT_HOLD_LO
        mov     r1, #BAIT_HOLD_HI - BAIT_HOLD_LO
        bl      rand_range
        str     r0, [r9, #F_C]
1:      ldr     r1, [r9, #F_B]          @ sweeping: on to the other flank
        cmp     r1, #0
        beq     2f
        ldr     r0, [r9, #F_A]
        ldr     r2, =BAIT_SWEEP
        cmp     r1, #0
        addgt   r0, r0, r2
        suble   r0, r0, r2
        ldr     r2, =BAIT_FLANK
        bgt     3f
        cmn     r0, r2
        rsble   r0, r2, #0
        movle   r1, #0
        b       4f
3:      cmp     r0, r2
        movge   r0, r2
        movge   r1, #0
4:      str     r0, [r9, #F_A]
        str     r1, [r9, #F_B]
2:      ldr     r9, =gv                 @ the ship's frame (tv)
        ldr     r9, [r9, #GV_FLIGHT]
        bl      ship_axes
        ldr     r9, =fv
        ldr     r9, [r9, #FV_REC]
        ldr     r0, [r9, #F_A]          @ its bearing: h cos phi + side sin phi
        bl      cos16
        mov     r7, r0
        ldr     r0, [r9, #F_A]
        bl      sin16
        mov     r8, r0
        ldr     r10, =fv + FV_W
        ldr     r6, =tv
        mov     r5, #0
5:      ldr     r0, [r6, r5]
        qmul    r0, r0, r7, r1, r2
        add     r1, r6, #12
        ldr     r1, [r1, r5]
        qmul    r1, r1, r8, r2, r3
        add     r0, r0, r1
        mov     r0, r0, asr #14
        str     r0, [r10, r5]
        add     r5, r5, #4
        cmp     r5, #12
        blo     5b
        ldr     r0, [r9, #F_PH]         @ its station: BAIT_RANGE (give or take) along it
        bl      sin16
        mov     r1, #BAIT_WOB
        qmul    r0, r0, r1, r2, r3
        ldr     r1, =BAIT_RANGE
        add     r4, r1, r0, asr #14
        mov     r0, r4
        bl      cos16
        mov     r7, r0
        mov     r0, r4
        bl      sin16
        mov     r8, r0
        ldr     r6, =fv + FV_T          @ u cos r + bearing sin r, renormalised
        ldr     r4, =tv + 24
        mov     r5, #0
6:      ldr     r0, [r4, r5]
        qmul    r0, r0, r7, r1, r2
        ldr     r1, [r10, r5]
        qmul    r1, r1, r8, r2, r3
        add     r0, r0, r1
        mov     r0, r0, asr #14
        str     r0, [r6, r5]
        add     r5, r5, #4
        cmp     r5, #12
        blo     6b
        mov     r0, r6
        bl      renorm
        ldr     r6, =fv + FV_T
        add     r1, r9, #F_D            @ the gap: the chord, sqrt(2 - 2 d . t)
        dot28   r0, r1, r6, r2, r3, r4, r5
        mov     r1, #1 << 29
        subs    r0, r1, r0, lsl #1
        movmi   r0, #0
        bl      isqrt
        ldr     r1, =32767
        cmp     r0, r1
        movgt   r0, r1
        mov     r7, r0
        ldr     r1, =BAIT_NEAR          @ near it?
        cmp     r0, r1
        movlt   r1, #1
        movge   r1, #0
        str     r1, [r9, #F_BASE]
        ldr     r8, =gv                 @ its step: min(speed + CATCH, gap SETTLE + speed)
        ldr     r8, [r8, #GV_FLIGHT]
        ldr     r0, [r8, #FL_SPEED]
        cmp     r0, #0
        rsblt   r0, r0, #0
        ldr     r1, =SPEED_K14
        qmul    r0, r0, r1, r2, r3
        mov     r6, r0, asr #14
        ldr     r1, =BAIT_CATCH
        add     r5, r6, r1
        ldr     r1, =BAIT_SETTLE
        qmul    r0, r7, r1, r2, r3
        add     r0, r6, r0, asr #15
        cmp     r0, r5
        movgt   r0, r5
        qmul    r1, r0, r0, r2, r3      @ (step_of: cos 1 - s^2 / 2, sin s)
        ldr     r4, =fv + FV_STEP
        mov     r2, #1 << 14
        sub     r2, r2, r1, asr #15
        str     r2, [r4]
        str     r0, [r4, #4]
        mov     r2, #1 << 28
        sub     r2, r2, r1, asr #1
        str     r2, [r4, #8]
        add     r0, r9, #F_D
        ldr     r1, =fv + FV_T
        mov     r2, r4
        bl      towards
        ldr     r10, =tv + 24           @ too near the ship: backed off to BAIT_KEEP
        add     r0, r9, #F_D
        dot28   r7, r0, r10, r1, r2, r3, r4
        ldr     r1, =BAIT_KEEP28
        cmp     r7, r1
        ble     8f
        mov     r7, r7, asr #14
        ldr     r6, =fv + FV_W          @ w = d - c u
        mov     r5, #0
7:      ldr     r0, [r10, r5]
        qmul    r0, r7, r0, r1, r2
        add     r1, r9, #F_D
        ldr     r1, [r1, r5]
        sub     r0, r1, r0, asr #14
        str     r0, [r6, r5]
        add     r5, r5, #4
        cmp     r5, #12
        blo     7b
        dot28   r0, r6, r6, r1, r2, r3, r4
        bl      isqrt
        movs    r5, r0
        beq     8f
        mov     r7, #0                  @ d = u cos K + (w / |w|) sin K, renormalised
9:      ldr     r0, [r6, r7]
        mov     r1, r5
        bl      sdiv15
        ldr     r1, =BAIT_KEEP_S
        qmul    r0, r0, r1, r2, r3
        ldr     r1, [r10, r7]
        ldr     r2, =BAIT_KEEP_C
        qmul    r1, r1, r2, r3, r4
        add     r0, r0, r1
        mov     r0, r0, asr #14
        add     r1, r9, #F_D
        str     r0, [r1, r7]
        add     r7, r7, #4
        cmp     r7, #12
        blo     9b
        add     r0, r9, #F_D
        bl      renorm
8:      ldr     r8, =gv                 @ the beam's tilt (game_ref.beam_tilt)
        ldr     r8, [r8, #GV_FLIGHT]
        ldr     r0, [r8, #FL_AIM]
        ldr     r1, =LASER_SIN
        qmul    r0, r0, r1, r2, r3
        mov     r0, r0, asr #14
        ldr     r1, =LASER_BIAS
        sub     r8, r0, r1              @ sin
        qmul    r7, r8, r8, r2, r3
        mov     r7, r7, asr #15
        rsb     r7, r7, #1 << 14        @ cos
        ldr     r6, =fv + FV_W          @ its direction: h cos + u sin
        ldr     r10, =tv
        mov     r5, #0
10:     ldr     r0, [r10, r5]
        qmul    r0, r0, r7, r1, r2
        add     r1, r10, #24
        ldr     r1, [r1, r5]
        qmul    r1, r1, r8, r2, r3
        add     r0, r0, r1
        mov     r0, r0, asr #14
        str     r0, [r6, r5]
        add     r5, r5, #4
        cmp     r5, #12
        blo     10b
        bl      foe_position            @ its reach: the baiter's distance (at most BAIT_REACH)
        ldr     r10, =tv + 36
        ldmia   r10, {r0, r1, r2}
        sub     r4, r4, r0
        sub     r5, r5, r1
        sub     r6, r6, r2
        qmul    r7, r4, r4, r0, r1
        qmul    r8, r5, r5, r0, r1
        add     r7, r7, r8
        qmul    r8, r6, r6, r0, r1
        add     r0, r7, r8
        bl      isqrt
        cmp     r0, #BAIT_REACH
        movgt   r0, #BAIT_REACH
        mov     r7, r0
        ldr     r6, =fv + FV_W          @ the beam's point there: start + dir reach
        ldr     r8, =fv + FV_T
        mov     r5, #0
11:     ldr     r0, [r6, r5]
        qmul    r0, r0, r7, r1, r2
        ldr     r1, [r10, r5]
        add     r0, r1, r0, asr #14
        str     r0, [r8, r5]
        add     r5, r5, #4
        cmp     r5, #12
        blo     11b
        dot28   r0, r8, r8, r1, r2, r3, r4 @ its height, give or take BAIT_DZ
        bl      isqrt
        mov     r7, r0, lsl #4
        ldr     r0, [r9, #F_PH2]
        bl      sin16
        ldr     r1, =BAIT_DZ
        qmul    r0, r0, r1, r2, r3
        add     r0, r7, r0, asr #14
        ldr     r1, =BAIT_CLIMB
        bl      foe_climb
        ldr     r0, [r9, #F_BASE]       @ on station or sweeping, and seen: perhaps it shoots
        ldr     r1, [r9, #F_B]
        orrs    r0, r0, r1
        ldmeqfd r13!, {pc}
        bl      foe_seen
        ldmeqfd r13!, {pc}
        bl      foe_position
        ldr     r1, [r9, #F_B]
        cmp     r1, #0
        ldrne   r0, =SWEEP_ODDS
        ldreq   r0, =BAIT_ODDS
        bl      shoot_from
        ldmfd   r13!, {pc}
        .ltorg

@ R0 = an angle (16-bit turns) -> R0 = its sine (cos16: cosine), 1.14, from
@ g_sines (game_ref.sin16). Corrupts R1.
cos16:  add     r0, r0, #1 << 14
sin16:  mov     r0, r0, lsl #16
        mov     r0, r0, lsr #22
        ldr     r1, =g_sines
        ldr     r0, [r1, r0, lsl #2]
        mov     pc, r14

@ R0 -> a vector (1.14) near unit length: one Newton step towards it, v (3 -
@ |v|^2) / 2, in place (game_ref.renormalise). Corrupts R1-R6.
renorm:
        dot28   r1, r0, r0, r2, r3, r4, r5
        mov     r2, #3 << 28
        sub     r1, r2, r1
        mov     r1, r1, asr #15
        mov     r6, #0
1:      ldr     r2, [r0, r6]
        qmul    r2, r2, r1, r3, r4
        mov     r2, r2, asr #14
        str     r2, [r0, r6]
        add     r6, r6, #4
        cmp     r6, #12
        blo     1b
        mov     pc, r14

@ R9 -> a foe -> R4 R5 R6 = where it is, world units. Corrupts R0-R3.
foe_position:
        ldr     r0, [r9, #F_ALT]
        mov     r0, r0, asr #4
        ldr     r1, [r9, #F_D]
        qmul    r4, r1, r0, r2, r3
        mov     r4, r4, asr #14
        ldr     r1, [r9, #F_D + 4]
        qmul    r5, r1, r0, r2, r3
        mov     r5, r5, asr #14
        ldr     r1, [r9, #F_D + 8]
        qmul    r6, r1, r0, r2, r3
        mov     r6, r6, asr #14
        mov     pc, r14

@ R9 -> a foe, R0 -> a step (cos, sin 1.14): the foe that step along its
@ heading's great circle (game_ref.along): d cos + h sin, renormalised; h cos -
@ d sin, made across d again and renormalised. Corrupts R0-R8, R10.
along_foe:
        stmfd   r13!, {r14}
        ldmia   r0, {r7, r8}
        ldr     r10, =fv + FV_W         @ d', then h'
        mov     r6, #0
1:      add     r0, r9, r6
        ldr     r1, [r0, #F_D]
        ldr     r2, [r0, #F_H]
        qmul    r3, r1, r7, r4, r5      @ d c + h s
        qmul    r4, r2, r8, r5, r0
        add     r3, r3, r4
        mov     r3, r3, asr #14
        str     r3, [r10, r6]
        qmul    r3, r2, r7, r4, r5      @ h c - d s
        qmul    r4, r1, r8, r5, r0
        sub     r3, r3, r4
        mov     r3, r3, asr #14
        add     r0, r10, #12
        str     r3, [r0, r6]
        add     r6, r6, #4
        cmp     r6, #12
        blo     1b
        mov     r0, r10
        bl      renorm
        add     r0, r10, #12            @ h' less its part along d'
        dot28   r7, r0, r10, r1, r2, r3, r4
        mov     r7, r7, asr #14
        mov     r6, #0
2:      ldr     r1, [r10, r6]
        qmul    r1, r7, r1, r2, r3
        add     r0, r10, #12
        ldr     r2, [r0, r6]
        sub     r2, r2, r1, asr #14
        str     r2, [r0, r6]
        add     r6, r6, #4
        cmp     r6, #12
        blo     2b
        add     r0, r10, #12
        bl      renorm
        ldmia   r10, {r0-r5}
        add     r6, r9, #F_D
        stmia   r6, {r0-r5}
        ldmfd   r13!, {pc}

@ R0 -> d (1.14), R1 -> out: a random unit direction across d (game_ref.
@ random_tangent): a random vector (each coordinate in [-1, 1)) less its part
@ along d, normalised; drawn again if nothing is left. Corrupts R0-R7.
random_tangent:
        stmfd   r13!, {r8, r9, r10, r14}
        mov     r9, r0
        mov     r10, r1
1:      mov     r6, #0
2:      bl      rand
        mov     r0, r0, lsr #17
        sub     r0, r0, #16384
        str     r0, [r10, r6]
        add     r6, r6, #4
        cmp     r6, #12
        blo     2b
        dot28   r7, r10, r9, r1, r2, r3, r4
        mov     r7, r7, asr #14         @ c
        mov     r6, #0
3:      ldr     r0, [r9, r6]
        qmul    r0, r7, r0, r1, r2
        ldr     r1, [r10, r6]
        sub     r1, r1, r0, asr #14
        str     r1, [r10, r6]
        add     r6, r6, #4
        cmp     r6, #12
        blo     3b
        dot28   r0, r10, r10, r1, r2, r3, r4
        bl      isqrt
        movs    r5, r0
        beq     1b
        mov     r6, #0
4:      ldr     r0, [r10, r6]
        mov     r1, r5
        bl      sdiv15
        str     r0, [r10, r6]
        add     r6, r6, #4
        cmp     r6, #12
        blo     4b
        ldmfd   r13!, {r8, r9, r10, pc}

@ R0 = a kind, R1 -> a direction (1.14), R2 = a height (A16; -1: at random, a
@ pod's POD_LOW + POD_SPAN, others' FOE_LOW + FOE_SPAN): a foe into the first
@ free slot, heading a random way across d, its phases at random, not yet seen
@ (game_ref.launch_foe). -> R0 = its slot, or -1 if none was free. Corrupts
@ R0-R8.
launch_foe:
        stmfd   r13!, {r9, r10, r14}
        add     r9, r12, #G_FOES
        ldr     r5, [r12, #G_LEVEL]     @ (fewer slots before BUSY_FROM)
        cmp     r5, #BUSY_FROM
        movlt   r5, #EARLY_FOES
        movge   r5, #MAX_FOES
        mov     r3, #0
1:      ldr     r4, [r9, #F_KIND]
        cmp     r4, #0
        beq     2f
        add     r9, r9, #FOE_BYTES
        add     r3, r3, #1
        cmp     r3, r5
        blo     1b
        mvn     r0, #0
        ldmfd   r13!, {r9, r10, pc}
2:      ldr     r4, =fv
        str     r3, [r4, #FV_LJ]
        str     r0, [r4, #FV_LKIND]
        str     r2, [r4, #FV_LALT]
        ldmia   r1, {r5, r6, r7}        @ its direction
        add     r4, r9, #F_D
        stmia   r4, {r5, r6, r7}
        add     r0, r9, #F_D            @ its heading
        add     r1, r9, #F_H
        bl      random_tangent
        ldr     r4, =fv                 @ its height
        ldr     r0, [r4, #FV_LALT]
        cmp     r0, #0
        bge     3f
        ldr     r0, [r4, #FV_LKIND]
        cmp     r0, #POD
        ldreq   r0, =POD_LOW
        ldreq   r1, =POD_SPAN
        ldrne   r0, =FOE_LOW
        ldrne   r1, =FOE_SPAN
        bl      rand_range
3:      str     r0, [r9, #F_ALT]
        str     r0, [r9, #F_BASE]
        bl      rand                    @ its phases
        mov     r0, r0, lsr #16
        str     r0, [r9, #F_PH]
        str     r0, [r9, #F_PH2]
        mov     r0, #0
        str     r0, [r9, #F_GROUND]
        str     r0, [r9, #F_A]
        str     r0, [r9, #F_B]
        str     r0, [r9, #F_C]
        ldr     r4, =fv
        ldr     r0, [r4, #FV_LKIND]
        str     r0, [r9, #F_KIND]
        ldr     r0, [r4, #FV_LJ]        @ not yet seen
        add     r1, r12, #G_SEEN
        add     r1, r1, #4 * MAX_RAIDERS
        mov     r2, #0
        str     r2, [r1, r0, lsl #2]
        ldmfd   r13!, {r9, r10, pc}
        .ltorg

@ R9 -> the flight block: a smart bomb, if one is left (game_ref.smart_bomb):
@ every raider and foe within SMART_RANGE of the ship destroyed as if shot, in
@ two passes (a pod's swarmers too), raiders then foes by slot; the mines there
@ gone; the background white BLAST_FRAMES. Corrupts R0-R10.
smart_bomb:
        stmfd   r13!, {r14}
        ldr     r0, [r12, #G_BOMBS]
        subs    r0, r0, #1
        ldmltfd r13!, {pc}
        str     r0, [r12, #G_BOMBS]
        mov     r0, #BLAST_FRAMES
        str     r0, [r12, #G_BLAST]
        bl      ship_point              @ where the ship is
        ldr     r0, =sbv
        stmia   r0, {r4, r5, r6}
        mov     r1, #2                  @ two passes (Planetoid's: a pod's swarmers too)
        str     r1, [r0, #SB_PASS]
sb_pass:
        mov     r0, #0                  @ the raiders, by slot
        ldr     r1, =sbv
        str     r0, [r1, #SB_K]
1:      add     r9, r12, #G_RAIDERS
        mov     r1, #RAIDER_BYTES
        qmul    r1, r1, r0, r2, r3
        add     r9, r9, r1
        ldr     r0, [r9, #R_STATE]
        cmp     r0, #FREE
        beq     2f
        bl      game_position
        bl      sb_near
        bleq    kill_raider
2:      ldr     r1, =sbv
        ldr     r0, [r1, #SB_K]
        add     r0, r0, #1
        str     r0, [r1, #SB_K]
        cmp     r0, #MAX_RAIDERS
        blo     1b
        mov     r0, #0                  @ the foes, by slot
        str     r0, [r1, #SB_K]
3:      add     r9, r12, #G_FOES
        mov     r1, #FOE_BYTES
        qmul    r1, r1, r0, r2, r3
        add     r9, r9, r1
        ldr     r0, [r9]                @ (its kind: 0, none)
        cmp     r0, #0
        beq     4f
        bl      foe_position
        bl      sb_near
        bne     4f
        ldr     r0, =sbv
        ldr     r0, [r0, #SB_K]
        bl      kill_foe
4:      ldr     r1, =sbv
        ldr     r0, [r1, #SB_K]
        add     r0, r0, #1
        str     r0, [r1, #SB_K]
        cmp     r0, #MAX_FOES
        blo     3b
        ldr     r0, [r1, #SB_PASS]
        subs    r0, r0, #1
        str     r0, [r1, #SB_PASS]
        bne     sb_pass
        add     r10, r12, #G_MINES      @ the mines there: gone
        mov     r8, #MAX_MINES
5:      ldr     r0, [r10, #12]
        cmp     r0, #0
        beq     6f
        ldmia   r10, {r4, r5, r6}
        bl      sb_near
        moveq   r0, #0
        streq   r0, [r10, #12]
6:      add     r10, r10, #MINE_BYTES
        subs    r8, r8, #1
        bne     5b
        ldmfd   r13!, {pc}

@ R4 R5 R6 = a point (world units) -> EQ if within SMART_RANGE of sbv's (each
@ coordinate, then the distance), else NE. Corrupts R0-R6.
sb_near:
        ldr     r0, =sbv
        ldmia   r0, {r1, r2, r3}
        sub     r4, r4, r1
        sub     r5, r5, r2
        sub     r6, r6, r3
        ldr     r0, =SMART_RANGE
        .irp    rc, r4, r5, r6
        cmp     \rc, r0
        bge     9f
        cmn     \rc, r0
        ble     9f
        .endr
        qmul    r0, r4, r4, r1, r2
        qmul    r1, r5, r5, r2, r3
        add     r0, r0, r1
        qmul    r1, r6, r6, r2, r3
        add     r0, r0, r1
        ldr     r1, =SMART_RANGE2
        cmp     r0, r1
        bge     9f
        cmp     r0, r0
        mov     pc, r14
9:      movs    r0, #1
        mov     pc, r14
        .ltorg

@ R0 = a foe's slot: destroyed (game_ref.kill_foe): the raiders' sounds, its
@ burst, Planetoid's score; a pod releases 5-12 swarmers where it was, into
@ free slots (the rest lost). Corrupts R0-R8.
kill_foe:
        stmfd   r13!, {r9, r14}
        add     r9, r12, #G_FOES
        mov     r1, #FOE_BYTES
        qmul    r1, r1, r0, r2, r3
        add     r9, r9, r1
        sound   SND_HIT
        sound   SND_EXPLODE
        bl      foe_position
        ldr     r7, [r9, #F_KIND]
        cmp     r7, #POD
        ldreq   r0, =g_bursts + 5 * BURST_BYTES @ (a pod's: red, magenta, white)
        ldrne   r0, =g_bursts + 6 * BURST_BYTES
        stmfd   r13!, {r7}
        bl      explode_at
        ldmfd   r13!, {r7}
        ldr     r0, =g_scores
        ldr     r0, [r0, r7, lsl #2]
        ldr     r1, [r12, #G_SCORE]
        add     r1, r1, r0
        str     r1, [r12, #G_SCORE]
        ldr     r0, =fv + FV_KD         @ (where it was)
        add     r1, r9, #F_D
        ldmia   r1, {r1, r2, r3}
        stmia   r0, {r1, r2, r3}
        ldr     r1, [r9, #F_ALT]
        str     r1, [r0, #12]
        ldr     r1, [r9, #F_GROUND]
        str     r1, [r0, #16]
        mov     r0, r9                  @ its slot free
        mov     r1, #FOE_BYTES
        bl      zero
        cmp     r7, #POD
        ldmnefd r13!, {r9, pc}
        bl      spray_axes              @ a pod: its swarmers, sprayed in a cone away from
        bl      rand                    @ the ship (issue #6)
        mov     r0, r0, lsr #29
        and     r0, r0, #POD_SWARM_MASK
        add     r0, r0, #POD_SWARM_MIN
        ldr     r1, =fv
        str     r0, [r1, #FV_N]
1:      ldr     r1, =fv
        ldr     r0, [r1, #FV_N]
        subs    r0, r0, #1
        ldmltfd r13!, {r9, pc}
        str     r0, [r1, #FV_N]
        mov     r0, #SWARMER
        add     r1, r1, #FV_KD
        ldr     r2, [r1, #12]
        bl      launch_foe
        cmp     r0, #0
        ldmltfd r13!, {r9, pc}
        add     r1, r12, #G_FOES        @ its ground: the pod's
        mov     r2, #FOE_BYTES
        qmul    r2, r2, r0, r3, r4
        add     r1, r1, r2
        ldr     r2, =fv + FV_KD + 16
        ldr     r2, [r2]
        str     r2, [r1, #F_GROUND]
        ldr     r8, =cv                 @ its heading: away cos a + side sin a, a within
        ldr     r0, [r8, #24]           @ SWARM_CONE either way (none: as launched)
        cmp     r0, #0
        beq     1b
        mov     r9, r1
        ldr     r0, =-SWARM_CONE
        ldr     r1, =2 * SWARM_CONE
        bl      rand_range
        mov     r6, r0
        bl      cos16
        mov     r7, r0
        mov     r0, r6
        bl      sin16
        mov     r6, r0
        .irp    c, 0, 4, 8
        ldr     r0, [r8, #\c]
        qmul    r0, r0, r7, r1, r2
        ldr     r1, [r8, #12 + \c]
        qmul    r1, r1, r6, r2, r3
        add     r0, r0, r1
        mov     r0, r0, asr #14
        str     r0, [r9, #F_H + \c]
        .endr
        b       1b

@ fv + FV_KD -> a pod's direction (1.14): into cv, its swarmers' cone
@ (game_ref.spray_axes): away from the ship (ship_at) across it, and across
@ both (d x away), 1.14, and 1; or 0 at cv + 24 if the ship is straight above
@ it. Corrupts R0-R8.
spray_axes:
        stmfd   r13!, {r9, r10, r14}
        ldr     r9, =fv + FV_KD
        add     r10, r12, #G_SHIP_AT
        dot28   r0, r10, r9, r1, r2, r3, r4
        mov     r7, r0, asr #14         @ c: the ship's part along d
        ldr     r8, =cv
        .irp    c, 0, 4, 8              @ w = c d - p
        ldr     r0, [r9, #\c]
        qmul    r0, r7, r0, r1, r2
        mov     r0, r0, asr #14
        ldr     r1, [r10, #\c]
        sub     r0, r0, r1
        str     r0, [r8, #\c]
        .endr
        dot28   r0, r8, r8, r1, r2, r3, r4
        bl      isqrt
        movs    r5, r0
        str     r5, [r8, #24]           @ (0: none)
        ldmeqfd r13!, {r9, r10, pc}
        mov     r6, #0                  @ away: w / |w|
1:      ldr     r0, [r8, r6]
        mov     r1, r5
        bl      sdiv15
        str     r0, [r8, r6]
        add     r6, r6, #4
        cmp     r6, #12
        blo     1b
        .irp    k, 0, 1, 2              @ side = d x away
        .if     \k == 0
        ldr     r0, [r9, #4]
        ldr     r1, [r8, #8]
        ldr     r2, [r9, #8]
        ldr     r3, [r8, #4]
        .elseif \k == 1
        ldr     r0, [r9, #8]
        ldr     r1, [r8, #0]
        ldr     r2, [r9, #0]
        ldr     r3, [r8, #8]
        .else
        ldr     r0, [r9, #0]
        ldr     r1, [r8, #4]
        ldr     r2, [r9, #4]
        ldr     r3, [r8, #0]
        .endif
        qmul    r0, r0, r1, r4, r5
        qmul    r2, r2, r3, r4, r5
        sub     r0, r0, r2
        mov     r0, r0, asr #14
        str     r0, [r8, #12 + 4 * \k]
        .endr
        mov     r0, #1
        str     r0, [r8, #24]
        ldmfd   r13!, {r9, r10, pc}
        .ltorg

@ A baiter (game_ref.launch_baiter): from the nearest mothership present,
@ BAIT_ALT high (none: 0.8 rad behind the ship, at its height); its station on
@ a flank at random, its first sweep 4-7 s on; the next BAIT_EVERY on. (No
@ free slot: none.) Corrupts R0-R10.
launch_baiter:
        stmfd   r13!, {r14}
        ldr     r8, =gv
        ldr     r8, [r8, #GV_FLIGHT]
        ldr     r10, =fv + FV_U         @ the ship's up
        .irp    c, 0, 4, 8
        ldr     r0, [r8, #FL_U + \c]
        mov     r0, r0, asr #14
        str     r0, [r10, #\c]
        .endr
        mvn     r6, #0                  @ the nearest present (the first of equals)
        mov     r7, #1 << 31
        mov     r9, #0
        add     r5, r12, #G_SHIPS
1:      add     r0, r12, #G_PRESENT
        ldr     r0, [r0, r9, lsl #2]
        cmp     r0, #0
        beq     2f
        dot28   r0, r5, r10, r1, r2, r3, r4
        cmp     r0, r7
        movgt   r7, r0
        movgt   r6, r9
2:      add     r5, r5, #SHIP_BYTES
        add     r9, r9, #1
        cmp     r9, #NSHIPS
        blo     1b
        ldr     r4, =fv + FV_D
        cmp     r6, #0
        blt     3f
        mov     r0, #SHIP_BYTES
        qmul    r0, r0, r6, r1, r2
        add     r1, r12, #G_SHIPS
        add     r1, r1, r0
        ldmia   r1, {r0, r1, r2}
        stmia   r4, {r0, r1, r2}
        ldr     r2, =BAIT_ALT
        b       5f
3:      mov     r5, #0                  @ none: u cos 0.8 - h sin 0.8, renormalised
4:      ldr     r0, [r10, r5]
        ldr     r1, =BAIT_BEHIND_C
        qmul    r0, r0, r1, r2, r3
        add     r1, r8, #FL_H
        ldr     r1, [r1, r5]
        mov     r1, r1, asr #14
        ldr     r2, =BAIT_BEHIND_S
        qmul    r1, r1, r2, r3, r6
        sub     r0, r0, r1
        mov     r0, r0, asr #14
        str     r0, [r4, r5]
        add     r5, r5, #4
        cmp     r5, #12
        blo     4b
        mov     r0, r4
        bl      renorm
        ldr     r2, [r8, #FL_ALT]
5:      mov     r0, #BAITER
        ldr     r1, =fv + FV_D
        bl      launch_foe
        cmp     r0, #0
        ldmltfd r13!, {pc}
        add     r9, r12, #G_FOES
        mov     r1, #FOE_BYTES
        qmul    r1, r1, r0, r2, r3
        add     r9, r9, r1
        mov     r0, #0                  @ (not near its station)
        str     r0, [r9, #F_BASE]
        bl      rand                    @ its flank
        ldr     r1, =BAIT_FLANK
        tst     r0, #1 << 31
        rsbeq   r1, r1, #0
        str     r1, [r9, #F_A]
        ldr     r0, =BAIT_HOLD_LO
        mov     r1, #BAIT_HOLD_HI - BAIT_HOLD_LO
        bl      rand_range
        str     r0, [r9, #F_C]
        mov     r0, #BAIT_EVERY
        str     r0, [r12, #G_BAIT_T]
        ldmfd   r13!, {pc}
        .ltorg

@ R4 R5 R6 = a bomber's point (world; seen last frame): perhaps a mine there
@ (game_ref.lay_mine): a mine's slot free, the ship flying within SHOT_RANGE,
@ then with odds MINE_ODDS, the level's PL_MINE_LIFE frames. Corrupts R0-R10.
lay_mine:
        stmfd   r13!, {r14}
        ldr     r0, =sw
        stmia   r0, {r4, r5, r6}
        add     r10, r12, #G_MINES      @ a free slot
        mov     r1, #MAX_MINES
1:      ldr     r2, [r10, #12]
        cmp     r2, #0
        beq     2f
        add     r10, r10, #MINE_BYTES
        subs    r1, r1, #1
        bne     1b
        ldmfd   r13!, {pc}
2:      ldr     r0, =gv
        ldr     r0, [r0, #GV_FLIGHT]
        cmp     r0, #0
        ldmeqfd r13!, {pc}
        bl      flying
        ldmnefd r13!, {pc}
        bl      ship_gap
        ldmnefd r13!, {pc}
        bl      rand
        ldr     r1, =MINE_ODDS
        cmp     r0, r1
        ldmhsfd r13!, {pc}
        bl      plan_row
        ldr     r4, [r0, #PL_MINE_LIFE]
        ldr     r0, =sw
        ldmia   r0, {r1, r2, r3}
        stmia   r10, {r1, r2, r3, r4}
        ldmfd   r13!, {pc}

@ Each mine, hanging still (game_ref.mines_frame): a frame less; touching the
@ flying ship (not invulnerable; swept, as the bullets': shot_hits over the
@ ship's step): gone, SCORE_SHOT, the ship destroyed. Corrupts R0-R10.
mines_frame:
        stmfd   r13!, {r14}
        add     r10, r12, #G_MINES
        mov     r0, #MAX_MINES
        ldr     r1, =gv
        str     r0, [r1, #GV_I]
mf_loop:
        ldr     r0, [r10, #12]
        cmp     r0, #0
        beq     mf_next
        sub     r0, r0, #1
        str     r0, [r10, #12]
        ldr     r9, =gv
        ldr     r9, [r9, #GV_FLIGHT]
        cmp     r9, #0
        beq     mf_next
        bl      flying
        bne     mf_next
        ldr     r0, [r12, #G_INVULN]
        cmp     r0, #0
        bne     mf_next
        ldmia   r10, {r0, r1, r2}       @ its step: none
        ldr     r3, =sw
        stmia   r3!, {r0, r1, r2}
        stmia   r3, {r0, r1, r2}
        stmfd   r13!, {r10}
        bl      shot_hits
        ldmfd   r13!, {r10}
        bne     mf_next
        mov     r0, #0
        str     r0, [r10, #12]
        ldr     r0, [r12, #G_SCORE]
        add     r0, r0, #SCORE_SHOT
        str     r0, [r12, #G_SCORE]
        ldr     r9, =gv
        ldr     r9, [r9, #GV_FLIGHT]
        stmfd   r13!, {r10}
        bl      kill_ship
        ldmfd   r13!, {r10}
mf_next:
        add     r10, r10, #MINE_BYTES
        ldr     r1, =gv
        ldr     r0, [r1, #GV_I]
        subs    r0, r0, #1
        str     r0, [r1, #GV_I]
        bne     mf_loop
        ldmfd   r13!, {pc}
        .ltorg


@ ---- the planet lost (game_ref.planet_lost, planet_lost_frame, victory)

        .equ    PL_M, 0                 @ planet_lost's variables (pl): a mothership,
        .equ    PL_I, 4                 @ its turn among those present,
        .equ    PL_N, 8                 @ how many are present,
        .equ    PL_V, 12                @ a station's direction (3 words)

@ -> R0 = the motherships present. Corrupts R1-R3.
present_count:
        mov     r0, #0
        add     r1, r12, #G_PRESENT
        mov     r2, #NSHIPS
1:      ldr     r3, [r1], #4
        cmp     r3, #0
        addne   r0, r0, #1
        subs    r2, r2, #1
        bne     1b
        mov     pc, r14

@ The last human lost (game_ref.planet_lost): the beams begin; the foes,
@ mines and bullets gone; each mothership present to a station ahead of the
@ ship (none: where it is), its beam's foot, its warp. Corrupts R0-R10.
planet_lost:
        stmfd   r13!, {r14}
        mov     r0, #BEAMS
        str     r0, [r12, #G_PHASE]
        mov     r0, #0
        str     r0, [r12, #G_PHASE_T]
        add     r0, r12, #G_FOES
        mov     r1, #FOE_BYTES * MAX_FOES
        bl      zero
        add     r0, r12, #G_MINES
        mov     r1, #MINE_BYTES * MAX_MINES
        bl      zero
        add     r0, r12, #G_SHOTS
        mov     r1, #SHOT_BYTES * MAX_SHOTS
        bl      zero
        bl      present_count
        ldr     r1, =pl
        str     r0, [r1, #PL_N]
        mov     r0, #0
        str     r0, [r1, #PL_M]
        str     r0, [r1, #PL_I]
plm_loop:
        ldr     r1, =pl
        ldr     r0, [r1, #PL_M]
        cmp     r0, #NSHIPS
        ldmhsfd r13!, {pc}
        add     r2, r12, #G_PRESENT
        ldr     r2, [r2, r0, lsl #2]
        cmp     r2, #0
        beq     plm_next
        ldr     r9, =gv
        ldr     r9, [r9, #GV_FLIGHT]
        cmp     r9, #0
        beq     plm_foot
        bl      ship_axes               @ tv: h, side, u
        ldr     r1, =pl                 @ the spread: g_spread[n][i]
        ldr     r0, [r1, #PL_N]
        ldr     r2, [r1, #PL_I]
        add     r0, r2, r0, lsl #2
        ldr     r2, =g_spread
        ldr     r8, [r2, r0, lsl #2]
        ldr     r10, =tv
        add     r9, r1, #PL_V
        mov     r5, #0                  @ v = u C + h S + side b
1:      add     r0, r10, #24
        ldr     r0, [r0, r5]
        ldr     r1, =STATION_C
        qmul    r6, r0, r1, r2, r3
        ldr     r0, [r10, r5]
        ldr     r1, =STATION_S
        qmul    r0, r0, r1, r2, r3
        add     r6, r6, r0
        add     r0, r10, #12
        ldr     r0, [r0, r5]
        qmul    r0, r0, r8, r2, r3
        add     r6, r6, r0
        mov     r6, r6, asr #14
        str     r6, [r9, r5]
        add     r5, r5, #4
        cmp     r5, #12
        blo     1b
        dot28   r0, r9, r9, r1, r2, r3, r4 @ unit: v / |v|
        bl      isqrt
        mov     r5, r0
        mov     r6, #0
2:      ldr     r0, [r9, r6]
        mov     r1, r5
        bl      sdiv15
        str     r0, [r9, r6]
        add     r6, r6, #4
        cmp     r6, #12
        blo     2b
        ldr     r1, =pl
        ldr     r0, [r1, #PL_M]
        add     r1, r1, #PL_V
        bl      ms_build
plm_foot:
        ldr     r1, =pl                 @ its beam's foot: the terrain beneath it
        ldr     r0, [r1, #PL_M]
        mov     r1, #SHIP_BYTES
        qmul    r0, r0, r1, r2, r3
        add     r0, r0, r12
        add     r0, r0, #G_SHIPS
        bl      ground
        mov     r0, r0, asr #4
        ldr     r1, =pl
        ldr     r2, [r1, #PL_M]
        add     r3, r12, #G_FOOT
        str     r0, [r3, r2, lsl #2]
        mov     r0, r2
        bl      warp
        ldr     r1, =pl
        ldr     r0, [r1, #PL_I]
        add     r0, r0, #1
        str     r0, [r1, #PL_I]
plm_next:
        ldr     r1, =pl
        ldr     r0, [r1, #PL_M]
        add     r0, r0, #1
        str     r0, [r1, #PL_M]
        b       plm_loop

@ The motherships' sweeps (game_ref.sweeps_frame, issue #5): each present
@ one's frames left counted down (at 0, the next in SWEEP_EVERY); at SWEEP_SPAN
@ its middle's offsets kept; from there the mutant sound every MUTANT_EVERY;
@ turning, the ship (flying, vulnerable) destroyed if within SWEEP_HIT of a
@ beam at any of SWEEP_SUB steps along the frame's turn; its octahedron turned
@ to the frame's end (twist_geom). Corrupts R0-R10.
        .equ    SV_M, 0                 @ sv: the next mothership; the frame's turn
        .equ    SV_A0, 4                @ from, to; the step; the beam;
        .equ    SV_A1, 8
        .equ    SV_J, 12
        .equ    SV_K, 16
        .equ    SV_S, 20                @ the ship's point (3 words);
        .equ    SV_P, 32                @ a beam's apex, its direction (3 words each)
        .equ    SV_B, 44
        .equ    SV_Q, 56                @ (swept: the offset, the miss)
sweeps_frame:
        stmfd   r13!, {r14}
        ldr     r1, =sv
        mov     r0, #0
        str     r0, [r1, #SV_M]
sw_m:   ldr     r1, =sv
        ldr     r0, [r1, #SV_M]
        cmp     r0, #NSHIPS
        ldmhsfd r13!, {pc}
        add     r2, r0, #1
        str     r2, [r1, #SV_M]
        add     r1, r12, #G_PRESENT
        ldr     r1, [r1, r0, lsl #2]
        cmp     r1, #0
        beq     sw_m
        bl      sweep_rec               @ R10 -> its sweep, R9 -> its octahedron
        ldr     r1, [r10]
        subs    r1, r1, #1
        str     r1, [r10]
        bgt     1f
        ldr     r0, =SWEEP_EVERY_LO     @ the next
        ldr     r1, =SWEEP_EVERY_HI - SWEEP_EVERY_LO
        bl      rand_range
        str     r0, [r10]
        b       sw_m
1:      cmp     r1, #SWEEP_SPAN         @ its middle's offsets kept
        bne     2f
        .irp    c, 0, 4, 8
        ldr     r2, [r9, #24 + \c]
        ldr     r3, [r9, #200 + \c]
        sub     r2, r2, r3
        str     r2, [r10, #4 + \c]
        ldr     r2, [r9, #36 + \c]
        sub     r2, r2, r3
        str     r2, [r10, #16 + \c]
        .endr
2:      cmp     r1, #SWEEP_SPAN
        bgt     sw_m
        tst     r1, #MUTANT_EVERY - 1
        bne     3f
        sound   SND_MUTANT
3:      cmp     r1, #SWEEP_TURN
        bgt     sw_m
        rsb     r1, r1, #SWEEP_TURN     @ k: the frame's turn, from a0 to a1
        ldr     r2, =g_sweep_ang
        ldr     r3, [r2, r1, lsl #2]
        add     r1, r1, #1
        ldr     r4, [r2, r1, lsl #2]
        ldr     r1, =sv
        str     r3, [r1, #SV_A0]
        str     r4, [r1, #SV_A1]
        ldr     r9, =gv                 @ the ship flying and vulnerable?
        ldr     r9, [r9, #GV_FLIGHT]
        cmp     r9, #0
        beq     sw_twist
        bl      flying
        bne     sw_twist
        ldr     r0, [r12, #G_INVULN]
        cmp     r0, #0
        bne     sw_twist
        bl      ship_point
        ldr     r1, =sv
        add     r0, r1, #SV_S
        stmia   r0, {r4, r5, r6}
        mov     r0, #1
        str     r0, [r1, #SV_J]
sw_j:   ldr     r1, =sv                 @ each step: a0 + (a1 - a0) j / SWEEP_SUB
        ldr     r0, [r1, #SV_J]
        cmp     r0, #SWEEP_SUB
        bhi     sw_twist
        mov     r2, #0
        str     r2, [r1, #SV_K]
sw_k:   ldr     r1, =sv                 @ each beam
        ldr     r2, [r1, #SV_K]
        cmp     r2, #4
        bhs     sw_jn
        add     r3, r2, #1
        str     r3, [r1, #SV_K]
        ldr     r0, [r1, #SV_A1]
        ldr     r3, [r1, #SV_A0]
        sub     r0, r0, r3
        ldr     r4, [r1, #SV_J]
        qmul    r0, r0, r4, r5, r6
        add     r0, r3, r0, asr #2
        ldr     r1, [r1, #SV_M]
        sub     r1, r1, #1
        bl      sweep_beam
        bl      swept
        bne     sw_k
        ldr     r9, =gv                 @ hit: destroyed
        ldr     r9, [r9, #GV_FLIGHT]
        bl      kill_ship
        b       sw_twist
sw_jn:  ldr     r1, =sv
        ldr     r0, [r1, #SV_J]
        add     r0, r0, #1
        str     r0, [r1, #SV_J]
        b       sw_j
sw_twist:
        ldr     r1, =sv
        ldr     r0, [r1, #SV_A1]
        ldr     r1, [r1, #SV_M]
        sub     r1, r1, #1
        bl      twist_geom
        b       sw_m
        .ltorg

@ R0 = a mothership -> R10 -> its sweep (G_SWEEP), R9 -> its octahedron
@ (G_MSGEOM). Corrupts R2-R4.
sweep_rec:
        add     r10, r12, #G_SWEEP
        add     r10, r10, r0, lsl #5
        sub     r10, r10, r0, lsl #2
        ldr     r2, =GEOM_WORDS * 4
        qmul    r9, r0, r2, r3, r4
        add     r9, r9, r12
        add     r9, r9, #G_MSGEOM
        mov     pc, r14

@ R0 = an angle (16-bit turns), R1 = a mothership, sv + SV_K - 1 = k: beam k
@ turned that far (game_ref.sweep_beams): its apex into sv + SV_P, its
@ direction into sv + SV_B. Corrupts R0-R10.
sweep_beam:
        stmfd   r13!, {r14}
        mov     r8, r1
        ldr     r7, =sv
        ldr     r2, [r7, #SV_K]
        sub     r2, r2, #1
        add     r0, r0, r2, lsl #14     @ + k quarter turns
        mov     r0, r0, lsl #16
        mov     r0, r0, lsr #16
        mov     r6, r0
        bl      cos16
        mov     r5, r0
        mov     r0, r6
        bl      sin16
        mov     r6, r0
        mov     r0, r8
        bl      sweep_rec
        ldr     r0, [r7, #SV_K]         @ the rise: down for k even, up for odd
        tst     r0, #1                  @ (SV_K is k + 1)
        ldrne   r4, =-SWEEP_U
        ldreq   r4, =SWEEP_U
        mov     r0, #SHIP_BYTES         @ its direction (u): its station's first
        qmul    r8, r8, r0, r1, r2
        add     r8, r8, r12
        add     r8, r8, #G_SHIPS
        .irp    c, 0, 4, 8
        ldr     r0, [r10, #4 + \c]      @ a = (A1 cos + A2 sin) >> 14
        qmul    r0, r0, r5, r1, r2
        ldr     r1, [r10, #16 + \c]
        qmul    r1, r1, r6, r2, r3
        add     r0, r0, r1
        mov     r0, r0, asr #14
        ldr     r1, [r9, #200 + \c]     @ the apex: its centre + a
        add     r1, r1, r0
        str     r1, [r7, #SV_P + \c]
        ldr     r1, =SWEEP_A10          @ the way: a SWEEP_A10 >> 10 + u rise >> 14
        qmul    r0, r0, r1, r2, r3
        mov     r0, r0, asr #10
        ldr     r1, [r8, #\c]
        qmul    r1, r1, r4, r2, r3
        add     r0, r0, r1, asr #14
        str     r0, [r7, #SV_B + \c]
        .endr
        ldmfd   r13!, {pc}
        .ltorg

@ -> EQ if the ship's point (sv + SV_S) is within SWEEP_HIT of the beam at sv +
@ SV_P along sv + SV_B, SWEEP_LEN long (game_ref.swept), else NE. Corrupts
@ R0-R8.
swept:
        ldr     r8, =sv
        ldr     r7, =SWEEP_NEAR
        .irp    c, 0, 4, 8              @ q = s - p, each coordinate within SWEEP_NEAR
        ldr     r0, [r8, #SV_S + \c]
        ldr     r1, [r8, #SV_P + \c]
        sub     r0, r0, r1
        cmp     r0, r7
        bgt     9f
        cmn     r0, r7
        blt     9f
        str     r0, [r8, #SV_Q + \c]
        .endr
        add     r5, r8, #SV_Q           @ t = q . b >> 14, within 0 to SWEEP_LEN
        add     r6, r8, #SV_B
        dot28   r7, r5, r6, r0, r1, r2, r3
        movs    r7, r7, asr #14
        bmi     9f
        ldr     r0, =SWEEP_LEN
        cmp     r7, r0
        bgt     9f
        .irp    c, 0, 4, 8              @ the miss: q - b t >> 14
        ldr     r0, [r8, #SV_B + \c]
        qmul    r0, r0, r7, r1, r2
        ldr     r1, [r8, #SV_Q + \c]
        sub     r1, r1, r0, asr #14
        str     r1, [r8, #SV_Q + \c]
        .endr
        dot28   r0, r5, r5, r1, r2, r3, r4
        ldr     r1, =SWEEP_HIT2
        cmp     r0, r1
        bge     9f
        cmp     r0, r0                  @ EQ
        mov     pc, r14
9:      cmp     r8, #0                  @ NE
        mov     pc, r14
        .ltorg

@ R0 = an angle (16-bit turns), R1 = a mothership: its octahedron turned that
@ far from where its sweep began (game_ref.twist_geom): its middle's vertices
@ its centre plus the kept offsets turned, each face's normal its vertices'
@ offsets summed times FACE_W >> 11, its offset the normal's value at its
@ first vertex. Corrupts R0-R10.
twist_geom:
        stmfd   r13!, {r14}
        mov     r8, r0
        mov     r0, r1
        bl      sweep_rec
        mov     r7, #0                  @ each vertex k + 2
1:      add     r0, r8, r7, lsl #14
        mov     r0, r0, lsl #16
        mov     r0, r0, lsr #16
        mov     r6, r0
        bl      cos16
        mov     r5, r0
        mov     r0, r6
        bl      sin16
        mov     r6, r0
        add     r4, r7, #2              @ (its words: 12 (k + 2))
        add     r4, r4, r4, lsl #1
        add     r4, r9, r4, lsl #2
        .irp    c, 0, 4, 8
        ldr     r0, [r10, #4 + \c]
        qmul    r0, r0, r5, r1, r2
        ldr     r1, [r10, #16 + \c]
        qmul    r1, r1, r6, r2, r3
        add     r0, r0, r1
        ldr     r1, [r9, #200 + \c]
        add     r0, r1, r0, asr #14
        str     r0, [r4, #\c]
        .endr
        add     r7, r7, #1
        cmp     r7, #4
        blo     1b
        ldr     r8, =g_faces            @ each face
        mov     r7, #0
2:      ldrb    r0, [r8], #1            @ its vertices' words
        add     r0, r0, r0, lsl #1
        add     r4, r9, r0, lsl #2
        ldrb    r0, [r8], #1
        add     r0, r0, r0, lsl #1
        add     r5, r9, r0, lsl #2
        ldrb    r0, [r8], #1
        add     r0, r0, r0, lsl #1
        add     r6, r9, r0, lsl #2
        add     r10, r9, #72            @ its normal and offset: words 18 + 4 f
        add     r10, r10, r7, lsl #4
        stmfd   r13!, {r7, r8}
        .irp    c, 0, 4, 8
        ldr     r0, [r4, #\c]
        ldr     r1, [r5, #\c]
        add     r0, r0, r1
        ldr     r1, [r6, #\c]
        add     r0, r0, r1
        ldr     r1, [r9, #200 + \c]
        sub     r0, r0, r1
        sub     r0, r0, r1, lsl #1
        ldr     r1, =FACE_W
        qmul    r0, r0, r1, r2, r3
        mov     r0, r0, asr #11
        str     r0, [r10, #\c]
        .endr
        dot28   r0, r10, r4, r1, r2, r3, r7
        str     r0, [r10, #12]
        ldmfd   r13!, {r7, r8}
        add     r7, r7, #1
        cmp     r7, #8
        blo     2b
        ldmfd   r13!, {pc}
        .ltorg

@ Each mothership m, m modulo GROUND_EVERY = G_FRAME3, present: a drift's step along
@ its great circle (g_drift; as a foe, along_foe), rebuilt there (ms_build):
@ game_ref.drift (issue #11). Corrupts R0-R10.
ms_drift:
        stmfd   r13!, {r14}
        ldr     r0, [r12, #G_FRAME3]
1:      cmp     r0, #NSHIPS
        ldmhsfd r13!, {pc}
        bl      ms_drift_one
        add     r0, r0, #GROUND_EVERY
        b       1b
ms_drift_one:                           @ R0 = the mothership (kept)
        stmfd   r13!, {r0, r14}
        add     r1, r12, #G_PRESENT
        ldr     r1, [r1, r0, lsl #2]
        cmp     r1, #0
        ldmeqfd r13!, {r0, pc}
        ldr     r9, =dv                 @ as a foe: its direction, then its heading
        mov     r1, #SHIP_BYTES
        qmul    r1, r1, r0, r2, r3
        add     r1, r1, r12
        add     r1, r1, #G_SHIPS
        ldmia   r1, {r2, r3, r4}
        add     r5, r9, #F_D
        stmia   r5, {r2, r3, r4}
        add     r1, r12, #G_MSH
        add     r1, r1, r0, lsl #3
        add     r1, r1, r0, lsl #2
        ldmia   r1, {r2, r3, r4}
        add     r5, r9, #F_H
        stmia   r5, {r2, r3, r4}
        ldr     r0, =g_drift
        bl      along_foe
        ldr     r0, [r13]               @ its heading kept
        add     r1, r12, #G_MSH
        add     r1, r1, r0, lsl #3
        add     r1, r1, r0, lsl #2
        add     r5, r9, #F_H
        ldmia   r5, {r2, r3, r4}
        stmia   r1, {r2, r3, r4}
        ldr     r0, [r13]               @ rebuilt there
        add     r1, r9, #F_D
        bl      ms_build
        ldmfd   r13!, {r0, pc}
        .ltorg

@ R0 = a mothership, R1 -> a direction (1.14, unit): its station there and
@ its octahedron built, as motherships_ref.build_int and game_ref.place_ship
@ (G_SHIPS, G_MSGEOM). Corrupts R0-R10.
        .equ    MB_AXES, 0              @ mb: the six axes (u, -u, e1, e2, -e1, -e2),
        .equ    MB_M, 72                @ the mothership
ms_build:
        stmfd   r13!, {r14}
        ldr     r10, =mb
        str     r0, [r10, #MB_M]
        ldmia   r1, {r2, r3, r4}        @ u, -u
        stmia   r10, {r2, r3, r4}
        rsb     r5, r2, #0
        rsb     r6, r3, #0
        rsb     r7, r4, #0
        add     r0, r10, #12
        stmia   r0, {r5, r6, r7}
        movs    r0, r4                  @ e1 = u x ref: (u_y, -u_x, 0) for z, (0, u_z, -u_y) near the poles
        rsbmi   r0, r0, #0
        ldr     r1, =NEAR_POLE
        cmp     r0, r1
        movlt   r5, r3
        rsblt   r6, r2, #0
        movlt   r7, #0
        movge   r5, #0
        movge   r6, r4
        rsbge   r7, r3, #0
        add     r9, r10, #24
        stmia   r9, {r5, r6, r7}
        dot28   r0, r9, r9, r1, r2, r3, r4 @ normalised
        bl      isqrt
        mov     r5, r0
        mov     r6, #0
1:      ldr     r0, [r9, r6]
        mov     r1, r5
        bl      sdiv15
        str     r0, [r9, r6]
        add     r6, r6, #4
        cmp     r6, #12
        blo     1b
        ldmia   r10, {r0, r1, r2}       @ e2 = u x e1
        ldmia   r9, {r3, r4, r5}
        qmul    r6, r1, r5, r7, r8
        qmul    r14, r2, r4, r7, r8
        sub     r6, r6, r14
        mov     r6, r6, asr #14
        str     r6, [r10, #36]
        qmul    r6, r2, r3, r7, r8
        qmul    r14, r0, r5, r7, r8
        sub     r6, r6, r14
        mov     r6, r6, asr #14
        str     r6, [r10, #40]
        qmul    r6, r0, r4, r7, r8
        qmul    r14, r1, r3, r7, r8
        sub     r6, r6, r14
        mov     r6, r6, asr #14
        str     r6, [r10, #44]
        mov     r6, #0                  @ -e1, -e2
2:      add     r0, r10, #24
        ldr     r0, [r0, r6]
        rsb     r0, r0, #0
        add     r1, r10, #48
        str     r0, [r1, r6]
        add     r6, r6, #4
        cmp     r6, #24
        blo     2b
        ldr     r0, [r10, #MB_M]        @ its octahedron's words
        ldr     r1, =GEOM_WORDS * 4
        qmul    r0, r0, r1, r2, r3
        add     r9, r12, r0
        add     r9, r9, #G_MSGEOM
        ldr     r1, =MS_RADIUS          @ the vertices: c + (axis HALF >> 14), c = u RADIUS >> 14
        ldr     r2, =MS_HALF
        mov     r8, #0                  @ (the axis's word)
3:      mov     r7, r8                  @ (its coordinate: r8 mod 12)
4:      cmp     r7, #12
        subhs   r7, r7, #12
        bhs     4b
        ldr     r0, [r10, r7]           @ u's coordinate
        qmul    r3, r0, r1, r4, r5
        ldr     r0, [r10, r8]
        qmul    r0, r0, r2, r4, r5
        mov     r0, r0, asr #14
        add     r0, r0, r3, asr #14
        str     r0, [r9, r8]
        add     r8, r8, #4
        cmp     r8, #72
        blo     3b
        add     r7, r9, #72             @ the faces: normal (its axes summed) FACE_K >> 14, offset
        ldr     r6, =g_faces
        mov     r5, #8
5:      stmfd   r13!, {r5, r6, r7}
        ldrb    r0, [r6]                @ the three vertices' axes (12 bytes each)
        ldrb    r1, [r6, #1]
        ldrb    r2, [r6, #2]
        add     r0, r0, r0, lsl #1
        add     r1, r1, r1, lsl #1
        add     r2, r2, r2, lsl #1
        add     r0, r10, r0, lsl #2
        add     r1, r10, r1, lsl #2
        add     r2, r10, r2, lsl #2
        ldr     r8, =FACE_K
        mov     r14, #0
6:      ldr     r3, [r0, r14]
        ldr     r4, [r1, r14]
        add     r3, r3, r4
        ldr     r4, [r2, r14]
        add     r3, r3, r4
        qmul    r3, r3, r8, r4, r5
        mov     r3, r3, asr #14
        str     r3, [r7, r14]
        add     r14, r14, #4
        cmp     r14, #12
        blo     6b
        ldmfd   r13, {r5, r6, r7}
        ldrb    r0, [r6]                @ its offset: at its first vertex
        add     r0, r0, r0, lsl #1
        add     r0, r9, r0, lsl #2
        dot28   r1, r7, r0, r2, r3, r4, r5
        str     r1, [r7, #12]
        ldmfd   r13!, {r5, r6, r7}
        add     r6, r6, #3
        add     r7, r7, #16
        subs    r5, r5, #1
        bne     5b
        ldmia   r9, {r0, r1, r2, r3, r4, r5} @ the centre: (top + bottom) >> 1
        add     r0, r0, r3
        add     r1, r1, r4
        add     r2, r2, r5
        mov     r0, r0, asr #1
        mov     r1, r1, asr #1
        mov     r2, r2, asr #1
        add     r6, r9, #200
        stmia   r6, {r0, r1, r2}
        ldr     r0, [r10, #MB_M]        @ its station: direction, dock (the bottom), its
        mov     r1, #SHIP_BYTES         @ height, centre
        qmul    r0, r0, r1, r2, r3
        add     r8, r12, r0
        add     r8, r8, #G_SHIPS
        ldmia   r10, {r0, r1, r2}
        stmia   r8, {r0, r1, r2}
        add     r0, r9, #12
        ldmia   r0, {r0, r1, r2}
        add     r3, r8, #12
        stmia   r3, {r0, r1, r2}
        add     r0, r9, #12
        dot28   r1, r0, r0, r2, r3, r4, r5
        mov     r0, r1
        bl      isqrt
        mov     r0, r0, lsl #4
        str     r0, [r8, #24]
        add     r0, r9, #200
        ldmia   r0, {r0, r1, r2}
        add     r3, r8, #28
        stmia   r3, {r0, r1, r2}
        ldmfd   r13!, {pc}
        .ltorg

@ Testing (the quick disc's Z X H: game_ref.lose_planet_now): attacking, every
@ human lost, the motherships present holding at least four raiders. Corrupts
@ R0-R3.
lose_planet_now:
        ldr     r0, [r12, #G_PHASE]
        cmp     r0, #ATTACK
        movne   pc, r14
        add     r1, r12, #G_HUMANS
        mov     r2, #NHUMANS
        mov     r0, #LOST
1:      str     r0, [r1], #4
        subs    r2, r2, #1
        bne     1b
        mvn     r0, #0
        str     r0, [r12, #G_CARGO]
        add     r1, r12, #G_RAIDERS
        mov     r2, #MAX_RAIDERS
2:      ldr     r3, [r1, #R_STATE]
        cmp     r3, #FREE
        movne   r3, #SEEK
        strne   r3, [r1, #R_STATE]
        strne   r0, [r1, #R_TARGET]
        strne   r0, [r1, #R_CARRY]
        add     r1, r1, #RAIDER_BYTES
        subs    r2, r2, #1
        bne     2b
        mov     r2, #0
3:      add     r1, r12, #G_PRESENT
        ldr     r0, [r1, r2, lsl #2]
        cmp     r0, #0
        beq     4f
        add     r1, r12, #G_LEFT
        ldr     r0, [r1, r2, lsl #2]
        cmp     r0, #4
        movlt   r0, #4
        str     r0, [r1, r2, lsl #2]
4:      add     r2, r2, #1
        cmp     r2, #NSHIPS
        blo     3b
        mov     pc, r14

@ Testing (the quick disc's Z X L: game_ref.one_left_now): attacking, one human
@ left, the one nearest a mothership present (its direction's dot with theirs, the
@ greatest; the first of equals), the rest lost; the ship's cargo, if another,
@ gone; a raider carrying or seeking a lost human seeking afresh. Corrupts R0-R3.
one_left_now:
        ldr     r0, [r12, #G_PHASE]
        cmp     r0, #ATTACK
        movne   pc, r14
        stmfd   r13!, {r4-r10, r14}
        mvn     r4, #0                  @ the one kept (none yet)
        mov     r5, #0                  @ its nearness
        mov     r6, #0                  @ each human
1:      add     r0, r12, #G_HUMANS
        ldr     r0, [r0, r6, lsl #2]
        cmp     r0, #LOST
        beq     4f
        mov     r7, #0x80000000         @ its nearness: the greatest dot (none: the least)
        mov     r8, #0
2:      add     r0, r12, #G_PRESENT
        ldr     r0, [r0, r8, lsl #2]
        cmp     r0, #0
        beq     3f
        human_dir r0, r6                @ its direction . the ship's (1.14 each)
        add     r1, r12, #G_SHIPS
        add     r1, r1, r8, lsl #5      @ (SHIP_BYTES: 40)
        add     r1, r1, r8, lsl #3
        dot28   r14, r0, r1, r2, r3, r9, r10
        cmp     r14, r7
        movgt   r7, r14
3:      add     r8, r8, #1
        cmp     r8, #NSHIPS
        blo     2b
        cmp     r4, #0
        blt     0f
        cmp     r7, r5
        ble     4f
0:      mov     r4, r6
        mov     r5, r7
4:      add     r6, r6, #1
        cmp     r6, #NHUMANS
        blo     1b
        cmp     r4, #0
        ldmltfd r13!, {r4-r10, pc}
        add     r1, r12, #G_HUMANS      @ the rest lost
        mov     r0, #LOST
        mov     r6, #0
5:      cmp     r6, r4
        strne   r0, [r1, r6, lsl #2]
        add     r6, r6, #1
        cmp     r6, #NHUMANS
        blo     5b
        ldr     r0, [r12, #G_CARGO]     @ the cargo, if another
        cmp     r0, #0
        blt     6f
        cmp     r0, r4
        mvnne   r0, #0
        strne   r0, [r12, #G_CARGO]
6:      add     r1, r12, #G_RAIDERS
        mov     r2, #MAX_RAIDERS
7:      ldr     r3, [r1, #R_STATE]
        cmp     r3, #FREE
        beq     9f
        ldr     r3, [r1, #R_CARRY]
        cmp     r3, #0
        blt     8f
        cmp     r3, r4                  @ carrying: the one left, as it was
        beq     9f
        b       0f
8:      ldr     r3, [r1, #R_TARGET]
        cmp     r3, #0
        blt     9f
        cmp     r3, r4                  @ seeking: the one left, as it was
        beq     9f
0:      mov     r3, #SEEK
        str     r3, [r1, #R_STATE]
        mvn     r3, #0
        str     r3, [r1, #R_TARGET]
        str     r3, [r1, #R_CARRY]
9:      add     r1, r1, #RAIDER_BYTES
        subs    r2, r2, #1
        bne     7b
        ldmfd   r13!, {r4-r10, pc}

@ Testing (the quick disc's Z X C: game_ref.skip_level_now): attacking, the level
@ over: none left to launch, no raider about (a human carried set where its raider
@ is, for level_reset to set down), no foe. Corrupts R0-R3.
skip_level_now:
        ldr     r0, [r12, #G_PHASE]
        cmp     r0, #ATTACK
        movne   pc, r14
        stmfd   r13!, {r4-r6, r14}
        mov     r0, #0
        add     r1, r12, #G_LEFT
        mov     r2, #NSHIPS
1:      str     r0, [r1], #4
        subs    r2, r2, #1
        bne     1b
        add     r1, r12, #G_RAIDERS
        mov     r2, #MAX_RAIDERS
2:      ldr     r3, [r1, #R_STATE]
        cmp     r3, #FREE
        beq     4f
        ldr     r3, [r1, #R_CARRY]
        cmp     r3, #0
        blt     3f
        add     r0, r12, #G_HD          @ its human where it is
        add     r0, r0, r3, lsl #3
        add     r0, r0, r3, lsl #2
        add     r3, r1, #R_D
        ldmia   r3, {r4-r6}
        stmia   r0, {r4-r6}
3:      mov     r3, #FREE
        str     r3, [r1, #R_STATE]
        mvn     r3, #0
        str     r3, [r1, #R_TARGET]
        str     r3, [r1, #R_CARRY]
4:      add     r1, r1, #RAIDER_BYTES
        subs    r2, r2, #1
        bne     2b
        mov     r0, #0
        add     r1, r12, #G_FOES
        mov     r2, #FOE_BYTES * MAX_FOES / 4
5:      str     r0, [r1], #4
        subs    r2, r2, #1
        bne     5b
        ldmfd   r13!, {r4-r6, pc}

@ R0 -> d (unit, 1.14): fv + FV_W = d - (d . u) u, u the ship's up at tv + 24
@ (ship_axes); R0 = its length (game_ref.off_axis). Corrupts R1-R8, R10.
off_axis:
        stmfd   r13!, {r14}
        mov     r8, r0
        ldr     r10, =tv + 24
        dot28   r7, r8, r10, r1, r2, r3, r4
        mov     r7, r7, asr #14
        ldr     r6, =fv + FV_W
        mov     r5, #0
1:      ldr     r0, [r10, r5]
        qmul    r0, r7, r0, r1, r2
        ldr     r1, [r8, r5]
        sub     r0, r1, r0, asr #14
        str     r0, [r6, r5]
        add     r5, r5, #4
        cmp     r5, #12
        blo     1b
        dot28   r0, r6, r6, r1, r2, r3, r4
        bl      isqrt
        ldmfd   r13!, {pc}

@ R9 -> a raider: an escort now (game_ref.become_escort). Corrupts R0-R4.
become_escort:
        stmfd   r13!, {r14}
        mov     r0, #0                  @ (no bearing: escort_moves takes it from
        str     r0, [r9, #R_WANDER]     @ where it is)
        bl      rand                    @ omega's sign, then omega
        mov     r0, r0, lsr #31
        str     r0, [r13, #-4]!
        ldr     r0, =ESC_OMEGA_LO
        ldr     r1, =ESC_OMEGA_HI - ESC_OMEGA_LO
        bl      rand_range
        ldr     r1, [r13], #4
        cmp     r1, #0
        rsbne   r0, r0, #0
        str     r0, [r9, #R_WANDER + 4]
        ldr     r0, =ESC_RANGE_LO       @ its range
        ldr     r1, =ESC_RANGE_HI - ESC_RANGE_LO
        bl      rand_range
        str     r0, [r9, #R_WANDER + 8]
        ldr     r0, =-ESC_DZ            @ its height's offset
        ldr     r1, =2 * ESC_DZ
        bl      rand_range
        str     r0, [r9, #R_TARGET]
        mov     r0, #ESCORT
        str     r0, [r9, #R_STATE]
        mvn     r0, #0
        str     r0, [r9, #R_CARRY]
        ldmfd   r13!, {pc}

@ The planet lost, a frame (game_ref.planet_lost_frame): the beams, the
@ break-up, the battle. Corrupts R0-R10.
planet_lost_frame:
        stmfd   r13!, {r14}
        ldr     r0, [r12, #G_PHASE_T]
        add     r0, r0, #1
        str     r0, [r12, #G_PHASE_T]
        ldr     r1, [r12, #G_DEBRIS]    @ the debris' frames
        cmp     r1, #0
        addne   r1, r1, #1
        strne   r1, [r12, #G_DEBRIS]
        ldr     r1, [r12, #G_PHASE]
        cmp     r1, #WON
        beq     plf_won
        cmp     r1, #SHATTER
        beq     plf_shatter
        bgt     plf_space
        subs    r1, r0, #CLOSE_IN + 1   @ the beams: the mutant sound as they fire
        blt     1f
        tst     r1, #MUTANT_EVERY - 1
        bne     1f
        sound   SND_MUTANT
1:      cmp     r0, #BEAM_FRAMES
        ldmltfd r13!, {pc}
        mov     r0, #SHATTER            @ the break-up
        str     r0, [r12, #G_PHASE]
        mov     r0, #0
        str     r0, [r12, #G_PHASE_T]
        mov     r0, #1
        str     r0, [r12, #G_GONE]
        str     r0, [r12, #G_DEBRIS]
        sound   SND_SHIP
        ldr     r1, =gv
        ldr     r1, [r1, #GV_FLIGHT]
        cmp     r1, #0
        strne   r0, [r1, #FL_SPACE]
        ldmfd   r13!, {pc}
plf_shatter:
        cmp     r0, #SHATTER_FRAMES
        ldmltfd r13!, {pc}
        mov     r0, #SPACE              @ the battle: each present SPACE_HP, its first escort
        str     r0, [r12, #G_PHASE]
        mov     r0, #0
        str     r0, [r12, #G_PHASE_T]
        bl      present_count
        ldr     r4, =g_esc_first
        add     r4, r4, r0, lsl #4
        mov     r5, #SWEEP_FIRST
        mov     r2, #0
1:      add     r1, r12, #G_PRESENT
        ldr     r0, [r1, r2, lsl #2]
        cmp     r0, #0
        beq     2f
        mov     r0, #SPACE_HP
        add     r1, r12, #G_HP
        str     r0, [r1, r2, lsl #2]
        ldr     r0, [r4], #4
        add     r1, r12, #G_SPAWN
        str     r0, [r1, r2, lsl #2]
        add     r1, r12, #G_SWEEP       @ its first sweep (SWEEP_FIRST, then by turn)
        add     r1, r1, r2, lsl #5
        sub     r1, r1, r2, lsl #2
        str     r5, [r1]
        add     r5, r5, #SWEEP_STAGGER
2:      add     r2, r2, #1
        cmp     r2, #NSHIPS
        blo     1b
        stmfd   r13!, {r9}              @ the raiders about: escorts
        add     r9, r12, #G_RAIDERS
        mov     r5, #MAX_RAIDERS
3:      ldr     r0, [r9, #R_STATE]
        cmp     r0, #FREE
        blne    become_escort
        add     r9, r9, #RAIDER_BYTES
        subs    r5, r5, #1
        bne     3b
        ldmfd   r13!, {r9}
        ldmfd   r13!, {pc}
plf_space:
        add     r1, r12, #G_FLASH       @ the motherships' flashes count down
        mov     r2, #NSHIPS
0:      ldr     r0, [r1]
        subs    r0, r0, #1
        strge   r0, [r1]
        add     r1, r1, #4
        subs    r2, r2, #1
        bne     0b
        bl      sweeps_frame            @ their sweeps (issue #5)
        mov     r9, #0                  @ each present with raiders left: an escort due?
1:      add     r1, r12, #G_PRESENT
        ldr     r0, [r1, r9, lsl #2]
        cmp     r0, #0
        beq     2f
        add     r1, r12, #G_LEFT
        ldr     r0, [r1, r9, lsl #2]
        cmp     r0, #0
        ble     2f
        add     r1, r12, #G_SPAWN
        ldr     r0, [r1, r9, lsl #2]
        subs    r0, r0, #1
        str     r0, [r1, r9, lsl #2]
        bgt     2f
        bl      alive
        cmp     r0, #MAX_ESCORTS
        bhs     2f
        mov     r0, r9
        bl      spawn
        add     r1, r12, #G_LEFT
        ldr     r0, [r1, r9, lsl #2]
        sub     r0, r0, #1
        str     r0, [r1, r9, lsl #2]
        mov     r0, #ESC_EVERY
        add     r1, r12, #G_SPAWN
        str     r0, [r1, r9, lsl #2]
2:      add     r9, r9, #1
        cmp     r9, #NSHIPS
        blo     1b
        bl      present_count           @ none left: won (hit_mothership's last: already)
        cmp     r0, #0
        bleq    won
        ldmfd   r13!, {pc}
plf_won:
        cmp     r0, #WON_FRAMES         @ the wreck watched: then the victory
        ldmltfd r13!, {pc}
        bl      victory
        ldmfd   r13!, {pc}

@ The last mothership destroyed (game_ref.won): the escorts blown up (no
@ score) and gone, the bullets gone, no flashes; the wreck watched. Corrupts
@ R0-R8.
won:
        stmfd   r13!, {r9, r14}
        add     r9, r12, #G_RAIDERS
        mov     r0, #MAX_RAIDERS
1:      str     r0, [r13, #-4]!
        ldr     r1, [r9, #R_STATE]
        cmp     r1, #FREE
        beq     2f
        bl      game_position
        ldr     r0, =g_bursts + BURST_BYTES @ (ESCORT_BURST: the raider's)
        bl      explode_at
        mov     r0, #FREE
        str     r0, [r9, #R_STATE]
        mvn     r0, #0
        str     r0, [r9, #R_TARGET]
        str     r0, [r9, #R_CARRY]
2:      add     r9, r9, #RAIDER_BYTES
        ldr     r0, [r13], #4
        subs    r0, r0, #1
        bne     1b
        add     r0, r12, #G_SHOTS
        mov     r1, #SHOT_BYTES * MAX_SHOTS
        bl      zero
        mov     r0, #0
        add     r1, r12, #G_FLASH
        str     r0, [r1]
        str     r0, [r1, #4]
        str     r0, [r1, #8]
        mov     r0, #WON
        str     r0, [r12, #G_PHASE]
        mov     r0, #0
        str     r0, [r12, #G_PHASE_T]
        ldmfd   r13!, {r9, pc}

@ The wreck watched (game_ref.victory): a new planetoid next level; the tally,
@ on a clean slate; the ship hyperspaced home (game_ref.hyperspace: g_home),
@ a death in progress forgotten, invulnerable. Corrupts R0-R10.
victory:
        stmfd   r13!, {r14}
        mov     r0, #0
        str     r0, [r12, #G_GONE]
        mov     r0, #1
        str     r0, [r12, #G_NEW_PLANET]
        ldr     r0, [r12, #G_SHIFT]
        add     r0, r0, #1
        str     r0, [r12, #G_SHIFT]
        bl      start_tally
        mov     r0, #INVULN_FRAMES
        str     r0, [r12, #G_INVULN]
        mov     r0, #0
        str     r0, [r12, #G_DEAD]
        ldr     r3, =gv
        ldr     r3, [r3, #GV_FLIGHT]
        cmp     r3, #0
        ldmeqfd r13!, {pc}
        ldr     r0, =g_home             @ hyperspace: its place, heading and height
        ldmia   r0!, {r1, r2, r4, r5, r6, r7}
        stmia   r3, {r1, r2, r4, r5, r6, r7}    @ (FL_U, FL_H)
        ldmia   r0, {r1, r2, r4}
        str     r1, [r3, #FL_ALT]
        str     r2, [r3, #FL_CAM_ALT]
        str     r4, [r3, #FL_CAM_CLEAR]
        mov     r0, #0                  @ at rest, out of space, the camera level
        str     r0, [r3, #FL_SPEED]
        str     r0, [r3, #FL_BANK]
        str     r0, [r3, #FL_CLIMB]
        str     r0, [r3, #FL_CAM_CLIMB]
        str     r0, [r3, #FL_RATE]
        str     r0, [r3, #FL_LANDED]
        str     r0, [r3, #FL_AIM]
        str     r0, [r3, #FL_SPACE]
        str     r0, [r3, #FL_VANTAGE]
        str     r0, [r3, #FL_VM]
        str     r0, [r3, #FL_VM + 4]
        str     r0, [r3, #FL_VM + 8]
        ldmfd   r13!, {pc}

@ The planetoid's destruction watched from a vantage (game_ref.vantage_frame),
@ R9 -> the flight block: its weight eased towards 1 through the beams and the
@ break-up, else 0; the motherships' middle (FL_VM: their directions' unit
@ sum, those present; none, as it was). Corrupts R0-R8.
vantage_frame:
        stmfd   r13!, {r14}
        ldr     r0, [r12, #G_PHASE]
        cmp     r0, #BEAMS
        cmpne   r0, #SHATTER
        moveq   r0, #1 << 14
        movne   r0, #0
        ldr     r1, [r9, #FL_VANTAGE]
        sub     r0, r0, r1
        ldr     r2, =VANTAGE_EASE
        qmul    r0, r0, r2, r3, r4
        add     r0, r0, #1 << 15
        add     r1, r1, r0, asr #16
        str     r1, [r9, #FL_VANTAGE]
        mov     r4, #0                  @ the sum of those present, halved
        mov     r5, #0
        mov     r6, #0
        mov     r7, #0                  @ (how many)
        add     r8, r12, #G_SHIPS
        mov     r3, #0
1:      add     r0, r12, #G_PRESENT
        ldr     r0, [r0, r3, lsl #2]
        cmp     r0, #0
        beq     2f
        ldmia   r8, {r0, r1, r2}
        add     r4, r4, r0
        add     r5, r5, r1
        add     r6, r6, r2
        add     r7, r7, #1
2:      add     r8, r8, #SHIP_BYTES
        add     r3, r3, #1
        cmp     r3, #NSHIPS
        blo     1b
        cmp     r7, #0
        ldmeqfd r13!, {pc}
        mov     r4, r4, asr #1
        mov     r5, r5, asr #1
        mov     r6, r6, asr #1
        qmul    r0, r4, r4, r1, r2      @ its length
        qmul    r1, r5, r5, r2, r3
        add     r0, r0, r1
        qmul    r1, r6, r6, r2, r3
        add     r0, r0, r1
        bl      isqrt
        movs    r7, r0
        ldmeqfd r13!, {pc}
        str     r4, [r9, #FL_VM]
        str     r5, [r9, #FL_VM + 4]
        str     r6, [r9, #FL_VM + 8]
        .irp    c, 0, 4, 8              @ unit
        ldr     r0, [r9, #FL_VM + \c]
        mov     r1, r7
        bl      sdiv15
        str     r0, [r9, #FL_VM + \c]
        .endr
        ldmfd   r13!, {pc}
        .ltorg

@ GV_REC -> an escort (R9 too), GV_FLIGHT -> the flight block: its flight, as
@ game_ref.escort_moves (as baiter_moves: its station circling the ship).
@ Corrupts R0-R10.
escort_moves:
        stmfd   r13!, {r14}
        bl      rand                    @ now and then (ESC_TURN_ODDS) a new rate, either
        ldr     r1, =ESC_TURN_ODDS      @ way, and range (issue #4)
        cmp     r0, r1
        bhs     em_kept
        bl      rand
        mov     r0, r0, lsr #31
        str     r0, [r13, #-4]!
        ldr     r0, =ESC_OMEGA_LO
        ldr     r1, =ESC_OMEGA_HI - ESC_OMEGA_LO
        bl      rand_range
        ldr     r1, [r13], #4
        cmp     r1, #0
        rsbne   r0, r0, #0
        str     r0, [r9, #R_WANDER + 4]
        ldr     r0, =ESC_RANGE_LO
        ldr     r1, =ESC_RANGE_HI - ESC_RANGE_LO
        bl      rand_range
        str     r0, [r9, #R_WANDER + 8]
em_kept:
        ldr     r9, =gv                 @ the ship's frame (tv)
        ldr     r9, [r9, #GV_FLIGHT]
        bl      ship_axes
        ldr     r9, =gv
        ldr     r9, [r9, #GV_REC]
        add     r0, r9, #R_D            @ its bearing from the ship's place (not its
        bl      off_axis                @ heading): b, d off u, unit (none: h)
        movs    r5, r0
        ldr     r6, =fv + FV_W
        bne     2f
        ldr     r0, =tv
        ldmia   r0, {r1, r2, r3}
        stmia   r6, {r1, r2, r3}
        b       3f
2:      mov     r7, #0
1:      ldr     r0, [r6, r7]
        mov     r1, r5
        bl      sdiv15
        str     r0, [r6, r7]
        add     r7, r7, #4
        cmp     r7, #12
        blo     1b
3:      ldmia   r6, {r0, r1, r2}        @ b x u (FV_W + 12)
        ldr     r3, =tv + 24
        ldmia   r3, {r3, r4, r5}
        qmul    r7, r1, r5, r10, r14
        qmul    r8, r2, r4, r10, r14
        sub     r7, r7, r8
        mov     r7, r7, asr #14
        str     r7, [r6, #12]
        qmul    r7, r2, r3, r10, r14
        qmul    r8, r0, r5, r10, r14
        sub     r7, r7, r8
        mov     r7, r7, asr #14
        str     r7, [r6, #16]
        qmul    r7, r0, r4, r10, r14
        qmul    r8, r1, r3, r10, r14
        sub     r7, r7, r8
        mov     r7, r7, asr #14
        str     r7, [r6, #20]
        ldr     r0, [r9, #R_WANDER + 4] @ turned omega about u: b cos + (b x u) sin
        bl      cos16
        mov     r7, r0
        ldr     r0, [r9, #R_WANDER + 4]
        bl      sin16
        mov     r8, r0
        ldr     r10, =fv + FV_W
        mov     r5, #0
4:      ldr     r0, [r10, r5]
        qmul    r0, r0, r7, r1, r2
        add     r1, r10, #12
        ldr     r1, [r1, r5]
        qmul    r1, r1, r8, r2, r3
        add     r0, r0, r1
        mov     r0, r0, asr #14
        str     r0, [r10, r5]
        add     r5, r5, #4
        cmp     r5, #12
        blo     4b
        ldr     r0, [r9, #R_WANDER + 8] @ its place: its range along it
        bl      cos16
        mov     r7, r0
        ldr     r0, [r9, #R_WANDER + 8]
        bl      sin16
        mov     r8, r0
        ldr     r6, =fv + FV_T          @ u cos r + bearing sin r, renormalised
        ldr     r4, =tv + 24
        mov     r5, #0
2:      ldr     r0, [r4, r5]
        qmul    r0, r0, r7, r1, r2
        ldr     r1, [r10, r5]
        qmul    r1, r1, r8, r2, r3
        add     r0, r0, r1
        mov     r0, r0, asr #14
        str     r0, [r6, r5]
        add     r5, r5, #4
        cmp     r5, #12
        blo     2b
        mov     r0, r6
        bl      renorm
        ldr     r6, =fv + FV_T
        add     r1, r9, #R_D            @ the gap: the chord, sqrt(2 - 2 d . t)
        dot28   r0, r1, r6, r2, r3, r4, r5
        mov     r1, #1 << 29
        subs    r0, r1, r0, lsl #1
        movmi   r0, #0
        bl      isqrt
        ldr     r1, =32767
        cmp     r0, r1
        movgt   r0, r1
        mov     r7, r0
        ldr     r8, =gv                 @ its step: min(speed + CATCH, gap SETTLE + speed)
        ldr     r8, [r8, #GV_FLIGHT]
        ldr     r0, [r8, #FL_SPEED]
        cmp     r0, #0
        rsblt   r0, r0, #0
        ldr     r1, =SPEED_K14
        qmul    r0, r0, r1, r2, r3
        mov     r6, r0, asr #14
        ldr     r1, =ESC_CATCH
        add     r5, r6, r1
        ldr     r1, =ESC_SETTLE
        qmul    r0, r7, r1, r2, r3
        add     r0, r6, r0, asr #15
        cmp     r0, r5
        movgt   r0, r5
        ldr     r1, =ESC_TOP            @ (never above ESC_TOP: the ship catches it)
        cmp     r0, r1
        movgt   r0, r1
        qmul    r1, r0, r0, r2, r3      @ (step_of: cos 1 - s^2 / 2, sin s)
        ldr     r4, =fv + FV_STEP
        mov     r2, #1 << 14
        sub     r2, r2, r1, asr #15
        str     r2, [r4]
        str     r0, [r4, #4]
        mov     r2, #1 << 28
        sub     r2, r2, r1, asr #1
        str     r2, [r4, #8]
        add     r0, r9, #R_D
        ldr     r1, =fv + FV_T
        mov     r2, r4
        bl      towards
        ldr     r10, =tv + 24           @ too near the ship: backed off to ESC_KEEP
        add     r0, r9, #R_D
        dot28   r7, r0, r10, r1, r2, r3, r4
        ldr     r1, =ESC_KEEP28
        cmp     r7, r1
        ble     6f
        add     r0, r9, #R_D            @ w = d - c u
        bl      off_axis
        movs    r5, r0
        beq     6f
        mov     r7, #0                  @ d = u cos K + (w / |w|) sin K, renormalised
4:      ldr     r0, [r6, r7]
        mov     r1, r5
        bl      sdiv15
        ldr     r1, =ESC_KEEP_S
        qmul    r0, r0, r1, r2, r3
        ldr     r1, [r10, r7]
        ldr     r2, =ESC_KEEP_C
        qmul    r1, r1, r2, r3, r4
        add     r0, r0, r1
        mov     r0, r0, asr #14
        add     r1, r9, #R_D
        str     r0, [r1, r7]
        add     r7, r7, #4
        cmp     r7, #12
        blo     4b
        add     r0, r9, #R_D
        bl      renorm
6:      ldr     r8, =gv                 @ the beam's tilt (game_ref.beam_tilt)
        ldr     r8, [r8, #GV_FLIGHT]
        ldr     r0, [r8, #FL_AIM]
        ldr     r1, =LASER_SIN
        qmul    r0, r0, r1, r2, r3
        mov     r0, r0, asr #14
        ldr     r1, =LASER_BIAS
        sub     r8, r0, r1              @ sin
        qmul    r7, r8, r8, r2, r3
        mov     r7, r7, asr #15
        rsb     r7, r7, #1 << 14        @ cos
        ldr     r6, =fv + FV_W          @ its direction: h cos + u sin
        ldr     r10, =tv
        mov     r5, #0
7:      ldr     r0, [r10, r5]
        qmul    r0, r0, r7, r1, r2
        add     r1, r10, #24
        ldr     r1, [r1, r5]
        qmul    r1, r1, r8, r2, r3
        add     r0, r0, r1
        mov     r0, r0, asr #14
        str     r0, [r6, r5]
        add     r5, r5, #4
        cmp     r5, #12
        blo     7b
        bl      game_position           @ its reach: the escort's distance (at most BAIT_REACH)
        ldr     r10, =tv + 36
        ldmia   r10, {r0, r1, r2}
        sub     r4, r4, r0
        sub     r5, r5, r1
        sub     r6, r6, r2
        mov     r0, #BAIT_REACH         @ (beyond it, a coordinate: no products)
        .irp    rc, r4, r5, r6
        cmp     \rc, r0
        bgt     8f
        cmn     \rc, r0
        blt     8f
        .endr
        qmul    r7, r4, r4, r0, r1
        qmul    r8, r5, r5, r0, r1
        add     r7, r7, r8
        qmul    r8, r6, r6, r0, r1
        add     r0, r7, r8
        bl      isqrt
        cmp     r0, #BAIT_REACH
        movgt   r0, #BAIT_REACH
8:      mov     r7, r0
        ldr     r6, =fv + FV_W          @ the beam's point there: start + dir reach
        ldr     r8, =fv + FV_T
        mov     r5, #0
9:      ldr     r0, [r6, r5]
        qmul    r0, r0, r7, r1, r2
        ldr     r1, [r10, r5]
        add     r0, r1, r0, asr #14
        str     r0, [r8, r5]
        add     r5, r5, #4
        cmp     r5, #12
        blo     9b
        dot28   r0, r8, r8, r1, r2, r3, r4 @ its height, give or take its dz
        bl      isqrt
        mov     r0, r0, lsl #4
        ldr     r1, [r9, #R_TARGET]
        add     r0, r0, r1
        ldr     r1, =ESC_CLIMB
        bl      climb_to
        ldr     r0, [r9, #R_ALT]        @ confined to the shell, as the ship
        ldr     r1, =SPACE_TOP
        cmp     r0, r1
        movgt   r0, r1
        ldr     r1, =SPACE_FLOOR
        cmp     r0, r1
        movlt   r0, r1
        str     r0, [r9, #R_ALT]
        ldmfd   r13!, {pc}

@ R0 = a mothership, R4 R5 R6 = where it is hit (world): hit at its apex
@ (game_ref.hit_mothership): its last, its wreck, and the last of all, won
@ (the escorts' bursts before the hit's). Corrupts R0-R10.
hit_mothership:
        stmfd   r13!, {r9, r14}
        mov     r9, r0
        add     r1, r12, #G_HP
        ldr     r0, [r1, r9, lsl #2]
        sub     r0, r0, #1
        str     r0, [r1, r9, lsl #2]
        mov     r0, #MS_FLASH           @ white a while
        add     r1, r12, #G_FLASH
        str     r0, [r1, r9, lsl #2]
        sound   SND_HIT                 @ Planetoid's explosion
        sound   SND_EXPLODE
        stmfd   r13!, {r4, r5, r6}
        add     r1, r12, #G_HP
        ldr     r0, [r1, r9, lsl #2]
        cmp     r0, #0
        bgt     1f
        add     r1, r12, #G_PRESENT     @ destroyed
        mov     r0, #0
        str     r0, [r1, r9, lsl #2]
        ldr     r0, [r12, #G_SCORE]
        ldr     r1, =SCORE_MOTHERSHIP
        add     r0, r0, r1
        str     r0, [r12, #G_SCORE]
        sound   SND_SHIP
        sound   SND_EXPLODE
        mov     r0, r9                  @ its wreck
        bl      wreck_mothership
        bl      present_count           @ the last: won
        cmp     r0, #0
        bleq    won
1:      ldmfd   r13!, {r4, r5, r6}      @ the hit's burst
        ldr     r0, =g_bursts + 7 * BURST_BYTES
        bl      explode_at
        add     r1, r12, #G_HP
        ldr     r0, [r1, r9, lsl #2]
        cmp     r0, #0
        ldmgtfd r13!, {r9, pc}
        mov     r0, #SHIP_BYTES         @ its great burst, at its apex (its dock)
        qmul    r0, r0, r9, r1, r2
        add     r1, r12, r0
        add     r1, r1, #G_SHIPS
        add     r1, r1, #S_DOCK
        ldmia   r1, {r4, r5, r6}
        ldr     r0, =g_bursts + 8 * BURST_BYTES
        bl      explode_at
        ldmfd   r13!, {r9, pc}
        .ltorg

@ R0 = a mothership: its wreck (game_ref.wreck_mothership): each of its
@ octahedron's edges a segment where it was, flying out from its centre, its
@ axis (g_waxes) and spin at random, its half for Rodrigues' turn (a, p, q).
@ Corrupts R0-R10.
        .equ    WK_H, 0                 @ wk: the half (3 words), the way out (3), the axis (3)
        .equ    WK_OUT, 12
        .equ    WK_K, 24
wreck_mothership:
        stmfd   r13!, {r9, r14}
        add     r1, r12, #G_WRECK
        mov     r2, #1
        str     r2, [r1, r0, lsl #2]
        mov     r1, #GEOM_WORDS * 4
        qmul    r9, r0, r1, r2, r3      @ R9 -> its octahedron
        add     r9, r9, r12
        add     r9, r9, #G_MSGEOM
        ldr     r1, =WRECK_SHIP_BYTES   @ R10 -> its segments
        qmul    r10, r0, r1, r2, r3
        add     r10, r10, r12
        add     r10, r10, #G_WSEGS
        ldr     r8, =g_wedges
        mov     r7, #WRECK_EDGES
wm_edge:
        stmfd   r13!, {r7, r8}
        ldrb    r0, [r8]                @ its ends
        ldrb    r1, [r8, #1]
        add     r0, r9, r0
        add     r1, r9, r1
        ldr     r6, =wk
        .irp    c, 0, 4, 8
        ldr     r2, [r0, #\c]           @ h = (b - a) >> 1, the middle a + h (sixteenths)
        ldr     r3, [r1, #\c]
        add     r5, r2, r3              @ the way out: a + b - 2 c, unit by WRECK_OUT >> 11
        sub     r3, r3, r2
        mov     r3, r3, asr #1
        str     r3, [r6, #WK_H + \c]
        add     r2, r2, r3
        mov     r4, r2, lsl #4
        str     r4, [r10, #\c]
        ldr     r4, [r9, #200 + \c]     @ (the centre: its words 50-52)
        sub     r5, r5, r4, lsl #1
        ldr     r4, =WRECK_OUT
        qmul    r5, r5, r4, r2, r3
        mov     r5, r5, asr #11
        str     r5, [r6, #WK_OUT + \c]
        .endr
        ldr     r0, =WRECK_SPEED_LO     @ its speed: its velocity (sixteenths a frame)
        ldr     r1, =WRECK_SPEED_HI - WRECK_SPEED_LO
        bl      rand_range
        .irp    c, 0, 4, 8
        ldr     r1, [r6, #WK_OUT + \c]
        qmul    r1, r1, r0, r2, r3
        mov     r1, r1, asr #14
        str     r1, [r10, #12 + \c]
        .endr
        bl      rand                    @ its axis: one of g_waxes
        mov     r0, r0, lsr #26
        add     r0, r0, r0, lsl #1
        ldr     r1, =g_waxes
        add     r1, r1, r0, lsl #2
        ldmia   r1, {r1, r2, r3}
        add     r7, r6, #WK_K
        stmia   r7, {r1, r2, r3}
        ldr     r0, =WRECK_SPIN_LO      @ its spin, either way
        ldr     r1, =WRECK_SPIN_HI - WRECK_SPIN_LO
        bl      rand_range
        mov     r5, r0
        bl      rand
        tst     r0, #1 << 31
        rsbne   r5, r5, #0
        str     r5, [r10, #60]
        ldr     r6, =wk                 @ a = (k . h) k, p = h - a
        add     r0, r6, #WK_K
        add     r1, r6, #WK_H
        dot28   r5, r0, r1, r2, r3, r4, r7
        mov     r5, r5, asr #14
        .irp    c, 0, 4, 8
        ldr     r0, [r6, #WK_K + \c]
        qmul    r0, r5, r0, r1, r2
        mov     r0, r0, asr #14
        str     r0, [r10, #24 + \c]
        ldr     r1, [r6, #WK_H + \c]
        sub     r1, r1, r0
        str     r1, [r10, #36 + \c]
        .endr
        .irp    c, 0, 4, 8              @ q = k x h
        .if     \c == 0
        ldr     r0, [r6, #WK_K + 4]
        ldr     r1, [r6, #WK_H + 8]
        ldr     r2, [r6, #WK_K + 8]
        ldr     r3, [r6, #WK_H + 4]
        .elseif \c == 4
        ldr     r0, [r6, #WK_K + 8]
        ldr     r1, [r6, #WK_H]
        ldr     r2, [r6, #WK_K]
        ldr     r3, [r6, #WK_H + 8]
        .else
        ldr     r0, [r6, #WK_K]
        ldr     r1, [r6, #WK_H + 4]
        ldr     r2, [r6, #WK_K + 4]
        ldr     r3, [r6, #WK_H]
        .endif
        qmul    r0, r0, r1, r4, r5
        qmul    r2, r2, r3, r4, r5
        sub     r0, r0, r2
        mov     r0, r0, asr #14
        str     r0, [r10, #48 + \c]
        .endr
        ldmfd   r13!, {r7, r8}
        add     r8, r8, #2
        add     r10, r10, #WRECK_BYTES
        subs    r7, r7, #1
        bne     wm_edge
        ldmfd   r13!, {r9, pc}
        .ltorg

        .ltorg
        .align  2
gv:     .space  84
fv:     .space  FV_BYTES                @ the foes'
sw:     .space  48                      @ a bullet's: its two points; then r0, d (shot_hits)
sm:     .space  24                      @ a bullet's aim: the ship's u, side (shoot_from)
        .equ    SB_K, 12
        .equ    SB_PASS, 16
sbv:    .space  20                      @ a smart bomb: where the ship is, the slot, the pass
whv:    .space  20                      @ the whine's nearest carrier: d, it, its offset
lv:     .space  72                      @ the laser: u, h, start, d, end, unit
lw:     .space  12
rv:     .space  24                      @ respawn_reset's: the ship's u, then nothing (0, 0, 0)
cv:     .space  28                      @ spray_axes': away, side (1.14), valid (1) or not
dv:     .space  28                      @ ms_drift's: a mothership as a foe (d at F_D, h at F_H)
sv:     .space  68                      @ sweeps_frame's (SV_*)
tv:     .space  48                      @ the ship's frame: h, side, u, its point
tw:     .space  12
g_lsamp:                                @ the laser's samples along it, 0.12
        .word   341, 682, 1024, 1365, 1706, 2048, 2389, 2730, 3072, 3413, 3754, 4096
wv:     .space  12
pv:     .space  12
pl:     .space  24                      @ planet_lost's
mb:     .space  76                      @ ms_build's
wk:     .space  36                      @ wreck_mothership's
