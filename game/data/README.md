# Game data fixtures

* `sprites.json`: the browser prototype's pre-rendered MODE 2 sprites (raider,
  human, ship, ship-up, ship-down, mothership with lights on and off; and the
  game's ship, ship3d, from labs shipmodel: 9 views by 5 banks), at every
  size step and 5 rotations, as palette-index rows with anchors; `foes`, the
  bombers' leans (RotSprite, by size step and rotation, the upright none); and
  `title_raiders`, the title's raider (8 rows) every 15
  degrees the whole way round, by RotSprite straight onto MODE 1's pixels. The
  raider and bomber are drawn in `art/`. To regenerate:

      cd labs/geometry
      uv run phgeom game-sprites -o ../../game/data/sprites.json

* `art/`: the hand-drawn sprites, as text: see `art/README.md`.

* `planetoid-1.geometry.json`: planetoid-1 in fixed point for the game: vertices,
  faces, edges and pyramids (world units 8192 a radius; normals 1.14), 250 orbit
  camera poses, the exact terrain-radius index (`radial`: gauges, walls, the
  cube map's candidate lists, and sample directions with their exact radii),
  and the prototype's starting positions (`humans`, 24, and `motherships`, 3:
  unit directions, from its seeded choice). To regenerate:

      cd labs/geometry
      uv run phgeom game-geometry ../out/planetoid-1.brep.json -o ../../game/data/planetoid-1.geometry.json

* `terrain-mode2.bin`: one recorded orbit of planetoid-1 terrain, 250
  frames, from the oblique camera with horizon-owner hidden lines. Each
  frame is a line count (0–254), then x0 y0 x1 y1 for each line, in MODE 2
  pixels (160×256, y down). It stands in for the ARM's renderer in the
  frame experiments. To regenerate:

      cd labs/geometry
      uv run phgeom line-lists ../out/planetoid-1.brep.json -o ../../game/data/terrain-mode2.bin

* `fonts/Lobster-Regular.ttf`: Lobster (Pablo Impallari), for the title's
  byline (phgame.title), under the SIL Open Font License (`fonts/OFL.txt`).

* `score/`: the Music 5000 score, pinned from the composer's labs/score (phgame.m5.score
  compiles it): `orchestra.m5` (bank 6's waves and instruments), `title.m5`, `battle.m5`;
  `orchestra-flight.m5` and `flight.m5` (bank 7's), and `flight-player.md`, the composer's
  spec of the player's extensions the flight piece uses.
