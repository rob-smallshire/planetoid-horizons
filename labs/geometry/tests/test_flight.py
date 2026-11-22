"""Kinematic flight model."""

import math

import numpy as np
import pytest

from phgeom.flight import FlightModel, fly, route


U0 = np.array([0.0, 0.0, 1.0])
H0 = np.array([1.0, 0.0, 0.0])


def test_level_flight_follows_a_great_circle():
    poses = fly([(10.0, 0.0)], U0, H0)
    normal = np.cross(U0, H0)
    for p in poses:
        assert abs(p.u @ normal) < 1e-9  # stays in the plane of the great circle
        assert abs(np.linalg.norm(p.u) - 1) < 1e-12
        assert abs(p.heading @ p.u) < 1e-12


def test_full_bank_loop_is_a_small_circle_of_predicted_radius():
    m = FlightModel(bank_lag=1e-6)  # instant bank, to isolate the geometry
    turn = math.radians(m.max_turn_deg)
    # geodesic radius rho with cot(rho) = turn / speed
    rho = math.atan(m.speed / turn)
    # Gauss-Bonnet: a small circle closes after turning 2 pi - enclosed area
    # = 2 pi cos(rho), i.e. before a full 360 degrees of heading change.
    t_loop = 2 * math.pi * math.cos(rho) / turn
    poses = fly([(t_loop, 1.0)], U0, H0, m)
    assert np.linalg.norm(poses[-1].u - U0) < 0.03  # back where it started
    # all points (nearly) equidistant from the circle's centre, to the left
    centre = math.cos(rho) * U0 + math.sin(rho) * np.cross(U0, H0)
    d = [math.acos(np.clip(p.u @ centre, -1, 1)) for p in poses]
    assert max(d) - min(d) < 0.02 and abs(np.mean(d) - rho) < 0.01


def test_positive_bank_turns_left():
    poses = fly([(1.0, 1.0)], U0, H0)
    left = np.cross(U0, H0)
    assert poses[-1].heading @ left > 0.1


def test_camera_lags_then_catches_up():
    poses = fly([(2.0, 1.0), (4.0, 0.0)], U0, H0)
    mid = poses[50]
    assert mid.cam_heading @ mid.heading < 0.999  # lagging during the turn
    end = poses[-1]
    assert end.cam_heading @ end.heading > 0.9999  # caught up on the straight


def test_route_is_deterministic():
    a, b = route("figure8"), route("figure8")
    assert len(a) == len(b) and all(np.array_equal(p.u, q.u) for p, q in zip(a, b))


def test_autopilot_clears_terrain(tmp_path):
    import subprocess

    from phgeom.cli import PHBREP_FILEPATH
    from phgeom.radial_index import RadialIndex
    from phgeom.scene import generate_planetoid
    from phgeom.validate import Brep

    if not PHBREP_FILEPATH.exists():
        pytest.skip("phbrep not built")
    s = generate_planetoid(5, {"primary": {"count": 40, "tall_probability": 0.3}})
    sp, bp = tmp_path / "s.scene.json", tmp_path / "s.brep.json"
    s.save(sp)
    subprocess.run([str(PHBREP_FILEPATH), str(sp), "-o", str(bp), "--quiet"], check=True)
    ix = RadialIndex(Brep.load(bp), 16)
    poses = fly([(6.0, 0.0), (9.0, 1.0), (6.0, -0.6), (6.0, 0.0)], U0, H0, FlightModel(), terrain=ix.radius)
    clearance = [p.altitude - p.terrain for p in poses]
    assert min(clearance) > 0  # never inside the terrain, even in tight turns
    assert any(p.altitude > FlightModel().cruise_altitude + 0.05 for p in poses)  # it did climb
    assert {p.pitch for p in poses} >= {-1, 0, 1}  # and showed all three pitches
    # without terrain the altitude is constant
    flat = fly([(5.0, 0.5)], U0, H0)
    assert len({round(p.altitude, 12) for p in flat}) == 1
