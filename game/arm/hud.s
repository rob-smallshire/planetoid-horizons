@ hud.s: the scanner and HUD as lines, exactly as phgame.hud_ref.hud_items.
@
@ hud_lines: R10 = the context, R11 = the squares, R8 -> the game's block,
@ R7 -> the flight block: the HUD's lines onto the frame's, a colour marker
@ wherever the colour changes; then their count; none while the camera is
@ mostly the vantage's. Corrupts R0-R9, R12.
@
@ tally_sprites: R9 -> the sprite list, R8 -> the game's block: the tally's
@ sprites onto it, as objects_ref.tally_sprites. Corrupts R0-R8, R12.
@
@ space_text_sprites: the battle in space's words (below).

        .include "hud-tables.s"
        .include "game-equates.s"        @ (the game's block and constants)

        .equ    CTX_LINES, 184           @ (the render context's, render.s)
        .equ    CTX_LPTR, 188
        .equ    FL_U, 0
        .equ    FL_H, 12
        .equ    FL_ALT, 24
        .equ    FL_SPEED, 28
        .equ    FL_GROUND, 56
        .equ    BLUE, 4
        .equ    RED, 1
        .equ    GREEN, 2
        .equ    YELLOW, 3
        .equ    MAGENTA, 5
        .equ    CYAN, 6
        .equ    WHITE, 7
        .equ    A16, 1 << 17
        .equ    S, 8192

        .equ    HU_GAME, 0              @ the working variables (hu)
        .equ    HU_FLIGHT, 4
        .equ    HU_COLOUR, 8
        .equ    HU_N, 12                @ the contacts
        .equ    HU_K, 16

        .text
        .global hud_lines, tally_sprites, space_text_sprites

        .macro  qmul rd, ra, rb, t1, t2
        add     \t1, \ra, \rb
        sub     \t2, \ra, \rb
        ldr     \t1, [r11, \t1, lsl #2]
        ldr     \t2, [r11, \t2, lsl #2]
        sub     \rd, \t1, \t2
        .endm

@ rd = (the vector at pa) . (the vector at pb); t1-t4 scratch, all distinct from rd, pa, pb.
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

hud_lines:
        stmfd   r13!, {r14}
        ldr     r0, [r7, #FL_VANTAGE]   @ none while the camera is mostly the vantage's
        cmp     r0, #0                  @ (flight_ref.vantage_hides_hud: its share past
        ble     0f                      @ VANTAGE_HUD)
        ldr     r1, [r7, #FL_VM]
        ldr     r2, [r7, #FL_VM + 4]
        ldr     r3, [r7, #FL_VM + 8]
        orr     r1, r1, r2
        orrs    r1, r1, r3
        beq     0f
        qmul    r1, r0, r0, r2, r3
        mov     r1, r1, asr #14
        qmul    r2, r1, r0, r3, r4
        mov     r2, r2, asr #14
        add     r1, r1, r1, lsl #1
        sub     r1, r1, r2, lsl #1
        cmp     r1, #VANTAGE_HUD
        ldmgtfd r13!, {pc}
0:
        ldr     r0, =hu
        str     r8, [r0, #HU_GAME]
        str     r7, [r0, #HU_FLIGHT]
        mvn     r1, #0
        str     r1, [r0, #HU_COLOUR]    @ (no colour yet: the first item has a marker)
        ldr     r0, [r8, #G_GONE]       @ the rule, the ellipse, the scale and its ticks
        cmp     r0, #0                  @ (in space, its space scale's)
        ldreq   r4, =h_static
        moveq   r5, #NSTATIC
        ldrne   r4, =h_static_space
        movne   r5, #NSTATIC_SPACE
1:      ldr     r1, [r4], #4
        mov     r0, #BLUE
        bl      item
        subs    r5, r5, #1
        bne     1b
        ldr     r0, =hu
        ldr     r8, [r0, #HU_GAME]
        ldr     r0, [r8, #G_GONE]
        cmp     r0, #0
        beq     0f
        ldr     r1, =((ALT_X - 2) | (MS_TICK_ROW << 8) | ((ALT_X - 1) << 16) | (MS_TICK_ROW << 24))
        mov     r0, #MAGENTA            @ the motherships' height
        bl      item
        ldr     r0, =hu                 @ the ship's marker, white (no terrain, no warning)
        ldr     r7, [r0, #HU_FLIGHT]
        mov     r6, #WHITE
        ldr     r0, [r7, #FL_ALT]
        bl      space_row
        b       3f
0:      ldr     r0, =hu                 @ the terrain beneath the ship
        ldr     r7, [r0, #HU_FLIGHT]
        ldr     r0, [r7, #FL_GROUND]
        mov     r0, r0, lsl #4
        bl      row_of
        mov     r1, #ALT_X + 1          @ (ALT_X + 1, row, ALT_X + 1, ALT_BOT)
        orr     r1, r1, r0, lsl #8
        orr     r1, r1, #(ALT_X + 1) << 16
        orr     r1, r1, #ALT_BOT << 24
        mov     r0, #RED
        bl      item
        ldr     r0, =hu                 @ the ship's marker: white, blinking red when low
        ldr     r7, [r0, #HU_FLIGHT]
        ldr     r8, [r0, #HU_GAME]
        mov     r6, #WHITE
        ldr     r1, [r7, #FL_ALT]
        ldr     r2, [r7, #FL_GROUND]
        sub     r1, r1, r2, lsl #4
        ldr     r2, =WARN
        cmp     r1, r2
        bge     2f
        bl      flying
        bne     2f
        ldr     r1, [r8, #G_FRAME]
        tst     r1, #2
        movne   r6, #RED
2:      ldr     r0, [r7, #FL_ALT]
        bl      row_of
3:      mov     r9, r0                  @ yc
        mov     r1, #ALT_X + 2          @ (ALT_X + 2, yc, ALT_X + 3, yc)
        orr     r1, r1, r9, lsl #8
        orr     r1, r1, #(ALT_X + 3) << 16
        orr     r1, r1, r9, lsl #24
        mov     r0, r6
        bl      item
        sub     r2, r9, #1              @ (ALT_X + 3, yc - 1, ALT_X + 3, yc + 1)
        mov     r1, #ALT_X + 3
        orr     r1, r1, r2, lsl #8
        orr     r1, r1, #(ALT_X + 3) << 16
        add     r2, r9, #1
        orr     r1, r1, r2, lsl #24
        mov     r0, r6
        bl      item
        sub     r2, r9, #2              @ (ALT_X + 4, yc - 2) and (ALT_X + 4, yc + 2)
        mov     r1, #ALT_X + 4
        orr     r1, r1, r2, lsl #8
        orr     r1, r1, r1, lsl #16
        mov     r0, r6
        bl      item
        add     r2, r9, #2
        mov     r1, #ALT_X + 4
        orr     r1, r1, r2, lsl #8
        orr     r1, r1, r1, lsl #16
        mov     r0, r6
        bl      item
        bl      contacts                @ the scanner's contacts
        ldr     r1, =((CX - 1) | (CY << 8) | ((CX + 1) << 16) | (CY << 24))
        mov     r0, #WHITE              @ the ship's foot
        bl      item
        ldr     r0, =hu                 @ the score: six digits
        ldr     r8, [r0, #HU_GAME]
        ldr     r0, [r8, #G_SCORE]
        ldr     r1, =1000000
3:      cmp     r0, r1
        subhs   r0, r0, r1
        bhs     3b
        ldr     r4, =hstr
        ldr     r5, =h_tens
        mov     r6, #6
4:      ldr     r1, [r5], #4
        mov     r2, #0
5:      cmp     r0, r1
        subhs   r0, r0, r1
        addhs   r2, r2, #1
        bhs     5b
        strb    r2, [r4], #1
        subs    r6, r6, #1
        bne     4b
        mov     r0, #255
        strb    r0, [r4]
        ldr     r0, =hstr
        mov     r1, #4                  @ at (4, 4)
        mov     r2, #4
        mov     r3, #YELLOW
        bl      text
        ldr     r0, =hu                 @ the lives: a mark each
        ldr     r8, [r0, #HU_GAME]
        ldr     r9, [r8, #G_LIVES]
        mov     r5, #6
6:      subs    r9, r9, #1
        blt     7f
        orr     r1, r5, #13 << 8        @ (x, 13, x, 13)
        orr     r1, r1, r1, lsl #16
        mov     r0, #WHITE
        bl      item
        sub     r1, r5, #1              @ (x - 1, 14, x + 1, 14)
        orr     r1, r1, #14 << 8
        add     r2, r5, #1
        orr     r1, r1, r2, lsl #16
        orr     r1, r1, #14 << 24
        mov     r0, #WHITE
        bl      item
        add     r5, r5, #6
        b       6b
7:      ldr     r0, =hu                 @ the humans left: H and two digits
        ldr     r8, [r0, #HU_GAME]
        mov     r0, #0
        mov     r1, #0
8:      add     r2, r8, #G_HUMANS
        ldr     r2, [r2, r1, lsl #2]
        cmp     r2, #LOST
        addne   r0, r0, #1
        add     r1, r1, #1
        cmp     r1, #NHUMANS
        blo     8b
9:      cmp     r0, #100
        subhs   r0, r0, #100
        bhs     9b
        mov     r2, #0
10:     cmp     r0, #10
        subhs   r0, r0, #10
        addhs   r2, r2, #1
        bhs     10b
        ldr     r4, =hstr
        mov     r1, #GLYPH_H
        strb    r1, [r4]
        strb    r2, [r4, #1]
        strb    r0, [r4, #2]
        mov     r1, #255
        strb    r1, [r4, #3]
        ldr     r0, =hstr
        mov     r1, #4                  @ at (4, 20)
        mov     r2, #20
        mov     r3, #GREEN
        bl      text
        ldr     r0, =hu                 @ the level: L and two digits (issue #10)
        ldr     r8, [r0, #HU_GAME]
        ldr     r0, [r8, #G_LEVEL]
11:     cmp     r0, #100
        subhs   r0, r0, #100
        bhs     11b
        mov     r2, #0
12:     cmp     r0, #10
        subhs   r0, r0, #10
        addhs   r2, r2, #1
        bhs     12b
        ldr     r4, =hstr
        mov     r1, #GLYPH_L
        strb    r1, [r4]
        strb    r2, [r4, #1]
        strb    r0, [r4, #2]
        mov     r1, #255
        strb    r1, [r4, #3]
        ldr     r0, =hstr
        mov     r1, #20                 @ at (20, 20)
        mov     r2, #20
        mov     r3, #CYAN
        bl      text
        ldr     r0, =hu                 @ the smart bombs: a magenta mark each,
        ldr     r8, [r0, #HU_GAME]      @ (x, 21, x, 23), x from SHIP_X by 3
        ldr     r9, [r8, #G_BOMBS]
        cmp     r9, #SMART_SHOWN
        movgt   r9, #SMART_SHOWN
        mov     r5, #SHIP_X
20:     subs    r9, r9, #1
        blt     21f
        orr     r1, r5, #21 << 8
        orr     r1, r1, r5, lsl #16
        orr     r1, r1, #23 << 24
        mov     r0, #MAGENTA
        bl      item
        add     r5, r5, #3
        b       20b
21:     ldr     r0, =hu                 @ the speed bar: cyan, magenta in reverse
        ldr     r7, [r0, #HU_FLIGHT]
        ldr     r6, [r7, #FL_SPEED]
        movs    r0, r6
        rsbmi   r0, r0, #0
        mov     r1, #SPEED_K
        qmul    r0, r0, r1, r2, r3
        add     r0, r0, #1 << 14
        movs    r0, r0, asr #15
        beq     11f
        add     r0, r0, #SHIP_X - 1     @ (SHIP_X, 28, SHIP_X - 1 + bar, 28)
        mov     r1, #SHIP_X
        orr     r1, r1, #28 << 8
        orr     r1, r1, r0, lsl #16
        orr     r1, r1, #28 << 24
        cmp     r6, #0
        movlt   r0, #MAGENTA
        movge   r0, #CYAN
        bl      item
11:     ldr     r0, =hu                 @ GAME OVER; PLANET LOST
        ldr     r8, [r0, #HU_GAME]
        ldr     r0, [r8, #G_LIVES]
        cmp     r0, #0
        bne     12f
        ldr     r0, [r8, #G_DEAD]
        cmp     r0, #0
        bne     12f
        ldr     r0, =h_over
        mov     r1, #62
        mov     r2, #140
        mov     r3, #WHITE
        bl      text
        b       13f
12:     mov     r0, #0                  @ (none left?)
        mov     r1, #0
14:     add     r2, r8, #G_HUMANS
        ldr     r2, [r2, r1, lsl #2]
        cmp     r2, #LOST
        addne   r0, r0, #1
        add     r1, r1, #1
        cmp     r1, #NHUMANS
        blo     14b
        cmp     r0, #0
        bne     13f
        ldr     r0, [r8, #G_PHASE]      @ (but in the battle in space, and once won)
        cmp     r0, #SPACE
        cmpne   r0, #WON
        beq     13f
        ldr     r0, =h_lost
        mov     r1, #58
        mov     r2, #140
        mov     r3, #RED
        bl      text
13:     bl      name_lines              @ the level's name, if room (issue #17)
        bl      line_count
        ldmfd   r13!, {pc}

        .equ    NAME_LINES_MAX, 254 - 6 @ (254 less the palette's 4, the music's and the whine's)

@ The level's name (hud_ref.name_items) after the HUD's, for a level's first
@ BANNER_FRAMES on the planetoid (arriving or attacking; lives left), if the frame has room
@ for it all: 254 less the lines so far and the tail's (the palette's, the
@ music's, the whine's and the sounds': objects_ref.frame_lines). Corrupts R0-R9.
name_lines:
        stmfd   r13!, {r14}
        ldr     r0, =hu
        ldr     r8, [r0, #HU_GAME]
        ldr     r0, [r8, #G_LIVES]      @ (not once the game is over)
        cmp     r0, #0
        ldmlefd r13!, {pc}
        ldr     r0, [r8, #G_GONE]
        cmp     r0, #0
        ldmnefd r13!, {pc}
        ldr     r0, [r8, #G_PHASE]
        cmp     r0, #ARRIVE
        cmpne   r0, #ATTACK
        ldmnefd r13!, {pc}
        ldr     r0, [r8, #G_LEVEL_T]
        cmp     r0, #BANNER_FRAMES
        ldmgefd r13!, {pc}
        ldr     r0, [r8, #G_LEVEL]      @ its record: NAME_BYTES a level (past NAMED,
        cmp     r0, #NAMED              @ NAMED's)
        movgt   r0, #NAMED
        cmp     r0, #1
        movlt   r0, #1
        sub     r0, r0, #1
        ldr     r6, =h_names
        add     r6, r6, r0, lsl #5
        ldr     r0, [r10, #CTX_LPTR]    @ the room
        ldr     r1, [r10, #CTX_LINES]
        sub     r0, r0, r1
        sub     r0, r0, #4
        mov     r0, r0, lsr #2
        rsb     r0, r0, #NAME_LINES_MAX
        ldr     r1, [r8, #G_SOUNDS]
1:      movs    r1, r1, lsr #1
        subcs   r0, r0, #1
        bne     1b
        ldrb    r1, [r6, #1]
        cmp     r1, r0
        ldmgtfd r13!, {pc}
        add     r0, r6, #2
        ldrb    r1, [r6]
        mov     r2, #NAME_ROW
        mov     r3, #NAME_COLOUR
        bl      text
        ldmfd   r13!, {pc}
        .ltorg

@ R0 = a colour, R1 = a line: onto the frame's lines, after a colour marker if
@ the colour changes. Corrupts R0-R3.
item:
        stmfd   r13!, {r1, r14}
        ldr     r2, =hu
        ldr     r3, [r2, #HU_COLOUR]
        cmp     r0, r3
        strne   r0, [r2, #HU_COLOUR]
        blne    emit_marker
        ldmfd   r13!, {r0}
        bl      emit_line
        ldmfd   r13!, {pc}

@ R0 -> glyph numbers (255 ends), R1 R2 = x y, R3 = a colour: the text as items.
@ Corrupts R0-R9.
text:
        stmfd   r13!, {r14}
        mov     r6, r0
        mov     r7, r1
        mov     r8, r2
        mov     r9, r3
1:      ldrb    r0, [r6], #1
        cmp     r0, #255
        ldmeqfd r13!, {pc}
        ldr     r4, =h_glyphs           @ its segments: 24 bytes a glyph
        add     r0, r0, r0, lsl #1
        add     r4, r4, r0, lsl #3
        ldrb    r5, [r4], #1
2:      subs    r5, r5, #1
        blt     3f
        ldrb    r0, [r4], #1            @ (x + x0, y + y0, x + x1, y + y1)
        add     r1, r0, r7
        ldrb    r0, [r4], #1
        add     r0, r0, r8
        orr     r1, r1, r0, lsl #8
        ldrb    r0, [r4], #1
        add     r0, r0, r7
        orr     r1, r1, r0, lsl #16
        ldrb    r0, [r4], #1
        add     r0, r0, r8
        orr     r1, r1, r0, lsl #24
        mov     r0, r9
        stmfd   r13!, {r4, r5}
        bl      item
        ldmfd   r13!, {r4, r5}
        b       2b
3:      add     r7, r7, #4
        b       1b

@ R0 = a height (A16) -> R0 = its altimeter row (hud_ref.row_of). Corrupts R1-R3.
row_of:
        ldr     r1, =Q95
        cmp     r0, r1
        movlt   r0, r1
        ldr     r1, =ALT_MAX
        cmp     r0, r1
        movgt   r0, r1
        ldr     r1, =Q95
        sub     r0, r0, r1
        mov     r0, r0, asr #2
        mov     r1, #ALT_K
        qmul    r0, r0, r1, r2, r3
        add     r0, r0, #1 << 14
        mov     r0, r0, asr #15
        rsb     r0, r0, #ALT_BOT
        mov     pc, r14

@ R0 = a height (A16) -> R0 = its altimeter row in space (hud_ref.space_row:
@ the shell's scale, SPACE_LO-SPACE_HI). Corrupts R1-R3.
space_row:
        ldr     r1, =SPACE_LO
        cmp     r0, r1
        movlt   r0, r1
        ldr     r1, =SPACE_HI
        cmp     r0, r1
        movgt   r0, r1
        ldr     r1, =SPACE_LO
        sub     r0, r0, r1
        mov     r0, r0, asr #4
        ldr     r1, =SPACE_K
        qmul    r0, r0, r1, r2, r3
        add     r0, r0, #1 << 16
        mov     r0, r0, asr #17
        rsb     r0, r0, #ALT_BOT
        mov     pc, r14

@ -> EQ if the ship flies (not dead, lives left). R8 -> the game. Corrupts R1.
flying:
        ldr     r1, [r8, #G_DEAD]
        cmp     r1, #0
        movne   pc, r14
        ldr     r1, [r8, #G_LIVES]
        cmp     r1, #0
        moveq   r1, #1
        movne   r1, #0
        cmp     r1, #0
        mov     pc, r14

@ The scanner's contacts (hud_ref.contact), sorted by colour then far to near
@ (stably), as sticks. Corrupts R0-R9, R12.
contacts:
        stmfd   r13!, {r14}
        ldr     r0, =hu                 @ the ship's frame: u, h, left = u x h (hf)
        ldr     r7, [r0, #HU_FLIGHT]
        ldr     r9, =hf
        .irp    c, 0, 4, 8
        ldr     r1, [r7, #FL_U + \c]
        mov     r1, r1, asr #14
        str     r1, [r9, #\c]
        ldr     r1, [r7, #FL_H + \c]
        mov     r1, r1, asr #14
        str     r1, [r9, #12 + \c]
        .endr
        ldmia   r9, {r0, r1, r2}        @ u
        add     r3, r9, #12
        ldmia   r3, {r3, r4, r5}        @ h
        qmul    r6, r1, r5, r7, r8      @ left_x = (u_y h_z - u_z h_y) >> 14
        qmul    r12, r2, r4, r7, r8
        sub     r6, r6, r12
        mov     r6, r6, asr #14
        str     r6, [r9, #24]
        qmul    r6, r2, r3, r7, r8      @ left_y = (u_z h_x - u_x h_z) >> 14
        qmul    r12, r0, r5, r7, r8
        sub     r6, r6, r12
        mov     r6, r6, asr #14
        str     r6, [r9, #28]
        qmul    r6, r0, r4, r7, r8      @ left_z = (u_x h_y - u_y h_x) >> 14
        qmul    r12, r1, r3, r7, r8
        sub     r6, r6, r12
        mov     r6, r6, asr #14
        str     r6, [r9, #32]
        ldr     r0, =hu
        mov     r1, #0
        str     r1, [r0, #HU_N]
        ldr     r4, =hu                 @ the motherships present (their centres: the game's)
        ldr     r4, [r4, #HU_GAME]
        add     r4, r4, #G_SHIPS
        add     r4, r4, #28
        mov     r5, #0
1:      ldmia   r4, {r0, r1, r2}
        add     r4, r4, #40
        ldr     r3, =hu
        ldr     r3, [r3, #HU_GAME]
        add     r3, r3, #G_PRESENT
        ldr     r3, [r3, r5, lsl #2]
        cmp     r3, #0
        beq     8f
        stmfd   r13!, {r4, r5}
        mov     r3, #0                  @ (rank 0: magenta)
        bl      contact
        ldmfd   r13!, {r4, r5}
8:      add     r5, r5, #1
        cmp     r5, #NSHIPS
        blo     1b
        ldr     r0, =hu                 @ the raiders: green, blinking yellow carrying
        ldr     r8, [r0, #HU_GAME]
        mov     r5, #0
2:      add     r9, r8, #G_RAIDERS
        mov     r0, #RAIDER_BYTES
        qmul    r0, r0, r5, r1, r2
        add     r9, r9, r0
        ldr     r0, [r9]                @ R_STATE
        cmp     r0, #0
        beq     3f
        mov     r3, #2                  @ (rank 2: green; 3: yellow)
        ldr     r0, [r9, #24]           @ R_CARRY
        cmp     r0, #0
        blt     4f
        ldr     r0, [r8, #G_FRAME]
        tst     r0, #2
        movne   r3, #3
4:      ldr     r0, [r9, #16]           @ R_ALT >> 4, along R_D
        mov     r0, r0, asr #4
        stmfd   r13!, {r3, r5}
        add     r1, r9, #4
        bl      along3
        ldmfd   r13!, {r3, r5}
        stmfd   r13!, {r5}
        bl      contact
        ldmfd   r13!, {r5}
        ldr     r0, =hu
        ldr     r8, [r0, #HU_GAME]
3:      add     r5, r5, #1
        cmp     r5, #MAX_RAIDERS
        blo     2b
        mov     r5, #0                  @ the foes: their kinds' colours
14:     add     r9, r8, #G_FOES
        mov     r0, #FOE_BYTES
        qmul    r0, r0, r5, r1, r2
        add     r9, r9, r0
        ldr     r0, [r9, #F_KIND]
        cmp     r0, #0
        beq     15f
        ldr     r1, =h_foe_ranks
        ldrb    r3, [r1, r0]
        ldr     r0, [r9, #F_ALT]        @ F_ALT >> 4, along F_D
        mov     r0, r0, asr #4
        stmfd   r13!, {r3, r5}
        add     r1, r9, #F_D
        bl      along3
        ldmfd   r13!, {r3, r5}
        stmfd   r13!, {r5}
        bl      contact
        ldmfd   r13!, {r5}
        ldr     r0, =hu
        ldr     r8, [r0, #HU_GAME]
15:     add     r5, r5, #1
        cmp     r5, #MAX_FOES
        blo     14b
        mov     r5, #0                  @ the humans not taken: yellow
5:      add     r0, r8, #G_HUMANS
        ldr     r0, [r0, r5, lsl #2]
        cmp     r0, #GROUND
        cmpne   r0, #MOVED
        cmpne   r0, #FALLING
        cmpne   r0, #TRACTOR
        bne     6f
        add     r0, r8, #G_HR
        ldr     r0, [r0, r5, lsl #2]
        mov     r0, r0, asr #4
        add     r1, r8, #G_HD
        add     r1, r1, r5, lsl #3
        add     r1, r1, r5, lsl #2
        stmfd   r13!, {r5}
        bl      along3
        mov     r3, #3
        bl      contact
        ldmfd   r13!, {r5}
        ldr     r0, =hu
        ldr     r8, [r0, #HU_GAME]
6:      add     r5, r5, #1
        cmp     r5, #NHUMANS
        blo     5b
        bl      flying                  @ the ship: at the centre, white
        bne     7f
        ldr     r0, =hu
        ldr     r7, [r0, #HU_FLIGHT]
        ldr     r2, [r7, #FL_ALT]
        sub     r2, r2, #A16
        mov     r2, r2, asr #STICK + 4  @ its height
        mov     r0, #4 << 16
        add     r0, r0, #CY * 16        @ key: rank 4, y16
        ldr     r1, =CX * 16
        bl      add_contact
7:      ldr     r4, =hc                 @ sorted (insertion, stable) by key
        ldr     r0, =hu
        ldr     r5, [r0, #HU_N]
        mov     r6, #1
8:      cmp     r6, r5
        bhs     9f
        add     r7, r4, r6, lsl #4
        ldmia   r7, {r0, r1, r2, r3}    @ key, x16, hgt, colour
        mov     r8, r6
10:     cmp     r8, #0
        beq     11f
        add     r9, r4, r8, lsl #4
        ldr     r12, [r9, #-16]
        cmp     r12, r0
        ble     11f
        stmfd   r13!, {r0-r3}
        sub     r12, r9, #16
        ldmia   r12, {r0-r3}
        stmia   r9, {r0-r3}
        ldmfd   r13!, {r0-r3}
        sub     r8, r8, #1
        b       10b
11:     add     r9, r4, r8, lsl #4
        stmia   r9, {r0, r1, r2, r3}
        add     r6, r6, #1
        b       8b
9:      mov     r6, #0                  @ the sticks: (x, y, x, y - hgt)
12:     cmp     r6, r5
        bhs     13f
        add     r7, r4, r6, lsl #4
        ldmia   r7, {r0, r1, r2, r3}
        mov     r0, r0, lsl #16         @ y16 (the key's low half)
        mov     r0, r0, lsr #16
        add     r0, r0, #8
        mov     r0, r0, asr #4          @ y
        add     r1, r1, #8
        mov     r1, r1, asr #4          @ x
        subs    r2, r0, r2              @ top, cut at row 0
        movmi   r2, #0
        orr     r1, r1, r0, lsl #8
        and     r0, r1, #0xFF
        orr     r1, r1, r0, lsl #16
        orr     r1, r1, r2, lsl #24
        mov     r0, r3
        stmfd   r13!, {r4, r5, r6}
        bl      item
        ldmfd   r13!, {r4, r5, r6}
        add     r6, r6, #1
        b       12b
13:     ldmfd   r13!, {pc}

@ R0 = a height (world), R1 -> a direction (1.14) -> R0 R1 R2 = the point there.
@ Corrupts R3-R5.
along3:
        ldr     r3, [r1]
        qmul    r3, r3, r0, r4, r5
        ldr     r4, [r1, #4]
        stmfd   r13!, {r3}
        qmul    r4, r4, r0, r3, r5
        stmfd   r13!, {r4}
        ldr     r4, [r1, #8]
        qmul    r2, r4, r0, r3, r5
        mov     r2, r2, asr #14
        ldmfd   r13!, {r1}
        mov     r1, r1, asr #14
        ldmfd   r13!, {r0}
        mov     r0, r0, asr #14
        mov     pc, r14

@ R0 R1 R2 = a point (world), R3 = its colour's rank (h_ranks: 0 magenta, 1 red, 2 green, 3 yellow):
@ a contact, unless beyond the ship's hemisphere (hud_ref.contact). Corrupts R0-R9, R12.
contact:
        stmfd   r13!, {r14}
        ldr     r9, =hp
        stmia   r9, {r0, r1, r2}
        mov     r12, r3
        ldr     r8, =hf
        dot28   r0, r9, r8, r1, r2, r3, r4 @ pu = p . u >> 14
        movs    r7, r0, asr #14
        ldmmifd r13!, {pc}              @ beyond the hemisphere
        dot28   r0, r9, r9, r1, r2, r3, r4 @ r = |p|
        bl      isqrt
        mov     r6, r0
        add     r7, r6, r7              @ den = r + pu
        mov     r0, #14                 @ (over 32767, in space far out: all halved)
        cmp     r7, #0x8000
        movhs   r7, r7, asr #1
        movhs   r0, #15
        str     r0, [r9, #12]
        add     r8, r8, #24             @ x16 = CX 16 + idiv(-(p . left >> 14) AX16, den)
        dot28   r0, r9, r8, r1, r2, r3, r4
        ldr     r1, [r9, #12]
        mov     r0, r0, asr r1
        rsb     r0, r0, #0
        mov     r1, #AX16
        bl      sdiv_scaled
        add     r5, r0, #CX * 16
        ldr     r8, =hf + 12            @ y16 = CY 16 - idiv((p . h >> 14) BY16, den)
        dot28   r0, r9, r8, r1, r2, r3, r4
        ldr     r1, [r9, #12]
        mov     r0, r0, asr r1
        mov     r1, #BY16
        bl      sdiv_scaled
        rsb     r0, r0, #CY * 16
        sub     r2, r6, #S              @ hgt = (r - S) >> STICK
        mov     r2, r2, asr #STICK
        add     r0, r0, r12, lsl #16    @ key: rank, y16
        mov     r1, r5
        bl      add_contact
        ldmfd   r13!, {pc}

@ R0 = v, R1 = k, R7 = den -> R0 = idiv(m16(v, k), den), truncated towards zero.
@ Corrupts R1-R4.
sdiv_scaled:
        stmfd   r13!, {r14}
        qmul    r0, r0, r1, r2, r3
        movs    r4, r0
        rsbmi   r0, r0, #0
        mov     r1, r7
        bl      udiv15
        cmp     r4, #0
        rsblt   r0, r0, #0
        ldmfd   r13!, {pc}

@ R0 = key (rank << 16 | y16), R1 = x16, R2 = hgt: onto the contacts (hc), its
@ colour from its rank. Corrupts R3, R4.
add_contact:
        ldr     r3, =hu
        ldr     r4, [r3, #HU_N]
        add     r4, r4, #1
        str     r4, [r3, #HU_N]
        sub     r4, r4, #1
        ldr     r3, =hc
        add     r3, r3, r4, lsl #4
        stmia   r3!, {r0, r1, r2}
        mov     r4, r0, lsr #16
        ldr     r0, =h_ranks
        ldrb    r4, [r0, r4]
        str     r4, [r3]
        mov     pc, r14

        .ltorg
        .align  2
@ The tally's sprites (objects_ref.tally_sprites): ATTACK WAVE, the level,
@ COMPLETED; BONUS X, the bonus; the humans counted so far, MAN_ROW a row.
tally_sprites:
        stmfd   r13!, {r14}
        ldr     r0, =t_words
        bl      t_word
        ldr     r0, [r8, #G_LEVEL]
        mov     r1, #LEVEL_X
        mov     r2, #TALLY_ROW
        bl      t_number
        ldr     r0, =t_words + 12
        bl      t_word
        ldr     r0, =t_words + 24
        bl      t_word
        ldr     r0, [r8, #G_BONUS]
        mov     r1, #BONUS_X
        mov     r2, #BONUS_ROW
        bl      t_number
        ldr     r7, [r8, #G_TALLIED]    @ the humans
        mov     r4, #MAN_X
        mov     r5, #MAN_Y
        mov     r6, #0
1:      subs    r7, r7, #1
        ldmltfd r13!, {pc}
        mov     r0, #TALLY_MAN
        mov     r1, r4
        mov     r2, r5
        bl      t_put
        add     r4, r4, #MAN_DX
        add     r6, r6, #1
        cmp     r6, #MAN_ROW
        moveq   r6, #0
        moveq   r4, #MAN_X
        addeq   r5, r5, #MAN_DY
        b       1b

@ space_text_sprites: R9 -> the sprite list, R8 -> the game's block, R7 -> the
@ flight block: the words, as objects_ref.text_sprites: a level's ATTACK WAVE
@ and its number for its first BANNER_FRAMES (issue #10); the battle in space's:
@ DESTROY THE MOTHERSHIPS for its first DESTROY_FRAMES, TRACTOR FIELD blinking
@ at the shell's edges; while the list has room. Corrupts R0-R3, R12.
space_text_sprites:
        stmfd   r13!, {r14}
        ldr     r0, [r8, #G_GONE]       @ a level's first BANNER_FRAMES on the planetoid,
        cmp     r0, #0                  @ arriving or attacking: ATTACK WAVE and its number
        bne     3f                      @ (issue #10), if the list has room for them all
        ldr     r0, [r8, #G_PHASE]
        cmp     r0, #ATTACK
        bhi     3f
        ldr     r0, [r8, #G_LEVEL_T]
        cmp     r0, #BANNER_FRAMES
        bge     3f
        ldr     r0, [r8, #G_LEVEL]      @ its digits: 1, 2, 3 or 4
        mov     r1, #2
        cmp     r0, #10
        addhs   r1, r1, #1
        cmp     r0, #100
        addhs   r1, r1, #1
        cmp     r0, #1000
        addhs   r1, r1, #1
        ldr     r2, [r9]
        add     r2, r2, r1
        cmp     r2, #MAX_SPRITES
        ldmhifd r13!, {pc}
        mov     r0, #TALLY_FIRST
        mov     r1, #BANNER_X
        mov     r2, #BANNER_ROW
        bl      t_put
        ldr     r0, [r8, #G_LEVEL]
        mov     r1, #BANNER_NUM_X
        mov     r2, #BANNER_ROW
        bl      t_number
        ldmfd   r13!, {pc}
3:      ldr     r0, [r8, #G_PHASE]
        cmp     r0, #SPACE
        ldmnefd r13!, {pc}
        ldr     r0, [r8, #G_PHASE_T]
        cmp     r0, #DESTROY_FRAMES
        bge     1f
        mov     r0, #TEXT_FIRST
        mov     r1, #TEXT0_X
        mov     r2, #TEXT0_Y
        bl      st_put
        mov     r0, #TEXT_FIRST + 1
        mov     r1, #TEXT1_X
        mov     r2, #TEXT1_Y
        bl      st_put
1:      ldr     r0, [r8, #G_FRAME]
        tst     r0, #4
        ldmeqfd r13!, {pc}
        ldr     r0, [r7, #FL_ALT]
        ldr     r1, =TRACTOR_HI
        cmp     r0, r1
        bge     2f
        ldr     r1, =TRACTOR_LO
        cmp     r0, r1
        ldmgtfd r13!, {pc}
2:      mov     r0, #TEXT_FIRST + 2
        mov     r1, #TEXT2_X
        mov     r2, #TEXT2_Y
        bl      st_put
        ldmfd   r13!, {pc}
st_put:                                 @ (t_put, if the list has room)
        ldr     r3, [r9]
        cmp     r3, #MAX_SPRITES
        movhs   pc, r14
        b       t_put

@ R0 -> a word's (sprite, x, y): t_put. Corrupts R0-R3, R12.
t_word:
        mov     r3, r0
        ldmia   r3, {r0, r1, r2}

@ R0 = a sprite, R1 R2 = where its anchor goes: onto the list at R9 (left,
@ top, number, width, height; sprite_sizes). Corrupts R0-R3, R12.
t_put:
        stmfd   r13!, {r4-r7, r14}
        ldr     r3, =sprite_sizes
        add     r3, r3, r0, lsl #4
        ldmia   r3, {r4, r5, r6, r7}    @ ax, ay, w, h
        sub     r1, r1, r4
        sub     r2, r2, r5
        ldr     r3, [r9]
        add     r12, r3, #1
        str     r12, [r9]
        add     r12, r3, r3, lsl #2     @ (5 words a sprite)
        add     r12, r9, r12, lsl #2
        add     r12, r12, #4
        mov     r5, r0
        stmia   r12, {r1, r2, r5, r6, r7}
        ldmfd   r13!, {r4-r7, pc}

@ R0 = a number (below 10000), R1 R2 = where: its digits (no leading zeros),
@ 4 pixels apart, as t_put. Corrupts R0-R3, R12.
t_number:
        stmfd   r13!, {r4-r8, r14}
        mov     r4, r0
        mov     r5, r1
        mov     r6, r2
        ldr     r7, =h_tens + 8         @ 1000, 100, 10, 1
        mov     r8, #0                  @ (a digit not 0 yet)
1:      ldr     r1, [r7], #4
        mov     r0, #0
2:      cmp     r4, r1
        subhs   r4, r4, r1
        addhs   r0, r0, #1
        bhs     2b
        orrs    r8, r8, r0
        bne     3f
        cmp     r1, #1                  @ (the last digit always)
        bne     4f
3:      add     r0, r0, #TALLY_DIGITS
        mov     r1, r5
        mov     r2, r6
        bl      t_put
        add     r5, r5, #4
4:      ldr     r0, =h_tens + 24
        cmp     r7, r0
        blo     1b
        ldmfd   r13!, {r4-r8, pc}
        .ltorg

h_tens: .word   100000, 10000, 1000, 100, 10, 1
h_ranks:                                @ the contacts' colours, in drawing order (hud_ref.RANKS)
        .byte   MAGENTA, RED, GREEN, YELLOW, WHITE
h_foe_ranks:                            @ each foe kind's rank: bombers magenta, pods and swarmers
        .byte   0, 0, 1, 1, 2           @ red, baiters green
        .align  2
hu:     .space  20
hf:     .space  36                      @ the ship's u, h, left
hp:     .space  16                      @ a contact's point, its products' shift
hc:     .space  16 * 64                 @ the contacts: key, x16, hgt, colour
hstr:   .space  8
