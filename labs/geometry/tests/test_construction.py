"""End-to-end tests of the exact construction (need the phbrep binary).

These cover the milestone cases with analytically known topology,
degenerate inputs, determinism, and the independent validator.
"""

import copy
import json
import math
import subprocess

import numpy as np
import pytest

from phgeom.cli import PHBREP_FILEPATH
from phgeom.scene import NAMED_SCENES, Scene, generate_planetoid, primary_pyramid, _finish
from phgeom.rng import Rng
from phgeom.validate import Brep, validate

pytestmark = pytest.mark.skipif(not PHBREP_FILEPATH.exists(), reason="phbrep not built")


def run(scene: Scene, tmp_path, name="t"):
    sp, bp = tmp_path / f"{name}.scene.json", tmp_path / f"{name}.brep.json"
    scene.save(sp)
    r = subprocess.run([str(PHBREP_FILEPATH), str(sp), "-o", str(bp), "--quiet"], capture_output=True, text=True)
    return r, bp


def build(scene, tmp_path, name="t") -> Brep:
    r, bp = run(scene, tmp_path, name)
    assert r.returncode == 0, r.stderr
    b = Brep.load(bp)
    res = validate(b, rays=600)
    assert res.ok, res.format()
    return b


def pyramid_faces(b: Brep, pid: int):
    return [i for i, f in enumerate(b.faces) if f["source"]["kind"] == "lateral" and f["source"]["pyramid"] == pid]


def test_core_alone(tmp_path):
    b = build(NAMED_SCENES["core"](), tmp_path)
    assert all(f["source"]["kind"] == "core" for f in b.faces)
    assert all(len(f["loops"]) == 1 for f in b.faces)


def test_single_pyramid(tmp_path):
    s = NAMED_SCENES["single"]()
    b = build(s, tmp_path)
    faces = pyramid_faces(b, 0)
    assert len(faces) == 4
    # the apex is a vertex of degree 4 shared by exactly the four lateral faces
    apex = s.pyramids[0].apex
    vi = int(np.argmin(np.linalg.norm(b.vertices - apex, axis=1)))
    assert np.allclose(b.vertices[vi], apex, atol=1e-15)
    assert sum(vi in e["v"] for e in b.edges) == 4
    # its four ridges are convex
    ridges = [e for e in b.edges if vi in e["v"]]
    assert all(e["convex"] for e in ridges)


def test_pair_has_intersection_edges(tmp_path):
    b = build(NAMED_SCENES["pair"](), tmp_path)
    assert pyramid_faces(b, 0) and pyramid_faces(b, 1)
    src = lambda fi: b.faces[fi]["source"]["pyramid"] if b.faces[fi]["source"]["kind"] != "core" else -1
    inter = [e for e in b.edges if {src(e["faces"][0]), src(e["faces"][1])} == {0, 1}]
    assert inter and not all(e["convex"] for e in inter)  # valleys where the faces cut each other


def test_small_pyramid_piercing_a_face(tmp_path):
    """Milestone 4: the large face becomes a polygon with exactly one
    quadrilateral hole whose four edges are concave and border the four
    (triangular) exposed faces of the small pyramid."""
    b = build(NAMED_SCENES["pierce"](), tmp_path)
    big0 = [i for i in pyramid_faces(b, 0) if b.faces[i]["source"]["index"] == 0]
    assert len(big0) == 1
    face = b.faces[big0[0]]
    assert len(face["loops"]) == 2 and len(face["loops"][1]) == 4
    small = pyramid_faces(b, 1)
    assert len(small) == 4 and all(len(b.faces[i]["loops"]) == 1 and len(b.faces[i]["loops"][0]) == 3 for i in small)
    for le in face["loop_edges"][1]:
        e = b.edges[le if le >= 0 else ~le]
        other = e["faces"][1] if e["faces"][0] == big0[0] else e["faces"][0]
        assert other in small
        assert not e["convex"]
    assert sum(len(f["loops"]) - 1 for f in b.faces) == 1


def test_grazing_and_ridge_cases(tmp_path):
    for name in ["graze", "ridge"]:
        b = build(NAMED_SCENES[name](), tmp_path, name)
        for pid in range(1, len(b.raw["pyramids"])):
            assert pyramid_faces(b, pid), f"{name}: secondary {pid} is not exposed"


def test_duplicate_pyramid_is_idempotent(tmp_path):
    """Fully coincident solids: every face of the second copy coincides with
    the first. The exact union must equal the single-pyramid result."""
    s = NAMED_SCENES["single"]()
    d = copy.deepcopy(s)
    twin = copy.deepcopy(d.pyramids[0])
    twin.id = 1
    d.pyramids.append(twin)
    a, b = build(s, tmp_path, "a"), build(d, tmp_path, "b")
    assert len(a.vertices) == len(b.vertices) and len(a.faces) == len(b.faces) and len(a.edges) == len(b.edges)
    assert np.array_equal(np.sort(a.vertices, axis=0), np.sort(b.vertices, axis=0))


def test_buried_pyramid_vanishes(tmp_path):
    rng = Rng(1)
    big = primary_pyramid(0, np.array([0.0, 0, 1]), 1.0, math.radians(25), 0.8, 0.0)
    inside = primary_pyramid(1, np.array([0.0, 0, 1]), 1.0, math.radians(10), 0.5, 0.0)
    b = build(_finish("buried", "", 1.0, [big, inside], rng), tmp_path)
    assert not pyramid_faces(b, 1)
    assert len(pyramid_faces(b, 0)) == 4


def test_precondition_violation_is_rejected(tmp_path):
    s = NAMED_SCENES["single"]()
    s.pyramids[0].inner = s.pyramids[0].apex * 2.0  # outside the core
    r, _ = run(s, tmp_path)
    assert r.returncode == 1
    assert "inner_points_inside_support" in r.stderr


def test_exact_construction_is_deterministic(tmp_path):
    s = generate_planetoid(11, {"primary": {"count": 25}, "secondary": {"count": 15}})
    _, p1 = run(s, tmp_path, "one")
    _, p2 = run(s, tmp_path, "two")
    a, b = json.loads(p1.read_text()), json.loads(p2.read_text())
    a.pop("timings_s"), b.pop("timings_s")
    assert a == b


def test_small_planetoid(tmp_path):
    s = generate_planetoid(21, {"primary": {"count": 30}, "secondary": {"count": 30}})
    b = build(s, tmp_path)
    assert b.raw["validation"]["ok"]
    gens = {b.raw["pyramids"][f["source"]["pyramid"]]["generation"] for f in b.faces if f["source"]["kind"] != "core"}
    assert gens == {1, 2}


def test_validator_detects_tampering(tmp_path):
    b = build(NAMED_SCENES["pierce"](), tmp_path)
    # moving one vertex breaks planarity and the radial oracle
    b.vertices[0] = b.vertices[0] * 1.01
    assert not validate(b, rays=300).ok
    # dropping an edge reference breaks the combinatorics
    b2 = Brep.load(tmp_path / "t.brep.json")
    b2.faces[0]["loop_edges"][0][0] = b2.faces[0]["loop_edges"][0][1]
    assert not validate(b2, rays=50).ok
