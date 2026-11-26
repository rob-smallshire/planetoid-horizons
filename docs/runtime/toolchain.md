# Toolchain and test harness for the target machine

Status: in progress, 22 November 2026. The game code lives in `game/`.

## The target

* **Host:** BBC Master 128. It runs MOS 3.20, with shadow RAM (LYNNE) for a
  double-buffered 20 KB MODE 2 screen, ADFS for loading, and the 6502 for
  drawing, sound and input.
* **Coprocessor:** the Acorn ARM Evaluation System (AES): an ARM1 at
  6.67 MHz (the 20 MHz crystal divided by three) with 4 MB of RAM, on the
  external Tube. It has no multiply instruction and no coprocessor
  interface. A sequential cycle is 150 ns and a non-sequential one 300 ns,
  and memory refresh steals about 5%. Its control program, the Executive,
  is in ROM and is reached at the `A*` prompt.
* **Real hardware** is available only at a distance: disc images go out,
  and results come back as screen photos or saved files. So every hardware
  disc is self-checking (it prints a compact report), and the same disc runs
  in the emulator for comparison.
  The real Master boots from a Gotek, which reads ADFS L `.adl` images, so
  the discs we build go to it unchanged. The first hardware disc should be
  Hello AES on its own, which also confirms the Gotek reads the image.

## Tools

| Tool | Where | Use |
|---|---|---|
| Beebium 0.22.1 | `/Applications/Beebium.app`, source `~/Code/beebium` | Emulator with a Master 128 (`master-128`) and a Python client (`beebium` on PyPI) |
| AESulator 2.0.0 | `~/Code/AESulator` | The AES as a Beebium coprocessor plugin, with cycle-calibrated timing and a debugger reached through the Python client |
| Beebium 0.22.1 + AESulator | `~/Code/beebium-aes` (a local clone at tag v0.22.1, built by AESulator's `tools/plugin-build.sh`) | The servers with the AES plugin. AESulator is documented against 0.20.1; this is the first build against 0.22.1 |
| Executive ROM | `~/Code/b-em/roms/tube/ARMeval_100.rom` | Executive 1.00 (6 June 1986), SHA-1 `74af1e9f…`. AESulator boots it and has a facts file for it. Not in the repository |
| GNU binutils 2.45 | `arm-none-eabi-as -mcpu=arm2` | Assembler and linker for ARM2. It rejects ARM3's SWP but accepts MUL, which the ARM1 lacks, hence the linter |
| ARM1 linter | `game/src/phgame/arm1lint.py` | Decodes every instruction word and rejects what the ARM1 lacks; warns on its known bugs |
| oaknut 13.6 | `oaknut-adfs` on PyPI | Builds ADFS L (`.adl`) discs for the Master |
| beebasm, py65 | `~/Code/beebasm`, PyPI | 6502 assembly and fast 6502 unit tests |
| Stratagem | `~/Code/stratagem` | Precedent for the host and parasite split, with measured Tube costs (`docs/tube-prototypes.md`) |
| Second Processor Elite | `~/Code/elite-source-code-6502-second-processor` | Precedent for streaming drawing commands: polylines over OSWRCH (`elite-z.asm`: `BEGINLIN`, `ADDBYT`, `LOIN`) |
| NJ's 3D renderer | `~/Code/bbc-micro-3d` | Line routines for MODE 4 and 5, with cycle counts. We use and adapt them, crediting Nick Jameson (decisions.md, 22 November 2026) |

## The Beebium preset

`game/presets/planetoid-master-128-aes.json` describes a Master 128 with
`acorn-aes-coprocessor` on the external Tube (`rom`: the Executive above;
`ram`: 4 MB). The server that runs it must have the plugin: either the one
built in `~/Code/beebium-aes`, or another 0.22.1 server given its plugin
directory with `--extension-dir`. The Beebium app can also be pointed at the
built servers in *Settings > Configure Beebium*.

## ARM1 rules the linter enforces

**Errors:**

* MUL and MLA (ARM2); long multiplies (ARMv3M);
* SWP (ARM3);
* coprocessor instructions;
* MRS, MSR, BX and halfword or signed transfers, decoded as TST, TEQ, CMP
  or CMN without the S bit, or as halfword forms;
* LDM of the user registers from a privileged mode;
* the NV condition.

**Warnings:**

* the undefined-instruction class;
* the ARM1's known bugs: a flag-setting logical operation whose carry
  comes from RRX, or from ROR by a register; LDM^ with writeback.

## Running ARM programs under the Executive

Learned from "Hello AES" (`game/arm/hello.s`) in the emulator. These still
need confirming on the real board.

* A file whose load and exec addresses are in the ARM's space (here
  `&8000`) is loaded across the Tube by the host's ADFS when you `*RUN` it.
  The Master boots with no ADFS directory selected, so `*MOUNT 0` comes
  first, or a `!BOOT` on a real disc.
* `*RUN` enters the program in **user mode**. R13 is not a usable stack,
  so set up your own. R14 points into the Executive, but `MOV PC, R14`
  starts the program again instead of returning to the prompt.
* End a program with **`SWI &11` (Exit)**. It prints "Finished after n.nn
  sec." and returns to `A*`.
* `SWI &0` is WriteC (the character in R0). The other Executive SWIs used
  by AESulator's tests are &6 Byte, &7 Word, &9 Args, &A BGet, &B BPut and
  &D Open.

## The test harness

`game/src/phgame/`:

* `armbuild` assembles, links and lints a program.
* `disc` writes an ADFS L disc.
* `emu.Machine` launches the preset. It boots to `A*`, types commands, reads
  the MODE 7 screen and gives access to AESulator's debugger: breakpoints,
  registers and the ARM's RAM.

Run the tests with:

    cd game
    BEEBIUM_AES_SERVER=~/Code/beebium-aes/build/src/server/beebium-server uv run pytest

The suite runs in parallel (pytest-xdist, `-n auto --dist loadgroup` in pyproject.toml;
`-n0` for serial): each emulator test launches its own Beebium server. The play discs are
built once a session (tests/conftest.py), and the tests that need a game share one quick-disc
machine, Shift-Break'd and loaded once (`xdist_group("quick")`, so on one worker): each gets
a fresh game from Escape and SPACE (the game's quit and start) rather than a cold boot. Use
`quick_play` (the machine at its MODE 7 screens) or `new_game` (a fresh game running) for a
new test of the game, and cold-boot only to test booting or loading itself.

Without `BEEBIUM_AES_SERVER` the emulator tests skip, and the linter and
build tests still run. Beebium resolves a relative path given alongside
`--preset` (such as `--floppy`) against the preset's directory, so the
harness always passes absolute paths.

## Hardware discs

`uv run python -m phgame.hwdiscs` writes self-running discs to
`game/build/hw/`. Each has boot option 3 and a `$.!BOOT` that EXECs its
commands, so the only steps at the machine are selecting the image on the
Gotek and pressing Shift-Break. The test suite boots each disc the same way
in Beebium.

The play discs load behind a title screen. `!BOOT` is `*RUN LOADER`
(`host/loader.asm`, at &2C00; HFRAME at &1600): MODE 1 with every colour black, `*LOAD TITLE`
(the picture, `phgame.title`, to &3000), the palette set, then its table of
steps, filling the bar on the right before each in proportion to the bytes
loaded: the music's bank and the sprites' in chunks (`*LOAD` each to &0E00,
then copied into its bank: `*SRLOAD` is eight times slower), the title music
started as soon as its bank is in, `*RUN HFRAME`,
`*LOAD PLAY00` to `PLAY18` (the packed ARM program in parts, each to its
own address in the ARM's memory), and, with the bar full, `*RUN PLAY19`,
which starts the ARM. The picture stays while the ARM unpacks the program
(about 6 s), until the host's MODE 7 keys screen (host/session.asm).

| Disc | Checks | Expected screen |
|---|---|---|
| `hello-aes.adl` | the Gotek reads our `.adl`; ADFS loads across the Tube into the ARM; `SWI &0` WriteC; `SWI &11` Exit | banner, `*RUN HELLO`, `Hello from the ARM1`, `Finished after 0.0x sec.`, `A*` |
| `frame-aes.adl` | the whole terrain pipeline at the real machine's speed | about 20 s of red terrain flying past, then `FRAMES=&00FA CS=&nnnn`. Beebium gives CS=&07D0 (2000 cs: 12.50 fps, the host's lock; 15.09 fps unlocked); the real CS is what we want |
| `orbit-aes.adl` | `frame-aes` looping for ever: a demo | the terrain orbit until Break |
| `live-aes.adl` | the ARM rendering every frame itself, at the real machine's speed | a second's pause, the orbit once, then `FRAMES=&00FA CS=&nnnn`. Beebium gives CS=&07D2 (2002 cs: 12.49 fps, the lock; 15.34 fps unlocked) |
| `live-orbit-aes.adl` | `live-aes` looping for ever: a demo | the live orbit until Break |
| `fly-aes.adl` | the ship's flight and the chase camera worked out on the ARM, every frame rendered from them | the ship and the humans (sprites, from sideways RAM) and the terrain as the prototype's demo flies it at 1.36 R, 250 frames, then `FRAMES=&00FA CS=&nnnn`. Beebium gives CS=&0813 (2067 cs, 12.09 fps: the ARM overruns 80 ms on some frames at this height) |
| `fly-demo-aes.adl` | `fly-aes` for ever: a demo | flying until Break |
| `play-aes.adl` | the game: the host reads the keys and sends them to the ARM | the title screen, its bar filling as the game loads (about a minute); then the MODE 7 keys screen and the Hall of Fame in turn every 8 s; SPACE starts the game, as you fly it: L fires, H shows and hides the scanner and HUD; Z/X bank, K/M climb/descend, Space thrust, C reverse. Three lives lost: GAME OVER for 2 s, then the Hall of Fame (type a name for a score above 1000, Return), and SPACE plays again. Break to stop (the Hall of Fame is lost) |
| `play-quick-aes.adl` | `play-aes` with quick levels (a raider a mothership) | as `play-aes`; Z X H (H pressed while Z and X are held, attacking) loses the planet |
| `stream-aes.adl` | host code runs from `*RUN` of an `&FFFF2000` file; raw R1 stream, ARM to host, 16 KB; the real host's speed | `HOST EOR=D2 CS=&0012`, `ARM  EOR=D2`, `Finished after ...`. The two EORs must match; CS is the time in hex centiseconds (18 in Beebium) |

## ARM timing in the emulator

`phgame.armtime.ArmBench` pokes a routine into the ARM's RAM, sets its
registers, and counts ticks (50 ns) from a start label to an end label.
It does not use the Executive. `Debugger.measure` is not used, because
AESulator's debugger never reports its first leg, a run to the PC it is
already stopped at.

The measurements, from `arm/bench/calibrate.s` and checked by
`tests/test_arm_timing.py`, match AESulator's documented model:

| Item | Ticks |
|---|---|
| S (sequential) cycle | 3 |
| N (non-sequential) cycle | 6 |
| I (internal) cycle | 3 |
| Data processing | 1S |
| Taken branch | 2S + 1N = 12 |
| LDR | 1S + 1N + 1I = 12 |
| Refresh | 9 ticks in every 192 (+4.7%) |
| Extra for a Tube register access | +6 |

Straight-line ALU code runs at about 6.4 million instructions per second.
The ARM's side of the Tube costs 0.6 µs a byte at most, so the host's 6502
sets the speed of every transfer.

## The Tube, ARM to host, without the MOS

`host/hstream.asm` and `arm/stream.s`, with the test in
`tests/test_tube_stream.py`.

* **Starting host code.** The Executive's `*RUN` of a file with
  `&FFFFxxxx` load and exec addresses runs it on the host. That is how the
  game's host half gets installed.
* **Handing over.** The host hooks WRCHV. When a magic byte arrives through
  the MOS's normal OSWRCH path, the handler takes over R1, the parasite's
  24-byte FIFO to the host, and reads a counted stream by polling the
  status register. No interrupt is involved on either side. The ARM writes
  `&1000004` (R1 data) after testing bit 6 of `&1000000` (room in the
  FIFO).
* **Cost.** **22.0 host cycles a byte**, against a loop minimum of 21. Of
  those, 10 are the read itself (`BIT`, `BPL`, `LDA`); the rest are the
  test's checksum and loop counter. The ARM fills the FIFO about four times
  as fast as the host empties it, so the host never waits. Through OSWRCH a
  byte costs about 90 cycles (Stratagem's figure), so the raw path is about
  four times cheaper.
* **For the game.** A 25 Hz frame gives the host 80,000 cycles. A line sent
  as 4 bytes of endpoints costs the host about 40 cycles to receive, which
  is small next to drawing it. So Tube bandwidth is not what limits the
  frame rate; the host's drawing is.

## Terrain frames on the target (emulated)

`host/hframe.asm`, `arm/frame.s` and `tests/test_frames.py`.

The ARM streams one recorded orbit of planetoid-1's terrain
(`game/data/terrain-mode2.bin`: 250 frames, 72.6 lines a frame on average,
159 at most) over the raw Tube. The host's frame:

1. Receive the whole frame into buffers (so a live ARM can start the next):
   the lines, then the clear for the buffer it goes into.
2. Clear the cells the clear names in the back buffer: the character cells
   the frame drawn there last time could have touched, as runs (screen
   address, cells), with an unrolled `STA (zp),Y`. (The first frames, or
   more than 200 runs, clear it all.)
3. Draw the lines with `line2`.
4. Wait for vsync (OSBYTE 19) and flip the buffers through ACCCON:
   bit 0 picks the buffer shown, bit 2 the one the CPU writes.

![A terrain frame drawn by the emulated Master 128 and AES](../images/target-terrain-frame-beebium.png)

* **Measured:** 250 frames in 16.3 s, **15.31 fps** (13.0 when the host
  cleared every row below the highest line, and drew each line as it
  arrived).
* **Clear:** about 34k cycles (63k for every row below the highest line;
  110k for the whole 20 KB).
* **Draw:** 48–93k cycles; reading the frame 6–15k.
* **Exactness:** frame 249, left in main RAM, matches py65 drawing the same
  lines pixel for pixel. So the Tube transfer, the clear and the flip
  corrupt nothing.
* **The cells to clear** (`phgame.dirty`, and `arm/dirty.s` exactly): for
  each pixel along a line's major axis, the cells of both floor and ceil of
  the exact minor coordinate. Any Bresenham line, `line2` among them, puts
  its pixel at one of the two (`tests/test_dirty.py` checks `line2` in
  py65), so the set holds every byte written, and is about 12% larger than
  the cells actually drawn. The recorded orbit's stream carries them from
  Python.
* **Tried and dropped:** `line2` recording the runs as it draws (where a
  line enters and leaves each character row) frees the ARM of the work,
  but the runs are per line and overlap: the host's frame grew by about
  18k cycles, the headroom sprites will need.

## Multiplying on the ARM1

`game/arm/qsmul.s` and `tests/test_arm_math.py`. The ARM1 has no MUL, but
the AES has 4 MB, so it uses quarter squares:

    a·b = q(a+b) − q(a−b),   q(n) = ⌊n²/4⌋

This is exact, because a+b and a−b have the same parity. A 512 KB table
covers |n| ≤ 65534, so operands are signed 16-bit (|a|, |b| ≤ 32767) and the
product is a full 32 bits.

* **The table:** built by the ARM at start-up in 165 ms, using
  q(n+1) = q(n) + ⌊(n+1)/2⌋.
* **A multiply inline:** 2 ALU instructions, 2 scaled-register loads and a
  subtract, **33 ticks (1.65 µs)**. A 16-step shift-and-add takes 402
  ticks.
* **Budget:** at 13 fps the ARM has 77 ms a frame, about 46,000 such
  multiplies. Transforming and projecting a few hundred visible vertices
  takes a small part of that.

## The renderer on the ARM

`game/arm/render.s`, `game/src/phgame/render_ref.py` (the reference),
`game/src/phgame/armgeom.py` (the data), `tests/test_arm_render.py` and
`tests/test_live.py`.

The ARM computes each frame's line list itself, bit for bit as the integer
reference does. The reference matches labs' float horizon-owner renderer to
0.09% missing and 0.03% extra pixels over the orbit.

1. **Bins:** 96 cube-map cells of faces. Each has a normal cone (axis,
   spread, least offset): three multiplies with the world-space eye show
   when no face in it can face the eye, before anything is transformed.
   Then its bounding sphere is tested against the frustum, noting the side
   planes it straddles. Faces in the visible bins get the back-face test.
2. **Edges:** a front face in a bin across the left, right or bottom plane
   is tested by its own sphere against that plane, in world space (the
   plane's vector is made once a frame). The other front faces' edges are
   transformed (cached per vertex, with a 5-bit outcode), clipped in camera
   space and projected. An edge put on screen lists its front faces' groups.
3. **Order:** each listed group's key is its largest squared distance from
   the eye. The groups are sorted by (key, gid) by insertion, starting from
   last frame's order.
4. **Skyline:** per group, nearest first, pass 1 samples each new drawable
   edge (one sample per major-axis pixel), keeps the visible runs, and
   lists the samples above the skyline. Pass 2 lowers the skyline with
   those, and walks only the undrawable edges, recording each column's owner
   face. No other sample can change the skyline, so this is exact.
5. **Owner test:** a sample below the skyline is still drawn if the
   column's owner face cannot hide it. Along an edge, the plane's h/z is
   affine in the screen, so the part the face cannot hide is one range of
   the major axis, found from the ends' sides. The ARM makes it again only
   when the owner changes (about 90 times a frame, against 650 tests).

The culling funnel, per frame on average over the orbit:

| | Before | Now |
|---|---|---|
| Bins transformed for the frustum test | 96 | 40 |
| Bins in view | 37 (16 with a front face) | 21 |
| Edges scanned for candidates | 800 | none (front faces' edges) |
| Candidate edges | 248 | 180 |
| Vertices transformed | 177 | 129 |
| Groups ordered and scanned | 72 | 34 |
| Pass 2 samples | 2966 | about 1700 (replayed, or walked) |

* **Per frame (emulated, consecutive frames):** stage 1 (1 and 2) 25–30
  ms, ordering about 1 ms, the skyline 25–29 ms: about **56 ms**, from
  76–90 ms. A profile single-stepping the ARM (every instruction's ticks,
  by label) found where to cut. Stage 1 also keeps each face's front test
  and each bin's horizon test while they must hold: the eye moves at most
  1023 a frame (the chase camera's worst is about 740), so
  |n.eye - offset| >= k 2^24 cannot change sign for k frames; a clock that jumps when the eye moves further ends them all.
* **Live:** `arm/live.s` renders a frame, copies it (lines, then the clear
  for its buffer) to a send buffer, and works out the frame's own dirty
  cells (`arm/dirty.s`, 6–7 ms) while sending, through `pump`, whatever R1
  has room for. **15.61 fps**; the last frame matches the reference pixel
  for pixel. The ARM is the limit: 56 ms rendering, about 7 ms on the dirty
  cells and 2.6 ms writing the 480 or so bytes to the Tube (about 5 us a
  byte on the ARM's side, room or not). The host works about 103k cycles of
  the 130k a frame.
* **Where the time goes:** memory. An N cycle is twice an S cycle, so each
  load costs as much as four ALU instructions. The skyline's sampling is
  about 3.5 µs a sample in each pass.

## Flight and the chase camera on the ARM

`game/arm/flight.s`, `game/src/phgame/flight_ref.py` (the reference),
`tests/test_flight.py` and `tests/test_arm_flight.py`.

The ship flies as the browser prototype's does ([gameplay.md](../gameplay.md)):
great circles at a radial altitude, banked turns, thrust and reverse decaying
to a hover, eased climb, and the chase camera with its yaw locked to the
heading.

* **Integers.** Unit vectors are 1.28 in 32 bits: in 1.14, a tick's small step
  (0.004 rad) moved a component by about 65 units, a percent off every tick.
  A 1.28 vector times a 16-bit number is the sum of its 14-bit halves'
  products. Easing factors are 0.16, rounded.
* **Ticks.** 25 Hz as in the prototype; the target runs two a frame at 12.5
  fps, so the dynamics are the prototype's tick for tick.
* **The camera.** With its yaw locked, the prototype's look-at reduces to
  f = h cos p - u sin p, r = h x u, up = r x f. The pitch p is a table of the
  ship's smoothed clearance, blended towards the low camera's by k (a table of
  the camera's altitude: decisions.md, "a camera that levels with the ship"),
  less a term in its smoothed rate of climb; its sine and cosine come from
  tables. The eye's height and distance behind blend by k too. Tables and
  constants are written from `flight_ref` into the build (`flight-tables.s`).
* **Soft landing** is in the tick, after the ground's lookup: slower than
  0.05 rad/s, touching the terrain sets the ship on it (`FL_LANDED`: the
  sprite and the beam level); the rate of climb the camera follows is the
  altitude's change after it (`FL_RATE`).
* **Against the prototype.** `tests/oracle/prototype_flight.mjs` runs the
  prototype's own `game.js` headless under Node. Over 510 ticks of thrust,
  turns, climbs and reverse, the integer model stays within 0.0006 of its
  position, 0.0027 R of its eye and 0.0015 of its view direction.
* **On the ARM.** Exactly the reference (950 scripted ticks, among them
  landings and holding at the ceiling); a tick takes at most 0.38 ms.
* **Live.** `live.s` with FLY flies the ship by the prototype's demo keys
  until the host sends real ones, at 1.36 R (the route clears every mountain
  by 0.045 R; nothing stops the ship yet): **13.02 fps**. The chase camera sees more
  terrain than the recorded orbit did: 78 lines a frame on average at 1.38 R
  (155 at most), against 57.

## The terrain's height on the ARM

`game/arm/radial.s`, `game/src/phgame/radial_ref.py` (the reference) and
`tests/test_arm_radial.py`.

The planetoid is star-shaped and a union of convex solids (the core, and a
solid per pyramid), so along a unit direction d its radius is 1 / g(d): g is
the smallest gauge of the solids that apply, a gauge being the largest m . d
over a solid's planes (m = n / h), and a pyramid applying only inside its
four walls. This is labs' exact radial index (`radial_index.py`), the one the
prototype uses for its altimeter, collisions and occlusion.

* **Export.** `phgeom game-geometry` writes the index into the game's geometry:
  gauges and walls in 1.14, and for each of 32 x 32 cells a cube face, the
  core facets and pyramids whose footprints might reach it. The lists are
  widened by a margin of 2e-3 rad, because a query's direction is rounded to
  1.14 and may land in a neighbouring cell. It also writes 500 sample
  directions with their exact radii.
* **A query.** The cell (the face of the largest coordinate, then one division
  for each of i and j), about 7 core dot products and 2 pyramids' walls and
  gauges, and a division: at most 0.38 ms on the ARM.
* **Accuracy.** Within 1.7 world units (8192 a radius) of the exact radius over
  46,000 directions, 6,000 of them on cell boundaries; and within 0.0002 R of
  the prototype's own heights along its flight.
* **On the ARM** exactly the reference. The index is position-independent
  (offsets from its start): 263 KB, mostly the cells' lists, a word an entry
  (the ARM1 has no halfword loads).
* **Used** by each flight tick for the ground beneath the ship (the camera's
  clearance, and next the altimeter and collisions).

## Keys, host to ARM

`host/hframe.asm` (`send_keys`), `arm/live.s` and `tests/test_live.py`.

* **Host.** After each flip, the eight game keys (Z X K M Space C L ;, bit 0
  up) by OSBYTE 129 with their negative INKEY codes, one byte, written to R2
  when R2 is free. About 0.2 fps of the recorded orbit's rate; a direct scan
  of the keyboard would be cheaper.
* **ARM.** Before a frame's two flight ticks, the byte in R2 if there is one:
  no waiting. R2 rather than R1 because R2 raises no interrupt on the ARM's
  side, so the Executive cannot take the byte.
* **Ending.** When the ARM's frames end (&FF on R1), the host writes &FF to
  R2, and the ARM reads R2 until it sees it, so no key is left in R2 when the
  Executive has the Tube back.

## Sprites

`game/src/phgame/sprites.py`, `host/sprite.asm`, `arm/sprite.s`,
`tests/test_sprite.py` and `tests/test_live.py`.

* **Data.** `phgeom game-sprites` writes the prototype's own pre-rendered
  sprites (every kind, size step and rotation) to `game/data/sprites.json`.
  `phgame.sprites` trims them to their pixels.
* **Host form.** A MODE 2 byte holds two pixels, so each sprite has a variant
  for an even x and one for an odd x: a mask and a data byte a screen byte,
  drawn screen = (screen AND mask) OR data. The table (eight bytes a variant:
  its addresses, size and sideways RAM bank) heads bank 4; the variants fill
  bank 4 after it, then banks 5 to 7, a file each `*SRLOAD`ed by the boot
  (85 sprites, 20.8 KB: banks 4 and 5). `draw_sprite` pages the table's bank
  in at &8000, then the variant's, then puts back the one that was in. The
  host's line and run buffers moved to &0E00-&15FF to make room in the
  program. (The flying programs leave out the recorded orbit's poses, 12 KB,
  so the discs hold the second bank's file.)
* **The ship's sprites** come from its 3D model (labs `shipmodel`, after
  Planetoid's own ship; decisions.md): 45, three views (the camera's
  elevation above the ship: about 27, 18 and 10 degrees, chosen by
  `flight_ref.view_step` from its height above the ship and distance behind,
  lag and all, at 22.5 and 14 degrees; `FL_VIEW`), three pitches, five banks.
* **Cost.** A ship sprite takes 1,300-5,100 host cycles (py65, every sprite at
  both parities and across character rows, pixel for pixel; the nose-up views
  are the tallest, 22 rows).
* **The ship.** The ARM projects the ship's point with the renderer's own
  projection and picks the sprite as the prototype does: level, climbing or
  diving by the climb rate (a quarter of the maximum either way), and the
  nearest of the five rotations to 30 degrees times the bank. It lands within
  a pixel of the prototype's own projection. Only a sprite wholly on the
  screen below the scanner is sent.
* **The stream.** After the lines: a count, then left, top, sprite number a
  sprite. The ARM adds each sprite's rectangle of cells to the frame's dirty
  cells, so the next clear of that buffer takes it away.

## A steady 12.5 fps, and the headroom

The host flips at a vsync at least four after the last flip (`FRAME_VSYNCS`;
the MOS counts vsyncs down in &0240), so frames come every 80 ms, or 100 ms
when one is late. Measured per frame in Beebium while the ship flies the
demo route (`headroom` measurements: each processor's phases by debugger
cycle counts):

| | at 1.2 R (the prototype's start) | at 1.36 R (the demo route) |
|---|---|---|
| host: read, clear, lines, sprite | 90k cycles (45 ms), at most 108k | 102k (51 ms), at most 114k |
| host: spare in 160k | **about 70k cycles (35 ms)** | about 58k |
| ARM: fly and render | 61.3 ms (at most 69.3) | 71.8 ms (at most 80.5) |
| ARM: dirty cells and sending | 10.4 ms | 12.5 ms |
| ARM: spare in 80 ms | **about 8 ms** (a frame now and then over) | none: about 84 ms, 12.18 fps |

The terrain's cost grows with altitude, because the camera pulls back with
the ship's clearance and sees more: about 54 lines a frame at 1.15 R, 58 at
1.2, 79 at 1.36 and 90 at the 1.45 ceiling (147 at most).

* **Host.** A ship-sized sprite costs 2-3.5k cycles, so about 70k spare is
  room for some 20 or more sprites a frame.
* **ARM.** The limit. Game logic (raiders, humans, bombs) is a few hundred
  microseconds, but sprite occlusion must not march lines of sight through
  the terrain index as the prototype does (about 0.4 ms a step): testing each
  sprite against the skyline at its depth in the front-to-back pass costs
  next to nothing.

## Humans

`game/src/phgame/humans_ref.py`, `arm/humans.s`, `tests/test_humans.py` and
`tests/test_live.py`.

* **Where.** The prototype's 24, on low ground (its seeded choice, exported by
  `phgeom game-geometry`), standing on the terrain (`radial_ref.radius`).
* **Which sprite.** As the prototype: a size step (4, 6, 8 rows) by depth,
  the rotation nearest the radial's direction on the screen, anchored at the
  feet; drawn whole (feet on the screen, sprite wholly below the scanner), far
  to near, before the ship; at most 12, the nearest. The sprite numbers follow
  the ship's: 15-29 (`phgame.sprites.game_sprites`).
* **Hidden or not**, exactly (decisions.md): the segment from the eye to a
  point 0.006 R above the feet against the core (the plane beneath the
  human; else the segment's lowest point: inside the core's inscribed sphere,
  or beneath every core plane of its cell) and the human's blockers (fixed:
  the pyramids not wholly in its shadow, about 12), each clipped by its walls
  and gauge planes in an order fixed per blocker (those the human is farthest
  outside first: most fail the first).
* **Culls that change nothing drawn**: a human beyond the horizon of the
  core's inscribed sphere (one dot product a human against a threshold made
  once a frame with one square root) is hidden by the core and skipped; most
  are. The feet are tested against the screen's edges before projecting (the
  projection clamps).
* **Cost** (ARM, along the demo route at 1.2 R): 0.6 ms with no human in view,
  a mean of 1.7 ms, at most 4.2 ms. A human sprite on the host: 400-1,200
  cycles. The host draws its sprites from a 16-entry list (`MAX_SPRITES`);
  the sprite file (30 sprites) is 4.8 KB of the bank.
* **Exact**: the ARM's sprite list equals `humans_ref.frame_humans` over 25
  demo-route frames, and the fly demo's last frame (3 humans and the ship) is
  pixel-exact on the host.

## The game

`game/src/phgame/game_ref.py` (the frame), `objects_ref.py` (raiders, moving
humans, effects), `hud_ref.py` (scanner and HUD); `arm/game.s`, `humans.s`
(`object_sprites`, `effect_lines`), `hud.s`; `tests/test_game.py`,
`test_objects.py`, `test_live.py`. Each ARM routine matches its reference bit
for bit (the game's whole block frame by frame in four scenarios; the frame's
sprites and the lines after the terrain over 500 frames of play), and the fly
demo's last frame is pixel-exact.

* **The game's frame** (12.5 Hz, the prototype's rates doubled a step), after
  the flight's two ticks: the HUD's toggle (H); the ship (the laser's timers;
  dead: its return 2 s on at max(1.25 R, ground + 0.1 R), invulnerable for 2 s;
  flying: L fires, below the terrain it dies, low with cargo it delivers);
  spawning raiders from the motherships' lowest points (one each at first,
  then every 40-60 s, at most 6); each raider (seek the nearest free human,
  take it, carry it to the nearest mothership's dock, or patrol; within 0.035 R
  of the ship both die); the humans (held by the tractor beam, falling,
  cargo); the particles. The live program flies the ship only while it lives.
* **The laser** (Planetoid's: docs/planetoid-death-and-laser.md): a beam fired
  every 3 frames at most into one of four slots, from the ship 0.5 R straight
  along its nose (the heading; tilted 12° with the nose-up and nose-down
  sprites), as long as the terrain lets it be (12 exact inside-the-terrain
  tests, then 3 halvings), fixed where it was fired. Each frame (`beams_frame`)
  its head runs out 0.125 R and its tail 1/4 of that; the nearest raider
  within 0.03 R of the head's new stretch is hit, and the beam ends there. It
  is drawn from tail to head in logical colour 12, which the host steps
  through Planetoid's FlashPal, and broken into Planetoid's lit runs for 32
  pixels (along its major axis) from where it was fired (`stipple`).
* **The ship's death** (Planetoid's): G_DEAD counts 52 frames: the
  background white for the first (logical 0), the ship flashing red and white
  for 12 (its hull is logical 14), 15 of shrapnel (32 blocks, sprite 87, in
  logical 15, red from the 11th) moving on the screen from where it died, 25
  more. The ARM sends the frame's colours for 0, 14 and 15 as pseudo-lines
  (x0 254, logical, physical), applied by the host at the flip.
* **Humans** keep their positions in the game; one that has moved (fallen,
  delivered, held, cargo) is drawn as a moving object, its hiding tested by the
  boxes (as the raiders') rather than its fixed blockers.
* **Colour**: a line with x0 = 255 sets the colour (its y0) for the lines
  after it. After the terrain: the motherships (yellow, green), the ground
  cross (cyan), the laser, the tractor beam (cyan), the particles (by colour),
  then the HUD.
* **The HUD** is about 90 lines (glyphs as few segments as a greedy cover
  finds; contacts grouped by colour); while it shows the terrain is clipped
  at row 32 (`CTX_TOP`).
* **Cost** at 1.2 R with the HUD: the ARM about 92 ms a frame (rendering 60,
  the rest 32: motherships, humans, objects, effects, HUD, dirty cells), the
  host about 140k cycles: about 11 fps. The fly demo at 1.36 R: 9.29 fps with
  the HUD, 11.23 without (decisions.md: frame drops accepted for now). The
  costliest single frames are explosions (30 particles: up to 7 ms) and falling
  humans (a terrain lookup each).
* **Known issue**: on about 1 frame in 100 of the demo route the ARM's terrain
  differs from `render_ref`'s by a pixel or two missing from a line (it
  predates the game; `tests/test_objects.py` counts it). To look into.
