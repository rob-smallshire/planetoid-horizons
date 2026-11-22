"""The MODE 2 line routine (host/line2.asm) in py65: exact pixels, and its cost."""

import random
from pathlib import Path

import pytest

from phgame import hostbuild
from phgame.m6502 import Host6502, mode2_pixels

GAME_DIRPATH = Path(__file__).resolve().parents[1]
ZP = 0x80
SCREEN = 0x3000


@pytest.fixture(scope="module")
def line2(tmp_path_factory):
    return hostbuild.build(GAME_DIRPATH / "host" / "line2_bench.asm", tmp_path_factory.mktemp("line2"), "line2.bin")


def draw(cpu, sym, x0, y0, x1, y1, colour=1):
    cpu.mem[SCREEN:SCREEN + 0x5000] = [0] * 0x5000
    cpu.call(sym["line_colour"], a=colour)
    cpu.mem[ZP:ZP + 4] = [x0, y0, x1, y1]
    cycles = cpu.call(sym["line"])
    return cycles, mode2_pixels(cpu.mem, SCREEN)


def check_line(pixels, x0, y0, x1, y1, colour):
    assert set(pixels.values()) <= {colour}
    pts = set(pixels)
    assert (x0, y0) in pts and (x1, y1) in pts, "endpoints"
    dx, dy = abs(x1 - x0), abs(y1 - y0)
    if dx >= dy:  # one pixel per column
        assert len(pts) == dx + 1
        assert {x for x, _ in pts} == set(range(min(x0, x1), max(x0, x1) + 1))
        for x, y in pts:
            ideal = y0 + (y1 - y0) * (x - x0) / (x1 - x0) if dx else y0
            assert abs(y - ideal) <= 0.5 + 1e-9, (x, y, ideal)
    else:  # one pixel per row
        assert len(pts) == dy + 1
        assert {y for _, y in pts} == set(range(min(y0, y1), max(y0, y1) + 1))
        for x, y in pts:
            ideal = x0 + (x1 - x0) * (y - y0) / (y1 - y0)
            assert abs(x - ideal) <= 0.5 + 1e-9, (x, y, ideal)
    # 8-connected, walking the major axis
    major = sorted(pts, key=lambda p: (p[0], p[1]) if dx >= dy else (p[1], p[0]))
    for (ax, ay), (bx, by) in zip(major, major[1:]):
        assert abs(ax - bx) <= 1 and abs(ay - by) <= 1


EDGE_CASES = [
    (0, 0, 0, 0), (159, 255, 159, 255), (10, 10, 10, 10), (11, 10, 11, 10),
    (0, 100, 159, 100), (159, 100, 0, 100), (5, 7, 6, 7), (6, 7, 5, 7),       # horizontal
    (80, 0, 80, 255), (81, 255, 81, 0), (3, 7, 3, 8), (4, 8, 4, 7),           # vertical
    (0, 0, 159, 159), (159, 0, 0, 159), (0, 255, 159, 96), (20, 20, 21, 21),  # diagonal
    (0, 0, 159, 255), (159, 255, 0, 0), (0, 255, 159, 0),                     # long
    (0, 0, 159, 1), (1, 7, 2, 8), (2, 8, 1, 7), (7, 7, 9, 8), (9, 8, 7, 7),   # row crossings
    (0, 0, 1, 255), (1, 0, 0, 255),
]


@pytest.mark.parametrize("line", EDGE_CASES)
@pytest.mark.parametrize("colour", [1, 7])
def test_edge_cases(line2, line, colour):
    cpu = Host6502(line2)
    _, pixels = draw(cpu, line2.symbols, *line, colour=colour)
    check_line(pixels, *line, colour)


def test_random_lines(line2):
    cpu = Host6502(line2)
    rng = random.Random(1)
    for _ in range(300):
        line = (rng.randrange(160), rng.randrange(256), rng.randrange(160), rng.randrange(256))
        if rng.random() < 0.5:  # short lines, as most terrain lines are
            line = (line[0], line[1], min(159, max(0, line[0] + rng.randint(-12, 12))),
                    min(255, max(0, line[1] + rng.randint(-12, 12))))
        colour = rng.randrange(1, 16)
        _, pixels = draw(cpu, line2.symbols, *line, colour=colour)
        check_line(pixels, *line, colour)


def test_or_plotting_keeps_what_is_there(line2):
    cpu = Host6502(line2)
    s = line2.symbols
    cpu.mem[SCREEN:SCREEN + 0x5000] = [0] * 0x5000
    for colour, line in ((1, (0, 50, 159, 60)), (4, (0, 60, 159, 50))):
        cpu.call(s["line_colour"], a=colour)
        cpu.mem[ZP:ZP + 4] = list(line)
        cpu.call(s["line"])
    pixels = mode2_pixels(cpu.mem, SCREEN)
    assert 5 in pixels.values()  # red OR blue where they cross: magenta
    assert {1, 4} <= set(pixels.values())


def fit(samples):
    """Least squares: cycles = c + a * major + b * minor."""
    import numpy as np
    A = np.array([[1, ma, mi] for ma, mi, _ in samples], float)
    y = np.array([c for *_, c in samples], float)
    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
    resid = y - A @ coef
    return coef, float(np.abs(resid).max())


def test_cost_model(line2, capsys):
    cpu = Host6502(line2)
    rng = random.Random(2)
    shallow, steep = [], []
    for _ in range(400):
        x0, y0 = rng.randrange(160), rng.randrange(256)
        x1, y1 = rng.randrange(160), rng.randrange(256)
        cycles, _ = draw(cpu, line2.symbols, x0, y0, x1, y1)
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        (shallow if dx >= dy else steep).append((max(dx, dy), min(dx, dy), cycles))
    (cs, as_, bs), es = fit(shallow)
    (cv, av, bv), ev = fit(steep)
    with capsys.disabled():
        print(f"\nMODE 2 shallow: {cs:.0f} + {as_:.2f} dx + {bs:.2f} dy (max residual {es:.0f})")
        print(f"MODE 2 steep:   {cv:.0f} + {av:.2f} dy + {bv:.2f} dx (max residual {ev:.0f})")
    # against the budget's derived model (labs phgeom.objects.Mode.line_cycles for MODE 2):
    # shallow 300 + 20.5 dx + 39 dy, steep 300 + 30 dy + 15 dx
    model = sum(300 + 20.5 * ma + 39 * mi for ma, mi, _ in shallow) + sum(300 + 30 * ma + 15 * mi for ma, mi, _ in steep)
    measured = sum(c for *_, c in shallow + steep)
    with capsys.disabled():
        print(f"measured / budget model, random lines: {measured / model:.3f}")
    assert measured <= model
