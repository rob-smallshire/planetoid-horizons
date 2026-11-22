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
           NEDGES=80, CAM=84, PROJ=88, FRONT=92, SCREEN=96, A=100, B=112, MOVED=124)
CTX_BYTES = 128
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
        cam = self.work  # per vertex: stamp, x y z, the five sides, padding (64 bytes)
        proj = cam + 64 * nv
        front = proj + 16 * nv
        screen = front + (nf + 15) // 16 * 16
        end = screen + 4 * SCREEN_WORDS * ne
        verts = self.geom
        faces = verts + 12 * nv
        edges = faces + 4 * FACE_WORDS * nf
        assert end <= self.geom and edges + 4 * EDGE_WORDS * ne < self.squares - 0x40000
        return dict(cam=cam, proj=proj, front=front, screen=screen, verts=verts, faces=faces, edges=edges)


def geometry_blob(g: Geometry) -> bytes:
    """Vertices (x y z), faces (FACE_WORDS) and edges (EDGE_WORDS), back to back."""
    out = bytearray()
    for v in g.vertices:
        out += words(v)
    npyr = len(g.pyramids)
    for fi, f in enumerate(g.faces):
        gid = f["pyramid"] if not f["core"] else npyr + fi
        out += words([*f["normal"], f["offset"] << 14, gid, 0, 0, 0])
    for e in g.edges:
        out += words([*e["v"], *e["faces"], int(e["drawable"]), 0, 0, 0])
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
    return words(c)
