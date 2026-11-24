"""The ship's flight and the chase camera, in integers, as the ARM does them.

This follows the browser prototype (labs/prototype/game.js, written up in
docs/gameplay.md): great-circle flight over the planetoid at a radial
altitude, banked turns, thrust and reverse decaying to a hover, eased climb
and descent, and the oblique chase camera with its yaw locked to the
heading and its pitch set by the ship's clearance and climb rate.

It ticks at the prototype's 25 Hz (the target, at 12.5 fps, runs two ticks
a frame), so its dynamics are the prototype's tick for tick. Every product
is of two 16-bit signed numbers (render_ref.m16: the ARM's quarter-squares
multiply) and every division a shift. It is the reference the ARM code
(arm/flight.s) is tested against bit for bit; it is tested against the
prototype itself (tests/oracle/prototype_flight.mjs) to a tolerance.

Units:

* world lengths: 8192 per R (as the renderer's);
* unit vectors (u, the radial; h, the heading): 1.28 in 32 bits, so a
  tick's small step keeps its precision (in 1.14 a step of 0.004 rad moves
  a component by about 65 units: a percent off each tick, accumulating). A
  product with a 16-bit number splits the vector into 14-bit halves: two
  16-bit multiplies a component. The camera and the renderer take the high
  halves, 1.14;
* altitudes (alt, cam_alt, cam_clear): 1/16 world units, and climb in those
  per tick;
* speed: 2^-16 rad/s; bank: 1.14 (-1 to 1); angles: 2^-19 rad (per tick
  rotations) or 2^-14 rad (the camera's pitch).

The camera: with its yaw locked to the heading, the prototype's look-at from
behind and above reduces to a forward vector f = h cos p - u sin p, pitched
down by p, with right r = h x u and up r x f. p comes from a table of the
ship's clearance (the prototype's pitch for the ground cross, never shallower
than the base view's), less a term in the smoothed rate of climb. From LOW_FROM
to the ceiling it blends (by k, a table of the camera's altitude: 0 to 1,
eased) to the low camera: LOW_TOP above the ship, LOW_BACK behind, pitched by
LOW_PITCH (framing the ship at row LOW_ROW).

Soft landing: touching the terrain slower than SOFT_SPEED over it sets the ship
down on it (landed: its sprite and beam level); faster, the game destroys it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .motherships_ref import MS_HALF, MS_RADIUS
from .render_ref import m16

S = 8192          # world units per R
ONE = 1 << 14     # 1.14
SUB = 16          # altitude sub-units per world unit
TICK_HZ = 25

# keys (one bit each)
KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN, KEY_THRUST, KEY_REVERSE = 1, 2, 4, 8, 16, 32

# the prototype's flight constants (labs/prototype/game.js FLIGHT, CAM), per tick
MAX_SPEED = round(0.35 * 65536)                    # rad/s, 2^-16
ACCEL = round(0.5 / TICK_HZ * 65536)               # per tick
DRAG = round(math.exp(-1.2 / TICK_HZ) * ONE)       # speed factor per tick, 1.14
SPEED_TO_ANGLE = round(2 ** 19 / TICK_HZ / 65536 * 65536)  # speed (2^-16 rad/s) * this >> 16 = 2^-19 rad a tick
TURN = round(math.radians(40) / TICK_HZ * 2 ** 19)  # 2^-19 rad a tick at full bank
MAX_CLIMB = round(0.25 * S * SUB / TICK_HZ)        # alt units a tick
MAX_DESCENT = round(0.18 * S * SUB / TICK_HZ)
CEILING = 1.65
ALT_MIN, ALT_MAX = S * SUB, round(CEILING * S * SUB)  # 1.0 R, the ceiling
# In space (the planetoid gone: Ship.space) the band is a shell about the motherships' height,
# SHELL of their diameters (twice MS_HALF, centre to apex) above and below it (the prototype's
# SPACE.floor, SPACE.top: 1.54-2.26 R); below its floor (the planetoid just gone), the ship's
# least height rises SPACE_PULL a tick (0.2 R/s), dragging it up into the shell
SHELL = 1.5
SPACE_FLOOR = round((MS_RADIUS - SHELL * 2 * MS_HALF) * SUB)
SPACE_TOP = round((MS_RADIUS + SHELL * 2 * MS_HALF) * SUB)
SPACE_PULL = round(0.2 * S * SUB / TICK_HZ)
START_ALT = 1.36                                   # R: the game's start (and where victory sends the ship)
GONE_GROUND = S // 2                               # the ground then (the prototype's terrainR: 0.5 R)
PITCH_MIN = -8191                                  # the pitch's least (sin_cos14's tables: -0.5 rad)
SOFT_SPEED = round(0.05 * 65536)                   # rad/s, 2^-16: slower, touching down is landing
# The aim (the beam's and reticle's tilt, -1 to 1 of its most, 1.14): eased towards the rate of
# climb's share of its maximum (descent: of its maximum descent; 0 landed), slowly (AIM_LAG),
# so the aim is steady while the flight stays agile (the user)
AIM_LAG = 0.4
AIM_KU = round(ONE * 2048 / MAX_CLIMB)                # share = climb AIM_KU >> 11 (AIM_KD >> 10)
AIM_KD = round(ONE * 1024 / MAX_DESCENT)


def ease_factor(lag: float) -> int:
    """The prototype's ease(lag) = 1 - exp(-dt / lag), as 0.16."""
    return round((1 - math.exp(-1 / TICK_HZ / lag)) * 65536)


EASE_BANK, EASE_CLIMB = ease_factor(0.4), ease_factor(0.25)
EASE_AIM = ease_factor(AIM_LAG)
EASE_CAM_ALT, EASE_CAM_CLEAR, EASE_CAM_CLIMB = ease_factor(0.5), ease_factor(0.4), ease_factor(0.3)

CAM_BACK, CAM_UP, CAM_AHEAD, CAM_DROP = 0.35, 0.20, 0.30, 0.12
HFOV_DEG, NDC_ASPECT = 60.0, 320 / 256
PITCH_PER_CLIMB = math.radians(15) / 0.25          # rad per R/s of climb
# rad (2^-14) per alt unit a tick of smoothed climb: * this >> 13
CLIMB_TO_PITCH = round(PITCH_PER_CLIMB * TICK_HZ / (S * SUB) * 2 ** 14 * 2 ** 13)
CLEAR_STEP = 64                                    # world units between pitch-table entries


def _pitch_float(h: float) -> float:
    """The prototype's view pitch at clearance h (R), before the climb term."""
    tan_h = math.tan(math.radians(HFOV_DEG) / 2)
    vhalf = math.atan(tan_h / NDC_ASPECT)
    back = CAM_BACK + 0.4 * h
    foot = math.atan((CAM_UP + h) / back)
    return max(math.atan((CAM_UP + CAM_DROP) / (back + CAM_AHEAD)), foot - 0.80 * vhalf)


PITCH_TABLE = [round(_pitch_float(k * CLEAR_STEP / S) * ONE) for k in range(66)]  # 2^-14 rad

LOW_FROM, LOW_TOP, LOW_BACK, LOW_ROW = 1.2, 0.06, 0.35, 150


def _low_pitch() -> float:
    vhalf = math.atan(math.tan(math.radians(HFOV_DEG) / 2) / NDC_ASPECT)
    return math.atan(math.tan(vhalf) * (128 - LOW_ROW) / 128) + math.atan(LOW_TOP / LOW_BACK)


def _low_k(x: float) -> float:
    t = min(1.0, max(0.0, x / ((CEILING - LOW_FROM) * S)))
    return t * t * (3 - 2 * t)


LOW_PITCH = round(_low_pitch() * ONE)                 # 2^-14 rad
LOW_TABLE = [round(_low_k(j * CLEAR_STEP) * ONE) for j in range(61)]  # k (1.14) by the camera's height
LOW_MAX = CLEAR_STEP * (len(LOW_TABLE) - 2)           # world units above LOW_FROM: k is 1 beyond
SIN_TABLE = [round(math.sin((k - 32) / 64) * ONE) for k in range(130)]  # at 1/64 rad from -0.5
COS_TABLE = [round(math.cos((k - 32) / 64) * ONE) for k in range(130)]


def table_lerp(table: list[int], index: int, frac: int, frac_bits: int) -> int:
    a, b = table[index], table[index + 1]
    return a + (m16(b - a, frac) >> frac_bits)


def sin_cos14(p: int) -> tuple[int, int]:
    """sin and cos (1.14) of p (2^-14 rad, -0.5 to 1.5 rad), from the tables."""
    q = p + 8192
    assert 0 <= q < 129 * 256, p
    i, frac = q >> 8, q & 255
    return table_lerp(SIN_TABLE, i, frac, 8), table_lerp(COS_TABLE, i, frac, 8)


def dot14(a, b) -> int:
    return (m16(a[0], b[0]) + m16(a[1], b[1]) + m16(a[2], b[2])) >> 14


def cross14(a, b) -> tuple[int, int, int]:
    return ((m16(a[1], b[2]) - m16(a[2], b[1])) >> 14,
            (m16(a[2], b[0]) - m16(a[0], b[2])) >> 14,
            (m16(a[0], b[1]) - m16(a[1], b[0])) >> 14)


def combine(a, ka: int, b, kb: int) -> tuple[int, int, int]:
    """a ka + b kb, all 1.14."""
    return tuple((m16(x, ka) + m16(y, kb)) >> 14 for x, y in zip(a, b))


def hi(v) -> tuple[int, int, int]:
    """A 1.28 vector's 1.14 high halves."""
    return tuple(c >> 14 for c in v)


def scale28(c: int, k: int, shift: int) -> int:
    """c (1.28) * k (16-bit) >> shift, from c's two 14-bit halves."""
    return (m16(c >> 14, k) >> (shift - 14)) + (m16(c & 0x3FFF, k) >> shift)


def rotate28(a, b, ang: int):
    """a cos(ang) + b sin(ang), for 1.28 vectors and a small angle (2^-19 rad):
    a - a ang^2 / 2 + b (ang - ang^3 / 6)."""
    t = m16(ang, ang) >> 19                                  # ang^2, 2^-19
    s19 = ang - (m16(m16(ang, t) >> 19, 10923) >> 16)        # sin, 2^-19
    return tuple(x - scale28(x, t, 20) + scale28(y, s19, 19) for x, y in zip(a, b))


def dot28(a, b) -> int:
    """a . b in 2.28, from the halves (the lows' product, below 2^-28, is dropped)."""
    hh = sum(m16(x >> 14, y >> 14) for x, y in zip(a, b))
    hl = sum(m16(x >> 14, y & 0x3FFF) + m16(x & 0x3FFF, y >> 14) for x, y in zip(a, b))
    return hh + (hl >> 14)


def renormalise28(v):
    """v (1 - e / 2), e = |v|^2 - 1: one Newton step, for |v| near 1."""
    e = dot28(v, v) - (1 << 28)
    assert abs(e) < 1 << 15, e
    return tuple(c - scale28(c, e, 29) for c in v)


def ease(x: int, target: int, k: int, pre: int = 0) -> int:
    """x moved towards target by the fraction k (0.16), rounded; the difference is
    shifted right by pre first, to fit the multiply."""
    sh = 16 - pre
    return x + ((m16((target - x) >> pre, k) + (1 << (sh - 1))) >> sh)


@dataclass
class Ship:
    u: tuple = (0, 0, 1 << 28)
    h: tuple = (1 << 28, 0, 0)
    alt: int = round(1.2 * S * SUB)
    speed: int = 0
    bank: int = 0
    climb: int = 0
    cam_alt: int = round(1.2 * S * SUB)
    cam_clear: int = round(0.15 * S * SUB)
    cam_climb: int = 0
    rate: int = 0         # the altitude's change in the last tick (the camera pitches with it)
    landed: int = 0       # 1 while set down on the terrain (soft landing)
    aim: int = 0          # the beam's tilt, 1.14 of its most (eased: AIM_LAG)
    space: int = 0        # the planetoid gone (the game sets it): the shell's band, the ground
                          # GONE_GROUND, the camera's clearance from 1.0 R
    vantage: int = 0      # the camera's share of the vantage (1.14; the game eases it: the prototype's
                          # G.vantage), the planetoid's destruction watched from above
    vm: tuple = (0, 0, 0) # the motherships' middle: their directions' unit sum (1.14; the game's)

    @classmethod
    def start(cls, u=(0.3, 0.8, 0.5), alt: float = 1.2) -> "Ship":
        """The prototype's start: u along (0.3, 0.8, 0.5), heading towards x."""
        n = math.sqrt(sum(c * c for c in u))
        uf = [c / n for c in u]
        hf = [1 - uf[0] * uf[0], -uf[0] * uf[1], -uf[0] * uf[2]]
        m = math.sqrt(sum(c * c for c in hf))
        return cls(u=tuple(round(c * (1 << 28)) for c in uf), h=tuple(round(c / m * (1 << 28)) for c in hf),
                   alt=round(alt * S * SUB), cam_alt=round(alt * S * SUB))


def tick(s: Ship, keys: int, ground) -> int:
    """One 1/25 s tick of the prototype's update (the ship's part), in place.
    ground: the terrain's radius beneath the ship, world units; or a function of the
    direction (1.14), looked up once the ship has moved (as radial_ref.radius).
    Returns the ground used."""
    bank_cmd = (ONE if keys & KEY_LEFT else 0) - (ONE if keys & KEY_RIGHT else 0)
    s.bank = ease(s.bank, bank_cmd, EASE_BANK, 1)
    fwd, rev = keys & KEY_THRUST, keys & KEY_REVERSE
    if fwd and not rev:
        s.speed = min(MAX_SPEED, s.speed + ACCEL)
    elif rev and not fwd:
        s.speed = max(-MAX_SPEED, s.speed - ACCEL)
    else:
        s.speed = m16(s.speed, DRAG) >> 14
    climb_cmd = (MAX_CLIMB if keys & KEY_UP else 0) - (MAX_DESCENT if keys & KEY_DOWN else 0)
    s.climb = ease(s.climb, climb_cmd, EASE_CLIMB)
    alt0 = s.alt
    if s.space:                                          # the shell (below it: dragged up)
        s.alt = max(min(SPACE_FLOOR, s.alt + SPACE_PULL), min(SPACE_TOP, s.alt + s.climb))
    else:
        s.alt = min(ALT_MAX, max(ALT_MIN, s.alt + s.climb))
    # turn about u, then advance along the great circle
    w = tuple(c << 14 for c in cross14(hi(s.u), hi(s.h)))  # u x h (its precision is the turn's)
    s.h = rotate28(s.h, w, m16(s.bank, TURN) >> 14)
    ang = m16(s.speed, SPEED_TO_ANGLE) >> 16
    u, h = s.u, s.h
    s.u = renormalise28(rotate28(u, h, ang))
    h = rotate28(h, u, -ang)
    d = dot28(s.u, h)                                    # h tangent to the new u, unit
    assert abs(d) < 1 << 15, d
    s.h = renormalise28(tuple(c - scale28(uc, d, 28) for c, uc in zip(h, s.u)))
    if s.space:
        ground = GONE_GROUND
    elif callable(ground):
        ground = ground(hi(s.u))
    # soft landing: slow enough, touching the terrain sets the ship down on it
    s.landed = int(s.alt <= ground * SUB and abs(s.speed) < SOFT_SPEED)
    if s.landed:
        s.alt = ground * SUB
        s.climb = max(0, s.climb)
    s.rate = s.alt - alt0
    # the aim, eased towards the climb's share
    if s.landed:
        share = 0
    elif s.climb >= 0:
        share = min(ONE, m16(s.climb, AIM_KU) >> 11)
    else:
        share = max(-ONE, m16(s.climb, AIM_KD) >> 10)
    s.aim = ease(s.aim, share, EASE_AIM, 1)
    # the camera's smoothed altitude, clearance and rate of climb
    s.cam_alt = ease(s.cam_alt, s.alt, EASE_CAM_ALT, 2)
    s.cam_clear = ease(s.cam_clear, s.cam_alt - (S * SUB if s.space else ground * SUB), EASE_CAM_CLEAR, 2)
    s.cam_climb = ease(s.cam_climb, s.rate, EASE_CAM_CLIMB)
    return ground


# The ship's sprite is drawn as seen from the camera's elevation above it, in VIEW_STEPS:
# about 27, 18 and 10 degrees (labs shipmodel.ELEVATIONS), split at 22.5 and 14 degrees.
VIEW_TANS = (round(math.tan(math.radians(22.5)) * 1024), round(math.tan(math.radians(14)) * 1024))


def _placement(s: Ship) -> tuple[int, int, int, int]:
    """(pitch before the climb's term, 2^-14 rad; the clearance; back; lift), world units."""
    clear = max(0, s.cam_clear >> 4)                           # world units
    clear = min(clear, CLEAR_STEP * (len(PITCH_TABLE) - 2))
    p = table_lerp(PITCH_TABLE, clear >> 6, clear & 63, 6)
    x = min(max(0, (s.cam_alt >> 4) - round(LOW_FROM * S)), LOW_MAX)
    k = table_lerp(LOW_TABLE, x >> 6, x & 63, 6)           # the low camera's share
    p += m16(LOW_PITCH - p, k) >> 14
    back = round(CAM_BACK * S) + (m16(clear, round(0.4 * ONE)) >> 14)
    back += m16(round(LOW_BACK * S) - back, k) >> 14
    lift = (s.cam_alt >> 4) + round(CAM_UP * S) + (m16(round(LOW_TOP * S) - round(CAM_UP * S), k) >> 14)
    return p, clear, back, lift


def view_step(s: Ship) -> int:
    """The camera's elevation above the ship, as seen (its height over the ship, lag
    and all, against its distance behind): 0 above tan 22.5 degrees, 1 above tan 14, else 2."""
    _, _, back, lift = _placement(s)
    up = (lift - (s.alt >> 4)) << 10
    return 0 if up > m16(back, VIEW_TANS[0]) else 1 if up > m16(back, VIEW_TANS[1]) else 2


def camera_pose(s: Ship) -> dict:
    """The chase camera for the ship: {"eye": world units, "basis": rows r, u, f in 1.14},
    as render_ref.project_edges takes a pose; blended towards the vantage by its share
    (vantage_pose)."""
    p, clear, back, lift = _placement(s)
    p -= m16(s.cam_climb, CLIMB_TO_PITCH) >> 13
    p = max(PITCH_MIN, p)
    sp, cp = sin_cos14(p)
    u, h = hi(s.u), hi(s.h)
    f = combine(h, cp, u, -sp)
    r = cross14(h, u)
    up = cross14(r, f)
    eye = tuple((m16(uc, lift) - m16(hc, back)) >> 14 for uc, hc in zip(u, h))
    vk = vantage_k(s)
    if vk > 0:
        eye, r, up, f = vantage_pose(s, vk, eye, f)
    return {"eye": list(eye), "basis": [list(r), list(up), list(f)]}


# The planetoid's destruction watched from a vantage (the prototype's VANTAGE; docs/decisions.md:
# 2.4 R, not its 2.8, for the frame's lines and time): above the motherships' height, back past
# the ship from their middle M by VANTAGE_BEHIND, looking at M VANTAGE_LOOK, up its own radial
VANTAGE_R = round(2.4 * S)                         # world units
VANTAGE_LOOK = round(1.4 * S)
VANTAGE_BEHIND = (round(math.cos(0.15) * ONE), round(math.sin(0.15) * ONE))
VANTAGE_HUD = ONE // 2                             # the vantage's share past this: no HUD (vantage_hides_hud)


def vantage_k(s: Ship) -> int:
    """The vantage's share of the camera (1.14): smoothstep of the game's eased weight (0 with no
    motherships' middle)."""
    w = s.vantage
    if w <= 0 or s.vm == (0, 0, 0):
        return 0
    x2 = m16(w, w) >> 14
    return 3 * x2 - 2 * (m16(x2, w) >> 14)


def vantage_hides_hud(s: Ship) -> bool:
    """Is the camera mostly the vantage's (its share past VANTAGE_HUD)? Then the scanner and HUD,
    the ship's, are not drawn (and the frame's lines have room for the terrain seen from there)."""
    return vantage_k(s) > VANTAGE_HUD


def unit14(v) -> tuple:
    """v (16-bit components) as a unit vector, 1.14: divided by its length."""
    from .render_ref import idiv
    n = math.isqrt(sum(m16(c, c) for c in v))
    return tuple(idiv(c << 14, n, 15) for c in v)


def vantage_pose(s: Ship, vk: int, eye, f) -> tuple:
    """The chase camera (eye, f) blended by vk (1.14) towards the vantage (the prototype's): the
    vantage's direction ed on the great circle from M through the ship, the ship's angle from M
    plus VANTAGE_BEHIND (cos and sin by their sums), the eye VANTAGE_R along it, looking at M
    VANTAGE_LOOK; the eye, the forward (normalised) and the up hint (u to ed) blended; right the
    forward x up, normalised; up right x forward. -> (eye, r, up, f)."""
    M, u = s.vm, hi(s.u)
    c = dot14(u, M)
    w = [a - (m16(c, b) >> 14) for a, b in zip(u, M)]
    sn = math.isqrt(sum(m16(x, x) for x in w))
    away = unit14(w) if sn > 0 else tuple(-x for x in hi(s.h))
    cb, sb = VANTAGE_BEHIND
    cos_a = (m16(c, cb) - m16(sn, sb)) >> 14
    sin_a = (m16(sn, cb) + m16(c, sb)) >> 14
    ed = combine(M, cos_a, away, sin_a)
    ev = [m16(x, VANTAGE_R) >> 14 for x in ed]
    fv = unit14([(m16(x, VANTAGE_LOOK) >> 14) - e for x, e in zip(M, ev)])
    k1 = ONE - vk
    eye = tuple((m16(a, k1) + m16(b, vk)) >> 14 for a, b in zip(eye, ev))
    f = unit14(combine(f, k1, fv, vk))
    r = unit14(cross14(f, combine(u, k1, ed, vk)))
    return eye, r, cross14(r, f), f


def ship_pitch(s: Ship) -> int:
    """The ship's sprite (and beam) pitch: 1 climbing, -1 diving (beyond a quarter of the
    maximum rate either way), 0 level or landed."""
    if s.landed:
        return 0
    return 1 if s.climb > MAX_CLIMB // 4 else -1 if s.climb < -(MAX_DESCENT // 4) else 0


# the flight block, as arm/flight.s keeps the ship (word offsets x 4)
BLOCK = dict(U=0, H=12, ALT=24, SPEED=28, BANK=32, CLIMB=36, CAM_ALT=40, CAM_CLEAR=44, CAM_CLIMB=48,
             KEYS=52, GROUND=56, W=64, HR=76, UN=88, H2=100, RADIAL=112, RATE=116, LANDED=120,
             LOWK=124, VIEW=128, AIM=132, SPACE=136, VANTAGE=140, VM=144)  # (LOWK: camera_pose's scratch;
BLOCK_BYTES = 160                                                         # VIEW: its view_step)


def block_words(s: Ship, keys: int = 0, ground: int = S, radial: int = 0) -> list[int]:
    """The flight block; radial: the address of the terrain index (radial.s), so that each
    tick looks up the ground beneath the ship (0: ground stays as given)."""
    w = [0] * (BLOCK_BYTES // 4)
    w[BLOCK["RADIAL"] // 4] = radial
    w[0:3], w[3:6] = s.u, s.h
    for name, v in (("ALT", s.alt), ("SPEED", s.speed), ("BANK", s.bank), ("CLIMB", s.climb),
                    ("CAM_ALT", s.cam_alt), ("CAM_CLEAR", s.cam_clear), ("CAM_CLIMB", s.cam_climb),
                    ("KEYS", keys), ("GROUND", ground), ("RATE", s.rate), ("LANDED", s.landed),
                    ("AIM", s.aim), ("SPACE", s.space), ("VANTAGE", s.vantage)):
        w[BLOCK[name] // 4] = v
    w[BLOCK["VM"] // 4:BLOCK["VM"] // 4 + 3] = s.vm
    return w


def ship_from_words(w: list[int]) -> Ship:
    g = lambda name: w[BLOCK[name] // 4]
    return Ship(u=tuple(w[0:3]), h=tuple(w[3:6]), alt=g("ALT"), speed=g("SPEED"), bank=g("BANK"), climb=g("CLIMB"),
                cam_alt=g("CAM_ALT"), cam_clear=g("CAM_CLEAR"), cam_climb=g("CAM_CLIMB"), rate=g("RATE"),
                landed=g("LANDED"), aim=g("AIM"), space=g("SPACE"), vantage=g("VANTAGE"),
                vm=tuple(w[BLOCK["VM"] // 4:BLOCK["VM"] // 4 + 3]))


def write_asm_tables(dirpath) -> None:
    """flight-tables.s for arm/flight.s: the constants and tables above, so the two agree."""
    from pathlib import Path
    consts = dict(MAX_SPEED=MAX_SPEED, ACCEL=ACCEL, DRAG=DRAG, SPEED_TO_ANGLE=SPEED_TO_ANGLE, TURN=TURN,
                  SPACE_FLOOR=SPACE_FLOOR, SPACE_TOP=SPACE_TOP, SPACE_PULL=SPACE_PULL, GONE_GROUND=GONE_GROUND, PITCH_MIN=PITCH_MIN,
                  MAX_CLIMB=MAX_CLIMB, MAX_DESCENT=MAX_DESCENT, ALT_MIN=ALT_MIN, ALT_MAX=ALT_MAX,
                  EASE_BANK=EASE_BANK, EASE_CLIMB=EASE_CLIMB, EASE_CAM_ALT=EASE_CAM_ALT,
                  EASE_CAM_CLEAR=EASE_CAM_CLEAR, EASE_CAM_CLIMB=EASE_CAM_CLIMB, CLIMB_TO_PITCH=CLIMB_TO_PITCH,
                  CLEAR_MAX=CLEAR_STEP * (len(PITCH_TABLE) - 2), CAM_BACK=round(CAM_BACK * S),
                  CAM_BACK_PER_CLEAR=round(0.4 * ONE), CAM_UP=round(CAM_UP * S),
                  SOFT_SPEED=SOFT_SPEED, AIM_KU=AIM_KU, AIM_KD=AIM_KD, EASE_AIM=EASE_AIM, LOW_FROM=round(LOW_FROM * S), LOW_MAX=LOW_MAX, LOW_PITCH=LOW_PITCH,
                  LOW_BACK=round(LOW_BACK * S), LOW_TOP=round(LOW_TOP * S),
                  VIEW_TAN0=VIEW_TANS[0], VIEW_TAN1=VIEW_TANS[1], VANTAGE_R=VANTAGE_R, VANTAGE_LOOK=VANTAGE_LOOK,
                  VANTAGE_BC=VANTAGE_BEHIND[0], VANTAGE_BS=VANTAGE_BEHIND[1], VANTAGE_HUD=VANTAGE_HUD,
                  KEY_LEFT=KEY_LEFT, KEY_RIGHT=KEY_RIGHT, KEY_UP=KEY_UP, KEY_DOWN=KEY_DOWN,
                  KEY_THRUST=KEY_THRUST, KEY_REVERSE=KEY_REVERSE)
    consts.update({f"FL_{k}": v for k, v in BLOCK.items()})
    lines = ["@ Generated by phgame.flight_ref.write_asm_tables: do not edit."]
    lines += [f"        .equ    {k}, {v}" for k, v in consts.items()]
    for name, table in (("pitch_table", PITCH_TABLE), ("low_table", LOW_TABLE), ("sin_table", SIN_TABLE),
                        ("cos_table", COS_TABLE)):
        lines.append(f"{name}:")
        for i in range(0, len(table), 8):
            lines.append("        .word   " + ", ".join(str(v) for v in table[i:i + 8]))
    Path(dirpath).mkdir(parents=True, exist_ok=True)
    (Path(dirpath) / "flight-tables.s").write_text("\n".join(lines) + "\n")
