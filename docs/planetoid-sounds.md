# Planetoid's sounds

Acornsoft Planetoid's sounds, from the disassemblies (`~/Code/planetoid-disasm`:
`planet2.asm` `playsound`, `2ba0.asm` &2C88-&2CEB; `~/Code/planet/planet1.1.txt`, the BASIC
loader), and how the game plays them.

## How Planetoid makes them

**Envelopes.** The loader defines four before the game runs (lines 200-500):

```
ENVELOPE 1, 4,  -4,  -1,  -1,  20,  20,  20,   1, 0, 0,   0,   1,   1
ENVELOPE 2, 1,   2,   2,   2,  20,  20,  20,   1, 0, 0,   0,   1,   1
ENVELOPE 3, 1,   3,   2,  -2,   6,   6,   6, 100, 0, 0,  -5, 100,   0
ENVELOPE 4, 1, -15, -15, -15, 240, 240, 240,  20, 0, 0, -20, 126, 126
```

The game adds a fifth, for its own sound 20 (the clunk, below):

```
ENVELOPE 5, 1,   0,   0,   0,   0,   0,   0, 126, -6, 0,  -6, 126,   0
```

**Voices.** Five tables of twenty entries (`HoldSync`, `FlushChan`, `AmplEnvel`, `Pitch`,
`Duration`) each describe a `SOUND` voice. `playsound(n)` plays voice n and the next
`HoldSync[n]` voices after it: each by OSWORD 7, its channel word `HoldSync[x] << 8 |
FlushChan[x]` (flush set; synchronised with that many others), its amplitude (negative) or
envelope number, pitch and duration, every byte sign-extended to a word (`ins_param`: so a
pitch of 230, or a duration of 255, gets &FF as its high byte).

| Voice | Synced | Channel | Amplitude / envelope | Pitch | Duration |
|---|---|---|---|---|---|
| 0, 1, 2 | 2 | 1, 2, 3 | -10 | 0 | 50 |
| 3 | 0 | 0 (noise) | 0 | 0 | 0 |
| 4, 5 | 1 | 1; 0 | envelope 1; -12 | 230; 7 | 255; 30 |
| 6, 7 | 1 | 1; 0 | envelope 2; -10 | 100; 7 | 255; 12 |
| 8, 9 | 1 | 1; 0 | envelope 1; -10 | 255; 7 | 255; 2 |
| 10, 11 | 1 | 1; 0 | envelope 1; -15 | 180; 7 | 255; 17 |
| 12, 13 | 1 | 1; 0 | envelope 1; -15 | 130; 7 | 255; 40 |
| 14 | 0 | 2 | envelope 3 | 50 | 8 |
| 15 | 0 | 2 | envelope 3 | 20 | 8 |
| 16, 17 | 1 | 1; 0 | envelope 1; -15 | 255; 3 | 255; 60 |
| 18 | 0 | 3 | envelope 4 | 0 | 35 |
| 19 | 0 | 2 | envelope 3 | 170 | 8 |
| 20, 21 (ours) | 1 | 1; 2 | envelope 5 | 103; 130 | 5; 5 |

## The sounds and when Planetoid plays them

| Sound | Planetoid | In the game (`game_ref.SND_*`) |
|---|---|---|
| 0 | the game starts (`planetoid`) | the game's first frame |
| 3 | the laser hits a unit (`hitfound`): the noise channel silenced | a raider or other enemy destroyed (with 10); a mothership hit in space |
| 4 | the laser fires (`fire_laser`) | a beam fired |
| 6 | a unit warps in (`anim_warp`) | a raider (or escort) launched from a mothership; a mothership warping in or out, or to its station ahead of the ship as the planet is lost |
| 8 | an enemy shoots (`shootchance`) | a raider (from level 2), swarmer, baiter or escort fires |
| 10 | a unit destroyed (`kill_unit`) | a raider or other enemy destroyed; a human dying on landing; a mothership destroyed (with 12) |
| 12 | the ship destroyed (`do_death`, as the shrapnel bursts) | the same: the shrapnel's first frame; the planetoid breaking up; a mothership destroyed in space |
| 14 | a falling human caught (`collision`) | a human caught by the tractor beam |
| 15 | a human landing safely, or set down (`landsafe`, `rescued`) | the same |
| 16 | a mutant, now and then (20/256 a tick) | the motherships' great beams (the user's choice): every 0.64 s (8 frames) while they fire |
| 18 | an extra life and smart bomb (`reward`) | an extra life (every 10,000) |
| 19 | a swarmer, now and then (15/256 a tick) | the same, while any swarmer is about (15/256 a tick, once a frame however many) |
| 20 | (none: ours) | a mothership's hull hit by the laser, away from its weak spot: a dull clunk, like a cowbell |

**Sound 20, the clunk** (not Planetoid's; the prototype's Web Audio stand-in: two square waves,
540 and 800 Hz, falling to nothing in 0.25 s). Voices 20 and 21, played together (synchronised,
flushed): square tones on channels 1 and 2 at pitches 103 and 130, envelope 5, 0.25 s
(duration 5). The OS's pitch rises 4 a semitone, A (440 Hz) at 89, so 103 is nominally 538 Hz
and 130 is 796 Hz; the SN76489 (4 MHz) makes a tone of 4,000,000 / (32 N) Hz from its 10-bit
period N, about 232 and 157 here (the OS's own rounding of the period may move them by about
a quarter of a semitone). Envelope 5: amplitude straight to 126 (the attack 126 a step, a step
a centisecond), then down 6 a centisecond to 0 (the decay's level), silent after 0.21 s; no
pitch change. Each parameter is sign-extended to a word as Planetoid's own are (so 130's high
byte is &FF; the OS takes the pitch's low byte). The tests (test_sound) run the host's code in
py65 and check what it asks the OS for.

## In the game

The ARM sets a bit of the game's `G_SOUNDS` for each sound its frame's events make
(game.s's `sound` macro; game_ref's `g.sounds`), cleared each frame, and sends them after
the palette's settings as pseudo-lines (x0 253, the sound's number: humans.s
`palette_lines`, objects_ref `sound_lines`), lowest number first. The host (host/sound.asm)
defines Planetoid's four envelopes when the frames begin, and plays each sound from
Planetoid's tables exactly as `playsound` does.
