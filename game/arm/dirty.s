@ dirty.s: the character cells a frame's lines touch, as runs for the host to
@ clear (phgame.dirty, exactly: cells, then runs by row and column).
@
@ phgame.dirty marks, for each pixel t along a line's major axis (0 to N),
@ the cells of both floor and ceil of the minor coordinate M t / N (on |d
@ minor|; the two values are the same whichever way the line runs). In one
@ row of cells those pixels make one range of columns, so this marks a row
@ of cells at a time:
@
@ * Shallow lines: the pixels from the first whose ceil is in the row to the
@   last whose floor is. (A pixel between them that does not touch the row
@   shares a column with one that does: a zero remainder never comes twice
@   running, but for horizontal and diagonal lines, which have no ceils.)
@ * Steep lines: the x from the floor at the row's first pixel to the ceil
@   at its last, every value between touched. A full row advances the floor
@   by 7 M / N, divided once a line.
@
@ The map (CTX_DMAP) is a bit per cell: 32 rows of 3 words (cells 0-79).
@
@ dirty_runs: R10 = the context (CTX_LINES: the frame's lines, a count word
@ then x0 y0 x1 y1 bytes), R0 -> the output: R, then per run its screen
@ address (low, high) and cell count; or 255 alone, past MAX_RUNS. R1 -> a
@ sprite list (sprite.s: a count word, then left, top, number, width,
@ height a sprite), whose rectangles of cells are dirty too; or 0.
@ Corrupts R0-R9, R12. It calls pump (which keeps every register) once a
@ line and once a row of cells, for the caller to send a frame meanwhile.

        .equ    CTX_LINES, 184
        .equ    CTX_DMAP, 220
        .equ    MAX_RUNS, 200
        .equ    SCREEN, 0x3000

@ ---- marking

@ The cells of the row holding y = R7 op imm, columns of x from xa to xb (in
@ either order). Keeps every register but R1, R12 and R14.
        .macro  emitc op, imm, xa, xb
        stmfd   r13!, {r0}
        mov     r0, \xa
        mov     r1, \xb
        \op     r12, r7, #\imm
        cmp     r0, r1
        eorgt   r0, r0, r1
        eorgt   r1, r1, r0
        eorgt   r0, r0, r1
        mov     r0, r0, lsr #1
        mov     r1, r1, lsr #1
        mov     r12, r12, lsr #3
        bl      mark_range
        ldmfd   r13!, {r0}
        .endm

@ Shallow lines. R6 = x, R3 = the last x, R5 = x's step, R7 = the floor's
@ y, R2 = remainder, R8 = N (|dx|), R9 = M (|dy|), R4 = the row's first x,
@ R0 = the next row's first x (its first ceil there; -1: none yet).
@ edge: the floor's y & 7 where a ceil is in the next row; enter: where the
@ floor has just come into a row.
        .macro  shallow_rows yop, yback, edge, enter
        mov     r4, r6
        mvn     r0, #0
        and     r14, r7, #7
        teq     r14, #\edge
        beq     W\@
N\@:    cmp     r6, r3                  @ the floor in its row
        beq     F\@
        add     r6, r6, r5
        add     r2, r2, r9
        cmp     r2, r8
        blo     N\@
        b       C\@
W\@:    cmp     r6, r3                  @ on the edge: the first ceil in the next row
        beq     F\@
        add     r6, r6, r5
        add     r2, r2, r9
        cmp     r2, r8
        bhs     C\@
        teq     r2, #0
        beq     W\@
        mov     r0, r6
        b       N\@
C\@:    sub     r2, r2, r8              @ the floor moves
        \yop    r7, r7, #1
        and     r14, r7, #7
        teq     r14, #\enter
        bne     E\@
        sub     r14, r6, r5             @ into the next row: this row ends at the pixel before
        emitc   \yback, 1, r4, r14
        movs    r4, r0                  @ the next starts at its first ceil, or here
        movmi   r4, r6
        mvn     r0, #0
        b       N\@
E\@:    and     r14, r7, #7             @ within its row: now on the edge?
        teq     r14, #\edge
        bne     N\@
        cmp     r0, #0
        bge     N\@
        teq     r2, #0
        beq     W\@
        mov     r0, r6
        b       N\@
F\@:    emitc   add, 0, r4, r6          @ the last row, to the last pixel
        cmp     r0, #0
        blt     line_done
        emitc   \yop, 1, r0, r6         @ and the next row's ceils
        b       line_done
        .endm

@ Steep lines. R6 = the floor's x, R2 = remainder, R7 = the row's first y,
@ R3 = pixels left, R4 = pixels in this row, R8 = M (|dx|), R9 = N (|dy|),
@ R5 = x's step (+-1); on the stack, a full row's
@ 7-pixel advance: (7 M / N) * x's step, then 7 M mod N.
        .macro  steep_rows yop
B\@:    cmp     r4, r3
        movhi   r4, r3
        mov     r0, r6                  @ the floor at the row's first pixel
        cmp     r4, #8
        bne     P\@
        ldr     r14, [r13]              @ a full row: on 7 pixels at once
        add     r6, r6, r14
        ldr     r14, [r13, #4]
        add     r2, r2, r14
        cmp     r2, r9
        subhs   r2, r2, r9
        addhs   r6, r6, r5
        b       Q\@
P\@:    mov     r14, r4                 @ part of a row: a pixel at a time
R\@:    subs    r14, r14, #1
        beq     Q\@
        add     r2, r2, r8
        cmp     r2, r9
        subhs   r2, r2, r9
        addhs   r6, r6, r5
        b       R\@
Q\@:    mov     r14, r6                 @ the ceil at its last pixel
        cmp     r2, #0
        addne   r14, r14, r5
        cmp     r0, r14                 @ R0 <= R14
        eorgt   r0, r0, r14
        eorgt   r14, r14, r0
        eorgt   r0, r0, r14
        mov     r0, r0, lsr #1          @ columns R0..R14
        mov     r14, r14, lsr #1
        sub     r3, r3, r4
        \yop    r7, r7, r4              @ y on to the next row's first pixel
        .ifc    \yop, add
        sub     r12, r7, #1             @ this row's last y
        .else
        add     r12, r7, #1
        .endif
        mov     r12, r12, lsr #3
        mov     r1, r14
        bl      mark_range
        cmp     r3, #0
        beq     steep_done
        add     r2, r2, r8              @ the floor at the next row's first pixel
        cmp     r2, r9
        subhs   r2, r2, r9
        addhs   r6, r6, r5
        mov     r4, #8
        b       B\@
        .endm

@ ---- the runs

@ The transitions in byte k of R12 (word w, its first column R7 + 8 k): where
@ a cell differs from the one before, a run starts (a dirty cell) or ends.
        .macro  tbyte w, k
        mov     r14, r12, lsr #8 * \k
        ands    r14, r14, #0xFF
        beq     X\@
U\@:    ldrb    r9, [r11, r14]          @ (R11 -> lowbit, for now)
        add     r9, r9, #8 * \k
        stmfd   r13!, {r14}
        mov     r14, \w, lsr r9
        tst     r14, #1
        add     r9, r9, r7
        movne   r8, r9                  @ a dirty cell: a run starts
        bne     V\@
        stmfd   r13!, {r7}              @ a clean one: the run ends
        mov     r7, r9
        bl      close_run
        ldmfd   r13!, {r7}
V\@:    ldmfd   r13!, {r14}
        sub     r9, r14, #1
        ands    r14, r14, r9
        bne     U\@
X\@:
        .endm

        .macro  word_bits w
        cmp     r8, #0                  @ the transitions: w ^ (w << 1 | open)
        mov     r12, \w, lsl #1
        orrge   r12, r12, #1
        eors    r12, r12, \w
        beq     Y\@
        tbyte   \w, 0
        tbyte   \w, 1
        tbyte   \w, 2
        tbyte   \w, 3
Y\@:    add     r7, r7, #32
        .endm

        .text
        .global dirty_runs

dirty_runs:
        stmfd   r13!, {r0, r1, r14}
        ldr     r12, [r10, #CTX_DMAP]   @ clear the map: 384 bytes
        mov     r0, #0
        mov     r1, #0
        mov     r2, #0
        mov     r3, #0
        mov     r4, #0
        mov     r5, #0
        mov     r6, #0
        mov     r7, #0
        mov     r8, #12
        mov     r9, r12
1:      stmia   r9!, {r0-r7}
        subs    r8, r8, #1
        bne     1b
        ldr     r4, [r10, #CTX_LINES]
        ldr     r5, [r4], #4            @ the line count
lines:
        bl      pump                    @ the frame being sent, meanwhile
        subs    r5, r5, #1
        blt     extract
        stmfd   r13!, {r4, r5}
        ldrb    r6, [r4], #1            @ x0
        cmp     r6, #160                @ a colour marker (x0 255): no cells
        bhs     line_done
        ldrb    r7, [r4], #1            @ y0
        ldrb    r8, [r4], #1            @ x1
        ldrb    r9, [r4], #1            @ y1
        mov     r14, #0                 @ bit 0: x falls, bit 1: y falls
        subs    r8, r8, r6              @ |dx|
        rsbmi   r8, r8, #0
        orrmi   r14, r14, #1
        subs    r9, r9, r7              @ |dy|
        rsbmi   r9, r9, #0
        orrmi   r14, r14, #2
        cmp     r8, r9
        blo     steep
        mov     r5, #1                  @ shallow: x's step
        tst     r14, #1
        mvnne   r5, #0
        cmp     r5, #0
        addgt   r3, r6, r8              @ the last pixel's x
        sublt   r3, r6, r8
        mov     r1, #1
        mov     r2, #0
        tst     r14, #2
        bne     shallow_up
        shallow_rows add, sub, 7, 0
shallow_up:
        shallow_rows sub, add, 0, 7

steep:
        mov     r4, r14                 @ the directions
        rsb     r0, r8, r8, lsl #3      @ 7 M / N
        mov     r1, r9
        bl      udiv5
        mov     r5, #1
        tst     r4, #1
        mvnne   r5, #0
        rsbne   r0, r0, #0
        stmfd   r13!, {r0, r3}
        add     r3, r9, #1              @ pixels
        mov     r2, #0
        mov     r1, #1
        tst     r4, #2
        and     r4, r7, #7              @ the first row's pixels
        bne     steep_up
        rsb     r4, r4, #8
        steep_rows add
steep_up:
        add     r4, r4, #1
        steep_rows sub
steep_done:
        add     r13, r13, #8
line_done:
        ldmfd   r13!, {r4, r5}
        add     r4, r4, #4
        b       lines

@ Row by row: R3 -> the output's next run, R4 = runs so far, R5 = row,
@ R6 -> the map's next row, R7 = the current word's first column, R8 = the
@ open run's first column (-1: none).
extract:
        ldr     r9, [r13, #4]           @ the sprites' rectangles of cells
        cmp     r9, #0
        beq     sprites_done
        ldr     r8, [r9], #4
1:      subs    r8, r8, #1
        blt     sprites_done
        ldmia   r9!, {r2, r3, r4, r5, r6} @ left top number width height
        add     r5, r2, r5
        sub     r5, r5, #1              @ right
        add     r6, r3, r6
        sub     r6, r6, #1              @ bottom
        mov     r3, r3, lsr #3          @ their rows
        mov     r6, r6, lsr #3
2:      mov     r0, r2, lsr #1
        mov     r1, r5, lsr #1
        mov     r12, r3
        bl      mark_range
        add     r3, r3, #1
        cmp     r3, r6
        ble     2b
        b       1b
sprites_done:
        ldr     r3, [r13]
        add     r3, r3, #1
        mov     r4, #0
        mov     r5, #0
        ldr     r6, [r10, #CTX_DMAP]
        stmfd   r13!, {r11}
        ldr     r11, =lowbit
row:
        bl      pump
        ldmia   r6!, {r0, r1, r2}
        orr     r14, r0, r1
        orrs    r14, r14, r2
        beq     row_done
        mov     r7, #0
        mvn     r8, #0
        word_bits r0
        word_bits r1
        word_bits r2                    @ (bits 80 up are clean: an open run ends there)
row_done:
        add     r5, r5, #1
        cmp     r5, #32
        blo     row
        ldmfd   r13!, {r11}
        ldmfd   r13!, {r0, r1, r14}
        cmp     r4, #MAX_RUNS
        movhi   r4, #255
        strb    r4, [r0]
        mov     pc, r14

@ Set cells R0..R1 (R0 <= R1) of row R12 in the map. Corrupts R0, R1, R12, R14.
mark_range:
        stmfd   r13!, {r2-r5}
        ldr     r4, [r10, #CTX_DMAP]
        add     r12, r12, r12, lsl #1   @ 3 words a row
        add     r4, r4, r12, lsl #2
1:      mov     r3, r0, lsr #5          @ lo's word
        and     r2, r0, #31
        mvn     r5, #0
        mov     r5, r5, lsl r2          @ bits from lo
        cmp     r3, r1, lsr #5          @ hi in the same word?
        bne     2f
        and     r2, r1, #31
        rsb     r2, r2, #31
        mvn     r0, #0
        and     r5, r5, r0, lsr r2      @ ... to hi
        ldr     r0, [r4, r3, lsl #2]
        orr     r0, r0, r5
        str     r0, [r4, r3, lsl #2]
        ldmfd   r13!, {r2-r5}
        mov     pc, r14
2:      ldr     r2, [r4, r3, lsl #2]    @ to the word's end; then from the next word's first
        orr     r2, r2, r5
        str     r2, [r4, r3, lsl #2]
        add     r0, r3, #1
        mov     r0, r0, lsl #5
        b       1b

lowbit:                                 @ the lowest set bit of each byte (0: unused)
        .byte   0, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 2, 0, 1, 0
        .byte   4, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 2, 0, 1, 0
        .byte   5, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 2, 0, 1, 0
        .byte   4, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 2, 0, 1, 0
        .byte   6, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 2, 0, 1, 0
        .byte   4, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 2, 0, 1, 0
        .byte   5, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 2, 0, 1, 0
        .byte   4, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 2, 0, 1, 0
        .byte   7, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 2, 0, 1, 0
        .byte   4, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 2, 0, 1, 0
        .byte   5, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 2, 0, 1, 0
        .byte   4, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 2, 0, 1, 0
        .byte   6, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 2, 0, 1, 0
        .byte   4, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 2, 0, 1, 0
        .byte   5, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 2, 0, 1, 0
        .byte   4, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 2, 0, 1, 0
        .align  2

@ The run from column R8 to R7 - 1 in row R5: its address and length, at R3.
@ Then R8 = -1. Keeps every register but R4 (the count), R3 and R8.
close_run:
        add     r4, r4, #1
        cmp     r4, #MAX_RUNS
        bhi     9f                      @ too many: only counted
        stmfd   r13!, {r0, r1}
        mov     r1, #SCREEN
        add     r1, r1, r5, lsl #9      @ row * 640
        add     r1, r1, r5, lsl #7
        add     r1, r1, r8, lsl #3      @ col * 8
        strb    r1, [r3], #1
        mov     r1, r1, lsr #8
        strb    r1, [r3], #1
        sub     r0, r7, r8
        strb    r0, [r3], #1
        ldmfd   r13!, {r0, r1}
9:      mvn     r8, #0
        mov     pc, r14

        .ltorg
