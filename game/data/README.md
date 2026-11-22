# Game data fixtures

* `terrain-mode2.bin`: one recorded orbit of planetoid-1 terrain, 250
  frames, from the oblique camera with horizon-owner hidden lines. Each
  frame is a line count (0–254), then x0 y0 x1 y1 for each line, in MODE 2
  pixels (160×256, y down). It stands in for the ARM's renderer in the
  frame experiments. To regenerate:

      cd labs/geometry
      uv run phgeom line-lists ../out/planetoid-1.brep.json -o ../../game/data/terrain-mode2.bin
