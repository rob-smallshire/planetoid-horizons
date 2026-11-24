"""The renderer's data in the ARM's memory: the geometry blob, workspace and context.

Everything is in little-endian words (the ARM1 has no halfword loads). The
context block holds the frame's pose, the constants and pointers to every
table, so the assembly (arm/render.s) never computes a layout.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

from .render_ref import Geometry

# context block offsets (bytes); arm/render.s has the same .equ values
CTX = dict(FRAME=0, EYE=4, BASIS=16, FX=52, FY=56, ZNEAR=60, VERTS=64, FACES=68, EDGES=72, NFACES=76,
           NEDGES=80, CAM=84, PROJ=88, FRONT=92, SCREEN=96, A=100, B=112, MOVED=124,
           BINS=128, NBINS=132, FLIST=136, ESTAMP=140, BINPTR=144, BINLEFT=148, FEND=152, ELEN=156,
           BFLAGS=160, RFX=164, RFY=168, GLIST=172, GEND=176, PLOFF=180, LINES=184, LPTR=188, EREC=192, ENT=196,
           ENTLEFT=200, GPTR=204, RUNA=208, MNEG=216, DMAP=220, FOWN=224, MSTART=228, OFACE=232, OLO=236, OHI=240, ORDER=244, RBASE=248, RBUF=252,
           HORIZON=256, OWNER=896, LIVE=1536, WL=2560, WR=2576, WB=2592, PEYE=2608, CLOCK=2620, VMAX2=2624, TOP=2628,
           FAR=2632)  # (FAR: the planetoid gone, the far cull, motherships_ref.FAR; 0 with it there)
CTX_BYTES = 2656  # the skyline's two columns, a group's live edges (4 words, 64 at most), the side planes, the cached tests' state
VMAX = 1023  # the eye's longest step a frame for which stage 1's cached front and horizon tests hold
# (render.s FACE_SH, BIN_SH); the chase camera's worst is about 740 (flight_ref)
BIN_WORDS = 16  # cx cy cz rl_near rl_side rl_topbottom faces nfaces axis(3) spread least<<14 beyond_horizon_until - -
FACE_WORDS = 16  # nx ny nz offset<<14 gid group_pointer edges nedges, sphere: cx cy cz rl_side rl_bottom, cached front test: until, front -
EDGE_WORDS = 8  # v0 v1 f0 f1 drawable - - -
SCREEN_WORDS = 16  # stamp xa ya iza xb yb izb tested_stamp raised_stamp - ...
GROUP_WORDS = 8  # stamp key gid points npoints entries nentries -
ENTRY_WORDS = 5  # screen_record|drawable frontA faceA frontB faceB
PLANE_WORDS = 16  # stamp ncx ncy ncz d - ... (per face, the owner test's plane: the faces' stride)
MAX_LINES = 1024
MAX_LIVE = 64  # a group's edges, the size of the context's LIVE buffer (4 words each)
MAX_RAISES = MAX_LIVE * 258  # pass 1's raises in a group: (column, Y16) per sample


def words(values) -> bytes:
    return struct.pack(f"<{len(values)}i", *values)


@dataclass
class Layout:
    """Where everything lives in the ARM's RAM."""
    ctx: int = 0x3F000
    stack_top: int = 0x3EF00
    work: int = 0x40000
    geom: int = 0xC0000
    squares: int = 0x200000

    def place(self, g: Geometry) -> dict[str, int]:
        nv, nf, ne = len(g.vertices), len(g.faces), len(g.edges)
        nb = len(g.bins)
        cam = self.work  # per vertex: stamp, x y z, the five sides, padding (64 bytes)
        proj = cam + 64 * nv
        front = proj + 16 * nv  # per face: the frame's stamp if it faces the eye
        estamp = front + 4 * nf  # per edge: the frame's stamp once it has been looked at
        flist = estamp + 4 * ne  # the frame's front faces, as pointers
        screen = flist + 4 * nf
        planes = screen + 4 * SCREEN_WORDS * ne
        glist = planes + 4 * PLANE_WORDS * nf  # the frame's new groups, as pointers
        order = glist + 4 * len(group_ids(g))  # the end, then the frame's groups in order (kept)
        raises = order + 4 + 4 * len(group_ids(g))  # pass 1's raises for pass 2, per group
        lines = raises + 8 * MAX_RAISES  # the line count, then x0 y0 x1 y1 bytes per line
        dmap = lines + 4 + 4 * MAX_LINES  # the dirty cells' byte map (arm/dirty.s): 32 rows of 80
        end = dmap + 32 * 80
        verts = self.geom
        faces = verts + 12 * nv
        edges = faces + 4 * FACE_WORDS * nf
        bins = edges + 4 * EDGE_WORDS * ne
        lists = bins + 4 * BIN_WORDS * nb
        groups = lists + 4 * (sum(len(b["faces"]) for b in g.bins) + sum(len(f["edges"]) for f in g.faces))
        members = group_members(g)
        geom_end = (groups + 4 * GROUP_WORDS * len(members) + 4
                    + sum(12 * len(group_points(g, gid, fs)) + 4 * ENTRY_WORDS * len(group_edges(g, fs))
                          for gid, fs in members.items()))
        table_low = self.squares - 0x40000  # the quarter-squares table is +-64K words about squares
        regions = sorted([(self.ctx, self.ctx + CTX_BYTES), (cam, end), (verts, geom_end), (table_low, self.squares + 0x40000)])
        assert all(a[1] <= b[0] for a, b in zip(regions, regions[1:])), regions
        assert self.stack_top <= self.ctx
        return dict(cam=cam, proj=proj, front=front, estamp=estamp, flist=flist, screen=screen,
                    planes=planes, glist=glist, order=order, raises=raises, lines=lines, dmap=dmap, end=end,
                    verts=verts, faces=faces, edges=edges, bins=bins, lists=lists, groups=groups, geom_end=geom_end)


def face_group(g: Geometry, fi: int) -> int:
    """The face's group id, as render_ref.render_frame numbers them."""
    f = g.faces[fi]
    return f["pyramid"] if not f["core"] else len(g.pyramids) + fi


def group_ids(g: Geometry) -> list[int]:
    return sorted({face_group(g, fi) for fi in range(len(g.faces))})


def group_members(g: Geometry) -> dict[int, list[int]]:
    """Each group's faces, by gid (ascending)."""
    members: dict[int, list[int]] = {}
    for fi in range(len(g.faces)):
        members.setdefault(face_group(g, fi), []).append(fi)
    return dict(sorted(members.items()))


def group_points(g: Geometry, gid: int, faces: list[int]) -> list:
    """The points whose largest distance from the eye orders the group: a pyramid's apex,
    or a core facet's vertices."""
    if gid < len(g.pyramids):
        return [g.pyramids[gid]["apex"]]
    return [g.vertices[v] for v in g.faces[faces[0]]["vertices"]]


def group_edges(g: Geometry, faces: list[int]) -> list[int]:
    return sorted({e for fi in faces for e in g.faces[fi]["edges"]})


def geometry_blob(g: Geometry, places: dict[str, int]) -> bytes:
    """Vertices (x y z), faces (FACE_WORDS), edges (EDGE_WORDS), bins (BIN_WORDS), the
    bins' face lists and the faces' edge lists, then the group tables, back to back
    from places["verts"]."""
    out = bytearray()
    for v in g.vertices:
        out += words(v)
    gids = group_ids(g)
    group_at = {gid: places["groups"] + 4 * GROUP_WORDS * k for k, gid in enumerate(gids)}
    face_edges_at = places["lists"] + 4 * sum(len(b["faces"]) for b in g.bins)
    for fi, f in enumerate(g.faces):
        gid = face_group(g, fi)
        c, rl_side, rl_bottom = g.face_spheres[fi]
        out += words([*f["normal"], f["offset"] << 14, gid, group_at[gid], face_edges_at, len(f["edges"]),
                      *c, rl_side, rl_bottom, 0, 0, 0])
        face_edges_at += 4 * len(f["edges"])
    for e in g.edges:
        out += words([*e["v"], *e["faces"], int(e["drawable"]), 0, 0, 0])
    lists = []
    cursor = places["lists"]
    assert all(b["spread"] <= 16384 for b in g.bins)  # render.s's BIN_SH
    for b in g.bins:
        fptr = cursor + 4 * len(lists)
        lists += b["faces"]
        out += words([*b["centre"], *b["rl"], fptr, len(b["faces"]), *b["axis"], b["spread"], b["least"] << 14, 0, 0, 0])
    for f in g.faces:
        lists += f["edges"]
    assert len(out) == places["lists"] - places["verts"]
    out += words(lists)
    assert len(out) == places["groups"] - places["verts"]
    out += group_tables(g, places, gids)
    return bytes(out)


def group_tables(g: Geometry, places: dict[str, int], gids: list[int]) -> bytes:
    """The group records (GROUP_WORDS each, in gid order), then a word that is never a
    frame's stamp, then each group's key points (x y z) and edge entries.

    A group's key is the largest squared distance from the eye to its points:
    a pyramid's apex, or a core facet's vertices. Its entries are the edges of
    all its faces, ascending, each with the one or two of the edge's faces that
    are in the group, in the edge's order (ENTRY_WORDS).
    """
    members = group_members(g)
    base = places["groups"]
    never = base + 4 * GROUP_WORDS * len(gids)
    cursor = never + 4
    records, tail = [], [-1]
    for gid in gids:
        faces = members[gid]
        points = group_points(g, gid, faces)
        points_at = cursor
        for p in points:
            tail += p
        cursor += 12 * len(points)
        entries_at = cursor
        edges = group_edges(g, faces)
        assert len(edges) <= MAX_LIVE, (gid, len(edges))
        for e in edges:
            ef = [f for f in g.edges[e]["faces"] if f in faces]
            assert ef and all(e in g.faces[f]["edges"] for f in ef)
            fa = ef[0]
            fb = ef[1] if len(ef) > 1 else None
            rec = places["screen"] + 4 * SCREEN_WORDS * e
            tail += [rec | int(g.edges[e]["drawable"]),
                     places["front"] + 4 * fa, places["faces"] + 4 * FACE_WORDS * fa,
                     never if fb is None else places["front"] + 4 * fb,
                     0 if fb is None else places["faces"] + 4 * FACE_WORDS * fb]
        cursor += 4 * ENTRY_WORDS * len(edges)
        records += [0, 0, gid, points_at, len(points), entries_at, len(edges), 0]
    out = words(records) + words(tail)
    assert len(out) == cursor - base and cursor == places["geom_end"]
    return out


def context(g: Geometry, pose: dict, frame: int, places: dict[str, int], vmax: int = VMAX) -> bytes:
    c = [0] * (CTX_BYTES // 4)

    def put(name, *vals):
        for k, v in enumerate(vals):
            c[CTX[name] // 4 + k] = v

    put("FRAME", frame)
    put("EYE", *pose["eye"])
    put("BASIS", *[x for row in pose["basis"] for x in row])
    put("FX", g.fx)
    put("FY", g.fy)
    put("ZNEAR", g.znear)
    put("VERTS", places["verts"])
    put("FACES", places["faces"])
    put("EDGES", places["edges"])
    put("NFACES", len(g.faces))
    put("NEDGES", len(g.edges))
    put("CAM", places["cam"])
    put("PROJ", places["proj"])
    put("FRONT", places["front"])
    put("SCREEN", places["screen"])
    put("BINS", places["bins"])
    put("NBINS", len(g.bins))
    put("FLIST", places["flist"])
    put("ESTAMP", places["estamp"])
    assert vmax <= VMAX
    put("VMAX2", vmax * vmax)
    put("RFX", g.rfx)
    put("RFY", g.rfy)
    put("GLIST", places["glist"])
    put("ORDER", places["order"])
    put("RBASE", places["raises"])
    put("DMAP", places["dmap"])
    put("PLOFF", places["planes"] - places["faces"])
    put("LINES", places["lines"])
    return words(c)
