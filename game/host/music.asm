\ music.asm: the Music 5000 score's host side (docs/music-5000.md). The player and the pieces
\ are in sideways RAM bank MUSIC_BANK (phgame.m5.bank, *SRLOADed before HFRAME runs); this, in
\ main memory, below the screen, starts it and ticks it from the vsync event.
\
\ music_install (from install, at HFRAME's *RUN): if the music bank is there (its mark), the
\ board cleared, its waves written and the title (piece 0) started; the vsync event hooked and
\ enabled. Without the bank (the discs with no music), nothing.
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
\ (silenced), else a piece's number, started at the next vsync.

M_ROMSEL  = &FE30
M_ROMSEL_COPY = &F4     \ the MOS's copy of ROMSEL
M_JIM_PAGE = &FCFF      \ write-only: never read
M_JIM_COPY = &EE        \ the OS's copy of it
EVNTV     = &0220
MUSIC_BANK = 6
M5_START  = &8000       \ the bank's entries (phgame.m5.bank)
M5_TICK   = &8003
M5_SILENCE = &8006
M5_PLAY   = &8009
M5_MARK   = &800C       \ its mark (phgame.m5.bank.MARK)
M5_STING  = &8010
M5_ZP     = &50         \ its zero page, 4 bytes (phgame.m5.bank.M5_ZP), borrowed
MUSIC_STOP = &FE
MUSIC_ATTACK_BIT = 4    \ (game_ref.MUSIC_ATTACK)
MUSIC_CATCH_BIT = 8     \ (game_ref.MUSIC_CATCH, MUSIC_RESCUE)
MUSIC_RESCUE_BIT = 16
CATCH     = 3           \ the stingers' pieces (phgame.hwdiscs.MUSIC_PIECES)
RESCUE    = 4

.music_install
        LDA EVNTV+1 : CMP #HI(music_event) : BNE mi1     \ already? (a second *RUN)
        LDA EVNTV : CMP #LO(music_event) : BEQ mi4
.mi1    LDA M_ROMSEL_COPY : PHA
        LDA #MUSIC_BANK : STA M_ROMSEL_COPY : STA M_ROMSEL
        LDX #3
.mi2    LDA M5_MARK,X : CMP m5_mark,X : BNE mi3
        DEX : BPL mi2
        LDA M_JIM_COPY : PHA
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
        LDA #MUSIC_BANK : STA M_ROMSEL_COPY : STA M_ROMSEL
        LDX music_request : CPX #&FF : BEQ me1
        LDA #&FF : STA music_request
        CPX #MUSIC_STOP : BNE me0
        LDA #0 : STA music_playing                       \ stopped
        JSR M5_SILENCE
        JMP me_out
.me0    JSR M5_PLAY                                      \ a piece started
        LDA #1 : STA music_playing
.me1    LDX music_sting : BMI me2                        \ a stinger: the music cut to it
        LDA #&FF : STA music_sting
        JSR M5_STING
.me2    LDA music_playing : BEQ me_out
        LDA sound_on : AND music_on : BEQ me_quiet
        LDA #0 : STA music_quiet
        LDA music_layers : LDY music_fast : LDX music_near
        JSR M5_TICK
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
        TAX                     \ (1 in-game, 2 the battle's) asked for if it changed; the attack
        AND #MUSIC_ATTACK_BIT   \ layer, and the tempo x1.5, while its bit is set
        BEQ ms0
        LDA #1
.ms0    STA music_layers
        STA music_fast
        TXA : AND #MUSIC_RESCUE_BIT : BEQ ms2            \ a stinger (the rescue's first)
        LDA #RESCUE : STA music_sting
        BNE ms3                                          \ (always)
.ms2    TXA : AND #MUSIC_CATCH_BIT : BEQ ms3
        LDA #CATCH : STA music_sting
.ms3    TXA : AND #3
        CMP music_piece : BEQ ms1
        STA music_piece
        STA music_request
.ms1    RTS

.oldevnt        EQUW 0
.m5_mark        EQUS "M5PH"
.music_request  EQUB &FF
.music_piece    EQUB 0          \ the piece last asked for (&FF: none yet)
.music_sting    EQUB &FF        \ a stinger asked for (&FF: none)
.music_near     EQUB 0          \ the nearest mothership's closeness (0-63): its throb
.music_layers   EQUB 0          \ the layers on (bit k - 1: layer k), as the game has them
.music_fast     EQUB 0          \ 1: the tempo x1.5
.music_playing  EQUB 0
.music_quiet    EQUB 0          \ silenced while the sound or the music is off
.music_ticks    EQUW 0          \ vsync events seen
