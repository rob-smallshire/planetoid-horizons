# The flight piece: what the player needs

The flight piece (`flight.m5`, on its own orchestra `orchestra-flight.m5`) is
for a second music bank, bank 7, with its own 14 waves written to the board
when flight starts. It uses all 16 channels; the throb and the carrier whine
are retired. It loops to its second order entry, as the title does.

The reference is `m5x.py` (`Voice.tick`, `Board.set`) and `m5flight.py`.
They model the extensions in floating point at 50 Hz ticks. The player should
keep its own pitch table, envelope, vibrato and conductor exactly as now, and
add the extensions below in its own units. Register parity with m5x isn't
needed; matching it by ear is.

## Waves

`wave NAME: bytes <256 hex digits>` is the 128 bytes as the board holds
them. `fit.py orchestra` writes all 14 waves in this form.

## Instruments: the new keys

All the new keys are optional, and an instrument without them plays as now.
Ages count ticks from the note's start: tick 0 is the note-on tick.

- **`waves=w0:t0,w1:t1,w2`**: a wave sequence. Play w0 for t0 ticks, then w1
  for t1 ticks, then w2 for good. `wave=` names the first. Write WAVE_SELECT
  at each change of stage. There are at most 3 stages, so each stage packs
  into a byte, with the wave and the tick count a nibble each.
- **`pitch=a,b,c,...`**: a pitch envelope, one value a tick from the note's
  start, with the last value held. Each value is an offset from the note in
  1/16 semitones and may be negative.
  - Suggested implementation: pitch-table index n plus (offset >> 4), with the
    fraction (offset & 15) interpolated as `P[i] + ((P[i+1] - P[i]) * frac >> 4)`.
  - Write the frequency every tick that the value changes.
  - The noise instruments use the per-tick form for jitter: 16 values, then
    the last held.
- **`pitch=v0@t0,v1@t1`**: the same envelope given as breakpoints, with
  straight lines between them and the last value held. Only the riser uses
  this: `0@0,768@180`, four octaves up over 180 ticks.
- **`glide=N`**: portamento. A new note slides from the voice's last sounding
  pitch to its own over N ticks, linearly in 1/16 semitones, and arrives on
  tick N-1. It glides even after a rest; only a voice's first note doesn't. Only
  the lead uses it, with N=2.
- **`pump=a,b,c,...`**: amplitude steps subtracted from the envelope's level,
  indexed by the ticks since the last beat, with the last value held. The
  beat is every 12 steps at the piece's 12 steps a quarter: reset the index
  whenever the step count crosses a multiple of 12. The pad and the lead use
  it, as a sidechain duck under the kick.
- **`oneshot=S`**: a drum drawn whole into its wave and played once, with no
  envelope.
  - At note-on, play the wave at `2^((note - 60) / 12) / S` Hz, so one pass
    lasts S seconds at c4. The score plays these at c4.
  - Use the note's level: FULL less the note's quieter, less the conductor's.
  - Then, a sample or more later in the same tick, write amplitude 0, so
    the pass's end latches silence.
  - The board's retrigger, which beebium-music-5000 checked against its model
    of the board traced from the schematic:
    1. with the frequency already at &FFFFFF (the phase held), write the
       amplitude;
    2. write the frequency's **low byte first** (bit 0 clear), then the
       **high**, then the middle. With low and high in, the frequency is at
       least &00FF00, so from the hold the next sample always wraps to the
       wave's start with the hit's level latched. (Middle before high, a
       sample falling between leaves the phase near the top, several samples
       from wrapping: the amplitude 0 then latches first and the hit is lost,
       every other hat in Beebium.)
    3. wait at least one sample (about 60 cycles), then write amplitude 0.
       Every wrap latches the pending amplitude: a 0 landing before the
       first wrap after the release would silence the hit.

    Writing the low byte last misfires about one hit in three. Between hits,
    leave the frequency at &FFFFFF. Byte 127 of every drum wave is silent,
    because the hold plays it.
  - The drums using it: `snarehit` (85 ms), `claphit` (60 ms) and `hathit`
    (25 ms).

## The score

- 16 voices, all with existing notation. `tail=clap(+12 >1 @tail)` is a
  doubled voice with a delay and an instrument of its own, as in the title.
- Every order entry is an existing kind (`B+2`, `C,L+2`).
- `sustain=` values with a decimal point, such as `-34.2` dB, appear now.
- Encoded size: 1,655 bytes of notes as the sequencer packs them, plus about
  100 bytes of instrument tables.
- `m5flight.py flight` renders the reference, and `--bars 33-40` renders a
  span.

## Not used

The modulate bit and the SN76489 are not used. The flight piece is the board's
alone.
