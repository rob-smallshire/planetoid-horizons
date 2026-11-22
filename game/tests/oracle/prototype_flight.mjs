// Run the browser prototype (labs/prototype/game.js) headless, as the float
// oracle for the target's flight model and chase camera.
//
//   node prototype_flight.mjs < input.json > output.json
//
// input: {"keys": [mask, ...], "alt": start altitude (R, optional)}, a mask per 25 Hz tick (bit 0 Z, 1 X, 2 K, 3 M,
// 4 Space, 5 C); output: per tick, after update() and render(): the ship
// (u, h, alt, speed, bank, climb, camAlt, camClear, camClimb, dead), the
// terrain radius beneath it, and the camera (eye, r, u, f).

import { readFileSync, writeFileSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const labs = join(here, '..', '..', '..', 'labs');
const data = JSON.parse(readFileSync(join(labs, 'out', 'proto', 'planetoid.json'), 'utf8'));
const input = JSON.parse(readFileSync(0, 'utf8'));

// a deterministic Math.random, so raider spawns repeat
let seed = 1;
Math.random = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };

const ctx2d = { createImageData: (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }), putImageData() {}, drawImage() {} };
const canvas = () => ({ width: 0, height: 0, getContext: () => ctx2d });
globalThis.window = globalThis;
globalThis.addEventListener = () => {};
globalThis.document = { getElementById: (id) => (id === 'screen' ? canvas() : { textContent: '' }), createElement: canvas };
globalThis.location = { search: input.alt ? `?alt=${input.alt}` : '' };
globalThis.requestAnimationFrame = () => {};
globalThis.fetch = async () => ({ ok: true, json: async () => data });

const source = readFileSync(join(labs, 'prototype', 'game.js'), 'utf8') +
  '\nglobalThis.__oracle = { get G() { return G; }, get cam() { return cam; }, update, render, keys, terrainR };\n';
const file = join(mkdtempSync(join(tmpdir(), 'ph-oracle-')), 'game.mjs');
writeFileSync(file, source);
await import(pathToFileURL(file).href);
while (!globalThis.__oracle.G) await new Promise((r) => setTimeout(r, 1));

const O = globalThis.__oracle;
const NAMES = ['KeyZ', 'KeyX', 'KeyK', 'KeyM', 'Space', 'KeyC'];
const out = [];
for (const mask of input.keys) {
  O.keys.clear();
  NAMES.forEach((k, i) => { if (mask & (1 << i)) O.keys.add(k); });
  O.update();
  O.render();
  const s = O.G.ship, c = O.cam;
  out.push({ u: s.u, h: s.h, alt: s.alt, speed: s.speed, bank: s.bank, climb: s.climb, camAlt: s.camAlt,
    camClear: s.camClear, camClimb: s.camClimb, dead: s.dead, ground: O.terrainR(s.u),
    eye: c.eye, r: c.r, cu: c.u, f: c.f });
}
process.stdout.write(JSON.stringify(out));
