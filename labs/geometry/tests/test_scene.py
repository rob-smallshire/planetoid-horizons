"""Scene generation and the analytic radial model (no exact tool needed)."""

import json
import math

import numpy as np
import pytest

from phgeom.radial import RadialModel, in_footprint
from phgeom.rng import Distribution, Rng
from phgeom.sampling import best_candidate_directions, tangent_frame
from phgeom.scene import NAMED_SCENES, Scene, generate_planetoid, primary_pyramid


def test_planetoid_generation_is_deterministic():
    a = json.dumps(generate_planetoid(5, {"secondary": {"count": 10}}).to_json())
    b = json.dumps(generate_planetoid(5, {"secondary": {"count": 10}}).to_json())
    assert a == b


def test_different_seeds_differ():
    assert json.dumps(generate_planetoid(1).to_json()) != json.dumps(generate_planetoid(2).to_json())


def test_scene_json_round_trip_is_bit_exact(tmp_path):
    s = generate_planetoid(3, {"primary": {"count": 12}})
    fp = tmp_path / "s.scene.json"
    s.save(fp)
    t = Scene.load(fp)
    assert np.array_equal(s.core_points, t.core_points)
    for p, q in zip(s.pyramids, t.pyramids):
        assert np.array_equal(p.apex, q.apex) and np.array_equal(p.corners, q.corners)
        assert np.array_equal(p.inner, q.inner)


def test_tangent_frame_is_right_handed_orthonormal():
    rng = Rng(9)
    for _ in range(50):
        u = np.array(rng.unit_vector())
        e1, e2 = tangent_frame(u, rng.uniform(0, 6.3))
        assert abs(e1 @ u) < 1e-12 and abs(e2 @ u) < 1e-12 and abs(e1 @ e2) < 1e-12
        assert np.allclose(np.cross(e1, e2), u)


def test_best_candidate_is_more_even_than_uniform():
    rng = Rng(4)
    bc = best_candidate_directions(rng, 80)
    uni = np.array([rng.unit_vector() for _ in range(80)])

    def min_sep(p):
        d = np.linalg.norm(p[:, None] - p[None], axis=2)
        np.fill_diagonal(d, 9)
        return d.min()

    assert min_sep(bc) > 2 * min_sep(uni)


def test_primary_pyramid_geometry():
    p = primary_pyramid(0, np.array([0.0, 0, 1]), 2.0, math.radians(20), 0.7, 0.3)
    assert np.allclose(np.linalg.norm(p.corners, axis=1), 2.0)  # corners on the sphere
    base = p.corners.mean(axis=0)
    assert np.allclose(p.corners @ p.axis, base @ p.axis)  # base perpendicular to axis
    side = np.linalg.norm(p.corners[1] - p.corners[0])
    assert side == pytest.approx(p.nominal["width"])
    assert np.linalg.norm(p.apex) - base @ p.axis == pytest.approx(0.7 * side)
    # counter-clockwise seen from outside
    assert np.cross(p.corners[0] - base, p.corners[1] - base) @ p.axis > 0


def test_radial_model_single_pyramid():
    s = NAMED_SCENES["single"]()
    m = RadialModel.from_scene(s)
    p = s.pyramids[0]
    assert m.radius(p.axis[None])[0] == pytest.approx(np.linalg.norm(p.apex))
    # far away from the pyramid the surface is the core
    away = -p.axis[None]
    assert m.radius(away)[0] == pytest.approx(m.core_radius(away)[0])


def test_secondaries_have_supports_and_buried_bases():
    s = generate_planetoid(2, {"primary": {"count": 30}, "secondary": {"count": 40}})
    m = RadialModel.from_scene(s)
    for p in s.pyramids:
        if p.generation != 2:
            continue
        # base corners lie below the first-order terrain along their own rays
        r = np.linalg.norm(p.corners, axis=1)
        assert np.all(r < m.radius(p.corners) + 1e-12)
        assert in_footprint(p.corners, p.axis[None])[0]


def test_distribution_kinds():
    rng = Rng(1)
    assert Distribution.from_json(3.0).sample(rng) == 3.0
    u = Distribution.from_json({"kind": "uniform", "min": 1, "max": 2})
    assert all(1 <= u.sample(rng) <= 2 for _ in range(100))
    ln = Distribution.from_json({"kind": "lognormal", "median": 10, "sigma": 0.5, "min": 5, "max": 20})
    assert all(5 <= ln.sample(rng) <= 20 for _ in range(100))
