// Planetoid Horizons: browser gameplay prototype.
//
// A MODE 2 (160x256, 8 colours) framebuffer at 25 fps, drawing what the
// BBC/ARM pair would draw: terrain by back-face culling plus the agreed
// floating-horizon-with-owner-check hidden-line method; pre-rendered
// sprites (5 rotations, size steps) with whole-sprite occlusion through the
// exact radial terrain index; the oblique stereographic scanner; the
// altimeter. Data comes from `phgeom proto-data` (labs/out/proto/planetoid.json).

const Q = new URLSearchParams(location.search);
// ?cam=classic: the original camera, 1.45 R ceiling, 64-row HUD, motherships at 1.65 R, level beam.
// Otherwise (docs/decisions.md, "a camera that levels with the ship"): the camera drops towards
// the ship's height as it climbs (?camtop: its height above the ship at the ceiling, R), framing
// the ship at a screen row (?shiprow); ?ceiling (R); the beam follows the nose (?beampitch, deg).
const CLASSIC = Q.get('cam') === 'classic';
const W = 160, H = 256, SCANNER_ROWS = CLASSIC ? 64 : 32;
const SCALE_X = 6, SCALE_Y = 3;
const FPS = 25, DT = 1 / FPS;
const PIXEL_ASPECT = (4 / 3) * (H / W); // MODE 2 pixel width in row heights (~2.13)
const NDC_ASPECT = 320 / 256;
// palette indices: 0 transparent/black, 1 red, 2 green, 3 yellow, 4 blue, 5 magenta, 6 cyan, 7 white, 8 opaque black
const RGB = [[0, 0, 0], [255, 0, 0], [0, 255, 0], [255, 255, 0], [0, 0, 255], [255, 0, 255], [0, 255, 255], [255, 255, 255], [0, 0, 0]];
const RED = 1, GREEN = 2, YELLOW = 3, BLUE = 4, MAGENTA = 5, CYAN = 6, WHITE = 7;

const CAM = { back: 0.35, up: 0.20, ahead: 0.30, drop: 0.12, hfov: 60, near: 0.01,
  pitchPerClimb: (15 * Math.PI / 180) / 0.25 };  // radians of view pitch per R/s of climb (15 deg at full climb)
const TAN_H = Math.tan((CAM.hfov * Math.PI / 180) / 2);

const FLIGHT = {
  maxSpeed: 0.35, accel: 0.5, drag: 1.2,           // rad/s, rad/s^2, 1/s (decay to hover)
  maxTurn: 40 * Math.PI / 180, bankLag: 0.4,      // rad/s at full bank
  maxClimb: 0.25, maxDescent: 0.18, climbLag: 0.25, // R/s
  // The camera's yaw is locked to the heading (no lag): the laser then always
  // runs straight up the screen to its vanishing point, and the ship shows its
  // bank as roll. (With a lagged camera the heading swings ahead of the view;
  // because the camera looks almost along the beam, even a few degrees of
  // yaw throw the beam far sideways on screen: ~74 deg at 0.6 s lag.)
  ceiling: CLASSIC ? 1.45 : Number(Q.get('ceiling') ?? 1.65), cameraLag: Number(new URLSearchParams(location.search).get('camlag') ?? 0) || 0, cameraAltLag: 0.5,
  assistLook: 1.5, assistClear: 0.04, assistGain: 3.0,
};
const SIZES = { raider: 0.012, mothership: 0.07 * 1.6, human: 0.010 };
const GRAVITY = 0.45;          // R/s^2, towards the centre
const LASER_RANGE = CLASSIC ? 0.8 : 0.5, LASER_HIT = 0.03;  // (0.5 straight: at most 0.07 R above your altitude at 1.65 R)
// Soft landing: touching the terrain this slowly (rad/s over the surface; the speed bar's
// first three pixels) sets the ship down on it rather than destroying it (not ?cam=classic).
const SOFT_SPEED = CLASSIC ? 0 : Number(Q.get('softspeed') ?? 0.05);
const BOMB_LOFT = 0.6;         // R/s, upward at release
const MOTHERSHIP_ALT = CLASSIC ? 1.65 : 1.9, ABDUCT_ALT = CLASSIC ? 1.55 : 1.78;  // the game's: lost at the mothership's bottom
// The low camera: from LOW.from up to the ceiling it blends from the classic view (CAM.up above
// the ship, CAM.back + 0.4 clearance behind, pitched to keep the ground beneath the ship in view)
// to one LOW.top above and LOW.back behind, pitched to keep the ship at screen row LOW.row.
const LOW = { from: 1.2, top: Number(Q.get('camtop') ?? 0.06), back: Number(Q.get('camback') ?? 0.35),
  row: Number(Q.get('shiprow') ?? 150) };
const LASER_PITCH = CLASSIC ? 0 : Number(Q.get('beampitch') ?? 12) * Math.PI / 180;  // up climbing, down diving
const LASER_BIAS = CLASSIC ? 0 : 12 * Math.PI / 180;   // the weapon's built-in downward bias
const AIM_LAG = 0.4;                                   // s: the aim's inertia
// Released humans drift down slowly (not under the bombs' gravity), giving
// time to catch them. Dropped from more than safeDrop above the ground, a
// human dies on landing unless caught first.
const HUMAN = { fallAccel: 0.1, fallTerminal: 0.06, safeDrop: 0.12 };  // R/s^2, R/s, R
const RAIDER = {
  seekSpeed: 0.08,    // rad/s over the surface towards a human
  cruise: 1.15,       // R, height while travelling
  climb: 0.08,        // R/s
  carrySpeed: 0.06,   // rad/s towards the mothership while carrying
  carryClimb: 0.035,  // R/s while carrying (slow: ~19 s from the ground to a mothership, the window for a rescue)
  dock: 0.06,         // R, delivery distance at the mothership
  initialPerMothership: 1,
  spawnEvery: [40, 60], // s, per living mothership: with docking, this sets the abduction rate
  maxAlive: 6,
  firstSpawn: [20, 30], // s
};

// ---------------------------------------------------------------------------
// levels (docs/progression.md): each level's motherships warp in, launch the raiders they
// carry over about 2.5 minutes, and warp out when every one is launched and gone; then
// Planetoid's tally. No end: each level a little harder. Every 4th level the planetoid
// changes colour and its humans are restored.
const LAND_COLOURS = [RED, GREEN, YELLOW, CYAN, MAGENTA, BLUE, WHITE];
const WARP = 2.0;                      // s: a mothership warping in or out
const LEVEL_LAUNCHING = 150;           // s: over which a level's raiders are launched
function levelPlan(n) {
  const ships = Math.min(D.motherships.length, n === 1 ? 1 : n <= 4 ? 2 : 3);
  const raiders = Math.min(24, 8 + 2 * (n - 1));
  const perShip = Math.ceil(raiders / ships);
  return {
    ships, raiders, perShip, interval: LEVEL_LAUNCHING / perShip,
    speed: Math.min(1.2, 0.5 + 0.1 * (n - 1)),     // the raiders' speeds, of the prototype's: slow at first
    shoot: n >= 2,                                  // raiders shoot (when they can be seen)
    bombers: n >= 3 ? Math.min(5, n - 1) : 0,
    pods: n >= 4 ? Math.min(3, n - 3) : 0,
    shotSpeed: 0.12 + 0.03 * (n - 2),               // R/s: bullets at least this fast (Planetoid's _shootspeed)
    land: LAND_COLOURS[Math.floor((n - 1) / 4) % LAND_COLOURS.length],
  };
}

// Planetoid's tally screen (done_level): its words in its custom characters (the loader's
// DATA: two 4-pixel letters to a character), its score digits (e00.asm), its humanoid
// (imgMan), in its flashing colour
const PCHARS = { 224: 'EEA4A4E4A4A4A400', 225: 'EE4A4A4E4A4A4A00', 226: 'EA8A8A8C8A8AEA00',
  227: '0A0A0A0A0E0E0A00', 228: 'EAAAAAEAAAA4A400', 229: 'E08080E08080E000', 230: '0E08080808080E00',
  231: 'EAAEAEAAAAAAEA00', 232: 'E8A8A8E888888E00', 233: 'EE8484E48484E400', 234: 'EC8A8AEA8A8AEC00',
  235: 'CEAAAACAAAAACE00', 236: 'AAAAEAEAEAAAAE00', 237: 'E08080E02020E000', 238: 'A0A0A040A0A0A000',
  239: '3745455755553500', 240: '5774745754545700', 241: 'EAAAAAAAAAA4E400', 242: 'EC8A8AEC8A8AEA00' };
const PDIGITS = ['1110101010101010101011100000', '0100110001000100010001001110', '1110001000101110100010001110',
  '1110001000101110001000101110', '1010101010101110001000100010', '1110100010001110001000101110',
  '1110100010001110101010101110', '1110001000100010001000100010', '1110101010101110101010101110',
  '1110101010101110001000101110'];          // 4 x 7 each
const PMAN = [[10, 10], [10, 11], [10, 11], [10, 10], [13, 13], [4, 13], [4, 13], [4, 13]];  // imgMan's logical colours
const FLASH_PAL = [MAGENTA, GREEN, CYAN, YELLOW, WHITE, YELLOW, CYAN, GREEN];  // Planetoid's FlashPal
const flashColour = () => FLASH_PAL[Math.floor((G.ticks || 0) * DT / 0.12) % 8];
const pColour = (c) => ({ 10: GREEN, 11: YELLOW, 13: MAGENTA, 4: flashColour() })[c];
function pchar(code, cx, cy, c) {
  const hex = PCHARS[code];
  if (!hex) return;
  for (let j = 0; j < 8; j++) {
    const b = parseInt(hex.substr(2 * j, 2), 16);
    for (let i = 0; i < 8; i++) if (b & (0x80 >> i)) plot(cx * 8 + i, cy * 8 + j, c, 0);
  }
}
function pnumber(n, x, y, c, zeros = false) {      // paint_bcd: digits, 4 pixels apart
  for (const ch of zeros ? String(n) : String(n)) {
    const g = PDIGITS[Number(ch)];
    for (let j = 0; j < 7; j++) for (let i = 0; i < 4; i++) if (g[j * 4 + i] === '1') plot(x + i, y + j, c, 0);
    x += 4;
  }
  return x;
}

// ---------------------------------------------------------------------------
// vectors
const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const mul = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const len = (a) => Math.hypot(a[0], a[1], a[2]);
const unit = (a) => mul(a, 1 / len(a));
const tangent = (v, u) => unit(sub(v, mul(u, dot(v, u))));
const rotateAbout = (v, axis, ang) => add(mul(v, Math.cos(ang)), mul(cross(axis, v), Math.sin(ang)));
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const ease = (lag) => 1 - Math.exp(-DT / lag);

// ---------------------------------------------------------------------------
// data
let D;            // the exported data
let terrain;      // derived terrain structures

// visible width (columns with any pixel) of a pre-rendered sprite
const spriteWidth = (sp) => {
  let lo = Infinity, hi = -1;
  for (const row of sp.px) for (let i = 0; i < row.length; i++) if (row[i] !== '0') { lo = Math.min(lo, i); hi = Math.max(hi, i); }
  return hi - lo + 1;
};

function prepare(data) {
  D = data;
  // widths of each size step (upright), for sizing raiders relative to the ship
  D.widths = {};
  for (const k of Object.keys(D.sprites)) D.widths[k] = D.sprites[k].map((rots) => spriteWidth(rots[2]));
  const faces = D.faces.map((f, i) => ({ ...f, group: f.core ? -1 - i : f.pyr }));
  const groups = new Map();
  faces.forEach((f, i) => { if (!groups.has(f.group)) groups.set(f.group, []); groups.get(f.group).push(i); });
  terrain = { faces, groups: [...groups.entries()], V: D.vertices, E: D.edges };
}

// exact terrain radius in direction d (unit): cube-map index of convex solids
function terrainR(d) {
  if (G && G.planetGone) return 0.5;                 // destroyed: nothing to hit, nothing to hide behind
  const ix = D.index, N = ix.N;
  const ad = [Math.abs(d[0]), Math.abs(d[1]), Math.abs(d[2])];
  const a = ad[0] >= ad[1] ? (ad[0] >= ad[2] ? 0 : 2) : (ad[1] >= ad[2] ? 1 : 2);
  const f = 2 * a + (d[a] > 0 ? 0 : 1);
  const o = [0, 1, 2].filter((k) => k !== a);
  const u = d[o[0]] / ad[a], v = d[o[1]] / ad[a];
  const i = Math.min(N - 1, Math.floor((u + 1) / 2 * N)), j = Math.min(N - 1, Math.floor((v + 1) / 2 * N));
  const cell = (f * N + i) * N + j;
  let g = -Infinity;
  for (const k of ix.cells_core[cell]) g = Math.max(g, dot(ix.core_m[k], d));
  for (const p of ix.cells_pyr[cell]) {
    const walls = ix.pyr_walls[p];
    let inside = true;
    for (const w of walls) if (dot(w, d) <= 0) { inside = false; break; }
    if (!inside) continue;
    const m = ix.pyr_m[p];
    g = Math.min(g, Math.max(dot(m[0], d), dot(m[1], d), dot(m[2], d), dot(m[3], d)));
  }
  return 1 / g;
}
const insideTerrain = (p) => { const r = len(p); return r < terrainR(mul(p, 1 / r)); };

// is the straight segment a->b blocked by terrain? (marching, as the ARM would)
function blocked(a, b, step = 0.012) {
  const d = sub(b, a), L = len(d), n = Math.max(2, Math.ceil(L / step));
  for (let i = 1; i < n; i++) if (insideTerrain(add(a, mul(d, i / n)))) return true;
  return false;
}

// ---------------------------------------------------------------------------
// framebuffer and drawing
const canvas = document.getElementById('screen');
const ctx = canvas.getContext('2d');
const small = document.createElement('canvas'); small.width = W; small.height = H;
const sctx = small.getContext('2d');
const img = sctx.createImageData(W, H);
const fb = new Uint8Array(W * H);

function present() {
  for (let i = 0; i < W * H; i++) {
    const c = RGB[fb[i]];
    img.data[4 * i] = c[0]; img.data[4 * i + 1] = c[1]; img.data[4 * i + 2] = c[2]; img.data[4 * i + 3] = 255;
  }
  sctx.putImageData(img, 0, 0);
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(small, 0, 0, W * SCALE_X, H * SCALE_Y);
}
const plot = (x, y, c, top = SCANNER_ROWS) => {
  x = Math.round(x); y = Math.round(y);
  if (x >= 0 && x < W && y >= top && y < H) fb[y * W + x] = c;
};
function line(x0, y0, x1, y1, c, top = SCANNER_ROWS) {
  const n = Math.ceil(Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0))) + 1;
  for (let i = 0; i <= n; i++) plot(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n, c, top);
}

// camera
let cam; // {eye, r, u, f}
function setCamera(eye, target, up) {
  const f = unit(sub(target, eye)), r = unit(cross(f, up)), u = cross(r, f);
  cam = { eye, r, u, f };
}
function project(p) {
  const q = sub(p, cam.eye), z = dot(q, cam.f);
  if (z <= CAM.near) return null;
  const nx = dot(q, cam.r) / (z * TAN_H), ny = dot(q, cam.u) / (z * TAN_H / NDC_ASPECT);
  return { x: (nx + 1) * W / 2, y: (1 - ny) * H / 2, z };
}
const toCam = (p) => { const q = sub(p, cam.eye); return [dot(q, cam.r), dot(q, cam.u), dot(q, cam.f)]; };

// walk the visible screen samples of a 3D segment: cb(x, y, worldPoint)
function walkEdge(p0, p1, cb) {
  let a = toCam(p0), b = toCam(p1);
  const near = CAM.near;
  if (a[2] < near && b[2] < near) return;
  if (a[2] < near) a = add(a, mul(sub(b, a), (near - a[2]) / (b[2] - a[2])));
  else if (b[2] < near) b = add(b, mul(sub(a, b), (near - b[2]) / (a[2] - b[2])));
  const na = [a[0] / (a[2] * TAN_H), a[1] / (a[2] * TAN_H / NDC_ASPECT)];
  const nb = [b[0] / (b[2] * TAN_H), b[1] / (b[2] * TAN_H / NDC_ASPECT)];
  let t0 = 0, t1 = 1;
  const dn = [nb[0] - na[0], nb[1] - na[1]];
  for (let k = 0; k < 2; k++) for (const s of [-1, 1]) {
    const pd = s * dn[k], q = 1 - s * na[k];
    if (pd === 0) { if (q < 0) return; continue; }
    const r = q / pd;
    if (pd < 0) t0 = Math.max(t0, r); else t1 = Math.min(t1, r);
    if (t0 > t1) return;
  }
  const span = Math.max(Math.abs(dn[0]) * W / 2, Math.abs(dn[1]) * H / 2) * (t1 - t0);
  const n = Math.max(2, Math.ceil(2 * span) + 1);
  for (let i = 0; i < n; i++) {
    const ts = t0 + (t1 - t0) * i / (n - 1);
    const iz = (1 - ts) / a[2] + ts / b[2], w = (ts / b[2]) / iz;
    const c = add(mul(a, 1 - w), mul(b, w));
    const world = add(cam.eye, add(mul(cam.r, c[0]), add(mul(cam.u, c[1]), mul(cam.f, c[2]))));
    const nx = na[0] * (1 - ts) + nb[0] * ts, ny = na[1] * (1 - ts) + nb[1] * ts;
    cb((nx + 1) * W / 2, (1 - ny) * H / 2, world);
  }
}

// ---------------------------------------------------------------------------
// terrain: back-face culling + floating horizon with owner check
const horizon = new Float32Array(W), owner = new Int32Array(W);
function drawTerrain() {
  const { faces, groups, V, E } = terrain;
  const eye = cam.eye;
  const front = faces.map((f) => dot(f.n, eye) - f.h > 0);
  const order = [];
  for (const [g, fs] of groups) {
    const ff = fs.filter((i) => front[i]);
    if (!ff.length) continue;
    let key;
    if (g >= 0) key = len(sub(D.pyramid_apex[g], eye));
    else { key = 0; for (const v of faces[ff[0]].verts) key = Math.max(key, len(sub(V[v], eye))); }
    order.push([key, ff]);
  }
  order.sort((p, q) => p[0] - q[0]);
  horizon.fill(H); owner.fill(-1);
  const done = new Uint8Array(E.length);
  for (const [, ff] of order) {
    const edgeFace = new Map();
    for (const fi of ff) for (const e of faces[fi].edges) if (!edgeFace.has(e)) edgeFace.set(e, fi);
    // test this convex solid's drawable edges against the skyline
    for (const [e] of edgeFace) {
      if (done[e]) continue;
      done[e] = 1;
      const [v0, v1, , , drawable] = E[e];
      if (!drawable) continue;
      walkEdge(V[v0], V[v1], (x, y, w) => {
        const xi = clamp(Math.floor(x), 0, W - 1);
        let vis = y < horizon[xi] + 0.5;
        if (!vis && owner[xi] >= 0) { const o = faces[owner[xi]]; vis = dot(o.n, w) - o.h > -1e-9; }
        if (vis) plot(x, y, G.phase === 'beams' && Math.floor(G.t * 10) % 2 ? WHITE : G.plan ? G.plan.land : RED);
      });
    }
    // raise the skyline with its outline, recording the owner face
    for (const [e, fi] of edgeFace) {
      const [v0, v1] = E[e];
      walkEdge(V[v0], V[v1], (x, y) => {
        const xi = clamp(Math.floor(x), 0, W - 1);
        if (y < horizon[xi]) { horizon[xi] = y; owner[xi] = fi; }
      });
    }
  }
}

// The ship's ground marker: a small cyan cross on the terrain directly beneath
// the ship (the same exact query as the altimeter), like a shadow; hidden
// behind nearer terrain by a line-of-sight march. On the BBC it is a tiny
// sprite, cheaper than a line. Optionally (D) a dotted blue drop line
// from the ship to the cross as well.
let showDropLine = false;
function terrainVisible(x, y, w) {
  const xi = clamp(Math.floor(x), 0, W - 1);
  if (y < horizon[xi] + 0.5) return true;
  if (owner[xi] < 0) return false;
  const o = terrain.faces[owner[xi]];
  return dot(o.n, w) - o.h > -1e-9;
}
function drawGroundMarker() {
  const s = G.ship;
  if (s.dead > 0) return;
  const foot = mul(s.u, terrainR(s.u));
  if (showDropLine) {
    walkEdge(mul(s.u, s.alt), foot, (x, y, w) => {
      if (!(Math.round(y) & 1) && terrainVisible(x, y, w)) plot(x, y, BLUE);
    });
  }
  const f = project(foot);
  // Occlusion by marching the line of sight through the exact terrain index (as
  // for sprites), to a point a hair above the surface. The skyline cannot be
  // used here: after the whole terrain pass, farther mountains have raised it
  // above the cross and own its columns.
  if (f && !blocked(cam.eye, add(foot, mul(s.u, 0.003)))) {
    for (const [dx, dy] of [[0, 0], [-1, 0], [1, 0], [0, -1], [0, 1], [0, -2], [0, 2]]) plot(f.x + dx, f.y + dy, CYAN);
  }
}

// ---------------------------------------------------------------------------
// sprites
const ROT = [-30, -15, 0, 15, 30];
function blit(s, x, y, tint = 0) {
  const x0 = Math.round(x) - s.ax, y0 = Math.round(y) - s.ay;
  for (let j = 0; j < s.h; j++) {
    const yy = y0 + j;
    if (yy < SCANNER_ROWS || yy >= H) continue;
    const row = s.px[j];
    for (let i = 0; i < s.w; i++) {
      const c = row.charCodeAt(i) - 48;
      const xx = x0 + i;
      if (c && xx >= 0 && xx < W) fb[yy * W + xx] = tint || c;
    }
  }
}
function uprightAngle(p, radial, px) {
  const tip = project(add(p, mul(radial, 0.01)));
  if (!tip) return 0;
  return Math.atan2((tip.x - px.x) * PIXEL_ASPECT, -(tip.y - px.y)) * 180 / Math.PI;
}
const nearestRot = (ang) => ROT.reduce((best, r, i) => (Math.abs(r - ang) < Math.abs(ROT[best] - ang) ? i : best), 0);
// Raiders are the same size as the ship: at the ship's depth a raider is
// exactly as wide as the ship sprite, and the width scales as 1/depth. Other
// objects are sized from their world size.
let shipDepth = 1;
function drawObjectSprite(kind, p, sizeR, extraLean = 0, tint = 0) {
  const pr = project(p);
  if (!pr || pr.x < -20 || pr.x > W + 20 || pr.y < SCANNER_ROWS - 20 || pr.y > H + 20) return false;
  const base = kind.replace('-off', '');
  const steps = D.sprite_steps[base];
  let si = 0;
  if (base === 'raider') {
    const target = D.widths.ship[0] * shipDepth / pr.z;
    const ws = D.widths.raider;
    if (target < ws[0] * 0.5) return false;
    ws.forEach((w, i) => { if (Math.abs(w - target) < Math.abs(ws[si] - target)) si = i; });
  } else {
    const hpx = 2 * sizeR / pr.z * (H / 2) / (TAN_H / NDC_ASPECT);
    if (hpx < steps[0] * 0.5) return false;
    steps.forEach((s, i) => { if (Math.abs(s - hpx) < Math.abs(steps[si] - hpx)) si = i; });
  }
  if (blocked(cam.eye, p)) return false;
  const ri = nearestRot(uprightAngle(p, unit(p), pr) + extraLean);
  blit(D.sprites[kind][si][ri], pr.x, pr.y, tint);
  return true;
}

// ---------------------------------------------------------------------------
// tiny 3x5 font
const FONT = {
  '0': '111101101101111', '1': '010110010010111', '2': '111001111100111', '3': '111001111001111',
  '4': '101101111001001', '5': '111100111001111', '6': '111100111101111', '7': '111001010010010',
  '8': '111101111101111', '9': '111101111001111', 'A': '010101111101101', 'B': '110101110101110',
  'C': '111100100100111', 'D': '110101101101110', 'E': '111100110100111', 'G': '111100101101111',
  'H': '101101111101101', 'I': '111010010010111', 'L': '100100100100111', 'M': '101111111101101',
  'N': '110101101101101', 'O': '111101101101111', 'P': '111101111100100', 'R': '110101110101101',
  'S': '111100111001111', 'T': '111010010010010', 'U': '101101101101111', 'V': '101101101101010',
  'W': '101101111111101', 'X': '101101010101101', 'Y': '101101010010010', ' ': '000000000000000',
  'F': '111100110100100', 'K': '101101110101101',
};
function text(s, x, y, c) {
  for (const ch of s) {
    const g = FONT[ch] || FONT[' '];
    for (let j = 0; j < 5; j++) for (let i = 0; i < 3; i++) if (g[j * 3 + i] === '1') plot(x + i, y + j, c, 0);
    x += 4;
  }
}

// ---------------------------------------------------------------------------
// game state
const keys = new Set();
let G;

const START_ALT = Number(new URLSearchParams(location.search).get('alt')) || 1.2;
const START_U = unit([0.3, 0.8, 0.5]);
function newGame() {
  if (G) G.planetGone = false;                       // a restart in space: the planetoid back
  const u0 = START_U;
  const humans = D.humans.map((d) => ({ d, state: 'ground', r: terrainR(d), carrier: null, v: 0 }));
  window.terrainR = terrainR;
  window.G = G = {   // (window.G, window.terrainR: for inspection from the console)
    t: 0, score: 0, lives: 3, paused: false, assist: false, over: false,
    ship: { u: u0, h: tangent([1, 0, 0], u0), hc: tangent([1, 0, 0], u0), alt: START_ALT, camAlt: START_ALT, speed: 0, bank: 0,
      climb: 0, dead: 0, invuln: 2, cargo: null, camClear: 0.15, camClimb: 0 },
    humans,
    motherships: [], raiders: [], shots: [], foes: [], mines: [], bombs: [], lasers: [], particles: [], lost: 0, saved: 0, fireCool: 0, bombCool: 0,
    level: 0, phase: 'arrive', phaseT: 0, levelT: 0, ticks: 0, nextLife: 10000,
    smartBombs: SMART.start, smartPending: false, blast: 0,
  };
  startLevel(1);
}

// A level begins: its plan, its motherships warping in (staggered launches), every 4th level
// the humans restored (and the planetoid's new colour, from the plan).
function startLevel(n) {
  G.level = n; G.plan = levelPlan(n);
  G.plan.land = LAND_COLOURS[(Math.floor((n - 1) / 4) + (G.colourShift || 0)) % LAND_COLOURS.length];
  if (G.newPlanet || (n > 1 && (n - 1) % 4 === 0)) {
    G.newPlanet = false;
    G.humans = D.humans.map((d) => ({ d, state: 'ground', r: terrainR(d), carrier: null, v: 0 }));
    G.ship.cargo = null;
  }
  const p = G.plan;
  G.motherships = D.motherships.slice(0, p.ships).map((d, i) => ({
    d: unit(d), hp: 3, axis: unit(cross(d, [0, 0, 1])), warp: 0,
    left: Math.floor(p.raiders / p.ships) + (i < p.raiders % p.ships ? 1 : 0),
    next: 3 + i * p.interval / p.ships,
  }));
  G.phase = 'arrive'; G.phaseT = 0; G.levelT = 0;
}

// Planetoid's tally: a human at a time (0.08 s apart, each adding the bonus), then 1.4 s.
// Planetoid's enemy fire (shootchance, target_ship, ai_object): a shooter that can be seen
// (on the screen, not behind the terrain, within 1 R) fires with odds a tick from Planetoid's
// a-tick odds (its AI ticks 50/6 times a second); at most two bullets; each aimed at where the
// ship is, its velocity added, arriving in 1.28 s (Planetoid's 64 frames) unless that is slower
// than the level's least speed; straight, at a constant speed; gone after 3.2 s (160 frames)
// or in the terrain. A hit scores 25 (as Planetoid's), then the ship dies. Not quite at the
// ship: at a point beside it, miss R off in one of 16 directions across its side and up, so
// a bullet comes in off the line of sight, seen (not lost behind the ship, the raider, the
// beam and the reticle), and misses a ship holding its course when miss > hit.
const SHOT = { max: 2, life: 3.2, arrive: 1.28, hit: 0.025, range: 1.0, miss: [0.01, 0.035] };
const shotOdds = (per256) => per256 / 256 * (50 / 6) * DT;
function canBeSeen(p) {
  const s = G.ship;
  if (s.dead > 0 || len(sub(p, mul(s.u, s.alt))) > SHOT.range) return false;
  const pr = project(p);
  if (!pr || pr.x < 0 || pr.x >= W || pr.y < SCANNER_ROWS || pr.y >= H) return false;
  return !blocked(cam.eye, p);
}
function maybeShoot(p, per256) {
  if (G.shots.length >= SHOT.max || Math.random() >= shotOdds(per256) || !canBeSeen(p)) return;
  const s = G.ship, shipV = mul(s.h, s.speed * s.alt);
  const miss = SHOT.miss[0] + Math.random() * (SHOT.miss[1] - SHOT.miss[0]);
  const a = Math.floor(Math.random() * 16) * Math.PI / 8;
  const off = add(mul(cross(s.h, s.u), miss * Math.cos(a)), mul(s.u, miss * Math.sin(a)));
  const target = add(mul(s.u, s.alt), off);
  const gap = sub(target, p), dist = len(gap);
  const speed = Math.max(dist / SHOT.arrive, G.plan.shotSpeed);
  G.shots.push({ p, v: add(mul(gap, speed / dist), shipV), t: SHOT.life });
}
function updateShots() {
  const s = G.ship, shipP = mul(s.u, s.alt);
  for (const b of G.shots) {
    b.p = add(b.p, mul(b.v, DT)); b.t -= DT;
    if (insideTerrain(b.p)) b.t = 0;
    else if (s.dead <= 0 && s.invuln <= 0 && len(sub(b.p, shipP)) < SHOT.hit) { b.t = 0; G.score += 25; killShip(); }
  }
  G.shots = G.shots.filter((b) => b.t > 0);
}

// Planetoid's other enemies, at Planetoid's size (its own sprites: e00.asm), each a 3D reading
// of its rule (docs/planetoid-rules.md): bombers laying mines; pods bursting into swarmers;
// swarmers rushing the ship; baiters for lingering. Logical colours as Planetoid's: 1-3 its
// rotating colours, 4 its flashing one, 8-15 black, red, green, yellow, blue, magenta, cyan, white.
const PSPRITES = { bomber: ['.ddddd', '11111d', '12221d', '12321d', '12321d', '12221d', '11111.', '11111.'],
  pod: ['..9...', '.494..', '.494..', '99999.', '99999.', '.494..', '.494..', '..9...'],
  swarmer: ['..9...', '.999..', '9b9b9.', '.999..'],
  baiter: ['..aaaaaa..', '.a888888a.', 'abb8bb8bba', '.aaaaaaaa.'] };
const ROT_PAL = [RED, YELLOW, BLUE];
function pSpriteColour(c) {
  if (c >= 1 && c <= 3) return ROT_PAL[(c - 1 + Math.floor((G.ticks || 0) * DT / 0.08)) % 3];
  if (c === 4) return flashColour();
  if (c === 8) return 8;                                         // opaque black
  return [0, RED, GREEN, YELLOW, BLUE, MAGENTA, CYAN, WHITE][c - 8];
}
// In size steps, as the raiders and humans are: Planetoid's proportions against its lander
// (8 pixels wide; ours, the raider, is drawn as wide as the ship would be at its depth), so a
// step's scale k = the raider's width there / 8: half (each 2 x 2 block's first visible
// pixel), Planetoid's own, or double (nearest neighbour), whichever is nearest (by ratio);
// hidden below a quarter. Upright on the screen: no rotations (Planetoid's never rotate, and
// rotating 6 x 8 pixel art smears it; the host's sprites are software, and memory allows them).
const PSTEPS = [0.5, 1, 2];
function pSpriteStep(g, step) {
  if (step === 1) return g;
  if (step === 2) return g.flatMap((r) => { const w = [...r].map((c) => c + c).join(''); return [w, w]; });
  const out = [];
  for (let j = 0; j < g.length; j += 2) {
    let row = '';
    for (let i = 0; i < g[j].length; i += 2) {
      const block = [g[j][i], g[j][i + 1], g[j + 1]?.[i], g[j + 1]?.[i + 1]];
      row += block.find((c) => c && c !== '.') || '.';
    }
    out.push(row);
  }
  return out;
}
const pSpriteCache = {};
function drawPSprite(kind, p) {
  const pr = project(p);
  if (!pr || pr.z <= 0) return;
  const k = D.widths.ship[0] * shipDepth / pr.z / 8;
  if (k < 0.25) return;
  const step = k < Math.SQRT1_2 ? 0.5 : k < Math.SQRT2 ? 1 : 2;
  if (blocked(cam.eye, p)) return;
  const g = (pSpriteCache[kind + step] ||= pSpriteStep(PSPRITES[kind], step));
  const x0 = Math.round(pr.x - g[0].length / 2), y0 = Math.round(pr.y - g.length / 2);
  for (let j = 0; j < g.length; j++) for (let i = 0; i < g[j].length; i++) {
    const ch = g[j][i];
    if (ch !== '.') plot(x0 + i, y0 + j, pSpriteColour(parseInt(ch, 16)));
  }
}
const FOE = {
  bomber: { speed: 0.05, points: 250 }, pod: { speed: 0.03, points: 1000 },
  swarmer: { speed: 0.22, points: 250 }, baiter: { speed: 0.3, points: 150 },
};
const BAITER = { flank: 0.95, range: 0.2, keepOff: 0.12, sweepRate: 0.5, hold: [4, 7], catchUp: 0.2, settle: 1.5 };
const ESCORT = { range: [0.15, 0.25], omega: [0.3, 0.6], dz: 0.02, keepOff: 0.1, settle: 0.8, catchUp: 0.25, shoot: 8,
  calm: 12, every: 7, max: 4 };   // s of calm before the first (to take in the ring), s between, at once
const MINE = { max: 3, life: 8, hit: 0.025 };
const along = (f, a) => {                                        // a radians along its heading
  const d = add(mul(f.d, Math.cos(a)), mul(f.h, Math.sin(a)));
  f.h = tangent(sub(mul(f.h, Math.cos(a)), mul(f.d, Math.sin(a))), unit(d)); f.d = unit(d);
};
function launchFoe(kind, m) {
  const h = tangent([Math.random() - 0.5, Math.random() - 0.5, Math.random() - 0.5], m.d);
  const alt = kind === 'pod' ? 1.35 + Math.random() * 0.15 : 1.15 + Math.random() * 0.2;
  G.foes.push({ kind, d: m.d, h, alt, base: alt, phase: Math.random() * 6, out: kind !== 'baiter', aim: 0 });
}
function updateFoes() {
  const s = G.ship, shipP = mul(s.u, s.alt);
  for (const f of G.foes) {
    f.phase += DT;
    const spd = FOE[f.kind].speed * (f.kind === 'baiter' ? 1 : G.plan.speed);
    if (f.kind === 'bomber') {
      along(f, spd * DT);
      f.alt = f.base + 0.08 * Math.sin(f.phase * 0.8);
      const p = mul(f.d, f.alt);
      if (G.mines.length < MINE.max && Math.random() < shotOdds(60) / 4 && canBeSeen(p)) G.mines.push({ p, t: MINE.life });
    } else if (f.kind === 'pod') {
      along(f, spd * DT);
    } else if (f.kind === 'swarmer') {
      // rushing the ship; past it, on until 0.25 rad away, then back (Planetoid's swing)
      const off = Math.acos(clamp(dot(f.d, s.u), -1, 1));
      if (f.coming && off < 0.03) f.coming = false;
      if (!f.coming && off > 0.25) f.coming = true;
      if (f.coming) f.h = tangent(sub(s.u, mul(f.d, dot(s.u, f.d))), f.d);
      along(f, spd * DT);
      f.alt += clamp(s.alt + 0.03 * Math.sin(f.phase * 3) - f.alt, -0.15 * DT, 0.15 * DT);
      if (f.coming) maybeShoot(mul(f.d, f.alt), 30);
    } else if (f.kind === 'baiter') {
      // harrying, not ramming: a station off one of the ship's forward flanks (BAITER.flank
      // off the heading, BAITER.range away), kept pace with however fast the ship flies;
      // every so often a sweep across in front of its nose to the other flank (the chance
      // to hit it). Never closer than BAITER.keepOff.
      f.modeT -= DT;
      if (f.modeT <= 0 && f.sweep === 0 && f.near) { f.sweep = -Math.sign(f.phi); f.modeT = BAITER.hold[0] + Math.random() * (BAITER.hold[1] - BAITER.hold[0]); }
      if (f.sweep !== 0) {
        f.phi += f.sweep * BAITER.sweepRate * DT;
        if (Math.abs(f.phi) >= BAITER.flank && Math.sign(f.phi) === f.sweep) { f.phi = f.sweep * BAITER.flank; f.sweep = 0; }
      }
      const side = cross(s.h, s.u), wob = 0.02 * Math.sin(f.phase * 1.3);
      const dir = add(mul(s.h, Math.cos(f.phi)), mul(side, Math.sin(f.phi)));
      const r = BAITER.range + wob, target = unit(add(mul(s.u, Math.cos(r)), mul(dir, Math.sin(r))));
      const gap = Math.acos(clamp(dot(f.d, target), -1, 1));
      f.near = gap < 0.05;
      const fast = Math.abs(s.speed) + BAITER.catchUp;              // always able to keep up
      f.d = towards(f.d, target, Math.min(fast * DT, gap * (1 - Math.exp(-DT / BAITER.settle)) + Math.abs(s.speed) * DT));
      const off = Math.acos(clamp(dot(f.d, s.u), -1, 1));
      if (off < BAITER.keepOff) f.d = towards(f.d, s.u, -(BAITER.keepOff - off));   // backing off
      // at the height of the ship's beam at its distance (the beam dips: a baiter level with
      // the ship would sit above it), give or take a little
      const lc = laserChord(s), reach = len(sub(mul(f.d, f.alt), mul(s.u, s.alt)));
      const beamAlt = len(add(lc.start, mul(lc.dir, reach)));
      f.alt += clamp(beamAlt + 0.012 * Math.sin(f.phase * 2) - f.alt, -0.2 * DT, 0.2 * DT);
      if (f.near || f.sweep !== 0) maybeShoot(mul(f.d, f.alt), f.sweep !== 0 ? 40 : 15);
    }
    f.alt = Math.max(f.alt, terrainR(f.d) + 0.03);
    if (s.dead <= 0 && s.invuln <= 0 && len(sub(mul(f.d, f.alt), shipP)) < 0.035) { killFoe(f); killShip(); }
  }
  G.foes = G.foes.filter((f) => !f.dead);
  for (const m of G.mines) {
    m.t -= DT;
    if (s.dead <= 0 && s.invuln <= 0 && len(sub(m.p, shipP)) < MINE.hit) { m.t = 0; G.score += 25; killShip(); }
  }
  G.mines = G.mines.filter((m) => m.t > 0);
  // baiters, for lingering: from 3 minutes into the level, one every 10 s, three at most
  if (G.phase === 'attack' && G.levelT > 180) {
    G.baitT = (G.baitT ?? 0) - DT;
    if (G.baitT <= 0 && G.foes.filter((f) => f.kind === 'baiter').length < 3) {
      // from the nearest mothership (or, none left, far behind): seen coming on the scanner
      const ms = G.motherships.filter((m) => m.hp > 0).sort((a, b) => dot(b.d, s.u) - dot(a.d, s.u));
      const from = ms.length ? ms[0].d : unit(sub(mul(s.u, Math.cos(0.8)), mul(s.h, Math.sin(0.8))));
      launchFoe('baiter', { d: from });
      const b = G.foes[G.foes.length - 1];
      b.alt = ms.length ? MOTHERSHIP_ALT - 0.1 : s.alt;
      b.phi = (Math.random() < 0.5 ? -1 : 1) * BAITER.flank; b.sweep = 0; b.near = false;
      b.modeT = BAITER.hold[0] + Math.random() * (BAITER.hold[1] - BAITER.hold[0]);
      G.baitT = 10;
    }
  }
}
function killFoe(f) {
  if (f.dead) return;
  f.dead = true;
  const p = mul(f.d, f.alt);
  explode(p, f.kind === 'pod' ? [RED, MAGENTA, WHITE] : [GREEN, YELLOW, WHITE], 16);
  G.score += FOE[f.kind].points;
  if (f.kind === 'pod') {                                        // Planetoid's: 5-12 swarmers, however it dies
    const n = 5 + Math.floor(Math.random() * 8);
    for (let k = 0; k < n; k++) {
      const h = tangent([Math.random() - 0.5, Math.random() - 0.5, Math.random() - 0.5], f.d);
      G.foes.push({ kind: 'swarmer', d: f.d, h, alt: f.alt, base: f.alt, phase: Math.random() * 6, out: true, coming: false });
    }
  }
}

// The planet lost (docs/progression.md): the motherships' great beams, four parallel lines
// from about each one's lower apex to the surface beneath it, in the landscape's
// complementary colour, the landscape flashing (BEAMS s); the planetoid breaking up into
// debris that settles into a ring (below); then the battle in space: the flight band a shell
// about the motherships' height, SPACE.shell of their diameters above and below it (the ship
// dragged up into it as the planetoid breaks, at SPACE.pull R/s), its edges the motherships'
// tractor field; the ring beyond it, a backdrop; the motherships targets, hit only at their lower
// apex (their beams' emitter), SPACE.hp hits each; their raiders, all launched, as escorts
// hunting the ship. Every mothership destroyed: a new planetoid (the next colour, its humans)
// for the next level, after the tally.
const MOTHERSHIP_HALF = 0.12;
const VANTAGE = { r: 2.8, behind: 0.15, look: 1.4 };   // the destruction's viewpoint (render)                        // R: a mothership's centre to its apexes
const SPACE = { closeIn: 1.2, beams: 5, shatter: 3, shell: 1.5, pull: 0.2, hp: 12, flash: 0.16, frantic: 3, won: 3, apexHit: 0.05, points: 2000 };
SPACE.floor = MOTHERSHIP_ALT - SPACE.shell * 2 * MOTHERSHIP_HALF;
SPACE.top = MOTHERSHIP_ALT + SPACE.shell * 2 * MOTHERSHIP_HALF;
const COMPLEMENT = { [RED]: CYAN, [GREEN]: MAGENTA, [YELLOW]: BLUE, [CYAN]: RED, [MAGENTA]: GREEN, [BLUE]: YELLOW, [WHITE]: MAGENTA };
const apexOf = (m) => mul(m.d, MOTHERSHIP_ALT - MOTHERSHIP_HALF);
// The planetoid's debris ring: a quarter of its drawable edges, each with a precomputed
// slot (seeded: the same every time, a table for the ARM) in a torus in the planetoid's
// equatorial plane (z = 0), its centre line at RING.R (beyond the shell the ship flies in:
// a backdrop), RING.r thick. Each segment eases from its place on the planetoid out to its slot
// (over RING.settle s, varied per segment), turning SPIN radians about its own axis on the
// way; settled, it tumbles slowly and the whole ring turns about z. All a function of the
// time since the break-up: nothing to integrate.
const RING = { R: 3.0, r: 0.3, settle: [4, 7], turn: 0.01, tumble: 0.3 };
let ringTable = null;
function ringDebris() {
  if (ringTable) return ringTable;
  let seed = 0x9E3779B9;
  const rnd = () => {                                          // mulberry32
    seed = (seed + 0x6D2B79F5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  ringTable = [];
  terrain.E.forEach(([v0, v1, , , drawable], k) => {
    if (!drawable || k % 4) return;
    const a = terrain.V[v0], b = terrain.V[v1];
    const theta = rnd() * 2 * Math.PI, rho = RING.r * Math.sqrt(rnd()), psi = rnd() * 2 * Math.PI;
    const radial = RING.R + rho * Math.cos(psi);
    ringTable.push({
      mid0: mul(add(a, b), 0.5), half0: mul(sub(b, a), 0.5),
      slot: [radial * Math.cos(theta), radial * Math.sin(theta), rho * Math.sin(psi)],
      axis: unit([rnd() - 0.5, rnd() - 0.5, rnd() - 0.5]),
      spin: (rnd() - 0.5) * 4 * Math.PI, settle: RING.settle[0] + rnd() * (RING.settle[1] - RING.settle[0]),
    });
  });
  return ringTable;
}
const turnAbout = (v, k, a) => {                              // Rodrigues: v about the unit axis k
  const c = Math.cos(a), sn = Math.sin(a);
  return add(add(mul(v, c), mul(cross(k, v), sn)), mul(k, dot(k, v) * (1 - c)));
};
function debrisSegment(b, t) {                                // its ends at t s after the break-up
  const x = clamp(t / b.settle, 0, 1), e = x * x * (3 - 2 * x);
  const slot = turnAbout(b.slot, [0, 0, 1], RING.turn * t);
  const d0 = unit(b.mid0), d1 = unit(slot), ang = Math.acos(clamp(dot(d0, d1), -1, 1));
  const dir = ang < 1e-9 ? d0 : towards(d0, d1, ang * e);
  const mid = mul(dir, len(b.mid0) + (len(slot) - len(b.mid0)) * e);
  const half = turnAbout(b.half0, b.axis, b.spin * e + RING.tumble * Math.max(0, t - b.settle));
  return [add(mid, half), sub(mid, half)];
}

function planetLost() {
  // the motherships close in: warping to stations ahead of the ship, where it can see them
  G.phase = 'beams'; G.phaseT = 0;
  const s = G.ship, side = cross(s.h, s.u), n = G.motherships.length;
  G.motherships.forEach((m, i) => {
    m.hp = Math.max(m.hp, 1);
    const a = 0.7, b = (i - (n - 1) / 2) * 0.35;
    m.d = unit(add(add(mul(s.u, Math.cos(a)), mul(s.h, Math.sin(a))), mul(side, b)));
    m.axis = unit(cross(m.d, [0, 0, 1])); m.warp = 0;
  });
}
function updatePlanetLost() {
  if (G.phase === 'beams') for (const m of G.motherships) m.warp = Math.min(1, G.phaseT / SPACE.closeIn);
  if (G.phase === 'beams' && G.phaseT >= SPACE.beams) {
    G.phase = 'shatter'; G.phaseT = 0;
    G.debris = { t: 0, segs: ringDebris() };                   // the planetoid's edges, out to the ring
    G.planetGone = true;
  } else if (G.phase === 'shatter' && G.phaseT >= SPACE.shatter) {
    G.phase = 'space'; G.phaseT = 0;
    G.motherships.forEach((m, i) => { m.hp = SPACE.hp; m.next = ESCORT.calm + i * ESCORT.every / G.motherships.length; });
  } else if (G.phase === 'space') {
    for (const m of G.motherships) m.flash = Math.max(0, (m.flash || 0) - DT);
    for (const m of G.motherships) {
      if (m.hp <= 0 || m.left <= 0) continue;
      m.next -= DT;
      if (m.next <= 0 && G.raiders.length < ESCORT.max) { spawnRaider(m); m.left -= 1; m.next = ESCORT.every; }
    }
    if (G.motherships.every((m) => m.hp <= 0)) {          // won: the escorts blown up, the wreck watched
      for (const r of G.raiders) explode(mul(r.d, r.alt), [GREEN, YELLOW, WHITE], 16);
      G.raiders = []; G.shots = [];
      G.phase = 'won'; G.phaseT = 0;
    }
  } else if (G.phase === 'won' && G.phaseT >= SPACE.won) {   // a new planetoid next level
    G.planetGone = false; G.colourShift = (G.colourShift || 0) + 1; G.newPlanet = true;
    startTally();                                       // (no humans to count: the new planetoid's come after)
    hyperspace();                                       // to the start, unseen behind the tally
  }
}
function drawBeams() {
  const c = COMPLEMENT[G.plan.land] || CYAN;
  for (const m of G.motherships) {
    if (m.hp <= 0) continue;
    const a = apexOf(m), b = mul(m.d, terrainR(m.d));
    const e1 = tangent(cross(m.d, [0, 0, 1]), m.d), e2 = cross(m.d, e1), spin = G.t * 2;
    for (let k = 0; k < 4; k++) {                  // four parallel lines about the apex, turning
      const ang = spin + k * Math.PI / 2, off = add(mul(e1, 0.012 * Math.cos(ang)), mul(e2, 0.012 * Math.sin(ang)));
      const pa = project(add(a, off)), pb = project(add(b, off));
      if (pa && pb) line(pa.x, pa.y, pb.x, pb.y, c);
    }
  }
}
// the motherships in space: hit at the lower apex
// (the weak spot first; otherwise the hull, an octahedron: the beam's closest approach to the
// centre inside it, |a| + |b| + |c| <= MOTHERSHIP_HALF in its own axes; hull: true, no harm)
function hitMothership(start, dir, L) {
  if (G.phase !== 'space') return null;
  let best = null, bestT = Infinity, hull = false;
  for (const m of G.motherships) {
    if (m.hp <= 0) continue;
    const p = apexOf(m), t = dot(sub(p, start), dir);
    if (t >= 0 && t <= L && len(sub(p, add(start, mul(dir, t)))) < SPACE.apexHit && t < bestT) { best = m; bestT = t; hull = false; continue; }
    const c = mul(m.d, MOTHERSHIP_ALT), tc = dot(sub(c, start), dir);
    if (tc < 0 || tc > L || tc >= bestT) continue;
    const q = sub(add(start, mul(dir, tc)), c), e1 = tangent(cross(m.d, [0, 0, 1]), m.d), e2 = cross(m.d, e1);
    if (Math.abs(dot(q, m.d)) + Math.abs(dot(q, e1)) + Math.abs(dot(q, e2)) <= MOTHERSHIP_HALF) { best = m; bestT = tc; hull = true; }
  }
  return best ? { m: best, t: bestT, hull } : null;
}

// The prototype's stand-ins for the game's sounds (the BBC's are Planetoid's, and its clunk)
let actx = null;
function sfx(kind) {
  try {
    actx = actx || new AudioContext();
    const t0 = actx.currentTime, g = actx.createGain(); g.connect(actx.destination);
    if (kind === 'clunk') {                      // a dull cowbell: two squares, quickly gone
      g.gain.setValueAtTime(0.12, t0); g.gain.exponentialRampToValueAtTime(0.001, t0 + 0.25);
      for (const f of [540, 800]) { const o = actx.createOscillator(); o.type = 'square'; o.frequency.value = f; o.connect(g); o.start(t0); o.stop(t0 + 0.25); }
    } else {                                     // an explosion: noise, falling away
      const n = actx.sampleRate * 0.5, b = actx.createBuffer(1, n, actx.sampleRate), d = b.getChannelData(0);
      for (let i = 0; i < n; i++) d[i] = Math.random() * 2 - 1;
      const src = actx.createBufferSource(); src.buffer = b; src.connect(g);
      g.gain.setValueAtTime(0.3, t0); g.gain.exponentialRampToValueAtTime(0.001, t0 + 0.5); src.start(t0);
    }
  } catch (e) { /* no audio */ }
}

// A destroyed mothership's wreck: its octahedron's 12 edges (as the game draws it: the middle
// square and upper ridges yellow, the lower ridges green), each flying out from the centre
// (WRECK.speed R/s) and tumbling about its own axis (WRECK.spin rad/s), gone after WRECK.life s.
const WRECK = { speed: [0.03, 0.08], spin: [1, 3], life: 3.5 };
function wreckMothership(m) {
  const c = mul(m.d, MOTHERSHIP_ALT), h = MOTHERSHIP_HALF;
  const e1 = tangent(cross(m.d, [0, 0, 1]), m.d), e2 = cross(m.d, e1);
  const v = [add(c, mul(m.d, h)), sub(c, mul(m.d, h)), add(c, mul(e1, h)), add(c, mul(e2, h)), sub(c, mul(e1, h)), sub(c, mul(e2, h))];
  const edges = [];
  for (let i = 0; i < 4; i++) edges.push([2 + i, 2 + (i + 1) % 4, YELLOW], [0, 2 + i, YELLOW], [1, 2 + i, GREEN]);
  const rnd = (r) => r[0] + Math.random() * (r[1] - r[0]);
  G.wreck = G.wreck || [];
  for (const [a, b, col] of edges) {
    const mid = mul(add(v[a], v[b]), 0.5);
    G.wreck.push({ mid, half0: mul(sub(v[b], v[a]), 0.5), v: mul(unit(sub(mid, c)), rnd(WRECK.speed)),
      axis: unit([Math.random() - 0.5, Math.random() - 0.5, Math.random() - 0.5]),
      spin: (Math.random() < 0.5 ? -1 : 1) * rnd(WRECK.spin), t: 0, c: col });
  }
}
function updateWreck() {
  if (!G.wreck) return;
  for (const w of G.wreck) { w.mid = add(w.mid, mul(w.v, DT)); w.t += DT; }
  G.wreck = G.wreck.filter((w) => w.t < WRECK.life);
}
function drawWreck() {
  for (const w of G.wreck || []) {
    const half = turnAbout(w.half0, w.axis, w.spin * w.t);
    const pa = project(add(w.mid, half)), pb = project(sub(w.mid, half));
    if (pa && pb) line(pa.x, pa.y, pb.x, pb.y, w.c);
  }
}

// Between levels, a clean slate: whatever is in flight cleared; a human falling, carried, in
// the tractor beam or aboard set down where it is (counted in the tally as safe).
function levelReset() {
  const s = G.ship;
  for (const h of G.humans) {
    if (h.state === 'ground' || h.state === 'lost') continue;
    if (h.state === 'cargo') h.d = s.u;
    h.state = 'ground'; h.r = terrainR(h.d); h.v = 0; h.carrier = null; delete h.dropFrom; delete h.offset;
  }
  s.cargo = null;
  G.raiders = []; G.foes = []; G.shots = []; G.mines = []; G.bombs = []; G.lasers = []; G.particles = [];
  G.debris = null; G.wreck = []; G.fireCool = 0; G.bombCool = 0;
}

// Back to where a game starts, above the new planetoid: a cut, not a flight.
function hyperspace() {
  const s = G.ship, u0 = START_U;
  s.u = u0; s.h = tangent([1, 0, 0], u0); s.hc = s.h; s.alt = s.camAlt = START_ALT;
  s.speed = 0; s.bank = 0; s.climb = 0; s.camClimb = 0; s.rate = 0; s.aim = 0; s.camClear = 0.15; s.invuln = 2;
  G.lift = 0;
}
function startTally() {
  G.phase = 'tally';
  levelReset();
  G.tally = { t: 0, shown: 0, men: G.humans.filter((h) => h.state !== 'lost').length, bonus: Math.min(G.level, 5) * 100 };
  const sh = G.ship;                                   // back from space: within the planetoid's band
  sh.alt = Math.min(sh.alt, FLIGHT.ceiling); sh.camAlt = Math.min(sh.camAlt, FLIGHT.ceiling); sh.climb = 0;
}
function updateTally() {
  const T = G.tally;
  T.t += DT;
  while (T.shown < T.men && T.t >= T.shown * 0.08) { T.shown++; G.score += T.bonus; }
  if (T.shown === T.men && T.t >= T.men * 0.08 + 1.4) startLevel(G.level + 1);
}
function drawTally() {
  const c = flashColour(), T = G.tally;
  // ATTACK WAVE n COMPLETED (text row 12; the number at x 80) / BONUS X n00 (row 15; at x 84)
  for (let k = 0; k < 6; k++) pchar(224 + k, 4 + k, 12, c);
  for (let k = 0; k < 5; k++) pchar(230 + k, 11 + k, 12, c);
  pnumber(G.level, 80, 96, c);
  for (let k = 0; k < 4; k++) pchar(235 + k, 7 + k, 15, c);
  pnumber(String(T.bonus / 100) + '00', 84, 120, c);
  // the humans, a row (Planetoid's: from x 50, 6 apart, at row 136; ours, more of them, two rows)
  for (let k = 0; k < T.shown; k++) {
    const x = 50 + 6 * (k % 12), y = 136 + 12 * Math.floor(k / 12);
    for (let j = 0; j < 8; j++) for (let i = 0; i < 2; i++) plot(x + i, y + j, pColour(PMAN[j][i]), 0);
  }
}

function spawnRaider(m) {
  const jitter = unit(add(m.d, [Math.random() * 0.2 - 0.1, Math.random() * 0.2 - 0.1, Math.random() * 0.2 - 0.1]));
  G.raiders.push({ d: jitter, alt: MOTHERSHIP_ALT - 0.05, state: 'seek', target: null, carrying: null, phase: Math.random() * 6 });
}

function explode(p, colours, n = 14, speed = 0.12) {
  for (let i = 0; i < n; i++) {
    const v = mul(unit([Math.random() - 0.5, Math.random() - 0.5, Math.random() - 0.5]), speed * (0.4 + Math.random()));
    G.particles.push({ p, v, t: 0.6 + Math.random() * 0.5, c: colours[i % colours.length] });
  }
}

// move direction d towards t by at most ang radians along the great circle
function towards(d, t, ang) {
  const c = clamp(dot(d, t), -1, 1), a = Math.acos(c);
  if (a < 1e-9) return d;
  const axis = unit(cross(d, t));
  return unit(rotateAbout(d, axis, Math.min(a, ang)));
}

function killShip() {
  const s = G.ship;
  explode(mul(s.u, s.alt), [WHITE, YELLOW, MAGENTA, RED], 30, 0.2);
  s.dead = 2.0; G.lives -= 1;
  if (s.cargo) { s.cargo.state = 'falling'; s.cargo.v = 0; s.cargo.r = s.alt; s.cargo.dropFrom = s.alt; s.cargo = null; }
  if (G.lives <= 0) G.over = true;
}

// ---------------------------------------------------------------------------
// update (one 1/25 s tick)
function update() {
  if (G.paused || G.over) return;
  G.ticks += 1;
  if (G.phase === 'tally') { G.smartPending = false; updateTally(); return; }
  G.t += DT;
  while (G.score >= G.nextLife) { G.lives += 1; G.smartBombs += 1; G.nextLife += 10000; }   // Planetoid's: every
  const s = G.ship;                                                    // 10,000, a smart bomb with it
  const smart = G.smartPending; G.smartPending = false;                // (one press, one bomb: none held over)
  G.blast = Math.max(0, G.blast - DT);
  G.fireCool -= DT; G.bombCool -= DT;

  if (s.dead > 0) {
    s.dead -= DT;
    if (s.dead <= 0) { s.alt = Math.max(1.25, terrainR(s.u) + 0.1); s.camAlt = s.alt; s.invuln = 2; s.speed = 0; s.climb = 0; s.rate = 0; s.aim = 0; }
  } else {
    s.invuln = Math.max(0, s.invuln - DT);
    // controls
    const bankCmd = (keys.has('KeyZ') ? 1 : 0) - (keys.has('KeyX') ? 1 : 0);
    s.bank += ease(FLIGHT.bankLag) * (bankCmd - s.bank);
    // Space thrusts forward, C in reverse (same behaviour, backwards); both together: coast
    const fwdKey = keys.has('Space'), revKey = keys.has('KeyC');
    if (fwdKey && !revKey) s.speed = Math.min(FLIGHT.maxSpeed, s.speed + FLIGHT.accel * DT);
    else if (revKey && !fwdKey) s.speed = Math.max(-FLIGHT.maxSpeed, s.speed - FLIGHT.accel * DT);
    else s.speed *= Math.exp(-FLIGHT.drag * DT);
    let climbCmd = (keys.has('KeyK') ? FLIGHT.maxClimb : 0) - (keys.has('KeyM') ? FLIGHT.maxDescent : 0);
    if (G.assist) {
      // terrain-following assist: climb to clear the predicted path
      // look along the direction of travel (backwards when reversing)
      const dirSign = s.speed < 0 ? -1 : 1;
      const reach = Math.max(0.05, Math.abs(s.speed) * FLIGHT.assistLook), n = 10;
      let pu = s.u, ph = s.h, ahead = terrainR(s.u);
      for (let i = 0; i < n; i++) {
        ph = rotateAbout(ph, pu, s.bank * FLIGHT.maxTurn * FLIGHT.assistLook / n);
        const dd = dirSign * reach / n;
        [pu, ph] = [add(mul(pu, Math.cos(dd)), mul(ph, Math.sin(dd))), add(mul(pu, -Math.sin(dd)), mul(ph, Math.cos(dd)))];
        ahead = Math.max(ahead, terrainR(unit(pu)));
      }
      const need = FLIGHT.assistGain * (ahead + FLIGHT.assistClear - s.alt);
      climbCmd = Math.max(climbCmd, clamp(need, -FLIGHT.maxDescent, FLIGHT.maxClimb));
    }
    s.climb += ease(FLIGHT.climbLag) * (climbCmd - s.climb);
    const alt0 = s.alt;
    if (G.planetGone) {                 // the shell: below it (the planetoid just gone), dragged up
      const lo = s.alt < SPACE.floor ? Math.min(SPACE.floor, s.alt + SPACE.pull * DT) : SPACE.floor;
      s.alt = clamp(s.alt + s.climb * DT, lo, SPACE.top);
    } else s.alt = clamp(s.alt + s.climb * DT, 1.0, FLIGHT.ceiling);
    // turn and advance along the great circle
    s.h = rotateAbout(s.h, s.u, s.bank * FLIGHT.maxTurn * DT);
    const d = s.speed * DT;
    const un = add(mul(s.u, Math.cos(d)), mul(s.h, Math.sin(d)));
    s.h = add(mul(s.u, -Math.sin(d)), mul(s.h, Math.cos(d)));
    s.hc = tangent(s.hc, un);
    s.u = unit(un); s.h = tangent(s.h, s.u);
    const ang = Math.atan2(dot(cross(s.hc, s.h), s.u), dot(s.hc, s.h));
    s.hc = tangent(rotateAbout(s.hc, s.u, ease(FLIGHT.cameraLag) * ang), s.u);
    // weapons
    if (keys.has('KeyL') && G.fireCool <= 0) { fireLaser(); G.fireCool = 0.2; }  // L: fire
    if (keys.has('Semicolon') && G.bombCool <= 0) { dropBomb(); G.bombCool = 0.6; }  // ;: bomb
    if (smart) smartBomb();                                                          // Shift: smart bomb
    // terrain collision
    const below = terrainR(s.u);
    s.landed = s.alt <= below && Math.abs(s.speed) < SOFT_SPEED;
    if (s.landed) { s.alt = below; s.climb = Math.max(0, s.climb); }
    else if (s.alt < below && s.invuln <= 0) killShip();
    // the altitude's actual rate, landed or not: the camera pitches with it (not the command,
    // which at the ceiling or on the ground goes on holding the nose up or down)
    s.rate = CLASSIC ? s.climb : (s.alt - alt0) / DT;
    // deliver a rescued human by flying low
    if (s.cargo && s.alt - terrainR(s.u) < 0.06) {
      const h = s.cargo; h.d = s.u; h.r = terrainR(s.u); h.state = 'ground'; s.cargo = null;
      G.score += 500; G.saved += 1; explode(mul(h.d, h.r), [YELLOW, GREEN], 8, 0.05);
    }
  }
  // the aim: eased towards the rate of climb's share of its maximum (0 landed)
  const share = s.landed ? 0 : s.climb >= 0 ? Math.min(1, s.climb / FLIGHT.maxClimb) : Math.max(-1, s.climb / FLIGHT.maxDescent);
  s.aim = (s.aim || 0) + ease(AIM_LAG) * (share - (s.aim || 0));
  s.camAlt += ease(FLIGHT.cameraAltLag) * (s.alt - s.camAlt);
  s.camClear += ease(0.4) * ((s.camAlt - (G.planetGone ? 1.0 : terrainR(s.u))) - s.camClear);
  G.lift = 0;                          // (the beams were watched by tilting up: now from the vantage)
  G.vantage = (G.vantage || 0) + ease(0.6) * ((G.phase === 'beams' || G.phase === 'shatter' ? 1 : 0) - (G.vantage || 0));
  s.camClimb += ease(0.3) * ((s.rate ?? 0) - s.camClimb);

  updateRaiders();
  updateMotherships();
  updateHumans();
  updateFoes();
  updateShots();
  updateBombs();
  for (const l of G.lasers) l.t -= DT;
  G.lasers = G.lasers.filter((l) => l.t > 0);
  for (const p of G.particles) { p.p = add(p.p, mul(p.v, DT)); p.t -= DT; }
  if (G.debris) G.debris.t += DT;
  updateWreck();
  G.particles = G.particles.filter((p) => p.t > 0);
}

// The laser (?cam=classic): a straight beam (it does not follow the curvature), aimed along
// the chord to the point at the ship's own altitude at the beam's full range,
// so it ends level with raiders flying at your height. A truly level beam
// would climb away from the falling-away planet: by mid-range it is ~0.1 R
// above anything at your altitude. Range is arc length at your altitude.
function laserChord(s) {
  const start = mul(s.u, s.alt);
  const phi = LASER_RANGE / s.alt;
  if (!CLASSIC) {
    // along the nose: tilted with the ship's aim (eased towards its rate of climb's share of
    // its maximum: steady while the flight stays agile), less the weapon's built-in downward
    // bias (calibrated for a small, curved planetoid: about the chord to a point at the ship's
    // own height LASER_RANGE ahead, low down); LASER_RANGE long
    const e = LASER_PITCH * (s.aim || 0) - LASER_BIAS;
    const dir = add(mul(s.h, Math.cos(e)), mul(s.u, Math.sin(e)));
    return { start, target: add(start, mul(dir, LASER_RANGE)), chord: LASER_RANGE, dir };
  }
  const target = mul(add(mul(s.u, Math.cos(phi)), mul(s.h, Math.sin(phi))), s.alt);
  const chord = len(sub(target, start));
  return { start, target, chord, dir: mul(sub(target, start), 1 / chord) };
}

// The ship's sprite pitch: 1 climbing, -1 diving, 0 level (a quarter of the maximum rate either way).
function shipPitch(s) {
  if (s.landed) return 0;
  return s.climb > 0.25 * FLIGHT.maxClimb ? 1 : s.climb < -0.25 * FLIGHT.maxDescent ? -1 : 0;
}

function fireLaser() {
  const s = G.ship;
  const { start, target, chord, dir } = laserChord(s);
  let end = target;
  const n = Math.ceil(chord / 0.008);
  for (let i = 1; i <= n; i++) {
    const p = add(start, mul(dir, chord * i / n));
    if (insideTerrain(p)) { end = p; break; }
  }
  // the first raider within reach of the beam
  let best = null, bestT = Infinity;
  const L = len(sub(end, start));
  for (const r of G.raiders) {
    const p = mul(r.d, r.alt), t = dot(sub(p, start), dir);
    if (t < 0 || t > L) continue;
    const miss = len(sub(p, add(start, mul(dir, t))));
    if (miss < LASER_HIT && t < bestT) { best = r; bestT = t; }
  }
  let bestFoe = null;
  for (const f of G.foes) {
    const p = mul(f.d, f.alt), t = dot(sub(p, start), dir);
    if (t < 0 || t > L) continue;
    const miss = len(sub(p, add(start, mul(dir, t))));
    if (miss < LASER_HIT && t < bestT) { bestFoe = f; best = null; bestT = t; }
  }
  const ms = hitMothership(start, dir, L);
  if (ms && ms.t < bestT) {
    best = null; bestFoe = null; end = add(start, mul(dir, ms.t));
    if (ms.hull) { explode(end, [BLUE, WHITE], 4, 0.03); sfx('clunk'); }       // the hull: no harm
    else { ms.m.hp -= 1; ms.m.flash = SPACE.flash; explode(end, [WHITE, YELLOW, MAGENTA, RED], 20, 0.12); sfx('boom'); }
    if (ms.m.hp <= 0) { explode(apexOf(ms.m), [MAGENTA, BLUE, CYAN, RED, WHITE, YELLOW], 80, 0.3); wreckMothership(ms.m); G.score += SPACE.points; }
  }
  if (best) { end = add(start, mul(dir, bestT)); killRaider(best); }
  if (bestFoe) { end = add(start, mul(dir, bestT)); killFoe(bestFoe); }
  G.lasers.push({ a: start, b: end, t: 0.12 });
}

function killRaider(r) {
  explode(mul(r.d, r.alt), [GREEN, YELLOW, WHITE], 16);
  G.score += 150;
  if (r.carrying) { const h = r.carrying; h.state = 'falling'; h.r = r.alt - 0.02; h.v = 0; h.dropFrom = h.r; h.carrier = null; }
  G.raiders = G.raiders.filter((x) => x !== r);
}

// Planetoid's smart bomb (planet2.asm smartbomb, detonate, bombscreen): TAB there, Shift here (a
// press, not held); 3 at the start, one more with each extra life. Each destroys every raider and
// foe within SMART.radius of the ship (Planetoid's: on the screen), scored as if shot, a captive
// let fall; twice, as Planetoid's two passes, so a pod's swarmers go too; and the mines there. The
// humans and the motherships are spared. The background flashes white (Planetoid's 2 frames).
const SMART = { start: 3, radius: 0.75, flash: 0.16 };  // radius: all a green bracket shows (0.5 R along the beam), 0.5 R above or below
function smartBomb() {
  if (G.smartBombs <= 0) return;
  G.smartBombs -= 1;
  G.blast = SMART.flash;
  const at = mul(G.ship.u, G.ship.alt), near = (p) => len(sub(p, at)) < SMART.radius;
  for (let pass = 0; pass < 2; pass++) {
    for (const r of [...G.raiders]) if (near(mul(r.d, r.alt))) killRaider(r);
    for (const f of [...G.foes]) if (!f.dead && near(mul(f.d, f.alt))) killFoe(f);
  }
  for (const m of G.mines) if (near(m.p)) m.t = 0;
  sfx('boom');
}

function dropBomb() {
  const s = G.ship;
  const p = mul(s.u, s.alt);
  const v = add(mul(s.h, s.speed * s.alt), mul(s.u, s.climb + BOMB_LOFT));
  G.bombs.push({ p, v, t: 0 });
}

function updateBombs() {
  for (const b of G.bombs) {
    b.v = add(b.v, mul(unit(b.p), -GRAVITY * DT));
    b.p = add(b.p, mul(b.v, DT));
    b.t += DT;
    let hit = false;
    for (const m of G.motherships) {
      if (m.hp > 0 && len(sub(b.p, mul(m.d, MOTHERSHIP_ALT))) < 0.09) {
        m.hp -= 1; hit = true;
        explode(b.p, [MAGENTA, CYAN, WHITE], 12);
        if (m.hp <= 0) { explode(mul(m.d, MOTHERSHIP_ALT), [MAGENTA, BLUE, CYAN, RED, WHITE], 60, 0.25); wreckMothership(m); G.score += 1000; }
      }
    }
    for (const r of G.raiders) if (len(sub(b.p, mul(r.d, r.alt))) < 0.035) { killRaider(r); hit = true; break; }
    if (!hit && insideTerrain(b.p)) {
      hit = true;
      explode(b.p, [YELLOW, RED, WHITE], 18, 0.1);
      for (const r of [...G.raiders]) if (len(sub(b.p, mul(r.d, r.alt))) < 0.07) killRaider(r);
    }
    if (hit || b.t > 8) b.dead = true;
  }
  G.bombs = G.bombs.filter((b) => !b.dead);
}

function updateMotherships() {
  G.phaseT += DT; G.levelT += DT;
  for (const m of G.motherships) if (m.hp > 0) m.d = unit(rotateAbout(m.d, m.axis, 0.015 * DT)); // a slow, menacing drift
  if (G.phase === 'arrive') {
    for (const m of G.motherships) m.warp = Math.min(1, G.phaseT / WARP);
    if (G.phaseT >= WARP) {
      G.phase = 'attack'; G.phaseT = 0; G.baitT = 0;
      G.motherships.forEach((m, i) => {
        for (let k = i; k < G.plan.bombers; k += G.motherships.length) launchFoe('bomber', m);
        for (let k = i; k < G.plan.pods; k += G.motherships.length) launchFoe('pod', m);
      });
    }
  } else if (G.phase === 'attack') {
    for (const m of G.motherships) {
      if (m.hp <= 0) m.left = 0;
      if (m.left <= 0) continue;
      m.next -= DT;
      if (m.next <= 0 && G.raiders.length < RAIDER.maxAlive) { spawnRaider(m); m.left -= 1; m.next = G.plan.interval; }
    }
    if (G.motherships.every((m) => m.left <= 0) && G.raiders.length === 0 && !G.foes.some((f) => f.out)) {
      G.phase = 'depart'; G.phaseT = 0;
    }
    if (G.humans.every((h) => h.state === 'lost')) planetLost();
  } else if (G.phase === 'beams' || G.phase === 'shatter' || G.phase === 'space' || G.phase === 'won') {
    updatePlanetLost();
  } else if (G.phase === 'depart') {
    for (const m of G.motherships) m.warp = Math.max(0, 1 - G.phaseT / WARP);
    if (G.phaseT >= WARP) startTally();
  }
}

// Raiders pursue their mission and ignore the player: seek a human, carry it
// to the nearest living mothership and dock there (leaving play), so each
// raider costs at most one human and the spawn rate sets the abduction rate.
// Patrol when no humans are left to take. (Flying into one still destroys you both.)
function nearestMothership(d) {
  let best = null;
  for (const m of G.motherships) if (m.hp > 0 && (!best || dot(m.d, d) > dot(best.d, d))) best = m;
  return best;
}

function updateRaiders() {
  const s = G.ship, shipP = mul(s.u, s.alt);
  for (const r of G.raiders) {
    r.phase += DT;
    const ground = terrainR(r.d);
    if (G.phase === 'space') {
      // escorts swarm, not ram: each circling the ship at its own distance, direction and
      // rate, at the height of its beam there (give or take), never nearer than ESCORT.keepOff
      if (r.phi === undefined) {
        r.phi = Math.random() * 2 * Math.PI;
        r.omega = (Math.random() < 0.5 ? -1 : 1) * (ESCORT.omega[0] + Math.random() * (ESCORT.omega[1] - ESCORT.omega[0]));
        r.range = ESCORT.range[0] + Math.random() * (ESCORT.range[1] - ESCORT.range[0]);
        r.dz = (Math.random() - 0.5) * 2 * ESCORT.dz;
      }
      r.phi += r.omega * DT;
      const side = cross(s.h, s.u), dir = add(mul(s.h, Math.cos(r.phi)), mul(side, Math.sin(r.phi)));
      const target = unit(add(mul(s.u, Math.cos(r.range)), mul(dir, Math.sin(r.range))));
      const gap = Math.acos(clamp(dot(r.d, target), -1, 1));
      r.d = towards(r.d, target, Math.min((Math.abs(s.speed) + ESCORT.catchUp) * DT,
        gap * (1 - Math.exp(-DT / ESCORT.settle)) + Math.abs(s.speed) * DT));
      const off = Math.acos(clamp(dot(r.d, s.u), -1, 1));
      if (off < ESCORT.keepOff) r.d = towards(r.d, s.u, -(ESCORT.keepOff - off));
      const lc = laserChord(s), reach = len(sub(mul(r.d, r.alt), mul(s.u, s.alt)));
      r.alt += clamp(len(add(lc.start, mul(lc.dir, reach))) + r.dz - r.alt, -0.2 * DT, 0.2 * DT);
      r.alt = clamp(r.alt, SPACE.floor, SPACE.top);   // confined to the shell, as the ship
    } else if (r.state === 'seek' || r.state === 'patrol') {
      if (!r.target || r.target.state !== 'ground') {
        const free = G.humans.filter((h) => h.state === 'ground' && !G.raiders.some((o) => o !== r && o.target === h));
        r.target = free.length ? free.reduce((a, b) => (dot(a.d, r.d) > dot(b.d, r.d) ? a : b)) : null;
        r.state = r.target ? 'seek' : 'patrol';
      }
      if (r.target) {
        const h = r.target;
        r.d = towards(r.d, h.d, RAIDER.seekSpeed * G.plan.speed * DT);
        const ang = Math.acos(clamp(dot(r.d, h.d), -1, 1));
        const want = ang < 0.08 ? h.r + 0.02 : Math.max(ground + 0.08, RAIDER.cruise);
        r.alt += clamp(want - r.alt, -RAIDER.climb * G.plan.speed * DT, RAIDER.climb * G.plan.speed * DT);
        if (ang < 0.012 && Math.abs(r.alt - (h.r + 0.02)) < 0.02) {
          r.state = 'abduct'; r.carrying = h; h.state = 'carried'; h.carrier = r; r.target = null;
        }
      } else {
        // patrol: a slow drift, holding a cruising height above the terrain
        if (!r.wander || Math.random() < 0.01) r.wander = unit(add(r.d, mul(unit([Math.random() - 0.5, Math.random() - 0.5, Math.random() - 0.5]), 0.5)));
        r.d = towards(r.d, r.wander, 0.04 * G.plan.speed * DT);
        r.alt += clamp(Math.max(ground + 0.08, RAIDER.cruise) - r.alt, -RAIDER.climb * DT, RAIDER.climb * DT);
      }
    } else if (r.state === 'abduct') {
      const m = nearestMothership(r.d);
      if (m) {
        // carry the captive up to the mothership
        r.d = towards(r.d, m.d, RAIDER.carrySpeed * G.plan.speed * DT);
        r.alt += clamp(MOTHERSHIP_ALT - r.alt, -RAIDER.carryClimb * G.plan.speed * DT, RAIDER.carryClimb * G.plan.speed * DT);
        if (len(sub(mul(r.d, r.alt), mul(m.d, MOTHERSHIP_ALT))) < RAIDER.dock) {
          // delivered: the captive is lost and the raider docks (it leaves play)
          const h = r.carrying; h.state = 'lost'; G.lost += 1; r.carrying = null; r.docked = true;
        }
      } else {
        r.alt += RAIDER.carryClimb * DT;
        if (r.alt >= ABDUCT_ALT) { const h = r.carrying; h.state = 'lost'; G.lost += 1; r.carrying = null; r.state = 'seek'; }
      }
    }
    r.alt = Math.max(r.alt, ground + 0.02);
    if (G.phase === 'space') maybeShoot(mul(r.d, r.alt), ESCORT.shoot);
    else if (G.plan.shoot) maybeShoot(mul(r.d, r.alt), 10);
    if (s.dead <= 0 && s.invuln <= 0 && len(sub(mul(r.d, r.alt), shipP)) < 0.035) { killRaider(r); killShip(); }
  }
  G.raiders = G.raiders.filter((r) => !r.docked);
}

// Tractor beam: a cone hanging under the ship (range below, half-angle, plus a
// small radius right under the ship). Testing it is one subtraction, two dot
// products and a compare per falling human.
const TRACTOR = { range: 0.15, halfAngle: 30 * Math.PI / 180, base: 0.02, pull: 0.2, capture: 0.03 };  // R, rad, R, R/s, R
function inTractorCone(s, p) {
  const rel = sub(p, mul(s.u, s.alt));
  const below = -dot(rel, s.u);
  if (below < -TRACTOR.capture || below > TRACTOR.range) return false;
  const lateral = len(add(rel, mul(s.u, below)));
  return lateral <= TRACTOR.base + Math.max(0, below) * Math.tan(TRACTOR.halfAngle);
}

function updateHumans() {
  const s = G.ship;
  for (const h of G.humans) {
    if (h.state === 'carried' && h.carrier) { h.d = h.carrier.d; h.r = h.carrier.alt - 0.02; }
    else if (h.state === 'tractor') {
      // Once caught by the beam the human is held in the ship's frame (it moves,
      // turns and climbs with the ship) and reeled in irrevocably; only the
      // ship's destruction releases it.
      if (s.dead > 0) { h.state = 'falling'; h.dropFrom = h.r; h.v = 0; continue; }
      const side = cross(s.h, s.u);
      const k = h.offset, d0 = Math.hypot(k[0], k[1], k[2]);
      const d1 = Math.max(0, d0 - TRACTOR.pull * DT);
      for (let i = 0; i < 3; i++) k[i] *= d0 > 0 ? d1 / d0 : 0;
      const np = add(mul(s.u, s.alt), add(mul(s.h, k[0]), add(mul(side, k[1]), mul(s.u, k[2]))));
      h.r = len(np); h.d = mul(np, 1 / h.r);
      if (d1 < TRACTOR.capture) { h.state = 'cargo'; s.cargo = h; G.score += CLASSIC ? 250 : 500; }  // Planetoid's 500
    } else if (h.state === 'falling') {
      const ground = terrainR(h.d);
      if (s.dead <= 0 && !s.cargo && inTractorCone(s, mul(h.d, h.r))) {
        // caught: record the offset in the ship's frame (forward, side, up)
        const rel = sub(mul(h.d, h.r), mul(s.u, s.alt)), side = cross(s.h, s.u);
        h.state = 'tractor'; h.v = 0; h.offset = [dot(rel, s.h), dot(rel, side), dot(rel, s.u)];
        continue;
      }
      h.v = Math.min(HUMAN.fallTerminal, h.v + HUMAN.fallAccel * DT); h.r -= h.v * DT;
      if (h.r <= ground) {
        if ((h.dropFrom ?? h.r) - ground > HUMAN.safeDrop) { h.state = 'lost'; G.lost += 1; explode(mul(h.d, ground), [YELLOW, MAGENTA], 6, 0.04); }
        else { h.state = 'ground'; h.r = ground; if (!CLASSIC) G.score += 250; }  // Planetoid's 250: landed safely
      }
    } else if (h.state === 'cargo') { h.d = s.u; h.r = s.alt - 0.025; }
  }
}

// ---------------------------------------------------------------------------
// render
function render() {
  fb.fill(G.blast > 0 ? WHITE : 0);                              // (white: a smart bomb's flash)
  if (G.phase === 'tally') { drawTally(); drawHud(); present(); return; }
  const s = G.ship;
  const ref = mul(s.u, s.camAlt);
  // Keep the foot of the drop line in view: with clearance h the camera pulls
  // back a little and pitches down just enough that the point beneath the ship
  // stays within 80% of the way down the screen (never less steep than the base view).
  const h = Math.max(0, s.camClear);
  const back = CAM.back + 0.4 * h;
  const vhalf = Math.atan(TAN_H / NDC_ASPECT);
  const footAngle = Math.atan((CAM.up + h) / back);
  // The view also pitches with the ship's (smoothed) vertical speed: up while
  // climbing, down while descending, about 1 degree per 0.017 R/s.
  const pitch0 = Math.max(Math.atan((CAM.up + CAM.drop) / (back + CAM.ahead)), footAngle - 0.80 * vhalf);
  // the low camera's share (0 classic, 1 at the ceiling), eased in and out
  const t = CLASSIC ? 0 : clamp((s.camAlt - LOW.from) / (FLIGHT.ceiling - LOW.from), 0, 1);
  const k = t * t * (3 - 2 * t);
  // the eye in the ship's frame: ex along hc, ey along u from the planet's centre; above the
  // ship's level (so a level beam runs up the screen), and nearer, to stay below the motherships
  const up = CAM.up + (LOW.top - CAM.up) * k, ex = -(back + (LOW.back - back) * k), ey = s.camAlt + up;
  // the pitch: the classic view's, blending to the one that frames the ship at row LOW.row
  // from LOW.top above and LOW.back behind (linearly: within 6 rows of keeping the ship's row
  // itself on a line, and a single multiply on the ARM)
  const pitch1 = Math.atan(Math.tan(vhalf) * (H / 2 - LOW.row) / (H / 2)) + Math.atan(LOW.top / LOW.back);
  const pitch = pitch0 + (pitch1 - pitch0) * k - CAM.pitchPerClimb * s.camClimb - (G.lift || 0);
  let eye = add(mul(s.u, ey), mul(s.hc, ex)), fwd = sub(mul(s.hc, Math.cos(pitch)), mul(s.u, Math.sin(pitch))), upv = s.u;
  const vk = (G.vantage || 0) * (G.vantage || 0) * (3 - 2 * (G.vantage || 0));
  if (vk > 0.001 && G.motherships.length) {
    // the planetoid's destruction, from a vantage: above the motherships' height, back past
    // the ship from their middle (VANTAGE.behind rad), looking at a point between them and the
    // surface beneath (VANTAGE.look R), so that all of them, their beams and the surface show
    const M = unit(G.motherships.reduce((a, m) => add(a, m.d), [0, 0, 0]));
    const away = tangent(sub(s.u, mul(M, dot(s.u, M))), M);
    const ang = Math.acos(clamp(dot(s.u, M), -1, 1)) + VANTAGE.behind;
    const ed = add(mul(M, Math.cos(ang)), mul(away, Math.sin(ang)));
    const eyeV = mul(ed, VANTAGE.r), fwdV = unit(sub(mul(M, VANTAGE.look), eyeV));
    eye = add(mul(eye, 1 - vk), mul(eyeV, vk));
    fwd = unit(add(mul(fwd, 1 - vk), mul(fwdV, vk)));
    upv = unit(add(mul(s.u, 1 - vk), mul(ed, vk)));
  }
  setCamera(eye, add(eye, fwd), upv);

  shipDepth = dot(sub(mul(s.u, s.alt), cam.eye), cam.f);
  if (!G.planetGone) { drawTerrain(); drawGroundMarker(); }
  if (G.phase === 'beams' && G.phaseT > SPACE.closeIn) drawBeams();
  if (G.debris) for (const b of G.debris.segs) {
    const [p0, p1] = debrisSegment(b, G.debris.t), pa = project(p0), pb = project(p1);
    if (pa && pb) line(pa.x, pa.y, pb.x, pb.y, G.debris.t < 0.3 ? WHITE : G.plan.land);
  }
  drawWreck();

  // sprites, far to near
  const items = [];
  for (const m of G.motherships) if (m.hp > 0 && m.warp > 0.05) {
    // white when hit at its weak spot (SPACE.flash s); frantic, white every other frame, from
    // the antepenultimate hit on (SPACE.frantic hits left)
    const white = m.flash > 0 || (G.phase === 'space' && m.hp <= SPACE.frantic && Math.round(G.t / DT) % 2);
    items.push({ kind: white ? 'mothership' : Math.floor(G.t * 2.5) % 3 === 2 ? 'mothership-off' : 'mothership',
      p: mul(m.d, MOTHERSHIP_ALT), size: SIZES.mothership * m.warp, tint: white ? WHITE : 0 });
  }
  for (const r of G.raiders) items.push({ kind: 'raider', p: mul(r.d, r.alt + 0.006 * Math.sin(r.phase * 3)), size: SIZES.raider });
  for (const h of G.humans) if (h.state !== 'lost') items.push({ kind: 'human', p: mul(h.d, h.r), size: SIZES.human, human: true });
  for (const it of items) it.z = dot(sub(it.p, cam.eye), cam.f);
  items.sort((a, b) => b.z - a.z);
  for (const it of items) {
    // humans are anchored at their feet; test visibility a little above them
    if (it.human) {
      const pr = project(it.p);
      if (!pr) continue;
      const steps = D.sprite_steps.human, hpx = 2 * it.size / pr.z * (H / 2) / (TAN_H / NDC_ASPECT);
      if (hpx < steps[0] * 0.5) continue;
      if (blocked(cam.eye, mul(unit(it.p), len(it.p) + 0.006))) continue;
      let si = 0; steps.forEach((st, i) => { if (Math.abs(st - hpx) < Math.abs(steps[si] - hpx)) si = i; });
      blit(D.sprites.human[si][nearestRot(uprightAngle(it.p, unit(it.p), pr))], pr.x, pr.y);
    } else drawObjectSprite(it.kind, it.p, it.size, 0, it.tint || 0);
  }

  // bombs, lasers, particles
  for (const b of G.bombs) { const pr = project(b.p); if (pr) { plot(pr.x, pr.y, WHITE); plot(pr.x, pr.y + 1, YELLOW); } }
  for (const b of G.shots) { const pr = project(b.p); if (pr && !blocked(cam.eye, b.p)) { plot(pr.x, pr.y, WHITE); plot(pr.x, pr.y + 1, WHITE); } }
  for (const m of G.mines) { const pr = project(m.p); if (pr && !blocked(cam.eye, m.p)) { plot(pr.x, pr.y, WHITE); plot(pr.x, pr.y + 1, WHITE); } }
  for (const f of G.foes) drawPSprite(f.kind, mul(f.d, f.alt));
  for (const l of G.lasers) {
    const a = project(l.a), b = project(l.b);
    if (a && b) line(a.x, a.y, b.x, b.y, (Math.floor(G.t * 25) & 1) ? WHITE : YELLOW);
  }
  for (const p of G.particles) { const pr = project(p.p); if (pr) plot(pr.x, pr.y, p.c); }
  for (const h of G.humans) {
    if (h.state !== 'tractor' || s.dead > 0) continue;
    let k = 0;
    walkEdge(mul(s.u, s.alt), mul(h.d, h.r), (x, y) => { if ((k++ >> 1) % 2 === 0 && (Math.floor(G.t * 12) + k) % 3) plot(x, y, CYAN); });
  }

  // the ship
  if (s.dead <= 0 && !(s.invuln > 0 && Math.floor(G.t * 8) % 2)) {
    const pr = project(mul(s.u, s.alt));
    if (pr) {
      const kind = ['ship-down', 'ship', 'ship-up'][shipPitch(s) + 1];
      // bank shown as roll (the nose stays on the heading, where the laser goes)
      const lean = uprightAngle(mul(s.u, s.alt), s.u, pr) - 30 * s.bank;
      G.noseAngles = G.noseAngles || [];
      G.noseAngles.push(shipNoseAngle(s, pr));
      blit(D.sprites[kind][0][nearestRot(lean)], pr.x, pr.y);
    }
  }

  drawHud();
  present();
}

function shipNoseAngle(s, pr) {
  const { start, dir } = laserChord(s);
  const tip = project(add(start, mul(dir, 0.05)));
  if (!tip) return 0;
  // only the sideways swing matters: the beam may run up or down the screen
  // (down when the climbing view pitches up past the beam's dip)
  return Math.atan2((tip.x - pr.x) * PIXEL_ASPECT, Math.abs(tip.y - pr.y)) * 180 / Math.PI;
}

function drawHud() {
  for (let i = 0; i < SCANNER_ROWS * W; i++) fb[i] = 0;
  for (let x = 0; x < W; x++) fb[(SCANNER_ROWS - 1) * W + x] = BLUE;
  const s = G.ship;
  // scanner: stereographic disc of the ship's hemisphere, viewed obliquely, with height sticks
  const cx = W / 2, cy = CLASSIC ? 47 : 15, ax = 56 / PIXEL_ASPECT, by = 13, perR = CLASSIC ? 32 : 16;
  for (let k = 0; k < 720; k++) { const t = 2 * Math.PI * k / 720; plot(cx + ax * Math.cos(t), cy - by * Math.sin(t), BLUE, 0); }
  const left = cross(s.u, s.h);
  const contacts = [];
  const add_ = (p, c) => {
    const r0 = len(p), d = mul(p, 1 / r0), ct = dot(d, s.u);
    if (ct < 0) return;
    const th = Math.acos(clamp(ct, -1, 1)), tl = dot(d, left), tf = dot(d, s.h), n = Math.hypot(tl, tf);
    if (n < 1e-9) return;
    const r = Math.tan(th / 2);
    contacts.push({ u: -r * tl / n, v: r * tf / n, hgt: r0 - D.R, c });
  };
  for (const m of G.motherships) if (m.hp > 0) add_(mul(m.d, MOTHERSHIP_ALT), MAGENTA);
  for (const r of G.raiders) add_(mul(r.d, r.alt), r.carrying ? ((Math.floor(G.t * 6) & 1) ? YELLOW : GREEN) : GREEN);
  for (const f of G.foes) add_(mul(f.d, f.alt), { bomber: MAGENTA, pod: RED, swarmer: RED, baiter: GREEN }[f.kind]);
  for (const h of G.humans) if (h.state === 'ground' || h.state === 'falling' || h.state === 'tractor') add_(mul(h.d, h.r), YELLOW);
  // our own ship: a white stick at the centre, its height our altitude above the datum
  if (s.dead <= 0) contacts.push({ u: 0, v: 0, hgt: s.alt - D.R, c: WHITE });
  contacts.sort((a, b) => b.v - a.v);
  for (const c of contacts) {
    const x = cx + c.u * ax, y = cy - c.v * by, top = Math.max(0, y - c.hgt * perR);
    const st = top >= y ? 1 : -1;
    for (let yy = Math.round(y); yy !== Math.round(top) + st; yy += st) plot(x, yy, c.c, 0);
    plot(x + 1, top, c.c, 0);
  }
  plot(cx - 1, cy, WHITE, 0); plot(cx + 1, cy, WHITE, 0); plot(cx, cy, WHITE, 0); // foot of our stick

  // altimeter
  // (in space, the shell: ticks every 0.1, its edges long, the motherships' height magenta)
  const inSpace = G.planetGone;
  const AB = CLASSIC ? 57 : 28, AR = inSpace ? SPACE.top + 0.02 : FLIGHT.ceiling + 0.05;   // the scale's bottom row; its top, R
  const A0 = inSpace ? SPACE.floor - 0.02 : 0.95;
  const x0 = Math.round(0.95 * W), row = (r) => Math.round(AB - (r - A0) / (AR - A0) * (AB - 4));
  for (let y = 4; y <= AB; y++) plot(x0, y, BLUE, 0);
  const longTick = (y) => { plot(x0 - 2, y, BLUE, 0); plot(x0 + 1, y, BLUE, 0); plot(x0 + 2, y, BLUE, 0); };
  if (inSpace) {
    for (let r = Math.ceil(SPACE.floor * 10) / 10; r <= SPACE.top + 0.001; r += 0.1) plot(x0 - 1, row(r), BLUE, 0);
    longTick(row(SPACE.floor)); longTick(row(SPACE.top));
  } else for (let r = 1.0; r <= FLIGHT.ceiling + 0.001; r += 0.1) { const y = row(r); plot(x0 - 1, y, BLUE, 0); if (Math.abs(r - 1) < 1e-6) longTick(y); }
  if (inSpace) { const y = row(MOTHERSHIP_ALT); plot(x0 - 2, y, MAGENTA, 0); plot(x0 - 1, y, MAGENTA, 0); }
  const tr = inSpace ? 0 : terrainR(s.u);
  if (!inSpace) for (let y = row(Math.min(tr, AR)); y <= AB; y++) plot(x0 + 1, y, RED, 0);
  const warn = !inSpace && s.alt - tr < 0.02 && s.dead <= 0;
  const yc = row(Math.min(s.alt, AR)), cc = warn && (Math.floor(G.t * 6) & 1) ? RED : WHITE;
  for (const [dy, dx] of [[0, 2], [-1, 3], [1, 3], [0, 3], [-2, 4], [2, 4]]) plot(x0 + dx, yc + dy, cc, 0);

  // the left: the game's state (score, lives, humans); the right: the ship's (the altimeter,
  // the speed bar, the smart bombs), from SHIP_X
  const SHIP_X = 124;
  text(String(G.score).padStart(6, '0'), 4, 4, YELLOW);
  for (let i = 0; i < G.lives; i++) { const x = 6 + i * 6; plot(x, 13, WHITE, 0); plot(x - 1, 14, WHITE, 0); plot(x + 1, 14, WHITE, 0); }
  const alive = G.humans.filter((h) => h.state !== 'lost').length;
  text('H' + String(alive).padStart(2, '0'), 4, 20, GREEN);
  for (let i = 0; i < Math.min(G.smartBombs, 8); i++) {           // the smart bombs: a magenta mark each
    for (let y = 21; y <= 23; y++) plot(SHIP_X + 3 * i, y, MAGENTA, 0);
  }
  // speed bar
  const sb = Math.round(20 * Math.abs(s.speed) / FLIGHT.maxSpeed);
  for (let i = 0; i < sb; i++) plot(SHIP_X + i, 28, s.speed < 0 ? MAGENTA : CYAN, 0);
  if (G.assist) text('ASSIST', CLASSIC ? 4 : 20, CLASSIC ? 54 : 20, CYAN);
  if (G.paused) text('PAUSED', 68, 150, WHITE);
  if (G.over) { text('GAME OVER', 62, 140, WHITE); text('ENTER', 70, 150, YELLOW); }
  if (alive === 0 && !G.over && G.phase !== 'space' && G.phase !== 'won') text('PLANET LOST', 58, 140, RED);
  if (G.phase === 'space' && G.phaseT < 4) text('DESTROY THE MOTHERSHIPS', 34, 140, flashColour());
  if (G.phase === 'space' && (s.alt >= SPACE.top - 0.005 || s.alt <= SPACE.floor + 0.005) && Math.floor(G.t * 4) % 2) text('TRACTOR FIELD', 54, 150, MAGENTA);
}

// ---------------------------------------------------------------------------
// input and main loop
window.addEventListener('keydown', (e) => {
  if (['Space', 'Semicolon', 'KeyZ', 'KeyX', 'KeyK', 'KeyM', 'KeyL', 'KeyC'].includes(e.code)) e.preventDefault();
  if (e.code === 'KeyP' && !e.repeat) G.paused = !G.paused;
  if (e.code === 'KeyA' && !e.repeat) G.assist = !G.assist;
  if (e.code === 'KeyD' && !e.repeat) showDropLine = !showDropLine;
  if (e.code === 'KeyS' && !e.repeat && !G.planetGone && G.phase !== 'tally') {   // testing: straight to space
    for (const h of G.humans) h.state = 'lost';
    G.ship.cargo = null; G.raiders = []; G.shots = []; G.foes = []; G.mines = [];
    planetLost();
    for (const m of G.motherships) { m.warp = 1; m.left = Math.max(m.left, 4); }
    G.phase = 'shatter'; G.phaseT = SPACE.shatter;                     // into 'space' on the next tick
    G.debris = { t: RING.settle[1], segs: ringDebris() }; G.planetGone = true;
  }
  if (e.code === 'KeyH' && !e.repeat) {               // testing: one human left, the one nearest a mothership
    const ms = G.motherships.filter((m) => m.hp > 0), left = G.humans.filter((h) => h.state !== 'lost');
    const near = (h) => Math.max(...ms.map((m) => dot(h.d, m.d)), -2);
    const keep = left.reduce((a, b) => (near(b) > near(a) ? b : a), left[0]);
    for (const h of left) if (h !== keep) {
      h.state = 'lost';
      if (G.ship.cargo === h) G.ship.cargo = null;
      for (const r of G.raiders) if (r.carrying === h) { r.carrying = null; r.state = 'seek'; }
      for (const r of G.raiders) if (r.target === h) r.target = null;
    }
  }
  if ((e.code === 'ShiftLeft' || e.code === 'ShiftRight') && !e.repeat) G.smartPending = true;   // a smart bomb
  if (e.code === 'Enter' && !e.repeat) newGame();
  keys.add(e.code);
});
window.addEventListener('keyup', (e) => keys.delete(e.code));
window.addEventListener('blur', () => keys.clear());

// ?demo: synthesised input for automated checks (thrust, weave, fire, bombs, assist on)
const DEMO = new URLSearchParams(location.search).has('demo');
function demoInput() {
  const t = G.t;
  keys.clear();
  keys.add('Space');
  if (Math.floor(t / 4) % 3 === 1) keys.add('KeyZ');
  if (Math.floor(t / 4) % 3 === 2) keys.add('KeyX');
  if (Math.floor(t * 2) % 2 === 0) keys.add('KeyL');
  if (Math.floor(t / 3) % 2 === 0 && (t % 3) < 0.1) keys.add('Semicolon');
}
window.addEventListener('error', (e) => { document.getElementById('status').textContent = `error: ${e.message}`; });

let last = 0, acc = 0;
function frame(ts) {
  if (!last) last = ts;
  acc += Math.min(0.25, (ts - last) / 1000);
  last = ts;
  let stepped = false;
  while (acc >= DT) { if (DEMO) demoInput(); update(); acc -= DT; stepped = true; }
  if (stepped) render();
  requestAnimationFrame(frame);
}

fetch('../out/proto/planetoid.json')
  .then((r) => { if (!r.ok) throw new Error(`${r.status}: run "uv run phgeom proto-data ../out/planetoid-1.brep.json" in labs/geometry`); return r.json(); })
  .then((data) => {
    prepare(data); newGame(); if (DEMO) G.assist = true;
    // ?selftest: terrain radius at 500 fixed directions, for comparison with Python
    if (new URLSearchParams(location.search).has('selftest')) {
      let seed = 12345;
      const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
      const out = [];
      for (let i = 0; i < 500; i++) {
        const z = 2 * rnd() - 1, ph = 2 * Math.PI * rnd(), q = Math.sqrt(1 - z * z);
        const d = [q * Math.cos(ph), q * Math.sin(ph), z];
        out.push([d, terrainR(d)]);
      }
      document.getElementById('status').textContent = 'SELFTEST ' + JSON.stringify(out);
      return;
    }
    // ?steps=N: simulate N ticks synchronously, then draw (deterministic checks; no animation)
    const steps = Number(new URLSearchParams(location.search).get('steps'));
    if (steps > 0) {
      let shown = 0, onScreen = 0, oldShown = 0;
      window.__u0 = G.ship.u; window.__h0 = G.ship.h;
      for (let i = 0; i < steps; i++) {
        if (DEMO) demoInput();
        if (new URLSearchParams(location.search).has('reverse')) { keys.clear(); keys.add('KeyC'); }
        if (new URLSearchParams(location.search).has('climb')) { keys.clear(); keys.add('KeyK'); }
        update();
        if (new URLSearchParams(location.search).has('nose')) render();
        if (new URLSearchParams(location.search).has('crossstats')) {
          render();
          const s = G.ship, foot = mul(s.u, terrainR(s.u)), f = project(foot);
          if (s.dead <= 0 && f && f.y >= SCANNER_ROWS && f.y < H) {
            onScreen++;
            if (!blocked(cam.eye, add(foot, mul(s.u, 0.003)))) shown++;
            if (terrainVisible(f.x, f.y - 1, add(foot, mul(s.u, 0.002)))) oldShown++;
          }
        }
      }
      window.__crossStats = { shown, onScreen, oldShown };
      if (new URLSearchParams(location.search).has('fire')) fireLaser();
      if (new URLSearchParams(location.search).has('tractortest')) {
        // a human falling 0.08 R below and 0.03 R to the side of the ship: inside the cone
        const sh = G.ship, side = cross(sh.h, sh.u), hu = G.humans[0];
        const p0 = add(mul(sh.u, sh.alt - 0.08), mul(side, 0.03));
        hu.state = 'falling'; hu.r = len(p0); hu.d = mul(p0, 1 / hu.r); hu.v = 0; hu.dropFrom = hu.r;
        const fast = new URLSearchParams(location.search).has('tractorfast');
        if (fast) sh.speed = FLIGHT.maxSpeed;
        for (let i = 0; i < (Number(new URLSearchParams(location.search).get('tticks')) || 6); i++) {
          if (fast) { keys.clear(); keys.add('Space'); keys.add('KeyX'); }
          update();
        }
      }
      if (new URLSearchParams(location.search).has('raiderbeside')) {
        const sh = G.ship, side = cross(sh.h, sh.u);
        G.raiders.push({ d: unit(add(sh.u, mul(side, 0.06 / sh.alt))), alt: sh.alt, state: 'patrol', target: null, carrying: null, phase: Math.PI });
      }
      render();
      document.getElementById('status').textContent =
        `t=${G.t.toFixed(1)}s score=${G.score} lives=${G.lives} raiders=${G.raiders.length} ` +
        `(${G.raiders.map((r) => r.state).join(',')}) humans: ` +
        ['ground', 'carried', 'falling', 'tractor', 'cargo', 'lost'].map((k) => `${k}=${G.humans.filter((h) => h.state === k).length}`).join(' ') +
        ` alt=${G.ship.alt.toFixed(3)} clear=${G.ship.camClear.toFixed(3)} terrain=${terrainR(G.ship.u).toFixed(3)}` +
        ` cross=${window.__crossStats ? window.__crossStats.shown + '/' + window.__crossStats.onScreen + ' (skyline test: ' + window.__crossStats.oldShown + ')' : ''}` +
        ` speed=${G.ship.speed.toFixed(3)} along=${dot(sub(G.ship.u, window.__u0), window.__h0).toFixed(3)}` +
        ` noseDbg=${(() => { const sh = G.ship, pr = project(mul(sh.u, sh.alt)), c = laserChord(sh), tp = project(add(c.start, mul(c.dir, 0.05))); return pr && tp ? [pr.x.toFixed(2), pr.y.toFixed(2), tp.x.toFixed(2), tp.y.toFixed(2)].join(',') : '-'; })()}` +
        ` nose=${G.noseAngles ? (() => { const a = G.noseAngles.map(Math.abs).sort((x, y) => x - y); return 'p50 ' + a[a.length >> 1].toFixed(1) + ' p95 ' + a[Math.floor(a.length * 0.95)].toFixed(1) + ' max ' + a[a.length - 1].toFixed(1); })() : '-'}` +
        ` laser=${G.lasers.length ? len(sub(G.lasers[0].b, G.lasers[0].a)).toFixed(3) : '-'}` +
        ` footY=${(project(mul(G.ship.u, terrainR(G.ship.u))) || { y: NaN }).y.toFixed(1)} shipY=${(project(mul(G.ship.u, G.ship.alt)) || { y: NaN }).y.toFixed(1)}`;
      return;
    }
    requestAnimationFrame(frame);
  })
  .catch((e) => { document.getElementById('status').textContent = String(e); console.error(e); });

// for automated tests in a headless browser
window.__ph = { wreckMothership, levelReset, hitMothership, sfx, get state() { return G; }, terrainR, killFoe: (f) => killFoe(f), fireLaser: () => fireLaser(), laserChord: () => laserChord(G.ship), apexOf: (m) => apexOf(m), step: () => { update(); render(); } };
