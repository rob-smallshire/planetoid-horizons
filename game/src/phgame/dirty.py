"""Which character cells a frame's lines touch, so the host clears only those.

MODE 2's screen is 32 character rows of 80 cells, each cell one byte (two
pixels) wide and eight pixel rows tall, its eight bytes consecutive; a row of
cells is 640 consecutive bytes. A run of n cells in a row is 8n bytes from
row * 640 + col * 8.

The cells are conservative: for each pixel along a line's major axis, the
cells of both floor and ceil of the exact minor coordinate. A Bresenham line
(line2 among them) puts its pixel at one of the two, whatever its error term
starts at, so every byte line2 writes is in a marked cell
(tests/test_dirty.py checks this against line2 in py65).

The stream to the host (host/hframe.asm), after a frame's lines: the run
count R, then per run its screen address (low, high: SCREEN + row * 640 +
col * 8) and n; R = FULL_CLEAR clears the whole screen.
The runs are those of the frame two back, which last drew into the buffer
this frame will be drawn in.
"""

from __future__ import annotations

ROWS, COLS = 32, 80
SCREEN = 0x3000
MAX_RUNS = 200  # the host's buffer; more runs and the host clears the whole screen
FULL_CLEAR = 255


def line_cells(x0: int, y0: int, x1: int, y1: int) -> set[tuple[int, int]]:
    """(row, col) of the cells a line from (x0, y0) to (x1, y1), pixels, may touch."""
    dx, dy = x1 - x0, y1 - y0
    out = set()
    if abs(dx) >= abs(dy):
        n, sx = abs(dx), (1 if dx >= 0 else -1)
        for t in range(n + 1):
            x = x0 + sx * t
            if n:
                q, r = divmod(dy * t, n)  # floor; ceil is q + 1 when r
            else:
                q, r = 0, 0
            for y in {y0 + q, y0 + q + (1 if r else 0)}:
                out.add((y >> 3, x >> 1))
    else:
        n, sy = abs(dy), (1 if dy >= 0 else -1)
        for t in range(n + 1):
            y = y0 + sy * t
            q, r = divmod(dx * t, n)
            for x in {x0 + q, x0 + q + (1 if r else 0)}:
                out.add((y >> 3, x >> 1))
    return out


def sprite_cells(left: int, top: int, w: int, h: int) -> set[tuple[int, int]]:
    """The cells a sprite's rectangle (pixels) covers."""
    return {(r, c) for r in range(top >> 3, ((top + h - 1) >> 3) + 1)
            for c in range(left >> 1, ((left + w - 1) >> 1) + 1)}


def frame_cells(lines, sprites=()) -> set[tuple[int, int]]:
    """The cells a frame's lines may touch, and its sprites' rectangles (left, top, w, h)."""
    cells = set()
    for line in lines:
        cells |= line_cells(*line)
    for sp in sprites:
        cells |= sprite_cells(*sp)
    return cells


def cell_runs(cells) -> list[tuple[int, int, int]]:
    """Cells as (row, col, n) runs, by row then column."""
    out = []
    for row in range(ROWS):
        cols = sorted(c for r, c in cells if r == row)
        for c in cols:
            if out and out[-1][0] == row and out[-1][1] + out[-1][2] == c:
                out[-1] = (row, out[-1][1], out[-1][2] + 1)
            else:
                out.append((row, c, 1))
    return out


def runs_bytes(runs) -> bytes:
    """The stream's clear part: R, then the runs; FULL_CLEAR (and none) past MAX_RUNS."""
    if runs is None or len(runs) > MAX_RUNS:
        return bytes([FULL_CLEAR])
    out = bytearray([len(runs)])
    for row, col, n in runs:
        a = SCREEN + row * 640 + col * 8
        out += bytes([a & 255, a >> 8, n])
    return bytes(out)


def stream(frames, full_clears: int = 2) -> bytes:
    """Frames of lines as the host reads them: per frame, the line count, the lines, how many
    of the last are yellow and green (none here), no sprites (a count of 0), then the clear for the buffer it goes into (the runs of the frame two back; the first
    ``full_clears`` frames clear the whole screen)."""
    out = bytearray()
    for k, lines in enumerate(frames):
        out.append(len(lines))
        for line in lines:
            out += bytes(line)
        out += bytes([0, 0])  # none of them yellow or green
        out.append(0)  # no sprites
        out += runs_bytes(None if k < full_clears else cell_runs(frame_cells(frames[k - 2])))
    return bytes(out)
