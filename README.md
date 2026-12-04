# Planetoid Horizons

[![CI](https://github.com/rob-smallshire/planetoid-horizons/actions/workflows/ci.yml/badge.svg)](https://github.com/rob-smallshire/planetoid-horizons/actions/workflows/ci.yml)

Planetoid Horizons is a new game for the BBC Master with ARM Evaluation System coprocessor, and optional Hybrid Music 5000 synthesiser, all 1986. Planetoid Horizons is the imagined projection of Acornsoft Planetoid into three dimensions on a small spherical world - a planetoid. Planetoid was itself Acornsoft's port by Neil Raine of Williams' Defender to the BBC Micro from 1982.

<p align="center">
  <img src="docs/images/loading.png" width="70%"
       alt="The loading screen: the title over a red wireframe planetoid, with motherships and raiders around it">
</p>

## What you need

Ideally you would have real hardware, but the ARM Evaluation System (AES)
coprocessor is rare and expensive. I'm fortunate to have access to one – though
not fortunate enough to own one – so rest assured that Planetoid Horizons works
on the real thing. 

The rest of us must make do with emulation of one sort or another. The [Beebium](https://github.com/rob-smallshire/beebium)
emulator I maintain provides what is necessary, and indeed was pivotal in the
development of Planetoid Horizons. The most important component of Beebium which
made this game possible was James Sargent's AESulator coprocessor plug-in. As
well as being a tribute to one of my favourite Beeb games, Planetoid Horizons is
an exercise in finding out what this machine is capable of.

Planetoid Horizons probably works with other emulators too, but has not been
tested with them by me.

# Downloads

The [latest release page](https://github.com/rob-smallshire/planetoid-horizons/releases/latest)
contains an ADFS disc image `planetoid-horizons-v*.adl` for the Master and AES
that you can transfer to a real floppy (80T double-sided ADFS L) or use with a
Gotek. The Music 5000 is optional, and will be used if it is present. Boot the
game with **Shift-Break**.

On the downloads page, you'll also find a *Beebium Preset* file which configures
a Master 128 with AES and Music 5000:

1. [Install Beebium](https://github.com/rob-smallshire/beebium#get-beebium),
   version 0.24.1 or later.
2. Download `planetoid-horizons-v*.beebium-preset` from this game's
   [latest release](https://github.com/rob-smallshire/planetoid-horizons/releases/latest).
3. In Beebium, choose **Import Presets** from the File menu and pick the file.
4. Start a new machine from the **Planetoid Horizons** preset. The game loads by
   itself, which takes a little while.

# Playing

Protect and rescue the humanoids from abduction! Important: unlike Planetoid and
Defender you will experience lithobraking on intersection with the landscape;
your ship provides an advanced laser altimeter to help you avoid terminal
navigational blunders. The scanner at the top of the screen is a stereographic
projection of the planetoid hemisphere of which you are at the centre. Your
scanner cannot see the antipodal hemisphere. The heights of the scanner stalks
indicate elevation above planetoid datum.

<p align="center">
  <img src="docs/images/playing.png" width="70%"
       alt="The ship banks over a red wireframe landscape, a green and yellow mothership ahead">
</p>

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


## Discussion

Outright defects are best reported in GitHub issues in this repository.
Discussion of gameplay, high scores, or ideas for improvement are welcome in the
corresponding [Stardot forum thread for Planetoid Horizons](https://stardot.org.uk/forums/viewtopic.php?t=34045). That's also a good place to mention execution
environments – real or virtual – in which you've made it work.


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

The [MIT licence](LICENSE) covers this project's own work. The line-drawing
routine in `game/host/line2.asm` is adapted from Nick Jameson's code (the fabled
[NJ Rasterisers](https://github.com/simondotm/bbc-micro-3d)). The Lobster font
used for the byline on the title screen has [its own licence](game/data/fonts/OFL.txt).
