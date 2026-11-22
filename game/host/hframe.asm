\ Host side of the frame experiment: double-buffered MODE 2 in the Master's
\ shadow RAM, drawing line lists streamed raw from the ARM.
\
\ *RUN at install: hooks WRCHV (as hstream.asm). On MAGIC, it takes R1 and
\ runs frames until the ARM sends a line count of &FF:
\
\   per frame: n (0-254), then n lines of x0 y0 x1 y1 (MODE 2 pixels)
\
\ Each frame clears the back buffer from the page holding the highest row
\ drawn in it last time (the terrain fills only the lower part of the screen),
\ draws the lines in red, waits for vsync (OSBYTE 19) and flips. ACCCON bit 0 (D) picks the
\ displayed buffer and bit 2 (X) the one the CPU writes. At the end it
\ prints the frame count and the time (OS clock, hex centiseconds).

MAGIC     = &FE
WRCHV     = &020E
R1STATUS  = &FEE0
R1DATA    = &FEE1
ACCCON    = &FE34
OSWORD    = &FFF1
OSBYTE    = &FFF4

LINE_ZP     = &80
LINE_SCREEN = &3000
f_count   = &70         \ lines left in this frame
f_frames  = &71         \ 2 bytes: frames drawn
f_miny    = &73         \ the highest (smallest) y drawn this frame
f_back    = &74         \ the back buffer: 0 shadow, 1 main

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
        RTS

INCLUDE "line2.asm"

.wrch
        CMP #MAGIC : BEQ frames
        JMP (oldwrch)

.frames
        PHA : TXA : PHA : TYA : PHA
        LDA #0 : STA f_frames : STA f_frames+1
        LDA #1 : JSR line_colour
        LDA #1 : LDX #LO(t0) : LDY #HI(t0) : JSR OSWORD
        LDA ACCCON : AND #&FA : ORA #&04 : STA ACCCON   \ show main, draw shadow
        LDA #0 : STA f_back : STA miny_buf : STA miny_buf+1   \ the first clears are whole
.frame
        BIT R1STATUS : BPL frame
        LDA R1DATA
        CMP #&FF : BEQ finish
        STA f_count
.frame_start
        LDX f_back : LDA miny_buf,X                      \ this buffer's highest row, last time
        LSR A : LSR A : LSR A : TAX : LDA rowhi,X        \ the page its character row starts in
        JSR clear
.frame_cleared
        LDA #255 : STA f_miny
        LDA f_count : BEQ frame_drawn
.next_line
        BIT R1STATUS : BPL next_line : LDA R1DATA : STA l_x0
.w1     BIT R1STATUS : BPL w1 : LDA R1DATA : STA l_y0
        CMP f_miny : BCS w2 : STA f_miny
.w2     BIT R1STATUS : BPL w2 : LDA R1DATA : STA l_x1
.w3     BIT R1STATUS : BPL w3 : LDA R1DATA : STA l_y1
        CMP f_miny : BCS w4 : STA f_miny
.w4     JSR line
        DEC f_count : BNE next_line
.frame_drawn
        LDX f_back : LDA f_miny : STA miny_buf,X
        TXA : EOR #1 : STA f_back
        INC f_frames : BNE nc : INC f_frames+1
.nc     LDA #19 : JSR OSBYTE                             \ wait for vsync
        LDA ACCCON : EOR #&05 : STA ACCCON               \ flip: show what we drew
        JMP frame

.finish
        LDA ACCCON : AND #&FA : STA ACCCON               \ show and write main
        LDA #1 : LDX #LO(t1) : LDY #HI(t1) : JSR OSWORD
        SEC : LDA t1 : SBC t0 : STA t1 : LDA t1+1 : SBC t0+1 : STA t1+1
        LDX #0
.m1     LDA text_frames,X : BEQ m1d : JSR out : INX : BNE m1
.m1d    LDA f_frames+1 : JSR hex : LDA f_frames : JSR hex
        LDX #0
.m2     LDA text_cs,X : BEQ m2d : JSR out : INX : BNE m2
.m2d    LDA t1+1 : JSR hex : LDA t1 : JSR hex
        LDA #13 : JSR out : LDA #10 : JSR out
        PLA : TAY : PLA : TAX : PLA
        RTS

.clear                          \ A = the first page (&30-&7F): clear it to &7FFF, 5 cycles a byte
        SEC : SBC #&30 : STA cl_tmp
        ASL A : ADC cl_tmp                              \ 3 bytes an STA
        ADC #LO(cl) : STA clj+1
        LDA #HI(cl) : ADC #0 : STA clj+2
        LDA #0 : TAX
.clj    JMP cl                                          \ patched: into the list below
.cl
        FOR p, &30, &7F : STA p * 256, X : NEXT
        INX : BEQ cld : JMP (clj+1)                     \ back to the same entry
.cld    RTS
.cl_tmp EQUB 0
.miny_buf EQUB 0, 0

.out    JMP (oldwrch)
.hex    PHA : LSR A : LSR A : LSR A : LSR A : JSR nibble : PLA
.nibble AND #15 : CMP #10 : BCC digit : ADC #6
.digit  ADC #'0' : JMP out

.text_frames EQUS "FRAMES=&", 0
.text_cs     EQUS " CS=&", 0
.t0     EQUD 0 : EQUB 0
.t1     EQUD 0 : EQUB 0

.end
.oldwrch SKIP 2      \ past the saved image, so a second *RUN (which reloads it) keeps it
SAVE install, end
