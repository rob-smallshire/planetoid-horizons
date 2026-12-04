# Design decisions

A log of decisions taken, newest first, with the evidence behind them.

## 2026-12-04: the levels keep getting harder past 9

* **The user's direction**: a fourth mothership, the ramp of raiders continued, more bombers;
  frame time matters little this far in, and a mothership's break-up is transient. Level 9 was the
  last with its own plan; now level 16 is (NPLANS).
* **From level 9**: four motherships; raiders 2 more a level (24 to 38); bullets 0.03 R/s faster a
  level (0.33 to 0.54); a bomber more a level (6, to 10 from level 13). Levels 1-8 are as they were.
* **More at once** (BUSY_FROM): simulated undefended with six raiders about at most, 36 raiders
  were at that limit 81% of the time, so more would only make a level longer. From level 9 up to 8
  are about, and 24 foes rather than 16, so that the bombers don't crowd out the pods' swarmers.
* **Mines a hazard** (the user: the world is far sparser than Planetoid's, being 3D): up to 64, not
  3, laid at Planetoid's rate, not a quarter of it, and hanging longer each level (12 s at level 3,
  6 s more a level, to 90 s: Plan.mine_life). Simulated on the demo route with no bomber shot, live
  mines average 4 at level 3, 15 at 6, 25 at 9, 48 at 16. The sprite list, which mines join last,
  never filled (27 of 62), so none is there unseen. The game frame: 17.25 ms at most.
* **The fourth station** is opposite the sum of the prototype's three, which are all to one side of
  the planetoid. In the geometry's data, not the prototype's (labs cli._game_starts).
* **Frame time**: the game frame at most 17.0 ms (level 14); four wrecks at once 14.8 ms.

## 2026-11-28: a third attract screen, the enemies

* **Issue #13** (phgame.enemies, host/session.asm show_enemies): between the Hall of Fame and the
  keys, every 16 s in turn, a MODE 2 screen in the game's 3 x 5 font: THE ENEMY, each enemy's
  sprite (the game's own; the mothership as its octahedron), name and Planetoid's score (raider
  150, bomber 250, pod 1000, swarmer 250, baiter 150, mothership 2000), HUMANS SAVED 500, and
  PRESS SPACE TO PLAY. The idea of a scoring table is Defender's attract mode; the layout and art
  are the game's.
* **Rendered offline**, packed (zero runs and runs of any byte: 20 KB to about 2.7 KB) and put
  with its unpacker (about 80 bytes of 6502) in sideways RAM bank 5 at &B400, after the sprites
  (phgame.hwdiscs.play_sprite_files), so HFRAME pays only the call (about 30 bytes): page the bank
  in, unpack onto the MODE 2 screen in main memory, page it out. (Bank 7, the flight piece's, is
  left its room.)
* **Room below the screen**: HFRAME now ends at &2C31, past the loader's old &2C00. The loader is
  placed as high as it and its table go below &3000 (its address computed by the build), and the
  program's parts are named P00 on (was PLAY00), saving 60 bytes of its table.

## 2026-11-27: the motherships fight back with sweeping beams

* **Issue #5, the user's design** (game_ref.sweeps_frame, game.s; lines debris_ref.sweep_lines,
  debris.s): in space each present mothership sweeps 8 s into the battle (then 3 s apart by
  turn), and again every 8-10 s: a warning (SWEEP_WARN, about 1 s: white on odd frames, the
  planet's destruction's mutant sound every 0.64 s), then a menacing quarter turn of its
  octahedron about its axis over SWEEP_TURN frames (about 1 s; twist_geom: its middle's
  vertices turned, its faces' planes from them), its four beams lit from its equatorial apexes,
  0.6 R long, one opposite pair tilted 6 degrees below its middle and the other 6 above, in the
  great beams' colour. The ship within 0.03 R of one, tested at four steps along each frame's
  part of the turn (a beam's tip moves 0.09 R a frame), is destroyed (a normal death). So the
  ship is safe beside a mothership at its height only beyond about 0.41 R, and anywhere about
  0.06 R above or below it; ignoring the motherships while clearing the escorts is no longer
  safe.
* The beams' far ends are culled beyond the far reach in space as the other lines are
  (debris.s d_cam_far), keeping the camera's products in 16 bits.

## 2026-11-27: the motherships drift; the escorts catchable; swarmers spray away

* **Drifting motherships** (issue #11; game_ref.drift, game.s ms_drift): attacking, each
  present mothership drifts at the prototype's 0.015 rad/s, northwards along a great circle
  from its station (World.ms_heads; the prototype's rotation about d x z), stepped and rebuilt
  (ms_build) every GROUND_EVERY frames, one a frame, so the cost is one octahedron a frame (the
  game frame's worst unchanged, about 9-10 ms). Their raiders spawn from and dock at them where
  they are, spreading the raiders to fresh humans. Back at their stations each level.
* **Escorts** (issue #4, revisited 28 Nov): they circle the ship's *place*, not its heading:
  each frame an escort's bearing from the ship turns omega about the ship's up. Before, the
  bearing was measured from the ship's heading, so turning towards an escort swung its target
  round with the ship and it stayed off to the side. Never faster than 0.18 rad/s (the ship's
  top speed 0.35), circling at 0.25-0.7 rad/s, 0.12-0.25 rad away, with a new rate, either way,
  and range about every 1.6 s.
* **Pause** (issue #15): P, a press, on the host (HFRAME's send_keys, each frame): the sounds
  flushed, the music silent as 2 makes it (its tick held, so it plays on where it was), a vsync
  at a time until P again; the ARM simply waits for the host to take its next frame. On the
  keys screen (its rows a line higher to fit it). The host's keys 1, 2 and P share key_edge,
  and the keys screen's rows tab to their keys rather than pad with spaces: HFRAME 59 bytes
  smaller despite it.
* **Hush before the beams** (issue #18): the planet lost, the motherships warp to their stations
  at once and hold 3 s (CLOSE_IN, was 1.2 s) while the music fades (the music byte 3,
  MUSIC_HUSH: the host's MUSIC_FADE) and 2 s of silence; then the beams fire (their 3.8 s kept)
  with the battle's music. The landscape flashes only while they fire.
* **Level names** (issue #17): beneath the ATTACK WAVE banner while it shows. Drawn as HUD lines
  in its 3 x 5 font, not sprites: the host's sprite table is full (127 of 128 sprites, a byte
  numbering their variants) and its sprite banks nearly so, and its sprites are at most 62 pixels
  wide. Only if the frame's 254 lines have room for them all (30-84 with the marker). New glyphs
  B C D F I U W X Y and the apostrophe, after the others so the existing glyph numbers stay.
* **No raiders about** (issue #16): while some are still to launch, the mothership due soonest
  launches its next within 3 s (EMPTY_LAUNCH, the same as a level's first launch). Level 1's
  launches are otherwise about 19 s apart, so clearing them left long empty stretches.
* **Swarmers** (issue #6): a pod's swarmers head within 40 degrees of straight away from the
  ship (spray_axes), so they fly out before turning back to rush it.

## 2026-11-27: a reset after a death, as Planetoid's; motherships solid

* **The ship's return after a death** (issue #1; game_ref.respawn_reset, game.s) follows
  Planetoid's `cont_level` (planet2.asm 3029-3060: every surviving unit given a new random
  position and velocity, warping in; baiters removed; carried men released; swarmers half a
  world away; the ship centred, stopped). Here: the ship stopped (speed, bank, climb, aim, rate,
  the camera's climb; not landed), where it died; the bullets, mines and baiters gone; on the
  planetoid each raider's captive set down where the raider was, every raider seeking afresh, every
  raider and foe scattered (a random direction, turned to the far side if within 0.8 rad of the
  ship; a swarmer's if on the ship's half), its ground looked up, a foe's heading anew; the humans
  falling or in the tractor beam set down where they are. Unlike Planetoid, the humans on the
  ground stay put (the user's choice), and there is no warp-in effect: the scattered are out of
  sight. In space only the ship, bullets and mines are reset.
* **Flown into a mothership** (issue #3; game_ref.in_mothership): the ship's point within about
  0.03 R of a present mothership's octahedron (the laser's hull test, at most SHIP_HULL) bursts
  it at once, as the terrain does; the mothership unharmed. Only reachable in space.

## 2026-11-26: two more testing keys on the quick disc

* **Z X L, one human left** (game_ref.one_left_now, game.s; the prototype's H): attacking, the
  human nearest a mothership present kept (its direction's dot with theirs, the greatest; the
  first of equals), every other lost, the ship's cargo if another gone, and a raider carrying or
  seeking a lost human seeking afresh; so the planet is lost the ordinary way, when that one goes.
* **Z X C, the level skipped** (skip_level_now): attacking, nothing left to launch, no raider (a
  human carried set where its raider was, for level_reset to set down) and no foe; the
  motherships warp out that frame, then the tally and the next level as ever.
* As Z X H: only on the quick disc, Z and X held (no bank), the third key's press; L still fires
  and C still reverses. Scenarios scenario_one_left and scenario_skip_level, the ARM against the
  reference frame by frame.

## 2026-11-26: flight's music in bank 7, with the player's extensions

* **The flight piece** (the composer's flight.m5, on its own orchestra, orchestra-flight.m5:
  14 waves of its own; pinned at 1f286d8, its spec flight-player.md at c0b840c) plays in
  flight from a second music bank, bank 7 (phgame.hwdiscs.flight_file): the player, its
  tables and the piece, 8.7 KB, 7.6 KB free. Its intro once, its body looped. All sixteen
  channels its own: the motherships' throb and the carrier whine are retired (dropped from
  bank 6; the ARM's NEAR and WHINE lines still sent, unused).
* **Switching banks:** host/music.asm plays flight's piece from bank 7 (if its mark is there)
  and the title and the battle from bank 6. A piece in the other bank starts with m5_start,
  the board's waves rewritten (about 18 ms in the interrupt, once a switch; music_init now
  clears only the pages the waves leave), else m5_play.
* **The player's extensions** (host/music5000.asm, both banks; inert without them): a wave
  sequence (three stages, a byte each), a pitch envelope (1/16 semitones a tick, the riser's
  breakpoints expanded at build to 181 values), a glide (its step a tick from the difference
  times 256/N, shifted 8), a pump (by ticks since the beat, BEAT_STEPS 12), and one-shot drums.
  The model (sequencer.SequencePlayer.extend) is exact; the 6502 matches it register for
  register through the flight piece (tests/test_music5000.py). Against the composer's m5x
  reference, through m5x's board, each voice within 0.4 dB.
* **The one-shot retrigger:** held at &FFFFFF at the note's read, a sample's wait, the level,
  then the frequency low byte, **high**, then middle, a sample's wait, amplitude 0. The spec's
  low, middle, high lost every other hat in Beebium: a sample between the middle and high
  writes leaves the phase near the top (&FF0000 and up), (&10000 - f) / f samples from its
  wrap (4 for the hat, 15 for the snare), and amplitude 0 written before it latched silence.
  With low and high in, the frequency is at least &00FF00, so the next sample wraps to the
  wave's start. beebium-music-5000 confirmed it against its model and the schematic; not yet
  heard on a real board.
* **The doubled voices' v sign** (m5sketch and score.py): `v-10` was +10 dB, then -27 steps,
  louder; the player's clamp at 0 played those echoes at their source's level. Fixed in both;
  the composer re-marked every doubled voice v0 (the title's and the battle's echoes now
  follow the conductor: about 2 dB quieter than heard, and they fade in with the rest).
* **Cost:** a tick in flight averages 4,800 cycles (the title 3,200, the battle 3,400), at
  worst 14,600 (the battle's 15,900); flight's frame rate unchanged (10.0 a second, music on
  or off, in Beebium).

## 2026-11-26: the banks loaded in chunks, the title music from the loader

* **The music came 35 s after the picture** (Beebium): `*SRLOAD` reads a byte at a time, about
  1.1 KB/s (MUSIC 9.3 s, SPRITES 14.0 s, SPRITE5 11.2 s), against `*LOAD`'s 8 KB/s, and HFRAME,
  which started the title, ran after all three. `*SRLOAD ... Q` would buffer in PAGE to HIMEM,
  over the loader. None of it crosses the Tube: the banks load to the host's memory.
* **Chunks:** each bank's file is cut into files of &1D00 bytes at most (MUSIC0-1, SPRITE40-2,
  SPRITE50-1: phgame.hwdiscs.bank_chunks), each `*LOAD`ed to &0E00 (its load address) and
  copied into its place by the loader, ROMSEL and its copy at &F4 set (a tick, paging the
  music in, puts the bank back). The buffer is HFRAME's place, so all of it before `*RUN HFRAME`.
* **The loader starts the title** as soon as the music bank is in (a step of its own: the
  table's steps are now a star command, a copy, or the music), with a vsync handler of its own
  ticking it as host/music.asm does. The bank's host bytes (&8016: 1, and EVNTV as it was) tell
  HFRAME's music_install to take the event over without starting the title again.
* **LOADER at &2C00** (906 bytes with its table; HFRAME ends at &2B98).
* **Timings** (Beebium, from Shift-Break): the picture at 5.5 s, the music's first tick 7.2 s
  (was about 40 s), HFRAME 13.0 s (was 40.0), the keys screen 46 s (was about 73).
* **Tests:** the chunks tile each bank and are copied in order, the music's first, then the
  music started, then the sprites'; no `*SRLOAD`; in Beebium the sprite banks hold the sprite
  files, and the loader's first tick comes within 3 s of the picture.

## 2026-11-25: the title's byline, raiders and layout

Above the title, "Smallshire’s" in yellow Lobster (SIL Open Font License; game/data/fonts),
as the marquee's maker's name above its title; the credits line below the picture gone (the
version stays, under the bar). The planetoid centred midway between the title's foot and the
screen's, the highest and lowest motherships moved to the sides. The raiders are the game's
lander, at 2, 7 and 10 o'clock rather than on the quarter points: RotSprite run at each 15
degrees the whole way round from the MODE 2 art straight onto MODE 1's pixels (sprites.json
title_raiders; rotsprite's out_aspect), as quarter turns of the game's own +-30 degree MODE 2
sprites stood its doubled pixels on end and broke the legs apart.

## 2026-11-25: the title lettered after the Defender marquee

The title's lettering (phgame.title) follows the Defender cabinet's marquee, as Planetoid
followed Defender. The marquee's perspective undone (its letters' uprights meet at one point
above the word's middle: the letters are upright, the face leaning back), its letterforms are
condensed (about 1 wide by 1.25 high), heavy (a stroke about 31% of the width), their counters
slits, the bowls' outer corners rounded. Ours are new glyphs on those proportions (TITLE_GLYPHS:
the 13 letters the title needs), not traced. Both lines lie on one plane leaning back 35°
(PLANETOID the farther), each letter extruded straight back from it so its underside shows red,
outlined black so the letters' sides stay apart (TITLE_STYLE; previews chose depth 2.4 strokes).

## 2026-11-25: a crash into the terrain bursts at once; the HUD split, game left, ship right

* **A different demise for a crash.** Shot or rammed, the ship dies as Planetoid's: the screen
  white a frame, the ship flashing red and white a second, then its shrapnel. Flown into the
  terrain, that pause and flashing read as wrong (the user): it bursts at once, the shrapnel and
  its sound that frame (game_ref.crash_ship: G_DEAD from SHRAP_START), the rest as before. The
  prototype's death was already an instant explosion.
* **The HUD's left is the game's state, its right the ship's.** Left: the score, lives and the
  humans left (H). Right: the altimeter (moved from column 134 to 152, at the edge), and between
  it and the scanner, from column 124, the smart bombs (eight marks shown at most, clear of the
  scale) and the speed bar. Lives stay left, as the game's (the ships in reserve).

## 2026-11-25: Planetoid's smart bomb, on Shift

Swarmers were nearly impossible to destroy before they killed the ship, as in the 2D
original and more so in 3D. Planetoid's answer was its smart bomb (TAB: planet2.asm
`smartbomb`, `detonate`, `bombscreen`): 3 at the start, one more with each extra life; each
destroys the enemies on the screen (scored), sparing the humans, the background flashing
white; a second pass catching the swarmers a pod has just released. Ours keeps its rules,
but in 3D its reach is a radius about the ship, 0.75 R, rather than the
screen (at first 0.4 R; widened in play, as the raiders the range brackets showed green,
within the laser's reach along the beam, were spared: 0.75 R covers those within 0.5 R
above or below); and the mines there go too. The motherships are spared (the levels' and space's
targets). The prototype first (SMART, smartBomb), then the game (game_ref.smart_bomb,
arm/game.s alike; the HUD's marks, hud_ref and arm/hud.s).

The key is Shift (the user's choice; the BBC's two Shift keys are one in the keyboard
matrix, INKEY -1). The host's keys byte was full (Z X K M Space C L H), and the bomb is an
event, not a held key: the host sends BOMB (&07: Z X K alone, never sent as keys, as QUIT
and GO) once for each press, in place of the keys that frame; the ARM (live.s) keeps the
keys held and adds KEY_BOMB (256) for the game's frame, then clears it. The keys screen
gains SHIFT - SMART BOMB beside L - FIRE; H and Escape move down a row.

## 2026-11-25: raiders aim beside the ship

A raider straight ahead shot straight down the line of sight: its bullet sat still on the
screen, among the ship, the raider, the beam and the reticle, and the hit came from nowhere.
Bullets (raiders' and escorts') are now aimed at a point beside the ship, 0.01-0.035 R off
(uniform) in one of 16 directions across its side (h x u) and up, so each comes in off the
line of sight and is seen crossing the screen. The ship is hit within 0.025 R, so held
steady about 60% still hit (the test measures 45-75%): still a hazard, less arbitrary. The
prototype first (SHOT.miss), then the game (game_ref.shoot_from, MISS_MIN, MISS_SPAN,
MISS_DIRS; arm/game.s alike), one more random word a shot. The flak scenario runs 2000
frames to see a bullet into the terrain with the new draws; the packed program is now just
over a third of the program (the test's guard 34%).

## 2026-11-24: bombers lean, in the game

The bomber now leans with its local vertical as the raiders do (one of the five rotations,
from its radial's tip: objects_ref.tip_rotation; none drawn when the tip is out of view, as a
raider). Upright it keeps the plain scaling (half, Planetoid's, double): RotSprite enlarging
it turned its one-pixel centre into an arrowhead and halving it lost the centre, the
bomber being rectangles, with no diagonals to keep. Leaning, RotSprite (labs sim.foe_set,
exported to data/sprites.json "foes") keeps its rings whole at Planetoid's size and double.

At half size (3 x 4 pixels) the leans were one blob, and the host numbers sprite variants in
a byte (128 sprites): the half size stays upright, so the bomber is 11 sprites (half
upright, then each larger step's five), 127 in all. The bomber's sprites moved from the
foes' block (now the pod's, swarmer's and baiter's) to after the battle's words
(sprites.BOMBER_FIRST; sprites.foe_of decodes a foe's sprite). The prototype's bombers stay
upright.

## 2026-11-24: the raider is Planetoid's lander, scaled and rotated by RotSprite

The raider was our own 16 x 9 design, sampled to each size and lean. It is now Acornsoft
Planetoid's lander (e00.asm imgLander, decoded column-major as its other sprites: a yellow dome
over a green body, three splayed legs), so the game reads as Planetoid's descendant, as the
bomber, pod, swarmer, baiter, bullet and popups already do.

Its six size steps are the lander at 1/2, 3/4, 1, 1 1/2, 2 and 2 1/2 times (4 to 20 rows), each
in the five leans the raiders need (-30 to 30 degrees: kept, they hold a raider upright to its
local vertical). Made three ways and compared on contact sheets: sampling the art directly
broke the legs and smeared the dome when leaning; RotSprite (each MODE 2 pixel two square
cells, Scale2x three times, rotate, sample back by majority where 45% covered) keeps lines
joined and diagonals diagonal, and its enlargements look drawn rather than doubled. The
sampling is made mirror-symmetric (boundary samples taken outwards, the vote's ties to the
middle), so each lean is its opposite's mirror and the upright ones symmetric; upright at 1 it
is the lander exactly. At 1/2 the legs go (4 rows).

The game chooses a raider's step by width (objects_ref.raider_step, from the sprites), so it
needed no change: the upright widths are now 4, 5, 7, 10 and 14 pixels against the ship's 9.

## 2026-11-24: Planetoid's screens between games, and games without end

The play discs now go, as Acornsoft Planetoid did, from the title to MODE 7 screens and back:
the keys screen once the program is unpacked; the keys and the Hall of Fame in turn every 16 s
until SPACE; the game; at game over, after GAME OVER for 2 s, the Hall of Fame (a name
entered for a score in it), and SPACE plays again (gameplay.md, "Between games"). The
prototype has none of this (BBC presentation). There was no Enter restart in the game to
remove: the world ran on under GAME OVER until Break.

* **The protocol.** The play program (live.s with SESSION: build_live(session=True), the
  play discs only) sends MAGIC_GAME (&FD) through OSWRCH instead of MODE 2 and MAGIC (&FE),
  and hframe's hook enters session.asm, which never returns. The host sends GO (&FF) through
  R2 when SPACE starts a game; the ARM waits for it, ignoring any other byte there (a key
  byte left over: only all eight game keys held at once would read as GO). At game over the
  ARM sends a line count of &FF, the one value a frame never has (lines 0-254), then the
  score, three bytes, binary, low first, capped at 999999; the host turns it into Planetoid's
  BCD. The other discs (MAGIC, &FF ends the run, &FF back on R2) are unchanged: the line
  count already had its only free value taken, so the end's meaning comes from which magic
  began the run, not from a new byte after it. A pseudo-line was rejected: the 254-line cap
  can cut the frame's tail.
* **When.** The ARM ends the game after GAME OVER has shown OVER_FRAMES (25: 2 s, Planetoid's
  100 frames at 50 Hz), counted after each frame is sent, with no lives and the last death
  over (the condition for GAME OVER in hud.s), in live.s: game.s and its reference are
  untouched, so the game stays bit for bit with game_ref.
* **A new game is a fresh load.** At start the program copies itself, start to _end (686 KB),
  to SNAPSHOT (&2C0000, where the packer unpacked it: free afterwards, and asserted to fit);
  at game over it copies that back over itself (the copying code is the same bytes), clears
  the caches and context as at start (fresh), and waits for GO. Every block, table and
  variable is then as loaded: game_ref.new_game, Ship.start, both buffers' clears full, the
  frame stamps. Resetting the blocks one by one would have to find every variable kept
  between frames across a dozen files; the copy cannot miss one. It costs about 0.1 s,
  unseen behind the Hall of Fame. The quarter-squares table is built once. Every game starts
  with the same seed, as a fresh load did.
* **Modes.** At game over the host shows and writes main memory (ACCCON D and X clear: the
  game's flips left either), flushes every buffer (keys and sounds) and selects MODE 7
  through the MOS, so it works whatever the configured shadow state. SPACE selects MODE 2 and
  the cursor off (the ARM did this before); frames_init then sets the terrain red, the
  envelopes and the drawing to shadow, as for the first game; the per-frame PALETTE lines set
  the level's colours. The first two frames clear each buffer whole (the copied clears).
* **SPACE is thrust.** A press counts in the attract only after SPACE has been seen up (so
  one held from the game, or the one that started it, cannot skip a screen), and the host
  clears the thrust bit in the keys it sends until SPACE has been let go after starting a
  game (space_lock). The keyboard buffer is flushed as a game starts and before the name is
  typed. Escape is made an ordinary key (*FX229,1) for the session, so it cannot reach the
  ARM's Executive or end the name entry.
* **Escape quits**, as Planetoid's pause_quit did: the game ends at once, its score nothing
  (so never in the Hall of Fame), to the Hall of Fame and the attract. The host's send_keys,
  in the session only, sends QUIT (&0F: Z X K M alone) for it as the keys byte; the ARM, at a
  frame's start (the last frame all sent), zeroes the score and ends the game as at game
  over: the program back as loaded. No game key byte is ever QUIT or GO: Z is dropped from
  either (Z with X banks neither way). It is also the tests' reset: one quick-disc machine,
  loaded once, gives each test a fresh game (Escape, SPACE; tests/conftest.py), which
  test_session checks is the loaded program, byte for byte. Listed on the keys screen as
  ABANDON GAME (it ends the game, not the program).
* **The Hall of Fame** is Planetoid's: 8 entries of 24 bytes (BCD score, low first; the name,
  CR ended), at first not its DefHigh eight times ("Acornsoft", 1000) but
  ranks (the user's): Defender (for Williams' Defender) 50000, Guardian 40000, Protector 30000,
  Warden 20000, Sentinel 15000, Ranger 10000, Patrol 5000, Rookie 2000, a score going in above
  the first entry it beats strictly, the rest down one; the name by OSWORD 0 at column 18 of
  its row, 20 characters at most, &20-&7E; ranks at column 3, the score at 7, " ... ", the
  name; "Congratulations" and "Today's Greatest" double height, cyan; the prompts cyan and
  flashing (&86 &88, as its string4 and string6), "Press the SPACE BAR to play again" on row
  23. The banner, its &81 &9D &83 &8D, reads "Planetoid Horizons Hall of Fame". Kept in
  HFRAME's memory only: until Break. (Saving it to the disc is undecided.)
* **The keys screen** follows Planetoid's own (from the user's copy): the banner "Planetoid
  Horizons", "KEYS:" at column 5, the keys yellow, right-aligned to column 16, " - " and the
  action in capitals, grouped (up and down, bank, thrust and reverse, fire, the scanner), no credit (the
  title screen has it) where Acornsoft's copyright was, "Press SPACE BAR to continue"
  flashing. The keys are hframe's key_codes (Z X K M Space C L H); not the quick disc's Z X H.
* **Memory.** HFRAME moves from &2000 to &1600, just above its buffers (&0E00-&15BF, asserted),
  for room: with the session it is &1600-&2932, below LOADER at &2D00 (asserted as before).
  The MODE 7 screen (&7C00-&7FFF) is inside the MODE 2 screen the frames redraw; nothing kept
  lives there. The session's zero page is &6C-&6D (between the sprites' and the frame's).
* **Tests** (tests/test_session.py, the quick disc in Beebium, one machine through the module):
  the keys screen after loading, byte for byte (phgame.halloffame), its &88, the column of
  " - "; nothing played until SPACE; the screens alternating every 16 s; SPACE starting the
  game, held without thrust, pressed anew thrusting; game over (the test hook: lives and score
  poked into the ARM's game block through the debugger: no disc carries it) reaching MODE 7
  2.5 s later; "Congratulations", the name typed, "Today's Greatest"; SPACE again, a new game
  (three lives, no score, level 1, the terrain red); a score equal to the last entry not
  entered, and the attract again. The title test now ends at the keys screen, and the play
  tests press SPACE (emu.Machine.play).
* **Only on the machine**: OSWORD 0 echoes the control keys it does not store, as Planetoid's
  did (a Ctrl key can disturb the screen while the name is typed); Caps Lock decides the
  name's case; the snapshot assumes nothing else uses &2C0000-&37FFFF after the unpack (the
  Executive keeps to the top 512 KB, as the packer already relies on).

## 2026-11-24: a title screen and a progress bar while the play discs load

The play discs (play-aes, play-quick-aes) boot to the title picture (phgame.title) and fill a
bar down its right as the game loads (host/loader.asm; phgame.hwdiscs.play_aes, title_loader,
program_parts). !BOOT is only `*RUN LOADER`; the other discs are as they were.

* **The picture draws the bar's outline** (one pixel, red), so the loader only fills it. The box
  is now (302, 70)-(313, 236): outline, a black pixel, then a fill of whole MODE 1 bytes (pixels
  304-311: bytes 76 and 77, &F0 each, four pixels of logical 2, yellow), 163 rows. A row up is
  one byte back, or 633 at a character row's top, so the fill is a few instructions a row.
* **LOADER at &2D00**, between HFRAME (&2000-&2C92 with its oldwrch; an ASSERT keeps it below)
  and the screen at &3000: 541 bytes with its table. Nothing it runs loads there. It selects
  MODE 1 with all four logical colours black and the cursor off, `*LOAD`s TITLE to &FFFF3000
  (a bare 3000 would mean the ARM's memory, with a Tube), then sets 0-3 to black, red, yellow
  and green. Its zero page is &8A-&8F, clear of HFRAME's frame count at &71, which the tests
  read from boot.
* **A table of star commands, run through OSCLI** and appended to the code by the build: the
  sprites' `*SRLOAD`s, `*RUN HFRAME`, `*LOAD PLAY00` to PLAY18, `*RUN PLAY19`. Each entry starts with
  the bar's rows to fill before it, in proportion to the bytes the commands before it load
  (worked out at build time); before the last, all of them: its `*RUN` starts the ARM and never
  comes back. The bar is left full while the ARM unpacks (6 s), until the game's MODE 2.
* **The program in 20 parts** (PLAY00-PLAY19, 11,520 bytes, 45 sectors, each but the last),
  each with its own 32-bit load address in the ARM's memory (the stub's &280000 plus its
  offset), the last's exec address the program's entry; `*LOAD` with no address loads each to
  its place over the Tube, as PLAY was. 28 files: room for 47 in the directory.
* **`*SRLOAD` without Q, as before.** In Beebium, in MODE 1, `*SRLOAD ... Q` buffers the file in
  PAGE to HIMEM (&0E00-&2FFF here: it would overwrite HFRAME's place and the loader, though
  not the picture); without Q it touches no main memory. But it is slow: 22 s of the load
  (16 KB and 10 KB at about 1.2 KB/s, against 8 KB/s for the parts). By bytes, the bar so
  crawls for its first 10% and then runs evenly. Loading each sprite file in pieces into the
  gap below the loader and copying them with OSWORD 66 would save most of those 22 s.
* **Load time** (Beebium, Shift-Break to the game's first frame): 61.1 s, MODE 2 at 60.9 s;
  with one PLAY file and no picture, MODE 2 came at 55.1 s. The picture takes 2.2 s to load
  (shown at 5.5 s); opening 20 files rather than one about 3.6 s more.
* **Tests** (tests/test_loader.py): the parts tile the program, each at its address, the last
  run at the entry; the loader's table; in Beebium the palette black while the picture loads
  and then the four colours, screen memory TITLE outside the bar's inside throughout, the bar
  solid from the bottom and never going back, full at MODE 2, then the game's frames. The
  existing play-disc tests (keys, the quick disc's Z X H) boot through it.
* **Only in Beebium**: `*SRLOAD`'s use of memory (MOS 3.20's, and the emulated machine's ROMs
  are the real ones); the real Gotek's and 1770's timing; whether the machine is configured
  for shadow screens (MODE 1 then goes to shadow RAM and the picture, loaded to main RAM,
  would not be seen: the game's own MODE 2 has the same dependence).

## 2026-11-24: the motherships' weak spots found by ear, in the game

The prototype's of 0f894d9 (hitMothership's hull, its clunk, the bigger hit), bit for bit on the
ARM (game_ref.beam_reach, hull_hit, beams_frame; game.s bf_m, hull_hit; host/sound.asm):

* **The hull**: in space, each mothership present, its weak spot first (as before); failing that
  (out of reach, or not nearer than a hit already found), the beam's nearest approach to its
  centre within the head's new stretch (the frame's, as for every other target, not the
  prototype's whole length at once), strictly nearer than any other hit, inside the octahedron:
  |q . a| summed over three of its vertices' offsets from the centre a (its own axes, MS_HALF
  long, from its octahedron in the game's block) at most MS_HALF^2 (HULL2): no square root. A
  hull hit stops the beam there and does no harm: a spark (HULL_BURST: 4 particles, blue and
  white, 0.03 R/s) and sound 20.
* **The weak spot** now sounds Planetoid's explosion (its hit and destroyed sounds, 3 and 10)
  and throws 20 particles (white, yellow, magenta, red, 0.12 R/s: MS_HIT_BURST); it flashes as
  before (2 frames). The particles: 48 at most. A hit alone gets its 20; with the laser held
  (a beam every 0.24 s, particles living 0.64-1.04 s) 40-48 of the 48 stay live, so a hit's
  burst then gets what is free (4-20), and a destruction's great burst what is left: the
  particles' cap, not the burst, decides; accepted (the sound and the flash still say it).
* **Sound 20, the clunk** (docs/planetoid-sounds.md): voices 20 and 21, square tones on
  channels 1 and 2 together, pitches 103 and 130 (nominally 538 and 796 Hz), 0.25 s, with a new
  envelope 5 (an instant attack to 126, down 6 a centisecond to silence: 0.21 s); the host's
  tables grown by two voices and an envelope. G_SOUNDS is a word: bit 20 is free, and the sound
  pseudo-lines go up to 31 (objects_ref.sound_lines, humans.s palette_lines).
* **Frame time**: the hull test costs a few more products a mothership a beam (the game frame
  in a battle at most 9.99 ms, 9.73 before). The worst game frame in the benches is level 9's
  flak scenario's arrival (three warps, eight foes launched): 14.12 ms, 13.70 before this change
  and 13.62 before the vantage (whose middle is now worked out each frame). This change adds no
  work to that frame; the other frames are 0.03 ms slower on average, so the 0.42 ms is probably
  the code's new placement in memory, not new work.

## 2026-11-24: the vantage, in the game

The prototype's of 1647a1a (VANTAGE, G.vantage, its render's blend), bit for bit on the ARM
(flight_ref.vantage_k, vantage_pose; game_ref.vantage_frame; flight.s vantage, game.s
vantage_frame), replacing the tilt up (G.lift, 0.38 rad: gone, with game_ref's LIFT and the flight
block's FL_LIFT):

* **The weight** is the game's, eased at 12.5 Hz (time constant 0.6 s: the old lift's factor)
  towards 1 through the beams and the break-up, else 0, in the flight block (FL_VANTAGE, 1.14),
  with the motherships' middle (FL_VM: the unit sum of the directions of those present, the sum
  halved to stay in 16 bits; none present, as it was). camera_pose blends by its smoothstep
  (3 w^2 - 2 w^3), so every caller of the camera has it. The eased weight settles within 4 of
  its target, whose smoothstep is 0: the ship's camera exactly.
* **The vantage**: the ship's angle from M plus 0.15 rad, by the angle sum's formulas (the ship's
  cosine u . M, its sine the length of u less its part along M: no arccos), the eye that far
  along the great circle at VANTAGE_R, looking at M 1.4 R; the eye blended, the forward blended
  and normalised, the up hint u to ed blended; right forward x up, normalised; up right x
  forward. Three square roots and nine divisions on the ARM, at most 0.68 ms for camera_pose.
  With the ship directly beneath M (never: they warp 0.7 rad ahead), away is back along the
  heading.
* **2.4 R, not 2.8.** The terrain renderer is exact from 2.8 R (the reference and the ARM agree,
  and no product leaves 16 bits: the farthest visible surface is 2.6 R away), but there it draws
  204 lines in 108-120 ms (the chase camera's frame, 45 lines in 52 ms), and with the motherships,
  beams, HUD (117 lines) and palette a frame of 352-364 lines, past the host's 254. At 2.4 R:
  136 lines in 85 ms; every mothership still in view (the tests check each draws), and nearer
  the eye than the far cull while the planetoid breaks up (CTX_FAR, 2.25 R: from 2.8 R the
  farthest of three motherships is about 2.1 R away, the debris' 2.16 R limit cutting more of
  it). Also below 2 R the view loses the surface's breadth (2.0 R: 104 lines, 74 ms). The beams'
  frames from the vantage then take about 100 ms on the ARM (the terrain at most 85.5 ms in the
  benches, the rest of the frame about 15), under the 80 ms of 12.5 fps: accepted for these 5 s
  (gameplay before optimisation).
* **The renderer's low-eye assumptions**, found and handled: (1) the motherships were drawn only
  above the finished skyline, true while the eye is below their lowest point (no mothership is
  then ever in front of terrain); from above they would vanish against the surface, so with the
  eye beyond 1.78 R (motherships_ref.above) they are drawn unhidden (the skyline all sky): seen
  from the vantage no sight line to one grazes the planetoid. (2) The renderer's frame-to-frame
  caches assume the eye steps under 1023 units a frame (with a fallback, exact, for a longer
  step); the ease out moves it at most 890 (0.11 R) a frame. (3) Nothing else
  (the humans' horizon test, the core's shadow, the 16-bit products) depends on the eye's height.
* **No HUD from the vantage** (while the share is past half, vantage_hides_hud: hud_ref's
  scanner is the ship's, and its 117 lines would not fit); the HUD's rows stay clear. And, in any
  frame, the lines before the palette's and the sounds are cut to leave them room in the 254
  (objects_ref.fit, humans.s palette_lines): a frame's colours (the beams' flashing land) are never
  lost. From the vantage the frames' lines are at most 179.

## 2026-11-24: the motherships' wrecks, the wreck watched, a clean slate, in the game

The prototype's of 2026-11-24 (WRECK, wreckMothership, updateWreck, drawWreck, SPACE.won, levelReset),
bit for bit on the ARM (game_ref.wreck_mothership, wreck_frame, won, level_reset;
debris_ref.wreck_lines; game.s, debris.s):

* **The wreck**, a mothership's octahedron's 12 edges as the game draws them
  (motherships_ref.EDGES: the middle square and upper ridges yellow, the lower green), a
  segment each, kept by mothership (Game.wreck: its age + 1; Game.wsegs: 12 segments of 16
  words a mothership, so all three may break up at once): its middle (sixteenths of world
  units, stepped by its velocity each frame, as the particles), its half about its axis
  precomputed for Rodrigues' turn (a + p cos + q sin, as the debris'), its spin (16-bit turns a
  frame; the angle spin x age). Table-driven where the prototype draws floats: the way out is the
  sum of the edge's ends' offsets from the centre, whose length is always sqrt 2 MS_HALF, so a
  constant makes it unit (WRECK_OUT), with no square root; the axis is one of 64 directions
  spread over the sphere (WRECK_AXES, Fibonacci's) chosen by the xorshift generator, as are the
  speed (0.03-0.08 R/s), the spin (1-3 rad/s) and its sign. (A first version normalised a random
  vector, as the particles do: 3.5 ms a mothership on the ARM; now about 1.3 ms.) 3.5 s is 43.75
  frames: drawn 43 (its age 1-43; WRECK_FRAMES 44).
* **Drawn** after the motherships' own lines and before their beams, unhidden: the yellow
  segments after a yellow marker, then the green after a green (36 lines at most), each culled
  and clipped as a debris segment (debris_ref.segment_line, debris.s d_segment, now shared): its
  middle within 2.25 R of the eye (a coordinate; the products stay in 16 bits), its sphere not
  wholly outside a clip plane.
* **Only the laser** destroys a mothership in the game (it has no bombs), so only in space.
* **Won** (game_ref.WON, 3 s: 38 frames) begins at the last mothership's last hit
  (hit_mothership), not a frame later: its wreck, then the escorts' bursts (no score), then the
  hit's burst and the great burst. Those take every particle left (48 at most), so the escorts'
  go first, or they would not show; for the same reason the hit's small burst now follows the
  wreck and the escorts'. The bullets go and the flashes stop. In WON the frame is the battle's
  for the flight (the shell: the flight's space flag stays), the debris (its frames go on
  counting), the terrain (none) and the altimeter; not for the motherships' hits and flashes,
  the escorts' launches, the escorts' odds, or the words: no DESTROY THE MOTHERSHIPS, no TRACTOR
  FIELD, and no PLANET LOST (hud_ref, hud.s). Then the victory: the tally, the hyperspace home.
* **A clean slate** at the tally's start (level_reset, for a level's end and a victory alike):
  a human carried (beneath its raider: its direction), falling, in the tractor beam or aboard
  (beneath the ship) set down on the ground there (MOVED, its height the terrain's, its speed,
  drop and beam offset 0), counted safe; no cargo; the raiders, foes, bullets, mines, the
  laser's beams, particles, popups, debris and wrecks gone; the laser's cooldown 0. The audit of
  the rest of the game's block:
  * reset as well: the seen flags (none drawn in the tally: they would be stale), the
    motherships' hits, flashes and whites (stale after a battle); and **a death in progress**,
    cut to its last frame (G_DEAD 1): the world is frozen through the tally, so a death would
    otherwise resume in the next level (its shrapnel where the ship died, which after a victory
    is far away in space); the ship returns on the next level's first frame, as a return does
    (at least 1.25 R and 0.1 R above the ground, invulnerable 2 s), its life already lost. After
    a victory the death is forgotten at once (the ship hyperspaced home, invulnerable).
  * reset by the next level anyway: the level's phase, timers and counters (level_t; bait_t at
    the attack's start; the motherships' complements, launches, presence and stations), the
    camera's vantage (eased back outside the beams and the break-up; 0 at the hyperspace).
  * rebuilt every frame, so nothing carries: the sounds, the ship shown, the scanner, the HUD's
    words (DESTROY THE MOTHERSHIPS from the phase's frames, TRACTOR FIELD from the height),
    where the ship was for the swept hits (shots_frame, the tally's first frame included).
  * kept on purpose: the score, lives, the next extra life, the humans lost and saved, the frame
    count and its phase of three, the random generator, the keys last frame (H's edge), the HUD
    shown or hidden (the player's choice), an invulnerability being counted (frozen through the
    tally, at most 2 s), the planetoid's colour shift and new-planet flag (the progression), the
    ship's flight (the world frozen, it flies on as it was: the prototype's too), the host's
    flashing colour (cosmetic, continuous). The shrapnel's place and velocities are read only
    while the ship dies.
* **Frame time**: three motherships breaking up at once (wrecks_setup: all on the beam, one hit
  each), the motherships' lines, wrecks and beams at most 11.2 ms (36 segments, 0.3 ms each:
  accepted for now, gameplay before optimisation); the game frame 13.06 ms at most there (a
  mothership destroyed with two escorts about: its wreck, the escorts' and its bursts). A
  battle's kills 8.5-9.2 ms (7.1-7.2 before: the wreck's build). The worst game frame in the
  benches is still level 9's flak, 13.62 ms. The play program is 683 KB (unpacked to
  &2C0000-&366DE8, under &380000).

## 2026-11-24: the battle in a shell, hit flashes and the hyperspace home, in the game

The prototype's of 2026-11-24 (SPACE.floor, SPACE.top, SPACE.pull, the escorts' clamp, the
altimeter's shell, SPACE.flash and SPACE.frantic, hyperspace), bit for bit on the ARM:

* **The shell** is the game's own motherships' height and apex: MS_RADIUS -/+ 3 MS_HALF
  (1.5 diameters), 1.5400-2.2600 R (flight_ref.SPACE_FLOOR, SPACE_TOP). The flight's space
  band is max(min(floor, alt + SPACE_PULL), min(top, alt + climb)): below the floor the least
  height rises 0.2 R/s (1049 sixteenths a tick), so a ship at 1.25 R at the break-up reaches
  the floor 1.45 s later, before the battle begins. The band still opens at the break-up. The
  old 1.0-3.0 R band is gone; the ring stays at 3.0 R (debris_ref's own RING_R), a backdrop.
  Escorts are clamped to the shell after their climb (escort_moves). A ship respawning in
  space returns at 1.25 R, as before, and is dragged up.
* **The altimeter in space** reads SPACE_FLOOR - 0.02 to SPACE_TOP + 0.02 R over rows 28-4
  (hud_ref.space_row: m16 of the height's sixteenths with a 2^-17 scale, within a row's
  rounding of the float): ticks at 1.6-2.2 R, the floor and top long (rows 27 and 5), the
  motherships' 1.9 R magenta (row 16, over its tick). The long ticks are drawn as 1.0 R's on
  the planetoid's scale (x - 2 to x + 2 but the scale's own column); the prototype's skip the
  x - 1 pixel, which looks unintended.
* **Hit flashes**: the motherships are wireframe, so a flashing one has all twelve of its
  edges drawn in white (logical 7), a third group after the others' yellow and green
  (motherships_ref.frame_lines' white, motherships.s's third pass over ms_white): no sprites,
  no palette (yellow and green are shared with the humans, raiders and HUD), one colour marker
  more. 0.16 s is exactly 2 frames at 12.5 Hz (MS_FLASH): set at the hit (beams_frame), it
  counts down at the start of the next frame's battle, so the frame of the hit and the next
  are white. Frantic, hp <= 3 in space, is white on odd frames (frame & 1). The flags are the
  game's (Game.white, G_WHITE: worked out at the end of its frame, as G_SHOWN), so the drawing
  reads them; victory clears the flashes. (The game's motherships never blink, so there is no
  "off" state to suppress.)
* **Hyperspace home**: victory cuts the ship to where a game starts, flight_ref.Ship.start at
  START_ALT (1.36 R, the play discs' start, live.FLY_START_ALT now the same constant): its u,
  h, height, the camera's height and clearance (0.15 R) from a table (g_home); speed, bank,
  climb, the camera's climb, the rate, the aim, landed, space and the camera's lift 0; 2 s
  invulnerable (the old victory's, which counts from the tally's end). It replaces the cap at
  1.65 R.
* **Frame time**: the game frame through a battle won at most 7.85 ms (7.72 before), through
  the planet lost 9.09 ms (9.03); the debris and palette at most 20.9 ms in the break-up. The
  ring's far cull (2.25 R from the eye) stays (the user: in the shell it is not a problem).

## 2026-11-24: the planet lost in the game (progression stage 4)

The prototype's planet lost (SPACE, COMPLEMENT, planetLost, updatePlanetLost, drawBeams,
hitMothership, RING, ringDebris, debrisSegment, ESCORT, the camera's lift, the space band and
altimeter, the battle's words, the new planetoid), bit for bit on the ARM (game_ref's BEAMS,
SHATTER and SPACE, debris_ref; game.s, debris.s), made overnight while the user slept: each
choice below can be revisited.

* **The motherships move.** Their stations (direction, dock, centre) and octahedra now live in
  the game's block (G_SHIPS, G_MSGEOM), set from the world's at each level's start; as the
  planet is lost those present are rebuilt, in integers, at their stations ahead of the ship
  (motherships_ref.build_int, game.s ms_build: within two units of the float build's
  vertices). The fixed stations keep their float-built tables, so the levels are as they were.
  motherships.s draws from a pointer (ms_geom: the game's block on the disc).
* **The beams** are unhidden lines, as the prototype's (they go behind hills at their feet);
  BEAM_OFF of the middle's half-diagonal about the radial, turning 2 rad/s from the frame
  count in the phase. The landscape flashes white on alternate frames (palette: no cost); the
  camera's tilt (the ship's lift, eased by the game at 12.5 Hz) clamps the pitch at the
  tables' -0.5 rad. Planetoid's mutant sound (16; the user's choice) every 8 frames while they
  fire; its ship-destroyed sound (12) as the planetoid breaks up and as a mothership dies.
* **The band opens at the break-up**, as the prototype's (its planetGone), not 3 s later as
  the battle begins: the ship is free to climb as the debris flies. The flight reads its space
  flag (FL_SPACE: the ceiling 3.0 R, the ground 0.5 R, the clearance from 1.0 R); the game
  sets and clears it. Respawning in space resets the camera's clearance, and victory caps it,
  to keep its easing's products in 16 bits.
* **The debris**: the prototype's table (mulberry32, its seed, edge by edge), but every other
  entry, 187 of its 374 (the ARM's time), each a precomputed record (debris-tables.s). The
  ring's turn is applied to the whole flight (the camera turned the other way once a frame), so
  a segment leaves its place up to 0.07 rad turned; the swing is d0 cos + w sin (w precomputed),
  e smoothstep in 1.14 from a reciprocal; settled, exactly its slot. Drawn after the HUD (in the
  terrain's colour, logical 13: white for its first 4 frames), as many as leave room for the
  palette's lines and the sounds in the frame's 254, and at most 80 (DEBRIS_LINES): the debris
  yields to everything else. Culled before its half is worked out: farther than 2.16 R from the
  eye (a coordinate), or its sphere wholly outside a clip plane.
* **Far away in space** (the ship up to 3 R, the motherships at 1.9 R where the planet died):
  products must stay in 16 bits, so with the planetoid gone nothing farther than 2.25 R from the
  eye (a coordinate) is drawn (CTX_FAR: humans.s cam_point, motherships.s), a scanner contact
  whose divisor (|p| + p . u) passes 16 bits is worked out halved, bullets live to 4 R out, and
  a raider's distance from the ship or a beam is tested a coordinate at a time before its square
  (the same results as before wherever they were possible).
* **Escorts** are raiders in a new state (ESCORT; its bearing, rate and range in the wander
  words, its height's offset in the target word), flown as the baiters (the chord for the gap,
  step_of, the keep-off by projection, the beam's height looked up at most 1 R along it). Those
  about as the battle begins become escorts too (the prototype's lazily, at their first frame).
* **Hits**: the laser's head stretch tests the motherships' apexes after the raiders and foes,
  the nearest winning (a raider or foe of equals). A hit's burst is the prototype's; the death's
  four of its six colours (a burst holds four) and every free particle (48, not 80).
* **Victory** brings the ship back to 1.65 R at most and makes it invulnerable for 2 s, so a
  ship high above where the new planetoid's mountains rise is not lost to them at once.
* **The battle's words** are sprites (116-118: DESTROY THE, MOTHERSHIPS, TRACTOR FIELD, in the
  prototype's 3 x 5 font; the host's sprites are 62 pixels wide at most), not lines: the
  frame's lines are few. TRACTOR FIELD blinks on frame bit 2 (0.32 s; the prototype 0.25 s).
* **Testing**: on the quick disc, H pressed while Z and X are held (no other use: they cancel)
  loses every human while attacking, and gives the motherships four raiders each for escorts
  (the prototype's S and H): within about 8 s the battle in space.
* **Frame time**: the game frame's heaviest in the benches is unchanged, 13.58 ms (level 9's
  flak); through the planet lost at most 9.03 ms, a battle won 7.72 ms. The debris costs the
  ARM up to 24.6 ms a frame in the break-up's first seconds (every segment swung, 30-odd drawn),
  then 3.4-12 ms settled (most culled for being far or out of view): the terrain's cost, which
  it replaces. The beams' frame and a ring's (the ship at 2.5 R) both hold 12.5 fps in Beebium.
* **The unpacker's scratch** now reaches &380000 (was &360000): the play program is 678 KB
  (the debris table, 19 KB; the motherships' and the battle's code). 512 KB at the top of RAM
  are still left to the OS; untried on the real machine.

## 2026-11-23: the other enemies in the game (progression stage 3)

The prototype's bombers, mines, pods, swarmers and baiters (FOE, MINE, BAITER, launchFoe,
updateFoes, killFoe, the laser on foes, levelPlan's bombers and pods), bit for bit on the ARM
(game_ref.foes_frame and its helpers, game.s), with these choices for the BBC:

* **Sixteen foe slots** (MAX_FOES), shared by bombers, pods, swarmers and baiters. The
  prototype has no cap; Planetoid shares 30 slots with everything and drops a burst's
  swarmers without a free one. Ours do the same: level 6 on starts with 8 (5 bombers, 3
  pods), so a pod shot then can release up to 9 (the pod's own slot is freed first); baiters
  wait for a free slot. At most 3 mines (the prototype's), 2 bullets (shared by every
  shooter, as Planetoid's). Sixteen keeps the frame's sprites (at most OBJECT_ROOM, 62, the
  ship's and reticle's kept) and its time in bounds.
* **Seen means drawn**, as the raiders': G_SEEN now holds the foes' flags after the raiders';
  a bomber lays mines, a swarmer or baiter shoots, only if drawn the frame before and within
  1 R of the flying ship. Odds a frame from Planetoid's a tick, drawn only when all else
  holds. Baiters shoot at any level (the prototype's), at the level's least bullet speed
  (level 1's now set: 0.09 R/s, which its raiders never use).
* **Integers**: phases and the baiter's flank angle in 16-bit turns, on a 1024-step sine
  table; a foe's great circle (the prototype's along) d cos + h sin with one Newton
  renormalisation, h made across d again; the baiter's gap to its station is the chord
  sqrt(2 - 2 d . t) (within half a percent of the arc where the settling, not the speed
  cap, decides); its varying step towards() by the series cos 1 - a^2/2; its beam height
  looked up at most 1 R along the beam (to keep 16-bit products; it is 0.2 R away on
  station). A launch's heading is a random vector less its part along d, drawn again in the
  (vanishingly rare) case nothing is left.
* **Ground every third frame**, staggered by slot, as the raiders' (a lookup is 0.4 ms); a
  new foe's ground is 0 until its first (a swarmer takes its pod's), so the 0.03 R clearance
  can lag by two frames.
* **Mines' touch swept** as the bullets' (shot_hits with a still mine): at 12.5 Hz the ship
  steps up to 0.05 R a frame against a 0.025 R reach.
* **Sprites**: Planetoid's bomber, pod, swarmer and baiter (the last two as decoded again from
  imgSwarmer, imgBaiter), each in three size steps (half: each 2 x 2 block's first pixel;
  Planetoid's; double), upright, centred; the step by k, the raider's width at the depth
  (objects_ref.raider_step's target) over 8 pixels: half under 1/sqrt 2, double from sqrt 2,
  none under 1/4 (foe_step: thresholds 91, 182 and 32 sixteenths). Sprites 104-115: 116 in
  all (of 128), in two sideways RAM banks (4: 16,318 bytes, 5: 8,240). Mines are the
  bullet's sprite.
* **Laser**: beams_frame's head stretch now tests the foes after the raiders; the nearest
  wins, a raider of equals.
* **Scanner**: a red rank between magenta and green (hud.s's contacts hold 64).
* **Swarmer sound**: Planetoid's 15/256 a tick, once a frame while any swarmer is about (not
  per swarmer).
* **Quick levels** (play-quick-aes.adl, scenario_levels): a raider a mothership launched over
  30 s (QUICK_LAUNCHING), so levels 3 and 4 (bombers; pods) come within minutes; their
  bombers and pods are the full levels'.
* **Frame time** (accepted for now: gameplay before optimisation): the game frame's heaviest
  in the benches is now 13.59 ms (level 9's start, five bombers and three pods, every one
  seen; 12.85 ms at level 5's), against 10.06 ms; the objects' sprites (test_objects, level 6
  with every foe seen and swarmers and baiters added) at most 10.9 ms. The host draws the double-size baiter in
  about 7,100 cycles, the most of any sprite.

## 2026-11-23: raider fire in the game (progression stage 2)

The prototype's raider fire (SHOT, maybeShoot, updateShots), bit for bit on the ARM (game_ref,
game.s), with these choices for the BBC:

* **Seen means drawn.** The visibility test is the raiders' sprite test (humans.s
  object_sprites, objects_ref.frame_sprites): drawing the frame sets a flag a raider
  (`G_SEEN`), and the next frame's game uses it, as the prototype uses its last frame's
  camera. A raider not drawn (off the screen, behind the scanner, under half the smallest
  sprite, hidden by the terrain) does not shoot; the range test (1.0 R) is the game's,
  exact. A newly launched raider starts unseen.
* **Odds a frame**: Planetoid's 10/256 an AI tick at 50/6 ticks a second over the 0.08-s
  frame (2.6%), as a 32-bit threshold on the xorshift generator, drawn only when every other
  condition holds (so level 1's random sequence is as before).
* **Units**: a bullet's point and velocity in sixteenths of world units (a frame), so the
  aiming speed, the distance over 16 frames (1.28 s), is the distance's own number; the
  ship's velocity is h speed alt (2^-16 rad/s times world units, scaled). The integer
  distance's truncation makes a bullet up to half a percent fast at short range.
* **A swept hit.** At 12.5 Hz a bullet steps up to about 0.1 R a frame against the hit
  radius of 0.025 R, so the prototype's test of the bullet's point would let most pass
  through the ship: the game tests the nearest approach of the bullet's step relative to
  the ship's (`G_SHIP_AT`, where it was the frame before), each end within 0.25 R of it.
* **Gone far out**: a bullet 2 R or more from the centre (a coordinate) is gone before the
  terrain test (keeping the ARM's 16-bit products in range); the ship and its view are
  within 1.65 R, so such a bullet is at least 0.35 R from the ship.
* **Drawn as a sprite** (103, Planetoid's 2 x 2 imgKugel, white, its top left at its point),
  with the other moving objects, far to near, hidden by the terrain by the same test.
  object_sprites' candidate list is now sized for every moving object at once (6 raiders,
  24 humans, 2 bullets: it held 12, which many humans set down elsewhere could overflow).

## 2026-11-23: levels in the game (progression stage 1)

The prototype's levels, bit for bit on the ARM (game_ref, game.s), with these choices:

* **Motherships**: a level uses the first of the world's fixed stations (1, 2, then 3), each
  with a present flag (`G_PRESENT`): absent ones are not drawn (motherships.s via
  `ms_present`), launch nothing, show no scanner contact, take no carriers. They appear at
  the end of the 2-s arrival and vanish at the start of the 2-s departure, each with a burst
  of particles at its centre and Planetoid's warp sound (no scaling of the octahedra). They
  do not drift, as the prototype's do. (Superseded 2026-11-27, issue #11: they drift.)
* **Launching**: the plan's complement and interval (a table, levels 1-9, from 9 on the
  last; game_ref.level_plans) replace the timed spawns; still at most 6 raiders about.
  The raiders' speeds come from the table too (seek, carry, patrol, the seeking climb and
  the carrying climb; the patrolling climb unscaled, as the prototype's).
* **The tally** is drawn with sprites (Planetoid's words, digits and humanoid, from the
  prototype's PCHARS, PDIGITS and PMAN; sprites 89-102), not lines: no terrain, motherships,
  objects or ship; the HUD while it shows; the world frozen (live.s skips the flight and
  the renderer; the dirty-rectangle clearing is as ever, the tally's sprites counted). A
  human a frame (Planetoid's 0.08 s), then 18 frames (1.44 s: the prototype's 1.4 rounded up
  to a frame).
* **The planetoid's colour**: the terrain moved to its own logical colour, 13 (no sprite uses
  it), its physical colour the level's (a palette pseudo-line each frame; the host sets 13 red
  when the frames begin, so the recorded-orbit discs stay red).
* **towards()** snaps to its target when the target's part across the direction is within
  the step: at level 1's half speeds the cosine test missed it (the directions being a little
  short of unit length) and a raider could step past its human and back for ever.
* **A quick play disc** (play-quick-aes.adl: a raider a mothership) for trying the levels'
  ends, tallies and colours.

## 2026-11-23: steady aim, a downward bias, range brackets (proportional keys withdrawn)

The proportional keys (below) made the flight agile but the reticle bobbed with every touch of
the climb, so targeting was hard; the user withdrew them (the three commits reverted: the
flight is as it was) and asked for the inertia to go into the aim instead. The aim
(flight_ref, FL_AIM) eases, time constant 0.4 s, towards the rate of climb's share of its
maximum (0 landed); the beam, the reticle and the brackets tilt by 12 degrees times it.
The weapon also has a built-in 12-degree downward bias (game_ref.LASER_BIAS): the user kept
diving into the ground to bring the aim low enough. Low down, 12 degrees is the chord to a
point at the ship's own height 0.5 R ahead (11.9 degrees at 1.2 R), and puts the reticle
about halfway between where it was and the ship; higher up it is more than halfway (the
reticle near the ship at the ceiling). Range brackets (objects_ref.bracket_lines,
humans.s): four L-shaped corners about each raider drawn whose sprite centres in the middle
third of the view, just outside its sprite (so they grow as it nears): red beyond the
beam's reach (the raider's distance along the beam from the ship), green within it, yellow
and dotted behind the ship. The user: "really good now, and pretty playable".

## 2026-11-23: an aiming reticle (on trial)

The user: aiming is hard. A small reticle (sprite 88: four dots about an empty middle, 3 x 5,
in the laser's flashing colour) marks where the laser would end, LASER_LEN along the nose
with the beam's tilt, unstopped by the terrain (finding the stop each frame would cost
about 15 terrain tests, 4-5 ms), unhidden, drawn after the ship while it flies
(sprites.reticle_sprite, sprite.s). The beam itself is still stopped by the terrain, once,
as it is fired.

## 2026-11-23: the program packed on the disc (shuffled, then LZ)

The live program is 626 KB, almost all tables laid out for the ARM1's speed: 32-bit words for
small values (it cannot load halfwords: 70% of the geometry's words fit 16 bits), records
padded to powers of two (it has no multiply: 21% of the geometry's words are 0), and tables
expanded from one another (the terrain index's 57,542 cell entries are 32-bit offsets to
716 targets, neighbouring cells sharing most of them). The runtime layout stays: its size
buys speed. On the disc (phgame.packing, arm/unpack.s) it is shuffled as Blosc does (the
user's suggestion: each word's first bytes, then its second, third and fourth, so the
high bytes run together) and compressed by an LZ77 after ZX0 (gamma codes, a repeat-offset
match; its decoder only shifts, adds and loads bytes): 626 KB to 199 KB (zlib: 173 KB;
LZ4-like: 225 KB; shuffling saved 8%). A 355-byte stub at &280000 unpacks it at &2C0000,
unshuffles it into place and enters it with the OS's registers. In Beebium, the play disc
reaches its first frame after 47 s of emulated time, not 89. Building every table from the
mesh at load (about 20 KB a planetoid) is the next step if levels need more planetoids.

## 2026-11-23: Planetoid's death and laser

The user: the original's ship explosion, with its chunky blocks, and its laser are iconic;
keep them almost as they are ([planetoid-death-and-laser.md](planetoid-death-and-laser.md)).
Chosen (the user): Planetoid's full death sequence (4.2 s: the white flash, the ship
flashing red and white, 32 blocks of shrapnel, white then red, a pause) but with the world
running on (Planetoid hides the enemies meanwhile); the shrapnel moving on the screen
exactly as Planetoid's, unscaled 2 x 4 blocks; the laser travelling as Planetoid's (its
head running out over 4 frames, its tail at a quarter of that, the raider its head reaches
hit; up to four beams), in Planetoid's flashing colour (FlashPal) and broken by its stipple
near where it was fired. The colours are the palette's, as Planetoid's: the ship's hull,
the shrapnel's metal and the background are set by the ARM each frame, the flash colour
cycled by the host.

## 2026-11-23: Planetoid's scoring and its floating 250 and 500

The user: "we really are making Planetoid in 3D". The scoring becomes Planetoid's
([planetoid-score-popups.md](planetoid-score-popups.md)): 500 for a human caught in flight
(the prototype 250), 500 for one set down, 250 for one landing safely by itself (the
prototype nothing). Each shows Planetoid's own image, unaltered but for its colours: its
digits' logical colours 1-3 become 9-11 (the game's 0-7 are fixed, the terrain being 1),
which the host rotates through red, yellow and blue a step a frame, as Planetoid did every
4th of its 50. Planetoid's popups drift at half the ship's speed in screen space; here they
stay where they appeared (the user), 0.03 R above the human, unscaled and unhidden, for 40
frames (Planetoid's 3.2 s), at most three (Planetoid's slots), drawn after the ship.

## 2026-11-23: the ship's sprites from a 3D model, across sideways RAM banks

The ship's sprites were drawn by hand as arrowheads. Now they are rendered offline from a 3D
model extrapolated from Planetoid's own 12 x 8 ship (labs `shipmodel`: a low wedge, a
swept fin, engine pods with magenta sides and nozzles, delta wings, the red-yellow-green
strip on the nose), whose side view at the original's size gives back the original. From
behind, a white ship with two magenta nozzles; climbing tilts its back towards the camera
(the light strip shows), diving shows its tail. The user reviewed a contact sheet
(`phgeom ship-sheet`) before they went in. Three camera elevations (27, 18, 10 degrees),
three pitches (level, 12 degrees up, down), five banks (a true roll): 45 sprites. With the
humans and raiders that is 20.8 KB, more than a 16 KB bank, so the host's sprites span
the Master's sideways RAM banks 4-7 (the user's suggestion), the table giving each
variant's bank.

## 2026-11-23: soft landings, and a 0.5 R beam (the prototype, then the game)

Setting a rescued human down on a steep pyramid was too hard: delivery comes 0.06 R above
the ground, and the ship, still descending or drifting into the slope, then crashes. Now
touching the terrain at under 0.05 rad/s over the surface (the speed bar's first three
pixels; `?softspeed`) sets the ship down on it, level, at any rate of descent; K lifts off.
Faster, it is destroyed as before.

The beam is 0.5 R long, not 0.8: straight and tangent when level, it ends at most about
0.07 R above your altitude at the ceiling (0.18 R at 0.8), so level shots hit raiders at
your height along all of it.

## 2026-11-23: a camera that levels with the ship (the prototype, then the game)

The user's idea: high up, the chase camera need not look down on the ship, and a lower camera
shows the motherships above. In the prototype (labs/prototype; `?cam=classic` for the old
behaviour), from 1.2 R up to a ceiling raised to 1.65 R the camera blends from the classic view
to one 0.06 R above the ship and 0.35 R behind (not 0.2 above and up to 0.63 behind, whose
tangent placement lifts it to 1.735 R at 1.45 R), and the ship's screen row from the classic
view's to row 150. The camera then stays below the motherships' bottom (at most about
1.745 R against 1.78 R; they move to the game's 1.9 R in the prototype too), and above the
ship's level, so that a level beam runs up the screen into the distance (one placed back
around the sphere sits below the ship's level, and every beam then runs down the screen).
The horizon sinks 54 degrees below level at 1.65 R, so above about 1.5 R the view is sky
only (the user: acceptable). The camera pitches with the ship's actual rate of climb, not
the command, which at the ceiling holds the nose up. The pitch blends linearly to the low
camera's (within 6 rows of keeping the ship's row on a line; one multiply on the ARM), and
the game does it all bit for bit (flight_ref, flight.s: a second table, of k by the camera's
altitude). Soft landing is part of the flight tick, so the camera's rate is measured after it.

The beam leaves along the nose (the user: a laser is straight, so level it is tangent to the
planetoid at the ship, and rises away from a surface that curves away): level (the heading) when the ship is, 12 degrees up while the
nose-up sprite shows, down with the nose-down one; 0.5 R straight (first 0.8). From the ceiling, raised,
it reaches about 1.82 R, above the motherships' bottom, so every raider can be shot. (The
classic beam aimed along the chord to the point 0.8 R ahead at the ship's altitude, which
dips 13 degrees below level at 1.65 R.) The HUD is the game's 32 rows.

## 2026-11-23: a HUD half as tall

The user's request after flying the game: the scanner and HUD take rows 0-31,
not the prototype's 0-63, so that motherships high in the sky show at shorter
range. The scanner's ellipse keeps its size, centred on row 15; the
altimeter keeps its range (0.95-1.45 R) over rows 28-4; the score, lives,
humans and speed bar keep their places. Height sticks are 16 pixels per R
(the prototype 32, which would make a mothership's stick nearly the HUD's
height), cut at row 0. Terrain and motherships are clipped at row 32 while
the HUD shows; sprites and particles are drawn only below row 32.

## 2026-11-23: the game, from the prototype, with these differences

Built overnight from the prototype's rules (gameplay.md), with these
differences, for the ARM or by request:

* Raiders spawn from a mothership's lowest point and dock there; the
  motherships stay put and cannot be destroyed: **no bombs yet** (they need
  more thought, now the motherships are above the ceiling at 1.9 R).
* The laser stops at terrain found by 12 exact tests along it and 3 halvings,
  not a march in 0.008 R steps (about 100 terrain lookups, 40 ms on the ARM);
  it fires every 0.24 s at most (the prototype 0.2 s).
* Raiders have five size steps (the sixth's sprites overflow the host's 256
  bytes a variant); the tractor beam is a solid cyan line (the prototype dots
  it); at most 48 particles; randomness is a xorshift generator.
* The scanner and HUD are lines in the frame's list, with H to show and hide
  them (the user's idea: a trade-off between them and seeing the motherships
  above); the scanner's contacts are grouped by colour, each far to near, and
  have no flag pixel. They cost frames (toolchain.md, "The game"): accepted
  for now, with the rest of the optimisation, until the game is together.

## 2026-11-23: motherships are wireframe octahedra, above the camera

Not the prototype's sprites: three regular octahedra, a yellow pyramid on an
inverted green one (0.12 R from apex to middle), at 1.9 R in the prototype's
starting directions. Their lowest point (1.78 R) is above the highest the
chase camera goes (1.735 R, measured flying the worst cases; the tests check
it with a 0.02 R margin), and a sight line is never farther from the centre
than its farther end, so a mothership is never in front of terrain: only its
own back faces need hiding, and terrain hides it by the finished skyline.
That is about as low as they can sit without the camera's pull-back being
limited or terrain being cut away behind them; we keep it. Seen from
beneath, they loom out of view overhead, which adds to the menace. They do
not spin (the prototype's 0.015 rad/s is a turn in 7 minutes).

## 2026-11-22: sprites hidden by an exact test, not a marched line of sight

The prototype hides a sprite by marching its line of sight through the
terrain index in 0.012 R steps. On the ARM a step is a terrain-radius query
(about 0.4 ms), so that is out. Nor will the finished skyline do, for a sprite
on the ground: nearer and farther terrain have both raised it (the skyline
owner test, tried first, was wrong for 3-4% of the humans in view). Instead
the segment from the eye to the sprite's point is tested exactly against the
terrain's convex solids: the core by the plane beneath the sprite and, failing
that, the segment's lowest point; then the pyramids that could hide it, each
clipped by its 8 planes. For a human, "could hide it" is fixed: the pyramids
not wholly in the shadow the core's inscribed sphere casts from it (about 12
of 80), with their planes' values at the human precomputed. Against a march in
0.001 R steps it agrees on all but sight lines grazing within 0.005 R. It
costs a frame 0.6-4.2 ms for the 24 humans (mean 1.7 ms at 1.2 R), most of it
for the few in view. A human that moves (falling, carried) will need its
blockers and values worked out as it goes
([toolchain.md](runtime/toolchain.md), "Humans").

## 2026-11-22: accept frame drops when flying high; optimise later

At a steady 12.5 fps the host has about 35 ms a frame to spare near the
surface, but the ARM only about 8 ms at 1.2 R and none above about 1.3 R,
where the chase camera sees more terrain (79 lines a frame at 1.36 R, 90 at
the ceiling against 58 at 1.2 R): frames drop towards 12 fps up there. We
accept that for now and add gameplay first; optimisation, and the balance
between the camera, the ceiling and the frame rate, are revisited once more
gameplay elements show where the time really goes
([toolchain.md](runtime/toolchain.md), "A steady 12.5 fps, and the headroom").

## 2026-11-22: the browser prototype is the gameplay target

The gameplay prototype (`labs/prototype/`) supersedes the brief wherever they
differ: its flight model, camera, weapons, tractor beam, raider behaviour,
sprites, scanner and HUD are what the target machine implements.
[gameplay.md](gameplay.md) records it, with its numbers, so the
implementation need not read the JavaScript.

## 2026-11-22: NJ's line routines may be used and built on

* **Decision (the user's):** Nick Jameson's 3D routines (1994; the BeebAsm
  port and annotations by Simon M, `~/Code/bbc-micro-3d`) may be used and
  adapted in the game. The repository has no licence file, but they are
  widely used in the Acorn retro community. Before this they were treated
  as a reference only.
* **Practice:** any code derived from them credits Nick Jameson, and the
  BeebAsm port, in its header.

## 2026-11-22: aesthetic target is Acornsoft's Planetoid; MODE 2

* **Reference:** the Planetoid screenshot at
  http://www.bbcmicro.co.uk/game.php?id=11 (linked, not copied into the
  repository). It shows a MODE 2 screen:
  * a single red landscape line, with MODE 2's chunky staircase of wide
    pixels;
  * green raiders with yellow detail;
  * humans as tiny three-colour sprites (green, yellow and magenta);
  * a white and magenta ship;
  * the scanner in the top quarter of the screen above a horizontal blue
    line, with cyan, green and white contact dots and a yellow score above.
* **Mode:** MODE 2. MODE 5 (three colours plus black) cannot carry
  multi-colour sprites alongside the landscape. MODE 2 is affordable with
  shadow RAM, which is already required. It measures 8.3 fps, limited by
  the 20 KB clear rather than by drawing, so a partial clear (terrain rows
  only, with sky sprites erased individually) is the next optimisation.
* **Layout:** the scanner and HUD occupy the reserved sky region, as in the
  original.

## 2026-11-22: target a B+, a Master, or a Model B with shadow RAM; objects as sprites

* **Host machine:** a BBC B+ or Master, or a Model B with shadow RAM (for
  example the Integra-B). Very few ARM Evaluation Systems exist, so the game
  will mostly be played in emulation, and there is no reason to pair one
  with a plain Model B. Shadow RAM makes double-buffered 20 KB modes
  (MODE 1, MODE 2) possible.
* **Objects as sprites:** the ship, raiders, motherships and humans are
  sprites, and only the landscape is wireframe, as in the original
  Planetoid. This is also cheaper: small wireframe objects are dominated by
  per-line setup.
* **Mode:** MODE 5 gives 12.5 fps with sprites; MODE 2 gives 8.3 fps and
  might reach 10 with a partial clear. Still to choose. See
  `docs/runtime/game-budget.md`.

## 2026-11-22: hidden lines on the ARM by back-face culling, a floating horizon and an owner check

* The reference hidden-line method is **horizon-owner**
  (`labs/geometry/src/phgeom/hlr.py`, `docs/runtime/hidden-lines.md`):
  1. Back-face cull. This removes the far side of the planet, so nothing is
     ever seen through the plains.
  2. Process convex solids front to back: pyramids by apex distance, core
     facets by their far edge.
  3. Keep a per-column floating horizon. Core facets raise it but are never
     drawn, which is what makes the plains opaque.
  4. Record the owner face per column, and hide an edge piece only if it is
     also behind that face's plane.
* Judged in motion (player view, planetoid-1, oblique camera) to be
  completely acceptable. Measured against exact visibility: about 4% of
  pixels wrongly drawn and about 1% wrongly hidden. The wrongly drawn kind
  is unobtrusive; missing segments were the glitchy kind, and the owner
  check removed 60–85% of them.
* Rejected: back-face culling alone (59% over-drawn); conservative
  distance ordering (no missing segments, but much more over-drawing, which
  was clearly worse in motion); a two-level skyline.
* Estimated ARM cost: about 14k skyline operations per frame using only
  adds and compares, roughly 18 ms on an 8 MHz ARM2. It needs one byte per
  column for the owner, and plane tests only for pieces that would
  otherwise be hidden.

## 2026-11-22: oblique chase camera; no secondary pyramids; sky for HUD

* **Camera: oblique, above and behind** (behind 0.35R, above 0.20R, looking
  0.30R ahead and 0.12R below the ship's altitude; `CAMERAS["oblique"]` in
  `labs/geometry/src/phgeom/budget.py`). It reads best: layered ridges and a
  clear view of the terrain ahead, at 36–52 lines per frame (about 10 fps
  with NJ's routines). The low camera shows too little; the high one piles
  ridges into clutter at twice the cost. See `docs/images/camera-views.png`
  and `docs/runtime/line-budget.md`.
* **No secondary pyramids.** At 160 pixels across they add crowded detail on
  the skyline (64–101 lines against 36 in the same frame) for little visual
  gain, and their many short edges are the expensive kind, since per-line
  setup is about half the drawing cost. They are also the case in which
  small-feature refinement does not yet converge. The generator keeps
  support for them, and the pierce, graze and ridge scenes still test it,
  but the gallery and game use primaries only.
* **The upper screen is reserved.** About 40–50% of the oblique view is sky.
  It is kept for the scanner and HUD, and for seeing motherships above the
  atmosphere, rather than being reclaimed by pitching the camera down.

## 2026-11-21: low slopes; core facets hidden but opaque

* Primary aspect U(0.18, 0.38), with a 10% chance of a 2.6× steep peak
  (`DEFAULT_PLANETOID_PARAMS`). In the game view, core facets are drawn as
  opaque black plains, with no core-to-core edges; only pyramid edges,
  including where pyramids meet the core, are drawn. See
  `docs/geometry/construction.md` §6.0.
