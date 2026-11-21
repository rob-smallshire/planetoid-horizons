"""Small-feature analysis and minimum-feature-size refinement."""

import json

import numpy as np
import pytest

from phgeom.cli import PHBREP_FILEPATH
from phgeom.features import find_features
from phgeom.refine import refine
from phgeom.scene import NAMED_SCENES, generate_planetoid
from phgeom.validate import Brep, validate

pytestmark = pytest.mark.skipif(not PHBREP_FILEPATH.exists(), reason="phbrep not built")

SMALL = {"primary": {"count": 24}, "core": {"fill_count": 20}}


def test_features_are_found_and_attributed(tmp_path):
    import subprocess

    s = NAMED_SCENES["pierce"]()
    sp, bp = tmp_path / "p.scene.json", tmp_path / "p.brep.json"
    s.save(sp)
    subprocess.run([str(PHBREP_FILEPATH), str(sp), "-o", str(bp), "--quiet"], check=True)
    b = Brep.load(bp)
    # Nothing is below a tiny threshold; at a large one, every edge is "short".
    assert find_features(b, 1e-9) == []
    feats = find_features(b, 10.0)
    short = [f for f in feats if f.kind == "short_edge"]
    assert len(short) == len(b.edges)
    # Edges of the small pyramid are owned by it.
    assert any("s1" in f.owners for f in short)
    lengths = sorted(f.size for f in short)
    assert lengths[0] == pytest.approx(min(np.linalg.norm(b.vertices[e["v"][1]] - b.vertices[e["v"][0]]) for e in b.edges))


def test_perturbations_are_local():
    base = generate_planetoid(5, SMALL)
    moved = generate_planetoid(5, dict(SMALL, perturb={"p3": 2}))
    for a, c in zip(base.pyramids, moved.pyramids):
        if a.id == 3:
            assert not np.array_equal(a.apex, c.apex) or not np.array_equal(a.corners, c.corners)
        else:
            assert np.array_equal(a.corners, c.corners)


def test_refinement_converges_and_is_reproducible(tmp_path):
    r = refine(4, SMALL, "small", tmp_path, PHBREP_FILEPATH, min_feature=2e-3, log=lambda s: None)
    assert r.converged
    b = Brep.load(r.brep_filepath)
    res = validate(b, rays=300)
    assert res.ok, res.format()
    assert any(name == "min_feature_size" for name, _, _ in res.checks)
    # (seed, params) stored in the scene reproduce it exactly
    again = generate_planetoid(4, r.scene.params, name="small")
    assert json.dumps(again.to_json()["pyramids"]) == json.dumps(r.scene.to_json()["pyramids"])
    # and refinement itself is deterministic
    r2 = refine(4, SMALL, "small2", tmp_path, PHBREP_FILEPATH, min_feature=2e-3, log=lambda s: None)
    assert r2.scene.params["perturb"] == r.scene.params["perturb"]
