\ Adapted from Stratagem (~/Code/stratagem, asm/music5000.asm, at 9b890a5), under its MIT
\ License: Copyright (c) 2026 Robert Smallshire. Permission is hereby granted, free of charge, to
\ any person obtaining a copy of this software and associated documentation files (the
\ "Software"), to deal in the Software without restriction, including without limitation the
\ rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the
\ Software, and to permit persons to whom the Software is furnished to do so, subject to the
\ following conditions: The above copyright notice and this permission notice shall be included
\ in all copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS",
\ WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES
\ OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
\ AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN
\ ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE
\ OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
\
\ In Planetoid Horizons it is the music bank's (phgame.m5.bank: sideways RAM bank 6), its
\ tables and pieces generated beside it (m5_tables.asm).
\
\ A player for the Music 5000, driven directly, without AMPLE
\ (phgame/m5/sequencer.py has its score format and its model,
\ docs/music-5000.md the story): music_init clears the board, loads its
\ waves and starts the piece at zp_score; music_tick, once a frame,
\ advances the piece's clock and, at each step, its conductor and each of
\ its voices, a channel with a stream of notes, rests and changes, calling
\ the piece's patterns; and every voice's envelope and vibrato.
\
\ The clock adds the piece's tempo (steps a tick, in 65536ths) each tick:
\ a carry is a step. A voice reads its next events when its current one's
\ steps are over, and releases a note when its gap is all that is left.
\ The conductor's level, which slopes a little each step, makes every
\ voice quieter.
\
\ JIM's page register is write-only, and shared: the OS keeps a copy of it
\ at &EE, written before it. music_tick leaves the register page selected;
\ a caller at interrupt time puts back the page it found in &EE.
\
\ The includer defines JIM_PAGE and JIM_COPY, declares zp_ptr and zp_score
\ (two bytes each), and includes the pieces it plays.

JIM = &FD00
FIRST_PAGE = &30                \ The board's RAM, in eight pages of two
REGISTER_PAGE = &3E             \ The channel registers (normal bank)
FREQ_LOW = JIM + &00            \ Each a row of sixteen, one per channel
FREQ_MIDDLE = JIM + &10
FREQ_HIGH = JIM + &20
WAVE_SELECT = JIM + &50
AMPLITUDE = JIM + &60
CONTROL = JIM + &70
CHANNELS = 16

\ The byte at zp_ptr, into A, and zp_ptr moves on (Y is 0).
MACRO MUSIC_BYTE
    LDY #0
    LDA (zp_ptr),Y
    INC zp_ptr
    BNE done
    INC zp_ptr + 1
.done
ENDMACRO

\ (Planetoid Horizons) Into music_argument, voice X's steps below its envelope: its own level
\ and the conductor's (each signed), if that's quieter at all; its layer's (layer 0's: none);
\ and its pump's: at most 255.
MACRO QUIETER
    CLC
    LDA voice_quieter,X
    ADC music_level + 1
    BVS overflowed
    BPL quieter
    LDA #0
    BEQ quieter                 \ (always)
.overflowed
    BMI quieter                 \ (both quieter: 128 to 254)
    LDA #0
.quieter
    STA music_argument
    LDY voice_layer,X
    LDA layer_quieter,Y
    CLC
    ADC music_argument
    BCC layered
    LDA #255
.layered
    CLC
    ADC voice_pumped,X
    BCC pumped
    LDA #255
.pumped
    STA music_argument
ENDMACRO

\ (Planetoid Horizons) At least one of the board's samples (21.3us; 42.7 cycles at 2 MHz):
\ 12 times round, 83 cycles. Corrupts A.
MACRO A_SAMPLE
    LDA #12
.wait
    SEC
    SBC #1
    BNE wait
ENDMACRO

ATTACK = 0                      \ A voice's phase
DECAY = 1
SUSTAIN = 2
RELEASE = 3

\ Clear the board, load the waves, and start the piece at zp_score, all
\ voices silent (music_play: only start the piece).
.music_init
{
    \ Zero the board's RAM: every wave, and both banks of registers. (Planetoid Horizons: those
    \ the waves leave, the waves written over the rest: the bank switched in the game, its
    \ interrupt shorter.)
    LDX #FIRST_PAGE + WAVES
.clear_page
    STX JIM_COPY
    STX JIM_PAGE
    LDA #0
    TAY
.clear
    STA JIM,Y
    INY
    BNE clear
    INX
    INX
    CPX #FIRST_PAGE + 16
    BNE clear_page

    \ The waves, two to a page.
    LDA #LO(waves)
    STA zp_ptr
    LDA #HI(waves)
    STA zp_ptr + 1
    LDX #FIRST_PAGE
.wave_page
    STX JIM_COPY
    STX JIM_PAGE
    LDY #0
.wave
    LDA (zp_ptr),Y
    STA JIM,Y
    INY
    BNE wave
    INC zp_ptr + 1
    INX
    INX
    CPX #FIRST_PAGE + WAVES       \ (an even number)
    BNE wave_page

    \ The piece's table, and the addresses of its patterns' tables, into
    \ the instructions that read them.
.*music_play
    LDY #piece_table_end - piece_table - 1
.copy
    LDA (zp_score),Y
    STA piece_table,Y
    DEY
    BPL copy
    LDY #piece_table_end - piece_table
    LDA (zp_score),Y
    STA read_pattern_low + 1
    INY
    LDA (zp_score),Y
    STA read_pattern_low + 2
    INY
    LDA (zp_score),Y
    STA read_pattern_high + 1
    INY
    LDA (zp_score),Y
    STA read_pattern_high + 2

    \ The clock a hair short of a step, so that the first tick reads the
    \ first events.
    LDA #&FF
    STA music_clock
    STA music_clock + 1
    LDA conductor_start
    STA conductor_low
    LDA conductor_start + 1
    STA conductor_high
    LDA #1
    STA conductor_steps
    LDA #0
    STA music_level
    STA music_level + 1
    STA music_slope
    STA music_slope + 1

    \ Every channel running, silent, so that each latches its amplitude
    \ (the board takes a new one only at a wave wrap). (Planetoid Horizons:
    \ but a piece following another, music_keep_pitch set, leaves each
    \ channel's frequency as it was, so a release still sounding at the join
    \ goes on at its own pitch.)
    LDA #REGISTER_PAGE
    STA JIM_COPY
    STA JIM_PAGE
    LDX #CHANNELS - 1
.channel
    LDY voice_port,X            \ (Planetoid Horizons: each write through
    LDA music_keep_pitch        \ the channel's port: its own registers, or
    BNE kept_pitch              \ the alternate bank's, unheard, while the
    LDA #LO(PITCH_FIRST)        \ game borrows it)
    STA FREQ_LOW,Y
    LDA #HI(PITCH_FIRST)
    STA FREQ_MIDDLE,Y
    LDA #PITCH_FIRST >> 16
    STA FREQ_HIGH,Y
.kept_pitch
    LDA #0                      \ (and what a borrowed channel is given back:
    STA voice_wave,X            \ none yet)
    STA voice_control,X
    STA voice_freq_low,X
    STA voice_freq_middle,X
    STA voice_freq_high,X
    LDA voice_start_low,X
    STA voice_low,X
    LDA voice_start_high,X
    STA voice_high,X
    LDA #1
    STA voice_steps,X
    LDA #0
    STA voice_release_at,X
    STA voice_gap,X
    STA voice_pitch,X
    STA voice_depth,X
    STA voice_level,X
    STA voice_quieter,X
    STA voice_release,X
    STA voice_detune,X
    STA voice_vibrato,X
    LDA #RELEASE
    STA voice_phase,X
    LDA #0                      \ (Planetoid Horizons) the extensions' state
    STA voice_flags,X
    STA voice_age,X
    STA voice_stage,X
    STA voice_stage_ticks,X
    STA voice_base_low,X
    STA voice_base_high,X
    STA voice_step_low,X
    STA voice_step_high,X
    STA voice_glide_left,X
    STA voice_sounded,X
    STA voice_pumped,X
    LDA #&FF                    \ (no pitch written yet)
    STA voice_last_low,X
    STA voice_last_high,X
    DEX
    BMI channels_set
    JMP channel
.channels_set
    LDA #BEAT_STEPS - 1         \ (Planetoid Horizons) the first step a beat
    STA music_beat_steps
    LDA #0
    STA music_beat_tick
    RTS
}

\ Silence every channel (each takes amplitude 0 at its next wave wrap).
.music_silence
{
    LDA #REGISTER_PAGE
    STA JIM_COPY
    STA JIM_PAGE
    LDA #0
    LDX #CHANNELS - 1
.channel
    STA AMPLITUDE,X
    DEX
    BPL channel
    RTS
}

\ A tick: the clock, then at a step the conductor and each voice's next
\ events or its release; each voice's vibrato and envelope; and its
\ amplitude, the envelope's, quieter by the voice's level and the
\ conductor's.
\
\ A note's frequency is the pitch table's, detuned by so many units of it
\ shifted right by the instrument's shift; vibrato then moves it a unit a
\ tick, in a triangle of eight ticks (6.25Hz), two units either side, from
\ the instrument's vibrato delay into the note.
.music_tick
{
    LDA voice_count             \ A piece played once, over (END)
    BNE playing
    RTS
.playing
    LDA #REGISTER_PAGE
    STA JIM_COPY
    STA JIM_PAGE
    CLC
    LDA music_clock
    ADC piece_tempo
    STA music_clock
    LDA music_clock + 1
    ADC piece_tempo + 1
    STA music_clock + 1
    LDA #0
    ROL A
    STA music_stepped
    BEQ conducted
    JSR conduct
.conducted
    LDA music_stepped           \ (Planetoid Horizons) the pump's beat: a step
    BEQ beat_on                 \ each BEAT_STEPS, its ticks counted since (to 255)
    LDY music_beat_steps
    INY
    CPY #BEAT_STEPS
    BNE beat_step
    LDA #0
    STA music_beat_steps
    STA music_beat_tick
    BEQ beaten                  \ (always)
.beat_step
    STY music_beat_steps
.beat_on
    INC music_beat_tick
    BNE beaten
    DEC music_beat_tick
.beaten
    LDX voice_count
    BNE voices
    RTS                         \ (It ended this step)
.voices
    DEX
.voice
    LDA #0
    STA music_started
    LDA music_stepped
    BEQ vibrato
    DEC voice_steps,X
    BNE not_over
    JSR read
    BCC vibrato
    INC music_started
    JMP envelope                \ (a note started: no vibrato yet)
.not_over
    LDA voice_steps,X
    CMP voice_release_at,X
    BNE vibrato
    LDA #RELEASE                \ All that's left is the note's gap
    STA voice_phase,X

.vibrato
    LDA voice_vibrato,X         \ None for this instrument
    BEQ envelope
    LDA voice_vibrato_count,X
    BEQ vibrating
    DEC voice_vibrato_count,X   \ Not yet
    JMP envelope
.vibrating
    LDY voice_lfo,X
    INY
    TYA
    AND #7
    STA voice_lfo,X
    TAY
    LDA vibrato_up,Y
    BEQ down
    LDY voice_port,X
    CLC                         \ (unit_up and write_frequency, inline: a
    LDA voice_freq_low,X        \ tick vibrates most voices)
    ADC voice_unit_low,X
    STA voice_freq_low,X
    AND #&FE
    STA FREQ_LOW,Y
    LDA voice_freq_middle,X
    ADC voice_unit_high,X
    STA voice_freq_middle,X
    STA FREQ_MIDDLE,Y
    BCC envelope                \ (the high byte as it was)
    INC voice_freq_high,X
    LDA voice_freq_high,X
    STA FREQ_HIGH,Y
    JMP envelope
.down
    LDY voice_port,X
    SEC                         \ (unit_down and write_frequency, inline)
    LDA voice_freq_low,X
    SBC voice_unit_low,X
    STA voice_freq_low,X
    AND #&FE
    STA FREQ_LOW,Y
    LDA voice_freq_middle,X
    SBC voice_unit_high,X
    STA voice_freq_middle,X
    STA FREQ_MIDDLE,Y
    BCS envelope
    DEC voice_freq_high,X
    LDA voice_freq_high,X
    STA FREQ_HIGH,Y

.envelope
    LDA voice_flags,X           \ (Planetoid Horizons) the instrument's extensions
    BEQ plain
    JSR extend
    LDA voice_flags,X
    AND #FLAG_ONESHOT
    BEQ plain
    JMP shot
.plain
    LDY voice_phase,X
    BEQ attack
    DEY
    BEQ decay
    DEY
    BEQ write                   \ (sustain)
    LDA voice_level,X           \ Release, to silence
    SEC
    SBC voice_release,X
    BCS store
    LDA #0
    BCC store                   \ (always)
.attack
    LDA voice_level,X
    CLC
    ADC voice_attack,X
    BCS full
    CMP #FULL
    BCC store
.full
    LDA #DECAY
    STA voice_phase,X
    LDA #FULL
    BNE store                   \ (always)
.decay
    LDA voice_level,X
    SEC
    SBC voice_decay,X
    BCC at_sustain
    CMP voice_sustain,X
    BEQ at_sustain
    BCS store
.at_sustain
    LDA #SUSTAIN
    STA voice_phase,X
    LDA voice_sustain,X
.store
    STA voice_level,X
.write
    QUIETER
    LDA voice_level,X
    SEC
    SBC music_argument
    BCS loud
    LDA #0
.loud
    LDY voice_port,X
    STA AMPLITUDE,Y
.next_voice
    DEX
    BMI finished
    JMP voice
.finished
    JMP done

    \ (Planetoid Horizons) A one-shot (labs/score/flight-player.md): at its note's start, held
    \ at &FFFFFF since its note was read, the board's retrigger: a sample's wait (the hold
    \ taken), its level (FULL, less the voice's and the conductor's), then its frequency: the
    \ low byte first (the phase-set cleared: from &FFFFFF the next sample wraps, latching the
    \ level), the high, then the middle. (Low and high in, the frequency is at least &00FF00,
    \ so from the top it wraps at the next sample, to the wave's start, whenever the samples
    \ fall among the writes. Middle before high, a sample between the two would leave the
    \ phase near the top, &FF0000 and more, for (&10000 - f) / f samples: up to 15, a snare's,
    \ and amplitude 0 written before its wrap would silence the hit.) Another sample's wait
    \ (the wrap to the start taken), and amplitude 0, pending, so the pass's end latches
    \ silence. Nothing at its other ticks.
.shot
    LDA music_started
    BEQ next_voice
    LDA #FULL
    STA voice_level,X
    QUIETER
    LDA #FULL
    SEC
    SBC music_argument
    BCS shot_loud
    LDA #0
.shot_loud
    STA music_tmp
    LDY voice_inst,X
    LDA instrument_shot_low,Y
    STA voice_freq_low,X
    LDA instrument_shot_middle,Y
    STA voice_freq_middle,X
    LDA instrument_shot_high,Y
    STA voice_freq_high,X
    A_SAMPLE
    LDY voice_port,X
    LDA music_tmp
    STA AMPLITUDE,Y
    LDA voice_freq_low,X
    STA FREQ_LOW,Y
    LDA voice_freq_high,X
    STA FREQ_HIGH,Y
    LDA voice_freq_middle,X
    STA FREQ_MIDDLE,Y
    A_SAMPLE
    LDA #0
    STA AMPLITUDE,Y
    JMP next_voice
.done
.*music_tick_end
    RTS
}

\ A step for the conductor: its level slopes, and when its wait is over
\ it reads on to its next.
.conduct
{
    CLC
    LDA music_level
    ADC music_slope
    STA music_level
    LDA music_level + 1
    ADC music_slope + 1
    STA music_level + 1
    DEC conductor_steps
    BNE done
    LDA conductor_low
    STA zp_ptr
    LDA conductor_high
    STA zp_ptr + 1
.next
    MUSIC_BYTE
    CMP #END
    BNE not_end
    LDA #0                      \ No voices: the piece is over
    STA voice_count
    RTS
.not_end
    CMP #LOOP
    BNE not_loop
    LDA conductor_start
    STA zp_ptr
    LDA conductor_start + 1
    STA zp_ptr + 1
    JMP next
.not_loop
    CMP #WAIT
    BNE level
    MUSIC_BYTE
    STA conductor_steps
    LDA zp_ptr
    STA conductor_low
    LDA zp_ptr + 1
    STA conductor_high
.done
    RTS
.level
    PHA                         \ LEVEL or SLOPE, eight bits and eight
    MUSIC_BYTE
    STA music_argument
    MUSIC_BYTE
    TAY
    PLA
    CMP #LEVEL
    BNE slope
    LDA music_argument
    STA music_level
    STY music_level + 1
    JMP next
.slope
    LDA music_argument
    STA music_slope
    STY music_slope + 1
    JMP next
}

\ Voice X's events, to its next note, hold or rest; carry set if a note
\ started.
.read
{
    LDA voice_low,X
    STA zp_ptr
    LDA voice_high,X
    STA zp_ptr + 1
.next
    MUSIC_BYTE
    CMP #&80
    BCS not_note
    PHA                         \ A note: an interval, -8 to +7, in bits
    AND #SLOTS - 1              \ 6-3, and a slot from the piece's
    TAY
    LDA piece_slots,Y
    STA music_slot
    PLA
    LSR A
    LSR A
    LSR A
    SEC
    SBC #8
    JMP note
.not_note
    CMP #PAN
    BCS not_gap
    AND #7
    STA voice_gap,X
    JMP next
.not_gap
    CMP #DETUNE
    BCS not_pan
    SBC #PAN - 1                \ (carry clear)
    STA voice_control,X
    LDY voice_port,X
    STA CONTROL,Y
    JMP next
.not_pan
    CMP #INSTRUMENT
    BCS not_detune
    SBC #DETUNE - 1             \ (carry clear)
    CMP #8
    BCC detune
    ORA #&F0                    \ (-8 to -1)
.detune
    STA voice_detune,X
    JMP next
.not_detune
    CMP #INSTRUMENT + MAX_INSTRUMENTS
    BCS not_instrument
    SBC #INSTRUMENT - 1         \ (carry clear)
    TAY
    LDA instrument_attacks,Y
    STA voice_attack,X
    LDA instrument_decays,Y
    STA voice_decay,X
    LDA instrument_sustains,Y
    STA voice_sustain,X
    LDA instrument_releases,Y
    STA voice_release,X
    LDA instrument_waves,Y
    STA voice_wave,X
    LDA instrument_stereos,Y
    STA voice_control,X
    LDA instrument_shifts,Y
    STA voice_shift,X
    LDA instrument_vibratos,Y
    STA voice_vibrato,X
    LDA instrument_flags,Y      \ (Planetoid Horizons) its extensions
    STA voice_flags,X
    TYA
    STA voice_inst,X
    LDA #0
    STA voice_pumped,X
    LDY voice_port,X
    LDA voice_wave,X
    STA WAVE_SELECT,Y
    LDA voice_control,X
    STA CONTROL,Y
    JMP next
.not_instrument
    CMP #RETURN
    BNE not_return
    LDA voice_depth,X           \ Back where the pattern was called
    SEC
    SBC #CHANNELS
    STA voice_depth,X
    TXA
    CLC
    ADC voice_depth,X
    TAY
    LDA voice_returns_low,Y
    STA zp_ptr
    LDA voice_returns_high,Y
    STA zp_ptr + 1
    JMP next
.not_return
    CMP #LOOP
    BNE not_loop
    LDA voice_start_low,X
    STA zp_ptr
    LDA voice_start_high,X
    STA zp_ptr + 1
    JMP next
.not_loop
    PHA                         \ The rest have an argument
    MUSIC_BYTE
    STA music_argument
    PLA
    CMP #CALL
    BNE not_call
    TXA                         \ Where to come back to...
    CLC
    ADC voice_depth,X
    TAY
    LDA zp_ptr
    STA voice_returns_low,Y
    LDA zp_ptr + 1
    STA voice_returns_high,Y
    LDA voice_depth,X
    CLC
    ADC #CHANNELS
    STA voice_depth,X
    LDY music_argument          \ ... and the pattern
.*read_pattern_low
    LDA &FFFF,Y                 \ (the piece's table of patterns, by music_init)
    STA zp_ptr
.*read_pattern_high
    LDA &FFFF,Y
    STA zp_ptr + 1
    JMP next
.not_call
    CMP #QUIETER
    BNE not_quieter
    LDA music_argument
    STA voice_quieter,X
    JMP next
.not_quieter
    CMP #PITCH
    BNE not_pitch
    LDA music_argument
    STA voice_pitch,X
    JMP next
.not_pitch
    CMP #NOTE
    BNE timed
    MUSIC_BYTE
    STA music_slot
    LDA music_argument
    JMP note
.timed
    TAY                         \ A REST or a HOLD
    LDA music_argument
    STA voice_steps,X
    LDA #0
    STA voice_release_at,X
    CPY #REST
    BNE kept
    LDA #RELEASE
    STA voice_phase,X
.kept
    JSR keep_place
    CLC
    RTS

    \ A note, A semitones from the last, for music_slot steps
.note
    CLC
    ADC voice_pitch,X
    STA voice_pitch,X
    TAY
    LDA music_slot
    STA voice_steps,X
    LDA voice_gap,X
    STA voice_release_at,X
    JSR keep_place
    LDA pitch_low,Y             \ Its pitch...
    STA voice_freq_low,X
    STA music_unit
    LDA pitch_middle,Y
    STA voice_freq_middle,X
    STA music_unit + 1
    LDA pitch_high,Y
    STA voice_freq_high,X
    STA music_unit + 2
    JSR tune                    \ ... its unit, detuned
    LDA voice_flags,X           \ (Planetoid Horizons) written now, or by the
    AND #FLAG_PITCH OR FLAG_GLIDE OR FLAG_ONESHOT   \ extensions (a pitch
    BEQ plain                   \ envelope's, a glide's), or held (a one-shot's)
    AND #FLAG_ONESHOT
    BEQ written
    LDY voice_port,X            \ Held at &FFFFFF, the wave's last byte (silent),
    LDA #&FF                    \ for the retrigger: the low byte first (its bit
    STA FREQ_LOW,Y              \ 0 the phase-set)
    STA FREQ_MIDDLE,Y
    STA FREQ_HIGH,Y
    BNE written                 \ (always)
.plain
    JSR write_frequency
.written
    LDA voice_vibrato,X
    STA voice_vibrato_count,X
    LDA #0
    STA voice_lfo,X
    LDA #ATTACK
    STA voice_phase,X
    SEC
    RTS
}

\ Voice X's unit, from its frequency (in music_unit too: its top two bytes shifted right a
\ further shift - 8), and its frequency detuned by so many units.
.tune
{
    LDY voice_shift,X
    BEQ unit
.shift
    LSR music_unit + 2
    ROR music_unit + 1
    DEY
    BNE shift
.unit
    LDA music_unit + 1
    STA voice_unit_low,X
    LDA music_unit + 2
    STA voice_unit_high,X
    LDY voice_detune,X
    BEQ tuned
    BMI flat
.sharp
    JSR unit_up
    DEY
    BNE sharp
    BEQ tuned                   \ (always)
.flat
    JSR unit_down
    INY
    BNE flat
.tuned
    RTS
}

\ Voice X's place in its stream, kept for its next events.
.keep_place
{
    LDA zp_ptr
    STA voice_low,X
    LDA zp_ptr + 1
    STA voice_high,X
    RTS
}

\ Raise and lower voice X's frequency by its unit.
.unit_up
{
    CLC
    LDA voice_freq_low,X
    ADC voice_unit_low,X
    STA voice_freq_low,X
    LDA voice_freq_middle,X
    ADC voice_unit_high,X
    STA voice_freq_middle,X
    LDA voice_freq_high,X
    ADC #0
    STA voice_freq_high,X
    RTS
}

.unit_down
{
    SEC
    LDA voice_freq_low,X
    SBC voice_unit_low,X
    STA voice_freq_low,X
    LDA voice_freq_middle,X
    SBC voice_unit_high,X
    STA voice_freq_middle,X
    LDA voice_freq_high,X
    SBC #0
    STA voice_freq_high,X
    RTS
}

\ Write voice X's frequency to its channel, bit 0 clear (set is phase-set).
.write_frequency
{
    LDY voice_port,X
    LDA voice_freq_low,X
    AND #&FE
    STA FREQ_LOW,Y
    LDA voice_freq_middle,X
    STA FREQ_MIDDLE,Y
    LDA voice_freq_high,X
    STA FREQ_HIGH,Y
    RTS
}

\ (Planetoid Horizons) Voice X's instrument's extensions this tick (labs/score/flight-player.md;
\ phgame.m5.sequencer.SequencePlayer.extend, its model): its age (ticks since its note's start,
\ to 255); its wave sequence's stage, the wave written at each change; its pitch, in 1/16
\ semitones of the pitch table, gliding from the voice's last (if it sounded one) over its
\ glide's ticks and moved by its pitch envelope, its frequency written when it changes; and its
\ pump's steps quieter, by the ticks since the beat. music_started is set at a note's start.
.extend
{
    LDA music_started
    BEQ later
    LDA #0                      \ A note's start
    STA voice_age,X
    LDA voice_flags,X
    AND #FLAG_WAVES
    BEQ pitch_started
    LDA #0
    STA voice_stage,X
    JSR wave_stage
.pitch_started
    LDA voice_flags,X
    AND #FLAG_PITCH OR FLAG_GLIDE
    BNE pitched
    JMP pump
.pitched
    JSR target16
    LDA voice_flags,X
    AND #FLAG_GLIDE
    BEQ no_glide
    LDA voice_sounded,X
    BEQ no_glide
    JSR glide_start
    JMP sounded
.no_glide
    LDA music_p16
    STA voice_base_low,X
    LDA music_p16 + 1
    STA voice_base_high,X
    LDA #0
    STA voice_glide_left,X
.sounded
    LDA #1
    STA voice_sounded,X
    JSR enveloped
    JMP write_pitch

.later
    INC voice_age,X             \ Older (to 255)
    BNE aged
    DEC voice_age,X
.aged
    LDA voice_flags,X
    AND #FLAG_WAVES
    BEQ pitch_later
    LDY voice_inst,X
    LDA voice_stage,X           \ (the last stage held)
    CMP instrument_wave_last,Y
    BCS pitch_later
    DEC voice_stage_ticks,X
    BNE pitch_later
    INC voice_stage,X
    JSR wave_stage
.pitch_later
    LDA voice_flags,X
    AND #FLAG_PITCH OR FLAG_GLIDE
    BNE pitched_later
    JMP pump
.pitched_later
    LDA voice_glide_left,X
    BEQ glided
    DEC voice_glide_left,X
    BNE gliding
    JSR target16                \ (arrived)
    LDA music_p16
    STA voice_base_low,X
    LDA music_p16 + 1
    STA voice_base_high,X
    JMP glided
.gliding
    CLC
    LDA voice_base_low,X
    ADC voice_step_low,X
    STA voice_base_low,X
    LDA voice_base_high,X
    ADC voice_step_high,X
    STA voice_base_high,X
.glided
    JSR enveloped
    LDA music_p16               \ Written if it changed
    CMP voice_last_low,X
    BNE write_pitch
    LDA music_p16 + 1
    CMP voice_last_high,X
    BEQ pump
.write_pitch
    LDA music_p16
    STA voice_last_low,X
    LDA music_p16 + 1
    STA voice_last_high,X
    JSR pitch_frequency

.pump
    LDA voice_flags,X
    AND #FLAG_PUMP
    BEQ done
    LDY voice_inst,X
    LDA instrument_pump_l,Y
    STA zp_ptr
    LDA instrument_pump_h,Y
    STA zp_ptr + 1
    LDA music_beat_tick
    CMP instrument_pump_last,Y
    BCC pump_at
    LDA instrument_pump_last,Y
.pump_at
    TAY
    LDA (zp_ptr),Y
    STA voice_pumped,X
.done
    RTS
}

\ Voice X's wave sequence's stage (voice_stage): its wave written, its ticks counted.
.wave_stage
{
    LDY voice_inst,X
    LDA voice_stage,X
    BEQ first
    CMP #1
    BEQ second
    LDA instrument_wave2,Y
    JMP staged
.second
    LDA instrument_wave1,Y
    JMP staged
.first
    LDA instrument_wave0,Y
.staged
    PHA
    AND #&0F
    STA voice_stage_ticks,X
    PLA
    AND #&F0
    STA voice_wave,X
    LDY voice_port,X
    STA WAVE_SELECT,Y
    RTS
}

\ Voice X's note, in 1/16 semitones of the pitch table, into music_p16.
.target16
{
    LDA #0
    STA music_p16 + 1
    LDA voice_pitch,X
    ASL A
    ROL music_p16 + 1
    ASL A
    ROL music_p16 + 1
    ASL A
    ROL music_p16 + 1
    ASL A
    ROL music_p16 + 1
    STA music_p16
    RTS
}

\ A glide from voice X's last pitch (voice_base) to its note (music_p16): its step a tick, the
\ difference times the reciprocal of the glide's ticks, shifted right 8 (rounded towards 0);
\ its ticks left; and its first tick's pitch, a step on.
.glide_start
{
    SEC
    LDA music_p16
    SBC voice_base_low,X
    STA music_delta
    LDA music_p16 + 1
    SBC voice_base_high,X
    STA music_delta + 1
    STA music_sign
    BPL positive
    SEC                         \ (its size)
    LDA #0
    SBC music_delta
    STA music_delta
    LDA #0
    SBC music_delta + 1
    STA music_delta + 1
.positive
    LDY voice_inst,X
    LDA instrument_glide_recip,Y
    STA music_frac
    LDA #0
    STA music_acc
    STA music_acc + 1
    STA music_acc + 2
    LDY #8
.multiply
    ASL music_acc
    ROL music_acc + 1
    ROL music_acc + 2
    ASL music_frac
    BCC no_add
    CLC
    LDA music_acc
    ADC music_delta
    STA music_acc
    LDA music_acc + 1
    ADC music_delta + 1
    STA music_acc + 1
    LDA music_acc + 2
    ADC #0
    STA music_acc + 2
.no_add
    DEY
    BNE multiply
    LDA music_sign              \ (the product shifted right 8, its sign put back)
    BPL stepped
    SEC
    LDA #0
    SBC music_acc + 1
    STA music_acc + 1
    LDA #0
    SBC music_acc + 2
    STA music_acc + 2
.stepped
    LDA music_acc + 1
    STA voice_step_low,X
    LDA music_acc + 2
    STA voice_step_high,X
    LDY voice_inst,X
    LDA instrument_glide,Y
    SEC
    SBC #1
    STA voice_glide_left,X
    CLC
    LDA voice_base_low,X
    ADC voice_step_low,X
    STA voice_base_low,X
    LDA voice_base_high,X
    ADC voice_step_high,X
    STA voice_base_high,X
    RTS
}

\ Voice X's pitch (voice_base) moved by its pitch envelope at its age (the last value held),
\ into music_p16.
.enveloped
{
    LDA voice_base_low,X
    STA music_p16
    LDA voice_base_high,X
    STA music_p16 + 1
    LDA voice_flags,X
    AND #FLAG_PITCH
    BEQ done
    LDY voice_inst,X
    LDA voice_age,X
    CMP instrument_pitch_last,Y
    BCC at
    LDA instrument_pitch_last,Y
.at
    STA music_tmp
    LDA instrument_pitch_low_l,Y
    STA zp_ptr
    LDA instrument_pitch_low_h,Y
    STA zp_ptr + 1
    LDY music_tmp
    LDA (zp_ptr),Y
    CLC
    ADC music_p16
    STA music_p16
    LDY voice_inst,X            \ (LDY, LDA and STA keep the carry)
    LDA instrument_pitch_high_l,Y
    STA zp_ptr
    LDA instrument_pitch_high_h,Y
    STA zp_ptr + 1
    LDY music_tmp
    LDA (zp_ptr),Y
    ADC music_p16 + 1
    STA music_p16 + 1
.done
    RTS
}

\ Voice X's frequency at music_p16 (1/16 semitones of the pitch table: its note's, and between
\ it and the next, the difference times the sixteenths shifted right 4), tuned and written.
.pitch_frequency
{
    LDA music_p16
    AND #15
    STA music_frac
    LDA music_p16
    LSR A
    LSR A
    LSR A
    LSR A
    STA music_tmp
    LDA music_p16 + 1
    ASL A
    ASL A
    ASL A
    ASL A
    ORA music_tmp
    TAY
    LDA pitch_low,Y
    STA voice_freq_low,X
    LDA pitch_middle,Y
    STA voice_freq_middle,X
    LDA pitch_high,Y
    STA voice_freq_high,X
    LDA music_frac
    BNE between
    JMP found
.between
    SEC                         \ The difference to the next
    LDA pitch_low + 1,Y
    SBC pitch_low,Y
    STA music_delta
    LDA pitch_middle + 1,Y
    SBC pitch_middle,Y
    STA music_delta + 1
    LDA pitch_high + 1,Y
    SBC pitch_high,Y
    STA music_delta + 2
    LDA #0
    STA music_acc
    STA music_acc + 1
    STA music_acc + 2
    LDA music_frac              \ (its four bits at the top)
    ASL A
    ASL A
    ASL A
    ASL A
    STA music_frac
    LDY #4
.multiply
    ASL music_acc
    ROL music_acc + 1
    ROL music_acc + 2
    ASL music_frac
    BCC no_add
    CLC
    LDA music_acc
    ADC music_delta
    STA music_acc
    LDA music_acc + 1
    ADC music_delta + 1
    STA music_acc + 1
    LDA music_acc + 2
    ADC music_delta + 2
    STA music_acc + 2
.no_add
    DEY
    BNE multiply
    LDY #4
.sixteenths
    LSR music_acc + 2
    ROR music_acc + 1
    ROR music_acc
    DEY
    BNE sixteenths
    CLC
    LDA voice_freq_low,X
    ADC music_acc
    STA voice_freq_low,X
    LDA voice_freq_middle,X
    ADC music_acc + 1
    STA voice_freq_middle,X
    LDA voice_freq_high,X
    ADC music_acc + 2
    STA voice_freq_high,X
.found
    LDA voice_freq_low,X
    STA music_unit
    LDA voice_freq_middle,X
    STA music_unit + 1
    LDA voice_freq_high,X
    STA music_unit + 2
    JSR tune
    JMP write_frequency
}

\ The triangle's steps: up (1) or down (0), into each of its eight ticks.
.vibrato_up
    EQUB 1, 1, 1, 0, 0, 0, 0, 1

INCLUDE "m5_tables.asm"                \ (generated: phgame.m5.bank)

\ A piece's table is copied here (stratagem.sequencer.piece_source).
.piece_table
.voice_count        SKIP 1
.voice_start_low    SKIP MAX_VOICES
.voice_start_high   SKIP MAX_VOICES
.conductor_start    SKIP 2
.piece_tempo        SKIP 2      \ Steps a tick, in 65536ths
.piece_slots        SKIP SLOTS  \ Its notes' commonest lengths, in steps
.voice_layer        SKIP MAX_VOICES \ (Planetoid Horizons) Each voice's layer (0: always)
.piece_table_end

.music_keep_pitch   EQUB 0      \ (Planetoid Horizons) set: music_play keeps the frequencies
.layer_quieter      EQUB 0, 0, 0, 0 \ (Planetoid Horizons) Each layer's steps quieter (0: none)
.voice_port         EQUB 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15
                                \ (Planetoid Horizons) Each channel's registers' column: its
                                \ own, or + &80 (the alternate bank's) while the game borrows it
.voice_wave         SKIP MAX_VOICES \ (Planetoid Horizons) its wave and control, as last set
.voice_control      SKIP MAX_VOICES

.music_state                    \ What a tick changes
\ The clock and the conductor
.music_clock        SKIP 2      \ The fraction of a step
.music_stepped      SKIP 1      \ 1 if this tick is a step
.conductor_low      SKIP 1      \ Its next event
.conductor_high     SKIP 1
.conductor_steps    SKIP 1      \ Steps left of its wait
.music_level        SKIP 2      \ Steps quieter for every voice (8.8, signed)
.music_slope        SKIP 2      \ Added to it a step
\ Each voice's state
.voice_low          SKIP MAX_VOICES \ Its next event
.voice_high         SKIP MAX_VOICES
.voice_steps        SKIP MAX_VOICES \ Steps left of the current one
.voice_release_at   SKIP MAX_VOICES \ Release the note with this many left (0: none)
.voice_gap          SKIP MAX_VOICES \ Its notes' gap, in steps
.voice_pitch        SKIP MAX_VOICES \ Its last note, in the pitch table
.voice_depth        SKIP MAX_VOICES \ Its patterns called, times CHANNELS
.voice_level        SKIP MAX_VOICES \ The envelope's
.voice_phase        SKIP MAX_VOICES
.voice_quieter      SKIP MAX_VOICES \ Steps below the envelope (signed)
.voice_attack       SKIP MAX_VOICES \ Its instrument's envelope
.voice_decay        SKIP MAX_VOICES
.voice_sustain      SKIP MAX_VOICES
.voice_release      SKIP MAX_VOICES
.voice_shift        SKIP MAX_VOICES \ Its unit's: the pitch shifted right 8 and this far
.voice_vibrato      SKIP MAX_VOICES \ Ticks into a note to vibrato, or 0: none
.voice_detune       SKIP MAX_VOICES \ Units (signed)
.voice_freq_low     SKIP MAX_VOICES \ Its frequency
.voice_freq_middle  SKIP MAX_VOICES
.voice_freq_high    SKIP MAX_VOICES
.voice_unit_low     SKIP MAX_VOICES \ Its unit, for detuning and vibrato
.voice_unit_high    SKIP MAX_VOICES
.voice_vibrato_count SKIP MAX_VOICES \ Ticks before vibrato
.voice_lfo          SKIP MAX_VOICES \ The vibrato's tick, 0-7
.voice_returns_low  SKIP MAX_DEPTH * MAX_VOICES \ Where each call came from,
.voice_returns_high SKIP MAX_DEPTH * MAX_VOICES \ a row of voices a depth
.music_argument     SKIP 1
.music_slot         SKIP 1
.music_unit         SKIP 3
\ (Planetoid Horizons) The extensions' (labs/score/flight-player.md)
.voice_flags        SKIP MAX_VOICES \ Its instrument's extensions (FLAG_*)
.voice_inst         SKIP MAX_VOICES \ Its instrument's number
.voice_age          SKIP MAX_VOICES \ Ticks since its note's start (to 255)
.voice_stage        SKIP MAX_VOICES \ Its wave sequence's stage
.voice_stage_ticks  SKIP MAX_VOICES \ and ticks left of it
.voice_base_low     SKIP MAX_VOICES \ Its pitch, 1/16 semitones of the table (gliding)
.voice_base_high    SKIP MAX_VOICES
.voice_last_low     SKIP MAX_VOICES \ The pitch last written (with its envelope's)
.voice_last_high    SKIP MAX_VOICES
.voice_step_low     SKIP MAX_VOICES \ Its glide's step a tick
.voice_step_high    SKIP MAX_VOICES
.voice_glide_left   SKIP MAX_VOICES \ Ticks left of its glide
.voice_sounded      SKIP MAX_VOICES \ 1 once it played a note (so the next glides)
.voice_pumped       SKIP MAX_VOICES \ Steps quieter, its pump's, this tick
.music_beat_steps   SKIP 1      \ Steps into the pump's beat
.music_beat_tick    SKIP 1      \ Ticks since it (to 255)
.music_started      SKIP 1      \ 1 if the voice's note started this tick
.music_p16          SKIP 2      \ A pitch, 1/16 semitones of the table
.music_delta        SKIP 3
.music_acc          SKIP 3
.music_frac         SKIP 1
.music_sign         SKIP 1
.music_tmp          SKIP 1
.music_state_end
