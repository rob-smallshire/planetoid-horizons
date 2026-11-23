\ sprite.asm: masked MODE 2 sprites, from sideways RAM banks.
\
\ The table and the variants come from phgame.sprites (host_files): the
\ table in bank SPRITE_BANK, eight bytes a variant (mask address, data
\ address, width in bytes, height, the bank holding them, 0), the variant of
\ sprite n at an x of parity p being 2 n + p; a variant's bytes go row by
\ row, a byte each a screen byte, screen = (screen AND mask) OR data.
\
\ draw_sprite: A = the sprite's number (below 128), s_x = its left pixel
\ (0-159), s_y its top row; it must be wholly on the screen (the ARM sees to
\ it). Pages the table's bank in, then the variant's, and the one that was in
\ back. Corrupts A, X, Y.
\
\ The caller defines SPRITE_ZP (12 bytes), SPRITE_BANK, SPRITE_TABLE (&8000,
\ page-aligned),
\ and the screen's tables rowlo rowhi coloff_lo coloff_hi (line2.asm).

ROMSEL    = &FE30
ROMSEL_RAM = &F4        \ the MOS's copy of ROMSEL

s_t   = SPRITE_ZP
s_x   = SPRITE_ZP + 1
s_y   = SPRITE_ZP + 2
s_w   = SPRITE_ZP + 3
s_h   = SPRITE_ZP + 4
s_r   = SPRITE_ZP + 5   \ the row within the character row
s_c   = SPRITE_ZP + 6
s_scr = SPRITE_ZP + 7   \ 2 bytes: the character row's cell of the sprite's left byte
s_rom = SPRITE_ZP + 9   \ the bank that was paged in
s_tab = SPRITE_ZP + 10  \ 2 bytes: the variant's table entry

.draw_sprite
        ASL A : STA s_t                                 \ the variant v: 2 n + parity (below 256)
        LDA s_x : AND #1 : ORA s_t
        LDX #0 : STX s_tab+1
        ASL A : ROL s_tab+1 : ASL A : ROL s_tab+1       \ 8 v: 8 bytes a variant, to 11 bits
        ASL A : ROL s_tab+1 : STA s_tab
        LDA s_tab+1 : CLC : ADC #HI(SPRITE_TABLE) : STA s_tab+1  \ (SPRITE_TABLE page-aligned)
        LDA ROMSEL_RAM : STA s_rom                      \ the table's bank in
        LDA #SPRITE_BANK : STA ROMSEL_RAM : STA ROMSEL
        LDY #0 : LDA (s_tab),Y : STA sp_and+1 : INY : LDA (s_tab),Y : STA sp_and+2
        INY : LDA (s_tab),Y : STA sp_ora+1 : INY : LDA (s_tab),Y : STA sp_ora+2
        INY : LDA (s_tab),Y : STA s_w : INY : LDA (s_tab),Y : STA s_h
        INY : LDA (s_tab),Y : STA ROMSEL_RAM : STA ROMSEL  \ the variant's bank in
        LDA s_y : LSR A : LSR A : LSR A : TAX           \ the screen: the cell's row
        LDA s_x : LSR A : TAY                           \ and column
        LDA rowlo,X : CLC : ADC coloff_lo,Y : STA s_scr
        LDA rowhi,X : ADC coloff_hi,Y : STA s_scr+1
        LDA s_y : AND #7 : STA s_r
        LDX #0
.sp_row
        LDA s_w : STA s_c
        LDY s_r
.sp_col
        LDA (s_scr),Y
.sp_and AND &FFFF,X                                     \ patched: the variant's masks
.sp_ora ORA &FFFF,X                                     \ and data
        STA (s_scr),Y
        INX
        TYA : CLC : ADC #8 : TAY                        \ the next byte along: the next cell
        DEC s_c : BNE sp_col
        INC s_r : LDA s_r : CMP #8 : BNE sp_next        \ down a row; past a cell's 8, the next
        LDA #0 : STA s_r                                \ character row (640 bytes on)
        CLC : LDA s_scr : ADC #LO(640) : STA s_scr
        LDA s_scr+1 : ADC #HI(640) : STA s_scr+1
.sp_next
        DEC s_h : BNE sp_row
        LDA s_rom : STA ROMSEL_RAM : STA ROMSEL         \ the bank back out
        RTS
