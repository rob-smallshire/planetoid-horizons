@ radial.s: the terrain's radius in a direction, exactly as phgame.radial_ref.
@
@ terrain_radius: R0 -> d (three words, a unit vector in 1.14), R1 -> the
@ radial index (radial_ref.blob_words), R11 = the quarter-squares table.
@ -> R0 = the terrain's radius along d, world units. Corrupts R1-R3.
@ (radial_cell, below, finds the cell, for humans.s too.)
@
@ The cell: the face of d's largest coordinate (the first of equals), then
@ i, j = (other + largest) * N/2 / largest. The gauge: the largest m . d over
@ the cell's core candidates, then the smallest of that and, for each
@ candidate pyramid whose four walls d is inside, its largest m . d. The
@ radius: 2^27 / (gauge >> 14).

        .text
        .global terrain_radius, radial_cell

        .macro  qmul rd, ra, rb, t1, t2
        add     \t1, \ra, \rb
        sub     \t2, \ra, \rb
        ldr     \t1, [r11, \t1, lsl #2]
        ldr     \t2, [r11, \t2, lsl #2]
        sub     \rd, \t1, \t2
        .endm

@ rd = (the vector at rp) . (R4 R5 R6), 2.28; t1-t3 scratch, all distinct.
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

terrain_radius:
        stmfd   r13!, {r4-r10, r12, r14}
        mov     r12, r1                 @ the index
        ldmia   r0, {r4, r5, r6}        @ d
        bl      radial_cell             @ R7 = the cell's word, R8 -> its entries
        mov     r9, r7, lsr #3          @ core candidates
        and     r9, r9, #15
        and     r7, r7, #7              @ pyramid candidates
        mvn     r10, #0x80000000        @ (the gauge: below any)
        add     r10, r10, #1
4:      subs    r9, r9, #1
        blt     5f
        ldr     r0, [r8], #4
        add     r0, r12, r0
        dot     r1, r0, r2, r3, r14
        cmp     r1, r10
        movgt   r10, r1
        b       4b
5:      subs    r7, r7, #1              @ pyramids: inside all four walls, the smaller gauge
        blt     8f
        ldr     r0, [r8], #4
        add     r0, r12, r0
        mov     r9, #4
6:      dot     r1, r0, r2, r3, r14
        cmp     r1, #0
        ble     5b
        add     r0, r0, #12
        subs    r9, r9, #1
        bne     6b
        mov     r9, #4                  @ its gauge: the largest of its four
        mvn     r2, #0x80000000
        add     r2, r2, #1
        str     r2, [r13, #-4]!
7:      dot     r1, r0, r2, r3, r14
        ldr     r2, [r13]
        cmp     r1, r2
        strgt   r1, [r13]
        add     r0, r0, #12
        subs    r9, r9, #1
        bne     7b
        ldr     r1, [r13], #4
        cmp     r1, r10
        movlt   r10, r1
        b       5b
8:      mov     r1, r10, asr #14        @ the radius: 2^27 / (gauge >> 14)
        mov     r0, #1 << 27
        bl      udiv16
        ldmfd   r13!, {r4-r10, r12, pc}

@ radial_cell: R4 R5 R6 = a vector (any length, each coordinate to 15 bits),
@ R12 -> the radial index -> R7 = its cell's word ((first entry << 8) | (core
@ count << 3) | pyramid count), R8 -> the cell's first entry. Corrupts R0-R3,
@ R9, R10. As radial_ref.cell, which depends only on the vector's direction.
radial_cell:
        stmfd   r13!, {r14}
        movs    r7, r4                  @ |x| |y| |z|
        rsbmi   r7, r7, #0
        movs    r8, r5
        rsbmi   r8, r8, #0
        movs    r9, r6
        rsbmi   r9, r9, #0
        cmp     r7, r8                  @ the largest: R10 = |it|, R0 R1 = the others, R2 = face
        cmpge   r7, r9
        blt     1f
        mov     r10, r7                 @ x
        mov     r0, r5
        mov     r1, r6
        cmp     r4, #0
        movgt   r2, #0
        movle   r2, #1
        b       3f
1:      cmp     r8, r9
        blt     2f
        mov     r10, r8                 @ y
        mov     r0, r4
        mov     r1, r6
        cmp     r5, #0
        movgt   r2, #2
        movle   r2, #3
        b       3f
2:      mov     r10, r9                 @ z
        mov     r0, r4
        mov     r1, r5
        cmp     r6, #0
        movgt   r2, #4
        movle   r2, #5
3:      ldr     r3, [r12]               @ N
        mov     r9, r3, lsr #1          @ N / 2
        stmfd   r13!, {r1, r2, r3}
        add     r0, r0, r10             @ i = (first other + largest) * N/2 / largest
        mov     r1, r9
        qmul    r0, r0, r1, r2, r3
        mov     r1, r10
        bl      udiv12
        ldr     r3, [r13, #8]
        sub     r3, r3, #1
        cmp     r0, r3
        movgt   r0, r3
        mov     r7, r0
        ldr     r0, [r13]               @ j, from the second
        add     r0, r0, r10
        mov     r1, r9
        qmul    r0, r0, r1, r2, r3
        mov     r1, r10
        bl      udiv12
        ldmfd   r13!, {r1, r2, r3}      @ (the second, the face, N)
        sub     r1, r3, #1
        cmp     r0, r1
        movgt   r0, r1
        mov     r1, r3                  @ cell = (face N + i) N + j
        qmul    r2, r2, r1, r8, r9
        add     r2, r2, r7
        qmul    r2, r2, r1, r8, r9
        add     r2, r2, r0
        ldr     r0, [r12, #4]           @ its word
        add     r0, r12, r0
        ldr     r7, [r0, r2, lsl #2]
        ldr     r0, [r12, #8]           @ its entries
        add     r8, r12, r0
        mov     r0, r7, lsr #8
        add     r8, r8, r0, lsl #2
        ldmfd   r13!, {pc}
