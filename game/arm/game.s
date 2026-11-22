@ game.s: the game's frame, exactly as phgame.game_ref.game_frame: spawning
@ raiders from the motherships, and each raider seeking a human, taking it and
@ carrying it to a mothership, or patrolling.
@
@ game_frame: R12 -> the game's block (game_ref.BLOCK), R1 -> the radial
@ index (radial.s), R11 = the quarter-squares table. Corrupts R0-R9.

        .include "game-tables.s"

        .equ    R_STATE, 0              @ a raider (game_ref.RAIDER_WORDS)
        .equ    R_D, 4
        .equ    R_ALT, 16
        .equ    R_TARGET, 20
        .equ    R_CARRY, 24
        .equ    R_PHASE, 28
        .equ    R_GROUND, 32
        .equ    R_WANDER, 36
        .equ    FREE, 0
        .equ    SEEK, 1
        .equ    ABDUCT, 2
        .equ    PATROL, 3
        .equ    GROUND, 0
        .equ    CARRIED, 1
        .equ    LOST, 2
        .equ    HUMAN_BYTES, 16         @ g_humans: direction, ground
        .equ    SHIP_BYTES, 28          @ g_ships: direction, dock, dock height
        .equ    S_DOCK, 12
        .equ    S_DOCKALT, 24

        .equ    GV_BLOB, 0              @ the working variables (gv)
        .equ    GV_K, 4
        .equ    GV_REC, 8
        .equ    GV_CRUISE, 12
        .equ    GV_HOVER, 16

        .text
        .global game_frame, g_humans, g_ships, g_bob, game_position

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

game_frame:
        stmfd   r13!, {r10, r12, r14}
        ldr     r0, =gv
        str     r1, [r0, #GV_BLOB]
        ldr     r0, [r12, #G_FRAME]
        add     r0, r0, #1
        str     r0, [r12, #G_FRAME]
        ldr     r0, [r12, #G_FRAME3]
        add     r0, r0, #1
        cmp     r0, #GROUND_EVERY
        movhs   r0, #0
        str     r0, [r12, #G_FRAME3]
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
        ldr     r0, =gv
        ldr     r8, [r0, #GV_K]
r_next: add     r8, r8, #1
        cmp     r8, #MAX_RAIDERS
        blo     r_loop
        ldmfd   r13!, {r10, r12, pc}

@ -> R0 = the raiders alive. Corrupts R1, R2.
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
2:      ldr     r1, =g_ships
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
        ldr     r1, =g_humans           @ towards it
        add     r10, r1, r0, lsl #4
        add     r0, r9, #R_D
        mov     r1, r10
        ldr     r2, =seek_step
        bl      towards
        add     r0, r9, #R_D
        dot28   r7, r0, r10, r1, r2, r3, r4 @ c28
        ldr     r0, [r10, #12]          @ hover = its ground + HOVER
        ldr     r1, =HOVER
        add     r6, r0, r1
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
        ldr     r10, =g_humans
n_loop: add     r0, r12, #G_HUMANS
        ldr     r0, [r0, r6, lsl #2]
        cmp     r0, #GROUND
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
        add     r0, r9, #R_D
        dot28   r5, r10, r0, r1, r2, r3, r4
        cmp     r8, #0
        blt     3f
        cmp     r5, r7
        ble     n_next
3:      mov     r8, r6
        mov     r7, r5
n_next: add     r10, r10, #HUMAN_BYTES
        add     r6, r6, #1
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
gv:     .space  20
wv:     .space  12
