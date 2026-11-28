\ The play discs' loader: the title screen, a progress bar filled as the game loads, and the
\ title music started as soon as its bank is in.
\
\ *RUN from !BOOT. It selects MODE 1 with every logical colour black, *LOADs the title
\ picture (phgame.title: a MODE 1 screen dump, the bar's outline drawn in it) to &3000, and
\ shows it: 0 black, 1 red, 2 yellow, 3 green. Then it runs the steps of its table, which the
\ build appends at `table` (phgame.hwdiscs.title_loader). Each step is a byte, the bar's rows
\ to fill before it (in proportion to the bytes the steps before it load; the last: all of
\ them), then a kind and its operands:
\
\   0, a star command, CR       *LOAD a chunk, *RUN HFRAME, *LOAD an ARM part; the last
\                               part's *RUN starts the ARM, and so never comes back
\   1, bank, page, pages        copy pages from BUFFER into a sideways RAM bank at page
\   2                           start the music: the title (the music bank just copied in)
\
\ and a byte of &FF ends the table. The sideways RAM banks (the music's, the sprites') come in
\ chunks, each *LOADed to BUFFER (the file's own load address) then copied into its bank:
\ *SRLOAD reads a byte at a time (about 1 KB/s against *LOAD's 8), and with Q it buffers in
\ PAGE to HIMEM, over this. Nothing here goes over the Tube: the chunks load to the host's
\ memory (&FFFF addresses); only the ARM's parts go across.
\
\ The music: the bank's m5_start (the title), and the vsync event hooked to `tick`, a tick of
\ the player each vsync (no layers, no closeness), the bank's zero page, ROMSEL and JIM's page
\ register put back as host/music.asm does. The bank's host bytes (&8016: phgame.m5.bank
\ HOST_AT) say it is playing and hold EVNTV as it was, so HFRAME's music_install, at its
\ *RUN, takes the ticking over without starting the title again.
\
\ The bar fills in whole bytes (yellow, &F0: four pixels of logical 2), two bytes across,
\ a row at a time, up from FILL_START (defined by the build, with HFRAME_END, MUSIC_BANK and
\ BUFFER, the chunks', phgame.hwdiscs.CHUNK_BUFFER).
\
\ It lives between HFRAME's end and the screen: nothing it runs loads there. BUFFER is below
\ HFRAME's end, used only before *RUN HFRAME.

OSCLI   = &FFF7
OSWRCH  = &FFEE
OSBYTE  = &FFF4
EVNTV   = &0220
ROMSEL  = &FE30
ROMSEL_COPY = &F4       \ the MOS's copy of ROMSEL
JIM_PAGE = &FCFF        \ write-only: never read
JIM_COPY = &EE          \ the OS's copy of it
M5_START = &8000        \ the music bank's entries (phgame.m5.bank)
M5_TICK = &8003
M5_HOST = &8016         \ 3 bytes: playing (the loader started it), EVNTV as it was
M5_ZP   = &50           \ its zero page, 4 bytes, borrowed (host/music.asm)
FILL    = &F0           \ four pixels of logical 2 (yellow) in a MODE 1 byte
ROW_UP  = 640 - 7       \ from a character row's top pixel row to the bottom one of the row above

\ user zero page, clear of HFRAME's frame count (&71), which the tests read from boot
src     = &80           \ 2 bytes: a copy's source
dst     = &82           \ 2 bytes: and its destination
pages   = &84
tp      = &8A           \ 2 bytes: the table entry
ptr     = &8C           \ 2 bytes: the bar's next row to fill (its left byte)
filled  = &8E           \ rows filled
target  = &8F

ORG LOADER_ORG            \ (the build's: as high as it and its table go below the screen)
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
        LDY #1 : LDA (tp),Y : BEQ command
        CMP #1 : BEQ copy
        JSR start_music                             \ 2: the music
        LDA #2 : BNE skip
.copy   JSR copy_in
        LDA #5
.skip   CLC : ADC tp : STA tp                       \ past the step
        BCC next : INC tp+1 : BCS next
.command
        LDA #2 : CLC : ADC tp : STA tp              \ the command
        BCC n1 : INC tp+1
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

.copy_in                                            \ the step's pages from BUFFER into its bank
        LDA #LO(BUFFER) : STA src : STA dst
        LDA #HI(BUFFER) : STA src+1
        LDY #3 : LDA (tp),Y : STA dst+1
        INY : LDA (tp),Y : STA pages
        LDA ROMSEL_COPY : PHA
        LDY #2 : LDA (tp),Y                         \ the bank paged in (the MOS's copy too: an
        STA ROMSEL_COPY : STA ROMSEL                \ interrupt, the music's tick, puts it back)
        LDY #0
.c1     LDA (src),Y : STA (dst),Y : INY : BNE c1
        INC src+1 : INC dst+1
        DEC pages : BNE c1
        PLA : STA ROMSEL_COPY : STA ROMSEL
        RTS

.start_music                                        \ the title, ticked from the vsync event
        LDA ROMSEL_COPY : PHA
        JSR music_in
        LDX #0 : JSR M5_START                       \ the title
        LDA EVNTV : STA oldevnt : STA M5_HOST + 1   \ (for HFRAME: the vector it chains to)
        LDA EVNTV+1 : STA oldevnt+1 : STA M5_HOST + 2
        LDA #1 : STA M5_HOST                        \ playing
        JSR music_out
        PLA : STA ROMSEL_COPY : STA ROMSEL
        SEI
        LDA #LO(tick) : STA EVNTV
        LDA #HI(tick) : STA EVNTV+1
        CLI
        LDA #14 : LDX #4 : JMP OSBYTE               \ the vsync event on

.music_in                                           \ the bank in, its zero page and JIM's page kept
        LDA JIM_COPY : STA jim_kept                 \ (ROMSEL's copy kept by the caller)
        LDX #3
.mi1    LDA M5_ZP,X : STA zp_kept,X : DEX : BPL mi1
        LDA #MUSIC_BANK : STA ROMSEL_COPY : STA ROMSEL
        RTS
.music_out                                          \ its zero page and JIM's page put back
        LDX #3
.mo1    LDA zp_kept,X : STA M5_ZP,X : DEX : BPL mo1
        LDA jim_kept : STA JIM_COPY : STA JIM_PAGE
        RTS

.tick                                               \ EVNTV, interrupts off: at a vsync, a tick
        PHP
        CMP #4 : BNE t1
        PHA : TXA : PHA : TYA : PHA
        LDA ROMSEL_COPY : PHA
        JSR music_in
        LDA #0 : TAX : TAY : JSR M5_TICK            \ (no layers, not fast, no closeness)
        JSR music_out
        PLA : STA ROMSEL_COPY : STA ROMSEL
        PLA : TAY : PLA : TAX : PLA
.t1     PLP
        JMP (oldevnt)

.oldevnt  EQUW 0
.jim_kept EQUB 0
.zp_kept  EQUD 0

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

.table                                              \ the steps (appended by the build)
ASSERT HFRAME_END <= origin

SAVE origin, table
