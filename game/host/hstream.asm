\ Host side of the raw-Tube stream experiment (6502, the Master's I/O processor).
\
\ *RUN at install: hooks WRCHV. Every other character goes on to the old
\ OSWRCH. On MAGIC (sent through the MOS's own Tube code, which reads R1
\ in its idle loop and calls OSWRCH), the handler takes R1 itself: a page
\ count P, then P*256 bytes, read by polling R1's status. It EORs them
\ together, stores the result, prints it and the time taken (OS clock,
\ centiseconds, in hex), and returns to the MOS.

MAGIC     = &FE
WRCHV     = &020E
R1STATUS  = &FEE0       \ bit 7: a byte waits from the parasite
R1DATA    = &FEE1

OSWORD    = &FFF1
ZP        = &70
result    = ZP          \ EOR of the stream's bytes
pages     = ZP + 1      \ pages received
done      = ZP + 2      \ streams completed
ptr       = ZP + 3      \ 2 bytes: text pointer

ORG &2000
.install
        LDA WRCHV+1 : CMP #HI(wrch) : BNE hook           \ already hooked? (a second *RUN)
        LDA WRCHV : CMP #LO(wrch) : BEQ hooked
.hook
        LDA WRCHV : STA oldwrch
        LDA WRCHV+1 : STA oldwrch+1
        LDA #LO(wrch) : STA WRCHV
        LDA #HI(wrch) : STA WRCHV+1
.hooked
        LDA #0 : STA done
        RTS

.wrch
        CMP #MAGIC : BEQ stream
        JMP (oldwrch)

.stream
        PHA : TXA : PHA : TYA : PHA
.wait_count
        BIT R1STATUS : BPL wait_count
        LDY R1DATA
        STY pages
        LDA #1 : LDX #LO(t0) : LDY #HI(t0) : JSR OSWORD
        LDY pages
        LDA #0 : STA result
        LDX #0
.stream_start
.loop
        BIT R1STATUS : BPL loop        \ 4 + 2 when a byte is waiting
        LDA R1DATA                      \ 4
        EOR result : STA result         \ 3 + 3
        DEX : BNE loop                  \ 2 + 3
        DEY : BNE loop
.stream_done
        INC done
        LDA #1 : LDX #LO(t1) : LDY #HI(t1) : JSR OSWORD
        SEC : LDA t1 : SBC t0 : STA t1 : LDA t1+1 : SBC t0+1 : STA t1+1
        LDX #0
.msg1   LDA text_eor,X : BEQ msg1_done : JSR out : INX : BNE msg1
.msg1_done
        LDA result : JSR hex
        LDX #0
.msg2   LDA text_t,X : BEQ msg2_done : JSR out : INX : BNE msg2
.msg2_done
        LDA t1+1 : JSR hex : LDA t1 : JSR hex
        LDA #13 : JSR out : LDA #10 : JSR out
        PLA : TAY : PLA : TAX : PLA
        RTS

.out    JMP (oldwrch)               \ the MOS's own OSWRCH
.hex    PHA : LSR A : LSR A : LSR A : LSR A : JSR nibble : PLA
.nibble AND #15 : CMP #10 : BCC digit : ADC #6
.digit  ADC #'0' : JMP out

.text_eor EQUS "HOST EOR=", 0
.text_t   EQUS " CS=&", 0
.t0     EQUD 0 : EQUB 0
.t1     EQUD 0 : EQUB 0
.end
.oldwrch SKIP 2      \ past the saved image, so a second *RUN (which reloads it) keeps it

SAVE install, end
