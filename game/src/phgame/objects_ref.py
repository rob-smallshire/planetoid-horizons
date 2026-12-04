"""The moving objects' sprites: the raiders, the humans they carry, the bullets, the foes
(bombers, pods, swarmers, baiters) and the mines, in integers, exactly as the ARM draws them (arm/humans.s object_sprites); and the frame's sprites
all together. In the tally
(game_ref.TALLY) the frame is only Planetoid's tally (tally_sprites: its words, numbers and
humans as sprites, arm/hud.s), the HUD, the palette and the sounds: none of the world.

As the prototype (docs/gameplay.md):

* A raider is sized relative to the ship as a depth cue: at the ship's depth it is as wide
  as the ship (11 pixels upright), scaling as 1/depth; the nearest of its size steps (the
  first five of the prototype's six: the sixth is too big for the host's sprites), none
  under half the smallest. It bobs (game_ref.BOB).
* A carried human hangs below its raider (game_ref.HOVER), drawn as the humans are.
* Rotation, placement and order as the humans (humans_ref): far to near by depth, all
  sprites together, the ship last.
* A bullet (game_ref.shots) is Planetoid's 2 x 2 imgKugel (sprites.BULLET_SPRITE), unscaled,
  its top left at its point, hidden by the terrain as the raiders are.
* Drawing the raiders tells the game which were seen (game_ref.Game.seen: drawn, so not
  hidden by the terrain, on the screen below the scanner): only those shoot, the next frame.
* A foe is Planetoid's sprite for its kind (sprites.FOE_FIRST on; the bomber's
  sprites.BOMBER_FIRST on), upright, centred on its point (but the bomber, but for its half
  size, leans as a raider does, from its radial's tip: none if the tip is out of view), in one of three size steps (the prototype's drawPSprite): k, the raider's width at its
  depth (raider_step's target) over 8 pixels: half under 1/sqrt 2, Planetoid's own under
  sqrt 2, else double; none under 1/4 (foe_step). Hidden by the terrain as the raiders are;
  drawn, it was seen (game_ref.Game.seen, after the raiders'): only those
  shoot or lay mines. A mine is drawn as a bullet.
* At most OBJECT_ROOM sprites (the humans' on the ground first, then the moving objects in
  order; MAX_SPRITES less the ship's and the reticle's): those beyond are not drawn (nor seen).

With the planetoid gone (game_ref's gone: pose["far"], set_top), nothing hides anything, and
nothing farther than motherships_ref.FAR from the eye (a coordinate) is drawn (humans_ref.to_camera:
the products stay in 16 bits); the battle's words are sprites (text_sprites).

Hidden or not: the segment from the eye to the object's point (a raider's centre, a
human's point TEST_UP above its feet) against the core (the segment's point nearest the
centre: inside the core's inscribed sphere, or beneath every core plane of its cell), then
each pyramid whose screen box (humans' pyramid_boxes: its front faces' edges on screen)
covers the point's column above it, clipped exactly. Moving, they cannot have the static
humans' fixed blockers.
"""

from __future__ import annotations

from . import game_ref as GR
from . import humans_ref as HR
from .radial_ref import cell
from .render_ref import idiv, m16, project_edges, project_point

RAIDER_FIRST = HR.RAIDER_FIRST  # sprite numbers: the ship's 45, the humans' 15, then the raiders' 25
RAIDER_STEPS = 5
OBJECT_ROOM = HR.SP.MAX_SPRITES - 2     # the frame's sprites but the ship's and the reticle's


def raider_widths(sprites) -> list[int]:
    """Each raider size step's width upright (the middle rotation)."""
    return [sprites[RAIDER_FIRST + k * 5 + 2].w for k in range(RAIDER_STEPS)]


def ship_width(sprites) -> int:
    return sprites[2].w


def raider_step(widths: list[int], ship_w: int, zs: int, iz: int) -> int:
    """The raider size step nearest the ship's width at the ship's depth zs scaled to the
    raider's (iz = 2^21 / z), in sixteenths of a pixel; -1 under half the smallest."""
    target = m16(m16(zs, iz) >> 15, 16 * ship_w) >> 6
    if 2 * target < 16 * widths[0]:
        return -1
    best = 0
    for k, w in enumerate(widths):
        if abs(16 * w - target) < abs(16 * widths[best] - target):
            best = k
    return best


FOE_SMALLEST, FOE_HALF, FOE_ONE = 32, 91, 182   # foe_step's: the target width (16ths) where k is 1/4,
                                                # just over 1/sqrt 2, just over sqrt 2


def foe_step(ship_w: int, zs: int, iz: int) -> int:
    """A foe's size step at depth iz (0 half, 1 Planetoid's, 2 double), from the raider's width
    there (raider_step's target, 16ths of a pixel: k = target / 128); -1 under k = 1/4."""
    target = m16(m16(zs, iz) >> 15, 16 * ship_w) >> 6
    if target < FOE_SMALLEST:
        return -1
    return 0 if target < FOE_HALF else 1 if target < FOE_ONE else 2


def core_hides_point(rad, e, p) -> bool:
    """Does the segment e -> p enter the core (its point nearest the centre inside it)?"""
    d = [b - a for a, b in zip(e, p)]
    dd = m16(d[0], d[0]) + m16(d[1], d[1]) + m16(d[2], d[2])
    ed = -(m16(e[0], d[0]) + m16(e[1], d[1]) + m16(e[2], d[2]))
    t = 0 if ed <= 0 else 4096 if ed >= dd else HR.crossing(ed, dd)
    x = [a + (m16(c, t) >> 12) for a, c in zip(e, d)]
    if m16(x[0], x[0]) + m16(x[1], x[1]) + m16(x[2], x[2]) < HR.core_in2(rad):
        return True
    return all(HR.plane_value(rad.core_m[k], x) < HR.ONE for k in rad.cells_core[cell(rad, x)])


def visible_point(rad, pose: dict, p, x16: int, y16: int, boxes) -> bool:
    """Does the terrain leave p in sight? (boxes: the pyramids' screen boxes, or a Boxes to make
    them; with the planetoid gone, pose["far"], nothing hides anything.)"""
    if pose.get("far"):
        return True
    if isinstance(boxes, Boxes):
        boxes = boxes.get()
    e = pose["eye"]
    if core_hides_point(rad, e, p):
        return False
    for k, (lo, hi, top) in sorted(boxes.items()):
        if lo <= x16 <= hi and top < y16 and HR.segment_in_pyramid(rad.pyramids[k], e, p):
            return False
    return True


def on_screen_projected(g, c):
    """A camera point on the screen (humans_ref.on_screen) -> (x16, y16, iz), unclamped; or None."""
    if not HR.on_screen(g, c):
        return None
    x16, y16, iz = project_point(g, c)
    if not (0 < x16 < 2559 and 0 < y16 < 4095):
        return None
    return x16, y16, iz


def tip_rotation(g, pose: dict, d, a: int, x16: int, y16: int):
    """The rotation for an object at height a (world) along d, from its radial's tip."""
    tip = HR.to_camera(pose, HR.along(d, a + HR.TIP_UP))
    if not HR.in_view(g, tip):
        return None
    tx, ty, _ = project_point(g, tip)
    return HR.rotation(tx - x16, ty - y16)


def ship_depth(pose: dict, s) -> int:
    """The ship's camera depth (world units), as sprites.ship_sprite places it."""
    from . import flight_ref as F
    u = F.hi(s.u)
    alt = s.alt >> 4
    return HR.to_camera(pose, [m16(c, alt) >> 14 for c in u])[2]


def object_candidates(g, pose: dict, game, sprites, zs: int) -> list:
    """The raiders and their captives, then the humans falling or standing where they did not
    start, then the bullets, the foes and the mines, that would be drawn if the terrain hid
    none, in order (each raider then its captive, by slot; the humans by number; the others
    by slot): (depth, sprite (left, top, n), the point to test, its x16, y16, its index in
    game.seen (a raider's slot; a foe's MAX_RAIDERS on) or -1)."""
    widths, ship_w = raider_widths(sprites), ship_width(sprites)
    out = []
    for k, r in enumerate(game.raiders):
        if r.state == GR.FREE:
            continue
        a = (r.alt + GR.BOB[r.phase]) >> 4
        p = HR.along(r.d, a)
        at = on_screen_projected(g, HR.to_camera(pose, p))
        if at is not None:
            x16, y16, iz = at
            step = raider_step(widths, ship_w, zs, iz)
            rot = tip_rotation(g, pose, r.d, a, x16, y16) if step >= 0 else None
            if rot is not None:
                n = RAIDER_FIRST + step * 5 + rot
                place = HR.SP.place(sprites[n], (x16 + 8) >> 4, (y16 + 8) >> 4)
                if place is not None:
                    out.append((iz, (place[0], place[1], n), p, x16, y16, k))
        if r.carrying >= 0:
            a = (r.alt - GR.HOVER) >> 4
            feet = HR.along(r.d, a)
            at = on_screen_projected(g, HR.to_camera(pose, feet))
            if at is None:
                continue
            x16, y16, iz = at
            q = m16(HR.SIZE_K, iz) >> 18
            if q < HR.SMALLEST:
                continue
            step = 0 if q <= HR.STEP_LIMITS[0] else 1 if q <= HR.STEP_LIMITS[1] else 2
            rot = tip_rotation(g, pose, r.d, a, x16, y16)
            if rot is None:
                continue
            n = HR.HUMAN_FIRST + step * 5 + rot
            place = HR.SP.place(sprites[n], (x16 + 8) >> 4, (y16 + 8) >> 4)
            if place is None:
                continue
            top = HR.along(r.d, a + HR.TEST_UP)
            tc = HR.to_camera(pose, top)
            if not HR.in_view(g, tc):
                continue
            px16, py16, _ = project_point(g, tc)
            out.append((iz, (place[0], place[1], n), top, px16, py16, -1))
    for i, state in enumerate(game.humans):
        if state >= GR.FALLING:             # falling, moved, held by the tractor beam, cargo
            c = human_candidate(g, pose, game.hd[i], game.hr[i] >> 4, sprites)
            if c is not None:
                out.append((*c, -1))
    for b in game.shots:
        if b[6] == 0:
            continue
        p = tuple(c >> 4 for c in b[0:3])
        at = on_screen_projected(g, HR.to_camera(pose, p))
        if at is None:
            continue
        x16, y16, iz = at
        place = HR.SP.place(sprites[HR.SP.BULLET_SPRITE], (x16 + 8) >> 4, (y16 + 8) >> 4)
        if place is not None:
            out.append((iz, (place[0], place[1], HR.SP.BULLET_SPRITE), p, x16, y16, -1))
    for j, f in enumerate(game.foes):
        if f[0] == GR.FREE_FOE:
            continue
        p = HR.along(f[1:4], f[7] >> 4)
        at = on_screen_projected(g, HR.to_camera(pose, p))
        if at is None:
            continue
        x16, y16, iz = at
        step = foe_step(ship_w, zs, iz)
        if step < 0:
            continue
        if f[0] != GR.BOMBER:
            n = HR.SP.FOE_FIRST + (f[0] - 2) * HR.SP.FOE_STEPS + step
        elif step == 0:                     # the bomber: half size upright,
            n = HR.SP.BOMBER_FIRST
        else:                               # else leaning, as a raider: none if its tip is out of view
            rot = tip_rotation(g, pose, f[1:4], f[7] >> 4, x16, y16)
            if rot is None:
                continue
            n = HR.SP.BOMBER_FIRST + 1 + (step - 1) * 5 + rot
        place = HR.SP.place(sprites[n], (x16 + 8) >> 4, (y16 + 8) >> 4)
        if place is not None:
            out.append((iz, (place[0], place[1], n), p, x16, y16, GR.MAX_RAIDERS + j))
    for m in game.mines:
        if m[3] == 0:
            continue
        p = tuple(m[0:3])
        at = on_screen_projected(g, HR.to_camera(pose, p))
        if at is None:
            continue
        x16, y16, iz = at
        place = HR.SP.place(sprites[HR.SP.BULLET_SPRITE], (x16 + 8) >> 4, (y16 + 8) >> 4)
        if place is not None:
            out.append((iz, (place[0], place[1], HR.SP.BULLET_SPRITE), p, x16, y16, -1))
    return out


def human_candidate(g, pose: dict, d, a: int, sprites):
    """A human standing (or falling) at height a (world) along d, drawn as the humans are:
    (depth, sprite, its test point, x16, y16), or None."""
    feet = HR.along(d, a)
    at = on_screen_projected(g, HR.to_camera(pose, feet))
    if at is None:
        return None
    x16, y16, iz = at
    q = m16(HR.SIZE_K, iz) >> 18
    if q < HR.SMALLEST:
        return None
    step = 0 if q <= HR.STEP_LIMITS[0] else 1 if q <= HR.STEP_LIMITS[1] else 2
    rot = tip_rotation(g, pose, d, a, x16, y16)
    if rot is None:
        return None
    n = HR.HUMAN_FIRST + step * 5 + rot
    place = HR.SP.place(sprites[n], (x16 + 8) >> 4, (y16 + 8) >> 4)
    if place is None:
        return None
    top = HR.along(d, a + HR.TEST_UP)
    tc = HR.to_camera(pose, top)
    if not HR.in_view(g, tc):
        return None
    px16, py16, _ = project_point(g, tc)
    return iz, (place[0], place[1], n), top, px16, py16


class Boxes:
    """The pyramids' screen boxes, made when first needed (as the ARM's make_boxes)."""

    def __init__(self, g, pose):
        self.g, self.pose, self.boxes = g, pose, None

    def get(self) -> dict:
        if self.boxes is None:
            front, screen = project_edges(self.g, self.pose)
            self.boxes = HR.pyramid_boxes(self.g, screen, front)
        return self.boxes


def frame_sprites(g, rad, pose: dict, humans: list, game, sprites, ship=None, zs: int = 0, hz=None,
                  boxes: Boxes | None = None) -> list:
    """All the frame's sprites, (left, top, n) in drawing order: the humans on the ground in
    sight and the moving objects in sight, far to near (a stable sort by depth, the humans
    first; at most OBJECT_ROOM), then the ship (ship: its sprite, or None). Sets game.seen:
    the raiders and foes drawn."""
    set_top(g, game, pose)
    boxes = boxes or Boxes(g, pose)
    pairs = HR.frame_humans(g, rad, pose, humans, sprites, hz, states=game.humans, with_depth=True)
    game.seen = [0] * GR.NSEEN
    for depth, sprite, p, x16, y16, k in object_candidates(g, pose, game, sprites, zs):
        if len(pairs) >= OBJECT_ROOM:
            break
        if visible_point(rad, pose, p, x16, y16, boxes):
            pairs.append((depth, sprite))
            if k >= 0:
                game.seen[k] = 1
    pairs.sort(key=lambda pr: pr[0])
    return [sp for _, sp in pairs] + ([ship] if ship is not None else [])


def popup_sprites(g, pose: dict, game, sprites, drawn: int) -> list:
    """Planetoid's floating scores (game.popups), (left, top, n), slot by slot, after the
    frame's other sprites (drawn of them): each where it appeared, unhidden and unscaled,
    if wholly on the screen below the scanner and the list (MAX_SPRITES) has room."""
    out = []
    for p in game.popups:
        if p[4] == 0 or drawn + len(out) >= HR.SP.MAX_SPRITES:
            continue
        at = on_screen_projected(g, HR.to_camera(pose, p[:3]))
        if at is None:
            continue
        n = HR.SP.POPUP_FIRST + p[3]
        place = HR.SP.place(sprites[n], (at[0] + 8) >> 4, (at[1] + 8) >> 4)
        if place is not None:
            out.append((place[0], place[1], n))
    return out


# ---- the lines after the terrain and the motherships': the ground cross and the particles

CROSS_UP = round(0.003 * HR.S)  # the cross's test point, above the ground


def cross_lines(g, rad, pose: dict, ship, ground: int, boxes: Boxes) -> list:
    """The ground cross: a small cross on the terrain directly beneath the ship (ground, world
    units), if the terrain leaves a point just above it in sight; two lines, or none."""
    from . import flight_ref as F
    u = F.hi(ship.u)
    at = on_screen_projected(g, HR.to_camera(pose, HR.along(u, ground)))
    if at is None:
        return []
    top = HR.along(u, ground + CROSS_UP)
    tc = HR.to_camera(pose, top)
    if not HR.in_view(g, tc):
        return []
    px16, py16, _ = project_point(g, tc)
    if not visible_point(rad, pose, top, px16, py16, boxes):
        return []
    x, y = (at[0] + 8) >> 4, (at[1] + 8) >> 4
    if not (1 <= x <= 158 and HR.SP.PLAYFIELD_TOP + 2 <= y <= 253):
        return []
    return [(x - 1, y, x + 1, y), (x, y - 2, x, y + 2)]


def particle_lines(g, pose: dict, game) -> list:
    """The particles, a pixel each (on the screen, below the scanner), grouped by colour: a list
    of (colour, lines)."""
    groups = []
    for colour in range(1, 8):
        lines = []
        for p in game.particles:
            if p[6] > 0 and p[7] == colour:
                at = on_screen_projected(g, HR.to_camera(pose, [c >> 4 for c in p[:3]]))
                if at is not None:
                    x, y = (at[0] + 8) >> 4, (at[1] + 8) >> 4
                    if x < 160 and HR.SP.PLAYFIELD_TOP <= y < 256:
                        lines.append((x, y, x, y))
        groups.append((colour, lines))
    return groups


def world_line(g, pose: dict, a, b) -> list:
    """A line between two world points, clipped and projected as the terrain's: [line] or []."""
    from .render_ref import clip_camera
    clipped = clip_camera(g, HR.to_camera(pose, a), HR.to_camera(pose, b))
    if clipped is None:
        return []
    ea, eb = project_point(g, clipped[0]), project_point(g, clipped[1])
    return [(ea[0] >> 4, ea[1] >> 4, eb[0] >> 4, eb[1] >> 4)]


def tractor_lines(g, pose: dict, game, ship) -> list:
    """The tractor beam: a line from the ship to each human it holds (the prototype dots it)."""
    out = []
    for i, state in enumerate(game.humans):
        if state == GR.TRACTOR:
            out += world_line(g, pose, GR.ship_point(ship), GR.human_point(game, i))
    return out


FLASH = GR.FLASH                # the laser's logical colour: the host steps it through Planetoid's
                                # FlashPal (magenta, green, cyan, yellow, white, ...)
# Planetoid's beam (imgLaser): its runs of lit pixels, counted from where it was fired along its
# line on the screen (its major axis); solid from 32 on (docs/planetoid-death-and-laser.md)
STIPPLE = ((4, 5), (8, 8), (10, 11), (13, 15), (18, 22), (24, 27), (30, 31), (32, 255))


def stipple(xa: int, ya: int, line) -> list:
    """A beam's visible line on the screen, (x0, y0, x1, y1) from its tail's end to its head's,
    broken as Planetoid's near where it was fired, (xa, ya): its lit runs as lines."""
    x0, y0, x1, y1 = line
    horiz = abs(x1 - x0) >= abs(y1 - y0)
    m0, n0, m1, n1, ma = (x0, y0, x1, y1, xa) if horiz else (y0, x0, y1, x1, ya)
    k0, k1 = abs(m0 - ma), abs(m1 - ma)
    if k0 >= STIPPLE[-1][0]:
        return [line]
    step = 1 if m1 >= m0 else -1
    out = []
    for a, b in STIPPLE:
        lo, hi = max(a, k0), min(b, k1)
        if lo > hi:
            continue
        ends = []
        for k in (lo, hi):
            m = m0 + step * (k - k0)
            n = n0 + idiv((n1 - n0) * (m - m0), m1 - m0, 12) if m1 != m0 else n0
            ends += [m, n] if horiz else [n, m]
        out.append(tuple(ends))
    return out


def laser_lines(g, pose: dict, game) -> tuple[int, list]:
    """The beams in flight, (FLASH, their lines): each from its tail to its head, clipped and
    projected as the terrain's, stippled from where it was fired (if that is in front of the
    camera; else solid)."""
    lines = []
    for b in game.beams:
        if b[9] == 0 or b[7] <= b[8]:
            continue
        seg = world_line(g, pose, GR.beam_point(b, b[8]), GR.beam_point(b, b[7]))
        if not seg:
            continue
        oc = HR.to_camera(pose, b[0:3])
        if oc[2] <= g.znear:
            lines += seg
            continue
        xa16, ya16, _ = project_point(g, oc)
        lines += stipple(xa16 >> 4, ya16 >> 4, seg[0])
    return FLASH, lines


BRACKET_X = (53, 106)           # a 3 x 3 division of the screen's middle cell, raised to the aim: raiders
BRACKET_Y = (51, 136)           # whose sprites centre here are bracketed (issue #7). The middle third
                                # across; a third of the height (85 rows) about the reticle's row flying
                                # level (93), which runs from 62 (climbing) to 124 (diving): the screen's
                                # own middle third (85-170) would miss what the beam reaches climbing
BRACKET_RED, BRACKET_GREEN, BRACKET_YELLOW = GR.RED, GR.GREEN_C, GR.YELLOW


BOMBER_SPRITES = 1 + 5 * (HR.SP.FOE_STEPS - 1)   # the bomber's (sprites.BOMBER_FIRST on)


def visible_raiders(g, rad, pose: dict, game, sprites, zs: int, boxes) -> list:
    """The raiders and bombers (issue #8: the brackets' too; not the swarmers, too many) drawn
    this frame, in candidate order: (left, top, n, their point)."""
    out = []
    for depth, sp, p, x16, y16, _ in object_candidates(g, pose, game, sprites, zs):
        if (RAIDER_FIRST <= sp[2] < RAIDER_FIRST + 5 * RAIDER_STEPS
                or HR.SP.BOMBER_FIRST <= sp[2] < HR.SP.BOMBER_FIRST + BOMBER_SPRITES) and visible_point(
                    rad, pose, p, x16, y16, boxes):
            out.append((*sp, p))
    return out


def bracket_lines(g, rad, pose: dict, game, ship, sprites, boxes) -> list:
    """The range brackets (a trial; the user): about each raider or bomber drawn whose sprite centres in
    the middle of a 3 x 3 division of the screen, raised to the aim (BRACKET_Y; issue #7), four L-shaped corners just outside
    its sprite (so they grow as it nears): green within the beam's reach (its distance along the
    beam from the ship), yellow and dotted behind the ship; none beyond it (issue #9: the red
    ones dropped); two (colour, lines) groups."""
    groups = {BRACKET_GREEN: [], BRACKET_YELLOW: []}
    if GR.flying(game):
        from . import flight_ref as F
        u, h = F.hi(ship.u), F.hi(ship.h)
        cos14, sin14 = GR.beam_tilt(ship)
        d = [(m16(hc, cos14) + m16(uc, sin14)) >> 14 for uc, hc in zip(u, h)]
        s = GR.ship_point(ship)
        for left, top, n, p in visible_raiders(g, rad, pose, game, sprites, ship_depth(pose, ship), boxes):
            sp = sprites[n]
            if not (BRACKET_X[0] <= left + (sp.w >> 1) <= BRACKET_X[1]
                    and BRACKET_Y[0] <= top + (sp.h >> 1) <= BRACKET_Y[1]):
                continue
            t = GR.dot28([a - b for a, b in zip(p, s)], d) >> 14
            if t > GR.LASER_LEN:
                continue
            colour = BRACKET_YELLOW if t < 0 else BRACKET_GREEN
            x0, x1, y0, y1 = left - 2, left + sp.w + 1, top - 3, top + sp.h + 2
            if x0 < 0 or x1 > 159 or y0 < HR.SP.PLAYFIELD_TOP or y1 > 255:
                continue
            for cx, cy, sx, sy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
                if colour == BRACKET_YELLOW:
                    groups[colour] += [(cx, cy, cx, cy), (cx + 2 * sx, cy, cx + 2 * sx, cy),
                                       (cx, cy + 3 * sy, cx, cy + 3 * sy)]
                else:
                    groups[colour] += [(cx, cy, cx + 2 * sx, cy), (cx, cy, cx, cy + 3 * sy)]
    return list(groups.items())


def frame_lines(g, rad, pose: dict, ships: list, game, ship, ground: int, boxes: Boxes | None = None,
                cap: int | None = 254, sprites=None, segs=None) -> list:
    """All the frame's lines as sent (at most cap): the terrain's, the motherships' present
    (yellow, green; white, flashing; their octahedra the game's, game.ms_geom: ships unused), their great beams
    (debris_ref.beam_lines), the ground cross (cyan, while the ship flies), the laser's beam, the
    tractor beam (cyan), the particles, each colour group after a colour marker; then the
    HUD's (hud_ref), while it shows (and the camera is not mostly the vantage's:
    flight_ref.vantage_hides_hud), the terrain then clipped below it, and after it the level's
    name (hud_ref.name_items) if the frame has room for it all; then the palette's
    (palette_lines) and the sounds, the lines before cut to leave them room (fit). In the tally, only the HUD's, the palette's and the
    sounds (its words and numbers are sprites: tally_sprites). With the planetoid gone, no
    terrain (nothing hides anything) and no ground cross, but the debris (debris_ref: segs,
    its table), after the HUD, in the terrain's colour, as many lines as leave room for the
    palette's and the sounds."""
    from . import debris_ref as DR
    from . import hud_ref as HUD
    from . import motherships_ref as MS
    from .render_ref import Y_MAX, render_frame
    set_top(g, game, pose)
    from . import flight_ref as F
    shown = game.hud and not (ship is not None and F.vantage_hides_hud(ship))
    items = HUD.hud_items(game, ship, ground) if shown else []
    hud = HUD.marked_items(items) if shown else []
    tail = tail_lines(game)
    if game.phase == GR.TALLY:
        return fit(hud, tail, cap)
    boxes = boxes or Boxes(g, pose)
    skyline = []
    if game.gone:
        terrain, skyline = [], [Y_MAX] * 160
    else:
        terrain = render_frame(g, pose, skyline=skyline)
    yellow, green, white = MS.frame_lines(g, pose, [MS.from_geom(w) for w in game.ms_geom], skyline, game.present,
                                          game.white)
    cross = cross_lines(g, rad, pose, ship, ground, boxes) if GR.flying(game) and not game.gone else []
    wy, wg = DR.wreck_lines(g, pose, game)
    groups = ([(MS.YELLOW, yellow), (MS.GREEN, green), (MS.WHITE, white), (MS.YELLOW, wy), (MS.GREEN, wg),
               DR.beam_lines(g, pose, game), DR.sweep_lines(g, pose, game), (GR.CYAN, cross),
               laser_lines(g, pose, game), (GR.CYAN, tractor_lines(g, pose, game, ship))]
              + particle_lines(g, pose, game)
              + bracket_lines(g, rad, pose, game, ship, sprites or HR.SP.game_sprites(), boxes))
    out = terrain + MS.marked(groups)
    name = HUD.name_items(game) if shown else []
    if name:                                    # the level's name after the HUD's, if room for it all
        named = HUD.marked_items(items + name)
        if cap is None or len(out) + len(named) + len(tail) <= cap:
            hud = named
    out += hud
    if game.debris:
        room = None if cap is None else cap - len(out) - 1 - len(tail)
        if room is None or room > 0:
            segs = segs if segs is not None else DR.segments(g)
            out += MS.marked([(GR.TERRAIN, DR.debris_lines(g, pose, game, segs, room))])
    return fit(out, tail, cap)


def fit(out: list, tail: list, cap: int | None) -> list:
    """The frame's lines and its tail (the palette's and the sounds), at most cap: the lines cut
    to leave the tail room (the frame's colours and sounds are never lost)."""
    if cap is None:
        return out + tail
    return out[:max(0, cap - len(tail))] + tail


BANNER_FRAMES = round(4 / GR.FRAME_DT)  # a level's first 4 s: ATTACK WAVE and its number (issue #10),
BANNER_X, BANNER_NUM_X, BANNER_ROW = 58, 106, 36   # just below the HUD (the tally's sprites)


def text_sprites(game, ship, drawn: int) -> list:
    """The words, (left, top, n): on the planetoid, for a level's first BANNER_FRAMES (arriving
    or attacking), ATTACK WAVE and the level's number (issue #10), if the list (MAX_SPRITES) has
    room for them all. The battle in space's: DESTROY THE MOTHERSHIPS for its first
    DESTROY_FRAMES; TRACTOR FIELD, blinking (frame bit 2), while the ship is at the shell's edges
    (within TRACTOR_EDGE); if the list (MAX_SPRITES) has room."""
    from . import flight_ref as F
    out = []
    if not game.gone and game.phase in (GR.ARRIVE, GR.ATTACK) and game.level_t < BANNER_FRAMES:
        out = [(BANNER_X, BANNER_ROW, HR.SP.TALLY_FIRST)] + [
            (BANNER_NUM_X + 4 * k, BANNER_ROW, HR.SP.TALLY_DIGITS + int(c)) for k, c in enumerate(str(game.level))]
        art = HR.SP.tally_sprites()                     # (placed by their untrimmed corners, as the ARM does)
        out = [(x - art[n - HR.SP.TALLY_FIRST].ax, y - art[n - HR.SP.TALLY_FIRST].ay, n) for x, y, n in out]
        return out if drawn + len(out) <= HR.SP.MAX_SPRITES else []
    if game.phase != GR.SPACE:
        return out
    if game.phase_t < GR.DESTROY_FRAMES:
        out += [(*HR.SP.TEXT_AT[0], HR.SP.TEXT_FIRST), (*HR.SP.TEXT_AT[1], HR.SP.TEXT_FIRST + 1)]
    if ship is not None and game.frame & 4 and (ship.alt >= F.SPACE_TOP - GR.TRACTOR_EDGE
                                                 or ship.alt <= F.SPACE_FLOOR + GR.TRACTOR_EDGE):
        out.append((*HR.SP.TEXT_AT[2], HR.SP.TEXT_FIRST + 2))
    return out[:max(0, HR.SP.MAX_SPRITES - drawn)]


TALLY_ROW, BONUS_ROW = 96, 120  # the tally's (Planetoid's text rows 12 and 15)
TALLY_X = (32, 88, 56)          # its words' left: character cells 4, 11, 7
LEVEL_X, BONUS_X = 80, 84       # its numbers' left (digits 4 pixels apart)
MAN_X, MAN_Y, MAN_DX, MAN_DY, MAN_ROW = 50, 136, 6, 12, 12   # its humans: 12 a row


def tally_sprites(game, sprites) -> list:
    """The tally's sprites (the prototype's drawTally), (left, top, n): ATTACK WAVE, its
    number, COMPLETED; BONUS X, its digits and two zeros; then the humans counted so far."""
    SP = HR.SP

    def put(n, x, y):
        return x - sprites[n].ax, y - sprites[n].ay, n

    def number(v, x, y):
        return [put(SP.TALLY_DIGITS + int(c), x + 4 * k, y) for k, c in enumerate(str(v))]
    out = [put(SP.TALLY_FIRST, TALLY_X[0], TALLY_ROW)] + number(game.level, LEVEL_X, TALLY_ROW)
    out += [put(SP.TALLY_FIRST + 1, TALLY_X[1], TALLY_ROW), put(SP.TALLY_FIRST + 2, TALLY_X[2], BONUS_ROW)]
    out += number(game.bonus, BONUS_X, BONUS_ROW)
    out += [put(SP.TALLY_MAN, MAN_X + MAN_DX * (k % MAN_ROW), MAN_Y + MAN_DY * (k // MAN_ROW))
            for k in range(game.tallied)]
    return out


PALETTE = 254                   # a pseudo-line (x0 PALETTE, logical, physical, 0): the host sets
                                # that colour when it shows the frame


def palette_lines(game) -> list:
    """The logical colours to set as the frame is shown (game_ref.palette), as pseudo-lines."""
    return [(PALETTE, logical, physical, 0) for logical, physical in GR.palette(game)]


SOUND = 253                     # a pseudo-line (x0 SOUND, Planetoid's sound number, 0, 0): played
MUSIC = 252                     # a pseudo-line (x0 MUSIC, game_ref.music_byte, near, 0): the music's state
WHINE = 251                     # (x0 WHINE, the nearest carrier's closeness, height, side): its whine


def tail_lines(game) -> list:
    """The frame's tail: the palette's lines, the music's state (x0 MUSIC; x1 the nearest
    mothership's closeness), the nearest carrier's (x0 WHINE), the sounds."""
    return (palette_lines(game) + [(MUSIC, GR.music_byte(game), game.near, 0),
                                   (WHINE, game.whine, game.whine_alt, game.whine_pan)] + sound_lines(game))


def sound_lines(game) -> list:
    """The frame's sounds (game_ref.SND_*), lowest number first, as pseudo-lines."""
    return [(SOUND, n, 0, 0) for n in range(32) if game.sounds >> n & 1]


def shrapnel_sprites(g, pose: dict, game, sprites, drawn: int) -> list:
    """The ship's shrapnel while it flies (game_ref: SHRAP_FRAMES from SHRAP_START), (left,
    top, n): each block from where the ship died, projected, at its age times its velocity
    (1/64ths of a pixel or row a frame) on the screen, as Planetoid's moved; unhidden,
    unscaled, if wholly on the screen below the scanner and the list (MAX_SPRITES) has room."""
    age = GR.SHRAP_START - game.dead
    if not 0 <= age < GR.SHRAP_FRAMES:
        return []
    at = on_screen_projected(g, HR.to_camera(pose, game.shrap_at))
    if at is None:
        return []
    x0, y0 = (at[0] + 8) >> 4, (at[1] + 8) >> 4
    n = HR.SP.SHRAP_SPRITE
    out = []
    for vx, vy in game.shrap:
        if drawn + len(out) >= HR.SP.MAX_SPRITES:
            break
        place = HR.SP.place(sprites[n], x0 + ((age * vx) >> 6), y0 + ((age * vy) >> 6))
        if place is not None:
            out.append((place[0], place[1], n))
    return out


def set_top(g, game, pose: dict | None = None) -> None:
    """The screen's top for the frame: below the HUD while it shows (render_ref's g.top); and,
    the planetoid gone, the far cull (pose["far"]: motherships_ref.FAR; render's CTX_FAR)."""
    from . import hud_ref as HUD
    from . import motherships_ref as MS
    g.top = HUD.TOP_Y16 if game.hud else 0
    if pose is not None:
        pose["far"] = MS.FAR if game.gone else 0
