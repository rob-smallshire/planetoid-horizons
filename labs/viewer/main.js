// Planetoid Horizons geometry inspector.
//
// Hidden-surface-removed wireframe: the render triangles are drawn in black
// (pushed slightly back with polygon offset) so that they occlude, and only
// the *structural* edges of the polygonal B-rep are drawn as lines. Render
// triangulation edges are never part of the wireframe; they can be overlaid
// separately for comparison. Silhouettes emerge from depth testing alone.

import * as THREE from 'three';
import { TrackballControls } from 'three/addons/controls/TrackballControls.js';
import { LineSegments2 } from 'three/addons/lines/LineSegments2.js';
import { LineSegmentsGeometry } from 'three/addons/lines/LineSegmentsGeometry.js';
import { LineMaterial } from 'three/addons/lines/LineMaterial.js';

const $ = (id) => document.getElementById(id);

// ---------------------------------------------------------------------------
// Scene setup
// ---------------------------------------------------------------------------

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(window.devicePixelRatio);
renderer.setClearColor(0x000000);
$('viewport').appendChild(renderer.domElement);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(40, 1, 0.01, 100);
const controls = new TrackballControls(camera, renderer.domElement);
controls.rotateSpeed = 3.0;
controls.zoomSpeed = 1.2;
controls.panSpeed = 0.6;
controls.dynamicDampingFactor = 0.15;

const headlight = new THREE.DirectionalLight(0xffffff, 2.2);
camera.add(headlight);
headlight.position.set(0.4, 0.8, 1.0);
scene.add(camera);
scene.add(new THREE.AmbientLight(0xffffff, 0.35));

const root = new THREE.Group();
scene.add(root);

const lineMaterials = [];
function lineMaterial(opts) {
  const m = new LineMaterial({ linewidth: 1.6, vertexColors: true, ...opts });
  lineMaterials.push(m);
  return m;
}

function resize() {
  const w = window.innerWidth, h = window.innerHeight;
  renderer.setSize(w, h);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  for (const m of lineMaterials) m.resolution.set(w, h);
  controls.handleResize();
}
window.addEventListener('resize', resize);

// ---------------------------------------------------------------------------
// Colours
// ---------------------------------------------------------------------------

const EDGE_KIND = {
  ridge: { color: 0xffd400, label: 'pyramid ridge (original edge)' },
  intersection: { color: 0xff3df5, label: 'pyramid ∩ pyramid' },
  foot: { color: 0x00e5ff, label: 'pyramid foot (meets core)' },
  core: { color: 0x3d6bff, label: 'core ∩ core' },
};
const CONVEXITY = {
  convex: { color: 0xffb000, label: 'convex ridge' },
  concave: { color: 0x29d3ff, label: 'concave valley' },
};
const ARCADE = { 1: 0xff9a1f, 2: 0x5dff3d, core: 0x7a4dff };

function pyramidColor(id) {
  return new THREE.Color().setHSL((id * 0.6180339887) % 1, 0.75, 0.55);
}

// ---------------------------------------------------------------------------
// Model state
// ---------------------------------------------------------------------------

let model = null;   // parsed JSON plus derived data
let layers = {};    // three.js objects for the current model

function derive(b) {
  const V = b.vertices.map((p) => new THREE.Vector3(...p));
  const faceSrc = b.faces.map((f) => f.source);
  const pyramidOf = (fi) => (faceSrc[fi].kind === 'core' ? -1 : faceSrc[fi].pyramid);
  const gen = (pid) => (pid < 0 ? 0 : b.pyramids[pid].generation);
  const edgeKind = b.edges.map((e) => {
    const [a, c] = e.faces.map(pyramidOf);
    if (a < 0 && c < 0) return 'core';
    if (a < 0 || c < 0) return 'foot';
    return a === c ? 'ridge' : 'intersection';
  });
  const edgeLen = b.edges.map((e) => V[e.v[0]].distanceTo(V[e.v[1]]));
  const tri = b.triangles.indices, triFace = b.triangles.face;
  const faceArea = new Float64Array(b.faces.length);
  const faceCentroid = b.faces.map(() => new THREE.Vector3());
  const tmpA = new THREE.Vector3(), tmpB = new THREE.Vector3(), tmpC = new THREE.Vector3();
  for (let t = 0; t < triFace.length; t++) {
    const [a, c, d] = [V[tri[3 * t]], V[tri[3 * t + 1]], V[tri[3 * t + 2]]];
    const area = tmpA.subVectors(c, a).cross(tmpB.subVectors(d, a)).length() / 2;
    faceArea[triFace[t]] += area;
    tmpC.copy(a).add(c).add(d).multiplyScalar(area / 3);
    faceCentroid[triFace[t]].add(tmpC);
  }
  faceCentroid.forEach((c, i) => faceArea[i] > 0 && c.divideScalar(faceArea[i]));
  const pyramidFaces = b.pyramids.map(() => []);
  b.faces.forEach((f, i) => { const p = pyramidOf(i); if (p >= 0) pyramidFaces[p].push(i); });
  return { ...b, V, pyramidOf, gen, edgeKind, edgeLen, faceArea, faceCentroid, pyramidFaces, R: b.scene.reference_radius };
}

// ---------------------------------------------------------------------------
// Building layers
// ---------------------------------------------------------------------------

function clearLayers() {
  for (const obj of Object.values(layers)) {
    if (!obj) continue;
    root.remove(obj);
    obj.traverse?.((o) => { o.geometry?.dispose(); });
  }
  layers = {};
}

function faceColor(fi, mode) {
  const p = model.pyramidOf(fi);
  if (mode === 'solid') return p < 0 ? new THREE.Color(0x26304a) : pyramidColor(p);
  return new THREE.Color(0x000000);
}

function buildFaces() {
  const m = model, tri = m.triangles.indices, triFace = m.triangles.face;
  const n = triFace.length;
  const pos = new Float32Array(n * 9), nor = new Float32Array(n * 9), col = new Float32Array(n * 9);
  for (let t = 0; t < n; t++) {
    const fi = triFace[t];
    const pn = m.planes[m.faces[fi].plane].normal;
    for (let k = 0; k < 3; k++) {
      const v = m.V[tri[3 * t + k]];
      pos.set([v.x, v.y, v.z], 9 * t + 3 * k);
      nor.set(pn, 9 * t + 3 * k);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
  g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  const mat = new THREE.MeshLambertMaterial({
    vertexColors: true, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, side: THREE.FrontSide,
  });
  const mesh = new THREE.Mesh(g, mat);
  mesh.userData.triFace = triFace;
  return mesh;
}

function recolourFaces() {
  const mesh = layers.faces, m = model;
  const solid = $('show-solid').checked, hideCore = $('hide-core').checked;
  const sel = +$('pyramid').value;
  const col = mesh.geometry.attributes.color;
  const triFace = m.triangles.face;
  const cache = new Map();
  for (let t = 0; t < triFace.length; t++) {
    const fi = triFace[t];
    let c = cache.get(fi);
    if (!c) {
      const p = m.pyramidOf(fi);
      c = hideCore && p < 0 ? new THREE.Color(0x000000) : faceColor(fi, solid ? 'solid' : 'wire');
      if (sel >= 0 && p === sel) c = solid ? c.clone().lerp(new THREE.Color(0xffffff), 0.35) : pyramidColor(p).multiplyScalar(0.45);
      else if (sel >= 0 && solid) c = c.clone().multiplyScalar(0.3);
      cache.set(fi, c);
    }
    for (let k = 0; k < 3; k++) col.setXYZ(3 * t + k, c.r, c.g, c.b);
  }
  col.needsUpdate = true;
  // Hiding the core does not remove its faces: they stay in the depth buffer,
  // painted black, as opaque plains. Only the core-core edges are dropped (in
  // buildEdges), so the pyramid feet remain visible and nothing can be seen
  // through the plains.
  mesh.geometry.computeBoundingSphere();
}

function edgeColor(i, mode) {
  const m = model;
  if (mode === 'convexity') return new THREE.Color(m.edges[i].convex ? CONVEXITY.convex.color : CONVEXITY.concave.color);
  if (mode === 'arcade') {
    const g = Math.max(...m.edges[i].faces.map((f) => m.gen(m.pyramidOf(f))));
    return new THREE.Color(g === 0 ? ARCADE.core : ARCADE[g]);
  }
  return new THREE.Color(EDGE_KIND[m.edgeKind[i]].color);
}

function buildEdges() {
  const m = model;
  const hideCore = $('hide-core').checked;
  const mode = $('edge-mode').value;
  const pos = [], col = [];
  m.edges.forEach((e, i) => {
    if (hideCore && m.edgeKind[i] === 'core') return;
    const a = m.V[e.v[0]], b = m.V[e.v[1]];
    pos.push(a.x, a.y, a.z, b.x, b.y, b.z);
    const c = edgeColor(i, mode);
    col.push(c.r, c.g, c.b, c.r, c.g, c.b);
  });
  const g = new LineSegmentsGeometry();
  g.setPositions(pos);
  g.setColors(col);
  const group = new THREE.Group();
  const visible = new LineSegments2(g, lineMaterial({}));
  const hidden = new LineSegments2(g, lineMaterial({
    transparent: true, opacity: 0.22, depthFunc: THREE.GreaterDepth, depthWrite: false, linewidth: 1.0,
  }));
  hidden.visible = $('show-xray').checked;
  hidden.name = 'xray';
  group.add(visible, hidden);
  return group;
}

function buildTriangulation() {
  // Only the edges that are *not* structural: the diagonals the renderer adds.
  const m = model, tri = m.triangles.indices;
  const structural = new Set(m.edges.map((e) => `${Math.min(...e.v)},${Math.max(...e.v)}`));
  const seen = new Set();
  const pos = [];
  for (let t = 0; t < tri.length; t += 3) {
    for (let k = 0; k < 3; k++) {
      const a = tri[t + k], b = tri[t + ((k + 1) % 3)];
      const key = `${Math.min(a, b)},${Math.max(a, b)}`;
      if (structural.has(key) || seen.has(key)) continue;
      seen.add(key);
      pos.push(...m.V[a].toArray(), ...m.V[b].toArray());
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  return new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0x7a1f2b }));
}

function buildNormals() {
  const m = model, len = 0.06 * m.R, pos = [];
  m.faces.forEach((f, i) => {
    const c = m.faceCentroid[i], n = new THREE.Vector3(...m.planes[f.plane].normal);
    pos.push(...c.toArray(), ...c.clone().addScaledVector(n, len).toArray());
  });
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  return new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0x3dff8a }));
}

function buildVertices() {
  const g = new THREE.BufferGeometry().setFromPoints(model.V);
  return new THREE.Points(g, new THREE.PointsMaterial({ color: 0xffffff, size: 4, sizeAttenuation: false }));
}

function buildSphere() {
  const g = new THREE.SphereGeometry(model.R, 64, 32);
  return new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: 0x2244aa, wireframe: true, transparent: true, opacity: 0.15 }));
}

function buildShortEdges() {
  const m = model, thr = 10 ** +$('short').value * m.R;
  const pts = [];
  m.edges.forEach((e, i) => {
    if (m.edgeLen[i] < thr) pts.push(m.V[e.v[0]].clone().add(m.V[e.v[1]]).multiplyScalar(0.5));
  });
  $('short-out').textContent = `${(10 ** +$('short').value).toExponential(1)} R`;
  $('short-count').textContent = `${pts.length} edge${pts.length === 1 ? '' : 's'} below threshold (shortest ${(Math.min(...m.edgeLen) / m.R).toExponential(2)} R)`;
  const g = new THREE.BufferGeometry().setFromPoints(pts);
  const pts3 = new THREE.Points(g, new THREE.PointsMaterial({ color: 0xff2040, size: 9, sizeAttenuation: false, depthTest: false }));
  pts3.visible = $('show-short').checked;
  return pts3;
}

function buildGhost(pid) {
  // The complete source solid: pyramid edges plus its buried part.
  const p = model.pyramids[pid];
  const A = new THREE.Vector3(...p.apex), Q = new THREE.Vector3(...p.inner);
  const C = p.corners.map((c) => new THREE.Vector3(...c));
  const pos = [];
  for (let k = 0; k < 4; k++) {
    pos.push(...A.toArray(), ...C[k].toArray());
    pos.push(...C[k].toArray(), ...C[(k + 1) % 4].toArray());
    pos.push(...Q.toArray(), ...C[k].toArray());
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  const lines = new THREE.LineSegments(g, new THREE.LineDashedMaterial({
    color: pyramidColor(pid), dashSize: 0.01 * model.R, gapSize: 0.008 * model.R, depthTest: false, transparent: true, opacity: 0.8,
  }));
  lines.computeLineDistances();
  return lines;
}

function buildFaceHighlight(fi) {
  const m = model, f = m.faces[fi], pos = [];
  for (const loop of f.loops) {
    for (let i = 0; i < loop.length; i++) {
      pos.push(...m.V[loop[i]].toArray(), ...m.V[loop[(i + 1) % loop.length]].toArray());
    }
  }
  const g = new LineSegmentsGeometry();
  g.setPositions(pos);
  g.setColors(new Array(pos.length).fill(1));
  return new LineSegments2(g, lineMaterial({ linewidth: 3.2, depthTest: false }));
}

function setLayer(name, obj) {
  if (layers[name]) {
    root.remove(layers[name]);
    layers[name].traverse?.((o) => o.geometry?.dispose());
  }
  layers[name] = obj;
  if (obj) root.add(obj);
}

function rebuildEdges() { setLayer('edges', buildEdges()); resize(); }

function refreshOptional() {
  setLayer('tris', $('show-tris').checked ? buildTriangulation() : null);
  setLayer('normals', $('show-normals').checked ? buildNormals() : null);
  setLayer('verts', $('show-verts').checked ? buildVertices() : null);
  setLayer('sphere', $('show-sphere').checked ? buildSphere() : null);
  setLayer('short', buildShortEdges());
  const pid = +$('pyramid').value;
  setLayer('ghost', pid >= 0 ? buildGhost(pid) : null);
  headlight.intensity = $('show-solid').checked ? 2.2 : 0;
  scene.children.find((o) => o.isAmbientLight).intensity = $('show-solid').checked ? 0.35 : 1;
}

// ---------------------------------------------------------------------------
// Panels
// ---------------------------------------------------------------------------

function legend() {
  const mode = $('edge-mode').value;
  const entries = mode === 'kind' ? Object.values(EDGE_KIND)
    : mode === 'convexity' ? Object.values(CONVEXITY)
    : [{ color: ARCADE[1], label: 'primary' }, { color: ARCADE[2], label: 'secondary' }, { color: ARCADE.core, label: 'core' }];
  $('legend').innerHTML = entries.map((e) => `<i style="background:#${e.color.toString(16).padStart(6, '0')}"></i><span>${e.label}</span>`).join('');
}

function fmt(v) {
  if (typeof v === 'number') return Number.isInteger(v) ? v.toLocaleString() : (Math.abs(v) < 1e-2 ? v.toExponential(3) : v.toFixed(4));
  if (typeof v === 'object') return Object.entries(v).map(([k, x]) => `${k}:${x}`).join(' ');
  return String(v);
}

function panels() {
  const m = model;
  $('model-desc').textContent = m.scene.description || '';
  const ok = m.validation.ok;
  $('verdict').textContent = ok ? `VALID · ${m.validation.checks.length} exact checks passed` : 'INVALID — see checks';
  $('verdict').className = `verdict ${ok ? 'ok' : 'bad'}`;
  const keys = ['vertices', 'edges', 'faces', 'holes', 'render_triangles', 'max_face_vertices', 'concave_edges',
    'faces_by_source_kind', 'face_vertex_count_histogram', 'exposed_core_area_fraction', 'min_edge_length_over_radius',
    'min_face_area', 'min_dihedral_deg', 'max_dihedral_deg', 'min_vertex_radius', 'max_vertex_radius', 'union_triangles',
    'removed_vertices_edge_interior', 'removed_vertices_face_interior'];
  const rows = keys.filter((k) => k in m.metrics).map((k) => `<tr><td>${k.replaceAll('_', ' ')}</td><td>${fmt(m.metrics[k])}</td></tr>`);
  rows.push(`<tr><td>pyramids</td><td>${m.pyramids.length}</td></tr>`);
  rows.push(`<tr><td>generation time</td><td>${fmt(m.timings_s.total)} s</td></tr>`);
  $('stats').innerHTML = rows.join('');
  $('checks').innerHTML = m.validation.checks.map((c) =>
    `<li class="${c.passed ? '' : 'bad'}">${c.name}${c.detail ? `<span class="d">${c.detail}</span>` : ''}</li>`).join('');
  const sel = $('pyramid');
  sel.innerHTML = '<option value="-1">none</option>' + m.pyramids.map((p) =>
    `<option value="${p.id}">#${p.id} · gen ${p.generation} · ${m.pyramidFaces[p.id].length} exposed faces</option>`).join('');
}

function describeFace(fi) {
  const m = model, f = m.faces[fi], pl = m.planes[f.plane];
  const src = f.source;
  const nv = f.loops.reduce((s, l) => s + l.length, 0);
  const neighbours = new Set();
  for (const le of f.loop_edges.flat()) {
    const e = m.edges[le >= 0 ? le : ~le];
    neighbours.add(e.faces[0] === fi ? e.faces[1] : e.faces[0]);
  }
  let s = `face ${fi}\n`;
  s += src.kind === 'core' ? `source   core facet ${src.index}\n`
    : `source   pyramid #${src.pyramid} (gen ${m.pyramids[src.pyramid].generation}) lateral face ${src.index}\n`;
  s += `vertices ${nv} in ${f.loops.length} loop${f.loops.length > 1 ? 's' : ''} [${f.loops.map((l) => l.length).join(', ')}]\n`;
  s += `holes    ${f.loops.length - 1}\n`;
  s += `area     ${m.faceArea[fi].toExponential(4)}\n`;
  s += `adjacent ${neighbours.size} faces\n`;
  s += `merged   ${f.union_triangles} union triangles\n`;
  s += `normal   ${pl.normal.map((x) => x.toFixed(4)).join(' ')}\n`;
  s += `offset   ${pl.offset.toFixed(6)}`;
  return s;
}

// ---------------------------------------------------------------------------
// Picking
// ---------------------------------------------------------------------------

const raycaster = new THREE.Raycaster();
let downAt = null;
renderer.domElement.addEventListener('pointerdown', (e) => { downAt = [e.clientX, e.clientY]; });
renderer.domElement.addEventListener('pointerup', (e) => {
  if (!downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 4 || !model) return;
  const ndc = new THREE.Vector2((e.clientX / window.innerWidth) * 2 - 1, -(e.clientY / window.innerHeight) * 2 + 1);
  raycaster.setFromCamera(ndc, camera);
  const hit = raycaster.intersectObject(layers.faces, false)[0];
  if (!hit) {
    setLayer('pick', null);
    $('pick').textContent = 'click a face to inspect it';
    return;
  }
  const fi = model.triangles.face[hit.faceIndex];
  setLayer('pick', buildFaceHighlight(fi));
  resize();
  $('pick').textContent = describeFace(fi);
  const p = model.pyramidOf(fi);
  if (e.shiftKey && p >= 0) { $('pyramid').value = p; recolourFaces(); refreshOptional(); }
});

// ---------------------------------------------------------------------------
// Loading
// ---------------------------------------------------------------------------

function resetView() {
  const r = model ? model.metrics.max_vertex_radius || model.R : 1;
  const params = new URL(window.location).searchParams;
  const cam = params.get('cam')?.split(',').map(Number);
  const target = params.get('target')?.split(',').map(Number);
  if (cam?.length === 3) camera.position.set(...cam);
  else camera.position.set(0.9, 1.6, 3.2).normalize().multiplyScalar(4.2 * r);
  camera.up.set(0, 1, 0);
  controls.target.set(...(target?.length === 3 ? target : [0, 0, 0]));
  camera.near = 0.002 * r;
  camera.far = 50 * r;
  camera.updateProjectionMatrix();
}

function show(json, name) {
  clearLayers();
  model = derive(json);
  layers.faces = buildFaces();
  root.add(layers.faces);
  panels();
  recolourFaces();
  rebuildEdges();
  refreshOptional();
  legend();
  $('pick').textContent = 'click a face to inspect it (shift-click: select its pyramid)';
  document.title = `${name} · Planetoid Inspector`;
}

async function loadUrl(url, name) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: ${res.status}`);
  show(await res.json(), name);
  const u = new URL(window.location);
  u.searchParams.set('model', name);
  history.replaceState(null, '', u);
}

async function init() {
  // ?opts=solid,xray,tris,normals,verts,nocore,sphere pre-sets the toggles; ?edges=kind|convexity|arcade
  const params = new URL(window.location).searchParams;
  const OPTS = { solid: 'show-solid', xray: 'show-xray', tris: 'show-tris', normals: 'show-normals', verts: 'show-verts', nocore: 'hide-core', sphere: 'show-sphere' };
  for (const o of (params.get('opts') ?? '').split(',')) if (OPTS[o]) $(OPTS[o]).checked = true;
  if ((params.get('opts') ?? '').split(',').includes('nomarkers')) $('show-short').checked = false;
  if (params.get('edges')) $('edge-mode').value = params.get('edges');
  resize();
  resetView();
  const wanted = new URL(window.location).searchParams.get('model');
  let index = { models: [] };
  try {
    index = await (await fetch('../out/index.json')).json();
  } catch {
    $('model-desc').textContent = 'No ../out/index.json: run `uv run phgeom gallery` in labs/geometry, or drop a .brep.json here.';
  }
  const sel = $('model');
  sel.innerHTML = index.models.map((m) => `<option value="${m.name}">${m.valid ? '' : '✘ '}${m.name} (${m.faces} faces)</option>`).join('');
  sel.onchange = () => loadUrl(`../out/${sel.value}.brep.json`, sel.value).then(resetView);
  const first = index.models.find((m) => m.name === wanted) ?? index.models[0];
  if (first) {
    sel.value = first.name;
    await loadUrl(`../out/${first.file}`, first.name);
    resetView();
  }
}

// ---------------------------------------------------------------------------
// Controls
// ---------------------------------------------------------------------------

$('edge-mode').onchange = () => { rebuildEdges(); legend(); };
$('show-solid').onchange = () => { recolourFaces(); refreshOptional(); };
$('show-xray').onchange = () => { layers.edges.getObjectByName('xray').visible = $('show-xray').checked; };
$('hide-core').onchange = () => { recolourFaces(); rebuildEdges(); };
$('pyramid').onchange = () => { recolourFaces(); refreshOptional(); };
for (const id of ['show-tris', 'show-normals', 'show-verts', 'show-sphere']) $(id).onchange = refreshOptional;
$('short').oninput = () => setLayer('short', buildShortEdges());
$('show-short').onchange = () => { if (layers.short) layers.short.visible = $('show-short').checked; };

const KEYS = { s: 'show-solid', x: 'show-xray', t: 'show-tris', n: 'show-normals', v: 'show-verts', c: 'hide-core', m: 'show-short' };
window.addEventListener('keydown', (e) => {
  if (e.target.tagName === 'SELECT' || e.target.tagName === 'INPUT' && e.target.type !== 'checkbox') return;
  const id = KEYS[e.key.toLowerCase()];
  if (id) { $(id).checked = !$(id).checked; $(id).dispatchEvent(new Event('change')); }
  if (e.key.toLowerCase() === 'r') resetView();
});

window.addEventListener('dragover', (e) => e.preventDefault());
window.addEventListener('drop', async (e) => {
  e.preventDefault();
  const file = e.dataTransfer.files[0];
  if (file) { show(JSON.parse(await file.text()), file.name); resetView(); }
});

function animate() {
  requestAnimationFrame(animate);
  controls.update();
  renderer.render(scene, camera);
}

init().catch((err) => { $('model-desc').textContent = String(err); console.error(err); });
animate();
