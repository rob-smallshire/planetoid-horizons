\ The play discs' loader: the title screen, and a progress bar filled as the game loads.
\
\ *RUN from !BOOT. It selects MODE 1 with every logical colour black, *LOADs the title
\ picture (phgame.title: a MODE 1 screen dump, the bar's outline drawn in it) to &3000, and
\ shows it: 0 black, 1 red, 2 yellow, 3 green. Then it runs the star commands of its table,
\ which the build appends at `table` (phgame.hwdiscs.loader): the sprites' *SRLOADs, *RUN
\ HFRAME, and the ARM program's parts' *LOADs, the last part *RUN (which starts the ARM,
\ and so never comes back). Each entry is a byte, the bar's rows to fill before the
\ command (in proportion to the bytes the commands before it load; the last: all of
\ them), then the command, ended by CR; a byte of &FF ends the table.
\
\ The bar fills in whole bytes (yellow, &F0: four pixels of logical 2), two bytes across,
\ a row at a time, up from FILL_START (defined by the build, with HFRAME_END).
\
\ It lives between HFRAME's end and the screen: nothing it runs loads there (*SRLOAD,
\ without Q, takes no buffer in main memory; with Q it takes PAGE to HIMEM).

OSCLI   = &FFF7
OSWRCH  = &FFEE
FILL    = &F0           \ four pixels of logical 2 (yellow) in a MODE 1 byte
ROW_UP  = 640 - 7       \ from a character row's top pixel row to the bottom one of the row above

\ user zero page, clear of HFRAME's frame count (&71), which the tests read from boot
tp      = &8A           \ 2 bytes: the table entry
ptr     = &8C           \ 2 bytes: the bar's next row to fill (its left byte)
filled  = &8E           \ rows filled
target  = &8F

ORG &2D00
.origin
        LDX #0                                      \ MODE 1, cursor off, all colours black
.v1     LDA vdu_mode,X : JSR OSWRCH : INX : CPX #vdu_mode_end - vdu_mode : BNE v1
        LDX #LO(load_title) : LDY #HI(load_title) : JSR OSCLI
        LDX #0                                      \ the picture shown
.v2     LDA vdu_palette,X : JSR OSWRCH : INX : CPX #vdu_palette_end - vdu_palette : BNE v2
        LDA #LO(FILL_START) : STA ptr
        LDA #HI(FILL_START) : STA ptr+1
        LDA #0 : STA filled
        LDA #LO(table) : STA tp
        LDA #HI(table) : STA tp+1
.next   LDY #0 : LDA (tp),Y : CMP #&FF : BEQ done
        JSR fill_to
        INC tp : BNE n1 : INC tp+1                  \ the command
.n1     LDX tp : LDY tp+1 : JSR OSCLI
        LDY #0                                      \ past its CR
.n2     LDA (tp),Y : INY : CMP #13 : BNE n2
        TYA : CLC : ADC tp : STA tp
        BCC next : INC tp+1 : BCS next
.done   RTS

.fill_to                                            \ fill the bar to A rows
        STA target
.f1     LDA filled : CMP target : BCS f3
        LDY #0 : LDA #FILL : STA (ptr),Y
        LDY #8 : STA (ptr),Y
        INC filled
        LDA ptr : AND #7 : BEQ f2                   \ up a row: within the character row,
        DEC ptr : JMP f1                            \ (the low 3 bits are the pixel row)
.f2     SEC : LDA ptr : SBC #LO(ROW_UP) : STA ptr   \ or to the bottom of the one above
        LDA ptr+1 : SBC #HI(ROW_UP) : STA ptr+1
        JMP f1
.f3     RTS

.vdu_mode
        EQUB 22, 1                                  \ MODE 1
        EQUB 23, 1, 0, 0, 0, 0, 0, 0, 0, 0          \ the cursor off
        EQUB 19, 0, 0, 0, 0, 0                      \ every logical colour black
        EQUB 19, 1, 0, 0, 0, 0
        EQUB 19, 2, 0, 0, 0, 0
        EQUB 19, 3, 0, 0, 0, 0
.vdu_mode_end
.vdu_palette
        EQUB 19, 1, 1, 0, 0, 0                      \ red
        EQUB 19, 2, 3, 0, 0, 0                      \ yellow
        EQUB 19, 3, 2, 0, 0, 0                      \ green
.vdu_palette_end
.load_title
        EQUS "LOAD TITLE FFFF3000", 13              \ (&FFFF: the host's memory, not the ARM's)

.table                                              \ the commands (appended by the build)
ASSERT HFRAME_END <= origin

SAVE origin, table
