@ render.s: the terrain renderer on the ARM1. Stage 1: back faces, camera
@ space, clipping and projection, exactly as phgame.render_ref.project_edges.
@
@ Registers throughout: R10 = the context block (phgame.armgeom.CTX), R11 =
@ the quarter-squares table's centre (qsmul.s), R13 = a full descending stack.
@ Routines may corrupt R0-R9 and R12 unless they say otherwise.
@
@ Output: for each candidate edge that survives the clip, a record of
@ SCREEN_WORDS words at SCREEN + 64 * edge: the frame's stamp, then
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
        .equ    CTX_FLIST, 136
        .equ    CTX_ESTAMP, 140
        .equ    CTX_BINPTR, 144
        .equ    CTX_BINLEFT, 148
        .equ    CTX_FEND, 152
        .equ    CTX_ELEN, 156
        .equ    CTX_BFLAGS, 160
        .equ    CTX_WL, 2560
        .equ    CTX_WR, 2576
        .equ    CTX_WB, 2592
        .equ    CTX_PEYE, 2608
        .equ    CTX_TOP, 2628       @ the screen's top, Y16: 0, or 512 below the HUD
        .equ    CTX_CLOCK, 2620        @ +1 a frame, +2^20 after a step longer than VMAX
        .equ    CTX_VMAX2, 2624
        .equ    FACE_SH, 24             @ a face's n.eye moves under 2^24 a frame (|eye step| <= 1023)
        .equ    BIN_SH, 25              @ a bin's horizon test, under 2^25 (spread <= 16384)
        .equ    CTX_RFX, 164
        .equ    CTX_RFY, 168
        .equ    CTX_GLIST, 172
        .equ    CTX_GEND, 176
        .equ    CTX_PLOFF, 180
        .equ    CTX_LINES, 184
        .equ    CTX_LPTR, 188
        .equ    CTX_EREC, 192
        .equ    CTX_ENT, 196
        .equ    CTX_ENTLEFT, 200
        .equ    CTX_GPTR, 204
        .equ    CTX_RUNA, 208
        .equ    CTX_FOWN, 224
        .equ    CTX_MSTART, 228
        .equ    CTX_OFACE, 232
        .equ    CTX_OLO, 236
        .equ    CTX_OHI, 240
        .equ    CTX_ORDER, 244
        .equ    CTX_RBASE, 248
        .equ    CTX_RBUF, 252
        .equ    CTX_MNEG, 216
        .equ    CTX_HORIZON, 256
        .equ    CTX_OWNER, 896
        .equ    CTX_LIVE, 1536
        .equ    MAX_LINES, 1024
        .equ    TOL, 8
        .equ    BIN_BYTES, 64
        .equ    FACE_BYTES, 64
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
        .global render_frame, project_frame, faces_done, order_groups, skyline, project, isqrt
        .global clip_camera, sky_edge

project_frame:
        stmfd   r13!, {r14}
        ldr     r0, [r10, #CTX_GLIST]
        str     r0, [r10, #CTX_GEND]
@ ---- 0 and 1: bins in view; back faces of their faces (FRONT[f] = the frame's stamp)
        ldr     r0, [r10, #CTX_BINS]
        str     r0, [r10, #CTX_BINPTR]
        ldr     r0, [r10, #CTX_NBINS]
        str     r0, [r10, #CTX_BINLEFT]
        ldr     r0, [r10, #CTX_FLIST]
        str     r0, [r10, #CTX_FEND]
        .irp    j, 0, 4, 8              @ the side planes in world space: W.p - K
        ldr     r5, [r10, #CTX_BASIS + \j]
        ldr     r6, [r10, #CTX_BASIS + 12 + \j]
        ldr     r7, [r10, #CTX_BASIS + 24 + \j]
        ldr     r1, [r10, #CTX_FX]
        qmul    r8, r5, r1, r2, r3      @ fx row0
        mov     r9, r7, lsl #10
        add     r9, r9, r7, lsl #8      @ 1280 row2
        add     r0, r9, r8
        mov     r0, r0, asr #14
        str     r0, [r10, #CTX_WL + \j]
        sub     r0, r9, r7
        sub     r0, r0, r8
        mov     r0, r0, asr #14
        str     r0, [r10, #CTX_WR + \j]
        ldr     r1, [r10, #CTX_FY]
        qmul    r8, r6, r1, r2, r3      @ fy row1
        rsb     r0, r7, r7, lsl #11     @ 2047 row2
        add     r0, r0, r8
        mov     r0, r0, asr #14
        str     r0, [r10, #CTX_WB + \j]
        .endr
        add     r0, r10, #CTX_EYE
        ldmia   r0, {r7, r8, r9}
        .irp    w, CTX_WL, CTX_WR, CTX_WB
        add     r0, r10, #\w
        ldmia   r0, {r4, r5, r6}
        qmul    r12, r4, r7, r2, r3
        qmul    r1, r5, r8, r2, r3
        add     r12, r12, r1
        qmul    r1, r6, r9, r2, r3
        add     r12, r12, r1
        str     r12, [r10, #\w + 12]
        .endr
        add     r0, r10, #CTX_EYE       @ the cached tests' clock: a step longer than VMAX ends them
        ldmia   r0, {r1, r2, r3}
        add     r0, r10, #CTX_PEYE
        ldmia   r0, {r4, r5, r6}
        stmia   r0, {r1, r2, r3}
        sub     r4, r1, r4
        ldr     r4, [r11, r4, lsl #3]
        sub     r5, r2, r5
        ldr     r5, [r11, r5, lsl #3]
        add     r4, r4, r5
        sub     r6, r3, r6
        ldr     r6, [r11, r6, lsl #3]
        add     r4, r4, r6
        ldr     r5, [r10, #CTX_VMAX2]
        cmp     r4, r5
        ldr     r5, [r10, #CTX_CLOCK]
        add     r5, r5, #1
        addhi   r5, r5, #1 << 20
        str     r5, [r10, #CTX_CLOCK]
        add     r0, r10, #CTX_EYE       @ |eye| + 1, for the horizon test
        ldmia   r0, {r1, r2, r3}
        ldr     r1, [r11, r1, lsl #3]
        ldr     r2, [r11, r2, lsl #3]
        ldr     r3, [r11, r3, lsl #3]
        add     r0, r1, r2
        add     r0, r0, r3
        bl      isqrt
        add     r0, r0, #1
        str     r0, [r10, #CTX_ELEN]
bin_loop:
        ldr     r4, [r10, #CTX_BINPTR]
        ldr     r1, [r4, #52]           @ beyond the horizon until the clock reaches this
        ldr     r3, [r10, #CTX_CLOCK]
        cmp     r1, r3
        bgt     bin_out
        add     r0, r4, #32             @ beyond the horizon: axis.eye + spread |eye| <= least << 14
        ldmia   r0, {r5, r6, r7, r8, r9}
        ldr     r1, [r10, #CTX_EYE]
        qmul    r12, r5, r1, r2, r3
        ldr     r1, [r10, #CTX_EYE + 4]
        qmul    r0, r6, r1, r2, r3
        add     r12, r12, r0
        ldr     r1, [r10, #CTX_EYE + 8]
        qmul    r0, r7, r1, r2, r3
        add     r12, r12, r0
        ldr     r1, [r10, #CTX_ELEN]
        qmul    r0, r8, r1, r2, r3
        add     r12, r12, r0
        subs    r12, r12, r9
        bgt     6f
        rsb     r12, r12, #0            @ beyond it, for |h| >> BIN_SH frames more
        ldr     r3, [r10, #CTX_CLOCK]
        add     r1, r3, r12, lsr #BIN_SH
        str     r1, [r4, #52]
        b       bin_out
6:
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
        mov     r9, #0                  @ the side planes it straddles: bit 0 left, 1 right, 2 bottom
        ldr     r1, [r10, #CTX_FX]
        qmul    r0, r5, r1, r2, r3      @ fx x
        mov     r1, r7, lsl #10
        add     r1, r1, r7, lsl #8      @ 1280 z
        ldr     r8, [r4, #16]
        add     r2, r1, r0
        cmn     r2, r8
        blt     bin_out
        cmp     r2, r8
        orrlt   r9, r9, #1
        sub     r2, r1, r0
        sub     r2, r2, r7
        cmn     r2, r8
        blt     bin_out
        cmp     r2, r8
        orrlt   r9, r9, #2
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
        cmp     r2, r8
        orrlt   r9, r9, #4
        str     r9, [r10, #CTX_BFLAGS]
        ldr     r4, [r4, #24]           @ in view: test its faces
        ldr     r6, [r10, #CTX_BINPTR]
        ldr     r6, [r6, #28]           @ and count
        add     r12, r10, #CTX_EYE
        ldmia   r12, {r7, r8, r9}
        ldr     r14, [r10, #CTX_CLOCK]
1:      subs    r6, r6, #1
        blt     bin_out
        ldr     r5, [r4], #4            @ face index
        ldr     r12, [r10, #CTX_FACES]
        add     r12, r12, r5, lsl #6
        ldr     r0, [r12, #52]          @ its cached test: good while the clock (R14) is below
        cmp     r0, r14
        ble     7f
        ldr     r0, [r12, #56]          @ front?
        cmp     r0, #0
        beq     1b
        b       8f
7:      ldr     r0, [r12]               @ h = n.eye - offset << 14: front if h > 0,
        qmul    r1, r0, r7, r2, r3      @ for |h| >> FACE_SH frames more
        ldr     r0, [r12, #4]
        qmul    r0, r0, r8, r2, r3
        add     r1, r1, r0
        ldr     r0, [r12, #8]
        qmul    r0, r0, r9, r2, r3
        add     r1, r1, r0
        ldr     r0, [r12, #12]
        subs    r1, r1, r0
        movgt   r2, #1
        movle   r2, #0
        rsblt   r1, r1, #0
        add     r0, r14, r1, lsr #FACE_SH
        add     r1, r12, #52
        stmia   r1, {r0, r2}
        cmp     r2, #0
        beq     1b
8:      ldr     r0, [r10, #CTX_FRONT]
        ldr     r1, [r10, #CTX_FRAME]
        str     r1, [r0, r5, lsl #2]
        ldr     r0, [r10, #CTX_BFLAGS]  @ across a side plane: is the face outside it?
        cmp     r0, #0
        beq     3f
        bl      face_out
        ldr     r14, [r10, #CTX_CLOCK]
        cmp     r0, #0
        bne     1b
3:      ldr     r0, [r10, #CTX_FEND]    @ onto the front list, for its edges
        str     r12, [r0], #4
        str     r0, [r10, #CTX_FEND]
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
@ ---- 2. the front faces' edges, each once (ESTAMP)
        ldr     r7, [r10, #CTX_FLIST]
        ldr     r8, [r10, #CTX_FEND]
        ldr     r5, [r10, #CTX_FRAME]
        ldr     r9, [r10, #CTX_ESTAMP]
        ldr     r12, [r10, #CTX_EDGES]
flist_loop:
        cmp     r7, r8
        ldmhsfd r13!, {pc}
        ldr     r0, [r7], #4            @ a front face
        ldr     r3, [r0, #24]           @ its edge list
        ldr     r2, [r0, #28]           @ and count
fedge_loop:
        subs    r2, r2, #1
        blt     flist_loop
        ldr     r6, [r3], #4            @ an edge
        ldr     r0, [r9, r6, lsl #2]
        cmp     r0, r5
        beq     fedge_loop
        str     r5, [r9, r6, lsl #2]
        add     r4, r12, r6, lsl #5
        stmfd   r13!, {r2, r3, r5, r7, r8, r9, r12}
        bl      do_edge
        ldmfd   r13!, {r2, r3, r5, r7, r8, r9, r12}
        b       fedge_loop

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
        ldr     r0, [r9, #16]           @ the outcodes
        ldr     r1, [r8, #16]
        tst     r0, r1
        bne     edge_dropped            @ both outside one plane
        orrs    r0, r0, r1
        beq     7f                      @ inside all five: nothing moves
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
        add     r1, r1, r0, lsl #6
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
        add     r1, r1, r0, lsl #6
        add     r1, r1, #16
        stmia   r1, {r5, r6, r7}
        ldr     r4, [r13]               @ on screen: its front faces' groups onto GLIST, once
        ldr     r2, [r10, #CTX_FRAME]
        ldr     r3, [r10, #CTX_FRONT]
        ldr     r12, [r10, #CTX_FACES]
        .irp    o, 8, 12
        ldr     r0, [r4, #\o]
        ldr     r1, [r3, r0, lsl #2]
        cmp     r1, r2
        bne     1f
        add     r0, r12, r0, lsl #6
        ldr     r0, [r0, #20]
        ldr     r1, [r0]
        cmp     r1, r2
        strne   r2, [r0]
        ldrne   r1, [r10, #CTX_GEND]
        strne   r0, [r1], #4
        strne   r1, [r10, #CTX_GEND]
1:
        .endr
edge_dropped:
        ldmfd   r13!, {r4, r6}
        ldmfd   r13!, {pc}

@ R12 = (row . (R5 R6 R7)) >> 14 for the basis row at R9, which advances. Corrupts R0-R3, R14.
        .macro  xrow
        ldmia   r9!, {r1, r2, r3}
        qmul    r12, r1, r5, r12, r14
        qmul    r0, r2, r6, r0, r14
        add     r12, r12, r0
        qmul    r0, r3, r7, r0, r14
        add     r12, r12, r0
        mov     r12, r12, asr #14
        .endm

@ R4 = vertex -> R5 R6 R7 = its camera-space x y z, and R8 -> its cache entry
@ (64 bytes: stamp, x y z, then its outcode: bit k set if it is outside frustum
@ plane k, 0 near, 1 left, 2 right, 3 top, 4 bottom), all for the frame.
@ Keeps R4; corrupts R0-R3, R9, R12.
to_cam:
        ldr     r8, [r10, #CTX_CAM]
        add     r8, r8, r4, lsl #6
        ldr     r0, [r8]
        ldr     r1, [r10, #CTX_FRAME]
        cmp     r0, r1
        ldmeqib r8, {r5, r6, r7}
        moveq   pc, r14
        str     r1, [r8]
        stmfd   r13!, {r14}
        ldr     r9, [r10, #CTX_VERTS]
        add     r9, r9, r4, lsl #3
        add     r9, r9, r4, lsl #2      @ 12 bytes a vertex
        ldmia   r9, {r5, r6, r7}
        add     r9, r10, #CTX_EYE
        ldmia   r9!, {r0, r1, r2}       @ the eye, and R9 -> the basis after it
        sub     r5, r5, r0
        sub     r6, r6, r1
        sub     r7, r7, r2
        xrow
        str     r12, [r8, #4]
        xrow
        str     r12, [r8, #8]
        xrow
        mov     r7, r12
        str     r7, [r8, #12]
        ldmib   r8, {r5, r6}
        add     r9, r10, #CTX_FX        @ the sides, as side computes them
        ldmia   r9, {r0, r1, r2}        @ fx fy znear
        qmul    r3, r5, r0, r3, r14     @ fx x
        qmul    r9, r6, r1, r9, r14     @ fy y
        mov     r0, #0
        cmp     r7, r2                  @ near: z - znear
        orrlt   r0, r0, #1
        mov     r1, r7, lsl #10
        add     r1, r1, r7, lsl #8      @ 1280 z
        cmn     r1, r3                  @ left: 1280 z + fx x
        orrlt   r0, r0, #2
        sub     r1, r1, r7
        cmp     r1, r3                  @ right: 1279 z - fx x
        orrlt   r0, r0, #4
        mov     r1, r7, lsl #11         @ 2048 z
        ldr     r2, [r10, #CTX_TOP]     @ top: (2048 - top) z - fy y
        cmp     r2, #0
        subne   r1, r1, r7, lsl #9   @ (top 512: z << 9)
        cmp     r1, r9
        orrlt   r0, r0, #8
        mov     r1, r7, lsl #11
        sub     r1, r1, r7
        cmn     r1, r9                  @ bottom: 2047 z + fy y
        orrlt   r0, r0, #16
        str     r0, [r8, #16]
        ldmfd   r13!, {pc}

@ R5 R6 R7 = camera x y z -> R5 R6 R7 = X16 Y16 iz, as render_ref.project_point:
@ one division. z (at least znear) is normalised to z' = z << s in [16384, 32768);
@ rz = 2^29 / z'; x / z in 1.14 = x rz >> (15 - s); iz = rz << s >> 8.
@ Corrupts R0-R3, R8.
project:
        stmfd   r13!, {r14}
        ldr     r0, [r10, #CTX_ZNEAR]
        cmp     r7, r0
        movlt   r7, r0
        mov     r1, r7                  @ z', and s in R8
        mov     r8, #0
        cmp     r1, #1 << 10
        movlo   r1, r1, lsl #4
        addlo   r8, r8, #4
        cmp     r1, #1 << 12
        movlo   r1, r1, lsl #2
        addlo   r8, r8, #2
        cmp     r1, #1 << 13
        movlo   r1, r1, lsl #1
        addlo   r8, r8, #1
        cmp     r1, #1 << 14
        movlo   r1, r1, lsl #1
        addlo   r8, r8, #1
        mov     r0, #1 << 29
        bl      udiv16
        cmp     r0, #0x8000             @ rz, at most 32767
        movhs   r0, #0x7F00
        orrhs   r0, r0, #0xFF
        mov     r7, r0, lsl r8          @ iz
        mov     r7, r7, lsr #8
        rsb     r8, r8, #15
        qmul    r5, r5, r0, r2, r3      @ x / z, 1.14
        mov     r5, r5, asr r8
        qmul    r6, r6, r0, r2, r3      @ y / z
        mov     r6, r6, asr r8
        ldr     r1, [r10, #CTX_FX]
        qmul    r5, r5, r1, r2, r3
        mov     r5, r5, asr #14
        add     r5, r5, #1280
        cmp     r5, #0
        movlt   r5, #0
        cmp     r5, #2560
        movge   r5, #2560
        subge   r5, r5, #1
        ldr     r1, [r10, #CTX_FY]
        qmul    r6, r6, r1, r2, r3
        mov     r6, r6, asr #14
        rsb     r6, r6, #2048
        cmp     r6, #0
        movlt   r6, #0
        cmp     r6, #4096
        movge   r6, #4096
        subge   r6, r6, #1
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
        bne     3f
        ldr     r2, [r10, #CTX_TOP]     @ (2048 - top) z - fy y: top 0, or 512 under the HUD
        cmp     r2, #0
        subne   r1, r1, r7, lsl #9   @ (top 512: z << 9)
        sub     r0, r1, r0
        mov     pc, r14
3:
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

@ R12 -> a front face whose bin straddles side planes (R0 = CTX_BFLAGS: bit 0 left,
@ 1 right, 2 bottom) -> R0 = 1 if its sphere is outside one of them, else 0.
@ Keeps R4-R9 and R12.
        .macro  plane_side w            @ R14 = W.centre - K
        ldr     r1, [r10, #\w]
        qmul    r14, r1, r4, r2, r3
        ldr     r1, [r10, #\w + 4]
        qmul    r0, r1, r5, r2, r3
        add     r14, r14, r0
        ldr     r1, [r10, #\w + 8]
        qmul    r0, r1, r6, r2, r3
        add     r14, r14, r0
        ldr     r1, [r10, #\w + 12]
        sub     r14, r14, r1
        .endm
face_out:
        stmfd   r13!, {r4-r9, r14}
        mov     r9, r0
        add     r0, r12, #32
        ldmia   r0, {r4, r5, r6, r7, r8} @ centre, rl_side, rl_bottom
        tst     r9, #1
        beq     1f
        plane_side CTX_WL
        cmn     r14, r7
        blt     fo_out
1:      tst     r9, #2
        beq     2f
        plane_side CTX_WR
        cmn     r14, r7
        blt     fo_out
2:      tst     r9, #4
        beq     3f
        plane_side CTX_WB
        cmn     r14, r8
        blt     fo_out
3:      mov     r0, #0
        ldmfd   r13!, {r4-r9, pc}
fo_out: mov     r0, #1
        ldmfd   r13!, {r4-r9, pc}

@ R0 -> R0 = floor(sqrt(R0)), R0 unsigned. Corrupts R1-R3.
isqrt:
        mov     r1, #0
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

@ ======================================================================
@ Stages 3-5, as phgame.render_ref.render_frame: the groups in order, the
@ skyline with the owner test, and the visible runs as lines.
@
@ Output at CTX_LINES: the line count (a word), then x0 y0 x1 y1 (bytes,
@ pixels) per line.

render_frame:
        stmfd   r13!, {r14}
        bl      project_frame
        bl      order_groups
        bl      skyline
        ldmfd   r13!, {pc}

@ The frame's groups in order, at CTX_ORDER (a word holding the end, then the
@ group pointers). Last frame's order, less the groups gone, comes first,
@ then the frame's new groups (CTX_GLIST, from stage 1); each group's key is
@ its largest squared distance from the eye to its points, and the list is
@ sorted by (key, gid) by insertion: little to do when the view moves a little.
order_groups:
        stmfd   r13!, {r14}
        ldr     r9, [r10, #CTX_FRAME]
        ldr     r4, [r10, #CTX_ORDER]
        ldr     r5, [r4]                @ last frame's end (0: none)
        add     r6, r4, #4              @ written
        mov     r7, r6                  @ read
        cmp     r5, #0
        moveq   r5, r7
1:      cmp     r7, r5
        bhs     2f
        ldr     r0, [r7], #4
        ldr     r1, [r0]                @ still in view?
        cmp     r1, r9
        bne     1b
        str     r9, [r0, #28]           @ placed
        str     r0, [r6], #4
        b       1b
2:      ldr     r7, [r10, #CTX_GLIST]   @ then the new ones
        ldr     r5, [r10, #CTX_GEND]
3:      cmp     r7, r5
        bhs     4f
        ldr     r0, [r7], #4
        ldr     r1, [r0, #28]
        cmp     r1, r9
        strne   r0, [r6], #4
        b       3b
4:      str     r6, [r4]
        add     r4, r4, #4
        mov     r5, r6
        add     r0, r10, #CTX_EYE
        ldmia   r0, {r7, r8, r9}
1:      cmp     r4, r5
        bhs     4f
        ldr     r6, [r4], #4            @ the group
        ldr     r12, [r6, #12]          @ its points
        ldr     r3, [r6, #16]           @ and their count
        mov     r2, #0
2:      ldmia   r12!, {r0, r1, r14}     @ d^2 = q(2 dx) + q(2 dy) + q(2 dz)
        sub     r0, r0, r7
        ldr     r0, [r11, r0, lsl #3]
        sub     r1, r1, r8
        ldr     r1, [r11, r1, lsl #3]
        add     r0, r0, r1
        sub     r14, r14, r9
        ldr     r14, [r11, r14, lsl #3]
        add     r0, r0, r14
        cmp     r0, r2
        movhi   r2, r0
        subs    r3, r3, #1
        bne     2b
        str     r2, [r6, #4]
        b       1b
4:      ldr     r4, [r10, #CTX_ORDER]
        ldr     r6, [r4], #4
        add     r5, r4, #4
5:      cmp     r5, r6
        ldmhsfd r13!, {pc}
        ldr     r7, [r5]                @ x, its key and gid
        ldr     r8, [r7, #4]
        ldr     r9, [r7, #8]
        mov     r12, r5                 @ the hole
6:      cmp     r12, r4
        beq     7f
        ldr     r0, [r12, #-4]
        ldr     r1, [r0, #4]
        cmp     r1, r8
        bhi     8f
        bne     7f
        ldr     r1, [r0, #8]
        cmp     r1, r9
        bls     7f
8:      str     r0, [r12], #-4          @ greater than x: up one
        b       6b
7:      str     r7, [r12]
        add     r5, r5, #4
        b       5b

@ The samples of the edge whose screen record is at CTX_EREC, as
@ render_ref.samples makes them: \body runs once per sample with R4 R5 = its
@ X16 Y16, given the major axis's register. The DDA holds R4-R9 and R12
@ (step, remainder, limit, a falling error term, count); the body may use
@ R0-R2 and R14, and R3 (zero at the first sample). CTX_MSTART = the major
@ axis's start. The error term f = limit - 1 - (reference's error): it falls
@ by the remainder each sample, and a borrow is the minor axis's extra step.
        .macro  dda_step major, mop, minor, cop
        \mop    \major, \major, #16
        add     \minor, \minor, r6
        subs    r9, r9, r7
        addmi   r9, r9, r8
        \cop\()mi \minor, \minor, #1
        .endm

        .macro  dda_loop body, maj, major, mop, minor, cop
L\@:    \body   \maj
        subs    r12, r12, #1
        blt     E\@
        dda_step \major, \mop, \minor, \cop
        \body   \maj
        subs    r12, r12, #1
        blt     E\@
        dda_step \major, \mop, \minor, \cop
        b       L\@
E\@:    ldr     r0, [r10, #CTX_EREC]    @ then b itself, if the last sample missed it
        ldr     r1, [r0, #16]
        ldr     r2, [r0, #20]
        cmp     r4, r1
        cmpeq   r5, r2
        beq     D\@
        mov     r4, r1
        mov     r5, r2
        \body   \maj
D\@:
        .endm

        .macro  zero_r3
        mov     r3, #0
        .endm
        .macro  owner_r3
        ldr     r3, [r10, #CTX_FOWN]
        .endm
        .macro  vis_init
        mov     r3, #0
        ldr     r14, [r10, #CTX_RBUF]
        .endm

        .macro  edge_samples body, init
        ldr     r12, [r10, #CTX_EREC]
        ldr     r4, [r12, #4]
        ldr     r5, [r12, #8]
        ldr     r0, [r12, #16]
        ldr     r1, [r12, #20]
        mov     r12, #0                 @ bit 0: dx < 0, bit 1: dy < 0
        subs    r8, r0, r4
        rsbmi   r8, r8, #0
        orrmi   r12, r12, #1
        subs    r9, r1, r5
        rsbmi   r9, r9, #0
        orrmi   r12, r12, #2
        cmp     r8, r9
        blo     ST\@
        str     r4, [r10, #CTX_MSTART]
        and     r0, r12, #1             @ the major axis runs down?
        str     r0, [r10, #CTX_MNEG]
        movs    r1, r8                  @ shallow: x is the major axis
        moveq   r6, #0
        moveq   r7, #0
        beq     SH\@
        mov     r0, r9, lsl #4
        bl      udiv5
        tst     r12, #2
        rsbne   r6, r0, #0
        moveq   r6, r0
        mov     r7, r3
SH\@:   mov     r2, r12
        mov     r12, r8, lsr #4
        sub     r9, r8, #1
        \init
        add     pc, pc, r2, lsl #2
        mov     r0, r0
        b       S0\@
        b       S1\@
        b       S2\@
        b       S3\@
ST\@:   str     r5, [r10, #CTX_MSTART]
        and     r0, r12, #2
        str     r0, [r10, #CTX_MNEG]
        mov     r0, r8, lsl #4          @ steep: y is
        mov     r1, r9
        bl      udiv5
        tst     r12, #1
        rsbne   r6, r0, #0
        moveq   r6, r0
        mov     r7, r3
        mov     r8, r9
        mov     r2, r12
        mov     r12, r8, lsr #4
        sub     r9, r8, #1
        \init
        add     pc, pc, r2, lsl #2
        mov     r0, r0
        b       T0\@
        b       T1\@
        b       T2\@
        b       T3\@
S0\@:   dda_loop \body, r4, r4, add, r5, add
        b       F\@
S1\@:   dda_loop \body, r4, r4, sub, r5, add
        b       F\@
S2\@:   dda_loop \body, r4, r4, add, r5, sub
        b       F\@
S3\@:   dda_loop \body, r4, r4, sub, r5, sub
        b       F\@
T0\@:   dda_loop \body, r5, r5, add, r4, add
        b       F\@
T1\@:   dda_loop \body, r5, r5, add, r4, sub
        b       F\@
T2\@:   dda_loop \body, r5, r5, sub, r4, add
        b       F\@
T3\@:   dda_loop \body, r5, r5, sub, r4, sub
F\@:
        .endm

@ Pass 1's body: is the sample visible? Above the skyline (with TOL), or
@ within the range of the edge the column's owner cannot hide (owner_cut,
@ remade when the owner changes). Runs of visible samples become lines:
@ R3 = 0 with no run open, else bit 31 and the run's last sample so far
@ (X16 | Y16 << 16); its first is at CTX_RUNA. A sample above the skyline
@ itself goes to R14's buffer, (column, Y16), for pass 2: no other sample can
@ raise the skyline. The rare cases are out of line.
        .macro  vis_sample maj
        mov     r0, r4, lsr #4
        add     r0, r10, r0, lsl #2
        ldr     r1, [r0, #CTX_HORIZON]
        cmp     r5, r1
        bge     B\@
        stmia   r14!, {r0, r5}
        cmp     r3, #0
        beq     O\@
R\@:    orr     r3, r4, r5, lsl #16
        orr     r3, r3, #0x80000000
N\@:
        .subsection 1
O\@:    str     r4, [r10, #CTX_RUNA]    @ a run starts
        str     r5, [r10, #CTX_RUNA + 4]
        b       R\@
B\@:    add     r1, r1, #TOL            @ within the tolerance: visible
        cmp     r5, r1
        blt     V\@
        ldr     r1, [r0, #CTX_OWNER]    @ below it: can the column's owner hide it?
        cmp     r1, #0
        beq     I\@
        .ifdef  PROF_NO_OWNER
        b       I\@
        .endif
        ldr     r2, [r10, #CTX_OFACE]
        cmp     r1, r2
        beq     C\@
        str     r14, [r10, #CTX_RBUF]
        bl      owner_cut
        ldr     r14, [r10, #CTX_RBUF]
C\@:    ldr     r0, [r10, #CTX_OLO]     @ within the major-axis range it cannot hide?
        cmp     \maj, r0
        blt     I\@
        ldr     r0, [r10, #CTX_OHI]
        cmp     \maj, r0
        bgt     I\@
V\@:    cmp     r3, #0
        beq     O\@
        b       R\@
I\@:    cmp     r3, #0                  @ hidden: the run, if any, ends at the sample before
        beq     Z\@
        str     r14, [r10, #CTX_RBUF]
        bl      emit_run
        ldr     r14, [r10, #CTX_RBUF]
Z\@:    mov     r3, #0
        b       N\@
        .subsection 0
        .endm

@ sky_edge's body: visible above the finished skyline (with TOL), no owner
@ test; runs as in pass 1, but no raises.
        .macro  sky_sample maj
        mov     r0, r4, lsr #4
        add     r0, r10, r0, lsl #2
        ldr     r1, [r0, #CTX_HORIZON]
        add     r1, r1, #TOL
        cmp     r5, r1
        bge     KH\@
        cmp     r3, #0
        streq   r4, [r10, #CTX_RUNA]    @ a run starts
        streq   r5, [r10, #CTX_RUNA + 4]
        orr     r3, r4, r5, lsl #16
        orr     r3, r3, #0x80000000
        b       KN\@
KH\@:  cmp     r3, #0                  @ hidden: the run, if any, ends at the sample before
        blne    emit_run
        mov     r3, #0
KN\@:
        .endm

@ Pass 2's body: raise the skyline, its owner R3.
        .macro  raise_sample maj
        mov     r0, r4, lsr #4
        add     r0, r10, r0, lsl #2
        ldr     r1, [r0, #CTX_HORIZON]
        cmp     r5, r1
        strlt   r5, [r0, #CTX_HORIZON]
        strlt   r3, [r0, #CTX_OWNER]
        .endm

test_edge:
        stmfd   r13!, {r14}
        mov     r0, #0
        str     r0, [r10, #CTX_OFACE]
        edge_samples vis_sample, vis_init
        ldr     r0, [r10, #CTX_RBUF]    @ an odd number of raises: pad with one that
        sub     r0, r14, r0             @ raises nothing (column 0, the largest Y16),
        tst     r0, #8                  @ as pass 2 takes them in pairs
        movne   r0, r10
        mvnne   r1, #0x80000000
        stmneia r14!, {r0, r1}
        str     r14, [r10, #CTX_RBUF]
        cmp     r3, #0
        blne    emit_run
        ldmfd   r13!, {pc}

raise_edge:
        stmfd   r13!, {r14}
        edge_samples raise_sample, owner_r3
        ldmfd   r13!, {pc}

@ CTX_EREC -> a screen record (its ends): the edge's samples above the
@ finished skyline as lines (emit_run), as motherships_ref.frame_lines: a
@ mothership's edge, which no terrain is ever behind. Corrupts R0-R9, R12.
sky_edge:
        stmfd   r13!, {r14}
        edge_samples sky_sample, zero_r3
        cmp     r3, #0
        blne    emit_run
        ldmfd   r13!, {pc}

@ The run from CTX_RUNA to R3's sample (X16 | Y16 << 16, bit 31 set) as a line,
@ in pixels (dropped past MAX_LINES). Corrupts R0-R2.
emit_run:
        ldr     r2, [r10, #CTX_LPTR]
        ldr     r1, [r10, #CTX_LINES]
        add     r1, r1, #4 * MAX_LINES
        add     r1, r1, #4
        cmp     r2, r1
        movhs   pc, r14
        ldr     r0, [r10, #CTX_RUNA]
        mov     r0, r0, lsr #4
        strb    r0, [r2], #1
        ldr     r0, [r10, #CTX_RUNA + 4]
        mov     r0, r0, lsr #4
        strb    r0, [r2], #1
        mov     r0, r3, lsl #16
        mov     r0, r0, lsr #20         @ X16 >> 4
        strb    r0, [r2], #1
        mov     r0, r3, lsl #1
        mov     r0, r0, lsr #21         @ Y16 >> 4
        strb    r0, [r2], #1
        str     r2, [r10, #CTX_LPTR]
        mov     pc, r14

@ R4 R5 R6 = a screen point's X16 Y16 iz, R8 -> a plane entry -> \out = the
@ point's side of the plane, as render_ref.end_side. Corrupts R0-R5.
        .macro  end_side out
        sub     r0, r4, #1280           @ u' = (X16 - 1280) rfx >> 12
        ldr     r1, [r10, #CTX_RFX]
        qmul    r0, r0, r1, r2, r3
        mov     r4, r0, asr #12
        rsb     r0, r5, #2048           @ v' = (2048 - Y16) rfy >> 12
        ldr     r1, [r10, #CTX_RFY]
        qmul    r0, r0, r1, r2, r3
        mov     r5, r0, asr #12
        ldr     r1, [r8, #4]            @ ncx u'
        qmul    r0, r1, r4, r2, r3
        ldr     r1, [r8, #8]            @ ncy v'
        qmul    r1, r1, r5, r2, r3
        add     r0, r0, r1
        ldr     r1, [r8, #12]           @ ncz
        add     r0, r0, r1, lsl #12
        mov     r0, r0, asr #5
        ldr     r1, [r8, #16]           @ d iz
        qmul    r1, r1, r6, r2, r3
        sub     \out, r0, r1
        .endm

@ R1 -> the face that owns a column, CTX_EREC -> the edge's screen record:
@ the samples it cannot hide, as render_ref.owner_cut, but as the range
@ CTX_OLO..CTX_OHI of the major axis's coordinate (CTX_MSTART, CTX_MNEG).
@ Sets CTX_OFACE = R1. Keeps R3-R9 and R12.
owner_cut:
        stmfd   r13!, {r3-r9, r12, r14}
        str     r1, [r10, #CTX_OFACE]
        ldr     r0, [r10, #CTX_PLOFF]
        add     r8, r1, r0              @ the face's plane, made once a frame
        ldr     r0, [r8]
        ldr     r2, [r10, #CTX_FRAME]
        cmp     r0, r2
        strne   r2, [r8]
        blne    make_plane
        ldr     r12, [r10, #CTX_EREC]
        add     r0, r12, #4
        ldmia   r0, {r4, r5, r6}
        end_side r9                     @ sa
        add     r0, r12, #16
        ldmia   r0, {r4, r5, r6}
        end_side r7                     @ sb
        ldr     r0, [r12, #4]           @ M, the major axis's length
        ldr     r1, [r12, #16]
        subs    r0, r1, r0
        rsbmi   r0, r0, #0
        ldr     r1, [r12, #8]
        ldr     r2, [r12, #20]
        subs    r1, r2, r1
        rsbmi   r1, r1, #0
        cmp     r0, r1
        movlo   r0, r1
        mov     r4, r0
        orr     r0, r9, r7
        cmp     r0, #0
        bge     cut_all
        and     r0, r9, r7
        cmp     r0, #0
        blt     cut_none
        cmp     r4, #0
        beq     cut_none
        cmp     r9, #0
        blt     cut_from_b
        mov     r0, r9                  @ from a to the crossing
        sub     r1, r9, r7
        bl      frac15
        qmul    r0, r0, r4, r2, r3
        mov     r1, r0, asr #15
        mov     r0, #0
        b       cut_store
cut_from_b:
        mov     r0, r7                  @ from the crossing to b
        sub     r1, r7, r9
        bl      frac15
        qmul    r0, r0, r4, r2, r3
        sub     r0, r4, r0, asr #15
        mov     r1, #1 << 30
        b       cut_store
cut_all:
        mov     r0, #0
        mov     r1, #1 << 30
        b       cut_store
cut_none:
        mov     r0, #1
        mov     r1, #0
cut_store:                              @ as major-axis coordinates
        ldr     r2, [r10, #CTX_MSTART]
        ldr     r3, [r10, #CTX_MNEG]
        cmp     r3, #0
        addeq   r0, r2, r0
        addeq   r1, r2, r1
        subne   r3, r2, r0
        subne   r0, r2, r1
        movne   r1, r3
        str     r0, [r10, #CTX_OLO]
        str     r1, [r10, #CTX_OHI]
        ldmfd   r13!, {r3-r9, r12, pc}

@ R1 -> a face, R8 -> its plane entry: ncx ncy ncz (1.14) and d, as
@ render_ref.camera_plane. Corrupts R0-R7, R9, R12.
make_plane:
        ldmia   r1, {r5, r6, r7}
        ldr     r4, [r1, #12]           @ offset << 14
        add     r9, r10, #CTX_BASIS
        camrow  0
        str     r12, [r8, #4]
        camrow  12
        str     r12, [r8, #8]
        camrow  24
        str     r12, [r8, #12]
        ldr     r1, [r10, #CTX_EYE]
        qmul    r12, r5, r1, r2, r3
        ldr     r1, [r10, #CTX_EYE + 4]
        qmul    r0, r6, r1, r2, r3
        add     r12, r12, r0
        ldr     r1, [r10, #CTX_EYE + 8]
        qmul    r0, r7, r1, r2, r3
        add     r12, r12, r0
        mov     r4, r4, asr #14
        sub     r4, r4, r12, asr #14
        str     r4, [r8, #16]
        mov     pc, r14

@ The skyline: each group in order, pass 1 testing its new drawable edges,
@ pass 2 raising the skyline with all of them.
skyline:
        stmfd   r13!, {r14}
        mov     r0, #4096
        mov     r1, #0
        add     r2, r10, #CTX_HORIZON
        mov     r3, #160
1:      str     r1, [r2, #CTX_OWNER - CTX_HORIZON]
        str     r0, [r2], #4
        subs    r3, r3, #1
        bne     1b
        ldr     r0, [r10, #CTX_LINES]
        add     r0, r0, #4
        str     r0, [r10, #CTX_LPTR]
        ldr     r0, [r10, #CTX_ORDER]
        add     r0, r0, #4
        str     r0, [r10, #CTX_GPTR]
group_loop:
        ldr     r0, [r10, #CTX_GPTR]
        ldr     r1, [r10, #CTX_ORDER]
        ldr     r1, [r1]
        cmp     r0, r1
        bhs     sky_end
        ldr     r4, [r0], #4
        str     r0, [r10, #CTX_GPTR]
        ldr     r5, [r4, #24]           @ the group's entries left
        ldr     r4, [r4, #20]           @ and the next
        add     r6, r10, #CTX_LIVE      @ its live edges: (raises, raises' end, owner face, record)
        ldr     r9, [r10, #CTX_FRAME]
        ldr     r0, [r10, #CTX_RBASE]   @ the group's raises, from pass 1
        str     r0, [r10, #CTX_RBUF]
pass1:
        subs    r5, r5, #1
        blt     pass2_start
        ldmia   r4!, {r0, r1, r2, r3, r7} @ record|drawable, frontA, faceA, frontB, faceB
        bic     r12, r0, #1
        ldr     r8, [r12]               @ on screen
        cmp     r8, r9
        bne     pass1
        ldr     r8, [r1]                @ with a front face in the group: the owner
        cmp     r8, r9                  @ is face A if it is front, else B
        moveq   r8, r2
        beq     1f
        ldr     r8, [r3]
        cmp     r8, r9
        bne     pass1
        mov     r8, r7
1:      ldr     r1, [r12, #32]          @ not yet raised: live, for pass 2 (a second
        cmp     r1, r9                  @ raise could change nothing: the skyline is
        strne   r9, [r12, #32]          @ already at or above the edge)
        movne   r2, #0                  @ no raises listed: pass 2 walks the edge
        movne   r3, #0
        stmneia r6!, {r2, r3, r8, r12}
        ldr     r1, [r12, #28]          @ not yet tested
        cmp     r1, r9
        beq     pass1
        str     r9, [r12, #28]
        tst     r0, #1
        beq     pass1
        str     r12, [r10, #CTX_EREC]
        ldr     r0, [r6, #-4]           @ live (raised now)? then pass 2 replays its raises
        cmp     r0, r12
        bne     1f
        ldr     r0, [r10, #CTX_RBUF]
        str     r0, [r6, #-16]
1:      stmfd   r13!, {r4, r5, r6, r9, r12}
        bl      test_edge
        ldmfd   r13!, {r4, r5, r6, r9, r12}
        ldr     r0, [r6, #-4]
        cmp     r0, r12
        bne     pass1
        ldr     r0, [r10, #CTX_RBUF]
        str     r0, [r6, #-12]
        b       pass1
pass2_start:
        add     r4, r10, #CTX_LIVE
pass2:
        cmp     r4, r6
        bhs     group_loop
        ldmia   r4!, {r0, r1, r2, r3}   @ raises, their end, owner, record
        cmp     r0, #0
        beq     walk
        cmp     r0, r1
        bhs     pass2
replay: ldmia   r0!, {r3, r5, r7, r8}   @ two raises: a column's address, Y16
        ldr     r9, [r3, #CTX_HORIZON]  @ (an odd one's partner is pass 1's sentinel,
        cmp     r5, r9                  @ which raises nothing)
        strlt   r5, [r3, #CTX_HORIZON]
        strlt   r2, [r3, #CTX_OWNER]
        ldr     r9, [r7, #CTX_HORIZON]
        cmp     r8, r9
        strlt   r8, [r7, #CTX_HORIZON]
        strlt   r2, [r7, #CTX_OWNER]
        cmp     r0, r1
        blo     replay
        b       pass2
walk:   str     r2, [r10, #CTX_FOWN]
        str     r3, [r10, #CTX_EREC]
        stmfd   r13!, {r4, r6}
        bl      raise_edge
        ldmfd   r13!, {r4, r6}
        b       pass2
sky_end:
        ldr     r0, [r10, #CTX_LINES]
        ldr     r1, [r10, #CTX_LPTR]
        sub     r1, r1, r0
        sub     r1, r1, #4
        mov     r1, r1, lsr #2
        str     r1, [r0]
        ldmfd   r13!, {pc}
