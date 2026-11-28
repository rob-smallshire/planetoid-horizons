\ session.asm: the game's session on the host, with Acornsoft Planetoid's MODE 7 screens
\ between games (its hiscore, print_highs, input_name and wait_spaceb: planet2.asm in the
\ disassembly). Included by hframe.asm.
\
\ The play discs' ARM program, unpacked and ready, sends MAGIC_GAME (not MAGIC) through
\ OSWRCH, and the host stays here for good (Break to stop):
\
\   1. the attract screens: the keys, the Hall of Fame and the enemies (MODE 2: their names
\      and scores, issue #13), in turn every ATTRACT_VSYNCS
\      (16 s), until SPACE is pressed (down, having been up: a SPACE held from the game
\      before does not count until it is let go);
\   2. MODE 2, the keys typed meanwhile flushed, and GO to the ARM through R2; SPACE is
\      not sent as thrust until it has been let go (hframe's space_lock);
\   3. the game's frames, until the ARM's line count of &FF: game over (the ARM has left
\      GAME OVER up for 2 s), or Escape (at once, the score 0: Planetoid's quit; hframe's
\      send_keys sends QUIT); then its score, three bytes, low first, binary (at most
\      999999);
\   4. MODE 7: if the score beats an entry of the Hall of Fame (strictly, as Planetoid's),
\      it goes in above it, the rest down one, the last lost; "Congratulations", and the
\      name typed into its place (OSWORD 0: at most NAME_MAX characters, &20-&7E);
\   5. back to 1, the Hall of Fame first ("Today's Greatest", "Press the SPACE BAR to play
\      again").
\
\ The ARM, meanwhile, has made itself afresh (live.s) and waits for GO. The Hall of Fame,
\ HOF_ENTRIES of HOF_BYTES as Planetoid's (a BCD score, low byte first; the name, CR
\ ended; padding), is kept here, in memory only: it lasts until Break.

GO        = &FF                 \ to the ARM through R2: play
ATTRACT_VSYNCS = 800            \ 16 s a screen, at 50 vsyncs a second
ENEMIES_BANK = 5                \ the enemies' screen's unpacker and picture (phgame.enemies)
ENEMIES_AT = &B400
FADE_VSYNCS = 50                \ the title's music faded out over 1 s as a game starts
HOF_ENTRIES = 8
HOF_BYTES = 24
NAME_MAX  = 20
HOF_TOP   = 6                   \ the table's first text row (two rows an entry)
NAME_COL  = 18
p_ptr     = &6C                 \ 2 bytes: the string being printed

.session
        LDA #229 : LDX #1 : LDY #0 : JSR OSBYTE         \ Escape: an ordinary key
        LDA #1 : STA quit_on                            \ Escape in a game: quit (hframe's send_keys)
        LDA #0 : STA played : STA space_up              \ (A = 0: the keys screen first)
.ss1    JSR attract                                     \ A: the screen to show first
        JSR start_game
        JSR frames_init
        JSR frame                                       \ until the ARM's &FF: game over
        JSR read_score
        JSR game_over
        LDA #1 : STA played
        JMP ss1                                         \ (A = 1: the Hall of Fame first)

.attract                        \ A = the first screen (0 the keys, 1 the Hall of Fame); the two
        STA a_screen            \ in turn every ATTRACT_VSYNCS, until SPACE is pressed; the
        LDA music_piece : BEQ at0                       \ title's music again, if it isn't playing
        LDA #0 : STA music_request : STA music_piece
        STA music_near : STA music_whine
.at0
.at1    LDA a_screen : BNE at2
        LDX #LO(s_keys) : LDY #HI(s_keys) : JSR print
        JMP at3
.at2    CMP #2 : BNE at6
        JSR show_enemies                                \ the enemies' screen (issue #13)
        JMP at3
.at6    LDA #&FF : STA h_new                            \ (no name being entered)
        LDX #LO(s_greatest) : LDY #HI(s_greatest) : JSR hof_screen
        LDX #LO(s_again) : LDY #HI(s_again)
        LDA played : BNE at5
        LDX #LO(s_play) : LDY #HI(s_play)
.at5    JSR print
.at3    JSR wait_space : BCS at4
        LDX a_screen : INX : CPX #3 : BCC at7           \ the keys, the Hall of Fame, the enemies,
        LDX #0                                          \ in turn
.at7    STX a_screen
        JMP at1
.at4    RTS

.wait_space                     \ C set: SPACE pressed (down, having been up); clear: ATTRACT_VSYNCS
        LDA #LO(ATTRACT_VSYNCS) : STA w_n               \ passed without
        LDA #HI(ATTRACT_VSYNCS) : STA w_n+1
.ws1    LDA #19 : JSR OSBYTE                            \ a vsync
        JSR sound_keys                                  \ (1 and 2: sound, music)
        JSR space_down : BCC ws2
        LDA space_up : BEQ ws3
        LDA #0 : STA space_up                           \ a press
        SEC : RTS
.ws2    LDA #1 : STA space_up
.ws3    LDA w_n : BNE ws4 : DEC w_n+1
.ws4    DEC w_n
        LDA w_n : ORA w_n+1 : BNE ws1
        CLC : RTS

.show_enemies                   \ MODE 2, the enemies' picture unpacked onto it from its bank
        LDX #LO(s_mode2) : LDY #HI(s_mode2) : JSR print \ (phgame.enemies: the unpacker beside it)
        LDA ACCCON : AND #&FA : STA ACCCON              \ (main memory shown and written)
        LDA M_ROMSEL_COPY : PHA                         \ (the MOS's copy too: the music's tick
        LDA #ENEMIES_BANK : STA M_ROMSEL_COPY : STA M_ROMSEL   \ puts it back)
        JSR ENEMIES_AT
        PLA : STA M_ROMSEL_COPY : STA M_ROMSEL
        RTS

.space_down                     \ C set if SPACE is down
        LDA #129 : LDX #INKEY_SPACE : LDY #&FF : JSR OSBYTE
        CPX #&FF : RTS

.start_game                     \ the title's music faded out (FADE_VSYNCS, issue #2); MODE 2; the
        LDA music_playing : BEQ sg0                     \ keys typed meanwhile forgotten; GO to the
        LDA #MUSIC_FADE : STA music_request             \ ARM; the title's music stopped (the game's
        LDA #FADE_VSYNCS : STA w_n                      \ first frame asks for its own)
.sg2    LDA #19 : JSR OSBYTE
        DEC w_n : BNE sg2
.sg0    LDA #MUSIC_STOP : STA music_request
        LDA #&FF : STA music_piece
        LDA #0 : STA music_near : STA music_whine
        LDX #LO(s_mode2) : LDY #HI(s_mode2) : JSR print
        LDA #15 : LDX #1 : JSR OSBYTE
        LDA #1 : STA space_lock
        LDA #0 : STA bomb_pending                       \ (no smart bomb from before)
.sg1    BIT R2STATUS : BVC sg1
        LDA #GO : STA R2DATA
        RTS

.read_score                     \ the ARM's score (3 bytes, low first) into sc, as BCD
        LDX #0
.rd1    BIT R1STATUS : BPL rd1
        LDA R1DATA : STA sc_bin,X
        INX : CPX #3 : BNE rd1
        LDA #0 : STA sc : STA sc+1 : STA sc+2
        LDX #24
        SED                                             \ (an interrupt clears D on the 65C02)
.rd2    ASL sc_bin : ROL sc_bin+1 : ROL sc_bin+2        \ each bit, top first: twice, plus it
        LDA sc : ADC sc : STA sc
        LDA sc+1 : ADC sc+1 : STA sc+1
        LDA sc+2 : ADC sc+2 : STA sc+2
        DEX : BNE rd2
        CLD
        RTS

.game_over                      \ MODE 7; the score into the Hall of Fame and its name taken, if
        LDA ACCCON : AND #&FA : STA ACCCON              \ it beats an entry (show and write main)
        LDA #15 : LDX #0 : JSR OSBYTE                   \ every buffer flushed: keys and sounds
        LDX #0
.go1    LDA hof,X : CMP sc                              \ (Planetoid's: an entry less than the
        LDA hof+1,X : SBC sc+1                          \ score, the first from the top)
        LDA hof+2,X : SBC sc+2
        BCC go2
        TXA : CLC : ADC #HOF_BYTES : TAX
        CPX #HOF_ENTRIES * HOF_BYTES : BCC go1
        RTS                                             \ none: not in it
.go2    STX h_new
        CPX #(HOF_ENTRIES - 1) * HOF_BYTES : BEQ go4
        LDX #(HOF_ENTRIES - 1) * HOF_BYTES              \ those from it down one, the last lost
.go3    DEX
        LDA hof,X : STA hof + HOF_BYTES,X
        CPX h_new : BNE go3
.go4    LDA sc : STA hof,X
        LDA sc+1 : STA hof+1,X
        LDA sc+2 : STA hof+2,X
        LDA #13 : STA hof+3,X                           \ no name yet
        TXA : CLC : ADC #LO(hof + 3) : STA name_blk     \ OSWORD 0 to type it in place
        LDA #HI(hof + 3) : ADC #0 : STA name_blk+1
        LDX #LO(s_congratulations) : LDY #HI(s_congratulations) : JSR hof_screen
        LDX #LO(s_cursor_on) : LDY #HI(s_cursor_on) : JSR print
        LDA #31 : JSR out                               \ at its row, NAME_COL
        LDA #NAME_COL : JSR out
        LDA h_row : JSR out
        LDA #15 : LDX #1 : JSR OSBYTE                   \ (nothing typed before)
        LDA #0 : LDX #LO(name_blk) : LDY #HI(name_blk) : JSR OSWORD
        BCC go5
        LDX h_new : LDA #13 : STA hof+3,X               \ (Escape, were it on: no name)
.go5    LDX #LO(s_cursor_off) : LDY #HI(s_cursor_off) : JSR print
        RTS

.hof_screen                     \ MODE 7, the Hall of Fame's banner, the heading at Y X, the table
        STX h_head : STY h_head+1                       \ (h_new: the entry being named, its row
        LDX #LO(s_hof) : LDY #HI(s_hof) : JSR print     \ to h_row)
        LDX h_head : LDY h_head+1 : JSR print
        LDA #HOF_TOP : STA h_row_i
        LDX #0
.hs1    STX h_x
        CPX h_new : BNE hs2
        LDA h_row_i : STA h_row
.hs2    LDA #31 : JSR out : LDA #3 : JSR out : LDA h_row_i : JSR out
        LDA #' ' : JSR out                              \ " 1." to " 8."
        LDA h_row_i : SEC : SBC #HOF_TOP : LSR A : CLC : ADC #'1' : JSR out
        LDA #'.' : JSR out
        LDA #31 : JSR out : LDA #7 : JSR out : LDA h_row_i : JSR out
        LDA #0 : STA lead                               \ the score: 6 digits, leading zeros blank
        LDA hof+2,X : JSR bcd_digits
        LDA hof+1,X : JSR bcd_digits
        LDA hof,X : LSR A : LSR A : LSR A : LSR A : JSR bcd_digit
        LDA hof,X : AND #15 : ORA #'0' : JSR out        \ (the last always)
        LDX #LO(s_dots) : LDY #HI(s_dots) : JSR print
        LDA h_x : CLC : ADC #3 : TAX                    \ the name, to its CR
.hs3    LDA hof,X : CMP #13 : BEQ hs4
        JSR out : INX : BNE hs3
.hs4    LDA h_row_i : CLC : ADC #2 : STA h_row_i
        LDA h_x : CLC : ADC #HOF_BYTES : TAX
        CPX #HOF_ENTRIES * HOF_BYTES : BEQ hs5
        JMP hs1
.hs5    RTS

.bcd_digits                     \ A: two BCD digits, as bcd_digit
        PHA : LSR A : LSR A : LSR A : LSR A : JSR bcd_digit
        PLA : AND #15
.bcd_digit                      \ A: a digit, blank while the digits so far are 0
        CMP #0 : BNE dg1
        LDY lead : BNE dg1
        LDA #' ' : JMP out
.dg1    LDY #1 : STY lead
        ORA #'0' : JMP out

.print                          \ the string at Y X (its bytes, then &FF) through the MOS's OSWRCH
        STX p_ptr : STY p_ptr+1                         \ (past the hook). Corrupts A, X, Y.
        LDY #0
.pr1    LDA (p_ptr),Y : CMP #&FF : BEQ pr2
        JSR out
        INY : BNE pr1
        INC p_ptr+1 : BNE pr1
.pr2    RTS

.played     EQUB 0              \ a game played (the Hall of Fame's "play again")
.space_up   EQUB 0              \ SPACE seen up since the last press
.a_screen   EQUB 0
.w_n        EQUW 0
.sc_bin     EQUB 0, 0, 0
.sc         EQUB 0, 0, 0        \ the score, BCD, low first
.lead       EQUB 0
.h_new      EQUB &FF            \ the entry being named (its offset; &FF: none)
.h_row      EQUB 0              \ (its text row)
.h_row_i    EQUB 0
.h_x        EQUB 0
.h_head     EQUW 0
.name_blk   EQUW 0              \ OSWORD 0: the name's place,
            EQUB NAME_MAX, &20, &7E                     \ its length at most, the characters' range

.hof                            \ the Hall of Fame at first: ranks, Defender (Williams') at the top
        EQUB &00, &00, &05 : EQUS "Defender", 13 : FOR i, 1, 12 : EQUB 0 : NEXT   \ 50000
        EQUB &00, &00, &04 : EQUS "Guardian", 13 : FOR i, 1, 12 : EQUB 0 : NEXT   \ 40000
        EQUB &00, &00, &03 : EQUS "Protector", 13 : FOR i, 1, 11 : EQUB 0 : NEXT   \ 30000
        EQUB &00, &00, &02 : EQUS "Warden", 13 : FOR i, 1, 14 : EQUB 0 : NEXT   \ 20000
        EQUB &00, &50, &01 : EQUS "Sentinel", 13 : FOR i, 1, 12 : EQUB 0 : NEXT   \ 15000
        EQUB &00, &00, &01 : EQUS "Ranger", 13 : FOR i, 1, 14 : EQUB 0 : NEXT   \ 10000
        EQUB &00, &50, &00 : EQUS "Patrol", 13 : FOR i, 1, 14 : EQUB 0 : NEXT   \ 5000
        EQUB &00, &20, &00 : EQUS "Rookie", 13 : FOR i, 1, 14 : EQUB 0 : NEXT   \ 2000
ASSERT P% - hof = HOF_ENTRIES * HOF_BYTES

\ The screens (40 x 25, Teletext). The banner as Planetoid's: red background, yellow,
\ double height (&81 &9D &83 &8D), its text on both rows.
.s_keys                         \ laid out as Planetoid's own keys screen
        EQUB 22, 7, 23, 1, 0, 0, 0, 0, 0, 0, 0, 0       \ MODE 7, the cursor off
        EQUB &81, &9D, &83, &8D, 31, 11, 0 : EQUS "Planetoid Horizons"
        EQUB 31, 0, 1, &81, &9D, &83, &8D, 31, 11, 1 : EQUS "Planetoid Horizons"
        EQUB 31, 4, 3, &86 : EQUS "KEYS:"
        EQUB 31, 15, 4, &83 : EQUS "K", &87, "- UP"          \ the key names yellow, right
        EQUB 31, 15, 5, &83 : EQUS "M", &87, "- DOWN"        \ aligned to column 16, then " - "
        EQUB 31, 15, 7, &83 : EQUS "Z", &87, "- BANK LEFT"
        EQUB 31, 15, 8, &83 : EQUS "X", &87, "- BANK RIGHT"
        EQUB 31, 11, 10, &83 : EQUS "SPACE", &87, "- FORWARD THRUST"
        EQUB 31, 15, 11, &83 : EQUS "C", &87, "- REVERSE THRUST"
        EQUB 31, 15, 13, &83 : EQUS "L", &87, "- FIRE"
        EQUB 31, 11, 14, &83 : EQUS "SHIFT", &87, "- SMART BOMB"
        EQUB 31, 15, 16, &83 : EQUS "H", &87, "- SCANNER ON/OFF"
        EQUB 31, 15, 17, &83 : EQUS "P", &87, "- PAUSE ON/OFF"
        EQUB 31, 10, 18, &83 : EQUS "ESCAPE", &87, "- ABANDON GAME"
        EQUB 31, 15, 20, &83 : EQUS "1", &87, "- SOUND ON/OFF"
        EQUB 31, 15, 21, &83 : EQUS "2", &87, "- MUSIC ON/OFF"
        EQUB 31, 4, 23, &86, &88 : EQUS "Press SPACE BAR to continue"
        EQUB &FF
.s_hof
        EQUB 22, 7, 23, 1, 0, 0, 0, 0, 0, 0, 0, 0
        EQUB &81, &9D, &83, &8D, 31, 5, 0 : EQUS "Planetoid Horizons Hall of Fame"
        EQUB 31, 0, 1, &81, &9D, &83, &8D, 31, 5, 1 : EQUS "Planetoid Horizons Hall of Fame"
        EQUB &FF
.s_greatest
        EQUB 31, 10, 3, &8D, &86 : EQUS "Today's Greatest"
        EQUB 31, 10, 4, &8D, &86 : EQUS "Today's Greatest"
        EQUB &FF
.s_congratulations
        EQUB 31, 11, 3, &86, &8D : EQUS "Congratulations"
        EQUB 31, 11, 4, &86, &8D : EQUS "Congratulations"
        EQUB 31, 8, 23, &86, &88 : EQUS "Please enter your name"
        EQUB &FF
.s_again
        EQUB 31, 2, 23, &86, &88 : EQUS "Press the SPACE BAR to play again"
        EQUB &FF
.s_play
        EQUB 31, 5, 23, &86, &88 : EQUS "Press the SPACE BAR to play"
        EQUB &FF
.s_dots
        EQUS " ... "
        EQUB &FF
.s_cursor_on
        EQUB 23, 1, 1, 0, 0, 0, 0, 0, 0, 0, &FF
.s_cursor_off
        EQUB 23, 1, 0, 0, 0, 0, 0, 0, 0, 0, &FF
.s_mode2
        EQUB 22, 2, 23, 1, 0, 0, 0, 0, 0, 0, 0, 0, &FF
