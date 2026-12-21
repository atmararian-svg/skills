// 3D cabinet + CRT screen overlay. window.__seek(t) poses everything for time t (seconds).
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const $ = (s) => document.querySelector(s);
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const lerp = (a, b, k) => a + (b - a) * k;
const ease = (k) => (k = clamp(k), k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2);
const easeOut = (k) => 1 - Math.pow(1 - clamp(k), 3);
function rng(seed) { let s = (seed * 2654435761) >>> 0 || 1; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }

const W = 1080, H = 1350, SW = 780, SH = 496;
const RED = 0xff1e1e;

// ---------- timeline ----------
const CFG = window.CFG || { clips: [] };
const POWER_ON = 1.4, FIRST = 2.1, TRANS = 0.32;
const starts = []; let t0 = FIRST;
for (const c of CFG.clips) { starts.push(t0); t0 += c.dur; }
const END_CLIPS = t0, OFF = 0.9, TAIL = 1.6;
const TOTAL = END_CLIPS + OFF + TAIL;
window.__duration = TOTAL;

// ---------- three ----------
const renderer = new THREE.WebGLRenderer({ canvas: $("#gl"), antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1); renderer.setSize(W, H, false);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05;
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x030202);
scene.fog = new THREE.Fog(0x070303, 12, 26);
const camera = new THREE.PerspectiveCamera(30, W / H, 0.1, 100);

const gltf = await new GLTFLoader().loadAsync("assets/cab.glb");
const cab = gltf.scene; scene.add(cab);
cab.updateMatrixWorld(true);
const tex = await new THREE.TextureLoader().loadAsync("assets/tex-new.png");
tex.flipY = false; tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
let screenMesh = null;
cab.traverse((o) => {
  if (!o.isMesh) return;
  const m = o.material;
  if (m.name === "cabinet") {
    o.material = new THREE.MeshStandardMaterial({ map: tex, roughness: 0.62, metalness: 0.08, emissive: 0x000000 });
  } else if (m.name === "screen" && o.geometry.attributes.position.count === 4) {
    screenMesh = o; o.material = new THREE.MeshBasicMaterial({ color: 0x000000 });
  } else if (m.name === "screen") {
    o.material = new THREE.MeshStandardMaterial({ color: 0x2a2a2a, roughness: 0.3, metalness: 0.8 }); // joystick
  } else {
    o.material = new THREE.MeshStandardMaterial({ color: 0xcd1919, roughness: 0.35 }); // buttons
  }
});
const box = new THREE.Box3().setFromObject(cab);
const ctr = box.getCenter(new THREE.Vector3());

// screen corners in world space, and the screen's centre + outward normal
const corners = [];
{ const p = screenMesh.geometry.attributes.position; for (let i = 0; i < 4; i++) corners.push(new THREE.Vector3().fromBufferAttribute(p, i).applyMatrix4(screenMesh.matrixWorld)); }
const SC = corners.reduce((a, v) => a.add(v), new THREE.Vector3()).multiplyScalar(0.25);
const e1 = corners[1].clone().sub(corners[0]), e2 = corners[2].clone().sub(corners[0]);
const SN = e1.clone().cross(e2).normalize(); if (SN.x < 0) SN.negate();
const screenW = Math.max(...corners.map((c) => c.z)) - Math.min(...corners.map((c) => c.z));

// room
const floor = new THREE.Mesh(new THREE.PlaneGeometry(60, 60), new THREE.MeshStandardMaterial({ color: 0x0a0808, roughness: 0.5, metalness: 0.15 }));
floor.rotation.x = -Math.PI / 2; floor.position.y = box.min.y; scene.add(floor);
const wall = new THREE.Mesh(new THREE.PlaneGeometry(60, 30), new THREE.MeshStandardMaterial({ color: 0x0c0707, roughness: 0.95 }));
wall.rotation.y = Math.PI / 2; wall.position.set(box.min.x - 2.2, 10, 0); scene.add(wall);
// soft contact shadow
{ const c = document.createElement("canvas"); c.width = c.height = 128; const x = c.getContext("2d");
  const g = x.createRadialGradient(64, 64, 0, 64, 64, 64); g.addColorStop(0, "rgba(0,0,0,.9)"); g.addColorStop(1, "rgba(0,0,0,0)"); x.fillStyle = g; x.fillRect(0, 0, 128, 128);
  const sh = new THREE.Mesh(new THREE.PlaneGeometry(4.2, 4.2), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(c), transparent: true, depthWrite: false }));
  sh.rotation.x = -Math.PI / 2; sh.position.set(ctr.x, box.min.y + 0.005, ctr.z); scene.add(sh); }

// lights
const amb = new THREE.AmbientLight(0x2a1616, 0.35); scene.add(amb);
const key = new THREE.DirectionalLight(0xfff4ee, 0.55); key.position.set(ctr.x + 6, 7, 3.5); key.target.position.copy(ctr); scene.add(key, key.target);
const rimL = new THREE.PointLight(RED, 60, 14, 2); rimL.position.set(box.min.x - 0.6, 3.4, -2.4); scene.add(rimL);
const rimR = new THREE.PointLight(RED, 60, 14, 2); rimR.position.set(box.min.x - 0.6, 3.4, 2.4); scene.add(rimR);
const sideL = new THREE.PointLight(RED, 18, 9, 2); sideL.position.set(ctr.x + 1.5, 1.6, -3.2); scene.add(sideL);
const sideR = new THREE.PointLight(RED, 18, 9, 2); sideR.position.set(ctr.x + 1.5, 1.6, 3.2); scene.add(sideR);
const wallGlow = new THREE.PointLight(RED, 90, 16, 2); wallGlow.position.set(box.min.x - 1.2, 1.0, 0); scene.add(wallGlow);
const marq = new THREE.PointLight(0xfff3ea, 6, 2.2, 2); marq.position.set(box.max.x + 0.7, box.max.y - 0.15, 0); scene.add(marq);
const scrLight = new THREE.PointLight(0xe8f0ff, 0, 6, 2); scrLight.position.copy(SC).addScaledVector(SN, 0.6); scene.add(scrLight);

// camera poses: wide on the whole cabinet, fill = screen fills the frame
const tanH = Math.tan(THREE.MathUtils.degToRad(15)) * (W / H);
const fillDist = (screenW / 1.04) / (2 * tanH);
const wideTarget = new THREE.Vector3(ctr.x, box.min.y + (box.max.y - box.min.y) * 0.5, ctr.z);
const wideDist = ((box.max.y - box.min.y) * 1.22) / (2 * Math.tan(THREE.MathUtils.degToRad(15)));
function pose(u, t) {
  const wPos = wideTarget.clone().add(new THREE.Vector3(1, 0.04, 0).normalize().multiplyScalar(wideDist));
  const fPos = SC.clone().addScaledVector(SN, fillDist);
  const pos = new THREE.Vector3().lerpVectors(wPos, fPos, u), tgt = new THREE.Vector3().lerpVectors(wideTarget, SC, clamp(u, 0, 1));
  // gentle handheld drift, less when close
  const amp = 0.05 * (1 - clamp(u) * 0.8);
  pos.y += Math.sin(t * 0.7) * amp; pos.z += Math.sin(t * 0.43 + 1) * amp * 1.6;
  camera.position.copy(pos); camera.lookAt(tgt);
}
function camU(t) {
  const zooms = CFG.zooms || [[CFG.zoomIn ?? 3, CFG.zoomOut ?? 5]];
  const K = [[0, -0.25], [FIRST, 0.05], [starts[1] ?? FIRST + 1, 0.3]];
  for (const [zi, zo] of zooms) {
    const a = starts[zi] ?? END_CLIPS, b = starts[zo] ?? END_CLIPS;
    K.push([a - 0.15, 0.38], [a + 0.45, 1], [b - 0.15, 1.015], [b + 0.5, 0.42]);
  }
  K.push([END_CLIPS, 0.5], [TOTAL, 0.08]);
  K.sort((p, q) => p[0] - q[0]);
  let i = 0; while (i < K.length - 2 && t > K[i + 1][0]) i++;
  return lerp(K[i][1], K[i + 1][1], ease((t - K[i][0]) / Math.max(1e-3, K[i + 1][0] - K[i][0])));
}

// homography: (0,0)-(SW,SH) rectangle onto 4 projected points -> CSS matrix3d
function solve(A, b) {
  const n = b.length;
  for (let i = 0; i < n; i++) {
    let m = i; for (let r = i + 1; r < n; r++) if (Math.abs(A[r][i]) > Math.abs(A[m][i])) m = r;
    [A[i], A[m]] = [A[m], A[i]]; [b[i], b[m]] = [b[m], b[i]];
    for (let r = i + 1; r < n; r++) { const f = A[r][i] / A[i][i]; for (let c = i; c < n; c++) A[r][c] -= f * A[i][c]; b[r] -= f * b[i]; }
  }
  const x = new Array(n).fill(0);
  for (let i = n - 1; i >= 0; i--) { let s = b[i]; for (let c = i + 1; c < n; c++) s -= A[i][c] * x[c]; x[i] = s / A[i][i]; }
  return x;
}
function matrix3d(dst) {
  const src = [[0, 0], [SW, 0], [SW, SH], [0, SH]], A = [], b = [];
  for (let i = 0; i < 4; i++) {
    const [x, y] = src[i], [u, v] = dst[i];
    A.push([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.push(u);
    A.push([0, 0, 0, x, y, 1, -v * x, -v * y]); b.push(v);
  }
  const h = solve(A, b);
  return `matrix3d(${h[0]},${h[3]},0,${h[6]},${h[1]},${h[4]},0,${h[7]},0,0,1,0,${h[2]},${h[5]},0,1)`;
}
function placeScreen() {
  const p = corners.map((c) => { const v = c.clone().project(camera); return [(v.x + 1) / 2 * W, (1 - v.y) / 2 * H]; });
  // order: top-left, top-right, bottom-right, bottom-left (as seen)
  const cy = p.reduce((s, q) => s + q[1], 0) / 4;
  const top = p.filter((q) => q[1] < cy).sort((a, b) => a[0] - b[0]), bot = p.filter((q) => q[1] >= cy).sort((a, b) => a[0] - b[0]);
  $("#screenWrap").style.transform = matrix3d([top[0], top[1], bot[1], bot[0]]);
}

// ---------- screen layers ----------
const screen = $("#screen");
const vids = CFG.clips.map((c) => {
  const v = document.createElement("video");
  v.src = c.src; v.muted = true; v.preload = "auto"; v.playsInline = true;
  screen.appendChild(v); return v;
});
const noise = $("#noise"), nctx = noise.getContext("2d");
const grain = $("#grain"), gctx = grain.getContext("2d");
function paintNoise(ctx, w, h, seed, tint) {
  const r = rng(seed), img = ctx.createImageData(w, h), d = img.data;
  for (let i = 0; i < d.length; i += 4) {
    const v = r() * 255;
    d[i] = tint ? Math.min(255, v * 1.15) : v; d[i + 1] = v * (tint ? .8 : 1); d[i + 2] = v * (tint ? .8 : 1); d[i + 3] = 255;
  }
  ctx.putImageData(img, 0, 0);
}
const offR = $("#offR"), offB = $("#offB");

async function seek(t) {
  const fr = Math.round(t * 30);
  // red lights flicker on, hum, and die at the end
  let neon = 0;
  if (t > 0.25) neon = [0.9, 0.1, 0.85, 0.15, 1][Math.min(4, Math.floor((t - 0.25) / 0.1))];
  if (t > 0.75) neon = 1;
  const offT = END_CLIPS + OFF;
  if (t > offT) neon = 1 - easeOut((t - offT) / (TAIL * 0.8));
  const hum = 0.95 + 0.05 * Math.sin(t * 37) * Math.sin(t * 5.3);
  const n = neon * hum;
  rimL.intensity = rimR.intensity = 38 * n; sideL.intensity = sideR.intensity = 7 * n; wallGlow.intensity = 11 * n;
  marq.intensity = 2.2 * n; key.intensity = 0.08 + 0.32 * n; amb.intensity = 0.08 + 0.22 * n;

  // screen power
  const black = $("#black"), power = $("#power");
  const screenOn = t >= POWER_ON && t < END_CLIPS + OFF;
  black.style.opacity = screenOn ? 0 : 1;
  power.style.opacity = 0; screen.style.transform = "";
  if (t >= POWER_ON && t < FIRST) {
    const k = (t - POWER_ON) / (FIRST - POWER_ON);
    const sy = k < .35 ? lerp(0.004, 0.02, k / .35) : lerp(0.02, 1, easeOut((k - .35) / .65));
    power.style.opacity = 1 - clamp((k - .5) / .5); power.style.borderRadius = "0";
    power.style.transform = `translate(-50%,-50%) scale(${k < .35 ? lerp(.2, 1, k / .35) : 1}, ${sy})`;
    screen.style.transform = `scaleY(${sy})`;
  }
  if (t >= END_CLIPS && t < END_CLIPS + OFF) {
    const k = (t - END_CLIPS) / OFF;
    const sy = k < .45 ? lerp(1, 0.006, easeOut(k / .45)) : 0.006;
    const sx = k < .45 ? 1 : lerp(1, 0.01, easeOut((k - .45) / .4));
    screen.style.transform = `scale(${sx}, ${sy})`;
    power.style.borderRadius = k > .45 ? "50%" : "0";
    power.style.opacity = k < .2 ? 0 : (k < .85 ? 1 : 1 - (k - .85) / .15);
    power.style.transform = `translate(-50%,-50%) scale(${sx}, ${Math.max(sy, k > .45 ? sx * 1.6 : 0)})`;
  }

  // active clip
  let ci = -1;
  for (let i = 0; i < starts.length; i++) if (t >= starts[i]) ci = i;
  if (t < FIRST) ci = 0;
  if (t >= END_CLIPS) ci = vids.length - 1;
  const waits = [];
  vids.forEach((v, i) => {
    const on = i === ci; v.style.opacity = on ? 1 : 0;
    if (!on) return;
    const c = CFG.clips[i], local = Math.max(0, t - (starts[i] ?? FIRST));
    const want = Math.min((v.duration || 999) - 0.05, c.in + local * (c.rate || 1));
    if (Math.abs(v.currentTime - want) > 0.001) {
      waits.push(new Promise((ok) => { v.addEventListener("seeked", ok, { once: true }); setTimeout(ok, 3000); }));
      v.currentTime = want;
    }
  });

  // cut transitions: static burst, chroma split, vertical jump
  let burst = 0;
  for (let i = 1; i < starts.length; i++) {
    if (CFG.clips[i].soft) continue;
    const d = t - starts[i];
    if (d > -TRANS * 0.45 && d < TRANS * 0.55) burst = Math.max(burst, 1 - Math.abs(d) / (TRANS * 0.5));
  }
  if (t >= POWER_ON && t < FIRST + 0.25) burst = Math.max(burst, 0.55 * (1 - clamp((t - POWER_ON) / (FIRST + 0.25 - POWER_ON))));
  burst = clamp(burst);
  const r = rng(fr + 7);
  const jump = burst > 0.2 ? (r() - 0.5) * 60 * burst : 0;
  if (!screen.style.transform) screen.style.transform = `translateY(${jump.toFixed(1)}px)`;
  const ch = 1.2 + burst * 14 + (r() < 0.04 ? 3 : 0);
  offR.setAttribute("dx", -ch); offB.setAttribute("dx", ch);
  if (burst > 0) paintNoise(nctx, 240, 160, fr, true);
  noise.style.opacity = (burst * 0.85).toFixed(3);
  screen.style.filter = `url(#chroma) brightness(${(1 + burst * 0.4).toFixed(2)}) contrast(${(1.05 + burst * .3).toFixed(2)})`;
  $("#roll").style.top = `${((t * 0.35) % 1.4 - 0.2) * SH}px`;
  $("#screenWrap").style.opacity = (0.97 + 0.03 * Math.sin(fr * 1.7)).toFixed(3);
  scrLight.intensity = screenOn ? 1.6 + 5 * burst : (t >= POWER_ON && t < FIRST ? 8 : 0);

  // camera + render
  const u = camU(t), near = clamp(u);
  key.intensity *= 1 - 0.55 * near; marq.intensity *= 1 - 0.7 * near; scrLight.intensity *= 1 - 0.5 * near;
  pose(u, t);
  camera.updateMatrixWorld(); renderer.render(scene, camera);
  placeScreen();

  paintNoise(gctx, 270, 338, fr * 31 + 3, false);
  $("#fade").style.opacity = t > TOTAL - 0.5 ? clamp((t - (TOTAL - 0.5)) / 0.45) : (t < 0.12 ? 1 - t / 0.12 : 0);

  await Promise.all(waits);
  await new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok)));
}
window.__seek = seek;
window.__ready = Promise.all(vids.map((v, i) => new Promise((ok) => {
  const warm = () => { v.addEventListener("seeked", ok, { once: true }); v.currentTime = CFG.clips[i].in + 0.001; setTimeout(ok, 5000); };
  if (v.readyState >= 2) return warm();
  v.addEventListener("loadeddata", warm, { once: true }); v.addEventListener("error", ok, { once: true });
})));
window.__loaded = true;
