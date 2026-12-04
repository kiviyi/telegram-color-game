/**
 * Шутер от первого лица: клиент.
 *
 * Загружает карту завода (web/assets/shooter-map.glb), набор коллайдеров
 * (web/assets/shooter-map.collision.json) и модели солдат/оружия
 * (web/assets/shooter-assets.glb), затем играет по сети с сервером:
 *   POST /api/shooter/rooms/<code>/state  — позиция, выстрелы, попадания, гранаты
 *
 * Система координат glTF: X — восток, Y — высота, Z — юг.
 */

import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { DRACOLoader } from "three/addons/loaders/DRACOLoader.js";
import { cue } from "/sound.js?v=audio-14";

const PLAYER = {
  radius: 0.38,
  height: 1.78,
  crouchHeight: 1.2,
  eye: 1.62,
  crouchEye: 1.0,
  speed: 5.4,
  sprint: 8.6,
  crouchSpeed: 2.4,
  jump: 6.4,
  gravity: 19.0,
};

const WEAPONS = {
  Pistol: {
    title: "Пистолет", damage: 26, rpm: 340, magazine: 15, reserve: 60, reload: 1.3,
    spread: 0.010, auto: false, pellets: 1, range: 70, headshot: 2.0, recoil: 0.018, zoom: 0.8,
  },
  Rifle: {
    title: "Автомат", damage: 21, rpm: 620, magazine: 30, reserve: 120, reload: 2.0,
    spread: 0.016, auto: true, pellets: 1, range: 90, headshot: 1.8, recoil: 0.013, zoom: 0.7,
  },
  Shotgun: {
    title: "Дробовик", damage: 13, rpm: 75, magazine: 6, reserve: 30, reload: 2.9,
    spread: 0.070, auto: false, pellets: 9, range: 26, headshot: 1.4, recoil: 0.045, zoom: 0.85,
  },
  Sniper: {
    title: "Винтовка", damage: 95, rpm: 48, magazine: 5, reserve: 20, reload: 3.1,
    spread: 0.0015, auto: false, pellets: 1, range: 220, headshot: 2.2, recoil: 0.05, zoom: 0.32,
  },
};

const GRENADES = {
  frag: { title: "Осколочная", fuse: 2.6, damage: 130, radius: 9 },
  smoke: { title: "Дымовая", fuse: 1.2, damage: 0, radius: 6.5, duration: 12 },
};

const GROUND_Y = 0;
const MAP_HALF = 51;

const dom = {
  canvas: document.querySelector("#shooter-canvas"),
  loading: document.querySelector("#shooter-loading"),
  health: document.querySelector("#shooter-health"),
  healthBar: document.querySelector("#shooter-health-bar"),
  ammo: document.querySelector("#shooter-ammo"),
  reserve: document.querySelector("#shooter-reserve"),
  weapon: document.querySelector("#shooter-weapon"),
  score: document.querySelector("#shooter-score"),
  timer: document.querySelector("#shooter-timer"),
  killfeed: document.querySelector("#shooter-killfeed"),
  crosshair: document.querySelector("#shooter-crosshair"),
  hitmarker: document.querySelector("#shooter-hitmarker"),
  death: document.querySelector("#shooter-death"),
  deathTimer: document.querySelector("#shooter-death-timer"),
  weaponList: document.querySelector("#shooter-weapons"),
  grenadeList: document.querySelector("#shooter-grenades"),
  joystick: document.querySelector("#shooter-joystick"),
  joystickKnob: document.querySelector("#shooter-joystick-knob"),
  fire: document.querySelector("#shooter-fire"),
  jump: document.querySelector("#shooter-jump"),
  reload: document.querySelector("#shooter-reload"),
  smoke: document.querySelector("#shooter-smoke-button"),
  scope: document.querySelector("#shooter-scope"),
  scopeOverlay: document.querySelector("#shooter-scope-overlay"),
  frag: document.querySelector("#shooter-frag-button"),
};

const game = {
  room: null,
  token: null,
  running: false,
  scene: null,
  camera: null,
  renderer: null,
  colliders: [],
  spawns: [],
  assets: null,
  remote: new Map(),
  projectiles: [],
  smokes: [],
  impacts: [],
  tracers: [],
  weaponGroup: null,
  weaponModel: null,
  muzzleFlash: null,
  player: {
    position: new THREE.Vector3(),
    velocity: new THREE.Vector3(),
    yaw: 0,
    pitch: 0,
    grounded: false,
    crouching: false,
    alive: true,
    health: 100,
  },
  weapon: "Rifle",
  ammo: 30,
  reserve: 120,
  grenades: { frag: 2, smoke: 2 },
  cooldown: 0,
  reloading: 0,
  recoil: 0,
  recoilVelocity: 0,
  bob: 0,
  scoped: false,
  mapRoot: null,
  mapName: null,
  pending: [],
  lastSent: 0,
  session: 0,
  stateRequest: null,
  eventSeq: 0,
  feed: [],
  lastDeathAt: 0,
  timeLeft: 0,
};

const keys = new Set();
const moveInput = { x: 0, y: 0 };
const input = { fire: false, firePressed: false };
let pointerLocked = false;
let sceneReady = false;
let touchAbort = null;
let resetTouch = () => {};

/* -------------------------------------------------------------------------
 * загрузка ресурсов
 * ---------------------------------------------------------------------- */

const draco = new DRACOLoader();
draco.setDecoderPath("https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/libs/draco/");
const loader = new GLTFLoader();
loader.setDRACOLoader(draco);

function loadJson(url) {
  return fetch(url, { cache: "no-store" }).then((response) => {
    if (!response.ok) throw new Error(`Не удалось загрузить ${url}`);
    return response.json();
  });
}

function loadGlb(url) {
  return new Promise((resolve, reject) => loader.load(url, resolve, undefined, reject));
}

async function initScene() {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x9fb6c9);
  scene.fog = new THREE.Fog(0x9fb6c9, 95, 280);
  game.scene = scene;

  const renderer = new THREE.WebGLRenderer({ canvas: dom.canvas, antialias: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.0;
  game.renderer = renderer;

  const camera = new THREE.PerspectiveCamera(78, 1, 0.05, 300);
  game.camera = camera;
  scene.add(camera);

  scene.add(new THREE.HemisphereLight(0xdce9f5, 0x4a4640, 0.75));
  const sun = new THREE.DirectionalLight(0xfff1d8, 1.7);
  sun.position.set(-40, 60, 30);
  scene.add(sun);

  const assetsGltf = await loadGlb("/assets/shooter-assets.glb?v=assets-1");
  game.assets = assetsGltf.scene;
  buildViewmodel();
  sceneReady = true;
  dom.loading.hidden = true;
  resize();
}

async function loadShooterMap(name = "factory") {
  if (name === game.mapName) return;
  dom.loading.hidden = false;
  dom.loading.textContent = "Загружаем карту…";
  let root, collision, background;
  if (name === "factory") {
    const [gltf, data] = await Promise.all([
      loadGlb("/assets/shooter-map.glb?v=map-3"),
      loadJson("/assets/shooter-map.collision.json?v=map-3"),
    ]);
    root = gltf.scene;
    collision = data;
    background = "#9fb6c9";
    root.traverse(object => {
      if (!object.isLight) return;
      object.intensity = 14;
      object.distance = 24;
      object.decay = 1.7;
    });
  } else {
    const maps = await loadJson("/maps.json?v=maps-controls-16");
    const definition = maps.shooter[name];
    if (!definition) throw new Error("Неизвестная карта");
    collision = definition;
    background = definition.background;
    root = new THREE.Group();
    const floor = new THREE.Mesh(new THREE.BoxGeometry(104, 1, 104), new THREE.MeshStandardMaterial({ color: definition.ground, roughness: 1 }));
    floor.position.y = -0.5;
    root.add(floor);
    for (const entry of definition.boxes) {
      const min = entry.min, max = entry.max;
      const geometry = entry.kind === "dome"
        ? new THREE.SphereGeometry(6.5, 20, 12, 0, Math.PI * 2, 0, Math.PI / 2)
        : new THREE.BoxGeometry(max[0] - min[0], max[1] - min[1], max[2] - min[2]);
      const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ color: entry.color, roughness: 0.8 }));
      mesh.position.set((min[0] + max[0]) / 2, (min[1] + max[1]) / 2, (min[2] + max[2]) / 2);
      if (entry.kind === "dome") mesh.position.y = min[1];
      root.add(mesh);
      const edges = new THREE.LineSegments(new THREE.EdgesGeometry(mesh.geometry), new THREE.LineBasicMaterial({ color: 0x3c4147, transparent: true, opacity: 0.35 }));
      mesh.add(edges);
      if (name === "depot" && entry.kind !== "crane" && max[1] - min[1] >= 3) {
        for (let x = min[0] + 0.5; x < max[0]; x += 1.4) {
          const rib = new THREE.Mesh(new THREE.BoxGeometry(0.1, max[1] - min[1] - 0.2, max[2] - min[2] + 0.08), new THREE.MeshStandardMaterial({ color: entry.color, roughness: 0.65, metalness: 0.4 }));
          rib.position.set(x, (min[1] + max[1]) / 2, (min[2] + max[2]) / 2);
          root.add(rib);
        }
      }
      if (entry.kind === "column") {
        for (const y of [min[1] + 0.25, max[1] - 0.25]) {
          const capital = new THREE.Mesh(new THREE.BoxGeometry(max[0] - min[0] + 0.7, 0.5, max[2] - min[2] + 0.7), new THREE.MeshStandardMaterial({ color: 0xe5c998 }));
          capital.position.set(mesh.position.x, y, mesh.position.z);
          // Decorative caps stay within the column's collision footprint.
          capital.scale.set(0.78, 1, 0.78);
          root.add(capital);
        }
      }
      if (entry.kind === "planter") {
        const foliage = new THREE.Mesh(new THREE.SphereGeometry(1.6, 8, 6), new THREE.MeshStandardMaterial({ color: 0x658348 }));
        foliage.scale.y = 0.5;
        foliage.position.set(mesh.position.x, max[1] - 0.6, mesh.position.z);
        root.add(foliage);
      }
    }
    // Ground details give each arena its own landmarks without blocking movement.
    if (name === "depot") {
      for (const x of [-39, 39]) {
        for (let z = -46; z <= 46; z += 5) {
          const marking = new THREE.Mesh(new THREE.BoxGeometry(0.25, 0.015, 2.5), new THREE.MeshStandardMaterial({ color: 0xf0c556 }));
          marking.position.set(x, 0.012, z);
          root.add(marking);
        }
      }
    } else {
      for (let z = -40; z <= 40; z += 4) {
        for (const x of [-19, 19]) {
          const tile = new THREE.Mesh(new THREE.BoxGeometry(4, 0.02, 3.7), new THREE.MeshStandardMaterial({ color: z % 8 === 0 ? 0x9fbdaf : 0xe1c591 }));
          tile.position.set(x, 0.015, z);
          root.add(tile);
        }
      }
    }
    for (const [x, z, width, depth] of [[-52, 0, 1, 104], [52, 0, 1, 104], [0, -52, 104, 1], [0, 52, 104, 1]]) {
      const wall = new THREE.Mesh(new THREE.BoxGeometry(width, 4, depth), new THREE.MeshStandardMaterial({ color: definition.ground }));
      wall.position.set(x, 2, z);
      root.add(wall);
    }
  }
  if (game.mapRoot) {
    game.scene.remove(game.mapRoot);
    game.mapRoot.traverse(object => {
      object.geometry?.dispose();
      const materials = Array.isArray(object.material) ? object.material : [object.material];
      for (const material of materials) material?.dispose();
    });
  }
  game.scene.add(root);
  game.mapRoot = root;
  game.mapName = name;
  game.scene.background.set(background);
  game.scene.fog.color.set(background);
  game.colliders = collision.boxes.map(entry => ({ min: new THREE.Vector3(...entry.min), max: new THREE.Vector3(...entry.max), kind: entry.kind || "cover" }));
  game.spawns = collision.spawns.map(spawn => new THREE.Vector3(spawn.x, spawn.y, spawn.z));
  dom.loading.hidden = true;
}

function buildViewmodel() {
  const group = new THREE.Group();
  group.position.set(0.19, -0.19, -0.42);
  group.rotation.set(0, Math.PI, 0);
  group.scale.setScalar(0.46);
  game.camera.add(group);
  game.weaponGroup = group;

  const flash = new THREE.PointLight(0xffd9a0, 0, 6);
  flash.position.set(0, 0.05, -0.9);
  group.add(flash);
  game.muzzleFlash = flash;

  // подсветка модели оружия, чтобы она не была тёмной в тени
  const lamp = new THREE.PointLight(0xdce6f2, 3.2, 3.4, 1.4);
  lamp.position.set(0.25, 0.35, 0.35);
  game.camera.add(lamp);

  setWeaponModel("Rifle");
}

const gunMaterials = {};

function gunMaterial(kind) {
  if (!gunMaterials[kind]) {
    gunMaterials[kind] = kind === "Body"
      ? new THREE.MeshStandardMaterial({ color: 0x565c66, roughness: 0.45, metalness: 0.55 })
      : new THREE.MeshStandardMaterial({ color: 0x24272c, roughness: 0.6, metalness: 0.4 });
  }
  return gunMaterials[kind];
}

function setWeaponModel(name) {
  if (game.weaponGroup && game.weaponModel) game.weaponGroup.remove(game.weaponModel);
  game.weaponModel = null;
  const group = game.weaponGroup;
  if (!group) return;
  const body = game.assets.getObjectByName(`Weapon_${name}_Body`);
  if (!body) return;
  const model = new THREE.Group();
  const bodyMesh = body.clone();
  bodyMesh.material = gunMaterial("Body");
  model.add(bodyMesh);
  const detail = game.assets.getObjectByName(`Weapon_${name}_Detail`);
  if (detail) {
    const detailMesh = detail.clone();
    detailMesh.material = gunMaterial("Detail");
    model.add(detailMesh);
  }
  const scope = game.assets.getObjectByName(`Weapon_${name}_Scope`);
  if (scope) {
    const scopeMesh = scope.clone();
    scopeMesh.material = gunMaterial("Detail");
    model.add(scopeMesh);
  }
  group.add(model);
  game.weaponModel = model;
}

/* -------------------------------------------------------------------------
 * геометрия: лучи и столкновения
 * ---------------------------------------------------------------------- */

function rayBox(origin, direction, box) {
  let tMin = 0;
  let tMax = Infinity;
  for (const axis of ["x", "y", "z"]) {
    const low = box.min[axis];
    const high = box.max[axis];
    const component = direction[axis];
    if (Math.abs(component) < 1e-8) {
      if (origin[axis] < low || origin[axis] > high) return null;
      continue;
    }
    let t1 = (low - origin[axis]) / component;
    let t2 = (high - origin[axis]) / component;
    if (t1 > t2) [t1, t2] = [t2, t1];
    tMin = Math.max(tMin, t1);
    tMax = Math.min(tMax, t2);
    if (tMin > tMax) return null;
  }
  return tMin;
}

function raySphere(origin, direction, centre, radius) {
  const ox = origin.x - centre.x;
  const oy = origin.y - centre.y;
  const oz = origin.z - centre.z;
  const b = ox * direction.x + oy * direction.y + oz * direction.z;
  const c = ox * ox + oy * oy + oz * oz - radius * radius;
  const discriminant = b * b - c;
  if (discriminant < 0) return null;
  const t = -b - Math.sqrt(discriminant);
  return t >= 0 ? t : null;
}

/** Пересечение луча с картой. Возвращает {distance, point} или null. */
function raycastMap(origin, direction, maxDistance) {
  let best = maxDistance;
  let hit = null;
  for (const box of game.colliders) {
    const t = rayBox(origin, direction, box);
    if (t !== null && t < best) {
      best = t;
      hit = box;
    }
  }
  if (!hit) return null;
  const point = origin.clone().addScaledVector(direction, best);
  return { distance: best, point, box: hit };
}

/** Пересечение луча с игроками (цилиндры). */
function raycastPlayers(origin, direction, maxDistance, ignoreToken) {
  let best = null;
  for (const [token, entry] of game.remote) {
    if (token === ignoreToken) continue;
    const state = entry.state;
    if (!state.alive) continue;
    const feet = new THREE.Vector3(state.x, state.y, state.z);
    // тело: цилиндр радиусом 0.42 и высотой 1.78
    const bodyCentre = feet.clone().add(new THREE.Vector3(0, 0.9, 0));
    const t = raySphere(origin, direction, bodyCentre, 0.55);
    if (t !== null && t < maxDistance && (!best || t < best.distance)) {
      best = { distance: t, token, headshot: false };
    }
    // голова
    const headCentre = feet.clone().add(new THREE.Vector3(0, 1.72, 0));
    const head = raySphere(origin, direction, headCentre, 0.24);
    if (head !== null && head < maxDistance && (!best || head < best.distance)) {
      best = { distance: head, token, headshot: true };
    }
  }
  return best;
}

function playerOverlaps(box, radius, height) {
  const position = game.player.position;
  return (
    position.x + radius > box.min.x &&
    position.x - radius < box.max.x &&
    position.z + radius > box.min.z &&
    position.z - radius < box.max.z &&
    position.y + height > box.min.y + 0.02 &&
    position.y < box.max.y - 0.02
  );
}

function resolveHorizontal(axis) {
  const height = game.player.crouching ? PLAYER.crouchHeight : PLAYER.height;
  for (const box of game.colliders) {
    if (!playerOverlaps(box, PLAYER.radius, height)) continue;
    const centre = axis === "x" ? (box.min.x + box.max.x) / 2 : (box.min.z + box.max.z) / 2;
    const value = axis === "x" ? game.player.position.x : game.player.position.z;
    if (value < centre) {
      if (axis === "x") game.player.position.x = box.min.x - PLAYER.radius;
      else game.player.position.z = box.min.z - PLAYER.radius;
    } else {
      if (axis === "x") game.player.position.x = box.max.x + PLAYER.radius;
      else game.player.position.z = box.max.z + PLAYER.radius;
    }
  }
}

function resolveVertical(previousY) {
  const position = game.player.position;
  const height = game.player.crouching ? PLAYER.crouchHeight : PLAYER.height;
  game.player.grounded = false;
  let landing = -Infinity;
  for (const box of game.colliders) {
    if (position.x + PLAYER.radius <= box.min.x || position.x - PLAYER.radius >= box.max.x) continue;
    if (position.z + PLAYER.radius <= box.min.z || position.z - PLAYER.radius >= box.max.z) continue;
    const top = box.max.y;
    if (top <= previousY + 0.05 && top >= position.y - 0.05 && top > landing) {
      landing = top;
      continue;
    }
    if (position.y + height > box.min.y && position.y < box.max.y && top > position.y + 0.3) {
      position.y = box.min.y - height;
      if (game.player.velocity.y > 0) game.player.velocity.y = 0;
    }
  }
  if (landing > -Infinity && game.player.velocity.y <= 0) {
    position.y = landing;
    game.player.velocity.y = 0;
    game.player.grounded = true;
  }
  if (position.y <= GROUND_Y) {
    position.y = GROUND_Y;
    if (game.player.velocity.y < 0) game.player.velocity.y = 0;
    game.player.grounded = true;
  }
}

/* -------------------------------------------------------------------------
 * стрельба
 * ---------------------------------------------------------------------- */

const tempDirection = new THREE.Vector3();
const tempOrigin = new THREE.Vector3();
const forward = new THREE.Vector3();
const right = new THREE.Vector3();
const wish = new THREE.Vector3();

function cameraDirection(direction) {
  direction.set(0, 0, -1).applyEuler(new THREE.Euler(game.player.pitch - game.recoil * 0.6, game.player.yaw, 0, "YXZ"));
  return direction;
}

function spreadVector(spread, direction) {
  const angle = Math.random() * Math.PI * 2;
  const radius = Math.random() * spread;
  const rightVector = new THREE.Vector3(Math.cos(game.player.yaw), 0, -Math.sin(game.player.yaw));
  const upVector = new THREE.Vector3(0, 1, 0);
  return direction.clone()
    .addScaledVector(rightVector, Math.cos(angle) * radius)
    .addScaledVector(upVector, Math.sin(angle) * radius)
    .normalize();
}

function fire() {
  if (!sceneReady || !game.player.alive || game.reloading > 0 || game.cooldown > 0) return;
  const weapon = WEAPONS[game.weapon];
  if (game.ammo <= 0) {
    reload();
    return;
  }
  game.ammo -= 1;
  cue("shot");
  game.cooldown = 60 / weapon.rpm;

  game.pending.push({ type: "shot", weapon: game.weapon });

  const origin = game.camera.getWorldPosition(new THREE.Vector3());
  const base = cameraDirection(new THREE.Vector3());
  const muzzle = game.muzzleFlash.getWorldPosition(new THREE.Vector3());

  for (let i = 0; i < weapon.pellets; i += 1) {
    const direction = spreadVector(weapon.spread * (game.scoped ? 0.35 : 1), base);
    const mapHit = raycastMap(origin, direction, weapon.range);
    const playerHit = raycastPlayers(origin, direction, weapon.range, game.token);
    if (playerHit && (!mapHit || playerHit.distance < mapHit.distance)) {
      const damage = weapon.damage * (playerHit.headshot ? weapon.headshot : 1);
      game.pending.push({
        type: "hit",
        target: playerHit.token,
        damage: Math.round(damage),
        weapon: game.weapon,
      });
      showHitmarker(playerHit.headshot);
      spawnImpact(origin.clone().addScaledVector(direction, playerHit.distance), null, true);
    } else if (mapHit) {
      spawnImpact(mapHit.point, mapHit.box);
    }
    if (i === 0) {
      spawnTracer(muzzle, origin.clone().addScaledVector(direction, Math.min(mapHit ? mapHit.distance : weapon.range, weapon.range)));
    }
  }

  // отдача
  game.recoilVelocity += weapon.recoil * 26;
  game.muzzleFlash.intensity = 8;
  game.muzzleFlash.distance = 8;
  updateWeaponHud();
}

function reload() {
  const weapon = WEAPONS[game.weapon];
  if (game.reloading > 0 || game.ammo >= weapon.magazine || game.reserve <= 0) return;
  game.reloading = weapon.reload;
  game.reloadEnd = performance.now() + weapon.reload * 1000;
  game.pending.push({ type: "reload", weapon: game.weapon });
  cue("reload");
  updateWeaponHud();
}

function finishReload() {
  // The server completes the reload and sends the authoritative ammo counts.
  updateWeaponHud();
}

function showHitmarker(headshot) {
  cue("hit");
  dom.hitmarker.classList.toggle("headshot", Boolean(headshot));
  dom.hitmarker.classList.remove("active");
  void dom.hitmarker.offsetWidth;
  dom.hitmarker.classList.add("active");
}

/* -------------------------------------------------------------------------
 * эффекты
 * ---------------------------------------------------------------------- */

const impactGeometry = new THREE.OctahedronGeometry(0.07, 0);
const impactMaterial = new THREE.MeshBasicMaterial({ color: 0xffd9a0, transparent: true });

function spawnImpact(point, box, isPlayer) {
  if (game.impacts.length > 40) return;
  const material = impactMaterial.clone();
  material.color.set(isPlayer ? 0xff4d4d : 0xffe2b0);
  const mesh = new THREE.Mesh(impactGeometry, material);
  mesh.position.copy(point);
  game.scene.add(mesh);
  game.impacts.push({ mesh, life: 0.22 });
}

const tracerGeometry = new THREE.CylinderGeometry(0.012, 0.012, 1, 5, 1, true);

function spawnTracer(from, to) {
  if (game.tracers.length > 16) return;
  const direction = to.clone().sub(from);
  const length = direction.length();
  if (length < 0.2) return;
  const mesh = new THREE.Mesh(tracerGeometry, new THREE.MeshBasicMaterial({
    color: 0xffe6a8, transparent: true, opacity: 0.85,
  }));
  mesh.position.copy(from).addScaledVector(direction, 0.5);
  mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), direction.clone().normalize());
  mesh.scale.set(1, length, 1);
  game.scene.add(mesh);
  game.tracers.push({ mesh, life: 0.07 });
}

function spawnExplosion(position, radius) {
  const group = new THREE.Group();
  const material = new THREE.MeshBasicMaterial({ color: 0xffa445, transparent: true, opacity: 0.9 });
  const core = new THREE.Mesh(new THREE.SphereGeometry(radius * 0.35, 12, 8), material);
  group.add(core);
  const light = new THREE.PointLight(0xffa040, 60, radius * 3);
  group.add(light);
  group.position.copy(position);
  game.scene.add(group);
  game.impacts.push({ mesh: group, life: 0.45, explode: true });
}

function spawnSmoke(position, radius, duration) {
  const group = new THREE.Group();
  const material = new THREE.MeshStandardMaterial({
    color: 0xd8dde2, transparent: true, opacity: 0.55, roughness: 1, depthWrite: false,
  });
  for (let i = 0; i < 18; i += 1) {
    const puff = new THREE.Mesh(new THREE.SphereGeometry(radius * 0.22, 8, 6), material.clone());
    puff.position.set(
      (Math.random() - 0.5) * radius * 1.3,
      Math.random() * radius * 0.55,
      (Math.random() - 0.5) * radius * 1.3,
    );
    puff.userData.phase = Math.random() * Math.PI * 2;
    group.add(puff);
  }
  group.position.copy(position);
  game.scene.add(group);
  game.smokes.push({ group, radius, life: duration, maxLife: duration });
}

/* -------------------------------------------------------------------------
 * гранаты
 * ---------------------------------------------------------------------- */

function throwGrenade(kind) {
  if (!sceneReady || !game.player.alive) return;
  if ((game.grenades[kind] || 0) <= 0) return;
  game.grenades[kind] -= 1;

  const source = game.assets.getObjectByName(`Grenade_${kind === "frag" ? "Frag" : "Smoke"}_Body`);
  const mesh = source ? source.clone() : new THREE.Mesh(new THREE.SphereGeometry(0.09, 8, 6));
  mesh.position.copy(game.camera.getWorldPosition(new THREE.Vector3()));
  game.scene.add(mesh);

  const direction = cameraDirection(new THREE.Vector3());
  const velocity = direction.multiplyScalar(15).add(new THREE.Vector3(0, 2.6, 0));

  game.projectiles.push({
    mesh,
    velocity,
    kind,
    fuse: GRENADES[kind].fuse,
    spin: new THREE.Vector3(Math.random() * 6, Math.random() * 6, Math.random() * 6),
  });

  game.pending.push({
    type: "grenade",
    kind,
    position: [mesh.position.x, mesh.position.y, mesh.position.z],
  });
  updateWeaponHud();
}

function updateGrenades(dt) {
  for (const grenade of game.projectiles) {
    grenade.velocity.y -= PLAYER.gravity * dt;
    const steps = 2;
    for (let i = 0; i < steps; i += 1) {
      moveGrenadeAxis(grenade, "x", grenade.velocity.x * dt / steps);
      moveGrenadeAxis(grenade, "y", grenade.velocity.y * dt / steps);
      moveGrenadeAxis(grenade, "z", grenade.velocity.z * dt / steps);
    }
    grenade.mesh.rotation.x += grenade.spin.x * dt;
    grenade.mesh.rotation.y += grenade.spin.y * dt;
    grenade.fuse -= dt;
    if (grenade.fuse <= 0) {
      explodeGrenade(grenade);
    }
  }
}

function moveGrenadeAxis(grenade, axis, amount) {
  const position = grenade.mesh.position;
  const before = position[axis];
  position[axis] += amount;
  const radius = 0.09;
  for (const box of game.colliders) {
    const inside =
      position.x > box.min.x - radius && position.x < box.max.x + radius &&
      position.y > box.min.y - radius && position.y < box.max.y + radius &&
      position.z > box.min.z - radius && position.z < box.max.z + radius;
    if (!inside) continue;
    position[axis] = before;
    grenade.velocity[axis] *= -0.45;
    if (axis === "y") grenade.velocity.y = Math.max(grenade.velocity.y, 0.5);
    return;
  }
  if (position.y < radius) {
    position.y = radius;
    grenade.velocity.y = Math.abs(grenade.velocity.y) * 0.32;
    grenade.velocity.x *= 0.72;
    grenade.velocity.z *= 0.72;
  }
}

function explodeGrenade(grenade) {
  const position = grenade.mesh.position.clone();
  game.scene.remove(grenade.mesh);
  game.projectiles = game.projectiles.filter((item) => item !== grenade);

  if (grenade.kind === "frag") {
    spawnExplosion(position, GRENADES.frag.radius);
    game.pending.push({
      type: "explosion",
      kind: "frag",
      position: [position.x, position.y, position.z],
    });
  } else {
    spawnSmoke(position, GRENADES.smoke.radius, GRENADES.smoke.duration);
    game.pending.push({
      type: "explosion",
      kind: "smoke",
      position: [position.x, position.y, position.z],
    });
  }
}

/* -------------------------------------------------------------------------
 * модель игроков
 * ---------------------------------------------------------------------- */

const soldierCache = new Map();

function soldierMaterials(color) {
  const base = new THREE.Color(color);
  const accent = base.clone().lerp(new THREE.Color(0xffffff), 0.55);
  return {
    Body: new THREE.MeshStandardMaterial({ color: base, roughness: 0.85, metalness: 0.05 }),
    Accent: new THREE.MeshStandardMaterial({ color: accent, roughness: 0.6, emissive: accent.clone().multiplyScalar(0.25) }),
    Gear: new THREE.MeshStandardMaterial({ color: 0x2b2f36, roughness: 0.75 }),
    Boots: new THREE.MeshStandardMaterial({ color: 0x1b1d21, roughness: 0.9 }),
    Visor: new THREE.MeshStandardMaterial({ color: 0x0a1a22, emissive: 0x35e0ff, emissiveIntensity: 1.6, roughness: 0.2 }),
  };
}

function createWeaponModel(name) {
  const group = new THREE.Group();
  const body = game.assets.getObjectByName(`Weapon_${name}_Body`);
  if (!body) return group;
  const bodyMesh = body.clone();
  bodyMesh.material = gunMaterial("Body");
  group.add(bodyMesh);
  const detail = game.assets.getObjectByName(`Weapon_${name}_Detail`);
  if (detail) {
    const detailMesh = detail.clone();
    detailMesh.material = gunMaterial("Detail");
    group.add(detailMesh);
  }
  const scope = game.assets.getObjectByName(`Weapon_${name}_Scope`);
  if (scope) {
    const scopeMesh = scope.clone();
    scopeMesh.material = gunMaterial("Detail");
    group.add(scopeMesh);
  }
  group.scale.setScalar(0.85);
  return group;
}

function createSoldier(color) {
  const group = new THREE.Group();
  const materials = soldierMaterials(color);
  for (const part of ["Body", "Accent", "Gear", "Boots", "Visor"]) {
    const source = game.assets.getObjectByName(`Soldier_TeamA_${part}`);
    if (!source) continue;
    const mesh = source.clone();
    mesh.material = materials[part];
    group.add(mesh);
  }
  return group;
}

function createNameTag(name, color) {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 64;
  const context = canvas.getContext("2d");
  context.clearRect(0, 0, 256, 64);
  context.fillStyle = "rgba(12,14,18,0.66)";
  context.fillRect(6, 12, 244, 40);
  context.fillStyle = color;
  context.fillRect(6, 12, 7, 40);
  context.font = "bold 28px sans-serif";
  context.fillStyle = "#f4f7fb";
  context.textAlign = "center";
  context.textBaseline = "middle";
  context.fillText(name.slice(0, 14), 136, 33);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.needsUpdate = true;
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, depthTest: false, transparent: true }));
  sprite.scale.set(2.2, 0.55, 1);
  sprite.position.set(0, 2.3, 0);
  sprite.renderOrder = 10;
  return sprite;
}

function syncRemotePlayers(players) {
  const seen = new Set();
  for (const player of players) {
    if (player.token === game.token) {
      // локальный игрок: сервер присылает авторитетное здоровье и спавн
      if (game.player.health !== player.health) {
        if (player.health < game.player.health && player.health > 0) cue("hurt");
        game.player.health = player.health;
        updateHealthHud();
      }
      if (game.ammo !== player.ammo || game.reserve !== player.reserve) {
        game.ammo = player.ammo;
        game.reserve = player.reserve;
        updateWeaponHud();
      }
      if (typeof player.reloadIn === "number" && Math.abs(game.reloading - player.reloadIn) > 0.02) {
        game.reloading = player.reloadIn;
        updateWeaponHud();
      }
      if (JSON.stringify(game.grenades) !== JSON.stringify(player.grenades)) {
        game.grenades = { ...player.grenades };
        updateWeaponHud();
      }
      if (!player.alive && game.player.alive) {
        resetInputs();
        game.player.alive = false;
        game.lastDeathAt = performance.now();
      }
      if (player.alive && !game.player.alive) {
        game.player.alive = true;
        game.player.position.set(player.x, player.y, player.z);
        game.player.velocity.set(0, 0, 0);
        dom.death.hidden = true;
      }
      continue;
    }
    seen.add(player.token);
    let entry = game.remote.get(player.token);
    if (!entry) {
      const model = createSoldier(player.color);
      const tag = createNameTag(player.name, player.color);
      model.add(tag);
      const weapon = createWeaponModel(player.weapon || "Rifle");
      weapon.position.set(0.29, 1.02, 0.22);
      weapon.rotation.set(-0.12, 0, 0);
      model.add(weapon);
      game.scene.add(model);
      entry = { model, tag, weapon, state: player, target: new THREE.Vector3(player.x, player.y, player.z) };
      game.remote.set(player.token, entry);
    } else if (entry.weapon && entry.state.weapon !== player.weapon) {
      entry.model.remove(entry.weapon);
      const weapon = createWeaponModel(player.weapon || "Rifle");
      weapon.position.set(0.29, 1.02, 0.22);
      weapon.rotation.set(-0.12, 0, 0);
      entry.model.add(weapon);
      entry.weapon = weapon;
    }
    entry.state = player;
    entry.target.set(player.x, player.y, player.z);
    entry.model.visible = player.alive;
    entry.tag.visible = player.alive;
  }
  for (const [token, entry] of game.remote) {
    if (seen.has(token)) continue;
    game.scene.remove(entry.model);
    game.remote.delete(token);
  }
}

function updateRemotePlayers(dt) {
  const smoothing = 1 - Math.exp(-12 * dt);
  for (const entry of game.remote.values()) {
    entry.model.position.lerp(entry.target, smoothing);
    const angle = entry.state.yaw + Math.PI;
    let delta = angle - entry.model.rotation.y;
    while (delta > Math.PI) delta -= Math.PI * 2;
    while (delta < -Math.PI) delta += Math.PI * 2;
    entry.model.rotation.y += delta * smoothing;
  }
}

/* -------------------------------------------------------------------------
 * сеть
 * ---------------------------------------------------------------------- */

async function sendState() {
  if (!game.room || !game.token || game.stateRequest) return;
  const session = game.session;
  const controller = new AbortController();
  game.stateRequest = controller;
  const timeout = setTimeout(() => controller.abort(), 5000);
  const payload = {
    playerToken: game.token,
    x: game.player.position.x,
    y: game.player.position.y,
    z: game.player.position.z,
    yaw: game.player.yaw,
    pitch: game.player.pitch,
    health: game.player.health,
    alive: game.player.alive,
    weapon: game.weapon,
    ammo: game.ammo,
    reserve: game.reserve,
    since: game.eventSeq,
    events: game.pending.splice(0, game.pending.length),
  };
  try {
    const response = await fetch(`/api/shooter/rooms/${encodeURIComponent(game.room.code)}/state`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });
    if (!game.running || game.session !== session) return;
    if (response.status === 404) {
      window.dispatchEvent(new Event("shooter:closed"));
      return;
    }
    if (!response.ok) return;
    const data = await response.json();
    if (!game.running || game.session !== session) return;
    applyRoomState(data.room);
  } catch {
    /* сетевые сбои не роняют игру, следующий тик повторит запрос */
  } finally {
    clearTimeout(timeout);
    if (game.stateRequest === controller) game.stateRequest = null;
  }
}

function applyRoomState(room) {
  game.room = room;
  game.timeLeft = room.timeLeft;
  syncRemotePlayers(room.players);
  handleEvents(room.events || []);
  game.eventSeq = Math.max(game.eventSeq, room.eventSeq || 0);
  updateScoreHud();
}

function handleEvents(events) {
  for (const event of events) {
    if (event.kind === "kill") {
      const killer = event.killer || "Мир";
      const victim = event.victim || "кто-то";
      const weapon = WEAPONS[event.weapon]?.title || event.weapon || "оружие";
      game.feed.unshift({ text: `${killer} → ${victim} (${weapon})`, id: event.seq });
      game.feed.length = Math.min(game.feed.length, 5);
      renderFeed();
    } else if (event.kind === "explosion" && event.token !== game.token) {
      spawnExplosion(new THREE.Vector3(event.x, event.y, event.z), event.radius || 8);
    } else if (event.kind === "smoke" && event.token !== game.token) {
      spawnSmoke(new THREE.Vector3(event.x, event.y, event.z), event.radius || 6, event.duration || 12);
    } else if (event.kind === "shot" && event.token !== game.token) {
      const from = new THREE.Vector3(event.x, event.y, event.z);
      const direction = new THREE.Vector3(
        -Math.sin(event.yaw) * Math.cos(event.pitch),
        Math.sin(event.pitch),
        -Math.cos(event.yaw) * Math.cos(event.pitch),
      );
      spawnTracer(from, from.clone().addScaledVector(direction, 40));
    } else if (event.kind === "spawn" && event.token === game.token) {
      game.player.position.set(event.x, event.y, event.z);
      game.player.velocity.set(0, 0, 0);
      game.player.yaw = Math.atan2(event.x, event.z);
    }
  }
}

function renderFeed() {
  if (!dom.killfeed) return;
  dom.killfeed.innerHTML = game.feed
    .map((item) => `<div class="shooter-feed-row">${item.text}</div>`)
    .join("");
}

/* -------------------------------------------------------------------------
 * HUD
 * ---------------------------------------------------------------------- */

function updateHealthHud() {
  const health = Math.max(0, Math.round(game.player.health));
  dom.health.textContent = String(health);
  dom.healthBar.style.width = `${Math.max(0, Math.min(100, health))}%`;
  dom.healthBar.classList.toggle("low", health <= 30);
}

function updateWeaponHud() {
  const weapon = WEAPONS[game.weapon];
  dom.ammo.textContent = String(game.ammo);
  dom.reserve.textContent = `/ ${game.reserve}`;
  dom.weapon.textContent = game.reloading > 0 ? "ПЕРЕЗАРЯДКА…" : weapon.title.toUpperCase();
  if (dom.grenadeList) {
    dom.grenadeList.innerHTML = ["frag", "smoke"]
      .map((kind) => `<span class="shooter-grenade ${game.grenades[kind] > 0 ? "" : "empty"}">${GRENADES[kind].title}: ${game.grenades[kind] || 0}</span>`)
      .join("");
  }
  if (dom.weaponList) {
    dom.weaponList.innerHTML = Object.entries(WEAPONS)
      .map(([key, value]) => `<button type="button" class="shooter-weapon ${key === game.weapon ? "active" : ""}" data-weapon="${key}">${value.title}</button>`)
      .join("");
    dom.weaponList.querySelectorAll("button").forEach((button) => {
      button.addEventListener("click", () => switchWeapon(button.dataset.weapon));
    });
  }
}

function updateScoreHud() {
  if (!game.room) return;
  if (game.room.mode === "team") {
    const scores = game.room.teamScores || {};
    dom.score.textContent = `Команда A: ${scores.A || 0} — ${scores.B || 0} : Команда B`;
  } else {
    const me = game.room.players.find((player) => player.token === game.token);
    const sorted = [...game.room.players].sort((a, b) => b.score - a.score);
    const place = sorted.findIndex((player) => player.token === game.token) + 1;
    dom.score.textContent = `Место ${place} · ${me ? me.kills : 0} убийств · ${me ? me.deaths : 0} смертей`;
  }
  dom.timer.textContent = `${Math.floor(game.timeLeft / 60)}:${String(Math.floor(game.timeLeft % 60)).padStart(2, "0")}`;
}

function switchWeapon(name) {
  if (!WEAPONS[name] || name === game.weapon) return;
  game.weapon = name;
  game.scoped = false;
  game.reloading = 0;
  const spec = WEAPONS[name];
  game.ammo = Math.min(game.ammo, spec.magazine);
  setWeaponModel(name);
  game.pending.push({ type: "switch", weapon: name });
  updateWeaponHud();
}

/* -------------------------------------------------------------------------
 * управление
 * ---------------------------------------------------------------------- */

function onKeyDown(event) {
  if (["KeyW", "KeyA", "KeyS", "KeyD", "Space", "ShiftLeft", "ShiftRight", "ControlLeft"].includes(event.code)) {
    event.preventDefault();
  }
  keys.add(event.code);
  if (event.code === "Digit1") switchWeapon("Pistol");
  if (event.code === "Digit2") switchWeapon("Rifle");
  if (event.code === "Digit3") switchWeapon("Shotgun");
  if (event.code === "Digit4") switchWeapon("Sniper");
  if (event.code === "KeyR") reload();
  if (event.code === "KeyG") throwGrenade("frag");
  if (event.code === "KeyH") throwGrenade("smoke");
  if (event.code === "KeyQ") switchWeapon(nextWeapon());
}

function onMouseWheel(event) {
  if (!game.running || event.deltaY === 0) return;
  event.preventDefault();
  switchWeapon(event.deltaY > 0 ? nextWeapon() : previousWeapon());
}

function nextWeapon() {
  const names = Object.keys(WEAPONS);
  return names[(names.indexOf(game.weapon) + 1) % names.length];
}

function previousWeapon() {
  const names = Object.keys(WEAPONS);
  return names[(names.indexOf(game.weapon) - 1 + names.length) % names.length];
}

function onKeyUp(event) {
  keys.delete(event.code);
}

document.addEventListener("mousemove", (event) => {
  if (!pointerLocked || !game.player.alive) return;
  const sensitivity = 0.0022 * (game.scoped ? WEAPONS[game.weapon].zoom : 1);
  game.player.yaw -= event.movementX * sensitivity;
  game.player.pitch -= event.movementY * sensitivity;
  game.player.pitch = Math.max(-1.5, Math.min(1.5, game.player.pitch));
});

document.addEventListener("pointerlockchange", () => {
  pointerLocked = document.pointerLockElement === dom.canvas;
  if (!pointerLocked) resetInputs();
});

function resetInputs() {
  keys.clear();
  input.fire = false;
  input.firePressed = false;
  game.scoped = false;
  resetTouch();
}
window.addEventListener("blur", resetInputs);
window.addEventListener("pagehide", resetInputs);
document.addEventListener("visibilitychange", () => { if (document.hidden) resetInputs(); });

function setupTouchControls() {
  if (!dom.joystick) return;
  touchAbort?.abort();
  touchAbort = new AbortController();
  const options = { signal: touchAbort.signal };
  let originX = 0;
  let originY = 0;
  let joystickPointer = null;
  let lookPointer = null;
  let lookX = 0, lookY = 0;
  const held = new Map();
  const capture = (element, event) => {
    try { element.setPointerCapture(event.pointerId); } catch { /* Window release is the fallback. */ }
  };

  const reset = () => {
    joystickPointer = null;
    moveInput.x = 0;
    moveInput.y = 0;
    if (dom.joystickKnob) dom.joystickKnob.style.transform = "translate(-50%, -50%)";
  };
  resetTouch = () => {
    reset();
    lookPointer = null;
    for (const release of held.values()) release();
    held.clear();
  };

  dom.joystick.addEventListener("pointerdown", (event) => {
    event.preventDefault();
    if (joystickPointer !== null) return;
    joystickPointer = event.pointerId;
    const rect = dom.joystick.getBoundingClientRect();
    originX = rect.left + rect.width / 2;
    originY = rect.top + rect.height / 2;
    capture(dom.joystick, event);
  }, options);
  dom.joystick.addEventListener("pointermove", (event) => {
    if (event.pointerId !== joystickPointer) return;
    const dx = (event.clientX - originX) / 52;
    const dy = (event.clientY - originY) / 52;
    const length = Math.hypot(dx, dy);
    const scale = length > 1 ? 1 / length : 1;
    moveInput.x = dx * scale;
    moveInput.y = -dy * scale;
    if (dom.joystickKnob) {
      dom.joystickKnob.style.transform = `translate(calc(-50% + ${moveInput.x * 34}px), calc(-50% + ${-moveInput.y * 34}px))`;
    }
  }, options);
  dom.canvas.addEventListener("pointerdown", event => {
    if (event.pointerType === "mouse" || lookPointer !== null) return;
    event.preventDefault();
    lookPointer = event.pointerId;
    lookX = event.clientX;
    lookY = event.clientY;
    capture(dom.canvas, event);
  }, options);
  dom.canvas.addEventListener("pointermove", event => {
    if (event.pointerId !== lookPointer || !game.player.alive) return;
    const sensitivity = 0.004 * (game.scoped ? WEAPONS[game.weapon].zoom : 1);
    game.player.yaw -= (event.clientX - lookX) * sensitivity;
    game.player.pitch = THREE.MathUtils.clamp(game.player.pitch - (event.clientY - lookY) * sensitivity, -1.5, 1.5);
    lookX = event.clientX;
    lookY = event.clientY;
  }, options);
  const release = event => {
    if (event.pointerId === joystickPointer) reset();
    if (event.pointerId === lookPointer) lookPointer = null;
    const up = held.get(event.pointerId);
    held.delete(event.pointerId);
    if (up && ![...held.values()].includes(up)) up();
  };
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    window.addEventListener(type, release, { ...options, capture: true });
  }

  const hold = (element, down, up) => {
    if (!element) return;
    element.addEventListener("pointerdown", (event) => {
      event.preventDefault();
      held.set(event.pointerId, up);
      capture(element, event);
      down();
    }, options);
  };

  hold(dom.fire, () => { input.fire = true; input.firePressed = true; }, () => { input.fire = false; });
  hold(dom.jump, () => { keys.add("Space"); }, () => { keys.delete("Space"); });
  hold(dom.reload, () => reload(), () => {});
  hold(dom.smoke, () => throwGrenade("smoke"), () => {});
  hold(dom.frag, () => throwGrenade("frag"), () => {});
  hold(dom.scope, () => { game.scoped = !game.scoped; }, () => {});
}

/* -------------------------------------------------------------------------
 * игровой цикл
 * ---------------------------------------------------------------------- */

let lastFrame = performance.now();

function frame(now) {
  if (!game.running) return;
  requestAnimationFrame(frame);
  const dt = Math.min(0.05, (now - lastFrame) / 1000);
  lastFrame = now;
  update(dt);
  game.renderer.render(game.scene, game.camera);
}

function update(dt) {
  const player = game.player;
  game.cooldown = Math.max(0, game.cooldown - dt);
  if (game.reloading > 0) {
    game.reloading -= dt;
    if (game.reloading <= 0) {
      game.reloading = 0;
      finishReload();
    }
  }

  // прицел
  const weapon = WEAPONS[game.weapon];
  const spread = game.scoped ? 0.4 : 1;
  const sniperScope = game.scoped && game.weapon === "Sniper" && player.alive;
  dom.scopeOverlay.hidden = !sniperScope;
  dom.crosshair.hidden = sniperScope;
  dom.scope.setAttribute("aria-pressed", String(game.scoped));
  game.weaponGroup.visible = player.alive && !sniperScope;
  if (dom.crosshair) {
    const size = 8 + weapon.spread * 900 * spread + game.recoil * 120;
    dom.crosshair.style.setProperty("--gap", `${size.toFixed(1)}px`);
  }

  if (player.alive) {
    player.crouching = keys.has("ControlLeft") || keys.has("ControlRight");
    const height = player.crouching ? PLAYER.crouchHeight : PLAYER.height;

    forward.set(-Math.sin(player.yaw), 0, -Math.cos(player.yaw));
    right.set(Math.cos(player.yaw), 0, -Math.sin(player.yaw));
    wish.set(0, 0, 0);
    let strafe = 0;
    let advance = 0;
    if (keys.has("KeyW")) advance += 1;
    if (keys.has("KeyS")) advance -= 1;
    if (keys.has("KeyD")) strafe += 1;
    if (keys.has("KeyA")) strafe -= 1;
    strafe += moveInput.x;
    advance += moveInput.y;
    wish.addScaledVector(forward, advance).addScaledVector(right, strafe);
    if (wish.lengthSq() > 0) wish.normalize();

    const sprinting = (keys.has("ShiftLeft") || keys.has("ShiftRight")) && advance > 0;
    let speed = player.crouching ? PLAYER.crouchSpeed : sprinting ? PLAYER.sprint : PLAYER.speed;
    player.velocity.x = wish.x * speed;
    player.velocity.z = wish.z * speed;

    if (player.grounded && keys.has("Space")) {
      player.velocity.y = PLAYER.jump;
      player.grounded = false;
    }
    player.velocity.y -= PLAYER.gravity * dt;

    // горизонтальное перемещение подшагами, чтобы не проскочить сквозь стены
    const distance = Math.hypot(player.velocity.x, player.velocity.z) * dt;
    const steps = Math.max(1, Math.ceil(distance / 0.22));
    for (let i = 0; i < steps; i += 1) {
      player.position.x += player.velocity.x * dt / steps;
      resolveHorizontal("x");
      player.position.z += player.velocity.z * dt / steps;
      resolveHorizontal("z");
    }
    const previousY = player.position.y;
    player.position.y += player.velocity.y * dt;
    resolveVertical(previousY);

    player.position.x = Math.max(-MAP_HALF, Math.min(MAP_HALF, player.position.x));
    player.position.z = Math.max(-MAP_HALF, Math.min(MAP_HALF, player.position.z));

    // стрельба
    const wantFire = weapon.auto ? input.fire : input.firePressed;
    if (wantFire && game.cooldown <= 0) fire();

    // покачивание при ходьбе
    const moving = Math.hypot(player.velocity.x, player.velocity.z);
    game.bob += dt * moving * 1.9;
    const bobAmount = player.grounded ? Math.min(moving / PLAYER.sprint, 1) * 0.018 : 0;
    game.weaponGroup.position.set(
      (game.scoped ? 0 : 0.19) + Math.sin(game.bob) * 0.012 * bobAmount * (game.scoped ? 2 : 10),
      (game.scoped ? -0.12 : -0.19) + Math.abs(Math.cos(game.bob)) * 0.012 * bobAmount * (game.scoped ? 2 : 10),
      game.scoped ? -0.35 : -0.42,
    );
  } else {
    game.weaponGroup.position.set(0.19, -0.32, -0.42);
  }

  // отдача
  game.recoilVelocity -= game.recoil * 900 * dt;
  game.recoil += game.recoilVelocity * dt;
  game.recoil *= Math.exp(-9 * dt);
  game.recoilVelocity *= Math.exp(-6 * dt);
  if (game.weaponModel) {
    game.weaponModel.rotation.x = -game.recoil * 1.6;
    game.weaponModel.position.z = -game.recoil * 0.12;
  }
  game.muzzleFlash.intensity = Math.max(0, game.muzzleFlash.intensity - dt * 60);

  // камера
  const eye = player.crouching ? PLAYER.crouchEye : PLAYER.eye;
  game.camera.position.set(player.position.x, player.position.y + eye, player.position.z);
  game.camera.rotation.set(player.pitch - game.recoil * 0.6, player.yaw, 0, "YXZ");
  const targetFov = game.scoped ? 78 * weapon.zoom : 78;
  if (Math.abs(game.camera.fov - targetFov) > 0.5) {
    game.camera.fov += (targetFov - game.camera.fov) * Math.min(1, dt * 12);
    game.camera.updateProjectionMatrix();
  }

  updateGrenades(dt);
  updateRemotePlayers(dt);
  updateEffects(dt);
  updateSmoke(dt);

  // экран смерти
  if (!player.alive) {
    dom.death.hidden = false;
    const seconds = Math.max(0, game.lastDeathAt + 3000 - performance.now()) / 1000;
    dom.deathTimer.textContent = `Возрождение через ${seconds.toFixed(1)} с`;
  }

  if (performance.now() - game.lastSent > 90) {
    game.lastSent = performance.now();
    sendState();
  }
  input.firePressed = false;
}

function updateEffects(dt) {
  for (let i = game.impacts.length - 1; i >= 0; i -= 1) {
    const impact = game.impacts[i];
    impact.life -= dt;
    const ratio = Math.max(0, impact.life / (impact.explode ? 0.45 : 0.22));
    if (impact.explode) {
      impact.mesh.scale.setScalar(1 + (1 - ratio) * 2.2);
      impact.mesh.children[0].material.opacity = ratio * 0.9;
    } else {
      impact.mesh.scale.setScalar(0.4 + ratio);
      impact.mesh.material.opacity = ratio;
    }
    if (impact.life <= 0) {
      game.scene.remove(impact.mesh);
      game.impacts.splice(i, 1);
    }
  }
  for (let i = game.tracers.length - 1; i >= 0; i -= 1) {
    const tracer = game.tracers[i];
    tracer.life -= dt;
    tracer.mesh.material.opacity = Math.max(0, tracer.life / 0.07) * 0.85;
    if (tracer.life <= 0) {
      game.scene.remove(tracer.mesh);
      game.tracers.splice(i, 1);
    }
  }
}

function updateSmoke(dt) {
  for (let i = game.smokes.length - 1; i >= 0; i -= 1) {
    const smoke = game.smokes[i];
    smoke.life -= dt;
    const ratio = 1 - Math.max(0, smoke.life) / smoke.maxLife;
    smoke.group.children.forEach((puff, index) => {
      const phase = puff.userData.phase;
      puff.position.y += Math.sin(performance.now() / 900 + phase) * dt * 0.25;
      puff.position.x += Math.cos(performance.now() / 1100 + phase + index) * dt * 0.12;
      puff.material.opacity = 0.55 * Math.min(1, ratio * 6) * Math.min(1, smoke.life / 2);
      puff.scale.setScalar(0.6 + ratio * 0.8);
    });
    if (smoke.life <= 0) {
      game.scene.remove(smoke.group);
      game.smokes.splice(i, 1);
    }
  }
  // если игрок в дыму — сцена становится мутной
  let inSmoke = false;
  for (const smoke of game.smokes) {
    if (game.camera.position.distanceTo(smoke.group.position) < smoke.radius) {
      inSmoke = true;
      break;
    }
  }
  if (game.scene.fog) {
    game.scene.fog.near = inSmoke ? 0.4 : 95;
    game.scene.fog.far = inSmoke ? 9 : 280;
    if (inSmoke) game.scene.fog.color.set(0xd8dde2);
    else game.scene.fog.color.copy(game.scene.background);
  }
}

/* -------------------------------------------------------------------------
 * запуск и остановка
 * ---------------------------------------------------------------------- */

export async function startShooter(room, token) {
  if (game.running) return;
  game.session += 1;
  game.room = room;
  game.token = token;
  game.running = true;
  game.feed = [];
  game.eventSeq = 0;

  if (!sceneReady) {
    try {
      await initScene();
    } catch (error) {
      dom.loading.textContent = `Не удалось загрузить карту: ${error.message}`;
      game.running = false;
      throw error;
    }
  }
  try {
    await loadShooterMap(room.map);
  } catch (error) {
    game.running = false;
    throw error;
  }
  resetInputs();
  resize();
  game.pending = [];
  game.cooldown = 0;
  game.reloading = 0;
  game.recoil = 0;
  game.recoilVelocity = 0;
  game.player.pitch = 0;

  const spec = WEAPONS[game.weapon];
  game.ammo = spec.magazine;
  game.reserve = spec.reserve;
  game.grenades = { frag: 2, smoke: 2 };
  game.player.health = 100;
  game.player.alive = true;
  const me = (room.players || []).find((player) => player.token === token);
  if (me) {
    game.player.position.set(me.x, me.y, me.z);
    // смотрим в сторону центра карты
    game.player.yaw = Math.atan2(me.x, me.z);
  } else {
    game.player.position.set(0, 0, 30);
  }
  game.player.velocity.set(0, 0, 0);
  game.weaponGroup.visible = true;

  document.addEventListener("keydown", onKeyDown);
  document.addEventListener("keyup", onKeyUp);
  document.addEventListener("wheel", onMouseWheel, { passive: false });
  dom.canvas.addEventListener("click", onCanvasClick);
  dom.canvas.addEventListener("contextmenu", onContextMenu);
  dom.canvas.addEventListener("mousedown", onPointerDown);
  window.addEventListener("mouseup", onPointerUp);
  setupTouchControls();

  updateHealthHud();
  updateWeaponHud();
  updateScoreHud();
  dom.death.hidden = true;
  renderFeed();

  // хук для отладки и автотестов
  window.shooterGame = game;

  lastFrame = performance.now();
  requestAnimationFrame(frame);
}

export function stopShooter() {
  game.running = false;
  game.session += 1;
  game.stateRequest?.abort();
  game.stateRequest = null;
  resetInputs();
  touchAbort?.abort();
  document.removeEventListener("keydown", onKeyDown);
  document.removeEventListener("keyup", onKeyUp);
  document.removeEventListener("wheel", onMouseWheel);
  dom.canvas.removeEventListener("click", onCanvasClick);
  dom.canvas.removeEventListener("contextmenu", onContextMenu);
  dom.canvas.removeEventListener("mousedown", onPointerDown);
  window.removeEventListener("mouseup", onPointerUp);
  if (document.pointerLockElement === dom.canvas) document.exitPointerLock();
  input.fire = false;
  input.firePressed = false;
  keys.clear();
  if (game.scene) {
    for (const [token, entry] of game.remote) game.scene.remove(entry.model);
  }
  game.remote.clear();
}

function onCanvasClick(event) {
  if (event?.pointerType === "touch" || matchMedia("(pointer: coarse)").matches) return;
  try {
    const request = dom.canvas.requestPointerLock();
    if (request && typeof request.catch === "function") {
      request.catch(() => {
        pointerLocked = false;
      });
    }
  } catch {
    pointerLocked = false;
  }
}

function onContextMenu(event) {
  event.preventDefault();
}

function onPointerDown(event) {
  if (event.button === 2) {
    game.scoped = true;
    return;
  }
  if (event.button !== 0) return;
  input.fire = true;
  input.firePressed = true;
}

function onPointerUp(event) {
  if (event.button === 2) {
    game.scoped = false;
    return;
  }
  if (event.button !== 0) return;
  input.fire = false;
}

export function shooterResize() {
  resize();
}

function resize() {
  if (!game.renderer) return;
  const width = window.innerWidth;
  const height = window.innerHeight;
  rendererSetSize(width, height);
  game.camera.aspect = width / height;
  game.camera.updateProjectionMatrix();
}

function rendererSetSize(width, height) {
  game.renderer.setSize(width, height, false);
}

window.addEventListener("resize", () => resize());
