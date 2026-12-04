# Hand-drawn sprites

One text file a sprite: a row of text is a row of pixels, a hex digit (0-9, A-F) a MODE 2 pixel.
Pixels are twice as wide as they are tall. The digit is the pixel's colour:

| Digit | Colour |
|---|---|
| `.` or `0` | transparent |
| `1` `2` `3` `4` | red, green, yellow, blue |
| `5` `6` `7` | magenta, cyan, white |
| `8` | black (opaque) |
| `9` `A` `B` | cycling: each in turn red, yellow and blue |
| `C` | flashing through the bright colours |
| `D` | the level's land colour |
| `E` `F` | white, but red at times as the ship dies |

Keep each file's width and height. The files are placeholders to be replaced.

| File | Size | What |
|---|---|---|
| `raider` | 7 x 8 | the raider (also on the title screen, in red, yellow and green only) |
| `bomber` `pod` | 6 x 8 | enemies |
| `swarmer` | 6 x 4 | enemy |
| `baiter` | 10 x 4 | enemy |
| `score-250` `score-500` | 10 x 8 | the floating scores |
| `tally-attack-wave` `tally-completed` `tally-bonus-x` | 48, 40, 32 x 8 | the words at a level's end |
| `tally-digit-0` to `-9` | 4 x 7 | its digits |
| `tally-human` | 2 x 8 | its humans |

The game scales and leans these itself. After changing `raider` or `bomber`, remake their leaning
copies (the build stops and says so if you forget):

    cd labs/geometry
    uv run phgeom game-sprites -o ../../game/data/sprites.json
