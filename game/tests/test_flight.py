"""The flight model and chase camera (phgame.flight_ref) against the browser prototype, and on its own."""

import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest

from phgame import flight_ref as F
from phgame.armgeom import VMAX

GAME_DIRPATH = Path(__file__).resolve().parents[1]
ORACLE = GAME_DIRPATH / "tests" / "oracle" / "prototype_flight.mjs"
PROTO_DATA = GAME_DIRPATH.parent / "labs" / "out" / "proto" / "planetoid.json"
T, Z, X, K, M, C = F.KEY_THRUST, F.KEY_LEFT, F.KEY_RIGHT, F.KEY_UP, F.KEY_DOWN, F.KEY_REVERSE

# thrust, bank both ways, climb and descend while turning, coast, reverse, reverse turning
SCRIPT = ([T] * 75 + [T | Z] * 100 + [T] * 50 + [T | X | K] * 60 + [T | X] * 60 + [T | M] * 15 + [0] * 50
          + [C] * 60 + [C | Z] * 40)
START_ALT = 1.38  # above every mountain on this route


def prototype(keys, alt):
    out = subprocess.run(["node", str(ORACLE)], input=json.dumps({"keys": keys, "alt": alt}),
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@pytest.mark.skipif(not shutil.which("node") or not PROTO_DATA.exists(),
                    reason="needs node and labs/out/proto/planetoid.json (phgeom proto-data)")
def test_follows_the_prototype(capsys):
    """Tick for tick, fed the prototype's terrain height beneath the ship (the ARM's own
    comes later), the ship and its camera stay with the prototype's."""
    out = prototype(SCRIPT, START_ALT)
    s = F.Ship.start(alt=START_ALT)
    worst = dict(u=0.0, eye=0.0, f=0.0, alt=0.0)
    for keys, o in zip(SCRIPT, out):
        assert o["dead"] == 0
        F.tick(s, keys, round(o["ground"] * F.S))
        pose = F.camera_pose(s)
        worst["u"] = max(worst["u"], math.dist([c / 2 ** 28 for c in s.u], o["u"]))
        worst["alt"] = max(worst["alt"], abs(s.alt / (F.S * F.SUB) - o["alt"]))
        worst["eye"] = max(worst["eye"], math.dist([c / F.S for c in pose["eye"]], o["eye"]))
        worst["f"] = max(worst["f"], math.dist([c / F.ONE for c in pose["basis"][2]], o["f"]))
    # and the game's terrain index gives the prototype's ground at the prototype's position
    from phgame.radial_ref import Radial, radius
    rad = Radial.from_geometry(json.loads((GAME_DIRPATH / "data" / "planetoid-1.geometry.json").read_text()))
    worst["ground"] = max(abs(radius(rad, [round(c * F.ONE) for c in o["u"]]) / F.S - o["ground"]) for o in out)
    with capsys.disabled():
        print(f"\nflight vs prototype over {len(SCRIPT)} ticks: " + ", ".join(f"{k} {v:.4f}" for k, v in worst.items()))
    assert worst["ground"] < 0.0005
    # (f: 0.0042 with the proportional keys, whose varied climbs compound the rounding)
    assert worst["u"] < 0.002 and worst["alt"] < 0.004 and worst["eye"] < 0.005 and worst["f"] < 0.005


def norm28(v):
    return math.sqrt(sum(c * c for c in v)) / 2 ** 28


def test_frame_stays_orthonormal():
    s = F.Ship.start()
    for k in range(20000):
        F.tick(s, [T | Z, T, T | X, C | X][(k // 300) % 4], F.S)
    dot = sum(a * b for a, b in zip(s.u, s.h)) / 2 ** 56
    assert abs(norm28(s.u) - 1) < 1e-5 and abs(norm28(s.h) - 1) < 1e-5 and abs(dot) < 1e-5


def test_hovers_and_holds_altitude():
    s = F.Ship.start()
    for _ in range(50):
        F.tick(s, T, F.S)
    alt = s.alt
    for _ in range(250):
        F.tick(s, 0, F.S)
    assert s.speed == 0 and s.alt == alt


def test_stops_at_the_ceiling():
    s = F.Ship.start()
    for _ in range(400):
        F.tick(s, K, F.S)
    assert s.alt == F.ALT_MAX


def test_the_eye_moves_within_the_renderers_bound():
    """Full speed at the ceiling, banking hard and climbing: the eye's step a frame (two
    ticks at 12.5 fps) stays under render.s's VMAX, so the cached tests hold."""
    s = F.Ship.start(alt=1.44)
    s.speed = F.MAX_SPEED
    prev, worst = None, 0
    for k in range(400):
        F.tick(s, [T | Z | K, T | X | M][(k // 50) % 2], F.S)
        if k % 2:
            eye = F.camera_pose(s)["eye"]
            if prev:
                worst = max(worst, math.dist(eye, prev))
            prev = eye
    assert worst < VMAX, worst
