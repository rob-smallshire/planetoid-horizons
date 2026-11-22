@ ARM side of the raw-Tube stream experiment.
@
@ Writes MAGIC, a page count and PAGES*256 bytes straight to R1, polling its
@ status (bit 6: room in the FIFO). The bytes are the low bytes of a
@ xorshift32 sequence, so their EOR checks the transfer. Then it prints the
@ EOR it sent (the host prints the one it received) and Exits.

        .equ    TUBE, 0x1000000
        .equ    R1STATUS, 0x00
        .equ    R1DATA, 0x04
        .equ    MAGIC, 0xFE
        .equ    PAGES, 64

        .text
        .global start
start:
        mov     r12, #TUBE
        mov     r0, #MAGIC
        bl      put
        mov     r0, #PAGES
        bl      put
        mov     r5, #PAGES * 256
        ldr     r6, seed
        mov     r7, #0
send_start:
send_loop:
        eor     r6, r6, r6, lsl #13     @ xorshift32
        eor     r6, r6, r6, lsr #17
        eor     r6, r6, r6, lsl #5
1:      ldrb    r1, [r12, #R1STATUS]
        tst     r1, #0x40
        beq     1b
        strb    r6, [r12, #R1DATA]
        eor     r7, r7, r6
        subs    r5, r5, #1
        bne     send_loop
send_done:
        adr     r4, text_eor
1:      ldrb    r0, [r4], #1
        cmp     r0, #0
        swine   0                       @ WriteC
        bne     1b
        mov     r0, r7, lsr #4          @ the EOR's low byte, in hex
        bl      nibble
        mov     r0, r7
        bl      nibble
        mov     r0, #13
        swi     0
        mov     r0, #10
        swi     0
        swi     0x11                    @ Exit

nibble:                                 @ the low 4 bits of R0 as a hex digit
        and     r0, r0, #15
        cmp     r0, #10
        addcc   r0, r0, #'0'
        addcs   r0, r0, #'A' - 10
        swi     0
        mov     pc, r14

put:                                    @ R0 to R1, waiting for room
        ldrb    r1, [r12, #R1STATUS]
        tst     r1, #0x40
        beq     put
        strb    r0, [r12, #R1DATA]
        mov     pc, r14

seed:   .word   0x12345678
text_eor:
        .asciz  "ARM  EOR="
        .align  2
