@ debris.s: the planet lost's lines, exactly as phgame.debris_ref: the
@ motherships' great beams, and the planetoid's debris flying out to its ring.
@
@ space_render: R10 = the renderer's context: the frame with no terrain (the
@ planetoid gone): the skyline all sky, no lines yet (in render_frame's
@ place). Corrupts R0-R3.
@
@ beam_lines: R10 = the context (its eye and basis), R11 = the squares, R8 ->
@ the game's block: while the beams fire, a colour marker (the planetoid's
@ complement) and their lines onto the frame's (debris_ref.beam_lines); then
@ the count. Corrupts R0-R9, R12.
@
@ debris_lines: the same, the debris (debris_ref.debris_lines) after a marker
@ (the terrain's colour), as many as leave room for the palette's lines and
@ the sounds in the frame's 254 (the marker taken back if none). Corrupts
@ R0-R9, R12.
@
@ wreck_lines: the same, the motherships' wrecks (debris_ref.wreck_lines):
@ their yellow segments after a yellow marker, then their green after a green
@ (each marker taken back if none), unhidden. Corrupts R0-R9, R12.

        .include "debris-tables.s"
        .include "game-equates.s"        @ (the game's block, its sines)

        .equ    CTX_EYE, 4
        .equ    CTX_BASIS, 16
        .equ    CTX_FX, 52
        .equ    CTX_FY, 56
        .equ    CTX_ZNEAR, 60
        .equ    CTX_A, 100
        .equ    CTX_B, 112
        .equ    CTX_LINES, 184
        .equ    CTX_LPTR, 188
        .equ    CTX_HORIZON, 256
        .equ    CTX_OWNER, 896
        .equ    CTX_FAR, 2632           @ (motherships.s's: the planetoid gone, how far is drawn)
        .equ    MAX_LINES, 1024
        .equ    FRAME_LINES, 254        @ the frame's lines (live.s sends at most these)
        .equ    NPALETTE, 4             @ the palette's lines (game_ref.palette)
        .equ    TERRAIN, 13
        .equ    S_DOCK, 12              @ a station (G_SHIPS)
        .equ    SHIP_BYTES, 40

        .equ    DV_F, 0                 @ the working variables (dv): f, the frames since
        .equ    DV_ROOM, 4              @ the break-up; the lines' room;
        .equ    DV_MARK, 8              @ where the marker went;
        .equ    DV_EYE, 12              @ the eye and basis in the ring's frame (12 words);
        .equ    DV_MID, 60              @ a segment's middle and half (6 words);
        .equ    DV_SEG, 84              @ -> the segment; how many left;
        .equ    DV_LEFT, 88
        .equ    DV_C, 92                @ (beams: the turn's cos and sin, the mothership,
        .equ    DV_S, 96                @ its line; two points)
        .equ    DV_M, 100
        .equ    DV_K, 104
        .equ    DV_P, 108               @ (6 words); the game's block;
        .equ    DV_GAME, 132            @ (debris: a segment's e, its middle in camera space)
        .equ    DV_E, 136
        .equ    DV_CX, 140
        .equ    DV_CY, 144
        .equ    DV_CZ, 148
        .equ    DV_FAR, 152             @ (d_segment: how far a middle may be, the reach,
        .equ    DV_REACH, 156           @ -> the routine for the half;
        .equ    DV_HALF, 160
        .equ    DV_WSEG, 164            @ the wreck: -> its segment, its age)
        .equ    DV_AGE, 168

        .text
        .global space_render, beam_lines, debris_lines, wreck_lines, sweep_lines

        .macro  qmul rd, ra, rb, t1, t2
        add     \t1, \ra, \rb
        sub     \t2, \ra, \rb
        ldr     \t1, [r11, \t1, lsl #2]
        ldr     \t2, [r11, \t2, lsl #2]
        sub     \rd, \t1, \t2
        .endm

space_render:
        mov     r0, #4096
        mov     r1, #0
        add     r2, r10, #CTX_HORIZON
        mov     r3, #160
1:      str     r1, [r2, #CTX_OWNER - CTX_HORIZON]
        str     r0, [r2], #4
        subs    r3, r3, #1
        bne     1b
        ldr     r0, [r10, #CTX_LINES]
        str     r1, [r0], #4
        str     r0, [r10, #CTX_LPTR]
        mov     pc, r14

@ R0 = an angle (16-bit turns) -> R0 = its sine (d_cos: cosine), 1.14
@ (game_ref.sin16). Corrupts R1.
d_cos:  add     r0, r0, #1 << 14
d_sin:  mov     r0, r0, lsl #16
        mov     r0, r0, lsr #22
        ldr     r1, =g_sines
        ldr     r0, [r1, r0, lsl #2]
        mov     pc, r14

@ R0 = a colour: a marker onto the frame's lines (if there is room), DV_MARK
@ where it went. Corrupts R0-R2.
d_marker:
        mov     r1, #255
        orr     r0, r1, r0, lsl #8
@ R0 = a line (x0 y0 x1 y1, a byte each): onto the frame's lines, if there is
@ room. Corrupts R1, R2.
d_emit:
        ldr     r2, [r10, #CTX_LPTR]
        ldr     r1, [r10, #CTX_LINES]
        add     r1, r1, #4 * MAX_LINES
        add     r1, r1, #4
        cmp     r2, r1
        movhs   pc, r14
        str     r0, [r2], #4
        str     r2, [r10, #CTX_LPTR]
        mov     pc, r14

@ The frame's line count from its end. Corrupts R0, R1.
d_count:
        ldr     r0, [r10, #CTX_LPTR]
        ldr     r1, [r10, #CTX_LINES]
        sub     r0, r0, r1
        sub     r0, r0, #4
        mov     r0, r0, lsr #2
        str     r0, [r1]
        mov     pc, r14

@ CTX_A, CTX_B = a segment's ends in camera space: clipped (clip_camera),
@ projected and onto the frame's lines (debris_ref, objects_ref.world_line).
@ -> R0 = 1 if a line, else 0. Corrupts R0-R9, R12.
d_line:
        stmfd   r13!, {r14}
        bl      clip_camera
        cmp     r0, #0
        movlt   r0, #0
        ldmltfd r13!, {pc}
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
        bl      d_emit
        mov     r0, #1
        ldmfd   r13!, {pc}

@ R0 -> a world point -> CTX_A (R1 = 0) or CTX_B (R1 = 12): in camera space
@ (humans_ref.to_camera; no far cull: the beams are while the planetoid is
@ there). Corrupts R0-R9.
@ As d_cam, but with the planetoid gone (CTX_FAR) a point farther than that from
@ the eye (a coordinate) is (0, 0, 0), behind the near plane (humans_ref.
@ to_camera's far: and the products kept in 16 bits). Corrupts R0-R9.
d_cam_far:
        ldr     r2, [r10, #CTX_FAR]
        cmp     r2, #0
        beq     d_cam
        mov     r9, #0
1:      ldr     r3, [r0, r9]
        add     r4, r10, #CTX_EYE
        ldr     r4, [r4, r9]
        sub     r3, r3, r4
        cmp     r3, r2
        bgt     2f
        cmn     r3, r2
        blt     2f
        add     r9, r9, #4
        cmp     r9, #12
        blo     1b
        b       d_cam
2:      add     r9, r10, #CTX_A
        add     r9, r9, r1
        mov     r3, #0
        str     r3, [r9]
        str     r3, [r9, #4]
        str     r3, [r9, #8]
        mov     pc, r14

d_cam:
        add     r9, r10, #CTX_A
        add     r9, r9, r1
        ldmia   r0, {r5, r6, r7}
        ldr     r0, [r10, #CTX_EYE]
        sub     r5, r5, r0
        ldr     r0, [r10, #CTX_EYE + 4]
        sub     r6, r6, r0
        ldr     r0, [r10, #CTX_EYE + 8]
        sub     r7, r7, r0
        add     r8, r10, #CTX_BASIS
        .irp    k, 0, 4, 8
        ldmia   r8!, {r0, r1, r2}
        qmul    r3, r0, r5, r4, r12
        qmul    r0, r1, r6, r4, r12
        add     r3, r3, r0
        qmul    r0, r2, r7, r4, r12
        add     r3, r3, r0
        mov     r3, r3, asr #14
        str     r3, [r9, #\k]
        .endr
        mov     pc, r14

beam_lines:
        stmfd   r13!, {r14}
        ldr     r0, [r8, #G_PHASE]      @ while the beams fire
        cmp     r0, #BEAMS
        ldmnefd r13!, {pc}
        ldr     r1, [r8, #G_PHASE_T]
        cmp     r1, #CLOSE_IN
        ldmlefd r13!, {pc}
        ldr     r9, =dv
        str     r8, [r9, #DV_GAME]
        ldr     r0, =BEAM_SPIN          @ the turn: phase_t BEAM_SPIN
        qmul    r0, r0, r1, r2, r3
        str     r0, [r9, #DV_K]
        ldr     r0, [r8, #G_LEVEL]      @ the colour: the land's complement
        sub     r0, r0, #1
        mov     r0, r0, asr #2
        ldr     r1, [r8, #G_SHIFT]
        add     r0, r0, r1
1:      subs    r0, r0, #7
        bge     1b
        add     r0, r0, #7
        ldr     r1, =d_complements
        ldrb    r0, [r1, r0]
        bl      d_marker
        ldr     r0, [r10, #CTX_LPTR]
        ldr     r9, =dv
        str     r0, [r9, #DV_MARK]
        mov     r0, #0
        str     r0, [r9, #DV_M]
bl_ship:
        ldr     r9, =dv
        ldr     r8, [r9, #DV_GAME]
        ldr     r0, [r9, #DV_M]
        cmp     r0, #NSHIPS
        bhs     bl_done
        add     r1, r8, #G_PRESENT
        ldr     r1, [r1, r0, lsl #2]
        cmp     r1, #0
        beq     bl_next
        mov     r1, #0
        str     r1, [r9, #DV_C]         @ (its line)
bl_line:
        ldr     r9, =dv
        ldr     r8, [r9, #DV_GAME]
        ldr     r0, [r9, #DV_C]
        cmp     r0, #4
        bhs     bl_next
        add     r1, r0, #1
        str     r1, [r9, #DV_C]
        ldr     r1, [r9, #DV_K]         @ its angle: the turn + k quarter turns
        add     r0, r1, r0, lsl #14
        mov     r0, r0, lsl #16
        mov     r0, r0, lsr #16
        stmfd   r13!, {r0}
        bl      d_cos
        ldr     r1, =BEAM_OFF
        qmul    r6, r0, r1, r2, r3
        mov     r6, r6, asr #14         @ cos BEAM_OFF
        ldmfd   r13!, {r0}
        bl      d_sin
        ldr     r1, =BEAM_OFF
        qmul    r7, r0, r1, r2, r3
        mov     r7, r7, asr #14         @ sin BEAM_OFF
        ldr     r9, =dv
        ldr     r0, [r9, #DV_M]         @ its octahedron: e1, e2 its middle's corners less its centre
        ldr     r1, =GEOM_WORDS * 4
        qmul    r0, r0, r1, r2, r3
        add     r12, r8, r0
        add     r12, r12, #G_MSGEOM
        ldr     r0, [r9, #DV_M]         @ its station: its dock, its direction
        mov     r1, #SHIP_BYTES
        qmul    r0, r0, r1, r2, r3
        add     r5, r8, r0
        add     r5, r5, #G_SHIPS
        ldr     r0, [r9, #DV_M]
        add     r1, r8, #G_FOOT
        ldr     r4, [r1, r0, lsl #2]    @ the foot's radius
        mov     r3, #0
2:      add     r0, r12, #24            @ off = (e1 cos + e2 sin) >> 14
        ldr     r0, [r0, r3]
        add     r1, r12, #200
        ldr     r1, [r1, r3]
        sub     r0, r0, r1
        qmul    r0, r0, r6, r1, r2
        add     r1, r12, #36
        ldr     r1, [r1, r3]
        add     r2, r12, #200
        ldr     r2, [r2, r3]
        sub     r1, r1, r2
        qmul    r1, r1, r7, r2, r14
        add     r0, r0, r1
        mov     r0, r0, asr #14
        add     r1, r5, #S_DOCK         @ a = the dock + off
        ldr     r1, [r1, r3]
        add     r1, r1, r0
        add     r2, r9, #DV_P
        str     r1, [r2, r3]
        ldr     r1, [r5, r3]            @ b = d foot >> 14 + off
        qmul    r1, r1, r4, r2, r14
        add     r0, r0, r1, asr #14
        add     r2, r9, #DV_P + 12
        str     r0, [r2, r3]
        add     r3, r3, #4
        cmp     r3, #12
        blo     2b
        ldr     r0, =dv + DV_P
        mov     r1, #0
        bl      d_cam
        ldr     r0, =dv + DV_P + 12
        mov     r1, #12
        bl      d_cam
        bl      d_line
        b       bl_line
bl_next:
        ldr     r9, =dv
        ldr     r0, [r9, #DV_M]
        add     r0, r0, #1
        str     r0, [r9, #DV_M]
        b       bl_ship
bl_done:
        ldr     r9, =dv                 @ none: the marker taken back
        ldr     r0, [r9, #DV_MARK]
        ldr     r1, [r10, #CTX_LPTR]
        cmp     r0, r1
        subeq   r0, r0, #4
        streq   r0, [r10, #CTX_LPTR]
        bl      d_count
        ldmfd   r13!, {pc}

@ sweep_lines: R8 -> the game's block, R10 = the context, R11 = the squares:
@ the motherships' sweeping beams while each turns (debris_ref.sweep_lines,
@ issue #5), in the great beams' colour after its marker (taken back if no
@ line), each from its apex SWEEP_LEN along it. Corrupts R0-R9, R12.
sweep_lines:
        stmfd   r13!, {r14}
        ldr     r0, [r8, #G_PHASE]      @ in space
        cmp     r0, #SPACE
        ldmnefd r13!, {pc}
        ldr     r9, =dv
        str     r8, [r9, #DV_GAME]
        ldr     r0, [r8, #G_LEVEL]      @ the colour: the land's complement
        sub     r0, r0, #1
        mov     r0, r0, asr #2
        ldr     r1, [r8, #G_SHIFT]
        add     r0, r0, r1
1:      subs    r0, r0, #7
        bge     1b
        add     r0, r0, #7
        ldr     r1, =d_complements
        ldrb    r0, [r1, r0]
        bl      d_marker
        ldr     r0, [r10, #CTX_LPTR]
        ldr     r9, =dv
        str     r0, [r9, #DV_MARK]
        mov     r0, #0
        str     r0, [r9, #DV_M]
sl_ship:
        ldr     r9, =dv
        ldr     r8, [r9, #DV_GAME]
        ldr     r0, [r9, #DV_M]
        cmp     r0, #NSHIPS
        bhs     bl_done                 @ (as beam_lines': the marker taken back if none)
        add     r1, r8, #G_PRESENT
        ldr     r1, [r1, r0, lsl #2]
        cmp     r1, #0
        beq     sl_next
        add     r1, r8, #G_SWEEP        @ turning: 1 to SWEEP_TURN frames left
        add     r1, r1, r0, lsl #5
        sub     r1, r1, r0, lsl #2
        ldr     r2, [r1]
        cmp     r2, #1
        blt     sl_next
        cmp     r2, #SWEEP_TURN
        bgt     sl_next
        rsb     r2, r2, #SWEEP_TURN + 1 @ its turn so far
        ldr     r3, =g_sweep_ang
        ldr     r2, [r3, r2, lsl #2]
        str     r2, [r9, #DV_K]
        mov     r1, #0
        str     r1, [r9, #DV_C]         @ (its beam)
sl_line:
        ldr     r9, =dv
        ldr     r8, [r9, #DV_GAME]
        ldr     r0, [r9, #DV_C]
        cmp     r0, #4
        bhs     sl_next
        add     r1, r0, #1
        str     r1, [r9, #DV_C]
        tst     r0, #1                  @ the rise: down for k even, up for odd
        ldreq   r1, =-SWEEP_U
        ldrne   r1, =SWEEP_U
        str     r1, [r9, #DV_E]
        ldr     r1, [r9, #DV_K]         @ its angle: the turn + k quarter turns
        add     r0, r1, r0, lsl #14
        mov     r0, r0, lsl #16
        mov     r0, r0, lsr #16
        stmfd   r13!, {r0}
        bl      d_cos
        mov     r6, r0
        ldmfd   r13!, {r0}
        bl      d_sin
        mov     r7, r0
        ldr     r9, =dv
        ldr     r0, [r9, #DV_M]
        add     r4, r8, #G_SWEEP        @ its sweep (the kept offsets)
        add     r4, r4, r0, lsl #5
        sub     r4, r4, r0, lsl #2
        ldr     r1, =GEOM_WORDS * 4     @ its octahedron (its centre)
        qmul    r1, r1, r0, r2, r3
        add     r12, r8, r1
        add     r12, r12, #G_MSGEOM
        mov     r1, #SHIP_BYTES         @ its station (its direction)
        qmul    r1, r1, r0, r2, r3
        add     r5, r8, r1
        add     r5, r5, #G_SHIPS
        ldr     r8, [r9, #DV_E]
        mov     r3, #0
2:      add     r0, r4, #4              @ a = (A1 cos + A2 sin) >> 14
        ldr     r0, [r0, r3]
        qmul    r0, r0, r6, r1, r2
        add     r1, r4, #16
        ldr     r1, [r1, r3]
        qmul    r1, r1, r7, r2, r14
        add     r0, r0, r1
        mov     r0, r0, asr #14
        add     r1, r12, #200           @ the apex: the centre + a
        ldr     r1, [r1, r3]
        add     r1, r1, r0
        add     r2, r9, #DV_P
        str     r1, [r2, r3]
        ldr     r2, =SWEEP_A10          @ its way: a A10 >> 10 + u rise >> 14
        qmul    r0, r0, r2, r1, r14
        mov     r0, r0, asr #10
        ldr     r1, [r5, r3]
        qmul    r1, r1, r8, r2, r14
        add     r0, r0, r1, asr #14
        ldr     r2, =SWEEP_LEN          @ its end: the apex + way SWEEP_LEN >> 14
        qmul    r0, r0, r2, r1, r14
        add     r2, r9, #DV_P
        ldr     r1, [r2, r3]
        add     r1, r1, r0, asr #14
        add     r2, r9, #DV_P + 12
        str     r1, [r2, r3]
        add     r3, r3, #4
        cmp     r3, #12
        blo     2b
        ldr     r0, =dv + DV_P
        mov     r1, #0
        bl      d_cam_far
        ldr     r0, =dv + DV_P + 12
        mov     r1, #12
        bl      d_cam_far
        bl      d_line
        b       sl_line
sl_next:
        ldr     r9, =dv
        ldr     r0, [r9, #DV_M]
        add     r0, r0, #1
        str     r0, [r9, #DV_M]
        b       sl_ship
        .ltorg

@ R1 R2 = a vector's x y (R3 its z, kept) -> R1 R2 turned by -phi about z
@ (the ring's frame: DV_C, DV_S its cos and sin). Corrupts R0, R4-R7.
        .macro  ring_turn
        ldr     r4, =dv
        ldr     r5, [r4, #DV_C]
        ldr     r6, [r4, #DV_S]
        qmul    r0, r1, r5, r4, r7      @ x c + y s
        qmul    r4, r2, r6, r4, r7
        add     r0, r0, r4
        qmul    r4, r2, r5, r4, r7      @ y c - x s
        qmul    r7, r1, r6, r7, r2
        sub     r2, r4, r7
        mov     r1, r0, asr #14
        mov     r2, r2, asr #14
        .endm

debris_lines:
        stmfd   r13!, {r14}
        ldr     r0, [r8, #G_DEBRIS]
        subs    r0, r0, #1
        ldmltfd r13!, {pc}
        ldr     r9, =dv
        str     r0, [r9, #DV_F]
        ldr     r0, [r10, #CTX_LPTR]    @ the room: FRAME_LINES less the lines so far, the
        ldr     r1, [r10, #CTX_LINES]   @ marker, the palette's and the sounds'; at most
        sub     r0, r0, r1              @ DEBRIS_LINES
        sub     r0, r0, #4
        mov     r0, r0, lsr #2
        rsb     r0, r0, #FRAME_LINES - 1 - NPALETTE
        ldr     r1, [r8, #G_SOUNDS]
1:      movs    r1, r1, lsr #1
        subcs   r0, r0, #1
        bne     1b
        cmp     r0, #DEBRIS_LINES
        movgt   r0, #DEBRIS_LINES
        cmp     r0, #0
        ldmlefd r13!, {pc}
        str     r0, [r9, #DV_ROOM]
        ldr     r0, [r9, #DV_F]         @ the ring's turn: phi = 33 f >> 2
        add     r0, r0, r0, lsl #5
        mov     r0, r0, asr #2
        stmfd   r13!, {r0}
        bl      d_cos
        str     r0, [r9, #DV_C]
        ldmfd   r13!, {r0}
        bl      d_sin
        str     r0, [r9, #DV_S]
        add     r12, r10, #CTX_EYE      @ the eye and the basis in the ring's frame
        add     r9, r9, #DV_EYE
        mov     r8, #4
2:      ldmia   r12!, {r1, r2, r3}
        ring_turn
        stmia   r9!, {r1, r2, r3}
        subs    r8, r8, #1
        bne     2b
        mov     r0, #TERRAIN            @ the marker
        bl      d_marker
        ldr     r9, =dv
        ldr     r0, [r10, #CTX_LPTR]
        str     r0, [r9, #DV_MARK]
        ldr     r0, =d_segs
        str     r0, [r9, #DV_SEG]
        ldr     r0, =NSEGS
        str     r0, [r9, #DV_LEFT]
        ldr     r0, =DEBRIS_FAR
        str     r0, [r9, #DV_FAR]
        ldr     r0, =d_half
        str     r0, [r9, #DV_HALF]
        b       dl_first
dl_seg:
        ldr     r9, =dv
        ldr     r0, [r9, #DV_SEG]
        add     r0, r0, #SEG_BYTES
        str     r0, [r9, #DV_SEG]
dl_first:
        ldr     r0, [r9, #DV_LEFT]
        subs    r0, r0, #1
        blt     dl_done
        str     r0, [r9, #DV_LEFT]
        ldr     r0, [r9, #DV_ROOM]
        cmp     r0, #0
        ble     dl_done
        bl      d_mid                   @ its middle (DV_MID)
        ldr     r9, =dv
        ldr     r0, [r9, #DV_SEG]       @ its reach
        ldr     r0, [r0, #SG_REACH]
        str     r0, [r9, #DV_REACH]
        bl      d_segment
        ldr     r9, =dv
        ldr     r1, [r9, #DV_ROOM]
        sub     r1, r1, r0
        str     r1, [r9, #DV_ROOM]
        b       dl_seg
dl_done:
        ldr     r9, =dv                 @ none: the marker taken back
        ldr     r0, [r9, #DV_MARK]
        ldr     r1, [r10, #CTX_LPTR]
        cmp     r0, r1
        subeq   r0, r0, #4
        streq   r0, [r10, #CTX_LPTR]
        bl      d_count
        ldmfd   r13!, {pc}
        .ltorg

@ DV_MID = a segment's middle (world), DV_EYE the eye and basis (camera rows),
@ DV_REACH its reach, DV_FAR how far (a coordinate) its middle may be from
@ the eye, DV_HALF -> a routine putting its half (world) at DV_MID + 12: its
@ line onto the frame's, unless culled or clipped away (debris_ref.
@ segment_line). -> R0 = 1 if a line, else 0. Corrupts R0-R9, R12.
d_segment:
        stmfd   r13!, {r14}
        ldr     r9, =dv
        add     r0, r9, #DV_MID         @ less the eye: near enough?
        ldmia   r0, {r4, r5, r6}
        add     r0, r9, #DV_EYE
        ldmia   r0, {r0, r1, r2}
        sub     r4, r4, r0
        sub     r5, r5, r1
        sub     r6, r6, r2
        ldr     r0, [r9, #DV_FAR]
        .irp    rc, r4, r5, r6
        cmp     \rc, r0
        bgt     ds_no
        cmn     \rc, r0
        blt     ds_no
        .endr
        ldr     r12, [r9, #DV_REACH]    @ its reach
        add     r0, r9, #DV_EYE + 36    @ its depth: in front of the near plane, nearly?
        ldmia   r0, {r0, r1, r2}
        qmul    r7, r0, r4, r3, r8
        qmul    r0, r1, r5, r3, r8
        add     r7, r7, r0
        qmul    r0, r2, r6, r3, r8
        add     r7, r7, r0
        mov     r7, r7, asr #14         @ cz
        ldr     r0, [r10, #CTX_ZNEAR]
        add     r1, r7, r12
        cmp     r1, r0
        blt     ds_no
        ldr     r0, =CULL_K             @ the cull: its reach times the planes' normals
        qmul    r12, r12, r0, r1, r3
        str     r7, [r9, #DV_CZ]
        add     r0, r9, #DV_EYE + 12    @ cx: within the side planes?
        ldmia   r0, {r0, r1, r2}
        qmul    r3, r0, r4, r8, r14
        qmul    r0, r1, r5, r8, r14
        add     r3, r3, r0
        qmul    r0, r2, r6, r8, r14
        add     r3, r3, r0
        mov     r3, r3, asr #14
        str     r3, [r9, #DV_CX]
        ldr     r0, [r10, #CTX_FX]
        qmul    r0, r0, r3, r8, r14     @ fx cx
        mov     r1, r7, lsl #10
        add     r1, r1, r7, lsl #8      @ 1280 cz
        add     r2, r1, r0
        cmn     r2, r12
        blt     ds_no
        sub     r2, r1, r0
        sub     r2, r2, r7
        cmn     r2, r12
        blt     ds_no
        add     r0, r9, #DV_EYE + 24    @ cy: within the top and bottom?
        ldmia   r0, {r0, r1, r2}
        qmul    r3, r0, r4, r8, r14
        qmul    r0, r1, r5, r8, r14
        add     r3, r3, r0
        qmul    r0, r2, r6, r8, r14
        add     r3, r3, r0
        mov     r3, r3, asr #14
        str     r3, [r9, #DV_CY]
        ldr     r0, [r10, #CTX_FY]
        qmul    r0, r0, r3, r8, r14     @ fy cy
        mov     r1, r7, lsl #11         @ 2048 cz
        sub     r2, r1, r0
        cmn     r2, r12
        blt     ds_no
        add     r2, r1, r0
        sub     r2, r2, r7
        cmn     r2, r12
        blt     ds_no
        ldr     r0, [r9, #DV_HALF]      @ its half (DV_MID + 12), in camera space
        mov     r14, pc
        mov     pc, r0
        ldr     r9, =dv
        add     r0, r9, #DV_MID + 12
        ldmia   r0, {r4, r5, r6}
        add     r12, r9, #DV_EYE + 12
        mov     r9, #3
3:      ldmia   r12!, {r0, r1, r2}
        qmul    r7, r0, r4, r3, r8
        qmul    r0, r1, r5, r3, r8
        add     r7, r7, r0
        qmul    r0, r2, r6, r3, r8
        add     r7, r7, r0
        mov     r7, r7, asr #14
        str     r7, [r13, #-4]!
        subs    r9, r9, #1
        bne     3b
        ldmfd   r13!, {r4, r5, r6}      @ (hz, hy, hx)
        ldr     r9, =dv
        ldr     r2, [r9, #DV_CX]
        ldr     r1, [r9, #DV_CY]
        ldr     r3, [r9, #DV_CZ]
        add     r0, r2, r6              @ A = c + h, B = c - h
        add     r7, r1, r5
        add     r8, r3, r4
        add     r9, r10, #CTX_A
        stmia   r9, {r0, r7, r8}
        sub     r0, r2, r6
        sub     r7, r1, r5
        sub     r8, r3, r4
        add     r9, r10, #CTX_B
        stmia   r9, {r0, r7, r8}
        bl      d_line
        ldmfd   r13!, {pc}
ds_no:  mov     r0, #0
        ldmfd   r13!, {pc}
        .ltorg

@ DV_SEG -> a segment, DV_F = f: its middle (DV_MID), as debris_ref.segment_mid
@ (moving: its eased fraction e, DV_E, for d_half). Corrupts R0-R9, R12.
        .equ    SG_D0, 0                @ a segment (debris_ref.segment_words)
        .equ    SG_W, 12
        .equ    SG_ANG, 24
        .equ    SG_R0, 28
        .equ    SG_R1, 32
        .equ    SG_SLOT, 36
        .equ    SG_A, 48
        .equ    SG_P, 60
        .equ    SG_Q, 72
        .equ    SG_SPIN4, 84
        .equ    SG_SETTLE, 88
        .equ    SG_INV, 92
        .equ    SG_REACH, 96
d_mid:
        stmfd   r13!, {r14}
        ldr     r9, =dv
        ldr     r12, [r9, #DV_SEG]
        ldr     r8, [r9, #DV_F]
        ldr     r0, [r12, #SG_SETTLE]
        cmp     r8, r0
        blt     dm_moving
        add     r1, r12, #SG_SLOT       @ settled: its slot
        ldmia   r1, {r1, r2, r3}
        add     r4, r9, #DV_MID
        stmia   r4, {r1, r2, r3}
        ldmfd   r13!, {pc}
dm_moving:
        ldr     r1, [r12, #SG_INV]      @ x = min(f inv >> 6, 1)
        qmul    r0, r8, r1, r2, r3
        mov     r0, r0, asr #6
        cmp     r0, #1 << 14
        movgt   r0, #1 << 14
        qmul    r1, r0, r0, r2, r3      @ e = 3 x^2 - 2 x^3
        mov     r1, r1, asr #14
        qmul    r2, r1, r0, r3, r4
        mov     r2, r2, asr #14
        add     r1, r1, r1, lsl #1
        sub     r7, r1, r2, lsl #1      @ e
        str     r7, [r9, #DV_E]
        ldr     r1, [r12, #SG_ANG]      @ its direction: d0 cos(e ang) + w sin(e ang)
        qmul    r0, r7, r1, r2, r3
        mov     r0, r0, asr #14
        stmfd   r13!, {r0}
        bl      d_cos
        mov     r5, r0
        ldmfd   r13!, {r0}
        bl      d_sin
        mov     r6, r0
        ldr     r0, [r12, #SG_R1]       @ its radius: r0 + (r1 - r0) e
        ldr     r1, [r12, #SG_R0]
        sub     r0, r0, r1
        qmul    r0, r0, r7, r2, r3
        add     r4, r1, r0, asr #14
        add     r9, r9, #DV_MID
        mov     r3, #0
1:      ldr     r0, [r12, r3]           @ d0
        qmul    r0, r0, r5, r1, r2
        add     r1, r12, #SG_W
        ldr     r1, [r1, r3]
        qmul    r1, r1, r6, r2, r14
        add     r0, r0, r1
        mov     r0, r0, asr #14
        qmul    r0, r0, r4, r1, r2      @ times the radius
        mov     r0, r0, asr #14
        str     r0, [r9, r3]
        add     r3, r3, #4
        cmp     r3, #12
        blo     1b
        ldmfd   r13!, {pc}

@ DV_SEG -> a segment, DV_F = f (DV_E, moving): its half (DV_MID + 12), as
@ debris_ref.segment_half. Corrupts R0-R9, R12.
d_half:
        stmfd   r13!, {r14}
        ldr     r9, =dv
        ldr     r12, [r9, #DV_SEG]
        ldr     r8, [r9, #DV_F]
        ldr     r0, [r12, #SG_SETTLE]
        subs    r0, r8, r0
        blt     1f
        mov     r1, #TUMBLE16           @ settled: theta spin + TUMBLE16 (f - settle)
        qmul    r0, r0, r1, r2, r3      @ (f - settle < 2^15 frames: 43 minutes)
        ldr     r1, [r12, #SG_SPIN4]
        add     r0, r0, r1, lsl #2
        b       2f
1:      ldr     r1, [r12, #SG_SPIN4]    @ moving: theta = spin4 e >> 12
        ldr     r7, [r9, #DV_E]
        qmul    r0, r1, r7, r2, r3
        mov     r0, r0, asr #12
d_turn:                                 @ (R0 = the angle, R9 -> dv, R12 -> SG_A, SG_P, SG_Q)
2:      mov     r0, r0, lsl #16         @ a + (p cos + q sin) >> 14
        mov     r0, r0, lsr #16
        stmfd   r13!, {r0}
        bl      d_cos
        mov     r5, r0
        ldmfd   r13!, {r0}
        bl      d_sin
        mov     r6, r0
        add     r9, r9, #DV_MID + 12
        mov     r3, #0
3:      add     r0, r12, #SG_P
        ldr     r0, [r0, r3]
        qmul    r0, r0, r5, r1, r2
        add     r1, r12, #SG_Q
        ldr     r1, [r1, r3]
        qmul    r1, r1, r6, r2, r14
        add     r0, r0, r1
        add     r1, r12, #SG_A
        ldr     r1, [r1, r3]
        add     r0, r1, r0, asr #14
        str     r0, [r9, r3]
        add     r3, r3, #4
        cmp     r3, #12
        blo     3b
        ldmfd   r13!, {pc}
        .ltorg

@ A wreck's half (DV_WSEG -> its segment, DV_AGE its age): turned about its
@ axis by its spin times its age, at DV_MID + 12 (debris_ref.wreck_half).
@ Corrupts R0-R9, R12.
        .equ    W_SPIN, 60              @ a wreck's segment (game_ref.WRECK_WORDS): its
        .equ    W_ABC, 24               @ half's a, p, q at 24, 36, 48 (a debris segment's 48, 60, 72)
w_half:
        stmfd   r13!, {r14}
        ldr     r9, =dv
        ldr     r12, [r9, #DV_WSEG]
        ldr     r0, [r12, #W_SPIN]
        ldr     r1, [r9, #DV_AGE]
        qmul    r0, r0, r1, r2, r3
        sub     r12, r12, #SG_A - W_ABC
        b       d_turn

wreck_lines:
        stmfd   r13!, {r14}
        ldr     r9, =dv
        str     r8, [r9, #DV_GAME]
        add     r0, r10, #CTX_EYE       @ the eye and basis as they are
        add     r1, r9, #DV_EYE
        ldmia   r0!, {r2-r7}
        stmia   r1!, {r2-r7}
        ldmia   r0, {r2-r7}
        stmia   r1, {r2-r7}
        ldr     r0, =WRECK_FAR
        str     r0, [r9, #DV_FAR]
        ldr     r0, =WRECK_REACH
        str     r0, [r9, #DV_REACH]
        ldr     r0, =w_half
        str     r0, [r9, #DV_HALF]
        mov     r0, #0                  @ the pass: yellow, then green
        str     r0, [r9, #DV_K]
wl_pass:
        ldr     r9, =dv
        ldr     r0, [r9, #DV_K]
        cmp     r0, #2
        bhs     wl_done
        cmp     r0, #0
        moveq   r0, #YELLOW_C
        movne   r0, #GREEN_C
        bl      d_marker
        ldr     r9, =dv
        ldr     r0, [r10, #CTX_LPTR]
        str     r0, [r9, #DV_MARK]
        mov     r0, #0
        str     r0, [r9, #DV_M]
wl_ship:
        ldr     r9, =dv                 @ each mothership's wreck, if any
        ldr     r0, [r9, #DV_M]
        cmp     r0, #NSHIPS
        bhs     wl_end
        ldr     r8, [r9, #DV_GAME]
        add     r1, r8, #G_WRECK
        ldr     r1, [r1, r0, lsl #2]
        subs    r1, r1, #1
        blt     wl_nship
        str     r1, [r9, #DV_AGE]
        ldr     r1, =WRECK_SHIP_BYTES
        qmul    r2, r0, r1, r3, r4
        add     r2, r2, r8
        add     r2, r2, #G_WSEGS
        ldr     r0, [r9, #DV_K]         @ the pass's edges: the first YELLOW_EDGES, or the rest
        cmp     r0, #0
        moveq   r1, #WRECK_YELLOW
        movne   r1, #WRECK_EDGES - WRECK_YELLOW
        addne   r2, r2, #WRECK_YELLOW * WRECK_BYTES
        str     r2, [r9, #DV_WSEG]
        str     r1, [r9, #DV_LEFT]
wl_seg:
        ldr     r9, =dv
        ldr     r0, [r9, #DV_LEFT]
        subs    r0, r0, #1
        blt     wl_nship
        str     r0, [r9, #DV_LEFT]
        ldr     r12, [r9, #DV_WSEG]     @ its middle: its sixteenths >> 4
        ldmia   r12, {r0, r1, r2}
        mov     r0, r0, asr #4
        mov     r1, r1, asr #4
        mov     r2, r2, asr #4
        add     r3, r9, #DV_MID
        stmia   r3, {r0, r1, r2}
        bl      d_segment
        ldr     r9, =dv
        ldr     r0, [r9, #DV_WSEG]
        add     r0, r0, #WRECK_BYTES
        str     r0, [r9, #DV_WSEG]
        b       wl_seg
wl_nship:
        ldr     r9, =dv
        ldr     r0, [r9, #DV_M]
        add     r0, r0, #1
        str     r0, [r9, #DV_M]
        b       wl_ship
wl_end:
        ldr     r9, =dv                 @ none: the marker taken back
        ldr     r0, [r9, #DV_MARK]
        ldr     r1, [r10, #CTX_LPTR]
        cmp     r0, r1
        subeq   r0, r0, #4
        streq   r0, [r10, #CTX_LPTR]
        ldr     r0, [r9, #DV_K]
        add     r0, r0, #1
        str     r0, [r9, #DV_K]
        b       wl_pass
wl_done:
        bl      d_count
        ldmfd   r13!, {pc}
        .ltorg

        .align  2
dv:     .space  172
