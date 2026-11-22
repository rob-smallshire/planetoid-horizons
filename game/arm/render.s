@ render.s: the terrain renderer on the ARM1. Stage 1: back faces, camera
@ space, clipping and projection, exactly as phgame.render_ref.project_edges.
@
@ Registers throughout: R10 = the context block (phgame.armgeom.CTX), R11 =
@ the quarter-squares table's centre (qsmul.s), R13 = a full descending stack.
@ Routines may corrupt R0-R9 and R12 unless they say otherwise.
@
@ Output: for each candidate edge that survives the clip, a record of
@ SCREEN_WORDS words at SCREEN + 32 * edge: the frame's stamp, then
@ xa ya iza xb yb izb (sub-pixels and 1/z, ends in the edge's vertex order).

        .equ    CTX_FRAME, 0
        .equ    CTX_EYE, 4
        .equ    CTX_BASIS, 16
        .equ    CTX_FX, 52
        .equ    CTX_FY, 56
        .equ    CTX_ZNEAR, 60
        .equ    CTX_VERTS, 64
        .equ    CTX_FACES, 68
        .equ    CTX_EDGES, 72
        .equ    CTX_NFACES, 76
        .equ    CTX_NEDGES, 80
        .equ    CTX_CAM, 84
        .equ    CTX_PROJ, 88
        .equ    CTX_FRONT, 92
        .equ    CTX_SCREEN, 96
        .equ    CTX_A, 100
        .equ    CTX_B, 112
        .equ    CTX_MOVED, 124
        .equ    CTX_BINS, 128
        .equ    CTX_NBINS, 132
        .equ    CTX_VISBINS, 136
        .equ    CTX_ESTAMP, 140
        .equ    CTX_BINPTR, 144
        .equ    CTX_BINLEFT, 148
        .equ    CTX_VISEND, 152
        .equ    CTX_ELIST, 156
        .equ    CTX_ELEFT, 160
        .equ    BIN_BYTES, 64
        .equ    FACE_BYTES, 32
        .equ    EDGE_BYTES, 32

@ rd = ra * rb, both 16-bit signed (quarter squares); t1, t2 are scratch. rd may be ra.
        .macro  qmul rd, ra, rb, t1, t2
        add     \t1, \ra, \rb
        sub     \t2, \ra, \rb
        ldr     \t1, [r11, \t1, lsl #2]
        ldr     \t2, [r11, \t2, lsl #2]
        sub     \rd, \t1, \t2
        .endm

@ R0 = R0 / R1 truncating, R0 signed, R1 > 0, through udiv<entry>; sgn is scratch (not R0-R3)
        .macro  sdiv entry, sgn
        movs    \sgn, r0
        rsbmi   r0, r0, #0
        bl      \entry
        cmp     \sgn, #0
        rsblt   r0, r0, #0
        .endm

        .macro  camrow off
        ldr     r1, [r9, #\off]
        qmul    r12, r5, r1, r2, r3
        ldr     r1, [r9, #\off + 4]
        qmul    r0, r6, r1, r2, r3
        add     r12, r12, r0
        ldr     r1, [r9, #\off + 8]
        qmul    r0, r7, r1, r2, r3
        add     r12, r12, r0
        mov     r12, r12, asr #14
        .endm

        .text
        .global project_frame, faces_done

project_frame:
        stmfd   r13!, {r14}
@ ---- 0 and 1: bins in view; back faces of their faces (FRONT[f] = the frame's stamp)
        ldr     r0, [r10, #CTX_BINS]
        str     r0, [r10, #CTX_BINPTR]
        ldr     r0, [r10, #CTX_NBINS]
        str     r0, [r10, #CTX_BINLEFT]
        ldr     r0, [r10, #CTX_VISBINS]
        str     r0, [r10, #CTX_VISEND]
bin_loop:
        ldr     r4, [r10, #CTX_BINPTR]
        ldmia   r4, {r5, r6, r7}        @ the centre, to camera space as to_cam does
        ldr     r0, [r10, #CTX_EYE]
        sub     r5, r5, r0
        ldr     r0, [r10, #CTX_EYE + 4]
        sub     r6, r6, r0
        ldr     r0, [r10, #CTX_EYE + 8]
        sub     r7, r7, r0
        add     r9, r10, #CTX_BASIS
        camrow  0
        str     r12, [r10, #CTX_A]
        camrow  12
        str     r12, [r10, #CTX_A + 4]
        camrow  24
        mov     r7, r12
        ldr     r5, [r10, #CTX_A]
        ldr     r6, [r10, #CTX_A + 4]
        ldr     r0, [r10, #CTX_ZNEAR]   @ outside a plane if side + rl < 0
        sub     r0, r7, r0
        ldr     r8, [r4, #12]
        cmn     r0, r8
        blt     bin_out
        ldr     r1, [r10, #CTX_FX]
        qmul    r0, r5, r1, r2, r3      @ fx x
        mov     r1, r7, lsl #10
        add     r1, r1, r7, lsl #8      @ 1280 z
        ldr     r8, [r4, #16]
        add     r2, r1, r0
        cmn     r2, r8
        blt     bin_out
        sub     r2, r1, r0
        sub     r2, r2, r7
        cmn     r2, r8
        blt     bin_out
        ldr     r1, [r10, #CTX_FY]
        qmul    r0, r6, r1, r2, r3      @ fy y
        mov     r1, r7, lsl #11         @ 2048 z
        ldr     r8, [r4, #20]
        sub     r2, r1, r0
        cmn     r2, r8
        blt     bin_out
        add     r2, r1, r0
        sub     r2, r2, r7
        cmn     r2, r8
        blt     bin_out
        ldr     r0, [r10, #CTX_VISEND]  @ in view: note it, and test its faces
        str     r4, [r0], #4
        str     r0, [r10, #CTX_VISEND]
        ldr     r4, [r4, #24]           @ its face list
        ldr     r6, [r10, #CTX_BINPTR]
        ldr     r6, [r6, #28]           @ and count
        add     r12, r10, #CTX_EYE
        ldmia   r12, {r7, r8, r9}
1:      subs    r6, r6, #1
        blt     bin_out
        ldr     r5, [r4], #4            @ face index
        ldr     r12, [r10, #CTX_FACES]
        add     r12, r12, r5, lsl #5
        ldr     r0, [r12]
        qmul    r1, r0, r7, r2, r3
        ldr     r0, [r12, #4]
        qmul    r0, r0, r8, r2, r3
        add     r1, r1, r0
        ldr     r0, [r12, #8]
        qmul    r0, r0, r9, r2, r3
        add     r1, r1, r0
        ldr     r0, [r12, #12]
        cmp     r1, r0
        ble     1b
        ldr     r0, [r10, #CTX_FRONT]
        ldr     r1, [r10, #CTX_FRAME]
        str     r1, [r0, r5, lsl #2]
        b       1b
bin_out:
        ldr     r4, [r10, #CTX_BINPTR]
        add     r4, r4, #BIN_BYTES
        str     r4, [r10, #CTX_BINPTR]
        ldr     r0, [r10, #CTX_BINLEFT]
        subs    r0, r0, #1
        str     r0, [r10, #CTX_BINLEFT]
        bne     bin_loop
faces_done:
@ ---- 2. the visible bins' edges (each edge is in one bin); those with a front face
        ldr     r0, [r10, #CTX_VISBINS]
vis_loop:
        ldr     r1, [r10, #CTX_VISEND]
        cmp     r0, r1
        ldmhsfd r13!, {pc}
        ldr     r4, [r0], #4
        str     r0, [r10, #CTX_BINPTR]
        ldr     r7, [r4, #32]           @ the edge list
        ldr     r8, [r4, #36]           @ and count
        ldr     r9, [r10, #CTX_FRONT]
        ldr     r12, [r10, #CTX_EDGES]
        ldr     r5, [r10, #CTX_FRAME]
elist_loop:
        subs    r8, r8, #1
        ldrlt   r0, [r10, #CTX_BINPTR]
        blt     vis_loop
        ldr     r6, [r7], #4            @ edge index
        add     r4, r12, r6, lsl #5     @ the edge
        ldr     r0, [r4, #8]
        ldr     r0, [r9, r0, lsl #2]
        cmp     r0, r5
        beq     1f
        ldr     r0, [r4, #12]
        ldr     r0, [r9, r0, lsl #2]
        cmp     r0, r5
        bne     elist_loop
1:      stmfd   r13!, {r5, r7, r8, r9, r12}
        bl      do_edge
        ldmfd   r13!, {r5, r7, r8, r9, r12}
        b       elist_loop

@ R4 -> the edge, R6 = its index (a face of it faces the eye): clip it, project it
@ and write its screen record.
do_edge:
        stmfd   r13!, {r14}
        stmfd   r13!, {r4, r6}          @ [r13] edge pointer, [r13, #4] edge index
        ldr     r4, [r4]
        bl      to_cam
        str     r8, [r10, #CTX_MOVED]
        ldr     r4, [r13]
        ldr     r4, [r4, #4]
        bl      to_cam                  @ R8 -> b's entry
        ldr     r9, [r10, #CTX_MOVED]   @ R9 -> a's entry
        mov     r12, #0                 @ sign bit: both outside some plane
        mov     r7, #0                  @ sign bit: something outside
        .irp    o, 16, 20, 24, 28, 32
        ldr     r0, [r9, #\o]
        ldr     r1, [r8, #\o]
        and     r2, r0, r1
        orr     r12, r12, r2
        orr     r7, r7, r0
        orr     r7, r7, r1
        .endr
        cmp     r12, #0
        blt     edge_dropped
        mov     r0, #0
        cmp     r7, #0
        bge     7f                      @ inside all five: nothing moves
        ldmib   r9, {r1, r2, r3}
        add     r0, r10, #CTX_A
        stmia   r0, {r1, r2, r3}
        ldmib   r8, {r1, r2, r3}
        add     r0, r10, #CTX_B
        stmia   r0, {r1, r2, r3}
        bl      clip_camera
        cmp     r0, #0
        blt     edge_dropped
7:      str     r0, [r10, #CTX_MOVED]
        tst     r0, #1                  @ end a: clipped, or the vertex's cached projection
        beq     3f
        add     r0, r10, #CTX_A
        ldmia   r0, {r5, r6, r7}
        bl      project
        b       4f
3:      ldr     r4, [r13]
        ldr     r4, [r4]
        bl      project_vertex
4:      ldr     r0, [r13, #4]
        ldr     r1, [r10, #CTX_SCREEN]
        add     r1, r1, r0, lsl #5
        ldr     r2, [r10, #CTX_FRAME]
        stmia   r1, {r2, r5, r6, r7}
        ldr     r0, [r10, #CTX_MOVED]   @ end b
        tst     r0, #2
        beq     5f
        add     r0, r10, #CTX_B
        ldmia   r0, {r5, r6, r7}
        bl      project
        b       6f
5:      ldr     r4, [r13]
        ldr     r4, [r4, #4]
        bl      project_vertex
6:      ldr     r0, [r13, #4]
        ldr     r1, [r10, #CTX_SCREEN]
        add     r1, r1, r0, lsl #5
        add     r1, r1, #16
        stmia   r1, {r5, r6, r7}
edge_dropped:
        ldmfd   r13!, {r4, r6}
        ldmfd   r13!, {pc}

@ R4 = vertex -> R5 R6 R7 = its camera-space x y z, and R8 -> its cache entry
@ (64 bytes: stamp, x y z, the five sides of frustum planes 0-4), all for the frame.
@ Keeps R4; corrupts R0-R3, R9, R12.
to_cam:
        ldr     r8, [r10, #CTX_CAM]
        add     r8, r8, r4, lsl #6
        ldr     r0, [r8]
        ldr     r1, [r10, #CTX_FRAME]
        cmp     r0, r1
        bne     1f
        ldmib   r8, {r5, r6, r7}
        mov     pc, r14
1:      str     r1, [r8]
        ldr     r9, [r10, #CTX_VERTS]
        add     r9, r9, r4, lsl #3
        add     r9, r9, r4, lsl #2      @ 12 bytes a vertex
        ldmia   r9, {r5, r6, r7}
        ldr     r0, [r10, #CTX_EYE]
        sub     r5, r5, r0
        ldr     r0, [r10, #CTX_EYE + 4]
        sub     r6, r6, r0
        ldr     r0, [r10, #CTX_EYE + 8]
        sub     r7, r7, r0
        add     r9, r10, #CTX_BASIS
        camrow  0
        str     r12, [r8, #4]
        camrow  12
        str     r12, [r8, #8]
        camrow  24
        str     r12, [r8, #12]
        ldmib   r8, {r5, r6, r7}
        ldr     r1, [r10, #CTX_ZNEAR]   @ the sides, as side computes them
        sub     r0, r7, r1
        str     r0, [r8, #16]
        ldr     r1, [r10, #CTX_FX]
        qmul    r0, r5, r1, r2, r3      @ fx x
        mov     r1, r7, lsl #10
        add     r1, r1, r7, lsl #8      @ 1280 z
        add     r2, r1, r0
        str     r2, [r8, #20]
        sub     r2, r1, r0
        sub     r2, r2, r7
        str     r2, [r8, #24]
        ldr     r1, [r10, #CTX_FY]
        qmul    r0, r6, r1, r2, r3      @ fy y
        mov     r1, r7, lsl #11         @ 2048 z
        sub     r2, r1, r0
        str     r2, [r8, #28]
        add     r2, r1, r0
        sub     r2, r2, r7
        str     r2, [r8, #32]
        mov     pc, r14

@ R5 R6 R7 = camera x y z -> R5 R6 R7 = X16 Y16 iz. Corrupts R0-R3, R8.
project:
        stmfd   r13!, {r14}
        ldr     r0, [r10, #CTX_ZNEAR]
        cmp     r7, r0
        movlt   r7, r0
        ldr     r1, [r10, #CTX_FX]
        qmul    r0, r5, r1, r2, r3
        mov     r1, r7
        sdiv    udiv12, r8
        add     r0, r0, #1280
        cmp     r0, #0
        movlt   r0, #0
        cmp     r0, #2560
        movge   r0, #2560
        subge   r0, r0, #1
        mov     r5, r0
        ldr     r1, [r10, #CTX_FY]
        qmul    r0, r6, r1, r2, r3
        mov     r1, r7
        sdiv    udiv12, r8
        rsb     r0, r0, #2048
        cmp     r0, #0
        movlt   r0, #0
        cmp     r0, #4096
        movge   r0, #4096
        subge   r0, r0, #1
        mov     r6, r0
        mov     r0, #0x200000           @ IZ_K
        mov     r1, r7
        bl      udiv15
        mov     r7, r0
        ldmfd   r13!, {pc}

@ R4 = vertex -> R5 R6 R7 = X16 Y16 iz (cached for the frame). Keeps R4.
project_vertex:
        stmfd   r13!, {r14}
        ldr     r9, [r10, #CTX_PROJ]
        add     r9, r9, r4, lsl #4
        ldr     r0, [r9]
        ldr     r1, [r10, #CTX_FRAME]
        cmp     r0, r1
        bne     1f
        ldmib   r9, {r5, r6, r7}
        ldmfd   r13!, {pc}
1:      bl      to_cam
        bl      project
        ldr     r9, [r10, #CTX_PROJ]
        add     r9, r9, r4, lsl #4
        ldr     r1, [r10, #CTX_FRAME]
        stmia   r9, {r1, r5, r6, r7}
        ldmfd   r13!, {pc}

@ R5 R6 R7 = camera x y z, R8 = plane k (0 near, 1 left, 2 right, 3 top, 4 bottom)
@ -> R0 = the point's side of plane k (>= 0 inside). Corrupts R1-R3.
side:
        cmp     r8, #0
        bne     1f
        ldr     r1, [r10, #CTX_ZNEAR]
        sub     r0, r7, r1
        mov     pc, r14
1:      cmp     r8, #2
        bhi     2f
        ldr     r1, [r10, #CTX_FX]
        qmul    r0, r5, r1, r2, r3      @ fx x
        mov     r1, r7, lsl #10
        add     r1, r1, r7, lsl #8      @ 1280 z
        cmp     r8, #1
        addeq   r0, r1, r0              @ 1280 z + fx x
        subne   r0, r1, r0              @ 1279 z - fx x
        subne   r0, r0, r7
        mov     pc, r14
2:      ldr     r1, [r10, #CTX_FY]
        qmul    r0, r6, r1, r2, r3      @ fy y
        mov     r1, r7, lsl #11         @ 2048 z
        cmp     r8, #3
        subeq   r0, r1, r0              @ 2048 z - fy y
        addne   r0, r1, r0              @ 2047 z + fy y
        subne   r0, r0, r7
        mov     pc, r14

@ Clip the segment CTX_A-CTX_B to the five planes, in place.
@ -> R0 = -1 if nothing is left, else bit 0: a moved, bit 1: b moved.
        .macro  lerp dst, towards       @ dst += ((towards - dst) * R9) >> 15
        .irp    c, 0, 4, 8
        ldr     r5, [r10, #\dst + \c]
        ldr     r6, [r10, #\towards + \c]
        sub     r6, r6, r5
        qmul    r6, r6, r9, r2, r3
        add     r5, r5, r6, asr #15
        str     r5, [r10, #\dst + \c]
        .endr
        .endm
        .macro  copy dst, src
        add     r0, r10, #\src
        ldmia   r0, {r5, r6, r7}
        add     r0, r10, #\dst
        stmia   r0, {r5, r6, r7}
        .endm
clip_camera:
        stmfd   r13!, {r4, r14}
        mov     r4, #0
        mov     r8, #0
clip_k:
        add     r0, r10, #CTX_A
        ldmia   r0, {r5, r6, r7}
        bl      side
        mov     r9, r0                  @ sa
        add     r0, r10, #CTX_B
        ldmia   r0, {r5, r6, r7}
        bl      side
        mov     r12, r0                 @ sb
        and     r0, r9, r12
        cmp     r0, #0
        mvnlt   r0, #0                  @ both outside
        ldmltfd r13!, {r4, pc}
        orr     r0, r9, r12
        cmp     r0, #0
        bge     clip_next               @ both inside
        cmp     r9, #0
        blt     move_a
        orr     r4, r4, #2              @ b is outside: move it towards a
        cmp     r9, #0
        beq     b_to_a
        rsb     r0, r12, #0
        sub     r1, r9, r12
        bl      frac15
        mov     r9, r0
        lerp    CTX_B, CTX_A
        b       clip_next
b_to_a: copy    CTX_B, CTX_A
        b       clip_next
move_a: orr     r4, r4, #1
        cmp     r12, #0
        beq     a_to_b
        rsb     r0, r9, #0
        sub     r1, r12, r9
        bl      frac15
        mov     r9, r0
        lerp    CTX_A, CTX_B
        b       clip_next
a_to_b: copy    CTX_A, CTX_B
clip_next:
        add     r8, r8, #1
        cmp     r8, #5
        blo     clip_k
        mov     r0, r4
        ldmfd   r13!, {r4, pc}

@ R0 = num, R1 = den (0 <= num < den < 2^31) -> R0 = num / den as 0.15, at most 32767.
@ Both are halved until den fits 16 bits. Corrupts R1-R3.
frac15:
        stmfd   r13!, {r14}
1:      cmp     r1, #0x8000
        movhs   r0, r0, lsr #1
        movhs   r1, r1, lsr #1
        bhs     1b
        mov     r0, r0, lsl #15
        bl      udiv16
        cmp     r0, #0x8000
        movhs   r0, #0x7F00
        orrhs   r0, r0, #0xFF
        ldmfd   r13!, {pc}
