"""The dirty cells: every byte line2 writes is in a cell phgame.dirty marks."""

import random
from pathlib import Path

import pytest

from phgame import hostbuild
from phgame.dirty import MAX_RUNS, cell_runs, frame_cells, line_cells
from phgame.m6502 import Host6502, mode2_pixels
from phgame.render_ref import Geometry, read_line_lists, render_frame

GAME_DIRPATH = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def cpu(tmp_path_factory):
    b = hostbuild.build(GAME_DIRPATH / "host" / "line2_bench.asm", tmp_path_factory.mktemp("l2"), "line2.bin")
    return Host6502(b), b


def drawn_cells(cpu, lines):
    c, b = cpu
    c.mem[0x3000:0x8000] = [0] * 0x5000
    c.call(b.symbols["line_colour"], a=1)
    for line in lines:
        c.mem[0x80:0x84] = list(line)
        c.call(b.symbols["line"])
    return {(y >> 3, x >> 1) for (x, y), colour in mode2_pixels(c.mem).items() if colour}


def test_random_lines_stay_in_their_cells(cpu):
    rng = random.Random(7)
    for _ in range(400):
        line = (rng.randrange(160), rng.randrange(256), rng.randrange(160), rng.randrange(256))
        assert drawn_cells(cpu, [line]) <= line_cells(*line), line


def test_short_lines_stay_in_their_cells(cpu):
    rng = random.Random(8)
    for _ in range(400):
        x, y = rng.randrange(4, 156), rng.randrange(4, 252)
        line = (x, y, x + rng.randrange(-4, 5), y + rng.randrange(-4, 5))
        assert drawn_cells(cpu, [line]) <= line_cells(*line), line


def test_frames_stay_in_their_cells(cpu, capsys):
    recorded = read_line_lists(GAME_DIRPATH / "data" / "terrain-mode2.bin")
    g = Geometry.load(GAME_DIRPATH / "data" / "planetoid-1.geometry.json")
    frames = recorded[::25] + [render_frame(g, g.poses[k]) for k in range(0, 250, 25)]
    marked = drawn = 0
    for lines in frames:
        d, m = drawn_cells(cpu, lines), frame_cells(lines)
        assert d <= m
        marked += len(m); drawn += len(d)
    with capsys.disabled():
        print(f"\ncells marked {marked / len(frames):.0f} a frame, drawn {drawn / len(frames):.0f}")


def test_runs_cover_the_cells():
    g = Geometry.load(GAME_DIRPATH / "data" / "planetoid-1.geometry.json")
    worst = 0
    for k in range(0, 250, 10):
        cells = frame_cells(render_frame(g, g.poses[k]))
        runs = cell_runs(cells)
        assert {(r, c + i) for r, c, n in runs for i in range(n)} == cells
        worst = max(worst, len(runs))
    assert worst <= MAX_RUNS
