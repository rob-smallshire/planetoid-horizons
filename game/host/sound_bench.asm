\ sound.asm on its own, for the py65 tests: OSWORD logged (A, then the block's 14 bytes, a call).
ZP = &70
ORG &2000
.origin
.osword_log
        STX ZP : STY ZP+1
        LDX log_n
        STA log,X : INX
        LDY #0
.ol1    LDA (ZP),Y : STA log,X : INX : INY
        CPY #14 : BNE ol1
        STX log_n
        RTS
.log_n  EQUB 0
.log    SKIP 240
OSWORD = osword_log
INCLUDE "sound.asm"
.end
SAVE origin, end
