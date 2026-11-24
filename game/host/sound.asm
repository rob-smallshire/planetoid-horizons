\ sound.asm: Acornsoft Planetoid's sounds, played as Planetoid plays them
\ (docs/planetoid-sounds.md).
\
\ define_envelopes: Planetoid's four envelopes (its loader's ENVELOPE 1-4), and our fifth
\ (the clunk's), by OSWORD 8. Corrupts A, X, Y.
\
\ play_sound: A = a Planetoid sound number (its playsound's: 0-19; and 20, ours, the clunk
\ of a mothership's hull hit: docs/planetoid-sounds.md): its voices, the first
\ and the next HoldSync of them, each by OSWORD 7 (SOUND) from Planetoid's tables, the
\ channel's flush bit set and its voices synchronised, every parameter byte sign-extended
\ to a word as Planetoid's ins_param does. Corrupts A, X, Y.

.define_envelopes
        LDX #0
.de1    TXA : PHA
        CLC : ADC #LO(envelopes) : TAX
        LDA #0 : ADC #HI(envelopes) : TAY
        LDA #8 : JSR OSWORD
        PLA : CLC : ADC #14 : TAX
        CPX #5 * 14 : BNE de1
        RTS

.play_sound
        TAX
        LDA snd_sync,X : STA snd_n                      \ the voices to play after the first
.ps1    LDA snd_chan,X : STA snd_blk                    \ channel: flush, its number
        LDA snd_sync,X : STA snd_blk+1                  \ synchronised with that many
        LDA snd_amp,X : LDY #2 : JSR snd_param          \ amplitude or envelope
        LDA snd_pitch,X : JSR snd_param
        LDA snd_dur,X : JSR snd_param
        TXA : PHA
        LDA #7 : LDX #LO(snd_blk) : LDY #HI(snd_blk) : JSR OSWORD
        PLA : TAX : INX
        DEC snd_n : BPL ps1
        RTS

.snd_param                                              \ A, sign-extended, into snd_blk at Y
        STA snd_blk,Y : INY
        ASL A : LDA #0 : BCC sp1 : LDA #&FF
.sp1    STA snd_blk,Y : INY
        RTS

.snd_blk  EQUB 0, 0, 0, 0, 0, 0, 0, 0
.snd_n    EQUB 0

\ Planetoid's tables (2ba0.asm &2C88-&2CEB), voice by voice; then voices 20 and 21, ours (the
\ clunk: two square tones, about 540 and 800 Hz, on channels 1 and 2 together, envelope 5)
.snd_sync   EQUB 2, 2, 2, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 1, 1, 0, 0, 1, 1
.snd_chan   EQUB &11, &12, &13, &10, &11, &10, &11, &10, &11, &10
            EQUB &11, &10, &11, &10, &12, &12, &11, &10, &13, &12, &11, &12
.snd_amp    EQUB -10 AND 255, -10 AND 255, -10 AND 255, 0, 1, -12 AND 255, 2, -10 AND 255
            EQUB 1, -10 AND 255, 1, -15 AND 255, 1, -15 AND 255, 3, 3, 1, -15 AND 255, 4, 3, 5, 5
.snd_pitch  EQUB 0, 0, 0, 0, 230, 7, 100, 7, 255, 7, 180, 7, 130, 7, 50, 20, 255, 3, 0, 170, 103, 130
.snd_dur    EQUB 50, 50, 50, 0, 255, 30, 255, 12, 255, 2, 255, 17, 255, 40, 8, 8, 255, 60, 35, 8, 5, 5

\ Planetoid's envelopes (its loader, planet1.1.txt lines 200-500), and ours: number, then T,
\ PI1-3, PN1-3, AA, AD, AS, AR, ALA, ALD
.envelopes
        EQUB 1, 4, -4 AND 255, -1 AND 255, -1 AND 255, 20, 20, 20, 1, 0, 0, 0, 1, 1
        EQUB 2, 1, 2, 2, 2, 20, 20, 20, 1, 0, 0, 0, 1, 1
        EQUB 3, 1, 3, 2, -2 AND 255, 6, 6, 6, 100, 0, 0, -5 AND 255, 100, 0
        EQUB 4, 1, -15 AND 255, -15 AND 255, -15 AND 255, 240, 240, 240, 20, 0, 0, -20 AND 255, 126, 126
\ ours, the clunk's: an instant attack to 126, then down 6 a centisecond to silence (0.21 s)
        EQUB 5, 1, 0, 0, 0, 0, 0, 0, 126, -6 AND 255, 0, -6 AND 255, 126, 0
