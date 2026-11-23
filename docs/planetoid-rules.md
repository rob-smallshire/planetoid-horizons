# Planetoid's rules: enemies, waves, difficulty, scoring

The rules of Acornsoft Planetoid (BBC Micro, 1982, Neil Raine), worked out from two
disassemblies, for bringing them into Planetoid Horizons. Companion notes:
[planetoid-score-popups.md](planetoid-score-popups.md),
[planetoid-death-and-laser.md](planetoid-death-and-laser.md).

**Sources.** `p2:N` is line N of `~/Code/planetoid-disasm/planet2.asm` (rainbow's
disassembly); `tb:N` is line N of `~/Code/planetoid-disasm/2ba0.asm` (its data tables);
`KA:N` is line N of `~/Code/planet/PLANET2.asm` (mikroman's Kick Assembler version). Where
they disagree, the binary (`~/Code/planet/PLANET2.prg`: a 2-byte header, then code at
&1100) decides. Two places do: rainbow's text drops an instruction the binary has at
&1306 (`lda dX_h,x`, the lander's terrain following, p2:376 against KA:372) and at
&139E (`ldy #3`, the mutant's and swarmer's chase, p2:455 against KA:470). The rules
below follow the binary. The other differences between the two are label names and typos.

## Units and timing

These matter for every speed below.

* **X:** 16 bits, `X_h`:`X_l`. One `X_h` is 2 screen bytes, 4 MODE 2 pixels (`get_xscr`,
  p2:2650). The screen shows 40 `X_h` (80 bytes); the world is 256 `X_h` (1024 pixels,
  6.4 screens) and wraps.
* **Y:** one unit a pixel row; the playfield is Y 9-194, the scanner from 196.
* **Velocities:** 8.8 fixed point, quoted here in 1/256ths of a unit. The initial-velocity
  tables are turned into velocities by `to_velocity` (p2:1522): (min + random AND range)
  x 8 / 256, with a random sign.
* **Frames:** one a vsync (`next_frame`/`wait_vsync`, p2:2228, p2:35): 50 Hz at most,
  slower when a frame overruns.
* **AI ticks** (the key to the game's pace): enemies (slots 2-31) move only when their AI
  runs. `ai_batch` (p2:110-145) runs `_batch` slots a frame, and `_batch` starts at 5
  (`init_zp`, p2:3515), so each enemy ticks, moving once, every 30 / 5 = **6 frames**.
  The two enemy bullet slots (32, 33) run every frame; the three "alt" slots (34-36:
  mines and score popups) one a frame in turn (`frame_all`, p2:3564-3570).

## 1. Enemy types

The shared tables (tb:245-282; the binary agrees at &2E1D):

| Type | Spawned at once | X min / range | Y min / range | dX min / range | dY min / range | Points (BCD) |
|---|---|---|---|---|---|---|
| Lander (1) | 5 | 0 / 255 | 180 / 0 | 24\* / 15 | 0 / 0 | 150 |
| Mutant (2) | 0 | 64 / 127 | 0 / 255 | 0 / 0 | 0 / 0 | 150 |
| Baiter (3) | 0 | the ship's X / 15 | 0 / 255 | 10 / 7 | 10 / 7 | 150 |
| Bomber (4) | 4 (set each level) | 64 / 7 | 0 / 255 | 24 / 15 | 0 / 15 | 250 |
| Swarmer (5) | 0 | the pod's X / 0 | the pod's Y - 8 / 31 | 50 / 7 | 24 / 7 | 250 |
| Man (6) | the survivors | 0 / 255 | 10 / 0 | 4 / 0 | 0 / 0 | 0 |
| Pod (7) | set each level | 0 / 63 | 0 / 255 | 8 / 7 | 8 / 7 | 1000 |
| Kugel (8: bullet, mine) | - | - | - | - | - | 25 |

\* The table says 24, but `init_zp` sets the lander's dX min to 8 (p2:3511) and
`next_level` adds 2 a level (section 3). Points: tb:186-195. A Y of 192 or more wraps by
-192 (p2:1496). Landers, mutants, baiters, bombers and pods warp in over 8 AI ticks, and
can't be hit meanwhile (`DoWarp`, tb:198; p2:1479).

**Shooting.** `shootchance(A)` (p2:1687) fires if the player is alive, a random byte is
below A (A/256 a tick), and the shooter is within 40 `X_h` of the ship horizontally (a
screen width either way, p2:1703); into bullet slot 32 or 33, so **two enemy bullets at
most** (`shoot`, p2:1810). The bullet is aimed at the ship's present position
(`target_ship`, p2:1714): its velocity is the offset to the ship x 4/256 a frame plus the
ship's dX, the offset added again while its |dX| is below `_shootspeed`/256 and its dY
within +-2 (p2:1737-1771), since unscaled it would take 64 frames to arrive. A bullet
lives 160 ticks or until it leaves the screen (`ai_object`, p2:206-219): about 3.2 s
for bullets, which tick every frame; mines and popups tick a third as often.

**Lander** (`ai_lander`, p2:226-420)

* With no humans left (`_humanc` 0) it turns at once into a mutant (p2:226-231).
* It shoots at 10/256 a tick (about 1 in 26, p2:233).
* Idle (`Param` 0): each tick it looks at a random slot from 2 to 31; a free, walking man
  0-49 `X_h` ahead of it, in its direction of travel, becomes its target (`Param` = id |
  &80, p2:348-374).
* It follows the terrain, 20-29 units above the surface height `SurfaceY` (p2:386-395),
  correcting by |dX| x 8 a step (its climbing tied to its speed).
* Over its target (its `X_h` equal to the man's) it descends at -4 units a tick (&FC),
  taking the man's dX (p2:282-295). If the man is gone or taken meanwhile, its velocity is
  re-randomised and it goes idle (p2:261-266).
* At the man (its Y - 10 at his Y) the two are linked, they stop moving across, and both
  rise at dY = (the lander's dX min / 4) - 1 units a tick (p2:312-345): 1 a tick at level
  1, 4 from level 6. If another lander already holds him, it hovers (p2:305-310).
* At the top (Y 190 or more): with the man still on, the man dies (`kill_unit`:
  `_humanc` - 1, no score) and the lander becomes a mutant (p2:244-259); without him, it
  is removed and spawned again as a new lander somewhere random (p2:268-271).

**Mutant** (`ai_mutant`, p2:426-484)

* It shoots at 25/256 a tick (about 1 in 10).
* Across: always straight at the ship, +-&0350 (3.31 `X_h` a tick: j1396, p2:452-464,
  with the binary's `ldy #3`).
* Up and down, +-6 units a tick, by its offset D across from the ship along the ship's
  facing (`get_xdisph`, p2:486): with -20 <= D < 10 it homes on the ship's Y; with D < -20
  or D >= 50, at random; with 10 <= D < 50 (in front of the ship) it homes if 40 or more
  rows away, else moves *away* vertically, dodging the laser's line (p2:466-477).
* Its speed doesn't change with level.

**Baiter** (`ai_baiter`, p2:515-536)

* It shoots at 40/256 a tick (about 1 in 6.4).
* It keeps a countdown of 10-17 ticks; at each end it re-aims at the ship with the
  bullets' aiming, then doubles its dY and quadruples its dX; between, it flies straight.
  So it speeds up with `_shootspeed`, and so with level.
* Killing one doesn't touch `_enemyc` (p2:1278).

**Bomber** (`ai_bomber`, p2:543)

* It doesn't shoot. On screen, it lays a stationary mine with a chance of 60/256 a tick
  (about 23%) into an alt slot (`minechance`, p2:1781). A mine is a kugel, removed when it
  leaves the screen.
* It moves on a sine (`dy_sine`, p2:583): dY += (98 - Y) x 4/256 a tick, about Y 98;
  its dX is fixed when it spawns. Bombers spawn bunched, at `X_h` 64-71.

**Pod** (`ai_pod`, p2:713)

* It drifts in a straight line and never shoots.
* Whenever one is erased (shot, rammed or smart-bombed), `erase_unit` releases **5-12
  swarmers** (random AND 7, + 5) at its X, Y - 8 (p2:1352-1366). They are spawned with
  &80 | SWARMER: without free slots, the extras are lost.

**Swarmer** (`ai_swarmer`, p2:552-576)

* It moves on a sine, as the bomber.
* Heading towards the ship it may shoot (30/256 a tick, about 1 in 8.5); heading away
  and 20 `X_h` or more past it, it turns back with the mutant's +-&0350. So swarmers
  overshoot and swing back.

**Humanoid** (`ai_human`, p2:625-707)

* Walking (`Param` 0): +-32/256 a tick, staying near the surface.
* Carried (`Param` a lander's id): if the link breaks, he falls.
* Falling: dY -= 64/256 a tick. On reaching the ground he dies if falling faster than 5
  units a tick (`kill_unit`, p2:676-678), else lands safely: **+250** (p2:680-686). So he
  survives about 20 ticks of fall, some 52 rows.
* Caught by the ship: section 4.
* The laser *can* kill humanoids, except those the ship carries (p2:1255-1257); the
  smart bomb spares them (p2:1595).

## 2. Waves

**A wave** (`game`, p2:1978-2001):

1. The humanoids (`Spawnc[MAN]`), then 20 frames.
2. `mspawn_all` (p2:1544): each type 1-7 by `Spawnc`, a frame between types: **5
   landers** and the level's bombers and pods (baiters, mutants and swarmers: 0).
3. `spawn_squad` twice, and a **third time from level 6** (p2:1991-1994).
4. `_is_spawning` cleared; frames until `_enemyc` is 0.

**Squads** (`spawn_squad`, p2:2007-2025): it runs frames until `_enemyc` is 0 (every
counted enemy dead), `_humanc` is 0, or `_framec_h` reaches `_squaddelay`, always 2
(p2:2991): **512 frames** (about 10.2 s at 50 Hz). Then it spawns `Spawnc[LANDER]`, never
changed from **5** (tb:247). So landers come in fives, **15 a wave on levels 1-5** (3
batches) and **20 from level 6** (4), 512 frames apart or sooner if the screen is
cleared. Once the planet is gone, they spawn as mutants and the remaining batches come
a frame apart (p2:1386-1390).

**Slots:** 30 (2-31), shared by every enemy and the humanoids, filled by `mspawn` in a
stride of 5 (p2:1410-1420). Without a free one, landers, bombers and pods wait and retry
each frame; baiters and swarmers (spawned with bit 7 set) are dropped (p2:1422-1423).

**Bombers** a level (`next_level` nxlev7, p2:2993-3003): level 1, none; 2-3, **4**; 4
on, **7**.

**Pods** a level (p2:3004-3015): level 1, none; 2, **1**; 3, **3**; 4 on, **4**.

**The wave's count:** `_enemyc` counts landers, mutants, bombers, pods and swarmers, not
baiters or humanoids (`mspawn`, p2:1402-1406; `kill_unit`, p2:1274-1289).

**The end of a wave:** all spawning done and `_enemyc` 0, every pod's swarmers included.
Dying with nothing left to kill goes on to the next level (`do_death`, p2:1958-1968).

## 3. Difficulty

`next_level` (p2:2932-3024) runs before every level, the first included. All that
depends on the level:

* **The landers' speed:** dX min from 8, + 2 a level, kept only while below 24
  (p2:3017-3022): 10, 12, 14, 16, 18, 20 on levels 1-6, **22 from level 7** (the cap).
  Their dX is (min + 0-15) x 8/256 `X_h` a tick: 0.31-0.78 at level 1, 0.69-1.16 at the
  cap. Their lifting speed with a man follows it (section 1).
* **`_shootspeed`:** from 0, + 8 a level, uncapped (p2:2960-2963): 8 at level 1, 16 at 2,
  and so on. A byte, so (an inference from its 8-bit add) it wraps to 0 at level 32. It
  sets the bullets' least horizontal speed and the baiters' speed.
* **`_batch`:** + 1 on each level that is a multiple of 5 (p2:2953), uncapped. Every slot
  more a frame makes every enemy tick, move and roll its shot more often: 5 to 6 at level
  5 is 20% faster; 7 at 10, and so on.
* **Unchanged by level:** the odds of shooting a tick; the speeds of mutants, swarmers,
  bombers, pods and humanoids.
* **Numbers:** section 2. Bombers top out at 7 (level 4), pods at 4 (level 4), lander
  batches at 4 (level 6).
* **Fringe:** `_level` is BCD (two digits) and wraps to 00 after 99; level "00" would then
  have 4 bombers, no pods and no humanoid bonus.

## 4. Humanoids

* **At the start: 10** (`init_zp`, p2:3509).
* **Between levels** the survivors carry over (`Spawnc[MAN]` = `_humanc`, p2:2968), placed
  again at random.
* **Restored every 5th level** (5, 10, 15 ...): back to 10, the planet restored, its
  surface drawn **green** instead of red (`bonuslevel`, p2:2944-2954); `_batch` goes up too.
  (The test is BCD: `sbc #5` until it borrows, &95 meaning a multiple of 5.)
* **Abduction:** the lander (section 1). A lander reaching Y 190 or more with its man kills
  him (`_humanc` - 1) and becomes a mutant.
* **The planet destroyed** (`_humanc` 0, `kill_unit`, p2:1294-1296): the surface turns
  black (`rm_surface`, p2:2031; `next_frame`, p2:2236-2240); the background flashes 8
  times, about 56 frames (`frame_nochk`, p2:1657-1682); every lander becomes a mutant at
  its next tick (p2:226), new batches arrive as mutants (p2:1386), and the remaining
  batches are released at once (p2:2014). Following levels have no humanoids and a black
  surface (p2:2956-2959), until the next multiple of 5.
* **Rescue:** the ship touching a *falling* man catches him: **+500** (`collision` cllhh,
  p2:2883-2895); it can carry several, hanging 10 rows below it (`hitchhiker`, p2:2562).
  One set down on the ground: **another +500** (`rescued`, p2:646-658). One landing safely
  uncaught: **+250**. A man still held by a lander can't be caught: shoot the lander first.
* **The end-of-wave bonus** (`done_level`, p2:3818-3867): `_humanbonus` x 100 a surviving
  humanoid; `_humanbonus` is the level on levels 1-4, 5 from level 5 (p2:2937-2940): **100,
  200, 300, 400, then 500 a humanoid**.

## 5. Scoring, lives, smart bombs, hyperspace

* **Points:** lander, mutant, baiter 150; bomber, swarmer 250; pod 1000. Ramming an enemy
  scores it, before you die (p2:2877). Being hit by a bullet or mine scores **+25** (the
  collision code scores kugels, p2:2845-2878). Humanoids: 250 safe landing, 500 caught, 500
  set down; the end-of-wave bonus.
* **At the start: 3 lives, 3 smart bombs** (p2:3517-3519). Lives count down; the game ends
  at 0 (p2:1952-1965).
* **Every 10,000 points** the score passes: **+1 life and +1 smart bomb** (`add_score` →
  `reward`, p2:3316-3318, p2:3529-3541); neither capped (both BCD).
* **Hyperspace** (`keys_hyper`, p2:1627-1654): any of 7 keys about H (G Y U J N B H:
  `HyperKeys`, tb:80, INKEY -84 -69 -54 -70 -86 -101 -85), unlimited; not while a deadly
  one is under way or a warp is in its first 4 frames. The view moves to a random X
  (`new_screen`): the ship at column 15, Y 100, facing right, stopped; lasers, bullets and
  mines cleared. **15.6% of the time** (a random byte below 40) the ship dies at the end of
  the warp (p2:1647-1651, p2:3963-3970).

## 6. Baiters

`spawn_bait` runs every frame (p2:1451-1465, from p2:3579). `next_level` sets
`_baitdelay_h` to 10 (p2:2964), leaving `_baitdelay_l` as it was, so **the first baiter
comes 2305-2560 frames into a wave** (about 46-51 s at 50 Hz), then **one more every 512
frames** (about 10 s), unlimited but for free slots: each at the ship's X + 0-15 `X_h`, at
a random height. They keep coming until the wave ends. Dying removes every baiter
(`cont_level`, p2:3033-3038), but not the timer.

## 7. Other rules

* **The ship** (`keys_nav`, p2:2420-2549): thrust (SHIFT) adds 7/256 `X_h` a frame, drag
  takes 3/256, the top speed is exactly 1 `X_h` a frame (4 pixels; p2:2490-2513), reached
  in about 64 frames. Reverse (SPACE, on a fresh press) flips the thrust's direction, not
  the velocity. A and Z move it 2 rows a frame, within Y 9-194. The view scrolls to keep it
  at column 15 facing right, 59 facing left, catching up at &80/256 a frame on top of the
  ship's speed (p2:2521-2549).
* **The laser** (`key_fire`/`do_laser`, p2:940-1129): RETURN, on a fresh press; up to 4
  beams from the nose (Y - 6); the head 4 columns a frame and the tail 1, both fixed to the
  world as the screen scrolls; it dies at the screen's edge; it kills one unit (within 0-7
  rows and 4 columns) and goes. It can't hit bullets or mines (slots 2-31 only), nor units
  warping in or exploding.
* **The smart bomb** (TAB, p2:1557-1623): uses a bomb, flashes the screen white for 2
  frames, and kills and scores every unit on screen but the humanoids, baiters included. In
  a second pass, swarmers just released from a bombed pod are **moved half a world away**
  (`X_h` EOR &80) rather than killed (p2:1603-1616). Mines and bullets survive.
* **Death** (`do_death`, p2:1874-1972): the shrapnel, a 100-frame pause, then `cont_level`
  gives **every surviving enemy and humanoid a new random position and velocity**, warping
  in (p2:3030-3042): abductions and carried men released; swarmers back at `X_h` &80.
* **Collision** (p2:2853-2871): a box, dY within +-7, d-column -3 to +5, tested only when
  the ship's EOR plot overlapped enemy-coloured pixels.
* **The world:** 256 `X_h` (1024 pixels, 6.4 screens). Units wrap vertically between 9 and
  194; humanoids are held at the bottom (`move_unit`, p2:2596-2614). (Inferred, not stated:
  the 256-entry `SurfaceY` landscape is indexed by `(X << 1) >> 8` (`get_ysurf`, p2:4145;
  `_xwin`, p2:3062), each entry 2 pixels wide, so the 512-pixel terrain repeats twice round
  the world.)
* **The scanner** (`mm_update`, p2:869-937): the whole world, 2 `X_h` a pixel, across 64
  bytes (128 pixels); a unit's dot at Y / 4 + 196. The visible screen sits at its columns
  35-45 or so, near the middle. Landers are drawn 2 units to the left.
* **Pause, quit:** P pauses, @ resumes; ESC quits, the score zeroed (p2:4196-4215).

## Levels at a glance

| Level | Humanoids at the start | Landers (batches of 5) | Bombers | Pods | Landers' dX min | `_shootspeed` | `_batch` (frames a tick) | Bonus a humanoid |
|---|---|---|---|---|---|---|---|---|
| 1 | 10 | 15 (3) | 0 | 0 | 10 | 8 | 5 (6) | 100 |
| 2 | carried over | 15 | 4 | 1 | 12 | 16 | 5 | 200 |
| 3 | carried over | 15 | 4 | 3 | 14 | 24 | 5 | 300 |
| 4 | carried over | 15 | 7 | 4 | 16 | 32 | 5 | 400 |
| 5 | **10 (restored; green surface)** | 15 | 7 | 4 | 18 | 40 | 6 (5) | 500 |
| 6 | carried over | **20 (4)** | 7 | 4 | 20 | 48 | 6 | 500 |
| 7 on | carried over; 10 again at 10, 15, ... | 20 | 7 | 4 | 22 (cap) | + 8 a level | + 1 at 10, 15, ... | 500 |

On every level: each pod releases 5-12 swarmers when destroyed; baiters from about 46-51 s,
then every 512 frames; lander batches 512 frames apart (or sooner, the screen cleared or
the humanoids all lost); with no humanoids, every lander arrives as, or becomes, a mutant.

## Against Planetoid Horizons now

For reference when these rules come into the game (none of this is decided):

* **Raiders** in the game spawn from the motherships, one each at the start, then every
  40-60 s, at most 6 at once ([gameplay.md](gameplay.md)); Planetoid's landers come in
  waves of 15-20, in fives 10 s apart, from anywhere. Its later enemy types (mutants,
  baiters, bombers, pods and swarmers) have no counterparts yet.
* **Humanoids:** the game has 24 and loses the planet at 0, without levels; Planetoid has
  10, restored every 5th level, with an end-of-wave bonus.
* **Scoring:** the game already uses Planetoid's humanoid points (500 caught, 500 set down,
  250 a safe landing) and 150 a raider.
