# Planetoid Horizons

[![CI](https://github.com/rob-smallshire/planetoid-horizons/actions/workflows/ci.yml/badge.svg)](https://github.com/rob-smallshire/planetoid-horizons/actions/workflows/ci.yml)

A three-dimensional shoot-'em-up for the BBC Master 128 with an Acorn ARM
Evaluation System. Fly over a small world of pyramids, save its humans from
the raiders, and drive off the motherships.

<p align="center">
  <img src="docs/images/playing.png" width="70%"
       alt="The ship banks over a red wireframe landscape, a green and yellow mothership ahead">
</p>

## Playing

You don't need the real hardware: the
[Beebium](https://github.com/rob-smallshire/beebium) emulator has the whole
machine.

1. [Install Beebium](https://github.com/rob-smallshire/beebium#get-beebium),
   version 0.24.1 or later.
2. Download `planetoid-horizons-v*.adl` from this game's
   [latest release](https://github.com/rob-smallshire/planetoid-horizons/releases/latest).
3. In Beebium, start the machine **Master 128, ARM1 Copro (6.67 MHz)**. Add the
   **Hybrid Music 5000** to it if you want the music.
4. Put the disc in drive 0 and press **Shift-Break**. It takes a little while
   to load.

With the Python package instead of the app:

```sh
pip install beebium-server
beebium-master-128 start --preset master-128-aes-copro --floppy 0:planetoid-horizons-v2026.2.adl
```

On real hardware, write the image to an 80-track double-sided ADFS L disc, or
use it on a Gotek. You need a Master 128 with the ARM Evaluation System (4 MB);
a Music 5000 is optional.

The disc has a README and the licence: `*MOUNT 0`, then `*TYPE README` or
`*TYPE LICENSE`.

| Key | |
|---|---|
| Z, X | bank left, right |
| K, M | climb, dive |
| Space, C | thrust forward, reverse |
| L | fire |
| Tab | smart bomb |
| H | scanner on or off |
| P | pause |
| 1, 2 | sound, music on or off |
| Escape | abandon the game |

## Building

You need [uv](https://docs.astral.sh/uv/), [BeebAsm](https://github.com/stardot/beebasm)
1.10 and the `arm-none-eabi` binutils.

```sh
cd game
uv run python -m phgame.release     # build/planetoid-horizons-v<version>.adl
uv run pytest                       # the tests, which run the game in Beebium
```

To release a new version, `uvx bump-my-version bump n` and push the commit and its tag.

* [docs/gameplay.md](docs/gameplay.md): how the game plays.
* [docs/runtime/toolchain.md](docs/runtime/toolchain.md): the tools and the tests.
* [docs/decisions.md](docs/decisions.md): design decisions, with their evidence.
* [docs/geometry/quick-start.md](docs/geometry/quick-start.md): the geometry experiments
  in `labs/`, which make the planetoid.
* [game/data/art](game/data/art/README.md): the sprites, as text files.

## Licence

The [MIT licence](LICENSE) covers this project's own work. Not included in it: the
line-drawing routine in `game/host/line2.asm` is adapted from Nick Jameson's, and the
Lobster font has [its own licence](game/data/fonts/OFL.txt).
