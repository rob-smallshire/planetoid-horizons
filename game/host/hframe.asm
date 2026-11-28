\ Host side of the frame experiment: double-buffered MODE 2 in the Master's
\ shadow RAM, drawing line lists streamed raw from the ARM.
\
\ *RUN at install: hooks WRCHV (as hstream.asm). On MAGIC, it takes R1 and
\ runs frames until the ARM sends a line count of &FF; on MAGIC_GAME (the play
\ discs' game), it runs the game's session instead (session.asm): Planetoid's
\ MODE 7 screens, and the games' frames between them, never returning.
\
\   per frame: n (0-254), then n lines of x0 y0 x1 y1 (MODE 2 pixels),
\   then S (0-8), then S sprites of left, top, number (sprite.asm),
\   then R (0-200), then R runs of address (low, high) and cells: the
\   character cells to clear in the back buffer (phgame.dirty), or R = 255:
\   clear it all
\
\ After each flip it sends the ARM the game keys, a byte (bit 0 up: Z X K M
\ Space C L ;) through R2 when R2 is free; when done, &FF on R2, which the
\ ARM reads before it exits.
\
\ Each frame is first read whole into buffers, so the ARM is free to make
\ the next while this one is drawn. Then it clears the runs (the cells the
\ frame drawn in this buffer last time touched), draws the lines in the terrain's
\ logical colour (TERRAIN, red at first) or a marker's, then
\ the sprites (from sideways RAM bank SPRITE_BANK: *SRLOAD the sprite file
\ first), waits for a vsync at least FRAME_VSYNCS after the last flip (a
\ steady 12.5 fps; the MOS counts vsyncs down in &0240), and flips. ACCCON bit 0 (D) picks the
\ displayed buffer and bit 2 (X) the one the CPU writes. At the end it
\ prints the frame count and the time (OS clock, hex centiseconds).

MAGIC     = &FE
MAGIC_GAME = &FD        \ the game: session.asm
VSYNC_COUNT = &0240     \ the MOS decrements it at each vsync
FRAME_VSYNCS = 4        \ a frame every 4 vsyncs: 12.5 fps, steady
WRCHV     = &020E
R1STATUS  = &FEE0
R1DATA    = &FEE1
R2STATUS  = &FEE2
R2DATA    = &FEE3
ACCCON    = &FE34
ULA_PALETTE = &FE21
OSWORD    = &FFF1
OSBYTE    = &FFF4
INKEY_SPACE = 256 - 99  \ (OSBYTE 129's negative INKEY codes)
INKEY_ESCAPE = 256 - 113
QUIT      = &0F         \ (the session) the keys byte for Escape: live.s's QUIT
BOMB      = &07         \ the byte for Shift pressed: live.s's BOMB (a smart bomb)
INKEY_SHIFT = 256 - 1
INKEY_1 = 256 - 49
INKEY_2 = 256 - 50
INKEY_P = 256 - 56

LINE_ZP     = &80
LINE_SCREEN = &3000
SPRITE_ZP   = &60
SPRITE_BANK = 4
SPRITE_TABLE = &8000
FULL_CLEAR = 255
MARKER    = 255         \ a line with x0 MARKER: a colour (y0) for the lines after it
PALETTE   = 254         \ a line with x0 PALETTE: logical colour y0 to be physical x1 when shown
SOUND     = 253         \ a line with x0 SOUND: Planetoid's sound y0, played (sound.asm)
MUSIC     = 252         \ a line with x0 MUSIC: the music's state y0 (game_ref.music_byte: music.asm)
WHINE     = 251         \ a line with x0 WHINE: the nearest carrier's closeness, height, side
TERRAIN   = 13          \ the terrain's logical colour (game_ref.TERRAIN): red, or as a PALETTE line sets it
MAX_RUNS  = 200
MAX_SPRITES = 64
s_count   = &77         \ the frame's sprites
s_i       = &79         \ the next sprite to draw

\ buffers, below the program (from the Master's PAGE, unused while it runs): page-aligned
lx0 = &0E00 : ly0 = &0F00 : lx1 = &1000 : ly1 = &1100   \ the lines
rlo = &1200 : rhi = &1300 : rn = &1400                  \ the runs to clear
sx = &1500 : sy = &1540 : sn = &1580                    \ the sprites (MAX_SPRITES)

f_count   = &70         \ the frame's lines
f_frames  = &71         \ 2 bytes: frames drawn
f_i       = &73         \ the next line to draw
r_count   = &78         \ the frame's runs (FULL_CLEAR: all)
c_ptr     = &7D         \ 2 bytes: the next byte to clear

ORG &1600               \ (just above the buffers: room for the session's screens)
.install
        LDA WRCHV+1 : CMP #HI(wrch) : BNE hook           \ already hooked? (a second *RUN)
        LDA WRCHV : CMP #LO(wrch) : BEQ hooked
.hook
        LDA WRCHV : STA oldwrch
        LDA WRCHV+1 : STA oldwrch+1
        LDA #LO(wrch) : STA WRCHV
        LDA #HI(wrch) : STA WRCHV+1
.hooked
        JMP music_install

INCLUDE "music.asm"
INCLUDE "line2.asm"
INCLUDE "sprite.asm"
INCLUDE "sound.asm"
INCLUDE "session.asm"

.wrch
        CMP #MAGIC : BEQ frames
        CMP #MAGIC_GAME : BNE wrch_on
        JMP session
.wrch_on
        JMP (oldwrch)

.frames
        PHA : TXA : PHA : TYA : PHA
        JSR frames_init
        JSR frame
        JMP finish

.frames_init                                             \ ready to draw frames: from the first
        JSR define_envelopes                             \ Planetoid's, for its sounds
        LDA #0 : STA f_frames : STA f_frames+1
        LDA #(TERRAIN * 16) OR (1 EOR 7) : STA ULA_PALETTE    \ the terrain red until the ARM says
        LDA #TERRAIN : JSR line_colour
        LDA #1 : LDX #LO(t0) : LDY #HI(t0) : JSR OSWORD
        LDA ACCCON : AND #&FA : ORA #&04 : STA ACCCON   \ show main, draw shadow
        LDA VSYNC_COUNT : STA vs_last
        RTS

.frame                                                   \ frames, until a line count of &FF
        BIT R1STATUS : BPL frame
        LDA R1DATA
        CMP #&FF : BNE frame_more : RTS
.frame_more
        STA f_count
        JSR read_frame
        JSR read_sprites
        JSR read_runs
.frame_start
        LDA r_count : CMP #FULL_CLEAR : BNE fs_runs
        LDA #&30 : JSR clear : JMP frame_cleared
.fs_runs
        JSR clear_runs
.frame_cleared
        LDA #TERRAIN : JSR line_colour                   \ the terrain's colour; the rest after markers
        LDX #0
.next_line
        CPX f_count : BNE nl_more : JMP frame_drawn
.nl_more
        STX f_i
        LDA lx0,X : CMP #MARKER : BNE nl0                \ a colour marker: the colour (its y0)
        LDA ly0,X : JSR line_colour : LDX f_i : INX : JMP next_line  \ for the lines after it
.nl0    CMP #PALETTE : BNE nl2                           \ a palette setting: for the flip
        LDY ly0,X : LDA lx1,X : STA pal_new,Y : INX : JMP next_line
.nl2    CMP #SOUND : BNE nl3                             \ a sound: played
        LDA ly0,X : JSR play_sound : LDX f_i : INX : JMP next_line
.nl3    CMP #MUSIC : BNE nl4                             \ the music's state (x1: the nearest
        LDA lx1,X : STA music_near                       \ mothership's closeness)
        LDA ly0,X : JSR music_state : LDX f_i : INX : JMP next_line
.nl4    CMP #WHINE : BNE nl1                             \ the nearest carrier's, for its whine
        LDA ly0,X : STA music_whine
        LDA lx1,X : STA music_whine + 1
        LDA ly1,X : STA music_whine + 2
        INX : JMP next_line
.nl1    STA l_x0
        LDA ly0,X : STA l_y0
        LDA lx1,X : STA l_x1
        LDA ly1,X : STA l_y1
        JSR line
        LDX f_i : INX : JMP next_line
.frame_drawn
        LDX #0                                           \ then the sprites, over the lines
.next_sprite
        CPX s_count : BEQ sprites_drawn
        STX s_i
        LDA sx,X : STA s_x
        LDA sy,X : STA s_y
        LDA sn,X : JSR draw_sprite
        LDX s_i : INX : JMP next_sprite
.sprites_drawn
        INC f_frames : BNE nc : INC f_frames+1
.nc     LDA VSYNC_COUNT                                  \ wait for a vsync, until FRAME_VSYNCS
.nc1    CMP VSYNC_COUNT : BEQ nc1                        \ have passed since the last flip
        LDA vs_last : SEC : SBC VSYNC_COUNT : CMP #FRAME_VSYNCS : BCC nc
        LDA VSYNC_COUNT : STA vs_last
        LDA ACCCON : EOR #&05 : STA ACCCON               \ flip: show what we drew
        JSR rotate_colours
        JSR set_colours
        JSR send_keys
        JMP frame

\ Planetoid's rotating colours (docs/planetoid-score-popups.md), for its floating 250 and
\ 500: logical colours 9, 10, 11 (Planetoid's 1, 2, 3) take red, yellow and blue, each one
\ on from the last; each frame they start two on (a step every frame: Planetoid's every
\ 4th at 50 Hz). Three writes to the ULA's palette: logical << 4 | physical EOR 7.
.rotate_colours
        LDX rot_i
        LDA #&90 : STA rot_l
.rc1    LDA rot_colours,X : EOR #7 : ORA rot_l : STA ULA_PALETTE
        INX : CPX #3 : BCC rc2 : LDX #0
.rc2    LDA rot_l : CLC : ADC #&10 : STA rot_l
        CMP #&C0 : BCC rc1
        LDA rot_i : CLC : ADC #2 : CMP #3 : BCC rc3 : SBC #3
.rc3    STA rot_i
        RTS
.rot_colours EQUB 1, 3, 4           \ red, yellow, blue (Planetoid's RotColour)

\ The frame's palette settings (PALETTE lines: pal_new, &FF none), now it shows; and
\ Planetoid's flashing colour (PAL_FLASH: the laser's), logical 12, stepped through its
\ FlashPal every 0.12 s (two steps every three frames at 12.5 fps).
.set_colours
        LDY #15
.setc1  LDA pal_new,Y : BMI setc2
        EOR #7 : STA rot_l : TYA : ASL A : ASL A : ASL A : ASL A : ORA rot_l : STA ULA_PALETTE
        LDA #&FF : STA pal_new,Y
.setc2  DEY : BPL setc1
        LDA flash_acc : CLC : ADC #2 : CMP #3 : BCC setc4  \ a step on two frames of three
        SBC #3 : STA flash_acc
        LDX flash_i : INX : CPX #8 : BCC setc3 : LDX #0
.setc3  STX flash_i
        LDA flash_colours,X : EOR #7 : ORA #&C0 : STA ULA_PALETTE
        RTS
.setc4  STA flash_acc
        RTS
.flash_colours EQUB 5, 2, 6, 3, 7, 3, 6, 2   \ Planetoid's FlashPal: magenta green cyan yellow white ...
.flash_i EQUB 0
.flash_acc EQUB 0
.pal_new EQUB &FF, &FF, &FF, &FF, &FF, &FF, &FF, &FF, &FF, &FF, &FF, &FF, &FF, &FF, &FF, &FF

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
.fin_r2 BIT R2STATUS : BVC fin_r2                        \ done: &FF on R2, so the ARM can
        LDA #&FF : STA R2DATA                            \ leave R2 empty before it exits
        PLA : TAY : PLA : TAX : PLA
        RTS

.sound_keys                     \ 1 pressed: sound on or off (all of it: *FX210, the SN's channels
        LDX #INKEY_1 : LDY #0 : JSR key_edge : BNE sn1  \ flushed); 2 pressed: the music on or off
        LDA sound_on : EOR #1 : STA sound_on            \ (heard only while the sound is on too)
        EOR #1 : TAX : LDY #0 : LDA #210 : JSR OSBYTE   \ suppressed (X = 1) or not
        JSR flush_sound
.sn1    LDX #INKEY_2 : LDY #1 : JSR key_edge : BNE sn2
        LDA music_on : EOR #1 : STA music_on
.sn2    RTS
.flush_sound                    \ each sound channel's buffer flushed
        LDX #4
.sn0    TXA : PHA : LDA #21 : JSR OSBYTE : PLA : TAX
        INX : CPX #8 : BNE sn0
        RTS
.key_edge                       \ X = a negative INKEY code, Y = its slot in keys_was: EQ if the key
        TYA : PHA               \ has just gone down (pressed, not held)
        LDA #129 : LDY #&FF : JSR OSBYTE
        PLA : TAY : TXA
        CMP keys_was,Y : BEQ ke1
        STA keys_was,Y
        CMP #&FF : RTS
.ke1    LDA #1 : RTS

.pause_key                      \ P pressed: paused until it is pressed again (issue #15): the
        JSR p_pressed : BNE pk2 \ sounds flushed, the music silent (as 2 does: its tick held, so
        LDA music_on : PHA      \ it carries on where it was), the frame held (the ARM waits
        LDA #0 : STA music_on   \ for the host to take its next)
        JSR flush_sound
.pk1    LDA #19 : JSR OSBYTE    \ (a vsync at a time)
        JSR p_pressed : BNE pk1
        PLA : STA music_on
.pk2    RTS
.p_pressed
        LDX #INKEY_P : LDY #2 : JMP key_edge

.sound_on   EQUB 1              \ (kept from game to game)
.music_on   EQUB 1
.keys_was   EQUB 0, 0, 0        \ 1, 2 and P last time (&FF down)

.send_keys                      \ the game keys, a bit each, to the ARM through R2 (if it is free)
        JSR sound_keys
        JSR pause_key                                    \ (P: paused, issue #15)
        LDA #129 : LDX #INKEY_SHIFT : LDY #&FF : JSR OSBYTE  \ Shift pressed (not held): a smart
        CPX shift_was : BEQ sk0                          \ bomb, BOMB sent in place of the keys
        STX shift_was                                    \ once (live.s keeps the keys as they were)
        CPX #&FF : BNE sk0
        STX bomb_pending
.sk0    LDY #7
.sk1    STY k_i
        LDA #129 : LDX key_codes,Y : LDY #&FF : JSR OSBYTE   \ X = &FF: the key is down
        CPX #&FF : ROL k_mask
        LDY k_i : DEY : BPL sk1
        LDA space_lock : BEQ sk3                         \ the SPACE that started a game: not
        LDA k_mask : AND #&10 : BNE sk4                  \ thrust until it has been let go
        STA space_lock
        BEQ sk3
.sk4    LDA k_mask : AND #&EF : STA k_mask
.sk3    LDA k_mask : CMP #QUIT : BEQ sk6                 \ keys never QUIT, BOMB nor GO (live.s:
        CMP #BOMB : BEQ sk6                              \ reserved): Z dropped (Z with X: no bank)
        CMP #GO : BNE sk7
.sk6    AND #&FE : STA k_mask
.sk7    LDA quit_on : BEQ sk8                            \ (the session) Escape: QUIT
        LDA #129 : LDX #INKEY_ESCAPE : LDY #&FF : JSR OSBYTE
        CPX #&FF : BNE sk8
        LDA #QUIT : STA k_mask
.sk8    BIT R2STATUS : BVC sk2
        LDA k_mask : CMP #QUIT : BEQ sk9                 \ (Escape first)
        LDX bomb_pending : BEQ sk9
        LDX #0 : STX bomb_pending
        LDA #BOMB
.sk9    STA R2DATA
.sk2    RTS
.key_codes                      \ bit 0 up: Z X K M Space C L H (negative INKEY codes)
        EQUB 256 - 98, 256 - 67, 256 - 71, 256 - 102, 256 - 99, 256 - 83, 256 - 87, 256 - 85
.vs_last EQUB 0                 \ the vsync count at the last flip
.rot_i  EQUB 0                  \ the rotating colours' start (0-2)
.rot_l  EQUB 0                  \ (the logical colour being set, << 4)
.k_i    EQUB 0
.k_mask EQUB 0
.space_lock EQUB 0              \ (session.asm: set as SPACE starts a game)
.shift_was  EQUB 0              \ Shift last time (&FF down)
.bomb_pending EQUB 0            \ a smart bomb to send (session.asm: none at a game's start)
.quit_on    EQUB 0              \ (session.asm: set, Escape quits a game)

.read_frame                     \ f_count lines from R1 into lx0 ly0 lx1 ly1
        LDY f_count : BEQ rf_done
        LDX #0
.rf0    BIT R1STATUS : BPL rf0 : LDA R1DATA : STA lx0,X
.rf1    BIT R1STATUS : BPL rf1 : LDA R1DATA : STA ly0,X
.rf2    BIT R1STATUS : BPL rf2 : LDA R1DATA : STA lx1,X
.rf3    BIT R1STATUS : BPL rf3 : LDA R1DATA : STA ly1,X
        INX : DEY : BNE rf0
.rf_done
        RTS

.read_sprites                   \ S, then S sprites into sx sy sn
.rs0    BIT R1STATUS : BPL rs0 : LDY R1DATA : STY s_count
        BEQ rs_done
        LDX #0
.rs1    BIT R1STATUS : BPL rs1 : LDA R1DATA : STA sx,X
.rs2    BIT R1STATUS : BPL rs2 : LDA R1DATA : STA sy,X
.rs3    BIT R1STATUS : BPL rs3 : LDA R1DATA : STA sn,X
        INX : DEY : BNE rs1
.rs_done
        RTS

.read_runs                      \ R, then R runs into rlo rhi rn
.rr0    BIT R1STATUS : BPL rr0 : LDA R1DATA : STA r_count
        CMP #FULL_CLEAR : BEQ rr_done
        TAY : BEQ rr_done
        LDX #0
.rr1    BIT R1STATUS : BPL rr1 : LDA R1DATA : STA rlo,X
.rr2    BIT R1STATUS : BPL rr2 : LDA R1DATA : STA rhi,X
.rr3    BIT R1STATUS : BPL rr3 : LDA R1DATA : STA rn,X
        INX : DEY : BNE rr1
.rr_done
        RTS

.clear_runs                     \ each run: 8 n bytes from its address, 8 cycles a byte
        LDX #0
        CPX r_count : BEQ cr_done
.cr_run
        LDA rlo,X : STA c_ptr : LDA rhi,X : STA c_ptr+1
        LDY rn,X
.cr_chunk
        CPY #17 : BCS cr_big
        LDA cr_entlo,Y : STA cr_jsr+1
        LDA cr_enthi,Y : STA cr_jsr+2
        LDA #0 : TAY
.cr_jsr JSR cr_block                                    \ patched: Y cells before its end
        INX : CPX r_count : BNE cr_run
.cr_done
        RTS
.cr_big                                                 \ more than 16 cells: 16, then the rest
        TYA : SEC : SBC #16 : PHA
        LDA #0 : TAY : JSR cr_block
        CLC : LDA c_ptr : ADC #128 : STA c_ptr : BCC cr_b2 : INC c_ptr+1
.cr_b2  PLA : TAY : JMP cr_chunk
.cr_block
        FOR i, 1, 128 : STA (c_ptr),Y : INY : NEXT
        RTS
.cr_entlo FOR m, 0, 16 : EQUB LO(cr_block + (128 - 8 * m) * 3) : NEXT
.cr_enthi FOR m, 0, 16 : EQUB HI(cr_block + (128 - 8 * m) * 3) : NEXT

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
.bufs_end
ASSERT bufs_end <= LINE_SCREEN
ASSERT sn + MAX_SPRITES <= install

SAVE install, end
