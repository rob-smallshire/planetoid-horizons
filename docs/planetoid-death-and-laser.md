# Planetoid's ship explosion and laser

Research notes from the disassemblies at `~/Code/planetoid-disasm` (`planet2.asm`,
`2ba0.asm`, `e00.asm`, `equ.asm`), for bringing two iconic pieces of Acornsoft
Planetoid into the game. Planetoid runs at 50 frames a second (one a vsync).

## The ship's death

`collision` (`cllsmash`) sets `_dead` and the ship's palette entry; then `do_death`:

1. **The screen flashes white** for one frame: logical colour 0 (`PAL_BG`) is set
   to white, the frame shown, and set back to black.
2. **The ship flashes red and white for 50 frames (1 s)**, stopped (`flashship`:
   every 2nd frame the ship's hull colour, logical 7, `PAL_SHIP`, swaps between
   red and white).
3. **It bursts into shrapnel.** The ship is erased (sound 12) and *every* unit
   slot, all 32, becomes a piece of shrapnel at the ship's centre (the enemies
   are backed up and vanish meanwhile; afterwards they come back). Each piece
   is `imgShrapnel`: 4 bytes of &FF, a block 2 pixels wide and 4 rows tall in
   logical colour 15 (`PALX_METAL`, white: also the bullets', mines' and hull's
   metal). Its velocity is random (`init_dxy` for the ship's type: `dXMinInit`
   2, `dXRangeInit` 7, `dYMinInit` 10, `dYRangeInit` 63, each with a random
   sign, times 8): horizontally 16-72 (in 1/256ths of a byte column, two pixels,
   a frame: 0.13-0.56 pixels a frame), vertically 80-584 (1/256ths of a row a
   frame: 0.3-2.3 rows a frame). So it bursts mostly up and down: over its life
   up to about 34 pixels sideways and 137 rows up or down. It moves in straight
   lines (`ai_ship` = `move_unit`), no gravity.
4. **60 frames (1.2 s) of shrapnel**; after 42 of them (0.84 s) colour 15 turns
   red (`shrapred`), so every piece goes from white to red at once.
5. **A 100-frame (2 s) pause**, then a life is lost and play resumes.

## The laser

`key_fire` (Return) takes one of four beam slots; `fire_laser` starts the beam at
the ship's nose, 6 rows up from its Y, one byte column beyond its front.

* **It is a single row of MODE 2 bytes**, EORed onto the screen from
  `imgLaser` (`2ba0.asm`, &2BFF: 81 bytes, index 0 unused), one byte (two
  pixels) a step away from the ship, the index capped at 79. All its bytes
  are &00 (both pixels off), &10, &20 or &30 (both on) in **logical colour 4**,
  so the beam is that colour, broken by a fixed stipple near the ship and
  solid beyond (pixels from the ship, `X` on):

  ```
  ....XX..X.XX.XXX..XXXXX.XXXX..XX|XXXXXXXX...
  ```

  (the first 16 bytes, 32 pixels, then solid to the far end).
* **Logical colour 4 is `PAL_FLASH`**, which `next_frame` steps every 6th frame
  (0.12 s) through `FlashPal`: magenta, green, cyan, yellow, white, yellow,
  cyan, green, a there-and-back ramp repeating every 0.96 s. (The same colour
  flashes the mutants, pods and other things.)
* **It travels.** Each frame the head paints 4 more bytes (8 pixels) beyond
  where it was, and the tail re-EORs (erases) 1 byte (2 pixels), both adjusted
  for the screen's scroll, so the beam stretches out ahead of the ship at
  400 pixels a second while its back end follows at a quarter of that: the
  stippled start is eaten away over the first 16 frames. The pattern is fixed
  to the screen (the world) where it was fired, not to the ship.
* **It stops** at the screen's edge (all erased), or at the first unit its
  head runs into (`laser_hit`: tested at the head, byte by byte; the unit is
  hit and the beam erased).
* Up to four beams at once, one fired per press of Return.

## Bringing them into the game

The palette carries both effects, as in Planetoid, and the game's logical colours
8-15 are free (9-11 are the score popups'), so:

* **A "metal" colour** (say 15) for the ship's hull white and the shrapnel: white
  normally; red and white by turns while the ship flashes; red when the
  shrapnel turns.
* **A flash colour** (say 12) for the laser, stepped through `FlashPal`.
* **The screen's flash**: logical 0 white for one frame.

The ARM decides when (the death's stages, by frame), so the host needs to be told:
for instance a pseudo-line (x0 = 254, like the colour markers' 255) setting a
logical colour to a physical one for the frame. The shrapnel's 32 blocks are the
host's sprites (2 x 4 pixels: the list grows from 32), unscaled and launched in
the camera's view plane from the ship so that on screen they move as Planetoid's
did; the laser's stipple is emitted as short segments along the projected beam.
