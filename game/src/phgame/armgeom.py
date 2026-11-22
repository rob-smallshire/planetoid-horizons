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
           BINS=128, NBINS=132, VISBINS=136, ESTAMP=140, BINPTR=144, BINLEFT=148, VISEND=152, ELIST=156, ELEFT=160)
CTX_BYTES = 192
BIN_WORDS = 16  # cx cy cz rl_near rl_side rl_topbottom faces nfaces edges nedges - ...
FACE_WORDS = 8  # nx ny nz offset<<14 group vlist elist counts
EDGE_WORDS = 8  # v0 v1 f0 f1 drawable - - -
SCREEN_WORDS = 8  # stamp xa ya iza xb yb izb -


def words(values) -> bytes:
    return struct.pack(f"<{len(values)}i", *values)


@dataclass
class Layout:
    """Where everything lives in the ARM's RAM."""
    ctx: int = 0x3F000
    stack_top: int = 0x3EF00
    work: int = 0x40000
    geom: int = 0x80000
    squares: int = 0x200000

    def place(self, g: Geometry) -> dict[str, int]:
        nv, nf, ne = len(g.vertices), len(g.faces), len(g.edges)
        nb = len(g.bins)
        cam = self.work  # per vertex: stamp, x y z, the five sides, padding (64 bytes)
        proj = cam + 64 * nv
        front = proj + 16 * nv  # per face: the frame's stamp if it faces the eye
        estamp = front + 4 * nf  # per edge: the frame's stamp once it has been looked at
        visbins = estamp + 4 * ne  # the frame's visible bins, as pointers
        screen = visbins + 4 * nb
        end = screen + 4 * SCREEN_WORDS * ne
        verts = self.geom
        faces = verts + 12 * nv
        edges = faces + 4 * FACE_WORDS * nf
        bins = edges + 4 * EDGE_WORDS * ne
        lists = bins + 4 * BIN_WORDS * nb
        assert end <= self.geom and lists + 8 * (nf + ne) < self.squares - 0x40000
        return dict(cam=cam, proj=proj, front=front, estamp=estamp, visbins=visbins, screen=screen, end=end,
                    verts=verts, faces=faces, edges=edges, bins=bins, lists=lists)


def geometry_blob(g: Geometry, places: dict[str, int]) -> bytes:
    """Vertices (x y z), faces (FACE_WORDS), edges (EDGE_WORDS), bins (BIN_WORDS) and the
    bins' face and edge lists, back to back from places["verts"]."""
    out = bytearray()
    for v in g.vertices:
        out += words(v)
    npyr = len(g.pyramids)
    for fi, f in enumerate(g.faces):
        gid = f["pyramid"] if not f["core"] else npyr + fi
        out += words([*f["normal"], f["offset"] << 14, gid, 0, 0, 0])
    for e in g.edges:
        out += words([*e["v"], *e["faces"], int(e["drawable"]), 0, 0, 0])
    lists = []
    cursor = places["lists"]
    for b in g.bins:
        fptr = cursor + 4 * len(lists)
        lists += b["faces"]
        eptr = cursor + 4 * len(lists)
        lists += b["edges"]
        out += words([*b["centre"], *b["rl"], fptr, len(b["faces"]), eptr, len(b["edges"])] + [0] * 6)
    assert len(out) == places["lists"] - places["verts"]
    out += words(lists)
    return bytes(out)


def context(g: Geometry, pose: dict, frame: int, places: dict[str, int]) -> bytes:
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
    put("VISBINS", places["visbins"])
    put("ESTAMP", places["estamp"])
    return words(c)
