\ The Beebium preset's auto-boot ROM (phgame.preset), in sideways bank 8.
\
\ A Master's keyboard has no links: whether a reset boots the disc is in its CMOS, which a preset
\ can't set. So at each reset, before the filing system starts, the ROM clears bit 3 of the MOS's
\ start-up options, as *CONFIGURE BOOT does: BREAK boots the disc and SHIFT-BREAK does not.
\ Not needed once a preset can set the CMOS: github.com/rob-smallshire/beebium/issues/332

CPU 1
OSBYTE = &FFF4

ORG &8000
.start
    EQUB 0, 0, 0                    \ no language entry
    JMP service
    EQUB &82                        \ a service ROM, 6502 code
    EQUB copyright - start
    EQUB 1
    EQUS "Planetoid Horizons boot"
.copyright
    EQUB 0
    EQUS "(C) 2026 Robert Smallshire", 0

.service
    CMP #1                          \ the first call after a reset: claim absolute workspace
    BNE done
    PHA : PHX : PHY
    LDA #&FF : LDX #0 : LDY #&F7    \ start-up options = (options AND &F7) EOR 0
    JSR OSBYTE
    PLY : PLX : PLA
.done
    RTS

    SKIPTO &C000
.end
SAVE start, end
