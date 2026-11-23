@ unpack.s: the packed program's loader (phgame.packing).
@
@ The disc holds this stub and, after it, the program packed: shuffled (its bytes
@ grouped by their place in the word) and compressed (LZ77, after ZX0: see
@ packing.py for the format). At start, with the registers the OS gave, the
@ stub unpacks it into SCRATCH, unshuffles it into place at TARGET, puts the
@ registers back and jumps to its entry, ENTRY, as if it had been loaded there.
@
@ Defines: TARGET, ENTRY, SCRATCH. The packed stream (packed.bin) is included.

        .text
        .global start

start:
        str     r0, regs                @ the OS's registers, kept
        adr     r0, regs + 4
        stmia   r0, {r1-r14}
        adr     r0, packed              @ R0: the stream
        ldr     r2, [r0], #4            @ its length unpacked
        ldr     r1, =SCRATCH            @ R1: where it goes, R2: its end
        str     r2, length
        add     r2, r1, r2
        mov     r4, #0                  @ R3 R4: the control bits, the next one's mask
        mov     r5, #1                  @ R5: the last offset
lits:   bl      gamma                   @ literals: a count, then the bytes
1:      ldrb    r7, [r0], #1
        strb    r7, [r1], #1
        subs    r6, r6, #1
        bne     1b
        cmp     r1, r2
        bhs     done
        bl      getbit                  @ then a match: at a new offset (1), or the last (0)
        bne     new
        bl      gamma                   @ at the last offset: its length
copy:   sub     r7, r1, r5
2:      ldrb    r8, [r7], #1
        strb    r8, [r1], #1
        subs    r6, r6, #1
        bne     2b
        cmp     r1, r2
        bhs     done
        bl      getbit                  @ then literals (0), or a match at a new offset (1)
        beq     lits
new:    bl      gamma                   @ at a new offset: its high part + 1, its low byte,
        sub     r6, r6, #1              @ its length - 1
        ldrb    r7, [r0], #1
        orr     r5, r7, r6, lsl #8
        add     r5, r5, #1
        bl      gamma
        add     r6, r6, #1
        b       copy

@ -> NE if the next control bit is 1, EQ if 0. Corrupts R9 (and R3, R4).
getbit: cmp     r4, #0
        ldreqb  r3, [r0], #1
        moveq   r4, #0x80
        ands    r9, r3, r4
        mov     r4, r4, lsr #1
        mov     pc, r14

@ -> R6 = the next gamma code (interlaced: 0 and a bit, while more; 1 to end).
@ Corrupts R9, R10.
gamma:  mov     r10, r14
        mov     r6, #1
1:      bl      getbit
        movne   pc, r10
        bl      getbit
        mov     r6, r6, lsl #1
        orrne   r6, r6, #1
        b       1b

done:   ldr     r5, length              @ unshuffled into place: a word from each quarter
        mov     r5, r5, lsr #2
        ldr     r0, =SCRATCH
        add     r1, r0, r5
        add     r2, r1, r5
        add     r3, r2, r5
        ldr     r4, =TARGET
3:      ldrb    r6, [r0], #1
        ldrb    r7, [r1], #1
        orr     r6, r6, r7, lsl #8
        ldrb    r7, [r2], #1
        orr     r6, r6, r7, lsl #16
        ldrb    r7, [r3], #1
        orr     r6, r6, r7, lsl #24
        str     r6, [r4], #4
        subs    r5, r5, #1
        bne     3b
        adr     r14, regs               @ the OS's registers back; to the program
        ldmia   r14, {r0-r14}
        ldr     pc, entry

        .ltorg
entry:  .word   ENTRY
length: .word   0
regs:   .space  60
        .align  2
packed: .incbin "packed.bin"
