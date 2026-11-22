\ line2.asm: MODE 2 line drawing for the Master (OR plotting, one colour).
\
\ Adapted from Nick Jameson's MODE 4 routine linedraw4 (1994), from the
\ BeebAsm port by Simon M (github.com/simondotm/bbc-micro-3d). The scheme is
\ NJ's:
\
\ * The line runs up the screen from its lower end. A carry flag picks the
\   right-going or left-going code.
\ * Shallow lines keep the error in A, at 5 cycles a pixel (SBC #dy : BCS).
\   They write each run of pixels in a byte once, at a y step or at the
\   byte's end. X holds the run's mask.
\ * Steep lines keep the error in X and plot a pixel a row.
\ * There is code for each pixel position in a byte, with dx and dy patched
\   into immediates (self-modifying code).
\ * The end of the line is found from the count of minor-axis steps (cnt)
\   and a final half-step (ls = 2), so no per-pixel counter is needed.
\
\ What changed for MODE 2:
\
\ * 2 pixels a byte: the left pixel is bits 7,5,3,1 and the right pixel
\   bits 6,4,2,0.
\ * A character row is 640 bytes.
\ * The colour is patched into the plot masks by line_colour, so the inner
\   loops cost no more than NJ's.
\ * The screen address comes from tables.
\
\ In:   l_x0 l_y0 l_x1 l_y1, pixels, with x 0-159 and y 0-255 (0 at the top),
\       already clipped. Call line_colour (A = 0-15) first.
\ Labels are global (a00 to s23, strt0 to strt3, and the tables).
\ Out:  A, X and Y corrupted. The caller must define LINE_ZP (14 bytes)
\       and LINE_SCREEN (the screen's start, &3000 for MODE 2).

l_x0   = LINE_ZP
l_y0   = LINE_ZP + 1
l_x1   = LINE_ZP + 2
l_y1   = LINE_ZP + 3
l_dy   = LINE_ZP + 4
l_err  = LINE_ZP + 5
l_errs = LINE_ZP + 6
l_cnt  = LINE_ZP + 7
l_ls   = LINE_ZP + 8
l_scr  = LINE_ZP + 9      \ 2 bytes
l_vec  = LINE_ZP + 11     \ 2 bytes

.line_colour              \ A = logical colour 0-15: patch the plot masks
    TAX
    LDA colour_byte,X
    STA a00+3 : STA a01+3                   \ a run from a byte's first pixel: both
    AND #&AA
    STA b00+9 : STA a11+3 : STA p02+1 : STA p13+1      \ the left pixel
    LDA colour_byte,X
    AND #&55
    STA a10+3 : STA b01+9 : STA p12+1 : STA p03+1      \ the right pixel
    RTS

.line
    LDA l_y0 : SEC : SBC l_y1 : BCS dyok
    SBC #0 : EOR #&FF                       \ dy = y1 - y0; start from (x1, y1)
    LDX l_x0 : LDY l_x1 : STY l_x0 : STX l_x1
    LDY l_y1 : STY l_y0
.dyok
    STA l_dy
    LDA l_x0 : SBC l_x1 : PHP : BCS dxok    \ C=1: going left (or vertical)
    SBC #0 : EOR #&FF
.dxok
    TAX                                     \ X = dx
    LDA l_x0 : LSR A : TAY
    LDA coloff_lo,Y : STA l_scr
    LDA coloff_hi,Y : STA l_scr+1
    LDA l_y0 : LSR A : LSR A : LSR A : TAY
    LDA rowlo,Y : CLC : ADC l_scr : STA l_scr
    LDA rowhi,Y : ADC l_scr+1 : STA l_scr+1
    LDA l_x0 : AND #1 : TAY                 \ the start pixel's position in its byte
    CPX l_dy : BCS notsteep : JMP steep

.notsteep
    LDA l_dy : BEQ horizontal : STA l_cnt
    TXA : LSR A : STA l_err : STA l_errs
    LDA #2 : STA l_ls
.backh
    PLP : BCC right
    LDA strt1,Y : STA l_vec : LDA strt1+2,Y : STA l_vec+1
    LDA l_y0 : AND #7 : TAY
    STX b01+5 : STX b11+5
    LDA l_dy : STA b01+1 : STA b11+1
    SEC : JMP (l_vec)
.horizontal                                 \ dy=0: one run, err=dx, step 1
    STX l_err
    LDA #1 : STA l_ls : STA l_cnt : STA l_dy
    BNE backh
.right
    LDA strt0,Y : STA l_vec : LDA strt0+2,Y : STA l_vec+1
    LDA l_y0 : AND #7 : TAY
    STX b00+5 : STX b10+5
    LDA l_dy : STA b00+1 : STA b10+1
    SEC : JMP (l_vec)

.steep
    TXA : BEQ vertical : STX l_cnt
    LDA l_dy : LSR A : STA l_errs
    LDA #2 : STA l_ls
.backv
    PLP : BCS left
    LDA strt2,Y : STA l_vec : LDA strt2+2,Y : STA l_vec+1
    LDA l_y0 : AND #7 : TAY
    STX a02+1 : STX a12+1
    LDA l_dy : STA b02+1 : STA b12+1
    LDX l_errs : SEC : JMP (l_vec)
.vertical                                   \ dx=0: err=dy, step 1
    LDA l_dy : STA l_errs
    LDX #1 : STX l_ls : STX l_cnt
    BNE backv
.left
    LDA strt3,Y : STA l_vec : LDA strt3+2,Y : STA l_vec+1
    LDA l_y0 : AND #7 : TAY
    STX a03+1 : STX a13+1
    LDA l_dy : STA b03+1 : STA b13+1
    LDX l_errs : SEC : JMP (l_vec)

\ ---- shallow, going right: the left pixel (0), then the right pixel (1) ----
.a00 LDA l_err : LDX #&FF                   \ patched: the colour, both pixels
.b00 SBC #0 : BCS b10 : ADC #0 : STA l_err  \ patched: dy, dx
    LDA #&AA : ORA (l_scr),Y : STA (l_scr),Y \ patched: the colour, left pixel
    DEC l_cnt : BEQ e00
.f00 DEY : BPL a10
    LDA l_scr : SBC #&80 : STA l_scr : LDA l_scr+1 : SBC #2 : STA l_scr+1
    LDY #7 : JMP a10
.e00 DEC l_ls : BEQ d00 : LDA l_err : SBC l_errs
    STA l_err : INC l_cnt : BCS f00
.d00 RTS

.a10 LDA l_err : LDX #&55                   \ patched: the colour, right pixel
.b10 SBC #0 : BCS by0 : ADC #0 : STA l_err  \ patched: dy, dx
    TXA : ORA (l_scr),Y : STA (l_scr),Y
    DEC l_cnt : BEQ e10
.f10 DEY : BPL ad0
    LDA l_scr : SBC #&78 : STA l_scr : LDA l_scr+1 : SBC #2 : STA l_scr+1   \ up a row, on a byte
    LDY #7 : JMP a00
.e10 DEC l_ls : BEQ d10 : LDA l_err : SBC l_errs
    STA l_err : INC l_cnt : BCS f10
.d10 RTS
.by0 STA l_err
    TXA : ORA (l_scr),Y : STA (l_scr),Y
.ad0 LDA l_scr : ADC #7 : STA l_scr : BCS ac0  \ C=1: on a byte (+8)
    SEC : JMP a00
.ac0 INC l_scr+1 : JMP a00

\ ---- shallow, going left: the right pixel (1), then the left pixel (0) ----
.a01 LDA l_err : LDX #&FF                   \ patched: the colour, both pixels
.b01 SBC #0 : BCS b11 : ADC #0 : STA l_err
    LDA #&55 : ORA (l_scr),Y : STA (l_scr),Y \ patched: the colour, right pixel
    DEC l_cnt : BEQ e01
.f01 DEY : BPL a11
    LDA l_scr : SBC #&80 : STA l_scr : LDA l_scr+1 : SBC #2 : STA l_scr+1
    LDY #7 : JMP a11
.e01 DEC l_ls : BEQ d01 : LDA l_err : SBC l_errs
    STA l_err : INC l_cnt : BCS f01
.d01 RTS

.a11 LDA l_err : LDX #&AA                   \ patched: the colour, left pixel
.b11 SBC #0 : BCS by1 : ADC #0 : STA l_err
    TXA : ORA (l_scr),Y : STA (l_scr),Y
    DEC l_cnt : BEQ e11
.f11 DEY : BPL sb1
    LDA l_scr : SBC #&88 : STA l_scr : LDA l_scr+1 : SBC #2 : STA l_scr+1   \ up a row, back a byte
    LDY #7 : JMP a01
.e11 DEC l_ls : BEQ d11 : LDA l_err : SBC l_errs
    STA l_err : INC l_cnt : BCS f11
.d11 RTS
.by1 STA l_err
    TXA : ORA (l_scr),Y : STA (l_scr),Y
.sb1 LDA l_scr : SBC #8 : STA l_scr : BCC sc1  \ back a byte
    JMP a01
.sc1 DEC l_scr+1 : SEC : JMP a01

\ ---- steep, going right ----
.p02 LDA #&AA : ORA (l_scr),Y : STA (l_scr),Y \ patched: the colour, left pixel
    TXA
.a02 SBC #0 : BCC b02 : TAX                 \ patched: dx
    DEY : BPL p02
.s02 LDY #7
    LDA l_scr : SBC #&80 : STA l_scr : LDA l_scr+1 : SBC #2 : STA l_scr+1
    JMP p02
.e02 DEC l_ls : BEQ d02 : SBC l_errs
    INC l_cnt : BCS n02
.d02 RTS
.b02 ADC #0 : DEC l_cnt : BEQ e02           \ patched: dy
.n02 TAX : DEY : BMI s12
.p12 LDA #&55 : ORA (l_scr),Y : STA (l_scr),Y \ patched: the colour, right pixel
    TXA
.a12 SBC #0 : BCC b12 : TAX
    DEY : BPL p12
.s12 LDY #7
    LDA l_scr : SBC #&80 : STA l_scr : LDA l_scr+1 : SBC #2 : STA l_scr+1
    JMP p12
.e12 DEC l_ls : BEQ d12 : SBC l_errs
    INC l_cnt : BCS n12
.d12 RTS
.b12 ADC #0 : DEC l_cnt : BEQ e12
.n12 TAX : DEY : BMI s22
    LDA l_scr : ADC #7 : STA l_scr : BCS ac2  \ on a byte
    SEC : JMP p02
.ac2 INC l_scr+1 : JMP p02
.s22 LDY #7
    LDA l_scr : SBC #&78 : STA l_scr : LDA l_scr+1 : SBC #2 : STA l_scr+1   \ up a row, on a byte
    JMP p02

\ ---- steep, going left ----
.p03 LDA #&55 : ORA (l_scr),Y : STA (l_scr),Y \ patched: the colour, right pixel
    TXA
.a03 SBC #0 : BCC b03 : TAX
    DEY : BPL p03
.s03 LDY #7
    LDA l_scr : SBC #&80 : STA l_scr : LDA l_scr+1 : SBC #2 : STA l_scr+1
    JMP p03
.e03 DEC l_ls : BEQ d03 : SBC l_errs
    INC l_cnt : BCS n03
.d03 RTS
.b03 ADC #0 : DEC l_cnt : BEQ e03
.n03 TAX : DEY : BMI s13
.p13 LDA #&AA : ORA (l_scr),Y : STA (l_scr),Y \ patched: the colour, left pixel
    TXA
.a13 SBC #0 : BCC b13 : TAX
    DEY : BPL p13
.s13 LDY #7
    LDA l_scr : SBC #&80 : STA l_scr : LDA l_scr+1 : SBC #2 : STA l_scr+1
    JMP p13
.e13 DEC l_ls : BEQ d13 : SBC l_errs
    INC l_cnt : BCS n13
.d13 RTS
.b13 ADC #0 : DEC l_cnt : BEQ e13
.n13 TAX : DEY : BMI s23
    LDA l_scr : SBC #8 : STA l_scr : BCC ac3  \ back a byte
    JMP p03
.ac3 DEC l_scr+1 : SEC : JMP p03
.s23 LDY #7
    LDA l_scr : SBC #&88 : STA l_scr : LDA l_scr+1 : SBC #2 : STA l_scr+1   \ up a row, back a byte
    JMP p03

\ entry points by the start pixel's position (x0 AND 1): low bytes, then high
.strt0 EQUB LO(a00), LO(a10), HI(a00), HI(a10)    \ shallow, right
.strt1 EQUB LO(a11), LO(a01), HI(a11), HI(a01)    \ shallow, left
.strt2 EQUB LO(p02), LO(p12), HI(p02), HI(p12)    \ steep, right
.strt3 EQUB LO(p13), LO(p03), HI(p13), HI(p03)    \ steep, left

.colour_byte                                      \ a MODE 2 byte with both pixels in colour c
FOR c, 0, 15
    EQUB (c AND 8) * 16 + (c AND 4) * 8 + (c AND 2) * 4 + (c AND 1) * 2 + (c AND 8) * 8 + (c AND 4) * 4 + (c AND 2) * 2 + (c AND 1)
NEXT
.rowlo   FOR r, 0, 31 : EQUB LO(LINE_SCREEN + r * 640) : NEXT
.rowhi   FOR r, 0, 31 : EQUB HI(LINE_SCREEN + r * 640) : NEXT
.coloff_lo FOR c, 0, 79 : EQUB LO(c * 8) : NEXT
.coloff_hi FOR c, 0, 79 : EQUB HI(c * 8) : NEXT
