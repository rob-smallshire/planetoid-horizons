"""Exact terrain-radius queries through the cube-map index."""

import subprocess

import numpy as np
import pytest

from phgeom.cli import PHBREP_FILEPATH
from phgeom.radial_index import Counts, RadialIndex
from phgeom.rng import Rng
from phgeom.scene import generate_planetoid
from phgeom.validate import Brep, ray_cast_from_origin

pytestmark = pytest.mark.skipif(not PHBREP_FILEPATH.exists(), reason="phbrep not built")


@pytest.fixture(scope="module")
def brep(tmp_path_factory):
    d = tmp_path_factory.mktemp("ri")
    s = generate_planetoid(5, {"primary": {"count": 30}})
    sp, bp = d / "s.scene.json", d / "s.brep.json"
    s.save(sp)
    subprocess.run([str(PHBREP_FILEPATH), str(sp), "-o", str(bp), "--quiet"], check=True)
    return Brep.load(bp)


@pytest.mark.parametrize("n", [8, 32])
def test_index_matches_analytic_model(brep, n):
    ix = RadialIndex(brep, n)
    rng = Rng(11)
    dirs = np.array([rng.unit_vector() for _ in range(3000)])
    r = np.array([ix.radius(d) for d in dirs])
    assert np.max(np.abs(r - brep.radial_model().radius(dirs))) < 1e-12


def test_index_matches_the_brep_surface(brep):
    ix = RadialIndex(brep, 16)
    rng = Rng(12)
    dirs = np.array([rng.unit_vector() for _ in range(300)])
    hits = ray_cast_from_origin(brep.vertices, brep.tri_indices, dirs)
    r_mesh = np.array([h[0][0] for h in hits])
    r = np.array([ix.radius(d) for d in dirs])
    assert np.max(np.abs(r - r_mesh)) < 1e-9


def test_cube_face_boundaries_and_axes(brep):
    ix = RadialIndex(brep, 16)
    m = brep.radial_model()
    for d in ([1, 0, 0], [0, -1, 0], [0, 0, 1], [1, 1, 0], [1, 1, 1], [-1, 1, -1]):
        d = np.array(d, float) / np.linalg.norm(d)
        assert ix.radius(d) == pytest.approx(float(m.radius(d[None])[0]), abs=1e-12)


def test_query_cost_is_counted(brep):
    ix = RadialIndex(brep, 32)
    c = Counts()
    ix.radius(np.array([0.3, -0.5, 0.8]), c)
    f, i, j = ix.cell(np.array([0.3, -0.5, 0.8]) / np.linalg.norm([0.3, -0.5, 0.8]))
    assert c.cells_visited == 1 and c.divides == 2
    assert len(ix.cells_core[f][i][j]) <= c.dots <= len(ix.cells_core[f][i][j]) + 8 * len(ix.cells_pyr[f][i][j])
