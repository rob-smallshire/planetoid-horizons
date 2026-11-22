"""The fixed-point reference renderer agrees with labs' float horizon-owner.

Every multiply in the reference goes through m16 (16-bit operands, as the
quarter-squares routine needs) and every division through idiv or frac15,
which assert their bounds. So rendering the whole orbit also proves that the
arithmetic fits the ARM.
"""

from pathlib import Path

import pytest

from phgame.render_ref import FrameStats, Geometry, rasterise, read_line_lists, render_frame

DATA_DIRPATH = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture(scope="module")
def orbit():
    g = Geometry.load(DATA_DIRPATH / "planetoid-1.geometry.json")
    labs = read_line_lists(DATA_DIRPATH / "terrain-mode2.bin")
    return g, labs


def near(p, s):
    return any((p[0] + i, p[1] + j) in s for i in (-1, 0, 1) for j in (-1, 0, 1))


def test_matches_labs_over_the_orbit(orbit, capsys):
    g, labs = orbit
    totals = dict(labs=0, ref=0, missing=0, extra=0, lines=0, max_lines=0)
    for k, pose in enumerate(g.poses):
        lines = render_frame(g, pose)
        a, b = rasterise(labs[k]), rasterise(lines)
        totals["labs"] += len(a)
        totals["ref"] += len(b)
        totals["missing"] += sum(not near(p, b) for p in a)
        totals["extra"] += sum(not near(p, a) for p in b)
        totals["lines"] += len(lines)
        totals["max_lines"] = max(totals["max_lines"], len(lines))
    missing = totals["missing"] / totals["labs"]
    extra = totals["extra"] / totals["ref"]
    with capsys.disabled():
        print(f"\nreference vs labs: missing {100 * missing:.2f}%, extra {100 * extra:.2f}%; "
              f"lines a frame {totals['lines'] / len(g.poses):.1f}, max {totals['max_lines']}")
    assert missing < 0.002 and extra < 0.002
    assert totals["max_lines"] <= 254  # a frame's count fits the line-list byte


def test_owner_test_matters(orbit):
    """Without the owner test, edges in front of a lower face's plane go missing."""
    g, labs = orbit

    def missing(owner_test):
        n = 0
        for k in range(0, len(g.poses), 10):
            a, b = rasterise(labs[k]), rasterise(render_frame(g, g.poses[k], owner_test=owner_test))
            n += sum(not near(p, b) for p in a)
        return n

    assert missing(False) > 5 * missing(True)


def test_stats(orbit):
    g, _ = orbit
    st = FrameStats()
    render_frame(g, g.poses[100], stats=st)
    assert 0 < st.front_faces < len(g.faces)
    assert st.samples > 0 and st.lines > 0


def test_bins_change_nothing(orbit):
    """Culling by spatial bin is conservative: the lines are identical with and without it."""
    g, _ = orbit
    for k in range(0, len(g.poses), 5):
        assert render_frame(g, g.poses[k]) == render_frame(g, g.poses[k], use_bins=False), k


def test_bins_cull(orbit, capsys):
    g, _ = orbit
    st_all, st_bins = FrameStats(), FrameStats()
    render_frame(g, g.poses[37], stats=st_bins)
    render_frame(g, g.poses[37], stats=st_all, use_bins=False)
    with capsys.disabled():
        print(f"\nframe 37: {st_bins.bins} of {len(g.bins)} bins; candidates {st_bins.candidate_edges} "
              f"(without bins {st_all.candidate_edges}); vertices projected {st_bins.projected_vertices}")
    assert st_bins.candidate_edges < st_all.candidate_edges
