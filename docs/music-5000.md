# A Music 5000 score

Status, 25 November 2026, after the user played it: the Music 5000 plays the title's piece
(while the game loads and between games) and the battle's (in space, undisturbed); in flight no
music (the user: distracting, too melancholy), the board the effects': the motherships' throb,
and (to come) the carrier whine. The in-game piece, its sections and attack layer, and the catch
and rescue stingers (Planetoid's own SN sounds for those are iconic) are gone from the game; the
player and bank keep layers, the fast tempo, sections and stingers, tested on synthetic pieces.

Planetoid Horizons will play a score on the Hybrid Music 5000 (sold by Acorn as the
Music 500), a 16-channel wavetable synthesiser on the 1 MHz bus. The SN76489 keeps
Acornsoft Planetoid's sound effects exactly as now. The user's Stratagem was, we think,
the first BBC Micro game with a Music 5000 score; this would be the second.

Sources:
- the beebium-music-5000 agent (Beebium's emulation: beebium docs/music-5000.md and
  docs/music5000/hardware-model.md);
- the statagem-developer agent (Stratagem's format and player: ~/Code/stratagem,
  docs/music-5000.md, tools/stratagem/sequencer.py, music5000.py, asm/music5000.asm,
  MIT, Copyright (c) 2026 Robert Smallshire);
- the planetoid-horizons-score agent (the composer; musical direction is theirs and
  the user's).

## The board

- **Paging:** write a page to &FCFF, then write &FD00-&FDFF. The board answers to pages
  &30-&3F (2 KiB of RAM, 256 bytes a page; bit 0 of the page is ignored). &FCFF is
  write-only. **Never read it**, not even by a read-modify-write: on real hardware a read
  loads it from the floating bus and deselects the board. Beebium doesn't model that, so
  only review catches it. The MOS keeps a copy at &EE: write &EE, then &FCFF.
- **Write-only:** the board never drives the bus. It can't be read back and can't be
  detected (see Fallback).
- **Waves:** 14 tables of 128 bytes at RAM &000-&6FF. Each sample is a sign bit (set:
  positive) and a 7-bit log magnitude (chord in bits 6-4, step in bits 3-0; the DAC law
  is 2^C (2S + 33) - 33). Waves should start at a zero crossing.
- **Registers:** page &3E, &FD00 + row + channel, for 16 channels:
  - +&00/&10/&20: the frequency, low/middle/high (a 24-bit phase increment, about 358 a
    hertz). Bit 0 of the low byte must be 0; set, it means phase-set.
  - +&50: the wave, in the upper nibble.
  - +&60: the amplitude (log, &80 full, 0 silent, 16 steps about 6 dB).
  - +&70: control. Bit 5 modulate (we leave it clear: 16 plain channels); bits 3-0 the
    stereo position (seven distinct; 13 is centre).
- **Timing:** the DSP rereads every register every sample (46875 Hz). Frequency changes
  are immediate and phase-continuous, so vibrato and slides don't click. An amplitude
  takes effect only at the channel's next wave wrap, so it doesn't click but lags by up
  to a period. A channel at frequency 0 never wraps, so its amplitude never changes:
  silence a voice by writing amplitude 0 while it is still running.
- **1 MHz bus:** writes need about 2.4 us apart. Ordinary STA code is about 3 us apart,
  which is fine. Each write costs about 11-15 cycles with the bus stretch.
- **Master:** ACCCON bit 5 (IFJ) must stay clear, or &FC00-&FDFF goes to the cartridge
  bus. Our ACCCON writes only touch bits 0 and 2, so it stays as the MOS left it.
- **Initialisation:** a real board powers up random, and BREAK clears only the normal
  register bank. So at start: clear all 2 KiB, write the waves, then set every channel
  running (a non-zero frequency) at amplitude 0.
- **Level:** one channel at full amplitude is about 1/16 of the board's full scale.
  Keep a full score's amplitudes around &70-&78 for headroom. Low notes are thin on small
  speakers; Stratagem loudens and doubles its bass.

## The format and player: Stratagem's, reused

The score format, encoder, player model and 6502 player come from Stratagem, kept under
its MIT notice and credited. In outline:

- **A musical clock:** each piece has steps (e.g. 30 a quarter, so triplets and
  quintuplets are exact) and a tempo in steps a tick (a 16-bit fraction, added each tick;
  a carry is a step). Repeats encode as the same bytes at any tempo.
- **A byte stream per voice:**
  - a note is an interval from the voice's last pitch and one of the piece's 8 commonest
    lengths; a short rest after a note folds into it as its gap (MML's q);
  - commands set the gap, pan, detune, instrument and quieter (a per-voice level), and
    give rests, holds, long intervals and absolute pitches;
  - patterns are called with a return; a stream ends or loops.
- **A conductor stream** sets the piece's level and slope, so fades and swells are a few
  straight lines.
- **Patterns:** Re-Pair compression over all the voices' tokens, nesting at most 4 deep.
  Since notes are intervals, a transposed phrase is the same bytes. Stratagem's 40-bar,
  16-voice overture is 1.7 KB.
- **Instruments:** up to 32, on the 14 static waves (each a sum of harmonics, encoded
  once at start). An instrument is a wave, an amplitude envelope in software (attack,
  decay, sustain, release, in amplitude steps a tick), a stereo position, a delayed
  vibrato, and a pitch unit for detune and vibrato. Amplitude is written every tick for
  every voice; that's kept, because writing only changes risks clicks.
- **Limits:** 16 voices, 32 instruments, 14 waves, 96 pitches from C1.

## In Planetoid Horizons

- **Source:** the composer writes MML-style text per voice, in named tracker-style
  patterns with an order list and a loop point, kept in the repo. A Python compiler
  turns each voice straight into Stratagem's per-voice events (the composer's voice
  assignments kept; Stratagem's allocator not used), pads the voices to one length,
  and encodes them. Nothing generated is hand-edited.
- **Where it runs:** the 6502 host, in sideways RAM bank 6 (the sprites take 4 and 5),
  50 times a second from the vsync event (EVNTV). Tempo is therefore steady whatever the
  frame rate. Our host waits for a flip by polling the MOS's vsync count at &0240, not
  OSBYTE 19, so the event can tick directly (Stratagem had to defer its tick).
- **Interrupt safety:** the tick can land mid-draw, when shadow RAM is selected and a
  sprite bank is paged in at &8000. So:
  - the player's variables, score and pointers live in its bank or below &3000, never
    in &3000-&7FFF;
  - the handler saves &F4 (the ROMSEL copy), selects bank 6 (&F4, then &FE30), ticks, and
    puts both back;
  - it saves &EE on entry and on exit writes it back to both &EE and &FCFF.
- **Cost:** about 2,500 cycles a tick on average with 16 voices, about 7,500 at worst,
  and about 13,800 on the tick where a piece loops. Over a 12.5 fps frame (4 vsyncs,
  about 160,000 cycles) that is about 6%, with interrupts off while it runs. Fewer voices
  cost proportionally less.
- **Cues:** the ARM knows the game's state, so it chooses the cues and sends them to the
  host in the frame stream, alongside the SN sounds. What the player must do (the
  composer's list):
  1. start and stop a cue by number, cutting or fading out (the conductor's level);
  2. stingers (wave completed, extra life, planet lost, game over) that either take over
     or play over a looping bed, on channels the bed leaves free;
  3. a duck level and voice mask the game can set, to thin the music while the SN
     effects are busy (or keep the music to the screens between play);
  4. a loop point within a cue, and an end the host can poll (e.g. to pace the tally's
     bonus count).
- **Fallback:** the board can't be detected, and writes to an absent board are harmless.
  A setting turns the score on or off (on by default); the SN effects are unaffected.

## Testing

- **The player against its model:** the 6502 player runs in py65 (a game dependency
  already) against Stratagem's exact Python model, comparing every register write, tick
  by tick, through each cue and into its loop.
- **On the target:** the emulator preset gains `{"name": "hybrid-music-5000"}` beside the
  ARM coprocessor (beebium-aes has the board; it attaches to the Master's 1 MHz bus).
  Beebium streams the board's audio over gRPC (AudioService, field 2), so a disc test can
  check that the score sounds: pitch, level and balance.
- **For the composer:** an offline renderer (Stratagem's m5_synth.py: the model's
  register writes to WAV, its filter fitted to Beebium's) to audition cues without the
  emulator.
- What tests can't catch, so review must: a read of &FCFF, and initialisation that only
  works because Beebium starts the board at zero.

## As built

- **Files:** phgame.m5 (music5000.py, sequencer.py: Stratagem's, MIT; score.py: the compiler,
  the composer's sketch parser lifted; bank.py: the bank), host/music5000.asm (the player,
  Stratagem's), host/music.asm (the install and the vsync handler, in HFRAME).
- **The score is pinned** in game/data/score (orchestra.m5, title.m5, ingame.m5, battle.m5),
  copied from the composer's labs/score at a commit and updated deliberately, so the composer's
  work in progress never breaks the build.
- **Pieces of parts:** a loop point partway is an intro, played once, then a body, looped; the
  bank starts a part's following one as it ends, the channels' frequencies kept.
- **The load:** the loader *SRLOADs MUSIC (bank 6) first, then the sprites (banks 4 and 5), so
  no tick ever pages a bank under an *SRLOAD; *RUN HFRAME then starts the title (if the bank's
  mark, "M5PH" at &800C, is there) and hooks the vsync event; the ARM's program loads under it.
  (Since 2026-11-26 the banks load in chunks, and the loader itself starts the title as soon as
  the music's bank is in, HFRAME taking the ticks over: see the "As built" entry below.)
  The tick misses no vsync through the load (50 a second of emulated time).
- **Borrowed zero page:** the player's four bytes at &50 are saved and put back at the install
  and at every tick, as are ROMSEL (and &F4) and JIM's page (and &EE). Left changed, the Tube's
  host code, loading and starting the ARM's program, failed: the ARM never started and the
  title filled with linefeeds.
- **Keys:** 1 the sound on or off (all of it), 2 the music (heard only while the sound is on);
  off, the board is silenced once and the player not ticked.
- **The game:** the title's music stops as a game starts, and starts again on the screens
  between games (session.asm: music_request).
- **Tests:** tests/test_music5000.py (py65: the player as its model, register for register,
  every tick, Stratagem's test pieces and the composed title through its join and loop);
  tests/test_loader.py (the emulator, the preset fitting a Music 5000: the title's music sounds
  on both sides while the ARM's program still loads, and no tick is lost).
- **The in-game music follows the action.** The ARM decides (game_ref.music_frame, arm/game.s):
  an encounter is a raider, a foe, a mine or a bullet within SMART_RANGE of the flying ship (what
  a smart bomb would take), or a baiter or a swarmer anywhere (a raider carrying a human far off
  is not: the user); it holds the attack ENCOUNTER_HOLD frames (4 s) from the last. Each frame's
  tail carries the music's state (a MUSIC pseudo-line, game_ref.music_byte: the in-game piece or,
  from the planet lost, the battle's; the attack bit while held); the host asks for the piece if it
  changed, and sets the attack layer on and the tempo x1.5 while the bit is set: the layer fades in
  in 4 ticks and out over 273, the tempo changes at once.
- **Sections and stingers** (the score at 4f733cd). The in-game piece is five sections (drift, tune,
  descent, orbit, quiet), each its own played-once part; one over, the bank starts another of them
  at random (rng = 5 rng + 1, its top four bits; never the same twice running). A human caught or
  brought home by the ship (not one landing by itself: game_ref.music_byte's MUSIC_CATCH,
  MUSIC_RESCUE, this frame's) asks the host for a stinger: the bank fades the music out over 3
  ticks (43 steps quieter a tick), then plays it at its own tempo (never x1.5); a rescue during
  the catch cuts it; at a stinger's end, a random section of the in-game piece from its top.
  phgame.m5.bank.BankModel is the bank in Python; the tests hold the 6502 to it, register for
  register, through sections, attacks and stingers.
- **The motherships' throb** (the score at bd34713: the in-game piece 15 voices, channel 16 the
  game's). The ARM gives each frame the nearest present mothership's closeness, 0 (1.5 R or
  farther) to 63 (0.5 R or nearer), smoothstepped (game_ref.near_of, arm/game.s near_frame; the
  MUSIC line's x1; 0 from the planet lost). The bank drives channel 16 from it each tick after
  the player's (the composer's throb3: moan, 55 Hz rising a fifth, its level 84 to 128 less a
  tremolo of 1 to 6 Hz, 22 steps deep; tables of 64 by closeness, phgame.m5.bank.throb_tables),
  ducks the music 64 c^2 steps (24 c^2 dB), and from 60% close borrows driveH's channel (+4 cents,
  pan 11) and alarm's (an octave down, pan 15). A borrowed channel's voice plays on into the
  alternate register bank (each channel's writes through its port, voice_port: its own column, or
  + &80), unheard without modulation; given back, its voice's wave, pan and pitch are written
  again. The closeness 1.5 R and 0.5 R are a first guess, to tune by ear.
- **Flight is the effects'** (after play). Piece 1 is no music (score.silence: one voice resting,
  looped, so the bank ticks on); the throb has channels 16, 14 and 15 of its own (bank.Throb
  dedicated: no borrowing, no duck; the extra two silent below 60% close). The ARM sends only
  the piece (flight's or, from the planet lost, the battle's) and the closeness; the encounter
  hold and the stinger flags are gone. No throb in space (the user): the battle's music at full.
- **The carrier whine** (the composer's whine, at 90197e5). The ARM gives each frame the nearest
  raider carrying a human (game_ref.whine_of, arm/game.s whine_frame; a WHINE pseudo-line, 251:
  its closeness, 0 at 1.0 R to 63 at 0.25 R, smoothstepped; its height, 0 at 1 R to 63 at a dock;
  its side, 0 left to 6 right, by thresholds on the sine of its bearing, no divide); none, or in
  space, zeros. The host copies them into the bank (&8013-&8015) before each tick; the bank drives
  channels 12 and 13: two sines a tritone apart, C5 rising a fourth with its height, panned to its
  side, 80 to 120 with its closeness less a 7 Hz tremolo (bank.Whine, whine_tables). A carrier
  shot, its human dropped or its mothership reached: no carrier, silent at the next wave cycle.
  Flight's channels: the whine's 12-13, the throb's 14-16. 1.0 R and 0.25 R are to tune by ear.
- **The longer title** (the score at 19a421d, title.m5 only). 82 bars at 100 bpm, about 3.3
  minutes: theme, climb, chorus, breakdown, build, everything a tone up with a second chorus, and
  back to E minor; it loops to entry 2, so the 2-bar intro plays once. 2679 bytes encoded (697
  before). No new notation: the order's transposed combined entries (C,M2+2) transpose every
  pattern in the entry, the sketch's and the game's parsers giving the same notes.
- **The title from the loader** (2026-11-26). *SRLOAD was the wait: about 1.1 KB/s, three banks
  before HFRAME, so the title began some 35 s after the picture. The banks now come in chunks
  (*LOAD to &0E00, copied in by the loader), the music's first; the loader then starts the title
  (m5_start) and ticks it from a vsync handler of its own, and HFRAME's music_install, finding
  the bank's host bytes set (&8016: playing, EVNTV as it was), takes the event over without a
  restart. The first tick is now 1.7 s after the picture.
- **Flight's music in bank 7** (2026-11-26; docs/decisions.md). The composer's flight piece, on
  its own orchestra and waves, from a second bank, with the player's extensions (wave sequences,
  pitch envelopes, glide, a beat-synced pump, one-shot drums: game/data/score/flight-player.md).
  The throb and the whine are retired. The retrigger writes the frequency low, high, then
  middle: the spec's low, middle, high lost alternate hits.
- **Flight twice as long** (the score at 445695e, flight.m5 only): 144 bars, the body 136 (about
  four minutes), 2,615 bytes encoded; its first tom. Bank 7 9.8 KB, 6.6 KB free.

* **2026-11-27, the title faded out as a game starts** (issue #2): a bank entry, m5_fade
  (&8019), makes every layer FADE_STEP (3) steps quieter each tick, more and more, until a
  piece is started (silent after 43 ticks, 0.86 s); host/music.asm's MUSIC_FADE request calls
  it, and session.asm's start_game asks for it and waits FADE_VSYNCS (1 s) before MODE 2, then
  stops the music as before. BankModel.fade is its model (test_the_fade_as_its_model).
