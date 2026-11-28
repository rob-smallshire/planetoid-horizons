\ music.asm: the Music 5000 score's host side (docs/music-5000.md). The player and the pieces
\ are in sideways RAM bank MUSIC_BANK (phgame.m5.bank, *SRLOADed before HFRAME runs); this, in
\ main memory, below the screen, starts it and ticks it from the vsync event.
\
\ music_install (from install, at HFRAME's *RUN): if the music bank is there (its mark), the
\ board cleared, its waves written and the title (piece 0) started; the vsync event hooked and
\ enabled. On the play discs the loader started the title already (host/loader.asm), its own
\ handler ticking it: the bank's host bytes (M5_HOST) say so and hold the vector that handler
\ chained to, so the vsync event is taken over, the title playing on. Without the bank (the
\ discs with no music), nothing.
\
\ music_event (EVNTV; the MOS calls it with interrupts off): at each vsync, the bank paged in
\ (ROMSEL and its copy at &F4 saved), a tick, or a piece the game asked for (music_request)
\ started, or the music stopped; then the bank paged out and JIM's page register put back as
\ the OS's copy (&EE) had it (the player leaves its own selected). Nothing ever reads &FCFF:
\ on real hardware a read deselects the board. The player's zero page is borrowed, saved and
\ put back, too: the Tube's host code uses it while the ARM's program loads (found the hard way:
\ left changed, the ARM never started, and the title filled with linefeeds). While the sound (1)
\ or the music (2) is off, no ticks: the board silenced once.
\
\ music_request (the game's, from the foreground): &FF nothing, MUSIC_STOP the music stopped
\ (silenced), MUSIC_FADE faded out (m5_fade: silent in about 0.9 s), else a piece's number,
\ started at the next vsync. Flight's piece is in a bank of
\ its own, FLIGHT_BANK, with its own waves (phgame.hwdiscs); the title's and the battle's in
\ MUSIC_BANK. A piece in the other bank from the one playing starts with m5_start (the board's
\ waves rewritten: about 18 ms, the interrupt's); in the same, with m5_play.

M_ROMSEL  = &FE30
M_ROMSEL_COPY = &F4     \ the MOS's copy of ROMSEL
M_JIM_PAGE = &FCFF      \ write-only: never read
M_JIM_COPY = &EE        \ the OS's copy of it
EVNTV     = &0220
MUSIC_BANK = 6           \ the title's and the battle's (and the loader's)
FLIGHT_BANK = 7          \ flight's: its own waves (phgame.hwdiscs.FLIGHT_BANK)
FLIGHT = 1               \ the game's piece numbers: 0 the title, 1 flight, 2 the battle
M5_START  = &8000       \ the bank's entries (phgame.m5.bank)
M5_TICK   = &8003
M5_SILENCE = &8006
M5_PLAY   = &8009
M5_MARK   = &800C       \ its mark (phgame.m5.bank.MARK)
M5_WHINE  = &8013       \ the whine's carrier, 3 bytes (phgame.m5.bank)
M5_HOST   = &8016       \ playing (the loader started it), EVNTV as it was (host/loader.asm)
M5_FADE   = &8019       \ the music faded out, until a piece is started
M5_ZP     = &50         \ its zero page, 4 bytes (phgame.m5.bank.M5_ZP), borrowed
MUSIC_STOP = &FE
MUSIC_FADE = &FD        \ the music faded out (about 0.9 s to silence), ticking on

.music_install
        LDA EVNTV+1 : CMP #HI(music_event) : BNE mi1     \ already? (a second *RUN)
        LDA EVNTV : CMP #LO(music_event) : BNE mi1
        RTS
.mi1    LDA M_ROMSEL_COPY : PHA
        LDA #FLIGHT_BANK : STA M_ROMSEL_COPY : STA M_ROMSEL
        LDX #3                                           \ flight's bank there? (its mark)
.mi6    LDA M5_MARK,X : CMP m5_mark,X : BNE mi7
        DEX : BPL mi6
        LDA #FLIGHT_BANK : STA flight_bank : LDA #0 : STA flight_piece
.mi7    LDA #MUSIC_BANK : STA M_ROMSEL_COPY : STA M_ROMSEL
        STA music_bank
        LDX #3
.mi2    LDA M5_MARK,X : CMP m5_mark,X : BNE mi3
        DEX : BPL mi2
        LDA M5_HOST : BEQ mi5                            \ already playing? (the loader's)
        LDA M5_HOST + 1 : STA oldevnt                    \ the ticks taken over: its vector's
        LDA M5_HOST + 2 : STA oldevnt + 1                \ chained to, the title playing on
        LDA #1 : STA music_playing
        PLA : STA M_ROMSEL_COPY : STA M_ROMSEL
        SEI
        LDA #LO(music_event) : STA EVNTV
        LDA #HI(music_event) : STA EVNTV+1
        CLI
        RTS                                              \ (the vsync event on already)
.mi5    LDA M_JIM_COPY : PHA
        JSR m5_zp_save
        LDX #0 : JSR M5_START                            \ the title
        JSR m5_zp_restore
        PLA : STA M_JIM_COPY : STA M_JIM_PAGE            \ (JIM's page as it was)
        LDA #1 : STA music_playing
        PLA : STA M_ROMSEL_COPY : STA M_ROMSEL
        LDA EVNTV : STA oldevnt
        LDA EVNTV+1 : STA oldevnt+1
        SEI
        LDA #LO(music_event) : STA EVNTV
        LDA #HI(music_event) : STA EVNTV+1
        CLI
        LDA #14 : LDX #4 : JSR OSBYTE                    \ the vsync event on
        RTS
.mi3    PLA : STA M_ROMSEL_COPY : STA M_ROMSEL           \ no music bank
.mi4    RTS

.music_event
        PHP
        CMP #4 : BEQ me_vsync
        JMP me_chain
.me_vsync
        INC music_ticks : BNE me_t : INC music_ticks+1  \ (every vsync: the tests count them)
.me_t   PHA : TXA : PHA : TYA : PHA
        LDA M_ROMSEL_COPY : PHA
        LDA M_JIM_COPY : PHA
        JSR m5_zp_save
        LDA music_bank : STA M_ROMSEL_COPY : STA M_ROMSEL
        LDX music_request : CPX #&FF : BEQ me1
        LDA #&FF : STA music_request
        CPX #MUSIC_STOP : BNE mf0
        LDA #0 : STA music_playing                       \ stopped
        JSR M5_SILENCE
        JMP me_out
.mf0    CPX #MUSIC_FADE : BNE me0
        JSR M5_FADE                                      \ fading out (the ticks go on)
        JMP me1
.me0    LDA #MUSIC_BANK : CPX #FLIGHT : BNE me2          \ a piece started: in its bank (flight's
        LDA flight_bank : LDX flight_piece               \ its own, its number there 0)
.me2    CMP music_bank : BEQ me3
        STA music_bank : STA M_ROMSEL_COPY : STA M_ROMSEL
        JSR M5_START                                     \ another bank: the board its waves
        JMP me4
.me3    JSR M5_PLAY
.me4    LDA #1 : STA music_playing
.me1    LDA music_playing : BEQ me_out
        LDA sound_on : AND music_on : BEQ me_quiet
        LDA #0 : STA music_quiet
        LDA music_whine : STA M5_WHINE                  \ the whine's carrier: closeness, height,
        LDA music_whine + 1 : STA M5_WHINE + 1          \ side
        LDA music_whine + 2 : STA M5_WHINE + 2
        LDA #0 : TAY : LDX music_near                   \ (no layers, not fast: the throb's
        JSR M5_TICK                                     \ closeness)
        JMP me_out
.me_quiet
        LDA music_quiet : BNE me_out                     \ (silenced already)
        INC music_quiet
        JSR M5_SILENCE
.me_out JSR m5_zp_restore
        PLA : STA M_JIM_COPY : STA M_JIM_PAGE
        PLA : STA M_ROMSEL_COPY : STA M_ROMSEL
        PLA : TAY : PLA : TAX : PLA
.me_chain
        PLP
        JMP (oldevnt)

.m5_zp_save                     \ the player's zero page (M5_ZP, 4 bytes) put by: something else
        LDX #3                  \ of the host's uses it (the Tube's host code, loading the ARM's
.zs1    LDA M5_ZP,X : STA m5_zp_kept,X   \ program), so the player borrows it, at install and
        DEX : BPL zs1                    \ at each tick (interrupts off: one at a time)
        RTS
.m5_zp_restore
        LDX #3
.zr1    LDA m5_zp_kept,X : STA M5_ZP,X
        DEX : BPL zr1
        RTS
.m5_zp_kept     EQUD 0

.music_state                    \ A = the game's music byte (a MUSIC line, each frame): the piece
        AND #3                  \ (1 flight's, none; 2 the battle's) asked for if it changed; 3
        CMP music_piece : BEQ ms1                        \ hushed: faded out (the planet lost,
        STA music_piece                                  \ issue #18)
        CMP #3 : BNE ms0
        LDA #MUSIC_FADE
.ms0    STA music_request
.ms1    RTS

.oldevnt        EQUW 0
.m5_mark        EQUS "M5PH"
.music_request  EQUB &FF
.music_piece    EQUB 0          \ the piece last asked for (&FF: none yet)
.music_near     EQUB 0          \ the nearest mothership's closeness (0-63): its throb
.music_whine    EQUB 0, 0, 0    \ the nearest carrier's closeness, height, side: its whine
.music_playing  EQUB 0
.music_bank     EQUB MUSIC_BANK \ the bank playing
.flight_bank    EQUB MUSIC_BANK \ flight's bank, and its number there: bank 7's 0 if it is
.flight_piece   EQUB FLIGHT     \ there (install), else the music bank's (no music)
.music_quiet    EQUB 0          \ silenced while the sound or the music is off
.music_ticks    EQUW 0          \ vsync events seen
