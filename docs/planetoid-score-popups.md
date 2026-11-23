# Planetoid's floating score popups

Research notes on the flashing "250" and "500" of Acornsoft Planetoid (Neil
Raine, 1982), from the disassemblies at `~/Code/planetoid-disasm` (rainbow's:
`e00.asm`, `planet2.asm`, `2ba0.asm`, `equ.asm`) and `~/Code/planet`, for
bringing them into the game unaltered.

## The images

`img250` (&10BE) and `img500` (&10CE), sprites #9 and #10 (`S250`, `S500`),
are each 10 x 8 MODE 2 pixels: 40 bytes, five byte-columns of eight rows.
They overlap: `img500` starts 16 bytes (two byte-columns) into `img250`, so the
two share their "50". Each digit is drawn in its own logical colour, 1, 2 or 3
(here `.` is transparent):

```
250            500
..........     ..........
..........     ..........
.333222111     222111333.
...32..1.1     2..1.13.3.
.3332221.1     2221.13.3.
.3....21.1     ..21.13.3.
.333222111     222111333.
..........     ..........
```

The digits are 3 pixels wide and 5 rows tall, on rows 2-6 of the 8.

## The colour cycling

Logical colours 1, 2 and 3 are `PAL_ROT1`-`PAL_ROT3` (`equ.asm`). Every 4th
frame `next_frame` (`planet2.asm`, `rotatepal`) sets them from `RotColour`
(`2ba0.asm`: red, yellow, blue), each one place on from the last, and
starts the next step two places on. So the three colours move up the logical
colours, 1 to 2 to 3 to 1. Across the digits (250: colours 3 2 1 from the left;
500: 2 1 3) they chase from right to left:

| step | 1 | 2 | 3 | "250" | "500" |
|---|---|---|---|---|---|
| 0 | red | yellow | blue | blue yellow red | yellow red blue |
| 1 | blue | red | yellow | yellow red blue | red blue yellow |
| 2 | yellow | blue | red | red blue yellow | blue yellow red |

Planetoid runs at 50 frames a second (one a vsync, `wait_vsync`), so it steps
12.5 times a second and the cycle repeats every 0.24 s.

## When they appear

* **500**: the ship catches a falling human in mid-air (`collision`,
  `cllhh`: the human becomes the ship's hiker); and a carried human is set
  down, when it reaches the ground under the ship (`manfall`, `rescued`).
  Each adds 500 to the score.
* **250**: a falling human lands safely by itself, uncaught, falling slower
  than 5 (`falling`, `landsafe`). It adds 250.

Raiders and other enemies score through `score_unit` without a popup.

## How they behave

`score500` and `score250` add the points, then `spawn_misc` takes a free slot
(one of three, 34-36, shared with the enemies' bullets and mines), placed like
a bullet from the human's position (`shoot_id`: one right, 4 below), and
`spawn_score` sets it up:

* 12 up and one back left: 8 units above the human (Y is up), at its X;
* moving horizontally at half the ship's velocity (`dX = dX_ship / 2`), not
  vertically: with the screen scrolling with the ship, it falls behind at half
  the ship's speed;
* `ai_object` ages it a frame at a time and erases it at 160 frames: 3.2 s.

They are excluded from collisions (`collision`, `cllnext`: units 9 and up).
If no slot is free, the points are still scored but no popup appears.

## Bringing them into the game

* **The image**: exactly as above, 10 x 8, as a host sprite. It could be drawn
  at the human's projected position, unscaled (as the ship is), on top of
  everything, without hidden-line or terrain tests.
* **The colours**: the game's MODE 2 logical colours 0-7 are fixed (the
  terrain is 1, red), but the host never touches the palette and colours 8-15
  are unused. The digits can use 9, 10 and 11, and the host can rotate their
  physical colours through red, yellow and blue, one step a frame (the game's
  12.5 fps is Planetoid's step rate), with three ULA palette writes (&FE21) at
  the flip. That needs the sprite format to allow logical colours above 7
  (`sprites.mode2_bits` masks to 0-7, with 8 meaning opaque black).
* **Lifetime**: 3.2 s is 40 of the game's frames.
* **Movement**: Planetoid's is a screen-space drift that falls behind the
  ship. In 3D the nearest equivalent is to fix it in the world where it
  appeared, 8 rows above the human, and let the camera carry on past it.
* **Scoring** (a decision for the user): Planetoid gives 500 for a catch in
  flight, 500 for a delivery, and 250 for a human that lands safely on its
  own. The game (after the prototype) gives 250 for a catch (the tractor
  beam taking a human as cargo), 500 for a delivery, and nothing for a safe
  landing.
